#!/usr/bin/env python3
"""Bounded identity, recovery and migration tooling for one historical Compose source."""

from __future__ import annotations

import argparse
import base64
import ctypes
import datetime as dt
import hashlib
import importlib.util
import io
import ipaddress
import json
import math
import mmap
import os
from pathlib import Path
from pathlib import PurePosixPath
import re
import secrets
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
import zlib
import uuid
from contextlib import ExitStack, contextmanager

sys.dont_write_bytecode = True  # Preserve the selected Operations inventory.

PROJECT = "devlog-ai"  # default historical source; any other source must be explicit
SOURCE_PROJECT_PATTERN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}")


def _valid_source_project(value) -> bool:
    return isinstance(value, str) and SOURCE_PROJECT_PATTERN.fullmatch(value) is not None
REQUIRED_SERVICES = {"backend", "ai-engine", "frontend", "postgres", "keycloak"}
KEYCLOAK_DATA = "/opt/keycloak/data"
DESCRIPTOR_VERSION = 2
LEGACY_DESCRIPTOR_VERSION = 1
RETAINED_PROVENANCE_MODE = "RETAINED_FROM_CAPTURE"
OPERATION_RECORD_VERSION = 1
OPERATION_RECORD_NAME = ".historical-migration.json"
OPERATION_STAGES = (
    "AUTHORIZED", "SOURCE_STOPPED", "BACKUP_VERIFIED", "RESTORE_POSSIBLE",
    "SOURCE_RESTORED", "KEYCLOAK_EXPORT_POSSIBLE", "KEYCLOAK_EXPORTED",
    "KEYCLOAK_IMPORT_POSSIBLE", "KEYCLOAK_IMPORTED", "FLYWAY_POSSIBLE",
    "TARGET_START_POSSIBLE", "TARGET_STARTED", "FLYWAY_VERIFIED", "TARGET_VALIDATED",
    "CUTOVER_AUTHORIZED", "CUTOVER_COMPLETE",
)
# Optional journal fields (Story 0297 Keycloak revocation safety). Each is
# written once, at the stage that proves it, and never changed afterwards.
OPTIONAL_RECORD_FIELDS = {
    "sourceStoppedAt": int,               # epoch s, after verified source stop
    "tokenSafetyDeadline": int,           # epoch s, earliest token-serving start
    "tokenSafetyEvidenceSha256": r"[0-9a-f]{64}",
    "keycloakKeyReplacementSha256": r"[0-9a-f]{64}",  # imported realm keys disabled
    # Story 0297 recovery: digest of the authorized reconciliation evidence. Written
    # only by reconcile-operation, never by a stage advance; a later reconciliation
    # archives the journal first, so every prior value stays on disk.
    "reconciliationSha256": r"[0-9a-f]{64}",
}
RECORD_FIELD_STAGES = {
    "sourceStoppedAt": "SOURCE_STOPPED",
    "tokenSafetyDeadline": "KEYCLOAK_EXPORTED",
    "tokenSafetyEvidenceSha256": "KEYCLOAK_EXPORTED",
    "keycloakKeyReplacementSha256": "KEYCLOAK_IMPORTED",
}
MAX_KEYCLOAK_DATA_BYTES = 16 * 1024**3
MAX_KEYCLOAK_DATA_FILES = 100_000
MAX_SOURCE_FILES = 100_000
MAX_SOURCE_FILE_BYTES = 64 * 1024**3
MAX_HISTORICAL_BACKUP_BYTES = 48 * 1024**3
MAX_DESCRIPTOR_BYTES = 2 * 1024**2
HISTORICAL_BACKUP_VERSION = 1
PERSISTENT_TARGETS = {
    "postgres": "/var/lib/postgresql/data",
    "ai-engine": "/data",
    "backend": "/var/lib/devlog-ai/workspaces",
}
HISTORICAL_VOLUME_TARGETS = {
    "postgres": "postgres-data",
    "ai-engine": "ai-data",
    "backend": "core-workspaces",
}
TARGET_PERSISTENT_VOLUMES = (
    "postgres-data", "keycloak-data", "ai-data", "core-workspaces",
)


class MigrationBlocked(Exception):
    """A fixed, secret-safe migration preflight diagnostic."""


def _recovery_module():
    """Load the adjacent, independently verified Story 0295 recovery code."""
    path = Path(__file__).with_name("recovery.py")
    spec = importlib.util.spec_from_file_location("devlog_story0295_recovery", path)
    if spec is None or spec.loader is None:
        raise MigrationBlocked("Story 0295 recovery implementation is unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise MigrationBlocked("Keycloak export contains duplicate JSON fields")
        result[key] = value
    return result


def _read_json(path: Path) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 128 * 1024**2:
        raise MigrationBlocked("Keycloak export contains a missing, unsafe or oversized file")
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise MigrationBlocked("Keycloak export is malformed or unreadable") from error
    if not isinstance(value, dict):
        raise MigrationBlocked("Keycloak export has an unsupported structure")
    return value


def _read_json_value(path: Path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 128 * 1024**2:
        raise MigrationBlocked("Keycloak export contains a missing, unsafe or oversized file")
    try:
        return json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs,
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise MigrationBlocked("Keycloak export is malformed or unreadable") from error


def _validate_operation_record(root: Path, record: dict) -> None:
    fields = {
        "recordVersion", "operationId", "targetInstallationId",
        "sourceFingerprint", "backupSetId", "targetManifestSha256",
        "lastProvenStage", "migration", "writeBoundary", "outcome",
    }
    if (type(record) is not dict or not fields <= set(record)
            or not set(record) <= fields | set(OPTIONAL_RECORD_FIELDS)):
        raise MigrationBlocked("historical operation record has an unsupported shape")
    for name, pattern in OPTIONAL_RECORD_FIELDS.items():
        if name in record and (
                (pattern is int and (type(record[name]) is not int or record[name] <= 0))
                or (pattern is not int and not re.fullmatch(pattern, str(record[name])))):
            raise MigrationBlocked("historical operation record token-safety evidence is invalid")
    if ("tokenSafetyDeadline" in record) != ("tokenSafetyEvidenceSha256" in record):
        raise MigrationBlocked("historical operation record token-safety evidence is incomplete")
    try:
        target_id = (root / ".project").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError) as error:
        raise MigrationBlocked("target installation identity is unavailable") from error
    if (type(record["recordVersion"]) is not int
            or record["recordVersion"] != OPERATION_RECORD_VERSION
            or not re.fullmatch(r"[0-9a-f]{32}", str(record["operationId"]))
            or record["targetInstallationId"] != target_id
            or not re.fullmatch(r"devlog-[0-9a-f]{16}", target_id)
            or not re.fullmatch(r"[0-9a-f]{64}", str(record["sourceFingerprint"]))
            or not _is_uuid(record["backupSetId"])
            or not re.fullmatch(r"[0-9a-f]{64}", str(record["targetManifestSha256"]))
            or record["lastProvenStage"] not in OPERATION_STAGES
            or record["migration"] not in {
                "NOT_ATTEMPTED", "POSSIBLE", "SUCCEEDED", "UNKNOWN",
            }
            or record["writeBoundary"] not in {
                "NONE", "RESTORED_SOURCE_DATA", "NEW_AUTHORITATIVE_TARGET_WRITE",
            }
            or record["outcome"] not in {
                "IN_PROGRESS", "INTERRUPTED", "UNKNOWN", "SUCCEEDED",
                "FAILED_PRE_MUTATION",
            }):
        raise MigrationBlocked("historical operation record identity or state is invalid")
    stage_index = OPERATION_STAGES.index(record["lastProvenStage"])
    flyway_index = OPERATION_STAGES.index("FLYWAY_POSSIBLE")
    if ((record["migration"] == "NOT_ATTEMPTED" and stage_index >= flyway_index)
            or (record["migration"] == "POSSIBLE" and stage_index < flyway_index)
            or (record["migration"] == "SUCCEEDED"
                and stage_index < OPERATION_STAGES.index("FLYWAY_VERIFIED"))
            or (record["outcome"] == "SUCCEEDED"
                and record["lastProvenStage"] != "CUTOVER_COMPLETE")
            or (record["outcome"] == "FAILED_PRE_MUTATION"
                and record["writeBoundary"] != "NONE"
                and record["lastProvenStage"] == "AUTHORIZED")
            or ("reconciliationSha256" in record
                and (record["lastProvenStage"] not in {"CUTOVER_AUTHORIZED", "CUTOVER_COMPLETE"}
                     or record["writeBoundary"] != "NEW_AUTHORITATIVE_TARGET_WRITE"))):
        raise MigrationBlocked("historical operation record stage contradicts its outcome")


def _is_uuid(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return str(uuid.UUID(value)) == value
    except ValueError:
        return False


def read_operation_record(root: Path) -> dict | None:
    path = root / OPERATION_RECORD_NAME
    if not path.exists() and not path.is_symlink():
        return None
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16 * 1024:
        raise MigrationBlocked("historical operation record is unsafe")
    info = path.stat(follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
        raise MigrationBlocked("historical operation record permissions are unsafe")
    try:
        record = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise MigrationBlocked("historical operation record is unreadable") from error
    _validate_operation_record(root, record)
    return record


def write_operation_record(root: Path, record: dict) -> None:
    _validate_operation_record(root, record)
    path = root / OPERATION_RECORD_NAME
    if path.is_symlink():
        raise MigrationBlocked("historical operation record path is a symlink")
    temp = root / f".{OPERATION_RECORD_NAME}.{uuid.uuid4().hex}.tmp"
    payload = (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode()
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                 | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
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


def new_operation_record(root: Path, source_fingerprint: str, backup_set_id: str,
                         target_manifest_sha256: str) -> dict:
    existing = read_operation_record(root)
    if existing is not None and existing["outcome"] != "FAILED_PRE_MUTATION":
        raise MigrationBlocked(
            f"unresolved historical operation {existing['operationId']} requires read-only reconciliation"
        )
    if existing is not None:
        archived = root / f".historical-migration.{existing['operationId']}.json"
        if archived.exists() or archived.is_symlink():
            raise MigrationBlocked("prior pre-mutation operation record is already archived")
        os.link(root / OPERATION_RECORD_NAME, archived)
        (root / OPERATION_RECORD_NAME).unlink()
    record = {
        "recordVersion": OPERATION_RECORD_VERSION,
        "operationId": uuid.uuid4().hex,
        "targetInstallationId": (root / ".project").read_text(encoding="utf-8").strip(),
        "sourceFingerprint": source_fingerprint,
        "backupSetId": backup_set_id,
        "targetManifestSha256": target_manifest_sha256,
        "lastProvenStage": "AUTHORIZED",
        "migration": "NOT_ATTEMPTED",
        "writeBoundary": "NONE",
        "outcome": "IN_PROGRESS",
    }
    write_operation_record(root, record)
    return record


def advance_operation_record(root: Path, record: dict, stage: str, *,
                             migration: str | None = None,
                             write_boundary: str | None = None,
                             evidence: dict | None = None) -> dict:
    current = read_operation_record(root)
    if current is None or current["operationId"] != record.get("operationId"):
        raise MigrationBlocked("historical operation journal changed or disappeared")
    current_index = OPERATION_STAGES.index(current["lastProvenStage"])
    if (stage not in OPERATION_STAGES or
            OPERATION_STAGES.index(stage) != current_index + 1):
        raise MigrationBlocked("historical operation stage cannot be skipped or repeated")
    if stage == "FLYWAY_POSSIBLE" and migration != "POSSIBLE":
        raise MigrationBlocked("Flyway boundary must be durably recorded as possible before execution")
    if stage == "FLYWAY_VERIFIED" and migration != "SUCCEEDED":
        raise MigrationBlocked("Flyway success must be verified before advancing")
    if stage == "TARGET_START_POSSIBLE" and current["migration"] != "POSSIBLE":
        raise MigrationBlocked("target startup requires a durable possible-Flyway boundary")
    if stage == "TARGET_STARTED" and current["migration"] != "POSSIBLE":
        raise MigrationBlocked("target startup stage has no possible-Flyway boundary")
    if stage == "CUTOVER_COMPLETE" and current["writeBoundary"] != "NEW_AUTHORITATIVE_TARGET_WRITE":
        raise MigrationBlocked("cutover completion requires an explicit new-write boundary")
    for name, value in (evidence or {}).items():
        if RECORD_FIELD_STAGES.get(name) != stage or name in current:
            raise MigrationBlocked("historical operation evidence field cannot be written at this stage")
        current[name] = value
    current["lastProvenStage"] = stage
    if migration is not None:
        current["migration"] = migration
    if write_boundary is not None:
        current["writeBoundary"] = write_boundary
    record.clear()
    record.update(current)
    write_operation_record(root, record)
    return record


def complete_operation_record(root: Path, record: dict) -> dict:
    current = read_operation_record(root)
    if (current is None or current["operationId"] != record.get("operationId")
            or current["lastProvenStage"] != "CUTOVER_COMPLETE"
            or current["writeBoundary"] != "NEW_AUTHORITATIVE_TARGET_WRITE"):
        raise MigrationBlocked("historical operation is not proven complete")
    current["outcome"] = "SUCCEEDED"
    write_operation_record(root, current)
    record.clear()
    record.update(current)
    return record


def mark_operation_uncertain(root: Path, record: dict, outcome: str = "UNKNOWN") -> dict:
    if outcome not in {"INTERRUPTED", "UNKNOWN"}:
        raise MigrationBlocked("historical operation uncertainty state is invalid")
    current = read_operation_record(root)
    if current is None or current["operationId"] != record.get("operationId"):
        raise MigrationBlocked("historical operation journal changed or disappeared")
    current["outcome"] = outcome
    if current["migration"] in {"POSSIBLE", "SUCCEEDED"}:
        current["migration"] = "UNKNOWN" if current["migration"] == "POSSIBLE" else "SUCCEEDED"
    write_operation_record(root, current)
    record.clear()
    record.update(current)
    return record


def inspect_operation(root: Path) -> dict:
    """Report durable operation evidence without changing or resolving it."""
    record = read_operation_record(root)
    if record is None:
        return {"result": "NO_HISTORICAL_OPERATION"}
    resolved = record["outcome"] in {"SUCCEEDED", "FAILED_PRE_MUTATION"}
    supported = all(record[key] == value for key, value in RECONCILABLE_JOURNAL.items())
    return {
        "supportedReconciliation": "reconcile-operation" if supported else None,
        "reconciliationSha256": record.get("reconciliationSha256"),
        "result": "OPERATION_TERMINAL" if resolved else "OPERATOR_RECONCILIATION_REQUIRED",
        "operationId": record["operationId"],
        "backupSetId": record["backupSetId"],
        "sourceFingerprint": record["sourceFingerprint"],
        "targetInstallationId": record["targetInstallationId"],
        "targetManifestSha256": record["targetManifestSha256"],
        "lastProvenStage": record["lastProvenStage"],
        "migration": record["migration"],
        "writeBoundary": record["writeBoundary"],
        "outcome": record["outcome"],
        "mutated": False,
        "retryOrRollbackAuthorized": False,
    }


def _credential_projection(credential: dict) -> dict:
    if not isinstance(credential, dict) or not isinstance(credential.get("type"), str):
        raise MigrationBlocked("Keycloak user credential record is malformed")
    # Keycloak may allocate new storage IDs and timestamps during import. The
    # credential kind and full credential payload remain part of the proof.
    return {
        key: value for key, value in credential.items()
        if key not in {"id", "createdDate"}
    }


def _user_projection(user: dict) -> dict:
    if (not isinstance(user, dict) or not isinstance(user.get("id"), str)
            or not user["id"] or not isinstance(user.get("enabled"), bool)):
        raise MigrationBlocked("Keycloak export contains a user without a stable identity")
    projection = dict(user)
    credentials = projection.get("credentials", [])
    if not isinstance(credentials, list):
        raise MigrationBlocked("Keycloak user credentials are malformed")
    projection["credentials"] = [
        _credential_projection(item) for item in credentials
    ]
    return projection


# Exact-version Keycloak default materialization. Each rule restates a value
# that Keycloak 26.0.8 itself resolves identically when the field is absent;
# the source citations below are in that release's code. Everything else is
# compared strictly. Do not extend this list without the same evidence.
KEYCLOAK_SEMANTIC_PROFILE = "keycloak-26.0.8-default-materialization-v1"
KEYCLOAK_SEMANTIC_VERSIONS = frozenset({"26.0.8"})
# JPA RealmAdapter.getClient*Session*() -> getAttribute(name, 0);
# OAuth2DeviceConfig defaults 600 / 5 for absent or blank attributes.
_KEYCLOAK_REALM_ATTRIBUTE_DEFAULTS = {
    "clientSessionIdleTimeout": "0",
    "clientSessionMaxLifespan": "0",
    "clientOfflineSessionIdleTimeout": "0",
    "clientOfflineSessionMaxLifespan": "0",
    "oauth2DeviceCodeLifespan": "600",
    "oauth2DevicePollingInterval": "5",
}
# OIDCAttributeMapperHelper.includeInUserInfo(): absent + id.token.claim=true
# is true. Only providers inheriting AbstractOIDCProtocolMapper's unmodified
# transformUserInfoToken() are listed.
_KEYCLOAK_USERINFO_DEFAULT_MAPPERS = frozenset({
    "oidc-acr-mapper", "oidc-usersessionmodel-note-mapper",
    "oidc-usermodel-realm-role-mapper", "oidc-organization-membership-mapper",
})
_KEYCLOAK_REGISTRATION_POLICY = "org.keycloak.services.clientregistration.policy.ClientRegistrationPolicy"


def _materialize(container: dict, key: str, value, rule: str, applied: dict) -> None:
    if key not in container:
        container[key] = value
        applied[rule] = applied.get(rule, 0) + 1


def keycloak_effective_realm(realm: dict, profile: str | None) -> tuple[dict, dict]:
    """Return a copy with only proven-equivalent Keycloak defaults made explicit."""
    effective = json.loads(json.dumps(realm))
    applied: dict[str, int] = {}
    if profile is None:
        return effective, applied
    if profile != KEYCLOAK_SEMANTIC_PROFILE:
        raise MigrationBlocked("Keycloak semantic comparison profile is unsupported")
    attributes = effective.get("attributes")
    if type(attributes) is dict:
        for key, value in _KEYCLOAK_REALM_ATTRIBUTE_DEFAULTS.items():
            _materialize(attributes, key, value, f"realm.attributes.{key}", applied)
    clients = effective.get("clients")
    for client in clients if type(clients) is list else []:
        if type(client) is not dict:
            continue
        # JpaRealmProvider.getClientScopes(): null protocol "Defaults to
        # openid-connect"; RepresentationToModel imports null as OIDC. Limited
        # to bearer-only clients, which cannot start a protocol login.
        if client.get("bearerOnly") is True:
            _materialize(client, "protocol", "openid-connect",
                         "client.protocol(bearerOnly)", applied)
        # OIDCAdvancedConfigWrapper.getPostLogoutRedirectUris(): absent ->
        # the client's redirectUris; exactly "+" -> the same redirectUris.
        # DefaultExportImportManager.createClients() writes "+" when absent.
        client_attributes = client.get("attributes")
        if client.get("protocol") == "openid-connect" and type(client_attributes) is dict:
            _materialize(client_attributes, "post.logout.redirect.uris", "+",
                         "client.attributes.post.logout.redirect.uris", applied)
    containers = []
    for kind in ("clients", "clientScopes"):
        values = effective.get(kind)
        containers.extend(item for item in (values if type(values) is list else [])
                          if type(item) is dict)
    for container in containers:
        mappers = container.get("protocolMappers")
        for mapper in mappers if type(mappers) is list else []:
            if (type(mapper) is dict and mapper.get("protocol") == "openid-connect"
                    and mapper.get("protocolMapper") in _KEYCLOAK_USERINFO_DEFAULT_MAPPERS
                    and type(mapper.get("config")) is dict
                    and mapper["config"].get("id.token.claim") == "true"):
                _materialize(mapper["config"], "userinfo.token.claim", "true",
                             "protocolMapper.config.userinfo.token.claim", applied)
    # ProtocolMappersClientRegistrationPolicy only tests membership
    # (getList(...).contains), so order of this one list is immaterial.
    components = effective.get("components")
    policies = components.get(_KEYCLOAK_REGISTRATION_POLICY) if type(components) is dict else None
    for policy in policies if type(policies) is list else []:
        config = policy.get("config") if type(policy) is dict else None
        values = config.get("allowed-protocol-mapper-types") if type(config) is dict else None
        if (policy.get("providerId") == "allowed-protocol-mappers"
                and type(values) is list and all(type(item) is str for item in values)
                and len(values) == len(set(values)) and values != sorted(values)):
            config["allowed-protocol-mapper-types"] = sorted(values)
            key = "component.allowed-protocol-mappers.order"
            applied[key] = applied.get(key, 0) + 1
    return effective, applied


def keycloak_image_version(image: str) -> str | None:
    """Read the content-addressed image's declared Keycloak release label."""
    inspected = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{json .Config.Labels}}", image],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
    )
    if inspected.returncode:
        return None
    try:
        labels = json.loads(inspected.stdout)
    except (UnicodeError, json.JSONDecodeError):
        return None
    if type(labels) is not dict:
        return None
    versions = {labels.get("version"), labels.get("org.opencontainers.image.version")}
    versions.discard(None)
    if len(versions) != 1:
        return None
    version = versions.pop()
    return version if isinstance(version, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) else None


def keycloak_semantic_profile(source_version: str | None,
                              target_version: str | None) -> str | None:
    """Select default materialization only for one exact, evidenced release."""
    if (source_version is not None and source_version == target_version
            and source_version in KEYCLOAK_SEMANTIC_VERSIONS):
        return KEYCLOAK_SEMANTIC_PROFILE
    return None


KEYCLOAK_KEY_PROVIDER_TYPE = "org.keycloak.keys.KeyProvider"


def _without_key_providers(realm: dict) -> dict:
    """Drop realm key providers; the key replacement is verified separately."""
    components = realm.get("components")
    if type(components) is dict:
        components.pop(KEYCLOAK_KEY_PROVIDER_TYPE, None)
    return realm


def keycloak_export_inventory(directory: Path, profile: str | None = None,
                              exclude_key_providers: bool = False) -> dict:
    """Create non-secret equality evidence from offline CLI realm exports."""
    if directory.is_symlink() or not directory.is_dir():
        raise MigrationBlocked("Keycloak export directory is missing or unsafe")
    entries = list(directory.iterdir())
    files = sorted(directory.glob("*.json"))
    if (not files or len(files) != len(entries)
            or any(path.is_symlink() or not path.is_file() for path in entries)):
        raise MigrationBlocked("Keycloak export file inventory is empty or unsafe")
    realm_files = {}
    user_files = {}
    for path in files:
        realm_match = re.fullmatch(r"(.+)-realm\.json", path.name)
        users_match = re.fullmatch(r"(.+)-(?:users|federated-users)-[0-9]+\.json", path.name)
        if realm_match:
            name = realm_match.group(1)
            if name in realm_files:
                raise MigrationBlocked("Keycloak export contains duplicate realm files")
            realm_files[name] = path
        elif users_match:
            user_files.setdefault(users_match.group(1), []).append(path)
        else:
            raise MigrationBlocked("Keycloak export contains an unclassified file")
    if not realm_files or set(user_files) - set(realm_files):
        raise MigrationBlocked("Keycloak realm and user export files do not match")
    realms = {}
    for file_name, path in realm_files.items():
        realm = _read_json(path)
        realm_name = realm.get("realm")
        if not isinstance(realm_name, str) or not realm_name or realm_name != file_name:
            raise MigrationBlocked("Keycloak realm identity does not match its export filename")
        inline_users = realm.pop("users", [])
        if not isinstance(inline_users, list):
            raise MigrationBlocked("Keycloak inline user inventory is malformed")
        users = [_user_projection(user) for user in inline_users]
        for user_file in sorted(user_files.get(file_name, [])):
            page = _read_json_value(user_file)
            if isinstance(page, dict):
                if page.get("realm") != file_name or not isinstance(page.get("users"), list):
                    raise MigrationBlocked("Keycloak user export page is malformed")
                page = page["users"]
            if not isinstance(page, list):
                raise MigrationBlocked("Keycloak user export page is malformed")
            users.extend(_user_projection(user) for user in page)
        ids = [user["id"] for user in users]
        if len(ids) != len(set(ids)):
            raise MigrationBlocked("Keycloak export contains duplicate user identities")
        users.sort(key=lambda user: user["id"])
        realm, _ = keycloak_effective_realm(realm, profile)
        if exclude_key_providers:
            _without_key_providers(realm)
        realms[realm_name] = {
            "realmSha256": hashlib.sha256(canonical_bytes(realm)).hexdigest(),
            "userSha256": hashlib.sha256(canonical_bytes({"users": users})).hexdigest(),
            "userCount": len(users),
            "usersWithCredentials": sum(bool(user["credentials"]) for user in users),
        }
    return realms


def _keycloak_realm_files(directory: Path) -> dict[str, Path]:
    return {
        match.group(1): path
        for path in directory.glob("*.json")
        if (match := re.fullmatch(r"(.+)-realm\.json", path.name))
    }


def _json_difference_paths(source, target, path=""):
    """Return structural JSON paths only; never return exported values."""
    if type(source) is dict and type(target) is dict:
        paths = []
        for key in sorted(set(source) | set(target)):
            escaped = str(key).replace("~", "~0").replace("/", "~1")
            child = f"{path}/{escaped}"
            if key not in source or key not in target:
                paths.append(child)
            else:
                paths.extend(_json_difference_paths(source[key], target[key], child))
        return paths
    if type(source) is list and type(target) is list:
        paths = []
        for index in range(max(len(source), len(target))):
            child = f"{path}/{index}"
            if index >= len(source) or index >= len(target):
                paths.append(child)
            else:
                paths.extend(_json_difference_paths(source[index], target[index], child))
        return paths
    return [] if type(source) is type(target) and source == target else [path or "/"]


def keycloak_export_difference_report(source: Path, target: Path,
                                      profile: str | None = None,
                                      exclude_key_providers: bool = False) -> dict:
    """Produce field-path-only realm config diagnostics with no exported values."""
    source_inventory = keycloak_export_inventory(source, profile, exclude_key_providers)
    target_inventory = keycloak_export_inventory(target, profile, exclude_key_providers)
    source_files = _keycloak_realm_files(source)
    target_files = _keycloak_realm_files(target)
    differences = []
    materialized = {"source": {}, "target": {}}
    for realm in sorted(set(source_files) | set(target_files)):
        if realm not in source_files or realm not in target_files:
            differences.append(f"/realms/{realm}")
            continue
        source_realm = _read_json(source_files[realm])
        target_realm = _read_json(target_files[realm])
        source_realm.pop("users", None)
        target_realm.pop("users", None)
        source_realm, source_applied = keycloak_effective_realm(source_realm, profile)
        target_realm, target_applied = keycloak_effective_realm(target_realm, profile)
        if exclude_key_providers:
            _without_key_providers(source_realm)
            _without_key_providers(target_realm)
        for side, applied in (("source", source_applied), ("target", target_applied)):
            for rule, count in applied.items():
                materialized[side][rule] = materialized[side].get(rule, 0) + count
        differences.extend(
            f"/realms/{realm}{path}"
            for path in _json_difference_paths(source_realm, target_realm)
        )
    user_inventory_differences = sorted(
        realm for realm in set(source_inventory) & set(target_inventory)
        if source_inventory[realm]["userSha256"] != target_inventory[realm]["userSha256"]
    )
    return {
        "result": "DIFFERENCES_FOUND" if differences or user_inventory_differences
        or source_inventory != target_inventory else "MATCHED",
        "semanticProfile": profile,
        "materializedDefaults": materialized,
        "realmConfigurationPaths": differences[:500],
        "realmConfigurationPathCount": len(differences),
        "userInventoryChangedRealms": user_inventory_differences,
        "userDataValuesExposed": False,
        "configurationValuesExposed": False,
    }


_STRUCTURE_ID = re.compile(r"[0-9a-fA-F-]{16,}|[A-Za-z0-9+/=_-]{40,}")


def _structure_key(key: object) -> str:
    """A JSON key as a non-identifying shape: long identifiers and odd text are masked."""
    text = _STRUCTURE_ID.sub("<id>", str(key))
    return text if len(text) <= 60 and re.fullmatch(r"[A-Za-z0-9_.<>-]+", text) else "<key>"


def _json_kind(value: object) -> str:
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    return "null" if value is None else "other"


def _structure_differences(left: object, right: object, path: str, found: list) -> None:
    """Collect (kind, shaped path) pairs. Values are never recorded, only their kinds."""
    if _json_kind(left) != _json_kind(right):
        found.append(("TYPE", path or "/"))
    elif isinstance(left, dict):
        for key in sorted(set(left) | set(right), key=str):
            shaped = f"{path}/{_structure_key(key)}"
            if key not in left:
                found.append(("ONLY_TARGET", shaped))
            elif key not in right:
                found.append(("ONLY_SOURCE", shaped))
            else:
                _structure_differences(left[key], right[key], shaped, found)
    elif isinstance(left, list):
        if len(left) != len(right):
            found.append(("LENGTH", path or "/"))
        for item_left, item_right in zip(left, right):
            _structure_differences(item_left, item_right, f"{path}[]", found)
    elif left != right:
        found.append(("VALUE", path or "/"))


def keycloak_structure_shape(source: Path, target: Path, limit: int = 60) -> dict:
    """Non-secret structural diagnostic of two offline Keycloak exports.

    Reports file presence, difference kinds and shaped key paths with counts.
    Realm and user values are never included.
    """
    from collections import Counter

    names = sorted({item.name for item in source.iterdir() if item.suffix == ".json"}
                   | {item.name for item in target.iterdir() if item.suffix == ".json"})
    files: dict[str, str] = {}
    occurrences: Counter = Counter()
    for name in names:
        left_path, right_path = source / name, target / name
        if not left_path.is_file():
            files[name] = "ONLY_TARGET"
            continue
        if not right_path.is_file():
            files[name] = "ONLY_SOURCE"
            continue
        try:
            left = json.loads(left_path.read_text(encoding="utf-8"))
            right = json.loads(right_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            files[name] = "UNREADABLE"
            continue
        found: list = []
        _structure_differences(left, right, "", found)
        files[name] = "DIFFERS" if found else "MATCHED"
        for kind, shaped in found:
            occurrences[(name, kind, shaped)] += 1
    kinds = Counter()
    for (name, kind, shaped), count in occurrences.items():
        kinds[kind] += count
    return {
        "files": files,
        "differenceKindCounts": dict(sorted(kinds.items())),
        "shapes": [{"file": name, "kind": kind, "path": shaped, "count": count}
                   for (name, kind, shaped), count in occurrences.most_common(limit)],
        "shapesTruncated": len(occurrences) > limit,
    }


def compare_keycloak_exports(source: Path, target: Path,
                             profile: str | None = None,
                             exclude_key_providers: bool = False) -> dict:
    source_inventory = keycloak_export_inventory(source, profile, exclude_key_providers)
    target_inventory = keycloak_export_inventory(target, profile, exclude_key_providers)
    report = keycloak_export_difference_report(source, target, profile, exclude_key_providers)
    if source_inventory != target_inventory or report["result"] != "MATCHED":
        paths = report["realmConfigurationPaths"]
        path_summary = json.dumps(paths[:40], separators=(",", ":"))
        remaining = max(0, len(paths) - 40)
        suffix = f" and {remaining} more paths" if remaining else ""
        if report["userInventoryChangedRealms"]:
            suffix += "; user identity, credential, membership or profile inventory changed"
        error = MigrationBlocked(
            "Keycloak realm, user, credential or membership inventory differs; "
            f"redacted realm paths={path_summary}{suffix}",
        )
        structure = keycloak_structure_shape(source, target)
        structure["comparatorInputs"] = {
            "semanticProfile": profile,
            "excludeKeyProviders": exclude_key_providers,
            "sourceInventorySha256": hashlib.sha256(
                json.dumps(source_inventory, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
            "targetInventorySha256": hashlib.sha256(
                json.dumps(target_inventory, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
            "inventoriesEqual": source_inventory == target_inventory,
            "reportResult": report["result"],
            "realmConfigurationPathCount": len(paths),
        }
        error.structure_diagnostic = structure
        raise error
    return {
        "result": "IDENTITY_INVENTORY_MATCHED",
        "semanticProfile": profile,
        "materializedDefaults": report["materializedDefaults"],
        "realmCount": len(source_inventory),
        "userCount": sum(item["userCount"] for item in source_inventory.values()),
        "usersWithCredentials": sum(
            item["usersWithCredentials"] for item in source_inventory.values()
        ),
        "inventorySha256": hashlib.sha256(
            canonical_bytes(source_inventory),
        ).hexdigest(),
        "credentialValuesExposed": False,
    }


# Story 0297 target-only key replacement. Keycloak 26.0.8 verifies tokens only
# with enabled keys (KeyStatus.isEnabled: ACTIVE or PASSIVE), so every imported
# realm key provider is disabled and a generated replacement is added before
# the first target start. Generated factories create fresh key material when
# an imported component has none (validateConfiguration on import). Imported
# key material (rsa, java-keystore, ...) cannot be regenerated: fail closed.
GENERATED_KEY_PROVIDERS = frozenset({
    "rsa-generated", "rsa-enc-generated", "hmac-generated", "aes-generated",
    "ecdsa-generated", "ecdh-generated", "eddsa-generated",
})
_KEY_SHAPE_CONFIG = frozenset({
    "priority", "algorithm", "keySize", "secretSize", "keyUse",
    "ecdsaEllipticCurveKey", "ecdhEllipticCurveKey", "eddsaEllipticCurveKey",
})
_KEY_MATERIAL_CONFIG = frozenset({
    "privateKey", "certificate", "secret", "kid", "ecdsaPrivateKey", "ecdsaPublicKey",
    "ecdsaX509Certificate", "ecdhPrivateKey", "ecdhPublicKey", "ecdhX509Certificate",
    "eddsaPrivateKey", "eddsaPublicKey", "eddsaX509Certificate",
})
KEY_REPLACEMENT_SUFFIX = "-story0297-replacement"


def _realm_key_providers(realm: dict) -> list:
    components = realm.get("components")
    providers = components.get(KEYCLOAK_KEY_PROVIDER_TYPE) if type(components) is dict else None
    if (type(providers) is not list or not providers
            or any(type(item) is not dict or not isinstance(item.get("id"), str)
                   or not item["id"] or type(item.get("config", {})) is not dict
                   for item in providers)):
        raise MigrationBlocked("Keycloak realm key providers are missing or malformed")
    if len({item["id"] for item in providers}) != len(providers):
        raise MigrationBlocked("Keycloak realm key provider identities are duplicated")
    return providers


def _key_material_digest(config: dict) -> str:
    material = {name: config[name] for name in sorted(_KEY_MATERIAL_CONFIG) if name in config}
    return hashlib.sha256(canonical_bytes(material)).hexdigest() if material else ""


def prepare_keycloak_key_replacement(source: Path, output: Path) -> dict:
    """Write an import copy with every realm key provider disabled and replaced."""
    files = _keycloak_realm_files(source)
    if not files:
        raise MigrationBlocked("Keycloak export has no realm to protect")
    output.mkdir(mode=0o700)
    plan = {}
    for path in sorted(source.iterdir()):
        if path.is_symlink() or not path.is_file():
            raise MigrationBlocked("Keycloak export file inventory is unsafe")
        destination = output / path.name
        if path not in files.values():
            destination.write_bytes(path.read_bytes())
            destination.chmod(0o600)
            continue
        realm = _read_json(path)
        providers = _realm_key_providers(realm)
        replaced = []
        for provider in list(providers):
            provider_id = provider.get("providerId")
            if provider_id not in GENERATED_KEY_PROVIDERS:
                raise MigrationBlocked(
                    f"realm {realm.get('realm')!s} uses key provider {provider_id!s}, whose "
                    "imported key material cannot be replaced by generation; target-only key "
                    "replacement needs separately supplied keys"
                )
            config = provider.setdefault("config", {})
            replacement = {
                "id": str(uuid.uuid4()),
                "name": f"{provider.get('name') or provider_id}{KEY_REPLACEMENT_SUFFIX}",
                "providerId": provider_id,
                "subComponents": {},
                "config": {**{name: value for name, value in config.items()
                              if name in _KEY_SHAPE_CONFIG},
                           "enabled": ["true"], "active": ["true"]},
            }
            config["enabled"] = ["false"]
            config["active"] = ["false"]
            providers.append(replacement)
            replaced.append({"importedId": provider["id"], "replacementId": replacement["id"],
                             "providerId": provider_id})
        plan[realm["realm"]] = sorted(replaced, key=lambda item: item["importedId"])
        destination.write_bytes(canonical_bytes(realm))
        destination.chmod(0o600)
    return plan


def verify_keycloak_key_replacement(source: Path, target: Path, plan: dict) -> dict:
    """Prove from the post-import export that only the planned key change happened."""
    source_files = _keycloak_realm_files(source)
    target_files = _keycloak_realm_files(target)
    if set(source_files) != set(target_files) or set(plan) != set(source_files):
        raise MigrationBlocked("Keycloak key replacement realm set differs")
    realms = {}
    for name in sorted(plan):
        before = {item["id"]: item for item in _realm_key_providers(_read_json(source_files[name]))}
        after = {item["id"]: item for item in _realm_key_providers(_read_json(target_files[name]))}
        entries = plan[name]
        replacements = {entry["replacementId"]: entry for entry in entries}
        if ({entry["importedId"] for entry in entries} != set(before)
                or set(after) != set(before) | set(replacements)):
            raise MigrationBlocked(f"realm {name} key providers differ from the replacement plan")
        for imported_id, original in before.items():
            imported = after[imported_id]
            config = dict(imported.get("config") or {})
            if (config.pop("enabled", None) != ["false"] or config.pop("active", None) != ["false"]
                    or {key: value for key, value in imported.items() if key != "config"}
                    != {key: value for key, value in original.items() if key != "config"}
                    or config != {key: value for key, value in (original.get("config") or {}).items()
                                  if key not in {"enabled", "active"}}):
                raise MigrationBlocked(f"realm {name} imported key provider is not exactly disabled")
        for replacement_id, entry in replacements.items():
            replacement = after[replacement_id]
            config = replacement.get("config") or {}
            material = _key_material_digest(config)
            if (replacement.get("providerId") != entry["providerId"]
                    or config.get("enabled", ["true"]) != ["true"]
                    or config.get("active", ["true"]) != ["true"]
                    or not material
                    or material == _key_material_digest(before[entry["importedId"]].get("config") or {})):
                raise MigrationBlocked(f"realm {name} replacement key is missing, inactive or reused")
        realms[name] = {
            "importedProvidersDisabled": len(before),
            "replacementProvidersActive": len(replacements),
            "providers": entries,
        }
    return {
        "evidenceVersion": 1,
        "keycloakSemantics": "26.0.8",
        "result": "IMPORTED_REALM_KEYS_DISABLED",
        "realms": realms,
        "allImportedProvidersDisabled": True,
        "keyMaterialReported": False,
    }


def require_key_replacement(root: Path, record: dict) -> dict:
    """Refuse target startup unless journaled evidence proves imported keys are disabled."""
    digest = record.get("keycloakKeyReplacementSha256")
    if not isinstance(digest, str):
        raise MigrationBlocked("journal lacks the Keycloak key replacement evidence")
    evidence = read_evidence(root, record["operationId"], "keycloak-key-replacement.json")
    payload = (json.dumps(evidence, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if (hashlib.sha256(payload).hexdigest() != digest
            or evidence.get("allImportedProvidersDisabled") is not True
            or evidence.get("result") != "IMPORTED_REALM_KEYS_DISABLED"):
        raise MigrationBlocked("Keycloak key replacement evidence does not match the journal")
    return evidence


def canonical_bytes(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def flyway_sql_checksum(path: Path) -> int:
    """Match Flyway's encoding/line-ending-independent SQL CRC32 checksum."""
    if path.is_symlink() or not path.is_file():
        raise MigrationBlocked("Flyway migration resource is missing or unsafe")
    try:
        return flyway_sql_bytes_checksum(path.read_bytes())
    except OSError as error:
        raise MigrationBlocked("Flyway SQL resource is unreadable or not UTF-8") from error


def flyway_sql_bytes_checksum(data: bytes) -> int:
    checksum = 0
    try:
        with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig", newline=None) as stream:
            for line in stream:
                if line.endswith("\n"):
                    line = line[:-1]
                checksum = zlib.crc32(line.encode("utf-8"), checksum)
    except UnicodeError as error:
        raise MigrationBlocked("Flyway SQL resource is unreadable or not UTF-8") from error
    checksum &= 0xffffffff
    return checksum if checksum < 0x80000000 else checksum - 0x100000000


def flyway_migration_inventory(directory: Path) -> dict[str, int]:
    if directory.is_symlink() or not directory.is_dir():
        raise MigrationBlocked("verified target Flyway migration directory is unavailable")
    migrations = {}
    for path in directory.iterdir():
        match = re.fullmatch(r"V([0-9]+(?:\.[0-9]+)*)__([^/]+)\.sql", path.name)
        if not match:
            continue
        version = match.group(1)
        if version in migrations or path.is_symlink() or not path.is_file():
            raise MigrationBlocked("Flyway migration resources are ambiguous or unsafe")
        migrations[version] = flyway_sql_checksum(path)
    if not migrations:
        raise MigrationBlocked("target release contains no versioned SQL migrations")
    return migrations


def validate_flyway_history(history: list[dict], migration_directory: Path | dict,
                            expected_latest: str = "105") -> dict:
    """Compare applied SQL migration checksums with the selected target resources."""
    migrations = (dict(migration_directory) if isinstance(migration_directory, dict)
                  else flyway_migration_inventory(migration_directory))
    if not isinstance(history, list) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", expected_latest):
        raise MigrationBlocked("Flyway history evidence is malformed")

    def version_key(value: str):
        return tuple(int(part) for part in value.split("."))

    latest = version_key(expected_latest)
    expected = {
        version: checksum for version, checksum in migrations.items()
        if version_key(version) <= latest
    }
    if not expected or max(map(version_key, expected)) != latest:
        raise MigrationBlocked("selected target omits the expected Flyway schema version")
    observed = {}
    for row in history:
        if (not isinstance(row, dict)
                or not isinstance(row.get("success"), bool)
                or not isinstance(row.get("type"), str)):
            raise MigrationBlocked("Flyway history row is malformed")
        version = row.get("version")
        if version is None:
            if not row["success"]:
                raise MigrationBlocked("Flyway history contains a failed non-versioned migration")
            continue
        if not isinstance(version, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", version):
            raise MigrationBlocked("Flyway history contains an unsupported migration version")
        if not row["success"]:
            raise MigrationBlocked("Flyway history contains an unsuccessful migration")
        if row["type"] != "SQL" or type(row.get("checksum")) is not int:
            raise MigrationBlocked("Flyway history contains a non-SQL or checksum-free migration")
        if version in observed:
            raise MigrationBlocked("Flyway history contains duplicate versioned migrations")
        observed[version] = row["checksum"]
    if observed != expected:
        raise MigrationBlocked(
            "source Flyway history differs from the selected target's "
            f"V1–V{expected_latest} SQL checksums"
        )
    fingerprint = hashlib.sha256(canonical_bytes({
        version: {"checksum": checksum} for version, checksum in sorted(
            expected.items(), key=lambda item: version_key(item[0]),
        )
    })).hexdigest()
    return {
        "result": "FLYWAY_HISTORY_MATCHED",
        "latestVersion": expected_latest,
        "migrationCount": len(expected),
        "sourceAndTargetFingerprint": fingerprint,
        "v106Applied": "106" in observed,
    }


def source_fingerprint(components: dict, version: int = DESCRIPTOR_VERSION) -> str:
    """Bind immutable container/config/storage identity, excluding runtime state.

    Version 1 (legacy captures) also binds Compose and environment-file
    locations, working directory, modes and availability. Version 2 binds only
    the content evidence of those inputs, so moving an unchanged file cannot
    change source identity, while any content change still does. Container,
    image, mount and port identity is bound identically in both versions.
    """
    if version not in {LEGACY_DESCRIPTOR_VERSION, DESCRIPTOR_VERSION}:
        raise MigrationBlocked("source fingerprint version is unsupported")
    identity = {}
    for service, component in sorted(components.items()):
        entry = {
            key: component[key]
            for key in (
                "containerId", "containerName", "imageReference", "imageId",
                "composeProject", "composeWorkingDirectory", "composeFiles",
                "environmentFiles", "mounts", "ports", "restartPolicy",
                "keycloakDataStorage", "configurationCompleteness",
            )
        }
        if version == DESCRIPTOR_VERSION:
            entry.pop("composeWorkingDirectory")
            for key in ("composeFiles", "environmentFiles"):
                entry[key] = [
                    {"sha256": item["sha256"], "size": item["size"], "mode": item["mode"]}
                    for item in component[key]
                ]
        identity[service] = entry
    if version == DESCRIPTOR_VERSION:
        identity = {"fingerprintVersion": DESCRIPTOR_VERSION, "components": identity}
    return hashlib.sha256(canonical_bytes(identity)).hexdigest()


def _file_identity(path_value: str) -> dict:
    path = Path(path_value)
    item = {"path": str(path), "available": False, "sha256": None}
    try:
        info = path.stat(follow_symlinks=False)
        if (not stat.S_ISREG(info.st_mode) or path.is_symlink()
                or info.st_size > 16 * 1024**2):
            return item
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        item.update({
            "available": True,
            "mode": stat.S_IMODE(info.st_mode),
            "size": info.st_size,
            "sha256": digest.hexdigest(),
        })
    except OSError:
        pass
    return item


def _label_paths(labels: dict, key: str) -> list[str]:
    raw = labels.get(key, "")
    return sorted({part.strip() for part in raw.split(",") if part.strip()})


def _port_bindings(ports: dict | None) -> list[dict]:
    result = []
    for container_port, bindings in sorted((ports or {}).items()):
        for binding in bindings or []:
            result.append({
                "containerPort": container_port,
                "hostIp": binding.get("HostIp", ""),
                "hostPort": binding.get("HostPort", ""),
            })
    return sorted(result, key=lambda row: (
        row["containerPort"], row["hostIp"], row["hostPort"],
    ))


def _apply_retained_evidence(by_service: dict, retained: dict) -> dict:
    """Carry legacy Compose evidence forward; live inputs may only confirm it.

    A captured input that is still present must match its captured content,
    and an input recorded as UNKNOWN must not reappear. Absent inputs stay
    explicit UNKNOWN provenance: they are never regenerated or trusted.
    """
    captured_components = retained.get("components")
    if not isinstance(captured_components, dict) or set(captured_components) != set(by_service):
        raise MigrationBlocked("retained source evidence does not match the live services")
    unknown = []
    retained_unverifiable = []
    for service, component in by_service.items():
        captured = captured_components[service]
        component["composeWorkingDirectory"] = captured["composeWorkingDirectory"]
        for key, role in (("composeFiles", "compose"), ("environmentFiles", "environment")):
            live_items, captured_items = component[key], captured[key]
            if len(live_items) != len(captured_items):
                raise MigrationBlocked("retained Compose input inventory no longer matches the live source")
            for index, (live, kept) in enumerate(zip(live_items, captured_items)):
                if live["path"] != kept["path"]:
                    raise MigrationBlocked("retained Compose input location no longer matches the live source")
                if live["available"]:
                    if not kept["available"]:
                        raise MigrationBlocked("an input recorded as UNKNOWN has reappeared; refusing to trust it")
                    if any(live[field] != kept[field] for field in ("sha256", "size", "mode")):
                        raise MigrationBlocked("a retained Compose or environment input content changed")
                if not kept["available"]:
                    # UNKNOWN_AT_CAPTURE: never present in the capture.
                    unknown.append({
                        "service": service, "role": role,
                        "index": index, "path": kept["path"],
                    })
                elif not live["available"]:
                    # RETAINED_UNVERIFIABLE: digest captured, now absent. Its
                    # original content is not reconstructed or reverified.
                    retained_unverifiable.append({
                        "service": service, "role": role, "index": index,
                        "path": kept["path"], "capturedSha256": kept["sha256"],
                        "capturedSize": kept["size"], "capturedMode": kept["mode"],
                    })
            component[key] = [dict(item) for item in captured_items]
    order = (lambda item: (item["service"], item["role"], item["index"]))
    unknown.sort(key=order)
    retained_unverifiable.sort(key=order)
    return {
        "mode": RETAINED_PROVENANCE_MODE,
        "retainedSourceFingerprint": retained["sourceFingerprint"],
        "reverifiable": False,
        "unknownInputs": unknown,
        "retainedUnverifiableInputs": retained_unverifiable,
    }


def _validate_retained_inputs(components: dict, listed: list) -> None:
    """Each RETAINED_UNVERIFIABLE entry must match its captured digest binding."""
    if not isinstance(listed, list):
        raise MigrationBlocked("retained input classification is invalid")
    keys = []
    for entry in listed:
        if (not isinstance(entry, dict)
                or set(entry) != {
                    "service", "role", "index", "path",
                    "capturedSha256", "capturedSize", "capturedMode",
                }
                or entry["service"] not in components
                or entry["role"] not in {"compose", "environment"}
                or not isinstance(entry["index"], int)):
            raise MigrationBlocked("retained input classification is invalid")
        key = "composeFiles" if entry["role"] == "compose" else "environmentFiles"
        items = components[entry["service"]][key]
        if not 0 <= entry["index"] < len(items):
            raise MigrationBlocked("retained input classification is invalid")
        item = items[entry["index"]]
        if (item["available"] is not True
                or item["path"] != entry["path"]
                or item["sha256"] != entry["capturedSha256"]
                or item["size"] != entry["capturedSize"]
                or item["mode"] != entry["capturedMode"]):
            raise MigrationBlocked("retained input classification is invalid")
        keys.append((entry["service"], entry["role"], entry["index"]))
    if keys != sorted(keys) or len(set(keys)) != len(keys):
        raise MigrationBlocked("retained input classification is invalid")


def _input_evidence_summary(descriptor: dict) -> dict:
    """Operator-visible account of each Compose and environment input's state."""
    provenance = descriptor.get("contentProvenance")
    total = sum(
        len(component[key])
        for component in descriptor["components"].values()
        for key in ("composeFiles", "environmentFiles")
    )
    if provenance is None:
        return {"PRESENT_VERIFIED": total, "RETAINED_UNVERIFIABLE": [], "UNKNOWN_AT_CAPTURE": []}
    unknown = provenance["unknownInputs"]
    retained = provenance["retainedUnverifiableInputs"]
    return {
        "PRESENT_VERIFIED": total - len(unknown) - len(retained),
        "RETAINED_UNVERIFIABLE": [
            {key: item[key] for key in ("service", "role", "index", "path", "capturedSha256")}
            for item in retained
        ],
        "UNKNOWN_AT_CAPTURE": unknown,
    }


def descriptor_from_inspect(containers: list[dict], project: str = PROJECT,
                            retained: dict | None = None) -> dict:
    """Build a source descriptor from live Docker evidence.

    Without retained evidence (or with a version 2 descriptor) every Compose and
    environment input must currently exist, and identity is content-based. A
    legacy version 1 descriptor is carried forward explicitly instead.
    """
    if not _valid_source_project(project):
        raise MigrationBlocked("source Compose project identity is invalid")
    if retained is not None and retained.get("project") != project:
        raise MigrationBlocked("retained source descriptor belongs to a different project")
    by_service = {}
    for item in containers:
        labels = item.get("Config", {}).get("Labels") or {}
        if labels.get("com.docker.compose.project") != project:
            continue
        service = labels.get("com.docker.compose.service", "")
        if service not in REQUIRED_SERVICES or service in by_service:
            raise MigrationBlocked("historical Compose services are unknown or ambiguous")
        image_id = item.get("Image", "")
        container_id = item.get("Id", "")
        image_ref = item.get("Config", {}).get("Image", "")
        if (not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id)
                or not re.fullmatch(r"[0-9a-f]{12,64}", container_id)
                or not image_ref):
            raise MigrationBlocked("container or image identity is incomplete")

        config_files = _label_paths(labels, "com.docker.compose.project.config_files")
        env_files = _label_paths(labels, "com.docker.compose.project.environment_file")
        if not env_files:
            working_directory = labels.get("com.docker.compose.project.working_dir", "")
            default_env = Path(working_directory) / ".env" if working_directory else None
            if default_env and default_env.is_file():
                env_files = [str(default_env)]
        mounts = []
        for mount in item.get("Mounts", []):
            mounts.append({
                "type": mount.get("Type", ""),
                "name": mount.get("Name") or "",
                "source": mount.get("Source") or "",
                "destination": mount.get("Destination", ""),
                "rw": mount.get("RW") is True,
            })
        mounts.sort(key=lambda row: (row["destination"], row["type"], row["name"]))
        keycloak_data_mounts = [
            mount for mount in mounts if mount["destination"] == KEYCLOAK_DATA
        ]
        if service == "keycloak" and keycloak_data_mounts:
            keycloak_storage = "MOUNTED"
        elif service == "keycloak":
            keycloak_storage = "CONTAINER_WRITABLE_LAYER"
        else:
            keycloak_storage = "NOT_APPLICABLE"
        by_service[service] = {
            "containerId": container_id,
            "containerName": item.get("Name", "").lstrip("/"),
            "imageReference": image_ref,
            "imageId": image_id,
            "state": item.get("State", {}).get("Status", "UNKNOWN"),
            "composeProject": project,
            "composeWorkingDirectory": labels.get(
                "com.docker.compose.project.working_dir", "",
            ),
            "composeFiles": [_file_identity(path) for path in config_files],
            "environmentFiles": [_file_identity(path) for path in env_files],
            "mounts": mounts,
            # Declared bindings survive a stop; NetworkSettings.Ports is
            # runtime state that Docker clears for stopped containers.
            "ports": _port_bindings(item.get("HostConfig", {}).get("PortBindings")),
            "restartPolicy": item.get("HostConfig", {}).get(
                "RestartPolicy", {},
            ).get("Name", ""),
            "keycloakDataStorage": keycloak_storage,
            "configurationCompleteness": "COMPOSE_AND_DECLARED_ENV_FILES_ONLY",
        }
    if set(by_service) != REQUIRED_SERVICES:
        missing = REQUIRED_SERVICES - set(by_service)
        raise MigrationBlocked(
            "historical Compose source is incomplete or has unknown services"
            + (f" (missing {len(missing)})" if missing else "")
        )
    for service, destination in PERSISTENT_TARGETS.items():
        matches = [
            mount for mount in by_service[service]["mounts"]
            if mount["destination"] == destination
        ]
        if len(matches) != 1 or matches[0]["type"] != "volume" or not matches[0]["name"]:
            raise MigrationBlocked(
                "historical authoritative storage mount is missing or ambiguous"
            )
    provenance = None
    if retained is None or retained.get("schemaVersion") == DESCRIPTOR_VERSION:
        for component in by_service.values():
            for key in ("composeFiles", "environmentFiles"):
                if any(not item["available"] for item in component[key]):
                    raise MigrationBlocked(
                        "historical Compose or environment input is unavailable; "
                        "retained legacy evidence is required",
                    )
        version = DESCRIPTOR_VERSION
    elif retained.get("schemaVersion") == LEGACY_DESCRIPTOR_VERSION:
        version = LEGACY_DESCRIPTOR_VERSION
        provenance = _apply_retained_evidence(by_service, retained)
    else:
        raise MigrationBlocked("retained source descriptor version is unsupported")
    descriptor = {
        "schemaVersion": version,
        "sourceKind": "historical-compose",
        "project": project,
        "sourceReleaseIdentity": None,
        "components": dict(sorted(by_service.items())),
    }
    if provenance is not None:
        descriptor["contentProvenance"] = provenance
    descriptor["sourceFingerprint"] = source_fingerprint(descriptor["components"], version)
    return descriptor


def docker_inspect(project: str = PROJECT, docker: str = "docker") -> list[dict]:
    try:
        listed = subprocess.run(
            [docker, "container", "ls", "--all", "--quiet",
             "--filter", f"label=com.docker.compose.project={project}"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        if listed.returncode:
            raise MigrationBlocked("Docker could not enumerate the historical source")
        ids = sorted(set(listed.stdout.decode("ascii", "strict").split()))
        if not ids:
            raise MigrationBlocked("historical Compose containers were not found")
        inspected = subprocess.run(
            [docker, "container", "inspect", *ids], stdin=subprocess.DEVNULL,
            capture_output=True, timeout=30, check=False,
        )
        if inspected.returncode:
            raise MigrationBlocked("Docker could not inspect the historical source")
        values = json.loads(inspected.stdout)
    except (OSError, subprocess.TimeoutExpired, UnicodeError, json.JSONDecodeError) as error:
        raise MigrationBlocked("historical source inspection is unavailable") from error
    if not isinstance(values, list):
        raise MigrationBlocked("Docker returned an unsupported source inventory")
    return values


def collect_descriptor(project: str | None = None, docker: str = "docker",
                       retained: dict | None = None) -> dict:
    """Inventory the source project; a retained descriptor fixes its project."""
    if project is None:
        project = retained.get("project", PROJECT) if retained is not None else PROJECT
    return descriptor_from_inspect(docker_inspect(project, docker), project, retained)


def read_descriptor(path: Path, *, legacy_capture: bool = False) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2 * 1024**2:
        raise MigrationBlocked("source descriptor is missing, unsafe or too large")
    info = path.stat(follow_symlinks=False)
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise MigrationBlocked("source descriptor permissions or ownership are unsafe")
    try:
        descriptor = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise MigrationBlocked("source descriptor is malformed or unreadable") from error
    return validate_descriptor(descriptor, legacy_capture=legacy_capture)


def _valid_file_evidence(item: dict, *, allow_unavailable: bool) -> bool:
    if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not item["path"]:
        return False
    if item.get("available") is False:
        return (allow_unavailable and set(item) == {"path", "available", "sha256"}
                and item.get("sha256") is None)
    return (item.get("available") is True
            and set(item) == {"path", "available", "sha256", "size", "mode"}
            and isinstance(item["size"], int) and item["size"] >= 0
            and isinstance(item["mode"], int)
            and re.fullmatch(r"[0-9a-f]{64}", str(item["sha256"])) is not None)


def validate_descriptor(descriptor: dict, *, legacy_capture: bool = False) -> dict:
    """Validate a source descriptor.

    Version 2 binds Compose content evidence and requires every input present.
    Version 1 is the legacy location-bound identity: unavailable inputs are
    accepted only with explicit contentProvenance listing exactly those inputs
    as UNKNOWN, or when legacy_capture is set for adoption of a legacy file.
    """
    base_keys = {
        "schemaVersion", "sourceKind", "project", "sourceReleaseIdentity",
        "components", "sourceFingerprint",
    }
    version = descriptor.get("schemaVersion") if isinstance(descriptor, dict) else None
    if (not isinstance(descriptor, dict)
            or not base_keys <= set(descriptor)
            or not set(descriptor) <= base_keys | {"contentProvenance"}
            or version not in {DESCRIPTOR_VERSION, LEGACY_DESCRIPTOR_VERSION}
            or ("contentProvenance" in descriptor and version != LEGACY_DESCRIPTOR_VERSION)
            or descriptor.get("sourceKind") != "historical-compose"
            or not _valid_source_project(descriptor.get("project"))
            or descriptor.get("sourceReleaseIdentity") is not None
            or not isinstance(descriptor.get("components"), dict)
            or set(descriptor["components"]) != REQUIRED_SERVICES):
        raise MigrationBlocked("source descriptor identity or fingerprint is invalid")
    unavailable_allowed = version == LEGACY_DESCRIPTOR_VERSION and (
        "contentProvenance" in descriptor or legacy_capture
    )
    component_fields = {
        "containerId", "containerName", "imageReference", "imageId", "state",
        "composeProject", "composeWorkingDirectory", "composeFiles",
        "environmentFiles", "mounts", "ports", "restartPolicy",
        "keycloakDataStorage", "configurationCompleteness",
    }
    for component in descriptor["components"].values():
        if (not isinstance(component, dict) or set(component) != component_fields
                or component.get("composeProject") != descriptor.get("project")
                or component.get("configurationCompleteness")
                != "COMPOSE_AND_DECLARED_ENV_FILES_ONLY"
                or not re.fullmatch(r"[0-9a-f]{12,64}", str(component.get("containerId", "")))
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", str(component.get("imageId", "")))
                or not isinstance(component.get("imageReference"), str)
                or not component["imageReference"]
                or not isinstance(component.get("containerName"), str)
                or component.get("state") not in {
                    "created", "running", "restarting", "paused", "exited", "dead",
                }):
            raise MigrationBlocked("source descriptor component is malformed")
        for files in (component["composeFiles"], component["environmentFiles"]):
            if not isinstance(files, list) or any(
                    not _valid_file_evidence(item, allow_unavailable=unavailable_allowed)
                    for item in files):
                raise MigrationBlocked("source Compose or environment-file evidence is incomplete")
        if not component["composeFiles"]:
            raise MigrationBlocked("source Compose file evidence is incomplete")
        if not isinstance(component["mounts"], list) or not isinstance(component["ports"], list):
            raise MigrationBlocked("source mount or port inventory is malformed")
        for mount in component["mounts"]:
            if (not isinstance(mount, dict)
                    or set(mount) != {"type", "name", "source", "destination", "rw"}
                    or mount["type"] not in {"volume", "bind", "tmpfs"}
                    or not all(isinstance(mount[key], str)
                               for key in ("name", "source", "destination"))
                    or type(mount["rw"]) is not bool):
                raise MigrationBlocked("source mount inventory is malformed")
        for port in component["ports"]:
            if (not isinstance(port, dict)
                    or set(port) != {"containerPort", "hostIp", "hostPort"}
                    or not all(isinstance(value, str) for value in port.values())):
                raise MigrationBlocked("source port inventory is malformed")
    for service, destination in PERSISTENT_TARGETS.items():
        matches = [
            mount for mount in descriptor["components"][service]["mounts"]
            if mount["destination"] == destination
        ]
        if len(matches) != 1 or matches[0]["type"] != "volume" or not matches[0]["name"]:
            raise MigrationBlocked("historical authoritative storage mount is missing or ambiguous")
    keycloak = descriptor["components"]["keycloak"]
    if keycloak.get("keycloakDataStorage") != "CONTAINER_WRITABLE_LAYER":
        raise MigrationBlocked("observed Keycloak data storage no longer matches the assessed source")
    expected_unknown = sorted(
        (
            {"service": service, "role": role, "index": index, "path": item["path"]}
            for service, component in descriptor["components"].items()
            for role, key in (("compose", "composeFiles"), ("environment", "environmentFiles"))
            for index, item in enumerate(component[key])
            if item["available"] is False
        ),
        key=lambda item: (item["service"], item["role"], item["index"]),
    )
    provenance = descriptor.get("contentProvenance")
    if provenance is None:
        if expected_unknown and not legacy_capture:
            raise MigrationBlocked("source descriptor has UNKNOWN inputs without provenance")
    elif (not isinstance(provenance, dict)
          or set(provenance) != {
              "mode", "retainedSourceFingerprint", "reverifiable",
              "unknownInputs", "retainedUnverifiableInputs",
          }
          or provenance["mode"] != RETAINED_PROVENANCE_MODE
          or provenance["reverifiable"] is not False
          or not re.fullmatch(r"[0-9a-f]{64}", str(provenance["retainedSourceFingerprint"]))
          or provenance["unknownInputs"] != expected_unknown):
        raise MigrationBlocked("source descriptor content provenance is invalid")
    if provenance is not None:
        _validate_retained_inputs(descriptor["components"], provenance["retainedUnverifiableInputs"])
    if descriptor.get("sourceFingerprint") != source_fingerprint(descriptor["components"], version):
        raise MigrationBlocked("source descriptor identity or fingerprint is invalid")
    return descriptor


def verify_stopped(descriptor: dict, observed: dict) -> None:
    if descriptor.get("sourceFingerprint") != observed.get("sourceFingerprint"):
        raise MigrationBlocked("historical source identity changed since inventory")
    if any(item.get("state") != "exited" for item in observed["components"].values()):
        raise MigrationBlocked("all historical source services must be stopped before capture")
    source_volumes = {
        mount["name"]
        for component in observed["components"].values()
        for mount in component["mounts"]
        if mount["type"] == "volume" and mount["name"]
    }
    if not source_volumes:
        raise MigrationBlocked("historical persistent-volume inventory is empty")


def verify_no_external_mount_users(observed: dict, running_containers: list[dict]) -> None:
    source_ids = {
        item["containerId"] for item in observed["components"].values()
    }
    source_mounts = [
        mount
        for item in observed["components"].values()
        for mount in item["mounts"]
    ]
    for container in running_containers:
        if container.get("Id") in source_ids:
            raise MigrationBlocked("a historical source service is still running")
        for mount in container.get("Mounts", []):
            shared_volume = any(
                source["type"] == "volume" and source["name"]
                and mount.get("Name") == source["name"]
                for source in source_mounts
            )
            target = Path(mount.get("Source", "")).resolve(strict=False)
            shared_bind = any(
                source["type"] == "bind" and source["source"]
                and (
                    (source_path := Path(source["source"]).resolve(strict=False)) == target
                    or source_path in target.parents
                    or target in source_path.parents
                )
                for source in source_mounts
            )
            if shared_volume or shared_bind:
                raise MigrationBlocked(
                    "another running container still references historical source data"
                )


def summarize_keycloak_data_archive(stream) -> dict:
    files = []
    seen = set()
    total_bytes = 0
    try:
        with tarfile.open(fileobj=stream, mode="r|") as archive:
            for member in archive:
                path = PurePosixPath(member.name)
                normalized = path.as_posix()
                if (path.is_absolute() or ".." in path.parts
                        or member.name.rstrip("/") != normalized
                        or not normalized or normalized == "."):
                    raise MigrationBlocked(
                        "Keycloak data contains an unsafe or non-regular archive member"
                    )
                if normalized in seen:
                    raise MigrationBlocked("Keycloak data archive contains duplicate paths")
                seen.add(normalized)
                if member.isdir():
                    continue
                if not member.isfile():
                    raise MigrationBlocked(
                        "Keycloak data contains an unsafe or non-regular archive member"
                    )
                payload = archive.extractfile(member)
                if payload is None:
                    raise MigrationBlocked("Keycloak data member is unreadable")
                digest = hashlib.sha256()
                size = 0
                while block := payload.read(1024 * 1024):
                    size += len(block)
                    if size > MAX_KEYCLOAK_DATA_BYTES:
                        raise MigrationBlocked("Keycloak data archive exceeds the bounded scan size")
                    digest.update(block)
                total_bytes += size
                if total_bytes > MAX_KEYCLOAK_DATA_BYTES:
                    raise MigrationBlocked("Keycloak data archive exceeds the bounded scan size")
                files.append({
                    "path": path.as_posix(),
                    "size": size,
                    "sha256": digest.hexdigest(),
                    "mode": member.mode & 0o777,
                })
                if len(files) > MAX_KEYCLOAK_DATA_FILES:
                    raise MigrationBlocked("Keycloak data archive exceeds the bounded file count")
    except (OSError, tarfile.TarError) as error:
        raise MigrationBlocked("Keycloak data archive is unreadable") from error
    files.sort(key=lambda item: item["path"])
    if not any(item["path"].endswith("keycloakdb.mv.db") for item in files):
        raise MigrationBlocked("historical Keycloak H2 database was not found")
    return {
        "result": "READ_ONLY_INVENTORY",
        "fileCount": len(files),
        "totalBytes": total_bytes,
        "inventorySha256": hashlib.sha256(
            canonical_bytes({"files": files}),
        ).hexdigest(),
        "h2FilePresent": True,
    }


def inspect_stopped_keycloak_data(container_id: str, docker: str = "docker") -> dict:
    if not re.fullmatch(r"[0-9a-f]{12,64}", container_id):
        raise MigrationBlocked("Keycloak source container identity is malformed")
    try:
        process = subprocess.Popen(
            [docker, "container", "cp", f"{container_id}:{KEYCLOAK_DATA}", "-"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        raise MigrationBlocked("Docker could not stream stopped Keycloak data") from error
    assert process.stdout is not None
    try:
        result = summarize_keycloak_data_archive(process.stdout)
        process.stdout.close()
        if process.wait(timeout=60):
            raise MigrationBlocked("Docker could not read stopped Keycloak data")
        return result
    except (OSError, subprocess.TimeoutExpired) as error:
        process.kill()
        process.wait()
        raise MigrationBlocked("stopped Keycloak data inspection failed") from error
    except Exception:
        if process.poll() is None:
            process.kill()
            process.wait()
        raise


def _source_paths(descriptor: dict) -> list[Path]:
    """Return all declared Compose inputs and bind sources; reject unsafe trees."""
    # Legacy Compose/environment inputs are not reverifiable: present ones are
    # copied, absent ones remain digests-only evidence in the descriptor.
    legacy = descriptor.get("schemaVersion") == LEGACY_DESCRIPTOR_VERSION
    roots: dict[Path, bool] = {}
    for component in descriptor["components"].values():
        for collection in ("composeFiles", "environmentFiles"):
            for item in component[collection]:
                if item["available"]:
                    path_value = Path(item["path"])
                    roots[path_value] = roots.get(path_value, True) and legacy
        for mount in component["mounts"]:
            if mount["type"] == "bind" and mount["source"]:
                roots[Path(mount["source"])] = False

    files = set()
    for source, optional in roots.items():
        if source.is_symlink():
            raise MigrationBlocked("a required historical configuration or bind source is unavailable")
        if not source.exists():
            if optional:
                continue
            raise MigrationBlocked("a required historical configuration or bind source is unavailable")
        if source.is_file():
            files.add(source.resolve(strict=True))
            continue
        if not source.is_dir():
            raise MigrationBlocked("a historical bind source has an unsupported filesystem type")
        for current, directories, names in os.walk(source, followlinks=False):
            current_path = Path(current)
            for name in list(directories):
                item = current_path / name
                if item.is_symlink():
                    raise MigrationBlocked("historical bind source contains a symbolic link")
            for name in names:
                item = current_path / name
                if item.is_symlink() or not item.is_file():
                    raise MigrationBlocked("historical bind source contains an unsupported file")
                files.add(item.resolve(strict=True))
                if len(files) > MAX_SOURCE_FILES:
                    raise MigrationBlocked("historical bind-source inventory exceeds its file limit")
    if len(files) > MAX_SOURCE_FILES:
        raise MigrationBlocked("historical configuration inventory exceeds its file limit")
    total = sum(path.stat().st_size for path in files)
    if total > MAX_SOURCE_FILE_BYTES:
        raise MigrationBlocked("historical configuration inventory exceeds its size limit")
    return sorted(files, key=lambda path: str(path))


def _hash_file(path: Path) -> tuple[int, str]:
    before = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(before.st_mode) or path.is_symlink():
        raise MigrationBlocked("historical configuration changed to an unsupported file")
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            size += len(block)
            digest.update(block)
    after = path.stat(follow_symlinks=False)
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise MigrationBlocked("historical configuration changed during backup capture")
    return size, digest.hexdigest()


def _snapshot_command(argv: list[str], kind: str) -> tuple[int, str]:
    """Stream and validate a Docker tar without writing plaintext to disk."""
    recovery = _recovery_module()
    try:
        process = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        raise MigrationBlocked(f"required historical snapshot command is unavailable: {Path(argv[0]).name}") from error
    assert process.stdout is not None
    reader = recovery.HashingReader(process.stdout)
    try:
        if kind == "docker-volume-tar":
            recovery.validate_volume_stream(reader)
        elif kind == "keycloak-data-tar":
            summarize_keycloak_data_archive(reader)
        # Tar validators stop at the end-of-archive marker and leave the stream's
        # trailing padding unread. Drain to EOF so the recorded size and digest
        # cover every byte the encryption pass will later read.
        while reader.read(1024 * 1024):
            pass
        process.stdout.close()
        if process.wait(timeout=120):
            raise MigrationBlocked(f"historical snapshot command failed: {Path(argv[0]).name}")
        return reader.size, reader.digest.hexdigest()
    except (OSError, subprocess.TimeoutExpired) as error:
        if process.poll() is None:
            process.kill()
            process.wait()
        raise MigrationBlocked("historical snapshot stream could not be completed") from error
    except Exception:
        if process.poll() is None:
            process.kill()
            process.wait()
        raise
    finally:
        if not process.stdout.closed:
            process.stdout.close()


def _stream_command_to_tar(archive, info, argv: list[str], expected_size: int,
                           expected_digest: str) -> None:
    recovery = _recovery_module()
    try:
        process = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        raise MigrationBlocked(f"required historical snapshot command is unavailable: {Path(argv[0]).name}") from error
    assert process.stdout is not None
    reader = recovery.HashingReader(process.stdout)
    try:
        archive.addfile(info, reader)
        extra = process.stdout.read(1)
        process.stdout.close()
        if (process.wait(timeout=120) or extra or reader.size != expected_size
                or reader.digest.hexdigest() != expected_digest):
            raise MigrationBlocked("historical source changed between verification and encryption")
    except (OSError, subprocess.TimeoutExpired) as error:
        if process.poll() is None:
            process.kill()
            process.wait()
        raise MigrationBlocked("historical snapshot stream could not be completed") from error
    except Exception:
        if process.poll() is None:
            process.kill()
            process.wait()
        raise
    finally:
        if not process.stdout.closed:
            process.stdout.close()


def _credential_key_from_inspect(inspected: list[dict]) -> tuple[str, bytes]:
    values = []
    for row in inspected:
        if row.get("Config", {}).get("Labels", {}).get(
                "com.docker.compose.service") != "ai-engine":
            continue
        for entry in row.get("Config", {}).get("Env") or []:
            if isinstance(entry, str) and entry.startswith("DEVLOG_CREDENTIAL_ENCRYPTION_KEY="):
                values.append(entry.split("=", 1)[1])
    if len(values) != 1 or not values[0]:
        raise MigrationBlocked("the exact AI Engine credential-encryption key is missing or ambiguous")
    try:
        raw = values[0].encode("ascii")
        decoded = base64.urlsafe_b64decode(raw)
    except (UnicodeEncodeError, ValueError) as error:
        raise MigrationBlocked("the AI Engine credential-encryption key has an invalid format") from error
    if len(decoded) != 32:
        raise MigrationBlocked("the AI Engine credential-encryption key has an invalid format")
    return values[0], decoded


def _inspected_service_environment(inspected: list[dict], service: str) -> dict[str, str]:
    matches = [
        row for row in inspected
        if (row.get("Config", {}).get("Labels") or {}).get(
            "com.docker.compose.service",
        ) == service
    ]
    if len(matches) != 1:
        raise MigrationBlocked(f"historical {service} configuration is missing or ambiguous")
    values = {}
    for entry in matches[0].get("Config", {}).get("Env") or []:
        if not isinstance(entry, str) or "=" not in entry:
            continue
        key, value = entry.split("=", 1)
        if key in values:
            raise MigrationBlocked(f"historical {service} configuration is ambiguous")
        values[key] = value
    return values


def _required_secret_value(environment: dict[str, str], key: str) -> bytes:
    value = environment.get(key)
    if not value or "\x00" in value or "\n" in value or "\r" in value:
        raise MigrationBlocked(
            f"historical configuration mapping for {key} is missing or invalid",
        )
    return value.encode("utf-8")


# Canonical secret-file representation (bootstrap.sh producer, compose.sh and
# deploy.py consumers): the value followed by exactly one LF.
def _canonical_secret_file_bytes(value: bytes) -> bytes:
    if not value or b"\x00" in value or b"\n" in value or b"\r" in value:
        raise MigrationBlocked("secret value is not representable in the secret-file contract")
    return value + b"\n"


def _replace_installation_secret(root: Path, name: str, value: bytes) -> None:
    directory = root / "secrets"
    destination = directory / name
    if (directory.is_symlink() or not directory.is_dir()
            or destination.is_symlink() or not destination.is_file()):
        raise MigrationBlocked(f"target secret {name} is missing or unsafe")
    info = destination.stat(follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
        raise MigrationBlocked(f"target secret {name} permissions are unsafe")
    temporary = directory / f".{name}.{uuid.uuid4().hex}.tmp"
    try:
        fd = os.open(
            temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0), 0o600,
        )
        with os.fdopen(fd, "wb") as stream:
            stream.write(_canonical_secret_file_bytes(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        directory_fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except OSError as error:
        temporary.unlink(missing_ok=True)
        raise MigrationBlocked(f"target secret {name} could not be reconciled safely") from error


def _read_installation_secret(root: Path, name: str) -> str:
    directory = root / "secrets"
    path = directory / name
    if directory.is_symlink() or path.is_symlink() or not path.is_file():
        raise MigrationBlocked(f"target secret {name} is missing or unsafe")
    info = path.stat(follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077
            or info.st_size > 4096):
        raise MigrationBlocked(f"target secret {name} permissions or size are unsafe")
    try:
        # Raw bytes, not read_text(): universal newlines would rewrite CRLF and
        # hide a carriage return that compose.sh and deploy.py reject.
        value = path.read_bytes().decode("ascii")
    except (OSError, UnicodeError) as error:
        raise MigrationBlocked(f"target secret {name} is unreadable") from error
    if value.endswith("\n"):
        value = value[:-1]  # exactly one terminating LF, as bootstrap.sh writes it
    if not value or "\x00" in value or "\n" in value or "\r" in value:
        raise MigrationBlocked(f"target secret {name} has an invalid format")
    return value


def _reconcile_installation_environment(root: Path, settings: dict[str, str]) -> list[str]:
    path = root / ".env"
    if path.is_symlink() or not path.is_file():
        raise MigrationBlocked("target installation environment is missing or unsafe")
    info = path.stat(follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
        raise MigrationBlocked("target installation environment permissions are unsafe")
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as error:
        raise MigrationBlocked("target installation environment is unreadable") from error
    positions = {}
    for index, line in enumerate(lines):
        if not line or line.lstrip().startswith("#") or "=" not in line:
            continue
        key = line.split("=", 1)[0]
        if key in positions:
            raise MigrationBlocked("target installation environment contains duplicate settings")
        positions[key] = index
    if not (set(settings) - set(positions)).issubset(TARGET_OPTIONAL_SETTING_DEFAULTS):
        raise MigrationBlocked("target installation environment lacks documented migration settings")
    for key, value in sorted(settings.items()):
        if "\x00" in value or "\n" in value or "\r" in value:
            raise MigrationBlocked("historical configuration mapping contains an invalid value")
        if key in positions:
            lines[positions[key]] = f"{key}={value}"
        else:
            lines.append(f"{key}={value}")
    temporary = path.with_name(f".env.{uuid.uuid4().hex}.tmp")
    try:
        fd = os.open(
            temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0), 0o600,
        )
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except OSError as error:
        temporary.unlink(missing_ok=True)
        raise MigrationBlocked("target installation environment could not be reconciled safely") from error
    return sorted(settings)


def compose_entry_name(root: Path) -> str:
    """Official entry point, or the candidate wrapper for a marked disposable target."""
    marked = root / LOCAL_CANDIDATE_MARKER
    return "compose-candidate.sh" if (marked.exists() or marked.is_symlink()) else "compose.sh"


def _bounded_redacted_output(output: bytes | None, root: Path, environment: dict,
                             limit: int = 1500) -> str:
    """Last bounded lines of a child's output, with every local secret value removed."""
    secrets_seen = set()
    for key, value in environment.items():
        if re.search(r"PASSWORD|SECRET|KEY|TOKEN", key) and len(value) >= 8:
            secrets_seen.add(value)
    secret_directory = root / "secrets"
    if secret_directory.is_dir() and not secret_directory.is_symlink():
        for entry in secret_directory.iterdir():
            if entry.is_file() and not entry.is_symlink():
                content = entry.read_text(encoding="utf-8", errors="replace").strip()
                if len(content) >= 8:
                    secrets_seen.add(content)
    text = (output or b"").decode("utf-8", errors="replace")
    for value in sorted(secrets_seen, key=len, reverse=True):
        text = text.replace(value, "<redacted>")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return " | ".join(lines)[-limit:] or "no diagnostic output"


def _target_postgres_containers(installation_id: str) -> tuple[list[str], set[str]]:
    try:
        listed = subprocess.run(
            ["docker", "container", "ls", "--quiet", "--filter",
             f"label=com.docker.compose.project={installation_id}"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        if listed.returncode:
            raise MigrationBlocked("target service isolation cannot be verified")
        ids = listed.stdout.decode("ascii", "strict").split()
        if not ids:
            return [], set()
        inspected = subprocess.run(
            ["docker", "container", "inspect", *ids],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        if inspected.returncode:
            raise MigrationBlocked("target service isolation cannot be verified")
        rows = json.loads(inspected.stdout)
    except (OSError, UnicodeError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("target service isolation cannot be verified") from error
    if not isinstance(rows, list) or any(row.get("State", {}).get("Running") is not True for row in rows):
        raise MigrationBlocked("target contains stopped or ambiguous service containers")
    services = {
        (row.get("Config", {}).get("Labels") or {}).get("com.docker.compose.service")
        for row in rows
    }
    return ids, services


def _read_staged_postgres_auth(output_root: Path) -> tuple[str, str]:
    path = output_root / ".postgres-auth.json"
    if (path.is_symlink() or not path.is_file()
            or output_root.resolve(strict=True).parent != Path("/dev/shm")):
        raise MigrationBlocked("private source PostgreSQL credentials are unavailable")
    info = path.stat(follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600):
        raise MigrationBlocked("private source PostgreSQL credentials are unsafe")
    try:
        value = _read_json(path)
    except MigrationBlocked as error:
        raise MigrationBlocked("private source PostgreSQL credentials are unreadable") from error
    if set(value) != {"username", "password"}:
        raise MigrationBlocked("private source PostgreSQL credentials have an unsupported shape")
    username, password = value["username"], value["password"]
    if (not isinstance(username, str)
            or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]{0,62}", username)
            or not isinstance(password, str)
            or not password or any(char in password for char in "\x00\n\r")):
        raise MigrationBlocked("private source PostgreSQL credentials are invalid")
    return username, password


def _password_psql_script(username: str, database: str = "postgres") -> str:
    """Bash body for psql over a non-loopback address.

    The release image authenticates loopback connections with trust, so a
    loopback check proves nothing about the password. A non-loopback address
    is scram-sha-256. The password is read from stdin and the connection fails
    closed (exit 3) when no non-loopback address exists.
    """
    return (
        'IFS= read -r PGPASSWORD; export PGPASSWORD; '
        'address=$(hostname -i | tr " " "\\n" | grep -v "^127[.]" | grep -v ":" | head -n 1); '
        '[ -n "$address" ] || exit 3; '
        f'exec psql -X -h "$address" -U {shlex.quote(username)} -d {shlex.quote(database)} '
        '-v ON_ERROR_STOP=1 -Atq'
    )


def rotate_restored_database_role(root: Path, postgres_container: str,
                                  superuser: str, superuser_password: str) -> None:
    """Replace the restored application role's historical password.

    The target's generated devlog-db secret becomes the role password. The
    superuser authenticates with the staged source credential over stdin, so
    no password appears in a command line. The rotated value is then verified
    by logging in with it.
    """
    new_password = _read_installation_secret(root, "devlog-db")
    if not re.fullmatch(r"[0-9a-f]{64}", new_password):
        raise MigrationBlocked("target application database secret does not match the release secret contract")
    new_password_bytes = new_password.encode("ascii")
    psql = [
        "docker", "exec", "-i", postgres_container, "bash", "-ec",
        _password_psql_script(superuser),
    ]
    statement = f"ALTER ROLE devlog WITH PASSWORD '{new_password}';\n".encode("ascii")
    try:
        rotated = subprocess.run(
            psql, input=superuser_password.encode("utf-8") + b"\n" + statement,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=False,
        )
    except (OSError, UnicodeError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("restored application database credential rotation could not run") from error
    if rotated.returncode:
        raise MigrationBlocked("restored application database credential rotation failed")
    verify = [
        "docker", "exec", "-i", postgres_container, "bash", "-ec",
        _password_psql_script("devlog"),
    ]
    try:
        checked = subprocess.run(
            verify, input=new_password_bytes + b"\nSELECT 1;\n",
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("rotated application database credential could not be verified") from error
    if checked.returncode or checked.stdout.strip() != b"1":
        raise MigrationBlocked("rotated application database credential does not authenticate")


COLLATION_VERIFIED = "VERIFIED_COMPATIBLE"
COLLATION_KNOWN_MISMATCH = "KNOWN_MISMATCH_NO_DEPENDENT_OBJECTS"
COLLATION_VERIFICATION_REQUIRED = "VERIFICATION_REQUIRED_POST_RESTORE"
COLLATION_MATERIAL = "MATERIAL_INCOMPATIBILITY"
COLLATION_UNKNOWN = "UNKNOWN_INSUFFICIENT_EVIDENCE"
# Preventive preflight states that do not block. VERIFICATION_REQUIRED never
# counts as verified: the restored btree indexes must pass the post-restore
# integrity check before any role or database is created.
COLLATION_PREFLIGHT_PASSING = frozenset(
    {COLLATION_VERIFIED, COLLATION_KNOWN_MISMATCH, COLLATION_VERIFICATION_REQUIRED})
# en_US.utf8 is the migration path's locale. C and POSIX have no versioned
# collation, so their dependents cannot drift with the OS library.
SUPPORTED_DATABASE_COLLATIONS = frozenset({"en_US.utf8", "C", "POSIX"})
_COLLATION_SYSTEM_SCHEMAS = "('pg_catalog', 'information_schema', 'pg_toast')"
_UNVERIFIABLE_KINDS = frozenset({"unverifiable-index", "partition-key"})
_DEPENDENT_KINDS = frozenset({
    "btree-index-key", "btree-expression", "unverifiable-index", "partition-key"})

COLLATION_INVENTORY_SQL = (
    "SELECT datname, datistemplate, datcollate, coalesce(datcollversion, ''), "
    "coalesce(pg_database_collation_actual_version(oid), '') "
    "FROM pg_database WHERE datallowconn ORDER BY datname;"
)
# Objects whose stored order or partition placement depends on a collation.
# Btree objects can be verified by amcheck against the target OS after the
# restore. Other index access methods and partition keys cannot, so they block.
# Hash indexes never order by collation and are excluded. Expression indexes
# are counted without collation analysis, which is conservative.
COLLATION_DEPENDENTS_SQL = f"""
SELECT 'btree-index-key', n.nspname || '.' || c.relname, coll.collname
FROM pg_index i
JOIN pg_class c ON c.oid = i.indexrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_am am ON am.oid = c.relam AND am.amname = 'btree'
JOIN pg_attribute a ON a.attrelid = i.indexrelid AND a.attnum > 0 AND a.attnum <= i.indnkeyatts
JOIN pg_collation coll ON coll.oid = a.attcollation AND coll.collname NOT IN ('C', 'POSIX')
WHERE n.nspname NOT IN {_COLLATION_SYSTEM_SCHEMAS}
UNION ALL
SELECT 'btree-expression', n.nspname || '.' || c.relname, 'btree'
FROM pg_index i
JOIN pg_class c ON c.oid = i.indexrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_am am ON am.oid = c.relam AND am.amname = 'btree'
WHERE n.nspname NOT IN {_COLLATION_SYSTEM_SCHEMAS} AND i.indexprs IS NOT NULL
UNION ALL
SELECT 'unverifiable-index', n.nspname || '.' || c.relname, am.amname
FROM pg_index i
JOIN pg_class c ON c.oid = i.indexrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_am am ON am.oid = c.relam AND am.amname NOT IN ('btree', 'hash')
JOIN pg_attribute a ON a.attrelid = i.indexrelid AND a.attnum > 0 AND a.attnum <= i.indnkeyatts
JOIN pg_collation coll ON coll.oid = a.attcollation AND coll.collname NOT IN ('C', 'POSIX')
WHERE n.nspname NOT IN {_COLLATION_SYSTEM_SCHEMAS}
UNION ALL
SELECT 'unverifiable-index', n.nspname || '.' || c.relname, am.amname
FROM pg_index i
JOIN pg_class c ON c.oid = i.indexrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_am am ON am.oid = c.relam AND am.amname NOT IN ('btree', 'hash')
WHERE n.nspname NOT IN {_COLLATION_SYSTEM_SCHEMAS} AND i.indexprs IS NOT NULL
UNION ALL
SELECT 'partition-key', n.nspname || '.' || c.relname, coll.collname
FROM pg_partitioned_table p
JOIN pg_class c ON c.oid = p.partrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
CROSS JOIN LATERAL unnest(p.partcollation::oid[]) AS pc(oid)
JOIN pg_collation coll ON coll.oid = pc.oid AND coll.collname NOT IN ('C', 'POSIX')
WHERE n.nspname NOT IN {_COLLATION_SYSTEM_SCHEMAS}
ORDER BY 1, 2, 3;
"""

# Run inside a transaction that the caller rolls back. CREATE EXTENSION is
# transactional, so the extension and every temporary table disappear with the
# rollback, and the restored data is only read.
AMCHECK_TRANSACTION_SQL = """
CREATE EXTENSION IF NOT EXISTS amcheck;
CREATE TEMP TABLE amcheck_result (name text, error text);
DO $$
DECLARE r record;
BEGIN
  FOR r IN
    SELECT n.nspname || '.' || c.relname AS name
    FROM pg_index i
    JOIN pg_class c ON c.oid = i.indexrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    JOIN pg_am am ON am.oid = c.relam AND am.amname = 'btree'
    WHERE n.nspname NOT IN ('pg_catalog', 'information_schema', 'pg_toast')
      AND n.nspname NOT LIKE 'pg_temp%' AND n.nspname NOT LIKE 'pg_toast_temp%'
    ORDER BY 1
  LOOP
    BEGIN
      PERFORM bt_index_check(r.name::regclass, true);
      INSERT INTO amcheck_result VALUES (r.name, NULL);
    EXCEPTION WHEN OTHERS THEN
      INSERT INTO amcheck_result VALUES (r.name, SQLERRM);
    END;
  END LOOP;
END $$;
SELECT name, coalesce(error, '') FROM amcheck_result ORDER BY 1;
"""


def parse_collation_inventory(lines: list[str]) -> list[dict]:
    """Rows from COLLATION_INVENTORY_SQL; any malformed row is a blocker."""
    rows = []
    for line in lines:
        fields = line.split("|")
        if (len(fields) != 5 or fields[1] not in ("t", "f")
                or not _INVENTORY_IDENTIFIER.fullmatch(fields[0])):
            raise MigrationBlocked("target PostgreSQL collation inventory is malformed")
        rows.append({
            "name": fields[0], "template": fields[1] == "t", "collate": fields[2],
            "recorded": fields[3], "actual": fields[4],
        })
    return rows


def parse_collation_dependents(lines: list[str]) -> list[tuple[str, str, str]]:
    objects = []
    for line in lines:
        fields = line.split("|")
        if len(fields) != 3 or fields[0] not in _DEPENDENT_KINDS:
            raise MigrationBlocked("collation dependent-object inventory is malformed")
        objects.append((fields[0], fields[1], fields[2]))
    return sorted(objects)


def collect_collation_inventory(run_sql) -> tuple[list[dict], dict]:
    """Shared collector for the preflight and the post-restore check.

    ``run_sql(database, sql)`` returns output lines or raises MigrationBlocked.
    A database whose dependent objects cannot be read maps to None, which
    classifies as unknown. A failed cluster-level inventory is a blocker.
    """
    rows = parse_collation_inventory(run_sql("postgres", COLLATION_INVENTORY_SQL))
    dependents: dict[str, list | None] = {}
    for row in rows:
        try:
            dependents[row["name"]] = parse_collation_dependents(
                run_sql(row["name"], COLLATION_DEPENDENTS_SQL))
        except MigrationBlocked:
            dependents[row["name"]] = None
    return rows, dependents


def _collation_database_state(row: dict, objects) -> str:
    if objects is None or row["collate"] not in SUPPORTED_DATABASE_COLLATIONS:
        return COLLATION_UNKNOWN
    kinds = {kind for kind, _, _ in objects}
    stale = bool(row["recorded"] and row["actual"] and row["recorded"] != row["actual"])
    if kinds & _UNVERIFIABLE_KINDS:
        # Ordering that amcheck cannot check. A stale record makes it a known
        # material incompatibility; otherwise the evidence simply does not exist.
        return COLLATION_MATERIAL if stale else COLLATION_UNKNOWN
    if kinds:
        # Btree-only dependents: amcheck compares stored order with the target
        # OS collation after the restore, whatever the recorded version says.
        return COLLATION_VERIFICATION_REQUIRED
    if not row["recorded"] or row["recorded"] == row["actual"]:
        return COLLATION_VERIFIED
    if not row["actual"]:
        return COLLATION_UNKNOWN  # no OS version to compare the record with
    return COLLATION_KNOWN_MISMATCH


def classify_collation_compatibility(rows: list[dict], dependents: dict) -> dict:
    """Preventive classification shared by the preflight and the post-restore check."""
    states = {row["name"]: _collation_database_state(row, dependents.get(row["name"]))
              for row in rows}
    blocking = sorted(name for name, state in states.items()
                      if state not in COLLATION_PREFLIGHT_PASSING)
    return {
        "result": "COLLATION_BLOCKED" if blocking else "COLLATION_RECONCILED",
        "databases": {
            row["name"]: {
                "state": states[row["name"]],
                "recordedVersion": row["recorded"],
                "osVersion": row["actual"],
                "dependentObjects": (None if dependents.get(row["name"]) is None
                                     else len(dependents[row["name"]])),
            }
            for row in rows
        },
        "blocking": blocking,
        "postRestoreVerification": sorted(
            name for name, state in states.items()
            if state == COLLATION_VERIFICATION_REQUIRED),
        "requiredIndexes": {
            name: sorted(obj for kind, obj, _ in dependents[name]
                         if kind in ("btree-index-key", "btree-expression"))
            for name, state in states.items()
            if state == COLLATION_VERIFICATION_REQUIRED
        },
    }


def assess_collation_compatibility(run_sql) -> dict:
    rows, dependents = collect_collation_inventory(run_sql)
    return classify_collation_compatibility(rows, dependents)


def parse_amcheck_results(lines: list[str]) -> list[tuple[str, str]]:
    results = []
    for line in lines:
        fields = line.split("|", 1)
        if len(fields) != 2:
            raise MigrationBlocked("restored btree index verification output is malformed")
        results.append((fields[0], fields[1]))
    return results


def verify_restored_btree_indexes(run_in_transaction, database: str, required: set[str]) -> None:
    """Post-restore integrity: amcheck every btree index of the database, then roll back.

    The run must cover every btree index that the classifier relied on, and no
    index may report an error. Any gap is a blocker, never a pass.
    """
    results = parse_amcheck_results(run_in_transaction(database, AMCHECK_TRANSACTION_SQL))
    checked = {name for name, _ in results}
    failed = sorted(name for name, error in results if error)
    missing = sorted(required - checked)
    if failed:
        raise MigrationBlocked(
            f"restored btree index verification failed in {database}: "
            + ", ".join(failed[:5]) + (" ..." if len(failed) > 5 else ""))
    if missing:
        raise MigrationBlocked(
            f"restored btree index verification did not cover {database}: "
            + ", ".join(missing[:5]) + (" ..." if len(missing) > 5 else ""))


def _provision_target_keycloak_database(root: Path, postgres_container: str,
                                        source_username: str,
                                        source_password: str) -> None:
    bootstrap_password = _read_installation_secret(root, "postgres-bootstrap")
    keycloak_password = _read_installation_secret(root, "keycloak-db")
    if (not re.fullmatch(r"[0-9a-f]{64}", bootstrap_password)
            or not re.fullmatch(r"[0-9a-f]{64}", keycloak_password)):
        raise MigrationBlocked("target database credentials do not match the release secret contract")
    def execute_sql(statement: bytes, *, capture: bool = False, database: str = "postgres"):
        psql = [
            "docker", "exec", "-i", postgres_container, "bash", "-ec",
            _password_psql_script(source_username, database),
        ]
        try:
            return subprocess.run(
                psql, input=source_password.encode("utf-8") + b"\n" + statement,
                stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                stderr=subprocess.PIPE, timeout=30, check=False,
            )
        except (OSError, UnicodeError, subprocess.TimeoutExpired) as error:
            raise MigrationBlocked("target PostgreSQL provisioning command could not run") from error

    try:
        superuser = execute_sql(
            b"SELECT rolsuper::text FROM pg_roles WHERE rolname=current_user;\n",
            capture=True,
        )
        existing = execute_sql(
            b"SELECT 1 FROM pg_database WHERE datname='keycloak';\n",
            capture=True,
        )
    except MigrationBlocked:
        raise
    if superuser.returncode or superuser.stdout.strip() != b"true":
        diagnostic = _bounded_redacted_output(
            superuser.stderr or superuser.stdout, root, {"POSTGRES_PASSWORD": source_password})
        raise MigrationBlocked(
            "historical PostgreSQL account is not an authenticated superuser "
            f"(psql exit {superuser.returncode}): {diagnostic}")
    if existing.returncode:
        raise MigrationBlocked(
            "historical PostgreSQL superuser credentials cannot authenticate",
        )
    if existing.stdout.strip() == b"1":
        raise MigrationBlocked(
            "target PostgreSQL already contains a Keycloak database; preservation review is required",
        )
    def run_inventory(database: str, sql: str) -> list[str]:
        result = execute_sql(
            ("BEGIN TRANSACTION READ ONLY;\n" + sql + "\nCOMMIT;\n").encode("ascii"),
            capture=True, database=database,
        )
        if result.returncode:
            raise MigrationBlocked("target PostgreSQL collation inventory failed")
        try:
            return [line for line in result.stdout.decode("utf-8").splitlines() if line]
        except UnicodeError as error:
            raise MigrationBlocked("target PostgreSQL collation inventory is malformed") from error

    def run_in_rolled_back_transaction(database: str, sql: str) -> list[str]:
        result = execute_sql(
            ("BEGIN;\n" + sql + "\nROLLBACK;\n").encode("ascii"),
            capture=True, database=database,
        )
        if result.returncode:
            raise MigrationBlocked("target PostgreSQL integrity verification failed")
        try:
            return [line for line in result.stdout.decode("utf-8").splitlines() if line]
        except UnicodeError as error:
            raise MigrationBlocked("target PostgreSQL integrity output is malformed") from error

    # Post-restore protection, run on the restored data before any role or
    # database is created: the preventive classification first, then amcheck of
    # every btree index the classifier relied on. The check is read-only and its
    # transaction is rolled back, so the restored catalog keeps no trace of it.
    assessment = assess_collation_compatibility(run_inventory)
    if assessment["blocking"]:
        raise MigrationBlocked(
            "restored PostgreSQL collation state is not compatible (blocking databases: "
            + ", ".join(assessment["blocking"]) + ")")
    for name in assessment["postRestoreVerification"]:
        verify_restored_btree_indexes(
            run_in_rolled_back_transaction, name, set(assessment["requiredIndexes"][name]))
    sql = (
        "DO $$ BEGIN "
        "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='keycloak') THEN "
        f"ALTER ROLE keycloak WITH LOGIN PASSWORD '{keycloak_password}'; "
        "ELSE "
        f"CREATE ROLE keycloak LOGIN PASSWORD '{keycloak_password}'; "
        "END IF; END $$;\n"
    ).encode("ascii")
    bootstrap_sql = (
        "DO $$ BEGIN "
        "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='devlog_bootstrap') THEN "
        f"ALTER ROLE devlog_bootstrap WITH SUPERUSER LOGIN PASSWORD '{bootstrap_password}'; "
        "ELSE "
        f"CREATE ROLE devlog_bootstrap WITH SUPERUSER LOGIN PASSWORD '{bootstrap_password}'; "
        "END IF; END $$;\n"
    ).encode("ascii")
    role = execute_sql(bootstrap_sql)
    if role.returncode:
        raise MigrationBlocked("target bootstrap role provisioning failed")
    keycloak_role = execute_sql(sql)
    if keycloak_role.returncode:
        raise MigrationBlocked("target Keycloak database role provisioning failed")
    # template1 can carry a collation version recorded by the historical cluster
    # that differs from the target OS; PostgreSQL then refuses to copy it.
    # template0 is the clean template and carries no user objects.
    database = execute_sql(b"CREATE DATABASE keycloak OWNER keycloak TEMPLATE template0;\n")
    if database.returncode:
        raise MigrationBlocked("target Keycloak database provisioning failed")
    verify = execute_sql(
        b"SELECT count(*) FROM pg_database WHERE datname='keycloak' "
        b"AND pg_get_userbyid(datdba)='keycloak';\n", capture=True,
    )
    if verify.returncode or verify.stdout.strip() != b"1":
        raise MigrationBlocked("target Keycloak database ownership verification failed")


def reconcile_historical_secrets(root: Path, inspected: list[dict]) -> dict:
    """Apply only the documented exact-value mappings needed by restored stores."""
    ai = _inspected_service_environment(inspected, "ai-engine")
    core = _inspected_service_environment(inspected, "backend")
    credential_key = _required_secret_value(
        ai, "DEVLOG_CREDENTIAL_ENCRYPTION_KEY",
    )
    ai_auth = _required_secret_value(ai, "DEVLOG_SERVICE_AUTH_SECRET")
    core_auth = _required_secret_value(core, "DEVLOG_SERVICE_AUTH_SECRET")
    if ai_auth != core_auth:
        raise MigrationBlocked(
            "historical Core and AI Engine service credentials do not match",
        )
    _required_secret_value(core, "DB_PASSWORD")  # presence only; rotated, never installed
    if core.get("DB_USERNAME") != "devlog":
        raise MigrationBlocked(
            "historical database username differs from the supported target role",
        )
    issuer = core.get("KEYCLOAK_ISSUER_URI", "")
    issuer_match = re.fullmatch(
        r"(https?)://([A-Za-z0-9.-]+(?::[0-9]{1,5})?)(/realms/[A-Za-z0-9._~-]+)",
        issuer,
    )
    if issuer_match is None:
        raise MigrationBlocked(
            "historical Keycloak issuer cannot be mapped to the standalone configuration",
        )
    if not re.fullmatch(rb"[0-9a-f]{64}", ai_auth):
        raise MigrationBlocked(
            "historical service or database credential does not match the target secret contract",
        )
    try:
        key_text = credential_key.decode("ascii")
    except UnicodeDecodeError as error:
        raise MigrationBlocked(
            "historical credential key cannot be converted losslessly to the target contract",
        ) from error
    canonical_key = canonical_credential_key(key_text)
    if canonical_key is None:
        raise MigrationBlocked(
            "historical credential key cannot be converted losslessly to the target contract",
        )
    if base64.urlsafe_b64decode(key_text.encode("ascii")) != base64.b64decode(canonical_key):
        raise MigrationBlocked(
            "historical credential key changed during canonical conversion",
        )
    mappings = {
        "devlog-credential-encryption": canonical_key,
        "devlog-service-auth": core_auth,
        # The restored role keeps its historical password only until
        # rotate_restored_database_role replaces it with this generated value.
        "devlog-db": secrets.token_hex(32).encode("ascii"),
    }
    settings = {
        "KEYCLOAK_ISSUER_URI": issuer,
        "KEYCLOAK_ISSUER_ORIGIN": f"{issuer_match.group(1)}://{issuer_match.group(2)}",
    }
    optional_secrets = {}
    for service, environment in (("backend", core), ("ai-engine", ai)):
        for key, rule in HISTORICAL_CONFIGURATION_POLICY[service].items():
            if key not in environment or key == "KEYCLOAK_ISSUER_URI":
                continue
            value = environment[key]
            kind, _, target = rule.partition(":")
            if kind == "optional-secret":
                if value and not representable_optional_secret(value):
                    raise MigrationBlocked(
                        f"historical configuration mapping for {key} is not representable",
                    )
                optional_secrets[target] = value.encode("ascii")
            elif kind == "setting":
                if not representable_setting(value):
                    raise MigrationBlocked(
                        f"historical configuration mapping for {key} is not representable",
                    )
                if value == "" and TARGET_OPTIONAL_SETTING_DEFAULTS.get(target):
                    # Preflight required a human disposition accepting the
                    # target default for this empty source value.
                    continue
                if settings.get(target, value) != value:
                    raise MigrationBlocked(
                        f"historical configuration mapping for {key} is ambiguous",
                    )
                settings[target] = value
    for name in TARGET_OPTIONAL_SECRETS.values():
        _verify_optional_installation_secret(root, name, optional_secrets.get(name, b""))
    for name, value in mappings.items():
        _replace_installation_secret(root, name, value)
    for name, value in sorted(optional_secrets.items()):
        if value:
            _install_optional_installation_secret(root, name, value)
    mapped_settings = _reconcile_installation_environment(root, settings)
    return {
        "reconciledSecretNames": sorted(mappings),
        "reconciledOptionalSecretNames": sorted(
            name for name, value in optional_secrets.items() if value
        ),
        "reconciledSettingNames": mapped_settings,
        "secretValuesReported": False,
    }


def _verify_optional_installation_secret(root: Path, name: str, value: bytes) -> None:
    """A fresh target has no provider credential; only an exact retry may match."""
    path = root / "secrets" / name
    if not path.exists() and not path.is_symlink():
        return
    if not value or _read_installation_secret(root, name).encode("ascii") != value:
        raise MigrationBlocked(f"target optional secret {name} already exists")


def _install_optional_installation_secret(root: Path, name: str, value: bytes) -> None:
    directory = root / "secrets"
    destination = directory / name
    if destination.exists() or destination.is_symlink():
        return  # exact-retry match proven by _verify_optional_installation_secret
    if directory.is_symlink() or not directory.is_dir():
        raise MigrationBlocked("target secret directory is missing or unsafe")
    temporary = directory / f".{name}.{uuid.uuid4().hex}.tmp"
    try:
        fd = os.open(
            temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0), 0o600,
        )
        with os.fdopen(fd, "wb") as stream:
            stream.write(_canonical_secret_file_bytes(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
        temporary.unlink()
        directory_fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except OSError as error:
        temporary.unlink(missing_ok=True)
        raise MigrationBlocked(f"target optional secret {name} could not be written safely") from error


@contextmanager
def _locked_secret_file(value: bytes):
    if not Path("/dev/shm").is_dir():
        raise MigrationBlocked("memory-backed secret staging is unavailable")
    directory = Path(tempfile.mkdtemp(prefix="devlog-historical-key-", dir="/dev/shm"))
    directory.chmod(0o700)
    target = directory / "credential-key"
    key_map = None
    address = None
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                     | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        with target.open("r+b") as stream:
            key_map = mmap.mmap(stream.fileno(), 0)
        address = ctypes.addressof(ctypes.c_char.from_buffer(key_map))
        if ctypes.CDLL(None, use_errno=True).mlock(
                ctypes.c_void_p(address), ctypes.c_size_t(len(key_map))) != 0:
            raise MigrationBlocked("could not lock the historical credential key in memory")
        yield target
    finally:
        if key_map is not None:
            if address is not None:
                ctypes.CDLL(None, use_errno=True).munlock(
                    ctypes.c_void_p(address), ctypes.c_size_t(len(key_map)))
                key_map[:] = b"\0" * len(key_map)
            key_map.close()
        try:
            target.unlink(missing_ok=True)
            directory.rmdir()
        except OSError as error:
            raise MigrationBlocked("temporary historical credential-key cleanup failed") from error


def _historical_payload_plan(descriptor: dict, inspected: list[dict],
                             helper_image: str,
                             credential_key_text: bytes) -> tuple[list[dict], dict[str, list[str]]]:
    recovery = _recovery_module()
    live = descriptor_from_inspect(inspected, project=descriptor["project"], retained=descriptor)
    if live["sourceFingerprint"] != descriptor["sourceFingerprint"]:
        raise MigrationBlocked("historical source identity changed since inventory")
    files = _source_paths(live)
    commands: dict[str, list[str]] = {}
    items = []
    path_map = {}
    for index, path in enumerate(files):
        size, digest = _hash_file(path)
        member = f"source/files/{index:06d}-{path.name}"
        path_map[member] = str(path)
        items.append({
            "path": member, "size": size, "sha256": digest,
            "kind": "file", "mode": stat.S_IMODE(path.stat().st_mode),
        })

    inspected_bytes = (json.dumps(inspected, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if len(inspected_bytes) > 32 * 1024**2:
        raise MigrationBlocked("historical container configuration inventory exceeds its size limit")
    inspected_member = "source/container-inspect.json"
    path_map[inspected_member] = None
    items.append({
        "path": inspected_member, "size": len(inspected_bytes),
        "sha256": hashlib.sha256(inspected_bytes).hexdigest(),
        "kind": "inline", "mode": 0o600, "contents": inspected_bytes,
    })
    descriptor_bytes = (json.dumps(descriptor, sort_keys=True, separators=(",", ":")) + "\n").encode()
    descriptor_member = "source/descriptor.json"
    path_map[descriptor_member] = None
    items.append({
        "path": descriptor_member, "size": len(descriptor_bytes),
        "sha256": hashlib.sha256(descriptor_bytes).hexdigest(),
        "kind": "inline", "mode": 0o600, "contents": descriptor_bytes,
    })
    key_member = "source/secrets/devlog-credential-encryption"
    items.append({
        "path": key_member, "size": len(credential_key_text),
        "sha256": hashlib.sha256(credential_key_text).hexdigest(),
        "kind": "inline", "mode": 0o600, "contents": credential_key_text,
    })
    path_map_bytes = (json.dumps(path_map, sort_keys=True, separators=(",", ":")) + "\n").encode()
    items.append({
        "path": "source/path-map.json", "size": len(path_map_bytes),
        "sha256": hashlib.sha256(path_map_bytes).hexdigest(),
        "kind": "inline", "mode": 0o600, "contents": path_map_bytes,
    })

    for service, destination in sorted(PERSISTENT_TARGETS.items()):
        matches = [
            mount for mount in descriptor["components"][service]["mounts"]
            if mount["destination"] == destination
        ]
        if len(matches) != 1 or matches[0]["type"] != "volume":
            raise MigrationBlocked("historical authoritative volume is missing or ambiguous")
        volume = matches[0]["name"]
        argv = recovery.volume_command(volume, helper_image)
        member = f"source/volumes/{service}.tar"
        size, digest = _snapshot_command(argv, "docker-volume-tar")
        commands[member] = argv
        items.append({
            "path": member, "size": size, "sha256": digest,
            "kind": "docker-volume-tar", "mode": 0o600,
        })

    keycloak_id = descriptor["components"]["keycloak"]["containerId"]
    keycloak_argv = ["docker", "container", "cp", f"{keycloak_id}:{KEYCLOAK_DATA}", "-"]
    size, digest = _snapshot_command(keycloak_argv, "keycloak-data-tar")
    keycloak_member = "source/keycloak-data.tar"
    commands[keycloak_member] = keycloak_argv
    items.append({
        "path": keycloak_member, "size": size, "sha256": digest,
        "kind": "keycloak-data-tar", "mode": 0o600,
    })
    # Do not place inline contents in the authenticated manifest.
    manifest_items = [
        {key: value for key, value in item.items() if key != "contents"}
        for item in items
    ]
    return manifest_items, {
        "commands": commands,
        "paths": path_map,
        "inline": {
            inspected_member: inspected_bytes,
            descriptor_member: descriptor_bytes,
            key_member: credential_key_text,
            "source/path-map.json": path_map_bytes,
        },
        "filePaths": {
            item["path"]: Path(path_map[item["path"]])
            for item in items if item["kind"] == "file"
        },
    }


def read_and_verify_historical_tar(stream) -> dict:
    recovery = _recovery_module()
    observed = []
    manifest = None
    descriptor = None
    path_map = None
    inspected = None
    key_material = None
    try:
        with tarfile.open(fileobj=stream, mode="r|") as archive:
            for member in archive:
                if not recovery.safe_member(member.name) or not member.isfile():
                    raise MigrationBlocked("historical backup contains an unsafe archive member")
                payload = archive.extractfile(member)
                if payload is None:
                    raise MigrationBlocked("historical backup member is unreadable")
                reader = recovery.HashingReader(payload)
                if member.name == "manifest.json":
                    raw = reader.read(4 * 1024 * 1024 + 1)
                    if len(raw) > 4 * 1024 * 1024:
                        raise MigrationBlocked("historical backup manifest exceeds its limit")
                    manifest = json.loads(raw, object_pairs_hook=_unique_pairs)
                    if archive.next() is not None:
                        raise MigrationBlocked("historical manifest must be the final archive member")
                    break
                if member.name.startswith("source/volumes/") and member.name.endswith(".tar"):
                    recovery.validate_volume_stream(reader)
                elif member.name == "source/keycloak-data.tar":
                    summarize_keycloak_data_archive(reader)
                elif member.name in {"source/descriptor.json", "source/path-map.json"}:
                    limit = MAX_DESCRIPTOR_BYTES if member.name.endswith("descriptor.json") else 16 * 1024**2
                    raw = reader.read(limit + 1)
                    if len(raw) > limit:
                        raise MigrationBlocked("historical backup source metadata exceeds its limit")
                    while reader.read(1024 * 1024):
                        pass
                    parsed = json.loads(raw, object_pairs_hook=_unique_pairs)
                    if member.name.endswith("descriptor.json"):
                        descriptor = validate_descriptor(parsed)
                    else:
                        path_map = parsed
                elif member.name == "source/container-inspect.json":
                    raw = reader.read(32 * 1024**2 + 1)
                    if len(raw) > 32 * 1024**2:
                        raise MigrationBlocked("historical container inventory exceeds its size limit")
                    while reader.read(1024 * 1024):
                        pass
                    inspected = json.loads(raw, object_pairs_hook=_unique_pairs)
                elif member.name == "source/secrets/devlog-credential-encryption":
                    key_material = reader.read(1024)
                    if len(key_material) > 1024:
                        raise MigrationBlocked("historical credential key exceeds its size limit")
                    while reader.read(1024 * 1024):
                        pass
                else:
                    while reader.read(1024 * 1024):
                        pass
                recovery.drain_member(reader)
                observed.append({
                    "path": member.name, "size": reader.size,
                    "sha256": reader.digest.hexdigest(), "mode": member.mode & 0o777,
                })
    except (tarfile.TarError, OSError, UnicodeError, json.JSONDecodeError) as error:
        raise MigrationBlocked("historical encrypted backup is incomplete or unreadable") from error
    if (not isinstance(manifest, dict)
            or set(manifest) != {
                "schemaVersion", "backupSetId", "createdAt", "sourceKind",
                "sourceProject", "sourceFingerprint", "sourceComponents",
                "helperImageId", "ageVersion", "recoveryRecipient",
                "consistency", "payloads",
            }
            or manifest["schemaVersion"] != HISTORICAL_BACKUP_VERSION
            or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",
                                str(manifest["backupSetId"]))
            or manifest["sourceKind"] != "historical-compose"
            or not _valid_source_project(manifest["sourceProject"])
            or not isinstance(manifest["createdAt"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", str(manifest["sourceFingerprint"]))
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", str(manifest["helperImageId"]))
            or not re.fullmatch(r"v\d+\.\d+\.\d+", str(manifest["ageVersion"]))
            or not re.fullmatch(r"age1[0-9a-z]{20,}", str(manifest["recoveryRecipient"]))
            or not isinstance(manifest["consistency"], dict)
            or manifest["consistency"].get("writersVerifiedStopped") is not True
            or manifest["consistency"].get("externalMountUsersVerifiedAbsent") is not True):
        raise MigrationBlocked("historical backup manifest identity or consistency is invalid")
    components = manifest.get("sourceComponents")
    if not isinstance(components, dict) or set(components) != REQUIRED_SERVICES:
        raise MigrationBlocked("historical backup source component inventory is invalid")
    for service, component in components.items():
        if (not isinstance(component, dict)
                or set(component) != {"containerId", "imageId", "imageReference"}
                or not re.fullmatch(r"[0-9a-f]{12,64}", str(component["containerId"]))
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", str(component["imageId"]))
                or not isinstance(component["imageReference"], str)
                or not component["imageReference"]):
            raise MigrationBlocked("historical backup source component identity is invalid")
    expected = []
    seen = set()
    if not isinstance(manifest.get("payloads"), list):
        raise MigrationBlocked("historical backup payload inventory is invalid")
    for item in manifest["payloads"]:
        if (not isinstance(item, dict)
                or set(item) != {"path", "size", "sha256", "kind", "mode"}
                or not recovery.safe_member(item["path"])
                or item["path"] in seen
                or type(item["size"]) is not int or item["size"] < 0
                or type(item["mode"]) is not int or item["mode"] < 0
                or not re.fullmatch(r"[0-9a-f]{64}", str(item["sha256"]))
                or item["kind"] not in {"file", "inline", "docker-volume-tar", "keycloak-data-tar"}):
            raise MigrationBlocked("historical backup payload inventory is invalid")
        seen.add(item["path"])
        expected.append({
            "path": item["path"], "size": item["size"],
            "sha256": item["sha256"], "mode": item["mode"],
        })
    if observed != expected:
        raise MigrationBlocked("historical backup payload inventory or digest does not match")
    required = {
        "source/descriptor.json", "source/container-inspect.json",
        "source/path-map.json", "source/secrets/devlog-credential-encryption",
        "source/keycloak-data.tar",
        *(f"source/volumes/{service}.tar" for service in PERSISTENT_TARGETS),
    }
    if not required.issubset(seen):
        raise MigrationBlocked("historical backup is missing required source data")
    expected_volumes = {
        f"source/volumes/{service}.tar" for service in PERSISTENT_TARGETS
    }
    if {name for name in seen if name.startswith("source/volumes/")} != expected_volumes:
        raise MigrationBlocked("historical backup contains an unknown or missing source volume")
    kinds = {item["path"]: item["kind"] for item in manifest["payloads"]}
    expected_inline = {
        "source/descriptor.json", "source/container-inspect.json",
        "source/path-map.json", "source/secrets/devlog-credential-encryption",
    }
    if (kinds["source/keycloak-data.tar"] != "keycloak-data-tar"
            or any(kinds[name] != "docker-volume-tar" for name in expected_volumes)
            or any(kinds[name] != "inline" for name in expected_inline)):
        raise MigrationBlocked("historical backup payload types do not match their source roles")
    if (descriptor is None or descriptor["sourceFingerprint"] != manifest["sourceFingerprint"]
            or path_map is None or not isinstance(path_map, dict)
            or not isinstance(inspected, list) or key_material is None):
        raise MigrationBlocked("historical backup source identity metadata is incomplete")
    key_text, _ = _credential_key_from_inspect(inspected)
    if key_material != key_text.encode("ascii"):
        raise MigrationBlocked("historical backup does not preserve the exact source credential key")
    inspected_components = {}
    for row in inspected:
        labels = row.get("Config", {}).get("Labels") or {}
        service = labels.get("com.docker.compose.service")
        if labels.get("com.docker.compose.project") != manifest["sourceProject"] or service not in REQUIRED_SERVICES:
            raise MigrationBlocked("historical backup container inventory contains an unknown service")
        if row.get("State", {}).get("Status") != "exited":
            raise MigrationBlocked("historical backup container inventory includes a running source")
        if service in inspected_components:
            raise MigrationBlocked("historical backup container inventory is ambiguous")
        inspected_components[service] = row
    if set(inspected_components) != REQUIRED_SERVICES:
        raise MigrationBlocked("historical backup container inventory is incomplete")
    file_members = {
        item["path"] for item in manifest["payloads"] if item["kind"] == "file"
    }
    expected_map = file_members | {
        "source/descriptor.json", "source/container-inspect.json",
    }
    if (set(path_map) != expected_map
            or any(not isinstance(path_map[key], str) for key in file_members)
            or any(path_map[key] is not None for key in (
                "source/descriptor.json", "source/container-inspect.json",
            ))):
        raise MigrationBlocked("historical backup source path map is inconsistent")
    for service in REQUIRED_SERVICES:
        if (components[service]["containerId"] != descriptor["components"][service]["containerId"]
                or components[service]["imageId"] != descriptor["components"][service]["imageId"]
                or components[service]["imageReference"]
                != descriptor["components"][service]["imageReference"]
                or inspected_components[service].get("Id", "").removeprefix("sha256:")
                != descriptor["components"][service]["containerId"]
                or inspected_components[service].get("Image")
                != descriptor["components"][service]["imageId"]):
            raise MigrationBlocked("historical backup source identity does not match its descriptor")
    return manifest


def verify_historical_file(path: Path, identity: Path) -> dict:
    recovery = _recovery_module()
    age = recovery.age_binary()
    keygen = recovery.age_keygen_binary(age)
    try:
        recipient = subprocess.check_output(
            [keygen, "-y", str(identity)], stderr=subprocess.DEVNULL, timeout=15,
        ).decode().strip()
    except (OSError, subprocess.CalledProcessError, UnicodeDecodeError,
            subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("could not identify the supplied historical recovery identity") from error
    try:
        process = subprocess.Popen(
            [age, "--decrypt", "--identity", str(identity), str(path)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        raise MigrationBlocked("persistent age could not start historical backup verification") from error
    assert process.stdout is not None
    try:
        manifest = read_and_verify_historical_tar(process.stdout)
        while process.stdout.read(1024 * 1024):
            raise MigrationBlocked("data follows the historical backup manifest")
        process.stdout.close()
        if process.wait():
            raise MigrationBlocked("historical backup authentication failed")
        if manifest["recoveryRecipient"] != recipient:
            raise MigrationBlocked("historical backup is bound to another recovery identity")
        return manifest
    except Exception:
        if process.poll() is None:
            process.kill()
            process.wait()
        raise
    finally:
        if not process.stdout.closed:
            process.stdout.close()


def backup_historical(args) -> dict:
    """Create one authenticated source-bound archive from a fully stopped source."""
    recovery = _recovery_module()
    age = recovery.age_binary()
    backup_set_id = getattr(args, "backup_set_id", None) or str(uuid.uuid4())
    if not _is_uuid(backup_set_id):
        raise MigrationBlocked("authorized backup-set identity is invalid")
    descriptor = read_descriptor(Path(args.descriptor))
    destination = Path(args.output).absolute()
    descriptor_path = Path(args.descriptor).resolve(strict=True)
    _check_backup_destination_location(destination, descriptor_path)
    _verify_image_identity(descriptor["components"]["postgres"]["imageId"],
                           "source PostgreSQL helper")
    helper_image = descriptor["components"]["postgres"]["imageId"]

    inspected = docker_inspect(project=descriptor["project"], docker=args.docker)
    observed = descriptor_from_inspect(inspected, project=descriptor["project"], retained=descriptor)
    verify_stopped(descriptor, observed)
    verify_no_external_mount_users(observed, running_container_inspect(docker=args.docker))
    _check_destination_outside_sources(destination, descriptor)
    key_text, _ = _credential_key_from_inspect(inspected)
    postgres_mounts = [
        mount for mount in descriptor["components"]["postgres"]["mounts"]
        if mount["destination"] == PERSISTENT_TARGETS["postgres"]
    ]
    if len(postgres_mounts) != 1 or postgres_mounts[0]["type"] != "volume":
        raise MigrationBlocked("historical PostgreSQL volume is missing or ambiguous")

    with _locked_secret_file(key_text.encode("ascii")) as key_stage:
        recovery.validate_postgres_volume(
            postgres_mounts[0]["name"], helper_image,
        )
        ai_image_id = descriptor["components"]["ai-engine"]["imageId"]
        _verify_image_identity(ai_image_id, "source AI Engine")
        recovery.validate_ai_volume(_ai_volume(descriptor)["name"], ai_image_id, key_stage)
    items, sources = _historical_payload_plan(
            descriptor, inspected, helper_image, key_text.encode("ascii"),
        )
    total_payload_bytes = sum(item["size"] for item in items)
    if total_payload_bytes > MAX_HISTORICAL_BACKUP_BYTES:
        raise MigrationBlocked("historical backup exceeds the bounded source capture size")
    required_space = int(total_payload_bytes * 1.05) + 16 * 1024 * 1024
    destination_stats = os.statvfs(destination.parent)
    available_space = destination_stats.f_bavail * destination_stats.f_frsize
    if available_space < required_space:
        raise MigrationBlocked("insufficient backup destination capacity before encryption")
    component_ids = {
        service: {
            "containerId": component["containerId"],
            "imageId": component["imageId"],
            "imageReference": component["imageReference"],
        }
        for service, component in descriptor["components"].items()
    }
    manifest = {
        "schemaVersion": HISTORICAL_BACKUP_VERSION,
        "backupSetId": backup_set_id,
        "createdAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "sourceKind": "historical-compose",
        "sourceProject": descriptor["project"],
        "sourceFingerprint": descriptor["sourceFingerprint"],
        "sourceComponents": component_ids,
        "helperImageId": helper_image,
        "ageVersion": subprocess.check_output(
            [age, "--version"], stderr=subprocess.DEVNULL, timeout=10,
        ).decode().strip(),
        "recoveryRecipient": "",
        "consistency": {
            "mode": "all-historical-services-stopped; source volumes read-only",
            "writersVerifiedStopped": True,
            "externalMountUsersVerifiedAbsent": True,
        },
        "payloads": items,
    }
    manifest_bytes = (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode()
    with recovery.secure_identity(Path(args.identity)) as (_, identity, recipient):
        if not recipient.startswith("age1"):
            raise MigrationBlocked("recovery identity did not produce a valid age recipient")
        manifest["recoveryRecipient"] = recipient
        manifest_bytes = (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode()
        partial = destination.parent / f".{destination.name}.{uuid.uuid4().hex}.partial"
        fd = os.open(partial, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            with os.fdopen(fd, "wb") as output:
                try:
                    encrypt = subprocess.Popen(
                        [age, "--encrypt", "--recipient", recipient],
                        stdin=subprocess.PIPE, stdout=output, stderr=subprocess.DEVNULL,
                    )
                except OSError as error:
                    raise MigrationBlocked("persistent age could not start historical backup encryption") from error
                try:
                    assert encrypt.stdin is not None
                    with tarfile.open(fileobj=encrypt.stdin, mode="w|") as archive:
                        for item in items:
                            info = tarfile.TarInfo(item["path"])
                            info.size = item["size"]
                            info.mode = item["mode"]
                            info.mtime = 0
                            if item["kind"] == "file":
                                path = sources["filePaths"][item["path"]]
                                before_size, before_digest = _hash_file(path)
                                if (before_size, before_digest) != (item["size"], item["sha256"]):
                                    raise MigrationBlocked("historical configuration changed before encryption")
                                with path.open("rb") as stream:
                                    archive.addfile(info, stream)
                            elif item["kind"] == "inline":
                                payload = sources["inline"][item["path"]]
                                archive.addfile(info, io.BytesIO(payload))
                            else:
                                _stream_command_to_tar(
                                    archive, info, sources["commands"][item["path"]],
                                    item["size"], item["sha256"],
                                )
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
                    raise MigrationBlocked("age encryption failed; no historical backup was published")
                output.flush()
                os.fsync(output.fileno())
            verified = verify_historical_file(partial, identity)
            if verified["backupSetId"] != manifest["backupSetId"]:
                raise MigrationBlocked("historical backup identity changed during verification")
            os.link(partial, destination)
            partial.unlink()
            directory_fd = os.open(destination.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except Exception:
            partial.unlink(missing_ok=True)
            raise
    return {
        "result": "VERIFIED",
        "backupSetId": manifest["backupSetId"],
        "sourceFingerprint": manifest["sourceFingerprint"],
        "payloadCount": len(items),
        "encryptedSha256": _hash_file(destination)[1],
    }


def _target_installation(root: Path, expected_manifest_sha256: str) -> tuple[str, dict]:
    recovery = _recovery_module()
    if root.is_symlink():
        raise MigrationBlocked("target installation path is unsafe")
    root = root.resolve(strict=True)
    if (not root.is_dir()
            or not re.fullmatch(r"[0-9a-f]{64}", expected_manifest_sha256)):
        raise MigrationBlocked("target installation path or manifest identity is invalid")
    try:
        installation_id = (root / ".project").read_text(encoding="ascii").strip()
        selector = (root / ".active-release").read_text(encoding="ascii").strip()
    except (OSError, UnicodeError) as error:
        raise MigrationBlocked("target installation identity or release selector is unavailable") from error
    if (not re.fullmatch(r"devlog-[0-9a-f]{16}", installation_id)
            or not re.fullmatch(r"[0-9a-f]{64}", selector)
            or selector != expected_manifest_sha256):
        raise MigrationBlocked("target installation does not select the expected immutable release")
    release_dir = root / "releases" / selector
    manifest_path = release_dir / "release-manifest.json"
    if (manifest_path.is_symlink() or not manifest_path.is_file()
            or _hash_file(manifest_path)[1] != selector
            or not (release_dir / "compose.yaml").is_file()
            or not (root / "compose.sh").is_file()
            or not (root / "maintenance.py").is_file()):
        raise MigrationBlocked("target release package is incomplete or changed")
    try:
        values = recovery.effective_release_values(root)
    except recovery.RecoveryError as error:
        raise MigrationBlocked("target release image identities are unavailable") from error
    required = {"POSTGRES_IMAGE", "AI_ENGINE_IMAGE", "CORE_IMAGE", "KEYCLOAK_IMAGE"}
    if not required.issubset(values):
        raise MigrationBlocked("target release omits a required persistent-service image")
    return installation_id, values


def _require_maintenance_compose_profile(root: Path, manifest_sha256: str) -> Path:
    release_dir = root / "releases" / manifest_sha256
    regular = release_dir / "compose.yaml"
    maintenance = release_dir / "compose-maintenance.yaml"
    if (regular.is_symlink() or maintenance.is_symlink()
            or not regular.is_file() or not maintenance.is_file()):
        raise MigrationBlocked(
            "selected release lacks its maintenance Compose profile; "
            "a compatible verified release package is required",
        )
    for path in (regular, maintenance):
        info = path.stat(follow_symlinks=False)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) & 0o022):
            raise MigrationBlocked("selected release Compose profile permissions are unsafe")
    try:
        source = regular.read_text(encoding="utf-8")
        observed = maintenance.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise MigrationBlocked("selected release maintenance Compose profile is unreadable") from error
    if (source.count("restart: unless-stopped") == 0
            or observed != source.replace("restart: unless-stopped", 'restart: "no"')):
        raise MigrationBlocked("selected release maintenance Compose profile differs from its source")
    return maintenance


def _local_digest_reference_present(image_ref: str, repo_digests) -> bool:
    """Match a pinned reference to Docker's RepoDigests.

    Docker reports repository@digest without any tag, so a reference such as
    repo:tag@sha256:... is present when its repository and digest are listed.
    """
    match = re.fullmatch(r"(?P<repo>[^@]+?)(?::[^:/@]+)?@(?P<digest>sha256:[0-9a-f]{64})", image_ref)
    if match is None or not isinstance(repo_digests, list):
        return False
    return f"{match['repo']}@{match['digest']}" in repo_digests


def _verify_local_digest_images(values: dict[str, str], keys) -> None:
    for key in keys:
        image_ref = values.get(key, "")
        if not re.search(r"@sha256:[0-9a-f]{64}$", image_ref):
            raise MigrationBlocked("selected target image is not pinned by content digest")
        try:
            result = subprocess.run(
                ["docker", "image", "inspect", "--format", "{{json .RepoDigests}}", image_ref],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
            )
            digests = json.loads(result.stdout) if result.returncode == 0 else None
        except (OSError, UnicodeError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
            raise MigrationBlocked("selected target image identity cannot be verified locally") from error
        if not _local_digest_reference_present(image_ref, digests):
            raise MigrationBlocked("selected target image is not locally available at its verified digest")


def _docker_target_volume_state(installation_id: str) -> None:
    try:
        containers = subprocess.run(
            ["docker", "container", "ls", "--all", "--quiet", "--filter",
             f"label=com.docker.compose.project={installation_id}"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        if containers.returncode or containers.stdout.strip():
            raise MigrationBlocked("target Compose project already has containers")
        for logical in TARGET_PERSISTENT_VOLUMES:
            name = f"{installation_id}_{logical}"
            result = subprocess.run(
                ["docker", "volume", "inspect", name],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE, timeout=30, check=False,
            )
            if result.returncode == 0:
                raise MigrationBlocked("fresh target storage already exists; refusing overwrite")
            if (result.returncode != 1
                    or b"no such volume" not in result.stderr.lower()):
                raise MigrationBlocked("Docker could not establish fresh target storage")
    except (OSError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("Docker target-storage preflight is unavailable") from error


def _docker_storage_capacity(required_bytes: int) -> None:
    try:
        result = subprocess.run(
            ["docker", "info", "--format", "{{.DockerRootDir}}"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        root = Path(result.stdout.decode("utf-8", "strict").strip())
        if result.returncode or not root.is_absolute() or not root.is_dir():
            raise MigrationBlocked("Docker storage location cannot be verified")
        stats = os.statvfs(root)
    except (OSError, UnicodeError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("Docker storage capacity cannot be verified") from error
    if stats.f_bavail * stats.f_frsize < required_bytes:
        raise MigrationBlocked("insufficient Docker storage for a separate historical restore")


def _extract_historical_volume(payload, installation_id: str, logical: str,
                               image: str) -> None:
    if logical not in HISTORICAL_VOLUME_TARGETS.values():
        raise MigrationBlocked("historical backup references an unsupported persistent volume")
    target_volume = f"{installation_id}_{logical}"
    command = [
        "docker", "run", "--pull=never", "--rm", "--network", "none", "-i",
        "--user", "0:0", "--mount",
        f"type=volume,source={target_volume},target=/restore",
        "--entrypoint", "tar", image, "--extract", "--file=-",
        "--directory=/restore", "--numeric-owner", "--same-permissions",
    ]
    try:
        process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        raise MigrationBlocked("isolated historical volume restore helper could not start") from error
    assert process.stdin is not None
    try:
        while block := payload.read(1024 * 1024):
            process.stdin.write(block)
        process.stdin.close()
        if process.wait():
            raise MigrationBlocked("isolated historical volume restore failed")
    except Exception:
        if not process.stdin.closed:
            process.stdin.close()
        if process.poll() is None:
            process.kill()
        process.wait()
        raise


def restore_historical_volumes(backup: Path, identity_path: Path, target_root: Path,
                               target_manifest_sha256: str,
                               expected_source_fingerprint: str, *,
                               operation_id: str) -> dict:
    """Restore only the three historical persistent volumes into fresh target volumes."""
    recovery = _recovery_module()
    age = recovery.age_binary()
    if (backup.is_symlink() or not backup.is_file()
            or identity_path.is_symlink() or not identity_path.is_file()
            or not re.fullmatch(r"[0-9a-f]{64}", expected_source_fingerprint)):
        raise MigrationBlocked("historical restore inputs are missing or unsafe")
    installation_id, target_values = _target_installation(
        target_root, target_manifest_sha256,
    )

    maintenance_path = target_root.resolve(strict=True) / "maintenance.py"
    maintenance_spec = importlib.util.spec_from_file_location(
        "devlog_story0296_maintenance", maintenance_path,
    )
    if maintenance_spec is None or maintenance_spec.loader is None:
        raise MigrationBlocked("Story 0296 maintenance locking is unavailable")
    maintenance = importlib.util.module_from_spec(maintenance_spec)
    maintenance_spec.loader.exec_module(maintenance)
    lock_fd = maintenance.acquire(target_root.resolve(strict=True), timeout=0)
    try:
        # The operation was authorized, the source stopped and the backup set
        # verified before this point; restore never creates its own journal.
        record = _require_stage(
            target_root.resolve(strict=True), operation_id, "BACKUP_VERIFIED",
        )
        if (record["sourceFingerprint"] != expected_source_fingerprint
                or record["targetManifestSha256"] != target_manifest_sha256):
            raise MigrationBlocked("restore inputs do not match the authorized operation")
        prepared = (target_root.resolve(strict=True) / ".target-preparation.json").exists()
        if prepared:
            verify_prepared_target_storage(
                target_root.resolve(strict=True), installation_id,
                target_manifest_sha256, target_values["POSTGRES_IMAGE"],
            )
        else:
            _docker_target_volume_state(installation_id)
        with recovery.secure_identity(identity_path) as (_, identity, recipient):
            manifest = verify_historical_file(backup, identity)
            if (manifest["sourceFingerprint"] != expected_source_fingerprint
                    or manifest["backupSetId"] != record["backupSetId"]
                    or manifest["recoveryRecipient"] != recipient):
                raise MigrationBlocked("backup source or recovery identity does not match the authorized inputs")
            descriptor_bytes = recovery.read_authenticated_member(
                backup, identity, "source/descriptor.json",
                next(item["sha256"] for item in manifest["payloads"]
                     if item["path"] == "source/descriptor.json"),
                limit=MAX_DESCRIPTOR_BYTES,
            )
            try:
                source_descriptor = validate_descriptor(json.loads(
                    descriptor_bytes, object_pairs_hook=_unique_pairs,
                ))
            except (UnicodeError, json.JSONDecodeError) as error:
                raise MigrationBlocked("authenticated source descriptor is malformed") from error
            if source_descriptor["project"] != manifest["sourceProject"]:
                raise MigrationBlocked("authenticated source project differs from the backup manifest")
            observed = collect_descriptor(retained=source_descriptor)
            verify_stopped(source_descriptor, observed)
            verify_no_external_mount_users(observed, running_container_inspect())

        payload_by_path = {item["path"]: item for item in manifest["payloads"]}
        selected = {
            f"source/volumes/{service}.tar": logical
            for service, logical in HISTORICAL_VOLUME_TARGETS.items()
        }
        if not set(selected).issubset(payload_by_path):
            raise MigrationBlocked("verified backup does not contain all required historical volumes")
        needed = sum(payload_by_path[name]["size"] for name in selected)
        _docker_storage_capacity(int(needed * 1.05) + 16 * 1024 * 1024)
        helper_image = target_values["POSTGRES_IMAGE"]
        _verify_local_digest_images(target_values, ("POSTGRES_IMAGE", "AI_ENGINE_IMAGE"))

        advance_operation_record(target_root.resolve(strict=True), record, "RESTORE_POSSIBLE")
        try:
            with recovery.secure_identity(identity_path) as (_, identity, _):
                inspect_bytes = recovery.read_authenticated_member(
                    backup, identity, "source/container-inspect.json",
                    payload_by_path["source/container-inspect.json"]["sha256"],
                    limit=32 * 1024**2,
                )
                inspected = json.loads(inspect_bytes, object_pairs_hook=_unique_pairs)
                key_text, _ = _credential_key_from_inspect(inspected)
                with _locked_secret_file(key_text.encode("ascii")) as staged_key:
                    for logical in ([] if prepared else HISTORICAL_VOLUME_TARGETS.values()):
                        name = f"{installation_id}_{logical}"
                        created = subprocess.run(
                            ["docker", "volume", "create", "--label",
                             f"com.devlog.installation={installation_id}", name],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=30, check=False,
                        )
                        if created.returncode or created.stdout.decode().strip() != name:
                            raise MigrationBlocked("fresh target volume creation failed")

                    process, stream = recovery.decrypt_stream(backup, identity)
                    observed_payloads = []
                    try:
                        with tarfile.open(fileobj=stream, mode="r|") as archive:
                            for member in archive:
                                if not recovery.safe_member(member.name) or not member.isfile():
                                    raise MigrationBlocked("verified backup changed to contain an unsafe member")
                                data = archive.extractfile(member)
                                if data is None:
                                    raise MigrationBlocked("verified restore member is unreadable")
                                if member.name == "manifest.json":
                                    raw = data.read(4 * 1024 * 1024 + 1)
                                    expected_manifest = (
                                        json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n"
                                    ).encode()
                                    if raw != expected_manifest or archive.next() is not None:
                                        raise MigrationBlocked("historical backup manifest changed after preflight")
                                    break
                                item = payload_by_path.get(member.name)
                                if item is None:
                                    raise MigrationBlocked("historical backup contains an unlisted restore member")
                                reader = recovery.HashingReader(data)
                                if member.name in selected:
                                    _extract_historical_volume(
                                        reader, installation_id, selected[member.name],
                                        helper_image,
                                    )
                                else:
                                    while reader.read(1024 * 1024):
                                        pass
                                entry = {
                                    "path": member.name, "size": reader.size,
                                    "sha256": reader.digest.hexdigest(),
                                    "mode": member.mode & 0o777,
                                }
                                observed_payloads.append(entry)
                        while stream.read(1024 * 1024):
                            raise MigrationBlocked("unexpected data follows historical backup manifest")
                        stream.close()
                        if process.wait():
                            raise MigrationBlocked("historical backup failed authenticated decryption")
                        expected = [
                            {key: item[key] for key in ("path", "size", "sha256", "mode")}
                            for item in manifest["payloads"]
                        ]
                        if observed_payloads != expected:
                            raise MigrationBlocked("historical restore payload changed after preflight")
                    except Exception:
                        if process.poll() is None:
                            process.kill()
                            process.wait()
                        if not stream.closed:
                            stream.close()
                        raise
                    for service, logical in HISTORICAL_VOLUME_TARGETS.items():
                        target_volume = f"{installation_id}_{logical}"
                        if service == "postgres":
                            recovery.validate_postgres_volume(target_volume, helper_image)
                        elif service == "ai-engine":
                            recovery.validate_ai_volume(
                                target_volume, target_values["AI_ENGINE_IMAGE"], staged_key,
                            )
                        item = payload_by_path[f"source/volumes/{service}.tar"]
                        size, digest = _snapshot_command(
                            recovery.volume_command(target_volume, helper_image),
                            "docker-volume-tar",
                        )
                        if (size, digest) != (item["size"], item["sha256"]):
                            raise MigrationBlocked("restored target volume differs from its authenticated source snapshot")
                    configuration = reconcile_historical_secrets(
                        target_root.resolve(strict=True), inspected,
                    )
            advance_operation_record(
                target_root.resolve(strict=True), record, "SOURCE_RESTORED",
                write_boundary="RESTORED_SOURCE_DATA",
            )
            return {
                "result": "HISTORICAL_VOLUMES_RESTORED",
                "operationId": record["operationId"],
                "backupSetId": manifest["backupSetId"],
                "sourceFingerprint": manifest["sourceFingerprint"],
                "targetInstallationId": installation_id,
                "restoredVolumes": sorted(HISTORICAL_VOLUME_TARGETS.values()),
                "configuration": configuration,
                "servicesStarted": False,
                "keycloakH2PreservedOnly": True,
            }
        except Exception:
            if record["outcome"] == "IN_PROGRESS":
                mark_operation_uncertain(
                    target_root.resolve(strict=True), record, "INTERRUPTED",
                )
            raise
    finally:
        os.close(lock_fd)


def _extract_keycloak_data(payload, destination: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    total = 0
    seen = set()
    try:
        with tarfile.open(fileobj=payload, mode="r|") as archive:
            for member in archive:
                path = PurePosixPath(member.name)
                normalized = path.as_posix()
                if (path.is_absolute() or ".." in path.parts
                        or member.name.rstrip("/") != normalized
                        or not normalized or normalized == "."
                        or normalized in seen):
                    raise MigrationBlocked("Keycloak source snapshot has an unsafe path")
                seen.add(normalized)
                if path.parts[0] != "data":
                    raise MigrationBlocked("Keycloak source snapshot has an unexpected root")
                if len(path.parts) == 1:
                    if not member.isdir():
                        raise MigrationBlocked("Keycloak source snapshot root is not a directory")
                    continue
                target = destination.joinpath(*path.parts[1:])
                if member.isdir():
                    target.mkdir(mode=0o700, parents=True, exist_ok=True)
                    continue
                if not member.isfile():
                    raise MigrationBlocked("Keycloak source snapshot contains an unsupported file type")
                stream = archive.extractfile(member)
                if stream is None:
                    raise MigrationBlocked("Keycloak source snapshot member is unreadable")
                target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                fd = os.open(
                    target, os.O_CREAT | os.O_EXCL | os.O_WRONLY
                    | getattr(os, "O_NOFOLLOW", 0), 0o600,
                )
                try:
                    with os.fdopen(fd, "wb") as output:
                        while block := stream.read(1024 * 1024):
                            total += len(block)
                            if total > MAX_KEYCLOAK_DATA_BYTES:
                                raise MigrationBlocked("Keycloak source snapshot exceeds its size limit")
                            digest.update(block)
                            output.write(block)
                        output.flush()
                        os.fsync(output.fileno())
                finally:
                    target.chmod(member.mode & 0o600)
        if not any(path.name == "keycloakdb.mv.db" for path in destination.rglob("*")):
            raise MigrationBlocked("Keycloak source snapshot contains no H2 database")
        return total, digest.hexdigest()
    except (OSError, tarfile.TarError) as error:
        raise MigrationBlocked("Keycloak source snapshot extraction failed") from error


# ---------------------------------------------------------------------------
# Keycloak revocation and action-token safety (Keycloak 26.0.8 evidence).
# The CLI export carries realm signing keys but not REVOKED_TOKEN rows or the
# in-memory single-use markers. A token revoked at the source but not yet
# expired would again pass Keycloak's own checks if the target served tokens
# too early. REVOKED_TOKEN.EXPIRE is written at revocation as
# now + max(exp - now + 1, 10) >= exp + 1 (TokenRevocationEndpoint), so its
# maximum bounds every revoked token independently of past realm settings.
# ---------------------------------------------------------------------------

# Keycloak checks exp with zero skew; the margin absorbs host clock steps and
# equals the 60 s default skew of the Core's Spring JwtTimestampValidator.
TOKEN_SAFETY_CLOCK_MARGIN_SECONDS = 60
REVOKED_TOKEN_QUERY = (
    "SELECT CONCAT('DEVLOG_REVOKED=', COUNT(*), ':', COALESCE(MAX(EXPIRE), 0)) "
    "FROM REVOKED_TOKEN"
)


class TokenSafetyHold(MigrationBlocked):
    """Token-serving startup must wait; the journal is unchanged and resumable."""


def read_source_revoked_tokens(source_data: Path, image_id: str) -> tuple[int, int]:
    """Read persisted revocations from the isolated H2 copy, offline, with the exact image."""
    command = [
        "docker", "run", "--pull=never", "--rm", "--network", "none",
        "--user", f"{os.getuid()}:{os.getgid()}",
        "--mount", f"type=bind,source={source_data},target=/opt/keycloak/data",
        "--entrypoint", "java", image_id,
        "-cp", "/opt/keycloak/lib/lib/main/*", "org.h2.tools.Shell",
        # Keycloak 26.0.8 dev-file defaults; the copy is offline and private.
        "-url", "jdbc:h2:file:/opt/keycloak/data/h2/keycloakdb;NON_KEYWORDS=VALUE",
        "-user", "sa", "-password", "password", "-sql", REVOKED_TOKEN_QUERY,
    ]
    try:
        result = subprocess.run(
            command, stdin=subprocess.DEVNULL, capture_output=True, timeout=300, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("historical Keycloak revocation state cannot be read") from error
    matches = re.findall(rb"^DEVLOG_REVOKED=([0-9]{1,12}):([0-9]{1,12})\s*$",
                         result.stdout, re.MULTILINE)
    if result.returncode or len(matches) != 1:
        raise MigrationBlocked("historical Keycloak revocation state cannot be read")
    return int(matches[0][0]), int(matches[0][1])


def _positive_int(value, label: str, *, allow_zero: bool = False) -> int:
    if type(value) is not int or value < 0 or (value == 0 and not allow_zero):
        raise MigrationBlocked(f"exported Keycloak {label} is missing or ambiguous")
    return value


def keycloak_access_token_bound(realm: dict) -> int:
    """Longest access-token lifespan the current realm settings allow (TokenManager)."""
    name = "realm access-token lifespan"
    bound = _positive_int(realm.get("accessTokenLifespan"), name)
    clients = realm.get("clients")
    if type(clients) is not list:
        raise MigrationBlocked("exported Keycloak clients are missing or ambiguous")
    for client in clients:
        if type(client) is not dict:
            raise MigrationBlocked("exported Keycloak clients are missing or ambiguous")
        if client.get("implicitFlowEnabled") is True:
            bound = max(bound, _positive_int(
                realm.get("accessTokenLifespanForImplicitFlow"), "implicit-flow lifespan"))
        attributes = client.get("attributes") or {}
        if type(attributes) is not dict:
            raise MigrationBlocked("exported Keycloak client attributes are ambiguous")
        override = attributes.get("access.token.lifespan")
        if override is None or (type(override) is str and not override.strip()):
            continue
        if type(override) is not str or not re.fullmatch(r"-?[0-9]{1,9}", override.strip()):
            raise MigrationBlocked("exported Keycloak client access-token lifespan is ambiguous")
        value = int(override)
        if value == -1:
            # Token lives until the SSO session maximum (remember-me aware).
            session = max(
                _positive_int(realm.get("ssoSessionMaxLifespan"), "SSO session maximum",
                              allow_zero=True),
                _positive_int(realm.get("ssoSessionMaxLifespanRememberMe", 0),
                              "remember-me session maximum", allow_zero=True),
            )
            if session == 0:
                raise MigrationBlocked("exported Keycloak access-token lifespan is unbounded")
            bound = max(bound, session)
        elif value >= 0:
            bound = max(bound, value)
        else:
            raise MigrationBlocked("exported Keycloak client access-token lifespan is ambiguous")
    return bound


def keycloak_token_safety(export_dir: Path, source_stopped_at: int,
                          revoked_count: int, revoked_expiry: int) -> dict:
    """Derive the earliest safe token-serving start; values are counts and times only."""
    if type(source_stopped_at) is not int or source_stopped_at <= 0:
        raise MigrationBlocked("journal lacks the verified end of historical token issuance")
    if revoked_count < 0 or revoked_expiry < 0 or (revoked_count == 0) != (revoked_expiry == 0):
        raise MigrationBlocked("historical Keycloak revocation state is inconsistent")
    realms = {}
    for realm_name, path in sorted(_keycloak_realm_files(export_dir).items()):
        try:
            realm = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
        except (OSError, UnicodeError, json.JSONDecodeError) as error:
            raise MigrationBlocked("exported Keycloak realm is unreadable") from error
        smtp = realm.get("smtpServer") or {}
        if type(smtp) is not dict:
            raise MigrationBlocked("exported Keycloak SMTP configuration is ambiguous")
        if str(smtp.get("host", "")).strip():
            # Action tokens are delivered by e-mail. Their single-use markers
            # are not exported, and admins may choose any per-request
            # lifespan, so no setting bounds a consumed token's reuse.
            raise MigrationBlocked(
                "historical Keycloak can deliver action tokens by e-mail; consumed action "
                "tokens could be reused after conversion. Required alternative: separately "
                "authorized rotation of the realm key that signs action tokens"
            )
        realms[realm_name] = {
            "accessTokenBoundSeconds": keycloak_access_token_bound(realm),
            "actionTokenDelivery": "NO_SMTP_CONFIGURED",
        }
    if not realms:
        raise MigrationBlocked("exported Keycloak realms are missing")
    configured = max(item["accessTokenBoundSeconds"] for item in realms.values())
    deadline = max(revoked_expiry, source_stopped_at) + TOKEN_SAFETY_CLOCK_MARGIN_SECONDS
    return {
        "evidenceVersion": 1,
        "keycloakSemantics": "26.0.8",
        "sourceStoppedAt": source_stopped_at,
        "revokedTokenCount": revoked_count,
        "revokedTokenMaxExpiry": revoked_expiry,
        "revokedTokenPersistence": "DEFAULT_PERSISTED",
        "configuredAccessTokenBoundSeconds": configured,
        "configuredAccessTokenBoundAt": source_stopped_at + configured,
        "clockMarginSeconds": TOKEN_SAFETY_CLOCK_MARGIN_SECONDS,
        "realms": realms,
        "deadline": deadline,
        "deadlineBasis": "max(revokedTokenMaxExpiry, sourceStoppedAt) + clockMarginSeconds",
        "valuesReported": False,
    }


def require_token_safety(root: Path, record: dict, now: float | None = None) -> dict:
    """Refuse target token-serving startup until the journaled deadline has passed."""
    deadline = record.get("tokenSafetyDeadline")
    digest = record.get("tokenSafetyEvidenceSha256")
    if type(deadline) is not int or not isinstance(digest, str):
        raise MigrationBlocked("journal lacks the Keycloak token-safety deadline")
    evidence = read_evidence(root, record["operationId"], "keycloak-token-safety.json")
    payload = (json.dumps(evidence, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if hashlib.sha256(payload).hexdigest() != digest or evidence.get("deadline") != deadline:
        raise MigrationBlocked("Keycloak token-safety evidence does not match the journal")
    current = time.time() if now is None else now
    if current < deadline:
        moment = dt.datetime.fromtimestamp(deadline, dt.timezone.utc).isoformat()
        raise TokenSafetyHold(
            f"target token-serving startup is held until {moment} (Keycloak revocation "
            f"safety, {math.ceil(deadline - current)} s remaining); the journal is unchanged, "
            "resume with start-target"
        )
    return evidence


def export_historical_keycloak(backup: Path, identity_path: Path, target_root: Path,
                               operation_id: str, output: Path) -> dict:
    """Run the exact source Keycloak image's offline export against an isolated H2 copy."""
    recovery = _recovery_module()
    age = recovery.age_binary()
    if backup.is_symlink() or not backup.is_file():
        raise MigrationBlocked("verified historical backup is unavailable")
    if target_root.is_symlink():
        raise MigrationBlocked("target installation path is unsafe")
    root = target_root.resolve(strict=True)
    if output.is_symlink() or output.exists() or output.parent.resolve(strict=True) != Path("/dev/shm"):
        raise MigrationBlocked("Keycloak export output must be a new direct child of /dev/shm")
    target_id = (root / ".project").read_text(encoding="ascii").strip()
    maintenance_path = root / "maintenance.py"
    spec = importlib.util.spec_from_file_location(
        "devlog_story0296_keycloak_maintenance", maintenance_path,
    )
    if spec is None or spec.loader is None:
        raise MigrationBlocked("Story 0296 maintenance locking is unavailable")
    maintenance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(maintenance)
    lock_fd = maintenance.acquire(root, timeout=0)
    try:
        record = read_operation_record(root)
        if (record is None or record["operationId"] != operation_id
                or record["targetInstallationId"] != target_id
                or record["lastProvenStage"] != "SOURCE_RESTORED"
                or record["outcome"] != "IN_PROGRESS"):
            raise MigrationBlocked("Keycloak export is not the next proven migration stage")

        with recovery.secure_identity(identity_path) as (_, identity, _):
            manifest = verify_historical_file(backup, identity)
            if manifest["backupSetId"] != record["backupSetId"]:
                raise MigrationBlocked("Keycloak export backup does not match the operation journal")
            payloads = {item["path"]: item for item in manifest["payloads"]}
            inspect_raw = recovery.read_authenticated_member(
                backup, identity, "source/container-inspect.json",
                payloads["source/container-inspect.json"]["sha256"],
                limit=32 * 1024**2,
            )
            inspected = json.loads(inspect_raw, object_pairs_hook=_unique_pairs)
            keycloak_rows = [
                row for row in inspected
                if (row.get("Config", {}).get("Labels") or {}).get(
                    "com.docker.compose.service",
                ) == "keycloak"
            ]
            if len(keycloak_rows) != 1:
                raise MigrationBlocked("historical Keycloak container identity is ambiguous")
            source_config = keycloak_rows[0].get("Config", {})
            env = {}
            for item in source_config.get("Env") or []:
                if isinstance(item, str) and "=" in item:
                    name, value = item.split("=", 1)
                    if name in env:
                        raise MigrationBlocked("historical Keycloak environment is ambiguous")
                    env[name] = value
            if env.get("KC_DB", "dev-file") != "dev-file" or env.get("KC_DB_URL"):
                raise MigrationBlocked("historical Keycloak database mode is not the supported H2 file source")
            if source_config.get("Cmd") != ["start-dev", "--import-realm"]:
                raise MigrationBlocked("historical Keycloak startup configuration is unsupported")
            if any(name.startswith("KC_SPI_SINGLE_USE_OBJECT") for name in env):
                # Revoked-token persistence (default on in 26.0.8) must not be
                # reconfigured, or REVOKED_TOKEN is not a complete record.
                raise MigrationBlocked("historical Keycloak single-use-object configuration is unsupported")
            if type(record.get("sourceStoppedAt")) is not int:
                raise MigrationBlocked("journal lacks the verified end of historical token issuance")
            source_postgres = _inspected_service_environment(inspected, "postgres")
            postgres_username = source_postgres.get("POSTGRES_USER", "")
            postgres_password = source_postgres.get("POSTGRES_PASSWORD", "")
            if (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]{0,62}", postgres_username)
                    or not postgres_password
                    or any(char in postgres_password for char in "\x00\n\r")):
                raise MigrationBlocked(
                    "historical PostgreSQL superuser configuration is unavailable or uses an unsupported secret-file mapping",
                )
            image_id = manifest["sourceComponents"]["keycloak"]["imageId"]
            image_check = subprocess.run(
                ["docker", "image", "inspect", "--format", "{{.Id}}", image_id],
                stdin=subprocess.DEVNULL, capture_output=True,
                timeout=30, check=False,
            )
            if (image_check.returncode
                    or image_check.stdout.decode("ascii", "ignore").strip() != image_id):
                raise MigrationBlocked("exact historical Keycloak image is not locally available")
            source_version = keycloak_image_version(image_id)
            required = payloads["source/keycloak-data.tar"]["size"] * 2 + 64 * 1024**2
            stats = os.statvfs("/dev/shm")
            if stats.f_bavail * stats.f_frsize < required:
                raise MigrationBlocked("insufficient memory-backed space for isolated Keycloak conversion")

            output.mkdir(mode=0o700)
            auth_path = output / ".postgres-auth.json"
            auth_fd = os.open(
                auth_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                | getattr(os, "O_NOFOLLOW", 0), 0o600,
            )
            with os.fdopen(auth_fd, "wb") as auth_stream:
                auth_stream.write(json.dumps({
                    "username": postgres_username,
                    "password": postgres_password,
                }, separators=(",", ":")).encode())
                auth_stream.flush()
                os.fsync(auth_stream.fileno())
            source_meta_fd = os.open(
                output / ".source-keycloak.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL
                | getattr(os, "O_NOFOLLOW", 0), 0o600,
            )
            with os.fdopen(source_meta_fd, "wb") as meta_stream:
                meta_stream.write(json.dumps({
                    "operationId": operation_id,
                    "backupSetId": manifest["backupSetId"],
                    "imageId": image_id,
                    "version": source_version,
                }, sort_keys=True, separators=(",", ":")).encode())
                meta_stream.flush()
                os.fsync(meta_stream.fileno())
            source_data = output / ".source-data"
            export_dir = output / "export"
            source_data.mkdir(mode=0o700)
            export_dir.mkdir(mode=0o700)
            advance_operation_record(root, record, "KEYCLOAK_EXPORT_POSSIBLE")
            try:
                process, decrypted = recovery.decrypt_stream(backup, identity)
                observed = []
                extracted = False
                try:
                    with tarfile.open(fileobj=decrypted, mode="r|") as archive:
                        for member in archive:
                            if not recovery.safe_member(member.name) or not member.isfile():
                                raise MigrationBlocked("historical backup changed to contain an unsafe member")
                            payload = archive.extractfile(member)
                            if payload is None:
                                raise MigrationBlocked("historical backup member is unreadable")
                            reader = recovery.HashingReader(payload)
                            if member.name == "manifest.json":
                                raw = reader.read(4 * 1024 * 1024 + 1)
                                expected = (
                                    json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n"
                                ).encode()
                                if raw != expected or archive.next() is not None:
                                    raise MigrationBlocked("historical backup manifest changed after verification")
                                break
                            if member.name == "source/keycloak-data.tar":
                                _extract_keycloak_data(reader, source_data)
                                recovery.drain_member(reader)
                                extracted = True
                            else:
                                while reader.read(1024 * 1024):
                                    pass
                            observed.append({
                                "path": member.name, "size": reader.size,
                                "sha256": reader.digest.hexdigest(),
                                "mode": member.mode & 0o777,
                            })
                    while decrypted.read(1024 * 1024):
                        raise MigrationBlocked("unexpected data follows historical backup manifest")
                    decrypted.close()
                    if process.wait():
                        raise MigrationBlocked("historical backup authentication failed during Keycloak export")
                    expected_payloads = [
                        {key: item[key] for key in ("path", "size", "sha256", "mode")}
                        for item in manifest["payloads"]
                    ]
                    if observed != expected_payloads or not extracted:
                        raise MigrationBlocked("Keycloak conversion source differs from the verified backup")
                except Exception:
                    if process.poll() is None:
                        process.kill()
                        process.wait()
                    if not decrypted.closed:
                        decrypted.close()
                    raise

                command = [
                    "docker", "run", "--pull=never", "--rm", "--network", "none",
                    "--user", f"{os.getuid()}:{os.getgid()}",
                    "--mount", f"type=bind,source={source_data},target=/opt/keycloak/data",
                    "--mount", f"type=bind,source={export_dir},target=/transfer",
                    "--env", "KC_DB=dev-file",
                    "--entrypoint", "/opt/keycloak/bin/kc.sh", image_id,
                    "export", "--dir", "/transfer", "--users", "different_files",
                ]
                exported = subprocess.run(
                    command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, timeout=900, check=False,
                )
                if exported.returncode:
                    raise MigrationBlocked("offline Keycloak H2 export failed; operation requires reconciliation")
                inventory = keycloak_export_inventory(export_dir)
                revoked_count, revoked_expiry = read_source_revoked_tokens(source_data, image_id)
                safety = keycloak_token_safety(
                    export_dir, record["sourceStoppedAt"], revoked_count, revoked_expiry,
                )
                for path in export_dir.iterdir():
                    path.chmod(0o600)
                shutil.rmtree(source_data)
                safety_sha = write_evidence(root, operation_id, "keycloak-token-safety.json", safety)
                advance_operation_record(
                    root, record, "KEYCLOAK_EXPORTED",
                    evidence={"tokenSafetyDeadline": safety["deadline"],
                              "tokenSafetyEvidenceSha256": safety_sha},
                )
                return {
                    "result": "KEYCLOAK_OFFLINE_EXPORT_VERIFIED",
                    "operationId": operation_id,
                    "backupSetId": manifest["backupSetId"],
                    "keycloakImageId": image_id,
                    "keycloakVersion": source_version,
                    "realmCount": len(inventory),
                    "userCount": sum(item["userCount"] for item in inventory.values()),
                    "exportDirectory": str(export_dir),
                    "tokenSafetyDeadline": safety["deadline"],
                    "credentialValuesExposed": False,
                }
            except Exception:
                if record["outcome"] == "IN_PROGRESS":
                    mark_operation_uncertain(root, record, "INTERRUPTED")
                auth_path.unlink(missing_ok=True)
                raise
            finally:
                if source_data.exists():
                    try:
                        shutil.rmtree(source_data)
                    except OSError as error:
                        raise MigrationBlocked(
                            "temporary Keycloak H2 copy could not be removed from memory-backed storage"
                        ) from error
    finally:
        os.close(lock_fd)


KEYCLOAK_CONVERGENCE_MAX_EXPORTS = 15
KEYCLOAK_CONVERGENCE_STREAK = 4  # one matching export plus three confirmations
KEYCLOAK_CONVERGENCE_INTERVAL_SECONDS = 2


def converge_keycloak_verification_exports(run_export, directory: Path, source_inventory,
                                           *, inventory,
                                           interval: float = KEYCLOAK_CONVERGENCE_INTERVAL_SECONDS) -> dict:
    """Repeat the offline verification export into one directory until
    KEYCLOAK_CONVERGENCE_STREAK consecutive exports equal the source inventory.

    Every attempt is a complete export compared with the same strict equality as
    before; only the number of attempts is bounded. The directory keeps the last
    export. Returns the attempt record without any realm or user values.
    """
    matches, streak = [], 0
    for attempt in range(1, KEYCLOAK_CONVERGENCE_MAX_EXPORTS + 1):
        if attempt > 1:
            for path in directory.iterdir():
                path.unlink()
            time.sleep(interval)
        run_export()
        equal = inventory(directory) == source_inventory
        for path in directory.iterdir():
            path.chmod(0o600)
        matches.append(equal)
        streak = streak + 1 if equal else 0
        if streak == KEYCLOAK_CONVERGENCE_STREAK:
            return {"converged": True, "attempts": attempt, "matches": matches}
    return {"converged": False, "attempts": len(matches), "matches": matches}


def import_historical_keycloak(source_export: Path, target_root: Path,
                               operation_id: str, target_export: Path) -> dict:
    """Import a private CLI export into the stopped target Keycloak's PostgreSQL DB."""
    recovery = _recovery_module()
    if target_root.is_symlink():
        raise MigrationBlocked("target installation path is unsafe")
    root = target_root.resolve(strict=True)
    if (source_export.is_symlink() or not source_export.is_dir()
            or source_export.name != "export"
            or source_export.parent.parent.resolve(strict=True) != Path("/dev/shm")
            or target_export.is_symlink() or target_export.exists()
            or target_export.parent.resolve(strict=True) != Path("/dev/shm")):
        raise MigrationBlocked("Keycloak import/export paths are missing, unsafe, or already present")
    source_info = source_export.stat(follow_symlinks=False)
    source_parent_info = source_export.parent.stat(follow_symlinks=False)
    if (not stat.S_ISDIR(source_info.st_mode) or source_info.st_uid != os.geteuid()
            or stat.S_IMODE(source_info.st_mode) & 0o077
            or not stat.S_ISDIR(source_parent_info.st_mode)
            or source_parent_info.st_uid != os.geteuid()
            or stat.S_IMODE(source_parent_info.st_mode) & 0o077):
        raise MigrationBlocked("Keycloak source export permissions are unsafe")
    source_inventory = keycloak_export_inventory(source_export)
    for path in source_export.iterdir():
        path.chmod(0o600)
    import_copy = source_export.parent / "import"

    maintenance_path = root / "maintenance.py"
    spec = importlib.util.spec_from_file_location(
        "devlog_story0297_keycloak_import_maintenance", maintenance_path,
    )
    if spec is None or spec.loader is None:
        raise MigrationBlocked("Story 0296 maintenance locking is unavailable")
    maintenance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(maintenance)
    lock_fd = maintenance.acquire(root, timeout=0)
    try:
        installation_id, values = _target_installation(
            root, (root / ".active-release").read_text(encoding="ascii").strip(),
        )
        record = read_operation_record(root)
        if (record is None or record["operationId"] != operation_id
                or record["targetInstallationId"] != installation_id
                or record["lastProvenStage"] != "KEYCLOAK_EXPORTED"
                or record["outcome"] != "IN_PROGRESS"):
            raise MigrationBlocked("Keycloak import is not the next proven migration stage")

        _require_maintenance_compose_profile(root, record["targetManifestSha256"])
        manifest_path = root / "releases" / record["targetManifestSha256"] / "release-manifest.json"
        manifest = _read_json(manifest_path)
        image_ref = values["KEYCLOAK_IMAGE"]
        expected = re.search(r"@(?P<digest>sha256:[0-9a-f]{64})$", image_ref)
        if expected is None:
            raise MigrationBlocked("target Keycloak image is not pinned by content digest")
        image = subprocess.run(
            ["docker", "image", "inspect", "--format", "{{json .RepoDigests}}", image_ref],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        try:
            repo_digests = json.loads(image.stdout) if image.returncode == 0 else None
        except (UnicodeError, json.JSONDecodeError):
            repo_digests = None
        if not _local_digest_reference_present(image_ref, repo_digests):
            raise MigrationBlocked("verified target Keycloak image is not locally available")
        network = f"{installation_id}_default"
        password = _read_installation_secret(root, "keycloak-db")
        if not re.fullmatch(r"[0-9a-f]{64}", password):
            raise MigrationBlocked("target Keycloak database credential has an invalid format")
        environment = os.environ.copy()
        environment.update({
            "KC_DB": "postgres",
            "KC_DB_URL": "jdbc:postgresql://postgres:5432/keycloak",
            "KC_DB_USERNAME": "keycloak",
            "KC_DB_PASSWORD": password,
        })
        manifest_keycloak = (
            manifest.get("infrastructure", {}).get("images", {})
            .get("keycloak", {}).get("image")
        )
        if manifest_keycloak != image_ref:
            raise MigrationBlocked("target Keycloak image differs from the selected release manifest")

        source_postgres_username, source_postgres_password = _read_staged_postgres_auth(
            source_export.parent,
        )
        source_meta = _read_json(source_export.parent / ".source-keycloak.json")
        if (set(source_meta) != {"operationId", "backupSetId", "imageId", "version"}
                or source_meta["operationId"] != operation_id
                or source_meta["backupSetId"] != record["backupSetId"]
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", str(source_meta["imageId"]))):
            raise MigrationBlocked("Keycloak source export provenance does not match the operation")
        profile = keycloak_semantic_profile(
            source_meta["version"], keycloak_image_version(image_ref),
        )
        # Fail closed before any compose-up: Compose would reuse a non-internal network.
        verify_recovery_network(installation_id, _prepared_network_id(root, installation_id),
                                expected_subnet=_prepared_network_subnet(root, installation_id))
        advance_operation_record(root, record, "KEYCLOAK_IMPORT_POSSIBLE")
        postgres_ids, services = _target_postgres_containers(installation_id)
        if not postgres_ids:
            compose_script = root / compose_entry_name(root)
            if (compose_script.is_symlink() or not compose_script.is_file()
                    or not os.access(compose_script, os.X_OK)):
                raise MigrationBlocked("verified target Compose entry point is unavailable")
            # Safe-mode startup refuses to run without the isolated override.
            _recovery_module().write_recovery_override(root)
            os.set_inheritable(lock_fd, True)
            compose_environment = os.environ.copy()
            compose_environment.update({
                "DEVLOG_MAINTENANCE_FD": str(lock_fd),
                "DEVLOG_RECOVERY_SAFE_MODE": "true",
            })
            started = subprocess.run(
                [str(compose_script), "up", "--pull", "never", "-d", "postgres"],
                cwd=root, env=compose_environment, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=900, check=False, pass_fds=(lock_fd,),
            )
            if started.returncode:
                tail = _bounded_redacted_output(started.stdout, root, compose_environment)
                raise MigrationBlocked(
                    "target PostgreSQL startup failed "
                    f"(compose exit {started.returncode}): {tail}; "
                    "operation requires reconciliation",
                )
            postgres_ids, services = _target_postgres_containers(installation_id)
        if services != {"postgres"} or len(postgres_ids) != 1:
            raise MigrationBlocked(
                "only one running target PostgreSQL service is permitted for Keycloak import",
            )
        pre_migration = capture_pre_migration_evidence(
            root, operation_id, postgres_ids[0], source_postgres_username,
            source_postgres_password, values["CORE_IMAGE"],
        )
        _provision_target_keycloak_database(
            root, postgres_ids[0], source_postgres_username, source_postgres_password,
        )
        rotate_restored_database_role(
            root, postgres_ids[0], source_postgres_username, source_postgres_password,
        )
        # Target-only key replacement before any token-serving start: the
        # import copy disables every imported realm key provider and adds a
        # generated replacement; the source export stays unchanged.
        if import_copy.exists() or import_copy.is_symlink():
            raise MigrationBlocked("Keycloak key-replacement import copy already exists")
        key_plan = prepare_keycloak_key_replacement(source_export, import_copy)
        target_export.mkdir(mode=0o700)
        command_prefix = [
            "docker", "run", "--pull=never", "--rm", "--network", network,
            "--user", f"{os.getuid()}:{os.getgid()}",
            "--mount", f"type=bind,source={import_copy.resolve(strict=True)},target=/transfer,readonly",
            "--env", "KC_DB", "--env", "KC_DB_URL", "--env", "KC_DB_USERNAME",
            "--env", "KC_DB_PASSWORD", "--entrypoint", "/opt/keycloak/bin/kc.sh",
            image_ref,
        ]
        import_started = time.monotonic()
        imported = subprocess.run(
            command_prefix + ["import", "--dir", "/transfer", "--override", "false"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=1800, check=False, env=environment,
        )
        import_seconds = round(time.monotonic() - import_started, 3)
        import_output_tail = _bounded_redacted_output(
            imported.stdout, root, environment, limit=3000,
        )
        if imported.returncode:
            raise MigrationBlocked(
                "Keycloak PostgreSQL import failed; target state requires read-only reconciliation"
            )
        export_command = [
            "docker", "run", "--pull=never", "--rm", "--network", network,
            "--user", f"{os.getuid()}:{os.getgid()}",
            "--mount", f"type=bind,source={target_export},target=/transfer",
            "--env", "KC_DB", "--env", "KC_DB_URL", "--env", "KC_DB_USERNAME",
            "--env", "KC_DB_PASSWORD", "--entrypoint", "/opt/keycloak/bin/kc.sh",
            image_ref, "export", "--dir", "/transfer", "--users", "different_files",
        ]
        def run_verification_export() -> None:
            exported = subprocess.run(
                export_command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=1800, check=False, env=environment,
            )
            if exported.returncode:
                raise MigrationBlocked(
                    "target Keycloak verification export failed; target state requires reconciliation"
                )

        source_inventory = keycloak_export_inventory(source_export, profile, True)
        convergence = converge_keycloak_verification_exports(
            run_verification_export, target_export, source_inventory,
            inventory=lambda path: keycloak_export_inventory(path, profile, True),
        )
        if not convergence["converged"]:
            target_inventory = keycloak_export_inventory(target_export, profile, True)
            if target_inventory == source_inventory:
                raise MigrationBlocked(
                    "target Keycloak export did not converge to the source inventory within bound"
                )
            try:
                compare_keycloak_exports(source_export, target_export, profile, True)
            except MigrationBlocked as error:
                diagnostic = getattr(error, "structure_diagnostic", None)
                if diagnostic is not None:
                    diagnostic["kcImport"] = {
                        "wallSeconds": import_seconds,
                        "outputTail": import_output_tail,
                    }
                wrapped = MigrationBlocked(
                    "target Keycloak realm, identity, credential, or membership inventory differs; "
                    f"{error}",
                )
                wrapped.structure_diagnostic = diagnostic
                raise wrapped from error
            raise MigrationBlocked("target Keycloak inventory differs")
        comparison = compare_keycloak_exports(source_export, target_export, profile, True)
        key_replacement = verify_keycloak_key_replacement(source_export, target_export, key_plan)
        key_digest = write_evidence(
            root, operation_id, "keycloak-key-replacement.json", key_replacement,
        )
        advance_operation_record(
            root, record, "KEYCLOAK_IMPORTED",
            evidence={"keycloakKeyReplacementSha256": key_digest},
        )
        return {
            **comparison,
            "keyReplacement": {
                realm: {key: value for key, value in item.items() if key != "providers"}
                for realm, item in key_replacement["realms"].items()
            },
            "result": "KEYCLOAK_POSTGRES_IMPORT_VERIFIED",
            "operationId": operation_id,
            "preMigration": pre_migration,
            "imageReference": image_ref,
            "credentialsProvidedInArguments": False,
            "postgresStartedByHelper": True,
            "otherServicesStartedByHelper": False,
            "keycloakExportConvergence": convergence,
        }
    except Exception:
        record = read_operation_record(root)
        if (record is not None and record["operationId"] == operation_id
                and record["outcome"] == "IN_PROGRESS"
                and record["lastProvenStage"] == "KEYCLOAK_IMPORT_POSSIBLE"):
            mark_operation_uncertain(root, record, "INTERRUPTED")
        raise
    finally:
        (source_export.parent / ".postgres-auth.json").unlink(missing_ok=True)
        if import_copy.is_dir() and not import_copy.is_symlink():
            shutil.rmtree(import_copy)
        os.close(lock_fd)


def _target_running_states(installation_id: str) -> dict:
    """Running state per Compose service of one target installation."""
    return {
        (row.get("Config", {}).get("Labels") or {}).get("com.docker.compose.service"):
            row.get("State", {}).get("Running") is True
        for row in _target_service_rows(installation_id)
    }


def start_historical_target(target_root: Path, operation_id: str) -> dict:
    """Start only recovery-safe data/application services after journaling V106 risk."""
    if target_root.is_symlink():
        raise MigrationBlocked("target installation path is unsafe")
    root = target_root.resolve(strict=True)
    maintenance_path = root / "maintenance.py"
    spec = importlib.util.spec_from_file_location(
        "devlog_story0297_target_start_maintenance", maintenance_path,
    )
    if spec is None or spec.loader is None:
        raise MigrationBlocked("Story 0296 maintenance locking is unavailable")
    maintenance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(maintenance)
    lock_fd = maintenance.acquire(root, timeout=0)
    record = None
    try:
        record = read_operation_record(root)
        if (record is None or record["operationId"] != operation_id
                or record["lastProvenStage"] != "KEYCLOAK_IMPORTED"
                or record["outcome"] != "IN_PROGRESS"
                or record["migration"] != "NOT_ATTEMPTED"):
            raise MigrationBlocked("target startup is not the next proven migration stage")
        _target_installation(root, record["targetManifestSha256"])
        _require_maintenance_compose_profile(root, record["targetManifestSha256"])
        target_values = _recovery_module().effective_release_values(root)
        _verify_local_digest_images(
            target_values,
            ("POSTGRES_IMAGE", "KEYCLOAK_IMAGE", "AI_ENGINE_IMAGE", "CORE_IMAGE"),
        )
        compose_script = root / compose_entry_name(root)
        if compose_script.is_symlink() or not compose_script.is_file() or not os.access(compose_script, os.X_OK):
            raise MigrationBlocked("verified target Compose entry point is unavailable")
        try:
            listed = subprocess.run(
                ["docker", "container", "ls", "--quiet", "--filter",
                 f"label=com.docker.compose.project={record['targetInstallationId']}"],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
            )
            if listed.returncode:
                raise MigrationBlocked("target startup isolation cannot be verified")
            ids = listed.stdout.decode("ascii", "strict").split()
            if ids:
                inspected = subprocess.run(
                    ["docker", "container", "inspect", *ids],
                    stdin=subprocess.DEVNULL, capture_output=True,
                    timeout=30, check=False,
                )
                if inspected.returncode:
                    raise MigrationBlocked("target startup isolation cannot be verified")
                rows = json.loads(inspected.stdout)
                services = {
                    ((item.get("Config", {}).get("Labels") or {}).get(
                        "com.docker.compose.service",
                    )) for item in rows
                }
                if (any(item.get("State", {}).get("Running") is not True for item in rows)
                        or services - {"postgres"}):
                    raise MigrationBlocked("only target PostgreSQL may be running before controlled startup")
        except (OSError, UnicodeError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
            raise MigrationBlocked("target startup isolation cannot be verified") from error
        descriptor = validate_descriptor(read_evidence(root, operation_id, "source-descriptor.json"))
        observed = collect_descriptor(retained=descriptor)
        verify_stopped(descriptor, observed)
        verify_no_external_mount_users(observed, running_container_inspect())
        read_evidence(root, operation_id, "pre-migration-flyway.json")
        require_key_replacement(root, record)
        require_token_safety(root, record)
        if _memory_available_bytes() < MIN_TARGET_START_MEMORY_BYTES:
            raise MigrationBlocked("insufficient host memory headroom for controlled target startup")
        verify_recovery_network(
            record["targetInstallationId"],
            _prepared_network_id(root, record["targetInstallationId"]),
            expected_subnet=_prepared_network_subnet(root, record["targetInstallationId"]),
        )
        advance_operation_record(
            root, record, "FLYWAY_POSSIBLE", migration="POSSIBLE",
        )
        advance_operation_record(root, record, "TARGET_START_POSSIBLE")
        environment = os.environ.copy()
        environment["DEVLOG_RECOVERY_SAFE_MODE"] = "true"
        environment["DEVLOG_MAINTENANCE_FD"] = str(lock_fd)
        os.set_inheritable(lock_fd, True)
        def compose_up(services: list[str], *extra: str) -> int:
            return subprocess.run(
                [str(compose_script), "up", "--pull", "never", "-d", *extra, *services],
                cwd=root, env=environment,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=1800, check=False,
                pass_fds=(lock_fd,),
            ).returncode

        failure = (
            "recovery-safe target startup or Flyway execution failed; reconcile before retry"
        )
        # The frontend is started isolated by recovery.override.yaml (no published
        # ports, internal network). It serves the release issuer origin that core
        # validates at startup, so it must be running before core is retried.
        if compose_up(["postgres", "keycloak", "ai-engine"], "--wait"):
            raise MigrationBlocked(failure)
        if compose_up(["frontend", "core"]):
            raise MigrationBlocked(failure)
        deadline = time.monotonic() + 120
        while True:
            states = _target_running_states(record["targetInstallationId"])
            if states.get("frontend") or time.monotonic() > deadline:
                break
            time.sleep(2)
        if not states.get("core") and compose_up(["core"]):
            raise MigrationBlocked(failure)
        # Observed, not assumed: the frontend must publish no host ports and the
        # network must still be the internal recovery topology.
        frontend_published = verify_recovery_frontend_isolation(record["targetInstallationId"])
        verify_recovery_network(
            record["targetInstallationId"],
            _prepared_network_id(root, record["targetInstallationId"]),
            expected_subnet=_prepared_network_subnet(root, record["targetInstallationId"]),
        )
        advance_operation_record(root, record, "TARGET_STARTED")
        return {
            "result": "RECOVERY_SAFE_TARGET_STARTED",
            "operationId": operation_id,
            "startedServices": ["postgres", "keycloak", "ai-engine", "frontend", "core"],
            "frontendStarted": True,
            "frontendPublishedPorts": frontend_published,
            "recoverySafeMode": True,
            "flyway": "POSSIBLE_REQUIRES_HISTORY_VERIFICATION",
            "writeBoundary": record["writeBoundary"],
        }
    except Exception:
        current = read_operation_record(root)
        if (record is not None and current is not None
                and current["operationId"] == operation_id
                and current["outcome"] == "IN_PROGRESS"
                and current["lastProvenStage"] in {
                    "FLYWAY_POSSIBLE", "TARGET_START_POSSIBLE", "TARGET_STARTED",
                }):
            mark_operation_uncertain(root, current, "INTERRUPTED")
        raise
    finally:
        os.close(lock_fd)


# ---------------------------------------------------------------------------
# Story 0297 bounded operator workflow: preflight -> authorization -> stop ->
# backup/verify -> fresh restore -> Keycloak conversion -> controlled start ->
# Flyway/data validation. Cutover is separately authorized and never opens
# traffic itself.
# ---------------------------------------------------------------------------

EVIDENCE_DIRECTORY = ".historical-evidence"
AUTHORIZATION_PREFIX = "MIGRATE-HISTORICAL"
CUTOVER_PREFIX = "CUTOVER-HISTORICAL"
RELEASE_PREFIX = "RELEASE-HISTORICAL-TARGET"
MIN_TARGET_START_MEMORY_BYTES = 2 * 1024**3
SOURCE_STOP_ORDER = ("frontend", "backend", "ai-engine", "keycloak", "postgres")
PRE_TARGET_WRITE_STAGES = ("AUTHORIZED", "SOURCE_STOPPED", "BACKUP_VERIFIED")
DISPOSITION_EXCLUDE = "EXCLUDE_TARGET_DEFAULT"
# Historical setting -> how the selected standalone release represents it.
#   secret:<name>    exact bytes into the target secret file
#   setting:<name>   exact value into the target .env
#   equal:<value>    identity/data-critical fixed value; source must match
#   fixed:<value>    target release fixes this value; a difference needs a
#                    human disposition accepting the target value
#   optional-secret:<name>  exact bytes into an optional target secret file
#                    (provider credentials); an empty source value maps to
#                    no file
#   topology         replaced by the target's isolated service topology
# Optional .env settings the selected release reads through
# ${KEY:-default} in compose.yaml. config.example stays unchanged (its digest
# is part of the supported upgrade contract), so migration appends absent keys.
# An empty source value cannot be represented when the target default is not
# empty: Compose substitutes the default for an empty .env value.
TARGET_OPTIONAL_SETTING_DEFAULTS = {
    "REPOSITORY_OBSERVATION_ENABLED": "true",
    "RETRIEVAL_BACKFILL_ENABLED": "false",
    "RETRIEVAL_ADR_INDEXING_ENABLED": "false",
    "RETRIEVAL_ADR_ADMIN_TRIGGER_ENABLED": "false",
    "RETRIEVAL_ADR_SEMANTIC_ENABLED": "false",
    "RETRIEVAL_LEXICAL_FULLTEXT_ENABLED": "false",
    "RETRIEVAL_STORY_LEXICAL_ENABLED": "false",
    "RETRIEVAL_EMBEDDING_MODEL": "text-embedding-3-small",
    "RETRIEVAL_EMBEDDING_SPACE_PROVIDER": "",
    "RETRIEVAL_EMBEDDING_SPACE_RESOLVED_MODEL": "",
    "RETRIEVAL_EMBEDDING_SPACE_PROFILE": "",
    "RETRIEVAL_EMBEDDING_QUOTA_PROVIDER": "configured",
    "RETRIEVAL_EMBEDDING_QUOTA_SCOPE": "default",
    "RETRIEVAL_EMBEDDING_QUOTA_AGENT_RESUME_ENABLED": "false",
    "REPOSITORY_CONTEXT_MAX_TOKENS": "6000",
    "REPOSITORY_CONTEXT_DOCUMENT_MAX_CHARS": "4000",
    "REPOSITORY_CONTEXT_DOCUMENT_MAX_TOTAL_CHARS": "12000",
    "AI_ENGINE_READ_TIMEOUT": "5s",
    "DEVICE_BASE_URL": "http://127.0.0.1:65535",
    "KEYCLOAK_MCP_ACTOR_CLIENT_ID": "",
    "KEYCLOAK_MCP_AGENT_PRINCIPAL_ID": "",
    "KEYCLOAK_MCP_AGENT_PROJECTS": "",
    "KEYCLOAK_MCP_CLIENT_DECISION_PROJECTS": "",
    "KEYCLOAK_MCP_PROJECT_ADMINISTRATION_ENABLED": "false",
    "LLM_PROVIDER": "",
    "LLM_MODEL": "gpt-5.6-luna",
    "LLM_MAX_RETRIES": "2",
    "EMBEDDING_PROVIDER": "",
    "ANTHROPIC_WORKSPACE_ID": "",
    "CHATGPT_OAUTH_ENABLED": "false",
    "CHATGPT_REDIRECT_URI": "",
    "CHATGPT_EXT_AGENT_HOST_ID": "",
}
_BACKEND_OPTIONAL_SETTINGS = (
    "REPOSITORY_OBSERVATION_ENABLED", "RETRIEVAL_BACKFILL_ENABLED",
    "RETRIEVAL_ADR_INDEXING_ENABLED", "RETRIEVAL_ADR_ADMIN_TRIGGER_ENABLED",
    "RETRIEVAL_ADR_SEMANTIC_ENABLED", "RETRIEVAL_LEXICAL_FULLTEXT_ENABLED",
    "RETRIEVAL_STORY_LEXICAL_ENABLED",
    "RETRIEVAL_EMBEDDING_MODEL", "RETRIEVAL_EMBEDDING_SPACE_PROVIDER",
    "RETRIEVAL_EMBEDDING_SPACE_RESOLVED_MODEL", "RETRIEVAL_EMBEDDING_SPACE_PROFILE",
    "RETRIEVAL_EMBEDDING_QUOTA_PROVIDER", "RETRIEVAL_EMBEDDING_QUOTA_SCOPE",
    "RETRIEVAL_EMBEDDING_QUOTA_AGENT_RESUME_ENABLED", "REPOSITORY_CONTEXT_MAX_TOKENS",
    "REPOSITORY_CONTEXT_DOCUMENT_MAX_CHARS", "REPOSITORY_CONTEXT_DOCUMENT_MAX_TOTAL_CHARS",
    "AI_ENGINE_READ_TIMEOUT", "DEVICE_BASE_URL", "KEYCLOAK_MCP_ACTOR_CLIENT_ID",
    "KEYCLOAK_MCP_AGENT_PRINCIPAL_ID", "KEYCLOAK_MCP_AGENT_PROJECTS",
    "KEYCLOAK_MCP_CLIENT_DECISION_PROJECTS", "KEYCLOAK_MCP_PROJECT_ADMINISTRATION_ENABLED",
)
_AI_ENGINE_OPTIONAL_SETTINGS = (
    "LLM_PROVIDER", "LLM_MODEL", "LLM_MAX_RETRIES", "EMBEDDING_PROVIDER",
    "ANTHROPIC_WORKSPACE_ID", "CHATGPT_OAUTH_ENABLED", "CHATGPT_REDIRECT_URI",
    "CHATGPT_EXT_AGENT_HOST_ID",
)
TARGET_OPTIONAL_SECRETS = {
    "LLM_API_KEY": "llm-api-key",
    "EMBEDDING_API_KEY": "embedding-api-key",
    "ANTHROPIC_API_KEY": "anthropic-api-key",
    "GEMINI_API_KEY": "gemini-api-key",
    "GOOGLE_API_KEY": "google-api-key",
    "OPENROUTER_API_KEY": "openrouter-api-key",
}
HISTORICAL_CONFIGURATION_POLICY = {
    "backend": {
        "DB_PASSWORD": "secret:devlog-db",
        "DEVLOG_SERVICE_AUTH_SECRET": "secret:devlog-service-auth",
        "KEYCLOAK_ISSUER_URI": "setting:KEYCLOAK_ISSUER_URI",
        "AI_ENGINE_PUBLIC_BASE_URL": "setting:AI_ENGINE_PUBLIC_BASE_URL",
        **{key: f"setting:{key}" for key in _BACKEND_OPTIONAL_SETTINGS},
        "DB_USERNAME": "equal:devlog",
        "KEYCLOAK_AUDIENCE": "equal:devlog-core",
        "COLLECTION_WORKSPACE_ROOT": "equal:/var/lib/devlog-ai/workspaces",
        "SERVER_PORT": "equal:8080",
        "DB_URL": "equal:jdbc:postgresql://postgres:5432/devlog_ai",
        "AI_ENGINE_BASE_URL": "equal:http://ai-engine:8000",
        "SPRING_PROFILES_ACTIVE": "fixed:default",
    },
    "ai-engine": {
        "DEVLOG_CREDENTIAL_ENCRYPTION_KEY": "secret:devlog-credential-encryption",
        "DEVLOG_SERVICE_AUTH_SECRET": "secret:devlog-service-auth",
        "DEVLOG_BINDING_STORE_PATH": "equal:/data/ai-bindings.sqlite3",
        "DEVLOG_CREDENTIAL_STORE_PATH": "equal:/data/ai-credentials.sqlite3",
        # The OAuth store lives in the restored AI Engine volume.
        "CHATGPT_OAUTH_STORE_PATH": "equal:/data/ai-oauth.sqlite3",
        "CORE_BASE_URL": "topology",
        **{key: f"setting:{key}" for key in _AI_ENGINE_OPTIONAL_SETTINGS},
        **{key: f"optional-secret:{name}" for key, name in TARGET_OPTIONAL_SECRETS.items()},
    },
    "keycloak": {
        # Bootstrap admin variables only act on an empty master realm; the
        # imported master realm and its users are preserved instead.
        "KC_BOOTSTRAP_ADMIN_USERNAME": "topology",
        "KC_BOOTSTRAP_ADMIN_PASSWORD": "topology",
        "KC_HOSTNAME": "issuer-origin",
    },
    "postgres": {
        "POSTGRES_DB": "equal:devlog_ai",
        "POSTGRES_USER": "equal:devlog",
        # Used only as the restored cluster's superuser during Keycloak import.
        "POSTGRES_PASSWORD": "topology",
    },
    "frontend": {},
}


def _private_directory(path: Path) -> Path:
    if path.is_symlink():
        raise MigrationBlocked("private evidence path is a symlink")
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.stat(follow_symlinks=False)
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o077):
        raise MigrationBlocked("private evidence directory permissions are unsafe")
    return path


def _evidence_directory(root: Path, operation_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", operation_id):
        raise MigrationBlocked("historical operation identity is invalid")
    return _private_directory(_private_directory(root / EVIDENCE_DIRECTORY) / operation_id)


def write_evidence(root: Path, operation_id: str, name: str, value) -> str:
    """Write redacted evidence once (0600) and return its SHA-256."""
    if not re.fullmatch(r"[a-z0-9-]+\.json", name):
        raise MigrationBlocked("evidence name is invalid")
    path = _evidence_directory(root, operation_id) / name
    payload = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                 | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    return hashlib.sha256(payload).hexdigest()


def write_new_evidence(root: Path, operation_id: str, name: str, value) -> tuple[str, str]:
    """Write-once evidence that never collides with an earlier attempt's record.

    The first attempt keeps the plain name; a later attempt (after an authorized
    reconciliation) gets a numbered name, so no earlier evidence is replaced.
    """
    if not re.fullmatch(r"[a-z0-9-]+\.json", name):
        raise MigrationBlocked("evidence name is invalid")
    directory = _evidence_directory(root, operation_id)
    stem = name[:-len(".json")]
    for attempt in range(1, 100):
        candidate = name if attempt == 1 else f"{stem}-{attempt}.json"
        if (directory / candidate).exists() or (directory / candidate).is_symlink():
            continue
        return candidate, write_evidence(root, operation_id, candidate, value)
    raise MigrationBlocked(f"too many {stem} evidence records; reconcile manually")


def evidence_attempts(root: Path, operation_id: str, name: str) -> list[str]:
    """Names written by write_new_evidence for one record kind, in attempt order."""
    directory = _evidence_directory(root, operation_id)
    stem = name[:-len(".json")]
    found = []
    for attempt in range(1, 100):
        candidate = name if attempt == 1 else f"{stem}-{attempt}.json"
        if (directory / candidate).exists() or (directory / candidate).is_symlink():
            found.append(candidate)
    return found


def read_evidence(root: Path, operation_id: str, name: str):
    path = _evidence_directory(root, operation_id) / name
    info = path.stat(follow_symlinks=False) if path.exists() or path.is_symlink() else None
    if (info is None or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
        raise MigrationBlocked(f"operation evidence {name} is missing or unsafe")
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise MigrationBlocked(f"operation evidence {name} is unreadable") from error


def _maintenance_lock(root: Path, name: str) -> int:
    path = root / "maintenance.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise MigrationBlocked("Story 0296 maintenance locking is unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.acquire(root, timeout=0)


def load_configuration_dispositions(path: Path | None, source_fingerprint_value: str) -> dict:
    """Read human-approved key-name dispositions; values are never accepted."""
    if path is None:
        return {}
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 256 * 1024:
        raise MigrationBlocked("configuration disposition file is missing or unsafe")
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise MigrationBlocked("configuration disposition file is malformed") from error
    if (type(value) is not dict
            or set(value) != {"dispositionVersion", "sourceFingerprint", "dispositions"}
            or value["dispositionVersion"] != 1
            or value["sourceFingerprint"] != source_fingerprint_value
            or type(value["dispositions"]) is not dict):
        raise MigrationBlocked("configuration dispositions do not match this source")
    result = {}
    for service, keys in value["dispositions"].items():
        if service not in REQUIRED_SERVICES or type(keys) is not dict:
            raise MigrationBlocked("configuration disposition service is unknown")
        for key, disposition in keys.items():
            if (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", key)
                    or disposition != DISPOSITION_EXCLUDE):
                raise MigrationBlocked("configuration disposition entry is unsupported")
            result.setdefault(service, {})[key] = disposition
    return result


def representable_setting(value: str) -> bool:
    """A value Compose reads back unchanged from an unquoted .env line."""
    return value.isascii() and all(
        33 <= ord(character) <= 126 and character not in "$'\"#\\`"
        for character in value
    )


CREDENTIAL_KEY_NAMES = {"DEVLOG_CREDENTIAL_ENCRYPTION_KEY"}


def canonical_credential_key(value: str) -> bytes | None:
    """Return the target's standard-Base64 text of the historical 32-byte key.

    The historical AI Engine decodes its key with urlsafe_b64decode, so a key
    may be written in the URL-safe alphabet. A conversion is accepted only when
    it is lossless: exactly 44 characters with one trailing '=', a single
    alphabet (never mixed), and a canonical re-encoding of the decoded 32 bytes
    that equals the translated text (which rules out non-zero padding bits and
    other representations that decode to the same bytes). Returns None otherwise.
    The value is never included in any error text.
    """
    if not value.isascii():
        return None
    if re.fullmatch(r"[A-Za-z0-9+/]{43}=", value):
        standard = value
    elif re.fullmatch(r"[A-Za-z0-9_-]{43}=", value):
        standard = value.translate(str.maketrans("-_", "+/"))
    else:
        return None
    try:
        decoded = base64.b64decode(standard, validate=True)
    except ValueError:
        return None
    if len(decoded) != 32 or base64.b64encode(decoded).decode("ascii") != standard:
        return None
    return standard.encode("ascii")


def credential_key_representable(value: str) -> bool:
    """True when the historical key converts losslessly to the target contract form."""
    return canonical_credential_key(value) is not None


def representable_optional_secret(value: str) -> bool:
    """A credential compose.sh accepts from an optional secret file."""
    return 0 < len(value) <= 4096 and value.isascii() and all(
        33 <= ord(character) <= 126 for character in value
    )


def classify_historical_configuration(inspected: list[dict], image_environment: dict,
                                      dispositions: dict) -> dict:
    """Classify every historical container setting; report key names only."""
    issuer_origin = None
    backend = _inspected_service_environment(inspected, "backend")
    issuer = re.fullmatch(
        r"(https?)://([A-Za-z0-9.-]+(?::[0-9]{1,5})?)(/realms/[A-Za-z0-9._~-]+)",
        backend.get("KEYCLOAK_ISSUER_URI", ""),
    )
    if issuer is not None:
        issuer_origin = f"{issuer.group(1)}://{issuer.group(2)}"
    report = {}
    blocking = []
    used_dispositions = set()
    for service in sorted(REQUIRED_SERVICES):
        environment = _inspected_service_environment(inspected, service)
        defaults = image_environment.get(service)
        if not isinstance(defaults, set):
            raise MigrationBlocked(f"historical {service} image configuration is unavailable")
        policy = HISTORICAL_CONFIGURATION_POLICY[service]
        rows = {}
        for key, value in sorted(environment.items()):
            rule = policy.get(key)
            if f"{key}={value}" in defaults and rule is None:
                rows[key] = "IMAGE_DEFAULT"
            elif rule is None:
                if dispositions.get(service, {}).get(key) == DISPOSITION_EXCLUDE:
                    rows[key] = "EXCLUDED_BY_HUMAN_DISPOSITION"
                    used_dispositions.add((service, key))
                else:
                    rows[key] = "UNSUPPORTED_REQUIRES_DISPOSITION"
                    blocking.append(f"{service}:{key}")
            elif rule.startswith("secret:"):
                if key in CREDENTIAL_KEY_NAMES:
                    if not credential_key_representable(value):
                        rows[key] = "NOT_REPRESENTABLE_IN_TARGET"
                        blocking.append(f"{service}:{key}")
                    elif value != canonical_credential_key(value).decode("ascii"):
                        rows[key] = "MAPPED_SECRET_CANONICAL_EQUIVALENT"
                    else:
                        rows[key] = "MAPPED_SECRET_EXACT_BYTES"
                else:
                    rows[key] = "MAPPED_SECRET_EXACT_BYTES"
            elif rule.startswith("optional-secret:"):
                if value == "":
                    rows[key] = "EQUALS_TARGET_CONTRACT"
                elif not representable_optional_secret(value):
                    rows[key] = "NOT_REPRESENTABLE_IN_TARGET"
                    blocking.append(f"{service}:{key}")
                else:
                    rows[key] = "MAPPED_SECRET_EXACT_BYTES"
            elif rule.startswith("setting:"):
                default = TARGET_OPTIONAL_SETTING_DEFAULTS.get(rule.split(":", 1)[1])
                if not representable_setting(value):
                    rows[key] = "NOT_REPRESENTABLE_IN_TARGET"
                    blocking.append(f"{service}:{key}")
                elif value == "" and default:
                    if dispositions.get(service, {}).get(key) == DISPOSITION_EXCLUDE:
                        rows[key] = "TARGET_VALUE_ACCEPTED_BY_HUMAN_DISPOSITION"
                        used_dispositions.add((service, key))
                    else:
                        rows[key] = "NOT_REPRESENTABLE_IN_TARGET"
                        blocking.append(f"{service}:{key}")
                else:
                    rows[key] = "MAPPED_SETTING_EXACT_VALUE"
            elif rule == "topology":
                rows[key] = "REPLACED_BY_TARGET_TOPOLOGY"
            elif rule == "issuer-origin":
                if issuer_origin is None or value != issuer_origin:
                    rows[key] = "CONFLICTS_WITH_ISSUER"
                    blocking.append(f"{service}:{key}")
                else:
                    rows[key] = "EQUALS_MAPPED_ISSUER_ORIGIN"
            elif value == rule.split(":", 1)[1]:
                rows[key] = "EQUALS_TARGET_CONTRACT"
            elif (rule.startswith("fixed:")
                  and dispositions.get(service, {}).get(key) == DISPOSITION_EXCLUDE):
                rows[key] = "TARGET_VALUE_ACCEPTED_BY_HUMAN_DISPOSITION"
                used_dispositions.add((service, key))
            else:
                rows[key] = "DIFFERS_FROM_TARGET_CONTRACT"
                blocking.append(f"{service}:{key}")
        report[service] = rows
    stale = sorted(
        f"{service}:{key}" for service, keys in dispositions.items() for key in keys
        if (service, key) not in used_dispositions
    )
    if issuer is None:
        blocking.append("backend:KEYCLOAK_ISSUER_URI")
    return {
        "result": "CONFIGURATION_RECONCILED" if not blocking and not stale else "BLOCKED",
        "classification": report,
        "blockingKeys": sorted(set(blocking)),
        "staleDispositions": stale,
        "valuesReported": False,
    }


def _image_environment(image_id: str) -> set[str]:
    try:
        result = subprocess.run(
            ["docker", "image", "inspect", "--format", "{{json .Config.Env}}", image_id],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        values = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, UnicodeError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("historical image configuration cannot be inspected") from error
    if values is None:
        values = []
    if not isinstance(values, list) or not all(isinstance(item, str) for item in values):
        raise MigrationBlocked("historical image configuration is malformed")
    return set(values)


def _prepared_network_id(root: Path, installation_id: str) -> str:
    """Network identity recorded by bootstrap preparation, which must still be verified."""
    try:
        record = json.loads(
            (root / ".target-preparation.json").read_text(encoding="utf-8"),
            object_pairs_hook=_unique_pairs,
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise MigrationBlocked("target preparation record is unreadable") from error
    network = record.get("network") if type(record) is dict else None
    if (type(network) is not dict or record.get("installationId") != installation_id
            or network.get("name") != f"{installation_id}_default"
            or network.get("internal") is not True
            or not isinstance(network.get("id"), str)):
        raise MigrationBlocked("target preparation record does not describe a recovery network")
    return network["id"]


def _prepared_network_subnet(root: Path, installation_id: str) -> str:
    """Return the exact installation-owned /28 selected before target creation."""
    try:
        record = json.loads(
            (root / ".target-preparation.json").read_text(encoding="utf-8"),
            object_pairs_hook=_unique_pairs,
        )
        network = record["network"]
        subnet = ipaddress.ip_network(network["subnet"], strict=True)
        allowed = ipaddress.ip_network("10.253.240.0/20")
        if (record.get("installationId") != installation_id
                or network.get("name") != f"{installation_id}_default"
                or network.get("internal") is not True
                or subnet.version != 4 or subnet.prefixlen != 28
                or not subnet.subnet_of(allowed)):
            raise ValueError
        return str(subnet)
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        raise MigrationBlocked("target preparation has no valid installation-owned subnet") from error


def verify_recovery_network(installation_id: str, network_id, *,
                            require_empty: bool = False, expected_subnet: str | None = None) -> None:
    """Fail closed unless the target network has the recovery topology, observed in Docker.

    Recovery topology is an internal bridge network created by bootstrap during
    preparation. Compose reuses an existing network without applying override
    changes, so the internal property is verified here, never assumed.

    The normal operational topology is a different lifecycle (non-internal, with
    published frontend ports). Moving to it is a cutover step that must replace
    this network only after verified zero containers; this function never
    deletes or recreates a network.
    """
    name = f"{installation_id}_default"
    try:
        inspected = subprocess.run(
            ["docker", "network", "inspect", "--format", "{{json .}}", name],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        row = json.loads(inspected.stdout) if inspected.returncode == 0 else None
    except (OSError, UnicodeError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("target recovery network cannot be verified") from error
    if type(row) is not dict:
        raise MigrationBlocked("target recovery network cannot be verified")
    labels = row.get("Labels") or {}
    configured = (row.get("IPAM") or {}).get("Config") or []
    actual_subnets = {item.get("Subnet") for item in configured if isinstance(item, dict)}
    if (type(row) is not dict or not isinstance(network_id, str)
            or row.get("Id") != network_id
            or row.get("Internal") is not True
            or row.get("Driver") != "bridge"
            or (expected_subnet is not None and actual_subnets != {expected_subnet})
            or labels.get("com.docker.compose.project") != installation_id
            or labels.get("com.docker.compose.network") != "default"):
        raise MigrationBlocked(
            "target network does not match the required internal recovery topology",
        )
    if require_empty and row.get("Containers"):
        raise MigrationBlocked("prepared target network identity changed or is in use")


def verify_recovery_frontend_isolation(installation_id: str) -> list:
    """Fail closed unless the running frontend publishes no host ports.

    Returns the observed host bindings, which must be empty in recovery mode.
    """
    try:
        listed = subprocess.run(
            ["docker", "container", "ls", "--quiet", "--filter",
             f"label=com.docker.compose.project={installation_id}",
             "--filter", "label=com.docker.compose.service=frontend"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        ids = listed.stdout.decode("ascii", "strict").split() if listed.returncode == 0 else None
        if ids is None or len(ids) != 1:
            raise MigrationBlocked("target frontend must be exactly one running container")
        inspected = subprocess.run(
            ["docker", "container", "inspect", ids[0]],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        rows = json.loads(inspected.stdout) if inspected.returncode == 0 else None
    except (OSError, UnicodeError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("target frontend isolation cannot be verified") from error
    if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
        raise MigrationBlocked("target frontend isolation cannot be verified")
    row = rows[0]
    published = []
    for port, bindings in ((row.get("NetworkSettings") or {}).get("Ports") or {}).items():
        for binding in bindings or []:
            published.append({"port": port, "hostPort": binding.get("HostPort")})
    if (published or (row.get("HostConfig") or {}).get("PortBindings")
            or row.get("State", {}).get("Running") is not True):
        raise MigrationBlocked("target frontend publishes host ports or is not running in recovery mode")
    return published


def verify_prepared_target_storage(root: Path, installation_id: str,
                                   manifest_sha256: str, helper_image: str) -> dict:
    """Prove Story 0297 preparation-only storage exists, is labelled and empty."""
    path = root / ".target-preparation.json"
    if path.is_symlink() or not path.is_file():
        raise MigrationBlocked("target was not prepared with install --prepare-only")
    info = path.stat(follow_symlinks=False)
    if (info.st_nlink != 1 or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o077):
        raise MigrationBlocked("target preparation record permissions are unsafe")
    try:
        record = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise MigrationBlocked("target preparation record is unreadable") from error
    if (type(record) is not dict or record.get("recordVersion") != 1
            or record.get("installationId") != installation_id
            or record.get("manifestSha256") != manifest_sha256
            or record.get("state") != "EMPTY_STORAGE_PREPARED"
            or record.get("applicationServicesStarted") is not False
            or record.get("flywayExecuted") is not False
            or set(record.get("volumes") or {}) != set(TARGET_PERSISTENT_VOLUMES)):
        raise MigrationBlocked("target preparation record does not prove fresh empty storage")
    network = record.get("network") or {}
    if (network.get("internal") is not True
            or network.get("name") != f"{installation_id}_default"):
        raise MigrationBlocked("prepared target network was not created with the recovery topology")
    verify_recovery_network(installation_id, network.get("id"), require_empty=True,
                            expected_subnet=_prepared_network_subnet(root, installation_id))
    for logical in TARGET_PERSISTENT_VOLUMES:
        volume = record["volumes"][logical]
        name = f"{installation_id}_{logical}"
        if volume.get("name") != name or volume.get("state") != "EMPTY_CREATED":
            raise MigrationBlocked("prepared target volume record is inconsistent")
        try:
            listed = subprocess.run(
                ["docker", "volume", "inspect", "--format", "{{json .Labels}}", name],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
            )
            labels = json.loads(listed.stdout) if listed.returncode == 0 else None
            content = subprocess.run(
                ["docker", "run", "--pull=never", "--rm", "--network", "none",
                 "--mount", f"type=volume,source={name},target=/v,readonly",
                 "--entrypoint", "find", helper_image, "/v", "-mindepth", "1",
                 "-maxdepth", "1", "-print", "-quit"],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=120, check=False,
            )
        except (OSError, UnicodeError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
            raise MigrationBlocked("prepared target volume cannot be verified") from error
        if (type(labels) is not dict
                or labels.get("com.docker.compose.project") != installation_id
                or labels.get("com.docker.compose.volume") != logical):
            raise MigrationBlocked("prepared target volume identity changed")
        if content.returncode or content.stdout.strip():
            raise MigrationBlocked("prepared target volume is not empty; refusing overwrite")
    return {"networkId": network["id"], "emptyVolumes": sorted(TARGET_PERSISTENT_VOLUMES)}


def _memory_available_bytes() -> int:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    raise MigrationBlocked("host memory headroom cannot be verified")


STOPPED_SOURCE_CHECKS = (
    "postgres-control-data-clean-shutdown",
    "postgres-volume-stream-structure-and-hash",
    "volume-stream-encryption-and-reverification",
    "ai-store-validation-after-stop",
    "exact-capacity-after-quiescence",
    "keycloak-stopped-data-export",
    "stopped-source-verification",
)


def _verify_image_identity(image_id: str, label: str) -> None:
    try:
        listed = subprocess.run(
            ["docker", "image", "inspect", "--format", "{{.Id}}", image_id],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked(f"{label} image cannot be verified") from error
    if listed.returncode or listed.stdout.decode("ascii", "ignore").strip() != image_id:
        raise MigrationBlocked(f"{label} image content identity changed")


def _check_backup_destination_location(destination: Path, descriptor_path: Path) -> None:
    if (destination.exists() or destination.is_symlink()
            or not destination.parent.is_dir()
            or destination == descriptor_path):
        raise MigrationBlocked("historical backup output must be a new path outside its source descriptor")
    parent = destination.parent.resolve(strict=True)
    if parent != destination.parent:
        raise MigrationBlocked("historical backup parent path must be canonical")
    parent_stat = parent.stat()
    if (not stat.S_ISDIR(parent_stat.st_mode)
            or parent_stat.st_uid not in {0, os.geteuid()}
            or parent_stat.st_mode & 0o022):
        raise MigrationBlocked("historical backup parent must be trusted and not group/world writable")
    if not Path("/dev/shm").is_dir():
        raise MigrationBlocked("memory-backed recovery-key staging is unavailable")


def _check_destination_outside_sources(destination: Path, descriptor: dict) -> None:
    destination_resolved = destination.resolve(strict=False)
    source_roots = {
        Path(component["composeWorkingDirectory"]).resolve(strict=False)
        for component in descriptor["components"].values()
        if component["composeWorkingDirectory"]
    }
    source_roots.update(
        Path(mount["source"]).resolve(strict=False)
        for component in descriptor["components"].values()
        for mount in component["mounts"]
        if mount["type"] == "bind" and mount["source"]
        and Path(mount["source"]).is_dir()
    )
    if any(destination_resolved == root or root in destination_resolved.parents
           for root in source_roots):
        raise MigrationBlocked("historical backup destination must be outside source inputs")


def _ai_volume(descriptor: dict) -> dict:
    mounts = [
        mount for mount in descriptor["components"]["ai-engine"]["mounts"]
        if mount["destination"] == PERSISTENT_TARGETS["ai-engine"]
    ]
    if len(mounts) != 1 or mounts[0]["type"] != "volume":
        raise MigrationBlocked("historical AI Engine volume is missing or ambiguous")
    return mounts[0]


def _verify_ai_store(descriptor: dict, key_text: str) -> None:
    recovery = _recovery_module()
    ai_image_id = descriptor["components"]["ai-engine"]["imageId"]
    volume = _ai_volume(descriptor)
    with _locked_secret_file(key_text.encode("ascii")) as key_stage:
        _verify_image_identity(ai_image_id, "source AI Engine")
        recovery.validate_ai_volume(volume["name"], ai_image_id, key_stage)


def _recipient_consistency(root: Path, identity: Path) -> None:
    recovery = _recovery_module()
    configured = recovery.parse_recipient(root / ".env")
    with recovery.secure_identity(identity) as (_, _, derived):
        if derived != configured:
            raise MigrationBlocked("BACKUP_AGE_RECIPIENT does not match the recovery identity")


def _capacity_estimate(descriptor: dict, helper_image: str, destination: Path) -> None:
    recovery = _recovery_module()
    total = 0
    for service, mount_destination in sorted(PERSISTENT_TARGETS.items()):
        matches = [
            mount for mount in descriptor["components"][service]["mounts"]
            if mount["destination"] == mount_destination
        ]
        if len(matches) != 1 or matches[0]["type"] != "volume":
            raise MigrationBlocked("historical authoritative volume is missing or ambiguous")
        total += recovery.volume_size(matches[0]["name"], helper_image)
    if total > MAX_HISTORICAL_BACKUP_BYTES:
        raise MigrationBlocked("historical backup exceeds the bounded source capture size")
    required = int(total * 1.05) + 16 * 1024 * 1024
    stats = os.statvfs(destination.parent)
    if stats.f_bavail * stats.f_frsize < required:
        raise MigrationBlocked("insufficient backup destination capacity before encryption")


def backup_prerequisites_before_shutdown(root: Path, descriptor: dict, descriptor_path: Path,
                                         inspected: list[dict], identity: Path | None,
                                         backup_output: Path | None) -> dict:
    """Run every non-mutating backup prerequisite that is safe before shutdown.

    Each check is VERIFIED_BEFORE_SHUTDOWN, BLOCKED, or UNKNOWN (not supplied). Checks
    that only mean something for a stopped source are listed separately.
    """
    states: dict[str, str] = {}
    blockers: list[dict] = []

    def run(name: str, action) -> None:
        try:
            action()
            states[name] = "VERIFIED_BEFORE_SHUTDOWN"
        except Exception as error:
            states[name] = "BLOCKED"
            blockers.append({"check": name, "detail": _failure_detail(error)})

    helper_image = descriptor["components"]["postgres"]["imageId"]
    run("helper-image-identity", lambda: _verify_image_identity(
        helper_image, "source PostgreSQL helper"))
    key_text = None

    def credential() -> None:
        nonlocal key_text
        key_text, _ = _credential_key_from_inspect(inspected)

    run("credential-key-material", credential)
    if key_text is not None:
        run("ai-store-validation-live", lambda: _verify_ai_store(descriptor, key_text))
    else:
        states["ai-store-validation-live"] = "BLOCKED"
        blockers.append({"check": "ai-store-validation-live",
                         "detail": "credential key material is unavailable"})
    if identity is None:
        states["recovery-recipient-consistency"] = "UNKNOWN"
        blockers.append({"check": "recovery-recipient-consistency",
                         "detail": "recovery identity was not supplied"})
    else:
        run("recovery-recipient-consistency", lambda: _recipient_consistency(root, identity))
    if backup_output is None:
        for name in ("backup-destination-location", "backup-destination-outside-sources",
                     "capacity-estimate"):
            states[name] = "UNKNOWN"
        blockers.append({"check": "backup-destination-location",
                         "detail": "backup output path was not supplied"})
    else:
        run("backup-destination-location", lambda: _check_backup_destination_location(
            backup_output, descriptor_path))
        run("backup-destination-outside-sources", lambda: _check_destination_outside_sources(
            backup_output, descriptor))
        run("capacity-estimate", lambda: _capacity_estimate(
            descriptor, helper_image, backup_output))
    return {"states": dict(sorted(states.items())), "blockers": blockers}


TARGET_PUBLISHED_PORT = re.compile(r"127\.0\.0\.1:\$\{([A-Z_]+_PORT)\}")


def classify_host_port_overlap(target_ports: dict[str, int], source_ports: set[int],
                               listening: set[int]) -> dict:
    """Classify each host port the target will publish.

    SEQUENTIAL_SOURCE_REUSE: held by the historical source, which the migration
    stops before any target start, so the port is released in sequence.
    BLOCKED_LISTENER: held by a listener that is not the historical source.
    """
    entries = []
    for setting in sorted(target_ports):
        port = target_ports[setting]
        if port in source_ports:
            state = "SEQUENTIAL_SOURCE_REUSE"
        elif port in listening:
            state = "BLOCKED_LISTENER"
        else:
            state = "FREE"
        entries.append({"setting": setting, "port": port, "state": state})
    blocked = any(entry["state"] == "BLOCKED_LISTENER" for entry in entries)
    return {
        "entries": entries,
        "result": "HOST_PORTS_BLOCKED" if blocked else "HOST_PORTS_AVAILABLE",
    }


def listening_tcp_ports(proc_net: Path = Path("/proc/net")) -> set[int]:
    """Read-only inventory of IPv4 and IPv6 TCP listeners (state 0A)."""
    ports: set[int] = set()
    for name in ("tcp", "tcp6"):
        try:
            lines = (proc_net / name).read_text(encoding="ascii").splitlines()[1:]
        except (OSError, UnicodeError) as error:
            raise MigrationBlocked("host listening ports cannot be inspected") from error
        for line in lines:
            fields = line.split()
            if len(fields) > 3 and fields[3] == "0A":
                ports.add(int(fields[1].rsplit(":", 1)[1], 16))
    return ports


def target_published_ports(root: Path, values: dict[str, str]) -> dict[str, int]:
    """Host ports the target Compose file publishes on loopback, from its settings."""
    text = (root / "compose.yaml").read_text(encoding="utf-8")
    ports: dict[str, int] = {}
    for setting in TARGET_PUBLISHED_PORT.findall(text):
        if setting not in values or not values[setting].isdigit():
            raise MigrationBlocked(f"target published port setting {setting} is missing or invalid")
        ports[setting] = int(values[setting])
    return ports


def _inspected_container_name(inspected: list[dict], service: str) -> str:
    matches = [
        row for row in inspected
        if (row.get("Config", {}).get("Labels") or {}).get(
            "com.docker.compose.service") == service
    ]
    if len(matches) != 1 or not isinstance(matches[0].get("Name"), str):
        raise MigrationBlocked(f"historical {service} container is missing or ambiguous")
    name = matches[0]["Name"].lstrip("/")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", name):
        raise MigrationBlocked(f"historical {service} container name is unsupported")
    return name


def source_collation_assessment(inspected: list[dict]) -> dict:
    """Read-only preventive collation assessment of the running historical source.

    Nothing is created or refreshed on the source. Its btree indexes are verified
    after the restore, on the restored data. A failure to inspect is a blocked
    state, never compatibility.
    """
    try:
        environment = _inspected_service_environment(inspected, "postgres")
        container = _inspected_container_name(inspected, "postgres")
        username = environment.get("POSTGRES_USER", "")
        password = environment.get("POSTGRES_PASSWORD", "")
        return assess_collation_compatibility(
            lambda database, sql: _psql(container, username, password, database, sql),
        )
    except MigrationBlocked as error:
        return {"result": "COLLATION_BLOCKED", "blocking": ["inspection"],
                "detail": _failure_detail(error), "postRestoreVerification": [],
                "databases": {}}


def historical_preflight(descriptor_path: Path, target_root: Path, manifest_sha256: str,
                         dispositions_path: Path | None, *, identity: Path | None = None,
                         backup_output: Path | None = None) -> dict:
    """Read-only preflight whose redacted digest the operator must authorize."""
    recovery = _recovery_module()
    recovery.age_binary()
    descriptor = read_descriptor(descriptor_path)
    inspected = docker_inspect(project=descriptor["project"])
    observed = descriptor_from_inspect(inspected, project=descriptor["project"], retained=descriptor)
    if observed["sourceFingerprint"] != descriptor["sourceFingerprint"]:
        raise MigrationBlocked("historical source identity changed since inventory")
    root = target_root.resolve(strict=True)
    installation_id, values = _target_installation(root, manifest_sha256)
    _require_maintenance_compose_profile(root, manifest_sha256)
    _verify_local_digest_images(
        values, ("POSTGRES_IMAGE", "KEYCLOAK_IMAGE", "AI_ENGINE_IMAGE", "CORE_IMAGE"),
    )
    existing = read_operation_record(root)
    if existing is not None and existing["outcome"] != "FAILED_PRE_MUTATION":
        raise MigrationBlocked("an unresolved migration journal requires read-only reconciliation")
    storage = verify_prepared_target_storage(
        root, installation_id, manifest_sha256, values["POSTGRES_IMAGE"],
    )
    image_environment = {
        service: _image_environment(component["imageId"])
        for service, component in descriptor["components"].items()
    }
    dispositions = load_configuration_dispositions(
        dispositions_path, descriptor["sourceFingerprint"],
    )
    configuration = classify_historical_configuration(
        inspected, image_environment, dispositions,
    )
    _credential_key_from_inspect(inspected)
    keycloak_source = keycloak_image_version(descriptor["components"]["keycloak"]["imageId"])
    keycloak_target = keycloak_image_version(values["KEYCLOAK_IMAGE"])
    prerequisites = backup_prerequisites_before_shutdown(
        root, descriptor, descriptor_path, inspected, identity, backup_output,
    )
    collation = source_collation_assessment(inspected)
    try:
        tooling = tooling_identity(root, manifest_sha256)
    except MigrationBlocked as error:
        tooling = {"reconciled": False, "toolingSha256": None, "blocker": _failure_detail(error)}
    report = {
        "sourceKind": "historical-compose",
        "sourceFingerprint": descriptor["sourceFingerprint"],
        "supportedUpdaterInput": False,
        "targetInstallationId": installation_id,
        "targetManifestSha256": manifest_sha256,
        "targetStorage": storage,
        "configuration": configuration,
        "backupPrerequisites": prerequisites["states"],
        "stoppedSourceChecks": {name: "REQUIRES_STOPPED_SOURCE" for name in STOPPED_SOURCE_CHECKS},
        "toolingReconciled": tooling["reconciled"],
        "toolingSha256": tooling["toolingSha256"],
        "keycloak": {
            "sourceVersion": keycloak_source, "targetVersion": keycloak_target,
            "semanticProfile": keycloak_semantic_profile(keycloak_source, keycloak_target),
        },
        "collationCompatibility": collation,
        "secretValuesReported": False,
    }
    host_ports = classify_host_port_overlap(
        target_published_ports(root, values),
        {int(port["hostPort"]) for component in descriptor["components"].values()
         for port in component.get("ports", []) if str(port.get("hostPort", "")).isdigit()},
        listening_tcp_ports(),
    )
    report["hostPorts"] = host_ports
    digest = hashlib.sha256(canonical_bytes(report)).hexdigest()
    prerequisites_blocked = any(state != "VERIFIED_BEFORE_SHUTDOWN"
                                for state in prerequisites["states"].values())
    blocked = (configuration["result"] != "CONFIGURATION_RECONCILED"
               or prerequisites_blocked or not tooling["reconciled"]
               or host_ports["result"] != "HOST_PORTS_AVAILABLE"
               or collation["result"] != "COLLATION_RECONCILED")
    return {
        **report,
        "stoppedSourceChecksPassed": False,
        "prerequisiteBlockers": prerequisites["blockers"]
        + ([{"check": "tooling", "detail": tooling["blocker"]}] if "blocker" in tooling else [])
        + ([{"check": "host-port-availability",
             "detail": "a target host port is held by a listener that is not the historical source"}]
           if host_ports["result"] != "HOST_PORTS_AVAILABLE" else [])
        + ([{"check": "collation-compatibility",
             "detail": collation.get("detail") or (
                 "blocking databases: " + ", ".join(collation["blocking"]))}]
           if collation["result"] != "COLLATION_RECONCILED" else []),
        "toolingIdentity": tooling,
        "result": "PREFLIGHT_BLOCKED" if blocked else "PREFLIGHT_READY",
        "preflightSha256": digest,
        "authorizationStatement": None if blocked else (
            f"{AUTHORIZATION_PREFIX} source={descriptor['sourceFingerprint']} "
            f"target={installation_id} release={manifest_sha256} preflight={digest}"
        ),
        "hostMemoryAvailableBytes": _memory_available_bytes(),
        "mutated": False,
    }


def configure_backup_recipient(root: Path, identity: Path, *, write: bool) -> dict:
    """Derive the public recipient from the recovery identity and bind it into target .env.

    Only the public recipient is returned or written; the identity is never printed.
    Without write=True the command only reports consistency.
    """
    recovery = _recovery_module()
    env_path = root / ".env"
    with recovery.secure_identity(identity) as (_, _, derived):
        public_recipient = derived
    if not re.fullmatch(r"age1[0-9a-z]{20,}", public_recipient):
        raise MigrationBlocked("recovery identity did not produce a valid age recipient")
    configured = recovery.env_values(env_path).get("BACKUP_AGE_RECIPIENT", "").strip()
    if configured == public_recipient:
        return {"result": "RECIPIENT_CONSISTENT", "written": False, "recipient": public_recipient}
    if configured:
        raise MigrationBlocked(
            "BACKUP_AGE_RECIPIENT is already set to a different recipient; refusing to replace it"
        )
    if not write:
        return {"result": "RECIPIENT_NOT_CONFIGURED", "written": False, "recipient": public_recipient}
    _replace_env_value(env_path, "BACKUP_AGE_RECIPIENT", public_recipient)
    if recovery.parse_recipient(env_path) != public_recipient:
        raise MigrationBlocked("BACKUP_AGE_RECIPIENT was not written consistently")
    return {"result": "RECIPIENT_CONFIGURED", "written": True, "recipient": public_recipient}


def _replace_env_value(path: Path, key: str, value: str) -> None:
    """Atomically set one KEY=value line in a private env file, keeping every other line."""
    if path.is_symlink() or not path.is_file():
        raise MigrationBlocked("target environment file is missing or unsafe")
    lines = path.read_text(encoding="utf-8").splitlines()
    matches = [index for index, line in enumerate(lines) if line.split("=", 1)[0] == key]
    if len(matches) > 1:
        raise MigrationBlocked(f"{key} appears more than once in the target environment file")
    if matches:
        lines[matches[0]] = f"{key}={value}"
    else:
        lines.append(f"{key}={value}")
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.partial")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                 | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def authorize_historical_operation(descriptor_path: Path, target_root: Path,
                                   manifest_sha256: str, dispositions_path: Path | None,
                                   statement: str, *, identity: Path | None = None,
                                   backup_output: Path | None = None) -> dict:
    """Bind source, target, release, reviewed preflight and backup set before mutation."""
    preflight = historical_preflight(
        descriptor_path, target_root, manifest_sha256, dispositions_path,
        identity=identity, backup_output=backup_output,
    )
    if preflight["result"] != "PREFLIGHT_READY":
        raise MigrationBlocked(
            "preflight is blocked; unresolved configuration keys="
            + json.dumps(preflight["configuration"]["blockingKeys"][:60])
        )
    if statement != preflight["authorizationStatement"]:
        raise MigrationBlocked(
            "operation authorization does not match the current reviewed preflight; nothing was changed"
        )
    root = target_root.resolve(strict=True)
    lock_fd = _maintenance_lock(root, "devlog_story0297_authorize_maintenance")
    try:
        record = new_operation_record(
            root, preflight["sourceFingerprint"], str(uuid.uuid4()), manifest_sha256,
        )
        descriptor = read_descriptor(descriptor_path)
        write_evidence(root, record["operationId"], "source-descriptor.json", descriptor)
        write_evidence(root, record["operationId"], "preflight.json", preflight)
        write_evidence(root, record["operationId"], "tooling.json",
                       tooling_identity(root, manifest_sha256))
        return {
            "result": "OPERATION_AUTHORIZED",
            "operationId": record["operationId"],
            "backupSetId": record["backupSetId"],
            "preflightSha256": preflight["preflightSha256"],
        }
    finally:
        os.close(lock_fd)


def _require_stage(root: Path, operation_id: str, stage: str) -> dict:
    record = read_operation_record(root)
    if (record is None or record["operationId"] != operation_id
            or record["lastProvenStage"] != stage or record["outcome"] != "IN_PROGRESS"):
        raise MigrationBlocked(f"operation is not at the proven {stage} stage")
    return record


def record_pre_mutation_failure(target_root: Path, operation_id: str,
                                statement: str | None = None) -> dict:
    """Close an operation that provably never wrote target storage; never retries."""
    root = target_root.resolve(strict=True)
    lock_fd = _maintenance_lock(root, "devlog_story0297_abandon_maintenance")
    try:
        record = read_operation_record(root)
        if (record is None or record["operationId"] != operation_id
                or record["lastProvenStage"] not in PRE_TARGET_WRITE_STAGES
                or record["writeBoundary"] != "NONE"
                or record["migration"] != "NOT_ATTEMPTED"
                or record["outcome"] in {"SUCCEEDED", "FAILED_PRE_MUTATION"}):
            raise MigrationBlocked("operation may have written target storage; read-only reconciliation is required")
        if statement is not None and statement != f"ABANDON-PRE-MUTATION operation={operation_id}":
            raise MigrationBlocked("pre-mutation closure was not explicitly confirmed")
        installation_id, values = _target_installation(root, record["targetManifestSha256"])
        verify_prepared_target_storage(
            root, installation_id, record["targetManifestSha256"], values["POSTGRES_IMAGE"],
        )
        record["outcome"] = "FAILED_PRE_MUTATION"
        write_operation_record(root, record)
        return {
            "result": "OPERATION_CLOSED_BEFORE_TARGET_WRITE",
            "operationId": operation_id,
            "lastProvenStage": record["lastProvenStage"],
            "targetStorageVerifiedEmpty": True,
            "historicalSourceRestartedByHelper": False,
            "backupDeleted": False,
        }
    finally:
        os.close(lock_fd)


def stop_historical_source(target_root: Path, operation_id: str) -> dict:
    """Stop (never remove) exactly the authorized historical containers."""
    root = target_root.resolve(strict=True)
    lock_fd = _maintenance_lock(root, "devlog_story0297_stop_maintenance")
    try:
        record = _require_stage(root, operation_id, "AUTHORIZED")
        descriptor = validate_descriptor(read_evidence(root, operation_id, "source-descriptor.json"))
        if descriptor["sourceFingerprint"] != record["sourceFingerprint"]:
            raise MigrationBlocked("authorized source descriptor does not match the journal")
        observed = collect_descriptor(retained=descriptor)
        if observed["sourceFingerprint"] != record["sourceFingerprint"]:
            raise MigrationBlocked("historical source identity changed since authorization")
        for service in SOURCE_STOP_ORDER:
            container = descriptor["components"][service]["containerId"]
            try:
                stopped = subprocess.run(
                    ["docker", "stop", "--time", "120", container],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, timeout=180, check=False,
                )
            except (OSError, subprocess.TimeoutExpired) as error:
                raise MigrationBlocked(f"historical {service} stop did not complete") from error
            if stopped.returncode:
                raise MigrationBlocked(f"historical {service} stop failed")
        observed = collect_descriptor(retained=descriptor)
        verify_stopped(descriptor, observed)
        verify_no_external_mount_users(observed, running_container_inspect())
        keycloak = inspect_stopped_keycloak_data(
            observed["components"]["keycloak"]["containerId"],
        )
        # Anchor for Keycloak token safety: taken only after the stop is
        # verified, so it is never earlier than the end of token issuance.
        advance_operation_record(
            root, record, "SOURCE_STOPPED",
            evidence={"sourceStoppedAt": math.ceil(time.time())},
        )
        return {
            "result": "SOURCE_STOPPED_IDENTITY_MATCHED",
            "operationId": operation_id,
            "stoppedServices": list(SOURCE_STOP_ORDER),
            "containersRemoved": False,
            "keycloakData": keycloak,
        }
    finally:
        os.close(lock_fd)


def backup_for_operation(target_root: Path, operation_id: str, output: Path,
                         identity: Path) -> dict:
    """Capture the journal-bound backup set, then fully re-verify the published file."""
    root = target_root.resolve(strict=True)
    record = _require_stage(root, operation_id, "SOURCE_STOPPED")
    evidence = _evidence_directory(root, operation_id) / "source-descriptor.json"
    result = backup_historical(argparse.Namespace(
        descriptor=evidence, output=output, identity=identity, docker="docker",
        backup_set_id=record["backupSetId"],
    ))
    recovery = _recovery_module()
    with recovery.secure_identity(identity) as (_, staged_identity, recipient):
        manifest = verify_historical_file(output, staged_identity)
    if (manifest["backupSetId"] != record["backupSetId"]
            or manifest["sourceFingerprint"] != record["sourceFingerprint"]
            or manifest["recoveryRecipient"] != recipient):
        raise MigrationBlocked("published backup does not match the authorized operation")
    lock_fd = _maintenance_lock(root, "devlog_story0297_backup_maintenance")
    try:
        record = _require_stage(root, operation_id, "SOURCE_STOPPED")
        write_evidence(root, operation_id, "backup.json", {
            "backupSetId": manifest["backupSetId"],
            "sourceFingerprint": manifest["sourceFingerprint"],
            "encryptedSha256": result["encryptedSha256"],
            "payloads": [
                {key: item[key] for key in ("path", "size", "sha256")}
                for item in manifest["payloads"]
            ],
            "ageVersion": manifest["ageVersion"],
            "recoveryRecipientBound": True,
        })
        advance_operation_record(root, record, "BACKUP_VERIFIED")
    finally:
        os.close(lock_fd)
    return {**result, "operationId": operation_id, "independentlyReverified": True}


_INVENTORY_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_$]{0,62}")


def _psql(container: str, username: str, password: str, database: str,
          sql: str, timeout: int = 900) -> list[str]:
    if (not _INVENTORY_IDENTIFIER.fullmatch(username)
            or not _INVENTORY_IDENTIFIER.fullmatch(database)
            or not password or any(char in password for char in "\x00\n\r")):
        raise MigrationBlocked("target PostgreSQL inventory credentials are invalid")
    command = [
        "docker", "exec", "-i", container, "bash", "-ec",
        'IFS= read -r PGPASSWORD; export PGPASSWORD; '
        'exec psql -X -h 127.0.0.1 -U "$1" -d "$2" -v ON_ERROR_STOP=1 -Atq -F "|"',
        "devlog-inventory", username, database,
    ]
    script = "BEGIN TRANSACTION READ ONLY;\n" + sql + "COMMIT;\n"
    try:
        result = subprocess.run(
            command, input=password.encode("utf-8") + b"\n" + script.encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=timeout, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("target PostgreSQL read-only inventory could not run") from error
    if result.returncode:
        raise MigrationBlocked("target PostgreSQL read-only inventory failed")
    try:
        return [line for line in result.stdout.decode("utf-8").splitlines() if line]
    except UnicodeError as error:
        raise MigrationBlocked("target PostgreSQL inventory output is malformed") from error


def postgres_logical_inventory(container: str, username: str, password: str,
                               database: str = "devlog_ai") -> dict:
    """Row counts and order-independent content digests; no row values leave psql."""
    tables = _psql(container, username, password, database, (
        "SELECT n.nspname, c.relname FROM pg_class c "
        "JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE c.relkind IN ('r','p') AND n.nspname NOT IN ('pg_catalog','information_schema') "
        "AND n.nspname NOT LIKE 'pg\\_toast%' AND n.nspname NOT LIKE 'pg\\_temp%' "
        "ORDER BY 1, 2;\n"
    ))
    names = []
    for line in tables:
        parts = line.split("|")
        if len(parts) != 2 or not all(parts) or any("\x00" in part for part in parts):
            raise MigrationBlocked("target PostgreSQL table inventory is ambiguous")
        names.append((parts[0], parts[1]))
    if len(names) != len(set(names)):
        raise MigrationBlocked("target PostgreSQL table inventory is ambiguous")

    def quote(identifier: str) -> str:
        return '"' + identifier.replace('"', '""') + '"'

    statements = "".join(
        f"SELECT {index}, count(*), coalesce(md5(string_agg(md5(t::text), '' "
        f"ORDER BY md5(t::text))), '') FROM {quote(schema)}.{quote(table)} AS t;\n"
        for index, (schema, table) in enumerate(names)
    )
    extensions = "SELECT 'ext', extname, extversion FROM pg_extension ORDER BY extname;\n"
    rows = _psql(container, username, password, database, statements + extensions,
                 timeout=3600) if names else []
    inventory = {}
    extension_rows = {}
    for line in rows:
        parts = line.split("|")
        if parts[0] == "ext" and len(parts) == 3:
            extension_rows[parts[1]] = parts[2]
            continue
        if (len(parts) != 3 or not parts[0].isdigit() or int(parts[0]) >= len(names)
                or not parts[1].isdigit()
                or not re.fullmatch(r"(?:[0-9a-f]{32})?", parts[2])):
            raise MigrationBlocked("target PostgreSQL logical inventory output is malformed")
        schema, table = names[int(parts[0])]
        inventory[f"{schema}.{table}"] = {"rows": int(parts[1]), "contentMd5": parts[2]}
    if set(inventory) != {f"{schema}.{table}" for schema, table in names}:
        raise MigrationBlocked("target PostgreSQL logical inventory is incomplete")
    return {"database": database, "tables": inventory, "extensions": extension_rows,
            "rowValuesReported": False}


def flyway_history_from_target(container: str, username: str, password: str,
                               database: str = "devlog_ai") -> list[dict]:
    rows = _psql(container, username, password, database, (
        "SELECT coalesce(version, ''), type, coalesce(checksum::text, ''), success::text "
        "FROM flyway_schema_history ORDER BY installed_rank;\n"
    ))
    history = []
    for line in rows:
        parts = line.split("|")
        if len(parts) != 4 or parts[3] not in {"true", "false"}:
            raise MigrationBlocked("target Flyway history output is malformed")
        history.append({
            "version": parts[0] or None,
            "type": parts[1],
            "checksum": int(parts[2]) if re.fullmatch(r"-?[0-9]+", parts[2]) else None,
            "success": parts[3] == "true",
        })
    return history


def target_image_flyway_migrations(core_image: str) -> dict[str, int]:
    """Read V*.sql checksums from the digest-verified target Core JAR itself."""
    import zipfile
    created = subprocess.run(
        ["docker", "create", "--pull=never", "--network", "none", core_image],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=60, check=False,
    )
    container = created.stdout.decode("ascii", "ignore").strip()
    if created.returncode or not re.fullmatch(r"[0-9a-f]{64}", container):
        raise MigrationBlocked("target Core image could not be opened for migration inspection")
    try:
        copied = subprocess.run(
            ["docker", "cp", f"{container}:/app/app.jar", "-"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=300, check=False,
        )
        if copied.returncode or len(copied.stdout) > 1024**3:
            raise MigrationBlocked("target Core application archive is unavailable")
        with tarfile.open(fileobj=io.BytesIO(copied.stdout), mode="r:") as archive:
            member = archive.next()
            if member is None or not member.isfile() or member.name != "app.jar":
                raise MigrationBlocked("target Core application archive is unexpected")
            jar = archive.extractfile(member).read()
        migrations = {}
        with zipfile.ZipFile(io.BytesIO(jar)) as application:
            for name in application.namelist():
                match = re.fullmatch(
                    r"BOOT-INF/classes/db/migration/V([0-9]+(?:\.[0-9]+)*)__[^/]+\.sql", name,
                )
                if match is None:
                    continue
                if match.group(1) in migrations:
                    raise MigrationBlocked("target Core migrations are ambiguous")
                migrations[match.group(1)] = flyway_sql_bytes_checksum(application.read(name))
    except (tarfile.TarError, OSError, KeyError, ValueError) as error:
        raise MigrationBlocked("target Core migration resources are unreadable") from error
    finally:
        subprocess.run(
            ["docker", "rm", container], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=False,
        )
    if not migrations:
        raise MigrationBlocked("target Core image contains no versioned SQL migrations")
    return migrations


def capture_pre_migration_evidence(root: Path, operation_id: str, postgres_container: str,
                                   username: str, password: str, core_image: str) -> dict:
    """Before any Flyway: prove source history and inventory the restored data."""
    migrations = target_image_flyway_migrations(core_image)
    history = flyway_history_from_target(postgres_container, username, password)
    versions = [row["version"] for row in history if row["version"] is not None]
    if not versions:
        raise MigrationBlocked("restored source has no Flyway history")
    latest = max(versions, key=lambda value: tuple(int(part) for part in value.split(".")))
    source_flyway = validate_flyway_history(history, migrations, expected_latest=latest)
    forward = sorted(
        (version for version in migrations
         if tuple(int(p) for p in version.split(".")) > tuple(int(p) for p in latest.split("."))),
        key=lambda value: tuple(int(part) for part in value.split(".")),
    )
    inventory = postgres_logical_inventory(postgres_container, username, password)
    write_evidence(root, operation_id, "pre-migration-postgres.json", inventory)
    evidence = {
        "sourceLatestVersion": latest,
        "sourceHistory": source_flyway,
        "forwardVersions": forward,
        "targetLatestVersion": forward[-1] if forward else latest,
        "migrationChecksumSource": "target-core-image",
        "tableCount": len(inventory["tables"]),
    }
    write_evidence(root, operation_id, "pre-migration-flyway.json", evidence)
    return evidence


def compare_logical_inventories(before: dict, after: dict, forward_versions: list[str]) -> dict:
    """Allow only additive tables declared by the applied V106–V108 migrations."""
    changed = []
    for table, value in sorted(before["tables"].items()):
        observed = after["tables"].get(table)
        if table.endswith(".flyway_schema_history"):
            if observed is None or observed["rows"] != value["rows"] + len(forward_versions):
                changed.append(table)
            continue
        if observed != value:
            changed.append(table)
    added = sorted(set(after["tables"]) - set(before["tables"]))
    migration_tables = {
        "106": {"public.standalone_first_project"},
        "107": {
            "public.project_owner_recoveries",
            "public.project_owner_recovery_changes",
        },
        "108": {
            "public.project_ownership_grants",
            "public.project_ownership_grant_changes",
        },
    }
    allowed_new = set().union(
        *(migration_tables.get(version, set()) for version in forward_versions)
    )
    unexpected = [table for table in added if table not in allowed_new]
    nonempty_new = [table for table in added if after["tables"][table]["rows"] != 0]
    if after.get("extensions") != before.get("extensions"):
        changed.append("<extensions>")
    if changed or unexpected or nonempty_new:
        raise MigrationBlocked(
            "target logical data differs from the restored source; tables="
            + json.dumps((changed + unexpected + nonempty_new)[:60])
        )
    return {
        "result": "LOGICAL_DATA_PRESERVED",
        "comparedTables": len(before["tables"]),
        "addedEmptyTables": added,
        "rowValuesReported": False,
    }


def _target_service_rows(installation_id: str) -> list[dict]:
    try:
        listed = subprocess.run(
            ["docker", "container", "ls", "--all", "--quiet", "--filter",
             f"label=com.docker.compose.project={installation_id}"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        ids = listed.stdout.decode("ascii", "strict").split() if listed.returncode == 0 else None
        if ids is None:
            raise MigrationBlocked("target services cannot be inspected")
        if not ids:
            return []
        inspected = subprocess.run(
            ["docker", "container", "inspect", *ids],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        rows = json.loads(inspected.stdout) if inspected.returncode == 0 else None
    except (OSError, UnicodeError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("target services cannot be inspected") from error
    if not isinstance(rows, list):
        raise MigrationBlocked("target services cannot be inspected")
    return rows


def wait_for_target_health(installation_id: str, timeout_seconds: int = 900,
                           sleep=None, *, operational: bool = False) -> dict:
    import time
    sleep = sleep or time.sleep
    expected = {"postgres", "keycloak", "ai-engine", "core", "frontend"}
    deadline = time.monotonic() + timeout_seconds
    while True:
        rows = _target_service_rows(installation_id)
        services = {}
        for row in rows:
            name = (row.get("Config", {}).get("Labels") or {}).get("com.docker.compose.service")
            if name in services:
                raise MigrationBlocked("target service identity is ambiguous")
            services[name] = row
        if set(services) - expected:
            raise MigrationBlocked("an unexpected target service is present")
        states = {}
        for name, row in services.items():
            state = row.get("State", {})
            health = (state.get("Health") or {}).get("Status")
            if state.get("Running") is not True:
                raise MigrationBlocked(f"target {name} is not running")
            states[name] = health or "running-no-healthcheck"
        if set(services) == expected and all(
                value in {"healthy", "running-no-healthcheck"} for value in states.values()):
            core_env = services["core"].get("Config", {}).get("Env") or []
            safe = "DEVLOG_RECOVERY_SAFE_MODE=true" in core_env
            if operational and safe:
                raise MigrationBlocked("target Core is still in recovery-safe mode")
            if not operational and not safe:
                raise MigrationBlocked("target Core is not running in recovery-safe mode")
            return {
                "services": states,
                "frontendRunning": services["frontend"].get("State", {}).get("Running") is True,
                "recoverySafeMode": safe,
            }
        if any(value == "unhealthy" for value in states.values()) or time.monotonic() > deadline:
            raise MigrationBlocked("target services did not become healthy; reconcile before retry")
        sleep(5)


_identity_spec = importlib.util.spec_from_file_location(
    "devlog_installation_identity", Path(__file__).with_name("installation_identity.py"),
)
if _identity_spec is None or _identity_spec.loader is None:
    raise RuntimeError("verified installation identity helper is unavailable")
installation_identity = importlib.util.module_from_spec(_identity_spec)
_identity_spec.loader.exec_module(installation_identity)


def _establish_target_installation_identity(installation_id: str, postgres_container: str,
                                            bootstrap_password: str) -> dict:
    """Converge the migrated destination's identity and role model (Story 0297). Fails closed on any refusal.

    Historical sources created the application role as superuser, so the restored destination is
    normalized to the least-privilege role model here, before FLYWAY_VERIFIED is accepted."""
    try:
        installation_identity.verify_container_identity(installation_id, installation_identity.ISSUER)
        run_sql = installation_identity.psql_runner(None, postgres_container, bootstrap_password)
        outcome = installation_identity.converge(run_sql, installation_id, installation_identity.ISSUER)
        roles = installation_identity.harden_roles(run_sql)
    except installation_identity.IdentityBlocked as error:
        raise MigrationBlocked(f"target installation identity could not be established: {error}") from error
    return {
        "result": outcome["result"],
        "installationId": installation_id,
        "action": outcome["before"]["action"],
        "after": outcome["after"]["observed"]["fields"] if outcome["after"] else None,
        "roles": {
            "result": roles["result"],
            "after": roles["after"]["observed"]["fields"] if roles["after"] else None,
        },
    }


def verify_target_flyway_from_database(target_root: Path, operation_id: str) -> dict:
    """Operation-bound V1..target verification using target data and image checksums."""
    root = target_root.resolve(strict=True)
    lock_fd = _maintenance_lock(root, "devlog_story0297_flyway_db_maintenance")
    try:
        record = read_operation_record(root)
        if (record is None or record["operationId"] != operation_id
                or record["lastProvenStage"] != "TARGET_STARTED"
                or record["migration"] != "POSSIBLE" or record["outcome"] != "IN_PROGRESS"):
            raise MigrationBlocked("Flyway verification is not the next proven migration stage")
        installation_id, values = _target_installation(root, record["targetManifestSha256"])
        wait_for_target_health(installation_id)
        pre = read_evidence(root, operation_id, "pre-migration-flyway.json")
        postgres = [
            row["Id"] for row in _target_service_rows(installation_id)
            if (row.get("Config", {}).get("Labels") or {}).get("com.docker.compose.service") == "postgres"
        ]
        if len(postgres) != 1:
            raise MigrationBlocked("target PostgreSQL identity is ambiguous")
        password = _read_installation_secret(root, "postgres-bootstrap")
        history = flyway_history_from_target(postgres[0], "devlog_bootstrap", password)
        migrations = target_image_flyway_migrations(values["CORE_IMAGE"])
        evidence = validate_flyway_history(
            history, migrations, expected_latest=pre["targetLatestVersion"],
        )
        applied = {row["version"] for row in history if row["version"]}
        if not set(pre["forwardVersions"]).issubset(applied):
            raise MigrationBlocked("not every expected forward migration was applied")
        write_evidence(root, operation_id, "post-migration-flyway.json", evidence)
        # Story 0297: a migrated destination must carry the required installation identity and the
        # V106 first-project closure before it is accepted. Convergence refuses any conflicting or
        # ambiguous state, and it never overwrites an existing identity.
        identity_evidence = _establish_target_installation_identity(installation_id, postgres[0], password)
        write_evidence(root, operation_id, "installation-identity.json", identity_evidence)
        advance_operation_record(root, record, "FLYWAY_VERIFIED", migration="SUCCEEDED")
        return {**evidence, "operationId": operation_id, "result": "TARGET_FLYWAY_VERIFIED",
                "forwardVersionsApplied": pre["forwardVersions"],
                "installationIdentity": identity_evidence["result"]}
    except Exception:
        current = read_operation_record(root)
        if (current is not None and current["operationId"] == operation_id
                and current["outcome"] == "IN_PROGRESS"
                and current["lastProvenStage"] == "TARGET_STARTED"):
            mark_operation_uncertain(root, current, "UNKNOWN")
        raise
    finally:
        os.close(lock_fd)


def validate_historical_target(target_root: Path, operation_id: str) -> dict:
    """Validate actual target data, keys, isolation and health before any cutover."""
    root = target_root.resolve(strict=True)
    lock_fd = _maintenance_lock(root, "devlog_story0297_validate_maintenance")
    try:
        record = read_operation_record(root)
        if (record is None or record["operationId"] != operation_id
                or record["lastProvenStage"] != "FLYWAY_VERIFIED"
                or record["migration"] != "SUCCEEDED" or record["outcome"] != "IN_PROGRESS"):
            raise MigrationBlocked("target validation is not the next proven migration stage")
        installation_id, values = _target_installation(root, record["targetManifestSha256"])
        health = wait_for_target_health(installation_id)
        descriptor = validate_descriptor(read_evidence(root, operation_id, "source-descriptor.json"))
        observed = collect_descriptor(retained=descriptor)
        verify_stopped(descriptor, observed)
        verify_no_external_mount_users(observed, running_container_inspect())
        postgres = [
            row["Id"] for row in _target_service_rows(installation_id)
            if (row.get("Config", {}).get("Labels") or {}).get("com.docker.compose.service") == "postgres"
        ]
        if len(postgres) != 1:
            raise MigrationBlocked("target PostgreSQL identity is ambiguous")
        password = _read_installation_secret(root, "postgres-bootstrap")
        before = read_evidence(root, operation_id, "pre-migration-postgres.json")
        pre_flyway = read_evidence(root, operation_id, "pre-migration-flyway.json")
        after = postgres_logical_inventory(postgres[0], "devlog_bootstrap", password)
        data = compare_logical_inventories(before, after, pre_flyway["forwardVersions"])
        recovery = _recovery_module()
        key = _read_installation_secret(root, "devlog-credential-encryption")
        with _locked_secret_file(key.encode("ascii")) as staged_key:
            recovery.validate_ai_volume(
                f"{installation_id}_ai-data", values["AI_ENGINE_IMAGE"], staged_key,
            )
        evidence = {
            "health": health,
            "historicalSourceStopped": True,
            "postgres": data,
            "aiStoresDecryptWithExactKey": True,
            "keycloakComparedAtImport": True,
            "operatorChecksStillRequired": [
                "authorization-code login of an existing user on the target issuer",
                "that user's existing project is reachable and an unowned project is denied",
            ],
        }
        write_evidence(root, operation_id, "target-validation.json", evidence)
        write_evidence(root, operation_id, "post-migration-postgres.json", after)
        advance_operation_record(root, record, "TARGET_VALIDATED")
        return {**evidence, "result": "TARGET_VALIDATED_CLOSED_TO_NORMAL_USE",
                "operationId": operation_id, "cutoverAuthorized": False}
    except Exception:
        current = read_operation_record(root)
        if (current is not None and current["operationId"] == operation_id
                and current["outcome"] == "IN_PROGRESS"
                and current["lastProvenStage"] == "FLYWAY_VERIFIED"):
            mark_operation_uncertain(root, current, "UNKNOWN")
        raise
    finally:
        os.close(lock_fd)


def authorize_historical_cutover(target_root: Path, operation_id: str, statement: str) -> dict:
    """Record separate cutover authorization; starts or switches nothing."""
    root = target_root.resolve(strict=True)
    lock_fd = _maintenance_lock(root, "devlog_story0297_cutover_maintenance")
    try:
        record = _require_stage(root, operation_id, "TARGET_VALIDATED")
        expected = f"{CUTOVER_PREFIX} operation={operation_id} target={record['targetInstallationId']}"
        if statement != expected:
            raise MigrationBlocked("cutover was not explicitly authorized; target remains closed")
        read_evidence(root, operation_id, "target-validation.json")
        advance_operation_record(root, record, "CUTOVER_AUTHORIZED")
        return {"result": "CUTOVER_AUTHORIZED", "operationId": operation_id,
                "entryPointsChanged": False, "frontendStarted": False}
    finally:
        os.close(lock_fd)


OPERATIONAL_SERVICES = frozenset({"postgres", "keycloak", "ai-engine", "core", "frontend"})
# Release contract: compose.yaml publishes the issuer origin on this host port.
OPERATIONAL_ISSUER_PORT = 18084


def _operational_host_bindings(frontend_port: int) -> set:
    """Exact host bindings the operational frontend must publish, and nothing else."""
    return {
        ("8080/tcp", "127.0.0.1", str(frontend_port)),
        ("18084/tcp", "127.0.0.1", str(OPERATIONAL_ISSUER_PORT)),
    }


def _host_ports_available(addresses) -> None:
    """Fail before any mutation when a required operational host port is taken."""
    for host, port in addresses:
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind((host, port))
        except OSError:
            raise MigrationBlocked(
                f"operational host port {port} is not available; resolve the conflict and retry; "
                "no target service was stopped",
            ) from None
        finally:
            probe.close()


def _inspect_network(name: str) -> dict:
    try:
        inspected = subprocess.run(
            ["docker", "network", "inspect", "--format", "{{json .}}", name],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        row = json.loads(inspected.stdout) if inspected.returncode == 0 else None
    except (OSError, UnicodeError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("target network cannot be inspected") from error
    if type(row) is not dict:
        raise MigrationBlocked("target network cannot be inspected")
    return row


def _verify_target_volume_ownership(installation_id: str) -> None:
    """Persistent volumes must be this installation's own labelled volumes; data is never touched."""
    for logical in sorted(TARGET_PERSISTENT_VOLUMES):
        name = f"{installation_id}_{logical}"
        try:
            listed = subprocess.run(
                ["docker", "volume", "inspect", "--format", "{{json .Labels}}", name],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
            )
            labels = json.loads(listed.stdout) if listed.returncode == 0 else None
        except (OSError, UnicodeError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
            raise MigrationBlocked("target persistent volume cannot be verified") from error
        if (type(labels) is not dict
                or labels.get("com.docker.compose.project") != installation_id
                or labels.get("com.docker.compose.volume") != logical):
            raise MigrationBlocked("target persistent volume ownership cannot be verified")


def _published_bindings(row: dict) -> set:
    bindings = set()
    ports = (row.get("NetworkSettings") or {}).get("Ports") or {}
    for port, entries in ports.items():
        for binding in entries or []:
            bindings.add((port, binding.get("HostIp"), binding.get("HostPort")))
    return bindings


def verify_operational_topology(installation_id: str, previous_network_id: str,
                               frontend_port: int, expected_subnet: str | None = None) -> dict:
    """Observe the operational topology in Docker; fail closed on any difference."""
    rows = _target_service_rows(installation_id)
    names = [(row.get("Config", {}).get("Labels") or {}).get("com.docker.compose.service")
             for row in rows]
    if len(names) != len(set(names)) or set(names) != OPERATIONAL_SERVICES:
        raise MigrationBlocked("operational target services are not exactly the closed set")
    network_name = f"{installation_id}_default"
    network = _inspect_network(network_name)
    labels = network.get("Labels") or {}
    configured = (network.get("IPAM") or {}).get("Config") or []
    actual_subnets = {item.get("Subnet") for item in configured if isinstance(item, dict)}
    if (network.get("Internal") is not False or network.get("Driver") != "bridge"
            or network.get("Id") == previous_network_id
            or (expected_subnet is not None and actual_subnets != {expected_subnet})
            or labels.get("com.docker.compose.project") != installation_id
            or labels.get("com.docker.compose.network") != "default"):
        raise MigrationBlocked("operational network does not match the required topology")
    if set(network.get("Containers") or {}) != {row["Id"] for row in rows}:
        raise MigrationBlocked("operational network membership differs from the target services")
    published = set()
    for row, name in zip(rows, names):
        if (row.get("State") or {}).get("Running") is not True:
            raise MigrationBlocked(f"operational target {name} is not running")
        attached = set(((row.get("NetworkSettings") or {}).get("Networks") or {}).keys())
        if attached != {network_name}:
            raise MigrationBlocked(f"operational target {name} is attached to unexpected networks")
        bindings = _published_bindings(row)
        if name == "frontend":
            published = bindings
        elif bindings:
            raise MigrationBlocked(f"operational target {name} publishes unexpected host ports")
    if published != _operational_host_bindings(frontend_port):
        raise MigrationBlocked("operational frontend published ports differ from the release contract")
    return {
        "networkId": network["Id"],
        "internal": False,
        "services": sorted(names),
        "frontendPublishedPorts": sorted(
            f"{ip}:{host}->{port}" for port, ip, host in published
        ),
    }


def _verify_target_membership(installation_id: str, network: dict, *, stopped_allowed=False) -> list:
    """Exactly this installation's closed service set is attached, and nothing else.

    Foreign or ambiguous containers are refused, never disconnected.
    """
    rows = _target_service_rows(installation_id)
    names = []
    for row in rows:
        labels = (row.get("Config", {}).get("Labels") or {})
        if labels.get("com.docker.compose.project") != installation_id:
            raise MigrationBlocked("target container ownership cannot be verified")
        names.append(labels.get("com.docker.compose.service"))
    if len(set(names)) != len(names):
        raise MigrationBlocked("ambiguous target service identity; refusing reconciliation")
    if set(names) != OPERATIONAL_SERVICES:
        raise MigrationBlocked("target services are not the exact closed set; refusing reconciliation")
    attached = set((network.get("Containers") or {}).keys())
    all_ids = {row["Id"] for row in rows}
    running_ids = {row["Id"] for row in rows if row.get("State", {}).get("Running") is True}
    if not (running_ids <= attached <= all_ids if stopped_allowed else attached == all_ids):
        raise MigrationBlocked(
            "recovery network has containers outside the exact target set; "
            "refusing without disconnecting them",
        )
    return rows


def _fence_target_services(installation_id: str) -> dict:
    """After an uncertain transition: stop this target's services and disable auto-restart.

    Only identified target containers are touched. No data is restored, no source
    is restarted and no migration is retried.
    """
    rows = _target_service_rows(installation_id)
    ids = [row["Id"] for row in rows]
    outcome = {"containers": len(ids), "stopped": False, "restartDisabled": False}
    if ids:
        stopped = subprocess.run(
            ["docker", "stop", "--time", "60", *ids],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=900, check=False,
        )
        outcome["stopped"] = stopped.returncode == 0
        updated = subprocess.run(
            ["docker", "update", "--restart", "no", *ids],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=120, check=False,
        )
        outcome["restartDisabled"] = updated.returncode == 0
    return outcome


def _replace_recovery_network(installation_id: str, previous_network_id: str,
                              network_name: str, *, stopped_allowed=False) -> None:
    network = _inspect_network(network_name)
    if network.get("Id") != previous_network_id or network.get("Internal") is not True:
        raise MigrationBlocked("recovery network identity changed before reconciliation")
    rows = (_verify_target_membership(installation_id, network, stopped_allowed=True)
            if stopped_allowed else _verify_target_membership(installation_id, network))
    running = [row["Id"] for row in rows if (row.get("State") or {}).get("Running") is True]
    if running:
        stopped = subprocess.run(
            ["docker", "stop", "--time", "60", *running],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=900, check=False,
        )
        if stopped.returncode:
            raise MigrationBlocked("target services could not be stopped for reconciliation")
    for container_id in sorted(network.get("Containers") or {}):
        detached = subprocess.run(
            ["docker", "network", "disconnect", "-f", network_name, container_id],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=60, check=False,
        )
        if detached.returncode:
            raise MigrationBlocked("target container could not be detached from recovery network")
    if _inspect_network(network_name).get("Containers"):
        raise MigrationBlocked("recovery network still has attached containers")
    removed = subprocess.run(
        ["docker", "network", "rm", network_name],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=60, check=False,
    )
    if removed.returncode:
        raise MigrationBlocked("recovery network could not be replaced; reconcile before retry")


def _target_networks(installation_id: str) -> list[str]:
    """Every network owned by, or named for, this installation (read-only)."""
    try:
        listed = subprocess.run(
            ["docker", "network", "ls", "--format", "{{json .}}"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        if listed.returncode:
            raise MigrationBlocked("target networks cannot be listed")
        rows = [json.loads(line) for line in listed.stdout.decode("utf-8").splitlines() if line.strip()]
    except (OSError, UnicodeError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("target networks cannot be listed") from error
    found = []
    for row in rows:
        name = row.get("Name") if type(row) is dict else None
        labels = str(row.get("Labels") or "") if type(row) is dict else ""
        if (name == f"{installation_id}_default"
                or f"com.docker.compose.project={installation_id}" in labels.split(",")):
            found.append(name)
    return sorted(found)


def _verify_resumable_target(installation_id: str) -> list:
    """Reconciled resume: no target network, exact closed service set, nothing running."""
    if _target_networks(installation_id):
        raise MigrationBlocked("a target network exists; the reconciled state changed, reassess")
    rows = _target_service_rows(installation_id)
    names = [(row.get("Config", {}).get("Labels") or {}).get("com.docker.compose.service")
             for row in rows]
    if len(names) != len(set(names)) or set(names) != OPERATIONAL_SERVICES:
        raise MigrationBlocked("target services are not the exact closed set; reassess")
    if any((row.get("State") or {}).get("Running") is True for row in rows):
        raise MigrationBlocked("a target service is running; the reconciled state changed, reassess")
    return rows


def _operational_compose_entry(root: Path, *, fresh: bool) -> Path:
    # Fresh restore installs the selected guarded wrapper even in a disposable
    # Operations rehearsal. The historical candidate wrapper is a different contract.
    script = root / ("compose.sh" if fresh else compose_entry_name(root))
    if script.is_symlink() or not script.is_file() or not os.access(script, os.X_OK):
        raise MigrationBlocked("verified target Compose entry point is unavailable")
    return script


def _reconcile_operational_network(root: Path, installation_id: str, previous_network_id: str,
                                   lock_fd: int, *, resume: bool = False, fresh: bool = False) -> None:
    """Stop only identified target services, replace the recovery network, restart normally.

    Volumes and installation configuration are never removed or rewritten. Compose
    is invoked through the installation's own wrapper, which selects the steady
    profile only after the authorized new-write boundary is journaled.

    resume: an authorized reconciliation already proved the recovery network is
    gone and every target service is stopped; only the operational start remains.
    """
    compose_script = _operational_compose_entry(root, fresh=fresh)
    network_name = f"{installation_id}_default"
    if resume:
        _verify_resumable_target(installation_id)
    elif fresh:
        _replace_recovery_network(installation_id, previous_network_id, network_name, stopped_allowed=True)
    else:
        _replace_recovery_network(installation_id, previous_network_id, network_name)
    os.set_inheritable(lock_fd, True)
    environment = os.environ.copy()
    environment.update({
        "DEVLOG_MAINTENANCE_FD": str(lock_fd),
        "DEVLOG_RECOVERY_SAFE_MODE": "false",
    })
    if fresh:
        environment["DEVLOG_COMPOSE_PROJECT"] = installation_id
        environment.pop("DEVLOG_INSTALL_ROOT", None)

    def compose_up(services: list[str], *extra: str) -> None:
        # A stopped container keeps the old Docker network ID. Compose may
        # otherwise reuse it when its own service configuration did not change.
        # Keep the second batch from recreating the already verified infrastructure.
        replace_containers = ("--force-recreate", "--no-deps") if fresh else ()
        started = subprocess.run(
            [str(compose_script), "up", "--pull", "never", "-d", *replace_containers, *extra, *services],
            cwd=root, env=environment, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=900, check=False, pass_fds=(lock_fd,),
        )
        if started.returncode:
            if fresh:
                scope = "infrastructure services" if "frontend" not in services else "frontend and Core"
                raise MigrationBlocked(
                    f"operational Compose startup of {scope} failed: {_recovery_module().compose_failure(started)}")
            # The compose output is the only record of why the start was refused.
            # Keep its bounded, secret-redacted tail as operation evidence; the
            # failure detail itself is length-capped, so it cannot carry the tail.
            record = read_operation_record(root)
            name = "operational-compose-output.json"
            if record is not None and record.get("operationId"):
                tail = _bounded_redacted_output(started.stdout, root, environment, limit=4000)
                name = write_new_evidence(root, record["operationId"], name, {
                    "args": [*services, *extra],
                    "composeExit": started.returncode,
                    "outputTail": tail,
                })[0]
            raise MigrationBlocked(
                f"operational target startup failed (compose exit {started.returncode}); "
                f"operation requires reconciliation; compose output in {name}",
            )

    compose_up(["postgres", "keycloak", "ai-engine"], "--wait")
    # Same ordering as recovery startup: the issuer origin is served by the frontend.
    compose_up(["frontend", "core"])


def _fresh_cutover_module():
    spec = importlib.util.spec_from_file_location("devlog_fresh_handoff", Path(__file__).with_name("fresh_cutover.py"))
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)
    return fresh


def _fresh_operational_containers(project: str) -> dict:
    rows = _target_service_rows(project)
    services = {(row["Config"]["Labels"]["com.docker.compose.service"]):
                (row["Id"], row["HostConfig"]["RestartPolicy"]["Name"]) for row in rows}
    if len(rows) != len(services) or set(services) != OPERATIONAL_SERVICES:
        raise MigrationBlocked("fresh operational container ownership is ambiguous")
    return services


def _complete_fresh_runtime_binding(fresh, root, source, record):
    """Restore restart policy only on the exact target durably verified by release."""
    project = fresh.verified_runtime_receipt(root, source, record)["project"]
    expected = record["stages"][-1]["evidence"]["containerIds"]
    services = _fresh_operational_containers(project)
    if {service: state[0] for service, state in services.items()} != expected:
        raise MigrationBlocked("fresh operational containers changed after durable verification")
    pending = [identifier for identifier, policy in services.values() if policy != "unless-stopped"]
    if pending:
        fresh.docker("update", "--restart", "unless-stopped", *pending)
    if _fresh_operational_containers(project) != {name: (identifier, "unless-stopped")
                                                  for name, identifier in expected.items()}:
        raise MigrationBlocked("fresh operational restart policy could not be verified")
    fresh.publish_runtime_binding(root, source, record)


def fresh_cutover_transition(root: Path, operation_id: str, backup: Path, statement: str, *, release=False):
    """Consume fresh-cluster preparation evidence through the existing cutover commands."""
    fresh = _fresh_cutover_module()
    root = root.resolve(strict=True)
    context = fresh.target_journal(root)
    if context is None:
        raise MigrationBlocked("destination has no fresh-cluster handoff")
    source, _ = context
    maintenance = fresh.sibling("maintenance")
    with ExitStack() as stack:
        source_fd = maintenance.acquire(source, timeout=0)
        stack.callback(os.close, source_fd)
        fd = maintenance.acquire(root, timeout=0)
        stack.callback(os.close, fd)
        _, record = fresh.target_journal(root)
        stage = "CUTOVER_AUTHORIZED" if release else "TARGET_VALIDATED"
        publication_pending = release and record["outcome"] == "SUCCEEDED"
        if (record["operationId"] != operation_id or not (
                publication_pending or record["outcome"] == "IN_PROGRESS" and record["stages"][-1]["stage"] == stage)):
            raise MigrationBlocked("fresh destination is not at the required handoff stage")
        binding = record["binding"]
        validated = next(item["evidence"] for item in record["stages"] if item["stage"] == "TARGET_VALIDATED")
        exact = {
            "boundOperationId": operation_id,
            "boundInstallationId": binding["installationId"],
            "boundSourceVolumeIdentity": binding["sourceVolumeIdentity"],
            "boundBackupSetId": binding["backupSetId"],
            "boundTargetProject": binding["targetProject"],
            "boundTargetVolumeIdentity": binding["targetVolumeIdentity"],
        }
        scope = (f"operation={operation_id} target={binding['targetProject']} backup={binding['backupSetId']} "
                 f"handoff={fresh.digest([binding, validated])}")
        confirmation = f"{RELEASE_PREFIX if release else CUTOVER_PREFIX} {scope}"
        if statement != confirmation:
            raise MigrationBlocked(f"fresh cutover requires exact confirmation: {confirmation}")
        if release:
            authorization = next(item["evidence"] for item in record["stages"]
                                 if item["stage"] == "CUTOVER_AUTHORIZED")
            if authorization["cutoverAuthorizationSha256"] != fresh.digest(f"{CUTOVER_PREFIX} {scope}"):
                raise MigrationBlocked("recorded fresh cutover authorization differs from the validated handoff")
        project = binding["targetProject"]
        network = validated["recoveryNetworkId"]
        if (fresh.backup_digest(backup) != binding["sourceIntegritySha256"]
                or fresh.observe_fence(sys.modules[__name__], binding) != binding["sourceFenceSha256"]
                or not fresh.preparation_configuration_matches(source, _recovery_module(), record)
                or not fresh.preparation_configuration_matches(root, _recovery_module(), record, target=True)):
            raise MigrationBlocked("fresh handoff backup, source fence, or stopped destination changed")
        if publication_pending:
            # The prior release completed; resume only the durable local binding publication.
            _complete_fresh_runtime_binding(fresh, root, source, record)
            return {"result": "RELEASED_RUNTIME_BINDING_PUBLISHED", "operationId": operation_id}
        if (fresh.assert_target_stopped(sys.modules[__name__], project) != validated["targetFenceSha256"]
                or fresh.volume_identity(f"{project}_postgres-data") != binding["targetVolumeIdentity"]):
            raise MigrationBlocked("fresh handoff stopped destination changed")
        # A fresh target is restored, not bootstrapped: it has no .target-preparation.json and so no selected
        # subnet. Its network is pinned by the exact identity recorded when the target was validated.
        verify_recovery_network(project, network)
        _verify_target_volume_ownership(project)
        _verify_target_membership(project, _inspect_network(f"{project}_default"), stopped_allowed=True)
        if not release:
            fresh.advance(source, record, "CUTOVER_AUTHORIZED",
                          dict(exact, operationId=operation_id, cutoverAuthorizationSha256=fresh.digest(confirmation)))
            return {"result": "CUTOVER_AUTHORIZED", "operationId": operation_id, "frontendStarted": False}
        port = int(_recovery_module().env_values(root / ".env")["FRONTEND_PORT"])
        _host_ports_available([("127.0.0.1", port), ("127.0.0.1", OPERATIONAL_ISSUER_PORT)])
        runtime = fresh.sibling("runtime_identity")
        volumes = runtime.volume_inventory(project)
        if volumes["postgres-data"] != binding["targetVolumeIdentity"]:
            raise MigrationBlocked("fresh PostgreSQL identity differs before operational startup")
        manifest_sha256 = (root / ".active-release").read_text(encoding="ascii").strip()
        if not _HEX64.fullmatch(manifest_sha256):
            raise MigrationBlocked("fresh operational release selector is malformed")
        _require_maintenance_compose_profile(root, manifest_sha256)
        _operational_compose_entry(root, fresh=True)
        fresh.advance(source, record, fresh.BOUNDARY_STAGE, {
            "operationId": operation_id, "writeBoundary": "NEW_AUTHORITATIVE_TARGET_WRITE",
            "intentRecordedBeforeActivation": True,
        })
        try:
            _reconcile_operational_network(root, project, network, fd, fresh=True)
            health = wait_for_target_health(project, operational=True)
            if set(health["services"]) != OPERATIONAL_SERVICES or set(health["services"].values()) != {"healthy"}:
                raise MigrationBlocked("fresh operational target does not have five observed healthy services")
            topology = verify_operational_topology(project, network, port)
            if runtime.volume_inventory(project) != volumes:
                raise MigrationBlocked("fresh Compose volume identities changed during operational startup")
            if fresh.observe_fence(sys.modules[__name__], binding) != binding["sourceFenceSha256"]:
                raise MigrationBlocked("source fence changed during the operational transition")
            containers = _fresh_operational_containers(project)
            if any(policy != "no" for _, policy in containers.values()):
                raise MigrationBlocked("fresh target restart policy was enabled before verification")
            fresh.advance(source, record, "TARGET_ACTIVATED", {
                "operationId": operation_id, "activatedProject": project,
                "servicesHealthy": len(health["services"]), "sourceVolumeUnchanged": True,
            })
            fresh.advance(source, record, "CUTOVER_COMPLETE", {
                "operationId": operation_id, "finalVerification": "PASS",
                "releaseManifestSha256": manifest_sha256, "volumeIdentities": volumes,
                "containerIds": {name: state[0] for name, state in containers.items()},
            }, complete=True)
        except (Exception, KeyboardInterrupt) as error:
            target_fence = "UNKNOWN"
            try:
                fence = _fence_target_services(project)
                if fence.get("stopped") is True and fence.get("restartDisabled") is True:
                    fresh.assert_target_stopped(sys.modules[__name__], project)
                    target_fence = "STOPPED"
            except Exception:
                # The original failure and the lack of verified fencing are independent.
                pass
            finally:
                check = "CUTOVER_COMPLETE" if record["stages"][-1]["stage"] in {
                    "TARGET_ACTIVATED", "CUTOVER_COMPLETE",
                } else "TARGET_ACTIVATED"
                fresh.terminate(source, record, "FORWARD_RECOVERY_REQUIRED", target_fence=target_fence,
                                failure=fresh.failure_diagnostic(check, error))
            raise
        _complete_fresh_runtime_binding(fresh, root, source, record)
        return {"result": "TARGET_RELEASED_FOR_OPERATOR_CUTOVER", "operationId": operation_id,
                "writeBoundary": "NEW_AUTHORITATIVE_TARGET_WRITE", "topology": topology,
                "mcpReconnectedByHelper": False}


def release_historical_target(target_root: Path, operation_id: str, statement: str) -> dict:
    """Record the new-write boundary before the operator reopens normal use."""
    root = target_root.resolve(strict=True)
    lock_fd = _maintenance_lock(root, "devlog_story0297_release_maintenance")
    try:
        record = _require_stage(root, operation_id, "CUTOVER_AUTHORIZED")
        if statement != f"{RELEASE_PREFIX} operation={operation_id}":
            raise MigrationBlocked("target release was not explicitly confirmed")
        descriptor = validate_descriptor(read_evidence(root, operation_id, "source-descriptor.json"))
        observed = collect_descriptor(retained=descriptor)
        verify_stopped(descriptor, observed)
        installation_id, _values = _target_installation(root, record["targetManifestSha256"])
        if record["targetInstallationId"] != installation_id:
            raise MigrationBlocked("target identity differs from the authorized operation")
        previous_network_id = _prepared_network_id(root, installation_id)
        # A reconciled operation resumes only the operational start: the recovery
        # network is already gone and the boundary was already journaled.
        resume = "reconciliationSha256" in record
        if resume:
            _authorized_reconciliation(root, record)
            _verify_target_volume_ownership(installation_id)
            _verify_resumable_target(installation_id)
        else:
            verify_recovery_network(
                installation_id, previous_network_id,
                expected_subnet=_prepared_network_subnet(root, installation_id),
            )
            _verify_target_volume_ownership(installation_id)
            _verify_target_membership(installation_id, _inspect_network(f"{installation_id}_default"))
        env = _recovery_module().env_values(root / ".env")
        frontend_port = env.get("FRONTEND_PORT", "")
        if not re.fullmatch(r"[1-9][0-9]{3,4}", frontend_port) or not 1024 <= int(frontend_port) <= 65535:
            raise MigrationBlocked("installation frontend port is invalid for operational publishing")
        # No mutation has happened yet: a taken port leaves the operation resumable.
        _host_ports_available([("127.0.0.1", int(frontend_port)), ("127.0.0.1", OPERATIONAL_ISSUER_PORT)])
        if not resume:
            record["writeBoundary"] = "NEW_AUTHORITATIVE_TARGET_WRITE"
            write_operation_record(root, record)
        try:
            _reconcile_operational_network(root, installation_id, previous_network_id, lock_fd,
                                           resume=resume)
            health = wait_for_target_health(installation_id, operational=True)
            topology = verify_operational_topology(
                installation_id, previous_network_id, int(frontend_port),
                _prepared_network_subnet(root, installation_id),
            )
            write_new_evidence(root, operation_id, "operational-topology.json",
                               {"health": health, "topology": topology, "resumed": resume})
            advance_operation_record(root, record, "CUTOVER_COMPLETE")
            complete_operation_record(root, record)
        except Exception as error:
            failure = (redact_diagnostic(error) if isinstance(error, MigrationBlocked)
                       else "unexpected")
            try:
                # Fence before recording: the target must not accept writes while UNKNOWN.
                try:
                    fence = _fence_target_services(installation_id)
                except Exception as fence_error:
                    fence = {"error": type(fence_error).__name__}
                write_new_evidence(root, operation_id, "operational-transition-failure.json",
                                   {"failureClass": type(error).__name__, "detail": failure,
                                    "fence": fence, "resumed": resume})
            finally:
                # The journal must say UNKNOWN even when evidence could not be written.
                current = read_operation_record(root)
                if (current is not None and current["operationId"] == operation_id
                        and current["outcome"] == "IN_PROGRESS"):
                    mark_operation_uncertain(root, current, "UNKNOWN")
            raise
        return {
            "result": "TARGET_RELEASED_FOR_OPERATOR_CUTOVER",
            "operationId": operation_id,
            "resumedAfterReconciliation": resume,
            "writeBoundary": "NEW_AUTHORITATIVE_TARGET_WRITE",
            "operationalTopologyVerified": True,
            "topology": topology,
            "historicalSourceStopped": True,
            "historicalSourceRetained": True,
            "entryPointsChangedByHelper": True,
            "mcpReconnectedByHelper": False,
        }
    finally:
        os.close(lock_fd)


# --- Story 0297 recovery: supported reconciliation of an uncertain cutover -------------
#
# Scope is deliberately one state: the release crossed the new-write boundary and
# then failed, leaving the journal UNKNOWN. Reconciliation never resets that state
# by itself. It assesses the installation read-only, and only an explicit statement
# bound to that exact assessment digest lets it adopt the selected tooling and
# reopen the operation for one more operational start. The UNKNOWN journal is kept
# on disk; the boundary is never lowered.
#
# The model is forward-only: the migrated destination is resumed as it is, never
# rolled back or restored. Writes made after the boundary are therefore preserved,
# and their classification is informational. Blockers are the conditions that would
# make a forward start unsafe (see FORWARD_ONLY_INVARIANTS).

RECONCILE_PREFIX = "RECONCILE-HISTORICAL"
RECONCILE_DECISION = "RESUME_CUTOVER"
RECONCILABLE_JOURNAL = {
    "outcome": "UNKNOWN",
    "lastProvenStage": "CUTOVER_AUTHORIZED",
    "writeBoundary": "NEW_AUTHORITATIVE_TARGET_WRITE",
    "migration": "SUCCEEDED",
}
_RECONCILIATION_EVIDENCE = re.compile(r"reconciliation-[0-9a-f]{12}\.json")
_CONTROLDATA_SCRIPT = (
    'set -eu; for tool in /usr/lib/postgresql/*/bin/pg_controldata; do '
    'exec "$tool" "$1"; done; exit 127'
)


def _docker_time_ns(value) -> int | None:
    """Docker's RFC 3339 UTC timestamp in nanoseconds; None for unset or malformed."""
    if not isinstance(value, str) or value.startswith("0001-"):
        return None
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?Z", value)
    if match is None:
        return None
    base = dt.datetime.strptime(match.group(1), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc)
    return int(base.timestamp()) * 1_000_000_000 + int((match.group(2) or "0").ljust(9, "0"))


def _evidence_time_ns(root: Path, operation_id: str, name: str) -> int:
    read_evidence(root, operation_id, name)  # ownership, mode and shape checks
    return (_evidence_directory(root, operation_id) / name).stat(follow_symlinks=False).st_mtime_ns


def classify_reconciliation_containers(rows: list[dict], installation_id: str,
                                       recovery_config_files: set[str],
                                       validated_ns: int, failed_ns: int) -> tuple[list, dict]:
    """Pure check that the fenced containers are exactly the ones that were validated.

    An operational start would have recreated containers from the operational
    Compose files, or restarted them after validation; either is a blocker.
    """
    blockers = []
    services = {}
    for row in rows:
        labels = (row.get("Config") or {}).get("Labels") or {}
        name = labels.get("com.docker.compose.service")
        if labels.get("com.docker.compose.project") != installation_id:
            blockers.append("a container with foreign ownership is listed for the target")
            continue
        if name in services:
            blockers.append(f"target service {name} is ambiguous")
            continue
        services[name] = row
    if set(services) != OPERATIONAL_SERVICES:
        blockers.append("target services are not exactly the closed set")
    summary = {}
    for name in sorted(services):
        row = services[name]
        state = row.get("State") or {}
        labels = (row.get("Config") or {}).get("Labels") or {}
        created = _docker_time_ns(row.get("Created"))
        started = _docker_time_ns(state.get("StartedAt"))
        finished = _docker_time_ns(state.get("FinishedAt"))
        config_files = set(filter(None, str(labels.get("com.docker.compose.project.config_files", "")).split(",")))
        restart = ((row.get("HostConfig") or {}).get("RestartPolicy") or {}).get("Name")
        networks = (row.get("NetworkSettings") or {}).get("Networks") or {}
        if state.get("Running") is not False or state.get("Restarting") is True:
            blockers.append(f"target {name} is not stopped")
        if restart != "no":
            blockers.append(f"target {name} automatic restart is not disabled")
        if networks:
            blockers.append(f"target {name} is still attached to a network")
        if config_files != recovery_config_files:
            blockers.append(f"target {name} was not created from the recovery-safe Compose files")
        if created is None or started is None or created > validated_ns or started > validated_ns:
            blockers.append(f"target {name} was created or started after target validation")
        if finished is None or (started is not None and finished < started) or finished > failed_ns:
            blockers.append(f"target {name} stop time is not before the recorded failure")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", str(row.get("Image"))):
            blockers.append(f"target {name} runtime image identity cannot be verified")
        summary[name] = {
            "containerId": str(row.get("Id", ""))[:12],
            "imageId": row.get("Image"),
            "createdAt": row.get("Created"),
            "startedAt": state.get("StartedAt"),
            "finishedAt": state.get("FinishedAt"),
            "exitCode": state.get("ExitCode"),
        }
    return blockers, summary


def parse_controldata(text: str) -> dict:
    values = {}
    for line in text.splitlines():
        key, separator, value = line.partition(":")
        if separator:
            values[key.strip()] = value.strip()
    return {
        "clusterState": values.get("Database cluster state"),
        "latestCheckpointLocation": values.get("Latest checkpoint location"),
        "latestCheckpointRedoLocation": values.get("Latest checkpoint's REDO location"),
        "latestCheckpointTime": values.get("Time of latest checkpoint"),
        "systemIdentifier": values.get("Database system identifier"),
    }


def _controldata_time_ns(value) -> int | None:
    try:
        parsed = dt.datetime.strptime(str(value), "%a %b %d %H:%M:%S %Y")
    except ValueError:
        return None
    return int(parsed.replace(tzinfo=dt.timezone.utc).timestamp()) * 1_000_000_000


def shutdown_checkpoint_buffers(log_text: str) -> int | None:
    """Buffers written by the last shutdown checkpoint, or None when not logged."""
    start = log_text.rfind("shutting down")
    if start < 0:
        return None
    match = re.search(r"checkpoint complete: wrote (\d+) buffers", log_text[start:])
    return int(match.group(1)) if match else None


def _postgres_data_state(installation_id: str, row: dict) -> dict:
    """Read-only control-file state of the stopped target database.

    A disposable helper from the target's own PostgreSQL image mounts the data
    volume read-only, with no network; the database server is never started.
    """
    volume = f"{installation_id}_postgres-data"
    mounts = [mount for mount in row.get("Mounts") or []
              if mount.get("Type") == "volume" and mount.get("Name") == volume]
    image = row.get("Image")
    if len(mounts) != 1 or not re.fullmatch(r"sha256:[0-9a-f]{64}", str(image)):
        raise MigrationBlocked("target PostgreSQL volume or image identity cannot be verified")
    destination = mounts[0]["Destination"]
    try:
        control = subprocess.run(
            ["docker", "run", "--rm", "--pull", "never", "--network", "none", "--read-only",
             "--label", f"devlog.reconciliation={installation_id}",
             "-e", "LC_ALL=C", "-e", "TZ=UTC",
             "-v", f"{volume}:{destination}:ro", "--entrypoint", "sh", image,
             "-c", _CONTROLDATA_SCRIPT, "sh", destination],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=120, check=False,
        )
        logs = subprocess.run(
            ["docker", "logs", "--tail", "400", row["Id"]],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=60, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("target PostgreSQL state cannot be read") from error
    if control.returncode:
        raise MigrationBlocked("target PostgreSQL control data cannot be read")
    state = parse_controldata(control.stdout.decode("utf-8", errors="replace"))
    # Only the numeric checkpoint statistic is kept; log text is never stored.
    state["shutdownCheckpointBuffers"] = (
        shutdown_checkpoint_buffers(logs.stdout.decode("utf-8", errors="replace"))
        if logs.returncode == 0 else None
    )
    return state


def classify_data_state(state: dict, failed_ns: int) -> tuple[list, str]:
    """Blockers for the database state, and the post-boundary write evidence class."""
    blockers = []
    if state.get("clusterState") != "shut down":
        blockers.append("target database was not cleanly shut down")
    checkpoint = _controldata_time_ns(state.get("latestCheckpointTime"))
    # Control-file time has one-second resolution.
    if checkpoint is None or checkpoint > failed_ns + 1_000_000_000:
        blockers.append("target database has a checkpoint after the recorded failure")
    buffers = state.get("shutdownCheckpointBuffers")
    if buffers is None:
        writes = "NOT_DETERMINED"
    elif buffers == 0:
        writes = "NONE_EVIDENCED"
    else:
        writes = "POSSIBLE"
    return blockers, writes


def _archive_member_bytes(archive_path: Path, member_path: str, expected_sha256: str) -> bytes:
    try:
        with tarfile.open(archive_path, mode="r:gz") as archive:
            for member in archive:
                name = member.name[2:] if member.name.startswith("./") else member.name
                if name != member_path:
                    continue
                if not member.isfile() or member.size > _ARCHIVE_MEMBER_BYTES:
                    break
                stream = archive.extractfile(member)
                content = stream.read() if stream is not None else b""
                if hashlib.sha256(content).hexdigest() != expected_sha256:
                    break
                return content
    except (tarfile.TarError, OSError, EOFError) as error:
        raise MigrationBlocked("deployment-manager archive is unreadable") from error
    raise MigrationBlocked(f"deployment-manager archive does not carry the verified {member_path}")


def reconciliation_tooling(root: Path, release: Path, manifest_sha256: str) -> dict:
    """The executing tooling must be the selected release's; report helpers to adopt.

    The manifest digest is the operator's trust anchor (verified against the
    release attestation). Executing helpers that differ are refused outright.
    """
    provenance = release_directory_provenance(release, manifest_sha256)
    expected = provenance["expected"]
    base = Path(__file__).resolve().parent
    executing = {path: _sha256_path(base / name) for path, name in _EXECUTING_TOOLING.items()}
    mismatched = sorted(name for path, name in _EXECUTING_TOOLING.items()
                        if executing[path] != expected[path])
    if mismatched:
        raise MigrationBlocked("executing tooling is not the selected release: " + ", ".join(mismatched))
    installed = {name: _sha256_path(root / name) for name in _TARGET_INSTALLED_TOOLING}
    return {
        "selectedReleaseManifestSha256": manifest_sha256,
        "deploymentManagerSha256": provenance["deploymentManagerSha256"],
        "inventorySha256": provenance["inventorySha256"],
        "executingSha256": executing,
        "installedSha256": installed,
        "toAdopt": sorted(name for name, path in _TARGET_INSTALLED_TOOLING.items()
                          if installed[name] != expected[path]),
        "nonProduction": (root / LOCAL_CANDIDATE_MARKER).exists(),
    }


def assess_operation_reconciliation(root: Path, operation_id: str, release: Path,
                                    manifest_sha256: str) -> dict:
    """Read-only assessment. It writes nothing; its digest binds any later decision."""
    record = read_operation_record(root)
    if record is None or record["operationId"] != operation_id:
        raise MigrationBlocked("no historical operation with this identity on the target")
    state = {key: record[key] for key in RECONCILABLE_JOURNAL}
    if state != RECONCILABLE_JOURNAL:
        raise MigrationBlocked(
            "reconcile-operation supports only an UNKNOWN cutover after the new-write boundary; "
            f"journal is {json.dumps(state, sort_keys=True)}",
        )
    blockers = []
    installation_id, _values = _target_installation(root, record["targetManifestSha256"])
    if record["targetInstallationId"] != installation_id:
        raise MigrationBlocked("target identity differs from the operation")
    runtime = verified_release_provenance(root, record["targetManifestSha256"])
    tooling = reconciliation_tooling(root, release, manifest_sha256)
    failures = evidence_attempts(root, operation_id, "operational-transition-failure.json")
    if not failures:
        raise MigrationBlocked("no recorded operational transition failure for this operation")
    latest_failure = failures[-1]
    failure = read_evidence(root, operation_id, latest_failure)
    fence = failure.get("fence") if type(failure) is dict else None
    if type(fence) is not dict or fence.get("stopped") is not True or fence.get("restartDisabled") is not True:
        blockers.append("the recorded fence did not stop and disable every target service")
    if evidence_attempts(root, operation_id, "operational-topology.json"):
        blockers.append("an operational topology was already recorded for this operation")
    validated_ns = _evidence_time_ns(root, operation_id, "target-validation.json")
    failed_ns = _evidence_time_ns(root, operation_id, latest_failure)
    try:
        descriptor = validate_descriptor(read_evidence(root, operation_id, "source-descriptor.json"))
        verify_stopped(descriptor, collect_descriptor(retained=descriptor))
        source = "STOPPED_IDENTITY_MATCHED"
    except MigrationBlocked as error:
        source = "NOT_VERIFIED"
        blockers.append(f"historical source: {redact_diagnostic(error)}")
    networks = _target_networks(installation_id)
    if networks:
        blockers.append("a target network exists after the failure: " + ", ".join(networks))
    _verify_target_volume_ownership(installation_id)
    rows = _target_service_rows(installation_id)
    release_dir = root / "releases" / record["targetManifestSha256"]
    recovery_files = {str(release_dir / "compose-maintenance.yaml"), str(root / "recovery.override.yaml")}
    container_blockers, containers = classify_reconciliation_containers(
        rows, installation_id, recovery_files, validated_ns, failed_ns,
    )
    blockers.extend(container_blockers)
    postgres = [row for row in rows if ((row.get("Config") or {}).get("Labels") or {})
                .get("com.docker.compose.service") == "postgres"]
    data = None
    writes = "NOT_DETERMINED"
    window = None
    layer_changes = None
    if len(postgres) == 1 and not container_blockers:
        data = _postgres_data_state(installation_id, postgres[0])
        # Integrity and writer exclusivity: a clean shutdown, and no checkpoint after
        # the recorded failure (which would mean a writer ran after the fence).
        data_blockers, data_writes = classify_data_state(data, failed_ns)
        blockers.extend(data_blockers)
        # Forward-only model: changes in the persistent volumes after validation are
        # retained, never discarded, so they are informational, not blockers.
        window = _volumes_modified_after_validation(installation_id, postgres[0]["Image"], validated_ns)
        # Data retention: anything under a data path in a container's writable layer
        # would be discarded when the operational start recreates that container.
        layer_changes = []
        for row in rows:
            layer_changes.extend(_container_data_path_changes(row["Id"]))
        blockers.extend(classify_layer_changes(layer_changes))
        writes = classify_post_boundary_writes(data_writes, window)
    elif not container_blockers:
        blockers.append("target PostgreSQL service is not uniquely identified")
    journal_bytes = (root / OPERATION_RECORD_NAME).read_bytes()
    assessment = {
        "schemaVersion": 1,
        "operationId": operation_id,
        "targetInstallationId": installation_id,
        "journal": state,
        "journalSha256": hashlib.sha256(journal_bytes).hexdigest(),
        "priorReconciliationSha256": record.get("reconciliationSha256"),
        "runtimeReleaseManifestSha256": runtime["selectedReleaseManifestSha256"],
        "tooling": tooling,
        "latestFailureEvidence": latest_failure,
        "historicalSource": source,
        "targetNetworks": networks,
        "containers": containers,
        "postgres": data,
        "reconciliationModel": FORWARD_ONLY_MODEL,
        "forwardOnlyInvariants": FORWARD_ONLY_INVARIANTS,
        "postBoundaryWriteEvidence": writes,
        "postBoundaryWriteEvidenceIsInformational": True,
        "postBoundaryWriteEvidenceIsConclusive": False,
        "postBoundaryWriteEvidenceMeaning": (
            "Informational only. Reconciliation resumes the migrated destination forward; it "
            "does not restore, roll back or discard anything, so any write made after the "
            "boundary is preserved. NONE_EVIDENCED does not prove that no write occurred; "
            "POSSIBLE or NOT_DETERMINED does not block on its own."
        ),
        "persistentVolumeChangesAfterValidation": window,
        "containerDataPathChanges": layer_changes,
        "absenceOfEvidenceIsNotProof": True,
        "blockers": blockers,
        "verdict": "RECONCILABLE" if not blockers else "NOT_RECONCILABLE",
    }
    # The digest binds the release, the journal, the source, the containers and the
    # data evidence. It deliberately excludes installed-helper state, which changes
    # while an adoption is in progress and is governed by the adoption plan instead.
    bound = json.loads(json.dumps(assessment))
    bound["tooling"].pop("installedSha256", None)
    bound["tooling"].pop("toAdopt", None)
    assessment["assessmentSha256"] = hashlib.sha256(canonical_bytes(bound)).hexdigest()
    return assessment


DATA_PATHS = tuple(PERSISTENT_TARGETS.values()) + (KEYCLOAK_DATA,)


FORWARD_ONLY_MODEL = "FORWARD_ONLY"
# Each safety invariant of forward-only reconciliation and the assessment check that
# establishes it. A failed check is a blocker; post-boundary writes are not.
FORWARD_ONLY_INVARIANTS = {
    "historicalSourceStoppedAndFenced": "historicalSource: retained descriptor, stopped, identity matched",
    "destinationSoleAuthoritativeCandidate": (
        "journal: this operation, UNKNOWN after the new-write boundary, no operational topology"),
    "destinationStorageIdentityPreserved": "persistent volumes owned by this installation; postgres control data",
    "destinationStorageIntegrity": "postgres cluster cleanly shut down",
    "runtimeImagesAndSchemaUnchanged": (
        "containers are the validated ones (created and started before validation, "
        "recovery-safe Compose files, recorded image identity); runtime release provenance"),
    "noConflictingWriterOrUnauthorizedTransition": (
        "every service stopped, restart disabled, no network; no postgres checkpoint after the failure"),
    "allDestinationDataRetained": (
        "volumes are never removed or rewritten; no data-path content in container writable layers"),
    "noRestoreDowngradeOverwriteOrDiscard": (
        "reconciliation changes only installed helpers, the journal and new evidence"),
}


def classify_post_boundary_writes(data_writes: str, modified: int | None) -> str:
    """Informational class of writes after the boundary; never a blocker by itself."""
    if modified is None or data_writes == "NOT_DETERMINED":
        return "NOT_DETERMINED"
    if modified or data_writes == "POSSIBLE":
        return "POSSIBLE"
    return "NONE_EVIDENCED"


def classify_layer_changes(changes: list[str]) -> list[str]:
    """Content under a data path outside a volume would be lost when containers are recreated."""
    if changes:
        return [f"container writable layer holds data-path content that the operational start "
                f"would discard ({len(changes)} entries)"]
    return []


def _volumes_modified_after_validation(installation_id: str, image: str, validated_ns: int) -> int:
    """Count entries in the persistent volumes newer than validation (read-only helper)."""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", str(image)):
        raise MigrationBlocked("target PostgreSQL image identity cannot be verified")
    command = ["docker", "run", "--rm", "--pull", "never", "--network", "none", "--read-only",
               "--tmpfs", "/tmp", "--label", f"devlog.reconciliation={installation_id}",
               "--entrypoint", "sh"]
    for logical in TARGET_PERSISTENT_VOLUMES:
        command += ["-v", f"{installation_id}_{logical}:/v/{logical}:ro"]
    command += [image, "-c", 'find /v -mindepth 1 -printf "%T@\\n" 2>/dev/null; exit $?']
    try:
        run = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                             timeout=300, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("persistent volumes cannot be checked for writes") from error
    if run.returncode:
        return None
    cutoff = validated_ns / 1_000_000_000
    times = run.stdout.decode("ascii", errors="strict").split()
    try:
        # Conservative: an entry at or after the validation instant counts as a change.
        return sum(1 for value in times if float(value) >= cutoff)
    except ValueError as error:
        raise MigrationBlocked("persistent volume timestamps are unreadable") from error


def _container_data_path_changes(container_id: str) -> list[str]:
    """Writable-layer changes under a data path (names are not kept; only the count matters)."""
    try:
        listed = subprocess.run(["docker", "diff", container_id], stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise MigrationBlocked("container writable layer cannot be inspected") from error
    if listed.returncode:
        raise MigrationBlocked("container writable layer cannot be inspected")
    changes = []
    for line in listed.stdout.decode("utf-8", errors="replace").splitlines():
        _, _, path = line.partition(" ")
        if any(path == prefix or path.startswith(prefix + "/") for prefix in DATA_PATHS):
            changes.append(path)
    return changes


def _authorized_reconciliation(root: Path, record: dict) -> dict:
    """The evidence a journal's reconciliationSha256 names, re-verified by digest."""
    directory = _evidence_directory(root, record["operationId"])
    for entry in sorted(directory.iterdir()):
        if not _RECONCILIATION_EVIDENCE.fullmatch(entry.name):
            continue
        if _sha256_path(entry) == record["reconciliationSha256"]:
            value = read_evidence(root, record["operationId"], entry.name)
            if value.get("decision") != RECONCILE_DECISION:
                break
            return value
    raise MigrationBlocked("authorized reconciliation evidence is missing or altered")


def _replace_file_atomically(path: Path, content: bytes, mode: int) -> None:
    if path.is_symlink():
        raise MigrationBlocked(f"{path.name} is a symlink")
    temporary = path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def _stage_tooling_release(root: Path, release: Path, manifest_sha256: str) -> Path:
    """Copy only the verified manifest and deployment-manager archive into releases/<digest>.

    The active runtime release (.active-release, compose inputs, images) is unchanged.
    """
    staged = root / "releases" / manifest_sha256
    if staged.exists() or staged.is_symlink():
        release_directory_provenance(staged, manifest_sha256)
        return staged
    provenance = release_directory_provenance(release, manifest_sha256)
    temporary = root / "releases" / f".staging-{uuid.uuid4().hex}"
    temporary.mkdir(mode=0o700)
    try:
        for name in ("release-manifest.json", provenance["deploymentManagerAsset"]):
            _replace_file_atomically(temporary / name, (release / name).read_bytes(), 0o600)
        release_directory_provenance(temporary, manifest_sha256)
        os.rename(temporary, staged)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    return staged


def _write_durable_bytes(directory: Path, name: str, payload: bytes) -> str:
    """Write once, durably: temporary file, fsync, link into place (never overwrites)."""
    final = directory / name
    temporary = directory / f".{name}.{uuid.uuid4().hex}.partial"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, final)  # FileExistsError if the name already exists
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    directory_fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)
    return hashlib.sha256(payload).hexdigest()


def _preserve_unknown_journal(root: Path, tag: str, journal_bytes: bytes) -> str:
    """The UNKNOWN journal, byte for byte, kept under the assessment tag. Idempotent."""
    name = f".historical-migration.{_operation_of(root)}.unknown-{tag}.json"
    path = root / name
    if path.is_symlink() or (path.exists() and path.read_bytes() != journal_bytes):
        raise MigrationBlocked("a different journal archive already uses this assessment tag")
    if not path.exists():
        _write_durable_bytes(root, name, journal_bytes)
    return name


def _operation_of(root: Path) -> str:
    record = read_operation_record(root)
    if record is None:
        raise MigrationBlocked("no historical operation journal on the target")
    return record["operationId"]


def _tooling_intent_name(tag: str) -> str:
    return f"tooling-adoption-{tag}.json"


def _record_tooling_intent(root: Path, operation_id: str, tag: str, digest: str,
                          manifest_sha256: str, expected: dict) -> dict:
    """Durable plan for helper adoption, written before any installed helper changes.

    It records each helper's previous bytes and the selected release's digest. An
    interrupted adoption is then resumed from this plan alone: every helper must be
    exactly its recorded previous version or its selected version, or the run stops.
    """
    name = _tooling_intent_name(tag)
    edir = _evidence_directory(root, operation_id)
    if (edir / name).exists() or (edir / name).is_symlink():
        return _load_tooling_intent(root, operation_id, tag, digest, manifest_sha256, expected)
    helpers = {}
    for helper, path in sorted(_TARGET_INSTALLED_TOOLING.items()):
        current = root / helper
        if current.is_symlink() or not current.is_file():
            raise MigrationBlocked(f"installed helper {helper} is missing or unsafe")
        data = _read_bounded(current, _MANIFEST_BYTES_LIMIT * 4)
        helpers[helper] = {
            "path": path,
            "previousSha256": hashlib.sha256(data).hexdigest(),
            "previousBase64": base64.b64encode(data).decode("ascii"),
            "targetSha256": expected[path],
        }
    intent = {
        "schemaVersion": 1,
        "operationId": operation_id,
        "assessmentSha256": digest,
        "releaseManifestSha256": manifest_sha256,
        "helpers": helpers,
    }
    payload = (json.dumps(intent, sort_keys=True, separators=(",", ":")) + "\n").encode()
    _write_durable_bytes(edir, name, payload)
    return _load_tooling_intent(root, operation_id, tag, digest, manifest_sha256, expected)


def _load_tooling_intent(root: Path, operation_id: str, tag: str, digest: str,
                         manifest_sha256: str, expected: dict) -> dict:
    intent = read_evidence(root, operation_id, _tooling_intent_name(tag))
    if (type(intent) is not dict or set(intent) != {
            "schemaVersion", "operationId", "assessmentSha256", "releaseManifestSha256", "helpers"}
            or intent["schemaVersion"] != 1 or intent["operationId"] != operation_id
            or intent["assessmentSha256"] != digest or intent["releaseManifestSha256"] != manifest_sha256
            or set(intent["helpers"]) != set(_TARGET_INSTALLED_TOOLING)):
        raise MigrationBlocked("tooling adoption plan does not match this assessment")
    for helper, item in intent["helpers"].items():
        try:
            previous = base64.b64decode(item["previousBase64"], validate=True)
        except (KeyError, TypeError, ValueError) as error:
            raise MigrationBlocked("tooling adoption plan is unreadable") from error
        if (item.get("path") != _TARGET_INSTALLED_TOOLING[helper]
                or hashlib.sha256(previous).hexdigest() != item.get("previousSha256")
                or item.get("targetSha256") != expected[item["path"]]):
            raise MigrationBlocked(f"tooling adoption plan for {helper} is inconsistent")
    return intent


def _adopt_from_intent(root: Path, staged: Path, manifest_sha256: str, intent: dict) -> dict:
    """Move every helper from its recorded previous version to the selected one.

    Idempotent and deterministic: a helper already at its selected bytes is left
    alone; a helper at its recorded previous bytes is replaced; anything else
    stops the run before that helper is touched.
    """
    provenance = release_directory_provenance(staged, manifest_sha256)
    archive = staged / provenance["deploymentManagerAsset"]
    adopted = {}
    for helper in sorted(intent["helpers"]):
        item = intent["helpers"][helper]
        current = root / helper
        now = _sha256_path(current)
        if now == item["targetSha256"]:
            adopted[helper] = {"previousSha256": item["previousSha256"],
                               "adoptedSha256": item["targetSha256"], "changedNow": False}
            continue
        if now != item["previousSha256"]:
            raise MigrationBlocked(
                f"installed helper {helper} is neither its recorded previous version nor the "
                "selected release; no further helper was changed; reassess",
            )
        content = _archive_member_bytes(archive, item["path"], item["targetSha256"])
        _replace_file_atomically(current, content, stat.S_IMODE(current.stat().st_mode))
        adopted[helper] = {"previousSha256": item["previousSha256"],
                           "adoptedSha256": item["targetSha256"], "changedNow": True}
    for helper, item in intent["helpers"].items():
        if _sha256_path(root / helper) != item["targetSha256"]:
            raise MigrationBlocked("installed helpers still differ from the selected release")
    return adopted


def reconcile_historical_operation(target_root: Path, operation_id: str, release: Path,
                                   manifest_sha256: str, statement: str | None = None) -> dict:
    """Assess (no statement), or apply the one supported decision bound to that assessment.

    Interruption model (each step is durable before the next one starts):
      1. the UNKNOWN journal is archived byte for byte (idempotent);
      2. the selected release is staged under releases/<digest> (atomic rename);
      3. the adoption plan is written, recording each helper's previous bytes;
      4. helpers move from their recorded previous to selected bytes, one atomic
         replacement each, and anything else stops the run;
      5. the reconciliation evidence is written once;
      6. only then is the journal reopened, atomically.
    A rerun with the same statement resumes at the first step not yet durable.
    """
    root = target_root.resolve(strict=True)
    release = release.resolve(strict=True)
    lock_fd = _maintenance_lock(root, "devlog_story0297_reconcile_maintenance")
    try:
        assessment = assess_operation_reconciliation(root, operation_id, release, manifest_sha256)
        digest = assessment["assessmentSha256"]
        tag = digest[:12]
        expected_statement = (f"{RECONCILE_PREFIX} operation={operation_id} "
                              f"target={assessment['targetInstallationId']} decision={RECONCILE_DECISION} "
                              f"assessment={digest}")
        if statement is None:
            return {
                "result": "RECONCILIATION_ASSESSED",
                "mutated": False,
                "assessment": assessment,
                "authorizationStatement": expected_statement if assessment["verdict"] == "RECONCILABLE" else None,
            }
        if assessment["verdict"] != "RECONCILABLE":
            raise MigrationBlocked("the operation is not reconcilable: " + "; ".join(assessment["blockers"]))
        if statement != expected_statement:
            raise MigrationBlocked("reconciliation was not authorized for this exact assessment; nothing was changed")
        journal_path = root / OPERATION_RECORD_NAME
        journal_bytes = journal_path.read_bytes()
        if hashlib.sha256(journal_bytes).hexdigest() != assessment["journalSha256"]:
            raise MigrationBlocked("journal changed after the assessment; nothing was changed")
        archive = _preserve_unknown_journal(root, tag, journal_bytes)
        staged = _stage_tooling_release(root, release, manifest_sha256)
        expected = release_directory_provenance(staged, manifest_sha256)["expected"]
        intent = _record_tooling_intent(root, operation_id, tag, digest, manifest_sha256, expected)
        adopted = _adopt_from_intent(root, staged, manifest_sha256, intent)
        after = reconciliation_tooling(root, staged, manifest_sha256)
        if after["toAdopt"]:
            raise MigrationBlocked("installed helpers still differ from the selected release")
        edir = _evidence_directory(root, operation_id)
        evidence_name = f"reconciliation-{tag}.json"
        if (edir / evidence_name).exists():
            existing = read_evidence(root, operation_id, evidence_name)
            if existing.get("assessment", {}).get("assessmentSha256") != digest or existing.get(
                    "decision") != RECONCILE_DECISION:
                raise MigrationBlocked("reconciliation evidence for this tag does not match; nothing was reopened")
            evidence_digest = _sha256_path(edir / evidence_name)
        else:
            evidence = {
                "schemaVersion": 1,
                "operationId": operation_id,
                "decision": RECONCILE_DECISION,
                "statement": statement,
                "recordedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
                "assessment": assessment,
                "previousJournalArchive": archive,
                "intentSha256": _sha256_path(edir / _tooling_intent_name(tag)),
                "adoptedTooling": adopted,
                "toolingAfterAdoption": after,
                "nonProduction": after["nonProduction"],
                "writeBoundaryPreserved": "NEW_AUTHORITATIVE_TARGET_WRITE",
            }
            payload = (json.dumps(evidence, sort_keys=True, separators=(",", ":")) + "\n").encode()
            evidence_digest = _write_durable_bytes(edir, evidence_name, payload)
        current = read_operation_record(root)
        if (current is None or hashlib.sha256(journal_path.read_bytes()).hexdigest() != assessment["journalSha256"]):
            raise MigrationBlocked("journal changed during reconciliation; it was left as found")
        current["outcome"] = "IN_PROGRESS"
        current["reconciliationSha256"] = evidence_digest
        write_operation_record(root, current)
        return {
            "result": "OPERATION_RECONCILED_FOR_RESUME",
            "operationId": operation_id,
            "reconciliationSha256": evidence_digest,
            "previousJournalArchive": archive,
            "adoptedTooling": sorted(adopted),
            "writeBoundary": current["writeBoundary"],
            "lastProvenStage": current["lastProvenStage"],
            "targetStarted": False,
            "nextOperatorAction": f"release-target with: {RELEASE_PREFIX} operation={operation_id}",
        }
    finally:
        os.close(lock_fd)


_FAILURE_DETAIL_LIMIT = 300
# Inventory path of each executing helper -> its file name in the executing directory.
_EXECUTING_TOOLING = {
    "tools/standalone/historical_migration.py": "historical_migration.py",
    "tools/standalone/recovery.py": "recovery.py",
    "tools/standalone/maintenance.py": "maintenance.py",
    "tools/standalone/verify_manifest.py": "verify_manifest.py",
}
# Helper file name installed at the target root -> its inventory path.
_TARGET_INSTALLED_TOOLING = {
    "recovery.py": "tools/standalone/recovery.py",
    "maintenance.py": "tools/standalone/maintenance.py",
    "verify_manifest.py": "tools/standalone/verify_manifest.py",
}
_TOOLING_FILES = tuple(_EXECUTING_TOOLING.values())
_MANAGER_INVENTORY = "manager-inventory.json"
_HEX64 = re.compile(r"[0-9a-f]{64}")
_MANIFEST_BYTES_LIMIT = 1024 * 1024
_ARCHIVE_MEMBER_LIMIT = 4096
_ARCHIVE_MEMBER_BYTES = 64 * 1024 * 1024
_AGE_IDENTITY = re.compile(r"AGE-SECRET-KEY-1[0-9A-Za-z]*")
_KEYED_SECRET = re.compile(
    r"(?i)\b(password|passwd|secret|token|credential|private[_ -]?key|api[_-]?key)\b\S*\s*[=:]\s*\S+"
)
_LONG_TOKEN = re.compile(r"[A-Za-z0-9+/=_-]{40,}")


def redact_diagnostic(text: str) -> str:
    """Remove secret-shaped content first, then bound the length.

    Truncation alone is not redaction: identities, keyed secrets and long
    base64/hex-like tokens are replaced before any text is kept.
    """
    text = " ".join(str(text).split())
    text = _AGE_IDENTITY.sub("<redacted-age-identity>", text)
    text = _KEYED_SECRET.sub(lambda match: f"{match.group(1)}=<redacted>", text)
    text = _LONG_TOKEN.sub("<redacted-token>", text)
    if len(text) > _FAILURE_DETAIL_LIMIT:
        text = text[:_FAILURE_DETAIL_LIMIT] + "...<truncated>"
    return text


# Messages written by this tooling's own guards; their text is controlled and reviewed.
_DIAGNOSTIC_MESSAGE_TYPES = frozenset({"MigrationBlocked", "RecoveryError"})


def _diagnostic_message(error: BaseException) -> str:
    """Message text that is safe to keep.

    Guard messages from this tooling are kept after redaction. Any other exception
    text (library or OS messages, which can echo arbitrary input) cannot be proven
    free of secrets by pattern matching, so only its length and a digest are kept.
    """
    if type(error).__name__ in _DIAGNOSTIC_MESSAGE_TYPES:
        return redact_diagnostic(error)
    text = str(error)
    digest = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]
    return f"<withheld: {len(text)} characters, sha256 prefix {digest}>"


def _failure_detail(error: BaseException) -> str:
    """Operator-facing cause of a stage failure: class plus a safe message."""
    if isinstance(error, MigrationBlocked):
        return _diagnostic_message(error)
    return f"{type(error).__name__}: {_diagnostic_message(error)}"


def _sha256_path(path: Path) -> str | None:
    if not path.is_file() or path.is_symlink():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _read_bounded(path: Path, limit: int) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise MigrationBlocked(f"{path.name} is missing or not a regular file")
    if path.stat().st_size > limit:
        raise MigrationBlocked(f"{path.name} exceeds its size limit")
    return path.read_bytes()


def _archive_entries(archive_path: Path) -> tuple[dict[str, str], bytes]:
    """Hash every member of the deployment-manager archive, streaming and bounded.

    Only regular, safely named members are accepted; nothing is extracted to disk.
    """
    entries: dict[str, str] = {}
    inventory: bytes | None = None
    try:
        with tarfile.open(archive_path, mode="r:gz") as archive:
            for member in archive:
                name = member.name[2:] if member.name.startswith("./") else member.name
                if (len(entries) >= _ARCHIVE_MEMBER_LIMIT or not member.isfile()
                        or not safe_archive_name(name) or name in entries
                        or member.size > _ARCHIVE_MEMBER_BYTES):
                    raise MigrationBlocked("deployment-manager archive has an unsafe or unexpected member")
                stream = archive.extractfile(member)
                if stream is None:
                    raise MigrationBlocked("deployment-manager archive member is unreadable")
                digest = hashlib.sha256()
                collected = bytearray() if name == _MANAGER_INVENTORY else None
                while block := stream.read(1024 * 1024):
                    digest.update(block)
                    if collected is not None:
                        collected.extend(block)
                entries[name] = digest.hexdigest()
                if collected is not None:
                    inventory = bytes(collected)
    except (tarfile.TarError, OSError, EOFError) as error:
        raise MigrationBlocked("deployment-manager archive is unreadable") from error
    if inventory is None:
        raise MigrationBlocked("deployment-manager archive has no manager-inventory.json")
    return entries, inventory


def safe_archive_name(name: str) -> bool:
    path = PurePosixPath(name)
    return (bool(name) and not path.is_absolute() and ".." not in path.parts
            and "\\" not in name and str(path) == name)


def _validated_inventory(raw: bytes, archive_entries: dict[str, str]) -> dict[str, str]:
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise MigrationBlocked("manager-inventory.json is unreadable") from error
    if type(data) is not dict or set(data) != {"schemaVersion", "files"} or data["schemaVersion"] != 1:
        raise MigrationBlocked("manager-inventory.json has an unsupported shape")
    files = data["files"]
    if type(files) is not list:
        raise MigrationBlocked("manager-inventory.json has an unsupported shape")
    inventory: dict[str, str] = {}
    for item in files:
        if (type(item) is not dict or set(item) != {"path", "sha256"}
                or type(item["path"]) is not str or type(item["sha256"]) is not str
                or not _HEX64.fullmatch(item["sha256"]) or item["path"] in inventory):
            raise MigrationBlocked("manager-inventory.json has an invalid or duplicate entry")
        inventory[item["path"]] = item["sha256"]
    archive_files = set(archive_entries) - {_MANAGER_INVENTORY}
    if set(inventory) != archive_files:
        raise MigrationBlocked("deployment-manager contents do not match manager-inventory.json")
    for path, digest in inventory.items():
        if archive_entries[path] != digest:
            raise MigrationBlocked("deployment-manager member does not match manager-inventory.json")
    missing = set(_EXECUTING_TOOLING) - set(inventory)
    if missing:
        raise MigrationBlocked("manager-inventory.json does not list the migration tooling")
    return inventory


def verified_release_provenance(root: Path, manifest_sha256: str) -> dict:
    """Selected release -> installed release: manifest, archive, and its inventory.

    Everything is read from the target's own releases/<manifest-sha>/ directory,
    so no operator input beyond the selected manifest digest is needed.
    """
    if not _HEX64.fullmatch(manifest_sha256 or ""):
        raise MigrationBlocked("selected release manifest identity is malformed")
    return release_directory_provenance(root / "releases" / manifest_sha256, manifest_sha256)


def release_directory_provenance(release: Path, manifest_sha256: str) -> dict:
    """Manifest, deployment-manager archive and inventory read from one release directory.

    The manifest digest is the trust anchor: the operator obtains it from the
    attested official release, and every other file is bound to it by digest.
    """
    if not _HEX64.fullmatch(manifest_sha256 or ""):
        raise MigrationBlocked("selected release manifest identity is malformed")
    if release.is_symlink() or not release.is_dir():
        raise MigrationBlocked("installed release directory for the selected manifest is missing")
    raw_manifest = _read_bounded(release / "release-manifest.json", _MANIFEST_BYTES_LIMIT)
    if hashlib.sha256(raw_manifest).hexdigest() != manifest_sha256:
        raise MigrationBlocked("installed release manifest does not match the selected identity")
    try:
        manifest = json.loads(raw_manifest.decode("utf-8"), object_pairs_hook=_unique_pairs)
        deploy = manifest["artifacts"]["deploymentManager"]
        asset, expected_sha = deploy["asset"], deploy["sha256"]
    except (UnicodeError, json.JSONDecodeError, KeyError, TypeError) as error:
        raise MigrationBlocked("release manifest does not identify a deployment-manager artifact") from error
    if (type(asset) is not str or not re.fullmatch(r"devlog-deploy-v[^/]+\.tar\.gz", asset)
            or type(expected_sha) is not str or not _HEX64.fullmatch(expected_sha)):
        raise MigrationBlocked("release manifest deployment-manager identity is malformed")
    archive = release / asset
    if _archive_file_digest(archive) != expected_sha:
        raise MigrationBlocked("installed deployment-manager archive is not the selected official artifact")
    entries, raw_inventory = _archive_entries(archive)
    inventory = _validated_inventory(raw_inventory, entries)
    return {
        "selectedReleaseManifestSha256": manifest_sha256,
        "deploymentManagerSha256": expected_sha,
        "deploymentManagerAsset": asset,
        "inventorySha256": hashlib.sha256(raw_inventory).hexdigest(),
        "expected": inventory,
    }


def _archive_file_digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise MigrationBlocked("installed deployment-manager archive is missing")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


LOCAL_CANDIDATE_MARKER = ".local-candidate.json"
# Set only by the explicit local-candidate entry point; None selects the official gate.
TOOLING_IDENTITY_PROVIDER = None


def tooling_identity(root: Path, manifest_sha256: str) -> dict:
    provider = TOOLING_IDENTITY_PROVIDER or verified_tooling_identity
    return provider(root, manifest_sha256)


def verified_tooling_identity(root: Path, manifest_sha256: str, *,
                              executing_dir: Path | None = None) -> dict:
    """Reconcile selected, installed and executing tooling; fail closed on any mismatch.

    - selected: the manifest digest the operator authorized;
    - installed: the target's releases/<digest>/ archive and its inventory, plus the
      helper copies at the target root;
    - executing: the helper files this process runs.

    A target marked as a local candidate can never satisfy this official gate.
    """
    if (root / LOCAL_CANDIDATE_MARKER).exists() or (root / LOCAL_CANDIDATE_MARKER).is_symlink():
        raise MigrationBlocked("local candidate target cannot satisfy official release provenance")
    provenance = verified_release_provenance(root, manifest_sha256)
    expected = provenance["expected"]
    base = executing_dir or Path(__file__).resolve().parent
    executing = {path: _sha256_path(base / name) for path, name in _EXECUTING_TOOLING.items()}
    installed = {name: _sha256_path(root / name) for name in _TARGET_INSTALLED_TOOLING}
    unreconciled = sorted(
        [f"executing:{name}" for path, name in _EXECUTING_TOOLING.items()
         if executing[path] != expected[path]]
        + [f"installed:{name}" for name, path in _TARGET_INSTALLED_TOOLING.items()
           if installed[name] != expected[path]]
    )
    if unreconciled:
        raise MigrationBlocked("tooling cannot be reconciled with the verified release: "
                               + ", ".join(unreconciled))
    identity = {
        "schemaVersion": 2,
        "selectedReleaseManifestSha256": provenance["selectedReleaseManifestSha256"],
        "deploymentManagerSha256": provenance["deploymentManagerSha256"],
        "inventorySha256": provenance["inventorySha256"],
        "executingSha256": executing,
        "installedSha256": installed,
        "reconciled": True,
    }
    identity["toolingSha256"] = hashlib.sha256(canonical_bytes(identity)).hexdigest()
    return identity


def _failure_origin(error: BaseException) -> dict | None:
    frames = traceback.extract_tb(error.__traceback__)
    ours = [frame for frame in frames if os.path.basename(frame.filename) in _TOOLING_FILES]
    frame = (ours or frames or [None])[-1]
    if frame is None:
        return None
    return {
        "module": os.path.basename(frame.filename),
        "function": frame.name,
        "line": frame.lineno,
    }


def _write_durable_json(directory: Path, name: str, value) -> str:
    """Write once, durably, with mode 0600: fsync the file, link it into place, fsync the directory."""
    payload = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
    final = directory / name
    temporary = directory / f".{name}.{uuid.uuid4().hex}.partial"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                 | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, final)  # fails if the name exists: no silent overwrite
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    dir_fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return hashlib.sha256(payload).hexdigest()


def persist_failure_evidence(root: Path, operation_id: str, stage: str, error: BaseException,
                             *, classification: str, tooling_sha256: str) -> dict:
    """Durable, redacted failure record written before the operation journal is closed."""
    record = {
        "schemaVersion": 1,
        "operationId": operation_id,
        "stage": stage,
        "recordedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "classification": classification,
        "exceptionClass": type(error).__name__,
        "message": _diagnostic_message(error),
        "origin": _failure_origin(error),
        "toolingSha256": tooling_sha256,
        "secretValuesReported": False,
    }
    diagnostic = getattr(error, "structure_diagnostic", None)
    if diagnostic is not None:
        record["structureDiagnostic"] = diagnostic
    name = f"failure-{stage}-{uuid.uuid4().hex[:12]}.json"
    digest = _write_durable_json(_evidence_directory(root, operation_id), name, record)
    return {"name": name, "sha256": digest}


def migrate_destination(args) -> dict:
    """One operator invocation from authorization through closed target validation."""
    target = args.target.resolve(strict=True)
    authorized = authorize_historical_operation(
        args.descriptor, target, args.target_manifest_sha256,
        args.dispositions, args.authorize,
        identity=args.identity, backup_output=args.backup_output,
    )
    operation_id = authorized["operationId"]
    tooling = tooling_identity(target, args.target_manifest_sha256)
    steps = [authorized]
    stage = "authorize"
    source_work = Path("/dev/shm") / f"devlog-historical-{operation_id}-source"
    target_work = Path("/dev/shm") / f"devlog-historical-{operation_id}-target"
    try:
        stage = "stop-source"
        steps.append(stop_historical_source(target, operation_id))
        stage = "backup"
        steps.append(backup_for_operation(target, operation_id, args.backup_output, args.identity))
        stage = "restore"
        steps.append(restore_historical_volumes(
            args.backup_output, args.identity, target, args.target_manifest_sha256,
            read_operation_record(target)["sourceFingerprint"], operation_id=operation_id,
        ))
        stage = "export-keycloak"
        steps.append(export_historical_keycloak(
            args.backup_output, args.identity, target, operation_id, source_work,
        ))
        stage = "import-keycloak"
        steps.append(import_historical_keycloak(
            source_work / "export", target, operation_id, target_work,
        ))
        shutil.rmtree(source_work, ignore_errors=True)
        shutil.rmtree(target_work, ignore_errors=True)
        stage = "start-target"
        steps.append(start_historical_target(target, operation_id))
        stage = "verify-flyway"
        steps.append(verify_target_flyway_from_database(target, operation_id))
        stage = "validate-target"
        steps.append(validate_historical_target(target, operation_id))
    except Exception as error:
        classification = "MIGRATION_BLOCKED" if isinstance(error, MigrationBlocked) else "UNEXPECTED"
        evidence_note = ""
        try:
            evidence = persist_failure_evidence(
                target, operation_id, stage, error,
                classification=classification, tooling_sha256=tooling["toolingSha256"],
            )
            evidence_note = f"; failureEvidence={evidence['name']}"
        except Exception as persistence_error:
            # The original classification is preserved; the loss of evidence is reported with it.
            evidence_note = f"; failure evidence not persisted ({type(persistence_error).__name__})"
        record = read_operation_record(target)
        if (record is not None and record["operationId"] == operation_id
                and stage in {"stop-source", "backup"}
                and record["outcome"] == "IN_PROGRESS"):
            try:
                record_pre_mutation_failure(target, operation_id)
            except MigrationBlocked:
                pass
        state = inspect_operation(target)
        raise MigrationBlocked(
            f"migration stopped at {stage}: {_failure_detail(error)}{evidence_note}; "
            f"journal={json.dumps(state, sort_keys=True)}"
        ) from error
    return {
        "result": "TARGET_MIGRATED_AND_VALIDATED_CLOSED",
        "operationId": operation_id,
        "steps": [step.get("result") for step in steps],
        "nextOperatorActions": [
            "perform the documented authorization-code and project-access checks",
            f"authorize-cutover with: {CUTOVER_PREFIX} operation={operation_id} "
            f"target={read_operation_record(target)['targetInstallationId']}",
        ],
        "historicalSourceStopped": True,
        "historicalSourceRetained": True,
        "backupRetained": True,
        "cutoverPerformed": False,
    }


def running_container_inspect(docker: str = "docker") -> list[dict]:
    try:
        listed = subprocess.run(
            [docker, "container", "ls", "--quiet"], stdin=subprocess.DEVNULL,
            capture_output=True, timeout=30, check=False,
        )
        if listed.returncode:
            raise MigrationBlocked("Docker could not check source data mount users")
        ids = sorted(set(listed.stdout.decode("ascii", "strict").split()))
        if not ids:
            return []
        inspected = subprocess.run(
            [docker, "container", "inspect", *ids], stdin=subprocess.DEVNULL,
            capture_output=True, timeout=30, check=False,
        )
        if inspected.returncode:
            raise MigrationBlocked("Docker could not inspect source data mount users")
        values = json.loads(inspected.stdout)
    except (OSError, subprocess.TimeoutExpired, UnicodeError, json.JSONDecodeError) as error:
        raise MigrationBlocked("source data mount-user inspection is unavailable") from error
    if not isinstance(values, list):
        raise MigrationBlocked("Docker returned an unsupported mount-user inventory")
    return values


def write_descriptor(path: Path, descriptor: dict) -> None:
    if path.is_symlink() or path.exists():
        raise MigrationBlocked("descriptor output already exists or is unsafe")
    if not path.parent.is_dir():
        raise MigrationBlocked("descriptor output directory must already exist")
    payload = (json.dumps(descriptor, indent=2, sort_keys=True) + "\n").encode()
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as error:
        raise MigrationBlocked("could not write private source descriptor") from error


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    inventory = commands.add_parser(
        "inventory", help="write a redacted, read-only identity descriptor",
    )
    inventory.add_argument("--output", required=True, type=Path)
    inventory.add_argument("--docker", default="docker")
    inventory.add_argument(
        "--source-project", default=PROJECT,
        help="Compose project of the source; fixed by the descriptor once written",
    )
    inventory.add_argument(
        "--retain-from", type=Path,
        help="adopt a legacy version 1 descriptor; absent inputs stay UNKNOWN",
    )
    stopped = commands.add_parser(
        "verify-stopped", help="compare source identity and require stopped services",
    )
    stopped.add_argument("--descriptor", required=True, type=Path)
    stopped.add_argument("--docker", default="docker")
    keycloak = commands.add_parser(
        "compare-keycloak", help="compare two offline CLI export inventories",
    )
    keycloak.add_argument("--source-export", required=True, type=Path)
    keycloak.add_argument("--target-export", required=True, type=Path)
    keycloak.add_argument("--semantic-profile", choices=[KEYCLOAK_SEMANTIC_PROFILE])
    keycloak_analysis = commands.add_parser(
        "analyze-keycloak",
        help="report field paths of offline export differences without values",
    )
    keycloak_analysis.add_argument("--source-export", required=True, type=Path)
    keycloak_analysis.add_argument("--target-export", required=True, type=Path)
    keycloak_analysis.add_argument("--semantic-profile", choices=[KEYCLOAK_SEMANTIC_PROFILE])
    backup = commands.add_parser(
        "backup-historical",
        help="capture a fully stopped historical source into one authenticated archive",
    )
    backup.add_argument("--descriptor", required=True, type=Path)
    backup.add_argument("--output", required=True, type=Path)
    backup.add_argument("--identity", required=True, type=Path)
    backup.add_argument("--docker", default="docker")
    verify_backup = commands.add_parser(
        "verify-backup", help="fully decrypt and verify a historical backup set",
    )
    verify_backup.add_argument("--backup", required=True, type=Path)
    verify_backup.add_argument("--identity", required=True, type=Path)
    restore_volumes = commands.add_parser(
        "restore-volumes",
        help="restore authenticated historical volumes into a fresh verified target",
    )
    restore_volumes.add_argument("--backup", required=True, type=Path)
    restore_volumes.add_argument("--identity", required=True, type=Path)
    restore_volumes.add_argument("--target", required=True, type=Path)
    restore_volumes.add_argument("--target-manifest-sha256", required=True)
    restore_volumes.add_argument("--source-fingerprint", required=True)
    restore_volumes.add_argument("--operation-id", required=True)
    export_keycloak = commands.add_parser(
        "export-keycloak",
        help="export realms/users from a verified backup using its exact stopped-source image",
    )
    export_keycloak.add_argument("--backup", required=True, type=Path)
    export_keycloak.add_argument("--identity", required=True, type=Path)
    export_keycloak.add_argument("--target", required=True, type=Path)
    export_keycloak.add_argument("--operation-id", required=True)
    export_keycloak.add_argument("--output", required=True, type=Path)
    import_keycloak = commands.add_parser(
        "import-keycloak",
        help="import private CLI exports into target PostgreSQL with the selected release image",
    )
    import_keycloak.add_argument("--source-export", required=True, type=Path)
    import_keycloak.add_argument("--target", required=True, type=Path)
    import_keycloak.add_argument("--operation-id", required=True)
    import_keycloak.add_argument("--target-export", required=True, type=Path)
    flyway = commands.add_parser(
        "verify-flyway",
        help="compare a redacted Flyway history extract to verified target SQL checksums",
    )
    flyway.add_argument("--history", required=True, type=Path)
    flyway.add_argument("--migrations", required=True, type=Path)
    flyway.add_argument("--expected-latest", default="105")
    flyway.add_argument("--target", type=Path)
    flyway.add_argument("--operation-id")
    target_flyway = commands.add_parser(
        "verify-target-flyway",
        help="verify target Flyway history from its database against the Core image checksums",
    )
    target_flyway.add_argument("--target", required=True, type=Path)
    target_flyway.add_argument("--operation-id", required=True)
    for name, text in (
        ("preflight", "read-only source/target/configuration preflight; prints the authorization statement"),
        ("authorize", "record explicit operation authorization and bind the backup set before mutation"),
        ("migrate-destination", "authorize, then stop, back up, verify, restore, convert, start and validate"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("--descriptor", required=True, type=Path)
        command.add_argument("--target", required=True, type=Path)
        command.add_argument("--target-manifest-sha256", required=True)
        command.add_argument("--dispositions", type=Path)
        if name != "preflight":
            command.add_argument("--authorize", required=True)
        required = name == "migrate-destination"
        command.add_argument("--identity", required=required, type=Path,
                             help="recovery identity; its public recipient is checked")
        command.add_argument("--backup-output", required=required, type=Path,
                             help="backup output path; its location and capacity are checked")
    recipient = commands.add_parser(
        "configure-recipient",
        help="derive BACKUP_AGE_RECIPIENT from the recovery identity; prints only the public recipient",
    )
    recipient.add_argument("--target", required=True, type=Path)
    recipient.add_argument("--identity", required=True, type=Path)
    recipient.add_argument("--write", action="store_true",
                           help="write the recipient when it is unset; otherwise only report consistency")
    stop_source = commands.add_parser(
        "stop-source", help="stop (never remove) the authorized historical containers",
    )
    stop_source.add_argument("--target", required=True, type=Path)
    stop_source.add_argument("--operation-id", required=True)
    operation_backup = commands.add_parser(
        "backup-operation", help="capture and re-verify the journal-bound historical backup",
    )
    operation_backup.add_argument("--target", required=True, type=Path)
    operation_backup.add_argument("--operation-id", required=True)
    operation_backup.add_argument("--output", required=True, type=Path)
    operation_backup.add_argument("--identity", required=True, type=Path)
    for name, text, statement in (
        ("validate-target", "validate the closed target's data, keys, health and isolation", False),
        ("authorize-cutover", "record separate cutover authorization (switches nothing)", True),
        ("release-target", "record the new-write boundary before the operator reopens use", True),
        ("close-pre-mutation", "close an operation that provably never wrote target storage", True),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("--target", required=True, type=Path)
        command.add_argument("--operation-id", required=True)
        if statement:
            command.add_argument("--confirm", required=True)
        if name in {"authorize-cutover", "release-target"}:
            command.add_argument("--fresh-backup", type=Path,
                                 help="use the closed fresh-cluster handoff and this verified archive")
    start_target = commands.add_parser(
        "start-target",
        help="start only recovery-safe destination services before V106 history review",
    )
    start_target.add_argument("--target", required=True, type=Path)
    start_target.add_argument("--operation-id", required=True)
    reconcile = commands.add_parser(
        "inspect-operation",
        help="read the durable migration stage without retrying or resolving it",
    )
    reconcile.add_argument("--target", required=True, type=Path)
    reconcile_operation = commands.add_parser(
        "reconcile-operation",
        help="assess an UNKNOWN cutover read-only; with --authorize, adopt the selected "
             "tooling and reopen the operation for one operational start",
    )
    reconcile_operation.add_argument("--target", required=True, type=Path)
    reconcile_operation.add_argument("--operation-id", required=True)
    reconcile_operation.add_argument("--tooling-release", required=True, type=Path,
                                     help="directory holding the selected release manifest and "
                                          "deployment-manager archive")
    reconcile_operation.add_argument("--tooling-manifest-sha256", required=True)
    reconcile_operation.add_argument("--authorize")
    args = parser.parse_args()
    if TOOLING_IDENTITY_PROVIDER is None and getattr(args, "target", None) is not None:
        marked = Path(args.target).resolve() / LOCAL_CANDIDATE_MARKER
        if marked.exists() or marked.is_symlink():
            raise SystemExit("local candidate targets require the local candidate entry point")
    if args.command == "inventory":
        retained = (read_descriptor(args.retain_from, legacy_capture=True)
                    if args.retain_from else None)
        if retained is not None and args.source_project != retained["project"]:
            raise MigrationBlocked("--source-project differs from the retained descriptor")
        descriptor = collect_descriptor(
            project=args.source_project, docker=args.docker, retained=retained,
        )
        if retained is not None and descriptor["sourceFingerprint"] != retained["sourceFingerprint"]:
            raise MigrationBlocked("retained legacy source identity does not reproduce from live evidence")
        write_descriptor(args.output, descriptor)
        print(json.dumps({
            "result": "INVENTORIED",
            "sourceKind": descriptor["sourceKind"],
            "sourceFingerprint": descriptor["sourceFingerprint"],
            "components": sorted(descriptor["components"]),
            "sourceReleaseIdentity": None,
            "secretsRead": False,
            "inputEvidence": _input_evidence_summary(descriptor),
        }, sort_keys=True))
    elif args.command == "verify-stopped":
        descriptor = read_descriptor(args.descriptor)
        observed = collect_descriptor(docker=args.docker, retained=descriptor)
        verify_stopped(descriptor, observed)
        verify_no_external_mount_users(
            observed, running_container_inspect(docker=args.docker),
        )
        keycloak_data = inspect_stopped_keycloak_data(
            observed["components"]["keycloak"]["containerId"],
            docker=args.docker,
        )
        print(json.dumps({
            "result": "SOURCE_STOPPED_IDENTITY_MATCHED",
            "sourceFingerprint": descriptor["sourceFingerprint"],
            "servicesStopped": True,
            "keycloakData": keycloak_data,
        }, sort_keys=True))
    elif args.command == "compare-keycloak":
        print(json.dumps(compare_keycloak_exports(
            args.source_export, args.target_export, args.semantic_profile,
        ), sort_keys=True))
    elif args.command == "analyze-keycloak":
        print(json.dumps(keycloak_export_difference_report(
            args.source_export, args.target_export, args.semantic_profile,
        ), sort_keys=True))
    elif args.command == "backup-historical":
        print(json.dumps(backup_historical(args), sort_keys=True))
    elif args.command == "restore-volumes":
        result = restore_historical_volumes(
            args.backup, args.identity, args.target,
            args.target_manifest_sha256, args.source_fingerprint,
            operation_id=args.operation_id,
        )
        print(json.dumps(result, sort_keys=True))
    elif args.command == "export-keycloak":
        result = export_historical_keycloak(
            args.backup, args.identity, args.target, args.operation_id, args.output,
        )
        print(json.dumps(result, sort_keys=True))
    elif args.command == "import-keycloak":
        result = import_historical_keycloak(
            args.source_export, args.target, args.operation_id, args.target_export,
        )
        print(json.dumps(result, sort_keys=True))
    elif args.command == "verify-flyway":
        history = _read_json_value(args.history)
        if not isinstance(history, list):
            raise MigrationBlocked("Flyway history evidence must be a JSON array")
        if args.target is not None or args.operation_id is not None:
            raise MigrationBlocked(
                "operation-bound Flyway verification reads the target database; use verify-target-flyway",
            )
        result = validate_flyway_history(
            history, args.migrations, args.expected_latest,
        )
        print(json.dumps(result, sort_keys=True))
    elif args.command == "verify-target-flyway":
        print(json.dumps(verify_target_flyway_from_database(
            args.target, args.operation_id,
        ), sort_keys=True))
    elif args.command == "preflight":
        print(json.dumps(historical_preflight(
            args.descriptor, args.target, args.target_manifest_sha256, args.dispositions,
            identity=args.identity, backup_output=args.backup_output,
        ), sort_keys=True))
    elif args.command == "authorize":
        print(json.dumps(authorize_historical_operation(
            args.descriptor, args.target, args.target_manifest_sha256,
            args.dispositions, args.authorize,
            identity=args.identity, backup_output=args.backup_output,
        ), sort_keys=True))
    elif args.command == "configure-recipient":
        print(json.dumps(configure_backup_recipient(
            args.target, args.identity, write=args.write,
        ), sort_keys=True))
    elif args.command == "migrate-destination":
        print(json.dumps(migrate_destination(args), sort_keys=True))
    elif args.command == "stop-source":
        print(json.dumps(stop_historical_source(args.target, args.operation_id), sort_keys=True))
    elif args.command == "backup-operation":
        print(json.dumps(backup_for_operation(
            args.target, args.operation_id, args.output, args.identity,
        ), sort_keys=True))
    elif args.command == "validate-target":
        print(json.dumps(validate_historical_target(args.target, args.operation_id), sort_keys=True))
    elif args.command in {"authorize-cutover", "release-target"} and args.fresh_backup is not None:
        print(json.dumps(fresh_cutover_transition(
            args.target, args.operation_id, args.fresh_backup, args.confirm,
            release=args.command == "release-target",
        ), sort_keys=True))
    elif args.command == "authorize-cutover":
        print(json.dumps(authorize_historical_cutover(
            args.target, args.operation_id, args.confirm,
        ), sort_keys=True))
    elif args.command == "release-target":
        print(json.dumps(release_historical_target(
            args.target, args.operation_id, args.confirm,
        ), sort_keys=True))
    elif args.command == "close-pre-mutation":
        print(json.dumps(record_pre_mutation_failure(
            args.target, args.operation_id, args.confirm,
        ), sort_keys=True))
    elif args.command == "reconcile-operation":
        print(json.dumps(reconcile_historical_operation(
            args.target, args.operation_id, args.tooling_release,
            args.tooling_manifest_sha256, args.authorize,
        ), sort_keys=True))
    elif args.command == "inspect-operation":
        print(json.dumps(inspect_operation(args.target.resolve(strict=True)), sort_keys=True))
    elif args.command == "start-target":
        print(json.dumps(start_historical_target(
            args.target, args.operation_id,
        ), sort_keys=True))
    else:
        backup_path = args.backup
        if backup_path.is_symlink() or not backup_path.is_file():
            raise MigrationBlocked("historical backup must be a regular, non-symlink file")
        recovery = _recovery_module()
        with recovery.secure_identity(args.identity) as (_, identity, _):
            manifest = verify_historical_file(backup_path, identity)
        print(json.dumps({
            "result": "VERIFIED",
            "backupSetId": manifest["backupSetId"],
            "sourceFingerprint": manifest["sourceFingerprint"],
            "sourceComponents": sorted(manifest["sourceComponents"]),
            "payloadCount": len(manifest["payloads"]),
        }, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except MigrationBlocked as error:
        sys.exit(f"Historical migration blocked: {error}")
    except Exception as error:
        sys.exit(
            "Historical migration blocked: unexpected failure "
            f"({_failure_detail(error)}); operation state "
            "must be reconciled before retry."
        )
