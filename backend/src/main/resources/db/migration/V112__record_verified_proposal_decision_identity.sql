-- ADR-094 D4/D6 (Story 0303): a decision records the principal Core verified, never an identifier
-- chosen by the caller. Existing rows keep their content; their reviewer was never verified.
-- LEGACY is also the default, so that a Core restored to the previous version can still record.
ALTER TABLE validations ADD COLUMN channel VARCHAR(32) NOT NULL DEFAULT 'LEGACY';
ALTER TABLE validations ADD COLUMN decided_by VARCHAR(255);
ALTER TABLE validations ADD COLUMN decided_by_kind VARCHAR(16);
ALTER TABLE validations ALTER COLUMN validated_by DROP NOT NULL;

ALTER TABLE validations ADD CONSTRAINT ck_validation_decision_identity CHECK (
    (channel = 'LEGACY' AND validated_by IS NOT NULL AND decided_by IS NULL AND decided_by_kind IS NULL)
    OR (channel = 'WEB' AND validated_by IS NULL AND decided_by IS NOT NULL AND decided_by <> ''
        AND decided_by_kind IS NOT NULL AND decided_by_kind = 'HUMAN'));
