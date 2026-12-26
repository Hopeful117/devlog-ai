package com.hopeful117.devlogai.retrieval;

import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.util.List;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** Story 0312 AC-8: V114 on a database that already holds coverage, chunks and project-wide rows. */
@Testcontainers
class CorpusGenerationMigrationPostgresTest {

    @Container
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    private static final String VECTOR = "[1," + "0,".repeat(1534) + "0]";
    private static final String CHUNKS =
            "SELECT jsonb_agg(to_jsonb(ch) - 'corpus' ORDER BY ch.id)::text FROM retrieval_document_chunks ch";
    private static final String DOCUMENTS =
            "SELECT jsonb_agg(to_jsonb(d) ORDER BY d.id)::text FROM retrieval_documents d";
    private static final String COVERAGE = "SELECT jsonb_agg(to_jsonb(c) ORDER BY c.generation_id)::text"
            + " FROM retrieval_adr_index_coverage c";

    private final JdbcTemplate jdbc = new JdbcTemplate(new DriverManagerDataSource(
            POSTGRES.getJdbcUrl(), POSTGRES.getUsername(), POSTGRES.getPassword()));

    private record Scope(UUID projectId, UUID sourceId, UUID generationId) {}

    @Test
    void keepsEveryVectorAndActivatesOnlyCompleteCoverage() {
        migrate("113");
        Scope complete = scope("COMPLETE");
        Scope pending = scope("PENDING");
        Scope inProgress = scope("IN_PROGRESS");
        Scope incomplete = scope("INCOMPLETE");
        Scope absent = scope(null);
        // Reusable chunks of an older generation, without a coverage row of their own.
        UUID orphanGeneration = UUID.randomUUID();
        chunks(incomplete, orphanGeneration);
        projectWideDocument(complete.projectId());
        String chunks = jdbc.queryForObject(CHUNKS, String.class);
        String documents = jdbc.queryForObject(DOCUMENTS, String.class);
        String coverage = jdbc.queryForObject(COVERAGE, String.class);

        migrate("114");

        assertThat(jdbc.queryForObject(CHUNKS, String.class)).isEqualTo(chunks);
        assertThat(jdbc.queryForObject(DOCUMENTS, String.class)).isEqualTo(documents);
        assertThat(jdbc.queryForObject(COVERAGE, String.class)).isEqualTo(coverage);
        assertThat(jdbc.queryForList("SELECT DISTINCT corpus FROM retrieval_document_chunks", String.class))
                .containsExactly("ADR");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM retrieval_document_chunks WHERE generation_id = ?",
                Integer.class, orphanGeneration)).isEqualTo(2);

        assertThat(generation(complete)).isEqualTo("ADR ACTIVE COMPLETE");
        assertThat(generation(pending)).isEqualTo("ADR CANDIDATE PENDING");
        assertThat(generation(inProgress)).isEqualTo("ADR CANDIDATE IN_PROGRESS");
        assertThat(generation(incomplete)).isEqualTo("ADR CANDIDATE INCOMPLETE");
        assertThat(jdbc.queryForList("SELECT 1 FROM retrieval_corpus_generations WHERE project_id = ?",
                absent.projectId())).isEmpty();
        assertThat(jdbc.queryForObject("""
                SELECT bool_and(corpus_digest IS NULL AND target_revision = repeat('a', 40)
                                AND expected_chunks = 2 AND last_error IS NOT DISTINCT FROM 'kept')
                  FROM retrieval_corpus_generations
                """, Boolean.class)).isTrue();
    }

    @Test
    void databaseItselfProtectsRolesAndUniqueness() {
        migrate("114");
        Scope scope = scope(null);
        generation(scope, "ADR", "ACTIVE", "COMPLETE");
        generation(scope, "ADR", "CANDIDATE", "PENDING");
        generation(scope, "ADR", "SUPERSEDED", "INCOMPLETE");
        generation(scope, "ADR", "SUPERSEDED", "COMPLETE");
        generation(scope, "ENGINEERING_STORY", "ACTIVE", "COMPLETE");

        refused(() -> generation(scope, "ADR", "ACTIVE", "COMPLETE"));
        refused(() -> generation(scope, "ADR", "CANDIDATE", "PENDING"));
        refused(() -> generation(scope(null), "ADR", "ACTIVE", "INCOMPLETE"));
        refused(() -> generation(scope(null), "INSIGHT", "CANDIDATE", "PENDING"));

        // Two generations hold the same document; a project-wide document stays unique.
        UUID documentId = UUID.randomUUID();
        document(scope, UUID.randomUUID(), documentId);
        UUID generation = UUID.randomUUID();
        document(scope, generation, documentId);
        refused(() -> document(scope, generation, documentId));
        UUID insight = projectWideDocument(scope.projectId());
        refused(() -> projectWideDocument(scope.projectId(), insight));
    }

    private void migrate(String target) {
        Flyway.configure().cleanDisabled(false)
                .dataSource(POSTGRES.getJdbcUrl(), POSTGRES.getUsername(), POSTGRES.getPassword())
                .schemas("public").locations("classpath:db/migration").target(target).load().migrate();
    }

    @org.junit.jupiter.api.AfterEach
    void clean() {
        jdbc.execute("DROP SCHEMA public CASCADE");
        jdbc.execute("CREATE SCHEMA public");
    }

    private static void refused(Runnable write) {
        assertThatThrownBy(write::run).isInstanceOf(DataIntegrityViolationException.class);
    }

    private String generation(Scope scope) {
        return jdbc.queryForObject("""
                SELECT corpus || ' ' || role || ' ' || status FROM retrieval_corpus_generations
                 WHERE generation_id = ? AND project_id = ? AND source_repository_id = ?
                """, String.class, scope.generationId(), scope.projectId(), scope.sourceId());
    }

    private void generation(Scope scope, String corpus, String role, String status) {
        jdbc.update("""
                INSERT INTO retrieval_corpus_generations
                    (generation_id, project_id, source_repository_id, corpus, role, status,
                     target_revision, embedding_model)
                VALUES (gen_random_uuid(), ?, ?, ?, ?, ?, repeat('a', 40), 'm')
                """, scope.projectId(), scope.sourceId(), corpus, role, status);
    }

    private Scope scope(String coverageStatus) {
        Scope scope = new Scope(UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID());
        jdbc.update("""
                INSERT INTO projects (id, name, slug, description, status, created_at, updated_at)
                VALUES (?, ?, ?, '', 'ACTIVE', now(), now())
                """, scope.projectId(), "P " + scope.projectId(), "p-" + scope.projectId());
        jdbc.update("""
                INSERT INTO sources (id, project_id, type, name, repository_url, active, created_at, updated_at)
                VALUES (?, ?, 'GIT_REPOSITORY', 't', 'https://example.invalid/r.git', TRUE, now(), now())
                """, scope.sourceId(), scope.projectId());
        if (coverageStatus == null) return scope;
        jdbc.update("""
                INSERT INTO retrieval_adr_index_coverage
                    (project_id, source_repository_id, generation_id, target_revision, embedding_model,
                     vector_space_id, chunker_version, status, expected_chunks, started_at, last_error)
                VALUES (?, ?, ?, repeat('a', 40), 'm', 's', 'adr-markdown-v1', ?, 2, now(), 'kept')
                """, scope.projectId(), scope.sourceId(), scope.generationId(), coverageStatus);
        chunks(scope, scope.generationId());
        return scope;
    }

    private void chunks(Scope scope, UUID generationId) {
        UUID source = UUID.randomUUID();
        UUID document = document(scope, scope.generationId(), source);
        for (int ordinal : List.of(0, 1)) {
            jdbc.update("""
                    INSERT INTO retrieval_document_chunks
                        (document_id, project_id, source_repository_id, source_id, generation_id, chunker_version,
                         ordinal, start_byte, end_byte, chunk_hash, vector_space_id, embedding)
                    VALUES (?, ?, ?, ?, ?, 'adr-markdown-v1', ?, 0, 1, ?, 's', CAST(? AS vector))
                    """, document, scope.projectId(), scope.sourceId(), source, generationId, ordinal,
                    "h" + ordinal, VECTOR);
        }
    }

    private UUID document(Scope scope, UUID generationId, UUID sourceId) {
        return jdbc.queryForObject("""
                INSERT INTO retrieval_documents
                    (project_id, source_repository_id, index_generation_id, source_type, source_id, trust_tier,
                     status, title, content, content_hash, indexed_at, metadata)
                VALUES (?, ?, ?, 'ADR_DOCUMENT', ?, 'HUMAN_AUTHORED', 'CURRENT', 't', 'c', 'h', now(), '{}')
                RETURNING id
                """, UUID.class, scope.projectId(), scope.sourceId(), generationId, sourceId);
    }

    private UUID projectWideDocument(UUID projectId) {
        UUID sourceId = UUID.randomUUID();
        projectWideDocument(projectId, sourceId);
        return sourceId;
    }

    private void projectWideDocument(UUID projectId, UUID sourceId) {
        jdbc.update("""
                INSERT INTO retrieval_documents
                    (project_id, source_type, source_id, trust_tier, status, title, content, content_hash,
                     embedding, embedding_model, vector_space_id, indexed_at, metadata)
                VALUES (?, 'INSIGHT', ?, 'TRUSTED', 'CURRENT', 't', 'c', 'h', CAST(? AS vector), 'm', 's', now(), '{}')
                """, projectId, sourceId, VECTOR);
    }
}
