"""Produce exact-pair evidence from one disposable upgrade, before release attestation."""

import argparse
import base64
import contextlib
import hashlib
import importlib.util
import io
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
from unittest.mock import patch

import artifact_store
import release
from smoke import docker as _docker
from build_deployment_manager import FILES as MANAGER_FILES

STANDALONE = Path(__file__).resolve().parents[1] / "standalone"
OPERATIONS = Path(__file__).resolve().parents[1] / "operations"
sys.path.insert(0, str(STANDALONE))
sys.path.insert(0, str(OPERATIONS))
import deploy
import build_operations_bundle


def _local_image_map():
    raw = os.environ.get("CANDIDATE_LOCAL_IMAGE_MAP", "")
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except ValueError as error:
        raise release.ReleaseError("Local candidate image map is malformed.") from error
    components = set()
    valid = type(value) is dict and len(value) == 3
    if valid:
        for key, item in value.items():
            source = re.fullmatch(
                r"ghcr\.io/hopeful117/devlog-ai-release-(core|ai-engine|frontend)@sha256:[0-9a-f]{64}",
                key,
            )
            target = re.fullmatch(
                r"ghcr\.io/hopeful117/devlog-ai-development-(core|ai-engine|frontend):run-[1-9][0-9]{0,19}-1",
                item,
            )
            if not source or not target or source.group(1) != target.group(1):
                valid = False
                break
            components.add(source.group(1))
    release.require(
        valid and components == {"core", "ai-engine", "frontend"}
        and len(set(value.values())) == 3,
        "Local candidate image map is outside the exact approved development identities.",
    )
    return value


def docker(arguments, *, stage, env=None, timeout=300):
    """Resolve un-published target image digests to this run's locally loaded OCI subjects."""
    mapping = _local_image_map()
    args = list(arguments)
    if mapping and args[:1] == ["pull"] and args[-1] in mapping:
        # Candidate images were loaded from this run's OCI build outputs. Their
        # Development tags are intentionally unpublished until rehearsal passes,
        # so verify the local image instead of asking the registry to pull it.
        return _docker(
            ["image", "inspect", "--format", "{{.Id}}", mapping[args[-1]]],
            stage="Candidate local image unavailable.",
            env=env,
            timeout=timeout,
        )
    elif mapping and args[:2] == ["image", "inspect"] and args[-1] in mapping:
        args[-1] = mapping[args[-1]]
    return _docker(args, stage=stage, env=env, timeout=timeout)


DOCKER_WRAPPER = """#!/usr/bin/env python3
import json
import os
from pathlib import Path
import re
import subprocess
import sys

args = sys.argv[1:]
docker = os.environ["CANDIDATE_DOCKER"]
raw_mapping = os.environ.get("CANDIDATE_LOCAL_IMAGE_MAP", "")
mapping = json.loads(raw_mapping) if raw_mapping else {}
components = set()
valid_mapping = type(mapping) is dict and len(mapping) == 3
if valid_mapping:
    for key, value in mapping.items():
        source = re.fullmatch(
            r"ghcr\\.io/hopeful117/devlog-ai-release-(core|ai-engine|frontend)@sha256:[0-9a-f]{64}",
            key,
        )
        target = re.fullmatch(
            r"ghcr\\.io/hopeful117/devlog-ai-development-(core|ai-engine|frontend):run-[1-9][0-9]{0,19}-1",
            value,
        )
        if not source or not target or source.group(1) != target.group(1):
            valid_mapping = False
            break
        components.add(source.group(1))
if mapping and (not valid_mapping or components != {"core", "ai-engine", "frontend"}
                or len(set(mapping.values())) != 3):
    sys.exit("Candidate local image map is invalid.")


source_mapping = json.loads(os.environ.get("CANDIDATE_PREDECESSOR_IMAGES", "{}"))
if source_mapping:
    prefix = "ghcr.io/hopeful117/devlog-ai-release-"
    if (type(source_mapping) is not dict or len(source_mapping) != 3
            or {key.split("@")[0] for key in source_mapping} !=
               {prefix + name for name in ("core", "ai-engine", "frontend")}
            or any(not re.fullmatch("sha256:[a-f0-9]{64}", key.partition("@")[2])
                   or value != key.replace("-release-", "-development-")
                   for key, value in source_mapping.items())):
        sys.exit("Development predecessor digest mapping is invalid.")


def pinned_reference(local_tag):
    return next((reference for aliases in (mapping, source_mapping)
                 for reference, tag in aliases.items() if tag == local_tag), None)


# Compose names release-namespace digests that were never pushed; each maps to a local Development tag.
args = [mapping.get(item, item) for item in args]
if len(args) >= 3 and args[:2] == ["image", "inspect"]:
    local_tag = source_mapping.get(args[-1], mapping.get(args[-1]))
    if local_tag is not None:
        args[-1] = local_tag
# Recovery validates the stopped AI volume with a separate offline Docker run.
if (source_mapping and args[:5] == ["run", "--pull=never", "--rm", "--network", "none"]
        and args[-5:-3] == ["--entrypoint", "python"] and args[-2] == "-c"
        and args[-3].startswith(prefix + "ai-engine@")):
    args[-3] = source_mapping.get(args[-3], args[-3])
if args[:2] == ["compose", "version"] and "--project-name" not in args:
    # Read-only host capability query; it touches no project.
    os.execv(docker, [docker, *args])
if args and args[0] == "compose":
    if "--project-name" not in args or "-f" not in args:
        sys.exit("Candidate Compose invocation is outside its disposable project.")
    project_flag = args.index("--project-name")
    file_flag = args.index("-f")
    root = Path(os.environ["CANDIDATE_ROOT"])
    template = Path(args[file_flag + 1]).resolve()
    if (args[project_flag + 1] != root.name or Path.cwd() != root
            or not template.is_relative_to(root)
            or template.name not in {"compose.yaml", "compose-maintenance.yaml"}):
        sys.exit("Candidate Compose invocation is outside its disposable project.")
    args[file_flag + 2:file_flag + 2] = ["-f", str(root.parent / "isolated.yaml")]
    if mapping and os.environ.get("DEVLOG_COMPOSE_RELEASE_DIGEST"):
        image_map = mapping
        overlay = root.parent / "isolated.yaml"
        text = overlay.read_text()
        names = {"core": "core", "ai-engine": "ai-engine"}
        addition = ""
        for component, service in names.items():
            ref = next((value for key, value in image_map.items() if f"release-{component}@" in key), None)
            if ref is None:
                sys.exit("Candidate local image map is incomplete.")
            addition += f"  {service}:\\n    image: {ref}\\n"
        if "CANDIDATE_DEVELOPMENT_IMAGES" not in text:
            marker = "\\nnetworks:\\n"
            if marker not in text:
                sys.exit("Candidate Compose overlay has an unsupported structure.")
            frontend_ref = next(
                (value for key, value in image_map.items() if "release-frontend@" in key), None,
            )
            frontend = "  frontend:\\n    ports: !override []"
            if frontend_ref is None or frontend not in text:
                sys.exit("Candidate local frontend image or overlay is incomplete.")
            text = text.replace(
                frontend,
                f"  frontend:\\n    image: {frontend_ref}\\n    ports: !override []",
                1,
            )
            overlay.write_text(text.replace(marker, "\\n" + addition + "# CANDIDATE_DEVELOPMENT_IMAGES\\n" + marker, 1))
        if "pull" in args[1:]:
            # Candidate images are intentionally unpublished until rehearsal passes.
            # Compose pull bypasses the direct-docker wrapper, so verify their exact
            # local identities rather than attempting a registry pull.
            for ref in image_map.values():
                checked = subprocess.run(
                    [docker, "image", "inspect", "--format", "{{.Id}}", ref],
                    check=False,
                )
                if checked.returncode:
                    sys.exit("Candidate local image unavailable.")
            sys.exit(0)
    if ((mapping or source_mapping) and "ps" in args[1:] and "--format" in args
            and os.environ.get("CANDIDATE_PRESERVE_RUNTIME_IMAGE_ALIASES") != "true"):
        # Compose reports the rehearsal-only run tag. Restore the exact
        # digest-pinned reference that the manager is verifying, but only when
        # that tag came from this run's validated local image map.
        completed = subprocess.run([docker, *args], check=False, capture_output=True, text=True)
        if completed.returncode:
            sys.stderr.write(completed.stderr)
            sys.exit(completed.returncode)
        try:
            rows = (json.loads(completed.stdout) if completed.stdout.startswith("[")
                    else [json.loads(line) for line in completed.stdout.splitlines()])
            for row in rows:
                reference = pinned_reference(row.get("Image"))
                if reference is not None:
                    row["Image"] = reference
            rendered = (json.dumps(rows) if completed.stdout.startswith("[")
                        else "".join(json.dumps(row) + "\\n" for row in rows))
        except (ValueError, TypeError, AttributeError):
            sys.exit("Candidate Compose runtime identity output is malformed.")
        sys.stdout.write(rendered)
        sys.exit(0)
os.execv(docker, [docker, *args])
"""

ISOLATED_COMPOSE = """services:
  frontend:
    ports: !override []
networks:
  default:
    internal: true
"""

CORE_ROW = "11111111-1111-4111-8111-111111111111"
KEYCLOAK_USER = "22222222-2222-4222-8222-222222222222"
WORKSPACE = "disposable workspace fixture"


def action(root, *args, timeout=360):
    return deploy.run_command([str(root / "compose.sh"), *args], cwd=root, timeout=timeout)


def sql(root, database, statement):
    return action(root, "exec", "-T", "postgres", "psql", "-X", "-U", "devlog_bootstrap",
                  "-d", database, "-v", "ON_ERROR_STOP=1", "-Atc", statement, timeout=30)


def seed(root):
    sql(root, "devlog_ai", "INSERT INTO projects (id,name,slug,description,status,created_at,updated_at) "
        f"VALUES ('{CORE_ROW}','Update Fixture','update-fixture','disposable fixture','ACTIVE',now(),now())")
    sql(root, "keycloak", "INSERT INTO user_entity (id,email_verified,enabled,realm_id,username,not_before) "
        f"SELECT '{KEYCLOAK_USER}',false,true,id,'update-fixture',0 FROM realm WHERE name='devlog'")
    action(root, "exec", "-T", "core", "sh", "-c",
           f"mkdir -p /var/lib/devlog-ai/workspaces/update-fixture && printf '%s' '{WORKSPACE}' "
           "> /var/lib/devlog-ai/workspaces/update-fixture/README.txt")
    action(root, "exec", "-T", "ai-engine", "python", "-c",
           "import sqlite3; from pathlib import Path;"
           "from app.core.config import get_settings;"
           "from app.security.credential_store import EncryptedCredentialStore,StoredCredential;"
           "s=get_settings();"
           "c=EncryptedCredentialStore(s.credential_store_path,s.credential_encryption_key);"
           "c.put(StoredCredential(handle='story0296-fixture',provider='test-provider',"
           "access_token='synthetic-disposable-token',refresh_token='synthetic-refresh-token',"
           "access_token_expires_at=None));"
           "p=Path('/data');"
           "[sqlite3.connect(str(p/n)).close() for n in ('ai-bindings.sqlite3','ai-oauth.sqlite3')]")


def observe_fixture(root):
    core = sql(root, "devlog_ai", "SELECT id::text || ':' || slug || ':' || status "
               f"FROM projects WHERE id='{CORE_ROW}'")
    keycloak = sql(root, "keycloak", "SELECT r.id || ':' || u.id || ':' || u.username "
                   "FROM realm r JOIN user_entity u ON u.realm_id=r.id "
                   f"WHERE r.name='devlog' AND u.id='{KEYCLOAK_USER}'")
    workspace = action(root, "exec", "-T", "core", "cat",
                       "/var/lib/devlog-ai/workspaces/update-fixture/README.txt")
    credential = action(root, "exec", "-T", "ai-engine", "python", "-c",
                        "from app.core.config import get_settings;"
                        "from app.security.credential_store import EncryptedCredentialStore;"
                        "s=get_settings();"
                        "c=EncryptedCredentialStore(s.credential_store_path,s.credential_encryption_key);"
                        "item=c.get('story0296-fixture','test-provider');"
                        "assert item.access_token=='synthetic-disposable-token';"
                        "assert item.refresh_token=='synthetic-refresh-token';"
                        "print('PROVEN')")
    release.require(core == f"{CORE_ROW}:update-fixture:ACTIVE"
                    and keycloak.endswith(f":{KEYCLOAK_USER}:update-fixture")
                    and workspace == WORKSPACE and credential == "PROVEN",
                    "Candidate fixture state is incomplete or unreadable.")
    return core, keycloak, workspace, credential, deploy.protected_configuration(root)


FLYWAY_TARGET_VERSION = "108"
OWNERSHIP_COMMAND_CLASS = "ProjectOwnershipAssignmentCommand"
OWNERSHIP_COMMAND_PROBE = ("sh", "-c", f"grep -aq {OWNERSHIP_COMMAND_CLASS} /app/app.jar && echo AVAILABLE")


def candidate_observations(root, result):
    """Observations taken from the existing rehearsal execution; no separate campaign is run.

    Each value must equal its expected outcome, so a rehearsal that lacks any
    of them fails instead of recording partial evidence.
    """
    migration = sql(root, "devlog_ai", "SELECT success::text FROM flyway_schema_history "
                    f"WHERE version='{FLYWAY_TARGET_VERSION}'")
    command = action(root, "exec", "-T", "core", *OWNERSHIP_COMMAND_PROBE)
    observed = {
        "v108Migration": "SUCCEEDED" if migration == "true" else "NOT_SUCCEEDED",
        "ownershipAssignmentCommand": "AVAILABLE" if command == "AVAILABLE" else "UNAVAILABLE",
        # The manager's terminal operation result, journaled by the same update run.
        "terminalOperationJournal": result.get("result"),
        "restartPolicy": result.get("restartPolicy"),
    }
    expected = {
        "v108Migration": "SUCCEEDED", "ownershipAssignmentCommand": "AVAILABLE",
        "terminalOperationJournal": "SUCCEEDED", "restartPolicy": "RESTORED",
    }
    release.require(observed == expected,
                    f"Candidate observations incomplete: {json.dumps(observed, sort_keys=True)}")
    return observed


def install_predecessor_controls(root, predecessor_dir, *, retain=True):
    """Observed installation state: the root entry points an official predecessor installed."""
    manifest = release.read_json(predecessor_dir / "release-manifest.json")
    release.require(deploy.operations.release_control_set(predecessor_dir) is not None,
                    "Predecessor is not a verified official release.")
    package_name = manifest["artifacts"]["deploymentManager"]["asset"]
    package = predecessor_dir / package_name
    with tarfile.open(package, "r:gz") as archive:
        for name in deploy.operations.ENTRY_POINTS:
            data = archive.extractfile(archive.getmember(f"tools/standalone/{name}")).read()
            (root / name).write_bytes(data)
            (root / name).chmod(0o755 if name.endswith(".sh") else 0o600)
    # Production keeps the predecessor it installed as releases/<digest>/ with its manifest and
    # deployment package only; the operations classifier recognises the controls from that directory.
    if not retain:
        # The source is this predecessor: the production installer retains the full release itself.
        return
    retained = root / "releases" / predecessor_dir.name
    retained.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in (release.MANIFEST, package_name):
        shutil.copyfile(predecessor_dir / name, retained / name)


def retain_source_release(root, source_dir, source, raw):
    """What an official installation keeps for its active release, built by the production installer.

    install_release writes the release-scoped Compose inputs and helper files, and activate_release
    selects it, so the fixture never hand-copies a subset of what production retains.
    """
    digest = hashlib.sha256(raw).hexdigest()
    deploy.install_release(root, source_dir, source, digest)
    deploy.activate_release(root, digest)


def registry_image(reference):
    """Rehearsal-only: name a release image by its digest in the local rehearsal registry.

    RELEASE_REGISTRY_OVERRIDE maps a release reference (ghcr, by digest) to a local registry reference with
    the same digest. Only the fixture's image names change; the digests and the compose config checks stay.
    """
    raw = os.environ.get("RELEASE_REGISTRY_OVERRIDE", "")
    if not raw:
        return reference
    mapping = json.loads(raw)
    return mapping.get(reference, reference)


def map_release_compose_images(deploy_module):
    """Rehearsal-only: make each installed release Compose file use the mapped image names.

    The production installer writes the release's ghcr digest references literally into
    releases/<digest>/compose.yaml, and compose.sh reads that file once a release is active,
    so the .env image variables alone never reach the running services. This wraps that single
    writer so the rehearsal's local registry references replace the ghcr ones, digest for digest.
    Production code is unchanged; the wrapper exists only when RELEASE_REGISTRY_OVERRIDE is set.
    """
    raw = os.environ.get("RELEASE_REGISTRY_OVERRIDE", "")
    if not raw:
        return
    mapping = json.loads(raw)
    original = deploy_module.make_release_compose
    if getattr(original, "rehearsal_registry_mapping", False):
        return

    def mapped(template, output, release_dir, manifest):
        original(template, output, release_dir, manifest)
        text = Path(output).read_text(encoding="utf-8")
        for reference, local in mapping.items():
            text = text.replace(reference, local)
        Path(output).write_text(text, encoding="utf-8")

    # The runtime observation compares running images with release_images(); the containers run the
    # mapped names, so the expectation must name them as well.
    original_images = deploy_module.release_images

    def mapped_images(manifest):
        return {name: mapping.get(reference, reference) for name, reference in original_images(manifest).items()}

    mapped.rehearsal_registry_mapping = True
    mapped_images.rehearsal_registry_mapping = True
    deploy_module.make_release_compose = mapped
    deploy_module.release_images = mapped_images


def prepare_fixture(root, recipient, source_dir, source, raw, predecessor_dir):
    deploy.verified_bundle(source_dir, source, root)
    (root / ".project").write_text(root.name + "\n")
    secret_dir = root / "secrets"
    secret_dir.mkdir(mode=0o700)
    for name in deploy.SECRET_CONTRACT["secrets"]:
        value = (base64.b64encode(secrets.token_bytes(32)).decode("ascii")
                 if name == "devlog-credential-encryption" else secrets.token_hex(32))
        path = secret_dir / name
        path.touch(mode=0o600, exist_ok=False)
        path.write_text(value + "\n")
    configuration = {
        "INSTALL_ROOT": str(root), "FRONTEND_PORT": "19083",
        "KEYCLOAK_ISSUER_URI": "http://devlog.localhost:18084/realms/devlog",
        "KEYCLOAK_ISSUER_ORIGIN": "http://devlog.localhost:18084",
        "AI_ENGINE_PUBLIC_BASE_URL": "", "BACKUP_AGE_RECIPIENT": recipient,
        "REPOSITORY_OBSERVATION_ENABLED": "false", "RETRIEVAL_BACKFILL_ENABLED": "false",
        "RETRIEVAL_ADR_INDEXING_ENABLED": "false",
        **{f"{name.upper().replace('-', '_')}_IMAGE": image
           # Keep the immutable configuration template separate from runtime image selection.
           for name, image in ((n, registry_image(i)) for n, i in deploy.release_images(json.loads(raw)).items())},
    }
    (root / ".env").touch(mode=0o600, exist_ok=False)
    (root / ".env").write_text("".join(f"{key}={value}\n" for key, value in configuration.items()))
    # The installation under test keeps the observed control state. The target's controls
    # are never pre-installed, so the upgrade must install them through the operations path.
    # When the source is the predecessor itself, the full release install retains releases/<digest>;
    # a partial controls copy there would make the installer's inventory check refuse.
    same_release = predecessor_dir.name == hashlib.sha256(raw).hexdigest()
    install_predecessor_controls(root, predecessor_dir, retain=not same_release)
    retain_source_release(root, source_dir, source, raw)


# Manifest schemas whose official standalone releases may serve as a candidate
# source. Schema v1 is not standalone-installable. Schema v2 and v3 sources pass
# the same digest, release-identity and full manifest validation; schema support
# here does not itself establish an upgrade pair (that requires observed evidence).
SUPPORTED_SOURCE_SCHEMAS = (2, 3)


def verify_source_manifest(manifest, raw, version, expected_sha):
    """Accept an official source manifest only by exact digest, identity and full validation."""
    release.require(re.fullmatch(release.SHAPE, expected_sha), "Expected an exact source manifest SHA-256.")
    release.require(hashlib.sha256(raw).hexdigest() == expected_sha, "Official source manifest digest mismatch.")
    release.require(type(manifest) is dict and type(manifest.get("manifestSchemaVersion")) is int
                    and manifest["manifestSchemaVersion"] in SUPPORTED_SOURCE_SCHEMAS
                    and manifest.get("releaseVersion") == version,
                    "Candidate validation supports only an official schema-v2 or schema-v3 standalone source.")
    identity = {key: manifest[key] for key in ("releaseVersion", "source", "workflow")}
    release.validate_manifest(manifest, identity)
    return manifest


ACQUISITIONS = []  # Where each official input came from in this run: the store or a verified fetch.


def verify_source(directory, version, expected_sha):
    release.validate_request(version, "0" * 40)
    release.require(re.fullmatch(release.SHAPE, expected_sha), "Expected an exact source manifest SHA-256.")
    ACQUISITIONS.append({"version": version, "source": artifact_store.materialize(version, expected_sha, directory)})
    manifest_path = directory / release.MANIFEST
    raw = manifest_path.read_bytes()
    manifest = release.read_json(manifest_path)
    return verify_source_manifest(manifest, raw, version, expected_sha), raw


def development_source(directory, version, expected_sha, candidate_sha):
    """Resolve a published Development predecessor only for the isolated Development trial."""
    candidate = deploy.development_candidate
    release.require(os.environ.get("GITHUB_WORKFLOW_REF") ==
                    f"{candidate.REPOSITORY}/{candidate.WORKFLOW}@refs/heads/main"
                    and re.fullmatch(release.SHAPE, candidate_sha),
                    "Development predecessor requires the Development workflow and an exact candidate digest.")
    store = directory.parent / "development-store"
    identity = "sha256:" + candidate_sha
    release.require(candidate.acquire_candidate(identity, store) == identity,
                    "Development acquisition did not return the selected identity.")
    retained = store / "development" / "candidates" / candidate_sha
    envelope, actual = candidate.verify_candidate(retained)
    raw = (retained / "releaseManifest.artifact").read_bytes()
    manifest = json.loads(raw)
    release.require(actual == identity and hashlib.sha256(raw).hexdigest() == expected_sha
                    and envelope["artifacts"]["releaseManifest"]["digest"] == "sha256:" + expected_sha
                    and manifest["workflow"]["runId"] == int(envelope["build"]["runId"])
                    and manifest["workflow"]["sha"] == envelope["build"]["workflowSha"]
                    and manifest["releaseVersion"] == version == "v0.0.0-dev." + envelope["build"]["runId"]
                    and manifest["manifestSchemaVersion"] == 3,
                    "Development predecessor candidate, version or release digest mismatch.")
    release.validate_manifest(manifest, {key: manifest[key] for key in ("releaseVersion", "source", "workflow")})
    (directory / release.MANIFEST).write_bytes(raw)
    for name in ("standalone", "deploymentManager", "compatibilityReport"):
        asset = manifest["artifacts"][name]
        destination = directory / asset["asset"]
        release.require(destination.parent == directory and not destination.exists(),
                        "Unsafe Development predecessor asset.")
        shutil.copyfile(retained / f"{name}.artifact", destination)
        release.require(release.file_sha256(destination) == asset["sha256"],
                        "Development predecessor asset changed during staging.")
    # Only the disposable runtime projection changes. Compatibility is keyed by the original bytes.
    for name in release.COMPONENTS:
        manifest["artifacts"]["images"][name] = envelope["artifacts"][name]["reference"]
    return manifest, raw


def verify_predecessor(parent, version, expected_sha):
    """Fetch an official predecessor into parent/<manifest digest>, the only directory name operations provenance trusts."""
    directory = parent / expected_sha
    directory.mkdir(parents=True)
    verify_source(directory, version, expected_sha)
    return directory


def assert_isolation(project):
    for kind in ("container", "volume", "network"):
        flags = "-aq" if kind == "container" else "-q"
        matches = docker([kind, "ls", flags, "--filter", f"label=com.docker.compose.project={project}"],
                         stage="Cannot establish disposable Docker scope.")
        release.require(not matches, "Disposable Compose identity is already in use.")


def check_compose_isolation(root, manifest):
    config = json.loads(action(root, "config", "--format", "json", timeout=30))
    networks = config["networks"]
    release.require(config["name"] == root.name and set(networks) == {"default"}
                    and networks["default"].get("internal") is True
                    and networks["default"].get("name") == f"{root.name}_default"
                    and not networks["default"].get("external"),
                    "Candidate network is not project-local and internal.")
    for service, image in ((n, registry_image(i)) for n, i in deploy.release_images(manifest).items()):
        spec = config["services"][service]
        release.require(spec["image"] == image and set(spec.get("networks", ())) == {"default"}
                        and not any(spec.get(key) for key in ("ports", "network_mode", "privileged",
                                                             "devices", "volumes_from", "build")),
                        "Candidate service is not restricted to the isolated topology.")
        for mount in spec.get("volumes", ()):
            if mount["type"] == "bind":
                release.require(Path(mount["source"]).resolve().is_relative_to(root) and mount.get("read_only"),
                                "Candidate bind mount is not read-only and installation-local.")
            else:
                volume = config["volumes"][mount["source"]]
                release.require(mount["type"] == "volume" and not volume.get("external")
                                and not volume.get("driver_opts")
                                and volume["name"] == f"{root.name}_{mount['source']}",
                                "Candidate volume is not project-local.")
    release.require(set(config["services"]) == set(deploy.SERVICES),
                    "Candidate Compose contains unexpected services.")
    for secret in config.get("secrets", {}).values():
        release.require(not secret.get("external") and Path(secret["file"]).resolve().is_relative_to(root),
                        "Candidate secret is not installation-local.")


def start_fixture(root, phase, *flags):
    try:
        action(root, "up", "-d", *flags, "--no-build", "--pull", "never", "--wait", "--wait-timeout", "300")
    except deploy.DeploymentBlocked as error:
        try:
            rows = deploy.compose_status(root)
            status = ", ".join(f"{name}={row.get('State')}/{row.get('Health') or 'unknown'}"
                               for name, row in sorted(rows.items()))
        except deploy.DeploymentBlocked:
            status = "unknown"
        raise release.ReleaseError(f"Disposable {phase} did not start ({status}).") from error


def verify_candidate_manager(path):
    repo = STANDALONE.parents[1]
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        release.require(len(members) == len(MANAGER_FILES) + 1 and
                        {member.name for member in members} == {*MANAGER_FILES, "manager-inventory.json"}
                        and all(member.isfile() and member.size <= 1024**2 for member in members),
                        "Candidate manager package contains unexpected files.")
        with archive.extractfile("manager-inventory.json") as stream:
            inventory = json.load(stream)
        expected = []
        for name in MANAGER_FILES:
            with archive.extractfile(name) as stream:
                data = stream.read()
            release.require(data == (repo / name).read_bytes(),
                            "Candidate manager is not identical to the validated release tooling.")
            expected.append({"path": name, "sha256": hashlib.sha256(data).hexdigest()})
    release.require(inventory == {"schemaVersion": 1, "files": expected},
                    "Candidate manager package inventory does not match its files.")


def isolated_fixture(work, directory, manifest, raw, predecessor_dir, identity_file):
    root = work / f"devlog-{secrets.token_hex(8)}"
    assert_isolation(root.name)
    recipient = deploy.run_command(["age-keygen", "-y", str(identity_file)], cwd=work)
    prepare_fixture(root, recipient, directory, manifest, raw, predecessor_dir)
    local_docker = shutil.which("docker")
    release.require(local_docker is not None, "Docker is required for candidate validation.")
    (work / "isolated.yaml").write_text(ISOLATED_COMPOSE)
    wrapper = work / "docker"
    wrapper.write_text(DOCKER_WRAPPER)
    wrapper.chmod(0o700)
    environment = {
        "PATH": f"{work}:{os.environ['PATH']}",
        "HOME": os.environ["HOME"],
        "CANDIDATE_DOCKER": local_docker,
        "CANDIDATE_ROOT": str(root),
    }
    if "CANDIDATE_LOCAL_IMAGE_MAP" in os.environ:
        environment["CANDIDATE_LOCAL_IMAGE_MAP"] = os.environ["CANDIDATE_LOCAL_IMAGE_MAP"]
    # The isolation check compares rendered names with registry_image(), which reads this variable
    # inside the same cleared environment, so the rehearsal mapping must be carried over too.
    if "RELEASE_REGISTRY_OVERRIDE" in os.environ:
        environment["RELEASE_REGISTRY_OVERRIDE"] = os.environ["RELEASE_REGISTRY_OVERRIDE"]
    return root, environment


def cleanup_fixture(root):
    # These are generated test copies. Use the already checked original Compose
    # input for cleanup, including if staging or target preflight was refused.
    (root / ".active-release").unlink(missing_ok=True)
    (root / deploy.maintenance.RECORD_NAME).unlink(missing_ok=True)
    action(root, "down", "--volumes", "--timeout", "10")
    assert_isolation(root.name)


def failure_evidence(root, expected_manifest):
    """Return bounded, non-secret runtime identity evidence before fixture cleanup."""
    evidence = {}
    try:
        with patch.dict(os.environ, {"CANDIDATE_PRESERVE_RUNTIME_IMAGE_ALIASES": "true"}):
            rows = deploy.compose_status(root)
        expected_project = deploy.maintenance.runtime_project(root)
        expected_images = deploy.release_images(expected_manifest)
        evidence["expected"] = {
            "project": expected_project,
            "images": expected_images,
        }
        evidence["compose"] = {
            name: {key: row.get(key) for key in ("Project", "Service", "Image", "State", "Health", "ID")}
            for name, row in sorted(rows.items())
        }
        mismatches = {}
        for service, image in expected_images.items():
            row = rows.get(service, {})
            failed = []
            if row.get("Project") != expected_project:
                failed.append("project")
            if row.get("Image") != image:
                failed.append("image")
            if not re.fullmatch(r"[a-f0-9]{12,64}", row.get("ID", "")):
                failed.append("container-id")
            if failed:
                mismatches[service] = failed
        evidence["failedIdentityAssertions"] = mismatches
        evidence["localImageMap"] = _local_image_map()
        details = {}
        for name, row in sorted(rows.items()):
            container_id = row.get("ID", "")
            if not re.fullmatch(r"[a-f0-9]{12,64}", container_id):
                continue
            try:
                details[name] = json.loads(deploy.run_command([
                    "docker", "inspect", "--type", "container", "--format",
                    '{"ImageConfigId":{{json .Image}},"ConfiguredImage":{{json .Config.Image}},'
                    '"ComposeProject":{{json (index .Config.Labels "com.docker.compose.project")}},'
                    '"WorkingDirectory":{{json (index .Config.Labels "com.docker.compose.project.working_dir")}},'
                    '"EnvironmentFilePath":{{json (index .Config.Labels "com.docker.compose.project.environment_file")}}}',
                    container_id,
                ], cwd=root, timeout=20))
            except Exception:
                details[name] = "unavailable"
        evidence["containerIdentity"] = details
    except Exception as error:
        evidence["compose"] = f"unavailable: {type(error).__name__}"
    try:
        record = deploy.maintenance.read_record(root)
        if record is not None:
            evidence["operation"] = {
                "lastProvenStage": record.get("lastProvenStage"),
                "migration": record.get("migration"),
                "outcome": record.get("outcome"),
                "source": {
                    key: record.get("source", {}).get(key)
                    for key in ("manifestSha256", "releaseVersion")
                },
                "target": {
                    key: record.get("target", {}).get(key)
                    for key in ("manifestSha256", "releaseVersion")
                },
            }
    except Exception as error:
        evidence["operation"] = f"unavailable: {type(error).__name__}"
    return evidence


def expected_candidate_fingerprint(work, target_dir, candidate, identity_file, predecessor_dir):
    raw = (target_dir / release.MANIFEST).read_bytes()
    root, environment = isolated_fixture(work, target_dir, candidate, raw, predecessor_dir, identity_file)
    with patch.dict(os.environ, environment, clear=True):
        check_compose_isolation(root, candidate)
        try:
            start_fixture(root, "target schema baseline")
            deploy.observe_runtime(root, candidate)
            # Use the same SQLite observation stores as the representative fixture.
            seed(root)
            return deploy.database_fingerprint(root)
        finally:
            cleanup_fixture(root)


def load_manager(path):
    """Load a manager from a specific directory: the selected operations version, or a bundle to install."""
    spec = importlib.util.spec_from_file_location(f"devlog_manager_{secrets.token_hex(4)}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(spec.name, None)
        raise
    return module


MANAGER_HARNESS = '''"""Test-only entry for the operational CLI. It runs the real main() of one manager
in a process named deploy.py, as production does, so the maintenance lock sees a deployment manager.
Only two things are substituted, and only here: provenance of an unpublished operations archive is
checked against the digest of the bytes built in this run, and, for the isolated trial, manifests
that have no published attestation are answered from the trial description. Production code is untouched."""
import hashlib
import importlib.util
import io
import json
import sys
from pathlib import Path

mode, manager, root = sys.argv[1], sys.argv[2], sys.argv[3]
spec = importlib.util.spec_from_file_location("manager_under_test", manager)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
try:
    spec.loader.exec_module(module)
except BaseException:
    sys.modules.pop(spec.name, None)
    raise


def sha(data):
    return hashlib.sha256(data).hexdigest()


if mode == "install":
    archive, expected = sys.argv[4], sys.argv[5]

    def verify_provenance(archive_path, manifest, bundle=None):
        if sha(Path(archive_path).read_bytes()) != expected:
            raise SystemExit("operations archive is not the bytes built in this validation run")

    module.install_operations.__kwdefaults__["verify_provenance"] = verify_provenance
    sys.argv = ["deploy.py", "install-operations", root, archive]
elif mode == "update":
    target, backup, identity, fixture_path = sys.argv[4:8]
    if fixture_path:
        trial = json.loads(Path(fixture_path).read_text())

        def fixture_manifest(path, *, artifacts):
            path = Path(path)
            if str(path) == trial["candidatePath"] and artifacts and sha(path.read_bytes()) == trial["candidateSha256"]:
                return trial["candidateManifest"]
            if not artifacts and sha(path.read_bytes()) == trial["sourceRawSha256"]:
                return trial["sourceManifest"]
            raise SystemExit("Unexpected manifest in the isolated candidate trial.")

        def fixture_source(version, name, limit):
            permitted = {"release-manifest.json", trial["standaloneAsset"]}
            if version != trial["sourceVersion"] or name not in permitted:
                raise SystemExit("Unexpected source release asset in candidate trial.")
            data = (Path(trial["sourceDir"]) / name).read_bytes()
            if len(data) > limit:
                raise SystemExit("Candidate trial source asset exceeds its bound.")
            return data

        module.verify_manifest_with_release_tool = fixture_manifest
        module.source_asset = fixture_source
    sys.stdin = io.StringIO("yes\\n")
    sys.argv = ["deploy.py", "update", root, target, backup, identity]
else:
    raise SystemExit("unknown harness mode")
module.main()
'''


def run_manager_command(work, mode, manager, root, *arguments):
    """Run one CLI command of a manager through the test entry; production code is never imported here."""
    harness = work / f"{mode}-harness"
    harness.mkdir(exist_ok=True)
    (harness / "deploy.py").write_text(MANAGER_HARNESS)
    completed = subprocess.run(
        [sys.executable, "-I", "-B", str(harness / "deploy.py"), mode, str(manager), str(root), *map(str, arguments)],
        capture_output=True, text=True, timeout=900, check=False,
    )
    release.require(completed.returncode == 0,
                    f"Manager {mode} failed: {completed.stderr.strip()[-3000:] or completed.returncode}")
    return json.loads(completed.stdout.splitlines()[-1])


def install_staged_operations(root, staged_manager, archive, work):
    """Install the built operations bundle through its own manager's CLI."""
    return run_manager_command(work, "install", staged_manager, root, archive, release.file_sha256(archive))


def build_operations(work, predecessor_dir, target_bytes, source_sha, workflow_sha):
    result = build_operations_bundle.build(argparse.Namespace(
        output=str(work / "operations"), version="ops-1", source_sha=source_sha,
        workflow_path=".github/workflows/operations-release.yml", workflow_sha=workflow_sha,
        legacy_release=[str(predecessor_dir)], operations_predecessor=[],
        application_target=[hashlib.sha256(target_bytes).hexdigest()],
    ))
    return Path(result["archive"]), result


def isolated_transition(work, source_dir, source, raw, target_dir, target, identity_file, config, inventory,
                        predecessor_dir, *, trial, source_sha, workflow_sha):
    expected = expected_candidate_fingerprint(work, target_dir, target, identity_file, predecessor_dir) if trial else None
    root, environment = isolated_fixture(work, source_dir, source, raw, predecessor_dir, identity_file)
    source_identity = deploy.identity_from_manifest(source, raw)
    secret_contract = hashlib.sha256(
        json.dumps(deploy.SECRET_CONTRACT, sort_keys=True, separators=(",", ":")).encode(),
    ).hexdigest()
    with patch.dict(os.environ, environment, clear=True):
        check_compose_isolation(root, source)
        try:
            start_fixture(root, "source")
            deploy.observe_runtime(root, source)
            seed(root)
            before = observe_fixture(root)
            pair = None
            if trial:
                migration = {"sourceFingerprint": deploy.database_fingerprint(root), "targetFingerprint": expected}
                pair = {
                    "source": {"manifestSha256": source_identity["manifestSha256"],
                               "releaseVersion": source["releaseVersion"], "sourceSha": source["source"]["sha"],
                               "artifacts": source_identity["components"]},
                    "configuration": config, "secretContractSha256": secret_contract, "migration": migration,
                    "evidence": inventory["compatibilityReport"],
                }
                target_identity = {key: target[key] for key in ("releaseVersion", "source", "workflow")}
                trial_manifest = release.manifest_v3_for(target_identity, inventory,
                                                         {"schemaVersion": 1, "pairs": [pair]})
                candidate_path = target_dir / release.MANIFEST
                release.write_json(candidate_path, trial_manifest)
                trial_bytes = candidate_path.read_bytes()

                # The unpublished target trial uses the inner V3 contract, including
                # its backup image names. The real source was observed above under
                # its attested names. Translate only identical component digests.
                inner_source = json.loads(raw)
                original_images = inner_source["artifacts"]["images"]
                runtime_images = source["artifacts"]["images"]
                if original_images != runtime_images:
                    os.environ["CANDIDATE_PREDECESSOR_IMAGES"] = json.dumps({
                        original_images[name]: runtime_images[name] for name in release.COMPONENTS
                    })
                fixture_spec = {
                    "candidatePath": str(candidate_path), "candidateSha256": hashlib.sha256(trial_bytes).hexdigest(),
                    "candidateManifest": trial_manifest, "sourceRawSha256": hashlib.sha256(raw).hexdigest(),
                    "sourceManifest": inner_source, "sourceDir": str(source_dir),
                    "sourceVersion": source["releaseVersion"],
                    "standaloneAsset": source["artifacts"]["standalone"]["asset"],
                }
            target_bytes = (target_dir / release.MANIFEST).read_bytes()
            archive, built = build_operations(work, predecessor_dir, target_bytes, source_sha, workflow_sha)
            staged = work / "operations-staged"
            manifest_bytes = deploy.operations.extract_archive(archive, staged)
            # The bundle's own manager performs the installation, under the maintenance lock.
            install_staged_operations(root, staged / "deploy.py", archive, work)
            fixture_path = work / "trial-fixture.json"
            if trial:
                fixture_path.write_text(json.dumps(fixture_spec, sort_keys=True))
            result = run_manager_command(
                work, "update", root / "operations" / built["operationsManifestSha256"] / "deploy.py",
                root, target_dir, work / "candidate.age", identity_file, fixture_path if trial else "",
            )
            release.require(result["result"] == "SUCCEEDED" and result["restartPolicy"] == "RESTORED",
                            "Candidate upgrade did not complete successfully.")
            release.require(observe_fixture(root) == before, "Candidate did not preserve the authoritative fixture state.")
            if trial:
                release.require(deploy.database_fingerprint(root) == expected,
                                "Candidate migration fingerprint changed after verification.")
                observations = candidate_observations(root, result)
                return {
                    "sourceManifestSha256": source_identity["manifestSha256"],
                    "sourceReleaseVersion": source["releaseVersion"], "sourceSha": source["source"]["sha"],
                    "sourceArtifacts": source_identity["components"], "configuration": config,
                    "secretContractSha256": secret_contract, "migration": pair["migration"],
                    "result": "PASS", "checks": list(release.CANDIDATE_CHECKS),
                    "observations": observations,
                }
            return {"result": "PASS", "operationsManifestSha256": built["operationsManifestSha256"],
                    "installedRelease": result["installedRelease"], "migration": result["migration"]}
        except Exception as error:
            print("Disposable candidate failure evidence: " + json.dumps(
                failure_evidence(root, target), sort_keys=True, separators=(",", ":"),
            ), file=sys.stderr)
            raise
        finally:
            cleanup_fixture(root)


# Observed predecessor installation state exercised by the full disposable transition.
# Other supported predecessors are covered by the fast local preflight and install checks.
FULL_TRANSITION_PREDECESSOR = ("v0.4.0-rc.20", "1526ce3f0713422bbb10fbb9e953a38cc5b3e493d9648460b7786fcdbfe20998")


def validate_candidate(directory, identity, inventory, version, manifest_sha, development_predecessor=""):
    # This descriptor is private, pairless, and never attested or published.
    # Only the release runner uses it to render Compose from the candidate bytes.
    contract = release.compatibility_from_report(directory, inventory, identity)
    release.require(not contract["pairs"], "Candidate validation requires an unclaimed target.")
    candidate = release.manifest_v3_for(identity, inventory, contract)
    release.require(version != identity["releaseVersion"], "Candidate transition requires a different source release.")
    with tempfile.TemporaryDirectory(prefix="devlog-candidate-") as work_path, \
            tempfile.TemporaryDirectory(prefix="devlog-candidate-key-", dir="/dev/shm") as key_path:
        work = Path(work_path)
        source_dir = work / "source"
        target_dir = work / "candidate"
        source_dir.mkdir()
        target_dir.mkdir()
        if development_predecessor:
            source, raw = development_source(source_dir, version, manifest_sha, development_predecessor)
        else:
            source, raw = verify_source(source_dir, version, manifest_sha)
        for key in ("standalone", "deploymentManager", "compatibilityReport"):
            asset = inventory[key]
            destination = target_dir / asset["asset"]
            shutil.copyfile(directory / asset["asset"], destination)
            release.require(release.file_sha256(destination) == asset["sha256"],
                            "Candidate artifact does not match the screened inventory.")
        verify_candidate_manager(target_dir / inventory["deploymentManager"]["asset"])
        release.check_jar(inventory, directory)
        release.write_json(target_dir / release.MANIFEST, candidate)
        source_bundle, target_bundle = work / "source-bundle", work / "target-bundle"
        deploy.verified_bundle(source_dir, source, source_bundle)
        deploy.verified_bundle(target_dir, candidate, target_bundle)
        config = {"sourceSha256": deploy.configuration_digest(source_bundle),
                  "targetSha256": deploy.configuration_digest(target_bundle)}
        release.require(config["sourceSha256"] == config["targetSha256"],
                        "Candidate requires a configuration transformation outside the supported upgrade scope.")
        for image in set(deploy.release_images(source).values()) | set(deploy.release_images(candidate).values()):
            docker(
                ["pull", "--platform", release.PLATFORM, image],
                stage=f"Candidate immutable image pull failed for {image}.",
            )
        for image in inventory["images"].values():
            revision = docker(["image", "inspect", "--format",
                               '{{index .Config.Labels "org.opencontainers.image.revision"}}', image],
                              stage="Cannot inspect candidate revision label.")
            release.require(revision == identity["source"]["sha"], "Candidate application image revision mismatch.")
        key = Path(key_path) / "identity"
        deploy.run_command(["age-keygen", "-o", str(key)], cwd=Path(key_path))
        predecessor_version, predecessor_sha = FULL_TRANSITION_PREDECESSOR
        predecessor = verify_predecessor(work / "predecessors", predecessor_version, predecessor_sha)
        return isolated_transition(
            work, source_dir, source, raw, target_dir, candidate, key, config, inventory,
            predecessor, trial=True, source_sha=identity["source"]["sha"],
            workflow_sha=identity["workflow"]["sha"],
        )


def record_candidate(directory, identity, version, manifest_sha, development_predecessor=""):
    inventory = release.read_json(directory / "inventory.json")
    result = validate_candidate(directory, identity, inventory, version, manifest_sha, development_predecessor)
    # Observations are verified and kept beside the report; the report schema itself is unchanged.
    observations = result.pop("observations", None)
    release.require(isinstance(observations, dict), "Candidate rehearsal recorded no observations.")
    with tempfile.TemporaryDirectory(prefix=".candidate-evidence-", dir=directory) as temporary:
        staged = Path(temporary)
        name = inventory["compatibilityReport"]["asset"]
        report_path = staged / name
        release.write_json(staged / "candidate-observations.json", observations)
        release.write_json(report_path, release.compatibility_report(identity, inventory, [result]))
        inventory["compatibilityReport"]["sha256"] = release.file_sha256(report_path)
        release.compatibility_from_report(staged, inventory, identity)
        release.write_json(staged / "inventory.json", inventory)
        # If interrupted between replacements, no report matches the inventory
        # and the subsequent attestation step refuses it.
        report_path.replace(directory / name)
        (staged / "candidate-observations.json").replace(directory / "candidate-observations.json")
        (staged / "inventory.json").replace(directory / "inventory.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manager_entrypoint", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("source_version")
    parser.add_argument("source_manifest_sha256")
    parser.add_argument("--development-predecessor", default="")
    args = parser.parse_args()
    release.require(args.manager_entrypoint.resolve() == STANDALONE / "deploy.py",
                    "Candidate requires the exact deployment-manager entrypoint for inherited lock ownership.")
    record_candidate(args.directory.resolve(), release.release_identity(), args.source_version,
                      args.source_manifest_sha256, args.development_predecessor)


if __name__ == "__main__":
    try:
        main()
    except (release.ReleaseError, deploy.DeploymentBlocked, deploy.maintenance.MaintenanceError,
            deploy.development_candidate.CandidateError) as error:
        sys.exit(f"Candidate validation blocked: {error}")
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError, subprocess.TimeoutExpired):
        sys.exit("Candidate validation blocked: required isolation, artifact or observation unavailable.")
