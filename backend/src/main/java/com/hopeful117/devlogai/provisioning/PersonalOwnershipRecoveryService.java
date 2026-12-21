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
import java.util.UUID;

/**
 * Core authority for explicit personal-operator enrollment and one-project additive owner recovery.
 * The selected Operations manager is the only supported caller. Every apply must be enclosed in
 * one transaction; authorization consumption, membership insertion, and the V108 receipt commit
 * or roll back together.
 */
final class PersonalOwnershipRecoveryService {
    static final Duration AUTHORIZATION_LIFETIME = Duration.ofMinutes(10);
    private static final String SUBJECT_PATTERN =
            "[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}";
    private static final SecureRandom RANDOM = new SecureRandom();

    private final JdbcTemplate db;
    private final Clock clock;

    PersonalOwnershipRecoveryService(JdbcTemplate db, Clock clock) {
        this.db = db;
        this.clock = clock;
    }

    record Enrollment(UUID operationId, String installation, String issuer, String subject,
                      String mode, boolean created) {}

    record Plan(String installation, String issuer, UUID project, String beneficiary, String approver,
                UUID enrollmentOperation, UUID protectionReference, String protectionEvidenceSha256,
                List<String> membershipSnapshot,
                String digest) {}

    record Authorization(UUID authorizationId, UUID operationId, String capability, Instant expiresAt,
                         String digest) {}

    record Outcome(UUID operationId, UUID authorizationId, UUID project, UUID membership,
                   String beneficiary, String digest, boolean applied) {}

    record Reconciliation(String state, UUID operationId, UUID authorizationId, UUID project,
                          UUID membership, String beneficiary, String digest) {}

    Enrollment enroll(String installation, String issuer, VerifiedRecoveryHuman operatorProof,
                      VerifiedRecoveryHuman approvalProof, String mode, UUID operationId,
                      String exactConfirmation) {
        requireInstallation(installation, issuer);
        requireDistinctProofs(operatorProof, approvalProof, issuer);
        String subject = operatorProof.subject();
        requireSubject(subject);
        if (!subject.equals(approvalProof.subject())
                || !confirmationMatches(exactConfirmation, "ENROLL PERSONAL OPERATOR "
                + installation + " " + subject)
                || !List.of("LEGACY_EXCEPTIONAL", "FRESH_BOOTSTRAP", "REPLACEMENT")
                .contains(mode)) {
            throw blocked("Operator enrollment requires two fresh human proofs and exact confirmation.");
        }
        if ("FRESH_BOOTSTRAP".equals(mode)) {
            requireProspectiveBaseline(installation, issuer);
        }
        String actor = approvalProof.subject();
        db.execute("SET LOCAL lock_timeout = '10s'");
        db.execute("LOCK TABLE personal_installation_operator_enrollments, "
                + "personal_installation_operator_events IN SHARE ROW EXCLUSIVE MODE");
        List<Enrollment> replay = db.query("""
                SELECT operation_id, installation_id, issuer, operator_subject, enrollment_mode, state
                  FROM personal_installation_operator_enrollments WHERE operation_id = ?
                """, (row, index) -> new Enrollment(
                row.getObject("operation_id", UUID.class), row.getString("installation_id"),
                row.getString("issuer"), row.getString("operator_subject"), row.getString("enrollment_mode"),
                "ACTIVE".equals(row.getString("state"))), operationId);
        if (!replay.isEmpty()) {
            Enrollment prior = replay.getFirst();
            if (!installation.equals(prior.installation()) || !issuer.equals(prior.issuer())
                    || !subject.equals(prior.subject()) || !mode.equals(prior.mode())) {
                throw blocked("Enrollment operation ID was already used for different content.");
            }
            return new Enrollment(prior.operationId(), installation, issuer, subject, mode, false);
        }
        if (Boolean.TRUE.equals(db.queryForObject("""
                SELECT EXISTS (SELECT 1 FROM personal_installation_operator_enrollments
                 WHERE installation_id = ? AND state = 'ACTIVE')
                """, Boolean.class, installation))) {
            throw blocked("A personal installation operator is already active; revoke it before replacement.");
        }
        db.update("""
                INSERT INTO personal_installation_operator_enrollments
                    (operation_id, installation_id, issuer, operator_subject, enrollment_mode, state,
                     approved_by_subject)
                VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?)
                """, operationId, installation, issuer, subject, mode, actor);
        db.update("""
                INSERT INTO personal_installation_operator_events
                    (event_id, operation_id, event_type, actor_subject)
                VALUES (?, ?, 'ENROLLED', ?)
                """, UUID.randomUUID(), operationId, actor);
        return new Enrollment(operationId, installation, issuer, subject, mode, true);
    }

    Enrollment revokeOperator(String installation, String issuer, VerifiedRecoveryHuman operatorProof,
                              VerifiedRecoveryHuman approvalProof, UUID operationId,
                              String exactConfirmation) {
        requireInstallation(installation, issuer);
        requireDistinctProofs(operatorProof, approvalProof, issuer);
        String subject = operatorProof.subject();
        requireSubject(subject);
        if (!subject.equals(approvalProof.subject())
                || !confirmationMatches(exactConfirmation, "REVOKE PERSONAL OPERATOR "
                + installation + " " + subject)) {
            throw blocked("Revocation requires two fresh proofs from the enrolled operator and exact confirmation.");
        }
        String actor = approvalProof.subject();
        db.execute("SET LOCAL lock_timeout = '10s'");
        db.execute("LOCK TABLE personal_installation_operator_enrollments, "
                + "personal_installation_operator_events IN SHARE ROW EXCLUSIVE MODE");
        List<Enrollment> replay = db.query("""
                SELECT e.operation_id, e.installation_id, e.issuer, e.operator_subject,
                       e.enrollment_mode, e.state
                  FROM personal_installation_operator_events v
                  JOIN personal_installation_operator_enrollments e ON e.operation_id = v.operation_id
                 WHERE v.event_id = ? AND v.event_type = 'REVOKED' AND v.actor_subject = ?
                """, (row, index) -> new Enrollment(
                row.getObject("operation_id", UUID.class), row.getString("installation_id"),
                row.getString("issuer"), row.getString("operator_subject"), row.getString("enrollment_mode"),
                "ACTIVE".equals(row.getString("state"))), operationId, actor);
        if (!replay.isEmpty()) {
            Enrollment prior = replay.getFirst();
            if (!installation.equals(prior.installation()) || !issuer.equals(prior.issuer())
                    || !subject.equals(prior.subject()) || prior.created()) {
                throw blocked("Operator revocation operation ID conflicts with recorded evidence.");
            }
            return prior;
        }
        List<Enrollment> found = db.query("""
                SELECT operation_id, installation_id, issuer, operator_subject, enrollment_mode, state
                  FROM personal_installation_operator_enrollments
                 WHERE installation_id = ? AND issuer = ? AND operator_subject = ?
                   AND state = 'ACTIVE' FOR UPDATE
                """, (row, index) -> new Enrollment(
                row.getObject("operation_id", UUID.class), row.getString("installation_id"),
                row.getString("issuer"), row.getString("operator_subject"), row.getString("enrollment_mode"),
                "ACTIVE".equals(row.getString("state"))), installation, issuer, subject);
        if (found.isEmpty()) {
            throw blocked("No active matching personal operator enrollment exists.");
        }
        Enrollment current = found.getFirst();
        int changed = db.update("""
                UPDATE personal_installation_operator_enrollments
                   SET state = 'REVOKED', revoked_at = ?
                 WHERE operation_id = ? AND state = 'ACTIVE'
                """, java.sql.Timestamp.from(clock.instant()), current.operationId());
        if (changed != 1) {
            throw blocked("Operator enrollment changed during revocation.");
        }
        db.update("""
                INSERT INTO personal_installation_operator_events
                    (event_id, operation_id, event_type, actor_subject)
                VALUES (?, ?, 'REVOKED', ?)
                """, operationId, current.operationId(), actor);
        return new Enrollment(current.operationId(), installation, issuer, subject, current.mode(), true);
    }

    Plan plan(String installation, String issuer, UUID project, VerifiedRecoveryHuman beneficiaryProof,
              VerifiedRecoveryHuman operatorProof,
              VerifiedPersonalProtection protection) {
        return plan(installation, issuer, project, beneficiaryProof, operatorProof, protection, null);
    }

    Plan plan(String installation, String issuer, UUID project, VerifiedRecoveryHuman beneficiaryProof,
              VerifiedRecoveryHuman operatorProof,
              VerifiedPersonalProtection protection, ProspectiveInstallationBaselineService.SelectedManagerTip tip) {
        requireInstallation(installation, issuer);
        requireDistinctProofs(beneficiaryProof, operatorProof, issuer);
        String beneficiary = beneficiaryProof.subject();
        String approver = operatorProof.subject();
        requireSubject(beneficiary);
        requireSubject(approver);
        if (project == null || protection == null) {
            throw blocked("One exact project and Core-verified protection evidence are required.");
        }
        Enrollment enrollment = requireActiveOperator(installation, issuer, approver);
        if ("FRESH_BOOTSTRAP".equals(enrollment.mode())) {
            requireProspectiveBaseline(installation, issuer);
        }
        if (!Boolean.TRUE.equals(db.queryForObject(
                "SELECT EXISTS (SELECT 1 FROM projects WHERE id = ?)", Boolean.class, project))) {
            throw blocked("The selected project does not exist in this installation.");
        }
        Integer owners = db.queryForObject("""
                SELECT COUNT(*) FROM project_memberships
                 WHERE project_id = ? AND role = 'PROJECT_OWNER'
                """, Integer.class, project);
        if (owners == null || owners < 1) {
            throw blocked("Additive recovery requires an existing project with at least one owner.");
        }
        if (Boolean.TRUE.equals(db.queryForObject("""
                SELECT EXISTS (SELECT 1 FROM project_memberships
                 WHERE project_id = ? AND principal_id = ?)
                """, Boolean.class, project, beneficiary))) {
            throw blocked("The beneficiary already has a project membership; no grant is possible.");
        }
        List<String> membershipSnapshot = db.query("""
                SELECT id, principal_id, role FROM project_memberships
                 WHERE project_id = ? ORDER BY id
                """, (row, index) -> row.getObject("id", UUID.class) + "|"
                + row.getString("principal_id") + "|" + row.getString("role"), project);
        String tipDigest = requireSelectedManagerContinuity(installation, issuer, tip);
        String digest = digest(installation, issuer, project, beneficiary, approver,
                enrollment.operationId(), protection, membershipSnapshot, tipDigest);
        return new Plan(installation, issuer, project, beneficiary, approver,
                enrollment.operationId(), protection.backupSetId(), protection.evidenceSha256(),
                membershipSnapshot, digest);
    }

    Authorization issue(String installation, String issuer, UUID project,
                        VerifiedRecoveryHuman beneficiaryProof, VerifiedRecoveryHuman operatorProof,
                        VerifiedPersonalProtection protection, UUID operationId,
                        String authorizedDigest, String exactConfirmation) {
        return issue(installation, issuer, project, beneficiaryProof, operatorProof, protection, operationId,
                authorizedDigest, exactConfirmation, null);
    }

    Authorization issue(String installation, String issuer, UUID project,
                        VerifiedRecoveryHuman beneficiaryProof, VerifiedRecoveryHuman operatorProof,
                        VerifiedPersonalProtection protection, UUID operationId,
                        String authorizedDigest, String exactConfirmation,
                        ProspectiveInstallationBaselineService.SelectedManagerTip tip) {
        requireDistinctProofs(beneficiaryProof, operatorProof, issuer);
        String beneficiary = beneficiaryProof.subject();
        String approver = operatorProof.subject();
        if (!confirmationMatches(exactConfirmation, "AUTHORIZE PERSONAL PROJECT OWNER "
                + installation + " " + project + " " + beneficiary + " " + authorizedDigest)) {
            throw blocked("Exact final-plan confirmation is required.");
        }
        db.execute("SET LOCAL lock_timeout = '10s'");
        db.execute("LOCK TABLE projects, project_memberships, project_ownership_grants, "
                + "personal_installation_operator_enrollments, ownership_recovery_authorizations "
                + "IN SHARE ROW EXCLUSIVE MODE");
        Plan current = plan(installation, issuer, project, beneficiaryProof, operatorProof, protection, tip);
        if (!current.digest().equals(authorizedDigest)) {
            throw blocked("The final ownership plan changed; review and confirm the current plan.");
        }
        List<UUID> completed = db.queryForList(
                "SELECT operation_id FROM project_ownership_grants WHERE plan_sha256 = ?",
                UUID.class, authorizedDigest);
        if (!completed.isEmpty()) {
            throw blocked("This exact plan already has a grant receipt; reconcile it instead of authorizing again.");
        }
        if (Boolean.TRUE.equals(db.queryForObject("""
                SELECT EXISTS (SELECT 1 FROM ownership_recovery_authorizations
                 WHERE plan_sha256 = ? AND state = 'ISSUED' AND expires_at > ?)
                """, Boolean.class, authorizedDigest, java.sql.Timestamp.from(clock.instant())))) {
            throw blocked("A live authorization already exists for this exact plan.");
        }
        byte[] raw = new byte[32];
        RANDOM.nextBytes(raw);
        String capability = Base64.getUrlEncoder().withoutPadding().encodeToString(raw);
        String capabilityHash = sha256(capability);
        UUID authorizationId = UUID.randomUUID();
        Instant now = clock.instant();
        Instant expires = now.plus(AUTHORIZATION_LIFETIME);
        db.update("""
                INSERT INTO ownership_recovery_authorizations
                     (authorization_id, operation_id, installation_id, issuer, project_id,
                     beneficiary_subject, approver_subject, operator_enrollment_operation_id,
                     protection_reference, protection_evidence_sha256, plan_sha256, capability_sha256,
                     state, issued_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ISSUED', ?, ?)
                """, authorizationId, operationId, installation, issuer, project, beneficiary, approver,
                current.enrollmentOperation(), protection.backupSetId(), protection.evidenceSha256(),
                authorizedDigest, capabilityHash,
                java.sql.Timestamp.from(now), java.sql.Timestamp.from(expires));
        db.update("""
                INSERT INTO ownership_recovery_authorization_events
                    (event_id, authorization_id, event_type, actor_subject)
                VALUES (?, ?, 'ISSUED', ?)
                """, UUID.randomUUID(), authorizationId, approver);
        return new Authorization(authorizationId, operationId, capability, expires, authorizedDigest);
    }

    void revokeAuthorization(UUID authorizationId, VerifiedRecoveryHuman operatorProof,
                             String exactConfirmation) {
        String approver = operatorProof.subject();
        requireSubject(approver);
        if (!confirmationMatches(exactConfirmation,
                "REVOKE PERSONAL OWNER AUTHORIZATION " + authorizationId + " " + approver)) {
            throw blocked("Exact authorization revocation confirmation is required.");
        }
        db.execute("SET LOCAL lock_timeout = '10s'");
        db.execute("LOCK TABLE ownership_recovery_authorizations, ownership_recovery_authorization_events "
                + "IN SHARE ROW EXCLUSIVE MODE");
        List<String> authorization = db.query("""
                SELECT installation_id, issuer, state FROM ownership_recovery_authorizations
                 WHERE authorization_id = ? AND approver_subject = ?
                 FOR UPDATE
                """, (row, index) -> row.getString("installation_id") + "\n" + row.getString("issuer")
                        + "\n" + row.getString("state"),
                authorizationId, approver);
        if (authorization.isEmpty()) {
            throw blocked("No matching authorization exists for this approver.");
        }
        String[] binding = authorization.getFirst().split("\n", -1);
        requireInstallation(binding[0], binding[1]);
        if ("REVOKED".equals(binding[2])) {
            if (Boolean.TRUE.equals(db.queryForObject("""
                    SELECT EXISTS (SELECT 1 FROM ownership_recovery_authorization_events
                     WHERE authorization_id = ? AND event_type = 'REVOKED' AND actor_subject = ?)
                    """, Boolean.class, authorizationId, approver))) {
                return;
            }
            throw blocked("Revoked authorization is missing its matching durable event.");
        }
        if (!"ISSUED".equals(binding[2])) {
            throw blocked("Only an unused issued authorization can be revoked.");
        }
        int changed = db.update("""
                UPDATE ownership_recovery_authorizations SET state = 'REVOKED'
                 WHERE authorization_id = ? AND approver_subject = ? AND state = 'ISSUED'
                """, authorizationId, approver);
        if (changed != 1) {
            throw blocked("Recovery authorization changed during revocation.");
        }
        db.update("""
                INSERT INTO ownership_recovery_authorization_events
                    (event_id, authorization_id, event_type, actor_subject)
                VALUES (?, ?, 'REVOKED', ?)
                """, UUID.randomUUID(), authorizationId, approver);
    }

    Outcome apply(UUID authorizationId, UUID operationId, UUID project,
                  VerifiedRecoveryHuman beneficiaryProof, VerifiedRecoveryHuman operatorProof,
                  String authorizedDigest, VerifiedPersonalProtection protection, String capability) {
        return apply(authorizationId, operationId, project, beneficiaryProof, operatorProof, authorizedDigest,
                protection, capability, null);
    }

    Outcome apply(UUID authorizationId, UUID operationId, UUID project,
                  VerifiedRecoveryHuman beneficiaryProof, VerifiedRecoveryHuman operatorProof,
                  String authorizedDigest, VerifiedPersonalProtection protection, String capability,
                  ProspectiveInstallationBaselineService.SelectedManagerTip tip) {
        String beneficiary = beneficiaryProof.subject();
        String approver = operatorProof.subject();
        requireDistinctProofs(beneficiaryProof, operatorProof, FirstProjectCommand.ISSUER);
        requireSubject(beneficiary);
        requireSubject(approver);
        if (capability == null || !capability.matches("[A-Za-z0-9_-]{43}")) {
            throw blocked("The one-time recovery authorization was not supplied.");
        }
        db.execute("SET LOCAL lock_timeout = '10s'");
        db.execute("LOCK TABLE projects, project_memberships, project_ownership_grants, "
                + "project_ownership_grant_changes, personal_installation_operator_enrollments, "
                + "ownership_recovery_authorizations, ownership_recovery_authorization_events "
                + "IN SHARE ROW EXCLUSIVE MODE");

        List<AuthRow> rows = db.query("""
                SELECT authorization_id, operation_id, installation_id, issuer, project_id,
                       beneficiary_subject, approver_subject, operator_enrollment_operation_id,
                       protection_reference, protection_evidence_sha256, plan_sha256,
                       capability_sha256, state, expires_at
                  FROM ownership_recovery_authorizations
                 WHERE authorization_id = ? AND operation_id = ? FOR UPDATE
                """, (row, index) -> new AuthRow(
                row.getObject("authorization_id", UUID.class), row.getObject("operation_id", UUID.class),
                row.getString("installation_id"), row.getString("issuer"), row.getObject("project_id", UUID.class),
                row.getString("beneficiary_subject"), row.getString("approver_subject"),
                row.getObject("operator_enrollment_operation_id", UUID.class),
                row.getObject("protection_reference", UUID.class),
                row.getString("protection_evidence_sha256"), row.getString("plan_sha256"),
                row.getString("capability_sha256"), row.getString("state"),
                row.getTimestamp("expires_at").toInstant()), authorizationId, operationId);
        if (rows.isEmpty()) {
            throw blocked("Recovery authorization identity was not found.");
        }
        AuthRow authorization = rows.getFirst();
        if (!authorization.operationId().equals(operationId)
                || !authorization.project().equals(project) || !authorization.beneficiary().equals(beneficiary)
                || !authorization.approver().equals(approver)
                || !authorization.digest().equals(authorizedDigest)
                || !authorization.protectionReference().equals(protection.backupSetId())
                || !authorization.protectionEvidenceSha256().equals(protection.evidenceSha256())) {
            throw blocked("Recovery authorization does not match the exact approved operation.");
        }
        List<Outcome> priorGrant = db.query("""
                SELECT g.operation_id, g.authorization_id, c.project_id, c.membership_id,
                       g.destination_principal_id, g.plan_sha256
                  FROM project_ownership_grants g
                  JOIN project_ownership_grant_changes c ON c.operation_id = g.operation_id
                 WHERE g.grant_kind = 'ADDITIVE_RECOVERY' AND g.plan_sha256 = ?
                """, (row, index) -> new Outcome(
                row.getObject("operation_id", UUID.class), row.getObject("authorization_id", UUID.class),
                row.getObject("project_id", UUID.class), row.getObject("membership_id", UUID.class),
                row.getString("destination_principal_id"), row.getString("plan_sha256"), false),
                authorizedDigest);
        if (!priorGrant.isEmpty()) {
            Outcome prior = priorGrant.getFirst();
            if (!prior.authorizationId().equals(authorizationId)
                    || !prior.operationId().equals(operationId)
                    || !prior.project().equals(project)
                    || !prior.beneficiary().equals(beneficiary)) {
                throw blocked("The plan digest is already bound to a different recovery outcome.");
            }
            return prior;
        }
        if (!"ISSUED".equals(authorization.state()) || !authorization.expiresAt().isAfter(clock.instant())
                || !MessageDigest.isEqual(authorization.capabilityHash().getBytes(StandardCharsets.US_ASCII),
                sha256(capability).getBytes(StandardCharsets.US_ASCII))) {
            throw blocked("Recovery authorization is expired, revoked, consumed, or invalid.");
        }
        requireInstallation(authorization.installation(), authorization.issuer());
        requireActiveOperator(authorization.installation(), authorization.issuer(), approver);
        Plan current = plan(authorization.installation(), authorization.issuer(), project,
                beneficiaryProof, operatorProof, protection, tip);
        if (!current.enrollmentOperation().equals(authorization.enrollmentOperation())
                || !current.digest().equals(authorizedDigest)) {
            throw blocked("The approved project, operator enrollment, or protection state changed.");
        }
        UUID membershipId = UUID.randomUUID();
        db.update("""
                INSERT INTO project_memberships (id, principal_id, project_id, role)
                VALUES (?, ?, ?, 'PROJECT_OWNER')
                """, membershipId, beneficiary, project);
        int consumed = db.update("""
                UPDATE ownership_recovery_authorizations
                   SET state = 'CONSUMED', consumed_at = ?
                 WHERE authorization_id = ? AND state = 'ISSUED' AND expires_at > ?
                """, java.sql.Timestamp.from(clock.instant()), authorizationId,
                java.sql.Timestamp.from(clock.instant()));
        if (consumed != 1) {
            throw blocked("Recovery authorization could not be consumed; the grant was not committed.");
        }
        db.update("""
                INSERT INTO ownership_recovery_authorization_events
                    (event_id, authorization_id, event_type, actor_subject)
                VALUES (?, ?, 'CONSUMED', ?)
                """, UUID.randomUUID(), authorizationId, approver);
        db.update("""
                INSERT INTO project_ownership_grants
                    (operation_id, grant_kind, destination_principal_id, actor_principal_id, actor_kind,
                     plan_sha256, installation_id, issuer, approver_principal_id, authorization_id)
                VALUES (?, 'ADDITIVE_RECOVERY', ?, ?, 'PERSONAL_OPERATOR', ?, ?, ?, ?, ?)
                """, operationId, beneficiary, approver, authorizedDigest, authorization.installation(),
                authorization.issuer(), approver, authorizationId);
        db.update("""
                INSERT INTO project_ownership_grant_changes
                    (operation_id, project_id, membership_id, action, previous_role)
                VALUES (?, ?, ?, 'INSERTED', NULL)
                """, operationId, project, membershipId);
        return new Outcome(operationId, authorizationId, project, membershipId,
                beneficiary, authorizedDigest, true);
    }

    Reconciliation reconcile(UUID operationId) {
        List<Reconciliation> grants = db.query("""
                SELECT g.operation_id, g.authorization_id, c.project_id, c.membership_id,
                       g.destination_principal_id, g.plan_sha256
                  FROM project_ownership_grants g
                  JOIN project_ownership_grant_changes c ON c.operation_id = g.operation_id
                 WHERE g.operation_id = ? AND g.grant_kind = 'ADDITIVE_RECOVERY'
                """, (row, index) -> new Reconciliation("APPLIED",
                row.getObject("operation_id", UUID.class), row.getObject("authorization_id", UUID.class),
                row.getObject("project_id", UUID.class), row.getObject("membership_id", UUID.class),
                row.getString("destination_principal_id"), row.getString("plan_sha256")), operationId);
        if (!grants.isEmpty()) {
            return grants.getFirst();
        }
        List<Reconciliation> pending = db.query("""
                SELECT state, operation_id, authorization_id, project_id, beneficiary_subject, plan_sha256
                  FROM ownership_recovery_authorizations WHERE operation_id = ?
                """, (row, index) -> new Reconciliation(row.getString("state"),
                row.getObject("operation_id", UUID.class), row.getObject("authorization_id", UUID.class),
                row.getObject("project_id", UUID.class), null, row.getString("beneficiary_subject"),
                row.getString("plan_sha256")), operationId);
        return pending.isEmpty()
                ? new Reconciliation("NOT_FOUND", operationId, null, null, null, null, null)
                : pending.getFirst();
    }

    private Enrollment requireActiveOperator(String installation, String issuer, String subject) {
        List<Enrollment> rows = db.query("""
                SELECT operation_id, installation_id, issuer, operator_subject, enrollment_mode, state
                  FROM personal_installation_operator_enrollments
                 WHERE installation_id = ? AND issuer = ? AND operator_subject = ? AND state = 'ACTIVE'
                """, (row, index) -> new Enrollment(
                row.getObject("operation_id", UUID.class), row.getString("installation_id"),
                row.getString("issuer"), row.getString("operator_subject"), row.getString("enrollment_mode"),
                "ACTIVE".equals(row.getString("state"))), installation, issuer, subject);
        if (rows.size() != 1) {
            throw blocked("The authenticated human is not the active personal installation operator.");
        }
        return rows.getFirst();
    }

    /**
     * ADR-093 D9/D10: Core verifies that the selected-manager tip names the latest recorded continuity state
     * of the applicable prospective baseline. Returns the tip digest bound into the ownership plan digest.
     * Without any prospective baseline no tip may be supplied.
     */
    private String requireSelectedManagerContinuity(String installation, String issuer,
            ProspectiveInstallationBaselineService.SelectedManagerTip tip) {
        boolean baselineTableExists = Boolean.TRUE.equals(db.queryForObject(
                "SELECT to_regclass('prospective_installation_baselines') IS NOT NULL", Boolean.class));
        boolean baselineExists = baselineTableExists && Boolean.TRUE.equals(db.queryForObject(
                "SELECT EXISTS (SELECT 1 FROM prospective_installation_baselines"
                        + " WHERE installation_id = ? AND issuer = ?)", Boolean.class, installation, issuer));
        if (!baselineExists) {
            // ADR-093 D11: absence of a baseline is never positive authorization. Ownership recovery requires
            // the explicit initial authority establishment ceremony (ADR-093 D6) to have completed first.
            if (tip != null) {
                throw blocked("Selected-manager tip has no applicable prospective baseline.");
            }
            boolean authorizationRecorded = baselineTableExists && Boolean.TRUE.equals(db.queryForObject(
                    "SELECT EXISTS (SELECT 1 FROM exceptional_installation_recovery_authorizations"
                            + " WHERE installation_id = ? AND issuer = ?)", Boolean.class, installation, issuer));
            if (authorizationRecorded) {
                throw blocked("Baseline authority is recorded without a baseline; ownership recovery is refused.");
            }
            throw blocked("Ownership recovery requires completed initial authority establishment.");
        }
        requireProspectiveBaseline(installation, issuer);
        if (tip == null) {
            throw blocked("Ownership recovery requires authenticated selected-manager continuity.");
        }
        if (!installation.equals(tip.installation())) {
            throw blocked("Selected-manager tip belongs to another installation.");
        }
        if (!ProspectiveInstallationBaselineService.CONFIGURATION_SCHEMA.equals(tip.configurationSchema())) {
            throw blocked("Configuration observation schema is unsupported.");
        }
        Map<String, Object> baseline = db.queryForMap("""
                SELECT baseline_id, operations_manifest_sha256, candidate_manifest_sha256,
                       release_manifest_sha256, configuration_observation_sha256,
                       runtime_observation_sha256, state_observation_sha256
                  FROM prospective_installation_baselines
                 WHERE installation_id = ? AND issuer = ?
                """, installation, issuer);
        List<Map<String, Object>> receipts = db.queryForList("""
                SELECT successor_operations_manifest_sha256, candidate_manifest_sha256,
                       release_manifest_sha256, configuration_observation_sha256,
                       runtime_observation_sha256, state_observation_sha256
                  FROM prospective_installation_successor_receipts
                 WHERE baseline_id = ?
                 ORDER BY recorded_at DESC, receipt_id DESC LIMIT 1
                """, baseline.get("baseline_id"));
        Map<String, Object> latest = receipts.isEmpty() ? Map.of(
                "successor_operations_manifest_sha256", baseline.get("operations_manifest_sha256"),
                "candidate_manifest_sha256", baseline.get("candidate_manifest_sha256"),
                "release_manifest_sha256", baseline.get("release_manifest_sha256"),
                "configuration_observation_sha256", baseline.get("configuration_observation_sha256"),
                "runtime_observation_sha256", baseline.get("runtime_observation_sha256"),
                "state_observation_sha256", baseline.get("state_observation_sha256")) : receipts.getFirst();
        if (!tip.successorOperationsManifest().equals(latest.get("successor_operations_manifest_sha256"))) {
            throw blocked("Selected-manager tip does not name the latest recorded continuity state.");
        }
        if (!tip.candidateManifest().equals(latest.get("candidate_manifest_sha256"))
                || !tip.releaseManifest().equals(latest.get("release_manifest_sha256"))) {
            throw blocked("Application identity is not applicable to the recorded continuity chain.");
        }
        if (!tip.configurationObservationSha256().equals(latest.get("configuration_observation_sha256"))
                || !tip.runtimeObservationSha256().equals(latest.get("runtime_observation_sha256"))
                || !tip.stateObservationSha256().equals(latest.get("state_observation_sha256"))) {
            throw blocked("Selected-manager observations are stale or inapplicable.");
        }
        return ProspectiveInstallationBaselineService.selectedManagerDigest(tip);
    }

    private void requireProspectiveBaseline(String installation, String issuer) {
        if (!Boolean.TRUE.equals(db.queryForObject("""
                SELECT EXISTS (
                    SELECT 1
                      FROM prospective_installation_baselines b
                      JOIN exceptional_installation_recovery_authorizations a
                        ON a.authorization_id = b.authorization_id
                       AND a.operation_id = b.operation_id
                       AND a.installation_id = b.installation_id
                     WHERE b.installation_id = ? AND b.issuer = ? AND b.installation_scope = 'PERSONAL'
                       AND b.purpose = 'ESTABLISH_PROSPECTIVE_BASELINE'
                       AND b.configuration_schema_version = 'devlog-config-observation-v1'
                       AND jsonb_typeof(b.configuration_observation) = 'object'
                       AND b.configuration_observation ->> 'schemaVersion' = '1'
                       AND b.configuration_observation ->> 'canonicalizer' = 'devlog-config-canonical-v1'
                       AND b.configuration_observation ->> 'observationSchema' = b.configuration_schema_version
                       AND a.purpose = b.purpose AND a.state = 'CONSUMED'
                       AND a.consumed_at IS NOT NULL
                       AND a.issuer = b.issuer AND a.human_subject = b.establishing_human_subject
                       AND a.confirmation_sha256 = b.confirmation_sha256
                       AND a.final_plan_sha256 = b.final_plan_sha256
                       AND a.operations_manifest_sha256 = b.operations_manifest_sha256
                       AND a.candidate_manifest_sha256 = b.candidate_manifest_sha256
                       AND a.release_manifest_sha256 = b.release_manifest_sha256
                )
                """, Boolean.class, installation, issuer))) {
            throw blocked("Fresh personal bootstrap requires an applicable immutable prospective baseline.");
        }
    }

    private static void requireDistinctProofs(VerifiedRecoveryHuman beneficiary,
                                              VerifiedRecoveryHuman operator, String issuer) {
        if (beneficiary == null || operator == null || !issuer.equals(beneficiary.issuer())
                || !issuer.equals(operator.issuer()) || beneficiary.subject() == null
                || operator.subject() == null || beneficiary.tokenId().equals(operator.tokenId())) {
            throw blocked("Distinct fresh Core-verified human proofs from the bound issuer are required.");
        }
    }

    private static boolean confirmationMatches(String provided, String expected) {
        return provided != null && MessageDigest.isEqual(
                provided.getBytes(StandardCharsets.UTF_8), expected.getBytes(StandardCharsets.UTF_8));
    }

    private void requireInstallation(String installation, String issuer) {
        if (!Boolean.TRUE.equals(db.queryForObject(
                "SELECT to_regclass('devlog_installation.identity') IS NOT NULL", Boolean.class))) {
            throw blocked("This database was not initialized for standalone setup.");
        }
        if (!Boolean.TRUE.equals(db.queryForObject("""
                SELECT EXISTS (SELECT 1 FROM devlog_installation.identity
                    WHERE singleton AND installation_id = ? AND issuer = ?)
                """, Boolean.class, installation, issuer))) {
            throw blocked("Database installation identity or issuer does not match.");
        }
    }

    static String digest(String installation, String issuer, UUID project, String beneficiary, String approver,
                         UUID enrollmentOperation, VerifiedPersonalProtection protection,
                         List<String> membershipSnapshot, String selectedManagerTipDigest) {
        StringBuilder canonical = new StringBuilder("personal-additive-owner-v2\n")
                .append(installation).append('\n').append(issuer).append('\n').append(project).append('\n')
                .append(beneficiary).append('\n').append(approver).append('\n')
                .append(enrollmentOperation).append("\nPROJECT_OWNER\n")
                .append(protection.backupSetId()).append('\n')
                .append(protection.backupSha256()).append('\n')
                .append(protection.sourceReleaseSha256()).append('\n')
                .append(protection.evidenceSha256()).append('\n');
        canonical.append("selected-manager ").append(selectedManagerTipDigest).append('\n');
        membershipSnapshot.forEach(row -> canonical.append(row).append('\n'));
        return sha256(canonical.toString());
    }

    private static String sha256(String value) {
        return sha256Hex(value.getBytes(StandardCharsets.UTF_8));
    }

    static String sha256Hex(byte[] value) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(value));
        } catch (java.security.NoSuchAlgorithmException exception) {
            throw new IllegalStateException(exception);
        }
    }

    private static void requireSubject(String value) {
        if (value == null || !value.matches(SUBJECT_PATTERN)) {
            throw blocked("A confirmed human Keycloak subject UUID is required.");
        }
    }

    private static FirstProjectProvisioning.Blocked blocked(String message) {
        return new FirstProjectProvisioning.Blocked(message);
    }

    private record AuthRow(UUID authorizationId, UUID operationId, String installation, String issuer,
                           UUID project, String beneficiary, String approver, UUID enrollmentOperation,
                           UUID protectionReference, String protectionEvidenceSha256, String digest,
                           String capabilityHash, String state,
                           Instant expiresAt) {}
}
