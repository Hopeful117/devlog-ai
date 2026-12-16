package com.hopeful117.devlogai.provisioning;

import com.hopeful117.devlogai.authorization.ProjectMembership;
import com.hopeful117.devlogai.authorization.ProjectOwnershipGrantRecorder;
import com.hopeful117.devlogai.authorization.ProjectRole;
import com.hopeful117.devlogai.project.dto.request.CreateProjectRequest;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.service.ProjectService;
import jakarta.persistence.EntityManager;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.UUID;

class FirstProjectProvisioning {
    private final JdbcTemplate db;
    private final EntityManager entities;
    private final ProjectService projects;
    private final ProjectOwnershipGrantRecorder ownershipGrants;

    FirstProjectProvisioning(
            JdbcTemplate db,
            EntityManager entities,
            ProjectService projects,
            ProjectOwnershipGrantRecorder ownershipGrants) {
        this.db = db;
        this.entities = entities;
        this.projects = projects;
        this.ownershipGrants = ownershipGrants;
    }

    @Transactional(isolation = Isolation.READ_COMMITTED)
    public Outcome provision(String installation, String issuer, String subject, String name) {
        db.execute("SET LOCAL lock_timeout = '10s'");
        // Blocks competing inserts/updates, including ordinary project creation, before reading eligibility.
        db.execute("LOCK TABLE projects, project_memberships IN SHARE ROW EXCLUSIVE MODE");
        if (!exists("SELECT to_regclass('devlog_installation.identity') IS NOT NULL")) {
            throw new Blocked("This database was not initialized for standalone setup.");
        }
        if (!exists("""
                SELECT EXISTS (SELECT 1 FROM devlog_installation.identity
                    WHERE singleton AND installation_id = ? AND issuer = ?)
                """, installation, issuer)) {
            throw new Blocked("Database installation identity or issuer does not match.");
        }
        List<Receipt> receipts = db.query("""
                SELECT operation_id, installation_id, issuer, subject_id, project_name, project_id, membership_id
                FROM standalone_first_project WHERE singleton
                """, (row, index) -> new Receipt(row.getObject("operation_id", UUID.class),
                row.getString("installation_id"), row.getString("issuer"),
                row.getString("subject_id"), row.getString("project_name"),
                row.getObject("project_id", UUID.class), row.getObject("membership_id", UUID.class)));
        if (!receipts.isEmpty()) {
            return recover(receipts.getFirst(), installation, issuer, subject, name);
        }
        if (exists("SELECT EXISTS (SELECT 1 FROM projects)")) {
            throw new Blocked("The database already contains projects; initial setup is unavailable.");
        }

        UUID project = projects.createOwnerlessForProvisioning(
                CreateProjectRequest.builder().name(name).build(),
                new OwnerlessProjectProvisioningPermit()).getId();
        ProjectMembership grant = ProjectMembership.builder()
                .principalId(subject)
                .project(entities.getReference(Project.class, project))
                .role(ProjectRole.PROJECT_OWNER)
                .build();
        entities.persist(grant);
        entities.flush();
        UUID operation = UUID.randomUUID();
        ownershipGrants.recordGrant(operation, "CREATION", subject, subject, "HUMAN_CREATOR", null);
        ownershipGrants.recordChange(operation, project, grant.getId(), "INSERTED", null);
        // The first project insert has reserved the singleton within this transaction.
        int written = db.update("""
                UPDATE standalone_first_project
                SET operation_id = ?, installation_id = ?, issuer = ?, subject_id = ?,
                    project_name = ?, project_id = ?, membership_id = ?, completed_at = CURRENT_TIMESTAMP
                WHERE singleton AND operation_id IS NULL
                """, operation, installation, issuer, subject, name, project, grant.getId());
        if (written != 1) {
            throw new Blocked("Initial setup state is inconsistent; no grant was committed.");
        }
        return new Outcome(project, operation, true);
    }

    private Outcome recover(Receipt receipt, String installation, String issuer, String subject, String name) {
        if (receipt.operation() == null) {
            throw new Blocked("A project was previously created; initial setup is closed.");
        }
        if (!installation.equals(receipt.installation()) || !issuer.equals(receipt.issuer())) {
            throw new Blocked("The recorded setup does not match the installation identity or issuer.");
        }
        if (!subject.equals(receipt.subject()) || !name.equals(receipt.name())) {
            throw new Blocked("Initial setup is already recorded for a different subject or project.");
        }
        if (!exists("""
                SELECT EXISTS (SELECT 1 FROM project_memberships
                    WHERE id = ? AND project_id = ? AND principal_id = ? AND role = 'PROJECT_OWNER')
                """, receipt.membership(), receipt.project(), subject)) {
            throw new Blocked("The recorded project or owner grant changed or was removed; it will not be restored.");
        }
        return new Outcome(receipt.project(), receipt.operation(), false);
    }

    private boolean exists(String sql, Object... args) {
        return Boolean.TRUE.equals(db.queryForObject(sql, Boolean.class, args));
    }

    private record Receipt(UUID operation, String installation, String issuer, String subject, String name,
                           UUID project, UUID membership) {
    }

    record Outcome(UUID project, UUID operation, boolean created) {
    }

    static final class Blocked extends RuntimeException {
        Blocked(String message) {
            super(message);
        }
    }
}
