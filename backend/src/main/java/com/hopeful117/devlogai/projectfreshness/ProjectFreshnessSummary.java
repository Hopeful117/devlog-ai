package com.hopeful117.devlogai.projectfreshness;

import java.util.List;
import java.util.Objects;
import java.util.UUID;

/**
 * Project freshness across active sources.
 *
 * <p>{@code status} and {@code guidance} are always the Core aggregation of
 * {@code checkedSources} (Story 0238). A supplied value that differs from the
 * aggregation is rejected, so no caller can publish a status Core did not derive.
 * {@code behind} always lists everything that is late in {@code checkedSources} (Story 0320).
 */
public record ProjectFreshnessSummary(
        String version,
        UUID projectId,
        List<ProjectFreshnessResponse> checkedSources,
        int uncheckedSourceCount,
        boolean truncated,
        ProjectFreshnessStatus status,
        ProjectRefreshGuidance guidance,
        List<FreshnessDelay> behind
) {
    public static final String PROJECTION_VERSION = "project-freshness-summary-v1";

    public ProjectFreshnessSummary {
        checkedSources = List.copyOf(checkedSources);
        ProjectFreshnessAggregation.Result aggregate =
                ProjectFreshnessAggregation.aggregate(checkedSources, uncheckedSourceCount, truncated);
        if ((status != null && status != aggregate.status())
                || (guidance != null && guidance != aggregate.guidance())) {
            throw new IllegalArgumentException("project freshness status must be the Core aggregation");
        }
        status = aggregate.status();
        guidance = aggregate.guidance();
        behind = checkedSources.stream().flatMap(source -> source.behind().stream()).distinct().sorted().toList();
    }

    public ProjectFreshnessSummary(String version, UUID projectId, List<ProjectFreshnessResponse> checkedSources,
                                   int uncheckedSourceCount, boolean truncated, ProjectFreshnessStatus status,
                                   ProjectRefreshGuidance guidance) {
        this(version, projectId, checkedSources, uncheckedSourceCount, truncated, status, guidance, null);
    }

    public ProjectFreshnessSummary(String version, UUID projectId, List<ProjectFreshnessResponse> checkedSources,
                                   int uncheckedSourceCount, boolean truncated) {
        this(version, projectId, Objects.requireNonNull(checkedSources, "checkedSources"),
                uncheckedSourceCount, truncated, null, null);
    }

    /**
     * The summary for an answer that followed the repository head and read {@code answerRevision}. When
     * that is not the recorded head, DevLog has not recorded the latest state, so it is not current.
     */
    public ProjectFreshnessSummary forHeadRead(String answerRevision) {
        if (answerRevision == null || checkedSources.size() != 1 || uncheckedSourceCount > 0 || truncated) return this;
        ProjectFreshnessResponse only = checkedSources.getFirst();
        if (answerRevision.equalsIgnoreCase(only.source().currentRevision())) return this;
        return new ProjectFreshnessSummary(version, projectId, List.of(only.withUnrecordedHead()),
                uncheckedSourceCount, truncated);
    }
}
