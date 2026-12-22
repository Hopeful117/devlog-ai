"""Read-only diagnostic for the published V111 candidate attestation verification (HD-IL-13 D98-D101).

Loads the authenticated ops-24 manager's own development_candidate.py (checked by digest), acquires only
the candidate manifest by its exact digest, and calls the bundled verify_attestation for each subject the
production verifier checks. Runs in two subprocess contexts: the job environment (as the protected update
inherits it) and a minimal activation-style environment. Stderr is captured in memory, sanitized, and
truncated to 220 characters. Nothing is installed, activated, published or persisted.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
from pathlib import Path

CANDIDATE = "sha256:eb71785d6c1a2d1c3eedc205d88f657c58185a88d84c0f1d1a4b89b084a7df9a"
OPS24_RUN = "50941206935"
OPS24_ARCHIVE_SHA = "53d76de2f77c528a92059985edc0f0f36646746faf4eb21d4b3fe8345f7b6e1e"
OPS24_VERIFIER_SHA = "16781fa921071a94abe6f196f5eb6ff3f3e520ce6265576e5e24ef01d920b3f8"
STDERR_LIMIT = 220
REDACTIONS = [
    re.compile(r"gh[pousr]_[A-Za-z0-9_]+"),
    re.compile(r"github_pat_[A-Za-z0-9_]+"),
    re.compile(r"(?i)bearer\s+\S+"),
    re.compile(r"(?i)(authorization|token)[\"'=:\s]+\S+"),
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sanitize(text: str, secret: str | None) -> str:
    cleaned = text or ""
    if secret:
        cleaned = cleaned.replace(secret, "[REDACTED]")
    for pattern in REDACTIONS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned[:STDERR_LIMIT]


def load_bundled_verifier(bundle_dir: Path):
    path = bundle_dir / "development_candidate.py"
    if sha256_file(path) != OPS24_VERIFIER_SHA:
        raise SystemExit("bundled development_candidate.py digest differs from the authenticated manager")
    spec = importlib.util.spec_from_file_location("bundled_development_candidate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    bundle_dir = Path(sys.argv[1])
    work = Path(sys.argv[2])
    oras = sys.argv[3] if len(sys.argv) > 3 else "oras"
    archive = bundle_dir / "devlog-operations-ops-24.tar.gz"
    if sha256_file(archive) != OPS24_ARCHIVE_SHA:
        raise SystemExit("ops-24 bundle archive digest differs from the authenticated manager")
    work.mkdir(mode=0o700, parents=True, exist_ok=True)
    extracted = work / "extracted"
    extracted.mkdir(mode=0o700)
    import tarfile
    with tarfile.open(archive, "r:gz") as bundle:
        bundle.extractall(extracted, filter="data")
    dc = load_bundled_verifier(extracted)
    secret = os.environ.get("GH_TOKEN") or None

    metadata = work / "metadata"
    metadata.mkdir(mode=0o700)
    reference = f"{dc.MANIFEST_PACKAGE}:sha-{CANDIDATE.split(':', 1)[1]}"
    resolved = dc._oras([oras, "resolve", reference], runner=subprocess.run)
    dc._oras([oras, "pull", "--output", str(metadata), f"{dc.MANIFEST_PACKAGE}@{resolved}"],
             runner=subprocess.run)
    manifest_path = metadata / "candidate-manifest.json"
    manifest, raw = dc.read_manifest(manifest_path)
    dc.validate_manifest(manifest)
    identity = dc.manifest_identity(raw)
    if identity != CANDIDATE or raw != dc.canonical_bytes(manifest):
        raise SystemExit("acquired candidate manifest differs from the pinned identity")

    subjects = [("candidate-manifest (file)", manifest_path, identity)]
    subjects.append(("payload (OCI)", "oci://" + manifest["payload"]["reference"],
                     manifest["payload"]["digest"]))
    for name in dc.COMPONENTS[:3]:
        artifact = manifest["artifacts"][name]
        subjects.append((f"{name} image (OCI)", "oci://" + artifact["reference"], artifact["digest"]))

    minimal_env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}
    if secret:
        minimal_env["GH_TOKEN"] = secret
    rows = []
    gh_version = subprocess.run(["gh", "--version"], capture_output=True, text=True, check=False)
    gh_path = subprocess.run(["sh", "-c", "command -v gh"], capture_output=True, text=True, check=False)
    auth = subprocess.run(["gh", "auth", "status"], capture_output=True, text=True, check=False,
                          env={**os.environ})
    context = {
        "os": platform.system(), "arch": platform.machine(), "python": platform.python_version(),
        "ghVersion": (gh_version.stdout.splitlines() or [""])[0],
        "ghPath": gh_path.stdout.strip(),
        "ghTokenPresent": bool(secret),
        "ghAuthStatusExit": auth.returncode,
        "runnerImage": os.environ.get("ImageOS", "") + " " + os.environ.get("ImageVersion", ""),
        "subprocessEnvKeys": sorted(minimal_env) + ["(inherited job env for context 1)"],
    }

    for context_name in ("job-environment", "activation-mirror"):
        for label, path, digest in subjects:
            captured: list[dict] = []

            def runner(command, _label=label, **kwargs):
                if context_name == "activation-mirror":
                    kwargs = {**kwargs, "env": minimal_env, "cwd": str(work)}
                completed = subprocess.run(command, **kwargs)
                captured.append({
                    "exit": completed.returncode,
                    "stderr": sanitize(completed.stderr, secret),
                    "stderrChars": len(completed.stderr or ""),
                    "argv": [part if part != str(path) else "<subject>" for part in command],
                })
                return completed

            outcome = "PASS"
            detail = ""
            try:
                dc.verify_attestation(path, manifest, digest, runner=runner)
            except dc.CandidateError as error:
                outcome = "FAIL"
                detail = str(error)
            except Exception as error:  # diagnostic must record, not crash
                outcome = "ERROR"
                detail = type(error).__name__
            rows.append({
                "context": context_name, "subject": label, "digest": digest, "outcome": outcome,
                "detail": detail, "gh": captured[-1] if captured else None,
            })

    summary = ["### Attestation diagnostic (read-only; no installation, activation or publication)",
               "```json", json.dumps(context, indent=2, sort_keys=True), "```",
               "| context | subject | digest | outcome | gh exit | stderr (sanitized, <=220) |",
               "|---|---|---|---|---|---|"]
    for row in rows:
        gh = row["gh"] or {}
        summary.append(f"| {row['context']} | {row['subject']} | {row['digest']} | {row['outcome']} "
                       f"{row['detail']} | {gh.get('exit', '-')} | {gh.get('stderr', '')} |")
    text = "\n".join(summary) + "\n"
    print(text)
    step = os.environ.get("GITHUB_STEP_SUMMARY")
    if step:
        with open(step, "a", encoding="utf-8") as handle:
            handle.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
