package hopefull117.devlogai_mcp.mcp_server.config;

import com.hopeful117.devlogai.DevlogAiBackendApplication;
import com.hopeful117.devlogai.ai.engine.client.AIEngineClient;
import com.hopeful117.devlogai.ai.task.repository.AiTaskRepository;
import com.hopeful117.devlogai.ai.task.service.AiTaskService;
import com.hopeful117.devlogai.analysis.entity.Analysis;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.analysis.repository.AnalysisRepository;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.authorization.ProjectMembership;
import com.hopeful117.devlogai.authorization.ProjectMembershipRepository;
import com.hopeful117.devlogai.authorization.ProjectRole;
import com.hopeful117.devlogai.decision.entity.Decision;
import com.hopeful117.devlogai.decision.repository.DecisionRepository;
import com.hopeful117.devlogai.engineeringcontext.mapper.EngineeringContextContractMapper;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.collector.ProjectKnowledgeContextCollector;
import com.hopeful117.devlogai.repositorycontext.collector.RepositoryContextCollector;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedFileContentEnricher;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedJavaSymbolEnricher;
import com.hopeful117.devlogai.repositorycontext.selection.BudgetedDiverseEvidenceSelector;
import com.hopeful117.devlogai.repositorycontext.selection.EvidenceSelector;
import com.hopeful117.devlogai.repositorysync.RepositorySyncJobExecutor;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.retrieval.service.RetrievalDocumentIndexingService;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentityResolver;
import com.hopeful117.devlogai.source.entity.GitProvider;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.story.entity.StoryStatus;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import com.hopeful117.devlogai.storycontextanalysis.usecase.StoryContextInvestigationActionService;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogProjectContextClient;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import hopefull117.devlogai_mcp.mcp_server.tool.EngineeringContextTool;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Import;
import org.springframework.context.annotation.Primary;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.context.bean.override.mockito.MockitoSpyBean;
import org.springframework.test.util.ReflectionTestUtils;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.springframework.web.client.RestClient;
import tools.jackson.databind.ObjectMapper;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicReference;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.clearInvocations;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.verify;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.when;

@SpringBootTest(classes = DevlogAiBackendApplication.class, webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = {
                "spring.main.web-application-type=servlet",
                "ai-engine.base-url=http://127.0.0.1:9",
                "ai-engine.connect-timeout=1s",
                "ai-engine.read-timeout=1s",
                "devlog.retrieval.embedding.timeout=1s",
                "devlog.retrieval.embedding.default-model=documentary-mock",
                "devlog.retrieval.embedding.space.provider=mock",
                "devlog.retrieval.embedding.space.resolved-model=documentary-mock",
                "devlog.retrieval.embedding.space.profile=default-v1",
                "devlog.service-auth.secret=story-0286-test",
                "sca.callback.secret=story-0286-test",
                "devlog.security.oidc.issuer-uri=",
                "devlog.retrieval.semantic.enabled=true",
                "devlog.retrieval.adr-semantic.enabled=true",
                "devlog.retrieval.embedding.quota.provider=integration-test",
                "devlog.retrieval.embedding.quota.scope-id=story-0286",
                "devlog.retrieval.embedding.quota.max-retry-after=24h"
        })
@Import(DocumentaryContextCoreHttpIntegrationTest.Boundaries.class)
@Testcontainers
class DocumentaryContextCoreHttpIntegrationTest {
    @TempDir static Path workspaces;
    @Container @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    @DynamicPropertySource
    static void workspaceProperty(DynamicPropertyRegistry registry) {
        registry.add("collection.workspace-root", () -> workspaces.toString());
    }

    @Autowired private ProjectRepository projects;
    @Autowired private ProjectMembershipRepository memberships;
    @Autowired private SourceRepository sources;
    @Autowired private EngineeringStoryRepository stories;
    @Autowired private DecisionRepository decisions;
    @Autowired private AiTaskRepository tasks;
    @Autowired private RetrievalIndexingQueueRepository queue;
    @Autowired private RetrievalCorpusGenerationRepository adrGenerations;
    @Autowired private VectorSpaceIdentityResolver vectorSpace;
    @Autowired private AnalysisRepository analyses;
    @Autowired private JdbcTemplate jdbc;
    @Autowired private SemanticRetrievalContextCollector semantic;
    @Autowired private UnreviewedCollector unreviewedCollector;
    @MockitoSpyBean private ProjectKnowledgeContextCollector projectKnowledgeCollector;
    @MockitoSpyBean private BudgetedDiverseEvidenceSelector evidenceSelector;
    @MockitoSpyBean private SelectedJavaSymbolEnricher symbolEnricher;
    @MockitoSpyBean private SelectedFileContentEnricher contentEnricher;
    @MockitoSpyBean private EngineeringContextContractMapper contractMapper;
    @Autowired private ObjectMapper mapper;
    @LocalServerPort private int port;
    @MockitoBean private AIEngineClient generation;
    @MockitoBean private EmbeddingClient embedding;
    @MockitoBean private AiTaskService submissions;
    @MockitoBean private StoryContextInvestigationActionService investigation;
    @MockitoBean private RepositorySyncJobExecutor ingestion;
    @MockitoBean private RetrievalDocumentIndexingService indexing;
    @MockitoBean private CorpusIndexingRunService adrIndexing;

    @Test
    void strictMcpLookupCrossesHttpAndRealCoreSelectionWithoutExecutingExternalBoundaries() throws Exception {
        var project = projects.save(Project.builder().name("Lookup fixture").slug("documentary-fixture")
                .status(ProjectStatus.ACTIVE).build());
        memberships.save(ProjectMembership.builder().principalId("0286-reviewer").project(project)
                .role(ProjectRole.PROJECT_OWNER).build());
        var source = sources.save(Source.builder().project(project).type(SourceType.GIT_REPOSITORY)
                .name("Documentary fixture repository").repositoryUrl("file:///nonexistent-story-0286-remote")
                .defaultBranch("main").provider(GitProvider.GENERIC_GIT).active(true).build());
        String revision = prepareCheckout(source.getId());
        Path checkout = workspaces.resolve(source.getId().toString());
        String baseRevision = git(checkout, "rev-parse", "HEAD~1");
        EngineeringStory canonicalStory = stories.save(EngineeringStory.builder().project(project).storyNumber(998)
                .title("Documentary evidence integrity fixture").status(StoryStatus.COMPLETED)
                .storyPath("docs/stories/0998-documentary/story.md")
                .baseCommit(baseRevision).targetCommit(revision).completedAt(Instant.EPOCH).build());
        decisions.saveAll(List.of(
                Decision.builder().project(project).title("Generic documentary evidence selection")
                        .context("Generic context competing with the requested Story and ADR evidence.")
                        .choice("Preserve generic documentary evidence").rationale("It shares the fixture vocabulary.")
                        .createdAt(Instant.EPOCH).updatedAt(Instant.EPOCH).build(),
                Decision.builder().project(project).title("Generic lifecycle evidence selection")
                        .context("A second generic candidate overlaps the status question.")
                        .choice("Keep lifecycle evidence scoped").rationale("It is a deliberately competing candidate.")
                        .createdAt(Instant.EPOCH).updatedAt(Instant.EPOCH).build()));
        adrGenerations.save(RetrievalCorpusGeneration.builder().projectId(project.getId())
                .sourceRepositoryId(source.getId()).generationId(UUID.randomUUID()).targetRevision(revision)
                .corpus(DocumentCorpus.ADR).role(RetrievalCorpusGeneration.Role.ACTIVE)
                .embeddingModel("documentary-mock").vectorSpaceId(vectorSpace.expectedKey().orElseThrow())
                .chunkerVersion(AdrMarkdownChunker.VERSION).status("COMPLETE")
                .startedAt(Instant.EPOCH).completedAt(Instant.EPOCH).build());

        var principals = mock(McpAuthenticatedPrincipalProvider.class);
        when(principals.currentPrincipal(null)).thenReturn(Optional.of(
                new McpAuthenticatedPrincipalProvider.McpPrincipal("0286-reviewer",
                        McpAuthenticatedPrincipalProvider.PrincipalKind.HUMAN, "test", "Bearer documentary", null)));
        var historical = mock(DevlogProjectContextClient.class);
        var client = new DevlogBackendClientConfiguration().devlogDocumentaryContextClient(
                "http://127.0.0.1:" + port, principals);
        var tool = new EngineeringContextTool(historical, mapper, principals, client);

        long tasksBefore = tasks.count();
        long queuedBefore = queue.count();
        clearInvocations(generation, embedding, submissions, investigation, ingestion, indexing, adrIndexing);
        String question = "Which ADR establishes cobalt documentary evidence?";
        for (boolean semanticEnabled : List.of(true, false)) {
            for (boolean adrEnabled : List.of(true, false)) {
                ReflectionTestUtils.setField(semantic, "enabled", semanticEnabled);
                ReflectionTestUtils.setField(semantic, "adrSemanticEnabled", adrEnabled);
                for (String query : List.of(question, "")) {
                    String json = tool.getDocumentaryEngineeringContext(project.getSlug(), "Inspect ADR-001 documentary evidence",
                            List.of("docs/decisions/ADR-001.md", "docs/decisions/ADR-404.md"), null, query, revision,
                            "DOCUMENTARY_STRICT", null);
                    var result = mapper.readTree(json);
                    assertThat(result.has("error")).as(json).isFalse();
                    assertThat(json.length()).isLessThanOrEqualTo(25_000);
                    assertThat(result.at("/execution/appliedMode").asText()).isEqualTo("DOCUMENTARY_STRICT");
                    assertThat(result.at("/context/project/id").asText()).isEqualTo(project.getId().toString());
                    assertThat(result.at("/requestedRevision").asText()).isEqualTo(revision);
                    assertThat(result.at("/resolvedRevision").asText()).isEqualTo(revision);
                    assertThat(result.at("/context/metadata/freshness/status").asText()).isEqualTo("NO_BASELINE");
                    assertThat(result.at("/context/metadata/warnings").toString()).contains("DOCUMENTARY_COLLECTORS_OMITTED");
                    if (!query.isEmpty()) {
                        assertThat(result.at("/context/metadata/warnings").toString())
                                .contains("DOCUMENTARY_ADR_SEMANTIC_OMITTED");
                    }
                    assertThat(result.at("/delivery/returnedCount").asInt()).isPositive();
                    assertThat(result.at("/delivery/requestedFiles").size()).isEqualTo(2);
                    assertThat(result.at("/delivery/requestedFiles/0/path").asText())
                            .isEqualTo("docs/decisions/ADR-001.md");
                    assertThat(result.at("/delivery/requestedFiles/0/outcome").asText())
                            .as(result.path("delivery").toString())
                            .isIn("REPRESENTED", "PARTIALLY_REPRESENTED");
                    assertThat(result.at("/delivery/requestedFiles/1/outcome").asText())
                            .isEqualTo("NOT_IN_CORE_PROJECTION");
                    assertThat(result.at("/context/evidence").toString()).contains("cobalt documentary evidence");
                    assertThat(result.at("/context/evidence").toString()).contains("HUMAN_AUTHORED", revision);
                    System.out.printf("Story 0286 Core HTTP: semantic=%s ADR=%s question=%s UTF-16=%d proofs=%d%n",
                            semanticEnabled, adrEnabled, !query.isEmpty(), json.length(),
                            result.at("/delivery/returnedCount").asInt());
                }
            }
        }

        assertThat(decisions.findByProjectIdOrderByCreatedAtDesc(project.getId())).hasSize(2);
        org.mockito.Mockito.clearInvocations(projectKnowledgeCollector);
        AtomicReference<List<RepositoryEvidence>> collectedKnowledge = new AtomicReference<>();
        AtomicReference<List<RepositoryEvidence>> rankedCandidates = new AtomicReference<>();
        AtomicReference<EvidenceSelector.SelectionResult> coreSelection = new AtomicReference<>();
        AtomicReference<List<RepositoryEvidence>> afterSymbols = new AtomicReference<>();
        AtomicReference<List<RepositoryEvidence>> afterContent = new AtomicReference<>();
        AtomicReference<List<RepositoryEvidence>> beforeContract = new AtomicReference<>();
        doAnswer(invocation -> {
            @SuppressWarnings("unchecked")
            List<RepositoryEvidence> collected = (List<RepositoryEvidence>) invocation.callRealMethod();
            collectedKnowledge.set(collected);
            return collected;
        }).when(projectKnowledgeCollector).collect(any(ContextRequest.class));
        doAnswer(invocation -> {
            @SuppressWarnings("unchecked")
            List<RepositoryEvidence> ranked = (List<RepositoryEvidence>) invocation.getArgument(0);
            rankedCandidates.set(ranked);
            EvidenceSelector.SelectionResult selected =
                    (EvidenceSelector.SelectionResult) invocation.callRealMethod();
            coreSelection.set(selected);
            return selected;
        }).when(evidenceSelector).select(any(), any(ContextRequest.class));
        doAnswer(invocation -> {
            SelectedJavaSymbolEnricher.EnrichmentResult result =
                    (SelectedJavaSymbolEnricher.EnrichmentResult) invocation.callRealMethod();
            afterSymbols.set(result.selection().selected());
            return result;
        }).when(symbolEnricher).enrich(any(ContextRequest.class), any(EvidenceSelector.SelectionResult.class));
        doAnswer(invocation -> {
            SelectedFileContentEnricher.EnrichmentResult result =
                    (SelectedFileContentEnricher.EnrichmentResult) invocation.callRealMethod();
            afterContent.set(result.selection().selected());
            return result;
        }).when(contentEnricher).enrich(any(ContextRequest.class), any(EvidenceSelector.SelectionResult.class));
        doAnswer(invocation -> {
            RepositoryContext context = invocation.getArgument(1);
            beforeContract.set(context.evidence());
            return invocation.callRealMethod();
        }).when(contractMapper).toDocumentaryContract(any(), any(RepositoryContext.class),
                any(), any(), any(), any());
        String storyJson = tool.getDocumentaryEngineeringContext(project.getSlug(),
                "Inspect canonical Story status and its accepted ADR",
                List.of("docs/stories/0998-documentary/story.md", "docs/decisions/ADR-001.md"),
                canonicalStory.getId(),
                "Which canonical Story status and accepted ADR rule apply to documentary evidence?",
                revision, "DOCUMENTARY_STRICT", null);
        var storyResult = mapper.readTree(storyJson);
        var contextCaptor = org.mockito.ArgumentCaptor.forClass(ContextRequest.class);
        verify(projectKnowledgeCollector).collect(contextCaptor.capture());
        var candidateContext = contextCaptor.getValue().analysisContext();
        assertThat(candidateContext.engineeringStories()).anySatisfy(story -> {
            assertThat(story.id()).isEqualTo(canonicalStory.getId());
            assertThat(story.status()).isEqualTo("COMPLETED");
            assertThat(story.targetCommit()).isEqualTo(revision);
        });
        assertThat(candidateContext.relatedDecisions()).extracting("title")
                .contains("Generic documentary evidence selection", "Generic lifecycle evidence selection");
        assertThat(collectedKnowledge.get()).isNotNull().anySatisfy(evidence -> {
            assertThat(evidence.reference()).isEqualTo("story:" + canonicalStory.getId());
            assertThat(evidence.provenance().identifier()).isEqualTo(canonicalStory.getId().toString());
            assertThat(evidence.extractionMetadata()).containsEntry("status", "COMPLETED")
                    .containsEntry("targetCommit", revision);
        });
        assertThat(rankedCandidates.get()).isNotNull().anySatisfy(evidence -> {
            assertThat(evidence.reference()).isEqualTo("story:" + canonicalStory.getId());
            assertThat(evidence.provenance().identifier()).isEqualTo(canonicalStory.getId().toString());
            assertThat(evidence.extractionMetadata()).containsEntry("status", "COMPLETED")
                    .containsEntry("targetCommit", revision);
        });
        var storySelectionDecision = coreSelection.get().decisions().stream()
                .filter(decision -> decision.evidenceReference().equals("story:" + canonicalStory.getId()))
                .findFirst().orElseThrow();
        assertThat(storySelectionDecision.selected()).isTrue();
        assertThat(storySelectionDecision.reason()).isEqualTo("SELECTED_BY_EXPLICIT_DOCUMENTARY_STORY");
        assertThat(hasStory(afterSymbols.get(), canonicalStory.getId())).isTrue();
        assertThat(hasStory(afterContent.get(), canonicalStory.getId())).isTrue();
        assertThat(hasStory(beforeContract.get(), canonicalStory.getId())).isTrue();
        assertThat(storyJson.length()).isLessThanOrEqualTo(25_000);
        assertThat(storyResult.at("/resolvedRevision").asText()).isEqualTo(revision);
        assertThat(storyResult.at("/context/evidence").toString())
                .contains("story:" + canonicalStory.getId(), "\"status\":\"COMPLETED\"",
                        "\"targetCommit\":\"" + revision + "\"");
        assertThat(storyResult.at("/context/evidence").toString())
                .contains("ACCEPTED", "Java Core owns cobalt documentary evidence",
                        "docs/decisions/ADR-001.md", revision);
        assertThat(storyResult.at("/delivery/returnedCount").asInt()).isGreaterThanOrEqualTo(2);
        assertThat(storyResult.at("/context/evidence").toString()).contains("IN_PROGRESS");

        String oldRevision = baseRevision;
        var baseline = analyses.save(Analysis.builder().project(project).selectedSource(source)
                .type(AnalysisType.STORY_CONTEXT_ANALYSIS).intentId("project-understanding").intentVersion("v1")
                .status(AnalysisStatus.COMPLETED).targetRevision(oldRevision).userGuidance(Map.of())
                .createdAt(Instant.EPOCH).updatedAt(Instant.EPOCH).build());
        jdbc.update("""
                insert into project_source_freshness
                (id, project_id, source_id, baseline_analysis_id, status, guidance,
                 requested_revision, current_revision, ingested_revision, baseline_revision, checked_at)
                values (?, ?, ?, ?, 'PARTIALLY_FRESH', 'REFRESH_RECOMMENDED', ?, ?, ?, ?, CURRENT_TIMESTAMP)
                """, UUID.randomUUID(), project.getId(), source.getId(), baseline.getId(),
                revision, revision, revision, oldRevision);
        var stale = mapper.readTree(tool.getDocumentaryEngineeringContext(project.getSlug(), "Inspect ADR-001", List.of(),
                null, question, revision, "DOCUMENTARY_STRICT", null));
        assertThat(stale.at("/context/metadata/freshness/contextRevision").asText()).isEqualTo(oldRevision);
        assertThat(stale.at("/context/metadata/freshness/status").asText()).isEqualTo("PARTIALLY_FRESH");
        jdbc.update("""
                update project_source_freshness
                set baseline_revision = ?, status = 'CURRENT', guidance = 'REFRESH_NOT_NEEDED' where source_id = ?
                """, revision, source.getId());
        var current = mapper.readTree(tool.getDocumentaryEngineeringContext(project.getSlug(), "Inspect ADR-001", List.of(),
                null, question, revision, "DOCUMENTARY_STRICT", null));
        assertThat(current.at("/context/metadata/freshness/contextRevision").asText()).isEqualTo(revision);
        assertThat(current.at("/context/metadata/freshness/status").asText()).isEqualTo("CURRENT");

        String rejected = tool.getDocumentaryEngineeringContext(project.getSlug(), "Inspect ADR-001",
                List.of(), null, question, "f".repeat(40), "DOCUMENTARY_STRICT", null);
        assertThat(mapper.readTree(rejected).at("/error/code").asText()).isEqualTo("SOURCE_REVISION_UNAVAILABLE");
        assertThat(unreviewedCollector.calls.get()).isZero();
        assertThat(tasks.count()).isEqualTo(tasksBefore);
        assertThat(queue.count()).isEqualTo(queuedBefore);
        verifyNoInteractions(historical, generation, embedding, submissions, investigation, ingestion, indexing, adrIndexing);
        System.out.println("Story 0286 boundaries: generation=0 embedding=0 submission=0 investigation=0 ingestion=0 indexing=0");
    }

    @Test
    void explicitStoryPreservationRespectsProjectAuthorizationAndCanonicalScope() throws Exception {
        long tasksBefore = tasks.count();
        long queuedBefore = queue.count();
        clearInvocations(generation, embedding, submissions, investigation, ingestion, indexing, adrIndexing);
        String authorizedPrincipalId = "story-0287-authorized";
        Project requestedProject = projects.save(Project.builder().name("AC-287 authorized project")
                .slug("ac-287-authorized-" + UUID.randomUUID())
                .status(ProjectStatus.ACTIVE).build());
        memberships.save(ProjectMembership.builder().principalId(authorizedPrincipalId)
                .project(requestedProject).role(ProjectRole.PROJECT_OWNER).build());
        Source requestedSource = sources.save(Source.builder().project(requestedProject)
                .type(SourceType.GIT_REPOSITORY).name("AC-287 authorized fixture")
                .repositoryUrl("file:///ac-287-authorized").defaultBranch("main")
                .provider(GitProvider.GENERIC_GIT).active(true).build());
        String requestedRevision = prepareCheckout(requestedSource.getId());
        UUID requestedStoryId = stories.save(EngineeringStory.builder().project(requestedProject)
                .storyNumber(2871).title("AC-287 authorized canonical story")
                .status(StoryStatus.COMPLETED).storyPath("docs/stories/2871/story.md")
                .targetCommit(requestedRevision).completedAt(Instant.EPOCH).build()).getId();

        Project otherProject = projects.save(Project.builder().name("AC-287 other project")
                .slug("ac-287-other-" + UUID.randomUUID()).status(ProjectStatus.ACTIVE).build());
        memberships.save(ProjectMembership.builder().principalId("story-0287-other-project-owner")
                .project(otherProject).role(ProjectRole.PROJECT_OWNER).build());
        UUID otherProjectStoryId = stories.save(EngineeringStory.builder().project(otherProject)
                .storyNumber(2872).title("AC-287 CROSS PROJECT SECRET SENTINEL")
                .status(StoryStatus.COMPLETED).storyPath("docs/stories/2872/story.md")
                .targetCommit("b".repeat(40)).completedAt(Instant.EPOCH).build()).getId();

        ToolHarness authorized = toolFor(authorizedPrincipalId);
        String positiveJson = lookup(authorized.tool(), requestedProject.getSlug(),
                requestedStoryId, requestedRevision);
        var positive = mapper.readTree(positiveJson);
        assertThat(positive.has("error")).isFalse();
        assertThat(positive.at("/context/evidence").toString())
                .contains("story:" + requestedStoryId, "\"status\":\"COMPLETED\"");

        // The MCP identity is a test credential, but Core's production project
        // membership authorization service is exercised at the real HTTP route.
        ToolHarness outsider = toolFor("story-0287-no-membership");
        clearInvocations(projectKnowledgeCollector, evidenceSelector);
        var denied = mapper.readTree(lookup(outsider.tool(), requestedProject.getSlug(),
                requestedStoryId, requestedRevision));
        assertThat(denied.at("/error/code").asText()).isEqualTo("STRICT_ROUTE_OR_PROJECT_UNAVAILABLE");
        assertThat(denied.toString()).doesNotContain("AC-287 authorized canonical story", "COMPLETED");
        assertThat(denied.propertyNames()).containsExactly("error");
        verifyNoInteractions(projectKnowledgeCollector, evidenceSelector, outsider.historical());

        String crossProjectJson = lookup(authorized.tool(), requestedProject.getSlug(),
                otherProjectStoryId, requestedRevision);
        var crossProject = mapper.readTree(crossProjectJson);
        assertThat(crossProject.at("/error/code").asText())
                .isEqualTo("STRICT_ROUTE_OR_PROJECT_UNAVAILABLE");
        assertThat(crossProject.toString())
                .doesNotContain(otherProjectStoryId.toString(), "AC-287 CROSS PROJECT SECRET SENTINEL");

        UUID missingStoryId = UUID.randomUUID();
        String missingJson = lookup(authorized.tool(), requestedProject.getSlug(),
                missingStoryId, requestedRevision);
        var missing = mapper.readTree(missingJson);
        assertThat(missing.toString())
                .doesNotContain(missingStoryId.toString(), "story:" + missingStoryId);

        RestClient coreHttp = RestClient.builder().baseUrl("http://127.0.0.1:" + port).build();
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> coreHttp.get()
                        .uri("/api/v1/projects/{slug}/engineering-context/documentary-v1"
                                        + "?executionMode=DOCUMENTARY_STRICT"
                                        + "&intent=engineering-story-preparation&storyId=not-a-uuid",
                                requestedProject.getSlug())
                        .header("Authorization", "Bearer story-0287:" + authorizedPrincipalId)
                        .retrieve().toBodilessEntity())
                .isInstanceOf(org.springframework.web.client.HttpClientErrorException.BadRequest.class);

        verifyNoInteractions(authorized.historical(), outsider.historical());
        assertThat(tasks.count()).isEqualTo(tasksBefore);
        assertThat(queue.count()).isEqualTo(queuedBefore);
        verifyNoInteractions(generation, embedding, submissions, investigation,
                ingestion, indexing, adrIndexing);
    }

    @Test
    void documentaryStrictWithoutStoryIdUsesOrdinarySelectionAndExistingBudgets() throws Exception {
        long tasksBefore = tasks.count();
        long queuedBefore = queue.count();
        clearInvocations(generation, embedding, submissions, investigation, ingestion, indexing, adrIndexing);
        String principalId = "story-0287-no-explicit-story";
        Project project = projects.save(Project.builder().name("AC-287 no storyId fixture")
                .slug("ac-287-no-story-id-" + UUID.randomUUID()).status(ProjectStatus.ACTIVE).build());
        memberships.save(ProjectMembership.builder().principalId(principalId)
                .project(project).role(ProjectRole.PROJECT_OWNER).build());
        Source source = sources.save(Source.builder().project(project).type(SourceType.GIT_REPOSITORY)
                .name("AC-287 no storyId fixture").repositoryUrl("file:///ac-287-no-story-id")
                .defaultBranch("main").provider(GitProvider.GENERIC_GIT).active(true).build());
        String revision = prepareCheckout(source.getId());
        UUID firstStoryId = stories.save(EngineeringStory.builder().project(project).storyNumber(2873)
                .title("First canonical Story in no-ID fixture").status(StoryStatus.COMPLETED)
                .storyPath("docs/stories/2873/story.md").targetCommit(revision)
                .completedAt(Instant.EPOCH).build()).getId();
        UUID secondStoryId = stories.save(EngineeringStory.builder().project(project).storyNumber(2874)
                .title("Second canonical Story in no-ID fixture").status(StoryStatus.REGISTERED)
                .storyPath("docs/stories/2874/story.md").targetCommit(revision).build()).getId();
        decisions.saveAll(List.of(
                Decision.builder().project(project).title("Generic AC-287 no-ID competitor one")
                        .context("Ordinary project knowledge competes with canonical Story records.")
                        .choice("Keep ordinary selection available").rationale("No Story identity was requested.")
                        .createdAt(Instant.EPOCH).updatedAt(Instant.EPOCH).build(),
                Decision.builder().project(project).title("Generic AC-287 no-ID competitor two")
                        .context("A second generic decision is included in the fixture.")
                        .choice("Respect existing selection budgets").rationale("No privileged Story target exists.")
                        .createdAt(Instant.EPOCH).updatedAt(Instant.EPOCH).build()));

        AtomicReference<ContextRequest> selectedRequest = new AtomicReference<>();
        AtomicReference<List<RepositoryEvidence>> rankedCandidates = new AtomicReference<>();
        AtomicReference<EvidenceSelector.SelectionResult> selection = new AtomicReference<>();
        doAnswer(invocation -> {
            selectedRequest.set(invocation.getArgument(1));
            @SuppressWarnings("unchecked")
            List<RepositoryEvidence> ranked = (List<RepositoryEvidence>) invocation.getArgument(0);
            rankedCandidates.set(ranked);
            EvidenceSelector.SelectionResult result =
                    (EvidenceSelector.SelectionResult) invocation.callRealMethod();
            selection.set(result);
            return result;
        }).when(evidenceSelector).select(any(), any(ContextRequest.class));

        ToolHarness harness = toolFor(principalId);
        var response = mapper.readTree(lookup(harness.tool(), project.getSlug(), null, revision));

        assertThat(response.has("error")).isFalse();
        assertThat(selectedRequest.get()).isNotNull();
        assertThat(selectedRequest.get().documentaryStrict()).isTrue();
        assertThat(selectedRequest.get().revisionScope().storyId()).isNull();
        assertThat(rankedCandidates.get()).extracting(RepositoryEvidence::reference)
                .contains("story:" + firstStoryId, "story:" + secondStoryId);
        assertThat(rankedCandidates.get().stream()
                .filter(value -> value.kind().equals("DECISION"))
                .map(RepositoryEvidence::reference).toList()).isNotEmpty();
        assertThat(selection.get().decisions()).noneMatch(decision ->
                decision.reason().equals("SELECTED_BY_EXPLICIT_DOCUMENTARY_STORY"));
        assertThat(selection.get().selected()).anyMatch(value -> value.kind().equals("DECISION"));
        assertThat(selection.get().selected().size())
                .isLessThanOrEqualTo(selectedRequest.get().budget().maximumEvidenceItems());
        assertThat(selection.get().usedTokens())
                .isLessThanOrEqualTo(selectedRequest.get().budget().maximumTokens());

        Map<String, com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore> scoresByReference =
                rankedCandidates.get().stream().collect(java.util.stream.Collectors.toMap(
                        RepositoryEvidence::reference, RepositoryEvidence::score, (first, ignored) -> first));
        assertThat(selection.get().selected()).allSatisfy(value ->
                assertThat(value.score()).isEqualTo(scoresByReference.get(value.reference())));
        assertThat(rankedCandidates.get()).allSatisfy(value ->
                assertThat(value.score().explanations()).noneMatch(explanation ->
                        explanation.contains("EXPLICIT_DOCUMENTARY_STORY")));
        assertThat(response.at("/context/evidence").toString())
                .doesNotContain("SELECTED_BY_EXPLICIT_DOCUMENTARY_STORY");
        assertThat(tasks.count()).isEqualTo(tasksBefore);
        assertThat(queue.count()).isEqualTo(queuedBefore);
        verifyNoInteractions(generation, embedding, submissions, investigation,
                ingestion, indexing, adrIndexing, harness.historical());
    }

    private ToolHarness toolFor(String principalId) {
        var provider = new McpAuthenticatedPrincipalProvider() {
            @Override
            public Optional<McpAuthenticatedPrincipalProvider.McpPrincipal> currentPrincipal() {
                return Optional.of(new McpAuthenticatedPrincipalProvider.McpPrincipal(
                        principalId, PrincipalKind.HUMAN,
                        "story-0287-test", "Bearer story-0287:" + principalId, null));
            }
        };
        var historical = mock(DevlogProjectContextClient.class);
        var documentary = new DevlogBackendClientConfiguration().devlogDocumentaryContextClient(
                "http://127.0.0.1:" + port, provider);
        return new ToolHarness(new EngineeringContextTool(historical, mapper, provider, documentary), historical);
    }

    private String lookup(EngineeringContextTool tool, String projectSlug, UUID storyId, String revision) {
        return tool.getDocumentaryEngineeringContext(projectSlug, "Inspect canonical Story evidence",
                List.of(), storyId, null, revision, "DOCUMENTARY_STRICT", null);
    }

    private record ToolHarness(EngineeringContextTool tool, DevlogProjectContextClient historical) {}

    private String prepareCheckout(UUID sourceId) throws Exception {
        Path checkout = Files.createDirectory(workspaces.resolve(sourceId.toString()));
        git(checkout, "init", "-q");
        Path adr = checkout.resolve("docs/decisions/ADR-001.md");
        Files.createDirectories(adr.getParent());
        Files.writeString(adr, "# ADR-001 — Documentary fixture\n\n"
                + "## Status\n\nACCEPTED\n\nJava Core owns cobalt documentary evidence.\n");
        Path story = checkout.resolve("docs/stories/0998-documentary/story.md");
        Files.createDirectories(story.getParent());
        Files.writeString(story, "# Story 0998\n\nStatus: IN_PROGRESS\n\n"
                + "See [ADR-001](../../decisions/ADR-001.md).\n");
        git(checkout, "add", "docs");
        git(checkout, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "commit", "-qm", "Document canonical lifecycle and accepted ADR evidence");
        git(checkout, "rev-parse", "HEAD");
        Files.writeString(checkout.resolve("fixture-marker.txt"), "Target revision T.\n");
        git(checkout, "add", "fixture-marker.txt");
        git(checkout, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "commit", "-qm", "Advance fixture to target revision");
        git(checkout, "checkout", "--detach", "-q");
        return git(checkout, "rev-parse", "HEAD");
    }

    private boolean hasStory(List<RepositoryEvidence> evidence, UUID storyId) {
        return evidence != null && evidence.stream()
                .anyMatch(value -> value.reference().equals("story:" + storyId));
    }

    private static String git(Path checkout, String... args) throws Exception {
        List<String> command = new ArrayList<>(List.of("git"));
        command.addAll(List.of(args));
        Process process = new ProcessBuilder(command).directory(checkout.toFile()).redirectErrorStream(true).start();
        assertThat(process.waitFor(10, TimeUnit.SECONDS)).isTrue();
        String output = new String(process.getInputStream().readAllBytes(), java.nio.charset.StandardCharsets.UTF_8);
        assertThat(process.exitValue()).as(output).isZero();
        return output.strip();
    }

    @TestConfiguration(proxyBeanMethods = false)
    static class Boundaries {
        @Bean @Primary
        AuthenticatedPrincipalResolver documentaryPrincipal() {
            return request -> {
                String authorization = request.getHeader("Authorization");
                if ("Bearer documentary".equals(authorization)) {
                    return Optional.of(new AuthenticatedPrincipal(
                            "0286-reviewer", PrincipalKind.HUMAN, "test"));
                }
                String prefix = "Bearer story-0287:";
                if (authorization == null || !authorization.startsWith(prefix)
                        || authorization.length() == prefix.length()) {
                    return Optional.empty();
                }
                return Optional.of(new AuthenticatedPrincipal(
                        authorization.substring(prefix.length()), PrincipalKind.HUMAN, "story-0287-test"));
            };
        }

        @Bean
        SecurityFilterChain documentaryTransport(HttpSecurity http) throws Exception {
            return http.authorizeHttpRequests(auth -> auth
                    .requestMatchers("/api/v1/projects/*/engineering-context/documentary-v1").permitAll()
                    .anyRequest().denyAll()).build();
        }

        @Bean
        UnreviewedCollector unreviewedCollector() {
            return new UnreviewedCollector();
        }
    }

    static final class UnreviewedCollector implements RepositoryContextCollector {
        private final AtomicInteger calls = new AtomicInteger();
        @Override public String collectorId() { return "not-reviewed"; }
        @Override public String collectorVersion() { return "test"; }
        @Override public List<RepositoryEvidence> collect(ContextRequest request) {
            calls.incrementAndGet();
            throw new AssertionError("Undeclared collector was executed");
        }
    }
}
