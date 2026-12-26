package com.hopeful117.devlogai.retrieval.activation;

import com.fasterxml.jackson.annotation.JsonInclude;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;

/**
 * Story 0270 A3-D3: read-only ADR indexing status for agent-drivable monitoring.
 * Carries no secret and no indexed content.
 *
 * <p>{@code coverage} is the latest generation: the candidate when there is one, otherwise the
 * active one. {@code activeCoverage} is the generation used by searches, or null (Story 0312).
 * {@code supersededChunks} are kept only so that their vectors can be reused; the next activation
 * deletes them. {@code explicitStartRequired} exists for Stories only (Story 0313): no index will
 * appear or be refreshed by an import until someone starts one.
 */
public record AdrIndexingStatusResponse(
        UUID sourceRepositoryId,
        Coverage coverage,
        Map<String, Long> queueByStatus,
        Quota quota,
        Coverage activeCoverage,
        long supersededChunks,
        @JsonInclude(JsonInclude.Include.NON_NULL) Boolean explicitStartRequired) {

    public AdrIndexingStatusResponse(UUID sourceRepositoryId, Coverage coverage, Map<String, Long> queueByStatus,
            Quota quota, Coverage activeCoverage, long supersededChunks) {
        this(sourceRepositoryId, coverage, queueByStatus, quota, activeCoverage, supersededChunks, null);
    }

    public record Coverage(
            UUID generationId,
            String status,
            String targetRevision,
            String chunkerVersion,
            String vectorSpaceId,
            int expectedDocuments,
            int indexedDocuments,
            int failedDocuments,
            int expectedChunks,
            int indexedChunks,
            int plannedProviderCalls,
            Instant startedAt,
            Instant completedAt,
            String lastError) {
    }

    public record Quota(
            String provider,
            String scopeId,
            String state,
            Instant eligibleAfter,
            int automaticProbeAttempts,
            boolean manualResumeRequired,
            String lastErrorCategory) {
    }
}
