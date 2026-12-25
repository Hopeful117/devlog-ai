package com.hopeful117.devlogai.authorization;

import com.hopeful117.devlogai.collection.workspace.GitWorkspaceManager;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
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
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

/**
 * Story 0308: signed tokens over real HTTP, through the OIDC filter chain, down to PostgreSQL, on the routes that
 * read the content of a project. "secret" belongs to alice; bob owns another project.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "devlog.security.mcp.actor-client-id=mcp-client",
        "devlog.security.mcp.agent-principal-id=agent",
        "devlog.security.mcp.agent-projects=agent-project"
})
@Testcontainers
class ProjectContentReadAccessHttpIntegrationTest {
    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    private static final String CONTEXT_READ = "MCP_ENGINEERING_CONTEXT_READ";
    private static final String COMMIT = "b".repeat(40);
    private static final LocalOidcIssuer ISSUER = new LocalOidcIssuer();

    @DynamicPropertySource
    static void oidc(DynamicPropertyRegistry registry) {
        registry.add("devlog.security.oidc.issuer-uri", ISSUER::uri);
        registry.add("devlog.security.oidc.audience", () -> "");
    }

    @AfterAll
    static void stopIssuer() {
        ISSUER.close();
    }

    /** Building a Story context can reach Git; no refused call may. */
    @MockitoBean
    private GitWorkspaceManager workspaces;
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
    }

    @Test
    void refusesEveryReadWithoutAToken() {
        for (Call call : secret.reads()) {
            assertThat(send(call, null, null).statusCode()).as(call.toString()).isEqualTo(401);
        }
    }

    @Test
    void hidesProjectContentFromUsersOutsideTheProject() {
        for (String user : List.of("bob", "stranger")) {
            assertHidden(secret, human(user), null);
        }
    }

    @Test
    void answersTheSameForAForbiddenAndAnUnknownIdentifier() {
        List<Call> forbidden = secret.reads();
        List<Call> unknown = Fixture.random("unknown").reads();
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
        assertHidden(secret, agent(), null);
    }

    @Test
    void limitsADelegationToItsProjectAndScope() {
        assertReadable(secret, agent(), delegation("secret", CONTEXT_READ));
        assertHidden(secret, agent(), delegation("agent-project", CONTEXT_READ));
        assertHidden(secret, agent(), delegation("secret", "MCP_STORY_AGENT_EXECUTE"));
    }

    private void assertReadable(Fixture fixture, String token, String delegation) {
        assertSoftly(softly -> {
            for (Call call : fixture.reads()) {
                var response = send(call, token, delegation);
                softly.assertThat(response.statusCode()).as(call + " " + response.body()).isEqualTo(200);
                softly.assertThat(response.body()).as(call.toString()).contains(call.expected);
            }
        });
    }

    private void assertHidden(Fixture fixture, String token, String delegation) {
        clearInvocations(workspaces);
        assertSoftly(softly -> {
            for (Call call : fixture.reads()) {
                var response = send(call, token, delegation);
                softly.assertThat(response.statusCode()).as(call.toString()).isEqualTo(404);
                softly.assertThat(response.body()).as(call.toString()).doesNotContain("CONFIDENTIAL");
            }
            softly.check(() -> verifyNoInteractions(workspaces));
        });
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
                values (?, ?, ?, 'CONFIDENTIAL-PROJECT', 'ACTIVE', now(), now())""", value.project, slug, slug);
        jdbc.update("""
                insert into artifacts (id, project_id, name, type, created_at, updated_at)
                values (?, ?, 'CONFIDENTIAL-ARTIFACT', 'CODE', now(), now())""", value.artifact, value.project);
        jdbc.update("""
                insert into documentations (id, project_id, title, type, content, version, created_at, updated_at)
                values (?, ?, 'CONFIDENTIAL-DOCUMENTATION', 'API', lo_from_bytea(0, 'C')::text, 1, now(), now())""",
                value.documentation, value.project);
        jdbc.update("""
                insert into milestones (id, project_id, name, status, started_at, created_at, updated_at)
                values (?, ?, 'CONFIDENTIAL-MILESTONE', 'PLANNED', now(), now(), now())""",
                value.milestone, value.project);
        jdbc.update("""
                insert into engineering_stories (id, project_id, story_number, title, status, created_at, updated_at)
                values (?, ?, 1, 'CONFIDENTIAL-STORY', 'REGISTERED', now(), now())""", value.story, value.project);
        jdbc.update("""
                insert into project_human_context_inputs (id, project_id, title, content_markdown, input_type, status)
                values (?, ?, 'CONFIDENTIAL-INPUT', 'C', 'GOAL', 'ACTIVE')""", UUID.randomUUID(), value.project);
        jdbc.update("""
                insert into maintenance_findings (id, project_id, context_surface, issue_type, severity, status,
                    suggested_action, human_review_required, summary)
                values (?, ?, 'PROJECT_PROJECTION', 'PROJECTION_REFRESH_GAP', 'LOW', 'OPEN', 'REVIEW', true,
                    'CONFIDENTIAL-FINDING')""", value.finding, value.project);
        jdbc.update("""
                insert into maintenance_assessments (id, finding_id, project_id, confidence_level,
                    semantic_classification, recommended_action, rationale)
                values (?, ?, ?, 'LOW', 'UNCERTAIN', 'MONITOR', 'CONFIDENTIAL-ASSESSMENT')""",
                UUID.randomUUID(), value.finding, value.project);
        history(value);
        member(value, owner, "PROJECT_OWNER");
        return value;
    }

    private void history(Fixture value) {
        jdbc.update("""
                insert into sources (id, project_id, type, name, repository_url, active, created_at, updated_at)
                values (?, ?, 'GIT_REPOSITORY', 'CONFIDENTIAL-SOURCE', 'https://example.invalid/repo.git', true,
                    now(), now())""", value.source, value.project);
        jdbc.update("""
                insert into project_source_freshness (id, project_id, source_id, status, guidance,
                    requested_revision, current_revision, checked_at)
                values (?, ?, ?, 'STALE', 'REFRESH_RECOMMENDED', 'CONFIDENTIAL-REVISION', ?, now())""",
                UUID.randomUUID(), value.project, value.source, COMMIT);
        UUID commit = UUID.randomUUID();
        jdbc.update("""
                insert into project_commits (id, project_id, source_id, commit_hash, committed_at, subject,
                    full_message, root_commit, merge_commit, files_changed, insertions, deletions, binary_files,
                    imported_at)
                values (?, ?, ?, ?, now(), 'CONFIDENTIAL-COMMIT', 'CONFIDENTIAL-COMMIT', true, false, 1, 1, 0, 0, now())""",
                commit, value.project, value.source, COMMIT);
        jdbc.update("""
                insert into commit_changed_files (id, project_commit_id, change_type, new_path, binary_file,
                    insertions, deletions)
                values (?, ?, 'ADDED', 'a.txt', false, 1, 0)""", UUID.randomUUID(), commit);
    }

    private record Call(String method, String path, String body, String expected) {
        @Override
        public String toString() {
            return method + " " + path;
        }
    }

    private record Fixture(String slug, UUID project, UUID artifact, UUID documentation, UUID milestone, UUID source,
                           UUID story, UUID finding) {
        static Fixture random(String slug) {
            return new Fixture(slug, UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(),
                    UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID());
        }

        List<Call> reads() {
            String scoped = "/projects/" + project;
            String context = "/api/projects/" + project + "/engineering-story-context";
            return Stream.concat(
                    Stream.of("/artifacts/" + artifact, "/artifacts/project/" + project,
                            "/artifacts/project/" + project + "/type/CODE",
                            "/documentations/" + documentation, "/documentations/project/" + project,
                            "/documentations/project/" + project + "/type/API",
                            "/milestones/" + milestone, "/milestones/project/" + project,
                            "/milestones/project/" + project + "/status/PLANNED",
                            "/sources/" + source, "/sources/project/" + project,
                            "/project-history" + scoped + "/commits",
                            "/project-history" + scoped + "/commits/search?query=CONFIDENTIAL-COMMIT",
                            "/project-history/repositories/" + source + "/commits/" + COMMIT + "/context",
                            scoped + "/stories", scoped + "/stories/" + story,
                            scoped + "/stories/resolve?storyNumber=1",
                            scoped + "/context-inputs",
                            scoped + "/freshness-checks/latest?sourceId=" + source,
                            scoped + "/freshness-checks/summary",
                            scoped + "/maintenance-findings", scoped + "/maintenance-assessments",
                            scoped + "/maintenance-assessments/findings/" + finding)
                            .map(path -> new Call("GET", "/api/v1" + path, "", "CONFIDENTIAL")),
                    Stream.of(new Call("GET", "/api/v1/projects/" + slug + "/stories/" + story + "/change-briefing",
                                    "", story.toString()),
                            new Call("GET", context, "", project.toString()),
                            new Call("GET", context + "?detail=full", "", "CONFIDENTIAL"),
                            new Call("POST", context, "{\"description\":\"D\"}", project.toString())))
                    .toList();
        }
    }
}
