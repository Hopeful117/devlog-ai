package hopefull117.devlogai_mcp.mcp_server.integration;

import com.hopeful117.devlogai.DevlogAiBackendApplication;
import com.hopeful117.devlogai.ai.engine.client.AIEngineClient;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskSubmissionResponse;
import com.hopeful117.devlogai.ai.engine.dto.PromptRequest;
import com.hopeful117.devlogai.ai.engine.dto.QueryUnderstandingResponse;
import com.hopeful117.devlogai.ai.task.repository.AiTaskRepository;
import com.hopeful117.devlogai.aicredentialbinding.entity.AiCredentialBinding;
import com.hopeful117.devlogai.aicredentialbinding.service.AiEngineBindingClient;
import com.hopeful117.devlogai.aicredentialbinding.service.AiTaskExecutionAuthorizationService;
import com.hopeful117.devlogai.analysis.entity.Analysis;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.authorization.ProjectMembership;
import com.hopeful117.devlogai.authorization.ProjectMembershipRepository;
import com.hopeful117.devlogai.authorization.ProjectRole;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.profile.entity.ProjectProfileSnapshot;
import com.hopeful117.devlogai.profile.model.ProfileCompletenessStatus;
import com.hopeful117.devlogai.profile.repository.ProjectProfileSnapshotRepository;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.queryunderstanding.repository.QueryUnderstandingExecutionRepository;
import com.hopeful117.devlogai.queryunderstanding.service.QueryUnderstandingExecutionService;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import com.hopeful117.devlogai.source.entity.GitProvider;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.story.entity.StoryStatus;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import com.hopeful117.devlogai.storycontextanalysis.policy.StoryContextCompletionPolicy;
import com.hopeful117.devlogai.storycontextanalysis.policy.StoryContextCompletionPolicyResolver;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextOperationService;
import com.hopeful117.devlogai.storycontextanalysis.usecase.DevLogStoryAgentRequest;
import com.hopeful117.devlogai.storycontextanalysis.usecase.StoryContextDigestService;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogProjectContextClient;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import hopefull117.devlogai_mcp.mcp_server.tool.DevLogStoryAgentTool;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Import;
import org.springframework.context.annotation.Primary;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.support.RestClientAdapter;
import org.springframework.web.service.invoker.HttpServiceProxyFactory;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.doNothing;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * Runs the MCP tool and its production HTTP service proxy against a live Core
 * HTTP server backed by isolated PostgreSQL. Only provider-facing clients and
 * authentication identity resolution are deterministic test boundaries.
 */
@SpringBootTest(
        classes = DevlogAiBackendApplication.class,
        webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
                properties = {
                "spring.main.web-application-type=servlet",
                "ai-engine.base-url=http://127.0.0.1:9",
                "ai-engine.connect-timeout=1s",
                "ai-engine.read-timeout=1s",
                "devlog.retrieval.embedding.timeout=1s",
                "devlog.retrieval.embedding.quota.provider=mcp-integration-test",
                "devlog.retrieval.embedding.quota.scope-id=integration-test",
                "devlog.retrieval.embedding.quota.max-retry-after=24h",
                "collection.workspace-root=${java.io.tmpdir}/devlog-mcp-core-http-test",
                // This MCP test classpath supplies MCP application.properties, not Core's defaults.
                "story-context.output-token-ceiling=2500",
                "devlog.service-auth.secret=story-agent-mcp-http-test-secret",
                "sca.callback.secret=story-agent-mcp-http-test-secret",
                "devlog.security.oidc.issuer-uri="
        })
@Import(DevLogStoryAgentCoreHttpIntegrationTest.CoreTestDoubles.class)
@Testcontainers
class DevLogStoryAgentCoreHttpIntegrationTest {
    private static final String PRINCIPAL_ID = "story-agent-mcp-http-user";
    private static final String TECHNICAL_ACTOR_ID = "story-agent-mcp-http-agent";
    private static final String GRANT_ID = "story-agent-mcp-http-grant";
    private static final String SCOPE = "MCP_STORY_AGENT_EXECUTE MCP_STORY_AGENT_READ_RESULT";
    private static final String INTENT = "engineering-story-context-analysis";
    private static final String QUESTION = "Where is the durable operation associated?";
    private static final String PROVIDER = "mock";
    private static final String MODEL = "deterministic-v1";
    private static final String REVISION = "mcp-http-test-revision";

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES =
            new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    @Autowired private ProjectRepository projects;
    @Autowired private ProjectMembershipRepository memberships;
    @Autowired private EngineeringStoryRepository stories;
    @Autowired private SourceRepository sources;
    @Autowired private ProjectProfileSnapshotRepository profiles;
    @Autowired private AiTaskRepository aiTasks;
    @Autowired private QueryUnderstandingExecutionRepository queryExecutions;
    @Autowired private QueryUnderstandingExecutionService queryUnderstanding;
    @Autowired private StoryContextOperationService operations;
    @Autowired private StoryContextDigestService digests;
    @Autowired private WorkspaceManager workspaceManager;
    @Autowired private AiTaskExecutionAuthorizationService taskAuthorization;
    @Autowired private JdbcTemplate jdbc;
    @Autowired private CapturingAiEngineClient provider;
    @Autowired private ObjectMapper objectMapper;
    @org.springframework.beans.factory.annotation.Value("${local.server.port}")
    private int corePort;

    @BeforeEach
    void resetProviderCounters() {
        provider.queryUnderstandingCount = 0;
        provider.finalSubmissionCount = 0;
        provider.queryResponse = new QueryUnderstandingResponse(
                QUESTION, List.of("durable operation", "idempotency association"));
    }

    @Test
    void actualMcpToolCrossesHttpIntoCanonicalCoreAndReplaysDurably(
            @TempDir Path workspace) throws Exception {
        Fixture fixture = fixture(workspace);
        ReflectionTestUtils.setField(queryUnderstanding, "enabled", true);
        when(taskAuthorization.authorizeAuxiliaryAndIssue(any(), any(), any())).thenReturn(
                new AiTaskExecutionAuthorizationService.AuthorizedExecution(
                        AiCredentialBinding.builder().id(UUID.randomUUID()).build(),
                        PROVIDER, MODEL, Map.of("maxOutputTokens", 256)));

        DevlogProjectContextClient httpClient = HttpServiceProxyFactory.builderFor(
                        RestClientAdapter.create(RestClient.builder()
                                .baseUrl("http://localhost:" + corePort)
                                .build()))
                .build()
                .createClient(DevlogProjectContextClient.class);
        McpAuthenticatedPrincipalProvider principalProvider = new McpAuthenticatedPrincipalProvider() {
            private final McpPrincipal principal = new McpPrincipal(
                    PRINCIPAL_ID, PrincipalKind.HUMAN, "integration-test",
                    "Bearer mcp-http-test", "test-delegation");

            @Override
            public Optional<McpPrincipal> currentPrincipal() {
                return Optional.of(principal);
            }

            @Override
            public Optional<McpPrincipal> currentPrincipal(
                    org.springframework.ai.mcp.annotation.context.McpSyncRequestContext context) {
                return Optional.of(principal);
            }
        };
        // Zero polling keeps this test focused on the submit/replay boundary;
        // the Core test provider accepts the remote submission deterministically.
        DevLogStoryAgentTool tool = new DevLogStoryAgentTool(
                httpClient, objectMapper, 0, 10_000, 0, principalProvider);

        JsonNode first = invokeTool(tool, fixture, "mcp-key-one");
        JsonNode firstReplay = invokeTool(tool, fixture, "mcp-key-one");
        assertThat(provider.queryUnderstandingCount).isEqualTo(1);
        assertThat(provider.finalSubmissionCount).isEqualTo(1);
        assertThat(first.path("aiTaskId").asText()).isEqualTo(firstReplay.path("aiTaskId").asText());
        assertThat(first.path("operationId").asText()).isEqualTo(firstReplay.path("operationId").asText());

        JsonNode second = invokeTool(tool, fixture, "mcp-key-two");
        JsonNode secondReplay = invokeTool(tool, fixture, "mcp-key-two");
        assertThat(provider.queryUnderstandingCount).isEqualTo(2);
        assertThat(provider.finalSubmissionCount).isEqualTo(2);
        assertThat(second.path("aiTaskId").asText()).isEqualTo(secondReplay.path("aiTaskId").asText());
        assertThat(second.path("operationId").asText()).isEqualTo(secondReplay.path("operationId").asText());
        assertThat(second.path("aiTaskId").asText()).isNotEqualTo(first.path("aiTaskId").asText());
        assertThat(second.path("operationId").asText()).isNotEqualTo(first.path("operationId").asText());
        org.assertj.core.api.Assertions.assertThatThrownBy(
                        () -> invokeTool(tool, fixture, "mcp-key-one", "incompatible question"))
                .isInstanceOf(org.springframework.web.client.HttpClientErrorException.Conflict.class);
        assertThat(provider.queryUnderstandingCount).isEqualTo(2);
        assertThat(provider.finalSubmissionCount).isEqualTo(2);

        UUID firstOperationId = UUID.fromString(first.path("operationId").asText());
        UUID secondOperationId = UUID.fromString(second.path("operationId").asText());
        var firstOperation = operations.read(firstOperationId);
        var secondOperation = operations.read(secondOperationId);
        assertThat(firstOperation.queryExecutionId()).isNotNull();
        assertThat(secondOperation.queryExecutionId()).isNotNull()
                .isNotEqualTo(firstOperation.queryExecutionId());
        assertThat(queryExecutions.findAll().stream()
                .filter(row -> fixture.projectId.equals(row.getProject().getId())
                        && QUESTION.equals(row.getOriginalQuestion()))
                .count()).isEqualTo(2);
        assertThat(aiTasks.findAll().stream()
                .filter(task -> task.getContextSnapshot() != null
                        && task.getContextSnapshot().get("scope") instanceof Map<?, ?> scope
                        && fixture.projectSlug.equals(scope.get("projectSlug")))
                .count()).isEqualTo(2);
        assertThat(provider.externalCallInsideTransaction).isFalse();

        // Read each task independently over the same Core HTTP client; neither
        // operation's replay aliases the other operation's persisted analysis.
        Map<String, Object> firstSnapshot = httpClient.getStoryContextAgentSnapshot(
                UUID.fromString(first.path("aiTaskId").asText()), PRINCIPAL_ID, "HUMAN",
                "integration-test", "Bearer mcp-http-test", "test-delegation");
        Map<String, Object> secondSnapshot = httpClient.getStoryContextAgentSnapshot(
                UUID.fromString(second.path("aiTaskId").asText()), PRINCIPAL_ID, "HUMAN",
                "integration-test", "Bearer mcp-http-test", "test-delegation");
        assertThat(firstSnapshot).isNotEmpty();
        assertThat(secondSnapshot).isNotEmpty();
        assertThat(firstSnapshot).isNotEqualTo(secondSnapshot);

        // Seed an abandoned reservation before AiTask creation, then ask through
        // the actual MCP tool. It must return the terminal operation without
        // creating an AiTask or consuming either provider again.
        String interruptedKey = "mcp-interrupted-before-task";
        UUID interruptedId = reserveAbandonedOperation(fixture, interruptedKey);
        int aiTaskCountBeforeInterruption = provider.finalSubmissionCount;
        JsonNode interrupted = invokeTool(tool, fixture, interruptedKey);
        assertThat(interrupted.path("operationId").asText()).isEqualTo(interruptedId.toString());
        assertThat(interrupted.path("operationStatus").asText()).isEqualTo("INTERRUPTED");
        assertThat(interrupted.path("aiTaskId").isMissingNode()
                || interrupted.path("aiTaskId").isNull()).isTrue();
        assertThat(operations.read(interruptedId).aiTaskId()).isNull();
        assertThat(aiTasks.findAll().stream()
                .filter(task -> task.getContextSnapshot() != null
                        && task.getContextSnapshot().get("scope") instanceof Map<?, ?> scope
                        && fixture.projectSlug.equals(scope.get("projectSlug")))
                .count()).isEqualTo(2);
        assertThat(provider.queryUnderstandingCount).isEqualTo(2);
        assertThat(provider.finalSubmissionCount).isEqualTo(aiTaskCountBeforeInterruption);
    }

    private JsonNode invokeTool(DevLogStoryAgentTool tool, Fixture fixture, String key) throws Exception {
        return invokeTool(tool, fixture, key, QUESTION);
    }

    private JsonNode invokeTool(
            DevLogStoryAgentTool tool, Fixture fixture, String key, String question) throws Exception {
        return objectMapper.readTree(tool.execute(
                fixture.projectSlug, fixture.storyId, INTENT, question,
                List.of("docs/story.md"), null, key, null, null, null));
    }

    private UUID reserveAbandonedOperation(Fixture fixture, String key) {
        Map<String, Object> guidance = Map.of("focus", QUESTION);
        DevLogStoryAgentRequest request = new DevLogStoryAgentRequest(
                fixture.projectSlug, fixture.storyId, INTENT, QUESTION,
                List.of("docs/story.md"), guidance, key);
        Map<String, Object> digestInput = new LinkedHashMap<>();
        digestInput.put("projectSlug", request.projectSlug());
        digestInput.put("storyId", request.storyId().toString());
        digestInput.put("intent", request.intent());
        digestInput.put("question", request.question());
        digestInput.put("files", request.files());
        digestInput.put("guidance", guidance);
        String submissionDigest = digests.sha256(digests.canonicalJson(digestInput));
        Map<String, Object> scopeInput = new LinkedHashMap<>();
        scopeInput.put("operation", "story-context-agent");
        scopeInput.put("projectSlug", fixture.projectSlug);
        scopeInput.put("principalId", PRINCIPAL_ID);
        scopeInput.put("principalKind", "HUMAN");
        scopeInput.put("technicalActorId", TECHNICAL_ACTOR_ID);
        scopeInput.put("delegationGrantId", GRANT_ID);
        scopeInput.put("delegatedProjectId", fixture.projectId.toString());
        scopeInput.put("delegatedScopes", SCOPE);
        String scopeHash = digests.sha256(digests.canonicalJson(scopeInput));
        Instant now = Instant.now();
        var acquired = operations.acquire(digests.sha256(key), scopeHash, submissionDigest,
                null, UUID.randomUUID(), now, Duration.ofMinutes(10));
        jdbc.update("""
                update story_context_operations
                set lease_expires_at = ?
                where operation_id = ?
                """, java.sql.Timestamp.from(now.minusSeconds(1)), acquired.operation().operationId());
        return acquired.operation().operationId();
    }

    private Fixture fixture(Path workspace) throws Exception {
        Path document = workspace.resolve("docs/story.md");
        Files.createDirectories(document.getParent());
        Files.writeString(document, "Core associates every query execution with its operation.\n");

        String slug = "mcp-core-http-" + UUID.randomUUID();
        Project project = projects.save(Project.builder().name(slug).slug(slug)
                .status(ProjectStatus.ACTIVE).build());
        EngineeringStory story = stories.save(EngineeringStory.builder().project(project)
                .storyNumber(265).title("Canonical Story Agent HTTP integration")
                .status(StoryStatus.REGISTERED).storyPath("docs/story.md").build());
        Source source = sources.save(Source.builder().project(project).type(SourceType.GIT_REPOSITORY)
                .name("MCP Core HTTP integration source").repositoryUrl("file:///mcp-core-http")
                .defaultBranch("main").provider(GitProvider.GENERIC_GIT).active(true).build());
        Analysis profileAnalysis = analysisRepository.save(Analysis.builder().project(project)
                .selectedSource(source).type(AnalysisType.STORY_CONTEXT_ANALYSIS)
                .intentId("project-understanding").intentVersion("v1")
                .status(AnalysisStatus.COMPLETED).targetRevision(REVISION)
                .userGuidance(Map.of()).createdAt(Instant.EPOCH).updatedAt(Instant.EPOCH).build());
        profiles.save(ProjectProfileSnapshot.builder().id(UUID.randomUUID()).project(project)
                .analysis(profileAnalysis).profileVersion("mcp-http-profile-v1")
                .rendererVersion("mcp-http-renderer-v1").generatedAt(Instant.EPOCH)
                .requestedRevision(REVISION).resolvedRevisions(Map.of("source", REVISION))
                .completenessStatus(ProfileCompletenessStatus.COMPLETE).collectionComplete(true)
                .truncated(false).warningCount(0).errorCount(0).successfulCollectorCount(1)
                .collectorsWithWarningsCount(0).failedCollectorCount(0)
                .sections(List.of(Map.of("name", "test", "content", "MCP HTTP profile")))
                .deterministicSummary("MCP HTTP profile").sourceObservations(List.of())
                .characteristicCount(1).build());
        memberships.save(ProjectMembership.builder().principalId(PRINCIPAL_ID)
                .project(project).role(ProjectRole.PROJECT_OWNER).build());
        doAnswer(invocation -> new SynchronizedWorkspace(
                source.getId(), workspace, REVISION)).when(workspaceManager).synchronize(any(), any());
        when(taskAuthorization.authorizeAndIssue(any(), any())).thenReturn(
                new AiTaskExecutionAuthorizationService.AuthorizedExecution(
                        AiCredentialBinding.builder().id(UUID.randomUUID()).build(),
                        PROVIDER, MODEL, Map.of("maxOutputTokens", 4096)));
        return new Fixture(slug, story.getId(), project.getId());
    }

    @Autowired private com.hopeful117.devlogai.analysis.repository.AnalysisRepository analysisRepository;

    private record Fixture(String projectSlug, UUID storyId, UUID projectId) {}

    @TestConfiguration(proxyBeanMethods = false)
    static class CoreTestDoubles {
        @Bean
        @Primary
        CapturingAiEngineClient integrationAiEngineClient() {
            return new CapturingAiEngineClient();
        }

        @Bean
        @Primary
        WorkspaceManager integrationWorkspaceManager() {
            return mock(WorkspaceManager.class);
        }

        @Bean
        @Primary
        AiTaskExecutionAuthorizationService integrationTaskAuthorization() {
            return mock(AiTaskExecutionAuthorizationService.class);
        }

        @Bean
        @Primary
        AiEngineBindingClient integrationBindingClient() {
            AiEngineBindingClient client = mock(AiEngineBindingClient.class);
            doNothing().when(client).register(any());
            return client;
        }

        @Bean
        @Primary
        StoryContextCompletionPolicyResolver integrationCompletionPolicyResolver() {
            return (provider, model, intent, complexity) -> Optional.of(StoryContextCompletionPolicy.builder()
                    .policyVersion("story-context-completion-v1").provider(provider).modelIdentifier(model)
                    .intentId(intent).complexityClass(complexity).minimumOutputTokens(2048)
                    .targetOutputTokens(6000).maximumOutputTokens(16384)
                    .contextCapacityTokens(1_048_576).measurementCertainty("TEST_FIXTURE")
                    .status("ACTIVE").createdAt(Instant.EPOCH).build());
        }

        @Bean
        @Primary
        AuthenticatedPrincipalResolver integrationPrincipalResolver(
                ProjectRepository projects, AiTaskRepository tasks) {
            return request -> {
                String[] path = request.getRequestURI().split("/");
                if (path.length > 5 && "projects".equals(path[4])) {
                    return projects.findBySlug(path[5]).map(project -> principal(project.getId()));
                }
                if (path.length > 5 && "tasks".equals(path[4])) {
                    try {
                        UUID taskId = UUID.fromString(path[5]);
                        return tasks.findById(taskId)
                                .map(task -> principal(task.getAnalysis().getProject().getId()));
                    } catch (IllegalArgumentException ignored) {
                        return Optional.empty();
                    }
                }
                return Optional.empty();
            };
        }

        private AuthenticatedPrincipal principal(UUID projectId) {
            return new AuthenticatedPrincipal(PRINCIPAL_ID, PrincipalKind.HUMAN, "integration-test",
                    TECHNICAL_ACTOR_ID, GRANT_ID, projectId.toString(), SCOPE);
        }

        @Bean
        SecurityFilterChain coreIntegrationSecurity(HttpSecurity http) throws Exception {
            return http
                    .csrf(csrf -> csrf.ignoringRequestMatchers(
                            "/api/v1/story-context-agent/projects/*/tasks",
                            "/api/v1/story-context-agent/tasks/*/callback",
                            "/api/v1/story-context-agent/tasks/*/investigation/actions"))
                    .authorizeHttpRequests(auth -> auth
                            .requestMatchers("/api/v1/story-context-agent/projects/*/tasks",
                                    "/api/v1/story-context-agent/tasks/*/snapshot").permitAll()
                            .requestMatchers("/api/v1/story-context-agent/tasks/*/callback",
                                    "/api/v1/story-context-agent/tasks/*/investigation/actions").permitAll()
                            .anyRequest().authenticated())
                    .build();
        }
    }

    static class CapturingAiEngineClient implements AIEngineClient {
        private int queryUnderstandingCount;
        private int finalSubmissionCount;
        private boolean externalCallInsideTransaction;
        private QueryUnderstandingResponse queryResponse;

        @Override
        public QueryUnderstandingResponse understandQuery(
                com.hopeful117.devlogai.ai.engine.dto.QueryUnderstandingRequest request) {
            externalCallInsideTransaction |=
                    org.springframework.transaction.support.TransactionSynchronizationManager
                            .isActualTransactionActive();
            queryUnderstandingCount++;
            return queryResponse;
        }

        @Override
        public AiTaskSubmissionResponse submit(PromptRequest request) {
            externalCallInsideTransaction |=
                    org.springframework.transaction.support.TransactionSynchronizationManager
                            .isActualTransactionActive();
            finalSubmissionCount++;
            return new AiTaskSubmissionResponse(request.correlationId(), true,
                    UUID.randomUUID().toString(), Instant.now());
        }

        @Override
        public com.hopeful117.devlogai.ai.engine.dto.DeliverableGenerationResponse generateDeliverable(
                com.hopeful117.devlogai.ai.engine.dto.DeliverableGenerationRequest request) {
            throw new UnsupportedOperationException("not part of MCP/Core HTTP integration");
        }

        @Override
        public AiTaskSubmissionResponse submit(
                com.hopeful117.devlogai.ai.engine.dto.AiTaskSubmissionRequest request) {
            throw new UnsupportedOperationException("legacy submission is not part of integration");
        }
    }
}
