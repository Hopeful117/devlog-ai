package com.hopeful117.devlogai.queryunderstanding.service;

import com.hopeful117.devlogai.ai.engine.client.AIEngineClient;
import com.hopeful117.devlogai.ai.engine.dto.QueryUnderstandingRequest;
import com.hopeful117.devlogai.ai.engine.dto.QueryUnderstandingResponse;
import com.hopeful117.devlogai.aicredentialbinding.service.AiCredentialBindingService;
import com.hopeful117.devlogai.aicredentialbinding.service.AiEngineBindingClient;
import com.hopeful117.devlogai.aicredentialbinding.service.AiTaskExecutionAuthorizationService;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.queryunderstanding.entity.QueryUnderstandingExecution;
import com.hopeful117.devlogai.queryunderstanding.entity.QueryUnderstandingStatus;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextOperationService;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Duration;
import java.time.Instant;
import java.util.*;

@Service
@RequiredArgsConstructor
public class QueryUnderstandingExecutionService {
    private final QueryUnderstandingReservationService reservations;
    private final AiTaskExecutionAuthorizationService authorizationService;
    private final AiEngineBindingClient bindingClient;
    private final AIEngineClient aiEngineClient;
    private final SourceRepository sourceRepository;

    @Value("${devlog.query-understanding.enabled:false}")
    private boolean enabled;

    @Value("${devlog.query-understanding.timeout-seconds:30}")
    private long timeoutSeconds;

    public QueryUnderstandingOutcome execute(
            Project project,
            EngineeringStory story,
            java.util.UUID sourceId,
            String resolvedRevision,
            String revisionSource,
            String question,
            String questionDigest,
            String requestDigest,
            String idempotencyKeyHash,
            String idempotencyScopeHash,
            AuthenticatedPrincipal principal
    ) {
        return execute(project, story, sourceId, resolvedRevision, revisionSource, question,
                questionDigest, requestDigest, idempotencyKeyHash, idempotencyScopeHash, principal, null);
    }

    public QueryUnderstandingOutcome execute(
            Project project,
            EngineeringStory story,
            java.util.UUID sourceId,
            String resolvedRevision,
            String revisionSource,
            String question,
            String questionDigest,
            String requestDigest,
            String idempotencyKeyHash,
            String idempotencyScopeHash,
            AuthenticatedPrincipal principal,
            StoryContextOperationService.Lease operationLease
    ) {
        if (!enabled || question == null || question.isBlank()) {
            return QueryUnderstandingOutcome.fallback("QUERY_UNDERSTANDING_DISABLED");
        }
        var source = sourceId == null ? null : sourceRepository.findById(sourceId).orElse(null);
        Duration timeout = Duration.ofSeconds(Math.max(1, timeoutSeconds));
        QueryUnderstandingExecution execution = operationLease == null
                ? reservations.reserve(project, story, source, resolvedRevision, revisionSource,
                        question, questionDigest, requestDigest, idempotencyKeyHash,
                        idempotencyScopeHash, timeout)
                : reservations.reserve(project, story, source, resolvedRevision, revisionSource,
                        question, questionDigest, requestDigest, idempotencyKeyHash,
                        idempotencyScopeHash, timeout, operationLease.operationId(),
                        operationLease.fencingToken());
        if (execution.getStatus() == QueryUnderstandingStatus.COMPLETED) {
            return QueryUnderstandingOutcome.completed(execution.getResultSnapshot());
        }
        if (execution.getStatus().isTerminal()) {
            return QueryUnderstandingOutcome.fallback(execution.getFailureCode());
        }
        // A replay must not claim or terminalize an execution whose provider
        // call is already in flight. The owner of that call remains the only
        // writer allowed to publish its result; the replay observes a bounded
        // in-progress outcome instead.
        if (execution.getStatus() == QueryUnderstandingStatus.PROCESSING) {
            if (!Instant.now().isBefore(execution.getDeadlineAt())) {
                reservations.timeout(execution.getId());
                return QueryUnderstandingOutcome.fallback("QUERY_UNDERSTANDING_TIMEOUT");
            }
            return QueryUnderstandingOutcome.fallback("QUERY_UNDERSTANDING_IN_PROGRESS");
        }
        try {
            QueryUnderstandingReservationService.ClaimResult claimed =
                    reservations.claim(execution.getId());
            if (!claimed.claimed() || claimed.execution().isEmpty()) {
                return QueryUnderstandingOutcome.fallback("QUERY_UNDERSTANDING_NOT_CLAIMED");
            }
            var authorization = authorizationService.authorizeAuxiliaryAndIssue(
                    principal, execution.getId(), execution.getProject());
            Instant deadlineAt = execution.getDeadlineAt();
            if (!Instant.now().isBefore(deadlineAt)) {
                reservations.timeout(execution.getId());
                return QueryUnderstandingOutcome.fallback("QUERY_UNDERSTANDING_TIMEOUT");
            }
            bindingClient.register(authorization.binding(), deadlineAt);
            QueryUnderstandingResponse response = aiEngineClient.understandQuery(
                    new QueryUnderstandingRequest(
                            execution.getId(), authorization.binding().getId(),
                            authorization.provider(), authorization.model(),
                            authorization.allowedParameters(), question, questionDigest,
                            "query-understanding/v1", deadlineAt), deadlineAt);
            if (response == null || response.reformulation() == null
                    || response.reformulation().isBlank() || response.concepts() == null
                    || response.concepts().isEmpty() || response.concepts().size() > 8
                    || response.reformulation().length() > 500
                    || response.concepts().stream().anyMatch(value -> value == null
                    || value.isBlank() || value.length() > 120)) {
                reservations.fallback(execution.getId(), "QUERY_UNDERSTANDING_INVALID_OUTPUT", "Output bounds failed");
                return QueryUnderstandingOutcome.fallback("QUERY_UNDERSTANDING_INVALID_OUTPUT");
            }
            Map<String, Object> result = Map.of(
                    "reformulation", response.reformulation().trim(),
                    "concepts", response.concepts().stream().map(String::trim).toList());
            QueryUnderstandingExecution terminal =
                    reservations.complete(execution.getId(), result, sha256(result.toString()));
            if (terminal.getStatus() != QueryUnderstandingStatus.COMPLETED) {
                return QueryUnderstandingOutcome.fallback(
                        terminal.getFailureCode() == null
                                ? "QUERY_UNDERSTANDING_TIMEOUT" : terminal.getFailureCode());
            }
            return QueryUnderstandingOutcome.completed(terminal.getResultSnapshot());
        } catch (RuntimeException exception) {
            QueryUnderstandingExecution terminal = Instant.now().isBefore(execution.getDeadlineAt())
                    ? reservations.fallback(execution.getId(),
                            "QUERY_UNDERSTANDING_PROVIDER_FAILURE", exception.getMessage())
                    : reservations.timeout(execution.getId());
            return QueryUnderstandingOutcome.fallback(
                    terminal.getStatus() == QueryUnderstandingStatus.TIMED_OUT
                            ? terminal.getFailureCode() : "QUERY_UNDERSTANDING_PROVIDER_FAILURE");
        }
    }

    private String sha256(String value) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (Exception exception) {
            throw new IllegalStateException("Unable to digest query understanding result", exception);
        }
    }

    public record QueryUnderstandingOutcome(boolean enriched, Map<String, Object> result, String fallbackCode) {
        static QueryUnderstandingOutcome completed(Map<String, Object> result) {
            return new QueryUnderstandingOutcome(true, Map.copyOf(result), null);
        }
        static QueryUnderstandingOutcome fallback(String code) {
            return new QueryUnderstandingOutcome(false, Map.of(), code);
        }
    }
}
