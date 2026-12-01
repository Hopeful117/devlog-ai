package com.hopeful117.devlogai.storycontextanalysis.usecase;

import com.hopeful117.devlogai.ai.task.dto.response.AiTaskResponse;
import com.hopeful117.devlogai.ai.task.entity.AiTaskStatus;
import com.hopeful117.devlogai.ai.task.service.AiTaskService;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextAnalysisQueryService;
import com.hopeful117.devlogai.queryunderstanding.service.QueryUnderstandingExecutionService;
import com.hopeful117.devlogai.storycontextanalysis.usecase.StoryContextDigestService;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextOperationService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import tools.jackson.databind.ObjectMapper;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.time.Duration;
import java.time.Instant;
import java.util.UUID;

/**
 * Bounded, read-only application capability for a Story Context Agent run.
 * Context construction and AI submission remain owned by the existing use case.
 */
@Service
public class DevLogStoryAgentService implements DevLogStoryAgent {

    private static final String STORY_CONTEXT_ANALYSIS_INTENT = "engineering-story-context-analysis";

    private final AnalyzeStoryContextUseCase analyzeStoryContextUseCase;
    private final AiTaskService aiTaskService;
    private final StoryContextAnalysisQueryService analysisQueryService;
    private final ObjectMapper objectMapper;
    private final QueryUnderstandingExecutionService queryUnderstanding;
    private final StoryContextDigestService digestService;
    private final StoryContextOperationService operationService;

    @Autowired
    public DevLogStoryAgentService(
            AnalyzeStoryContextUseCase analyzeStoryContextUseCase,
            AiTaskService aiTaskService,
            StoryContextAnalysisQueryService analysisQueryService,
            ObjectMapper objectMapper,
            QueryUnderstandingExecutionService queryUnderstanding,
            StoryContextDigestService digestService,
            StoryContextOperationService operationService) {
        this.analyzeStoryContextUseCase = analyzeStoryContextUseCase;
        this.aiTaskService = aiTaskService;
        this.analysisQueryService = analysisQueryService;
        this.objectMapper = objectMapper;
        this.queryUnderstanding = queryUnderstanding;
        this.digestService = digestService;
        this.operationService = operationService;
    }

    public DevLogStoryAgentService(
            AnalyzeStoryContextUseCase analyzeStoryContextUseCase,
            AiTaskService aiTaskService,
            StoryContextAnalysisQueryService analysisQueryService,
            ObjectMapper objectMapper,
            QueryUnderstandingExecutionService queryUnderstanding,
            StoryContextDigestService digestService) {
        this(analyzeStoryContextUseCase, aiTaskService, analysisQueryService, objectMapper,
                queryUnderstanding, digestService, null);
    }

    public DevLogStoryAgentService(
            AnalyzeStoryContextUseCase analyzeStoryContextUseCase,
            AiTaskService aiTaskService,
            StoryContextAnalysisQueryService analysisQueryService,
            ObjectMapper objectMapper) {
        this(analyzeStoryContextUseCase, aiTaskService, analysisQueryService, objectMapper, null, null);
    }

    @Override
    public DevLogStoryAgentExecution execute(DevLogStoryAgentRequest request) {
        throw new IllegalStateException("authenticated principal is required for Story Agent execution");
    }

    public DevLogStoryAgentExecution execute(DevLogStoryAgentRequest request, AuthenticatedPrincipal principal) {
        if (principal == null) {
            throw new IllegalArgumentException("authenticated principal is required");
        }
        if (!STORY_CONTEXT_ANALYSIS_INTENT.equals(request.intent())) {
            throw new IllegalArgumentException("Unsupported Story Agent intent: " + request.intent());
        }
        analyzeStoryContextUseCase.authorizeAgentExecution(request.projectSlug(), principal);
        Map<String, Object> guidance = withNaturalIntent(request);
        StoryContextOperationService.Lease operationLease = null;
        StoryContextOperationService.Operation operation = null;
        if (operationService != null && digestService != null) {
            String operationDigest = operationDigest(request, guidance);
            String keyHash = request.idempotencyKey() == null
                    ? null : digestService.sha256(request.idempotencyKey());
            String scopeHash = request.idempotencyKey() == null ? null
                    : operationScope(request, principal);
            StoryContextOperationService.AcquireResult acquisition = operationService.acquire(
                    keyHash, scopeHash, operationDigest, request.confirmedAmbiguousOperationId(), UUID.randomUUID(),
                    Instant.now(), Duration.ofMinutes(10));
            operation = acquisition.operation();
            if (!acquisition.owned()) {
                if ("CONFIRMATION_REQUIRED".equals(acquisition.disposition())) {
                    return operationExecution(operation, null, true);
                }
                AiTaskResponse existingTask = operation.aiTaskId() == null
                        ? null : aiTaskService.getById(operation.aiTaskId());
                return operationExecution(operation, existingTask);
            }
            operationLease = operation.lease();
        }
        try {
        PreparedStoryContext prepared = request.revision() == null
                ? analyzeStoryContextUseCase.prepare(
                        request.projectSlug(), request.storyId(), STORY_CONTEXT_ANALYSIS_INTENT,
                        request.files(), request.question())
                : analyzeStoryContextUseCase.prepare(
                        request.projectSlug(), request.storyId(), STORY_CONTEXT_ANALYSIS_INTENT,
                        request.files(), request.question(), request.revision());
        if (queryUnderstanding != null && digestService != null) {
            String questionDigest = digestService.sha256(request.question());
            var revisionScope = prepared.canonicalContext().repositoryContext() == null
                    ? null : prepared.canonicalContext().repositoryContext().revisionScope();
            Map<String, Object> auxiliaryIdentity = new LinkedHashMap<>();
            auxiliaryIdentity.put("projectSlug", request.projectSlug());
            auxiliaryIdentity.put("storyId", request.storyId() == null ? "" : request.storyId().toString());
            auxiliaryIdentity.put("intent", request.intent());
            auxiliaryIdentity.put("files", request.files());
            auxiliaryIdentity.put("question", request.question());
            auxiliaryIdentity.put("guidance", guidance);
            auxiliaryIdentity.put("sourceId", revisionScope == null || revisionScope.sourceId() == null
                    ? "" : revisionScope.sourceId().toString());
            auxiliaryIdentity.put("revision",
                    StoryContextAgentProjectionV1.canonicalRevision(prepared.canonicalContext()));
            auxiliaryIdentity.put("revisionSource", revisionScope == null
                    || revisionScope.revisionSource() == null
                    ? "CORE_CANONICAL_CONTEXT" : revisionScope.revisionSource());
            String requestDigest = digestService.sha256(digestService.canonicalJson(auxiliaryIdentity));
            String idempotencyHash = request.idempotencyKey() == null
                    ? null : digestService.sha256(request.idempotencyKey());
            String scopeHash = request.idempotencyKey() == null ? null
                    : queryUnderstandingScope(request, principal);
            var queryOutcome = queryUnderstanding.execute(
                    prepared.project(), prepared.story(),
                    prepared.canonicalContext().repositoryContext() == null
                            || prepared.canonicalContext().repositoryContext().revisionScope() == null
                            ? null
                            : prepared.canonicalContext().repositoryContext().revisionScope().sourceId(),
                    StoryContextAgentProjectionV1.canonicalRevision(prepared.canonicalContext()),
                    prepared.canonicalContext().repositoryContext() == null
                            || prepared.canonicalContext().repositoryContext().revisionScope() == null
                            ? "CORE_CANONICAL_CONTEXT"
                            : prepared.canonicalContext().repositoryContext().revisionScope().revisionSource(),
                    request.question(), questionDigest, requestDigest,
                    idempotencyHash, scopeHash, principal, operationLease);
            if (operationLease != null && operation != null) {
                StoryContextOperationService.Operation linked = operationService.read(operation.operationId());
                if (linked.queryExecutionId() != null) {
                    operationService.auxiliaryCompleted(operationLease, linked.queryExecutionId());
                    operation = operationService.read(operation.operationId());
                }
            }
            if (queryOutcome.enriched()) {
                Object rawConcepts = queryOutcome.result().get("concepts");
                if (rawConcepts instanceof List<?> values) {
                    List<String> concepts = values.stream().filter(String.class::isInstance)
                            .map(String.class::cast).toList();
                    Object reformulation = queryOutcome.result().get("reformulation");
                    if (reformulation instanceof String value && !value.isBlank()) {
                        concepts = java.util.stream.Stream.concat(
                                        java.util.stream.Stream.of(value), concepts.stream())
                                .distinct().toList();
                    }
                    prepared = request.revision() == null
                            ? analyzeStoryContextUseCase.prepare(
                            request.projectSlug(), request.storyId(),
                            STORY_CONTEXT_ANALYSIS_INTENT, request.files(),
                            request.question(), concepts)
                            : analyzeStoryContextUseCase.prepare(
                            request.projectSlug(), request.storyId(),
                            STORY_CONTEXT_ANALYSIS_INTENT, request.files(),
                            request.question(), request.revision(), concepts);
                }
            }
        }
        var taskId = analyzeStoryContextUseCase.executePrepared(
                prepared,
                guidance,
                request.idempotencyKey(), principal, null,
                operationLease);
        AiTaskResponse task = aiTaskService.getById(taskId);
        if (task.id() == null || !taskId.equals(task.id())) {
            throw new IllegalStateException("AI task identity changed while reading Story Context execution");
        }
        Map<String, Object> result = result(task);
        Map<String, Object> diagnostics = diagnostics(task);

        if (operation != null && operationService != null) {
            return operationExecution(operationService.read(operation.operationId()), task);
        }
        return new DevLogStoryAgentExecution(
                task.status(),
                task.id(),
                task.id(),
                result,
                diagnostics);
        } catch (RuntimeException failure) {
            if (operationLease != null) {
                try {
                    StoryContextOperationService.Operation current =
                            operationService.read(operationLease.operationId());
                    if (!current.isTerminal()) {
                        boolean dispatchMayHaveStarted = "IN_FLIGHT".equals(current.dispatchState())
                                || "UNKNOWN".equals(current.dispatchState());
                        operationService.terminalize(operationLease,
                                dispatchMayHaveStarted ? "REMOTE_OUTCOME_UNKNOWN" : "FAILED",
                                dispatchMayHaveStarted
                                        ? "REMOTE_OUTCOME_UNKNOWN"
                                        : "STORY_CONTEXT_EXECUTION_FAILED");
                    }
                } catch (RuntimeException terminalizationFailure) {
                    failure.addSuppressed(terminalizationFailure);
                }
            }
            throw failure;
        }
    }

    private String operationDigest(
            DevLogStoryAgentRequest request, Map<String, Object> guidance) {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("projectSlug", request.projectSlug());
        values.put("storyId", request.storyId() == null ? null : request.storyId().toString());
        values.put("intent", request.intent());
        values.put("question", request.question());
        values.put("files", request.files());
        values.put("guidance", guidance);
        if (request.revision() != null) values.put("revision", request.revision());
        return digestService.sha256(digestService.canonicalJson(values));
    }

    private DevLogStoryAgentExecution operationExecution(
            StoryContextOperationService.Operation operation, AiTaskResponse task) {
        return operationExecution(operation, task, false);
    }

    private DevLogStoryAgentExecution operationExecution(
            StoryContextOperationService.Operation operation, AiTaskResponse task,
            boolean confirmationRequired) {
        Map<String, Object> result = task == null ? Map.of() : result(task);
        Map<String, Object> diagnostics = task == null
                ? new LinkedHashMap<>() : new LinkedHashMap<>(diagnostics(task));
        diagnostics.put("operationId", operation.operationId().toString());
        diagnostics.put("operationStatus", operation.status());
        if (operation.terminalReason() != null) {
            diagnostics.put("operationFailureCode", operation.terminalReason());
        }
        if ("REMOTE_OUTCOME_UNKNOWN".equals(operation.status())) {
            diagnostics.put("remoteOutcomeUnknown", true);
        }
        if (confirmationRequired) diagnostics.put("confirmationRequired", true);
        return new DevLogStoryAgentExecution(
                task == null ? statusForOperation(operation.status()) : task.status(),
                task == null ? null : task.id(),
                task == null ? null : task.id(),
                result,
                diagnostics);
    }

    private AiTaskStatus statusForOperation(String operationStatus) {
        return switch (operationStatus) {
            case "COMPLETED" -> AiTaskStatus.COMPLETED;
            case "TIMED_OUT" -> AiTaskStatus.TIMED_OUT;
            case "FAILED", "INTERRUPTED", "REMOTE_OUTCOME_UNKNOWN" -> AiTaskStatus.FAILED;
            default -> AiTaskStatus.CREATED;
        };
    }

    private String queryUnderstandingScope(
            DevLogStoryAgentRequest request, AuthenticatedPrincipal principal) {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("operation", "query-understanding");
        values.put("projectSlug", request.projectSlug());
        values.put("principalId", principal.principalId());
        values.put("principalKind", principal.kind().name());
        values.put("technicalActorId", principal.technicalActorId());
        values.put("delegationGrantId", principal.delegationGrantId());
        values.put("delegatedProjectId", principal.delegatedProjectId());
        values.put("delegatedScopes", principal.delegatedScopes());
        return digestService.sha256(digestService.canonicalJson(values));
    }

    private String operationScope(
            DevLogStoryAgentRequest request, AuthenticatedPrincipal principal) {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("operation", "story-context-agent");
        values.put("projectSlug", request.projectSlug());
        values.put("principalId", principal.principalId());
        values.put("principalKind", principal.kind().name());
        values.put("technicalActorId", principal.technicalActorId());
        values.put("delegationGrantId", principal.delegationGrantId());
        values.put("delegatedProjectId", principal.delegatedProjectId());
        values.put("delegatedScopes", principal.delegatedScopes());
        return digestService.sha256(digestService.canonicalJson(values));
    }

    private Map<String, Object> withNaturalIntent(DevLogStoryAgentRequest request) {
        Map<String, Object> guidance = new LinkedHashMap<>(request.guidance());
        guidance.put("focus", request.question());
        return guidance;
    }

    private Map<String, Object> result(AiTaskResponse task) {
        if (task.status() != AiTaskStatus.COMPLETED) {
            Map<String, Object> partial = new LinkedHashMap<>();
            putIfPresent(partial, task.contextSnapshot(), "scope");
            return partial;
        }

        return analysisQueryService.findResponseByAiTaskId(task.id())
                .map(response -> objectMapper.convertValue(response, Map.class))
                .map(value -> {
                    Map<String, Object> result = new LinkedHashMap<>();
                    result.put("analysis", value);
                    result.put("contextDigest", task.contextDigest());
                    result.put("projectionDigest", task.projectionDigest());
                    Map<String, Object> snapshot = task.contextSnapshot();
                    putIfPresent(result, snapshot, "scope");
                    putIfPresent(result, snapshot, "freshness");
                    putIfPresent(result, snapshot, "accounting");
                    return result;
                })
                .orElseThrow(() -> new IllegalStateException(
                        "Completed Story Context task has no persisted analysis result"));
    }

    private void putIfPresent(Map<String, Object> target, Map<String, Object> source, String key) {
        if (source != null && source.get(key) != null) {
            target.put(key, source.get(key));
        }
    }

    private Map<String, Object> diagnostics(AiTaskResponse task) {
        Map<String, Object> diagnostics = new LinkedHashMap<>();
        diagnostics.put("status", task.status().name());
        if (task.failureCode() != null) {
            diagnostics.put("failureCode", task.failureCode());
        }
        if (task.failureMessage() != null) {
            diagnostics.put("failureMessage", task.failureMessage());
        }
        return diagnostics;
    }
}
