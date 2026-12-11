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

/** V106 -> V107 on a database that already holds authoritative project data. */
@Testcontainers
class ProjectOwnerRecoveryMigrationPostgresTest {
    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17");
    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final String ISSUER = FirstProjectCommand.ISSUER;

    @Test
    void v107AddsTheAuditSchemaAndPreservesExistingProjectsAndMemberships() throws Exception {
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

        var v1 = new ResourceDatabasePopulator();
        v1.addScripts(new ClassPathResource("db/migration/V1__create_projects_table.sql"),
                new ClassPathResource("db/migration/V54__create_project_memberships.sql"));
        v1.execute(dataSource);
        db.execute(script("db/migration/V106__record_standalone_first_project.sql"));

        // Authoritative data written under V106, before the upgrade.
        UUID project = UUID.randomUUID();
        db.update("INSERT INTO projects (id, name, slug, status, created_at, updated_at) "
                + "VALUES (?, 'Kept', 'kept', 'ACTIVE', now(), now())", project);
        UUID membership = UUID.randomUUID();
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) "
                + "VALUES (?, 'owner-subject', ?, 'PROJECT_OWNER')", membership, project);
        Object receiptBefore = db.queryForObject(
                "SELECT row_to_json(s)::text FROM standalone_first_project s", String.class);

        db.execute(script("db/migration/V107__record_project_owner_recoveries.sql"));

        // Existing data is unchanged by the upgrade.
        assertEquals("Kept", db.queryForObject("SELECT name FROM projects WHERE id = ?", String.class, project));
        assertEquals("owner-subject", db.queryForObject(
                "SELECT principal_id FROM project_memberships WHERE id = ?", String.class, membership));
        assertEquals(receiptBefore, db.queryForObject(
                "SELECT row_to_json(s)::text FROM standalone_first_project s", String.class));
        // The new audit schema exists and starts empty.
        assertEquals(0, db.queryForObject("SELECT count(*) FROM project_owner_recoveries", Integer.class));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM project_owner_recovery_changes", Integer.class));
        // Append-only enforcement is active on the upgraded schema.
        db.update("INSERT INTO project_owner_recoveries (operation_id, plan_sha256, installation_id, issuer, destination_subject) "
                + "VALUES (?, ?, ?, ?, 'dest')", UUID.randomUUID(), "b".repeat(64), INSTALLATION, ISSUER);
        assertThrows(RuntimeException.class, () -> db.update("DELETE FROM project_owner_recoveries"));
        assertTrue(Boolean.TRUE.equals(db.queryForObject(
                "SELECT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'project_owner_recoveries_append_only')",
                Boolean.class)));
    }

    private String script(String path) throws Exception {
        try (var stream = new ClassPathResource(path).getInputStream()) {
            return new String(stream.readAllBytes(), StandardCharsets.UTF_8);
        }
    }
}
