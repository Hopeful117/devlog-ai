-- Story 0268 / ADR-080 D13: Core-owned vector-space identity.
-- Additive only. Existing vectors are deliberately NOT backfilled: their
-- compatibility was never verified by Core, so they keep a NULL identity,
-- never match a semantic filter, and remain in place until an authorized
-- reindex replaces them. Nothing is deleted.
ALTER TABLE retrieval_documents
    ADD COLUMN vector_space_id VARCHAR(255);

ALTER TABLE retrieval_adr_index_coverage
    ADD COLUMN vector_space_id VARCHAR(255);

-- Enforced for new and updated rows only; legacy rows are not validated.
ALTER TABLE retrieval_documents
    ADD CONSTRAINT ck_retrieval_documents_embedding_space
        CHECK (embedding IS NULL OR vector_space_id IS NOT NULL) NOT VALID;

DROP INDEX IF EXISTS idx_retrieval_documents_adr_scope;

CREATE INDEX idx_retrieval_documents_adr_scope
    ON retrieval_documents
        (project_id, source_repository_id, source_revision, index_generation_id,
         vector_space_id, source_id)
    WHERE source_type = 'ADR_DOCUMENT'
      AND status = 'CURRENT'
      AND embedding IS NOT NULL;

CREATE INDEX idx_retrieval_documents_project_space
    ON retrieval_documents (project_id, vector_space_id)
    WHERE source_type <> 'ADR_DOCUMENT'
      AND status = 'CURRENT'
      AND embedding IS NOT NULL;
