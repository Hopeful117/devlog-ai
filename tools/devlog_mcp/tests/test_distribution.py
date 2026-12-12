from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.devlog_mcp import distribution
from tools.devlog_mcp import deploy as deploy_module
from tools.devlog_mcp.deploy import DeployError, deploy, prepare_verified_release


class DistributionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def write(self, path: Path, content: bytes) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    @staticmethod
    def client_config(server: dict) -> dict:
        return {"mcp": {"servers": {"devlog": {"type": "local", **server}}}}

    def test_release_requires_canonical_verifier_and_matching_checksum(self):
        jar = self.write(self.root / "release" / "devlog-mcp.jar", b"fixture")
        digest = hashlib.sha256(jar.read_bytes()).hexdigest()
        manifest = {
            "releaseVersion": "v1.2.3",
            "source": {"sha": "a" * 40, "repository": "Hopeful117/devlog-ai"},
            "workflow": {"sha": "b" * 40, "runId": 1, "attempt": 1},
            "artifacts": {"mcp": {"asset": "devlog-mcp.jar", "sha256": digest}},
        }
        (jar.parent / "release-manifest.json").write_text(json.dumps(manifest))
        with patch.object(distribution.subprocess, "run") as verify:
            verify.return_value.returncode = 0
            result = distribution.verify_release(jar.parent, self.root)
        self.assertEqual("VERIFIED", result["verification"])
        verify.assert_called_once()

        manifest["artifacts"]["mcp"]["sha256"] = "0" * 64
        (jar.parent / "release-manifest.json").write_text(json.dumps(manifest))
        with patch.object(distribution.subprocess, "run") as verify:
            verify.return_value.returncode = 0
            with self.assertRaisesRegex(distribution.DistributionError, "IDENTITY_MISMATCH"):
                distribution.verify_release(jar.parent, self.root)

    def test_failed_release_verification_never_returns_identity(self):
        release = self.root / "release"
        jar = self.write(release / "devlog-mcp.jar", b"fixture")
        (release / "release-manifest.json").write_text(json.dumps({
            "releaseVersion": "v1.2.3",
            "source": {"sha": "a" * 40, "repository": "Hopeful117/devlog-ai"},
            "workflow": {"sha": "b" * 40, "runId": 1, "attempt": 1},
            "artifacts": {"mcp": {
                "asset": "devlog-mcp.jar",
                "sha256": hashlib.sha256(jar.read_bytes()).hexdigest(),
            }},
        }))
        with patch.object(distribution.subprocess, "run") as verify:
            verify.return_value.returncode = 1
            with self.assertRaisesRegex(distribution.DistributionError, "VERIFICATION_FAILED"):
                distribution.verify_release(release, self.root)

    def test_declared_client_jar_preserves_explicit_override_without_claiming_effective(self):
        jar = self.write(self.root / "override.jar", b"override")
        config = self.root / "opencode.json"
        config.write_text(json.dumps(self.client_config({
            "command": ["python3", "tools/devlog_mcp/runtime.py"],
            "environment": {"DEVLOG_MCP_JAR": str(jar)},
            "args": ["--not-a-secret"],
        })))
        result = distribution.configured_client_jar(config)
        self.assertEqual(str(jar.resolve()), result["path"])
        self.assertEqual("EXPLICIT_OVERRIDE", result["ownership"])
        self.assertNotIn("--not-a-secret", json.dumps(result))

    def test_declared_client_jar_reads_opencode_jsonc_server_configuration(self):
        jar = self.write(self.root / "override.jar", b"fixture")
        config = self.root / "opencode.jsonc"
        config.write_text(
            '{\n  // OpenCode 2.x local MCP server\n'
            '  "mcp": {"servers": {"devlog": {\n'
            '    "type": "local",\n'
            '    "command": ["python3", "tools/devlog_mcp/runtime.py"],\n'
            f'    "environment": {{"DEVLOG_MCP_JAR": "{jar}"}},\n'
            '  }}},\n}\n',
            encoding="utf-8",
        )
        self.assertEqual(str(jar.resolve()), distribution.configured_client_jar(config)["path"])

    def test_path_divergence_is_non_success_and_does_not_change_files(self):
        selected_jar = self.write(self.root / "selected.jar", b"candidate")
        other_jar = self.write(self.root / "other.jar", b"installed")
        config = self.root / "opencode.json"
        config.write_text(json.dumps(self.client_config({
            "command": ["python3", "tools/devlog_mcp/runtime.py"],
            "environment": {"DEVLOG_MCP_JAR": str(other_jar)},
        })))
        before = other_jar.read_bytes()
        result = distribution.path_status(
            {"sha256": hashlib.sha256(selected_jar.read_bytes()).hexdigest()},
            selected_jar, selected_jar, config,
        )
        self.assertEqual("UNKNOWN", result["pathStatus"])
        self.assertEqual("UNKNOWN", result["clientIdentity"])
        self.assertEqual("MISMATCH", result["clientDeclaredIdentityStatus"])
        self.assertEqual("UNKNOWN", result["clientConfigurationResolution"])
        self.assertEqual(before, other_jar.read_bytes())

    def test_compatible_explicit_client_override_is_preserved_and_identified(self):
        selected = self.write(self.root / "selected.jar", b"same bytes")
        override = self.write(self.root / "user-owned.jar", b"same bytes")
        config = self.root / "opencode.json"
        config.write_text(json.dumps(self.client_config({
            "command": ["python3", "tools/devlog_mcp/runtime.py"],
            "environment": {"DEVLOG_MCP_JAR": str(override)},
        })))
        result = distribution.path_status(
            {"sha256": hashlib.sha256(selected.read_bytes()).hexdigest()},
            selected, selected, config,
        )
        self.assertEqual("UNKNOWN", result["pathStatus"])
        self.assertEqual("UNKNOWN", result["clientPathStatus"])
        self.assertEqual("UNKNOWN", result["clientIdentity"])
        self.assertEqual("MATCH", result["clientDeclaredIdentityStatus"])
        self.assertEqual("EXPLICIT_OVERRIDE", result["clientOverride"])
        self.assertEqual("EXPLICIT_OVERRIDE", result["clientOverride"])
        self.assertTrue(override.exists())

    def test_instance_aggregate_preserves_unknown_partial_and_zero(self):
        self.assertEqual("NO_RUNNING_INSTANCE", distribution.aggregate_instances({}))
        self.assertEqual("UNKNOWN", distribution.aggregate_instances({"one": {}}))
        self.assertEqual("PARTIAL", distribution.aggregate_instances({
            "one": {"event": "MCP_JAR_RELOAD_COMPLETED"},
            "two": {"event": "MCP_JAR_RELOAD_FAILED"},
        }))
        self.assertEqual("COMPLETED", distribution.aggregate_instances({
            "one": {"event": "MCP_JAR_RELOAD_COMPLETED"},
        }))

    def test_reconnection_is_blocked_unless_client_is_known_stopped(self):
        self.assertEqual("OPERATOR_RECONNECT_ALLOWED", distribution.reconnection_status("STOPPED"))
        self.assertEqual("OPERATOR_RECONNECT_ALLOWED", distribution.reconnection_status("DISCONNECTED"))
        self.assertEqual("BLOCKED_ACTIVE_CLIENT", distribution.reconnection_status("RUNNING"))
        self.assertEqual("UNKNOWN", distribution.reconnection_status(None))

    def test_read_only_status_redacts_command_arguments_and_reports_loaded_identity(self):
        jar = self.write(self.root / "installed.jar", b"fixture")
        digest = hashlib.sha256(jar.read_bytes()).hexdigest()
        config = self.root / "opencode.json"
        config.write_text(json.dumps(self.client_config({
            "command": ["python3", "tools/devlog_mcp/runtime.py", "--token", "do-not-report"],
            "environment": {"DEVLOG_MCP_JAR": str(jar)},
        })))
        instance = self.root / "state" / "instance-a"
        instance.mkdir(parents=True)
        (instance / "manifest.json").write_text(json.dumps({
            "state": "RUNNING", "jarSha256": digest, "authorization": "do-not-report",
        }))
        result = distribution.read_only_status(
            {"releaseVersion": "v1.2.3", "sha256": digest, "verification": "VERIFIED"},
            jar, jar, config, self.root / "state",
        )
        self.assertEqual(digest, result["selected"]["sha256"])
        self.assertEqual(digest, result["instances"]["instance-a"]["loaded"])
        self.assertEqual("COMPLETED", result["instanceOutcome"])
        self.assertEqual("UNKNOWN", result["clientAdoption"])
        self.assertEqual("UNKNOWN", result["reconnectionStatus"])
        self.assertNotIn("do-not-report", json.dumps(result))

    def test_deploy_keeps_zero_instance_as_non_success(self):
        candidate = self.write(self.root / "candidate.jar", b"candidate")
        target = self.root / "target.jar"

        def fake_probe(_candidate):
            return {"tools": [], "capabilities": {}}

        with patch("tools.devlog_mcp.deploy.wait_for_reload") as wait:
            wait.return_value = {"status": "NO_RUNNING_INSTANCE", "instances": {}}
            result = deploy(candidate, target, [], 0.1, probe_fn=fake_probe)
        self.assertEqual("NO_RUNNING_INSTANCE", result["status"])
        self.assertEqual("UNVERIFIED", result["selected"]["verification"])
        self.assertEqual("UNKNOWN", result["observedLoaded"].get("missing", "UNKNOWN"))

    def test_verified_deploy_blocks_unresolved_multiple_live_instances(self):
        candidate = self.write(self.root / "candidate.jar", b"candidate")
        target = self.write(self.root / "target.jar", b"original")
        runtime_root = self.root / "instances"
        for name in ("one", "two"):
            directory = runtime_root / name
            directory.mkdir(parents=True)
            (directory / "manifest.json").write_text(json.dumps({
                "state": "RUNNING",
                "launcherPid": os.getpid(),
            }))

        with self.assertRaisesRegex(DeployError, "MULTIPLE_ACTIVE_INSTANCES_UNRESOLVED"):
            deploy(
                candidate, target, [], 0.1,
                probe_fn=lambda _candidate: {"tools": [], "capabilities": {}},
                root=runtime_root,
                selected={"sha256": hashlib.sha256(candidate.read_bytes()).hexdigest(),
                          "verification": "VERIFIED"},
            )
        self.assertEqual(b"original", target.read_bytes())

    def test_isolated_deploy_keeps_artifact_reload_and_client_adoption_separate(self):
        candidate = self.write(self.root / "release" / "devlog-mcp.jar", b"selected")
        target = self.write(self.root / "installation" / "devlog-mcp.jar", b"old")
        digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
        instance_root = self.root / "instances"
        instance = instance_root / "instance-a"
        instance.mkdir(parents=True)
        (instance / "manifest.json").write_text(json.dumps({
            "state": "RUNNING", "launcherPid": os.getpid(),
        }))

        with patch("tools.devlog_mcp.deploy.wait_for_reload") as wait:
            wait.return_value = {
                "status": "COMPLETED",
                "instances": {
                    "instance-a": {
                        "event": "MCP_JAR_RELOAD_COMPLETED",
                        "newSha256": digest,
                    }
                },
            }
            result = deploy(
                candidate,
                target,
                [],
                0.1,
                probe_fn=lambda _candidate: {"tools": [], "capabilities": {}},
                root=instance_root,
                selected={"releaseVersion": "v1.2.3", "sha256": digest,
                          "verification": "VERIFIED"},
            )

        self.assertEqual("RELOAD_COMPLETED_ADOPTION_UNKNOWN", result["status"])
        self.assertEqual(digest, result["selected"]["sha256"])
        self.assertEqual(digest, result["installed"]["sha256"])
        self.assertEqual(digest, result["observedLoaded"]["instance-a"])
        self.assertEqual("UNKNOWN", result["clientAdoption"])

    def test_release_deploy_path_divergence_rejects_before_replacement(self):
        release = self.root / "release"
        release.mkdir()
        target = self.root / "installation.jar"
        supervisor = self.root / "supervisor.jar"
        config = self.root / "opencode.json"
        config.write_text(json.dumps(self.client_config({
            "command": ["python3", "tools/devlog_mcp/runtime.py"],
            "environment": {"DEVLOG_MCP_JAR": str(supervisor)},
        })))
        with patch.object(deploy_module, "verify_release") as verify:
            verify.return_value = {"sha256": "a" * 64, "verification": "VERIFIED"}
            output = StringIO()
            with redirect_stdout(output):
                result = deploy_module.main([
                    "--release-dir", str(release),
                    "--target", str(target),
                    "--supervisor-watch", str(supervisor),
                    "--client-config", str(config),
                ])
        self.assertEqual(2, result)
        self.assertIn("ARTIFACT_PATH_MISMATCH", output.getvalue())
        self.assertFalse(target.exists())

    def test_release_deploy_blocks_when_effective_client_configuration_is_unknown(self):
        release = self.root / "release"
        release.mkdir()
        target = self.write(self.root / "installation.jar", b"existing-client-artifact")
        original_target = target.read_bytes()
        config = self.root / "opencode.json"
        config.write_text(json.dumps(self.client_config({
            "command": ["python3", "tools/devlog_mcp/runtime.py"],
            "environment": {"DEVLOG_MCP_JAR": str(target)},
        })))
        with patch.object(deploy_module, "verify_release") as verify:
            verify.return_value = {"sha256": "a" * 64, "verification": "VERIFIED"}
            output = StringIO()
            with redirect_stdout(output):
                result = deploy_module.main([
                    "--release-dir", str(release),
                    "--target", str(target),
                    "--supervisor-watch", str(target),
                    "--client-config", str(config),
                ])
        self.assertEqual(2, result)
        self.assertIn("CLIENT_EFFECTIVE_CONFIGURATION_UNKNOWN", output.getvalue())
        self.assertEqual(original_target, target.read_bytes())

    def test_verified_preparation_stages_unique_bundle_without_activation(self):
        release = self.root / "release"
        release.mkdir()
        jar = self.write(release / "devlog-mcp.jar", b"official-artifact-fixture")
        digest = hashlib.sha256(jar.read_bytes()).hexdigest()
        manifest = {"releaseVersion": "v1.2.3", "artifacts": {"mcp": {"asset": "devlog-mcp.jar", "sha256": digest}}}
        (release / "release-manifest.json").write_text(json.dumps(manifest))
        selected = {
            "releaseVersion": "v1.2.3",
            "sha256": digest,
            "verification": "VERIFIED",
        }
        prepare_root = self.root / "prepared"
        supervisor_target = self.write(self.root / "active" / "devlog-mcp.jar", b"untouched")

        result = prepare_verified_release(
            release,
            prepare_root,
            selected,
            self.root,
            [],
            probe_fn=lambda _candidate: {"tools": ["test_tool"], "capabilities": {}},
            verify_fn=lambda staged, _repository: {
                **selected,
                "path": str(staged / "devlog-mcp.jar"),
            },
        )

        prepared = Path(result["prepared"]["directory"])
        self.assertEqual("PREPARED_NOT_ACTIVATED", result["status"])
        self.assertEqual("NOT_PERFORMED", result["activation"])
        self.assertEqual("UNKNOWN", result["clientAdoption"])
        self.assertTrue((prepared / "release-manifest.json").is_file())
        self.assertFalse((prepared / "inventory.json").exists())
        self.assertTrue((prepared / "release-manifest.json").is_file())
        self.assertEqual(selected["sha256"], result["prepared"]["sha256"])
        self.assertEqual(b"untouched", supervisor_target.read_bytes())
        self.assertNotEqual(supervisor_target.resolve(), Path(result["prepared"]["artifact"]))


if __name__ == "__main__":
    unittest.main()
