"""The continuity check rehearses the launcher's history on a copy, and skips only the tested archive's signature.

The verification of a real history needs that installation; these tests cover the copy and the decisions around it.
"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "operations"))
import continuity_check as check  # noqa: E402

OLD, RELEASE, CANDIDATE = "a" * 64, "b" * 64, "c" * 64
MANIFEST = {"operationsVersion": "ops-39", "applicationTargets": ["d" * 64]}


class ContinuityCheckTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)
        self.root = self.work / "permanent"
        history = f"{check.deploy.OPERATIONS_TRANSITION_HISTORY}/{OLD}/transition.json"
        for name, text in {
            ".project": "devlog-1\n", check.operations.SELECTOR: OLD + "\n", ".env": "private", "secrets/key": "private",
            check.RECEIPT: json.dumps({"target": {
                "manifestSha256": RELEASE, "distribution": {"candidateManifestSha256": CANDIDATE}}}),
            history: json.dumps({"installationId": "devlog-1", "successorManifestSha256": OLD, "before": 1, "after": 1}),
            f"operations/{OLD}/deploy.py": "old", f"releases/{RELEASE}/release-manifest.json": "{}",
            f"releases/{OLD}/other": "", f"development-candidates/{CANDIDATE}/candidate-manifest.json": "{}",
        }.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.archive = self.work / "operations.tar.gz"
        self.archive.write_bytes(b"archive")
        self.digest = check.hashlib.sha256(b"manifest").hexdigest()

        def extract(_, staged):
            staged.mkdir()
            (staged / "deploy.py").write_text("new")
            return b"manifest"

        self.enterContext(patch.object(check.operations, "extract_archive", side_effect=extract))
        self.enterContext(patch.object(check.operations, "read_manifest_bytes", return_value=MANIFEST))

    def rehearse(self, *, bundle=None, returncode=0, chain=None, stderr=""):
        def run(command, **_):
            self.arguments = command[5:]
            copy = Path(command[5])
            self.copied = {str(path.relative_to(copy)) for path in copy.rglob("*") if path.is_file()}
            self.selected = (copy / check.operations.SELECTOR).read_text().strip()
            self.record = json.loads((copy / check.deploy.OPERATIONS_TRANSITION_HISTORY / self.digest
                                      / "transition.json").read_text())
            return subprocess.CompletedProcess(command, returncode, json.dumps(chain or [self.digest, OLD]), stderr)

        with patch.object(check.subprocess, "run", side_effect=run):
            return check.check(self.root, self.archive, bundle)

    def test_the_archive_is_recorded_after_the_installed_version_on_a_copy_without_secrets(self):
        before = {path: path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        summary = self.rehearse()
        self.assertEqual(before, {path: path.read_bytes() for path in self.root.rglob("*") if path.is_file()})
        self.assertEqual((summary["result"], summary["transitions"]), ("PASSED", 2))
        self.assertEqual(self.selected, self.digest)
        self.assertEqual((self.record["predecessorManifestSha256"], self.record["successorManifestSha256"],
                          self.record["operationsVersion"]), (OLD, self.digest, "ops-39"))
        self.assertFalse({".env", "secrets/key", f"releases/{OLD}/other"} & self.copied)

    def test_only_an_unsigned_archive_skips_its_own_provenance(self):
        self.assertEqual(self.rehearse()["archiveProvenance"], "SKIPPED_UNSIGNED")
        self.assertEqual(self.arguments[2], check.hashlib.sha256(b"archive").hexdigest())
        bundle = self.work / "bundle.jsonl"
        bundle.write_text("signed")
        self.assertEqual(self.rehearse(bundle=bundle)["archiveProvenance"], "VERIFIED")
        self.assertEqual(self.arguments[2], "")

    def test_a_refused_or_different_chain_is_refused(self):
        with self.assertRaisesRegex(SystemExit, "would not start.*exceeds its bound"):
            self.rehearse(returncode=1, stderr="continuity is cyclic or exceeds its bound")
        with self.assertRaisesRegex(SystemExit, "does not start with this version"):
            self.rehearse(chain=[self.digest, "e" * 64])

    def test_the_installed_version_is_not_rehearsed_again(self):
        (self.root / check.operations.SELECTOR).write_text(self.digest + "\n")
        transition = self.root / check.deploy.OPERATIONS_TRANSITION_HISTORY
        (transition / OLD).rename(transition / self.digest)
        with self.assertRaisesRegex(SystemExit, "already selected"):
            self.rehearse()


if __name__ == "__main__":
    unittest.main()
