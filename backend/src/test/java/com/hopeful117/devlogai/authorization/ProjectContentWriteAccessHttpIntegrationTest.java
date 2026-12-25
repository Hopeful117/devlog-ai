package com.hopeful117.devlogai.authorization;

import com.hopeful117.devlogai.collection.workspace.GitWorkspaceManager;
import com.hopeful117.devlogai.collection.workspace.ResolvedSourceRevision;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.contextmaintenance.service.KnowledgeDeduplicationService;
import com.hopeful117.devlogai.contextmaintenance.service.MaintenanceRemediationService;
import com.hopeful117.devlogai.engineeringevent.execution.EngineeringEventExecutionService;
import com.hopeful117.devlogai.history.provider.GitHistoryProvider;
import com.hopeful117.devlogai.projectunderstanding.ProjectUnderstandingService;
import com.hopeful117.devlogai.source.entity.Source;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Path;
import java.util.List;
import java.util.UUID;
import java.util.stream.Stream;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.SoftAssertions.assertSoftly;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.clearInvocations;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

/**
 * Story 0309: signed tokens over real HTTP, through the OIDC filter chain, down to PostgreSQL, on the routes that
 * change the content of a project or start work on it. "secret" belongs to alice; bob owns another project.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "devlog.security.mcp.actor-client-id=mcp-client",
        "devlog.security.mcp.agent-principal-id=agent",
        "devlog.security.mcp.agent-projects=agent-project"
})
@Testcontainers
class ProjectContentWriteAccessHttpIntegrationTest {
    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    private static final String CONTEXT_READ = "MCP_ENGINEERING_CONTEXT_READ";
    private static final String COMMIT = "b".repeat(40);
    private static final LocalOidcIssuer ISSUER = new LocalOidcIssuer();
    private static final List<String> WRITTEN_TABLES = List.of("artifacts", "documentations", "milestones", "sources",
            "engineering_stories", "project_commits", "project_human_context_inputs", "project_source_freshness",
            "maintenance_findings", "maintenance_finding_actions", "maintenance_assessments", "analyses");

    @DynamicPropertySource
    static void oidc(DynamicPropertyRegistry registry) {
        registry.add("devlog.security.oidc.issuer-uri", ISSUER::uri);
        registry.add("devlog.security.oidc.audience", () -> "");
    }

    @AfterAll
    static void stopIssuer() {
        ISSUER.close();
    }

    /** Git, the AI executions and the maintenance actions that start them: no refused call may reach them. */
    @MockitoBean
    private GitWorkspaceManager workspaces;
    @MockitoBean
    private GitHistoryProvider gitHistory;
    @MockitoBean
    private ProjectUnderstandingService understanding;
    @MockitoBean
    private EngineeringEventExecutionService eventExecutions;
    @MockitoBean
    private MaintenanceRemediationService remediation;
    @MockitoBean
    private KnowledgeDeduplicationService deduplication;
    @Autowired
    private JdbcTemplate jdbc;
    @Autowired
    private McpDelegationGrantService delegations;
    @Value("${local.server.port}")
    private int port;

    @TempDir
    private Path checkout;

    private final HttpClient http = HttpClient.newHttpClient();
    private Fixture secret;
    private Fixture agentProject;

    @BeforeEach
    void projects() {
        jdbc.execute("truncate projects cascade");
        secret = fixture("secret", "alice");
        fixture("other", "bob");
        agentProject = fixture("agent-project", "alice");
        member(secret, "reader", "PROJECT_READER");
        when(workspaces.synchronize(any(), any())).thenAnswer(call -> new SynchronizedWorkspace(
                call.<Source>getArgument(0).getId(), checkout, COMMIT));
        when(workspaces.resolveCurrentRevision(any())).thenReturn(new ResolvedSourceRevision(null, "origin/main", COMMIT));
    }

    @Test
    void refusesEveryWriteWithoutAToken() {
        assertRefused(secret, secret.writes(), null, null, 401);
    }

    @Test
    void refusesUsersOutsideTheProjectAndReaders() {
        for (String user : List.of("bob", "stranger", "reader")) {
            assertRefused(secret, secret.writes(), human(user), null, 404);
        }
    }

    @Test
    void answersTheSameForAForbiddenAndAnUnknownIdentifier() {
        for (String token : List.of(human("bob"), agent())) {
            List<Call> forbidden = secret.writes();
            List<Call> unknown = Fixture.random("unknown").writes();
            assertSoftly(softly -> {
                for (int i = 0; i < forbidden.size(); i++) {
                    softly.assertThat(shape(send(forbidden.get(i), token, null))).as(forbidden.get(i).toString())
                            .isEqualTo(shape(send(unknown.get(i), token, null)));
                }
            });
        }
    }

    @Test
    void refusesEveryDelegation() {
        for (String slug : List.of("secret", "agent-project")) {
            assertRefused(secret, secret.writes(), agent(), delegation(slug, CONTEXT_READ), 403);
            assertRefused(agentProject, agentProject.writes(), agent(), delegation(slug, CONTEXT_READ), 403);
        }
    }

    @Test
    void limitsTheAgentToItsProjectsAndItsWorkflow() {
        assertRefused(secret, secret.agentWrites(), agent(), null, 404);
        assertRefused(secret, secret.ownerWrites(), agent(), null, 403);
        assertRefused(agentProject, agentProject.ownerWrites(), agent(), null, 403);
        assertAccepted(agentProject, agentProject.agentWrites(), agent());
    }

    @Test
    void letsTheProjectOwnerWrite() {
        assertAccepted(secret, secret.writes(), human("alice"));
        verify(eventExecutions).execute(any(), any());
        verify(remediation).refreshProjectUnderstanding(any(), any(), any(), any());
        verify(deduplication).mergeExactDuplicate(any(), any(), any(), any());
    }

    private void assertAccepted(Fixture fixture, List<Call> calls, String token) {
        for (Call call : calls) {
            var response = send(call, token, null);
            assertThat(response.statusCode()).as(call + " " + response.body()).isBetween(200, 201);
        }
        assertThat(jdbc.queryForObject("select status from engineering_stories where id = ?", String.class,
                fixture.story)).isEqualTo("COMPLETED");
        verify(gitHistory).readHistory(any(), any());
        verify(understanding).execute(any(), any(), any());
    }

    private void assertRefused(Fixture fixture, List<Call> calls, String token, String delegation, int status) {
        List<String> before = written(fixture);
        clearInvocations(workspaces);
        assertSoftly(softly -> {
            for (Call call : calls) {
                softly.assertThat(send(call, token, delegation).statusCode()).as(call.toString()).isEqualTo(status);
            }
            softly.assertThat(written(fixture)).isEqualTo(before);
            softly.check(() -> verifyNoInteractions(workspaces, gitHistory, understanding, eventExecutions,
                    remediation, deduplication));
        });
    }

    private List<String> written(Fixture fixture) {
        return WRITTEN_TABLES.stream().flatMap(table -> jdbc.queryForList("select t.* from " + table + " t"
                + (table.equals("maintenance_finding_actions")
                        ? " join maintenance_findings f on f.id = t.finding_id where f.project_id = ?"
                        : " where t.project_id = ?") + " order by t.id", fixture.project).stream()
                .map(row -> table + row)).toList();
    }

    /** Status and body without what legitimately varies: identifiers, slug and time. */
    private static String shape(HttpResponse<String> response) {
        return response.statusCode() + response.body()
                .replaceAll("[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", "ID")
                .replaceAll("\\b(secret|unknown)\\b", "SLUG")
                .replaceAll("\"timestamp\":\"[^\"]*\"", "TIME");
    }

    private HttpResponse<String> send(Call call, String token, String delegation) {
        var request = HttpRequest.newBuilder(URI.create("http://localhost:" + port + call.path))
                .header("Content-Type", "application/json")
                .method(call.method, HttpRequest.BodyPublishers.ofString(call.body));
        if (token != null) request.header("Authorization", "Bearer " + token);
        if (delegation != null) request.header("X-DevLog-Delegation", delegation);
        try {
            return http.send(request.build(), HttpResponse.BodyHandlers.ofString());
        } catch (IOException failure) {
            throw new IllegalStateException(failure);
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException(interrupted);
        }
    }

    private String delegation(String slug, String scope) {
        return delegations.issue(new AuthenticatedPrincipal("alice", PrincipalKind.HUMAN, ISSUER.uri()),
                slug, List.of(scope), 300L).token();
    }

    private static String human(String subject) {
        return ISSUER.token(subject, "devlog-core");
    }

    private static String agent() {
        return ISSUER.token("service-account-mcp", "mcp-client");
    }

    private void member(Fixture fixture, String principal, String role) {
        jdbc.update("insert into project_memberships (id, project_id, principal_id, role) values (?, ?, ?, ?)",
                UUID.randomUUID(), fixture.project, principal, role);
    }

    private Fixture fixture(String slug, String owner) {
        Fixture value = Fixture.random(slug);
        jdbc.update("""
                insert into projects (id, name, slug, description, status, created_at, updated_at)
                values (?, ?, ?, '', 'ACTIVE', now(), now())""", value.project, slug, slug);
        jdbc.update("""
                insert into engineering_stories (id, project_id, story_number, title, status, created_at, updated_at)
                values (?, ?, 1, 'T', 'REGISTERED', now(), now())""", value.story, value.project);
        jdbc.update("""
                insert into project_human_context_inputs (id, project_id, title, content_markdown, input_type, status)
                values (?, ?, 'T', 'C', 'GOAL', 'ACTIVE')""", value.input, value.project);
        finding(value.finding, value.project);
        history(value);
        finding(value.dismissed, value.project);
        finding(value.resolved, value.project);
        member(value, owner, "PROJECT_OWNER");
        return value;
    }

    private void history(Fixture value) {
        jdbc.update("""
                insert into sources (id, project_id, type, name, repository_url, active, created_at, updated_at)
                values (?, ?, 'GIT_REPOSITORY', 'git', 'https://example.invalid/repo.git', true, now(), now())""",
                value.source, value.project);
    }

    private void finding(UUID id, UUID project) {
        jdbc.update("""
                insert into maintenance_findings (id, project_id, context_surface, issue_type, severity, status,
                    suggested_action, human_review_required, summary)
                values (?, ?, 'PROJECT_PROJECTION', 'PROJECTION_REFRESH_GAP', 'LOW', 'OPEN', 'REVIEW', true, 'S')""",
                id, project);
    }

    private record Call(String method, String path, String body) {
        static Call post(String path, String body) {
            return new Call("POST", "/api/v1" + path, body);
        }

        static Call patch(String path, String body) {
            return new Call("PATCH", "/api/v1" + path, body);
        }

        @Override
        public String toString() {
            return method + " " + path;
        }
    }

    private record Fixture(String slug, UUID project, UUID source, UUID story, UUID input, UUID finding,
                           UUID dismissed, UUID resolved) {
        static Fixture random(String slug) {
            return new Fixture(slug, UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(),
                    UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID());
        }

        /** The Story workflow, open to the configured agent. In an order that can be followed. */
        List<Call> agentWrites() {
            String scoped = "/projects/" + project;
            return List.of(
                    Call.post(scoped + "/stories", "{\"projectId\":\"" + project
                            + "\",\"title\":\"T\",\"storyNumber\":2,\"storyPath\":\"docs/stories/0002-t/story.md\"}"),
                    Call.post(scoped + "/stories/" + story + "/start", "{\"baseCommit\":\"" + COMMIT + "\"}"),
                    Call.post(scoped + "/stories/" + story + "/complete", "{\"targetCommit\":\"" + COMMIT + "\"}"),
                    Call.post(scoped + "/stories/synchronize", ""),
                    Call.post("/project-history/repositories/" + source + "/imports", ""),
                    Call.post(scoped + "/understanding-executions", "{\"sourceId\":\"" + source + "\"}"));
        }

        /** Everything else belongs to the human owner. */
        List<Call> ownerWrites() {
            String scoped = "/projects/" + project;
            String owned = "{\"projectId\":\"" + project + "\",";
            String findings = scoped + "/maintenance-findings/";
            String action = "{\"actedBy\":\"" + project + "\",\"comment\":\"C\"}";
            return Stream.concat(Stream.of(
                    Call.post("/artifacts", owned + "\"name\":\"N\",\"type\":\"CODE\"}"),
                    Call.post("/documentations", owned + "\"title\":\"T\",\"type\":\"API\",\"content\":\"C\"}"),
                    Call.post("/milestones", owned + "\"name\":\"N\",\"startedAt\":\"2026-12-25T10:00:00Z\"}"),
                    Call.post("/sources", owned + "\"type\":\"GIT_REPOSITORY\",\"name\":\"N\","
                            + "\"repositoryUrl\":\"https://example.invalid/other.git\"}"),
                    Call.post(scoped + "/freshness-checks", "{\"sourceId\":\"" + source + "\"}"),
                    Call.patch("/sources/" + source + "/activation", "{\"active\":false}"),
                    Call.post(scoped + "/context-inputs",
                            "{\"title\":\"T\",\"contentMarkdown\":\"C\",\"type\":\"GOAL\"}"),
                    Call.patch(scoped + "/context-inputs/" + input + "/archive", ""),
                    Call.post(scoped + "/maintenance-assessments", "{\"findingId\":\"" + finding
                            + "\",\"confidenceLevel\":\"LOW\",\"semanticClassification\":\"UNCERTAIN\","
                            + "\"recommendedAction\":\"MONITOR\",\"rationale\":\"R\"}"),
                    Call.post(findings + finding + "/acknowledgements", action),
                    Call.post(findings + dismissed + "/dismissals", action),
                    Call.post(findings + resolved + "/resolutions", action),
                    Call.post(findings + "evaluations", ""),
                    Call.post(scoped + "/engineering-event-executions",
                            "{\"sourceId\":\"" + source + "\",\"targetCommit\":\"" + COMMIT + "\"}")),
                    Stream.of("refresh-projection", "archive-context-input", "refresh-missing-projection",
                            "refresh-understanding", "resolve-overlap", "merge-duplicate",
                            "resolve-semantic-duplicate")
                            .map(name -> Call.post(findings + finding + "/actions/" + name, action))).toList();
        }

        List<Call> writes() {
            return Stream.concat(agentWrites().stream(), ownerWrites().stream()).toList();
        }
    }
}
