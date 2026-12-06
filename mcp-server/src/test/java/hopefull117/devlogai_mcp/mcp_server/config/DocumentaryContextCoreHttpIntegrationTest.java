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
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.collector.RepositoryContextCollector;
import com.hopeful117.devlogai.repositorysync.RepositorySyncJobExecutor;
import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector;
import com.hopeful117.devlogai.retrieval.entity.RetrievalAdrIndexCoverage;
import com.hopeful117.devlogai.retrieval.repository.RetrievalAdrIndexCoverageRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingRunService;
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
import org.springframework.test.util.ReflectionTestUtils;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import tools.jackson.databind.ObjectMapper;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.clearInvocations;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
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
    @Autowired private AiTaskRepository tasks;
    @Autowired private RetrievalIndexingQueueRepository queue;
    @Autowired private RetrievalAdrIndexCoverageRepository adrCoverage;
    @Autowired private VectorSpaceIdentityResolver vectorSpace;
    @Autowired private AnalysisRepository analyses;
    @Autowired private JdbcTemplate jdbc;
    @Autowired private SemanticRetrievalContextCollector semantic;
    @Autowired private UnreviewedCollector unreviewedCollector;
    @Autowired private ObjectMapper mapper;
    @LocalServerPort private int port;
    @MockitoBean private AIEngineClient generation;
    @MockitoBean private EmbeddingClient embedding;
    @MockitoBean private AiTaskService submissions;
    @MockitoBean private StoryContextInvestigationActionService investigation;
    @MockitoBean private RepositorySyncJobExecutor ingestion;
    @MockitoBean private RetrievalDocumentIndexingService indexing;
    @MockitoBean private AdrIndexingRunService adrIndexing;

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
        stories.save(EngineeringStory.builder().project(project).storyNumber(998)
                .title("Documentary fixture").status(StoryStatus.REGISTERED)
                .storyPath("docs/stories/0998-documentary/story.md").build());
        adrCoverage.save(RetrievalAdrIndexCoverage.builder().projectId(project.getId())
                .sourceRepositoryId(source.getId()).generationId(UUID.randomUUID()).targetRevision(revision)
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
                            List.of("docs/decisions/ADR-001.md"), null, query, revision, "DOCUMENTARY_STRICT", null);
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
                    assertThat(result.at("/context/evidence").toString()).contains("cobalt documentary evidence");
                    assertThat(result.at("/context/evidence").toString()).contains("HUMAN_AUTHORED", revision);
                    System.out.printf("Story 0286 Core HTTP: semantic=%s ADR=%s question=%s UTF-16=%d proofs=%d%n",
                            semanticEnabled, adrEnabled, !query.isEmpty(), json.length(),
                            result.at("/delivery/returnedCount").asInt());
                }
            }
        }

        String oldRevision = "b".repeat(40);
        var baseline = analyses.save(Analysis.builder().project(project).selectedSource(source)
                .type(AnalysisType.STORY_CONTEXT_ANALYSIS).intentId("project-understanding").intentVersion("v1")
                .status(AnalysisStatus.COMPLETED).targetRevision(oldRevision).userGuidance(Map.of())
                .createdAt(Instant.EPOCH).updatedAt(Instant.EPOCH).build());
        jdbc.update("""
                insert into project_source_freshness
                (id, project_id, source_id, baseline_analysis_id, status, guidance,
                 requested_revision, current_revision, baseline_revision, checked_at)
                values (?, ?, ?, ?, 'STALE', 'REFRESH_RECOMMENDED', ?, ?, ?, CURRENT_TIMESTAMP)
                """, UUID.randomUUID(), project.getId(), source.getId(), baseline.getId(), revision, revision, oldRevision);
        var stale = mapper.readTree(tool.getDocumentaryEngineeringContext(project.getSlug(), "Inspect ADR-001", List.of(),
                null, question, revision, "DOCUMENTARY_STRICT", null));
        assertThat(stale.at("/context/metadata/freshness/contextRevision").asText()).isEqualTo(oldRevision);
        assertThat(stale.at("/context/metadata/freshness/status").asText()).isEqualTo("STALE");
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

    private String prepareCheckout(UUID sourceId) throws Exception {
        Path checkout = Files.createDirectory(workspaces.resolve(sourceId.toString()));
        git(checkout, "init", "-q");
        Path adr = checkout.resolve("docs/decisions/ADR-001.md");
        Files.createDirectories(adr.getParent());
        Files.writeString(adr, "# ADR-001 — Documentary fixture\n\n"
                + "## Status\n\nAccepted\n\nJava Core owns cobalt documentary evidence.\n");
        Path story = checkout.resolve("docs/stories/0998-documentary/story.md");
        Files.createDirectories(story.getParent());
        Files.writeString(story, "# Story 0998\n\nSee [ADR-001](../../decisions/ADR-001.md).\n");
        git(checkout, "add", "docs");
        git(checkout, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "commit", "-qm", "Document cobalt documentary evidence");
        git(checkout, "checkout", "--detach", "-q");
        return git(checkout, "rev-parse", "HEAD");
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
            return request -> Optional.of(new AuthenticatedPrincipal("0286-reviewer", PrincipalKind.HUMAN, "test"));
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
