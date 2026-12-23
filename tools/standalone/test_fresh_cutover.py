"""Focused tests for the Story 0297 fresh-cluster cutover transition rules, rollback decision, journal and run."""

import hashlib
import json
import base64
from contextlib import ExitStack
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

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


class ProtectedOwnerTest(ChainMixin, unittest.TestCase):
    def test_fenced_v109_recovery_requires_matching_journal_and_retained_transition(self):
        with patch.object(cutover, "transition_deployment") as retained:
            with self.assertRaisesRegex(cutover.CutoverBlocked, "matching preparation"):
                cutover.require_recovery_release(self.root, cutover.V109_RELEASE)
            retained.assert_not_called()
            self.drive("SOURCE_FENCED", {"AUTHORIZED": {"v109Release": cutover.V109_RELEASE}})
            retained.side_effect = cutover.CutoverBlocked("missing receipt")
            with self.assertRaisesRegex(cutover.CutoverBlocked, "missing receipt"):
                cutover.require_recovery_release(self.root, cutover.V109_RELEASE)
            retained.side_effect = None
            retained.return_value = ({"operationsManifestSha256": SHA}, Mock(), {}, {})
            selected = cutover.require_recovery_release(self.root, cutover.V109_RELEASE)
            self.assertEqual(selected["operationsManifestSha256"], SHA)
            retained.return_value[1].database_fingerprint.assert_not_called()

    def test_pre_fence_observation_requires_same_installation_journal_and_receipt(self):
        deploy = cutover.sibling("deploy")
        (self.root / ".project").write_text(INSTALLATION + "\n")
        (self.root / deploy.maintenance.LOCK_NAME).touch(mode=0o600)
        record = self.drive("MAINTENANCE_LOCKED")
        cutover.terminate(self.root, record, "FAILED_PRE_BOUNDARY")
        cutover.history_directory(self.root, create=True)
        path = cutover.pre_fence_receipt_path(self.root, record)
        with self.assertRaises(deploy.DeploymentBlocked):
            deploy.database_fingerprint(self.root)
        proof = {
            "version": 1, "operationId": record["operationId"], "result": "SOURCE_NEVER_FENCED",
            "configurationSha256": SHA, "failedJournalSha256": hashlib.sha256(
                (self.root / cutover.JOURNAL_NAME).read_bytes()).hexdigest(),
            "sourceObservation": {"volumeIdentities": dict.fromkeys(runtime_identity.VOLUMES, SHA),
                                  "observedAt": NOW, "runningIdentitySha256": SHA, "backupPathSha256": SHA_B},
        }
        cutover.write_new_evidence(path, json.dumps(proof).encode())
        self.assertTrue(cutover.source_failure_resolved(self.root, record))
        self.assertTrue(cutover.is_pre_fence_failure(record))
        not_failed = dict(record, outcome="RUNNING")
        self.assertFalse(cutover.is_pre_fence_failure(not_failed))
        past_maintenance = dict(record, stages=record["stages"][:-1])
        self.assertFalse(cutover.is_pre_fence_failure(past_maintenance))
        for field, value in (("operationId", UUID), ("failedJournalSha256", SHA_B),
                              ("result", "SOURCE_FENCED")):
            path.write_text(json.dumps({**proof, field: value}))
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "does not match"):
                deploy.database_fingerprint(self.root)
        path.write_text(json.dumps(proof))
        (self.root / ".project").write_text("devlog-aaaaaaaaaaaaaaaa\n")
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "original source"):
            deploy.database_fingerprint(self.root)

    def test_exact_v109_image_history_and_legacy_v108_are_distinct(self):
        image = {"108": 11, "109": -1425619701}
        history = [dict(version=v, checksum=c, type="SQL", success=True) for v, c in image.items()]
        cutover.validate_applied_release(migration, history, image, cutover.V109_RELEASE, True)
        cutover.validate_applied_release(migration, history[:1], {"108": 11}, SHA, False)
        for observed, inventory, release, development in (
                (history, image, SHA, True),
                (history, image, cutover.V109_RELEASE, False),
                (history, dict(image, **{"110": 2}), cutover.V109_RELEASE, True),
                (history[:1], image, cutover.V109_RELEASE, True),
                (history, {"108": 11, "109": 7}, cutover.V109_RELEASE, True)):
            with self.subTest(release=release, inventory=inventory), self.assertRaises(
                    (migration.MigrationBlocked, cutover.CutoverBlocked)):
                cutover.validate_applied_release(migration, observed, inventory, release, development)

    def test_v109_handoff_cannot_be_satisfied_by_v108_or_missing_fingerprint(self):
        record = self.drive("TARGET_RECONSTRUCTED", {"AUTHORIZED": {"v109Release": cutover.V109_RELEASE}})
        evidence = good_evidence("TARGET_VALIDATED")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "flywayV109Direct"):
            self.adv(record, "TARGET_VALIDATED", evidence)
        evidence["flywayV109Direct"] = evidence.pop("flywayV108Direct")
        for fingerprint in ("UNKNOWN", SHA):
            with self.assertRaisesRegex(cutover.CutoverBlocked, "migrationFingerprint"):
                self.adv(record, "TARGET_VALIDATED", dict(evidence, migrationFingerprint=fingerprint))
        record = self.adv(record, "TARGET_VALIDATED", dict(
            evidence, migrationFingerprint=cutover.V109_FINGERPRINT))
        self.assertEqual(cutover.read_journal(self.root), record)
        self.assertNotIn("flywayV108Direct", record["stages"][-1]["evidence"])
        record["binding"]["v109Release"] = SHA
        with self.assertRaises(cutover.CutoverBlocked):
            cutover._validate_record(record)

    def test_released_personal_bootstrap_binds_active_release_and_verified_volumes(self):
        binding = {
            "releaseManifestSha256": SHA,
            "project": PROJECT,
            "volumeIdentities": VOLUME_IDENTITIES,
        }
        (self.root / ".active-release").write_text(SHA, encoding="ascii")
        maintenance = Mock()
        maintenance.released_runtime.return_value = binding
        maintenance.read_record.return_value = None
        with patch.object(cutover, "sibling", return_value=maintenance):
            self.assertEqual(cutover._personal_owner_released_source(self.root), (binding, SHA))
            maintenance.released_runtime.assert_called_once_with(self.root, verify_volumes=True)
            (self.root / ".active-release").write_text(SHA_B, encoding="ascii")
            with self.assertRaisesRegex(cutover.CutoverBlocked, "selection differs"):
                cutover._personal_owner_released_source(self.root)

    def test_completed_update_proves_the_active_release_of_a_released_runtime(self):
        """The binding keeps naming the release of the cutover, so after an update only the record can match."""
        binding = {"releaseManifestSha256": SHA, "project": PROJECT, "volumeIdentities": VOLUME_IDENTITIES}
        maintenance = Mock()
        maintenance.released_runtime.return_value = binding

        def source(active, target, outcome="SUCCEEDED"):
            (self.root / ".active-release").write_text(active, encoding="ascii")
            maintenance.read_record.return_value = {"outcome": outcome, "target": {"manifestSha256": target}}
            return cutover._personal_owner_released_source(self.root)

        with patch.object(cutover, "sibling", return_value=maintenance):
            self.assertEqual(source(SHA_B, SHA_B), (binding, SHA_B))
            # A record that names another release refuses, even when the selector still matches the binding.
            for active, target in ((SHA_B, SHA), (SHA, SHA_B)):
                with self.subTest(active=active), self.assertRaisesRegex(cutover.CutoverBlocked, "selection differs"):
                    source(active, target)
            for outcome in ("IN_PROGRESS", "INTERRUPTED", "UNKNOWN", "FAILED_PRE_MIGRATION"):
                for active in (SHA, SHA_B):
                    with self.subTest(outcome=outcome, active=active), \
                            self.assertRaisesRegex(cutover.CutoverBlocked, "not a verified success"):
                        source(active, SHA_B, outcome)
            maintenance.released_runtime.return_value = None
            with self.assertRaisesRegex(cutover.CutoverBlocked, "verified released runtime"):
                source(SHA_B, SHA_B)

    def test_enrollment_observes_the_released_compose_project(self):
        agent = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        args = cutover.Namespace(mode="enroll", root=str(self.root), subject=UUID, operation_id=UUID,
                                 recovery_operation_id=None,
                                 enrollment_mode="FRESH_BOOTSTRAP", backup_output=self.root / "backup",
                                 recovery_identity=self.root / "identity")
        module = Mock()
        module.canonical_root.return_value = self.root
        module.assert_available = Mock()
        module.assert_restore_inventory = Mock()
        module.owner_manager_mode.return_value = "additive-enroll"
        module.acquire.side_effect = lambda _: os.open(self.root, os.O_RDONLY)
        module.installation_identity.return_value = INSTALLATION
        module.runtime_project.return_value = PROJECT
        module.env_values.return_value = {"KEYCLOAK_MCP_AGENT_PRINCIPAL_ID": agent}
        module.verify_file.return_value = {"installationId": INSTALLATION}
        healthy = [{"State": {"Status": "running", "Health": {"Status": "healthy"}}}] * 5
        module._target_service_rows.side_effect = lambda project: healthy if project == PROJECT else []
        # As in the product: containers are found only under the project that runs them.
        module.verify_container_identity.side_effect = lambda installation, _issuer, compose_project=None: (
            {"postgres": "db", "core": "core"} if (installation, compose_project) == (INSTALLATION, PROJECT)
            else self.fail("containers were looked up under the wrong project"))
        with patch.object(cutover, "sibling", return_value=module), \
                patch.object(cutover, "verify_installed_guard"), \
                patch.object(cutover, "read_journal", return_value=None), \
                patch.object(cutover, "_personal_owner_released_source", return_value=({}, SHA)), \
                patch.object(cutover, "docker", return_value=b"1"), \
                patch.object(cutover, "_personal_operator_enrollments",
                             side_effect=[{}, {UUID: "ACTIVE"}]), \
                patch.object(cutover, "backup_digest", return_value=SHA), \
                patch.object(cutover, "_challenge"), \
                patch.object(cutover, "_personal_owner_proof", return_value="a.b.c"), \
                patch.object(cutover, "_personal_owner_evidence"), \
                patch.object(cutover, "_personal_owner_core", return_value=b"enrolled\n") as core, \
                patch.object(cutover.time, "monotonic", side_effect=[0, 0, 999]), \
                patch.object(cutover.time, "sleep"), \
                patch.object(subprocess, "run"), \
                patch.object(cutover.sys, "stdout"):
            self.assertEqual(cutover.recover_personal_owner(args), 0)
        self.assertEqual(core.call_args.args[2][:3], ["enroll", INSTALLATION, UUID])

    def test_apply_requires_matching_plan_cold_capture_and_independent_verification(self):
        args = cutover.Namespace(mode="apply", root=str(self.root), subject=UUID, membership=UUID,
                                 operation_id=UUID, plan_digest=SHA, backup_output=self.root / "backup",
                                 recovery_identity=self.root / "identity")
        module = Mock()
        module.canonical_root.return_value = self.root
        module.assert_available = Mock()
        module.assert_restore_inventory = Mock()
        module.owner_manager_mode.return_value = "apply"
        module.acquire.side_effect = lambda _: os.open(self.root, os.O_RDONLY)
        module.verify_file.return_value = {"installationId": INSTALLATION}
        module.secure_identity.side_effect = lambda _: cutover.contextlib.nullcontext((None, "key", None))
        module._target_service_rows.return_value = [{"State": {"Health": {"Status": "healthy"}}}] * 5
        record = {"operationId": UUID, "binding": {"installationId": INSTALLATION}}
        events = []

        def run(command, **kwargs):
            self.assertTrue(kwargs["pass_fds"])
            if command[0].endswith("backup.sh"):
                events.append("backup")
                if failure == "capture":
                    raise subprocess.CalledProcessError(1, command)
            else:
                events.append(command[2])
            return subprocess.CompletedProcess(command, 0, stdout=f"Plan digest: {SHA}\n".encode())

        with patch.object(cutover, "sibling", return_value=module), \
                patch.object(cutover, "verify_installed_guard"), \
                patch.object(cutover, "read_journal", return_value=record), \
                patch.object(cutover, "owner_source", return_value=SHA), \
                patch.object(cutover, "owner_accounts"), \
                patch.object(cutover, "backup_digest", return_value=SHA), \
                patch.object(cutover.sys.stdin, "isatty", return_value=True), \
                patch.object(subprocess, "run", side_effect=run), \
                patch("builtins.input", return_value=f"PROTECT-OWNER {INSTALLATION} {UUID} {SHA}"):
            for failure in ("plan", "capture", "verification", None):
                events.clear()
                args.plan_digest = SHA_B if failure == "plan" else SHA
                module.verify_file.side_effect = cutover.CutoverBlocked("bad archive") if failure == "verification" else None
                if failure:
                    with self.assertRaises((cutover.CutoverBlocked, subprocess.CalledProcessError)):
                        cutover.recover_owner(args)
                    self.assertEqual(events, ["plan"] if failure == "plan" else ["plan", "backup"])
                else:
                    self.assertEqual(cutover.recover_owner(args), 0)
                    self.assertEqual(events, ["plan", "backup", "apply"])

    def test_installed_manager_can_load_deployment_contract(self):
        self.assertEqual(cutover.sibling("deploy").REPOSITORY, "Hopeful117/devlog-ai")

    def test_missing_or_unbound_receipt_refuses_owner_recovery(self):
        record = self.drive("MAINTENANCE_LOCKED")
        record = cutover.terminate(self.root, record, "FAILED_PRE_BOUNDARY")
        with self.assertRaises(cutover.CutoverBlocked):
            cutover.owner_source(self.root, record)
        cutover.history_directory(self.root, create=True)
        receipt = cutover.pre_fence_receipt_path(self.root, record)
        cutover.write_new_evidence(receipt, json.dumps({
            "version": 1, "operationId": record["operationId"], "result": "SOURCE_NEVER_FENCED",
            "failedJournalSha256": SHA_B, "configurationSha256": SHA,
            "sourceObservation": {"volumeIdentities": dict(VOLUME_IDENTITIES, **{"postgres-data": SHA}),
                                  "observedAt": NOW, "runningIdentitySha256": SHA, "backupPathSha256": SHA},
        }).encode())
        with self.assertRaisesRegex(cutover.CutoverBlocked, "reconciliation evidence"):
            cutover.owner_source(self.root, record)

    def test_agent_or_unverified_recipient_cannot_receive_or_lose_ownership(self):
        module = Mock()
        agent = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        human = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
        module.env_values.return_value = {"KEYCLOAK_MCP_AGENT_PRINCIPAL_ID": agent}
        module.verify_container_identity.return_value = {"postgres": "db", "core": "core"}
        sql = module.psql_runner.return_value
        sql.return_value = agent
        with patch.object(cutover, "sibling", return_value=module), \
                patch.object(cutover, "docker", return_value=agent.encode()) as docker:
            with self.assertRaisesRegex(cutover.CutoverBlocked, "non-agent"):
                cutover.owner_accounts(self.root, human, UUID)
            sql.return_value = UUID
            with self.assertRaisesRegex(cutover.CutoverBlocked, "non-agent"):
                cutover.owner_accounts(self.root, agent, UUID)
            for counts in (b"0|0", b"1|1", b"1|0"):
                docker.side_effect = [agent.encode(), counts]
                if counts == b"1|0":
                    cutover.owner_accounts(self.root, human, UUID)
                else:
                    with self.assertRaisesRegex(cutover.CutoverBlocked, "verified human"):
                        cutover.owner_accounts(self.root, human, UUID)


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


class ContainerIdentityTest(unittest.TestCase):
    def rows(self):
        mounts = [
            {"Type": "volume", "Name": "data", "Source": "/vol/data", "Destination": "/data"},
            {"Type": "bind", "Name": None, "Source": "/host/a", "Destination": "/a"},
            {"Type": "bind", "Name": None, "Source": "/host/b", "Destination": "/b"},
        ]
        return [
            {"Id": format(index + 1, "064x"), "Image": f"sha256:{index:064x}",
             "Mounts": mounts if index == 0 else [],
             "Config": {"Labels": {"com.docker.compose.service": name}}}
            for index, name in enumerate((*cutover.VALIDATION_SERVICES, "frontend"))
        ]

    def test_mount_order_does_not_change_identity(self):
        rows = self.rows()
        identity = cutover.container_identity(rows)
        rows[0]["Mounts"].reverse()
        self.assertEqual(cutover.container_identity(rows), identity)

    def test_mount_change_changes_identity(self):
        rows = self.rows()
        identity = cutover.container_identity(rows)
        rows[0]["Mounts"][0]["Source"] = "/other/data"
        self.assertNotEqual(cutover.container_identity(rows), identity)

    def test_failed_legacy_digest_is_matched_across_mount_permutations(self):
        rows = self.rows()
        legacy = cutover.digest(sorted((row["Id"], row["Image"], row["Mounts"]) for row in rows))
        rows[0]["Mounts"].reverse()
        self.assertTrue(cutover.legacy_container_identity_matches(rows, legacy))


class AdditiveOwnerBridgeTest(unittest.TestCase):
    def test_core_bridge_inherits_the_maintenance_descriptor(self):
        read_fd, write_fd = os.pipe()
        try:
            completed = subprocess.CompletedProcess([], 0, stdout=b"ok", stderr=b"")
            with patch.object(cutover.subprocess, "run", return_value=completed) as run:
                result = cutover._personal_owner_core(Path("/tmp/installation"), read_fd, ["plan"])
            self.assertEqual(b"ok", result)
            self.assertEqual((read_fd,), run.call_args.kwargs["pass_fds"])
            self.assertEqual(str(read_fd), run.call_args.kwargs["env"]["DEVLOG_MAINTENANCE_FD"])
        finally:
            os.close(read_fd)
            os.close(write_fd)


class SourceRecoveryTest(ChainMixin, unittest.TestCase):
    class Actions:
        def __init__(self, *, target=None, observation=None, interrupt=False):
            self.closed = False
            self.started = False
            self.target = dict({"attributed": True, "project": None, "running": []}, **(target or {}))
            self.closed_targets = []
            self.interrupt = interrupt
            self.observation = dict({
                "observedAt": NOW,
                "operationId": UUID,
                "containerIdentityMatches": True,
                "sourceContainerIdentitySha256": SHA,
                "sourceVolumeIdentity": SHA,
                "sourceVolumeIdentities": dict.fromkeys(
                    ("postgres-data", "keycloak-data", "ai-data", "core-workspaces"), SHA,
                ),
                "sourceVolumeIdentitiesMatch": True,
                "sourceFenceSha256": SHA_B,
                "sourceConfigurationSha256": SHA,
                "sourceHistoricalConfigurationSha256": SHA,
                "sourceReleaseVerified": True,
                "allSourceServicesStopped": True,
                "sourceStateSafe": True,
            }, **(observation or {}))

        def acquire_lock(self):
            return 42

        def close(self, descriptor):
            self.closed = descriptor == 42

        def observe_target(self, original):
            return dict(self.target)

        def close_target(self, target):
            self.closed_targets.append(target["running"])
            self.target["running"] = []

        def observe(self, original, recovery):
            return self.observation

        def authorization_challenge(self, original, observation, recovery, target):
            return "RECOVER SOURCE " + original["operationId"] + " exact"

        def start_source(self, descriptor, recovery):
            self.started = True
            if self.interrupt:
                self.interrupt = False
                raise RuntimeError("interrupted during source start")

        def verify_source(self, original, recovery):
            return {
                "sourceHealthy": True,
                "servicesHealthy": 5,
                "sourceContainerIdentitySha256": self.observation["sourceContainerIdentitySha256"],
                "sourceConfigurationSha256": self.observation["sourceConfigurationSha256"],
                "sourceVolumeIdentities": self.observation["sourceVolumeIdentities"],
                "releaseManifestSha256": SHA,
            }

    def failed_record(self):
        actions = FakeActions(backup_and_verify=RuntimeError("test pre-boundary failure"))
        with self.assertRaises(cutover.CutoverBlocked):
            cutover.run(self.root, actions, clock=lambda: NOW, operation_id=UUID)
        record = cutover.read_journal(self.root)
        return record

    def test_explicit_recovery_records_outcome_without_editing_failure_journal(self):
        original = self.failed_record()
        original_bytes = (self.root / cutover.JOURNAL_NAME).read_bytes()
        actions = self.Actions()
        recovery = cutover.run_source_recovery(
            self.root, actions, UUID, "RECOVER SOURCE " + UUID + " exact", clock=lambda: NOW,
        )
        self.assertEqual(recovery["state"], "SUCCEEDED")
        self.assertEqual(recovery["events"][-1]["stage"], "SOURCE_VERIFIED")
        self.assertTrue(actions.started)
        self.assertTrue(actions.closed)
        self.assertEqual((self.root / cutover.JOURNAL_NAME).read_bytes(), original_bytes)
        self.assertEqual(cutover.read_journal(self.root), original)

    def test_interruption_is_durable_and_retryable(self):
        self.failed_record()
        actions = self.Actions(interrupt=True)
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            cutover.run_source_recovery(
                self.root, actions, UUID, "RECOVER SOURCE " + UUID + " exact", clock=lambda: NOW,
            )
        interrupted = cutover.read_source_recovery_journal(self.root)
        self.assertEqual(interrupted["state"], "IN_PROGRESS")
        self.assertEqual(interrupted["events"][-1]["stage"], "SOURCE_START_REQUESTED")
        # A partial startup is resumable: running original containers are
        # accepted only under the already durable recovery intent.
        partial = self.Actions(observation={"allSourceServicesStopped": False})
        recovery = cutover.run_source_recovery(
            self.root, partial, UUID, "RECOVER SOURCE " + UUID + " exact", clock=lambda: NOW,
        )
        self.assertEqual(recovery["state"], "SUCCEEDED")

    def test_unhealthy_source_never_records_success(self):
        self.failed_record()

        class Unhealthy(self.Actions):
            def verify_source(self, original, recovery):
                return {"sourceHealthy": False, "servicesHealthy": 4}

        with self.assertRaisesRegex(cutover.CutoverBlocked, "did not prove"):
            cutover.run_source_recovery(
                self.root, Unhealthy(), UUID, "RECOVER SOURCE " + UUID + " exact", clock=lambda: NOW,
            )
        recovery = cutover.read_source_recovery_journal(self.root)
        self.assertEqual(recovery["state"], "IN_PROGRESS")
        self.assertEqual(recovery["events"][-1]["stage"], "SOURCE_START_REQUESTED")

    def test_source_verification_requires_all_five_healthy_and_release_policies(self):
        (self.root / ".active-release").write_text(SHA_B + "\n")
        actions = cutover.SourceRecoveryActions(
            self.root, backup_output=self.root / "backup",
            target_destination=self.root / "target",
            source_volume_identities=dict.fromkeys(
                ("postgres-data", "keycloak-data", "ai-data", "core-workspaces"), SHA,
            ),
            expected_release_manifest=SHA_B,
        )
        rows = [
            {
                "Id": format(index + 1, "064x"),
                "Image": f"sha256:{index:064x}",
                "Mounts": [],
                "Config": {"Labels": {"com.docker.compose.service": service}},
                "State": {"Running": True, "Health": {"Status": "healthy"}},
                "HostConfig": {"RestartPolicy": {"Name": "unless-stopped"}},
            }
            for index, service in enumerate((*cutover.VALIDATION_SERVICES, "frontend"))
        ]
        recovery = {
            "events": [{"stage": "AUTHORIZED", "evidence": {
                 "sourceContainerIdentitySha256": cutover.container_identity(rows),
                 "sourceConfigurationSha256": SHA,
             }}, {"stage": "SOURCE_START_REQUESTED"}],
        }
        observation = {
            "observedAt": int(time.time()),
            "sourceVolumeIdentitiesMatch": True,
            "sourceFenceSha256": SHA,
            "sourceConfigurationSha256": SHA,
            "sourceReleaseVerified": True,
            "sourceVolumeIdentities": dict.fromkeys(
                ("postgres-data", "keycloak-data", "ai-data", "core-workspaces"), SHA,
            ),
        }
        history = cutover.sibling("historical_migration")
        real_sibling = cutover.sibling
        with patch.object(history, "_target_service_rows", return_value=rows), \
                patch.object(actions, "observe", return_value=observation), \
                patch.object(actions, "_expected_restart_policies", return_value=dict.fromkeys(
                    (*cutover.VALIDATION_SERVICES, "frontend"), "unless-stopped",
                )), \
                patch.object(cutover, "sibling", side_effect=lambda name: (
                    history if name == "historical_migration" else real_sibling(name))):
             result = actions.verify_source({"binding": {
                 "installationId": INSTALLATION,
                 "sourceFenceSha256": SHA,
            }}, recovery)
        self.assertTrue(result["sourceHealthy"])
        self.assertEqual(result["servicesHealthy"], 5)
        self.assertEqual(result["releaseManifestSha256"], SHA_B)

        rows[0]["HostConfig"]["RestartPolicy"]["Name"] = "no"
        with patch.object(history, "_target_service_rows", return_value=rows), \
                patch.object(actions, "observe", return_value=observation), \
                patch.object(cutover, "docker") as docker, \
                patch.object(actions, "_expected_restart_policies", return_value=dict.fromkeys(
                    (*cutover.VALIDATION_SERVICES, "frontend"), "unless-stopped",
                )), \
                patch.object(cutover, "sibling", side_effect=lambda name: (
                    history if name == "historical_migration" else real_sibling(name))):
            with self.assertRaisesRegex(cutover.CutoverBlocked, "restart policy"):
                actions.verify_source({"binding": {
                     "installationId": INSTALLATION,
                     "sourceFenceSha256": SHA,
                }}, recovery)
            docker.assert_called_once_with("update", "--restart", "unless-stopped", rows[0]["Id"])
        rows[0]["HostConfig"]["RestartPolicy"]["Name"] = "unless-stopped"
        rows[0]["State"]["Health"]["Status"] = "starting"
        with patch.object(history, "_target_service_rows", return_value=rows), \
                patch.object(actions, "observe", return_value=observation), \
                patch.object(actions, "_expected_restart_policies", return_value=dict.fromkeys(
                    (*cutover.VALIDATION_SERVICES, "frontend"), "unless-stopped",
                )), \
                patch.object(cutover.time, "monotonic", side_effect=[0, 301]), \
                patch.object(cutover.time, "sleep"), \
                patch.object(cutover, "sibling", side_effect=lambda name: (
                    history if name == "historical_migration" else real_sibling(name))):
            with self.assertRaisesRegex(cutover.CutoverBlocked, "did not all become healthy"):
                 actions.verify_source({"binding": {
                     "installationId": INSTALLATION,
                     "sourceFenceSha256": SHA,
                }}, recovery)

    def test_maintenance_lock_is_held_across_start_and_health_verification(self):
        (self.root / ".project").write_text(INSTALLATION + "\n")
        self.failed_record()

        class LockChecking(self.Actions):
            def acquire_lock(inner):
                return cutover.sibling("maintenance").acquire(self.root, timeout=0)

            def close(inner, descriptor):
                os.close(descriptor)
                inner.closed = True

            def assert_exclusive_lock(inner):
                probe = os.open(self.root / cutover.sibling("maintenance").LOCK_NAME, os.O_RDWR)
                try:
                    import fcntl
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
                finally:
                    os.close(probe)

            def start_source(inner, descriptor, recovery):
                inner.assert_exclusive_lock()
                inner.started = True

            def verify_source(inner, original, recovery):
                inner.assert_exclusive_lock()
                return {
                    "sourceHealthy": True,
                    "servicesHealthy": 5,
                    "sourceContainerIdentitySha256": inner.observation["sourceContainerIdentitySha256"],
                    "sourceConfigurationSha256": inner.observation["sourceConfigurationSha256"],
                    "sourceVolumeIdentities": inner.observation["sourceVolumeIdentities"],
                    "releaseManifestSha256": SHA,
                }

        actions = LockChecking()
        maintenance = cutover.sibling("maintenance")
        real_sibling = cutover.sibling
        with patch.object(maintenance, "is_fresh_cutover_manager", return_value=True), \
                patch.object(cutover, "sibling", side_effect=lambda name: (
                    maintenance if name == "maintenance" else real_sibling(name))):
            cutover.run_source_recovery(
                self.root, actions, UUID, "RECOVER SOURCE " + UUID + " exact", clock=lambda: NOW,
            )
        self.assertTrue(actions.closed)

    def test_repeating_verified_recovery_refuses_without_changing_journal(self):
        self.failed_record()
        actions = self.Actions()
        cutover.run_source_recovery(
            self.root, actions, UUID, "RECOVER SOURCE " + UUID + " exact", clock=lambda: NOW,
        )
        before = (self.root / cutover.SOURCE_RECOVERY_JOURNAL_NAME).read_bytes()
        retry = self.Actions()
        with self.assertRaisesRegex(cutover.CutoverBlocked, "already verified"):
            cutover.run_source_recovery(
                self.root, retry, UUID, "RECOVER SOURCE " + UUID + " exact", clock=lambda: NOW,
            )
        self.assertFalse(retry.started)
        self.assertEqual((self.root / cutover.SOURCE_RECOVERY_JOURNAL_NAME).read_bytes(), before)

    def test_independently_started_retry_archives_original_failure_bytes(self):
        original = self.failed_record()
        original_bytes = (self.root / cutover.JOURNAL_NAME).read_bytes()
        recovery = {
            "version": 1,
            "operationId": UUID,
            "recoveryId": "22345678-1234-1234-1234-123456789abc",
            "state": "IN_PROGRESS",
            "events": [],
        }
        volumes = dict.fromkeys(
            ("postgres-data", "keycloak-data", "ai-data", "core-workspaces"), SHA,
        )
        cutover._append_source_recovery_event(self.root, recovery, "AUTHORIZED", {
            "authorizationSha256": SHA,
            "installationId": INSTALLATION,
            "observedAt": NOW,
            "sourceContainerIdentitySha256": SHA,
            "sourceConfigurationSha256": SHA,
            "sourceFenceSha256": SHA_B,
            "sourceVolumeIdentities": volumes,
        })
        cutover._append_source_recovery_event(self.root, recovery, "SOURCE_START_REQUESTED", {
            "operationId": UUID,
            "recoveryId": recovery["recoveryId"],
            "sourceContainerIdentitySha256": SHA,
        })
        cutover._append_source_recovery_event(self.root, recovery, "SOURCE_VERIFIED", {
            "sourceHealthy": True,
            "servicesHealthy": 5,
            "sourceContainerIdentitySha256": SHA,
            "sourceConfigurationSha256": SHA,
            "sourceVolumeIdentities": volumes,
            "releaseManifestSha256": SHA,
        })

        next_operation = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        cutover.start(self.root, good_evidence("AUTHORIZED"), operation_id=next_operation)
        archived = self.root / ".fresh-cutover-history" / f"{UUID}.json"
        self.assertEqual(archived.read_bytes(), original_bytes)
        self.assertEqual(cutover.read_journal(self.root)["operationId"], next_operation)
        self.assertEqual(cutover.read_source_recovery_journal(self.root)["state"], "SUCCEEDED")
        self.assertEqual(original["outcome"], "FAILED_PRE_BOUNDARY")

    def test_stale_observation_refuses_recovery(self):
        record = self.failed_record()
        observation = self.Actions().observation
        observation["observedAt"] = NOW - cutover.OBSERVATION_MAX_AGE_SECONDS - 1
        with self.assertRaisesRegex(cutover.CutoverBlocked, "stale"):
            cutover.source_recovery_preconditions(
                record, observation, target_closed=True, now=NOW,
            )

    def test_identity_change_after_operator_confirmation_prevents_start(self):
        self.failed_record()

        class ChangesAfterPrompt(self.Actions):
            def authorization_challenge(inner, original, observation, recovery, target):
                inner.observation["containerIdentityMatches"] = False
                return "RECOVER SOURCE " + original["operationId"] + " exact"

        actions = ChangesAfterPrompt()
        with self.assertRaisesRegex(cutover.CutoverBlocked, "identity"):
            cutover.run_source_recovery(
                self.root, actions, UUID, "RECOVER SOURCE " + UUID + " exact", clock=lambda: NOW,
            )
        self.assertFalse(actions.started)
        self.assertIsNone(cutover.read_source_recovery_journal(self.root))

    def test_conflicting_container_or_volume_identity_refuses_recovery(self):
        record = self.failed_record()
        for field, value in (("containerIdentityMatches", False),
                             ("sourceVolumeIdentitiesMatch", False),
                             ("sourceFenceSha256", SHA),
                             ("sourceHistoricalConfigurationSha256", SHA_B)):
            observation = self.Actions().observation
            observation[field] = value
            with self.subTest(field=field), self.assertRaises(cutover.CutoverBlocked):
                cutover.source_recovery_preconditions(
                    record, observation, target_closed=True, now=NOW,
                )

    def test_external_storage_user_is_refused_even_after_original_source_starts(self):
        mounts = [{"Type": "volume", "Name": "source-volume", "Source": "/fixtures/source-volume"}]
        original = {"Id": "source-container", "Mounts": mounts}
        unrelated = {"Id": "unrelated-container", "Mounts": mounts}
        with patch.object(migration, "running_container_inspect", return_value=[original]):
            cutover.verify_no_storage_users(migration, [original], original_services_allowed=True)
            with self.assertRaisesRegex(migration.MigrationBlocked, "still running"):
                cutover.verify_no_storage_users(migration, [original])
        with patch.object(migration, "running_container_inspect", return_value=[original, unrelated]):
            with self.assertRaisesRegex(migration.MigrationBlocked, "another running container"):
                cutover.verify_no_storage_users(migration, [original], original_services_allowed=True)

    def test_target_presence_refuses_recovery(self):
        record = self.failed_record()
        with self.assertRaisesRegex(cutover.CutoverBlocked, "not proven closed"):
            cutover.source_recovery_preconditions(
                record, self.Actions().observation, target_closed=False, now=NOW,
            )

    def test_crossed_boundary_refuses_recovery(self):
        record = self.failed_record()
        record["stages"].append({"stage": cutover.BOUNDARY_STAGE, "evidence": {}})
        record["outcome"] = "FORWARD_RECOVERY_REQUIRED"
        with self.assertRaisesRegex(cutover.CutoverBlocked, "before the write boundary"):
            cutover.source_recovery_preconditions(
                record, self.Actions().observation, target_closed=True, now=NOW,
            )


    CONFIRM = "RECOVER SOURCE " + UUID + " exact"
    PREPARED = {"AUTHORIZED": {"preparation": {
        "runningIdentitySha256": SHA, "backupPathSha256": SHA, "observedAt": NOW - 100,
        "volumeIdentities": dict(VOLUME_IDENTITIES, **{"postgres-data": SHA})}}}

    def recover(self, actions, confirmation=None):
        operation = cutover.read_journal(self.root)["operationId"]
        return cutover.run_source_recovery(
            self.root, actions, operation, confirmation or f"RECOVER SOURCE {operation} exact", clock=lambda: NOW)

    def actions_for(self, record, **options):
        options["observation"] = dict({"operationId": record["operationId"]}, **options.get("observation", {}))
        return self.Actions(**options)

    def test_every_stop_before_the_boundary_returns_to_the_source(self):
        for stage in cutover.STAGES[cutover.STAGES.index("SOURCE_FENCED"):
                                    cutover.STAGES.index(cutover.BOUNDARY_STAGE)]:
            for failed in (True, False):
                with self.subTest(stage=stage, failed=failed), tempfile.TemporaryDirectory() as directory:
                    self.root = Path(directory)
                    record = self.drive(stage)
                    if failed:
                        cutover.terminate(self.root, record, "FAILED_PRE_BOUNDARY")
                    actions = self.actions_for(record)
                    self.assertEqual(self.recover(actions)["state"], "SUCCEEDED")
                    self.assertTrue(actions.started)
                    after = cutover.reconcile(self.root)
                    self.assertEqual((after["outcome"], after["state"], after["blocksNewOperation"]),
                                     ("FAILED_PRE_BOUNDARY", "SOURCE_RECOVERED", False))
                    self.assertEqual("failure" in after, not failed)
                    cutover.start(self.root, good_evidence("AUTHORIZED"))

    def test_abandonment_is_durable_before_the_target_or_the_source_is_touched(self):
        record = self.drive("CUTOVER_AUTHORIZED")
        case = self

        class Watching(self.Actions):
            def close_target(inner, target):
                case.assertEqual(cutover.read_journal(case.root)["outcome"], "FAILED_PRE_BOUNDARY")
                super().close_target(target)

            def start_source(inner, descriptor, recovery):
                case.assertEqual(inner.closed_targets, [["target-core"]])
                case.assertEqual(cutover.read_journal(case.root)["outcome"], "FAILED_PRE_BOUNDARY")
                raise RuntimeError("power loss")

        actions = Watching(observation={"operationId": record["operationId"]}, target={"running": ["target-core"]})
        with self.assertRaisesRegex(RuntimeError, "power loss"):
            self.recover(actions)
        abandoned = cutover.read_journal(self.root)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "terminal"):
            self.adv(abandoned, cutover.BOUNDARY_STAGE, good_evidence(cutover.BOUNDARY_STAGE))
        resumed = self.actions_for(record, observation={"allSourceServicesStopped": False})
        self.assertEqual(self.recover(resumed)["state"], "SUCCEEDED")

    def test_an_abandoned_target_is_refused_by_both_activation_commands(self):
        for stage, release in (("TARGET_VALIDATED", False), ("CUTOVER_AUTHORIZED", True)):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as directory:
                self.root = Path(directory)
                record = self.drive(stage)
                self.recover(self.actions_for(record))
                abandoned = cutover.read_journal(self.root)
                module = cutover.sibling("historical_migration")
                maintenance = Mock(acquire=Mock(side_effect=lambda *a, **k: os.dup(0)))
                fresh_module = Mock(target_journal=Mock(return_value=(self.root, abandoned)),
                                    sibling=Mock(return_value=maintenance))
                with patch.object(module, "_fresh_cutover_module", return_value=fresh_module), \
                        self.assertRaisesRegex(module.MigrationBlocked, "required handoff stage"):
                    module.fresh_cutover_transition(
                        self.root, record["operationId"], self.root / "backup", "", release=release)
                fresh_module.advance.assert_not_called()

    def test_refused_confirmation_or_live_predicate_abandons_nothing(self):
        record = self.drive("TARGET_VALIDATED")
        before = (self.root / cutover.JOURNAL_NAME).read_bytes()
        cases = ((self.actions_for(record), "no"),
                 (self.actions_for(record, observation={"containerIdentityMatches": False}), None),
                 (self.actions_for(record, observation={"allSourceServicesStopped": False}), None),
                 (self.actions_for(record, target={"attributed": False}), None))
        for actions, confirmation in cases:
            with self.assertRaises(cutover.CutoverBlocked):
                self.recover(actions, confirmation)
            self.assertFalse(actions.started)
            self.assertEqual((self.root / cutover.JOURNAL_NAME).read_bytes(), before)
            self.assertIsNone(cutover.read_source_recovery_journal(self.root))

    def test_target_that_cannot_be_stopped_keeps_the_source_closed(self):
        record = self.drive("TARGET_RECONSTRUCTED")
        actions = self.actions_for(record, target={"running": ["target-core"]})
        actions.close_target = lambda target: None
        with self.assertRaisesRegex(cutover.CutoverBlocked, "could not be proven stopped"):
            self.recover(actions)
        self.assertFalse(actions.started)

    def test_recorded_boundary_is_never_recoverable(self):
        record = self.drive(cutover.BOUNDARY_STAGE)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "before the write boundary"):
            self.recover(self.actions_for(record))
        self.assertEqual(cutover.read_journal(self.root)["outcome"], "IN_PROGRESS")

    def test_interrupted_source_stop_recovers_from_the_complete_authorized_observation(self):
        for failed in (True, False):
            with self.subTest(failed=failed), tempfile.TemporaryDirectory() as directory:
                self.root = Path(directory)
                record = self.drive("MAINTENANCE_LOCKED", self.PREPARED)
                if failed:
                    cutover.terminate(self.root, record, "FAILED_PRE_BOUNDARY")
                actions = self.actions_for(record, observation={"allSourceServicesStopped": False})
                self.assertEqual(self.recover(actions)["state"], "SUCCEEDED")
                record = cutover.read_journal(self.root)
                self.assertEqual(cutover.reconcile(self.root)["state"], "SOURCE_RECOVERED")
                self.assertEqual(cutover.resolved_source_observation(self.root, record)["volumeIdentities"],
                                 actions.observation["sourceVolumeIdentities"])
                cutover.start(self.root, good_evidence("AUTHORIZED"))

    def test_interrupted_source_stop_without_that_observation_is_refused(self):
        record = self.drive("MAINTENANCE_LOCKED")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "complete authorized source observation"):
            self.recover(self.actions_for(record))

    def test_reconciled_pre_fence_failure_needs_no_recovery(self):
        record = self.drive("MAINTENANCE_LOCKED", self.PREPARED)
        cutover.terminate(self.root, record, "FAILED_PRE_BOUNDARY")
        with patch.object(cutover, "source_failure_resolved", return_value=True), \
                self.assertRaisesRegex(cutover.CutoverBlocked, "already reconciled"):
            self.recover(self.actions_for(record))

    def test_migration_state_is_readable_again_after_a_verified_return(self):
        """Without this, the next preparation of a returned V109 source is refused at its first check."""
        deploy = cutover.sibling("deploy")
        (self.root / ".project").write_text(INSTALLATION + "\n")
        (self.root / deploy.maintenance.LOCK_NAME).touch(mode=0o600)
        record = self.drive("TARGET_VALIDATED")
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "reconciled original source"):
            deploy.database_fingerprint(self.root)
        actions = self.actions_for(record)
        self.recover(actions)
        rows = [{"Id": format(index + 1, "064x"), "Config": {"Labels": {"com.docker.compose.service": name}}}
                for index, name in enumerate(sorted(migration.OPERATIONAL_SERVICES))]
        fresh_module = deploy.maintenance._fresh_cutover_module()
        volumes = dict(actions.observation["sourceVolumeIdentities"])
        identity = {"value": SHA}
        siblings = {"historical_migration": Mock(_target_service_rows=lambda _: rows),
                    "runtime_identity": Mock(volume_inventory=lambda _: volumes)}
        observed = {row["Config"]["Labels"]["com.docker.compose.service"]: {"ID": row["Id"][:12]} for row in rows}
        for target, name, value in (
                (deploy.maintenance, "_fresh_cutover_module", lambda: fresh_module),
                (deploy.maintenance, "read_record", lambda _: {
                    "lastProvenStage": "VERIFIED", "installationId": INSTALLATION, "target": {"manifestSha256": SHA}}),
                (fresh_module, "sibling", siblings.__getitem__),
                (fresh_module, "verify_no_storage_users", lambda *a, **k: None),
                (fresh_module, "container_identity", lambda _: identity["value"]),
                (deploy, "require_selected_operations", lambda *a, **k: None),
                (deploy, "target_from_operation_record", lambda *a: ({}, None)),
                (deploy, "observe_target", lambda *a, **k: observed),
                (deploy, "_read_fingerprint", lambda _root, ids: "fingerprint")):
            self.enterContext(patch.object(target, name, side_effect=value))
        self.assertEqual(deploy.database_fingerprint(self.root), "fingerprint")
        identity["value"] = SHA_B
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "storage changed"):
            deploy.database_fingerprint(self.root)
        identity["value"] = SHA
        volumes["ai-data"] = SHA_B
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "storage changed"):
            deploy.database_fingerprint(self.root)

    def test_compose_start_rule_binds_the_recorded_fence_and_intent(self):
        record = self.drive("TARGET_VALIDATED")
        cutover.terminate(self.root, record, "FAILED_PRE_BOUNDARY")
        recovery = {"operationId": record["operationId"], "state": "IN_PROGRESS", "events": [
            {"stage": "AUTHORIZED", "evidence": {"sourceFenceSha256": SHA_B}}, {"stage": "SOURCE_START_REQUESTED"}]}
        self.assertTrue(cutover.source_recovery_start_allowed(record, recovery))
        for change in ({"operationId": UUID}, {"state": "SUCCEEDED"}, {"events": recovery["events"][:1]},
                       {"events": [{"stage": "AUTHORIZED", "evidence": {"sourceFenceSha256": SHA}},
                                   recovery["events"][1]]}):
            self.assertFalse(cutover.source_recovery_start_allowed(record, dict(recovery, **change)))
        for change in ({"outcome": "IN_PROGRESS"}, {"outcome": "FORWARD_RECOVERY_REQUIRED"},
                       {"stages": [*record["stages"], {"stage": cutover.BOUNDARY_STAGE}]}):
            self.assertFalse(cutover.source_recovery_start_allowed(dict(record, **change), recovery))
        self.assertFalse(cutover.source_recovery_start_allowed(record, None))


class RetainedTargetTest(ChainMixin, unittest.TestCase):
    """observe_target against an in-memory Docker: what is retained, whose it is, and what still runs."""

    def setUp(self):
        super().setUp()
        self.source = self.root / "source"
        self.source.mkdir()
        self.backup, self.target = self.root / "source.age", self.root / "permanent"
        self.volumes, self.containers = {}, []
        self.enterContext(patch.object(cutover, "docker", side_effect=self.docker))
        self.enterContext(patch.object(cutover, "volume_identity", side_effect=lambda name: SHA_B))

    def docker(self, *args):
        if args[:2] == ("volume", "ls"):
            return "\n".join(self.volumes).encode()
        if args[:2] == ("volume", "inspect"):
            return json.dumps([dict(self.volumes[name], Name=name) for name in args[2:]]).encode()
        if args[0] == "ps":
            return "\n".join(row["Id"] for row in self.containers).encode()
        if args[0] == "inspect":
            return json.dumps([row for row in self.containers if row["Id"] in args]).encode()
        raise AssertionError(args)

    def volume(self, name, created="2026-12-23T19:00:00Z"):
        self.volumes[name] = {"CreatedAt": created, "Labels": None}

    def container(self, name, *, project=None, running=False, policy="no", volume=None,
                  created="2026-12-23T19:00:00.123456789Z"):
        self.containers.append({
            "Id": name, "Name": "/" + name, "Created": created,
            "State": {"Running": running, "Restarting": False},
            "HostConfig": {"RestartPolicy": {"Name": policy}},
            "Config": {"Labels": {"com.docker.compose.project": project} if project else None},
            "Mounts": [{"Name": volume}] if volume else []})

    def record(self, stage, **binding):
        return {"operationId": UUID, "outcome": "IN_PROGRESS",
                "stages": [{"stage": name} for name in cutover.STAGES[:cutover.STAGES.index(stage) + 1]],
                "binding": {"targetDestinationSha256": cutover.destination_digest(self.target),
                            "sourceStoppedAt": 1798000000, "preparation": {
                                "backupPathSha256": cutover.destination_digest(self.backup),
                                "observedAt": 1797999000}, **binding}}

    def bind(self, **changes):
        self.target.mkdir(mode=0o700, exist_ok=True)
        for name, content in ((".compose-project", PROJECT + "\n"), (cutover.TARGET_BINDING_NAME, json.dumps(
                dict({"source": str(self.source), "operationId": UUID, "project": PROJECT}, **changes)))):
            (self.target / name).write_text(content)
            (self.target / name).chmod(0o600)

    def observe(self, record):
        return cutover.SourceRecoveryObservation(
            self.source, backup_output=self.backup, target_destination=self.target,
            source_volume_identities=None, expected_release_manifest=SHA).observe_target(record)

    def test_stopped_validated_target_is_attributed_and_kept(self):
        self.backup.touch()
        self.bind()
        self.volume(PROJECT + "_postgres-data")
        self.container("core", project=PROJECT, volume=PROJECT + "_postgres-data")
        observed = self.observe(self.record("TARGET_VALIDATED", targetProject=PROJECT, targetVolumeIdentity=SHA_B))
        self.assertEqual((observed["project"], observed["running"], observed["containers"], observed["volumes"]),
                         (PROJECT, [], 1, 1))
        self.assertTrue(self.backup.exists() and self.target.exists())

    def test_interrupted_reconstruction_names_its_running_containers(self):
        self.backup.touch()
        self.bind()
        self.volume(PROJECT + "_logical-source")
        self.container("core", project=PROJECT, running=True)
        self.container(PROJECT + "-logical-source", running=True, policy="", volume=PROJECT + "_logical-source")
        observed = self.observe(self.record("SOURCE_BACKUP_VERIFIED"))
        self.assertEqual(observed["running"], ["core", PROJECT + "-logical-source"])

    def test_foreign_users_and_resources_are_refused(self):
        other = "dlrestore-0123456789abcdef"
        cases = (
            lambda: self.container("other", project=other, running=True),
            lambda: self.container("reader", running=True, volume=PROJECT + "_postgres-data"),
            lambda: self.container("other", project=other, policy="unless-stopped"),
        )
        for add in cases:
            self.volumes, self.containers = {}, []
            self.bind()
            self.volume(PROJECT + "_postgres-data")
            add()
            with self.assertRaisesRegex(cutover.CutoverBlocked, "unidentified container"):
                self.observe(self.record("TARGET_RECONSTRUCTED", targetProject=PROJECT))
        # A stopped restore from another day, or an unrelated container, is none of this operation's business.
        self.volumes, self.containers = {}, []
        self.container("old", project=other, running=True, created="2020-01-01T00:00:00Z")
        self.container("unrelated", running=True, policy="always")
        self.assertEqual(self.observe(self.record("TARGET_RECONSTRUCTED", targetProject=PROJECT))["running"], [])

    def test_paths_and_bindings_of_another_operation_are_refused(self):
        self.bind(operationId="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "does not belong"):
            self.observe(self.record("TARGET_VALIDATED", targetProject=PROJECT))
        self.bind(source="/elsewhere")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "does not belong"):
            self.observe(self.record("TARGET_VALIDATED", targetProject=PROJECT))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "path differs"):
            self.observe(self.record("TARGET_VALIDATED", targetDestinationSha256=SHA))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "never created"):
            self.observe(self.record("SOURCE_FENCED"))

    def test_nothing_may_exist_before_the_source_was_fenced(self):
        self.assertEqual(self.observe(self.record("MAINTENANCE_LOCKED"))["running"], [])
        self.volume(PROJECT + "_postgres-data", created="2027-01-01T00:00:00Z")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "never created"):
            self.observe(self.record("MAINTENANCE_LOCKED"))
        self.volumes = {}
        self.backup.touch()
        with self.assertRaisesRegex(cutover.CutoverBlocked, "never created"):
            self.observe(self.record("MAINTENANCE_LOCKED"))

    def test_an_activated_target_is_refused_for_its_real_reason(self):
        for stage in (cutover.BOUNDARY_STAGE, "CUTOVER_COMPLETE"):
            with self.assertRaisesRegex(cutover.CutoverBlocked, "before the write boundary"):
                self.observe(self.record(stage))

    def test_replaced_target_volume_is_refused(self):
        self.volume(PROJECT + "_postgres-data")
        with self.assertRaisesRegex(cutover.CutoverBlocked, "volume differs"):
            self.observe(self.record("TARGET_VALIDATED", targetProject=PROJECT, targetVolumeIdentity=SHA))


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
        raw_secret = "this value must never enter failure evidence"
        actions = FakeActions(backup_and_verify=RuntimeError(raw_secret))
        with self.assertRaises(cutover.CutoverBlocked):
            cutover.run(self.root, actions, clock=lambda: NOW)
        self.assertEqual(self.outcome(), "FAILED_PRE_BOUNDARY")
        stages = [entry["stage"] for entry in cutover.read_journal(self.root)["stages"]]
        self.assertNotIn("SOURCE_BACKUP_VERIFIED", stages)
        self.assertNotIn("WRITE_BOUNDARY_INTENT", stages)
        self.assertEqual(cutover.reconcile(self.root)["failure"], {
            "check": "SOURCE_BACKUP_VERIFIED", "detail": "RuntimeError (raw details withheld)",
        })
        self.assertNotIn(raw_secret, (self.root / cutover.JOURNAL_NAME).read_text())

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


class ReconstructionReportContractTest(unittest.TestCase):
    """The report recovery.py writes must be the one the cutover reads: neither side is stubbed here."""

    INSTALLATION = "devlog-0011223344556677"
    PROJECT = "dlrestore-0011223344556677"

    def reconstruct(self, *, returned_project=PROJECT):
        recovery = cutover.sibling("recovery")
        real_sibling = cutover.sibling
        values = {
            "devlog_installation.identity": [self.INSTALLATION],
            "has_database_privilege": ["false"],
            "oid<>10": ["true"],
            "string_agg(rolname": ["devlog_bootstrap"],
            "count(*) FROM projects": ["2"],
        }

        def sql(_runner, _database, statement, user="devlog_bootstrap"):
            return next((rows for text, rows in values.items() if text in statement), ["same on both sides"])

        def compose(_root, _project, *args, **_kwargs):
            # The application role must be refused by the keycloak database; every other call succeeds.
            refused = args[-1] == "SELECT 1" and "keycloak" in args
            return subprocess.CompletedProcess(args, int(refused), stdout=b"a" * 64, stderr=b"")

        def restore(args, *, cutover_source, cutover_override):
            args.destination.mkdir()
            recovery.reconstruct_fresh_cluster(
                args.destination, self.PROJECT, {"backupSetId": UUID, "installationId": self.INSTALLATION})
            return {"backupSetId": UUID, "isolatedComposeProject": returned_project}

        with tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
            base = Path(temporary)
            actions = cutover.OperatorActions(
                base / "source", backup_output=base / "backup.age", identity=base / "identity",
                target_destination=base / "target")
            actions.bound.update(operationId=UUID, backupSetId=UUID, sourceIntegritySha256="b" * 64)
            for replacement in (
                patch.object(cutover, "sibling", side_effect=lambda name: (
                    recovery if name == "recovery" else real_sibling(name))),
                patch.object(cutover, "backup_digest", return_value="b" * 64),
                patch.object(cutover, "volume_identity", return_value="c" * 64),
                patch.object(cutover, "assert_target_stopped"),
                patch.object(actions, "observe_source"),
                patch.object(recovery, "restore", side_effect=restore),
                patch.object(recovery, "effective_release_values", return_value={"POSTGRES_IMAGE": "fixture"}),
                patch.object(recovery.subprocess, "run",
                             return_value=subprocess.CompletedProcess([], 0, stdout=b"", stderr=b"")),
                patch.object(recovery, "_sql", side_effect=sql),
                patch.object(recovery, "compose_cli", side_effect=compose),
                patch.object(recovery, "_volume_mounts",
                             return_value=["postgres", f"{self.PROJECT}_postgres-data"]),
                patch.object(recovery, "_stream_database", return_value=(0, 0, [])),
                patch.object(recovery, "_remove_owned_resources"),
                patch.object(recovery, "verify_restored_role_model", return_value="LEAST_PRIVILEGED"),
            ):
                stack.enter_context(replacement)
            return actions.reconstruct()

    def test_written_report_satisfies_the_cutover_stage(self):
        evidence = self.reconstruct()
        self.assertEqual(evidence["targetProject"], self.PROJECT)
        for key, accepts in cutover.stage_rules("TARGET_RECONSTRUCTED", {}).items():
            self.assertTrue(accepts(evidence[key]), key)

    def test_report_from_another_target_project_is_refused(self):
        with self.assertRaisesRegex(cutover.CutoverBlocked, "does not match the authorized backup"):
            self.reconstruct(returned_project="dlrestore-ffffffffffffffff")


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
        from contextlib import nullcontext
        recovery = cutover.sibling("recovery")
        manifest = {"backupSetId": UUID, "installationId": INSTALLATION}
        with patch.object(actions, "observe_source"), patch.object(cutover, "sibling", return_value=recovery), \
                patch.object(recovery, "backup"), patch.object(recovery, "assert_restore_inventory"), \
                patch.object(recovery, "secure_identity", return_value=nullcontext((None, None, None))), \
                patch.object(recovery, "verify_file", return_value=manifest), \
                patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)) as run:
            evidence = actions.backup_and_verify()
        self.assertEqual(evidence["backupSetId"], UUID)
        self.assertEqual(run.call_args.kwargs["pass_fds"], (73,))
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
        mocks.enter_context(patch.object(cutover, "legacy_configuration_digest", return_value=SHA))
        self.verify_recovery_network = migration.verify_recovery_network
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
        (self.target / "compose.sh").write_text("#!/bin/sh\nexit 0\n")
        (self.target / "compose.sh").chmod(0o700)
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

    def test_restored_target_is_authorized_only_on_its_exact_recovery_network(self):
        # A restore leaves no bootstrap preparation record; the observed network identity is the whole proof.
        self.assertFalse((self.target / ".target-preparation.json").exists())
        observed = {"Id": SHA_B, "Internal": True, "Driver": "bridge",
                    "IPAM": {"Config": [{"Subnet": "172.18.0.0/16"}]},
                    "Labels": {"com.docker.compose.project": PROJECT, "com.docker.compose.network": "default"}}
        run = subprocess.run

        def inspect(row):
            def answer(command, *args, **kwargs):
                if command[:3] == ["docker", "network", "inspect"]:
                    return subprocess.CompletedProcess(command, 0, json.dumps(row).encode(), b"")
                return run(command, *args, **kwargs)
            return patch.object(migration.subprocess, "run", side_effect=answer)

        with patch.object(migration, "verify_recovery_network", side_effect=self.verify_recovery_network):
            for changed in ({"Id": SHA}, {"Internal": False}, {"Labels": {}}):
                with self.subTest(changed=changed), inspect({**observed, **changed}):
                    with self.assertRaisesRegex(migration.MigrationBlocked, "internal recovery topology"):
                        self.transition()
            self.assertFalse(cutover.reconcile(self.root)["boundaryCrossed"])
            with inspect(observed):
                self.assertEqual(self.transition()["result"], "CUTOVER_AUTHORIZED")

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
        allowed = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
        denied = "cccccccc-cccc-cccc-cccc-cccccccccccc"
        token = self.browser_token()
        with patch("builtins.input", side_effect=[UUID, "visible", "restricted"]), \
                patch.object(cutover, "operator_token", return_value=(token, SHA)), \
                patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"200\n404\n")) as run:
            proof = cutover.verify_browser_access(self.membership_rows, "ai-test", 18092)
        self.assertEqual(proof, cutover.digest([
            "agent-sessions", SHA, cutover.ISSUER, UUID, allowed, denied, [200, 404],
        ]))
        self.assertNotIn(token, run.call_args.args[0])
        self.assertIn("/api/v1/projects/", run.call_args.args[0][6])
        self.assertIn("/agent-sessions?page=0&size=1", run.call_args.args[0][6])
        self.assertEqual(run.call_args.args[0][-2:], [allowed, denied])
        self.assertEqual(run.call_args.kwargs["input"], token.encode())

    def test_wrong_project_permissions_do_not_pass_validation(self):
        with patch("builtins.input", side_effect=[UUID, "visible", "restricted"]), \
                patch.object(cutover, "operator_token", return_value=(self.browser_token(), SHA)), \
                patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"200\n200\n")):
            with self.assertRaisesRegex(cutover.CutoverBlocked, "expected Core access and denial"):
                cutover.verify_browser_access(self.membership_rows, "ai-test", 18092)

    def test_project_expectations_must_be_verified_before_browser_login(self):
        cases = (
            (["visible|bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb|t"],
             "do not both exist"),
            (["visible|bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb|t",
              "restricted|cccccccc-cccc-cccc-cccc-cccccccccccc|t"],
             "expected allow and deny pair"),
        )
        for rows, reason in cases:
            with self.subTest(reason=reason), \
                    patch("builtins.input", side_effect=[UUID, "visible", "restricted"]), \
                    patch.object(cutover, "operator_token") as login:
                with self.assertRaisesRegex(cutover.CutoverBlocked, reason):
                    cutover.verify_browser_access(lambda _: rows, "ai-test", 18092)
                login.assert_not_called()

    def test_browser_subject_must_match_the_membership_expectations(self):
        with patch("builtins.input", side_effect=[UUID, "visible", "restricted"]), \
                patch.object(cutover, "operator_token",
                             return_value=(self.browser_token("another-user"), SHA)), \
                patch.object(subprocess, "run") as run:
            with self.assertRaisesRegex(cutover.CutoverBlocked, "confirmed Keycloak subject"):
                cutover.verify_browser_access(self.membership_rows, "ai-test", 18092)
            run.assert_not_called()

    def test_denied_project_ids_are_not_interpolated_into_read_only_sql(self):
        with patch("builtins.input", side_effect=[UUID, "visible", "restricted' OR '1'='1"]), \
                patch.object(cutover, "operator_token") as login:
            with self.assertRaisesRegex(cutover.CutoverBlocked, "two distinct existing project slugs"):
                cutover.verify_browser_access(
                    lambda _: self.fail("SQL must not run"), "ai-test", 18092,
                )
            login.assert_not_called()

    @staticmethod
    def browser_token(subject=UUID):
        payload = base64.urlsafe_b64encode(
            json.dumps({"iss": cutover.ISSUER, "sub": subject}).encode(),
        )
        return "header." + payload.decode().rstrip("=") + ".signature"

    @staticmethod
    def membership_rows(_):
        return [
            "visible|bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb|t",
            "restricted|cccccccc-cccc-cccc-cccc-cccccccccccc|f",
        ]


class ProspectiveBaselineConfigurationTest(unittest.TestCase):
    def test_consumption_requires_same_backup_set_bytes_and_verified_manifest(self):
        recovery = Mock(spec=["verify_file", "assert_restore_inventory"])
        recovery.verify_file.return_value = {
            "installationId": INSTALLATION, "backupSetId": UUID,
            "consistency": {"mode": "all-compose-services-stopped; PostgreSQL cleanly stopped",
                            "writersVerifiedStopped": True},
        }
        args = (self.root, self.root / "backup.age", self.root / "key", INSTALLATION)
        with patch.object(cutover, "sibling", return_value=recovery), \
                patch.object(cutover, "backup_digest", return_value=SHA) as digest:
            expected = cutover._baseline_protection(*args)[1:]
            cutover._baseline_protection(*args, expected=expected)
            for index in range(3):
                different = list(expected)
                different[index] = SHA_B
                with self.assertRaisesRegex(cutover.CutoverBlocked, "protection changed"):
                    cutover._baseline_protection(*args, expected=tuple(different))
            digest.side_effect = [SHA, SHA_B]
            with self.assertRaisesRegex(cutover.CutoverBlocked, "digest is invalid"):
                cutover._baseline_protection(*args, expected=expected)
            self.assertEqual(recovery.verify_file.call_count, 6)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        for name in cutover.BASELINE_REQUIRED_CONFIGURATION:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("DATABASE_PASSWORD=low-entropy-secret\n" if name == ".env"
                            else f"configuration:{name}\n", encoding="utf-8")
            if name.startswith("secrets/"):
                path.chmod(0o600)
        self.secret = "f" * 64
        service_names = tuple(cutover.BASELINE_RUNTIME_ENVIRONMENT)
        self.rows = {name: {"ID": f"{index + 1:064x}"}
                     for index, name in enumerate(service_names)}
        self.environments = {
            "core": ["SPRING_PROFILES_ACTIVE=standalone", "DB_PASSWORD=low-entropy-secret"],
            "postgres": ["POSTGRES_USER=devlog_bootstrap",
                         "POSTGRES_PASSWORD_FILE=/run/secrets/postgres-bootstrap"],
            "keycloak": ["KC_DB=postgres", "KC_BOOTSTRAP_ADMIN_PASSWORD=low-entropy-secret"],
            "ai-engine": ["LLM_PROVIDER=", "LLM_API_KEY=low-entropy-secret"],
            "frontend": [],
        }

        def fake_run(argv, **kwargs):
            container = argv[-1]
            service = next(name for name, row in self.rows.items() if row["ID"] == container)
            return subprocess.CompletedProcess(argv, 0, json.dumps(self.environments[service]).encode(), b"")

        patcher = patch.object(cutover.subprocess, "run", side_effect=fake_run)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.temporary.cleanup)

    def test_observation_is_canonical_and_does_not_emit_low_entropy_secrets(self):
        first = cutover._baseline_configuration_observation(self.root, self.rows, self.secret)
        second = cutover._baseline_configuration_observation(
            self.root, dict(reversed(list(self.rows.items()))), self.secret)
        self.assertEqual(first, second)
        self.assertNotIn("low-entropy-secret", first)
        self.assertNotIn("DATABASE_PASSWORD=", first)
        observation = json.loads(first)
        self.assertEqual("1", observation["schemaVersion"])
        self.assertEqual(cutover.BASELINE_CONFIG_SCHEMA, observation["observationSchema"])
        identities = [member["memberId"] for member in observation["members"]]
        self.assertEqual(sorted(identities), identities)
        self.assertTrue(all(member["source"] and member["precedence"]
                            for member in observation["members"]))
        secret_member = next(member for member in observation["members"]
                             if member["memberId"] == "container-env:core:DB_PASSWORD")
        self.assertEqual("HMAC-SHA256", secret_member["commitmentKind"])
        self.assertNotEqual(cutover.hashlib.sha256(b"low-entropy-secret").hexdigest(),
                            secret_member["commitment"])

    def test_observation_binds_configuration_files_and_effective_environment(self):
        original = cutover._baseline_configuration_observation(self.root, self.rows, self.secret)
        (self.root / ".env").write_text("DATABASE_PASSWORD=different\n", encoding="utf-8")
        changed_file = cutover._baseline_configuration_observation(self.root, self.rows, self.secret)
        self.assertNotEqual(original, changed_file)
        self.environments["core"][0] = "SPRING_PROFILES_ACTIVE=prod"
        changed_runtime = cutover._baseline_configuration_observation(self.root, self.rows, self.secret)
        self.assertNotEqual(changed_file, changed_runtime)

    def test_observation_accepts_and_binds_what_the_pinned_images_set_themselves(self):
        """Docker reports the image's own variables too; these are the names in the released images."""
        self.environments["keycloak"] += ["PATH=/usr/bin", "LANG=en_US.UTF-8", "KC_RUN_IN_CONTAINER=true"]
        self.environments["postgres"] += ["GOSU_VERSION=1", "PG_MAJOR=17", "PG_VERSION=17", "PGDATA=/data"]
        first = cutover._baseline_configuration_observation(self.root, self.rows, self.secret)
        member = next(item for item in json.loads(first)["members"]
                      if item["memberId"] == "container-env:keycloak:KC_RUN_IN_CONTAINER")
        self.assertEqual((member["source"], member["present"]),
                         ("image:keycloak.environment.KC_RUN_IN_CONTAINER", True))
        self.environments["keycloak"][-1] = "KC_RUN_IN_CONTAINER=false"
        self.assertNotEqual(first, cutover._baseline_configuration_observation(self.root, self.rows, self.secret))

    def test_observation_still_refuses_unknown_configuration(self):
        for service, entry in (("keycloak", "KC_FEATURES=preview"), ("core", "KC_RUN_IN_CONTAINER=true"),
                               ("postgres", "POSTGRES_INITDB_ARGS=x"), ("frontend", "DEVLOG_UNKNOWN=x")):
            self.environments[service].append(entry)
            with self.subTest(service=service, entry=entry), \
                    self.assertRaisesRegex(cutover.CutoverBlocked, "unsupported application configuration"):
                cutover._baseline_configuration_observation(self.root, self.rows, self.secret)
            self.environments[service].pop()

    def test_observation_refuses_unsafe_secret_permissions(self):
        (self.root / "secrets" / "devlog-db").chmod(0o644)
        with self.assertRaises(cutover.CutoverBlocked):
            cutover._baseline_configuration_observation(self.root, self.rows, self.secret)


class SuccessorTransitionAndSelectedManagerTipTest(unittest.TestCase):
    def test_successor_mac_binds_transition_and_application_identity(self):
        installation = "devlog-0123456789abcdef"
        base = cutover._baseline_successor_evidence_mac(
            installation, "a" * 64, "4" * 64, "5" * 64, "6" * 64, "b" * 64, "7" * 64, "8" * 64,
            "9" * 64, "1" * 64, application_transition="9" * 64)
        self.assertRegex(base, r"^[0-9a-f]{64}$")
        other_transition = cutover._baseline_successor_evidence_mac(
            installation, "a" * 64, "4" * 64, "5" * 64, "6" * 64, "b" * 64, "7" * 64, "8" * 64,
            "3" * 64, "1" * 64, application_transition="9" * 64)
        other_application = cutover._baseline_successor_evidence_mac(
            installation, "a" * 64, "4" * 64, "5" * 64, "6" * 64, "b" * 64, "7" * 64, "8" * 64,
            "9" * 64, "1" * 64, application_transition="3" * 64)
        omitted_application = cutover._baseline_successor_evidence_mac(
            installation, "a" * 64, "4" * 64, "5" * 64, "6" * 64, "b" * 64, "7" * 64, "8" * 64,
            "9" * 64, "1" * 64)
        self.assertNotEqual(base, other_transition)
        self.assertNotEqual(base, other_application)
        self.assertNotEqual(base, omitted_application)

    def test_owner_selected_manager_tip_is_nine_fields_bound_to_live_state(self):
        import hashlib
        from unittest.mock import patch

        observation = '{"members":[]}'
        active = {"operationsDigest": "4" * 64, "candidateDigest": "5" * 64, "releaseDigest": "6" * 64,
                  "runtimeSha256": "7" * 64, "stateSha256": "8" * 64, "rows": {}}

        def tip():
            with patch.object(cutover, "sibling", return_value=Mock(has_runtime_binding=Mock(return_value=True))), \
                    patch.object(cutover, "_prospective_baseline_recorded", return_value=True), \
                    patch.object(cutover, "_baseline_runtime_observations", return_value=active), \
                    patch.object(cutover, "_baseline_secret", return_value="1" * 64), \
                    patch.object(cutover, "_baseline_configuration_observation", return_value=observation):
                return cutover._personal_owner_selected_manager_tip(
                    Path("/nonexistent-installation"), "devlog-0123456789abcdef", 9).split("|")

        fields = tip()
        self.assertEqual(len(fields), 9)
        self.assertEqual(fields[:8], [
            "devlog-0123456789abcdef", "4" * 64, "5" * 64, "6" * 64, cutover.BASELINE_CONFIG_SCHEMA,
            hashlib.sha256(observation.encode("utf-8")).hexdigest(), "7" * 64, "8" * 64])
        self.assertRegex(fields[8], r"^[0-9a-f]{64}$")
        active["stateSha256"] = "9" * 64
        self.assertNotEqual(fields[8], tip()[8])



class OwnerRecoveryOperationTest(unittest.TestCase):
    """Each owner operation on the retained source has its own identifier, checked against Core's state."""

    FENCE = "aaaaaaaa-1111-4111-8111-111111111111"
    OPERATION = "22222222-2222-4222-8222-222222222222"
    HUMAN = "33333333-3333-4333-8333-333333333333"
    PROJECT_ID = "44444444-4444-4444-8444-444444444444"
    AUTHORIZATION = "55555555-5555-4555-8555-555555555555"

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        (self.root / ".active-release").write_text(SHA + "\n")

    def run_mode(self, mode, core, *, recovery=OPERATION, enrollments=({},), source=True):
        """Drive the whole command; `core` answers each Core call and records its arguments."""
        args = cutover.Namespace(
            mode=mode, root=str(self.root), operation_id=self.FENCE, recovery_operation_id=recovery,
            subject=self.HUMAN, operator=self.HUMAN, project=self.PROJECT_ID, authorization_id=self.AUTHORIZATION,
            enrollment_mode="LEGACY_EXCEPTIONAL", backup_output=self.root / "backup",
            recovery_identity=self.root / "identity")
        module = Mock()
        module.canonical_root.return_value = self.root
        module.owner_manager_mode.return_value = "additive-" + mode
        module.assert_available = Mock()
        module.assert_restore_inventory = Mock()
        module.acquire.side_effect = lambda _: os.open(self.root, os.O_RDONLY)
        module.installation_identity.return_value = INSTALLATION
        module.has_runtime_binding.return_value = False
        module._target_service_rows.return_value = [
            {"State": {"Status": "running", "Health": {"Status": "healthy"}}}] * 5
        module.verify_file.return_value = {"installationId": INSTALLATION, "backupSetId": self.PROJECT_ID}
        record = {"operationId": self.FENCE, "outcome": "FAILED_PRE_BOUNDARY" if source else "SUCCEEDED",
                  "binding": {"installationId": INSTALLATION}}
        self.calls, self.evidence, self.backups, self.said = [], [], 0, []

        def answer(_root, _fd, arguments, _input=b""):
            self.calls.append(arguments)
            return core(arguments)

        def backup(command, **_):
            self.backups += 1
            return subprocess.CompletedProcess(command, 0)

        with patch.object(cutover, "sibling", return_value=module), \
                patch.object(cutover, "verify_installed_guard"), \
                patch.object(cutover, "read_journal", return_value=record), \
                patch.object(cutover, "owner_source", return_value=SHA), \
                patch.object(cutover, "_personal_owner_released_source", return_value=({}, SHA)), \
                patch.object(cutover, "_personal_owner_human"), \
                patch.object(cutover, "_personal_operator_enrollments", side_effect=list(enrollments)), \
                patch.object(cutover, "_personal_owner_verified_backup",
                             return_value=(module.verify_file.return_value, SHA)), \
                patch.object(cutover, "_personal_owner_protection_mac", return_value=SHA), \
                patch.object(cutover, "backup_digest", return_value=SHA), \
                patch.object(cutover, "_challenge", side_effect=lambda text, _: self.said.append(text)), \
                patch.object(cutover, "_personal_owner_proof", return_value="a.b.c"), \
                patch.object(cutover, "_personal_owner_evidence",
                             side_effect=lambda _r, action, operation, details:
                             self.evidence.append((action, operation, details))), \
                patch.object(cutover, "_personal_owner_core", side_effect=answer), \
                patch.object(subprocess, "run", side_effect=backup), \
                patch.object(cutover.sys, "stdout"):
            return cutover.recover_personal_owner(args)

    def core(self, *, state="NOT_FOUND", apply_lost=False):
        """A Core that knows the operation in `state` and may lose the grant before it commits."""
        current = {"state": state}

        def answer(arguments):
            if arguments[0] == "reconcile":
                return f"Recovery state: {current['state']}\n".encode()
            if arguments[0] == "plan":
                return f"Plan digest: {SHA}\n".encode()
            if arguments[0] == "authorize":
                current["state"] = "ISSUED"
                return (f"authorization={self.AUTHORIZATION}\noperation={arguments[8]}\n"
                        f"expires={NOW}\ndigest={SHA}\ncapability={'c' * 43}\n").encode()
            if arguments[0] == "apply" and apply_lost:
                raise cutover.CutoverBlocked("Core refused the protected personal ownership operation")
            return b"done\n"
        return answer

    def test_a_changing_operation_needs_its_own_identifier(self):
        for mode in ("enroll", "apply", "revoke-operator"):
            for recovery in (None, "not-a-uuid", self.FENCE, self.FENCE.upper()):
                with self.subTest(mode=mode, recovery=recovery), \
                        self.assertRaisesRegex(cutover.CutoverBlocked, "--recovery-operation-id"):
                    self.run_mode(mode, self.core(), recovery=recovery)
                self.assertEqual((self.calls, self.backups), ([], 0))

    def test_core_and_evidence_receive_the_new_identifier_and_the_source_operation(self):
        self.run_mode("apply", self.core())
        authorize, apply = (next(c for c in self.calls if c[0] == name) for name in ("authorize", "apply"))
        self.assertEqual((authorize[8], apply[3]), (self.OPERATION, self.OPERATION))
        self.assertEqual([action for action, _, _ in self.evidence], ["INTENT", "AUTHORIZED", "APPLIED"])
        for _, operation, details in self.evidence:
            self.assertEqual((operation, details["sourceOperationId"]), (self.OPERATION, self.FENCE))

    def test_a_used_grant_identifier_is_refused_before_the_services_stop(self):
        for state in ("ISSUED", "REVOKED", "CONSUMED", "APPLIED"):
            with self.subTest(state=state), self.assertRaisesRegex(cutover.CutoverBlocked, f"already {state}"):
                self.run_mode("apply", self.core(state=state))
            self.assertEqual((self.backups, [c[0] for c in self.calls]), (0, ["reconcile"]))

    def test_an_uncommitted_grant_is_revoked_and_nothing_is_reported_as_applied(self):
        with self.assertRaisesRegex(cutover.CutoverBlocked, "unused authority was revoked"):
            self.run_mode("apply", self.core(apply_lost=True))
        self.assertEqual(self.calls[-1][:3], ["revoke-authorization", INSTALLATION, self.AUTHORIZATION])
        self.assertEqual([action for action, _, _ in self.evidence], ["INTENT", "AUTHORIZED", "REVOKED"])

    def test_enrollment_succeeds_only_when_its_own_enrollment_is_active(self):
        core = self.core()
        self.assertEqual(self.run_mode("enroll", core, enrollments=({}, {self.OPERATION: "ACTIVE"})), 0)
        self.assertEqual(self.calls[0][-1], self.OPERATION)
        # Core replays a known identifier without saying that the enrollment was revoked.
        with self.assertRaisesRegex(cutover.CutoverBlocked, "was revoked"):
            self.run_mode("enroll", core, enrollments=({self.OPERATION: "REVOKED"},))
        self.assertEqual((self.backups, self.calls), (0, []))
        with self.assertRaisesRegex(cutover.CutoverBlocked, "not active"):
            self.run_mode("enroll", core, enrollments=({}, {self.OPERATION: "REVOKED"}))
        self.assertEqual(self.evidence, [])

    def test_operator_revocation_succeeds_only_when_no_enrollment_stays_active(self):
        revoked = {self.FENCE: "REVOKED"}
        self.assertEqual(self.run_mode("revoke-operator", self.core(), enrollments=(revoked,)), 0)
        self.assertEqual(self.calls[0][-1], self.OPERATION)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "still active"):
            self.run_mode("revoke-operator", self.core(), enrollments=({**revoked, self.OPERATION: "ACTIVE"},))
        self.assertEqual(self.evidence, [])

    def test_reconcile_reads_the_named_operation_or_the_original_one(self):
        for recovery, expected in ((self.OPERATION, self.OPERATION), (None, self.FENCE)):
            self.assertEqual(self.run_mode("reconcile", self.core(), recovery=recovery), 0)
            self.assertEqual(self.calls, [["reconcile", INSTALLATION, expected]])

    def test_a_released_installation_keeps_its_single_identifier(self):
        with self.assertRaisesRegex(cutover.CutoverBlocked, "retained source"):
            self.run_mode("revoke-operator", self.core(), source=False)
        self.assertEqual(self.run_mode("revoke-operator", self.core(), recovery=None, source=False), 0)
        self.assertEqual(self.calls[0][-1], self.FENCE)
        self.assertNotIn("sourceOperationId", self.evidence[0][2])

    def test_enrollment_states_are_read_strictly_and_read_only(self):
        module = Mock()
        module.verify_container_identity.return_value = {"postgres": "db"}
        def read(output, subject=self.HUMAN):
            with patch.object(cutover, "sibling", return_value=module), \
                    patch.object(cutover, "docker", return_value=output) as docker:
                states = cutover._personal_operator_enrollments(self.root, INSTALLATION, subject)
            self.assertIn("default_transaction_read_only=on", " ".join(docker.call_args.args))
            return states
        self.assertEqual(read(b""), {})
        self.assertEqual(read(f"{self.FENCE} REVOKED\n{self.OPERATION} ACTIVE\n".encode()),
                         {self.FENCE: "REVOKED", self.OPERATION: "ACTIVE"})
        for malformed in (b"1\n", f"{self.FENCE} OTHER\n".encode()):
            with self.assertRaisesRegex(cutover.CutoverBlocked, "malformed"):
                read(malformed)
        with self.assertRaises(cutover.CutoverBlocked):
            read(b"", subject="x' OR '1'='1")


class OwnerStdinContractTest(unittest.TestCase):
    """ADR-093 D1/D2: protected owner stdin order and the empty-tip rule that Core reads."""

    def test_owner_stdin_places_tip_last_and_empty_tip_is_an_empty_line(self):
        self.assertEqual(cutover._personal_owner_stdin(["beneficiary", "operator", "mac"], "tip"),
                         b"beneficiary\noperator\nmac\ntip\n")
        self.assertEqual(cutover._personal_owner_stdin(["beneficiary", "operator", "mac"], ""),
                         b"beneficiary\noperator\nmac\n\n")

    def test_tip_is_empty_without_recorded_baseline_and_never_reads_runtime_state(self):
        with patch.object(cutover, "sibling", return_value=Mock(has_runtime_binding=Mock(return_value=True))), \
                patch.object(cutover, "_prospective_baseline_recorded", return_value=False), \
                patch.object(cutover, "_baseline_runtime_observations") as observations:
            tip = cutover._personal_owner_selected_manager_tip(Path("/unused"), "devlog-0123456789abcdef", 9)
        self.assertEqual(tip, "")
        observations.assert_not_called()

    def test_a_source_without_a_released_runtime_never_asks_its_guarded_database(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(cutover.subprocess, "run") as run:
            tip = cutover._personal_owner_selected_manager_tip(Path(directory), "devlog-0123456789abcdef", 9)
        self.assertEqual(tip, "")
        run.assert_not_called()

    def test_baseline_state_query_is_strict_about_its_output(self):
        def run(stdout, returncode=0):
            return subprocess.CompletedProcess([], returncode, stdout, b"")

        with patch.object(cutover.subprocess, "run", return_value=run(b"t\n")):
            self.assertTrue(cutover._prospective_baseline_recorded(Path("/unused"), "devlog-0123456789abcdef", 9))
        with patch.object(cutover.subprocess, "run", return_value=run(b"f\n")):
            self.assertFalse(cutover._prospective_baseline_recorded(Path("/unused"), "devlog-0123456789abcdef", 9))
        # The table exists, but no baseline is recorded.
        with patch.object(cutover.subprocess, "run", side_effect=[run(b"t\n"), run(b"f\n")]):
            self.assertFalse(cutover._prospective_baseline_recorded(Path("/unused"), "devlog-0123456789abcdef", 9))
        with patch.object(cutover.subprocess, "run", return_value=run(b"yes\n")), \
                self.assertRaisesRegex(cutover.CutoverBlocked, "malformed"):
            cutover._prospective_baseline_recorded(Path("/unused"), "devlog-0123456789abcdef", 9)
        with patch.object(cutover.subprocess, "run", return_value=run(b"", 1)), \
                self.assertRaisesRegex(cutover.CutoverBlocked, "malformed"):
            cutover._prospective_baseline_recorded(Path("/unused"), "devlog-0123456789abcdef", 9)
        with self.assertRaisesRegex(cutover.CutoverBlocked, "identity is malformed"):
            cutover._prospective_baseline_recorded(Path("/unused"), "devlog-0123'; DROP", 9)

    @unittest.skipUnless(shutil.which("docker") and not subprocess.run(
        ["docker", "image", "inspect", "postgres:17"], capture_output=True).returncode,
        "postgres:17 is not available locally")
    def test_baseline_state_query_against_postgresql(self):
        name = f"devlog-baseline-query-{uuid.uuid4().hex[:12]}"
        subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "--network", "none",
                        "--tmpfs", "/var/lib/postgresql/data", "-e", "POSTGRES_HOST_AUTH_METHOD=trust",
                        "-e", "POSTGRES_USER=devlog_bootstrap", "-e", "POSTGRES_DB=devlog_ai", "postgres:17"],
                       check=True, capture_output=True, timeout=60)
        self.addCleanup(subprocess.run, ["docker", "rm", "-f", name], capture_output=True)

        def sql(statement):
            return subprocess.run(["docker", "exec", name, "psql", "-X", "-h", "127.0.0.1", "-U", "devlog_bootstrap",
                                   "-d", "devlog_ai", "-c", statement], capture_output=True).returncode == 0

        deadline = time.monotonic() + 60
        while not sql("SELECT 1"):
            self.assertLess(time.monotonic(), deadline, "PostgreSQL did not start")
            time.sleep(0.25)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "compose.sh").write_text(f'#!/bin/sh\nshift 3\nexec docker exec {name} "$@"\n')
            (root / "compose.sh").chmod(0o700)
            with open(os.devnull, "rb") as descriptor:
                def recorded():
                    return cutover._prospective_baseline_recorded(
                        root, "devlog-0123456789abcdef", descriptor.fileno())
                self.assertIs(recorded(), False)  # before V110 there is no such table
                self.assertTrue(sql("CREATE TABLE prospective_installation_baselines (installation_id text)"))
                self.assertIs(recorded(), False)
                self.assertTrue(sql("INSERT INTO prospective_installation_baselines VALUES ('devlog-fedcba9876543210')"))
                self.assertIs(recorded(), False)
                self.assertTrue(sql("INSERT INTO prospective_installation_baselines VALUES ('devlog-0123456789abcdef')"))
                self.assertIs(recorded(), True)


class MigrationDigestVectorTest(unittest.TestCase):
    """ADR-093 D13 residual B: the Operations Flyway digest is pinned to the vector Core verifies (ApplicationTransitionContentTest)."""

    HISTORY = "1:-1234567:true\n2:42:true\n110:987654321:true\n111:-7:true"
    VECTOR = "d4bde157547f4f39f0d2981208a29520fce09e67ef7beaa0daffc5764ce2d06a"

    def test_operations_flyway_digest_matches_the_core_vector(self):
        completed = subprocess.CompletedProcess([], 0, stdout=self.HISTORY.encode("utf-8"), stderr=b"")
        with patch.object(cutover.subprocess, "run", return_value=completed):
            digest = cutover._baseline_migration_fingerprint(Path("/unused"), "a" * 12)
        self.assertEqual(self.VECTOR, digest)

    def test_unsuccessful_history_is_refused_before_a_digest_is_produced(self):
        completed = subprocess.CompletedProcess([], 0, stdout=b"1:1:false", stderr=b"")
        with patch.object(cutover.subprocess, "run", return_value=completed):
            with self.assertRaises(cutover.CutoverBlocked):
                cutover._baseline_migration_fingerprint(Path("/unused"), "a" * 12)


if __name__ == "__main__":
    unittest.main()
