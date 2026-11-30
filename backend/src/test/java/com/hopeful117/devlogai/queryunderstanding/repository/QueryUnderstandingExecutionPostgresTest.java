package com.hopeful117.devlogai.queryunderstanding.repository;

import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.queryunderstanding.entity.QueryUnderstandingExecution;
import com.hopeful117.devlogai.queryunderstanding.entity.QueryUnderstandingStatus;
import com.hopeful117.devlogai.queryunderstanding.service.QueryUnderstandingExecutionService;
import com.hopeful117.devlogai.queryunderstanding.service.QueryUnderstandingReservationService;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextOperationService;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.scheduling.annotation.Scheduled;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.time.Instant;
import java.time.Duration;
import java.util.UUID;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.assertThat;

@SpringBootTest(properties = {
        "devlog.security.oidc.issuer-uri=",
        "devlog.service-auth.secret=query-understanding-test-secret",
        "sca.callback.secret=query-understanding-test-secret"
})
@Testcontainers
class QueryUnderstandingExecutionPostgresTest {
    @Container
    static final PostgreSQLContainer<?> POSTGRES =
            new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    @DynamicPropertySource
    static void database(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username", POSTGRES::getUsername);
        registry.add("spring.datasource.password", POSTGRES::getPassword);
    }

    @Autowired private ProjectRepository projectRepository;
    @Autowired private QueryUnderstandingExecutionRepository executionRepository;
    @Autowired private QueryUnderstandingExecutionService queryUnderstanding;
    @Autowired private QueryUnderstandingReservationService reservations;
    @Autowired private StoryContextOperationService storyContextOperations;
    @Autowired private org.springframework.jdbc.core.JdbcTemplate jdbc;
    @Autowired private PlatformTransactionManager transactionManager;

    @Test
    void SpringBindsSafeDisabledAndBoundedDefaultsInAnIsolatedContext() throws Exception {
        assertThat(ReflectionTestUtils.getField(queryUnderstanding, "enabled")).isEqualTo(false);
        assertThat(ReflectionTestUtils.getField(queryUnderstanding, "timeoutSeconds")).isEqualTo(30L);
        Scheduled recovery = QueryUnderstandingReservationService.class
                .getMethod("recoverExpired").getAnnotation(Scheduled.class);
        assertThat(recovery.fixedDelayString())
                .isEqualTo("${devlog.query-understanding.recovery-delay-ms:30000}");
    }

    @Test
    void PostgreSQLEnforcesScopedIdempotencyUniqueness() {
        Project project = projectRepository.save(Project.builder()
                .name("Query Understanding " + UUID.randomUUID())
                .slug("query-understanding-" + UUID.randomUUID())
                .status(ProjectStatus.ACTIVE)
                .createdAt(Instant.now())
                .updatedAt(Instant.now())
                .build());

        executionRepository.saveAndFlush(execution(project, UUID.randomUUID(), "k", "s"));
        QueryUnderstandingExecution second =
                execution(project, UUID.randomUUID(), "k", "s");

        QueryUnderstandingExecution conflicting = second;
        assertThatThrownBy(() -> executionRepository.saveAndFlush(conflicting))
                .isInstanceOf(DataIntegrityViolationException.class);
    }

    @Test
    void operationAcquireUsesOneAtomicLeaseAndActiveReplayDoesNotReacquire() {
        Instant now = Instant.now();
        UUID owner = UUID.randomUUID();
        var first = storyContextOperations.acquire(
                "operation-key", "operation-scope", "d".repeat(64), null,
                owner, now, Duration.ofMinutes(5));
        var replay = storyContextOperations.acquire(
                "operation-key", "operation-scope", "d".repeat(64), null,
                UUID.randomUUID(), now.plusSeconds(1), Duration.ofMinutes(5));

        assertThat(first.disposition()).isEqualTo("OWNED");
        assertThat(replay.disposition()).isEqualTo("ACTIVE");
        assertThat(replay.operation().operationId()).isEqualTo(first.operation().operationId());
        assertThat(replay.operation().leaseOwnerId()).isEqualTo(owner);
        assertThat(replay.operation().fencingToken()).isEqualTo(first.operation().fencingToken());
    }

    @Test
    void expiredReservationIsTerminalizedAndOldFencingTokenCannotWrite() {
        Instant now = Instant.now();
        var first = storyContextOperations.acquire(
                "expired-key", "scope", "d".repeat(64), null,
                UUID.randomUUID(), now, Duration.ofSeconds(1));

        var replay = storyContextOperations.acquire(
                "expired-key", "scope", "d".repeat(64), null,
                UUID.randomUUID(), now.plusSeconds(2), Duration.ofSeconds(1));

        assertThat(replay.disposition()).isEqualTo("REPLAY");
        assertThat(replay.operation().status()).isEqualTo("INTERRUPTED");
        assertThat(replay.operation().fencingToken()).isGreaterThan(first.operation().fencingToken());
        assertThatThrownBy(() -> storyContextOperations.terminalize(
                first.operation().lease(), "FAILED", "late owner write"))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("lease was lost");
    }

    @Test
    void concurrentOperationAcquisitionProducesOneOwnerAndOneActiveReplay() throws Exception {
        ExecutorService executor = Executors.newFixedThreadPool(2);
        CountDownLatch start = new CountDownLatch(1);
        Instant now = Instant.now();
        try {
            Future<StoryContextOperationService.AcquireResult> first = executor.submit(() -> {
                start.await();
                return storyContextOperations.acquire("concurrent-op", "scope", "d".repeat(64),
                        null, UUID.randomUUID(), now, Duration.ofMinutes(5));
            });
            Future<StoryContextOperationService.AcquireResult> second = executor.submit(() -> {
                start.await();
                return storyContextOperations.acquire("concurrent-op", "scope", "d".repeat(64),
                        null, UUID.randomUUID(), now, Duration.ofMinutes(5));
            });
            start.countDown();
            var firstResult = first.get(10, TimeUnit.SECONDS);
            var secondResult = second.get(10, TimeUnit.SECONDS);

            assertThat(java.util.List.of(firstResult.disposition(), secondResult.disposition()))
                    .containsExactlyInAnyOrder("OWNED", "ACTIVE");
            assertThat(firstResult.operation().operationId())
                    .isEqualTo(secondResult.operation().operationId());
        } finally {
            executor.shutdownNow();
        }
    }

    @Test
    void operationKeyCannotBeReusedWithIncompatibleSubmissionDigest() {
        Instant now = Instant.now();
        storyContextOperations.acquire("conflict-key", "scope", "d".repeat(64), null,
                UUID.randomUUID(), now, Duration.ofMinutes(5));
        assertThatThrownBy(() -> storyContextOperations.acquire(
                "conflict-key", "scope", "e".repeat(64), null,
                UUID.randomUUID(), now.plusSeconds(1), Duration.ofMinutes(5)))
                .isInstanceOf(ConflictException.class)
                .hasMessageContaining("different request");
    }

    @Test
    void auxiliaryExecutionAndOperationAssociationArePersistedWithTheSameLease() {
        Project project = projectRepository.save(Project.builder()
                .name("Story context operation " + UUID.randomUUID())
                .slug("story-context-operation-" + UUID.randomUUID())
                .status(ProjectStatus.ACTIVE)
                .createdAt(Instant.now())
                .updatedAt(Instant.now())
                .build());
        var acquired = storyContextOperations.acquire(
                null, null, "f".repeat(64), null, UUID.randomUUID(),
                Instant.now(), Duration.ofMinutes(5));

        var execution = reservations.reserve(project, null, null, "revision",
                "CORE_CANONICAL_CONTEXT", "question", "q".repeat(64), "r".repeat(64),
                null, null, Duration.ofSeconds(30), acquired.operation().operationId(),
                acquired.operation().fencingToken());

        var persistedOperation = storyContextOperations.read(acquired.operation().operationId());
        var persistedExecution = executionRepository.findById(execution.getId()).orElseThrow();
        assertThat(persistedOperation.queryExecutionId()).isEqualTo(execution.getId());
        assertThat(persistedOperation.status()).isEqualTo("AUXILIARY_IN_PROGRESS");
        assertThat(persistedExecution.getStoryContextOperationId())
                .isEqualTo(acquired.operation().operationId());
        assertThat(persistedExecution.getStoryContextFencingToken())
                .isEqualTo(acquired.operation().fencingToken());
    }

    @Test
    void ambiguousDispatchRequiresConfirmationForThatExactOperationAndNewKey() {
        Instant now = Instant.now();
        var first = storyContextOperations.acquire("old-key", "confirmed-scope",
                "a".repeat(64), null, UUID.randomUUID(), now, Duration.ofSeconds(1));
        jdbc.update("""
                update story_context_operations
                set status = 'DISPATCHING', dispatch_state = 'IN_FLIGHT',
                    lease_expires_at = ?, updated_at = ?
                where operation_id = ?
                """, java.sql.Timestamp.from(now.plusSeconds(1)),
                java.sql.Timestamp.from(now), first.operation().operationId());

        var ambiguous = storyContextOperations.acquire("old-key", "confirmed-scope",
                "a".repeat(64), null, UUID.randomUUID(), now.plusSeconds(2), Duration.ofSeconds(1));
        assertThat(ambiguous.operation().status()).isEqualTo("REMOTE_OUTCOME_UNKNOWN");

        var requiresConfirmation = storyContextOperations.acquire("new-key", "confirmed-scope",
                "a".repeat(64), null, UUID.randomUUID(), now.plusSeconds(3), Duration.ofSeconds(5));
        assertThat(requiresConfirmation.disposition()).isEqualTo("CONFIRMATION_REQUIRED");
        assertThat(requiresConfirmation.operation().operationId()).isEqualTo(first.operation().operationId());

        var confirmed = storyContextOperations.acquire("new-key", "confirmed-scope",
                "a".repeat(64), first.operation().operationId(), UUID.randomUUID(),
                now.plusSeconds(4), Duration.ofSeconds(5));
        assertThat(confirmed.disposition()).isEqualTo("OWNED");
        assertThat(confirmed.operation().confirmedAmbiguousOperationId())
                .isEqualTo(first.operation().operationId());
    }

    @Test
    void distinctStoryContextOperationsMayShareContentDigestAndSameKeyCannotDuplicateReservation() {
        String digest = "d".repeat(64);
        var first = storyContextOperations.reserve("key-a", "scope", digest);
        var second = storyContextOperations.reserve("key-b", "scope", digest);
        assertThat(first.owner()).isTrue();
        assertThat(second.owner()).isTrue();
        assertThat(first.operationId()).isNotEqualTo(second.operationId());

        assertThatThrownBy(() -> storyContextOperations.reserve("key-a", "scope", digest))
                .isInstanceOf(ConflictException.class)
                .hasMessageContaining("already in progress");
        assertThatThrownBy(() -> storyContextOperations.reserve("key-a", "scope", "e".repeat(64)))
                .isInstanceOf(ConflictException.class)
                .hasMessageContaining("different request");
    }

    @Test
    void sameContentQueryUnderstandingWithoutOperationKeyCreatesDistinctExecutions() {
        Project project = projectRepository.save(Project.builder()
                .name("Query Understanding independent " + UUID.randomUUID())
                .slug("query-understanding-independent-" + UUID.randomUUID())
                .status(ProjectStatus.ACTIVE)
                .createdAt(Instant.now())
                .updatedAt(Instant.now())
                .build());
        var first = reservations.reserve(project, null, null, "revision", "PINNED",
                "same question", "q".repeat(64), "r".repeat(64), null, null,
                java.time.Duration.ofSeconds(30));
        var second = reservations.reserve(project, null, null, "revision", "PINNED",
                "same question", "q".repeat(64), "r".repeat(64), null, null,
                java.time.Duration.ofSeconds(30));
        assertThat(first.getId()).isNotEqualTo(second.getId());
    }

    @Test
    void contentDigestIndexAllowsRepeatedStoryContextDigestsButPreservesOtherTypeUniqueness() {
        String scaIndex = jdbc.queryForObject(
                "select indexdef from pg_indexes where indexname = 'idx_ai_task_sca_submission_digest'",
                String.class);
        String nonScaIndex = jdbc.queryForObject(
                "select indexdef from pg_indexes where indexname = 'uk_ai_task_non_sca_submission_digest'",
                String.class);
        assertThat(scaIndex).contains("STORY_CONTEXT_ANALYSIS");
        assertThat(scaIndex).doesNotContain("UNIQUE");
        assertThat(nonScaIndex).contains("UNIQUE").contains("STORY_CONTEXT_ANALYSIS");
    }

    @Test
    void advisoryLockIsHeldUntilTheReservationTransactionCommits() throws Exception {
        TransactionTemplate transaction = new TransactionTemplate(transactionManager);
        CountDownLatch firstEntered = new CountDownLatch(1);
        CountDownLatch releaseFirst = new CountDownLatch(1);
        ExecutorService executor = Executors.newFixedThreadPool(2);
        try {
            Future<?> first = executor.submit(() -> transaction.execute(status -> {
                executionRepository.acquireSubmissionLock("concurrent-query-understanding");
                firstEntered.countDown();
                await(releaseFirst);
                return null;
            }));
            assertThat(firstEntered.await(10, TimeUnit.SECONDS)).isTrue();

            Future<?> second = executor.submit(() -> transaction.execute(status -> {
                executionRepository.acquireSubmissionLock("concurrent-query-understanding");
                return null;
            }));

            Thread.sleep(250);
            assertThat(second.isDone()).isFalse();
            releaseFirst.countDown();
            first.get(10, TimeUnit.SECONDS);
            second.get(10, TimeUnit.SECONDS);
        } finally {
            releaseFirst.countDown();
            executor.shutdownNow();
        }
    }

    @Test
    void lateResultAfterDeadlineRemainsTimedOutAndImmutable() {
        Project project = projectRepository.save(Project.builder()
                .name("Query Understanding Late Result " + UUID.randomUUID())
                .slug("query-understanding-late-" + UUID.randomUUID())
                .status(ProjectStatus.ACTIVE)
                .createdAt(Instant.now())
                .updatedAt(Instant.now())
                .build());
        QueryUnderstandingExecution processing = execution(
                project, UUID.randomUUID(), "l", "t");
        processing.markProcessing(Instant.now().minusSeconds(1));
        processing.timeout(Instant.now().minusMillis(1));
        executionRepository.saveAndFlush(processing);

        QueryUnderstandingExecution lateCompletion = reservations.complete(
                processing.getId(),
                Map.of("reformulation", "late result", "concepts", java.util.List.of("late")),
                "late-result-digest");

        assertThat(lateCompletion.getStatus()).isEqualTo(QueryUnderstandingStatus.TIMED_OUT);
        assertThat(lateCompletion.getResultSnapshot()).isNull();
        assertThat(lateCompletion.getFailureCode()).isEqualTo("QUERY_UNDERSTANDING_TIMEOUT");
    }

    private void await(CountDownLatch latch) {
        try {
            latch.await(10, TimeUnit.SECONDS);
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException(exception);
        }
    }

    private QueryUnderstandingExecution execution(
            Project project, UUID correlationId, String key, String scope) {
        return QueryUnderstandingExecution.builder()
                .id(UUID.randomUUID())
                .project(project)
                .resolvedRevision("revision-1")
                .revisionSource("STORY_TARGET_COMMIT")
                .originalQuestion("Where is the query understood?")
                .questionDigest("q".repeat(64))
                .requestDigest(UUID.randomUUID().toString().replace("-", "").repeat(2))
                .idempotencyKeyHash(key.repeat(64))
                .idempotencyScopeHash(scope.repeat(64))
                .correlationId(correlationId)
                .status(QueryUnderstandingStatus.RESERVED)
                .deadlineAt(Instant.now().plusSeconds(30))
                .createdAt(Instant.now())
                .build();
    }
}
