"""Prepublication acceptance gate for an operations archive (ADR-090 D20).

Runs before attestation and publication, on the exact archive that would be published. It refuses to let
the release be published unless the intended predecessor transition is possible with the real installer.

Checks, in order:
  1. Every declared operations predecessor is supplied as an official release directory; its archive
     digest and manifest digest match the supported list, and each is listed exactly (no wildcard).
     The one separately pinned authenticated bootstrap predecessor is verified by its offline bundle
     and is exercised with its own archived installer; it is not added to the supported list.
  2. The built archive extracts through the installer's own verification (its manifest, inventory and
     file digests), names the requested version and declares exactly the supplied predecessors.
  3. The application target set is exactly the requested set (application release selection is unchanged).
  4. In a disposable installation whose selected version is the authenticated official predecessor, that
     predecessor's own Operations parser and installation implementation accept and install the exact incoming
     archive; refuse a wrong predecessor and malformed target; preserve the exact application selector; and the
     selected incoming manager accepts only its exact channel-specific target identities.
  5. The current installer implementation additionally refuses an undeclared predecessor; selects the
     candidate; leaves the predecessor directory byte-identical; runs the installed manager entry points
     (without -B), re-verifies its strict inventory, treats repeated activation as already selected, and
     preserves the application release marker.
  6. Through the documented bootstrap activation path, selects the candidate from a disposable
     FAILED_PRE_BOUNDARY/SOURCE_FENCED incident fixture while the application stack is stopped, leaves its
     terminal journal and application selector unchanged, and performs no source-container command.

Any failure exits non-zero and nothing is published. The gate never touches a real installation.

Usage:
  python3 tools/operations/prepublication_gate.py --archive ARCHIVE --version ops-N \\
      --application-target SHA [--application-target SHA ...] \\
      (--predecessor-release DIR [--predecessor-release DIR ...] |
       --authenticated-bootstrap-predecessor DIR) --summary FILE
"""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "standalone"))
sys.path.insert(0, str(HERE))
import operations  # noqa: E402
import operations_predecessors  # noqa: E402
import authenticated_bootstrap_predecessors  # noqa: E402
import fresh_cutover  # noqa: E402
import runtime_identity  # noqa: E402

APPLICATION_MARKER = ".active-release"
PROJECT_MARKER = ".project"
OPERATIONS_REPOSITORY = "Hopeful117/devlog-ai"
OPERATIONS_WORKFLOW = ".github/workflows/operations-release.yml"
OPERATIONS_PREDICATE = "https://github.com/Hopeful117/devlog-ai/attestations/operations-release/v1"
# Python entry points of the installed version that operators run directly.
POST_ACTIVATION_ENTRY_POINTS = ("deploy.py", "recovery.py", "maintenance.py")
CUTOVER_ENTRY_POINTS = ("fresh_cutover.py", "historical_migration.py")
INCIDENT_APPLICATION_MANIFEST = "2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d"
INCIDENT_SERVICES = ("ai-engine", "core", "frontend", "keycloak", "postgres")


class GateFailure(SystemExit):
    pass


def fail(message: str) -> None:
    raise GateFailure(f"Prepublication gate refused: {message}")


def predecessor_install(predecessor_staged: Path, root: Path, staged: Path,
                        manifest_bytes: bytes, manifest: dict) -> dict:
    """Run the exact predecessor's archived Operations implementation for a refusal check."""
    spec = importlib.util.spec_from_file_location(
        "authenticated_operations_predecessor", predecessor_staged / "operations.py",
    )
    if spec is None or spec.loader is None:
        fail("authenticated predecessor installer is unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
        try:
            return module.install(root, staged, manifest_bytes, manifest)
        except module.OperationsError as error:
            raise operations.OperationsError(str(error)) from error
    finally:
        sys.modules.pop(spec.name, None)


def predecessor_manager_install(predecessor_staged: Path, root: Path, archive: Path) -> dict:
    """Exercise the archived manager's install-operations path with candidate-only attestation bypass."""
    # The archived manager resolves its archive argument against its own working directory, which is the
    # installation root. Make the path absolute here, without following symlinks, so the manager's own
    # symlink and file checks still see the gate's archive.
    archive = Path(os.path.abspath(archive))
    runner_dir = root.parent / "authenticated-bootstrap-manager"
    runner_dir.mkdir()
    runner = runner_dir / "deploy.py"
    runner.write_text(r"""
import json
import sys
sys.path.insert(0, sys.argv[1])
import deploy
result = deploy.install_operations(
    sys.argv[2], sys.argv[3], verify_provenance=lambda *_: None,
)
print(json.dumps(result, sort_keys=True))
""")
    runner.chmod(0o700)
    environment = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        completed = subprocess.run(
            [sys.executable, "-I", "-B", str(runner),
             str(predecessor_staged), str(root), str(archive)],
            cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            env=environment, timeout=180, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        fail("authenticated predecessor manager could not be exercised")
    if completed.returncode:
        fail("authenticated predecessor manager refused the declared successor: "
             + completed.stderr[-1000:])
    try:
        result = json.loads(completed.stdout)
    except ValueError:
        fail("authenticated predecessor manager returned malformed transition evidence")
    return result


def prove_failed_cutover_activation(*, scratch: Path, predecessor_staged: Path,
                                    predecessor_digest: str,
                                    archive: Path, candidate_digest: str) -> dict:
    """Run the staged manager through supported activation against an offline incident fixture."""
    root = scratch / "failed-cutover-installation"
    root.mkdir()
    installation = "devlog-0123456789abcdef"
    project = "dlrestore-0123456789abcdef"
    (root / PROJECT_MARKER).write_text(installation + "\n")
    (root / APPLICATION_MARKER).write_text(INCIDENT_APPLICATION_MANIFEST + "\n")
    (root / "operations").mkdir()
    shutil.copytree(predecessor_staged, root / "operations" / predecessor_digest)
    for name in operations.ENTRY_POINTS:
        operations._write_atomic(root / name, operations.shim_bytes(name), 0o755)
    operations.activate(root, predecessor_digest)

    # Model the production incident precisely: rc.23/V108, every source service
    # stopped with restart disabled, and only the terminal pre-boundary journal.
    incident_state = {
        "applicationManifestSha256": INCIDENT_APPLICATION_MANIFEST,
        "flywayVersion": 108,
        "services": {name: {"status": "exited", "restartPolicy": "no"}
                     for name in INCIDENT_SERVICES},
    }
    (root / ".incident-state.json").write_text(json.dumps(incident_state, sort_keys=True))

    runtime_identity_file = root / runtime_identity.PROJECT_FILE
    runtime_identity_file.write_text(project + "\n")
    runtime_identity_file.chmod(0o600)
    volume_rows = []
    volume_identities = {}
    for logical in runtime_identity.VOLUMES:
        name = f"{project}_{logical}"
        created = "2026-12-13T00:00:00Z"
        mountpoint = f"/fixture/docker/volumes/{name}/_data"
        volume_rows.append({
            "Name": name,
            "Driver": "local",
            "CreatedAt": created,
            "Mountpoint": mountpoint,
            "Labels": {"com.docker.compose.project": project,
                       "com.docker.compose.volume": logical},
        })
        volume_identities[logical] = hashlib.sha256(
            f"{name}|{created}|{mountpoint}".encode(),
        ).hexdigest()
    receipt = {
        "version": 1,
        "operationId": "12345678-1234-1234-1234-123456789abc",
        "installationId": installation,
        "project": project,
        "destinationSha256": runtime_identity.destination_digest(root),
        "releaseManifestSha256": INCIDENT_APPLICATION_MANIFEST,
        "volumeIdentities": volume_identities,
    }
    receipt_file = root / runtime_identity.RECEIPT_FILE
    receipt_file.write_text(json.dumps(receipt, sort_keys=True) + "\n")
    receipt_file.chmod(0o600)

    operation_id = "22345678-1234-1234-1234-123456789abc"
    failed = fresh_cutover.start(root, {
        "operatorAuthorizationSha256": "a" * 64,
        "targetInstallationId": installation,
        "sourceVolumeIdentity": "b" * 64,
        "sourceContainersSha256": "c" * 64,
        "sourceConfigurationSha256": "d" * 64,
        "targetDestinationSha256": "e" * 64,
    }, operation_id=operation_id)
    for stage, evidence in (
        ("PREFLIGHT_PASSED", {"preflight": "PASS", "historicalOperationsResolved": True}),
        ("MAINTENANCE_LOCKED", {"maintenanceLock": "HELD", "lockOwnerPid": os.getpid()}),
        ("SOURCE_FENCED", {"sourceWritersFenced": True, "writersRunning": [],
                           "sourceStoppedAt": 1797129624, "sourceVolumeIdentity": "b" * 64,
                           "sourceFenceSha256": "f" * 64}),
    ):
        failed = fresh_cutover.advance(
            root, failed, stage, dict(evidence, operationId=operation_id),
        )
    fresh_cutover.terminate(root, failed, "FAILED_PRE_BOUNDARY")
    original_journal = (root / fresh_cutover.JOURNAL_NAME).read_bytes()

    fixture_bin = scratch / "incident-bin"
    fixture_bin.mkdir()
    volumes_file = scratch / "incident-volumes.json"
    volumes_file.write_text(json.dumps(volume_rows))
    docker_log = scratch / "incident-docker.log"
    docker = fixture_bin / "docker"
    docker.write_text(
        "#!/bin/sh\n"
        f"printf '%s\\n' \"$*\" >> {str(docker_log)!r}\n"
        "if [ \"$1\" = volume ] && [ \"$2\" = inspect ]; then\n"
        f"  cat {str(volumes_file)!r}\n"
        "  exit 0\n"
        "fi\n"
        "echo 'service inspection or startup is forbidden in this activation fixture' >&2\n"
        "exit 91\n",
    )
    docker.chmod(0o700)
    gh = fixture_bin / "gh"
    gh.write_text("#!/bin/sh\ncat \"$INCIDENT_GH_OUTPUT\"\n")
    gh.chmod(0o700)
    with tarfile.open(archive, "r:gz") as candidate_tar:
        candidate_manifest_raw = candidate_tar.extractfile(operations.MANIFEST_NAME).read()
    candidate_manifest = operations.read_manifest_bytes(candidate_manifest_raw)
    version = candidate_manifest["operationsVersion"]
    release_dir = scratch / f"{version}-release"
    release_dir.mkdir()
    release_archive = release_dir / f"devlog-operations-{version}.tar.gz"
    shutil.copyfile(archive, release_archive)
    bundle = release_dir / f"devlog-operations-{version}.sigstore.jsonl"
    bundle.write_text("{}\n")
    release_record = {
        "archiveSha256": sha(release_archive.read_bytes()),
        "controlSetSha256": candidate_manifest["controlSetSha256"],
        "operationsManifestSha256": candidate_digest,
        "operationsVersion": candidate_manifest["operationsVersion"],
        "source": {"repository": candidate_manifest["source"]["repository"],
                   "sha": candidate_manifest["source"]["sha"]},
        "workflow": candidate_manifest["source"]["workflow"],
    }
    (release_dir / "operations-release.json").write_text(
        json.dumps(release_record, sort_keys=True) + "\n",
    )
    verification = scratch / "incident-verification.json"
    verification.write_text(json.dumps([{
        "verificationResult": {"statement": {
            "predicateType": "https://github.com/Hopeful117/devlog-ai/attestations/operations-release/v1",
            "predicate": release_record,
            "subject": [{"digest": {"sha256": release_record["archiveSha256"]}}],
        }},
    }]))
    environment = dict(os.environ, PATH=f"{fixture_bin}:{os.environ.get('PATH', '')}")
    environment["INCIDENT_GH_OUTPUT"] = str(verification)
    completed = subprocess.run(
        ["bash", str(HERE.parent / "standalone" / "bootstrap.sh"),
         "activate-operations", str(root), str(release_dir), version],
        cwd=scratch, stdin=subprocess.DEVNULL, capture_output=True, env=environment,
        timeout=120, check=False,
    )
    if completed.returncode:
        fail("staged Operations manager could not activate from FAILED_PRE_BOUNDARY: "
             + completed.stderr.decode(errors="replace")[-1000:])
    selected = operations.classify(root)
    if (selected.state, selected.digest) != ("SELECTED", candidate_digest):
        fail("incident activation did not select the candidate Operations version")
    if (root / APPLICATION_MARKER).read_text().strip() != INCIDENT_APPLICATION_MANIFEST:
        fail("incident activation changed the selected application release")
    if (root / fresh_cutover.JOURNAL_NAME).read_bytes() != original_journal:
        fail("incident activation changed the terminal cutover journal")
    calls = docker_log.read_text().splitlines()
    if not calls or any(not call.startswith("volume inspect ") for call in calls):
        fail("incident activation inspected or started source containers")
    return {
        "failedPreBoundaryActivation": True,
        "sourceServicesStopped": len(incident_state["services"]),
        "sourceRestartPoliciesNo": all(
            row["restartPolicy"] == "no" for row in incident_state["services"].values()
        ),
        "applicationSelectionUnchanged": True,
        "terminalJournalUnchanged": True,
        "sourceContainerCommandsIssued": 0,
        "releasedVolumeIdentityVerified": True,
    }


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def supplied_predecessor(directory: Path) -> tuple[str, str, Path]:
    """(manifest digest, operations version, staged dir) of one official predecessor release directory."""
    listed = {item["operationsVersion"]: item for item in operations_predecessors.load()}
    archives = sorted(directory.glob("devlog-operations-ops-*.tar.gz"))
    if len(archives) != 1:
        fail(f"predecessor directory must hold exactly one archive: {directory}")
    archive = archives[0]
    version = archive.name[len("devlog-operations-"):-len(".tar.gz")]
    if version not in listed:
        fail(f"predecessor {version} is not on the supported list")
    if archive.is_symlink() or not archive.is_file():
        fail(f"predecessor archive for {version} is not a safe regular file")
    if sha(archive.read_bytes()) != listed[version]["archiveSha256"]:
        fail(f"predecessor archive digest for {version} does not match the supported list")
    staged = Path(tempfile.mkdtemp(prefix="gate-predecessor-"))
    raw = operations.extract_archive(archive, staged)
    digest = sha(raw)
    if digest != listed[version]["manifestSha256"]:
        fail(f"predecessor manifest digest for {version} does not match the supported list")
    bundle = directory / f"devlog-operations-{version}.sigstore.jsonl"
    record_path = directory / "operations-release.json"
    if bundle.is_symlink() or not bundle.is_file() or record_path.is_symlink() or not record_path.is_file():
        fail(f"predecessor {version} has no safe signed distribution evidence")
    try:
        record = json.loads(record_path.read_bytes())
    except ValueError:
        fail(f"predecessor {version} release record is malformed")
    manifest = operations.read_manifest_bytes(raw)
    expected_record = {
        "operationsVersion": version,
        "archiveSha256": sha(archive.read_bytes()),
        "operationsManifestSha256": digest,
        "controlSetSha256": manifest["controlSetSha256"],
        "source": {"repository": manifest["source"]["repository"], "sha": manifest["source"]["sha"]},
        "workflow": manifest["source"]["workflow"],
    }
    if record != expected_record:
        fail(f"predecessor {version} release record does not match its authenticated manifest and archive")
    verify_predecessor_provenance(archive, bundle, manifest, record)
    return digest, version, staged


def supplied_authenticated_bootstrap(directory: Path) -> tuple[str, str, Path, dict]:
    """Verify the exact pinned non-release predecessor through its offline bundle."""
    archives = sorted(directory.glob("devlog-operations-ops-*.tar.gz"))
    if len(archives) != 1:
        fail(f"bootstrap predecessor directory must hold exactly one archive: {directory}")
    version = archives[0].name[len("devlog-operations-"):-len(".tar.gz")]
    pins = authenticated_bootstrap_predecessors.load()
    matches = [item for item in pins if item["operationsVersion"] == version]
    if len(matches) != 1:
        fail(f"bootstrap predecessor {version} is not an authenticated bootstrap pin")
    digest = matches[0]["manifestSha256"]
    try:
        pin, archive, bundle = authenticated_bootstrap_predecessors.verify_directory(directory, digest)
    except authenticated_bootstrap_predecessors.BootstrapPredecessorRefusal as refusal:
        fail(str(refusal))
    staged = Path(tempfile.mkdtemp(prefix="gate-bootstrap-predecessor-"))
    raw = operations.extract_archive(archive, staged)
    if sha(raw) != digest:
        fail("authenticated bootstrap predecessor manifest digest differs from its pin")
    evidence = {
        "workflowRunId": pin["workflowRunId"],
        "workflowRunAttempt": pin["workflowRunAttempt"],
        "archiveSha256": pin["archiveSha256"],
        "attestationBundleSha256": pin["attestationBundleSha256"],
        "verifiedArchive": archive.name,
        "verifiedBundle": bundle.name,
    }
    return digest, version, staged, evidence


def verify_predecessor_provenance(archive: Path, bundle: Path, manifest: dict, record: dict) -> None:
    """Verify the exact acquired predecessor bytes and require the signed predicate to equal its record."""
    if (manifest["source"]["repository"] != OPERATIONS_REPOSITORY
            or manifest["source"]["workflow"]["path"] != OPERATIONS_WORKFLOW):
        fail("Operations predecessor is not from the official release workflow")
    command = [
        "gh", "attestation", "verify", str(archive), "--repo", OPERATIONS_REPOSITORY,
        "--signer-workflow", f"{OPERATIONS_REPOSITORY}/{OPERATIONS_WORKFLOW}",
        "--signer-digest", manifest["source"]["workflow"]["sha"],
        "--source-ref", "refs/heads/main", "--source-digest", manifest["source"]["sha"],
        "--predicate-type", OPERATIONS_PREDICATE, "--deny-self-hosted-runners",
        "--bundle", str(bundle), "--format", "json",
    ]
    try:
        completed = subprocess.run(
            command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=180, check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        fail(f"Operations predecessor attestation verification is unavailable: {error}")
    if completed.returncode:
        fail("Operations predecessor attestation verification failed")
    try:
        statements = json.loads(completed.stdout)
    except ValueError:
        fail("Operations predecessor attestation verification returned malformed evidence")
    archive_digest = sha(archive.read_bytes())
    def statement_for(item: dict) -> dict:
        # `gh attestation verify --format json` has emitted both the SLSA
        # statement directly and a verificationResult wrapper across CLI
        # versions. Accept only those documented result shapes.
        verification = item.get("verificationResult")
        statement = verification.get("statement") if isinstance(verification, dict) else None
        return statement if isinstance(statement, dict) else item

    if type(statements) is not list or not any(
        type(item) is dict
        and statement_for(item).get("predicateType") == OPERATIONS_PREDICATE
        and statement_for(item).get("predicate") == record
        and any(
            isinstance(subject, dict)
            and subject.get("digest", {}).get("sha256") == archive_digest
            for subject in statement_for(item).get("subject", [])
        )
        for item in statements
    ):
        fail("Operations predecessor attestation does not bind the exact release record and archive")


def load_predecessor_manager(staged: Path, digest: str):
    """Load executable Operations code only after checking its own official manifest inventory."""
    try:
        raw, manifest = operations.verify_directory(staged, digest)
        if sha(raw) != digest:
            fail("predecessor manifest identity changed after acquisition")
        path = staged / "operations.py"
        spec = importlib.util.spec_from_file_location(f"authenticated_operations_{digest}", path)
        if spec is None or spec.loader is None:
            fail("authenticated predecessor Operations implementation is unavailable")
        manager = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(manager)
        manager_raw = manager.read_regular(staged / manager.MANIFEST_NAME)
        if manager.sha256_bytes(manager_raw) != digest:
            fail("authenticated predecessor implementation rejects its own manifest identity")
        manager_manifest = manager.read_manifest_bytes(manager_raw)
    except (OSError, operations.OperationsError, AttributeError) as error:
        fail(f"authenticated predecessor Operations implementation failed self-verification: {error}")
    if manager_raw != raw or manager_manifest != manifest:
        fail("predecessor and current verifiers disagree on the authenticated manager artifact")
    return manager, manifest


def predecessor_application_selections(manifest: dict) -> list[str]:
    """Return every exact application selector identity the predecessor declares, in manifest order."""
    targets = manifest.get("applicationTargets")
    if not isinstance(targets, list) or not targets:
        fail("the compatibility fixture needs exact predecessor application identities")
    selections = []
    for target in targets:
        if isinstance(target, dict) and target.get("channel") == "DEVELOPMENT":
            target = target.get("releaseManifestSha256")
        if not isinstance(target, str) or not operations.HEX.fullmatch(target) or target in selections:
            fail("the compatibility fixture needs exact predecessor application identities")
        selections.append(target)
    return selections


def exercise_predecessor_install(manager, predecessor_digest: str, predecessor_manifest: dict,
                                 incoming_archive: Path, incoming_manifest: dict,
                                 incoming_raw: bytes, scratch: Path) -> dict:
    """Exercise the predecessor once for each application it could have active when it is replaced."""
    exercised = {}
    for index, selection in enumerate(predecessor_application_selections(predecessor_manifest)):
        isolated = scratch / f"predecessor-application-{index}"
        isolated.mkdir()
        exercised[selection] = _exercise_predecessor_install(
            manager, predecessor_digest, predecessor_manifest, incoming_archive, incoming_manifest,
            incoming_raw, isolated, selection,
        )
    results = list(exercised.values())
    if any(result != results[0] for result in results):
        fail("the predecessor transition depends on the active application")
    return dict(results[0], exercisedPredecessorApplicationSelections=list(exercised))


def _exercise_predecessor_install(manager, predecessor_digest: str, predecessor_manifest: dict,
                                  incoming_archive: Path, incoming_manifest: dict,
                                  incoming_raw: bytes, scratch: Path, application_selection: str) -> dict:
    """Exercise exact predecessor extraction and installation code in a synthetic installation.

    The incoming archive has not yet been attested at this prepublication stage. Its archive bytes,
    manifest identity and complete file inventory are checked here; the release workflow signs the
    bytes only after this gate passes. The later published-artifact chain rehearsal uses real Sigstore
    bundles through the manager's complete install-operations command.
    """
    incoming = scratch / "predecessor-parsed-candidate"
    try:
        predecessor_raw = manager.extract_archive(incoming_archive, incoming)
        predecessor_parsed = manager.read_manifest_bytes(predecessor_raw)
    except manager.OperationsError as error:
        fail(f"authenticated predecessor rejected the incoming Operations artifact: {error}")
    if predecessor_raw != incoming_raw or predecessor_parsed != incoming_manifest:
        fail("authenticated predecessor parsed different incoming Operations bytes")

    malformed_targets = dict(
        incoming_manifest,
        applicationTargets=[{
            "channel": "DEVELOPMENT",
            "candidateManifestSha256": "*",
            "releaseManifestSha256": "0" * 64,
        }],
    )
    malformed_raw = (json.dumps(malformed_targets, indent=2, sort_keys=True) + "\n").encode()
    try:
        manager.read_manifest_bytes(malformed_raw)
    except manager.OperationsError:
        malformed_target_refused = True
    else:
        fail("authenticated predecessor accepted a malformed application target")

    root = scratch / "predecessor-selected-installation"
    root.mkdir()
    (root / PROJECT_MARKER).write_text("devlog-0123456789abcdef\n")
    (root / APPLICATION_MARKER).write_text(application_selection + "\n")
    operations_dir = root / manager.VERSIONS_DIR
    operations_dir.mkdir()
    shutil.copytree(
        Path(manager.__file__).parent,
        operations_dir / predecessor_digest,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    for name in manager.ENTRY_POINTS:
        manager._write_atomic(root / name, manager.shim_bytes(name), 0o755)
    manager.activate(root, predecessor_digest)
    before = manager.classify(root)
    if (before.state, before.digest) != ("SELECTED", predecessor_digest):
        fail("the exact authenticated predecessor is not selected in its isolated fixture")

    wrong_predecessor = "0" * 64 if predecessor_digest != "0" * 64 else "1" * 64
    rejected_manifest = dict(
        incoming_manifest,
        predecessors=[{"kind": "operations", "operationsManifestSha256": wrong_predecessor}],
    )
    rejected_raw = (json.dumps(rejected_manifest, indent=2, sort_keys=True) + "\n").encode()
    try:
        rejected_parsed = manager.read_manifest_bytes(rejected_raw)
        manager.install(root, incoming, rejected_raw, rejected_parsed)
    except manager.OperationsError as error:
        if "does not declare" not in str(error):
            fail(f"wrong predecessor was refused for an unexpected reason: {error}")
    else:
        fail("authenticated predecessor accepted an Operations artifact with the wrong predecessor")
    if manager.selected_digest(root) != predecessor_digest or \
            (root / manager.VERSIONS_DIR / sha(rejected_raw)).exists():
        fail("refusing the wrong predecessor changed the isolated installation")

    try:
        installed = manager.install(root, incoming, incoming_raw, incoming_manifest)
        selected = manager.classify(root)
    except manager.OperationsError as error:
        fail(f"authenticated predecessor could not install the incoming artifact: {error}")
    if (installed.get("result"), selected.state, selected.digest) != (
            "INSTALLED", "SELECTED", sha(incoming_raw)):
        fail("authenticated predecessor did not select the exact incoming Operations artifact")
    if (root / APPLICATION_MARKER).read_text().strip() != application_selection:
        fail("Operations-only predecessor installation changed the application selector")

    installed_dir = root / manager.VERSIONS_DIR / selected.digest
    deploy_spec = importlib.util.spec_from_file_location(
        f"installed_deploy_{selected.digest}", installed_dir / "deploy.py",
    )
    if deploy_spec is None or deploy_spec.loader is None:
        fail("selected incoming manager deployment entry point is unavailable")
    installed_deploy = importlib.util.module_from_spec(deploy_spec)
    sys.modules[deploy_spec.name] = installed_deploy
    deploy_spec.loader.exec_module(installed_deploy)
    stable_application_targets = [target for target in incoming_manifest["applicationTargets"]
                                  if isinstance(target, str)]
    development_targets = [target for target in incoming_manifest["applicationTargets"]
                           if isinstance(target, dict)]
    if stable_application_targets:
        for target in stable_application_targets:
            try:
                installed_deploy.require_selected_operations(
                    root, target_manifest_sha256=target, channel="STABLE",
                )
            except installed_deploy.DeploymentBlocked as error:
                fail(f"selected manager rejected its exact Stable target: {error}")
        try:
            installed_deploy.require_selected_operations(
                root, target_manifest_sha256="0" * 64, channel="STABLE",
            )
        except installed_deploy.DeploymentBlocked:
            pass
        else:
            fail("selected manager accepted a different Stable application identity")
    if development_targets:
        if any(target["channel"] != "DEVELOPMENT" for target in development_targets):
            fail("incoming Development target has an unexpected channel")
        for target in development_targets:
            try:
                installed_deploy.require_selected_operations(
                    root, target_manifest_sha256=target["releaseManifestSha256"],
                    channel="DEVELOPMENT", candidate_sha256=target["candidateManifestSha256"],
                )
            except installed_deploy.DeploymentBlocked as error:
                fail(f"selected manager rejected its exact Development target: {error}")
            wrong_candidate = ("0" * 64 if target["candidateManifestSha256"] != "0" * 64
                               else "1" * 64)
            try:
                installed_deploy.require_selected_operations(
                    root, target_manifest_sha256=target["releaseManifestSha256"],
                    channel="DEVELOPMENT", candidate_sha256=wrong_candidate,
                )
            except installed_deploy.DeploymentBlocked:
                pass
            else:
                fail("selected manager accepted a different Development candidate identity")
        try:
            installed_deploy.require_selected_operations(
                root, target_manifest_sha256=development_targets[0]["releaseManifestSha256"],
                channel="STABLE",
            )
        except installed_deploy.DeploymentBlocked:
            cross_channel_refused = True
        else:
            fail("selected manager accepted a Development release as a Stable target")
    else:
        cross_channel_refused = True

    return {
        "authenticatedPredecessorManifestSha256": predecessor_digest,
        "authenticatedPredecessorVersion": predecessor_manifest["operationsVersion"],
        "predecessorAcceptedIncomingManifest": True,
        "predecessorInstalledIncomingOperations": True,
        "predecessorRefusedIncorrectPredecessor": True,
        "predecessorRefusedMalformedApplicationTarget": malformed_target_refused,
        "selectedManagerRefusedUnauthorizedTargetOrCrossChannel": cross_channel_refused,
        "selectedManagerRefusedIncorrectDevelopmentCandidate": (
            True if development_targets else None
        ),
        "selectedManagerAcceptedExactStableTarget": bool(stable_application_targets),
        "applicationSelectionUnchanged": True,
        "selectedIncomingOperationsManifestSha256": selected.digest,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--archive", required=True)
    parser.add_argument("--version", required=True)
    targets = parser.add_mutually_exclusive_group(required=True)
    targets.add_argument("--application-target", action="append")
    targets.add_argument("--development-target", action="append")
    parser.add_argument("--retain-source-release")
    parser.add_argument("--predecessor-release", action="append", default=[])
    parser.add_argument("--authenticated-bootstrap-predecessor")
    parser.add_argument("--summary", required=True)
    args = parser.parse_args(argv)
    if not operations.OPERATIONS_VERSION.fullmatch(args.version):
        fail("version must look like ops-N")

    # 1. Declared and supplied operations predecessors.
    supplied = [supplied_predecessor(Path(directory)) for directory in args.predecessor_release]
    bootstrap_evidence = None
    if args.authenticated_bootstrap_predecessor:
        if not args.development_target:
            fail("authenticated bootstrap predecessor is available only for Development targets")
        if supplied:
            fail("authenticated bootstrap predecessor cannot be combined with a listed predecessor")
        (predecessor_digest, predecessor_version, predecessor_staged,
         bootstrap_evidence) = supplied_authenticated_bootstrap(Path(args.authenticated_bootstrap_predecessor))
        bootstrap = True
    elif len(supplied) == 1:
        predecessor_digest, predecessor_version, predecessor_staged = supplied[0]
        bootstrap = False
    else:
        fail("exactly one official operations predecessor is required to prove the transition")

    # 2. The built archive, verified by the installer's own rules.
    staged = Path(tempfile.mkdtemp(prefix="gate-candidate-"))
    raw = operations.extract_archive(Path(args.archive), staged)
    manifest = operations.read_manifest_bytes(raw)
    if manifest["operationsVersion"] != args.version:
        fail("archive names a different operations version")
    declared = [item["operationsManifestSha256"] for item in manifest["predecessors"]
                if item["kind"] == "operations"]
    if declared != [predecessor_digest]:
        fail("archive does not declare exactly the supplied operations predecessor")
    if not bootstrap:
        try:
            operations_predecessors.resolve(predecessor_digest)
        except operations_predecessors.PredecessorRefusal as refusal:
            fail(refusal.args[0])
    elif predecessor_digest != authenticated_bootstrap_predecessors.resolve(predecessor_digest)["manifestSha256"]:
        fail("candidate does not name the exact authenticated bootstrap predecessor")

    # 3. Application release selection is the requested set, exactly.
    actual = manifest["applicationTargets"]
    retained = args.retain_source_release
    if retained is not None:
        _, predecessor = operations.verify_directory(predecessor_staged, predecessor_digest)
        if (not args.development_target or not operations.HEX.fullmatch(retained)
                or not operations.declares_application_target(
                    predecessor, channel="STABLE", manifest_sha256=retained)):
            fail("retained source must be an exact Stable target of the verified predecessor")
    if args.development_target:
        stable = [item for item in actual if isinstance(item, str)]
        matches = (stable == ([retained] if retained else [])
                   and sorted(item["candidateManifestSha256"] + ":" + item["releaseManifestSha256"]
                              for item in actual if isinstance(item, dict)) == sorted(args.development_target))
    else:
        matches = (all(isinstance(item, str) for item in actual)
                   and sorted(actual) == sorted(set(args.application_target)))
    if not matches:
        fail("archive application targets differ from the requested set")

    # 4. Real installer in a disposable installation selected to the official predecessor.
    results = {}
    scratch = Path(tempfile.mkdtemp(prefix="gate-installation-"))
    try:
        predecessor_manager, predecessor_manifest = load_predecessor_manager(
            predecessor_staged, predecessor_digest,
        )
        results["actualPredecessorTransition"] = exercise_predecessor_install(
            predecessor_manager, predecessor_digest, predecessor_manifest,
            Path(args.archive), manifest, raw, scratch,
        )

        root = scratch / "installation"
        root.mkdir()
        (root / PROJECT_MARKER).write_text("devlog-0123456789abcdef\n")
        marker = b"61ebfb51547370718e75cf1415a6be70cfd6360dc9a89774c2691f9ba19bc881\n"
        (root / APPLICATION_MARKER).write_bytes(marker)
        shutil.copytree(predecessor_staged, root / operations.VERSIONS_DIR / predecessor_digest)
        for name in operations.ENTRY_POINTS:
            operations._write_atomic(root / name, operations.shim_bytes(name), 0o755)
        operations.activate(root, predecessor_digest)
        before = operations.classify(root)
        if (before.state, before.digest) != ("SELECTED", predecessor_digest):
            fail("the disposable predecessor installation is not selected")
        predecessor_snapshot = {p.name: p.read_bytes() for p in (root / operations.VERSIONS_DIR / predecessor_digest).iterdir()}

        # Undeclared predecessor: refused, nothing changes.
        undeclared = dict(manifest, predecessors=[item for item in manifest["predecessors"]
                                                  if item["kind"] != "operations"])
        undeclared_raw = (json.dumps(undeclared, indent=2, sort_keys=True) + "\n").encode()
        try:
            predecessor_install(
                predecessor_staged, root, staged, undeclared_raw,
                operations.read_manifest_bytes(undeclared_raw),
            )
        except operations.OperationsError as error:
            if "does not declare" not in str(error):
                fail(f"undeclared predecessor refused for an unexpected reason: {error}")
            results["undeclaredPredecessorRefused"] = True
        else:
            fail("an undeclared predecessor was accepted")
        if operations.selected_digest(root) != predecessor_digest or \
                (root / operations.VERSIONS_DIR / sha(undeclared_raw)).exists():
            fail("refusing an undeclared predecessor changed the installation")

        # Intended transition: the candidate is installed and selected.
        result = (predecessor_manager_install(predecessor_staged, root, Path(args.archive))
                  if bootstrap else operations.install(root, staged, raw, manifest))
        if (result["result"], result["previousState"]) != ("INSTALLED", "SELECTED"):
            fail(f"transition returned {result}")
        results["transition"] = result
        after = operations.classify(root)
        if (after.state, after.digest) != ("SELECTED", sha(raw)):
            fail("the candidate is not the selected version after the transition")
        if {p.name: p.read_bytes() for p in (root / operations.VERSIONS_DIR / predecessor_digest).iterdir()} \
                != predecessor_snapshot:
            fail("the predecessor directory changed during the transition")

        # The installed manager itself must leave its version directory intact once selected. It is run
        # from the installed directory deliberately without -B, the invocation that wrote bytecode beside
        # ops-7's modules in production; the strict inventory is then verified again.
        installed = root / operations.VERSIONS_DIR / sha(raw)
        entry_points = POST_ACTIVATION_ENTRY_POINTS + tuple(
            name for name in CUTOVER_ENTRY_POINTS if name in manifest["files"]
        )
        for entry in entry_points:
            completed = subprocess.run([sys.executable, "-I", str(installed / entry), "--help"],
                                       cwd=scratch, capture_output=True, env={"PATH": os.environ.get("PATH", "")})
            if completed.returncode != 0:
                fail(f"the installed {entry} did not run after activation: {completed.stderr.decode()[-500:]}")
        try:
            operations.verify_directory(installed, sha(raw))
            after_run = operations.classify(root)
        except operations.OperationsError as error:
            fail(f"the installed manager modified its own version directory after activation: {error}")
        if (after_run.state, after_run.digest) != ("SELECTED", sha(raw)):
            fail("the candidate is not selected after running the installed manager")
        results["installedManagerPreservesInventory"] = True

        # Idempotent activation.
        again = operations.install(root, staged, raw, manifest)
        if again["result"] != "ALREADY_SELECTED":
            fail("a repeated activation was not idempotent")
        results["idempotent"] = True

        # Application release selection is unchanged.
        if (root / APPLICATION_MARKER).read_bytes() != marker:
            fail("application release selection changed")
        results["applicationSelectionUnchanged"] = True

        # A current source incident must be able to activate the recovery code
        # while the original application stack remains stopped.
        results["failedPreBoundaryActivation"] = prove_failed_cutover_activation(
            scratch=scratch, predecessor_staged=predecessor_staged,
            predecessor_digest=predecessor_digest,
            archive=Path(args.archive), candidate_digest=sha(raw),
        )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    summary = {
        "operationsVersion": args.version,
        "archiveSha256": sha(Path(args.archive).read_bytes()),
        "operationsManifestSha256": sha(raw),
        "predecessor": {"operationsVersion": predecessor_version, "operationsManifestSha256": predecessor_digest},
        **({"authenticatedBootstrapPredecessor": bootstrap_evidence} if bootstrap_evidence else {}),
        "applicationTargets": sorted(actual, key=lambda item: json.dumps(item, sort_keys=True)),
        "checks": results,
        "result": "PASSED",
    }
    Path(args.summary).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except operations.OperationsError as error:
        sys.exit(f"Prepublication gate refused: {error}")
