package com.hopeful117.devlogai.retrieval.space;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Expected embedding vector space. Intentionally without defaults: an
 * incomplete configuration means no semantic path may compare vectors.
 */
@ConfigurationProperties(prefix = "devlog.retrieval.embedding.space")
public record VectorSpaceProperties(
        String provider,
        String resolvedModel,
        String profile) {
}
