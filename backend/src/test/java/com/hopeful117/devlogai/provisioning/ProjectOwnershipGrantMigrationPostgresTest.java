package com.hopeful117.devlogai.provisioning;

import org.junit.jupiter.api.Test;
import org.postgresql.ds.PGSimpleDataSource;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.nio.charset.StandardCharsets;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** V107 -> V109 on a database that already holds authoritative project data and recovery receipts. */
@Testcontainers
class ProjectOwnershipGrantMigrationPostgresTest {
    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17");
    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final String ISSUER = FirstProjectCommand.ISSUER;

    @Test
    void v110AddsProspectiveBaselineWithoutChangingExistingOwnershipData() throws Exception {
        PGSimpleDataSource dataSource = new PGSimpleDataSource();
        dataSource.setUrl(POSTGRES.getJdbcUrl());
        dataSource.setUser(POSTGRES.getUsername());
        dataSource.setPassword(POSTGRES.getPassword());
        JdbcTemplate db = new JdbcTemplate(dataSource);
        db.execute("DROP SCHEMA public CASCADE");
        db.execute("CREATE SCHEMA public");
        db.execute("DROP SCHEMA IF EXISTS devlog_installation CASCADE");
        db.execute("CREATE SCHEMA devlog_installation");
        db.execute("CREATE TABLE devlog_installation.identity (singleton boolean PRIMARY KEY, installation_id text, issuer text)");
        db.update("INSERT INTO devlog_installation.identity VALUES (true, ?, ?)", INSTALLATION, ISSUER);

        var base = new ResourceDatabasePopulator();
        base.addScripts(new ClassPathResource("db/migration/V1__create_projects_table.sql"),
                new ClassPathResource("db/migration/V54__create_project_memberships.sql"));
        base.execute(dataSource);
        db.execute(script("db/migration/V106__record_standalone_first_project.sql"));
        db.execute(script("db/migration/V107__record_project_owner_recoveries.sql"));

        // Representative authoritative data written under V107, before the upgrade.
        UUID owned = UUID.randomUUID();
        UUID unowned = UUID.randomUUID();
        db.update("INSERT INTO projects (id, name, slug, status, created_at, updated_at) "
                + "VALUES (?, 'Owned', 'owned', 'ACTIVE', now(), now())", owned);
        db.update("INSERT INTO projects (id, name, slug, status, created_at, updated_at) "
                + "VALUES (?, 'Unowned', 'unowned', 'ACTIVE', now(), now())", unowned);
        UUID ownerMembership = UUID.randomUUID();
        UUID readerMembership = UUID.randomUUID();
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) "
                + "VALUES (?, 'owner-subject', ?, 'PROJECT_OWNER')", ownerMembership, owned);
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) "
                + "VALUES (?, 'reader-subject', ?, 'PROJECT_READER')", readerMembership, unowned);
        UUID recovery = UUID.randomUUID();
        db.update("INSERT INTO project_owner_recoveries (operation_id, plan_sha256, installation_id, issuer, destination_subject) "
                + "VALUES (?, ?, ?, ?, 'dest')", recovery, "c".repeat(64), INSTALLATION, ISSUER);
        String receiptBefore = db.queryForObject(
                "SELECT row_to_json(s)::text FROM standalone_first_project s", String.class);

        db.execute(script("db/migration/V108__record_project_ownership_grants.sql"));
        db.execute(script("db/migration/V109__govern_personal_operator_additive_owner_recovery.sql"));
        db.execute(script("db/migration/V110__record_prospective_installation_baselines.sql"));

        // Existing data is unchanged by the upgrade.
        assertEquals("Owned", db.queryForObject("SELECT name FROM projects WHERE id = ?", String.class, owned));
        assertEquals("Unowned", db.queryForObject("SELECT name FROM projects WHERE id = ?", String.class, unowned));
        assertEquals("owner-subject", db.queryForObject(
                "SELECT principal_id FROM project_memberships WHERE id = ?", String.class, ownerMembership));
        assertEquals("PROJECT_READER", db.queryForObject(
                "SELECT role FROM project_memberships WHERE id = ?", String.class, readerMembership));
        assertEquals(receiptBefore, db.queryForObject(
                "SELECT row_to_json(s)::text FROM standalone_first_project s", String.class));
        assertEquals(1, db.queryForObject("SELECT count(*) FROM project_owner_recoveries", Integer.class));
        // The new grant schema exists and starts empty.
        assertEquals(0, db.queryForObject("SELECT count(*) FROM project_ownership_grants", Integer.class));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM project_ownership_grant_changes", Integer.class));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM prospective_installation_baselines", Integer.class));
        assertEquals(0, db.queryForObject(
                "SELECT count(*) FROM exceptional_installation_recovery_authorizations", Integer.class));

        // The personal operator must be durably enrolled before an authorization can refer to it.
        UUID enrollment = UUID.randomUUID();
        db.update("""
                INSERT INTO personal_installation_operator_enrollments
                    (operation_id, installation_id, issuer, operator_subject, enrollment_mode, state,
                     approved_by_subject)
                VALUES (?, ?, ?, 'human-subject', 'LEGACY_EXCEPTIONAL', 'ACTIVE', 'human-subject')
                """, enrollment, INSTALLATION, ISSUER);
        db.update("""
                INSERT INTO personal_installation_operator_events
                    (event_id, operation_id, event_type, actor_subject)
                VALUES (?, ?, 'ENROLLED', 'human-subject')
                """, UUID.randomUUID(), enrollment);
        assertThrows(RuntimeException.class, () -> db.update("""
                INSERT INTO personal_installation_operator_enrollments
                    (operation_id, installation_id, issuer, operator_subject, enrollment_mode, state,
                     approved_by_subject)
                VALUES (?, ?, ?, 'other-subject', 'LEGACY_EXCEPTIONAL', 'ACTIVE', 'other-subject')
                """, UUID.randomUUID(), INSTALLATION, ISSUER));

        UUID authorization = UUID.randomUUID();
        UUID recoveryOperation = UUID.randomUUID();
        String recoveryPlan = "d".repeat(64);
        String capabilityHash = "e".repeat(64);
        db.update("""
                INSERT INTO ownership_recovery_authorizations
                    (authorization_id, operation_id, installation_id, issuer, project_id,
                     beneficiary_subject, approver_subject, operator_enrollment_operation_id,
                     protection_reference, protection_evidence_sha256, plan_sha256, capability_sha256,
                     state, expires_at)
                VALUES (?, ?, ?, ?, ?, 'beneficiary-subject', 'human-subject', ?, ?, ?,
                        ?, ?, 'ISSUED', now() + interval '10 minutes')
                """, authorization, recoveryOperation, INSTALLATION, ISSUER, owned, enrollment,
                UUID.randomUUID(), "f".repeat(64), recoveryPlan, capabilityHash);
        db.update("""
                INSERT INTO ownership_recovery_authorization_events
                    (event_id, authorization_id, event_type, actor_subject)
                VALUES (?, ?, 'ISSUED', 'human-subject')
                """, UUID.randomUUID(), authorization);

        // A recovery grant is distinct from V108 assignment and is additive-only.
        UUID additiveOperation = UUID.randomUUID();
        UUID additiveMembership = UUID.randomUUID();
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) "
                + "VALUES (?, 'beneficiary-subject', ?, 'PROJECT_OWNER')", additiveMembership, owned);
        db.update("""
                INSERT INTO project_ownership_grants
                    (operation_id, grant_kind, destination_principal_id, actor_principal_id, actor_kind,
                     plan_sha256, installation_id, issuer, approver_principal_id, authorization_id)
                VALUES (?, 'ADDITIVE_RECOVERY', 'beneficiary-subject', 'human-subject',
                        'PERSONAL_OPERATOR', ?, ?, ?, 'human-subject', ?)
                """, additiveOperation, recoveryPlan, INSTALLATION, ISSUER, authorization);
        db.update("""
                INSERT INTO project_ownership_grant_changes
                    (operation_id, project_id, membership_id, action, previous_role)
                VALUES (?, ?, ?, 'INSERTED', NULL)
                """, additiveOperation, owned, additiveMembership);
        assertThrows(RuntimeException.class, () -> db.update("""
                INSERT INTO project_ownership_grant_changes
                    (operation_id, project_id, membership_id, action, previous_role)
                VALUES (?, ?, ?, 'PROMOTED', 'PROJECT_READER')
                """, additiveOperation, unowned, readerMembership));
        assertThrows(RuntimeException.class, () -> db.update("""
                UPDATE personal_installation_operator_enrollments
                   SET operator_subject = 'tampered-subject' WHERE operation_id = ?
                """, enrollment));
        assertThrows(RuntimeException.class, () -> db.update("""
                UPDATE ownership_recovery_authorizations SET plan_sha256 = ?
                 WHERE authorization_id = ?
                """, "a".repeat(64), authorization));
        assertThrows(RuntimeException.class, () -> db.update("""
                DELETE FROM ownership_recovery_authorization_events WHERE authorization_id = ?
                """, authorization));
        assertThrows(RuntimeException.class, () -> db.update("""
                UPDATE ownership_recovery_authorization_events SET actor_subject = 'tampered-subject'
                 WHERE authorization_id = ?
                """, authorization));
        assertThrows(RuntimeException.class, () -> db.update("""
                UPDATE project_ownership_grants SET destination_principal_id = 'tampered-subject'
                 WHERE operation_id = ?
                """, additiveOperation));

        // A creation grant with its membership change is accepted.
        UUID creation = UUID.randomUUID();
        db.update("INSERT INTO project_ownership_grants (operation_id, grant_kind, destination_principal_id, "
                + "actor_principal_id, actor_kind) VALUES (?, 'CREATION', 'owner-subject', 'owner-subject', 'HUMAN_CREATOR')",
                creation);
        db.update("INSERT INTO project_ownership_grant_changes (operation_id, project_id, membership_id, action) "
                + "VALUES (?, ?, ?, 'INSERTED')", creation, owned, ownerMembership);

        // Constraints: an assignment without a plan digest, and a promotion without a previous role, are refused.
        assertThrows(RuntimeException.class, () -> db.update(
                "INSERT INTO project_ownership_grants (operation_id, grant_kind, destination_principal_id, "
                        + "actor_principal_id, actor_kind) VALUES (?, 'ASSIGNMENT', 'x', 'op', 'OPERATOR')", UUID.randomUUID()));
        assertThrows(RuntimeException.class, () -> db.update(
                "INSERT INTO project_ownership_grant_changes (operation_id, project_id, membership_id, action) "
                        + "VALUES (?, ?, ?, 'PROMOTED')", creation, unowned, readerMembership));

        // Append-only enforcement is active on the grant ledgers and lifecycle events.
        assertThrows(RuntimeException.class, () -> db.update("DELETE FROM project_ownership_grants"));
        assertThrows(RuntimeException.class, () -> db.update("UPDATE project_ownership_grant_changes SET action = 'PROMOTED'"));
        assertTrue(Boolean.TRUE.equals(db.queryForObject(
                "SELECT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'project_ownership_grants_append_only')",
                Boolean.class)));
        assertTrue(Boolean.TRUE.equals(db.queryForObject(
                "SELECT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'project_ownership_grant_changes_append_only')",
                Boolean.class)));
    }

    private String script(String path) throws Exception {
        try (var stream = new ClassPathResource(path).getInputStream()) {
            return new String(stream.readAllBytes(), StandardCharsets.UTF_8);
        }
    }
}
