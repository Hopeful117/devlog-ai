package com.hopeful117.devlogai.retrieval.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * Story 0270 Phase A2: one switch for the whole project-wide semantic channel.
 *
 * <p>{@code devlog.retrieval.semantic.enabled} governs both querying and
 * <em>indexing</em> Insights, Stories and Decisions. While it is off, no
 * project-wide content may be queued or sent to an embedding provider. ADR
 * indexing is governed separately by the ADR flags and is unaffected.
 */
@Component
public class ProjectWideIndexingPolicy {

    /** Queue source types that belong to the ADR channel and are never gated by this policy. */
    public static final List<String> ADR_SOURCE_TYPES = List.of("ADR_INVENTORY", "ADR_DOCUMENT");

    private final boolean enabled;

    public ProjectWideIndexingPolicy(@Value("${devlog.retrieval.semantic.enabled:false}") boolean enabled) {
        this.enabled = enabled;
    }

    public static ProjectWideIndexingPolicy of(boolean enabled) {
        return new ProjectWideIndexingPolicy(enabled);
    }

    public boolean enabled() {
        return enabled;
    }
}
