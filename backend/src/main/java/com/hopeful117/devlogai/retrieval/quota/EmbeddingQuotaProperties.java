package com.hopeful117.devlogai.retrieval.quota;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.time.Duration;
import java.util.regex.Pattern;

@ConfigurationProperties(prefix = "devlog.retrieval.embedding.quota")
public record EmbeddingQuotaProperties(
        String provider,
        String scopeId,
        Duration maxRetryAfter
) {
    private static final Pattern SAFE_ID = Pattern.compile("[A-Za-z0-9._-]{1,100}");
    private static final Duration POLICY_MAXIMUM = Duration.ofHours(24);

    public EmbeddingQuotaProperties {
        provider = provider == null ? "" : provider.trim().toLowerCase();
        scopeId = scopeId == null ? "" : scopeId.trim();
        if (!SAFE_ID.matcher(provider).matches()) {
            throw new IllegalArgumentException("Embedding quota provider must be a non-secret identifier");
        }
        if (!SAFE_ID.matcher(scopeId).matches()) {
            throw new IllegalArgumentException("Embedding quota scope must be a non-secret identifier");
        }
        if (maxRetryAfter == null || maxRetryAfter.isNegative()
                || maxRetryAfter.isZero() || maxRetryAfter.compareTo(POLICY_MAXIMUM) > 0) {
            throw new IllegalArgumentException("Embedding quota max retry-after must be in (0, 24h]");
        }
    }
}
