"""HD-IL-13 feasibility: reach a released V109 runtime using only published artifacts (non-publishing).

Disposable CI runner only. Every step runs the real CLI of a genuine published manager; no provenance,
journal, selector or record is substituted or written by this script. The failed cutover is produced by
restarting a source container while the operator prompt is open, which the fence guard must refuse.
Stops at the first refusal and prints one record per stage.
"""
from __future__ import annotations

import json
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
for directory in (HERE, HERE.parent / "standalone", HERE.parent / "operations"):
    sys.path.insert(0, str(directory))
import candidate_upgrade as cu  # noqa: E402
import deploy  # noqa: E402
import release  # noqa: E402

REPOSITORY = "Hopeful117/devlog-ai"
RC19 = ("v0.4.0-rc.19", "61ebfb51547370718e75cf1415a6be70cfd6360dc9a89774c2691f9ba19bc881")
RC22 = ("v0.4.0-rc.22", "334d4724cbd533d6bc27c1b2c480a67d4cf320b7b218d7c6ad1b7529b6c4f4eb")
RC23 = ("v0.4.0-rc.23", "2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d")
V109_CANDIDATE = "67b83597cd7c2ad135386edcc75ecaf3b69060ab4993e02b3cbdbf7a465435b6"
PUBLIC = ("ops-8", "ops-9", "ops-10", "ops-11", "ops-13")
RUNS = {"ops-14": "50378403180"}
SECRET = re.compile(r"eyJ[A-Za-z0-9_.-]{12,}|gh[pousr]_[A-Za-z0-9_]{8,}|AGE-SECRET-KEY-[A-Z0-9]+")


class StageFailed(Exception):
    pass


def clean(text: str, limit: int = 1500) -> str:
    return SECRET.sub("[REDACTED]", str(text))[-limit:]


def report(stage: str, result: str, **detail) -> None:
    print(json.dumps({"stage": stage, "result": result, **detail}, sort_keys=True), flush=True)


def sh(command, *, cwd=None, stdin="", timeout=1800, env=None) -> str:
    completed = subprocess.run([str(part) for part in command], cwd=cwd, input=stdin, capture_output=True,
                               text=True, timeout=timeout, check=False, env=env)
    if completed.returncode:
        raise StageFailed(clean(completed.stderr.strip() or completed.stdout.strip()
                                or f"exit {completed.returncode}"))
    return completed.stdout


def fetch_operations(work: Path, version: str) -> tuple[Path, Path]:
    directory = work / "operations-artifacts" / version
    directory.mkdir(parents=True)
    if version in RUNS:
        for name in ("operations-bundle", "operations-attestation"):
            sh(["gh", "run", "download", RUNS[version], "-R", REPOSITORY, "-n", name, "-D", directory])
    else:
        sh(["gh", "release", "download", version, "-R", REPOSITORY, "-D", directory,
            "-p", "*.tar.gz", "-p", "*.sigstore.jsonl"])
    archive = next(directory.glob("*.tar.gz"))
    pins = json.loads((HERE.parent / "operations" / "supported-operations-predecessors.json").read_text())
    rows = pins if isinstance(pins, list) else next(v for v in pins.values() if isinstance(v, list))
    pin = next(row for row in rows if row["operationsVersion"] == version)
    if release.file_sha256(archive) != pin["archiveSha256"]:
        raise StageFailed(f"{version} archive differs from its pinned digest")
    return archive, next(directory.glob("*.sigstore.jsonl"))


def selected_manager(root: Path) -> Path:
    state = deploy.operations.classify(root)
    if state.state != "SELECTED":
        raise StageFailed(f"no selected manager (state {state.state})")
    return root / deploy.operations.VERSIONS_DIR / state.digest / "deploy.py"


def manager(root: Path, *arguments, stdin="", script: Path | None = None) -> str:
    return sh([sys.executable, "-I", "-B", script or selected_manager(root), *arguments],
              cwd=root, stdin=stdin, timeout=2400)


def install_operations(work: Path, root: Path, version: str) -> None:
    archive, bundle = fetch_operations(work, version)
    script = None
    if deploy.operations.classify(root).state != "SELECTED":
        staged = work / f"staged-{version}"
        deploy.operations.extract_archive(archive, staged)
        script = staged / "deploy.py"
    manager(root, "install-operations", str(root), str(archive), "--bundle", str(bundle), script=script)
    report(f"operations {version}", "PASS", selected=deploy.operations.classify(root).digest)


def pull_images(directory: Path) -> None:
    manifest = json.loads((directory / release.MANIFEST).read_bytes())
    for image in deploy.release_images(manifest).values():
        sh(["docker", "pull", "--quiet", image])


def active_release(root: Path) -> str:
    return (root / ".active-release").read_text(encoding="ascii").strip()


def update(work: Path, root: Path, releases: Path, predecessor: tuple, identity: Path) -> None:
    version, digest = predecessor
    target = cu.verify_predecessor(releases, version, digest)
    pull_images(target)
    manager(root, "update", str(root), str(target), str(work / f"backup-{version}.age"), str(identity),
            stdin="yes\n")
    if active_release(root) != digest:
        raise StageFailed("update completed without selecting the target release")
    report(f"update {version}", "PASS", activeRelease=digest)


def terminal(root: Path, arguments: list[str], *, on_prompt=None, timeout=2400) -> str:
    """Run a selected-manager command on a PTY, typing back exactly the confirmation it prints."""
    command = [sys.executable, "-I", "-B", str(selected_manager(root)), *arguments]
    child, master = pty.fork()
    if child == 0:
        try:
            os.chdir(root)
            os.execv(command[0], command)
        finally:
            os._exit(127)
    output, answered, started, status = bytearray(), 0, time.monotonic(), None
    prompt = re.compile(r"(?:Type exactly:\n(?P<a>[^\n]+)\n> )|"
                        r"(?:\n(?P<b>[^\n]+)\nType the exact confirmation: )|"
                        r"(?:Type exactly: (?P<c>[^\n]+)\n> )")
    try:
        while time.monotonic() - started < timeout:
            ready, _, _ = select.select([master], [], [], 0.5)
            if ready:
                try:
                    output.extend(os.read(master, 8192))
                    continue
                except OSError:
                    pass
            text = output.decode("utf-8", "replace").replace("\r\n", "\n")
            matches = list(prompt.finditer(text))
            if len(matches) > answered:
                expected = next(group for group in matches[answered].groups() if group)
                if on_prompt is not None:
                    on_prompt(expected)
                os.write(master, expected.encode() + b"\n")
                answered += 1
                continue
            waited, child_status = os.waitpid(child, os.WNOHANG)
            if waited:
                status = child_status
                break
        else:
            os.kill(child, 9)
            raise StageFailed("command exceeded its timeout: " + clean(output.decode("utf-8", "replace")))
    finally:
        os.close(master)
        if status is None:
            _, status = os.waitpid(child, 0)
    text = output.decode("utf-8", "replace").replace("\r\n", "\n")
    code = os.waitstatus_to_exitcode(status)
    if code:
        raise StageFailed(f"exit {code} after {answered} confirmations: " + clean(text))
    return text


def wait_healthy(root: Path, timeout=300) -> None:
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        rows = deploy.compose_status(root)
        if len(rows) == 5 and all(row.get("State") == "running" and row.get("Health") == "healthy"
                                  for row in rows.values()):
            return
        time.sleep(5)
    raise StageFailed("services did not return to healthy")


def failed_cutover(work: Path, root: Path, identity: Path) -> tuple[str, Path, Path]:
    operation = str(uuid.uuid4())
    backup, destination = work / "cutover-failed.age", work / "cutover-failed-target"
    arguments = ["fresh-cutover", "run", "--root", str(root), "--backup-output", str(backup),
                 "--recovery-identity", str(identity), "--target-destination", str(destination),
                 "--operation-id", operation, "--confirm-production-run"]

    def restart_a_source_service(_expected):
        sh([root / "compose.sh", "restart", "frontend"], cwd=root)
        wait_healthy(root)

    try:
        terminal(root, arguments, on_prompt=restart_a_source_service)
    except StageFailed as error:
        journal = json.loads((root / ".fresh-cutover.json").read_bytes())
        stages = [row["stage"] for row in journal["stages"]]
        if journal["outcome"] != "FAILED_PRE_BOUNDARY" or stages[-1] != "MAINTENANCE_LOCKED":
            raise StageFailed(f"failure is not pre-fence: {journal['outcome']} {stages}: {error}") from error
        report("failed cutover (expected refusal)", "PASS", outcome=journal["outcome"], lastStage=stages[-1],
               reason=clean(error, 300))
        return operation, backup, destination
    raise StageFailed("the cutover did not refuse the changed source")


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="v109-"))
    stage = "rc.19 install"
    try:
        releases = work / "releases"
        source = cu.verify_predecessor(releases, *RC19)
        raw = (source / release.MANIFEST).read_bytes()
        identity = work / "identity.age"
        deploy.run_command(["age-keygen", "-o", str(identity)], cwd=work)
        recipient = deploy.run_command(["age-keygen", "-y", str(identity)], cwd=work)
        root = work / f"devlog-{os.urandom(8).hex()}"
        cu.assert_isolation(root.name)
        cu.prepare_fixture(root, recipient, source, json.loads(raw), raw, source)
        pull_images(source)
        cu.start_fixture(root, "rc.19 source")
        cu.seed(root)  # same disposable state the update rehearsal seeds; the fingerprint reads it
        report(stage, "PASS", installation=root.name, activeRelease=active_release(root))

        stage = "ops-8"
        install_operations(work, root, "ops-8")
        for predecessor in (RC22, RC23):
            stage = f"update {predecessor[0]}"
            update(work, root, releases, predecessor, identity)
        for version in ("ops-9", "ops-10", "ops-11", "ops-13", "ops-14"):
            stage = f"operations {version}"
            install_operations(work, root, version)

        stage = "failed cutover"
        operation, backup, destination = failed_cutover(work, root, identity)
        stage = "reconcile pre-fence"
        terminal(root, ["fresh-cutover", "reconcile-pre-fence", "--root", str(root), "--backup-output",
                        str(backup), "--target-destination", str(destination), "--operation-id", operation,
                        "--expected-release-manifest", RC23[1], "--confirm-pre-fence-reconciliation"])
        report(stage, "PASS")

        stage = "V109 one-time transition"
        os.environ["DEVLOG_DEVELOPMENT_STORE"] = str(work / "store")
        import development_candidate
        development_candidate.acquire_candidate("sha256:" + V109_CANDIDATE, work / "store")
        terminal(root, ["development-update", str(root), "sha256:" + V109_CANDIDATE,
                        str(work / "backup-v109.age"), str(identity)])
        if active_release(root) == RC23[1]:
            raise StageFailed("transition completed without selecting the V109 release")
        report(stage, "PASS", activeRelease=active_release(root))
        return 0
    except Exception as error:  # fail closed; the first refusal is the answer
        report(stage, "FAIL", error=clean(f"{type(error).__name__}: {error}"))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
