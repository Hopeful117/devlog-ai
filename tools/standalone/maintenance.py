#!/usr/bin/env python3
"""Shared per-installation maintenance lock and durable operation record."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys
import time
import uuid


import sys  # installed manager directories stay immutable: no bytecode is written beside them
sys.dont_write_bytecode = True
LOCK_NAME = ".standalone-maintenance.lock"
RECORD_NAME = ".standalone-operation.json"
RECORD_VERSION = 1
OPERATION_ID = re.compile(r"[0-9a-f]{32}")
CONTAINER_ID = re.compile(r"[0-9a-f]{12,64}")
SERVICES = ("postgres", "keycloak", "ai-engine", "core", "frontend")
STARTUP_COMMANDS = {"up", "start", "restart", "create", "run", "unpause", "watch", "scale"}
MUTATING_COMMANDS = STARTUP_COMMANDS | {"stop", "down", "kill", "pause", "rm"}
RELEASE_VERSION = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+-[0-9A-Za-z.-]+")
HISTORICAL_RECORD_NAME = ".historical-migration.json"
HISTORICAL_STAGES = {
    "AUTHORIZED", "SOURCE_STOPPED", "BACKUP_VERIFIED", "RESTORE_POSSIBLE",
    "SOURCE_RESTORED", "KEYCLOAK_EXPORT_POSSIBLE", "KEYCLOAK_EXPORTED",
    "KEYCLOAK_IMPORT_POSSIBLE", "KEYCLOAK_IMPORTED", "FLYWAY_POSSIBLE",
    "FLYWAY_VERIFIED", "TARGET_START_POSSIBLE", "TARGET_STARTED",
    "TARGET_VALIDATED", "CUTOVER_AUTHORIZED", "CUTOVER_COMPLETE",
}
STAGES = {
    "AUTHORIZED", "CONFIRMED", "QUIESCING", "WRITERS_STOPPED", "BACKUP_VERIFIED",
    "STAGING_TARGET", "TARGET_STAGED", "TARGET_IMAGES_READY", "MIGRATION_POSSIBLE",
    "TARGET_SELECTED", "TARGET_CREATED", "TARGET_STARTED", "MIGRATION_VERIFIED",
    "RESTORING_SOURCE", "DEPLOYMENT_VERIFIED", "VERIFIED",
}


class MaintenanceError(Exception):
    pass


def read_historical_record(root: Path) -> dict | None:
    path = root / HISTORICAL_RECORD_NAME
    if not path.exists() and not path.is_symlink():
        return None
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16 * 1024:
        raise MaintenanceError("historical migration record is unsafe")
    info = path.stat(follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
        raise MaintenanceError("historical migration record permissions are unsafe")
    try:
        record = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=lambda pairs: _closed_json_object(pairs),
        )
    except (OSError, UnicodeError, ValueError) as error:
        raise MaintenanceError("historical migration record is unreadable") from error
    expected_fields = {
        "recordVersion", "operationId", "targetInstallationId",
        "sourceFingerprint", "backupSetId", "targetManifestSha256",
        "lastProvenStage", "migration", "writeBoundary", "outcome",
    }
    optional_fields = {"sourceStoppedAt", "tokenSafetyDeadline", "tokenSafetyEvidenceSha256",
                       "keycloakKeyReplacementSha256", "reconciliationSha256"}
    if (type(record) is not dict
            or not expected_fields <= set(record)
            or not set(record) <= expected_fields | optional_fields
            or any(name in record and (type(record[name]) is not int or record[name] <= 0)
                   for name in ("sourceStoppedAt", "tokenSafetyDeadline"))
            or any(name in record and not re.fullmatch(r"[0-9a-f]{64}", str(record[name]))
                   for name in ("tokenSafetyEvidenceSha256", "keycloakKeyReplacementSha256",
                                "reconciliationSha256"))
            or record.get("recordVersion") != 1
            or not re.fullmatch(r"[0-9a-f]{32}", str(record.get("operationId", "")))
            or record.get("targetInstallationId") != installation_identity(root)
            or not re.fullmatch(r"devlog-[0-9a-f]{16}", str(record.get("targetInstallationId", "")))
            or not re.fullmatch(r"[0-9a-f]{64}", str(record.get("sourceFingerprint", "")))
            or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",
                                str(record.get("backupSetId", "")))
            or not re.fullmatch(r"[0-9a-f]{64}", str(record.get("targetManifestSha256", "")))
            or record.get("lastProvenStage") not in HISTORICAL_STAGES
            or record.get("migration") not in {
                "NOT_ATTEMPTED", "POSSIBLE", "SUCCEEDED", "UNKNOWN",
            }
            or record.get("writeBoundary") not in {
                "NONE", "RESTORED_SOURCE_DATA", "NEW_AUTHORITATIVE_TARGET_WRITE",
            }
            or record.get("outcome") not in {
                "IN_PROGRESS", "INTERRUPTED", "UNKNOWN", "SUCCEEDED",
                "FAILED_PRE_MUTATION",
            }):
        raise MaintenanceError("historical migration record identity or state is invalid")
    return record


def _closed_json_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate JSON field")
        value[key] = item
    return value


def historical_operation_pending(root: Path) -> bool:
    record = read_historical_record(root)
    return record is not None and record["outcome"] not in {
        "SUCCEEDED", "FAILED_PRE_MUTATION",
    }


def is_historical_manager(pid: int) -> bool:
    try:
        command = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except OSError:
        return False
    # The manager may be started as "python3 historical_migration.py" (relative)
    # or with an absolute path, so match the script's basename.
    return (
        any(os.path.basename(item) == b"historical_migration.py" for item in command)
        and any(item in {
            b"restore-volumes", b"export-keycloak", b"import-keycloak",
            b"migrate-destination", b"start-target",
            # The authorized cutover release starts the operational profile and
            # must be recognized as the manager, or Compose keeps the maintenance
            # profile and refuses the operational start after the write boundary.
            b"release-target",
        } for item in command)
    )


def has_historical_manager_ancestor(pid: int) -> bool:
    return has_manager_ancestor(pid, is_historical_manager)


def has_manager_ancestor(pid: int, recognize) -> bool:
    current = pid
    for _ in range(64):
        if recognize(current):
            return True
        try:
            raw = Path(f"/proc/{current}/stat").read_text()
            parent = int(raw[raw.rfind(")") + 2:].split()[1])
        except (OSError, ValueError, IndexError):
            return False
        if parent <= 1 or parent == current:
            return False
        current = parent
    return False


def is_fresh_cutover_manager(pid: int) -> bool:
    """Recognize only the bounded fresh-cutover run entry point for its held-lock guards."""
    try:
        command = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except OSError:
        return False
    names = {os.path.basename(item) for item in command if item}
    return (
        b"fresh_cutover.py" in names and b"run" in command
        or b"deploy.py" in names and b"fresh-cutover" in command and b"run" in command
        or b"fresh_cutover.py" in names and b"recover-source" in command
        or b"deploy.py" in names and b"fresh-cutover" in command and b"recover-source" in command
    )


def is_fresh_release_manager(pid: int) -> bool:
    try:
        command = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except OSError:
        return False
    return (any(os.path.basename(arg) == b"historical_migration.py" for arg in command)
            and b"--fresh-backup" in command
            and (b"authorize-cutover" in command or b"release-target" in command))


def is_pre_fence_reconciliation_manager(pid: int) -> bool:
    try:
        command = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except OSError:
        return False
    return (any(os.path.basename(arg) == b"deploy.py" for arg in command)
            and b"fresh-cutover" in command and b"reconcile-pre-fence" in command)


def is_retrospective_operations_reconciliation_manager(root: Path, pid: int) -> bool:
    """Recognize the selected manager's exact, installation-bound retrospective entry point."""
    try:
        command = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        selected = (root / ".active-operations").read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return False
    if (not re.fullmatch(r"[a-f0-9]{64}", selected) or len(command) < 6
            or os.path.basename(command[3]) != b"deploy.py"
            or command[4] != b"reconcile-first-operations-transition"
            or command[5] != os.fsencode(str(root))):
        return False
    return Path(os.fsdecode(command[3])) == root / "operations" / selected / "deploy.py"


def is_operations_activation_manager(pid: int) -> bool:
    """Recognize only the official staged Operations activation entry point."""
    try:
        command = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except OSError:
        return False
    names = {os.path.basename(item) for item in command if item}
    return b"deploy.py" in names and b"install-operations" in command


def owner_manager_mode(root: Path, pid: int) -> str | None:
    """Only a selected Operations manager's exact, typed ownership workflow."""
    try:
        selected = (root / ".active-operations").read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[a-f0-9]{64}", selected):
            return None
        args = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        manager = root / "operations" / selected / "deploy.py"
        if (args[1:6] == [b"-I", b"-B", os.fsencode(manager), b"fresh-cutover", b"owner-recovery"]
                and args[6:7] in ([b"plan"], [b"apply"])):
            return args[6].decode("ascii")
        if (args[1:6] == [b"-I", b"-B", os.fsencode(manager), b"fresh-cutover",
                          b"additive-owner-recovery"]
                and args[6:7] in (
                    [b"enroll"], [b"plan"], [b"apply"], [b"reconcile"],
                    [b"revoke-operator"], [b"revoke-authorization"],
                )):
            return "additive-" + args[6].decode("ascii")
        if (args[1:6] == [b"-I", b"-B", os.fsencode(manager), b"fresh-cutover",
                          b"prospective-baseline"]
                and args[6:7] in (
                    [b"assess"], [b"establish"], [b"reconcile"], [b"revoke"],
                )):
            return "prospective-baseline-" + args[6].decode("ascii")
        # During a protected Operations transition the predecessor manager
        # remains the lock owner after the selector switches. Accept only that
        # exact installed predecessor when the newly selected, digest-verified
        # successor declares it as its direct Operations predecessor.
        if (len(args) >= 5 and args[1:3] == [b"-I", b"-B"]
                and args[4] == b"install-operations"):
            predecessor_manager = Path(os.fsdecode(args[3]))
            predecessor_digest = predecessor_manager.parent.name
            if (predecessor_manager == root / "operations" / predecessor_digest / "deploy.py"
                    and re.fullmatch(r"[0-9a-f]{64}", predecessor_digest)
                    and operations_successor_declares(root, selected, predecessor_digest)):
                return "operations-successor"
            # After an interruption the successor is already selected and may finish its own transition.
            if (predecessor_manager == manager and args[5:6] == [os.fsencode(str(root))]
                    and unfinished_operations_transition(root, selected)):
                return "operations-successor"
    except (OSError, UnicodeError):
        pass
    return None


def unfinished_operations_transition(root: Path, selected: str) -> bool:
    """The selected version has a private, still open transition from a predecessor it exactly declares."""
    try:
        fd = os.open(root / ".operations-transition-history" / selected / "transition.json",
                     os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 1024 * 1024):
                return False
            record = json.loads(stream.read(), object_pairs_hook=_closed_json_object)
        predecessor = record["predecessorManifestSha256"]
        return (record["state"] == "INSTALLING" and record["successorManifestSha256"] == selected
                and record["installationId"] == installation_identity(root)
                and bool(re.fullmatch(r"[0-9a-f]{64}", predecessor)) and predecessor != selected
                and operations_successor_declares(root, selected, predecessor))
    except (OSError, ValueError, KeyError, TypeError, MaintenanceError):
        return False


def operations_successor_declares(root: Path, selected: str, predecessor: str) -> bool:
    """Verify both installed manifests before recognizing a transition manager."""
    try:
        spec = importlib.util.spec_from_file_location(
            "devlog_maintenance_operations", Path(__file__).with_name("operations.py"))
        if spec is None or spec.loader is None:
            return False
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _, successor = module.verify_directory(root / module.VERSIONS_DIR / selected, selected)
        module.verify_directory(root / "operations" / predecessor, predecessor)
        return any(
            item == {"kind": "operations", "operationsManifestSha256": predecessor}
            for item in successor["predecessors"]
        ) and module.sha256_bytes((root / "operations" / predecessor
                                   / module.MANIFEST_NAME).read_bytes()) == predecessor
    except Exception:
        return False


def owner_guard(root, record, fd, command):
    personal_mode = None
    if command.startswith("personal-project-owner:"):
        personal_mode = command.partition(":")[2]
        command = "personal-project-owner"
    baseline_mode = None
    if command.startswith("personal-installation-baseline:"):
        baseline_mode = command.partition(":")[2]
        command = "personal-installation-baseline"
    if fd is None or command not in {
        "recover-project-owner", "personal-project-owner", "personal-installation-baseline",
        "backup", "start",
    }:
        return False
    pid = lock_owner_pid(fd, installation_identity(root))
    mode = owner_manager_mode(root, pid)
    if not mode or not is_ancestor(pid, os.getppid()):
        return False
    if command == "personal-project-owner":
        allowed_manager_modes = {
            "plan": {"additive-plan", "additive-apply"},
            "enroll": {"additive-enroll"},
            "apply": {"additive-apply"},
            "reconcile": {
                "additive-reconcile", "additive-apply", "additive-enroll",
                "additive-revoke-operator", "additive-revoke-authorization",
            },
            "revoke-operator": {"additive-revoke-operator"},
            # An interrupted apply revokes the reconciled ISSUED authorization that it can no longer use.
            "revoke-authorization": {"additive-revoke-authorization", "additive-apply"},
        }.get(personal_mode, set())
        if mode not in allowed_manager_modes:
            return False
    if command == "personal-installation-baseline":
        allowed_manager_modes = {
            "assess": {"prospective-baseline-assess", "prospective-baseline-establish",
                       "prospective-baseline-reconcile"},
            "authorize": {"prospective-baseline-establish"},
            "apply": {"prospective-baseline-establish"},
            "reconcile": {"prospective-baseline-reconcile", "prospective-baseline-establish"},
            "successor": {"operations-successor"},
            # Establishment can revoke a reconciled ISSUED authorization after a lost response.
            "revoke": {"prospective-baseline-revoke", "prospective-baseline-establish"},
        }.get(baseline_mode, set())
        if mode not in allowed_manager_modes:
            return False
        if (baseline_mode == "successor" and not historical_operation_pending(root)
                and released_runtime(root, verify_volumes=True) is not None):
            return True
    if command == "recover-project-owner" and mode.startswith("additive-"):
        return False
    operation_mode = mode.removeprefix("additive-")
    if command in {"backup", "start"}:
        allowed_operation_modes = {
            "backup": {"apply", "enroll", "prospective-baseline-establish"},
            "start": {"apply", "enroll", "prospective-baseline-establish"},
        }[command]
        if operation_mode not in allowed_operation_modes:
            return False
        backup = Path(__file__).with_name("backup.sh")
        def installed_backup(process):
            try:
                args = Path(f"/proc/{process}/cmdline").read_bytes().split(b"\0")
                return args[1:2] == [os.fsencode(backup)] and is_ancestor(pid, process)
            except OSError:
                return False
        if not has_manager_ancestor(os.getppid(), installed_backup):
            return False
    if record is None:
        if historical_operation_pending(root):
            return False
        if command == "personal-project-owner":
            return personal_mode in {
                "enroll", "plan", "apply", "reconcile",
                "revoke-operator", "revoke-authorization",
            }
        if command == "personal-installation-baseline":
            return baseline_mode in {"assess", "authorize", "apply", "reconcile", "successor", "revoke"}
        return command in {"backup", "start"} and operation_mode in {
            "apply", "enroll", "prospective-baseline-establish",
        }
    if (command == "personal-project-owner" and record.get("outcome") == "SUCCEEDED"
            and not historical_operation_pending(root)
            and released_runtime(root, verify_volumes=True) is not None):
        return True
    if (command == "personal-installation-baseline" and record.get("outcome") == "SUCCEEDED"
            and not historical_operation_pending(root)
            and released_runtime(root, verify_volumes=True) is not None):
        return True
    if (command == "personal-installation-baseline" and record
            and source_recovery_succeeded(root, record)
            and not historical_operation_pending(root)
            and released_runtime(root, verify_volumes=True) is not None):
        return True
    fresh = _fresh_cutover_module()
    return (fresh.is_pre_fence_failure(record) and fresh.source_failure_resolved(root, record)
            and not has_runtime_binding(root) and not historical_operation_pending(root))


def is_recoverable_pre_boundary_failure(record: dict | None) -> bool:
    """Allow Operations tooling activation only for a terminal, pre-write source failure."""
    return bool(
        record
        and record.get("outcome") == "FAILED_PRE_BOUNDARY"
        and record.get("stages")
        and record["stages"][-1].get("stage") == "SOURCE_FENCED"
        and not any(stage.get("stage") == "WRITE_BOUNDARY_INTENT"
                    for stage in record["stages"])
    )


def _fresh_cutover_module():
    module_path = Path(__file__).with_name("fresh_cutover.py")
    spec = importlib.util.spec_from_file_location("devlog_maintenance_fresh_cutover", module_path)
    if spec is None or spec.loader is None:
        raise MaintenanceError("fresh cutover journal validator is unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _runtime_identity_module():
    spec = importlib.util.spec_from_file_location(
        "devlog_runtime_identity", Path(__file__).with_name("runtime_identity.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def has_runtime_binding(root: Path) -> bool:
    return any(os.path.lexists(root / name) for name in (".compose-project", ".fresh-cutover-target.json"))


def released_runtime(root: Path, *, verify_volumes=False) -> dict | None:
    if not has_runtime_binding(root):
        return None
    try:
        return _runtime_identity_module().released_binding(root, installation_identity(root),
                                                           verify_volumes=verify_volumes)
    except Exception as error:
        raise MaintenanceError("released Compose runtime identity could not be verified") from error


def runtime_project(root: Path, *, verify_volumes=False) -> str:
    runtime = released_runtime(root, verify_volumes=verify_volumes)
    return runtime["project"] if runtime else installation_identity(root)


def read_fresh_target_record(root: Path) -> dict | None:
    if not has_runtime_binding(root):
        return None
    try:
        binding = _runtime_identity_module().read_binding(root)
        if "source" not in binding:
            released_runtime(root)
            return None
        _, record = _fresh_cutover_module().target_journal(root)
        return record
    except Exception as error:
        raise MaintenanceError("fresh destination binding or source journal is unavailable") from error


def read_fresh_cutover_record(root: Path) -> dict | None:
    path = root / ".fresh-cutover.json"
    if not path.exists() and not path.is_symlink():
        return None
    if path.is_symlink():
        raise MaintenanceError("fresh cutover journal is a symlink")
    try:
        return _fresh_cutover_module().read_journal(root)
    except Exception as error:
        raise MaintenanceError("fresh cutover journal is malformed; Compose changes are blocked") from error


def read_source_recovery_record(root: Path) -> dict | None:
    try:
        return _fresh_cutover_module().read_source_recovery_journal(root)
    except Exception as error:
        raise MaintenanceError("source recovery journal is malformed; Compose changes are blocked") from error


def source_recovery_succeeded(root: Path, fresh_cutover: dict | None) -> bool:
    if fresh_cutover is None or fresh_cutover.get("outcome") != "FAILED_PRE_BOUNDARY":
        return False
    recovery = read_source_recovery_record(root)
    return bool(recovery and recovery.get("state") == "SUCCEEDED"
                and recovery.get("operationId") == fresh_cutover.get("operationId"))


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


def transition_manager(root, pid, failed, *, restore=False):
    """Only the selected absolute Development updater on a reconciled original source."""
    if not failed or has_runtime_binding(root) or historical_operation_pending(root):
        return False
    fresh = _fresh_cutover_module()
    if (not fresh.is_pre_fence_failure(failed)
            or failed.get("binding", {}).get("installationId") != installation_identity(root)
            or not fresh.source_failure_resolved(root, failed)):
        return False
    try:
        selected = fresh.sibling("operations").classify(root)
        manager = root / "operations" / selected.digest / "deploy.py"
        args = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        if selected.state != "SELECTED" or os.path.lexists(root / ".development-policy.json"):
            return False
        if restore:
            if args[1:] != [b"-I", b"-B", os.fsencode(manager), b"restore-restart-policy", os.fsencode(root), b""]:
                return False
            record = read_record(root)
            if not record or record["lastProvenStage"] not in {"DEPLOYMENT_VERIFIED", "VERIFIED"}:
                return False
            distribution = record["target"].get("distribution", {})
            return (record["outcome"] == "SUCCEEDED" and record["migration"] == "SUCCEEDED"
                    and record.get("sourceUpdatePermit", {}).get("state") == "CONSUMED"
                    and record["target"]["manifestSha256"] == fresh.V109_RELEASE
                    and distribution.get("candidateManifestSha256") == fresh.V109_CANDIDATE
                    and distribution.get("operationsManifestSha256") == selected.digest
                    and distribution.get("installationScope") == "ONE_TIME_SOURCE_UPDATE"
                    and fresh.sibling("operations").declares_application_target(
                        selected.manifest, channel="DEVELOPMENT", manifest_sha256=fresh.V109_RELEASE,
                        candidate_sha256=fresh.V109_CANDIDATE))
        return (len(args) == 10
                and args[1:6] == [b"-I", b"-B", os.fsencode(manager), b"development-update", os.fsencode(root)]
                and args[6] == b"sha256:" + fresh.V109_CANDIDATE.encode("ascii")
                and any(isinstance(t, dict) and t.get("channel") == "DEVELOPMENT"
                        and t["releaseManifestSha256"] == fresh.V109_RELEASE
                        and t["candidateManifestSha256"] == args[6][7:].decode("ascii")
                        for t in selected.manifest["applicationTargets"]))
    except (OSError, ValueError, TypeError):
        return False


def transition_guard(root, failed, fd, command):
    if fd is None or command not in {"backup", "pull", "create", "up", "start"}:
        return False
    pid = lock_owner_pid(fd, installation_identity(root))
    if not is_ancestor(pid, os.getppid()) or not transition_manager(root, pid, failed):
        return False
    record = read_record(root)
    if not record or record["outcome"] != "IN_PROGRESS":
        return False
    distribution = record["target"].get("distribution", {})
    candidate = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[6]
    operations = _fresh_cutover_module().sibling("operations")
    selected = operations.classify(root)
    if (distribution.get("installationScope") != "ONE_TIME_SOURCE_UPDATE"
            or distribution.get("operationsManifestSha256") != selected.digest
            or candidate != b"sha256:" + distribution["candidateManifestSha256"].encode("ascii")
            or not operations.declares_application_target(
                selected.manifest, channel="DEVELOPMENT", manifest_sha256=record["target"]["manifestSha256"],
                candidate_sha256=distribution["candidateManifestSha256"])):
        return False
    stage, migration = {
        "backup": ("WRITERS_STOPPED", "NOT_ATTEMPTED"),
        "start": ("RESTORING_SOURCE", "NOT_ATTEMPTED"),
        "pull": ("TARGET_STAGED", "NOT_ATTEMPTED"),
        "create": ("TARGET_SELECTED", "POSSIBLE"),
        "up": ("TARGET_CREATED", "POSSIBLE"),
    }[command]
    return (record["lastProvenStage"] == stage and record["migration"] == migration
            and (command in {"backup", "start"} or
                 (record["backupSetId"] and record.get("sourceUpdatePermit", {}).get("state") == "CONSUMED")))


def acquire(root: Path, timeout: float = 3.0) -> int:
    identity = installation_identity(root)
    fresh_cutover = read_fresh_cutover_record(root)
    recovery_tool_activation = (
        is_operations_activation_manager(os.getpid())
        and (is_recoverable_pre_boundary_failure(fresh_cutover)
             or _fresh_cutover_module().is_pre_fence_failure(fresh_cutover))
    )
    if fresh_cutover is not None and not (
        is_fresh_cutover_manager(os.getpid())
        or is_fresh_release_manager(os.getpid())
        or (is_pre_fence_reconciliation_manager(os.getpid())
            and _fresh_cutover_module().is_pre_fence_failure(fresh_cutover))
        or (is_retrospective_operations_reconciliation_manager(root, os.getpid())
            and _fresh_cutover_module().is_pre_fence_failure(fresh_cutover)
            and _fresh_cutover_module().source_failure_resolved(root, fresh_cutover))
        or (owner_manager_mode(root, os.getpid())
            and _fresh_cutover_module().is_pre_fence_failure(fresh_cutover)
            and _fresh_cutover_module().source_failure_resolved(root, fresh_cutover))
        or source_recovery_succeeded(root, fresh_cutover)
        or recovery_tool_activation
        or transition_manager(root, os.getpid(), fresh_cutover)
        or transition_manager(root, os.getpid(), fresh_cutover, restore=True)
    ):
        raise MaintenanceError("an unresolved fresh cutover blocks other maintenance operations")
    return _acquire_lock(root, identity, timeout)


def _acquire_lock(root: Path, identity: str, timeout: float) -> int:
    """Take and identify the physical lock after the caller has checked its policy."""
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
    released_runtime(root)
    if historical_operation_pending(root):
        record = read_historical_record(root)
        raise MaintenanceError(
            f"unresolved historical migration {record.get('operationId', 'UNKNOWN')} "
            "requires read-only reconciliation"
        )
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
        if not (is_deployment_manager(owner) or is_fresh_cutover_manager(owner)):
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
            # Shared: a check must not exclude other checks or observers. Maintenance holds it exclusively.
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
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
    validate_record_identity(installation_identity(root), record)


def validate_record_identity(installation: str, record: dict) -> None:
    if type(record) is not dict or type(record.get("recordVersion")) is not int or record["recordVersion"] != RECORD_VERSION:
        raise MaintenanceError("operation record shape is invalid")
    required = {
        "recordVersion", "operationId", "installationId", "source", "target",
        "lastProvenStage", "backupSetId", "migration", "outcome",
    }
    if set(record) - {"verifiedContainers", "sourceUpdatePermit"} != required:
        raise MaintenanceError("operation record contains unsupported fields")
    if not OPERATION_ID.fullmatch(str(record["operationId"])):
        raise MaintenanceError("operation record identifier is invalid")
    if record["installationId"] != installation:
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
        if (type(identity) is not dict
                or not {"manifestSha256", "releaseVersion", "components"} <= identity.keys()
                or identity.keys() - {
                    "manifestSha256", "releaseVersion", "components", "distribution",
                }):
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
        if "distribution" in identity:
            distribution = identity["distribution"]
            required_distribution = {
                "channel", "candidateManifestSha256", "payloadDigest",
                "compatibilityEvidenceSha256", "sourceRevision",
                "verificationEvidenceSha256", "operationsManifestSha256",
                "installationScope", "predecessorManifestSha256",
            }
            if (type(distribution) is not dict
                    or not required_distribution <= distribution.keys()
                    or distribution.keys() - (required_distribution | {
                        "sourceUpdatePermitSha256",
                    })
                    or distribution["channel"] != "DEVELOPMENT"
                    or any(not isinstance(distribution[name], str)
                           or not re.fullmatch(r"[0-9a-f]{64}", distribution[name])
                           for name in (
                               "candidateManifestSha256", "verificationEvidenceSha256",
                               "compatibilityEvidenceSha256",
                               "operationsManifestSha256", "predecessorManifestSha256",
                           ))
                    or not re.fullmatch(r"sha256:[0-9a-f]{64}", str(distribution["payloadDigest"]))
                    or not re.fullmatch(r"[0-9a-f]{40}", str(distribution["sourceRevision"]))
                    or distribution["installationScope"] not in {
                        "DISPOSABLE", "PERMANENT_PERSONAL", "ONE_TIME_SOURCE_UPDATE",
                    }):
                raise MaintenanceError(f"{key} Development distribution identity is invalid")
            if ("sourceUpdatePermitSha256" in distribution
                    and (distribution["installationScope"] != "ONE_TIME_SOURCE_UPDATE"
                         or not re.fullmatch(r"[0-9a-f]{64}",
                                             str(distribution["sourceUpdatePermitSha256"])))):
                raise MaintenanceError(f"{key} source-update permit identity is invalid")
    target_distribution = record["target"].get("distribution")
    if (target_distribution is not None
            and target_distribution["predecessorManifestSha256"]
            != record["source"]["manifestSha256"]):
        raise MaintenanceError("Development target predecessor differs from the journal source identity")
    permit = record.get("sourceUpdatePermit")
    if permit is not None:
        expected_permit = {
            "schemaVersion", "permitId", "installationId", "sourceManifestSha256",
            "candidateManifestSha256", "targetManifestSha256", "operationsManifestSha256",
            "predecessorManifestSha256", "backupSetId", "compatibilityEvidenceSha256",
            "confirmationSha256", "state", "permitSha256",
        }
        unsigned = {key: value for key, value in permit.items() if key != "permitSha256"} \
            if type(permit) is dict else {}
        digest = hashlib.sha256(
            json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode("utf-8"),
        ).hexdigest()
        if (type(permit) is not dict or set(permit) != expected_permit
                or type(permit.get("schemaVersion")) is not int or permit["schemaVersion"] != 1
                or not OPERATION_ID.fullmatch(str(permit.get("permitId", "")))
                or permit.get("installationId") != record["installationId"]
                or permit.get("sourceManifestSha256") != record["source"]["manifestSha256"]
                or permit.get("targetManifestSha256") != record["target"]["manifestSha256"]
                or permit.get("candidateManifestSha256")
                != (target_distribution or {}).get("candidateManifestSha256")
                or permit.get("operationsManifestSha256")
                != (target_distribution or {}).get("operationsManifestSha256")
                or permit.get("predecessorManifestSha256")
                != (target_distribution or {}).get("predecessorManifestSha256")
                or permit.get("compatibilityEvidenceSha256")
                != (target_distribution or {}).get("compatibilityEvidenceSha256")
                or permit.get("backupSetId") != record["backupSetId"]
                or permit.get("state") not in {"ISSUED", "CONSUMED"}
                or not re.fullmatch(r"[0-9a-f]{64}", str(permit.get("confirmationSha256", "")))
                or permit.get("permitSha256") != digest
                or (target_distribution or {}).get("installationScope") != "ONE_TIME_SOURCE_UPDATE"
                or (target_distribution or {}).get("sourceUpdatePermitSha256") != digest):
            raise MaintenanceError("source-update permit is invalid or differs from the operation journal")
    if (target_distribution is not None
            and target_distribution.get("installationScope") == "ONE_TIME_SOURCE_UPDATE"
            and (permit is not None) != ("sourceUpdatePermitSha256" in target_distribution)):
        raise MaintenanceError("source-update permit and journal binding are incomplete")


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
            "backup-guard", "run-locked", "runtime-project",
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
    if args.operation == "runtime-project":
        print(runtime_project(root, verify_volumes=True))
    elif args.operation == "run-locked":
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
        if (command in MUTATING_COMMANDS or command == "personal-project-owner"
                or command.startswith("personal-installation-baseline:") or args.fd):
            fd = validate_inherited(root, args.fd or "")
        historical = read_historical_record(root)
        fresh_cutover = read_fresh_cutover_record(root)
        personal_owner_command = command.startswith("personal-project-owner:")
        personal_baseline_command = command.startswith("personal-installation-baseline:")
        if personal_owner_command and not owner_guard(root, fresh_cutover, fd, command):
            raise MaintenanceError("personal ownership recovery requires its exact selected Operations action")
        if personal_baseline_command and not owner_guard(root, fresh_cutover, fd, command):
            raise MaintenanceError("prospective baseline requires its exact selected Operations action")
        if (personal_owner_command
                and (fresh_cutover is None or fresh_cutover.get("outcome") == "SUCCEEDED")
                and released_runtime(root, verify_volumes=True) is None):
            raise MaintenanceError("personal ownership recovery requires a verified released installation")
        if (personal_baseline_command
                and (fresh_cutover is None or fresh_cutover.get("outcome") == "SUCCEEDED")
                and released_runtime(root, verify_volumes=True) is None):
            raise MaintenanceError("prospective baseline requires a verified released installation")
        if fresh_cutover is not None and not source_recovery_succeeded(root, fresh_cutover):
            recovery = read_source_recovery_record(root)
            source_recovery_start = (
                command == "start"
                and os.environ.get("DEVLOG_SOURCE_RECOVERY") == "true"
                and is_recoverable_pre_boundary_failure(fresh_cutover)
                and recovery is not None and recovery["state"] == "IN_PROGRESS"
                and recovery["operationId"] == fresh_cutover["operationId"]
                and recovery["events"][-1]["stage"] == "SOURCE_START_REQUESTED"
                and recovery["events"][-2]["evidence"].get("sourceFenceSha256")
                == fresh_cutover["binding"]["sourceFenceSha256"]
                and fd is not None
                and is_fresh_cutover_manager(lock_owner_pid(fd, installation_identity(root)))
                and has_manager_ancestor(os.getppid(), is_fresh_cutover_manager)
            )
            if (command not in {"ps", "stop", "config"} and not source_recovery_start
                    and not transition_guard(root, fresh_cutover, fd, command)
                    and not owner_guard(root, fresh_cutover, fd, command)):
                raise MaintenanceError("an unresolved fresh cutover blocks Compose changes")
        fresh_target = read_fresh_target_record(root)
        if fresh_target is not None:
            stage = fresh_target["stages"][-1]["stage"]
            safe = os.environ.get("DEVLOG_RECOVERY_SAFE_MODE") == "true"
            preparing = (safe and fresh_target["outcome"] == "IN_PROGRESS"
                         and stage in {"SOURCE_BACKUP_VERIFIED", "TARGET_RECONSTRUCTED"}
                         and has_manager_ancestor(os.getppid(), is_fresh_cutover_manager)
                         and command in {"create", "up", "exec", "ps", "stop", "config"})
            owner = lock_owner_pid(fd, installation_identity(root)) if fd is not None else -1
            releasing = (not safe and fresh_target["outcome"] == "IN_PROGRESS"
                         and stage == "WRITE_BOUNDARY_INTENT" and command in {"create", "up"}
                         and is_fresh_release_manager(owner) and is_ancestor(owner, os.getppid()))
            if not (preparing or releasing or command in {"ps", "config"}):
                raise MaintenanceError("fresh destination is closed pending its separate cutover")
        elif has_runtime_binding(root):
            if os.environ.get("DEVLOG_RECOVERY_SAFE_MODE") == "true":
                raise MaintenanceError("released Compose runtime cannot use the recovery profile")
            released_runtime(root, verify_volumes=command in MUTATING_COMMANDS | {
                "exec", "provision-first-project", "assign-project-owner", "recover-project-owner",
                "personal-project-owner",
                "personal-project-owner:plan", "personal-project-owner:enroll",
                "personal-project-owner:apply", "personal-project-owner:reconcile",
                "personal-project-owner:revoke-operator",
                "personal-project-owner:revoke-authorization",
            })
        if historical and historical["outcome"] not in {"SUCCEEDED", "FAILED_PRE_MUTATION"}:
            owner = lock_owner_pid(fd, installation_identity(root)) if fd is not None else -1
            historical_start_allowed = (
                command in {"create", "up"}
                and historical["outcome"] == "IN_PROGRESS"
                and os.environ.get("DEVLOG_RECOVERY_SAFE_MODE") == "true"
                and is_historical_manager(owner)
                and is_ancestor(owner, os.getppid())
                and (
                    (
                        historical["lastProvenStage"] == "KEYCLOAK_IMPORT_POSSIBLE"
                        and historical["migration"] == "NOT_ATTEMPTED"
                    )
                    or (
                        historical["lastProvenStage"] == "TARGET_START_POSSIBLE"
                        and historical["migration"] == "POSSIBLE"
                        # Story 0297: no token-serving start before the
                        # journaled Keycloak revocation-safety deadline.
                        # Story 0297: imported realm keys proven disabled.
                        and re.fullmatch(r"[0-9a-f]{64}", str(
                            historical.get("keycloakKeyReplacementSha256", "")))
                        and type(historical.get("tokenSafetyDeadline")) is int
                        and time.time() >= historical["tokenSafetyDeadline"]
                    )
                )
            )
            # Story 0297 operational transition: only after the authorized release
            # journaled the new-write boundary, and only from the historical manager.
            historical_cutover_allowed = (
                command in {"create", "up"}
                and historical["outcome"] == "IN_PROGRESS"
                and os.environ.get("DEVLOG_RECOVERY_SAFE_MODE") != "true"
                and historical["lastProvenStage"] == "CUTOVER_AUTHORIZED"
                and historical["writeBoundary"] == "NEW_AUTHORITATIVE_TARGET_WRITE"
                and historical["migration"] == "SUCCEEDED"
                and fd is not None
                and is_historical_manager(lock_owner_pid(fd, installation_identity(root)))
                and is_ancestor(lock_owner_pid(fd, installation_identity(root)), os.getppid())
            )
            if not (historical_start_allowed or historical_cutover_allowed):
                raise MaintenanceError(
                    f"unresolved historical migration {historical.get('operationId', 'UNKNOWN')} "
                    "blocks Compose changes"
                )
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
        fresh_target = read_fresh_target_record(root)
        if fresh_target is not None:
            raise MaintenanceError("fresh destination backup is blocked pending its separate cutover")
        released_runtime(root, verify_volumes=True)
        fresh_cutover = read_fresh_cutover_record(root)
        if (fresh_cutover is not None and not owner_guard(root, fresh_cutover, fd, "backup")
                and not transition_guard(root, fresh_cutover, fd, "backup")):
            owner = lock_owner_pid(fd, installation_identity(root))
            if (not is_fresh_cutover_manager(owner) or not is_ancestor(owner, os.getppid())
                    or fresh_cutover.get("outcome") != "IN_PROGRESS"
                    or fresh_cutover["stages"][-1]["stage"] != "SOURCE_FENCED"):
                raise MaintenanceError("standalone backup is blocked by an unresolved fresh cutover")
            print("fresh-cutover")
            return
        if historical_operation_pending(root):
            raise MaintenanceError("an unresolved historical migration blocks standalone backup")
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
        historical = read_historical_record(root)
        fresh_cutover = read_fresh_cutover_record(root)
        if fresh_cutover is not None and not source_recovery_succeeded(root, fresh_cutover):
            print("maintenance")
            return
        fresh_target = read_fresh_target_record(root)
        if (fresh_target is not None and fresh_target["outcome"] == "IN_PROGRESS"
                and fresh_target["stages"][-1]["stage"] == "WRITE_BOUNDARY_INTENT"
                and has_manager_ancestor(os.getppid(), is_fresh_release_manager)):
            print("maintenance")
            return
        if historical and historical["outcome"] not in {"SUCCEEDED", "FAILED_PRE_MUTATION"}:
            if (historical["lastProvenStage"] == "TARGET_START_POSSIBLE"
                    and historical["migration"] == "SUCCEEDED"
                    and has_historical_manager_ancestor(os.getppid())):
                print("steady")
            elif (historical["outcome"] == "IN_PROGRESS"
                    and historical["lastProvenStage"] == "CUTOVER_AUTHORIZED"
                    and historical["writeBoundary"] == "NEW_AUTHORITATIVE_TARGET_WRITE"
                    and historical["migration"] == "SUCCEEDED"
                    and has_historical_manager_ancestor(os.getppid())):
                # Story 0297: the authorized release crossed the new-write boundary;
                # the operational (non-maintenance) profile applies from here on.
                print("steady")
            else:
                print("maintenance")
            return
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
