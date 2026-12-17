from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


MODULE_PATH = Path(__file__).resolve().parents[1] / "candidate_evidence.py"
SPEC = importlib.util.spec_from_file_location("candidate_evidence", MODULE_PATH)
assert SPEC and SPEC.loader
evidence = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(evidence)


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, stdout=subprocess.PIPE)


class CandidateEvidenceTests(unittest.TestCase):
    def test_evidence_records_only_the_integrated_composite_gate(self) -> None:
        self.assertEqual(
            [("integrated-fast-validation-gate", "gate",
              "bash tools/release/fast-validation.sh (integrated release and standalone controls)")],
            list(evidence.CONTROL_SPECS),
        )

    def repository(self, directory: str) -> Path:
        root = Path(directory)
        git(root, "init", "-q")
        git(root, "config", "user.email", "test@example.invalid")
        git(root, "config", "user.name", "Candidate Evidence Test")
        (root / ".github/workflows").mkdir(parents=True)
        (root / ".github/workflows/quality.yml").write_text("name: quality\n")
        (root / "tools/release").mkdir(parents=True)
        (root / "tools/release/fast-validation.sh").write_text("#!/usr/bin/env bash\n")
        (root / "tools/release/runtime.py").write_text("VALUE = 1\n")
        git(root, "add", ".")
        git(root, "commit", "-qm", "initial")
        return root

    def test_identity_changes_for_staged_unstaged_and_untracked_scoped_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self.repository(directory)
            baseline = evidence.source_identity(root)

            (root / "tools/release/runtime.py").write_text("VALUE = 2\n")
            git(root, "add", "tools/release/runtime.py")
            staged = evidence.source_identity(root)
            self.assertNotEqual(baseline["stagedDiffSha256"], staged["stagedDiffSha256"])
            self.assertNotEqual(baseline["files"], staged["files"])

            (root / "tools/release/runtime.py").write_text("VALUE = 3\n")
            unstaged = evidence.source_identity(root)
            self.assertNotEqual(staged["unstagedDiffSha256"], unstaged["unstagedDiffSha256"])
            self.assertNotEqual(staged["files"], unstaged["files"])

            new_file = root / "tools/release/new_module.py"
            new_file.write_text("VALUE = 4\n")
            untracked = evidence.source_identity(root)
            self.assertNotEqual(unstaged["scopedStatusSha256"], untracked["scopedStatusSha256"])
            self.assertIn("tools/release/new_module.py", {item["path"] for item in untracked["files"]})

    def test_workflow_and_build_inputs_are_in_identity_and_cache_is_excluded(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self.repository(directory)
            baseline = evidence.source_identity(root)
            (root / ".github/workflows/quality.yml").write_text("name: changed\n")
            (root / "tools/release/__pycache__").mkdir()
            (root / "tools/release/__pycache__/hidden.pyc").write_bytes(b"cache")
            changed = evidence.source_identity(root)
            self.assertNotEqual(baseline["files"], changed["files"])
            self.assertNotIn(
                "tools/release/__pycache__/hidden.pyc",
                {item["path"] for item in changed["files"]},
            )

    def test_evidence_is_untrusted_and_same_subject_verification_refuses_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self.repository(directory)
            output = root / "evidence-output"
            record = evidence.build_evidence(
                root,
                output,
                execute=lambda *args, **kwargs: subprocess.CompletedProcess(args[0], 0, "Ran 1 test in 0s\nOK\n"),
            )
            path = Path(record["evidencePath"])
            self.assertEqual("UNTRUSTED_LOCAL", record["trust"])
            self.assertEqual("PASS", record["overallResult"])
            self.assertEqual("APPLICABLE — LOCAL ONLY", evidence.verify_evidence(path, root)["result"])

            data = json.loads(path.read_text())
            data["overallResult"] = "FAIL"
            path.write_text(json.dumps(data))
            self.assertEqual("NOT APPLICABLE", evidence.verify_evidence(path, root)["result"])

    def test_command_output_is_hashed_but_never_persisted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self.repository(directory)
            secret_marker = "SYNTHETIC_SECRET_MUST_NOT_BE_RECORDED"
            record = evidence.build_evidence(
                root,
                root / "evidence-output",
                execute=lambda *args, **kwargs: subprocess.CompletedProcess(args[0], 0, secret_marker),
            )
            serialized = json.dumps(record)
            self.assertNotIn(secret_marker, serialized)
            self.assertTrue(all("outputSha256" in check for check in record["checks"]))

    def test_identity_mutation_during_a_check_blocks_exact_subject_pass(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self.repository(directory)
            calls = 0

            def mutate_on_first_command(*args, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 1:
                    (root / "tools/release/runtime.py").write_text("VALUE = 9\n")
                return subprocess.CompletedProcess(args[0], 0, "OK\n")

            record = evidence.build_evidence(root, root / "evidence-output", execute=mutate_on_first_command)
            self.assertEqual("BLOCKED", record["checks"][0]["result"])
            self.assertFalse(record["sourceStable"])
            self.assertNotEqual("PASS", record["overallResult"])

    def test_missing_required_command_is_not_executed_not_passed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self.repository(directory)
            with patch.object(evidence.subprocess, "run", side_effect=FileNotFoundError):
                check = evidence._run_one(
                    "integrated-fast-validation-gate",
                    "bash tools/release/fast-validation.sh",
                    ["bash", "tools/release/fast-validation.sh"],
                    root,
                    root,
                )
            self.assertEqual("NOT EXECUTED", check["result"])

    def test_wrong_expected_source_sha_blocks_gate_execution(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self.repository(directory)
            with patch.dict(os.environ, {"DEVLOG_EXPECTED_SOURCE_SHA": "0" * 40}):
                execute = lambda *args, **kwargs: self.fail("gate must not run for the wrong checkout")
                record = evidence.build_evidence(
                    root, root / "evidence-output", execute=execute,
                )
            self.assertEqual("FAIL", record["checks"][0]["result"])
            self.assertEqual("FAIL", record["overallResult"])

if __name__ == "__main__":
    unittest.main()
