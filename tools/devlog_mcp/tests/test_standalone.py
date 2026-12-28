"""Verify the installation-bound Desktop selection before client authentication."""

import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


spec = importlib.util.spec_from_file_location("desktop", Path(__file__).resolve().parents[1] / "standalone.py")
desktop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(desktop)


class DesktopSelectionTest(unittest.TestCase):
    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.root = Path(private.name)
        self.secret = self.root / "client"
        self.secret.touch(mode=0o600)
        self.enterContext(patch.dict(os.environ, {
            "KEYCLOAK_MCP_ACTOR_CLIENT_ID": "desktop",
            "DEVLOG_MCP_CLIENT_SECRET_FILE": str(self.secret),
            "DEVLOG_MCP_JAR": "/tmp/unverified",
        }))
        self.manager = Mock()
        maintenance = self.manager.maintenance
        maintenance.assert_available = Mock()
        maintenance.installation_identity.return_value = "installed"
        maintenance.acquire_observation_lock.side_effect = lambda _: os.open(self.root, os.O_RDONLY)
        self.digest = "d" * 64
        self.manager.require_selected_operations.return_value = {"operationsManifestSha256": self.digest}
        self.manager.historical_v109_activation.return_value = {"operationId": "activation"}
        self.manager.verify_operations_successor_continuity.return_value = []
        self.distribution = {"channel": "DEVELOPMENT", "installationScope": "PERMANENT_PERSONAL",
                             "operationsManifestSha256": self.digest,
                             "candidateManifestSha256": "a" * 64}
        self.record = {
            "outcome": "SUCCEEDED", "lastProvenStage": "VERIFIED", "installationId": "installed",
            "target": {"distribution": self.distribution, "manifestSha256": "b" * 64},
        }
        maintenance.read_record.return_value = self.record
        self.manager.installation_identity.ISSUER = "http://devlog.localhost:18084/realms/devlog"
        self.manager.env_values.return_value = {
            "KEYCLOAK_ISSUER_URI": self.manager.installation_identity.ISSUER,
            "FRONTEND_PORT": "18092", "KEYCLOAK_MCP_ACTOR_CLIENT_ID": "another,desktop",
        }

    def test_reconnect_resolves_each_verified_target_and_ignores_ambient_jar(self):
        for letter in ("a", "c"):
            self.distribution["candidateManifestSha256"] = letter * 64
            directory = self.root / (letter * 64)
            artifact = {"asset": "devlog-mcp.jar", "sha256": letter * 64}
            target = Mock(candidate_directory=directory, manifest={"artifacts": {"mcp": artifact}})
            self.manager.target_from_operation_record.return_value = ({}, target)
            settings, selected = desktop.select(self.root, self.manager, self.digest)
            self.assertEqual(selected, artifact)
            self.assertEqual(settings["DEVLOG_MCP_JAR"], str(directory / "mcp.artifact"))
            self.assertEqual(settings["DEVLOG_MCP_MODE"], "production")
            self.assertEqual(settings["DEVLOG_BACKEND_BASE_URL"], "http://127.0.0.1:18092")

    def test_disposable_or_unfinished_operation_refused_before_provenance(self):
        for item, key, value in ((self.distribution, "installationScope", "DISPOSABLE"),
                                 (self.distribution, "installationScope", "ONE_TIME_SOURCE_UPDATE"),
                                 (self.record, "lastProvenStage", "DEPLOYMENT_VERIFIED"),
                                 (self.record, "installationId", "other")):
            with patch.dict(item, {key: value}), self.assertRaises(RuntimeError):
                desktop.select(self.root, self.manager, self.digest)
        self.manager.target_from_operation_record.assert_not_called()
        self.distribution["operationsManifestSha256"] = "e" * 64
        self.manager.target_from_operation_record.return_value = ({}, Mock(
            candidate_directory=self.root, manifest={"artifacts": {"mcp": {"sha256": "c" * 64}}}))
        desktop.select(self.root, self.manager, self.digest)
        self.manager.verify_operations_successor_continuity.assert_called_with(
            self.root, {"operationId": "activation"},
            {"operationsManifestSha256": self.digest},
        )

    def test_consumed_source_receipt_requires_verified_released_destination(self):
        self.manager.maintenance.read_record.return_value = None
        self.manager.released_transition.side_effect = RuntimeError("no permanent designation")
        with self.assertRaisesRegex(RuntimeError, "no permanent designation"):
            desktop.select(self.root, self.manager, self.digest)
        self.manager.target_from_operation_record.assert_not_called()
        self.manager.released_transition.side_effect = None
        self.manager.released_transition.return_value = self.record
        self.distribution["installationScope"] = "ONE_TIME_SOURCE_UPDATE"
        self.manager.target_from_operation_record.return_value = (
            {}, Mock(candidate_directory=self.root, manifest={"artifacts": {"mcp": {"sha256": "c" * 64}}}))
        settings, _ = desktop.select(self.root, self.manager, self.digest)
        self.assertEqual(settings["DEVLOG_MCP_JAR"], str(self.root / "mcp.artifact"))

    def test_runtime_mismatch_or_unsafe_client_refuses_selection(self):
        self.manager.target_from_operation_record.return_value = ({}, Mock())
        self.manager.observe_target.side_effect = RuntimeError("wrong runtime")
        with self.assertRaisesRegex(RuntimeError, "wrong runtime"):
            desktop.select(self.root, self.manager, self.digest)
        self.manager.observe_target.side_effect = None
        self.secret.chmod(0o644)
        with self.assertRaisesRegex(RuntimeError, "private client"):
            desktop.select(self.root, self.manager, self.digest)


VERIFY = ["gh", "attestation", "verify"]


class SignatureChecksTest(unittest.TestCase):
    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.root = Path(private.name)
        self.archive = self.root / "archive"
        self.archive.write_bytes(b"signed")
        self.run_command = Mock(side_effect=lambda command, **_: subprocess.CompletedProcess(command, 0, "[1]", ""))
        self.checks = desktop.SignatureChecks(self.run_command)

    def test_identical_content_is_verified_once_wherever_it_is_stored(self):
        copy = self.root / "copy"
        copy.write_bytes(b"signed")
        for path in (self.archive, copy, self.archive):
            self.assertEqual(self.checks([*VERIFY, str(path)], timeout=1).stdout, "[1]")
        self.run_command.assert_called_once()

    def test_changed_content_argument_or_option_is_verified_again(self):
        self.checks([*VERIFY, str(self.archive)], timeout=1)
        self.checks([*VERIFY, str(self.archive), "--source-digest", "other"], timeout=1)
        self.checks([*VERIFY, str(self.archive)], timeout=2)
        self.archive.write_bytes(b"forged")
        self.checks([*VERIFY, str(self.archive)], timeout=1)
        self.assertEqual(self.run_command.call_count, 4)

    def test_failure_is_never_kept(self):
        self.run_command.side_effect = lambda command, **_: subprocess.CompletedProcess(command, 1, "", "no")
        for _ in range(2):
            self.assertEqual(self.checks([*VERIFY, str(self.archive)]).returncode, 1)
        self.run_command.side_effect = OSError("gh is unavailable")
        for _ in range(2):
            with self.assertRaises(OSError):
                self.checks([*VERIFY, str(self.archive)])
        self.assertEqual(self.run_command.call_count, 4)

    def test_file_replaced_during_verification_is_not_kept(self):
        def replace(command, **_):
            self.archive.write_bytes(b"replaced")
            return subprocess.CompletedProcess(command, 0, "[1]", "")
        self.run_command.side_effect = replace
        self.checks([*VERIFY, str(self.archive)])
        self.archive.write_bytes(b"signed")
        self.checks([*VERIFY, str(self.archive)])
        self.assertEqual(self.run_command.call_count, 2)

    def test_other_commands_and_closed_checks_pass_straight_through(self):
        for command in (["docker", "ps"], ["gh", "api", "user"]):
            self.checks(command)
            self.checks(command)
        self.checks([*VERIFY, str(self.archive)])
        self.checks.close()
        self.checks([*VERIFY, str(self.archive)])
        self.assertEqual(self.run_command.call_count, 6)

    def test_simultaneous_duplicates_wait_for_one_verification(self):
        def slow(command, **_):
            time.sleep(0.05)
            return subprocess.CompletedProcess(command, 0, "[1]", "")
        self.run_command.side_effect = slow
        threads = [threading.Thread(target=self.checks, args=([*VERIFY, str(self.archive)],)) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.run_command.assert_called_once()


class VerifyAheadTest(unittest.TestCase):
    """A manager double whose checks reach gh through subprocess.run, as the installed one does."""

    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.root = Path(private.name)
        self.lock = threading.Lock()
        self.calls, self.running, self.peak, self.invalid = [], 0, 0, None
        self.enterContext(patch.object(subprocess, "run", self.gh))
        self.checks = desktop.SignatureChecks(subprocess.run)
        subprocess.run = self.checks
        for name in ("current", "original"):
            (self.root / "development-candidates" / name).mkdir(parents=True)
        (self.root / ".source-update-receipt.json").write_text(
            '{"target":{"distribution":{"candidateManifestSha256":"original"}}}')
        self.transitions = [f"m{number}" for number in range(8)]
        for name in self.transitions:
            directory = self.root / "transitions" / name
            directory.mkdir(parents=True)
            (directory / "operations.tar.gz").write_text("archive " + name)
            (directory / "attestation.sigstore.jsonl").write_text("bundle " + name)
        evidence = self.root / "retrospective" / "m16" / "evidence"
        evidence.mkdir(parents=True)
        for name in ("ops15", "ops16"):
            (evidence / f"{name}-archive.tar.gz").write_text("archive " + name)
            (evidence / f"{name}-attestation.sigstore.jsonl").write_text("bundle " + name)
        self.manager = SimpleNamespace(
            OPERATIONS_TRANSITION_HISTORY="transitions", OPERATIONS_RETROSPECTIVE_HISTORY="retrospective",
            FIRST_OPERATIONS_TRANSITION={"predecessor": {"manifestSha256": "m15"},
                                         "successor": {"manifestSha256": "m16"}},
            operations=SimpleNamespace(VERSIONS_DIR="operations",
                                       verify_directory=lambda path, digest: (path, {"id": digest})),
            development_candidate=SimpleNamespace(verify_candidate=self.verify_candidate,
                                                  verify_attestation=self.verify_attestation),
            verify_operations_provenance=self.verify_operations_provenance,
        )

    def gh(self, command, **_):
        with self.lock:
            self.running += 1
            self.peak = max(self.peak, self.running)
            subject = Path(command[3])
            self.calls.append(subject.read_text() if subject.is_file() else command[3])
        time.sleep(0.02)
        with self.lock:
            self.running -= 1
        return subprocess.CompletedProcess(command, int(command[3] == self.invalid), "[1]", "")

    def verify_attestation(self, subject, manifest, digest):
        if subprocess.run([*VERIFY, str(subject), digest]).returncode:
            raise RuntimeError("invalid signature")
        return [digest]

    def verify_candidate(self, directory, *, verifier=None):
        verifier = verifier or self.verify_attestation
        evidence = [verifier(f"oci://{directory.name}/{part}", {}, part) for part in ("payload", "backend")]
        if evidence != [["payload"], ["backend"]]:
            raise RuntimeError("evidence differs")

    def verify_operations_provenance(self, archive, manifest, bundle):
        if subprocess.run([*VERIFY, str(archive), manifest["id"], "--bundle", str(bundle)]).returncode:
            raise RuntimeError("invalid signature")

    def required_checks(self):
        for name in ("original", "current", "current"):
            self.verify_candidate(self.root / "development-candidates" / name)
        for name in self.transitions:
            directory = self.root / "transitions" / name
            self.verify_operations_provenance(directory / "operations.tar.gz", {"id": name},
                                              directory / "attestation.sigstore.jsonl")

    def test_every_signature_is_verified_once_with_at_most_six_at_a_time(self):
        desktop.verify_signatures_ahead(self.root, self.manager, "current")
        self.assertEqual(len(self.calls), 14)
        self.assertEqual(len(set(self.calls)), 14)
        self.assertTrue(1 < self.peak <= 6, self.peak)
        self.required_checks()
        self.assertEqual(len(self.calls), 14)

    def test_invalid_signature_found_ahead_is_still_refused_by_the_required_check(self):
        self.invalid = "oci://current/backend"
        desktop.verify_signatures_ahead(self.root, self.manager, "current")
        with self.assertRaisesRegex(RuntimeError, "invalid signature"):
            self.required_checks()
        self.assertEqual(self.calls.count(self.invalid), 2)

    def test_archive_changed_after_verification_is_verified_again(self):
        desktop.verify_signatures_ahead(self.root, self.manager, "current")
        (self.root / "transitions" / "m3" / "operations.tar.gz").write_text("forged")
        self.required_checks()
        self.assertEqual(self.calls[14:], ["forged"])

    def test_unreadable_material_only_leaves_the_work_to_the_required_checks(self):
        (self.root / ".source-update-receipt.json").write_text("{")
        self.manager.operations.verify_directory = Mock(side_effect=RuntimeError("incomplete"))
        desktop.verify_signatures_ahead(self.root, self.manager, "current")
        self.assertEqual(sorted(self.calls), ["oci://current/backend", "oci://current/payload"])
        self.required_checks()
        self.assertEqual(len(self.calls), 12)


class LauncherTest(unittest.TestCase):
    """main() with a real installed manager module, so import-time bindings are exercised."""

    def launch(self, returncode):
        with tempfile.TemporaryDirectory() as private:
            root = Path(private).resolve()
            digest = "d" * 64
            directory = root / "operations" / digest
            directory.mkdir(parents=True)
            (directory / "deploy.py").write_text(
                "import os, subprocess\n"
                "assert os.environ['DEVLOG_SIGNATURE_RETRY_SECONDS'] == '60'\n"
                "def check(run=subprocess.run):\n"
                "    if run(['gh', 'attestation', 'verify', 'x']).returncode: raise RuntimeError('refused')\n")
            (directory / "mcp_runtime.py").write_text(
                "import subprocess\nRUN = subprocess.run\ndef main(): return RUN\n")
            operations = SimpleNamespace(
                HEX=SimpleNamespace(fullmatch=lambda value: True), VERSIONS_DIR="operations",
                selected_digest=lambda _: digest,
                verify_directory=lambda *_: (None, {"files": dict.fromkeys(
                    ("deploy.py", "mcp_runtime.py", "development_candidate.py"))}))
            genuine = desktop.load
            run = Mock(return_value=subprocess.CompletedProcess([], returncode, "[1]", ""))

            def select(_, manager, __, *, verify_ahead):
                self.assertIs(verify_ahead, desktop.verify_signatures_ahead)
                manager.check()
                manager.check()
                return {}, {}

            with patch.object(subprocess, "run", run), patch.object(desktop, "select", select), \
                    patch.dict(os.environ), patch.object(
                        desktop, "load",
                        lambda name, path: operations if name == "launcher_operations" else genuine(name, path)):
                try:
                    return desktop.main(root, digest), run
                finally:
                    self.assertIs(subprocess.run, run)

    def test_reuse_covers_the_installed_manager_and_ends_before_the_server_starts(self):
        started_with, run = self.launch(0)
        run.assert_called_once()
        self.assertIs(started_with, run)

    def test_an_installed_manager_may_retry_and_its_explanation_reaches_the_operator(self):
        with patch.dict(os.environ):
            with self.assertRaises(RuntimeError):
                self.launch(1)
        failure = RuntimeError("private detail")
        failure.signature_explanation = "GitHub could not be reached"
        general = RuntimeError("private path")
        general.__cause__ = failure
        self.assertEqual(desktop.signature_explanation(general), " Cause: GitHub could not be reached.")
        self.assertEqual(desktop.signature_explanation(RuntimeError("private detail")), "")

    def test_refused_signature_prevents_startup(self):
        with self.assertRaisesRegex(RuntimeError, "refused"):
            self.launch(1)
