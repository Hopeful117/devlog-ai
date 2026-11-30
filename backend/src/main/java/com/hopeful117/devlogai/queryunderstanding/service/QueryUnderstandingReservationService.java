package com.hopeful117.devlogai.queryunderstanding.service;

import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.queryunderstanding.entity.QueryUnderstandingExecution;
import com.hopeful117.devlogai.queryunderstanding.entity.QueryUnderstandingStatus;
import com.hopeful117.devlogai.queryunderstanding.repository.QueryUnderstandingExecutionRepository;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.source.entity.Source;
import lombok.RequiredArgsConstructor;
import org.springframework.data.domain.PageRequest;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class QueryUnderstandingReservationService {
    private final QueryUnderstandingExecutionRepository repository;

    @Transactional
    public QueryUnderstandingExecution reserve(
            Project project,
            EngineeringStory story,
            Source source,
            String resolvedRevision,
            String revisionSource,
            String question,
            String questionDigest,
            String requestDigest,
            String idempotencyKeyHash,
            String idempotencyScopeHash,
            Duration timeout
    ) {
        String lockKey = idempotencyKeyHash == null ? requestDigest : idempotencyKeyHash;
        repository.acquireSubmissionLock(lockKey);
        Optional<QueryUnderstandingExecution> existing = idempotencyKeyHash == null
                ? repository.findByRequestDigest(requestDigest)
                : repository.findByIdempotencyKeyHashAndIdempotencyScopeHash(
                        idempotencyKeyHash, idempotencyScopeHash);
        if (existing.isPresent()) {
            QueryUnderstandingExecution execution = existing.get();
            if (!requestDigest.equals(execution.getRequestDigest())) {
                throw new IllegalStateException("Query Understanding idempotency key conflict");
            }
            return execution;
        }
        QueryUnderstandingExecution execution = QueryUnderstandingExecution.builder()
                .id(UUID.randomUUID())
                .project(project)
                .story(story)
                .source(source)
                .resolvedRevision(resolvedRevision)
                .revisionSource(revisionSource)
                .originalQuestion(question)
                .questionDigest(questionDigest)
                .requestDigest(requestDigest)
                .idempotencyKeyHash(idempotencyKeyHash)
                .idempotencyScopeHash(idempotencyScopeHash)
                .correlationId(UUID.randomUUID())
                .status(QueryUnderstandingStatus.RESERVED)
                .deadlineAt(Instant.now().plus(timeout))
                .build();
        return repository.saveAndFlush(execution);
    }

    @Transactional
    public ClaimResult claim(UUID executionId) {
        Optional<QueryUnderstandingExecution> found = repository.findForUpdate(executionId);
        if (found.isEmpty()) return new ClaimResult(Optional.empty(), false);
        QueryUnderstandingExecution execution = found.get();
        if (execution.getStatus().isTerminal()) return new ClaimResult(found, false);
        if (execution.getStatus() != QueryUnderstandingStatus.RESERVED) {
            return new ClaimResult(found, false);
        }
        if (execution.getDeadlineAt().isBefore(Instant.now())) {
            execution.timeout(Instant.now());
            return new ClaimResult(found, false);
        }
        execution.markProcessing(Instant.now());
        return new ClaimResult(found, true);
    }

    @Transactional
    public QueryUnderstandingExecution complete(
            UUID executionId, java.util.Map<String, Object> result, String resultDigest) {
        QueryUnderstandingExecution execution = repository.findForUpdate(executionId)
                .orElseThrow(() -> new IllegalStateException("Query Understanding execution not found"));
        if (!Instant.now().isBefore(execution.getDeadlineAt())) {
            execution.timeout(Instant.now());
            return execution;
        }
        execution.complete(result, resultDigest, Instant.now());
        return execution;
    }

    @Transactional
    public QueryUnderstandingExecution timeout(UUID executionId) {
        QueryUnderstandingExecution execution = repository.findForUpdate(executionId)
                .orElseThrow(() -> new IllegalStateException("Query Understanding execution not found"));
        execution.timeout(Instant.now());
        return execution;
    }

    @Transactional
    public QueryUnderstandingExecution fallback(UUID executionId, String code, String message) {
        QueryUnderstandingExecution execution = repository.findForUpdate(executionId)
                .orElseThrow(() -> new IllegalStateException("Query Understanding execution not found"));
        execution.fallback(code, message, Instant.now());
        return execution;
    }

    @Transactional
    @Scheduled(fixedDelayString = "${devlog.query-understanding.recovery-delay-ms:30000}")
    public int recoverExpired() {
        List<QueryUnderstandingExecution> executions = repository.findExpired(
                List.of(QueryUnderstandingStatus.RESERVED, QueryUnderstandingStatus.PROCESSING),
                Instant.now(), PageRequest.of(0, 100));
        executions.forEach(value -> value.timeout(Instant.now()));
        return executions.size();
    }

    public record ClaimResult(Optional<QueryUnderstandingExecution> execution, boolean claimed) {
    }
}
