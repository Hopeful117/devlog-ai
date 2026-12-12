package com.hopeful117.devlogai.provisioning;

import com.hopeful117.devlogai.authorization.ProjectOwnershipGrantRecorder;
import org.springframework.jdbc.core.JdbcTemplate;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Comparator;
import java.util.UUID;

/**
 * Operator assignment of an initial PROJECT_OWNER to existing ownerless projects. Refuses any
 * project that already has an owner (orphaned owners use V107 recovery). A destination that
 * already holds a PROJECT_READER membership on a project is promoted explicitly: the change is in
 * the plan digest and in the V108 receipt. No other membership is modified or removed.
 * Plan is read-only; apply repeats every check under a table lock and writes the receipt and all
 * changes in one transaction. The caller opens that transaction.
 */
class ProjectOwnershipAssignmentService {
    static final int MAX_PROJECTS = 100;
    static final String OPERATOR_ACTOR = "standalone-operator";
    private static final String SUBJECT_PATTERN = "[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}";

    private final JdbcTemplate db;
    private final ProjectOwnershipGrantRecorder recorder;

    ProjectOwnershipAssignmentService(JdbcTemplate db) {
        this.db = db;
        this.recorder = new ProjectOwnershipGrantRecorder(db);
    }

    /**
     * One proposed change. {@code membershipId} is the existing reader membership for PROMOTED and
     * null for INSERTED (its identifier is generated at apply time).
     */
    record Change(UUID projectId, UUID membershipId, String action, String previousRole) {
    }

    record Plan(String destination, List<Change> changes, String digest) {
    }

    record Outcome(UUID operation, String digest, boolean applied) {
    }

    /** Read-only: builds and digests the proposed assignment. Writes nothing. */
    Plan plan(String installation, String issuer, String destination, Collection<UUID> projectIds) {
        requireInstallation(installation, issuer);
        if (destination == null || !destination.matches(SUBJECT_PATTERN)) {
            throw blocked("The destination must be a confirmed Keycloak user ID.");
        }
        if (projectIds == null || projectIds.isEmpty() || projectIds.size() > MAX_PROJECTS
                || new java.util.HashSet<>(projectIds).size() != projectIds.size()) {
            throw blocked("Select between 1 and " + MAX_PROJECTS + " distinct projects.");
        }
        List<Change> changes = new ArrayList<>();
        for (UUID projectId : projectIds) {
            if (!Boolean.TRUE.equals(db.queryForObject(
                    "SELECT EXISTS (SELECT 1 FROM projects WHERE id = ?)", Boolean.class, projectId))) {
                throw blocked("A selected project does not exist.");
            }
            Integer owners = db.queryForObject("""
                    SELECT COUNT(*) FROM project_memberships WHERE project_id = ? AND role = 'PROJECT_OWNER'
                    """, Integer.class, projectId);
            if (owners != null && owners > 0) {
                throw blocked("A selected project already has an owner; use owner recovery for orphaned owners.");
            }
            List<Map<String, Object>> existing = db.queryForList("""
                    SELECT id, role FROM project_memberships WHERE project_id = ? AND principal_id = ?
                    """, projectId, destination);
            if (existing.isEmpty()) {
                changes.add(new Change(projectId, null, "INSERTED", null));
            } else if (existing.size() == 1 && "PROJECT_READER".equals(existing.getFirst().get("role"))) {
                changes.add(new Change(projectId, (UUID) existing.getFirst().get("id"), "PROMOTED", "PROJECT_READER"));
            } else {
                throw blocked("The destination holds an unexpected membership on a selected project.");
            }
        }
        changes.sort(Comparator.comparing(change -> change.projectId().toString()));
        return new Plan(destination, changes, digest(installation, issuer, destination, changes));
    }

    /**
     * Applies exactly the plan whose digest the operator authorised. Must run inside one
     * transaction: takes a table lock so no membership or project changes between the recheck and
     * the writes, and a receipt for the same digest makes a repeat a no-op.
     */
    Outcome apply(String installation, String issuer, String destination,
                  Collection<UUID> projectIds, String authorisedDigest) {
        db.execute("SET LOCAL lock_timeout = '10s'");
        db.execute("LOCK TABLE projects, project_memberships, project_ownership_grants IN SHARE ROW EXCLUSIVE MODE");
        List<UUID> recorded = db.queryForList(
                "SELECT operation_id FROM project_ownership_grants WHERE plan_sha256 = ?",
                UUID.class, authorisedDigest);
        if (!recorded.isEmpty()) {
            return new Outcome(recorded.getFirst(), authorisedDigest, false);
        }
        Plan plan = plan(installation, issuer, destination, projectIds);
        if (!plan.digest().equals(authorisedDigest)) {
            throw blocked("The assignment plan changed since it was assessed; nothing was applied.");
        }
        UUID operation = UUID.randomUUID();
        recorder.recordGrant(operation, "ASSIGNMENT", destination, OPERATOR_ACTOR, "OPERATOR", plan.digest());
        for (Change change : plan.changes()) {
            if ("INSERTED".equals(change.action())) {
                UUID membership = UUID.randomUUID();
                db.update("""
                        INSERT INTO project_memberships (id, principal_id, project_id, role)
                        VALUES (?, ?, ?, 'PROJECT_OWNER')
                        """, membership, destination, change.projectId());
                recorder.recordChange(operation, change.projectId(), membership, "INSERTED", null);
            } else {
                int updated = db.update("""
                        UPDATE project_memberships SET role = 'PROJECT_OWNER'
                        WHERE id = ? AND project_id = ? AND principal_id = ? AND role = 'PROJECT_READER'
                        """, change.membershipId(), change.projectId(), destination);
                if (updated != 1) {
                    throw blocked("A membership changed during assignment; nothing was applied.");
                }
                recorder.recordChange(operation, change.projectId(), change.membershipId(), "PROMOTED", "PROJECT_READER");
            }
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
        canonical.append("assign-v1\n").append(installation).append('\n').append(issuer).append('\n')
                .append(destination).append('\n');
        for (Change change : changes) {
            canonical.append(change.projectId()).append('|').append(change.action()).append('|')
                    .append(change.membershipId() == null ? "" : change.membershipId()).append('|')
                    .append(change.previousRole() == null ? "" : change.previousRole()).append('\n');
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
