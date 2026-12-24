package com.hopeful117.devlogai.validation;

import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** V112 and V113 on a database that already holds decisions: nothing is rewritten, nothing is presented as verified. */
@Testcontainers
class ProposalDecisionIdentityMigrationPostgresTest {
    @Container
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    private final JdbcTemplate jdbc = new JdbcTemplate(new DriverManagerDataSource(
            POSTGRES.getJdbcUrl(), POSTGRES.getUsername(), POSTGRES.getPassword()));

    @Test
    void keepsExistingDecisionsAsLegacyAndConstrainsNewOnes() {
        migrate("111");
        UUID reviewer = UUID.randomUUID();
        UUID oldProposal = proposal();
        previousVersionInsert(oldProposal, reviewer);
        String before = jdbc.queryForObject("select to_jsonb(v)::text from validations v", String.class);

        migrate("112");

        assertThat(jdbc.queryForObject("""
                select (to_jsonb(v) - 'channel' - 'decided_by' - 'decided_by_kind')::text
                from validations v""", String.class)).isEqualTo(before);
        assertThat(jdbc.queryForMap("select channel, decided_by, decided_by_kind from validations"))
                .containsEntry("channel", "LEGACY")
                .containsEntry("decided_by", null)
                .containsEntry("decided_by_kind", null);

        // A Core restored to the previous version can still record a decision.
        UUID restored = proposal();
        previousVersionInsert(restored, reviewer);
        assertThat(jdbc.queryForObject("select channel from validations where proposal_id = ?",
                String.class, restored)).isEqualTo("LEGACY");

        insert("WEB", null, "owner", "HUMAN");
        refused("WEB", null, null, null);
        refused("WEB", null, "owner", null);
        refused("WEB", null, "", "HUMAN");
        refused("WEB", null, "agent", "AI_AGENT");
        refused("WEB", reviewer, "owner", "HUMAN");
        refused("LEGACY", null, null, null);
        refused("LEGACY", reviewer, "owner", "HUMAN");
        refused("OTHER", null, "owner", "HUMAN");
        refused("CLIENT_CONFIRMED", null, "agent", "AI_AGENT");

        String stored = "select jsonb_agg(to_jsonb(v) order by v.id)::text from validations v";
        String beforeV113 = jdbc.queryForObject(stored, String.class);
        migrate("113");
        assertThat(jdbc.queryForObject(stored, String.class)).isEqualTo(beforeV113);

        insert("CLIENT_CONFIRMED", null, "agent", "AI_AGENT");
        insert("WEB", null, "owner", "HUMAN");
        refused("CLIENT_CONFIRMED", null, "owner", "HUMAN");
        refused("CLIENT_CONFIRMED", null, "agent", null);
        refused("CLIENT_CONFIRMED", null, null, "AI_AGENT");
        refused("CLIENT_CONFIRMED", reviewer, "agent", "AI_AGENT");
        refused("WEB", null, "agent", "AI_AGENT");
    }

    private void migrate(String target) {
        Flyway.configure()
                .dataSource(POSTGRES.getJdbcUrl(), POSTGRES.getUsername(), POSTGRES.getPassword())
                .locations("classpath:db/migration").target(target).load().migrate();
    }

    private void refused(String channel, UUID validatedBy, String decidedBy, String kind) {
        assertThatThrownBy(() -> insert(channel, validatedBy, decidedBy, kind))
                .isInstanceOf(DataIntegrityViolationException.class)
                .hasMessageContaining("ck_validation_decision_identity");
    }

    private void insert(String channel, UUID validatedBy, String decidedBy, String kind) {
        jdbc.update("""
                insert into validations
                    (id, proposal_id, decision, validated_at, validated_by, channel, decided_by, decided_by_kind)
                values (?, ?, 'REJECTED', now(), ?, ?, ?, ?)
                """, UUID.randomUUID(), proposal(), validatedBy, channel, decidedBy, kind);
    }

    private void previousVersionInsert(UUID proposalId, UUID reviewer) {
        jdbc.update("""
                insert into validations (id, proposal_id, decision, validated_at, validated_by, comment)
                values (?, ?, 'ACCEPTED', now(), ?, 'ancienne')
                """, UUID.randomUUID(), proposalId, reviewer);
    }

    private UUID proposal() {
        UUID project = UUID.randomUUID();
        jdbc.update("""
                insert into projects (id, name, slug, description, status, created_at, updated_at)
                values (?, ?, ?, '', 'ACTIVE', now(), now())
                """, project, "Project " + project, "project-" + project);
        UUID analysis = UUID.randomUUID();
        jdbc.update("""
                insert into analyses (id, project_id, type, status, started_at, created_at, updated_at)
                values (?, ?, 'ARCHITECTURE_REVIEW', 'COMPLETED', now(), now(), now())
                """, analysis, project);
        UUID proposal = UUID.randomUUID();
        jdbc.update("""
                insert into validatable_proposals (id, project_id, analysis_id, type, status, payload, created_at)
                values (?, ?, ?, 'ENGINEERING_DECISION', 'PROPOSED', '{}'::jsonb, now())
                """, proposal, project, analysis);
        return proposal;
    }
}
