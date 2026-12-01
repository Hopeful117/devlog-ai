package com.hopeful117.devlogai.retrieval.client;

public final class EmbeddingProviderFailure extends RuntimeException {
    private final String category;
    private final String providerCode;
    private final int httpStatus;
    private final Double retryAfterSeconds;

    public EmbeddingProviderFailure(
            String category, String providerCode, int httpStatus, Double retryAfterSeconds) {
        super("Embedding provider failure category=" + category + " code=" + providerCode);
        this.category = category;
        this.providerCode = providerCode;
        this.httpStatus = httpStatus;
        this.retryAfterSeconds = retryAfterSeconds;
    }

    public String category() {
        return category;
    }

    public String providerCode() {
        return providerCode;
    }

    public int httpStatus() {
        return httpStatus;
    }

    public Double retryAfterSeconds() {
        return retryAfterSeconds;
    }
}
