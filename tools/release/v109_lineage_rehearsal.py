"""HD-IL-13: rehearse ops-30 to ops-32 from rc.19 to the corrected candidate and a baseline (non-publishing).

Disposable CI runner only. Every lifecycle step runs the real CLI of a genuine published manager, with nothing replaced.
No provenance, journal, selector or record is substituted or written by this script. It writes two operator inputs: the
fixture's settings and, on the released target only, the Development designation, for which no command exists. The
fixture's user, projects, membership and commit are synthetic rows in its own disposable databases, and its login is
scripted. The failed cutover is produced by occupying the backup path while the operator prompt is open, which the
fence guard must refuse.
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
import socket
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
import baseline_interactive_rehearsal as ceremony  # noqa: E402
import candidate_upgrade as cu  # noqa: E402
import deploy  # noqa: E402
import development_candidate  # noqa: E402
import fresh_cutover  # noqa: E402
import release  # noqa: E402
import runtime_identity  # noqa: E402

REPOSITORY = "Hopeful117/devlog-ai"
RC19 = ("v0.4.0-rc.19", "61ebfb51547370718e75cf1415a6be70cfd6360dc9a89774c2691f9ba19bc881")
RC22 = ("v0.4.0-rc.22", "334d4724cbd533d6bc27c1b2c480a67d4cf320b7b218d7c6ad1b7529b6c4f4eb")
RC23 = ("v0.4.0-rc.23", "2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d")
V109_CANDIDATE = "67b83597cd7c2ad135386edcc75ecaf3b69060ab4993e02b3cbdbf7a465435b6"
V109_RELEASE = "b0a580e6ea3028087fbebdc3bd47a89ec354579bce6df35660b370b965e6659e"
CANDIDATE = "e9641409c1228ae0162bf231f518265dd06551ccb1191003bed68e0e1d75d694"
CANDIDATE_RELEASE = "1054fa601bd40000ea4e555150435251a5af8384a545dafb483e2ad06cd84876"
RUNS = {"ops-14": "50378403180", "ops-15": "50469820512", "ops-16": "50483173710", "ops-17": "50491505460",
        "ops-18": "50494525212", "ops-19": "50496732569", "ops-20": "50498288159", "ops-21": "50499600442",
        "ops-22": "50503634678", "ops-23": "50505785939", "ops-30": "51209334262", "ops-31": "51216376708",
        "ops-32": "51339630879"}
BEFORE_V109 = ("ops-9", "ops-10", "ops-11", "ops-13", "ops-14", "ops-15")
# Each of these must be recorded as an authenticated transition; the baseline's lineage depends on every edge.
# ops-25 is absent: once selected on this source, it refuses every later version.
AFTER_V109 = ("ops-16", "ops-17", "ops-18", "ops-19", "ops-20", "ops-21", "ops-22", "ops-23", "ops-30",
              "ops-31", "ops-32")
# Only ops-32 authorizes CANDIDATE, so it must be selected before the update and establishes the baseline itself.
# A distinct later version would consume that baseline. None is published: the succession stage is skipped and reported
# as not exercised. ops-30 to ops-31 exercised them on the previous candidate (run in the HD-IL-13 Story).
SUCCESSOR: str | None = None
# The product accepts only this scope for the first update of a released target (deploy.released_transition).
DESIGNATION = {"schemaVersion": 1, "enabled": True, "scope": "PERMANENT_PERSONAL"}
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


def operations_pin(version: str) -> dict:
    """The reviewed digests of a published version, from whichever pin list names it."""
    for name in ("supported-operations-predecessors.json", "authenticated-bootstrap-predecessors.json"):
        for row in json.loads((HERE.parent / "operations" / name).read_text())["predecessors"]:
            if row["operationsVersion"] == version:
                return row
    raise StageFailed(f"{version} is not pinned")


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
    bundle = next(directory.glob("*.sigstore.jsonl"))
    pin = operations_pin(version)
    if (release.file_sha256(archive) != pin["archiveSha256"]
            or release.file_sha256(bundle) != pin.get("attestationBundleSha256", release.file_sha256(bundle))):
        raise StageFailed(f"{version} files differ from their pinned digests")
    return archive, bundle


def selected_manager(root: Path) -> Path:
    state = deploy.operations.classify(root)
    if state.state != "SELECTED":
        raise StageFailed(f"no selected manager (state {state.state})")
    return root / deploy.operations.VERSIONS_DIR / state.digest / "deploy.py"


def manager(root: Path, *arguments, stdin="", script: Path | None = None) -> str:
    return sh([sys.executable, "-I", "-B", script or selected_manager(root), *arguments],
              cwd=root, stdin=stdin, timeout=2400)


def install_operations(work: Path, root: Path, version: str) -> str:
    archive, bundle = fetch_operations(work, version)
    before = deploy.operations.classify(root)
    script = None
    # The incoming bundle installs itself when nothing is selected yet, and for ops-16: ops-15 cannot record a
    # transition, and the retrospective repair is bound to one other installation.
    if before.state != "SELECTED" or version == "ops-16":
        staged = work / f"staged-{version}"
        deploy.operations.extract_archive(archive, staged)
        script = staged / "deploy.py"
    output = manager(root, "install-operations", str(root), str(archive), "--bundle", str(bundle), script=script)
    selected = deploy.operations.classify(root).digest
    if selected != operations_pin(version)["manifestSha256"]:
        raise StageFailed(f"{version} is not the selected manager after its installation")
    recorded = version in (*AFTER_V109, SUCCESSOR)
    if recorded:
        require_recorded_transition(root, before.digest, selected)
    report(f"operations {version}", "PASS", selected=selected, transitionRecorded=recorded)
    return output


def require_recorded_transition(root: Path, predecessor: str, successor: str) -> None:
    path = root / deploy.OPERATIONS_TRANSITION_HISTORY / successor / "transition.json"
    record = json.loads(path.read_bytes()) if path.is_file() else {}
    if (record.get("state"), record.get("predecessorManifestSha256")) != ("SUCCEEDED", predecessor):
        raise StageFailed(f"no completed transition record from {predecessor[:12]} to {successor[:12]}")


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


def wait_for_ports(*ports: int, timeout=120) -> None:
    """The login's closed connections hold the validation ports for about a minute (TIME_WAIT), and release-target
    requires them free. An operator types slower than this script; wait rather than report a false refusal."""
    deadline = time.monotonic() + timeout
    for port in ports:
        while True:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                try:
                    probe.bind(("127.0.0.1", port))
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise StageFailed(f"port {port} is still in use after {timeout}s") from None
            time.sleep(2)


def handoff(work: Path, root: Path, operation: str, backup: Path, destination: Path) -> None:
    journal = json.loads((root / ".fresh-cutover.json").read_bytes())
    binding = journal["binding"]
    validated = next(row["evidence"] for row in journal["stages"] if row["stage"] == "TARGET_VALIDATED")
    scope = (f"operation={operation} target={binding['targetProject']} backup={binding['backupSetId']} "
             f"handoff={fresh_cutover.digest([binding, validated])}")
    for phase, prefix, expected in (("authorize-cutover", "CUTOVER-HISTORICAL", "IN_PROGRESS"),
                                    ("release-target", "RELEASE-HISTORICAL-TARGET", "SUCCEEDED")):
        if phase == "release-target":
            wait_for_ports(18083, fresh_cutover.ISSUER_PORT)
        manager(root, phase, "--target", destination, "--operation-id", operation, "--fresh-backup", backup,
                "--confirm", f"{prefix} {scope}", script=selected_manager(root).with_name("historical_migration.py"))
        outcome = json.loads((root / ".fresh-cutover.json").read_bytes())["outcome"]
        if outcome != expected:
            raise StageFailed(f"{phase} left the cutover {outcome}")
        report(phase, "PASS", outcome=outcome)
    receipt = runtime_identity.released_binding(destination, binding["installationId"], verify_volumes=True)
    services = sh(["docker", "ps", "--filter", f"label=com.docker.compose.project={receipt['project']}", "--format",
                   '{{.Label "com.docker.compose.service"}}={{.Status}}']).split("\n")
    report("released runtime", "PASS", project=receipt["project"],
           releaseManifestSha256=receipt["releaseManifestSha256"], services=sorted(filter(None, services)))


def designate(target: Path) -> None:
    """The documented operator step: no product command creates the designation."""
    if not runtime_identity.has_binding(target):
        raise StageFailed("only a released target may be designated here")
    descriptor = os.open(target / deploy.DEVELOPMENT_POLICY, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(DESIGNATION, sort_keys=True) + "\n")


def acquire(work: Path, candidate: str) -> dict:
    """Fetch and verify a published candidate into the store the managers read."""
    store = work / "store"
    os.environ["DEVLOG_DEVELOPMENT_STORE"] = str(store)
    development_candidate.acquire_candidate("sha256:" + candidate, store)
    return json.loads((store / "development" / "candidates" / candidate / "candidate-manifest.json").read_bytes())


def runtime_diagnostic(target: Path) -> dict:
    """What the product recorded and Docker shows; its own message can hide the cause."""
    detail = {}
    try:
        record = json.loads((target / ".standalone-operation.json").read_bytes())
        detail = {key: record.get(key) for key in ("lastProvenStage", "outcome", "migration")}
        project = runtime_identity.read_binding(target)["project"]
        label = f"label=com.docker.compose.project={project}"
        rows = sh(["docker", "ps", "-a", "--filter", label, "--format",
                   '{{.Label "com.docker.compose.service"}}={{.Status}}'], timeout=30)
        detail["services"] = sorted(rows.split("\n"))
        core = sh(["docker", "ps", "-aq", "--filter", label, "--filter", "label=com.docker.compose.service=core"],
                  timeout=30).split()
        if core:
            detail["coreLog"] = clean(sh(["docker", "logs", "--tail", "40", core[0]], timeout=30), 3000)
    except Exception as error:  # a diagnostic never replaces the failure it describes
        detail["diagnosticError"] = clean(type(error).__name__, 100)
    return detail


def update_to_candidate(work: Path, target: Path, identity: Path) -> None:
    try:
        manager(target, "development-update", str(target), "sha256:" + CANDIDATE,
                str(work / "backup-candidate.age"), str(identity), stdin="yes\n")
    except StageFailed:
        report("candidate update diagnostic", "INFO", **runtime_diagnostic(target))
        raise
    if active_release(target) != CANDIDATE_RELEASE:
        raise StageFailed("update completed without selecting the candidate release")
    applied = cu.sql(target, "devlog_ai", "SELECT string_agg(version, ',' ORDER BY version) FROM "
                     "flyway_schema_history WHERE success AND version IN ('109','110','111')").strip()
    if applied != "109,110,111":
        raise StageFailed(f"unexpected migrations after the update: {applied}")
    report("candidate update", "PASS", activeRelease=CANDIDATE_RELEASE, migrations=applied)


# Runs the selected manager's own check, the one the MCP connector uses, against its own installation.
CONTINUITY = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import deploy
root = Path(sys.argv[2])
selected = deploy.require_selected_operations(root)
print(len(deploy.verify_operations_successor_continuity(root, deploy.historical_v109_activation(root), selected)))
"""


def require_continuity(target: Path, expected: int) -> None:
    edges = int(sh([sys.executable, "-I", "-B", "-c", CONTINUITY, selected_manager(target).parent, target], cwd=target))
    if edges != expected:
        raise StageFailed(f"continuity covers {edges} transitions, expected {expected}")
    report("operations continuity", "PASS", transitions=edges)


def baseline_diagnostic(target: Path, operation: str) -> dict:
    """The steps the manager recorded and Core's own read-only state; the manager hides Core's reason."""
    detail = runtime_diagnostic(target)
    evidence = target / ".identity-convergence"
    detail["recordedSteps"] = [path.name.split("PERSONAL_OWNER_")[-1].split(f"_{operation}")[0]
                               for path in sorted(evidence.glob(f"*_{operation}_*.json"))]
    try:  # the manager's own refusal hides Core's state, so read what Core stored
        detail["coreState"] = clean(database_rows(target, "SELECT concat_ws('|', operation_id, state) "
                                                  "FROM exceptional_installation_recovery_authorizations"), 400)
    except Exception as error:  # a diagnostic never replaces the failure it describes
        detail["coreState"] = clean(error, 400)
    return detail


ESTABLISHED = re.compile(r"Established prospective baseline ([0-9a-f-]{36}); operation ([0-9a-f-]{36});")


def establish_baseline(target: Path, identity: Path, user: dict, image: str) -> dict:
    operation = str(uuid.uuid4())
    try:
        outcome = ceremony.run_baseline(target, operation, user["subject"], image=image, username=user["username"],
                                        password=user["password"], identity=identity)
        if outcome["exitCode"]:
            raise StageFailed(f"exit {outcome['exitCode']} after {outcome['tokensObtained']} logins and "
                              f"{outcome['confirmationsSupplied']} confirmations: " + clean(outcome["output"]))
        established = ESTABLISHED.search(outcome["output"])
        if not established or established[2] != operation:
            raise StageFailed("the command succeeded without Core's establishment receipt: " + clean(outcome["output"]))
    except Exception:
        report("prospective baseline diagnostic", "INFO", **baseline_diagnostic(target, operation))
        raise
    baseline = {"baseline": established[1], "operation": operation, "subject": user["subject"],
                "operations": deploy.operations.classify(target).digest}
    report("prospective baseline", "PASS", logins=outcome["tokensObtained"],
           confirmations=outcome["confirmationsSupplied"], release=active_release(target), **baseline)
    return baseline


def database_rows(target: Path, statement: str) -> list[str]:
    return cu.sql(target, "devlog_ai", statement).split()


# What Core stored, read from the fixture's own database. Digests and identifiers only.
BASELINE_ROWS = """SELECT concat_ws('|', b.baseline_id, b.operation_id, b.establishing_human_subject,
    b.operations_manifest_sha256, b.candidate_manifest_sha256, b.release_manifest_sha256, a.state)
  FROM prospective_installation_baselines b
  JOIN exceptional_installation_recovery_authorizations a ON a.authorization_id = b.authorization_id"""
SUCCESSION_ROWS = """SELECT concat_ws('|', baseline_id, predecessor_operations_manifest_sha256,
    successor_operations_manifest_sha256, candidate_manifest_sha256, release_manifest_sha256,
    (application_transition_content IS NOT NULL)::text)
  FROM prospective_installation_successor_receipts"""


def succession_diagnostic(target: Path) -> dict:
    """The manager hides Core's reason, so show the state that Core compares. Read-only."""
    detail = runtime_diagnostic(target)
    for name, read in (("selected", lambda: deploy.operations.classify(target).digest),
                       ("baselines", lambda: database_rows(target, BASELINE_ROWS)),
                       ("successions", lambda: database_rows(target, SUCCESSION_ROWS))):
        try:
            detail[name] = read()
        except Exception as error:  # a diagnostic never replaces the failure it describes
            detail[name] = clean(error, 400)
    return detail


def consume_baseline(work: Path, target: Path, baseline: dict) -> None:
    """The establishing manager installs the successor, which must be recorded against that exact baseline."""
    try:
        result = json.loads(install_operations(work, target, SUCCESSOR).strip().splitlines()[-1])  # printed last
        recorded = (result.get("prospectiveBaselineSuccessor") or {}).get("coreReconciliation", "")
        successor = operations_pin(SUCCESSOR)["manifestSha256"]
        if (not recorded.startswith(f"Recorded baseline={baseline['baseline']} ")
                or f" predecessor={baseline['operations']} successor={successor} " not in recorded):
            raise StageFailed("Core did not record the succession on the established baseline: " + clean(recorded, 400))
    except Exception:
        report("baseline succession diagnostic", "INFO", **succession_diagnostic(target))
        raise
    report("baseline succession", "PASS", coreReceipt=clean(recorded, 600))


def read_back(target: Path, baseline: dict) -> None:
    """Core's own receipt through the selected manager, then the stored rows."""
    receipt = manager(target, "fresh-cutover", "prospective-baseline", "reconcile", "--root", str(target),
                      "--operation-id", baseline["operation"]).splitlines()
    expected = ["Baseline state: ESTABLISHED", *(f"{name}={baseline[name]}" for name in
                                                 ("operation", "baseline", "subject"))]
    missing = [line for line in expected if line not in receipt]
    if missing:
        raise StageFailed("Core's receipt differs from the established baseline: " + clean("; ".join(receipt), 600))
    application = f"{CANDIDATE}|{CANDIDATE_RELEASE}"
    stored = database_rows(target, BASELINE_ROWS)
    if stored != [f"{baseline['baseline']}|{baseline['operation']}|{baseline['subject']}|{baseline['operations']}|"
                  f"{application}|CONSUMED"]:
        raise StageFailed("the stored baseline differs: " + clean(stored, 800))
    expected = []
    if SUCCESSOR is not None:
        successor = operations_pin(SUCCESSOR)["manifestSha256"]
        expected = [f"{baseline['baseline']}|{baseline['operations']}|{successor}|{application}|true"]
    successions = database_rows(target, SUCCESSION_ROWS)
    if successions != expected:
        raise StageFailed("the stored succession differs: " + clean(successions, 800))
    report("baseline and succession read-back", "PASS", baselines=1, successions=len(expected))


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
        # The baseline needs a configured service agent, and it must not be the human. This one is synthetic.
        (root / ".env").write_text(environment.replace("FRONTEND_PORT=19083\n", "FRONTEND_PORT=18083\n")
                                   + f"KEYCLOAK_MCP_AGENT_PRINCIPAL_ID={uuid.uuid4()}\n")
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
        for version in BEFORE_V109:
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
        acquire(work, V109_CANDIDATE)
        terminal(root, ["development-update", str(root), "sha256:" + V109_CANDIDATE,
                        str(work / "backup-v109.age"), str(identity)])
        if active_release(root) != V109_RELEASE:
            raise StageFailed("transition completed without selecting the V109 release")
        report(stage, "PASS", activeRelease=active_release(root))

        for version in AFTER_V109:
            stage = f"operations {version}"
            install_operations(work, root, version)

        stage = "fresh cutover run"
        operation, backup, destination = fresh_cutover_run(work, root, identity, user)
        report(stage, "PASS")
        stage = "cutover authorization and release"
        handoff(work, root, operation, backup, destination)

        stage = "Development designation"
        designate(destination)
        report(stage, "PASS", scope=DESIGNATION["scope"])
        stage = "candidate update"
        candidate = acquire(work, CANDIDATE)
        update_to_candidate(work, destination, identity)
        stage = "operations continuity"
        require_continuity(destination, len(AFTER_V109))
        stage = "prospective baseline"
        baseline = establish_baseline(destination, identity, user, candidate["artifacts"]["ai-engine"]["reference"])
        stage = "baseline succession"
        if SUCCESSOR is None:
            report(stage, "NOT_EXERCISED", reason="no published version succeeds the establishing one")
        else:
            consume_baseline(work, destination, baseline)
        stage = "baseline and succession read-back"
        read_back(destination, baseline)
        stage = "final operations continuity"
        require_continuity(destination, len(AFTER_V109) + (SUCCESSOR is not None))
        return 0
    except Exception as error:  # fail closed; the first refusal is the answer
        report(stage, "FAIL", error=clean(f"{type(error).__name__}: {error}"))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
