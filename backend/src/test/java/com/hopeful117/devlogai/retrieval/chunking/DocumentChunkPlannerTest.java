package com.hopeful117.devlogai.retrieval.chunking;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyCollection;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class DocumentChunkPlannerTest {

    private static final UUID PROJECT = UUID.randomUUID();
    private static final UUID REPOSITORY = UUID.randomUUID();
    private static final String SPACE = "vs1:legacy:m:1536:cosine:default-v1";

    private static List<DocumentChunk> chunks(String prefix, int count) {
        List<DocumentChunk> result = new ArrayList<>();
        for (int ordinal = 0; ordinal < count; ordinal++) {
            result.add(new DocumentChunk(ordinal, ordinal, ordinal + 1, "b", "t", prefix + ordinal));
        }
        return result;
    }

    @Test
    void withinBudgetCountsReusableChunksAsNoProviderCall() {
        DocumentChunkRepository repository = mock(DocumentChunkRepository.class);
        when(repository.reusableHashes(any(), any(), any(), any(), any(), anyCollection())).thenReturn(Set.of("a0", "a1"));
        var planner = new DocumentChunkPlanner(repository, new AdrIndexingBudgetProperties(32, 400, 400));

        DocumentChunkPlan plan = planner.plan(DocumentCorpus.ADR, PROJECT, REPOSITORY, SPACE,
                Map.of(UUID.randomUUID(), chunks("a", 3), UUID.randomUUID(), chunks("b", 2)));

        assertThat(plan.withinBudget()).isTrue();
        assertThat(plan.documents()).isEqualTo(2);
        assertThat(plan.totalChunks()).isEqualTo(5);
        assertThat(plan.maxChunksPerDocument()).isEqualTo(3);
        assertThat(plan.reusableChunks()).isEqualTo(2);
        assertThat(plan.providerCalls()).isEqualTo(3);
        assertThat(plan.chunkerVersion()).isEqualTo(AdrMarkdownChunker.VERSION);
    }

    @Test
    void eachBudgetIsEnforced() {
        DocumentChunkRepository repository = mock(DocumentChunkRepository.class);
        when(repository.reusableHashes(any(), any(), any(), any(), any(), anyCollection())).thenReturn(Set.of());
        Map<UUID, List<DocumentChunk>> plan = Map.of(UUID.randomUUID(), chunks("a", 4), UUID.randomUUID(), chunks("b", 4));

        assertThat(new DocumentChunkPlanner(repository, new AdrIndexingBudgetProperties(3, 400, 400))
                .plan(DocumentCorpus.ADR, PROJECT, REPOSITORY, SPACE, plan).verdictReason()).startsWith("max-chunks-per-document");
        assertThat(new DocumentChunkPlanner(repository, new AdrIndexingBudgetProperties(32, 7, 400))
                .plan(DocumentCorpus.ADR, PROJECT, REPOSITORY, SPACE, plan).verdictReason()).startsWith("max-chunks-per-generation");
        var calls = new DocumentChunkPlanner(repository, new AdrIndexingBudgetProperties(32, 400, 7))
                .plan(DocumentCorpus.ADR, PROJECT, REPOSITORY, SPACE, plan);
        assertThat(calls.verdict()).isEqualTo(DocumentChunkPlan.Verdict.CHUNK_BUDGET_EXCEEDED);
        assertThat(calls.verdictReason()).startsWith("max-provider-calls-per-generation");
    }

    @Test
    void withoutVectorSpaceNothingIsReusableAndNoLookupHappens() {
        DocumentChunkRepository repository = mock(DocumentChunkRepository.class);
        var plan = new DocumentChunkPlanner(repository, new AdrIndexingBudgetProperties(32, 400, 400))
                .plan(DocumentCorpus.ADR, PROJECT, REPOSITORY, null, Map.of(UUID.randomUUID(), chunks("a", 2)));

        assertThat(plan.reusableChunks()).isZero();
        assertThat(plan.providerCalls()).isEqualTo(2);
        verifyNoInteractions(repository);
    }

    @Test
    void digestIsOrderIndependentOfMapIterationAndSensitiveToChunks() {
        UUID first = new UUID(0, 1);
        UUID second = new UUID(0, 2);
        var forward = new java.util.LinkedHashMap<UUID, List<DocumentChunk>>();
        forward.put(first, chunks("a", 1));
        forward.put(second, chunks("b", 1));
        var backward = new java.util.LinkedHashMap<UUID, List<DocumentChunk>>();
        backward.put(second, chunks("b", 1));
        backward.put(first, chunks("a", 1));

        assertThat(DocumentChunkPlan.digest(AdrMarkdownChunker.VERSION, forward)).isEqualTo(DocumentChunkPlan.digest(AdrMarkdownChunker.VERSION, backward));
        assertThat(DocumentChunkPlan.digest(AdrMarkdownChunker.VERSION, forward)).isNotEqualTo(DocumentChunkPlan.digest(AdrMarkdownChunker.VERSION, Map.of(first, chunks("c", 1))));
    }

    /** Story 0270 D6: the guard wins over budgets and reports only safe labels. */
    @Test
    void contentGuardBlocksThePlanWithSafeDescriptorsOnly() {
        DocumentChunkRepository repository = mock(DocumentChunkRepository.class);
        when(repository.reusableHashes(any(), any(), any(), any(), any(), anyCollection())).thenReturn(Set.of());
        var leaking = new DocumentChunk(0, 0, 10, "ADR-042 — Title", "ADR-042 — Title\n\nmail jane.doe@example.org", "h0");

        DocumentChunkPlan plan = new DocumentChunkPlanner(repository, new AdrIndexingBudgetProperties(32, 400, 400))
                .plan(DocumentCorpus.ADR, PROJECT, REPOSITORY, SPACE, Map.of(UUID.randomUUID(), List.of(leaking)));

        assertThat(plan.verdict()).isEqualTo(DocumentChunkPlan.Verdict.CONTENT_GUARD_BLOCKED);
        assertThat(plan.contentGuardFindings()).containsExactly("ADR-042#0 EMAIL");
        assertThat(plan.verdictReason()).startsWith("content-guard-v1").doesNotContain("jane.doe");
    }
}
