package com.hopeful117.devlogai.retrieval.repository;

import com.hopeful117.devlogai.retrieval.entity.RetrievalDocument;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

@Repository
public interface RetrievalDocumentRepository extends JpaRepository<RetrievalDocument, UUID> {

    Optional<RetrievalDocument> findByProjectIdAndSourceTypeAndSourceId(
            UUID projectId, String sourceType, UUID sourceId);

    void deleteByProjectIdAndSourceTypeAndSourceId(
            UUID projectId, String sourceType, UUID sourceId);

    boolean existsByProjectIdAndSourceTypeAndSourceIdAndContentHash(
            UUID projectId, String sourceType, UUID sourceId, String contentHash);

    interface ExistingIndexState {
        String getContentHash();
        String getEmbeddingModel();
        String getVectorSpaceId();
        boolean getHasEmbedding();
    }

    @Query(value = """
            SELECT content_hash AS contentHash,
                   embedding_model AS embeddingModel,
                   vector_space_id AS vectorSpaceId,
                   (embedding IS NOT NULL) AS hasEmbedding
              FROM retrieval_documents
             WHERE project_id = :projectId
               AND source_repository_id IS NOT DISTINCT FROM :sourceRepositoryId
               AND source_type = :sourceType
               AND source_id = :sourceId
            """, nativeQuery = true)
    Optional<ExistingIndexState> findExistingIndexState(
            @Param("projectId") UUID projectId,
            @Param("sourceRepositoryId") UUID sourceRepositoryId,
            @Param("sourceType") String sourceType,
            @Param("sourceId") UUID sourceId);

    /**
     * Upserts a retrieval document with its embedding vector using native SQL.
     * JPA cannot bind the pgvector type directly; the embedding is cast explicitly via ::vector.
     */
    @Modifying
    @Query(value = """
            INSERT INTO retrieval_documents
                (id, project_id, source_repository_id, index_generation_id,
                 source_type, source_id, source_revision,
                 trust_tier, status, title, content, content_hash,
                 embedding, embedding_model, vector_space_id, indexed_at, metadata)
            VALUES
                (:id, :projectId, :sourceRepositoryId, :generationId,
                 :sourceType, :sourceId, :sourceRevision,
                 :trustTier, :status, :title, :content, :contentHash,
                 CAST(:embedding AS vector), :embeddingModel, :vectorSpaceId, :indexedAt,
                 CAST(:metadata AS jsonb))
            ON CONFLICT (project_id, source_repository_id, source_type, source_id)
            DO UPDATE SET
                source_revision = EXCLUDED.source_revision,
                index_generation_id = EXCLUDED.index_generation_id,
                trust_tier    = EXCLUDED.trust_tier,
                status        = EXCLUDED.status,
                title         = EXCLUDED.title,
                content       = EXCLUDED.content,
                content_hash  = EXCLUDED.content_hash,
                embedding     = EXCLUDED.embedding,
                embedding_model = EXCLUDED.embedding_model,
                vector_space_id = EXCLUDED.vector_space_id,
                indexed_at    = EXCLUDED.indexed_at,
                metadata      = EXCLUDED.metadata
            """, nativeQuery = true)
    void upsertWithEmbedding(
            @Param("id") UUID id,
            @Param("projectId") UUID projectId,
            @Param("sourceRepositoryId") UUID sourceRepositoryId,
            @Param("generationId") UUID generationId,
            @Param("sourceType") String sourceType,
            @Param("sourceId") UUID sourceId,
            @Param("sourceRevision") String sourceRevision,
            @Param("trustTier") String trustTier,
            @Param("status") String status,
            @Param("title") String title,
            @Param("content") String content,
            @Param("contentHash") String contentHash,
            @Param("embedding") String embedding,
            @Param("embeddingModel") String embeddingModel,
            @Param("vectorSpaceId") String vectorSpaceId,
            @Param("indexedAt") Instant indexedAt,
            @Param("metadata") String metadata
    );

    @Modifying
    @Query(value = """
            UPDATE retrieval_documents
               SET source_revision = :sourceRevision,
                   index_generation_id = :generationId,
                   trust_tier = :trustTier,
                   status = :status,
                   title = :title,
                   content = :content,
                   content_hash = :contentHash,
                   embedding_model = :embeddingModel,
                   indexed_at = :indexedAt,
                   metadata = CAST(:metadata AS jsonb)
             WHERE project_id = :projectId
               AND source_repository_id IS NOT DISTINCT FROM :sourceRepositoryId
               AND source_type = :sourceType
               AND source_id = :sourceId
               AND embedding IS NOT NULL
               AND vector_space_id = :vectorSpaceId
            """, nativeQuery = true)
    int updateCompatibleDocumentWithoutEmbedding(
            @Param("projectId") UUID projectId,
            @Param("sourceRepositoryId") UUID sourceRepositoryId,
            @Param("generationId") UUID generationId,
            @Param("sourceType") String sourceType,
            @Param("sourceId") UUID sourceId,
            @Param("sourceRevision") String sourceRevision,
            @Param("trustTier") String trustTier,
            @Param("status") String status,
            @Param("title") String title,
            @Param("content") String content,
            @Param("contentHash") String contentHash,
            @Param("embeddingModel") String embeddingModel,
            @Param("vectorSpaceId") String vectorSpaceId,
            @Param("indexedAt") Instant indexedAt,
            @Param("metadata") String metadata);

    @Query(value = """
            SELECT * FROM retrieval_documents
            WHERE project_id = :projectId
              AND source_type <> 'ADR_DOCUMENT'
              AND status = 'CURRENT'
              AND embedding IS NOT NULL
              AND vector_space_id = :vectorSpaceId
              AND (embedding <=> CAST(:queryEmbedding AS vector)) <= :maxDistance
            ORDER BY embedding <=> CAST(:queryEmbedding AS vector)
            LIMIT :limit
            """, nativeQuery = true)
    List<RetrievalDocument> findByProjectIdAndSimilarityNative(
            @Param("projectId") UUID projectId,
            @Param("vectorSpaceId") String vectorSpaceId,
            @Param("queryEmbedding") String queryEmbedding,
            @Param("limit") int limit,
            @Param("maxDistance") double maxDistance);

    interface AdrVectorHit {
        UUID getSourceId();
        String getSourcePath();
        double getDistance();
    }

    @Query(value = """
            SELECT d.source_id AS sourceId,
                   d.metadata ->> 'path' AS sourcePath,
                   d.embedding <=> CAST(:queryEmbedding AS vector) AS distance
              FROM retrieval_documents d
              JOIN retrieval_adr_index_coverage c
                ON c.project_id = d.project_id
               AND c.source_repository_id = d.source_repository_id
               AND c.generation_id = d.index_generation_id
               AND c.target_revision = d.source_revision
               AND c.embedding_model = d.embedding_model
               AND c.vector_space_id = d.vector_space_id
               AND c.status = 'COMPLETE'
              JOIN project_source_freshness f
                ON f.project_id = c.project_id
               AND f.source_id = c.source_repository_id
               AND f.ingested_revision = c.target_revision
              JOIN sources s
                ON s.id = c.source_repository_id
               AND s.project_id = c.project_id
               AND s.active = TRUE
             WHERE d.project_id = :projectId
               AND d.source_repository_id = :sourceRepositoryId
               AND d.source_type = 'ADR_DOCUMENT'
               AND d.source_revision = :revision
               AND d.index_generation_id = :generationId
               AND d.embedding_model = :embeddingModel
               AND d.vector_space_id = :vectorSpaceId
               AND d.status = 'CURRENT'
               AND d.embedding IS NOT NULL
               AND (d.embedding <=> CAST(:queryEmbedding AS vector)) <= :maxDistance
             ORDER BY d.embedding <=> CAST(:queryEmbedding AS vector), d.source_id
             LIMIT :limit
            """, nativeQuery = true)
    List<AdrVectorHit> findAdrCandidates(
            @Param("projectId") UUID projectId,
            @Param("sourceRepositoryId") UUID sourceRepositoryId,
            @Param("revision") String revision,
            @Param("generationId") UUID generationId,
            @Param("embeddingModel") String embeddingModel,
            @Param("vectorSpaceId") String vectorSpaceId,
            @Param("queryEmbedding") String queryEmbedding,
            @Param("limit") int limit,
            @Param("maxDistance") double maxDistance);

    boolean existsByProjectIdAndSourceRepositoryIdAndSourceTypeAndSourceIdAndSourceRevisionAndIndexGenerationIdAndEmbeddingModelAndContentHash(
            UUID projectId, UUID sourceRepositoryId, String sourceType, UUID sourceId,
            String sourceRevision, UUID indexGenerationId, String embeddingModel, String contentHash);

    @Modifying
    @Query(value = """
            DELETE FROM retrieval_documents
             WHERE project_id = :projectId
               AND source_repository_id = :sourceRepositoryId
               AND source_type = 'ADR_DOCUMENT'
               AND source_id NOT IN (:retainedSourceIds)
            """, nativeQuery = true)
    int deleteAdrDocumentsNotIn(
            @Param("projectId") UUID projectId,
            @Param("sourceRepositoryId") UUID sourceRepositoryId,
            @Param("retainedSourceIds") List<UUID> retainedSourceIds);

    @Modifying
    @Query(value = """
            DELETE FROM retrieval_documents
             WHERE project_id = :projectId
               AND source_repository_id = :sourceRepositoryId
               AND source_type = 'ADR_DOCUMENT'
            """, nativeQuery = true)
    int deleteAllAdrDocumentsForSource(
            @Param("projectId") UUID projectId,
            @Param("sourceRepositoryId") UUID sourceRepositoryId);

    /**
     * Story 0268 D4: the vector-space filter is applied in SQL before distance
     * ordering and LIMIT, so incompatible vectors can never consume top-K slots.
     */
    default List<RetrievalDocument> findByProjectIdAndSimilarity(
            UUID projectId, String vectorSpaceId, float[] queryEmbedding, int limit, float maxDistance) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < queryEmbedding.length; i++) {
            if (i > 0) sb.append(",");
            sb.append(queryEmbedding[i]);
        }
        sb.append("]");
        return findByProjectIdAndSimilarityNative(projectId, vectorSpaceId, sb.toString(), limit, maxDistance);
    }

    /**
     * Clears the embedding and embedding_model for all documents of a given source type
     * and model, triggering re-indexing on the next BackfillJob run.
     * Used by operators when changing the embedding model version.
     * Native query required because embedding is @Transient and invisible to JPQL.
     */
    @Modifying
    @Query(value = """
            UPDATE retrieval_documents
               SET embedding = NULL,
                   embedding_model = NULL
             WHERE source_type = :sourceType
               AND embedding_model = :oldEmbeddingModel
            """, nativeQuery = true)
    void markEmbeddingStaleBySourceType(
            @Param("sourceType") String sourceType,
            @Param("oldEmbeddingModel") String oldEmbeddingModel);
}
