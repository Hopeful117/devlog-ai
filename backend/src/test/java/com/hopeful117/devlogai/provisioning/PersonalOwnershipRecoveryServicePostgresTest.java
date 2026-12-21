package com.hopeful117.devlogai.provisioning;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.postgresql.ds.PGSimpleDataSource;
import org.springframework.dao.DataAccessException;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.springframework.security.oauth2.jwt.Jwt;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.images.builder.Transferable;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.springframework.transaction.support.TransactionTemplate;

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
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.function.BiFunction;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

@Testcontainers
class PersonalOwnershipRecoveryServicePostgresTest {
    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17");
    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final String ISSUER = FirstProjectCommand.ISSUER;
    private static final String BENEFICIARY = "92cb6415-6593-49d5-9158-118e28c7f226";
    private static final String OPERATOR = "4a418a99-cecc-41d9-8345-38efc80eae83";
    private static final String SERVICE_SECRET = "1".repeat(64);
    private static final String BACKUP_SHA256 = "2".repeat(64);
    private static final String RELEASE_SHA256 = "3".repeat(64);
    private static final Instant NOW = Instant.parse("2026-12-18T12:00:00Z");
    private record RestoredDatabase(JdbcTemplate jdbc, PGSimpleDataSource source) { }
    private JdbcTemplate db;
    private TransactionTemplate transactions;
    private PersonalOwnershipRecoveryService service;
    /** The live Flyway-history digest of this isolated database (ADR-093 D13, residual B). */
    private String liveMigrationFingerprint;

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
        db.execute(FLYWAY_HISTORY_DDL);
        var scripts = new ResourceDatabasePopulator();
        scripts.addScripts(new ClassPathResource("db/migration/V1__create_projects_table.sql"),
                new ClassPathResource("db/migration/V54__create_project_memberships.sql"));
        scripts.execute(source);
        recordFlywayHistory("V1__create_projects_table.sql");
        recordFlywayHistory("V54__create_project_memberships.sql");
        for (String migration : List.of(
                "V106__record_standalone_first_project.sql",
                "V107__record_project_owner_recoveries.sql",
                "V108__record_project_ownership_grants.sql",
                "V109__govern_personal_operator_additive_owner_recovery.sql",
                "V110__record_prospective_installation_baselines.sql",
                "V111__persist_prospective_successor_transition_content.sql")) {
            try (var stream = new ClassPathResource("db/migration/" + migration).getInputStream()) {
                db.execute(new String(stream.readAllBytes(), StandardCharsets.UTF_8));
            }
            recordFlywayHistory(migration);
        }
        liveMigrationFingerprint = ProspectiveInstallationBaselineService.migrationHistoryDigest(db);
        transactions = new TransactionTemplate(new DataSourceTransactionManager(source));
        service = new PersonalOwnershipRecoveryService(db, Clock.fixed(NOW, ZoneOffset.UTC));
    }

    /** Isolated-container emulation of Flyway's history table for the subset of migrations applied here. */
    private static final String FLYWAY_HISTORY_DDL = """
            CREATE TABLE flyway_schema_history (
                installed_rank INTEGER PRIMARY KEY,
                version VARCHAR(50),
                checksum INTEGER,
                success BOOLEAN NOT NULL)
            """;

    private void recordFlywayHistory(String file) throws java.io.IOException {
        byte[] bytes;
        try (var stream = new ClassPathResource("db/migration/" + file).getInputStream()) {
            bytes = stream.readAllBytes();
        }
        var crc = new java.util.zip.CRC32();
        crc.update(bytes);
        String version = file.substring(1, file.indexOf("__"));
        db.update("INSERT INTO flyway_schema_history (installed_rank, version, checksum, success)"
                + " VALUES ((SELECT COALESCE(MAX(installed_rank), 0) + 1 FROM flyway_schema_history), ?, ?, true)",
                version, (int) crc.getValue());
    }

    @Test
    void enrollmentPlanAuthorizationAndGrantAreAtomicAndExactReplayDoesNotDuplicate() {
        establishBaseline();
        UUID project = projectWithOwner("old-owner");
        UUID protection = UUID.randomUUID();
        var operatorEnrollment = enrollment(UUID.randomUUID());

        var plan = transactions.execute(status -> service.plan(INSTALLATION, ISSUER, project,
                human(BENEFICIARY, "beneficiary-plan-01"), human(OPERATOR, "operator-plan-01"),
                protection(project, protection, BENEFICIARY, OPERATOR, null), baselineTip()));
        String confirmation = "AUTHORIZE PERSONAL PROJECT OWNER " + INSTALLATION + " "
                + project + " " + BENEFICIARY + " " + plan.digest();
        var authorization = transactions.execute(status -> service.issue(INSTALLATION, ISSUER, project,
                human(BENEFICIARY, "beneficiary-auth-01"), human(OPERATOR, "operator-auth-01"),
                protection(project, protection, BENEFICIARY, OPERATOR, plan.digest()),
                UUID.randomUUID(), plan.digest(), confirmation, baselineTip()));
        UUID operation = authorization.operationId();

        var outcome = transactions.execute(status -> service.apply(authorization.authorizationId(), operation,
                project, human(BENEFICIARY, "beneficiary-apply-01"), human(OPERATOR, "operator-apply-01"),
                plan.digest(), protection(project, protection, BENEFICIARY, OPERATOR, plan.digest()),
                authorization.capability(), baselineTip()));
        assertTrue(outcome.applied());
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM project_memberships
                 WHERE project_id = ? AND principal_id = ? AND role = 'PROJECT_OWNER'
                """, Integer.class, project, BENEFICIARY));
        assertEquals("CONSUMED", db.queryForObject("""
                SELECT state FROM ownership_recovery_authorizations WHERE authorization_id = ?
                """, String.class, authorization.authorizationId()));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM project_ownership_grants
                 WHERE authorization_id = ? AND grant_kind = 'ADDITIVE_RECOVERY'
                """, Integer.class, authorization.authorizationId()));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM project_ownership_grant_changes
                 WHERE operation_id = ? AND action = 'INSERTED' AND previous_role IS NULL
                """, Integer.class, operation));

        var replay = transactions.execute(status -> service.apply(authorization.authorizationId(), operation,
                project, human(BENEFICIARY, "beneficiary-replay-01"), human(OPERATOR, "operator-replay-01"),
                plan.digest(), protection(project, protection, BENEFICIARY, OPERATOR, plan.digest()),
                authorization.capability(), baselineTip()));
        assertTrue(!replay.applied());
        assertEquals(outcome.membership(), replay.membership());
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM project_memberships
                 WHERE project_id = ? AND principal_id = ? AND role = 'PROJECT_OWNER'
                """, Integer.class, project, BENEFICIARY));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM personal_installation_operator_enrollments
                 WHERE operation_id = ? AND state = 'ACTIVE'
                """, Integer.class, operatorEnrollment));
    }

    @Test
    void prospectiveBaselineConsumesExactPlanAuthorityAtomicallyAndReconcilesReadOnly() {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        VerifiedRecoveryHuman owner = human(BENEFICIARY, "baseline-human-0001");
        UUID operation = UUID.randomUUID();
        UUID protection = UUID.randomUUID();
        String configuration = "{\"schemaVersion\":\"1\",\"canonicalizer\":\"devlog-config-canonical-v1\","
                + "\"observationSchema\":\"devlog-config-observation-v1\",\"members\":[]}";
        String configDigest = sha256(configuration);
        var unsigned = new ProspectiveInstallationBaselineService.Evidence(
                INSTALLATION, ISSUER, BENEFICIARY, operation,
                "a".repeat(64), "b".repeat(64), "c".repeat(64),
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA,
                configuration, configDigest, "d".repeat(64), "e".repeat(64),
                protection, "f".repeat(64), "1".repeat(64), null);
        var evidence = new ProspectiveInstallationBaselineService.Evidence(
                unsigned.installation(), unsigned.issuer(), unsigned.subject(), unsigned.operationId(),
                unsigned.operationsManifest(), unsigned.candidateManifest(), unsigned.releaseManifest(),
                unsigned.configurationSchema(), unsigned.configurationObservation(),
                unsigned.configurationObservationSha256(), unsigned.runtimeObservationSha256(),
                unsigned.stateObservationSha256(), unsigned.protectionReference(),
                unsigned.protectionSha256(), unsigned.protectionEvidenceSha256(),
                ProspectiveInstallationBaselineService.signForOperations(unsigned, SERVICE_SECRET));
        String plan = ProspectiveInstallationBaselineService.planDigest(evidence);
        String confirmation = "AUTHORIZE PERSONAL PROSPECTIVE BASELINE "
                + INSTALLATION + " " + operation + " " + plan;

        assertEquals(INSTALLATION, transactions.execute(status ->
                baseline.assess(INSTALLATION, ISSUER, owner, operation)).installation());
        var authorization = transactions.execute(status ->
                baseline.issue(evidence, owner, confirmation, SERVICE_SECRET));
        var receipt = transactions.execute(status -> baseline.apply(
                evidence, owner, authorization.authorizationId(), authorization.capability(),
                confirmation, SERVICE_SECRET));
        assertTrue(receipt.created());
        assertEquals("CONSUMED", db.queryForObject("""
                SELECT state FROM exceptional_installation_recovery_authorizations
                 WHERE authorization_id = ?
                """, String.class, authorization.authorizationId()));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM prospective_installation_baselines WHERE installation_id = ?
                """, Integer.class, INSTALLATION));
        var replay = transactions.execute(status ->
                baseline.apply(evidence, owner, authorization.authorizationId(),
                        authorization.capability(), confirmation, SERVICE_SECRET));
        assertFalse(replay.created());
        assertEquals(receipt.baselineId(), replay.baselineId());
        assertEquals(receipt.baselineId(), transactions.execute(status ->
                baseline.reconcile(INSTALLATION, ISSUER, operation)).baselineId());
        var signedFirst = signedSuccessor("a".repeat(64), "4".repeat(64), "5".repeat(64), "6".repeat(64),
                "b".repeat(64), "c".repeat(64), configuration, "7".repeat(64), "8".repeat(64));
        var successor = signedFirst.evidence();
        var successorContent = signedFirst.content();
        var successorReceipt = transactions.execute(status ->
                baseline.recordSuccessor(successor, successorContent, SERVICE_SECRET));
        assertTrue(successorReceipt.created());
        assertEquals(receipt.baselineId(), successorReceipt.baselineId());
        var successorReplay = transactions.execute(status ->
                baseline.recordSuccessor(successor, successorContent, SERVICE_SECRET));
        assertFalse(successorReplay.created());
        assertEquals(successorReceipt.receiptId(), successorReplay.receiptId());
        var conflictingReplayUnsigned = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                successor.installation(), successor.predecessorOperationsManifest(),
                successor.successorOperationsManifest(), successor.candidateManifest(),
                successor.releaseManifest(), successor.configurationSchema(),
                successor.configurationObservation(), successor.configurationObservationSha256(),
                "f".repeat(64), successor.stateObservationSha256(), "e".repeat(64), null, "9".repeat(64));
        var conflictingReplay = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                conflictingReplayUnsigned.installation(), conflictingReplayUnsigned.predecessorOperationsManifest(),
                conflictingReplayUnsigned.successorOperationsManifest(), conflictingReplayUnsigned.candidateManifest(),
                conflictingReplayUnsigned.releaseManifest(), conflictingReplayUnsigned.configurationSchema(),
                conflictingReplayUnsigned.configurationObservation(),
                conflictingReplayUnsigned.configurationObservationSha256(),
                conflictingReplayUnsigned.runtimeObservationSha256(),
                conflictingReplayUnsigned.stateObservationSha256(),
                conflictingReplayUnsigned.transitionEvidenceSha256(),
                ProspectiveInstallationBaselineService.signSuccessorForOperations(
                        conflictingReplayUnsigned, SERVICE_SECRET), conflictingReplayUnsigned.applicationTransitionSha256());
        assertThrows(RuntimeException.class, () -> transactions.execute(status ->
                baseline.recordSuccessor(conflictingReplay, SERVICE_SECRET)));
        String evolvedConfiguration = """
                {"schemaVersion":"1","canonicalizer":"devlog-config-canonical-v1",
                 "observationSchema":"devlog-config-observation-v1",
                 "members":[{"memberId":"file:.env","present":true,"commitment":"e"}]}
                """.strip();
        var next = signedSuccessor("4".repeat(64), "5".repeat(64), "6".repeat(64), "7".repeat(64),
                "5".repeat(64), "6".repeat(64), evolvedConfiguration, "8".repeat(64), "9".repeat(64));
        assertTrue(transactions.execute(status ->
                baseline.recordSuccessor(next.evidence(), next.content(), SERVICE_SECRET)).created());
        var wrongLineage = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                INSTALLATION, "b".repeat(64), "c".repeat(64), "6".repeat(64), "7".repeat(64),
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA, configuration, configDigest,
                "8".repeat(64), "9".repeat(64), "d".repeat(64), null, "9".repeat(64));
        var signedWrongLineage = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                wrongLineage.installation(), wrongLineage.predecessorOperationsManifest(),
                wrongLineage.successorOperationsManifest(), wrongLineage.candidateManifest(),
                wrongLineage.releaseManifest(), wrongLineage.configurationSchema(),
                wrongLineage.configurationObservation(), wrongLineage.configurationObservationSha256(),
                wrongLineage.runtimeObservationSha256(), wrongLineage.stateObservationSha256(),
                wrongLineage.transitionEvidenceSha256(),
                ProspectiveInstallationBaselineService.signSuccessorForOperations(
                        wrongLineage, SERVICE_SECRET), wrongLineage.applicationTransitionSha256());
        assertThrows(RuntimeException.class, () -> transactions.execute(status ->
                baseline.recordSuccessor(signedWrongLineage, SERVICE_SECRET)));
        assertThrows(RuntimeException.class, () -> transactions.execute(status ->
                baseline.recordSuccessor(signedWrongLineage, "2".repeat(64))));
        String unsupportedConfiguration = """
                {"schemaVersion":"2","canonicalizer":"devlog-config-canonical-v2",
                 "observationSchema":"devlog-config-observation-v2","members":[]}
                """.strip();
        var unsupported = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                INSTALLATION, "5".repeat(64), "c".repeat(64), "6".repeat(64), "7".repeat(64),
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA, unsupportedConfiguration,
                sha256(unsupportedConfiguration), "8".repeat(64), "9".repeat(64), "d".repeat(64), null, "9".repeat(64));
        var signedUnsupported = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                unsupported.installation(), unsupported.predecessorOperationsManifest(),
                unsupported.successorOperationsManifest(), unsupported.candidateManifest(),
                unsupported.releaseManifest(), unsupported.configurationSchema(),
                unsupported.configurationObservation(), unsupported.configurationObservationSha256(),
                unsupported.runtimeObservationSha256(), unsupported.stateObservationSha256(),
                unsupported.transitionEvidenceSha256(),
                ProspectiveInstallationBaselineService.signSuccessorForOperations(
                        unsupported, SERVICE_SECRET), unsupported.applicationTransitionSha256());
        assertThrows(RuntimeException.class, () -> transactions.execute(status ->
                baseline.recordSuccessor(signedUnsupported, SERVICE_SECRET)));
        var wrongInstallation = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                "devlog-ffffffffffffffff", "5".repeat(64), "d".repeat(64), "6".repeat(64),
                "7".repeat(64), ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA,
                evolvedConfiguration, sha256(evolvedConfiguration),
                "8".repeat(64), "9".repeat(64), "e".repeat(64), null, "9".repeat(64));
        var signedWrongInstallation = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                wrongInstallation.installation(), wrongInstallation.predecessorOperationsManifest(),
                wrongInstallation.successorOperationsManifest(), wrongInstallation.candidateManifest(),
                wrongInstallation.releaseManifest(), wrongInstallation.configurationSchema(),
                wrongInstallation.configurationObservation(), wrongInstallation.configurationObservationSha256(),
                wrongInstallation.runtimeObservationSha256(), wrongInstallation.stateObservationSha256(),
                wrongInstallation.transitionEvidenceSha256(),
                ProspectiveInstallationBaselineService.signSuccessorForOperations(
                        wrongInstallation, SERVICE_SECRET), wrongInstallation.applicationTransitionSha256());
        assertThrows(RuntimeException.class, () -> transactions.execute(status ->
                baseline.recordSuccessor(signedWrongInstallation, SERVICE_SECRET)));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM prospective_installation_baselines
                 WHERE baseline_id = ? AND authorization_id = ?
                """, Integer.class, receipt.baselineId(), authorization.authorizationId()));
        assertEquals("CONSUMED", db.queryForObject("""
                SELECT state FROM exceptional_installation_recovery_authorizations WHERE authorization_id = ?
                """, String.class, authorization.authorizationId()));
        assertEquals(2, db.queryForObject("""
                SELECT count(*) FROM prospective_installation_successor_receipts WHERE baseline_id = ?
                """, Integer.class, receipt.baselineId()));
        assertThrows(RuntimeException.class, () -> transactions.execute(status ->
                baseline.assess(INSTALLATION, ISSUER, owner, UUID.randomUUID())));
        assertThrows(RuntimeException.class, () -> db.update("""
                UPDATE prospective_installation_baselines SET issuer = 'https://attacker.invalid'
                 WHERE baseline_id = ?
                """, receipt.baselineId()));
        UUID enrollmentOperation = UUID.randomUUID();
        var enrollment = transactions.execute(status -> service.enroll(
                INSTALLATION, ISSUER, human(BENEFICIARY, "baseline-enroll-proof-01"),
                human(BENEFICIARY, "baseline-enroll-proof-02"), "FRESH_BOOTSTRAP",
                enrollmentOperation,
                "ENROLL PERSONAL OPERATOR " + INSTALLATION + " " + BENEFICIARY));
        assertTrue(enrollment.created());
        assertEquals("FRESH_BOOTSTRAP", enrollment.mode());
    }

    @Test
    void typedCoreCommandEstablishesAndConsumesBaselineWithSyntheticTestHumanEvidence() {
        // TEST ONLY: the decoder below supplies a synthetic, short-lived human
        // JWT to exercise the exact typed Core command; no real authentication
        // or human confirmation is represented by this fixture.
        String configuration = "{\"schemaVersion\":\"1\",\"canonicalizer\":\"devlog-config-canonical-v1\","
                + "\"observationSchema\":\"devlog-config-observation-v1\",\"members\":[]}";
        UUID operation = UUID.randomUUID();
        UUID protection = UUID.randomUUID();
        var unsigned = new ProspectiveInstallationBaselineService.Evidence(
                INSTALLATION, ISSUER, BENEFICIARY, operation, "a".repeat(64), "b".repeat(64),
                "c".repeat(64), ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA,
                configuration, sha256(configuration), "d".repeat(64), "e".repeat(64), protection,
                "f".repeat(64), "1".repeat(64), null);
        var evidence = new ProspectiveInstallationBaselineService.Evidence(
                unsigned.installation(), unsigned.issuer(), unsigned.subject(), unsigned.operationId(),
                unsigned.operationsManifest(), unsigned.candidateManifest(), unsigned.releaseManifest(),
                unsigned.configurationSchema(), unsigned.configurationObservation(),
                unsigned.configurationObservationSha256(), unsigned.runtimeObservationSha256(),
                unsigned.stateObservationSha256(), unsigned.protectionReference(),
                unsigned.protectionSha256(), unsigned.protectionEvidenceSha256(),
                ProspectiveInstallationBaselineService.signForOperations(unsigned, SERVICE_SECRET));
        String plan = ProspectiveInstallationBaselineService.planDigest(evidence);
        String confirmation = "AUTHORIZE PERSONAL PROSPECTIVE BASELINE "
                + INSTALLATION + " " + operation + " " + plan;
        String token = "a.b.c";
        Jwt humanJwt = jwt(BENEFICIARY, "synthetic-test-baseline-human-01", true, false);
        Map<String, String> env = Map.of(
                "DEVLOG_STANDALONE_INSTALLATION_ID", INSTALLATION,
                "KEYCLOAK_ISSUER_URI", ISSUER,
                "KEYCLOAK_AUDIENCE", "devlog-core",
                "KEYCLOAK_MCP_AGENT_PRINCIPAL_ID", OPERATOR,
                "DEVLOG_SERVICE_AUTH_SECRET", SERVICE_SECRET,
                "DB_URL", POSTGRES.getJdbcUrl(),
                "DB_USERNAME", POSTGRES.getUsername(),
                "DB_PASSWORD", POSTGRES.getPassword());
        var authorizeOutput = new ByteArrayOutputStream();
        assertEquals(0, invokeBaselineCommand(
                new String[]{"personal-installation-baseline", "authorize", INSTALLATION,
                        operation.toString(), BENEFICIARY, "a".repeat(64), "b".repeat(64),
                        "c".repeat(64), ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA,
                        sha256(configuration), "d".repeat(64), "e".repeat(64), protection.toString(),
                        "f".repeat(64), "1".repeat(64), evidence.localContextMac()},
                env, configuration + "\n" + confirmation + "\n" + token + "\n",
                authorizeOutput, (issuer, raw) -> humanJwt));
        var fields = java.util.Arrays.stream(authorizeOutput.toString().split("\\R"))
                .filter(line -> line.contains("=")).map(line -> line.split("=", 2))
                .collect(java.util.stream.Collectors.toMap(pair -> pair[0], pair -> pair[1]));
        var applyOutput = new ByteArrayOutputStream();
        assertEquals(0, invokeBaselineCommand(
                new String[]{"personal-installation-baseline", "apply", INSTALLATION,
                        operation.toString(), BENEFICIARY, fields.get("authorization"),
                        "a".repeat(64), "b".repeat(64), "c".repeat(64),
                        ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA,
                        sha256(configuration), "d".repeat(64), "e".repeat(64), protection.toString(),
                        "f".repeat(64), "1".repeat(64), evidence.localContextMac()},
                env, configuration + "\n" + confirmation + "\n" + token + "\n"
                        + fields.get("capability") + "\n",
                applyOutput, (issuer, raw) -> humanJwt));
        assertTrue(applyOutput.toString().startsWith("Established prospective baseline "));

        var cliSuccessor = signedSuccessor("a".repeat(64), "4".repeat(64), "5".repeat(64), "6".repeat(64),
                "b".repeat(64), "c".repeat(64), configuration, "7".repeat(64), "8".repeat(64));
        var successor = cliSuccessor.evidence();
        var successorOutput = new ByteArrayOutputStream();
        assertEquals(0, invokeBaselineCommand(
                new String[]{"personal-installation-baseline", "successor", INSTALLATION,
                        "a".repeat(64), "4".repeat(64), "5".repeat(64), "6".repeat(64),
                        ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA, sha256(configuration),
                        "7".repeat(64), "8".repeat(64), successor.transitionEvidenceSha256(),
                        successor.localContextMac(), successor.applicationTransitionSha256()},
                env, configuration + "\n" + cliSuccessor.content() + "\n", successorOutput,
                (issuer, raw) -> humanJwt));
        assertTrue(successorOutput.toString().startsWith("Recorded baseline="));
        assertEquals("CONSUMED", db.queryForObject("""
                SELECT state FROM exceptional_installation_recovery_authorizations WHERE authorization_id = ?
                """, String.class, UUID.fromString(fields.get("authorization"))));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM prospective_installation_baselines WHERE installation_id = ?
                """, Integer.class, INSTALLATION));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM prospective_installation_successor_receipts
                 WHERE successor_operations_manifest_sha256 = ?
                """, Integer.class, "4".repeat(64)));
    }

    private int invokeBaselineCommand(String[] args, Map<String, String> env, String input,
                                      ByteArrayOutputStream output,
                                      BiFunction<String, String, Jwt> decode) {
        var errorOutput = new ByteArrayOutputStream();
        try (PrintStream out = new PrintStream(output, true, StandardCharsets.UTF_8);
             PrintStream err = new PrintStream(errorOutput, true, StandardCharsets.UTF_8)) {
            int result = PersonalInstallationBaselineCommand.invoke(
                    args, env, new ByteArrayInputStream(input.getBytes(StandardCharsets.UTF_8)),
                    out, err, Clock.fixed(NOW, ZoneOffset.UTC), decode);
            if (result != 0) {
                throw new AssertionError(errorOutput.toString(StandardCharsets.UTF_8));
            }
            return result;
        }
    }

    @Test
    void prospectiveBaselineRejectsUnboundConfigurationAndChangedPlan() {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        VerifiedRecoveryHuman owner = human(BENEFICIARY, "baseline-human-0002");
        UUID operation = UUID.randomUUID();
        String configuration = """
                {"schemaVersion":"1","canonicalizer":"devlog-config-canonical-v1",
                 "observationSchema":"devlog-config-observation-v1","members":[]}
                """.strip();
        var unsigned = new ProspectiveInstallationBaselineService.Evidence(
                INSTALLATION, ISSUER, BENEFICIARY, operation, "a".repeat(64), "b".repeat(64),
                "c".repeat(64), ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA,
                configuration, sha256(configuration), "d".repeat(64), "e".repeat(64), UUID.randomUUID(),
                "f".repeat(64), "1".repeat(64), null);
        var evidence = new ProspectiveInstallationBaselineService.Evidence(
                unsigned.installation(), unsigned.issuer(), unsigned.subject(), unsigned.operationId(),
                unsigned.operationsManifest(), unsigned.candidateManifest(), unsigned.releaseManifest(),
                unsigned.configurationSchema(), unsigned.configurationObservation(),
                unsigned.configurationObservationSha256(), unsigned.runtimeObservationSha256(),
                unsigned.stateObservationSha256(), unsigned.protectionReference(),
                unsigned.protectionSha256(), unsigned.protectionEvidenceSha256(),
                ProspectiveInstallationBaselineService.signForOperations(unsigned, SERVICE_SECRET));
        String plan = ProspectiveInstallationBaselineService.planDigest(evidence);
        String confirmation = "AUTHORIZE PERSONAL PROSPECTIVE BASELINE "
                + INSTALLATION + " " + operation + " " + plan;
        var authorization = transactions.execute(status ->
                baseline.issue(evidence, owner, confirmation, SERVICE_SECRET));
        assertThrows(RuntimeException.class, () -> transactions.execute(status ->
                baseline.apply(evidence, owner, authorization.authorizationId(),
                        "A".repeat(43), confirmation, SERVICE_SECRET)));
        var changed = new ProspectiveInstallationBaselineService.Evidence(
                evidence.installation(), evidence.issuer(), evidence.subject(), evidence.operationId(),
                evidence.operationsManifest(), evidence.candidateManifest(), evidence.releaseManifest(),
                evidence.configurationSchema(), evidence.configurationObservation(),
                evidence.configurationObservationSha256(), evidence.runtimeObservationSha256(),
                "2".repeat(64), evidence.protectionReference(), evidence.protectionSha256(),
                evidence.protectionEvidenceSha256(), evidence.localContextMac());
        assertThrows(RuntimeException.class, () -> transactions.execute(status ->
                baseline.apply(changed, owner, authorization.authorizationId(),
                        authorization.capability(), confirmation, SERVICE_SECRET)));
        assertEquals("ISSUED", db.queryForObject("""
                SELECT state FROM exceptional_installation_recovery_authorizations
                 WHERE authorization_id = ?
                """, String.class, authorization.authorizationId()));
    }

    @Test
    void successorContinuityRefusesUnsupportedConfigurationSchemaBeforeRecording() {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        String configuration = "{\"schemaVersion\":\"2\",\"canonicalizer\":\"devlog-config-canonical-v1\","
                + "\"observationSchema\":\"devlog-config-observation-v1\",\"members\":[]}";
        var unsigned = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                INSTALLATION, "a".repeat(64), "4".repeat(64), "5".repeat(64), "6".repeat(64),
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA, configuration,
                sha256(configuration), "7".repeat(64), "8".repeat(64), "9".repeat(64), null, "9".repeat(64));
        var successor = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                unsigned.installation(), unsigned.predecessorOperationsManifest(),
                unsigned.successorOperationsManifest(), unsigned.candidateManifest(),
                unsigned.releaseManifest(), unsigned.configurationSchema(),
                unsigned.configurationObservation(), unsigned.configurationObservationSha256(),
                unsigned.runtimeObservationSha256(), unsigned.stateObservationSha256(),
                unsigned.transitionEvidenceSha256(),
                ProspectiveInstallationBaselineService.signSuccessorForOperations(unsigned, SERVICE_SECRET), unsigned.applicationTransitionSha256());
        var error = assertThrows(RuntimeException.class, () -> transactions.execute(status ->
                baseline.recordSuccessor(successor, SERVICE_SECRET)));
        assertEquals("Configuration observation schema is unsupported.", error.getMessage());
        assertEquals(0, db.queryForObject(
                "SELECT count(*) FROM prospective_installation_successor_receipts", Integer.class));
    }

    @Test
    void prospectiveBaselineAuthorizationExpiresAndCanOnlyBeRevokedBeforeConsumption() {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        VerifiedRecoveryHuman owner = human(BENEFICIARY, "baseline-human-0003");
        UUID operation = UUID.randomUUID();
        String configuration = """
                {"schemaVersion":"1","canonicalizer":"devlog-config-canonical-v1",
                 "observationSchema":"devlog-config-observation-v1","members":[]}
                """.strip();
        var unsigned = new ProspectiveInstallationBaselineService.Evidence(
                INSTALLATION, ISSUER, BENEFICIARY, operation, "a".repeat(64), "b".repeat(64),
                "c".repeat(64), ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA,
                configuration, sha256(configuration), "d".repeat(64), "e".repeat(64), UUID.randomUUID(),
                "f".repeat(64), "1".repeat(64), null);
        var evidence = new ProspectiveInstallationBaselineService.Evidence(
                unsigned.installation(), unsigned.issuer(), unsigned.subject(), unsigned.operationId(),
                unsigned.operationsManifest(), unsigned.candidateManifest(), unsigned.releaseManifest(),
                unsigned.configurationSchema(), unsigned.configurationObservation(),
                unsigned.configurationObservationSha256(), unsigned.runtimeObservationSha256(),
                unsigned.stateObservationSha256(), unsigned.protectionReference(),
                unsigned.protectionSha256(), unsigned.protectionEvidenceSha256(),
                ProspectiveInstallationBaselineService.signForOperations(unsigned, SERVICE_SECRET));
        String plan = ProspectiveInstallationBaselineService.planDigest(evidence);
        String confirmation = "AUTHORIZE PERSONAL PROSPECTIVE BASELINE "
                + INSTALLATION + " " + operation + " " + plan;
        var authorization = transactions.execute(status ->
                baseline.issue(evidence, owner, confirmation, SERVICE_SECRET));
        var expired = new ProspectiveInstallationBaselineService(db,
                Clock.fixed(NOW.plusSeconds(ProspectiveInstallationBaselineService.AUTHORIZATION_LIFETIME.toSeconds()
                        + 1), ZoneOffset.UTC));
        assertThrows(RuntimeException.class, () -> transactions.execute(status ->
                expired.apply(evidence, owner, authorization.authorizationId(), authorization.capability(),
                        confirmation, SERVICE_SECRET)));
        assertEquals("ISSUED", db.queryForObject("""
                SELECT state FROM exceptional_installation_recovery_authorizations
                 WHERE authorization_id = ?
                """, String.class, authorization.authorizationId()));

        String revoke = "REVOKE PERSONAL BASELINE AUTHORIZATION "
                + authorization.authorizationId() + " " + INSTALLATION + " " + BENEFICIARY;
        transactions.executeWithoutResult(status ->
                expired.revoke(INSTALLATION, ISSUER, authorization.authorizationId(), owner, revoke));
        assertEquals("REVOKED", db.queryForObject("""
                SELECT state FROM exceptional_installation_recovery_authorizations
                 WHERE authorization_id = ?
                """, String.class, authorization.authorizationId()));
        assertEquals(2, db.queryForObject("""
                SELECT count(*) FROM exceptional_installation_recovery_events
                 WHERE authorization_id = ?
                """, Integer.class, authorization.authorizationId()));
        assertThrows(RuntimeException.class, () -> transactions.executeWithoutResult(status ->
                expired.revoke(INSTALLATION, ISSUER, authorization.authorizationId(), owner, revoke)));
    }

    /** ADR-093 D13 residual A: an enrolled installation may complete the explicit ceremony; enrollment is not required to be absent. */
    @Test
    void initialEstablishmentAfterOperatorEnrollmentIsAuthorizedAndNeverReplacesABaseline() {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        UUID enrollment = enrollment(UUID.randomUUID());
        establishBaseline();
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM prospective_installation_baselines WHERE installation_id = ?
                """, Integer.class, INSTALLATION));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM exceptional_installation_recovery_authorizations
                 WHERE installation_id = ? AND state = 'CONSUMED'
                """, Integer.class, INSTALLATION));
        assertEquals("ACTIVE", db.queryForObject("""
                SELECT state FROM personal_installation_operator_enrollments WHERE operation_id = ?
                """, String.class, enrollment));
        // Establishment never replaces an existing baseline, even for an enrolled installation.
        assertThrowsBlocked("A prospective baseline already exists; reset is not supported.",
                () -> transactions.execute(status -> baseline.assess(INSTALLATION, ISSUER,
                        human(BENEFICIARY, "replace-human-01"), UUID.randomUUID())));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM exceptional_installation_recovery_authorizations WHERE installation_id = ?
                """, Integer.class, INSTALLATION));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM ownership_recovery_authorizations", Integer.class));
    }

    /** ADR-093 D13 residual A: establishment before enrollment remains possible. */
    @Test
    void initialEstablishmentRemainsPossibleBeforeOperatorEnrollment() {
        establishBaseline();
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM prospective_installation_baselines WHERE installation_id = ?
                """, Integer.class, INSTALLATION));
        assertEquals(0, db.queryForObject("""
                SELECT count(*) FROM personal_installation_operator_enrollments WHERE installation_id = ?
                """, Integer.class, INSTALLATION));
    }

    /** ADR-093 D13 residual B: refuse a claimed fingerprint that differs from the live Flyway history. */
    @Test
    void successorRecordingRefusesMigrationFingerprintThatDoesNotMatchTheCurrentDatabase() {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        establishBaseline();
        var forged = signedSuccessor("a".repeat(64), "4".repeat(64), "5".repeat(64), "6".repeat(64),
                "b".repeat(64), "c".repeat(64), CONFIG_TEXT, "7".repeat(64), "8".repeat(64), "3".repeat(64));
        assertThrowsBlocked("Application transition migration fingerprint does not match the current database state.",
                () -> transactions.execute(status ->
                        baseline.recordSuccessor(forged.evidence(), forged.content(), SERVICE_SECRET)));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM prospective_installation_successor_receipts",
                Integer.class));
    }

    /** ADR-093 D13 residual B: the current database fingerprint is accepted at the protected recording boundary. */
    @Test
    void successorRecordingAcceptsTheCurrentDatabaseFingerprint() {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        establishBaseline();
        var current = signedSuccessor("a".repeat(64), "4".repeat(64), "5".repeat(64), "6".repeat(64),
                "b".repeat(64), "c".repeat(64), CONFIG_TEXT, "7".repeat(64), "8".repeat(64), liveMigrationFingerprint);
        assertTrue(transactions.execute(status ->
                baseline.recordSuccessor(current.evidence(), current.content(), SERVICE_SECRET)).created());
    }

    /** ADR-093 D13 residual B: missing migration evidence (no transition content) is refused; no receipt is written. */
    @Test
    void successorRecordingRefusesMissingMigrationEvidence() {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        establishBaseline();
        var signed = signedSuccessor("a".repeat(64), "4".repeat(64), "5".repeat(64), "6".repeat(64),
                "b".repeat(64), "c".repeat(64), CONFIG_TEXT, "7".repeat(64), "8".repeat(64), liveMigrationFingerprint);
        assertThrowsBlocked("Successor continuity requires authenticated application transition and migration evidence.",
                () -> transactions.execute(status -> baseline.recordSuccessor(signed.evidence(), null, SERVICE_SECRET)));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM prospective_installation_successor_receipts",
                Integer.class));
    }

    /** ADR-093 D13 residual B: malformed migration evidence is refused before any state is written. */
    @Test
    void successorRecordingRefusesMalformedMigrationEvidence() {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        establishBaseline();
        var malformed = signedSuccessor("a".repeat(64), "4".repeat(64), "5".repeat(64), "6".repeat(64),
                "b".repeat(64), "c".repeat(64), CONFIG_TEXT, "7".repeat(64), "8".repeat(64), "not-a-fingerprint");
        assertThrowsBlocked("Application transition evidence is malformed.",
                () -> transactions.execute(status ->
                        baseline.recordSuccessor(malformed.evidence(), malformed.content(), SERVICE_SECRET)));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM prospective_installation_successor_receipts",
                Integer.class));
    }

    /**
     * ADR-093 D13 residual B: a historical receipt is never re-compared with later state. After a later migration is
     * recorded in the isolated history, the identical recorded evidence still replays to its original receipt.
     */
    @Test
    void historicalSuccessorRemainsUsableAfterLaterMigrationWithoutRecheck() throws Exception {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        establishBaseline();
        var recorded = signedSuccessor("a".repeat(64), "4".repeat(64), "5".repeat(64), "6".repeat(64),
                "b".repeat(64), "c".repeat(64), CONFIG_TEXT, "7".repeat(64), "8".repeat(64), liveMigrationFingerprint);
        var original = transactions.execute(status ->
                baseline.recordSuccessor(recorded.evidence(), recorded.content(), SERVICE_SECRET));
        // Simulated later authorized migration in the isolated test history (not an operational database).
        db.update("INSERT INTO flyway_schema_history (installed_rank, version, checksum, success)"
                + " VALUES ((SELECT MAX(installed_rank) + 1 FROM flyway_schema_history), '112', 0, true)");
        assertFalse(liveMigrationFingerprint.equals(ProspectiveInstallationBaselineService.migrationHistoryDigest(db)));
        var replay = transactions.execute(status ->
                baseline.recordSuccessor(recorded.evidence(), recorded.content(), SERVICE_SECRET));
        assertFalse(replay.created());
        assertEquals(original.receiptId(), replay.receiptId());
    }

    /** ADR-093 D13 residual C: a corrupted originating authority (human subject) is refused by ownership recovery. */
    @Test
    void ownershipRecoveryRefusesInconsistentOriginatingAuthority() {
        establishBaseline();
        enrollment(UUID.randomUUID());
        UUID project = projectWithOwner("inconsistent-authority-owner");
        UUID protection = UUID.randomUUID();
        withAuthorizationCorruption("UPDATE exceptional_installation_recovery_authorizations SET human_subject = ?",
                "someone-else-" + UUID.randomUUID());
        assertThrowsBlocked("Fresh personal bootstrap requires an applicable immutable prospective baseline.",
                () -> service.plan(INSTALLATION, ISSUER, project, human(BENEFICIARY, "inconsistent-plan-01"),
                        human(OPERATOR, "inconsistent-operator-01"),
                        protection(project, protection, BENEFICIARY, OPERATOR, null), baselineTip()));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM ownership_recovery_authorizations", Integer.class));
    }

    /** ADR-093 D13 residual C: a baseline whose originating authority is not CONSUMED is refused. */
    @Test
    void ownershipRecoveryRefusesUnconsumedOriginatingAuthority() {
        establishBaseline();
        enrollment(UUID.randomUUID());
        UUID project = projectWithOwner("unconsumed-authority-owner");
        UUID protection = UUID.randomUUID();
        withAuthorizationCorruption("UPDATE exceptional_installation_recovery_authorizations"
                + " SET state = 'ISSUED', consumed_at = NULL");
        assertThrowsBlocked("Fresh personal bootstrap requires an applicable immutable prospective baseline.",
                () -> service.plan(INSTALLATION, ISSUER, project, human(BENEFICIARY, "unconsumed-plan-01"),
                        human(OPERATOR, "unconsumed-operator-01"),
                        protection(project, protection, BENEFICIARY, OPERATOR, null), baselineTip()));
    }

    /** ADR-093 D13 residual C: a baseline whose originating confirmation does not match is refused. */
    @Test
    void ownershipRecoveryRefusesMismatchedOriginatingConfirmation() {
        establishBaseline();
        enrollment(UUID.randomUUID());
        UUID project = projectWithOwner("mismatched-confirmation-owner");
        UUID protection = UUID.randomUUID();
        withAuthorizationCorruption("UPDATE prospective_installation_baselines SET confirmation_sha256 = ?",
                "e".repeat(64));
        assertThrowsBlocked("Fresh personal bootstrap requires an applicable immutable prospective baseline.",
                () -> service.plan(INSTALLATION, ISSUER, project, human(BENEFICIARY, "mismatch-plan-01"),
                        human(OPERATOR, "mismatch-operator-01"),
                        protection(project, protection, BENEFICIARY, OPERATOR, null), baselineTip()));
    }

    /**
     * Test-only corruption of append-only authority evidence in the isolated container. Triggers are disabled only for
     * the single statement and re-enabled in finally; the isolated database is discarded after the test class.
     */
    private void withAuthorizationCorruption(String sql, Object... args) {
        db.execute("ALTER TABLE exceptional_installation_recovery_authorizations"
                + " DISABLE TRIGGER exceptional_installation_authorization_transition");
        db.execute("ALTER TABLE prospective_installation_baselines DISABLE TRIGGER prospective_installation_baselines_append_only");
        try {
            db.update(sql, args);
        } finally {
            db.execute("ALTER TABLE prospective_installation_baselines ENABLE TRIGGER prospective_installation_baselines_append_only");
            db.execute("ALTER TABLE exceptional_installation_recovery_authorizations"
                    + " ENABLE TRIGGER exceptional_installation_authorization_transition");
        }
    }

    @Test
    void freshBootstrapCannotPrecedeProspectiveBaseline() {
        assertThrows(RuntimeException.class, () -> transactions.execute(status -> service.enroll(
                INSTALLATION, ISSUER, human(BENEFICIARY, "bootstrap-before-baseline-01"),
                human(BENEFICIARY, "bootstrap-before-baseline-02"), "FRESH_BOOTSTRAP",
                UUID.randomUUID(), "ENROLL PERSONAL OPERATOR " + INSTALLATION + " " + BENEFICIARY)));
        assertEquals(0, db.queryForObject("""
                SELECT count(*) FROM personal_installation_operator_enrollments
                 WHERE installation_id = ?
                """, Integer.class, INSTALLATION));
    }

    @Test
    void refusesOwnerlessProjectExistingBeneficiaryMembershipAndSameProofReuse() {
        UUID project = projectWithoutOwner();
        UUID protection = UUID.randomUUID();
        var beneficiary = human(BENEFICIARY, "one-token-id-001");
        var operator = human(OPERATOR, "operator-token-id-01");
        transactions.executeWithoutResult(status -> assertThrows(RuntimeException.class,
                () -> service.plan(INSTALLATION, ISSUER, project, beneficiary, operator,
                        protection(project, protection, BENEFICIARY, OPERATOR, null), baselineTip())));

        UUID owned = projectWithOwner("owner");
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) "
                + "VALUES (?, ?, ?, 'PROJECT_READER')", UUID.randomUUID(), BENEFICIARY, owned);
        transactions.executeWithoutResult(status -> assertThrows(RuntimeException.class,
                () -> service.plan(INSTALLATION, ISSUER, owned, beneficiary, operator,
                        protection(owned, protection, BENEFICIARY, OPERATOR, null), baselineTip())));
        transactions.executeWithoutResult(status -> assertThrows(RuntimeException.class,
                () -> service.plan(INSTALLATION, ISSUER, owned, beneficiary, beneficiary,
                        protection(owned, protection, BENEFICIARY, BENEFICIARY, null), baselineTip())));
    }

    @Test
    void rejectsForgedOrDelegatedIdentityAndOperatorReplacementConflict() {
        assertThrows(RuntimeException.class, () -> VerifiedRecoveryHuman.verify(
                ISSUER, BENEFICIARY, bytes("forged"), Clock.fixed(NOW, ZoneOffset.UTC), null,
                (issuer, raw) -> jwt(BENEFICIARY, "forged-token", false, false)));
        assertThrows(RuntimeException.class, () -> VerifiedRecoveryHuman.verify(
                ISSUER, BENEFICIARY, bytes("delegated"), Clock.fixed(NOW, ZoneOffset.UTC), null,
                (issuer, raw) -> jwt(BENEFICIARY, "delegated-token", true, true)));

        enrollment(UUID.randomUUID());
        transactions.executeWithoutResult(status -> assertThrows(RuntimeException.class,
                () -> service.enroll(INSTALLATION, ISSUER,
                        human(BENEFICIARY, "operator-new-proof"), human(BENEFICIARY, "operator-approval-proof"),
                        "LEGACY_EXCEPTIONAL", UUID.randomUUID(),
                        "ENROLL PERSONAL OPERATOR " + INSTALLATION + " " + BENEFICIARY)));
    }

    @Test
    void operatorRevocationDisablesAuthorizationAndReplacementRequiresNewEnrollment() {
        UUID project = projectWithOwner("old-owner");
        UUID protection = UUID.randomUUID();
        UUID originalEnrollment = enrollment(UUID.randomUUID());
        UUID revokeOperation = UUID.randomUUID();
        String confirmation = "REVOKE PERSONAL OPERATOR " + INSTALLATION + " " + OPERATOR;
        transactions.executeWithoutResult(status -> service.revokeOperator(INSTALLATION, ISSUER,
                human(OPERATOR, "operator-revoke-proof-01"),
                human(OPERATOR, "operator-revoke-proof-02"), revokeOperation, confirmation));

        assertThrows(RuntimeException.class, () -> transactions.execute(status -> service.plan(
                INSTALLATION, ISSUER, project, human(BENEFICIARY, "revoked-plan-beneficiary"),
                human(OPERATOR, "revoked-plan-operator"),
                protection(project, protection, BENEFICIARY, OPERATOR, null), baselineTip())));
        assertEquals("REVOKED", db.queryForObject("""
                SELECT state FROM personal_installation_operator_enrollments WHERE operation_id = ?
                """, String.class, originalEnrollment));
        enrollment(UUID.randomUUID());
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM personal_installation_operator_enrollments
                 WHERE installation_id = ? AND state = 'ACTIVE'
                """, Integer.class, INSTALLATION));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM personal_installation_operator_events
                 WHERE operation_id = ? AND event_type = 'REVOKED'
                """, Integer.class, originalEnrollment));
    }

    @Test
    void protectionAttestationIsBoundToBackupInstallationProjectPeopleAndPlan() {
        UUID project = projectWithOwner("old-owner");
        UUID backupSet = UUID.randomUUID();
        String mac = VerifiedPersonalProtection.signForOperations(INSTALLATION, ISSUER, project,
                BENEFICIARY, OPERATOR, backupSet, BACKUP_SHA256, RELEASE_SHA256, null, SERVICE_SECRET);
        assertThrows(RuntimeException.class, () -> VerifiedPersonalProtection.verify(
                INSTALLATION, ISSUER, project, BENEFICIARY, OPERATOR, backupSet,
                "4".repeat(64), RELEASE_SHA256, null, mac, SERVICE_SECRET));
        assertThrows(RuntimeException.class, () -> VerifiedPersonalProtection.verify(
                INSTALLATION, ISSUER, project, BENEFICIARY, OPERATOR, backupSet,
                BACKUP_SHA256, RELEASE_SHA256, "5".repeat(64), mac, SERVICE_SECRET));
        assertThrows(RuntimeException.class, () -> VerifiedPersonalProtection.verify(
                INSTALLATION, ISSUER, UUID.randomUUID(), BENEFICIARY, OPERATOR, backupSet,
                BACKUP_SHA256, RELEASE_SHA256, null, mac, SERVICE_SECRET));
    }

    @Test
    void expiryAndRevocationRefuseApplyWithoutGrantingMembership() {
        establishBaseline();
        UUID project = projectWithOwner("old-owner");
        UUID protection = UUID.randomUUID();
        enrollment(UUID.randomUUID());
        var plan = plan(project, protection, "expire");
        var authorization = authorize(project, protection, plan.digest(), "expire");
        var expiredService = new PersonalOwnershipRecoveryService(db,
                Clock.fixed(NOW.plusSeconds(601), ZoneOffset.UTC));
        assertThrows(RuntimeException.class, () -> transactions.execute(status -> expiredService.apply(
                authorization.authorizationId(), authorization.operationId(), project,
                human(BENEFICIARY, "expire-beneficiary"), human(OPERATOR, "expire-operator"),
                plan.digest(), protection(project, protection, BENEFICIARY, OPERATOR, plan.digest()),
                authorization.capability())));

        UUID revocationProject = projectWithOwner("old-owner-2");
        var secondPlan = plan(revocationProject, protection, "revoke");
        var secondAuthorization = authorize(revocationProject, protection, secondPlan.digest(), "revoke");
        String confirmation = "REVOKE PERSONAL OWNER AUTHORIZATION "
                + secondAuthorization.authorizationId() + " " + OPERATOR;
        transactions.executeWithoutResult(status -> service.revokeAuthorization(
                secondAuthorization.authorizationId(), human(OPERATOR, "revoke-operator"), confirmation));
        transactions.executeWithoutResult(status -> service.revokeAuthorization(
                secondAuthorization.authorizationId(), human(OPERATOR, "revoke-operator-replay"), confirmation));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM ownership_recovery_authorization_events
                 WHERE authorization_id = ? AND event_type = 'REVOKED'
                """, Integer.class, secondAuthorization.authorizationId()));
        assertThrows(RuntimeException.class, () -> transactions.execute(status -> service.apply(
                secondAuthorization.authorizationId(), secondAuthorization.operationId(), revocationProject,
                human(BENEFICIARY, "revoked-beneficiary"), human(OPERATOR, "revoked-operator"),
                secondPlan.digest(), protection(revocationProject, protection, BENEFICIARY, OPERATOR,
                        secondPlan.digest()), secondAuthorization.capability(), baselineTip())));
        assertEquals(0, db.queryForObject("""
                SELECT count(*) FROM project_memberships
                 WHERE project_id = ? AND principal_id = ?
                """, Integer.class, project, BENEFICIARY)
                + db.queryForObject("""
                SELECT count(*) FROM project_memberships
                 WHERE project_id = ? AND principal_id = ?
                """, Integer.class, revocationProject, BENEFICIARY));
    }

    @Test
    void receiptAndMembershipRollbackTogetherWhenChangeEvidenceCannotBeWritten() {
        establishBaseline();
        UUID project = projectWithOwner("old-owner");
        UUID protection = UUID.randomUUID();
        enrollment(UUID.randomUUID());
        var plan = plan(project, protection, "rollback");
        var authorization = authorize(project, protection, plan.digest(), "rollback");
        db.execute("""
                CREATE FUNCTION reject_test_owner_change() RETURNS trigger LANGUAGE plpgsql
                AS $$ BEGIN RAISE EXCEPTION 'injected test failure'; END; $$
                """);
        db.execute("""
                CREATE TRIGGER reject_test_owner_change BEFORE INSERT ON project_ownership_grant_changes
                FOR EACH ROW EXECUTE FUNCTION reject_test_owner_change()
                """);
        assertThrows(RuntimeException.class, () -> transactions.execute(status -> service.apply(
                authorization.authorizationId(), authorization.operationId(), project,
                human(BENEFICIARY, "rollback-beneficiary"), human(OPERATOR, "rollback-operator"),
                plan.digest(), protection(project, protection, BENEFICIARY, OPERATOR, plan.digest()),
                authorization.capability(), baselineTip())));
        assertEquals("ISSUED", db.queryForObject("""
                SELECT state FROM ownership_recovery_authorizations WHERE authorization_id = ?
                """, String.class, authorization.authorizationId()));
        assertEquals(0, db.queryForObject("""
                SELECT count(*) FROM project_memberships WHERE project_id = ? AND principal_id = ?
                """, Integer.class, project, BENEFICIARY));
        assertEquals(0, db.queryForObject("""
                SELECT count(*) FROM project_ownership_grants WHERE authorization_id = ?
                """, Integer.class, authorization.authorizationId()));
        assertEquals(0, db.queryForObject("""
                SELECT count(*) FROM ownership_recovery_authorization_events
                 WHERE authorization_id = ? AND event_type = 'CONSUMED'
                """, Integer.class, authorization.authorizationId()));
    }

    @Test
    void concurrentDuplicateApplySerializesAndReturnsOneReceipt() throws Exception {
        establishBaseline();
        UUID project = projectWithOwner("old-owner");
        UUID protection = UUID.randomUUID();
        enrollment(UUID.randomUUID());
        var plan = plan(project, protection, "concurrent");
        var authorization = authorize(project, protection, plan.digest(), "concurrent");
        CountDownLatch start = new CountDownLatch(1);
        try (var pool = Executors.newFixedThreadPool(2)) {
            var first = pool.submit(() -> {
                start.await();
                return transactions.execute(status -> service.apply(authorization.authorizationId(),
                        authorization.operationId(), project, human(BENEFICIARY, "race-beneficiary-01"),
                        human(OPERATOR, "race-operator-01"), plan.digest(),
                        protection(project, protection, BENEFICIARY, OPERATOR, plan.digest()),
                        authorization.capability(), baselineTip()));
            });
            var second = pool.submit(() -> {
                start.await();
                return transactions.execute(status -> service.apply(authorization.authorizationId(),
                        authorization.operationId(), project, human(BENEFICIARY, "race-beneficiary-02"),
                        human(OPERATOR, "race-operator-02"), plan.digest(),
                        protection(project, protection, BENEFICIARY, OPERATOR, plan.digest()),
                        authorization.capability(), baselineTip()));
            });
            start.countDown();
            var a = first.get();
            var b = second.get();
            assertEquals(a.membership(), b.membership());
            assertEquals(1, (a.applied() ? 1 : 0) + (b.applied() ? 1 : 0));
        }
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM project_memberships WHERE project_id = ? AND principal_id = ?
                """, Integer.class, project, BENEFICIARY));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM project_ownership_grants WHERE plan_sha256 = ?
                """, Integer.class, plan.digest()));
    }

    @Test
    void isolatedPreAndPostOperationDatabaseRestoresPreserveAuthorizationAndReceipt() throws Exception {
        establishBaseline();
        UUID project = projectWithOwner("historical-owner");
        UUID protection = UUID.randomUUID();
        enrollment(UUID.randomUUID());
        var plan = plan(project, protection, "backup-restore");
        var authorization = authorize(project, protection, plan.digest(), "backup-restore");

        byte[] beforeOperation = dumpDatabase("before-operation");
        var applied = transactions.execute(status -> service.apply(
                authorization.authorizationId(), authorization.operationId(), project,
                human(BENEFICIARY, "restore-beneficiary-apply"),
                human(OPERATOR, "restore-operator-apply"), plan.digest(),
                protection(project, protection, BENEFICIARY, OPERATOR, plan.digest()),
                authorization.capability(), baselineTip()));
        assertTrue(applied.applied());
        byte[] afterOperation = dumpDatabase("after-operation");

        RestoredDatabase preDatabase = restoreDatabase(beforeOperation, "restorepre");
        RestoredDatabase postDatabase = restoreDatabase(afterOperation, "restorepost");
        JdbcTemplate preOperation = preDatabase.jdbc();
        JdbcTemplate postOperation = postDatabase.jdbc();
        assertRestoredSchemaAndInstallation(preOperation);
        assertRestoredSchemaAndInstallation(postOperation);

        assertEquals("ISSUED", authorizationState(preOperation, authorization.authorizationId()));
        assertEquals(0, grantReceiptCount(preOperation, authorization.authorizationId()));
        assertEquals(0, ownerMembershipCount(preOperation, project, BENEFICIARY));
        assertEquals(1, ownerMembershipCount(preOperation, project, "historical-owner"));
        assertEquals("ACTIVE", preOperation.queryForObject("""
                SELECT state FROM personal_installation_operator_enrollments
                 WHERE installation_id = ? AND operator_subject = ?
                """, String.class, INSTALLATION, OPERATOR));

        assertEquals("CONSUMED", authorizationState(postOperation, authorization.authorizationId()));
        assertEquals(1, grantReceiptCount(postOperation, authorization.authorizationId()));
        assertEquals(1, ownerMembershipCount(postOperation, project, BENEFICIARY));
        assertEquals(1, ownerMembershipCount(postOperation, project, "historical-owner"));
        assertEquals("ACTIVE", postOperation.queryForObject("""
                SELECT state FROM personal_installation_operator_enrollments
                 WHERE installation_id = ? AND operator_subject = ?
                """, String.class, INSTALLATION, OPERATOR));
        assertThrows(DataAccessException.class, () -> postOperation.update("""
                UPDATE ownership_recovery_authorization_events
                   SET recorded_at = recorded_at WHERE authorization_id = ?
                """, authorization.authorizationId()));

        PersonalOwnershipRecoveryService isolatedService =
                new PersonalOwnershipRecoveryService(postOperation, Clock.fixed(NOW, ZoneOffset.UTC));
        DataSourceTransactionManager isolatedManager = new DataSourceTransactionManager(
                postDatabase.source());
        TransactionTemplate isolatedTransactions = new TransactionTemplate(isolatedManager);
        var replay = isolatedTransactions.execute(status -> isolatedService.apply(
                authorization.authorizationId(), authorization.operationId(), project,
                human(BENEFICIARY, "restore-beneficiary-replay"),
                human(OPERATOR, "restore-operator-replay"), plan.digest(),
                protection(project, protection, BENEFICIARY, OPERATOR, plan.digest()),
                authorization.capability()));
        assertTrue(!replay.applied());
        assertEquals(applied.membership(), replay.membership());
        assertEquals(1, grantReceiptCount(postOperation, authorization.authorizationId()));
        assertEquals(1, ownerMembershipCount(postOperation, project, BENEFICIARY));
    }

    private byte[] dumpDatabase(String label) throws Exception {
        String path = "/tmp/" + label + "-" + UUID.randomUUID() + ".dump";
        var dump = POSTGRES.execInContainer(
                "pg_dump", "-Fc", "-U", POSTGRES.getUsername(), "-d", POSTGRES.getDatabaseName(),
                "-f", path);
        assertEquals(0, dump.getExitCode(), dump.getStderr());
        return POSTGRES.copyFileFromContainer(path, input -> input.readAllBytes());
    }

    private RestoredDatabase restoreDatabase(byte[] dumpBytes, String label) throws Exception {
        String databaseName = label + UUID.randomUUID().toString().replace("-", "");
        String path = "/tmp/" + databaseName + ".dump";
        POSTGRES.copyFileToContainer(Transferable.of(dumpBytes, 0600), path);
        var created = POSTGRES.execInContainer(
                "createdb", "-T", "template0", "-U", POSTGRES.getUsername(), databaseName);
        assertEquals(0, created.getExitCode(), created.getStderr());
        var restored = POSTGRES.execInContainer(
                "pg_restore", "--exit-on-error", "--no-owner", "--no-acl",
                "-U", POSTGRES.getUsername(), "-d", databaseName, path);
        assertEquals(0, restored.getExitCode(), restored.getStderr());

        PGSimpleDataSource isolated = new PGSimpleDataSource();
        String baseUrl = POSTGRES.getJdbcUrl();
        isolated.setUrl(baseUrl.substring(0, baseUrl.lastIndexOf('/') + 1) + databaseName);
        isolated.setUser(POSTGRES.getUsername());
        isolated.setPassword(POSTGRES.getPassword());
        return new RestoredDatabase(new JdbcTemplate(isolated), isolated);
    }

    private static void assertRestoredSchemaAndInstallation(JdbcTemplate restored) {
        assertEquals(1, restored.queryForObject("""
                SELECT count(*) FROM devlog_installation.identity
                 WHERE singleton = true AND installation_id = ? AND issuer = ?
                """, Integer.class, INSTALLATION, ISSUER));
        assertEquals(1, restored.queryForObject("""
                SELECT count(*) FROM information_schema.tables
                 WHERE table_schema = 'public' AND table_name = 'ownership_recovery_authorizations'
                """, Integer.class));
        assertEquals(1, restored.queryForObject("""
                SELECT count(*) FROM information_schema.tables
                 WHERE table_schema = 'public' AND table_name = 'project_ownership_grants'
                """, Integer.class));
        assertEquals(5, restored.queryForObject("""
                SELECT count(*) FROM pg_trigger
                 WHERE NOT tgisinternal AND tgname IN (
                     'personal_operator_enrollment_transition',
                     'ownership_recovery_authorization_transition',
                     'ownership_recovery_authorization_events_append_only',
                     'project_ownership_grants_append_only',
                     'project_ownership_grant_changes_append_only'
                 )
                """, Integer.class));
    }

    private static String authorizationState(JdbcTemplate restored, UUID authorization) {
        return restored.queryForObject("""
                SELECT state FROM ownership_recovery_authorizations WHERE authorization_id = ?
                """, String.class, authorization);
    }

    private static int grantReceiptCount(JdbcTemplate restored, UUID authorization) {
        return restored.queryForObject("""
                SELECT count(*) FROM project_ownership_grants
                 WHERE authorization_id = ? AND grant_kind = 'ADDITIVE_RECOVERY'
                """, Integer.class, authorization);
    }

    private static int ownerMembershipCount(JdbcTemplate restored, UUID project, String principal) {
        return restored.queryForObject("""
                SELECT count(*) FROM project_memberships
                 WHERE project_id = ? AND principal_id = ? AND role = 'PROJECT_OWNER'
                """, Integer.class, project, principal);
    }

    @Test
    void changedMembershipSnapshotInvalidatesPlanBeforeIssuingAuthority() {
        establishBaseline();
        UUID project = projectWithOwner("old-owner");
        UUID protection = UUID.randomUUID();
        enrollment(UUID.randomUUID());
        var plan = plan(project, protection, "drift");
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) "
                + "VALUES (?, 'new-reader', ?, 'PROJECT_READER')", UUID.randomUUID(), project);
        assertThrows(RuntimeException.class, () -> transactions.execute(status -> service.issue(
                INSTALLATION, ISSUER, project, human(BENEFICIARY, "drift-beneficiary"),
                human(OPERATOR, "drift-operator"),
                protection(project, protection, BENEFICIARY, OPERATOR, plan.digest()),
                UUID.randomUUID(), plan.digest(),
                "AUTHORIZE PERSONAL PROJECT OWNER " + INSTALLATION + " " + project + " "
                        + BENEFICIARY + " " + plan.digest(), baselineTip())));
    }

    private UUID enrollment(UUID operation) {
        String confirmation = "ENROLL PERSONAL OPERATOR " + INSTALLATION + " " + OPERATOR;
        var result = transactions.execute(status -> service.enroll(INSTALLATION, ISSUER,
                human(OPERATOR, "operator-enroll-01"), human(OPERATOR, "operator-enroll-02"),
                "LEGACY_EXCEPTIONAL", operation, confirmation));
        return result.operationId();
    }

    private PersonalOwnershipRecoveryService.Plan plan(UUID project, UUID protection, String suffix) {
        return transactions.execute(status -> service.plan(INSTALLATION, ISSUER, project,
                human(BENEFICIARY, "beneficiary-plan-" + suffix),
                human(OPERATOR, "operator-plan-" + suffix),
                protection(project, protection, BENEFICIARY, OPERATOR, null), baselineTip()));
    }

    /** The selected-manager tip for the establishment-only baseline (ADR-093 D9). */
    private static ProspectiveInstallationBaselineService.SelectedManagerTip baselineTip() {
        return tipForSuccessor("a".repeat(64), "b".repeat(64), "c".repeat(64), "d".repeat(64), "e".repeat(64),
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA);
    }

    private PersonalOwnershipRecoveryService.Authorization authorize(
            UUID project, UUID protection, String digest, String suffix) {
        return transactions.execute(status -> service.issue(INSTALLATION, ISSUER, project,
                human(BENEFICIARY, "beneficiary-auth-" + suffix),
                human(OPERATOR, "operator-auth-" + suffix),
                protection(project, protection, BENEFICIARY, OPERATOR, digest),
                UUID.randomUUID(), digest,
                "AUTHORIZE PERSONAL PROJECT OWNER " + INSTALLATION + " " + project + " "
                        + BENEFICIARY + " " + digest, baselineTip()));
    }

    private static final String CONFIG_TEXT = "{\"schemaVersion\":\"1\",\"canonicalizer\":\"devlog-config-canonical-v1\","
            + "\"observationSchema\":\"devlog-config-observation-v1\",\"members\":[]}";

    /** Establishes the personal baseline (ADR-093 D6) and records one successor (ADR-093 D8). */
    /** ADR-093 D6: explicit initial authority establishment; no ownership authority is granted. */
    private void establishBaseline() {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        VerifiedRecoveryHuman owner = human(BENEFICIARY, "continuity-baseline-human");
        UUID operation = UUID.randomUUID();
        String configDigest = sha256(CONFIG_TEXT);
        var unsigned = new ProspectiveInstallationBaselineService.Evidence(
                INSTALLATION, ISSUER, BENEFICIARY, operation, "a".repeat(64), "b".repeat(64), "c".repeat(64),
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA, CONFIG_TEXT, configDigest,
                "d".repeat(64), "e".repeat(64), UUID.randomUUID(), "f".repeat(64), "1".repeat(64), null);
        var evidence = new ProspectiveInstallationBaselineService.Evidence(
                unsigned.installation(), unsigned.issuer(), unsigned.subject(), unsigned.operationId(),
                unsigned.operationsManifest(), unsigned.candidateManifest(), unsigned.releaseManifest(),
                unsigned.configurationSchema(), unsigned.configurationObservation(),
                unsigned.configurationObservationSha256(), unsigned.runtimeObservationSha256(),
                unsigned.stateObservationSha256(), unsigned.protectionReference(),
                unsigned.protectionSha256(), unsigned.protectionEvidenceSha256(),
                ProspectiveInstallationBaselineService.signForOperations(unsigned, SERVICE_SECRET));
        String confirmation = "AUTHORIZE PERSONAL PROSPECTIVE BASELINE "
                + INSTALLATION + " " + operation + " " + ProspectiveInstallationBaselineService.planDigest(evidence);
        var authorization = transactions.execute(status ->
                baseline.issue(evidence, owner, confirmation, SERVICE_SECRET));
        transactions.execute(status -> baseline.apply(evidence, owner, authorization.authorizationId(),
                authorization.capability(), confirmation, SERVICE_SECRET));
    }

    private void establishBaselineAndSuccessor(String transitionSha) {
        establishBaseline();
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        recordTransition(baseline, "a".repeat(64), "4".repeat(64), "5".repeat(64), "6".repeat(64),
                "b".repeat(64), "c".repeat(64), CONFIG_TEXT, "7".repeat(64), "8".repeat(64));
    }

    /** ADR-093 D5: a successor whose transition hash is derived from its exact canonical content. */
    private record SignedSuccessor(ProspectiveInstallationBaselineService.SuccessorEvidence evidence,
                                   String content) {}

    private SignedSuccessor signedSuccessor(String predecessor, String successor, String candidate,
            String release, String fromCandidate, String fromRelease, String configurationText,
            String runtime, String state) {
        return signedSuccessor(predecessor, successor, candidate, release, fromCandidate, fromRelease,
                configurationText, runtime, state, liveMigrationFingerprint);
    }

    private SignedSuccessor signedSuccessor(String predecessor, String successor, String candidate,
            String release, String fromCandidate, String fromRelease, String configurationText,
            String runtime, String state, String migrationFingerprint) {
        String configurationSha = sha256(configurationText);
        String content = transitionContent(predecessor, successor, candidate, release, fromCandidate, fromRelease,
                configurationSha, runtime, state, migrationFingerprint);
        String hash = ApplicationTransitionContent.sha256(content);
        String evidence = ApplicationTransitionContent.sha256("transition-evidence:" + successor);
        var unsigned = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                INSTALLATION, predecessor, successor, candidate, release,
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA, configurationText, configurationSha,
                runtime, state, evidence, null, hash);
        var signed = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                INSTALLATION, predecessor, successor, candidate, release,
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA, configurationText, configurationSha,
                runtime, state, evidence,
                ProspectiveInstallationBaselineService.signSuccessorForOperations(unsigned, SERVICE_SECRET), hash);
        return new SignedSuccessor(signed, content);
    }

    /** Canonical application-transition body, byte-identical to the protected manager's canonical form. */
    static String transitionContent(String predecessor, String successor, String candidate, String release,
            String fromCandidate, String fromRelease, String configurationSha, String runtime, String state,
            String migrationFingerprint) {
        return "{\"applicationTransition\":{\"fromCandidateManifestSha256\":\"" + fromCandidate
                + "\",\"fromReleaseManifestSha256\":\"" + fromRelease
                + "\",\"toCandidateManifestSha256\":\"" + candidate
                + "\",\"toReleaseManifestSha256\":\"" + release + "\"},"
                + "\"archiveSha256\":\"" + "1".repeat(64) + "\",\"attestationBundleSha256\":null,"
                + "\"candidateManifestSha256\":\"" + candidate + "\","
                + "\"configurationObservationSha256\":\"" + configurationSha + "\","
                + "\"installationId\":\"" + INSTALLATION + "\","
                + "\"migrationFingerprint\":\"" + migrationFingerprint + "\","
                + "\"predecessorOperationsManifestSha256\":\"" + predecessor + "\","
                + "\"releaseManifestSha256\":\"" + release + "\","
                + "\"runtimeObservationSha256\":\"" + runtime + "\","
                + "\"schemaVersion\":2,"
                + "\"source\":{\"repository\":\"Hopeful117/devlog-ai\",\"sha\":\"" + "b".repeat(40)
                + "\",\"workflow\":{\"path\":\"release.yml\",\"sha\":\"" + "c".repeat(40) + "\"}},"
                + "\"stateObservationSha256\":\"" + state + "\","
                + "\"successorOperationsManifestSha256\":\"" + successor + "\"}";
    }

    private void recordTransition(ProspectiveInstallationBaselineService baseline, String predecessor,
                                  String successor, String candidate, String release, String fromCandidate,
                                  String fromRelease, String configurationText, String runtime, String state) {
        var signed = signedSuccessor(predecessor, successor, candidate, release, fromCandidate, fromRelease,
                configurationText, runtime, state);
        transactions.execute(status -> baseline.recordSuccessor(signed.evidence(), signed.content(), SERVICE_SECRET));
    }

    /** A protected tip naming the recorded successor "4" (ADR-093 D9). */
    private static ProspectiveInstallationBaselineService.SelectedManagerTip tipForSuccessor(String successor,
            String candidate, String release, String runtime, String state, String schema) {
        var unsigned = new ProspectiveInstallationBaselineService.SelectedManagerTip(INSTALLATION, successor,
                candidate, release, schema, sha256(CONFIG_TEXT), runtime, state, null);
        return new ProspectiveInstallationBaselineService.SelectedManagerTip(INSTALLATION, successor, candidate,
                release, schema, sha256(CONFIG_TEXT), runtime, state,
                ProspectiveInstallationBaselineService.selectedManagerMac(unsigned, SERVICE_SECRET));
    }

    @Test
    void selectedManagerTipIsAuthenticatedAndCrossLanguageStable() {
        var tip = new ProspectiveInstallationBaselineService.SelectedManagerTip(INSTALLATION, "4".repeat(64),
                "5".repeat(64), "6".repeat(64), "devlog-config-observation-v1", "b".repeat(64),
                "7".repeat(64), "8".repeat(64), null);
        // Vector produced by the protected Python manager (fresh_cutover._personal_owner_selected_manager_tip).
        assertEquals("2b9aaf3446b02e6817b345dde524c2670371b3741e8e8b2a6727cf0f7ce2d743",
                ProspectiveInstallationBaselineService.selectedManagerMac(tip, "1".repeat(64)));
        String line = INSTALLATION + "|" + "4".repeat(64) + "|" + "5".repeat(64) + "|" + "6".repeat(64) + "|"
                + "devlog-config-observation-v1|" + "b".repeat(64) + "|" + "7".repeat(64) + "|" + "8".repeat(64)
                + "|2b9aaf3446b02e6817b345dde524c2670371b3741e8e8b2a6727cf0f7ce2d743";
        var parsed = ProspectiveInstallationBaselineService.parseSelectedManagerTip(line, "1".repeat(64));
        assertEquals(INSTALLATION, parsed.installation());
        var error = assertThrows(RuntimeException.class, () ->
                ProspectiveInstallationBaselineService.parseSelectedManagerTip(
                        line.replace("|" + "8".repeat(64), "|" + "9".repeat(64)), "1".repeat(64)));
        assertEquals("Selected-manager tip did not verify.", error.getMessage());
        var malformed = assertThrows(RuntimeException.class, () ->
                ProspectiveInstallationBaselineService.parseSelectedManagerTip(line + "|extra", "1".repeat(64)));
        assertEquals("Selected-manager tip is incomplete or malformed.", malformed.getMessage());
    }

    @Test
    void ownershipPlanRequiresLatestVerifiedSelectedManagerContinuity() {
        establishBaselineAndSuccessor("9".repeat(64));
        UUID enrollment = enrollment(UUID.randomUUID());
        UUID project = projectWithOwner("old-owner");
        UUID protection = UUID.randomUUID();
        var latest = tipForSuccessor("4".repeat(64), "5".repeat(64), "6".repeat(64), "7".repeat(64),
                "8".repeat(64), ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA);
        var planA = transactions.execute(status -> service.plan(INSTALLATION, ISSUER, project,
                human(BENEFICIARY, "continuity-plan-01"), human(OPERATOR, "continuity-operator-01"),
                protection(project, protection, BENEFICIARY, OPERATOR, null), latest));
        assertEquals(64, planA.digest().length());
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM personal_installation_operator_enrollments
                 WHERE operation_id = ? AND state = 'ACTIVE'
                """, Integer.class, enrollment));

        // Without a tip, an installation with a baseline is refused.
        assertThrowsBlocked("Ownership recovery requires authenticated selected-manager continuity.", () ->
                service.plan(INSTALLATION, ISSUER, project, human(BENEFICIARY, "continuity-plan-02"),
                        human(OPERATOR, "continuity-operator-02"),
                        protection(project, protection, BENEFICIARY, OPERATOR, null), null));
        // A tip naming the baseline manager instead of the latest recorded successor is stale.
        assertThrowsBlocked("Selected-manager tip does not name the latest recorded continuity state.", () ->
                service.plan(INSTALLATION, ISSUER, project, human(BENEFICIARY, "continuity-plan-03"),
                        human(OPERATOR, "continuity-operator-03"),
                        protection(project, protection, BENEFICIARY, OPERATOR, null),
                        tipForSuccessor("a".repeat(64), "5".repeat(64), "6".repeat(64), "7".repeat(64),
                                "8".repeat(64), ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA)));
        // A live runtime observation that differs from the recorded state is refused as stale.
        assertThrowsBlocked("Selected-manager observations are stale or inapplicable.", () ->
                service.plan(INSTALLATION, ISSUER, project, human(BENEFICIARY, "continuity-plan-04"),
                        human(OPERATOR, "continuity-operator-04"),
                        protection(project, protection, BENEFICIARY, OPERATOR, null),
                        tipForSuccessor("4".repeat(64), "5".repeat(64), "6".repeat(64), "1".repeat(64),
                                "8".repeat(64), ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA)));
        // An unsupported observation schema is refused before any digest is constructed.
        assertThrowsBlocked("Configuration observation schema is unsupported.", () ->
                service.plan(INSTALLATION, ISSUER, project, human(BENEFICIARY, "continuity-plan-05"),
                        human(OPERATOR, "continuity-operator-05"),
                        protection(project, protection, BENEFICIARY, OPERATOR, null),
                        tipForSuccessor("4".repeat(64), "5".repeat(64), "6".repeat(64), "7".repeat(64),
                                "8".repeat(64), "devlog-config-observation-v2")));
        // Application identity not in the recorded chain is refused.
        assertThrowsBlocked("Application identity is not applicable to the recorded continuity chain.", () ->
                service.plan(INSTALLATION, ISSUER, project, human(BENEFICIARY, "continuity-plan-06"),
                        human(OPERATOR, "continuity-operator-06"),
                        protection(project, protection, BENEFICIARY, OPERATOR, null),
                        tipForSuccessor("4".repeat(64), "2".repeat(64), "6".repeat(64), "7".repeat(64),
                                "8".repeat(64), ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA)));
        // A tip for another installation is refused.
        var foreign = new ProspectiveInstallationBaselineService.SelectedManagerTip("devlog-ffffffffffffffff",
                "4".repeat(64), "5".repeat(64), "6".repeat(64), "devlog-config-observation-v1",
                sha256(CONFIG_TEXT), "7".repeat(64), "8".repeat(64), "0".repeat(64));
        assertThrowsBlocked("Selected-manager tip belongs to another installation.", () ->
                service.plan(INSTALLATION, ISSUER, project, human(BENEFICIARY, "continuity-plan-07"),
                        human(OPERATOR, "continuity-operator-07"),
                        protection(project, protection, BENEFICIARY, OPERATOR, null), foreign));
        // Refused attempts create no authorization, membership, or grant state.
        assertEquals(0, db.queryForObject("SELECT count(*) FROM ownership_recovery_authorizations", Integer.class));
        assertEquals(0, db.queryForObject("""
                SELECT count(*) FROM project_memberships WHERE project_id = ? AND principal_id = ?
                """, Integer.class, project, BENEFICIARY));
    }

    @Test
    void neverEstablishedOwnershipRecoveryIsRefusedUntilInitialEstablishmentCompletes() {
        // An enrolled operator without any baseline reaches the D11 gate and must be refused.
        enrollment(UUID.randomUUID());
        UUID project = projectWithOwner("never-established-owner");
        UUID protection = UUID.randomUUID();
        // ADR-093 D11: absence of a baseline is not positive authorization.
        assertThrowsBlocked("Ownership recovery requires completed initial authority establishment.",
                () -> service.plan(INSTALLATION, ISSUER, project, human(BENEFICIARY, "never-plan-01"),
                        human(OPERATOR, "never-operator-01"),
                        protection(project, protection, BENEFICIARY, OPERATOR, null), null));
        assertThrowsBlocked("Selected-manager tip has no applicable prospective baseline.",
                () -> service.plan(INSTALLATION, ISSUER, project, human(BENEFICIARY, "never-plan-02"),
                        human(OPERATOR, "never-operator-02"),
                        protection(project, protection, BENEFICIARY, OPERATOR, null), baselineTip()));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM ownership_recovery_authorizations", Integer.class));
        assertEquals(0, db.queryForObject("""
                SELECT count(*) FROM project_memberships WHERE project_id = ? AND principal_id = ?
                """, Integer.class, project, BENEFICIARY));
    }

    @Test
    void recordedBaselineAuthorityWithoutBaselineRowRefusesOwnershipRecovery() {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        VerifiedRecoveryHuman owner = human(BENEFICIARY, "absent-baseline-human");
        UUID operation = UUID.randomUUID();
        String configDigest = sha256(CONFIG_TEXT);
        var unsigned = new ProspectiveInstallationBaselineService.Evidence(
                INSTALLATION, ISSUER, BENEFICIARY, operation, "a".repeat(64), "b".repeat(64), "c".repeat(64),
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA, CONFIG_TEXT, configDigest,
                "d".repeat(64), "e".repeat(64), UUID.randomUUID(), "f".repeat(64), "1".repeat(64), null);
        var evidence = new ProspectiveInstallationBaselineService.Evidence(
                unsigned.installation(), unsigned.issuer(), unsigned.subject(), unsigned.operationId(),
                unsigned.operationsManifest(), unsigned.candidateManifest(), unsigned.releaseManifest(),
                unsigned.configurationSchema(), unsigned.configurationObservation(),
                unsigned.configurationObservationSha256(), unsigned.runtimeObservationSha256(),
                unsigned.stateObservationSha256(), unsigned.protectionReference(),
                unsigned.protectionSha256(), unsigned.protectionEvidenceSha256(),
                ProspectiveInstallationBaselineService.signForOperations(unsigned, SERVICE_SECRET));
        String confirmation = "AUTHORIZE PERSONAL PROSPECTIVE BASELINE "
                + INSTALLATION + " " + operation + " " + ProspectiveInstallationBaselineService.planDigest(evidence);
        // Establishment was authorized (ADR-093 D6) but never applied: no baseline row exists.
        transactions.execute(status -> baseline.issue(evidence, owner, confirmation, SERVICE_SECRET));
        assertEquals(0, db.queryForObject(
                "SELECT count(*) FROM prospective_installation_baselines", Integer.class));

        UUID enrollment = enrollment(UUID.randomUUID());
        UUID project = projectWithOwner("absent-owner");
        UUID protection = UUID.randomUUID();
        assertThrowsBlocked("Baseline authority is recorded without a baseline; ownership recovery is refused.",
                () -> service.plan(INSTALLATION, ISSUER, project, human(BENEFICIARY, "absent-plan-01"),
                        human(OPERATOR, "absent-operator-01"),
                        protection(project, protection, BENEFICIARY, OPERATOR, null), null));
        assertThrowsBlocked("Selected-manager tip has no applicable prospective baseline.",
                () -> service.plan(INSTALLATION, ISSUER, project, human(BENEFICIARY, "absent-plan-02"),
                        human(OPERATOR, "absent-operator-02"),
                        protection(project, protection, BENEFICIARY, OPERATOR, null),
                        tipForSuccessor("a".repeat(64), "b".repeat(64), "c".repeat(64), "7".repeat(64),
                                "8".repeat(64), ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA)));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM ownership_recovery_authorizations", Integer.class));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM personal_installation_operator_enrollments
                 WHERE operation_id = ? AND state = 'ACTIVE'
                """, Integer.class, enrollment));
    }

    @Test
    void successorApplicationIdentityChangeRequiresAuthenticatedTransition() {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        establishBaselineAndSuccessor("9".repeat(64));
        // Unchanged identity may omit the transition (Operations-only successor).
        recordTransition(baseline, "4".repeat(64), "e".repeat(64), "5".repeat(64), "6".repeat(64),
                "5".repeat(64), "6".repeat(64), CONFIG_TEXT, "7".repeat(64), "8".repeat(64));
        // An identity change without authenticated transition evidence is refused.
        var unexplained = assertThrows(RuntimeException.class, () ->
                recordSuccessorExpectingFailure(baseline, "e".repeat(64), "f".repeat(64), "1".repeat(64),
                        "6".repeat(64), null));
        assertEquals("Application identity changed without authenticated transition evidence.",
                unexplained.getMessage());
        // The same change with an authenticated transition is accepted.
        recordTransition(baseline, "e".repeat(64), "f".repeat(64), "1".repeat(64), "6".repeat(64),
                "5".repeat(64), "6".repeat(64), CONFIG_TEXT, "7".repeat(64), "8".repeat(64));
        assertEquals(3, db.queryForObject(
                "SELECT count(*) FROM prospective_installation_successor_receipts", Integer.class));
        assertEquals(1, db.queryForObject("""
                SELECT count(*) FROM prospective_installation_successor_receipts
                 WHERE successor_operations_manifest_sha256 = ? AND application_transition_sha256 IS NOT NULL
                """, Integer.class, "f".repeat(64)));
    }

    @Test
    void successorTransitionIsCoveredByAuthenticatedMac() {
        ProspectiveInstallationBaselineService baseline =
                new ProspectiveInstallationBaselineService(db, Clock.fixed(NOW, ZoneOffset.UTC));
        establishBaselineAndSuccessor("9".repeat(64));
        var unsigned = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                INSTALLATION, "4".repeat(64), "e".repeat(64), "5".repeat(64), "6".repeat(64),
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA, CONFIG_TEXT, sha256(CONFIG_TEXT),
                "7".repeat(64), "8".repeat(64), "2".repeat(64), null, "3".repeat(64));
        String mac = ProspectiveInstallationBaselineService.signSuccessorForOperations(unsigned, SERVICE_SECRET);
        // Substituting the application transition after authentication must be refused.
        var substituted = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                unsigned.installation(), unsigned.predecessorOperationsManifest(),
                unsigned.successorOperationsManifest(), unsigned.candidateManifest(), unsigned.releaseManifest(),
                unsigned.configurationSchema(), unsigned.configurationObservation(),
                unsigned.configurationObservationSha256(), unsigned.runtimeObservationSha256(),
                unsigned.stateObservationSha256(), unsigned.transitionEvidenceSha256(), mac,
                "0".repeat(64));
        var error = assertThrows(RuntimeException.class, () -> transactions.execute(status ->
                baseline.recordSuccessor(substituted, SERVICE_SECRET)));
        assertEquals("Selected Operations successor and current-state evidence did not verify.", error.getMessage());
        assertEquals(1, db.queryForObject(
                "SELECT count(*) FROM prospective_installation_successor_receipts", Integer.class));
    }

    /** Records a successor that asserts no application transition; identity changes must then be refused. */
    private void recordSuccessorExpectingFailure(ProspectiveInstallationBaselineService baseline,
            String predecessor, String successor, String candidate, String release, String transitionSha) {
        var unsigned = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                INSTALLATION, predecessor, successor, candidate, release,
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA, CONFIG_TEXT, sha256(CONFIG_TEXT),
                "7".repeat(64), "8".repeat(64), "5".repeat(64), null);
        var signed = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                INSTALLATION, predecessor, successor, candidate, release,
                ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA, CONFIG_TEXT, sha256(CONFIG_TEXT),
                "7".repeat(64), "8".repeat(64), "5".repeat(64),
                ProspectiveInstallationBaselineService.signSuccessorForOperations(unsigned, SERVICE_SECRET));
        transactions.execute(status -> baseline.recordSuccessor(signed, SERVICE_SECRET));
    }

    private static void assertThrowsBlocked(String message, org.junit.jupiter.api.function.Executable action) {
        var error = assertThrows(RuntimeException.class, action);
        assertEquals(message, error.getMessage());
    }

    private static VerifiedPersonalProtection protection(UUID project, UUID backupSet, String beneficiary,
                                                           String approver, String planDigest) {
        String mac = VerifiedPersonalProtection.signForOperations(INSTALLATION, ISSUER, project,
                beneficiary, approver, backupSet, BACKUP_SHA256, RELEASE_SHA256, planDigest, SERVICE_SECRET);
        return VerifiedPersonalProtection.verify(INSTALLATION, ISSUER, project, beneficiary, approver,
                backupSet, BACKUP_SHA256, RELEASE_SHA256, planDigest, mac, SERVICE_SECRET);
    }

    private UUID projectWithOwner(String owner) {
        UUID project = UUID.randomUUID();
        db.update("INSERT INTO projects (id, name, slug, status, created_at, updated_at) "
                + "VALUES (?, ?, ?, 'ACTIVE', now(), now())", project, "Owned " + project,
                "owned-" + project);
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) "
                + "VALUES (?, ?, ?, 'PROJECT_OWNER')", UUID.randomUUID(), owner, project);
        return project;
    }

    private UUID projectWithoutOwner() {
        UUID project = UUID.randomUUID();
        db.update("INSERT INTO projects (id, name, slug, status, created_at, updated_at) "
                + "VALUES (?, 'Ownerless', ?, 'ACTIVE', now(), now())", project, "ownerless-" + project);
        return project;
    }

    private static VerifiedRecoveryHuman human(String subject, String jti) {
        return VerifiedRecoveryHuman.verify(ISSUER, subject, bytes("a.b.c"),
                Clock.fixed(NOW, ZoneOffset.UTC), null, (issuer, token) -> jwt(subject, jti, true, false));
    }

    private static ByteArrayInputStream bytes(String value) {
        return new ByteArrayInputStream(value.getBytes(StandardCharsets.US_ASCII));
    }

    private static Jwt jwt(String subject, String jti, boolean emailVerified, boolean delegated) {
        Jwt.Builder builder = Jwt.withTokenValue("a.b.c").header("alg", "RS256")
                .issuer(ISSUER).subject(subject).claim("jti", jti)
                .audience(List.of(VerifiedRecoveryHuman.CLIENT))
                .claim("azp", VerifiedRecoveryHuman.CLIENT).claim("typ", "ID")
                .claim("email_verified", emailVerified).claim("preferred_username", "person")
                .issuedAt(NOW.minusSeconds(30)).expiresAt(NOW.plusSeconds(60));
        if (delegated) {
            builder.claim("act", Map.of("sub", "delegator"));
        }
        return builder.build();
    }

    private static String sha256(String value) {
        try {
            return java.util.HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256")
                    .digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.NoSuchAlgorithmException exception) {
            throw new IllegalStateException(exception);
        }
    }
}
