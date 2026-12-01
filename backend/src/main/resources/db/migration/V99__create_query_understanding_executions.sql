CREATE TABLE query_understanding_executions (
    id UUID PRIMARY KEY,
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    story_id UUID REFERENCES engineering_stories(id) ON DELETE SET NULL,
    source_id UUID REFERENCES sources(id) ON DELETE SET NULL,
    resolved_revision VARCHAR(128) NOT NULL,
    revision_source VARCHAR(80) NOT NULL,
    original_question TEXT NOT NULL,
    question_digest VARCHAR(64) NOT NULL,
    request_digest VARCHAR(64) NOT NULL,
    idempotency_key_hash VARCHAR(64),
    idempotency_scope_hash VARCHAR(64),
    correlation_id UUID NOT NULL,
    status VARCHAR(30) NOT NULL,
    result_snapshot JSONB,
    result_digest VARCHAR(64),
    failure_code VARCHAR(100),
    failure_message VARCHAR(1000),
    provider_started_at TIMESTAMP WITH TIME ZONE,
    terminal_at TIMESTAMP WITH TIME ZONE,
    deadline_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT uk_query_understanding_correlation UNIQUE (correlation_id),
    CONSTRAINT uk_query_understanding_idempotency
        UNIQUE (idempotency_key_hash, idempotency_scope_hash),
    CONSTRAINT ck_query_understanding_status
        CHECK (status IN ('RESERVED', 'PROCESSING', 'COMPLETED', 'FALLBACK', 'TIMED_OUT')),
    CONSTRAINT ck_query_understanding_terminal_result
        CHECK (
            (status = 'COMPLETED' AND result_snapshot IS NOT NULL AND result_digest IS NOT NULL)
            OR (status IN ('RESERVED', 'PROCESSING') AND result_snapshot IS NULL)
            OR (status IN ('FALLBACK', 'TIMED_OUT'))
        )
);

CREATE INDEX idx_query_understanding_project_created
    ON query_understanding_executions (project_id, created_at DESC);

CREATE INDEX idx_query_understanding_recovery
    ON query_understanding_executions (status, deadline_at);

ALTER TABLE ai_credential_bindings
    ALTER COLUMN ai_task_id DROP NOT NULL;

ALTER TABLE ai_credential_bindings
    ADD COLUMN query_understanding_execution_id UUID
        REFERENCES query_understanding_executions(id) ON DELETE CASCADE;

ALTER TABLE ai_credential_bindings
    ADD CONSTRAINT ck_ai_credential_binding_owner
        CHECK ((ai_task_id IS NOT NULL) <> (query_understanding_execution_id IS NOT NULL));

CREATE UNIQUE INDEX uk_ai_credential_binding_query_provider
    ON ai_credential_bindings (query_understanding_execution_id, provider)
    WHERE query_understanding_execution_id IS NOT NULL;
