package com.hopeful117.devlogai.historicalmigration;

import static org.assertj.core.api.Assertions.assertThat;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.Statement;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.UUID;

import org.flywaydb.core.Flyway;
import org.flywaydb.core.api.MigrationInfo;
import org.junit.jupiter.api.Test;
import org.testcontainers.containers.PostgreSQLContainer;

class HistoricalV105ToV106FlywayIntegrationTest {

    private static final String PASSWORD = "story0297-test-only";

    @Test
    void validatesGenuineV1ThroughV105HistoryThenMigratesV106WithoutLosingData()
            throws Exception {
        try (PostgreSQLContainer<?> postgres = new PostgreSQLContainer<>("pgvector/pgvector:pg17")
                .withDatabaseName("devlog_ai")
                .withUsername("devlog")
                .withPassword(PASSWORD)
                .withCreateContainerCmdModifier(command -> command.withMemory(768L * 1024 * 1024))) {
            postgres.start();

            createInstallationIdentity(postgres);
            Flyway throughV105 = flyway(postgres, "105");
            throughV105.migrate();
            throughV105.validate();

            assertThat(throughV105.info().current().getVersion().getVersion()).isEqualTo("105");
            MigrationInfo v105 = java.util.Arrays.stream(throughV105.info().applied())
                    .filter(item -> item.getVersion() != null
                            && item.getVersion().getVersion().equals("105"))
                    .findFirst()
                    .orElseThrow();
            assertThat(v105.getChecksum()).isNotNull();
            assertThat(v105.getState().isApplied()).isTrue();

            UUID existingProjectId = UUID.fromString("02970000-0000-4000-8000-000000000001");
            UUID membershipId = UUID.fromString("02970000-0000-4000-8000-000000000002");
            insertRepresentativeCoreData(postgres, existingProjectId, membershipId);

            Flyway throughV106 = flyway(postgres, "106");
            throughV106.migrate();
            throughV106.validate();

            assertThat(throughV106.info().current().getVersion().getVersion()).isEqualTo("106");
            MigrationInfo v106 = java.util.Arrays.stream(throughV106.info().applied())
                    .filter(item -> item.getVersion() != null
                            && item.getVersion().getVersion().equals("106"))
                    .findFirst()
                    .orElseThrow();
            assertThat(v106.getChecksum()).isNotNull();
            assertThat(v106.getState().isApplied()).isTrue();
            assertThat(successfulVersionedMigrations(postgres)).isEqualTo(106);

            assertThat(projectName(postgres, existingProjectId)).isEqualTo("migration-fixture");
            assertThat(membershipPrincipal(postgres, membershipId))
                    .isEqualTo("synthetic-existing-subject");
            assertThat(reservationCount(postgres)).isZero();

            insertProjectAfterV106(postgres);
            assertThat(reservationCount(postgres)).isEqualTo(1);
            assertThat(projectName(postgres, existingProjectId)).isEqualTo("migration-fixture");
            assertThat(membershipPrincipal(postgres, membershipId))
                    .isEqualTo("synthetic-existing-subject");
        }
    }

    private static Flyway flyway(PostgreSQLContainer<?> postgres, String target) {
        var configuration = Flyway.configure()
                .dataSource(postgres.getJdbcUrl(), postgres.getUsername(), postgres.getPassword())
                .locations("classpath:db/migration");
        if (target != null) {
            configuration.target(target);
            if (target.equals("105")) {
                configuration.ignoreMigrationPatterns("*:pending");
            }
        }
        return configuration.load();
    }

    private static void createInstallationIdentity(PostgreSQLContainer<?> postgres)
            throws Exception {
        try (Connection connection = connection(postgres);
                Statement statement = connection.createStatement()) {
            statement.execute("CREATE SCHEMA devlog_installation");
            statement.execute("""
                    CREATE TABLE devlog_installation.identity (
                        singleton BOOLEAN PRIMARY KEY DEFAULT true CHECK (singleton),
                        installation_id TEXT NOT NULL,
                        issuer TEXT NOT NULL
                    )
                    """);
            statement.execute("""
                    INSERT INTO devlog_installation.identity
                        (installation_id, issuer)
                    VALUES ('devlog-0297testfixture',
                            'http://devlog.localhost:18084/realms/devlog')
                    """);
        }
    }

    private static void insertRepresentativeCoreData(
            PostgreSQLContainer<?> postgres, UUID projectId, UUID membershipId)
            throws Exception {
        try (Connection connection = connection(postgres);
                PreparedStatement project = connection.prepareStatement("""
                        INSERT INTO projects
                            (id, name, slug, description, status, created_at, updated_at)
                        VALUES (?, 'migration-fixture', 'migration-fixture',
                                'synthetic migration preservation fixture', 'ACTIVE', ?, ?)
                        """);
                PreparedStatement membership = connection.prepareStatement("""
                        INSERT INTO project_memberships (id, principal_id, project_id, role)
                        VALUES (?, 'synthetic-existing-subject', ?, 'PROJECT_OWNER')
                        """)) {
            Timestamp now = Timestamp.from(Instant.parse("2026-01-02T03:04:05Z"));
            project.setObject(1, projectId);
            project.setTimestamp(2, now);
            project.setTimestamp(3, now);
            assertThat(project.executeUpdate()).isEqualTo(1);
            membership.setObject(1, membershipId);
            membership.setObject(2, projectId);
            assertThat(membership.executeUpdate()).isEqualTo(1);
        }
    }

    private static void insertProjectAfterV106(PostgreSQLContainer<?> postgres)
            throws Exception {
        try (Connection connection = connection(postgres);
                PreparedStatement statement = connection.prepareStatement("""
                        INSERT INTO projects
                            (id, name, slug, description, status, created_at, updated_at)
                        VALUES (?, 'post-migration-fixture', 'post-migration-fixture',
                                'synthetic first-project reservation fixture', 'ACTIVE', now(), now())
                        """)) {
            statement.setObject(1, UUID.fromString("02970000-0000-4000-8000-000000000003"));
            assertThat(statement.executeUpdate()).isEqualTo(1);
        }
    }

    private static int successfulVersionedMigrations(PostgreSQLContainer<?> postgres)
            throws Exception {
        try (Connection connection = connection(postgres);
                Statement statement = connection.createStatement();
                ResultSet result = statement.executeQuery("""
                        SELECT count(*)
                        FROM flyway_schema_history
                        WHERE version IS NOT NULL AND success
                        """)) {
            result.next();
            return result.getInt(1);
        }
    }

    private static long reservationCount(PostgreSQLContainer<?> postgres) throws Exception {
        try (Connection connection = connection(postgres);
                Statement statement = connection.createStatement();
                ResultSet result = statement.executeQuery(
                        "SELECT count(*) FROM standalone_first_project")) {
            result.next();
            return result.getLong(1);
        }
    }

    private static String projectName(PostgreSQLContainer<?> postgres, UUID projectId)
            throws Exception {
        try (Connection connection = connection(postgres);
                PreparedStatement statement = connection.prepareStatement(
                        "SELECT name FROM projects WHERE id = ?")) {
            statement.setObject(1, projectId);
            try (ResultSet result = statement.executeQuery()) {
                if (!result.next()) {
                    throw new AssertionError("representative project disappeared");
                }
                return result.getString(1);
            }
        }
    }

    private static String membershipPrincipal(
            PostgreSQLContainer<?> postgres, UUID membershipId) throws Exception {
        try (Connection connection = connection(postgres);
                PreparedStatement statement = connection.prepareStatement(
                        "SELECT principal_id FROM project_memberships WHERE id = ?")) {
            statement.setObject(1, membershipId);
            try (ResultSet result = statement.executeQuery()) {
                if (!result.next()) {
                    throw new AssertionError("representative membership disappeared");
                }
                return result.getString(1);
            }
        }
    }

    private static Connection connection(PostgreSQLContainer<?> postgres) throws Exception {
        return DriverManager.getConnection(
                postgres.getJdbcUrl(), postgres.getUsername(), postgres.getPassword());
    }
}
