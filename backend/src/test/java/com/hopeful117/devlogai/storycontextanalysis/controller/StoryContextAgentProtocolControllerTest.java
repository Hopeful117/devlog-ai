package com.hopeful117.devlogai.storycontextanalysis.controller;

import com.hopeful117.devlogai.ai.engine.exception.AiTaskResultConflictException;
import com.hopeful117.devlogai.ai.task.service.AiTaskService;
import com.hopeful117.devlogai.ai.task.dto.response.AiTaskResponse;
import com.hopeful117.devlogai.ai.task.entity.AiTaskStatus;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.shared.exception.handler.GlobalExceptionHandler;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextAgentCallbackAuthenticator;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextAgentCallbackFacade;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextAgentMetrics;
import com.hopeful117.devlogai.storycontextanalysis.usecase.AnalyzeStoryContextUseCase;
import com.hopeful117.devlogai.storycontextanalysis.usecase.DevLogStoryAgentExecution;
import com.hopeful117.devlogai.storycontextanalysis.usecase.DevLogStoryAgentRequest;
import com.hopeful117.devlogai.storycontextanalysis.usecase.DevLogStoryAgentService;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import tools.jackson.databind.ObjectMapper;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.util.HexFormat;
import java.util.UUID;
import java.util.Optional;
import java.util.List;
import java.util.Map;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.verify;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class StoryContextAgentProtocolControllerTest {
    @Test
    void protocolSubmitUsesCanonicalStoryAgentOrchestration() throws Exception {
        UUID taskId = UUID.randomUUID();
        AuthenticatedPrincipal principal = mock(AuthenticatedPrincipal.class);
        AuthenticatedPrincipalResolver resolver = mock(AuthenticatedPrincipalResolver.class);
        DevLogStoryAgentService agentService = mock(DevLogStoryAgentService.class);
        AnalyzeStoryContextUseCase useCase = mock(AnalyzeStoryContextUseCase.class);
        AiTaskService taskService = mock(AiTaskService.class);
        AiTaskResponse task = mock(AiTaskResponse.class);
        when(resolver.resolve(any())).thenReturn(Optional.of(principal));
        when(agentService.execute(any(DevLogStoryAgentRequest.class), any()))
                .thenReturn(new DevLogStoryAgentExecution(
                        AiTaskStatus.PROCESSING, taskId, taskId, Map.of(), Map.of()));
        when(taskService.getById(taskId)).thenReturn(task);
        when(task.id()).thenReturn(taskId);
        when(task.status()).thenReturn(AiTaskStatus.PROCESSING);
        when(task.contextSnapshot()).thenReturn(Map.of());

        StoryContextAgentProtocolController controller = new StoryContextAgentProtocolController(
                useCase, mock(StoryContextAgentCallbackFacade.class),
                taskService, new StoryContextAgentCallbackAuthenticator("secret"),
                new StoryContextAgentMetrics(new SimpleMeterRegistry()), new ObjectMapper(),
                null, mock(com.hopeful117.devlogai.storycontextanalysis.service.AuthorizedStoryContextSnapshotReader.class),
                resolver, null, null, null, false);
        org.springframework.test.util.ReflectionTestUtils.setField(
                controller, "canonicalStoryAgentService", agentService);
        MockMvc mvc = MockMvcBuilders.standaloneSetup(controller)
                .setControllerAdvice(new GlobalExceptionHandler()).build();

        mvc.perform(post("/api/v1/story-context-agent/projects/project/tasks")
                        .queryParam("storyId", UUID.randomUUID().toString())
                        .header("Idempotency-Key", "stable-operation")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"intent\":\"engineering-story-context-analysis\",\"files\":[\"README.md\"],"
                                + "\"guidance\":{\"focus\":\"where is authorization enforced?\"}}"))
                .andExpect(status().isAccepted());

        org.mockito.ArgumentCaptor<DevLogStoryAgentRequest> request =
                org.mockito.ArgumentCaptor.forClass(DevLogStoryAgentRequest.class);
        verify(agentService).execute(request.capture(), org.mockito.ArgumentMatchers.eq(principal));
        assertEquals("where is authorization enforced?", request.getValue().question());
        assertEquals("stable-operation", request.getValue().idempotencyKey());
        verifyNoInteractions(useCase);
    }

    @Test
    void terminalPayloadConflictReachesConflictHandler() throws Exception {
        UUID taskId = UUID.randomUUID();
        String path = "/api/v1/story-context-agent/tasks/" + taskId + "/callback";
        String body = "{\"correlationId\":\"" + taskId
                + "\",\"status\":\"COMPLETED\",\"completedAt\":\"2026-09-27T00:00:00Z\",\"proposals\":[]}";
        StoryContextAgentCallbackFacade facade = mock(StoryContextAgentCallbackFacade.class);
        when(facade.callback(any(), any())).thenThrow(new AiTaskResultConflictException(
                "AI_TASK_RESULT_CONFLICT", null, "different terminal payload"));
        SimpleMeterRegistry registry = new SimpleMeterRegistry();
        MockMvc mvc = MockMvcBuilders.standaloneSetup(new StoryContextAgentProtocolController(
                mock(AnalyzeStoryContextUseCase.class), facade, mock(AiTaskService.class),
                new StoryContextAgentCallbackAuthenticator("secret"), new StoryContextAgentMetrics(registry),
                new ObjectMapper())).setControllerAdvice(new GlobalExceptionHandler()).build();

        mvc.perform(post(path).contentType(MediaType.APPLICATION_JSON).content(body)
                        .header("X-SCA-Signature", sign(path, body)))
                .andExpect(status().isConflict());
        assertEquals(1, registry.find("sca_operation_latency").tag("operation", "callback").timer().count());
    }

    @Test
    void malformedCallbackIsRejectedBeforeFacadeAndDoesNotMutate() throws Exception {
        UUID taskId = UUID.randomUUID();
        String path = "/api/v1/story-context-agent/tasks/" + taskId + "/callback";
        String body = "{\"correlationId\":\"" + taskId
                + "\",\"status\":\"COMPLETED\",\"completedAt\":\"2026-09-27T00:00:00Z\",\"proposals\":null}";
        StoryContextAgentCallbackFacade facade = mock(StoryContextAgentCallbackFacade.class);
        SimpleMeterRegistry registry = new SimpleMeterRegistry();
        MockMvc mvc = MockMvcBuilders.standaloneSetup(new StoryContextAgentProtocolController(
                mock(AnalyzeStoryContextUseCase.class), facade, mock(AiTaskService.class),
                new StoryContextAgentCallbackAuthenticator("secret"), new StoryContextAgentMetrics(registry),
                new ObjectMapper())).setControllerAdvice(new GlobalExceptionHandler()).build();

        mvc.perform(post(path).contentType(MediaType.APPLICATION_JSON).content(body)
                        .header("X-SCA-Signature", sign(path, body)))
                .andExpect(status().isBadRequest());

        verifyNoInteractions(facade);
        assertEquals(1, registry.find("sca_operation_latency").tag("operation", "callback").timer().count());
    }

    @Test
    void callbackAuthenticationFailureIsTimedExactlyOnce() throws Exception {
        UUID taskId = UUID.randomUUID();
        String path = "/api/v1/story-context-agent/tasks/" + taskId + "/callback";
        SimpleMeterRegistry registry = new SimpleMeterRegistry();
        MockMvc mvc = MockMvcBuilders.standaloneSetup(new StoryContextAgentProtocolController(
                mock(AnalyzeStoryContextUseCase.class), mock(StoryContextAgentCallbackFacade.class),
                mock(AiTaskService.class), new StoryContextAgentCallbackAuthenticator("secret"),
                new StoryContextAgentMetrics(registry), new ObjectMapper())).build();

        mvc.perform(post(path).contentType(MediaType.APPLICATION_JSON).content("{}"))
                .andExpect(status().isUnauthorized());

        assertEquals(1, registry.find("sca_operation_latency").tag("operation", "callback").timer().count());
    }

    @Test
    void snapshotWithoutAuthenticatedRequestPrincipalReturnsUnauthorized() throws Exception {
        SimpleMeterRegistry registry = new SimpleMeterRegistry();
        MockMvc mvc = MockMvcBuilders.standaloneSetup(new StoryContextAgentProtocolController(
                mock(AnalyzeStoryContextUseCase.class), mock(StoryContextAgentCallbackFacade.class),
                mock(AiTaskService.class), new StoryContextAgentCallbackAuthenticator("secret"),
                new StoryContextAgentMetrics(registry), new ObjectMapper(),
                mock(com.hopeful117.devlogai.storycontextanalysis.service.AuthorizedStoryContextSnapshotReader.class),
                new com.hopeful117.devlogai.authorization.RequestAuthenticatedPrincipalResolver()))
                .setControllerAdvice(new GlobalExceptionHandler()).build();

        mvc.perform(get("/api/v1/story-context-agent/tasks/{id}/snapshot", UUID.randomUUID()))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void resultWithoutAuthenticatedRequestPrincipalReturnsUnauthorized() throws Exception {
        SimpleMeterRegistry registry = new SimpleMeterRegistry();
        MockMvc mvc = MockMvcBuilders.standaloneSetup(new StoryContextAgentProtocolController(
                mock(AnalyzeStoryContextUseCase.class), mock(StoryContextAgentCallbackFacade.class),
                mock(AiTaskService.class), new StoryContextAgentCallbackAuthenticator("secret"),
                new StoryContextAgentMetrics(registry), new ObjectMapper(),
                mock(com.hopeful117.devlogai.storycontextanalysis.service.AuthorizedStoryContextSnapshotReader.class),
                new com.hopeful117.devlogai.authorization.RequestAuthenticatedPrincipalResolver()))
                .setControllerAdvice(new GlobalExceptionHandler()).build();

        mvc.perform(get("/api/v1/story-context-agent/tasks/{id}/result", UUID.randomUUID()))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void taskBindingReservationReturnsTaskIdentityWithoutUsingProviderBoundary() throws Exception {
        UUID taskId = UUID.randomUUID();
        AnalyzeStoryContextUseCase useCase = mock(AnalyzeStoryContextUseCase.class);
        AuthenticatedPrincipalResolver principalResolver = mock(AuthenticatedPrincipalResolver.class);
        AuthenticatedPrincipal principal = mock(AuthenticatedPrincipal.class);
        AiTaskService taskService = mock(AiTaskService.class);
        AiTaskResponse task = mock(AiTaskResponse.class);
        when(principalResolver.resolve(any())).thenReturn(Optional.of(principal));
        when(useCase.reserveCredentialBinding(any(), any(), any(), any(), any(), any(), any(), any()))
                .thenReturn(taskId);
        when(taskService.getById(taskId)).thenReturn(task);
        when(task.id()).thenReturn(taskId);
        when(task.provider()).thenReturn("chatgpt");
        when(task.modelIdentifier()).thenReturn("gpt-5.6-luna");
        when(task.status()).thenReturn(AiTaskStatus.CREATED);
        StoryContextAgentProtocolController controller = new StoryContextAgentProtocolController(
                useCase, mock(StoryContextAgentCallbackFacade.class), taskService,
                new StoryContextAgentCallbackAuthenticator("secret"),
                new StoryContextAgentMetrics(new SimpleMeterRegistry()), new ObjectMapper(), null,
                mock(com.hopeful117.devlogai.storycontextanalysis.service.AuthorizedStoryContextSnapshotReader.class),
                principalResolver, null, null, null, true);
        MockMvc mvc = MockMvcBuilders.standaloneSetup(controller)
                .setControllerAdvice(new GlobalExceptionHandler()).build();

        mvc.perform(post("/api/v1/story-context-agent/projects/devlog-ai/task-bindings")
                        .contentType(MediaType.APPLICATION_JSON)
                        .header("Idempotency-Key", "q1-test-binding")
                        .content("{\"intent\":\"engineering-story-context-analysis\",\"files\":[\"docs/stories/0223-agentic-quality-real-story-pilot/story.md\"],\"guidance\":{}}"))
                .andExpect(status().isAccepted());
    }

    private String sign(String path, String body) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec("secret".getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
        byte[] prefix = ("POST\n" + path + "\n").getBytes(StandardCharsets.UTF_8);
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        byte[] input = new byte[prefix.length + bytes.length];
        System.arraycopy(prefix, 0, input, 0, prefix.length);
        System.arraycopy(bytes, 0, input, prefix.length, bytes.length);
        return "sha256=" + HexFormat.of().formatHex(mac.doFinal(input));
    }
}
