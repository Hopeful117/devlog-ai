package com.hopeful117.devlogai.retrieval.chunking;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/** Story 0269 D6: explicit embedding budgets enforced before any provider call. */
@ConfigurationProperties(prefix = "devlog.retrieval.adr-indexing.budget")
public record AdrIndexingBudgetProperties(
        @DefaultValue("32") int maxChunksPerDocument,
        @DefaultValue("400") int maxChunksPerGeneration,
        @DefaultValue("400") int maxProviderCallsPerGeneration) {

    public AdrIndexingBudgetProperties {
        if (maxChunksPerDocument <= 0 || maxChunksPerGeneration <= 0 || maxProviderCallsPerGeneration < 0) {
            throw new IllegalArgumentException("ADR indexing budgets must be positive");
        }
    }
}
