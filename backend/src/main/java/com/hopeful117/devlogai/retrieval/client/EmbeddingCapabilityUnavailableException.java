package com.hopeful117.devlogai.retrieval.client;

/**
 * The AI Engine has no embedding provider configured. The durable work must be
 * retained without consuming retry attempts or provider quota.
 */
public class EmbeddingCapabilityUnavailableException extends RuntimeException {
    public EmbeddingCapabilityUnavailableException() {
        super("Embedding capability is not configured");
    }
}
