-- ADR retrieval documents are repository-scoped. Existing ADR rows are
-- deliberately left unattributed and will not be eligible for semantic
-- retrieval until an authorized repository-revision inventory rebuilds them.
ALTER TABLE sources
    ADD CONSTRAINT uq_sources_project_id_id UNIQUE (project_id, id);

ALTER TABLE retrieval_documents
    ADD COLUMN source_repository_id UUID,
    ADD COLUMN index_generation_id UUID;

ALTER TABLE retrieval_documents
    DROP CONSTRAINT uq_retrieval_documents_source;

ALTER TABLE retrieval_documents
    ADD CONSTRAINT uq_retrieval_documents_source
        UNIQUE NULLS NOT DISTINCT
        (project_id, source_repository_id, source_type, source_id);

ALTER TABLE retrieval_documents
    ADD CONSTRAINT fk_retrieval_documents_repository
        FOREIGN KEY (project_id, source_repository_id)
        REFERENCES sources (project_id, id) ON DELETE CASCADE;

CREATE INDEX idx_retrieval_documents_adr_scope
    ON retrieval_documents
        (project_id, source_repository_id, source_revision, index_generation_id,
         embedding_model, source_id)
    WHERE source_type = 'ADR_DOCUMENT'
      AND status = 'CURRENT'
      AND embedding IS NOT NULL;

ALTER TABLE retrieval_indexing_queue
    ADD COLUMN source_repository_id UUID,
    ADD COLUMN target_revision VARCHAR(64),
    ADD COLUMN generation_id UUID,
    ADD COLUMN source_path VARCHAR(1024),
    ADD COLUMN content_hash VARCHAR(64),
    ADD COLUMN claimed_at TIMESTAMPTZ;

ALTER TABLE retrieval_indexing_queue
    ADD CONSTRAINT fk_retrieval_indexing_queue_repository
        FOREIGN KEY (project_id, source_repository_id)
        REFERENCES sources (project_id, id) ON DELETE CASCADE;

CREATE INDEX idx_retrieval_indexing_queue_generation
    ON retrieval_indexing_queue (generation_id, status, queued_at)
    WHERE generation_id IS NOT NULL;

CREATE UNIQUE INDEX uq_retrieval_indexing_queue_generation_document
    ON retrieval_indexing_queue
        (generation_id, project_id, source_type, source_id)
    WHERE generation_id IS NOT NULL;

-- This is latest-state coverage, not historical revision retention. A
-- successful repository sync replaces this row with a new generation.
CREATE TABLE retrieval_adr_index_coverage (
    project_id UUID NOT NULL,
    source_repository_id UUID NOT NULL,
    generation_id UUID NOT NULL,
    target_revision VARCHAR(64) NOT NULL,
    embedding_model VARCHAR(100) NOT NULL,
    status VARCHAR(20) NOT NULL,
    inventory_digest VARCHAR(64),
    expected_documents INT NOT NULL DEFAULT 0,
    indexed_documents INT NOT NULL DEFAULT 0,
    failed_documents INT NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    last_error TEXT,

    CONSTRAINT pk_retrieval_adr_index_coverage
        PRIMARY KEY (project_id, source_repository_id),
    CONSTRAINT fk_retrieval_adr_index_coverage_repository
        FOREIGN KEY (project_id, source_repository_id)
        REFERENCES sources (project_id, id) ON DELETE CASCADE,
    CONSTRAINT ck_retrieval_adr_index_coverage_status
        CHECK (status IN ('PENDING', 'IN_PROGRESS', 'COMPLETE', 'INCOMPLETE'))
);

CREATE INDEX idx_retrieval_adr_index_coverage_lookup
    ON retrieval_adr_index_coverage
        (project_id, source_repository_id, target_revision, embedding_model, status);
