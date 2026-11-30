package com.hopeful117.devlogai.retrieval;

import com.hopeful117.devlogai.retrieval.entity.RetrievalDocument;
import com.hopeful117.devlogai.retrieval.repository.RetrievalDocumentRepository;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingRunService;
import com.hopeful117.devlogai.retrieval.service.AdrRepositoryDocumentInventory;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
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
import java.nio.file.Path;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

@SpringBootTest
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
    private AdrIndexingRunService adrIndexingRunService;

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
                INSERT INTO retrieval_adr_index_coverage
                    (project_id, source_repository_id, generation_id, target_revision,
                     embedding_model, status, expected_documents, indexed_documents,
                     failed_documents, started_at, completed_at)
                VALUES (?, ?, ?, ?, ?, 'COMPLETE', 1, 1, 0, now(), now())
                """, projectId, repositoryId, generationId, revision, model);
        insertAdrVector(projectId, repositoryId, generationId, adrId, revision, model,
                "docs/decisions/ADR-123.md", 1.0f);
        insertLegacyAdrWithoutRepositoryProvenance(
                projectId, UUID.randomUUID(), model, "docs/decisions/ADR-124.md");

        var results = repository.findAdrCandidates(
                projectId, repositoryId, revision, generationId, model,
                vector(1.0f), 10, 0.4);
        assertThat(results).hasSize(1);
        assertThat(results.getFirst().getSourceId()).isEqualTo(adrId);

        assertThat(repository.findAdrCandidates(
                projectId, otherRepositoryId, revision, generationId, model,
                vector(1.0f), 10, 0.4)).isEmpty();
        assertThat(repository.findAdrCandidates(
                projectId, repositoryId, "b".repeat(40), generationId, model,
                vector(1.0f), 10, 0.4)).isEmpty();
    }

    @Test
    void staleInventoryGenerationCannotReplaceCurrentCoverageOrQueueDocuments() {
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
                INSERT INTO retrieval_adr_index_coverage
                    (project_id, source_repository_id, generation_id, target_revision,
                     embedding_model, status, started_at)
                VALUES (?, ?, ?, ?, ?, 'PENDING', now())
                """, projectId, repositoryId, currentGeneration, revision, model);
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
        var inventory = new AdrRepositoryDocumentInventory.Inventory(
                new SynchronizedWorkspace(repositoryId, Path.of("/tmp"), revision),
                List.of(), "a".repeat(64), 0);

        boolean accepted = adrIndexingRunService.acceptInventory(
                projectId, repositoryId, revision, staleGeneration, inventory, staleJob);

        assertThat(accepted).isFalse();
        assertThat(jdbc.queryForObject("""
                SELECT generation_id FROM retrieval_adr_index_coverage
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
                INSERT INTO retrieval_adr_index_coverage
                    (project_id, source_repository_id, generation_id, target_revision,
                     embedding_model, status, expected_documents, started_at)
                VALUES (?, ?, ?, ?, ?, 'IN_PROGRESS', 0, now())
                """, projectId, repositoryId, generationId, revision, model);
        insertAdrVector(projectId, repositoryId, UUID.randomUUID(), UUID.randomUUID(),
                revision, model, "docs/decisions/ADR-001.md", 1.0f);

        adrIndexingRunService.finalizeCoverage(projectId, repositoryId, generationId);

        assertThat(jdbc.queryForObject("""
                SELECT status FROM retrieval_adr_index_coverage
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
                INSERT INTO retrieval_adr_index_coverage
                    (project_id, source_repository_id, generation_id, target_revision,
                     embedding_model, status, expected_documents, started_at)
                VALUES (?, ?, ?, ?, ?, 'IN_PROGRESS', 1, now())
                """, projectId, repositoryId, generationId, revision,
                adrIndexingRunService.configuredModel());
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
                SELECT status FROM retrieval_adr_index_coverage
                 WHERE project_id = ? AND source_repository_id = ?
                """, String.class, projectId, repositoryId)).isEqualTo("INCOMPLETE");
        assertThat(jdbc.queryForObject("""
                SELECT failed_documents FROM retrieval_adr_index_coverage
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
                INSERT INTO retrieval_adr_index_coverage
                    (project_id, source_repository_id, generation_id, target_revision,
                     embedding_model, status, started_at)
                VALUES (?, ?, ?, ?, ?, 'INCOMPLETE', now())
                """, projectId, repositoryId, oldGeneration, revision,
                adrIndexingRunService.configuredModel());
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
        jdbc.update("""
                INSERT INTO retrieval_documents
                    (project_id, source_repository_id, index_generation_id, source_type,
                     source_id, source_revision, trust_tier, status, title, content,
                     content_hash, embedding, embedding_model, indexed_at, metadata)
                VALUES (?, ?, ?, 'ADR_DOCUMENT', ?, ?, 'HUMAN_AUTHORED', 'CURRENT',
                        'ADR test', 'body', ?, CAST(? AS vector), ?, now(),
                        jsonb_build_object('path', ?))
                """, projectId, repositoryId, generationId, adrId, revision,
                UUID.randomUUID().toString(), vector(vectorValue), model, path);
    }

    private void insertLegacyAdrWithoutRepositoryProvenance(
            UUID projectId, UUID adrId, String model, String path) {
        jdbc.update("""
                INSERT INTO retrieval_documents
                    (project_id, source_type, source_id, trust_tier, status, title, content,
                     content_hash, embedding, embedding_model, indexed_at, metadata)
                VALUES (?, 'ADR_DOCUMENT', ?, 'TECHNICAL_EVIDENCE', 'CURRENT', 'legacy',
                        'legacy body', ?, CAST(? AS vector), ?, now(), jsonb_build_object('path', ?))
                """, projectId, adrId, UUID.randomUUID().toString(), vector(1.0f), model, path);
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

        var results = repository.findByProjectIdAndSimilarity(projectId, queryVector, 10, 0.5f);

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

        var results = repository.findByProjectIdAndSimilarity(projectId, queryVector, 10, 0.5f);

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

        var fromB = repository.findByProjectIdAndSimilarity(projectB, queryVector, 10, 0.5f);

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

        var results = repository.findByProjectIdAndSimilarity(projectId, queryVector, 10, 0.5f);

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

        var results = repository.findByProjectIdAndSimilarity(projectId, queryVector, 10, 0.5f);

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
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < vector.length; i++) {
            if (i > 0) sb.append(",");
            sb.append(vector[i]);
        }
        sb.append("]");
        String vectorStr = sb.toString();

        OffsetDateTime now = OffsetDateTime.now();
        jdbc.update("""
                INSERT INTO retrieval_documents
                    (id, project_id, source_type, source_id, trust_tier, status,
                     title, content, content_hash, embedding, embedding_model, indexed_at, metadata)
                VALUES (gen_random_uuid(), ?, ?, ?, 'TRUSTED', ?,
                        ?, 'Content', ?, CAST(? AS vector), 'text-embedding-3-small', ?, '{}'::jsonb)
                """,
                projectId, sourceType, sourceId, status,
                title, "hash-" + sourceId, vectorStr, now);
    }
}
