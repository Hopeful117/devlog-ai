package com.hopeful117.devlogai.retrieval.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "devlog.retrieval.adr-indexing")
public record AdrIndexingTriggerProperties(
        boolean enabled,
        boolean adminTriggerEnabled
) {
}
