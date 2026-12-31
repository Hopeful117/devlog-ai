package com.hopeful117.devlogai.storycontextanalysis.usecase;

import com.hopeful117.devlogai.ai.engine.client.AIEngineClient;
import com.hopeful117.devlogai.aicatalog.service.AiProviderCatalogService;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultRequest;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultStatus;
import com.hopeful117.devlogai.ai.engine.dto.AiInteractionTraceRequest;
import com.hopeful117.devlogai.ai.engine.dto.PromptExecutionMetadata;
import com.hopeful117.devlogai.ai.engine.dto.PromptRequest;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskSubmissionResponse;
import com.hopeful117.devlogai.ai.task.entity.AiTask;
import com.hopeful117.devlogai.ai.task.entity.AiTaskStatus;
import com.hopeful117.devlogai.ai.task.entity.AiTaskType;
import com.hopeful117.devlogai.ai.reference.AiReferenceRegistry;
import com.hopeful117.devlogai.ai.task.repository.AiTaskRepository;
import com.hopeful117.devlogai.ai.task.service.AiTaskService;
import com.hopeful117.devlogai.aicredentialbinding.entity.AiCredentialBinding;
import com.hopeful117.devlogai.aicredentialbinding.entity.AiCredentialBindingStatus;
import com.hopeful117.devlogai.aicredentialbinding.repository.AiCredentialBindingRepository;
import com.hopeful117.devlogai.aicredentialbinding.service.AiEngineBindingClient;
import com.hopeful117.devlogai.aicredentialbinding.service.AiTaskExecutionAuthorizationService;
import com.hopeful117.devlogai.analysis.entity.Analysis;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.analysis.repository.AnalysisRepository;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.authorization.ProjectMembershipRepository;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContext;
import com.hopeful117.devlogai.contracts.engineeringcontext.ContextRequestEcho;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContextFreshness;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContextMetadata;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringEvidence;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringEvidenceContent;
import com.hopeful117.devlogai.contracts.engineeringcontext.ContextSection;
import com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef;
import com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult;
import com.hopeful117.devlogai.contracts.engineeringcontext.TrustTier;
import com.hopeful117.devlogai.engineeringcontext.EngineeringContextFacade;
import com.hopeful117.devlogai.engineeringcontext.CanonicalEngineeringContext;
import com.hopeful117.devlogai.engineeringcontext.CanonicalContextDigest;
import com.hopeful117.devlogai.repositorycontext.ContextProfile;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextDiagnostics;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessResponse;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessSummary;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessStatus;
import com.hopeful117.devlogai.projectfreshness.ProjectRefreshGuidance;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.intent.service.IntentCatalog;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.story.entity.StoryStatus;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import com.hopeful117.devlogai.storycontextanalysis.entity.StoryContextAnalysis;
import com.hopeful117.devlogai.storycontextanalysis.repository.StoryContextAnalysisRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import tools.jackson.databind.ObjectMapper;

import java.time.Instant;
import java.util.List;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.lenient;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class AnalyzeStoryContextUseCaseTest {

    private static final String PROJECT_SLUG = "devlog-ai";
    private static final String INTENT_ID = "engineering-story-context-analysis";
    private static final String CONTEXT_DIGEST = "a".repeat(64);
    private static final String PROJECTION_DIGEST = "b".repeat(64);
    private static final String CANONICAL_REFERENCE = "src/main/java/Canonical.java";
    private static final String DOCUMENT_REFERENCE =
            "document:00000000-0000-0000-0000-000000000001:docs/stories/0119/story.md@repository-revision";
    private static final String PROVENANCE_IDENTIFIER = "fact:historical-provenance";
    private static final String RELATED_REFERENCE = "src/main/java/Related.java";
    private static final String PROJECT_REVISION = "repository-revision";
    private static final Map<String, Object> CALLBACK_FRESHNESS = Map.of(
            "sourceRevision", Map.of("kind", "PROJECT_REVISION", "project", PROJECT_SLUG,
                    "revision", PROJECT_REVISION),
            "state", "STALE");

    @Mock private ProjectRepository projectRepository;
    @Mock private ProjectMembershipRepository membershipRepository;
    @Mock private EngineeringStoryRepository storyRepository;
    @Mock private EngineeringContextFacade engineeringContextFacade;
    @Mock private IntentCatalog intentCatalog;
    @Mock private AiTaskService aiTaskService;
    @Mock private AIEngineClient aiEngineClient;
    @Mock private AiEngineBindingClient aiEngineBindingClient;
    @Mock private AiTaskExecutionAuthorizationService taskAuthorizationService;
    @Mock private AiTaskRepository aiTaskRepository;
    @Mock private StoryContextAnalysisRepository storyContextAnalysisRepository;
    @Mock private AnalysisRepository analysisRepository;
    @Mock private AiCredentialBindingRepository credentialBindingRepository;

    private AnalyzeStoryContextUseCase useCase;

    @BeforeEach
    void setUp() {
        ObjectMapper objectMapper = new ObjectMapper();
        useCase = new AnalyzeStoryContextUseCase(
                projectRepository,
                new CoreProjectAuthorizationService(projectRepository, membershipRepository, "", ""),
                storyRepository,
                new StoryContextPreparationService(
                        projectRepository,
                        storyRepository,
                        engineeringContextFacade,
                        objectMapper),
                intentCatalog,
                aiTaskService,
                aiEngineClient,
                aiTaskRepository,
                objectMapper,
                new StoryContextDigestService(objectMapper),
                new StoryContextCallbackIdentityValidator(),
                new StoryContextCallbackService(
                        aiTaskRepository,
                        storyRepository,
                        storyContextAnalysisRepository,
                        objectMapper,
                        new StoryContextCallbackIdentityValidator()),
                 new StoryContextSubmissionService(
                         intentCatalog,
                         aiTaskService,
                         aiEngineClient,
                        aiTaskRepository,
                        analysisRepository,
                         objectMapper,
                         new StoryContextDigestService(objectMapper),
                         null,
                         aiEngineBindingClient,
                           taskAuthorizationService, new AiProviderCatalogService(),
                           StoryContextTestPolicy.resolver(), new StoryContextOutputTokenCeiling("32768")),
                analysisRepository,
                credentialBindingRepository
        );
    }

    @Test
    void executeUsesCanonicalFacadeWithoutBroadeningGrounding() throws Exception {
        UUID projectId = UUID.randomUUID();
        UUID storyId = UUID.randomUUID();
        UUID analysisId = UUID.randomUUID();
        Project project = project(projectId);
        EngineeringStory story = story(storyId, project);
        EngineeringContext engineeringContext = engineeringContext();
        CanonicalEngineeringContext canonicalContext = new CanonicalEngineeringContext(
                engineeringContext, repositoryContext(), CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID,
                        List.of(CANONICAL_REFERENCE), storyId),
                Map.of("status", "STALE", "repositoryRevision", "repository-revision"),
                Map.of("candidateCount", 1, "selectedCount", 1, "discardedCount", 0,
                        "usedTokens", 100, "budget", 10_000), Map.of(DOCUMENT_REFERENCE, "TECHNICAL_EVIDENCE"),
                List.of(new EvidenceRef(DOCUMENT_REFERENCE, "document://story-0119")));
        IntentDefinition intent = intent();
        AiTask task = AiTask.builder()
                .id(UUID.randomUUID())
                .correlationId(UUID.randomUUID())
                .status(AiTaskStatus.CREATED)
                .contextSnapshot(Map.of("storyId", storyId.toString()))
                .build();

        when(projectRepository.findBySlug(PROJECT_SLUG)).thenReturn(Optional.of(project));
        lenient().when(storyRepository.findDetailedById(storyId)).thenReturn(Optional.of(story));
        lenient().when(storyRepository.findById(storyId)).thenReturn(Optional.of(story));
        when(intentCatalog.resolve(INTENT_ID, "v1")).thenReturn(intent);
        when(engineeringContextFacade.getCanonicalEngineeringContext(
                PROJECT_SLUG, INTENT_ID, List.of("src/main/java/Canonical.java"), storyId))
                .thenReturn(canonicalContext);
        when(analysisRepository.save(any(Analysis.class)))
                .thenAnswer(invocation -> {
                    Analysis saved = invocation.getArgument(0);
                    saved.setId(UUID.randomUUID());
                    return saved;
                });
        when(aiTaskService.createForStoryContextAnalysisEntity(
                any(UUID.class), eq(AiTaskType.STORY_CONTEXT_ANALYSIS), eq(INTENT_ID), eq("v1"),
                eq("story-context-analysis-prompt-v1"), any(), any(String.class),
                 any(), eq(null), any(AiReferenceRegistry.class)))
                .thenReturn(task);
        when(aiTaskRepository.findById(task.getId())).thenReturn(Optional.of(task));

        UUID projectIdForPrincipal = project.getId();
        AuthenticatedPrincipal principal = new AuthenticatedPrincipal(
                "human-1", PrincipalKind.HUMAN, "test", "mcp-actor",
                UUID.randomUUID().toString(), projectIdForPrincipal.toString(),
                "MCP_STORY_AGENT_EXECUTE");
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(projectIdForPrincipal), any())).thenReturn(true);
        when(taskAuthorizationService.authorizeAndIssue(any(), eq(task))).thenReturn(
                new AiTaskExecutionAuthorizationService.AuthorizedExecution(
                        AiCredentialBinding.builder().id(UUID.randomUUID()).build(),
                        "anthropic", "claude-opus-5-5", Map.of("maxOutputTokens", 4096)));
        when(aiEngineClient.submit(any(PromptRequest.class))).thenReturn(
                new AiTaskSubmissionResponse(task.getCorrelationId(), true, "external-job-1", Instant.now()));

        UUID result = useCase.execute(
                PROJECT_SLUG, storyId, INTENT_ID, List.of("src/main/java/Canonical.java"), null,
                null, principal, "anthropic");

        assertEquals(task.getId(), result);
        verify(engineeringContextFacade).getCanonicalEngineeringContext(
                PROJECT_SLUG, INTENT_ID, List.of("src/main/java/Canonical.java"), storyId);
        verify(engineeringContextFacade, never()).getEngineeringContext(any(), any(), any(), any());
        ArgumentCaptor<PromptRequest> promptCaptor = ArgumentCaptor.forClass(PromptRequest.class);
        verify(aiEngineClient).submit(promptCaptor.capture());
        PromptRequest request = promptCaptor.getValue();
        assertEquals("engineering-context-v2",
                ((Map<?, ?>) request.selectedKnowledge().get("policy")).get("compositionVersion"));
        assertTrue(request.selectedKnowledge().keySet().containsAll(List.of(
                "contractVersion", "projectionVersion", "contextDigest", "request", "freshness",
                "context", "groundingCandidates", "accounting", "policy")));
        @SuppressWarnings("unchecked")
        ArgumentCaptor<UUID> executionAnalysisId = ArgumentCaptor.forClass(UUID.class);
        verify(aiTaskService).createForStoryContextAnalysisEntity(
                executionAnalysisId.capture(), eq(AiTaskType.STORY_CONTEXT_ANALYSIS), eq(INTENT_ID), eq("v1"),
                eq("story-context-analysis-prompt-v1"), any(), any(String.class),
                any(), eq(null), any(AiReferenceRegistry.class));
        assertFalse(request.groundingContract().containsKey("allowedEvidenceReferences"));
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> typedGrounding =
                (List<Map<String, Object>>) request.groundingContract().get("allowedGroundingReferences");
        assertEquals("REPOSITORY_EVIDENCE", typedGrounding.get(0).get("type"));
        assertEquals(DOCUMENT_REFERENCE, typedGrounding.get(0).get("ref"));
        assertEquals(DOCUMENT_REFERENCE, typedGrounding.get(0).get("coreReference"));
        assertEquals(DOCUMENT_REFERENCE, typedGrounding.get(0).get("taskReference"));
        assertEquals("PROJECT_REVISION", typedGrounding.get(0).get("scope"));
        assertEquals(PROJECT_SLUG, typedGrounding.get(0).get("project"));
        assertEquals("repository-revision", typedGrounding.get(0).get("revision"));
        assertEquals(64, request.contextDigest().length());
        assertNotNull(request.projectionDigest());
        assertEquals(request.projectionDigest(), request.metadata().get("projectionDigest"));
        assertEquals(StoryContextAgentProjectionV1.CONTRACT_VERSION,
                request.metadata().get("contractVersion"));
        assertEquals(StoryContextAgentProjectionV1.PROJECTION_VERSION,
                request.metadata().get("projectionVersion"));
        @SuppressWarnings("unchecked")
        Map<String, Object> persistedProjection =
                (Map<String, Object>) task.getContextSnapshot().get("projection");
        assertEquals(StoryContextAgentProjectionV1.PROJECTION_VERSION, persistedProjection.get("projectionVersion"));
        assertEquals(request.selectedKnowledge(), persistedProjection);
        assertEquals(StoryContextAgentProjectionV1.CONTRACT_VERSION, persistedProjection.get("contractVersion"));
        @SuppressWarnings("unchecked")
        Map<String, Object> projectionGrounding = (Map<String, Object>) persistedProjection.get("groundingCandidates");
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> projectionReferences =
                (List<Map<String, Object>>) projectionGrounding.get("repositoryEvidence");
        assertFalse(projectionReferences.isEmpty());
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> snapshotEvidence =
                (List<Map<String, Object>>) ((Map<String, Object>) persistedProjection.get("context"))
                        .get("repositoryEvidence");
        assertEquals(1, snapshotEvidence.size());
        assertEquals(DOCUMENT_REFERENCE, snapshotEvidence.get(0).get("reference"));
        assertEquals(Map.of("sourceType", "REPOSITORY", "repositoryLocation", "devlog://evidence/canonical",
                        "originatingFile", "docs/stories/0119/story.md", "identifier", PROVENANCE_IDENTIFIER),
                snapshotEvidence.get(0).get("provenance"));
        assertEquals(PROJECT_REVISION,
                ((Map<String, Object>) snapshotEvidence.get(0).get("content")).get("revision"));
        @SuppressWarnings("unchecked")
        Map<String, Object> projectionReference =
                (Map<String, Object>) projectionReferences.get(0).get("reference");
        assertEquals(Set.of("type", "ref", "scope"), projectionReference.keySet());
        assertEquals(request.selectedKnowledge().get("requestEcho"), persistedProjection.get("requestEcho"));
        assertEquals(request.selectedKnowledge().get("requestEcho"), task.getContextSnapshot().get("requestEcho"));
        assertEquals(request.groundingContract(), task.getContextSnapshot().get("groundingContract"));
        assertEquals(request.projectionDigest(), projectionDigest(persistedProjection));
        assertEquals(request.projectionDigest(), task.getProjectionDigest());
        assertEquals(null, task.getSelectionDigest());
        assertEquals(null, task.getSelectionVersion());
        assertEquals(request.contextDigest(), task.getContextDigest());
        assertEquals(request.projectionDigest(), task.getContextSnapshot().get("projectionDigest"));
        assertTrue(task.getContextSnapshot().containsKey("groundingContract"));

        @SuppressWarnings("unchecked")
        Map<String, Object> freshness = (Map<String, Object>) task.getContextSnapshot()
                .get("contextFreshness");
        assertEquals("STALE", freshness.get("state"));
        assertEquals(Map.of("kind", "PROJECT_REVISION", "project", PROJECT_SLUG, "revision", PROJECT_REVISION), freshness.get("sourceRevision"));
        assertEquals(request.contextDigest(), task.getContextSnapshot().get("contextDigest"));
        assertFalse(task.getContextSnapshot().containsKey("selectionDigest"));
        assertEquals(task.getProjectionDigest(), task.getContextSnapshot().get("projectionDigest"));
        assertEquals("devlog-ai", ((Map<?, ?>) task.getContextSnapshot().get("scope")).get("projectSlug"));
        assertTrue(task.getContextSnapshot().containsKey("requestEcho"));
        assertTrue(task.getContextSnapshot().containsKey("revisions"));
        assertTrue(task.getContextSnapshot().containsKey("policy"));
        assertTrue(task.getContextSnapshot().containsKey("budgets"));
        assertTrue(task.getContextSnapshot().containsKey("accounting"));
        assertTrue(task.getContextSnapshot().containsKey("truncation"));
        assertTrue(task.getContextSnapshot().containsKey("warnings"));
        assertTrue(task.getContextSnapshot().containsKey("referenceMapping"));
        assertTrue(task.getContextSnapshot().containsKey("projection"));
        @SuppressWarnings("unchecked")
        Map<String, Object> policy = (Map<String, Object>) task.getContextSnapshot().get("policy");
        assertEquals(StoryContextAgentProjectionV1.PROJECTION_VERSION, policy.get("contractVersion"));
        assertEquals(request.projectionDigest(), policy.get("projectionDigest"));
        verify(aiTaskService).submit(eq(task.getId()), any());
    }

    @Test
    void projectionDigestCoversCompleteV1PayloadAndIgnoresMapOrder() {
        Map<String, Object> projection = new LinkedHashMap<>();
        projection.put("contractVersion", StoryContextAgentProjectionV1.CONTRACT_VERSION);
        projection.put("projectionVersion", StoryContextAgentProjectionV1.PROJECTION_VERSION);
        projection.put("contextDigest", CONTEXT_DIGEST);
        projection.put("requestEcho", new LinkedHashMap<>(Map.of("projectSlug", PROJECT_SLUG)));
        projection.put("context", new LinkedHashMap<>(Map.of("summary", "stable")));
        projection.put("groundingCandidates", List.of(Map.of("reference", CANONICAL_REFERENCE)));
        projection.put("policy", new LinkedHashMap<>(Map.of("projectionVersion", StoryContextAgentProjectionV1.PROJECTION_VERSION)));

        String baseline = projectionDigest(projection);
        Map<String, Object> changedContext = new LinkedHashMap<>(projection);
        changedContext.put("context", Map.of("summary", "changed"));
        assertNotEquals(baseline, projectionDigest(changedContext));

        Map<String, Object> reordered = new LinkedHashMap<>();
        projection.forEach((key, value) -> reordered.put(key, value));
        assertEquals(baseline, projectionDigest(reordered));
    }

    @Test
    void questionIsPropagatedThroughCorePreparationAndProjectionV2() {
        UUID projectId = UUID.randomUUID();
        UUID storyId = UUID.randomUUID();
        Project project = project(projectId);
        EngineeringStory story = story(storyId, project);
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                engineeringContext(), repositoryContext(), CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of(), storyId),
                Map.of("status", "STALE", "repositoryRevision", PROJECT_REVISION),
                Map.of("candidateCount", 1, "selectedCount", 1, "discardedCount", 0,
                        "usedTokens", 100, "budget", 10_000),
                Map.of(DOCUMENT_REFERENCE, "TECHNICAL_EVIDENCE"),
                List.of(new EvidenceRef(DOCUMENT_REFERENCE, "document://story-0119")));

        when(projectRepository.findBySlug(PROJECT_SLUG)).thenReturn(Optional.of(project));
        lenient().when(storyRepository.findDetailedById(storyId)).thenReturn(Optional.of(story));
        lenient().when(storyRepository.findById(storyId)).thenReturn(Optional.of(story));
        when(engineeringContextFacade.getCanonicalEngineeringContext(
                PROJECT_SLUG, INTENT_ID, List.of(), storyId, "Which component owns polling?"))
                .thenReturn(canonical);

        PreparedStoryContext prepared = new StoryContextPreparationService(
                projectRepository, storyRepository, engineeringContextFacade, new ObjectMapper())
                .prepare(PROJECT_SLUG, storyId, INTENT_ID, List.of(),
                        "Which component owns polling?");

        assertEquals("Which component owns polling?",
                ((Map<?, ?>) prepared.projection().get("request")).get("question"));
        assertEquals(prepared.projection().get("request"), prepared.projection().get("requestEcho"));
        assertEquals("Which component owns polling?",
                ((Map<?, ?>) prepared.projection().get("requestEcho")).get("question"));
        assertEquals("Which component owns polling?",
                ((Map<?, ?>) prepared.projection().get("scope")).get("question"));
        assertEquals(INTENT_ID, ((Map<?, ?>) prepared.projection().get("request")).get("intent"));
        assertEquals("story-context-agent-projection/v2", prepared.projection().get("contractVersion"));
        verify(engineeringContextFacade).getCanonicalEngineeringContext(
                PROJECT_SLUG, INTENT_ID, List.of(), storyId, "Which component owns polling?");
    }

    private String projectionDigest(Map<String, Object> projection) {
        Map<String, Object> identity = new LinkedHashMap<>(projection);
        identity.remove("projectionDigest");
        return CanonicalContextDigest.calculate(identity);
    }

    @Test
    void executeFailsClosedWhenCanonicalContextIsUnavailable() {
        UUID projectId = UUID.randomUUID();
        UUID storyId = UUID.randomUUID();
        Project project = project(projectId);
        EngineeringStory story = story(storyId, project);
        IntentDefinition intent = intent();

        when(projectRepository.findBySlug(PROJECT_SLUG)).thenReturn(Optional.of(project));
        lenient().when(storyRepository.findDetailedById(storyId)).thenReturn(Optional.of(story));
        lenient().when(storyRepository.findById(storyId)).thenReturn(Optional.of(story));
        when(intentCatalog.resolve(INTENT_ID, "v1")).thenReturn(intent);
        when(engineeringContextFacade.getCanonicalEngineeringContext(
                PROJECT_SLUG, INTENT_ID, List.of(), storyId)).thenReturn(null);
        AuthenticatedPrincipal principal = new AuthenticatedPrincipal(
                "human-1", PrincipalKind.HUMAN, "test");
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(projectId), any())).thenReturn(true);

        assertThrows(IllegalStateException.class,
                () -> useCase.execute(
                        PROJECT_SLUG, storyId, INTENT_ID, List.of(), null, null, principal, "test-provider"));
        verify(membershipRepository).existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(projectId), any());
        verify(engineeringContextFacade).getCanonicalEngineeringContext(
                PROJECT_SLUG, INTENT_ID, List.of(), storyId);
        verify(engineeringContextFacade, never()).getEngineeringContext(any(), any(), any(), any());
        verify(aiTaskService, never()).createForStoryContextAnalysisEntity(
                any(), any(), any(), any(), any(), any(), any(), any(), any(), any());
    }

    @Test
    void executeFailsClosedWhenCanonicalFacadeReturnsNoContext() {
        UUID projectId = UUID.randomUUID();
        UUID storyId = UUID.randomUUID();
        Project project = project(projectId);
        EngineeringStory story = story(storyId, project);

        when(projectRepository.findBySlug(PROJECT_SLUG)).thenReturn(Optional.of(project));
        lenient().when(storyRepository.findDetailedById(storyId)).thenReturn(Optional.of(story));
        lenient().when(storyRepository.findById(storyId)).thenReturn(Optional.of(story));
        when(intentCatalog.resolve(INTENT_ID, "v1")).thenReturn(intent());
        AuthenticatedPrincipal principal = new AuthenticatedPrincipal(
                "human-1", PrincipalKind.HUMAN, "test");
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(projectId), any())).thenReturn(true);
        IllegalStateException error = assertThrows(
                IllegalStateException.class,
                () -> useCase.execute(
                        PROJECT_SLUG, storyId, INTENT_ID, List.of(), null, null, principal, "test-provider"));

        assertEquals("Canonical EngineeringContext is required for Story Context Analysis", error.getMessage());

        verify(membershipRepository).existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(projectId), any());
        verify(engineeringContextFacade).getCanonicalEngineeringContext(
                PROJECT_SLUG, INTENT_ID, List.of(), storyId);
        verify(engineeringContextFacade, never()).getEngineeringContext(any(), any(), any(), any());
        verify(aiTaskService, never()).createForStoryContextAnalysisEntity(
                any(), any(), any(), any(), any(), any(), any(), any(), any(), any());
    }

    @Test
    void differentRequestWithReusedIdempotencyKeyConflictsBeforeConstruction() {
        UUID projectId = UUID.randomUUID();
        UUID storyId = UUID.randomUUID();
        Project project = project(projectId);
        EngineeringStory story = story(storyId, project);
        AiTask existing = AiTask.builder().id(UUID.randomUUID())
                .submissionDigest("different-request")
                .build();

        when(projectRepository.findBySlug(PROJECT_SLUG)).thenReturn(Optional.of(project));
        lenient().when(storyRepository.findDetailedById(storyId)).thenReturn(Optional.of(story));
        lenient().when(storyRepository.findById(storyId)).thenReturn(Optional.of(story));
        when(intentCatalog.resolve(INTENT_ID, "v1")).thenReturn(intent());
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(projectId), any())).thenReturn(true);
        when(aiTaskRepository.findByIdempotencyKeyHashAndIdempotencyScopeHash(any(), any()))
                .thenReturn(Optional.of(existing));
        AuthenticatedPrincipal principal = new AuthenticatedPrincipal(
                "human-1", PrincipalKind.HUMAN, "test", "mcp-actor",
                "grant-1", projectId.toString(), "MCP_STORY_AGENT_EXECUTE");

        assertThrows(com.hopeful117.devlogai.shared.exception.ConflictException.class,
                () -> useCase.execute(PROJECT_SLUG, storyId, INTENT_ID, List.of(), null,
                        "same-key", principal, "chatgpt"));
        ArgumentCaptor<String> keyHash = ArgumentCaptor.forClass(String.class);
        ArgumentCaptor<String> scopeHash = ArgumentCaptor.forClass(String.class);
        verify(aiTaskRepository).findByIdempotencyKeyHashAndIdempotencyScopeHash(
                keyHash.capture(), scopeHash.capture());
        assertNotEquals(keyHash.getValue(), scopeHash.getValue());
        assertEquals(64, scopeHash.getValue().length());
        verify(aiTaskRepository, never()).findBySubmissionDigest(any());
        verify(engineeringContextFacade, never()).getCanonicalEngineeringContext(
                any(), any(), any(), any());
        verify(analysisRepository, never()).save(any(Analysis.class));
    }

    @Test
    void identicalContentWithNewIdempotencyKeyStartsNewOperation() {
        UUID projectId = UUID.randomUUID();
        UUID storyId = UUID.randomUUID();
        UUID existingTaskId = UUID.randomUUID();
        Project project = project(projectId);
        EngineeringStory story = story(storyId, project);
        AiTask existing = AiTask.builder().id(existingTaskId)
                .submissionDigest("same-request")
                .build();
        AuthenticatedPrincipal principal = new AuthenticatedPrincipal(
                "human-1", PrincipalKind.HUMAN, "test", "mcp-actor",
                "grant-1", projectId.toString(), "MCP_STORY_AGENT_EXECUTE");

        when(projectRepository.findBySlug(PROJECT_SLUG)).thenReturn(Optional.of(project));
        lenient().when(storyRepository.findDetailedById(storyId)).thenReturn(Optional.of(story));
        lenient().when(storyRepository.findById(storyId)).thenReturn(Optional.of(story));
        when(intentCatalog.resolve(INTENT_ID, "v1")).thenReturn(intent());
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(projectId), any())).thenReturn(true);
        when(aiTaskRepository.findByIdempotencyKeyHashAndIdempotencyScopeHash(any(), any()))
                .thenReturn(Optional.empty());
        when(aiTaskRepository.findByIdempotencyKeyHashAndIdempotencyScopeHashIsNull(any()))
                .thenReturn(Optional.empty());
        when(engineeringContextFacade.getCanonicalEngineeringContext(any(), any(), any(), any()))
                .thenReturn(null);

        assertThrows(IllegalStateException.class,
                () -> useCase.execute(PROJECT_SLUG, storyId, INTENT_ID, List.of(), null,
                        "new-runtime-key", principal, "chatgpt"));
        verify(aiTaskRepository, never()).findBySubmissionDigest(any());
        verify(engineeringContextFacade).getCanonicalEngineeringContext(
                PROJECT_SLUG, INTENT_ID, List.of(), storyId);
        verify(analysisRepository, never()).save(any(Analysis.class));
    }

    @Test
    void failedTaskWithIdenticalContentDoesNotAffectNewOperation() {
        UUID projectId = UUID.randomUUID();
        UUID storyId = UUID.randomUUID();
        Project project = project(projectId);
        EngineeringStory story = story(storyId, project);
        AiTask failed = AiTask.builder().id(UUID.randomUUID())
                .submissionDigest("same-request")
                .idempotencyKeyHash("old-key")
                .idempotencyScopeHash("old-scope")
                .status(AiTaskStatus.FAILED)
                .build();
        AuthenticatedPrincipal principal = new AuthenticatedPrincipal(
                "human-1", PrincipalKind.HUMAN, "test", "mcp-actor",
                "grant-1", projectId.toString(), "MCP_STORY_AGENT_EXECUTE");

        when(projectRepository.findBySlug(PROJECT_SLUG)).thenReturn(Optional.of(project));
        lenient().when(storyRepository.findDetailedById(storyId)).thenReturn(Optional.of(story));
        lenient().when(storyRepository.findById(storyId)).thenReturn(Optional.of(story));
        when(intentCatalog.resolve(INTENT_ID, "v1")).thenReturn(intent());
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(projectId), any())).thenReturn(true);
        when(aiTaskRepository.findByIdempotencyKeyHashAndIdempotencyScopeHash(any(), any()))
                .thenReturn(Optional.empty());
        when(aiTaskRepository.findByIdempotencyKeyHashAndIdempotencyScopeHashIsNull(any()))
                .thenReturn(Optional.empty());
        when(engineeringContextFacade.getCanonicalEngineeringContext(any(), any(), any(), any()))
                .thenReturn(null);

        // Reaching context construction proves the dead task was not served as an idempotent hit.
        assertThrows(IllegalStateException.class,
                () -> useCase.execute(PROJECT_SLUG, storyId, INTENT_ID, List.of(), null,
                        "new-runtime-key", principal, "chatgpt"));
        verify(aiTaskRepository, never()).findBySubmissionDigest(any());
        assertEquals("same-request", failed.getSubmissionDigest());
        assertEquals("old-key", failed.getIdempotencyKeyHash());
        assertEquals("old-scope", failed.getIdempotencyScopeHash());
        verify(engineeringContextFacade).getCanonicalEngineeringContext(
                PROJECT_SLUG, INTENT_ID, List.of(), storyId);
    }

    @Test
    void expiredTaskWithIdenticalContentDoesNotAffectNewOperation() {
        UUID projectId = UUID.randomUUID();
        UUID storyId = UUID.randomUUID();
        UUID bindingId = UUID.randomUUID();
        Project project = project(projectId);
        EngineeringStory story = story(storyId, project);
        AiTask reservation = AiTask.builder().id(UUID.randomUUID())
                .submissionDigest("same-request")
                .status(AiTaskStatus.CREATED)
                .credentialBindingId(bindingId)
                .build();
        AiCredentialBinding expired = AiCredentialBinding.builder().id(bindingId)
                .status(AiCredentialBindingStatus.ACTIVE)
                .expiresAt(Instant.now().minusSeconds(60))
                .build();
        AuthenticatedPrincipal principal = new AuthenticatedPrincipal(
                "human-1", PrincipalKind.HUMAN, "test", "mcp-actor",
                "grant-1", projectId.toString(), "MCP_STORY_AGENT_EXECUTE");

        when(projectRepository.findBySlug(PROJECT_SLUG)).thenReturn(Optional.of(project));
        lenient().when(storyRepository.findDetailedById(storyId)).thenReturn(Optional.of(story));
        lenient().when(storyRepository.findById(storyId)).thenReturn(Optional.of(story));
        when(intentCatalog.resolve(INTENT_ID, "v1")).thenReturn(intent());
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(projectId), any())).thenReturn(true);
        when(aiTaskRepository.findByIdempotencyKeyHashAndIdempotencyScopeHash(any(), any()))
                .thenReturn(Optional.empty());
        when(aiTaskRepository.findByIdempotencyKeyHashAndIdempotencyScopeHashIsNull(any()))
                .thenReturn(Optional.empty());
        when(engineeringContextFacade.getCanonicalEngineeringContext(any(), any(), any(), any()))
                .thenReturn(null);

        assertThrows(IllegalStateException.class,
                () -> useCase.reserveCredentialBinding(PROJECT_SLUG, storyId, INTENT_ID, List.of(),
                        Map.of(), "new-binding-key", principal, "chatgpt"));
        verify(aiTaskRepository, never()).findBySubmissionDigest(any());
        assertEquals("same-request", reservation.getSubmissionDigest());
    }

    @Test
    void legacyUnscopedKeyCannotBeReusedAcrossTheScopedContract() {
        UUID projectId = UUID.randomUUID();
        UUID storyId = UUID.randomUUID();
        Project project = project(projectId);
        EngineeringStory story = story(storyId, project);
        AiTask legacy = AiTask.builder().id(UUID.randomUUID())
                .submissionDigest("legacy-request")
                .idempotencyKeyHash("legacy-key-hash")
                .build();
        AuthenticatedPrincipal principal = new AuthenticatedPrincipal(
                "human-1", PrincipalKind.HUMAN, "test", "mcp-actor",
                "grant-1", projectId.toString(), "MCP_STORY_AGENT_EXECUTE");

        when(projectRepository.findBySlug(PROJECT_SLUG)).thenReturn(Optional.of(project));
        lenient().when(storyRepository.findDetailedById(storyId)).thenReturn(Optional.of(story));
        lenient().when(storyRepository.findById(storyId)).thenReturn(Optional.of(story));
        when(intentCatalog.resolve(INTENT_ID, "v1")).thenReturn(intent());
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(projectId), any())).thenReturn(true);
        when(aiTaskRepository.findByIdempotencyKeyHashAndIdempotencyScopeHashIsNull(any()))
                .thenReturn(Optional.of(legacy));

        assertThrows(com.hopeful117.devlogai.shared.exception.ConflictException.class,
                () -> useCase.execute(PROJECT_SLUG, storyId, INTENT_ID, List.of(), null,
                        "legacy-key", principal, "chatgpt"));
        verify(engineeringContextFacade, never()).getCanonicalEngineeringContext(
                any(), any(), any(), any());
        verify(aiTaskRepository, never()).findBySubmissionDigest(any());
    }

    @Test
    void timedOutTaskIsNotReturnedByIdempotencyLookupAllowingRetry() {
        UUID projectId = UUID.randomUUID();
        UUID storyId = UUID.randomUUID();
        Project project = project(projectId);
        EngineeringStory story = story(storyId, project);
        AiTask timedOut = AiTask.builder().id(UUID.randomUUID())
                .submissionDigest("same-request")
                .status(AiTaskStatus.TIMED_OUT)
                .build();
        AuthenticatedPrincipal principal = new AuthenticatedPrincipal(
                "human-1", PrincipalKind.HUMAN, "test", "mcp-actor",
                "grant-1", projectId.toString(), "MCP_STORY_AGENT_EXECUTE");

        when(projectRepository.findBySlug(PROJECT_SLUG)).thenReturn(Optional.of(project));
        lenient().when(storyRepository.findDetailedById(storyId)).thenReturn(Optional.of(story));
        lenient().when(storyRepository.findById(storyId)).thenReturn(Optional.of(story));
        when(intentCatalog.resolve(INTENT_ID, "v1")).thenReturn(intent());
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(projectId), any())).thenReturn(true);
        when(aiTaskRepository.findByIdempotencyKeyHashAndIdempotencyScopeHash(any(), any()))
                .thenReturn(Optional.of(timedOut));
        when(aiTaskRepository.save(timedOut)).thenReturn(timedOut);
        when(engineeringContextFacade.getCanonicalEngineeringContext(any(), any(), any(), any()))
                .thenReturn(null);

        // A TIMED_OUT task must not be returned as an idempotent hit; Core must attempt to
        // build a new context (which may fail here due to null canonical context, but the key
        // assertion is that the idempotency guard does NOT short-circuit).
        assertThrows(IllegalStateException.class,
                () -> useCase.execute(PROJECT_SLUG, storyId, INTENT_ID, List.of(), null,
                        "retry-key", principal, "chatgpt"));
        // All three unique-constraint fields must be cleared so no uk_ai_task_sca_* constraint
        // blocks insertion of the replacement task.
        verify(aiTaskRepository).save(timedOut);
        assertNull(timedOut.getSubmissionDigest());
        assertNull(timedOut.getIdempotencyKeyHash());
        assertNull(timedOut.getIdempotencyScopeHash());
        verify(engineeringContextFacade).getCanonicalEngineeringContext(
                PROJECT_SLUG, INTENT_ID, List.of(), storyId);
        verify(analysisRepository, never()).save(any(Analysis.class));
    }

    @Test
    void failedTaskIsNotReturnedByIdempotencyLookupAllowingRetry() {
        UUID projectId = UUID.randomUUID();
        UUID storyId = UUID.randomUUID();
        Project project = project(projectId);
        EngineeringStory story = story(storyId, project);
        AiTask failed = AiTask.builder().id(UUID.randomUUID())
                .submissionDigest("same-request")
                .status(AiTaskStatus.FAILED)
                .build();
        AuthenticatedPrincipal principal = new AuthenticatedPrincipal(
                "human-1", PrincipalKind.HUMAN, "test", "mcp-actor",
                "grant-1", projectId.toString(), "MCP_STORY_AGENT_EXECUTE");

        when(projectRepository.findBySlug(PROJECT_SLUG)).thenReturn(Optional.of(project));
        lenient().when(storyRepository.findDetailedById(storyId)).thenReturn(Optional.of(story));
        lenient().when(storyRepository.findById(storyId)).thenReturn(Optional.of(story));
        when(intentCatalog.resolve(INTENT_ID, "v1")).thenReturn(intent());
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(projectId), any())).thenReturn(true);
        when(aiTaskRepository.findByIdempotencyKeyHashAndIdempotencyScopeHash(any(), any()))
                .thenReturn(Optional.of(failed));
        when(aiTaskRepository.save(failed)).thenReturn(failed);
        when(engineeringContextFacade.getCanonicalEngineeringContext(any(), any(), any(), any()))
                .thenReturn(null);

        // A FAILED task (e.g. BUDGET_EXHAUSTED) must not block retries with the same key.
        assertThrows(IllegalStateException.class,
                () -> useCase.execute(PROJECT_SLUG, storyId, INTENT_ID, List.of(), null,
                        "retry-key", principal, "chatgpt"));
        verify(aiTaskRepository).save(failed);
        assertNull(failed.getSubmissionDigest());
        assertNull(failed.getIdempotencyKeyHash());
        assertNull(failed.getIdempotencyScopeHash());
        verify(engineeringContextFacade).getCanonicalEngineeringContext(
                PROJECT_SLUG, INTENT_ID, List.of(), storyId);
        verify(analysisRepository, never()).save(any(Analysis.class));
    }

    @Test
    void delegatedExecutionRechecksHumanProjectMembership() {
        UUID projectId = UUID.randomUUID();
        Project project = project(projectId);
        AuthenticatedPrincipal delegated = new AuthenticatedPrincipal(
                "human-1", PrincipalKind.HUMAN, "test", "mcp-actor",
                UUID.randomUUID().toString(), projectId.toString(),
                "MCP_STORY_AGENT_EXECUTE");
        when(projectRepository.findBySlug(PROJECT_SLUG)).thenReturn(Optional.of(project));
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(projectId), any())).thenReturn(false);

        assertThrows(EntityNotFoundException.class, () -> useCase.execute(
                PROJECT_SLUG, null, INTENT_ID, List.of(), null, null, delegated, "chatgpt"));
        verifyNoInteractions(storyRepository, engineeringContextFacade, analysisRepository);
    }

    @Test
    void autonomousAgentExecutionRechecksProjectMembershipWithoutDelegation() {
        UUID projectId = UUID.randomUUID();
        Project project = project(projectId);
        AuthenticatedPrincipal agent = new AuthenticatedPrincipal(
                "opencode-agent", PrincipalKind.AI_AGENT, "test");
        when(projectRepository.findBySlug(PROJECT_SLUG)).thenReturn(Optional.of(project));
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("opencode-agent"), eq(projectId), any())).thenReturn(false);

        assertThrows(EntityNotFoundException.class, () -> useCase.execute(
                PROJECT_SLUG, null, INTENT_ID, List.of(), null, null, agent, "chatgpt"));
        verify(membershipRepository).existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("opencode-agent"), eq(projectId), any());
        verifyNoInteractions(storyRepository, engineeringContextFacade, analysisRepository);
    }

    @Test
    void handleCallbackPersistsValidGroundedAnalysisAndFreshness() {
        UUID storyId = UUID.randomUUID();
        UUID correlationId = UUID.randomUUID();
        EngineeringStory story = story(storyId, project(UUID.randomUUID()));
        Map<String, Object> freshness = Map.of(
                "status", "STALE",
                "repositoryRevision", "repository-revision",
                "contextRevision", "context-revision"
        );
        AiTask task = callbackTask(correlationId, storyId, CANONICAL_REFERENCE, freshness);
        Instant completedAt = Instant.parse("2026-09-09T10:00:00Z");
        AiTaskResultRequest request = completedRequest(
                correlationId, completedAt, storyId, groundedResult(CANONICAL_REFERENCE));

        when(aiTaskRepository.findByCorrelationIdForUpdate(correlationId))
                .thenReturn(Optional.of(task));
        lenient().when(storyRepository.findDetailedById(storyId)).thenReturn(Optional.of(story));
        lenient().when(storyRepository.findById(storyId)).thenReturn(Optional.of(story));

        useCase.handleCallback(correlationId, request);

        ArgumentCaptor<StoryContextAnalysis> analysisCaptor =
                ArgumentCaptor.forClass(StoryContextAnalysis.class);
        verify(storyContextAnalysisRepository).save(analysisCaptor.capture());
        StoryContextAnalysis persisted = analysisCaptor.getValue();
        assertEquals(story, persisted.getStory());
        assertEquals(task, persisted.getAiTask());
        assertEquals(CONTEXT_DIGEST, persisted.getContextDigest());
        assertEquals(freshness, persisted.getContextFreshness());
        assertEquals(AiTaskStatus.COMPLETED, task.getStatus());
        assertEquals(completedAt, task.getCompletedAt());
        verify(aiTaskRepository).save(task);
    }

    @Test
    void handleCallbackRejectsUnauthorizedReferenceWithoutSuccessfulPersistence() {
        UUID storyId = UUID.randomUUID();
        UUID correlationId = UUID.randomUUID();
        AiTask task = callbackTask(correlationId, storyId, CANONICAL_REFERENCE, Map.of());
        AiTaskResultRequest request = completedRequest(
                correlationId,
                Instant.parse("2026-09-09T10:00:00Z"),
                storyId,
                groundedResult("src/main/java/Fabricated.java")
        );
        when(aiTaskRepository.findByCorrelationIdForUpdate(correlationId))
                .thenReturn(Optional.of(task));

        IllegalStateException error = assertThrows(
                IllegalStateException.class,
                () -> useCase.handleCallback(correlationId, request)
        );

        assertTrue(error.getMessage().contains("unauthorized evidence"));
        assertEquals(AiTaskStatus.SUBMITTED, task.getStatus());
        verify(storyContextAnalysisRepository, never()).save(any());
        verify(aiTaskRepository, never()).save(any());
    }

    @Test
    void coreAllowListRejectsOutOfScopeWrongRevisionAndMismatchedProvenanceEntries() {
        UUID storyId = UUID.randomUUID();
        AiTask task = callbackTask(UUID.randomUUID(), storyId, DOCUMENT_REFERENCE, Map.of());
        @SuppressWarnings("unchecked")
        Map<String, Object> originalContract =
                (Map<String, Object>) task.getContextSnapshot().get("groundingContract");
        @SuppressWarnings("unchecked")
        Map<String, Object> originalEntry = (Map<String, Object>)
                ((List<?>) originalContract.get("allowedGroundingReferences")).getFirst();

        for (String invalidField : List.of("scope", "project", "revision", "provenance")) {
            Map<String, Object> contract = new LinkedHashMap<>(originalContract);
            Map<String, Object> entry = new LinkedHashMap<>(originalEntry);
            switch (invalidField) {
                case "scope" -> entry.put("scope", "REPOSITORY");
                case "project" -> entry.put("project", "different-project");
                case "revision" -> entry.put("revision", "stale-revision");
                case "provenance" -> entry.put("provenance", Map.of(
                        "source", "REPOSITORY", "locator", "devlog://evidence/fabricated",
                        "path", "docs/fabricated.md", "identifier", "fabricated"));
                default -> throw new IllegalStateException("Unexpected test mutation: " + invalidField);
            }
            contract.put("allowedGroundingReferences", List.of(entry));

            assertThrows(IllegalStateException.class,
                    () -> AnalyzeStoryContextUseCase.allowedGroundingReferences(contract, task),
                    invalidField);
        }
    }

    @Test
    void handleCallbackRejectsMalformedInteractionTraceBeforeLookupOrMutation() {
        UUID correlationId = UUID.randomUUID();
        UUID storyId = UUID.randomUUID();
        AiTask task = callbackTask(correlationId, storyId, CANONICAL_REFERENCE, Map.of());
        AiTaskResultRequest request = new AiTaskResultRequest(
                correlationId, "job-42", AiTaskResultStatus.COMPLETED,
                Instant.parse("2026-09-09T10:00:00Z"), List.of(), null,
                callbackPromptExecution(storyId), null, groundedResult(CANONICAL_REFERENCE),
                java.util.Collections.singletonList(null));

        assertThrows(com.hopeful117.devlogai.ai.engine.exception.InvalidAiTaskResultException.class,
                () -> useCase.handleCallback(correlationId, request));

        assertEquals(AiTaskStatus.SUBMITTED, task.getStatus());
        verify(aiTaskRepository, never()).findByCorrelationIdForUpdate(any());
        verify(storyContextAnalysisRepository, never()).save(any());
        verify(aiTaskRepository, never()).save(any());
    }

    @Test
    void relationshipBearingFindingsRequireRelationType() {
        List<StoryContextAnalysisResult> results = List.of(
                resultWithSections(List.of(new StoryContextAnalysisResult.ArchitectureFinding(
                                "Architecture", "Description", groundingWithoutRelation())),
                        List.of(), List.of(), List.of(), List.of(), List.of()),
                resultWithSections(List.of(), List.of(new StoryContextAnalysisResult.DecisionFinding(
                                "Decision", "Context", "Choice", "Rationale", groundingWithoutRelation())),
                        List.of(), List.of(), List.of(), List.of()),
                resultWithSections(List.of(), List.of(), List.of(new StoryContextAnalysisResult.HistoricalContextItem(
                                "History", "Description", "2026", List.of(), groundingWithoutRelation())),
                        List.of(), List.of(), List.of()),
                resultWithSections(List.of(), List.of(), List.of(), List.of(new StoryContextAnalysisResult.ImpactedComponentFinding(
                                "Component", "Impact", "MODIFIED", groundingWithoutRelation())),
                        List.of(), List.of())
        );

        for (StoryContextAnalysisResult result : results) {
            UUID correlationId = UUID.randomUUID();
            UUID storyId = UUID.randomUUID();
            when(aiTaskRepository.findByCorrelationIdForUpdate(correlationId))
                    .thenReturn(Optional.of(callbackTask(correlationId, storyId, CANONICAL_REFERENCE, Map.of())));

            IllegalStateException error = assertThrows(
                    IllegalStateException.class,
                    () -> useCase.handleCallback(correlationId, completedRequest(
                            correlationId, Instant.parse("2026-09-09T10:00:00Z"), storyId, result))
            );

            assertTrue(error.getMessage().contains("relationType"), error.getMessage());
        }
    }

    @Test
    void nonRelationshipFindingsMayOmitRelationType() {
        Project project = project(UUID.randomUUID());
        EngineeringStory story = story(UUID.randomUUID(), project);
        lenient().when(storyRepository.findDetailedById(any())).thenReturn(Optional.of(story));
        lenient().when(storyRepository.findById(any())).thenReturn(Optional.of(story));

        List<StoryContextAnalysisResult> results = List.of(
                resultWithSections(List.of(), List.of(), List.of(), List.of(),
                        List.of(new StoryContextAnalysisResult.EvidenceFinding(
                                "Evidence", "Description", "SOURCE", groundingWithoutRelation())), List.of()),
                resultWithSections(List.of(), List.of(), List.of(), List.of(), List.of(),
                        List.of(new StoryContextAnalysisResult.ConstraintFinding(
                                "Constraint", "Description", "POLICY", groundingWithoutRelation())))
        );

        for (StoryContextAnalysisResult result : results) {
            UUID correlationId = UUID.randomUUID();
            UUID storyId = UUID.randomUUID();
            when(aiTaskRepository.findByCorrelationIdForUpdate(correlationId))
                    .thenReturn(Optional.of(callbackTask(correlationId, storyId, CANONICAL_REFERENCE, Map.of())));

            useCase.handleCallback(correlationId, completedRequest(
                    correlationId, Instant.parse("2026-09-09T10:00:00Z"), storyId, result));
        }

        verify(storyContextAnalysisRepository, times(2)).save(any());
    }

    @Test
    void handleCallbackRejectsUnauthorizedCausalClaimReference() {
        UUID storyId = UUID.randomUUID();
        UUID correlationId = UUID.randomUUID();
        AiTask task = callbackTask(correlationId, storyId, CANONICAL_REFERENCE, Map.of());
        StoryContextAnalysisResult.CausalClaim claim = new StoryContextAnalysisResult.CausalClaim(
                "ADR-043", "ExecutionConfiguration",
                StoryContextAnalysisResult.CausalClassification.EXPLICITLY_DOCUMENTED,
                StoryContextAnalysisResult.CausalEvidenceBasis.DIRECT_DOCUMENTATION,
                List.of(new EvidenceRef("not-authorized", "devlog://evidence/not-authorized",
                        EvidenceRef.CausalEvidenceRole.DIRECT_RELATIONSHIP_STATEMENT)),
                "The cited evidence directly states the relationship.");
        AiTaskResultRequest request = completedRequest(
                correlationId,
                Instant.parse("2026-09-09T10:00:00Z"),
                storyId,
                resultWithCausalClaims(claim));
        when(aiTaskRepository.findByCorrelationIdForUpdate(correlationId)).thenReturn(Optional.of(task));

        IllegalStateException error = assertThrows(
                IllegalStateException.class,
                () -> useCase.handleCallback(correlationId, request));

        assertTrue(error.getMessage().contains("Causal claim references unauthorized evidence"));
        verify(storyContextAnalysisRepository, never()).save(any());
    }

    @Test
    void causalClaimRejectsAffirmativeBasisForNotEstablished() {
        assertThrows(
                IllegalArgumentException.class,
                () -> new StoryContextAnalysisResult.CausalClaim(
                        "ADR-043", "ExecutionConfiguration",
                        StoryContextAnalysisResult.CausalClassification.NOT_ESTABLISHED,
                        StoryContextAnalysisResult.CausalEvidenceBasis.DIRECT_DOCUMENTATION,
                List.of(), "Chronology does not establish causality."));
    }

    @Test
    void causalClaimRejectsStrongSupportWithOneEvidenceReference() {
        assertThrows(
                IllegalArgumentException.class,
                () -> new StoryContextAnalysisResult.CausalClaim(
                        "Story-0039", "Account",
                        StoryContextAnalysisResult.CausalClassification.STRONGLY_SUPPORTED,
                        StoryContextAnalysisResult.CausalEvidenceBasis.MATERIAL_CORROBORATION,
                        List.of(new EvidenceRef(CANONICAL_REFERENCE, "devlog://evidence/canonical",
                                EvidenceRef.CausalEvidenceRole.MATERIAL_RELATIONSHIP_SUPPORT)),
                        "One item is insufficient for strong support."));
    }

    private Project project(UUID projectId) {
        return Project.builder()
                .id(projectId)
                .name("DevLog AI")
                .slug(PROJECT_SLUG)
                .status(ProjectStatus.ACTIVE)
                .build();
    }

    private EngineeringStory story(UUID storyId, Project project) {
        return EngineeringStory.builder()
                .id(storyId)
                .project(project)
                .storyNumber(116)
                .title("Wire validated knowledge into SCA")
                .status(StoryStatus.COMPLETED)
                .storyPath("docs/stories/0116-wire-validated-knowledge-into-sca/story.md")
                .createdAt(Instant.parse("2026-09-08T10:00:00Z"))
                .build();
    }

    @Test
    void restGuidanceUsesSharedFieldsWhenBuildingPythonPromptContract() {
        var guidance = Map.<String, Object>of(
                "focus", "repository relationships",
                "audience", "maintainers",
                "levelOfDetail", "deep",
                "writingStyle", "concise",
                "outputContext", "implementation review",
                "priorities", List.of("trust", "digests"));

        var mapped = com.hopeful117.devlogai.intent.model.UserGuidance.from(guidance);

        assertEquals("repository relationships", mapped.focus());
        assertEquals("maintainers", mapped.audience());
        assertEquals("deep", mapped.levelOfDetail());
        assertEquals("concise", mapped.writingStyle());
        assertEquals("implementation review", mapped.outputContext());
        assertEquals(List.of("trust", "digests"), mapped.priorities());
    }

    @Test
    void causalClaimRejectsAffirmativeClassificationWithNonCausalContext() {
        assertThrows(
                IllegalArgumentException.class,
                () -> new StoryContextAnalysisResult.CausalClaim(
                        "ADR-043", "ExecutionConfiguration",
                        StoryContextAnalysisResult.CausalClassification.EXPLICITLY_DOCUMENTED,
                        StoryContextAnalysisResult.CausalEvidenceBasis.DIRECT_DOCUMENTATION,
                        List.of(
                                new EvidenceRef("direct", "devlog://evidence/direct",
                                        EvidenceRef.CausalEvidenceRole.DIRECT_RELATIONSHIP_STATEMENT),
                                new EvidenceRef("chronology", "devlog://evidence/chronology",
                                        EvidenceRef.CausalEvidenceRole.NON_CAUSAL_CONTEXT)),
                        "The evidence does not establish the relationship."));
    }

    @Test
    void handleCallbackRejectsEmptyCausalClaimsWhenCausalAnswerIsRequired() {
        UUID storyId = UUID.randomUUID();
        UUID correlationId = UUID.randomUUID();
        AiTask task = callbackTask(correlationId, storyId, CANONICAL_REFERENCE, Map.of(), true);
        when(aiTaskRepository.findByCorrelationIdForUpdate(correlationId)).thenReturn(Optional.of(task));

        IllegalStateException error = assertThrows(
                IllegalStateException.class,
                () -> useCase.handleCallback(
                        correlationId,
                        completedRequest(correlationId, Instant.parse("2026-09-09T10:00:00Z"), storyId, groundedResult(CANONICAL_REFERENCE))));

        assertTrue(error.getMessage().contains("causalClaims must not be empty"));
        verify(storyContextAnalysisRepository, never()).save(any());
    }

    @Test
    void canonicalRevisionRejectsUnresolvableSentinelsFailClosed() {
        for (String revision : List.of("UNKNOWN", "UNSPECIFIED")) {
            CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                    engineeringContext(), repositoryContext(), CONTEXT_DIGEST, "engineering-context-v2",
                    new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of(CANONICAL_REFERENCE), null),
                    Map.of("sourceRevision", Map.of("kind", "PROJECT_REVISION",
                            "project", PROJECT_SLUG, "revision", revision)),
                    Map.of("candidateCount", 1, "selectedCount", 1, "discardedCount", 0,
                            "usedTokens", 1, "budget", 10), Map.of(), List.of());
            IllegalArgumentException error = assertThrows(IllegalArgumentException.class,
                     () -> StoryContextAgentProjectionV1.canonicalRevision(canonical));
            assertTrue(error.getMessage().contains("not resolvable"));
            assertEquals("UNKNOWN", StoryContextAgentProjectionV1.canonicalRevisionOrUnknown(canonical));
        }
    }

    @Test
    void canonicalRevisionAcceptsRepositoryRevisionFromCanonicalFreshnessSummary() {
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                engineeringContext(), repositoryContext(), CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of(CANONICAL_REFERENCE), null),
                Map.of("summary", new ProjectFreshnessSummary(
                        ProjectFreshnessSummary.PROJECTION_VERSION, UUID.randomUUID(), List.of(
                                new ProjectFreshnessResponse("v1", UUID.randomUUID(), UUID.randomUUID(),
                                        new ProjectFreshnessResponse.Source(UUID.randomUUID(), "GitHub", "main",
                                                "origin/main", PROJECT_REVISION, PROJECT_REVISION),
                                        null, null, null, null, null)), 0, false)),
                Map.of("candidateCount", 1, "selectedCount", 1, "discardedCount", 0,
                        "usedTokens", 1, "budget", 10), Map.of(), List.of());

        assertEquals(PROJECT_REVISION, StoryContextAgentProjectionV1.canonicalRevision(canonical));
    }

    @Test
    void canonicalRevisionUsesEvidenceSnapshotWhenFreshnessCheckpointIsOlder() {
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                engineeringContext(), repositoryContext(), CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of(CANONICAL_REFERENCE), null),
                Map.of("sourceRevision", Map.of("kind", "PROJECT_REVISION",
                        "project", PROJECT_SLUG, "revision", "newer-live-revision")),
                Map.of("candidateCount", 1, "selectedCount", 1, "discardedCount", 0,
                        "usedTokens", 1, "budget", 10), Map.of(), List.of());

        assertEquals(PROJECT_REVISION, StoryContextAgentProjectionV1.canonicalRevision(canonical));
    }

    @Test
    void aMissingRequestedFileWarningReachesTheModelProjection() {  // Story 0325 D2
        String warning = "REQUESTED_FILE_NOT_FOUND:docs/absent.md";
        RepositoryContext base = repositoryContext();
        RepositoryContext withWarning = new RepositoryContext(
                base.contextVersion(), base.profile(), base.activeProfileKeys(), base.contextPlanVersion(),
                base.contextIntelligenceExplanations(), base.evidence(), base.selectedByLayer(),
                base.diagnostics(), base.budget(), base.usedTokens(), base.candidateCount(),
                base.discardedCount(), base.truncated(), base.selectionDecisions(), List.of(warning),
                base.contextDigest(), base.candidates(), base.revisionScope());
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                engineeringContext(), withWarning, CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of("docs/absent.md"), null),
                Map.of(),
                Map.of("candidateCount", 0, "selectedCount", 0, "discardedCount", 0,
                        "usedTokens", base.usedTokens(), "budget", base.budget().maximumTokens()),
                Map.of(), List.of());

        Map<String, Object> projection = StoryContextAgentProjectionV1.build(
                canonical, PROJECT_SLUG, null, INTENT_ID, List.of("docs/absent.md"), null, new ObjectMapper());

        Map<?, ?> accounting = (Map<?, ?>) projection.get("accounting");
        assertEquals(List.of(Map.of("code", "CONTEXT_WARNING", "message", warning)), accounting.get("warnings"));
    }

    @Test
    void pinnedScopeWinsOverFreshnessForRevisionlessSelectedEvidenceAfterTruncatedDocumentCandidate() {
        String pinnedRevision = "d5a12ce57b6f4dfbb3b65d888dffc2f5c60d1cf8";
        String freshnessRevision = "4e0391d71861193e6f6e5ba312b1e8070bdbe060";
        UUID sourceId = UUID.fromString("00000000-0000-0000-0000-000000000002");
        RepositoryContext base = repositoryContext();
        RepositoryEvidence selectedRevisionlessEvidence = new RepositoryEvidence(
                RepositoryContextLayer.ROADMAP, "ENGINEERING_STORY",
                "story:00000000-0000-0000-0000-000000000257",
                "Revision-pinned evidence range resolution",
                Instant.parse("2026-11-28T00:00:00Z"), EvidenceScore.unscored(),
                List.of(), new RepositoryEvidence.EvidenceProvenance(
                        "CORE_KNOWLEDGE", "story:00000000-0000-0000-0000-000000000257",
                        "docs/stories/0257-revision-pinned-evidence-range-resolution/story.md",
                        "00000000-0000-0000-0000-000000000257"),
                Map.of("collectorId", "project-knowledge"), 20, List.of());
        String admittedDocumentReference = "document:" + sourceId + ":"
                + "docs/stories/0257-revision-pinned-evidence-range-resolution/story.md@" + pinnedRevision;
        RepositoryContext scopedWithRevisionlessEvidence = new RepositoryContext(
                base.contextVersion(), base.profile(), base.activeProfileKeys(), base.contextPlanVersion(),
                base.contextIntelligenceExplanations(), List.of(selectedRevisionlessEvidence),
                Map.of(RepositoryContextLayer.ROADMAP, 1), base.diagnostics(), base.budget(),
                base.usedTokens(), 2, 1, true, List.of(), List.of("CONTENT_ENRICHMENT_TRUNCATED"),
                base.contextDigest(), List.of(new RepositoryContext.CandidateMetadata(
                        admittedDocumentReference, "STORY_DOCUMENT",
                        "docs/stories/0257-revision-pinned-evidence-range-resolution/story.md",
                        100, "REPOSITORY", List.of())),
                        new RepositoryRevisionScope(UUID.randomUUID(), sourceId, pinnedRevision,
                                java.nio.file.Path.of("/workspace"), RepositoryRevisionScope.SOURCE_REQUESTED));
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                engineeringContext(), scopedWithRevisionlessEvidence, CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of(), null),
                Map.of("summary", new ProjectFreshnessSummary(
                        ProjectFreshnessSummary.PROJECTION_VERSION, UUID.randomUUID(), List.of(
                                new ProjectFreshnessResponse("v1", UUID.randomUUID(), UUID.randomUUID(),
                                        new ProjectFreshnessResponse.Source(UUID.randomUUID(), "GitHub", "main",
                                                "origin/main", freshnessRevision, freshnessRevision),
                                        null, ProjectFreshnessStatus.PARTIALLY_FRESH, null,
                                        new ProjectFreshnessResponse.Baseline(UUID.randomUUID(),
                                                Instant.parse("2026-11-28T22:53:25.674855Z"), pinnedRevision),
                                        null)), 0, false)),
                Map.of("candidateCount", 2, "selectedCount", 1, "discardedCount", 1,
                        "usedTokens", base.usedTokens(), "budget", base.budget().maximumTokens()),
                Map.of(), List.of());

        Map<String, Object> projection = StoryContextAgentProjectionV1.build(
                canonical, PROJECT_SLUG, null, INTENT_ID, List.of(), null, new ObjectMapper());

        assertEquals(pinnedRevision, projection.get("executionScope") instanceof Map<?, ?> scope
                ? scope.get("resolvedRevision") : null);
        assertEquals(pinnedRevision, StoryContextAgentProjectionV1.canonicalRevision(canonical));
        assertEquals(1, scopedWithRevisionlessEvidence.evidence().size());
        assertEquals("CONTENT_ENRICHMENT_TRUNCATED", scopedWithRevisionlessEvidence.warnings().getFirst());
        assertEquals(admittedDocumentReference, scopedWithRevisionlessEvidence.candidates().getFirst().reference());
        Map<?, ?> freshness = (Map<?, ?>) projection.get("freshness");
        assertEquals("MISMATCH", freshness.get("revisionConsistency"));
        assertEquals(Map.of("evidenceRevision", pinnedRevision,
                        "freshnessRevision", freshnessRevision), freshness.get("revisionMismatch"));
        Map<?, ?> checkedSource = (Map<?, ?>) ((List<?>) freshness.get("checkedSources")).getFirst();
        Map<?, ?> source = (Map<?, ?>) checkedSource.get("source");
        Map<?, ?> baseline = (Map<?, ?>) checkedSource.get("baseline");
        assertEquals("origin/main", source.get("requestedRevision"));
        assertEquals(freshnessRevision, source.get("currentRevision"));
        assertEquals(freshnessRevision, source.get("ingestedRevision"));
        assertEquals(pinnedRevision, baseline.get("analyzedRevision"));
    }

    @Test
    void pinnedScopeDoesNotOverrideAnIncompatibleRevisionInEvidenceReference() {
        String pinnedRevision = "d5a12ce57b6f4dfbb3b65d888dffc2f5c60d1cf8";
        String evidenceRevision = "4e0391d71861193e6f6e5ba312b1e8070bdbe060";
        UUID sourceId = UUID.fromString("00000000-0000-0000-0000-000000000002");
        RepositoryContext base = repositoryContext();
        RepositoryEvidence incompatibleDocument = base.evidence().getFirst()
                .withContent(new RepositoryEvidenceContent(
                        RepositoryEvidenceContent.Status.TRUNCATED, "partial document",
                        "CONTENT_ENRICHMENT_TRUNCATED", null, null, null))
                .withExtractionMetadata(Map.of("collectorId", "document-body"));
        String incompatibleReference = "document:" + sourceId + ":"
                + "docs/stories/0257-revision-pinned-evidence-range-resolution/story.md@" + evidenceRevision;
        incompatibleDocument = new RepositoryEvidence(
                incompatibleDocument.layer(), incompatibleDocument.kind(), incompatibleReference,
                incompatibleDocument.summary(), incompatibleDocument.occurredAt(), incompatibleDocument.score(),
                incompatibleDocument.relatedReferences(), new RepositoryEvidence.EvidenceProvenance(
                        "REPOSITORY", sourceId.toString(),
                        "docs/stories/0257-revision-pinned-evidence-range-resolution/story.md",
                        "revision-mismatch-fixture"),
                incompatibleDocument.extractionMetadata(), incompatibleDocument.estimatedTokens(),
                incompatibleDocument.rankingReasons(), incompatibleDocument.content(), incompatibleDocument.symbols());
        RepositoryContext scoped = new RepositoryContext(
                base.contextVersion(), base.profile(), base.activeProfileKeys(), base.contextPlanVersion(),
                base.contextIntelligenceExplanations(), List.of(incompatibleDocument), base.selectedByLayer(),
                base.diagnostics(), base.budget(), base.usedTokens(), 1, 0, false, List.of(),
                List.of("CONTENT_ENRICHMENT_TRUNCATED"), base.contextDigest(), List.of(),
                new RepositoryRevisionScope(UUID.randomUUID(), sourceId, pinnedRevision,
                        java.nio.file.Path.of("/workspace"), RepositoryRevisionScope.SOURCE_REQUESTED));
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                engineeringContext(), scoped, CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of(), null),
                Map.of("sourceRevision", Map.of("kind", "PROJECT_REVISION",
                        "project", PROJECT_SLUG, "revision", evidenceRevision)),
                Map.of("candidateCount", 1, "selectedCount", 1, "discardedCount", 0,
                        "usedTokens", 1, "budget", 10), Map.of(), List.of());

        assertThrows(IllegalArgumentException.class,
                () -> StoryContextAgentProjectionV1.build(
                        canonical, PROJECT_SLUG, null, INTENT_ID, List.of(), null, new ObjectMapper()));
    }

    @Test
    void projectionMarksEvidenceAndFreshnessRevisionMismatch() {
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                engineeringContext(), repositoryContext(), CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of(CANONICAL_REFERENCE), null),
                Map.of("summary", Map.of("status", "STALE", "repositoryRevision", "freshness-revision")),
                Map.of("candidateCount", 1, "selectedCount", 1, "discardedCount", 0,
                        "usedTokens", 1, "budget", 10), Map.of(), List.of());

        Map<String, Object> projection = StoryContextAgentProjectionV1.build(
                canonical, PROJECT_SLUG, null, INTENT_ID, List.of(CANONICAL_REFERENCE), null,
                new ObjectMapper());

        Map<?, ?> freshness = (Map<?, ?>) projection.get("freshness");
        assertEquals("MISMATCH", freshness.get("revisionConsistency"));
        assertEquals(Map.of("evidenceRevision", PROJECT_REVISION,
                        "freshnessRevision", "freshness-revision"), freshness.get("revisionMismatch"));
    }

    @Test
    void passageProjectionUsesV3AndPreservesTypedRangeAuthorizedReferenceAndTrust() {
        RepositoryContext base = repositoryContext();
        RepositoryEvidence baseEvidence = base.evidence().getFirst();
        RepositoryEvidence.EvidenceProvenance passageProvenance =
                new RepositoryEvidence.EvidenceProvenance("REPOSITORY",
                        "00000000-0000-0000-0000-000000000001",
                        "docs/stories/0119/story.md", PROVENANCE_IDENTIFIER);
        RepositoryEvidence original = new RepositoryEvidence(baseEvidence.layer(),
                "STORY_DOCUMENT", baseEvidence.reference(), baseEvidence.summary(),
                baseEvidence.occurredAt(), baseEvidence.score(),
                baseEvidence.relatedReferences(), passageProvenance,
                baseEvidence.extractionMetadata(), baseEvidence.estimatedTokens(),
                baseEvidence.rankingReasons(), baseEvidence.content(), baseEvidence.symbols());
        RepositoryEvidenceContent content = original.content();
        RepositoryEvidenceContent.PassageRange passage =
                new RepositoryEvidenceContent.PassageRange(12, 17,
                        PROJECT_REVISION, "PASSAGE_ADMITTED", null,
                        List.of("PASSAGE_LOCALIZED", "PASSAGE_ADMITTED"));
        RepositoryEvidence evidence = original.withContent(new RepositoryEvidenceContent(
                content.status(), "Exact source lines 12 through 17", content.reason(),
                content.policyId(), content.policyVersion(), PROJECT_REVISION,
                content.allocationPolicyId(), content.allocationPolicyVersion(),
                content.allocationRank(), content.allocationReasons(), passage));
        EngineeringContext baseProjection = engineeringContext();
        EngineeringEvidence sectionEvidence = new EngineeringEvidence(
                original.kind(), "PROJECT_DOCUMENTATION", original.summary(),
                "REPOSITORY", original.provenance().originatingFile(),
                original.provenance().identifier(), original.reference(), 100,
                "selected", Instant.EPOCH, List.of(), Map.of(),
                new EngineeringEvidenceContent("COMPLETE",
                        "Full generic document body", null, PROJECT_REVISION),
                null, "devlog://evidence/canonical", TrustTier.HUMAN_AUTHORED);
        EngineeringContext projectionContext = new EngineeringContext(
                baseProjection.project(), INTENT_ID, List.of(sectionEvidence),
                baseProjection.metadata(), List.of(new ContextSection("human_context",
                TrustTier.HUMAN_AUTHORED, List.of(sectionEvidence), "test")), null);
        RepositoryContext context = new RepositoryContext(
                base.contextVersion(), base.profile(), base.activeProfileKeys(),
                base.contextPlanVersion(), base.contextIntelligenceExplanations(),
                List.of(evidence), base.selectedByLayer(), base.diagnostics(),
                base.budget(), base.usedTokens(), base.candidateCount(),
                base.discardedCount(), base.truncated(), base.selectionDecisions(),
                base.warnings(), base.contextDigest(), base.candidates());
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                projectionContext, context, CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of(), null),
                Map.of("sourceRevision", Map.of("kind", "PROJECT_REVISION",
                        "project", PROJECT_SLUG, "revision", PROJECT_REVISION)),
                Map.of("candidateCount", 1, "selectedCount", 1, "discardedCount", 0,
                        "usedTokens", 100, "budget", 10000),
                Map.of(DOCUMENT_REFERENCE, "HUMAN_AUTHORED"),
                List.of(new EvidenceRef(DOCUMENT_REFERENCE, "devlog://evidence/canonical")));

        Map<String, Object> projection = StoryContextAgentProjectionV1.build(
                canonical, PROJECT_SLUG, null, INTENT_ID, List.of(), null,
                "Locate this evidence", new ObjectMapper());

        assertEquals(StoryContextAgentProjectionV1.V3_CONTRACT_VERSION,
                projection.get("contractVersion"));
        Map<?, ?> projectedContext = (Map<?, ?>) projection.get("context");
        Map<?, ?> projectedEvidence = (Map<?, ?>) ((List<?>) projectedContext
                .get("repositoryEvidence")).getFirst();
        Map<?, ?> projectedContent = (Map<?, ?>) projectedEvidence.get("content");
        Map<?, ?> projectedPassage = (Map<?, ?>) projectedContent.get("passage");
        assertEquals("Exact source lines 12 through 17", projectedContent.get("text"));
        assertTrue(new ObjectMapper().writeValueAsString(projection)
                .contains("Exact source lines 12 through 17"));
        Map<?, ?> projectedRootContext = (Map<?, ?>) projection.get("context");
        Map<?, ?> projectedSection = (Map<?, ?>) ((List<?>)
                projectedRootContext.get("sections")).getFirst();
        Map<?, ?> projectedSectionEvidence = (Map<?, ?>) ((List<?>) projectedSection
                .get("evidence")).getFirst();
        assertFalse(((Map<?, ?>) projectedSectionEvidence.get("content")).containsKey("text"));
        assertEquals(12, projectedPassage.get("startLine"));
        assertEquals(17, projectedPassage.get("endLine"));
        assertEquals("PASSAGE_PROJECTED", projectedPassage.get("state"));
        assertEquals(List.of("PASSAGE_LOCALIZED", "PASSAGE_ADMITTED",
                "PASSAGE_PROJECTED"), projectedPassage.get("stages"));
        Map<?, ?> typedGrounding = (Map<?, ?>) ((List<?>) ((Map<?, ?>)
                projection.get("groundingCandidates")).get("repositoryEvidence")).getFirst();
        assertEquals(DOCUMENT_REFERENCE,
                ((Map<?, ?>) typedGrounding.get("reference")).get("ref"));
        assertEquals("HUMAN_AUTHORED", typedGrounding.get("trust"));

        ContextRequestEcho outOfScopeEcho = new ContextRequestEcho(
                PROJECT_SLUG, INTENT_ID, List.of("docs/unrelated.md"), null);
        CanonicalEngineeringContext outOfScope = new CanonicalEngineeringContext(
                projectionContext, context, CONTEXT_DIGEST, "engineering-context-v2",
                outOfScopeEcho,
                Map.of("sourceRevision", Map.of("kind", "PROJECT_REVISION",
                        "project", PROJECT_SLUG, "revision", PROJECT_REVISION)),
                Map.of("candidateCount", 1, "selectedCount", 1, "discardedCount", 0,
                        "usedTokens", 100, "budget", 10000),
                RepositoryContextDiagnostics.empty(), Map.of(),
                Map.of(DOCUMENT_REFERENCE, evidence.provenance()),
                Map.of(DOCUMENT_REFERENCE, "HUMAN_AUTHORED"),
                List.of(new EvidenceRef(DOCUMENT_REFERENCE, "devlog://evidence/canonical")));
        Map<String, Object> outOfScopeProjection = StoryContextAgentProjectionV1.build(
                outOfScope, PROJECT_SLUG, null, INTENT_ID, List.of("docs/unrelated.md"),
                null, "Locate this evidence", new ObjectMapper());
        Map<?, ?> outOfScopeProjectedEvidence = (Map<?, ?>) ((List<?>) ((Map<?, ?>)
                outOfScopeProjection.get("context")).get("repositoryEvidence")).getFirst();
        Map<?, ?> outOfScopeContent = (Map<?, ?>) outOfScopeProjectedEvidence.get("content");
        assertNull(outOfScopeContent.get("text"),
                "passage text from outside the request file scope must not be projected");
        assertFalse(outOfScopeContent.containsKey("passage"));

        RepositoryEvidence mismatchedPathEvidence = new RepositoryEvidence(
                evidence.layer(), evidence.kind(), evidence.reference(), evidence.summary(),
                evidence.occurredAt(), evidence.score(), evidence.relatedReferences(),
                new RepositoryEvidence.EvidenceProvenance("REPOSITORY",
                        evidence.provenance().repositoryLocation(), "docs/unrelated.md",
                        evidence.provenance().identifier()),
                evidence.extractionMetadata(), evidence.estimatedTokens(),
                evidence.rankingReasons(), evidence.content(), evidence.symbols());
        RepositoryContext mismatchedPathContext = new RepositoryContext(
                context.contextVersion(), context.profile(), context.activeProfileKeys(),
                context.contextPlanVersion(), context.contextIntelligenceExplanations(),
                List.of(mismatchedPathEvidence), context.selectedByLayer(), context.diagnostics(),
                context.budget(), context.usedTokens(), context.candidateCount(),
                context.discardedCount(), context.truncated(), context.selectionDecisions(),
                context.warnings(), context.contextDigest(), context.candidates());
        CanonicalEngineeringContext mismatchedPath = new CanonicalEngineeringContext(
                projectionContext, mismatchedPathContext, CONTEXT_DIGEST,
                "engineering-context-v2", outOfScopeEcho,
                Map.of("sourceRevision", Map.of("kind", "PROJECT_REVISION",
                        "project", PROJECT_SLUG, "revision", PROJECT_REVISION)),
                Map.of("candidateCount", 1, "selectedCount", 1, "discardedCount", 0,
                        "usedTokens", 100, "budget", 10000),
                RepositoryContextDiagnostics.empty(), Map.of(),
                Map.of(DOCUMENT_REFERENCE, mismatchedPathEvidence.provenance()),
                Map.of(DOCUMENT_REFERENCE, "HUMAN_AUTHORED"),
                List.of(new EvidenceRef(DOCUMENT_REFERENCE, "devlog://evidence/canonical")));
        Map<String, Object> mismatchedPathProjection = StoryContextAgentProjectionV1.build(
                mismatchedPath, PROJECT_SLUG, null, INTENT_ID, List.of("docs/unrelated.md"),
                null, "Locate this evidence", new ObjectMapper());
        Map<?, ?> mismatchedPathProjectedEvidence = (Map<?, ?>) ((List<?>) ((Map<?, ?>)
                mismatchedPathProjection.get("context")).get("repositoryEvidence")).getFirst();
        Map<?, ?> mismatchedPathContent = (Map<?, ?>) mismatchedPathProjectedEvidence.get("content");
        assertNull(mismatchedPathContent.get("text"),
                "passage path must agree with the canonical evidence reference");
        assertFalse(mismatchedPathContent.containsKey("passage"));
    }

    @Test
    void passageNotInCoreAllowListIsRemovedBeforeProjection() {
        RepositoryContext base = repositoryContext();
        RepositoryEvidence original = base.evidence().getFirst();
        RepositoryEvidence evidence = original.withContent(new RepositoryEvidenceContent(
                RepositoryEvidenceContent.Status.COMPLETE, "secret passage", null,
                null, null, PROJECT_REVISION, null, null, null, List.of(),
                new RepositoryEvidenceContent.PassageRange(1, 1, PROJECT_REVISION,
                        "PASSAGE_ADMITTED", null,
                        List.of("PASSAGE_LOCALIZED", "PASSAGE_ADMITTED"))));
        RepositoryContext context = new RepositoryContext(
                base.contextVersion(), base.profile(), base.activeProfileKeys(),
                base.contextPlanVersion(), base.contextIntelligenceExplanations(),
                List.of(evidence), base.selectedByLayer(), base.diagnostics(),
                base.budget(), base.usedTokens(), base.candidateCount(),
                base.discardedCount(), base.truncated(), base.selectionDecisions(),
                base.warnings(), base.contextDigest(), base.candidates());
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                engineeringContext(), context, CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of(), null),
                Map.of("sourceRevision", Map.of("kind", "PROJECT_REVISION",
                        "project", PROJECT_SLUG, "revision", PROJECT_REVISION)),
                Map.of("candidateCount", 1, "selectedCount", 1,
                        "discardedCount", 0, "usedTokens", 1, "budget", 10000),
                Map.of(), List.of());

        Map<String, Object> projection = StoryContextAgentProjectionV1.build(
                canonical, PROJECT_SLUG, null, INTENT_ID, List.of(), null,
                "Find the passage", new ObjectMapper());
        Map<?, ?> projectedEvidence = (Map<?, ?>) ((List<?>) ((Map<?, ?>)
                projection.get("context")).get("repositoryEvidence")).getFirst();

        assertEquals(StoryContextAgentProjectionV1.V2_CONTRACT_VERSION,
                projection.get("contractVersion"));
        assertNull(((Map<?, ?>) projectedEvidence.get("content")).get("text"));
        assertFalse(((Map<?, ?>) projectedEvidence.get("content")).containsKey("passage"));
    }

    @Test
    void projectionExposesCoreAggregatedFreshnessInsteadOfUnknown() {
        ProjectFreshnessSummary summary = new ProjectFreshnessSummary(
                ProjectFreshnessSummary.PROJECTION_VERSION, UUID.randomUUID(), List.of(
                        new ProjectFreshnessResponse("v1", UUID.randomUUID(), UUID.randomUUID(),
                                new ProjectFreshnessResponse.Source(UUID.randomUUID(), "GitHub", "main",
                                        "origin/main", PROJECT_REVISION, PROJECT_REVISION),
                                null, ProjectFreshnessStatus.PARTIALLY_FRESH,
                                ProjectRefreshGuidance.REFRESH_RECOMMENDED, null, null,
                                List.of(com.hopeful117.devlogai.projectfreshness.FreshnessDelay.ANALYSIS))), 0, false);
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                engineeringContext(), repositoryContext(), CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of(CANONICAL_REFERENCE), null),
                Map.of("summary", summary),
                Map.of("candidateCount", 1, "selectedCount", 1, "discardedCount", 0,
                        "usedTokens", 1, "budget", 10), Map.of(), List.of());

        Map<String, Object> projection = StoryContextAgentProjectionV1.build(
                canonical, PROJECT_SLUG, null, INTENT_ID, List.of(CANONICAL_REFERENCE), null,
                new ObjectMapper());

        Map<?, ?> freshness = (Map<?, ?>) projection.get("freshness");
        assertEquals("PARTIALLY_FRESH", freshness.get("status"));
        assertEquals("STALE", freshness.get("state"));
        assertEquals(List.of("ANALYSIS"), freshness.get("behind"));
        assertFalse(freshness.containsKey("guidance"));
        assertEquals("CONSISTENT", freshness.get("revisionConsistency"));
    }

    @Test
    void projectionKeepsUnknownWhenCoreCannotClassifyFreshness() {
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                engineeringContext(), repositoryContext(), CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of(CANONICAL_REFERENCE), null),
                Map.of("summary", new ProjectFreshnessSummary(
                        ProjectFreshnessSummary.PROJECTION_VERSION, UUID.randomUUID(), List.of(), 1, false)),
                Map.of("candidateCount", 1, "selectedCount", 1, "discardedCount", 0,
                        "usedTokens", 1, "budget", 10), Map.of(), List.of());

        Map<String, Object> projection = StoryContextAgentProjectionV1.build(
                canonical, PROJECT_SLUG, null, INTENT_ID, List.of(CANONICAL_REFERENCE), null,
                new ObjectMapper());

        Map<?, ?> freshness = (Map<?, ?>) projection.get("freshness");
        assertEquals("UNKNOWN", freshness.get("status"));
        assertEquals("UNKNOWN", freshness.get("state"));
    }

    @Test
    void projectionStateUsesTheContractVocabulary() {
        assertEquals("FRESH", StoryContextAgentProjectionV1.contractState("CURRENT"));
        assertEquals("STALE", StoryContextAgentProjectionV1.contractState("PARTIALLY_FRESH"));
        assertEquals("STALE", StoryContextAgentProjectionV1.contractState("STALE"));
        assertEquals("NOT_ESTABLISHED", StoryContextAgentProjectionV1.contractState("NO_BASELINE"));
        assertEquals("UNKNOWN", StoryContextAgentProjectionV1.contractState("UNKNOWN"));
    }

    @Test
    void projectionRejectsScopeAndEvidenceRevisionMismatch() {
        RepositoryContext base = repositoryContext();
        RepositoryContext scoped = new RepositoryContext(
                base.contextVersion(), base.profile(), base.activeProfileKeys(), base.contextPlanVersion(),
                base.contextIntelligenceExplanations(), base.evidence(), base.selectedByLayer(),
                base.diagnostics(), base.budget(), base.usedTokens(), base.candidateCount(),
                base.discardedCount(), base.truncated(), base.selectionDecisions(), base.warnings(),
                base.contextDigest(), base.candidates(), new RepositoryRevisionScope(
                        UUID.randomUUID(), UUID.randomUUID(), "different-revision",
                        java.nio.file.Path.of("/workspace"), "STORY_TARGET_COMMIT"));
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                engineeringContext(), scoped, CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of(CANONICAL_REFERENCE), null),
                Map.of("sourceRevision", Map.of("kind", "PROJECT_REVISION",
                        "project", PROJECT_SLUG, "revision", PROJECT_REVISION)),
                Map.of("candidateCount", 1, "selectedCount", 1, "discardedCount", 0,
                        "usedTokens", 1, "budget", 10), Map.of(), List.of());

        assertThrows(IllegalArgumentException.class, () -> StoryContextAgentProjectionV1.build(
                canonical, PROJECT_SLUG, null, INTENT_ID, List.of(CANONICAL_REFERENCE), null,
                new ObjectMapper()));
    }

    @Test
    void canonicalRevisionRejectsMixedEvidenceRevisions() {
        RepositoryContext base = repositoryContext();
        RepositoryEvidence first = base.evidence().getFirst();
        RepositoryEvidence second = first.withContent(new RepositoryEvidenceContent(
                RepositoryEvidenceContent.Status.COMPLETE, "Other revision", null, null, null,
                "other-revision"));
        RepositoryContext mixed = new RepositoryContext(
                base.contextVersion(), base.profile(), base.activeProfileKeys(), base.contextPlanVersion(),
                base.contextIntelligenceExplanations(), List.of(first, second), base.selectedByLayer(),
                base.diagnostics(), base.budget(), base.usedTokens(), 2, base.discardedCount(),
                base.truncated(), base.selectionDecisions(), base.warnings(), base.contextDigest());
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                engineeringContext(), mixed, CONTEXT_DIGEST, "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT_ID, List.of(CANONICAL_REFERENCE), null),
                Map.of("sourceRevision", Map.of("kind", "PROJECT_REVISION",
                        "project", PROJECT_SLUG, "revision", PROJECT_REVISION)),
                Map.of("candidateCount", 2, "selectedCount", 2, "discardedCount", 0,
                        "usedTokens", 2, "budget", 10), Map.of(), List.of());

        IllegalArgumentException error = assertThrows(IllegalArgumentException.class,
                () -> StoryContextAgentProjectionV1.canonicalRevision(canonical));

        assertTrue(error.getMessage().contains("mixed project revisions"));
    }

    private EngineeringContext engineeringContext() {
        EngineeringEvidence evidence = new EngineeringEvidence(
                "SOURCE_FILE", "CODE", "Canonical evidence", "REPOSITORY",
                "src/main/java/Canonical.java", PROVENANCE_IDENTIFIER, DOCUMENT_REFERENCE,
                100, "Story relevance", Instant.parse("2026-09-08T10:00:00Z"),
                List.of(RELATED_REFERENCE), Map.of(), null, null,
                "devlog://evidence/canonical", TrustTier.TECHNICAL_EVIDENCE);
        EngineeringContextFreshness freshness = new EngineeringContextFreshness(
                "STALE", "repository-revision", "context-revision", List.of());
        return new EngineeringContext(
                null, INTENT_ID, List.of(evidence),
                new EngineeringContextMetadata(
                        1, 1, false, 1, CONTEXT_DIGEST, List.of(), freshness),
                List.of(), null);
    }

    private RepositoryContext repositoryContext() {
        RepositoryEvidence evidence = new RepositoryEvidence(
                RepositoryContextLayer.PROJECT_DOCUMENTATION, "DOCUMENT", DOCUMENT_REFERENCE,
                "Canonical evidence", Instant.parse("2026-09-08T10:00:00Z"), EvidenceScore.unscored(),
                List.of(), new RepositoryEvidence.EvidenceProvenance(
                        "REPOSITORY", "devlog://evidence/canonical", "docs/stories/0119/story.md",
                        PROVENANCE_IDENTIFIER), Map.of(), 100, List.of(),
                new RepositoryEvidenceContent(RepositoryEvidenceContent.Status.COMPLETE,
                        "Canonical evidence", null, null, null, "repository-revision"));
        return new RepositoryContext(
                "engineering-context-v2", ContextProfile.ENGINEERING_STORY, List.of(), "v1", List.of(),
                List.of(evidence), Map.of(), RepositoryContextDiagnostics.empty(), new RepositoryContext.ContextBudget(50, 200, 10, 10000),
                100, 1, 0, false, List.of(), List.of(), "repository-context-digest");
    }

    private IntentDefinition intent() {
        return new IntentDefinition(
                INTENT_ID, "v1", "Analyze Story context", List.of(), List.of(),
                Map.of("type", "object"), "story-context-analysis-prompt-v1");
    }

    private AiTask callbackTask(
            UUID correlationId,
            UUID storyId,
            String allowedReference,
            Map<String, Object> freshness
    ) {
        return callbackTask(correlationId, storyId, allowedReference, freshness, false);
    }

    private AiTask callbackTask(
            UUID correlationId,
            UUID storyId,
            String allowedReference,
            Map<String, Object> freshness,
            boolean causalAnswerRequired
    ) {
        Map<String, Object> groundingContract = new LinkedHashMap<>();
        Map<String, Object> evidenceProvenance = Map.of(
                "source", "REPOSITORY",
                "locator", "devlog://evidence/canonical",
                "path", "docs/stories/0119/story.md",
                "identifier", PROVENANCE_IDENTIFIER);
        Map<String, Object> typedReference = new LinkedHashMap<>();
        typedReference.put("type", "REPOSITORY_EVIDENCE");
        typedReference.put("ref", allowedReference);
        typedReference.put("coreReference", allowedReference);
        typedReference.put("taskReference", allowedReference);
        typedReference.put("scope", "PROJECT_REVISION");
        typedReference.put("project", PROJECT_SLUG);
        typedReference.put("revision", PROJECT_REVISION);
        typedReference.put("provenance", evidenceProvenance);
        typedReference.put("trust", "TECHNICAL_EVIDENCE");
        groundingContract.put("allowedGroundingReferences", List.of(typedReference));
        groundingContract.put("groundingContractVersion", "story-context-grounding/v1");
        groundingContract.put("causalAnswerRequired", causalAnswerRequired);
        Map<String, Object> snapshot = new LinkedHashMap<>();
        snapshot.put("storyId", storyId.toString());
        snapshot.put("scope", Map.of(
                "projectSlug", PROJECT_SLUG,
                "storyId", storyId.toString(),
                "intent", INTENT_ID,
                "files", List.of(CANONICAL_REFERENCE)));
        snapshot.put("groundingContract", groundingContract);
        snapshot.put("contextFreshness", freshness);
        snapshot.put("projectionVersion", "sca/v1");
        snapshot.put("freshness", CALLBACK_FRESHNESS);
        snapshot.put("groundingDigest", "d".repeat(64));
        snapshot.put("contextDigest", CONTEXT_DIGEST);
        snapshot.put("selectionDigest", null);
        snapshot.put("projectionDigest", PROJECTION_DIGEST);
        snapshot.put("projection", Map.ofEntries(
                Map.entry("contractVersion", StoryContextAgentProjectionV1.CONTRACT_VERSION),
                Map.entry("projectionVersion", StoryContextAgentProjectionV1.PROJECTION_VERSION),
                Map.entry("contextDigest", CONTEXT_DIGEST),
                Map.entry("request", snapshot.get("scope")),
                Map.entry("requestEcho", snapshot.get("scope")),
                Map.entry("scope", snapshot.get("scope")),
                Map.entry("freshness", CALLBACK_FRESHNESS),
                Map.entry("context", Map.of("project", Map.of(), "sections", List.of(),
                        "repositoryEvidence", List.of(), "relations", Map.of())),
                Map.entry("groundingCandidates", Map.of("repositoryEvidence", List.of())),
                Map.entry("accounting", Map.of("candidateCount", 1, "selectedCount", 1,
                        "discardedCount", 0, "usedTokens", 100, "budget", 10_000,
                        "truncated", false, "warnings", List.of())),
                Map.entry("policy", Map.of("compositionVersion", "engineering-context-v2",
                        "projectionVersion", StoryContextAgentProjectionV1.PROJECTION_VERSION)),
                Map.entry("projectionDigest", PROJECTION_DIGEST)));
        Map<String, Object> selectedSnapshot = new LinkedHashMap<>();
        selectedSnapshot.put("request", snapshot.get("scope"));
        selectedSnapshot.put("freshness", Map.of(
                "sourceRevision", Map.of(
                        "kind", "PROJECT_REVISION",
                        "project", PROJECT_SLUG,
                        "revision", PROJECT_REVISION),
                "state", "STALE"));
        selectedSnapshot.put("repositoryContext", Map.of("evidence", List.of(Map.of(
                "reference", allowedReference,
                "provenance", evidenceProvenance,
                "content", Map.of("status", "COMPLETE", "text", "Canonical evidence", "revision", PROJECT_REVISION)))));
        return AiTask.builder()
                .id(UUID.randomUUID())
                .correlationId(correlationId)
                .taskType(AiTaskType.STORY_CONTEXT_ANALYSIS)
                .intentId(INTENT_ID)
                .intentVersion("v1")
                .status(AiTaskStatus.SUBMITTED)
                .contextDigest(CONTEXT_DIGEST)
                .projectionDigest(PROJECTION_DIGEST)
                .selectionDigest(null)
                .selectedKnowledgeSnapshot(selectedSnapshot)
                .contextSnapshot(snapshot)
                .build();
    }

    private AiTaskResultRequest completedRequest(
            UUID correlationId,
            Instant completedAt,
            UUID storyId,
            StoryContextAnalysisResult result
    ) {
        PromptExecutionMetadata execution = new PromptExecutionMetadata(
                "story-context-analysis-prompt-v1", "mock", "deterministic-v1",
                "c".repeat(64), CONTEXT_DIGEST, null, PROJECTION_DIGEST,
                "sca/v1",
                Map.of("projectSlug", PROJECT_SLUG, "storyId", storyId.toString(),
                        "intent", INTENT_ID, "files", List.of(CANONICAL_REFERENCE)),
                CALLBACK_FRESHNESS,
                "d".repeat(64));
        return new AiTaskResultRequest(
                correlationId, "job-42", AiTaskResultStatus.COMPLETED, completedAt,
                List.of(), null, execution, null, result);
    }

    private PromptExecutionMetadata callbackPromptExecution(UUID storyId) {
        return new PromptExecutionMetadata(
                "story-context-analysis-prompt-v1", "mock", "deterministic-v1",
                "c".repeat(64), CONTEXT_DIGEST, null, PROJECTION_DIGEST,
                "sca/v1",
                Map.of("projectSlug", PROJECT_SLUG, "storyId", storyId.toString(),
                        "intent", INTENT_ID, "files", List.of(CANONICAL_REFERENCE)),
                CALLBACK_FRESHNESS,
                "d".repeat(64));
    }

    private StoryContextAnalysisResult groundedResult(String reference) {
        StoryContextAnalysisResult.GroundingMetadata grounding =
                new StoryContextAnalysisResult.GroundingMetadata(
                        List.of(new EvidenceRef(reference, "devlog://evidence/canonical")),
                        "FACTUAL_EXTRACTION", true,
                        StoryContextAnalysisResult.RelationType.EXPLICIT);
        StoryContextAnalysisResult.ArchitectureFinding finding =
                new StoryContextAnalysisResult.ArchitectureFinding(
                        "Core authority", "Java owns grounding authority", grounding);
        StoryContextAnalysisResult.Provenance provenance =
                new StoryContextAnalysisResult.Provenance(
                        CONTEXT_DIGEST, "story-context-analysis-prompt-v1", "mock",
                        "deterministic-v1", "b".repeat(64), INTENT_ID, "v1",
                        List.of(), Map.of());
        StoryContextAnalysisResult.ObjectiveUnderstanding objective =
                new StoryContextAnalysisResult.ObjectiveUnderstanding(
                        "Understand the Story", List.of(), List.of(), List.of(), grounding);
        StoryContextAnalysisResult.OutputClassification classification =
                outputClassification(List.of("objectiveUnderstanding", "architectureFindings[0]"));
        return new StoryContextAnalysisResult(
                objective,
                List.of(finding), List.of(), List.of(), List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of(), StoryContextAnalysisResult.Confidence.HIGH,
                provenance, classification);
    }

    private StoryContextAnalysisResult.GroundingMetadata groundingWithoutRelation() {
        return new StoryContextAnalysisResult.GroundingMetadata(
                List.of(new EvidenceRef(CANONICAL_REFERENCE, "devlog://evidence/canonical")),
                "FACTUAL_EXTRACTION", true, null);
    }

    private StoryContextAnalysisResult resultWithSections(
            List<StoryContextAnalysisResult.ArchitectureFinding> architecture,
            List<StoryContextAnalysisResult.DecisionFinding> decisions,
            List<StoryContextAnalysisResult.HistoricalContextItem> history,
            List<StoryContextAnalysisResult.ImpactedComponentFinding> impacted,
            List<StoryContextAnalysisResult.EvidenceFinding> evidence,
            List<StoryContextAnalysisResult.ConstraintFinding> constraints
    ) {
        StoryContextAnalysisResult base = groundedResult(CANONICAL_REFERENCE);
        java.util.List<String> classifiedReferences = new java.util.ArrayList<>();
        classifiedReferences.add("objectiveUnderstanding");
        addClassificationReferences(classifiedReferences, "architectureFindings", architecture.size());
        addClassificationReferences(classifiedReferences, "decisionFindings", decisions.size());
        addClassificationReferences(classifiedReferences, "evidenceFindings", evidence.size());
        addClassificationReferences(classifiedReferences, "historicalContext", history.size());
        addClassificationReferences(classifiedReferences, "constraintFindings", constraints.size());
        addClassificationReferences(classifiedReferences, "impactedComponentFindings", impacted.size());
        StoryContextAnalysisResult.OutputClassification outputClassification =
                outputClassification(classifiedReferences);
        return new StoryContextAnalysisResult(
                 base.objectiveUnderstanding(), architecture, decisions, evidence, history, constraints,
                 impacted, base.uncertainties(), base.missingInformation(), base.implementationQuestions(),
                 base.implementationPreparation(),
                 base.confidence(), base.provenance(), outputClassification, List.of(), null);
    }

    private StoryContextAnalysisResult.OutputClassification outputClassification(
            List<String> references) {
        return new StoryContextAnalysisResult.OutputClassification(references.stream()
                .map(reference -> new StoryContextAnalysisResult.OutputClassification.ClassificationEntry(
                        reference,
                        StoryContextAnalysisResult.OutputClassification.Classification.FACTUAL_EXTRACTION,
                        true,
                        "Directly grounded"))
                .toList());
    }

    private void addClassificationReferences(List<String> references, String field, int count) {
        for (int index = 0; index < count; index++) {
            references.add(field + "[" + index + "]");
        }
    }

    private StoryContextAnalysisResult resultWithCausalClaims(
            StoryContextAnalysisResult.CausalClaim... claims
    ) {
        StoryContextAnalysisResult base = groundedResult(CANONICAL_REFERENCE);
        return new StoryContextAnalysisResult(
                base.objectiveUnderstanding(), base.architectureFindings(), base.decisionFindings(),
                 base.evidenceFindings(), base.historicalContext(), base.constraintFindings(),
                 base.impactedComponentFindings(), base.uncertainties(), base.missingInformation(),
                 base.implementationQuestions(), base.implementationPreparation(), base.confidence(), base.provenance(),
                 base.outputClassification(), List.of(claims), null);
    }
}
