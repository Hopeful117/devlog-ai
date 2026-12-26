package com.hopeful117.devlogai.retrieval.chunking;

import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaSuspendedException;
import com.hopeful117.devlogai.retrieval.service.RepositoryDocumentInventory;
import com.hopeful117.devlogai.retrieval.service.IndexingResult;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.time.Instant;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.argThat;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.clearInvocations;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/** Story 0269 AC4–AC6: one text per call, resume and cross-generation reuse. */
@SpringBootTest(properties = {
        "devlog.retrieval.embedding.space.provider=legacy",
        "devlog.retrieval.embedding.space.resolved-model=text-embedding-3-small",
        "devlog.retrieval.embedding.space.profile=default-v1"
})
@Testcontainers
class ChunkedDocumentIndexingPostgresIntegrationTest {

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    private static final String MODEL = "text-embedding-3-small";
    private static final String SPACE = "vs1:legacy:text-embedding-3-small:1536:cosine:default-v1";
    private static final String PATH = "docs/decisions/ADR-500.md";

    @Autowired private ChunkedDocumentIndexingService service;
    @Autowired private JdbcTemplate jdbc;
    @MockitoBean private EmbeddingClient embeddingClient;

    private static final Optional<EmbeddingResponse> OK =
            Optional.of(new EmbeddingResponse(List.of(new float[1536]), MODEL, 1536));

    /** Three sections that cannot share a chunk: three chunks. */
    private static String adr(String secondSection) {
        return "# ADR-500 Chunked\n\n## One\n\n" + "a".repeat(3000) + "\n\n## Two\n\n" + secondSection
                + "\n\n## Three\n\n" + "c".repeat(3000) + "\n";
    }

    private record Scope(UUID projectId, UUID repositoryId, UUID sourceId, String revision) {}

    private Scope scope() {
        UUID projectId = UUID.randomUUID();
        OffsetDateTime now = OffsetDateTime.now();
        jdbc.update("""
                INSERT INTO projects (id, name, slug, description, status, created_at, updated_at)
                VALUES (?, ?, ?, '', 'ACTIVE', ?, ?)
                """, projectId, "Chunk " + projectId, "chunk-" + projectId, now, now);
        UUID repositoryId = UUID.randomUUID();
        jdbc.update("""
                INSERT INTO sources (id, project_id, type, name, repository_url, active, created_at, updated_at)
                VALUES (?, ?, 'GIT_REPOSITORY', 'test', 'https://example.invalid/repo.git', TRUE, now(), now())
                """, repositoryId, projectId);
        String revision = "e".repeat(40);
        jdbc.update("""
                INSERT INTO project_source_freshness
                    (id, project_id, source_id, status, guidance, requested_revision,
                     current_revision, checked_at, ingested_revision)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main', ?, now(), ?)
                """, UUID.randomUUID(), projectId, repositoryId, revision, revision);
        return new Scope(projectId, repositoryId,
                RepositoryDocumentInventory.canonicalSourceId(projectId, repositoryId, PATH), revision);
    }

    private UUID startGeneration(Scope scope) {
        UUID generation = UUID.randomUUID();
        jdbc.update("""
                UPDATE retrieval_corpus_generations SET role = 'SUPERSEDED'
                 WHERE project_id = ? AND source_repository_id = ? AND role = 'CANDIDATE'
                """, scope.projectId(), scope.repositoryId());
        jdbc.update("""
                INSERT INTO retrieval_corpus_generations
                    (corpus, role, project_id, source_repository_id, generation_id, target_revision,
                     embedding_model, vector_space_id, chunker_version, status, started_at)
                VALUES ('ADR', 'CANDIDATE', ?, ?, ?, ?, ?, ?, ?, 'IN_PROGRESS', now())
                """, scope.projectId(), scope.repositoryId(), generation, scope.revision(), MODEL, SPACE,
                AdrMarkdownChunker.VERSION);
        return generation;
    }

    private IndexingResult index(Scope scope, UUID generation, String content) {
        var job = RetrievalIndexingQueueEntry.builder()
                .projectId(scope.projectId()).sourceRepositoryId(scope.repositoryId())
                .sourceType("ADR_DOCUMENT").sourceId(scope.sourceId()).sourcePath(PATH)
                .targetRevision(scope.revision()).generationId(generation)
                .contentHash(AdrMarkdownChunker.sha256(content)).queuedAt(Instant.now()).status("PROCESSING")
                .build();
        var file = new RepositoryDocumentInventory.DocumentFile(PATH, "500", job.getContentHash(), scope.sourceId());
        return service.index(job, new RepositoryDocumentInventory.DocumentFileContent(file, content));
    }

    private int chunks(UUID generation) {
        return jdbc.queryForObject("SELECT count(*) FROM retrieval_document_chunks WHERE generation_id = ?",
                Integer.class, generation);
    }

    @Test
    void embedsEachChunkInItsOwnDocumentCall() {
        Scope scope = scope();
        UUID generation = startGeneration(scope);
        when(embeddingClient.embed(anyList(), anyString(), any())).thenReturn(OK);
        String content = adr("b".repeat(3000));
        int expected = AdrMarkdownChunker.chunk("500", content).size();

        assertThat(index(scope, generation, content)).isEqualTo(IndexingResult.INDEXED);

        assertThat(expected).isEqualTo(3);
        verify(embeddingClient, times(expected)).embed(
                argThat(texts -> texts.size() == 1), eq(MODEL), eq(EmbeddingRole.DOCUMENT));
        assertThat(chunks(generation)).isEqualTo(expected);
        assertThat(jdbc.queryForObject("""
                SELECT count(*) FROM retrieval_documents
                 WHERE source_id = ? AND source_type = 'ADR_DOCUMENT' AND embedding IS NULL
                """, Integer.class, scope.sourceId())).isEqualTo(1);
    }

    @Test
    void retryAfterPartialFailureEmbedsOnlyMissingChunks() {
        Scope scope = scope();
        UUID generation = startGeneration(scope);
        when(embeddingClient.embed(anyList(), anyString(), any())).thenReturn(OK, Optional.empty());
        String content = adr("b".repeat(3000));

        assertThat(index(scope, generation, content)).isEqualTo(IndexingResult.EMBEDDING_FAILED);
        assertThat(chunks(generation)).isEqualTo(1);

        clearInvocations(embeddingClient);
        when(embeddingClient.embed(anyList(), anyString(), any())).thenReturn(OK);
        assertThat(index(scope, generation, content)).isEqualTo(IndexingResult.INDEXED);

        verify(embeddingClient, times(2)).embed(anyList(), anyString(), any());
        assertThat(chunks(generation)).isEqualTo(3);
    }

    @Test
    void newGenerationReusesUnchangedChunksWithoutProviderCalls() {
        Scope scope = scope();
        when(embeddingClient.embed(anyList(), anyString(), any())).thenReturn(OK);
        String content = adr("b".repeat(3000));
        index(scope, startGeneration(scope), content);

        clearInvocations(embeddingClient);
        UUID unchanged = startGeneration(scope);
        assertThat(index(scope, unchanged, content)).isEqualTo(IndexingResult.INDEXED);
        verify(embeddingClient, never()).embed(anyList(), anyString(), any());
        assertThat(chunks(unchanged)).isEqualTo(3);

        UUID oneEdited = startGeneration(scope);
        assertThat(index(scope, oneEdited, adr("B".repeat(3100)))).isEqualTo(IndexingResult.INDEXED);
        verify(embeddingClient, times(1)).embed(anyList(), anyString(), any());
        assertThat(chunks(oneEdited)).isEqualTo(3);
    }

    @Test
    void staleGenerationWritesNothingAndCallsNoProvider() {
        Scope scope = scope();
        startGeneration(scope);

        assertThat(index(scope, UUID.randomUUID(), adr("b"))).isEqualTo(IndexingResult.STALE);
        verify(embeddingClient, never()).embed(anyList(), anyString(), any());
    }

    @Test
    void quotaSuspensionPropagatesAndKeepsCompletedChunks() {
        Scope scope = scope();
        UUID generation = startGeneration(scope);
        when(embeddingClient.embed(anyList(), anyString(), any()))
                .thenReturn(OK)
                .thenThrow(new EmbeddingQuotaSuspendedException("legacy", "default"));

        assertThatThrownBy(() -> index(scope, generation, adr("b".repeat(3000))))
                .isInstanceOf(EmbeddingQuotaSuspendedException.class);
        assertThat(chunks(generation)).isEqualTo(1);
    }
}
