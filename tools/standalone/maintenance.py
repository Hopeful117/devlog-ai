#!/usr/bin/env python3
"""Shared per-installation maintenance lock and durable operation record."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import time
import uuid


LOCK_NAME = ".standalone-maintenance.lock"
RECORD_NAME = ".standalone-operation.json"
RECORD_VERSION = 1
OPERATION_ID = re.compile(r"[0-9a-f]{32}")
CONTAINER_ID = re.compile(r"[0-9a-f]{12,64}")
SERVICES = ("postgres", "keycloak", "ai-engine", "core", "frontend")
STARTUP_COMMANDS = {"up", "start", "restart", "create", "run", "unpause", "watch", "scale"}
MUTATING_COMMANDS = STARTUP_COMMANDS | {"stop", "down", "kill", "pause", "rm"}
RELEASE_VERSION = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+-[0-9A-Za-z.-]+")
STAGES = {
    "AUTHORIZED", "CONFIRMED", "QUIESCING", "WRITERS_STOPPED", "BACKUP_VERIFIED",
    "STAGING_TARGET", "TARGET_STAGED", "TARGET_IMAGES_READY", "MIGRATION_POSSIBLE",
    "TARGET_SELECTED", "TARGET_CREATED", "TARGET_STARTED", "MIGRATION_VERIFIED",
    "RESTORING_SOURCE", "DEPLOYMENT_VERIFIED", "VERIFIED",
}


class MaintenanceError(Exception):
    pass


def canonical_root(value: str | Path) -> Path:
    root = Path(value)
    if root.is_symlink() or not root.is_dir():
        raise MaintenanceError("installation root must be an existing non-symlink directory")
    resolved = root.resolve(strict=True)
    if resolved != root.absolute():
        raise MaintenanceError("installation root must be canonical")
    return resolved


def installation_identity(root: Path) -> str:
    project = root / ".project"
    if project.is_symlink() or not project.is_file():
        raise MaintenanceError("supported installation identity is missing or unsafe")
    identity = project.read_text().strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}", identity):
        raise MaintenanceError("supported installation identity is malformed")
    return identity


def acquire(root: Path, timeout: float = 3.0) -> int:
    identity = installation_identity(root)
    path = root / LOCK_NAME
    if path.is_symlink():
        raise MaintenanceError("maintenance lock path is a symlink")
    fd = os.open(
        path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600,
    )
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
        os.close(fd)
        raise MaintenanceError("maintenance lock is not a private regular file")
    deadline = time.monotonic() + timeout
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.ftruncate(fd, 0)
            os.write(fd, f"{identity} {os.getpid()}\n".encode())
            os.fsync(fd)
            return fd
        except BlockingIOError:
            if time.monotonic() >= deadline:
                try:
                    os.lseek(fd, 0, os.SEEK_SET)
                    owner = os.read(fd, 256).decode("ascii").strip().split()
                    operation = read_record(root)
                    if len(owner) == 2 and owner[0] == identity and owner[1].isdigit():
                        operation_id = (
                            operation.get("operationId", "none") if operation else "none"
                        )
                        detail = f"operation {operation_id}, owner process {owner[1]}"
                    else:
                        detail = "owner metadata UNKNOWN"
                except (OSError, UnicodeError, MaintenanceError):
                    detail = "owner metadata UNKNOWN"
                os.close(fd)
                raise MaintenanceError(f"maintenance is busy ({detail}); retry after it completes")
            time.sleep(min(0.1, max(0, deadline - time.monotonic())))


def assert_available(root: Path, inherited_fd: int | None = None) -> None:
    record = read_record(root)
    if record and record["lastProvenStage"] == "DEPLOYMENT_VERIFIED":
        raise MaintenanceError("verified deployment requires restore-restart-policy before further maintenance")
    if record and record.get("outcome") not in {"SUCCEEDED", "FAILED_PRE_MIGRATION"}:
        raise MaintenanceError(
            f"unresolved operation {record['operationId']} requires read-only reconciliation"
        )
    path = root / LOCK_NAME
    if path.is_symlink():
        raise MaintenanceError("maintenance lock path is a symlink")
    if not path.exists():
        if inherited_fd is not None:
            raise MaintenanceError("held maintenance lock path is missing")
        return
    if inherited_fd is not None:
        fd = validate_inherited(root, inherited_fd)
        owner = lock_owner_pid(fd, installation_identity(root))
        if not is_deployment_manager(owner):
            raise MaintenanceError("maintenance lock is not owned by the deployment manager")
        return
    fd = os.open(
        path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0),
    )
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
            raise MaintenanceError("maintenance lock is not a private regular file")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise MaintenanceError("maintenance is busy; retry after the current operation") from error
    finally:
        os.close(fd)


def acquire_observation_lock(root: Path) -> int:
    fd = os.open(root / LOCK_NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
            raise MaintenanceError("maintenance lock is not a private regular file")
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError as error:
        os.close(fd)
        raise MaintenanceError("maintenance is busy; cannot reconcile a running operation") from error
    except Exception:
        os.close(fd)
        raise
    return fd


def lock_owner_pid(fd: int, identity: str) -> int:
    os.lseek(fd, 0, os.SEEK_SET)
    try:
        parts = os.read(fd, 256).decode("ascii").strip().split()
        if len(parts) != 2 or parts[0] != identity or not parts[1].isdigit():
            raise MaintenanceError("maintenance lock owner metadata is invalid")
        return int(parts[1])
    except (OSError, UnicodeError) as error:
        raise MaintenanceError("maintenance lock owner metadata is unreadable") from error


def is_ancestor(pid: int, child: int) -> bool:
    current = child
    for _ in range(64):
        if current == pid:
            return True
        try:
            raw = Path(f"/proc/{current}/stat").read_text()
            fields = raw[raw.rfind(")") + 2:].split()
            parent = int(fields[1])
        except (OSError, ValueError, IndexError):
            return False
        if parent <= 1 or parent == current:
            return False
        current = parent
    return False


def is_deployment_manager(pid: int) -> bool:
    try:
        command = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except OSError:
        return False
    return any(item.endswith(b"/deploy.py") for item in command)


def validate_inherited(root: Path, fd_value: str | int) -> int:
    identity = installation_identity(root)
    try:
        fd = int(fd_value)
        info = os.fstat(fd)
        path_info = os.stat(root / LOCK_NAME, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or (info.st_dev, info.st_ino) != (
            path_info.st_dev, path_info.st_ino
        ):
            raise MaintenanceError("inherited maintenance descriptor does not identify this installation")
        # A new open must conflict, while the inherited open-file description
        # must already own the lock. Never let a stale descriptor acquire it.
        probe = os.open(root / LOCK_NAME, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            try:
                fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                raise MaintenanceError("a valid held maintenance lock descriptor is required")
        finally:
            os.close(probe)
        lock_owner_pid(fd, identity)
        return fd
    except (OSError, ValueError, UnicodeError) as error:
        raise MaintenanceError("a valid held maintenance lock descriptor is required") from error


def read_record(root: Path) -> dict | None:
    path = root / RECORD_NAME
    if not path.exists() and not path.is_symlink():
        return None
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16 * 1024:
        raise MaintenanceError("operation record is unsafe")
    info = path.stat(follow_symlinks=False)
    if (info.st_uid != os.geteuid() or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) & 0o077):
        raise MaintenanceError("operation record permissions or ownership are unsafe")
    def unique(pairs):
        record = dict(pairs)
        if len(record) != len(pairs):
            raise MaintenanceError("operation record has duplicate fields")
        return record

    try:
        record = json.loads(path.read_text(), object_pairs_hook=unique)
    except (OSError, ValueError) as error:
        raise MaintenanceError("operation record is unreadable or malformed") from error
    validate_record(root, record)
    return record


def validate_record(root: Path, record: dict) -> None:
    if type(record) is not dict or type(record.get("recordVersion")) is not int or record["recordVersion"] != RECORD_VERSION:
        raise MaintenanceError("operation record shape is invalid")
    required = {
        "recordVersion", "operationId", "installationId", "source", "target",
        "lastProvenStage", "backupSetId", "migration", "outcome",
    }
    if set(record) - {"verifiedContainers"} != required:
        raise MaintenanceError("operation record contains unsupported fields")
    if not OPERATION_ID.fullmatch(str(record["operationId"])):
        raise MaintenanceError("operation record identifier is invalid")
    if record["installationId"] != installation_identity(root):
        raise MaintenanceError("operation record belongs to another installation")
    if any(not isinstance(record[key], str) for key in (
        "installationId", "lastProvenStage", "migration", "outcome"
    )):
        raise MaintenanceError("operation record fields are invalid")
    if record["migration"] not in {"NOT_ATTEMPTED", "POSSIBLE", "SUCCEEDED", "UNKNOWN"}:
        raise MaintenanceError("operation record migration state is unsupported")
    outcome = record["outcome"]
    if outcome not in {"IN_PROGRESS", "INTERRUPTED", "UNKNOWN", "SUCCEEDED", "FAILED_PRE_MIGRATION"}:
        raise MaintenanceError("operation record outcome is unsupported")
    stage = record["lastProvenStage"]
    if stage not in STAGES:
        raise MaintenanceError("operation record stage is unsupported")
    if (((outcome == "SUCCEEDED") != (stage in {"DEPLOYMENT_VERIFIED", "VERIFIED"}))
            or (outcome == "SUCCEEDED" and record["migration"] != "SUCCEEDED")
            or (outcome == "FAILED_PRE_MIGRATION" and record["migration"] != "NOT_ATTEMPTED")):
        raise MaintenanceError("operation record outcome contradicts the migration state")
    backup_id = record["backupSetId"]
    if not isinstance(backup_id, str) or (backup_id and not re.fullmatch(r"[a-f0-9-]{36}", backup_id)):
        raise MaintenanceError("operation record backup identity is invalid")
    if outcome == "SUCCEEDED" and not backup_id:
        raise MaintenanceError("verified deployment requires the backup identity")
    if stage == "DEPLOYMENT_VERIFIED" or "verifiedContainers" in record:
        containers = record.get("verifiedContainers")
        if (outcome != "SUCCEEDED" or type(containers) is not dict
                or containers.keys() != set(SERVICES)
                or any(not isinstance(value, str) or not CONTAINER_ID.fullmatch(value)
                       for value in containers.values())
                or len(set(containers.values())) != len(SERVICES)):
            raise MaintenanceError("verified deployment container identities are invalid")
    for key in ("source", "target"):
        identity = record[key]
        if type(identity) is not dict or identity.keys() != {
            "manifestSha256", "releaseVersion", "components",
        }:
            raise MaintenanceError(f"{key} release identity has an unsupported shape")
        if (not isinstance(identity["manifestSha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", identity["manifestSha256"])
                or not isinstance(identity["releaseVersion"], str)
                or len(identity["releaseVersion"]) > 128
                or not RELEASE_VERSION.fullmatch(identity["releaseVersion"])
                or type(identity["components"]) is not dict
                or identity["components"].keys() != {
                    "core", "ai-engine", "frontend", "mcpSha256",
                    "standaloneSha256", "postgresImageSha256", "keycloakImageSha256",
                }
                or any(not isinstance(value, str)
                       or not re.fullmatch(r"[0-9a-f]{64}", value)
                       for value in identity["components"].values())):
            raise MaintenanceError(f"{key} release identity is invalid")


def write_record(root: Path, record: dict) -> None:
    validate_record(root, record)
    path = root / RECORD_NAME
    if path.is_symlink():
        raise MaintenanceError("operation record path is a symlink")
    temp = root / f".{RECORD_NAME}.{uuid.uuid4().hex}.tmp"
    data = (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode()
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        directory_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        temp.unlink(missing_ok=True)


def new_record(root: Path, source: dict, target: dict) -> dict:
    return {
        "recordVersion": RECORD_VERSION,
        "operationId": uuid.uuid4().hex,
        "installationId": installation_identity(root),
        "source": source,
        "target": target,
        "lastProvenStage": "AUTHORIZED",
        "backupSetId": "",
        "migration": "NOT_ATTEMPTED",
        "outcome": "IN_PROGRESS",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "operation", choices=(
            "validate-lock", "compose-guard", "compose-release-guard", "compose-profile",
            "backup-guard", "run-locked",
        )
    )
    parser.add_argument("root")
    parser.add_argument("--fd")
    parser.add_argument("--timeout", type=float, default=3.0)
    parser.add_argument("--compose-command", default="")
    args, command_args = parser.parse_known_args()
    if command_args and args.operation != "run-locked":
        parser.error("unexpected maintenance arguments")
    root = canonical_root(args.root)
    installation_identity(root)
    if args.operation == "run-locked":
        if args.compose_command not in {"backup.sh", "compose.sh"}:
            parser.error("explicit supported maintenance entrypoint required")
        fd = acquire(root)
        os.set_inheritable(fd, True)
        os.environ["DEVLOG_MAINTENANCE_FD"] = str(fd)
        script = str(root / args.compose_command)
        if not command_args or command_args[0] != "--":
            parser.error("maintenance entrypoint arguments must follow --")
        os.execv(script, [script, *command_args[1:]])
    elif args.operation == "validate-lock":
        validate_inherited(root, args.fd or "")
    elif args.operation == "compose-guard":
        record = read_record(root)
        command = args.compose_command
        fd = None
        if command in MUTATING_COMMANDS or args.fd:
            fd = validate_inherited(root, args.fd or "")
        if (record and record["lastProvenStage"] == "DEPLOYMENT_VERIFIED"
                and command in STARTUP_COMMANDS | {"down", "rm"}):
            raise MaintenanceError("verified deployment requires restore-restart-policy")
        if record and record.get("outcome") not in {"SUCCEEDED", "FAILED_PRE_MIGRATION"}:
            if command in STARTUP_COMMANDS:
                owner = lock_owner_pid(fd, installation_identity(root))
                allowed = (
                    command == "create" and record["migration"] == "POSSIBLE"
                    and record["lastProvenStage"] == "TARGET_SELECTED"
                    or command == "up" and record["migration"] == "POSSIBLE"
                    and record["lastProvenStage"] == "TARGET_CREATED"
                    or command == "start" and record["migration"] == "NOT_ATTEMPTED"
                    and record["lastProvenStage"] == "RESTORING_SOURCE"
                )
                if (not allowed or record["outcome"] != "IN_PROGRESS"
                        or not is_deployment_manager(owner) or not is_ancestor(owner, os.getppid())):
                    raise MaintenanceError("an unresolved deployment blocks service startup")
    elif args.operation == "backup-guard":
        fd = validate_inherited(root, args.fd or "")
        record = read_record(root)
        if record and record["lastProvenStage"] == "DEPLOYMENT_VERIFIED":
            raise MaintenanceError("verified deployment requires restore-restart-policy before backup")
        if record and record.get("outcome") not in {"SUCCEEDED", "FAILED_PRE_MIGRATION"}:
            owner = lock_owner_pid(fd, installation_identity(root))
            if (not is_deployment_manager(owner) or not is_ancestor(owner, os.getppid())
                    or record["lastProvenStage"] != "WRITERS_STOPPED"
                    or record["migration"] != "NOT_ATTEMPTED"):
                raise MaintenanceError("an unresolved deployment blocks independent backup")
            print("deployment")
        else:
            print("independent")
    elif args.operation == "compose-release-guard":
        fd = validate_inherited(root, args.fd or "")
        owner = lock_owner_pid(fd, installation_identity(root))
        record = read_record(root)
        if (not is_deployment_manager(owner) or not is_ancestor(owner, os.getppid())
                or not re.fullmatch(r"[0-9a-f]{64}", args.compose_command)
                or not record or record.get("outcome") != "IN_PROGRESS"
                or record.get("target", {}).get("manifestSha256") != args.compose_command):
            raise MaintenanceError("staged release selection requires the held deployment-manager lock")
        release_dir = root / "releases" / args.compose_command
        manifest = release_dir / "release-manifest.json"
        if (manifest.is_symlink() or not manifest.is_file()
                or hashlib.sha256(manifest.read_bytes()).hexdigest() != args.compose_command):
            raise MaintenanceError("staged release manifest identity is invalid")
    elif args.operation == "compose-profile":
        record = read_record(root)
        if (record and record.get("outcome") not in {"SUCCEEDED", "FAILED_PRE_MIGRATION"}
                and (not args.compose_command or record["target"]["manifestSha256"] == args.compose_command)
                and record.get("migration") in {"POSSIBLE", "UNKNOWN"}):
            print("maintenance")
        else:
            print("steady")


if __name__ == "__main__":
    try:
        main()
    except MaintenanceError as error:
        sys.exit(f"Maintenance blocked: {error}")
