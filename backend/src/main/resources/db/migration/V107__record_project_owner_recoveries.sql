-- Append-only audit of operator-driven project owner recovery (recover-project-owner).
-- One receipt per applied plan; the plan digest is unique, so a repeated apply of the
-- same plan is recognised rather than applied twice.
CREATE TABLE project_owner_recoveries (
    operation_id UUID PRIMARY KEY,
    plan_sha256 CHAR(64) NOT NULL UNIQUE CHECK (plan_sha256 ~ '^[0-9a-f]{64}$'),
    installation_id TEXT NOT NULL,
    issuer TEXT NOT NULL,
    destination_subject VARCHAR(255) NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Deliberately no foreign key to project_memberships: later membership changes
-- must not erase or invalidate the record of what was changed.
CREATE TABLE project_owner_recovery_changes (
    operation_id UUID NOT NULL REFERENCES project_owner_recoveries(operation_id),
    membership_id UUID NOT NULL,
    project_id UUID NOT NULL,
    previous_principal_id VARCHAR(255) NOT NULL,
    new_principal_id VARCHAR(255) NOT NULL,
    PRIMARY KEY (operation_id, membership_id),
    CHECK (previous_principal_id <> new_principal_id)
);

CREATE FUNCTION reject_project_owner_recovery_mutation() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $function$
BEGIN
    RAISE EXCEPTION 'project owner recovery records are append-only';
END;
$function$;

CREATE TRIGGER project_owner_recoveries_append_only
    BEFORE UPDATE OR DELETE ON project_owner_recoveries
    FOR EACH ROW EXECUTE FUNCTION reject_project_owner_recovery_mutation();

CREATE TRIGGER project_owner_recovery_changes_append_only
    BEFORE UPDATE OR DELETE ON project_owner_recovery_changes
    FOR EACH ROW EXECUTE FUNCTION reject_project_owner_recovery_mutation();
