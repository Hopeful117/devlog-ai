"""Story 0270 Phase A4 (A4-D6): agent-drivable MCP server deploy command."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.devlog_mcp import deploy  # noqa: E402
from tools.devlog_mcp.runtime import file_sha256  # noqa: E402

FAKE_SERVER = Path(__file__).parent / "fake_mcp_server.py"


def spec_file(directory: Path, name: str, **spec) -> Path:
    path = directory / name
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def fake_probe(jar: Path, timeout: float = 30.0):
    return deploy.probe(jar, timeout, command=[sys.executable, str(FAKE_SERVER), str(jar)])


def running_instance(root: Path, name: str, events: list[dict]) -> Path:
    directory = root / name
    directory.mkdir(parents=True)
    (directory / "manifest.json").write_text(json.dumps({"state": "RUNNING", "launcherPid": os.getpid()}))
    (directory / "events.jsonl").write_text("".join(json.dumps(event) + "\n" for event in events))
    return directory


class ProbeTests(unittest.TestCase):
    def test_probe_returns_capabilities_and_sorted_tools(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            jar = spec_file(Path(raw), "candidate.jar", tools=["zeta", "alpha"],
                            capabilities={"tools": {"listChanged": True}})
            result = fake_probe(jar)
            self.assertEqual(result["tools"], ["alpha", "zeta"])
            self.assertEqual(result["capabilities"], {"tools": {"listChanged": True}})

    def test_probe_fails_closed_when_the_server_dies(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            jar = spec_file(Path(raw), "broken.jar", fail_initialize=True)
            with self.assertRaises(deploy.DeployError) as raised:
                fake_probe(jar, timeout=10)
            self.assertEqual(raised.exception.code, "PROBE_PROCESS_EXITED")


class DeployTests(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = tempfile.TemporaryDirectory()
        self.directory = Path(self.raw.name)
        self.target = spec_file(self.directory, "installed.jar", tools=["alpha"], version="old")
        self.root = self.directory / "state"
        self.root.mkdir()

    def tearDown(self) -> None:
        self.raw.cleanup()

    def test_missing_expected_tool_installs_nothing(self) -> None:  # AC6
        before = file_sha256(self.target)
        candidate = spec_file(self.directory, "candidate.jar", tools=["alpha"], version="new")
        with self.assertRaises(deploy.DeployError) as raised:
            deploy.deploy(candidate, self.target, ["beta"], 1, probe_fn=fake_probe, root=self.root)
        self.assertEqual(raised.exception.code, "PROBE_MISSING_TOOLS")
        self.assertEqual(file_sha256(self.target), before)

    def test_probe_failure_installs_nothing(self) -> None:  # AC6
        before = file_sha256(self.target)
        candidate = spec_file(self.directory, "candidate.jar", fail_initialize=True)
        with self.assertRaises(deploy.DeployError):
            deploy.deploy(candidate, self.target, [], 1, probe_fn=lambda jar: fake_probe(jar, 10), root=self.root)
        self.assertEqual(file_sha256(self.target), before)

    def test_successful_deploy_installs_atomically_and_reports_completed_reload(self) -> None:  # AC6
        candidate = spec_file(self.directory, "candidate.jar", tools=["alpha", "beta"],
                              capabilities={"tools": {"listChanged": True}}, version="new")
        sha = file_sha256(candidate)
        running_instance(self.root, "instance-1", [
            {"event": "MCP_JAR_RELOAD_COMPLETED", "newSha256": sha, "listChangedNotified": ["tools"]}])

        result = deploy.deploy(candidate, self.target, ["beta"], 5, probe_fn=fake_probe, root=self.root)

        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(result["sha256"], sha)
        self.assertEqual(result["toolCount"], 2)
        self.assertEqual(result["listChangedDeclared"], ["tools"])
        self.assertEqual(file_sha256(self.target), sha)
        self.assertFalse(list(self.directory.glob(".installed.jar.*.tmp")))

    def test_rolled_back_reload_is_reported_as_failed(self) -> None:
        candidate = spec_file(self.directory, "candidate.jar", tools=["alpha"], version="bad")
        sha = file_sha256(candidate)
        running_instance(self.root, "instance-1", [
            {"event": "MCP_JAR_RELOAD_FAILED", "newSha256": sha, "rolledBack": True}])

        result = deploy.deploy(candidate, self.target, [], 5, probe_fn=fake_probe, root=self.root)

        self.assertEqual(result["status"], "FAILED")
        self.assertTrue(result["instances"]["instance-1"]["rolledBack"])

    def test_identical_jar_is_unchanged_and_not_reinstalled(self) -> None:
        result = deploy.deploy(self.target, self.target, [], 1, probe_fn=fake_probe, root=self.root)
        self.assertEqual(result["status"], "UNCHANGED")

    def test_wait_reports_timeout_and_absent_instances(self) -> None:
        self.assertEqual(deploy.wait_for_reload("abc", 0.1, self.root)["status"], "NO_RUNNING_INSTANCE")
        running_instance(self.root, "instance-1", [])
        outcome = deploy.wait_for_reload("abc", 0.2, self.root, poll=0.05)
        self.assertEqual(outcome["status"], "TIMEOUT")
        self.assertEqual(outcome["waitingFor"], ["instance-1"])

    def test_stopped_or_dead_instances_are_ignored(self) -> None:
        directory = self.root / "stopped"
        directory.mkdir()
        (directory / "manifest.json").write_text(json.dumps({"state": "STOPPED", "launcherPid": os.getpid()}))
        dead = self.root / "dead"
        dead.mkdir()
        (dead / "manifest.json").write_text(json.dumps({"state": "RUNNING", "launcherPid": 2 ** 22 + 12345}))
        self.assertEqual(deploy.running_instances(self.root), [])


if __name__ == "__main__":
    unittest.main()
