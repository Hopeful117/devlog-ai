CREATE TABLE embedding_quota_scopes (
    provider                    VARCHAR(50)  NOT NULL,
    scope_id                    VARCHAR(100) NOT NULL,
    state                       VARCHAR(20)  NOT NULL DEFAULT 'AVAILABLE',
    state_version               BIGINT       NOT NULL DEFAULT 0,
    automatic_probe_attempts    INT          NOT NULL DEFAULT 0,
    suspension_reason           VARCHAR(80),
    suspended_at                TIMESTAMPTZ,
    eligible_after              TIMESTAMPTZ,
    manual_resume_required      BOOLEAN      NOT NULL DEFAULT FALSE,
    manual_resume_authorized_at TIMESTAMPTZ,
    last_error_category         VARCHAR(50),
    last_provider_code          VARCHAR(100),
    last_http_status            INT,
    last_retry_after_seconds    DOUBLE PRECISION,
    updated_at                  TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT pk_embedding_quota_scopes PRIMARY KEY (provider, scope_id),
    CONSTRAINT ck_embedding_quota_scopes_state
        CHECK (state IN ('AVAILABLE', 'SUSPENDED', 'PROBING')),
    CONSTRAINT ck_embedding_quota_scopes_probe_attempts
        CHECK (automatic_probe_attempts BETWEEN 0 AND 3),
    CONSTRAINT ck_embedding_quota_scopes_retry_after
        CHECK (last_retry_after_seconds IS NULL
            OR (last_retry_after_seconds >= 0 AND last_retry_after_seconds <= 86400))
);

CREATE TABLE embedding_quota_call_leases (
    id              UUID         NOT NULL DEFAULT gen_random_uuid(),
    provider        VARCHAR(50)  NOT NULL,
    scope_id        VARCHAR(100) NOT NULL,
    admission_kind  VARCHAR(20)  NOT NULL,
    fencing_token   BIGINT       NOT NULL,
    lease_until     TIMESTAMPTZ  NOT NULL,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT pk_embedding_quota_call_leases PRIMARY KEY (id),
    CONSTRAINT fk_embedding_quota_call_leases_scope
        FOREIGN KEY (provider, scope_id)
        REFERENCES embedding_quota_scopes (provider, scope_id) ON DELETE CASCADE,
    CONSTRAINT ck_embedding_quota_call_leases_kind
        CHECK (admission_kind IN ('NORMAL', 'AUTO_PROBE', 'MANUAL_PROBE'))
);

CREATE INDEX idx_embedding_quota_call_leases_scope_expiry
    ON embedding_quota_call_leases (provider, scope_id, lease_until);

CREATE UNIQUE INDEX uq_embedding_quota_call_leases_probe
    ON embedding_quota_call_leases (provider, scope_id)
    WHERE admission_kind IN ('AUTO_PROBE', 'MANUAL_PROBE');

CREATE TABLE embedding_quota_scope_events (
    id                  UUID         NOT NULL DEFAULT gen_random_uuid(),
    provider            VARCHAR(50)  NOT NULL,
    scope_id            VARCHAR(100) NOT NULL,
    event_type          VARCHAR(40)  NOT NULL,
    previous_state      VARCHAR(20),
    new_state           VARCHAR(20)  NOT NULL,
    reason_code         VARCHAR(80)  NOT NULL,
    lease_id            UUID,
    actor_issuer        VARCHAR(500),
    actor_subject       VARCHAR(500),
    operator_reason     VARCHAR(500),
    error_category      VARCHAR(50),
    provider_code       VARCHAR(100),
    http_status         INT,
    retry_after_seconds DOUBLE PRECISION,
    occurred_at         TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT pk_embedding_quota_scope_events PRIMARY KEY (id),
    CONSTRAINT fk_embedding_quota_scope_events_scope
        FOREIGN KEY (provider, scope_id)
        REFERENCES embedding_quota_scopes (provider, scope_id) ON DELETE CASCADE,
    CONSTRAINT ck_embedding_quota_scope_events_previous_state
        CHECK (previous_state IS NULL
            OR previous_state IN ('AVAILABLE', 'SUSPENDED', 'PROBING')),
    CONSTRAINT ck_embedding_quota_scope_events_new_state
        CHECK (new_state IN ('AVAILABLE', 'SUSPENDED', 'PROBING')),
    CONSTRAINT ck_embedding_quota_scope_events_retry_after
        CHECK (retry_after_seconds IS NULL
            OR (retry_after_seconds >= 0 AND retry_after_seconds <= 86400))
);

CREATE INDEX idx_embedding_quota_scope_events_history
    ON embedding_quota_scope_events (provider, scope_id, occurred_at DESC);
