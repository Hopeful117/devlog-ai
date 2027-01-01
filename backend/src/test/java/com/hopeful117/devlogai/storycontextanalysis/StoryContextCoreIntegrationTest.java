package com.hopeful117.devlogai.storycontextanalysis;

import com.hopeful117.devlogai.ai.engine.client.AIEngineClient;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskSubmissionResponse;
import com.hopeful117.devlogai.ai.engine.dto.PromptExecutionMetadata;
import com.hopeful117.devlogai.ai.engine.dto.PromptRequest;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultRequest;
import com.hopeful117.devlogai.ai.engine.dto.AiInteractionTraceRequest;
import com.hopeful117.devlogai.ai.engine.dto.QueryUnderstandingResponse;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultStatus;
import com.hopeful117.devlogai.ai.task.entity.AiTask;
import com.hopeful117.devlogai.ai.task.entity.AiTaskType;
import com.hopeful117.devlogai.ai.task.entity.AiTaskStatus;
import com.hopeful117.devlogai.ai.task.repository.AiTaskRepository;
import com.hopeful117.devlogai.aicredentialbinding.entity.AiCredentialBinding;
import com.hopeful117.devlogai.aicredentialbinding.service.AiEngineBindingClient;
import com.hopeful117.devlogai.aicredentialbinding.service.AiTaskExecutionAuthorizationService;
import com.hopeful117.devlogai.analysis.repository.AnalysisRepository;
import com.hopeful117.devlogai.analysis.entity.Analysis;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.authorization.ProjectMembership;
import com.hopeful117.devlogai.authorization.ProjectMembershipRepository;
import com.hopeful117.devlogai.authorization.ProjectRole;
import com.hopeful117.devlogai.knowledge.repository.KnowledgeEventRepository;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.collection.workspace.GitWorkspaceManager;
import com.hopeful117.devlogai.collection.workspace.ProcessGitCommandExecutor;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.profile.entity.ProjectProfileSnapshot;
import com.hopeful117.devlogai.profile.model.ProfileCompletenessStatus;
import com.hopeful117.devlogai.profile.repository.ProjectProfileSnapshotRepository;
import com.hopeful117.devlogai.source.entity.GitProvider;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.story.entity.StoryStatus;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import com.hopeful117.devlogai.storycontextanalysis.entity.StoryContextAnalysis;
import com.hopeful117.devlogai.storycontextanalysis.repository.StoryContextAnalysisRepository;
import com.hopeful117.devlogai.storycontextanalysis.investigation.InvestigationActionRequest;
import com.hopeful117.devlogai.storycontextanalysis.policy.StoryContextCompletionPolicy;
import com.hopeful117.devlogai.storycontextanalysis.policy.StoryContextCompletionPolicyResolver;
import com.hopeful117.devlogai.storycontextanalysis.usecase.AnalyzeStoryContextUseCase;
import com.hopeful117.devlogai.storycontextanalysis.usecase.DevLogStoryAgentRequest;
import com.hopeful117.devlogai.storycontextanalysis.usecase.DevLogStoryAgentService;
import com.hopeful117.devlogai.queryunderstanding.repository.QueryUnderstandingExecutionRepository;
import com.hopeful117.devlogai.queryunderstanding.service.QueryUnderstandingExecutionService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Bean;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;
import org.springframework.http.MediaType;
import org.springframework.web.client.RestClient;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.jdbc.core.JdbcTemplate;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import tools.jackson.databind.ObjectMapper;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.TimeUnit;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doNothing;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * Real Core integration boundary for Q1 A/C. Only provider/transport-facing
 * services and repository synchronization are replaced with deterministic test
 * doubles; authorization, preparation, action execution, callback validation,
 * JPA persistence, and snapshots remain application beans.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = {"devlog.service-auth.secret=q1-test-secret", "sca.callback.secret=q1-test-secret",
                "devlog.security.oidc.issuer-uri="})
@Testcontainers
class StoryContextCoreIntegrationTest {
    private static final String PROJECT_SLUG = "q1-core-integration";
    private static final String PRINCIPAL_ID = "q1-integration-user";
    private static final String REVISION = "q1-integration-revision";
    private static final String PROVIDER = "mock";
    private static final String MODEL = "deterministic-v1";
    private static final UUID Q1_EXTERNAL_JOB_ID =
            UUID.fromString("00000000-0000-0000-0000-000000000184");

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    @Autowired private AnalyzeStoryContextUseCase useCase;
    @Autowired private com.hopeful117.devlogai.ai.engine.service.AiTaskResultService resultService;
    @Autowired private DevLogStoryAgentService storyAgentService;
    @Autowired private QueryUnderstandingExecutionService queryUnderstanding;
    @Autowired private QueryUnderstandingExecutionRepository queryUnderstandingRepository;
    @Autowired private com.hopeful117.devlogai.storycontextanalysis.usecase.StoryContextInvestigationActionService actionService;
    @Autowired private ProjectRepository projectRepository;
    @Autowired private ProjectMembershipRepository membershipRepository;
    @Autowired private EngineeringStoryRepository storyRepository;
    @Autowired private SourceRepository sourceRepository;
    @Autowired private AiTaskRepository aiTaskRepository;
    @Autowired private com.hopeful117.devlogai.storycontextanalysis.service.StoryContextAgentCallbackFacade
            agentCallbackFacade;
    @Autowired private com.hopeful117.devlogai.storycontextanalysis.service.AuthorizedStoryContextSnapshotReader traceReader;
    @Autowired private AnalysisRepository analysisRepository;
    @Autowired private ProjectProfileSnapshotRepository profileRepository;
    @Autowired private StoryContextAnalysisRepository storyContextAnalysisRepository;
    @Autowired private com.hopeful117.devlogai.storycontextanalysis.service.StoryContextAnalysisQueryService
            storyContextAnalysisQueryService;
    @Autowired private KnowledgeEventRepository knowledgeEventRepository;
    @Autowired private CapturingAiEngineClient aiEngineClient;
    @Autowired private WorkspaceManager workspaceManager;
    @Autowired private AiTaskExecutionAuthorizationService taskAuthorizationService;
    @Autowired private ObjectMapper objectMapper;
    @Autowired private JdbcTemplate jdbc;
    @LocalServerPort private int localServerPort;

    @BeforeEach
    void resetCapture() {
        aiEngineClient.lastRequest = null;
        aiEngineClient.submitCount = 0;
        aiEngineClient.queryUnderstandingCount = 0;
        aiEngineClient.externalCallInsideTransaction = false;
        aiEngineClient.duringSubmit = null;
    }

    @Test
    void queryUnderstandingProviderAndFinalTaskAreReplayedExactlyOnce(@TempDir Path workspace) throws Exception {
        Fixture fixture = fixture(workspace, false);
        ReflectionTestUtils.setField(queryUnderstanding, "enabled", true);
        UUID auxiliaryBindingId = UUID.randomUUID();
        when(taskAuthorizationService.authorizeAuxiliaryAndIssue(any(), any(), any())).thenReturn(
                new AiTaskExecutionAuthorizationService.AuthorizedExecution(
                        AiCredentialBinding.builder().id(auxiliaryBindingId).build(),
                        PROVIDER, MODEL, Map.of("maxOutputTokens", 256)));
        aiEngineClient.queryUnderstandingResponse = new QueryUnderstandingResponse(
                "Where is the authorization boundary enforced?",
                List.of("credential binding", "Core authorization"));

        DevLogStoryAgentRequest request = new DevLogStoryAgentRequest(
                fixture.projectSlug, fixture.story.getId(),
                "engineering-story-context-analysis",
                "Where is the authorization boundary enforced?",
                List.of("docs/q1.md"), Map.of(), "query-understanding-replay", null);

        var first = storyAgentService.execute(request, fixture.principal);
        var replay = storyAgentService.execute(request, fixture.principal);

        assertThat(first.aiTaskId()).isEqualTo(replay.aiTaskId());
        assertThat(aiEngineClient.queryUnderstandingCount).isEqualTo(1);
        assertThat(aiEngineClient.submitCount).isEqualTo(1);
        assertThat(aiEngineClient.externalCallInsideTransaction).isFalse();
        assertThat(queryUnderstandingRepository.findAll().stream()
                .filter(value -> fixture.projectId.equals(value.getProject().getId())
                        && value.getOriginalQuestion().contains("authorization boundary"))
                .count()).isEqualTo(1);
        assertThat(aiTaskRepository.findAll().stream()
                .filter(value -> {
                    Object scope = value.getContextSnapshot().get("scope");
                    return scope instanceof Map<?, ?> map
                            && fixture.projectSlug.equals(map.get("projectSlug"));
                })
                .count()).isEqualTo(1);
    }

    @Test
    void identicalContentUnderDistinctOperationKeysCreatesIndependentAuxiliaryAndFinalTasks(
            @TempDir Path workspace) throws Exception {
        Fixture fixture = fixture(workspace, false);
        ReflectionTestUtils.setField(queryUnderstanding, "enabled", true);
        UUID auxiliaryBindingId = UUID.randomUUID();
        when(taskAuthorizationService.authorizeAuxiliaryAndIssue(any(), any(), any())).thenReturn(
                new AiTaskExecutionAuthorizationService.AuthorizedExecution(
                        AiCredentialBinding.builder().id(auxiliaryBindingId).build(),
                        PROVIDER, MODEL, Map.of("maxOutputTokens", 256)));
        aiEngineClient.queryUnderstandingResponse = new QueryUnderstandingResponse(
                "Where is the authorization boundary enforced?",
                List.of("credential binding", "Core authorization"));
        String question = "Where is the authorization boundary enforced?";
        DevLogStoryAgentRequest firstOperation = new DevLogStoryAgentRequest(
                fixture.projectSlug, fixture.story.getId(),
                "engineering-story-context-analysis", question,
                List.of("docs/q1.md"), Map.of(), "independent-operation-one", null);
        DevLogStoryAgentRequest secondOperation = new DevLogStoryAgentRequest(
                fixture.projectSlug, fixture.story.getId(),
                "engineering-story-context-analysis", question,
                List.of("docs/q1.md"), Map.of(), "independent-operation-two", null);

        var first = storyAgentService.execute(firstOperation, fixture.principal);
        var firstReplay = storyAgentService.execute(firstOperation, fixture.principal);
        var second = storyAgentService.execute(secondOperation, fixture.principal);
        var secondReplay = storyAgentService.execute(secondOperation, fixture.principal);

        assertThat(first.aiTaskId()).isEqualTo(firstReplay.aiTaskId());
        assertThat(second.aiTaskId()).isEqualTo(secondReplay.aiTaskId());
        assertThat(second.aiTaskId()).isNotEqualTo(first.aiTaskId());
        assertThat(aiEngineClient.queryUnderstandingCount).isEqualTo(2);
        assertThat(aiEngineClient.submitCount).isEqualTo(2);
        assertThat(aiEngineClient.externalCallInsideTransaction).isFalse();
        assertThat(queryUnderstandingRepository.findAll().stream()
                .filter(value -> fixture.projectId.equals(value.getProject().getId())
                        && value.getOriginalQuestion().equals(question))
                .count()).isEqualTo(2);
        assertThat(aiTaskRepository.findAll().stream()
                .filter(value -> value.getTaskType() == AiTaskType.STORY_CONTEXT_ANALYSIS
                        && value.getUserGuidanceSnapshot() != null
                        && value.getContextSnapshot().get("scope") instanceof Map<?, ?> scope
                        && fixture.projectSlug.equals(scope.get("projectSlug"))
                        && question.equals(value.getUserGuidanceSnapshot().get("focus")))
                .count()).isEqualTo(2);
    }

    @Test
    void canonicalRestEndpointReplaysAndSeparatesIdenticalOperationsOverHttp(
            @TempDir Path workspace) throws Exception {
        Fixture fixture = fixture(workspace, false);
        ReflectionTestUtils.setField(queryUnderstanding, "enabled", false);
        RestClient rest = RestClient.builder()
                .baseUrl("http://localhost:" + localServerPort)
                .build();
        String path = "/api/v1/story-context-agent/projects/" + fixture.projectSlug
                + "/tasks?storyId=" + fixture.story.getId();

        Map<?, ?> first = submitRest(rest, path, fixture.projectId, "rest-operation-one");
        Map<?, ?> replay = submitRest(rest, path, fixture.projectId, "rest-operation-one");
        Map<?, ?> second = submitRest(rest, path, fixture.projectId, "rest-operation-two");
        Map<?, ?> secondReplay = submitRest(rest, path, fixture.projectId, "rest-operation-two");

        assertThat(first.get("aiTaskId")).isEqualTo(replay.get("aiTaskId"));
        assertThat(second.get("aiTaskId")).isEqualTo(secondReplay.get("aiTaskId"));
        assertThat(second.get("aiTaskId")).isNotEqualTo(first.get("aiTaskId"));
        assertThat(first.get("operationId")).isNotEqualTo(second.get("operationId"));
        assertThat(aiEngineClient.queryUnderstandingCount).isZero();
        assertThat(aiEngineClient.submitCount).isEqualTo(2);
        assertThat(aiTaskRepository.findAll().stream()
                .filter(task -> task.getTaskType() == AiTaskType.STORY_CONTEXT_ANALYSIS
                        && task.getContextSnapshot() != null
                        && task.getContextSnapshot().get("scope") instanceof Map<?, ?> scope
                        && fixture.projectSlug.equals(scope.get("projectSlug")))
                .count()).isEqualTo(2);
    }

    @Test
    void failureCallbackReceivedDuringSubmissionIsNotOverwritten(@TempDir Path workspace) throws Exception {
        Fixture fixture = fixture(workspace, false);
        ReflectionTestUtils.setField(queryUnderstanding, "enabled", false);
        // The engine can report a failure before its submission response reaches Core.
        // A separate thread stands for the callback's own HTTP request.
        aiEngineClient.duringSubmit = request -> java.util.concurrent.CompletableFuture.runAsync(() -> {
            AiTask task = aiTaskRepository.findById(request.aiTaskId()).orElseThrow();
            Map<String, Object> snapshot = task.getContextSnapshot();
            @SuppressWarnings("unchecked")
            Map<String, Object> scope = (Map<String, Object>) snapshot.get("scope");
            @SuppressWarnings("unchecked")
            Map<String, Object> freshness = (Map<String, Object>) snapshot.get("freshness");
            PromptExecutionMetadata metadata = new PromptExecutionMetadata(
                    "story-context-analysis-prompt-v1", PROVIDER, MODEL, "a".repeat(64),
                    task.getContextDigest(), null, task.getProjectionDigest(),
                    String.valueOf(snapshot.get("projectionVersion")), scope, freshness,
                    String.valueOf(snapshot.get("groundingDigest")));
            resultService.handle(task.getCorrelationId(), new AiTaskResultRequest(
                    task.getCorrelationId(), Q1_EXTERNAL_JOB_ID.toString(), AiTaskResultStatus.FAILED,
                    Instant.now(), List.of(),
                    new com.hopeful117.devlogai.ai.engine.dto.AiTaskResultError(
                            "PROMPT_CONSTRUCTION_FAILED", "Prompt could not be constructed"),
                    metadata, null, null));
        }).orTimeout(30, TimeUnit.SECONDS).join();
        RestClient rest = RestClient.builder().baseUrl("http://localhost:" + localServerPort).build();

        Map<?, ?> submitted = submitRest(rest, "/api/v1/story-context-agent/projects/" + fixture.projectSlug
                + "/tasks?storyId=" + fixture.story.getId(), fixture.projectId, "rest-early-failure");

        AiTask task = aiTaskRepository.findById(UUID.fromString(submitted.get("aiTaskId").toString())).orElseThrow();
        assertThat(task.getStatus()).isEqualTo(AiTaskStatus.FAILED);
        assertThat(task.getFailureCode()).isEqualTo("PROMPT_CONSTRUCTION_FAILED");
        assertThat(task.getTerminalCallbackDigest()).isNotBlank();
        assertThat(task.getExternalJobId()).isEqualTo(Q1_EXTERNAL_JOB_ID.toString());
        assertThat(task.getAiEngineAcceptedAt()).isNotNull();
    }

    @Test
    void canonicalRestEndpointRejectsIncompatibleReplayWithoutAnotherProviderConsumption(
            @TempDir Path workspace) throws Exception {
        Fixture fixture = fixture(workspace, false);
        ReflectionTestUtils.setField(queryUnderstanding, "enabled", false);
        RestClient rest = RestClient.builder().baseUrl("http://localhost:" + localServerPort).build();
        String path = "/api/v1/story-context-agent/projects/" + fixture.projectSlug
                + "/tasks?storyId=" + fixture.story.getId();
        Map<?, ?> first = submitRest(rest, path, fixture.projectId, "rest-conflicting-key");
        Map<String, Object> incompatible = new LinkedHashMap<>();
        incompatible.put("intent", "engineering-story-context-analysis");
        incompatible.put("files", List.of("docs/q1.md"));
        incompatible.put("guidance", Map.of("focus", "A different request must conflict"));

        assertThatThrownBy(() -> rest.post().uri(path)
                .contentType(MediaType.APPLICATION_JSON)
                .header("Idempotency-Key", "rest-conflicting-key")
                .header("X-Test-Project-Id", fixture.projectId.toString())
                .body(incompatible)
                .retrieve().body(Map.class))
                .isInstanceOf(org.springframework.web.client.HttpClientErrorException.Conflict.class);

        Map<?, ?> replay = submitRest(rest, path, fixture.projectId, "rest-conflicting-key");
        assertThat(replay.get("operationId")).isEqualTo(first.get("operationId"));
        assertThat(replay.get("aiTaskId")).isEqualTo(first.get("aiTaskId"));
        assertThat(aiEngineClient.queryUnderstandingCount).isZero();
        assertThat(aiEngineClient.submitCount).isEqualTo(1);
    }

    @Test
    void restReplayOfUnknownRemoteOutcomeRequiresExactConfirmationAndDoesNotRedispatch(
            @TempDir Path workspace) throws Exception {
        Fixture fixture = fixture(workspace, false);
        ReflectionTestUtils.setField(queryUnderstanding, "enabled", false);
        RestClient rest = RestClient.builder()
                .baseUrl("http://localhost:" + localServerPort)
                .build();
        String path = "/api/v1/story-context-agent/projects/" + fixture.projectSlug
                + "/tasks?storyId=" + fixture.story.getId();

        Map<?, ?> first = submitRest(rest, path, fixture.projectId, "rest-ambiguous-operation", null);
        UUID ambiguousOperationId = UUID.fromString(first.get("operationId").toString());
        jdbc.update("""
                update story_context_operations
                set status = 'REMOTE_OUTCOME_UNKNOWN', dispatch_state = 'UNKNOWN',
                    terminal_reason = 'TEST_REMOTE_OUTCOME_UNKNOWN',
                    lease_owner_id = null, lease_expires_at = null,
                    fencing_token = fencing_token + 1
                where operation_id = ?
                """, ambiguousOperationId);

        Map<?, ?> replay = submitRest(rest, path, fixture.projectId, "rest-ambiguous-operation", null);
        Map<?, ?> requiresConfirmation = submitRest(
                rest, path, fixture.projectId, "rest-confirmed-operation", null);
        UUID confirmationOperationId = UUID.fromString(
                requiresConfirmation.get("operationId").toString());
        Map<?, ?> confirmed = submitRest(rest, path, fixture.projectId,
                "rest-confirmed-operation", ambiguousOperationId);
        Map<?, ?> confirmedReplay = submitRest(rest, path, fixture.projectId,
                "rest-confirmed-operation", ambiguousOperationId);

        assertThat(replay.get("operationStatus")).isEqualTo("REMOTE_OUTCOME_UNKNOWN");
        assertThat(replay.get("aiTaskId")).isEqualTo(first.get("aiTaskId"));
        assertThat(requiresConfirmation.get("confirmationRequired")).isEqualTo(true);
        assertThat(requiresConfirmation.get("aiTaskId")).isNull();
        assertThat(confirmationOperationId).isEqualTo(ambiguousOperationId);
        assertThat(confirmed.get("confirmationRequired")).isEqualTo(false);
        assertThat(confirmed.get("aiTaskId")).isNotNull().isNotEqualTo(first.get("aiTaskId"));
        assertThat(confirmedReplay.get("aiTaskId")).isEqualTo(confirmed.get("aiTaskId"));
        assertThat(aiEngineClient.queryUnderstandingCount).isZero();
        assertThat(aiEngineClient.submitCount).isEqualTo(2);
    }

    private Map<?, ?> submitRest(RestClient rest, String path, UUID projectId, String idempotencyKey) {
        return submitRest(rest, path, projectId, idempotencyKey, null);
    }

    private Map<?, ?> submitRest(
            RestClient rest, String path, UUID projectId, String idempotencyKey,
            UUID confirmedAmbiguousOperationId) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("intent", "engineering-story-context-analysis");
        body.put("files", List.of("docs/q1.md"));
        body.put("guidance", Map.of("focus", "Where is the authorization boundary enforced?"));
        if (confirmedAmbiguousOperationId != null) {
            body.put("confirmedAmbiguousOperationId", confirmedAmbiguousOperationId);
        }
        return rest.post().uri(path)
                .contentType(MediaType.APPLICATION_JSON)
                .header("Idempotency-Key", idempotencyKey)
                .header("X-Test-Project-Id", projectId.toString())
                .body(body)
                .retrieve().body(Map.class);
    }

    @Test
    void oneShotTraversesRealCoreAuthorizationPreparationSubmissionCallbackAndPersistence(
            @TempDir Path workspace) throws Exception {
        Assumptions.assumeTrue(selected("Q1-A-DEVLOG-CURRENT-r1"));
        Fixture fixture = fixture(workspace, false);

        UUID taskId = useCase.execute(
                fixture.projectSlug, fixture.story.getId(), "engineering-story-context-analysis",
                List.of("docs/q1.md"), q1EvaluationGuidance(null), "q1-a-integration", fixture.principal,
                PROVIDER);

        assertThat(aiEngineClient.submitCount).isEqualTo(1);
        assertThat(aiEngineClient.lastRequest.aiTaskId()).isEqualTo(taskId);
        AiTask task = aiTaskRepository.findById(taskId).orElseThrow();
        assertThat(task.getContextDigest()).isNotBlank();
        assertThat(task.getProjectionDigest()).isNotBlank();
        assertThat(task.getContextSnapshot()).containsKey("groundingContract");
        String submittedSnapshotJson = objectMapper.writeValueAsString(task.getContextSnapshot());
        String submittedContextDigest = task.getContextDigest();
        String submittedProjectionDigest = task.getProjectionDigest();
        String submittedSubmissionDigest = task.getSubmissionDigest();
        assertThat(task.getStatus().name()).isNotEqualTo("COMPLETED");

        if (Boolean.getBoolean("q1.core.fullPython")) {
            Map<String, Object> pythonArtifact = runPythonOneShot(task, workspace);
            AiTask completed = aiTaskRepository.findById(taskId).orElseThrow();
            assertThat(completed.getStatus().name()).isEqualTo("COMPLETED");
            assertQ1Accounting(completed, 0);
            assertThat(objectMapper.writeValueAsString(completed.getContextSnapshot()))
                    .isEqualTo(submittedSnapshotJson);
            assertThat(completed.getContextDigest()).isEqualTo(submittedContextDigest);
            assertThat(completed.getProjectionDigest()).isEqualTo(submittedProjectionDigest);
            assertThat(completed.getSubmissionDigest()).isEqualTo(submittedSubmissionDigest);
            assertThat(completed.getInvestigationState())
                    .doesNotContainKeys("initialized", "executionId", "actions", "protocolEvents");
            AuthenticatedPrincipal tracePrincipal = new AuthenticatedPrincipal(
                    fixture.principal.principalId(), fixture.principal.kind(),
                    fixture.principal.authenticationSource(), fixture.principal.technicalActorId(),
                    fixture.principal.delegationGrantId(), fixture.principal.delegatedProjectId(),
                    "MCP_STORY_AGENT_READ_RESULT");
            assertThat(traceReader.readInvestigationTrace(tracePrincipal, taskId))
                    .containsEntry("traceStatus", "NO_INVESTIGATION");
            StoryContextAnalysis persisted = storyContextAnalysisRepository.findAll().stream()
                    .filter(value -> value.getAiTask().getId().equals(taskId))
                    .findFirst().orElseThrow();
            assertThat(persisted.getAnalysisSnapshot()).isNotEmpty();
            writeArtifact("Q1-A-DEVLOG-CURRENT-r1", completed, fixture.principal,
                    completedCallback(completed), List.of(
                            "AnalyzeStoryContextUseCase", "StoryContextPreparationService",
                            "StoryContextSubmissionService", "StoryContextCallbackService",
                            "StoryContextCallbackIdentityValidator", "StoryContextResultValidator",
                            "AiTaskService", "StoryContextAnalysisRepository"), List.of(
                            "WorkspaceManager", "AiTaskExecutionAuthorizationService",
                            "AiEngineBindingClient", "StoryContextCompletionPolicyResolver"), pythonArtifact);
            return;
        }

        AiTaskResultRequest callback = completedCallback(task);
        useCase.handleCallback(task.getCorrelationId(), callback);

        AiTask completed = aiTaskRepository.findById(taskId).orElseThrow();
        assertThat(completed.getStatus().name()).isEqualTo("COMPLETED");
        assertThat(objectMapper.writeValueAsString(completed.getContextSnapshot()))
                .isEqualTo(submittedSnapshotJson);
        assertThat(completed.getContextDigest()).isEqualTo(submittedContextDigest);
        assertThat(completed.getProjectionDigest()).isEqualTo(submittedProjectionDigest);
        assertThat(completed.getSubmissionDigest()).isEqualTo(submittedSubmissionDigest);
        AuthenticatedPrincipal tracePrincipal = new AuthenticatedPrincipal(
                fixture.principal.principalId(), fixture.principal.kind(),
                fixture.principal.authenticationSource(), fixture.principal.technicalActorId(),
                fixture.principal.delegationGrantId(), fixture.principal.delegatedProjectId(),
                "MCP_STORY_AGENT_READ_RESULT");
        assertThat(traceReader.readInvestigationTrace(tracePrincipal, taskId))
                .containsEntry("traceStatus", "NO_INVESTIGATION");
        StoryContextAnalysis persisted = storyContextAnalysisRepository.findAll().stream()
                .filter(value -> value.getAiTask().getId().equals(taskId))
                .findFirst().orElseThrow();
        assertThat(persisted.getContextDigest()).isEqualTo(task.getContextDigest());
        assertThat(persisted.getAnalysisSnapshot()).isNotEmpty();
        assertThat(analysisRepository.findById(task.getAnalysis().getId())).isPresent();
        writeArtifact("Q1-A-DEVLOG-CURRENT-r1", task, fixture.principal, callback, List.of(
                "AnalyzeStoryContextUseCase", "StoryContextPreparationService",
                "StoryContextSubmissionService", "StoryContextCallbackService",
                "StoryContextCallbackIdentityValidator", "StoryContextResultValidator",
                "AiTaskService", "StoryContextAnalysisRepository"), List.of(
                "AIEngineClient", "WorkspaceManager", "AiTaskExecutionAuthorizationService",
                "AiEngineBindingClient", "StoryContextCompletionPolicyResolver"));
    }

    @Test
    void q1AccountingForTaskWithoutInvestigationPersistsOutsideImmutableSnapshot(
            @TempDir Path workspace) throws Exception {
        Fixture fixture = fixture(workspace, false);
        Files.writeString(workspace.resolve("docs/q1-companion.md"),
                "The companion source adds an independent bounded qualification.\n");
        Files.createDirectories(workspace.resolve("src"));
        Files.writeString(workspace.resolve("src/Q1Behavior.java"),
                "final class Q1Behavior { boolean callbackAccepted() { return true; } }\n");
        Map<String, Object> budget = Map.of(
                "maxModelTurns", 8, "maxProviderCalls", 8,
                "maxToolOrActionOperations", 8, "maxReadBytesPerOperation", 64000,
                "maxReadTokensPerOperation", 8000, "maxWallClockSeconds", 120,
                "maxOutputTokensPerResponse", 32768);
        Map<String, Object> guidance = Map.of("evaluation", Map.of("q1Evaluation", Map.of(
                "contract", "devlog-ai-q1-technical-budgets-v1",
                "technicalBudgets", budget)));
        UUID taskId = useCase.execute(
                fixture.projectSlug, fixture.story.getId(), "engineering-story-context-analysis",
                List.of("docs/q1.md", "docs/q1-companion.md", "src/Q1Behavior.java"),
                guidance, "q1-a-accounting-persistence",
                fixture.principal, PROVIDER);
        AiTask submitted = aiTaskRepository.findById(taskId).orElseThrow();
        String submittedSnapshotJson = objectMapper.writeValueAsString(submitted.getContextSnapshot());
        String submittedDigest = submitted.getContextDigest();
        String submittedProjectionDigest = submitted.getProjectionDigest();
        String submittedSubmissionDigest = submitted.getSubmissionDigest();
        String submittedReferenceMappingJson = objectMapper.writeValueAsString(
                submitted.getAiReferenceMappingSnapshot());
        String submittedSelectedKnowledgeJson = objectMapper.writeValueAsString(
                submitted.getSelectedKnowledgeSnapshot());
        AiTaskResultRequest callback = completedCallback(submitted);
        @SuppressWarnings("unchecked")
        Map<String, Object> analysisPayload = new LinkedHashMap<>(
                (Map<String, Object>) objectMapper.convertValue(callback.analysisResult(), Map.class));
        @SuppressWarnings("unchecked")
        Map<String, Object> objective = (Map<String, Object>) analysisPayload.get("objectiveUnderstanding");
        @SuppressWarnings("unchecked")
        Map<String, Object> grounding = (Map<String, Object>) objective.get("grounding");
        @SuppressWarnings("unchecked")
        Map<String, Object> groundingContract =
                (Map<String, Object>) submitted.getContextSnapshot().get("groundingContract");
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> allowedReferences =
                (List<Map<String, Object>>) groundingContract.get("allowedGroundingReferences");
        assertThat(allowedReferences).hasSizeGreaterThanOrEqualTo(2);
        Map<String, Object> firstReference = allowedReferences.get(0);
        Map<String, Object> secondReference = allowedReferences.get(1);
        assertThat(firstReference.get("ref")).isNotEqualTo(secondReference.get("ref"));
        Map<String, Object> implementationReference = allowedReferences.stream()
                .filter(reference -> reference.get("provenance") instanceof Map<?, ?> provenance
                        && "src/Q1Behavior.java".equals(provenance.get("originatingFile")))
                .findFirst().orElseThrow(() -> new AssertionError(
                        "Core allow-list should retain the requested technical source: " + allowedReferences));
        Map<String, Object> documentationReference = allowedReferences.stream()
                .filter(reference -> reference.get("provenance") instanceof Map<?, ?> provenance
                        && String.valueOf(provenance.get("originatingFile")).startsWith("docs/"))
                .findFirst().orElseThrow(() -> new AssertionError(
                        "Core allow-list should retain a requested documentary source: " + allowedReferences));
        assertThat(implementationReference.get("provenance"))
                .isNotEqualTo(documentationReference.get("provenance"));
        grounding.put("claimSupport", List.of(
                Map.of(
                        "claim", "The requested source declares the bounded behavior.",
                        "classification", "FACTUAL_EXTRACTION",
                        "evidenceReferences", List.of(Map.of(
                                "reference", firstReference.get("ref"))),
                        "status", "SUPPORTED",
                        "qualification", ""),
                Map.of(
                        "claim", "The companion source contributes a separate qualification.",
                        "classification", "AI_INTERPRETATION",
                        "evidenceReferences", List.of(Map.of(
                                "reference", secondReference.get("ref"))),
                        "status", "PARTIALLY_SUPPORTED",
                        "qualification", "The companion source alone does not establish the full conclusion."),
                Map.of(
                        "claim", "The objective is supported jointly by two complementary sources.",
                        "classification", "AI_INTERPRETATION",
                        "evidenceReferences", List.of(
                                Map.of("reference", firstReference.get("ref")),
                                Map.of("reference", secondReference.get("ref"))),
                        "status", "SUPPORTED",
                        "qualification", ""),
                Map.of(
                        "claim", "A separate material subclaim is not established by this authorized context.",
                        "classification", "AI_INTERPRETATION",
                        "evidenceReferences", List.of(),
                        "status", "NOT_ESTABLISHED",
                        "qualification", "The submitted sources do not establish this subclaim."),
                Map.of(
                        "claim", "The Story states the intended callback behavior.",
                        "classification", "FACTUAL_EXTRACTION",
                        "evidenceReferences", List.of(Map.of(
                                "reference", documentationReference.get("ref"))),
                        "status", "PARTIALLY_SUPPORTED",
                        "qualification", "This is documentary intent, not evidence of runtime behavior."),
                Map.of(
                        "claim", "The selected implementation contains the callback behavior.",
                        "classification", "FACTUAL_EXTRACTION",
                        "evidenceReferences", List.of(Map.of(
                                "reference", implementationReference.get("ref"))),
                        "status", "PARTIALLY_SUPPORTED",
                        "qualification", "This source shows an implementation detail, not the complete runtime outcome."),
                Map.of(
                        "claim", "The sources provide conflicting accounts of the material behavior.",
                        "classification", "AI_INTERPRETATION",
                        "evidenceReferences", List.of(
                                Map.of("reference", documentationReference.get("ref")),
                                Map.of("reference", implementationReference.get("ref"))),
                        "status", "CONTRADICTED",
                        "qualification", "Both source references are retained; this result does not select a winner.")));
        analysisPayload.put("uncertainties", List.of(Map.of(
                "description", "The selected context does not establish the complete subclaim.",
                "reason", "The available sources cover only bounded portions of the requested behavior.",
                "relatedEvidence", List.of())));
        analysisPayload.put("missingInformation", List.of(Map.of(
                "description", "Runtime observation of the callback outcome.",
                "reason", "The selected documentation and source file do not establish the runtime result.",
                "suggestedSources", List.of("provider-free runtime test"))));
        var claimSupportedResult = objectMapper.convertValue(
                analysisPayload,
                com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.class);
        Map<String, Object> accounting = Map.ofEntries(
                Map.entry("contract", "devlog-ai-q1-technical-budgets-v1"),
                Map.entry("budget", budget), Map.entry("modelTurns", 0),
                Map.entry("generations", 0), Map.entry("providerCalls", 0),
                Map.entry("providerRetries", 0), Map.entry("networkAttempts", 0),
                Map.entry("toolOrActionOperations", 0),
                Map.entry("providerOutputTokenMeasurement", "UNKNOWN"),
                Map.entry("providerIdentity", "q1-mock"),
                Map.entry("providerExecutionMode", "IN_PROCESS_TEST_DOUBLE"),
                Map.entry("elapsedMillis", 0));
        AiTaskResultRequest callbackWithAccounting = new AiTaskResultRequest(
                callback.correlationId(), callback.externalJobId(), callback.status(),
                callback.completedAt(), callback.proposals(), callback.error(), callback.promptExecution(),
                callback.synthesis(), claimSupportedResult, callback.followUpResult(),
                callback.interactionTraces(), callback.investigationStopReason(),
                callback.investigationProviderGenerationCount(), callback.investigationProviderElapsedMillis(),
                callback.investigationProviderOutputTokens(), callback.investigationProtocol(), accounting);

        agentCallbackFacade.callback(taskId, callbackWithAccounting);

        AiTask persisted = aiTaskRepository.findById(taskId).orElseThrow();
        assertThat(persisted.getStatus().name()).isEqualTo("COMPLETED");
        assertThat(objectMapper.writeValueAsString(persisted.getContextSnapshot()))
                .isEqualTo(submittedSnapshotJson);
        assertThat(persisted.getContextDigest()).isEqualTo(submittedDigest);
        assertThat(persisted.getProjectionDigest()).isEqualTo(submittedProjectionDigest);
        assertThat(persisted.getSubmissionDigest()).isEqualTo(submittedSubmissionDigest);
        assertThat(objectMapper.writeValueAsString(persisted.getAiReferenceMappingSnapshot()))
                .isEqualTo(submittedReferenceMappingJson);
        assertThat(objectMapper.writeValueAsString(persisted.getSelectedKnowledgeSnapshot()))
                .isEqualTo(submittedSelectedKnowledgeJson);
        assertThat(persisted.getInvestigationState().get("q1EvaluationAccounting")).isEqualTo(accounting);
        assertThat(persisted.getInvestigationState())
                .doesNotContainKeys("initialized", "executionId", "actions", "protocolEvents");
        var persistedResult = storyContextAnalysisQueryService.findByAiTaskId(taskId).orElseThrow();
        var persistedClaims = persistedResult.objectiveUnderstanding().grounding().claimSupport();
        assertThat(persistedClaims).hasSize(7);
        assertThat(persistedClaims.get(0).status()).isEqualTo(
                com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult
                        .ClaimSupportStatus.SUPPORTED);
        assertThat(persistedClaims.get(0).evidenceReferences().getFirst().reference())
                .isEqualTo(firstReference.get("ref"));
        assertThat(persistedClaims.get(1).status()).isEqualTo(
                com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult
                        .ClaimSupportStatus.PARTIALLY_SUPPORTED);
        assertThat(persistedClaims.get(1).qualification())
                .isEqualTo("The companion source alone does not establish the full conclusion.");
        assertThat(persistedClaims.get(1).evidenceReferences().getFirst().reference())
                .isEqualTo(secondReference.get("ref"));
        assertThat(persistedClaims.get(2).evidenceReferences())
                .extracting(com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef::reference)
                .containsExactly(String.valueOf(firstReference.get("ref")),
                        String.valueOf(secondReference.get("ref")));
        assertThat(persistedClaims.get(3).status()).isEqualTo(
                com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult
                        .ClaimSupportStatus.NOT_ESTABLISHED);
        assertThat(persistedClaims.get(3).evidenceReferences()).isEmpty();
        assertThat(persistedClaims.get(3).qualification())
                .isEqualTo("The submitted sources do not establish this subclaim.");
        assertThat(persistedClaims.get(4).evidenceReferences().getFirst().reference())
                .isEqualTo(documentationReference.get("ref"));
        assertThat(persistedClaims.get(4).qualification())
                .isEqualTo("This is documentary intent, not evidence of runtime behavior.");
        assertThat(persistedClaims.get(5).evidenceReferences().getFirst().reference())
                .isEqualTo(implementationReference.get("ref"));
        assertThat(persistedClaims.get(5).qualification())
                .isEqualTo("This source shows an implementation detail, not the complete runtime outcome.");
        assertThat(persistedClaims.get(6).status()).isEqualTo(
                com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult
                        .ClaimSupportStatus.CONTRADICTED);
        assertThat(persistedClaims.get(6).evidenceReferences())
                .extracting(com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef::reference)
                .containsExactly(String.valueOf(documentationReference.get("ref")),
                        String.valueOf(implementationReference.get("ref")));
        assertThat(persistedClaims.get(6).qualification())
                .isEqualTo("Both source references are retained; this result does not select a winner.");
        assertThat(persistedResult.uncertainties()).hasSize(1);
        assertThat(persistedResult.missingInformation()).hasSize(1);
        AuthenticatedPrincipal tracePrincipal = new AuthenticatedPrincipal(
                fixture.principal.principalId(), fixture.principal.kind(),
                fixture.principal.authenticationSource(), fixture.principal.technicalActorId(),
                fixture.principal.delegationGrantId(), fixture.principal.delegatedProjectId(),
                "MCP_STORY_AGENT_READ_RESULT");
        Map<?, ?> trace = traceReader.readInvestigationTrace(tracePrincipal, taskId);
        assertThat(trace.get("traceStatus")).isEqualTo("NO_INVESTIGATION");
        assertThat(((Map<?, ?>) trace.get("evaluationAccounting")).get("providerCalls")).isEqualTo(0);
    }

    @Test
    void boundedActionsTraverseRealCoreValidationExecutionAndSnapshotLedger(
            @TempDir Path workspace) throws Exception {
        Assumptions.assumeTrue(selected("Q1-C-DEVLOG-ENGINEERING-ANALYST-r1"));
        Fixture fixture = fixture(workspace, true);

        UUID taskId = useCase.execute(
                fixture.projectSlug, fixture.story.getId(), "engineering-story-context-analysis",
                List.of("docs/q1.md"), q1EvaluationGuidance(investigationGuidance()), "q1-c-integration",
                fixture.principal, PROVIDER);
        AiTask task = aiTaskRepository.findById(taskId).orElseThrow();
        preserveHistoricalV2Investigation(task);
        Map<String, Object> submittedSnapshot = new LinkedHashMap<>(task.getContextSnapshot());
        String submittedSnapshotJson = objectMapper.writeValueAsString(task.getContextSnapshot());
        String submittedContextDigest = task.getContextDigest();
        String submittedProjectionDigest = task.getProjectionDigest();
        String submittedSubmissionDigest = task.getSubmissionDigest();
        String submittedReferenceMappingJson = objectMapper.writeValueAsString(
                task.getAiReferenceMappingSnapshot());
        String submittedSelectedKnowledgeJson = objectMapper.writeValueAsString(
                task.getSelectedKnowledgeSnapshot());
        Map<?, ?> investigation = (Map<?, ?>) task.getContextSnapshot().get("investigation");
        UUID executionId = UUID.fromString(String.valueOf(investigation.get("executionId")));

        if (Boolean.getBoolean("q1.core.fullPython")) {
            Map<String, Object> pythonArtifact = runPythonInvestigation(task, workspace);
            AiTask completed = aiTaskRepository.findById(taskId).orElseThrow();
            assertThat(completed.getStatus().name()).isEqualTo("COMPLETED");
            assertQ1Accounting(completed, 2);
            assertThat(objectMapper.writeValueAsString(completed.getContextSnapshot()))
                    .isEqualTo(submittedSnapshotJson);
            assertThat(completed.getContextDigest()).isEqualTo(submittedContextDigest);
            assertThat(completed.getProjectionDigest()).isEqualTo(submittedProjectionDigest);
            assertThat(completed.getSubmissionDigest()).isEqualTo(submittedSubmissionDigest);
            AuthenticatedPrincipal tracePrincipal = new AuthenticatedPrincipal(
                    fixture.principal.principalId(), fixture.principal.kind(),
                    fixture.principal.authenticationSource(), fixture.principal.technicalActorId(),
                    fixture.principal.delegationGrantId(), fixture.principal.delegatedProjectId(),
                    "MCP_STORY_AGENT_READ_RESULT");
            Map<?, ?> persistedTrace = traceReader.readInvestigationTrace(tracePrincipal, taskId);
            assertThat(persistedTrace.get("traceStatus")).isEqualTo("COMPLETE");
            assertThat((List<?>) persistedTrace.get("coreActions")).hasSize(2);
            assertThat(((Map<?, ?>) persistedTrace.get("usage")).get("retrievalCalls")).isEqualTo(2);
            assertThat(((Map<?, ?>) persistedTrace.get("usage")).get("providerOutputTokens")).isEqualTo(300);
            StoryContextAnalysis persisted = storyContextAnalysisRepository.findAll().stream()
                    .filter(value -> value.getAiTask().getId().equals(taskId))
                    .findFirst().orElseThrow();
            assertThat(persisted.getAnalysisSnapshot()).isNotEmpty();
            writeArtifact("Q1-C-DEVLOG-ENGINEERING-ANALYST-r1", completed, fixture.principal,
                    completedCallback(completed), List.of(
                            "AnalyzeStoryContextUseCase", "StoryContextPreparationService",
                            "StoryContextSubmissionService", "StoryContextInvestigationActionService",
                            "InvestigationCapabilityExecutionService", "StoryContextAgentProtocolController",
                            "StoryContextAgentCallbackFacade", "StoryContextCallbackService",
                            "StoryContextCallbackIdentityValidator", "StoryContextResultValidator",
                            "AiTaskService", "StoryContextAnalysisRepository"), List.of(
                            "AIEngineClient", "WorkspaceManager", "AiTaskExecutionAuthorizationService",
                            "AiEngineBindingClient", "StoryContextCompletionPolicyResolver"), pythonArtifact);
            return;
        }

        var search = actionService.execute(fixture.principal, taskId, action(
                fixture.projectSlug, "SEARCH_EVIDENCE", "search-1", executionId, task, "Core", null));
        assertThat(search.duplicate()).isFalse();
        assertThat(search.result()).containsKeys("outcome", "groundingContract", "groundingDigest");

        var read = actionService.execute(fixture.principal, taskId, action(
                fixture.projectSlug, "READ_EVIDENCE_RANGE", "read-1", executionId, task, null, "docs/q1.md"));
        assertThat(read.duplicate()).isFalse();
        assertThat(read.result()).containsEntry("kind", "READ_EVIDENCE_RANGE");

        AiTask updated = aiTaskRepository.findById(taskId).orElseThrow();
        Map<?, ?> updatedInvestigation = updated.getInvestigationState();
        assertThat((List<?>) updatedInvestigation.get("actions")).hasSize(2);
        assertThat(((Map<?, ?>) updatedInvestigation.get("usage")).get("steps")).isEqualTo(2);
        assertThat(updated.getContextSnapshot()).isEqualTo(submittedSnapshot);
        assertThat(objectMapper.writeValueAsString(updated.getContextSnapshot()))
                .isEqualTo(submittedSnapshotJson);

        AiTaskResultRequest callback = completedCallbackWithInvestigationProtocol(updated);
        agentCallbackFacade.callback(taskId, callback);
        AiTask completed = aiTaskRepository.findById(taskId).orElseThrow();
        assertThat(completed.getStatus().name()).isEqualTo("COMPLETED");
        assertThat(completed.getContextSnapshot()).isEqualTo(submittedSnapshot);
        assertThat(objectMapper.writeValueAsString(completed.getContextSnapshot()))
                .isEqualTo(submittedSnapshotJson);
        assertThat(completed.getContextDigest()).isEqualTo(submittedContextDigest);
        assertThat(completed.getProjectionDigest()).isEqualTo(submittedProjectionDigest);
        assertThat(completed.getSubmissionDigest()).isEqualTo(submittedSubmissionDigest);
        assertThat(objectMapper.writeValueAsString(completed.getAiReferenceMappingSnapshot()))
                .isEqualTo(submittedReferenceMappingJson);
        assertThat(objectMapper.writeValueAsString(completed.getSelectedKnowledgeSnapshot()))
                .isEqualTo(submittedSelectedKnowledgeJson);
        String terminalExecutionState = objectMapper.writeValueAsString(completed.getInvestigationState());
        var duplicateAcknowledgement = agentCallbackFacade.callback(taskId, callback);
        assertThat(duplicateAcknowledgement.duplicate()).isTrue();
        AiTask afterDuplicate = aiTaskRepository.findById(taskId).orElseThrow();
        assertThat(objectMapper.writeValueAsString(afterDuplicate.getContextSnapshot()))
                .isEqualTo(submittedSnapshotJson);
        assertThat(objectMapper.writeValueAsString(afterDuplicate.getInvestigationState()))
                .isEqualTo(terminalExecutionState);
        AiTaskResultRequest contradictory = new AiTaskResultRequest(callback.correlationId(),
                "contradictory-job", callback.status(), callback.completedAt(), callback.proposals(),
                callback.error(), callback.promptExecution(), callback.synthesis(), callback.analysisResult(),
                callback.followUpResult(), callback.interactionTraces(), callback.investigationStopReason(),
                callback.investigationProviderGenerationCount(), callback.investigationProviderElapsedMillis(),
                callback.investigationProviderOutputTokens(), callback.investigationProtocol(),
                callback.evaluationAccounting());
        assertThatThrownBy(() -> agentCallbackFacade.callback(taskId, contradictory))
                .isInstanceOf(RuntimeException.class);
        AiTask afterConflict = aiTaskRepository.findById(taskId).orElseThrow();
        assertThat(objectMapper.writeValueAsString(afterConflict.getContextSnapshot()))
                .isEqualTo(submittedSnapshotJson);
        assertThat(objectMapper.writeValueAsString(afterConflict.getInvestigationState()))
                .isEqualTo(terminalExecutionState);
        AuthenticatedPrincipal tracePrincipal = new AuthenticatedPrincipal(
                fixture.principal.principalId(), fixture.principal.kind(),
                fixture.principal.authenticationSource(), fixture.principal.technicalActorId(),
                fixture.principal.delegationGrantId(), fixture.principal.delegatedProjectId(),
                "MCP_STORY_AGENT_READ_RESULT");
        Map<?, ?> persistedTrace = traceReader.readInvestigationTrace(tracePrincipal, taskId);
        assertThat(persistedTrace.get("traceStatus")).isEqualTo("COMPLETE");
        assertThat((List<?>) persistedTrace.get("coreActions")).hasSize(2);
        assertThat(((Map<?, ?>) persistedTrace.get("usage")).get("retrievalCalls")).isEqualTo(2);
        assertThat(((Map<?, ?>) persistedTrace.get("usage")).get("providerOutputTokens")).isEqualTo(200);
        writeArtifact("Q1-C-DEVLOG-ENGINEERING-ANALYST-r1", updated, fixture.principal, callback, List.of(
                "AnalyzeStoryContextUseCase", "StoryContextPreparationService",
                "StoryContextSubmissionService", "StoryContextInvestigationActionService",
                "InvestigationCapabilityExecutionService", "StoryContextCallbackService",
                "StoryContextCallbackIdentityValidator", "StoryContextResultValidator",
                "AiTaskService", "StoryContextAnalysisRepository"), List.of(
                "AIEngineClient", "WorkspaceManager", "AiTaskExecutionAuthorizationService",
                "AiEngineBindingClient", "StoryContextCompletionPolicyResolver"));
    }

    @Test
    void invalidPlanRetryFailureCallbackIsAcceptedPersistedAndReadBackThroughCore(
            @TempDir Path workspace) throws Exception {
        Assumptions.assumeTrue(Boolean.getBoolean("q1.core.fullPython"));
        assertPythonLifecycleCallback(
                workspace, "invalid-plan-failure", AiTaskStatus.FAILED, 2, 0, 1_894, false);
    }

    @Test
    void invalidPlanRecoveryExecutesCoreEvidenceAndPersistsGroundedFinalCallback(
            @TempDir Path workspace) throws Exception {
        Assumptions.assumeTrue(Boolean.getBoolean("q1.core.fullPython"));
        assertPythonLifecycleCallback(
                workspace, "invalid-plan-recovery", AiTaskStatus.COMPLETED, 3, 1, 1_794, true);
    }

    private void assertPythonLifecycleCallback(
            Path workspace, String scenario, AiTaskStatus expectedStatus,
            int expectedProviderCalls, int expectedActions, int expectedOutputTokens,
            boolean expectGroundedResult) throws Exception {
        Fixture fixture = fixture(workspace, true);
        UUID taskId = useCase.execute(
                fixture.projectSlug, fixture.story.getId(), "engineering-story-context-analysis",
                List.of("docs/q1.md"),
                q1EvaluationGuidance(investigationGuidance("docs", 4, 8_000)),
                "q1-c-" + scenario, fixture.principal, PROVIDER);
        AiTask submitted = aiTaskRepository.findById(taskId).orElseThrow();
        // Q1 C replays the historical PLAN-first v2 contract. Keep that
        // compatibility fixture explicitly versioned rather than exercising
        // the newly Core-selected v3 Story 0284 path.
        preserveHistoricalV2Investigation(submitted);
        String submittedSnapshotJson = objectMapper.writeValueAsString(submitted.getContextSnapshot());
        String submittedContextDigest = submitted.getContextDigest();
        String submittedProjectionDigest = submitted.getProjectionDigest();
        String submittedSubmissionDigest = submitted.getSubmissionDigest();
        String submittedReferenceMappingJson = objectMapper.writeValueAsString(
                submitted.getAiReferenceMappingSnapshot());
        String submittedSelectedKnowledgeJson = objectMapper.writeValueAsString(
                submitted.getSelectedKnowledgeSnapshot());
        Map<?, ?> submittedInvestigation = (Map<?, ?>) submitted.getContextSnapshot().get("investigation");
        Map<?, ?> testBudget = (Map<?, ?>) submittedInvestigation.get("budget");
        assertThat(testBudget.get("maximumProviderOutputTokens"))
                .as("test-only Core lifecycle output ceiling").isEqualTo(8_000);

        Map<String, Object> pythonArtifact = runPythonInvestigation(submitted, workspace, scenario);
        assertThat(pythonArtifact)
                .containsEntry("scenario", scenario)
                .containsEntry("callbackStatus", expectedStatus.name())
                .containsEntry("providerCalls", expectedProviderCalls)
                .containsEntry("providerOutputTokens", expectedOutputTokens)
                .containsEntry("externalProviderCalls", 0)
                .containsEntry("externalNetworkCalls", 0);
        Map<?, ?> acknowledgement = (Map<?, ?>) pythonArtifact.get("callbackAcknowledgement");
        assertThat(acknowledgement.get("acknowledged")).isEqualTo(true);
        assertThat(acknowledgement.get("taskStatus")).isEqualTo(expectedStatus.name());

        Map<?, ?> callback = (Map<?, ?>) pythonArtifact.get("pythonCallback");
        assertThat(callback.get("status")).isEqualTo(expectedStatus.name());
        assertThat(callback.get("investigationProviderGenerationCount")).isEqualTo(expectedProviderCalls);
        assertThat(callback.get("investigationProviderOutputTokens")).isEqualTo(expectedOutputTokens);
        List<?> interactionTraces = (List<?>) callback.get("interactionTraces");
        assertThat(interactionTraces).hasSize(expectedProviderCalls);
        List<Integer> generatedTokens = interactionTraces.stream()
                .map(trace -> ((Number) ((Map<?, ?>) trace).get("outputTokens")).intValue()).toList();
        assertThat(generatedTokens).containsExactlyElementsOf(scenario.equals("invalid-plan-failure")
                ? List.of(1_194, 700) : List.of(1_194, 300, 300));
        List<String> eventNames = ((List<?>) pythonArtifact.get("events")).stream()
                .map(event -> String.valueOf(((Map<?, ?>) event).get("event"))).toList();
        assertThat(eventNames).contains("CORE_CALLBACK_ACKNOWLEDGED");

        AiTask persisted = aiTaskRepository.findById(taskId).orElseThrow();
        assertThat(persisted.getStatus()).isEqualTo(expectedStatus);
        assertThat(objectMapper.writeValueAsString(persisted.getContextSnapshot()))
                .isEqualTo(submittedSnapshotJson);
        assertThat(persisted.getContextDigest()).isEqualTo(submittedContextDigest);
        assertThat(persisted.getProjectionDigest()).isEqualTo(submittedProjectionDigest);
        assertThat(persisted.getSubmissionDigest()).isEqualTo(submittedSubmissionDigest);
        assertThat(objectMapper.writeValueAsString(persisted.getAiReferenceMappingSnapshot()))
                .isEqualTo(submittedReferenceMappingJson);
        assertThat(objectMapper.writeValueAsString(persisted.getSelectedKnowledgeSnapshot()))
                .isEqualTo(submittedSelectedKnowledgeJson);
        assertQ1Accounting(persisted, expectedActions);
        Map<?, ?> persistedAccounting = (Map<?, ?>) persisted.getInvestigationState()
                .get("q1EvaluationAccounting");
        assertThat(persistedAccounting.get("providerCalls")).isEqualTo(expectedProviderCalls);
        assertThat(persistedAccounting.get("providerOutputTokens")).isEqualTo(expectedOutputTokens);
        assertThat(persistedAccounting.get("providerExecutionMode")).isEqualTo("IN_PROCESS_TEST_DOUBLE");
        assertThat(persisted.getInvestigationState().get("stopReason"))
                .isEqualTo(expectGroundedResult ? "SUFFICIENT_EVIDENCE" : "VALIDATION_FAILED");
        List<?> persistedActions = (List<?>) persisted.getInvestigationState().get("actions");
        assertThat(persistedActions == null ? List.of() : persistedActions).hasSize(expectedActions);

        AuthenticatedPrincipal tracePrincipal = new AuthenticatedPrincipal(
                fixture.principal.principalId(), fixture.principal.kind(),
                fixture.principal.authenticationSource(), fixture.principal.technicalActorId(),
                fixture.principal.delegationGrantId(), fixture.principal.delegatedProjectId(),
                "MCP_STORY_AGENT_READ_RESULT");
        Map<?, ?> readBack = traceReader.readInvestigationTrace(tracePrincipal, taskId);
        assertThat(readBack.get("aiTaskId")).isEqualTo(taskId);
        assertThat(((Map<?, ?>) readBack.get("usage")).get("providerOutputTokens"))
                .isEqualTo(expectedOutputTokens);
        Map<?, ?> readAccounting = (Map<?, ?>) readBack.get("evaluationAccounting");
        assertThat(readAccounting.get("providerCalls")).isEqualTo(expectedProviderCalls);
        assertThat(readAccounting.get("providerOutputTokens")).isEqualTo(expectedOutputTokens);
        assertThat((List<?>) readBack.get("coreActions")).hasSize(expectedActions);
        if (expectGroundedResult) {
            assertThat(readBack.get("traceStatus")).isEqualTo("COMPLETE");
            List<String> persistedEventTypes = ((List<?>) readBack.get("protocolEvents")).stream()
                    .map(event -> String.valueOf(((Map<?, ?>) event).get("eventType"))).toList();
            assertThat(persistedEventTypes).containsExactly("PLAN", "ACTION_DISPATCHED", "FINAL");
            Map<?, ?> pythonActionEvent = (Map<?, ?>) ((List<?>) pythonArtifact.get("events")).get(1);
            Map<?, ?> actionResponse = (Map<?, ?>) pythonActionEvent.get("result");
            Map<?, ?> coreResult = (Map<?, ?>) actionResponse.get("result");
            List<?> evidence = (List<?>) coreResult.get("evidence");
            assertThat(evidence).isNotEmpty();
            String dynamicReference = String.valueOf(((Map<?, ?>) evidence.getFirst()).get("reference"));
            assertThat(dynamicReference).matches("story:[0-9a-f-]{36}");
            StoryContextAnalysis analysis = storyContextAnalysisRepository.findAll().stream()
                    .filter(value -> value.getAiTask().getId().equals(taskId))
                    .findFirst().orElseThrow();
            String persistedAnalysis = objectMapper.writeValueAsString(analysis.getAnalysisSnapshot());
            assertThat(persistedAnalysis).contains(dynamicReference);
        } else {
            assertThat(readBack.get("traceStatus")).isEqualTo("NO_INVESTIGATION");
            assertThat((List<?>) readBack.get("protocolEvents")).isEmpty();
            assertThat((List<?>) readBack.get("coreActions")).isEmpty();
            assertThat(storyContextAnalysisRepository.findAll().stream()
                    .noneMatch(value -> value.getAiTask().getId().equals(taskId))).isTrue();
        }
    }

    @Test
    void story0284IndependentFixtureDiscoversReadsAndGroundsOnlyAtPinnedRevision(
            @TempDir Path workspace) throws Exception {
        Assumptions.assumeTrue(selected("story0284"));
        Map<String, Object> independent = readStory0284Fixture();
        String path = String.valueOf(independent.get("sourcePath"));
        String sourceContent = String.valueOf(independent.get("sourceContent"));
        Map<?, ?> oracle = (Map<?, ?>) independent.get("oracle");
        String requiredText = String.valueOf(oracle.get("requiredEvidenceText"));
        String question = String.valueOf(independent.get("question"));

        GitFixture gitFixture = gitFixture(workspace, path, sourceContent);
        assertThat(gitFixture.revision()).matches("[0-9a-f]{40,64}");
        Fixture fixture = fixture(
                workspace, true, gitFixture.remote().toUri().toString(), gitFixture.revision());
        GitWorkspaceManager pinnedWorkspaces = new GitWorkspaceManager(
                workspace.resolve("story0284-pinned-workspaces").toString(),
                new ProcessGitCommandExecutor());
        doAnswer(invocation -> pinnedWorkspaces.synchronize(
                invocation.getArgument(0), invocation.getArgument(1)))
                .when(workspaceManager).synchronize(any(), any());

        Map<String, Object> guidance = investigationGuidance(
                "src/main/java/fixture/cache", 3, 20_000, 600_000);
        guidance.put("focus", question);
        UUID taskId = useCase.execute(
                fixture.projectSlug(), fixture.story().getId(),
                "engineering-story-context-analysis", List.of(), guidance,
                "story0284-independent-cache-staleness", fixture.principal(), PROVIDER,
                gitFixture.revision());
        AiTask submitted = aiTaskRepository.findById(taskId).orElseThrow();
        PromptRequest submittedRequest = aiEngineClient.lastRequest;
        assertThat(submittedRequest).isNotNull();
        Map<?, ?> initializedInvestigation =
                (Map<?, ?>) submittedRequest.metadata().get("investigation");
        assertThat(initializedInvestigation.get("protocolVersion"))
                .isEqualTo("story-context-agent-protocol/v3");
        assertThat(initializedInvestigation.get("requiredEvidence")).isEqualTo(false);
        Map<?, ?> timing = (Map<?, ?>) initializedInvestigation.get("temporalEnvelope");
        assertThat(timing.get("contractVersion")).isEqualTo("story-context-temporal-envelope/v1");
        assertThat(Instant.parse((String) timing.get("deadlineAt"))).isEqualTo(submitted.getDeadlineAt());
        assertThat(Instant.parse((String) timing.get("permissionsExpireAt"))).isAfter(submitted.getDeadlineAt());
        assertThat(Instant.parse((String) timing.get("issuedAt"))).isBefore(submitted.getDeadlineAt());
        assertThat(submittedRequest.metadata()).doesNotContainKey("lossDiagnostics");
        assertThat(submittedRequest.metadata().toString()).doesNotContain(requiredText);
        assertThat(submitted.getContextSnapshot().toString()).doesNotContain(requiredText);
        Map<String, Object> submittedSnapshot = new LinkedHashMap<>(submitted.getContextSnapshot());
        String submittedSnapshotJson = objectMapper.writeValueAsString(submittedSnapshot);
        String submittedContextDigest = submitted.getContextDigest();
        String submittedProjectionDigest = submitted.getProjectionDigest();
        String submittedSubmissionDigest = submitted.getSubmissionDigest();
        assertThat(submitted.getContextSnapshot().toString()).doesNotContain(path);

        Path changedHeadSource = gitFixture.remote().resolve(path);
        Files.writeString(changedHeadSource,
                sourceContent + "\n// HEAD_ONLY_CHANGE_MUST_NOT_BE_USED\n");
        git(gitFixture.remote(), "add", path);
        git(gitFixture.remote(), "commit", "-m", "Change only the current HEAD fixture");
        String changedHeadRevision = git(gitFixture.remote(), "rev-parse", "HEAD");
        assertThat(changedHeadRevision).isNotEqualTo(gitFixture.revision());

        Map<String, Object> pythonArtifact = runPythonInvestigation(
                submitted, workspace, "story0284");
        assertThat(pythonArtifact).containsEntry("providerCalls", 3)
                .containsEntry("callbackStatus", "COMPLETED")
                .containsEntry("providerOutputTokens", 300)
                .containsEntry("externalProviderCalls", 0)
                .containsEntry("externalNetworkCalls", 0);
        List<?> decisions = (List<?>) pythonArtifact.get("decisions");
        assertThat(decisions).hasSize(3);
        assertThat(((Map<?, ?>) decisions.get(0)).get("phase")).isEqualTo("ACTION");
        assertThat(((Map<?, ?>) decisions.get(1)).get("phase")).isEqualTo("ACTION");
        assertThat(((Map<?, ?>) decisions.get(2)).get("phase")).isEqualTo("FINAL");

        List<?> events = (List<?>) pythonArtifact.get("events");
        List<?> requested = events.stream()
                .filter(Map.class::isInstance).map(Map.class::cast)
                .filter(event -> "PYTHON_ACTION_REQUESTED".equals(event.get("event")))
                .toList();
        assertThat(requested).hasSize(2);
        List<?> requestedKinds = requested.stream().map(raw ->
                ((Map<?, ?>) ((Map<?, ?>) raw).get("action")).get("kind")).toList();
        assertThat(String.join(",", requestedKinds.stream().map(String::valueOf).toList()))
                .isEqualTo("SEARCH_EVIDENCE,READ_EVIDENCE_RANGE");
        List<?> returned = events.stream()
                .filter(Map.class::isInstance).map(Map.class::cast)
                .filter(event -> "PYTHON_EVIDENCE_RECEIVED".equals(event.get("event")))
                .map(event -> (Map<?, ?>) ((Map<?, ?>) event.get("result")).get("result"))
                .toList();
        assertThat(returned).hasSize(2);
        Map<?, ?> searchResult = (Map<?, ?>) returned.get(0);
        Map<?, ?> readResult = (Map<?, ?>) returned.get(1);
        assertThat(searchResult.get("outcome")).isEqualTo("RESULTS");
        List<?> discovered = (List<?>) searchResult.get("evidence");
        assertThat(discovered.stream().map(raw -> (Map<?, ?>) raw)
                .anyMatch(item -> path.equals(item.get("path"))
                        && gitFixture.revision().equals(item.get("revision")))).isTrue();
        assertThat(readResult.get("outcome")).isEqualTo("RESULTS");
        assertThat(readResult.get("path")).isEqualTo(path);
        assertThat(readResult.get("revision")).isEqualTo(gitFixture.revision());
        assertThat(readResult.get("startLine")).isEqualTo(4);
        assertThat(readResult.get("endLine")).isEqualTo(4);
        Map<?, ?> readEvidence = (Map<?, ?>) ((List<?>) readResult.get("evidence")).getFirst();
        assertThat(readEvidence.get("content").toString()).contains(requiredText);
        assertThat(readEvidence.get("content").toString()).doesNotContain("HEAD_ONLY_CHANGE_MUST_NOT_BE_USED");
        assertThat(readEvidence.get("citable")).isEqualTo(true);
        String canonicalReference = String.valueOf(readEvidence.get("reference"));
        assertThat(canonicalReference).contains(path).contains(gitFixture.revision());

        AiTask completed = aiTaskRepository.findById(taskId).orElseThrow();
        assertThat(completed.getStatus().name()).isEqualTo("COMPLETED");
        assertThat(objectMapper.writeValueAsString(completed.getContextSnapshot()))
                .isEqualTo(submittedSnapshotJson);
        assertThat(completed.getContextDigest()).isEqualTo(submittedContextDigest);
        assertThat(completed.getProjectionDigest()).isEqualTo(submittedProjectionDigest);
        assertThat(completed.getSubmissionDigest()).isEqualTo(submittedSubmissionDigest);
        assertThat(((List<?>) completed.getInvestigationState().get("actions"))).hasSize(2);
        String persistedInvestigation = objectMapper.writeValueAsString(completed.getInvestigationState());
        assertThat(persistedInvestigation).contains(requiredText, canonicalReference, gitFixture.revision());
        StoryContextAnalysis persistedAnalysis = storyContextAnalysisRepository.findAll().stream()
                .filter(value -> value.getAiTask().getId().equals(taskId))
                .findFirst().orElseThrow();
        String persistedAnalysisJson = objectMapper.writeValueAsString(persistedAnalysis.getAnalysisSnapshot());
        assertThat(persistedAnalysisJson).contains(
                "The configured maximum stale-cache duration is 45 seconds.",
                canonicalReference, requiredText, gitFixture.revision());

        Map<?, ?> protocol = (Map<?, ?>) pythonArtifact.get("investigationProtocol");
        Map<?, ?> attempts = (Map<?, ?>) protocol.get("attemptAccounting");
        Map<?, ?> inputTokens = (Map<?, ?>) attempts.get("providerInputTokens");
        assertThat(inputTokens.get("measurementStatus")).isEqualTo("UNKNOWN");
        assertThat(inputTokens.get("value")).isNull();
        Map<?, ?> serialization = (Map<?, ?>) protocol.get("serializationAccounting");
        assertThat(serialization.get("measurementStatus")).isEqualTo("MEASURED");
        List<?> generationBytes = (List<?>) serialization.get("perGeneration");
        assertThat(generationBytes).hasSize(3);
        long summedBytes = generationBytes.stream().mapToLong(value -> ((Number) value).longValue()).sum();
        assertThat(((Number) serialization.get("cumulative")).longValue()).isEqualTo(summedBytes);
        assertThat(pythonArtifact).containsEntry("sourceRevision", gitFixture.revision())
                .containsEntry("canonicalEvidenceReference", canonicalReference);
    }

    @Test
    void dynamicallyReadRangeIsPersistedGroundedByCallbackAndTaskScoped(
            @TempDir Path workspace) throws Exception {
        String path = "docs/q1.md";
        String marker = "DYNAMIC_RANGE_GROUNDING_MARKER";
        String fileText = java.util.stream.IntStream.rangeClosed(1, 500)
                .mapToObj(line -> line == 200
                        ? "LINE-200 Core resolves and persists " + marker
                        : "LINE-" + line + "-" + "x".repeat(32))
                .collect(java.util.stream.Collectors.joining("\n"));
        GitFixture gitFixture = gitFixture(workspace, path, fileText);
        Fixture fixture = fixture(workspace, true, gitFixture.remote().toUri().toString(),
                gitFixture.revision());
        GitWorkspaceManager pinnedWorkspaces = new GitWorkspaceManager(
                workspace.resolve("pinned-workspaces").toString(), new ProcessGitCommandExecutor());
        doAnswer(invocation -> pinnedWorkspaces.synchronize(
                invocation.getArgument(0), invocation.getArgument(1)))
                .when(workspaceManager).synchronize(any(), any());
        Files.createDirectories(workspace.resolve("docs"));
        Map<String, Object> guidance = investigationGuidance("docs");
        guidance.put("causalAnswerRequired", true);
        guidance.put("relationAsked", "does Core persist and validate the requested range");
        guidance.put("causalRelationship", Map.of(
                "source", "Core",
                "target", "dynamic source range",
                "relationAsked", "does Core persist and validate the requested range",
                "answerRequired", true));

        UUID taskId = useCase.execute(
                fixture.projectSlug, fixture.story.getId(), "engineering-story-context-analysis",
                List.of(), guidance, "dynamic-range-grounding", fixture.principal, PROVIDER);
        AiTask task = aiTaskRepository.findById(taskId).orElseThrow();
        preserveHistoricalV2Investigation(task);
        Map<String, Object> submittedSnapshot = new LinkedHashMap<>(task.getContextSnapshot());
        String submittedDigest = task.getContextDigest();
        String submittedProjectionDigest = task.getProjectionDigest();
        String submittedSubmissionDigest = task.getSubmissionDigest();
        String submittedSnapshotJson = objectMapper.writeValueAsString(submittedSnapshot);
        assertThat(submittedSnapshotJson).doesNotContain(marker);
        Map<?, ?> initialGrounding = (Map<?, ?>) submittedSnapshot.get("groundingContract");
        List<?> initialReferences = (List<?>) initialGrounding.get("allowedGroundingReferences");
        assertThat(initialReferences).isNotEmpty();
        String initialGroundingJson = objectMapper.writeValueAsString(initialGrounding);

        Map<?, ?> investigation = (Map<?, ?>) submittedSnapshot.get("investigation");
        UUID executionId = UUID.fromString(String.valueOf(investigation.get("executionId")));
        var read = actionService.execute(fixture.principal, taskId, new InvestigationActionRequest(
                "READ_EVIDENCE_RANGE", "dynamic-range-read", fixture.projectSlug, gitFixture.revision(),
                "read the pinned source range",
                new InvestigationActionRequest.Limits(1, 10_000, 2_000),
                null, path, new InvestigationActionRequest.Range(200, 200),
                "story-context-agent-protocol/v2", executionId, task.getId(),
                task.getCorrelationId(), task.getProvider(), task.getCredentialBindingId(),
                100, 1, 1L));
        assertThat(read.duplicate()).isFalse();
        Map<?, ?> actionResult = read.result();
        assertThat(actionResult.get("outcome"))
                .withFailMessage("action rejection: %s / %s",
                        actionResult.get("rejectionCode"), actionResult.get("rejectionMessage"))
                .isEqualTo("RESULTS");
        Map<?, ?> returnedEvidence = (Map<?, ?>) ((List<?>) actionResult.get("evidence")).getFirst();
        String generatedReference = String.valueOf(returnedEvidence.get("reference"));
        assertThat(returnedEvidence.get("content").toString()).contains(marker);
        assertThat(returnedEvidence.get("revision")).isEqualTo(gitFixture.revision());
        assertThat(returnedEvidence.get("startLine")).isEqualTo(200);
        assertThat(returnedEvidence.get("endLine")).isEqualTo(200);
        assertThat(returnedEvidence.get("citable")).isEqualTo(true);
        assertThat(((Number) returnedEvidence.get("content").toString()
                .getBytes(java.nio.charset.StandardCharsets.UTF_8).length).longValue()).isLessThan(10_000);

        AiTask investigated = aiTaskRepository.findById(taskId).orElseThrow();
        assertThat(investigated.getInvestigationState()).isNotNull();
        assertThat(investigated.getContextSnapshot()).isEqualTo(submittedSnapshot);
        assertThat(investigated.getContextDigest()).isEqualTo(submittedDigest);
        assertThat(objectMapper.writeValueAsString(investigated.getInvestigationState())).contains(marker);
        assertThat(objectMapper.writeValueAsString(investigated.getInvestigationState()))
                .contains(generatedReference);
        for (Object initialReference : initialReferences) {
            assertThat(initialGroundingJson).contains(String.valueOf(((Map<?, ?>) initialReference).get("ref")));
        }
        assertThat(objectMapper.writeValueAsString(
                investigated.getContextSnapshot().get("groundingContract")))
                .isEqualTo(initialGroundingJson);
        long knowledgeEventsBeforeCallback = knowledgeEventRepository.findByProjectId(fixture.projectId()).size();

        AiTaskResultRequest callback = dynamicRangeCallback(
                investigated, generatedReference, 200, 200);
        PromptExecutionMetadata validMetadata = callback.promptExecution();
        String incompatibleDigest = "0".repeat(64);
        assertThat(incompatibleDigest).isNotEqualTo(submittedSnapshot.get("groundingDigest"));
        PromptExecutionMetadata dynamicallyReboundMetadata = new PromptExecutionMetadata(
                validMetadata.promptVersion(), validMetadata.provider(), validMetadata.modelIdentifier(),
                validMetadata.promptContentDigest(), validMetadata.contextDigest(),
                validMetadata.selectionDigest(), validMetadata.projectionDigest(),
                validMetadata.projectionVersion(), validMetadata.scope(), validMetadata.freshness(),
                incompatibleDigest, validMetadata.protocolVersion());
        AiTaskResultRequest incompatibleGroundingCallback = new AiTaskResultRequest(
                callback.correlationId(), callback.externalJobId(), callback.status(), callback.completedAt(),
                callback.proposals(), callback.error(), dynamicallyReboundMetadata, callback.synthesis(),
                callback.analysisResult(), callback.followUpResult(), callback.interactionTraces(),
                callback.investigationStopReason(), callback.investigationProviderGenerationCount(),
                callback.investigationProviderElapsedMillis(), callback.investigationProviderOutputTokens(),
                callback.investigationProtocol(), callback.evaluationAccounting());
        assertThatThrownBy(() -> useCase.handleCallback(
                investigated.getCorrelationId(), incompatibleGroundingCallback))
                .isInstanceOf(RuntimeException.class)
                .hasMessageContaining("Grounding identity mismatch in callback");

        useCase.handleCallback(investigated.getCorrelationId(), callback);

        AiTask completed = aiTaskRepository.findById(taskId).orElseThrow();
        assertThat(completed.getStatus().name()).isEqualTo("COMPLETED");
        assertThat(completed.getContextSnapshot()).isEqualTo(submittedSnapshot);
        assertThat(completed.getContextDigest()).isEqualTo(submittedDigest);
        assertThat(completed.getProjectionDigest()).isEqualTo(submittedProjectionDigest);
        assertThat(completed.getSubmissionDigest()).isEqualTo(submittedSubmissionDigest);
        StoryContextAnalysis persisted = storyContextAnalysisRepository.findAll().stream()
                .filter(value -> value.getAiTask().getId().equals(taskId))
                .findFirst().orElseThrow();
        assertThat(persisted.getContextDigest()).isEqualTo(submittedDigest);
        assertThat(objectMapper.writeValueAsString(persisted.getAnalysisSnapshot()))
                .contains(generatedReference, marker);
        assertThat(knowledgeEventRepository.findByProjectId(fixture.projectId()))
                .hasSize((int) knowledgeEventsBeforeCallback);

        // The same source identity is not sufficient to cite a range that
        // this task did not resolve.
        Map<String, Object> secondGuidance = new LinkedHashMap<>(guidance);
        secondGuidance.put("relationAsked", "can a separate task cite an unresolved range");
        secondGuidance.put("causalRelationship", Map.of(
                "source", "Core",
                "target", "dynamic source range",
                "relationAsked", "can a separate task cite an unresolved range",
                "answerRequired", true));
        UUID secondTaskId = useCase.execute(
                fixture.projectSlug, fixture.story.getId(), "engineering-story-context-analysis",
                List.of(path), secondGuidance, "dynamic-range-grounding-second", fixture.principal, PROVIDER);
        assertThat(secondTaskId).isNotEqualTo(taskId);
        AiTask secondTask = aiTaskRepository.findById(secondTaskId).orElseThrow();
        preserveHistoricalV2Investigation(secondTask);
        String secondSnapshotJson = objectMapper.writeValueAsString(secondTask.getContextSnapshot());
        assertThat(secondTask.getStatus().name()).isNotEqualTo("COMPLETED");
        assertThat(secondTask.getInvestigationState() == null
                || ((List<?>) secondTask.getInvestigationState().get("actions")).isEmpty()).isTrue();
        assertThat(objectMapper.writeValueAsString(secondTask.getContextSnapshot())).doesNotContain(marker);
        assertThat(objectMapper.writeValueAsString(secondTask.getInvestigationState())).doesNotContain(marker);
        assertThatThrownBy(() -> useCase.handleCallback(secondTask.getCorrelationId(),
                dynamicRangeCallback(secondTask, generatedReference, 200, 200)))
                .isInstanceOf(RuntimeException.class)
                .hasMessageContaining("No persisted successful investigation range resolves");
        assertThat(aiTaskRepository.findById(secondTaskId).orElseThrow().getStatus().name())
                .isNotEqualTo("COMPLETED");
        assertThat(objectMapper.writeValueAsString(
                aiTaskRepository.findById(secondTaskId).orElseThrow().getContextSnapshot()))
                .isEqualTo(secondSnapshotJson);
        assertThat(storyContextAnalysisRepository.findAll())
                .noneMatch(value -> value.getAiTask().getId().equals(secondTaskId));
        assertThatThrownBy(() -> useCase.handleCallback(secondTask.getCorrelationId(),
                dynamicRangeCallback(secondTask, "R1", path, 200, 200)))
                .isInstanceOf(RuntimeException.class);

        // The same source is reusable only after this distinct task performs its
        // own authorized read; no terminal task is being replayed.
        Map<?, ?> secondInvestigation = (Map<?, ?>) secondTask.getContextSnapshot().get("investigation");
        UUID secondExecutionId = UUID.fromString(String.valueOf(secondInvestigation.get("executionId")));
        var secondRead = actionService.execute(fixture.principal, secondTaskId, new InvestigationActionRequest(
                "READ_EVIDENCE_RANGE", "second-task-own-read", fixture.projectSlug, gitFixture.revision(),
                "read the same pinned source range in this task",
                new InvestigationActionRequest.Limits(1, 10_000, 2_000),
                null, path, new InvestigationActionRequest.Range(200, 200),
                "story-context-agent-protocol/v2", secondExecutionId, secondTask.getId(),
                secondTask.getCorrelationId(), secondTask.getProvider(), secondTask.getCredentialBindingId(),
                100, 1, 1L));
        assertThat(secondRead.duplicate()).isFalse();
        assertThat(secondRead.result()).containsEntry("outcome", "RESULTS");
        Map<?, ?> secondEvidence = (Map<?, ?>) ((List<?>) secondRead.result().get("evidence")).getFirst();
        assertThat(secondEvidence.get("reference")).isEqualTo(generatedReference);
        assertThat(secondEvidence.get("content").toString()).contains(marker);
        AiTask independentlyInvestigated = aiTaskRepository.findById(secondTaskId).orElseThrow();
        assertThat(independentlyInvestigated.getInvestigationState().get("actions")).asList().hasSize(1);
        assertThat(independentlyInvestigated.getContextSnapshot()).isEqualTo(secondTask.getContextSnapshot());
        assertThat(independentlyInvestigated.getContextDigest()).isEqualTo(secondTask.getContextDigest());
        assertThat(objectMapper.writeValueAsString(completed.getInvestigationState()))
                .isEqualTo(objectMapper.writeValueAsString(aiTaskRepository.findById(taskId)
                        .orElseThrow().getInvestigationState()));

        useCase.handleCallback(independentlyInvestigated.getCorrelationId(),
                dynamicRangeCallback(independentlyInvestigated, generatedReference, 200, 200));
        AiTask independentlyCompleted = aiTaskRepository.findById(secondTaskId).orElseThrow();
        assertThat(independentlyCompleted.getStatus().name()).isEqualTo("COMPLETED");
        StoryContextAnalysis secondPersisted = storyContextAnalysisRepository.findAll().stream()
                .filter(value -> value.getAiTask().getId().equals(secondTaskId))
                .findFirst().orElseThrow();
        assertThat(objectMapper.writeValueAsString(secondPersisted.getAnalysisSnapshot()))
                .contains(generatedReference, marker);
        assertThat(independentlyCompleted.getContextSnapshot()).isEqualTo(secondTask.getContextSnapshot());
        assertThat(independentlyCompleted.getContextDigest()).isEqualTo(secondTask.getContextDigest());
        assertThat(knowledgeEventRepository.findByProjectId(fixture.projectId()))
                .hasSize((int) knowledgeEventsBeforeCallback);

        UUID v3TaskId = useCase.execute(
                fixture.projectSlug, fixture.story.getId(), "engineering-story-context-analysis",
                List.of(path), secondGuidance, "dynamic-range-grounding-v3-forgery",
                fixture.principal, PROVIDER);
        AiTask v3Task = aiTaskRepository.findById(v3TaskId).orElseThrow();
        Map<?, ?> v3Investigation = (Map<?, ?>) v3Task.getContextSnapshot().get("investigation");
        assertThat(v3Investigation.get("protocolVersion"))
                .isEqualTo("story-context-agent-protocol/v3");
        String forgedReference = "file:" + fixture.projectId() + ":" + path + "@" + gitFixture.revision();
        String v3SnapshotBeforeForgery = objectMapper.writeValueAsString(v3Task.getContextSnapshot());
        assertThatThrownBy(() -> useCase.handleCallback(v3Task.getCorrelationId(),
                dynamicRangeCallback(v3Task, forgedReference, path, 200, 200)))
                .isInstanceOf(RuntimeException.class)
                .hasMessageContaining("references unauthorized evidence");
        AiTask v3AfterForgery = aiTaskRepository.findById(v3TaskId).orElseThrow();
        assertThat(v3AfterForgery.getStatus().name()).isNotEqualTo("COMPLETED");
        assertThat(objectMapper.writeValueAsString(v3AfterForgery.getContextSnapshot()))
                .isEqualTo(v3SnapshotBeforeForgery);
        assertThat(storyContextAnalysisRepository.findAll())
                .noneMatch(value -> value.getAiTask().getId().equals(v3TaskId));
    }

    private GitFixture gitFixture(Path root, String relativePath, String content) throws Exception {
        Path author = root.resolve("evidence-author");
        Files.createDirectories(author);
        git(author, "init", "--initial-branch=main");
        git(author, "config", "user.name", "Core integration fixture");
        git(author, "config", "user.email", "core-fixture@example.test");
        Path file = author.resolve(relativePath);
        Files.createDirectories(file.getParent());
        Files.writeString(file, content);
        git(author, "add", ".");
        git(author, "commit", "-m", "Add pinned evidence fixture");
        String revision = git(author, "rev-parse", "HEAD");
        assertThat(git(author, "show", revision + ":" + relativePath)).isEqualTo(content.stripTrailing());
        return new GitFixture(author, revision);
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> readStory0284Fixture() throws Exception {
        Path root = Path.of(System.getProperty("user.dir")).toAbsolutePath();
        if (!Files.isDirectory(root.resolve("ai-engine"))) root = root.getParent();
        if (root == null) throw new IllegalStateException("DevLog AI repository root is unavailable");
        return objectMapper.readValue(
                Files.readString(root.resolve("ai-engine/tests/fixtures/story0284-targeted-investigation.json")),
                Map.class);
    }

    private String git(Path cwd, String... arguments) throws Exception {
        List<String> command = new java.util.ArrayList<>();
        command.add("git");
        command.addAll(List.of(arguments));
        Process process = new ProcessBuilder(command).directory(cwd.toFile())
                .redirectErrorStream(true).start();
        String output = new String(process.getInputStream().readAllBytes(),
                java.nio.charset.StandardCharsets.UTF_8);
        int exit = process.waitFor();
        if (exit != 0) throw new IllegalStateException("Local Git fixture failed: " + output);
        return output.trim();
    }

    private boolean selected(String observationId) {
        String requested = System.getProperty("q1.core.observationId");
        return requested == null || requested.equals(observationId);
    }

    private void writeArtifact(String observationId, AiTask task, AuthenticatedPrincipal principal,
                               AiTaskResultRequest callback,
                               List<String> components, List<String> boundaryDoubles) throws Exception {
        writeArtifact(observationId, task, principal, callback, components, boundaryDoubles, null);
    }

    private void writeArtifact(String observationId, AiTask task, AuthenticatedPrincipal principal,
                               AiTaskResultRequest callback,
                               List<String> components, List<String> boundaryDoubles,
                               Map<String, Object> pythonIntegration) throws Exception {
        String output = System.getProperty("q1.core.output");
        if (output == null || output.isBlank()) return;
        if (!Set.of("Q1-A-DEVLOG-CURRENT-r1", "Q1-C-DEVLOG-ENGINEERING-ANALYST-r1").contains(observationId)) {
            throw new IllegalArgumentException("unsupported Core observation id");
        }
        Map<String, Object> snapshot = task.getContextSnapshot();
        Map<String, Object> artifact = new LinkedHashMap<>();
        artifact.put("observationId", observationId);
        artifact.put("technicalStatus", "PASS");
        artifact.put("integrationStatus", "PASS");
        artifact.put("coreValidationStatus", "PASS");
        artifact.put("persistenceStatus", "PASS");
        artifact.put("componentsExecuted", components);
        artifact.put("simulatedBoundaries", boundaryDoubles);
        artifact.put("providerType", "SIMULATED_PROVIDER");
        artifact.put("answerStatus", "SIMULATED_CALLBACK_RESULT");
        artifact.put("externalProviderCalls", 0);
        artifact.put("externalNetworkCalls", 0);
        artifact.put("simulatedProviderCalls", 1);
        artifact.put("identities", Map.of(
                "provider", task.getProvider(),
                "modelIdentifier", task.getModelIdentifier(),
                "credentialBindingId", String.valueOf(task.getCredentialBindingId()),
                "taskId", String.valueOf(task.getId()),
                "correlationId", String.valueOf(task.getCorrelationId())));
        Map<String, Object> digests = new LinkedHashMap<>();
        digests.put("context", task.getContextDigest());
        digests.put("projection", task.getProjectionDigest());
        digests.put("grounding", snapshot.get("groundingDigest"));
        digests.put("submission", task.getSubmissionDigest());
        digests.put("callback", task.getTerminalCallbackDigest());
        artifact.put("digests", digests);
        AuthenticatedPrincipal tracePrincipal = new AuthenticatedPrincipal(
                principal.principalId(), principal.kind(), principal.authenticationSource(),
                principal.technicalActorId(), principal.delegationGrantId(), principal.delegatedProjectId(),
                "MCP_STORY_AGENT_READ_RESULT");
        artifact.put("investigationTrace", traceReader.readInvestigationTrace(tracePrincipal, task.getId()));
        artifact.put("nativeResult", callback.analysisResult());
        if (pythonIntegration != null) artifact.put("pythonIntegration", pythonIntegration);
        Path outputPath = Path.of(output);
        Files.writeString(outputPath, objectMapper.writeValueAsString(artifact),
                StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE);
    }

    private Map<String, Object> runPythonInvestigation(AiTask task, Path workspace) throws Exception {
        return runPythonInvestigation(task, workspace, "nominal");
    }

    private Map<String, Object> runPythonInvestigation(
            AiTask task, Path workspace, String scenario) throws Exception {
        Path root = Path.of(System.getProperty("user.dir")).toAbsolutePath();
        if (!Files.isDirectory(root.resolve("ai-engine"))) root = root.getParent();
        if (root == null || !Files.isDirectory(root.resolve("ai-engine"))) {
            throw new IllegalStateException("DevLog AI repository root is unavailable");
        }
        Path prompt = workspace.resolve("q1-c-prompt.json");
        Path pythonArtifact = workspace.resolve("q1-c-python.json");
        objectMapper.writeValue(prompt.toFile(), aiEngineClient.lastRequest);
        ProcessBuilder processBuilder = new ProcessBuilder(
                "uv", "run", "--locked", "--extra", "dev",
                "--project", root.resolve("ai-engine").toString(), "python", "-m",
                "evaluations.devlog_ai_abc_runner.q1_c_binding",
                "--prompt-file", prompt.toString(),
                "--core-url", "http://127.0.0.1:" + localServerPort,
                "--secret", "q1-test-secret",
                "--external-job-id", Q1_EXTERNAL_JOB_ID.toString(),
                "--scenario", scenario,
                "--artifact", pythonArtifact.toString())
                .directory(root.toFile())
                .redirectErrorStream(true);
        String pythonPath = processBuilder.environment().get("PYTHONPATH");
        processBuilder.environment().put("PYTHONPATH", root.resolve("ai-engine")
                + (pythonPath == null || pythonPath.isBlank() ? "" : ":" + pythonPath));
        Process process = processBuilder.start();
        boolean finished = process.waitFor(180, TimeUnit.SECONDS);
        String output = new String(process.getInputStream().readAllBytes());
        if (!finished) {
            process.destroyForcibly();
            throw new IllegalStateException("Python Q1 C binding timed out");
        }
        if (process.exitValue() != 0) {
            throw new IllegalStateException("Python Q1 C binding failed: " + output);
        }
        assertThat(pythonArtifact).exists();
        @SuppressWarnings("unchecked")
        Map<String, Object> artifact = objectMapper.readValue(
                Files.readString(pythonArtifact), Map.class);
        assertThat(artifact).containsEntry("status", "Q1_C_FULL_INVESTIGATION_INTEGRATION_PASS");
        assertThat(artifact).containsEntry("taskId", task.getId().toString());
        assertThat(artifact).containsEntry("scenario", scenario);
        int expectedProviderCalls = switch (scenario) {
            case "invalid-plan-failure" -> 2;
            case "invalid-plan-recovery", "nominal", "story0284" -> 3;
            default -> throw new IllegalArgumentException("Unsupported Q1-C lifecycle scenario");
        };
        int expectedEventCount = switch (scenario) {
            case "invalid-plan-failure" -> 2;
            case "invalid-plan-recovery" -> 4;
            case "nominal", "story0284" -> 6;
            default -> throw new IllegalArgumentException("Unsupported Q1-C lifecycle scenario");
        };
        assertThat((List<?>) artifact.get("decisions")).hasSize(expectedProviderCalls);
        assertThat((List<?>) artifact.get("events")).hasSize(expectedEventCount);
        assertThat(artifact).containsEntry("externalProviderCalls", 0);
        assertThat(artifact).containsEntry("externalNetworkCalls", 0);
        if (scenario.equals("story0284")) {
            assertThat(artifact.get("sourceRevision")).isInstanceOf(String.class)
                    .asString().matches("[0-9a-f]{40,64}");
            assertThat(artifact.get("canonicalEvidenceReference")).isInstanceOf(String.class)
                    .asString().contains("CacheRefreshPolicy.java");
        }
        String outputPath = System.getProperty("q1.core.output");
        if (outputPath != null && !outputPath.isBlank()) {
            Path destination = Path.of(outputPath).resolveSibling("python-" + scenario + ".json");
            Files.copy(pythonArtifact, destination);
        }
        return artifact;
    }

    private Map<String, Object> runPythonOneShot(AiTask task, Path workspace) throws Exception {
        Path root = Path.of(System.getProperty("user.dir")).toAbsolutePath();
        if (!Files.isDirectory(root.resolve("ai-engine"))) root = root.getParent();
        if (root == null || !Files.isDirectory(root.resolve("ai-engine"))) {
            throw new IllegalStateException("DevLog AI repository root is unavailable");
        }
        Path prompt = workspace.resolve("q1-a-prompt.json");
        Path pythonArtifact = workspace.resolve("q1-a-python.json");
        objectMapper.writeValue(prompt.toFile(), aiEngineClient.lastRequest);
        ProcessBuilder processBuilder = new ProcessBuilder(
                "uv", "run", "--project", root.resolve("ai-engine").toString(), "python", "-m",
                "evaluations.devlog_ai_abc_runner.q1_a_binding",
                "--prompt-file", prompt.toString(),
                "--core-url", "http://127.0.0.1:" + localServerPort,
                "--secret", "q1-test-secret",
                "--external-job-id", Q1_EXTERNAL_JOB_ID.toString(),
                "--artifact", pythonArtifact.toString())
                .directory(root.toFile())
                .redirectErrorStream(true);
        String pythonPath = processBuilder.environment().get("PYTHONPATH");
        processBuilder.environment().put("PYTHONPATH", root.resolve("ai-engine")
                + (pythonPath == null || pythonPath.isBlank() ? "" : ":" + pythonPath));
        Process process = processBuilder.start();
        boolean finished = process.waitFor(180, TimeUnit.SECONDS);
        String output = new String(process.getInputStream().readAllBytes());
        if (!finished) {
            process.destroyForcibly();
            throw new IllegalStateException("Python Q1 A binding timed out");
        }
        if (process.exitValue() != 0) {
            throw new IllegalStateException("Python Q1 A binding failed: " + output);
        }
        assertThat(pythonArtifact).exists();
        @SuppressWarnings("unchecked")
        Map<String, Object> artifact = objectMapper.readValue(
                Files.readString(pythonArtifact), Map.class);
        assertThat(artifact).containsEntry("status", "Q1_A_FULL_CALLBACK_INTEGRATION_PASS");
        assertThat(artifact).containsEntry("taskId", task.getId().toString());
        assertThat(artifact).containsEntry("providerCalls", 1);
        assertThat(artifact).containsEntry("externalProviderCalls", 0);
        assertThat(artifact).containsEntry("externalNetworkCalls", 0);
        String outputPath = System.getProperty("q1.core.output");
        if (outputPath != null && !outputPath.isBlank()) {
            Path destination = Path.of(outputPath).resolveSibling("python-one-shot.json");
            Files.copy(pythonArtifact, destination);
        }
        return artifact;
    }

    private Fixture fixture(Path workspace, boolean investigation) throws Exception {
        return fixture(workspace, investigation, "file:///q1-test", REVISION);
    }

    @SuppressWarnings("unchecked")
    private void preserveHistoricalV2Investigation(AiTask task) {
        Map<String, Object> snapshot = new LinkedHashMap<>(task.getContextSnapshot());
        Map<String, Object> investigation = new LinkedHashMap<>(
                (Map<String, Object>) snapshot.get("investigation"));
        investigation.put("protocolVersion", "story-context-agent-protocol/v2");
        investigation.put("requiredEvidence", true);
        investigation.remove("temporalEnvelope");
        snapshot.put("investigation", investigation);
        task.setContextSnapshot(snapshot);
        aiTaskRepository.save(task);

        // These Q1 fixtures intentionally replay the historical v2 contract.
        // Submission captures the request before the test invokes the Python
        // harness, so keep its captured immutable metadata aligned as well.
        if (aiEngineClient.lastRequest != null
                && task.getId().equals(aiEngineClient.lastRequest.aiTaskId())) {
            Map<String, Object> metadata = new LinkedHashMap<>(aiEngineClient.lastRequest.metadata());
            Map<String, Object> requestInvestigation = new LinkedHashMap<>(
                    (Map<String, Object>) metadata.get("investigation"));
            requestInvestigation.put("protocolVersion", "story-context-agent-protocol/v2");
            requestInvestigation.put("requiredEvidence", true);
            requestInvestigation.remove("temporalEnvelope");
            metadata.put("investigation", requestInvestigation);
            var request = aiEngineClient.lastRequest;
            aiEngineClient.lastRequest = new com.hopeful117.devlogai.ai.engine.dto.PromptRequest(
                    request.requestId(), request.correlationId(), request.analysisId(), request.aiTaskId(),
                    request.taskType(), request.intent(), request.userGuidance(), request.selectedKnowledge(),
                    request.expectedOutputContract(), request.groundingContract(), metadata,
                    request.contextDigest(), request.selectionDigest(), request.projectionDigest(),
                    request.credentialBindingId(), request.provider(), request.modelIdentifier(),
                    request.allowedParameters());
        }
    }

    private Fixture fixture(Path workspace, boolean investigation, String repositoryUrl,
                            String targetRevision) throws Exception {
        Files.createDirectories(workspace.resolve("docs"));
        Files.writeString(workspace.resolve("docs/q1.md"), "Core authorizes the Story Context request.\n" +
                "The callback persists a non-trusted snapshot.\n");

        String projectSlug = PROJECT_SLUG + "-" + UUID.randomUUID();
        Project project = projectRepository.save(Project.builder().name(projectSlug + "-name")
                .slug(projectSlug).status(ProjectStatus.ACTIVE).build());
        EngineeringStory story = storyRepository.save(EngineeringStory.builder().project(project)
                .storyNumber(184).title("Bounded Story Context Investigation").status(StoryStatus.REGISTERED)
                .storyPath("docs/q1.md").build());
        Source source = sourceRepository.save(Source.builder().project(project).type(SourceType.GIT_REPOSITORY)
                .name("Q1 test source").repositoryUrl(repositoryUrl).defaultBranch("main")
                .provider(GitProvider.GENERIC_GIT).active(true).build());
        Analysis profileAnalysis = analysisRepository.save(Analysis.builder().project(project)
                .selectedSource(source).type(AnalysisType.STORY_CONTEXT_ANALYSIS)
                .intentId("project-understanding").intentVersion("v1")
                .status(AnalysisStatus.COMPLETED).targetRevision(targetRevision)
                .userGuidance(Map.of()).createdAt(Instant.EPOCH).updatedAt(Instant.EPOCH).build());
        profileRepository.save(ProjectProfileSnapshot.builder().id(UUID.randomUUID()).project(project)
                .analysis(profileAnalysis).profileVersion("test-profile-v1").rendererVersion("test-renderer-v1")
                .generatedAt(Instant.EPOCH).requestedRevision(targetRevision)
                .resolvedRevisions(Map.of("source", targetRevision)).completenessStatus(ProfileCompletenessStatus.COMPLETE)
                .collectionComplete(true).truncated(false).warningCount(0).errorCount(0)
                .successfulCollectorCount(1).collectorsWithWarningsCount(0).failedCollectorCount(0)
                .sections(List.of(Map.of("name", "test", "content", "Q1 integration profile")))
                .deterministicSummary("Q1 integration profile").sourceObservations(List.of())
                .characteristicCount(1).build());
        membershipRepository.save(ProjectMembership.builder().principalId(PRINCIPAL_ID)
                .project(project).role(ProjectRole.PROJECT_OWNER).build());
        doAnswer(invocation -> {
            Source resolvedSource = invocation.getArgument(0);
            return new SynchronizedWorkspace(resolvedSource == null ? null : resolvedSource.getId(), workspace, REVISION);
        }).when(workspaceManager).synchronize(any(), any());

        UUID bindingId = UUID.randomUUID();
        when(taskAuthorizationService.authorizeAndIssue(any(), any())).thenReturn(
                new AiTaskExecutionAuthorizationService.AuthorizedExecution(
                        AiCredentialBinding.builder().id(bindingId)
                                .expiresAt(Instant.now().plusSeconds(900)).build(), PROVIDER, MODEL,
                        Map.of("maxOutputTokens", 4096)));
        return new Fixture(projectSlug, story, delegatedPrincipal(project.getId()), investigation, project.getId());
    }

    private AuthenticatedPrincipal delegatedPrincipal(UUID projectId) {
        return new AuthenticatedPrincipal(PRINCIPAL_ID, PrincipalKind.HUMAN, "integration-test",
                "q1-test-agent", "q1-test-grant", projectId.toString(), "MCP_STORY_AGENT_EXECUTE");
    }

    private Map<String, Object> investigationGuidance() {
        return investigationGuidance("docs");
    }

    private Map<String, Object> investigationGuidance(String allowedPathPrefix) {
        return investigationGuidance(allowedPathPrefix, 2, 1_000);
    }

    private Map<String, Object> investigationGuidance(
            String allowedPathPrefix, int maximumSteps, int maximumProviderOutputTokens) {
        return investigationGuidance(allowedPathPrefix, maximumSteps, maximumProviderOutputTokens, 30_000);
    }

    private Map<String, Object> investigationGuidance(
            String allowedPathPrefix, int maximumSteps, int maximumProviderOutputTokens,
            int maximumElapsedMillis) {
        return new LinkedHashMap<>(Map.of("investigation", Map.of("enabled", true,
                "allowedPathPrefixes", List.of(allowedPathPrefix), "budget", Map.of(
                        "maximumSteps", maximumSteps, "maximumRetrievalCalls", 2, "maximumEvidenceItems", 10,
                        "maximumBytes", 20_000, "maximumTokens", 5_000,
                        "maximumElapsedMillis", maximumElapsedMillis,
                        "maximumProviderOutputTokens", maximumProviderOutputTokens))));
    }

    private Map<String, Object> q1EvaluationGuidance(Map<String, Object> base) {
        if (!Boolean.getBoolean("q1.core.fullPython")) return base;
        String budgetsJson = System.getProperty("q1.core.technicalBudgets");
        if (budgetsJson == null || budgetsJson.isBlank()) {
            throw new IllegalStateException("Q1 technical budgets were not supplied to the Core harness");
        }
        try {
            @SuppressWarnings("unchecked")
            Map<String, Object> budgets = objectMapper.readValue(budgetsJson, Map.class);
            String budgetContract = System.getProperty(
                    "q1.core.budgetContract", "devlog-ai-q1-technical-budgets-v1");
            Map<String, Object> guidance = base == null ? new LinkedHashMap<>() : new LinkedHashMap<>(base);
            guidance.put("evaluation", Map.of("q1Evaluation", Map.of(
                    "contract", budgetContract,
                    "technicalBudgets", budgets)));
            return guidance;
        } catch (Exception exception) {
            throw new IllegalStateException("Q1 technical budgets are invalid JSON", exception);
        }
    }

    private void assertQ1Accounting(AiTask task, int expectedOperations) {
        Object value = task.getInvestigationState().get("q1EvaluationAccounting");
        assertThat(value).isInstanceOf(Map.class);
        @SuppressWarnings("unchecked")
        Map<String, Object> accounting = (Map<String, Object>) value;
        String budgetContract = System.getProperty(
                "q1.core.budgetContract", "devlog-ai-q1-technical-budgets-v1");
        assertThat(accounting)
                .containsEntry("contract", budgetContract)
                .containsEntry("providerExecutionMode", "IN_PROCESS_TEST_DOUBLE")
                .containsEntry("toolOrActionOperations", expectedOperations)
                .containsEntry("networkAttempts", 0);
        assertThat(accounting.get("providerIdentity").toString()).contains("mock");
    }

    private AiTaskResultRequest dynamicRangeCallback(
            AiTask task, String reference, int startLine, int endLine) {
        Map<?, ?> contract = (Map<?, ?>) task.getContextSnapshot().get("groundingContract");
        List<?> allowedReferences = (List<?>) contract.get("allowedGroundingReferences");
        String resource = allowedReferences.stream()
                .filter(Map.class::isInstance)
                .map(Map.class::cast)
                .filter(entry -> reference.equals(entry.get("ref")))
                .map(entry -> entry.get("resource"))
                .filter(String.class::isInstance)
                .map(String.class::cast)
                .findFirst()
                .orElseThrow();
        return dynamicRangeCallback(task, reference, resource, startLine, endLine);
    }

    private AiTaskResultRequest dynamicRangeCallback(
            AiTask task, String reference, String resource, int startLine, int endLine) {
        Map<?, ?> contract = (Map<?, ?>) task.getContextSnapshot().get("groundingContract");
        @SuppressWarnings("unchecked")
        Map<String, Object> scope = (Map<String, Object>) task.getContextSnapshot().get("scope");
        @SuppressWarnings("unchecked")
        Map<String, Object> freshness = (Map<String, Object>) task.getContextSnapshot().get("freshness");
        String projectSlug = String.valueOf(scope.get("projectSlug"));
        UUID storyId = UUID.fromString(String.valueOf(scope.get("storyId")));
        var evidenceReference = new com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef(
                reference, resource,
                com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef.CausalEvidenceRole
                        .DIRECT_RELATIONSHIP_STATEMENT);
        Map<?, ?> groundingContract = (Map<?, ?>) contract;
        Map<?, ?> causalQuestion = (Map<?, ?>) groundingContract.get("causalQuestion");
        var question = new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.CausalQuestion(
                "Core", "dynamic source range", String.valueOf(causalQuestion.get("relationAsked")), true);
        var assessment = new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.CausalAssessment(
                question,
                com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.CausalClassification
                        .EXPLICITLY_DOCUMENTED,
                List.of(new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.EvidenceAssertion(
                        evidenceReference,
                        new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.EvidenceLocator(
                                com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult
                                        .EvidenceLocator.LocatorKind.LINE_RANGE, startLine, endLine, null),
                        null, null, null,
                        com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef.CausalEvidenceRole
                                .DIRECT_RELATIONSHIP_STATEMENT)),
                "The exact requested range is the support for this answer.");
        var grounding = new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.GroundingMetadata(
                List.of(new com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef(reference, resource)),
                "FACTUAL_EXTRACTION", true,
                com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.RelationType.EXPLICIT);
        var result = new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult(
                new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.ObjectiveUnderstanding(
                        "Core resolves the requested source range.", List.of(), List.of(), List.of(), grounding),
                List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of(),
                new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.ImplementationPreparation(
                        List.of(), List.of(), List.of()),
                com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.Confidence.HIGH,
                new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.Provenance(
                        task.getContextDigest(), "story-context-analysis-prompt-v1", PROVIDER, MODEL,
                        "c".repeat(64), "engineering-story-context-analysis", "v1", List.of(), Map.of()),
                new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.OutputClassification(
                        List.of(new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.OutputClassification
                                .ClassificationEntry("objectiveUnderstanding",
                                com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.OutputClassification
                                        .Classification.FACTUAL_EXTRACTION, true, "Bounded range citation"))),
                List.of(), assessment);
        PromptExecutionMetadata metadata = new PromptExecutionMetadata(
                "story-context-analysis-prompt-v1", PROVIDER, MODEL, "a".repeat(64),
                task.getContextDigest(), null, task.getProjectionDigest(), "sca/v1",
                scope, freshness, String.valueOf(task.getContextSnapshot().get("groundingDigest")));
        return new AiTaskResultRequest(task.getCorrelationId(), Q1_EXTERNAL_JOB_ID.toString(),
                AiTaskResultStatus.COMPLETED, Instant.now(), List.of(), null, metadata, null, result);
    }

    private InvestigationActionRequest action(String projectSlug, String kind, String actionId, UUID executionId, AiTask task,
                                              String query, String path) {
        String requestedPath = "READ_EVIDENCE_RANGE".equals(kind) ? path : null;
        InvestigationActionRequest.Range range = "READ_EVIDENCE_RANGE".equals(kind)
                ? new InvestigationActionRequest.Range(1, 2) : null;
        return new InvestigationActionRequest(kind, actionId, projectSlug, REVISION, "Q1 Core evidence",
                new InvestigationActionRequest.Limits(2, 10_000, 2_000), query, requestedPath, range,
                "story-context-agent-protocol/v2", executionId, task.getId(), task.getCorrelationId(),
                PROVIDER, task.getCredentialBindingId(), 100, 1, 1L);
    }

    @SuppressWarnings("unchecked")
    private String groundingReference(AiTask task) {
        @SuppressWarnings("unchecked")
        Map<String, Object> groundingContract =
                (Map<String, Object>) task.getContextSnapshot().get("groundingContract");
        @SuppressWarnings("unchecked")
        Map<String, Object> groundingReference =
                (Map<String, Object>) ((List<?>) groundingContract.get("allowedGroundingReferences")).getFirst();
        return String.valueOf(groundingReference.get("ref"));
    }

    private AiTaskResultRequest completedCallback(AiTask task) {
        @SuppressWarnings("unchecked")
        Map<String, Object> scope = (Map<String, Object>) task.getContextSnapshot().get("scope");
        String authorizedReference = groundingReference(task);
        String projectSlug = String.valueOf(scope.get("projectSlug"));
        String storyId = String.valueOf(scope.get("storyId"));
        PromptExecutionMetadata metadata = new PromptExecutionMetadata(
                "story-context-analysis-prompt-v1", PROVIDER, MODEL, "a".repeat(64),
                task.getContextDigest(), null, task.getProjectionDigest(), "sca/v1",
                scope,
                 (Map<String, Object>) task.getContextSnapshot().get("freshness"),
                 String.valueOf(task.getContextSnapshot().get("groundingDigest")));
        var result = new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult(
                new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.ObjectiveUnderstanding(
                        "Q1 Core flow", List.of(), List.of(), List.of(),
                        new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.GroundingMetadata(
                                List.of(new com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef(
                                        authorizedReference, "docs/q1.md")),
                                "FACTUAL_EXTRACTION", true,
                                com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.RelationType.EXPLICIT)),
                List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of(),
                com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.Confidence.LOW,
                new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.Provenance(
                        task.getContextDigest(), metadata.promptVersion(), PROVIDER, MODEL, "c".repeat(64),
                        "engineering-story-context-analysis", "v1", List.of(), Map.of()),
                 new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.OutputClassification(List.of(
                         new com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.OutputClassification.ClassificationEntry(
                                 "objectiveUnderstanding",
                                 com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.OutputClassification.Classification.FACTUAL_EXTRACTION,
                                 true, "Directly grounded"))));
        return new AiTaskResultRequest(task.getCorrelationId(), Q1_EXTERNAL_JOB_ID.toString(), AiTaskResultStatus.COMPLETED,
                Instant.now(), List.of(), null, metadata, null, result);
    }

    private AiTaskResultRequest completedCallbackWithInvestigationProtocol(AiTask task) {
        AiTaskResultRequest callback = completedCallback(task);
        Map<?, ?> investigation = (Map<?, ?>) task.getContextSnapshot().get("investigation");
        Map<String, Object> protocol = Map.of(
                "contractVersion", "story-context-investigation-trace/v1",
                "aiTaskId", task.getId().toString(),
                "executionId", String.valueOf(investigation.get("executionId")),
                "correlationId", task.getCorrelationId().toString(),
                "events", List.of(
                        Map.of("sequence", 0, "eventType", "PLAN"),
                        Map.of("sequence", 1, "eventType", "ACTION_DISPATCHED",
                                "actionId", "search-1", "capability", "SEARCH_EVIDENCE"),
                        Map.of("sequence", 2, "eventType", "ACTION_DISPATCHED",
                                "actionId", "read-1", "capability", "READ_EVIDENCE_RANGE"),
                        Map.of("sequence", 3, "eventType", "FINAL", "stopReason", "COMPLETED")));
        return new AiTaskResultRequest(callback.correlationId(), callback.externalJobId(), callback.status(),
                callback.completedAt(), callback.proposals(), callback.error(), callback.promptExecution(),
                callback.synthesis(), callback.analysisResult(), callback.followUpResult(),
                investigationProviderTraces(), "COMPLETED",
                2, 2L, 200L, protocol, callback.evaluationAccounting());
    }

    private List<AiInteractionTraceRequest> investigationProviderTraces() {
        Instant started = Instant.parse("2026-11-28T10:00:00Z");
        return List.of(1, 2).stream().map(attempt -> new AiInteractionTraceRequest(
                UUID.randomUUID(), attempt, "INVESTIGATION_GENERATION", "NORMAL", PROVIDER,
                MODEL, "engineering-story-context-analysis", "v1", "story-context-analysis-prompt-v1",
                started, started.plusMillis(1), 1, "SUCCEEDED", null, null,
                "a".repeat(64), "b".repeat(64), 0, 0, 0, 0, "c".repeat(64),
                null, 100, null, null, null, null, null, null, null, null)).toList();
    }

    private record Fixture(String projectSlug, EngineeringStory story, AuthenticatedPrincipal principal,
                           boolean investigation, UUID projectId) {}
    private record GitFixture(Path remote, String revision) {}

    @TestConfiguration(proxyBeanMethods = false)
    static class IntegrationDoubles {
        @Bean
        @Primary
        CapturingAiEngineClient aiEngineClient() { return new CapturingAiEngineClient(); }

        @Bean
        @Primary
        WorkspaceManager workspaceManager() { return mock(WorkspaceManager.class); }

        @Bean
        @Primary
        AiTaskExecutionAuthorizationService taskAuthorizationService() {
            return mock(AiTaskExecutionAuthorizationService.class);
        }

        @Bean
        @Primary
        StoryContextCompletionPolicyResolver completionPolicyResolver() {
            return (provider, model, intent, complexity) -> Optional.of(StoryContextCompletionPolicy.builder()
                    .policyVersion("story-context-completion-v1")
                    .provider(provider)
                    .modelIdentifier(model)
                    .intentId(intent)
                    .complexityClass(complexity)
                    .minimumOutputTokens(2_048)
                    .targetOutputTokens(6_000)
                    .maximumOutputTokens(16_384)
                    .contextCapacityTokens(1_048_576)
                    .measurementCertainty("TEST_FIXTURE")
                    .status("ACTIVE")
                    .createdAt(Instant.EPOCH)
                    .build());
        }

        @Bean
        @Primary
        AiEngineBindingClient aiEngineBindingClient() {
            AiEngineBindingClient client = mock(AiEngineBindingClient.class);
            doNothing().when(client).register(any());
            return client;
        }

        @Bean
        SecurityFilterChain q1HttpSecurity(HttpSecurity http) throws Exception {
            return http
                    .csrf(csrf -> csrf.ignoringRequestMatchers(
                            "/api/v1/story-context-agent/projects/*/tasks",
                            "/api/v1/story-context-agent/tasks/*/callback",
                            "/api/v1/story-context-agent/tasks/*/investigation/actions"))
                    .authorizeHttpRequests(auth -> auth
                            .requestMatchers("/api/v1/story-context-agent/projects/*/tasks").permitAll()
                            .requestMatchers("/api/v1/story-context-agent/tasks/*/callback",
                                    "/api/v1/story-context-agent/tasks/*/investigation/actions").permitAll()
                            .anyRequest().authenticated())
                    .build();
        }

        @Bean
        @Primary
        AuthenticatedPrincipalResolver integrationPrincipalResolver() {
            return request -> {
                String projectId = request.getHeader("X-Test-Project-Id");
                if (projectId == null || projectId.isBlank()) return Optional.empty();
                return Optional.of(new AuthenticatedPrincipal(
                        PRINCIPAL_ID, PrincipalKind.HUMAN, "integration-test",
                        "q1-test-agent", "q1-test-grant", projectId, "MCP_STORY_AGENT_EXECUTE"));
            };
        }
    }

    static class CapturingAiEngineClient implements AIEngineClient {
        private PromptRequest lastRequest;
        private int submitCount;
        private int queryUnderstandingCount;
        private boolean externalCallInsideTransaction;
        private QueryUnderstandingResponse queryUnderstandingResponse;
        private java.util.function.Consumer<PromptRequest> duringSubmit;

        @Override
        public QueryUnderstandingResponse understandQuery(
                com.hopeful117.devlogai.ai.engine.dto.QueryUnderstandingRequest request) {
            externalCallInsideTransaction |=
                    org.springframework.transaction.support.TransactionSynchronizationManager
                            .isActualTransactionActive();
            queryUnderstandingCount++;
            return queryUnderstandingResponse;
        }

        @Override
        public AiTaskSubmissionResponse submit(PromptRequest request) {
            externalCallInsideTransaction |=
                    org.springframework.transaction.support.TransactionSynchronizationManager
                            .isActualTransactionActive();
            lastRequest = request;
            submitCount++;
            if (duringSubmit != null) duringSubmit.accept(request);
            return new AiTaskSubmissionResponse(request.correlationId(), true,
                    Q1_EXTERNAL_JOB_ID.toString(), Instant.now());
        }

        @Override
        public com.hopeful117.devlogai.ai.engine.dto.DeliverableGenerationResponse generateDeliverable(
                com.hopeful117.devlogai.ai.engine.dto.DeliverableGenerationRequest request) {
            throw new UnsupportedOperationException("not part of Q1 Core integration");
        }

        @Override
        public AiTaskSubmissionResponse submit(com.hopeful117.devlogai.ai.engine.dto.AiTaskSubmissionRequest request) {
            throw new UnsupportedOperationException("legacy transport is not part of Q1 Core integration");
        }
    }
}
