package com.hopeful117.devlogai.history.service;

import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.history.dto.HistoryImportResult;
import com.hopeful117.devlogai.history.provider.GitHistoryProvider;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import com.hopeful117.devlogai.source.entity.GitProvider;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.story.service.StoryCatalogSynchronizationService;
import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoSpyBean;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.doAnswer;

/**
 * Overlaps real import transactions. The first import keeps its transaction open until PostgreSQL
 * reports that the second one waits for a lock, so every overlap is observed rather than timed.
 */
@SpringBootTest
@Testcontainers
class ConcurrentHistoryImportPostgresIntegrationTest {
    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");
    @TempDir
    static Path workspaces;
    @TempDir
    Path repositories;

    @DynamicPropertySource
    static void workspaceRoot(DynamicPropertyRegistry registry) {
        registry.add("collection.workspace-root", () -> workspaces.toString());
    }

    @Autowired private ProjectHistoryService history;
    @Autowired private StoryCatalogSynchronizationService catalog;
    @Autowired private WorkspaceManager workspaceManager;
    @MockitoSpyBean private GitHistoryProvider historyProvider;
    @Autowired private ProjectRepository projects;
    @Autowired private SourceRepository sources;
    @Autowired private TransactionTemplate transactions;
    @Autowired private EntityManager entityManager;
    @Autowired private JdbcTemplate jdbc;

    private final ExecutorService executor = Executors.newVirtualThreadPerTaskExecutor();
    private final List<CountDownLatch> latches = new ArrayList<>();
    private Path repository;
    private String first;
    private String second;
    private Source source;

    @BeforeEach
    void createRepository() throws Exception {
        repository = repositories.resolve("origin");
        first = commitStory(repository, "First title", "Author");
        second = commitStory(repository, "Second title", "Author");
        source = source(project(), repository);
    }

    @AfterEach
    void stop() {
        latches.forEach(CountDownLatch::countDown);
        executor.shutdownNow();
    }

    @ParameterizedTest
    @ValueSource(booleans = {true, false})
    void overlappingImportsOfOneSourceBothSucceedWithoutDuplicates(boolean secondUsesPublicEntryPoint)
            throws Exception {
        var synchronizedWorkspace = workspaceManager.synchronize(source, null);
        OpenImport open = open(() -> history.importHistory(source.getId(), null), false);
        Future<HistoryImportResult> waiting = executor.submit(() -> secondUsesPublicEntryPoint
                ? history.importHistory(source.getId(), null)
                : history.importHistory(source, synchronizedWorkspace));
        awaitBlockedOrDone(waiting);

        HistoryImportResult winner = open.finish();
        HistoryImportResult loser = waiting.get(30, TimeUnit.SECONDS);

        assertThat(winner).isEqualTo(new HistoryImportResult(source.getId(), second, 2, 2, 0));
        assertThat(loser).isEqualTo(new HistoryImportResult(source.getId(), second, 2, 0, 2));
        assertStored(source, 2, 1, 2);
        assertThat(storyTitles(source)).containsExactly("Story 0001 - Second title");
    }

    @Test
    void overlappingImportsKeepTheirRequestedRevisions() throws Exception {
        OpenImport open = open(() -> history.importHistory(source.getId(), first), false);
        Future<HistoryImportResult> waiting = executor.submit(() -> history.importHistory(source.getId(), second));
        awaitBlockedOrDone(waiting);
        assertThat(waiting.isDone()).as("the second import waits before moving the checkout").isFalse();
        assertThat(Files.readString(workspaces.resolve(source.getId() + "/.git/HEAD")).strip()).isEqualTo(first);

        assertThat(open.finish()).isEqualTo(new HistoryImportResult(source.getId(), first, 1, 1, 0));
        assertThat(waiting.get(30, TimeUnit.SECONDS))
                .isEqualTo(new HistoryImportResult(source.getId(), second, 2, 1, 1));
        assertStored(source, 2, 1, 2);
        assertThat(storyTitles(source)).containsExactly("Story 0001 - Second title");
    }

    @Test
    void rolledBackImportReleasesTheNextOneWhichImportsEverything() throws Exception {
        OpenImport open = open(() -> history.importHistory(source.getId(), null), true);
        Future<HistoryImportResult> waiting = executor.submit(() -> history.importHistory(source.getId(), null));
        awaitBlockedOrDone(waiting);
        open.finish();

        assertThat(waiting.get(30, TimeUnit.SECONDS))
                .isEqualTo(new HistoryImportResult(source.getId(), second, 2, 2, 0));
        assertStored(source, 2, 1, 2);
    }

    @Test
    void twoSourcesOfOneProjectShareTheStoryCatalogWithoutCollision() throws Exception {
        Path otherRepository = repositories.resolve("other");
        String other = commitStory(otherRepository, "Other source title", "Author");
        Source otherSource = source(source.getProject(), otherRepository);
        OpenImport open = open(() -> history.importHistory(source.getId(), null), false);
        Future<HistoryImportResult> waiting =
                executor.submit(() -> history.importHistory(otherSource.getId(), null));
        awaitBlockedOrDone(waiting);
        open.finish();

        assertThat(waiting.get(30, TimeUnit.SECONDS))
                .isEqualTo(new HistoryImportResult(otherSource.getId(), other, 1, 1, 0));
        assertStored(source, 2, 1, 2);
        assertStored(otherSource, 1, 0, 1);
        assertThat(storyTitles(source)).containsExactly("Story 0001 - Other source title");
    }

    @Test
    void anotherProjectIsNotBlocked() throws Exception {
        Source independent = source(project(), repository);
        OpenImport open = open(() -> history.importHistory(source.getId(), null), false);

        HistoryImportResult result = executor.submit(() -> history.importHistory(independent.getId(), null))
                .get(30, TimeUnit.SECONDS);

        assertThat(result.importedCommits()).isEqualTo(2);
        assertThat(open.isOpen()).as("the first transaction is still open").isTrue();
        open.finish();
    }

    @Test
    void importReadsTheCatalogOfItsOwnRevisionAfterTheCheckoutMoved() {
        var prepared = workspaceManager.synchronize(source, first);
        workspaceManager.synchronize(source, second);

        assertThat(history.importHistory(source, prepared))
                .isEqualTo(new HistoryImportResult(source.getId(), first, 1, 1, 0));
        assertThat(storyTitles(source)).containsExactly("Story 0001 - First title");
    }

    @Test
    void checkoutMovedWhileHistoryIsReadDoesNotFailTheImport() {
        doAnswer(invocation -> {
            Object commits = invocation.callRealMethod();
            workspaceManager.synchronize(source, second);
            return commits;
        }).when(historyProvider).readHistory(any(), any());

        assertThat(history.importHistory(source.getId(), first))
                .isEqualTo(new HistoryImportResult(source.getId(), first, 1, 1, 0));
        assertThat(storyTitles(source)).containsExactly("Story 0001 - First title");
    }

    @Test
    void catalogSynchronizationRefusesACheckoutOfAnotherRevision() {
        var prepared = workspaceManager.synchronize(source, first);
        workspaceManager.synchronize(source, second);

        assertThatThrownBy(() -> catalog.synchronize(source.getProject(), prepared))
                .isInstanceOf(ConflictException.class);
        assertThat(storyTitles(source)).isEmpty();
    }

    @Test
    void unrelatedIntegrityErrorIsNotHiddenAndReleasesTheSource() throws Exception {
        commitStory(repository, "Third title", "A".repeat(300));

        assertThatThrownBy(() -> history.importHistory(source.getId(), null))
                .isInstanceOf(DataIntegrityViolationException.class);
        assertStored(source, 0, 0, 0);

        assertThat(executor.submit(() -> history.importHistory(source.getId(), second))
                .get(30, TimeUnit.SECONDS).importedCommits()).isEqualTo(2);
    }

    /** Runs an import, flushes it, and keeps its transaction open until {@link OpenImport#finish()}. */
    private OpenImport open(Callable<HistoryImportResult> call, boolean rollback) throws Exception {
        CountDownLatch written = new CountDownLatch(1);
        CountDownLatch release = new CountDownLatch(1);
        latches.add(release);
        Future<HistoryImportResult> result = executor.submit(() -> transactions.execute(status -> {
            try {
                HistoryImportResult imported = call.call();
                entityManager.flush();
                written.countDown();
                if (!release.await(60, TimeUnit.SECONDS)) throw new IllegalStateException("not released");
                if (rollback) status.setRollbackOnly();
                return imported;
            } catch (RuntimeException failure) {
                throw failure;
            } catch (Exception failure) {
                throw new IllegalStateException(failure);
            }
        }));
        while (!written.await(20, TimeUnit.MILLISECONDS)) {
            if (result.isDone()) result.get();
        }
        return new OpenImport(result, release);
    }

    private void awaitBlockedOrDone(Future<?> waiting) throws Exception {
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(30);
        while (!waiting.isDone()) {
            Integer blocked = jdbc.queryForObject("select count(*) from pg_stat_activity "
                    + "where datname = current_database() and wait_event_type = 'Lock'", Integer.class);
            if (blocked != null && blocked > 0) return;
            assertThat(System.nanoTime()).as("second import neither waited nor finished").isLessThan(deadline);
            Thread.sleep(10);
        }
    }

    private void assertStored(Source owner, int commits, int parents, int files) {
        assertThat(count("select count(*) from project_commits where source_id = ?", owner)).isEqualTo(commits);
        assertThat(count("select count(*) from commit_parents p join project_commits c "
                + "on c.id = p.project_commit_id where c.source_id = ?", owner)).isEqualTo(parents);
        assertThat(count("select count(*) from commit_changed_files f join project_commits c "
                + "on c.id = f.project_commit_id where c.source_id = ?", owner)).isEqualTo(files);
    }

    private int count(String sql, Source owner) {
        return jdbc.queryForObject(sql, Integer.class, owner.getId());
    }

    private List<String> storyTitles(Source owner) {
        return jdbc.queryForList("select title from engineering_stories where project_id = ?",
                String.class, owner.getProject().getId());
    }

    private Project project() {
        String unique = "import-" + UUID.randomUUID();
        return projects.save(Project.builder().name(unique).slug(unique).status(ProjectStatus.ACTIVE).build());
    }

    private Source source(Project project, Path origin) {
        return sources.save(Source.builder().project(project).type(SourceType.GIT_REPOSITORY).name("Origin")
                .repositoryUrl(origin.toUri().toString()).defaultBranch("main").provider(GitProvider.GENERIC_GIT)
                .active(true).build());
    }

    private static String commitStory(Path directory, String title, String author) throws Exception {
        if (!Files.exists(directory)) {
            Files.createDirectories(directory);
            git(directory, "init", "-q", "-b", "main");
        }
        Path story = directory.resolve("docs/stories/0001-example/story.md");
        Files.createDirectories(story.getParent());
        Files.writeString(story, "# Story 0001 - " + title + "\n");
        git(directory, "add", ".");
        git(directory, "-c", "user.name=" + author, "-c", "user.email=author@example.test",
                "-c", "commit.gpgsign=false", "commit", "-q", "-m", title);
        return git(directory, "rev-parse", "HEAD");
    }

    private static String git(Path directory, String... arguments) throws Exception {
        var command = new ArrayList<>(List.of("git"));
        command.addAll(List.of(arguments));
        Process process = new ProcessBuilder(command).directory(directory.toFile()).redirectErrorStream(true).start();
        String output = new String(process.getInputStream().readAllBytes()).strip();
        assertThat(process.waitFor()).as(output).isZero();
        return output;
    }

    private record OpenImport(Future<HistoryImportResult> result, CountDownLatch release) {
        boolean isOpen() {
            return !result.isDone();
        }

        HistoryImportResult finish() throws Exception {
            release.countDown();
            return result.get(30, TimeUnit.SECONDS);
        }
    }
}
