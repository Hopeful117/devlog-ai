package com.hopeful117.devlogai.retrieval.activation;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.chunking.DocumentChunkRepository;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaScopeService;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaState;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaStatus;
import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingAdminService;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.source.entity.Source;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.time.Instant;
import java.util.Arrays;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

/** Story 0270 A3-D3: owner-only status assembly, never touching an embedding provider. */
class AdrIndexingStatusServiceTest {

    private static final UUID PROJECT = UUID.randomUUID();
    private static final UUID SOURCE = UUID.randomUUID();
    private static final UUID GENERATION = UUID.randomUUID();
    private static final AuthenticatedPrincipal OWNER = new AuthenticatedPrincipal("owner", PrincipalKind.HUMAN, "test");

    private final AdrIndexingAdminService admin = mock(AdrIndexingAdminService.class);
    private final RetrievalCorpusGenerationRepository coverage = mock(RetrievalCorpusGenerationRepository.class);
    private final RetrievalIndexingQueueRepository queue = mock(RetrievalIndexingQueueRepository.class);
    private final EmbeddingQuotaScopeService quota = mock(EmbeddingQuotaScopeService.class);
    private final DocumentChunkRepository chunks = mock(DocumentChunkRepository.class);
    private final CorpusIndexingRunService runs = mock(CorpusIndexingRunService.class);
    private final AdrIndexingStatusService service = new AdrIndexingStatusService(admin, coverage, queue, quota, chunks,
            runs);

    private static RetrievalIndexingQueueRepository.StatusCount count(String status, long value) {
        return new RetrievalIndexingQueueRepository.StatusCount() {
            public String getStatus() { return status; }
            public long getCount() { return value; }
        };
    }

    @Test
    void assemblesCoverageQueueAndQuotaForTheOwnedSource() {
        when(admin.requireOwnedSource(DocumentCorpus.ADR, OWNER, PROJECT, SOURCE)).thenReturn(Source.builder().id(SOURCE).build());
        when(coverage.findCandidate(PROJECT, SOURCE, DocumentCorpus.ADR)).thenReturn(Optional.of(
                RetrievalCorpusGeneration.builder().projectId(PROJECT).sourceRepositoryId(SOURCE)
                        .generationId(GENERATION).status("IN_PROGRESS").targetRevision("c".repeat(40))
                        .chunkerVersion("adr-markdown-v1").vectorSpaceId("vs1:gemini:x:1536:cosine:p")
                        .embeddingModel("gemini-embedding-2").expectedDocuments(85).indexedDocuments(10)
                        .expectedChunks(244).indexedChunks(31).plannedProviderCalls(244)
                        .startedAt(Instant.now()).build()));
        UUID activeGeneration = UUID.randomUUID();
        when(coverage.findActive(PROJECT, SOURCE, DocumentCorpus.ADR)).thenReturn(Optional.of(
                RetrievalCorpusGeneration.builder().generationId(activeGeneration).status("COMPLETE").build()));
        when(chunks.countSuperseded(DocumentCorpus.ADR, PROJECT, SOURCE)).thenReturn(12L);
        when(queue.countByGeneration(GENERATION)).thenReturn(List.of(count("DONE", 10), count("PENDING", 75)));
        when(quota.status()).thenReturn(new EmbeddingQuotaStatus("gemini", "aistudio-free-devlog",
                EmbeddingQuotaState.SUSPENDED, "QUOTA", Instant.now(), Instant.now().plusSeconds(60), false, false,
                1, "QUOTA", "RESOURCE_EXHAUSTED", 429, Instant.now()));

        var status = service.status(OWNER, PROJECT, SOURCE);

        assertThat(status.sourceRepositoryId()).isEqualTo(SOURCE);
        assertThat(status.coverage().indexedChunks()).isEqualTo(31);
        assertThat(status.activeCoverage().generationId()).isEqualTo(activeGeneration);
        assertThat(status.supersededChunks()).isEqualTo(12);
        assertThat(status.coverage().plannedProviderCalls()).isEqualTo(244);
        assertThat(status.queueByStatus()).containsEntry("DONE", 10L).containsEntry("PENDING", 75L);
        assertThat(status.quota().state()).isEqualTo("SUSPENDED");
        assertThat(status.quota().automaticProbeAttempts()).isEqualTo(1);
    }

    @Test
    void noCoverageYetReturnsEmptyQueueWithoutQueryingIt() {
        when(admin.requireOwnedSource(DocumentCorpus.ADR, OWNER, PROJECT, SOURCE)).thenReturn(Source.builder().id(SOURCE).build());
        when(coverage.findCandidate(PROJECT, SOURCE, DocumentCorpus.ADR)).thenReturn(Optional.empty());

        var status = service.status(OWNER, PROJECT, SOURCE);

        assertThat(status.coverage()).isNull();
        assertThat(status.activeCoverage()).isNull();
        assertThat(status.queueByStatus()).isEmpty();
        verifyNoInteractions(queue);
    }

    /** Story 0313: the hint exists for Stories only, so the ADR JSON keeps its fields. */
    @Test
    void onlyStoriesReportThatAnExplicitStartIsRequired() throws Exception {
        when(admin.requireOwnedSource(any(), eq(OWNER), eq(PROJECT), eq(SOURCE)))
                .thenReturn(Source.builder().id(SOURCE).build());
        when(runs.explicitStartRequired(any(), any(), any())).thenReturn(true);
        var json = new tools.jackson.databind.ObjectMapper();

        assertThat(json.writeValueAsString(service.status(DocumentCorpus.ENGINEERING_STORY, OWNER, PROJECT, SOURCE)))
                .contains("\"explicitStartRequired\":true");
        assertThat(json.writeValueAsString(service.status(OWNER, PROJECT, SOURCE)))
                .doesNotContain("explicitStartRequired");
    }

    @Test
    void nonOwnerIsRejectedBeforeAnyRead() {
        when(admin.requireOwnedSource(DocumentCorpus.ADR, OWNER, PROJECT, SOURCE)).thenThrow(new EntityNotFoundException("Project", PROJECT));

        assertThatThrownBy(() -> service.status(OWNER, PROJECT, SOURCE)).isInstanceOf(EntityNotFoundException.class);
        verifyNoInteractions(coverage, queue, quota);
    }

    @Test
    void statusHasNoEmbeddingClientDependency() {
        assertThat(Arrays.stream(AdrIndexingStatusService.class.getDeclaredFields()).map(Field::getType))
                .noneMatch(type -> type.getName().endsWith("EmbeddingClient"));
    }
}
