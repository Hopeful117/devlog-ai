package com.hopeful117.devlogai.authorization;

import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.util.UUID;

/**
 * Writes append-only V108 receipts. Callers must run inside the transaction that persists the
 * membership, so a failed grant rolls back together with its receipt.
 */
@Component
@RequiredArgsConstructor
public class ProjectOwnershipGrantRecorder {

    private final JdbcTemplate db;

    public void recordGrant(UUID operation, String kind, String destinationPrincipal,
                            String actorPrincipal, String actorKind, String planSha256) {
        db.update("""
                INSERT INTO project_ownership_grants
                    (operation_id, grant_kind, destination_principal_id, actor_principal_id, actor_kind, plan_sha256)
                VALUES (?, ?, ?, ?, ?, ?)
                """, operation, kind, destinationPrincipal, actorPrincipal, actorKind, planSha256);
    }

    public void recordChange(UUID operation, UUID projectId, UUID membershipId, String action, String previousRole) {
        db.update("""
                INSERT INTO project_ownership_grant_changes
                    (operation_id, project_id, membership_id, action, previous_role)
                VALUES (?, ?, ?, ?, ?)
                """, operation, projectId, membershipId, action, previousRole);
    }
}
