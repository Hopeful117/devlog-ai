package com.hopeful117.devlogai.storycontextanalysis.usecase;

import com.hopeful117.devlogai.ai.task.dto.response.AiTaskResponse;
import com.hopeful117.devlogai.ai.task.entity.AiTaskStatus;
import com.hopeful117.devlogai.ai.task.service.AiTaskService;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextAnalysisQueryService;
import com.hopeful117.devlogai.queryunderstanding.service.QueryUnderstandingExecutionService;
import com.hopeful117.devlogai.storycontextanalysis.usecase.StoryContextDigestService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import tools.jackson.databind.ObjectMapper;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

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

    @Autowired
    public DevLogStoryAgentService(
            AnalyzeStoryContextUseCase analyzeStoryContextUseCase,
            AiTaskService aiTaskService,
            StoryContextAnalysisQueryService analysisQueryService,
            ObjectMapper objectMapper,
            QueryUnderstandingExecutionService queryUnderstanding,
            StoryContextDigestService digestService) {
        this.analyzeStoryContextUseCase = analyzeStoryContextUseCase;
        this.aiTaskService = aiTaskService;
        this.analysisQueryService = analysisQueryService;
        this.objectMapper = objectMapper;
        this.queryUnderstanding = queryUnderstanding;
        this.digestService = digestService;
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
        Map<String, Object> guidance = withNaturalIntent(request);
        PreparedStoryContext prepared = request.revision() == null
                ? analyzeStoryContextUseCase.prepare(
                        request.projectSlug(),
                        request.storyId(),
                        STORY_CONTEXT_ANALYSIS_INTENT,
                        request.files(),
                        request.question())
                : analyzeStoryContextUseCase.prepare(
                        request.projectSlug(),
                        request.storyId(),
                        STORY_CONTEXT_ANALYSIS_INTENT,
                        request.files(),
                        request.question(),
                        request.revision());
        if (queryUnderstanding != null && digestService != null) {
            String questionDigest = digestService.sha256(request.question());
            String requestDigest = digestService.sha256(digestService.canonicalJson(Map.of(
                    "projectSlug", request.projectSlug(),
                    "storyId", request.storyId() == null ? "" : request.storyId().toString(),
                    "intent", request.intent(),
                    "files", request.files(),
                    "question", request.question())));
            String idempotencyHash = request.idempotencyKey() == null
                    ? null : digestService.sha256(request.idempotencyKey());
            String scopeHash = request.idempotencyKey() == null ? null
                    : digestService.sha256(digestService.canonicalJson(Map.of(
                    "operation", "query-understanding",
                    "projectSlug", request.projectSlug(),
                    "principalId", principal.principalId())));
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
                    idempotencyHash, scopeHash, principal);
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
                request.idempotencyKey(), principal);

        AiTaskResponse task = aiTaskService.getById(taskId);
        if (task.id() == null || !taskId.equals(task.id())) {
            throw new IllegalStateException("AI task identity changed while reading Story Context execution");
        }
        Map<String, Object> result = result(task);
        Map<String, Object> diagnostics = diagnostics(task);

        return new DevLogStoryAgentExecution(
                task.status(),
                task.id(),
                task.id(),
                result,
                diagnostics);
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
