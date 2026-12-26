package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.projectcontext.ProjectContextSnapshot.EngineeringStorySnapshot;
import com.hopeful117.devlogai.repositorycontext.AdrStatusParser;
import com.hopeful117.devlogai.repositorycontext.AdrDocumentDiscoveryIndex;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentBudgetPolicy;
import com.hopeful117.devlogai.repositorycontext.DocumentPriorityComparator;
import com.hopeful117.devlogai.repositorycontext.DocumentReferenceExtractor;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextPlan;
import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.config.EmbeddingClientProperties;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector;
import com.hopeful117.devlogai.retrieval.event.AdrDocumentProcessedEvent;
import com.hopeful117.devlogai.retrieval.listener.RetrievalIndexingEventListener;
import com.hopeful117.devlogai.retrieval.repository.RetrievalDocumentRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.service.RetrievalDocumentIndexingServiceImpl;
import com.hopeful117.devlogai.retrieval.service.RepositoryDocumentInventory;
import com.hopeful117.devlogai.repositorycontext.ranking.RetrievalFusionService;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import org.junit.jupiter.api.BeforeEach;
import org.springframework.context.ApplicationEventPublisher;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.LinkedHashSet;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.atLeastOnce;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.lenient;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.spy;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.verifyNoMoreInteractions;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class DocumentBodyCollectorTest {

    @Mock private SecureRepositoryContentReader contentReader;
    @Mock private SourceRepository sourceRepository;
    @Mock private WorkspaceManager workspaceManager;
    @Mock private EngineeringStoryRepository storyRepository;
    @Mock private DocumentReferenceExtractor referenceExtractor;
    @Mock private DocumentBudgetPolicy budgetPolicy;
    @Mock private ApplicationEventPublisher eventPublisher;
    @Mock private AdrDocumentDiscoveryIndex adrDiscoveryIndex;

    private DocumentPriorityComparator priorityComparator;
    private DocumentBodyCollector collector;
    private SynchronizedWorkspace workspace;

    private static final UUID PROJECT_ID = UUID.randomUUID();
    private static final UUID SOURCE_ID = UUID.randomUUID();
    private static final String REVISION = "abc123";
    private static final String STORY_PATH = "docs/stories/0119/story.md";

    @BeforeEach
    void setUp() {
        priorityComparator = spy(new DocumentPriorityComparator());
        collector = new DocumentBodyCollector(
                contentReader, sourceRepository, workspaceManager, storyRepository,
                referenceExtractor, new AdrStatusParser(), budgetPolicy,
                priorityComparator, new EvidenceFactory(), eventPublisher, adrDiscoveryIndex);
        lenient().when(budgetPolicy.maxCharactersPerDocument()).thenReturn(4000);
        lenient().when(budgetPolicy.maxSelectedDocuments()).thenReturn(5);
        lenient().when(budgetPolicy.maxTotalCharacters()).thenReturn(12000);
    }

    @Test
    void skipsWhenNoRevisionScope() {
        assertTrue(collector.collect(createContextRequest(createStory(), null)).isEmpty());
    }

    @Test
    void skipsWhenNoStories() {
        ContextRequest request = new ContextRequest(
                createAnalysisContext(List.of()), createIntent(), null, List.of(),
                new ContextPlan("v1", List.of(), Map.of(), List.of(), 0, List.of()),
                new RepositoryContext.ContextBudget(60, 500, 20, 6000), createScope());

        assertTrue(collector.collect(request).isEmpty());
    }

    @Test
    void discoversAndMaterializesQuestionMatchedAdrWithoutEngineeringStory() {
        prepareWorkspace(null);
        stubDocuments(Map.of(adrPath(67), acceptedAdr(67)), Set.of(),
                references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace),
                eq("How are proposals promoted?")))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(
                        List.of(new AdrDocumentDiscoveryIndex.Hit(adrPath(67), "067", 950)),
                        true, null, true, 2));
        ContextRequest request = new ContextRequest(
                createAnalysisContext(List.of()), createIntent(), null, List.of(),
                new ContextPlan("v1", List.of(), Map.of(), List.of(), 0, List.of()),
                new RepositoryContext.ContextBudget(60, 500, 20, 6000),
                createScope(), "How are proposals promoted?");

        List<RepositoryEvidence> result = collector.collect(request);

        assertEquals(List.of(adrPath(67)), paths(result));
        assertEquals("QUESTION", result.getFirst().extractionMetadata().get("discoveryModes"));
        assertEquals("950", result.getFirst().extractionMetadata().get("questionDiscoveryRelevance"));
        assertEquals(REVISION, result.getFirst().content().revision());
        verify(contentReader).read(workspace, adrPath(67), 4000);
        verify(eventPublisher, never()).publishEvent(any(AdrDocumentProcessedEvent.class));
    }

    @Test
    void questionOnlyDiscoveryDoesNotReachEmbeddingClientThroughDocumentEvent() {
        prepareWorkspace(null);
        stubDocuments(Map.of(adrPath(67), acceptedAdr(67)), Set.of(),
                references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace),
                eq("How are proposals promoted?")))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(
                        List.of(new AdrDocumentDiscoveryIndex.Hit(adrPath(67), "067", 950)),
                        true, null, true, 2));

        ContextRequest request = new ContextRequest(
                createAnalysisContext(List.of()), createIntent(), null, List.of(),
                new ContextPlan("v1", List.of(), Map.of(), List.of(), 0, List.of()),
                new RepositoryContext.ContextBudget(60, 500, 20, 6000),
                createScope(), "How are proposals promoted?");

        List<RepositoryEvidence> result = collector.collect(request);

        assertEquals(List.of(adrPath(67)), paths(result));
        verifyNoInteractions(eventPublisher);
    }

    @Test
    void questionAndStoryRelationDeduplicateOnCanonicalDocumentIdentity() {
        prepareWorkspace(null);
        stubDocuments(Map.of(STORY_PATH, "story", adrPath(67), acceptedAdr(67)),
                Set.of(), references(Set.of("67"), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace),
                eq("How are proposals promoted?")))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(
                        List.of(new AdrDocumentDiscoveryIndex.Hit(adrPath(67), "067", 950)),
                        true, null, true, 2));
        ContextRequest request = new ContextRequest(
                createAnalysisContext(List.of(createStory())), createIntent(), null, List.of(),
                new ContextPlan("v1", List.of(), Map.of(), List.of(), 0, List.of()),
                new RepositoryContext.ContextBudget(60, 500, 20, 6000),
                createScope(), "How are proposals promoted?");

        List<RepositoryEvidence> result = collector.collect(request);
        RepositoryEvidence adr = result.stream()
                .filter(evidence -> evidence.provenance().originatingFile().equals(adrPath(67)))
                .findFirst().orElseThrow();

        assertEquals(1, result.stream()
                .filter(evidence -> evidence.provenance().originatingFile().equals(adrPath(67)))
                .count());
        assertEquals("RELATION,QUESTION", adr.extractionMetadata().get("discoveryModes"));
        verifyNoInteractions(eventPublisher);
    }

    @Test
    void fusesLexicalAndSemanticAdrRanksBeforeApplyingFiveDocumentCap() {
        prepareWorkspace(null);
        List<AdrDocumentDiscoveryIndex.Hit> lexicalHits = java.util.stream.IntStream.rangeClosed(1, 6)
                .mapToObj(number -> new AdrDocumentDiscoveryIndex.Hit(
                        adrPath(number), String.format("%03d", number), 1000 - number))
                .toList();
        Map<String, String> documents = new java.util.HashMap<>();
        lexicalHits.forEach(hit -> documents.put(hit.path(), acceptedAdr(Integer.parseInt(hit.adrNumber()))));
        stubDocuments(documents, Set.of(), references(Set.of("1", "2", "3", "4", "5", "6"), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace),
                eq("Which ADR answers this?")))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(
                        lexicalHits, true, null, true, 6));

        SemanticRetrievalContextCollector semanticCollector =
                org.mockito.Mockito.mock(SemanticRetrievalContextCollector.class);
        String semanticWinnerPath = adrPath(6);
        UUID semanticWinnerId = RepositoryDocumentInventory.canonicalSourceId(
                PROJECT_ID, SOURCE_ID, semanticWinnerPath);
        when(semanticCollector.discoverCandidates(eq(DocumentCorpus.ADR), any(), any()))
                .thenReturn(new SemanticRetrievalContextCollector.AdrCandidateDiscovery(
                        List.of(new SemanticRetrievalContextCollector.AdrCandidate(
                                semanticWinnerId, semanticWinnerPath, 0.01)), null, null, null));
        collector = new DocumentBodyCollector(
                contentReader, sourceRepository, workspaceManager, storyRepository,
                referenceExtractor, new AdrStatusParser(), budgetPolicy,
                priorityComparator, new EvidenceFactory(), adrDiscoveryIndex,
                semanticCollector, new RetrievalFusionService(1.0, 1.0));

        ContextRequest request = new ContextRequest(
                createAnalysisContext(List.of()), createIntent(), null, List.of(),
                new ContextPlan("v1", List.of(), Map.of(), List.of(), 0, List.of()),
                new RepositoryContext.ContextBudget(60, 500, 20, 6000),
                createScope(), "Which ADR answers this?");

        List<RepositoryEvidence> result = collector.collect(request);

        assertEquals(5, result.size());
        assertTrue(paths(result).contains(semanticWinnerPath));
        RepositoryEvidence winner = result.stream()
                .filter(evidence -> evidence.provenance().originatingFile().equals(semanticWinnerPath))
                .findFirst().orElseThrow();
        assertTrue(winner.extractionMetadata().containsKey("adrHybridRrfScore"));
        // Story 0271 D5: both question channels found it; the Story references it too.
        assertEquals("STORY_RELATION,QUESTION_LEXICAL,QUESTION_SEMANTIC",
                winner.extractionMetadata().get("discoveryChannels"));
        assertEquals("STORY_RELATION,QUESTION_LEXICAL", result.stream()
                .filter(evidence -> evidence.provenance().originatingFile().equals(adrPath(1)))
                .findFirst().orElseThrow().extractionMetadata().get("discoveryChannels"));
    }

    @Test
    void questionDrivenCollectionReturnsATextFreeAdrDiscoveryTrace() {  // Story 0272 D2
        String question = "Which ADR answers this?";
        prepareWorkspace(null);
        stubDocuments(Map.of(adrPath(67), acceptedAdr(67), adrPath(80), acceptedAdr(80)), Set.of(),
                references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace), eq(question)))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(
                        List.of(new AdrDocumentDiscoveryIndex.Hit(adrPath(67), "067", 900)), true, null, true, 2));
        SemanticRetrievalContextCollector semanticCollector =
                org.mockito.Mockito.mock(SemanticRetrievalContextCollector.class);
        UUID adr80 = RepositoryDocumentInventory.canonicalSourceId(PROJECT_ID, SOURCE_ID, adrPath(80));
        when(semanticCollector.discoverCandidates(eq(DocumentCorpus.ADR), any(), any()))
                .thenReturn(new SemanticRetrievalContextCollector.AdrCandidateDiscovery(
                        List.of(new SemanticRetrievalContextCollector.AdrCandidate(adr80, adrPath(80), 0.18)),
                        null, null, null));
        collector = withSemantic(semanticCollector);

        var trace = collector.collectWithDiagnostics(questionRequest(question)).adrDiscovery();

        assertEquals(List.of(adrPath(67)), trace.lexical());
        assertEquals(adrPath(80), trace.semantic().getFirst().path());
        assertEquals(0.18, trace.semantic().getFirst().distance());
        assertTrue(trace.fused().containsAll(List.of(adrPath(67), adrPath(80))));
        assertEquals(Set.of(adrPath(67), adrPath(80)), Set.copyOf(trace.admitted()));
    }

    @Test
    void storyOnlyCollectionHasNoAdrDiscoveryTrace() {  // Story 0272 D2
        prepareWorkspace(null);
        stubDocuments(Map.of(STORY_PATH, "story", adrPath(67), acceptedAdr(67)),
                Set.of(), references(Set.of("67"), Set.of(), false));

        assertNull(collector.collectWithDiagnostics(createContextRequest(createStory(), createScope())).adrDiscovery());
    }

    @Test
    void semanticRevisionMismatchIsReportedAsContentFreeWarningWithBothRevisions() {  // Story 0271 AC2, AC4
        String question = "How should throttled vectorization be handled?";
        prepareWorkspace(null);
        stubDocuments(Map.of(), Set.of(), references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace), eq(question)))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(List.of(), true, null, true, 0));
        SemanticRetrievalContextCollector semanticCollector =
                org.mockito.Mockito.mock(SemanticRetrievalContextCollector.class);
        String coverageRevision = "e".repeat(40);
        when(semanticCollector.discoverCandidates(eq(DocumentCorpus.ADR), any(), any()))
                .thenReturn(new SemanticRetrievalContextCollector.AdrCandidateDiscovery(List.of(),
                        SemanticRetrievalContextCollector.AdrOmission.COVERAGE_REVISION_MISMATCH,
                        REVISION, coverageRevision));
        collector = withSemantic(semanticCollector);

        var result = collector.collectWithDiagnostics(questionRequest(question));

        assertEquals(List.of("ADR_SEMANTIC_DISCOVERY_OMITTED:COVERAGE_REVISION_MISMATCH:scopeRevision="
                + REVISION + ":coverageRevision=" + coverageRevision), result.warnings());
        assertTrue(result.warnings().stream().noneMatch(warning -> warning.contains("throttled")));
        assertTrue(collector.collect(questionRequest(question)).isEmpty());
    }

    @Test
    void disabledSemanticChannelProducesNoWarning() {  // Story 0271 AC2, P2
        String question = "Which ADR answers this?";
        prepareWorkspace(null);
        stubDocuments(Map.of(), Set.of(), references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace), eq(question)))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(List.of(), true, null, true, 0));
        SemanticRetrievalContextCollector semanticCollector =
                org.mockito.Mockito.mock(SemanticRetrievalContextCollector.class);
        when(semanticCollector.discoverCandidates(eq(DocumentCorpus.ADR), any(), any()))
                .thenReturn(new SemanticRetrievalContextCollector.AdrCandidateDiscovery(List.of(),
                        SemanticRetrievalContextCollector.AdrOmission.DISABLED, null, null));
        collector = withSemantic(semanticCollector);

        assertTrue(collector.collectWithDiagnostics(questionRequest(question)).warnings().isEmpty());
    }

    @Test
    void lexicalOmissionIsReportedAsWarning() {  // Story 0271 AC3
        String question = "Which ADR answers this?";
        prepareWorkspace(null);
        stubDocuments(Map.of(), Set.of(), references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace), eq(question)))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(List.of(), false, "ADR_INDEX_BUILD_TIMEOUT", false, 0));

        var result = collector.collectWithDiagnostics(questionRequest(question));

        assertEquals(List.of("ADR_LEXICAL_DISCOVERY_OMITTED:ADR_INDEX_BUILD_TIMEOUT"), result.warnings());
    }

    @Test
    void warningCodesAreSanitizedAndBounded() {  // Story 0271 AC4
        assertEquals("UNKNOWN", DocumentBodyCollector.warningCode(null));
        assertEquals("a_b_c", DocumentBodyCollector.warningCode("a b/c"));
        assertEquals(64, DocumentBodyCollector.warningCode("x".repeat(200)).length());
        assertNull(DocumentBodyCollector.semanticOmissionWarning("X", null));
        assertEquals("ADR_SEMANTIC_DISCOVERY_OMITTED:COVERAGE_NOT_COMPLETE",
                DocumentBodyCollector.semanticOmissionWarning("ADR_SEMANTIC_DISCOVERY_OMITTED",
                        new SemanticRetrievalContextCollector.AdrCandidateDiscovery(List.of(),
                                SemanticRetrievalContextCollector.AdrOmission.COVERAGE_NOT_COMPLETE, null, null)));
    }

    // --- Story 0273 ---

    @Test
    void deployedBudgetSharesTheTotalBetweenAdmittedAdrs() {  // Story 0273 D1, Story 0274 D2
        String question = "Which ADR answers this?";
        lenient().when(budgetPolicy.maxCharactersPerDocument()).thenReturn(20000);
        lenient().when(budgetPolicy.maxTotalCharacters()).thenReturn(25000);
        prepareWorkspace(null);
        stubDocuments(Map.of(adrPath(1), "a".repeat(15000), adrPath(2), "b".repeat(16000),
                adrPath(3), "c".repeat(3000)), Set.of(), references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace), eq(question)))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(List.of(
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(1), "001", 900),
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(2), "002", 800),
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(3), "003", 700)), true, null, true, 3));

        var trace = collector.collectWithDiagnostics(questionRequest(question)).adrDiscovery();

        // 25000 / 3 = 8333 each; the short ADR-003 fits whole in the last share.
        assertEquals(Map.of(adrPath(1), "ADMITTED_TRUNCATED", adrPath(2), "ADMITTED_TRUNCATED",
                adrPath(3), "ADMITTED"), trace.admissions());
        assertEquals(List.of(adrPath(1), adrPath(2), adrPath(3)), trace.admitted());
    }

    @Test
    void fusionUsesOnlyTheLexicalTopNButKeepsEveryLexicalMatchAsCandidate() {  // Story 0273 D2
        String question = "Which ADR answers this?";
        prepareWorkspace(null);
        Map<String, String> documents = new java.util.HashMap<>();
        List<AdrDocumentDiscoveryIndex.Hit> hits = new ArrayList<>();
        for (int number = 1; number <= 4; number++) {
            documents.put(adrPath(number), acceptedAdr(number));
            hits.add(new AdrDocumentDiscoveryIndex.Hit(adrPath(number), "%03d".formatted(number), 1000 - number));
        }
        stubDocuments(documents, Set.of(), references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace), eq(question)))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(hits, true, null, true, 4));
        SemanticRetrievalContextCollector semanticCollector =
                org.mockito.Mockito.mock(SemanticRetrievalContextCollector.class);
        when(semanticCollector.discoverCandidates(eq(DocumentCorpus.ADR), any(), any()))
                .thenReturn(semanticFound(List.of(semanticHit(4, 0.35))));

        DocumentBodyCollector full = withSemantic(semanticCollector);
        full.fusionLexicalDepth = 0;
        DocumentBodyCollector bounded = withSemantic(semanticCollector);
        bounded.fusionLexicalDepth = 2;
        // Story 0278: this test is about the lexical depth; it keeps the Story 0273 equal weights.
        for (DocumentBodyCollector equal : List.of(full, bounded)) {
            equal.adrFusionLexicalWeight = 1.0;
            equal.adrFusionSemanticWeight = 1.0;
        }

        // ADR-004: lexical rank 4 + semantic rank 1. With depth 2 its lexical rank no longer counts.
        assertTrue(rrfScore(full.collect(questionRequest(question)), adrPath(4)) > 50);
        List<RepositoryEvidence> result = bounded.collect(questionRequest(question));
        assertEquals(50, rrfScore(result, adrPath(4)));
        // ADR-003 is beyond the depth: no fused score, but still a candidate and admitted.
        assertTrue(paths(result).contains(adrPath(3)));
        assertFalse(result.stream().filter(evidence -> evidence.provenance().originatingFile().equals(adrPath(3)))
                .findFirst().orElseThrow().extractionMetadata().containsKey("adrHybridRrfScore"));
    }

    @Test
    void confidentTopSemanticHitReplacesTheLowestRankedAdmittedAdr() {  // Story 0273 D3
        lenient().when(budgetPolicy.maxSelectedDocuments()).thenReturn(2);
        String question = "Which ADR answers this?";
        prepareWorkspace(null);
        stubDocuments(Map.of(adrPath(1), acceptedAdr(1), adrPath(2), acceptedAdr(2), adrPath(9), acceptedAdr(9)),
                Set.of(), references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace), eq(question)))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(List.of(
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(1), "001", 900),
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(2), "002", 800)), true, null, true, 2));
        SemanticRetrievalContextCollector semanticCollector =
                org.mockito.Mockito.mock(SemanticRetrievalContextCollector.class);
        // ADR-009: semantic only, rank 1, distance 0.20 -> fused 50, behind ADR-001/002 (lexical + semantic).
        when(semanticCollector.discoverCandidates(eq(DocumentCorpus.ADR), any(), any()))
                .thenReturn(semanticFound(List.of(semanticHit(9, 0.20), semanticHit(1, 0.30), semanticHit(2, 0.31))));

        DocumentBodyCollector floor = withSemantic(semanticCollector);
        var result = floor.collectWithDiagnostics(questionRequest(question));
        assertEquals(List.of(adrPath(1), adrPath(9)), result.adrDiscovery().admitted());
        assertTrue(result.adrDiscovery().semanticFloorApplied());

        DocumentBodyCollector off = withSemantic(semanticCollector);
        off.semanticFloorDistance = 0;
        var offResult = off.collectWithDiagnostics(questionRequest(question));
        assertEquals(List.of(adrPath(1), adrPath(2)), offResult.adrDiscovery().admitted());
        assertFalse(offResult.adrDiscovery().semanticFloorApplied());

        DocumentBodyCollector strict = withSemantic(semanticCollector);
        strict.semanticFloorDistance = 0.10;  // ADR-009 at 0.20 is not confident enough
        assertEquals(List.of(adrPath(1), adrPath(2)),
                strict.collectWithDiagnostics(questionRequest(question)).adrDiscovery().admitted());
    }

    // --- Story 0276: chunk-aware excerpts ---

    private static final String LONG_ADR = AdrExcerptBuilderTest.adr().replace("Accepted", "**ACCEPTED**");
    private boolean excerptSwitchOff;

    private record ExcerptScenario(RepositoryContextCollector.CollectionResult result, RepositoryEvidence adr) {}

    private ExcerptScenario runExcerptScenario(boolean lexical, List<SemanticRetrievalContextCollector.ChunkHit> hits,
                                               boolean semantic) {
        String question = "How are excerpts admitted?";
        prepareWorkspace(null);
        stubDocuments(Map.of(adrPath(900), LONG_ADR), Set.of(), references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace), eq(question)))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(lexical
                        ? List.of(new AdrDocumentDiscoveryIndex.Hit(adrPath(900), "900", 900, 3))
                        : List.of(), true, null, true, 4));
        SemanticRetrievalContextCollector semanticCollector =
                org.mockito.Mockito.mock(SemanticRetrievalContextCollector.class);
        List<SemanticRetrievalContextCollector.AdrCandidate> candidates = semantic
                ? List.of(new SemanticRetrievalContextCollector.AdrCandidate(
                        RepositoryDocumentInventory.canonicalSourceId(PROJECT_ID, SOURCE_ID, adrPath(900)),
                        adrPath(900), 0.2, hits))
                : List.of();
        when(semanticCollector.discoverCandidates(eq(DocumentCorpus.ADR), any(), any())).thenReturn(semanticFound(candidates));
        DocumentBodyCollector excerptCollector = withSemantic(semanticCollector);
        excerptCollector.adrExcerptEnabled = !excerptSwitchOff;
        var result = excerptCollector.collectWithDiagnostics(questionRequest(question));
        RepositoryEvidence adr = result.evidence().stream()
                .filter(evidence -> adrPath(900).equals(evidence.provenance().originatingFile()))
                .findFirst().orElseThrow();
        return new ExcerptScenario(result, adr);
    }

    private List<SemanticRetrievalContextCollector.ChunkHit> lastChunkHit() {
        var chunks = com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker.chunk("900", LONG_ADR);
        var last = chunks.getLast();
        return List.of(new SemanticRetrievalContextCollector.ChunkHit(last.ordinal(), last.chunkHash(), 0.2));
    }

    @Test
    void oversizedSemanticAdrIsAdmittedAsHeaderPlusMatchedChunk() {  // Story 0276 AC2, AC5, AC6
        var scenario = runExcerptScenario(false, lastChunkHit(), true);
        int last = lastChunkHit().getFirst().ordinal();

        var content = scenario.adr().content();
        assertEquals(RepositoryEvidenceContent.Status.TRUNCATED, content.status());
        assertEquals("EXCERPT:chunks=" + last, content.reason());
        assertTrue(content.text().length() <= 4000);
        assertTrue(content.text().contains("## Amendment D9"));
        assertFalse(content.text().contains("## Context"));
        assertEquals("ACCEPTED", scenario.adr().extractionMetadata().get("documentStatus"));

        var trace = scenario.result().adrDiscovery();
        assertEquals(DocumentBodyCollector.ADMISSION_ADMITTED_EXCERPT, trace.admissions().get(adrPath(900)));
        assertEquals(4000, trace.shares().get(adrPath(900)));
        assertEquals(2, trace.excerpts().get(adrPath(900)).size());
        var lastChunk = com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker.chunk("900", LONG_ADR).getLast();
        int start = AdrExcerptBuilderTest.chars(LONG_ADR, lastChunk.startByte());
        int end = AdrExcerptBuilderTest.chars(LONG_ADR, lastChunk.endByte());
        // Story 0277 D3: the traced chunk carries its verified character range.
        assertEquals(List.of(new com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.ChunkTrace(last, 0.2, start, end)),
                trace.semantic().getFirst().chunks());
    }

    @Test
    void lexicalOnlyOrHitlessAdrKeepsThePrefix() {  // Story 0276 AC3
        for (var scenario : List.of(runExcerptScenario(true, lastChunkHit(), false),
                runExcerptScenario(false, List.of(), true))) {
            var content = scenario.adr().content();
            assertEquals("CONTENT_TRUNCATED", content.reason());
            assertEquals(LONG_ADR.substring(0, 4000), content.text());
            assertEquals(DocumentBodyCollector.ADMISSION_ADMITTED_TRUNCATED,
                    scenario.result().adrDiscovery().admissions().get(adrPath(900)));
            assertTrue(scenario.result().adrDiscovery().excerpts().isEmpty());
        }
    }

    @Test
    void disabledExcerptSwitchRestoresPrefixAdmission() {  // Story 0277 D2, AC3
        excerptSwitchOff = true;
        try {
            var scenario = runExcerptScenario(false, lastChunkHit(), true);
            assertEquals("CONTENT_TRUNCATED", scenario.adr().content().reason());
            assertEquals(LONG_ADR.substring(0, 4000), scenario.adr().content().text());
            assertEquals(DocumentBodyCollector.ADMISSION_ADMITTED_TRUNCATED,
                    scenario.result().adrDiscovery().admissions().get(adrPath(900)));
            assertTrue(scenario.result().adrDiscovery().excerpts().isEmpty());
            // Story 0277 D3: chunk ranges are traced whatever the switch.
            assertTrue(scenario.result().adrDiscovery().semantic().getFirst().chunks().getFirst().start() > 0);
        } finally {
            excerptSwitchOff = false;
        }
    }

    @Test
    void chunkHashMismatchKeepsThePrefix() {  // Story 0276 AC3
        int last = lastChunkHit().getFirst().ordinal();
        var scenario = runExcerptScenario(false,
                List.of(new SemanticRetrievalContextCollector.ChunkHit(last, "0".repeat(64), 0.2)), true);
        assertEquals("CONTENT_TRUNCATED", scenario.adr().content().reason());
        assertEquals(LONG_ADR.substring(0, 4000), scenario.adr().content().text());
    }

    // --- Story 0278: ADR semantic fusion weight ---

    private List<String> admittedWithAdrWeights(double lexicalWeight, double semanticWeight) {
        String question = "Which ADR answers this?";
        prepareWorkspace(null);
        Map<String, String> documents = new java.util.HashMap<>();
        for (int number : List.of(1, 2, 3, 11, 12, 13)) documents.put(adrPath(number), acceptedAdr(number));
        stubDocuments(documents, Set.of(), references(Set.of(), Set.of(), false));
        // Lexical-only ADR-001..003 (eligible, ranks 1-3); semantic-only ADR-011..013 (ranks 1-3).
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace), eq(question)))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(List.of(
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(1), "001", 900),
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(2), "002", 800),
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(3), "003", 700)), true, null, true, 3));
        SemanticRetrievalContextCollector semanticCollector =
                org.mockito.Mockito.mock(SemanticRetrievalContextCollector.class);
        when(semanticCollector.discoverCandidates(eq(DocumentCorpus.ADR), any(), any())).thenReturn(semanticFound(List.of(
                semanticHit(11, 0.31), semanticHit(12, 0.32), semanticHit(13, 0.33))));
        DocumentBodyCollector weighted = withSemantic(semanticCollector);
        weighted.semanticFloorDistance = 0;
        weighted.adrFusionLexicalWeight = lexicalWeight;
        weighted.adrFusionSemanticWeight = semanticWeight;
        return weighted.collectWithDiagnostics(questionRequest(question)).adrDiscovery().admitted();
    }

    @Test
    void semanticWeightAdmitsTheSemanticRankThreeAheadOfTheLexicalOnlyRankThree() {  // Story 0278 D1, AC2
        // With 1.5/1.0 a semantic-only ADR outranks every lexical-only ADR of the lexical top 3
        // (1.5/(60+n) > 1/61 for n < 31): semantic-only first, then lexical-only.
        List<String> admitted = admittedWithAdrWeights(1.0, 1.5);
        assertEquals(List.of(adrPath(11), adrPath(12), adrPath(13), adrPath(1), adrPath(2)), admitted);
    }

    @Test
    void equalAdrWeightsReproduceTheStory0273Order() {  // Story 0278 D1, AC2
        List<String> admitted = admittedWithAdrWeights(1.0, 1.0);
        assertEquals(List.of(adrPath(1), adrPath(11), adrPath(2), adrPath(12), adrPath(3)), admitted);
    }

    private SemanticRetrievalContextCollector.AdrCandidateDiscovery semanticFound(
            List<SemanticRetrievalContextCollector.AdrCandidate> candidates) {
        return new SemanticRetrievalContextCollector.AdrCandidateDiscovery(candidates, null, null, null);
    }

    private SemanticRetrievalContextCollector.AdrCandidate semanticHit(int number, double distance) {
        return new SemanticRetrievalContextCollector.AdrCandidate(
                RepositoryDocumentInventory.canonicalSourceId(PROJECT_ID, SOURCE_ID, adrPath(number)),
                adrPath(number), distance);
    }

    private int rrfScore(List<RepositoryEvidence> evidence, String path) {
        return Integer.parseInt(evidence.stream()
                .filter(item -> item.provenance().originatingFile().equals(path))
                .findFirst().orElseThrow().extractionMetadata().getOrDefault("adrHybridRrfScore", "0"));
    }

    private DocumentBodyCollector withSemantic(SemanticRetrievalContextCollector semanticCollector) {
        return new DocumentBodyCollector(
                contentReader, sourceRepository, workspaceManager, storyRepository,
                referenceExtractor, new AdrStatusParser(), budgetPolicy,
                priorityComparator, new EvidenceFactory(), adrDiscoveryIndex,
                semanticCollector, new RetrievalFusionService(1.0, 1.0));
    }

    @Test
    void questionWithoutStoryScopeAdmitsNoStoryEvenWhenTheProjectHasStories() {  // Story 0274 D1, AC1
        String question = "Which ADR answers this?";
        prepareWorkspace(null);
        stubDocuments(Map.of(STORY_PATH, "S".repeat(12000), adrPath(1), acceptedAdr(1)), Set.of(),
                references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace), eq(question)))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(List.of(
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(1), "001", 900)), true, null, true, 1));

        List<RepositoryEvidence> result = collector.collect(
                questionRequest(List.of(createStory(), createStory()), createScope(), question));

        assertEquals(List.of(adrPath(1)), paths(result));
        verify(contentReader, never()).readComplete(eq(workspace), eq(STORY_PATH), anyInt());
        verify(referenceExtractor).extract("");
    }

    @Test
    void storyScopedQuestionAdmitsItsStoryWholeFirst() {  // Story 0274 D1, AC2
        String question = "Which ADR answers this?";
        lenient().when(budgetPolicy.maxCharactersPerDocument()).thenReturn(20000);
        lenient().when(budgetPolicy.maxTotalCharacters()).thenReturn(25000);
        EngineeringStorySnapshot scoped = createStory();
        RepositoryRevisionScope scope = createScope(scoped.id());
        prepareWorkspace(null);
        stubDocuments(Map.of(STORY_PATH, "S".repeat(16000), adrPath(1), "a".repeat(8000),
                adrPath(2), "b".repeat(8000)), Set.of(), references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(scope), eq(workspace), eq(question)))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(List.of(
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(1), "001", 900),
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(2), "002", 800)), true, null, true, 2));

        List<RepositoryEvidence> result = collector.collect(
                questionRequest(List.of(createStory(), scoped), scope, question));

        assertEquals(List.of(STORY_PATH, adrPath(1), adrPath(2)), paths(result));
        assertEquals(List.of(16000, 4500, 4500), contentLengths(result));
        assertEquals(com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.COMPLETE,
                result.getFirst().content().status());
    }

    @Test
    void fairShareAdmitsFiveLargeAdrsWithinTheTotal() {  // Story 0274 D2, AC3
        String question = "Which ADR answers this?";
        lenient().when(budgetPolicy.maxCharactersPerDocument()).thenReturn(20000);
        lenient().when(budgetPolicy.maxTotalCharacters()).thenReturn(25000);
        prepareWorkspace(null);
        Map<String, String> documents = new java.util.HashMap<>();
        List<AdrDocumentDiscoveryIndex.Hit> hits = new ArrayList<>();
        for (int number = 1; number <= 6; number++) {
            documents.put(adrPath(number), "x".repeat(8000));
            hits.add(new AdrDocumentDiscoveryIndex.Hit(adrPath(number), "%03d".formatted(number), 1000 - number));
        }
        stubDocuments(documents, Set.of(), references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace), eq(question)))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(hits, true, null, true, 6));

        var collected = collector.collectWithDiagnostics(questionRequest(question));

        assertEquals(List.of(5000, 5000, 5000, 5000, 5000), contentLengths(collected.evidence()));
        assertEquals(25000, totalContentCharacters(collected.evidence()));
        assertTrue(collected.adrDiscovery().admissions().values().stream()
                .allMatch("ADMITTED_TRUNCATED"::equals));
        assertEquals(5, collected.adrDiscovery().admitted().size());
    }

    @Test
    void shortAdrPassesItsUnusedShareToTheFollowingOnes() {  // Story 0274 D2, AC3
        String question = "Which ADR answers this?";
        lenient().when(budgetPolicy.maxCharactersPerDocument()).thenReturn(20000);
        prepareWorkspace(null);
        stubDocuments(Map.of(adrPath(1), "a".repeat(1000), adrPath(2), "b".repeat(9000),
                adrPath(3), "c".repeat(9000)), Set.of(), references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace), eq(question)))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(List.of(
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(1), "001", 900),
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(2), "002", 800),
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(3), "003", 700)), true, null, true, 3));

        List<RepositoryEvidence> result = collector.collect(questionRequest(question));

        // 12000 total: 1000 used of a 4000 share, then (11000 / 2) = 5500 each.
        assertEquals(List.of(1000, 5500, 5500), contentLengths(result));
        assertEquals(12000, totalContentCharacters(result));
    }

    @Test
    void lexicalHitsBelowTheTermCoverageAreDroppedWhenTheSemanticChannelRan() {  // Story 0275 D1, AC1
        var collected = runCoverageScenario(semanticFound(adrPath(5)), 0.5);

        assertEquals(List.of(adrPath(1), adrPath(2), adrPath(3)), collected.adrDiscovery().lexical());
        assertEquals(List.of(adrPath(1), adrPath(3)), collected.adrDiscovery().lexicalEligible());
        assertTrue(collected.adrDiscovery().lexicalCutoffApplied());
        assertFalse(paths(collected.evidence()).contains(adrPath(2)));
        assertTrue(paths(collected.evidence()).containsAll(List.of(adrPath(1), adrPath(3), adrPath(5))));
    }

    @Test
    void everyLexicalHitStaysWhenTheSemanticChannelWasOmitted() {  // Story 0275 D2, AC1
        var collected = runCoverageScenario(new SemanticRetrievalContextCollector.AdrCandidateDiscovery(
                List.of(), SemanticRetrievalContextCollector.AdrOmission.COVERAGE_REVISION_MISMATCH, null, null), 0.5);

        assertFalse(collected.adrDiscovery().lexicalCutoffApplied());
        assertEquals(collected.adrDiscovery().lexical(), collected.adrDiscovery().lexicalEligible());
        assertTrue(paths(collected.evidence()).contains(adrPath(2)));
    }

    @Test
    void zeroCoverageRestoresEveryLexicalCandidate() {  // Story 0275 D1, AC2
        var collected = runCoverageScenario(semanticFound(adrPath(5)), 0.0);

        assertFalse(collected.adrDiscovery().lexicalCutoffApplied());
        assertTrue(paths(collected.evidence()).contains(adrPath(2)));
    }

    @Test
    void storyRelationAdrIsNeverRemovedByTheCutoff() {  // Story 0275 D2, AC3
        EngineeringStorySnapshot scoped = createStory();
        RepositoryRevisionScope scope = createScope(scoped.id());
        prepareWorkspace(null);
        stubDocuments(Map.of(STORY_PATH, "S".repeat(100), adrPath(1), acceptedAdr(1), adrPath(2), acceptedAdr(2)),
                Set.of(), references(Set.of("2"), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(scope), eq(workspace), eq("Which ADR answers this?")))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(List.of(
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(1), "001", 900, 4),
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(2), "002", 800, 1)), true, null, true, 2, 4));
        collector = coverageCollector(semanticFound(adrPath(1)), 0.5);

        var collected = collector.collectWithDiagnostics(
                questionRequest(List.of(scoped), scope, "Which ADR answers this?"));

        assertEquals(List.of(adrPath(1)), collected.adrDiscovery().lexicalEligible());
        RepositoryEvidence related = collected.evidence().stream()
                .filter(evidence -> evidence.provenance().originatingFile().equals(adrPath(2)))
                .findFirst().orElseThrow();
        assertEquals("STORY_RELATION", related.extractionMetadata().get("discoveryChannels"));
    }

    private RepositoryContextCollector.CollectionResult runCoverageScenario(
            SemanticRetrievalContextCollector.AdrCandidateDiscovery semantic, double coverage) {
        prepareWorkspace(null);
        Map<String, String> documents = new java.util.HashMap<>();
        for (int number = 1; number <= 5; number++) documents.put(adrPath(number), acceptedAdr(number));
        stubDocuments(documents, Set.of(), references(Set.of(), Set.of(), false));
        when(adrDiscoveryIndex.search(eq(createScope()), eq(workspace), eq("Which ADR answers this?")))
                .thenReturn(new AdrDocumentDiscoveryIndex.SearchResult(List.of(
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(1), "001", 900, 3),
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(2), "002", 800, 1),
                        new AdrDocumentDiscoveryIndex.Hit(adrPath(3), "003", 700, 2)), true, null, true, 5, 4));
        collector = coverageCollector(semantic, coverage);
        return collector.collectWithDiagnostics(questionRequest("Which ADR answers this?"));
    }

    private DocumentBodyCollector coverageCollector(
            SemanticRetrievalContextCollector.AdrCandidateDiscovery semantic, double coverage) {
        SemanticRetrievalContextCollector semanticCollector =
                org.mockito.Mockito.mock(SemanticRetrievalContextCollector.class);
        when(semanticCollector.discoverCandidates(eq(DocumentCorpus.ADR), any(), any())).thenReturn(semantic);
        DocumentBodyCollector built = new DocumentBodyCollector(
                contentReader, sourceRepository, workspaceManager, storyRepository,
                referenceExtractor, new AdrStatusParser(), budgetPolicy,
                priorityComparator, new EvidenceFactory(), adrDiscoveryIndex,
                semanticCollector, new RetrievalFusionService(1.0, 1.0));
        built.lexicalMinTermCoverage = coverage;
        return built;
    }

    private SemanticRetrievalContextCollector.AdrCandidateDiscovery semanticFound(String path) {
        return new SemanticRetrievalContextCollector.AdrCandidateDiscovery(List.of(
                new SemanticRetrievalContextCollector.AdrCandidate(
                        RepositoryDocumentInventory.canonicalSourceId(PROJECT_ID, SOURCE_ID, path), path, 0.2)),
                null, null, null);
    }

    private ContextRequest questionRequest(
            List<EngineeringStorySnapshot> stories, RepositoryRevisionScope scope, String question) {
        return new ContextRequest(
                createAnalysisContext(stories), createIntent(), null, List.of(),
                new ContextPlan("v1", List.of(), Map.of(), List.of(), 0, List.of()),
                new RepositoryContext.ContextBudget(60, 500, 20, 6000),
                scope, question);
    }

    private RepositoryRevisionScope createScope(UUID storyId) {
        return new RepositoryRevisionScope(
                PROJECT_ID, SOURCE_ID, REVISION,
                Path.of("/workspace"), "STORY_TARGET_COMMIT", storyId);
    }

    private ContextRequest questionRequest(String question) {
        return new ContextRequest(
                createAnalysisContext(List.of()), createIntent(), null, List.of(),
                new ContextPlan("v1", List.of(), Map.of(), List.of(), 0, List.of()),
                new RepositoryContext.ContextBudget(60, 500, 20, 6000),
                createScope(), question);
    }

    @Test
    void injectsDocumentPriorityComparatorIntoCollectionOrder() {
        prepareWorkspace(null);
        stubDocuments(
                Map.of(STORY_PATH, "story", adrPath(67), acceptedAdr(67)),
                Set.of(), references(Set.of("67"), Set.of(), false));

        List<RepositoryEvidence> result = collector.collect(
                createContextRequest(createStory(), createScope()));

        assertEquals(List.of(STORY_PATH, adrPath(67)), paths(result));
        verify(priorityComparator, atLeastOnce()).compare(any(), any());
        verifyNoInteractions(eventPublisher);
    }

    @Test
    void boundsBodyMaterializationToFiveMetadataAdmittedDocuments() {
        prepareWorkspace(null);
        Set<String> adrNumbers = new LinkedHashSet<>(
                List.of("1", "2", "3", "4", "5", "6"));
        Map<String, String> documents = new java.util.HashMap<>();
        documents.put(STORY_PATH, "S".repeat(100));
        adrNumbers.forEach(number -> documents.put(
                adrPath(Integer.parseInt(number)), acceptedAdr(Integer.parseInt(number))));
        stubDocuments(documents, Set.of(), references(adrNumbers, Set.of(), false));

        List<RepositoryEvidence> result = collector.collect(
                createContextRequest(createStory(), createScope()));

        assertEquals(5, result.size());
        assertEquals(List.of(STORY_PATH, adrPath(1), adrPath(2), adrPath(3), adrPath(4)),
                paths(result));
        verify(contentReader).readComplete(workspace, STORY_PATH, Integer.MAX_VALUE);
        verify(contentReader).read(eq(workspace), eq(adrPath(1)), anyInt());
        verify(contentReader).read(eq(workspace), eq(adrPath(2)), anyInt());
        verify(contentReader).read(eq(workspace), eq(adrPath(3)), anyInt());
        verify(contentReader).read(eq(workspace), eq(adrPath(4)), anyInt());
        verify(contentReader, never()).read(eq(workspace), eq(adrPath(5)), anyInt());
        verify(contentReader, never()).read(eq(workspace), eq(adrPath(6)), anyInt());
        verifyNoMoreInteractions(contentReader);
    }

    @Test
    void enforcesTwelveThousandCharacterAggregateBudget() {
        prepareWorkspace(null);
        Map<String, String> documents = Map.of(
                STORY_PATH, "S".repeat(4000),
                adrPath(1), "A".repeat(4000),
                adrPath(2), "B".repeat(4000),
                adrPath(3), "C".repeat(4000));
        stubDocuments(documents, Set.of(), references(Set.of("1", "2", "3"), Set.of(), false));

        List<RepositoryEvidence> result = collector.collect(
                createContextRequest(createStory(), createScope()));

        // Story 0274 D2: the Story takes 4000, the three ADRs share the remaining 8000.
        assertEquals(4, result.size());
        assertEquals(12000, totalContentCharacters(result));
        assertEquals(List.of(4000, 2666, 2667, 2667), contentLengths(result));
        verify(contentReader).read(workspace, adrPath(1), 2666);
        verify(contentReader).read(workspace, adrPath(2), 2667);
        verify(contentReader).read(workspace, adrPath(3), 2667);
    }

    @Test
    void respectsFourThousandCharacterPerDocumentLimit() {
        prepareWorkspace(null);
        stubDocuments(Map.of(STORY_PATH, "S".repeat(4000)), Set.of(),
                references(Set.of(), Set.of(), false));

        List<RepositoryEvidence> result = collector.collect(
                createContextRequest(createStory(), createScope()));

        assertEquals(1, result.size());
        assertEquals(4000, result.getFirst().content().text().length());
        assertEquals(com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.COMPLETE,
                result.getFirst().content().status());
        verify(contentReader).readComplete(workspace, STORY_PATH, Integer.MAX_VALUE);
    }

    @Test
    void discoversReferencesBeyondThePrimaryStoryEvidenceLimit() {
        prepareWorkspace(null);
        stubDocuments(Map.of(
                        STORY_PATH, "S".repeat(4001) + " ADR-1",
                        adrPath(1), acceptedAdr(1)),
                Set.of(), references(Set.of("1"), Set.of(), false));

        List<RepositoryEvidence> result = collector.collect(
                createContextRequest(createStory(), createScope()));

        assertEquals(List.of(adrPath(1)), paths(result));
        verify(contentReader).readComplete(workspace, STORY_PATH, Integer.MAX_VALUE);
        verify(contentReader).read(workspace, adrPath(1), 4000);
    }

    @Test
    void admitsADocumentTruncatedToTheRemainingAggregateBudget() {
        when(budgetPolicy.maxTotalCharacters()).thenReturn(5000);
        prepareWorkspace(null);
        stubDocuments(Map.of(
                        STORY_PATH, "S".repeat(4000),
                        adrPath(1), "A".repeat(3000)),
                Set.of(), references(Set.of("1"), Set.of(), false));

        List<RepositoryEvidence> result = collector.collect(
                createContextRequest(createStory(), createScope()));

        // Story 0243: the ADR is admitted truncated to the remaining 1000 characters
        // with an explicit TRUNCATED status instead of being excluded.
        assertEquals(List.of(4000, 1000), contentLengths(result));
        assertTrue(paths(result).contains(adrPath(1)));
        assertTrue(result.stream().anyMatch(evidence -> evidence.content().status()
                == com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.TRUNCATED));
        RepositoryEvidence truncatedAdr = result.stream()
                .filter(evidence -> evidence.provenance().originatingFile().equals(adrPath(1)))
                .findFirst().orElseThrow();
        assertEquals(REVISION, truncatedAdr.content().revision());
        assertEquals(REVISION, truncatedAdr.extractionMetadata().get("resolvedRevision"));
        assertEquals(REVISION, com.hopeful117.devlogai.repositorycontext.DocumentReference
                .parse(truncatedAdr.reference()).revision());
        verify(contentReader).read(workspace, adrPath(1), 1000);
    }

    @Test
    void chargesAggregateBudgetUsingActualRetainedContentLength() {
        when(budgetPolicy.maxTotalCharacters()).thenReturn(5000);
        prepareWorkspace(null);
        stubDocuments(Map.of(
                        STORY_PATH, "S".repeat(1000),
                        adrPath(1), "A".repeat(3000),
                        adrPath(2), "B".repeat(1000)),
                Set.of(), references(Set.of("1", "2"), Set.of(), false));

        List<RepositoryEvidence> result = collector.collect(
                createContextRequest(createStory(), createScope()));

        // Story 0274 D2: ADR-001 gets half of the 4000 left (truncated); ADR-002 fits its share.
        assertEquals(List.of(1000, 2000, 1000), contentLengths(result));
        assertEquals(4000, totalContentCharacters(result));
        verify(contentReader).read(workspace, adrPath(1), 2000);
        verify(contentReader).read(workspace, adrPath(2), 2000);
    }

    @Test
    void excludesSkippedAdmittedDocumentWithoutMaterializingOutsideAdmissionBound() {
        when(budgetPolicy.maxSelectedDocuments()).thenReturn(2);
        prepareWorkspace(null);
        stubDocuments(Map.of(
                        STORY_PATH, "story",
                        adrPath(1), acceptedAdr(1),
                        adrPath(2), acceptedAdr(2)),
                Set.of(adrPath(1)), references(Set.of("1", "2"), Set.of(), false));

        List<RepositoryEvidence> result = collector.collect(
                createContextRequest(createStory(), createScope()));

        assertEquals(1, result.size());
        assertEquals(List.of(STORY_PATH), paths(result));
        verify(contentReader, never()).read(eq(workspace), eq(adrPath(2)), anyInt());
        assertTrue(result.stream().noneMatch(evidence ->
                evidence.content().status()
                        == com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.SKIPPED));
    }

    @Test
    void excludesUnavailableAdmittedDocumentWithoutMaterializingOutsideAdmissionBound() {
        when(budgetPolicy.maxSelectedDocuments()).thenReturn(2);
        prepareWorkspace(null);
        stubDocuments(Map.of(
                        STORY_PATH, "story",
                        adrPath(1), acceptedAdr(1),
                        adrPath(2), acceptedAdr(2)),
                Set.of(), Set.of(adrPath(1)),
                references(Set.of("1", "2"), Set.of(), false));

        List<RepositoryEvidence> result = collector.collect(
                createContextRequest(createStory(), createScope()));

        assertEquals(1, result.size());
        assertEquals(List.of(STORY_PATH), paths(result));
        verify(contentReader, never()).read(eq(workspace), eq(adrPath(2)), anyInt());
        assertTrue(result.stream().noneMatch(evidence ->
                evidence.content().status()
                        == com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.UNAVAILABLE));
    }

    @Test
    void storyEvidenceUsesSourceSynchronizationTimestamp() {
        Instant synchronizedAt = Instant.parse("2026-09-10T10:00:00Z");
        prepareWorkspace(synchronizedAt);
        stubDocuments(Map.of(STORY_PATH, "story"), Set.of(),
                references(Set.of(), Set.of(), false));

        RepositoryEvidence evidence = collector.collect(
                createContextRequest(createStory(), createScope())).getFirst();

        assertEquals(synchronizedAt, evidence.occurredAt());
    }

    @Test
    void storyEvidenceFallsBackToEpochWithoutSynchronizationTimestamp() {
        prepareWorkspace(null);
        stubDocuments(Map.of(STORY_PATH, "story"), Set.of(),
                references(Set.of(), Set.of(), false));

        RepositoryEvidence evidence = collector.collect(
                createContextRequest(createStory(), createScope())).getFirst();

        assertEquals(Instant.EPOCH, evidence.occurredAt());
    }

    private void prepareWorkspace(Instant synchronizedAt) {
        Source source = Source.builder()
                .id(SOURCE_ID)
                .lastSynchronizedAt(synchronizedAt)
                .build();
        workspace = new SynchronizedWorkspace(SOURCE_ID, Path.of("/workspace"), REVISION);
        when(sourceRepository.findById(SOURCE_ID)).thenReturn(Optional.of(source));
        when(workspaceManager.synchronize(source, REVISION)).thenReturn(workspace);
    }

    private void stubDocuments(
            Map<String, String> documents,
            Set<String> skippedPaths,
            DocumentReferenceExtractor.ExtractedReferences references
    ) {
        stubDocuments(documents, skippedPaths, Set.of(), references);
    }

    private void stubDocuments(
            Map<String, String> documents,
            Set<String> skippedPaths,
            Set<String> unavailablePaths,
            DocumentReferenceExtractor.ExtractedReferences references
    ) {
        when(referenceExtractor.extract(anyString())).thenReturn(references);
        lenient().when(contentReader.readComplete(eq(workspace), anyString(), anyInt()))
                .thenAnswer(invocation -> {
                    String path = invocation.getArgument(1);
                    int maximum = invocation.getArgument(2);
                    if (skippedPaths.contains(path)) {
                        return new SecureRepositoryContentReader.ReadResult(
                                SecureRepositoryContentReader.ReadResult.Status.SKIPPED,
                                null, "INPUT_TOO_LARGE");
                    }
                    if (unavailablePaths.contains(path)) {
                        return new SecureRepositoryContentReader.ReadResult(
                                SecureRepositoryContentReader.ReadResult.Status.UNAVAILABLE,
                                null, "FILE_UNAVAILABLE");
                    }
                    String text = documents.get(path);
                    if (text == null) {
                        return new SecureRepositoryContentReader.ReadResult(
                                SecureRepositoryContentReader.ReadResult.Status.UNAVAILABLE,
                                "", "NOT_FOUND");
                    }
                    boolean skipped = text.length() > maximum;
                    return new SecureRepositoryContentReader.ReadResult(
                            skipped
                                    ? SecureRepositoryContentReader.ReadResult.Status.SKIPPED
                                    : SecureRepositoryContentReader.ReadResult.Status.COMPLETE,
                            skipped ? null : text,
                            skipped ? "INPUT_TOO_LARGE" : null);
                });
        lenient().when(contentReader.read(eq(workspace), anyString(), anyInt()))
                .thenAnswer(invocation -> {
                    String path = invocation.getArgument(1);
                    int maximum = invocation.getArgument(2);
                    if (skippedPaths.contains(path)) {
                        return new SecureRepositoryContentReader.ReadResult(
                                SecureRepositoryContentReader.ReadResult.Status.SKIPPED,
                                null, "INPUT_TOO_LARGE");
                    }
                    if (unavailablePaths.contains(path)) {
                        return new SecureRepositoryContentReader.ReadResult(
                                SecureRepositoryContentReader.ReadResult.Status.UNAVAILABLE,
                                null, "FILE_UNAVAILABLE");
                    }
                    String text = documents.get(path);
                    if (text == null) {
                        return new SecureRepositoryContentReader.ReadResult(
                                SecureRepositoryContentReader.ReadResult.Status.UNAVAILABLE,
                                "", "NOT_FOUND");
                    }
                    // Story 0243: read() truncates oversized documents at the limit.
                    boolean truncated = text.length() > maximum;
                    return new SecureRepositoryContentReader.ReadResult(
                            truncated
                                    ? SecureRepositoryContentReader.ReadResult.Status.TRUNCATED
                                    : SecureRepositoryContentReader.ReadResult.Status.COMPLETE,
                            truncated ? text.substring(0, maximum) : text,
                            truncated ? "CONTENT_TRUNCATED" : null);
                });
    }

    private DocumentReferenceExtractor.ExtractedReferences references(
            Set<String> adrNumbers,
            Set<String> storyNumbers,
            boolean roadmap
    ) {
        return new DocumentReferenceExtractor.ExtractedReferences(
                adrNumbers, storyNumbers, Set.of(), roadmap);
    }

    private String acceptedAdr(int number) {
        return "# ADR-%04d\n\n## Status\n**ACCEPTED**".formatted(number);
    }

    private String adrPath(int number) {
        return "docs/decisions/ADR-%03d.md".formatted(number);
    }

    private List<String> paths(List<RepositoryEvidence> evidence) {
        return evidence.stream().map(item -> item.provenance().originatingFile()).toList();
    }

    private List<Integer> contentLengths(List<RepositoryEvidence> evidence) {
        return evidence.stream().map(item -> item.content().text().length()).toList();
    }

    private int totalContentCharacters(List<RepositoryEvidence> evidence) {
        return evidence.stream().mapToInt(item -> item.content().text().length()).sum();
    }

    private EngineeringStorySnapshot createStory() {
        return new EngineeringStorySnapshot(
                UUID.randomUUID(), PROJECT_ID, 119,
                "Consistent scoped evidence", "IN_PROGRESS", STORY_PATH,
                null, null, Instant.EPOCH, null);
    }

    private RepositoryRevisionScope createScope() {
        return new RepositoryRevisionScope(
                PROJECT_ID, SOURCE_ID, REVISION,
                Path.of("/workspace"), "STORY_TARGET_COMMIT");
    }

    private AnalysisContext createAnalysisContext(List<EngineeringStorySnapshot> stories) {
        return new AnalysisContext(
                new AnalysisContext.ProjectSnapshot(PROJECT_ID, "Test", "test", null,
                        ProjectStatus.ACTIVE),
                new AnalysisContext.AnalysisSnapshot(UUID.randomUUID(),
                        AnalysisType.STORY_CONTEXT_ANALYSIS,
                        "engineering-story-context-analysis", "v1",
                        AnalysisStatus.IN_PROGRESS,
                        Instant.EPOCH, null, Instant.EPOCH),
                null,
                List.of(), List.of(), List.of(), List.of(), List.of(), List.of(),
                List.of(), List.of(), null,
                List.of(), List.of(), List.of(), stories, List.of());
    }

    private ContextRequest createContextRequest(
            EngineeringStorySnapshot story,
            RepositoryRevisionScope scope
    ) {
        return new ContextRequest(
                createAnalysisContext(List.of(story)), createIntent(), null, List.of(),
                new ContextPlan("v1", List.of(), Map.of(), List.of(), 0, List.of()),
                new RepositoryContext.ContextBudget(60, 500, 20, 6000), scope);
    }

    private IntentDefinition createIntent() {
        return new IntentDefinition(
                "engineering-story-context-analysis", "v1", "Analyze",
                List.of(), List.of(), Map.of(), "prompt-v1");
    }
}
