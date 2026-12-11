#!/usr/bin/env python3
"""Story 0297 recovery: supported reconciliation of an UNKNOWN cutover.

Covers the read-only assessment, the statement bound to its digest, tooling
adoption from a verified release, preservation of the uncertain journal, and the
resumed operational start. Docker-facing helpers are replaced at their seams;
the disposable end-to-end transition is exercised separately on real Docker.
"""

import base64
import hashlib
import io
import json
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import historical_migration as migration
import test_historical_workflow as workflow
from test_historical_workflow import INSTALLATION, _ContextStack

HERE = Path(__file__).resolve().parent
PAST = "2026-01-01T00:00:00.000000000Z"
PAST_STOP = "2026-01-01T00:05:00.000000000Z"
OPERATIONAL_FILES = ("/r/compose.yaml",)


def recovery_files(target: Path, digest: str) -> set[str]:
    return {str(target / "releases" / digest / "compose-maintenance.yaml"),
            str(target / "recovery.override.yaml")}


def fenced_rows(config_files, *, created=PAST, started=PAST, finished=PAST_STOP,
                running=False, restart="no", networks=None):
    rows = []
    for index, service in enumerate(sorted(migration.OPERATIONAL_SERVICES)):
        rows.append({
            "Id": f"{index:064x}",
            "Created": created,
            "Image": "sha256:" + "9" * 64,
            "Config": {"Labels": {
                "com.docker.compose.service": service,
                "com.docker.compose.project": INSTALLATION,
                "com.docker.compose.project.config_files": ",".join(sorted(config_files)),
            }},
            "State": {"Running": running, "Restarting": False, "StartedAt": started,
                      "FinishedAt": finished, "ExitCode": 0},
            "HostConfig": {"RestartPolicy": {"Name": restart}},
            "NetworkSettings": {"Networks": networks or {}},
        })
    return rows


CLEAN_DATA = {
    "clusterState": "shut down", "latestCheckpointLocation": "0/1A2B3C4",
    "latestCheckpointRedoLocation": "0/1A2B3C4",
    "latestCheckpointTime": "Thu Jan  1 00:05:00 2026", "systemIdentifier": "1",
    "shutdownCheckpointBuffers": 0,
}


def tooling_release(directory: Path, replaced: dict | None = None) -> str:
    """A release directory whose deployment-manager carries the executing helpers."""
    directory.mkdir(parents=True)
    members = {path: (HERE / name).read_bytes() for path, name in migration._EXECUTING_TOOLING.items()}
    members.update(replaced or {})
    inventory = {"schemaVersion": 1, "files": [
        {"path": path, "sha256": hashlib.sha256(data).hexdigest()}
        for path, data in sorted(members.items())
    ]}
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, data in [("manager-inventory.json", json.dumps(inventory).encode()),
                           *sorted(members.items())]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    asset = "devlog-deploy-v0.0.0-test.tar.gz"
    (directory / asset).write_bytes(buffer.getvalue())
    manifest = json.dumps({"artifacts": {"deploymentManager": {
        "asset": asset, "sha256": hashlib.sha256(buffer.getvalue()).hexdigest()}}}).encode()
    (directory / "release-manifest.json").write_bytes(manifest)
    return hashlib.sha256(manifest).hexdigest()


class PureClassificationTest(unittest.TestCase):
    VALIDATED = migration._docker_time_ns("2026-01-01T00:01:00Z")
    FAILED = migration._docker_time_ns("2026-01-01T00:06:00Z")
    FILES = {"/t/releases/x/compose-maintenance.yaml", "/t/recovery.override.yaml"}

    def classify(self, rows):
        return migration.classify_reconciliation_containers(
            rows, INSTALLATION, self.FILES, self.VALIDATED, self.FAILED)

    def test_fenced_validated_containers_are_accepted(self):
        blockers, summary = self.classify(fenced_rows(self.FILES))
        self.assertEqual(blockers, [])
        self.assertEqual(set(summary), migration.OPERATIONAL_SERVICES)

    def test_any_sign_of_an_operational_start_is_a_blocker(self):
        cases = {
            "not stopped": fenced_rows(self.FILES, running=True),
            "automatic restart": fenced_rows(self.FILES, restart="unless-stopped"),
            "still attached": fenced_rows(self.FILES, networks={f"{INSTALLATION}_default": {}}),
            "recovery-safe Compose files": fenced_rows(set(OPERATIONAL_FILES)),
            "after target validation": fenced_rows(self.FILES, created="2026-01-01T00:02:00Z"),
            "stop time": fenced_rows(self.FILES, finished="2026-01-01T00:07:00Z"),
        }
        for expected, rows in cases.items():
            with self.subTest(expected):
                blockers, _ = self.classify(rows)
                self.assertTrue(any(expected in blocker for blocker in blockers), blockers)

    def test_missing_or_foreign_services_are_blockers(self):
        rows = fenced_rows(self.FILES)
        blockers, _ = self.classify(rows[:-1])
        self.assertIn("target services are not exactly the closed set", blockers)
        rows[0]["Config"]["Labels"]["com.docker.compose.project"] = "devlog-other"
        blockers, _ = self.classify(rows)
        self.assertTrue(any("foreign ownership" in blocker for blocker in blockers))

    def test_data_state_requires_a_clean_shutdown_before_the_failure(self):
        self.assertEqual(migration.classify_data_state(CLEAN_DATA, self.FAILED), ([], "NONE_EVIDENCED"))
        blockers, _ = migration.classify_data_state(
            {**CLEAN_DATA, "clusterState": "in production"}, self.FAILED)
        self.assertIn("target database was not cleanly shut down", blockers)
        blockers, _ = migration.classify_data_state(
            {**CLEAN_DATA, "latestCheckpointTime": "Thu Jan  1 00:09:00 2026"}, self.FAILED)
        self.assertIn("target database has a checkpoint after the recorded failure", blockers)
        self.assertEqual(migration.classify_data_state(
            {**CLEAN_DATA, "shutdownCheckpointBuffers": 12}, self.FAILED)[1], "POSSIBLE")
        self.assertEqual(migration.classify_data_state(
            {**CLEAN_DATA, "shutdownCheckpointBuffers": None}, self.FAILED)[1], "NOT_DETERMINED")

    def test_control_data_and_shutdown_checkpoint_are_parsed(self):
        parsed = migration.parse_controldata(
            "pg_control version number:            1700\n"
            "Database system identifier:           7449\n"
            "Database cluster state:               shut down\n"
            "Latest checkpoint location:           0/3000028\n"
            "Latest checkpoint's REDO location:    0/3000028\n"
            "Time of latest checkpoint:            Thu Dec 11 03:45:52 2026\n")
        self.assertEqual(parsed["clusterState"], "shut down")
        self.assertEqual(parsed["latestCheckpointLocation"], "0/3000028")
        self.assertIsNotNone(migration._controldata_time_ns(parsed["latestCheckpointTime"]))
        log = ("LOG:  checkpoint complete: wrote 7 buffers (0.0%)\n"
               "LOG:  received fast shutdown request\nLOG:  shutting down\n"
               "LOG:  checkpoint starting: shutdown immediate\n"
               "LOG:  checkpoint complete: wrote 0 buffers (0.0%)\n"
               "LOG:  database system is shut down\n")
        self.assertEqual(migration.shutdown_checkpoint_buffers(log), 0)
        self.assertIsNone(migration.shutdown_checkpoint_buffers("LOG: ready to accept connections"))

    def test_docker_timestamps_are_parsed_and_unset_values_rejected(self):
        self.assertEqual(migration._docker_time_ns("2026-01-01T00:00:00.5Z") % 10**9, 500_000_000)
        self.assertIsNone(migration._docker_time_ns("0001-01-01T00:00:00Z"))
        self.assertIsNone(migration._docker_time_ns("yesterday"))


class ReconciliationWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.helper = workflow.HealthAndCutoverTest()
        self.helper._cleanups = []
        self.addCleanup(self.helper.doCleanups)
        self.target, self.operation = self.helper.authorized_for_release()
        self.digest = (self.target / ".active-release").read_text().strip()
        (self.target / "recovery.override.yaml").write_text("services: {}\n")
        # The target still runs the previous release's helpers.
        for name in migration._TARGET_INSTALLED_TOOLING:
            content = (HERE / name).read_bytes() + b"\n# previous release\n"
            (self.target / name).write_bytes(content)
        release_parent = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, release_parent, True)
        self.release = release_parent / "tooling"
        self.tooling_sha = tooling_release(self.release)
        with self.helper.release_mocks(reconcile=mock.patch.object(
                migration, "_reconcile_operational_network",
                side_effect=migration.MigrationBlocked("operational target startup failed"))):
            with self.assertRaises(migration.MigrationBlocked):
                migration.release_historical_target(self.target, self.operation, self.release_statement)
        self.unknown_journal = (self.target / migration.OPERATION_RECORD_NAME).read_bytes()

    @property
    def release_statement(self):
        return f"{migration.RELEASE_PREFIX} operation={self.operation}"

    def docker_state(self, **overrides):
        values = {
            "validate_descriptor": mock.patch.object(migration, "validate_descriptor", side_effect=lambda d: d),
            "collect_descriptor": mock.patch.object(migration, "collect_descriptor", return_value={}),
            "verify_stopped": mock.patch.object(migration, "verify_stopped"),
            "target": mock.patch.object(migration, "_target_installation", return_value=(INSTALLATION, {})),
            "runtime": mock.patch.object(migration, "verified_release_provenance",
                                         return_value={"selectedReleaseManifestSha256": self.digest}),
            "networks": mock.patch.object(migration, "_target_networks", return_value=[]),
            "volumes": mock.patch.object(migration, "_verify_target_volume_ownership"),
            "rows": mock.patch.object(migration, "_target_service_rows",
                                      return_value=fenced_rows(recovery_files(self.target, self.digest))),
            "data": mock.patch.object(migration, "_postgres_data_state", return_value=dict(CLEAN_DATA)),
            "window": mock.patch.object(migration, "_volumes_modified_after_validation", return_value=0),
            "layers": mock.patch.object(migration, "_container_data_path_changes", return_value=[]),
        }
        values.update(overrides)
        return _ContextStack(values)

    def reconcile(self, statement=None):
        return migration.reconcile_historical_operation(
            self.target, self.operation, self.release, self.tooling_sha, statement)

    def evidence(self, name):
        return self.target / migration.EVIDENCE_DIRECTORY / self.operation / name

    def test_assessment_is_read_only_and_binds_a_statement_to_its_digest(self):
        helpers = {name: (self.target / name).read_bytes() for name in migration._TARGET_INSTALLED_TOOLING}
        with self.docker_state():
            result = self.reconcile()
        self.assertFalse(result["mutated"])
        assessment = result["assessment"]
        self.assertEqual(assessment["verdict"], "RECONCILABLE", assessment["blockers"])
        self.assertEqual(assessment["postBoundaryWriteEvidence"], "NONE_EVIDENCED")
        self.assertTrue(assessment["absenceOfEvidenceIsNotProof"])
        self.assertEqual(sorted(assessment["tooling"]["toAdopt"]), sorted(migration._TARGET_INSTALLED_TOOLING))
        self.assertEqual(result["authorizationStatement"],
                         f"{migration.RECONCILE_PREFIX} operation={self.operation} target={INSTALLATION} "
                         f"decision={migration.RECONCILE_DECISION} assessment={assessment['assessmentSha256']}")
        self.assertEqual((self.target / migration.OPERATION_RECORD_NAME).read_bytes(), self.unknown_journal)
        self.assertEqual({name: (self.target / name).read_bytes() for name in helpers}, helpers)
        self.assertFalse((self.target / "releases" / self.tooling_sha).exists())
        with self.docker_state():
            self.assertEqual(self.reconcile()["assessment"]["assessmentSha256"], assessment["assessmentSha256"])

    def test_wrong_or_stale_statement_changes_nothing(self):
        with self.docker_state():
            statement = self.reconcile()["authorizationStatement"]
        stale = statement[:-4] + "0000"
        with self.docker_state():
            with self.assertRaisesRegex(migration.MigrationBlocked, "exact assessment"):
                self.reconcile(stale)
        # A changed installation produces a different assessment, so the old statement fails.
        with self.docker_state(data=mock.patch.object(
                migration, "_postgres_data_state",
                return_value={**CLEAN_DATA, "shutdownCheckpointBuffers": 3})):
            with self.assertRaisesRegex(migration.MigrationBlocked, "exact assessment"):
                self.reconcile(statement)
        self.assertEqual((self.target / migration.OPERATION_RECORD_NAME).read_bytes(), self.unknown_journal)
        self.assertEqual(list(self.target.glob(".historical-migration.*.json")), [])

    def test_blocked_assessment_cannot_be_authorized(self):
        with self.docker_state(networks=mock.patch.object(
                migration, "_target_networks", return_value=[f"{INSTALLATION}_default"])):
            result = self.reconcile()
            self.assertEqual(result["assessment"]["verdict"], "NOT_RECONCILABLE")
            self.assertIsNone(result["authorizationStatement"])
            with self.assertRaisesRegex(migration.MigrationBlocked, "not reconcilable"):
                self.reconcile("anything")
        self.assertEqual((self.target / migration.OPERATION_RECORD_NAME).read_bytes(), self.unknown_journal)

    def test_only_an_unknown_post_boundary_cutover_is_supported(self):
        record = migration.read_operation_record(self.target)
        record["outcome"] = "INTERRUPTED"
        migration.write_operation_record(self.target, record)
        with self.docker_state():
            with self.assertRaisesRegex(migration.MigrationBlocked, "supports only"):
                self.reconcile()

    def test_executing_tooling_that_is_not_the_selected_release_is_refused(self):
        other = self.release.parent / "other"
        sha = tooling_release(other, {"tools/standalone/historical_migration.py": b"# another release\n"})
        with self.docker_state():
            with self.assertRaisesRegex(migration.MigrationBlocked, "not the selected release"):
                migration.reconcile_historical_operation(self.target, self.operation, other, sha)

    def test_authorized_reconciliation_preserves_history_and_resume_completes(self):
        previous = {name: (self.target / name).read_bytes() for name in migration._TARGET_INSTALLED_TOOLING}
        with self.docker_state():
            statement = self.reconcile()["authorizationStatement"]
            result = self.reconcile(statement)
        self.assertEqual(result["result"], "OPERATION_RECONCILED_FOR_RESUME")
        self.assertFalse(result["targetStarted"])
        record = migration.read_operation_record(self.target)
        self.assertEqual((record["outcome"], record["lastProvenStage"], record["writeBoundary"]),
                         ("IN_PROGRESS", "CUTOVER_AUTHORIZED", "NEW_AUTHORITATIVE_TARGET_WRITE"))
        self.assertEqual(record["reconciliationSha256"], result["reconciliationSha256"])
        archive = self.target / result["previousJournalArchive"]
        self.assertEqual(archive.read_bytes(), self.unknown_journal)
        for name, path in migration._TARGET_INSTALLED_TOOLING.items():
            self.assertEqual((self.target / name).read_bytes(), (HERE / name).read_bytes())
        plans = sorted(self.evidence("").glob("tooling-adoption-*.json"))
        self.assertEqual(len(plans), 1)
        plan = migration.read_evidence(self.target, self.operation, plans[0].name)
        restored = {name: base64.b64decode(item["previousBase64"]) for name, item in plan["helpers"].items()}
        self.assertEqual(restored, previous)
        self.assertTrue((self.target / "releases" / self.tooling_sha / "release-manifest.json").is_file())
        self.assertEqual((self.target / ".active-release").read_text().strip(), self.digest)
        # The applied assessment cannot be applied twice.
        with self.docker_state():
            with self.assertRaises(migration.MigrationBlocked):
                self.reconcile(statement)
        with self.helper.release_mocks(resumable=mock.patch.object(
                migration, "_verify_resumable_target")) as mocks:
            released = migration.release_historical_target(self.target, self.operation, self.release_statement)
        self.assertTrue(released["resumedAfterReconciliation"])
        self.assertEqual(mocks["reconcile"].call_args.kwargs, {"resume": True})
        mocks["network"].assert_not_called()
        mocks["membership"].assert_not_called()
        final = migration.read_operation_record(self.target)
        self.assertEqual((final["outcome"], final["lastProvenStage"]), ("SUCCEEDED", "CUTOVER_COMPLETE"))
        self.assertTrue(self.evidence("operational-transition-failure.json").is_file())
        self.assertTrue(json.loads(self.evidence("operational-topology.json").read_text())["resumed"])

    def test_failed_resume_is_unknown_again_with_separate_evidence(self):
        with self.docker_state():
            self.reconcile(self.reconcile()["authorizationStatement"])
        with self.helper.release_mocks(
                resumable=mock.patch.object(migration, "_verify_resumable_target"),
                reconcile=mock.patch.object(migration, "_reconcile_operational_network",
                                            side_effect=migration.MigrationBlocked("startup failed again"))):
            with self.assertRaisesRegex(migration.MigrationBlocked, "again"):
                migration.release_historical_target(self.target, self.operation, self.release_statement)
        record = migration.read_operation_record(self.target)
        self.assertEqual(record["outcome"], "UNKNOWN")
        self.assertIn("reconciliationSha256", record)
        first = json.loads(self.evidence("operational-transition-failure.json").read_text())
        second = json.loads(self.evidence("operational-transition-failure-2.json").read_text())
        self.assertFalse(first["resumed"])
        self.assertTrue(second["resumed"])

    def test_altered_reconciliation_evidence_blocks_the_resume(self):
        with self.docker_state():
            self.reconcile(self.reconcile()["authorizationStatement"])
        evidence = next(self.evidence("").glob("reconciliation-*.json"))
        evidence.chmod(0o600)
        evidence.write_text(evidence.read_text().replace("RESUME_CUTOVER", "RESUME_CUTOVER "))
        with self.helper.release_mocks(resumable=mock.patch.object(
                migration, "_verify_resumable_target")) as mocks:
            with self.assertRaisesRegex(migration.MigrationBlocked, "missing or altered"):
                migration.release_historical_target(self.target, self.operation, self.release_statement)
        mocks["reconcile"].assert_not_called()
        self.assertEqual(migration.read_operation_record(self.target)["outcome"], "IN_PROGRESS")

    def test_inspection_names_the_supported_reconciliation(self):
        report = migration.inspect_operation(self.target)
        self.assertEqual(report["supportedReconciliation"], "reconcile-operation")
        self.assertFalse(report["retryOrRollbackAuthorized"])


    # --- Interruption model: each test interrupts one durable transition and resumes. ---

    def statement(self):
        with self.docker_state():
            return self.reconcile()["authorizationStatement"]

    def apply(self, statement, extra=None):
        with self.docker_state():
            if extra is None:
                return self.reconcile(statement)
            with extra:
                return self.reconcile(statement)

    def crash_after_replacements(self, allowed):
        """Interrupt after `allowed` installed-helper replacements (staging writes are not counted)."""
        real = migration._replace_file_atomically
        calls = {"n": 0}

        def replace(path, content, mode):
            if path.parent != self.target:
                return real(path, content, mode)
            if calls["n"] >= allowed:
                raise RuntimeError("simulated interruption")
            calls["n"] += 1
            return real(path, content, mode)

        return mock.patch.object(migration, "_replace_file_atomically", side_effect=replace)

    def helper_bytes(self):
        return {name: (self.target / name).read_bytes() for name in migration._TARGET_INSTALLED_TOOLING}

    def assert_final_state(self, original_previous):
        for name in migration._TARGET_INSTALLED_TOOLING:
            self.assertEqual((self.target / name).read_bytes(), (HERE / name).read_bytes())
        plans = sorted(self.evidence("").glob("tooling-adoption-*.json"))
        self.assertEqual(len(plans), 1)
        plan = migration.read_evidence(self.target, self.operation, plans[0].name)
        self.assertEqual({k: base64.b64decode(v["previousBase64"]) for k, v in plan["helpers"].items()},
                         original_previous)
        record = migration.read_operation_record(self.target)
        self.assertEqual((record["outcome"], record["lastProvenStage"]), ("IN_PROGRESS", "CUTOVER_AUTHORIZED"))
        self.assertTrue(record["reconciliationSha256"])
        self.assertEqual(len(list(self.evidence("").glob("reconciliation-*.json"))), 1)

    def test_interruption_after_the_plan_and_before_any_helper_change_is_resumable(self):
        original = self.helper_bytes()
        journal = (self.target / migration.OPERATION_RECORD_NAME).read_bytes()
        statement = self.statement()
        with self.assertRaisesRegex(RuntimeError, "simulated"):
            self.apply(statement, self.crash_after_replacements(0))
        self.assertEqual(self.helper_bytes(), original)
        self.assertEqual((self.target / migration.OPERATION_RECORD_NAME).read_bytes(), journal)
        self.assertEqual(len(list(self.evidence("").glob("tooling-adoption-*.json"))), 1)
        self.apply(statement)
        self.assert_final_state({name: original[name] for name in original})

    def test_interruption_between_two_helper_replacements_leaves_a_plan_driven_state(self):
        original = self.helper_bytes()
        statement = self.statement()
        with self.assertRaisesRegex(RuntimeError, "simulated"):
            self.apply(statement, self.crash_after_replacements(1))
        # maintenance.py is the first helper in sorted order: it is selected, recovery.py is not.
        self.assertEqual((self.target / "maintenance.py").read_bytes(), (HERE / "maintenance.py").read_bytes())
        self.assertEqual((self.target / "recovery.py").read_bytes(), original["recovery.py"])
        # The assessment digest does not depend on installed helpers, so the statement still holds.
        self.apply(statement)
        self.assert_final_state(original)

    def test_interruption_after_all_helpers_before_the_evidence_is_resumable(self):
        original = self.helper_bytes()
        statement = self.statement()
        real_write = migration._write_durable_bytes

        def fail_evidence(directory, name, payload):
            if name.startswith("reconciliation-"):
                raise RuntimeError("simulated interruption")
            return real_write(directory, name, payload)

        with self.assertRaisesRegex(RuntimeError, "simulated"):
            self.apply(statement, mock.patch.object(migration, "_write_durable_bytes", side_effect=fail_evidence))
        self.assertEqual(self.helper_bytes(), {k: (HERE / k).read_bytes() for k in original})
        self.assertEqual(list(self.evidence("").glob("reconciliation-*.json")), [])
        self.assertEqual(migration.read_operation_record(self.target)["outcome"], "UNKNOWN")
        self.apply(statement)
        self.assert_final_state(original)

    def test_interruption_after_the_evidence_before_the_journal_reopens_is_resumable(self):
        original = self.helper_bytes()
        statement = self.statement()
        with self.assertRaisesRegex(RuntimeError, "simulated"):
            self.apply(statement, mock.patch.object(
                migration, "write_operation_record", side_effect=RuntimeError("simulated interruption")))
        self.assertEqual(migration.read_operation_record(self.target)["outcome"], "UNKNOWN")
        self.assertEqual(len(list(self.evidence("").glob("reconciliation-*.json"))), 1)
        self.apply(statement)
        self.assert_final_state(original)

    def test_foreign_helper_content_stops_the_resume_without_overwriting_it(self):
        statement = self.statement()
        with self.assertRaisesRegex(RuntimeError, "simulated"):
            self.apply(statement, self.crash_after_replacements(1))
        foreign = b"# edited by hand after the interruption\n"
        (self.target / "recovery.py").write_bytes(foreign)
        with self.assertRaisesRegex(migration.MigrationBlocked, "neither its recorded previous"):
            self.apply(statement)
        self.assertEqual((self.target / "recovery.py").read_bytes(), foreign)
        self.assertEqual((self.target / "maintenance.py").read_bytes(), (HERE / "maintenance.py").read_bytes())
        self.assertEqual(migration.read_operation_record(self.target)["outcome"], "UNKNOWN")

    def test_tampered_adoption_plan_is_refused(self):
        statement = self.statement()
        with self.assertRaisesRegex(RuntimeError, "simulated"):
            self.apply(statement, self.crash_after_replacements(0))
        plan = next(self.evidence("").glob("tooling-adoption-*.json"))
        plan.chmod(0o600)
        document = json.loads(plan.read_text())
        document["helpers"]["recovery.py"]["previousBase64"] = base64.b64encode(b"other").decode()
        plan.write_text(json.dumps(document, sort_keys=True))
        with self.assertRaisesRegex(migration.MigrationBlocked, "inconsistent|unreadable"):
            self.apply(statement)

    def test_post_boundary_volume_writes_are_informational_and_preserved(self):
        # Forward-only: possible or undetermined writes are kept, so they do not block.
        cases = {
            "POSSIBLE": {"window": mock.patch.object(
                migration, "_volumes_modified_after_validation", return_value=458)},
            "NOT_DETERMINED": {"window": mock.patch.object(
                migration, "_volumes_modified_after_validation", return_value=None)},
        }
        for expected, overrides in cases.items():
            with self.subTest(expected), self.docker_state(**overrides):
                result = self.reconcile()
                assessment = result["assessment"]
                self.assertEqual(assessment["verdict"], "RECONCILABLE", assessment["blockers"])
                self.assertEqual(assessment["postBoundaryWriteEvidence"], expected)
                self.assertTrue(assessment["postBoundaryWriteEvidenceIsInformational"])
                self.assertIsNotNone(result["authorizationStatement"])
        statement = result["authorizationStatement"]
        helpers_before = {name: (self.target / name).read_bytes() for name in migration._TARGET_INSTALLED_TOOLING}
        with self.docker_state(**cases["NOT_DETERMINED"]):
            applied = self.reconcile(statement)
        self.assertEqual(applied["result"], "OPERATION_RECONCILED_FOR_RESUME")
        self.assertNotEqual(
            {name: (self.target / name).read_bytes() for name in helpers_before}, helpers_before)

    def test_data_that_a_forward_start_would_discard_or_corrupt_still_blocks(self):
        cases = {
            "would discard": {"layers": mock.patch.object(
                migration, "_container_data_path_changes", return_value=["/data/store.db"])},
            "not cleanly shut down": {"data": mock.patch.object(
                migration, "_postgres_data_state",
                return_value={**CLEAN_DATA, "clusterState": "in production"})},
            "checkpoint after the recorded failure": {"data": mock.patch.object(
                migration, "_postgres_data_state",
                return_value={**CLEAN_DATA, "latestCheckpointTime": "Fri Jan  1 00:00:00 2100"})},
            "historical source": {"verify_stopped": mock.patch.object(
                migration, "verify_stopped", side_effect=migration.MigrationBlocked("source running"))},
        }
        for expected, overrides in cases.items():
            with self.subTest(expected), self.docker_state(**overrides):
                result = self.reconcile()
                self.assertEqual(result["assessment"]["verdict"], "NOT_RECONCILABLE")
                self.assertIsNone(result["authorizationStatement"])
                self.assertTrue(any(expected in b for b in result["assessment"]["blockers"]),
                                result["assessment"]["blockers"])

    def test_forward_only_model_is_declared_and_none_evidenced_is_non_conclusive(self):
        with self.docker_state():
            assessment = self.reconcile()["assessment"]
        self.assertEqual(assessment["reconciliationModel"], "FORWARD_ONLY")
        self.assertEqual(set(assessment["forwardOnlyInvariants"]), set(migration.FORWARD_ONLY_INVARIANTS))
        self.assertEqual(assessment["postBoundaryWriteEvidence"], "NONE_EVIDENCED")
        self.assertFalse(assessment["postBoundaryWriteEvidenceIsConclusive"])
        self.assertIn("does not prove", assessment["postBoundaryWriteEvidenceMeaning"])
        self.assertIn("preserved", assessment["postBoundaryWriteEvidenceMeaning"])
        self.assertEqual(assessment["persistentVolumeChangesAfterValidation"], 0)
        self.assertEqual(assessment["containerDataPathChanges"], [])
        self.assertTrue(all(row["imageId"].startswith("sha256:") for row in assessment["containers"].values()))


class ResumableTargetTest(unittest.TestCase):
    def test_resume_requires_no_network_and_every_service_stopped(self):
        rows = fenced_rows({"/x"})
        with (mock.patch.object(migration, "_target_networks", return_value=[]),
              mock.patch.object(migration, "_target_service_rows", return_value=rows)):
            self.assertEqual(len(migration._verify_resumable_target(INSTALLATION)), 5)
        with (mock.patch.object(migration, "_target_networks", return_value=[f"{INSTALLATION}_default"]),
              mock.patch.object(migration, "_target_service_rows", return_value=rows)):
            with self.assertRaisesRegex(migration.MigrationBlocked, "network exists"):
                migration._verify_resumable_target(INSTALLATION)
        with (mock.patch.object(migration, "_target_networks", return_value=[]),
              mock.patch.object(migration, "_target_service_rows",
                                return_value=fenced_rows({"/x"}, running=True))):
            with self.assertRaisesRegex(migration.MigrationBlocked, "running"):
                migration._verify_resumable_target(INSTALLATION)


if __name__ == "__main__":
    unittest.main()


class VolumeWindowTimestampTest(unittest.TestCase):
    def test_entries_at_or_after_validation_are_counted_and_earlier_ones_are_not(self):
        output = subprocess.CompletedProcess(args=[], returncode=0, stdout=b"1.0\n2.0\n2.5\n3.0\n")
        with mock.patch.object(migration.subprocess, "run", return_value=output):
            count = migration._volumes_modified_after_validation(INSTALLATION, "sha256:" + "a" * 64, 2_000_000_000)
        self.assertEqual(count, 3)

    def test_failed_or_unreadable_checks_are_not_reported_as_zero(self):
        failed = subprocess.CompletedProcess(args=[], returncode=1, stdout=b"")
        with mock.patch.object(migration.subprocess, "run", return_value=failed):
            self.assertIsNone(migration._volumes_modified_after_validation(
                INSTALLATION, "sha256:" + "a" * 64, 1))
        self.assertEqual(migration.classify_post_boundary_writes("NONE_EVIDENCED", None), "NOT_DETERMINED")
        self.assertEqual(migration.classify_post_boundary_writes("NONE_EVIDENCED", 2), "POSSIBLE")
        self.assertEqual(migration.classify_post_boundary_writes("POSSIBLE", 0), "POSSIBLE")
        self.assertEqual(migration.classify_post_boundary_writes("NONE_EVIDENCED", 0), "NONE_EVIDENCED")
