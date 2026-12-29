package com.hopeful117.devlogai.projectfreshness;

import org.springframework.stereotype.Component;

import java.util.EnumSet;
import java.util.List;
import java.util.Optional;
import java.util.Set;

/**
 * The only rule that turns revisions into a freshness status (ADR-062 D13 and D14):
 *
 * <pre>
 * CURRENT         = nothing followed is late
 * PARTIALLY_FRESH = something is late, but not both the import and the analysis
 * STALE           = the import and the analysis are both late
 * NO_BASELINE     = no analysis yet
 * UNKNOWN         = a revision needed for the comparison cannot be read
 * </pre>
 *
 * The guidance is about the analysis only: a late import or index does not call for a new analysis.
 */
@Component
class ProjectFreshnessClassifier {

    /** What the stored checkpoint alone can tell, without the observation failures and the index. */
    Classification classify(boolean baselineExists, String currentRevision, String baselineRevision,
            String ingestedRevision) {
        return classify(baselineExists, currentRevision, baselineRevision, ingestedRevision, Set.of());
    }

    Classification classify(boolean baselineExists, String currentRevision, String baselineRevision,
            String ingestedRevision, Set<FreshnessDelay> otherDelays) {
        Optional<String> current = GitCommitIdentity.normalize(currentRevision);
        Optional<String> baseline = GitCommitIdentity.normalize(baselineRevision);
        Optional<String> ingested = GitCommitIdentity.normalize(ingestedRevision);

        EnumSet<FreshnessDelay> behind = EnumSet.noneOf(FreshnessDelay.class);
        behind.addAll(otherDelays);
        if (ingested.isEmpty() || !ingested.equals(current)) behind.add(FreshnessDelay.IMPORT);
        boolean analysisComparable = current.isPresent() && baseline.isPresent();
        if (!baselineExists || (analysisComparable && !baseline.equals(current))) {
            behind.add(FreshnessDelay.ANALYSIS);
        }

        if (!baselineExists) {
            return new Classification(ProjectFreshnessStatus.NO_BASELINE,
                    ProjectRefreshGuidance.ESTABLISH_BASELINE, List.copyOf(behind));
        }
        if (!analysisComparable) {
            return new Classification(ProjectFreshnessStatus.UNKNOWN,
                    ProjectRefreshGuidance.VERIFY_BASELINE, List.copyOf(behind));
        }
        boolean analysisLate = behind.contains(FreshnessDelay.ANALYSIS);
        ProjectFreshnessStatus status = behind.isEmpty() ? ProjectFreshnessStatus.CURRENT
                : analysisLate && behind.contains(FreshnessDelay.IMPORT) ? ProjectFreshnessStatus.STALE
                : ProjectFreshnessStatus.PARTIALLY_FRESH;
        return new Classification(status, analysisLate
                ? ProjectRefreshGuidance.REFRESH_RECOMMENDED : ProjectRefreshGuidance.REFRESH_NOT_NEEDED,
                List.copyOf(behind));
    }

    record Classification(ProjectFreshnessStatus status, ProjectRefreshGuidance guidance,
            List<FreshnessDelay> behind) { }
}
