-- ADR-094 D6 (Story 0304): a decision submitted by the configured agent after the user confirmed it in
-- the MCP client. The recorded principal is the agent; no person is named as a verified reviewer.
ALTER TABLE validations DROP CONSTRAINT ck_validation_decision_identity;
ALTER TABLE validations ADD CONSTRAINT ck_validation_decision_identity CHECK (
    (channel = 'LEGACY' AND validated_by IS NOT NULL AND decided_by IS NULL AND decided_by_kind IS NULL)
    OR (channel = 'WEB' AND validated_by IS NULL AND decided_by IS NOT NULL AND decided_by <> ''
        AND decided_by_kind IS NOT NULL AND decided_by_kind = 'HUMAN')
    OR (channel = 'CLIENT_CONFIRMED' AND validated_by IS NULL AND decided_by IS NOT NULL AND decided_by <> ''
        AND decided_by_kind IS NOT NULL AND decided_by_kind = 'AI_AGENT'));
