-- Story 0327: installation-wide Story Context output allowance, as an append-only history.
-- The current value is the latest change; without any, the configured default applies.

CREATE TABLE story_context_allowance_changes (
    sequence BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    old_value INTEGER,
    new_value INTEGER NOT NULL CHECK (new_value BETWEEN 256 AND 32768),
    actor_principal_id VARCHAR(255) NOT NULL,
    actor_client_id VARCHAR(255),
    actor_kind VARCHAR(32) NOT NULL CHECK (actor_kind IN ('OPERATOR', 'CLIENT_CONFIRMED')),
    changed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);

CREATE FUNCTION refuse_story_context_allowance_mutation() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'story context allowance history is append-only';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER story_context_allowance_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON story_context_allowance_changes
    FOR EACH STATEMENT EXECUTE FUNCTION refuse_story_context_allowance_mutation();
