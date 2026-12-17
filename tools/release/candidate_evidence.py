#!/usr/bin/env python3
"""Run a bounded local validation gate and record untrusted, subject-bound evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[2]
SCHEMA_VERSION = 1
CONTROL_SPECS = (
    ("integrated-fast-validation-gate", "gate", "bash tools/release/fast-validation.sh (integrated release and standalone controls)"),
)
SCOPE_PATHS = (
    ".gitignore",
    ".github/workflows/quality.yml",
    ".github/workflows/fast-validation.yml",
    "tools/release",
    "tools/standalone",
)
EXCLUDED_DIRS = {
    ".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "node_modules", ".venv", "venv", "target", "dist", ".devlog-validation",
}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".tsbuildinfo"}
SECRET_SAFE_ENV = {
    "PATH", "HOME", "SYSTEMROOT", "WINDIR", "TMP", "TEMP", "TMPDIR",
    "LANG", "LC_ALL", "LC_CTYPE", "PYTHONPATH", "PYTHONHOME",
    "PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX",
}


def _canonical(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(root: Path, *args: str) -> bytes:
    completed = subprocess.run(
        ["git", "-C", str(root), "--no-optional-locks", *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode:
        raise RuntimeError(f"git {args[0]} failed with exit {completed.returncode}")
    return completed.stdout


def _scoped_files(root: Path) -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = []
    for relative in SCOPE_PATHS:
        path = root / relative
        if not path.exists() and not path.is_symlink():
            continue
        candidates = [path] if path.is_file() or path.is_symlink() else sorted(path.rglob("*"))
        for candidate in candidates:
            rel = candidate.relative_to(root).as_posix()
            parts = Path(rel).parts
            if any(part in EXCLUDED_DIRS for part in parts) or candidate.suffix in EXCLUDED_SUFFIXES:
                continue
            if candidate.is_symlink():
                target = os.readlink(candidate)
                files.append({
                    "path": rel,
                    "kind": "symlink",
                    "targetSha256": _sha256(os.fsencode(target)),
                    "mode": candidate.lstat().st_mode & 0o777,
                })
            elif candidate.is_file():
                content = candidate.read_bytes()
                files.append({
                    "path": rel,
                    "kind": "file",
                    "sha256": _sha256(content),
                    "size": len(content),
                    "mode": candidate.stat().st_mode & 0o777,
                })
    return sorted(files, key=lambda item: item["path"])


def source_identity(root: Path) -> dict[str, Any]:
    """Fingerprint actual source plus separate index/worktree deltas, without storing patch contents."""
    root = root.resolve(strict=True)
    head = _git(root, "rev-parse", "HEAD").decode("ascii").strip()
    pathspec = ["--", *SCOPE_PATHS]
    staged = _git(root, "diff", "--cached", "--binary", "--no-ext-diff", "HEAD", *pathspec)
    unstaged = _git(root, "diff", "--binary", "--no-ext-diff", *pathspec)
    status = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", *pathspec)
    files = _scoped_files(root)
    return {
        "head": head,
        "stagedDiffSha256": _sha256(staged),
        "unstagedDiffSha256": _sha256(unstaged),
        "scopedStatusSha256": _sha256(status),
        "files": files,
    }


def validation_conditions() -> dict[str, Any]:
    bash = subprocess.run(
        ["bash", "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False, text=True
    )
    bash_version = bash.stdout.splitlines()[0] if bash.stdout else "UNKNOWN"
    return {
        "python": platform.python_version(),
        "pythonImplementation": platform.python_implementation(),
        "platformSystem": platform.system(),
        "platformRelease": platform.release(),
        "machine": platform.machine(),
        "bash": bash_version,
        "expectedSourceSha": os.environ.get("DEVLOG_EXPECTED_SOURCE_SHA"),
        "controls": [{"id": control_id, "command": command} for control_id, _, command in CONTROL_SPECS],
        "dependencies": "Python standard library; bash; Git; pip and hash-pinned pyflakes from tools/release/lint-requirements.txt",
        "network": "pip may use configured package indexes unless dependencies are already available",
        "externalServices": "not used",
    }


def subject_snapshot(root: Path) -> dict[str, Any]:
    source = source_identity(root)
    conditions = validation_conditions()
    subject = {"source": source, "validationConditions": conditions}
    return {
        **subject,
        "identitySha256": _sha256(_canonical(subject)),
    }


def _clean_environment(temp_cache: Path) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key in SECRET_SAFE_ENV}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPYCACHEPREFIX"] = str(temp_cache)
    env["PYTHONUNBUFFERED"] = "1"
    return env


def _summarize(output: str) -> str:
    matches = re.findall(r"Ran \d+ tests? in [^\n]+|OK(?: \([^\n]+\))?|FAILED \([^\n]+\)", output)
    return "; ".join(matches[-3:]) if matches else ("output available; see digest" if output else "")


def _run_one(
    control_id: str,
    description: str,
    command: list[str] | None,
    root: Path,
    temp_cache: Path,
    execute: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    assert command is not None
    runner = execute or subprocess.run
    try:
        completed = runner(
            command,
            cwd=root,
            env=_clean_environment(temp_cache),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            text=True,
        )
        output = completed.stdout or ""
        result = "PASS" if completed.returncode == 0 else "FAIL"
        item: dict[str, Any] = {
            "id": control_id,
            "claim": "gate command completed successfully",
            "command": description,
            "result": result,
            "exitCode": completed.returncode,
            "durationMs": round((time.perf_counter() - started) * 1000),
            "outputSha256": _sha256(output.encode("utf-8", errors="replace")),
        }
        summary = _summarize(output)
        if summary:
            item["summary"] = summary
        if completed.returncode:
            item["diagnostic"] = "command returned a non-zero exit code; raw output is intentionally not stored"
        return item
    except (OSError, subprocess.SubprocessError) as error:
        return {
            "id": control_id, "claim": "gate command completed successfully",
            "command": description, "result": "NOT EXECUTED", "exitCode": None,
            "durationMs": round((time.perf_counter() - started) * 1000),
            "diagnostic": f"{type(error).__name__}: required command unavailable",
        }


def _block_for_mutation(check: dict[str, Any]) -> dict[str, Any]:
    blocked = dict(check)
    blocked["observedProcessResult"] = check["result"]
    blocked["result"] = "BLOCKED"
    blocked["diagnostic"] = "Scoped candidate identity changed during this check; exact-subject proof is unavailable."
    return blocked


def _record_digest(record: dict[str, Any]) -> str:
    unsigned = {key: value for key, value in record.items() if key != "recordSha256"}
    return _sha256(_canonical(unsigned))


def build_evidence(
    root: Path,
    output_dir: Path,
    execute: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, Any]:
    root = root.resolve(strict=True)
    expected_head = os.environ.get("DEVLOG_EXPECTED_SOURCE_SHA")
    candidate = subject_snapshot(root)
    if expected_head and candidate["source"]["head"] != expected_head:
        checks = [{
            "id": "fast-gate-source-checkout",
            "claim": "CI checkout is the exact caller-requested source revision",
            "command": "git rev-parse HEAD == DEVLOG_EXPECTED_SOURCE_SHA",
            "result": "FAIL",
            "exitCode": 1,
            "durationMs": 0,
            "diagnostic": "checked out revision differs from the requested source SHA",
        }]
    else:
        checks = []

    output_dir.mkdir(parents=True, exist_ok=True)
    run_id = str(uuid.uuid4())
    if not expected_head or candidate["source"]["head"] == expected_head:
        with __import__("tempfile").TemporaryDirectory(prefix="devlog-fast-gate-") as cache:
            temp_cache = Path(cache)
            commands = {
                "integrated-fast-validation-gate": [
                    "bash", "-c",
                    "DEVLOG_CANDIDATE_EVIDENCE_CHILD=1 bash tools/release/fast-validation.sh",
                ],
            }
            for control_id, _, description in CONTROL_SPECS:
                before = subject_snapshot(root)
                if before["identitySha256"] != candidate["identitySha256"]:
                    checks.append({
                        "id": control_id, "claim": description, "command": description,
                        "result": "BLOCKED", "exitCode": None, "durationMs": 0,
                        "diagnostic": "candidate subject changed before the check began",
                    })
                    continue
                check = _run_one(
                    control_id, description, commands.get(control_id), root, temp_cache, execute=execute
                )
                after = subject_snapshot(root)
                if before["identitySha256"] != after["identitySha256"]:
                    check = _block_for_mutation(check)
                checks.append(check)

    final_candidate = subject_snapshot(root)
    source_changed = candidate["identitySha256"] != final_candidate["identitySha256"]
    if source_changed:
        checks = [
            _block_for_mutation(item) if item["result"] == "PASS" else item
            for item in checks
        ]

    results = [item["result"] for item in checks]
    overall = "FAIL" if "FAIL" in results else (
        "BLOCKED" if any(result != "PASS" for result in results) or source_changed else "PASS"
    )
    record: dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "kind": "devlog-local-candidate-validation",
        "runId": run_id,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "trust": "UNTRUSTED_LOCAL",
        "context": "LOCAL_CANDIDATE_VALIDATION",
        "candidate": candidate,
        "sourceStable": not source_changed,
        "checks": checks,
        "overallResult": overall,
        "limitations": [
            "This record is local and unauthenticated; it is not CI, trusted construction, attestation, publication, installation, activation, MCP adoption or operational acceptance evidence.",
            "Only the integrated release and standalone tooling plus their invoking workflow inputs are in this gate's candidate identity scope.",
            "The integrated Fast Gate does not establish application-wide validation, official distribution, installation or operational acceptance.",
        ],
    }
    record["recordSha256"] = _record_digest(record)
    path = output_dir / run_id / "evidence.json"
    path.parent.mkdir(parents=True, exist_ok=False)
    path.write_bytes(_canonical(record))
    record["evidencePath"] = str(path)
    return record


def verify_evidence(path: Path, root: Path) -> dict[str, Any]:
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"result": "NOT APPLICABLE", "reason": "evidence is unavailable or malformed"}
    if not isinstance(record, dict) or record.get("schemaVersion") != SCHEMA_VERSION:
        return {"result": "NOT APPLICABLE", "reason": "unsupported evidence schema"}
    if record.get("recordSha256") != _record_digest(record):
        return {"result": "NOT APPLICABLE", "reason": "evidence record integrity check failed"}
    if record.get("trust") != "UNTRUSTED_LOCAL" or record.get("context") != "LOCAL_CANDIDATE_VALIDATION":
        return {"result": "NOT APPLICABLE", "reason": "evidence context is not local candidate validation"}
    if record.get("overallResult") != "PASS" or not record.get("sourceStable"):
        return {"result": "NOT APPLICABLE", "reason": "record is not a stable all-required-checks PASS"}
    if any(check.get("result") != "PASS" for check in record.get("checks", [])):
        return {"result": "NOT APPLICABLE", "reason": "one or more required checks did not PASS"}
    current = subject_snapshot(root)
    if current["identitySha256"] != record.get("candidate", {}).get("identitySha256"):
        return {"result": "NOT APPLICABLE", "reason": "current source or validation conditions differ"}
    return {
        "result": "APPLICABLE — LOCAL ONLY",
        "candidateIdentitySha256": current["identitySha256"],
        "controls": [check["id"] for check in record["checks"]],
        "trust": "UNTRUSTED_LOCAL",
        "limitation": "does not establish CI or official distribution evidence",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run the local gate and write its evidence")
    run.add_argument("--root", type=Path, default=ROOT)
    run.add_argument("--output-dir", type=Path, default=ROOT / ".devlog-validation" / "runs")
    verify = commands.add_parser("verify", help="check same-subject local evidence applicability")
    verify.add_argument("evidence", type=Path)
    verify.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    if args.command == "run":
        record = build_evidence(args.root, args.output_dir)
        for check in record["checks"]:
            print(f"{check['result']:12} {check['id']}: {check.get('summary') or check.get('diagnostic') or 'completed'}")
        print(f"Overall: {record['overallResult']}")
        print(f"Candidate identity: {record['candidate']['identitySha256']}")
        print(f"Evidence: {record['evidencePath']}")
        return 0 if record["overallResult"] == "PASS" else 1
    result = verify_evidence(args.evidence, args.root)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["result"] == "APPLICABLE — LOCAL ONLY" else 2


if __name__ == "__main__":
    raise SystemExit(main())
