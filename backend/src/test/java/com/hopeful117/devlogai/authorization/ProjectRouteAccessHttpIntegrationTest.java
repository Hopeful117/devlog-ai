package com.hopeful117.devlogai.authorization;

import com.hopeful117.devlogai.agentcommunication.AgentCommunicationPort;
import com.hopeful117.devlogai.analysis.workflow.AnalysisWorkflowService;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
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
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.SoftAssertions.assertSoftly;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.clearInvocations;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;

/**
 * Story 0306: signed tokens over real HTTP, through the OIDC filter chain, down to PostgreSQL, on the analysis,
 * insight, decision, engineering event and challenge routes. "secret" belongs to alice; bob owns another project.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "devlog.security.mcp.actor-client-id=mcp-client",
        "devlog.security.mcp.agent-principal-id=agent",
        "devlog.security.mcp.agent-projects=agent-project",
        "devlog.security.mcp.client-decision-projects=agent-project,secret"
})
@Testcontainers
class ProjectRouteAccessHttpIntegrationTest {
    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    private static final String CONTEXT_READ = "MCP_ENGINEERING_CONTEXT_READ";
    private static final LocalOidcIssuer ISSUER = new LocalOidcIssuer();
    private static final List<String> WRITTEN_TABLES = List.of("analyses", "decisions", "challenges");

    @DynamicPropertySource
    static void oidc(DynamicPropertyRegistry registry) {
        registry.add("devlog.security.oidc.issuer-uri", ISSUER::uri);
        registry.add("devlog.security.oidc.audience", () -> "");
    }

    @AfterAll
    static void stopIssuer() {
        ISSUER.close();
    }

    /** The two effects that leave Core: an AI execution and a message to the user's desktop. */
    @MockitoBean
    private AnalysisWorkflowService workflow;
    @MockitoBean
    private AgentCommunicationPort communication;
    @Autowired
    private JdbcTemplate jdbc;
    @Autowired
    private McpDelegationGrantService delegations;
    @Value("${local.server.port}")
    private int port;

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
        clearInvocations(workflow, communication);
    }

    @Test
    void refusesEveryRouteWithoutAToken() {
        for (Call call : secret.all()) {
            assertThat(send(call, null, null).statusCode()).as(call.toString()).isEqualTo(401);
        }
    }

    @Test
    void hidesProjectContentFromUsersOutsideTheProject() {
        for (String user : List.of("bob", "stranger")) {
            assertRefused(secret.reads(), human(user), null, 404);
        }
    }

    @Test
    void refusesWritesFromUsersOutsideTheProjectAndChangesNothing() {
        for (String user : List.of("bob", "stranger")) {
            assertNothingWritten(human(user), null, 404);
        }
    }

    @Test
    void answersTheSameForAForbiddenAndAnUnknownIdentifier() {
        List<Call> forbidden = secret.all();
        List<Call> unknown = Fixture.random().all();
        assertSoftly(softly -> {
            for (int i = 0; i < forbidden.size(); i++) {
                softly.assertThat(shape(send(forbidden.get(i), human("bob"), null))).as(forbidden.get(i).toString())
                        .isEqualTo(shape(send(unknown.get(i), human("bob"), null)));
            }
        });
    }

    @Test
    void letsReadersAndOwnersReadProjectContent() {
        for (String user : List.of("alice", "reader")) {
            assertReadable(secret, human(user), null);
        }
    }

    @Test
    void limitsTheAgentToItsReadProjects() {
        assertReadable(agentProject, agent(), null);
        assertRefused(secret.reads(), agent(), null, 404);
    }

    @Test
    void limitsADelegationToItsProjectAndScope() {
        assertReadable(secret, agent(), delegation("secret", CONTEXT_READ));
        assertRefused(secret.reads(), agent(), delegation("agent-project", CONTEXT_READ), 404);
        assertRefused(secret.reads(), agent(), delegation("secret", "MCP_STORY_AGENT_EXECUTE"), 404);
    }

    @Test
    void reservesWritesForTheHumanProjectOwner() {
        assertNothingWritten(human("reader"), null, 404);
        assertNothingWritten(agent(), delegation("secret", CONTEXT_READ), 403);
        assertRefused(agentProject.writes(), agent(), null, 403);
        verifyNoInteractions(workflow, communication);
    }

    @Test
    void letsTheProjectOwnerWrite() {
        for (Call call : secret.writes()) {
            assertThat(send(call, human("alice"), null).statusCode()).as(call.toString()).isBetween(200, 204);
        }
        verify(workflow).start(secret.analysis);
        verify(communication).communicate(any());
        assertThat(jdbc.queryForList("select title from decisions where project_id = ?", String.class,
                secret.project)).containsExactly("CREATED");
        assertThat(jdbc.queryForList("select title from challenges where project_id = ?", String.class,
                secret.project)).containsExactlyInAnyOrder("CREATED", "CHANGED");
        assertThat(jdbc.queryForObject("select count(*) from analyses where project_id = ?", Integer.class,
                secret.project)).isEqualTo(2);
    }

    private void assertReadable(Fixture fixture, String token, String delegation) {
        assertSoftly(softly -> {
            for (Call call : fixture.reads()) {
                softly.assertThat(send(call, token, delegation).statusCode()).as(call.toString()).isEqualTo(200);
            }
        });
        for (String path : fixture.confidential()) {
            assertThat(send(Call.get(path), token, delegation).body()).as(path).contains("CONFIDENTIAL");
        }
    }

    private void assertRefused(List<Call> calls, String token, String delegation, int status) {
        assertSoftly(softly -> {
            for (Call call : calls) {
                var response = send(call, token, delegation);
                softly.assertThat(response.statusCode()).as(call.toString()).isEqualTo(status);
                softly.assertThat(response.body()).as(call.toString()).doesNotContain("CONFIDENTIAL");
            }
        });
    }

    private void assertNothingWritten(String token, String delegation, int status) {
        List<Object> before = written();
        assertSoftly(softly -> {
            for (Call call : secret.writes()) {
                softly.assertThat(send(call, token, delegation).statusCode()).as(call.toString()).isEqualTo(status);
            }
            softly.assertThat(written()).isEqualTo(before);
            softly.check(() -> verifyNoInteractions(workflow, communication));
        });
    }

    private List<Object> written() {
        List<Object> rows = new ArrayList<>();
        for (String table : WRITTEN_TABLES) {
            rows.addAll(jdbc.queryForList("select * from " + table + " order by id"));
        }
        return rows;
    }

    /** Status and body without what legitimately varies: identifiers and time. */
    private static String shape(HttpResponse<String> response) {
        return response.statusCode() + response.body()
                .replaceAll("[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", "ID")
                .replaceAll("\"timestamp\":\"[^\"]*\"", "TIME");
    }

    private HttpResponse<String> send(Call call, String token, String delegation) {
        var request = HttpRequest.newBuilder(URI.create("http://localhost:" + port + "/api/v1" + call.path))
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
        Fixture value = Fixture.random();
        jdbc.update("""
                insert into projects (id, name, slug, description, status, created_at, updated_at)
                values (?, ?, ?, '', 'ACTIVE', now(), now())""", value.project, slug, slug);
        jdbc.update("""
                insert into analyses (id, project_id, type, status, intent_id, intent_version, user_guidance,
                    started_at, completed_at, created_at, updated_at)
                values (?, ?, 'ARCHITECTURE_REVIEW', 'COMPLETED', 'architecture-overview', 'v1',
                    '{"focus":"CONFIDENTIAL-GUIDANCE"}', now(), now(), now(), now())""",
                value.analysis, value.project);
        jdbc.update("""
                insert into analysis_execution_diagnostics (analysis_id, source_count, fact_count,
                    observation_count, warning_count, error_count, collector_count, successful_collectors,
                    collectors_with_warnings, failed_collectors, collection_complete, truncated,
                    resolved_revisions, collector_versions, collected_at)
                values (?, 1, 1, 1, 1, 0, 1, 1, 0, 0, true, false, '{}', '{}', now())""", value.analysis);
        jdbc.update("""
                insert into collection_warnings (id, analysis_id, collector_type, collector_version, code,
                    severity, message, metadata, occurred_at)
                values (?, ?, 'GIT', 'v1', 'W', 'WARNING', 'CONFIDENTIAL-WARNING', '{}', now())""",
                UUID.randomUUID(), value.analysis);
        jdbc.update("""
                insert into ai_tasks (id, analysis_id, correlation_id, task_type, status, context_snapshot, created_at)
                values (?, ?, ?, 'INSIGHT_GENERATION', 'COMPLETED', '{"note":"CONFIDENTIAL-CONTEXT"}', now())""",
                UUID.randomUUID(), value.analysis, UUID.randomUUID());
        UUID insightProposal = proposal(value, "INSIGHT");
        jdbc.update("""
                insert into insights (id, project_id, analysis_id, proposal_id, validation_id, type, severity,
                    title, content, created_at, updated_at)
                values (?, ?, ?, ?, ?, 'ARCHITECTURAL', 'INFO', 'CONFIDENTIAL-INSIGHT', 'C', now(), now())""",
                value.insight, value.project, value.analysis, insightProposal, validation(insightProposal));
        UUID source = UUID.randomUUID();
        jdbc.update("""
                insert into sources (id, project_id, type, name, repository_url, created_at, updated_at)
                values (?, ?, 'GIT_REPOSITORY', 'git', 'https://example.invalid/repo.git', now(), now())""",
                source, value.project);
        String base = "a".repeat(40);
        String target = "b".repeat(40);
        jdbc.update("""
                insert into analysis_evolution_scopes (analysis_id, project_id, source_id, context_version,
                    comparison_policy, base_commit, target_commit, target_committed_at, merge_commit)
                values (?, ?, ?, 'v1', 'FIRST_PARENT', ?, ?, now(), false)""",
                value.analysis, value.project, source, base, target);
        UUID eventProposal = proposal(value, "ENGINEERING_EVENT");
        jdbc.update("""
                insert into engineering_events (id, project_id, analysis_id, proposal_id, validation_id, source_id,
                    category, title, summary, significance, base_commit, target_commit, occurred_at, created_at)
                values (?, ?, ?, ?, ?, ?, 'BUG_RESOLUTION', 'CONFIDENTIAL-EVENT', 'S', 'S', ?, ?, now(), now())""",
                value.event, value.project, value.analysis, eventProposal, validation(eventProposal), source,
                base, target);
        jdbc.update("""
                insert into decisions (id, project_id, title, context, choice, rationale, created_at, updated_at)
                values (?, ?, 'CONFIDENTIAL-DECISION', 'C', 'C', 'R', now(), now())""",
                value.decision, value.project);
        jdbc.update("""
                insert into challenges (id, project_id, title, created_at, updated_at)
                values (?, ?, 'CONFIDENTIAL-CHALLENGE', now(), now())""", value.challenge, value.project);
        member(value, owner, "PROJECT_OWNER");
        return value;
    }

    private UUID proposal(Fixture fixture, String type) {
        UUID id = UUID.randomUUID();
        jdbc.update("""
                insert into validatable_proposals (id, project_id, analysis_id, type, status, payload,
                    confidence, supporting_fact_ids, created_at)
                values (?, ?, ?, ?, 'ACCEPTED', '{"title":"T"}', 0.8, '[]', now())""",
                id, fixture.project, fixture.analysis, type);
        return id;
    }

    private UUID validation(UUID proposal) {
        UUID id = UUID.randomUUID();
        jdbc.update("""
                insert into validations (id, proposal_id, decision, validated_by, validated_at, channel)
                values (?, ?, 'ACCEPTED', ?, now(), 'LEGACY')""", id, proposal, UUID.randomUUID());
        return id;
    }

    private record Call(String method, String path, String body) {
        static Call get(String path) {
            return new Call("GET", path, "");
        }

        @Override
        public String toString() {
            return method + " " + path;
        }
    }

    private record Fixture(UUID project, UUID analysis, UUID insight, UUID decision, UUID event, UUID challenge) {
        static Fixture random() {
            return new Fixture(UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(),
                    UUID.randomUUID(), UUID.randomUUID());
        }

        /** Reads whose body carries text that only the project may see. */
        List<String> confidential() {
            return List.of("/analyses/" + analysis, "/analyses/" + analysis + "/warnings",
                    "/analyses/" + analysis + "/context", "/analyses/project/" + project,
                    "/analyses/project/" + project + "/type/ARCHITECTURE_REVIEW",
                    "/analyses/project/" + project + "/status/COMPLETED",
                    "/insights/" + insight, "/insights/project/" + project, "/insights/analysis/" + analysis,
                    "/insights/project/" + project + "/type/ARCHITECTURAL",
                    "/insights/project/" + project + "/severity/INFO",
                    "/insights/project/" + project + "/type/ARCHITECTURAL/severity/INFO",
                    "/decisions/" + decision, "/decisions/project/" + project,
                    "/projects/" + project + "/engineering-events", "/engineering-events/" + event,
                    "/challenges/" + challenge, "/challenges/project/" + project);
        }

        List<Call> reads() {
            List<Call> calls = new ArrayList<>(confidential().stream().map(Call::get).toList());
            calls.add(Call.get("/analyses/" + analysis + "/selected-evidence"));
            calls.add(Call.get("/analyses/" + analysis + "/diagnostics"));
            calls.add(Call.get("/insights/project/" + project + "/duplicate-audit"));
            return calls;
        }

        /** In an order the owner can follow: the decision is deleted last. */
        List<Call> writes() {
            String decisionBody = "\"title\":\"CREATED\",\"context\":\"C\",\"choice\":\"C\",\"rationale\":\"R\"}";
            return List.of(
                    new Call("POST", "/analyses",
                            "{\"projectId\":\"" + project + "\",\"intentId\":\"architecture-overview-v1\"}"),
                    new Call("POST", "/analyses/" + analysis + "/workflow", ""),
                    new Call("POST", "/analyses/" + analysis + "/communicate", ""),
                    new Call("POST", "/decisions", "{\"projectId\":\"" + project + "\"," + decisionBody),
                    new Call("PUT", "/decisions/" + decision, "{" + decisionBody),
                    new Call("DELETE", "/decisions/" + decision, ""),
                    new Call("POST", "/challenges", "{\"projectId\":\"" + project + "\",\"title\":\"CREATED\"}"),
                    new Call("PUT", "/challenges/" + challenge, "{\"title\":\"CHANGED\"}"));
        }

        List<Call> all() {
            List<Call> calls = new ArrayList<>(reads());
            calls.addAll(writes());
            return calls;
        }
    }
}
