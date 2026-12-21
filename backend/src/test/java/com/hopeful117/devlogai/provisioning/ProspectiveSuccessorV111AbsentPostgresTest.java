package com.hopeful117.devlogai.provisioning;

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
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

/**
 * ADR-093 D12/D13 (V111 capability): with the V110 baseline schema but without V111, successor recording must refuse
 * before any receipt is written. This test runs against an isolated Testcontainers database that applies V106-V110 only.
 */
@Testcontainers
class ProspectiveSuccessorV111AbsentPostgresTest {
    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17");
    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final String ISSUER = FirstProjectCommand.ISSUER;
    private static final String SERVICE_SECRET = "1".repeat(64);
    private static final String CONFIG_TEXT = "{\"schemaVersion\":\"1\",\"canonicalizer\":\"devlog-config-canonical-v1\","
            + "\"observationSchema\":\"devlog-config-observation-v1\",\"members\":[]}";

    private JdbcTemplate db;
    private TransactionTemplate transactions;

    @BeforeEach
    void setUp() throws Exception {
        PGSimpleDataSource source = new PGSimpleDataSource();
        source.setUrl(POSTGRES.getJdbcUrl());
        source.setUser(POSTGRES.getUsername());
        source.setPassword(POSTGRES.getPassword());
        db = new JdbcTemplate(source);
        db.execute("DROP SCHEMA public CASCADE");
        db.execute("CREATE SCHEMA public");
        db.execute("DROP SCHEMA IF EXISTS devlog_installation CASCADE");
        db.execute("CREATE SCHEMA devlog_installation");
        db.execute("CREATE TABLE devlog_installation.identity (singleton boolean PRIMARY KEY, installation_id text, issuer text)");
        db.update("INSERT INTO devlog_installation.identity VALUES (true, ?, ?)", INSTALLATION, ISSUER);
        var scripts = new ResourceDatabasePopulator();
        scripts.addScripts(new ClassPathResource("db/migration/V1__create_projects_table.sql"),
                new ClassPathResource("db/migration/V54__create_project_memberships.sql"));
        scripts.execute(source);
        for (String migration : List.of(
                "V106__record_standalone_first_project.sql",
                "V107__record_project_owner_recoveries.sql",
                "V108__record_project_ownership_grants.sql",
                "V109__govern_personal_operator_additive_owner_recovery.sql",
                "V110__record_prospective_installation_baselines.sql")) {
            try (var stream = new ClassPathResource("db/migration/" + migration).getInputStream()) {
                db.execute(new String(stream.readAllBytes(), StandardCharsets.UTF_8));
            }
        }
        transactions = new TransactionTemplate(new DataSourceTransactionManager(source));
    }

    @Test
    void successorRecordingRefusesWhenV111TransitionPersistenceIsAbsent() {
        assertEquals(0, db.queryForObject("""
                SELECT count(*) FROM information_schema.columns
                 WHERE table_name = 'prospective_installation_successor_receipts'
                   AND column_name = 'application_transition_content'
                """, Integer.class));
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(Instant.parse("2026-12-21T12:00:00Z"), ZoneOffset.UTC));
        String configSha = ApplicationTransitionContent.sha256(CONFIG_TEXT);
        var unsigned = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                INSTALLATION, "a".repeat(64), "4".repeat(64), "5".repeat(64), "6".repeat(64),
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA, CONFIG_TEXT, configSha,
                "7".repeat(64), "8".repeat(64), "9".repeat(64), null);
        String mac = ProspectiveInstallationBaselineService.signSuccessorForOperations(unsigned, SERVICE_SECRET);
        var signed = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                INSTALLATION, "a".repeat(64), "4".repeat(64), "5".repeat(64), "6".repeat(64),
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA, CONFIG_TEXT, configSha,
                "7".repeat(64), "8".repeat(64), "9".repeat(64), mac);
        var error = assertThrows(RuntimeException.class, () -> transactions.execute(status ->
                baseline.recordSuccessor(signed, SERVICE_SECRET)));
        assertEquals("Successor transition persistence requires migration V111.", error.getMessage());
        assertEquals(0, db.queryForObject("SELECT count(*) FROM prospective_installation_successor_receipts",
                Integer.class));
    }
}
