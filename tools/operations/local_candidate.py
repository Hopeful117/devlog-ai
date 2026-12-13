"""Build, replace and replay Operations locally against a disposable recovery fixture.

See the Operations local workflow in the Story 0297 handoff.
"""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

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


def init(workspace: Path, app_release: Path, predecessor_release: Path, image: str):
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
                "entrypoint": ["/bin/sh", "-c", "exec sleep 86400"],
                "environment": {"FIXTURE_INSTALLATION": "${DEVLOG_STANDALONE_INSTALLATION_ID:?required}",
                                "FIXTURE_SECRET": "${DEVLOG_DB_PASSWORD:?required}"},
                "healthcheck": {"test": ["CMD", "true"], "interval": "1s", "timeout": "1s", "retries": 3},
            }
            if name in volumes:
                services[name]["volumes"] = [f"{volumes[name]}:/fixture-state"]
        model = {"services": services, "volumes": {name: {} for name in volumes.values()},
                 "networks": {"default": {"internal": True}}}
        # Compose accepts JSON as a YAML document; use the existing exact
        # maintenance-profile transformation for the restart lines.
        config = json.dumps(model, indent=2).replace('"restart": "unless-stopped"',
                                                    'restart: unless-stopped')
        # Flow mapping syntax treats the replacement as a YAML key/value pair.
        write(release / "compose.yaml", config + "\n")
        write(release / "compose-maintenance.yaml", config.replace('restart: unless-stopped', 'restart: "no"') + "\n")
        write(root / "compose.yaml", config + "\n")
        create_env = dict(os.environ, DEVLOG_STANDALONE_INSTALLATION_ID=project, DEVLOG_DB_PASSWORD="fixture")
        subprocess.run(["docker", "compose", "--project-name", project, "-f", str(release / "compose.yaml"),
                        "create", "--pull", "never", "--no-build"],
                       env=create_env, stdout=subprocess.DEVNULL, check=True, timeout=60)
        fd = maintenance.acquire(root)
        os.close(fd)
    finally:
        shutil.rmtree(staged)
    return reset(root)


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
            [sys.executable, "-I", "-B", str(staged / "deploy.py"), "fresh-cutover", "diagnose-source-recovery",
             "--root", str(root), "--operation-id", args.operation_id, "--backup-output", str(args.backup_output),
             "--target-destination", str(args.target_destination),
             "--expected-release-manifest", args.expected_release_manifest],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=120, check=False,
        )
        if result.returncode:
            raise SystemExit(result.returncode)
        return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("init", "replace", "reset", "recover"):
        sub = commands.add_parser(action)
        sub.add_argument("workspace", type=Path)
        if action == "init":
            sub.add_argument("--application-release", required=True, type=Path)
            sub.add_argument("--predecessor-release", required=True, type=Path)
            sub.add_argument("--image", required=True)
    sub = commands.add_parser("diagnose", help="read-only candidate compatibility against a stopped source")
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
