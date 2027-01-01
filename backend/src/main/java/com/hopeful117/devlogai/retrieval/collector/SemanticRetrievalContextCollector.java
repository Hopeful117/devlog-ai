package com.hopeful117.devlogai.retrieval.collector;

import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentRoots;
import com.hopeful117.devlogai.repositorycontext.DocumentRootsResolver;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.collector.EvidenceFactory;
import com.hopeful117.devlogai.repositorycontext.collector.RepositoryContextCollector;
import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole;
import com.hopeful117.devlogai.retrieval.config.EmbeddingClientProperties;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import com.hopeful117.devlogai.retrieval.entity.RetrievalDocument;
import com.hopeful117.devlogai.retrieval.guard.OutboundEmbeddingContentGuard;
import com.hopeful117.devlogai.retrieval.repository.RetrievalDocumentRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.retrieval.service.CorpusDigestService;
import com.hopeful117.devlogai.retrieval.space.VectorQueryIsolation;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentityResolver;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.beans.factory.annotation.Autowired;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

@Component
@Order(50)
public class SemanticRetrievalContextCollector implements RepositoryContextCollector {

    private static final Logger log = LoggerFactory.getLogger(SemanticRetrievalContextCollector.class);

    private final EmbeddingClient embeddingClient;
    private final EmbeddingClientProperties embeddingClientProperties;
    private final RetrievalDocumentRepository retrievalDocumentRepository;
    private final EvidenceFactory evidenceFactory;
    private final RetrievalCorpusGenerationRepository generationRepository;
    private final CorpusDigestService digestService;
    private final VectorSpaceIdentityResolver vectorSpaceResolver;
    private final VectorQueryIsolation vectorQueryIsolation;

    @Value("${devlog.retrieval.semantic.enabled:false}")
    private boolean enabled;

    @Value("${devlog.retrieval.adr-semantic.enabled:false}")
    private boolean adrSemanticEnabled;

    /** Story 0313: only used by Story discovery, whose master switch is story-lexical.enabled. */
    @Value("${devlog.retrieval.story-semantic.enabled:false}")
    private boolean storySemanticEnabled;

    @Value("${devlog.retrieval.semantic.max-results:10}")
    private int maxResults;

    @Value("${devlog.retrieval.semantic.max-distance:0.4}")
    private float maxDistance;

    @Autowired
    public SemanticRetrievalContextCollector(
            EmbeddingClient embeddingClient,
            EmbeddingClientProperties embeddingClientProperties,
            RetrievalDocumentRepository retrievalDocumentRepository,
            EvidenceFactory evidenceFactory,
            RetrievalCorpusGenerationRepository generationRepository,
            CorpusDigestService digestService,
            VectorSpaceIdentityResolver vectorSpaceResolver,
            VectorQueryIsolation vectorQueryIsolation) {
        this.embeddingClient = embeddingClient;
        this.embeddingClientProperties = embeddingClientProperties;
        this.retrievalDocumentRepository = retrievalDocumentRepository;
        this.evidenceFactory = evidenceFactory;
        this.generationRepository = generationRepository;
        this.digestService = digestService;
        this.vectorSpaceResolver = vectorSpaceResolver;
        this.vectorQueryIsolation = vectorQueryIsolation;
    }

    public SemanticRetrievalContextCollector(
            EmbeddingClient embeddingClient,
            EmbeddingClientProperties embeddingClientProperties,
            RetrievalDocumentRepository retrievalDocumentRepository,
            EvidenceFactory evidenceFactory,
            VectorSpaceIdentityResolver vectorSpaceResolver) {
        this(embeddingClient, embeddingClientProperties, retrievalDocumentRepository,
                evidenceFactory, null, null, vectorSpaceResolver, VectorQueryIsolation.direct());
    }

    @Override
    public String collectorId() { return "semantic-retrieval"; }

    @Override
    public String collectorVersion() { return "v1"; }

    @Override
    public List<RepositoryEvidence> collect(ContextRequest request) {
        if (request.documentaryStrict() || !enabled) {
            return List.of();
        }

        String queryText = buildQueryText(request);
        if (queryText.isBlank()) {
            return List.of();
        }

        UUID projectId = request.analysisContext().project().id();
        // Story 0268 D1: no Core-configured vector space, no vector comparison.
        String vectorSpaceId = vectorSpaceResolver.expectedKey().orElse(null);
        if (vectorSpaceId == null) {
            return List.of();
        }

        if (guardBlocks(queryText, projectId)) {
            return List.of();
        }

        float[] queryEmbedding;
        try {
            var response = embeddingClient.embed(
                    List.of(queryText), embeddingClientProperties.defaultModel(), EmbeddingRole.QUERY);
            if (response.isEmpty() || response.get().embeddings().isEmpty()) {
                log.warn("[{}] embedding returned empty response for project {}", collectorId(), projectId);
                return List.of();
            }
            if (!vectorSpaceResolver.compatible(response.get())) {
                log.warn("[{}] query embedding vector space incompatible for project {}",
                        collectorId(), projectId);
                return List.of();
            }
            queryEmbedding = response.get().embeddings().get(0);
        } catch (Exception e) {
            log.warn("[{}] embedding call failed for project {}: {}", collectorId(), projectId, e.getMessage());
            return List.of();
        }

        List<RetrievalDocument> candidates;
        try {
            final float[] vector = queryEmbedding;
            candidates = vectorQueryIsolation.query(() -> retrievalDocumentRepository.findByProjectIdAndSimilarity(
                    projectId, vectorSpaceId, vector, maxResults, maxDistance));
        } catch (Exception e) {
            log.warn("[{}] pgvector similarity query failed for project {}: {}", collectorId(), projectId, e.getMessage());
            return List.of();
        }

        List<RepositoryEvidence> results = new ArrayList<>();
        for (RetrievalDocument doc : candidates) {
            RepositoryEvidence evidence = evidenceFactory.create(
                    metadata(),
                    new EvidenceFactory.EvidenceInput(
                            layerFor(doc.getSourceType()),
                            doc.getSourceType(),
                            doc.getSourceType().toLowerCase() + ":" + doc.getSourceId(),
                            buildSummary(doc, request.budget().maximumSummaryCharacters()),
                            doc.getIndexedAt(),
                            List.of(),
                            null, null,
                            doc.getSourceId().toString()),
                    request.budget().maximumSummaryCharacters());
            if (doc.getContent() != null && !doc.getContent().isBlank()) {
                evidence = evidence.withContent(new RepositoryEvidenceContent(
                        RepositoryEvidenceContent.Status.COMPLETE,
                        doc.getContent(),
                        null, "semantic-retrieval-v1", collectorVersion(), null));
            }
            evidence = evidence.withExtractionMetadata(java.util.Map.of(
                    "collectorId", collectorId(),
                    "collectorVersion", collectorVersion(),
                    "trustTier", doc.getTrustTier()));
            results.add(evidence);
        }
        return List.copyOf(results);
    }

    /**
     * Candidate-only ADR channel. Indexed text is never exposed as evidence;
     * the document collector resolves and securely reads the pinned body.
     */
    public List<AdrCandidate> discoverAdrCandidates(ContextRequest request) {
        return discoverAdrCandidatesWithDiagnostics(request).candidates();
    }

    /** ADR channel with a question vector of its own. */
    public AdrCandidateDiscovery discoverAdrCandidatesWithDiagnostics(ContextRequest request) {
        return discoverCandidates(DocumentCorpus.ADR, request, questionVector(request));
    }

    /**
     * Story 0271 D1: candidates of one corpus, with a typed omission reason when it yields nothing.
     * Reasons carry codes and revision SHAs only, never question or document text. The provider is
     * reached only through {@code vector}, and only when the index of the corpus is usable.
     */
    public AdrCandidateDiscovery discoverCandidates(
            DocumentCorpus corpus, ContextRequest request, QuestionVector vector) {
        if (request.documentaryStrict() || !semanticEnabled(corpus)) {
            return AdrCandidateDiscovery.omitted(AdrOmission.DISABLED);
        }
        if (request.question() == null || request.question().isBlank()) {
            return AdrCandidateDiscovery.omitted(AdrOmission.QUESTION_ABSENT);
        }
        if (request.revisionScope() == null) {
            return AdrCandidateDiscovery.omitted(AdrOmission.REVISION_SCOPE_ABSENT);
        }
        if (generationRepository == null) {
            return AdrCandidateDiscovery.omitted(AdrOmission.COVERAGE_ABSENT);
        }
        var scope = request.revisionScope();
        String model = embeddingClientProperties.defaultModel();
        Usability usable = usableGeneration(corpus, scope, model);
        if (usable.omission() != null) return usable.omission();

        vector.resolve();
        if (vector.omission != null) return AdrCandidateDiscovery.omitted(vector.omission);

        try {
            var candidates = searchGeneration(usable.generation(), vector.literal);
            if (!candidates.isEmpty() || stillActive(usable.generation())) {
                return AdrCandidateDiscovery.found(candidates);
            }
            // Story 0312: the generation was replaced after the check; search the new one once.
            usable = usableGeneration(corpus, scope, model);
            if (usable.omission() != null) return usable.omission();
            candidates = searchGeneration(usable.generation(), vector.literal);
            return !candidates.isEmpty() || stillActive(usable.generation())
                    ? AdrCandidateDiscovery.found(candidates)
                    : AdrCandidateDiscovery.omitted(AdrOmission.ACTIVE_GENERATION_CHANGED);
        } catch (Exception failure) {
            log.warn("[{}] {} vector query failed for project {}: {}",
                    collectorId(), corpus, scope.projectId(), failure.getMessage());
            return AdrCandidateDiscovery.omitted(AdrOmission.VECTOR_QUERY_FAILED);
        }
    }

    private DocumentRootsResolver documentRoots = DocumentRootsResolver.DEFAULTS;

    @Autowired
    public void setDocumentRoots(DocumentRootsResolver documentRoots) {
        this.documentRoots = documentRoots;
    }

    private boolean semanticEnabled(DocumentCorpus corpus) {
        return switch (corpus) {
            case ADR -> adrSemanticEnabled;
            case ENGINEERING_STORY -> storySemanticEnabled;
        };
    }

    /** The vector of a request's question, to be shared by every corpus searched for that request. */
    public QuestionVector questionVector(ContextRequest request) {
        return new QuestionVector(request);
    }

    /**
     * Story 0313: obtained from the provider on first use and at most once, whatever the outcome. A
     * refusal or a failure is kept too, so a second corpus never repeats the call. Confined to the
     * thread that handles the request.
     */
    public final class QuestionVector {
        private final ContextRequest request;
        private boolean resolved;
        private String literal;
        private AdrOmission omission;

        private QuestionVector(ContextRequest request) {
            this.request = request;
        }

        private void resolve() {
            if (resolved) return;
            resolved = true;
            UUID projectId = request.revisionScope().projectId();
            if (guardBlocks(request.question(), projectId)) {
                omission = AdrOmission.CONTENT_GUARD_BLOCKED;
                return;
            }
            omission = AdrOmission.QUERY_EMBEDDING_UNAVAILABLE;
            String model = embeddingClientProperties.defaultModel();
            try {
                var response = embeddingClient.embed(List.of(request.question()), model, EmbeddingRole.QUERY);
                if (response.isEmpty() || response.get().embeddings().size() != 1
                        || response.get().dimensions() != 1536
                        || response.get().embeddings().getFirst().length != 1536
                        || !model.equals(response.get().requestedModel())
                        || !vectorSpaceResolver.compatible(response.get())) {
                    log.warn("[{}] question embedding unavailable or incompatible for project {}",
                            collectorId(), projectId);
                    return;
                }
                literal = toVectorLiteral(response.get().embeddings().getFirst());
                omission = null;
            } catch (Exception failure) {
                log.warn("[{}] question embedding failed for project {}: {}",
                        collectorId(), projectId, failure.getMessage());
            }
        }
    }

    /** The active generation if it covers the analyzed content, otherwise the reason it does not. */
    private record Usability(RetrievalCorpusGeneration generation, AdrCandidateDiscovery omission) {
        static Usability omitted(AdrOmission reason) {
            return new Usability(null, AdrCandidateDiscovery.omitted(reason));
        }
    }

    private Usability usableGeneration(DocumentCorpus corpus, RepositoryRevisionScope scope, String model) {
        // Story 0329: an index of another root is no index of this corpus.
        DocumentRoots roots = documentRoots.rootsFor(scope.sourceId());
        var active = generationRepository.findActive(scope.projectId(), scope.sourceId(), corpus)
                .filter(generation -> generation.builtFor(corpus, roots)).orElse(null);
        if (active == null) {
            boolean building = generationRepository.findCandidate(scope.projectId(), scope.sourceId(), corpus)
                    .filter(generation -> generation.builtFor(corpus, roots)).isPresent();
            return Usability.omitted(building ? AdrOmission.COVERAGE_NOT_COMPLETE : AdrOmission.COVERAGE_ABSENT);
        }
        String vectorSpaceId = vectorSpaceResolver.expectedKey().orElse(null);
        if (vectorSpaceId == null
                || !model.equals(active.getEmbeddingModel())
                || !vectorSpaceId.equals(active.getVectorSpaceId())
                || !active.getCorpus().chunkerVersion().equals(active.getChunkerVersion())) {
            return Usability.omitted(AdrOmission.VECTOR_SPACE_MISMATCH);
        }
        return switch (digestService.compare(active, scope.resolvedRevision())) {
            case IDENTICAL -> new Usability(active, null);
            case DIFFERENT -> new Usability(null, new AdrCandidateDiscovery(List.of(),
                    AdrOmission.COVERAGE_REVISION_MISMATCH, scope.resolvedRevision(), active.getTargetRevision()));
            case UNAVAILABLE -> new Usability(null, new AdrCandidateDiscovery(List.of(),
                    AdrOmission.CORPUS_DIGEST_UNAVAILABLE, scope.resolvedRevision(), active.getTargetRevision()));
        };
    }

    private List<AdrCandidate> searchGeneration(RetrievalCorpusGeneration generation, String queryVector) {
        return vectorQueryIsolation.query(() -> retrievalDocumentRepository.findCorpusCandidates(
                        generation.getCorpus(), generation.getProjectId(), generation.getSourceRepositoryId(),
                        generation.getTargetRevision(), generation.getGenerationId(),
                        generation.getEmbeddingModel(), generation.getVectorSpaceId(),
                        generation.getChunkerVersion(), queryVector,
                        RetrievalDocumentRepository.documentChunkPrefetch(maxResults), maxResults, maxDistance)).stream()
                .filter(hit -> hit.getSourcePath() != null && hit.getSourceId() != null)
                .map(hit -> new AdrCandidate(hit.getSourceId(), hit.getSourcePath(), hit.getDistance(),
                        parseChunkHits(hit.getChunks())))
                .toList();
    }

    private boolean stillActive(RetrievalCorpusGeneration generation) {
        return generationRepository.findActive(generation.getProjectId(), generation.getSourceRepositoryId(),
                        generation.getCorpus())
                .filter(active -> active.getGenerationId().equals(generation.getGenerationId()))
                .isPresent();
    }

    /** Story 0270 D6: never sends a query that trips the guard; logs pattern names only. */
    private boolean guardBlocks(String text, UUID projectId) {
        var findings = OutboundEmbeddingContentGuard.scan(text);
        if (findings.isEmpty()) return false;
        log.warn("[{}] CONTENT_GUARD_BLOCKED {} patterns={} project={}; semantic channel skipped",
                collectorId(), OutboundEmbeddingContentGuard.VERSION,
                findings.stream().map(finding -> finding.pattern().name()).toList(), projectId);
        return true;
    }

    private static String toVectorLiteral(float[] vector) {
        StringBuilder result = new StringBuilder("[");
        for (int index = 0; index < vector.length; index++) {
            if (index > 0) result.append(',');
            result.append(vector[index]);
        }
        return result.append(']').toString();
    }

    private String buildQueryText(ContextRequest request) {
        StringBuilder sb = new StringBuilder();
        String objective = request.intent().objective();
        if (objective != null && !objective.isBlank()) {
            sb.append(objective);
        }
        if (request.guidance() != null) {
            String focus = request.guidance().focus();
            if (focus != null && !focus.isBlank()) {
                if (!sb.isEmpty()) sb.append(' ');
                sb.append(focus);
            }
            request.guidance().priorities().forEach(p -> {
                if (!sb.isEmpty()) sb.append(' ');
                sb.append(p);
            });
        }
        return sb.toString().trim();
    }

    private String buildSummary(RetrievalDocument doc, int maxChars) {
        String content = doc.getContent();
        if (content == null || content.isBlank()) {
            return doc.getTitle();
        }
        String combined = doc.getTitle() + " — " + content;
        return combined.length() <= maxChars ? combined : combined.substring(0, maxChars);
    }

    private RepositoryContextLayer layerFor(String sourceType) {
        return switch (sourceType) {
            case "INSIGHT" -> RepositoryContextLayer.VALIDATED_INSIGHT;
            case "STORY" -> RepositoryContextLayer.ROADMAP;
            case "ADR", "DECISION" -> RepositoryContextLayer.ADR;
            default -> RepositoryContextLayer.PROJECT_DOCUMENTATION;
        };
    }

    private EvidenceFactory.ContextRequestMetadata metadata() {
        return new EvidenceFactory.ContextRequestMetadata(collectorId(), collectorVersion(), "SEMANTIC_RETRIEVAL");
    }

    /** Story 0276 D2 (Q2): at most this many matched chunks per document guide the excerpt. */
    public static final int MAX_CHUNK_HITS_PER_ADR = 2;

    /**
     * Story 0276 D1: parses {@code ordinal:chunkHash:distance} entries, best first, keeping at most
     * {@link #MAX_CHUNK_HITS_PER_ADR}. A malformed entry is skipped: chunk hits only guide the
     * excerpt, and an ADR without hits keeps its prefix.
     */
    public static List<ChunkHit> parseChunkHits(String encoded) {
        if (encoded == null || encoded.isBlank()) return List.of();
        List<ChunkHit> hits = new ArrayList<>();
        for (String entry : encoded.split(",")) {
            if (hits.size() == MAX_CHUNK_HITS_PER_ADR) break;
            String[] parts = entry.trim().split(":");
            if (parts.length != 3) continue;
            try {
                int ordinal = Integer.parseInt(parts[0]);
                double distance = Double.parseDouble(parts[2]);
                if (ordinal < 0 || parts[1].isBlank()) continue;
                hits.add(new ChunkHit(ordinal, parts[1], distance));
            } catch (NumberFormatException malformed) {
                // skipped, see above
            }
        }
        return List.copyOf(hits);
    }

    /** Story 0276 D1: one matched chunk, identified by its ordinal and hash; never its text. */
    public record ChunkHit(int ordinal, String chunkHash, double distance) {}

    public record AdrCandidate(UUID sourceId, String path, double distance, List<ChunkHit> chunks) {
        public AdrCandidate {
            chunks = chunks == null ? List.of() : List.copyOf(chunks);
        }

        public AdrCandidate(UUID sourceId, String path, double distance) {
            this(sourceId, path, distance, List.of());
        }
    }

    /** Story 0271 D1: why the semantic channel of a corpus produced no candidates. */
    public enum AdrOmission {
        /** The channel is switched off; a configured state, never surfaced as a warning (P2). */
        DISABLED,
        QUESTION_ABSENT,
        REVISION_SCOPE_ABSENT,
        COVERAGE_ABSENT,
        COVERAGE_NOT_COMPLETE,
        /** The indexed documents differ from those of the analyzed revision (Story 0312). */
        COVERAGE_REVISION_MISMATCH,
        /** The two revisions could not be compared, so the index is not trusted (Story 0312). */
        CORPUS_DIGEST_UNAVAILABLE,
        /** The generation was replaced twice during one request (Story 0312). */
        ACTIVE_GENERATION_CHANGED,
        VECTOR_SPACE_MISMATCH,
        CONTENT_GUARD_BLOCKED,
        QUERY_EMBEDDING_UNAVAILABLE,
        VECTOR_QUERY_FAILED
    }

    /**
     * Candidates, or the omission reason. For {@code COVERAGE_REVISION_MISMATCH} and
     * {@code CORPUS_DIGEST_UNAVAILABLE} the scope and coverage revisions are carried so an agent can pin the indexed revision.
     */
    public record AdrCandidateDiscovery(
            List<AdrCandidate> candidates, AdrOmission omission, String scopeRevision, String coverageRevision) {
        public AdrCandidateDiscovery {
            candidates = List.copyOf(candidates);
        }

        static AdrCandidateDiscovery found(List<AdrCandidate> candidates) {
            return new AdrCandidateDiscovery(candidates, null, null, null);
        }

        static AdrCandidateDiscovery omitted(AdrOmission omission) {
            return new AdrCandidateDiscovery(List.of(), omission, null, null);
        }
    }
}
