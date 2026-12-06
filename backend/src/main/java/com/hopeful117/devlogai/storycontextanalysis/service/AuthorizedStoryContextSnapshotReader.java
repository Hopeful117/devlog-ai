package com.hopeful117.devlogai.storycontextanalysis.service;

import com.hopeful117.devlogai.ai.task.dto.response.AiTaskResponse;
import com.hopeful117.devlogai.ai.task.entity.AiTaskType;
import com.hopeful117.devlogai.ai.task.mapper.AiTaskMapper;
import com.hopeful117.devlogai.ai.task.repository.AiTaskRepository;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.ProjectRole;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class AuthorizedStoryContextSnapshotReader {
    private static final Duration SNAPSHOT_TTL = Duration.ofDays(30);
    private static final List<ProjectRole> READ_ROLES = List.of(
            ProjectRole.PROJECT_READER, ProjectRole.PROJECT_OWNER);

    private final AiTaskRepository aiTaskRepository;
    private final CoreProjectAuthorizationService authorizationService;
    private final AiTaskMapper aiTaskMapper;
    private final Clock clock;

    @Transactional(readOnly = true)
    public AiTaskResponse readStoryContextSnapshot(
        AuthenticatedPrincipal principal, UUID snapshotId) {
        authorize(principal, snapshotId);

        // Detailed materialization is deliberately after authentication, scope,
        // membership, and TTL checks.
        return aiTaskRepository.findById(snapshotId)
                .map(aiTaskMapper::toResponse)
                .orElseThrow(() -> notFound(snapshotId));
    }

    @Transactional(readOnly = true)
    public void authorize(AuthenticatedPrincipal principal, UUID snapshotId) {
        if (principal == null) {
            throw new com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException();
        }
        if (!principal.hasDelegatedScope("MCP_STORY_AGENT_READ_RESULT")) {
            throw notFound(snapshotId);
        }

        // This projection intentionally excludes all JSON snapshot columns.
        var identity = aiTaskRepository.findStoryContextSnapshotIdentity(snapshotId)
                .orElseThrow(() -> notFound(snapshotId));
        Instant expiryOrigin = identity.createdAt();
        if (identity.parentSnapshotId() != null) {
            expiryOrigin = aiTaskRepository.findStoryContextSnapshotIdentity(identity.parentSnapshotId())
                    .map(SnapshotIdentity::createdAt)
                    .orElse(null);
        }
        if (identity.taskType() != AiTaskType.STORY_CONTEXT_ANALYSIS
                || expiryOrigin == null
                || !authorizationService.isAuthorized(principal, identity.projectId(),
                "MCP_STORY_AGENT_READ_RESULT")
                || !clock.instant().isBefore(expiryOrigin.plus(SNAPSHOT_TTL))) {
            throw notFound(snapshotId);
        }
    }

    @Transactional(readOnly = true)
    public Map<String, Object> readInvestigationTrace(AuthenticatedPrincipal principal, UUID taskId) {
        authorize(principal, taskId);
        var task = aiTaskRepository.findById(taskId).orElseThrow(() -> notFound(taskId));
        Map<String, Object> state = stringMap(task.getInvestigationState());
        if (state.isEmpty() && task.getContextSnapshot() != null) {
            state = stringMap(task.getContextSnapshot().get("investigation"));
        }
        List<Map<String, Object>> actions = new java.util.ArrayList<>();
        for (Map<String, Object> action : mapList(state.get("actions")).stream().limit(100).toList()) {
            Map<String, Object> projected = new LinkedHashMap<>();
            for (String key : List.of("actionId", "kind", "outcome", "projectSlug", "revision",
                    "stopReason", "elapsedMillis", "evidenceCount", "evidenceReferences", "rejectionCode",
                    "argumentCapture", "querySha256", "queryUtf8Bytes", "path", "startLine", "endLine")) {
                if (action.containsKey(key)) projected.put(key, action.get(key));
            }
            projected.put("source", "CORE");
            projected.putIfAbsent("argumentCapture", "OMITTED_UNSAFE");
            projected.put("evidence", projectEvidence(action));
            actions.add(projected);
        }
        List<Map<String, Object>> protocolEvents = mapList(state.get("protocolEvents")).stream()
                .limit(256).map(event -> {
                    Map<String, Object> projected = new LinkedHashMap<>();
                    for (String key : List.of("sequence", "eventType", "actionId", "capability", "stopReason")) {
                        if (event.containsKey(key)) projected.put(key, event.get(key));
                    }
                    projected.put("source", "AI_ENGINE_OBSERVATION");
                    return projected;
                }).toList();
        boolean initialized = Boolean.TRUE.equals(state.get("initialized"));
        String traceStatus = "INCOMPLETE";
        if (!initialized && actions.isEmpty() && protocolEvents.isEmpty()) traceStatus = "NO_INVESTIGATION";
        else if (java.util.Set.of("story-context-investigation-trace/v1", "story-context-investigation-trace/v2")
                .contains(state.get("protocolTraceVersion"))
                && completeCorrelation(actions, protocolEvents)) traceStatus = "COMPLETE";
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("contractVersion", "core-investigation-trace/v1");
        response.put("aiTaskId", taskId);
        response.put("traceStatus", traceStatus);
        response.put("coreActions", actions);
        response.put("protocolEvents", protocolEvents);
        Map<String, Object> serializationAccounting = boundedMap(state.get("serializationAccounting"),
                List.of("measure", "measurementStatus", "perGeneration", "cumulative"));
        if (!serializationAccounting.isEmpty()) {
            serializationAccounting.put("source", "AI_ENGINE_OBSERVATION");
            response.put("serializationAccounting", serializationAccounting);
        }
        Map<String, Object> attemptAccounting = boundedMap(state.get("attemptAccounting"),
                List.of("logicalGenerations", "providerCalls", "providerRetries", "networkAttempts",
                        "oauthRefreshAttempts", "callbackAttempts", "providerElapsedMillis",
                        "coreActionRoundTripElapsedMillis", "cumulativeElapsedMillis",
                        "providerInputTokens", "providerOutputTokens"));
        if (!attemptAccounting.isEmpty()) {
            attemptAccounting.put("source", "AI_ENGINE_OBSERVATION");
            response.put("attemptAccounting", attemptAccounting);
        }
        if ("INCOMPLETE".equals(state.get("protocolTraceStatus"))) {
            response.put("traceIssue", state.get("protocolTraceIssue"));
        }
        response.put("budget", boundedMap(state.get("budget"),
                List.of("maximumSteps", "maximumRetrievalCalls", "maximumEvidenceItems", "maximumBytes",
                        "maximumTokens", "maximumProviderOutputTokens", "maximumElapsedMillis")));
        Map<String, Object> usage = boundedMap(state.get("usage"),
                List.of("retrievalCalls", "evidenceItems", "bytes", "tokens", "providerOutputTokens",
                        "elapsedMillis"));
        if ("UNKNOWN".equals(state.get("providerOutputMeasurementStatus"))) {
            usage.put("knownProviderOutputTokens", usage.remove("providerOutputTokens"));
            usage.put("providerOutputMeasurementStatus", "UNKNOWN");
        }
        response.put("usage", usage);
        Object accounting = task.getInvestigationState() == null ? null
                : task.getInvestigationState().get("q1EvaluationAccounting");
        // Read-only compatibility for tasks written before execution
        // accounting moved out of the submitted snapshot.
        if (accounting == null && task.getContextSnapshot() != null) {
            accounting = task.getContextSnapshot().get("q1EvaluationAccounting");
        }
        Map<String, Object> projectedAccounting = boundedMap(
                accounting,
                List.of("contract", "modelTurns", "generations", "providerCalls", "providerRetries",
                        "networkAttempts", "toolOrActionOperations", "providerOutputTokens",
                        "providerOutputTokenMeasurement", "providerIdentity", "providerExecutionMode",
                        "deadlineAt", "elapsedMillis", "budget"));
        if (!projectedAccounting.isEmpty()) {
            // These are callback-reported runtime observations validated and
            // persisted by Core, not independently measured Core metrics.
            projectedAccounting.put("source", "AI_ENGINE_OBSERVATION");
        }
        response.put("evaluationAccounting", projectedAccounting);
        response.put("stopReason", state.get("stopReason"));
        return response;
    }

    private boolean completeCorrelation(List<Map<String, Object>> actions, List<Map<String, Object>> events) {
        List<String> actionEvents = events.stream()
                .filter(event -> "ACTION_DISPATCHED".equals(event.get("eventType")))
                .map(event -> event.get("actionId") instanceof String id ? id : "")
                .toList();
        List<String> actionIds = actions.stream()
                .map(action -> action.get("actionId") instanceof String id ? id : "")
                .toList();
        if (events.isEmpty()) return false;
        String lastType = String.valueOf(events.getLast().get("eventType"));
        long finalCount = events.stream().filter(event -> "FINAL".equals(event.get("eventType"))).count();
        long terminalCount = events.stream().filter(event -> "TERMINAL".equals(event.get("eventType"))).count();
        return (lastType.equals("FINAL") || lastType.equals("TERMINAL"))
                && terminalCount <= 1 && finalCount <= 1 && terminalCount + finalCount >= 1
                && actionEvents.size() == actionIds.size()
                && new java.util.HashSet<>(actionEvents).equals(new java.util.HashSet<>(actionIds));
    }

    private List<Map<String, Object>> projectEvidence(Map<String, Object> action) {
        Object rawResult = action.get("result");
        Map<String, Object> result = stringMap(rawResult);
        Object rawEvidence = result.get("evidence");
        if (!(rawEvidence instanceof List<?> items)) return List.of();
        return items.stream().limit(50).map(item -> {
            Map<String, Object> evidence = stringMap(item);
            Map<String, Object> projected = new LinkedHashMap<>();
            for (String key : List.of("reference", "kind", "path", "revision", "sourceType",
                    "identifier", "trustTier", "citable", "startLine", "endLine")) {
                if (evidence.containsKey(key)) projected.put(key, evidence.get(key));
            }
            if (evidence.get("content") instanceof String content) {
                projected.put("contentSha256", sha256(content));
            }
            return projected;
        }).toList();
    }

    private String sha256(String value) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 is unavailable", exception);
        }
    }

    private Map<String, Object> boundedMap(Object value, List<String> allowed) {
        Map<String, Object> source = stringMap(value);
        Map<String, Object> result = new LinkedHashMap<>();
        allowed.forEach(key -> { if (source.containsKey(key)) result.put(key, source.get(key)); });
        return result;
    }

    private Map<String, Object> stringMap(Object value) {
        if (!(value instanceof Map<?, ?> raw)) return new LinkedHashMap<>();
        Map<String, Object> result = new LinkedHashMap<>();
        raw.forEach((key, item) -> { if (key instanceof String name) result.put(name, item); });
        return result;
    }

    private List<Map<String, Object>> mapList(Object value) {
        if (!(value instanceof List<?> items)) return List.of();
        return items.stream().map(this::stringMap).toList();
    }

    private EntityNotFoundException notFound(UUID snapshotId) {
        return new EntityNotFoundException("Story Context snapshot", snapshotId);
    }

}
