-- Story 0329: ADR and Story roots per repository source. NULL means never configured: the default root applies.
ALTER TABLE sources
    ADD COLUMN adr_root VARCHAR(255),
    ADD COLUMN story_root VARCHAR(255);

-- The root an index generation was built for. NULL for the rows built before, all on the default root.
ALTER TABLE retrieval_corpus_generations
    ADD COLUMN document_root VARCHAR(255);

ALTER TABLE project_administration_operations
    DROP CONSTRAINT project_administration_operations_operation_check,
    DROP CONSTRAINT ck_project_administration_source;

ALTER TABLE project_administration_operations
    ALTER COLUMN operation TYPE VARCHAR(32),
    ADD CONSTRAINT project_administration_operations_operation_check CHECK (operation IN
        ('CREATE', 'FOLLOW_SOURCE', 'UNFOLLOW_SOURCE', 'SET_DOCUMENT_ROOTS', 'ARCHIVE', 'REACTIVATE', 'DELETE',
         'OPEN_TO_AGENT', 'CLOSE_TO_AGENT')),
    ADD CONSTRAINT ck_project_administration_source CHECK (
        (operation IN ('CREATE', 'FOLLOW_SOURCE', 'UNFOLLOW_SOURCE', 'SET_DOCUMENT_ROOTS')) = (source_id IS NOT NULL));
