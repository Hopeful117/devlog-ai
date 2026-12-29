package com.hopeful117.devlogai.projectfreshness;

import java.time.Instant;
import java.util.EnumSet;
import java.util.List;
import java.util.UUID;

public record ProjectFreshnessResponse(
        String version,
        UUID id,
        UUID projectId,
        Source source,
        Instant checkedAt,
        ProjectFreshnessStatus status,
        ProjectRefreshGuidance guidance,
        Baseline baseline,
        ReviewCounts review,
        List<FreshnessDelay> behind
) {
    public static final String PROJECTION_VERSION = "project-freshness-v1";

    public ProjectFreshnessResponse {
        behind = behind == null ? List.of() : List.copyOf(behind);
    }

    public ProjectFreshnessResponse(String version, UUID id, UUID projectId, Source source, Instant checkedAt,
            ProjectFreshnessStatus status, ProjectRefreshGuidance guidance, Baseline baseline, ReviewCounts review) {
        this(version, id, projectId, source, checkedAt, status, guidance, baseline, review, List.of());
    }

    /** The same state, for an answer that has read another repository head than the recorded one. */
    ProjectFreshnessResponse withUnrecordedHead() {
        EnumSet<FreshnessDelay> delays = EnumSet.of(FreshnessDelay.OBSERVATION);
        delays.addAll(behind);
        return new ProjectFreshnessResponse(version, id, projectId, source, checkedAt,
                status == ProjectFreshnessStatus.CURRENT ? ProjectFreshnessStatus.PARTIALLY_FRESH : status,
                guidance, baseline, review, List.copyOf(delays));
    }

    public record Source(UUID id, String name, String defaultBranch, String requestedRevision,
                         String currentRevision, String ingestedRevision, String indexedRevision) {
        public Source(UUID id, String name, String defaultBranch, String requestedRevision,
                String currentRevision, String ingestedRevision) {
            this(id, name, defaultBranch, requestedRevision, currentRevision, ingestedRevision, null);
        }
    }

    public record Baseline(UUID analysisId, Instant completedAt, String analyzedRevision) { }

    public record ReviewCounts(long total, long pending, long accepted, long rejected) { }
}
