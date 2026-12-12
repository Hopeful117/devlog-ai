"""Read-only identity and path checks for the supported OpenCode MCP runtime."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


SHA256 = re.compile(r"^[0-9a-f]{64}$")
MCP_ASSET = "devlog-mcp.jar"


class DistributionError(RuntimeError):
    """A selected MCP release cannot be safely identified or verified."""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def observed_sha256(path: Path) -> str:
    try:
        return sha256(path) if path.is_file() else "UNKNOWN"
    except OSError:
        return "UNKNOWN"


RUNTIME_ARGUMENT = re.compile(r"(^|/)(tools/devlog_mcp/runtime\.py|mcp_runtime\.py)$")


def release_verifier(repository_root: Path) -> tuple[Path, Path]:
    """(verifier, working directory). A source checkout uses its own verifier; an installed operations
    directory uses the flat release.py shipped beside this module, so no checkout layout is assumed."""
    checkout = repository_root / "tools/release/release.py"
    if checkout.is_file():
        return checkout, repository_root
    installed = Path(__file__).resolve().parent / "release.py"
    if installed.is_file():
        return installed, installed.parent
    # Neither exists: the canonical path is run anyway, and its failure is reported as VERIFICATION_FAILED.
    return checkout, repository_root


def verify_release(directory: Path, repository_root: Path) -> dict[str, Any]:
    """Run the canonical release verifier, then return the verified MCP identity."""
    directory = directory.resolve()
    manifest_path = directory / "release-manifest.json"
    jar_path = directory / MCP_ASSET
    if not manifest_path.is_file() or not jar_path.is_file():
        raise DistributionError("RELEASE_ASSET_MISSING")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        artifact = manifest["artifacts"]["mcp"]
        release_version = manifest["releaseVersion"]
        source_sha = manifest["source"]["sha"]
        source_repository = manifest["source"]["repository"]
        workflow = manifest["workflow"]
        workflow_sha = workflow["sha"]
        run_id = str(workflow["runId"])
        attempt = str(workflow["attempt"])
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        raise DistributionError("RELEASE_MANIFEST_INVALID") from None

    verifier, verifier_directory = release_verifier(repository_root)
    command = [
        sys.executable,
        str(verifier),
        "verify-artifacts",
        str(directory),
    ]
    environment = os.environ.copy()
    environment.update({
        "RELEASE_VERSION": str(release_version),
        "SOURCE_SHA": str(source_sha),
        "GITHUB_REPOSITORY": str(source_repository),
        "GITHUB_WORKFLOW_SHA": str(workflow_sha),
        "GITHUB_RUN_ID": run_id,
        "GITHUB_RUN_ATTEMPT": attempt,
    })
    try:
        verified = subprocess.run(
            command, cwd=verifier_directory, capture_output=True, text=True, env=environment,
            timeout=330,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise DistributionError("RELEASE_VERIFICATION_FAILED") from None
    if verified.returncode:
        raise DistributionError("RELEASE_VERIFICATION_FAILED")

    digest = artifact.get("sha256") if isinstance(artifact, dict) else None
    if (
        not isinstance(release_version, str)
        or not isinstance(source_sha, str)
        or not isinstance(artifact, dict)
        or artifact.get("asset") != MCP_ASSET
        or not isinstance(digest, str)
        or not SHA256.fullmatch(digest)
        or observed_sha256(jar_path) != digest
    ):
        raise DistributionError("MCP_ARTIFACT_IDENTITY_MISMATCH")
    return {
        "releaseVersion": release_version,
        "sourceSha": source_sha,
        "sha256": digest,
        "path": str(jar_path),
        "verification": "VERIFIED",
    }


def _parse_jsonc(text: str) -> Any:
    """Parse OpenCode JSONC without interpreting comment markers inside strings."""
    output: list[str] = []
    index = 0
    quoted = False
    escaped = False
    while index < len(text):
        character = text[index]
        if quoted:
            output.append(character)
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
            index += 1
            continue
        if character == '"':
            quoted = True
            output.append(character)
            index += 1
            continue
        if text.startswith("//", index):
            newline = text.find("\n", index + 2)
            index = len(text) if newline == -1 else newline
            continue
        if text.startswith("/*", index):
            end = text.find("*/", index + 2)
            if end == -1:
                raise ValueError("unterminated JSONC comment")
            index = end + 2
            continue
        output.append(character)
        index += 1

    text = "".join(output)
    output.clear()
    index = 0
    quoted = escaped = False
    while index < len(text):
        character = text[index]
        if quoted:
            output.append(character)
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
            index += 1
            continue
        if character == '"':
            quoted = True
            output.append(character)
        elif character == ",":
            lookahead = index + 1
            while lookahead < len(text) and text[lookahead].isspace():
                lookahead += 1
            if lookahead >= len(text) or text[lookahead] not in "}]":
                output.append(character)
        else:
            output.append(character)
        index += 1
    return json.loads("".join(output))


def _client_configuration(config_path: Path, server_name: str) -> tuple[list[str], dict[str, str]]:
    try:
        configuration = _parse_jsonc(config_path.read_text(encoding="utf-8"))
        server = configuration["mcp"]["servers"][server_name]
        if server["type"] != "local":
            raise DistributionError("CLIENT_CONFIGURATION_UNSUPPORTED")
        command = server["command"]
        environment = server.get("environment", {})
    except (OSError, ValueError, KeyError, TypeError):
        raise DistributionError("CLIENT_CONFIGURATION_UNKNOWN") from None
    if (
        not isinstance(command, list)
        or not command
        or any(not isinstance(argument, str) for argument in command)
        or not isinstance(environment, dict)
        or any(not isinstance(key, str) or not isinstance(value, str) for key, value in environment.items())
    ):
        raise DistributionError("CLIENT_CONFIGURATION_UNSUPPORTED")
    return command, environment


def configured_client_jar(config_path: Path, server_name: str = "devlog") -> dict[str, str]:
    """Read a declared config entry; this is not proof of OpenCode's effective runtime config."""
    command, environment = _client_configuration(config_path, server_name)
    if not any(RUNTIME_ARGUMENT.search(argument.replace("\\", "/")) for argument in command):
        raise DistributionError("CLIENT_RUNTIME_UNSUPPORTED")
    jar: str | None = environment.get("DEVLOG_MCP_JAR")
    explicit = jar is not None
    if not jar:
        raise DistributionError("CLIENT_JAR_PATH_UNKNOWN")
    if "$" in jar or "%" in jar:
        raise DistributionError("CLIENT_PATH_EXPANSION_UNKNOWN")
    path = Path(jar).expanduser()
    if not path.is_absolute():
        raise DistributionError("CLIENT_PATH_RELATIVE_UNKNOWN")
    path = path.resolve()
    return {
        "path": str(path),
        "identity": observed_sha256(path),
        "ownership": "EXPLICIT_OVERRIDE" if explicit else "UNKNOWN_DEFAULT",
    }


def path_status(
    selected: dict[str, Any],
    target: Path,
    supervisor_path: Path,
    client_config: Path,
    server_name: str = "devlog",
) -> dict[str, Any]:
    """Compare installation paths; a supplied source file never proves effective client resolution."""
    if not target.is_absolute() or not supervisor_path.is_absolute():
        raise DistributionError("INSTALLATION_PATH_RELATIVE_UNKNOWN")
    target_path = target.expanduser().resolve()
    supervisor = supervisor_path.expanduser().resolve()
    declared = configured_client_jar(client_config, server_name)
    deployment_watch_match = target_path == supervisor
    installed = observed_sha256(target_path)
    selected_sha = selected.get("sha256", "UNKNOWN")
    declared_identity = declared["identity"]
    # OpenCode 2.4.2's config endpoint exposes source documents, while its MCP
    # runtime registry may be empty even when those documents define a server.
    # Never promote one supplied source file into an effective-runtime claim.
    overall_path_status = "MISMATCH" if not deployment_watch_match else "UNKNOWN"
    return {
        "paths": {
            "deploymentTarget": str(target_path),
            "supervisorWatch": str(supervisor),
            "clientEffectiveJar": "UNKNOWN",
            "clientDeclaredJar": declared["path"],
        },
        "pathStatus": overall_path_status,
        "deploymentWatchStatus": "MATCH" if deployment_watch_match else "MISMATCH",
        "clientPathStatus": "UNKNOWN",
        "selected": selected_sha,
        "installed": installed,
        "clientResolved": "UNKNOWN",
        "clientDeclaredIdentity": declared_identity,
        "selectedInstalled": (
            "UNKNOWN" if selected_sha == "UNKNOWN" or installed == "UNKNOWN" else
            "MATCH" if installed == selected_sha else "MISMATCH"
        ),
        "clientOverride": declared["ownership"],
        "clientIdentity": "UNKNOWN",
        "clientDeclaredIdentityStatus": (
            "UNKNOWN" if selected_sha == "UNKNOWN" or declared_identity == "UNKNOWN" else
            "MATCH" if declared_identity == selected_sha else "MISMATCH"
        ),
        "clientConfigurationResolution": "UNKNOWN",
        "activation": "OPERATOR_INITIATED_ONLY",
        "reconnection": "REQUIRES_CLIENT_ALREADY_STOPPED_OR_DISCONNECTED",
    }


def aggregate_instances(instances: dict[str, dict[str, Any]]) -> str:
    """Aggregate only terminal observations; empty or partial sets never succeed."""
    if not instances:
        return "NO_RUNNING_INSTANCE"
    statuses = [event.get("event") for event in instances.values()]
    if any(status is None for status in statuses):
        return "UNKNOWN"
    if all(status == "MCP_JAR_RELOAD_COMPLETED" for status in statuses):
        return "COMPLETED"
    if all(status == "MCP_JAR_RELOAD_FAILED" for status in statuses):
        return "FAILED"
    return "PARTIAL"


def reconnection_status(client_state: str | None) -> str:
    """Never authorize a reconnect while the intended client may still be active."""
    if client_state in {"STOPPED", "DISCONNECTED"}:
        return "OPERATOR_RECONNECT_ALLOWED"
    if client_state in {"RUNNING", "CONNECTED"}:
        return "BLOCKED_ACTIVE_CLIENT"
    return "UNKNOWN"


def read_only_status(
    selected: dict[str, Any] | None,
    target: Path,
    supervisor_path: Path,
    client_config: Path,
    state_directory: Path,
    server_name: str = "devlog",
) -> dict[str, Any]:
    """Return redacted artifact identities and observed instance checksums."""
    selected = selected or {"sha256": "UNKNOWN", "verification": "UNKNOWN"}
    try:
        paths = path_status(selected, target, supervisor_path, client_config, server_name)
    except DistributionError as error:
        paths = {
            "pathStatus": "UNKNOWN",
            "selected": selected.get("sha256", "UNKNOWN"),
            "installed": observed_sha256(target),
            "clientResolved": "UNKNOWN",
            "clientConfigurationResolution": "UNKNOWN",
            "compatibility": str(error),
        }

    instances: dict[str, Any] = {}
    if state_directory.is_dir():
        for directory in sorted(state_directory.iterdir()):
            if not directory.is_dir():
                continue
            try:
                manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                instances[directory.name] = {
                    "state": "UNKNOWN",
                    "loaded": "UNKNOWN",
                    "observation": "UNAVAILABLE",
                }
                continue
            if not isinstance(manifest, dict):
                instances[directory.name] = {
                    "state": "UNKNOWN",
                    "loaded": "UNKNOWN",
                    "observation": "UNAVAILABLE",
                    "lastReload": "UNKNOWN",
                }
                continue
            loaded = manifest.get("jarSha256")
            selected_sha = selected.get("sha256", "UNKNOWN")
            loaded_sha = loaded if isinstance(loaded, str) and SHA256.fullmatch(loaded) else "UNKNOWN"
            reload_event: dict[str, Any] | None = None
            try:
                for line in (directory / "events.jsonl").read_text(encoding="utf-8").splitlines():
                    event = json.loads(line)
                    if isinstance(event, dict) and event.get("event") in {
                        "MCP_JAR_RELOAD_COMPLETED",
                        "MCP_JAR_RELOAD_FAILED",
                    }:
                        reload_event = {"event": event["event"]}
                        timestamp = event.get("timestamp")
                        if isinstance(timestamp, str) and re.fullmatch(
                            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|\+00:00)", timestamp
                        ):
                            reload_event["timestamp"] = timestamp
                        for key in ("oldSha256", "newSha256"):
                            value = event.get(key)
                            reload_event[key] = value if isinstance(value, str) and SHA256.fullmatch(value) else "UNKNOWN"
            except (OSError, json.JSONDecodeError):
                reload_event = None
            instances[directory.name] = {
                "state": manifest.get("state") if manifest.get("state") in {
                    "STARTING", "RUNNING", "FAILED", "STOPPED",
                } else "UNKNOWN",
                "loaded": loaded_sha,
                "observation": "OBSERVED" if loaded_sha != "UNKNOWN" else "UNKNOWN",
                "selectedLoadedIdentity": (
                    "UNKNOWN" if selected_sha == "UNKNOWN" or loaded_sha == "UNKNOWN"
                    else "MATCH" if selected_sha == loaded_sha else "MISMATCH"
                ),
                "lastReload": reload_event or "UNKNOWN",
            }
    running = [instance for instance in instances.values() if instance["state"] == "RUNNING"]
    selected_outcomes = [instance["selectedLoadedIdentity"] for instance in running]
    if not running:
        instance_outcome = "NO_RUNNING_INSTANCE"
    elif "UNKNOWN" in selected_outcomes:
        instance_outcome = "UNKNOWN"
    elif all(outcome == "MATCH" for outcome in selected_outcomes):
        instance_outcome = "COMPLETED"
    elif all(outcome == "MISMATCH" for outcome in selected_outcomes):
        instance_outcome = "MISMATCH"
    else:
        instance_outcome = "PARTIAL"
    return {
        "selected": {
            "releaseVersion": selected.get("releaseVersion", "UNKNOWN"),
            "sha256": selected.get("sha256", "UNKNOWN"),
            "verification": selected.get("verification", "UNKNOWN"),
        },
        "paths": paths,
        "instances": instances,
        "instanceOutcome": instance_outcome,
        "clientAdoption": "UNKNOWN",
        "activation": "OPERATOR_INITIATED_ONLY",
        "reconnectionStatus": reconnection_status(None),
        "reconnection": "REQUIRES_CLIENT_ALREADY_STOPPED_OR_DISCONNECTED",
    }
