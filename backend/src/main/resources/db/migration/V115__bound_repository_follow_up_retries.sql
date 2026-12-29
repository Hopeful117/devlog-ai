-- Story 0319 / ADR-062 D8 to D12: failure cause and due time of the steps that follow a repository.
-- Older rows keep NULL: they are shown as INTERNAL, and an old failed index is never retried by itself.
ALTER TABLE repository_sync_jobs
    ADD COLUMN failure_code    VARCHAR(40),
    ADD COLUMN next_attempt_at TIMESTAMPTZ;

ALTER TABLE retrieval_corpus_generations
    ADD COLUMN failure_code    VARCHAR(40),
    ADD COLUMN attempt         INT,
    ADD COLUMN next_attempt_at TIMESTAMPTZ,
    ADD COLUMN failing_since   TIMESTAMPTZ;

-- A separate table: the first observation of a source can fail before any freshness row exists.
CREATE TABLE repository_observation_failures (
    source_id     UUID        NOT NULL,
    failure_code  VARCHAR(40) NOT NULL,
    attempts      INT         NOT NULL,
    failing_since TIMESTAMPTZ NOT NULL,
    last_failed_at TIMESTAMPTZ NOT NULL,

    CONSTRAINT pk_repository_observation_failures PRIMARY KEY (source_id),
    CONSTRAINT fk_repository_observation_failures_source
        FOREIGN KEY (source_id) REFERENCES sources (id) ON DELETE CASCADE
);
