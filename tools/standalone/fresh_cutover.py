#!/usr/bin/env python3
"""Story 0297: bounded fresh-cluster production cutover, with its journal and operator entry point.

The operation runs the ten steps in order: read-only preflight and operator authorization, maintenance lock,
continuous source writer fencing, fresh authenticated backup, fresh-cluster reconstruction, controlled target
validation, cutover authorization, durable write-boundary intent, target activation, final verification.

Safety rules enforced here, not by the operator:
- Every journal advance is a compare-and-swap under an exclusive lock: a stale in-memory record is refused.
- Every stage binds to the operation, installation, source volume, backup set and target project. A later
  stage that names a different identity is refused.
- The maintenance lock is verified as held by this process, not accepted as a declared value.
- Pointer rollback needs fresh, live observations of source integrity and target fencing. A verified backup
  or a journal flag alone never proves them.
- WRITE_BOUNDARY_INTENT is journaled before activation. After it, no automatic pointer rollback and no
  historical restart: failures are forward-recovery only.
- Target activation fails closed: its pointer mechanism is not validated, so the default action refuses.

Nothing here runs against production unless the operator invokes `run` with explicit authorization digests.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
import uuid

JOURNAL_NAME = ".fresh-cutover.json"
LOCK_NAME = ".fresh-cutover.lock"
JOURNAL_VERSION = 1
OBSERVATION_MAX_AGE_SECONDS = 300
STAGES = (
    "AUTHORIZED",
    "PREFLIGHT_PASSED",
    "MAINTENANCE_LOCKED",
    "SOURCE_FENCED",
    "SOURCE_BACKUP_VERIFIED",
    "TARGET_RECONSTRUCTED",
    "TARGET_VALIDATED",
    "CUTOVER_AUTHORIZED",
    "WRITE_BOUNDARY_INTENT",
    "TARGET_ACTIVATED",
    "CUTOVER_COMPLETE",
)
BOUNDARY_STAGE = "WRITE_BOUNDARY_INTENT"
TERMINAL_OUTCOMES = {"SUCCEEDED", "FAILED_PRE_BOUNDARY", "FORWARD_RECOVERY_REQUIRED"}
SHA256 = re.compile(r"[0-9a-f]{64}")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class CutoverBlocked(Exception):
    """A refused transition, rollback or journal state. Messages name the rule, never a secret or row value."""


def _is_sha256(value) -> bool:
    return isinstance(value, str) and SHA256.fullmatch(value) is not None


def _is_uuid(value) -> bool:
    return isinstance(value, str) and UUID.fullmatch(value) is not None


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_pass(value) -> bool:
    return value == "PASS"


def _is_true(value) -> bool:
    return value is True


# Evidence every stage must carry before it is journaled. Identity fields are checked against the binding.
EVIDENCE_RULES = {
    "AUTHORIZED": {
        "operatorAuthorizationSha256": _is_sha256,
        "targetInstallationId": lambda v: isinstance(v, str) and v.startswith("devlog-"),
    },
    "PREFLIGHT_PASSED": {
        "preflight": lambda v: v == "PASS",
        "historicalOperationsResolved": _is_true,
    },
    "MAINTENANCE_LOCKED": {
        "maintenanceLock": lambda v: v == "HELD",
        "lockOwnerPid": lambda v: _is_int(v) and v > 0,
    },
    "SOURCE_FENCED": {
        "sourceWritersFenced": _is_true,
        "writersRunning": lambda v: v == [],
        "sourceStoppedAt": lambda v: _is_int(v) and v > 0,
        "sourceVolumeIdentity": _is_sha256,
    },
    "SOURCE_BACKUP_VERIFIED": {
        "backupSetId": _is_uuid,
        "backupVerification": lambda v: v == "VERIFIED",
        "backupSourceStoppedAt": lambda v: _is_int(v) and v > 0,
        "sourceVolumeIdentity": _is_sha256,
    },
    "TARGET_RECONSTRUCTED": {
        "backupSetId": _is_uuid,
        "targetProject": lambda v: isinstance(v, str) and v.startswith("dlrestore-"),
        "targetVolumeIdentity": _is_sha256,
        "reconstructionReportSha256": _is_sha256,
        "catalogFingerprintIdentical": _is_true,
        "rowCountsIdentical": _is_true,
        "bootstrapRoleRecreatedAsApplicationRole": lambda v: v is False,
        "roleModel": lambda v: v == "LEAST_PRIVILEGED",
        "keycloakDatabaseIsolated": _is_true,
        "targetServicesStopped": _is_true,
    },
    "TARGET_VALIDATED": {
        "targetProject": lambda v: isinstance(v, str) and v.startswith("dlrestore-"),
        "flywayV108Direct": lambda v: v == "SUCCEEDED",
        "reservationProtection": _is_pass,
        "keycloakUserAuthentication": _is_pass,
        "keycloakOperatorConfirmationSha256": _is_sha256,
        "aiCredentialDecryptability": _is_pass,
        "projectHistoryCheck": _is_pass,
        "installationIdentity": lambda v: v == "PRESENT_EXACT",
        "configurationVerified": _is_true,
        "servicesHealthy": lambda v: v == 5,
    },
    "CUTOVER_AUTHORIZED": {
        "cutoverAuthorizationSha256": _is_sha256,
        "boundBackupSetId": _is_uuid,
        "boundTargetProject": lambda v: isinstance(v, str) and v.startswith("dlrestore-"),
    },
    "WRITE_BOUNDARY_INTENT": {
        "writeBoundary": lambda v: v == "NEW_AUTHORITATIVE_TARGET_WRITE",
        "intentRecordedBeforeActivation": _is_true,
    },
    "TARGET_ACTIVATED": {
        "activatedProject": lambda v: isinstance(v, str) and v.startswith("dlrestore-"),
        "servicesHealthy": lambda v: v == 5,
        "sourceVolumeUnchanged": _is_true,
    },
    "CUTOVER_COMPLETE": {
        "finalVerification": _is_pass,
    },
}


def _observation_fresh(observation: dict | None, now: float) -> bool:
    if not isinstance(observation, dict) or not _is_int(observation.get("observedAt")):
        return False
    age = now - observation["observedAt"]
    return -5 <= age <= OBSERVATION_MAX_AGE_SECONDS


def _binding_of(record: dict) -> dict:
    return record["binding"]


def _validate_record(record) -> None:
    """Reject malformed, reordered or conflicting journal state before any decision is made on it."""
    if not isinstance(record, dict) or record.get("version") != JOURNAL_VERSION:
        raise CutoverBlocked("cutover journal version is unsupported or missing")
    if not _is_uuid(record.get("operationId")):
        raise CutoverBlocked("cutover journal operation identity is malformed")
    stages = record.get("stages")
    if not isinstance(stages, list) or len(stages) > len(STAGES):
        raise CutoverBlocked("cutover journal stage list is malformed")
    names = [entry.get("stage") if isinstance(entry, dict) else None for entry in stages]
    if names != list(STAGES[:len(names)]):
        raise CutoverBlocked("cutover journal stages are out of order or unknown")
    if record.get("revision") != len(stages):
        raise CutoverBlocked("cutover journal revision does not match its stages")
    binding = record.get("binding")
    if not isinstance(binding, dict) or not str(binding.get("installationId", "")).startswith("devlog-"):
        raise CutoverBlocked("cutover journal binding is malformed")
    if record.get("outcome") not in {"IN_PROGRESS", *TERMINAL_OUTCOMES}:
        raise CutoverBlocked("cutover journal outcome is unknown")
    if record["outcome"] in TERMINAL_OUTCOMES and names and names[-1] != "CUTOVER_COMPLETE" \
            and record["outcome"] == "SUCCEEDED":
        raise CutoverBlocked("cutover journal reports success without a complete final stage")


def _boundary_crossed(record: dict) -> bool:
    return any(entry["stage"] == BOUNDARY_STAGE for entry in record["stages"])


def _journal_path(root: Path) -> Path:
    path = root / JOURNAL_NAME
    if path.is_symlink():
        raise CutoverBlocked("cutover journal path is a symlink")
    return path


def read_journal(root: Path) -> dict | None:
    path = _journal_path(root)
    if not path.exists():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise CutoverBlocked("cutover journal is unreadable or malformed")
    _validate_record(record)
    return record


def _write(root: Path, record: dict) -> None:
    """Atomic, owner-only, fsynced replacement."""
    path = _journal_path(root)
    payload = (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode()
    descriptor, temp = tempfile.mkstemp(prefix=f".{JOURNAL_NAME}.", dir=root)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        directory = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


@contextlib.contextmanager
def _journal_lock(root: Path):
    """Exclusive lock around every read-check-write, so a stale record cannot overwrite a newer one."""
    path = root / LOCK_NAME
    if path.is_symlink():
        raise CutoverBlocked("cutover lock path is a symlink")
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


def _current(root: Path, record: dict) -> dict:
    current = read_journal(root)
    if current is None or current["operationId"] != record.get("operationId"):
        raise CutoverBlocked("cutover journal changed or disappeared; reconcile before continuing")
    if current["revision"] != record.get("revision"):
        raise CutoverBlocked("stale in-memory cutover state; reload the journal before advancing")
    return current


def start(root: Path, evidence: dict) -> dict:
    with _journal_lock(root):
        if read_journal(root) is not None:
            raise CutoverBlocked("a cutover journal already exists; reconcile it before starting another")
        record = {"version": JOURNAL_VERSION, "operationId": str(uuid.uuid4()), "stages": [],
                  "revision": 0, "binding": {}, "outcome": "IN_PROGRESS"}
        return _append(root, record, "AUTHORIZED", dict(evidence, operationId=record["operationId"]))


def _append(root: Path, record: dict, stage: str, evidence: dict) -> dict:
    expected = STAGES[len(record["stages"])] if len(record["stages"]) < len(STAGES) else None
    if stage != expected:
        raise CutoverBlocked(f"stage {stage} cannot follow the journaled sequence")
    if evidence.get("operationId") != record["operationId"]:
        raise CutoverBlocked("evidence is not bound to this operation")
    for key, predicate in EVIDENCE_RULES[stage].items():
        if key not in evidence or not predicate(evidence[key]):
            raise CutoverBlocked(f"evidence field {key} is missing or does not satisfy its rule")
    binding = record["binding"]
    if stage == "AUTHORIZED":
        binding["installationId"] = evidence["targetInstallationId"]
        binding["operationId"] = record["operationId"]
    elif stage == "SOURCE_FENCED":
        binding["sourceVolumeIdentity"] = evidence["sourceVolumeIdentity"]
        binding["sourceStoppedAt"] = evidence["sourceStoppedAt"]
    elif stage == "SOURCE_BACKUP_VERIFIED":
        if evidence["backupSourceStoppedAt"] != binding.get("sourceStoppedAt"):
            raise CutoverBlocked("backup was not taken after the source fence")
        if evidence["sourceVolumeIdentity"] != binding.get("sourceVolumeIdentity"):
            raise CutoverBlocked("backup source volume differs from the fenced source")
        binding["backupSetId"] = evidence["backupSetId"]
    elif stage == "TARGET_RECONSTRUCTED":
        if evidence["backupSetId"] != binding.get("backupSetId"):
            raise CutoverBlocked("reconstruction does not use the bound backup set")
        binding["targetProject"] = evidence["targetProject"]
        binding["targetVolumeIdentity"] = evidence["targetVolumeIdentity"]
    elif stage == "TARGET_VALIDATED":
        if evidence["targetProject"] != binding.get("targetProject"):
            raise CutoverBlocked("validation targets a different project than the bound target")
    elif stage == "CUTOVER_AUTHORIZED":
        if (evidence["boundBackupSetId"] != binding.get("backupSetId")
                or evidence["boundTargetProject"] != binding.get("targetProject")):
            raise CutoverBlocked("cutover authorization is not bound to this backup and target")
    elif stage == "TARGET_ACTIVATED":
        if evidence["activatedProject"] != binding.get("targetProject"):
            raise CutoverBlocked("activation targets a different project than the bound target")
    record["stages"].append({"stage": stage, "evidence": {
        key: evidence[key] for key in EVIDENCE_RULES[stage]}})
    record["revision"] = len(record["stages"])
    _validate_record(record)
    _write(root, record)
    return record


def advance(root: Path, record: dict, stage: str, evidence: dict) -> dict:
    with _journal_lock(root):
        current = _current(root, record)
        if current["outcome"] != "IN_PROGRESS":
            raise CutoverBlocked("operation is terminal; no further stage can be journaled")
        updated = _append(root, json.loads(json.dumps(current)), stage, evidence)
        record.clear()
        record.update(updated)
        return record


def terminate(root: Path, record: dict, outcome: str) -> dict:
    with _journal_lock(root):
        current = _current(root, record)
        if outcome not in TERMINAL_OUTCOMES:
            raise CutoverBlocked("unknown terminal outcome")
        if current["outcome"] != "IN_PROGRESS":
            raise CutoverBlocked("operation already reached a terminal outcome")
        if outcome == "SUCCEEDED" and current["stages"][-1]["stage"] != "CUTOVER_COMPLETE":
            raise CutoverBlocked("success requires the final verification stage")
        if outcome == "FAILED_PRE_BOUNDARY" and _boundary_crossed(current):
            raise CutoverBlocked("the write boundary was recorded: outcome must be forward recovery")
        if outcome == "FORWARD_RECOVERY_REQUIRED" and not _boundary_crossed(current):
            raise CutoverBlocked("forward recovery applies only after the write boundary")
        current["outcome"] = outcome
        _write(root, current)
        record.clear()
        record.update(current)
        return record


def rollback_decision(record: dict | None, source_observation: dict | None,
                      target_observation: dict | None, now: float | None = None) -> dict:
    """Pointer rollback to the original production volume.

    Allowed only before the write boundary, and only with fresh, live observations: no source writers and no
    source PostgreSQL running, the source volume identity unchanged since the fence, no target service running,
    and the target volume identity unchanged since reconstruction. Journal flags and backup evidence are not
    used as proof."""
    if record is None:
        return {"allowed": False, "reason": "no cutover journal"}
    if _boundary_crossed(record):
        return {"allowed": False,
                "reason": "after the write boundary: no automatic pointer rollback and no historical "
                          "restart; forward recovery only"}
    if record["outcome"] not in {"IN_PROGRESS", "FAILED_PRE_BOUNDARY"}:
        return {"allowed": False, "reason": "operation is not in a pre-boundary state"}
    current = time.time() if now is None else now
    binding = _binding_of(record)
    if not _observation_fresh(source_observation, current):
        return {"allowed": False, "reason": "source integrity has no fresh live observation"}
    if source_observation.get("writersRunning") != [] or source_observation.get("postgresRunning") is not False:
        return {"allowed": False, "reason": "source writers or PostgreSQL are running"}
    if binding.get("sourceVolumeIdentity") is None or \
            source_observation.get("sourceVolumeIdentity") != binding["sourceVolumeIdentity"]:
        return {"allowed": False, "reason": "source volume identity changed since the fence"}
    if not _observation_fresh(target_observation, current):
        return {"allowed": False, "reason": "target fencing has no fresh live observation"}
    if target_observation.get("targetServicesRunning") != []:
        return {"allowed": False, "reason": "target services are running"}
    if binding.get("targetVolumeIdentity") is None:
        # Target never reconstructed: no target volume may exist for this operation.
        if target_observation.get("targetVolumeIdentity") is not None:
            return {"allowed": False, "reason": "a target volume exists but was never bound to this operation"}
    elif target_observation.get("targetVolumeIdentity") != binding["targetVolumeIdentity"]:
        return {"allowed": False, "reason": "target volume identity does not match the bound target"}
    return {"allowed": True, "reason": "pre-boundary, with fresh source integrity and target fencing"}


def reconcile(root: Path) -> dict:
    """Read-only summary of an interrupted or completed operation. It changes nothing."""
    record = read_journal(root)
    if record is None:
        return {"state": "NO_OPERATION"}
    last = record["stages"][-1]["stage"] if record["stages"] else None
    if record["outcome"] == "IN_PROGRESS":
        if _boundary_crossed(record) and last != "TARGET_ACTIVATED":
            state = "INTERRUPTED_AFTER_BOUNDARY_ACTIVATION_UNKNOWN"
        else:
            state = "INTERRUPTED_BEFORE_BOUNDARY"
    else:
        state = record["outcome"]
    return {"state": state, "operationId": record["operationId"], "lastStage": last,
            "outcome": record["outcome"], "boundaryCrossed": _boundary_crossed(record),
            "blocksNewOperation": True}


def run(root: Path, actions, *, clock=time.time) -> dict:
    """Drive the ten steps. Each stage is journaled before the next starts; any failure is classified by the
    boundary state and journaled as terminal, so an interrupted run blocks any new operation."""
    record = start(root, actions.authorization())
    op = record["operationId"]

    def step(stage, action):
        evidence = action()
        evidence = dict(evidence, operationId=op)
        return advance(root, record, stage, evidence)

    try:
        step("PREFLIGHT_PASSED", actions.preflight)
        step("MAINTENANCE_LOCKED", actions.acquire_lock)
        if record["stages"][-1]["evidence"]["lockOwnerPid"] != actions.own_pid():
            raise CutoverBlocked("maintenance lock is not owned by this process")
        step("SOURCE_FENCED", actions.fence_writers)
        observation = actions.observe_source()
        if (not _observation_fresh(observation, clock())
                or observation.get("writersRunning") != []
                or observation.get("postgresRunning") is not False):
            raise CutoverBlocked("source writers are not fenced at the live observation")
        step("SOURCE_BACKUP_VERIFIED", actions.backup_and_verify)
        step("TARGET_RECONSTRUCTED", actions.reconstruct)
        step("TARGET_VALIDATED", actions.validate_target)
        step("CUTOVER_AUTHORIZED", actions.cutover_authorization)
        step("WRITE_BOUNDARY_INTENT", lambda: {"writeBoundary": "NEW_AUTHORITATIVE_TARGET_WRITE",
                                                "intentRecordedBeforeActivation": True})
        step("TARGET_ACTIVATED", actions.activate)
        step("CUTOVER_COMPLETE", actions.final_verify)
        terminate(root, record, "SUCCEEDED")
    except Exception as error:
        outcome = "FORWARD_RECOVERY_REQUIRED" if _boundary_crossed(record) else "FAILED_PRE_BOUNDARY"
        with contextlib.suppress(CutoverBlocked):
            terminate(root, record, outcome)
        raise CutoverBlocked(f"cutover stopped: {outcome}; reconcile before any further action") from error
    return record


class OperatorActions:
    """Production actions, each using an existing entry point. Activation refuses: its pointer switch is not
    validated, so a production run cannot reach authoritative writes until that mechanism is implemented."""

    def __init__(self, root: Path, *, authorization_sha256: str, keycloak_confirmation_sha256: str,
                 cutover_authorization_sha256: str, backup_output: Path, identity: Path,
                 target_destination: Path):
        self.root = root
        self.authorization_sha256 = authorization_sha256
        self.keycloak_confirmation_sha256 = keycloak_confirmation_sha256
        self.cutover_authorization_sha256 = cutover_authorization_sha256
        self.backup_output = backup_output
        self.identity = identity
        self.target_destination = target_destination
        self.descriptor = None
        self.bound: dict = {}

    def _env(self) -> dict:
        env = dict(os.environ)
        project = os.environ.get("DEVLOG_COMPOSE_PROJECT", "")
        if not project:
            raise CutoverBlocked("DEVLOG_COMPOSE_PROJECT must be set explicitly by the operator")
        env["DEVLOG_COMPOSE_PROJECT"] = project
        env["DEVLOG_RECOVERY_SAFE_MODE"] = "false"
        if self.descriptor is not None:
            env["DEVLOG_MAINTENANCE_FD"] = str(self.descriptor)
        return env

    def _running_services(self, compose_root: Path, env: dict) -> list[str]:
        import subprocess
        pass_fds = ()
        if env.get("DEVLOG_MAINTENANCE_FD", "").isdecimal():
            pass_fds = (int(env["DEVLOG_MAINTENANCE_FD"]),)
        result = subprocess.run([str(compose_root / "compose.sh"), "ps", "--format", "json"],
                                cwd=compose_root, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                check=False, pass_fds=pass_fds)
        if result.returncode:
            raise CutoverBlocked("could not observe running services")
        running = []
        for line in result.stdout.decode("utf-8", "replace").splitlines():
            if line.strip():
                item = json.loads(line)
                if item.get("State") == "running":
                    running.append(item.get("Service", ""))
        return sorted(running)

    def _volume_identity(self, volume: str) -> str:
        import subprocess
        result = subprocess.run(["docker", "volume", "inspect", "--format", "{{.CreatedAt}}|{{.Mountpoint}}",
                                 volume], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
        if result.returncode:
            raise CutoverBlocked("source data volume is not present")
        return hashlib.sha256(result.stdout.strip()).hexdigest()

    def _source_volume(self) -> str:
        return f"{self._env()['DEVLOG_COMPOSE_PROJECT']}_postgres-data"

    def authorization(self) -> dict:
        import importlib.util
        spec = importlib.util.spec_from_file_location("devlog_maintenance", Path(__file__).with_name("maintenance.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return {"operatorAuthorizationSha256": self.authorization_sha256,
                "targetInstallationId": module.installation_identity(self.root)}

    def own_pid(self) -> int:
        return os.getpid()

    def preflight(self) -> dict:
        import importlib.util
        spec = importlib.util.spec_from_file_location("devlog_maintenance", Path(__file__).with_name("maintenance.py"))
        maintenance = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(maintenance)
        try:
            maintenance.assert_available(self.root)
        except Exception as error:
            raise CutoverBlocked("preflight refused: unresolved maintenance or historical operation") from error
        return {"preflight": "PASS", "historicalOperationsResolved": True}

    def acquire_lock(self) -> dict:
        import importlib.util
        spec = importlib.util.spec_from_file_location("devlog_maintenance", Path(__file__).with_name("maintenance.py"))
        maintenance = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(maintenance)
        self.descriptor = maintenance.acquire(self.root)
        os.set_inheritable(self.descriptor, True)
        owner = maintenance.lock_owner_pid(self.descriptor, maintenance.installation_identity(self.root))
        return {"maintenanceLock": "HELD", "lockOwnerPid": owner}

    def fence_writers(self) -> dict:
        import subprocess
        env = self._env()
        for service in ("frontend", "core", "ai-engine", "keycloak", "postgres"):
            stopped = subprocess.run([str(self.root / "compose.sh"), "stop", service], cwd=self.root, env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
                                     pass_fds=(self.descriptor,))
            if stopped.returncode:
                raise CutoverBlocked("source service did not stop cleanly; source fencing is incomplete")
        running = self._running_services(self.root, env)
        fenced_at = int(time.time())
        self.bound["sourceStoppedAt"] = fenced_at
        return {"sourceWritersFenced": True, "writersRunning": running, "sourceStoppedAt": fenced_at,
                "sourceVolumeIdentity": self._volume_identity(self._source_volume())}

    def observe_source(self) -> dict:
        env = self._env()
        return {"observedAt": int(time.time()), "writersRunning": self._running_services(self.root, env),
                "postgresRunning": "postgres" in self._running_services(self.root, env),
                "sourceVolumeIdentity": self._volume_identity(self._source_volume())}

    def backup_and_verify(self) -> dict:
        import subprocess
        recovery = str(Path(__file__).with_name("recovery.py"))
        identity = str(self.identity)
        env = self._env()
        subprocess.run(["python3", "-I", "-B", recovery, "backup", "--installation", str(self.root),
                        "--output", str(self.backup_output), "--identity", identity],
                       env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
                       pass_fds=(self.descriptor,))
        verified = subprocess.run(["python3", "-I", "-B", recovery, "verify", "--backup",
                                   str(self.backup_output), "--identity", identity],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
        result = json.loads(verified.stdout.decode("utf-8"))
        if result.get("result") != "VERIFIED":
            raise CutoverBlocked("backup did not verify")
        self.bound["backupSetId"] = result["backupSetId"]
        return {"backupSetId": result["backupSetId"], "backupVerification": "VERIFIED",
                "backupSourceStoppedAt": self.bound["sourceStoppedAt"],
                "sourceVolumeIdentity": self.bound["sourceVolumeIdentity"]}

    def reconstruct(self) -> dict:
        import subprocess
        recovery = str(Path(__file__).with_name("recovery.py"))
        subprocess.run(["python3", "-I", "-B", recovery, "restore", "--backup", str(self.backup_output),
                        "--identity", str(self.identity), "--destination", str(self.target_destination),
                        "--fresh-cluster"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        # The reconstruction report is the only source: it records the bound backup, target project and checks.
        reports = self.target_destination / "recovery-reports"
        reconstruction_path = reports / "fresh-cluster-reconstruction.json"
        reconstruction = json.loads(reconstruction_path.read_text(encoding="utf-8"))
        target = reconstruction["isolatedComposeProject"]
        self.bound["targetProject"] = target
        services = self._running_services(self.target_destination,
                                          dict(os.environ, DEVLOG_COMPOSE_PROJECT=target))
        return {
            "backupSetId": reconstruction["backupSetId"],
            "targetProject": target,
            "targetVolumeIdentity": self._volume_identity(f"{target}_postgres-data"),
            "reconstructionReportSha256": hashlib.sha256(reconstruction_path.read_bytes()).hexdigest(),
            "catalogFingerprintIdentical": reconstruction["catalogFingerprintIdentical"],
            "rowCountsIdentical": reconstruction["rowCountsIdentical"],
            "bootstrapRoleRecreatedAsApplicationRole": reconstruction["bootstrapRoleRecreatedAsApplicationRole"],
            "roleModel": reconstruction["roleModel"],
            "keycloakDatabaseIsolated": reconstruction["functionalChecks"]["applicationRoleDeniedKeycloakDatabase"],
            "targetServicesStopped": services == [],
        }

    def validate_target(self) -> dict:
        """Observed checks only. Checks not yet implemented are reported NOT_RUN, so the journal refuses
        TARGET_VALIDATED instead of accepting an assumed PASS."""
        import importlib.util
        import subprocess
        spec = importlib.util.spec_from_file_location("devlog_recovery", Path(__file__).with_name("recovery.py"))
        recovery = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(recovery)
        target = self.bound["targetProject"]
        env = dict(os.environ, DEVLOG_COMPOSE_PROJECT=target, DEVLOG_RECOVERY_SAFE_MODE="true")
        up = subprocess.run([str(self.target_destination / "compose.sh"), "up", "-d", "--no-build",
                             "--pull", "never", "--wait", "--wait-timeout", "300"],
                            cwd=self.target_destination, env=env, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, check=False)
        try:
            if up.returncode:
                raise CutoverBlocked("target validation stack did not start healthy")
            flyway = subprocess.run(
                ["docker", "compose", "-p", target, "exec", "-T", "-u", "postgres", "postgres", "psql", "-X",
                 "-Atq", "-U", "devlog_bootstrap", "-d", "devlog_ai", "-c",
                 "SELECT success::text FROM flyway_schema_history WHERE version = '108'"],
                cwd=self.target_destination, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
            flyway_ok = flyway.stdout.decode().strip() == "true"
            credentials_ok, _count = recovery.recovery_credential_check(self.target_destination, target)
            healthy = len(self._running_services(self.target_destination, env))
        finally:
            subprocess.run([str(self.target_destination / "compose.sh"), "stop"], cwd=self.target_destination,
                           env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        return {
            "targetProject": target,
            "flywayV108Direct": "SUCCEEDED" if flyway_ok else "FAILED",
            "reservationProtection": "NOT_RUN",
            "keycloakUserAuthentication": "NOT_RUN",
            "keycloakOperatorConfirmationSha256": self.keycloak_confirmation_sha256,
            "aiCredentialDecryptability": "PASS" if credentials_ok else "FAIL",
            "projectHistoryCheck": "NOT_RUN",
            "installationIdentity": "NOT_RUN",
            "configurationVerified": False,
            "servicesHealthy": healthy,
        }

    def cutover_authorization(self) -> dict:
        return {"cutoverAuthorizationSha256": self.cutover_authorization_sha256,
                "boundBackupSetId": self.bound["backupSetId"],
                "boundTargetProject": self.bound["targetProject"]}

    def activate(self) -> dict:
        raise CutoverBlocked("target activation is not validated; refusing before authoritative writes")

    def final_verify(self) -> dict:
        raise CutoverBlocked("final verification is unreachable until activation is validated")


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    reconcile_parser = commands.add_parser("reconcile", help="read-only status of the cutover journal")
    reconcile_parser.add_argument("root")
    args = parser.parse_args(argv)
    if args.command == "reconcile":
        print(json.dumps(reconcile(Path(args.root).resolve(strict=True)), sort_keys=True))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
