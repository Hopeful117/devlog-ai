package com.hopeful117.devlogai.storycontextanalysis.usecase;

import com.hopeful117.devlogai.ai.task.dto.response.AiTaskResponse;
import com.hopeful117.devlogai.ai.task.entity.AiTaskStatus;
import com.hopeful117.devlogai.ai.task.service.AiTaskService;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResponse;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextAnalysisQueryService;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextOperationService;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import tools.jackson.databind.ObjectMapper;

import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.time.Instant;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class DevLogStoryAgentServiceTest {

    @Mock
    private AnalyzeStoryContextUseCase analyzeStoryContextUseCase;
    @Mock
    private AiTaskService aiTaskService;
    @Mock
    private StoryContextAnalysisQueryService analysisQueryService;
    @Mock
    private StoryContextOperationService operationService;
    @Mock
    private StoryContextDigestService digestService;

    private final ObjectMapper objectMapper = new ObjectMapper();

    @Test
    void submitsOnceAndReturnsProcessingExecutionWithoutResult() {
        UUID taskId = UUID.randomUUID();
        DevLogStoryAgentRequest request = request();
        when(analyzeStoryContextUseCase.prepare("project", null,
                "engineering-story-context-analysis", List.of("README.md"), "question"))
                .thenReturn(mock(PreparedStoryContext.class));
        when(analyzeStoryContextUseCase.executePrepared(any(),
                eq(Map.of("focus", "question")), eq("key"), any(), eq(null), any()))
                .thenReturn(taskId);
        when(aiTaskService.getById(taskId)).thenReturn(task(taskId, AiTaskStatus.PROCESSING));
        when(digestService.canonicalJson(any())).thenReturn("canonical");
        when(digestService.sha256(any())).thenReturn("hash");
        StoryContextOperationService.Operation operation = operation("RESERVED", null, "NOT_STARTED");
        when(operationService.acquire(any(), any(), any(), any(), any(), any(), any()))
                .thenReturn(new StoryContextOperationService.AcquireResult("OWNED", operation, null));
        when(operationService.read(operation.operationId()))
                .thenReturn(operation("SUBMITTED", taskId, "ACCEPTED", operation.operationId()));

        DevLogStoryAgentExecution execution = serviceWithOperation().execute(request, principal());

        assertEquals(AiTaskStatus.PROCESSING, execution.status());
        assertEquals(Map.of(), execution.result());
        assertEquals("PROCESSING", execution.diagnostics().get("status"));
        assertEquals(operation.operationId().toString(), execution.diagnostics().get("operationId"));
        verify(analyzeStoryContextUseCase).prepare("project", null,
                "engineering-story-context-analysis", List.of("README.md"), "question");
        verify(analyzeStoryContextUseCase).executePrepared(any(),
                eq(Map.of("focus", "question")), eq("key"), eq(principal()), eq(null), any());
        verify(operationService).acquire(any(), any(), any(), any(), any(), any(), any());
        verifyNoInteractions(analysisQueryService);
    }

    @Test
    void aFailedContextPreparationSubmitsNoTask() {  // Story 0325 D3
        when(digestService.canonicalJson(any())).thenReturn("canonical");
        when(digestService.sha256(any())).thenReturn("hash");
        StoryContextOperationService.Operation operation = operation("RESERVED", null, "NOT_STARTED");
        when(operationService.acquire(any(), any(), any(), any(), any(), any(), any()))
                .thenReturn(new StoryContextOperationService.AcquireResult("OWNED", operation, null));
        when(operationService.read(operation.operationId())).thenReturn(operation);
        when(analyzeStoryContextUseCase.prepare(any(), any(), any(), any(), any()))
                .thenThrow(new IllegalStateException("fetch failed"));

        org.junit.jupiter.api.Assertions.assertThrows(IllegalStateException.class,
                () -> serviceWithOperation().execute(request(), principal()));

        verify(analyzeStoryContextUseCase, never()).executePrepared(
                any(), any(), any(), any(), any(), any());
    }

    @Test
    void sameOperationReplayReturnsExistingTaskBeforeQueryUnderstandingOrSubmission() {
        UUID taskId = UUID.randomUUID();
        when(digestService.canonicalJson(any())).thenReturn("canonical");
        when(digestService.sha256(any())).thenReturn("hash");
        StoryContextOperationService.Operation operation = operation("SUBMITTED", taskId, "ACCEPTED");
        when(operationService.acquire(any(), any(), any(), any(), any(), any(), any()))
                .thenReturn(new StoryContextOperationService.AcquireResult("REPLAY", operation, null));
        when(aiTaskService.getById(taskId)).thenReturn(task(taskId, AiTaskStatus.PROCESSING));

        DevLogStoryAgentExecution execution = serviceWithOperation().execute(request(), principal());

        assertEquals(taskId, execution.aiTaskId());
        assertEquals(operation.operationId().toString(), execution.diagnostics().get("operationId"));
        verify(analyzeStoryContextUseCase, never()).prepare(any(), any(), any(), any(), any());
        verify(analyzeStoryContextUseCase, never()).executePrepared(
                any(), any(), any(), any(), any(), any());
        verify(operationService, never()).dispatchAccepted(any());
    }

    @Test
    void readsCompletedAnalysisAndPreservesDigests() {
        UUID taskId = UUID.randomUUID();
        AiTaskResponse task = task(taskId, AiTaskStatus.COMPLETED);
        when(analyzeStoryContextUseCase.prepare(any(), any(),
                eq("engineering-story-context-analysis"), any(), eq("question")))
                .thenReturn(mock(PreparedStoryContext.class));
        when(analyzeStoryContextUseCase.executePrepared(any(),
                eq(Map.of("focus", "question")), any(), any(), eq(null), any())).thenReturn(taskId);
        when(aiTaskService.getById(taskId)).thenReturn(task);
        when(analysisQueryService.findResponseByAiTaskId(taskId))
                .thenReturn(java.util.Optional.of(new StoryContextAnalysisResponse(null, Map.of())));

        DevLogStoryAgentExecution execution = service().execute(request(), principal());

        assertTrue(execution.result().containsKey("analysis"));
        assertEquals("context", execution.result().get("contextDigest"));
        assertEquals("projection", execution.result().get("projectionDigest"));
    }

    private DevLogStoryAgentService service() {
        return new DevLogStoryAgentService(analyzeStoryContextUseCase, aiTaskService,
                analysisQueryService, objectMapper);
    }

    private DevLogStoryAgentService serviceWithOperation() {
        return new DevLogStoryAgentService(analyzeStoryContextUseCase, aiTaskService,
                analysisQueryService, objectMapper, null, digestService, operationService);
    }

    private static StoryContextOperationService.Operation operation(
            String status, UUID taskId, String dispatchState) {
        return operation(status, taskId, dispatchState, UUID.randomUUID());
    }

    private static StoryContextOperationService.Operation operation(
            String status, UUID taskId, String dispatchState, UUID id) {
        return new StoryContextOperationService.Operation(
                id, "scope", "hash", status, taskId, null, dispatchState,
                UUID.randomUUID(), Instant.now().plusSeconds(600), 1, null, null);
    }

    private static DevLogStoryAgentRequest request() {
        return new DevLogStoryAgentRequest("project", null, "engineering-story-context-analysis", "question", List.of("README.md"), Map.of(), "key");
    }

    private static AuthenticatedPrincipal principal() {
        return new AuthenticatedPrincipal("principal-1", PrincipalKind.HUMAN, "issuer");
    }

    private static AiTaskResponse task(UUID id, AiTaskStatus status) {
        return new AiTaskResponse(id, null, null, null, null, null, Map.of(), Map.of(),
                null, null, null, null, null, "context", "projection", Map.of(), null,
                null, status, Map.of(), null, 0, null, null, null, null, null, null);
    }
}
