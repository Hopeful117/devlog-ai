"""HD-IL-13 feasibility: reach a released V109 runtime using only published artifacts (non-publishing).

Disposable CI runner only. Every lifecycle step runs the real CLI of a genuine published manager; no
provenance, journal, selector or record is substituted or written by this script. The fixture's user, projects,
membership and commit are synthetic rows in its own disposable databases, and its login is scripted. The failed cutover is produced by
occupying the backup path while the operator prompt is open, which the fence guard must refuse.
Stops at the first refusal and prints one record per stage.
"""
from __future__ import annotations

import html
import http.client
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
from urllib.parse import urlencode, urlsplit

HERE = Path(__file__).resolve().parent
for directory in (HERE, HERE.parent / "standalone", HERE.parent / "operations"):
    sys.path.insert(0, str(directory))
import candidate_upgrade as cu  # noqa: E402
import deploy  # noqa: E402
import fresh_cutover  # noqa: E402
import release  # noqa: E402

REPOSITORY = "Hopeful117/devlog-ai"
RC19 = ("v0.4.0-rc.19", "61ebfb51547370718e75cf1415a6be70cfd6360dc9a89774c2691f9ba19bc881")
RC22 = ("v0.4.0-rc.22", "334d4724cbd533d6bc27c1b2c480a67d4cf320b7b218d7c6ad1b7529b6c4f4eb")
RC23 = ("v0.4.0-rc.23", "2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d")
V109_CANDIDATE = "67b83597cd7c2ad135386edcc75ecaf3b69060ab4993e02b3cbdbf7a465435b6"
PUBLIC = ("ops-8", "ops-9", "ops-10", "ops-11", "ops-13")
RUNS = {"ops-14": "50378403180", "ops-15": "50469820512"}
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


def terminal(root: Path, arguments: list[str], *, on_prompt=None, responders=(), timeout=2400) -> str:
    """Run a selected-manager command on a PTY, typing back exactly the confirmation it prints."""
    command = [sys.executable, "-I", "-B", str(selected_manager(root)), *arguments]
    child, master = pty.fork()
    if child == 0:
        try:
            os.chdir(root)
            os.execv(command[0], command)
        finally:
            os._exit(127)
    output, answered, started, status, pending = bytearray(), 0, time.monotonic(), None, list(responders)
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
            found = pending[0][0].search(text) if pending else None
            if found:
                reply = pending.pop(0)[1](found)
                if reply is not None:
                    os.write(master, reply.encode() + b"\n")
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


def failed_cutover(work: Path, root: Path, identity: Path) -> tuple[str, Path, Path]:
    operation = str(uuid.uuid4())
    backup, destination = work / "cutover-failed.age", work / "cutover-failed-target"
    arguments = ["fresh-cutover", "run", "--root", str(root), "--backup-output", str(backup),
                 "--recovery-identity", str(identity), "--target-destination", str(destination),
                 "--operation-id", operation, "--confirm-production-run"]

    def occupy_the_backup_path(_expected):
        backup.touch(exist_ok=False)

    try:
        terminal(root, arguments, on_prompt=occupy_the_backup_path)
    except StageFailed as error:
        backup.unlink()  # our own empty file; the source services were never touched
        journal = json.loads((root / ".fresh-cutover.json").read_bytes())
        stages = [row["stage"] for row in journal["stages"]]
        if journal["outcome"] != "FAILED_PRE_BOUNDARY" or stages[-1] != "MAINTENANCE_LOCKED":
            raise StageFailed(f"failure is not pre-fence: {journal['outcome']} {stages}: {error}") from error
        report("failed cutover (expected refusal)", "PASS", outcome=journal["outcome"], lastStage=stages[-1],
               reason=clean(error, 300))
        return operation, backup, destination
    raise StageFailed("the cutover did not refuse the occupied backup path")


def browser_login(authorization_url: str, username: str, password: str) -> None:
    """The synthetic user's login: the same pages a browser would load, over the two loopback listeners."""
    cookies: dict[str, str] = {}

    def request(method: str, url: str, body: str | None = None):
        parts = urlsplit(url)
        connection = http.client.HTTPConnection("127.0.0.1", parts.port, timeout=30)
        headers = {"Host": parts.netloc}
        if cookies:
            headers["Cookie"] = "; ".join(f"{name}={value}" for name, value in cookies.items())
        if body is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        try:
            connection.request(method, parts.path + (f"?{parts.query}" if parts.query else ""), body, headers)
            response = connection.getresponse()
            for name, value in response.getheaders():
                if name.lower() == "set-cookie":
                    key, _, rest = value.partition("=")
                    cookies[key] = rest.split(";", 1)[0]
            return response.status, response.getheader("Location"), response.read().decode("utf-8", "replace")
        finally:
            connection.close()

    status, _, page = request("GET", authorization_url)
    form = re.search(r'action="([^"]*login-actions/authenticate[^"]*)"', page)
    if status != 200 or not form:
        raise StageFailed(f"login page unavailable (HTTP {status})")
    status, location, _ = request("POST", html.unescape(form.group(1)),
                                  urlencode({"username": username, "password": password, "credentialId": ""}))
    if status != 302 or not location or urlsplit(location).path != fresh_cutover.CALLBACK:
        raise StageFailed(f"login was not redirected to the validation callback (HTTP {status})")
    status, _, _ = request("GET", location)
    if status != 200:
        raise StageFailed(f"validation callback refused the login (HTTP {status})")


def seed_access(root: Path) -> dict:
    """A user who can read the seeded project and not a second one, plus one commit of history."""
    admin = (root / "secrets" / "keycloak-admin").read_text(encoding="ascii").strip()
    user = {"username": "lineage-user", "password": os.urandom(24).hex()}

    def kcadm(*arguments) -> str:
        return sh([root / "compose.sh", "exec", "-T", "keycloak", "/opt/keycloak/bin/kcadm.sh", *arguments,
                   "--config", "/tmp/kcadm.config"], cwd=root)

    kcadm("config", "credentials", "--server", "http://localhost:8080", "--realm", "master",
          "--user", "devlog-technical-admin", "--password", admin)
    user["subject"] = kcadm("create", "users", "-r", "devlog", "-i", "-s", f"username={user['username']}",
                            "-s", "enabled=true", "-s", "emailVerified=true", "-s", "firstName=Lineage",
                            "-s", "lastName=Fixture", "-s", "email=lineage-user@example.test").strip()
    kcadm("set-password", "-r", "devlog", "--userid", user["subject"], "--new-password", user["password"])
    source, denied = str(uuid.uuid4()), str(uuid.uuid4())
    for statement in (
        "INSERT INTO projects (id,name,slug,description,status,created_at,updated_at) VALUES "
        f"('{denied}','Denied Fixture','denied-fixture','disposable fixture','ACTIVE',now(),now())",
        "INSERT INTO project_memberships (id,principal_id,project_id,role) VALUES "
        f"('{uuid.uuid4()}','{user['subject']}','{cu.CORE_ROW}','PROJECT_READER')",
        "INSERT INTO sources (id,project_id,type,name,repository_url,active,created_at,updated_at) VALUES "
        f"('{source}','{cu.CORE_ROW}','GIT','fixture','https://example.test/fixture.git',false,now(),now())",
        "INSERT INTO project_commits (id,project_id,source_id,commit_hash,committed_at,subject,full_message,"
        "root_commit,merge_commit,files_changed,insertions,deletions,binary_files,imported_at) VALUES "
        f"('{uuid.uuid4()}','{cu.CORE_ROW}','{source}','{'a' * 40}',now(),'fixture','fixture',"
        "true,false,0,0,0,0,now())",
    ):
        cu.sql(root, "devlog_ai", statement)
    return user


def fresh_cutover_run(work: Path, root: Path, identity: Path, user: dict) -> tuple[str, Path, Path]:
    operation = str(uuid.uuid4())
    backup, destination = work / "cutover.age", work / "cutover-target"

    def reply(value):
        return lambda _found: value

    def login(found):
        browser_login(found.group(1), user["username"], user["password"])

    terminal(root, ["fresh-cutover", "run", "--root", str(root), "--backup-output", str(backup),
                    "--recovery-identity", str(identity), "--target-destination", str(destination),
                    "--operation-id", operation, "--confirm-production-run"],
             responders=(
                 (re.compile(r"Confirmed Keycloak user subject \(UUID\): "), reply(user["subject"])),
                 (re.compile(r"project slug this user can read: "), reply("update-fixture")),
                 (re.compile(r"project slug this user cannot read: "), reply("denied-fixture")),
                 (re.compile(r"(http://devlog\.localhost:18084/\S+/auth\?\S+)\n"), login),
             ))
    return operation, backup, destination


def handoff(work: Path, root: Path, operation: str, backup: Path, destination: Path) -> None:
    journal = json.loads((root / ".fresh-cutover.json").read_bytes())
    binding = journal["binding"]
    validated = next(row["evidence"] for row in journal["stages"] if row["stage"] == "TARGET_VALIDATED")
    scope = (f"operation={operation} target={binding['targetProject']} backup={binding['backupSetId']} "
             f"handoff={fresh_cutover.digest([binding, validated])}")
    for phase, prefix, expected in (("authorize-cutover", "CUTOVER-HISTORICAL", "IN_PROGRESS"),
                                    ("release-target", "RELEASE-HISTORICAL-TARGET", "SUCCEEDED")):
        manager(root, phase, "--target", str(destination), "--operation-id", operation,
                "--fresh-backup", str(backup), "--confirm", f"{prefix} {scope}",
                script=selected_manager(root).with_name("historical_migration.py"))
        outcome = json.loads((root / ".fresh-cutover.json").read_bytes())["outcome"]
        if outcome != expected:
            raise StageFailed(f"{phase} left the cutover {outcome}")
        report(phase, "PASS", outcome=outcome)
    receipt = json.loads((destination / ".fresh-cutover-target.json").read_bytes())
    services = sh(["docker", "ps", "--filter", f"label=com.docker.compose.project={receipt['project']}", "--format",
                   '{{.Label "com.docker.compose.service"}}={{.Status}}']).split("\n")
    report("released runtime", "PASS", project=receipt["project"],
           releaseManifestSha256=receipt["releaseManifestSha256"], services=sorted(filter(None, services)))


# The product withholds a reconstruction error's detail. This repeats the same steps from the verified backup into a
# second disposable destination, with the selected manager's own code, and prints only source locations and the key.
DIAGNOSE_RECONSTRUCTION = """
import argparse, importlib.util, json, sys, traceback
from pathlib import Path
manager, backup, identity, destination = map(Path, sys.argv[1:5])
def load(name):
    spec = importlib.util.spec_from_file_location("devlog_diagnose_" + name, manager / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
recovery, cutover = load("recovery"), load("fresh_cutover")
try:
    restored = recovery.restore(argparse.Namespace(backup=backup, identity=identity, destination=destination,
                                fresh_cluster=True, normalize_historical_roles=False),
                                cutover_source=lambda root, project: None, cutover_override=cutover.VALIDATION_OVERRIDE)
    report = json.loads((destination / "recovery-reports" / "fresh-cluster-reconstruction.json").read_text())
    print("restore returned", sorted(restored), "report keys", sorted(report),
          "functional checks", sorted(report.get("functionalChecks", {})))
except BaseException as error:
    for frame in traceback.extract_tb(error.__traceback__):
        print(f"{Path(frame.filename).name}:{frame.lineno} {frame.name}")
    print(type(error).__name__, repr(error.args[0])[:200] if isinstance(error, KeyError) else str(error)[:400])
"""


def diagnose_reconstruction(work: Path, root: Path, identity: Path) -> None:
    output = sh([sys.executable, "-I", "-B", "-c", DIAGNOSE_RECONSTRUCTION, selected_manager(root).parent,
                 work / "cutover.age", identity, work / "diagnostic-target"], cwd=root)
    report("reconstruction diagnostic", "PASS", trace=clean(output, 2500))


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
        # The shipped realm only accepts login redirects on the default install port.
        environment = (root / ".env").read_text()
        (root / ".env").write_text(environment.replace("FRONTEND_PORT=19083\n", "FRONTEND_PORT=18083\n"))
        pull_images(source)
        cu.start_fixture(root, "rc.19 source")
        cu.seed(root)  # same disposable state the update rehearsal seeds; the fingerprint reads it
        report(stage, "PASS", installation=root.name, activeRelease=active_release(root))

        stage = "ops-8"
        install_operations(work, root, "ops-8")
        for predecessor in (RC22, RC23):
            stage = f"update {predecessor[0]}"
            update(work, root, releases, predecessor, identity)
        for command in ("identity-converge", "harden-roles"):
            stage = command
            output = manager(root, command, str(root), str(work / f"backup-{command}.age"), str(identity),
                             stdin="y\n")
            report(stage, "PASS", output=clean(output.strip(), 300))
        stage = "synthetic user and projects"
        user = seed_access(root)
        report(stage, "PASS")
        for version in ("ops-9", "ops-10", "ops-11", "ops-13", "ops-14", "ops-15"):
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

        stage = "V109 fresh cutover run"
        operation, backup, destination = fresh_cutover_run(work, root, identity, user)
        report(stage, "PASS")
        stage = "cutover authorization and release"
        handoff(work, root, operation, backup, destination)
        return 0
    except Exception as error:  # fail closed; the first refusal is the answer
        report(stage, "FAIL", error=clean(f"{type(error).__name__}: {error}"))
        if stage == "V109 fresh cutover run" and "TARGET_RECONSTRUCTED" in str(error):
            try:
                diagnose_reconstruction(work, root, identity)
            except Exception as failure:
                report("reconstruction diagnostic", "FAIL", error=clean(failure))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
