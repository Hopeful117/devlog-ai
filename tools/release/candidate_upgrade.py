"""Produce exact-pair evidence from one disposable upgrade, before release attestation."""

import argparse
import base64
import hashlib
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

import release
from smoke import docker
from build_deployment_manager import FILES as MANAGER_FILES

STANDALONE = Path(__file__).resolve().parents[1] / "standalone"
sys.path.insert(0, str(STANDALONE))
import deploy


DOCKER_WRAPPER = """#!/usr/bin/env python3
import os
from pathlib import Path
import sys

args = sys.argv[1:]
docker = os.environ["CANDIDATE_DOCKER"]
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


def prepare_fixture(root, recipient, source_dir, source):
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
           for name, image in deploy.release_images(source).items()},
    }
    (root / ".env").touch(mode=0o600, exist_ok=False)
    (root / ".env").write_text("".join(f"{key}={value}\n" for key, value in configuration.items()))
    for name in deploy.CONTROL_FILES:
        # Exercise candidate release controls with the official source images.
        # Legacy control replacement is separately validated by the installer.
        shutil.copyfile(STANDALONE / name, root / name)
        (root / name).chmod(0o700 if name.endswith(".sh") else 0o600)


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


def verify_source(directory, version, expected_sha):
    release.validate_request(version, "0" * 40)
    release.require(re.fullmatch(release.SHAPE, expected_sha), "Expected an exact source manifest SHA-256.")
    deploy.run_command(["bash", str(STANDALONE / "bootstrap.sh"), "fetch", version], cwd=directory)
    manifest_path = directory / release.MANIFEST
    raw = manifest_path.read_bytes()
    manifest = release.read_json(manifest_path)
    return verify_source_manifest(manifest, raw, version, expected_sha), raw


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
    for service, image in deploy.release_images(manifest).items():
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


def isolated_fixture(work, directory, manifest, identity_file):
    root = work / f"devlog-{secrets.token_hex(8)}"
    assert_isolation(root.name)
    recipient = deploy.run_command(["age-keygen", "-y", str(identity_file)], cwd=work)
    prepare_fixture(root, recipient, directory, manifest)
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
    return root, environment


def cleanup_fixture(root):
    # These are generated test copies. Use the already checked original Compose
    # input for cleanup, including if staging or target preflight was refused.
    (root / ".active-release").unlink(missing_ok=True)
    (root / deploy.maintenance.RECORD_NAME).unlink(missing_ok=True)
    action(root, "down", "--volumes", "--timeout", "10")
    assert_isolation(root.name)


def expected_candidate_fingerprint(work, target_dir, candidate, identity_file):
    root, environment = isolated_fixture(work, target_dir, candidate, identity_file)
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


def isolated_transition(work, source_dir, source, raw, target_dir, candidate, identity_file, config, inventory):
    expected = expected_candidate_fingerprint(work, target_dir, candidate, identity_file)
    root, environment = isolated_fixture(work, source_dir, source, identity_file)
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
            migration = {"sourceFingerprint": deploy.database_fingerprint(root), "targetFingerprint": expected}
            pair = {
                "source": {"manifestSha256": source_identity["manifestSha256"],
                           "releaseVersion": source["releaseVersion"], "sourceSha": source["source"]["sha"],
                           "artifacts": source_identity["components"]},
                "configuration": config, "secretContractSha256": secret_contract, "migration": migration,
                "evidence": inventory["compatibilityReport"],
            }
            target_identity = {key: candidate[key] for key in ("releaseVersion", "source", "workflow")}
            trial = release.manifest_v3_for(target_identity, inventory, {"schemaVersion": 1, "pairs": [pair]})
            candidate_path = target_dir / release.MANIFEST
            release.write_json(candidate_path, trial)
            trial_bytes = candidate_path.read_bytes()

            def fixture_manifest(path, *, artifacts):
                if path == candidate_path and artifacts and path.read_bytes() == trial_bytes:
                    return trial
                if not artifacts and path.read_bytes() == raw:
                    return source  # Exact bytes already verified via the official fetch.
                raise release.ReleaseError("Unexpected manifest in the isolated candidate trial.")

            def fixture_source(version, name, limit):
                permitted = {release.MANIFEST, source["artifacts"]["standalone"]["asset"]}
                release.require(version == source["releaseVersion"] and name in permitted,
                                "Unexpected source release asset in candidate trial.")
                data = (source_dir / name).read_bytes()
                release.require(len(data) <= limit, "Candidate trial source asset exceeds its bound.")
                return data

            # No production hook, environment switch, or verifier is changed.
            # This private descriptor references the empty report: it cannot
            # pass official artifact verification. Exercise the operational
            # preflight and update end to end before producing any PASS result.
            with patch.object(deploy, "verify_manifest_with_release_tool", side_effect=fixture_manifest), \
                    patch.object(deploy, "source_asset", side_effect=fixture_source):
                result = deploy.update(str(root), str(target_dir), str(work / "candidate.age"), str(identity_file),
                                       input_stream=io.StringIO("yes\n"), output_stream=io.StringIO())
            release.require(result["result"] == "SUCCEEDED" and result["restartPolicy"] == "RESTORED",
                            "Candidate upgrade did not complete successfully.")
            release.require(observe_fixture(root) == before, "Candidate did not preserve the authoritative fixture state.")
            release.require(deploy.database_fingerprint(root) == expected,
                            "Candidate migration fingerprint changed after verification.")
            return {
                "sourceManifestSha256": source_identity["manifestSha256"],
                "sourceReleaseVersion": source["releaseVersion"], "sourceSha": source["source"]["sha"],
                "sourceArtifacts": source_identity["components"], "configuration": config,
                "secretContractSha256": secret_contract, "migration": migration,
                "result": "PASS", "checks": list(release.CANDIDATE_CHECKS),
            }
        finally:
            cleanup_fixture(root)


def validate_candidate(directory, identity, inventory, version, manifest_sha):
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
            docker(["pull", "--platform", release.PLATFORM, image], stage="Candidate immutable image pull failed.")
        for image in inventory["images"].values():
            revision = docker(["image", "inspect", "--format",
                               '{{index .Config.Labels "org.opencontainers.image.revision"}}', image],
                              stage="Cannot inspect candidate revision label.")
            release.require(revision == identity["source"]["sha"], "Candidate application image revision mismatch.")
        key = Path(key_path) / "identity"
        deploy.run_command(["age-keygen", "-o", str(key)], cwd=Path(key_path))
        return isolated_transition(
            work, source_dir, source, raw, target_dir, candidate, key, config, inventory,
        )


def record_candidate(directory, identity, version, manifest_sha):
    inventory = release.read_json(directory / "inventory.json")
    result = validate_candidate(directory, identity, inventory, version, manifest_sha)
    with tempfile.TemporaryDirectory(prefix=".candidate-evidence-", dir=directory) as temporary:
        staged = Path(temporary)
        name = inventory["compatibilityReport"]["asset"]
        report_path = staged / name
        release.write_json(report_path, release.compatibility_report(identity, inventory, [result]))
        inventory["compatibilityReport"]["sha256"] = release.file_sha256(report_path)
        release.compatibility_from_report(staged, inventory, identity)
        release.write_json(staged / "inventory.json", inventory)
        # If interrupted between replacements, no report matches the inventory
        # and the subsequent attestation step refuses it.
        report_path.replace(directory / name)
        (staged / "inventory.json").replace(directory / "inventory.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manager_entrypoint", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("source_version")
    parser.add_argument("source_manifest_sha256")
    args = parser.parse_args()
    release.require(args.manager_entrypoint.resolve() == STANDALONE / "deploy.py",
                    "Candidate requires the exact deployment-manager entrypoint for inherited lock ownership.")
    record_candidate(args.directory.resolve(), release.release_identity(), args.source_version,
                     args.source_manifest_sha256)


if __name__ == "__main__":
    try:
        main()
    except (release.ReleaseError, deploy.DeploymentBlocked, deploy.maintenance.MaintenanceError) as error:
        sys.exit(f"Candidate validation blocked: {error}")
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError, subprocess.TimeoutExpired):
        sys.exit("Candidate validation blocked: required isolation, artifact or observation unavailable.")
