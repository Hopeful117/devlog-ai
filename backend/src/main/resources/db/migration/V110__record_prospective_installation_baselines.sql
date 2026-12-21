-- One-time prospective baseline establishment. V107-V109 semantics remain unchanged.

CREATE TABLE exceptional_installation_recovery_authorizations (
    authorization_id UUID PRIMARY KEY,
    operation_id UUID NOT NULL UNIQUE,
    installation_id TEXT NOT NULL,
    issuer TEXT NOT NULL,
    human_subject VARCHAR(255) NOT NULL,
    purpose VARCHAR(48) NOT NULL CHECK (purpose = 'ESTABLISH_PROSPECTIVE_BASELINE'),
    operations_manifest_sha256 CHAR(64) NOT NULL
        CHECK (operations_manifest_sha256 ~ '^[0-9a-f]{64}$'),
    candidate_manifest_sha256 CHAR(64) NOT NULL
        CHECK (candidate_manifest_sha256 ~ '^[0-9a-f]{64}$'),
    release_manifest_sha256 CHAR(64) NOT NULL
        CHECK (release_manifest_sha256 ~ '^[0-9a-f]{64}$'),
    configuration_schema_version VARCHAR(64) NOT NULL,
    configuration_observation_sha256 CHAR(64) NOT NULL
        CHECK (configuration_observation_sha256 ~ '^[0-9a-f]{64}$'),
    runtime_observation_sha256 CHAR(64) NOT NULL
        CHECK (runtime_observation_sha256 ~ '^[0-9a-f]{64}$'),
    state_observation_sha256 CHAR(64) NOT NULL
        CHECK (state_observation_sha256 ~ '^[0-9a-f]{64}$'),
    protection_reference UUID NOT NULL,
    protection_sha256 CHAR(64) NOT NULL CHECK (protection_sha256 ~ '^[0-9a-f]{64}$'),
    protection_evidence_sha256 CHAR(64) NOT NULL
        CHECK (protection_evidence_sha256 ~ '^[0-9a-f]{64}$'),
    final_plan_sha256 CHAR(64) NOT NULL UNIQUE CHECK (final_plan_sha256 ~ '^[0-9a-f]{64}$'),
    confirmation_sha256 CHAR(64) NOT NULL CHECK (confirmation_sha256 ~ '^[0-9a-f]{64}$'),
    capability_sha256 CHAR(64) NOT NULL UNIQUE CHECK (capability_sha256 ~ '^[0-9a-f]{64}$'),
    state VARCHAR(16) NOT NULL CHECK (state IN ('ISSUED', 'REVOKED', 'CONSUMED')),
    issued_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
    CHECK (expires_at > issued_at),
    CHECK ((state = 'CONSUMED') = (consumed_at IS NOT NULL))
);

CREATE FUNCTION guard_exceptional_installation_authorization_transition() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, public AS $function$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'exceptional installation authorization history is append-only';
    END IF;
    IF OLD.state <> 'ISSUED' OR NEW.state NOT IN ('REVOKED', 'CONSUMED')
       OR (NEW.state = 'REVOKED' AND NEW.consumed_at IS NOT NULL)
       OR (NEW.state = 'CONSUMED' AND NEW.consumed_at IS NULL)
       OR (to_jsonb(NEW) - 'state' - 'consumed_at')
          IS DISTINCT FROM (to_jsonb(OLD) - 'state' - 'consumed_at') THEN
        RAISE EXCEPTION 'invalid exceptional installation authorization transition';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE TRIGGER exceptional_installation_authorization_transition
    BEFORE UPDATE OR DELETE ON exceptional_installation_recovery_authorizations
    FOR EACH ROW EXECUTE FUNCTION guard_exceptional_installation_authorization_transition();

CREATE TABLE exceptional_installation_recovery_events (
    event_id UUID PRIMARY KEY,
    authorization_id UUID NOT NULL
        REFERENCES exceptional_installation_recovery_authorizations(authorization_id),
    event_type VARCHAR(16) NOT NULL CHECK (event_type IN ('ISSUED', 'REVOKED', 'CONSUMED')),
    actor_subject VARCHAR(255) NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER exceptional_installation_recovery_events_append_only
    BEFORE UPDATE OR DELETE ON exceptional_installation_recovery_events
    FOR EACH ROW EXECUTE FUNCTION reject_project_owner_recovery_mutation();

CREATE TABLE prospective_installation_baselines (
    baseline_id UUID PRIMARY KEY,
    installation_id TEXT NOT NULL UNIQUE,
    installation_scope VARCHAR(16) NOT NULL CHECK (installation_scope = 'PERSONAL'),
    issuer TEXT NOT NULL,
    establishing_human_subject VARCHAR(255) NOT NULL,
    operation_id UUID NOT NULL UNIQUE,
    authorization_id UUID NOT NULL UNIQUE
        REFERENCES exceptional_installation_recovery_authorizations(authorization_id),
    purpose VARCHAR(48) NOT NULL CHECK (purpose = 'ESTABLISH_PROSPECTIVE_BASELINE'),
    operations_manifest_sha256 CHAR(64) NOT NULL
        CHECK (operations_manifest_sha256 ~ '^[0-9a-f]{64}$'),
    candidate_manifest_sha256 CHAR(64) NOT NULL
        CHECK (candidate_manifest_sha256 ~ '^[0-9a-f]{64}$'),
    release_manifest_sha256 CHAR(64) NOT NULL
        CHECK (release_manifest_sha256 ~ '^[0-9a-f]{64}$'),
    configuration_schema_version VARCHAR(64) NOT NULL,
    configuration_observation_sha256 CHAR(64) NOT NULL
        CHECK (configuration_observation_sha256 ~ '^[0-9a-f]{64}$'),
    configuration_observation JSONB NOT NULL,
    runtime_observation_sha256 CHAR(64) NOT NULL
        CHECK (runtime_observation_sha256 ~ '^[0-9a-f]{64}$'),
    state_observation_sha256 CHAR(64) NOT NULL
        CHECK (state_observation_sha256 ~ '^[0-9a-f]{64}$'),
    protection_reference UUID NOT NULL,
    protection_sha256 CHAR(64) NOT NULL CHECK (protection_sha256 ~ '^[0-9a-f]{64}$'),
    protection_evidence_sha256 CHAR(64) NOT NULL
        CHECK (protection_evidence_sha256 ~ '^[0-9a-f]{64}$'),
    final_plan_sha256 CHAR(64) NOT NULL UNIQUE CHECK (final_plan_sha256 ~ '^[0-9a-f]{64}$'),
    confirmation_sha256 CHAR(64) NOT NULL CHECK (confirmation_sha256 ~ '^[0-9a-f]{64}$'),
    historical_limitations JSONB NOT NULL,
    established_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (jsonb_typeof(configuration_observation) = 'object'),
    CHECK (jsonb_typeof(historical_limitations) = 'array')
);

CREATE TRIGGER prospective_installation_baselines_append_only
    BEFORE UPDATE OR DELETE ON prospective_installation_baselines
    FOR EACH ROW EXECUTE FUNCTION reject_project_owner_recovery_mutation();

-- Authenticated Operations succession records evolve prospective continuity
-- without rewriting the original baseline or turning it into an authorization.
CREATE TABLE prospective_installation_successor_receipts (
    receipt_id UUID PRIMARY KEY,
    baseline_id UUID NOT NULL REFERENCES prospective_installation_baselines(baseline_id),
    installation_id TEXT NOT NULL,
    predecessor_operations_manifest_sha256 CHAR(64) NOT NULL
        CHECK (predecessor_operations_manifest_sha256 ~ '^[0-9a-f]{64}$'),
    successor_operations_manifest_sha256 CHAR(64) NOT NULL
        CHECK (successor_operations_manifest_sha256 ~ '^[0-9a-f]{64}$'),
    candidate_manifest_sha256 CHAR(64) NOT NULL
        CHECK (candidate_manifest_sha256 ~ '^[0-9a-f]{64}$'),
    release_manifest_sha256 CHAR(64) NOT NULL
        CHECK (release_manifest_sha256 ~ '^[0-9a-f]{64}$'),
    configuration_schema_version VARCHAR(64) NOT NULL,
    configuration_observation_sha256 CHAR(64) NOT NULL
        CHECK (configuration_observation_sha256 ~ '^[0-9a-f]{64}$'),
    configuration_observation JSONB NOT NULL
        CHECK (jsonb_typeof(configuration_observation) = 'object'),
    runtime_observation_sha256 CHAR(64) NOT NULL
        CHECK (runtime_observation_sha256 ~ '^[0-9a-f]{64}$'),
    state_observation_sha256 CHAR(64) NOT NULL
        CHECK (state_observation_sha256 ~ '^[0-9a-f]{64}$'),
    transition_evidence_sha256 CHAR(64) NOT NULL
        CHECK (transition_evidence_sha256 ~ '^[0-9a-f]{64}$'),
    application_transition_sha256 CHAR(64)
        CHECK (application_transition_sha256 IS NULL OR application_transition_sha256 ~ '^[0-9a-f]{64}$'),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (baseline_id, successor_operations_manifest_sha256),
    UNIQUE (baseline_id, transition_evidence_sha256)
);

CREATE TRIGGER prospective_installation_successor_receipts_append_only
    BEFORE UPDATE OR DELETE ON prospective_installation_successor_receipts
    FOR EACH ROW EXECUTE FUNCTION reject_project_owner_recovery_mutation();
