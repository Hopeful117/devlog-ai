package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.projectcontext.ProjectContextSnapshot.EngineeringStorySnapshot;
import com.hopeful117.devlogai.repositorycontext.AdrStatusParser;
import com.hopeful117.devlogai.repositorycontext.AdrDocumentDiscoveryIndex;
import com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.DeliveredRanges;
import com.hopeful117.devlogai.repositorycontext.DocumentBudgetPolicy;
import com.hopeful117.devlogai.repositorycontext.DocumentPriorityComparator;
import com.hopeful117.devlogai.repositorycontext.DocumentCandidate;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentRootsResolver;
import com.hopeful117.devlogai.repositorycontext.DocumentReference;
import com.hopeful117.devlogai.repositorycontext.DocumentReferenceExtractor;
import com.hopeful117.devlogai.repositorycontext.DocumentStatus;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.StoryDiscoveryTrace;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector;
import com.hopeful117.devlogai.retrieval.service.RepositoryDocumentInventory;
import com.hopeful117.devlogai.repositorycontext.ranking.RetrievalFusionService;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.beans.factory.annotation.Autowired;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

/**
 * Collects bounded, revision-pinned bodies of explicitly related
 * human-authored repository documents for SCA (ADR-063 §42, Story 0118).
 */
@Component
@Order(35)
public class DocumentBodyCollector implements RepositoryContextCollector {

    private static final Logger log = LoggerFactory.getLogger(DocumentBodyCollector.class);

    /**
     * Fallback timestamp when {@code Source.lastSynchronizedAt} is null
     * (source never collected). Ensures deterministic digests (Story 0119, Subtask 4).
     */
    static final Instant UNAVAILABLE_SYNC_TIMESTAMP = Instant.EPOCH;

    static final String COLLECTOR_ID = "document-body";
    static final String COLLECTOR_VERSION = "v1";
    static final String SOURCE_TYPE = "REPOSITORY_DOCUMENT";
    static final String WARNING_ADR_SEMANTIC_OMITTED = "ADR_SEMANTIC_DISCOVERY_OMITTED";
    static final String WARNING_ADR_LEXICAL_OMITTED = "ADR_LEXICAL_DISCOVERY_OMITTED";
    static final String CHANNEL_STORY_RELATION = "STORY_RELATION";
    static final String CHANNEL_QUESTION_LEXICAL = "QUESTION_LEXICAL";
    static final String CHANNEL_QUESTION_SEMANTIC = "QUESTION_SEMANTIC";
    static final String ADMISSION_ADMITTED = "ADMITTED";
    static final String ADMISSION_ADMITTED_TRUNCATED = "ADMITTED_TRUNCATED";
    static final String ADMISSION_BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED";
    /** Story 0311: eligible Story outside the slots of its corpus. */
    static final String ADMISSION_CORPUS_SLOT_LIMIT = "CORPUS_SLOT_LIMIT";
    /** Story 0276 D3: an oversized semantic ADR admitted as header + matched chunks. */
    static final String ADMISSION_ADMITTED_EXCERPT = "ADMITTED_EXCERPT";

    /** Story 0273 D2: lexical ranks fed to RRF (0 = whole lexical list, the pre-0273 behaviour). */
    @org.springframework.beans.factory.annotation.Value("${devlog.retrieval.fusion.lexical-depth:3}")
    int fusionLexicalDepth = 3;

    /** Story 0273 D3: cosine distance at or below which the top semantic ADR is guaranteed (0 = off). */
    @org.springframework.beans.factory.annotation.Value("${devlog.retrieval.fusion.semantic-floor-distance:0.30}")
    double semanticFloorDistance = 0.30;

    /**
     * Story 0275 D1: minimum share of the question's distinct terms a lexical ADR hit must contain to
     * stay a candidate, applied only when the semantic channel ran (D2). 0 = off (Story 0260 behaviour).
     */
    @org.springframework.beans.factory.annotation.Value("${devlog.retrieval.adr-lexical.min-term-coverage:0.5}")
    double lexicalMinTermCoverage = 0.5;

    /**
     * Story 0278 D1: channel weights of the question-driven ADR fusion only (the global
     * devlog.retrieval.fusion.*-weight used by evidence ranking is unchanged). 1.0/1.0 restores the
     * Story 0273 order.
     */
    @org.springframework.beans.factory.annotation.Value("${devlog.retrieval.adr-fusion.lexical-weight:1.0}")
    double adrFusionLexicalWeight = 1.0;
    @org.springframework.beans.factory.annotation.Value("${devlog.retrieval.adr-fusion.semantic-weight:1.5}")
    double adrFusionSemanticWeight = 1.5;

    /** Story 0277 D2: Story 0276 excerpts for oversized semantic ADRs (false = prefix admission). */
    @org.springframework.beans.factory.annotation.Value("${devlog.retrieval.adr-excerpt.enabled:true}")
    boolean adrExcerptEnabled = true;
    /** Story 0279 D1: chunk-0 near-tie distance for best-chunk-first excerpts (negative = Story 0277 D1). */
    @org.springframework.beans.factory.annotation.Value("${devlog.retrieval.adr-excerpt.near-tie-distance:0.007}")
    double adrExcerptNearTieDistance = 0.007;
    private static final int DISCOVERY_MAX_CHARACTERS = Integer.MAX_VALUE;

    private final SecureRepositoryContentReader contentReader;
    private final SourceRepository sourceRepository;
    private final WorkspaceManager workspaceManager;
    private final EngineeringStoryRepository storyRepository;
    private final DocumentReferenceExtractor referenceExtractor;
    private final AdrStatusParser adrStatusParser;
    private final DocumentBudgetPolicy budgetPolicy;
    private final DocumentPriorityComparator priorityComparator;
    private final EvidenceFactory evidenceFactory;
    private final AdrDocumentDiscoveryIndex adrDiscoveryIndex;
    private final SemanticRetrievalContextCollector semanticRetrievalCollector;
    private final RetrievalFusionService retrievalFusionService;
    /** Story 0311: optional channel; absent or disabled leaves this collector unchanged. */
    private StoryLexicalDiscovery storyDiscovery;

    private DocumentRootsResolver documentRoots = DocumentRootsResolver.DEFAULTS;

    @Autowired
    public void setDocumentRoots(DocumentRootsResolver documentRoots) {
        this.documentRoots = documentRoots;
    }

    @Autowired(required = false)
    void setStoryDiscovery(StoryLexicalDiscovery storyDiscovery) {
        this.storyDiscovery = storyDiscovery;
    }

    @Autowired
    public DocumentBodyCollector(
            SecureRepositoryContentReader contentReader,
            SourceRepository sourceRepository,
            WorkspaceManager workspaceManager,
            EngineeringStoryRepository storyRepository,
            DocumentReferenceExtractor referenceExtractor,
            AdrStatusParser adrStatusParser,
            DocumentBudgetPolicy budgetPolicy,
            DocumentPriorityComparator priorityComparator,
            EvidenceFactory evidenceFactory,
            AdrDocumentDiscoveryIndex adrDiscoveryIndex,
            SemanticRetrievalContextCollector semanticRetrievalCollector,
            RetrievalFusionService retrievalFusionService
    ) {
        this.contentReader = contentReader;
        this.sourceRepository = sourceRepository;
        this.workspaceManager = workspaceManager;
        this.storyRepository = storyRepository;
        this.referenceExtractor = referenceExtractor;
        this.adrStatusParser = adrStatusParser;
        this.budgetPolicy = budgetPolicy;
        this.priorityComparator = priorityComparator;
        this.evidenceFactory = evidenceFactory;
        this.adrDiscoveryIndex = adrDiscoveryIndex;
        this.semanticRetrievalCollector = semanticRetrievalCollector;
        this.retrievalFusionService = retrievalFusionService;
    }

    public DocumentBodyCollector(
            SecureRepositoryContentReader contentReader,
            SourceRepository sourceRepository,
            WorkspaceManager workspaceManager,
            EngineeringStoryRepository storyRepository,
            DocumentReferenceExtractor referenceExtractor,
            AdrStatusParser adrStatusParser,
            DocumentBudgetPolicy budgetPolicy,
            DocumentPriorityComparator priorityComparator,
            EvidenceFactory evidenceFactory,
            org.springframework.context.ApplicationEventPublisher ignoredPublisher,
            AdrDocumentDiscoveryIndex adrDiscoveryIndex
    ) {
        this(contentReader, sourceRepository, workspaceManager, storyRepository, referenceExtractor,
                adrStatusParser, budgetPolicy, priorityComparator, evidenceFactory, adrDiscoveryIndex,
                null, new RetrievalFusionService(1.0, 1.0));
    }

    @Override
    public String collectorId() { return COLLECTOR_ID; }

    @Override
    public String collectorVersion() { return COLLECTOR_VERSION; }

    @Override
    public List<RepositoryEvidence> collect(ContextRequest request) {
        return collect(request, new ArrayList<>(), new java.util.concurrent.atomic.AtomicReference<>(),
                new java.util.concurrent.atomic.AtomicReference<>());
    }

    /** Story 0271 D2: ADR discovery omissions are reported as content-free warnings. */
    @Override
    public CollectionResult collectWithDiagnostics(ContextRequest request) {
        List<String> warnings = new ArrayList<>();
        var trace = new java.util.concurrent.atomic.AtomicReference<AdrDiscoveryTrace>();
        var storyTrace = new java.util.concurrent.atomic.AtomicReference<StoryDiscoveryTrace>();
        List<RepositoryEvidence> evidence = collect(request, warnings, trace, storyTrace);
        return new CollectionResult(evidence, warnings, trace.get(), storyTrace.get());
    }

    private List<RepositoryEvidence> collect(
            ContextRequest request, List<String> warnings,
            java.util.concurrent.atomic.AtomicReference<AdrDiscoveryTrace> traceOut,
            java.util.concurrent.atomic.AtomicReference<StoryDiscoveryTrace> storyTraceOut) {
        RepositoryRevisionScope scope = request.revisionScope();
        if (scope == null) {
            return List.of();
        }
        var stories = request.analysisContext().engineeringStories();
        boolean questionDriven = request.question() != null && !request.question().isBlank();
        if (stories.isEmpty() && !questionDriven) {
            return List.of();
        }
        EngineeringStorySnapshot currentStory = mainStory(stories, scope, questionDriven);

        ResolvedWorkspace resolved = resolveWorkspace(scope, request);
        if (resolved == null) {
            log.warn("Document body collection skipped: workspace unavailable for source {}",
                    scope.sourceId());
            return List.of();
        }

        Instant occurredAt = resolved.occurredAt;

        // Build all document candidates with metadata for prioritization
        List<DocumentCandidate> docCandidates = new ArrayList<>();
        Set<String> seenReferences = new LinkedHashSet<>();
        // AdrDocumentDiscoveryIndex returns hits ordered by its bounded lexical
        // relevance score; preserve that order as the lexical RRF ranking.
        List<String> lexicalRankedAdrReferences = new ArrayList<>();
        List<String> semanticAdrReferences = new ArrayList<>();
        // Story 0272 D2: text-free discovery trace (paths and distances only).
        List<String> lexicalAdrPaths = new ArrayList<>();
        List<AdrDiscoveryTrace.SemanticHit> semanticAdrHits = new ArrayList<>();
        List<String> lexicalEligiblePaths = new ArrayList<>();  // Story 0275 D3
        // Story 0276 D1: matched chunks per semantic ADR path, best first.
        Map<String, List<SemanticRetrievalContextCollector.ChunkHit>> semanticChunkHits = new LinkedHashMap<>();
        boolean lexicalCutoffApplied = false;
        // Story 0313: one question vector serves every corpus of this request.
        SemanticRetrievalContextCollector.QuestionVector questionVector =
                questionDriven && !request.documentaryStrict() && semanticRetrievalCollector != null
                        ? semanticRetrievalCollector.questionVector(request) : null;

        // Build main story document candidate and extract references
        String storyPath = currentStory == null ? null : currentStory.storyPath();
        String storyContent = null;
        SecureRepositoryContentReader.ReadResult storyDiscoveryResult = null;
        DocumentReferenceExtractor.ExtractedReferences refs = null;
        if (storyPath != null && !storyPath.isBlank()) {
            String normalizedPath = normalizePath(storyPath);
            DocumentReference docRef = new DocumentReference(scope.sourceId(), normalizedPath, scope.resolvedRevision());
            String evidenceRef = docRef.toEvidenceReference();
            if (seenReferences.add(evidenceRef)) {
                // Discovery needs the complete Story within the reader's global safety limits.
                storyDiscoveryResult = contentReader.readComplete(
                        resolved.workspace, storyPath, DISCOVERY_MAX_CHARACTERS);
                storyContent = storyDiscoveryResult.text();
                refs = referenceExtractor.extract(storyContent);
                docCandidates.add(new DocumentCandidate(
                        "STORY_DOCUMENT",
                        normalizedPath,
                        buildStorySummary(currentStory),
                        RepositoryContextLayer.PROJECT_DOCUMENTATION,
                        evidenceRef,
                        occurredAt,
                        scope.sourceId().toString(),
                        normalizedPath,
                        null,
                        0,
                        true,
                        0,
                        true,
                        false
                ));
            }
        }

        // If no story path, extract refs from empty content
        if (refs == null && storyContent != null) {
            refs = referenceExtractor.extract(storyContent);
        } else if (refs == null) {
            refs = referenceExtractor.extract("");
        }

        // Story 0329: every path below is judged against the ADR root of this source.
        String adrRoot = documentRoots.rootsFor(scope.sourceId()).root(DocumentCorpus.ADR);

        // Build ADR document candidates
        for (String adrNumber : refs.adrNumbers()) {
            String adrPath = resolveAdrPath(resolved.workspace, adrRoot, adrNumber, warnings);
            if (adrPath != null) {
                String normalizedPath = normalizePath(adrPath);
                DocumentReference docRef = new DocumentReference(scope.sourceId(), normalizedPath, scope.resolvedRevision());
                String evidenceRef = docRef.toEvidenceReference();
                if (seenReferences.add(evidenceRef)) {
                    docCandidates.add(new DocumentCandidate(
                            "ADR_DOCUMENT",
                            normalizedPath,
                            "ADR-" + adrNumber,
                            RepositoryContextLayer.ADR,
                            evidenceRef,
                            occurredAt,
                            scope.sourceId().toString(),
                            normalizedPath,
                            adrNumber,
                            0,
                            false,
                            0,
                            true,
                            false
                    ));
                }
            }
        }

        // Build referenced story document candidates
        UUID projectId = scope.projectId();
        for (String storyNumber : refs.storyNumbers()) {
            Integer num;
            try {
                num = Integer.parseInt(storyNumber);
            } catch (NumberFormatException e) {
                continue;
            }
            Optional<EngineeringStory> storyOpt = storyRepository.findByProject_IdOrderByCreatedAtDesc(projectId)
                    .stream()
                    .filter(s -> num.equals(s.getStoryNumber()))
                    .findFirst();
            if (storyOpt.isEmpty()) {
                continue;
            }
            EngineeringStory story = storyOpt.get();
            String refStoryPath = story.getStoryPath();
            if (refStoryPath == null || refStoryPath.isBlank()) {
                continue;
            }
            String normalizedPath = normalizePath(refStoryPath);
            DocumentReference docRef = new DocumentReference(scope.sourceId(), normalizedPath, scope.resolvedRevision());
            String evidenceRef = docRef.toEvidenceReference();
            if (seenReferences.add(evidenceRef)) {
                docCandidates.add(new DocumentCandidate(
                        "STORY_DOCUMENT",
                        normalizedPath,
                        "Story " + storyNumber,
                        RepositoryContextLayer.PROJECT_DOCUMENTATION,
                        evidenceRef,
                        occurredAt,
                        scope.sourceId().toString(),
                        normalizedPath,
                        null,
                        num,
                        false,
                        0,
                        true,
                        false
                ));
            }
        }

        // Build roadmap document candidate
        if (refs.hasRoadmapReference()) {
            String normalizedPath = normalizePath("docs/roadmap.md");
            DocumentReference docRef = new DocumentReference(scope.sourceId(), normalizedPath, scope.resolvedRevision());
            String evidenceRef = docRef.toEvidenceReference();
            if (seenReferences.add(evidenceRef)) {
                docCandidates.add(new DocumentCandidate(
                        "ROADMAP_DOCUMENT",
                        normalizedPath,
                        "Roadmap",
                        RepositoryContextLayer.ROADMAP,
                        evidenceRef,
                        occurredAt,
                        scope.sourceId().toString(),
                        normalizedPath,
                        null,
                        0,
                        false,
                        0,
                        true,
                        false
                ));
            }
        }

        if (questionDriven) {
            if (request.documentaryStrict()) warnings.add("DOCUMENTARY_ADR_SEMANTIC_OMITTED");
            // Story 0275 D2: the semantic outcome is needed before lexical hits are filtered.
            SemanticRetrievalContextCollector.AdrCandidateDiscovery semanticDiscovery =
                    request.documentaryStrict() || semanticRetrievalCollector == null
                            ? null
                            : semanticRetrievalCollector.discoverCandidates(
                                    DocumentCorpus.ADR, request, questionVector);
            boolean semanticRan = semanticDiscovery != null && semanticDiscovery.omission() == null;
            AdrDocumentDiscoveryIndex.SearchResult discovery =
                    adrDiscoveryIndex.search(scope, resolved.workspace, request.question());
            warnings.addAll(discovery.warnings());
            if (!discovery.complete()) {
                log.warn("Question-driven ADR discovery omitted for project/source/revision {} / {} / {}: {}",
                        scope.projectId(), scope.sourceId(), scope.resolvedRevision(),
                        discovery.omissionReason());
                warnings.add(WARNING_ADR_LEXICAL_OMITTED + ":" + warningCode(discovery.omissionReason()));
            } else {
                lexicalCutoffApplied = semanticRan && lexicalMinTermCoverage > 0 && discovery.questionTerms() > 0;
                for (AdrDocumentDiscoveryIndex.Hit hit : discovery.hits()) {
                    String normalizedPath = normalizePath(hit.path());
                    DocumentReference docRef =
                            new DocumentReference(scope.sourceId(), normalizedPath, scope.resolvedRevision());
                    String evidenceRef = docRef.toEvidenceReference();
                    lexicalAdrPaths.add(normalizedPath);
                    if (lexicalCutoffApplied && !coversEnough(hit, discovery.questionTerms())) {
                        continue;  // Story 0275 D1; a Story-relation candidate for this ADR is kept as is
                    }
                    lexicalRankedAdrReferences.add(evidenceRef);
                    lexicalEligiblePaths.add(normalizedPath);
                    int existing = indexOfReference(docCandidates, evidenceRef);
                    if (existing >= 0) {
                        docCandidates.set(existing,
                                docCandidates.get(existing).withQuestionDiscovery(hit.relevance()));
                    } else if (seenReferences.add(evidenceRef)) {
                        docCandidates.add(new DocumentCandidate(
                                "ADR_DOCUMENT",
                                normalizedPath,
                                "ADR-" + hit.adrNumber(),
                                RepositoryContextLayer.ADR,
                                evidenceRef,
                                occurredAt,
                                scope.sourceId().toString(),
                                normalizedPath,
                                hit.adrNumber(),
                                0,
                                false,
                                hit.relevance(),
                                false,
                                true));
                    }
                }
            }

            String semanticWarning = semanticOmissionWarning(WARNING_ADR_SEMANTIC_OMITTED, semanticDiscovery);
            if (semanticWarning != null) {
                warnings.add(semanticWarning);
            }
            for (SemanticRetrievalContextCollector.AdrCandidate hit
                    : semanticDiscovery == null
                    ? List.<SemanticRetrievalContextCollector.AdrCandidate>of()
                    : semanticDiscovery.candidates()) {
                String normalizedPath = normalizePath(hit.path());
                Optional<String> semanticNumber = DocumentCorpus.ADR.documentNumber(adrRoot, normalizedPath);
                if (semanticNumber.isEmpty()) continue;
                UUID expectedId = RepositoryDocumentInventory.canonicalSourceId(
                        scope.projectId(), scope.sourceId(), normalizedPath);
                if (!expectedId.equals(hit.sourceId())) continue;
                DocumentReference docRef =
                        new DocumentReference(scope.sourceId(), normalizedPath, scope.resolvedRevision());
                String evidenceRef = docRef.toEvidenceReference();
                semanticAdrReferences.add(evidenceRef);
                semanticAdrHits.add(new AdrDiscoveryTrace.SemanticHit(normalizedPath, hit.distance(),
                        hit.chunks().stream()
                                .map(chunk -> new AdrDiscoveryTrace.ChunkTrace(chunk.ordinal(), chunk.distance()))
                                .toList()));
                semanticChunkHits.put(normalizedPath, hit.chunks());
                int existing = indexOfReference(docCandidates, evidenceRef);
                if (existing >= 0) {
                    docCandidates.set(existing, docCandidates.get(existing).withQuestionDiscovery(0));
                } else if (seenReferences.add(evidenceRef)) {
                    String adrNumber = semanticNumber.get();
                    docCandidates.add(new DocumentCandidate(
                            "ADR_DOCUMENT", normalizedPath, "ADR-" + adrNumber,
                            RepositoryContextLayer.ADR, evidenceRef, occurredAt,
                            scope.sourceId().toString(), normalizedPath, adrNumber,
                            0, false, 0, false, true));
                }
            }
            // Story 0273 D2: fuse the semantic ranking with the lexical top N only. Every lexical match
            // stays an admission candidate (Story 0260: no new selected-document quota).
            List<String> lexicalFusionInput = fusionLexicalDepth > 0
                    ? lexicalRankedAdrReferences.subList(0, Math.min(fusionLexicalDepth, lexicalRankedAdrReferences.size()))
                    : lexicalRankedAdrReferences;
            Map<String, Integer> fusedAdrScores = retrievalFusionService.fuseReferences(
                    lexicalFusionInput, semanticAdrReferences, 60, adrFusionLexicalWeight, adrFusionSemanticWeight);
            if (!fusedAdrScores.isEmpty()) {
                for (int index = 0; index < docCandidates.size(); index++) {
                    DocumentCandidate candidate = docCandidates.get(index);
                    Integer fusedScore = fusedAdrScores.get(candidate.evidenceRef());
                    if (candidate.kind().equals("ADR_DOCUMENT") && fusedScore != null) {
                        docCandidates.set(index, candidate.withHybridRrfScore(fusedScore));
                    }
                }
            }
        }

        // Admission uses metadata only; candidate bodies are not read to establish this order.
        docCandidates.sort(priorityComparator);
        // Story 0311 / ADR-080 D19: discovered Stories compete by slots, never by score with ADRs.
        StoryLexicalDiscovery.Discovery discoveredStories = questionDriven && storyDiscovery != null && storyDiscovery.enabled()
                ? storyDiscovery.discover(scope, resolved.workspace, request.question(), seenReferences, occurredAt, warnings,
                        request.documentaryStrict() || semanticRetrievalCollector == null ? null
                                : semanticRetrievalCollector.discoverCandidates(
                                        DocumentCorpus.ENGINEERING_STORY, request, questionVector))
                : null;
        List<DocumentCandidate> slottedCandidates = discoveredStories == null ? docCandidates
                : StoryLexicalDiscovery.composeSlots(docCandidates, discoveredStories.candidates(),
                        storyDiscovery.slots(docCandidates.stream().anyMatch(DocumentCandidate::isMainStory)));
        List<DocumentCandidate> admittedCandidates = slottedCandidates.stream()
                .limit(budgetPolicy.maxSelectedDocuments())
                .toList();
        List<String> fusedAdrPaths = docCandidates.stream()
                .filter(candidate -> candidate.kind().equals("ADR_DOCUMENT"))
                .map(DocumentCandidate::path)
                .toList();

        // Budget loop: deterministic enforcement per Story 0119 §5.2
        Map<String, String> admissionReasons = new LinkedHashMap<>();
        Map<String, Integer> admissionShares = new LinkedHashMap<>();
        Map<String, List<AdrDiscoveryTrace.CharRange>> admittedExcerpts = new LinkedHashMap<>();
        Map<String, Map<Integer, AdrDiscoveryTrace.CharRange>> admittedChunkRanges = new LinkedHashMap<>();
        List<RepositoryEvidence> selected = admitWithinBudget(admittedCandidates, scope, resolved,
                storyDiscoveryResult, occurredAt, lexicalRankedAdrReferences, semanticAdrReferences,
                admissionReasons, semanticChunkHits, admissionShares, admittedExcerpts, admittedChunkRanges,
                discoveredStories);

        // Story 0273 D3: a confident top semantic hit replaces the lowest-ranked admitted ADR.
        boolean semanticFloorApplied = false;
        DocumentCandidate floorCandidate = semanticFloorCandidate(
                slottedCandidates, semanticAdrReferences, semanticAdrHits, selected);
        if (floorCandidate != null) {
            List<DocumentCandidate> reordered = floorOrder(slottedCandidates, selected, floorCandidate);
            Map<String, String> retryReasons = new LinkedHashMap<>();
            Map<String, Integer> retryShares = new LinkedHashMap<>();
            Map<String, List<AdrDiscoveryTrace.CharRange>> retryExcerpts = new LinkedHashMap<>();
            Map<String, Map<Integer, AdrDiscoveryTrace.CharRange>> retryChunkRanges = new LinkedHashMap<>();
            List<RepositoryEvidence> retry = admitWithinBudget(
                    reordered.stream().limit(budgetPolicy.maxSelectedDocuments()).toList(),
                    scope, resolved, storyDiscoveryResult, occurredAt,
                    lexicalRankedAdrReferences, semanticAdrReferences, retryReasons,
                    semanticChunkHits, retryShares, retryExcerpts, retryChunkRanges, discoveredStories);
            if (retry.stream().anyMatch(evidence -> floorCandidate.evidenceRef().equals(evidence.reference()))) {
                selected = retry;
                admissionReasons = retryReasons;
                admissionShares = retryShares;
                admittedExcerpts = retryExcerpts;
                admittedChunkRanges = retryChunkRanges;
                semanticFloorApplied = true;
            }
        }

        if (questionDriven) {
            Map<String, Map<Integer, AdrDiscoveryTrace.CharRange>> rangesByPath = admittedChunkRanges;
            List<AdrDiscoveryTrace.SemanticHit> tracedSemanticHits = semanticAdrHits.stream()
                    .map(hit -> {
                        Map<Integer, AdrDiscoveryTrace.CharRange> ranges = rangesByPath.getOrDefault(hit.path(), Map.of());
                        return ranges.isEmpty() ? hit : new AdrDiscoveryTrace.SemanticHit(hit.path(), hit.distance(),
                                hit.chunks().stream().map(chunk -> chunk.withRange(ranges.get(chunk.ordinal()))).toList());
                    })
                    .toList();
            traceOut.set(new AdrDiscoveryTrace(lexicalAdrPaths, tracedSemanticHits, fusedAdrPaths,
                    selected.stream()
                            .filter(evidence -> "ADR_DOCUMENT".equals(evidence.kind()))
                            .map(evidence -> evidence.provenance() == null
                                    ? evidence.reference() : evidence.provenance().originatingFile())
                            .toList(),
                    adrOnly(admissionReasons, docCandidates), semanticFloorApplied,
                    lexicalEligiblePaths, lexicalCutoffApplied,
                    adrOnly(admissionShares, docCandidates), adrRanges(adrRoot, admittedExcerpts)));
        }
        if (discoveredStories != null) {
            storyTraceOut.set(storyTrace(discoveredStories, admissionReasons, admittedExcerpts));
        }
        return List.copyOf(selected);
    }

    /**
     * Story 0119 budget loop, extracted for Story 0273: admits candidates in order within the
     * per-document and total character budgets and records why each one was or was not admitted
     * (Story 0273 D1). Story 0274 D2 shares the remaining total fairly between non-main documents.
     */
    private List<RepositoryEvidence> admitWithinBudget(
            List<DocumentCandidate> admittedCandidates,
            RepositoryRevisionScope scope,
            ResolvedWorkspace resolved,
            SecureRepositoryContentReader.ReadResult storyDiscoveryResult,
            Instant occurredAt,
            List<String> lexicalRankedAdrReferences,
            List<String> semanticAdrReferences,
            Map<String, String> reasons,
            Map<String, List<SemanticRetrievalContextCollector.ChunkHit>> chunkHits,
            Map<String, Integer> shares,
            Map<String, List<AdrDiscoveryTrace.CharRange>> excerpts,
            Map<String, Map<Integer, AdrDiscoveryTrace.CharRange>> chunkRanges,
            StoryLexicalDiscovery.Discovery discoveredStories
    ) {
        int remainingAggregateBudget = budgetPolicy.maxTotalCharacters();
        List<RepositoryEvidence> selected = new ArrayList<>();

        for (int position = 0; position < admittedCandidates.size(); position++) {
            DocumentCandidate candidate = admittedCandidates.get(position);
            if (remainingAggregateBudget <= 0) {
                reasons.put(candidate.path(), ADMISSION_BUDGET_EXHAUSTED);
                continue;
            }

            // Story 0274 D2: the main Story keeps the per-document limit (PR #245); every other
            // document gets a fair share of what remains, and a short one passes its unused share on.
            int share = candidate.isMainStory()
                    ? remainingAggregateBudget
                    : remainingAggregateBudget / (admittedCandidates.size() - position);
            int effectiveMaxPerDoc = Math.min(budgetPolicy.maxCharactersPerDocument(), Math.max(1, share));

            // Story 0243 (human decision, supersedes Story 0119 section 5.2 note 3):
            // an oversized document is admitted truncated at the limit with an
            // explicit TRUNCATED status instead of being excluded, so long ADRs
            // remain available as declared partial evidence.
            SecureRepositoryContentReader.ReadResult result = candidate.isMainStory()
                    ? applyLimit(storyDiscoveryResult, effectiveMaxPerDoc)
                    : contentReader.read(
                            resolved.workspace, candidate.path(), effectiveMaxPerDoc);

            if (result.status() == SecureRepositoryContentReader.ReadResult.Status.SKIPPED) {
                log.warn("Document {} was skipped by the content reader ({})", candidate.path(), result.reason());
                reasons.put(candidate.path(), "SKIPPED:" + warningCode(result.reason()));
                continue;
            }
            if (result.status() == SecureRepositoryContentReader.ReadResult.Status.TRUNCATED) {
                log.info("Document {} admitted truncated at {} characters", candidate.path(), effectiveMaxPerDoc);
            }
            if (result.status() == SecureRepositoryContentReader.ReadResult.Status.UNAVAILABLE
                    || result.text() == null) {
                log.warn("Document {} is unavailable, excluding from evidence", candidate.path());
                reasons.put(candidate.path(), "UNAVAILABLE");
                continue;
            }

            RepositoryEvidenceContent.Status contentStatus = mapStatus(result.status());
            String contentText = result.text();
            String reason = result.reason();
            shares.put(candidate.path(), effectiveMaxPerDoc);

            // Story 0276 D2/D3: an oversized semantic ADR becomes header + matched chunks.
            AdrExcerptBuilder.Excerpt excerpt = null;
            List<SemanticRetrievalContextCollector.ChunkHit> hits = chunkHits.getOrDefault(candidate.path(), List.of());
            if (result.status() == SecureRepositoryContentReader.ReadResult.Status.TRUNCATED
                    && !candidate.isMainStory() && "ADR_DOCUMENT".equals(candidate.kind()) && !hits.isEmpty()) {
                String whole = wholeDocument(resolved, candidate.path());
                String adrNumber = adrNumber(candidate.path());
                if (whole != null && adrNumber != null) {
                    // Story 0277 D3: chunk ranges for the trace, whatever the switch.
                    chunkRanges.put(candidate.path(), AdrExcerptBuilder.verifiedChunkRanges(whole, adrNumber, hits));
                    if (adrExcerptEnabled) {
                        excerpt = AdrExcerptBuilder.build(whole, adrNumber, hits, effectiveMaxPerDoc,
                                adrExcerptNearTieDistance).orElse(null);
                    }
                }
            }
            if (excerpt != null) {
                contentText = excerpt.text();
                reason = excerpt.reason();
                excerpts.put(candidate.path(), excerpt.ranges());
            }

            // Story 0311: title, stated status and best passages of a Story found by the question.
            StoryLexicalDiscovery.RegistryLink registryLink = null;
            boolean fileStatesStatus = false;
            if (discoveredStories != null && candidate.isDiscoveredStory()) {
                registryLink = discoveredStories.registry().get(candidate.path());
                String whole = contentStatus == RepositoryEvidenceContent.Status.TRUNCATED
                        ? wholeDocument(resolved, candidate.path()) : contentText;
                fileStatesStatus = StoryExcerptBuilder.statesStatus(whole);
                StoryExcerptBuilder.Excerpt storyExcerpt = StoryExcerptBuilder.build(whole,
                        "%04d".formatted(candidate.storyNumber()), discoveredStories.chunkHits(candidate.path()),
                        discoveredStories.termWeights(), effectiveMaxPerDoc).orElse(null);
                if (storyExcerpt != null) {
                    contentText = storyExcerpt.text();
                    reason = storyExcerpt.reason();
                }
                excerpts.put(candidate.path(), storyExcerpt != null ? storyExcerpt.ranges()
                        : List.of(new AdrDiscoveryTrace.CharRange(0, contentText.length())));
                reasons.put(candidate.path(), storyExcerpt != null ? ADMISSION_ADMITTED_EXCERPT
                        : contentStatus == RepositoryEvidenceContent.Status.TRUNCATED
                        ? ADMISSION_ADMITTED_TRUNCATED : ADMISSION_ADMITTED);
            }

            RepositoryEvidenceContent content = new RepositoryEvidenceContent(
                    contentStatus, contentText, reason,
                    DocumentBudgetPolicy.POLICY_ID, COLLECTOR_VERSION,
                    scope.resolvedRevision());

            // Determine layer and parse ADR status if needed
            RepositoryContextLayer layer = candidate.layer();
            DocumentStatus docStatus = DocumentStatus.UNKNOWN;
            String supersededBy = null;
            if (candidate.kind().equals("ADR_DOCUMENT") && contentText != null) {
                AdrStatusParser.AdrStatusResult parsed = adrStatusParser.parse(contentText);
                docStatus = parsed.status();
                supersededBy = parsed.supersededBy();
            }

            Map<String, String> extractionMeta = buildExtractionMeta(scope, candidate.path(), candidate.kind(),
                    docStatus, supersededBy);
            extractionMeta.put("discoveryModes", discoveryModes(candidate));
            String channels = discoveryChannels(candidate, lexicalRankedAdrReferences, semanticAdrReferences);
            if (channels != null) {
                extractionMeta.put("discoveryChannels", channels);
            }
            if (candidate.questionDiscovered()) {
                extractionMeta.put("questionDiscoveryRelevance",
                        Integer.toString(candidate.discoveryRelevance()));
            }
            if (registryLink != null) {
                extractionMeta.put("discoveryChannels", discoveredStories.channels(candidate.path()));
                extractionMeta.put("storyDocumentScore", Integer.toString(
                        storyScore(discoveredStories.candidates().indexOf(candidate))));
                extractionMeta.put(DeliveredRanges.METADATA_KEY,
                        DeliveredRanges.format(excerpts.get(candidate.path())));
                extractionMeta.putAll(StoryLexicalDiscovery.metadata(registryLink, fileStatesStatus));
            }
            if (candidate.hybridRrfScore() > 0) {
                extractionMeta.put("adrHybridRrfScore", Integer.toString(candidate.hybridRrfScore()));
            }

            RepositoryEvidence evidence = evidenceFactory.create(
                    metadata(),
                    new EvidenceFactory.EvidenceInput(
                            candidate.layer(),
                            candidate.kind(),
                            candidate.evidenceRef(),
                            registryLink == null ? candidate.label()
                                    : StoryLexicalDiscovery.summary(candidate, registryLink, fileStatesStatus),
                            occurredAt,
                            List.of(),
                            scope.sourceId().toString(),
                            candidate.path(),
                            candidate.evidenceRef()),
                    budgetPolicy.maxCharactersPerDocument());

            evidence = evidence.withContent(content);
            evidence = evidence.withExtractionMetadata(extractionMeta);
            selected.add(evidence);

            if (registryLink == null) reasons.put(candidate.path(), excerpt != null ? ADMISSION_ADMITTED_EXCERPT
                    : contentStatus == RepositoryEvidenceContent.Status.TRUNCATED
                    ? ADMISSION_ADMITTED_TRUNCATED : ADMISSION_ADMITTED);

            // Charge actual retained content length
            remainingAggregateBudget -= contentText.length();
        }
        return selected;
    }

    /**
     * Story 0276 D2: the whole document read at the resolved revision through the secure reader, or
     * {@code null}. The chunk hits only choose which ranges of this text are admitted.
     */
    private String wholeDocument(ResolvedWorkspace resolved, String path) {
        SecureRepositoryContentReader.ReadResult whole =
                contentReader.read(resolved.workspace, path, DISCOVERY_MAX_CHARACTERS);
        if (whole == null || whole.status() != SecureRepositoryContentReader.ReadResult.Status.COMPLETE) return null;
        return whole.text();
    }

    private static String adrNumber(String path) {
        String fileName = path.substring(path.lastIndexOf('/') + 1);
        if (!fileName.startsWith("ADR-") || !fileName.endsWith(".md")) return null;
        return fileName.substring("ADR-".length(), fileName.length() - ".md".length());
    }

    /** Story 0273 D3: the top semantic ADR when it is confident enough and was not admitted. */
    private DocumentCandidate semanticFloorCandidate(
            List<DocumentCandidate> docCandidates,
            List<String> semanticAdrReferences,
            List<AdrDiscoveryTrace.SemanticHit> semanticAdrHits,
            List<RepositoryEvidence> selected
    ) {
        if (semanticFloorDistance <= 0 || semanticAdrReferences.isEmpty() || semanticAdrHits.isEmpty()) {
            return null;
        }
        if (semanticAdrHits.getFirst().distance() > semanticFloorDistance) return null;
        String topReference = semanticAdrReferences.getFirst();
        if (selected.stream().anyMatch(evidence -> topReference.equals(evidence.reference()))) return null;
        if (selected.stream().noneMatch(evidence -> "ADR_DOCUMENT".equals(evidence.kind()))) return null;
        int index = indexOfReference(docCandidates, topReference);
        return index < 0 ? null : docCandidates.get(index);
    }

    /**
     * Story 0273 D3: admitted candidates in their order, the floor candidate in place of the
     * lowest-ranked admitted ADR, then the remaining candidates in their original order.
     */
    static List<DocumentCandidate> floorOrder(
            List<DocumentCandidate> docCandidates, List<RepositoryEvidence> selected,
            DocumentCandidate floorCandidate) {
        Set<String> admitted = new LinkedHashSet<>();
        selected.forEach(evidence -> admitted.add(evidence.reference()));
        String lowestAdmittedAdr = null;
        for (RepositoryEvidence evidence : selected) {
            if ("ADR_DOCUMENT".equals(evidence.kind())) lowestAdmittedAdr = evidence.reference();
        }
        List<DocumentCandidate> head = new ArrayList<>();
        List<DocumentCandidate> tail = new ArrayList<>();
        for (DocumentCandidate candidate : docCandidates) {
            if (candidate.evidenceRef().equals(floorCandidate.evidenceRef())) continue;
            if (candidate.evidenceRef().equals(lowestAdmittedAdr)) {
                head.add(floorCandidate);
                tail.add(candidate);
            } else if (admitted.contains(candidate.evidenceRef())) {
                head.add(candidate);
            } else {
                tail.add(candidate);
            }
        }
        List<DocumentCandidate> ordered = new ArrayList<>(head);
        ordered.addAll(tail);
        return ordered;
    }

    /**
     * Story 0274 D1: a question-driven request has a main Story only when its scope names one. Without
     * a question, the legacy rule (first Story of the context) is unchanged.
     */
    private static EngineeringStorySnapshot mainStory(
            List<EngineeringStorySnapshot> stories, RepositoryRevisionScope scope, boolean questionDriven) {
        if (!questionDriven) {
            return stories.isEmpty() ? null : stories.getFirst();
        }
        if (scope.storyId() == null) {
            return null;
        }
        return stories.stream()
                .filter(story -> scope.storyId().equals(story.id()))
                .findFirst()
                .orElse(null);
    }

    /** Story 0275 D1: an unreported matched-term count never excludes a hit. */
    private boolean coversEnough(AdrDocumentDiscoveryIndex.Hit hit, int questionTerms) {
        if (hit.matchedTerms() < 0) return true;
        return hit.matchedTerms() >= lexicalMinTermCoverage * questionTerms;
    }

    /** Single-channel RRF on the 0-100 scale of the ADR score: 100 for the first Story, 98 for the second. */
    static int storyScore(int position) {
        return (int) Math.round(100.0 * 61 / (61 + position));
    }

    private static Map<String, List<AdrDiscoveryTrace.CharRange>> adrRanges(
            String adrRoot, Map<String, List<AdrDiscoveryTrace.CharRange>> ranges) {
        Map<String, List<AdrDiscoveryTrace.CharRange>> result = new LinkedHashMap<>(ranges);
        result.keySet().removeIf(path -> DocumentCorpus.ADR.documentNumber(adrRoot, path).isEmpty());
        return result;
    }

    private static StoryDiscoveryTrace storyTrace(
            StoryLexicalDiscovery.Discovery discovery, Map<String, String> reasons,
            Map<String, List<AdrDiscoveryTrace.CharRange>> ranges) {
        Map<String, String> admissions = new LinkedHashMap<>();
        Map<String, String> statuses = new LinkedHashMap<>();
        Map<String, List<AdrDiscoveryTrace.CharRange>> delivered = new LinkedHashMap<>();
        for (DocumentCandidate candidate : discovery.candidates()) {
            String path = candidate.path();
            admissions.put(path, reasons.getOrDefault(path, ADMISSION_CORPUS_SLOT_LIMIT));
            if (ranges.containsKey(path)) {
                delivered.put(path, ranges.get(path));
                statuses.put(path, discovery.registry().get(path).status());
            }
        }
        return new StoryDiscoveryTrace(discovery.lexicalPaths(),
                discovery.candidates().stream().map(DocumentCandidate::path).toList(),
                admissions, statuses, delivered,
                discovery.semanticHits() == null ? null : discovery.semanticHits().stream()
                        .map(hit -> new AdrDiscoveryTrace.SemanticHit(hit.path(), hit.distance(), hit.chunks().stream()
                                .map(chunk -> new AdrDiscoveryTrace.ChunkTrace(chunk.ordinal(), chunk.distance()))
                                .toList()))
                        .toList(),
                discovery.semanticHits() == null ? null : discovery.semanticFirst(),
                discovery.distanceGap(), discovery.withheld());
    }

    private static <V> Map<String, V> adrOnly(Map<String, V> reasons, List<DocumentCandidate> candidates) {
        Set<String> adrPaths = new LinkedHashSet<>();
        candidates.stream().filter(candidate -> candidate.kind().equals("ADR_DOCUMENT"))
                .forEach(candidate -> adrPaths.add(candidate.path()));
        Map<String, V> result = new LinkedHashMap<>();
        reasons.forEach((path, reason) -> {
            if (adrPaths.contains(path)) result.put(path, reason);
        });
        return result;
    }

    private int indexOfReference(List<DocumentCandidate> candidates, String reference) {
        for (int index = 0; index < candidates.size(); index++) {
            if (candidates.get(index).evidenceRef().equals(reference)) return index;
        }
        return -1;
    }

    /**
     * Story 0271 D5 (ADR-085 section 2): the channels that made an ADR eligible, in a fixed order.
     * Fusion and ranking are unchanged; this is provenance only.
     */
    static String discoveryChannels(
            DocumentCandidate candidate, List<String> lexicalReferences, List<String> semanticReferences) {
        if (!candidate.kind().equals("ADR_DOCUMENT")) return null;
        List<String> channels = new ArrayList<>(3);
        if (candidate.relationshipDiscovered()) channels.add(CHANNEL_STORY_RELATION);
        if (lexicalReferences.contains(candidate.evidenceRef())) channels.add(CHANNEL_QUESTION_LEXICAL);
        if (semanticReferences.contains(candidate.evidenceRef())) channels.add(CHANNEL_QUESTION_SEMANTIC);
        return channels.isEmpty() ? null : String.join(",", channels);
    }

    /**
     * Story 0271 D2: maps a semantic omission to a warning. {@code DISABLED} is configuration and
     * yields none (P2). A revision mismatch or a failed comparison names both SHAs so an agent can pin the indexed revision.
     */
    static String semanticOmissionWarning(
            String code, SemanticRetrievalContextCollector.AdrCandidateDiscovery discovery) {
        if (discovery == null || discovery.omission() == null
                || discovery.omission() == SemanticRetrievalContextCollector.AdrOmission.DISABLED) {
            return null;
        }
        String warning = code + ":" + discovery.omission().name();
        if (discovery.omission() == SemanticRetrievalContextCollector.AdrOmission.COVERAGE_REVISION_MISMATCH
                || discovery.omission()
                == SemanticRetrievalContextCollector.AdrOmission.CORPUS_DIGEST_UNAVAILABLE) {
            warning += ":scopeRevision=" + warningCode(discovery.scopeRevision())
                    + ":coverageRevision=" + warningCode(discovery.coverageRevision());
        }
        return warning;
    }

    /** Keeps warnings content-free: reason codes and SHAs only, bounded length. */
    static String warningCode(String value) {
        if (value == null || value.isBlank()) return "UNKNOWN";
        String code = value.replaceAll("[^A-Za-z0-9_]", "_");
        return code.length() > 64 ? code.substring(0, 64) : code;
    }

    private String discoveryModes(DocumentCandidate candidate) {
        if (candidate.relationshipDiscovered() && candidate.questionDiscovered()) return "RELATION,QUESTION";
        if (candidate.relationshipDiscovered()) return "RELATION";
        if (candidate.questionDiscovered()) return "QUESTION";
        return "UNKNOWN";
    }

    private static class ResolvedWorkspace {
        final SynchronizedWorkspace workspace;
        final Instant occurredAt;
        ResolvedWorkspace(SynchronizedWorkspace workspace, Instant occurredAt) {
            this.workspace = workspace;
            this.occurredAt = occurredAt;
        }
    }

    private ResolvedWorkspace resolveWorkspace(RepositoryRevisionScope scope, ContextRequest request) {
        try {
            Optional<Source> sourceOpt = sourceRepository.findById(scope.sourceId());
            if (sourceOpt.isEmpty()) {
                return null;
            }
            Source source = sourceOpt.get();
            SynchronizedWorkspace workspace = request.documentaryStrict()
                    ? request.documentaryCheckout(source.getId().toString(), scope.resolvedRevision()).orElseThrow()
                    : workspaceManager.synchronize(source, scope.resolvedRevision());
            Instant occurredAt = source.getLastSynchronizedAt() != null
                    ? source.getLastSynchronizedAt()
                    : UNAVAILABLE_SYNC_TIMESTAMP;
            return new ResolvedWorkspace(workspace, occurredAt);
        } catch (Exception e) {
            log.warn("Workspace resolution failed for source {}: {}", scope.sourceId(), e.getMessage());
            return null;
        }
    }

    /**
     * The ADR file of a number, with or without a slug (Story 0329 D3). Without such a file, the plain name:
     * reading it reports the absence. A number carried by several files gives none.
     */
    private String resolveAdrPath(SynchronizedWorkspace workspace, String adrRoot, String adrNumber,
                                  List<String> warnings) {
        String padded = adrNumber;
        while (padded.length() < 3) {
            padded = "0" + padded;
        }
        String plain = adrRoot + "/ADR-" + padded + ".md";
        List<String> files = adrFiles(workspace, adrRoot, padded);
        if (files.size() > 1) {
            String warning = DocumentCorpus.ADR.reasonPrefix() + "_DUPLICATE_NUMBER:" + padded;
            if (!warnings.contains(warning)) warnings.add(warning);
            return null;
        }
        return files.isEmpty() ? plain : files.getFirst();
    }

    /** Direct children of the ADR root carrying this number; none when the root crosses a symbolic link. */
    private static List<String> adrFiles(SynchronizedWorkspace workspace, String adrRoot, String number) {
        if (workspace == null || workspace.path() == null) return List.of();
        Path directory = workspace.path();
        for (String segment : adrRoot.split("/")) {
            directory = directory.resolve(segment);
            if (Files.isSymbolicLink(directory)) return List.of();
        }
        if (!Files.isDirectory(directory, LinkOption.NOFOLLOW_LINKS)) return List.of();
        try (var entries = Files.list(directory)) {
            return entries.map(entry -> adrRoot + "/" + entry.getFileName())
                    .filter(path -> DocumentCorpus.ADR.documentNumber(adrRoot, path).filter(number::equals).isPresent())
                    .sorted()
                    .toList();
        } catch (IOException | UncheckedIOException unavailable) {
            return List.of();
        }
    }

    private Map<String, String> buildExtractionMeta(
            RepositoryRevisionScope scope,
            String path,
            String kind,
            DocumentStatus status,
            String supersededBy
    ) {
        Map<String, String> meta = new LinkedHashMap<>();
        meta.put("resolvedRevision", scope.resolvedRevision());
        meta.put("documentKind", kind);
        meta.put("documentPath", path);
        if (status != null) {
            meta.put("documentStatus", status.name());
        }
        if (supersededBy != null) {
            meta.put("supersededBy", supersededBy);
        }
        return meta;
    }

    private Map<String, String> buildExtractionMeta(
            RepositoryRevisionScope scope,
            String path,
            String kind,
            DocumentStatus status
    ) {
        return buildExtractionMeta(scope, path, kind, status, null);
    }

    private RepositoryEvidenceContent.Status mapStatus(
            SecureRepositoryContentReader.ReadResult.Status readStatus) {
        return switch (readStatus) {
            case COMPLETE -> RepositoryEvidenceContent.Status.COMPLETE;
            case TRUNCATED -> RepositoryEvidenceContent.Status.TRUNCATED;
            case SKIPPED -> RepositoryEvidenceContent.Status.SKIPPED;
            case UNAVAILABLE -> RepositoryEvidenceContent.Status.UNAVAILABLE;
        };
    }

    private SecureRepositoryContentReader.ReadResult applyLimit(
            SecureRepositoryContentReader.ReadResult result,
            int maximumCharacters
    ) {
        if (result != null
                && result.status() == SecureRepositoryContentReader.ReadResult.Status.COMPLETE
                && result.text().length() > maximumCharacters) {
            return new SecureRepositoryContentReader.ReadResult(
                    SecureRepositoryContentReader.ReadResult.Status.SKIPPED,
                    null,
                    "INPUT_TOO_LARGE");
        }
        return result;
    }

    private String normalizePath(String path) {
        if (path == null) return "";
        return path.replace('\\', '/').replaceAll("^/+", "");
    }

    private String buildStorySummary(EngineeringStorySnapshot storySnapshot) {
        String title = storySnapshot.title();
        String status = storySnapshot.status();
        return (title != null ? title : "Story") + (status != null ? " — " + status : "");
    }

    private EvidenceFactory.ContextRequestMetadata metadata() {
        return new EvidenceFactory.ContextRequestMetadata(
                collectorId(), collectorVersion(), SOURCE_TYPE);
    }
}
