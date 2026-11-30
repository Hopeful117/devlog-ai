DROP INDEX IF EXISTS uk_ai_task_sca_submission_digest;

CREATE INDEX idx_ai_task_sca_submission_digest
    ON ai_tasks (submission_digest)
    WHERE submission_digest IS NOT NULL
      AND task_type = 'STORY_CONTEXT_ANALYSIS';

CREATE UNIQUE INDEX uk_ai_task_non_sca_submission_digest
    ON ai_tasks (submission_digest)
    WHERE submission_digest IS NOT NULL
      AND task_type <> 'STORY_CONTEXT_ANALYSIS';
