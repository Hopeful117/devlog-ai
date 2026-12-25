package com.hopeful117.devlogai.authorization;

import com.hopeful117.devlogai.ai.engine.client.AIEngineClient;
import com.hopeful117.devlogai.ai.engine.dto.DeliverableGenerationResponse;
import com.hopeful117.devlogai.collection.workspace.GitWorkspaceManager;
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
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

/**
 * Story 0307: signed tokens over real HTTP, through the OIDC filter chain, down to PostgreSQL, on the routes that
 * return analysis and knowledge content by another path than those of Story 0306. "secret" belongs to alice; bob
 * owns another project.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "devlog.security.mcp.actor-client-id=mcp-client",
        "devlog.security.mcp.agent-principal-id=agent",
        "devlog.security.mcp.agent-projects=agent-project"
})
@Testcontainers
class DerivedContentRouteAccessHttpIntegrationTest {
    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    private static final String CONTEXT_READ = "MCP_ENGINEERING_CONTEXT_READ";
    private static final String BASE = "a".repeat(40);
    private static final String COMMIT = "b".repeat(40);
    private static final LocalOidcIssuer ISSUER = new LocalOidcIssuer();
    private static final List<String> WRITTEN_TABLES = List.of("ai_tasks", "ai_interaction_traces",
            "generated_deliverables", "knowledge_events", "knowledge_relations", "validatable_proposals");

    @DynamicPropertySource
    static void oidc(DynamicPropertyRegistry registry) {
        registry.add("devlog.security.oidc.issuer-uri", ISSUER::uri);
        registry.add("devlog.security.oidc.audience", () -> "");
    }

    @AfterAll
    static void stopIssuer() {
        ISSUER.close();
    }

    /** The two effects that leave Core: a paid generation and a Git synchronization. */
    @MockitoBean
    private AIEngineClient engine;
    @MockitoBean
    private GitWorkspaceManager workspaces;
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
        for (Call call : secret.all()) {
            assertThat(send(call, null, null).statusCode()).as(call.toString()).isEqualTo(401);
        }
    }

    @Test
    void hidesProjectContentFromUsersOutsideTheProject() {
        for (String user : List.of("bob", "stranger")) {
            assertHidden(secret, human(user), null);
        }
        verifyNoInteractions(workspaces);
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
    void listsOnlyTheReadableRelationsOfASharedEntity() {
        relation(UUID.randomUUID(), other.project, secret.decision, secret.challenge, "BOB-RELATION");
        for (Call call : secret.relationsByEntity()) {
            assertThat(send(call, human("bob"), null).body()).contains("BOB-RELATION").doesNotContain("CONFIDENTIAL");
            assertThat(send(call, human("alice"), null).body()).contains("CONFIDENTIAL").doesNotContain("BOB-RELATION");
        }
    }

    @Test
    void doesNotResolveAFactThroughAnotherReadableAnalysis() {
        var response = send(Call.get("/evidence/resolve?mode=CURRENT&reference=fact:" + secret.fact
                + "&analysisId=" + other.analysis), human("bob"), null);
        assertThat(response.statusCode()).isEqualTo(404);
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

    @Test
    void reservesWritesForTheHumanProjectOwner() {
        assertNothingWritten(human("reader"), null, 404);
        assertNothingWritten(agent(), delegation("secret", CONTEXT_READ), 403);
        for (Call call : agentProject.writes()) {
            assertThat(send(call, agent(), null).statusCode()).as(call.toString()).isEqualTo(403);
        }
        verifyNoInteractions(engine);
    }

    @Test
    void letsTheProjectOwnerWrite() {
        when(engine.generateDeliverable(any())).thenReturn(new DeliverableGenerationResponse(
                "CREATED", "C", "v1", "a".repeat(64), "mock", "mock"));
        for (Call call : secret.writes()) {
            var response = send(call, human("alice"), null);
            assertThat(response.statusCode()).as(call + " " + response.body()).isBetween(200, 204);
        }
        verify(engine).generateDeliverable(any());
        assertThat(jdbc.queryForObject("select status from ai_tasks where id = ?", String.class, secret.createdTask))
                .isEqualTo("COMPLETED");
        assertThat(jdbc.queryForObject("select status from ai_tasks where id = ?", String.class,
                secret.processingTask)).isEqualTo("FAILED");
        assertThat(jdbc.queryForObject("select status from ai_tasks where id = ?", String.class,
                secret.awaitingTask)).isEqualTo("FAILED");
        assertThat(jdbc.queryForObject("select count(*) from knowledge_relations where id = ?", Integer.class,
                secret.relation)).isZero();
    }

    private void assertReadable(Fixture fixture, String token, String delegation) {
        assertSoftly(softly -> {
            for (Call call : fixture.reads()) {
                var response = send(call, token, delegation);
                softly.assertThat(response.statusCode()).as(call.toString()).isEqualTo(200);
                softly.assertThat(response.body()).as(call.toString()).contains("CONFIDENTIAL");
            }
            for (Call call : fixture.relationsByEntity()) {
                softly.assertThat(send(call, token, delegation).body()).as(call.toString()).contains("CONFIDENTIAL");
            }
        });
    }

    private void assertHidden(Fixture fixture, String token, String delegation) {
        assertSoftly(softly -> {
            for (Call call : fixture.reads()) {
                var response = send(call, token, delegation);
                softly.assertThat(response.statusCode()).as(call.toString()).isEqualTo(404);
                softly.assertThat(response.body()).as(call.toString()).doesNotContain("CONFIDENTIAL");
            }
            softly.assertThat(send(fixture.document(), token, delegation).statusCode()).as("document").isEqualTo(404);
            for (Call call : fixture.relationsByEntity()) {
                softly.assertThat(send(call, token, delegation).body()).as(call.toString()).isEqualTo("[]");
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
            softly.check(() -> verifyNoInteractions(engine));
        });
    }

    private List<Object> written() {
        List<Object> rows = new ArrayList<>();
        for (String table : WRITTEN_TABLES) {
            rows.addAll(jdbc.queryForList("select * from " + table + " order by id").stream()
                    .map(Object::toString).toList());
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
                values (?, 1, 1, 1, 0, 0, 1, 1, 0, 0, true, false, '{}', '{}', now())""", value.analysis);
        jdbc.update("""
                insert into project_profile_snapshots (id, project_id, analysis_id, profile_version,
                    renderer_version, generated_at, resolved_revisions, completeness_status, collection_complete,
                    truncated, warning_count, error_count, successful_collector_count,
                    collectors_with_warnings_count, failed_collector_count, sections, deterministic_summary,
                    source_observations, characteristic_count)
                values (?, ?, ?, 'v1', 'v1', now(), '{}', 'COMPLETE', true, false, 0, 0, 1, 0, 0, '[]',
                    'CONFIDENTIAL-PROFILE', '[]', 0)""", UUID.randomUUID(), value.project, value.analysis);
        task(value, value.createdTask, value.correlation, "CREATED");
        task(value, value.processingTask, UUID.randomUUID(), "PROCESSING");
        task(value, value.awaitingTask, value.awaitingCorrelation, "PROCESSING");
        jdbc.update("""
                insert into ai_interaction_traces (id, ai_task_id, analysis_id, correlation_id, attempt,
                    interaction_type, trace_level, provider, model_identifier, intent, intent_version,
                    prompt_version, started_at, completed_at, duration_ms, validation_status,
                    selected_knowledge_fingerprint, prompt_fingerprint, selected_fact_count,
                    selected_observation_count, selected_insight_count, selected_engineering_event_count,
                    grounding_fingerprint, user_prompt)
                values (?, ?, ?, ?, 1, 'GENERATION', 'FULL', 'mock', 'mock', 'i', 'v1', 'v1', now(), now(), 1,
                    'VALID', 'f', 'f', 0, 0, 0, 0, 'f', 'CONFIDENTIAL-PROMPT')""",
                UUID.randomUUID(), value.createdTask, value.analysis, value.correlation);
        UUID insightProposal = proposal(value, "INSIGHT");
        jdbc.update("""
                insert into insights (id, project_id, analysis_id, proposal_id, validation_id, type, severity,
                    title, content, created_at, updated_at)
                values (?, ?, ?, ?, ?, 'ARCHITECTURAL', 'INFO', 'CONFIDENTIAL-INSIGHT', 'C', now(), now())""",
                UUID.randomUUID(), value.project, value.analysis, insightProposal, validation(insightProposal));
        jdbc.update("""
                insert into generated_deliverables (id, project_id, analysis_id, type, audience, style, language,
                    title, content, prompt_version, prompt_digest, provider, model_identifier, generated_at)
                values (?, ?, ?, 'README', 'A', 'S', 'fr', 'CONFIDENTIAL-DELIVERABLE', 'C', 'v1', 'd', 'mock',
                    'mock', now())""", value.deliverable, value.project, value.analysis);
        jdbc.update("""
                insert into facts (id, analysis_id, type, content, source, detected_at)
                values (?, ?, 'TECHNOLOGY', 'CONFIDENTIAL-FACT', 's', now())""", value.fact, value.analysis);
        history(value);
        jdbc.update("""
                insert into decisions (id, project_id, title, context, choice, rationale, created_at, updated_at)
                values (?, ?, 'CONFIDENTIAL-DECISION', 'C', 'C', 'R', now(), now())""",
                value.decision, value.project);
        jdbc.update("""
                insert into challenges (id, project_id, title, created_at, updated_at)
                values (?, ?, 'CONFIDENTIAL-CHALLENGE', now(), now())""", value.challenge, value.project);
        jdbc.update("""
                insert into artifacts (id, project_id, name, type, created_at, updated_at)
                values (?, ?, 'CONFIDENTIAL-ARTIFACT', 'CODE', now(), now())""", value.artifact, value.project);
        jdbc.update("""
                insert into engineering_stories (id, project_id, story_number, title, status, created_at,
                    updated_at, completed_at)
                values (?, ?, 1, 'CONFIDENTIAL-STORY', 'COMPLETED', now(), now(), now())""",
                value.story, value.project);
        jdbc.update("""
                insert into knowledge_events (id, project_id, title, type, created_at, updated_at)
                values (?, ?, 'CONFIDENTIAL-KNOWLEDGE-EVENT', 'FEATURE', now(), now())""",
                value.knowledgeEvent, value.project);
        relation(value.relation, value.project, value.decision, value.challenge, "CONFIDENTIAL-RELATION");
        member(value, owner, "PROJECT_OWNER");
        return value;
    }

    private void history(Fixture value) {
        jdbc.update("""
                insert into sources (id, project_id, type, name, repository_url, created_at, updated_at)
                values (?, ?, 'GIT_REPOSITORY', 'git', 'https://example.invalid/repo.git', now(), now())""",
                value.source, value.project);
        UUID commit = UUID.randomUUID();
        jdbc.update("""
                insert into project_commits (id, project_id, source_id, commit_hash, committed_at, subject,
                    full_message, root_commit, merge_commit, files_changed, insertions, deletions, binary_files,
                    imported_at)
                values (?, ?, ?, ?, now(), 'CONFIDENTIAL-COMMIT', 'M', true, false, 1, 1, 0, 0, now())""",
                commit, value.project, value.source, COMMIT);
        jdbc.update("""
                insert into commit_changed_files (id, project_commit_id, change_type, new_path, binary_file,
                    insertions, deletions)
                values (?, ?, 'ADDED', 'a.txt', false, 1, 0)""", UUID.randomUUID(), commit);
        jdbc.update("""
                insert into analysis_evolution_scopes (analysis_id, project_id, source_id, context_version,
                    comparison_policy, base_commit, target_commit, target_committed_at, merge_commit)
                values (?, ?, ?, 'v1', 'FIRST_PARENT', ?, ?, now(), false)""",
                value.analysis, value.project, value.source, BASE, COMMIT);
        UUID proposal = proposal(value, "ENGINEERING_EVENT");
        jdbc.update("""
                insert into engineering_events (id, project_id, analysis_id, proposal_id, validation_id, source_id,
                    category, title, summary, significance, base_commit, target_commit, occurred_at, created_at)
                values (?, ?, ?, ?, ?, ?, 'BUG_RESOLUTION', 'CONFIDENTIAL-EVENT', 'S', 'S', ?, ?, now(), now())""",
                value.event, value.project, value.analysis, proposal, validation(proposal), value.source,
                BASE, COMMIT);
    }

    private void task(Fixture fixture, UUID id, UUID correlation, String status) {
        jdbc.update("""
                insert into ai_tasks (id, analysis_id, correlation_id, task_type, status, context_snapshot,
                    external_job_id, created_at)
                values (?, ?, ?, 'INSIGHT_GENERATION', ?, '{"note":"CONFIDENTIAL-CONTEXT"}', 'job', now())""",
                id, fixture.analysis, correlation, status);
    }

    private void relation(UUID id, UUID project, UUID decision, UUID challenge, String description) {
        jdbc.update("""
                insert into knowledge_relations (id, project_id, source_entity_type, source_entity_id,
                    target_entity_type, target_entity_id, relation_type, description, created_at)
                values (?, ?, 'DECISION', ?, 'CHALLENGE', ?, 'RESOLVES', ?, now())""",
                id, project, decision, challenge, description);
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

        static Call post(String path, String body) {
            return new Call("POST", path, body);
        }

        @Override
        public String toString() {
            return method + " " + path;
        }
    }

    private record Fixture(UUID project, UUID analysis, UUID createdTask, UUID correlation, UUID processingTask,
                           UUID awaitingTask, UUID awaitingCorrelation, UUID deliverable, UUID fact, UUID source,
                           UUID event, UUID decision, UUID challenge, UUID artifact, UUID story,
                           UUID knowledgeEvent, UUID relation) {
        static Fixture random() {
            return new Fixture(UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(),
                    UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(),
                    UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(),
                    UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID());
        }

        /** Reads whose body carries text that only the project may see. */
        List<Call> reads() {
            List<Call> calls = new ArrayList<>();
            for (String path : List.of("/ai-tasks/" + createdTask, "/ai-tasks/correlation/" + correlation,
                    "/ai-tasks/analysis/" + analysis, "/ai-interaction-traces/task/" + createdTask,
                    "/ai-interaction-traces/analysis/" + analysis, "/analyses/" + analysis + "/profile",
                    "/projects/" + project + "/latest-profile", "/deliverables/" + deliverable,
                    "/deliverables/project/" + project, "/deliverables/analysis/" + analysis,
                    "/knowledge-events/" + knowledgeEvent, "/knowledge-events/project/" + project,
                    "/knowledge-relations/" + relation, "/knowledge-relations/project/" + project,
                    "/projects/" + project + "/timeline")) {
                calls.add(Call.get(path));
            }
            for (String reference : List.of("analysis:" + analysis, "decision:" + decision, "event:" + event,
                    "challenge:" + challenge, "artifact:" + artifact, "story:" + story,
                    "git:" + source + ":" + COMMIT, "diff:" + source + ":" + COMMIT + ":a.txt",
                    "fact:" + fact + "&analysisId=" + analysis)) {
                calls.add(Call.get("/evidence/resolve?mode=CURRENT&reference=" + reference));
            }
            return calls;
        }

        /** Resolving a document synchronizes its Git source, so it is only used where it must be refused. */
        Call document() {
            return Call.get("/evidence/resolve?mode=CURRENT&reference=document:" + source + ":a.txt@" + COMMIT);
        }

        /** A list by entity has no project of its own: it is filtered, not refused. */
        List<Call> relationsByEntity() {
            return List.of(Call.get("/knowledge-relations/source/DECISION/" + decision),
                    Call.get("/knowledge-relations/target/CHALLENGE/" + challenge));
        }

        /** In an order the owner can follow. */
        List<Call> writes() {
            return List.of(
                    Call.post("/ai-tasks",
                            "{\"analysisId\":\"" + analysis + "\",\"taskType\":\"INSIGHT_GENERATION\"}"),
                    Call.post("/ai-tasks/" + createdTask + "/submit", "{\"externalJobId\":\"job\"}"),
                    Call.post("/ai-tasks/" + createdTask + "/start", ""),
                    Call.post("/ai-tasks/" + createdTask + "/complete", ""),
                    Call.post("/ai-tasks/" + processingTask + "/fail",
                            "{\"failureCode\":\"F\",\"failureMessage\":\"F\"}"),
                    Call.post("/ai/tasks/" + awaitingCorrelation + "/result", """
                            {"correlationId":"%s","externalJobId":"job","status":"FAILED",
                             "completedAt":"2026-07-21T20:00:00Z","proposals":[],
                             "error":{"code":"F","message":"F"}}""".formatted(awaitingCorrelation)),
                    Call.post("/deliverables", "{\"projectId\":\"" + project + "\",\"type\":\"README\","
                            + "\"audience\":\"A\",\"style\":\"S\",\"language\":\"fr\"}"),
                    Call.post("/knowledge-events",
                            "{\"projectId\":\"" + project + "\",\"type\":\"FEATURE\",\"title\":\"CREATED\"}"),
                    Call.post("/knowledge-relations", """
                            {"projectId":"%s","sourceEntityType":"CHALLENGE","sourceEntityId":"%s",
                             "targetEntityType":"DECISION","targetEntityId":"%s","relationType":"RELATES_TO"}"""
                            .formatted(project, challenge, decision)),
                    new Call("DELETE", "/knowledge-relations/" + relation, ""));
        }

        List<Call> all() {
            List<Call> calls = new ArrayList<>(reads());
            calls.add(document());
            calls.addAll(relationsByEntity());
            calls.addAll(writes());
            return calls;
        }
    }
}
