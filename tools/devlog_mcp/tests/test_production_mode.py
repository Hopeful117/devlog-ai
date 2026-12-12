"""Production mode for the DevLog MCP supervisor: explicit verified artifact, fail-closed refusals."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "runtime.py"
SPEC = importlib.util.spec_from_file_location("devlog_runtime_production", MODULE_PATH)
runtime = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(runtime)

# Outside the checkout, the workspace target tree and the temporary directories by construction.
SCRATCH_ROOT = Path.home() / ".cache" / "devlog-mcp-production-tests"


class ProductionModeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = SCRATCH_ROOT / uuid.uuid4().hex
        self.directory.mkdir(parents=True)
        self.secret = self.directory / "secret"
        self.secret.write_text("x", encoding="utf-8")
        self.jar = self.directory / "devlog-mcp.jar"
        self.jar.write_bytes(b"verified-jar-bytes")
        self.sha = hashlib.sha256(self.jar.read_bytes()).hexdigest()
        self.record = self.directory / "artifact-record.json"
        self.record.write_text(json.dumps({"asset": "devlog-mcp.jar", "sha256": self.sha}), encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.directory, ignore_errors=True)

    def configuration(self, **overrides: str) -> dict[str, str]:
        values = {
            "secret_file": str(self.secret),
            "mode": "production",
            "jar": str(self.jar),
            "artifact_record": str(self.record),
            "renewal_margin_seconds": "30",
            "renewal_cooldown_seconds": "10",
            "minimum_lease_seconds": "5",
            "token_retry_backoff_seconds": "1",
            "jar_watch_seconds": "0",
        }
        values.update(overrides)
        return values

    def test_missing_mode_fails_closed(self) -> None:
        values = self.configuration()
        del values["mode"]
        with self.assertRaisesRegex(RuntimeError, "DEVLOG_MCP_MODE must be production or development"):
            runtime.validate_configuration(values)

    def test_production_never_defaults_to_the_workspace_snapshot(self) -> None:
        with patch.dict(os.environ, {"DEVLOG_MCP_MODE": "production"}, clear=True):
            configuration = runtime.required_configuration()
        self.assertEqual(configuration["jar"], "")
        self.assertEqual(configuration["jar_watch_seconds"], "0")
        with self.assertRaisesRegex(RuntimeError, "MCP_ARTIFACT_NOT_SELECTED"):
            runtime.validate_configuration(self.configuration(jar=""))

    def test_development_defaults_to_the_snapshot_only_when_explicit(self) -> None:
        with patch.dict(os.environ, {"DEVLOG_MCP_MODE": "development"}, clear=True):
            configuration = runtime.required_configuration()
        self.assertEqual(configuration["jar"], runtime.DEVELOPMENT_SNAPSHOT_JAR)
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(runtime.required_configuration()["jar"], "")

    def test_relative_jar_path_is_refused(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "MCP_ARTIFACT_NOT_SELECTED"):
            runtime.validate_configuration(self.configuration(jar="relative/devlog-mcp.jar"))

    def test_checkout_build_and_temporary_paths_are_refused(self) -> None:
        target = self.directory / "target"
        target.mkdir()
        built = target / "devlog-mcp.jar"
        built.write_bytes(self.jar.read_bytes())
        with self.assertRaisesRegex(RuntimeError, "MCP_ARTIFACT_NOT_PRODUCTION"):
            runtime.validate_configuration(self.configuration(jar=str(built)))
        with self.assertRaisesRegex(RuntimeError, "MCP_ARTIFACT_NOT_PRODUCTION"):
            runtime.verified_production_artifact(self.configuration(jar="/tmp/devlog-mcp.jar"))

    def test_installed_layout_outside_a_checkout_is_accepted(self) -> None:
        # The supervisor is installed beside its artifacts; its own location must not disqualify them.
        installed = self.directory / "tooling" / "abc"
        installed.mkdir(parents=True)
        (installed / "runtime.py").write_text("", encoding="utf-8")
        artifacts = self.directory / "artifacts"
        artifacts.mkdir()
        jar = artifacts / "devlog-mcp.jar"
        jar.write_bytes(self.jar.read_bytes())
        self.assertEqual(runtime.verified_production_artifact(self.configuration(jar=str(jar))), self.sha)

    def test_jar_inside_a_source_checkout_is_refused(self) -> None:
        checkout = self.directory / "checkout"
        (checkout / ".git").mkdir(parents=True)
        jar = checkout / "devlog-mcp.jar"
        jar.write_bytes(self.jar.read_bytes())
        with self.assertRaisesRegex(RuntimeError, "inside a source checkout"):
            runtime.verified_production_artifact(self.configuration(jar=str(jar)))

    def test_missing_or_incomplete_record_is_refused(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "no verified artifact record"):
            runtime.validate_configuration(self.configuration(artifact_record=""))
        self.record.write_text(json.dumps({"asset": "devlog-mcp.jar"}), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            runtime.validate_configuration(self.configuration())

    def test_jar_that_does_not_match_the_record_is_refused(self) -> None:
        self.record.write_text(json.dumps({"asset": "devlog-mcp.jar", "sha256": "0" * 64}), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "does not match the verified record"):
            runtime.validate_configuration(self.configuration())

    def test_verified_artifact_is_accepted_and_pins_the_expected_digest(self) -> None:
        values = self.configuration()
        runtime.validate_configuration(values)
        self.assertEqual(values["expected_jar_sha"], self.sha)

    def test_record_for_a_different_asset_is_refused(self) -> None:
        self.record.write_text(json.dumps({"asset": "other.jar", "sha256": self.sha}), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            runtime.verified_production_artifact(self.configuration())


if __name__ == "__main__":
    unittest.main()
