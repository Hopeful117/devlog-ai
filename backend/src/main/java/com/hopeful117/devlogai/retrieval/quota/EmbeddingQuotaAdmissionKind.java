package com.hopeful117.devlogai.retrieval.quota;

public enum EmbeddingQuotaAdmissionKind {
    NORMAL,
    AUTO_PROBE,
    MANUAL_PROBE;

    public boolean isProbe() {
        return this != NORMAL;
    }
}
