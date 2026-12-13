"""Focused tests for the Story 0297 fresh-cluster cutover transition rules, rollback decision, journal and run."""

import json
from contextlib import ExitStack
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
import stat
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import fresh_cutover as cutover
import historical_migration as migration
import runtime_identity

SHA = "a" * 64
SHA_B = "b" * 64
UUID = "12345678-1234-1234-1234-123456789abc"
PROJECT = "dlrestore-f024f865af664e55"
INSTALLATION = "devlog-cda8c6278d8748ec"
NOW = 1796959697
VOLUME_IDENTITIES = dict.fromkeys(runtime_identity.VOLUMES, SHA_B)
CONTAINER_IDS = {name: format(index + 1, "064x")
                 for index, name in enumerate(sorted(migration.OPERATIONAL_SERVICES))}


def good_evidence(stage):
    return {
        "AUTHORIZED": {"operatorAuthorizationSha256": SHA, "targetInstallationId": INSTALLATION,
                       "sourceVolumeIdentity": SHA, "targetDestinationSha256": SHA_B,
                       "sourceContainersSha256": SHA, "sourceConfigurationSha256": SHA},
        "PREFLIGHT_PASSED": {"preflight": "PASS", "historicalOperationsResolved": True},
        "MAINTENANCE_LOCKED": {"maintenanceLock": "HELD", "lockOwnerPid": 4242},
        "SOURCE_FENCED": {"sourceWritersFenced": True, "writersRunning": [], "sourceStoppedAt": 1796959600,
                          "sourceVolumeIdentity": SHA, "sourceFenceSha256": SHA_B},
        "SOURCE_BACKUP_VERIFIED": {"backupSetId": UUID, "backupVerification": "VERIFIED",
                                   "backupSourceStoppedAt": 1796959600, "sourceVolumeIdentity": SHA,
                                   "sourceIntegritySha256": SHA_B},
        "TARGET_RECONSTRUCTED": {
            "backupSetId": UUID, "targetProject": PROJECT, "targetVolumeIdentity": SHA_B,
            "reconstructionReportSha256": SHA, "catalogFingerprintIdentical": True, "rowCountsIdentical": True,
            "bootstrapRoleRecreatedAsApplicationRole": False, "roleModel": "LEAST_PRIVILEGED",
            "keycloakDatabaseIsolated": True, "targetServicesStopped": True,
        },
        "TARGET_VALIDATED": {
            "targetProject": PROJECT, "flywayV108Direct": "SUCCEEDED", "reservationProtection": "PASS",
            "keycloakUserAuthentication": "PASS", "keycloakOperatorConfirmationSha256": SHA_B,
            "keycloakAuthenticationMethod": "OPERATOR_BROWSER_AND_CORE_ACCESS",
            "aiCredentialDecryptability": "PASS", "projectHistoryCheck": "PASS",
            "installationIdentity": "PRESENT_EXACT", "configurationVerified": True, "servicesHealthy": 4,
            "targetServicesStopped": True, "recoveryNetworkId": SHA_B, "targetConfigurationSha256": SHA,
            "targetFenceSha256": SHA_B,
            "projectRows": 1, "historyRows": 1,
        },
        "CUTOVER_AUTHORIZED": {"cutoverAuthorizationSha256": SHA, "boundOperationId": None,
                               "boundInstallationId": INSTALLATION, "boundSourceVolumeIdentity": SHA,
                               "boundBackupSetId": UUID, "boundTargetProject": PROJECT,
                               "boundTargetVolumeIdentity": SHA_B},
        "WRITE_BOUNDARY_INTENT": {"writeBoundary": "NEW_AUTHORITATIVE_TARGET_WRITE",
                                  "intentRecordedBeforeActivation": True},
        "TARGET_ACTIVATED": {"activatedProject": PROJECT, "servicesHealthy": 5, "sourceVolumeUnchanged": True},
        "CUTOVER_COMPLETE": {"finalVerification": "PASS", "releaseManifestSha256": SHA,
                             "volumeIdentities": VOLUME_IDENTITIES, "containerIds": CONTAINER_IDS},
    }[stage]


def fresh(observed_at=NOW, **fields):
    return dict({"observedAt": observed_at}, **fields)


SOURCE_OK = lambda: fresh(writersRunning=[], postgresRunning=False, sourceVolumeIdentity=SHA,  # noqa: E731
                          sourceFenceSha256=SHA_B)
TARGET_OK = lambda: fresh(targetServicesRunning=[], targetVolumeIdentity=SHA_B)  # noqa: E731


class ChainMixin:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def adv(self, record, stage, evidence):
        if stage == "CUTOVER_AUTHORIZED":
            evidence = dict(evidence, boundOperationId=record["operationId"])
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
                            dict(good_evidence("TARGET_VALIDATED"), servicesHealthy=5))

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
        with self.assertRaisesRegex(cutover.CutoverBlocked, "not bound to this operation"):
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

    def test_pre_fence_pointer_restore_needs_fresh_source_and_target_observations(self):
        record = self.drive("AUTHORIZED")
        decision = cutover.rollback_decision(
            record, SOURCE_OK(), fresh(targetServicesRunning=[], targetVolumeIdentity=None), NOW)
        self.assertFalse(decision["allowed"])
        self.assertIn("runtime integrity", decision["reason"])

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

    def test_journal_binding_cannot_be_rewritten_independently_of_stage_evidence(self):
        record = self.drive("TARGET_RECONSTRUCTED")
        record["binding"]["targetVolumeIdentity"] = SHA
        (self.root / cutover.JOURNAL_NAME).write_text(json.dumps(record))
        (self.root / cutover.JOURNAL_NAME).chmod(0o600)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "conflicts with its stage evidence"):
            cutover.read_journal(self.root)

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
        (self.root / cutover.JOURNAL_NAME).chmod(0o600)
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

    def bind_operation(self, operation_id):
        self.operation_id = operation_id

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
                                                  postgresRunning=False, sourceVolumeIdentity=SHA,
                                                  sourceFenceSha256=SHA_B))

    def backup_and_verify(self):
        return self._step("backup_and_verify", good_evidence("SOURCE_BACKUP_VERIFIED"))

    def reconstruct(self):
        return self._step("reconstruct", good_evidence("TARGET_RECONSTRUCTED"))

    def validate_target(self):
        return self._step("validate_target", good_evidence("TARGET_VALIDATED"))

    def close(self):
        self.calls.append("close")


class RunTest(ChainMixin, unittest.TestCase):
    def outcome(self):
        return cutover.read_journal(self.root)["outcome"]

    def expect_stop(self, actions, cause_pattern):
        with self.assertRaises(cutover.CutoverBlocked) as raised:
            cutover.run(self.root, actions, clock=lambda: NOW)
        cause = raised.exception.__cause__
        self.assertRegex(str(cause if cause is not None else raised.exception), cause_pattern)

    def test_run_stops_at_closed_target_validation_and_releases_lock(self):
        actions = FakeActions()
        cutover.run(self.root, actions, clock=lambda: NOW)
        self.assertEqual(cutover.reconcile(self.root)["state"], "READY_FOR_SEPARATE_CUTOVER")
        self.assertFalse(cutover.reconcile(self.root)["boundaryCrossed"])
        self.assertEqual(actions.calls[-2:], ["validate_target", "close"])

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
        actions = FakeActions(validate_target=RuntimeError("operator declined"))
        with self.assertRaises(cutover.CutoverBlocked):
            cutover.run(self.root, actions, clock=lambda: NOW)
        self.assertEqual(self.outcome(), "FAILED_PRE_BOUNDARY")
        stages = [entry["stage"] for entry in cutover.read_journal(self.root)["stages"]]
        self.assertNotIn("WRITE_BOUNDARY_INTENT", stages)

    def test_interruption_during_validation_leaves_no_authorization(self):
        def interrupted():
            raise KeyboardInterrupt

        actions = FakeActions(validate_target=interrupted)
        with self.assertRaises(cutover.CutoverBlocked):
            cutover.run(self.root, actions, clock=lambda: NOW)
        self.assertEqual(self.outcome(), "FAILED_PRE_BOUNDARY")
        self.assertEqual(actions.calls[-1], "close")
        self.assertFalse(cutover.reconcile(self.root)["boundaryCrossed"])

    def test_failed_run_blocks_a_new_operation(self):
        with self.assertRaises(cutover.CutoverBlocked):
            cutover.run(self.root, FakeActions(backup_and_verify=RuntimeError("boom")), clock=lambda: NOW)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "already exists"):
            cutover.run(self.root, FakeActions(), clock=lambda: NOW)


class OperatorEnvironmentTest(unittest.TestCase):
    def test_preflight_dispatch_cannot_enter_the_mutating_run(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            source = base / "source"
            source.mkdir()
            identity = base / "identity"
            identity.touch()
            with patch.object(cutover.OperatorActions, "preflight", return_value={"preflight": "PASS"}), \
                    patch.object(cutover, "run") as run:
                status = cutover.main([
                    "preflight", "--root", str(source), "--backup-output", str(base / "backup.age"),
                    "--recovery-identity", str(identity), "--target-destination", str(base / "target"),
                ])
            self.assertEqual(status, 0)
            run.assert_not_called()
            self.assertEqual(list(source.iterdir()), [])

    def test_run_requires_explicit_confirmation_before_resolving_production_paths(self):
        with self.assertRaisesRegex(cutover.CutoverBlocked, "--confirm-production-run"):
            cutover.main([
                "run", "--root", "/not-a-source", "--backup-output", "/backup",
                "--recovery-identity", "/identity", "--target-destination", "/target",
                "--operation-id", UUID,
            ])

    def test_backup_subprocess_inherits_the_held_maintenance_lock(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        backup_output = Path(temporary.name) / "backup.age"
        backup_output.write_bytes(b"verified test backup")
        backup_output.chmod(0o600)
        actions = cutover.OperatorActions(Path("/source"), backup_output=backup_output,
                                          identity=Path("/identity"), target_destination=Path("/target"))
        actions.descriptor = 73
        actions.bound.update(sourceStoppedAt=NOW, sourceVolumeIdentity=SHA, installationId=INSTALLATION)
        verified = subprocess.CompletedProcess([], 0, stdout=json.dumps(
            {"result": "VERIFIED", "backupSetId": UUID, "installationId": INSTALLATION}).encode())
        with patch.object(actions, "observe_source"), patch("subprocess.run", side_effect=[None, verified]) as run:
            evidence = actions.backup_and_verify()
        self.assertEqual(evidence["backupSetId"], UUID)
        self.assertEqual(run.call_args_list[0].kwargs["pass_fds"], (73,))
        self.assertEqual(evidence["sourceVolumeIdentity"], SHA)


class FreshHandoffTest(ChainMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.target = self.root / "isolated"
        self.target.mkdir()
        (self.root / ".project").write_text(INSTALLATION + "\n")
        (self.target / ".compose-project").write_text(PROJECT + "\n")
        (self.target / ".compose-project").chmod(0o600)
        (self.target / ".project").write_text(INSTALLATION + "\n")
        self.record = self.drive("TARGET_VALIDATED", {
            "AUTHORIZED": {"targetDestinationSha256": cutover.destination_digest(self.target)},
        })
        cutover.bind_target(self.target, self.root, self.record["operationId"], PROJECT)
        self.backup = self.root / "backup.age"
        mocks = self.enterContext(ExitStack())
        mocks.enter_context(patch.object(migration, "_fresh_cutover_module", return_value=cutover))
        mocks.enter_context(patch.object(cutover, "backup_digest", return_value=SHA_B))
        mocks.enter_context(patch.object(cutover, "observe_fence", return_value=SHA_B))
        mocks.enter_context(patch.object(cutover, "assert_target_stopped", return_value=SHA_B))
        mocks.enter_context(patch.object(cutover, "volume_identity", return_value=SHA_B))
        mocks.enter_context(patch.object(cutover, "configuration_digest", return_value=SHA))
        mocks.enter_context(patch.object(migration, "verify_recovery_network"))
        mocks.enter_context(patch.object(migration, "_verify_target_volume_ownership"))
        mocks.enter_context(patch.object(migration, "_verify_target_membership"))
        mocks.enter_context(patch.object(migration, "_inspect_network"))
        mocks.enter_context(patch.object(migration, "_host_ports_available"))
        mocks.enter_context(patch.object(migration, "_require_maintenance_compose_profile"))
        mocks.enter_context(patch.object(migration, "wait_for_target_health",
                                        return_value={"services": dict.fromkeys(
                                            migration.OPERATIONAL_SERVICES, "healthy")}))
        mocks.enter_context(patch.object(migration, "verify_operational_topology", return_value={"verified": True}))
        self.start_operational = mocks.enter_context(patch.object(migration, "_reconcile_operational_network"))
        self.fence_target = mocks.enter_context(patch.object(migration, "_fence_target_services"))
        self.restart_policy = "no"
        mocks.enter_context(patch.object(migration, "_fresh_operational_containers", side_effect=lambda _: {
            name: (identifier, self.restart_policy) for name, identifier in CONTAINER_IDS.items()
        }))

        def update_restart(*args):
            self.assertEqual(args[:3], ("update", "--restart", "unless-stopped"))
            self.assertEqual(set(args[3:]), set(CONTAINER_IDS.values()))
            self.assertEqual(cutover.read_journal(self.root)["outcome"], "SUCCEEDED")
            self.restart_policy = "unless-stopped"

        mocks.enter_context(patch.object(cutover, "docker", side_effect=update_restart))
        mocks.enter_context(patch.object(runtime_identity, "volume_inventory", return_value=VOLUME_IDENTITIES))
        (self.target / ".env").write_text("FRONTEND_PORT=18083\n")
        (self.target / ".active-release").write_text(SHA + "\n")
        self.real_sibling = cutover.sibling
        self.maintenance = self.real_sibling("maintenance")
        self.maintenance.is_fresh_release_manager = lambda _pid: True
        modules = {"maintenance": self.maintenance, "runtime_identity": runtime_identity}
        mocks.enter_context(patch.object(cutover, "sibling", side_effect=lambda name: (
            modules[name] if name in modules else self.real_sibling(name))))

    def transition(self, *, release=False, confirm=None):
        validated = self.record["stages"][-1]["evidence"]
        prefix = migration.RELEASE_PREFIX if release else migration.CUTOVER_PREFIX
        expected = (f"{prefix} operation={self.record['operationId']} target={PROJECT} backup={UUID} "
                    f"handoff={cutover.digest([self.record['binding'], validated])}")
        return migration.fresh_cutover_transition(
            self.target, self.record["operationId"], self.backup, expected if confirm is None else confirm,
            release=release,
        )

    def test_prepared_target_refuses_compose_exec_outside_the_preparer(self):
        result = subprocess.run(
            ["python3", "-I", "-B", str(Path(cutover.__file__).with_name("maintenance.py")),
             "compose-guard", str(self.target), "--compose-command", "exec"],
            capture_output=True, check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"fresh destination is closed", result.stderr)

    def test_mismatched_confirmation_and_backup_refuse_before_boundary(self):
        with self.assertRaisesRegex(migration.MigrationBlocked, "requires exact confirmation"):
            self.transition(confirm="yes")
        with patch.object(cutover, "backup_digest", return_value=SHA):
            with self.assertRaisesRegex(migration.MigrationBlocked, "handoff backup"):
                self.transition()
        self.start_operational.assert_not_called()
        self.assertFalse(cutover.reconcile(self.root)["boundaryCrossed"])

    def test_separate_release_records_boundary_before_existing_network_transition(self):
        self.assertFalse(self.transition()["frontendStarted"])
        self.start_operational.assert_not_called()

        def verify_intent(*args, **kwargs):
            self.assertTrue(cutover.reconcile(self.root)["boundaryCrossed"])
            self.assertEqual(args[:3], (self.target, PROJECT, SHA_B))
            self.assertTrue(kwargs["fresh"])
        self.start_operational.side_effect = verify_intent
        self.assertEqual(self.transition(release=True)["result"], "TARGET_RELEASED_FOR_OPERATOR_CUTOVER")
        self.assertEqual(cutover.reconcile(self.root)["state"], "SUCCEEDED")
        self.assertEqual(self.restart_policy, "unless-stopped")
        (self.root / cutover.JOURNAL_NAME).rename(self.root / "source-journal.retained")
        self.assertEqual(self.maintenance.runtime_project(self.target), PROJECT)
        self.assertIsNone(self.maintenance.read_fresh_target_record(self.target))

    def test_interrupted_publication_does_not_repeat_activation(self):
        self.transition()
        with patch.object(cutover, "publish_runtime_binding", side_effect=OSError):
            with self.assertRaises(OSError):
                self.transition(release=True)
        self.assertEqual(cutover.reconcile(self.root)["state"], "SUCCEEDED")
        self.assertEqual(self.transition(release=True)["result"], "RELEASED_RUNTIME_BINDING_PUBLISHED")
        self.start_operational.assert_called_once()

    def test_interrupted_release_fences_target_and_refuses_historical_restart(self):
        self.transition()
        self.start_operational.side_effect = KeyboardInterrupt
        self.fence_target.return_value = {"stopped": True, "restartDisabled": True}
        with self.assertRaises(KeyboardInterrupt):
            self.transition(release=True)
        self.fence_target.assert_called_once_with(PROJECT)
        record = cutover.read_journal(self.root)
        self.assertEqual(record["outcome"], "FORWARD_RECOVERY_REQUIRED")
        self.assertEqual(cutover.reconcile(self.root)["targetFence"], "STOPPED")
        self.assertFalse(cutover.rollback_decision(record, SOURCE_OK(), TARGET_OK(), NOW)["allowed"])


class OperatorAuthenticationTest(unittest.TestCase):
    def test_callback_matches_the_configured_frontend_port_only(self):
        port = cutover.validation_callback_port({"FRONTEND_PORT": "18092"})
        self.assertEqual(port, 18092)
        self.assertTrue(cutover.allowed_login_redirect("http://devlog.localhost:18092"
                                                       + cutover.CALLBACK + "?code=test", port))
        self.assertFalse(cutover.allowed_login_redirect("http://devlog.localhost:18083"
                                                        + cutover.CALLBACK + "?code=test", port))
        for value in ("18084", "80", "65536", "18092/path"):
            with self.subTest(value=value), self.assertRaises(cutover.CutoverBlocked):
                cutover.validation_callback_port({"FRONTEND_PORT": value})

    def test_temporary_loopback_relay_serves_login_but_not_admin_or_external_redirects(self):
        requests = []

        class FakeIssuer(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                if self.path.endswith("/auth"):
                    self.send_response(302)
                    self.send_header("Location", "https://outside.invalid")
                else:
                    self.send_response(200)
                self.end_headers()

            def log_message(self, *_):
                pass

        with HTTPServer(("127.0.0.1", 0), FakeIssuer) as issuer:
            worker = threading.Thread(target=issuer.serve_forever)
            worker.start()
            try:
                with cutover.keycloak_login_relay("127.0.0.1", 18092, port=0,
                                                  upstream_port=issuer.server_port) as port:
                    relay = HTTPConnection("127.0.0.1", port, timeout=5)
                    for route, status in (
                        ("/realms/devlog/.well-known/openid-configuration", 200),
                        ("/admin/realms", 404),
                        ("/resources/../admin", 404),
                        ("/realms/devlog/login-actions/required-action", 404),
                        ("/realms/devlog/protocol/openid-connect/auth", 403),
                    ):
                        with self.subTest(route=route):
                            relay.request("GET", route, headers={"Host": "devlog.localhost:18084"})
                            response = relay.getresponse()
                            self.assertEqual(response.status, status)
                            response.read()
                    relay.close()
            finally:
                issuer.shutdown()
                worker.join()
        self.assertEqual(requests, ["/realms/devlog/.well-known/openid-configuration",
                                    "/realms/devlog/protocol/openid-connect/auth"])

    def test_existing_user_must_get_access_and_denial_from_core(self):
        with patch("builtins.input", side_effect=["visible", "restricted"]), \
                patch.object(cutover, "operator_token", return_value=("ephemeral-test-token", SHA)), \
                patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"200\n404\n")) as run:
            cutover.verify_browser_access(lambda _: ["2"], "ai-test", 18092)
        self.assertNotIn("ephemeral-test-token", run.call_args.args[0])
        self.assertEqual(run.call_args.kwargs["input"], b"ephemeral-test-token")

    def test_wrong_project_permissions_do_not_pass_validation(self):
        with patch("builtins.input", side_effect=["visible", "restricted"]), \
                patch.object(cutover, "operator_token", return_value=("ephemeral-test-token", SHA)), \
                patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"200\n200\n")):
            with self.assertRaisesRegex(cutover.CutoverBlocked, "expected Core access and denial"):
                cutover.verify_browser_access(lambda _: ["2"], "ai-test", 18092)


if __name__ == "__main__":
    unittest.main()
