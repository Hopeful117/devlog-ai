package com.hopeful117.devlogai.retrieval.chunking;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

import java.sql.Array;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.Collection;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

/**
 * Native persistence of the document chunk projection (Story 0269 D4, Story 0312). JPA cannot
 * bind pgvector values, so vectors are passed as literals with explicit casts.
 */
@Repository
public class DocumentChunkRepository {

    private final JdbcTemplate jdbc;

    public DocumentChunkRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    /**
     * Upserts the parent row of a document in one generation and returns its id. Another
     * generation keeps its own row (Story 0312). The parent carries no chunk vector.
     */
    public UUID upsertParent(DocumentCorpus corpus, UUID projectId, UUID repositoryId, UUID generationId, UUID sourceId,
            String revision, String title, String content, String contentHash, String embeddingModel,
            String metadataJson) {
        return jdbc.queryForObject("""
                INSERT INTO retrieval_documents
                    (id, project_id, source_repository_id, index_generation_id, source_type, source_id,
                     source_revision, trust_tier, status, title, content, content_hash,
                     embedding_model, indexed_at, metadata)
                VALUES (gen_random_uuid(), ?, ?, ?, ?, ?, ?, 'HUMAN_AUTHORED', 'CURRENT',
                        ?, ?, ?, ?, now(), CAST(? AS jsonb))
                ON CONFLICT (project_id, source_repository_id, index_generation_id, source_type, source_id)
                DO UPDATE SET source_revision = EXCLUDED.source_revision,
                              trust_tier = EXCLUDED.trust_tier,
                              status = EXCLUDED.status,
                              title = EXCLUDED.title,
                              content = EXCLUDED.content,
                              content_hash = EXCLUDED.content_hash,
                              embedding_model = EXCLUDED.embedding_model,
                              indexed_at = EXCLUDED.indexed_at,
                              metadata = EXCLUDED.metadata
                RETURNING id
                """, UUID.class, projectId, repositoryId, generationId,
                corpus.documentJobType(), sourceId, revision,
                title, content, contentHash, embeddingModel, metadataJson);
    }

    public boolean existsInGeneration(UUID generationId, UUID sourceId, int ordinal, String chunkHash) {
        Integer count = jdbc.queryForObject("""
                SELECT count(*) FROM retrieval_document_chunks
                 WHERE generation_id = ? AND source_id = ? AND ordinal = ? AND chunk_hash = ?
                """, Integer.class, generationId, sourceId, ordinal, chunkHash);
        return count != null && count > 0;
    }

    /**
     * A vector of an identical chunk in the same corpus, repository, space and chunker version,
     * whatever the role of its generation: work already paid for is never lost.
     */
    public Optional<String> findReusableVector(DocumentCorpus corpus, UUID projectId, UUID repositoryId,
            String vectorSpaceId, String chunkerVersion, String chunkHash) {
        return jdbc.query("""
                SELECT embedding::text FROM retrieval_document_chunks
                 WHERE project_id = ? AND source_repository_id = ? AND vector_space_id = ?
                   AND chunker_version = ? AND chunk_hash = ? AND corpus = ?
                 ORDER BY indexed_at DESC, id
                 LIMIT 1
                """, (row, index) -> row.getString(1),
                projectId, repositoryId, vectorSpaceId, chunkerVersion, chunkHash, corpus.name())
                .stream().findFirst();
    }

    /** Chunk hashes of {@code candidates} that already hold a reusable vector. */
    public Set<String> reusableHashes(DocumentCorpus corpus, UUID projectId, UUID repositoryId, String vectorSpaceId,
            String chunkerVersion, Collection<String> candidates) {
        if (candidates.isEmpty()) return Set.of();
        return jdbc.execute((java.sql.Connection connection) -> {
            Array hashes = connection.createArrayOf("varchar", candidates.toArray());
            try (var statement = connection.prepareStatement("""
                    SELECT DISTINCT chunk_hash FROM retrieval_document_chunks
                     WHERE project_id = ? AND source_repository_id = ? AND vector_space_id = ?
                       AND chunker_version = ? AND chunk_hash = ANY(?) AND corpus = ?
                    """)) {
                statement.setObject(1, projectId);
                statement.setObject(2, repositoryId);
                statement.setString(3, vectorSpaceId);
                statement.setString(4, chunkerVersion);
                statement.setArray(5, hashes);
                statement.setString(6, corpus.name());
                Set<String> found = new HashSet<>();
                try (var result = statement.executeQuery()) {
                    while (result.next()) found.add(result.getString(1));
                }
                return found;
            } finally {
                hashes.free();
            }
        });
    }

    public void insert(DocumentCorpus corpus, UUID documentId, UUID projectId, UUID repositoryId, UUID sourceId,
            UUID generationId, String vectorSpaceId, DocumentChunk chunk, String vectorLiteral) {
        jdbc.update("""
                INSERT INTO retrieval_document_chunks
                    (document_id, project_id, source_repository_id, source_id, generation_id,
                     chunker_version, ordinal, start_byte, end_byte, chunk_hash, vector_space_id,
                     embedding, indexed_at, corpus)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CAST(? AS vector), ?, ?)
                ON CONFLICT (generation_id, source_id, ordinal) DO NOTHING
                """, documentId, projectId, repositoryId, sourceId, generationId,
                corpus.chunkerVersion(), chunk.ordinal(), chunk.startByte(), chunk.endByte(),
                chunk.chunkHash(), vectorSpaceId, vectorLiteral, Timestamp.from(Instant.now()),
                corpus.name());
    }

    public int countInGeneration(UUID projectId, UUID repositoryId, UUID generationId,
            String vectorSpaceId, String chunkerVersion) {
        Integer count = jdbc.queryForObject("""
                SELECT count(*) FROM retrieval_document_chunks
                 WHERE project_id = ? AND source_repository_id = ? AND generation_id = ?
                   AND vector_space_id = ? AND chunker_version = ?
                """, Integer.class, projectId, repositoryId, generationId, vectorSpaceId, chunkerVersion);
        return count == null ? 0 : count;
    }

    /** Chunks kept for reuse only: neither in the active generation nor in the candidate. */
    public long countSuperseded(DocumentCorpus corpus, UUID projectId, UUID repositoryId) {
        Long count = jdbc.queryForObject("""
                SELECT count(*) FROM retrieval_document_chunks ch
                 WHERE ch.project_id = ? AND ch.source_repository_id = ? AND ch.corpus = ?
                   AND NOT EXISTS (SELECT 1 FROM retrieval_corpus_generations g
                                    WHERE g.generation_id = ch.generation_id AND g.role <> 'SUPERSEDED')
                """, Long.class, projectId, repositoryId, corpus.name());
        return count == null ? 0 : count;
    }

    /**
     * Deletes the rows of every other generation of one corpus, and of that corpus only
     * (ADR-080 D5, D17). Chunks go first: a migrated parent row can still own older chunks.
     */
    public void deleteOutsideGeneration(DocumentCorpus corpus, UUID projectId, UUID repositoryId,
            UUID generationId) {
        jdbc.update("""
                DELETE FROM retrieval_document_chunks
                 WHERE project_id = ? AND source_repository_id = ? AND corpus = ? AND generation_id <> ?
                """, projectId, repositoryId, corpus.name(), generationId);
        jdbc.update("""
                DELETE FROM retrieval_documents
                 WHERE project_id = ? AND source_repository_id = ? AND source_type = ?
                   AND index_generation_id IS DISTINCT FROM ?
                """, projectId, repositoryId, corpus.documentJobType(), generationId);
    }

    private static final com.fasterxml.jackson.databind.ObjectMapper JSON =
            new com.fasterxml.jackson.databind.ObjectMapper();

    public static String metadataJson(Map<String, String> metadata) {
        try {
            return JSON.writeValueAsString(new java.util.TreeMap<>(metadata));
        } catch (com.fasterxml.jackson.core.JsonProcessingException failure) {
            throw new IllegalArgumentException("Chunk metadata could not be serialized", failure);
        }
    }

    public static String vectorLiteral(float[] vector) {
        StringBuilder literal = new StringBuilder("[");
        for (int index = 0; index < vector.length; index++) {
            if (index > 0) literal.append(',');
            literal.append(vector[index]);
        }
        return literal.append(']').toString();
    }

    static List<String> hashes(Collection<List<DocumentChunk>> chunks) {
        return chunks.stream().flatMap(List::stream).map(DocumentChunk::chunkHash).distinct().toList();
    }
}
