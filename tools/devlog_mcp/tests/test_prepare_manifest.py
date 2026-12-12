"""MCP preparation uses the signed release manifest as artifact identity; no inventory.json."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tools.devlog_mcp import deploy  # noqa: E402

SCRATCH_ROOT = Path.home() / ".cache" / "devlog-mcp-prepare-tests"


class PrepareFromManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.base = SCRATCH_ROOT / uuid.uuid4().hex
        self.release = self.base / "release"
        self.release.mkdir(parents=True)
        self.jar_bytes = b"official-jar-bytes"
        self.sha = hashlib.sha256(self.jar_bytes).hexdigest()
        (self.release / "devlog-mcp.jar").write_bytes(self.jar_bytes)
        (self.release / "devlog-compatibility.json").write_text("{}", encoding="utf-8")
        self.manifest = {"artifacts": {"mcp": {"asset": "devlog-mcp.jar", "sha256": self.sha}}}
        (self.release / "release-manifest.json").write_text(json.dumps(self.manifest), encoding="utf-8")
        self.prepare_root = self.base / "prepared"

    def tearDown(self) -> None:
        shutil.rmtree(self.base, ignore_errors=True)

    def prepare(self):
        return deploy.prepare_verified_release(
            self.release, self.prepare_root, {"sha256": self.sha}, ROOT, ["get_engineering_context"],
            probe_fn=lambda path: {"tools": ["get_engineering_context", "search_project_history"]},
            verify_fn=lambda directory, repository_root: {"sha256": self.sha},
        )

    def test_prepares_without_any_inventory_file(self) -> None:
        self.assertFalse((self.release / "inventory.json").exists())
        result = self.prepare()
        self.assertEqual(result["status"], "PREPARED_NOT_ACTIVATED")
        self.assertEqual(result["prepared"]["sha256"], self.sha)
        self.assertEqual(result["activation"], "NOT_PERFORMED")

    def test_manifest_identity_mismatch_is_refused_before_probing(self) -> None:
        self.manifest["artifacts"]["mcp"]["sha256"] = "0" * 64
        (self.release / "release-manifest.json").write_text(json.dumps(self.manifest), encoding="utf-8")
        with self.assertRaises(deploy.DeployError) as refusal:
            self.prepare()
        self.assertEqual(refusal.exception.code, "MCP_ARTIFACT_IDENTITY_MISMATCH")

    def test_missing_manifest_identity_is_an_incomplete_bundle(self) -> None:
        del self.manifest["artifacts"]["mcp"]["sha256"]
        (self.release / "release-manifest.json").write_text(json.dumps(self.manifest), encoding="utf-8")
        with self.assertRaises(deploy.DeployError) as refusal:
            self.prepare()
        self.assertEqual(refusal.exception.code, "RELEASE_BUNDLE_INCOMPLETE")

    def test_the_staged_copy_contains_the_complete_verified_release_set(self) -> None:
        result = self.prepare()
        staged = sorted(path.name for path in Path(result["prepared"]["directory"]).iterdir())
        self.assertEqual(staged, ["devlog-compatibility.json", "devlog-mcp.jar", "release-manifest.json"])


if __name__ == "__main__":
    unittest.main()
