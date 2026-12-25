package com.hopeful117.devlogai.proposal;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.McpDelegationGrantService;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.nimbusds.jose.JOSEException;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.crypto.RSASSASigner;
import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.RSAKey;
import com.nimbusds.jose.jwk.gen.RSAKeyGenerator;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.SignedJWT;
import com.sun.net.httpserver.HttpServer;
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

import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;
import java.util.List;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.SoftAssertions.assertSoftly;

/**
 * Story 0305: signed tokens over real HTTP, through the OIDC filter chain, down to PostgreSQL.
 * "secret" belongs to alice; bob owns another project and must learn nothing about it.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "devlog.security.mcp.actor-client-id=mcp-client",
        "devlog.security.mcp.agent-principal-id=agent",
        "devlog.security.mcp.agent-projects=agent-project",
        "devlog.security.mcp.client-decision-projects=agent-project,secret"
})
@Testcontainers
class ProposalProjectAccessHttpIntegrationTest {
    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    private static final String CONTEXT_READ = "MCP_ENGINEERING_CONTEXT_READ";
    private static final RSAKey KEY = key();
    private static final HttpServer ISSUER = issuer();

    @DynamicPropertySource
    static void oidc(DynamicPropertyRegistry registry) {
        registry.add("devlog.security.oidc.issuer-uri", ProposalProjectAccessHttpIntegrationTest::issuerUri);
        registry.add("devlog.security.oidc.audience", () -> "");
    }

    @AfterAll
    static void stopIssuer() {
        ISSUER.stop(0);
    }

    @Autowired
    private JdbcTemplate jdbc;
    @Autowired
    private McpDelegationGrantService delegations;
    @Value("${local.server.port}")
    private int port;

    private final HttpClient http = HttpClient.newHttpClient();
    private Fixture secret;
    private Fixture other;
    private Fixture agentProject;

    @BeforeEach
    void projects() {
        jdbc.execute("truncate projects cascade");
        secret = fixture("secret", "alice");
        other = fixture("other", "bob");
        agentProject = fixture("agent-project", "alice");
        member(secret, "reader", "PROJECT_READER");
    }

    @Test
    void refusesEveryRouteWithoutAToken() {
        for (String path : secret.reads()) {
            assertThat(get(path, null, null).statusCode()).as(path).isEqualTo(401);
        }
        assertThat(create(secret.project, secret.analysis, null, null).statusCode()).isEqualTo(401);
        assertThat(count()).isEqualTo(3);
    }

    @Test
    void hidesProposalsAndTheirEvidenceFromUsersOutsideTheProject() {
        for (String user : List.of("bob", "stranger")) {
            assertHidden(secret, human(user), null);
        }
    }

    @Test
    void answersTheSameForAForbiddenAndAnUnknownIdentifier() {
        List<String> forbidden = secret.reads();
        List<String> unknown = new Fixture(UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(),
                UUID.randomUUID()).reads();
        for (int i = 0; i < forbidden.size(); i++) {
            assertThat(shape(get(forbidden.get(i), human("bob"), null))).as(forbidden.get(i))
                    .isEqualTo(shape(get(unknown.get(i), human("bob"), null)));
        }
    }

    @Test
    void letsReadersAndOwnersReadProposalsAndReviewEvidence() {
        for (String user : List.of("alice", "reader")) {
            assertReadable(secret, human(user), null);
        }
    }

    @Test
    void limitsTheAgentToItsReadProjectsWhateverItsDecisionProjects() {
        assertReadable(agentProject, agent(), null);
        assertHidden(secret, agent(), null);
    }

    @Test
    void limitsADelegationToItsProjectAndScope() {
        assertReadable(secret, agent(), delegation("secret", CONTEXT_READ));
        assertHidden(secret, agent(), delegation("agent-project", CONTEXT_READ));
        assertHidden(secret, agent(), delegation("secret", "MCP_STORY_AGENT_EXECUTE"));
        for (String path : secret.reads()) {
            assertThat(get(path, agent(), "forged").statusCode()).as(path).isEqualTo(401);
        }
    }

    @Test
    void createsAProposalForTheOwnerAndTheAgentOnItsProjects() {
        assertThat(create(secret.project, secret.analysis, human("bob"), null).statusCode()).isEqualTo(404);
        assertThat(create(secret.project, secret.analysis, human("reader"), null).statusCode()).isEqualTo(404);
        // A project enabled for the agent's decisions, but not open to the agent.
        assertThat(create(secret.project, secret.analysis, agent(), null).statusCode()).isEqualTo(404);
        assertThat(create(agentProject.project, secret.analysis, agent(), null).statusCode()).isEqualTo(404);
        assertThat(create(secret.project, secret.analysis, agent(), delegation("secret", CONTEXT_READ))
                .statusCode()).isEqualTo(403);
        assertThat(count()).isEqualTo(3);

        assertThat(create(secret.project, secret.analysis, human("alice"), null).statusCode()).isEqualTo(201);
        assertThat(create(agentProject.project, agentProject.analysis, agent(), null).statusCode()).isEqualTo(201);
        assertThat(count()).isEqualTo(5);
    }

    @Test
    void refusesToCreateAProposalOnAnAnalysisOfAnotherProject() {
        var foreign = create(other.project, secret.analysis, human("bob"), null);
        var unknown = create(other.project, UUID.randomUUID(), human("bob"), null);

        assertThat(foreign.statusCode()).isEqualTo(404);
        assertThat(shape(foreign)).isEqualTo(shape(unknown));
        assertThat(count()).isEqualTo(3);
    }

    private void assertReadable(Fixture fixture, String token, String delegation) {
        for (String path : fixture.reads()) {
            assertThat(get(path, token, delegation).statusCode()).as(path).isEqualTo(200);
        }
        assertThat(get(fixture.review(), token, delegation).body()).contains("CONFIDENTIAL-TITLE", "CONFIDENTIAL-FACT");
    }

    private void assertHidden(Fixture fixture, String token, String delegation) {
        assertSoftly(softly -> {
            for (String path : fixture.reads()) {
                var response = get(path, token, delegation);
                softly.assertThat(response.statusCode()).as(path).isEqualTo(404);
                softly.assertThat(response.body()).as(path)
                        .contains("ENTITY_NOT_FOUND").doesNotContain("CONFIDENTIAL");
            }
        });
    }

    /** Status and body without what legitimately varies: identifiers and time. */
    private static String shape(HttpResponse<String> response) {
        return response.statusCode() + response.body()
                .replaceAll("[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", "ID")
                .replaceAll("\"timestamp\":\"[^\"]*\"", "TIME");
    }

    private HttpResponse<String> get(String path, String token, String delegation) {
        return send(HttpRequest.newBuilder().GET(), path, token, delegation);
    }

    private HttpResponse<String> create(UUID project, UUID analysis, String token, String delegation) {
        String body = """
                {"projectId":"%s","analysisId":"%s","type":"INSIGHT","payload":{"title":"New"}}"""
                .formatted(project, analysis);
        return send(HttpRequest.newBuilder().header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(body)), "/proposals", token, delegation);
    }

    private HttpResponse<String> send(HttpRequest.Builder request, String path, String token, String delegation) {
        request.uri(URI.create("http://localhost:" + port + "/api/v1" + path));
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
        return delegations.issue(new AuthenticatedPrincipal("alice", PrincipalKind.HUMAN, issuerUri()),
                slug, List.of(scope), 300L).token();
    }

    private static String human(String subject) {
        return token(subject, "devlog-core");
    }

    private static String agent() {
        return token("service-account-mcp", "mcp-client");
    }

    private static String token(String subject, String client) {
        try {
            SignedJWT jwt = new SignedJWT(new JWSHeader.Builder(JWSAlgorithm.RS256).keyID(KEY.getKeyID()).build(),
                    new JWTClaimsSet.Builder().subject(subject).issuer(issuerUri()).claim("azp", client)
                            .issueTime(new Date()).expirationTime(Date.from(Instant.now().plusSeconds(300))).build());
            jwt.sign(new RSASSASigner(KEY));
            return jwt.serialize();
        } catch (JOSEException failure) {
            throw new IllegalStateException(failure);
        }
    }

    private static RSAKey key() {
        try {
            return new RSAKeyGenerator(2048).keyID("test").generate();
        } catch (JOSEException failure) {
            throw new IllegalStateException(failure);
        }
    }

    private static String issuerUri() {
        return "http://localhost:" + ISSUER.getAddress().getPort();
    }

    private static HttpServer issuer() {
        try {
            HttpServer server = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0);
            String uri = "http://localhost:" + server.getAddress().getPort();
            respond(server, "/.well-known/openid-configuration", """
                    {"issuer":"%s","jwks_uri":"%s/jwks","subject_types_supported":["public"]}"""
                    .formatted(uri, uri));
            respond(server, "/jwks", new JWKSet(KEY.toPublicJWK()).toString());
            server.start();
            return server;
        } catch (IOException failure) {
            throw new IllegalStateException(failure);
        }
    }

    private static void respond(HttpServer server, String path, String json) {
        server.createContext(path, exchange -> {
            byte[] body = json.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, body.length);
            try (var out = exchange.getResponseBody()) {
                out.write(body);
            }
        });
    }

    private int count() {
        return jdbc.queryForObject("select count(*) from validatable_proposals", Integer.class);
    }

    private void member(Fixture fixture, String principal, String role) {
        jdbc.update("insert into project_memberships (id, project_id, principal_id, role) values (?, ?, ?, ?)",
                UUID.randomUUID(), fixture.project, principal, role);
    }

    private Fixture fixture(String slug, String owner) {
        var value = new Fixture(UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID());
        UUID fact = UUID.randomUUID();
        jdbc.update("""
                insert into projects (id, name, slug, description, status, created_at, updated_at)
                values (?, ?, ?, '', 'ACTIVE', now(), now())""", value.project, slug, slug);
        jdbc.update("""
                insert into analyses (id, project_id, type, status, intent_id, intent_version,
                    started_at, completed_at, created_at, updated_at)
                values (?, ?, 'ARCHITECTURE_REVIEW', 'COMPLETED', 'architecture-overview', 'v1',
                    now(), now(), now(), now())""", value.analysis, value.project);
        jdbc.update("""
                insert into facts (id, analysis_id, type, content, source, detected_at)
                values (?, ?, 'TECHNOLOGY', 'CONFIDENTIAL-FACT', 'pom.xml', now())""", fact, value.analysis);
        jdbc.update("""
                insert into validatable_proposals (id, project_id, analysis_id, type, status, payload,
                    confidence, supporting_fact_ids, created_at)
                values (?, ?, ?, 'INSIGHT', 'PROPOSED', cast(? as jsonb), 0.8, cast(? as jsonb), now())""",
                value.proposal, value.project, value.analysis,
                "{\"insightType\":\"ARCHITECTURE_DESCRIPTION\",\"title\":\"CONFIDENTIAL-TITLE\","
                        + "\"summary\":\"CONFIDENTIAL-SUMMARY\",\"rationale\":\"R\"}",
                "[\"" + fact + "\"]");
        jdbc.update("""
                insert into validations (id, proposal_id, decision, comment, validated_by, validated_at, channel)
                values (?, ?, 'REJECTED', 'CONFIDENTIAL-COMMENT', ?, now(), 'LEGACY')""",
                value.validation, value.proposal, UUID.randomUUID());
        member(value, owner, "PROJECT_OWNER");
        return value;
    }

    private record Fixture(UUID project, UUID analysis, UUID proposal, UUID validation) {
        String review() {
            return "/analyses/" + analysis + "/proposal-review";
        }

        /** Every route that returns proposal content, evidence or decisions. */
        List<String> reads() {
            return List.of("/proposals/" + proposal, "/proposals/project/" + project,
                    "/proposals/analysis/" + analysis, review(), "/analyses/" + analysis + "/result",
                    "/projects/" + project + "/state", "/validations/" + validation,
                    "/validations/proposal/" + proposal);
        }
    }
}
