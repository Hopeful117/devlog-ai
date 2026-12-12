#!/usr/bin/env python3
"""Story 0297: transition rules and durable journal for the bounded fresh-cluster cutover.

This module executes nothing. It defines the ordered stages of the production transition, the evidence each
stage must carry, the authoritative-write boundary, and when a pointer rollback is permitted. Each stage is
journaled atomically and owner-only, the same way the historical operation journal is written.

Operator procedure (not run by this module): hold the existing maintenance lock (maintenance.py), take and
verify a fresh authenticated backup (recovery.py backup / verify), reconstruct into a fresh cluster
(recovery.py restore --fresh-cluster), validate the target, then cross the write boundary. Each step records
its evidence here before the next step starts.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat
import tempfile
import uuid

JOURNAL_NAME = ".fresh-cutover.json"
STAGES = (
    "AUTHORIZED",
    "MAINTENANCE_LOCKED",
    "SOURCE_FENCED",
    "SOURCE_BACKUP_VERIFIED",
    "TARGET_RECONSTRUCTED",
    "TARGET_VALIDATED",
    "WRITE_BOUNDARY_CROSSED",
    "CUTOVER_COMPLETE",
)
WRITE_BOUNDARY_STAGE = "WRITE_BOUNDARY_CROSSED"
SHA256 = re.compile(r"[0-9a-f]{64}")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class CutoverBlocked(Exception):
    """A transition or rollback is refused. The message names the rule, never a secret or row value."""


def _require(evidence: dict, key: str, predicate) -> None:
    if key not in evidence or not predicate(evidence[key]):
        raise CutoverBlocked(f"evidence field {key} is missing or does not satisfy its rule")


def _is_sha256(value) -> bool:
    return isinstance(value, str) and SHA256.fullmatch(value) is not None


def _is_uuid(value) -> bool:
    return isinstance(value, str) and UUID.fullmatch(value) is not None


def _is_true(value) -> bool:
    return value is True


def _is_pass(value) -> bool:
    return value == "PASS"


# Required evidence per stage. Each rule is checked before the stage is journaled.
EVIDENCE_RULES = {
    "AUTHORIZED": {
        "operatorAuthorizationSha256": _is_sha256,
        "targetInstallationId": lambda v: isinstance(v, str) and v.startswith("devlog-"),
    },
    "MAINTENANCE_LOCKED": {
        "maintenanceLock": lambda v: v == "HELD",
    },
    "SOURCE_FENCED": {
        "sourceStopped": _is_true,
        "sourceWritersFenced": _is_true,
        "sourceStoppedAt": lambda v: isinstance(v, int) and not isinstance(v, bool) and v > 0,
    },
    "SOURCE_BACKUP_VERIFIED": {
        "backupSetId": _is_uuid,
        "backupVerification": lambda v: v == "VERIFIED",
    },
    "TARGET_RECONSTRUCTED": {
        "reconstructionReportSha256": _is_sha256,
        "catalogFingerprintIdentical": _is_true,
        "rowCountsIdentical": _is_true,
        "bootstrapRoleRecreatedAsApplicationRole": lambda v: v is False,
        "roleModel": lambda v: v == "LEAST_PRIVILEGED",
        "keycloakDatabaseIsolated": _is_true,
        "targetServicesStopped": _is_true,
    },
    "TARGET_VALIDATED": {
        # Direct checks, each recorded by the operator procedure from a real run against the target.
        "flywayV108Direct": lambda v: v == "SUCCEEDED",
        "reservationProtection": _is_pass,
        "keycloakUserAuthentication": _is_pass,
        "aiCredentialDecryptability": _is_pass,
        "projectHistoryCheck": _is_pass,
        "installationIdentity": lambda v: v == "PRESENT_EXACT",
        "configurationVerified": _is_true,
        "servicesHealthy": lambda v: v == 5,
    },
    "WRITE_BOUNDARY_CROSSED": {
        "writeBoundary": lambda v: v == "NEW_AUTHORITATIVE_TARGET_WRITE",
    },
    "CUTOVER_COMPLETE": {
        "outcome": lambda v: v == "SUCCEEDED",
    },
}


def read_journal(root: Path) -> dict | None:
    path = root / JOURNAL_NAME
    if not path.exists() and not path.is_symlink():
        return None
    if path.is_symlink():
        raise CutoverBlocked("cutover journal path is a symlink")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise CutoverBlocked("cutover journal is unreadable")
    if not isinstance(record, dict) or record.get("stages") is None:
        raise CutoverBlocked("cutover journal is malformed")
    return record


def write_journal(root: Path, record: dict) -> None:
    """Atomic, owner-only, fsynced replacement, as the historical operation journal does it."""
    path = root / JOURNAL_NAME
    if path.is_symlink():
        raise CutoverBlocked("cutover journal path is a symlink")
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


def start(root: Path, evidence: dict) -> dict:
    if read_journal(root) is not None:
        raise CutoverBlocked("a cutover journal already exists; resolve it before starting another")
    record = {"operationId": uuid.uuid4().hex, "stages": [], "rollbackFacts": {}}
    return advance(root, record, "AUTHORIZED", evidence)


def advance(root: Path, record: dict, stage: str, evidence: dict) -> dict:
    """Journal the next stage. Stages cannot be skipped or repeated, and every rule must hold."""
    done = [entry["stage"] for entry in record["stages"]]
    expected = STAGES[len(done)] if len(done) < len(STAGES) else None
    if stage not in STAGES or stage != expected:
        raise CutoverBlocked(f"stage {stage} cannot follow the journaled sequence")
    for key, predicate in EVIDENCE_RULES[stage].items():
        _require(evidence, key, predicate)
    if stage == "TARGET_RECONSTRUCTED":
        record["rollbackFacts"]["targetFenced"] = evidence["targetServicesStopped"] is True
    if stage == "SOURCE_FENCED":
        record["rollbackFacts"]["sourceFenced"] = True
    if stage == "SOURCE_BACKUP_VERIFIED":
        record["rollbackFacts"]["sourceIntegrityEstablished"] = True
    entry = {"stage": stage, "evidence": {key: evidence[key] for key in EVIDENCE_RULES[stage]}}
    record["stages"].append(entry)
    write_journal(root, record)
    return record


def rollback_decision(record: dict | None) -> dict:
    """Pointer rollback to the original production volume: permitted only before the authoritative-write
    boundary, and only when source integrity and target fencing are both established. After the boundary,
    no automatic pointer rollback or historical restart is permitted."""
    if record is None:
        return {"allowed": False, "reason": "no cutover journal"}
    stages = [entry["stage"] for entry in record["stages"]]
    if WRITE_BOUNDARY_STAGE in stages:
        return {"allowed": False,
                "reason": "after the authoritative-write boundary: no automatic pointer rollback "
                          "and no historical restart; forward recovery only"}
    facts = record.get("rollbackFacts", {})
    if not facts.get("sourceIntegrityEstablished") or not facts.get("sourceFenced"):
        return {"allowed": False, "reason": "source integrity is not established"}
    if not facts.get("targetFenced"):
        return {"allowed": False, "reason": "target fencing is not established"}
    return {"allowed": True, "reason": "before the write boundary, with source integrity and target fencing"}
