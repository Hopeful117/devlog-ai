"""Build, replace and replay Operations locally against a disposable recovery fixture.

See the Operations local workflow in the Story 0297 handoff.
"""

import argparse
from contextlib import ExitStack, nullcontext
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from unittest.mock import patch

sys.dont_write_bytecode = True
import build_operations_bundle as builder
import prepublication_gate as gate
import fresh_cutover as cutover
import maintenance
import operations
import operations_candidate
import runtime_identity


def write(path: Path, content: str, mode=0o600):
    operations._write_atomic(path, content.encode(), mode)


def command(*args, cwd=None, capture=True):
    result = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL if capture else None,
                            capture_output=capture, timeout=360, check=False)
    if result.returncode:
        raise operations.OperationsError(f"{Path(args[0]).name} exited with status {result.returncode}")
    return result.stdout


def release_digest(root):
    return operations.read_regular(root / ".active-release").decode("ascii").strip()


def baseline(root):
    return operations.read_regular(root.parent / "predecessor").decode("ascii").strip()


def fixture_lock(root: Path):
    installation = operations.local_candidate_installation(root)
    fd = maintenance._acquire_lock(root, installation, 3.0)
    try:
        record = maintenance.read_fresh_cutover_record(root)
        if record is not None and not maintenance.is_recoverable_pre_boundary_failure(record):
            raise operations.OperationsError("local fixture is outside the recoverable pre-boundary state")
    except Exception:
        os.close(fd)
        raise
    return fd


def init(workspace: Path, app_release: Path, predecessor_release: Path, image: str, *, lifecycle=False):
    if workspace != workspace.resolve() or not workspace.name.startswith("rehearsal-"):
        raise operations.OperationsError("use a new canonical rehearsal-* workspace")
    app = app_release.name
    historical = cutover.sibling("historical_migration")
    provenance = historical.release_directory_provenance(app_release, app)
    # Pin a cached runtime image; the fixture overrides its entry point and
    # never runs application services or database migrations.
    image_id = command("docker", "image", "inspect", "--format", "{{.Id}}", image).decode().strip()
    if not image_id.startswith("sha256:") or not operations.HEX.fullmatch(image_id[7:]):
        raise operations.OperationsError("fixture image must resolve to one cached image")
    predecessor, _, staged = gate.supplied_predecessor(predecessor_release)
    try:
        workspace.mkdir(mode=0o700)
        root = workspace / "installation"
        root.mkdir(mode=0o700)
        project = "devlog-" + uuid.uuid4().hex[:16]
        write(root / ".project", project + "\n")
        write(root / operations.LOCAL_CANDIDATE_MARKER, json.dumps({
            "kind": operations.LOCAL_CANDIDATE_REPOSITORY, "productionAuthorization": False,
            "root": str(root), "installationId": project,
        }))
        write(workspace / "predecessor", predecessor + "\n")
        write(root / ".active-release", app + "\n")
        (root / operations.VERSIONS_DIR).mkdir(mode=0o700)
        shutil.copytree(staged, root / operations.VERSIONS_DIR / predecessor)
        operations.activate(root, predecessor)
        for name in operations.ENTRY_POINTS:
            operations._write_atomic(root / name, operations.shim_bytes(name), 0o755)
        release = root / "releases" / app
        release.mkdir(parents=True)
        for name in ("release-manifest.json", provenance["deploymentManagerAsset"]):
            shutil.copyfile(app_release / name, release / name)
        write(root / ".env", "")
        (root / "secrets").mkdir(mode=0o700)
        for name in ("postgres-bootstrap", "devlog-db", "keycloak-db", "keycloak-admin", "devlog-service-auth"):
            write(root / "secrets" / name, "a" * 64 + "\n")
        write(root / "secrets" / "devlog-credential-encryption", "A" * 43 + "=\n")
        volumes = dict(zip(("postgres", "keycloak", "ai-engine", "core"), runtime_identity.VOLUMES))
        services = {}
        for name in (*cutover.VALIDATION_SERVICES, "frontend"):
            services[name] = {
                "image": image_id, "restart": "unless-stopped",
                "entrypoint": ["/bin/sh", "-c", "trap 'exit 0' TERM; sleep 86400 & wait"],
                "environment": {"FIXTURE_INSTALLATION": "${DEVLOG_STANDALONE_INSTALLATION_ID:?required}",
                                "FIXTURE_SECRET": "${DEVLOG_DB_PASSWORD:?required}"},
                "healthcheck": {"test": ["CMD", "true"], "interval": "1s", "timeout": "1s", "retries": 3},
            }
            if name in volumes:
                services[name]["volumes"] = [f"{volumes[name]}:/fixture-state"]
        model = {"services": services, "volumes": {name: {} for name in volumes.values()},
                 "networks": {"default": {"internal": True}}}
        if lifecycle:
            configure_lifecycle_fixture(root, services, model)
        # Compose accepts JSON as a YAML document; use the existing exact
        # maintenance-profile transformation for the restart lines.
        config = json.dumps(model, indent=2).replace('"restart": "unless-stopped"',
                                                    'restart: unless-stopped')
        # Flow mapping syntax treats the replacement as a YAML key/value pair.
        write(release / "compose.yaml", config + "\n")
        write(release / "compose-maintenance.yaml", config.replace('restart: unless-stopped', 'restart: "no"') + "\n")
        write(root / "compose.yaml", config + "\n")
        create_env = dict(os.environ, DEVLOG_STANDALONE_INSTALLATION_ID=project, DEVLOG_DB_PASSWORD="fixture")
        subprocess.run(["docker", "compose", "--env-file", str(root / ".env"), "--project-name", project,
                        "-f", str(release / "compose.yaml"),
                        *(["up", "-d", "--wait", "--wait-timeout", "30"] if lifecycle else ["create"]),
                        "--pull", "never", "--no-build"],
                        env=create_env, stdout=subprocess.DEVNULL, check=True, timeout=60)
        fd = maintenance.acquire(root)
        os.close(fd)
    finally:
        shutil.rmtree(staged)
    if lifecycle:
        return {"sourceProject": project}
    return reset(root)


def configure_lifecycle_fixture(root, services, model):
    recovery = cutover.sibling("recovery")
    identity = root.parent / "fixture.agekey"
    command(str(recovery.persistent_executable("age-keygen")), "-o", str(identity))
    with recovery.secure_identity(identity) as (_, _, recipient):
        pass
    with ExitStack() as stack:
        addresses = [stack.enter_context(socket.socket()) for _ in range(2)]
        for address in addresses:
            address.bind(("127.0.0.1", 0))
        frontend, issuer = (address.getsockname()[1] for address in addresses)
    write(root.parent / "issuer-port", f"{issuer}\n")
    values = recovery.effective_release_values(root)
    values.update(INSTALL_ROOT=str(root), KEYCLOAK_ISSUER_URI=cutover.ISSUER,
                  KEYCLOAK_ISSUER_ORIGIN=cutover.ISSUER_ORIGIN, FRONTEND_PORT=str(frontend),
                  BACKUP_AGE_RECIPIENT=recipient)
    write(root / ".env", "".join(f"{key}={value}\n" for key, value in values.items()))
    (root / "keycloak").mkdir()
    write(root / "keycloak/devlog-realm.json", "{}\n")
    for script in ("postgres-init.sh", "keycloak-secrets.sh"):
        write(root / script, "#!/bin/sh\nexit 0\n", 0o755)
    services["postgres"]["volumes"] = ["postgres-data:/var/lib/postgresql/data"]
    services["core"]["environment"].update(
        DEVLOG_STANDALONE_INSTALLATION_ID="${DEVLOG_STANDALONE_INSTALLATION_ID}",
        KEYCLOAK_ISSUER_URI="${KEYCLOAK_ISSUER_URI}",
        DEVLOG_RECOVERY_SAFE_MODE="${DEVLOG_RECOVERY_SAFE_MODE:-false}",
        REPOSITORY_OBSERVATION_ENABLED="${REPOSITORY_OBSERVATION_ENABLED:-false}",
        RETRIEVAL_BACKFILL_ENABLED="${RETRIEVAL_BACKFILL_ENABLED:-false}",
        RETRIEVAL_ADR_INDEXING_ENABLED="${RETRIEVAL_ADR_INDEXING_ENABLED:-false}",
    )
    model["networks"]["default"]["internal"] = False


def reset(root: Path):
    project = operations.local_candidate_installation(root)
    historical = cutover.sibling("historical_migration")
    release = root / "releases" / release_digest(root)
    fd = fixture_lock(root)
    try:
        rows = historical._target_service_rows(project)
        identity = cutover.container_identity(rows)
        volumes = runtime_identity.volume_inventory(project)
        operations_candidate.verify_containers(root, release.name, rows, volumes, operations)
        selected = operations.classify(root)
        predecessor = baseline(root)
        if selected.digest != predecessor and selected.manifest["source"]["repository"] != operations.LOCAL_CANDIDATE_REPOSITORY:
            raise operations.OperationsError("fixture has an unexpected official Operations selection")
        cutover.verify_no_storage_users(historical, rows, original_services_allowed=True)
        ids = [row["Id"] for row in rows]
        command("docker", "update", "--restart", "no", *ids)
        running = [row["Id"] for row in rows if row["State"]["Running"]]
        if running:
            command("docker", "stop", "--time", "1", *running)
        original = cutover.read_journal(root)
        recovery = cutover.read_source_recovery_journal(root)
        if recovery is not None:
            if original is None or recovery["operationId"] != original["operationId"]:
                raise operations.OperationsError("fixture recovery journal belongs to another operation")
            (root / cutover.SOURCE_RECOVERY_JOURNAL_NAME).unlink()
        if original is not None:
            (root / cutover.JOURNAL_NAME).unlink()
        recovery_module = cutover.sibling("recovery")
        prior_files = recovery_module.installation_files(root, root / "recovery-reports")
        files = {name: recovery_module.digest_file(path)[1] for name, path in prior_files}
        if selected.digest != predecessor:
            files = cutover.previous_operations_files(files, selected.digest, predecessor, operations)
        configuration = cutover.digest(list(files.items()))
        operation = str(uuid.uuid4())
        record = cutover.start(root, {
            "operatorAuthorizationSha256": "a" * 64, "targetInstallationId": project,
            "sourceVolumeIdentity": volumes["postgres-data"], "sourceContainersSha256": identity,
            "sourceConfigurationSha256": configuration,
            "targetDestinationSha256": cutover.destination_digest(root.parent / "destination"),
        }, operation_id=operation)
        for stage, evidence in (
            ("PREFLIGHT_PASSED", {"preflight": "PASS", "historicalOperationsResolved": True}),
            ("MAINTENANCE_LOCKED", {"maintenanceLock": "HELD", "lockOwnerPid": os.getpid()}),
            ("SOURCE_FENCED", {"sourceWritersFenced": True, "writersRunning": [],
                               "sourceStoppedAt": int(time.time()), "sourceVolumeIdentity": volumes["postgres-data"],
                               "sourceFenceSha256": cutover.observe_fence(historical, record["binding"])}),
        ):
            record = cutover.advance(root, record, stage, dict(evidence, operationId=operation))
        cutover.terminate(root, record, "FAILED_PRE_BOUNDARY")
        return {"operationId": operation, "containersReused": len(rows), "volumesReused": len(volumes)}
    finally:
        os.close(fd)


def build(output, predecessor, app):
    head = command("git", "-C", str(builder.STANDALONE.parent.parent), "rev-parse", "HEAD").decode().strip()
    return builder.build(argparse.Namespace(
        local_candidate=True, source_sha=head, workflow_sha=head, workflow_path="local-working-tree",
        version="ops-1", legacy_release=[], operations_predecessor=[predecessor],
        application_target=[app], output=output,
    ))


def replace(root: Path):
    operations.local_candidate_installation(root)
    predecessor = baseline(root)
    app = release_digest(root)
    with tempfile.TemporaryDirectory(dir=root.parent, prefix="candidate-") as directory:
        started = time.monotonic()
        result = build(directory, predecessor, app)
        build_seconds = time.monotonic() - started
        started = time.monotonic()
        staged = Path(directory) / "staged"
        raw = operations.extract_archive(Path(result["archive"]), staged)
        fd = fixture_lock(root)
        try:
            current = operations.classify(root)
            if current.digest == result["operationsManifestSha256"]:
                return {"result": "ALREADY_SELECTED", "operationsManifestSha256": current.digest,
                        "buildSeconds": round(build_seconds, 3),
                        "replacementSeconds": round(time.monotonic() - started, 3)}
            previous = root / operations.VERSIONS_DIR / current.digest
            retained = Path(directory) / "previous"
            if current.digest != predecessor:
                if current.manifest["source"]["repository"] != operations.LOCAL_CANDIDATE_REPOSITORY:
                    raise operations.OperationsError("cannot replace an official Operations selection")
                operations.activate(root, predecessor)
                previous.rename(retained)
            try:
                installed = operations.install(root, staged, raw, operations.read_manifest_bytes(raw))
            except Exception:
                if retained.exists():
                    if previous.exists():
                        operations.verify_directory(previous, current.digest)
                    else:
                        retained.rename(previous)
                    operations.activate(root, current.digest)
                raise
        finally:
            os.close(fd)
    return {**installed, "buildSeconds": round(build_seconds, 3),
            "replacementSeconds": round(time.monotonic() - started, 3)}


def recover(root: Path):
    project = operations.local_candidate_installation(root)
    selected = operations.classify(root)
    current = cutover.read_journal(root)
    if selected.manifest["source"]["repository"] != operations.LOCAL_CANDIDATE_REPOSITORY or current is None:
        raise operations.OperationsError("replace the candidate and reset the fixture before recovering")
    manager = root / operations.VERSIONS_DIR / selected.digest / "deploy.py"
    command(sys.executable, "-I", "-B", str(manager), "fresh-cutover", "recover-source",
            "--root", str(root), "--operation-id", current["operationId"],
            "--backup-output", str(root.parent / "backup.age"), "--target-destination", str(root.parent / "destination"),
            "--expected-release-manifest", release_digest(root), "--source-volume-identities",
            json.dumps(runtime_identity.volume_inventory(project)), "--confirm-source-recovery", capture=False)
    return {"lastStage": cutover.read_source_recovery_journal(root)["events"][-1]["stage"]}


def diagnose(args):
    root = maintenance.canonical_root(args.root)
    scratch = Path(tempfile.gettempdir()).resolve()
    if scratch.is_relative_to(root):
        raise operations.OperationsError("diagnostic scratch space must be outside the installation")
    with tempfile.TemporaryDirectory(dir=scratch, prefix="devlog-readonly-candidate-") as directory:
        candidate = build(directory, operations.selected_digest(root), args.expected_release_manifest)
        staged = Path(directory) / "staged"
        operations.extract_archive(Path(candidate["archive"]), staged)
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(staged / "deploy.py"), "fresh-cutover",
             "diagnose-pre-fence" if args.pre_fence else "diagnose-source-recovery",
             "--root", str(root), "--operation-id", args.operation_id, "--backup-output", str(args.backup_output),
             "--target-destination", str(args.target_destination),
             "--expected-release-manifest", args.expected_release_manifest],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=120, check=False,
        )
        if result.returncode:
            raise SystemExit(result.returncode)
        return json.loads(result.stdout)


def fixture_phase(manager, workspace, args):
    """Run the staged entry point with only database and browser probes substituted."""
    root = workspace / "installation"
    project = operations.local_candidate_installation(root)
    if manager.parent != root / operations.VERSIONS_DIR / operations.selected_digest(root):
        raise operations.OperationsError("lifecycle fixture requires its selected candidate")
    destination = workspace / "destination"
    release = release_digest(root)
    historical = cutover.sibling("historical_migration")
    operations_candidate.verify_containers(
        root, release, historical._target_service_rows(project), runtime_identity.volume_inventory(project), operations)
    # Load the actual candidate, not modules from the checkout.
    import importlib.util
    spec = importlib.util.spec_from_file_location("fixture_cutover", manager.parent / "fresh_cutover.py")
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)
    recovery = fresh.sibling("recovery")
    historical = fresh.sibling("historical_migration")
    identity = fresh.sibling("installation_identity")
    sys.modules[historical.__name__] = historical
    phase = args[0]
    allowed_paths = (
        {"--root": root, "--backup-output": workspace / "backup.age",
         "--target-destination": destination, "--recovery-identity": workspace / "fixture.agekey"}
        if phase == "run" else {"--target": destination, "--fresh-backup": workspace / "backup.age"}
    )
    if any(Path(args[args.index(option) + 1]).resolve() != path for option, path in allowed_paths.items()):
        raise operations.OperationsError("fixture cannot operate outside its rehearsal paths")
    if phase in {"authorize-cutover", "release-target"}:
        binding = runtime_identity.read_binding(destination)
        if (binding is None or binding.get("source") != str(root)
                or binding.get("operationId") != args[args.index("--operation-id") + 1]):
            raise operations.OperationsError("fixture destination does not belong to this rehearsal operation")
    sys.argv = [str(manager), *args]
    issuer_port = int((workspace / "issuer-port").read_text())

    def database_reconstruction(target, target_project, manifest):
        if target != destination or not target_project.startswith("dlrestore-"):
            raise operations.OperationsError("fixture reconstruction is outside the rehearsal")
        # The real restore created and populated this temporary source volume.
        command("docker", "volume", "rm", f"{target_project}_{recovery.FRESH_SOURCE_VOLUME}")
        reports = target / "recovery-reports"
        reports.mkdir(mode=0o700, exist_ok=True)
        write(reports / "fresh-cluster-reconstruction.json", json.dumps({
            "method": "LOCAL_FIXTURE", "backupSetId": manifest["backupSetId"],
            "isolatedComposeProject": target_project, "catalogFingerprintIdentical": True,
            "rowCountsIdentical": True, "bootstrapRoleRecreatedAsApplicationRole": False,
            "roleModel": "LEAST_PRIVILEGED", "functionalChecks": {"applicationRoleDeniedKeycloakDatabase": True},
        }))

    modules = {"recovery": recovery, "historical_migration": historical, "installation_identity": identity}
    original_sibling = fresh.sibling
    original_print = print
    challenge = []

    def capture_challenge(*values, **kwargs):
        for value in values:
            if isinstance(value, str) and "\nType exactly:\nPREPARE FRESH CLUSTER " in value:
                challenge.append(value.splitlines()[-1])
        original_print(*values, **kwargs)

    run_process = subprocess.run

    def observe_fixture_compose(argv, *values, **kwargs):
        if argv[0] != str(destination / "compose.sh"):
            return run_process(argv, *values, **kwargs)
        if kwargs.get("stderr") == subprocess.DEVNULL:
            kwargs["stderr"] = subprocess.PIPE
        result = run_process(argv, *values, **kwargs)
        if result.returncode:
            output = (result.stdout or b"") + (result.stderr or b"")
            write(workspace / "fixture-compose-failure.log", output.decode(errors="replace"))
        return result

    with ExitStack() as stack:
        def substitute(module, **values):
            for name, value in values.items():
                stack.enter_context(patch.object(module, name, value))

        substitute(fresh, sibling=lambda name: modules[name] if name in modules else original_sibling(name),
                   ISSUER_PORT=issuer_port)
        substitute(subprocess, run=observe_fixture_compose)
        if phase in {"authorize-cutover", "release-target"}:
            substitute(historical, _fresh_cutover_module=lambda: fresh, OPERATIONAL_ISSUER_PORT=issuer_port,
                       TOOLING_IDENTITY_PROVIDER=lambda *unused: None, _operational_host_bindings=lambda _: set())
            return historical.main()
        if phase != "run" or Path(args[args.index("--root") + 1]) != root:
            raise operations.OperationsError("invalid candidate fixture entry point")
        substitute(recovery, validate_postgres_volume=lambda *_: None, validate_ai_volume=lambda *_: None,
                   reconstruct_fresh_cluster=database_reconstruction,
                   verify_restored_installation_identity=lambda *_: "PRESENT_EXACT",
                   verify_restored_role_model=lambda *_: "LEAST_PRIVILEGED",
                   recovery_credential_check=lambda *_: (True, 1))
        substitute(identity, plan=lambda *_: {"action": "NOOP"})
        substitute(historical, target_image_flyway_migrations=lambda *_: {"108": 108},
                   flyway_history_from_target=lambda *_: [
                       {"type": "SQL", "version": "108", "checksum": 108, "success": True}],
                   postgres_logical_inventory=lambda *_: {"tables": {"public.projects": {"rows": 1}}},
                   _psql=lambda *values: ["true"] if values[-1] == fresh.RESERVATION_SQL else ["1|1"])
        substitute(fresh, keycloak_login_relay=lambda *_: nullcontext(),
                   verify_browser_access=lambda *_: fresh.digest("fixture-browser-result"),
                   VALIDATION_OVERRIDE=fresh.VALIDATION_OVERRIDE.replace(
                       "bash -c 'echo > /dev/tcp/127.0.0.1/18084'", "true"))
        if not (root / fresh.JOURNAL_NAME).exists():
            def refuse_fence(*unused, **kwargs):
                raise fresh.CutoverBlocked("fixture deliberately refused source fencing")
            substitute(fresh, verify_no_storage_users=refuse_fence)
        stack.enter_context(patch("builtins.print", capture_challenge))
        stack.enter_context(patch("builtins.input", lambda _: challenge[-1]))
        stack.enter_context(patch.object(sys.stdin, "isatty", return_value=True))
        return fresh.main(args)


def lifecycle(args):
    workspace = args.workspace.absolute()
    init(workspace, args.application_release, args.predecessor_release, args.image, lifecycle=True)
    root = workspace / "installation"
    replace(root)
    manager = root / operations.VERSIONS_DIR / operations.selected_digest(root)
    backup = workspace / "backup.age"
    destination = workspace / "destination"
    failed, operation = str(uuid.uuid4()), str(uuid.uuid4())
    paths = ["--root", str(root), "--backup-output", str(backup), "--target-destination", str(destination)]
    inputs = [*paths, "--recovery-identity", str(workspace / "fixture.agekey")]
    bootstrap = ("import sys; sys.path.insert(0,sys.argv.pop(1)); import local_candidate; "
                 "from pathlib import Path; raise SystemExit(local_candidate.fixture_phase("
                 "Path(sys.argv[1]), Path(sys.argv.pop(2)), sys.argv[2:]))")

    def fixture(entry, *values, expect_failure=False):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c", bootstrap, str(Path(__file__).parent),
             str(manager / entry), str(workspace), *values],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=360, check=False,
        )
        if bool(result.returncode) != expect_failure:
            message = result.stderr.decode(errors="replace").strip().splitlines()
            raise operations.OperationsError(f"fixture {values[0]} returned {result.returncode}: {message[-1:]}")
        return result.stdout.decode()

    fixture("fresh_cutover.py", "run", *inputs, "--operation-id", failed, "--confirm-production-run",
            expect_failure=True)
    failure = (root / cutover.JOURNAL_NAME).read_bytes()
    if json.loads(failure).get("failure") != {
            "check": "SOURCE_FENCED", "detail": "fixture deliberately refused source fencing"}:
        raise operations.OperationsError("fixture did not preserve the failing check before fencing")
    reconciled = json.loads(command(
        sys.executable, "-I", "-B", str(manager / "deploy.py"), "fresh-cutover", "reconcile-pre-fence", *paths,
        "--operation-id", failed, "--expected-release-manifest", release_digest(root),
        "--confirm-pre-fence-reconciliation",
    ))
    if reconciled["result"] != "RECONCILED_PRE_FENCE" or (root / cutover.JOURNAL_NAME).read_bytes() != failure:
        raise operations.OperationsError("fixture did not reconcile without rewriting its failed journal")
    fixture("fresh_cutover.py", "run", *inputs, "--operation-id", operation, "--confirm-production-run")
    record = cutover.read_journal(root)
    if (cutover.reconcile(root)["state"] != "READY_FOR_SEPARATE_CUTOVER"
            or cutover.reconcile(root)["boundaryCrossed"]
            or (root / cutover.HISTORY_DIRECTORY / f"{failed}.json").read_bytes() != failure
            or record["binding"]["sourceConfigurationSha256"] != reconciled["nextPreparationConfigurationSha256"]):
        raise operations.OperationsError("prepared fixture does not match the reconciled authorization and archive")
    refused = subprocess.run([str(destination / "compose.sh"), "exec", "-T", "core", "true"],
                             capture_output=True, check=False, timeout=30)
    if not refused.returncode or b"fresh destination is closed" not in refused.stderr:
        raise operations.OperationsError("fixture destination was not guarded before cutover authorization")
    validated = record["stages"][-1]["evidence"]
    handoff = (f"operation={operation} target={record['binding']['targetProject']} "
               f"backup={record['binding']['backupSetId']} handoff={cutover.digest([record['binding'], validated])}")
    historical = cutover.sibling("historical_migration")
    for phase, prefix in (("authorize-cutover", historical.CUTOVER_PREFIX), ("release-target", historical.RELEASE_PREFIX)):
        fixture("historical_migration.py", phase, "--target", str(destination), "--operation-id", operation,
                "--fresh-backup", str(backup), "--confirm", f"{prefix} {handoff}")
        expected = "CUTOVER_AUTHORIZED" if phase == "authorize-cutover" else "SUCCEEDED"
        if cutover.reconcile(root)["state"] != expected:
            raise operations.OperationsError(f"fixture did not reach {expected}")
    receipt = runtime_identity.released_binding(destination, record["binding"]["installationId"], verify_volumes=True)
    final = cutover.read_journal(root)
    return {
        "result": final["outcome"], "failedOperationId": failed, "operationId": operation,
        "archivePreserved": True, "fixtureTargetProject": receipt["project"], "databaseAndBrowserEvidence": "FIXTURE",
        "stages": [stage["stage"] for stage in final["stages"]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("init", "replace", "reset", "recover", "lifecycle"):
        sub = commands.add_parser(action)
        sub.add_argument("workspace", type=Path)
        if action in {"init", "lifecycle"}:
            sub.add_argument("--application-release", required=True, type=Path)
            sub.add_argument("--predecessor-release", required=True, type=Path)
            sub.add_argument("--image", required=True)
    sub = commands.add_parser("diagnose", help="read-only candidate compatibility against the source")
    sub.add_argument("--pre-fence", action="store_true", help="diagnose a failure before source fencing")
    sub.add_argument("--root", required=True, type=Path)
    sub.add_argument("--operation-id", required=True)
    sub.add_argument("--expected-release-manifest", required=True)
    sub.add_argument("--backup-output", required=True, type=Path)
    sub.add_argument("--target-destination", required=True, type=Path)
    args = parser.parse_args()
    started = time.monotonic()
    try:
        if args.action == "init":
            result = init(args.workspace.absolute(), args.application_release, args.predecessor_release, args.image)
        elif args.action == "diagnose":
            result = diagnose(args)
        elif args.action == "lifecycle":
            result = lifecycle(args)
        else:
            result = {"replace": replace, "reset": reset, "recover": recover}[args.action](
                args.workspace.absolute() / "installation",
            )
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, maintenance.MaintenanceError) as error:
        sys.exit(f"Local Operations refused: {error}")
    print(json.dumps({**result, "kind": operations.LOCAL_CANDIDATE_REPOSITORY,
                      "productionAuthorization": False, "elapsedSeconds": round(time.monotonic() - started, 3)},
                     sort_keys=True))


if __name__ == "__main__":
    main()
