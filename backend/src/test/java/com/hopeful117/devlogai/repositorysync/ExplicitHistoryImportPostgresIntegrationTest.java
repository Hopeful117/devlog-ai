package com.hopeful117.devlogai.repositorysync;

import com.hopeful117.devlogai.history.service.ProjectHistoryService;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.repositoryobservation.ScheduledRepositoryChangeDetector;
import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.source.entity.GitProvider;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.context.ApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.context.bean.override.mockito.MockitoSpyBean;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.Callable;
import java.util.concurrent.Executors;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.doReturn;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.reset;
import static org.mockito.Mockito.verifyNoInteractions;

/** Story 0318: real Git repositories and PostgreSQL, with the repository detector disabled. */
@SpringBootTest(properties = {
        "devlog.repository-observation.enabled=false",
        "devlog.repository-sync.initial-delay=3600s",
        "devlog.retrieval.embedding.space.provider=openai",
        "devlog.retrieval.embedding.space.resolved-model=text-embedding-3-small",
        "devlog.retrieval.embedding.space.profile=default-v1",
        "devlog.retrieval.adr-indexing.enabled=true",
        "devlog.retrieval.queue.initial-delay-ms=3600000"
})
@Testcontainers
class ExplicitHistoryImportPostgresIntegrationTest {

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");
    @TempDir
    static Path workspaces;
    @TempDir
    Path origin;

    @DynamicPropertySource
    static void workspaceRoot(DynamicPropertyRegistry registry) {
        registry.add("collection.workspace-root", () -> workspaces.toString());
    }

    @Autowired private ExplicitHistoryImportService imports;
    @Autowired private RepositoryCheckpointService checkpoints;
    @Autowired private ProjectHistoryService history;
    @Autowired private RepositorySyncJobExecutor syncJobs;
    @Autowired private RepositorySyncJobRepository jobs;
    @MockitoSpyBean private CorpusIndexingRunService indexing;
    @MockitoSpyBean private ProjectFreshnessService freshness;
    @MockitoBean private EmbeddingClient embeddings;
    @Autowired private ProjectRepository projects;
    @Autowired private SourceRepository sources;
    @Autowired private JdbcTemplate jdbc;
    @Autowired private ApplicationContext context;

    private Source source;
    private String first;

    @BeforeEach
    void createSource() throws Exception {
        git("init", "-q", "-b", "main");
        first = commit("first");
        String unique = "explicit-" + UUID.randomUUID();
        Project project = projects.save(Project.builder().name(unique).slug(unique)
                .status(ProjectStatus.ACTIVE).build());
        source = sources.save(Source.builder().project(project).type(SourceType.GIT_REPOSITORY).name("Origin")
                .repositoryUrl(origin.toUri().toString()).defaultBranch("main")
                .provider(GitProvider.GENERIC_GIT).active(true).build());
    }

    @AfterEach
    void noProviderCallAndNoAiWork() {
        verifyNoInteractions(embeddings);
        assertThat(jdbc.queryForObject("select count(*) from ai_tasks", Integer.class)).isZero();
        assertThat(jdbc.queryForObject("select count(*) from analyses", Integer.class)).isZero();
    }

    @Test
    void importAdvancesANewThenAnExistingProjectWithoutTheDetector() throws Exception {
        assertThat(context.getBeanNamesForType(ScheduledRepositoryChangeDetector.class)).isEmpty();

        assertThat(importDefault()).isEqualTo(CheckpointOutcome.ADVANCED);
        assertCheckpoint(first, first);
        assertThat(importDefault()).isEqualTo(CheckpointOutcome.UNCHANGED);

        String second = commit("second");
        assertThat(importDefault()).isEqualTo(CheckpointOutcome.ADVANCED);
        assertCheckpoint(second, second);
    }

    @Test
    void importSchedulesOneAdrGenerationPerRevision() {
        importDefault();
        importDefault();

        assertThat(jdbc.queryForList("select target_revision from retrieval_corpus_generations "
                + "where source_repository_id = ? and corpus = 'ADR'", String.class, source.getId()))
                .containsExactly(first);
    }

    @Test
    void namedRevisionChangesNeitherCheckpointNorIndex() throws Exception {
        assertThat(imports.importHistory(source.getId(), "main").checkpoint())
                .isEqualTo(CheckpointOutcome.NOT_APPLICABLE);
        assertThat(checkpointRows()).isZero();
        assertThat(generations()).isZero();

        importDefault();
        String second = commit("second");
        assertThat(imports.importHistory(source.getId(), second).checkpoint())
                .isEqualTo(CheckpointOutcome.NOT_APPLICABLE);
        assertCheckpoint(first, first);
        assertThat(generations()).isEqualTo(1);
    }

    @Test
    void olderImportThatFinishesLateDoesNotMoveTheCheckpointBack() throws Exception {
        history.importHistory(source.getId(), null);
        String second = commit("second");
        assertThat(importDefault()).isEqualTo(CheckpointOutcome.ADVANCED);

        assertThat(checkpoints.observeAndAdvance(projectId(), source.getId(), first))
                .isEqualTo(CheckpointOutcome.UNCHANGED);
        assertCheckpoint(second, second);
    }

    @Test
    void overlappingImportsEndAtTheNewestRevision() throws Exception {
        importDefault();
        String second = commit("second");
        try (var executor = Executors.newVirtualThreadPerTaskExecutor()) {
            Callable<CheckpointOutcome> call = this::importDefault;
            var results = executor.invokeAll(List.of(call, call, call));
            List<CheckpointOutcome> outcomes = new ArrayList<>();
            for (var result : results) outcomes.add(result.get());
            assertThat(outcomes).containsExactlyInAnyOrder(
                    CheckpointOutcome.ADVANCED, CheckpointOutcome.UNCHANGED, CheckpointOutcome.UNCHANGED);
        }
        assertCheckpoint(second, second);
    }

    @Test
    void syncJobOvertakenByAnImportCompletesWithoutMovingTheCheckpointBack() throws Exception {
        importDefault();
        String second = commit("second");
        RepositorySyncJob job = jobs.save(RepositorySyncJob.builder().project(source.getProject()).source(source)
                .fromRevision(first).toRevision(second)
                .reason(RepositorySyncJob.SyncReason.REPOSITORY_CHANGE_DETECTED)
                .status(RepositorySyncJob.SyncStatus.PENDING).attempt(0).build());
        String third = commit("third");
        importDefault();

        syncJobs.executePendingJobs();

        assertThat(jobs.findById(job.getId()).orElseThrow().getStatus())
                .isEqualTo(RepositorySyncJob.SyncStatus.COMPLETED);
        assertCheckpoint(third, third);
    }

    @Test
    void mergedBranchCountsAsAnAdvance() throws Exception {
        importDefault();
        git("checkout", "-q", "-b", "feature");
        commit("feature");
        git("checkout", "-q", "main");
        commit("mainline");
        git("-c", "user.name=Author", "-c", "user.email=author@example.test", "-c", "commit.gpgsign=false",
                "merge", "-q", "--no-ff", "-X", "ours", "-m", "merge", "feature");

        assertThat(importDefault()).isEqualTo(CheckpointOutcome.ADVANCED);
        assertThat(importDefault()).isEqualTo(CheckpointOutcome.UNCHANGED);
    }

    @Test
    void rewrittenHistoryStoresTheCommitsAndKeepsTheCheckpoint() throws Exception {
        commit("second");
        importDefault();
        String before = git("rev-parse", "HEAD");
        git("reset", "-q", "--hard", first);
        String rewritten = commit("rewritten");

        assertThat(importDefault()).isEqualTo(CheckpointOutcome.DIVERGED);
        assertCheckpoint(rewritten, before);
        assertThat(storedCommits()).isEqualTo(3);
        assertThat(generations()).isEqualTo(1);
    }

    @Test
    void failedCheckpointKeepsTheCommitsAndANewImportRepairsIt() {
        doThrow(new IllegalStateException("unavailable")).when(freshness).recordIngestedRevision(any(), any(), any());
        assertThat(importDefault()).isEqualTo(CheckpointOutcome.FAILED);
        assertThat(storedCommits()).isEqualTo(1);
        assertThat(checkpointRows()).as("the observation is rolled back with it").isZero();

        reset(freshness);
        assertThat(importDefault()).isEqualTo(CheckpointOutcome.ADVANCED);
        assertCheckpoint(first, first);
    }

    @Test
    void explicitStartReplacesOnlyAFailedIndex() {
        importDefault();
        UUID pending = scheduleAdr(true);
        assertThat(generations()).as("a pending index is returned as it is").isEqualTo(1);

        jdbc.update("update retrieval_corpus_generations set status = 'INCOMPLETE' where generation_id = ?", pending);
        assertThat(scheduleAdr(false)).as("an automatic update does not retry").isEqualTo(pending);
        UUID retried = scheduleAdr(true);
        assertThat(retried).isNotEqualTo(pending);
        assertThat(scheduleAdr(true)).as("a repeated start creates no second run").isEqualTo(retried);
    }

    @Test
    void activeIndexStaysInServiceWhileTheNextOneIsBuilt() throws Exception {
        importDefault();
        UUID active = scheduleAdr(true);
        jdbc.update("update retrieval_corpus_generations set status = 'COMPLETE', role = 'ACTIVE', "
                + "completed_at = now() where generation_id = ?", active);
        String second = commit("second");
        importDefault();

        assertThat(jdbc.queryForMap("select generation_id, status from retrieval_corpus_generations "
                + "where source_repository_id = ? and role = 'ACTIVE'", source.getId()))
                .containsEntry("generation_id", active).containsEntry("status", "COMPLETE");
        assertThat(jdbc.queryForObject("select target_revision from retrieval_corpus_generations "
                + "where source_repository_id = ? and role = 'CANDIDATE'", String.class, source.getId()))
                .isEqualTo(second);
    }

    @Test
    void disabledAdrIndexingAdvancesTheCheckpointAndSchedulesNothing() {
        doReturn(false).when(indexing).indexable(any());

        assertThat(importDefault()).isEqualTo(CheckpointOutcome.ADVANCED);
        assertThat(generations()).isZero();
    }

    private CheckpointOutcome importDefault() {
        return imports.importHistory(source.getId(), null).checkpoint();
    }

    private UUID scheduleAdr(boolean retryFailed) {
        return indexing.schedule(projectId(), source.getId(), first, retryFailed);
    }

    private UUID projectId() {
        return source.getProject().getId();
    }

    private void assertCheckpoint(String observed, String ingested) {
        assertThat(jdbc.queryForMap("select current_revision, ingested_revision from project_source_freshness "
                + "where source_id = ?", source.getId()))
                .containsEntry("current_revision", observed)
                .containsEntry("ingested_revision", ingested);
    }

    private int checkpointRows() {
        return count("project_source_freshness where source_id = ?");
    }

    private int generations() {
        return count("retrieval_corpus_generations where source_repository_id = ?");
    }

    private int storedCommits() {
        return count("project_commits where source_id = ?");
    }

    private int count(String from) {
        return jdbc.queryForObject("select count(*) from " + from, Integer.class, source.getId());
    }

    private String commit(String title) throws Exception {
        Path adr = origin.resolve("docs/decisions/ADR-001.md");
        Files.createDirectories(adr.getParent());
        Files.writeString(adr, "# ADR-001 - " + title + "\n\n## Status\n\nAccepted\n");
        git("add", ".");
        git("-c", "user.name=Author", "-c", "user.email=author@example.test", "-c", "commit.gpgsign=false",
                "commit", "-q", "-m", title);
        return git("rev-parse", "HEAD");
    }

    private String git(String... arguments) throws Exception {
        var command = new ArrayList<>(List.of("git"));
        command.addAll(List.of(arguments));
        Process process = new ProcessBuilder(command).directory(origin.toFile()).redirectErrorStream(true).start();
        String output = new String(process.getInputStream().readAllBytes()).strip();
        assertThat(process.waitFor()).as(output).isZero();
        return output;
    }
}
