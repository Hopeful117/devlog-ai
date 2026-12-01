ALTER TABLE story_context_operations
    DROP CONSTRAINT ck_story_context_operation_status;

ALTER TABLE story_context_operations
    ADD CONSTRAINT ck_story_context_operation_status
        CHECK (status IN (
            'RESERVED',
            'AUXILIARY_IN_PROGRESS',
            'AUXILIARY_COMPLETED',
            'TASK_CREATED',
            'DISPATCHING',
            'SUBMITTED',
            'COMPLETED',
            'FAILED',
            'TIMED_OUT',
            'INTERRUPTED',
            'REMOTE_OUTCOME_UNKNOWN'
        ));

ALTER TABLE story_context_operations
    ADD COLUMN lease_owner_id UUID,
    ADD COLUMN lease_expires_at TIMESTAMP WITH TIME ZONE,
    ADD COLUMN fencing_token BIGINT NOT NULL DEFAULT 0,
    ADD COLUMN query_understanding_execution_id UUID
        REFERENCES query_understanding_executions(id),
    ADD COLUMN dispatch_state VARCHAR(20) NOT NULL DEFAULT 'NOT_STARTED',
    ADD COLUMN confirmed_ambiguous_operation_id UUID
        REFERENCES story_context_operations(operation_id),
    ADD COLUMN terminal_reason VARCHAR(100);

ALTER TABLE story_context_operations
    ADD CONSTRAINT ck_story_context_operation_lease_pair
        CHECK ((lease_owner_id IS NULL) = (lease_expires_at IS NULL)),
    ADD CONSTRAINT ck_story_context_operation_dispatch_state
        CHECK (dispatch_state IN ('NOT_STARTED', 'READY', 'IN_FLIGHT', 'ACCEPTED', 'UNKNOWN'));

CREATE UNIQUE INDEX uk_story_context_operation_ai_task
    ON story_context_operations (ai_task_id)
    WHERE ai_task_id IS NOT NULL;

CREATE UNIQUE INDEX uk_story_context_operation_query_execution
    ON story_context_operations (query_understanding_execution_id)
    WHERE query_understanding_execution_id IS NOT NULL;

CREATE INDEX idx_story_context_operation_lease_expiry
    ON story_context_operations (lease_expires_at)
    WHERE lease_owner_id IS NOT NULL;

ALTER TABLE query_understanding_executions
    ADD COLUMN story_context_operation_id UUID
        REFERENCES story_context_operations(operation_id),
    ADD COLUMN story_context_fencing_token BIGINT;

CREATE UNIQUE INDEX uk_query_understanding_story_context_operation
    ON query_understanding_executions (story_context_operation_id)
    WHERE story_context_operation_id IS NOT NULL;
