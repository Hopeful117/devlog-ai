"""Prepublication check of the baseline succession (ADR-093 D34), on the exact Operations archive before it is signed.

The prepublication gate has no database, so it cannot see a version that installs but fails to record its succession.
This check starts the real application in a disposable installation, with a baseline established by the predecessor:

  1. the predecessor's own `install-operations` installs the archive and must record the succession;
  2. the archive's own manager reads the baseline back, and treats the same archive as already installed;
  3. the archive's own manager installs a synthetic next version and must record that succession too, because the code
     that records a succession is always the replaced version's.

After each step, Core's database must hold exactly the expected receipts: same baseline, versions, archive, candidate
and release. Anything missing or different refuses the publication.

Real: the five services from the candidate's images, Flyway, the Core command, compose.sh and its guards, the installed
managers and their exact command line, the application observations and GitHub's verification of the candidate.
Synthetic: the installation, its deployment record, and the baseline with its consumed authorization (inserted in SQL;
no human login, so establishing a baseline is not tested). Skipped: provenance of the two Operations archives, which are
not signed yet. Removed: the published ports, so the check never conflicts with another installation.

It does not replace a full succession rehearsal. It touches only the containers, volumes and network of its own project.

Usage:
  python3 -I -B tools/operations/succession_check.py --archive ARCHIVE --predecessor-archive ARCHIVE --summary FILE \\
      [--candidates DIR]     (one directory per candidate manifest SHA-256; without it, they are downloaded with oras)
"""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "standalone"), str(HERE.parent / "release"), str(HERE)]
import build_operations_bundle  # noqa: E402
import deploy  # noqa: E402
import development_candidate  # noqa: E402
import fresh_cutover  # noqa: E402
import maintenance  # noqa: E402
import operations  # noqa: E402
import runtime_identity  # noqa: E402

PORTS = re.compile(r'    ports:\n(?:      - "[^"\n]+"\n)+')
RECEIPTS = """SELECT COALESCE(json_agg(json_build_object(
    'baseline', baseline_id, 'installation', installation_id,
    'predecessor', predecessor_operations_manifest_sha256, 'successor', successor_operations_manifest_sha256,
    'candidate', candidate_manifest_sha256, 'release', release_manifest_sha256,
    'transition', transition_evidence_sha256, 'application', application_transition_sha256,
    'content', application_transition_content) ORDER BY recorded_at, receipt_id), '[]')
  FROM prospective_installation_successor_receipts"""

# Started by the interpreter itself, so the process keeps the exact command line that the installed guards check.
# It calls the installed manager's own function, as `install-operations` does, without the provenance check of the
# archives named here: they are not signed yet. Any other archive is refused.
HOOK = r'''
import sys
_arguments = sys.orig_argv
if (len(_arguments) == 8 and _arguments[1:3] == ["-I", "-B"] and _arguments[4] == "install-operations"
        and _arguments[6] != "--bundle" and _arguments[7].startswith("--bundle=")):
    import hashlib, json, os, traceback
    code = 1
    try:
        sys.dont_write_bytecode = True
        sys.path.insert(0, os.path.dirname(_arguments[3]))
        import deploy

        def unsigned(archive, _manifest, _bundle=None):
            if hashlib.sha256(archive.read_bytes()).hexdigest() not in UNSIGNED:
                raise deploy.DeploymentBlocked("the succession check accepts only its own archives")

        print(json.dumps(deploy.install_operations(
            _arguments[5], _arguments[6], bundle_value=_arguments[7].partition("=")[2], verify_provenance=unsigned)))
        code = 0
    except BaseException:
        traceback.print_exc()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
'''


class SuccessionFailure(SystemExit):
    pass


def fail(message: str) -> None:
    raise SuccessionFailure(f"Succession check refused: {message}")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def read_archive(archive: Path) -> tuple[str, dict, dict[str, bytes]]:
    """Return the version identity, manifest and files of an archive, through the installer's own verification."""
    with tempfile.TemporaryDirectory(prefix="succession-archive-") as directory:
        raw = operations.extract_archive(archive, Path(directory))
        manifest = operations.read_manifest_bytes(raw)
        return sha(raw), manifest, {name: (Path(directory) / name).read_bytes() for name in manifest["files"]}


def next_archive(digest: str, manifest: dict, files: dict[str, bytes], output: Path) -> str:
    """The same files as a synthetic next version, whose only Operations predecessor is the tested one."""
    following = dict(
        manifest, operationsVersion=f"ops-{int(manifest['operationsVersion'].removeprefix('ops-')) + 1}",
        predecessors=[item for item in manifest["predecessors"] if item["kind"] != "operations"]
        + [{"kind": "operations", "operationsManifestSha256": digest}],
    )
    raw = (json.dumps(following, indent=2, sort_keys=True) + "\n").encode()
    operations.read_manifest_bytes(raw)
    build_operations_bundle.write_archive(output, files, raw)
    return sha(raw)


def common_targets(predecessor: dict, successor: dict) -> list[tuple[str, str]]:
    """Development applications that both versions declare; the active one must be among them to be continued."""
    declared = [[(item["candidateManifestSha256"], item["releaseManifestSha256"])
                 for item in manifest["applicationTargets"] if isinstance(item, dict)]
                for manifest in (predecessor, successor)]
    common = [target for target in declared[1] if target in declared[0]]
    if not common:
        fail("no Development application is declared by both versions, so no succession would be recorded")
    return common


def newest_target(targets: list[tuple[str, str]], candidates: Path) -> tuple[str, str]:
    """The only application that no other one was built to replace."""
    replaced = {json.loads((candidates / candidate / "candidate-manifest.json").read_bytes())
                ["compatibility"]["predecessorManifestSha256"].removeprefix("sha256:") for candidate, _ in targets}
    remaining = [target for target in targets if target[1] not in replaced]
    if len(remaining) != 1:
        fail("the newest common Development application is ambiguous")
    return remaining[0]


def run(command: list, *, timeout: int, what: str, **options) -> bytes:
    try:
        completed = subprocess.run([str(item) for item in command], stdin=options.pop("stdin", subprocess.DEVNULL),
                                   capture_output=True, timeout=timeout, check=False, **options)
    except (OSError, subprocess.TimeoutExpired) as error:
        fail(f"{what}: {type(error).__name__}")
    if completed.returncode:
        fail(f"{what}:\n" + completed.stderr.decode("utf-8", "replace")[-3000:])
    return completed.stdout


class Installation:
    """A disposable released installation, running the real application and holding a synthetic baseline."""

    def __init__(self, work: Path, candidates: Path, target: tuple[str, str]):
        self.work, self.root = work, work / "installation"
        self.candidate, self.release = target
        self.installation = "devlog-" + secrets.token_hex(8)
        self.project = "dlrestore-" + secrets.token_hex(8)
        self.operation, self.baseline = str(uuid.uuid4()), str(uuid.uuid4())
        self.retained = self.root / "development-candidates" / self.candidate
        self.root.mkdir(mode=0o700)
        self.retained.parent.mkdir(mode=0o700)
        shutil.copytree(candidates / self.candidate, self.retained)
        # Ambient Compose or DevLog settings must not reach the installation under test.
        self.environment = {name: value for name, value in os.environ.items()
                            if not name.startswith(("DEVLOG_", "COMPOSE_"))}

    def put(self, name: str, data, mode: int = 0o600) -> None:
        path = self.root / name
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        path.chmod(mode)

    def prepare(self, predecessor: Path, digest: str) -> None:
        """Write what a released installation holds after an accepted update to this application."""
        candidate, identity = development_candidate.verify_candidate(self.retained)
        raw = (self.retained / "releaseManifest.artifact").read_bytes()
        if identity != "sha256:" + self.candidate or sha(raw) != self.release:
            fail("the candidate does not contain the declared application")
        manifest = json.loads(raw)
        target = deploy.VerifiedTarget("DEVELOPMENT", manifest, raw, self.release, identity, self.retained,
                                       candidate["payload"]["digest"], {}, candidate)
        with tarfile.open(self.retained / "standalone.artifact") as bundle:
            for member in bundle:
                if member.isreg():
                    # Services read their mounted files under another user identifier.
                    self.put(member.name, bundle.extractfile(member).read(),
                             0o755 if member.name.endswith((".sh", ".py")) else 0o644)
        self.put(".project", self.installation + "\n", 0o644)
        for name in deploy.SECRET_CONTRACT["secrets"]:
            self.put("secrets/" + name, (base64.b64encode(secrets.token_bytes(32)).decode()
                                         if name == "devlog-credential-encryption" else secrets.token_hex(32)) + "\n")
        images = deploy.release_images(deploy.runtime_manifest(manifest, target))
        settings = {
            "INSTALL_ROOT": self.root, "FRONTEND_PORT": 18092,
            "KEYCLOAK_ISSUER_URI": fresh_cutover.ISSUER, "KEYCLOAK_ISSUER_ORIGIN": fresh_cutover.ISSUER_ORIGIN,
            "AI_ENGINE_PUBLIC_BASE_URL": "", "KEYCLOAK_MCP_AGENT_PRINCIPAL_ID": uuid.uuid4(),
            "KEYCLOAK_MCP_ACTOR_CLIENT_ID": "devlog-mcp-check", "KEYCLOAK_MCP_AGENT_PROJECTS": "devlog-ai",
            "REPOSITORY_OBSERVATION_ENABLED": "false", "RETRIEVAL_BACKFILL_ENABLED": "false",
            "RETRIEVAL_ADR_INDEXING_ENABLED": "false",
            **{name.upper().replace("-", "_") + "_IMAGE": image for name, image in images.items()},
        }
        self.put(".env", "".join(f"{name}={value}\n" for name, value in settings.items()))
        assets = self.work / "release"
        assets.mkdir()
        (assets / "release-manifest.json").write_bytes(raw)
        for name in ("standalone", "deploymentManager", "compatibilityReport"):
            shutil.copyfile(self.retained / f"{name}.artifact", assets / manifest["artifacts"][name]["asset"])
        deploy.install_release(self.root, assets, manifest, self.release, target)
        directory = self.root / "releases" / self.release
        for name in ("keycloak-secrets.sh", "postgres-init.sh"):
            (directory / name).chmod(0o644)
        compose, removed = PORTS.subn("", (directory / "compose.yaml").read_text())
        if removed != 1:
            fail("the release Compose file does not publish its ports as expected")
        (directory / "compose.yaml").write_text(compose)

        self.put(".active-release", self.release + "\n")
        distribution = {
            "channel": "DEVELOPMENT", "candidateManifestSha256": self.candidate,
            "operationsManifestSha256": digest, "installationScope": "PERMANENT_PERSONAL",
        }
        self.put(".active-development-target.json", canonical(
            {"schemaVersion": 1, "releaseManifestSha256": self.release, **distribution}))
        after = deploy.identity_from_manifest(manifest, raw)
        replaced = candidate["compatibility"]["predecessorManifestSha256"].removeprefix("sha256:")
        after["distribution"] = {
            **distribution, "payloadDigest": candidate["payload"]["digest"],
            "compatibilityEvidenceSha256": candidate["compatibility"]["evidenceSha256"].removeprefix("sha256:"),
            "sourceRevision": candidate["source"]["revision"], "predecessorManifestSha256": replaced,
            "verificationEvidenceSha256": sha((self.retained / "verification-evidence.json").read_bytes()),
        }
        before = {key: value for key, value in after.items() if key != "distribution"}
        record = maintenance.new_record(self.root, dict(before, manifestSha256=replaced), after)
        maintenance.write_record(self.root, dict(
            record, lastProvenStage="VERIFIED", backupSetId=str(uuid.uuid4()), migration="SUCCEEDED",
            outcome="SUCCEEDED"))
        self.put(".source-update-receipt.json", canonical({"synthetic": "succession check"}))

        versions = self.root / operations.VERSIONS_DIR
        versions.mkdir(mode=0o700)
        operations.extract_archive(predecessor, versions / digest)
        for name in operations.ENTRY_POINTS:
            operations._write_atomic(self.root / name, operations.shim_bytes(name), 0o755)
        operations.activate(self.root, digest)

    def start(self) -> int:
        """Start the application and return how many times a service had to start again.

        The volumes are created first: a released installation names their exact identities before Compose may run.
        """
        for name in runtime_identity.VOLUMES:
            run(["docker", "volume", "create", "--label", "com.docker.compose.project=" + self.project,
                 "--label", "com.docker.compose.volume=" + name, f"{self.project}_{name}"],
                timeout=60, what="a disposable volume could not be created")
        self.put(".compose-project", self.project + "\n")
        self.put(".fresh-cutover-target.json", canonical({
            "version": 1, "operationId": str(uuid.uuid4()), "installationId": self.installation,
            "project": self.project, "destinationSha256": runtime_identity.destination_digest(self.root),
            "releaseManifestSha256": self.release,
            "volumeIdentities": runtime_identity.volume_inventory(self.project)}))
        run([self.root / "compose.sh", "up", "-d", "--no-build"], cwd=self.root, env=self.environment, timeout=900,
            what="the application did not start")
        # Not `--wait`: it gives up on a service that its restart policy starts again, as on a real installation.
        deadline = time.monotonic() + 420
        while True:
            services = self.services()
            if (len(services) == len(maintenance.SERVICES)
                    and all(state["Health"]["Status"] == "healthy" for state in services.values())):
                return sum(state["restarts"] for state in services.values())
            if time.monotonic() > deadline:
                fail("the application did not become healthy:\n" + self.diagnose(services))
            time.sleep(3)

    def services(self) -> dict[str, dict]:
        """The state of each container of this project, by full name."""
        found = run(["docker", "ps", "-aq", "--no-trunc",
                     "--filter", "label=com.docker.compose.project=" + self.project],
                    timeout=60, what="the disposable services could not be listed").decode().split()
        rows = json.loads(run(["docker", "inspect", "--type", "container", *found], timeout=60,
                              what="the disposable services could not be inspected")) if found else []
        return {row["Name"].removeprefix("/"): dict(row["State"], restarts=row["RestartCount"]) for row in rows}

    @staticmethod
    def diagnose(services: dict[str, dict]) -> str:
        report = []
        for name, state in sorted(services.items()):
            report.append(f"{name}: {state['Status']}, {state['Health']['Status']}, exit code {state['ExitCode']}, "
                          f"{state['restarts']} restart(s), out of memory: {state['OOMKilled']}")
            if state["Health"]["Status"] != "healthy" or state["restarts"]:
                logs = subprocess.run(["docker", "logs", "--tail", "40", name], stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=False)
                report.append(logs.stdout.decode("utf-8", "replace")[-6000:])
        return "\n".join(report)

    def sql(self, statement: str) -> str:
        container = run(["docker", "ps", "-q", "--no-trunc",
                         "--filter", "label=com.docker.compose.project=" + self.project,
                         "--filter", "label=com.docker.compose.service=postgres"],
                        timeout=30, what="the disposable database was not found").decode().strip()
        return run(["docker", "exec", container, "psql", "-X", "-q", "-U", "devlog_bootstrap", "-d", "devlog_ai",
                    "-v", "ON_ERROR_STOP=1", "-Atc", statement],
                   timeout=60, what="the disposable database refused a statement").decode().strip()

    def establish(self, digest: str) -> None:
        """Insert the baseline and its consumed authorization that the predecessor would have established."""
        if self.sql("SELECT count(*) FROM flyway_schema_history WHERE version IN ('110', '111') AND success") != "2":
            fail("the application does not support a baseline (V110 and V111)")
        observation = '{"synthetic":"succession check"}'
        hexadecimal = {name: secrets.token_hex(32) for name in (
            "runtime_observation_sha256", "state_observation_sha256", "protection_sha256",
            "protection_evidence_sha256", "final_plan_sha256", "confirmation_sha256")}
        subject = str(uuid.uuid4())
        shared = {
            "operation_id": self.operation, "installation_id": self.installation, "issuer": fresh_cutover.ISSUER,
            "purpose": "ESTABLISH_PROSPECTIVE_BASELINE", "operations_manifest_sha256": digest,
            "candidate_manifest_sha256": self.candidate, "release_manifest_sha256": self.release,
            "configuration_schema_version": fresh_cutover.BASELINE_CONFIG_SCHEMA,
            "configuration_observation_sha256": sha(observation.encode()),
            "protection_reference": str(uuid.uuid4()), "authorization_id": str(uuid.uuid4()), **hexadecimal,
        }

        def insert(table, values, extra=""):
            columns, literals = ", ".join(values), ", ".join(f"'{value}'" for value in values.values())
            names, expressions = extra.split("|") if extra else ("", "")
            return f"INSERT INTO {table} ({columns}{names}) VALUES ({literals}{expressions});"

        self.sql("BEGIN;" + insert(
            "exceptional_installation_recovery_authorizations",
            dict(shared, human_subject=subject, capability_sha256=secrets.token_hex(32), state="CONSUMED"),
            ", issued_at, expires_at, consumed_at|, now(), now() + interval '5 minutes', now()",
        ) + insert("prospective_installation_baselines", dict(
            shared, establishing_human_subject=subject, baseline_id=self.baseline, installation_scope="PERSONAL",
            configuration_observation=observation, historical_limitations="[]")) + "COMMIT;")

    def manager(self, digest: str) -> Path:
        return self.root / operations.VERSIONS_DIR / digest / "deploy.py"

    def install(self, interpreter: Path, manager: str, archive: Path, what: str) -> dict:
        bundle = self.work / "unsigned.jsonl"
        bundle.write_text('{"unsigned":"succession check"}\n')
        output = run([interpreter, "-I", "-B", self.manager(manager), "install-operations", self.root, archive,
                      f"--bundle={bundle}"], cwd=self.root, env=self.environment, timeout=900, what=what)
        return json.loads(output)

    def receipts(self) -> list[dict]:
        return json.loads(self.sql(RECEIPTS))

    def read_back(self, digest: str) -> None:
        """The archive's own manager must be able to read the baseline through compose.sh and Core."""
        output = run([sys.executable, "-I", "-B", self.manager(digest), "fresh-cutover", "prospective-baseline",
                      "reconcile", "--root", self.root, "--operation-id", self.operation], cwd=self.root,
                     env=self.environment, timeout=300, what="the installed version could not read the baseline back")
        if not {f"baseline={self.baseline}", f"operation={self.operation}",
                f"installation={self.installation}"} <= set(output.decode().splitlines()):
            fail("the installed version read back a different baseline")

    def remove(self) -> None:
        """Remove exactly this project's containers, network and volumes, by their full names."""
        def names(*command):
            return run(["docker", *command, "--filter", "label=com.docker.compose.project=" + self.project],
                       timeout=60, what="disposable resources could not be listed").decode().split()
        for listing, removal in (
                (("ps", "-aq", "--no-trunc"), ("rm", "--force")),
                (("network", "ls", "-q", "--no-trunc"), ("network", "rm")),
                (("volume", "ls", "-q"), ("volume", "rm"))):
            found = names(*listing)
            if found:
                run(["docker", *removal, *found], timeout=180, what="disposable resources could not be removed")
            if names(*listing):
                fail("disposable resources remain after the check")


def verify_receipts(receipts: list[dict], expected: list[tuple[str, str, str]], installation: Installation) -> None:
    """The database must hold exactly the expected successions, in order: (predecessor, successor, archive digest)."""
    if len(receipts) != len(expected):
        fail(f"{len(receipts)} succession(s) recorded instead of {len(expected)}")
    application = {"fromCandidateManifestSha256": installation.candidate,
                   "fromReleaseManifestSha256": installation.release,
                   "toCandidateManifestSha256": installation.candidate,
                   "toReleaseManifestSha256": installation.release}
    for receipt, (predecessor, successor, archive) in zip(receipts, expected):
        content = json.loads(receipt["content"] or "{}")
        required = {
            "baseline": installation.baseline, "installation": installation.installation,
            "predecessor": predecessor, "successor": successor, "candidate": installation.candidate,
            "release": installation.release, "transition": sha((receipt["content"] or "").encode()),
            "application": receipt["transition"],
        }
        bound = {
            "installationId": installation.installation, "predecessorOperationsManifestSha256": predecessor,
            "successorOperationsManifestSha256": successor, "archiveSha256": archive,
            "candidateManifestSha256": installation.candidate, "releaseManifestSha256": installation.release,
            "applicationTransition": application,
        }
        different = sorted([name for name in required if receipt[name] != required[name]]
                           + [name for name in bound if content.get(name) != bound[name]])
        if different:
            fail("the recorded succession does not match the exact versions: " + ", ".join(different))


def verify_result(result: dict, successor: str) -> None:
    recorded = result.get("prospectiveBaselineSuccessor") or {}
    if (result.get("result"), result.get("operationsManifestSha256")) != ("INSTALLED", successor):
        fail("the version was not installed")
    if not str(recorded.get("coreReconciliation", "")).startswith(("Recorded baseline=", "Reconciled baseline=")):
        fail("the version was installed without recording its succession")


def interpreter(work: Path, archives: list[Path]) -> Path:
    """A private Python whose start-up hook skips the provenance of exactly these unsigned archives."""
    run([sys.executable, "-m", "venv", "--without-pip", work / "python"], timeout=60,
        what="the private Python could not be created")
    packages = next((work / "python" / "lib").glob("python3*/site-packages"))
    unsigned = sorted(sha(archive.read_bytes()) for archive in archives)
    # Not sitecustomize: Ubuntu's Python already provides one, which would hide this module.
    (packages / "succession_check_hook.py").write_text(f"UNSIGNED = {unsigned!r}\n" + HOOK)
    (packages / "succession-check.pth").write_text("import succession_check_hook\n")
    return work / "python" / "bin" / "python3"


def check(archive: Path, predecessor: Path, candidates: Path | None, work: Path) -> dict:
    started = time.monotonic()
    before, old, _ = read_archive(predecessor)
    tested, new, files = read_archive(archive)
    if [item["operationsManifestSha256"] for item in new["predecessors"] if item["kind"] == "operations"] != [before]:
        fail("the archive does not declare exactly the supplied predecessor")
    following = work / "next.tar.gz"
    after = next_archive(tested, new, files, following)
    targets = common_targets(old, new)
    if candidates is None:
        for candidate, _ in targets:
            development_candidate.acquire_candidate("sha256:" + candidate, work / "store")
        candidates = work / "store" / "development" / "candidates"
    installation = Installation(work, candidates, newest_target(targets, candidates))
    python = interpreter(work, [archive, following])
    try:
        installation.prepare(predecessor, before)
        restarts = installation.start()
        installation.establish(before)
        first = [(before, tested, sha(archive.read_bytes()))]
        verify_result(installation.install(python, before, archive, "the predecessor could not install the archive"),
                      tested)
        verify_receipts(installation.receipts(), first, installation)
        installation.read_back(tested)
        repeated = installation.install(python, tested, archive, "the archive could not be installed again")
        if repeated.get("result") != "ALREADY_SELECTED":
            fail("installing the same archive again is not idempotent")
        verify_receipts(installation.receipts(), first, installation)
        verify_result(installation.install(python, tested, following,
                                           "the archive could not install and record the next version"), after)
        verify_receipts(installation.receipts(),
                        [*first, (tested, after, sha(following.read_bytes()))], installation)
        if operations.selected_digest(installation.root) != after:
            fail("the next version is not selected")
    finally:
        installation.remove()
    return {
        "result": "PASSED", "archiveSha256": first[0][2], "operationsManifestSha256": tested,
        "operationsVersion": new["operationsVersion"], "predecessorOperationsManifestSha256": before,
        "candidateManifestSha256": installation.candidate, "releaseManifestSha256": installation.release,
        "checks": ["predecessorRecordedSuccession", "baselineReadBack", "repeatedInstallationUnchanged",
                   "archiveRecordedNextSuccession"],
        "synthetic": ["installation", "deploymentRecord", "baseline", "nextOperationsVersion"],
        "skipped": ["operationsArchiveProvenance", "baselineEstablishment"],
        "serviceRestartsAtStart": restarts,
        "seconds": round(time.monotonic() - started),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--predecessor-archive", required=True, type=Path)
    parser.add_argument("--candidates", type=Path)
    parser.add_argument("--summary", required=True, type=Path)
    args = parser.parse_args(argv)
    os.umask(0o022)
    work = Path(tempfile.mkdtemp(prefix="succession-check-")).resolve()
    try:
        summary = check(args.archive.resolve(), args.predecessor_archive.resolve(),
                        args.candidates.resolve() if args.candidates else None, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    args.summary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (operations.OperationsError, development_candidate.CandidateError, deploy.DeploymentBlocked) as error:
        sys.exit(f"Succession check refused: {error}")
