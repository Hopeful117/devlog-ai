package com.hopeful117.devlogai.retrieval.chunking;

import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Deterministic chunk plan of one corpus inventory (Story 0269 D6). Computed from
 * already-read content; building it never calls a provider.
 */
public record DocumentChunkPlan(
        String chunkerVersion,
        int documents,
        int totalChunks,
        int maxChunksPerDocument,
        int reusableChunks,
        int providerCalls,
        String digest,
        Verdict verdict,
        String verdictReason,
        List<String> contentGuardFindings) {

    /** Story 0270 D6 adds CONTENT_GUARD_BLOCKED, evaluated before the budgets. */
    public enum Verdict { WITHIN_BUDGET, CHUNK_BUDGET_EXCEEDED, CONTENT_GUARD_BLOCKED }

    public DocumentChunkPlan {
        contentGuardFindings = List.copyOf(contentGuardFindings == null ? List.of() : contentGuardFindings);
    }

    public boolean withinBudget() {
        return verdict == Verdict.WITHIN_BUDGET;
    }

    /** Digest of the ordered (sourceId, ordinal, chunkHash) triples. */
    public static String digest(String chunkerVersion, Map<UUID, List<DocumentChunk>> chunksBySource) {
        StringBuilder input = new StringBuilder(chunkerVersion).append('\n');
        chunksBySource.entrySet().stream()
                .sorted(Map.Entry.comparingByKey())
                .forEach(entry -> entry.getValue().forEach(chunk -> input
                        .append(entry.getKey()).append(':')
                        .append(chunk.ordinal()).append(':')
                        .append(chunk.chunkHash()).append('\n')));
        return AdrMarkdownChunker.sha256(input.toString());
    }
}
