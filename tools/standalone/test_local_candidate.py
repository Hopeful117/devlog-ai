"""The local candidate boundary is explicit on both sides and never authorizes production."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import historical_migration as migration
import local_candidate


def prepared_target(base: Path, manifest: str = "a" * 64) -> Path:
    root = base / "rehearsal-test" / "root"
    root.mkdir(parents=True)
    (root / ".project").write_text("devlog-0123456789abcdef\n", encoding="ascii")
    (root / "compose.sh").write_text(
        'python3 -I "$root/maintenance.py" compose-release-guard "$root"\n'
        'python3 -I "$root/maintenance.py" run-locked "$root"\n'
        'python3 -I "$root/maintenance.py" compose-guard "$root"\n'
        'python3 -I "$root/maintenance.py" compose-profile "$root"\n', encoding="utf-8")
    (root / ".target-preparation.json").write_text(json.dumps({
        "state": "EMPTY_STORAGE_PREPARED", "manifestSha256": manifest,
        "applicationServicesStarted": False, "flywayExecuted": False,
    }), encoding="utf-8")
    return root


class LocalCandidateBoundaryTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)

    def test_mark_target_requires_a_disposable_path_and_an_empty_prepared_target(self):
        outside = self.base / "root"
        outside.mkdir()
        (outside / ".project").write_text("devlog-0123456789abcdef\n", encoding="ascii")
        (outside / ".target-preparation.json").write_text(json.dumps({
            "state": "EMPTY_STORAGE_PREPARED", "manifestSha256": "a" * 64,
            "applicationServicesStarted": False, "flywayExecuted": False,
        }), encoding="utf-8")
        with self.assertRaisesRegex(migration.MigrationBlocked, "rehearsal directory"):
            local_candidate.mark_target(outside, "a" * 64)

    def test_mark_target_refuses_a_started_target(self):
        root = prepared_target(self.base)
        (root / ".target-preparation.json").write_text(json.dumps({
            "state": "EMPTY_STORAGE_PREPARED", "manifestSha256": "a" * 64,
            "applicationServicesStarted": True, "flywayExecuted": False,
        }), encoding="utf-8")
        with self.assertRaisesRegex(migration.MigrationBlocked, "never-started"):
            local_candidate.mark_target(root, "a" * 64)

    def test_marked_target_is_refused_by_the_official_gate_and_the_production_cli(self):
        root = prepared_target(self.base)
        local_candidate.mark_target(root, "a" * 64)
        with self.assertRaisesRegex(migration.MigrationBlocked, "cannot satisfy official"):
            migration.verified_tooling_identity(root, "a" * 64)
        with mock.patch.object(sys, "argv", ["historical_migration.py", "preflight",
                                             "--descriptor", "x", "--target", str(root),
                                             "--target-manifest-sha256", "a" * 64]):
            with self.assertRaisesRegex(SystemExit, "local candidate entry point"):
                migration.main()

    def test_candidate_entry_refuses_unbound_cutover_commands_and_non_rehearsal_sources(self):
        for command in ("authorize-cutover", "release-target", "reconcile-operation"):
            with self.assertRaisesRegex(SystemExit, "only with a marked --target"):
                local_candidate.main([command])
        root = prepared_target(self.base)
        with self.assertRaisesRegex(SystemExit, "not marked"):
            local_candidate.main(["release-target", "--target", str(root)])
        descriptor = self.base / "descriptor.json"
        descriptor.write_text(json.dumps({"project": "devlog-ai"}), encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "rehearsal projects"):
            local_candidate.main(["preflight", "--descriptor", str(descriptor)])

    def test_candidate_entry_refuses_unmarked_targets(self):
        root = prepared_target(self.base)
        with self.assertRaisesRegex(SystemExit, "not marked"):
            local_candidate.main(["preflight", "--target", str(root)])


class RedactedDiagnosticsTest(unittest.TestCase):
    def test_output_is_bounded_and_secret_values_are_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "secrets").mkdir()
            secret = "f" * 64
            (root / "secrets" / "devlog-db").write_text(secret + "\n", encoding="ascii")
            output = (f"error: bad password {secret}\n".encode()
                      + b"line\n" * 1000)
            text = migration._bounded_redacted_output(
                output, root, {"DEVLOG_DB_PASSWORD": secret})
            self.assertNotIn(secret, text)
            self.assertLessEqual(len(text), 1500)
            self.assertIn("line", text)


if __name__ == "__main__":
    unittest.main()
