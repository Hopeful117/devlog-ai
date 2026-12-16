package com.hopeful117.devlogai.provisioning;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.project.dto.request.CreateProjectRequest;
import com.hopeful117.devlogai.project.service.ProjectService;
import jakarta.persistence.EntityManagerFactory;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.postgresql.ds.PGSimpleDataSource;
import org.springframework.boot.web.server.WebServerFactory;
import org.springframework.context.annotation.AnnotationConfigApplicationContext;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.springframework.orm.jpa.EntityManagerFactoryUtils;
import org.springframework.scheduling.annotation.ScheduledAnnotationBeanPostProcessor;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.util.List;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

@Testcontainers
class FirstProjectProvisioningPostgresTest {
    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17");
    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final String ISSUER = FirstProjectCommand.ISSUER;
    private static final String SUBJECT = "92cb6415-6593-49d5-9158-118e28c7f226";
    private static final String OTHER = "4a418a99-cecc-41d9-8345-38efc80eae83";
    private static final String NAME = "First Project";

    private PGSimpleDataSource dataSource;
    private JdbcTemplate db;
    private AnnotationConfigApplicationContext context;
    private FirstProjectProvisioning setup;

    @BeforeEach
    void prepareDatabase() {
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
        var migrations = new ResourceDatabasePopulator();
        migrations.addScripts(
                new ClassPathResource("db/migration/V1__create_projects_table.sql"),
                new ClassPathResource("db/migration/V54__create_project_memberships.sql"));
        migrations.execute(dataSource);
        // Execute the actual migration as one script so its PostgreSQL dollar quoting is preserved.
        try (var stream = new ClassPathResource("db/migration/V106__record_standalone_first_project.sql").getInputStream()) {
            db.execute(new String(stream.readAllBytes(), java.nio.charset.StandardCharsets.UTF_8));
        } catch (java.io.IOException exception) {
            throw new AssertionError(exception);
        }
        try {
            for (String migration : List.of(
                    "db/migration/V107__record_project_owner_recoveries.sql",
                    "db/migration/V108__record_project_ownership_grants.sql")) {
                try (var stream = new ClassPathResource(migration).getInputStream()) {
                    db.execute(new String(stream.readAllBytes(), java.nio.charset.StandardCharsets.UTF_8));
                }
            }
        } catch (java.io.IOException exception) {
            throw new AssertionError(exception);
        }
        context = FirstProjectConfiguration.open(dataSource);
        setup = context.getBean(FirstProjectProvisioning.class);
    }

    @AfterEach
    void closeContext() {
        if (context != null) {
            context.close();
        }
    }

    @Test
    void isolatedContextAndLostAcknowledgementRecovery() {
        assertTrue(context.getBeansOfType(WebServerFactory.class).isEmpty());
        assertTrue(context.getBeansOfType(ScheduledAnnotationBeanPostProcessor.class).isEmpty());
        assertTrue(context.getBeansOfType(org.flywaydb.core.Flyway.class).isEmpty());
        assertFalse(context.containsBean("devlogAiBackendApplication"));
        assertFalse(context.containsBean("aiCredentialRevocationOutboxProcessor"));

        var first = provision();
        assertTrue(first.created());
        assertEquals("PROJECT_OWNER", db.queryForObject("SELECT role FROM project_memberships", String.class));
        assertEquals(SUBJECT, db.queryForObject("SELECT principal_id FROM project_memberships", String.class));
        assertEquals("CREATION:HUMAN_CREATOR", db.queryForObject(
                "SELECT grant_kind || ':' || actor_kind FROM project_ownership_grants", String.class));
        assertEquals("INSERTED", db.queryForObject(
                "SELECT action FROM project_ownership_grant_changes", String.class));
        assertOwnershipReceiptCounts(1, 1);

        closeContext();
        context = FirstProjectConfiguration.open(dataSource);
        setup = context.getBean(FirstProjectProvisioning.class);
        assertEquals(new FirstProjectProvisioning.Outcome(first.project(), first.operation(), false), provision());
        assertThrows(FirstProjectProvisioning.Blocked.class, () -> setup.provision(INSTALLATION, ISSUER, OTHER, NAME));
        assertThrows(FirstProjectProvisioning.Blocked.class, () -> setup.provision(INSTALLATION, ISSUER, SUBJECT, "Different"));
        assertCounts(1, 1, 1);
        assertOwnershipReceiptCounts(1, 1);
    }

    @Test
    void rejectsForeignInstallationIssuerAndUnstampedDatabase() {
        assertThrows(FirstProjectProvisioning.Blocked.class,
                () -> setup.provision("devlog-0000000000000000", ISSUER, SUBJECT, NAME));
        assertThrows(FirstProjectProvisioning.Blocked.class,
                () -> setup.provision(INSTALLATION, ISSUER + "-other", SUBJECT, NAME));
        db.execute("DROP SCHEMA devlog_installation CASCADE");
        assertThrows(FirstProjectProvisioning.Blocked.class, this::provision);
        assertCounts(0, 0, 0);
    }

    @Test
    void rejectsModifiedOrRemovedMembershipAndDeletedProject() {
        var first = provision();
        db.update("UPDATE project_memberships SET role = 'PROJECT_READER'");
        assertThrows(FirstProjectProvisioning.Blocked.class, this::provision);
        assertEquals("PROJECT_READER", db.queryForObject("SELECT role FROM project_memberships", String.class));
        db.update("DELETE FROM project_memberships");
        assertThrows(FirstProjectProvisioning.Blocked.class, this::provision);
        db.update("DELETE FROM projects");
        assertThrows(FirstProjectProvisioning.Blocked.class, this::provision);
        assertEquals(first.operation(), db.queryForObject("SELECT operation_id FROM standalone_first_project", UUID.class));
        assertCounts(0, 0, 1);
    }

    @Test
    void rollsBackProjectMembershipAndReceiptIfReceiptCannotBeWritten() {
        db.execute("ALTER TABLE standalone_first_project ADD CHECK (operation_id IS NULL)");
        assertThrows(RuntimeException.class, this::provision);
        assertCounts(0, 0, 0);
        assertOwnershipReceiptCounts(0, 0);
        db.execute("ALTER TABLE standalone_first_project DROP CONSTRAINT standalone_first_project_operation_id_check");
        assertTrue(provision().created());
        assertOwnershipReceiptCounts(1, 1);
    }

    @Test
    void concurrentProvisioningYieldsOneGrantAndOneRecoveredResult() throws Exception {
        var start = new CountDownLatch(1);
        try (var pool = Executors.newFixedThreadPool(2)) {
            var left = pool.submit(() -> { start.await(); return provision(); });
            var right = pool.submit(() -> { start.await(); return provision(); });
            start.countDown();
            var first = left.get(20, TimeUnit.SECONDS);
            var second = right.get(20, TimeUnit.SECONDS);
            assertEquals(first.operation(), second.operation());
            assertEquals(first.project(), second.project());
            assertTrue(first.created() ^ second.created());
        }
        assertCounts(1, 1, 1);
        assertOwnershipReceiptCounts(1, 1);
    }

    @Test
    void competingOrdinaryInsertClosesSetupEvenAfterProjectDeletion() throws Exception {
        var inserted = new CountDownLatch(1);
        var commit = new CountDownLatch(1);
        try (var pool = Executors.newFixedThreadPool(2)) {
            var writes = new TransactionTemplate(context.getBean(PlatformTransactionManager.class));
            var ordinary = pool.submit(() -> writes.executeWithoutResult(status -> {
                createOrdinaryProject("Ordinary", OTHER);
                var factory = context.getBean(EntityManagerFactory.class);
                EntityManagerFactoryUtils.getTransactionalEntityManager(factory).flush();
                inserted.countDown();
                try {
                    assertTrue(commit.await(10, TimeUnit.SECONDS));
                } catch (InterruptedException exception) {
                    Thread.currentThread().interrupt();
                    throw new AssertionError(exception);
                }
            }));
            var pending = pool.submit(() -> {
                assertTrue(inserted.await(5, TimeUnit.SECONDS));
                return assertThrows(FirstProjectProvisioning.Blocked.class, this::provision);
            });
            try {
                assertTrue(inserted.await(5, TimeUnit.SECONDS));
                awaitBlockedProjectLock();
            } finally {
                commit.countDown();
            }
            ordinary.get(10, TimeUnit.SECONDS);
            assertTrue(pending.get(15, TimeUnit.SECONDS).getMessage().contains("previously created"));
        }
        assertCounts(1, 1, 1);
        assertOwnershipReceiptCounts(1, 1);
        db.update("DELETE FROM projects");
        assertThrows(FirstProjectProvisioning.Blocked.class, this::provision);
        assertCounts(0, 0, 1);
        assertOwnershipReceiptCounts(1, 1);
    }

    @Test
    void ordinaryProjectCreationStillUsesExistingBehaviorAfterProvisioning() {
        provision();
        createOrdinaryProject("Second Project", OTHER);
        assertCounts(2, 2, 1);
        assertOwnershipReceiptCounts(2, 2);
    }

    private void assertOwnershipReceiptCounts(int grants, int changes) {
        assertEquals(grants, db.queryForObject("SELECT count(*) FROM project_ownership_grants", Integer.class));
        assertEquals(changes, db.queryForObject(
                "SELECT count(*) FROM project_ownership_grant_changes", Integer.class));
    }

    private void awaitBlockedProjectLock() throws InterruptedException {
        for (int attempt = 0; attempt < 100; attempt++) {
            if (Boolean.TRUE.equals(db.queryForObject("""
                    SELECT EXISTS (SELECT 1 FROM pg_locks WHERE relation = 'projects'::regclass
                                   AND mode = 'ShareRowExclusiveLock' AND NOT granted)
                    """, Boolean.class))) {
                return;
            }
            Thread.sleep(25);
        }
        throw new AssertionError("Setup never waited for the ordinary project transaction");
    }

    private FirstProjectProvisioning.Outcome provision() {
        return setup.provision(INSTALLATION, ISSUER, SUBJECT, NAME);
    }

    private void createOrdinaryProject(String name, String subject) {
        context.getBean(ProjectService.class).create(
                CreateProjectRequest.builder().name(name).build(),
                new AuthenticatedPrincipal(subject, PrincipalKind.HUMAN, ISSUER), subject);
    }

    private void assertCounts(int projects, int memberships, int receipts) {
        assertEquals(projects, db.queryForObject("SELECT count(*) FROM projects", Integer.class));
        assertEquals(memberships, db.queryForObject("SELECT count(*) FROM project_memberships", Integer.class));
        assertEquals(receipts, db.queryForObject("SELECT count(*) FROM standalone_first_project", Integer.class));
    }
}
