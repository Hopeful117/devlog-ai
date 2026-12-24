#!/usr/bin/env python3
"""Streaming, age-encrypted backup and isolated recovery for standalone installs."""

from __future__ import annotations

from typing import NoReturn

import argparse
import ctypes
import datetime as dt
from contextlib import contextmanager
import hashlib
import importlib.util
import io
import json
import mmap
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid


import sys  # installed manager directories stay immutable: no bytecode is written beside them
sys.dont_write_bytecode = True
FORMAT_VERSION = 1
MIN_AGE = (1, 2, 1)
AGE_SYSTEM_DIRS = (Path("/usr/local/bin"), Path("/usr/bin"), Path("/bin"))
VOLUME_NAMES = ("postgres-data", "ai-data", "core-workspaces", "keycloak-data")
CHUNK = 1024 * 1024


class RecoveryError(Exception):
    pass


def fail(message: str) -> "NoReturn":
    raise RecoveryError(message)


def run_checked(argv: list[str], *, stdin=None, stdout=None, stderr=subprocess.PIPE):
    try:
        result = subprocess.run(argv, stdin=stdin, stdout=stdout, stderr=stderr, check=False)
    except OSError:
        fail(f"required recovery command is unavailable: {Path(argv[0]).name}")
    if result.returncode:
        # Never relay subprocess diagnostics: they may contain credentials or paths.
        fail(f"recovery command failed: {Path(argv[0]).name}")
    return result


def persistent_executable(name: str, search_dirs=None, expected_uid=0) -> str:
    """Resolve a root-managed executable only from durable system directories."""
    if search_dirs is None:
        search_dirs = AGE_SYSTEM_DIRS
    for directory in search_dirs:
        root = Path(directory)
        try:
            try:
                root = root.resolve(strict=True)
            except FileNotFoundError:
                continue
            candidate = Path(directory) / name
            if not candidate.exists() and not candidate.is_symlink():
                continue
            executable = candidate.resolve(strict=True)
            executable.relative_to(root)
            info = executable.stat()
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != expected_uid
                    or info.st_mode & 0o022 or not os.access(executable, os.X_OK)):
                fail(f"persistent {name} must be a root-owned, non-writable executable: {executable}")
            parent = executable.parent
            while True:
                parent_info = parent.stat()
                if parent_info.st_uid != expected_uid or parent_info.st_mode & 0o022:
                    fail(f"persistent {name} is inside an untrusted system directory: {parent} "
                         f"(owner uid {parent_info.st_uid}, mode {oct(parent_info.st_mode & 0o777)}); "
                         "it must be root-owned and not group- or world-writable")
                if parent == root:
                    break
                parent = parent.parent
                parent.relative_to(root)
            return str(executable)
        except (OSError, ValueError):
            fail(f"persistent {name} is missing, unsafe, or outside supported system paths")
    locations = ", ".join(str(Path(path)) for path in search_dirs)
    fail(f"persistent {name} is required; install it in a trusted system path ({locations})")


def age_keygen_binary(age: str | None = None) -> str:
    keygen = persistent_executable("age-keygen")
    if age is not None and Path(keygen).parent != Path(age).parent:
        fail("age and age-keygen must come from the same persistent installation")
    return keygen


def age_binary() -> str:
    executable = persistent_executable("age")
    age_keygen_binary(executable)
    try:
        output = subprocess.check_output(
            [executable, "--version"], stderr=subprocess.DEVNULL, timeout=10,
        ).decode().strip()
    except (OSError, subprocess.CalledProcessError, UnicodeDecodeError, subprocess.TimeoutExpired):
        fail("could not determine the age CLI version")
    match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", output)
    if not match or tuple(map(int, match.groups())) < MIN_AGE:
        fail("age v1.2.1 or later is required; no dependency was installed")
    return executable


def parse_recipient(path: Path) -> str:
    recipient = env_values(path).get("BACKUP_AGE_RECIPIENT", "").strip()
    if not re.fullmatch(r"age1[0-9a-z]{20,}", recipient):
        fail("configure BACKUP_AGE_RECIPIENT with the operator's native age public recipient")
    return recipient


@contextmanager
def secure_identity(identity: Path):
    if not identity.is_file() or identity.is_symlink():
        fail("the operator-supplied age identity is missing or unsafe")
    info = identity.stat()
    if info.st_mode & 0o077:
        fail("recovery identity permissions must be 0600 or stricter")
    if not Path("/dev/shm").is_dir():
        fail("memory-backed /dev/shm is unavailable; refusing persistent key staging")
    directory = Path(tempfile.mkdtemp(prefix="devlog-recovery-", dir="/dev/shm"))
    directory.chmod(0o700)
    target = directory / "identity"
    shutil.copyfile(identity, target)
    target.chmod(0o600)
    key_map = None
    lock_address = None
    try:
        if target.stat().st_size == 0:
            fail("operator-supplied age identity is empty")
        with target.open("r+b") as identity_stream:
            key_map = mmap.mmap(identity_stream.fileno(), 0)
        lock_address = ctypes.addressof(ctypes.c_char.from_buffer(key_map))
        if ctypes.CDLL(None, use_errno=True).mlock(
                ctypes.c_void_p(lock_address), ctypes.c_size_t(len(key_map))) != 0:
            fail("could not lock the recovery identity in memory; refusing swap-exposed key access")
        keygen = age_keygen_binary(age_binary())
        public = subprocess.check_output([keygen, "-y", str(target)],
                                         stderr=subprocess.DEVNULL, timeout=15).decode().strip()
        yield directory, target, public
    finally:
        if key_map is not None:
            if lock_address is not None:
                ctypes.CDLL(None, use_errno=True).munlock(
                    ctypes.c_void_p(lock_address), ctypes.c_size_t(len(key_map)))
            key_map.close()
        try:
            target.unlink(missing_ok=True)
            directory.rmdir()
        except OSError:
            fail("temporary recovery identity cleanup failed")


def volume_command(volume: str, image: str) -> list[str]:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", volume):
        fail("installation volume name is invalid")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/@-]{0,255}", image):
        fail("pinned PostgreSQL helper image is invalid")
    return [
        "docker", "run", "--pull=never", "--rm", "--network", "none", "--user", "0:0",
        "--mount", f"type=volume,source={volume},target=/source,readonly",
        "--entrypoint", "tar", image, "--create", "--file=-", "--directory=/source",
        "--numeric-owner", "--sort=name", "--hard-dereference", "--mtime=@0",
        "--owner=0", "--group=0", "--format=pax", "--pax-option=delete=atime,delete=ctime", ".",
    ]


def volume_size(volume: str, image: str) -> int:
    command = [
        "docker", "run", "--pull=never", "--rm", "--network", "none", "--user", "0:0",
        "--mount", f"type=volume,source={volume},target=/source,readonly",
        "--entrypoint", "du", image, "--apparent-size", "--bytes", "--summarize", "/source",
    ]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            check=False)
    if result.returncode:
        fail("could not measure persistent-volume capacity before quiescence")
    match = re.match(rb"(\d+)\s+", result.stdout)
    if not match:
        fail("persistent-volume capacity result is invalid")
    return int(match.group(1))


def stream_command(argv: list[str]) -> tuple[int, str]:
    """Run a bounded-output command, hashing its stdout without staging it."""
    digest = hashlib.sha256()
    size = 0
    try:
        process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        fail(f"required snapshot command is unavailable: {Path(argv[0]).name}")
    assert process.stdout is not None
    while True:
        block = process.stdout.read(CHUNK)
        if not block:
            break
        digest.update(block)
        size += len(block)
    process.stdout.close()
    if process.wait():
        fail(f"snapshot stream failed: {Path(argv[0]).name}")
    return size, digest.hexdigest()


def stream_into_tar(archive: tarfile.TarFile, info: tarfile.TarInfo,
                   argv: list[str], expected_digest: str) -> None:
    try:
        process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        fail(f"required snapshot command is unavailable: {Path(argv[0]).name}")
    assert process.stdout is not None

    class VerifiedReader:
        def __init__(self):
            self.remaining = info.size
            self.digest = hashlib.sha256()

        def read(self, size=-1):
            if self.remaining == 0:
                return b""
            block = process.stdout.read(min(size if size >= 0 else CHUNK, self.remaining))
            self.remaining -= len(block)
            self.digest.update(block)
            return block

    reader = VerifiedReader()
    try:
        archive.addfile(info, reader)
        extra = process.stdout.read(1)
        status = process.wait()
        if (reader.remaining != 0 or extra or status != 0
                or reader.digest.hexdigest() != expected_digest):
            fail("persistent volume changed between snapshot verification and encryption")
    except Exception:
        if process.poll() is None:
            process.kill()
            process.wait()
        raise
    finally:
        process.stdout.close()


def validate_postgres_volume(volume: str, image: str):
    command = [
        "docker", "run", "--pull=never", "--rm", "--network", "none", "--user", "0:0",
        "--mount", f"type=volume,source={volume},target=/source,readonly",
        "--entrypoint", "pg_controldata", image, "/source",
    ]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            check=False)
    if result.returncode or b"Database cluster state:" not in result.stdout:
        fail("stopped PostgreSQL cluster control data is unreadable")
    if b"shut down" not in result.stdout.lower():
        fail("PostgreSQL volume was not cleanly shut down; refusing inconsistent backup")


AI_STORE_CHECK = r"""
import base64, sqlite3
from pathlib import Path
from app.security.credential_store import EncryptedCredentialStore

root = Path("/data")
key = Path("/run/secrets/credential-key").read_text().strip()
for name in ("ai-bindings.sqlite3", "ai-credentials.sqlite3", "ai-oauth.sqlite3"):
    path = root / name
    if not path.is_file():
        raise SystemExit(11)
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit(12)
        if name == "ai-credentials.sqlite3":
            tables = {row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            if "provider_credentials" in tables:
                rows = list(connection.execute(
                    "SELECT handle, provider FROM provider_credentials"))
            else:
                rows = []
    finally:
        connection.close()

store = object.__new__(EncryptedCredentialStore)
store._key = base64.urlsafe_b64decode(key.encode("ascii"))
store._path = str(root / "ai-credentials.sqlite3")
for handle, provider in rows:
    store.get(handle, provider)
print("AI_STORE_VERIFIED:" + str(len(rows)))
"""


def validate_ai_volume(volume: str, image: str, key_path: Path):
    command = [
        "docker", "run", "--pull=never", "--rm", "--network", "none", "--user", "0:0",
        "--mount", f"type=volume,source={volume},target=/data,readonly",
        "--mount", f"type=bind,source={key_path},target=/run/secrets/credential-key,readonly",
        "--entrypoint", "python", image, "-c", AI_STORE_CHECK,
    ]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            check=False)
    if result.returncode or not re.fullmatch(rb"AI_STORE_VERIFIED:\d+\s*", result.stdout):
        fail("AI Engine SQLite integrity or stored-credential decryptability check failed")


def installation_files(root: Path, destination: Path) -> list[tuple[str, Path]]:
    entries: list[tuple[str, Path]] = []
    excluded = destination.resolve(strict=False)
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if path.resolve(strict=False) == excluded or excluded in path.resolve(strict=False).parents:
            continue
        if relative.as_posix() in {
            ".standalone-maintenance.lock",
            ".standalone-operation.json",
            ".fresh-cutover.lock",
            ".fresh-cutover.json",
            ".fresh-cutover-target.json",
            ".compose-project",
        }:
            continue
        if ".git" in relative.parts:
            continue
        mode = path.lstat().st_mode
        if stat.S_ISDIR(mode):
            continue
        if not stat.S_ISREG(mode):
            fail(f"installation contains an unsupported filesystem object: {relative.as_posix()}")
        if relative.parts[0] in {"postgres-data", "ai-data", "core-workspaces", "keycloak-data"}:
            fail("installation paths collide with reserved recovery payload names")
        entries.append((f"installation/{relative.as_posix()}", path))
    for required in (".env", ".project", "secrets/postgres-bootstrap",
                     "secrets/devlog-db", "secrets/keycloak-db",
                     "secrets/keycloak-admin", "secrets/devlog-service-auth",
                     "secrets/devlog-credential-encryption", "compose.yaml"):
        if not (root / required).is_file():
            fail(f"required installation input is missing: {required}")
    return entries


def digest_file(path: Path) -> tuple[int, str]:
    before = path.stat()
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while block := stream.read(CHUNK):
            size += len(block)
            digest.update(block)
    after = path.stat()
    if (before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_ino, after.st_size, after.st_mtime_ns):
        fail("an installation file changed during backup preflight")
    return size, digest.hexdigest()


def env_values(path: Path) -> dict[str, str]:
    return parse_env(path.read_text(encoding="utf-8"))


def effective_release_values(root: Path) -> dict[str, str]:
    values = env_values(root / ".env")
    selector = root / ".active-release"
    if not selector.exists():
        return values
    if selector.is_symlink() or not selector.is_file():
        fail("active release selector is unsafe")
    digest = selector.read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        fail("active release selector is malformed")
    manifest_path = root / "releases" / digest / "release-manifest.json"
    if (manifest_path.is_symlink() or not manifest_path.is_file()
            or hashlib.sha256(manifest_path.read_bytes()).hexdigest() != digest):
        fail("active release manifest is missing or changed")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        images = manifest["artifacts"]["images"]
        infrastructure = manifest["infrastructure"]["images"]
        development_marker = root / ".active-development-target.json"
        if development_marker.exists() or development_marker.is_symlink():
            development = development_image_references(root, digest, manifest, development_marker)
            images = {**images, **development}
        values.update({
            "CORE_IMAGE": images["core"],
            "AI_ENGINE_IMAGE": images["ai-engine"],
            "FRONTEND_IMAGE": images["frontend"],
            "POSTGRES_IMAGE": infrastructure["postgres"]["image"],
            "KEYCLOAK_IMAGE": infrastructure["keycloak"]["image"],
        })
    except (OSError, ValueError, KeyError, TypeError):
        fail("active release image identities are unavailable")
    return values


def transition_receipt(raw, installation, marker):
    """Validate historical activation evidence without restoring a live operation."""
    spec = importlib.util.spec_from_file_location(
        "devlog_backup_maintenance", Path(__file__).with_name("maintenance.py"))
    maintenance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(maintenance)
    try:
        record = json.loads(raw)
        maintenance.validate_record_identity(installation, record)
        target = record["target"]
        distribution = target["distribution"]
        if (record["lastProvenStage"] != "VERIFIED" or record["outcome"] != "SUCCEEDED"
                or record["sourceUpdatePermit"]["state"] != "CONSUMED"
                or not record.get("verifiedContainers")
                or target["manifestSha256"] != marker["releaseManifestSha256"]
                or distribution["installationScope"] != "ONE_TIME_SOURCE_UPDATE"
                or any(distribution[key] != marker[key] for key in
                       ("installationScope", "candidateManifestSha256", "operationsManifestSha256", "channel"))
                or raw != (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode()):
            raise ValueError
        return record
    except (ValueError, KeyError, TypeError, maintenance.MaintenanceError):
        fail("one-time source activation evidence is invalid")


def validate_development_scope(marker, installation, policy_bytes, receipt_bytes):
    if marker["installationScope"] == "ONE_TIME_SOURCE_UPDATE":
        transition_receipt(receipt_bytes, installation, marker)
        if policy_bytes is None:
            return
        # A released destination may have been separately designated after
        # reconstruction. That does not change how the original image arrived.
        expected = "PERMANENT_PERSONAL"
    else:
        expected = marker["installationScope"]
    try:
        policy = json.loads(policy_bytes or b"")
    except ValueError:
        fail("Development installation policy is malformed or unavailable")
    if (expected not in {"PERMANENT_PERSONAL", "DISPOSABLE"}
            or type(policy) is not dict or set(policy) != {"schemaVersion", "enabled", "scope"}
            or policy["schemaVersion"] != 1 or policy["enabled"] is not True or policy["scope"] != expected):
        fail("Development installation policy differs from the active target")


def development_image_references(root: Path, release_digest: str, release: dict,
                                 marker_path: Path) -> dict[str, str]:
    """Resolve backup/runtime image names only from retained, identity-bound Development evidence."""
    if marker_path.is_symlink() or not marker_path.is_file() or marker_path.stat().st_size > 4096:
        fail("active Development target marker is unsafe")
    try:
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        fail("active Development target marker is malformed")
    if (type(marker) is not dict or set(marker) != {
            "schemaVersion", "channel", "candidateManifestSha256",
            "releaseManifestSha256", "operationsManifestSha256", "installationScope",
        } or marker["schemaVersion"] != 1 or marker["channel"] != "DEVELOPMENT"
            or marker["releaseManifestSha256"] != release_digest
            or marker["installationScope"] not in {"DISPOSABLE", "PERMANENT_PERSONAL", "ONE_TIME_SOURCE_UPDATE"}
            or not re.fullmatch(r"[0-9a-f]{64}", str(marker["candidateManifestSha256"]))
            or not re.fullmatch(r"[0-9a-f]{64}", str(marker["operationsManifestSha256"]))):
        fail("active Development target identity is inconsistent")
    policy_path = root / ".development-policy.json"
    receipt = root / ".source-update-receipt.json"
    transitional = marker["installationScope"] == "ONE_TIME_SOURCE_UPDATE"
    if policy_path.is_symlink() or (transitional and (receipt.is_symlink() or not receipt.is_file()
            or (policy_path.exists() and not (root / ".compose-project").is_file()))):
        fail("unsafe Development designation or missing transition receipt")
    validate_development_scope(marker, (root / ".project").read_text().strip() if transitional else None,
                               policy_path.read_bytes() if policy_path.exists() else None,
                               receipt.read_bytes() if transitional else None)
    retained = root / "development-candidates" / marker["candidateManifestSha256"]
    candidate_path = retained / "candidate-manifest.json"
    release_path = retained / "releaseManifest.artifact"
    evidence_path = retained / "verification-evidence.json"
    for path in (candidate_path, release_path, evidence_path):
        if path.is_symlink() or not path.is_file():
            fail("active Development recovery evidence is incomplete")
    candidate_raw = candidate_path.read_bytes()
    release_raw = release_path.read_bytes()
    if (hashlib.sha256(candidate_raw).hexdigest() != marker["candidateManifestSha256"]
            or hashlib.sha256(release_raw).hexdigest() != release_digest
            or release_raw != (root / "releases" / release_digest / "release-manifest.json").read_bytes()):
        fail("active Development manifests differ from their retained identities")
    try:
        candidate = json.loads(candidate_raw)
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        fail("active Development candidate evidence is malformed")
    canonical_candidate = (
        json.dumps(candidate, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    canonical_evidence = (
        json.dumps(evidence, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    if (type(candidate) is not dict or candidate.get("channel") != "DEVELOPMENT"
            or type(candidate.get("artifacts")) is not dict
            or candidate_raw != canonical_candidate
            or type(candidate.get("compatibility")) is not dict
            or candidate["compatibility"].get("evidenceSha256")
            != candidate["artifacts"].get("compatibilityReport", {}).get("digest")
            or not re.fullmatch(
                r"sha256:[0-9a-f]{64}",
                str(candidate["compatibility"].get("predecessorManifestSha256", "")),
            )
            or type(evidence) is not dict
            or evidence.get("candidateManifestSha256") != "sha256:" + marker["candidateManifestSha256"]
            or type(evidence.get("attestations")) is not list
            or evidence_path.read_bytes() != canonical_evidence
            or [item.get("subject") for item in evidence["attestations"]
                if type(item) is dict] != [
                    "candidate-manifest", "payload", "core", "ai-engine", "frontend",
                ]):
        fail("active Development verification evidence is not bound to the candidate")
    result = {}
    for component in ("core", "ai-engine", "frontend"):
        artifact = candidate["artifacts"].get(component)
        inner = release.get("artifacts", {}).get("images", {}).get(component)
        if (type(artifact) is not dict or type(artifact.get("digest")) is not str
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", artifact["digest"])
                or artifact["digest"] != inner.rsplit("@", 1)[-1]
                or artifact.get("reference")
                != f"ghcr.io/hopeful117/devlog-ai-development-{component}@{artifact['digest']}"):
            fail("active Development component image identity is inconsistent")
        result[component] = artifact["reference"]
    for name in ("mcp", "standalone", "deploymentManager", "compatibilityReport", "releaseManifest"):
        artifact = candidate["artifacts"].get(name)
        path = retained / f"{name}.artifact"
        if (type(artifact) is not dict or path.is_symlink() or not path.is_file()
                or hashlib.sha256(path.read_bytes()).hexdigest()
                != str(artifact.get("digest", "")).removeprefix("sha256:")):
            fail("active Development recovery artifact is missing or changed")
    return result


def parse_env(contents: str) -> dict[str, str]:
    result = {}
    for line in contents.splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        result[key] = value
    return result


def backup_compose_project(root: Path, installation: str) -> str:
    if not any(os.path.lexists(root / name) for name in (".compose-project", ".fresh-cutover-target.json")):
        return installation
    spec = importlib.util.spec_from_file_location(
        "devlog_recovery_runtime", Path(__file__).with_name("runtime_identity.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        record = module.released_binding(root, installation, verify_volumes=True)
    except module.RuntimeIdentityError as error:
        fail(str(error))
    return record["project"]


def check_backup_guard(root, fd):
    if not str(fd).isdecimal():
        fail("backup requires a held installation lock; use backup.sh")
    check = subprocess.run(
        [sys.executable, "-I", "-B", str(root / "maintenance.py"), "backup-guard", str(root), "--fd", str(fd)],
        pass_fds=(int(fd),), stdout=subprocess.DEVNULL, check=False,
    )
    if check.returncode:
        fail("installation maintenance guard refused backup at the current stage")


def backup(args):
    age = age_binary()
    root = Path(args.installation).resolve(strict=True)
    destination = Path(args.output).resolve(strict=False)
    if not root.is_dir() or root == destination or root in destination.parents:
        fail("backup destination must be outside the installation directory")
    if destination.exists() or destination.is_symlink():
        fail("backup output already exists; refusing to overwrite")
    if not destination.parent.is_dir() or not os.access(destination.parent, os.W_OK):
        fail("backup parent must exist and be writable")
    recipient = parse_recipient(root / ".env")
    volumes = effective_release_values(root)
    project = (root / ".project").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}", project):
        fail("installation identity is invalid")
    runtime = backup_compose_project(root, project)
    volume_map = {name: f"{runtime}_{name}" for name in VOLUME_NAMES}
    for volume in volume_map.values():
        run_checked(["docker", "volume", "inspect", volume], stdout=subprocess.DEVNULL)
        result = subprocess.run(["docker", "ps", "-q", "--filter", f"volume={volume}"],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
        if result.returncode or result.stdout.strip():
            fail("a running container still references an installation data volume")
    capture_started = dt.datetime.now(dt.timezone.utc).isoformat()
    files = installation_files(root, destination)
    identity_context = secure_identity(Path(args.identity))
    identity_dir, identity_path, identity_recipient = identity_context.__enter__()
    if recipient != identity_recipient:
        identity_context.__exit__(None, None, None)
        fail("recovery identity does not match the configured age recipient")
    items = []
    try:
        validate_postgres_volume(volume_map["postgres-data"], volumes["POSTGRES_IMAGE"])
        validate_ai_volume(volume_map["ai-data"], volumes["AI_ENGINE_IMAGE"],
                           root / "secrets/devlog-credential-encryption")
        for name, path in files:
            size, digest = digest_file(path)
            items.append({"path": name, "size": size, "sha256": digest, "kind": "file",
                          "mode": stat.S_IMODE(path.stat().st_mode)})
        helper_image = volumes.get("POSTGRES_IMAGE")
        if not helper_image:
            fail("the pinned PostgreSQL image is required for offline volume snapshots")
        for logical, volume in volume_map.items():
            command = volume_command(volume, helper_image)
            size, digest = stream_command(command)
            items.append({"path": f"volumes/{logical}.tar", "size": size,
                          "sha256": digest, "kind": "docker-volume-tar", "mode": 0o600})
        manifest = {
            "schemaVersion": FORMAT_VERSION,
            "backupSetId": str(uuid.uuid4()),
            "installationId": project,
            "release": {key: value for key, value in volumes.items()
                        if key.endswith("_IMAGE") and value},
            "platform": "linux/amd64",
            "ageVersion": subprocess.check_output([age, "--version"]).decode().strip(),
            "consistency": {
                "mode": "all-compose-services-stopped; PostgreSQL cleanly stopped",
                "startedAt": capture_started,
                "writersVerifiedStopped": True,
            },
            "payloads": items,
        }
        destination.parent.mkdir(parents=True, exist_ok=True)
        partial = destination.parent / f".{destination.name}.{uuid.uuid4().hex}.partial"
        fd = os.open(partial, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            with os.fdopen(fd, "wb") as output:
                encrypt = subprocess.Popen([age, "--encrypt", "--recipient", recipient],
                                           stdin=subprocess.PIPE, stdout=output,
                                           stderr=subprocess.DEVNULL)
                try:
                    assert encrypt.stdin is not None
                    with tarfile.open(fileobj=encrypt.stdin, mode="w|") as archive:
                        for item in items:
                            info = tarfile.TarInfo(item["path"])
                            info.size = item["size"]
                            info.mode = item["mode"]
                            info.mtime = 0
                            if item["kind"] == "file":
                                local = root / item["path"].removeprefix("installation/")
                                with local.open("rb") as stream:
                                    archive.addfile(info, stream)
                            else:
                                source_name = item["path"].removeprefix("volumes/").removesuffix(".tar")
                                stream_into_tar(
                                    archive, info,
                                    volume_command(volume_map[source_name], helper_image),
                                    item["sha256"])
                        completed = dt.datetime.now(dt.timezone.utc).isoformat()
                        manifest["createdAt"] = completed
                        manifest["consistency"]["completedAt"] = completed
                        manifest_bytes = (
                            json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n"
                        ).encode()
                        info = tarfile.TarInfo("manifest.json")
                        info.size = len(manifest_bytes)
                        info.mode = 0o600
                        info.mtime = 0
                        archive.addfile(info, io.BytesIO(manifest_bytes))
                    encrypt.stdin.close()
                except Exception:
                    if encrypt.stdin is not None and not encrypt.stdin.closed:
                        try:
                            encrypt.stdin.close()
                        except OSError:
                            pass
                    if encrypt.poll() is None:
                        encrypt.kill()
                    encrypt.wait()
                    raise
                finally:
                    if encrypt.stdin is not None and not encrypt.stdin.closed:
                        encrypt.stdin.close()
                if encrypt.wait():
                    fail("age encryption failed; no backup was published")
                output.flush()
                os.fsync(output.fileno())
            verified = verify_file(partial, identity_path)
            assert_restore_inventory(verified)
            os.link(partial, destination)
            partial.unlink()
            directory_fd = os.open(destination.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except Exception:
            partial.unlink(missing_ok=True)
            raise
        print(json.dumps({"result": "VERIFIED", "backupSetId": manifest["backupSetId"],
                          "backup": str(destination), "payloadCount": len(items)}))
    finally:
        identity_context.__exit__(None, None, None)


def require_update_prerequisites() -> str:
    """Environmental contract shared by the backup preflight and the early candidate gate.

    Returns the trusted age executable. Each check fails closed with an actionable reason.
    """
    age = age_binary()
    age_keygen_binary(age)
    if not Path("/dev/shm").is_dir() or not os.access("/dev/shm", os.W_OK):
        fail("memory-backed /dev/shm is unavailable or not writable; refusing persistent key staging")
    for tool in ("docker", "tar"):
        if not shutil.which(tool):
            fail(f"{tool} is required on the host and must be on PATH")
    try:
        daemon = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        fail("the Docker daemon could not be queried; check that Docker is running")
    if daemon.returncode or not daemon.stdout.strip():
        fail("the Docker daemon is not reachable; start Docker and retry")
    compose = subprocess.run(["docker", "compose", "version", "--short"],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             timeout=30, check=False)
    version = compose_version(compose.stdout)
    if compose.returncode or version is None or version < (2, 0, 0):
        fail("Docker Compose v2 or later is required on the host (docker compose version)")
    return age


def compose_version(output: bytes) -> tuple[int, int, int] | None:
    """Parse `docker compose version --short` output; any major version 2 or later is accepted."""
    match = re.match(rb"v?(\d+)\.(\d+)\.(\d+)", output.strip())
    return tuple(int(part) for part in match.groups()) if match else None


def preflight(args):
    age = require_update_prerequisites()
    root = Path(args.installation).resolve(strict=True)
    destination = Path(args.output).resolve(strict=False)
    if not root.is_dir() or root == destination or root in destination.parents:
        fail("backup destination must be outside the installation directory")
    if destination.exists() or destination.is_symlink():
        fail("backup output already exists; refusing to overwrite")
    if not destination.parent.is_dir() or not os.access(destination.parent, os.W_OK):
        fail("backup parent must exist and be writable")
    info = os.statvfs("/dev/shm")
    required = Path(args.identity).stat().st_size + 1024 * 1024
    if info.f_bavail * info.f_frsize < required:
        fail("insufficient protected memory-backed scratch for the recovery identity")
    recipient = parse_recipient(root / ".env")
    with secure_identity(Path(args.identity)) as (_, _, identity_recipient):
        if identity_recipient != recipient:
            fail("recovery identity does not match the configured age recipient")
    values = effective_release_values(root)
    helper_image = values.get("POSTGRES_IMAGE")
    if not helper_image:
        fail("the pinned PostgreSQL helper image is not configured")
    installation = (root / ".project").read_text(encoding="utf-8").strip()
    project = backup_compose_project(root, installation)
    for logical in VOLUME_NAMES:
        run_checked(["docker", "volume", "inspect", f"{project}_{logical}"],
                    stdout=subprocess.DEVNULL)
    run_checked(["docker", "image", "inspect", helper_image], stdout=subprocess.DEVNULL)
    run_checked(["docker", "run", "--pull=never", "--rm", "--network", "none",
                 "--user", "0:0", "--entrypoint", "tar", helper_image, "--version"],
                stdout=subprocess.DEVNULL)
    run_checked(["docker", "run", "--pull=never", "--rm", "--network", "none",
                 "--user", "0:0", "--entrypoint", "pg_controldata", helper_image, "--version"],
                stdout=subprocess.DEVNULL)
    run_checked(["docker", "run", "--pull=never", "--rm", "--network", "none",
                 "--user", "0:0", "--entrypoint", "du", helper_image, "--version"],
                stdout=subprocess.DEVNULL)
    ai_image = values.get("AI_ENGINE_IMAGE")
    if not ai_image:
        fail("the exact AI Engine image is not configured")
    run_checked(["docker", "image", "inspect", ai_image], stdout=subprocess.DEVNULL)
    required_disk = sum(volume_size(f"{project}_{logical}", helper_image)
                        for logical in VOLUME_NAMES)
    required_disk += sum(path.stat().st_size for _, path in installation_files(root, destination))
    required_disk = int(required_disk * 1.05) + 16 * 1024 * 1024
    disk = os.statvfs(destination.parent)
    if disk.f_bavail * disk.f_frsize < required_disk:
        fail("insufficient destination filesystem capacity for a streaming encrypted backup")
    return {"ageVersion": subprocess.check_output([age, "--version"]).decode().strip(),
            "identity": "MATCHED", "scratch": "AVAILABLE"}


def safe_member(name: str) -> bool:
    path = PurePosixPath(name)
    return (not path.is_absolute() and ".." not in path.parts and "\\" not in name
            and str(path) == name and name not in {"", "."})


class HashingReader:
    def __init__(self, stream):
        self.stream = stream
        self.digest = hashlib.sha256()
        self.size = 0

    def read(self, size=-1):
        block = self.stream.read(size)
        if block:
            self.size += len(block)
            self.digest.update(block)
        return block


MAX_VOLUME_DEPTH = 256


def drain_member(reader):
    """Consume the rest of a tar member.

    Tar validators stop at the end-of-archive marker and leave the stream's
    trailing padding unread. Size and digest accounting is only sound after the
    member has been drained to EOF, so every tar member consumer calls this.
    """
    while reader.read(CHUNK):
        pass
    return reader


def validate_volume_stream(source):
    """Validate a `tar --sort=name` volume stream without buffering its names.

    GNU tar emits depth-first: each directory is followed by its subtree, and
    siblings appear in name order. The check therefore tracks only the chain of
    open directories (bounded by MAX_VOLUME_DEPTH) and the last sibling name at
    each level. A duplicate or out-of-order sibling, a path whose parent is not
    open, or an escaping path fails closed.
    """
    open_directories = [("", None)]  # (directory path, last sibling leaf name)
    try:
        with tarfile.open(fileobj=source, mode="r|") as inner:
            for item in inner:
                name = item.name
                while name.startswith("./"):
                    name = name[2:]
                name = str(PurePosixPath(name))
                if name in ("", "."):
                    continue
                if not safe_member(name):
                    fail("volume snapshot contains an unsafe path")
                if not (item.isfile() or item.isdir() or item.issym()):
                    fail("volume snapshot contains an unsupported filesystem object")
                parent, _, leaf = name.rpartition("/")
                while open_directories[-1][0] != parent:
                    if len(open_directories) == 1:
                        fail("volume snapshot contains an unordered path")
                    open_directories.pop()
                frame_path, last_leaf = open_directories[-1]
                if last_leaf is not None and leaf <= last_leaf:
                    fail("volume snapshot contains a duplicate or unordered path")
                open_directories[-1] = (frame_path, leaf)
                if item.isdir():
                    if len(open_directories) > MAX_VOLUME_DEPTH:
                        fail("volume snapshot is nested too deeply")
                    open_directories.append((name, None))
                if item.issym():
                    target = PurePosixPath(name).parent.joinpath(item.linkname)
                    parts = []
                    if target.is_absolute():
                        fail("volume snapshot contains an absolute symbolic link")
                    for part in target.parts:
                        if part in ("", "."):
                            continue
                        if part == "..":
                            if not parts:
                                fail("volume snapshot contains an escaping symbolic link")
                            parts.pop()
                        else:
                            parts.append(part)
    except (tarfile.TarError, OSError):
        fail("volume snapshot archive is unreadable")
    while source.read(CHUNK):
        pass


def verify_manifest_end(archive):
    if archive.next() is not None:
        fail("manifest must be the final archive member")
    # Drain through the tar adapter on both passes: it can buffer part of
    # the final padding or trailing data ahead of the authenticated stream.
    while trailing := archive.fileobj.read(CHUNK):
        if any(trailing):
            fail("data follows the embedded manifest")


def read_and_verify_tar(stream):
    observed = []
    manifest = None
    try:
        with tarfile.open(fileobj=stream, mode="r|") as archive:
            for member in archive:
                if not safe_member(member.name) or not member.isfile():
                    fail("encrypted backup contains an unsafe archive member")
                payload = archive.extractfile(member)
                if payload is None:
                    fail("encrypted backup member is unreadable")
                if member.name == "manifest.json":
                    raw = payload.read(4 * 1024 * 1024 + 1)
                    if len(raw) > 4 * 1024 * 1024:
                        fail("embedded manifest exceeds its limit")
                    manifest = json.loads(raw, object_pairs_hook=unique_json_keys)
                    verify_manifest_end(archive)
                    break
                reader = HashingReader(payload)
                if member.name.startswith("volumes/") and member.name.endswith(".tar"):
                    validate_volume_stream(reader)
                drain_member(reader)
                observed.append({"path": member.name, "size": reader.size,
                                 "sha256": reader.digest.hexdigest(), "mode": member.mode & 0o777})
    except (tarfile.TarError, OSError, json.JSONDecodeError, KeyError, TypeError):
        fail("encrypted backup archive is incomplete or unreadable")
    if not isinstance(manifest, dict) or not isinstance(manifest.get("payloads"), list):
        fail("embedded manifest has an unsupported structure")
    if manifest.get("schemaVersion") != FORMAT_VERSION:
        fail("encrypted backup has no supported embedded manifest")
    if set(manifest) != {
            "schemaVersion", "backupSetId", "createdAt", "installationId",
            "release", "platform", "ageVersion", "consistency", "payloads"}:
        fail("embedded manifest has an unsupported structure")
    if (not isinstance(manifest["consistency"], dict)
            or not isinstance(manifest["release"], dict)
            or set(manifest["release"]) != {
                "CORE_IMAGE", "AI_ENGINE_IMAGE", "FRONTEND_IMAGE",
                "POSTGRES_IMAGE", "KEYCLOAK_IMAGE"}
            or any(not isinstance(image, str) or
                   not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/@-]{0,255}", image)
                   for image in manifest["release"].values())
            or not re.fullmatch(r"[0-9a-f-]{36}", str(manifest["backupSetId"]))
            or not re.fullmatch(r"devlog-[A-Za-z0-9_-]{1,60}", manifest["installationId"])
            or manifest["platform"] != "linux/amd64"
            or manifest["consistency"].get("writersVerifiedStopped") is not True):
        fail("embedded manifest identity or consistency attestation is invalid")
    try:
        expected = []
        seen = set()
        for item in manifest["payloads"]:
            if (not isinstance(item, dict)
                    or set(item) != {"path", "size", "sha256", "kind", "mode"}
                    or not safe_member(item["path"])
                    or not isinstance(item["size"], int) or item["size"] < 0
                    or not isinstance(item["mode"], int) or item["mode"] < 0
                    or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])
                    or item["kind"] not in {"file", "docker-volume-tar"}
                    or item["path"] in seen):
                fail("embedded manifest payload inventory is invalid")
            seen.add(item["path"])
            expected.append({key: item[key] for key in ("path", "size", "sha256", "mode")})
    except (KeyError, TypeError):
        fail("embedded manifest payload inventory is invalid")
    if observed != expected:
        fail("encrypted backup payload inventory or digest does not match its manifest")
    return manifest


def unique_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            fail("embedded manifest contains duplicate keys")
        result[key] = value
    return result


def decrypt_stream(path: Path, identity: Path):
    age = age_binary()
    process = subprocess.Popen([age, "--decrypt", "--identity", str(identity), str(path)],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    assert process.stdout is not None
    return process, process.stdout


def verify_file(path: Path, identity: Path):
    process, stream = decrypt_stream(path, identity)
    try:
        manifest = read_and_verify_tar(stream)
        # Force authenticated EOF; age returns success only after full input.
        while stream.read(CHUNK):
            fail("data follows the embedded manifest")
        stream.close()
        if process.wait():
            fail("authenticated decryption failed; check the recovery identity and backup integrity")
        return manifest
    except Exception:
        if process.poll() is None:
            process.kill()
            process.wait()
        stream.close()
        raise


def read_authenticated_member(path: Path, identity: Path, member_name: str,
                              expected_digest: str, limit: int = 1024 * 1024) -> bytes:
    process, stream = decrypt_stream(path, identity)
    found = None
    try:
        with tarfile.open(fileobj=stream, mode="r|") as archive:
            for member in archive:
                if not safe_member(member.name) or not member.isfile():
                    fail("encrypted backup contains an unsafe archive member")
                payload = archive.extractfile(member)
                if payload is None:
                    fail("encrypted backup member is unreadable")
                if member.name == member_name:
                    found = payload.read(limit + 1)
                    if len(found) > limit:
                        fail("protected installation configuration exceeds its size limit")
                    if hashlib.sha256(found).hexdigest() != expected_digest:
                        fail("protected installation configuration changed after preflight")
        while stream.read(CHUNK):
            pass
        stream.close()
        if process.wait():
            fail("authenticated configuration preflight failed")
    except Exception:
        if process.poll() is None:
            process.kill()
            process.wait()
        stream.close()
        raise
    if found is None:
        fail("required protected installation configuration is missing")
    return found


def validate_release_configuration(manifest: dict, protected_env: bytes,
                                   active_selector: bytes | None = None,
                                   active_manifest: bytes | None = None,
                                   active_development_marker: bytes | None = None,
                                   candidate_manifest: bytes | None = None,
                                   candidate_evidence: bytes | None = None,
                                   development_policy_bytes: bytes | None = None,
                                   receipt_bytes: bytes | None = None) -> None:
    try:
        configured_images = parse_env(protected_env.decode("utf-8"))
    except UnicodeDecodeError:
        fail("protected installation configuration is not valid UTF-8")
    if active_selector is None:
        if any(configured_images.get(key) != value
               for key, value in manifest["release"].items()):
            fail("backup release identity does not match its protected installation configuration")
        return
    try:
        digest = active_selector.decode("ascii").strip()
        if (not re.fullmatch(r"[0-9a-f]{64}", digest) or active_manifest is None
                or hashlib.sha256(active_manifest).hexdigest() != digest):
            fail("backup active release selector does not match its verified manifest")
        active = json.loads(active_manifest)
        expected = {
            "CORE_IMAGE": active["artifacts"]["images"]["core"],
            "AI_ENGINE_IMAGE": active["artifacts"]["images"]["ai-engine"],
            "FRONTEND_IMAGE": active["artifacts"]["images"]["frontend"],
            "POSTGRES_IMAGE": active["infrastructure"]["images"]["postgres"]["image"],
            "KEYCLOAK_IMAGE": active["infrastructure"]["images"]["keycloak"]["image"],
        }
        if active_development_marker is not None:
            marker = json.loads(active_development_marker)
            candidate = json.loads(candidate_manifest or b"")
            evidence = json.loads(candidate_evidence or b"")
            validate_development_scope(marker, manifest.get("installationId"), development_policy_bytes, receipt_bytes)
            canonical_candidate = (
                json.dumps(candidate, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n"
            ).encode()
            canonical_evidence = (
                json.dumps(evidence, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n"
            ).encode()
            if (type(marker) is not dict or marker.get("channel") != "DEVELOPMENT"
                    or marker.get("releaseManifestSha256") != digest
                    or not re.fullmatch(r"[0-9a-f]{64}",
                                        str(marker.get("operationsManifestSha256", "")))
                    or hashlib.sha256(candidate_manifest or b"").hexdigest()
                    != marker.get("candidateManifestSha256")
                    or candidate_manifest != canonical_candidate
                    or type(candidate) is not dict or candidate.get("channel") != "DEVELOPMENT"
                    or type(candidate.get("artifacts")) is not dict
                    or type(evidence) is not dict
                    or candidate_evidence != canonical_evidence
                    or evidence.get("candidateManifestSha256")
                    != "sha256:" + marker["candidateManifestSha256"]
                    or [item.get("subject") for item in evidence.get("attestations", [])
                        if type(item) is dict] != [
                            "candidate-manifest", "payload", "core", "ai-engine", "frontend",
                        ]):
                fail("backup Development candidate identity is inconsistent")
            for component in ("core", "ai-engine", "frontend"):
                artifact = candidate["artifacts"].get(component, {})
                inner_image = active["artifacts"]["images"][component]
                candidate_reference = (
                    f"ghcr.io/hopeful117/devlog-ai-development-{component}@"
                    f"{artifact.get('digest', '')}"
                )
                if (artifact.get("digest") != inner_image.rsplit("@", 1)[-1]
                        or artifact.get("reference") != candidate_reference
                        or not re.fullmatch(
                            r"sha256:[0-9a-f]{64}", str(artifact.get("digest", "")),
                        )):
                    fail("backup Development image subjects differ from the embedded release inventory")
                expected[f"{component.upper().replace('-', '_')}_IMAGE"] = artifact.get("reference")
    except (UnicodeDecodeError, ValueError, KeyError, TypeError):
        fail("backup active release identity is malformed")
    if any(manifest["release"].get(key) != value for key, value in expected.items()):
        fail("backup release identity does not match its active immutable release manifest")


def verify(args):
    age_binary()
    raw_path = Path(args.backup)
    if raw_path.is_symlink() or not raw_path.is_file():
        fail("backup set is not a regular file")
    path = raw_path.resolve(strict=True)
    with secure_identity(Path(args.identity)) as (directory, identity, _):
        manifest = verify_file(path, identity)
    assert_restore_inventory(manifest)
    retained = [
        item["sha256"]
        for item in manifest["payloads"]
        if item["path"] == f"installation/releases/{item['sha256']}/release-manifest.json"
    ]
    print(json.dumps({"result": "VERIFIED", "backupSetId": manifest["backupSetId"],
                      "payloadCount": len(manifest["payloads"]),
                      "installationId": manifest["installationId"],
                      "release": manifest["release"], "retainedReleaseManifests": retained}))


def compose_cli(root: Path, project: str, *args, recovery=True, input_bytes=None):
    env = os.environ.copy()
    env["DEVLOG_COMPOSE_PROJECT"] = project
    env["DEVLOG_RECOVERY_SAFE_MODE"] = "true" if recovery else "false"
    command = [str(root / "compose.sh"), *args]
    return subprocess.run(command, cwd=root, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, input=input_bytes, check=False)


def compose_failure(result):
    """Classify a small set of actionable Compose failures without relaying output."""
    output = (result.stdout or b"") + (result.stderr or b"")
    if b"all predefined address pools have been fully subnetted" in output:
        return "Docker has no available subnet in its default address pools"
    if b"failed to set up container networking: network " in output and b" not found" in output:
        return "a container refers to a Docker network that no longer exists"
    if b"fresh destination is closed pending its separate cutover" in output:
        return "the destination guard refused Compose at the current stage"
    if b"a valid held maintenance lock descriptor is required" in output:
        return "the installation guard could not verify the inherited maintenance lock"
    return f"Compose exited with status {result.returncode} (raw output withheld)"


RECOVERY_OVERRIDE = (
    "services:\n"
    "  frontend:\n"
    "    ports: !override []\n"
    "networks:\n"
    "  default:\n"
    "    internal: true\n"
)


def write_recovery_override(root: Path, contents=RECOVERY_OVERRIDE) -> None:
    """Write the isolated Compose override that every safe-mode startup requires."""
    (root / "recovery.override.yaml").write_text(contents, encoding="utf-8")
    (root / "recovery.override.yaml").chmod(0o600)


def bind_recovery_compose_project(root: Path, project: str) -> None:
    """Persist the isolated runtime Compose identity separately from the preserved application identity."""
    if not re.fullmatch(r"dlrestore-[0-9a-f]{16}", project):
        fail("isolated Compose project identity is malformed")
    path = root / ".compose-project"
    if path.is_symlink():
        fail("isolated Compose project binding is unsafe")
    if path.exists():
        info = path.stat(follow_symlinks=False)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) & 0o077):
            fail("isolated Compose project binding permissions are unsafe")
        try:
            retained = path.read_text(encoding="ascii").strip()
        except (OSError, UnicodeError):
            fail("retained Compose project binding is unreadable")
        if not re.fullmatch(r"dlrestore-[0-9a-f]{16}", retained):
            fail("retained Compose project binding is malformed")
        if retained != project:
            fail("retained Compose project binding belongs to a different destination")
        return
    temporary = root / f".compose-project.{uuid.uuid4().hex}.tmp"
    try:
        descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write((project + "\n").encode("ascii"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)


def prepare_restore_compose(root: Path, project: str, manifest: dict, *, override=RECOVERY_OVERRIDE):
    env_path = root / ".env"
    values = env_values(env_path)
    if "POSTGRES_IMAGE" not in values:
        fail("backup has no pinned PostgreSQL image")
    release_values = effective_release_values(root)
    if any(release_values.get(key) != value for key, value in manifest["release"].items()):
        fail("backup manifest release identity does not match protected installation configuration")
    values["INSTALL_ROOT"] = str(root)
    with env_path.open("w", encoding="utf-8") as stream:
        for key, value in values.items():
            stream.write(f"{key}={value}\n")
    write_recovery_override(root, override)
    created = compose_cli(root, project, "create", "--no-build", "--pull", "never")
    if created.returncode:
        fail(f"could not create isolated recovery containers: {compose_failure(created)}")


def extract_volume_member(payload, root: Path, project: str, name: str, fresh_source: bool = False):
    logical = PurePosixPath(name).name.removesuffix(".tar")
    if logical not in VOLUME_NAMES:
        fail("backup references an unsupported persistent volume")
    # Fresh-cluster restore: the physical PostgreSQL volume is only the logical-reconstruction source, so it
    # goes to a separate volume and the compose postgres-data volume stays empty for the release bootstrap.
    target_volume = f"{project}_{FRESH_SOURCE_VOLUME}" if fresh_source and logical == "postgres-data" \
        else f"{project}_{logical}"
    if fresh_source and logical == "postgres-data":
        # The source volume must be created by this extraction; a pre-existing volume is never reused.
        existing = subprocess.run(["docker", "volume", "inspect", target_volume], stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, check=False)
        if existing.returncode == 0:
            fail("fresh-cluster source volume already exists; refusing to reuse it")
    values = effective_release_values(root)
    image = values.get("POSTGRES_IMAGE", "")
    command = [
        "docker", "run", "--pull=never", "--rm", "--network", "none", "-i", "--user", "0:0",
        "--mount", f"type=volume,source={target_volume},target=/restore",
        "--entrypoint", "tar", image, "--extract", "--file=-", "--directory=/restore",
        "--numeric-owner", "--same-permissions",
    ]
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
    except OSError:
        fail("could not start isolated volume restore helper")
    assert process.stdin is not None
    try:
        while block := payload.read(CHUNK):
            process.stdin.write(block)
        process.stdin.close()
    except Exception:
        process.kill()
        process.wait()
        raise
    if process.wait():
        fail("isolated persistent-volume restore failed")



# A backup records every file as 0:0. The PostgreSQL image takes its volume back when it starts and Keycloak reads its
# own through group 0, but these two services run unprivileged and could only read what a restore left to root.
SERVICE_OWNED_VOLUMES = {"ai-data": "AI_ENGINE_IMAGE", "core-workspaces": "CORE_IMAGE"}


def return_volumes_to_services(root: Path, project: str) -> dict[str, str]:
    """Give each unprivileged service its restored files back, under the account its own image declares."""
    values = effective_release_values(root)
    isolated = ["docker", "run", "--pull=never", "--rm", "--network", "none"]

    def run(command):
        return subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, check=False)

    owners = {}
    for logical, image_key in SERVICE_OWNED_VOLUMES.items():
        image = values.get(image_key, "")
        mount = f"type=volume,source={project}_{logical},target=/restore"
        account = run([*isolated, "--entrypoint", "sh", image, "-c", 'echo "$(id -u):$(id -g)"'])
        owner = account.stdout.decode("ascii", "replace").strip()
        if account.returncode or not re.fullmatch(r"[1-9]\d*:[1-9]\d*", owner):
            fail(f"the service account of the restored {logical} volume could not be established")
        changed = run([*isolated, "--user", "0:0", "--mount", mount, "--entrypoint", "chown",
                       values["POSTGRES_IMAGE"], "-R", "-h", owner, "/restore"])
        # Observed by the service's own account: nothing may be left to another owner or be out of its reach.
        uid, gid = owner.split(":")
        remaining = run([*isolated, "--mount", mount + ",readonly", "--entrypoint", "find", image, "/restore",
                         "(", "!", "-uid", uid, "-o", "!", "-gid", gid, ")", "-print", "-quit"])
        if changed.returncode or remaining.returncode or remaining.stdout.strip():
            fail(f"the restored {logical} volume could not be returned to its service")
        owners[logical] = owner
    return owners


def assert_restore_inventory(manifest):
    paths = {item["path"] for item in manifest["payloads"]}
    required = {
        "installation/.project", "installation/.env", "installation/compose.yaml",
        "installation/secrets/postgres-bootstrap", "installation/secrets/devlog-db",
        "installation/secrets/keycloak-db", "installation/secrets/keycloak-admin",
        "installation/secrets/devlog-service-auth",
        "installation/secrets/devlog-credential-encryption",
        *{f"volumes/{name}.tar" for name in VOLUME_NAMES},
    }
    if not required.issubset(paths):
        fail("backup set is incomplete; required persistence or configuration is missing")


def assert_isolated_destination(destination: Path):
    cursor = destination.parent
    while cursor != cursor.parent:
        if (cursor / ".git").exists():
            fail("restore destination must be outside source checkouts")
        cursor = cursor.parent
    active = subprocess.run(["docker", "ps", "-q"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, check=False)
    if active.returncode:
        fail("could not inspect running container mounts before restore")
    identifiers = active.stdout.decode().split()
    if not identifiers:
        return
    mounts = subprocess.run(["docker", "inspect", *identifiers],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
    if mounts.returncode:
        fail("could not verify destination isolation against running containers")
    try:
        records = json.loads(mounts.stdout)
        target = destination.resolve(strict=False)
        for record in records:
            for mount in record.get("Mounts", []):
                source = Path(mount.get("Source", "")).resolve(strict=False)
                if (target == source or source in target.parents or target in source.parents):
                    fail("restore destination collides with a running container's mounted data")
    except (UnicodeDecodeError, json.JSONDecodeError):
        fail("running container mount inventory is unreadable")


def recovery_credential_check(root: Path, project: str) -> tuple[bool, int]:
    script = r"""
import base64
import os
import sqlite3
from app.security.credential_store import EncryptedCredentialStore

root = "/data"
credential_path = root + "/ai-credentials.sqlite3"
store = object.__new__(EncryptedCredentialStore)
store._key = base64.urlsafe_b64decode(
    os.environ["DEVLOG_CREDENTIAL_ENCRYPTION_KEY"].encode("ascii"))
store._path = credential_path
credential_count = 0

for name in ("ai-bindings.sqlite3", "ai-credentials.sqlite3", "ai-oauth.sqlite3"):
    path = root + "/" + name
    connection = sqlite3.connect("file:" + path + "?mode=ro", uri=True)
    try:
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit(11)
        if name == "ai-credentials.sqlite3":
            tables = {row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            if "provider_credentials" in tables:
                for handle, provider in connection.execute(
                        "SELECT handle, provider FROM provider_credentials"):
                    store.get(handle, provider)
                    credential_count += 1
    finally:
        connection.close()

print("AI_STORES_VERIFIED:CREDENTIALS=" + str(credential_count))
"""
    result = compose_cli(root, project, "exec", "-T", "ai-engine", "python", "-c", script)
    if result.returncode:
        return False, 0
    match = re.search(rb"AI_STORES_VERIFIED:CREDENTIALS=(\d+)", result.stdout)
    return (match is not None, int(match.group(1)) if match else 0)


RESERVATION_TRIGGER = "reserve_standalone_first_project"


def verify_restored_installation_identity(root: Path, project: str, installation_id: str) -> str:
    """Story 0297: the restored database must carry exactly the backup's installation identity.

    Native and already-converged installations always have the identity row and the V106 reservation
    trigger together (V106 installs the trigger only when the identity exists). Therefore:
      - identity present: exactly one row, with the backup's installation id and the installation's
        configured issuer; anything else fails closed;
      - identity absent and reservation trigger present: the identity was lost; fails closed;
      - identity absent and reservation trigger absent: a historical pre-convergence backup. It is
        reported, never regenerated; convergence is an explicit operator step.
    Read-only: this function never writes to the restored database.
    """
    issuer = env_values(root / ".env").get("KEYCLOAK_ISSUER_URI", "")
    if not issuer:
        fail("restored installation issuer is not configured; identity cannot be verified")

    def query(sql: str) -> bytes:
        result = compose_cli(root, project, "exec", "-T", "postgres", "psql",
                             "-U", "devlog_bootstrap", "-d", "devlog_ai", "-Atc", sql)
        if result.returncode:
            fail("restored installation identity could not be read")
        return result.stdout.strip()

    present = query("select to_regclass('devlog_installation.identity') IS NOT NULL")
    if present == b"t":
        row = query("select count(*)::text || '|' || coalesce(max(installation_id), '') || '|' || "
                    "coalesce(max(issuer), '') from devlog_installation.identity")
        parts = row.decode("utf-8", "replace").split("|")
        if len(parts) != 3 or parts[0] != "1":
            fail("restored installation identity is malformed or not exactly one row")
        if parts[1] != installation_id or parts[2] != issuer:
            fail("restored installation identity conflicts with the backup or configured issuer")
        return "PRESENT_EXACT"
    trigger = query("select count(*) from pg_trigger where tgname = '" + RESERVATION_TRIGGER
                    + "' and not tgisinternal")
    if trigger == b"0":
        return "ABSENT_HISTORICAL_PRE_CONVERGENCE"
    fail("restored installation identity is missing although the first-project reservation contract "
         "is present; refusing the restore")


def _identity_module():
    """Load the adjacent, shared installation identity code (role model classification and hardening)."""
    path = Path(__file__).with_name("installation_identity.py")
    spec = importlib.util.spec_from_file_location("devlog_installation_identity_recovery", path)
    if spec is None or spec.loader is None:
        fail("installation identity implementation is unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _destination_sql(root: Path, project: str):
    """run_sql(statement) against the isolated destination's application database as the bootstrap role.
    The statement is sent on stdin; a failure is reported without the statement or its output."""
    identity = _identity_module()

    def run_sql(statement: str) -> str:
        result = compose_cli(root, project, "exec", "-T", "postgres", "psql",
                             "-U", "devlog_bootstrap", "-d", "devlog_ai", "-X", "-v", "ON_ERROR_STOP=1",
                             "-Atq", "-f", "-", input_bytes=statement.encode("utf-8"))
        if result.returncode:
            raise identity.IdentityBlocked("restored destination role model could not be read or changed")
        return result.stdout.decode("utf-8", "strict")

    return identity, run_sql


def verify_restored_role_model(root: Path, project: str) -> str:
    """Story 0297 (Phase 10): the restored role model must be the compliant least-privilege model.

    Read-only. Anything other than COMPLIANT fails closed, including the historical superuser model, which
    must be normalized explicitly by prepare_restored_role_model before this check can pass."""
    identity, run_sql = _destination_sql(root, project)
    try:
        classification = identity.classify_roles(identity.assess_roles(run_sql)["fields"])
    except identity.IdentityBlocked as error:
        fail(f"restored application role model refused: {error}")
    if classification != identity.COMPLIANT:
        fail("restored application role model is not compliant; refusing the restore")
    return "LEAST_PRIVILEGED"


ROLE_MODEL_EVIDENCE = "role-model-normalization.json"


def prepare_restored_role_model(root: Path, project: str, manifest: dict, normalize_historical: bool) -> dict:
    """Recovery-destination role policy (Story 0297). Runs before application services start, so no Core
    session runs with the historical superuser role. The source backup is only read; the transformation,
    if any, is applied to this isolated destination and recorded as durable, secret-free evidence."""
    identity, run_sql = _destination_sql(root, project)
    try:
        outcome = identity.normalize_recovered_roles(run_sql, authorized=normalize_historical)
    except identity.IdentityBlocked as error:
        fail(f"restored application role model refused: {error}")
    verify_restored_role_model(root, project)
    evidence = {
        "backupSetId": manifest["backupSetId"],
        "sourceInstallationId": manifest["installationId"],
        "classification": outcome["classification"],
        "action": outcome["action"],
        "authorization": "EXPLICIT_NORMALIZE_HISTORICAL_ROLES" if outcome["action"] == "NORMALIZED_HISTORICAL"
        else "NOT_REQUIRED",
        "transformation": identity.ROLE_HARDEN_SCRIPT_SHA256 if outcome["action"] == "NORMALIZED_HISTORICAL"
        else None,
        "before": outcome["before"]["fields"],
        "after": (outcome["after"]["observed"]["fields"] if outcome.get("after")
                  else outcome["before"]["fields"]),
        "sourceBackupModified": False,
        "result": "LEAST_PRIVILEGED",
    }
    reports = root / "recovery-reports"
    reports.mkdir(mode=0o700, exist_ok=True)
    evidence_path = reports / ROLE_MODEL_EVIDENCE
    evidence_path.write_text(json.dumps(evidence, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    evidence_path.chmod(0o600)
    return {"action": outcome["action"], "classification": outcome["classification"],
            "result": "LEAST_PRIVILEGED", "evidence": ROLE_MODEL_EVIDENCE}


FRESH_SOURCE_VOLUME = "postgres-source"
FRESH_CLUSTER_EVIDENCE = "fresh-cluster-reconstruction.json"
CLEANUP_FAILURE_EVIDENCE = "fresh-cluster-cleanup-failures.json"
FRESH_DATABASES = ("devlog_ai", "keycloak")
# Catalog fingerprint of application objects (extension members excluded) and per-table row counts.
# Identical SQL runs on the restored source and on the fresh cluster; any difference fails the restore.
FINGERPRINT_SQL = (
    "SELECT 'rel|'||n.nspname||'|'||c.relname||'|'||c.relkind::text||'|'||pg_get_userbyid(c.relowner)"
    "||'|'||coalesce(c.relacl::text,'') FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
    "WHERE n.nspname NOT IN ('pg_catalog','information_schema','pg_toast') AND NOT EXISTS "
    "(SELECT 1 FROM pg_depend d WHERE d.classid='pg_class'::regclass AND d.objid=c.oid AND d.deptype='e') "
    "UNION ALL SELECT 'fn|'||n.nspname||'|'||p.proname||'|'||pg_get_userbyid(p.proowner)||'|'"
    "||p.prosecdef::text||'|'||coalesce(p.proacl::text,'') FROM pg_proc p JOIN pg_namespace n "
    "ON n.oid=p.pronamespace WHERE n.nspname NOT IN ('pg_catalog','information_schema') AND NOT EXISTS "
    "(SELECT 1 FROM pg_depend d WHERE d.classid='pg_proc'::regclass AND d.objid=p.oid AND d.deptype='e') "
    "UNION ALL SELECT 'ns|'||nspname||'|'||pg_get_userbyid(nspowner)||'|'||coalesce(nspacl::text,'') "
    "FROM pg_namespace WHERE nspname NOT LIKE 'pg\\_%' AND nspname<>'information_schema' "
    "UNION ALL SELECT 'trg|'||tgname||'|'||tgrelid::regclass::text FROM pg_trigger WHERE NOT tgisinternal"
)
ROWCOUNT_SQL = (
    "SELECT table_schema||'.'||table_name||'|'||(xpath('/row/c/text()', query_to_xml(format("
    "'select count(*) as c from %I.%I', table_schema, table_name), false, true, '')))[1]::text "
    "FROM information_schema.tables WHERE table_schema IN ('public','devlog_installation') "
    "AND table_type='BASE TABLE' ORDER BY 1"
)


def _sql(runner, database: str, statement: str, user: str = "devlog_bootstrap") -> list[str]:
    result = runner(["psql", "-X", "-Atq", "-v", "ON_ERROR_STOP=1", "-U", user,
                     "-d", database, "-c", statement])
    if result.returncode:
        fail("fresh-cluster reconstruction query failed; destination is quarantined")
    try:
        text = result.stdout.decode("utf-8", "strict")
    except UnicodeDecodeError:
        fail("fresh-cluster reconstruction query returned unreadable output")
    return sorted(line for line in text.splitlines() if line)


def _redacted_diagnostics(handle, label: str) -> list[str]:
    """Actionable, secret-safe PostgreSQL error lines. Key values, quoted literals and any line naming a
    password are removed. The full stderr is never stored, so no row data reaches evidence."""
    handle.seek(0)
    text = handle.read(256 * 1024).decode("utf-8", "replace")
    lines = []
    for raw in text.splitlines():
        if not re.search(r"error|fatal|could not|permission denied|does not exist|already exists", raw, re.I):
            continue
        if re.search(r"password", raw, re.I):
            continue
        line = re.sub(r"\(([^()]*)\)=\(([^()]*)\)", "(<redacted>)=(<redacted>)", raw)
        line = re.sub(r"'[^']*'", "'<redacted>'", line)
        lines.append(f"{label}: {line[:200]}")
        if len(lines) == 5:
            break
    return lines or [f"{label}: exit status only; no error line"]


def _stream_database(source: str, target: str, database: str) -> tuple[int, int, list[str]]:
    """pg_dump -Fc | pg_restore over a pipe. Nothing touches a host or container filesystem: stderr goes to
    anonymous, unlinked buffers. Both processes are always killed if still running and always reaped, on
    success, failure or interruption."""
    dump_err = tempfile.TemporaryFile()
    restore_err = tempfile.TemporaryFile()
    dump = restore = None
    try:
        dump = subprocess.Popen(
            ["docker", "exec", "-u", "postgres", source, "pg_dump", "-Fc", "-U", "devlog_bootstrap",
             "-d", database],
            stdout=subprocess.PIPE, stderr=dump_err)
        restore = subprocess.Popen(
            ["docker", "exec", "-i", "-u", "postgres", target, "pg_restore", "--clean", "--if-exists",
             "-U", "devlog_bootstrap", "-d", database],
            stdin=dump.stdout, stdout=subprocess.DEVNULL, stderr=restore_err)
        dump.stdout.close()
        restore_code = restore.wait()
        dump_code = dump.wait()
        diagnostics = []
        if dump_code:
            diagnostics += _redacted_diagnostics(dump_err, "pg_dump")
        if restore_code:
            diagnostics += _redacted_diagnostics(restore_err, "pg_restore")
        return dump_code, restore_code, diagnostics
    finally:
        for process in (dump, restore):
            if process is not None:
                if process.poll() is None:
                    process.kill()
                process.wait()
        if dump is not None and dump.stdout is not None and not dump.stdout.closed:
            dump.stdout.close()
        dump_err.close()
        restore_err.close()


def assert_fresh_target(root: Path, project: str) -> None:
    """The fresh target must be an empty volume owned by this operation's Compose project. A pre-existing
    non-empty or foreign volume is refused before the release bootstrap runs."""
    volume = f"{project}_postgres-data"
    label = subprocess.run(
        ["docker", "volume", "inspect", "--format", '{{index .Labels "com.docker.compose.project"}}', volume],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
    if label.returncode:
        return  # not yet created: compose will create it empty
    if label.stdout.decode("utf-8", "replace").strip() != project:
        fail("fresh target volume is not owned by this restore operation; refusing to initialize it")
    image = effective_release_values(root).get("POSTGRES_IMAGE", "")
    empty = subprocess.run(
        ["docker", "run", "--pull=never", "--rm", "--network", "none", "--user", "0:0",
         "--mount", f"type=volume,source={volume},target=/target,readonly",
         "--entrypoint", "find", image, "/target", "-mindepth", "1", "-print", "-quit"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
    if empty.returncode or empty.stdout.strip():
        fail("fresh target volume is not empty; refusing to initialize it")


def _volume_mounts(container: str) -> list[str] | None:
    inspected = subprocess.run(
        ["docker", "inspect", "--format", "{{.Name}}|{{range .Mounts}}{{.Name}};{{end}}", container],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
    if inspected.returncode:
        return None
    name, _, mounts = inspected.stdout.decode("utf-8", "replace").strip().partition("|")
    return [name, *[mount for mount in mounts.split(";") if mount]]


def _remove_owned_resources(source: str, volume: str, failures: list[str]) -> None:
    """Remove only the source helper and the source volume this operation created. Ownership is checked
    first: the helper must be named for this operation and must mount exactly this volume. A failed removal
    is recorded, never ignored."""
    mounts = _volume_mounts(source)
    if mounts is not None:
        if mounts[0] != f"/{source}" or volume not in mounts[1:]:
            failures.append("source helper ownership could not be verified; it was not removed")
        else:
            removed = subprocess.run(["docker", "rm", "-f", "-v", source], stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, check=False)
            if removed.returncode:
                failures.append("source helper removal failed")
    inspected = subprocess.run(["docker", "volume", "inspect", "--format", "{{.Name}}", volume],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
    if inspected.returncode == 0:
        if inspected.stdout.decode("utf-8", "replace").strip() != volume:
            failures.append("source volume ownership could not be verified; it was not removed")
            return
        users = subprocess.run(["docker", "ps", "-aq", "--filter", f"volume={volume}"],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
        if users.returncode or users.stdout.strip():
            failures.append("source volume is still referenced by a container; it was not removed")
            return
        removed = subprocess.run(["docker", "volume", "rm", volume], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, check=False)
        if removed.returncode:
            failures.append("source volume removal failed")


def reconstruct_fresh_cluster(root: Path, project: str, manifest: dict) -> dict:
    """Story 0297: rebuild the restored data in the release bootstrap's fresh PostgreSQL 17 cluster.

    The authenticated backup is the authority. Its PostgreSQL volume was restored into a separate source
    volume; the compose postgres-data volume is empty, so the release bootstrap (postgres-init.sh) created
    the cluster, the roles from the installation's own .env passwords, and the empty databases. Only the
    application databases are streamed in: cluster roles are not dumped, so the source bootstrap identity is
    never recreated. The source helper and its volume are removed in every outcome; a failed removal fails
    the restore."""
    values = effective_release_values(root)
    image = values.get("POSTGRES_IMAGE", "")
    if not image:
        fail("fresh-cluster reconstruction needs the pinned PostgreSQL image")
    source = f"{project}-logical-source"
    source_volume = f"{project}_{FRESH_SOURCE_VOLUME}"
    fresh_volume = f"{project}_postgres-data"

    def run_source(argv):
        return subprocess.run(["docker", "exec", "-u", "postgres", source, *argv],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)

    def run_fresh(argv):
        return compose_cli(root, project, "exec", "-T", "-u", "postgres", "postgres", *argv)

    evidence = {"method": "PG_DUMP_FC_STREAM", "databases": list(FRESH_DATABASES),
                "persistentDumpFiles": 0, "sourceBackupModified": False,
                "backupSetId": manifest["backupSetId"], "sourceInstallationId": manifest["installationId"],
                # The cutover matches the report to its own restore through this project.
                "isolatedComposeProject": project}
    failures: list[str] = []
    try:
        # The helper has no network and nothing connects to it with this value. It is generated per run and
        # inherited by name, so no credential-shaped literal is written into the installed tooling.
        helper_env = dict(os.environ)
        helper_env["POSTGRES_PASSWORD"] = secrets.token_urlsafe(24)
        started = subprocess.run(
            ["docker", "run", "-d", "--pull=never", "--name", source, "--network", "none",
             "-e", "POSTGRES_PASSWORD", "--mount",
             f"type=volume,source={source_volume},target=/var/lib/postgresql/data", image],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, env=helper_env)
        if started.returncode:
            fail("restored source helper could not start; destination is quarantined")
        ready = False
        for _ in range(90):
            probe = subprocess.run(["docker", "exec", "-u", "postgres", source, "pg_isready",
                                    "-U", "devlog_bootstrap"], stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, check=False)
            if probe.returncode == 0:
                ready = True
                break
            time.sleep(2)
        if not ready:
            fail("restored source helper did not become ready; destination is quarantined")
        identity = _sql(run_source, "devlog_ai", "SELECT installation_id FROM devlog_installation.identity")
        if identity != [manifest["installationId"]]:
            fail("restored source identity does not match the authenticated backup manifest")
        source_fingerprint = _sql(run_source, "devlog_ai", FINGERPRINT_SQL)
        source_rowcounts = _sql(run_source, "devlog_ai", ROWCOUNT_SQL)
        evidence["sourceTables"] = len(source_rowcounts)

        fresh_id = compose_cli(root, project, "ps", "-q", "postgres")
        container = fresh_id.stdout.decode("ascii", "replace").strip() if fresh_id.returncode == 0 else ""
        if not re.fullmatch(r"[0-9a-f]{12,64}", container):
            fail("fresh PostgreSQL container is not running; destination is quarantined")
        mounts = _volume_mounts(container)
        if mounts is None or fresh_volume not in mounts[1:]:
            fail("fresh PostgreSQL container does not use this operation's data volume")

        streams = {}
        for database in FRESH_DATABASES:
            dump_code, restore_code, diagnostics = _stream_database(source, container, database)
            streams[database] = {"pgDumpExit": dump_code, "pgRestoreExit": restore_code}
            if dump_code or restore_code:
                evidence["diagnostics"] = diagnostics
                fail("logical stream restore failed; destination is quarantined: " + " ".join(diagnostics[:2]))
        evidence["streams"] = streams

        # Least-privilege postconditions, applied in the disposable fresh cluster.
        _sql(run_fresh, "postgres", "REVOKE CONNECT ON DATABASE keycloak FROM PUBLIC")
        _sql(run_fresh, "postgres", "ALTER DATABASE postgres REFRESH COLLATION VERSION")
        if _sql(run_fresh, "postgres",
                "SELECT has_database_privilege('devlog','keycloak','CONNECT')::text") != ["false"]:
            fail("application role can still connect to the keycloak database; destination is quarantined")
        if _sql(run_fresh, "postgres",
                "SELECT (oid<>10)::text FROM pg_roles WHERE rolname='devlog'") != ["true"]:
            fail("application role is the bootstrap superuser OID; destination is quarantined")
        if _sql(run_fresh, "postgres",
                "SELECT string_agg(rolname, ',' ORDER BY rolname) FROM pg_roles "
                "WHERE rolsuper AND rolname NOT LIKE 'pg\\_%'") != ["devlog_bootstrap"]:
            fail("cluster superusers differ from the release bootstrap role; destination is quarantined")
        evidence["bootstrapRoleRecreatedAsApplicationRole"] = False
        evidence["superusers"] = ["devlog_bootstrap"]

        if _sql(run_fresh, "devlog_ai", FINGERPRINT_SQL) != source_fingerprint:
            fail("catalog fingerprint differs from the restored source; destination is quarantined")
        if _sql(run_fresh, "devlog_ai", ROWCOUNT_SQL) != source_rowcounts:
            fail("row counts differ from the restored source; destination is quarantined")
        evidence["catalogFingerprintIdentical"] = True
        evidence["rowCountsIdentical"] = True

        # Functional checks over the local socket (local trust in the release image), as the application role.
        projects = _sql(run_fresh, "devlog_ai", "SELECT count(*) FROM projects", user="devlog")
        if not projects or not projects[0].isdigit():
            fail("application role could not read application data; destination is quarantined")
        denied = run_fresh(["psql", "-X", "-Atq", "-U", "devlog", "-d", "keycloak", "-c", "SELECT 1"])
        if denied.returncode == 0:
            fail("application role reached the keycloak database; destination is quarantined")
        evidence["functionalChecks"] = {
            "applicationRoleReadsProjects": True,
            "applicationRoleDeniedKeycloakDatabase": True,
        }
        evidence["roleModel"] = verify_restored_role_model(root, project)
    finally:
        _remove_owned_resources(source, source_volume, failures)
        if failures:
            reports = root / "recovery-reports"
            reports.mkdir(mode=0o700, exist_ok=True)
            cleanup = reports / CLEANUP_FAILURE_EVIDENCE
            cleanup.write_text(json.dumps({"failures": failures}, sort_keys=True, indent=2) + "\n",
                               encoding="utf-8")
            cleanup.chmod(0o600)

    if failures:
        fail("owned temporary resource cleanup failed; see " + CLEANUP_FAILURE_EVIDENCE)
    reports = root / "recovery-reports"
    reports.mkdir(mode=0o700, exist_ok=True)
    evidence["temporaryResources"] = "REMOVED_OWNED_SOURCE_HELPER_AND_VOLUME"
    evidence_path = reports / FRESH_CLUSTER_EVIDENCE
    evidence_path.write_text(json.dumps(evidence, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    evidence_path.chmod(0o600)
    return {"action": "FRESH_CLUSTER", "evidence": FRESH_CLUSTER_EVIDENCE, "result": evidence["roleModel"]}


def isolated_checks(root: Path, project: str, manifest: dict):
    health = compose_cli(root, project, "ps", "--format", "json")
    if health.returncode:
        fail("could not inspect isolated recovery service health")
    rows = []
    try:
        rows = [json.loads(line) for line in health.stdout.decode().splitlines() if line.strip()]
    except (UnicodeDecodeError, json.JSONDecodeError):
        fail("isolated service health response is invalid")
    expected = {"postgres", "keycloak", "ai-engine", "core", "frontend"}
    healthy = {row.get("Service") for row in rows
               if row.get("State") == "running" and row.get("Health") == "healthy"}
    if healthy != expected:
        fail("one or more isolated application services did not become healthy")
    postgres = compose_cli(root, project, "exec", "-T", "postgres", "psql",
                           "-U", "devlog_bootstrap", "-d", "postgres", "-Atc",
                           "select count(*) from pg_database where datname in ('devlog_ai','keycloak')")
    if postgres.returncode or postgres.stdout.strip() != b"2":
        fail("restored PostgreSQL databases did not pass the recovery check")
    roles = compose_cli(root, project, "exec", "-T", "postgres", "psql",
                        "-U", "devlog_bootstrap", "-d", "postgres", "-Atc",
                        "select count(*) from pg_roles where rolname in ('devlog','keycloak')")
    if roles.returncode or roles.stdout.strip() != b"2":
        fail("restored PostgreSQL application roles did not pass the recovery check")
    extension = compose_cli(root, project, "exec", "-T", "postgres", "psql",
                            "-U", "devlog_bootstrap", "-d", "devlog_ai", "-Atc",
                            "select count(*) from pg_extension where extname='vector'")
    if extension.returncode or extension.stdout.strip() != b"1":
        fail("restored PostgreSQL vector extension did not pass the recovery check")
    core = compose_cli(root, project, "exec", "-T", "postgres", "psql",
                       "-U", "devlog_bootstrap", "-d", "devlog_ai", "-Atc",
                       "select count(*) from projects")
    if (core.returncode or not re.fullmatch(rb"\d+", core.stdout.strip())
            or int(core.stdout.strip()) < 1):
        fail("restored Core data did not pass the recovery check")
    installation_identity = verify_restored_installation_identity(root, project, manifest["installationId"])
    role_model = verify_restored_role_model(root, project)
    keycloak =compose_cli(root, project, "exec", "-T", "postgres", "psql",
                           "-U", "devlog_bootstrap", "-d", "keycloak", "-Atc",
                           "select (select count(*) from realm)::text || ':' || "
                           "(select count(*) from user_entity)::text")
    if (keycloak.returncode or not re.fullmatch(rb"\d+:\d+", keycloak.stdout.strip())
            or int(keycloak.stdout.strip().split(b":", 1)[0]) < 1):
        fail("restored Keycloak identity database did not pass the recovery check")
    credential_ok, credential_count = recovery_credential_check(root, project)
    if not credential_ok:
        fail("restored AI Engine credential store failed its decryptability check")
    workspace = subprocess.run(
        ["docker", "run", "--pull=never", "--rm", "--network", "none", "--user", "0:0", "--mount",
         f"type=volume,source={project}_core-workspaces,target=/workspace,readonly",
         "--entrypoint", "find", effective_release_values(root)["POSTGRES_IMAGE"], "/workspace",
         "-mindepth", "1", "-print", "-quit"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
    if workspace.returncode or not workspace.stdout.strip():
        fail("restored workspace volume is empty or unreadable")
    return {
        "postgres": "VERIFIED",
        "installationIdentity": installation_identity,
        "applicationRoleModel": role_model,
        "postgresRoles": "VERIFIED",
        "postgresVectorExtension": "VERIFIED",
        "coreProjectRows": int(core.stdout.strip()),
        "keycloakRealmAndUserCounts": keycloak.stdout.decode().strip(),
        "aiEngineCredentialDecryptability": (
            "VERIFIED" if credential_count else "NO_STORED_CREDENTIALS_TO_DECRYPT"),
        "aiEngineStores": "VERIFIED",
        "aiEngineCredentialCount": credential_count,
        "workspace": "VERIFIED",
        "applicationServices": "HEALTHY",
        "externalNetwork": "BLOCKED",
        "scheduledWork": "DISABLED",
    }


def make_private_parents(destination: Path, target: Path) -> None:
    """Create each missing folder as private: a backup records files only, and mkdir(parents=True) applies its
    mode to the last folder alone, leaving the ones above it to the umask."""
    for parent in reversed(target.relative_to(destination).parents[:-1]):
        (destination / parent).mkdir(mode=0o700, exist_ok=True)


def restore(args, *, cutover_source=None, cutover_override=RECOVERY_OVERRIDE):
    age_binary()
    # Explicit operator authorization for normalizing the recognized historical role model in the isolated
    # destination. Absent by default, so a historical backup fails closed unless the operator asks for it.
    normalize_historical = bool(getattr(args, "normalize_historical_roles", False))
    # Fresh-cluster restore rebuilds the data in the release bootstrap's cluster instead of normalizing the
    # restored cluster in place, so the two modes are exclusive. Refused before any filesystem change.
    fresh_cluster = bool(getattr(args, "fresh_cluster", False))
    if fresh_cluster and normalize_historical:
        fail("--fresh-cluster and --normalize-historical-roles are mutually exclusive; nothing was changed")
    backup_path = Path(args.backup)
    identity_path = Path(args.identity)
    destination = Path(args.destination).absolute()
    if backup_path.is_symlink() or not backup_path.is_file():
        fail("backup set is not a regular file")
    if identity_path.is_symlink() or not identity_path.is_file():
        fail("the operator-supplied age identity is missing or unsafe")
    if destination.exists() or destination.is_symlink():
        fail("restore destination must be a new, empty path; nothing was changed")
    if not destination.parent.is_dir() or not os.access(destination.parent, os.W_OK):
        fail("restore destination parent must exist and be writable")
    assert_isolated_destination(destination)
    compose_output = subprocess.run(["docker", "compose", "version", "--short"],
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    check=False)
    detected = compose_version(compose_output.stdout)
    if compose_output.returncode or detected is None or detected < (2, 24, 0):
        fail("Docker Compose v2.24 or later is required for isolated restore networking")
    project = "dlrestore-" + uuid.uuid4().hex[:16]
    original_backup = backup_path.resolve(strict=True)
    original_identity = identity_path.resolve(strict=True)
    if destination == original_backup or destination == original_identity:
        fail("restore destination conflicts with a protected input")
    with secure_identity(identity_path) as (identity_dir, identity, _):
        manifest = verify_file(original_backup, identity)
        assert_restore_inventory(manifest)
        env_item = next(item for item in manifest["payloads"]
                        if item["path"] == "installation/.env")
        protected_env = read_authenticated_member(
            original_backup, identity, "installation/.env", env_item["sha256"])
        payload_by_path = {item["path"]: item for item in manifest["payloads"]}
        selector_item = payload_by_path.get("installation/.active-release")
        if selector_item:
            selector_bytes = read_authenticated_member(
                original_backup, identity, "installation/.active-release",
                selector_item["sha256"])
            digest = selector_bytes.decode("ascii").strip()
            release_path = f"installation/releases/{digest}/release-manifest.json"
            release_item = payload_by_path.get(release_path)
            if not release_item:
                fail("backup omits the selected immutable release manifest")
            active_manifest_bytes = read_authenticated_member(
                original_backup, identity, release_path, release_item["sha256"])
            development_marker_item = payload_by_path.get(
                "installation/.active-development-target.json",
            )
            development_marker_bytes = None
            candidate_manifest_bytes = None
            candidate_evidence_bytes = None
            development_policy_bytes = None
            receipt_bytes = None
            if development_marker_item is not None:
                development_marker_bytes = read_authenticated_member(
                    original_backup, identity, "installation/.active-development-target.json",
                    development_marker_item["sha256"])
                try:
                    development_marker = json.loads(development_marker_bytes)
                    candidate_digest = development_marker["candidateManifestSha256"]
                except (ValueError, KeyError, TypeError):
                    fail("backup Development candidate selector is malformed")
                candidate_path = (
                    "installation/development-candidates/"
                    f"{candidate_digest}/candidate-manifest.json"
                )
                candidate_item = payload_by_path.get(candidate_path)
                if (candidate_item is None
                        or candidate_item["sha256"] != candidate_digest):
                    fail("backup omits the exact retained Development candidate manifest")
                candidate_manifest_bytes = read_authenticated_member(
                    original_backup, identity, candidate_path, candidate_item["sha256"])
                evidence_path = (
                    "installation/development-candidates/"
                    f"{candidate_digest}/verification-evidence.json"
                )
                evidence_item = payload_by_path.get(evidence_path)
                if evidence_item is None:
                    fail("backup omits Development candidate verification evidence")
                candidate_evidence_bytes = read_authenticated_member(
                    original_backup, identity, evidence_path, evidence_item["sha256"])
                policy_item = payload_by_path.get("installation/.development-policy.json")
                if development_marker.get("installationScope") == "ONE_TIME_SOURCE_UPDATE":
                    receipt_path = "installation/.source-update-receipt.json"
                    if receipt_path not in payload_by_path:
                        fail("backup omits the verified source transition receipt")
                    receipt_bytes = read_authenticated_member(
                        original_backup, identity, receipt_path, payload_by_path[receipt_path]["sha256"])
                elif policy_item is None:
                    fail("backup omits the installation-owned Development designation")
                if policy_item is not None:
                    development_policy_bytes = read_authenticated_member(
                        original_backup, identity, "installation/.development-policy.json",
                        policy_item["sha256"])
            validate_release_configuration(
                manifest, protected_env, selector_bytes, active_manifest_bytes,
                development_marker_bytes, candidate_manifest_bytes, candidate_evidence_bytes,
                development_policy_bytes, receipt_bytes)
        else:
            validate_release_configuration(manifest, protected_env)
        installed_images = subprocess.run(
            ["docker", "image", "inspect", *manifest["release"].values()],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        if installed_images.returncode:
            fail("one or more exact backup image digests are unavailable locally; no download was attempted")
        helper_image = manifest["release"].get("POSTGRES_IMAGE")
        if not helper_image:
            fail("backup has no exact PostgreSQL helper image identity")
        run_checked(["docker", "image", "inspect", helper_image], stdout=subprocess.DEVNULL)
        run_checked(["docker", "run", "--pull=never", "--rm", "--network", "none",
                     "--user", "0:0", "--entrypoint", "tar", helper_image, "--version"],
                    stdout=subprocess.DEVNULL)
        destination.mkdir(mode=0o700)
        progress_marker = destination / "RECOVERY-IN-PROGRESS"
        progress_marker.write_text(
            "Restore is incomplete. Do not start or reuse this destination.\n",
            encoding="utf-8")
        progress_marker.chmod(0o600)
        volume_setup = False
        process = None
        stream = None
        try:
            if cutover_source is not None:
                # Bind the closed target before any installation entry point is extracted.
                bind_recovery_compose_project(destination, project)
                cutover_source(destination, project)
            process, stream = decrypt_stream(original_backup, identity)
            observed = []
            with tarfile.open(fileobj=stream, mode="r|") as archive:
                for member in archive:
                    if member.name == "manifest.json":
                        embedded = archive.extractfile(member)
                        if embedded is None or embedded.read(4 * 1024 * 1024 + 1) != (
                                json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n"
                        ).encode():
                            fail("embedded manifest changed after read-only preflight")
                        verify_manifest_end(archive)
                        break
                    payload = archive.extractfile(member)
                    if payload is None:
                        fail("authenticated restore payload could not be read")
                    digest = hashlib.sha256()
                    size = 0
                    if member.name.startswith("installation/"):
                        relative = PurePosixPath(member.name).relative_to("installation")
                        if relative.as_posix() == ".project":
                            original = payload.read()
                            if original.decode("utf-8").strip() != manifest["installationId"]:
                                fail("installation identity does not match the embedded manifest")
                            digest.update(original)
                            size = len(original)
                            target = destination / ".project"
                            fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                            try:
                                os.write(fd, original)
                                os.fsync(fd)
                            finally:
                                os.close(fd)
                            target.chmod(member.mode & 0o777)
                        else:
                            relative_target = destination.joinpath(*relative.parts)
                            make_private_parents(destination, relative_target)
                            fd = os.open(relative_target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                            try:
                                while block := payload.read(CHUNK):
                                    size += len(block)
                                    digest.update(block)
                                    view = memoryview(block)
                                    while view:
                                        written = os.write(fd, view)
                                        view = view[written:]
                                os.fsync(fd)
                            finally:
                                os.close(fd)
                            relative_target.chmod(member.mode & 0o777)
                    elif member.name.startswith("volumes/"):
                        if not volume_setup:
                            if not (destination / "compose.yaml").is_file():
                                fail("backup configuration must precede volume snapshots")
                            (destination / ".project").write_text(manifest["installationId"] + "\n")
                            (destination / ".project").chmod(0o600)
                            if cutover_source is None:
                                prepare_restore_compose(destination, project, manifest)
                            else:
                                prepare_restore_compose(destination, project, manifest, override=cutover_override)
                            volume_setup = True
                        reader = HashingReader(payload)
                        extract_volume_member(reader, destination, project, member.name,
                                              fresh_source=fresh_cluster)
                        size, digest = reader.size, reader.digest
                    else:
                        fail("backup contains an unsupported restore payload")
                    observed.append({"path": member.name, "size": size,
                                    "sha256": digest.hexdigest(), "mode": member.mode & 0o777})
            while stream.read(CHUNK):
                fail("unexpected plaintext followed the authenticated manifest")
            stream.close()
            if process.wait():
                fail("authenticated restore stream failed")
            expected = [{key: item[key] for key in ("path", "size", "sha256", "mode")}
                        for item in manifest["payloads"]]
            if observed != expected:
                fail("restore payload changed after preflight verification")
            if not volume_setup:
                fail("backup did not contain persistent volumes")
            return_volumes_to_services(destination, project)
            safe_env = os.environ.copy()
            safe_env["DEVLOG_COMPOSE_PROJECT"] = project
            safe_env["DEVLOG_RECOVERY_SAFE_MODE"] = "true"
            # PostgreSQL first: the role policy runs before any application service connects, so no Core or
            # Keycloak session ever runs with a historical superuser application role.
            if fresh_cluster:
                assert_fresh_target(destination, project)
            database = subprocess.run([str(destination / "compose.sh"), "up", "-d", "--no-build",
                                       "--pull", "never", "--wait", "--wait-timeout", "300", "postgres"],
                                      cwd=destination, env=safe_env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            if database.returncode:
                fail("isolated PostgreSQL failed to start; destination is quarantined")
            if fresh_cluster:
                # The release bootstrap initialized the empty postgres-data volume. Rebuild the data into it
                # from the authenticated backup's source volume, before any application service starts.
                role_model = reconstruct_fresh_cluster(destination, project, manifest)
            else:
                role_model = prepare_restored_role_model(destination, project, manifest, normalize_historical)
            if cutover_source is not None:
                # The cutover preparer performs its own frontend-closed checks.
                stopped = compose_cli(destination, project, "stop", "postgres")
                if stopped.returncode:
                    fail("reconstructed PostgreSQL did not stop; destination is quarantined")
                progress_marker.unlink()
                return {"backupSetId": manifest["backupSetId"], "isolatedComposeProject": project}
            started = subprocess.run([str(destination / "compose.sh"), "up", "-d", "--no-build",
                                      "--pull", "never",
                                      "--wait", "--wait-timeout", "300"],
                                     cwd=destination, env=safe_env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     check=False)
            if started.returncode:
                fail("isolated services failed to start; destination is quarantined")
            checks = isolated_checks(destination, project, manifest)
            checks["applicationRoleNormalization"] = role_model["action"]
            checks["applicationRoleModelEvidence"] = role_model["evidence"]
            if fresh_cluster:
                checks["logicalReconstruction"] = "VERIFIED_FRESH_CLUSTER"
            report = {
                "status": "VERIFIED_ISOLATED_RESTORE",
                "backupSetId": manifest["backupSetId"],
                "sourceInstallationId": manifest["installationId"],
                "isolatedComposeProject": project,
                "checks": checks,
                "automaticActivation": False,
            }
            reports = destination / "recovery-reports"
            reports.mkdir(mode=0o700, exist_ok=True)
            (reports / "restore-verification.json").write_text(
                json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
            (reports / "restore-verification.json").chmod(0o600)
            stopped = subprocess.run([str(destination / "compose.sh"), "stop"],
                                      cwd=destination, env=safe_env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      check=False)
            if stopped.returncode:
                fail("verified isolated services could not be stopped; inspect the quarantined destination")
            progress_marker.unlink(missing_ok=True)
            print(json.dumps({"result": report["status"], "destination": str(destination),
                              "backupSetId": manifest["backupSetId"], "checks": checks}))
        except (Exception, KeyboardInterrupt):
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()
            if stream is not None:
                stream.close()
            if volume_setup:
                subprocess.run([str(destination / "compose.sh"), "stop"],
                               cwd=destination,
                               env={**os.environ, "DEVLOG_COMPOSE_PROJECT": project,
                                    "DEVLOG_RECOVERY_SAFE_MODE": "true"},
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               check=False)
            (destination / "RECOVERY-QUARANTINED").write_text(
                "Restore did not complete successfully. Do not start or reuse this destination.\n",
                encoding="utf-8")
            (destination / "RECOVERY-QUARANTINED").chmod(0o600)
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    backup_parser = commands.add_parser("backup")
    backup_parser.add_argument("--installation", required=True)
    backup_parser.add_argument("--output", required=True)
    backup_parser.add_argument("--identity", required=True)
    backup_parser.set_defaults(func=backup)
    preflight_parser = commands.add_parser("preflight")
    preflight_parser.add_argument("--installation", required=True)
    preflight_parser.add_argument("--output", required=True)
    preflight_parser.add_argument("--identity", required=True)
    preflight_parser.set_defaults(func=preflight)
    verify_parser = commands.add_parser("verify")
    verify_parser.add_argument("--backup", required=True)
    verify_parser.add_argument("--identity", required=True)
    verify_parser.set_defaults(func=verify)
    restore_parser = commands.add_parser("restore")
    restore_parser.add_argument("--backup", required=True)
    restore_parser.add_argument("--identity", required=True)
    restore_parser.add_argument("--destination", required=True)
    restore_parser.add_argument(
        "--normalize-historical-roles", action="store_true",
        help="explicitly authorize normalizing a recognized historical superuser application role in the "
             "isolated destination (the source backup is never modified)")
    restore_parser.add_argument(
        "--fresh-cluster", action="store_true",
        help="rebuild the restored databases into a fresh PostgreSQL 17 cluster created by the release "
             "bootstrap (logical stream, no persistent dump files); the physical volume is only the source")
    restore_parser.set_defaults(func=restore)
    args = parser.parse_args()
    try:
        if args.command == "backup":
            root = Path(args.installation).resolve(strict=True)
            check_backup_guard(root, os.environ.get("DEVLOG_MAINTENANCE_FD", ""))
        args.func(args)
    except RecoveryError as error:
        print(f"Recovery blocked: {error}", file=sys.stderr)
        return 2
    except Exception:
        # Do not expose subprocess arguments, filesystem paths, or exception
        # details that might contain installation or credential metadata.
        print(
            "Recovery blocked: an unexpected operation failure occurred; "
            "no success was reported. Check prerequisites and retry safely.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
