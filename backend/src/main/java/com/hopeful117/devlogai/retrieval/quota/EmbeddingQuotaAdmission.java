package com.hopeful117.devlogai.retrieval.quota;

import java.util.UUID;

public record EmbeddingQuotaAdmission(
        boolean admitted,
        UUID leaseId,
        EmbeddingQuotaAdmissionKind kind,
        String provider,
        String scopeId
) {
    public static EmbeddingQuotaAdmission denied(String provider, String scopeId) {
        return new EmbeddingQuotaAdmission(false, null, null, provider, scopeId);
    }
}
