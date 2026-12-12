"""Focused tests for the Story 0297 fresh-cluster cutover transition rules and journal."""

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

import fresh_cutover as cutover

SHA = "a" * 64
UUID = "12345678-1234-1234-1234-123456789abc"


def evidence_for(stage):
    return {
        "AUTHORIZED": {"operatorAuthorizationSha256": SHA, "targetInstallationId": "devlog-cda8c6278d8748ec"},
        "MAINTENANCE_LOCKED": {"maintenanceLock": "HELD"},
        "SOURCE_FENCED": {"sourceStopped": True, "sourceWritersFenced": True, "sourceStoppedAt": 1796959697},
        "SOURCE_BACKUP_VERIFIED": {"backupSetId": UUID, "backupVerification": "VERIFIED"},
        "TARGET_RECONSTRUCTED": {
            "reconstructionReportSha256": SHA, "catalogFingerprintIdentical": True, "rowCountsIdentical": True,
            "bootstrapRoleRecreatedAsApplicationRole": False, "roleModel": "LEAST_PRIVILEGED",
            "keycloakDatabaseIsolated": True, "targetServicesStopped": True,
        },
        "TARGET_VALIDATED": {
            "flywayV108Direct": "SUCCEEDED", "reservationProtection": "PASS",
            "keycloakUserAuthentication": "PASS", "aiCredentialDecryptability": "PASS",
            "projectHistoryCheck": "PASS", "installationIdentity": "PRESENT_EXACT",
            "configurationVerified": True, "servicesHealthy": 5,
        },
        "WRITE_BOUNDARY_CROSSED": {"writeBoundary": "NEW_AUTHORITATIVE_TARGET_WRITE"},
        "CUTOVER_COMPLETE": {"outcome": "SUCCEEDED"},
    }[stage]


class CutoverTransitionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_through(self, stages):
        record = cutover.start(self.root, evidence_for("AUTHORIZED"))
        for stage in stages[1:]:
            record = cutover.advance(self.root, record, stage, evidence_for(stage))
        return record

    def test_full_legal_sequence_is_journaled_in_order(self):
        record = self.run_through(list(cutover.STAGES))
        self.assertEqual([entry["stage"] for entry in record["stages"]], list(cutover.STAGES))
        reloaded = cutover.read_journal(self.root)
        self.assertEqual(reloaded["operationId"], record["operationId"])

    def test_skipping_a_stage_is_refused(self):
        record = cutover.start(self.root, evidence_for("AUTHORIZED"))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "cannot follow"):
            cutover.advance(self.root, record, "SOURCE_FENCED", evidence_for("SOURCE_FENCED"))

    def test_repeating_a_stage_is_refused(self):
        record = cutover.start(self.root, evidence_for("AUTHORIZED"))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "cannot follow"):
            cutover.advance(self.root, record, "AUTHORIZED", evidence_for("AUTHORIZED"))

    def test_missing_authorization_digest_blocks_start(self):
        bad = dict(evidence_for("AUTHORIZED"))
        del bad["operatorAuthorizationSha256"]
        with self.assertRaisesRegex(cutover.CutoverBlocked, "operatorAuthorizationSha256"):
            cutover.start(self.root, bad)
        self.assertIsNone(cutover.read_journal(self.root))

    def test_source_not_fenced_blocks_fencing_stage(self):
        record = cutover.start(self.root, evidence_for("AUTHORIZED"))
        record = cutover.advance(self.root, record, "MAINTENANCE_LOCKED", evidence_for("MAINTENANCE_LOCKED"))
        bad = dict(evidence_for("SOURCE_FENCED"), sourceWritersFenced=False)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "sourceWritersFenced"):
            cutover.advance(self.root, record, "SOURCE_FENCED", bad)

    def test_failed_reconstruction_blocks_target_stage(self):
        record = self.run_through(["AUTHORIZED", "MAINTENANCE_LOCKED", "SOURCE_FENCED",
                                   "SOURCE_BACKUP_VERIFIED"])
        bad = dict(evidence_for("TARGET_RECONSTRUCTED"), bootstrapRoleRecreatedAsApplicationRole=True)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "bootstrapRoleRecreatedAsApplicationRole"):
            cutover.advance(self.root, record, "TARGET_RECONSTRUCTED", bad)

    def test_flyway_v108_must_be_directly_validated(self):
        record = self.run_through(list(cutover.STAGES[:5]))
        bad = dict(evidence_for("TARGET_VALIDATED"), flywayV108Direct="NOT_TESTED")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "flywayV108Direct"):
            cutover.advance(self.root, record, "TARGET_VALIDATED", bad)

    def test_reservation_protection_must_pass_before_validation_completes(self):
        record = self.run_through(list(cutover.STAGES[:5]))
        evidence = evidence_for("TARGET_VALIDATED")
        del evidence["reservationProtection"]
        with self.assertRaisesRegex(cutover.CutoverBlocked, "reservationProtection"):
            cutover.advance(self.root, record, "TARGET_VALIDATED", evidence)

    def test_keycloak_user_authentication_must_pass(self):
        record = self.run_through(list(cutover.STAGES[:5]))
        bad = dict(evidence_for("TARGET_VALIDATED"), keycloakUserAuthentication="NOT_TESTED")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "keycloakUserAuthentication"):
            cutover.advance(self.root, record, "TARGET_VALIDATED", bad)

    def test_services_must_all_be_healthy_before_writes(self):
        record = self.run_through(list(cutover.STAGES[:5]))
        bad = dict(evidence_for("TARGET_VALIDATED"), servicesHealthy=4)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "servicesHealthy"):
            cutover.advance(self.root, record, "TARGET_VALIDATED", bad)

    def test_write_boundary_cannot_precede_validation(self):
        record = self.run_through(list(cutover.STAGES[:5]))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "cannot follow"):
            cutover.advance(self.root, record, "WRITE_BOUNDARY_CROSSED",
                            evidence_for("WRITE_BOUNDARY_CROSSED"))


class RollbackDecisionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_journal_allows_nothing(self):
        self.assertFalse(cutover.rollback_decision(None)["allowed"])

    def test_before_fencing_rollback_is_refused(self):
        record = cutover.start(self.root, evidence_for("AUTHORIZED"))
        self.assertFalse(cutover.rollback_decision(record)["allowed"])

    def test_rollback_needs_source_integrity_and_target_fencing(self):
        record = cutover.start(self.root, evidence_for("AUTHORIZED"))
        for stage in ("MAINTENANCE_LOCKED", "SOURCE_FENCED", "SOURCE_BACKUP_VERIFIED"):
            record = cutover.advance(self.root, record, stage, evidence_for(stage))
        decision = cutover.rollback_decision(record)
        self.assertFalse(decision["allowed"])
        self.assertIn("target fencing", decision["reason"])

    def test_rollback_allowed_before_boundary_with_integrity_and_fencing(self):
        record = cutover.start(self.root, evidence_for("AUTHORIZED"))
        for stage in cutover.STAGES[1:5]:
            record = cutover.advance(self.root, record, stage, evidence_for(stage))
        self.assertTrue(cutover.rollback_decision(record)["allowed"])

    def test_no_automatic_rollback_after_write_boundary(self):
        record = cutover.start(self.root, evidence_for("AUTHORIZED"))
        for stage in cutover.STAGES[1:7]:
            record = cutover.advance(self.root, record, stage, evidence_for(stage))
        decision = cutover.rollback_decision(record)
        self.assertFalse(decision["allowed"])
        self.assertIn("no automatic pointer rollback", decision["reason"])


class JournalDurabilityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_journal_is_owner_only(self):
        cutover.start(self.root, evidence_for("AUTHORIZED"))
        mode = stat.S_IMODE(os.stat(self.root / cutover.JOURNAL_NAME).st_mode)
        self.assertEqual(mode, 0o600)

    def test_symlinked_journal_is_refused(self):
        target = self.root / "elsewhere.json"
        target.write_text("{}")
        (self.root / cutover.JOURNAL_NAME).symlink_to(target)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "symlink"):
            cutover.read_journal(self.root)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "symlink"):
            cutover.start(self.root, evidence_for("AUTHORIZED"))

    def test_second_start_is_refused_while_a_journal_exists(self):
        cutover.start(self.root, evidence_for("AUTHORIZED"))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "already exists"):
            cutover.start(self.root, evidence_for("AUTHORIZED"))

    def test_malformed_journal_is_refused(self):
        (self.root / cutover.JOURNAL_NAME).write_text(json.dumps({"no": "stages"}))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "malformed"):
            cutover.read_journal(self.root)


if __name__ == "__main__":
    unittest.main()
