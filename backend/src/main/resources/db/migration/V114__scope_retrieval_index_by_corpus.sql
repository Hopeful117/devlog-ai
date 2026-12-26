-- Story 0312 / ADR-080 D16, D17, D18: index generations scoped by document corpus.
-- The previous usable generation stays ACTIVE while a CANDIDATE is built.
CREATE TABLE retrieval_corpus_generations (
    generation_id          UUID         NOT NULL,
    project_id             UUID         NOT NULL,
    source_repository_id   UUID         NOT NULL,
    corpus                 VARCHAR(30)  NOT NULL,
    role                   VARCHAR(20)  NOT NULL,
    status                 VARCHAR(20)  NOT NULL,
    target_revision        VARCHAR(64)  NOT NULL,
    -- SHA-256 of the ordered eligible paths and Git object ids; NULL until computed.
    corpus_digest          VARCHAR(64),
    embedding_model        VARCHAR(100) NOT NULL,
    vector_space_id        VARCHAR(255),
    chunker_version        VARCHAR(50),
    inventory_digest       VARCHAR(64),
    chunk_plan_digest      VARCHAR(64),
    expected_documents     INT          NOT NULL DEFAULT 0,
    indexed_documents      INT          NOT NULL DEFAULT 0,
    failed_documents       INT          NOT NULL DEFAULT 0,
    expected_chunks        INT          NOT NULL DEFAULT 0,
    indexed_chunks         INT          NOT NULL DEFAULT 0,
    planned_provider_calls INT          NOT NULL DEFAULT 0,
    started_at             TIMESTAMPTZ  NOT NULL DEFAULT now(),
    completed_at           TIMESTAMPTZ,
    last_error             TEXT,

    CONSTRAINT pk_retrieval_corpus_generations PRIMARY KEY (generation_id),
    CONSTRAINT fk_retrieval_corpus_generations_repository
        FOREIGN KEY (project_id, source_repository_id)
        REFERENCES sources (project_id, id) ON DELETE CASCADE,
    CONSTRAINT ck_retrieval_corpus_generations_corpus
        CHECK (corpus IN ('ADR', 'ENGINEERING_STORY')),
    CONSTRAINT ck_retrieval_corpus_generations_role
        CHECK (role IN ('ACTIVE', 'CANDIDATE', 'SUPERSEDED')),
    CONSTRAINT ck_retrieval_corpus_generations_status
        CHECK (status IN ('PENDING', 'IN_PROGRESS', 'COMPLETE', 'INCOMPLETE')),
    CONSTRAINT ck_retrieval_corpus_generations_active_complete
        CHECK (role <> 'ACTIVE' OR status = 'COMPLETE')
);

CREATE UNIQUE INDEX uq_retrieval_corpus_generations_active
    ON retrieval_corpus_generations (project_id, source_repository_id, corpus)
    WHERE role = 'ACTIVE';

CREATE UNIQUE INDEX uq_retrieval_corpus_generations_candidate
    ON retrieval_corpus_generations (project_id, source_repository_id, corpus)
    WHERE role = 'CANDIDATE';

-- Only a COMPLETE coverage row becomes searchable; every other row keeps its status.
-- retrieval_adr_index_coverage is kept, unused, until a later cleanup.
INSERT INTO retrieval_corpus_generations
    (generation_id, project_id, source_repository_id, corpus, role, status, target_revision,
     embedding_model, vector_space_id, chunker_version, inventory_digest, chunk_plan_digest,
     expected_documents, indexed_documents, failed_documents, expected_chunks, indexed_chunks,
     planned_provider_calls, started_at, completed_at, last_error)
SELECT generation_id, project_id, source_repository_id, 'ADR',
       CASE WHEN status = 'COMPLETE' THEN 'ACTIVE' ELSE 'CANDIDATE' END,
       status, target_revision,
       embedding_model, vector_space_id, chunker_version, inventory_digest, chunk_plan_digest,
       expected_documents, indexed_documents, failed_documents, expected_chunks, indexed_chunks,
       planned_provider_calls, started_at, completed_at, last_error
  FROM retrieval_adr_index_coverage;

-- Every existing chunk was produced by the ADR chunker. The default is dropped so that
-- each writer must name its corpus.
ALTER TABLE retrieval_document_chunks
    ADD COLUMN corpus VARCHAR(30) NOT NULL DEFAULT 'ADR',
    ADD CONSTRAINT ck_retrieval_document_chunks_corpus
        CHECK (corpus IN ('ADR', 'ENGINEERING_STORY'));

ALTER TABLE retrieval_document_chunks
    ALTER COLUMN corpus DROP DEFAULT;

-- Two generations may hold their own row for one document. Rows without a generation
-- (project-wide channel) keep the same uniqueness, because NULLs are not distinct.
ALTER TABLE retrieval_documents
    DROP CONSTRAINT uq_retrieval_documents_source;

ALTER TABLE retrieval_documents
    ADD CONSTRAINT uq_retrieval_documents_source
        UNIQUE NULLS NOT DISTINCT
        (project_id, source_repository_id, index_generation_id, source_type, source_id);
