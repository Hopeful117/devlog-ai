package com.hopeful117.devlogai.installationsetting;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import com.hopeful117.devlogai.storycontextanalysis.usecase.StoryContextOutputTokenCeiling;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

@SpringBootTest(properties = {
        "devlog.installation-id=devlog-0123456789abcdef",
        "devlog.security.oidc.issuer-uri=",
        "devlog.security.mcp.agent-principal-id=mcp-agent",
        "devlog.security.mcp.project-administration-enabled=true",
        "story-context.output-token-ceiling=2500"
})
@Testcontainers
class StoryContextAllowancePostgresIntegrationTest {
    private static final String INSTALLATION = "devlog-0123456789abcdef";

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    @Autowired
    private JdbcTemplate db;
    @Autowired
    private StoryContextAllowanceStore store;
    @Autowired
    private StoryContextOutputTokenCeiling ceiling;
    @Autowired
    private StoryContextAllowanceService service;

    @Test
    void storedValueGovernsAndHistoryCannotBeRewritten() {
        AuthenticatedPrincipal agent = new AuthenticatedPrincipal("mcp-agent", PrincipalKind.AI_AGENT, "issuer",
                "claude-client", null, null, null);
        assertThat(ceiling.resolve().value()).isEqualTo(2500);
        assertThat(service.view(agent).source()).isEqualTo("CONFIGURED");

        service.changeAfterClientConfirmation(new AllowanceChangeRequest(6000, 2500), agent);

        assertThat(ceiling.resolve().value()).isEqualTo(6000);
        assertThat(service.view(agent).source()).isEqualTo("STORED");
        assertThat(store.history()).singleElement().satisfies(change -> {
            assertThat(change.oldValue()).isEqualTo(2500);
            assertThat(change.newValue()).isEqualTo(6000);
            assertThat(change.actorPrincipalId()).isEqualTo("mcp-agent");
            assertThat(change.actorClientId()).isEqualTo("claude-client");
            assertThat(change.actorKind()).isEqualTo("CLIENT_CONFIRMED");
            assertThat(change.changedAt()).isNotNull();
        });
        assertThatThrownBy(() -> service.changeAfterClientConfirmation(
                new AllowanceChangeRequest(8000, 2500), agent)).isInstanceOf(ConflictException.class);
        assertThatThrownBy(() -> db.update("UPDATE story_context_allowance_changes SET new_value = 300"))
                .isInstanceOf(DataAccessException.class);
        assertThatThrownBy(() -> db.update("DELETE FROM story_context_allowance_changes"))
                .isInstanceOf(DataAccessException.class);
    }

    @Test
    void readsTheActiveOperatorEnrollment() {
        db.update("""
                INSERT INTO personal_installation_operator_enrollments
                    (operation_id, installation_id, issuer, operator_subject, enrollment_mode, state,
                     approved_by_subject)
                VALUES (?, ?, 'issuer', 'owner', 'FRESH_BOOTSTRAP', 'ACTIVE', 'owner')
                """, UUID.randomUUID(), INSTALLATION);

        assertThat(store.isActiveOperator(INSTALLATION, "issuer", "owner")).isTrue();
        assertThat(store.isActiveOperator(INSTALLATION, "other", "owner")).isFalse();
        assertThat(store.isActiveOperator(INSTALLATION, "issuer", "someone")).isFalse();
        assertThat(store.isActiveOperator("another", "issuer", "owner")).isFalse();
    }
}
