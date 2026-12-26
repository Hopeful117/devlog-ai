package com.hopeful117.devlogai.retrieval.chunking;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.guard.OutboundEmbeddingContentGuard;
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

    /** Validated with ADR-080 D20: 659 chunks for 290 Stories when it was decided. */
    private static final AdrIndexingBudgetProperties STORY_BUDGETS =
            new AdrIndexingBudgetProperties(32, 800, 800);

    private final AdrChunkRepository chunks;
    private final AdrIndexingBudgetProperties adrBudgets;

    public AdrChunkPlanner(AdrChunkRepository chunks, AdrIndexingBudgetProperties adrBudgets) {
        this.chunks = chunks;
        this.adrBudgets = adrBudgets;
    }

    public AdrChunkPlan plan(DocumentCorpus corpus, UUID projectId, UUID repositoryId, String vectorSpaceId,
            Map<UUID, List<AdrChunk>> chunksBySource) {
        AdrIndexingBudgetProperties budgets = budgets(corpus);
        int total = chunksBySource.values().stream().mapToInt(List::size).sum();
        int maxPerDocument = chunksBySource.values().stream().mapToInt(List::size).max().orElse(0);
        Set<String> reusable = vectorSpaceId == null ? Set.of()
                : chunks.reusableHashes(corpus, projectId, repositoryId, vectorSpaceId,
                        corpus.chunkerVersion(),
                        AdrChunkRepository.hashes(chunksBySource.values()));
        int reusableChunks = (int) chunksBySource.values().stream().flatMap(List::stream)
                .filter(chunk -> reusable.contains(chunk.chunkHash())).count();
        int providerCalls = total - reusableChunks;

        // Story 0270 D6: nothing leaves the system if any planned chunk trips the guard.
        List<String> guardFindings = chunksBySource.entrySet().stream()
                .sorted(Map.Entry.comparingByKey())
                .flatMap(entry -> entry.getValue().stream().flatMap(chunk ->
                        OutboundEmbeddingContentGuard.scan(chunk.embeddedText()).stream()
                                .map(finding -> documentLabel(corpus, chunk) + "#" + chunk.ordinal() + " " + finding.pattern())))
                .toList();

        String reason = null;
        AdrChunkPlan.Verdict verdict = AdrChunkPlan.Verdict.CHUNK_BUDGET_EXCEEDED;
        if (!guardFindings.isEmpty()) {
            verdict = AdrChunkPlan.Verdict.CONTENT_GUARD_BLOCKED;
            reason = OutboundEmbeddingContentGuard.VERSION + " " + String.join(", ", guardFindings);
        } else if (maxPerDocument > budgets.maxChunksPerDocument()) {
            reason = "max-chunks-per-document " + maxPerDocument + " > " + budgets.maxChunksPerDocument();
        } else if (total > budgets.maxChunksPerGeneration()) {
            reason = "max-chunks-per-generation " + total + " > " + budgets.maxChunksPerGeneration();
        } else if (providerCalls > budgets.maxProviderCallsPerGeneration()) {
            reason = "max-provider-calls-per-generation " + providerCalls + " > "
                    + budgets.maxProviderCallsPerGeneration();
        }
        return new AdrChunkPlan(corpus.chunkerVersion(), chunksBySource.size(), total, maxPerDocument,
                reusableChunks, providerCalls, AdrChunkPlan.digest(corpus.chunkerVersion(), chunksBySource),
                reason == null ? AdrChunkPlan.Verdict.WITHIN_BUDGET : verdict,
                reason, guardFindings);
    }

    /** Safe label: the document identifier from the breadcrumb, never chunk content. */
    private static String documentLabel(DocumentCorpus corpus, AdrChunk chunk) {
        String crumb = chunk.breadcrumb();
        int end = crumb.indexOf(" — ");
        return end > 0 ? crumb.substring(0, end) : corpus.reasonPrefix();
    }

    /** Each corpus has its own ceilings (ADR-080 D20). */
    public AdrIndexingBudgetProperties budgets(DocumentCorpus corpus) {
        return corpus == DocumentCorpus.ADR ? adrBudgets : STORY_BUDGETS;
    }
}
