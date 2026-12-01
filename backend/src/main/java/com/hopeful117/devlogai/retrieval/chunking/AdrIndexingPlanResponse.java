package com.hopeful117.devlogai.retrieval.chunking;

import java.util.UUID;

/** Story 0269 D6: dry-run ADR indexing plan. Producing it never calls a provider. */
public record AdrIndexingPlanResponse(
        UUID sourceRepositoryId,
        String revision,
        String chunkerVersion,
        int documents,
        int totalChunks,
        int maxChunksPerDocument,
        int reusableChunks,
        int providerCalls,
        boolean vectorSpaceConfigured,
        int budgetMaxChunksPerDocument,
        int budgetMaxChunksPerGeneration,
        int budgetMaxProviderCallsPerGeneration,
        String budgetVerdict,
        String budgetReason,
        String digest,
        java.util.List<String> contentGuardFindings) {
}
