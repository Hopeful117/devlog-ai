-- V109 is a forward extension of V108. Existing receipts and semantics are preserved.

CREATE TABLE personal_installation_operator_enrollments (
    operation_id UUID PRIMARY KEY,
    installation_id TEXT NOT NULL,
    issuer TEXT NOT NULL,
    operator_subject VARCHAR(255) NOT NULL,
    enrollment_mode VARCHAR(32) NOT NULL CHECK (
        enrollment_mode IN ('LEGACY_EXCEPTIONAL', 'FRESH_BOOTSTRAP', 'REPLACEMENT')),
    state VARCHAR(16) NOT NULL CHECK (state IN ('ACTIVE', 'REVOKED')),
    approved_by_subject VARCHAR(255) NOT NULL,
    enrolled_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    revoked_at TIMESTAMPTZ,
    CHECK ((state = 'ACTIVE' AND revoked_at IS NULL)
        OR (state = 'REVOKED' AND revoked_at IS NOT NULL))
);

CREATE UNIQUE INDEX uq_personal_operator_one_active_per_installation
    ON personal_installation_operator_enrollments (installation_id)
    WHERE state = 'ACTIVE';

CREATE FUNCTION guard_personal_operator_enrollment_mutation() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, public AS $function$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'personal installation operator enrollment is append-only';
    END IF;
    IF OLD.state <> 'ACTIVE' OR NEW.state <> 'REVOKED'
       OR NEW.revoked_at IS NULL
       OR (to_jsonb(NEW) - 'state' - 'revoked_at')
          IS DISTINCT FROM (to_jsonb(OLD) - 'state' - 'revoked_at') THEN
        RAISE EXCEPTION 'only active-to-revoked operator enrollment transition is allowed';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE TRIGGER personal_operator_enrollment_transition
    BEFORE UPDATE OR DELETE ON personal_installation_operator_enrollments
    FOR EACH ROW EXECUTE FUNCTION guard_personal_operator_enrollment_mutation();

CREATE TABLE personal_installation_operator_events (
    event_id UUID PRIMARY KEY,
    operation_id UUID NOT NULL REFERENCES personal_installation_operator_enrollments(operation_id),
    event_type VARCHAR(16) NOT NULL CHECK (event_type IN ('ENROLLED', 'REVOKED')),
    actor_subject VARCHAR(255) NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER personal_operator_events_append_only
    BEFORE UPDATE OR DELETE ON personal_installation_operator_events
    FOR EACH ROW EXECUTE FUNCTION reject_project_owner_recovery_mutation();

CREATE TABLE ownership_recovery_authorizations (
    authorization_id UUID PRIMARY KEY,
    operation_id UUID NOT NULL UNIQUE,
    installation_id TEXT NOT NULL,
    issuer TEXT NOT NULL,
    project_id UUID NOT NULL,
    beneficiary_subject VARCHAR(255) NOT NULL,
    approver_subject VARCHAR(255) NOT NULL,
    operator_enrollment_operation_id UUID NOT NULL
        REFERENCES personal_installation_operator_enrollments(operation_id),
    grant_kind VARCHAR(32) NOT NULL DEFAULT 'ADDITIVE_RECOVERY'
        CHECK (grant_kind = 'ADDITIVE_RECOVERY'),
    protection_reference UUID NOT NULL,
    protection_evidence_sha256 CHAR(64) NOT NULL
        CHECK (protection_evidence_sha256 ~ '^[0-9a-f]{64}$'),
    plan_sha256 CHAR(64) NOT NULL CHECK (plan_sha256 ~ '^[0-9a-f]{64}$'),
    capability_sha256 CHAR(64) NOT NULL UNIQUE CHECK (capability_sha256 ~ '^[0-9a-f]{64}$'),
    state VARCHAR(16) NOT NULL CHECK (state IN ('ISSUED', 'REVOKED', 'CONSUMED')),
    issued_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
    CHECK (expires_at > issued_at),
    CHECK ((state = 'CONSUMED') = (consumed_at IS NOT NULL))
);

CREATE INDEX ix_ownership_recovery_authorization_plan
    ON ownership_recovery_authorizations (plan_sha256, issued_at DESC);

CREATE FUNCTION guard_ownership_recovery_authorization_transition() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, public AS $function$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'ownership recovery authorization history is append-only';
    END IF;
    IF OLD.state <> 'ISSUED' OR NEW.state NOT IN ('REVOKED', 'CONSUMED')
       OR (NEW.state = 'REVOKED' AND NEW.consumed_at IS NOT NULL)
       OR (NEW.state = 'CONSUMED' AND NEW.consumed_at IS NULL)
       OR (to_jsonb(NEW) - 'state' - 'consumed_at')
          IS DISTINCT FROM (to_jsonb(OLD) - 'state' - 'consumed_at') THEN
        RAISE EXCEPTION 'invalid ownership recovery authorization transition';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE TRIGGER ownership_recovery_authorization_transition
    BEFORE UPDATE OR DELETE ON ownership_recovery_authorizations
    FOR EACH ROW EXECUTE FUNCTION guard_ownership_recovery_authorization_transition();

CREATE TABLE ownership_recovery_authorization_events (
    event_id UUID PRIMARY KEY,
    authorization_id UUID NOT NULL REFERENCES ownership_recovery_authorizations(authorization_id),
    event_type VARCHAR(16) NOT NULL CHECK (event_type IN ('ISSUED', 'REVOKED', 'CONSUMED')),
    actor_subject VARCHAR(255) NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER ownership_recovery_authorization_events_append_only
    BEFORE UPDATE OR DELETE ON ownership_recovery_authorization_events
    FOR EACH ROW EXECUTE FUNCTION reject_project_owner_recovery_mutation();

-- Extend the V108 receipt with explicit provenance for the new grant kind.
ALTER TABLE project_ownership_grants
    ALTER COLUMN grant_kind TYPE VARCHAR(32),
    ALTER COLUMN actor_kind TYPE VARCHAR(32);

ALTER TABLE project_ownership_grants
    ADD COLUMN installation_id TEXT,
    ADD COLUMN issuer TEXT,
    ADD COLUMN approver_principal_id VARCHAR(255),
    ADD COLUMN authorization_id UUID UNIQUE
        REFERENCES ownership_recovery_authorizations(authorization_id);

ALTER TABLE project_ownership_grants
    DROP CONSTRAINT project_ownership_grants_grant_kind_check,
    DROP CONSTRAINT project_ownership_grants_actor_kind_check,
    DROP CONSTRAINT ck_project_ownership_grant_plan,
    DROP CONSTRAINT ck_project_ownership_grant_actor;

ALTER TABLE project_ownership_grants
    ADD CONSTRAINT project_ownership_grants_grant_kind_check
        CHECK (grant_kind IN ('CREATION', 'ASSIGNMENT', 'ADDITIVE_RECOVERY')),
    ADD CONSTRAINT project_ownership_grants_actor_kind_check
        CHECK (actor_kind IN ('HUMAN_CREATOR', 'OPERATOR', 'PERSONAL_OPERATOR')),
    ADD CONSTRAINT ck_project_ownership_grant_plan
        CHECK ((grant_kind = 'CREATION' AND plan_sha256 IS NULL)
            OR (grant_kind IN ('ASSIGNMENT', 'ADDITIVE_RECOVERY') AND plan_sha256 IS NOT NULL)),
    ADD CONSTRAINT ck_project_ownership_grant_actor
        CHECK (
            (grant_kind = 'CREATION' AND actor_kind = 'HUMAN_CREATOR'
                AND installation_id IS NULL AND issuer IS NULL
                AND approver_principal_id IS NULL AND authorization_id IS NULL)
            OR (grant_kind = 'ASSIGNMENT' AND actor_kind = 'OPERATOR'
                AND installation_id IS NULL AND issuer IS NULL
                AND approver_principal_id IS NULL AND authorization_id IS NULL)
            OR (grant_kind = 'ADDITIVE_RECOVERY' AND actor_kind = 'PERSONAL_OPERATOR'
                AND installation_id IS NOT NULL AND issuer IS NOT NULL
                AND approver_principal_id IS NOT NULL AND authorization_id IS NOT NULL)
        );

ALTER TABLE project_ownership_grant_changes
    ADD CONSTRAINT ck_project_ownership_additive_insert_only
    CHECK (action <> 'PROMOTED' OR previous_role IS NOT NULL);

CREATE FUNCTION enforce_additive_ownership_change_semantics() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, public AS $function$
DECLARE
    kind TEXT;
BEGIN
    SELECT grant_kind INTO kind
      FROM public.project_ownership_grants
     WHERE operation_id = NEW.operation_id;
    IF kind = 'ADDITIVE_RECOVERY'
       AND (NEW.action <> 'INSERTED' OR NEW.previous_role IS NOT NULL) THEN
        RAISE EXCEPTION 'additive recovery must insert a new owner membership';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE TRIGGER additive_ownership_change_semantics
    BEFORE INSERT ON project_ownership_grant_changes
    FOR EACH ROW EXECUTE FUNCTION enforce_additive_ownership_change_semantics();
