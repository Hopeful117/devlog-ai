CREATE TABLE story_context_operations (
    operation_id UUID PRIMARY KEY,
    idempotency_key_hash VARCHAR(64),
    idempotency_scope_hash VARCHAR(64),
    submission_digest VARCHAR(64),
    status VARCHAR(24) NOT NULL,
    ai_task_id UUID REFERENCES ai_tasks(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT ck_story_context_operation_status
        CHECK (status IN ('RESERVED', 'TASK_CREATED', 'SUBMITTED', 'FAILED', 'TIMED_OUT')),
    CONSTRAINT ck_story_context_operation_key_pair
        CHECK ((idempotency_key_hash IS NULL) = (idempotency_scope_hash IS NULL))
);

CREATE UNIQUE INDEX uk_story_context_operation_idempotency
    ON story_context_operations (idempotency_key_hash, idempotency_scope_hash)
    WHERE idempotency_key_hash IS NOT NULL;

CREATE INDEX idx_story_context_operation_ai_task
    ON story_context_operations (ai_task_id)
    WHERE ai_task_id IS NOT NULL;

INSERT INTO story_context_operations (
    operation_id, idempotency_key_hash, idempotency_scope_hash,
    submission_digest, status, ai_task_id, created_at, updated_at
)
SELECT gen_random_uuid(), idempotency_key_hash, idempotency_scope_hash,
       submission_digest, 'SUBMITTED', id, created_at, COALESCE(submitted_at, created_at)
FROM ai_tasks
WHERE task_type = 'STORY_CONTEXT_ANALYSIS'
  AND idempotency_key_hash IS NOT NULL
  AND idempotency_scope_hash IS NOT NULL
ON CONFLICT (idempotency_key_hash, idempotency_scope_hash)
    WHERE idempotency_key_hash IS NOT NULL
DO NOTHING;
