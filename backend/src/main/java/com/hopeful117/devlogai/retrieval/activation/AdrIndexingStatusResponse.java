package com.hopeful117.devlogai.retrieval.activation;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;

/**
 * Story 0270 A3-D3: read-only ADR indexing status for agent-drivable monitoring.
 * Carries no secret and no indexed content.
 */
public record AdrIndexingStatusResponse(
        UUID sourceRepositoryId,
        Coverage coverage,
        Map<String, Long> queueByStatus,
        Quota quota) {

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
