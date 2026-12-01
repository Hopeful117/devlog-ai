package com.hopeful117.devlogai.retrieval.chunking;

import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * Builds the deterministic chunk plan of an inventory and applies the explicit
 * budgets (Story 0269 D6). Reads the chunk projection only to count reusable
 * vectors; never calls a provider and never writes.
 */
@Component
public class AdrChunkPlanner {

    private final AdrChunkRepository chunks;
    private final AdrIndexingBudgetProperties budgets;

    public AdrChunkPlanner(AdrChunkRepository chunks, AdrIndexingBudgetProperties budgets) {
        this.chunks = chunks;
        this.budgets = budgets;
    }

    public AdrChunkPlan plan(UUID projectId, UUID repositoryId, String vectorSpaceId,
            Map<UUID, List<AdrChunk>> chunksBySource) {
        int total = chunksBySource.values().stream().mapToInt(List::size).sum();
        int maxPerDocument = chunksBySource.values().stream().mapToInt(List::size).max().orElse(0);
        Set<String> reusable = vectorSpaceId == null ? Set.of()
                : chunks.reusableHashes(projectId, repositoryId, vectorSpaceId, AdrMarkdownChunker.VERSION,
                        AdrChunkRepository.hashes(chunksBySource.values()));
        int reusableChunks = (int) chunksBySource.values().stream().flatMap(List::stream)
                .filter(chunk -> reusable.contains(chunk.chunkHash())).count();
        int providerCalls = total - reusableChunks;

        String reason = null;
        if (maxPerDocument > budgets.maxChunksPerDocument()) {
            reason = "max-chunks-per-document " + maxPerDocument + " > " + budgets.maxChunksPerDocument();
        } else if (total > budgets.maxChunksPerGeneration()) {
            reason = "max-chunks-per-generation " + total + " > " + budgets.maxChunksPerGeneration();
        } else if (providerCalls > budgets.maxProviderCallsPerGeneration()) {
            reason = "max-provider-calls-per-generation " + providerCalls + " > "
                    + budgets.maxProviderCallsPerGeneration();
        }
        return new AdrChunkPlan(AdrMarkdownChunker.VERSION, chunksBySource.size(), total, maxPerDocument,
                reusableChunks, providerCalls, AdrChunkPlan.digest(chunksBySource),
                reason == null ? AdrChunkPlan.Verdict.WITHIN_BUDGET : AdrChunkPlan.Verdict.CHUNK_BUDGET_EXCEEDED,
                reason);
    }

    public AdrIndexingBudgetProperties budgets() {
        return budgets;
    }
}
