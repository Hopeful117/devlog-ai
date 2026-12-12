"""Focused tests for the Story 0297 fresh-cluster cutover transition rules, rollback decision, journal and run."""

import json
import os
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import fresh_cutover as cutover

SHA = "a" * 64
SHA_B = "b" * 64
UUID = "12345678-1234-1234-1234-123456789abc"
PROJECT = "dlrestore-f024f865af664e55"
INSTALLATION = "devlog-cda8c6278d8748ec"
NOW = 1796959697


def good_evidence(stage):
    return {
        "AUTHORIZED": {"operatorAuthorizationSha256": SHA, "targetInstallationId": INSTALLATION},
        "PREFLIGHT_PASSED": {"preflight": "PASS", "historicalOperationsResolved": True},
        "MAINTENANCE_LOCKED": {"maintenanceLock": "HELD", "lockOwnerPid": 4242},
        "SOURCE_FENCED": {"sourceWritersFenced": True, "writersRunning": [], "sourceStoppedAt": 1796959600,
                          "sourceVolumeIdentity": SHA},
        "SOURCE_BACKUP_VERIFIED": {"backupSetId": UUID, "backupVerification": "VERIFIED",
                                   "backupSourceStoppedAt": 1796959600, "sourceVolumeIdentity": SHA},
        "TARGET_RECONSTRUCTED": {
            "backupSetId": UUID, "targetProject": PROJECT, "targetVolumeIdentity": SHA_B,
            "reconstructionReportSha256": SHA, "catalogFingerprintIdentical": True, "rowCountsIdentical": True,
            "bootstrapRoleRecreatedAsApplicationRole": False, "roleModel": "LEAST_PRIVILEGED",
            "keycloakDatabaseIsolated": True, "targetServicesStopped": True,
        },
        "TARGET_VALIDATED": {
            "targetProject": PROJECT, "flywayV108Direct": "SUCCEEDED", "reservationProtection": "PASS",
            "keycloakUserAuthentication": "PASS", "keycloakOperatorConfirmationSha256": SHA_B,
            "aiCredentialDecryptability": "PASS", "projectHistoryCheck": "PASS",
            "installationIdentity": "PRESENT_EXACT", "configurationVerified": True, "servicesHealthy": 5,
        },
        "CUTOVER_AUTHORIZED": {"cutoverAuthorizationSha256": SHA, "boundBackupSetId": UUID,
                               "boundTargetProject": PROJECT},
        "WRITE_BOUNDARY_INTENT": {"writeBoundary": "NEW_AUTHORITATIVE_TARGET_WRITE",
                                  "intentRecordedBeforeActivation": True},
        "TARGET_ACTIVATED": {"activatedProject": PROJECT, "servicesHealthy": 5, "sourceVolumeUnchanged": True},
        "CUTOVER_COMPLETE": {"finalVerification": "PASS"},
    }[stage]


def fresh(observed_at=NOW, **fields):
    return dict({"observedAt": observed_at}, **fields)


SOURCE_OK = lambda: fresh(writersRunning=[], postgresRunning=False, sourceVolumeIdentity=SHA)  # noqa: E731
TARGET_OK = lambda: fresh(targetServicesRunning=[], targetVolumeIdentity=SHA_B)  # noqa: E731


class ChainMixin:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def adv(self, record, stage, evidence):
        return cutover.advance(self.root, record, stage, dict(evidence, operationId=record["operationId"]))

    def tearDown(self):
        self.tmp.cleanup()

    def drive(self, upto, overrides=None):
        """Journal the legal sequence up to and including stage `upto`."""
        overrides = overrides or {}
        record = cutover.start(self.root, dict(good_evidence("AUTHORIZED"), **overrides.get("AUTHORIZED", {})))
        for stage in cutover.STAGES[1:cutover.STAGES.index(upto) + 1]:
            evidence = dict(good_evidence(stage), **overrides.get(stage, {}))
            record = self.adv(record, stage, evidence)
        return record


class TransitionTest(ChainMixin, unittest.TestCase):
    def test_full_legal_sequence_is_journaled_in_order(self):
        record = self.drive(cutover.STAGES[-1])
        self.assertEqual([entry["stage"] for entry in record["stages"]], list(cutover.STAGES))
        self.assertEqual(cutover.read_journal(self.root)["operationId"], record["operationId"])

    def test_skipping_a_stage_is_refused(self):
        record = cutover.start(self.root, good_evidence("AUTHORIZED"))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "cannot follow"):
            self.adv(record, "SOURCE_FENCED", good_evidence("SOURCE_FENCED"))

    def test_repeating_a_stage_is_refused(self):
        record = cutover.start(self.root, good_evidence("AUTHORIZED"))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "cannot follow"):
            self.adv(record, "AUTHORIZED", good_evidence("AUTHORIZED"))

    def test_missing_authorization_digest_blocks_start(self):
        bad = dict(good_evidence("AUTHORIZED"))
        del bad["operatorAuthorizationSha256"]
        with self.assertRaisesRegex(cutover.CutoverBlocked, "operatorAuthorizationSha256"):
            cutover.start(self.root, bad)
        self.assertIsNone(cutover.read_journal(self.root))

    def test_evidence_must_be_bound_to_this_operation(self):
        record = cutover.start(self.root, good_evidence("AUTHORIZED"))
        evidence = dict(good_evidence("PREFLIGHT_PASSED"), operationId="99999999-9999-9999-9999-999999999999")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "not bound to this operation"):
            cutover.advance(self.root, record, "PREFLIGHT_PASSED", evidence)

    def test_source_not_fenced_blocks_fencing_stage(self):
        record = self.drive("MAINTENANCE_LOCKED")
        bad = dict(good_evidence("SOURCE_FENCED"), writersRunning=["core"])
        with self.assertRaisesRegex(cutover.CutoverBlocked, "writersRunning"):
            self.adv(record, "SOURCE_FENCED", bad)

    def test_flyway_v108_must_be_directly_validated(self):
        record = self.drive("TARGET_RECONSTRUCTED")
        bad = dict(good_evidence("TARGET_VALIDATED"), flywayV108Direct="NOT_RUN")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "flywayV108Direct"):
            self.adv(record, "TARGET_VALIDATED", bad)

    def test_unvalidated_checks_block_target_validation(self):
        for field in ("reservationProtection", "keycloakUserAuthentication", "aiCredentialDecryptability",
                      "projectHistoryCheck", "installationIdentity"):
            with self.subTest(field=field):
                self.tmp.cleanup()
                self.tmp = tempfile.TemporaryDirectory()
                self.root = Path(self.tmp.name)
                record = self.drive("TARGET_RECONSTRUCTED")
                evidence = dict(good_evidence("TARGET_VALIDATED"), **{field: "NOT_RUN"})
                with self.assertRaisesRegex(cutover.CutoverBlocked, field):
                    self.adv(record, "TARGET_VALIDATED", evidence)

    def test_services_must_all_be_healthy_before_writes(self):
        record = self.drive("TARGET_RECONSTRUCTED")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "servicesHealthy"):
            self.adv(record, "TARGET_VALIDATED",
                            dict(good_evidence("TARGET_VALIDATED"), servicesHealthy=4))

    def test_reconstruction_must_use_the_bound_backup(self):
        record = self.drive("SOURCE_BACKUP_VERIFIED")
        other = "87654321-4321-4321-4321-cba987654321"
        with self.assertRaisesRegex(cutover.CutoverBlocked, "bound backup set"):
            self.adv(record, "TARGET_RECONSTRUCTED",
                            dict(good_evidence("TARGET_RECONSTRUCTED"), backupSetId=other))

    def test_backup_must_be_bound_to_the_fenced_source_volume(self):
        record = self.drive("SOURCE_FENCED")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "differs from the fenced source"):
            self.adv(record, "SOURCE_BACKUP_VERIFIED",
                     dict(good_evidence("SOURCE_BACKUP_VERIFIED"), sourceVolumeIdentity=SHA_B))

    def test_validation_must_target_the_bound_project(self):
        record = self.drive("TARGET_RECONSTRUCTED")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "different project"):
            self.adv(record, "TARGET_VALIDATED",
                            dict(good_evidence("TARGET_VALIDATED"), targetProject="dlrestore-0000000000000000"))

    def test_cutover_authorization_must_bind_backup_and_target(self):
        record = self.drive("TARGET_VALIDATED")
        other = "87654321-4321-4321-4321-cba987654321"
        with self.assertRaisesRegex(cutover.CutoverBlocked, "not bound to this backup and target"):
            self.adv(record, "CUTOVER_AUTHORIZED",
                            dict(good_evidence("CUTOVER_AUTHORIZED"), boundBackupSetId=other))

    def test_write_boundary_cannot_precede_validation(self):
        record = self.drive("TARGET_VALIDATED")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "cannot follow"):
            self.adv(record, "WRITE_BOUNDARY_INTENT",
                            good_evidence("WRITE_BOUNDARY_INTENT"))


class RollbackDecisionTest(ChainMixin, unittest.TestCase):
    def test_no_journal_allows_nothing(self):
        self.assertFalse(cutover.rollback_decision(None, SOURCE_OK(), TARGET_OK(), NOW)["allowed"])

    def test_before_fencing_rollback_lacks_integrity_evidence(self):
        record = self.drive("AUTHORIZED")
        decision = cutover.rollback_decision(record, SOURCE_OK(), TARGET_OK(), NOW)
        self.assertFalse(decision["allowed"])
        self.assertIn("source volume identity", decision["reason"])

    def test_stale_source_observation_is_refused(self):
        record = self.drive("SOURCE_FENCED")
        stale = fresh(observed_at=NOW - 3600, writersRunning=[], postgresRunning=False, sourceVolumeIdentity=SHA)
        decision = cutover.rollback_decision(record, stale, TARGET_OK(), NOW)
        self.assertFalse(decision["allowed"])
        self.assertIn("no fresh live observation", decision["reason"])

    def test_journal_flags_alone_do_not_prove_source_integrity(self):
        record = self.drive("SOURCE_BACKUP_VERIFIED")
        self.assertFalse(cutover.rollback_decision(record, None, TARGET_OK(), NOW)["allowed"])

    def test_running_source_writers_refuse_rollback(self):
        record = self.drive("SOURCE_FENCED")
        running = fresh(writersRunning=["core"], postgresRunning=False, sourceVolumeIdentity=SHA)
        decision = cutover.rollback_decision(record, running, TARGET_OK(), NOW)
        self.assertFalse(decision["allowed"])
        self.assertIn("writers", decision["reason"])

    def test_source_volume_change_refuses_rollback(self):
        record = self.drive("SOURCE_FENCED")
        changed = fresh(writersRunning=[], postgresRunning=False, sourceVolumeIdentity=SHA_B)
        decision = cutover.rollback_decision(record, changed, TARGET_OK(), NOW)
        self.assertFalse(decision["allowed"])
        self.assertIn("volume identity changed", decision["reason"])

    def test_running_target_services_refuse_rollback(self):
        record = self.drive("TARGET_RECONSTRUCTED")
        running = fresh(targetServicesRunning=["core"], targetVolumeIdentity=SHA_B)
        decision = cutover.rollback_decision(record, SOURCE_OK(), running, NOW)
        self.assertFalse(decision["allowed"])
        self.assertIn("target services", decision["reason"])

    def test_target_volume_mismatch_refuses_rollback(self):
        record = self.drive("TARGET_RECONSTRUCTED")
        other = fresh(targetServicesRunning=[], targetVolumeIdentity=SHA)
        self.assertFalse(cutover.rollback_decision(record, SOURCE_OK(), other, NOW)["allowed"])

    def test_rollback_allowed_before_boundary_with_fresh_integrity_and_fencing(self):
        record = self.drive("TARGET_RECONSTRUCTED")
        self.assertTrue(cutover.rollback_decision(record, SOURCE_OK(), TARGET_OK(), NOW)["allowed"])

    def test_no_automatic_rollback_after_write_boundary(self):
        record = self.drive("WRITE_BOUNDARY_INTENT")
        decision = cutover.rollback_decision(record, SOURCE_OK(), TARGET_OK(), NOW)
        self.assertFalse(decision["allowed"])
        self.assertIn("no automatic pointer rollback", decision["reason"])


class ConflictingJournalTest(ChainMixin, unittest.TestCase):
    def test_second_start_is_refused_while_a_journal_exists(self):
        cutover.start(self.root, good_evidence("AUTHORIZED"))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "already exists"):
            cutover.start(self.root, good_evidence("AUTHORIZED"))

    def test_stale_in_memory_record_cannot_overwrite_newer_state(self):
        record = cutover.start(self.root, good_evidence("AUTHORIZED"))
        stale = json.loads(json.dumps(record))
        self.adv(record, "PREFLIGHT_PASSED", good_evidence("PREFLIGHT_PASSED"))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "stale in-memory"):
            self.adv(stale, "PREFLIGHT_PASSED", good_evidence("PREFLIGHT_PASSED"))
        self.assertEqual(len(cutover.read_journal(self.root)["stages"]), 2)

    def test_journal_replaced_by_another_operation_blocks_advance(self):
        record = cutover.start(self.root, good_evidence("AUTHORIZED"))
        (self.root / cutover.JOURNAL_NAME).unlink()
        cutover.start(self.root, good_evidence("AUTHORIZED"))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "changed or disappeared"):
            self.adv(record, "PREFLIGHT_PASSED", good_evidence("PREFLIGHT_PASSED"))

    def test_reordered_stages_in_journal_are_refused(self):
        record = self.drive("PREFLIGHT_PASSED")
        record["stages"].reverse()
        (self.root / cutover.JOURNAL_NAME).write_text(json.dumps(record))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "out of order"):
            cutover.read_journal(self.root)

    def test_revision_mismatch_is_refused(self):
        record = self.drive("PREFLIGHT_PASSED")
        record["revision"] = 7
        (self.root / cutover.JOURNAL_NAME).write_text(json.dumps(record))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "revision does not match"):
            cutover.read_journal(self.root)

    def test_success_without_final_stage_is_refused(self):
        record = self.drive("PREFLIGHT_PASSED")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "final verification"):
            cutover.terminate(self.root, record, "SUCCEEDED")

    def test_pre_boundary_failure_cannot_be_recorded_after_boundary(self):
        record = self.drive("WRITE_BOUNDARY_INTENT")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "forward recovery"):
            cutover.terminate(self.root, record, "FAILED_PRE_BOUNDARY")

    def test_interrupted_activation_is_discoverable_and_blocks_new_operations(self):
        self.drive("WRITE_BOUNDARY_INTENT")
        summary = cutover.reconcile(self.root)
        self.assertEqual(summary["state"], "INTERRUPTED_AFTER_BOUNDARY_ACTIVATION_UNKNOWN")
        self.assertTrue(summary["blocksNewOperation"])
        with self.assertRaisesRegex(cutover.CutoverBlocked, "already exists"):
            cutover.start(self.root, good_evidence("AUTHORIZED"))

    def test_reconcile_is_read_only(self):
        self.drive("SOURCE_FENCED")
        before = (self.root / cutover.JOURNAL_NAME).read_bytes()
        cutover.reconcile(self.root)
        self.assertEqual((self.root / cutover.JOURNAL_NAME).read_bytes(), before)

    def test_journal_is_owner_only(self):
        cutover.start(self.root, good_evidence("AUTHORIZED"))
        self.assertEqual(stat.S_IMODE(os.stat(self.root / cutover.JOURNAL_NAME).st_mode), 0o600)

    def test_symlinked_journal_is_refused(self):
        target = self.root / "elsewhere.json"
        target.write_text("{}")
        (self.root / cutover.JOURNAL_NAME).symlink_to(target)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "symlink"):
            cutover.read_journal(self.root)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "symlink"):
            cutover.start(self.root, good_evidence("AUTHORIZED"))

    def test_malformed_journal_is_refused(self):
        (self.root / cutover.JOURNAL_NAME).write_text(json.dumps({"no": "stages"}))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "unsupported or missing"):
            cutover.read_journal(self.root)


class FakeActions:
    """Stand-in actions that return good evidence unless a step is overridden to fail or return bad values."""

    def __init__(self, clock=NOW, **overrides):
        self.clock = clock
        self.overrides = overrides
        self.calls = []

    def _step(self, name, default):
        self.calls.append(name)
        override = self.overrides.get(name)
        if isinstance(override, Exception):
            raise override
        if callable(override):
            return override()
        return dict(default, **(override or {}))

    def authorization(self):
        return self._step("authorization", good_evidence("AUTHORIZED"))

    def preflight(self):
        return self._step("preflight", good_evidence("PREFLIGHT_PASSED"))

    def acquire_lock(self):
        return self._step("acquire_lock", good_evidence("MAINTENANCE_LOCKED"))

    def own_pid(self):
        return 4242

    def fence_writers(self):
        return self._step("fence_writers", good_evidence("SOURCE_FENCED"))

    def observe_source(self):
        return self._step("observe_source", fresh(observed_at=self.clock, writersRunning=[],
                                                  postgresRunning=False, sourceVolumeIdentity=SHA))

    def backup_and_verify(self):
        return self._step("backup_and_verify", good_evidence("SOURCE_BACKUP_VERIFIED"))

    def reconstruct(self):
        return self._step("reconstruct", good_evidence("TARGET_RECONSTRUCTED"))

    def validate_target(self):
        return self._step("validate_target", good_evidence("TARGET_VALIDATED"))

    def cutover_authorization(self):
        return self._step("cutover_authorization", good_evidence("CUTOVER_AUTHORIZED"))

    def activate(self):
        return self._step("activate", good_evidence("TARGET_ACTIVATED"))

    def final_verify(self):
        return self._step("final_verify", good_evidence("CUTOVER_COMPLETE"))


class RunTest(ChainMixin, unittest.TestCase):
    def outcome(self):
        return cutover.read_journal(self.root)["outcome"]

    def expect_stop(self, actions, cause_pattern):
        with self.assertRaises(cutover.CutoverBlocked) as raised:
            cutover.run(self.root, actions, clock=lambda: NOW)
        self.assertRegex(str(raised.exception.__cause__), cause_pattern)

    def test_full_run_succeeds_and_journals_every_stage(self):
        cutover.run(self.root, FakeActions(), clock=lambda: NOW)
        self.assertEqual(self.outcome(), "SUCCEEDED")
        self.assertEqual(len(cutover.read_journal(self.root)["stages"]), len(cutover.STAGES))

    def test_source_writer_fencing_failure_stops_before_backup(self):
        actions = FakeActions(clock=NOW, observe_source=fresh(observed_at=NOW, writersRunning=["core"],
                                                              sourceVolumeIdentity=SHA))
        self.expect_stop(actions, "not fenced")
        self.assertEqual(self.outcome(), "FAILED_PRE_BOUNDARY")
        self.assertNotIn("backup_and_verify", actions.calls)

    def test_stale_fence_observation_stops_run(self):
        actions = FakeActions(clock=NOW, observe_source=fresh(observed_at=NOW - 3600, writersRunning=[],
                                                              sourceVolumeIdentity=SHA))
        with self.assertRaises(cutover.CutoverBlocked):
            cutover.run(self.root, actions, clock=lambda: NOW)
        self.assertEqual(self.outcome(), "FAILED_PRE_BOUNDARY")

    def test_running_source_postgres_stops_run(self):
        actions = FakeActions(clock=NOW, observe_source=fresh(observed_at=NOW, writersRunning=[],
                                                              postgresRunning=True, sourceVolumeIdentity=SHA))
        self.expect_stop(actions, "not fenced")
        self.assertNotIn("backup_and_verify", actions.calls)

    def test_backup_failure_is_pre_boundary_and_not_journaled(self):
        actions = FakeActions(backup_and_verify=RuntimeError("verification failed"))
        with self.assertRaises(cutover.CutoverBlocked):
            cutover.run(self.root, actions, clock=lambda: NOW)
        self.assertEqual(self.outcome(), "FAILED_PRE_BOUNDARY")
        stages = [entry["stage"] for entry in cutover.read_journal(self.root)["stages"]]
        self.assertNotIn("SOURCE_BACKUP_VERIFIED", stages)
        self.assertNotIn("WRITE_BOUNDARY_INTENT", stages)

    def test_target_validation_failure_is_pre_boundary_and_blocks_activation(self):
        bad = {"keycloakUserAuthentication": "NOT_RUN"}
        actions = FakeActions(validate_target=bad)
        with self.assertRaises(cutover.CutoverBlocked):
            cutover.run(self.root, actions, clock=lambda: NOW)
        self.assertEqual(self.outcome(), "FAILED_PRE_BOUNDARY")
        self.assertNotIn("activate", actions.calls)

    def test_failure_before_boundary_is_not_forward_recovery(self):
        actions = FakeActions(cutover_authorization=RuntimeError("operator declined"))
        with self.assertRaises(cutover.CutoverBlocked):
            cutover.run(self.root, actions, clock=lambda: NOW)
        self.assertEqual(self.outcome(), "FAILED_PRE_BOUNDARY")
        stages = [entry["stage"] for entry in cutover.read_journal(self.root)["stages"]]
        self.assertNotIn("WRITE_BOUNDARY_INTENT", stages)

    def test_failure_immediately_after_boundary_requires_forward_recovery(self):
        actions = FakeActions(activate=RuntimeError("activation unverified"))
        with self.assertRaises(cutover.CutoverBlocked):
            cutover.run(self.root, actions, clock=lambda: NOW)
        self.assertEqual(self.outcome(), "FORWARD_RECOVERY_REQUIRED")
        record = cutover.read_journal(self.root)
        self.assertTrue(cutover.reconcile(self.root)["boundaryCrossed"])
        decision = cutover.rollback_decision(record, SOURCE_OK(), TARGET_OK(), NOW)
        self.assertFalse(decision["allowed"])

    def test_activation_that_refuses_blocks_success(self):
        """The shipped OperatorActions.activate refuses: a run must end in forward recovery, never SUCCEEDED."""
        actions = FakeActions()
        actions.activate = lambda: (_ for _ in ()).throw(cutover.CutoverBlocked("activation not validated"))
        with self.assertRaises(cutover.CutoverBlocked):
            cutover.run(self.root, actions, clock=lambda: NOW)
        self.assertEqual(self.outcome(), "FORWARD_RECOVERY_REQUIRED")

    def test_failed_run_blocks_a_new_operation(self):
        with self.assertRaises(cutover.CutoverBlocked):
            cutover.run(self.root, FakeActions(backup_and_verify=RuntimeError("boom")), clock=lambda: NOW)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "already exists"):
            cutover.run(self.root, FakeActions(), clock=lambda: NOW)


class OperatorEnvironmentTest(unittest.TestCase):
    def test_operator_env_requires_explicit_compose_project(self):
        actions = cutover.OperatorActions(Path("/nonexistent"), authorization_sha256=SHA,
                                          keycloak_confirmation_sha256=SHA_B,
                                          cutover_authorization_sha256=SHA, backup_output=Path("/nonexistent/b"),
                                          identity=Path("/nonexistent/i"), target_destination=Path("/nonexistent/t"))
        saved = os.environ.pop("DEVLOG_COMPOSE_PROJECT", None)
        try:
            with self.assertRaisesRegex(cutover.CutoverBlocked, "DEVLOG_COMPOSE_PROJECT"):
                actions._env()
        finally:
            if saved is not None:
                os.environ["DEVLOG_COMPOSE_PROJECT"] = saved

    def test_activation_refuses_without_side_effects(self):
        actions = cutover.OperatorActions(Path("/nonexistent"), authorization_sha256=SHA,
                                          keycloak_confirmation_sha256=SHA_B,
                                          cutover_authorization_sha256=SHA, backup_output=Path("/nonexistent/b"),
                                          identity=Path("/nonexistent/i"), target_destination=Path("/nonexistent/t"))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "not validated"):
            actions.activate()

    def test_backup_subprocess_inherits_the_held_maintenance_lock(self):
        actions = cutover.OperatorActions(Path("/source"), authorization_sha256=SHA,
                                          keycloak_confirmation_sha256=SHA_B,
                                          cutover_authorization_sha256=SHA, backup_output=Path("/backup.age"),
                                          identity=Path("/identity"), target_destination=Path("/target"))
        actions.descriptor = 73
        actions.bound.update(sourceStoppedAt=NOW, sourceVolumeIdentity=SHA)
        verified = subprocess.CompletedProcess([], 0, stdout=json.dumps(
            {"result": "VERIFIED", "backupSetId": UUID}).encode())
        with patch.dict(os.environ, {"DEVLOG_COMPOSE_PROJECT": "source-project"}), \
                patch("subprocess.run", side_effect=[None, verified]) as run:
            evidence = actions.backup_and_verify()
        self.assertEqual(evidence["backupSetId"], UUID)
        self.assertEqual(run.call_args_list[0].kwargs["pass_fds"], (73,))
        self.assertEqual(evidence["sourceVolumeIdentity"], SHA)


if __name__ == "__main__":
    unittest.main()
