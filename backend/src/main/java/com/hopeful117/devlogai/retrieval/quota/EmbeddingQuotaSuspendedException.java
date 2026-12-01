package com.hopeful117.devlogai.retrieval.quota;

public final class EmbeddingQuotaSuspendedException extends RuntimeException {
    private final String provider;
    private final String scopeId;

    public EmbeddingQuotaSuspendedException(String provider, String scopeId) {
        super("Embedding quota scope is suspended");
        this.provider = provider;
        this.scopeId = scopeId;
    }

    public String provider() {
        return provider;
    }

    public String scopeId() {
        return scopeId;
    }
}
