package com.hopeful117.devlogai.provisioning;

import org.springframework.jdbc.core.JdbcTemplate;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;

/**
 * Operator-only reassignment of existing PROJECT_OWNER memberships to a verified human
 * principal. Plan is read-only; apply repeats every check under a table lock, refuses a
 * stale plan, and commits all changes and the audit receipt together or not at all.
 */
class ProjectOwnerRecoveryService {
    private static final int MAX_MEMBERSHIPS = 100;
    private static final String SUBJECT_PATTERN = "[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}";

    private final JdbcTemplate db;

    ProjectOwnerRecoveryService(JdbcTemplate db) {
        this.db = db;
    }

    record Change(UUID membershipId, UUID projectId, String previousPrincipal) {
    }

    record Plan(String installation, String issuer, String destination, List<Change> changes, String digest) {
    }

    record Outcome(UUID operation, String digest, boolean applied) {
    }

    /** Read-only: builds and digests the proposed reassignment. Writes nothing. */
    Plan plan(String installation, String issuer, String destination, Collection<UUID> membershipIds) {
        requireInstallation(installation, issuer);
        if (destination == null || !destination.matches(SUBJECT_PATTERN)) {
            throw blocked("The destination must be a confirmed Keycloak user ID.");
        }
        if (membershipIds == null || membershipIds.isEmpty() || membershipIds.size() > MAX_MEMBERSHIPS
                || new java.util.HashSet<>(membershipIds).size() != membershipIds.size()) {
            throw blocked("Select between 1 and " + MAX_MEMBERSHIPS + " distinct ownership memberships.");
        }
        List<Change> changes = new ArrayList<>();
        for (UUID membershipId : membershipIds) {
            List<Change> found = db.query("""
                    SELECT id, project_id, principal_id, role FROM project_memberships WHERE id = ?
                    """, (row, index) -> {
                if (!"PROJECT_OWNER".equals(row.getString("role"))) {
                    throw blocked("A selected membership is not a project owner grant.");
                }
                return new Change(row.getObject("id", UUID.class), row.getObject("project_id", UUID.class),
                        row.getString("principal_id"));
            }, membershipId);
            if (found.size() != 1) {
                throw blocked("A selected membership does not exist; the plan is stale.");
            }
            Change change = found.getFirst();
            if (change.previousPrincipal().equals(destination)) {
                throw blocked("A selected membership already belongs to the destination.");
            }
            if (Boolean.TRUE.equals(db.queryForObject("""
                    SELECT EXISTS (SELECT 1 FROM project_memberships WHERE principal_id = ? AND project_id = ?)
                    """, Boolean.class, destination, change.projectId()))) {
                throw blocked("The destination already has a membership on a selected project; no change is possible.");
            }
            changes.add(change);
        }
        changes.sort((a, b) -> a.membershipId().toString().compareTo(b.membershipId().toString()));
        return new Plan(installation, issuer, destination, changes, digest(installation, issuer, destination, changes));
    }

    /**
     * Applies exactly the plan whose digest the operator authorised. Must run inside one
     * transaction (the caller opens it); takes a table lock so no membership can change between
     * the recheck and the update.
     */
    Outcome apply(String installation, String issuer, String destination,
                         Collection<UUID> membershipIds, String authorisedDigest) {
        db.execute("SET LOCAL lock_timeout = '10s'");
        db.execute("LOCK TABLE project_memberships, project_owner_recoveries IN SHARE ROW EXCLUSIVE MODE");
        // The digest identifies the whole authorised change set. A receipt for it means this
        // exact plan was already applied, so a repeat must succeed without touching anything.
        List<UUID> recorded = db.queryForList(
                "SELECT operation_id FROM project_owner_recoveries WHERE plan_sha256 = ?",
                UUID.class, authorisedDigest);
        if (!recorded.isEmpty()) {
            return new Outcome(recorded.getFirst(), authorisedDigest, false);
        }
        Plan plan = plan(installation, issuer, destination, membershipIds);
        if (!plan.digest().equals(authorisedDigest)) {
            throw blocked("The recovery plan changed since it was assessed; nothing was applied.");
        }
        UUID operation = UUID.randomUUID();
        db.update("""
                INSERT INTO project_owner_recoveries
                    (operation_id, plan_sha256, installation_id, issuer, destination_subject)
                VALUES (?, ?, ?, ?, ?)
                """, operation, plan.digest(), installation, issuer, destination);
        for (Change change : plan.changes()) {
            int updated = db.update("""
                    UPDATE project_memberships SET principal_id = ?
                    WHERE id = ? AND project_id = ? AND principal_id = ? AND role = 'PROJECT_OWNER'
                    """, destination, change.membershipId(), change.projectId(), change.previousPrincipal());
            if (updated != 1) {
                throw blocked("A membership changed during recovery; nothing was applied.");
            }
            db.update("""
                    INSERT INTO project_owner_recovery_changes
                        (operation_id, membership_id, project_id, previous_principal_id, new_principal_id)
                    VALUES (?, ?, ?, ?, ?)
                    """, operation, change.membershipId(), change.projectId(),
                    change.previousPrincipal(), destination);
        }
        return new Outcome(operation, plan.digest(), true);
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

    /** Canonical digest over everything the operator authorises, in a fixed order. */
    static String digest(String installation, String issuer, String destination, List<Change> changes) {
        StringBuilder canonical = new StringBuilder();
        canonical.append("v1\n").append(installation).append('\n').append(issuer).append('\n')
                .append(destination).append('\n');
        for (Change change : changes) {
            canonical.append(change.membershipId()).append('|').append(change.projectId()).append('|')
                    .append(change.previousPrincipal()).append('\n');
        }
        try {
            byte[] hash = MessageDigest.getInstance("SHA-256")
                    .digest(canonical.toString().getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(hash);
        } catch (java.security.NoSuchAlgorithmException exception) {
            throw new IllegalStateException(exception);
        }
    }

    private static FirstProjectProvisioning.Blocked blocked(String message) {
        return new FirstProjectProvisioning.Blocked(message);
    }
}
