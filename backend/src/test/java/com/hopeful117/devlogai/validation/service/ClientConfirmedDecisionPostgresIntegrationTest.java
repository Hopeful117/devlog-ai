package com.hopeful117.devlogai.validation.service;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.insight.entity.InsightSeverity;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import com.hopeful117.devlogai.validation.dto.request.ClientDecisionBatchRequest;
import com.hopeful117.devlogai.validation.dto.request.ClientDecisionRequest;
import com.hopeful117.devlogai.validation.entity.DecisionChannel;
import com.hopeful117.devlogai.validation.entity.ValidationDecision;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.jdbc.core.JdbcTemplate;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.util.Arrays;
import java.util.List;
import java.util.UUID;

import static com.hopeful117.devlogai.validation.entity.ValidationDecision.ACCEPTED;
import static com.hopeful117.devlogai.validation.entity.ValidationDecision.REJECTED;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

@SpringBootTest(properties = {
        "devlog.security.mcp.agent-principal-id=agent",
        "devlog.security.mcp.agent-projects=enabled,read-only",
        "devlog.security.mcp.client-decision-projects=enabled"
})
@Testcontainers
class ClientConfirmedDecisionPostgresIntegrationTest {
    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    private static final AuthenticatedPrincipal AGENT = new AuthenticatedPrincipal(
            "agent", PrincipalKind.AI_AGENT, "issuer", "mcp-client", null, null, null);
    private static final String INSIGHT = """
            {"insightType":"ARCHITECTURE_DESCRIPTION","title":"%s","summary":"S","rationale":"R"}""";
    private static final String DECISION = """
            {"title":"D","context":"C","choice":"X","rationale":"R"}""";

    @Autowired
    private JdbcTemplate jdbc;
    @Autowired
    private ClientConfirmedDecisionService service;

    private UUID project;

    @BeforeEach
    void emptyProjects() {
        jdbc.execute("truncate projects cascade");
        project = project("enabled");
    }

    @Test
    void recordsAConfirmedBatchAsTheAgentAndPromotesItsAcceptances() {
        UUID insight = proposal(project, "INSIGHT", INSIGHT.formatted("Title"));
        UUID decision = proposal(project, "ENGINEERING_DECISION", DECISION);
        UUID rejected = proposal(project, "CHALLENGE", "{}");
        ClientDecisionRequest[] batch = {
                new ClientDecisionRequest(insight, ACCEPTED, "why", InsightSeverity.WARNING, null),
                decide(decision, ACCEPTED), decide(rejected, REJECTED)};

        var preview = service.preview(project, request(false, batch), AGENT);

        assertThat(preview.projectSlug()).isEqualTo("enabled");
        assertThat(preview.proposals()).extracting("title").containsExactly("Title", "D", null);
        assertNothingRecorded();

        var result = service.submit(project, confirmed(batch), AGENT);

        assertThat(result.decisions()).hasSize(3).allSatisfy(value -> {
            assertThat(value.channel()).isEqualTo(DecisionChannel.CLIENT_CONFIRMED);
            assertThat(value.decidedBy()).isEqualTo("agent");
            assertThat(value.validatedBy()).isNull();
        });
        assertThat(count("insights")).isEqualTo(1);
        assertThat(count("decisions")).isEqualTo(1);
        assertThat(status(insight)).isEqualTo("ACCEPTED");
        assertThat(status(rejected)).isEqualTo("REJECTED");

        // After a lost response, sending the batch again decides nothing twice.
        assertThatThrownBy(() -> service.submit(project, request(true, batch), AGENT))
                .isInstanceOf(ProposalBatchRefusedException.class).hasMessageContaining("already been decided");
        assertThat(count("validations")).isEqualTo(3);
    }

    @Test
    void refusesEveryoneButTheAgentOnAnEnabledProject() {
        UUID proposal = proposal(project, "CHALLENGE", "{}");
        UUID readOnly = project("read-only");
        UUID other = proposal(readOnly, "CHALLENGE", "{}");
        AuthenticatedPrincipal human = new AuthenticatedPrincipal("owner", PrincipalKind.HUMAN, "issuer");
        jdbc.update("insert into project_memberships (id, project_id, principal_id, role) "
                + "values (?, ?, 'owner', 'PROJECT_OWNER')", UUID.randomUUID(), project);

        forbidden(project, human, proposal);
        forbidden(readOnly, AGENT, other);
        forbidden(UUID.randomUUID(), AGENT, proposal);
        assertNothingRecorded();
    }

    @Test
    void refusesABatchWithoutConfirmationOrWithDifferentContent() {
        UUID first = proposal(project, "CHALLENGE", "{\"title\":\"A\"}");
        UUID second = proposal(project, "CHALLENGE", "{\"title\":\"B\"}");
        var shown = confirmed(decide(first, REJECTED), decide(second, REJECTED));

        assertThatThrownBy(() -> service.submit(project,
                new ClientDecisionBatchRequest(false, shown.decisions()), AGENT))
                .isInstanceOf(ConflictException.class).hasMessageContaining("not confirmed");
        assertThatThrownBy(() -> service.submit(project,
                request(true, decide(first, REJECTED)), AGENT))
                .hasMessageContaining(first.toString()).hasMessageContaining("not the content that was shown");

        jdbc.update("update validatable_proposals set payload = '{\"title\":\"C\"}'::jsonb where id = ?", second);
        assertThatThrownBy(() -> service.submit(project, shown, AGENT))
                .isInstanceOf(ProposalBatchRefusedException.class)
                .hasMessageContaining(second.toString()).hasMessageContaining("not the content that was shown");
        assertNothingRecorded();
    }

    @Test
    void undoesTheWholeBatchWhenALaterProposalFailsToBePromoted() {
        UUID accepted = proposal(project, "ENGINEERING_DECISION", DECISION);
        UUID first = proposal(project, "INSIGHT", INSIGHT.formatted("Same"));
        UUID duplicate = proposal(project, "INSIGHT", INSIGHT.formatted("Same"));
        var batch = confirmed(decide(accepted, ACCEPTED),
                new ClientDecisionRequest(first, ACCEPTED, null, InsightSeverity.INFO, null),
                new ClientDecisionRequest(duplicate, ACCEPTED, null, InsightSeverity.INFO, null));

        assertThatThrownBy(() -> service.submit(project, batch, AGENT))
                .isInstanceOf(ProposalBatchRefusedException.class)
                .hasMessageContaining(duplicate.toString()).hasMessageContaining("duplicate trusted knowledge");
        assertNothingRecorded();

        UUID incomplete = proposal(project, "ENGINEERING_DECISION", "{\"title\":\"Without a choice\"}");
        var second = confirmed(decide(accepted, ACCEPTED), decide(incomplete, ACCEPTED));
        assertThatThrownBy(() -> service.submit(project, second, AGENT))
                .isInstanceOf(ProposalBatchRefusedException.class)
                .hasMessageContaining(incomplete.toString()).hasMessageContaining("cannot be stored");
        assertNothingRecorded();
    }

    @Test
    void refusesUndecidableProposalsBeforeAskingForAConfirmation() {
        UUID insight = proposal(project, "INSIGHT", INSIGHT.formatted("Title"));
        UUID challenge = proposal(project, "CHALLENGE", "{}");
        UUID foreign = proposal(project("read-only"), "CHALLENGE", "{}");

        previewRefused("does not exist in this project", decide(foreign, REJECTED));
        previewRefused("does not exist in this project", decide(UUID.randomUUID(), REJECTED));
        previewRefused("more than once", decide(challenge, REJECTED), decide(challenge, REJECTED));
        previewRefused("can only be rejected", decide(challenge, ACCEPTED));
        previewRefused("requires a severity", decide(insight, ACCEPTED));
        previewRefused("only applies to an accepted insight",
                new ClientDecisionRequest(insight, REJECTED, null, InsightSeverity.INFO, null));
    }

    private void previewRefused(String reason, ClientDecisionRequest... batch) {
        assertThatThrownBy(() -> service.preview(project, request(false, batch), AGENT))
                .isInstanceOf(ProposalBatchRefusedException.class).hasMessageContaining(reason);
    }

    private void forbidden(UUID projectId, AuthenticatedPrincipal principal, UUID proposal) {
        assertThatThrownBy(() -> service.preview(projectId, request(false, decide(proposal, REJECTED)), principal))
                .isInstanceOf(ProposalDecisionForbiddenException.class);
        assertThatThrownBy(() -> service.submit(projectId, request(true, decide(proposal, REJECTED)), principal))
                .isInstanceOf(ProposalDecisionForbiddenException.class);
    }

    private void assertNothingRecorded() {
        assertThat(count("validations") + count("insights") + count("decisions")).isZero();
        assertThat(jdbc.queryForObject("select count(*) from validatable_proposals where status <> 'PROPOSED'",
                Integer.class)).isZero();
    }

    /** The batch with the digests a preview returns, as the MCP server sends it after the dialog. */
    private ClientDecisionBatchRequest confirmed(ClientDecisionRequest... batch) {
        var shown = service.preview(project, request(false, batch), AGENT).proposals();
        return new ClientDecisionBatchRequest(true, java.util.stream.IntStream.range(0, batch.length)
                .mapToObj(i -> new ClientDecisionRequest(batch[i].proposalId(), batch[i].decision(),
                        batch[i].comment(), batch[i].insightSeverity(), shown.get(i).contentDigest()))
                .toList());
    }

    private static ClientDecisionBatchRequest request(boolean confirmed, ClientDecisionRequest... batch) {
        return new ClientDecisionBatchRequest(confirmed, List.copyOf(Arrays.asList(batch)));
    }

    private static ClientDecisionRequest decide(UUID proposal, ValidationDecision decision) {
        return new ClientDecisionRequest(proposal, decision, null, null, null);
    }

    private int count(String table) {
        return jdbc.queryForObject("select count(*) from " + table, Integer.class);
    }

    private String status(UUID proposal) {
        return jdbc.queryForObject("select status from validatable_proposals where id = ?", String.class, proposal);
    }

    private UUID project(String slug) {
        UUID id = UUID.randomUUID();
        jdbc.update("""
                insert into projects (id, name, slug, description, status, created_at, updated_at)
                values (?, ?, ?, '', 'ACTIVE', now(), now())""", id, slug, slug);
        return id;
    }

    private UUID proposal(UUID projectId, String type, String payload) {
        UUID analysis = UUID.randomUUID();
        jdbc.update("""
                insert into analyses (id, project_id, type, status, started_at, created_at, updated_at)
                values (?, ?, 'ARCHITECTURE_REVIEW', 'COMPLETED', now(), now(), now())""", analysis, projectId);
        UUID id = UUID.randomUUID();
        jdbc.update("""
                insert into validatable_proposals
                    (id, project_id, analysis_id, type, status, payload, confidence, created_at)
                values (?, ?, ?, ?, 'PROPOSED', cast(? as jsonb), 0.8, now())""",
                id, projectId, analysis, type, payload);
        return id;
    }
}
