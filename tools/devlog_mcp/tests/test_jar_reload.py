"""Story 0270 Phase A4: hot reload of the MCP server jar, against a real stdio child."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).parents[1] / "runtime.py"
SPEC = importlib.util.spec_from_file_location("devlog_runtime_reload", MODULE_PATH)
assert SPEC and SPEC.loader
runtime = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runtime)

FAKE_SERVER = Path(__file__).parent / "fake_mcp_server.py"
REAL_POPEN = runtime.subprocess.Popen
CAPABILITIES = {"tools": {"listChanged": True}, "resources": {"listChanged": True}, "prompts": {}}


def fake_popen(command, *args, **kwargs):
    """Run the fake server instead of ``java -jar <jar>`` (the jar is its JSON spec)."""
    if command[:2] == ["java", "-jar"]:
        command = [sys.executable, str(FAKE_SERVER), command[2]]
    return REAL_POPEN(command, *args, **kwargs)


def write_spec(path: Path, **spec) -> None:
    """Install a spec atomically, like the deploy command does."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(spec), encoding="utf-8")
    os.replace(temporary, path)


class JarReloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(tempfile.mkdtemp())
        self.state = self.directory / "instance"
        self.state.mkdir()
        runtime.write_manifest(self.state, "test", os.getpid(), None)
        self.jar = self.directory / "mcp-server.jar"
        write_spec(self.jar, tools=["alpha"], capabilities=CAPABILITIES, version="A")
        self.stdout = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        self.patches = [
            patch.object(runtime.subprocess, "Popen", side_effect=fake_popen),
            patch.object(runtime.sys, "stdout", self.stdout),
        ]
        for active in self.patches:
            active.start()
        self.writer = runtime.EventWriter(self.state, "test")
        self.session = runtime.RuntimeSession(
            {
                "jar": str(self.jar), "jar_watch_seconds": "0",
                "renewal_margin_seconds": "60", "renewal_cooldown_seconds": "0", "minimum_lease_seconds": "5",
                "token_retry_backoff_seconds": "0", "issuer_uri": "test", "jwks_uri": "test",
                "actor_client_id": "test", "core_base_url": "http://127.0.0.1:1",
            },
            self.state, self.writer, runtime.TokenLease("token", time.time() + 3600),
        )
        self.session.reload_quiet_timeout = 5
        self.session.handshake_deadline = time.monotonic() + 10
        self.session.start_child()
        self.request(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
        self.notify("notifications/initialized")
        self.wait_for(lambda: self.response(1) is not None)

    def tearDown(self) -> None:
        self.session.request_stop()
        child = self.session.child
        if child is not None and child.poll() is None:
            child.terminate()
            child.wait(timeout=5)
        for active in reversed(self.patches):
            active.stop()

    # --- helpers -----------------------------------------------------------------

    def request(self, request_id: int, method: str, params: dict | None = None) -> None:
        message = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}
        self.session.forward(json.dumps(message).encode() + b"\n", message)

    def notify(self, method: str) -> None:
        message = {"jsonrpc": "2.0", "method": method}
        self.session.forward(json.dumps(message).encode() + b"\n", message)

    def lines(self) -> list[dict]:
        self.stdout.flush()
        raw = self.stdout.buffer.getvalue().decode("utf-8")
        return [json.loads(line) for line in raw.splitlines() if line.strip()]

    def response(self, request_id: int) -> dict | None:
        return next((line for line in self.lines() if line.get("id") == request_id), None)

    def events(self, name: str) -> list[dict]:
        path = self.state / "events.jsonl"
        if not path.exists():
            return []
        return [event for event in map(json.loads, path.read_text(encoding="utf-8").splitlines())
                if event["event"] == name]

    @staticmethod
    def wait_for(condition, timeout: float = 10.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if condition():
                return
            time.sleep(0.05)
        raise AssertionError("condition not met in time")

    def install(self, **spec) -> tuple[Path, str]:
        write_spec(self.jar, **spec)
        return runtime.snapshot_jar(self.jar, self.state)

    # --- tests (acceptance criteria of phase-a4-mcp-hot-reload.md) ---------------

    def test_child_runs_from_a_private_snapshot(self) -> None:  # AC1
        manifest = json.loads((self.state / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["jarSha256"], runtime.file_sha256(self.jar))
        self.assertTrue(str(self.session.loaded_jar).startswith(str(self.state / "jar")))
        self.jar.unlink()
        self.request(2, "tools/list")
        self.wait_for(lambda: self.response(2) is not None)
        self.assertEqual([tool["name"] for tool in self.response(2)["result"]["tools"]], ["alpha"])

    def test_reload_swaps_child_replays_handshake_and_notifies_client(self) -> None:  # AC3, AC4
        old_child = self.session.child
        snapshot, sha = self.install(tools=["alpha", "beta"], capabilities=CAPABILITIES, version="B")

        self.assertTrue(self.session.reload_jar(snapshot, sha))

        self.assertIsNot(self.session.child, old_child)
        self.assertIsNotNone(old_child.poll())
        notifications = [line["method"] for line in self.lines() if "method" in line]
        self.assertEqual(notifications, ["notifications/tools/list_changed", "notifications/resources/list_changed"])
        self.assertEqual(sum(1 for line in self.lines() if line.get("id") == 1), 1, "replayed initialize leaked")
        completed = self.events("MCP_JAR_RELOAD_COMPLETED")
        self.assertEqual(completed[-1]["newSha256"], sha)
        self.assertEqual(completed[-1]["listChangedNotified"], ["tools", "resources"])
        self.assertEqual(json.loads((self.state / "manifest.json").read_text())["jarSha256"], sha)
        self.request(3, "tools/list")
        self.wait_for(lambda: self.response(3) is not None)
        self.assertEqual([tool["name"] for tool in self.response(3)["result"]["tools"]], ["alpha", "beta"])

    def test_failed_reload_rolls_back_and_keeps_serving(self) -> None:  # AC5
        previous_sha = self.session.loaded_jar_sha
        snapshot, sha = self.install(tools=["broken"], fail_initialize=True)

        self.assertTrue(self.session.reload_jar(snapshot, sha))

        failed = self.events("MCP_JAR_RELOAD_FAILED")[-1]
        self.assertTrue(failed["rolledBack"])
        self.assertEqual(failed["restoredSha256"], previous_sha)
        self.assertEqual(self.session.loaded_jar_sha, previous_sha)
        self.assertFalse(self.session.replacement_failed.is_set())
        self.request(4, "tools/list")
        self.wait_for(lambda: self.response(4) is not None)
        self.assertEqual([tool["name"] for tool in self.response(4)["result"]["tools"]], ["alpha"])

    def test_reload_waits_for_the_in_flight_request(self) -> None:  # AC3
        write_spec(self.jar, tools=["alpha"], capabilities=CAPABILITIES, list_delay_ms=1200, version="slow")
        snapshot, sha = runtime.snapshot_jar(self.jar, self.state)
        self.assertTrue(self.session.reload_jar(snapshot, sha))  # child now answers slowly
        self.request(5, "tools/list")
        self.assertTrue(self.session.outstanding)
        next_snapshot, next_sha = self.install(tools=["alpha", "gamma"], capabilities=CAPABILITIES, version="C")

        result: list[bool] = []
        reload = threading.Thread(target=lambda: result.append(self.session.reload_jar(next_snapshot, next_sha)))
        reload.start()
        reload.join(timeout=15)

        self.assertEqual(result, [True])
        self.assertIsNotNone(self.response(5), "in-flight request was interrupted")
        self.assertEqual([tool["name"] for tool in self.response(5)["result"]["tools"]], ["alpha"])
        self.assertEqual(self.events("MCP_JAR_RELOAD_COMPLETED")[-1]["newSha256"], next_sha)

    def test_busy_session_defers_instead_of_interrupting(self) -> None:  # AC3
        write_spec(self.jar, tools=["alpha"], capabilities=CAPABILITIES, list_delay_ms=1500, version="slow")
        snapshot, sha = runtime.snapshot_jar(self.jar, self.state)
        self.session.reload_jar(snapshot, sha)
        self.request(6, "tools/list")
        self.session.reload_quiet_timeout = 0.3
        next_snapshot, next_sha = self.install(tools=["delta"], capabilities=CAPABILITIES, version="D")

        self.assertFalse(self.session.reload_jar(next_snapshot, next_sha))
        self.assertTrue(self.events("MCP_JAR_RELOAD_DEFERRED"))
        self.wait_for(lambda: self.response(6) is not None)
        self.session.reload_quiet_timeout = 5
        self.assertTrue(self.session.reload_jar(next_snapshot, next_sha))

    def test_no_notification_for_undeclared_capabilities(self) -> None:  # AC4
        snapshot, sha = self.install(tools=["alpha"], capabilities={"tools": {}}, version="E")

        self.assertTrue(self.session.reload_jar(snapshot, sha))
        self.assertFalse([line for line in self.lines() if "method" in line])
        self.assertEqual(self.events("MCP_JAR_RELOAD_COMPLETED")[-1]["listChangedNotified"], [])


class ReloadDiagnosticCodeTests(unittest.TestCase):  # Story 0270 A3b-D5
    def test_reload_codes_are_informational_not_unknown_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            writer = runtime.EventWriter(Path(raw), "codes")
            for code in ("JAR_RELOAD", "JAR_RELOAD_INITIALIZE_RESPONSE", "SESSION_BUSY"):
                writer.write("MCP_TEST", code=code)
            events = [json.loads(line) for line in (Path(raw) / "events.jsonl").read_text().splitlines()]
            self.assertEqual([event.get("code") for event in events],
                             ["JAR_RELOAD", "JAR_RELOAD_INITIALIZE_RESPONSE", "SESSION_BUSY"])
            self.assertFalse(any("MCP_UNKNOWN_DIAGNOSTIC" in json.dumps(event) for event in events))


class JarWatcherTests(unittest.TestCase):  # AC2
    def make_session(self, directory: Path, jar: Path, interval: str):
        session = runtime.RuntimeSession(
            {"jar": str(jar), "jar_watch_seconds": interval},
            directory, runtime.EventWriter(directory, "watch"), runtime.TokenLease("token", time.time() + 3600))
        session.loaded_jar, session.loaded_jar_sha = runtime.snapshot_jar(jar, directory)
        return session

    def test_new_stable_content_requests_exactly_one_reload_and_same_content_none(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            runtime.write_manifest(directory, "watch", os.getpid(), None)
            jar = directory / "server.jar"
            write_spec(jar, tools=["alpha"])
            session = self.make_session(directory, jar, "0.05")
            calls: list[str] = []
            with patch.object(session, "reload_jar", side_effect=lambda snapshot, sha: calls.append(sha) or True):
                watcher = threading.Thread(target=session.watch_jar, daemon=True)
                watcher.start()
                time.sleep(0.3)
                write_spec(jar, tools=["alpha"])  # same content, new inode
                time.sleep(0.3)
                self.assertEqual(calls, [])
                write_spec(jar, tools=["alpha", "beta"])
                deadline = time.monotonic() + 3
                while not calls and time.monotonic() < deadline:
                    time.sleep(0.05)
                session.loaded_jar_sha = calls[0] if calls else None
                time.sleep(0.3)
                session.request_stop()
                watcher.join(timeout=3)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0], runtime.file_sha256(jar))

    def test_watcher_disabled_with_zero_interval(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            runtime.write_manifest(directory, "watch", os.getpid(), None)
            jar = directory / "server.jar"
            write_spec(jar, tools=["alpha"])
            session = self.make_session(directory, jar, "0")
            done = threading.Thread(target=session.watch_jar)
            done.start()
            done.join(timeout=1)
            self.assertFalse(done.is_alive())


if __name__ == "__main__":
    unittest.main()
