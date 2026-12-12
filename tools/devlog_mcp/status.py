#!/usr/bin/env python3
"""Read-only status and doctor commands for local DevLog MCP instances."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:  # installed operations directory (flat names, ADR-090 D19)
    from mcp_runtime import diagnostic_for_code, process_start_time, required_configuration, state_root, validate_configuration
    from mcp_distribution import DistributionError, read_only_status, verify_release
except ImportError:  # source checkout, run as a script from this directory
    from runtime import diagnostic_for_code, process_start_time, required_configuration, state_root, validate_configuration
    from distribution import DistributionError, read_only_status, verify_release


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def last_event(directory: Path) -> dict | None:
    try:
        lines = (directory / "events.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    if not lines:
        return None
    try:
        return json.loads(lines[-1])
    except json.JSONDecodeError:
        return {"event": "INVALID_EVENT_RECORD"}


def last_renewal_event(directory: Path) -> dict | None:
    try:
        lines = (directory / "events.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    renewal_events = {
        "TOKEN_EXPIRED",
        "TOKEN_RENEWAL_STARTED",
        "TOKEN_RENEWAL_RETRY",
        "TOKEN_RENEWAL_SUCCEEDED",
        "TOKEN_RENEWAL_FAILED",
    }
    for line in reversed(lines):
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("event") in renewal_events:
            return {
                key: event[key]
                for key in ("timestamp", "event", "severity", "code")
                if key in event
            }
    return None


def last_event_matching(directory: Path, events: set[str]) -> dict | None:
    try:
        lines = (directory / "events.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    bounded_fields = (
        "timestamp",
        "event",
        "severity",
        "code",
        "reasonCode",
        "category",
        "layer",
        "retryable",
        "action",
        "attempt",
        "maxAttempts",
    )
    for line in reversed(lines):
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("event") in events:
            projected = {key: event[key] for key in bounded_fields if key in event}
            code = event.get("code") or event.get("reasonCode")
            if isinstance(code, str):
                diagnostic = diagnostic_for_code(code)
                for key in ("code", "category", "layer", "retryable", "action"):
                    if key in diagnostic:
                        projected[key] = diagnostic[key]
            return projected
    return None


def last_renewal_retry(directory: Path) -> dict | None:
    return last_event_matching(directory, {"TOKEN_RENEWAL_RETRY"})


def last_failure(directory: Path) -> dict | None:
    return last_event_matching(
        directory,
        {
            "TOKEN_RENEWAL_FAILED",
            "MCP_TOOL_FAILED",
        },
    )


def instance_status(directory: Path) -> dict:
    manifest = read_json(directory / "manifest.json")
    parent_pid = manifest.get("parentOpenCodePid")
    child_pid = manifest.get("mcpPid")
    parent_alive = bool(parent_pid and process_start_time(int(parent_pid)) == manifest.get("parentOpenCodeStartTime"))
    child_alive = bool(child_pid and process_start_time(int(child_pid)) == manifest.get("mcpStartTime"))
    state = manifest.get("state", "UNKNOWN")
    if state == "RUNNING" and not parent_alive:
        state = "ORPHANED"
    return {
        "instanceId": manifest.get("instanceId", directory.name),
        "state": state,
        "parentAlive": parent_alive,
        "childAlive": child_alive,
        "lastEvent": last_event(directory),
        "lastRenewalEvent": last_renewal_event(directory),
        "lastRenewalRetry": last_renewal_retry(directory),
        "lastFailure": last_failure(directory),
        "manifest": manifest,
    }


def endpoint_status(url: str, failure_code: str = "TRANSIENT_INFRASTRUCTURE") -> dict:
    safe_url = safe_endpoint_url(url)
    try:
        request = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(request, timeout=3) as response:
            return {"url": safe_url, "httpStatus": response.status, "reachable": True}
    except urllib.error.HTTPError as exception:
        code = failure_code if exception.code >= 500 else {
            401: "CORE_AUTHENTICATION_FAILED",
            403: "CORE_AUTHORIZATION_FAILED",
            429: "RATE_LIMITED",
        }.get(exception.code, "FUNCTIONAL_ERROR")
        return {"url": safe_url, "httpStatus": exception.code, "reachable": True, **diagnostic_for_code(code)}
    except (urllib.error.URLError, TimeoutError, OSError) as exception:
        return {
            "url": safe_url,
            "reachable": False,
            "error": type(exception).__name__,
            **diagnostic_for_code(failure_code),
        }


def safe_endpoint_url(url: str) -> str:
    """Remove userinfo, query and fragment before exposing an endpoint URL."""
    try:
        parsed = urllib.parse.urlsplit(url)
        hostname = parsed.hostname
        if not parsed.scheme or not hostname:
            return "<redacted>"
        netloc = hostname
        try:
            if parsed.port is not None:
                netloc = f"{netloc}:{parsed.port}"
        except ValueError:
            return "<redacted>"
        return urllib.parse.urlunsplit((parsed.scheme, netloc, parsed.path, "", ""))[:256]
    except (TypeError, ValueError):
        return "<redacted>"


def configuration_status() -> dict:
    try:
        validate_configuration(required_configuration())
        return {"name": "configuration", "ok": True, "action": "NONE"}
    except RuntimeError as exception:
        code = str(exception).split(":", 1)[0]
        return {
            "name": "configuration",
            "ok": False,
            "code": code,
            **diagnostic_for_code(code),
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only DevLog MCP runtime diagnostics")
    parser.add_argument("command", choices=("status", "doctor", "distribution"), nargs="?", default="status")
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument("--release-dir", type=Path)
    parser.add_argument("--client-config", type=Path)
    parser.add_argument("--client-server", default="devlog")
    parser.add_argument("--target", type=Path)
    parser.add_argument("--supervisor-watch", type=Path)
    args = parser.parse_args()
    root = state_root()
    if args.command == "distribution":
        configuration = required_configuration()
        selected = None
        error = None
        if args.release_dir:
            try:
                selected = verify_release(args.release_dir, Path(__file__).resolve().parents[2])
            except DistributionError as exception:
                error = str(exception)
        if not args.client_config:
            error = error or "CLIENT_CONFIGURATION_UNKNOWN"
        result = read_only_status(
            selected,
            args.target or Path(configuration["jar"]),
            args.supervisor_watch or Path(configuration["jar"]),
            args.client_config or Path("/nonexistent/opencode.json"),
            root,
            args.client_server,
        )
        if error:
            result["diagnostic"] = error
        if args.as_json:
            print(json.dumps(result, indent=2, sort_keys=True))
        else:
            print(f"selected={result['selected']['sha256']} verification={result['selected']['verification']}")
            print(f"pathStatus={result['paths'].get('pathStatus', 'UNKNOWN')}")
            for name, instance in result["instances"].items():
                print(f"instance={name} state={instance['state']} loaded={instance['loaded']}")
        return 0
    instances = [instance_status(path) for path in sorted(root.iterdir()) if path.is_dir()] if root.is_dir() else []
    result = {"runtimeRoot": str(root), "pid": os.getpid(), "instances": instances}
    if args.command == "doctor":
        backend = os.environ.get("DEVLOG_BACKEND_BASE_URL", "http://localhost:18080")
        token = os.environ.get(
            "KEYCLOAK_TOKEN_ENDPOINT",
            "http://127.0.0.1:18084/realms/devlog/protocol/openid-connect/token",
        )
        result["checks"] = [
            configuration_status(),
            {"name": "backend", **endpoint_status(backend + "/actuator/health", "TRANSIENT_INFRASTRUCTURE")},
            {"name": "tokenEndpoint", **endpoint_status(token, "KEYCLOAK_UNREACHABLE")},
        ]
    if args.as_json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"runtimeRoot={root}")
        for instance in instances:
            print(f"{instance['instanceId']} state={instance['state']} parentAlive={instance['parentAlive']} childAlive={instance['childAlive']}")
        if not instances:
            print("No MCP instances found")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
