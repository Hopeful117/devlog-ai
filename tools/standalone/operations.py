"""Independently distributed operations tooling for standalone installations.

This module ships inside every operations bundle and is also imported by the
deployment manager, so each installed version recognizes its own layout. Stable
contracts shared with other versions: the maintenance lock (flock on
.standalone-maintenance.lock), the selector format (.active-operations) and the
layout rules below. Application releases are never changed by this module.

Installation layout:

  operations/<sha256 of operations-manifest.json>/   immutable verified version
  .active-operations                                 selector; atomic replace is the commit point
  maintenance.py, recovery.py, recover.sh, backup.sh, compose.sh
                                                     fixed shims delegating to the selected version
  operations-rollback/<legacy control-set sha256>/   verified copy of a predecessor's root controls

Cross-version invariant (ADR-090 D19): every installed version is verified against its own
authenticated manifest (the manifest hashes to the version directory name), never against the file
inventory of the running code. Only capability requirements are shared between versions.

Recognized states, computed from bytes and never from file names alone:

  SELECTED  selector names a complete, digest-verified version and the shims match it.
  LEGACY    no selector; the root entry points equal the control set of a retained,
            digest-verified official release (installs before operations distribution).
  PARTIAL   an interrupted install: root entry points are a mix of shims and the
            verified rollback copy of one legacy control set. Resumable.
  UNKNOWN   anything else (modified, mixed, unverifiable). Fails closed.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tarfile
import tempfile

SCHEMA_VERSION = 1
MANIFEST_NAME = "operations-manifest.json"
SELECTOR = ".active-operations"
VERSIONS_DIR = "operations"
ROLLBACK_DIR = "operations-rollback"
ENTRY_POINTS = ("maintenance.py", "recovery.py", "recover.sh", "backup.sh", "compose.sh")
IMPLEMENTATION = ("deploy.py", "operations.py", "verify_manifest.py", "release.py", "check_content.py", "ghcr.py",
                  "development_candidate.py", "bootstrap.sh",
                  "schema_contract.py", "installation_identity.py", "lazy_schema_contract.json",
                  "lazy_schema_variants.json",
                  "fresh_cutover.py", "historical_migration.py", "runtime_identity.py",
                  # MCP supervisor tooling, flat-named so it shares the installer's file rules (ADR-090 D19).
                  "mcp_runtime.py", "mcp_distribution.py", "mcp_status.py", "mcp_deploy.py")
FILES = ENTRY_POINTS + IMPLEMENTATION
# Capabilities any operations version must provide to be selectable: the entry points
# and the manager and installer that run the lifecycle. Everything else is version-specific
# and is verified against that version's own manifest, never against the running code.
REQUIRED_CAPABILITIES = ENTRY_POINTS + ("deploy.py", "operations.py")
MAX_DECLARATIONS = 16
HEX = re.compile(r"[0-9a-f]{64}")
FILE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
OPERATIONS_VERSION = re.compile(r"ops-[1-9][0-9]{0,5}")
LOCAL_CANDIDATE_REPOSITORY = "LOCAL_OPERATIONS_CANDIDATE"
LOCAL_CANDIDATE_MARKER = ".local-candidate.json"
SOURCE_SHA = re.compile(r"[0-9a-f]{40}")
RELEASE_VERSION = re.compile(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)-[0-9A-Za-z.-]+")


class OperationsError(RuntimeError):
    """Refusal with an operator-facing reason. Nothing has been changed when raised before activation."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def control_set_digest(entries: dict[str, str]) -> str:
    """Digest of one complete entry-point set, from each file's sha256."""
    if set(entries) != set(ENTRY_POINTS) or not all(HEX.fullmatch(value) for value in entries.values()):
        raise OperationsError("control set is incomplete or malformed")
    canonical = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()
    return sha256_bytes(canonical)


_SHELL_SHIM = r'''#!/usr/bin/env bash
# DevLog operations entry point (managed by operations.py). Do not edit: the
# selected, digest-verified operations version implements this command.
set -euo pipefail
root=$(cd "$(dirname "$0")" && pwd)
selector="$root/.active-operations"
digest=""
if [[ -f "$selector" && ! -L "$selector" ]]; then digest=$(cat "$selector"); fi
if [[ ! "$digest" =~ ^[0-9a-f]{64}$ ]]; then
  printf 'Installation blocked: operations selector is missing or malformed.\n' >&2
  exit 1
fi
target="$root/operations/$digest/__NAME__"
if [[ ! -f "$target" || -L "$target" ]]; then
  printf 'Installation blocked: selected operations version is incomplete.\n' >&2
  exit 1
fi
export DEVLOG_INSTALL_ROOT="$root"
exec "$target" "$@"
'''

_PYTHON_SHIM = r'''#!/usr/bin/env python3
# DevLog operations entry point (managed by operations.py). Do not edit: the
# selected, digest-verified operations version implements this command.
import os
import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
selector = root / ".active-operations"
digest = ""
if selector.is_file() and not selector.is_symlink():
    try:
        digest = selector.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        digest = ""
target = root / "operations" / digest / "__NAME__"
if not re.fullmatch(r"[0-9a-f]{64}", digest) or not target.is_file() or target.is_symlink():
    sys.exit("Installation blocked: operations selector is missing, malformed or incomplete.")
os.environ["DEVLOG_INSTALL_ROOT"] = str(root)
os.execv(sys.executable, [sys.executable, "-I", "-B", str(target), *sys.argv[1:]])
'''


def shim_bytes(name: str) -> bytes:
    template = _PYTHON_SHIM if name.endswith(".py") else _SHELL_SHIM
    return template.replace("__NAME__", name).encode()


def validate_manifest(manifest: object) -> dict:
    if type(manifest) is not dict or set(manifest) != {
        "schemaVersion", "operationsVersion", "source", "files", "controlSetSha256",
        "predecessors", "applicationTargets",
    }:
        raise OperationsError("operations manifest has an invalid shape")
    if manifest["schemaVersion"] != SCHEMA_VERSION or type(manifest["schemaVersion"]) is not int:
        raise OperationsError("unsupported operations manifest schema")
    if not isinstance(manifest["operationsVersion"], str) or not OPERATIONS_VERSION.fullmatch(
            manifest["operationsVersion"]):
        raise OperationsError("operations version is malformed")
    source = manifest["source"]
    if type(source) is not dict or set(source) != {"repository", "sha", "workflow"} or not (
            isinstance(source["sha"], str) and SOURCE_SHA.fullmatch(source["sha"])):
        raise OperationsError("operations source identity is malformed")
    workflow = source["workflow"]
    if type(workflow) is not dict or set(workflow) != {"path", "sha"} or not (
            isinstance(workflow["sha"], str) and SOURCE_SHA.fullmatch(workflow["sha"])):
        raise OperationsError("operations workflow identity is malformed")
    files = manifest["files"]
    if type(files) is not dict or not all(
            isinstance(name, str) and FILE_NAME.fullmatch(name) and name != MANIFEST_NAME for name in files) \
            or not set(REQUIRED_CAPABILITIES) <= set(files) or not all(
            isinstance(value, str) and HEX.fullmatch(value) for value in files.values()):
        raise OperationsError("operations file inventory is malformed or lacks a required capability")
    if manifest["controlSetSha256"] != control_set_digest({name: files[name] for name in ENTRY_POINTS}):
        raise OperationsError("operations control-set digest does not match its files")
    predecessors = manifest["predecessors"]
    if type(predecessors) is not list or len(predecessors) > MAX_DECLARATIONS:
        raise OperationsError("operations predecessor declarations are invalid")
    for item in predecessors:
        if type(item) is not dict:
            raise OperationsError("operations predecessor declaration is malformed")
        if item.keys() == {"kind", "releaseVersion", "manifestSha256", "controlSetSha256"} \
                and item["kind"] == "legacy-root-controls" \
                and isinstance(item["releaseVersion"], str) and RELEASE_VERSION.fullmatch(item["releaseVersion"]) \
                and HEX.fullmatch(item["manifestSha256"]) and HEX.fullmatch(item["controlSetSha256"]):
            continue
        if item.keys() == {"kind", "operationsManifestSha256"} and item["kind"] == "operations" and (
                isinstance(item["operationsManifestSha256"], str) and HEX.fullmatch(item["operationsManifestSha256"])):
            continue
        raise OperationsError("operations predecessor declaration is malformed")
    targets = manifest["applicationTargets"]
    if type(targets) is not list or not targets or len(targets) > MAX_DECLARATIONS:
        raise OperationsError("operations application targets are malformed")
    seen_targets = set()
    for target in targets:
        if isinstance(target, str) and HEX.fullmatch(target):
            identity = ("STABLE", target)
        elif (type(target) is dict
              and set(target) == {
                  "channel", "candidateManifestSha256", "releaseManifestSha256",
              }
              and target["channel"] == "DEVELOPMENT"
              and isinstance(target["candidateManifestSha256"], str)
              and HEX.fullmatch(target["candidateManifestSha256"])
              and isinstance(target["releaseManifestSha256"], str)
              and HEX.fullmatch(target["releaseManifestSha256"])):
            identity = (
                "DEVELOPMENT", target["candidateManifestSha256"],
                target["releaseManifestSha256"],
            )
        else:
            raise OperationsError("operations application target is malformed")
        if identity in seen_targets:
            raise OperationsError("operations application targets contain duplicates")
        seen_targets.add(identity)
    return manifest


def declares_application_target(manifest: dict, *, channel: str,
                                manifest_sha256: str,
                                candidate_sha256: str | None = None) -> bool:
    """Match one exact channel-specific target without Stable/Development fallback."""
    for target in manifest["applicationTargets"]:
        if channel == "STABLE" and isinstance(target, str) and target == manifest_sha256:
            return True
        if (channel == "DEVELOPMENT" and type(target) is dict
                and target.get("channel") == "DEVELOPMENT"
                and target.get("releaseManifestSha256") == manifest_sha256
                and target.get("candidateManifestSha256") == candidate_sha256):
            return True
    return False


def read_manifest_bytes(raw: bytes) -> dict:
    try:
        manifest = json.loads(raw, object_pairs_hook=_strict_object)
    except (ValueError, TypeError) as error:
        raise OperationsError("operations manifest is not valid JSON") from error
    return validate_manifest(manifest)


def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise OperationsError("operations manifest contains a duplicate key")
        result[key] = value
    return result


def verify_directory(directory: Path, digest: str) -> tuple[bytes, dict]:
    """Verify an operations version against its own authenticated manifest.

    The version is trusted only when its manifest bytes hash to `digest` (the version's
    identity). The inventory is then the manifest's own file set, compared exactly with
    the directory contents, and every file must hash to the value the manifest declares.
    The running code's inventory is never consulted, so versions with different file
    sets verify the same way. No file is executed here.
    """
    if directory.is_symlink() or not directory.is_dir():
        raise OperationsError("operations version is missing or unsafe")
    raw = read_regular(directory / MANIFEST_NAME)
    if sha256_bytes(raw) != digest:
        raise OperationsError("operations manifest does not match its version identity")
    manifest = read_manifest_bytes(raw)
    entries = {path.name for path in directory.iterdir()}
    if entries != set(manifest["files"]) | {MANIFEST_NAME}:
        raise OperationsError("operations version inventory does not match its manifest")
    for name, expected in manifest["files"].items():
        if sha256_bytes(read_regular(directory / name)) != expected:
            raise OperationsError("operations file digest does not match its manifest")
    return raw, manifest


def read_regular(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise OperationsError("required file is missing or unsafe")
    return path.read_bytes()


def local_candidate_installation(root: Path) -> str:
    """Recognize only a private, path- and project-bound Operations rehearsal."""
    marker = root / LOCAL_CANDIDATE_MARKER
    try:
        if (root != root.resolve() or root.name != "installation"
                or not root.parent.name.startswith("rehearsal-")):
            raise ValueError
        for path, permissions in ((root.parent, 0o700), (root, 0o700), (marker, 0o600)):
            info = path.stat(follow_symlinks=False)
            if path.is_symlink() or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != permissions:
                raise ValueError
        installation = read_regular(root / ".project").decode("ascii").strip()
        if (not re.fullmatch(r"devlog-[0-9a-f]{16}", installation)
                or json.loads(read_regular(marker)) != {
                    "kind": LOCAL_CANDIDATE_REPOSITORY, "productionAuthorization": False,
                    "root": str(root), "installationId": installation,
                }):
            raise ValueError
        return installation
    except (OSError, ValueError, OperationsError) as error:
        raise OperationsError("local Operations requires a marked private rehearsal installation") from error


def release_control_set(directory: Path) -> tuple[str, str] | None:
    """(control-set digest, release version) of one official release directory, or None.

    The directory is trusted only when its manifest bytes hash to the directory name
    and its deployment-manager package hashes to the manifest's own digest. The entry
    points are then read from that package, never from the installation.
    """
    manifest_path = directory / "release-manifest.json"
    if directory.is_symlink() or not directory.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        return None
    raw = manifest_path.read_bytes()
    if sha256_bytes(raw) != directory.name:
        return None
    try:
        manifest = json.loads(raw)
        asset = manifest["artifacts"]["deploymentManager"]
        package = directory / asset["asset"]
        if package.is_symlink() or not package.is_file() or sha256_bytes(package.read_bytes()) != asset["sha256"]:
            return None
        entries = {}
        with tarfile.open(package, "r:gz") as archive:
            for name in ENTRY_POINTS:
                member = archive.getmember(f"tools/standalone/{name}")
                if not member.isfile():
                    return None
                entries[name] = sha256_bytes(archive.extractfile(member).read())
        return control_set_digest(entries), manifest["releaseVersion"]
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError, OperationsError):
        return None


def retained_legacy_control_sets(root: Path) -> dict[str, str]:
    """Control-set digests of retained official releases under an installation's releases/ directory."""
    result: dict[str, str] = {}
    releases = root / "releases"
    if releases.is_symlink() or not releases.is_dir():
        return result
    for directory in releases.iterdir():
        found = release_control_set(directory)
        if found is not None:
            result[found[0]] = found[1]
    return result


def root_entries(root: Path) -> dict[str, bytes] | None:
    data = {}
    for name in ENTRY_POINTS:
        path = root / name
        if path.is_symlink() or not path.is_file():
            return None
        data[name] = path.read_bytes()
    return data


def selected_digest(root: Path) -> str | None:
    selector = root / SELECTOR
    if not selector.exists() and not selector.is_symlink():
        return None
    if selector.is_symlink() or not selector.is_file():
        raise OperationsError("operations selector is unsafe")
    value = selector.read_text(encoding="ascii").strip()
    if not HEX.fullmatch(value):
        raise OperationsError("operations selector is malformed")
    return value


class State:
    def __init__(self, state: str, digest: str | None = None, manifest: dict | None = None,
                 control_set: str | None = None, version: str | None = None):
        self.state = state
        self.digest = digest
        self.manifest = manifest
        self.control_set = control_set
        self.release = version

    def as_dict(self) -> dict:
        return {"state": self.state, "operationsManifestSha256": self.digest,
                "operationsVersion": self.manifest["operationsVersion"] if self.manifest else None,
                "legacyControlSetSha256": self.control_set, "legacyRelease": self.release}


def classify(root: Path) -> State:
    digest = selected_digest(root)
    if digest is not None:
        version = root / VERSIONS_DIR / digest
        _, manifest = verify_directory(version, digest)
        for name in ENTRY_POINTS:
            if read_regular(root / name) != shim_bytes(name):
                raise OperationsError("entry point is not the selected operations shim")
        return State("SELECTED", digest, manifest)
    entries = root_entries(root)
    if entries is None:
        raise OperationsError("installation controls are missing or unsafe")
    retained = retained_legacy_control_sets(root)
    current = control_set_digest({name: sha256_bytes(data) for name, data in entries.items()})
    if current in retained:
        return State("LEGACY", control_set=current, version=retained[current])
    return _partial_or_unknown(root, entries, retained)


def _partial_or_unknown(root: Path, entries: dict[str, bytes], retained: dict[str, str]) -> State:
    """Resume only an interrupted install whose predecessor is fully preserved and retained."""
    rollback_candidates = [path for path in (root / ROLLBACK_DIR).glob("*") if path.is_dir()] \
        if (root / ROLLBACK_DIR).is_dir() else []
    for candidate in rollback_candidates:
        legacy = candidate.name
        if legacy not in retained:
            continue
        try:
            preserved = {name: read_regular(candidate / name) for name in ENTRY_POINTS}
        except OperationsError:
            continue
        if control_set_digest({n: sha256_bytes(d) for n, d in preserved.items()}) != legacy:
            continue
        if all(entries[name] in (shim_bytes(name), preserved[name]) for name in ENTRY_POINTS):
            return State("PARTIAL", control_set=legacy, version=retained[legacy])
    raise OperationsError("installation controls are unknown or locally modified; refusing to proceed")


def _write_atomic(path: Path, data: bytes, mode: int) -> None:
    temporary = path.with_name(f".{path.name}.operations-{os.getpid()}.tmp")
    if temporary.exists() or temporary.is_symlink():
        temporary.unlink()
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fchmod(stream.fileno(), mode)
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    _sync_directory(path.parent)


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def preserve_legacy(root: Path, legacy: str) -> None:
    """Keep a verified copy of the predecessor's root entry points for restoration."""
    destination = root / ROLLBACK_DIR / legacy
    if destination.exists():
        preserved = {name: read_regular(destination / name) for name in ENTRY_POINTS}
        if control_set_digest({n: sha256_bytes(d) for n, d in preserved.items()}) != legacy:
            raise OperationsError("preserved predecessor controls do not match their digest")
        return
    entries = root_entries(root)
    if entries is None or control_set_digest({n: sha256_bytes(d) for n, d in entries.items()}) != legacy:
        raise OperationsError("predecessor controls changed before preservation")
    (root / ROLLBACK_DIR).mkdir(mode=0o700, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=f".{legacy}.preserve-", dir=root / ROLLBACK_DIR))
    try:
        for name, data in entries.items():
            _write_atomic(temporary / name, data, 0o755 if name.endswith(".sh") else 0o600)
        os.replace(temporary, destination)
        _sync_directory(root / ROLLBACK_DIR)
    finally:
        if temporary.exists():
            for child in temporary.iterdir():
                child.unlink()
            temporary.rmdir()


def activate(root: Path, digest: str) -> None:
    _write_atomic(root / SELECTOR, (digest + "\n").encode("ascii"), 0o600)


def extract_archive(archive: Path, destination: Path) -> bytes:
    """Extract exactly the supported inventory from an operations archive; return its manifest bytes."""
    members: dict[str, bytes] = {}
    with tarfile.open(archive, "r:gz") as stream:
        for member in stream.getmembers():
            if not member.isreg() or member.name in members or not FILE_NAME.fullmatch(member.name):
                raise OperationsError("operations archive contains an unexpected member")
            extracted = stream.extractfile(member)
            if extracted is None:
                raise OperationsError("operations archive member is unreadable")
            members[member.name] = extracted.read()
    if MANIFEST_NAME not in members:
        raise OperationsError("operations archive has no manifest")
    manifest = read_manifest_bytes(members[MANIFEST_NAME])
    if set(members) != set(manifest["files"]) | {MANIFEST_NAME}:
        raise OperationsError("operations archive does not match its own manifest")
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, data in members.items():
        _write_atomic(destination / name, data, 0o755 if name.endswith((".sh", ".py")) else 0o600)
    verify_directory(destination, sha256_bytes(members[MANIFEST_NAME]))
    return members[MANIFEST_NAME]


def _restore_previous(root: Path, previous: State) -> None:
    """Return the installation to the state observed before this install attempt.

    SELECTED: re-select the previous version (its bytes were never changed).
    LEGACY or PARTIAL: rewrite the root entry points from the verified predecessor copy kept under
    operations-rollback/, then remove the selector so the predecessor controls are the active ones again.
    """
    if previous.state == "SELECTED":
        activate(root, previous.digest)
        return
    preserved = root / ROLLBACK_DIR / previous.control_set
    for name in ENTRY_POINTS:
        _write_atomic(root / name, read_regular(preserved / name), 0o755)
    if (root / SELECTOR).exists() or (root / SELECTOR).is_symlink():
        (root / SELECTOR).unlink()
        _sync_directory(root)


def install(root: Path, staged: Path, manifest_bytes: bytes, manifest: dict) -> dict:
    """Install a verified operations version. Callers hold the maintenance lock."""
    if manifest["source"]["repository"] == LOCAL_CANDIDATE_REPOSITORY:
        local_candidate_installation(root)
    target = sha256_bytes(manifest_bytes)
    current = classify(root)
    if current.state == "SELECTED" and current.digest == target:
        return {"result": "ALREADY_SELECTED", "operationsManifestSha256": target}
    if current.state == "SELECTED":
        declared = any(item == {"kind": "operations", "operationsManifestSha256": current.digest}
                       for item in manifest["predecessors"])
    elif current.state in {"LEGACY", "PARTIAL"}:
        declared = any(item["kind"] == "legacy-root-controls" and item["controlSetSha256"] == current.control_set
                       for item in manifest["predecessors"])
    else:
        raise OperationsError("installation state is not recognized")
    if not declared:
        raise OperationsError("operations version does not declare the installed predecessor as supported")
    if current.state == "LEGACY":
        preserve_legacy(root, current.control_set)
    if current.state == "PARTIAL":
        preserve_legacy(root, current.control_set)
    version = root / VERSIONS_DIR / target
    if version.exists() or version.is_symlink():
        verify_directory(version, target)
    else:
        (root / VERSIONS_DIR).mkdir(mode=0o700, exist_ok=True)
        temporary = Path(tempfile.mkdtemp(prefix=f".{target}.staging-", dir=root / VERSIONS_DIR))
        try:
            for name in manifest["files"]:
                _write_atomic(temporary / name, read_regular(staged / name),
                              0o755 if name.endswith((".sh", ".py")) else 0o600)
            _write_atomic(temporary / MANIFEST_NAME, manifest_bytes, 0o600)
            verify_directory(temporary, target)
            os.replace(temporary, version)
            _sync_directory(root / VERSIONS_DIR)
        finally:
            if temporary.exists():
                for child in temporary.iterdir():
                    child.unlink()
                temporary.rmdir()
    for name in ENTRY_POINTS:
        if (root / name).is_symlink() or not (root / name).exists() or (root / name).read_bytes() != shim_bytes(name):
            _write_atomic(root / name, shim_bytes(name), 0o755)
    activate(root, target)
    # The selected version must pass its own strict inventory and content verification before INSTALLED is
    # reported. On failure the previous selection is restored, so an invalid version is never left selected.
    try:
        verify_directory(version, target)
    except OperationsError as error:
        _restore_previous(root, current)
        raise OperationsError(
            f"operations version failed post-activation verification; previous state restored: {error}"
        ) from error
    result = classify(root)
    if result.state != "SELECTED" or result.digest != target:
        raise OperationsError("operations activation did not produce the selected version")
    return {"result": "INSTALLED", "operationsManifestSha256": target,
            "operationsVersion": manifest["operationsVersion"], "previousState": current.state}
