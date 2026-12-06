package com.hopeful117.devlogai.storycontextanalysis.service;

import com.hopeful117.devlogai.ai.engine.dto.AiInteractionTraceRequest;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultError;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultAcknowledgement;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultRequest;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultStatus;
import com.hopeful117.devlogai.ai.engine.exception.InvalidAiTaskResultException;
import com.hopeful117.devlogai.ai.engine.service.AiTaskResultService;
import com.hopeful117.devlogai.ai.task.repository.AiTaskRepository;
import com.hopeful117.devlogai.ai.task.entity.AiTask;
import com.hopeful117.devlogai.ai.task.entity.AiTaskStatus;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import org.junit.jupiter.api.Test;

import java.time.Instant;
import java.util.Collections;
import java.util.List;
import java.util.UUID;
import java.util.Map;
import java.util.Optional;
import tools.jackson.databind.ObjectMapper;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.mock;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class StoryContextAgentCallbackFacadeTest {
    @Test
    void temporalCallbackAfterDeadlineIsRefusedBeforeResultHandling() {
        Instant deadline = Instant.parse("2025-12-15T00:00:00Z");
        AiTask task = temporalTask(deadline, UUID.randomUUID());
        AiTaskRepository repository = mock(AiTaskRepository.class);
        AiTaskResultService resultService = mock(AiTaskResultService.class);
        when(repository.findByIdForUpdate(task.getId())).thenReturn(Optional.of(task));
        var facade = new StoryContextAgentCallbackFacade(
                repository, resultService, mock(StoryContextAgentMetrics.class), mock(ObjectMapper.class));
        var request = new AiTaskResultRequest(
                task.getCorrelationId(), "job", AiTaskResultStatus.FAILED, deadline.minusSeconds(1),
                List.of(), new AiTaskResultError("MODEL_ERROR", "Late"), null, null, null, List.of());

        assertThrows(ConflictException.class, () -> facade.callback(task.getId(), request));
        verifyNoInteractions(resultService);
    }

    @Test
    void logicalTimeoutCanPersistFailedUnknownOutputButCannotCompleteWithIt() {
        AiTask task = temporalTask(Instant.now().plusSeconds(60), UUID.randomUUID());
        AiTaskRepository repository = mock(AiTaskRepository.class);
        AiTaskResultService resultService = mock(AiTaskResultService.class);
        when(repository.findByIdForUpdate(task.getId())).thenReturn(Optional.of(task));
        var facade = new StoryContextAgentCallbackFacade(
                repository, resultService, mock(StoryContextAgentMetrics.class), mock(ObjectMapper.class));
        String expired = "INVESTIGATION_LOGICAL_DEADLINE_EXCEEDED";
        Instant now = Instant.now();
        var trace = new AiInteractionTraceRequest(
                UUID.randomUUID(), 1, "INITIAL_GENERATION", "NORMAL", "openai", "model",
                "intent", "v1", "prompt", now.minusMillis(15), now, 15, "PROVIDER_FAILED",
                "PROVIDER_ERROR", expired, null, "0".repeat(64), "1".repeat(64), 0, 0, 0, 0,
                "2".repeat(64), null, null, null, null, null, null, null, null, null, null,
                "PROVIDER", null, null, "UNKNOWN", "UNKNOWN");
        var completed = new AiTaskResultRequest(
                task.getCorrelationId(), "job", AiTaskResultStatus.COMPLETED, now, List.of(),
                null, null, null, null, null, List.of(trace), "COMPLETED", 1, 15L, null);
        assertThrows(ConflictException.class, () -> facade.callback(task.getId(), completed));
        verifyNoInteractions(resultService);

        var failed = new AiTaskResultRequest(
                task.getCorrelationId(), "job", AiTaskResultStatus.FAILED, now, List.of(),
                new AiTaskResultError(expired, "Local deadline"), null, null, null, null,
                List.of(trace), "BUDGET_EXHAUSTED", 1, 15L, null);
        when(resultService.handle(task.getCorrelationId(), failed)).thenReturn(
                new AiTaskResultAcknowledgement(task.getCorrelationId(), true, false, AiTaskStatus.FAILED, 0));
        facade.callback(task.getId(), failed);

        assertEquals("UNKNOWN", task.getInvestigationState().get("providerOutputMeasurementStatus"));
        assertEquals(15L, ((Map<?, ?>) task.getInvestigationState().get("usage")).get("elapsedMillis"));
    }

    @Test
    void temporalSkipAllowsFinalWithoutInventingACoreDispatch() {
        UUID executionId = UUID.randomUUID();
        AiTask task = temporalTask(Instant.now().plusSeconds(60), executionId);
        AiTaskRepository repository = mock(AiTaskRepository.class);
        AiTaskResultService resultService = mock(AiTaskResultService.class);
        when(repository.findByIdForUpdate(task.getId())).thenReturn(Optional.of(task));
        var facade = new StoryContextAgentCallbackFacade(
                repository, resultService, mock(StoryContextAgentMetrics.class), mock(ObjectMapper.class));
        var protocol = Map.<String, Object>of(
                "contractVersion", "story-context-investigation-trace/v2",
                "aiTaskId", task.getId().toString(), "executionId", executionId.toString(),
                "correlationId", task.getCorrelationId().toString(),
                "events", List.of(
                        Map.of("sequence", 0, "eventType", "ACTION_PROPOSED",
                                "actionId", "proposal", "capability", "SEARCH_EVIDENCE"),
                        Map.of("sequence", 1, "eventType", "ACTION_SKIPPED",
                                "actionId", "proposal", "capability", "SEARCH_EVIDENCE",
                                "stopReason", "BUDGET_EXHAUSTED"),
                        Map.of("sequence", 2, "eventType", "FINAL", "stopReason", "BUDGET_EXHAUSTED")));
        var result = new AiTaskResultRequest(
                task.getCorrelationId(), "job", AiTaskResultStatus.COMPLETED, Instant.now(), List.of(),
                null, null, null, null, null, List.of(), "BUDGET_EXHAUSTED", 0, 0L, 0L, protocol);
        when(resultService.handle(task.getCorrelationId(), result)).thenReturn(
                new AiTaskResultAcknowledgement(task.getCorrelationId(), true, false, AiTaskStatus.COMPLETED, 0));
        facade.callback(task.getId(), result);

        assertEquals("RECEIVED", task.getInvestigationState().get("protocolTraceStatus"));
        assertEquals(protocol.get("events"), task.getInvestigationState().get("protocolEvents"));
    }

    private AiTask temporalTask(Instant deadline, UUID executionId) {
        AiTask task = new AiTask();
        task.setId(UUID.randomUUID());
        task.setCorrelationId(UUID.randomUUID());
        task.setStatus(AiTaskStatus.PROCESSING);
        task.setDeadlineAt(deadline);
        task.setContextSnapshot(Map.of("investigation", Map.of(
                "initialized", true, "protocolVersion", "story-context-agent-protocol/v3",
                "executionId", executionId.toString(),
                "budget", Map.of("maximumElapsedMillis", 60_000, "maximumProviderOutputTokens", 1_000),
                "temporalEnvelope", StoryContextTemporalEnvelope.metadata(
                        deadline.minusSeconds(120), deadline, null))));
        return task;
    }

    @Test
    void malformedInteractionTracesAreRejectedBeforeRepositoryOrPersistenceInteraction() {
        AiTaskRepository aiTaskRepository = mock(AiTaskRepository.class);
        AiTaskResultService aiTaskResultService = mock(AiTaskResultService.class);
        StoryContextAgentMetrics metrics = mock(StoryContextAgentMetrics.class);
        StoryContextAgentCallbackFacade facade = new StoryContextAgentCallbackFacade(
                aiTaskRepository, aiTaskResultService, metrics, mock(ObjectMapper.class));
        AiTaskResultRequest request = new AiTaskResultRequest(
                UUID.randomUUID(), "job-42", AiTaskResultStatus.FAILED, Instant.now(), List.of(),
                new AiTaskResultError("MODEL_ERROR", "Provider failed"), null, null, null,
                Collections.singletonList((AiInteractionTraceRequest) null));

        assertThrows(InvalidAiTaskResultException.class,
                () -> facade.callback(UUID.randomUUID(), request));

        verifyNoInteractions(aiTaskRepository, aiTaskResultService, metrics);
    }

    @Test
    void finalProviderOutputAndElapsedAreChargedBeforeCompletedCallback() {
        AiTaskRepository repository = mock(AiTaskRepository.class);
        AiTaskResultService resultService = mock(AiTaskResultService.class);
        AiTask task = new AiTask();
        UUID taskId = UUID.randomUUID();
        task.setId(taskId);
        task.setCorrelationId(UUID.randomUUID());
        task.setStatus(AiTaskStatus.PROCESSING);
        task.setContextSnapshot(new java.util.LinkedHashMap<>(Map.of(
                "investigation", Map.of("initialized", true,
                        "usage", Map.of("steps", 1, "retrievalCalls", 1, "evidenceItems", 0,
                                "bytes", 0, "tokens", 0, "elapsedMillis", 9,
                                "providerOutputTokens", 4),
                        "budget", Map.of("maximumProviderOutputTokens", 5,
                                "maximumElapsedMillis", 10)))));
        when(repository.findByIdForUpdate(taskId)).thenReturn(Optional.of(task));
        AiInteractionTraceRequest trace = new AiInteractionTraceRequest(
                UUID.randomUUID(), 1, "FINAL_GENERATION", "NORMAL", "openai", "model",
                "intent", "v1", "prompt", Instant.now(), Instant.now(), 2, "SUCCEEDED",
                null, null, null, "0".repeat(64), "1".repeat(64), 0, 0, 0, 0,
                "2".repeat(64), 1, 2, 3, null, null, null, null, null, null, null,
                "PROVIDER", "COMPLETED", null, "tokens", "EXACT");
        AiTaskResultRequest request = new AiTaskResultRequest(
                task.getCorrelationId(), "job", AiTaskResultStatus.COMPLETED, Instant.now(),
                List.of(), null, null, null, null, List.of(trace));

        StoryContextAgentCallbackFacade facade = new StoryContextAgentCallbackFacade(
                repository, resultService, mock(StoryContextAgentMetrics.class), mock(ObjectMapper.class));

        assertThrows(com.hopeful117.devlogai.shared.exception.ConflictException.class,
                () -> facade.callback(taskId, request));
        verifyNoInteractions(resultService);
    }

    @Test
    void malformedProtocolEventCorrelationIsRejectedBeforeResultPersistence() {
        AiTaskRepository repository = mock(AiTaskRepository.class);
        AiTaskResultService resultService = mock(AiTaskResultService.class);
        UUID taskId = UUID.randomUUID();
        UUID correlationId = UUID.randomUUID();
        UUID executionId = UUID.randomUUID();
        AiTask task = new AiTask();
        task.setId(taskId);
        task.setCorrelationId(correlationId);
        task.setStatus(AiTaskStatus.PROCESSING);
        task.setInvestigationState(new java.util.LinkedHashMap<>(Map.of(
                "executionId", executionId.toString(),
                "actions", List.of(Map.of("actionId", "action-1")))));
        when(repository.findByIdForUpdate(taskId)).thenReturn(Optional.of(task));
        Map<String, Object> protocol = Map.of(
                "contractVersion", "story-context-investigation-trace/v1",
                "aiTaskId", taskId.toString(),
                "executionId", executionId.toString(),
                "correlationId", correlationId.toString(),
                "events", List.of(
                        Map.of("sequence", 0, "eventType", "ACTION_DISPATCHED",
                                "actionId", "action-1", "capability", "READ_EVIDENCE_RANGE"),
                        Map.of("sequence", 2, "eventType", "FINAL", "stopReason", "COMPLETED")));
        AiTaskResultRequest request = new AiTaskResultRequest(
                correlationId, "job", AiTaskResultStatus.COMPLETED, Instant.now(),
                List.of(), null, null, null, null, null, List.of(),
                "COMPLETED", 0, 0L, 0L, protocol);
        when(resultService.handle(correlationId, request)).thenReturn(
                new AiTaskResultAcknowledgement(correlationId, true, false, AiTaskStatus.COMPLETED, 0));
        StoryContextAgentCallbackFacade facade = new StoryContextAgentCallbackFacade(
                repository, resultService, mock(StoryContextAgentMetrics.class), mock(ObjectMapper.class));

        facade.callback(taskId, request);

        org.junit.jupiter.api.Assertions.assertEquals("INCOMPLETE",
                task.getInvestigationState().get("protocolTraceStatus"));
        org.junit.jupiter.api.Assertions.assertEquals(List.of(),
                task.getInvestigationState().get("protocolEvents"));
    }

    @Test
    void recoveredInvestigationProtocolPersistsCorrelatedCoreRejection() {
        AiTaskRepository repository = mock(AiTaskRepository.class);
        AiTaskResultService resultService = mock(AiTaskResultService.class);
        UUID taskId = UUID.randomUUID();
        UUID correlationId = UUID.randomUUID();
        UUID executionId = UUID.randomUUID();
        AiTask task = new AiTask();
        task.setId(taskId);
        task.setCorrelationId(correlationId);
        task.setStatus(AiTaskStatus.PROCESSING);
        task.setInvestigationState(new java.util.LinkedHashMap<>(Map.of(
                "executionId", executionId.toString(),
                "actions", List.of(Map.of("actionId", "action-1"), Map.of("actionId", "action-2")))));
        when(repository.findByIdForUpdate(taskId)).thenReturn(Optional.of(task));
        Map<String, Object> protocol = Map.of(
                "contractVersion", "story-context-investigation-trace/v1",
                "aiTaskId", taskId.toString(),
                "executionId", executionId.toString(),
                "correlationId", correlationId.toString(),
                "events", List.of(
                        Map.of("sequence", 0, "eventType", "PLAN"),
                        Map.of("sequence", 1, "eventType", "ACTION_DISPATCHED",
                                "actionId", "action-1", "capability", "SEARCH_EVIDENCE"),
                        Map.of("sequence", 2, "eventType", "ACTION_REJECTED",
                                "actionId", "action-1", "capability", "SEARCH_EVIDENCE",
                                "rejectionCode", "PATH_OUT_OF_SCOPE"),
                        Map.of("sequence", 3, "eventType", "ACTION_DISPATCHED",
                                "actionId", "action-2", "capability", "SEARCH_EVIDENCE"),
                        Map.of("sequence", 4, "eventType", "FINAL", "stopReason", "COMPLETED")));
        AiTaskResultRequest request = new AiTaskResultRequest(
                correlationId, "job", AiTaskResultStatus.COMPLETED, Instant.now(),
                List.of(), null, null, null, null, null, List.of(),
                "COMPLETED", 3, 0L, 0L, protocol);
        when(resultService.handle(correlationId, request)).thenReturn(
                new AiTaskResultAcknowledgement(correlationId, true, false, AiTaskStatus.COMPLETED, 0));
        StoryContextAgentCallbackFacade facade = new StoryContextAgentCallbackFacade(
                repository, resultService, mock(StoryContextAgentMetrics.class), mock(ObjectMapper.class));

        facade.callback(taskId, request);

        org.junit.jupiter.api.Assertions.assertEquals("RECEIVED",
                task.getInvestigationState().get("protocolTraceStatus"));
        List<Map<String, Object>> events = (List<Map<String, Object>>) task.getInvestigationState()
                .get("protocolEvents");
        org.junit.jupiter.api.Assertions.assertEquals("PATH_OUT_OF_SCOPE", events.get(2).get("rejectionCode"));
    }

    @Test
    void acceptsV3DirectFinalTraceAndValidatesCumulativePromptBytes() {
        AiTaskRepository repository = mock(AiTaskRepository.class);
        AiTaskResultService resultService = mock(AiTaskResultService.class);
        UUID taskId = UUID.randomUUID();
        UUID correlationId = UUID.randomUUID();
        UUID executionId = UUID.randomUUID();
        AiTask task = new AiTask();
        task.setId(taskId);
        task.setCorrelationId(correlationId);
        task.setStatus(AiTaskStatus.PROCESSING);
        task.setContextSnapshot(new java.util.LinkedHashMap<>(Map.of(
                "investigation", Map.of(
                        "initialized", true, "protocolVersion", "story-context-agent-protocol/v3",
                        "executionId", executionId.toString(), "parentTaskId", taskId.toString(),
                        "budget", Map.of("maximumProviderOutputTokens", 1_000,
                                "maximumElapsedMillis", 60_000),
                        "usage", Map.of("steps", 0, "retrievalCalls", 0, "evidenceItems", 0,
                                "bytes", 0, "tokens", 0, "elapsedMillis", 0,
                                "providerOutputTokens", 0)))));
        task.setInvestigationState(new java.util.LinkedHashMap<>(Map.of(
                "initialized", true, "executionId", executionId.toString(), "actions", List.of(),
                "usage", Map.of("steps", 0, "retrievalCalls", 0, "evidenceItems", 0, "bytes", 0,
                        "tokens", 0, "elapsedMillis", 0, "providerOutputTokens", 0))));
        when(repository.findByIdForUpdate(taskId)).thenReturn(Optional.of(task));
        Map<String, Object> protocol = Map.of(
                "contractVersion", "story-context-investigation-trace/v2",
                "aiTaskId", taskId.toString(),
                "executionId", executionId.toString(),
                "correlationId", correlationId.toString(),
                "events", List.of(Map.of("sequence", 0, "eventType", "FINAL",
                        "stopReason", "SUFFICIENT_EVIDENCE")),
                "serializationAccounting", Map.of(
                        "measure", "SERIALIZED_PROMPT_UTF8_BYTES",
                        "measurementStatus", "MEASURED",
                        "perGeneration", List.of(125, 90),
                        "cumulative", 215),
                "attemptAccounting", Map.ofEntries(
                        Map.entry("logicalGenerations", Map.of("value", 0, "measurementStatus", "MEASURED")),
                        Map.entry("providerCalls", unknownMetric()),
                        Map.entry("providerRetries", unknownMetric()),
                        Map.entry("networkAttempts", unknownMetric()),
                        Map.entry("oauthRefreshAttempts", unknownMetric()),
                        Map.entry("callbackAttempts", unknownMetric()),
                        Map.entry("providerElapsedMillis", Map.of("value", 0, "measurementStatus", "MEASURED")),
                        Map.entry("coreActionRoundTripElapsedMillis",
                                Map.of("value", 0, "measurementStatus", "MEASURED")),
                        Map.entry("cumulativeElapsedMillis", unknownMetric()),
                        Map.entry("providerInputTokens", unknownMetric()),
                        Map.entry("providerOutputTokens", unknownMetric())));
        AiTaskResultRequest request = new AiTaskResultRequest(
                correlationId, "job", AiTaskResultStatus.COMPLETED, Instant.now(),
                List.of(), null, null, null, null, null, List.of(),
                "SUFFICIENT_EVIDENCE", 0, 0L, 0L, protocol);
        when(resultService.handle(correlationId, request)).thenReturn(
                new AiTaskResultAcknowledgement(correlationId, true, false, AiTaskStatus.COMPLETED, 0));
        StoryContextAgentCallbackFacade facade = new StoryContextAgentCallbackFacade(
                repository, resultService, mock(StoryContextAgentMetrics.class), mock(ObjectMapper.class));

        facade.callback(taskId, request);

        org.junit.jupiter.api.Assertions.assertEquals("story-context-investigation-trace/v2",
                task.getInvestigationState().get("protocolTraceVersion"));
        org.junit.jupiter.api.Assertions.assertEquals("RECEIVED",
                task.getInvestigationState().get("protocolTraceStatus"));
        org.junit.jupiter.api.Assertions.assertEquals(215,
                ((Map<?, ?>) task.getInvestigationState().get("serializationAccounting")).get("cumulative"));
        Map<?, ?> attemptAccounting = (Map<?, ?>) task.getInvestigationState().get("attemptAccounting");
        org.junit.jupiter.api.Assertions.assertEquals(
                unknownMetric(),
                attemptAccounting.get("callbackAttempts"));
        org.junit.jupiter.api.Assertions.assertEquals(
                unknownMetric(),
                attemptAccounting.get("providerCalls"));
    }

    private static Map<String, Object> unknownMetric() {
        Map<String, Object> metric = new java.util.LinkedHashMap<>();
        metric.put("value", null);
        metric.put("measurementStatus", "UNKNOWN");
        return metric;
    }

    @Test
    void q1AccountingMustMatchPersistedInteractionTraceCount() {
        AiTaskRepository repository = mock(AiTaskRepository.class);
        AiTaskResultService resultService = mock(AiTaskResultService.class);
        UUID taskId = UUID.randomUUID();
        UUID correlationId = UUID.randomUUID();
        Map<String, Object> budget = Map.of(
                "maxModelTurns", 8, "maxProviderCalls", 8,
                "maxToolOrActionOperations", 8, "maxReadBytesPerOperation", 64000,
                "maxReadTokensPerOperation", 8000, "maxWallClockSeconds", 120,
                "maxOutputTokensPerResponse", 32768);
        AiTask task = new AiTask();
        task.setId(taskId);
        task.setCorrelationId(correlationId);
        task.setStatus(AiTaskStatus.PROCESSING);
        task.setContextSnapshot(new java.util.LinkedHashMap<>(Map.of(
                "q1Evaluation", Map.of(
                        "contract", "devlog-ai-q1-technical-budgets-v1",
                        "technicalBudgets", budget))));
        when(repository.findByIdForUpdate(taskId)).thenReturn(Optional.of(task));
        Map<String, Object> accounting = Map.ofEntries(
                Map.entry("contract", "devlog-ai-q1-technical-budgets-v1"),
                Map.entry("budget", budget),
                Map.entry("modelTurns", 1), Map.entry("generations", 1),
                Map.entry("providerCalls", 1), Map.entry("providerRetries", 0),
                Map.entry("networkAttempts", 0), Map.entry("toolOrActionOperations", 0),
                Map.entry("providerOutputTokens", 0),
                Map.entry("providerOutputTokenMeasurement", "DETERMINISTIC_TEST_FIXTURE"),
                Map.entry("providerIdentity", "q1-scripted"),
                Map.entry("providerExecutionMode", "IN_PROCESS_TEST_DOUBLE"),
                Map.entry("elapsedMillis", 10));
        AiTaskResultRequest request = new AiTaskResultRequest(
                correlationId, "job", AiTaskResultStatus.FAILED, Instant.now(), List.of(),
                new AiTaskResultError("MODEL_ERROR", "bounded failure"),
                null, null, null, null, List.of(), null, null, null, null, null, accounting);
        StoryContextAgentCallbackFacade facade = new StoryContextAgentCallbackFacade(
                repository, resultService, mock(StoryContextAgentMetrics.class), mock(ObjectMapper.class));

        assertThrows(com.hopeful117.devlogai.shared.exception.ConflictException.class,
                () -> facade.callback(taskId, request));
        verifyNoInteractions(resultService);
    }

    @Test
    void persistsAccountingForTaskWithoutInvestigationAndLeavesSubmittedSnapshotUnchanged() {
        AiTaskRepository repository = mock(AiTaskRepository.class);
        AiTaskResultService resultService = mock(AiTaskResultService.class);
        UUID taskId = UUID.randomUUID();
        UUID correlationId = UUID.randomUUID();
        Map<String, Object> budget = Map.of(
                "maxModelTurns", 8, "maxProviderCalls", 8,
                "maxToolOrActionOperations", 8, "maxReadBytesPerOperation", 64000,
                "maxReadTokensPerOperation", 8000, "maxWallClockSeconds", 120,
                "maxOutputTokensPerResponse", 32768);
        Map<String, Object> q1Submission = Map.of(
                "contract", "devlog-ai-q1-technical-budgets-v1", "technicalBudgets", budget);
        Map<String, Object> snapshot = new java.util.LinkedHashMap<>(Map.of(
                "scope", Map.of("projectSlug", "project-a"),
                "submissionProof", Map.of("contextDigest", "a".repeat(64)),
                "q1Evaluation", q1Submission));
        Map<String, Object> snapshotBefore = new java.util.LinkedHashMap<>(snapshot);
        AiTask task = new AiTask();
        task.setId(taskId);
        task.setCorrelationId(correlationId);
        task.setStatus(AiTaskStatus.PROCESSING);
        task.setContextSnapshot(snapshot);
        when(repository.findByIdForUpdate(taskId)).thenReturn(Optional.of(task));
        AiTaskResultAcknowledgement acknowledgement = new AiTaskResultAcknowledgement(
                correlationId, true, false, AiTaskStatus.FAILED, 0);
        when(resultService.handle(eq(correlationId), any(AiTaskResultRequest.class)))
                .thenReturn(acknowledgement);

        Map<String, Object> accounting = new java.util.LinkedHashMap<>();
        accounting.put("contract", "devlog-ai-q1-technical-budgets-v1");
        accounting.put("budget", budget);
        accounting.put("modelTurns", 0);
        accounting.put("generations", 0);
        accounting.put("providerCalls", 0);
        accounting.put("providerRetries", 0);
        accounting.put("networkAttempts", 0);
        accounting.put("toolOrActionOperations", 0);
        accounting.put("providerOutputTokens", null);
        accounting.put("providerOutputTokenMeasurement", "UNKNOWN");
        accounting.put("providerIdentity", "q1-scripted");
        accounting.put("providerExecutionMode", "IN_PROCESS_TEST_DOUBLE");
        accounting.put("elapsedMillis", 0);
        AiTaskResultRequest request = new AiTaskResultRequest(
                correlationId, "job", AiTaskResultStatus.FAILED, Instant.now(), List.of(),
                new AiTaskResultError("MODEL_ERROR", "bounded failure"),
                null, null, null, null, List.of(), null, null, null, null, null, accounting);
        StoryContextAgentCallbackFacade facade = new StoryContextAgentCallbackFacade(
                repository, resultService, mock(StoryContextAgentMetrics.class), mock(ObjectMapper.class));

        facade.callback(taskId, request);

        org.junit.jupiter.api.Assertions.assertEquals(snapshotBefore, task.getContextSnapshot());
        org.junit.jupiter.api.Assertions.assertEquals(accounting,
                task.getInvestigationState().get("q1EvaluationAccounting"));
        org.junit.jupiter.api.Assertions.assertFalse(task.getInvestigationState().containsKey("initialized"));
        org.junit.jupiter.api.Assertions.assertFalse(task.getInvestigationState().containsKey("executionId"));
        org.junit.jupiter.api.Assertions.assertFalse(task.getInvestigationState().containsKey("actions"));
        org.mockito.Mockito.verify(repository).save(task);
    }

    @Test
    void invalidAccountingCannotReplacePreviouslyAcceptedTaskAccounting() {
        AiTaskRepository repository = mock(AiTaskRepository.class);
        AiTaskResultService resultService = mock(AiTaskResultService.class);
        UUID taskId = UUID.randomUUID();
        UUID correlationId = UUID.randomUUID();
        Map<String, Object> previous = Map.of("providerCalls", 2, "providerOutputTokens", 11);
        AiTask task = new AiTask();
        task.setId(taskId);
        task.setCorrelationId(correlationId);
        task.setStatus(AiTaskStatus.PROCESSING);
        task.setInvestigationState(new java.util.LinkedHashMap<>(Map.of(
                "q1EvaluationAccounting", previous)));
        task.setContextSnapshot(Map.of("q1Evaluation", Map.of(
                "contract", "devlog-ai-q1-technical-budgets-v1",
                "technicalBudgets", Map.of("maxModelTurns", 1))));
        when(repository.findByIdForUpdate(taskId)).thenReturn(Optional.of(task));
        Map<String, Object> invalid = Map.ofEntries(
                Map.entry("contract", "devlog-ai-q1-technical-budgets-v1"),
                Map.entry("budget", Map.of("maxModelTurns", 999)),
                Map.entry("modelTurns", 0), Map.entry("generations", 0),
                Map.entry("providerCalls", 0), Map.entry("providerRetries", 0),
                Map.entry("networkAttempts", 0), Map.entry("toolOrActionOperations", 0),
                Map.entry("providerOutputTokenMeasurement", "UNKNOWN"),
                Map.entry("providerIdentity", "q1-scripted"),
                Map.entry("providerExecutionMode", "IN_PROCESS_TEST_DOUBLE"),
                Map.entry("elapsedMillis", 0));
        AiTaskResultRequest request = new AiTaskResultRequest(
                correlationId, "job", AiTaskResultStatus.FAILED, Instant.now(), List.of(),
                new AiTaskResultError("MODEL_ERROR", "bounded failure"),
                null, null, null, null, List.of(), null, null, null, null, null, invalid);
        StoryContextAgentCallbackFacade facade = new StoryContextAgentCallbackFacade(
                repository, resultService, mock(StoryContextAgentMetrics.class), mock(ObjectMapper.class));

        assertThrows(com.hopeful117.devlogai.shared.exception.ConflictException.class,
                () -> facade.callback(taskId, request));

        org.junit.jupiter.api.Assertions.assertEquals(previous,
                task.getInvestigationState().get("q1EvaluationAccounting"));
        verifyNoInteractions(resultService);
        org.mockito.Mockito.verify(repository, org.mockito.Mockito.never()).save(task);
    }
}
