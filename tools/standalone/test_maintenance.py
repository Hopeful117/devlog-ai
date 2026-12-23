import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import maintenance



class HistoricalManagerProcessTest(unittest.TestCase):
    """is_historical_manager reads real /proc command lines (no mocks)."""

    def spawn(self, script: str, subcommand: str, cwd: str) -> subprocess.Popen:
        child = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(10)", script, subcommand],
            cwd=cwd,
        )
        deadline = time.time() + 10
        while time.time() < deadline:  # wait until the kernel reports the new argv
            try:
                argv = Path(f"/proc/{child.pid}/cmdline").read_bytes().split(b"\0")
            except OSError:
                argv = []
            if subcommand.encode() in argv:
                return child
            time.sleep(0.05)
        self.fail("spawned process did not expose its command line")

    def test_relative_manager_invocation_is_recognised(self):
        with tempfile.TemporaryDirectory() as temporary:
            child = self.spawn("historical_migration.py", "migrate-destination", temporary)
            try:
                self.assertTrue(maintenance.is_historical_manager(child.pid))
            finally:
                child.kill()
                child.wait()

    def test_absolute_manager_invocation_is_recognised(self):
        with tempfile.TemporaryDirectory() as temporary:
            script = str(Path(temporary) / "historical_migration.py")
            child = self.spawn(script, "import-keycloak", temporary)
            try:
                self.assertTrue(maintenance.is_historical_manager(child.pid))
            finally:
                child.kill()
                child.wait()

    def test_release_target_invocation_is_recognised(self):
        # The authorized cutover release starts the operational profile. Without
        # this, the profile stays "maintenance" and the operational start is refused
        # after the write boundary (rc.19 cutover failure, 2026-12-11).
        with tempfile.TemporaryDirectory() as temporary:
            child = self.spawn("historical_migration.py", "release-target", temporary)
            try:
                self.assertTrue(maintenance.is_historical_manager(child.pid))
            finally:
                child.kill()
                child.wait()

    def test_source_recovery_invocation_is_recognised(self):
        with tempfile.TemporaryDirectory() as temporary:
            child = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(10)",
                 "deploy.py", "fresh-cutover", "recover-source"],
                cwd=temporary,
            )
            try:
                deadline = time.time() + 10
                while time.time() < deadline:
                    argv = Path(f"/proc/{child.pid}/cmdline").read_bytes().split(b"\0")
                    if b"recover-source" in argv:
                        break
                    time.sleep(0.05)
                self.assertTrue(maintenance.is_fresh_cutover_manager(child.pid))
            finally:
                child.kill()
                child.wait()

    def test_operations_install_invocation_is_recognised(self):
        with tempfile.TemporaryDirectory() as temporary:
            child = self.spawn("deploy.py", "install-operations", temporary)
            try:
                self.assertTrue(maintenance.is_operations_activation_manager(child.pid))
            finally:
                child.kill()
                child.wait()

    def test_retrospective_reconciliation_requires_selected_manager_exact_argv(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            digest = "a" * 64
            manager = root / "operations" / digest / "deploy.py"
            manager.parent.mkdir(parents=True)
            manager.write_text("import time\ntime.sleep(10)\n")
            (root / ".active-operations").write_text(digest)
            child = subprocess.Popen([
                sys.executable, "-I", "-B", str(manager),
                "reconcile-first-operations-transition", str(root),
                "ops15.tar.gz", "ops15.sigstore.jsonl", "ops16.tar.gz", "ops16.sigstore.jsonl",
            ])
            try:
                deadline = time.time() + 10
                while time.time() < deadline:
                    argv = Path(f"/proc/{child.pid}/cmdline").read_bytes().split(b"\0")
                    if b"reconcile-first-operations-transition" in argv:
                        break
                    time.sleep(0.05)
                self.assertTrue(maintenance.is_retrospective_operations_reconciliation_manager(root, child.pid))
                (root / ".active-operations").write_text("b" * 64)
                self.assertFalse(maintenance.is_retrospective_operations_reconciliation_manager(root, child.pid))
            finally:
                child.kill()
                child.wait()

    def test_other_scripts_and_non_manager_subcommands_are_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            other = self.spawn("other_tool.py", "migrate-destination", temporary)
            status = self.spawn("historical_migration.py", "inspect-operation", temporary)
            try:
                self.assertFalse(maintenance.is_historical_manager(other.pid))
                self.assertFalse(maintenance.is_historical_manager(status.pid))
            finally:
                for child in (other, status):
                    child.kill()
                    child.wait()

class MaintenanceTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / ".project").write_text("devlog-test-install\n")

    def test_selected_additive_manager_invocation_is_recognized_from_real_argv(self):
        digest = "a" * 64
        manager = self.root / "operations" / digest / "deploy.py"
        manager.parent.mkdir(parents=True)
        manager.write_text("import time\ntime.sleep(10)\n")
        (self.root / ".active-operations").write_text(digest)
        child = subprocess.Popen([
            sys.executable, "-I", "-B", str(manager), "fresh-cutover",
            "additive-owner-recovery", "revoke-authorization",
        ])
        try:
            deadline = time.time() + 10
            while time.time() < deadline:
                try:
                    argv = Path(f"/proc/{child.pid}/cmdline").read_bytes().split(b"\0")
                except OSError:
                    argv = []
                if b"revoke-authorization" in argv:
                    break
                time.sleep(0.05)
            self.assertEqual(
                maintenance.owner_manager_mode(self.root, child.pid),
                "additive-revoke-authorization",
            )
        finally:
            child.kill()
            child.wait()

    def test_selected_prospective_baseline_manager_invocation_is_recognized_from_real_argv(self):
        digest = "b" * 64
        manager = self.root / "operations" / digest / "deploy.py"
        manager.parent.mkdir(parents=True)
        manager.write_text("import time\ntime.sleep(10)\n")
        (self.root / ".active-operations").write_text(digest)
        child = subprocess.Popen([
            sys.executable, "-I", "-B", str(manager), "fresh-cutover",
            "prospective-baseline", "establish",
        ])
        try:
            deadline = time.time() + 10
            while time.time() < deadline:
                try:
                    argv = Path(f"/proc/{child.pid}/cmdline").read_bytes().split(b"\0")
                except OSError:
                    argv = []
                if b"establish" in argv:
                    break
                time.sleep(0.05)
            self.assertEqual(
                maintenance.owner_manager_mode(self.root, child.pid),
                "prospective-baseline-establish",
            )
        finally:
            child.kill()
            child.wait()

    def test_authenticated_operations_predecessor_is_recognized_after_successor_selection(self):
        predecessor, successor = "b" * 64, "c" * 64
        manager = self.root / "operations" / predecessor / "deploy.py"
        manager.parent.mkdir(parents=True)
        manager.write_text("import time\ntime.sleep(10)\n")
        (self.root / "operations" / successor).mkdir()
        (self.root / ".active-operations").write_text(successor)
        child = subprocess.Popen([
            sys.executable, "-I", "-B", str(manager), "install-operations",
            str(self.root), str(self.root / "candidate.tar.gz"),
        ])
        try:
            with mock.patch.object(maintenance, "operations_successor_declares", return_value=True):
                self.assertEqual(maintenance.owner_manager_mode(self.root, child.pid),
                                 "operations-successor")
        finally:
            child.kill()
            child.wait()

    def test_selected_successor_may_finish_only_its_own_interrupted_transition(self):
        predecessor, successor = "b" * 64, "c" * 64
        manager = self.root / "operations" / successor / "deploy.py"
        manager.parent.mkdir(parents=True)
        (self.root / ".active-operations").write_text(successor)
        path = self.root / ".operations-transition-history" / successor / "transition.json"
        path.parent.mkdir(parents=True)
        intent = {"state": "INSTALLING", "predecessorManifestSha256": predecessor,
                  "successorManifestSha256": successor,
                  "installationId": maintenance.installation_identity(self.root)}
        declared = self.enterContext(mock.patch.object(
            maintenance, "operations_successor_declares",
            side_effect=lambda root, selected, prior: (selected, prior) == (successor, predecessor)))
        argv = ["python3", "-I", "-B", str(manager), "install-operations", str(self.root), "archive"]

        def mode(record=intent, arguments=argv, permissions=0o600):
            path.unlink(missing_ok=True)
            if record is not None:
                path.write_text(record if isinstance(record, str) else json.dumps(record))
                path.chmod(permissions)
            with mock.patch.object(Path, "read_bytes", return_value="\0".join(arguments).encode()):
                return maintenance.owner_manager_mode(self.root, 123)

        self.assertEqual(mode(), "operations-successor")
        for name, value in (("state", "SUCCEEDED"), ("predecessorManifestSha256", "d" * 64),
                            ("predecessorManifestSha256", successor), ("predecessorManifestSha256", None),
                            ("successorManifestSha256", predecessor), ("installationId", "devlog-other")):
            with self.subTest(name=name, value=value):
                self.assertIsNone(mode({**intent, name: value}))
        for record in (None, "{", "[]", "{}", '{"state":"SUCCEEDED",' + json.dumps(intent)[1:]):
            with self.subTest(record=record):
                self.assertIsNone(mode(record))
        self.assertIsNone(mode(permissions=0o644))
        for index, value in ((3, "/tmp/deploy.py"), (4, "development-update"), (5, "/other")):
            with self.subTest(argument=index):
                self.assertIsNone(mode(arguments=[*argv[:index], value, *argv[index + 1:]]))
        path.unlink()
        target = self.root / "elsewhere.json"
        target.write_text(json.dumps(intent))
        target.chmod(0o600)
        path.symlink_to(target)
        with mock.patch.object(Path, "read_bytes", return_value="\0".join(argv).encode()):
            self.assertIsNone(maintenance.owner_manager_mode(self.root, 123))
        path.unlink()
        declared.side_effect = None
        declared.return_value = False
        self.assertIsNone(mode())

    def test_transition_requires_selected_exact_argv_and_consumed_permit_before_pull(self):
        fresh = maintenance._fresh_cutover_module()
        operations = fresh.sibling("operations")
        failed = {"outcome": "FAILED_PRE_BOUNDARY", "stages": [{"stage": "MAINTENANCE_LOCKED"}],
                  "binding": {"installationId": "devlog-test-install"}}
        digest = "a" * 64
        manager = self.root / "operations" / digest / "deploy.py"
        target = {"channel": "DEVELOPMENT", "candidateManifestSha256": fresh.V109_CANDIDATE,
                  "releaseManifestSha256": fresh.V109_RELEASE}
        record = {"outcome": "IN_PROGRESS", "migration": "NOT_ATTEMPTED", "backupSetId": "backup",
                  "lastProvenStage": "TARGET_STAGED", "sourceUpdatePermit": {"state": "ISSUED"},
                  "target": {"manifestSha256": fresh.V109_RELEASE, "distribution": {
                      "candidateManifestSha256": fresh.V109_CANDIDATE,
                      "operationsManifestSha256": digest, "installationScope": "ONE_TIME_SOURCE_UPDATE"}}}
        self.enterContext(mock.patch.object(maintenance, "_fresh_cutover_module", return_value=fresh))
        self.enterContext(mock.patch.object(fresh, "source_failure_resolved", return_value=True))
        self.enterContext(mock.patch.object(fresh, "sibling", return_value=operations))
        self.enterContext(mock.patch.object(operations, "classify", return_value=mock.Mock(
            state="SELECTED", digest=digest, manifest={"applicationTargets": [target]})))
        self.enterContext(mock.patch.object(maintenance, "read_record", return_value=record))
        self.enterContext(mock.patch.object(maintenance, "lock_owner_pid", return_value=123))
        self.enterContext(mock.patch.object(maintenance, "is_ancestor", return_value=True))
        argv = self.enterContext(mock.patch.object(Path, "read_bytes"))
        prefix = ["python3", "-I", "-B", str(manager)]
        update = [*prefix, "development-update", str(self.root), "sha256:" + fresh.V109_CANDIDATE,
                  "backup", "identity", ""]
        argv.return_value = "\0".join(update).encode()
        guard = lambda command: maintenance.transition_guard(self.root, failed, 42, command)
        self.assertFalse(guard("pull"))
        record["sourceUpdatePermit"]["state"] = "CONSUMED"
        self.assertTrue(guard("pull"))
        for command in ("exec", "backup", "start", "up", "create", "down"):
            self.assertFalse(guard(command))
        for index, value in ((3, "/tmp/deploy.py"), (5, "/other"), (6, "sha256:" + "f" * 64)):
            different = update.copy()
            different[index] = value
            argv.return_value = "\0".join(different).encode()
            self.assertFalse(guard("pull"))
        argv.return_value = "\0".join([*prefix, "restore-restart-policy", str(self.root), ""]).encode()
        self.assertFalse(maintenance.transition_manager(self.root, 123, failed, restore=True))
        record.update(outcome="SUCCEEDED", migration="SUCCEEDED", lastProvenStage="DEPLOYMENT_VERIFIED")
        self.assertTrue(maintenance.transition_manager(self.root, 123, failed, restore=True))
        self.assertFalse(maintenance.transition_manager(self.root, 123, failed))

    def test_only_staged_operations_activation_can_cross_a_fenced_preboundary_journal(self):
        failed = {
            "outcome": "FAILED_PRE_BOUNDARY",
            "stages": [{"stage": "AUTHORIZED"}, {"stage": "SOURCE_FENCED"}],
        }
        self.assertTrue(maintenance.is_recoverable_pre_boundary_failure(failed))
        for invalid in (
            {"outcome": "FAILED_PRE_BOUNDARY",
             "stages": [{"stage": "SOURCE_BACKUP_VERIFIED"}]},
            {"outcome": "FAILED_PRE_BOUNDARY",
             "stages": [{"stage": "SOURCE_FENCED"}, {"stage": "WRITE_BOUNDARY_INTENT"}]},
            {"outcome": "SUCCEEDED", "stages": [{"stage": "SOURCE_FENCED"}]},
        ):
            self.assertFalse(maintenance.is_recoverable_pre_boundary_failure(invalid))

        with mock.patch.object(maintenance, "read_fresh_cutover_record", return_value=failed), \
                mock.patch.object(maintenance, "is_operations_activation_manager", return_value=True):
            descriptor = maintenance.acquire(self.root, timeout=0)
        os.close(descriptor)

        with mock.patch.object(maintenance, "read_fresh_cutover_record", return_value=failed), \
                mock.patch.object(maintenance, "is_operations_activation_manager", return_value=False):
            with self.assertRaisesRegex(maintenance.MaintenanceError, "unresolved fresh cutover"):
                maintenance.acquire(self.root, timeout=0)

    def test_pre_fence_failure_allows_only_activation_or_reconciliation_under_the_lock(self):
        failed = {"outcome": "FAILED_PRE_BOUNDARY", "stages": [{"stage": "MAINTENANCE_LOCKED"}]}
        with mock.patch.object(maintenance, "read_fresh_cutover_record", return_value=failed):
            with self.assertRaisesRegex(maintenance.MaintenanceError, "unresolved fresh cutover"):
                maintenance.acquire(self.root, timeout=0)
            for entry_point in ("is_operations_activation_manager", "is_pre_fence_reconciliation_manager"):
                with mock.patch.object(maintenance, entry_point, return_value=True):
                    os.close(maintenance.acquire(self.root, timeout=0))

    def test_retrospective_assessment_requires_valid_pre_fence_receipt(self):
        failed = {
            "operationId": "84942b15-df32-4bdb-aa2e-69298cabab4c",
            "outcome": "FAILED_PRE_BOUNDARY",
            "stages": [{"stage": "MAINTENANCE_LOCKED"}],
        }
        fresh = maintenance._fresh_cutover_module()
        with mock.patch.object(maintenance, "read_fresh_cutover_record", return_value=failed), \
                mock.patch.object(maintenance, "_fresh_cutover_module", return_value=fresh), \
                mock.patch.object(maintenance, "is_retrospective_operations_reconciliation_manager",
                                  return_value=True), \
                mock.patch.object(fresh, "source_failure_resolved", return_value=False):
            with self.assertRaisesRegex(maintenance.MaintenanceError, "unresolved fresh cutover"):
                maintenance.acquire(self.root, timeout=0)

        with mock.patch.object(maintenance, "read_fresh_cutover_record", return_value=failed), \
                mock.patch.object(maintenance, "_fresh_cutover_module", return_value=fresh), \
                mock.patch.object(maintenance, "is_retrospective_operations_reconciliation_manager",
                                  return_value=True), \
                mock.patch.object(fresh, "source_failure_resolved", return_value=True):
            os.close(maintenance.acquire(self.root, timeout=0))

    def test_pre_fence_owner_exception_is_not_a_source_recovery_or_general_unlock(self):
        failed = {"operationId": "failed", "outcome": "FAILED_PRE_BOUNDARY",
                  "stages": [{"stage": "MAINTENANCE_LOCKED"}]}
        fresh = maintenance._fresh_cutover_module()
        with mock.patch.object(maintenance, "read_fresh_cutover_record", return_value=failed), \
                mock.patch.object(maintenance, "_fresh_cutover_module", return_value=fresh), \
                mock.patch.object(fresh, "source_failure_resolved", return_value=True) as resolved, \
                mock.patch.object(maintenance, "owner_manager_mode", return_value="plan") as mode, \
                mock.patch.object(maintenance, "validate_inherited", return_value=42), \
                mock.patch.object(maintenance, "lock_owner_pid", return_value=123), \
                mock.patch.object(maintenance, "is_ancestor", return_value=True) as ancestor, \
                mock.patch.object(maintenance, "has_manager_ancestor", return_value=False) as backup:
            def guard(command):
                args = ["maintenance.py", "backup-guard" if command == "backup" else "compose-guard",
                        str(self.root), "--compose-command", command, "--fd", "42"]
                with mock.patch.object(sys, "argv", args):
                    maintenance.main()

            self.assertFalse(maintenance.source_recovery_succeeded(self.root, failed))
            os.close(maintenance.acquire(self.root, timeout=0))
            guard("recover-project-owner")
            for command in ("start", "up", "exec", "assign-project-owner", "backup"):
                with self.assertRaises(maintenance.MaintenanceError):
                    guard(command)
            with self.assertRaises(maintenance.MaintenanceError):
                guard("personal-project-owner:plan")
            mode.return_value = "apply"
            with self.assertRaises(maintenance.MaintenanceError):
                guard("start")
            backup.return_value = True
            guard("backup")
            guard("start")
            guard("recover-project-owner")
            with self.assertRaises(maintenance.MaintenanceError):
                guard("personal-project-owner:apply")
            with self.assertRaises(maintenance.MaintenanceError):
                guard("exec")
            ancestor.return_value = False
            with self.assertRaises(maintenance.MaintenanceError):
                guard("recover-project-owner")
            ancestor.return_value = True
            for stage, outcome, receipt in (("SOURCE_FENCED", "FAILED_PRE_BOUNDARY", True),
                                            ("MAINTENANCE_LOCKED", "IN_PROGRESS", True),
                                            ("MAINTENANCE_LOCKED", "FAILED_PRE_BOUNDARY", False)):
                failed["stages"][-1]["stage"] = stage
                failed["outcome"] = outcome
                resolved.return_value = receipt
                for command in ("recover-project-owner", "backup", "start"):
                    with self.assertRaises(maintenance.MaintenanceError):
                        guard(command)

    def test_additive_owner_manager_modes_are_exact_and_scoped(self):
        failed = {"operationId": "failed", "outcome": "FAILED_PRE_BOUNDARY",
                  "stages": [{"stage": "MAINTENANCE_LOCKED"}]}
        fresh = maintenance._fresh_cutover_module()
        manager_mode = {"value": "additive-apply"}
        with mock.patch.object(maintenance, "read_fresh_cutover_record", return_value=failed), \
                mock.patch.object(maintenance, "_fresh_cutover_module", return_value=fresh), \
                mock.patch.object(fresh, "source_failure_resolved", return_value=True), \
                mock.patch.object(maintenance, "owner_manager_mode",
                                  side_effect=lambda *args: manager_mode["value"]), \
                mock.patch.object(maintenance, "validate_inherited", return_value=42), \
                mock.patch.object(maintenance, "lock_owner_pid", return_value=123), \
                mock.patch.object(maintenance, "is_ancestor", return_value=True), \
                mock.patch.object(maintenance, "has_manager_ancestor", return_value=True):
            def guard(command):
                args = ["maintenance.py", "compose-guard", str(self.root),
                        "--compose-command", command, "--fd", "42"]
                with mock.patch.object(sys, "argv", args):
                    maintenance.main()

            guard("personal-project-owner:plan")
            guard("personal-project-owner:apply")
            guard("personal-project-owner:reconcile")
            # An interrupted apply must be able to withdraw the authority that it has just issued.
            guard("personal-project-owner:revoke-authorization")
            for unrelated in ("enroll", "revoke-operator"):
                with self.assertRaises(maintenance.MaintenanceError):
                    guard(f"personal-project-owner:{unrelated}")
            manager_mode["value"] = "additive-plan"
            with self.assertRaises(maintenance.MaintenanceError):
                guard("personal-project-owner:revoke-authorization")
            manager_mode["value"] = "additive-revoke-operator"
            guard("personal-project-owner:revoke-operator")
            guard("personal-project-owner:reconcile")
            manager_mode["value"] = "additive-revoke-authorization"
            guard("personal-project-owner:revoke-authorization")
            guard("personal-project-owner:reconcile")
            with self.assertRaises(maintenance.MaintenanceError):
                guard("personal-project-owner:enroll")
            with self.assertRaises(maintenance.MaintenanceError):
                guard("personal-project-owner:unsupported")

    def test_owner_revocation_is_available_without_fresh_cutover_journal(self):
        manager_mode = {"value": "additive-revoke-authorization"}
        with mock.patch.object(maintenance, "lock_owner_pid", return_value=123), \
                mock.patch.object(maintenance, "owner_manager_mode",
                                  side_effect=lambda *args: manager_mode["value"]), \
                mock.patch.object(maintenance, "is_ancestor", return_value=True), \
                mock.patch.object(maintenance, "historical_operation_pending", return_value=False):
            self.assertTrue(maintenance.owner_guard(
                self.root, None, 42, "personal-project-owner:revoke-authorization"))
            manager_mode["value"] = "additive-revoke-operator"
            self.assertTrue(maintenance.owner_guard(
                self.root, None, 42, "personal-project-owner:revoke-operator"))
            manager_mode["value"] = "additive-enroll"
            with mock.patch.object(maintenance, "released_runtime", return_value={"project": "test"}):
                self.assertTrue(maintenance.owner_guard(
                    self.root, {"outcome": "SUCCEEDED"}, 42, "personal-project-owner:enroll"))

    def test_prospective_baseline_guard_is_typed_and_scoped_to_its_selected_manager(self):
        manager_mode = {"value": "prospective-baseline-assess"}
        with mock.patch.object(maintenance, "lock_owner_pid", return_value=123), \
                mock.patch.object(maintenance, "owner_manager_mode",
                                  side_effect=lambda *args: manager_mode["value"]), \
                mock.patch.object(maintenance, "is_ancestor", return_value=True), \
                mock.patch.object(maintenance, "historical_operation_pending", return_value=False), \
                mock.patch.object(maintenance, "released_runtime", return_value={"project": "test"}):
            self.assertTrue(maintenance.owner_guard(
                self.root, None, 42, "personal-installation-baseline:assess"))
            manager_mode["value"] = "prospective-baseline-reconcile"
            self.assertTrue(maintenance.owner_guard(
                self.root, None, 42, "personal-installation-baseline:reconcile"))
            manager_mode["value"] = "prospective-baseline-assess"
            self.assertFalse(maintenance.owner_guard(
                self.root, None, 42, "personal-installation-baseline:apply"))
            manager_mode["value"] = "prospective-baseline-establish"
            for operation in ("assess", "authorize", "apply", "reconcile", "revoke"):
                self.assertTrue(maintenance.owner_guard(
                    self.root, None, 42, f"personal-installation-baseline:{operation}"))
            for mode in ("prospective-baseline-assess", "prospective-baseline-reconcile",
                         "operations-successor"):
                manager_mode["value"] = mode
                self.assertFalse(maintenance.owner_guard(
                    self.root, None, 42, "personal-installation-baseline:revoke"))
            manager_mode["value"] = "prospective-baseline-revoke"
            self.assertTrue(maintenance.owner_guard(
                self.root, None, 42, "personal-installation-baseline:revoke"))
            manager_mode["value"] = "operations-successor"
            self.assertTrue(maintenance.owner_guard(
                self.root, None, 42, "personal-installation-baseline:successor"))
            with mock.patch.object(maintenance, "historical_operation_pending", return_value=True):
                self.assertFalse(maintenance.owner_guard(
                    self.root, None, 42, "personal-installation-baseline:successor"))
            self.assertFalse(maintenance.owner_guard(
                self.root, None, 42, "exec"))

    def test_baseline_backup_and_restart_require_the_selected_establishment_manager(self):
        with mock.patch.object(maintenance, "lock_owner_pid", return_value=123), \
                mock.patch.object(maintenance, "owner_manager_mode",
                                  return_value="prospective-baseline-establish"), \
                mock.patch.object(maintenance, "is_ancestor", return_value=True), \
                mock.patch.object(maintenance, "has_manager_ancestor", return_value=True), \
                mock.patch.object(maintenance, "historical_operation_pending", return_value=False):
            self.assertTrue(maintenance.owner_guard(self.root, None, 42, "backup"))
            self.assertTrue(maintenance.owner_guard(self.root, None, 42, "start"))
        with mock.patch.object(maintenance, "lock_owner_pid", return_value=123), \
                mock.patch.object(maintenance, "owner_manager_mode",
                                  return_value="prospective-baseline-assess"), \
                mock.patch.object(maintenance, "is_ancestor", return_value=True), \
                mock.patch.object(maintenance, "has_manager_ancestor", return_value=True):
            self.assertFalse(maintenance.owner_guard(self.root, None, 42, "backup"))

    def test_compose_start_exception_is_scoped_to_journaled_recovery_manager(self):
        fence = "a" * 64
        failed = {"operationId": "12345678-1234-1234-1234-123456789abc",
                  "outcome": "FAILED_PRE_BOUNDARY", "stages": [{"stage": "SOURCE_FENCED"}],
                  "binding": {"sourceFenceSha256": fence}}
        recovery = {
            "operationId": failed["operationId"],
            "state": "IN_PROGRESS",
            "events": [{"stage": "AUTHORIZED", "evidence": {"sourceFenceSha256": fence}},
                       {"stage": "SOURCE_START_REQUESTED"}],
        }
        with mock.patch.object(maintenance, "read_fresh_cutover_record", return_value=failed), \
                mock.patch.object(maintenance, "read_source_recovery_record", return_value=recovery), \
                mock.patch.object(maintenance, "read_historical_record", return_value=None), \
                mock.patch.object(maintenance, "read_fresh_target_record", return_value=None), \
                mock.patch.object(maintenance, "validate_inherited", return_value=42), \
                mock.patch.object(maintenance, "lock_owner_pid", return_value=os.getpid()), \
                mock.patch.object(maintenance, "is_fresh_cutover_manager", return_value=True), \
                mock.patch.object(maintenance, "has_manager_ancestor", return_value=True), \
                mock.patch.dict(os.environ, {"DEVLOG_SOURCE_RECOVERY": "true"}), \
                mock.patch.object(sys, "argv", [
                    "maintenance.py", "compose-guard", str(self.root),
                     "--compose-command", "start", "--fd", "42",
                ]):
            maintenance.main()
            recovery["events"][0]["evidence"]["sourceFenceSha256"] = "b" * 64
            with self.assertRaisesRegex(maintenance.MaintenanceError, "unresolved fresh cutover"):
                maintenance.main()
            recovery["events"][0]["evidence"]["sourceFenceSha256"] = fence

        with mock.patch.object(maintenance, "read_fresh_cutover_record", return_value=failed), \
                mock.patch.object(maintenance, "read_source_recovery_record", return_value=recovery), \
                mock.patch.object(maintenance, "read_historical_record", return_value=None), \
                mock.patch.object(maintenance, "validate_inherited", return_value=42), \
                mock.patch.object(maintenance, "lock_owner_pid", return_value=os.getpid()), \
                mock.patch.object(maintenance, "is_fresh_cutover_manager", return_value=False), \
                mock.patch.object(maintenance, "has_manager_ancestor", return_value=False), \
                mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(sys, "argv", [
                    "maintenance.py", "compose-guard", str(self.root),
                     "--compose-command", "start", "--fd", "42",
                ]):
            with self.assertRaisesRegex(maintenance.MaintenanceError, "unresolved fresh cutover"):
                maintenance.main()

    def test_lock_excludes_independent_operator_and_releases_at_exit(self):
        fd = maintenance.acquire(self.root, timeout=0.1)
        other = subprocess.run(
            [sys.executable, "-c",
             "import sys; sys.path.insert(0, sys.argv[1]); import maintenance; "
             "maintenance.acquire(__import__('pathlib').Path(sys.argv[2]), .1)",
             str(Path(__file__).parent), str(self.root)],
            capture_output=True,
        )
        self.assertNotEqual(other.returncode, 0)
        self.assertIn(b"maintenance is busy", other.stderr)
        os.close(fd)
        fd = maintenance.acquire(self.root, timeout=0.1)
        os.close(fd)

    def test_inherited_descriptor_requires_held_lock_and_canonical_identity(self):
        fd = maintenance.acquire(self.root)
        try:
            self.assertEqual(maintenance.validate_inherited(self.root, fd), fd)
            mismatch = self.root / "other"
            mismatch.mkdir()
            (mismatch / ".project").write_text("another-installation\n")
            with self.assertRaises(maintenance.MaintenanceError):
                maintenance.validate_inherited(mismatch, fd)
        finally:
            os.close(fd)
        fd = os.open(self.root / maintenance.LOCK_NAME, os.O_RDWR)
        try:
            with self.assertRaisesRegex(maintenance.MaintenanceError, "valid held"):
                maintenance.validate_inherited(self.root, fd)
        finally:
            os.close(fd)

    def test_operation_record_is_closed_atomic_and_redacted(self):
        identity = lambda digest: {
            "manifestSha256": digest * 64,
            "releaseVersion": "v1.0.0-rc.1",
            "components": {
                "core": "1" * 64, "ai-engine": "2" * 64,
                "frontend": "3" * 64, "mcpSha256": "4" * 64,
                "standaloneSha256": "5" * 64, "postgresImageSha256": "6" * 64,
                "keycloakImageSha256": "7" * 64,
            },
        }
        record = maintenance.new_record(self.root, identity("a"), identity("b"))
        maintenance.write_record(self.root, record)
        self.assertEqual(maintenance.read_record(self.root), record)
        self.assertNotIn("secret", json.dumps(record).lower())
        record["unexpected"] = "value"
        with self.assertRaises(maintenance.MaintenanceError):
            maintenance.write_record(self.root, record)

    def test_development_journal_binds_candidate_policy_and_exact_predecessor(self):
        source = {
            "manifestSha256": "a" * 64, "releaseVersion": "v1.0.0-rc.1",
            "components": {
                "core": "1" * 64, "ai-engine": "2" * 64,
                "frontend": "3" * 64, "mcpSha256": "4" * 64,
                "standaloneSha256": "5" * 64, "postgresImageSha256": "6" * 64,
                "keycloakImageSha256": "7" * 64,
            },
            "distribution": {
                "channel": "DEVELOPMENT", "candidateManifestSha256": "8" * 64,
                "payloadDigest": "sha256:" + "9" * 64,
                "compatibilityEvidenceSha256": "a" * 64,
                "sourceRevision": "1" * 40,
                "verificationEvidenceSha256": "2" * 64,
                "operationsManifestSha256": "3" * 64,
                "installationScope": "DISPOSABLE",
                "predecessorManifestSha256": "4" * 64,
            },
        }
        target = {
            "manifestSha256": "b" * 64, "releaseVersion": "v1.0.0-rc.2",
            "components": {
                "core": "5" * 64, "ai-engine": "6" * 64,
                "frontend": "7" * 64, "mcpSha256": "8" * 64,
                "standaloneSha256": "9" * 64, "postgresImageSha256": "a" * 64,
                "keycloakImageSha256": "b" * 64,
            },
            "distribution": {
                "channel": "DEVELOPMENT",
                "candidateManifestSha256": "c" * 64,
                "payloadDigest": "sha256:" + "d" * 64,
                "compatibilityEvidenceSha256": "e" * 64,
                "sourceRevision": "e" * 40,
                "verificationEvidenceSha256": "f" * 64,
                "operationsManifestSha256": "1" * 64,
                "installationScope": "DISPOSABLE",
                "predecessorManifestSha256": "a" * 64,
            },
        }
        record = maintenance.new_record(self.root, source, target)
        maintenance.write_record(self.root, record)
        self.assertEqual(maintenance.read_record(self.root)["target"], target)
        self.assertEqual(
            maintenance.read_record(self.root)["source"]["distribution"]["channel"],
            "DEVELOPMENT",
        )
        target["distribution"]["predecessorManifestSha256"] = "9" * 64
        record["target"] = target
        with self.assertRaisesRegex(maintenance.MaintenanceError, "predecessor"):
            maintenance.write_record(self.root, record)

    def test_one_time_source_update_permit_is_exactly_bound_and_journaled(self):
        source = {
            "manifestSha256": "a" * 64, "releaseVersion": "v1.0.0-rc.1",
            "components": {
                "core": "1" * 64, "ai-engine": "2" * 64, "frontend": "3" * 64,
                "mcpSha256": "4" * 64, "standaloneSha256": "5" * 64,
                "postgresImageSha256": "6" * 64, "keycloakImageSha256": "7" * 64,
            },
        }
        distribution = {
            "channel": "DEVELOPMENT", "candidateManifestSha256": "c" * 64,
            "payloadDigest": "sha256:" + "d" * 64,
            "compatibilityEvidenceSha256": "e" * 64,
            "sourceRevision": "f" * 40, "verificationEvidenceSha256": "1" * 64,
            "operationsManifestSha256": "2" * 64,
            "installationScope": "ONE_TIME_SOURCE_UPDATE",
            "predecessorManifestSha256": "a" * 64,
        }
        target = {
            "manifestSha256": "b" * 64, "releaseVersion": "v1.0.0-rc.2",
            "components": {
                "core": "8" * 64, "ai-engine": "9" * 64, "frontend": "a" * 64,
                "mcpSha256": "b" * 64, "standaloneSha256": "c" * 64,
                "postgresImageSha256": "d" * 64, "keycloakImageSha256": "e" * 64,
            },
            "distribution": distribution,
        }
        record = maintenance.new_record(self.root, source, target)
        backup_id = "12345678-1234-1234-1234-123456789abc"
        record["backupSetId"] = backup_id
        permit = {
            "schemaVersion": 1, "permitId": "f" * 32,
            "installationId": record["installationId"],
            "sourceManifestSha256": source["manifestSha256"],
            "candidateManifestSha256": distribution["candidateManifestSha256"],
            "targetManifestSha256": target["manifestSha256"],
            "operationsManifestSha256": distribution["operationsManifestSha256"],
            "predecessorManifestSha256": distribution["predecessorManifestSha256"],
            "backupSetId": backup_id,
            "compatibilityEvidenceSha256": distribution["compatibilityEvidenceSha256"],
            "confirmationSha256": "9" * 64, "state": "CONSUMED",
        }
        permit["permitSha256"] = hashlib.sha256(
            json.dumps(permit, sort_keys=True, separators=(",", ":")).encode(),
        ).hexdigest()
        distribution["sourceUpdatePermitSha256"] = permit["permitSha256"]
        record["sourceUpdatePermit"] = permit
        historical_path = self.root / maintenance.HISTORICAL_RECORD_NAME
        historical_evidence = json.dumps({
            "recordVersion": 1, "operationId": "1" * 32,
            "targetInstallationId": maintenance.installation_identity(self.root),
            "sourceFingerprint": "3" * 64,
            "backupSetId": "12345678-1234-4234-8234-123456789abc",
            "targetManifestSha256": "4" * 64,
            "lastProvenStage": "FLYWAY_POSSIBLE", "migration": "POSSIBLE",
            "writeBoundary": "RESTORED_SOURCE_DATA", "outcome": "INTERRUPTED",
        }).encode()
        historical_path.write_bytes(historical_evidence)
        historical_path.chmod(0o600)
        maintenance.write_record(self.root, record)
        self.assertEqual(maintenance.read_record(self.root), record)
        self.assertEqual(historical_path.read_bytes(), historical_evidence)

        record["sourceUpdatePermit"]["candidateManifestSha256"] = "0" * 64
        with self.assertRaisesRegex(maintenance.MaintenanceError, "permit"):
            maintenance.write_record(self.root, record)

    def test_unresolved_record_blocks_ordinary_service_start(self):
        record = maintenance.new_record(self.root, {}, {})
        # A nonterminal test fixture can be read even before a real release is
        # written; record persistence itself enforces complete identities.
        record["source"] = {
            "manifestSha256": "a" * 64, "releaseVersion": "v1.0.0-rc.1",
            "components": {"core": "1" * 64, "ai-engine": "2" * 64,
                           "frontend": "3" * 64, "mcpSha256": "4" * 64,
                           "standaloneSha256": "5" * 64, "postgresImageSha256": "6" * 64,
                           "keycloakImageSha256": "7" * 64},
        }
        record["target"] = {
            "manifestSha256": "b" * 64, "releaseVersion": "v1.0.0-rc.2",
            "components": {"core": "5" * 64, "ai-engine": "6" * 64,
                           "frontend": "7" * 64, "mcpSha256": "8" * 64,
                           "standaloneSha256": "9" * 64, "postgresImageSha256": "a" * 64,
                           "keycloakImageSha256": "b" * 64},
        }
        maintenance.write_record(self.root, record)
        for command in ("start", "stop", "kill", "down"):
            with self.subTest(command=command):
                result = subprocess.run(
                    [sys.executable, str(Path(__file__).parent / "maintenance.py"),
                     "compose-guard", str(self.root), "--compose-command", command, "--fd", "10000"],
                    capture_output=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"valid held maintenance lock", result.stderr)
        record["outcome"] = "SUCCEEDED"
        path = self.root / maintenance.RECORD_NAME
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(maintenance.MaintenanceError, "contradicts"):
            maintenance.read_record(self.root)

    def test_read_only_reconciliation_lock_leaves_owner_metadata_unchanged(self):
        fd = maintenance.acquire(self.root)
        with self.assertRaisesRegex(maintenance.MaintenanceError, "maintenance is busy"):
            maintenance.acquire_observation_lock(self.root)
        os.close(fd)
        lock_path = self.root / maintenance.LOCK_NAME
        before = lock_path.read_bytes(), lock_path.stat().st_mtime_ns
        observer = maintenance.acquire_observation_lock(self.root)
        with self.assertRaisesRegex(maintenance.MaintenanceError, "maintenance is busy"):
            maintenance.acquire(self.root, timeout=0)
        os.close(observer)
        self.assertEqual((lock_path.read_bytes(), lock_path.stat().st_mtime_ns), before)

    def test_availability_checks_coexist_with_observers_but_not_with_maintenance(self):
        os.close(maintenance.acquire(self.root))
        observers = [maintenance.acquire_observation_lock(self.root) for _ in range(2)]
        try:
            maintenance.assert_available(self.root)
            with self.assertRaisesRegex(maintenance.MaintenanceError, "maintenance is busy"):
                maintenance.acquire(self.root, timeout=0)
        finally:
            for observer in observers:
                os.close(observer)
        fd = maintenance.acquire(self.root)
        try:
            with self.assertRaisesRegex(maintenance.MaintenanceError, "maintenance is busy"):
                maintenance.assert_available(self.root)
        finally:
            os.close(fd)
        maintenance.assert_available(self.root)

    def test_process_death_releases_lock_but_does_not_resolve_migration(self):
        helper = str(Path(maintenance.__file__).parent)
        with subprocess.Popen(
            [sys.executable, "-c", """
import sys, signal
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import maintenance
root = Path(sys.argv[2])
fd = maintenance.acquire(root)
keys = ('core', 'ai-engine', 'frontend', 'mcpSha256', 'standaloneSha256',
        'postgresImageSha256', 'keycloakImageSha256')
def release(digest, version):
    return {'manifestSha256': digest * 64, 'releaseVersion': version,
            'components': dict.fromkeys(keys, 'a' * 64)}
record = maintenance.new_record(root, release('b','v1.0.0-rc.1'), release('c','v1.0.0-rc.2'))
record.update(migration='POSSIBLE', lastProvenStage='MIGRATION_POSSIBLE',
              backupSetId='11111111-1111-4111-8111-111111111111')
maintenance.write_record(root, record)
print('DURABLE', flush=True)
signal.pause()
""", helper, str(self.root)],
            text=True, stdout=subprocess.PIPE,
        ) as child:
            try:
                self.assertEqual(child.stdout.readline().strip(), "DURABLE")
                with self.assertRaisesRegex(maintenance.MaintenanceError, "maintenance is busy"):
                    maintenance.acquire(self.root, timeout=0)
            finally:
                child.kill()
                child.wait(timeout=5)

        fd = maintenance.acquire(self.root, timeout=0)
        try:
            self.assertEqual(maintenance.read_record(self.root)["migration"], "POSSIBLE")
            with self.assertRaisesRegex(maintenance.MaintenanceError, "requires read-only reconciliation"):
                maintenance.assert_available(self.root, fd)
        finally:
            os.close(fd)

    def test_uncertain_migration_uses_restart_disabled_compose_profile(self):
        record = maintenance.new_record(
            self.root,
            {
                "manifestSha256": "a" * 64, "releaseVersion": "v1.0.0-rc.1",
                "components": {"core": "1" * 64, "ai-engine": "2" * 64,
                               "frontend": "3" * 64, "mcpSha256": "4" * 64,
                               "standaloneSha256": "5" * 64, "postgresImageSha256": "6" * 64,
                               "keycloakImageSha256": "7" * 64},
            },
            {
                "manifestSha256": "b" * 64, "releaseVersion": "v1.0.0-rc.2",
                "components": {"core": "8" * 64, "ai-engine": "9" * 64,
                               "frontend": "a" * 64, "mcpSha256": "b" * 64,
                               "standaloneSha256": "c" * 64, "postgresImageSha256": "d" * 64,
                               "keycloakImageSha256": "e" * 64},
            },
        )
        record["migration"] = "POSSIBLE"
        maintenance.write_record(self.root, record)
        helper = Path(__file__).with_name("maintenance.py")
        result = subprocess.run(
            [sys.executable, str(helper), "compose-profile", str(self.root)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "maintenance")
        record["migration"] = "SUCCEEDED"
        maintenance.write_record(self.root, record)
        result = subprocess.run(
            [sys.executable, str(helper), "compose-profile", str(self.root)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.stdout.strip(), "steady")

    def test_historical_migration_record_blocks_standalone_start_and_backup(self):
        (self.root / ".project").write_text("devlog-0123456789abcdef\n")
        record = {
            "recordVersion": 1,
            "operationId": "1" * 32,
            "targetInstallationId": "devlog-0123456789abcdef",
            "sourceFingerprint": "a" * 64,
            "backupSetId": "12345678-1234-4234-8234-123456789abc",
            "targetManifestSha256": "b" * 64,
            "lastProvenStage": "FLYWAY_POSSIBLE",
            "migration": "POSSIBLE",
            "writeBoundary": "RESTORED_SOURCE_DATA",
            "outcome": "INTERRUPTED",
        }
        path = self.root / maintenance.HISTORICAL_RECORD_NAME
        path.write_text(json.dumps(record))
        path.chmod(0o600)
        with self.assertRaisesRegex(maintenance.MaintenanceError, "requires read-only reconciliation"):
            maintenance.assert_available(self.root)
        helper = Path(__file__).with_name("maintenance.py")
        result = subprocess.run(
            [sys.executable, str(helper), "compose-profile", str(self.root)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "maintenance")
        with self.assertRaisesRegex(maintenance.MaintenanceError, "unreadable"):
            path.write_text(json.dumps(record)[:-1] + ',"outcome":"SUCCEEDED"}')
            maintenance.read_historical_record(self.root)

    def test_historical_start_guard_allows_only_locked_recovery_start_at_flyway_boundary(self):
        (self.root / ".project").write_text("devlog-0123456789abcdef\n")
        record = {
            "recordVersion": 1,
            "operationId": "1" * 32,
            "targetInstallationId": "devlog-0123456789abcdef",
            "sourceFingerprint": "a" * 64,
            "backupSetId": "12345678-1234-4234-8234-123456789abc",
            "targetManifestSha256": "b" * 64,
            "lastProvenStage": "TARGET_START_POSSIBLE",
            "migration": "POSSIBLE",
            "writeBoundary": "RESTORED_SOURCE_DATA",
            "outcome": "IN_PROGRESS",
            "sourceStoppedAt": 900,
            "tokenSafetyDeadline": 1000,
            "tokenSafetyEvidenceSha256": "c" * 64,
            "keycloakKeyReplacementSha256": "d" * 64,
        }
        path = self.root / maintenance.HISTORICAL_RECORD_NAME
        path.write_text(json.dumps(record))
        path.chmod(0o600)
        fd = maintenance.acquire(self.root)
        try:
            argv = [
                "maintenance.py", "compose-guard", str(self.root),
                "--fd", str(fd), "--compose-command", "up",
            ]
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(maintenance, "lock_owner_pid", return_value=os.getpid()),
                mock.patch.object(maintenance, "is_historical_manager", return_value=True),
                mock.patch.object(maintenance, "is_ancestor", return_value=True),
                mock.patch.dict(os.environ, {"DEVLOG_RECOVERY_SAFE_MODE": "true"}),
            ):
                maintenance.main()
            record["lastProvenStage"] = "KEYCLOAK_IMPORT_POSSIBLE"
            record["migration"] = "NOT_ATTEMPTED"
            path.write_text(json.dumps(record))
            path.chmod(0o600)
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(maintenance, "lock_owner_pid", return_value=os.getpid()),
                mock.patch.object(maintenance, "is_historical_manager", return_value=True),
                mock.patch.object(maintenance, "is_ancestor", return_value=True),
                mock.patch.dict(os.environ, {"DEVLOG_RECOVERY_SAFE_MODE": "true"}),
            ):
                maintenance.main()
            record["migration"] = "SUCCEEDED"
            record["lastProvenStage"] = "TARGET_START_POSSIBLE"
            path.write_text(json.dumps(record))
            path.chmod(0o600)
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(maintenance, "lock_owner_pid", return_value=os.getpid()),
                mock.patch.object(maintenance, "is_historical_manager", return_value=True),
                mock.patch.object(maintenance, "is_ancestor", return_value=True),
                mock.patch.dict(os.environ, {"DEVLOG_RECOVERY_SAFE_MODE": "true"}),
                self.assertRaisesRegex(maintenance.MaintenanceError, "blocks Compose changes"),
            ):
                maintenance.main()
        finally:
            os.close(fd)


    def test_cutover_boundary_allows_only_the_manager_to_start_the_operational_profile(self):
        import contextlib
        import io

        (self.root / ".project").write_text("devlog-0123456789abcdef\n")
        record = {
            "recordVersion": 1,
            "operationId": "2" * 32,
            "targetInstallationId": "devlog-0123456789abcdef",
            "sourceFingerprint": "a" * 64,
            "backupSetId": "12345678-1234-4234-8234-123456789abc",
            "targetManifestSha256": "b" * 64,
            "lastProvenStage": "CUTOVER_AUTHORIZED",
            "migration": "SUCCEEDED",
            "writeBoundary": "NEW_AUTHORITATIVE_TARGET_WRITE",
            "outcome": "IN_PROGRESS",
        }
        path = self.root / maintenance.HISTORICAL_RECORD_NAME
        path.write_text(json.dumps(record))
        path.chmod(0o600)
        fd = maintenance.acquire(self.root)
        try:
            argv = ["maintenance.py", "compose-guard", str(self.root),
                    "--fd", str(fd), "--compose-command", "up"]

            def guard(manager=True, ancestor=True, env=None, boundary=None, stage=None):
                record["writeBoundary"] = boundary or "NEW_AUTHORITATIVE_TARGET_WRITE"
                record["lastProvenStage"] = stage or "CUTOVER_AUTHORIZED"
                path.write_text(json.dumps(record))
                path.chmod(0o600)
                with (
                    mock.patch.object(sys, "argv", argv),
                    mock.patch.object(maintenance, "lock_owner_pid", return_value=os.getpid()),
                    mock.patch.object(maintenance, "is_historical_manager", return_value=manager),
                    mock.patch.object(maintenance, "is_ancestor", return_value=ancestor),
                    mock.patch.dict(os.environ, env or {}, clear=False),
                ):
                    if env and env.get("DEVLOG_RECOVERY_SAFE_MODE") == "true":
                        os.environ["DEVLOG_RECOVERY_SAFE_MODE"] = "true"
                    else:
                        os.environ.pop("DEVLOG_RECOVERY_SAFE_MODE", None)
                    maintenance.main()

            guard()  # the authorized release crossed the boundary: accepted
            for kwargs in (
                {"manager": False},
                {"ancestor": False},
                {"boundary": "NONE"},
                {"stage": "TARGET_VALIDATED"},
                {"env": {"DEVLOG_RECOVERY_SAFE_MODE": "true"}},
            ):
                with self.subTest(**kwargs), self.assertRaisesRegex(
                        maintenance.MaintenanceError, "blocks Compose changes"):
                    guard(**kwargs)

            def profile(ancestor):
                output = io.StringIO()
                record["lastProvenStage"] = "CUTOVER_AUTHORIZED"
                record["writeBoundary"] = "NEW_AUTHORITATIVE_TARGET_WRITE"
                path.write_text(json.dumps(record))
                path.chmod(0o600)
                with (
                    mock.patch.object(sys, "argv",
                                      ["maintenance.py", "compose-profile", str(self.root)]),
                    mock.patch.object(maintenance, "has_historical_manager_ancestor",
                                      return_value=ancestor),
                    contextlib.redirect_stdout(output),
                ):
                    maintenance.main()
                return output.getvalue().strip()

            self.assertEqual(profile(ancestor=True), "steady")
            self.assertEqual(profile(ancestor=False), "maintenance")
        finally:
            os.close(fd)

if __name__ == "__main__":
    unittest.main()
