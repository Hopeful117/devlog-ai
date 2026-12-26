package com.hopeful117.devlogai.retrieval;

import com.hopeful117.devlogai.projectfreshness.RepositoryRevisionIngestedEvent;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.job.CorpusIndexingQueueWorker;
import com.hopeful117.devlogai.retrieval.job.AdrRepositoryBackfillJob;
import com.hopeful117.devlogai.retrieval.job.RetrievalDocumentBackfillJob;
import com.hopeful117.devlogai.retrieval.job.RetrievalIndexingQueueProcessor;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.retrieval.service.RepositoryDocumentInventory;
import com.hopeful117.devlogai.retrieval.service.IndexingResult;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.nio.file.Path;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.CopyOnWriteArrayList;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.when;

/**
 * Story 0312 AC-12, Story 0313 AC-9: with every retrieval flag enabled except story-indexing, no production path schedules or
 * sends a repository Story document. Nothing of the production configuration is replaced here.
 */
@SpringBootTest(properties = {
        "devlog.retrieval.embedding.space.provider=legacy",
        "devlog.retrieval.embedding.space.resolved-model=text-embedding-3-small",
        "devlog.retrieval.embedding.space.profile=default-v1",
        "devlog.retrieval.backfill.enabled=true",
        "devlog.retrieval.lexical-fulltext.enabled=true",
        "devlog.retrieval.semantic.enabled=true",
        "devlog.retrieval.adr-indexing.enabled=true",
        "devlog.retrieval.adr-indexing.backfill.enabled=true",
        "devlog.retrieval.adr-indexing.admin-trigger-enabled=true",
        "devlog.retrieval.adr-semantic.enabled=true",
        "devlog.retrieval.story-lexical.enabled=true",
        "devlog.retrieval.story-semantic.enabled=true",
        "devlog.retrieval.queue.initial-delay-ms=3600000"
})
@Testcontainers
class StoryCorpusNeverSentPostgresIntegrationTest {

    private static final String MARKER = "storyfilemarker";

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    @TempDir
    static Path workspace;

    @DynamicPropertySource
    static void workspaceRoot(DynamicPropertyRegistry registry) {
        registry.add("collection.workspace-root", workspace::toString);
    }

    @Autowired private ApplicationEventPublisher events;
    @Autowired private PlatformTransactionManager transactions;
    @Autowired private AdrRepositoryBackfillJob adrBackfill;
    @Autowired private RetrievalDocumentBackfillJob projectBackfill;
    @Autowired private RetrievalIndexingQueueProcessor queue;
    @Autowired private RetrievalIndexingQueueRepository queueRepository;
    @Autowired private CorpusIndexingRunService runService;
    @Autowired private CorpusIndexingQueueWorker worker;
    @Autowired private JdbcTemplate jdbc;
    @MockitoBean private EmbeddingClient embeddingClient;

    @Test
    void storyDocumentsAreNeitherScheduledNorSent() {
        List<String> sent = new CopyOnWriteArrayList<>();
        when(embeddingClient.embed(anyList(), anyString(), any())).thenAnswer(call -> {
            sent.addAll(call.getArgument(0));
            return Optional.of(new EmbeddingResponse(List.of(new float[1536]), "text-embedding-3-small", 1536));
        });
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Path repository = RetrievalTestCorpus.repository(workspace, sourceId);
        String path = "docs/stories/0001-item/story.md";
        RetrievalTestCorpus.write(repository, "docs/decisions/ADR-001.md", "# ADR-001 One\n\ndecision\n");
        RetrievalTestCorpus.write(repository, path, "# Story 0001 " + MARKER + "\n");
        String revision = RetrievalTestCorpus.commit(repository);
        insertScope(projectId, sourceId, revision);

        new TransactionTemplate(transactions).executeWithoutResult(status ->
                events.publishEvent(new RepositoryRevisionIngestedEvent(projectId, sourceId, revision)));
        adrBackfill.enqueueExistingSynchronizedRepositories();
        projectBackfill.runBackfill();
        for (int run = 0; run < 10; run++) queue.process();

        assertThat(sent).isNotEmpty().noneMatch(text -> text.contains(MARKER));
        assertThat(jdbc.queryForList("SELECT DISTINCT corpus FROM retrieval_corpus_generations", String.class))
                .containsExactly("ADR");
        assertThat(jdbc.queryForObject("""
                SELECT count(*) FROM retrieval_indexing_queue WHERE source_type IN ('STORY_INVENTORY', 'STORY_DOCUMENT')
                """, Integer.class)).isZero();
        assertThat(runService.schedule(DocumentCorpus.ENGINEERING_STORY, projectId, sourceId, revision, true)).isNull();

        // Even a forged job is neither selected by the queue nor accepted by the indexer.
        var forged = queueRepository.save(RetrievalIndexingQueueEntry.builder()
                .projectId(projectId).sourceRepositoryId(sourceId).sourceType("STORY_DOCUMENT")
                .sourceId(RepositoryDocumentInventory.canonicalSourceId(projectId, sourceId, path))
                .sourcePath(path)
                .contentHash(com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker
                        .sha256("# Story 0001 " + MARKER + "\n"))
                .targetRevision(revision).generationId(UUID.randomUUID())
                .queuedAt(java.time.Instant.now()).status("PENDING").build());
        queue.process();
        assertThat(queueRepository.findById(forged.getId()).orElseThrow().getStatus()).isEqualTo("PENDING");
        assertThat(worker.processDocument(forged)).isEqualTo(IndexingResult.DISABLED);
        assertThat(sent).noneMatch(text -> text.contains(MARKER));
    }

    private void insertScope(UUID projectId, UUID sourceId, String revision) {
        jdbc.update("""
                INSERT INTO projects (id, name, slug, description, status, created_at, updated_at)
                VALUES (?, 'Flags', 'flags', '', 'ACTIVE', now(), now())
                """, projectId);
        jdbc.update("""
                INSERT INTO sources (id, project_id, type, name, repository_url, active, created_at, updated_at)
                VALUES (?, ?, 'GIT_REPOSITORY', 'flags', 'https://example.invalid/repo.git', TRUE, now(), now())
                """, sourceId, projectId);
        jdbc.update("""
                INSERT INTO project_source_freshness
                    (id, project_id, source_id, status, guidance, requested_revision,
                     current_revision, checked_at, ingested_revision)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main', ?, now(), ?)
                """, UUID.randomUUID(), projectId, sourceId, revision, revision);
    }
}
