-- ADR-093 D5 / D3 (Option B): forward migration for application-transition persistence.
-- V110 is kept exactly as originally published. Receipts recorded before this migration carry NULL
-- transition fields; they are never reinterpreted as having verified transition content.
ALTER TABLE prospective_installation_successor_receipts
    ADD COLUMN application_transition_sha256 CHAR(64)
        CHECK (application_transition_sha256 IS NULL OR application_transition_sha256 ~ '^[0-9a-f]{64}$'),
    ADD COLUMN application_transition_content TEXT
        CHECK (application_transition_content IS NULL OR char_length(application_transition_content) <= 16384),
    ADD CONSTRAINT prospective_successor_transition_pair_ck
        CHECK ((application_transition_sha256 IS NULL) = (application_transition_content IS NULL));
