-- Story 0323 / ADR-096: creation confirmed in the MCP client or typed in the shell.

ALTER TABLE project_administration_operations
    DROP CONSTRAINT project_administration_operations_operation_check,
    DROP CONSTRAINT ck_project_administration_source;

ALTER TABLE project_administration_operations
    ADD CONSTRAINT project_administration_operations_operation_check CHECK (operation IN
        ('CREATE', 'FOLLOW_SOURCE', 'UNFOLLOW_SOURCE', 'ARCHIVE', 'REACTIVATE', 'DELETE',
         'OPEN_TO_AGENT', 'CLOSE_TO_AGENT')),
    ADD CONSTRAINT ck_project_administration_source CHECK (
        (operation IN ('CREATE', 'FOLLOW_SOURCE', 'UNFOLLOW_SOURCE')) = (source_id IS NOT NULL));

-- ADR-096 D2: the receipt says who acted, and never claims a verified human creator.
ALTER TABLE project_ownership_grants
    DROP CONSTRAINT project_ownership_grants_actor_kind_check,
    DROP CONSTRAINT ck_project_ownership_grant_actor;

ALTER TABLE project_ownership_grants
    ADD CONSTRAINT project_ownership_grants_actor_kind_check
        CHECK (actor_kind IN ('HUMAN_CREATOR', 'OPERATOR', 'PERSONAL_OPERATOR', 'CLIENT_CONFIRMED')),
    ADD CONSTRAINT ck_project_ownership_grant_actor CHECK (
        (grant_kind = 'CREATION' AND actor_kind IN ('HUMAN_CREATOR', 'OPERATOR', 'CLIENT_CONFIRMED')
            AND installation_id IS NULL AND issuer IS NULL
            AND approver_principal_id IS NULL AND authorization_id IS NULL)
        OR (grant_kind = 'ASSIGNMENT' AND actor_kind = 'OPERATOR'
            AND installation_id IS NULL AND issuer IS NULL
            AND approver_principal_id IS NULL AND authorization_id IS NULL)
        OR (grant_kind = 'ADDITIVE_RECOVERY' AND actor_kind = 'PERSONAL_OPERATOR'
            AND installation_id IS NOT NULL AND issuer IS NOT NULL
            AND approver_principal_id IS NOT NULL AND authorization_id IS NOT NULL));

-- ADR-096 D3: projects open to the configured agent, in addition to its configured list.
CREATE TABLE project_agent_access (
    project_id UUID PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
    opened_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
