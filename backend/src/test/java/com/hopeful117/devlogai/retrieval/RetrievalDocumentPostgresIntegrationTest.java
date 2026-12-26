package com.hopeful117.devlogai.retrieval;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.entity.RetrievalDocument;
import com.hopeful117.devlogai.retrieval.repository.RetrievalDocumentRepository;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.retrieval.service.DocumentGitObjectReader;
import com.hopeful117.devlogai.retrieval.service.RepositoryDocumentInventory;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.time.Instant;
import java.time.OffsetDateTime;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

@SpringBootTest(properties = {
        "devlog.retrieval.embedding.space.provider=openai",
        "devlog.retrieval.embedding.space.resolved-model=text-embedding-3-small",
        "devlog.retrieval.embedding.space.profile=default-v1"
})
@Testcontainers
class RetrievalDocumentPostgresIntegrationTest {

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    @Autowired
    private RetrievalDocumentRepository repository;

    @Autowired
    private JdbcTemplate jdbc;

    @Autowired
    private CorpusIndexingRunService adrIndexingRunService;

    @Autowired
    private com.hopeful117.devlogai.retrieval.space.VectorQueryIsolation vectorQueryIsolation;

    @Autowired
    private org.springframework.transaction.PlatformTransactionManager transactionManager;

    @Autowired
    private com.hopeful117.devlogai.retrieval.job.RetrievalIndexingQueueProcessor queueProcessor;

    @Autowired
    private com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository queueRepository;

    /** Core-derived key of the configured space above. */
    private static final String SPACE = "vs1:openai:text-embedding-3-small:1536:cosine:default-v1";
    /** Same requested-model string and dimensions, different provider: incompatible. */
    private static final String OTHER_SPACE = "vs1:gemini:text-embedding-3-small:1536:cosine:default-v1";
    private static final String CHUNKER = com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker.VERSION;

    // --- persistence ---

    @Test
    void persistAndRetrieveDocumentWithoutEmbedding() {
        UUID projectId = insertProject();
        UUID sourceId = UUID.randomUUID();

        RetrievalDocument doc = RetrievalDocument.builder()
                .projectId(projectId)
                .sourceType("INSIGHT")
                .sourceId(sourceId)
                .trustTier("TRUSTED")
                .status("CURRENT")
                .title("Monorepo boundary analysis")
                .content("Java Core owns deterministic context construction.")
                .contentHash("abc123")
                .indexedAt(Instant.now())
                .metadata(Map.of())
                .build();

        RetrievalDocument saved = repository.save(doc);
        assertThat(saved.getId()).isNotNull();

        Optional<RetrievalDocument> found = repository.findByProjectIdAndSourceTypeAndSourceId(
                projectId, "INSIGHT", sourceId);

        assertThat(found).isPresent();
        assertThat(found.get().getTitle()).isEqualTo("Monorepo boundary analysis");
        assertThat(found.get().getEmbedding()).isNull();
    }

    // --- project isolation ---

    @Test
    void documentBelongsOnlyToItsProject() {
        UUID projectA = insertProject();
        UUID projectB = insertProject();
        UUID sourceId = UUID.randomUUID();

        repository.save(RetrievalDocument.builder()
                .projectId(projectA)
                .sourceType("ADR")
                .sourceId(sourceId)
                .trustTier("TRUSTED")
                .status("CURRENT")
                .title("ADR-001")
                .content("Body")
                .contentHash("hash1")
                .indexedAt(Instant.now())
                .metadata(Map.of())
                .build());

        Optional<RetrievalDocument> fromB = repository.findByProjectIdAndSourceTypeAndSourceId(
                projectB, "ADR", sourceId);
        assertThat(fromB).isEmpty();

        Optional<RetrievalDocument> fromA = repository.findByProjectIdAndSourceTypeAndSourceId(
                projectA, "ADR", sourceId);
        assertThat(fromA).isPresent();
    }

    // --- UNIQUE constraint: (project_id, source_type, source_id) ---

    @Test
    void duplicateSourceKeyViolatesUniqueConstraint() {
        UUID projectId = insertProject();
        UUID sourceId = UUID.randomUUID();

        repository.save(RetrievalDocument.builder()
                .projectId(projectId)
                .sourceType("STORY")
                .sourceId(sourceId)
                .trustTier("HUMAN_AUTHORED")
                .status("CURRENT")
                .title("Story A")
                .content("Content A")
                .contentHash("hash-a")
                .indexedAt(Instant.now())
                .metadata(Map.of())
                .build());

        RetrievalDocument duplicate = RetrievalDocument.builder()
                .projectId(projectId)
                .sourceType("STORY")
                .sourceId(sourceId)
                .trustTier("HUMAN_AUTHORED")
                .status("CURRENT")
                .title("Story A duplicate")
                .content("Content B")
                .contentHash("hash-b")
                .indexedAt(Instant.now())
                .metadata(Map.of())
                .build();

        assertThatThrownBy(() -> repository.saveAndFlush(duplicate))
                .isInstanceOf(DataIntegrityViolationException.class);
    }

    @Test
    void adrIdentityIsScopedByRepositoryAndAllowsOneRowPerRepository() {
        UUID projectId = insertProject();
        UUID repositoryA = insertRepositorySource(projectId);
        UUID repositoryB = insertRepositorySource(projectId);
        UUID adrId = UUID.randomUUID();

        repository.save(adrDocument(projectId, repositoryA, adrId, "revision-a"));
        repository.save(adrDocument(projectId, repositoryB, adrId, "revision-b"));

        assertThat(jdbc.queryForObject("""
                SELECT count(*) FROM retrieval_documents
                 WHERE project_id = ? AND source_type = 'ADR_DOCUMENT' AND source_id = ?
                """, Integer.class, projectId, adrId)).isEqualTo(2);
    }

    @Test
    void rejectsAdrRepositoryIdentityFromAnotherProject() {
        UUID projectA = insertProject();
        UUID projectB = insertProject();
        UUID repositoryA = insertRepositorySource(projectA);

        assertThatThrownBy(() -> repository.save(
                adrDocument(projectB, repositoryA, UUID.randomUUID(), "revision-a")))
                .isInstanceOf(DataIntegrityViolationException.class);
    }

    @Test
    void adrVectorCandidatesRequireCompleteCoverageForExactRepositoryRevision() {
        UUID projectId = insertProject();
        UUID repositoryId = insertRepositorySource(projectId);
        UUID otherRepositoryId = insertRepositorySource(projectId);
        UUID generationId = UUID.randomUUID();
        String revision = "a".repeat(40);
        String model = "test-embedding-model";
        UUID adrId = UUID.randomUUID();

        jdbc.update("""
                INSERT INTO project_source_freshness
                    (id, project_id, source_id, status, guidance, requested_revision,
                     current_revision, checked_at, ingested_revision)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main',
                        ?, now(), ?)
                """, UUID.randomUUID(), projectId, repositoryId, revision, revision);
        jdbc.update("""
                INSERT INTO retrieval_corpus_generations
                    (corpus, role, project_id, source_repository_id, generation_id, chunker_version, target_revision,
                     embedding_model, vector_space_id, status, expected_documents, indexed_documents,
                     failed_documents, started_at, completed_at)
                VALUES ('ADR', 'ACTIVE', ?, ?, ?, 'adr-markdown-v1', ?, ?, ?, 'COMPLETE', 1, 1, 0, now(), now())
                """, projectId, repositoryId, generationId, revision, model, SPACE);
        insertAdrVector(projectId, repositoryId, generationId, adrId, revision, model,
                "docs/decisions/ADR-123.md", 1.0f);
        insertLegacyAdrWithoutRepositoryProvenance(
                projectId, UUID.randomUUID(), model, "docs/decisions/ADR-124.md");

        var results = repository.findCorpusCandidates(DocumentCorpus.ADR, 
                projectId, repositoryId, revision, generationId, model, SPACE, CHUNKER,
                vector(1.0f), 80, 10, 0.4);
        assertThat(results).hasSize(1);
        assertThat(results.getFirst().getSourceId()).isEqualTo(adrId);

        assertThat(repository.findCorpusCandidates(DocumentCorpus.ADR, 
                projectId, otherRepositoryId, revision, generationId, model, SPACE, CHUNKER,
                vector(1.0f), 80, 10, 0.4)).isEmpty();
        assertThat(repository.findCorpusCandidates(DocumentCorpus.ADR, 
                projectId, repositoryId, "b".repeat(40), generationId, model, SPACE, CHUNKER,
                vector(1.0f), 80, 10, 0.4)).isEmpty();
    }

    @Test
    void staleInventoryGenerationCannotReplaceCurrentCandidateOrQueueDocuments() {
        UUID projectId = insertProject();
        UUID repositoryId = insertRepositorySource(projectId);
        String revision = "d".repeat(40);
        UUID currentGeneration = UUID.randomUUID();
        UUID staleGeneration = UUID.randomUUID();
        String model = "test-model";
        jdbc.update("""
                INSERT INTO project_source_freshness
                    (id, project_id, source_id, status, guidance, requested_revision,
                     current_revision, checked_at, ingested_revision)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main',
                        ?, now(), ?)
                """, UUID.randomUUID(), projectId, repositoryId, revision, revision);
        jdbc.update("""
                INSERT INTO retrieval_corpus_generations
                    (corpus, role, project_id, source_repository_id, generation_id, chunker_version, target_revision,
                     embedding_model, vector_space_id, status, started_at)
                VALUES ('ADR', 'CANDIDATE', ?, ?, ?, 'adr-markdown-v1', ?, ?, ?, 'PENDING', now())
                """, projectId, repositoryId, currentGeneration, revision, model, SPACE);
        jdbc.update("""
                INSERT INTO retrieval_indexing_queue
                    (project_id, source_repository_id, source_type, source_id,
                     target_revision, generation_id, status)
                VALUES (?, ?, 'ADR_INVENTORY', ?, ?, ?, 'PROCESSING')
                """, projectId, repositoryId, repositoryId, revision, staleGeneration);

        var staleJob = RetrievalIndexingQueueEntry.builder()
                .id(jdbc.queryForObject("""
                        SELECT id FROM retrieval_indexing_queue
                         WHERE generation_id = ?
                        """, UUID.class, staleGeneration))
                .projectId(projectId)
                .sourceRepositoryId(repositoryId)
                .sourceType("ADR_INVENTORY")
                .sourceId(repositoryId)
                .targetRevision(revision)
                .generationId(staleGeneration)
                .queuedAt(java.time.Instant.now())
                .status("PROCESSING")
                .build();
        var inventory = new RepositoryDocumentInventory.Inventory(
                new DocumentGitObjectReader.Commit(repositoryId, java.nio.file.Path.of("/tmp"), revision),
                List.of(), "a".repeat(64), 0);

        boolean accepted = adrIndexingRunService.acceptInventory(
                projectId, repositoryId, revision, staleGeneration, inventory, staleJob);

        assertThat(accepted).isFalse();
        assertThat(jdbc.queryForObject("""
                SELECT generation_id FROM retrieval_corpus_generations
                 WHERE project_id = ? AND source_repository_id = ?
                """, UUID.class, projectId, repositoryId)).isEqualTo(currentGeneration);
        assertThat(jdbc.queryForObject("""
                SELECT status FROM retrieval_indexing_queue WHERE generation_id = ?
                """, String.class, staleGeneration)).isEqualTo("STALE");
        assertThat(jdbc.queryForObject("""
                SELECT count(*) FROM retrieval_indexing_queue
                 WHERE generation_id = ? AND source_type = 'ADR_DOCUMENT'
                """, Integer.class, staleGeneration)).isZero();
    }

    @Test
    void completeEmptyInventoryRemovesPreviouslyIndexedAdrsForThatRepository() {
        UUID projectId = insertProject();
        UUID repositoryId = insertRepositorySource(projectId);
        String revision = "e".repeat(40);
        UUID generationId = UUID.randomUUID();
        String model = adrIndexingRunService.configuredModel();
        jdbc.update("""
                INSERT INTO project_source_freshness
                    (id, project_id, source_id, status, guidance, requested_revision,
                     current_revision, checked_at, ingested_revision)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main',
                        ?, now(), ?)
                """, UUID.randomUUID(), projectId, repositoryId, revision, revision);
        jdbc.update("""
                INSERT INTO retrieval_corpus_generations
                    (corpus, role, project_id, source_repository_id, generation_id, chunker_version, target_revision,
                     embedding_model, vector_space_id, status, expected_documents, started_at)
                VALUES ('ADR', 'CANDIDATE', ?, ?, ?, 'adr-markdown-v1', ?, ?, ?, 'IN_PROGRESS', 0, now())
                """, projectId, repositoryId, generationId, revision, model, SPACE);
        insertAdrVector(projectId, repositoryId, UUID.randomUUID(), UUID.randomUUID(),
                revision, model, "docs/decisions/ADR-001.md", 1.0f);

        adrIndexingRunService.finalizeCoverage(projectId, repositoryId, generationId);

        assertThat(jdbc.queryForObject("""
                SELECT status FROM retrieval_corpus_generations
                 WHERE project_id = ? AND source_repository_id = ?
                """, String.class, projectId, repositoryId)).isEqualTo("COMPLETE");
        assertThat(jdbc.queryForObject("""
                SELECT count(*) FROM retrieval_documents
                 WHERE project_id = ? AND source_repository_id = ? AND source_type = 'ADR_DOCUMENT'
                """, Integer.class, projectId, repositoryId)).isZero();
    }

    @Test
    void staleDocumentJobMakesCurrentCoverageIncomplete() {
        UUID projectId = insertProject();
        UUID repositoryId = insertRepositorySource(projectId);
        String revision = "f".repeat(40);
        UUID generationId = UUID.randomUUID();
        jdbc.update("""
                INSERT INTO project_source_freshness
                    (id, project_id, source_id, status, guidance, requested_revision,
                     current_revision, checked_at, ingested_revision)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main',
                        ?, now(), ?)
                """, UUID.randomUUID(), projectId, repositoryId, revision, revision);
        jdbc.update("""
                INSERT INTO retrieval_corpus_generations
                    (corpus, role, project_id, source_repository_id, generation_id, chunker_version, target_revision,
                     embedding_model, vector_space_id, status, expected_documents, started_at)
                VALUES ('ADR', 'CANDIDATE', ?, ?, ?, 'adr-markdown-v1', ?, ?, ?, 'IN_PROGRESS', 1, now())
                """, projectId, repositoryId, generationId, revision,
                adrIndexingRunService.configuredModel(), SPACE);
        jdbc.update("""
                INSERT INTO retrieval_indexing_queue
                    (project_id, source_repository_id, source_type, source_id,
                     target_revision, generation_id, source_path, content_hash,
                     queued_at, status)
                VALUES (?, ?, 'ADR_DOCUMENT', ?, ?, ?, 'docs/decisions/ADR-001.md',
                        ?, now(), 'STALE')
                """, projectId, repositoryId, UUID.randomUUID(), revision, generationId,
                "a".repeat(64));

        adrIndexingRunService.finalizeCoverage(projectId, repositoryId, generationId);

        assertThat(jdbc.queryForObject("""
                SELECT status FROM retrieval_corpus_generations
                 WHERE project_id = ? AND source_repository_id = ?
                """, String.class, projectId, repositoryId)).isEqualTo("INCOMPLETE");
        assertThat(jdbc.queryForObject("""
                SELECT failed_documents FROM retrieval_corpus_generations
                 WHERE project_id = ? AND source_repository_id = ?
                """, Integer.class, projectId, repositoryId)).isEqualTo(1);
    }

    @Test
    void explicitRetryCreatesFreshGenerationWithoutReusingFailedQueueIdentity() {
        UUID projectId = insertProject();
        UUID repositoryId = insertRepositorySource(projectId);
        String revision = "9".repeat(40);
        UUID oldGeneration = UUID.randomUUID();
        jdbc.update("""
                INSERT INTO project_source_freshness
                    (id, project_id, source_id, status, guidance, requested_revision,
                     current_revision, checked_at, ingested_revision)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main',
                        ?, now(), ?)
                """, UUID.randomUUID(), projectId, repositoryId, revision, revision);
        jdbc.update("""
                INSERT INTO retrieval_corpus_generations
                    (corpus, role, project_id, source_repository_id, generation_id, chunker_version, target_revision,
                     embedding_model, vector_space_id, status, started_at)
                VALUES ('ADR', 'CANDIDATE', ?, ?, ?, 'adr-markdown-v1', ?, ?, ?, 'INCOMPLETE', now())
                """, projectId, repositoryId, oldGeneration, revision,
                adrIndexingRunService.configuredModel(), SPACE);
        jdbc.update("""
                INSERT INTO retrieval_indexing_queue
                    (project_id, source_repository_id, source_type, source_id,
                     target_revision, generation_id, queued_at, status, attempts)
                VALUES (?, ?, 'ADR_INVENTORY', ?, ?, ?, now(), 'FAILED', 3)
                """, projectId, repositoryId, repositoryId, revision, oldGeneration);

        UUID newGeneration = adrIndexingRunService.schedule(projectId, repositoryId, revision, true);

        assertThat(newGeneration).isNotNull().isNotEqualTo(oldGeneration);
        assertThat(jdbc.queryForObject("""
                SELECT count(*) FROM retrieval_indexing_queue
                 WHERE generation_id = ? AND source_type = 'ADR_INVENTORY' AND status = 'PENDING'
                """, Integer.class, newGeneration)).isEqualTo(1);
        assertThat(jdbc.queryForObject("""
                SELECT status FROM retrieval_indexing_queue WHERE generation_id = ?
                """, String.class, oldGeneration)).isEqualTo("FAILED");
    }

    private void insertAdrVector(UUID projectId, UUID repositoryId, UUID generationId,
            UUID adrId, String revision, String model, String path, float vectorValue) {
        insertAdrVector(projectId, repositoryId, generationId, adrId, revision, model, SPACE,
                path, vector(vectorValue));
    }

    private void insertAdrVector(UUID projectId, UUID repositoryId, UUID generationId,
            UUID adrId, String revision, String model, String space, String path, String vector) {
        Runnable insert = () -> jdbc.update("""
                INSERT INTO retrieval_documents
                    (project_id, source_repository_id, index_generation_id, source_type,
                     source_id, source_revision, trust_tier, status, title, content,
                     content_hash, embedding, embedding_model, vector_space_id, indexed_at, metadata)
                VALUES (?, ?, ?, 'ADR_DOCUMENT', ?, ?, 'HUMAN_AUTHORED', 'CURRENT',
                        'ADR test', 'body', ?, CAST(? AS vector), ?, ?, now(),
                        jsonb_build_object('path', ?))
                """, projectId, repositoryId, generationId, adrId, revision,
                UUID.randomUUID().toString(), vector, model, space, path);
        if (space == null) {
            asPreV104LegacyRow(insert);
            return;
        }
        insert.run();
        // Story 0269: ADR retrieval reads the chunk projection of the parent row.
        insertAdrChunk(projectId, repositoryId, generationId, adrId, 0, space, vector);
    }

    private void insertAdrChunk(UUID projectId, UUID repositoryId, UUID generationId, UUID adrId,
            int ordinal, String space, String vector) {
        UUID documentId = jdbc.queryForObject("""
                SELECT id FROM retrieval_documents
                 WHERE project_id = ? AND source_repository_id = ? AND source_type = 'ADR_DOCUMENT'
                   AND source_id = ?
                """, UUID.class, projectId, repositoryId, adrId);
        jdbc.update("""
                INSERT INTO retrieval_document_chunks
                    (document_id, project_id, source_repository_id, source_id, generation_id,
                     chunker_version, ordinal, start_byte, end_byte, chunk_hash, vector_space_id, embedding, corpus)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CAST(? AS vector), 'ADR')
                """, documentId, projectId, repositoryId, adrId, generationId, CHUNKER, ordinal,
                ordinal * 10, ordinal * 10 + 10, UUID.randomUUID().toString().replace("-", ""), space, vector);
    }

    /**
     * Simulates a vector written before V104 (no Core-verified identity). The
     * NOT VALID check rejects such writes today, so it is lifted only for the
     * insert and restored exactly as V104 defines it.
     */
    private void asPreV104LegacyRow(Runnable insert) {
        jdbc.execute("ALTER TABLE retrieval_documents DROP CONSTRAINT ck_retrieval_documents_embedding_space");
        try {
            insert.run();
        } finally {
            jdbc.execute("""
                    ALTER TABLE retrieval_documents
                        ADD CONSTRAINT ck_retrieval_documents_embedding_space
                            CHECK (embedding IS NULL OR vector_space_id IS NOT NULL) NOT VALID
                    """);
        }
    }

    private void insertLegacyAdrWithoutRepositoryProvenance(
            UUID projectId, UUID adrId, String model, String path) {
        asPreV104LegacyRow(() -> jdbc.update("""
                INSERT INTO retrieval_documents
                    (project_id, source_type, source_id, trust_tier, status, title, content,
                     content_hash, embedding, embedding_model, indexed_at, metadata)
                VALUES (?, 'ADR_DOCUMENT', ?, 'TECHNICAL_EVIDENCE', 'CURRENT', 'legacy',
                        'legacy body', ?, CAST(? AS vector), ?, now(), jsonb_build_object('path', ?))
                """, projectId, adrId, UUID.randomUUID().toString(), vector(1.0f), model, path));
    }

    private String vector(float value) {
        return "[" + (value == 0.0f ? "0" : value) + "," + "0,".repeat(1534) + "0]";
    }

    private UUID insertRepositorySource(UUID projectId) {
        UUID sourceId = UUID.randomUUID();
        jdbc.update("""
                INSERT INTO sources
                    (id, project_id, type, name, repository_url, active, created_at, updated_at)
                VALUES (?, ?, 'GIT_REPOSITORY', 'test', 'https://example.invalid/repo.git',
                        TRUE, now(), now())
                """, sourceId, projectId);
        return sourceId;
    }

    private RetrievalDocument adrDocument(
            UUID projectId, UUID repositoryId, UUID sourceId, String revision) {
        return RetrievalDocument.builder()
                .projectId(projectId)
                .sourceRepositoryId(repositoryId)
                .sourceType("ADR_DOCUMENT")
                .sourceId(sourceId)
                .sourceRevision(revision)
                .trustTier("HUMAN_AUTHORED")
                .status("CURRENT")
                .title("ADR test")
                .content("Pinned ADR content")
                .contentHash(UUID.randomUUID().toString())
                .indexedAt(Instant.now())
                .metadata(Map.of())
                .build();
    }

    // --- content-hash idempotency ---

    @Test
    void existsByContentHashDetectsMatchingRow() {
        UUID projectId = insertProject();
        UUID sourceId = UUID.randomUUID();
        String hash = "sha256-" + UUID.randomUUID();

        repository.save(RetrievalDocument.builder()
                .projectId(projectId)
                .sourceType("INSIGHT")
                .sourceId(sourceId)
                .trustTier("TRUSTED")
                .status("CURRENT")
                .title("Title")
                .content("Content")
                .contentHash(hash)
                .indexedAt(Instant.now())
                .metadata(Map.of())
                .build());

        assertThat(repository.existsByProjectIdAndSourceTypeAndSourceIdAndContentHash(
                projectId, "INSIGHT", sourceId, hash)).isTrue();

        assertThat(repository.existsByProjectIdAndSourceTypeAndSourceIdAndContentHash(
                projectId, "INSIGHT", sourceId, "different-hash")).isFalse();
    }

    // --- similarity search ---

    @Test
    void similaritySearch_returnsCandidateCloseToQueryVector() {
        UUID projectId = insertProject();
        UUID sourceId = UUID.randomUUID();

        // Insert a document with a known embedding: [1, 0, 0, ..., 0] (1536 dims)
        float[] docVector = new float[1536];
        docVector[0] = 1.0f;
        insertDocumentWithEmbedding(projectId, sourceId, "INSIGHT", "Bounded context isolation", docVector);

        // Query with the same vector → cosine distance = 0 (identical direction)
        float[] queryVector = new float[1536];
        queryVector[0] = 1.0f;

        var results = repository.findByProjectIdAndSimilarity(projectId, SPACE, queryVector, 10, 0.5f);

        assertThat(results).hasSize(1);
        assertThat(results.get(0).getSourceId()).isEqualTo(sourceId);
    }

    @Test
    void similaritySearch_excludesCandidateBeyondMaxDistance() {
        UUID projectId = insertProject();

        // Insert a document with [1, 0, ..., 0]
        float[] docVector = new float[1536];
        docVector[0] = 1.0f;
        insertDocumentWithEmbedding(projectId, UUID.randomUUID(), "INSIGHT", "Title A", docVector);

        // Query with [0, 1, 0, ..., 0] → cosine distance = 1.0 (orthogonal)
        float[] queryVector = new float[1536];
        queryVector[1] = 1.0f;

        var results = repository.findByProjectIdAndSimilarity(projectId, SPACE, queryVector, 10, 0.5f);

        assertThat(results).isEmpty();
    }

    @Test
    void similaritySearch_respectsProjectIsolation() {
        UUID projectA = insertProject();
        UUID projectB = insertProject();

        float[] vector = new float[1536];
        vector[0] = 1.0f;
        insertDocumentWithEmbedding(projectA, UUID.randomUUID(), "INSIGHT", "Project A insight", vector);

        float[] queryVector = new float[1536];
        queryVector[0] = 1.0f;

        var fromB = repository.findByProjectIdAndSimilarity(projectB, SPACE, queryVector, 10, 0.5f);

        assertThat(fromB).isEmpty();
    }

    @Test
    void similaritySearch_excludesDocumentsWithNullEmbedding() {
        UUID projectId = insertProject();
        UUID sourceId = UUID.randomUUID();

        repository.save(RetrievalDocument.builder()
                .projectId(projectId)
                .sourceType("INSIGHT")
                .sourceId(sourceId)
                .trustTier("TRUSTED")
                .status("CURRENT")
                .title("No embedding yet")
                .content("Content")
                .contentHash("hash-no-emb")
                .indexedAt(Instant.now())
                .metadata(Map.of())
                .build());

        float[] queryVector = new float[1536];
        queryVector[0] = 1.0f;

        var results = repository.findByProjectIdAndSimilarity(projectId, SPACE, queryVector, 10, 0.5f);

        assertThat(results).isEmpty();
    }

    @Test
    void similaritySearch_excludesSupersededDocuments() {
        UUID projectId = insertProject();
        UUID sourceId = UUID.randomUUID();

        float[] vector = new float[1536];
        vector[0] = 1.0f;
        insertDocumentWithEmbeddingAndStatus(projectId, sourceId, "INSIGHT", "Superseded insight",
                vector, "SUPERSEDED");

        float[] queryVector = new float[1536];
        queryVector[0] = 1.0f;

        var results = repository.findByProjectIdAndSimilarity(projectId, SPACE, queryVector, 10, 0.5f);

        assertThat(results).isEmpty();
    }

    // --- helper ---

    private UUID insertProject() {
        UUID id = UUID.randomUUID();
        OffsetDateTime now = OffsetDateTime.now();
        jdbc.update("""
                INSERT INTO projects (id, name, slug, description, status, created_at, updated_at)
                VALUES (?, ?, ?, '', 'ACTIVE', ?, ?)
                """, id, "Retrieval Test " + id, "retrieval-test-" + id, now, now);
        return id;
    }

    private void insertDocumentWithEmbedding(UUID projectId, UUID sourceId,
            String sourceType, String title, float[] vector) {
        insertDocumentWithEmbeddingAndStatus(projectId, sourceId, sourceType, title, vector, "CURRENT");
    }

    private void insertDocumentWithEmbeddingAndStatus(UUID projectId, UUID sourceId,
            String sourceType, String title, float[] vector, String status) {
        insertDocumentInSpace(projectId, sourceId, sourceType, title, vector, status, SPACE);
    }

    private void insertDocumentInSpace(UUID projectId, UUID sourceId,
            String sourceType, String title, float[] vector, String status, String space) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < vector.length; i++) {
            if (i > 0) sb.append(",");
            sb.append(vector[i]);
        }
        sb.append("]");
        String vectorStr = sb.toString();

        OffsetDateTime now = OffsetDateTime.now();
        Runnable insert = () -> jdbc.update("""
                INSERT INTO retrieval_documents
                    (id, project_id, source_type, source_id, trust_tier, status,
                     title, content, content_hash, embedding, embedding_model, vector_space_id,
                     indexed_at, metadata)
                VALUES (gen_random_uuid(), ?, ?, ?, 'TRUSTED', ?,
                        ?, 'Content', ?, CAST(? AS vector), 'text-embedding-3-small', ?, ?,
                        CAST(? AS jsonb))
                """,
                projectId, sourceType, sourceId, status,
                title, "hash-" + sourceId, vectorStr, space, now,
                space == null
                        ? "{\"embeddingIdentity\":{\"vectorSpaceId\":\"" + SPACE.substring(4) + "\"}}"
                        : "{}");
        if (space == null) asPreV104LegacyRow(insert); else insert.run();
    }

    private static float[] direction(float x, float y) {
        float[] vector = new float[1536];
        vector[0] = x;
        vector[1] = y;
        return vector;
    }

    // --- Story 0268: vector-space isolation ---

    @Test
    void similaritySearch_returnsOnlyRowsOfTheExpectedSpaceDespiteSameModelStringAndDimensions() {
        UUID projectId = insertProject();
        UUID compatible = UUID.randomUUID();
        insertDocumentInSpace(projectId, compatible, "INSIGHT", "compatible", direction(1f, 0.2f), "CURRENT", SPACE);
        insertDocumentInSpace(projectId, UUID.randomUUID(), "INSIGHT", "other provider",
                direction(1f, 0f), "CURRENT", OTHER_SPACE);

        var results = repository.findByProjectIdAndSimilarity(projectId, SPACE, direction(1f, 0f), 10, 0.5f);

        assertThat(results).extracting(RetrievalDocument::getSourceId).containsExactly(compatible);
        assertThat(results).allMatch(document -> SPACE.equals(document.getVectorSpaceId()));
    }

    @Test
    void similaritySearch_excludesLegacyVectorsWithoutCoreVerifiedIdentityButKeepsThem() {
        UUID projectId = insertProject();
        UUID legacy = UUID.randomUUID();
        // Legacy row carries 0266 JSONB identity metadata; it is deliberately not trusted.
        insertDocumentInSpace(projectId, legacy, "INSIGHT", "legacy", direction(1f, 0f), "CURRENT", null);

        assertThat(repository.findByProjectIdAndSimilarity(projectId, SPACE, direction(1f, 0f), 10, 0.5f))
                .isEmpty();
        assertThat(jdbc.queryForObject("""
                SELECT count(*) FROM retrieval_documents
                 WHERE project_id = ? AND source_id = ? AND embedding IS NOT NULL
                   AND vector_space_id IS NULL
                """, Integer.class, projectId, legacy)).isEqualTo(1);
    }

    @Test
    void newVectorWithoutIdentityIsRejectedByV104Constraint() {
        UUID projectId = insertProject();

        assertThatThrownBy(() -> jdbc.update("""
                INSERT INTO retrieval_documents
                    (project_id, source_type, source_id, trust_tier, status, title, content,
                     content_hash, embedding, embedding_model, indexed_at, metadata)
                VALUES (?, 'INSIGHT', ?, 'TRUSTED', 'CURRENT', 't', 'c', 'h',
                        CAST(? AS vector), 'text-embedding-3-small', now(), '{}'::jsonb)
                """, projectId, UUID.randomUUID(), vector(1.0f)))
                .isInstanceOf(DataIntegrityViolationException.class);
    }

    /**
     * Acceptance criterion 2: with N >= K incompatible vectors nearer to the query
     * than K compatible ones, LIMIT K returns exactly the K compatible vectors,
     * even when the planner is forced onto the HNSW index.
     */
    @Test
    void topK_isNotConsumedByNearerIncompatibleVectors() {
        UUID projectId = insertProject();
        int k = 3;
        for (int index = 1; index <= 80; index++) {
            insertDocumentInSpace(projectId, UUID.randomUUID(), "INSIGHT", "incompatible " + index,
                    direction(1f, 0.001f * index), "CURRENT", OTHER_SPACE);
        }
        List<UUID> compatible = new java.util.ArrayList<>();
        for (int index = 0; index < k; index++) {
            UUID id = UUID.randomUUID();
            compatible.add(id);
            insertDocumentInSpace(projectId, id, "INSIGHT", "compatible " + index,
                    direction(1f, 0.5f + 0.01f * index), "CURRENT", SPACE);
        }
        jdbc.execute("ANALYZE retrieval_documents");

        var transaction = new org.springframework.transaction.support.TransactionTemplate(transactionManager);
        List<RetrievalDocument> results = transaction.execute(status -> {
            jdbc.execute("SET LOCAL enable_seqscan = off");
            return vectorQueryIsolation.query(() -> repository.findByProjectIdAndSimilarity(
                    projectId, SPACE, direction(1f, 0f), k, 0.4f));
        });

        assertThat(results).extracting(RetrievalDocument::getSourceId)
                .containsExactlyElementsOf(compatible);
        assertThat(vectorQueryIsolation.strategy())
                .isNotEqualTo(com.hopeful117.devlogai.retrieval.space.VectorQueryIsolation.Strategy.NONE);
        System.out.println("[Story 0268] pgvector extversion=" + jdbc.queryForObject(
                "SELECT extversion FROM pg_extension WHERE extname = 'vector'", String.class)
                + " strategy=" + vectorQueryIsolation.strategy());
    }

    @Test
    void adrCandidatesRequireMatchingSpaceOnDocumentAndCoverage() {
        UUID projectId = insertProject();
        UUID repositoryId = insertRepositorySource(projectId);
        UUID generationId = UUID.randomUUID();
        String revision = "c".repeat(40);
        String model = "text-embedding-3-small";
        jdbc.update("""
                INSERT INTO project_source_freshness
                    (id, project_id, source_id, status, guidance, requested_revision,
                     current_revision, checked_at, ingested_revision)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main',
                        ?, now(), ?)
                """, UUID.randomUUID(), projectId, repositoryId, revision, revision);
        jdbc.update("""
                INSERT INTO retrieval_corpus_generations
                    (corpus, role, project_id, source_repository_id, generation_id, chunker_version, target_revision,
                     embedding_model, vector_space_id, status, expected_documents,
                     indexed_documents, failed_documents, started_at, completed_at)
                VALUES ('ADR', 'ACTIVE', ?, ?, ?, 'adr-markdown-v1', ?, ?, ?, 'COMPLETE', 3, 3, 0, now(), now())
                """, projectId, repositoryId, generationId, revision, model, SPACE);
        UUID compatible = UUID.randomUUID();
        insertAdrVector(projectId, repositoryId, generationId, compatible, revision, model, SPACE,
                "docs/decisions/ADR-201.md", vector(1.0f));
        insertAdrVector(projectId, repositoryId, generationId, UUID.randomUUID(), revision, model,
                OTHER_SPACE, "docs/decisions/ADR-202.md", vector(1.0f));
        insertAdrVector(projectId, repositoryId, generationId, UUID.randomUUID(), revision, model,
                null, "docs/decisions/ADR-203.md", vector(1.0f));

        assertThat(repository.findCorpusCandidates(DocumentCorpus.ADR, projectId, repositoryId, revision, generationId,
                model, SPACE, CHUNKER, vector(1.0f), 80, 10, 0.4))
                .extracting(RetrievalDocumentRepository.DocumentVectorHit::getSourceId)
                .containsExactly(compatible);
        // Coverage of another space never authorizes these vectors.
        assertThat(repository.findCorpusCandidates(DocumentCorpus.ADR, projectId, repositoryId, revision, generationId,
                model, OTHER_SPACE, CHUNKER, vector(1.0f), 80, 10, 0.4)).isEmpty();
    }

    @Test
    void changedVectorSpaceForcesNewAdrGeneration() {
        UUID projectId = insertProject();
        UUID repositoryId = insertRepositorySource(projectId);
        String revision = "8".repeat(40);
        UUID previousGeneration = UUID.randomUUID();
        jdbc.update("""
                INSERT INTO project_source_freshness
                    (id, project_id, source_id, status, guidance, requested_revision,
                     current_revision, checked_at, ingested_revision)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main',
                        ?, now(), ?)
                """, UUID.randomUUID(), projectId, repositoryId, revision, revision);
        jdbc.update("""
                INSERT INTO retrieval_corpus_generations
                    (corpus, role, project_id, source_repository_id, generation_id, chunker_version, target_revision,
                     embedding_model, vector_space_id, status, started_at, completed_at)
                VALUES ('ADR', 'ACTIVE', ?, ?, ?, 'adr-markdown-v1', ?, ?, ?, 'COMPLETE', now(), now())
                """, projectId, repositoryId, previousGeneration, revision,
                adrIndexingRunService.configuredModel(), OTHER_SPACE);

        UUID generation = adrIndexingRunService.schedule(projectId, repositoryId, revision, false);

        assertThat(generation).isNotNull().isNotEqualTo(previousGeneration);
        assertThat(jdbc.queryForMap("""
                SELECT status, vector_space_id FROM retrieval_corpus_generations
                 WHERE project_id = ? AND source_repository_id = ? AND role = 'CANDIDATE'
                """, projectId, repositoryId))
                .containsEntry("status", "PENDING")
                .containsEntry("vector_space_id", SPACE);
    }

    @Test
    void unchangedVectorSpaceReusesCurrentAdrGeneration() {
        UUID projectId = insertProject();
        UUID repositoryId = insertRepositorySource(projectId);
        String revision = "7".repeat(40);
        UUID currentGeneration = UUID.randomUUID();
        jdbc.update("""
                INSERT INTO project_source_freshness
                    (id, project_id, source_id, status, guidance, requested_revision,
                     current_revision, checked_at, ingested_revision)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main',
                        ?, now(), ?)
                """, UUID.randomUUID(), projectId, repositoryId, revision, revision);
        jdbc.update("""
                INSERT INTO retrieval_corpus_generations
                    (corpus, role, project_id, source_repository_id, generation_id, chunker_version, target_revision,
                     embedding_model, vector_space_id, status, started_at, completed_at)
                VALUES ('ADR', 'ACTIVE', ?, ?, ?, 'adr-markdown-v1', ?, ?, ?, 'COMPLETE', now(), now())
                """, projectId, repositoryId, currentGeneration, revision,
                adrIndexingRunService.configuredModel(), SPACE);

        assertThat(adrIndexingRunService.schedule(projectId, repositoryId, revision, false))
                .isEqualTo(currentGeneration);
    }

    // --- Story 0269: chunked ADR retrieval and controlled generations ---

    private String direction1536(float x, float y) {
        float[] value = direction(x, y);
        StringBuilder literal = new StringBuilder("[");
        for (int index = 0; index < value.length; index++) {
            if (index > 0) literal.append(',');
            literal.append(value[index]);
        }
        return literal.append(']').toString();
    }

    private record AdrScope(UUID projectId, UUID repositoryId, UUID generationId, String revision) {}

    private AdrScope completeAdrScope(String status, String chunkerVersion) {
        UUID projectId = insertProject();
        UUID repositoryId = insertRepositorySource(projectId);
        UUID generationId = UUID.randomUUID();
        String revision = UUID.randomUUID().toString().replace("-", "").substring(0, 32) + "00000000";
        jdbc.update("""
                INSERT INTO project_source_freshness
                    (id, project_id, source_id, status, guidance, requested_revision,
                     current_revision, checked_at, ingested_revision)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main', ?, now(), ?)
                """, UUID.randomUUID(), projectId, repositoryId, revision, revision);
        jdbc.update("""
                INSERT INTO retrieval_corpus_generations
                    (corpus, role, project_id, source_repository_id, generation_id, chunker_version, target_revision,
                     embedding_model, vector_space_id, status, started_at, completed_at)
                VALUES ('ADR', ?, ?, ?, ?, ?, ?, 'text-embedding-3-small', ?, ?, now(), now())
                """, "COMPLETE".equals(status) ? "ACTIVE" : "CANDIDATE", projectId, repositoryId, generationId, chunkerVersion, revision, SPACE, status);
        return new AdrScope(projectId, repositoryId, generationId, revision);
    }

    private UUID adrWithChunks(AdrScope scope, int adrNumber, float... ys) {
        UUID adrId = UUID.randomUUID();
        jdbc.update("""
                INSERT INTO retrieval_documents
                    (project_id, source_repository_id, index_generation_id, source_type, source_id,
                     source_revision, trust_tier, status, title, content, content_hash,
                     embedding_model, indexed_at, metadata)
                VALUES (?, ?, ?, 'ADR_DOCUMENT', ?, ?, 'HUMAN_AUTHORED', 'CURRENT', 't', 'c', ?,
                        'text-embedding-3-small', now(), jsonb_build_object('path', ?))
                """, scope.projectId(), scope.repositoryId(), scope.generationId(), adrId, scope.revision(),
                UUID.randomUUID().toString(), "docs/decisions/ADR-%03d.md".formatted(adrNumber));
        for (int ordinal = 0; ordinal < ys.length; ordinal++) {
            insertAdrChunk(scope.projectId(), scope.repositoryId(), scope.generationId(), adrId, ordinal,
                    SPACE, direction1536(1f, ys[ordinal]));
        }
        return adrId;
    }

    private List<UUID> adrHits(AdrScope scope, int limit) {
        return repository.findCorpusCandidates(DocumentCorpus.ADR, scope.projectId(), scope.repositoryId(), scope.revision(),
                        scope.generationId(), "text-embedding-3-small", SPACE, CHUNKER, direction1536(1f, 0f),
                        RetrievalDocumentRepository.documentChunkPrefetch(limit), limit, 0.4)
                .stream().map(RetrievalDocumentRepository.DocumentVectorHit::getSourceId).toList();
    }

    @Test
    void adrRetrievalReturnsOneCandidatePerAdrRankedByBestChunk() {
        AdrScope scope = completeAdrScope("COMPLETE", CHUNKER);
        UUID best = adrWithChunks(scope, 301, 0.30f, 0.01f, 0.20f);
        UUID second = adrWithChunks(scope, 302, 0.05f);

        assertThat(adrHits(scope, 10)).containsExactly(best, second);
    }

    @Test
    void adrCandidatesCarryTheirBestChunksWithoutChangingTheRanking() {  // Story 0276 D1, AC1
        AdrScope scope = completeAdrScope("COMPLETE", CHUNKER);
        UUID best = adrWithChunks(scope, 305, 0.30f, 0.01f, 0.20f);
        UUID second = adrWithChunks(scope, 306, 0.05f);

        var hits = repository.findCorpusCandidates(DocumentCorpus.ADR, scope.projectId(), scope.repositoryId(), scope.revision(),
                scope.generationId(), "text-embedding-3-small", SPACE, CHUNKER, direction1536(1f, 0f),
                RetrievalDocumentRepository.documentChunkPrefetch(10), 10, 0.4);

        assertThat(hits).extracting(RetrievalDocumentRepository.DocumentVectorHit::getSourceId)
                .containsExactly(best, second);
        var chunks = com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector
                .parseChunkHits(hits.getFirst().getChunks());
        assertThat(chunks).extracting(c -> c.ordinal()).containsExactly(1, 2);
        assertThat(chunks.getFirst().distance()).isEqualTo(hits.getFirst().getDistance(),
                org.assertj.core.data.Offset.offset(1e-9));
        String storedHash = jdbc.queryForObject("""
                SELECT chunk_hash FROM retrieval_document_chunks
                 WHERE generation_id = ? AND source_id = ? AND ordinal = 1
                """, String.class, scope.generationId(), best);
        assertThat(chunks.getFirst().chunkHash()).isEqualTo(storedHash);

        // Chunks beyond the distance bound are not reported.
        var bounded = repository.findCorpusCandidates(DocumentCorpus.ADR, scope.projectId(), scope.repositoryId(), scope.revision(),
                scope.generationId(), "text-embedding-3-small", SPACE, CHUNKER, direction1536(1f, 0f),
                RetrievalDocumentRepository.documentChunkPrefetch(10), 10, hits.getFirst().getDistance() + 1e-6);
        assertThat(com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector
                .parseChunkHits(bounded.getFirst().getChunks())).extracting(c -> c.ordinal()).containsExactly(1);
    }

    @Test
    void longAdrCannotCrowdOutOtherAdrsFromTopK() {
        AdrScope scope = completeAdrScope("COMPLETE", CHUNKER);
        float[] near = new float[20];
        for (int index = 0; index < near.length; index++) near[index] = 0.001f * (index + 1);
        UUID longAdr = adrWithChunks(scope, 310, near);
        UUID second = adrWithChunks(scope, 311, 0.30f);
        UUID third = adrWithChunks(scope, 312, 0.40f);

        var transaction = new org.springframework.transaction.support.TransactionTemplate(transactionManager);
        List<UUID> hits = transaction.execute(status -> {
            jdbc.execute("SET LOCAL enable_seqscan = off");
            return vectorQueryIsolation.query(() -> adrHits(scope, 3));
        });

        assertThat(hits).containsExactly(longAdr, second, third);
    }

    @Test
    void partialOrForeignChunkerGenerationsAreInvisible() {
        AdrScope inProgress = completeAdrScope("IN_PROGRESS", CHUNKER);
        adrWithChunks(inProgress, 320, 0.01f);
        assertThat(adrHits(inProgress, 10)).isEmpty();

        AdrScope otherChunker = completeAdrScope("COMPLETE", "adr-markdown-v0");
        adrWithChunks(otherChunker, 321, 0.01f);
        assertThat(adrHits(otherChunker, 10)).isEmpty();
    }

    @Test
    void finalizeRequiresEveryPlannedChunkAndDropsSupersededGenerations() {
        AdrScope scope = completeAdrScope("IN_PROGRESS", CHUNKER);
        String model = adrIndexingRunService.configuredModel();
        jdbc.update("""
                UPDATE retrieval_corpus_generations
                   SET expected_documents = 1, expected_chunks = 2, embedding_model = ?
                 WHERE project_id = ? AND source_repository_id = ?
                """, model, scope.projectId(), scope.repositoryId());
        String hash = "a".repeat(64);
        UUID adrId = UUID.randomUUID();
        jdbc.update("""
                INSERT INTO retrieval_documents
                    (project_id, source_repository_id, index_generation_id, source_type, source_id,
                     source_revision, trust_tier, status, title, content, content_hash,
                     embedding_model, indexed_at, metadata)
                VALUES (?, ?, ?, 'ADR_DOCUMENT', ?, ?, 'HUMAN_AUTHORED', 'CURRENT', 't', 'c', ?, ?, now(),
                        jsonb_build_object('path', 'docs/decisions/ADR-330.md'))
                """, scope.projectId(), scope.repositoryId(), scope.generationId(), adrId, scope.revision(),
                hash, model);
        jdbc.update("""
                INSERT INTO retrieval_indexing_queue
                    (project_id, source_repository_id, source_type, source_id, target_revision,
                     generation_id, source_path, content_hash, queued_at, status)
                VALUES (?, ?, 'ADR_DOCUMENT', ?, ?, ?, 'docs/decisions/ADR-330.md', ?, now(), 'DONE')
                """, scope.projectId(), scope.repositoryId(), adrId, scope.revision(), scope.generationId(), hash);
        insertAdrChunk(scope.projectId(), scope.repositoryId(), scope.generationId(), adrId, 0, SPACE,
                direction1536(1f, 0f));
        insertAdrChunk(scope.projectId(), scope.repositoryId(), UUID.randomUUID(), adrId, 0, SPACE,
                direction1536(1f, 0f));

        adrIndexingRunService.finalizeCoverage(scope.projectId(), scope.repositoryId(), scope.generationId());
        assertThat(coverageStatus(scope)).isEqualTo("INCOMPLETE");

        jdbc.update("""
                UPDATE retrieval_corpus_generations SET status = 'IN_PROGRESS', last_error = NULL
                 WHERE project_id = ? AND source_repository_id = ?
                """, scope.projectId(), scope.repositoryId());
        insertAdrChunk(scope.projectId(), scope.repositoryId(), scope.generationId(), adrId, 1, SPACE,
                direction1536(1f, 0.1f));

        adrIndexingRunService.finalizeCoverage(scope.projectId(), scope.repositoryId(), scope.generationId());

        assertThat(coverageStatus(scope)).isEqualTo("COMPLETE");
        assertThat(jdbc.queryForObject("""
                SELECT count(*) FROM retrieval_document_chunks
                 WHERE project_id = ? AND source_repository_id = ?
                """, Integer.class, scope.projectId(), scope.repositoryId())).isEqualTo(2);
        assertThat(jdbc.queryForObject("""
                SELECT indexed_chunks FROM retrieval_corpus_generations
                 WHERE project_id = ? AND source_repository_id = ?
                """, Integer.class, scope.projectId(), scope.repositoryId())).isEqualTo(2);
    }

    private String coverageStatus(AdrScope scope) {
        return jdbc.queryForObject("""
                SELECT status FROM retrieval_corpus_generations
                 WHERE project_id = ? AND source_repository_id = ?
                """, String.class, scope.projectId(), scope.repositoryId());
    }

    @Test
    void inventoryOverBudgetQueuesNothingAndMarksCoverageIncomplete() {
        List<com.hopeful117.devlogai.retrieval.chunking.DocumentChunk> tooMany = new java.util.ArrayList<>();
        for (int ordinal = 0; ordinal < 33; ordinal++) {
            tooMany.add(new com.hopeful117.devlogai.retrieval.chunking.DocumentChunk(
                    ordinal, ordinal, ordinal + 1, "b", "t" + ordinal, "%064d".formatted(ordinal)));
        }
        assertRejectedInventory(tooMany, "CHUNK_BUDGET_EXCEEDED", 33);
    }

    /** Story 0270 AC5: a content-guard hit queues nothing and never stores the matched text. */
    @Test
    void inventoryTrippingContentGuardQueuesNothing() {
        var leaking = List.of(new com.hopeful117.devlogai.retrieval.chunking.DocumentChunk(
                0, 0, 10, "ADR-341 — T", "ADR-341 — T\n\nkey AKIAIOSFODNN7EXAMPLE", "e".repeat(64)));
        String error = assertRejectedInventory(leaking, "CONTENT_GUARD_BLOCKED", 1);
        assertThat(error).contains("ADR-341#0 AWS_ACCESS_KEY_ID").doesNotContain("AKIAIOSFODNN7EXAMPLE");
    }

    private String assertRejectedInventory(List<com.hopeful117.devlogai.retrieval.chunking.DocumentChunk> planned,
            String verdict, int expectedChunks) {
        AdrScope scope = completeAdrScope("PENDING", CHUNKER);
        jdbc.update("""
                UPDATE retrieval_corpus_generations SET embedding_model = ?
                 WHERE project_id = ? AND source_repository_id = ?
                """, adrIndexingRunService.configuredModel(), scope.projectId(), scope.repositoryId());
        jdbc.update("""
                INSERT INTO retrieval_indexing_queue
                    (project_id, source_repository_id, source_type, source_id, target_revision,
                     generation_id, status)
                VALUES (?, ?, 'ADR_INVENTORY', ?, ?, ?, 'PROCESSING')
                """, scope.projectId(), scope.repositoryId(), scope.repositoryId(), scope.revision(),
                scope.generationId());
        var inventoryJob = RetrievalIndexingQueueEntry.builder()
                .id(jdbc.queryForObject("SELECT id FROM retrieval_indexing_queue WHERE generation_id = ?",
                        UUID.class, scope.generationId()))
                .projectId(scope.projectId()).sourceRepositoryId(scope.repositoryId())
                .sourceType("ADR_INVENTORY").sourceId(scope.repositoryId())
                .targetRevision(scope.revision()).generationId(scope.generationId())
                .queuedAt(Instant.now()).status("PROCESSING").build();
        String path = "docs/decisions/ADR-340.md";
        UUID adrId = RepositoryDocumentInventory.canonicalSourceId(scope.projectId(), scope.repositoryId(), path);
        var inventory = new RepositoryDocumentInventory.Inventory(
                new DocumentGitObjectReader.Commit(scope.repositoryId(), java.nio.file.Path.of("/tmp"), scope.revision()),
                List.of(new RepositoryDocumentInventory.DocumentFile(path, "340", "b".repeat(64), adrId)),
                "c".repeat(64), 1, Map.of(adrId, planned));

        boolean accepted = adrIndexingRunService.acceptInventory(scope.projectId(), scope.repositoryId(),
                scope.revision(), scope.generationId(), inventory, inventoryJob);

        assertThat(accepted).isFalse();
        assertThat(jdbc.queryForMap("""
                SELECT status, last_error, expected_chunks FROM retrieval_corpus_generations
                 WHERE project_id = ? AND source_repository_id = ?
                """, scope.projectId(), scope.repositoryId()))
                .containsEntry("status", "INCOMPLETE")
                .containsEntry("expected_chunks", expectedChunks)
                .hasEntrySatisfying("last_error", error ->
                        assertThat((String) error).startsWith(verdict));
        assertThat(jdbc.queryForObject("""
                SELECT count(*) FROM retrieval_indexing_queue
                 WHERE generation_id = ? AND source_type = 'ADR_DOCUMENT'
                """, Integer.class, scope.generationId())).isZero();
        return jdbc.queryForObject("""
                SELECT last_error FROM retrieval_corpus_generations
                 WHERE project_id = ? AND source_repository_id = ?
                """, String.class, scope.projectId(), scope.repositoryId());
    }

    /**
     * Story 0270 A2 AC2: with the project-wide channel disabled (default in this context), an older
     * pending STORY entry is never processed and does not block a newer ADR entry.
     */
    @Test
    void disabledProjectWideChannelNeitherSendsNorStarvesAdrJobs() {
        UUID projectId = insertProject();
        UUID repositoryId = insertRepositorySource(projectId);
        UUID storyEntry = UUID.randomUUID();
        UUID adrEntry = UUID.randomUUID();
        jdbc.update("""
                INSERT INTO retrieval_indexing_queue (id, project_id, source_type, source_id, queued_at, status, attempts)
                VALUES (?, ?, 'STORY', ?, now() - interval '1 day', 'PENDING', 0)
                """, storyEntry, projectId, UUID.randomUUID());
        jdbc.update("""
                INSERT INTO retrieval_indexing_queue
                    (id, project_id, source_repository_id, source_type, source_id, target_revision,
                     generation_id, source_path, content_hash, queued_at, status, attempts)
                VALUES (?, ?, ?, 'ADR_DOCUMENT', ?, ?, ?, 'docs/decisions/ADR-990.md', ?, now(), 'PENDING', 0)
                """, adrEntry, projectId, repositoryId, UUID.randomUUID(), "1".repeat(40), UUID.randomUUID(),
                "f".repeat(64));

        queueProcessor.process();

        assertThat(jdbc.queryForMap("SELECT status, attempts FROM retrieval_indexing_queue WHERE id = ?", storyEntry))
                .containsEntry("status", "PENDING").containsEntry("attempts", 0);
        assertThat(jdbc.queryForObject("SELECT attempts FROM retrieval_indexing_queue WHERE id = ?",
                Integer.class, adrEntry)).isEqualTo(1);
    }

    /** Story 0270 A3-D3: native queue totals of one generation. */
    @Test
    void countsQueueEntriesOfOneGenerationByStatus() {
        UUID projectId = insertProject();
        UUID repositoryId = insertRepositorySource(projectId);
        UUID generation = UUID.randomUUID();
        for (String status : List.of("DONE", "DONE", "PENDING", "FAILED")) {
            jdbc.update("""
                    INSERT INTO retrieval_indexing_queue
                        (project_id, source_repository_id, source_type, source_id, target_revision,
                         generation_id, source_path, content_hash, queued_at, status, attempts)
                    VALUES (?, ?, 'ADR_DOCUMENT', ?, ?, ?, 'docs/decisions/ADR-001.md', ?, now(), ?, 0)
                    """, projectId, repositoryId, UUID.randomUUID(), "2".repeat(40), generation, "e".repeat(64), status);
        }

        var counts = queueRepository.countByGeneration(generation).stream()
                .collect(java.util.stream.Collectors.toMap(
                        com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository.StatusCount::getStatus,
                        com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository.StatusCount::getCount));

        assertThat(counts).containsExactlyInAnyOrderEntriesOf(Map.of("DONE", 2L, "PENDING", 1L, "FAILED", 1L));
        assertThat(queueRepository.countByGeneration(UUID.randomUUID())).isEmpty();
    }
}
