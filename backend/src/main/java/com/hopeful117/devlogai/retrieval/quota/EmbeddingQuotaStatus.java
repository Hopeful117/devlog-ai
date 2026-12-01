package com.hopeful117.devlogai.retrieval.quota;

import java.time.Instant;

public record EmbeddingQuotaStatus(
        String provider,
        String scopeId,
        EmbeddingQuotaState state,
        String suspensionReason,
        Instant suspendedAt,
        Instant eligibleAfter,
        boolean manualResumeRequired,
        boolean manualResumeAuthorized,
        int automaticProbeAttempts,
        String lastErrorCategory,
        String lastProviderCode,
        Integer lastHttpStatus,
        Instant updatedAt
) {
}
