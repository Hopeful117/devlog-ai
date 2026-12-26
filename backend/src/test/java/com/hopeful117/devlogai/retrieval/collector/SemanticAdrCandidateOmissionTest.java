package com.hopeful117.devlogai.retrieval.collector;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.intent.model.InsightType;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.collector.EvidenceFactory;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextPlan;
import com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker;
import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.AdrOmission;
import com.hopeful117.devlogai.retrieval.config.EmbeddingClientProperties;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalDocumentRepository;
import com.hopeful117.devlogai.retrieval.service.CorpusDigestService;
import com.hopeful117.devlogai.retrieval.space.VectorQueryIsolation;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentityResolver;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceProperties;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;

import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

/** Story 0271 D1: every empty outcome of the ADR semantic channel carries a typed reason. */
class SemanticAdrCandidateOmissionTest {

    private static final UUID PROJECT_ID = UUID.randomUUID();
    private static final UUID SOURCE_ID = UUID.randomUUID();
    private static final String MODEL = "text-embedding-3-small";
    private static final String SCOPE_REVISION = "a".repeat(40);
    private static final String COVERAGE_REVISION = "b".repeat(40);
    private static final VectorSpaceProperties SPACE = new VectorSpaceProperties("legacy", MODEL, "default-v1");
    private static final String SPACE_KEY = "vs1:legacy:text-embedding-3-small:1536:cosine:default-v1";
    private static final String QUESTION = "How should throttled vectorization be handled?";

    private EmbeddingClient embeddingClient;
    private RetrievalDocumentRepository documents;
    private RetrievalCorpusGenerationRepository coverages;
    private CorpusDigestService digests;
    private SemanticRetrievalContextCollector collector;

    @BeforeEach
    void setUp() {
        embeddingClient = mock(EmbeddingClient.class);
        documents = mock(RetrievalDocumentRepository.class);
        coverages = mock(RetrievalCorpusGenerationRepository.class);
        digests = mock(CorpusDigestService.class);
        when(digests.compare(any(), any())).thenAnswer(call -> {
            RetrievalCorpusGeneration generation = call.getArgument(0);
            return SCOPE_REVISION.equals(generation.getTargetRevision())
                    ? CorpusDigestService.Match.IDENTICAL : CorpusDigestService.Match.DIFFERENT;
        });
        collector = new SemanticRetrievalContextCollector(
                embeddingClient, new EmbeddingClientProperties(Duration.ofSeconds(30), MODEL), documents,
                new EvidenceFactory(), coverages, digests, new VectorSpaceIdentityResolver(SPACE),
                VectorQueryIsolation.direct());
        ReflectionTestUtils.setField(collector, "adrSemanticEnabled", true);
        ReflectionTestUtils.setField(collector, "maxResults", 10);
        ReflectionTestUtils.setField(collector, "maxDistance", 0.4f);
    }

    @Test
    void disabledChannelReportsDisabledWithoutAnyLookup() {
        ReflectionTestUtils.setField(collector, "adrSemanticEnabled", false);
        assertOmission(request(QUESTION, scope(SCOPE_REVISION)), AdrOmission.DISABLED);
        verifyNoInteractions(coverages, embeddingClient);
    }

    @Test
    void missingQuestionOrScopeIsReported() {
        assertOmission(request(null, scope(SCOPE_REVISION)), AdrOmission.QUESTION_ABSENT);
        assertOmission(request("  ", scope(SCOPE_REVISION)), AdrOmission.QUESTION_ABSENT);
        assertOmission(request(QUESTION, null), AdrOmission.REVISION_SCOPE_ABSENT);
    }

    @Test
    void missingOrIncompleteCoverageIsReported() {
        when(coverages.findActive(PROJECT_ID, SOURCE_ID, DocumentCorpus.ADR)).thenReturn(Optional.empty());
        when(coverages.findCandidate(PROJECT_ID, SOURCE_ID, DocumentCorpus.ADR)).thenReturn(Optional.empty());
        assertOmission(request(QUESTION, scope(SCOPE_REVISION)), AdrOmission.COVERAGE_ABSENT);

        when(coverages.findCandidate(PROJECT_ID, SOURCE_ID, DocumentCorpus.ADR)).thenReturn(Optional.of(
                coverage("IN_PROGRESS", SCOPE_REVISION, MODEL, SPACE_KEY, AdrMarkdownChunker.VERSION)));
        assertOmission(request(QUESTION, scope(SCOPE_REVISION)), AdrOmission.COVERAGE_NOT_COMPLETE);
        verifyNoInteractions(embeddingClient);
    }

    @Test
    void revisionMismatchCarriesBothRevisionsAndMakesNoProviderCall() {
        stubCoverage(coverage("COMPLETE", COVERAGE_REVISION, MODEL, SPACE_KEY, AdrMarkdownChunker.VERSION));

        var discovery = collector.discoverAdrCandidatesWithDiagnostics(request(QUESTION, scope(SCOPE_REVISION)));

        assertThat(discovery.omission()).isEqualTo(AdrOmission.COVERAGE_REVISION_MISMATCH);
        assertThat(discovery.scopeRevision()).isEqualTo(SCOPE_REVISION);
        assertThat(discovery.coverageRevision()).isEqualTo(COVERAGE_REVISION);
        assertThat(discovery.candidates()).isEmpty();
        verifyNoInteractions(embeddingClient, documents);
    }

    /** Story 0312 AC-7: an index that cannot be compared is not trusted. */
    @Test
    void unavailableDigestIsReportedWithBothRevisionsAndMakesNoProviderCall() {
        stubCoverage(coverage("COMPLETE", COVERAGE_REVISION, MODEL, SPACE_KEY, AdrMarkdownChunker.VERSION));
        doReturn(CorpusDigestService.Match.UNAVAILABLE).when(digests).compare(any(), any());

        var discovery = collector.discoverAdrCandidatesWithDiagnostics(request(QUESTION, scope(SCOPE_REVISION)));

        assertThat(discovery.omission()).isEqualTo(AdrOmission.CORPUS_DIGEST_UNAVAILABLE);
        assertThat(discovery.coverageRevision()).isEqualTo(COVERAGE_REVISION);
        verifyNoInteractions(embeddingClient, documents);
    }

    /** Story 0312: an activation during the request is searched once more with the same vector. */
    @Test
    void replacedGenerationIsSearchedOnceMoreWithoutASecondProviderCall() {
        var first = coverage("COMPLETE", SCOPE_REVISION, MODEL, SPACE_KEY, AdrMarkdownChunker.VERSION);
        var second = coverage("COMPLETE", SCOPE_REVISION, MODEL, SPACE_KEY, AdrMarkdownChunker.VERSION);
        when(coverages.findActive(PROJECT_ID, SOURCE_ID, DocumentCorpus.ADR))
                .thenReturn(Optional.of(first), Optional.of(second));
        stubEmbedding();
        var hit = mock(RetrievalDocumentRepository.DocumentVectorHit.class);
        when(hit.getSourceId()).thenReturn(UUID.randomUUID());
        when(hit.getSourcePath()).thenReturn("docs/decisions/ADR-080.md");
        when(documents.findCorpusCandidates(any(), any(), any(), any(), eq(second.getGenerationId()), any(), any(),
                any(), any(), anyInt(), anyInt(), anyDouble())).thenReturn(List.of(hit));

        var discovery = collector.discoverAdrCandidatesWithDiagnostics(request(QUESTION, scope(SCOPE_REVISION)));

        assertThat(discovery.omission()).isNull();
        assertThat(discovery.candidates()).hasSize(1);
        verify(embeddingClient, times(1)).embed(anyList(), anyString(), any());
    }

    @Test
    void emptyResultIsNoCandidateOnlyWhileTheGenerationIsActive() {
        stubCompleteCoverage();
        stubEmbedding();
        var stable = collector.discoverAdrCandidatesWithDiagnostics(request(QUESTION, scope(SCOPE_REVISION)));
        assertThat(stable.omission()).isNull();
        assertThat(stable.candidates()).isEmpty();

        when(coverages.findActive(PROJECT_ID, SOURCE_ID, DocumentCorpus.ADR)).thenAnswer(call -> Optional.of(
                coverage("COMPLETE", SCOPE_REVISION, MODEL, SPACE_KEY, AdrMarkdownChunker.VERSION)));
        assertOmission(request(QUESTION, scope(SCOPE_REVISION)), AdrOmission.ACTIVE_GENERATION_CHANGED);
    }

    @Test
    void modelSpaceOrChunkerMismatchIsReportedAsVectorSpaceMismatch() {
        for (RetrievalCorpusGeneration mismatch : List.of(
                coverage("COMPLETE", SCOPE_REVISION, "other-model", SPACE_KEY, AdrMarkdownChunker.VERSION),
                coverage("COMPLETE", SCOPE_REVISION, MODEL, "vs1:other", AdrMarkdownChunker.VERSION),
                coverage("COMPLETE", SCOPE_REVISION, MODEL, SPACE_KEY, "other-chunker"))) {
            stubCoverage(mismatch);
            assertOmission(request(QUESTION, scope(SCOPE_REVISION)), AdrOmission.VECTOR_SPACE_MISMATCH);
        }
        verifyNoInteractions(embeddingClient);
    }

    @Test
    void contentGuardHitIsReportedWithoutEmbedding() {
        stubCompleteCoverage();
        assertOmission(request("ask jane.doe@example.org about throttling", scope(SCOPE_REVISION)),
                AdrOmission.CONTENT_GUARD_BLOCKED);
        verifyNoInteractions(embeddingClient);
    }

    @Test
    void embeddingFailuresAreReportedAsQueryEmbeddingUnavailable() {
        stubCompleteCoverage();
        when(embeddingClient.embed(anyList(), anyString(), any())).thenReturn(Optional.empty());
        assertOmission(request(QUESTION, scope(SCOPE_REVISION)), AdrOmission.QUERY_EMBEDDING_UNAVAILABLE);

        reset(embeddingClient);
        when(embeddingClient.embed(anyList(), anyString(), any())).thenThrow(new IllegalStateException("down"));
        assertOmission(request(QUESTION, scope(SCOPE_REVISION)), AdrOmission.QUERY_EMBEDDING_UNAVAILABLE);
        verifyNoInteractions(documents);
    }

    @Test
    void vectorQueryFailureIsReported() {
        stubCompleteCoverage();
        stubEmbedding();
        when(documents.findCorpusCandidates(any(), any(), any(), any(), any(), any(), any(), any(), any(),
                anyInt(), anyInt(), anyDouble())).thenThrow(new IllegalStateException("pgvector"));
        assertOmission(request(QUESTION, scope(SCOPE_REVISION)), AdrOmission.VECTOR_QUERY_FAILED);
    }

    @Test
    void successfulQueryHasNoOmissionAndTheLegacyMethodReturnsTheSameCandidates() {
        stubCompleteCoverage();
        stubEmbedding();
        var hit = mock(RetrievalDocumentRepository.DocumentVectorHit.class);
        UUID adrId = UUID.randomUUID();
        when(hit.getSourceId()).thenReturn(adrId);
        when(hit.getSourcePath()).thenReturn("docs/decisions/ADR-080.md");
        when(hit.getDistance()).thenReturn(0.12);
        when(documents.findCorpusCandidates(any(), any(), any(), any(), any(), any(), any(), any(), any(),
                anyInt(), anyInt(), anyDouble())).thenReturn(List.of(hit));

        var discovery = collector.discoverAdrCandidatesWithDiagnostics(request(QUESTION, scope(SCOPE_REVISION)));

        assertThat(discovery.omission()).isNull();
        assertThat(discovery.candidates()).extracting(SemanticRetrievalContextCollector.AdrCandidate::path)
                .containsExactly("docs/decisions/ADR-080.md");
        assertThat(collector.discoverAdrCandidates(request(QUESTION, scope(SCOPE_REVISION))))
                .isEqualTo(discovery.candidates());
    }

    private void assertOmission(ContextRequest request, AdrOmission expected) {
        var discovery = collector.discoverAdrCandidatesWithDiagnostics(request);
        assertThat(discovery.omission()).isEqualTo(expected);
        assertThat(discovery.candidates()).isEmpty();
    }

    private void stubCompleteCoverage() {
        stubCoverage(coverage("COMPLETE", SCOPE_REVISION, MODEL, SPACE_KEY, AdrMarkdownChunker.VERSION));
    }

    private void stubCoverage(RetrievalCorpusGeneration coverage) {
        when(coverages.findActive(PROJECT_ID, SOURCE_ID, DocumentCorpus.ADR)).thenReturn(Optional.of(coverage));
    }

    private void stubEmbedding() {
        when(embeddingClient.embed(anyList(), anyString(), any()))
                .thenReturn(Optional.of(new EmbeddingResponse(List.of(new float[1536]), MODEL, 1536, "legacy",
                        MODEL, MODEL, null, "REQUEST_TARGET", "diagnostic-only", "default-v1")));
    }

    private static RetrievalCorpusGeneration coverage(
            String status, String revision, String model, String space, String chunker) {
        return RetrievalCorpusGeneration.builder()
                .projectId(PROJECT_ID).sourceRepositoryId(SOURCE_ID).corpus(DocumentCorpus.ADR).generationId(UUID.randomUUID())
                .targetRevision(revision).embeddingModel(model).vectorSpaceId(space).chunkerVersion(chunker)
                .status(status).build();
    }

    private static RepositoryRevisionScope scope(String revision) {
        return new RepositoryRevisionScope(PROJECT_ID, SOURCE_ID, revision, null,
                RepositoryRevisionScope.SOURCE_ANALYSIS_TARGET);
    }

    private static ContextRequest request(String question, RepositoryRevisionScope scope) {
        AnalysisContext analysisContext = new AnalysisContext(
                new AnalysisContext.ProjectSnapshot(PROJECT_ID, "Test Project", "test-project", "A test project",
                        ProjectStatus.ACTIVE),
                new AnalysisContext.AnalysisSnapshot(UUID.randomUUID(), AnalysisType.ARCHITECTURE_REVIEW,
                        "test-intent", "v1", AnalysisStatus.IN_PROGRESS, Instant.now(), null, Instant.EPOCH),
                null, List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of());
        IntentDefinition intent = new IntentDefinition("test-intent", "v1", "objective",
                List.of(InsightType.ARCHITECTURE_DESCRIPTION), List.of("grounded"), Map.of("type", "object"),
                "test-prompt", List.of("architecture-v1"));
        return new ContextRequest(analysisContext, intent, null, List.of(),
                new ContextPlan("test-v1", List.of(), Map.of(), List.of(), 1, List.of()),
                new RepositoryContext.ContextBudget(20, 500, 10, 2000), scope, question);
    }

    @Test
    void chunkHitsAreParsedBestFirstBoundedAndTolerateMalformedEntries() {  // Story 0276 D1
        var hits = SemanticRetrievalContextCollector.parseChunkHits("4:aa:0.1,bad,7:bb:x,2:cc:0.2,9:dd:0.3");
        assertThat(hits).extracting(SemanticRetrievalContextCollector.ChunkHit::ordinal).containsExactly(4, 2);
        assertThat(hits.getFirst().chunkHash()).isEqualTo("aa");
        assertThat(SemanticRetrievalContextCollector.parseChunkHits(null)).isEmpty();
        assertThat(SemanticRetrievalContextCollector.parseChunkHits("")).isEmpty();
        assertThat(new SemanticRetrievalContextCollector.AdrCandidate(null, "p", 0.1).chunks()).isEmpty();
    }
}
