-- Story 0322 / ADR-095 D4: one append-only record per project administration operation.
-- Deliberately no foreign key to projects or sources: the record survives the deletion.
-- Only counts are kept, never deleted content.

CREATE TABLE project_administration_operations (
    operation_id UUID PRIMARY KEY,
    operation VARCHAR(16) NOT NULL CHECK (operation IN
        ('FOLLOW_SOURCE', 'UNFOLLOW_SOURCE', 'ARCHIVE', 'REACTIVATE', 'DELETE')),
    project_id UUID NOT NULL,
    project_slug VARCHAR(100) NOT NULL,
    source_id UUID,
    channel VARCHAR(16) NOT NULL CHECK (channel IN ('CLIENT_CONFIRMED', 'SHELL', 'WEB')),
    principal_id VARCHAR(255) NOT NULL,
    inventory JSONB NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_project_administration_source CHECK (
        (operation IN ('FOLLOW_SOURCE', 'UNFOLLOW_SOURCE')) = (source_id IS NOT NULL))
);

-- A project is deleted at most once, whatever happens to the response.
CREATE UNIQUE INDEX uk_project_administration_deletion
    ON project_administration_operations (project_id) WHERE operation = 'DELETE';

CREATE FUNCTION reject_project_administration_mutation() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $function$
BEGIN
    RAISE EXCEPTION 'project administration records are append-only';
END;
$function$;

CREATE TRIGGER project_administration_operations_append_only
    BEFORE UPDATE OR DELETE ON project_administration_operations
    FOR EACH ROW EXECUTE FUNCTION reject_project_administration_mutation();
