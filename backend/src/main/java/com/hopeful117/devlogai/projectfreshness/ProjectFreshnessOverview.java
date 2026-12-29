package com.hopeful117.devlogai.projectfreshness;

import com.hopeful117.devlogai.followup.SourceFollowUp;

import java.util.List;
import java.util.UUID;

/**
 * The freshness summary as clients read it, with how each repository is followed (Story 0319). The
 * summary itself stays unchanged, because it is also part of the contexts given to AI.
 */
public record ProjectFreshnessOverview(
        String version,
        UUID projectId,
        List<ProjectFreshnessResponse> checkedSources,
        int uncheckedSourceCount,
        boolean truncated,
        ProjectFreshnessStatus status,
        ProjectRefreshGuidance guidance,
        List<FreshnessDelay> behind,
        List<SourceFollowUp> followUp
) {
    static ProjectFreshnessOverview of(ProjectFreshnessSummary summary, List<SourceFollowUp> followUp) {
        return new ProjectFreshnessOverview(summary.version(), summary.projectId(), summary.checkedSources(),
                summary.uncheckedSourceCount(), summary.truncated(), summary.status(), summary.guidance(),
                summary.behind(),
                List.copyOf(followUp));
    }
}
