package com.hopeful117.devlogai.followup;

import com.hopeful117.devlogai.collection.workspace.GitCommandException;
import com.hopeful117.devlogai.collection.workspace.GitCommandExecutor;
import com.hopeful117.devlogai.followup.SourceFollowUp.Action;
import com.hopeful117.devlogai.followup.SourceFollowUp.State;
import com.hopeful117.devlogai.followup.SourceFollowUp.Step;
import com.hopeful117.devlogai.followup.SourceFollowUp.StepName;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.projectfreshness.FreshnessDelay;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessResponse;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessStatus;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessSummary;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositoryobservation.ScheduledRepositoryChangeDetector;
import com.hopeful117.devlogai.repositorysync.ExplicitHistoryImportService;
import com.hopeful117.devlogai.repositorysync.RepositorySyncJobExecutor;
import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.hopeful117.devlogai.retrieval.job.AdrRepositoryBackfillJob;
import com.hopeful117.devlogai.retrieval.job.RetrievalIndexingQueueProcessor;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaSuspendedException;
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
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;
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
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.argThat;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.reset;
import static org.mockito.Mockito.when;

/** Story 0319: real Git repositories and PostgreSQL, a controlled clock and a fake embedding provider. */
@SpringBootTest(properties = {
        "devlog.repository-observation.enabled=true",
        "devlog.repository-observation.initial-delay=3600s",
        "devlog.repository-sync.initial-delay=3600s",
        "devlog.retrieval.embedding.space.provider=legacy",
        "devlog.retrieval.embedding.space.resolved-model=text-embedding-3-small",
        "devlog.retrieval.embedding.space.profile=default-v1",
        "devlog.retrieval.adr-indexing.enabled=true",
        "devlog.retrieval.adr-indexing.backfill.enabled=true",
        "devlog.retrieval.story-indexing.enabled=true",
        "devlog.retrieval.queue.initial-delay-ms=3600000"
})
@Testcontainers
class RepositoryFollowUpPostgresIntegrationTest {

    private static final List<Duration> DELAYS = List.of(
            Duration.ofMinutes(5), Duration.ofMinutes(30), Duration.ofHours(2), Duration.ofHours(8));

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");
    @TempDir
    static Path workspaces;
    @TempDir
    Path directory;

    @DynamicPropertySource
    static void workspaceRoot(DynamicPropertyRegistry registry) {
        registry.add("collection.workspace-root", () -> workspaces.toString());
    }

    @TestConfiguration
    static class ControlledClock {
        @Bean
        @Primary
        MovableClock movableClock() {
            return new MovableClock();
        }
    }

    static class MovableClock extends Clock {
        private Instant now = Instant.parse("2027-01-01T00:00:00Z");

        void advance(Duration duration) {
            now = now.plus(duration);
        }

        @Override
        public Instant instant() {
            return now;
        }

        @Override
        public ZoneId getZone() {
            return ZoneOffset.UTC;
        }

        @Override
        public Clock withZone(ZoneId zone) {
            return this;
        }
    }

    @Autowired private MovableClock clock;
    @Autowired private ScheduledRepositoryChangeDetector detector;
    @Autowired private RepositorySyncJobExecutor syncJobs;
    @Autowired private RetrievalIndexingQueueProcessor queue;
    @Autowired private AdrRepositoryBackfillJob startup;
    @Autowired private CorpusIndexingRunService indexing;
    @Autowired private ExplicitHistoryImportService imports;
    @Autowired private RepositoryFollowUpService followUps;
    @Autowired private ProjectFreshnessService freshness;
    @MockitoSpyBean private GitCommandExecutor git;
    @MockitoBean private EmbeddingClient embeddings;
    @Autowired private ProjectRepository projects;
    @Autowired private SourceRepository sources;
    @Autowired private JdbcTemplate jdbc;

    private final List<String> sent = new ArrayList<>();
    private Path origin;
    private Source source;
    private String failingText;

    @BeforeEach
    void createSource() throws Exception {
        jdbc.update("update sources set active = false");
        jdbc.update("delete from retrieval_indexing_queue");
        origin = Files.createDirectory(directory.resolve("origin"));
        run("init", "-q", "-b", "main");
        commit("first");
        String unique = "follow-" + UUID.randomUUID();
        Project project = projects.save(Project.builder().name(unique).slug(unique)
                .status(ProjectStatus.ACTIVE).build());
        source = sources.save(Source.builder().project(project).type(SourceType.GIT_REPOSITORY).name("Origin")
                .repositoryUrl(origin.toUri().toString()).defaultBranch("main")
                .provider(GitProvider.GENERIC_GIT).active(true).build());
        when(embeddings.embed(any(), any(), any())).thenAnswer(call -> {
            List<String> texts = call.getArgument(0);
            sent.addAll(texts);
            if (failingText != null && texts.getFirst().contains(failingText)) return Optional.empty();
            return Optional.of(new EmbeddingResponse(List.of(vector()), "text-embedding-3-small", 1536));
        });
    }

    @AfterEach
    void createsNoAnalysisAndNoAiTask() {
        assertThat(jdbc.queryForObject("select count(*) from ai_tasks", Integer.class)).isZero();
        assertThat(jdbc.queryForObject("select count(*) from analyses", Integer.class)).isZero();
        assertThat(jdbc.queryForObject("select count(*) from validatable_proposals", Integer.class)).isZero();
    }

    @Test
    void passingImportFailureGrowsItsDelaysThenContinuesOnceADay() throws Exception {
        follow();
        assertThat(step(StepName.IMPORT).state()).isEqualTo(State.OK);
        commit("second");
        failAncestryCheck();

        follow();
        Instant since = clock.instant();
        for (int attempt = 1; attempt <= DELAYS.size(); attempt++) {
            Duration delay = DELAYS.get(attempt - 1);
            assertThat(step(StepName.IMPORT)).isEqualTo(new Step(StepName.IMPORT, State.RETRYING,
                    FollowUpCode.GIT_TIMEOUT, since, attempt, clock.instant().plus(delay), Action.NONE));
            clock.advance(delay.minusSeconds(1));
            follow();
            assertThat(failedJobs()).as("never earlier").isEqualTo(attempt);
            clock.advance(Duration.ofSeconds(1));
            follow();
            assertThat(failedJobs()).isEqualTo(attempt + 1);
        }
        for (int day = 1; day <= 2; day++) {
            assertThat(step(StepName.IMPORT)).isEqualTo(new Step(StepName.IMPORT, State.ATTENTION,
                    FollowUpCode.GIT_TIMEOUT, since, 4 + day, clock.instant().plus(Duration.ofDays(1)),
                    Action.CHECK_ACCESS));
            clock.advance(Duration.ofHours(23));
            follow();
            assertThat(failedJobs()).isEqualTo(4 + day);
            clock.advance(Duration.ofHours(1));
            follow();
        }

        reset(git);
        clock.advance(Duration.ofDays(1));
        follow();
        assertThat(step(StepName.IMPORT).state()).isEqualTo(State.OK);

        commit("third");
        failAncestryCheck();
        follow();
        assertThat(step(StepName.IMPORT).attempts()).as("a success ends the series").isEqualTo(1);
        reset(git);
        imports.importHistory(source.getId(), null);
        assertThat(step(StepName.IMPORT).state()).as("so does an explicit import").isEqualTo(State.OK);
    }

    @Test
    void rewrittenHistoryIsTriedOncePerObservedRevision() throws Exception {
        String first = run("rev-parse", "HEAD");
        commit("second");
        follow();
        run("reset", "-q", "--hard", first);
        commit("rewritten");

        follow();
        clock.advance(Duration.ofDays(3));
        follow();
        assertThat(failedJobs()).isEqualTo(1);
        Step step = step(StepName.IMPORT);
        assertThat(step.state()).isEqualTo(State.ATTENTION);
        assertThat(step.code()).isEqualTo(FollowUpCode.HISTORY_DIVERGED);
        assertThat(step.action()).isEqualTo(Action.REVIEW_HISTORY);
        assertThat(step.nextAttemptAt()).isNull();

        commit("another");
        follow();
        follow();
        assertThat(failedJobs()).isEqualTo(2);
    }

    /** A new local copy no longer holds the old commits: Git then answers "unknown", not "no". */
    @Test
    void rewrittenHistoryIsRecognizedInANewLocalCopy() throws Exception {
        String first = run("rev-parse", "HEAD");
        commit("second");
        follow();
        run("reset", "-q", "--hard", first);
        commit("rewritten");
        run("reflog", "expire", "--expire=now", "--all");
        run("gc", "-q", "--prune=now");
        deleteWorkspace();

        follow();
        assertThat(step(StepName.IMPORT).code()).isEqualTo(FollowUpCode.HISTORY_DIVERGED);
    }

    @Test
    void unreachableSourceIsShownEvenBeforeItsFirstObservation() throws Exception {
        Path moved = Files.move(origin, directory.resolve("moved"));
        follow();
        Instant since = clock.instant();
        follow();
        assertThat(step(StepName.OBSERVE)).isEqualTo(new Step(StepName.OBSERVE, State.RETRYING,
                FollowUpCode.SOURCE_UNREACHABLE, since, 2, since.plus(Duration.ofMinutes(5)), Action.NONE));
        assertThat(followUps.followUps(projectId()).toString()).doesNotContain(directory.toString());

        clock.advance(Duration.ofHours(11));
        follow();
        assertThat(step(StepName.OBSERVE).state()).isEqualTo(State.ATTENTION);
        assertThat(step(StepName.OBSERVE).action()).isEqualTo(Action.CHECK_ACCESS);

        Files.move(moved, origin);
        follow();
        assertThat(step(StepName.OBSERVE)).isEqualTo(Step.of(StepName.OBSERVE, State.OK));
    }

    @Test
    void passingIndexFailureRestartsFourTimesAndSendsOnlyWhatIsMissing() throws Exception {
        adr("002", "stubborn");
        commit("two decisions");
        failingText = "stubborn";
        follow();
        index();
        Instant since = clock.instant();
        assertThat(sent.stream().filter(text -> !text.contains("stubborn"))).isNotEmpty();
        sent.clear();

        for (int attempt = 1; attempt <= DELAYS.size(); attempt++) {
            Duration delay = DELAYS.get(attempt - 1);
            assertThat(step(StepName.ADR_INDEX)).isEqualTo(new Step(StepName.ADR_INDEX, State.RETRYING,
                    FollowUpCode.EMBEDDING_FAILED, since, attempt, clock.instant().plus(delay), Action.NONE));
            clock.advance(delay.minusSeconds(1));
            index();
            startup.enqueueExistingSynchronizedRepositories();
            assertThat(adrGenerations()).as("neither early nor after a restart of Core").isEqualTo(attempt);
            clock.advance(Duration.ofSeconds(1));
            index();
            assertThat(adrGenerations()).isEqualTo(attempt + 1);
        }
        assertThat(sent).isNotEmpty().allMatch(text -> text.contains("stubborn"));
        clock.advance(Duration.ofDays(30));
        index();
        assertThat(adrGenerations()).isEqualTo(5);
        assertThat(step(StepName.ADR_INDEX)).isEqualTo(new Step(StepName.ADR_INDEX, State.ATTENTION,
                FollowUpCode.EMBEDDING_FAILED, since, 5, null, Action.CHECK_CONFIGURATION));

        failingText = null;
        startAdr();
        index();
        assertThat(step(StepName.ADR_INDEX)).isEqualTo(Step.of(StepName.ADR_INDEX, State.OK));
    }

    @Test
    void indexRepairsItselfWhileTheActiveOneStaysInService() throws Exception {
        follow();
        index();
        UUID active = active();
        adr("002", "stubborn");
        commit("second decision");
        failingText = "stubborn";
        follow();
        index();
        assertThat(active()).isEqualTo(active);

        failingText = null;
        clock.advance(DELAYS.getFirst());
        index();
        assertThat(active()).isNotEqualTo(active);
        assertThat(step(StepName.ADR_INDEX).state()).isEqualTo(State.OK);
    }

    @Test
    void contentRefusalIsNotRetried() throws Exception {
        adr("002", "-----BEGIN PRIVATE KEY-----");
        commit("a key");
        follow();
        index();
        clock.advance(Duration.ofDays(2));
        index();

        assertThat(adrGenerations()).isEqualTo(1);
        assertThat(sent).isEmpty();
        Step step = step(StepName.ADR_INDEX);
        assertThat(step.state()).isEqualTo(State.ATTENTION);
        assertThat(step.code()).isEqualTo(FollowUpCode.CONTENT_BLOCKED);
        assertThat(step.action()).isEqualTo(Action.REVIEW_CONTENT);
    }

    @Test
    void lostLocalCopyIsNamedInsteadOfAGenericGitError() throws Exception {
        follow();
        deleteWorkspace();
        index();
        assertThat(step(StepName.ADR_INDEX).code()).isEqualTo(FollowUpCode.REVISION_MISSING);
    }

    @Test
    void suspendedQuotaWaitsWithoutUsingAnAttempt() {
        doThrow(new EmbeddingQuotaSuspendedException("legacy", "x")).when(embeddings).embed(any(), any(), any());
        follow();
        index();
        clock.advance(Duration.ofDays(2));
        index();

        assertThat(step(StepName.ADR_INDEX)).isEqualTo(Step.of(StepName.ADR_INDEX, State.WAITING,
                FollowUpCode.EMBEDDING_QUOTA_SUSPENDED, Action.NONE));
        assertThat(jdbc.queryForObject("select attempt from retrieval_corpus_generations "
                + "where source_repository_id = ?", Integer.class, source.getId())).isEqualTo(1);
    }

    @Test
    void failedStoryIndexAndOlderFailuresAreNeverRestartedAutomatically() throws Exception {
        Path story = origin.resolve("docs/stories/0001-first/story.md");
        Files.createDirectories(story.getParent());
        Files.writeString(story, "# Story 0001 — First\n\n## Status\n\nPLANNED\n\n## Objective\n\nstubborn\n");
        commit("story");
        follow();
        index();
        failingText = "stubborn";
        assertThat(indexing.schedule(DocumentCorpus.ENGINEERING_STORY, projectId(), source.getId(), ingested(), true))
                .isNotNull();
        index();
        assertThat(jdbc.queryForMap("select status, failure_code, next_attempt_at from retrieval_corpus_generations "
                + "where source_repository_id = ? and corpus = 'ENGINEERING_STORY'", source.getId()))
                .containsEntry("status", "INCOMPLETE").containsEntry("failure_code", "EMBEDDING_FAILED")
                .containsEntry("next_attempt_at", null);

        // As left by the migration.
        jdbc.update("update retrieval_corpus_generations set status = 'INCOMPLETE', role = 'CANDIDATE', "
                + "failure_code = null, attempt = null, next_attempt_at = null, failing_since = null "
                + "where source_repository_id = ? and corpus = 'ADR'", source.getId());
        sent.clear();
        clock.advance(Duration.ofDays(30));
        startup.enqueueExistingSynchronizedRepositories();
        index();
        follow();
        assertThat(sent).isEmpty();
        assertThat(count("retrieval_corpus_generations where source_repository_id = ?")).isEqualTo(2);
        assertThat(step(StepName.ADR_INDEX)).isEqualTo(new Step(StepName.ADR_INDEX, State.ATTENTION,
                FollowUpCode.INTERNAL, null, null, null, Action.START_INDEX));
    }

    /** Story 0320: one state from the real revisions, whatever the index generation was built on. */
    @Test
    void freshnessNamesWhatIsLateFromTheImportAndTheIndex() throws Exception {
        follow();
        assertThat(state().status()).isEqualTo(ProjectFreshnessStatus.NO_BASELINE);
        assertThat(state().behind()).containsExactly(FreshnessDelay.ANALYSIS, FreshnessDelay.ADR_INDEX);
        assertThat(revisions().indexedRevision()).isNull();

        index();
        assertThat(state().behind()).containsExactly(FreshnessDelay.ANALYSIS);
        assertThat(revisions().indexedRevision()).isEqualTo(head());
        UUID generation = active();

        Files.writeString(origin.resolve("code.txt"), "no decision changed");
        save("code only");
        follow();
        index();
        assertThat(active()).as("same ADR content, same index").isEqualTo(generation);
        assertThat(state().behind()).containsExactly(FreshnessDelay.ANALYSIS);
        assertThat(revisions().indexedRevision()).isEqualTo(head());

        String before = head();
        commit("changed decision");
        failAncestryCheck();
        follow();
        assertThat(state().behind()).containsExactly(
                FreshnessDelay.IMPORT, FreshnessDelay.ANALYSIS, FreshnessDelay.ADR_INDEX);
        assertThat(revisions().currentRevision()).isEqualTo(head());
        assertThat(revisions().ingestedRevision()).isEqualTo(before);
        assertThat(revisions().indexedRevision()).isEqualTo(before);
        assertThat(step(StepName.ADR_INDEX)).isEqualTo(Step.of(StepName.ADR_INDEX, State.WAITING));
        reset(git);
    }

    @Test
    void repositoryThatCannotBeObservedForLongIsNamedAsLate() throws Exception {
        follow();
        index();
        Path moved = Files.move(origin, directory.resolve("moved"));
        follow();
        assertThat(state().behind()).doesNotContain(FreshnessDelay.OBSERVATION);
        clock.advance(Duration.ofHours(11));
        assertThat(state().behind()).containsExactly(FreshnessDelay.OBSERVATION, FreshnessDelay.ANALYSIS);
        Files.move(moved, origin);
        follow();
        assertThat(state().behind()).containsExactly(FreshnessDelay.ANALYSIS);
    }

    private ProjectFreshnessSummary state() {
        return freshness.summary(projectId());
    }

    private ProjectFreshnessResponse.Source revisions() {
        return state().checkedSources().getFirst().source();
    }

    private String head() throws Exception {
        return run("rev-parse", "HEAD");
    }

    private void follow() {
        detector.detectRepositoryChanges();
        syncJobs.executePendingJobs();
    }

    /** Enough passes for the inventory and for three tries of each document. */
    private void index() {
        for (int pass = 0; pass < 5; pass++) queue.process();
    }

    private void startAdr() {
        indexing.schedule(projectId(), source.getId(), ingested(), true);
    }

    private void failAncestryCheck() {
        doThrow(new GitCommandException("Git command timed out: git merge-base")).when(git)
                .execute(any(), argThat(arguments -> arguments != null && arguments.contains("merge-base")));
    }

    private Step step(StepName name) {
        return followUps.followUps(projectId()).getFirst().steps().stream()
                .filter(step -> step.step() == name).findFirst().orElseThrow();
    }

    private UUID projectId() {
        return source.getProject().getId();
    }

    private String ingested() {
        return jdbc.queryForObject("select ingested_revision from project_source_freshness where source_id = ?",
                String.class, source.getId());
    }

    private UUID active() {
        return jdbc.queryForObject("select generation_id from retrieval_corpus_generations "
                + "where source_repository_id = ? and role = 'ACTIVE' and corpus = 'ADR'", UUID.class, source.getId());
    }

    private int failedJobs() {
        return count("repository_sync_jobs where source_id = ? and status = 'FAILED'");
    }

    private int adrGenerations() {
        return count("retrieval_corpus_generations where source_repository_id = ? and corpus = 'ADR'");
    }

    private int count(String from) {
        return jdbc.queryForObject("select count(*) from " + from, Integer.class, source.getId());
    }

    private void deleteWorkspace() throws Exception {
        org.springframework.util.FileSystemUtils.deleteRecursively(workspaces.resolve(source.getId().toString()));
    }

    private static float[] vector() {
        float[] vector = new float[1536];
        vector[0] = 1.0f;
        return vector;
    }

    private void adr(String number, String text) throws Exception {
        Path file = origin.resolve("docs/decisions/ADR-" + number + ".md");
        Files.createDirectories(file.getParent());
        Files.writeString(file, "# ADR-" + number + " - Title\n\n## Status\n\nAccepted\n\n## Context\n\n" + text + "\n");
    }

    private void commit(String title) throws Exception {
        adr("001", title);
        save(title);
    }

    private void save(String title) throws Exception {
        run("add", ".");
        run("-c", "user.name=Author", "-c", "user.email=author@example.test", "-c", "commit.gpgsign=false",
                "commit", "-q", "-m", title);
    }

    private String run(String... arguments) throws Exception {
        var command = new ArrayList<>(List.of("git"));
        command.addAll(List.of(arguments));
        Process process = new ProcessBuilder(command).directory(origin.toFile()).redirectErrorStream(true).start();
        String output = new String(process.getInputStream().readAllBytes()).strip();
        assertThat(process.waitFor()).as(output).isZero();
        return output;
    }
}
