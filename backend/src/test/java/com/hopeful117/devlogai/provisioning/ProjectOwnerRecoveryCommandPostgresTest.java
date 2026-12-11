package com.hopeful117.devlogai.provisioning;

import org.junit.jupiter.api.Test;
import org.postgresql.ds.PGSimpleDataSource;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.springframework.security.oauth2.jwt.Jwt;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** plan and apply through the real Core command entry point against a real PostgreSQL database. */
@Testcontainers
class ProjectOwnerRecoveryCommandPostgresTest {
    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17");
    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final String DESTINATION = "92cb6415-6593-49d5-9158-118e28c7f226";
    private static final String ORPHAN = "16ceec97-0000-4000-8000-000000000001";
    private static final Map<String, String> ENV = Map.of(
            "DEVLOG_STANDALONE_INSTALLATION_ID", INSTALLATION,
            "KEYCLOAK_ISSUER_URI", FirstProjectCommand.ISSUER,
            "KEYCLOAK_AUDIENCE", "devlog-core");

    @Test
    void planThenApplyMovesOnlyTheSelectedMembershipAndIsIdempotent() throws Exception {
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
        db.update("INSERT INTO devlog_installation.identity VALUES (true, ?, ?)", INSTALLATION, FirstProjectCommand.ISSUER);
        var base = new ResourceDatabasePopulator();
        base.addScripts(new ClassPathResource("db/migration/V1__create_projects_table.sql"),
                new ClassPathResource("db/migration/V54__create_project_memberships.sql"));
        base.execute(dataSource);
        db.execute(script("db/migration/V107__record_project_owner_recoveries.sql"));

        UUID projectA = UUID.randomUUID();
        UUID projectB = UUID.randomUUID();
        insertProject(db, projectA, "a");
        insertProject(db, projectB, "b");
        UUID selected = UUID.randomUUID();
        UUID unselected = UUID.randomUUID();
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) VALUES (?, ?, ?, 'PROJECT_OWNER')",
                selected, ORPHAN, projectA);
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) VALUES (?, ?, ?, 'PROJECT_OWNER')",
                unselected, ORPHAN, projectB);

        Clock clock = Clock.fixed(Instant.parse("2026-12-11T10:00:00Z"), ZoneOffset.UTC);
        var decode = (java.util.function.BiFunction<String, String, Jwt>) (issuer, token) -> fresh(clock);
        var opener = (java.util.function.Function<Map<String, String>, ProjectOwnerRecoveryCommand.Session>)
                env -> ProjectOwnerRecoveryCommand.sessionOf(dataSource);

        // plan: read-only, prints the digest to authorise.
        ByteArrayOutputStream planOut = new ByteArrayOutputStream();
        int planStatus = ProjectOwnerRecoveryCommand.invoke(
                new String[]{ProjectOwnerRecoveryCommand.NAME, "plan", INSTALLATION, DESTINATION, selected.toString()},
                ENV, new ByteArrayInputStream(new byte[0]), new PrintStream(planOut), new PrintStream(new ByteArrayOutputStream()),
                clock, decode, opener);
        assertEquals(0, planStatus);
        String planText = planOut.toString(StandardCharsets.UTF_8);
        String digest = planText.lines().filter(l -> l.startsWith("Plan digest: "))
                .findFirst().orElseThrow().substring("Plan digest: ".length()).trim();
        assertEquals(64, digest.length());
        assertEquals(ORPHAN, db.queryForObject("SELECT principal_id FROM project_memberships WHERE id = ?", String.class, selected));

        // apply with the authorised digest and a fresh identity proof on stdin.
        ByteArrayOutputStream applyOut = new ByteArrayOutputStream();
        int applyStatus = ProjectOwnerRecoveryCommand.invoke(
                new String[]{ProjectOwnerRecoveryCommand.NAME, "apply", INSTALLATION, DESTINATION, digest, selected.toString()},
                ENV, new ByteArrayInputStream("a.b.c".getBytes(StandardCharsets.US_ASCII)),
                new PrintStream(applyOut), new PrintStream(new ByteArrayOutputStream()), clock, decode, opener);
        assertEquals(0, applyStatus);
        assertTrue(applyOut.toString(StandardCharsets.UTF_8).startsWith("Applied ownership recovery"));
        assertEquals(DESTINATION, db.queryForObject("SELECT principal_id FROM project_memberships WHERE id = ?", String.class, selected));
        // The membership not selected keeps the orphaned principal.
        assertEquals(ORPHAN, db.queryForObject("SELECT principal_id FROM project_memberships WHERE id = ?", String.class, unselected));

        // Re-running the same authorised apply is idempotent.
        ByteArrayOutputStream againOut = new ByteArrayOutputStream();
        int againStatus = ProjectOwnerRecoveryCommand.invoke(
                new String[]{ProjectOwnerRecoveryCommand.NAME, "apply", INSTALLATION, DESTINATION, digest, selected.toString()},
                ENV, new ByteArrayInputStream("a.b.c".getBytes(StandardCharsets.US_ASCII)),
                new PrintStream(againOut), new PrintStream(new ByteArrayOutputStream()), clock, decode, opener);
        assertEquals(0, againStatus);
        assertTrue(againOut.toString(StandardCharsets.UTF_8).startsWith("Already applied"));
    }

    private static String script(String path) throws Exception {
        try (var stream = new ClassPathResource(path).getInputStream()) {
            return new String(stream.readAllBytes(), StandardCharsets.UTF_8);
        }
    }

    private static void insertProject(JdbcTemplate db, UUID id, String slug) {
        db.update("INSERT INTO projects (id, name, slug, status, created_at, updated_at) "
                + "VALUES (?, ?, ?, 'ACTIVE', now(), now())", id, "Project " + slug, slug);
    }

    private static Jwt fresh(Clock clock) {
        Instant now = clock.instant();
        return Jwt.withTokenValue("a.b.c")
                .header("alg", "RS256")
                .issuer(FirstProjectCommand.ISSUER)
                .audience(List.of("devlog-core"))
                .claim("azp", "devlog-core")
                .claim("typ", "ID")
                .subject(DESTINATION)
                .issuedAt(now.minusSeconds(30))
                .expiresAt(now.plusSeconds(240))
                .build();
    }
}
