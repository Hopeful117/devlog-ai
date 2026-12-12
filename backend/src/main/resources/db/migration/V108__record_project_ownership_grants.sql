-- Append-only receipts for initial project ownership grants: atomic creation grants for
-- eligible human creators, and operator assignments for existing ownerless projects.
-- Recovery of orphaned owner memberships remains recorded by project_owner_recoveries (V107).
-- Membership rows carry no provenance, so the grantor and grant path are recorded here.

CREATE TABLE project_ownership_grants (
    operation_id UUID PRIMARY KEY,
    grant_kind VARCHAR(16) NOT NULL CHECK (grant_kind IN ('CREATION', 'ASSIGNMENT')),
    destination_principal_id VARCHAR(255) NOT NULL,
    actor_principal_id VARCHAR(255) NOT NULL,
    actor_kind VARCHAR(16) NOT NULL CHECK (actor_kind IN ('HUMAN_CREATOR', 'OPERATOR')),
    -- Present only for operator plans; the digest authorises exactly one application.
    plan_sha256 CHAR(64) UNIQUE CHECK (plan_sha256 IS NULL OR plan_sha256 ~ '^[0-9a-f]{64}$'),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_project_ownership_grant_plan CHECK ((grant_kind = 'ASSIGNMENT') = (plan_sha256 IS NOT NULL)),
    CONSTRAINT ck_project_ownership_grant_actor CHECK (
        (grant_kind = 'CREATION' AND actor_kind = 'HUMAN_CREATOR')
        OR (grant_kind = 'ASSIGNMENT' AND actor_kind = 'OPERATOR'))
);

-- Deliberately no foreign key to project_memberships: later membership changes must not
-- erase or invalidate the record of what was granted.
CREATE TABLE project_ownership_grant_changes (
    operation_id UUID NOT NULL REFERENCES project_ownership_grants(operation_id),
    project_id UUID NOT NULL,
    membership_id UUID NOT NULL,
    action VARCHAR(16) NOT NULL CHECK (action IN ('INSERTED', 'PROMOTED')),
    previous_role VARCHAR(32) CHECK (previous_role IS NULL OR previous_role = 'PROJECT_READER'),
    PRIMARY KEY (operation_id, project_id),
    CONSTRAINT ck_project_ownership_change_promotion CHECK ((action = 'PROMOTED') = (previous_role IS NOT NULL))
);

-- Reuses the append-only trigger function created by V107.
CREATE TRIGGER project_ownership_grants_append_only
    BEFORE UPDATE OR DELETE ON project_ownership_grants
    FOR EACH ROW EXECUTE FUNCTION reject_project_owner_recovery_mutation();

CREATE TRIGGER project_ownership_grant_changes_append_only
    BEFORE UPDATE OR DELETE ON project_ownership_grant_changes
    FOR EACH ROW EXECUTE FUNCTION reject_project_owner_recovery_mutation();
