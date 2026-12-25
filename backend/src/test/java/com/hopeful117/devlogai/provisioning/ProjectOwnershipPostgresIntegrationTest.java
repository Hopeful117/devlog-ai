package com.hopeful117.devlogai.provisioning;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.authorization.ProjectRole;
import com.hopeful117.devlogai.project.dto.request.CreateProjectRequest;
import com.hopeful117.devlogai.project.dto.response.ProjectResponse;
import com.hopeful117.devlogai.project.service.ProjectService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.util.List;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * Real PostgreSQL 17 with the full migration chain (V1..V108). Covers atomic creation, operator
 * assignment, reader promotion, refusal on existing owners, idempotent replay, stale plans,
 * append-only receipts and concurrent assignment.
 */
@SpringBootTest
@Testcontainers
class ProjectOwnershipPostgresIntegrationTest {

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final String ISSUER = FirstProjectCommand.ISSUER;
    private static final String OWNER_SUBJECT = "92cb6415-6593-49d5-9158-118e28c7f226";
    private static final String OTHER_SUBJECT = "4a418a99-cecc-41d9-8345-38efc80eae83";
    private static final String READER_SUBJECT = "0b1e7e2c-7d4f-4a51-9d0a-3c2f5e6b7a10";

    @Autowired
    private JdbcTemplate db;

    @Autowired
    private ProjectService projects;

    @Autowired
    private PlatformTransactionManager transactionManager;

    private ProjectOwnershipAssignmentService service;

    @BeforeEach
    void prepare() {
        db.execute("CREATE SCHEMA IF NOT EXISTS devlog_installation");
        db.execute("CREATE TABLE IF NOT EXISTS devlog_installation.identity "
                + "(singleton boolean PRIMARY KEY, installation_id text, issuer text)");
        db.execute("DELETE FROM devlog_installation.identity");
        db.update("INSERT INTO devlog_installation.identity VALUES (true, ?, ?)", INSTALLATION, ISSUER);
        db.execute("TRUNCATE project_ownership_grant_changes, project_ownership_grants, project_memberships, projects CASCADE");
        service = new ProjectOwnershipAssignmentService(db);
    }

    private ProjectResponse ownerless(String name) {
        return projects.createOwnerlessForProvisioning(
                CreateProjectRequest.builder().name(name).build(),
                new OwnerlessProjectProvisioningPermit());
    }

    private ProjectResponse humanOwner(String name, String subject) {
        return projects.create(CreateProjectRequest.builder().name(name).build(),
                new AuthenticatedPrincipal(subject, PrincipalKind.HUMAN, ISSUER), subject);
    }

    private Integer ownerCount(UUID project) {
        return db.queryForObject("SELECT COUNT(*) FROM project_memberships WHERE project_id = ? AND role = 'PROJECT_OWNER'",
                Integer.class, project);
    }

    private String roleOf(UUID project, String principal) {
        List<String> roles = db.queryForList(
                "SELECT role FROM project_memberships WHERE project_id = ? AND principal_id = ?",
                String.class, project, principal);
        return roles.isEmpty() ? null : roles.getFirst();
    }

    private ProjectOwnershipAssignmentService.Plan plan(String destination, UUID... projects) {
        return new TransactionTemplate(transactionManager).execute(
                status -> service.plan(INSTALLATION, ISSUER, destination, List.of(projects)));
    }

    private ProjectOwnershipAssignmentService.Outcome apply(String destination, String digest, UUID... projects) {
        return new TransactionTemplate(transactionManager).execute(
                status -> service.apply(INSTALLATION, ISSUER, destination, List.of(projects), digest));
    }

    @Test
    void humanCreationCommitsProjectOwnerAndReceiptTogether() {
        ProjectResponse created = humanOwner("Owned", OWNER_SUBJECT);

        assertThat(created.getRole()).isEqualTo(ProjectRole.PROJECT_OWNER);
        assertThat(ownerCount(created.getId())).isEqualTo(1);
        assertThat(roleOf(created.getId(), OWNER_SUBJECT)).isEqualTo("PROJECT_OWNER");
        assertThat(db.queryForObject("SELECT grant_kind || ':' || actor_kind FROM project_ownership_grants",
                String.class)).isEqualTo("CREATION:HUMAN_CREATOR");
        assertThat(db.queryForObject("SELECT action FROM project_ownership_grant_changes WHERE project_id = ?",
                String.class, created.getId())).isEqualTo("INSERTED");
    }

    @Test
    void explicitProvisioningCreationLeavesProjectOwnerlessWithoutOwnershipGrantReceipt() {
        ProjectResponse created = ownerless("Pending");

        assertThat(created.getRole()).isNull();
        assertThat(ownerCount(created.getId())).isZero();
        assertThat(db.queryForObject("SELECT COUNT(*) FROM project_ownership_grants", Integer.class)).isZero();
    }

    @Test
    void forcedOwnerFailureRollsBackTheProjectAndReceipt() {
        String tooLong = "x".repeat(300);
        assertThatThrownBy(() -> humanOwner("Rollback", tooLong))
                .isInstanceOf(DataAccessException.class);

        assertThat(db.queryForObject("SELECT COUNT(*) FROM projects WHERE name = 'Rollback'", Integer.class)).isZero();
        assertThat(db.queryForObject("SELECT COUNT(*) FROM project_ownership_grants", Integer.class)).isZero();
    }

    @Test
    void assignmentInsertsExactlyOneOwnerAndAReceipt() {
        ProjectResponse project = ownerless("Assign");

        var plan = plan(OWNER_SUBJECT, project.getId());
        var outcome = apply(OWNER_SUBJECT, plan.digest(), project.getId());

        assertThat(outcome.applied()).isTrue();
        assertThat(ownerCount(project.getId())).isEqualTo(1);
        assertThat(roleOf(project.getId(), OWNER_SUBJECT)).isEqualTo("PROJECT_OWNER");
        assertThat(db.queryForObject("SELECT plan_sha256 FROM project_ownership_grants WHERE operation_id = ?",
                String.class, outcome.operation())).isEqualTo(plan.digest());
        assertThat(db.queryForObject("SELECT action FROM project_ownership_grant_changes WHERE operation_id = ?",
                String.class, outcome.operation())).isEqualTo("INSERTED");
    }

    @Test
    void replayingTheSamePlanIsIdempotent() {
        ProjectResponse project = ownerless("Replay");
        var plan = plan(OWNER_SUBJECT, project.getId());
        apply(OWNER_SUBJECT, plan.digest(), project.getId());

        var second = apply(OWNER_SUBJECT, plan.digest(), project.getId());

        assertThat(second.applied()).isFalse();
        assertThat(ownerCount(project.getId())).isEqualTo(1);
        assertThat(db.queryForObject("SELECT COUNT(*) FROM project_ownership_grants", Integer.class)).isEqualTo(1);
    }

    @Test
    void refusesAProjectThatAlreadyHasAnOwner() {
        ProjectResponse project = humanOwner("Taken", OWNER_SUBJECT);

        assertThatThrownBy(() -> plan(OTHER_SUBJECT, project.getId()))
                .isInstanceOf(FirstProjectProvisioning.Blocked.class)
                .hasMessageContaining("already has an owner");
        assertThat(ownerCount(project.getId())).isEqualTo(1);
    }

    @Test
    void promotesExistingReaderExplicitlyAndPreservesOtherMemberships() {
        ProjectResponse project = ownerless("Promote");
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) VALUES (?, ?, ?, 'PROJECT_READER')",
                UUID.randomUUID(), OWNER_SUBJECT, project.getId());
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) VALUES (?, ?, ?, 'PROJECT_READER')",
                UUID.randomUUID(), READER_SUBJECT, project.getId());
        UUID readerMembership = db.queryForObject(
                "SELECT id FROM project_memberships WHERE project_id = ? AND principal_id = ?",
                UUID.class, project.getId(), OWNER_SUBJECT);

        var plan = plan(OWNER_SUBJECT, project.getId());
        assertThat(plan.changes()).singleElement()
                .satisfies(change -> {
                    assertThat(change.action()).isEqualTo("PROMOTED");
                    assertThat(change.previousRole()).isEqualTo("PROJECT_READER");
                    assertThat(change.membershipId()).isEqualTo(readerMembership);
                });
        var outcome = apply(OWNER_SUBJECT, plan.digest(), project.getId());

        assertThat(outcome.applied()).isTrue();
        assertThat(db.queryForObject("SELECT id FROM project_memberships WHERE project_id = ? AND principal_id = ?",
                UUID.class, project.getId(), OWNER_SUBJECT)).isEqualTo(readerMembership);
        assertThat(roleOf(project.getId(), OWNER_SUBJECT)).isEqualTo("PROJECT_OWNER");
        assertThat(roleOf(project.getId(), READER_SUBJECT)).isEqualTo("PROJECT_READER");
        assertThat(db.queryForObject("SELECT previous_role FROM project_ownership_grant_changes WHERE operation_id = ?",
                String.class, outcome.operation())).isEqualTo("PROJECT_READER");
    }

    @Test
    void staleDigestIsRefusedAndNothingIsApplied() {
        ProjectResponse project = ownerless("Stale");
        var plan = plan(OWNER_SUBJECT, project.getId());
        // The destination gains a reader membership after assessment: the plan changes.
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) VALUES (?, ?, ?, 'PROJECT_READER')",
                UUID.randomUUID(), OWNER_SUBJECT, project.getId());

        assertThatThrownBy(() -> apply(OWNER_SUBJECT, plan.digest(), project.getId()))
                .isInstanceOf(FirstProjectProvisioning.Blocked.class)
                .hasMessageContaining("changed since it was assessed");
        assertThat(ownerCount(project.getId())).isZero();
        assertThat(db.queryForObject("SELECT COUNT(*) FROM project_ownership_grants", Integer.class)).isZero();
    }

    @Test
    void receiptsAreAppendOnly() {
        ProjectResponse project = ownerless("Immutable");
        var outcome = apply(OWNER_SUBJECT, plan(OWNER_SUBJECT, project.getId()).digest(), project.getId());

        assertThatThrownBy(() -> db.update("UPDATE project_ownership_grants SET actor_kind = 'OPERATOR' WHERE operation_id = ?",
                outcome.operation())).isInstanceOf(DataAccessException.class);
        assertThatThrownBy(() -> db.update("DELETE FROM project_ownership_grant_changes WHERE operation_id = ?",
                outcome.operation())).isInstanceOf(DataAccessException.class);
    }

    @Test
    void concurrentAssignmentsToOneOwnerlessProjectYieldExactlyOneOwner() throws Exception {
        ProjectResponse project = ownerless("Race");
        var first = plan(OWNER_SUBJECT, project.getId());
        var second = plan(OTHER_SUBJECT, project.getId());
        CountDownLatch start = new CountDownLatch(1);
        ExecutorService pool = Executors.newFixedThreadPool(2);
        try {
            Future<Object> a = pool.submit(() -> {
                start.await();
                return attempt(OWNER_SUBJECT, first.digest(), project.getId());
            });
            Future<Object> b = pool.submit(() -> {
                start.await();
                return attempt(OTHER_SUBJECT, second.digest(), project.getId());
            });
            start.countDown();
            Object resultA = a.get(60, TimeUnit.SECONDS);
            Object resultB = b.get(60, TimeUnit.SECONDS);
            assertThat(List.of(resultA, resultB)).filteredOn(result -> result instanceof Throwable).hasSize(1);
        } finally {
            pool.shutdownNow();
        }
        assertThat(ownerCount(project.getId())).isEqualTo(1);
        assertThat(db.queryForObject("SELECT COUNT(*) FROM project_ownership_grants WHERE grant_kind = 'ASSIGNMENT'",
                Integer.class)).isEqualTo(1);
    }

    private Object attempt(String destination, String digest, UUID project) {
        try {
            return apply(destination, digest, project);
        } catch (RuntimeException exception) {
            return exception;
        }
    }
}
