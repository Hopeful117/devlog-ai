package com.hopeful117.devlogai.provisioning;

import org.springframework.jdbc.core.JdbcTemplate;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;

/**
 * Core authority for the one-time prospective baseline on an explicitly designated personal
 * standalone installation. It is deliberately separate from operator enrollment and project
 * ownership, and exposes no REST or MCP operation.
 */
final class ProspectiveInstallationBaselineService {
    static final String PURPOSE = "ESTABLISH_PROSPECTIVE_BASELINE";
    static final String CONFIGURATION_SCHEMA = "devlog-config-observation-v1";
    static final Duration AUTHORIZATION_LIFETIME = Duration.ofMinutes(10);
    private static final String LIMITATIONS = """
            ["historical ops-15-to-ops-16 continuity remains unresolved",
             "historical configuration continuity remains unresolved",
             "historical ownership attribution is not established",
             "absence of historical compromise is not established"]
            """;
    private static final SecureRandom RANDOM = new SecureRandom();

    private final JdbcTemplate db;
    private final Clock clock;

    ProspectiveInstallationBaselineService(JdbcTemplate db, Clock clock) {
        this.db = db;
        this.clock = clock;
    }

    record Evidence(
            String installation,
            String issuer,
            String subject,
            UUID operationId,
            String operationsManifest,
            String candidateManifest,
            String releaseManifest,
            String configurationSchema,
            String configurationObservation,
            String configurationObservationSha256,
            String runtimeObservationSha256,
            String stateObservationSha256,
            UUID protectionReference,
            String protectionSha256,
            String protectionEvidenceSha256,
            String localContextMac) {}

    record Authorization(UUID authorizationId, UUID operationId, String capability, Instant expiresAt,
                         String finalPlanSha256) {}

    record Baseline(UUID baselineId, UUID operationId, UUID authorizationId, String installation,
                    String humanSubject, String finalPlanSha256, Instant establishedAt, boolean created) {}

    record Eligibility(String installation, String issuer, String subject, UUID operationId) {}
    record OperationState(String state, UUID operationId, UUID authorizationId, UUID baselineId,
                          String installation, String humanSubject, String finalPlanSha256,
                          Instant establishedAt) {}
    record SuccessorEvidence(String installation, String predecessorOperationsManifest,
                             String successorOperationsManifest,
                             String candidateManifest, String releaseManifest, String configurationSchema,
                             String configurationObservation, String configurationObservationSha256,
                             String runtimeObservationSha256, String stateObservationSha256,
                             String transitionEvidenceSha256, String localContextMac,
                             String applicationTransitionSha256) {
        /** Successor evidence without an application transition (identity must be unchanged). */
        SuccessorEvidence(String installation, String predecessorOperationsManifest,
                          String successorOperationsManifest, String candidateManifest, String releaseManifest,
                          String configurationSchema, String configurationObservation,
                          String configurationObservationSha256, String runtimeObservationSha256,
                          String stateObservationSha256, String transitionEvidenceSha256,
                          String localContextMac) {
            this(installation, predecessorOperationsManifest, successorOperationsManifest, candidateManifest,
                    releaseManifest, configurationSchema, configurationObservation,
                    configurationObservationSha256, runtimeObservationSha256, stateObservationSha256,
                    transitionEvidenceSha256, localContextMac, null);
        }
    }
    record SuccessorReceipt(String state, UUID receiptId, UUID baselineId, String installation,
                            String predecessorOperationsManifest, String successorOperationsManifest,
                            String candidateManifest, String releaseManifest,
                            String configurationObservationSha256, String runtimeObservationSha256,
                            String stateObservationSha256, String transitionEvidenceSha256, boolean created) {}

    Eligibility assess(String installation, String issuer, VerifiedRecoveryHuman human, UUID operationId) {
        requireInstallation(installation, issuer);
        requireHuman(human, issuer);
        if (operationId == null) {
            throw blocked("A baseline operation identity is required.");
        }
        if (baselineExists(installation)) {
            throw blocked("A prospective baseline already exists; reset is not supported.");
        }
        if (Boolean.TRUE.equals(db.queryForObject("""
                SELECT EXISTS (SELECT 1 FROM exceptional_installation_recovery_authorizations
                 WHERE installation_id = ? AND state = 'ISSUED' AND expires_at > ?)
                """, Boolean.class, installation, java.sql.Timestamp.from(clock.instant())))) {
            throw blocked("A live exceptional recovery authorization already exists.");
        }
        return new Eligibility(installation, issuer, human.subject(), operationId);
    }

    Authorization issue(Evidence evidence, VerifiedRecoveryHuman human,
                        String exactConfirmation, String serviceSecret) {
        validateEvidence(evidence, human, serviceSecret);
        requireInstallation(evidence.installation(), evidence.issuer());
        requireHuman(human, evidence.issuer());
        String plan = planDigest(evidence);
        String expected = "AUTHORIZE PERSONAL PROSPECTIVE BASELINE "
                + evidence.installation() + " " + evidence.operationId() + " " + plan;
        if (!confirmationMatches(exactConfirmation, expected)) {
            throw blocked("Exact final prospective-baseline confirmation is required.");
        }

        db.execute("SET LOCAL lock_timeout = '10s'");
        db.execute("LOCK TABLE prospective_installation_baselines, "
                + "exceptional_installation_recovery_authorizations, "
                + "exceptional_installation_recovery_events, "
                + "personal_installation_operator_enrollments IN SHARE ROW EXCLUSIVE MODE");
        if (baselineExists(evidence.installation())) {
            throw blocked("A prospective baseline already exists; reset is not supported.");
        }
        List<Authorization> replay = db.query("""
                SELECT authorization_id, operation_id, expires_at, final_plan_sha256
                  FROM exceptional_installation_recovery_authorizations
                 WHERE operation_id = ?
                """, (row, index) -> new Authorization(
                row.getObject("authorization_id", UUID.class), row.getObject("operation_id", UUID.class),
                "", row.getTimestamp("expires_at").toInstant(), row.getString("final_plan_sha256")),
                evidence.operationId());
        if (!replay.isEmpty()) {
            Authorization prior = replay.getFirst();
            if (!prior.finalPlanSha256().equals(plan)) {
                throw blocked("Baseline operation identity was replayed with a different plan.");
            }
            throw blocked("Baseline authorization already exists; reconcile its operation before retry.");
        }
        if (Boolean.TRUE.equals(db.queryForObject("""
                SELECT EXISTS (SELECT 1 FROM exceptional_installation_recovery_authorizations
                 WHERE installation_id = ? AND state = 'ISSUED' AND expires_at > ?)
                """, Boolean.class, evidence.installation(), java.sql.Timestamp.from(clock.instant())))) {
            throw blocked("Another live baseline authorization exists for this installation.");
        }

        byte[] raw = new byte[32];
        RANDOM.nextBytes(raw);
        String capability = Base64.getUrlEncoder().withoutPadding().encodeToString(raw);
        UUID authorizationId = UUID.randomUUID();
        Instant issuedAt = clock.instant();
        Instant expiresAt = issuedAt.plus(AUTHORIZATION_LIFETIME);
        String capabilityHash = sha256(capability);
        String confirmationHash = sha256(expected);
        db.update("""
                INSERT INTO exceptional_installation_recovery_authorizations
                    (authorization_id, operation_id, installation_id, issuer, human_subject, purpose,
                     operations_manifest_sha256, candidate_manifest_sha256, release_manifest_sha256,
                     configuration_schema_version, configuration_observation_sha256,
                     runtime_observation_sha256, state_observation_sha256, protection_reference,
                     protection_sha256, protection_evidence_sha256, final_plan_sha256,
                     confirmation_sha256, capability_sha256, state, issued_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ISSUED', ?, ?)
                """, authorizationId, evidence.operationId(), evidence.installation(), evidence.issuer(),
                human.subject(), PURPOSE, evidence.operationsManifest(), evidence.candidateManifest(),
                evidence.releaseManifest(), evidence.configurationSchema(),
                evidence.configurationObservationSha256(), evidence.runtimeObservationSha256(),
                evidence.stateObservationSha256(), evidence.protectionReference(),
                evidence.protectionSha256(), evidence.protectionEvidenceSha256(), plan, confirmationHash,
                capabilityHash, java.sql.Timestamp.from(issuedAt), java.sql.Timestamp.from(expiresAt));
        db.update("""
                INSERT INTO exceptional_installation_recovery_events
                    (event_id, authorization_id, event_type, actor_subject)
                VALUES (?, ?, 'ISSUED', ?)
                """, UUID.randomUUID(), authorizationId, human.subject());
        return new Authorization(authorizationId, evidence.operationId(), capability, expiresAt, plan);
    }

    Baseline apply(Evidence evidence, VerifiedRecoveryHuman human, UUID authorizationId,
                   String capability, String exactConfirmation, String serviceSecret) {
        validateEvidence(evidence, human, serviceSecret);
        requireInstallation(evidence.installation(), evidence.issuer());
        requireHuman(human, evidence.issuer());
        String plan = planDigest(evidence);
        String expected = "AUTHORIZE PERSONAL PROSPECTIVE BASELINE "
                + evidence.installation() + " " + evidence.operationId() + " " + plan;
        if (!confirmationMatches(exactConfirmation, expected)
                || capability == null || !capability.matches("[A-Za-z0-9_-]{43}")) {
            throw blocked("Final-plan confirmation or one-time authority is invalid.");
        }

        db.execute("SET LOCAL lock_timeout = '10s'");
        db.execute("LOCK TABLE prospective_installation_baselines, "
                + "exceptional_installation_recovery_authorizations, "
                + "exceptional_installation_recovery_events, "
                + "personal_installation_operator_enrollments IN SHARE ROW EXCLUSIVE MODE");

        List<Baseline> replay = db.query("""
                SELECT baseline_id, operation_id, authorization_id, installation_id,
                       establishing_human_subject, final_plan_sha256, established_at
                  FROM prospective_installation_baselines
                 WHERE operation_id = ?
                """, (row, index) -> new Baseline(
                row.getObject("baseline_id", UUID.class), row.getObject("operation_id", UUID.class),
                row.getObject("authorization_id", UUID.class), row.getString("installation_id"),
                row.getString("establishing_human_subject"), row.getString("final_plan_sha256"),
                row.getTimestamp("established_at").toInstant(), false), evidence.operationId());
        if (!replay.isEmpty()) {
            Baseline prior = replay.getFirst();
            if (!prior.finalPlanSha256().equals(plan) || !prior.installation().equals(evidence.installation())
                    || !prior.humanSubject().equals(human.subject())
                    || !prior.authorizationId().equals(authorizationId)) {
                throw blocked("Baseline operation identity conflicts with its immutable receipt.");
            }
            return prior;
        }
        if (baselineExists(evidence.installation())) {
            throw blocked("A baseline already exists for this installation; reset is not supported.");
        }
        List<AuthorizationRow> rows = db.query("""
                SELECT authorization_id, operation_id, installation_id, issuer, human_subject, purpose,
                       operations_manifest_sha256, candidate_manifest_sha256, release_manifest_sha256,
                       configuration_schema_version, configuration_observation_sha256,
                       runtime_observation_sha256, state_observation_sha256, protection_reference,
                       protection_sha256, protection_evidence_sha256, final_plan_sha256,
                       confirmation_sha256, capability_sha256, state, expires_at
                  FROM exceptional_installation_recovery_authorizations
                 WHERE authorization_id = ? AND operation_id = ? FOR UPDATE
                """, (row, index) -> new AuthorizationRow(
                row.getObject("authorization_id", UUID.class), row.getObject("operation_id", UUID.class),
                row.getString("installation_id"), row.getString("issuer"), row.getString("human_subject"),
                row.getString("purpose"), row.getString("operations_manifest_sha256"),
                row.getString("candidate_manifest_sha256"), row.getString("release_manifest_sha256"),
                row.getString("configuration_schema_version"),
                row.getString("configuration_observation_sha256"),
                row.getString("runtime_observation_sha256"), row.getString("state_observation_sha256"),
                row.getObject("protection_reference", UUID.class), row.getString("protection_sha256"),
                row.getString("protection_evidence_sha256"), row.getString("final_plan_sha256"),
                row.getString("confirmation_sha256"), row.getString("capability_sha256"),
                row.getString("state"), row.getTimestamp("expires_at").toInstant()),
                authorizationId, evidence.operationId());
        if (rows.isEmpty()) {
            throw blocked("Exceptional baseline authorization was not found.");
        }
        AuthorizationRow authorization = rows.getFirst();
        if (!authorization.matches(evidence, human.subject(), plan, expected)
                || !"ISSUED".equals(authorization.state())
                || !authorization.expiresAt().isAfter(clock.instant())
                || !constantEquals(authorization.capabilitySha256(), sha256(capability))) {
            throw blocked("Exceptional baseline authorization is expired, consumed, revoked, or mismatched.");
        }
        int consumed = db.update("""
                UPDATE exceptional_installation_recovery_authorizations
                   SET state = 'CONSUMED', consumed_at = ?
                 WHERE authorization_id = ? AND state = 'ISSUED' AND expires_at > ?
                """, java.sql.Timestamp.from(clock.instant()), authorizationId,
                java.sql.Timestamp.from(clock.instant()));
        if (consumed != 1) {
            throw blocked("Exceptional baseline authority could not be consumed.");
        }
        UUID baselineId = UUID.randomUUID();
        Instant establishedAt = clock.instant();
        db.update("""
                INSERT INTO prospective_installation_baselines
                    (baseline_id, installation_id, installation_scope, issuer,
                     establishing_human_subject, operation_id, authorization_id, purpose,
                     operations_manifest_sha256, candidate_manifest_sha256, release_manifest_sha256,
                     configuration_schema_version, configuration_observation_sha256,
                     configuration_observation, runtime_observation_sha256, state_observation_sha256,
                     protection_reference, protection_sha256, protection_evidence_sha256,
                     final_plan_sha256, confirmation_sha256, historical_limitations, established_at)
                VALUES (?, ?, 'PERSONAL', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?, ?, ?, ?,
                        ?::jsonb, ?)
                """, baselineId, evidence.installation(), evidence.issuer(), human.subject(),
                evidence.operationId(), authorizationId, PURPOSE, evidence.operationsManifest(),
                evidence.candidateManifest(), evidence.releaseManifest(), evidence.configurationSchema(),
                evidence.configurationObservationSha256(), evidence.configurationObservation(),
                evidence.runtimeObservationSha256(), evidence.stateObservationSha256(),
                evidence.protectionReference(), evidence.protectionSha256(),
                evidence.protectionEvidenceSha256(), plan, sha256(expected), LIMITATIONS,
                java.sql.Timestamp.from(establishedAt));
        db.update("""
                INSERT INTO exceptional_installation_recovery_events
                    (event_id, authorization_id, event_type, actor_subject)
                VALUES (?, ?, 'CONSUMED', ?)
                """, UUID.randomUUID(), authorizationId, human.subject());
        return new Baseline(baselineId, evidence.operationId(), authorizationId,
                evidence.installation(), human.subject(), plan, establishedAt, true);
    }

    Baseline reconcile(String installation, String issuer, UUID operationId) {
        requireInstallation(installation, issuer);
        List<Baseline> rows = db.query("""
                SELECT baseline_id, operation_id, authorization_id, installation_id,
                       establishing_human_subject, final_plan_sha256, established_at
                  FROM prospective_installation_baselines
                 WHERE installation_id = ? AND operation_id = ?
                """, (row, index) -> new Baseline(
                row.getObject("baseline_id", UUID.class), row.getObject("operation_id", UUID.class),
                row.getObject("authorization_id", UUID.class), row.getString("installation_id"),
                row.getString("establishing_human_subject"), row.getString("final_plan_sha256"),
                row.getTimestamp("established_at").toInstant(), false), installation, operationId);
        if (rows.isEmpty()) {
            throw blocked("No committed baseline receipt exists for this operation.");
        }
        return rows.getFirst();
    }

    OperationState reconcileOperation(String installation, String issuer, UUID operationId) {
        requireInstallation(installation, issuer);
        List<OperationState> baselines = db.query("""
                SELECT operation_id, authorization_id, baseline_id, installation_id,
                       establishing_human_subject, final_plan_sha256, established_at
                  FROM prospective_installation_baselines
                 WHERE installation_id = ? AND operation_id = ?
                """, (row, index) -> new OperationState("ESTABLISHED",
                row.getObject("operation_id", UUID.class), row.getObject("authorization_id", UUID.class),
                row.getObject("baseline_id", UUID.class), row.getString("installation_id"),
                row.getString("establishing_human_subject"), row.getString("final_plan_sha256"),
                row.getTimestamp("established_at").toInstant()), installation, operationId);
        if (!baselines.isEmpty()) {
            return baselines.getFirst();
        }
        List<OperationState> authorizations = db.query("""
                SELECT operation_id, authorization_id, installation_id, human_subject,
                       final_plan_sha256, state
                  FROM exceptional_installation_recovery_authorizations
                 WHERE installation_id = ? AND issuer = ? AND operation_id = ?
                """, (row, index) -> new OperationState(
                row.getString("state"), row.getObject("operation_id", UUID.class),
                row.getObject("authorization_id", UUID.class), null, row.getString("installation_id"),
                row.getString("human_subject"), row.getString("final_plan_sha256"), null),
                installation, issuer, operationId);
        if (!authorizations.isEmpty()) {
            return authorizations.getFirst();
        }
        return new OperationState("NOT_STARTED", operationId, null, null, installation,
                null, null, null);
    }

    /**
     * Record authenticated Operations succession against the immutable baseline.
     * This is continuity evidence only; it grants no authority and cannot change
     * the baseline or reactivate its consumed EIRA authorization.
     */
    /**
     * ADR-093 D13: continuity recorded without transition content carries no migration evidence and is always refused,
     * except that an exact replay of a historical receipt is returned unchanged by {@link #recordSuccessor(SuccessorEvidence, String, String)}.
     */
    SuccessorReceipt recordSuccessor(SuccessorEvidence evidence, String serviceSecret) {
        return recordSuccessor(evidence, null, serviceSecret);
    }

    /**
     * ADR-093 D5: records successor continuity. A non-null application-transition hash is accepted only with its
     * exact canonical content, which Core verifies against the verified continuity and recorded chain.
     */
    SuccessorReceipt recordSuccessor(SuccessorEvidence evidence, String transitionContent, String serviceSecret) {
        validateSuccessorEvidence(evidence, serviceSecret);
        requireTransitionPersistence();
        requireInstallation(evidence.installation(), FirstProjectCommand.ISSUER);
        db.execute("SET LOCAL lock_timeout = '10s'");
        db.execute("LOCK TABLE prospective_installation_baselines, "
                + "exceptional_installation_recovery_authorizations, "
                + "prospective_installation_successor_receipts, flyway_schema_history IN SHARE ROW EXCLUSIVE MODE");
        List<BaselineRow> baselines = db.query("""
                SELECT b.baseline_id, b.installation_id, b.issuer, b.authorization_id,
                       b.operations_manifest_sha256, b.configuration_schema_version, b.final_plan_sha256,
                       b.candidate_manifest_sha256, b.release_manifest_sha256,
                       b.configuration_observation_sha256, b.runtime_observation_sha256,
                       b.state_observation_sha256, b.confirmation_sha256, b.protection_reference,
                       b.protection_sha256, b.protection_evidence_sha256,
                       a.state AS authorization_state, a.purpose AS authorization_purpose,
                       a.final_plan_sha256 AS authorization_plan,
                       (a.issuer = b.issuer AND a.human_subject = b.establishing_human_subject
                        AND a.purpose = b.purpose
                        AND a.operations_manifest_sha256 = b.operations_manifest_sha256
                        AND a.candidate_manifest_sha256 = b.candidate_manifest_sha256
                        AND a.release_manifest_sha256 = b.release_manifest_sha256
                        AND a.configuration_schema_version = b.configuration_schema_version
                        AND a.configuration_observation_sha256 = b.configuration_observation_sha256
                        AND a.runtime_observation_sha256 = b.runtime_observation_sha256
                        AND a.state_observation_sha256 = b.state_observation_sha256
                        AND a.protection_reference = b.protection_reference
                        AND a.protection_sha256 = b.protection_sha256
                        AND a.protection_evidence_sha256 = b.protection_evidence_sha256
                        AND a.final_plan_sha256 = b.final_plan_sha256
                        AND a.confirmation_sha256 = b.confirmation_sha256) AS authorization_matches
                  FROM prospective_installation_baselines b
                  JOIN exceptional_installation_recovery_authorizations a
                    ON a.authorization_id = b.authorization_id
                   AND a.operation_id = b.operation_id
                   AND a.installation_id = b.installation_id
                 WHERE b.installation_id = ?
                 FOR SHARE OF b, a
                """, (row, index) -> new BaselineRow(
                row.getObject("baseline_id", UUID.class), row.getString("installation_id"),
                row.getString("issuer"), row.getObject("authorization_id", UUID.class),
                row.getString("operations_manifest_sha256"), row.getString("configuration_schema_version"),
                row.getString("final_plan_sha256"), row.getString("authorization_state"),
                row.getString("authorization_purpose"), row.getString("authorization_plan"),
                row.getString("candidate_manifest_sha256"), row.getString("release_manifest_sha256"),
                row.getString("configuration_observation_sha256"), row.getString("runtime_observation_sha256"),
                row.getString("state_observation_sha256"), row.getString("confirmation_sha256"),
                row.getObject("protection_reference", UUID.class), row.getString("protection_sha256"),
                row.getString("protection_evidence_sha256"), row.getBoolean("authorization_matches")),
                evidence.installation());
        if (baselines.size() != 1) {
            if (baselines.isEmpty()) {
                return new SuccessorReceipt("NO_BASELINE", null, null, evidence.installation(),
                        evidence.predecessorOperationsManifest(), evidence.successorOperationsManifest(),
                        evidence.candidateManifest(), evidence.releaseManifest(),
                        evidence.configurationObservationSha256(), evidence.runtimeObservationSha256(),
                        evidence.stateObservationSha256(),
                        evidence.transitionEvidenceSha256(), false);
            }
            throw blocked("The immutable baseline receipt is ambiguous.");
        }
        BaselineRow baseline = baselines.getFirst();
        if (!FirstProjectCommand.ISSUER.equals(baseline.issuer())
                || !PURPOSE.equals(baseline.authorizationPurpose())
                || !"CONSUMED".equals(baseline.authorizationState())
                || !baseline.finalPlanSha256().equals(baseline.authorizationPlan())
                || !baseline.authorizationMatches()
                || !CONFIGURATION_SCHEMA.equals(baseline.configurationSchema())) {
            throw blocked("The baseline receipt or its consumed EIRA authorization is inconsistent.");
        }

        List<SuccessorReceipt> existing = db.query("""
                SELECT receipt_id, baseline_id, installation_id,
                       predecessor_operations_manifest_sha256, successor_operations_manifest_sha256,
                       candidate_manifest_sha256, release_manifest_sha256,
                       configuration_observation_sha256, runtime_observation_sha256,
                       state_observation_sha256, transition_evidence_sha256
                  FROM prospective_installation_successor_receipts
                 WHERE baseline_id = ? AND successor_operations_manifest_sha256 = ?
                 FOR SHARE
                """, (row, index) -> new SuccessorReceipt("RECORDED",
                row.getObject("receipt_id", UUID.class), row.getObject("baseline_id", UUID.class),
                row.getString("installation_id"), row.getString("predecessor_operations_manifest_sha256"),
                row.getString("successor_operations_manifest_sha256"),
                row.getString("candidate_manifest_sha256"), row.getString("release_manifest_sha256"),
                row.getString("configuration_observation_sha256"), row.getString("runtime_observation_sha256"),
                row.getString("state_observation_sha256"),
                row.getString("transition_evidence_sha256"), false),
                baseline.baselineId(), evidence.successorOperationsManifest());
        if (!existing.isEmpty()) {
            SuccessorReceipt prior = existing.getFirst();
            Map<String, Object> priorTransition = db.queryForMap("""
                    SELECT application_transition_sha256, application_transition_content
                      FROM prospective_installation_successor_receipts WHERE receipt_id = ?
                    """, prior.receiptId());
            if (!Objects.equals(priorTransition.get("application_transition_sha256"),
                    evidence.applicationTransitionSha256())
                    || !Objects.equals(priorTransition.get("application_transition_content"), transitionContent)) {
                throw blocked("Successor operation identity conflicts with its existing continuity receipt.");
            }
            if (!prior.installation().equals(evidence.installation())
                    || !prior.predecessorOperationsManifest().equals(evidence.predecessorOperationsManifest())
                    || !prior.candidateManifest().equals(evidence.candidateManifest())
                    || !prior.releaseManifest().equals(evidence.releaseManifest())
                    || !prior.configurationObservationSha256().equals(evidence.configurationObservationSha256())
                    || !prior.runtimeObservationSha256().equals(evidence.runtimeObservationSha256())
                    || !prior.stateObservationSha256().equals(evidence.stateObservationSha256())
                    || !prior.transitionEvidenceSha256().equals(evidence.transitionEvidenceSha256())) {
                throw blocked("Successor operation identity conflicts with its existing continuity receipt.");
            }
            return prior;
        }

        List<ChainTip> previous = db.query("""
                SELECT successor_operations_manifest_sha256, candidate_manifest_sha256,
                       release_manifest_sha256
                  FROM prospective_installation_successor_receipts
                 WHERE baseline_id = ? ORDER BY recorded_at DESC, receipt_id DESC LIMIT 1
                 FOR SHARE
                """, (row, index) -> new ChainTip(row.getString(1), row.getString(2), row.getString(3)),
                baseline.baselineId());
        ChainTip chain = previous.isEmpty()
                ? new ChainTip(baseline.operationsManifest(), baseline.candidateManifest(),
                        baseline.releaseManifest())
                : previous.getFirst();
        if (!chain.successor().equals(evidence.predecessorOperationsManifest())) {
            throw blocked("Authenticated Operations successor does not continue the exact prior manager.");
        }
        // D10: an application identity change is legitimate only with authenticated transition evidence.
        boolean identityChanged = !chain.candidate().equals(evidence.candidateManifest())
                || !chain.release().equals(evidence.releaseManifest());
        if (identityChanged && evidence.applicationTransitionSha256() == null) {
            throw blocked("Application identity changed without authenticated transition evidence.");
        }
        // ADR-093 D13 (residual B): every new successor must carry verified transition content, which names the
        // migration fingerprint. Continuity evidence without it is refused as missing migration evidence.
        if (evidence.applicationTransitionSha256() == null || transitionContent == null) {
            throw blocked("Successor continuity requires authenticated application transition and migration evidence.");
        }
        ApplicationTransitionContent.verify(transitionContent, evidence.applicationTransitionSha256(),
                new ApplicationTransitionContent.Expected(evidence.installation(),
                        evidence.predecessorOperationsManifest(), evidence.successorOperationsManifest(),
                        evidence.candidateManifest(), evidence.releaseManifest(),
                        evidence.configurationObservationSha256(), evidence.runtimeObservationSha256(),
                        evidence.stateObservationSha256(), chain.candidate(), chain.release()));
        requireCurrentMigrationFingerprint(ApplicationTransitionContent.migrationFingerprint(transitionContent));

        UUID receiptId = UUID.randomUUID();
        db.update("""
                INSERT INTO prospective_installation_successor_receipts
                    (receipt_id, baseline_id, installation_id, predecessor_operations_manifest_sha256,
                     successor_operations_manifest_sha256, candidate_manifest_sha256,
                     release_manifest_sha256, configuration_schema_version,
                     configuration_observation_sha256, configuration_observation,
                     runtime_observation_sha256, state_observation_sha256, transition_evidence_sha256,
                     application_transition_sha256, application_transition_content)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?, ?)
                """, receiptId, baseline.baselineId(), evidence.installation(),
                evidence.predecessorOperationsManifest(), evidence.successorOperationsManifest(),
                evidence.candidateManifest(), evidence.releaseManifest(), evidence.configurationSchema(),
                evidence.configurationObservationSha256(), evidence.configurationObservation(),
                evidence.runtimeObservationSha256(), evidence.stateObservationSha256(),
                evidence.transitionEvidenceSha256(), evidence.applicationTransitionSha256(), transitionContent);
        return new SuccessorReceipt("RECORDED", receiptId, baseline.baselineId(), evidence.installation(),
                evidence.predecessorOperationsManifest(), evidence.successorOperationsManifest(),
                evidence.candidateManifest(), evidence.releaseManifest(),
                evidence.configurationObservationSha256(), evidence.runtimeObservationSha256(),
                evidence.stateObservationSha256(),
                evidence.transitionEvidenceSha256(), true);
    }

    /**
     * ADR-093 D13 (residual B): the Flyway-history digest, reproduced from {@code flyway_schema_history} exactly as
     * protected Operations computes it: SHA-256 over the rows {@code version:checksum:success} ordered by
     * {@code installed_rank}, joined by newline. Refuses an empty or unsuccessful history.
     */
    static String migrationHistoryDigest(JdbcTemplate db) {
        Map<String, Object> history = db.queryForMap("""
                SELECT COALESCE(string_agg(COALESCE(version, '') || ':' || COALESCE(checksum::text, '') || ':'
                       || success::text, E'\\n' ORDER BY installed_rank), '') AS history_text,
                       COALESCE(bool_and(success), false) AS all_successful
                  FROM flyway_schema_history
                """);
        String text = (String) history.get("history_text");
        if (text == null || text.isEmpty() || !Boolean.TRUE.equals(history.get("all_successful"))) {
            throw blocked("Flyway migration history is empty or contains an unsuccessful migration.");
        }
        return sha256(text);
    }

    /**
     * ADR-093 D13: fresh evidence describes the current database state, so the claimed fingerprint must equal the live
     * digest under the recording transaction's SHARE ROW EXCLUSIVE lock on {@code flyway_schema_history}.
     */
    private void requireCurrentMigrationFingerprint(String claimed) {
        if (claimed == null || !isSha256(claimed) || !constantEquals(claimed, migrationHistoryDigest(db))) {
            throw blocked("Application transition migration fingerprint does not match the current database state.");
        }
    }

    /** The successor receipt must have transition persistence; V110 alone is not sufficient (V111, ADR-093 D5). */
    private void requireTransitionPersistence() {
        Boolean present = db.queryForObject("""
                SELECT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_name = 'prospective_installation_successor_receipts'
                   AND column_name = 'application_transition_content')
                """, Boolean.class);
        if (!Boolean.TRUE.equals(present)) {
            throw blocked("Successor transition persistence requires migration V111.");
        }
    }

    private void validateSuccessorEvidence(SuccessorEvidence evidence, String serviceSecret) {
        if (evidence == null || !isSha256(evidence.predecessorOperationsManifest())
                || !isSha256(evidence.successorOperationsManifest())
                || evidence.predecessorOperationsManifest().equals(evidence.successorOperationsManifest())
                || !isSha256(evidence.candidateManifest()) || !isSha256(evidence.releaseManifest())
                || !CONFIGURATION_SCHEMA.equals(evidence.configurationSchema())
                || evidence.configurationObservation() == null
                || evidence.configurationObservation().length() > 262_144
                || !isSha256(evidence.configurationObservationSha256())
                || !sha256(evidence.configurationObservation()).equals(evidence.configurationObservationSha256())
                || !isSha256(evidence.runtimeObservationSha256())
                || !isSha256(evidence.stateObservationSha256())
                || !isSha256(evidence.transitionEvidenceSha256())
                || serviceSecret == null || !serviceSecret.matches("[0-9a-f]{64}")) {
            throw blocked("Authenticated successor evidence is incomplete or malformed.");
        }
        if (evidence.applicationTransitionSha256() != null
                && !isSha256(evidence.applicationTransitionSha256())) {
            throw blocked("Authenticated successor evidence is incomplete or malformed.");
        }
        requireJsonSchema(evidence.configurationObservation());
        if (!constantEquals(successorEvidenceMac(evidence, serviceSecret), evidence.localContextMac())) {
            throw blocked("Selected Operations successor and current-state evidence did not verify.");
        }
    }

    static String signSuccessorForOperations(SuccessorEvidence evidence, String serviceSecret) {
        return successorEvidenceMac(evidence, serviceSecret);
    }

    private static String successorEvidenceMac(SuccessorEvidence evidence, String serviceSecret) {
        String canonical = "devlog-prospective-baseline-successor-v1\n"
                + evidence.installation() + "\n" + evidence.predecessorOperationsManifest() + "\n"
                + evidence.successorOperationsManifest() + "\n" + evidence.candidateManifest() + "\n"
                + evidence.releaseManifest() + "\n" + evidence.configurationSchema() + "\n"
                + evidence.configurationObservationSha256() + "\n"
                + evidence.runtimeObservationSha256() + "\n" + evidence.stateObservationSha256() + "\n"
                + evidence.transitionEvidenceSha256() + "\n"
                + (evidence.applicationTransitionSha256() == null ? "" : evidence.applicationTransitionSha256())
                + "\n";
        return hmac(serviceSecret, "devlog-prospective-baseline-successor-v1", canonical);
    }

    void revoke(String installation, String issuer, UUID authorizationId,
                VerifiedRecoveryHuman human, String exactConfirmation) {
        requireInstallation(installation, issuer);
        requireHuman(human, issuer);
        String expected = "REVOKE PERSONAL BASELINE AUTHORIZATION "
                + authorizationId + " " + installation + " " + human.subject();
        if (!confirmationMatches(exactConfirmation, expected)) {
            throw blocked("Exact baseline-authorization revocation confirmation is required.");
        }
        db.execute("SET LOCAL lock_timeout = '10s'");
        db.execute("LOCK TABLE exceptional_installation_recovery_authorizations, "
                + "exceptional_installation_recovery_events IN SHARE ROW EXCLUSIVE MODE");
        List<String> rows = db.query("""
                SELECT state FROM exceptional_installation_recovery_authorizations
                 WHERE authorization_id = ? AND installation_id = ? AND issuer = ? AND human_subject = ?
                 FOR UPDATE
                """, (row, index) -> row.getString("state"),
                authorizationId, installation, issuer, human.subject());
        if (rows.size() != 1) {
            throw blocked("No matching baseline authorization exists for this human and installation.");
        }
        if (!"ISSUED".equals(rows.getFirst())) {
            throw blocked("Only an unused exceptional baseline authorization can be revoked.");
        }
        int changed = db.update("""
                UPDATE exceptional_installation_recovery_authorizations SET state = 'REVOKED'
                 WHERE authorization_id = ? AND state = 'ISSUED'
                """, authorizationId);
        if (changed != 1) {
            throw blocked("Exceptional baseline authorization changed during revocation.");
        }
        db.update("""
                INSERT INTO exceptional_installation_recovery_events
                    (event_id, authorization_id, event_type, actor_subject)
                VALUES (?, ?, 'REVOKED', ?)
                """, UUID.randomUUID(), authorizationId, human.subject());
    }

    static String planDigest(Evidence evidence) {
        String canonical = "devlog-prospective-installation-baseline-v1\n"
                + evidence.installation() + "\n" + evidence.issuer() + "\n" + evidence.subject() + "\n"
                + evidence.operationId() + "\n" + PURPOSE + "\n"
                + evidence.operationsManifest() + "\n" + evidence.candidateManifest() + "\n"
                + evidence.releaseManifest() + "\n" + evidence.configurationSchema() + "\n"
                + evidence.configurationObservationSha256() + "\n"
                + evidence.runtimeObservationSha256() + "\n" + evidence.stateObservationSha256() + "\n"
                + evidence.protectionReference() + "\n" + evidence.protectionSha256() + "\n"
                + evidence.protectionEvidenceSha256() + "\n"
                + "historical:ops-15-to-ops-16-unresolved\n"
                + "historical:configuration-continuity-unresolved\n"
                + "historical:ownership-unattributed\n";
        return sha256(canonical);
    }

    private void validateEvidence(Evidence evidence, VerifiedRecoveryHuman human, String serviceSecret) {
        if (evidence == null || human == null || evidence.operationId() == null
                || !human.subject().equals(evidence.subject())
                || evidence.protectionReference() == null
                || !isSha256(evidence.operationsManifest()) || !isSha256(evidence.candidateManifest())
                || !isSha256(evidence.releaseManifest())
                || !CONFIGURATION_SCHEMA.equals(evidence.configurationSchema())
                || evidence.configurationObservation() == null
                || evidence.configurationObservation().length() > 262_144
                || !isSha256(evidence.configurationObservationSha256())
                || !sha256(evidence.configurationObservation()).equals(evidence.configurationObservationSha256())
                || !isSha256(evidence.runtimeObservationSha256())
                || !isSha256(evidence.stateObservationSha256())
                || !isSha256(evidence.protectionSha256())
                || !isSha256(evidence.protectionEvidenceSha256())
                || serviceSecret == null || !serviceSecret.matches("[0-9a-f]{64}")) {
            throw blocked("Prospective baseline evidence is incomplete or malformed.");
        }
        requireJsonSchema(evidence.configurationObservation());
        String expected = evidenceMac(evidence, serviceSecret);
        if (!constantEquals(expected, evidence.localContextMac())) {
            throw blocked("Selected Operations local-context and protection attestation did not verify.");
        }
    }

    private void requireJsonSchema(String observation) {
        try {
            String version = db.queryForObject("SELECT (?::jsonb ->> 'schemaVersion')", String.class, observation);
            String canonicalizer = db.queryForObject(
                    "SELECT (?::jsonb ->> 'canonicalizer')", String.class, observation);
            String schema = db.queryForObject(
                    "SELECT (?::jsonb ->> 'observationSchema')", String.class, observation);
            if (!"1".equals(version) || !"devlog-config-canonical-v1".equals(canonicalizer)
                    || !CONFIGURATION_SCHEMA.equals(schema)) {
                throw blocked("Configuration observation schema is unsupported.");
            }
        } catch (org.springframework.dao.DataAccessException exception) {
            throw blocked("Configuration observation is not valid canonical JSON.");
        }
    }

    private boolean baselineExists(String installation) {
        return Boolean.TRUE.equals(db.queryForObject("""
                SELECT EXISTS (SELECT 1 FROM prospective_installation_baselines WHERE installation_id = ?)
                """, Boolean.class, installation));
    }

    private void requireInstallation(String installation, String issuer) {
        if (installation == null || !installation.matches("devlog-[0-9a-f]{16}")
                || !FirstProjectCommand.ISSUER.equals(issuer)
                || !Boolean.TRUE.equals(db.queryForObject("""
                    SELECT EXISTS (SELECT 1 FROM devlog_installation.identity
                     WHERE singleton AND installation_id = ? AND issuer = ?)
                    """, Boolean.class, installation, issuer))) {
            throw blocked("Exact standalone installation identity or issuer does not match.");
        }
    }

    private static void requireHuman(VerifiedRecoveryHuman human, String issuer) {
        if (human == null || !issuer.equals(human.issuer()) || human.subject() == null
                || human.subject().isBlank()) {
            throw blocked("Fresh direct-human authentication for the exact issuer is required.");
        }
    }

    private static String evidenceMac(Evidence evidence, String serviceSecret) {
        String canonical = "devlog-prospective-baseline-evidence-v1\n"
                + evidence.installation() + "\n" + evidence.issuer() + "\n" + evidence.subject() + "\n"
                + evidence.operationId() + "\n" + evidence.operationsManifest() + "\n"
                + evidence.candidateManifest() + "\n" + evidence.releaseManifest() + "\n"
                + evidence.configurationSchema() + "\n" + evidence.configurationObservationSha256() + "\n"
                + evidence.runtimeObservationSha256() + "\n" + evidence.stateObservationSha256() + "\n"
                + evidence.protectionReference() + "\n" + evidence.protectionSha256() + "\n"
                + evidence.protectionEvidenceSha256() + "\n";
        return hmac(serviceSecret, "devlog-prospective-baseline-evidence-v1", canonical);
    }

    static String signForOperations(Evidence evidence, String serviceSecret) {
        return evidenceMac(evidence, serviceSecret);
    }

    private static boolean confirmationMatches(String provided, String expected) {
        return provided != null && MessageDigest.isEqual(
                provided.getBytes(StandardCharsets.UTF_8), expected.getBytes(StandardCharsets.UTF_8));
    }

    private static boolean constantEquals(String left, String right) {
        return left != null && right != null && MessageDigest.isEqual(
                left.getBytes(StandardCharsets.US_ASCII), right.getBytes(StandardCharsets.US_ASCII));
    }

    private static boolean isSha256(String value) {
        return value != null && value.matches("[0-9a-f]{64}");
    }

    private static String sha256(String value) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 is unavailable", exception);
        }
    }

    private static String hmac(String secret, String domain, String value) {
        try {
            javax.crypto.Mac derive = javax.crypto.Mac.getInstance("HmacSHA256");
            derive.init(new javax.crypto.spec.SecretKeySpec(
                    secret.getBytes(StandardCharsets.US_ASCII), "HmacSHA256"));
            byte[] subkey = derive.doFinal(domain.getBytes(StandardCharsets.US_ASCII));
            javax.crypto.Mac mac = javax.crypto.Mac.getInstance("HmacSHA256");
            mac.init(new javax.crypto.spec.SecretKeySpec(subkey, "HmacSHA256"));
            return HexFormat.of().formatHex(mac.doFinal(value.getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.GeneralSecurityException exception) {
            throw new IllegalStateException("HMAC-SHA256 is unavailable", exception);
        }
    }

    private static FirstProjectProvisioning.Blocked blocked(String message) {
        return new FirstProjectProvisioning.Blocked(message);
    }

    private record AuthorizationRow(
            UUID authorizationId, UUID operationId, String installation, String issuer, String subject,
            String purpose, String operationsManifest, String candidateManifest, String releaseManifest,
            String configurationSchema, String configurationSha256, String runtimeSha256, String stateSha256,
            UUID protectionReference, String protectionSha256, String protectionEvidenceSha256,
            String finalPlanSha256, String confirmationSha256, String capabilitySha256, String state,
            Instant expiresAt) {
        private boolean matches(Evidence evidence, String approvedSubject, String plan, String confirmation) {
            return authorizationId != null && operationId.equals(evidence.operationId())
                    && installation.equals(evidence.installation()) && issuer.equals(evidence.issuer())
                    && subject.equals(approvedSubject) && PURPOSE.equals(purpose)
                    && operationsManifest.equals(evidence.operationsManifest())
                    && candidateManifest.equals(evidence.candidateManifest())
                    && releaseManifest.equals(evidence.releaseManifest())
                    && configurationSchema.equals(evidence.configurationSchema())
                    && configurationSha256.equals(evidence.configurationObservationSha256())
                    && runtimeSha256.equals(evidence.runtimeObservationSha256())
                    && stateSha256.equals(evidence.stateObservationSha256())
                    && protectionReference.equals(evidence.protectionReference())
                    && protectionSha256.equals(evidence.protectionSha256())
                    && protectionEvidenceSha256.equals(evidence.protectionEvidenceSha256())
                    && finalPlanSha256.equals(plan)
                    && confirmationSha256.equals(sha256(confirmation));
        }
    }

    private record ChainTip(String successor, String candidate, String release) {}

    /**
     * Selected-manager tip (ADR-093 D9). Produced by the protected manager from live observations and
     * authenticated with the installation's protection-verification key under its own domain.
     */
    record SelectedManagerTip(String installation, String successorOperationsManifest,
                              String candidateManifest, String releaseManifest, String configurationSchema,
                              String configurationObservationSha256, String runtimeObservationSha256,
                              String stateObservationSha256, String localContextMac) {}

    static final String SELECTED_MANAGER_DOMAIN = "devlog-selected-manager-tip-v1";

    static String selectedManagerCanonical(SelectedManagerTip tip) {
        return SELECTED_MANAGER_DOMAIN + "\n" + tip.installation() + "\n" + tip.successorOperationsManifest()
                + "\n" + tip.candidateManifest() + "\n" + tip.releaseManifest() + "\n"
                + tip.configurationSchema() + "\n" + tip.configurationObservationSha256() + "\n"
                + tip.runtimeObservationSha256() + "\n" + tip.stateObservationSha256() + "\n";
    }

    static String selectedManagerMac(SelectedManagerTip tip, String serviceSecret) {
        return hmac(serviceSecret, SELECTED_MANAGER_DOMAIN, selectedManagerCanonical(tip));
    }

    static String selectedManagerDigest(SelectedManagerTip tip) {
        return sha256(selectedManagerCanonical(tip));
    }

    /**
     * Parses and authenticates one protected tip line:
     * installation|successor|candidate|release|schema|configSha|runtimeSha|stateSha|mac.
     */
    static SelectedManagerTip parseSelectedManagerTip(String line, String serviceSecret) {
        String[] fields = line == null ? new String[0] : line.split("\\|", -1);
        if (fields.length != 9 || serviceSecret == null || !serviceSecret.matches("[0-9a-f]{64}")
                || !fields[0].matches("devlog-[0-9a-f]{16}") || fields[4].isBlank()
                || !isSha256(fields[1]) || !isSha256(fields[2]) || !isSha256(fields[3])
                || !isSha256(fields[5]) || !isSha256(fields[6]) || !isSha256(fields[7])
                || !isSha256(fields[8])) {
            throw blocked("Selected-manager tip is incomplete or malformed.");
        }
        SelectedManagerTip tip = new SelectedManagerTip(fields[0], fields[1], fields[2], fields[3], fields[4],
                fields[5], fields[6], fields[7], fields[8]);
        if (!constantEquals(selectedManagerMac(tip, serviceSecret), tip.localContextMac())) {
            throw blocked("Selected-manager tip did not verify.");
        }
        return tip;
    }

    private record BaselineRow(UUID baselineId, String installation, String issuer, UUID authorizationId,
                               String operationsManifest, String configurationSchema, String finalPlanSha256,
                               String authorizationState, String authorizationPurpose,
                               String authorizationPlan, String candidateManifest, String releaseManifest,
                               String configurationObservationSha256, String runtimeObservationSha256,
                               String stateObservationSha256, String confirmationSha256,
                               UUID protectionReference, String protectionSha256,
                               String protectionEvidenceSha256, boolean authorizationMatches) {}
}
