package com.hopeful117.devlogai.retrieval.service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.contract.IndexableDocument;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalDocumentRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class RetrievalDocumentPersistenceService {

    private static final ObjectMapper MAPPER = new ObjectMapper();

    private final JdbcTemplate jdbc;
    private final RetrievalCorpusGenerationRepository generationRepository;
    private final RetrievalDocumentRepository documentRepository;

    /**
     * Persists an indexed document under the Core-derived vector-space key
     * (Story 0268). {@code vector == null} refreshes metadata of a row that
     * already holds a vector of the same space; it never re-attributes a
     * vector of another or unknown space.
     */
    @Transactional
    public boolean persist(IndexableDocument document, String contentHash, String model,
            String vectorSpaceId, float[] vector, Map<String, Object> embeddingIdentity) {
        java.util.Objects.requireNonNull(vectorSpaceId, "vectorSpaceId");
        Map<String, Object> metadata = new java.util.HashMap<>();
        if (document.metadata() != null) metadata.putAll(document.metadata());
        metadata.put("embeddingIdentity", embeddingIdentity == null ? Map.of() : embeddingIdentity);
        if (DocumentCorpus.ofJobType(document.sourceType()).isPresent()
                && !isCurrentGeneration(document, model, vectorSpaceId)) {
            return false;
        }
        if (vector == null) {
            return documentRepository.updateCompatibleDocumentWithoutEmbedding(
                    document.projectId(), document.sourceRepositoryId(), document.generationId(),
                    document.sourceType(), document.sourceId(), document.sourceRevision(),
                    document.trustTier(), document.status(), document.title(), document.content(),
                    contentHash, model, vectorSpaceId, Instant.now(), toJson(metadata)) == 1;
        }
        documentRepository.upsertWithEmbedding(
                UUID.randomUUID(), document.projectId(), document.sourceRepositoryId(),
                document.generationId(), document.sourceType(), document.sourceId(),
                document.sourceRevision(), document.trustTier(), document.status(),
                document.title(), document.content(), contentHash, floatArrayToString(vector),
                model, vectorSpaceId, Instant.now(), toJson(metadata));
        return true;
    }

    private boolean isCurrentGeneration(IndexableDocument document, String model, String vectorSpaceId) {
        // Same lock order as CorpusIndexingRunService: the source checkpoint first.
        jdbc.query("""
                        SELECT 1 FROM project_source_freshness
                         WHERE project_id = ? AND source_id = ?
                         FOR UPDATE
                        """,
                result -> null, document.projectId(), document.sourceRepositoryId());
        return document.generationId() != null
                && generationRepository.findById(document.generationId())
                .filter(generation -> generation.getRole() == RetrievalCorpusGeneration.Role.CANDIDATE
                        && "IN_PROGRESS".equals(generation.getStatus())
                        && document.projectId().equals(generation.getProjectId())
                        && generation.getSourceRepositoryId().equals(document.sourceRepositoryId())
                        && generation.getCorpus().documentJobType().equals(document.sourceType())
                        && generation.getTargetRevision().equalsIgnoreCase(document.sourceRevision())
                        && model.equals(generation.getEmbeddingModel())
                        && vectorSpaceId.equals(generation.getVectorSpaceId()))
                .isPresent();
    }

    private static String toJson(Map<String, Object> metadata) {
        try {
            return metadata == null || metadata.isEmpty() ? "{}" : MAPPER.writeValueAsString(metadata);
        } catch (JsonProcessingException failure) {
            throw new IllegalArgumentException("Index metadata could not be serialized", failure);
        }
    }

    private static String floatArrayToString(float[] vector) {
        StringBuilder result = new StringBuilder("[");
        for (int index = 0; index < vector.length; index++) {
            if (index > 0) result.append(',');
            result.append(vector[index]);
        }
        return result.append(']').toString();
    }
}
