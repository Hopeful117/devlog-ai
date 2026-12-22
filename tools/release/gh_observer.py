"""Transparent observation of the real `gh` calls of one rehearsal process (HD-IL-13 D104-D107).

`install` writes a `gh` shim into a private directory. The rehearsal prepends that directory to the PATH
of the protected-update process only. Each call runs the genuine executable exactly once with the same
arguments, working directory, stdin, stdout and environment (the shim directory removed from PATH again),
passes stderr and the exit status back unchanged, and appends a bounded, sanitized record to a separate
log. The shim never changes a result. Raw stderr is never persisted.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

STDERR_LIMIT = 220
SECRET_NAMES = (b"GH_TOKEN", b"GITHUB_TOKEN", b"GH_ENTERPRISE_TOKEN", b"GITHUB_ENTERPRISE_TOKEN")
INDICATORS = SECRET_NAMES + (b"GH_HOST", b"GH_CONFIG_DIR", b"XDG_CONFIG_HOME", b"HTTPS_PROXY", b"GITHUB_ACTIONS", b"CI")
REDACTIONS = [
    re.compile(r"gh[pousr]_[A-Za-z0-9_]{8,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{8,}"),
    re.compile(r"eyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"(?i)(authorization|token|password|secret)\s*[:=]\s*(?!\$\{\{)\S+"),
]


def sanitize(text: str, secrets=()) -> str:
    cleaned = text or ""
    for value in secrets:
        if value:
            cleaned = cleaned.replace(value, "[REDACTED]")
    for pattern in REDACTIONS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    return " ".join(cleaned.split())[:STDERR_LIMIT]


def initial_environment() -> dict:
    """The environment exactly as the caller passed it (Python may add LC_CTYPE to os.environ)."""
    entries = Path("/proc/self/environ").read_bytes().split(b"\0")
    return dict(entry.split(b"=", 1) for entry in entries if b"=" in entry)


def _subject(args: list[str]) -> dict:
    if args[:2] != ["attestation", "verify"] or len(args) < 3:
        return {}
    subject = args[2]
    if subject.startswith("oci://"):
        name, _, digest = subject.removeprefix("oci://").partition("@")
        leaf = name.rsplit("/", 1)[-1]
        stage = "payload" if leaf.endswith("candidates") else leaf.removeprefix("devlog-ai-")
        return {"stage": stage, "subject": subject, "digest": digest}
    path = Path(subject)
    digest = ""
    if path.is_file():
        digest = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
    stage = "candidate-manifest" if path.name == "candidate-manifest.json" else "file"
    return {"stage": stage, "subject": path.name, "digest": digest}


def _record(log: str, row: dict) -> None:
    try:
        sequence = 1
        if os.path.exists(log):
            with open(log, "rb") as handle:
                sequence = sum(1 for _ in handle) + 1
        fd = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"sequence": sequence, **row}, sort_keys=True) + "\n")
    except Exception:  # instrumentation must never alter the genuine result
        pass


def _die_with_parent() -> None:
    """If the caller kills the shim (timeout), the genuine process must not outlive it."""
    import ctypes

    ctypes.CDLL(None).prctl(1, signal.SIGKILL)


def run(genuine: str, version: str, log: str, shim_directory: str, args: list[str]) -> int:
    environment = initial_environment()
    path = environment.get(b"PATH")
    if path is not None:
        kept = [entry for entry in path.split(b":") if entry != os.fsencode(shim_directory)]
        environment[b"PATH"] = b":".join(kept)
    completed = subprocess.run(
        [b"gh", *map(os.fsencode, args)], executable=genuine, env=environment,
        stderr=subprocess.PIPE, close_fds=False, preexec_fn=_die_with_parent, check=False,
    )
    view = memoryview(completed.stderr)
    try:
        while view:
            view = view[os.write(2, view):]
    except OSError:
        pass
    try:
        secrets = [environment[name].decode(errors="replace") for name in SECRET_NAMES if environment.get(name)]
        home = environment.get(b"HOME", b"").decode(errors="replace")
        row = {
            "argv": [sanitize(part, secrets) for part in ["gh", *args]],
            "genuine": genuine, "version": version, "cwd": os.getcwd(), "home": home,
            "present": {name.decode(): bool(environment.get(name)) for name in INDICATORS},
            "ghHostsFile": bool(home) and os.path.isfile(os.path.join(home, ".config/gh/hosts.yml")),
            "exit": completed.returncode,
            "stderr": sanitize(completed.stderr.decode(errors="replace"), secrets),
            **_subject(args),
        }
        _record(log, row)
    except Exception:  # instrumentation must never alter the genuine result
        pass
    if completed.returncode < 0:
        number = -completed.returncode
        if number not in (signal.SIGKILL, signal.SIGSTOP):
            signal.signal(number, signal.SIG_DFL)
        os.kill(os.getpid(), number)
        return 128 + number
    return completed.returncode


def install(directory: Path, log: Path, search_path: str) -> str:
    """Pin the genuine `gh` found on `search_path`, then write the shim. Returns the genuine path."""
    directory = Path(directory)
    genuine = shutil.which("gh", path=search_path)
    if genuine is None:
        raise RuntimeError("no genuine gh executable to observe")
    genuine = os.path.abspath(genuine)
    directory.mkdir(mode=0o700)
    if Path(genuine).resolve().parent == directory.resolve():
        raise RuntimeError("refusing to observe the observer itself")
    output = subprocess.run([genuine, "--version"], capture_output=True, text=True, check=True).stdout
    version = (output.splitlines() or [""])[0]
    shim = directory / "gh"
    shim.write_text(
        f"#!{sys.executable} -IB\n"
        "import sys\n"
        f"sys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n"
        "import gh_observer\n"
        f"raise SystemExit(gh_observer.run({genuine!r}, {version!r}, {str(log)!r}, {str(directory)!r}, sys.argv[1:]))\n",
        encoding="utf-8",
    )
    shim.chmod(0o700)
    return genuine


def records(log: Path) -> list[dict]:
    if not Path(log).is_file():
        return []
    return [json.loads(line) for line in Path(log).read_text(encoding="utf-8").splitlines() if line]


def missing_verifications(rows: list[dict], required: list[str]) -> list[str]:
    """Required subject digests with no observed, successful genuine attestation verification."""
    passed = {row.get("digest") for row in rows
              if row.get("argv", [])[1:3] == ["attestation", "verify"] and row.get("exit") == 0}
    return [digest for digest in required if digest not in passed]
