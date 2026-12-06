package com.hopeful117.devlogai.storycontextanalysis.usecase;

import com.hopeful117.devlogai.ai.engine.client.AIEngineClient;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskSubmissionResponse;
import com.hopeful117.devlogai.ai.engine.dto.PromptRequest;
import com.hopeful117.devlogai.ai.engine.exception.AIEngineCommunicationException;
import com.hopeful117.devlogai.aicatalog.service.AiProviderCatalogService;
import com.hopeful117.devlogai.ai.task.entity.AiTask;
import com.hopeful117.devlogai.ai.task.entity.AiTaskStatus;
import com.hopeful117.devlogai.ai.task.entity.AiTaskType;
import com.hopeful117.devlogai.ai.task.repository.AiTaskRepository;
import com.hopeful117.devlogai.ai.task.service.AiTaskService;
import com.hopeful117.devlogai.aicredentialbinding.entity.AiCredentialBinding;
import com.hopeful117.devlogai.aicredentialbinding.service.AiEngineBindingClient;
import com.hopeful117.devlogai.aicredentialbinding.service.AiTaskExecutionAuthorizationService;
import com.hopeful117.devlogai.analysis.entity.Analysis;
import com.hopeful117.devlogai.analysis.repository.AnalysisRepository;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContext;
import com.hopeful117.devlogai.engineeringcontext.CanonicalEngineeringContext;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.intent.service.IntentCatalog;
import com.hopeful117.devlogai.project.entity.Project;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import tools.jackson.databind.ObjectMapper;

import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.time.Instant;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class StoryContextSubmissionServiceTest {
    @Mock IntentCatalog intentCatalog;
    @Mock AiTaskService aiTaskService;
    @Mock AIEngineClient aiEngineClient;
    @Mock AiTaskRepository aiTaskRepository;
    @Mock AnalysisRepository analysisRepository;
    @Mock AiEngineBindingClient aiEngineBindingClient;
    @Mock AiTaskExecutionAuthorizationService authorizationService;

    @Test
    void authenticatedSubmissionPersistsOnlyAuthorizedNonSecretParameters() {
        ObjectMapper objectMapper = new ObjectMapper();
        StoryContextSubmissionService service = new StoryContextSubmissionService(
                intentCatalog, aiTaskService, aiEngineClient, aiTaskRepository, analysisRepository,
                objectMapper, new StoryContextDigestService(objectMapper), null, aiEngineBindingClient,
                 authorizationService, new AiProviderCatalogService(),
                 StoryContextTestPolicy.resolver(), new StoryContextOutputTokenCeiling("32768"));
        UUID projectId = UUID.randomUUID();
        UUID taskId = UUID.randomUUID();
        UUID bindingId = UUID.randomUUID();
        Project project = mock(Project.class);
        when(project.getId()).thenReturn(projectId);
        Map<String, Object> projection = Map.of(
                "projectionVersion", "sca/v1",
                "contractVersion", "story-context-agent-projection/v1",
                "freshness", Map.of("sourceRevision", Map.of("revision", "revision-1")),
                "requestEcho", Map.of("intent", "engineering-story-context-analysis"));
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                mock(EngineeringContext.class), null, "a".repeat(64), "engineering-context-v2",
                null, Map.of("sourceRevision", Map.of("revision", "revision-1")), Map.of(),
                null, Map.of(), Map.of(), Map.of(), List.of());
        PreparedStoryContext prepared = new PreparedStoryContext(
                "devlog-ai", null, "engineering-story-context-analysis", List.of(), project, null,
                canonical, projection, "b".repeat(64), null);
        IntentDefinition intent = new IntentDefinition(
                "engineering-story-context-analysis", "v1", "Analyze Story context", List.of(),
                List.of(), Map.of("type", "object"), "story-context-analysis-prompt-v1");
        AiTask task = AiTask.builder().id(taskId).correlationId(UUID.randomUUID())
                .status(AiTaskStatus.CREATED).contextSnapshot(Map.of()).build();
        when(intentCatalog.resolve("engineering-story-context-analysis", "v1")).thenReturn(intent);
        when(analysisRepository.save(any(Analysis.class))).thenAnswer(invocation -> {
            Analysis analysis = invocation.getArgument(0);
            analysis.setId(UUID.randomUUID());
            return analysis;
        });
        when(aiTaskService.createForStoryContextAnalysisEntity(any(), eq(AiTaskType.STORY_CONTEXT_ANALYSIS),
                any(), any(), any(), any(), any(), any(), any(), any())).thenReturn(task);
        when(aiTaskRepository.save(any(AiTask.class))).thenAnswer(invocation -> invocation.getArgument(0));
        when(aiTaskRepository.findById(taskId)).thenReturn(java.util.Optional.of(task));
        when(authorizationService.authorizeAndIssue(any(), eq(task))).thenReturn(
                new AiTaskExecutionAuthorizationService.AuthorizedExecution(
                         AiCredentialBinding.builder().id(bindingId).build(), "anthropic", "claude-opus-5-5",
                         Map.of()));
        when(aiEngineClient.submit(any(PromptRequest.class))).thenReturn(
                new AiTaskSubmissionResponse(task.getCorrelationId(), true, "external-job-1", Instant.now()));

        service.submit(prepared, null, "submission", "idempotency",
                new AuthenticatedPrincipal("human-1", PrincipalKind.HUMAN, "test"), "anthropic");

        assertEquals(Map.of("maxOutputTokens", 6000), task.getContextSnapshot().get("allowedParameters"));
        assertNotNull(task.getContextSnapshot().get("lossAccounting"));
        assertFalse(task.getContextSnapshot().containsKey("credentialHandle"));
        assertFalse(task.getContextSnapshot().containsKey("accessToken"));
        ArgumentCaptor<PromptRequest> prompt = ArgumentCaptor.forClass(PromptRequest.class);
        verify(aiEngineClient).submit(prompt.capture());
        assertEquals(bindingId, prompt.getValue().credentialBindingId());
        assertEquals("anthropic", prompt.getValue().provider());
        assertEquals("claude-opus-5-5", prompt.getValue().modelIdentifier());
        assertEquals(Map.of("maxOutputTokens", 6000), prompt.getValue().allowedParameters());
        assertEquals("external-job-1", task.getExternalJobId());
        assertNotNull(task.getAiEngineAcceptedAt());
        assertNotNull(task.getAiEngineSubmissionDurationMs());
    }

    @Test
    void rejectedPreflightIsPersistedAndDoesNotSubmitToAiEngine() {
        ObjectMapper objectMapper = new ObjectMapper();
        StoryContextSubmissionService service = new StoryContextSubmissionService(
                intentCatalog, aiTaskService, aiEngineClient, aiTaskRepository, analysisRepository,
                objectMapper, new StoryContextDigestService(objectMapper), null, aiEngineBindingClient,
                 authorizationService, new AiProviderCatalogService(),
                 StoryContextTestPolicy.resolver(), new StoryContextOutputTokenCeiling("32768"));
        Project project = mock(Project.class);
        lenient().when(project.getId()).thenReturn(UUID.randomUUID());
        Map<String, Object> projection = Map.of(
                "projectionVersion", "sca/v1", "contractVersion", "story-context-agent-projection/v1",
                "freshness", Map.of("sourceRevision", "revision-1"),
                "accounting", Map.of("truncated", false));
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                mock(EngineeringContext.class), null, "a".repeat(64), "engineering-context-v2",
                null, Map.of("sourceRevision", Map.of("revision", "revision-1")), Map.of(),
                null, Map.of(), Map.of(), Map.of(), List.of());
        PreparedStoryContext prepared = new PreparedStoryContext(
                "devlog-ai", null, "engineering-story-context-analysis", List.of(), project, null,
                canonical, projection, "b".repeat(64), null);
        IntentDefinition intent = new IntentDefinition(
                "engineering-story-context-analysis", "v1", "Analyze Story context", List.of(),
                List.of(), Map.of("type", "object"), "story-context-analysis-prompt-v1");
        UUID taskId = UUID.randomUUID();
        AiTask task = AiTask.builder().id(taskId).correlationId(UUID.randomUUID())
                .status(AiTaskStatus.CREATED).contextSnapshot(Map.of()).build();
        when(intentCatalog.resolve("engineering-story-context-analysis", "v1")).thenReturn(intent);
        when(analysisRepository.save(any(Analysis.class))).thenAnswer(invocation -> {
            Analysis analysis = invocation.getArgument(0);
            analysis.setId(UUID.randomUUID());
            return analysis;
        });
        when(aiTaskService.createForStoryContextAnalysisEntity(any(), eq(AiTaskType.STORY_CONTEXT_ANALYSIS),
                any(), any(), any(), any(), any(), any(), any(), any())).thenReturn(task);
        when(aiTaskRepository.save(any(AiTask.class))).thenAnswer(invocation -> invocation.getArgument(0));
        when(authorizationService.authorizeAndIssue(any(), eq(task))).thenReturn(
                new AiTaskExecutionAuthorizationService.AuthorizedExecution(
                        AiCredentialBinding.builder().id(UUID.randomUUID()).build(),
                        "openrouter", "provider/model", Map.of("maxOutputTokens", 4096)));

        assertThrows(IllegalStateException.class, () -> service.submit(prepared, null, "submission", "idempotency",
                new AuthenticatedPrincipal("human-1", PrincipalKind.HUMAN, "test"), "openrouter"));

        Map<?, ?> accounting = (Map<?, ?>) task.getContextSnapshot().get("budgetAccounting");
        assertEquals("REJECTED", accounting.get("preflightOutcome"));
        assertEquals("BUDGET_CAPACITY_UNKNOWN", accounting.get("failureCode"));
        Map<?, ?> lossAccounting = (Map<?, ?>) task.getContextSnapshot().get("lossAccounting");
        assertNotNull(lossAccounting);
        assertEquals(0, ((Map<?, ?>) lossAccounting.get("counts")).get("providerVisibleCount"));
        verify(aiEngineClient, never()).submit(any(PromptRequest.class));
        verify(aiTaskService).failSubmission(eq(taskId), any());
    }

    @Test
    void aiEngineSubmissionFailurePersistsBoundedDispatchDiagnostic() {
        SubmissionFixture fixture = submissionFixture();
        doThrow(new AIEngineCommunicationException("AI Engine timed out"))
                .when(aiEngineClient).submit(any(PromptRequest.class));

        assertThrows(AIEngineCommunicationException.class, () -> fixture.submit(Map.of()));

        assertEquals("AI Engine timed out", fixture.task().getAiEngineSubmissionError());
        assertNotNull(fixture.task().getAiEngineSubmissionDurationMs());
    }

    @Test
    void absentInvestigationGuidanceKeepsOneShotSnapshot() {
        SubmissionFixture fixture = submissionFixture();

        fixture.submit(null);

        assertFalse(fixture.task.getContextSnapshot().containsKey("investigation"));
    }

    @Test
    void disabledInvestigationGuidanceKeepsOneShotSnapshot() {
        SubmissionFixture fixture = submissionFixture();

        fixture.submit(Map.of("investigation", Map.of("enabled", false)));

        assertFalse(fixture.task.getContextSnapshot().containsKey("investigation"));
    }

    @Test
    void validInvestigationGuidanceInitializesBoundedExecutionSnapshot() {
        SubmissionFixture fixture = submissionFixture();
        Map<String, Object> guidance = Map.of("investigation", Map.of(
                "enabled", true,
                "allowedPathPrefixes", List.of("backend", "docs"),
                "budget", validInvestigationBudget()));

        fixture.submit(guidance);

        Map<?, ?> investigation = (Map<?, ?>) fixture.task.getContextSnapshot().get("investigation");
        assertEquals("story-context-agent-protocol/v3", investigation.get("protocolVersion"));
        assertEquals(false, investigation.get("requiredEvidence"));
        assertNotNull(investigation.get("executionId"));
        assertEquals(fixture.task.getId().toString(), investigation.get("parentTaskId"));
        assertEquals(true, investigation.get("initialized"));
        assertEquals("revision-1", ((Map<?, ?>) investigation.get("scope")).get("revision"));
        assertEquals(List.of("backend", "docs"), ((Map<?, ?>) investigation.get("scope")).get("allowedPathPrefixes"));
        assertEquals(Map.of("steps", 0, "retrievalCalls", 0, "evidenceItems", 0, "bytes", 0,
                "tokens", 0, "elapsedMillis", 0, "providerOutputTokens", 0), investigation.get("usage"));
        assertEquals(List.of(), investigation.get("actions"));
        assertEquals(0, ((Map<?, ?>) investigation.get("ledger")).get("actionCount"));
    }

    @Test
    void invalidEnabledInvestigationGuidanceFailsClosedBeforeTaskCreation() {
        SubmissionFixture fixture = submissionFixture();
        Map<String, Object> invalid = new java.util.LinkedHashMap<>(validInvestigationBudget());
        invalid.put("maximumSteps", 0);

        assertThrows(IllegalArgumentException.class, () -> fixture.service.submit(
                fixture.prepared,
                Map.of("investigation", Map.of("enabled", true, "allowedPathPrefixes", List.of("backend"),
                        "budget", invalid)), "submission", "idempotency"));
        verify(analysisRepository, never()).save(any(Analysis.class));
        verify(aiTaskService, never()).createForStoryContextAnalysisEntity(any(), any(), any(), any(), any(),
                any(), any(), any(), any(), any());
    }

    private SubmissionFixture submissionFixture() {
        ObjectMapper objectMapper = new ObjectMapper();
        Project project = mock(Project.class);
        lenient().when(project.getId()).thenReturn(UUID.randomUUID());
        Map<String, Object> projection = Map.of("projectionVersion", "sca/v1",
                "contractVersion", "story-context-agent-projection/v1",
                "freshness", Map.of("sourceRevision", Map.of("revision", "revision-1")),
                "requestEcho", Map.of("intent", "engineering-story-context-analysis"));
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(mock(EngineeringContext.class), null,
                "a".repeat(64), "engineering-context-v2", null,
                Map.of("sourceRevision", Map.of("revision", "revision-1")), Map.of(), null,
                Map.of(), Map.of(), Map.of(), List.of());
        PreparedStoryContext prepared = new PreparedStoryContext("devlog-ai", null,
                "engineering-story-context-analysis", List.of(), project, null, canonical, projection,
                "b".repeat(64), null);
        IntentDefinition intent = new IntentDefinition("engineering-story-context-analysis", "v1",
                "Analyze Story context", List.of(), List.of(), Map.of("type", "object"),
                "story-context-analysis-prompt-v1");
        AiTask task = AiTask.builder().id(UUID.randomUUID()).correlationId(UUID.randomUUID())
                .status(AiTaskStatus.CREATED).contextSnapshot(Map.of()).build();
        lenient().when(intentCatalog.resolve("engineering-story-context-analysis", "v1")).thenReturn(intent);
        lenient().when(analysisRepository.save(any(Analysis.class))).thenAnswer(invocation -> {
            Analysis analysis = invocation.getArgument(0);
            analysis.setId(UUID.randomUUID());
            return analysis;
        });
        lenient().when(aiTaskService.createForStoryContextAnalysisEntity(any(), eq(AiTaskType.STORY_CONTEXT_ANALYSIS),
                any(), any(), any(), any(), any(), any(), any(), any())).thenReturn(task);
        lenient().when(aiTaskRepository.save(any(AiTask.class))).thenAnswer(invocation -> invocation.getArgument(0));
        lenient().when(aiTaskRepository.findById(task.getId())).thenReturn(java.util.Optional.of(task));
        lenient().when(aiEngineClient.submit(any(PromptRequest.class))).thenReturn(
                new AiTaskSubmissionResponse(task.getCorrelationId(), true, "external-job-1", Instant.now()));
        lenient().when(authorizationService.authorizeAndIssue(any(), eq(task))).thenReturn(
                        new AiTaskExecutionAuthorizationService.AuthorizedExecution(
                        AiCredentialBinding.builder().id(UUID.randomUUID()).build(), "anthropic", "claude-opus-5-5",
                        Map.of("maxOutputTokens", 4096)));
        return new SubmissionFixture(new StoryContextSubmissionService(intentCatalog, aiTaskService, aiEngineClient,
                aiTaskRepository, analysisRepository, objectMapper, new StoryContextDigestService(objectMapper), null,
                 aiEngineBindingClient, authorizationService, new AiProviderCatalogService(),
                 StoryContextTestPolicy.resolver(), new StoryContextOutputTokenCeiling("32768")), prepared, task);
    }

    private Map<String, Object> validInvestigationBudget() {
        return Map.of("maximumSteps", 2, "maximumRetrievalCalls", 2, "maximumEvidenceItems", 5,
                "maximumBytes", 20_000, "maximumTokens", 5_000, "maximumElapsedMillis", 30_000,
                "maximumProviderOutputTokens", 1_000);
    }

    private record SubmissionFixture(StoryContextSubmissionService service, PreparedStoryContext prepared,
                                     AiTask task) {
        void submit(Map<String, Object> guidance) {
            service.submit(prepared, guidance, "submission", "idempotency",
                    new AuthenticatedPrincipal("human-1", PrincipalKind.HUMAN, "test"), "anthropic");
        }
    }

    @Test
    void investigationDeadlineCoversAuthorizedElapsedBudgetPlusMargin() {
        StoryContextSubmissionService service = deadlineService();
        AiTask task = new AiTask();
        java.time.Instant before = java.time.Instant.now();

        service.applyInvestigationDeadline(task, Map.of(
                "initialized", true, "budget", Map.of("maximumElapsedMillis", 300_000)));

        long seconds = java.time.Duration.between(before, task.getDeadlineAt()).toSeconds();
        assertTrue(seconds >= 300 + StoryContextSubmissionService.INVESTIGATION_DEADLINE_MARGIN_SECONDS - 1
                && seconds <= 300 + StoryContextSubmissionService.INVESTIGATION_DEADLINE_MARGIN_SECONDS + 1);
    }

    @Test
    void shortInvestigationBudgetKeepsAtLeastTheDefaultTimeout() {
        StoryContextSubmissionService service = deadlineService();
        AiTask task = new AiTask();
        java.time.Instant before = java.time.Instant.now();

        service.applyInvestigationDeadline(task, Map.of(
                "initialized", true, "budget", Map.of("maximumElapsedMillis", 10_000)));

        long seconds = java.time.Duration.between(before, task.getDeadlineAt()).toSeconds();
        assertTrue(seconds >= 299 && seconds <= 301);
    }

    @Test
    void oneShotTaskDeadlineIsLeftToSubmission() {
        StoryContextSubmissionService service = deadlineService();
        AiTask task = new AiTask();

        service.applyInvestigationDeadline(task, null);
        service.applyInvestigationDeadline(task, Map.of("initialized", false));

        org.junit.jupiter.api.Assertions.assertNull(task.getDeadlineAt());
    }

    private StoryContextSubmissionService deadlineService() {
        ObjectMapper objectMapper = new ObjectMapper();
        return new StoryContextSubmissionService(
                intentCatalog, aiTaskService, aiEngineClient, aiTaskRepository, analysisRepository,
                objectMapper, new StoryContextDigestService(objectMapper), null, aiEngineBindingClient,
                 authorizationService, new AiProviderCatalogService(),
                 StoryContextTestPolicy.resolver(), new StoryContextOutputTokenCeiling("32768"));
    }
}
