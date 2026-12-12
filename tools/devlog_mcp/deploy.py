"""Agent-drivable deployment of the DevLog MCP server jar (Story 0270 Phase A4).

Usage::

    python3 -m tools.devlog_mcp.deploy --release-dir PATH --prepare-root PATH
    python3 -m tools.devlog_mcp.deploy --release-dir PATH --target PATH
        --supervisor-watch PATH --client-config PATH [--expect-tool NAME ...]

Steps (A4-D6):

1. Probe the candidate jar standalone over stdio (``initialize`` then
   ``tools/list``) with a dummy token and no backend. Any failure, or a missing
   ``--expect-tool``, stops here and nothing is installed.
2. Install it at the configured ``DEVLOG_MCP_JAR`` path with an atomic rename.
3. Wait for the running supervisor(s) to report ``MCP_JAR_RELOAD_COMPLETED`` or
   ``MCP_JAR_RELOAD_FAILED`` for the new SHA-256.
4. Print a JSON result on stdout. The exit code is 0 only when the reload
   completed.

No secret is read or printed: the probe uses a dummy bearer token.
"""

from __future__ import annotations

import argparse
import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Iterable

try:  # installed operations directory (flat names, ADR-090 D19)
    from mcp_runtime import file_sha256, state_root
    from mcp_distribution import (
        DistributionError,
        aggregate_instances,
        path_status,
        verify_release,
    )
except ImportError:  # source checkout
    from tools.devlog_mcp.runtime import file_sha256, state_root
    from tools.devlog_mcp.distribution import (
        DistributionError,
        aggregate_instances,
        path_status,
        verify_release,
    )

PROBE_ENV = {
    "DEVLOG_MCP_BEARER_TOKEN": "deploy-probe-dummy-token",
    "KEYCLOAK_ISSUER_URI": "http://127.0.0.1:1/realms/deploy-probe",
    "KEYCLOAK_JWKS_URI": "http://127.0.0.1:1/jwks",
    "KEYCLOAK_MCP_ACTOR_CLIENT_ID": "deploy-probe",
}
TERMINAL_EVENTS = {"MCP_JAR_RELOAD_COMPLETED", "MCP_JAR_RELOAD_FAILED"}


class DeployError(RuntimeError):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


def probe(jar: Path, timeout: float = 120.0, command: list[str] | None = None) -> dict[str, Any]:
    """Run the candidate standalone and return its capabilities and tool names."""
    env = os.environ.copy()
    env.update(PROBE_ENV)
    process = subprocess.Popen(
        command or ["java", "-jar", str(jar)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
    )
    deadline = time.monotonic() + timeout

    def send(message: dict[str, Any]) -> None:
        assert process.stdin is not None
        process.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        process.stdin.flush()

    def receive(request_id: int) -> dict[str, Any]:
        assert process.stdout is not None
        while time.monotonic() < deadline:
            ready, _, _ = select.select([process.stdout], [], [], 0.5)
            if not ready:
                if process.poll() is not None:
                    raise DeployError("PROBE_PROCESS_EXITED", f"exit code {process.returncode}")
                continue
            line = process.stdout.readline()
            if not line:
                raise DeployError("PROBE_PROCESS_EXITED", "stdout closed")
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(message, dict) and message.get("id") == request_id:
                if "error" in message:
                    raise DeployError("PROBE_RPC_ERROR", json.dumps(message["error"])[:300])
                return message.get("result") or {}
        raise DeployError("PROBE_TIMEOUT", f"no response to request {request_id}")

    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "devlog-mcp-deploy-probe", "version": "1"}}})
        initialized = receive(1)
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        listed = receive(2)
        names = sorted(tool.get("name") for tool in listed.get("tools", []) if isinstance(tool, dict))
        return {"capabilities": initialized.get("capabilities") or {}, "tools": names}
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)


def install(candidate: Path, target: Path) -> str:
    """Atomically place ``candidate`` at ``target`` (A4-D2: the watcher never sees a partial file)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    os.close(handle)
    temporary = Path(temporary_name)
    try:
        shutil.copyfile(candidate, temporary)
        sha = file_sha256(temporary)
        os.replace(temporary, target)
        return sha
    finally:
        temporary.unlink(missing_ok=True)


def prepare_verified_release(
    release_dir: Path,
    prepare_root: Path,
    selected: dict[str, Any],
    repository_root: Path,
    expected_tools: list[str],
    probe_fn=probe,
    verify_fn=verify_release,
) -> dict[str, Any]:
    """Stage a verified release bundle in a new directory without activating it."""
    release_dir = release_dir.resolve()
    prepare_root = prepare_root.expanduser().resolve()
    if prepare_root == release_dir or release_dir in prepare_root.parents:
        raise DeployError("PREPARE_ROOT_OVERLAPS_RELEASE_SOURCE")

    manifest_path = release_dir / "release-manifest.json"
    # The signed release manifest is the authoritative MCP artifact identity (asset and sha256).
    # No separate inventory is required; the staged JAR is still checked against this identity.
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        mcp = manifest["artifacts"]["mcp"]
        asset_name = mcp["asset"]
        expected_sha = mcp["sha256"]
        local_assets = [asset_name]
        standalone = manifest["artifacts"].get("standalone")
        if isinstance(standalone, dict):
            local_assets.append(standalone["asset"])
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        raise DeployError("RELEASE_BUNDLE_INCOMPLETE") from None

    for asset in local_assets:
        if not isinstance(asset, str) or Path(asset).name != asset or not (release_dir / asset).is_file():
            raise DeployError("RELEASE_BUNDLE_INCOMPLETE")
    candidate = release_dir / asset_name
    if not isinstance(expected_sha, str) or file_sha256(candidate) != expected_sha:
        raise DeployError("MCP_ARTIFACT_IDENTITY_MISMATCH")
    probed = probe_fn(candidate)
    missing = sorted(set(expected_tools) - set(probed["tools"]))
    if missing:
        raise DeployError("PROBE_MISSING_TOOLS", ", ".join(missing))

    prepare_root.mkdir(parents=True, exist_ok=True)
    prepared_dir = Path(tempfile.mkdtemp(prefix="devlog-mcp-prepared-", dir=prepare_root))
    try:
        # Stage the complete verified release set: the canonical verifier needs the same files it
        # accepted in the source directory, not a subset.
        for source in sorted(path for path in release_dir.iterdir() if path.is_file()):
            install(source, prepared_dir / source.name)
        staged = verify_fn(prepared_dir, repository_root)
    except OSError as error:
        shutil.rmtree(prepared_dir)
        raise DeployError("PREPARATION_COPY_FAILED", type(error).__name__) from None
    except DistributionError as error:
        shutil.rmtree(prepared_dir)
        raise DeployError("PREPARED_RELEASE_VERIFICATION_FAILED", str(error)) from None

    prepared_jar = prepared_dir / asset_name
    digest = file_sha256(prepared_jar)
    if digest != selected.get("sha256") or staged.get("sha256") != selected.get("sha256"):
        shutil.rmtree(prepared_dir)
        raise DeployError("PREPARED_ARTIFACT_IDENTITY_MISMATCH")
    return {
        "status": "PREPARED_NOT_ACTIVATED",
        "selected": selected,
        "prepared": {
            "directory": str(prepared_dir),
            "artifact": str(prepared_jar),
            "sha256": digest,
        },
        "activation": "NOT_PERFORMED",
        "supervisorObservation": "NOT_PERFORMED",
        "clientAdoption": "UNKNOWN",
        "reconnection": "UNKNOWN",
        "compatibility": {
            "stdioProbe": "PASSED",
            "openCodeAdoption": "UNKNOWN",
            "testedScope": "MCP_STDIO_PROTOCOL_ONLY",
            "otherClients": "UNSUPPORTED_OR_UNKNOWN",
        },
        "toolCount": len(probed["tools"]),
    }


def running_instances(root: Path) -> list[Path]:
    instances: list[Path] = []
    if not root.is_dir():
        return instances
    for directory in root.iterdir():
        manifest = directory / "manifest.json"
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("state") != "RUNNING":
            continue
        pid = data.get("launcherPid")
        if isinstance(pid, int) and Path(f"/proc/{pid}").exists():
            instances.append(directory)
    return instances


def reload_outcomes(instances: Iterable[Path], sha: str) -> dict[str, dict[str, Any]]:
    outcomes: dict[str, dict[str, Any]] = {}
    for directory in instances:
        try:
            lines = (directory / "events.jsonl").read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("event") in TERMINAL_EVENTS and event.get("newSha256") == sha:
                outcomes[directory.name] = event
    return outcomes


def wait_for_reload(sha: str, timeout: float, root: Path | None = None, poll: float = 1.0) -> dict[str, Any]:
    root = root or state_root()
    deadline = time.monotonic() + timeout
    instances = running_instances(root)
    if not instances:
        return {"status": "NO_RUNNING_INSTANCE", "instances": {}}
    while True:
        outcomes = reload_outcomes(instances, sha)
        if len(outcomes) == len(instances):
            completed = all(event["event"] == "MCP_JAR_RELOAD_COMPLETED" for event in outcomes.values())
            return {"status": "COMPLETED" if completed else "FAILED", "instances": outcomes}
        if time.monotonic() >= deadline:
            return {"status": "TIMEOUT", "instances": outcomes,
                    "waitingFor": sorted(d.name for d in instances if d.name not in outcomes)}
        time.sleep(poll)


def build(commit: str, repository: Path) -> tuple[Path, Path]:
    """Build the MCP server jar of ``commit`` in a temporary worktree; return (jar, worktree)."""
    worktree = Path(tempfile.mkdtemp(prefix="devlog-mcp-build-"))
    worktree.rmdir()
    subprocess.run(["git", "-C", str(repository), "worktree", "add", "--detach", str(worktree), commit],
                   check=True, capture_output=True)
    result = subprocess.run(["./backend/mvnw", "-q", "-pl", "mcp-server", "-am", "package", "-DskipTests", "-B"],
                            cwd=worktree, capture_output=True, text=True)
    if result.returncode != 0:
        raise DeployError("BUILD_FAILED", result.stdout[-500:] + result.stderr[-500:])
    jar = worktree / "mcp-server/target/mcp-server-0.0.1-SNAPSHOT.jar"
    if not jar.is_file():
        raise DeployError("BUILD_FAILED", "jar not produced")
    return jar, worktree


def deploy(candidate: Path, target: Path, expected_tools: list[str], timeout: float,
           probe_fn=probe, root: Path | None = None,
           selected: dict[str, Any] | None = None) -> dict[str, Any]:
    probed = probe_fn(candidate)
    missing = sorted(set(expected_tools) - set(probed["tools"]))
    if missing:
        raise DeployError("PROBE_MISSING_TOOLS", ", ".join(missing))
    if selected and len(running_instances(root or state_root())) > 1:
        raise DeployError("MULTIPLE_ACTIVE_INSTANCES_UNRESOLVED")
    previous_sha = file_sha256(target) if target.is_file() else None
    sha = file_sha256(candidate)
    if sha == previous_sha:
        status = "UNCHANGED_ADOPTION_UNKNOWN" if selected else "UNCHANGED"
        return {
            "status": status,
            "sha256": sha,
            "selected": selected or {"sha256": sha, "verification": "UNVERIFIED"},
            "installed": {"sha256": previous_sha},
            "observedLoaded": {},
            "clientAdoption": "UNKNOWN",
            "compatibility": {
                "stdioProbe": "PASSED",
                "openCodeAdoption": "UNKNOWN",
                "testedScope": "MCP_STDIO_PROTOCOL_ONLY",
                "otherClients": "UNSUPPORTED_OR_UNKNOWN",
            },
            "toolCount": len(probed["tools"]),
        }
    installed_sha = install(candidate, target)
    outcome = wait_for_reload(installed_sha, timeout, root)
    aggregate = aggregate_instances(outcome.get("instances", {}))
    status = outcome["status"]
    if outcome.get("waitingFor"):
        aggregate = "TIMEOUT" if status == "TIMEOUT" else "PARTIAL"
    if aggregate != "COMPLETED":
        status = aggregate
    elif selected:
        status = "RELOAD_COMPLETED_ADOPTION_UNKNOWN"
    return {"status": status, "previousSha256": previous_sha, "sha256": installed_sha,
            "selected": selected or {"sha256": sha, "verification": "UNVERIFIED"},
            "installed": {"sha256": installed_sha},
            "observedLoaded": {
                name: event.get("newSha256", "UNKNOWN")
                for name, event in outcome.get("instances", {}).items()
            },
            "clientAdoption": "UNKNOWN",
            "compatibility": {
                "stdioProbe": "PASSED",
                "openCodeAdoption": "UNKNOWN",
                "testedScope": "MCP_STDIO_PROTOCOL_ONLY",
                "otherClients": "UNSUPPORTED_OR_UNKNOWN",
            },
            "toolCount": len(probed["tools"]), "listChangedDeclared": sorted(
                name for name, value in probed["capabilities"].items()
                if isinstance(value, dict) and value.get("listChanged") is True),
            "instances": outcome.get("instances", {}), "waitingFor": outcome.get("waitingFor")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--expect-tool", action="append", default=[])
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--target", type=Path)
    parser.add_argument(
        "--prepare-root",
        type=Path,
        help="Create a unique, non-activating verified release bundle under this directory.",
    )
    parser.add_argument("--release-dir", type=Path, required=True,
                        help="Directory containing assets from one officially verified release.")
    parser.add_argument("--client-config", type=Path,
                        help="Declared OpenCode config source; not proof of effective runtime configuration.")
    parser.add_argument("--client-server", default="devlog",
                        help="MCP server key in the OpenCode config (default: devlog).")
    parser.add_argument("--supervisor-watch", type=Path,
                        help="Expected DEVLOG_MCP_JAR path used by the supervisor.")
    arguments = parser.parse_args(argv)
    try:
        repository_root = Path(__file__).resolve().parents[2]
        selected = verify_release(arguments.release_dir, repository_root)
        if arguments.prepare_root:
            if arguments.target or arguments.client_config or arguments.supervisor_watch:
                raise DeployError("PREPARATION_CANNOT_INCLUDE_ACTIVATION_PATHS")
            result = prepare_verified_release(
                arguments.release_dir,
                arguments.prepare_root,
                selected,
                repository_root,
                arguments.expect_tool,
            )
            print(json.dumps(result, sort_keys=True))
            return 0
        if not arguments.target or not arguments.client_config or not arguments.supervisor_watch:
            raise DeployError("PATH_EVIDENCE_REQUIRED")
        paths = path_status(
            selected, arguments.target, arguments.supervisor_watch,
            arguments.client_config, arguments.client_server,
        )
        if paths["deploymentWatchStatus"] != "MATCH":
            raise DeployError("ARTIFACT_PATH_MISMATCH")
        if paths["clientConfigurationResolution"] != "RESOLVED":
            raise DeployError("CLIENT_EFFECTIVE_CONFIGURATION_UNKNOWN")
        candidate = arguments.release_dir / "devlog-mcp.jar"
        result = deploy(candidate, arguments.target, arguments.expect_tool, arguments.timeout,
                        selected=selected)
    except DeployError as error:
        print(json.dumps({"status": "REJECTED", "code": error.code, "detail": error.detail}))
        return 2
    except DistributionError as error:
        print(json.dumps({"status": "REJECTED", "code": str(error)}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] in {"COMPLETED", "UNCHANGED", "PREPARED_NOT_ACTIVATED"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
