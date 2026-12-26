package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.EmbeddingCapabilityUnavailableException;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.hopeful117.devlogai.retrieval.config.EmbeddingClientProperties;
import com.hopeful117.devlogai.retrieval.config.ProjectWideIndexingPolicy;
import com.hopeful117.devlogai.retrieval.contract.IndexableDocument;
import com.hopeful117.devlogai.retrieval.repository.RetrievalDocumentRepository;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentityResolver;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;
import java.util.Optional;

@Service
@RequiredArgsConstructor
@Slf4j
public class RetrievalDocumentIndexingServiceImpl implements RetrievalDocumentIndexingService {

    private final RetrievalDocumentRepository repository;
    private final EmbeddingClient embeddingClient;
    private final EmbeddingClientProperties properties;
    private final RetrievalDocumentPersistenceService persistenceService;
    private final VectorSpaceIdentityResolver vectorSpaceResolver;
    private final ProjectWideIndexingPolicy projectWidePolicy;

    @Override
    public IndexingResult index(IndexableDocument document) {
        // Story 0270 A2-D2: choke point of the project-wide channel (queue delegate and backfill job).
        if (!projectWidePolicy.enabled()) {
            return IndexingResult.DISABLED;
        }
        var expectedSpace = vectorSpaceResolver.expectedKey();
        if (expectedSpace.isEmpty()) {
            log.warn("Embedding vector space is not configured; not indexing sourceType={} sourceId={}",
                    document.sourceType(), document.sourceId());
            return IndexingResult.EMBEDDING_FAILED;
        }
        String vectorSpaceId = expectedSpace.get();
        String contentHash = sha256(document.content());

        var existing = repository.findExistingIndexState(
                document.projectId(), document.sourceRepositoryId(),
                document.sourceType(), document.sourceId(), document.generationId()).orElse(null);
        String requestedModel = properties.defaultModel();
        if (existing != null
                && contentHash.equals(existing.getContentHash())
                && requestedModel.equals(existing.getEmbeddingModel())
                && vectorSpaceId.equals(existing.getVectorSpaceId())
                && existing.getHasEmbedding()) {
            boolean persisted = persistenceService.persist(
                    document, contentHash, requestedModel, vectorSpaceId, null, null);
            return persisted ? IndexingResult.SKIPPED : IndexingResult.STALE;
        }

        Optional<EmbeddingResponse> embeddingResponse;
        try {
            embeddingResponse = embeddingClient.embed(
                    List.of(document.content()),
                    requestedModel,
                    EmbeddingRole.DOCUMENT
            );
        } catch (EmbeddingCapabilityUnavailableException unavailable) {
            return IndexingResult.DEFERRED;
        }

        if (embeddingResponse.isEmpty()) {
            log.warn("Embedding failed for sourceType={} sourceId={}", document.sourceType(), document.sourceId());
            return IndexingResult.EMBEDDING_FAILED;
        }

        EmbeddingResponse embedding = embeddingResponse.get();
        if (!requestedModel.equals(embedding.requestedModel())
                || embedding.dimensions() != 1536
                || embedding.embeddings().size() != 1
                || embedding.embeddings().getFirst().length != 1536) {
            log.warn("Embedding response is incompatible for sourceType={} sourceId={}",
                    document.sourceType(), document.sourceId());
            return IndexingResult.EMBEDDING_FAILED;
        }
        // Story 0268 D1/D6: identity mismatch is a contract error handled above
        // the client, so the quota gate is unaffected and nothing is persisted.
        if (!vectorSpaceResolver.compatible(embedding)) {
            log.warn("Embedding vector space mismatch for sourceType={} sourceId={}; not persisted",
                    document.sourceType(), document.sourceId());
            return IndexingResult.EMBEDDING_FAILED;
        }
        float[] vector = embedding.embeddings().get(0);

        boolean persisted = persistenceService.persist(
                document, contentHash, embedding.model(), vectorSpaceId, vector,
                embeddingIdentity(embedding));
        if (!persisted) return IndexingResult.STALE;
        log.debug("Indexed document sourceType={} sourceId={} model={} vectorSpace={}",
                document.sourceType(), document.sourceId(), embedding.model(), vectorSpaceId);
        return IndexingResult.INDEXED;
    }

    private static java.util.Map<String, Object> embeddingIdentity(EmbeddingResponse response) {
        var metadata = new java.util.LinkedHashMap<String, Object>();
        metadata.put("configuredProvider", response.configuredProvider());
        metadata.put("requestedModel", response.requestedModel());
        metadata.put("resolvedModel", response.resolvedModel());
        metadata.put("providerDeclaredModel", response.providerDeclaredModel());
        metadata.put("dimensions", response.dimensions());
        metadata.put("identityProvenance", response.identityProvenance());
        // Diagnostic only: the AI Engine's claim, never used for compatibility.
        metadata.put("reportedVectorSpaceId", response.vectorSpaceId());
        metadata.put("vectorSpaceProfile", response.vectorSpaceProfile());
        return metadata;
    }

    private static String sha256(String content) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] hash = digest.digest(content.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(hash);
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 not available", e);
        }
    }

}
