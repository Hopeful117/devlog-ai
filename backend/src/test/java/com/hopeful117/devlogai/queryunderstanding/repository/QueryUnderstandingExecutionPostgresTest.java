package com.hopeful117.devlogai.queryunderstanding.repository;

import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.queryunderstanding.entity.QueryUnderstandingExecution;
import com.hopeful117.devlogai.queryunderstanding.entity.QueryUnderstandingStatus;
import com.hopeful117.devlogai.queryunderstanding.service.QueryUnderstandingExecutionService;
import com.hopeful117.devlogai.queryunderstanding.service.QueryUnderstandingReservationService;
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
