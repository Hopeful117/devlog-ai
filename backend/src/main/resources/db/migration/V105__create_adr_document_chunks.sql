-- Story 0269 / ADR-080 D14: deterministic ADR chunk projection.
-- Additive. Chunk text is not stored: the pinned Git blob, the byte range and
-- the chunk hash reproduce it, and ADR text is never exposed as evidence.
CREATE TABLE retrieval_document_chunks (
    id                   UUID         NOT NULL DEFAULT gen_random_uuid(),
    document_id          UUID         NOT NULL,
    project_id           UUID         NOT NULL,
    source_repository_id UUID         NOT NULL,
    source_id            UUID         NOT NULL,
    generation_id        UUID         NOT NULL,
    chunker_version      VARCHAR(50)  NOT NULL,
    ordinal              INT          NOT NULL,
    start_byte           INT          NOT NULL,
    end_byte             INT          NOT NULL,
    chunk_hash           VARCHAR(64)  NOT NULL,
    vector_space_id      VARCHAR(255) NOT NULL,
    embedding            vector(1536) NOT NULL,
    indexed_at           TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT pk_retrieval_document_chunks PRIMARY KEY (id),
    CONSTRAINT fk_retrieval_document_chunks_document
        FOREIGN KEY (document_id) REFERENCES retrieval_documents (id) ON DELETE CASCADE,
    CONSTRAINT fk_retrieval_document_chunks_repository
        FOREIGN KEY (project_id, source_repository_id)
        REFERENCES sources (project_id, id) ON DELETE CASCADE,
    CONSTRAINT uq_retrieval_document_chunks
        UNIQUE (generation_id, source_id, ordinal),
    CONSTRAINT ck_retrieval_document_chunks_range
        CHECK (ordinal >= 0 AND start_byte >= 0 AND end_byte > start_byte)
);

CREATE INDEX idx_retrieval_document_chunks_scope
    ON retrieval_document_chunks
        (project_id, source_repository_id, generation_id, vector_space_id, chunker_version);

CREATE INDEX idx_retrieval_document_chunks_reuse
    ON retrieval_document_chunks
        (project_id, source_repository_id, vector_space_id, chunker_version, chunk_hash);

CREATE INDEX idx_retrieval_document_chunks_embedding
    ON retrieval_document_chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- Coverage rows that predate this migration keep chunker_version NULL and are
-- never compatible: a new generation is required.
ALTER TABLE retrieval_adr_index_coverage
    ADD COLUMN chunker_version        VARCHAR(50),
    ADD COLUMN expected_chunks        INT NOT NULL DEFAULT 0,
    ADD COLUMN indexed_chunks         INT NOT NULL DEFAULT 0,
    ADD COLUMN planned_provider_calls INT NOT NULL DEFAULT 0,
    ADD COLUMN chunk_plan_digest      VARCHAR(64);
