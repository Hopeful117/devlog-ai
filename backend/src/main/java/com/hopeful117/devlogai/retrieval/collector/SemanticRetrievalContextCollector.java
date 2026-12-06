package com.hopeful117.devlogai.retrieval.collector;

import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent;
import com.hopeful117.devlogai.repositorycontext.collector.EvidenceFactory;
import com.hopeful117.devlogai.repositorycontext.collector.RepositoryContextCollector;
import com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker;
import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole;
import com.hopeful117.devlogai.retrieval.config.EmbeddingClientProperties;
import com.hopeful117.devlogai.retrieval.entity.RetrievalDocument;
import com.hopeful117.devlogai.retrieval.guard.OutboundEmbeddingContentGuard;
import com.hopeful117.devlogai.retrieval.repository.RetrievalDocumentRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalAdrIndexCoverageRepository;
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
    private final RetrievalAdrIndexCoverageRepository adrCoverageRepository;
    private final VectorSpaceIdentityResolver vectorSpaceResolver;
    private final VectorQueryIsolation vectorQueryIsolation;

    @Value("${devlog.retrieval.semantic.enabled:false}")
    private boolean enabled;

    @Value("${devlog.retrieval.adr-semantic.enabled:false}")
    private boolean adrSemanticEnabled;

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
            RetrievalAdrIndexCoverageRepository adrCoverageRepository,
            VectorSpaceIdentityResolver vectorSpaceResolver,
            VectorQueryIsolation vectorQueryIsolation) {
        this.embeddingClient = embeddingClient;
        this.embeddingClientProperties = embeddingClientProperties;
        this.retrievalDocumentRepository = retrievalDocumentRepository;
        this.evidenceFactory = evidenceFactory;
        this.adrCoverageRepository = adrCoverageRepository;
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
                evidenceFactory, null, vectorSpaceResolver, VectorQueryIsolation.direct());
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

    /**
     * Story 0271 D1: same channel, with a typed omission reason when it yields nothing.
     * Reasons carry codes and revision SHAs only, never question or document text.
     */
    public AdrCandidateDiscovery discoverAdrCandidatesWithDiagnostics(ContextRequest request) {
        if (request.documentaryStrict() || !adrSemanticEnabled) {
            return AdrCandidateDiscovery.omitted(AdrOmission.DISABLED);
        }
        if (request.question() == null || request.question().isBlank()) {
            return AdrCandidateDiscovery.omitted(AdrOmission.QUESTION_ABSENT);
        }
        if (request.revisionScope() == null) {
            return AdrCandidateDiscovery.omitted(AdrOmission.REVISION_SCOPE_ABSENT);
        }
        if (adrCoverageRepository == null) {
            return AdrCandidateDiscovery.omitted(AdrOmission.COVERAGE_ABSENT);
        }
        var scope = request.revisionScope();
        var coverage = adrCoverageRepository.findByProjectIdAndSourceRepositoryId(
                scope.projectId(), scope.sourceId()).orElse(null);
        String model = embeddingClientProperties.defaultModel();
        String vectorSpaceId = vectorSpaceResolver.expectedKey().orElse(null);
        if (coverage == null) {
            return AdrCandidateDiscovery.omitted(AdrOmission.COVERAGE_ABSENT);
        }
        if (!"COMPLETE".equals(coverage.getStatus())) {
            return AdrCandidateDiscovery.omitted(AdrOmission.COVERAGE_NOT_COMPLETE);
        }
        if (coverage.getTargetRevision() == null
                || !scope.resolvedRevision().equalsIgnoreCase(coverage.getTargetRevision())) {
            return new AdrCandidateDiscovery(List.of(), AdrOmission.COVERAGE_REVISION_MISMATCH,
                    scope.resolvedRevision(), coverage.getTargetRevision());
        }
        if (vectorSpaceId == null
                || !model.equals(coverage.getEmbeddingModel())
                || !vectorSpaceId.equals(coverage.getVectorSpaceId())
                || !AdrMarkdownChunker.VERSION.equals(coverage.getChunkerVersion())) {
            return AdrCandidateDiscovery.omitted(AdrOmission.VECTOR_SPACE_MISMATCH);
        }

        if (guardBlocks(request.question(), scope.projectId())) {
            return AdrCandidateDiscovery.omitted(AdrOmission.CONTENT_GUARD_BLOCKED);
        }

        final float[] vector;
        try {
            var response = embeddingClient.embed(List.of(request.question()), model, EmbeddingRole.QUERY);
            if (response.isEmpty() || response.get().embeddings().size() != 1
                    || response.get().dimensions() != 1536
                    || response.get().embeddings().getFirst().length != 1536
                    || !model.equals(response.get().requestedModel())
                    || !vectorSpaceResolver.compatible(response.get())) {
                log.warn("[{}] ADR query embedding unavailable or incompatible for project {}",
                        collectorId(), scope.projectId());
                return AdrCandidateDiscovery.omitted(AdrOmission.QUERY_EMBEDDING_UNAVAILABLE);
            }
            vector = response.get().embeddings().getFirst();
        } catch (Exception failure) {
            log.warn("[{}] ADR query embedding failed for project {}: {}",
                    collectorId(), scope.projectId(), failure.getMessage());
            return AdrCandidateDiscovery.omitted(AdrOmission.QUERY_EMBEDDING_UNAVAILABLE);
        }

        try {
            var hits = vectorQueryIsolation.query(() -> retrievalDocumentRepository.findAdrCandidates(
                            scope.projectId(), scope.sourceId(), scope.resolvedRevision(),
                            coverage.getGenerationId(), model, vectorSpaceId, AdrMarkdownChunker.VERSION,
                            toVectorLiteral(vector), RetrievalDocumentRepository.adrChunkPrefetch(maxResults),
                            maxResults, maxDistance));
            return AdrCandidateDiscovery.found(hits.stream()
                    .filter(hit -> hit.getSourcePath() != null && hit.getSourceId() != null)
                    .map(hit -> new AdrCandidate(hit.getSourceId(), hit.getSourcePath(), hit.getDistance(),
                            parseChunkHits(hit.getChunks())))
                    .toList());
        } catch (Exception failure) {
            log.warn("[{}] ADR vector query failed for project {}: {}",
                    collectorId(), scope.projectId(), failure.getMessage());
            return AdrCandidateDiscovery.omitted(AdrOmission.VECTOR_QUERY_FAILED);
        }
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

    /** Story 0276 D2 (Q2): at most this many matched chunks per ADR guide the excerpt. */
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

    /** Story 0276 D1: one matched ADR chunk, identified by its ordinal and hash; never its text. */
    public record ChunkHit(int ordinal, String chunkHash, double distance) {}

    public record AdrCandidate(UUID sourceId, String path, double distance, List<ChunkHit> chunks) {
        public AdrCandidate {
            chunks = chunks == null ? List.of() : List.copyOf(chunks);
        }

        public AdrCandidate(UUID sourceId, String path, double distance) {
            this(sourceId, path, distance, List.of());
        }
    }

    /** Story 0271 D1: why the ADR semantic channel produced no candidates. */
    public enum AdrOmission {
        /** The channel is switched off; a configured state, never surfaced as a warning (P2). */
        DISABLED,
        QUESTION_ABSENT,
        REVISION_SCOPE_ABSENT,
        COVERAGE_ABSENT,
        COVERAGE_NOT_COMPLETE,
        COVERAGE_REVISION_MISMATCH,
        VECTOR_SPACE_MISMATCH,
        CONTENT_GUARD_BLOCKED,
        QUERY_EMBEDDING_UNAVAILABLE,
        VECTOR_QUERY_FAILED
    }

    /**
     * Candidates, or the omission reason. For {@code COVERAGE_REVISION_MISMATCH} the scope and
     * coverage revisions are carried so an agent can pin the indexed revision.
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
