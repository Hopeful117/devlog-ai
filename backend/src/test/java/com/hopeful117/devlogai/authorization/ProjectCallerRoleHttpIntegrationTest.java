package com.hopeful117.devlogai.authorization;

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
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.List;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Story 0310: the project API tells a human caller its own role, over real HTTP with signed tokens. "shared" belongs
 * to alice and is readable by reader, who owns "own".
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "devlog.security.mcp.actor-client-id=mcp-client",
        "devlog.security.mcp.agent-principal-id=agent",
        "devlog.security.mcp.agent-projects=shared"
})
@Testcontainers
class ProjectCallerRoleHttpIntegrationTest {
    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    private static final LocalOidcIssuer ISSUER = new LocalOidcIssuer();
    private static final String OWNER = "\"role\":\"PROJECT_OWNER\"";
    private static final String READER = "\"role\":\"PROJECT_READER\"";

    @DynamicPropertySource
    static void oidc(DynamicPropertyRegistry registry) {
        registry.add("devlog.security.oidc.issuer-uri", ISSUER::uri);
        registry.add("devlog.security.oidc.audience", () -> "");
    }

    @AfterAll
    static void stopIssuer() {
        ISSUER.close();
    }

    @Autowired
    private JdbcTemplate jdbc;
    @Autowired
    private McpDelegationGrantService delegations;
    @Value("${local.server.port}")
    private int port;

    private final HttpClient http = HttpClient.newHttpClient();

    @BeforeEach
    void projects() {
        jdbc.execute("truncate projects cascade");
        UUID shared = project("shared");
        member(shared, "alice", "PROJECT_OWNER");
        member(shared, "reader", "PROJECT_READER");
        member(project("own"), "reader", "PROJECT_OWNER");
    }

    @Test
    void tellsEachMemberItsOwnRole() throws Exception {
        assertThat(get("/shared", human("alice"), null).body()).contains(OWNER);
        assertThat(get("/shared", human("reader"), null).body()).contains(READER);
        assertThat(get("/own", human("reader"), null).body()).contains(OWNER);
        assertThat(get("", human("alice"), null).body()).contains(OWNER).doesNotContain(READER);
        assertThat(get("", human("reader"), null).body()).contains(OWNER, READER);
    }

    @Test
    void returnsTheOwnerRoleAfterAnUpdate() throws Exception {
        var response = send("PUT", "/shared", "{\"description\":\"D\"}", human("alice"), null);
        assertThat(response.statusCode()).isEqualTo(200);
        assertThat(response.body()).contains(OWNER);
    }

    @Test
    void neverReportsARoleToAnOutsiderAnAgentOrADelegation() throws Exception {
        String delegation = delegations.issue(
                new AuthenticatedPrincipal("alice", PrincipalKind.HUMAN, ISSUER.uri()),
                "shared", List.of("MCP_ENGINEERING_CONTEXT_READ"), 300L).token();
        String agent = ISSUER.token("service-account-mcp", "mcp-client");

        assertThat(get("", human("stranger"), null).body()).isEqualTo("[]");
        assertRefused(get("/shared", human("stranger"), null), 404);
        for (String path : List.of("", "/shared")) {
            assertRefused(get(path, agent, null), 403);
            assertRefused(get(path, agent, delegation), 403);
        }
    }

    private static void assertRefused(HttpResponse<String> response, int status) {
        assertThat(response.statusCode()).isEqualTo(status);
        assertThat(response.body()).doesNotContain("PROJECT_OWNER", "PROJECT_READER");
    }

    private HttpResponse<String> get(String path, String token, String delegation) throws Exception {
        return send("GET", path, "", token, delegation);
    }

    private HttpResponse<String> send(String method, String path, String body, String token, String delegation)
            throws Exception {
        var request = HttpRequest.newBuilder(URI.create("http://localhost:" + port + "/api/v1/projects" + path))
                .header("Content-Type", "application/json")
                .header("Authorization", "Bearer " + token)
                .method(method, HttpRequest.BodyPublishers.ofString(body));
        if (delegation != null) request.header("X-DevLog-Delegation", delegation);
        return http.send(request.build(), HttpResponse.BodyHandlers.ofString());
    }

    private static String human(String subject) {
        return ISSUER.token(subject, "devlog-core");
    }

    private UUID project(String slug) {
        UUID id = UUID.randomUUID();
        jdbc.update("""
                insert into projects (id, name, slug, description, status, created_at, updated_at)
                values (?, ?, ?, '', 'ACTIVE', now(), now())""", id, slug, slug);
        return id;
    }

    private void member(UUID project, String principal, String role) {
        jdbc.update("insert into project_memberships (id, project_id, principal_id, role) values (?, ?, ?, ?)",
                UUID.randomUUID(), project, principal, role);
    }
}
