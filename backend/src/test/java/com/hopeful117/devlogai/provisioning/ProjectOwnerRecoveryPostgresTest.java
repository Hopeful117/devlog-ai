package com.hopeful117.devlogai.provisioning;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.postgresql.ds.PGSimpleDataSource;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

@Testcontainers
class ProjectOwnerRecoveryPostgresTest {
    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17");
    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final String ISSUER = FirstProjectCommand.ISSUER;
    private static final String ORPHAN = "16ceec97-0000-4000-8000-000000000001";
    private static final String DESTINATION = "92cb6415-6593-49d5-9158-118e28c7f226";
    private static final String OTHER_OWNER = "4a418a99-cecc-41d9-8345-38efc80eae83";
    private static final String READER = "b1c2d3e4-0000-4000-8000-000000000002";

    private PGSimpleDataSource dataSource;
    private JdbcTemplate db;
    private TransactionTemplate tx;
    private ProjectOwnerRecoveryService service;

    private UUID projectA;
    private UUID projectB;
    private UUID projectC;
    private UUID orphanOnA;
    private UUID orphanOnB;
    private UUID readerOnA;
    private UUID otherOwnerOnC;

    @BeforeEach
    void prepare() throws Exception {
        dataSource = new PGSimpleDataSource();
        dataSource.setUrl(POSTGRES.getJdbcUrl());
        dataSource.setUser(POSTGRES.getUsername());
        dataSource.setPassword(POSTGRES.getPassword());
        db = new JdbcTemplate(dataSource);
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
        db.execute(script("db/migration/V107__record_project_owner_recoveries.sql"));

        tx = new TransactionTemplate(new DataSourceTransactionManager(dataSource));
        service = new ProjectOwnerRecoveryService(db);

        projectA = project("Project A", "project-a");
        projectB = project("Project B", "project-b");
        projectC = project("Project C", "project-c");
        orphanOnA = membership(ORPHAN, projectA, "PROJECT_OWNER");
        orphanOnB = membership(ORPHAN, projectB, "PROJECT_OWNER");
        readerOnA = membership(READER, projectA, "PROJECT_READER");
        otherOwnerOnC = membership(OTHER_OWNER, projectC, "PROJECT_OWNER");
    }

    @AfterEach
    void close() {
        dataSource = null;
    }

    @Test
    void recoversOnlySelectedOwnershipAndKeepsProjectsAndOtherGrants() {
        var plan = plan(List.of(orphanOnA));
        var outcome = apply(plan, List.of(orphanOnA));

        assertTrue(outcome.applied());
        assertEquals(DESTINATION, principalOf(orphanOnA));
        assertEquals("PROJECT_OWNER", roleOf(orphanOnA));
        assertEquals(projectA, projectOf(orphanOnA));
        assertEquals(ORPHAN, principalOf(orphanOnB), "unselected membership must be unchanged");
        assertEquals(READER, principalOf(readerOnA), "unrelated reader grant must be unchanged");
        assertEquals(OTHER_OWNER, principalOf(otherOwnerOnC), "unrelated owner grant must be unchanged");
        assertEquals(3, db.queryForObject("SELECT count(*) FROM projects", Integer.class));
        assertEquals(1, db.queryForObject("SELECT count(*) FROM project_owner_recoveries", Integer.class));
        assertEquals(1, db.queryForObject("SELECT count(*) FROM project_owner_recovery_changes", Integer.class));
        assertEquals(ORPHAN, db.queryForObject(
                "SELECT previous_principal_id FROM project_owner_recovery_changes", String.class));
    }

    @Test
    void recoveredOwnerReachesTheRecoveredProjectAndNotAnUnrelatedOne() {
        apply(plan(List.of(orphanOnA)), List.of(orphanOnA));
        assertTrue(hasMembership(DESTINATION, projectA), "recovered owner must reach the recovered project");
        assertFalse(hasMembership(DESTINATION, projectB), "recovered owner must be denied an unrelated project");
        assertFalse(hasMembership(DESTINATION, projectC), "recovered owner must be denied an unrelated project");
    }

    @Test
    void staleOrAlteredPlanIsRefusedWithoutChanges() {
        var plan = plan(List.of(orphanOnA));
        String wrong = "0".repeat(64);
        assertThrows(FirstProjectProvisioning.Blocked.class,
                () -> applyWithDigest(wrong, List.of(orphanOnA)));
        assertEquals(ORPHAN, principalOf(orphanOnA));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM project_owner_recoveries", Integer.class));

        // A membership changed after assessment makes the authorised digest stale.
        db.update("UPDATE project_memberships SET principal_id = ? WHERE id = ?", OTHER_OWNER, orphanOnA);
        assertThrows(FirstProjectProvisioning.Blocked.class,
                () -> applyWithDigest(plan.digest(), List.of(orphanOnA)));
        assertEquals(OTHER_OWNER, principalOf(orphanOnA));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM project_owner_recoveries", Integer.class));
    }

    @Test
    void destinationAlreadyMemberOfAnAffectedProjectBlocksTheWholePlan() {
        membership(DESTINATION, projectB, "PROJECT_READER");
        assertThrows(FirstProjectProvisioning.Blocked.class,
                () -> plan(List.of(orphanOnA, orphanOnB)));
        assertEquals(ORPHAN, principalOf(orphanOnA));
        assertEquals(ORPHAN, principalOf(orphanOnB));
    }

    @Test
    void failureInTheMiddleLeavesNoPartialOwnershipChange() {
        // Test-only fault injection: the second membership update fails after the first succeeded.
        db.execute("""
                CREATE FUNCTION fail_second_update() RETURNS trigger LANGUAGE plpgsql AS $f$
                BEGIN
                    IF OLD.id = '%s'::uuid THEN RAISE EXCEPTION 'injected failure'; END IF;
                    RETURN NEW;
                END;
                $f$
                """.formatted(orphanOnB));
        db.execute("CREATE TRIGGER fail_second BEFORE UPDATE ON project_memberships "
                + "FOR EACH ROW EXECUTE FUNCTION fail_second_update()");
        var plan = plan(List.of(orphanOnA, orphanOnB));
        assertThrows(RuntimeException.class, () -> apply(plan, List.of(orphanOnA, orphanOnB)));
        assertEquals(ORPHAN, principalOf(orphanOnA), "first update must be rolled back");
        assertEquals(ORPHAN, principalOf(orphanOnB));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM project_owner_recoveries", Integer.class));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM project_owner_recovery_changes", Integer.class));
    }

    @Test
    void repeatedApplyOfTheSamePlanIsSafeAndChangesNothing() {
        var plan = plan(List.of(orphanOnA, orphanOnB));
        var first = apply(plan, List.of(orphanOnA, orphanOnB));
        var second = apply(plan, List.of(orphanOnA, orphanOnB));
        assertTrue(first.applied());
        assertFalse(second.applied());
        assertEquals(first.operation(), second.operation());
        assertEquals(DESTINATION, principalOf(orphanOnA));
        assertEquals(DESTINATION, principalOf(orphanOnB));
        assertEquals(1, db.queryForObject("SELECT count(*) FROM project_owner_recoveries", Integer.class));
        assertEquals(2, db.queryForObject("SELECT count(*) FROM project_owner_recovery_changes", Integer.class));
    }

    @Test
    void auditRecordsCannotBeUpdatedOrDeleted() {
        apply(plan(List.of(orphanOnA)), List.of(orphanOnA));
        assertThrows(RuntimeException.class,
                () -> db.update("UPDATE project_owner_recovery_changes SET new_principal_id = ?", ORPHAN));
        assertThrows(RuntimeException.class, () -> db.update("DELETE FROM project_owner_recoveries"));
    }

    @Test
    void installationMismatchIsRefused() {
        db.update("UPDATE devlog_installation.identity SET installation_id = 'devlog-ffffffffffffffff'");
        assertThrows(FirstProjectProvisioning.Blocked.class, () -> plan(List.of(orphanOnA)));
    }

    private ProjectOwnerRecoveryService.Plan plan(List<UUID> memberships) {
        return service.plan(INSTALLATION, ISSUER, DESTINATION, memberships);
    }

    private ProjectOwnerRecoveryService.Outcome apply(ProjectOwnerRecoveryService.Plan plan, List<UUID> memberships) {
        return applyWithDigest(plan.digest(), memberships);
    }

    private ProjectOwnerRecoveryService.Outcome applyWithDigest(String digest, List<UUID> memberships) {
        return tx.execute(status -> service.apply(INSTALLATION, ISSUER, DESTINATION, memberships, digest));
    }

    private UUID project(String name, String slug) {
        UUID id = UUID.randomUUID();
        db.update("INSERT INTO projects (id, name, slug, status, created_at, updated_at) "
                + "VALUES (?, ?, ?, 'ACTIVE', now(), now())", id, name, slug);
        return id;
    }

    private UUID membership(String principal, UUID project, String role) {
        UUID id = UUID.randomUUID();
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) VALUES (?, ?, ?, ?)",
                id, principal, project, role);
        return id;
    }

    private String principalOf(UUID membership) {
        return db.queryForObject("SELECT principal_id FROM project_memberships WHERE id = ?", String.class, membership);
    }

    private String roleOf(UUID membership) {
        return db.queryForObject("SELECT role FROM project_memberships WHERE id = ?", String.class, membership);
    }

    private UUID projectOf(UUID membership) {
        return db.queryForObject("SELECT project_id FROM project_memberships WHERE id = ?", UUID.class, membership);
    }

    private boolean hasMembership(String principal, UUID project) {
        return Boolean.TRUE.equals(db.queryForObject(
                "SELECT EXISTS (SELECT 1 FROM project_memberships WHERE principal_id = ? AND project_id = ?)",
                Boolean.class, principal, project));
    }

    private String script(String path) throws Exception {
        try (var stream = new ClassPathResource(path).getInputStream()) {
            return new String(stream.readAllBytes(), StandardCharsets.UTF_8);
        }
    }
}
