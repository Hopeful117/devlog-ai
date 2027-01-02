#!/usr/bin/env python3
"""Prepare an isolated Story 0297 fresh cluster and journal the handoff to release-target."""

from __future__ import annotations

import contextlib
from argparse import Namespace
import base64
import datetime
import fcntl
import getpass
import hashlib
import hmac
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from ipaddress import IPv4Address
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request

sys.dont_write_bytecode = True  # Preserve the selected Operations inventory.

JOURNAL_NAME = ".fresh-cutover.json"
TARGET_BINDING_NAME = ".fresh-cutover-target.json"
LOCK_NAME = ".fresh-cutover.lock"
SOURCE_RECOVERY_JOURNAL_NAME = ".fresh-cutover-recovery.json"
HISTORY_DIRECTORY = ".fresh-cutover-history"
HISTORY_DIRECTORY = ".fresh-cutover-history"
JOURNAL_VERSION = 2
VALIDATION_SERVICES = ("postgres", "keycloak", "ai-engine", "core")
ISSUER_ORIGIN = "http://devlog.localhost:18084"
ISSUER = ISSUER_ORIGIN + "/realms/devlog"
ISSUER_PORT = 18084
VALIDATION_OVERRIDE = """services:
  postgres:
    restart: "no"
  ai-engine:
    restart: "no"
  core:
    restart: "no"
  frontend:
    restart: "no"
    ports: !override []
  keycloak:
    restart: "no"
    environment:
      KC_HTTP_PORT: "18084"
    ports: !override []
    networks:
      default:
        aliases: [devlog.localhost]
    healthcheck:
      test: ["CMD-SHELL", "bash -c 'echo > /dev/tcp/127.0.0.1/18084'"]
networks:
  default:
    internal: true
"""
RESERVATION_SQL = """
SELECT (EXISTS (SELECT FROM public.standalone_first_project WHERE singleton)
    AND NOT has_schema_privilege('devlog', 'devlog_installation', 'CREATE')
    AND NOT has_table_privilege('devlog', 'devlog_installation.identity', 'INSERT,UPDATE,DELETE,TRUNCATE')
    AND EXISTS (
        SELECT FROM pg_trigger
        WHERE tgrelid = 'public.projects'::regclass
          AND tgfoid = 'public.reserve_standalone_first_project()'::regprocedure
          AND tgname = 'reserve_standalone_first_project'
          AND NOT tgisinternal AND tgenabled IN ('O', 'A')
    ))::text;
"""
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


def _volume_identities(value):
    return (type(value) is dict and set(value) == {"postgres-data", "keycloak-data", "ai-data", "core-workspaces"}
            and all(_is_sha256(identity) for identity in value.values()))


def _preparation_evidence(value):
    return (type(value) is dict
            and set(value) == {"runningIdentitySha256", "backupPathSha256", "volumeIdentities", "observedAt"}
            and _is_sha256(value["runningIdentitySha256"]) and _is_sha256(value["backupPathSha256"])
            and _is_int(value["observedAt"]) and value["observedAt"] > 0
            and _volume_identities(value["volumeIdentities"]))


# Evidence every stage must carry before it is journaled. Identity fields are checked against the binding.
EVIDENCE_RULES = {
    "AUTHORIZED": {
        "operatorAuthorizationSha256": _is_sha256,
        "targetInstallationId": lambda v: isinstance(v, str) and v.startswith("devlog-"),
        "sourceVolumeIdentity": _is_sha256,
        "sourceContainersSha256": _is_sha256,
        "sourceConfigurationSha256": _is_sha256,
        "targetDestinationSha256": _is_sha256,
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
        "sourceFenceSha256": _is_sha256,
    },
    "SOURCE_BACKUP_VERIFIED": {
        "backupSetId": _is_uuid,
        "backupVerification": lambda v: v == "VERIFIED",
        "backupSourceStoppedAt": lambda v: _is_int(v) and v > 0,
        "sourceVolumeIdentity": _is_sha256,
        "sourceIntegritySha256": _is_sha256,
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
        "keycloakAuthenticationMethod": lambda v: v == "OPERATOR_BROWSER_AND_CORE_ACCESS",
        "keycloakOperatorConfirmationSha256": _is_sha256,
        "aiCredentialDecryptability": _is_pass,
        "projectHistoryCheck": _is_pass,
        "installationIdentity": lambda v: v == "PRESENT_EXACT",
        "configurationVerified": _is_true,
        "servicesHealthy": lambda v: v == len(VALIDATION_SERVICES),
        "targetServicesStopped": _is_true,
        "recoveryNetworkId": _is_sha256,
        "targetConfigurationSha256": _is_sha256,
        "targetFenceSha256": _is_sha256,
        "projectRows": lambda v: _is_int(v) and v > 0,
        "historyRows": lambda v: _is_int(v) and v > 0,
    },
    "CUTOVER_AUTHORIZED": {
        "cutoverAuthorizationSha256": _is_sha256,
        "boundOperationId": _is_uuid,
        "boundInstallationId": lambda v: isinstance(v, str) and v.startswith("devlog-"),
        "boundSourceVolumeIdentity": _is_sha256,
        "boundBackupSetId": _is_uuid,
        "boundTargetProject": lambda v: isinstance(v, str) and v.startswith("dlrestore-"),
        "boundTargetVolumeIdentity": _is_sha256,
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
        "releaseManifestSha256": _is_sha256,
        "volumeIdentities": lambda value: type(value) is dict
            and set(value) == {"postgres-data", "keycloak-data", "ai-data", "core-workspaces"}
            and all(_is_sha256(identity) for identity in value.values()),
        "containerIds": lambda value: type(value) is dict
            and set(value) == {*VALIDATION_SERVICES, "frontend"}
            and all(_is_sha256(identity) for identity in value.values())
            and len(set(value.values())) == 5,
    },
}


def _observation_fresh(observation: dict | None, now: float) -> bool:
    if not isinstance(observation, dict) or not _is_int(observation.get("observedAt")):
        return False
    age = now - observation["observedAt"]
    return -5 <= age <= OBSERVATION_MAX_AGE_SECONDS


V109_RELEASE = "b0a580e6ea3028087fbebdc3bd47a89ec354579bce6df35660b370b965e6659e"
V109_CANDIDATE = "67b83597cd7c2ad135386edcc75ecaf3b69060ab4993e02b3cbdbf7a465435b6"
V109_FINGERPRINT = "15f1b7608f360da813d5bc0d9cff33d5b8c98415e01131ceee9cd84bea7db6b3"


def stage_rules(stage, binding):
    rules = EVIDENCE_RULES[stage]
    if stage == "TARGET_VALIDATED" and binding.get("v109Release") == V109_RELEASE:
        rules = dict(rules)
        del rules["flywayV108Direct"]
        rules["flywayV109Direct"] = lambda value: value == "SUCCEEDED"
        rules["migrationFingerprint"] = lambda value: value == V109_FINGERPRINT
    return rules


def _binding_of(record: dict) -> dict:
    return record["binding"]


def sibling(name):
    spec = importlib.util.spec_from_file_location(f"devlog_fresh_{name}", Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    # Dataclass annotations in deploy.py resolve against the defining module.
    previous = sys.modules.get(spec.name)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        if previous is None:
            del sys.modules[spec.name]
        else:
            sys.modules[spec.name] = previous
    return module


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def destination_digest(root: Path) -> str:
    return hashlib.sha256(os.fsencode(root.resolve())).hexdigest()


def docker(*args):
    result = subprocess.run(["docker", *args], stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=300, check=False)
    if result.returncode:
        raise CutoverBlocked(f"Docker {args[0]} failed; operation requires reconciliation")
    return result.stdout


def volume_identity(volume: str) -> str:
    observation = docker("volume", "inspect", "--format", "{{.Name}}|{{.CreatedAt}}|{{.Mountpoint}}", volume)
    if len(observation.strip().split(b"|")) != 3:
        raise CutoverBlocked("Docker volume identity is unavailable")
    return hashlib.sha256(observation.strip()).hexdigest()


def container_identity(rows):
    names = [row["Config"]["Labels"]["com.docker.compose.service"] for row in rows]
    if set(names) != {*VALIDATION_SERVICES, "frontend"} or len(names) != len(set(names)):
        raise CutoverBlocked("source service inventory is incomplete or ambiguous")
    # Docker does not promise a stable order for the mounts in ContainerJSON.
    # Hashing the raw list made an unchanged container appear different across
    # consecutive inspections, fencing production after the source was stopped.
    normalized = []
    for row in rows:
        mounts = row.get("Mounts")
        if type(mounts) is not list or any(type(mount) is not dict for mount in mounts):
            raise CutoverBlocked("source container mount identity is unavailable")
        normalized_mounts = sorted(
            (json.dumps(mount, sort_keys=True, separators=(",", ":")) for mount in mounts)
        )
        normalized.append((row["Id"], row["Image"], normalized_mounts))
    return digest(sorted(normalized))


def legacy_container_identity_matches(rows, expected: str) -> bool:
    """Match a pre-normalization journal without assuming Docker mount ordering."""
    import itertools

    names = [row["Config"]["Labels"]["com.docker.compose.service"] for row in rows]
    if set(names) != {*VALIDATION_SERVICES, "frontend"} or len(names) != len(set(names)):
        raise CutoverBlocked("source service inventory is incomplete or ambiguous")
    choices = []
    candidate_count = 1
    for row in rows:
        mounts = row.get("Mounts")
        if type(mounts) is not list or any(type(mount) is not dict for mount in mounts):
            raise CutoverBlocked("source container mount identity is unavailable")
        # Bound the compatibility search. Real Compose services have very few
        # mounts; fail closed rather than doing unbounded work on hostile input.
        count = math.factorial(len(mounts))
        candidate_count *= count
        if count > 720 or candidate_count > 10000:
            raise CutoverBlocked("legacy source mount ordering is too ambiguous to verify")
        permutations = list(itertools.permutations(mounts))
        choices.append(permutations)
    for ordered in itertools.product(*choices):
        candidate = digest(sorted(
            (row["Id"], row["Image"], list(mounts)) for row, mounts in zip(rows, ordered)
        ))
        if candidate == expected:
            return True
    return False


def verify_no_storage_users(historical, rows, *, original_services_allowed=False):
    observed = {"components": {
        row["Id"]: {"containerId": row["Id"], "mounts": [
            mount
            for entry in row["Mounts"]
            for mount in (
                {"type": entry["Type"], "name": entry.get("Name"), "source": entry.get("Source")},
                {"type": "bind", "name": None, "source": entry.get("Source")},
            )
        ]}
        for row in rows
    }}
    running = historical.running_container_inspect()
    if original_services_allowed:
        running = [row for row in running if row["Id"] not in observed["components"]]
    historical.verify_no_external_mount_users(observed, running)


def source_fence_digest(rows, named_volumes):
    states = sorted((row["Id"], row["State"]["StartedAt"], row["State"]["FinishedAt"]) for row in rows)
    return digest([states, named_volumes])


def observe_fence(historical, binding):
    installation = binding["installationId"]
    rows = historical._target_service_rows(installation)
    if container_identity(rows) != binding["sourceContainersSha256"]:
        raise CutoverBlocked("source container or mount identity changed")
    for row in rows:
        state = row["State"]
        if (state["Running"] is not False or state["Restarting"] is not False
                or row["HostConfig"]["RestartPolicy"]["Name"] != "no"):
            raise CutoverBlocked("source writer is not stopped with restart disabled")
    names = {f"{installation}_{volume}" for volume in historical.TARGET_PERSISTENT_VOLUMES}
    verify_no_storage_users(historical, rows)
    identities = {name: volume_identity(name) for name in sorted(names)}
    if identities.get(f"{installation}_postgres-data") != binding["sourceVolumeIdentity"]:
        raise CutoverBlocked("source PostgreSQL volume identity changed")
    if "preparation" in binding and identities != {
            f"{installation}_{name}": value for name, value in binding["preparation"]["volumeIdentities"].items()}:
        raise CutoverBlocked("source persistent volume identities changed")
    return source_fence_digest(rows, identities)


def configuration_digest(root, recovery, *, operations_digest=None):
    """Fingerprint effective installation inputs, independently of state and evidence.

    The release and Operations selectors identify immutable content; their inventories
    are verified separately. Backup still retains the complete installation inventory.
    """
    operations = sibling("operations")
    release = operations.read_regular(root / ".active-release").decode("ascii").strip()
    selected = operations_digest or operations.selected_digest(root)
    if not _is_sha256(release) or selected is None:
        raise CutoverBlocked("configuration requires selected application and Operations manifests")
    release_dir = root / "releases" / release
    operations.verify_directory(root / operations.VERSIONS_DIR / selected, selected)
    inputs = [
        root / ".env",
        root / "postgres-init.sh",
        root / "keycloak-secrets.sh",
        root / "keycloak/devlog-realm.json",
        release_dir / "release-manifest.json",
        release_dir / "compose.yaml",
        release_dir / "compose-maintenance.yaml",
    ]
    override = root / "recovery.override.yaml"
    if os.path.lexists(override):
        inputs.append(override)
    secrets_dir = root / "secrets"
    if secrets_dir.is_symlink() or not secrets_dir.is_dir():
        raise CutoverBlocked("configuration secret directory is missing or unsafe")
    inputs.extend(sorted(secrets_dir.iterdir()))
    for path in inputs:
        if not path.is_file() or path.is_symlink() or any(
                parent.is_symlink() for parent in path.parents if parent.is_relative_to(root)):
            raise CutoverBlocked("an installation configuration input is missing or unsafe")
    files = [(str(path.relative_to(root)), recovery.digest_file(path)[1]) for path in inputs]
    if dict(files)[str((release_dir / "release-manifest.json").relative_to(root))] != release:
        raise CutoverBlocked("selected application manifest does not match its digest")
    return digest([release, selected, files])


def legacy_configuration_digest(root, recovery):
    files = recovery.installation_files(root, root / "recovery-reports")
    return digest([(name, recovery.digest_file(path)[1]) for name, path in files])


def preparation_configuration_matches(root, recovery, record, *, target=False):
    """Keep reading already-prepared handoffs using the digest they authorized."""
    calculate = configuration_digest if "preparation" in record["binding"] else legacy_configuration_digest
    expected = (next(stage["evidence"]["targetConfigurationSha256"] for stage in record["stages"]
                     if stage["stage"] == "TARGET_VALIDATED") if target else record["binding"]["sourceConfigurationSha256"])
    return calculate(root, recovery) == expected


def running_identity(rows):
    return digest(sorted((row["Id"], row["State"]["StartedAt"], row["State"]["FinishedAt"],
                          row["RestartCount"], row["HostConfig"]["RestartPolicy"]) for row in rows))


def recovery_configuration(root, expected, operations, selected, *, excluded=None):
    """Prove the old byte inventory by reversing only verified Operations selections in memory."""
    recovery = sibling("recovery")
    if excluded is None:
        excluded = {root / SOURCE_RECOVERY_JOURNAL_NAME}
    files = {
        name: recovery.digest_file(path)[1]
        for name, path in recovery.installation_files(root, root / "recovery-reports")
        if path not in excluded
    }
    current = digest(list(files.items()))
    observed = current
    version = selected.digest
    manifest = selected.manifest
    path = []
    while observed != expected:
        predecessors = [item["operationsManifestSha256"] for item in manifest["predecessors"]
                        if item["kind"] == "operations"]
        if len(predecessors) != 1 or len(path) >= operations.MAX_DECLARATIONS:
            raise CutoverBlocked("source configuration differs from the failed operation")
        predecessor, = predecessors
        if predecessor == version or predecessor in path:
            raise CutoverBlocked("source Operations predecessor chain is cyclic")
        files = previous_operations_files(files, version, predecessor, operations)
        try:
            _, manifest = operations.verify_directory(root / operations.VERSIONS_DIR / predecessor, predecessor)
        except operations.OperationsError as error:
            raise CutoverBlocked(
                "source configuration differs from the failed operation; historical Operations predecessor is unverified"
            ) from error
        path.append(version)
        version = predecessor
        observed = digest(list(files.items()))
    return current, version, path


def previous_operations_files(files, version, predecessor, operations):
    prefix = f"installation/{operations.VERSIONS_DIR}/{version}/"
    previous = {name: checksum for name, checksum in files.items() if not name.startswith(prefix)}
    previous[f"installation/{operations.SELECTOR}"] = operations.sha256_bytes((predecessor + "\n").encode())
    return previous


def verify_installed_guard(root, *, executing=True):
    operations = sibling("operations")
    selected = operations.selected_digest(root)
    if selected is None:
        raise CutoverBlocked("source must select verified Operations that enforce the fresh-cluster fence")
    directory = root / "operations" / selected
    operations.verify_directory(directory, selected)
    for name in operations.ENTRY_POINTS:
        if operations.read_regular(root / name) != operations.shim_bytes(name):
            raise CutoverBlocked("the installation entry point does not enforce the selected Operations guard")
    if executing:
        for name in ("maintenance.py", "compose.sh", "recovery.py", "fresh_cutover.py", "runtime_identity.py"):
            if operations.read_regular(directory / name) != Path(__file__).with_name(name).read_bytes():
                raise CutoverBlocked("selected Operations do not match the fresh-cluster guard being invoked")


def validation_rows(historical, project, network_id):
    historical.verify_recovery_network(project, network_id)
    network = historical._inspect_network(f"{project}_default")
    rows = historical._verify_target_membership(project, network, stopped_allowed=True)
    services = {}
    for row in rows:
        service = row["Config"]["Labels"]["com.docker.compose.service"]
        published = historical._published_bindings(row)
        if service == "frontend":
            if row["State"]["Running"] is not False or published:
                raise CutoverBlocked("frontend ran or published a port during validation")
            continue
        if (row["State"]["Running"] is not True or row["State"]["Health"]["Status"] != "healthy"
                or published or row["HostConfig"]["RestartPolicy"]["Name"] != "no"
                or set(row["NetworkSettings"]["Networks"]) != {f"{project}_default"}):
            raise CutoverBlocked("validation service health, isolation, or restart policy differs")
        services[service] = row
    core_env = services["core"]["Config"]["Env"]
    if "DEVLOG_RECOVERY_SAFE_MODE=true" not in core_env or any(
        flag + "=false" not in core_env for flag in (
            "REPOSITORY_OBSERVATION_ENABLED", "RETRIEVAL_BACKFILL_ENABLED", "RETRIEVAL_ADR_INDEXING_ENABLED",
        )
    ):
        raise CutoverBlocked("target Core is not in the recovery-safe profile")
    return services


def assert_target_stopped(historical, project):
    rows = historical._target_service_rows(project)
    container_identity(rows)
    if any(row["State"]["Running"] is not False or row["State"]["Restarting"] is not False
           or row["HostConfig"]["RestartPolicy"]["Name"] != "no" for row in rows):
        raise CutoverBlocked("fresh target is not stopped with restart disabled")
    names = {f"{project}_{volume}" for volume in historical.TARGET_PERSISTENT_VOLUMES}
    verify_no_storage_users(historical, rows)
    return digest([container_identity(rows),
                   sorted((row["Id"], row["State"]["StartedAt"], row["State"]["FinishedAt"]) for row in rows),
                   {name: volume_identity(name) for name in sorted(names)}])


def backup_digest(path: Path) -> str:
    info = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1 or info.st_mode & 0o077:
        raise CutoverBlocked("verified backup output permissions or ownership are unsafe")
    _, result = sibling("recovery").digest_file(path)
    if path.stat(follow_symlinks=False) != info:
        # Ignore access-time changes caused by reading the archive.
        after = path.stat(follow_symlinks=False)
        if (after.st_ino, after.st_dev, after.st_ctime_ns) != (info.st_ino, info.st_dev, info.st_ctime_ns):
            raise CutoverBlocked("verified backup changed while its evidence was recorded")
    return result


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


CALLBACK = "/fresh-cluster-validation"
KEYCLOAK_LOGIN_PATHS = {
    "/realms/devlog/.well-known/openid-configuration": {"GET"},
    "/realms/devlog/protocol/openid-connect/auth": {"GET"},
    "/realms/devlog/protocol/openid-connect/token": {"POST"},
    "/realms/devlog/login-actions/authenticate": {"GET", "POST"},
    "/realms/devlog/login-actions/restart": {"GET"},
}


def allowed_login_request(method, path):
    if path in KEYCLOAK_LOGIN_PATHS:
        return method in KEYCLOAK_LOGIN_PATHS[path]
    return (method == "GET" and re.fullmatch(r"/resources/[A-Za-z0-9._/-]+", path)
            and all(part not in {".", "..", ""} for part in path.split("/")[1:]))


def validation_callback_port(configuration):
    value = configuration.get("FRONTEND_PORT", "")
    if not re.fullmatch(r"[1-9][0-9]{3,4}", value):
        raise CutoverBlocked("configured frontend port is invalid for the loopback callback")
    port = int(value)
    if not 1024 <= port <= 65535 or port == ISSUER_PORT:
        raise CutoverBlocked("configured frontend port is invalid for the loopback callback")
    return port


def allowed_login_redirect(location, callback_port):
    parsed = urlsplit(location)
    if (parsed.scheme, parsed.netloc, parsed.path) == ("http", f"devlog.localhost:{callback_port}", CALLBACK):
        return True
    same_issuer = (parsed.scheme, parsed.netloc) in {("", ""), ("http", "devlog.localhost:18084")}
    return same_issuer and any(allowed_login_request(method, parsed.path) for method in ("GET", "POST"))


@contextlib.contextmanager
def keycloak_login_relay(upstream, callback_port, *, port=ISSUER_PORT, upstream_port=ISSUER_PORT):
    """Expose only the existing user's login flow, for the lifetime of the operator check."""
    address = str(IPv4Address(upstream))

    class LoginRelay(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def log_message(self, *_args):
            pass

        def forward(self):
            request = urlsplit(self.path)
            if (request.scheme or request.netloc or self.headers.get("Host") != "devlog.localhost:18084"
                    or not allowed_login_request(self.command, request.path)):
                self.send_error(404)
                return
            length = self.headers.get("Content-Length", "0")
            if (self.headers.get("Transfer-Encoding") or not re.fullmatch(r"[0-9]{1,6}", length)
                    or int(length) > 65536 or self.command == "GET" and int(length) != 0):
                self.send_error(400)
                return
            headers = {"Host": "devlog.localhost:18084"}
            for name in ("Accept", "Accept-Language", "Content-Type", "Cookie", "Origin", "Referer", "User-Agent"):
                if name in self.headers:
                    headers[name] = self.headers[name]
            connection = HTTPConnection(address, upstream_port, timeout=10)
            try:
                body = self.rfile.read(int(length)) if self.command == "POST" else None
                if body is not None and len(body) != int(length):
                    self.send_error(400)
                    return
                connection.request(self.command, self.path, body, headers)
                response = connection.getresponse()
                redirect = response.getheader("Location")
                if redirect and not allowed_login_redirect(redirect, callback_port):
                    self.send_error(403)
                    return
                content = response.read(4 * 1024**2 + 1)
                if len(content) > 4 * 1024**2:
                    self.send_error(502)
                    return
                self.send_response(response.status)
                for name, value in response.getheaders():
                    if name.lower() in {"content-type", "content-security-policy", "location", "set-cookie",
                                        "x-frame-options", "x-content-type-options"}:
                        self.send_header(name, value)
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(content)
            except (OSError, HTTPException, ValueError):
                self.close_connection = True
            finally:
                connection.close()

        do_GET = forward
        do_POST = forward

    with ThreadingHTTPServer(("127.0.0.1", port), LoginRelay) as server:
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join()


def operator_token(callback_port):
    """Run the existing public client's code flow with a one-use localhost callback."""
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    code = []
    callback_host = f"devlog.localhost:{callback_port}"
    redirect_uri = f"http://{callback_host}{CALLBACK}"

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            request = urlsplit(self.path)
            parameters = parse_qs(request.query)
            valid = (self.headers.get("Host") == callback_host and request.path == CALLBACK
                     and parameters.get("state") == [state] and len(parameters.get("code", [])) == 1
                     and "error" not in parameters and not code)
            if valid:
                code.append(parameters["code"][0])
            self.send_response(200 if valid else 400)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(b"Return to the migration terminal.")

        def setup(self):
            super().setup()
            self.connection.settimeout(3)

    opener = build_opener(ProxyHandler({}), NoRedirect())
    # Use the verified loopback binding directly; don't resolve a browser hostname in the tool.
    local_issuer = "http://127.0.0.1:18084/realms/devlog"
    try:
        discovery = Request(local_issuer + "/.well-known/openid-configuration",
                            headers={"Host": "devlog.localhost:18084"})
        with opener.open(discovery, timeout=10) as response:
            if json.loads(response.read(65536)).get("issuer") != ISSUER:
                raise CutoverBlocked("loopback Keycloak issuer differs from the restored installation")
        with HTTPServer(("127.0.0.1", callback_port), Callback) as server:
            server.timeout = 1
            challenge = base64.urlsafe_b64encode(
                hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
            query = urlencode({"client_id": "devlog-core", "response_type": "code", "scope": "openid",
                               "redirect_uri": redirect_uri, "state": state, "code_challenge": challenge,
                               "code_challenge_method": "S256", "prompt": "login"})
            print("Open this URL in a private browser on the migration host and sign in as the existing user:")
            print(f"{ISSUER}/protocol/openid-connect/auth?{query}", flush=True)
            deadline = time.monotonic() + 300
            while not code and time.monotonic() < deadline:
                server.handle_request()
        if not code:
            raise CutoverBlocked("no matching browser callback was received")
        request = Request(local_issuer + "/protocol/openid-connect/token",
                          data=urlencode({"client_id": "devlog-core", "grant_type": "authorization_code",
                                          "redirect_uri": redirect_uri, "code_verifier": verifier,
                                          "code": code[0]}).encode(),
                          headers={"Host": "devlog.localhost:18084"})
        with opener.open(request, timeout=10) as response:
            token = json.loads(response.read(65536))["access_token"]
        if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,16384}", token):
            raise CutoverBlocked("target issuer returned an unusable access token")
        return token, digest(state)
    except (OSError, ValueError, KeyError) as error:
        raise CutoverBlocked("isolated browser login could not be completed") from error


CORE_ACCESS_PROBE = """
import sys, urllib.error, urllib.request
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
token = sys.stdin.read()
for project_id in sys.argv[1:]:
    request = urllib.request.Request(
        "http://core:8080/api/v1/projects/" + project_id + "/agent-sessions?page=0&size=1",
        headers={"Authorization": "Bearer " + token})
    try:
        with opener.open(request, timeout=10) as response:
            print(response.status)
    except urllib.error.HTTPError as error:
        print(error.code)
"""


def verify_browser_access(sql, ai_container, callback_port):
    subject = input("Confirmed Keycloak user subject (UUID): ").strip()
    if not _is_uuid(subject):
        raise CutoverBlocked("the confirmed Keycloak user subject must be a UUID")
    allowed = input("Existing project slug this user can read: ").strip()
    denied = input("Existing project slug this user cannot read: ").strip()
    if allowed == denied or not all(re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,99}", slug)
                                    for slug in (allowed, denied)):
        raise CutoverBlocked("two distinct existing project slugs are required")
    rows = sql(f"""
        SELECT p.slug, p.id, EXISTS (
            SELECT FROM public.project_memberships m
            WHERE m.project_id = p.id AND m.principal_id = '{subject}'
              AND m.role IN ('PROJECT_READER', 'PROJECT_OWNER')
        )
        FROM public.projects p
        WHERE p.slug IN ('{allowed}', '{denied}');
    """)
    projects = {}
    for row in rows:
        fields = row.split("|")
        if len(fields) != 3 or not _is_uuid(fields[1]) or fields[2] not in {"t", "f"}:
            raise CutoverBlocked("target project membership evidence is malformed")
        slug, project_id, membership = fields
        projects[slug] = (project_id, membership)
    if set(projects) != {allowed, denied}:
        raise CutoverBlocked("the representative projects do not both exist on the target")
    allowed_id, allowed_membership = projects[allowed]
    denied_id, denied_membership = projects[denied]
    if allowed_id == denied_id or (allowed_membership, denied_membership) != ("t", "f"):
        raise CutoverBlocked("target memberships do not establish the expected allow and deny pair")

    token, browser_flow = operator_token(callback_port)
    try:
        _, payload, _ = token.split(".")
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        matches_account = isinstance(claims, dict) and claims.get("iss") == ISSUER and claims.get("sub") == subject
    except (ValueError, UnicodeError):
        matches_account = False
    if not matches_account:
        raise CutoverBlocked("the browser login does not match the confirmed Keycloak subject")
    result = subprocess.run(["docker", "exec", "-i", ai_container, "python", "-c",
                             CORE_ACCESS_PROBE, allowed_id, denied_id],
                            input=token.encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            timeout=30, check=False)
    if result.returncode or result.stdout.splitlines() != [b"200", b"404"]:
        raise CutoverBlocked("the signed-in user did not prove the expected Core access and denial")
    return digest(["agent-sessions", browser_flow, ISSUER, subject, allowed_id, denied_id, [200, 404]])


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
    if "failure" in record:
        failure = record["failure"]
        if (record["outcome"] not in {"FAILED_PRE_BOUNDARY", "FORWARD_RECOVERY_REQUIRED"}
                or type(failure) is not dict or set(failure) != {"check", "detail"}
                or failure["check"] not in STAGES or not isinstance(failure["detail"], str)
                or not failure["detail"].isprintable() or len(failure["detail"]) > 300):
            raise CutoverBlocked("cutover journal failure diagnostic is malformed")
    if "targetFence" in record and (
        record["outcome"] != "FORWARD_RECOVERY_REQUIRED" or record["targetFence"] not in {"STOPPED", "UNKNOWN"}
    ):
        raise CutoverBlocked("cutover journal has invalid forward-recovery fencing evidence")
    if record["outcome"] in TERMINAL_OUTCOMES and names and names[-1] != "CUTOVER_COMPLETE" \
            and record["outcome"] == "SUCCEEDED":
        raise CutoverBlocked("cutover journal reports success without a complete final stage")
    if not stages:
        raise CutoverBlocked("cutover journal has no authorization stage")
    for index, entry in enumerate(stages):
        evidence = entry.get("evidence") if isinstance(entry, dict) else None
        if not isinstance(evidence, dict) or evidence.get("operationId") != record["operationId"]:
            raise CutoverBlocked("cutover journal evidence is not bound to its operation")
        for key, predicate in stage_rules(names[index], binding).items():
            if key not in evidence or not predicate(evidence[key]):
                raise CutoverBlocked(f"cutover journal evidence field {key} is malformed")
    if stages:
        auth = stages[0]["evidence"]
        if ("v109Release" in binding or "v109Release" in auth) and (
                binding.get("v109Release") != V109_RELEASE or auth.get("v109Release") != V109_RELEASE):
            raise CutoverBlocked("V109 source identity is not bound to preparation")
        if (binding.get("operationId") != record["operationId"]
                or binding.get("installationId") != auth.get("targetInstallationId")
                or binding.get("sourceVolumeIdentity") != auth.get("sourceVolumeIdentity")
                or binding.get("targetDestinationSha256") != auth.get("targetDestinationSha256")):
            raise CutoverBlocked("cutover journal authorization binding conflicts with its evidence")
        if ("preparation" in auth or "preparation" in binding) and (
                not _preparation_evidence(auth.get("preparation"))
                or auth["preparation"] != binding.get("preparation")
                or auth["preparation"]["volumeIdentities"]["postgres-data"] != binding["sourceVolumeIdentity"]):
            raise CutoverBlocked("cutover journal source observation conflicts with its authorization")
    by_stage = {entry["stage"]: entry["evidence"] for entry in stages}
    checks = (
        ("SOURCE_FENCED", "sourceVolumeIdentity", "sourceVolumeIdentity"),
        ("SOURCE_FENCED", "sourceStoppedAt", "sourceStoppedAt"),
        ("SOURCE_FENCED", "sourceFenceSha256", "sourceFenceSha256"),
        ("AUTHORIZED", "sourceContainersSha256", "sourceContainersSha256"),
        ("AUTHORIZED", "sourceConfigurationSha256", "sourceConfigurationSha256"),
        ("SOURCE_BACKUP_VERIFIED", "sourceIntegritySha256", "sourceIntegritySha256"),
        ("SOURCE_BACKUP_VERIFIED", "backupSetId", "backupSetId"),
        ("TARGET_RECONSTRUCTED", "targetProject", "targetProject"),
        ("TARGET_RECONSTRUCTED", "targetVolumeIdentity", "targetVolumeIdentity"),
    )
    for stage, evidence_key, binding_key in checks:
        if stage in by_stage and binding.get(binding_key) != by_stage[stage].get(evidence_key):
            raise CutoverBlocked(f"cutover journal {binding_key} conflicts with its stage evidence")
    relational_checks = (
        ("SOURCE_FENCED", "sourceVolumeIdentity", "AUTHORIZED", "sourceVolumeIdentity"),
        ("SOURCE_BACKUP_VERIFIED", "sourceVolumeIdentity", "SOURCE_FENCED", "sourceVolumeIdentity"),
        ("SOURCE_BACKUP_VERIFIED", "backupSourceStoppedAt", "SOURCE_FENCED", "sourceStoppedAt"),
        ("TARGET_RECONSTRUCTED", "backupSetId", "SOURCE_BACKUP_VERIFIED", "backupSetId"),
        ("TARGET_VALIDATED", "targetProject", "TARGET_RECONSTRUCTED", "targetProject"),
    )
    for left_stage, left_key, right_stage, right_key in relational_checks:
        if (left_stage in by_stage and right_stage in by_stage
                and by_stage[left_stage].get(left_key) != by_stage[right_stage].get(right_key)):
            raise CutoverBlocked(f"cutover journal {left_stage} conflicts with {right_stage} evidence")
    if "CUTOVER_AUTHORIZED" in by_stage:
        evidence = by_stage["CUTOVER_AUTHORIZED"]
        expected = {
            "boundOperationId": record["operationId"],
            "boundInstallationId": binding.get("installationId"),
            "boundSourceVolumeIdentity": binding.get("sourceVolumeIdentity"),
            "boundBackupSetId": binding.get("backupSetId"),
            "boundTargetProject": binding.get("targetProject"),
            "boundTargetVolumeIdentity": binding.get("targetVolumeIdentity"),
        }
        if any(evidence.get(key) != value for key, value in expected.items()):
            raise CutoverBlocked("cutover journal authorization conflicts with its bound identities")
    if "TARGET_ACTIVATED" in by_stage and \
            by_stage["TARGET_ACTIVATED"].get("activatedProject") != binding.get("targetProject"):
        raise CutoverBlocked("cutover journal activation conflicts with its bound target")
    if "CUTOVER_COMPLETE" in by_stage and (
        by_stage["CUTOVER_COMPLETE"]["volumeIdentities"]["postgres-data"] != binding["targetVolumeIdentity"]
    ):
        raise CutoverBlocked("completed Compose volumes conflict with the reconstructed target")


def _boundary_crossed(record: dict) -> bool:
    return any(entry["stage"] == BOUNDARY_STAGE for entry in record["stages"])


def source_was_fenced(record: dict) -> bool:
    return any(entry["stage"] == "SOURCE_FENCED" for entry in record["stages"])


def source_recovery_start_allowed(record: dict | None, recovery: dict | None) -> bool:
    """The Compose guard's rule: a terminal pre-boundary failure with a durable, matching start intent."""
    if (not record or record.get("outcome") != "FAILED_PRE_BOUNDARY" or not record.get("stages")
            or _boundary_crossed(record) or not recovery or recovery["state"] != "IN_PROGRESS"
            or recovery["operationId"] != record["operationId"]
            or recovery["events"][-1]["stage"] != "SOURCE_START_REQUESTED"):
        return False
    authorized = recovery["events"][-2]["evidence"].get("sourceFenceSha256")
    if source_was_fenced(record):
        return authorized == record["binding"]["sourceFenceSha256"]
    return _is_sha256(authorized) and "sourceFenceSha256" not in record["binding"]


def source_recovery_preconditions(record: dict, observation: dict, *, target_closed: bool,
                                  now: float, resuming: bool = False) -> None:
    """Fail closed before source recovery unless the original source is proven safe to start.

    Any stop before the write boundary qualifies: a recorded failure, or an operation still in progress
    that the operator gives up or whose process died. The caller holds the maintenance lock, so no
    preparation or activation is running, and records the abandonment before starting the source."""
    if (record.get("outcome") not in {"IN_PROGRESS", "FAILED_PRE_BOUNDARY"}
            or not record.get("stages")
            or _boundary_crossed(record)):
        raise CutoverBlocked("source recovery is only allowed before the write boundary was recorded")
    if not target_closed:
        raise CutoverBlocked("the fresh target is not proven closed; source recovery is blocked")
    if not _observation_fresh(observation, now):
        raise CutoverBlocked("source recovery observation is stale")
    binding = record["binding"]
    if observation.get("operationId") != record["operationId"]:
        raise CutoverBlocked("source recovery observation belongs to a different operation")
    if observation.get("containerIdentityMatches") is not True:
        raise CutoverBlocked("source container or mount identity conflicts with the failed operation")
    if observation.get("sourceVolumeIdentity") != binding.get("sourceVolumeIdentity"):
        raise CutoverBlocked("source PostgreSQL volume identity conflicts with the failed operation")
    if observation.get("sourceVolumeIdentitiesMatch") is not True:
        raise CutoverBlocked("complete source volume identities are not established")
    if source_was_fenced(record):
        if observation.get("sourceFenceSha256") != binding.get("sourceFenceSha256"):
            raise CutoverBlocked("complete source volume identities and stopped state do not match the journaled fence")
    elif "preparation" not in binding or not _is_sha256(observation.get("sourceFenceSha256")):
        # The stop itself was interrupted: only the full observation taken at authorization can vouch for it.
        raise CutoverBlocked("an interrupted source stop requires the complete authorized source observation")
    if observation.get("sourceHistoricalConfigurationSha256") != binding.get("sourceConfigurationSha256"):
        raise CutoverBlocked("source configuration differs from the failed operation")
    if observation.get("sourceReleaseVerified") is not True:
        raise CutoverBlocked("source release identity is not verified")
    if source_was_fenced(record) and not resuming and observation.get("allSourceServicesStopped") is not True:
        raise CutoverBlocked("source services are not all stopped before recovery")
    if observation.get("sourceStateSafe") is not True:
        raise CutoverBlocked("source container state or restart policy is conflicting")


def source_recovery_journal_path(root, *, create=False):
    record = read_journal(root)
    if record and "preparation" in record["binding"]:
        return history_directory(root, create=create) / f"{record['operationId']}.recovery.json"
    return root / SOURCE_RECOVERY_JOURNAL_NAME


def read_source_recovery_journal(root: Path) -> dict | None:
    path = source_recovery_journal_path(root)
    if path.is_symlink():
        raise CutoverBlocked("source recovery journal path is a symlink")
    if not path.exists():
        return None
    try:
        info = path.stat(follow_symlinks=False)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) & 0o077):
            raise CutoverBlocked("source recovery journal permissions or ownership are unsafe")
        record = json.loads(path.read_text(encoding="utf-8"))
    except CutoverBlocked:
        raise
    except (OSError, ValueError):
        raise CutoverBlocked("source recovery journal is unreadable or malformed")
    if (type(record) is not dict or record.get("version") != 1
            or not _is_uuid(record.get("operationId"))
            or not _is_uuid(record.get("recoveryId"))
            or record.get("state") not in {"IN_PROGRESS", "SUCCEEDED"}
            or type(record.get("events")) is not list or not record["events"]):
        raise CutoverBlocked("source recovery journal is malformed")
    if any(type(event) is not dict or event.get("stage") not in {
        "AUTHORIZED", "SOURCE_START_REQUESTED", "SOURCE_VERIFIED",
    } or type(event.get("evidence")) is not dict for event in record["events"]):
        raise CutoverBlocked("source recovery journal contains an invalid event")
    expected_next = {"AUTHORIZED"}
    last_authorization = None
    for event in record["events"]:
        stage = event["stage"]
        if stage not in expected_next:
            raise CutoverBlocked("source recovery journal event ordering is invalid")
        evidence = event["evidence"]
        if stage == "AUTHORIZED":
            if (not _is_sha256(evidence.get("authorizationSha256"))
                    or not isinstance(evidence.get("installationId"), str)
                    or not evidence["installationId"].startswith("devlog-")
                    or not _is_sha256(evidence.get("sourceContainerIdentitySha256"))
                    or not _is_sha256(evidence.get("sourceConfigurationSha256"))
                    or ("sourceFenceSha256" in evidence and not _is_sha256(evidence["sourceFenceSha256"]))
                    or type(evidence.get("sourceVolumeIdentities")) is not dict
                    or set(evidence.get("sourceVolumeIdentities", {}))
                    != {"postgres-data", "keycloak-data", "ai-data", "core-workspaces"}
                    or any(not _is_sha256(identity)
                           for identity in evidence.get("sourceVolumeIdentities", {}).values())
                    or not _is_int(evidence.get("observedAt"))):
                raise CutoverBlocked("source recovery authorization evidence is incomplete")
            last_authorization = evidence
            expected_next = {"AUTHORIZED", "SOURCE_START_REQUESTED"}
        elif stage == "SOURCE_START_REQUESTED":
            if (evidence.get("operationId") != record["operationId"]
                    or evidence.get("recoveryId") != record["recoveryId"]
                    or not _is_sha256(evidence.get("sourceContainerIdentitySha256"))
                    or evidence.get("sourceContainerIdentitySha256")
                    != last_authorization["sourceContainerIdentitySha256"]):
                raise CutoverBlocked("source recovery start intent is not bound to the operation")
            expected_next = {"AUTHORIZED", "SOURCE_VERIFIED"}
        else:
            if (evidence.get("sourceHealthy") is not True
                    or evidence.get("servicesHealthy") != len((*VALIDATION_SERVICES, "frontend"))
                    or evidence.get("sourceContainerIdentitySha256")
                    != last_authorization["sourceContainerIdentitySha256"]
                    or evidence.get("sourceConfigurationSha256")
                    != last_authorization["sourceConfigurationSha256"]
                    or evidence.get("sourceVolumeIdentities")
                    != last_authorization["sourceVolumeIdentities"]
                    or not _is_sha256(evidence.get("releaseManifestSha256"))):
                raise CutoverBlocked("source recovery verification evidence is incomplete")
            expected_next = set()
    if record["events"][-1].get("stage") not in {
        "AUTHORIZED", "SOURCE_START_REQUESTED", "SOURCE_VERIFIED",
    }:
        raise CutoverBlocked("source recovery journal has an unknown last stage")
    if (record["state"] == "SUCCEEDED") != (record["events"][-1]["stage"] == "SOURCE_VERIFIED"):
        raise CutoverBlocked("source recovery outcome conflicts with its last proven stage")
    return record


def _append_source_recovery_event(root: Path, record: dict, stage: str, evidence: dict) -> dict:
    if stage not in {"AUTHORIZED", "SOURCE_START_REQUESTED", "SOURCE_VERIFIED"}:
        raise CutoverBlocked("unknown source recovery stage")
    updated = json.loads(json.dumps(record))
    last_stage = updated["events"][-1]["stage"] if updated["events"] else None
    allowed = {
        None: {"AUTHORIZED"},
        "AUTHORIZED": {"AUTHORIZED", "SOURCE_START_REQUESTED"},
        "SOURCE_START_REQUESTED": {"AUTHORIZED", "SOURCE_VERIFIED"},
        "SOURCE_VERIFIED": set(),
    }
    if stage not in allowed.get(last_stage, set()):
        raise CutoverBlocked("source recovery event ordering is invalid")
    if stage == "SOURCE_START_REQUESTED":
        authorization = next(
            item["evidence"] for item in reversed(updated["events"])
            if item["stage"] == "AUTHORIZED"
        )
        if (evidence.get("operationId") != updated["operationId"]
                or evidence.get("recoveryId") != updated["recoveryId"]
                or evidence.get("sourceContainerIdentitySha256")
                != authorization.get("sourceContainerIdentitySha256")):
            raise CutoverBlocked("source recovery start intent is not identity-bound")
    elif stage == "SOURCE_VERIFIED":
        authorization = next(
            item["evidence"] for item in reversed(updated["events"])
            if item["stage"] == "AUTHORIZED"
        )
        if (evidence.get("sourceHealthy") is not True
                or evidence.get("servicesHealthy") != len((*VALIDATION_SERVICES, "frontend"))
                or evidence.get("sourceContainerIdentitySha256")
                != authorization.get("sourceContainerIdentitySha256")
                or evidence.get("sourceConfigurationSha256")
                != authorization.get("sourceConfigurationSha256")
                or evidence.get("sourceVolumeIdentities")
                != authorization.get("sourceVolumeIdentities")
                or not _is_sha256(evidence.get("releaseManifestSha256"))):
            raise CutoverBlocked("source recovery verification evidence is incomplete")
    elif (
        not _is_sha256(evidence.get("authorizationSha256"))
        or not _is_sha256(evidence.get("sourceFenceSha256"))
        or not isinstance(evidence.get("installationId"), str)
        or not evidence["installationId"].startswith("devlog-")
        or not _is_sha256(evidence.get("sourceContainerIdentitySha256"))
        or not _is_sha256(evidence.get("sourceConfigurationSha256"))
        or type(evidence.get("sourceVolumeIdentities")) is not dict
        or set(evidence.get("sourceVolumeIdentities", {}))
        != {"postgres-data", "keycloak-data", "ai-data", "core-workspaces"}
        or any(not _is_sha256(identity)
               for identity in evidence.get("sourceVolumeIdentities", {}).values())
        or not _is_int(evidence.get("observedAt"))
    ):
        raise CutoverBlocked("source recovery authorization evidence is incomplete")
    updated["events"].append({"stage": stage, "evidence": evidence})
    updated["state"] = "SUCCEEDED" if stage == "SOURCE_VERIFIED" else "IN_PROGRESS"
    path = source_recovery_journal_path(root, create=True)
    _write(path.parent, updated, path.name)
    record.clear()
    record.update(updated)
    return record


def source_recovery_succeeded(root: Path, record: dict | None) -> bool:
    if not record or record.get("outcome") != "FAILED_PRE_BOUNDARY":
        return False
    recovery = read_source_recovery_journal(root)
    return bool(recovery and recovery["state"] == "SUCCEEDED"
                and recovery["operationId"] == record["operationId"])


def is_pre_fence_failure(record):
    return bool(record and record["outcome"] == "FAILED_PRE_BOUNDARY" and record["stages"]
                and record["stages"][-1]["stage"] == "MAINTENANCE_LOCKED")


def pre_fence_receipt_path(root, record):
    return history_directory(root) / f"{record['operationId']}.pre-fence.json"


def source_failure_resolved(root, record):
    if not is_pre_fence_failure(record):
        return source_recovery_succeeded(root, record)
    path = pre_fence_receipt_path(root, record)
    if not os.path.lexists(path):
        # An interrupted source stop has no never-fenced receipt; its verified recovery resolves it.
        return source_recovery_succeeded(root, record)
    try:
        receipt = json.loads(read_private_evidence(path))
        if (receipt["version"] != 1 or receipt["operationId"] != record["operationId"]
                or receipt["result"] != "SOURCE_NEVER_FENCED"
                or receipt["failedJournalSha256"] != hashlib.sha256(read_private_evidence(root / JOURNAL_NAME)).hexdigest()
                or not _is_sha256(receipt["configurationSha256"])
                or not _preparation_evidence(receipt["sourceObservation"])
                or receipt["sourceObservation"]["volumeIdentities"]["postgres-data"]
                != record["binding"]["sourceVolumeIdentity"]):
            raise ValueError
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise CutoverBlocked("pre-fence reconciliation evidence does not match the retained failure") from error
    return True


def resolved_source_observation(root, record):
    """Identities of the source proven when its pre-boundary failure was resolved."""
    if not source_failure_resolved(root, record) or _boundary_crossed(record):
        raise CutoverBlocked("the original source is not reconciled")
    if is_pre_fence_failure(record) and os.path.lexists(pre_fence_receipt_path(root, record)):
        observed = json.loads(read_private_evidence(pre_fence_receipt_path(root, record)))["sourceObservation"]
        return {"volumeIdentities": observed["volumeIdentities"],
                "sourceContainersSha256": record["binding"]["sourceContainersSha256"],
                "runningIdentitySha256": observed["runningIdentitySha256"]}
    verified = read_source_recovery_journal(root)["events"][-1]["evidence"]
    return {"volumeIdentities": verified["sourceVolumeIdentities"],
            "sourceContainersSha256": verified["sourceContainerIdentitySha256"]}


def _archive_recovered_failure(root: Path, record: dict) -> None:
    """Preserve the exact terminal journal before a separately authorized retry replaces it."""
    if not source_failure_resolved(root, record) or _boundary_crossed(record):
        raise CutoverBlocked("the previous terminal journal has no verified reconciliation")
    history = history_directory(root, create=True)
    archived = history / f"{record['operationId']}.json"
    original = read_private_evidence(root / JOURNAL_NAME)
    if not os.path.lexists(archived):
        write_new_evidence(archived, original)
    if read_private_evidence(archived) != original or read_journal(root) != record:
        raise CutoverBlocked("terminal journal preservation could not be verified")


def history_directory(root, *, create=False):
    history = root / HISTORY_DIRECTORY
    if history.is_symlink():
        raise CutoverBlocked("fresh cutover history path is a symlink")
    if create:
        history.mkdir(mode=0o700, exist_ok=True)
    if history.exists():
        info = history.stat(follow_symlinks=False)
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
            raise CutoverBlocked("fresh cutover history directory permissions or ownership are unsafe")
    return history


def read_private_evidence(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) & 0o077):
            raise CutoverBlocked("fresh cutover evidence permissions or ownership are unsafe")
        return stream.read()


def write_new_evidence(path, payload):
    descriptor, temporary = tempfile.mkstemp(prefix=".journal.", dir=path.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path, follow_symlinks=False)
        os.unlink(temporary)
        directory = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def run_source_recovery(root: Path, actions, operation_id: str, confirmation: str,
                        *, clock=time.time) -> dict:
    """Return to the original source after any explicitly confirmed stop before the write boundary."""
    if not _is_uuid(operation_id):
        raise CutoverBlocked("source recovery operation identity is malformed")
    descriptor = actions.acquire_lock()
    try:
        original = read_journal(root)
        if original is None or original["operationId"] != operation_id:
            raise CutoverBlocked("source recovery operation does not match the durable cutover journal")
        recovery = read_source_recovery_journal(root)
        if recovery is not None and recovery["operationId"] != operation_id:
            raise CutoverBlocked("another cutover operation already owns the source recovery journal")
        if recovery is not None and recovery["state"] == "SUCCEEDED":
            raise CutoverBlocked("source recovery is already verified; reconcile instead of restarting it")
        if source_failure_resolved(root, original):
            raise CutoverBlocked("this failure is already reconciled; the source needs no recovery")

        def established():
            target = actions.observe_target(original)
            observation = actions.observe(original, recovery)
            source_recovery_preconditions(original, observation, target_closed=target["attributed"],
                                          now=clock(), resuming=recovery is not None)
            return target, observation

        target, observation = established()
        if hasattr(actions, "display_observation"):
            actions.display_observation(original, observation, recovery, target)
        challenge = actions.authorization_challenge(original, observation, recovery, target)
        if confirmation is None:
            print(f"Source: {root}\nType exactly:\n{challenge}")
            confirmation = input("> ")
        if confirmation != challenge:
            raise CutoverBlocked(f"source recovery requires exact confirmation: {challenge}")
        # Operator review may take time. Re-establish every live predicate after
        # confirmation and before recording intent or starting any source service.
        target, observation = established()
        if actions.authorization_challenge(original, observation, recovery, target) != challenge:
            raise CutoverBlocked("source identity changed after operator confirmation; no service was started")
        if original["outcome"] == "IN_PROGRESS":
            # First and durably: activation requires IN_PROGRESS, so this target can never be opened again,
            # whatever happens next. A failure below stays resumable by this same command.
            terminate(root, original, "FAILED_PRE_BOUNDARY", failure={
                "check": STAGES[len(original["stages"])],
                "detail": "operator returned to the source before activation; this target can never be activated",
            })
        if target["running"]:
            actions.close_target(target)
        target, observation = established()
        if target["running"]:
            raise CutoverBlocked("the fresh target could not be proven stopped; no source service was started")
        if recovery is None:
            recovery = {
                "version": 1,
                "operationId": operation_id,
                "recoveryId": str(uuid.uuid4()),
                "state": "IN_PROGRESS",
                "events": [],
            }
        authorization = {
            "authorizationSha256": hashlib.sha256(challenge.encode("utf-8")).hexdigest(),
            "installationId": original["binding"]["installationId"],
            "observedAt": observation["observedAt"],
            "sourceContainerIdentitySha256": observation["sourceContainerIdentitySha256"],
            "sourceConfigurationSha256": observation["sourceConfigurationSha256"],
            "sourceFenceSha256": observation["sourceFenceSha256"],
            "sourceVolumeIdentities": observation["sourceVolumeIdentities"],
        }
        _append_source_recovery_event(root, recovery, "AUTHORIZED", authorization)
        _append_source_recovery_event(root, recovery, "SOURCE_START_REQUESTED", {
            "operationId": operation_id,
            "recoveryId": recovery["recoveryId"],
            "sourceContainerIdentitySha256": observation["sourceContainerIdentitySha256"],
        })
        actions.start_source(descriptor, recovery)
        verified = actions.verify_source(original, recovery)
        if verified.get("sourceHealthy") is not True:
            raise CutoverBlocked("source recovery did not prove all original services healthy")
        _append_source_recovery_event(root, recovery, "SOURCE_VERIFIED", verified)
        return recovery
    finally:
        actions.close(descriptor)


class SourceRecoveryObservation:
    """Read-only prerequisites shared by diagnosis and source recovery."""

    def __init__(self, root: Path, *, backup_output: Path, target_destination: Path,
                 source_volume_identities: dict | None, expected_release_manifest: str,
                 compose: Path | None = None):
        self.root = root
        self.backup_output = backup_output
        self.target_destination = target_destination
        self.source_volume_identities = source_volume_identities
        self.expected_release_manifest = expected_release_manifest
        self.compose = compose or self.root / "compose.sh"

    def observe_target(self, original: dict) -> dict:
        """Attribute every retained artifact to this operation and list what still runs. It changes nothing.

        The backup, destination, containers and volumes stay in place. The journal proves that the target
        never opened to writes; this observation proves which services must be stopped, if any."""
        if _boundary_crossed(original):
            # After activation the destination carries a released binding: name the real reason first.
            raise CutoverBlocked("source recovery is only allowed before the write boundary was recorded")
        binding = original["binding"]
        reached = len(original["stages"])
        if os.path.lexists(self.root / TARGET_BINDING_NAME):
            raise CutoverBlocked("a released destination cannot be recovered as a cutover source")
        if (destination_digest(self.target_destination) != binding.get("targetDestinationSha256")
                or ("preparation" in binding
                    and destination_digest(self.backup_output) != binding["preparation"]["backupPathSha256"])):
            raise CutoverBlocked("backup or destination path differs from the authorized operation")
        if any(path.is_symlink() for path in (self.backup_output, self.target_destination)):
            raise CutoverBlocked("backup or destination is a symlink")
        backup, destination = self.backup_output.exists(), self.target_destination.exists()
        if (backup and reached < STAGES.index("SOURCE_FENCED") + 1
                or destination and reached < STAGES.index("SOURCE_BACKUP_VERIFIED") + 1):
            raise CutoverBlocked("a backup or destination exists that this operation never created")
        project = binding.get("targetProject")
        if destination and os.path.lexists(self.target_destination / TARGET_BINDING_NAME):
            retained = sibling("runtime_identity").read_binding(self.target_destination)
            if (retained.get("source") != str(self.root) or retained["operationId"] != original["operationId"]
                    or project not in {None, retained["project"]}):
                raise CutoverBlocked("fresh destination does not belong to this operation")
            project = retained["project"]
        cutoff = binding.get("sourceStoppedAt")
        if cutoff is None and "preparation" in binding:
            cutoff = binding["preparation"]["observedAt"]
        containers, volumes, running_mounts = self.restore_resources(cutoff, project)
        if reached < STAGES.index("SOURCE_BACKUP_VERIFIED") + 1 and (containers or volumes):
            raise CutoverBlocked("reconstruction resources exist that this operation never created")
        if ("targetVolumeIdentity" in binding and f"{project}_postgres-data" in volumes
                and volume_identity(f"{project}_postgres-data") != binding["targetVolumeIdentity"]):
            raise CutoverBlocked("fresh target volume differs from the reconstructed one")
        running = {identifier: owner for identifier, (owner, active) in containers.items() if active}
        if (any(owner != project for owner in running.values())
                or any(identifier not in running for identifier in running_mounts)):
            raise CutoverBlocked("an unidentified container still uses reconstruction resources")
        return {"attributed": True, "project": project, "running": sorted(running),
                "backupRetained": backup, "destinationRetained": destination,
                "containers": len(containers), "volumes": len(volumes)}

    @staticmethod
    def restore_resources(cutoff, project):
        """Isolated-restore containers and volumes created since the cutoff, or named by this operation."""
        if not _is_int(cutoff):
            raise CutoverBlocked("the source stop time is unavailable")

        def created(value):
            # Python 3.10 accepts at most microseconds; Docker reports nanoseconds.
            value = re.sub(r"(\.\d{6})\d+", r"\1", value.replace("Z", "+00:00"))
            return int(datetime.datetime.fromisoformat(value).timestamp())

        def owner(name, labels):
            label = str((labels or {}).get("com.docker.compose.project", ""))
            match = re.match(r"dlrestore-[0-9a-f]{16}(?=$|[-_])", name.lstrip("/"))
            return label if label.startswith("dlrestore-") else match.group() if match else None

        try:
            names = docker("volume", "ls", "-q").decode("ascii").split()
            volumes = {item["Name"] for item in (json.loads(docker("volume", "inspect", *names)) if names else [])
                       if (found := owner(item["Name"], item.get("Labels")))
                       and (found == project or created(item["CreatedAt"]) >= cutoff)}
            ids = docker("ps", "-aq", "--no-trunc").decode("ascii").split()
            containers, mounting = {}, set()
            for item in json.loads(docker("inspect", *ids)) if ids else []:
                state = item["State"]
                active = (state["Running"] is not False or state["Restarting"] is not False
                          or item["HostConfig"]["RestartPolicy"]["Name"] not in {"no", ""})
                found = owner(item["Name"], item["Config"].get("Labels"))
                if found and (found == project or created(item["Created"]) >= cutoff):
                    containers[item["Id"]] = (found, active)
                if active and any(mount.get("Name") in volumes for mount in item["Mounts"]):
                    mounting.add(item["Id"])
        except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired) as error:
            raise CutoverBlocked("reconstruction resources could not be observed") from error
        return containers, volumes, mounting

    def no_restore_resources_since(self, cutoff):
        if not _is_int(cutoff):
            return False
        containers = subprocess.run(
            ["docker", "ps", "-aq", "--filter", "label=com.docker.compose.project"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        volumes = subprocess.run(
            ["docker", "volume", "ls", "-q"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        if containers.returncode or volumes.returncode:
            return False
        ids = containers.stdout.decode("ascii", "strict").split()
        observed_containers = subprocess.run(
            ["docker", "inspect", *ids], stdin=subprocess.DEVNULL,
            capture_output=True, timeout=60, check=False,
        ) if ids else subprocess.CompletedProcess([], 0, stdout=b"[]")
        names = volumes.stdout.decode("ascii", "strict").split()
        observed_volumes = subprocess.run(
            ["docker", "volume", "inspect", *names], stdin=subprocess.DEVNULL,
            capture_output=True, timeout=60, check=False,
        ) if names else subprocess.CompletedProcess([], 0, stdout=b"[]")
        if observed_containers.returncode or observed_volumes.returncode:
            return False
        try:
            for item in json.loads(observed_containers.stdout):
                labels = item.get("Config", {}).get("Labels") or {}
                created = int(datetime.datetime.fromisoformat(
                    item["Created"].replace("Z", "+00:00"),
                ).timestamp())
                if str(labels.get("com.docker.compose.project", "")).startswith("dlrestore-") \
                        and created >= cutoff:
                    return False
            for item in json.loads(observed_volumes.stdout):
                labels = item.get("Labels") or {}
                created = int(datetime.datetime.fromisoformat(
                    item["CreatedAt"].replace("Z", "+00:00"),
                ).timestamp())
                if str(labels.get("com.docker.compose.project", "")).startswith("dlrestore-") \
                        and created >= cutoff:
                    return False
        except (ValueError, KeyError, TypeError, UnicodeError):
            return False
        return True

    def _expected_restart_policies(self) -> dict[str, str]:
        release_digest = (self.root / ".active-release").read_text(encoding="ascii").strip()
        if release_digest != self.expected_release_manifest:
            raise CutoverBlocked("source release selector changed during recovery")
        compose_file = self.root / "releases" / release_digest / "compose.yaml"
        manifest = self.root / "releases" / release_digest / "release-manifest.json"
        if (compose_file.is_symlink() or not compose_file.is_file()
                or manifest.is_symlink() or not manifest.is_file()
                or hashlib.sha256(manifest.read_bytes()).hexdigest() != release_digest):
            raise CutoverBlocked("immutable source release inputs cannot be verified")
        command = subprocess.run(
            ["bash", str(self.compose), "source-recovery-config"],
            cwd=self.root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=30, check=False,
            env=dict(os.environ, DEVLOG_INSTALL_ROOT=str(self.root)),
        )
        if command.returncode:
            raise CutoverBlocked("source Compose release configuration cannot be read")
        try:
            config = json.loads(command.stdout)
            services = config["services"]
            if config["name"] != sibling("maintenance").installation_identity(self.root):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            raise CutoverBlocked("source Compose service configuration is malformed")
        if set(services) != {*VALIDATION_SERVICES, "frontend"}:
            raise CutoverBlocked("source Compose service inventory differs from the recovery contract")
        expected = {}
        for service in services:
            restart = services.get(service, {}).get("restart")
            if not isinstance(restart, str) or not restart:
                raise CutoverBlocked("source release does not define a restart policy for every service")
            expected[service] = restart
        return expected

    def observe(self, original: dict, recovery: dict | None) -> dict:
        historical = sibling("historical_migration")
        operations = sibling("operations")
        selected = operations.classify(self.root)
        binding = original["binding"]
        installation = binding["installationId"]
        if selected.state != "SELECTED" or sibling("maintenance").installation_identity(self.root) != installation:
            raise CutoverBlocked("source installation or Operations selection conflicts with the failed operation")
        rows = historical._target_service_rows(installation)
        current_identity = container_identity(rows)
        identity_matches = current_identity == binding["sourceContainersSha256"] or \
            legacy_container_identity_matches(
                rows, binding["sourceContainersSha256"],
            )
        expected_services = {*VALIDATION_SERVICES, "frontend"}
        by_service = {row["Config"]["Labels"]["com.docker.compose.service"]: row for row in rows}
        if set(by_service) != expected_services:
            identity_matches = False
        policies = self._expected_restart_policies()
        state_safe = set(by_service) == expected_services and all(
            row["State"]["Restarting"] is False
            and row["State"]["Status"] not in {"paused", "removing", "dead"}
            and row["HostConfig"]["RestartPolicy"]["Name"] in {"no", policies.get(name)}
            for name, row in by_service.items()
        )
        release_digest = (self.root / ".active-release").read_text(encoding="ascii").strip()
        historical.verified_release_provenance(self.root, release_digest)
        historical._require_maintenance_compose_profile(self.root, release_digest)
        current_volumes = sibling("runtime_identity").volume_inventory(installation)
        if selected.manifest["source"]["repository"] == operations.LOCAL_CANDIDATE_REPOSITORY:
            sibling("operations_candidate").verify_containers(self.root, release_digest, rows, current_volumes, operations)
        if "preparation" in binding:
            source_configuration = configuration_digest(self.root, sibling("recovery"))
            if source_configuration != binding["sourceConfigurationSha256"]:
                raise CutoverBlocked("source configuration differs from the failed operation")
            historical_operations, transitions = selected.digest, []
        else:
            source_configuration, historical_operations, transitions = recovery_configuration(
                self.root, binding["sourceConfigurationSha256"], operations, selected,
            )
        all_stopped = all(row["State"]["Running"] is False for row in rows)
        # Starting containers replaces their stop timestamps. After a recorded
        # start intent the original fence is recoverable only from the last
        # pre-start observation that authenticated it and bound all volumes.
        started = None
        if recovery is not None:
            for index, event in enumerate(recovery["events"]):
                if event["stage"] == "SOURCE_START_REQUESTED":
                    started = recovery["events"][index - 1]["evidence"]
        fence = None
        if started is not None:
            if (started["sourceVolumeIdentities"] == current_volumes
                    and started["sourceContainerIdentitySha256"] == current_identity
                    and started["sourceConfigurationSha256"] == source_configuration):
                fence = started.get("sourceFenceSha256")
        elif not source_was_fenced(original) or (
                all_stopped and all(row["HostConfig"]["RestartPolicy"]["Name"] == "no" for row in rows)):
            fence = source_fence_digest(rows, {f"{installation}_{name}": value for name, value in current_volumes.items()})
        verify_no_storage_users(
            historical, rows, original_services_allowed=identity_matches and (
                not source_was_fenced(original)
                or started is not None and fence == binding["sourceFenceSha256"]
            ),
        )
        return {
            "observedAt": int(time.time()),
            "operationId": original["operationId"],
            "containerIdentityMatches": identity_matches,
            "sourceContainerIdentitySha256": current_identity,
            "sourceVolumeIdentity": current_volumes.get("postgres-data"),
            "sourceVolumeIdentities": current_volumes,
            "sourceVolumeIdentitiesMatch": (
                (self.source_volume_identities is None or current_volumes == self.source_volume_identities)
                and ("preparation" not in binding or current_volumes == binding["preparation"]["volumeIdentities"])
            ),
            "sourceFenceSha256": fence,
            "sourceConfigurationSha256": source_configuration,
            "sourceHistoricalConfigurationSha256": binding["sourceConfigurationSha256"],
            "historicalOperationsManifestSha256": historical_operations,
            "operationsTransitions": transitions,
            "sourceReleaseVerified": (
                release_digest == self.expected_release_manifest
                and re.fullmatch(r"[0-9a-f]{64}", release_digest) is not None
            ),
            "allSourceServicesStopped": all_stopped,
            "sourceStateSafe": state_safe,
        }


def observe_pre_fence_failure(observer, record):
    """Prove that the source never stopped, so no later preparation step could run."""
    if not is_pre_fence_failure(record):
        raise CutoverBlocked("pre-fence reconciliation requires a terminal MAINTENANCE_LOCKED failure")
    root = observer.root
    binding = record["binding"]
    historical = sibling("historical_migration")
    recovery = sibling("recovery")
    installation = sibling("maintenance").installation_identity(root)
    if installation != binding["installationId"] or os.path.lexists(root / TARGET_BINDING_NAME):
        raise CutoverBlocked("pre-fence source installation identity differs")
    if (destination_digest(observer.target_destination) != binding["targetDestinationSha256"]
            or any(os.path.lexists(path) for path in (observer.backup_output, observer.target_destination))):
        raise CutoverBlocked("pre-fence destination identity differs or a backup or destination exists")
    if (not observer.backup_output.parent.is_dir() or not observer.target_destination.parent.is_dir()
            or any(path.name.startswith(f".{observer.backup_output.name}.") and path.name.endswith(".partial")
                   for path in observer.backup_output.parent.iterdir())):
        raise CutoverBlocked("pre-fence artifact paths are unavailable or a partial backup exists")
    historical.verified_release_provenance(root, observer.expected_release_manifest)
    historical._require_maintenance_compose_profile(root, observer.expected_release_manifest)
    policies = observer._expected_restart_policies()
    rows = historical._target_service_rows(installation)
    volumes = sibling("runtime_identity").volume_inventory(installation)
    containers = container_identity(rows)
    configuration = configuration_digest(root, recovery)
    if containers != binding["sourceContainersSha256"] or volumes["postgres-data"] != binding["sourceVolumeIdentity"]:
        raise CutoverBlocked("pre-fence source containers or PostgreSQL volume changed")
    for row in rows:
        service = row["Config"]["Labels"]["com.docker.compose.service"]
        if (row["State"]["Status"] != "running" or row["State"]["Health"]["Status"] != "healthy"
                or row["HostConfig"]["RestartPolicy"]["Name"] != policies[service]):
            raise CutoverBlocked("pre-fence source is not fully healthy with its released restart policies")
    verify_no_storage_users(historical, rows, original_services_allowed=True)
    source_observation = {
        "runningIdentitySha256": running_identity(rows), "volumeIdentities": volumes,
        "backupPathSha256": destination_digest(observer.backup_output), "observedAt": int(time.time()),
    }
    if "preparation" in binding:
        expected = binding["preparation"]
        cutoff = expected["observedAt"]
        if configuration != binding["sourceConfigurationSha256"] or any(
                source_observation[key] != expected[key] for key in expected if key != "observedAt"):
            raise CutoverBlocked("pre-fence configuration, paths, volumes or continuous runtime differ from authorization")
    else:
        # ops-10 had no running observation in the authorization. The retained,
        # earlier successful recovery proves all five original containers were
        # started before this attempt and binds their configuration and volumes.
        prior = read_source_recovery_journal(root)
        if not prior or prior["state"] != "SUCCEEDED" or prior["operationId"] == record["operationId"]:
            raise CutoverBlocked("legacy pre-fence failure has no earlier verified source recovery")
        proof = prior["events"][-1]["evidence"]
        archived = history_directory(root) / f"{prior['operationId']}.json"
        previous = json.loads(read_private_evidence(archived))
        _validate_record(previous)
        verified_at = (root / SOURCE_RECOVERY_JOURNAL_NAME).stat().st_mtime
        if (previous["operationId"] != prior["operationId"]
                or previous["outcome"] != "FAILED_PRE_BOUNDARY" or previous["stages"][-1]["stage"] != "SOURCE_FENCED"
                or _boundary_crossed(previous) or previous["binding"]["installationId"] != installation
                or proof["sourceContainerIdentitySha256"] != containers or proof["sourceVolumeIdentities"] != volumes
                or proof["releaseManifestSha256"] != observer.expected_release_manifest
                or prior["events"][0]["evidence"].get("sourceFenceSha256") != previous["binding"]["sourceFenceSha256"]
                or verified_at >= (root / JOURNAL_NAME).stat().st_mtime):
            raise CutoverBlocked("legacy pre-fence journal, archived fence or prior recovery evidence differs")
        operations = sibling("operations")
        recovery_configuration(root, binding["sourceConfigurationSha256"], operations, operations.classify(root),
                               excluded={archived, pre_fence_receipt_path(root, record)})
        for row in rows:
            started = datetime.datetime.fromisoformat(row["State"]["StartedAt"].replace("Z", "+00:00")).timestamp()
            if not previous["binding"]["sourceStoppedAt"] <= started < verified_at:
                raise CutoverBlocked("an original source container restarted after the earlier recovery")
        cutoff = int(verified_at)
    if not observer.no_restore_resources_since(cutoff):
        raise CutoverBlocked("cannot exclude isolated reconstruction resources since the proven source observation")
    return {
        "version": 1, "operationId": record["operationId"], "result": "SOURCE_NEVER_FENCED",
        "failedJournalSha256": hashlib.sha256(read_private_evidence(root / JOURNAL_NAME)).hexdigest(),
        "configurationSha256": configuration, "sourceObservation": source_observation,
    }


class SourceRecoveryActions(SourceRecoveryObservation):
    """Bounded recovery of the original source after a stop before the write boundary."""

    def acquire_lock(self):
        maintenance = sibling("maintenance")
        descriptor = maintenance.acquire(self.root, timeout=0)
        try:
            maintenance.assert_available(self.root, descriptor)
            require_recovery_release(self.root, self.expected_release_manifest)
        except Exception:
            os.close(descriptor)
            raise
        return descriptor

    def close(self, descriptor):
        if descriptor is not None:
            os.close(descriptor)

    def close_target(self, target: dict):
        """Stop the containers attributed to the abandoned target. Nothing is removed."""
        docker("update", "--restart", "no", *target["running"])
        docker("stop", "--time", "60", *target["running"])

    def authorization_challenge(self, original: dict, observation: dict,
                                recovery: dict | None, target: dict) -> str:
        binding = original["binding"]
        journal_sha = hashlib.sha256(
            (self.root / JOURNAL_NAME).read_bytes()
        ).hexdigest()
        evidence = {
            "operationId": original["operationId"],
            "recoveryId": recovery["recoveryId"] if recovery else "NEW",
            "journalSha256": journal_sha,
            "sourceContainerIdentitySha256": observation["sourceContainerIdentitySha256"],
            "sourceConfigurationSha256": observation["sourceConfigurationSha256"],
            "sourceFenceSha256": observation["sourceFenceSha256"],
            "sourceVolumeIdentities": observation["sourceVolumeIdentities"],
            "releaseManifestSha256": self.expected_release_manifest,
            "targetDestinationSha256": binding["targetDestinationSha256"],
            "backupOutput": str(self.backup_output),
            "targetDestination": str(self.target_destination),
            "abandonedTarget": target["project"],
        }
        return "RECOVER SOURCE " + original["operationId"] + " " + digest(evidence)

    def display_observation(self, original: dict, observation: dict, recovery: dict | None, target: dict):
        print(json.dumps({
            "operationId": original["operationId"],
            "failedOutcome": original["outcome"],
            "lastProvenStage": original["stages"][-1]["stage"],
            "boundaryCrossed": _boundary_crossed(original),
            "sourceContainerIdentityMatches": observation["containerIdentityMatches"],
            "currentContainerIdentitySha256": observation["sourceContainerIdentitySha256"],
            "sourceVolumeIdentities": observation["sourceVolumeIdentities"],
            "sourceConfigurationSha256": observation["sourceConfigurationSha256"],
            "sourceFenceSha256": observation["sourceFenceSha256"],
            "sourceReleaseManifestSha256": self.expected_release_manifest,
            "allSourceServicesStopped": observation["allSourceServicesStopped"],
            "sourceRecoveryResumption": recovery is not None,
            "abandonsPreparedTarget": original["outcome"] == "IN_PROGRESS",
            "retainedTarget": target,
        }, sort_keys=True))

    def start_source(self, descriptor, _recovery):
        env = dict(os.environ)
        env["DEVLOG_COMPOSE_PROJECT"] = sibling("maintenance").installation_identity(self.root)
        env["DEVLOG_MAINTENANCE_FD"] = str(descriptor)
        env["DEVLOG_SOURCE_RECOVERY"] = "true"
        env["DEVLOG_RECOVERY_SAFE_MODE"] = "false"
        os.set_inheritable(descriptor, True)
        started = subprocess.run(
            [str(self.root / "compose.sh"), "start"],
            cwd=self.root, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            pass_fds=(descriptor,), timeout=360, check=False,
        )
        if started.returncode:
            raise CutoverBlocked("source Compose start did not complete; recovery remains resumable")

    def verify_source(self, original: dict, recovery: dict) -> dict:
        deadline = time.monotonic() + 300
        historical = sibling("historical_migration")
        authorization = recovery["events"][-2]["evidence"]
        restart_policies_restored = False
        while time.monotonic() < deadline:
            observation = self.observe(original, recovery)
            if (not _observation_fresh(observation, time.time())
                    or observation["sourceVolumeIdentitiesMatch"] is not True
                    or observation["sourceFenceSha256"] != original["binding"].get(
                        "sourceFenceSha256", authorization.get("sourceFenceSha256"))
                    or observation["sourceConfigurationSha256"] != authorization["sourceConfigurationSha256"]
                    or observation["sourceReleaseVerified"] is not True):
                raise CutoverBlocked("source recovery integrity changed during startup")
            rows = historical._target_service_rows(original["binding"]["installationId"])
            if (container_identity(rows) != authorization["sourceContainerIdentitySha256"]
                    or any(row["State"]["Running"] is not True
                           or row["State"].get("Health", {}).get("Status") != "healthy"
                           for row in rows)):
                time.sleep(2)
                continue
            expected_policies = self._expected_restart_policies()
            changes = []
            for row in rows:
                service = row["Config"]["Labels"]["com.docker.compose.service"]
                policy = expected_policies[service]
                if row["HostConfig"]["RestartPolicy"]["Name"] != policy:
                    changes.append((row["Id"], policy))
            if changes:
                if restart_policies_restored:
                    raise CutoverBlocked("source restart policy differs from the selected release")
                for container, policy in changes:
                    docker("update", "--restart", policy, container)
                restart_policies_restored = True
                continue
            return {
                "sourceHealthy": True,
                "sourceContainerIdentitySha256": container_identity(rows),
                "sourceConfigurationSha256": observation["sourceConfigurationSha256"],
                "sourceVolumeIdentities": observation["sourceVolumeIdentities"],
                "releaseManifestSha256": (self.root / ".active-release").read_text(
                    encoding="ascii").strip(),
                "servicesHealthy": len(rows),
            }
        raise CutoverBlocked("original source services did not all become healthy")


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
        info = path.stat(follow_symlinks=False)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) & 0o077):
            raise CutoverBlocked("cutover journal permissions or ownership are unsafe")
        record = json.loads(path.read_text(encoding="utf-8"))
    except CutoverBlocked:
        raise
    except (OSError, ValueError):
        raise CutoverBlocked("cutover journal is unreadable or malformed")
    _validate_record(record)
    return record


def _write(root: Path, record: dict, name=JOURNAL_NAME) -> None:
    """Atomic, owner-only, fsynced replacement."""
    path = root / name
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


def bind_target(root: Path, source: Path, operation_id: str, project: str) -> None:
    path = root / TARGET_BINDING_NAME
    if path.exists() or path.is_symlink():
        raise CutoverBlocked("fresh destination already has an operation binding")
    _write(root, {"source": str(source), "operationId": operation_id, "project": project}, TARGET_BINDING_NAME)


def target_journal(root: Path):
    data = sibling("runtime_identity").read_binding(root)
    if data is None or "source" not in data:
        return None
    source = Path(data["source"])
    project = data["project"]
    record = read_journal(source)
    if (source != source.resolve(strict=True) or not record or record["operationId"] != data["operationId"]
            or destination_digest(root) != record["binding"]["targetDestinationSha256"]
            or record["binding"].get("targetProject", project) != project):
        raise CutoverBlocked("fresh destination does not match the source operation")
    return source, record


def verified_runtime_receipt(root: Path, source: Path, record: dict) -> dict:
    """Derive the local receipt only from durable completion and unchanged volume identities."""
    context = target_journal(root)
    if context != (source, record) or record["outcome"] != "SUCCEEDED":
        raise CutoverBlocked("a completed and matching cutover is required for the runtime binding")
    binding = record["binding"]
    evidence = record["stages"][-1]["evidence"]
    identity = sibling("runtime_identity")
    if (identity.volume_inventory(binding["targetProject"]) != evidence["volumeIdentities"]
            or sibling("maintenance").installation_identity(root) != binding["installationId"]
            or (root / ".active-release").read_text().strip() != evidence["releaseManifestSha256"]):
        raise CutoverBlocked("released runtime no longer matches the durable completion evidence")
    return {
        "version": 1,
        "operationId": record["operationId"],
        "installationId": binding["installationId"],
        "project": binding["targetProject"],
        "destinationSha256": binding["targetDestinationSha256"],
        "releaseManifestSha256": evidence["releaseManifestSha256"],
        "volumeIdentities": evidence["volumeIdentities"],
    }


def publish_runtime_binding(root: Path, source: Path, record: dict) -> None:
    """Replace the pending source reference with permanent local release evidence."""
    _write(root, verified_runtime_receipt(root, source, record), TARGET_BINDING_NAME)


@contextlib.contextmanager
def _journal_lock(root: Path):
    """Exclusive lock around every read-check-write, so a stale record cannot overwrite a newer one."""
    path = root / LOCK_NAME
    if path.is_symlink():
        raise CutoverBlocked("cutover lock path is a symlink")
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        info = os.fstat(descriptor)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) & 0o077):
            raise CutoverBlocked("cutover lock permissions or ownership are unsafe")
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


def start(root: Path, evidence: dict, operation_id: str | None = None) -> dict:
    with _journal_lock(root):
        previous = read_journal(root)
        if previous is not None:
            if not source_failure_resolved(root, previous):
                raise CutoverBlocked("a cutover journal already exists; reconcile or recover it before starting another")
        operation_id = str(uuid.uuid4()) if operation_id is None else operation_id
        if not _is_uuid(operation_id):
            raise CutoverBlocked("cutover operation identity is malformed")
        if (previous and previous["operationId"] == operation_id
                or os.path.lexists(history_directory(root) / f"{operation_id}.json")):
            raise CutoverBlocked("fresh cutover requires an unused operation identity")
        if previous is not None:
            _archive_recovered_failure(root, previous)
        record = {"version": JOURNAL_VERSION, "operationId": operation_id, "stages": [],
                  "revision": 0, "binding": {}, "outcome": "IN_PROGRESS"}
        return _append(root, record, "AUTHORIZED", dict(evidence, operationId=record["operationId"]))


def _append(root: Path, record: dict, stage: str, evidence: dict, *, complete=False) -> dict:
    expected = STAGES[len(record["stages"])] if len(record["stages"]) < len(STAGES) else None
    if stage != expected:
        raise CutoverBlocked(f"stage {stage} cannot follow the journaled sequence")
    if evidence.get("operationId") != record["operationId"]:
        raise CutoverBlocked("evidence is not bound to this operation")
    for key, predicate in stage_rules(stage, record["binding"]).items():
        if key not in evidence or not predicate(evidence[key]):
            raise CutoverBlocked(f"evidence field {key} is missing or does not satisfy its rule")
    binding = record["binding"]
    if stage == "AUTHORIZED":
        binding["installationId"] = evidence["targetInstallationId"]
        binding["operationId"] = record["operationId"]
        binding["sourceVolumeIdentity"] = evidence["sourceVolumeIdentity"]
        binding["sourceContainersSha256"] = evidence["sourceContainersSha256"]
        binding["sourceConfigurationSha256"] = evidence["sourceConfigurationSha256"]
        binding["targetDestinationSha256"] = evidence["targetDestinationSha256"]
        if "preparation" in evidence:
            binding["preparation"] = evidence["preparation"]
        if "v109Release" in evidence:
            binding["v109Release"] = evidence["v109Release"]
    elif stage == "SOURCE_FENCED":
        if evidence["sourceVolumeIdentity"] != binding.get("sourceVolumeIdentity"):
            raise CutoverBlocked("source volume identity changed after operator authorization")
        binding["sourceVolumeIdentity"] = evidence["sourceVolumeIdentity"]
        binding["sourceStoppedAt"] = evidence["sourceStoppedAt"]
        binding["sourceFenceSha256"] = evidence["sourceFenceSha256"]
    elif stage == "SOURCE_BACKUP_VERIFIED":
        if evidence["backupSourceStoppedAt"] != binding.get("sourceStoppedAt"):
            raise CutoverBlocked("backup was not taken after the source fence")
        if evidence["sourceVolumeIdentity"] != binding.get("sourceVolumeIdentity"):
            raise CutoverBlocked("backup source volume differs from the fenced source")
        binding["sourceIntegritySha256"] = evidence["sourceIntegritySha256"]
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
        expected = {
            "boundOperationId": record["operationId"],
            "boundInstallationId": binding.get("installationId"),
            "boundSourceVolumeIdentity": binding.get("sourceVolumeIdentity"),
            "boundBackupSetId": binding.get("backupSetId"),
            "boundTargetProject": binding.get("targetProject"),
            "boundTargetVolumeIdentity": binding.get("targetVolumeIdentity"),
        }
        if any(evidence.get(key) != value for key, value in expected.items()):
            raise CutoverBlocked("cutover authorization is not bound to this operation and its exact identities")
    elif stage == "TARGET_ACTIVATED":
        if evidence["activatedProject"] != binding.get("targetProject"):
            raise CutoverBlocked("activation targets a different project than the bound target")
    record["stages"].append({"stage": stage, "evidence": {
        "operationId": record["operationId"],
        **{key: evidence[key] for key in stage_rules(stage, binding)},
        **({"v109Release": binding["v109Release"]} if stage == "AUTHORIZED" and "v109Release" in binding else {}),
        **({"preparation": evidence["preparation"]} if stage == "AUTHORIZED" and "preparation" in evidence else {}),
    }})
    record["revision"] = len(record["stages"])
    if complete:
        if stage != "CUTOVER_COMPLETE":
            raise CutoverBlocked("success requires the final verification stage")
        record["outcome"] = "SUCCEEDED"
    _validate_record(record)
    _write(root, record)
    return record


def advance(root: Path, record: dict, stage: str, evidence: dict, *, complete=False) -> dict:
    with _journal_lock(root):
        current = _current(root, record)
        if current["outcome"] != "IN_PROGRESS":
            raise CutoverBlocked("operation is terminal; no further stage can be journaled")
        updated = _append(root, json.loads(json.dumps(current)), stage, evidence, complete=complete)
        record.clear()
        record.update(updated)
        return record


def terminate(root: Path, record: dict, outcome: str, *, target_fence=None, failure=None) -> dict:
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
        if target_fence is not None:
            current["targetFence"] = target_fence
        if failure is not None:
            current["failure"] = failure
        _validate_record(current)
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
    if not binding.get("sourceFenceSha256") or source_observation.get("sourceFenceSha256") != binding["sourceFenceSha256"]:
        return {"allowed": False, "reason": "source runtime integrity has not been re-established"}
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
        if _boundary_crossed(record):
            state = "INTERRUPTED_AFTER_BOUNDARY_ACTIVATION_UNKNOWN"
        elif last in {"TARGET_VALIDATED", "CUTOVER_AUTHORIZED"}:
            state = "READY_FOR_SEPARATE_CUTOVER" if last == "TARGET_VALIDATED" else last
        else:
            state = "INTERRUPTED_BEFORE_BOUNDARY"
    else:
        state = record["outcome"]
    resolved = source_failure_resolved(root, record)
    if resolved and is_pre_fence_failure(record) and os.path.lexists(pre_fence_receipt_path(root, record)):
        state = "RECONCILED_PRE_FENCE"
    elif resolved:
        state = "SOURCE_RECOVERED"
    result = {"state": state, "operationId": record["operationId"], "lastStage": last,
              "outcome": record["outcome"], "boundaryCrossed": _boundary_crossed(record),
              "blocksNewOperation": not resolved}
    if "failure" in record:
        result["failure"] = record["failure"]
    if result["boundaryCrossed"] and record["outcome"] != "SUCCEEDED":
        result["targetFence"] = record.get("targetFence", "UNKNOWN")
    return result


def signature_explanation(error):
    """The fixed, operator-safe text of the signature failure behind an error (development_candidate.py)."""
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        explanation = getattr(error, "signature_explanation", None)
        if isinstance(explanation, str):
            return explanation
        error = error.__cause__ or error.__context__
    return ""


def failure_diagnostic(check, error):
    # CutoverBlocked explicitly carries operator-safe check messages. In particular,
    # do not stringify subprocess exceptions: argv and output can contain credentials.
    if isinstance(error, CutoverBlocked):
        detail = str(error)
    elif type(error).__name__ in {"MigrationBlocked", "RecoveryError"}:
        detail = sibling("historical_migration")._diagnostic_message(error)
    elif isinstance(error, KeyboardInterrupt):
        detail = "operator interrupted the check"
    elif isinstance(error, subprocess.TimeoutExpired):
        detail = "subprocess timed out"
    elif isinstance(error, subprocess.CalledProcessError):
        detail = f"subprocess exited with status {error.returncode}"
    else:
        detail = f"{type(error).__name__} (raw details withheld)"
    explanation = signature_explanation(error)
    if explanation and explanation not in detail:
        detail = f"{detail[:100]}: {explanation}"
    return {"check": check, "detail": " ".join(detail.split())[:300] or "check refused"}


def run(root: Path, actions, *, clock=time.time, operation_id: str | None = None) -> dict:
    """Prepare and verify the target while leaving both installations closed."""
    op = str(uuid.uuid4()) if operation_id is None else operation_id
    bind = getattr(actions, "bind_operation", None)
    if bind is not None:
        bind(op)
    preflight = actions.preflight()
    authorization = actions.authorization()
    record = None
    check = "MAINTENANCE_LOCKED"

    def step(stage, action):
        nonlocal check
        check = stage
        evidence = action()
        evidence = dict(evidence, operationId=op)
        return advance(root, record, stage, evidence)

    try:
        lock_evidence = actions.acquire_lock()
        if lock_evidence["lockOwnerPid"] != actions.own_pid():
            raise CutoverBlocked("maintenance lock is not owned by this process")
        record = start(root, authorization, operation_id=op)
        step("PREFLIGHT_PASSED", lambda: preflight)
        step("MAINTENANCE_LOCKED", lambda: lock_evidence)
        step("SOURCE_FENCED", actions.fence_writers)
        observation = actions.observe_source()
        if (not _observation_fresh(observation, clock())
                or observation.get("writersRunning") != []
                or observation.get("postgresRunning") is not False
                or observation.get("sourceVolumeIdentity") != record["binding"].get("sourceVolumeIdentity")):
            raise CutoverBlocked("source writers are not fenced at the live observation")
        step("SOURCE_BACKUP_VERIFIED", actions.backup_and_verify)
        step("TARGET_RECONSTRUCTED", actions.reconstruct)
        step("TARGET_VALIDATED", actions.validate_target)
    except (Exception, SystemExit, KeyboardInterrupt) as error:
        failure = failure_diagnostic(check, error)
        if record is not None:
            try:
                terminate(root, record, "FAILED_PRE_BOUNDARY", failure=failure)
            except (OSError, CutoverBlocked):
                raise CutoverBlocked(f"preparation stopped at {check}: {failure['detail']}; "
                                     "could not record terminal state, reconcile before further action") from error
        raise CutoverBlocked(f"preparation stopped at {check}: {failure['detail']}") from error
    finally:
        actions.close()
    return record


def require_recovery_release(root, release):
    """A fenced source cannot be probed for live health. Verify its retained deployment instead."""
    deploy = sibling("deploy")
    if release != V109_RELEASE:
        return deploy.require_selected_operations(root, release)
    journal = read_journal(root)
    if not journal or journal["binding"].get("v109Release") != release:
        raise CutoverBlocked("V109 recovery requires the matching preparation journal")
    selected, _, _, _ = transition_deployment(root)
    return selected


def transition_deployment(root):
    deploy = sibling("deploy")
    maintenance = sibling("maintenance")
    selected = deploy.require_selected_operations(
        root, V109_RELEASE, channel="DEVELOPMENT", candidate_sha256=V109_CANDIDATE)
    record = maintenance.read_record(root)
    if (not record or record["lastProvenStage"] != "VERIFIED"
            or record["target"]["manifestSha256"] != V109_RELEASE
            or os.path.lexists(root / deploy.DEVELOPMENT_POLICY)
            or read_private_evidence(root / ".source-update-receipt.json")
            != read_private_evidence(root / maintenance.RECORD_NAME)):
        raise CutoverBlocked("V109 requires the completed original transition and retained receipt")
    try:
        deploy.verify_operations_successor_continuity(root, record, selected)
    except deploy.DeploymentBlocked as error:
        raise CutoverBlocked("V109 Operations successor continuity is not established") from error
    runtime, verified = deploy.target_from_operation_record(root, record["target"])
    distribution = record["target"]["distribution"]
    if (verified.candidate_manifest_sha256 != "sha256:" + V109_CANDIDATE
            or distribution["installationScope"] != "ONE_TIME_SOURCE_UPDATE"
            or deploy.active_development_target(root, V109_RELEASE) is None
            or (root / ".active-release").read_text().strip() != V109_RELEASE):
        raise CutoverBlocked("V109 candidate does not match the authorized source")
    return selected, deploy, record, runtime


def verified_transition_source(root, fd=None):
    _, deploy, record, runtime = transition_deployment(root)
    distribution = record["target"]["distribution"]
    if deploy.database_fingerprint(root, maintenance_fd=fd) != V109_FINGERPRINT:
        raise CutoverBlocked("V109 migration or candidate does not match the authorized source")
    rows = deploy.observe_target(root, runtime, V109_RELEASE, candidate_manifest_sha256=V109_CANDIDATE,
                                 distribution=distribution)
    if {service: row["ID"] for service, row in rows.items()} != record.get("verifiedContainers"):
        raise CutoverBlocked("V109 source containers changed since deployment")
    return record


def validate_applied_release(historical, history, migrations, release, development):
    if development != (release == V109_RELEASE) or (development and migrations.get("109") != -1425619701):
        raise CutoverBlocked("fresh reconstruction release differs from authorized schema")
    latest = "109" if development else "108"
    historical.validate_flyway_history(history, migrations, expected_latest=latest)
    if latest not in migrations or set(migrations) != {row["version"] for row in history if row["version"]}:
        raise CutoverBlocked("reconstruction requires the exact already-applied image migration set")


class OperatorActions:
    """Prepare a fresh cluster from the already migrated standalone installation."""

    def __init__(self, root: Path, *, backup_output: Path, identity: Path, target_destination: Path):
        self.root = root
        self.backup_output = backup_output
        self.identity = identity
        self.target_destination = target_destination
        self.descriptor = None
        self.bound: dict = {}

    def _volume_identity(self, volume: str) -> str:
        return volume_identity(volume)

    def authorization(self) -> dict:
        installation_id = self.bound["installationId"]
        source_volume_identity = self.bound["sourceVolumeIdentity"]
        destination_sha256 = destination_digest(self.target_destination)
        self.bound["targetDestinationSha256"] = destination_sha256
        challenge = (
            f"PREPARE FRESH CLUSTER {self.bound['operationId']} {installation_id} "
            f"{source_volume_identity} {destination_sha256} {self.bound['sourceContainersSha256']} "
            f"{self.bound['sourceConfigurationSha256']} {digest(self.bound['preparation'])}"
        )
        print(f"Source: {self.root}\nBackup: {self.backup_output}\n"
              f"Destination: {self.target_destination}\nType exactly:\n{challenge}")
        if not sys.stdin.isatty() or input("> ") != challenge:
            raise CutoverBlocked("operator did not authorize preparation for the exact source and destination")
        return {
            "operatorAuthorizationSha256": digest(challenge),
            **({"v109Release": V109_RELEASE} if "v109Release" in self.bound else {}),
            "targetInstallationId": installation_id,
            "sourceVolumeIdentity": source_volume_identity,
            "targetDestinationSha256": destination_sha256,
            "sourceContainersSha256": self.bound["sourceContainersSha256"],
            "sourceConfigurationSha256": self.bound["sourceConfigurationSha256"],
            "preparation": self.bound["preparation"],
        }

    def bind_operation(self, operation_id: str) -> None:
        self.bound["operationId"] = operation_id

    def own_pid(self) -> int:
        return os.getpid()

    def preflight(self) -> dict:
        maintenance = sibling("maintenance")
        maintenance.assert_available(self.root)
        previous = read_journal(self.root)
        if previous is not None and not source_failure_resolved(self.root, previous):
            raise CutoverBlocked("a cutover journal already exists; reconcile or recover it before starting another")
        installation = maintenance.installation_identity(self.root)
        if not re.fullmatch(r"devlog-[0-9a-f]{16}", installation) or (self.root / ".compose-project").exists():
            raise CutoverBlocked("fresh reconstruction requires the original migrated standalone source")
        recovery = sibling("recovery")
        source_env = recovery.env_values(self.root / ".env")
        if (source_env.get("KEYCLOAK_ISSUER_URI") != ISSUER
                or source_env.get("KEYCLOAK_ISSUER_ORIGIN") != ISSUER_ORIGIN):
            raise CutoverBlocked("source issuer does not match the supported release contract")
        callback_port = validation_callback_port(source_env)
        if (self.backup_output.exists() or self.target_destination.exists()
                or not self.backup_output.parent.is_dir() or not self.target_destination.parent.is_dir()
                or self.root in self.backup_output.parents or self.target_destination in self.backup_output.parents
                or not os.access(self.backup_output.parent, os.W_OK)
                or not os.access(self.target_destination.parent, os.W_OK)):
            raise CutoverBlocked("backup and target must have distinct, unused writable destinations")
        historical = sibling("historical_migration")
        if historical._memory_available_bytes() < historical.MIN_TARGET_START_MEMORY_BYTES:
            raise CutoverBlocked("insufficient memory for controlled target startup")
        verify_installed_guard(self.root)
        release_digest = (self.root / ".active-release").read_text(encoding="ascii").strip()
        historical.verified_release_provenance(self.root, release_digest)
        historical._require_maintenance_compose_profile(self.root, release_digest)
        if os.path.lexists(self.root / ".active-development-target.json") or release_digest == V109_RELEASE:
            verified_transition_source(self.root)
            self.bound["v109Release"] = V109_RELEASE
        values = recovery.effective_release_values(self.root)
        historical._verify_local_digest_images(
            values, ("POSTGRES_IMAGE", "CORE_IMAGE", "AI_ENGINE_IMAGE", "KEYCLOAK_IMAGE", "FRONTEND_IMAGE"))
        historical._verify_target_volume_ownership(installation)
        recovery.preflight(Namespace(installation=self.root, output=self.backup_output, identity=self.identity))
        helper = values["POSTGRES_IMAGE"]
        volume_bytes = sum(recovery.volume_size(f"{installation}_{name}", helper)
                           for name in recovery.VOLUME_NAMES)
        docker_root = Path(docker("info", "--format", "{{.DockerRootDir}}").decode().strip())
        if not docker_root.is_absolute():
            raise CutoverBlocked("local Docker storage location could not be established")
        reconstruction_minimum = volume_bytes * 3 + 1024**3
        for directory in (docker_root, self.target_destination.parent):
            disk = os.statvfs(directory)
            if disk.f_bavail * disk.f_frsize < reconstruction_minimum:
                raise CutoverBlocked("insufficient space for the retained backup, reconstruction and scratch")
        self.bound["installationId"] = installation
        rows = historical._target_service_rows(installation)
        volumes = sibling("runtime_identity").volume_inventory(installation)
        self.bound["sourceVolumeIdentity"] = volumes["postgres-data"]
        self.bound["sourceContainersSha256"] = container_identity(rows)
        self.bound["sourceConfigurationSha256"] = configuration_digest(self.root, recovery)
        if any(row["State"]["Status"] != "running" or row["State"]["Health"]["Status"] != "healthy" for row in rows):
            raise CutoverBlocked("the source must have five running, healthy services before preparation")
        self.bound["preparation"] = {
            "runningIdentitySha256": running_identity(rows), "volumeIdentities": volumes,
            "backupPathSha256": destination_digest(self.backup_output), "observedAt": int(time.time()),
        }
        published = {int(port) for row in rows for _, ip, port in historical._published_bindings(row)
                     if ip in {"127.0.0.1", "0.0.0.0"}}
        historical._host_ports_available([("127.0.0.1", port) for port in (callback_port, ISSUER_PORT)
                                          if port not in published])
        return {"preflight": "PASS", "historicalOperationsResolved": True,
                "installationId": installation, "releaseManifestSha256": release_digest,
                "callbackPort": callback_port, "sourceVolumeBytes": volume_bytes,
                "minimumReconstructionFreeBytes": reconstruction_minimum}

    def acquire_lock(self) -> dict:
        maintenance = sibling("maintenance")
        self.descriptor = maintenance.acquire(self.root)
        maintenance.assert_available(self.root, self.descriptor)
        if "v109Release" in self.bound:
            verified_transition_source(self.root, self.descriptor)
        owner = maintenance.lock_owner_pid(self.descriptor, maintenance.installation_identity(self.root))
        return {"maintenanceLock": "HELD", "lockOwnerPid": owner}

    def close(self):
        if self.descriptor is not None:
            os.close(self.descriptor)
            self.descriptor = None

    def fence_writers(self) -> dict:
        historical = sibling("historical_migration")
        rows = historical._target_service_rows(self.bound["installationId"])
        if container_identity(rows) != self.bound["sourceContainersSha256"]:
            raise CutoverBlocked("source container or mount identity changed after preparation authorization")
        if sibling("runtime_identity").volume_inventory(self.bound["installationId"]) != self.bound["preparation"]["volumeIdentities"]:
            raise CutoverBlocked("source volume identities changed after preparation authorization")
        if configuration_digest(self.root, sibling("recovery")) != self.bound["sourceConfigurationSha256"]:
            raise CutoverBlocked("installation configuration changed after preparation authorization")
        if (running_identity(rows) != self.bound["preparation"]["runningIdentitySha256"] or any(
                row["State"]["Status"] != "running" or row["State"]["Health"]["Status"] != "healthy" for row in rows)):
            raise CutoverBlocked("source runtime changed or became unhealthy after preparation authorization")
        if any(os.path.lexists(path) for path in (self.backup_output, self.target_destination)):
            raise CutoverBlocked("backup or destination appeared after preparation authorization")
        if historical._memory_available_bytes() < historical.MIN_TARGET_START_MEMORY_BYTES:
            raise CutoverBlocked("insufficient memory for controlled target startup")
        verify_no_storage_users(historical, rows, original_services_allowed=True)
        by_service = {row["Config"]["Labels"]["com.docker.compose.service"]: row["Id"] for row in rows}
        docker("update", "--restart", "no", *by_service.values())
        for service in ("frontend", "core", "ai-engine", "keycloak", "postgres"):
            docker("stop", "--time", "60", by_service[service])
        fence = observe_fence(historical, self.bound)
        fenced_at = int(time.time())
        self.bound.update(sourceStoppedAt=fenced_at, sourceFenceSha256=fence)
        return {"sourceWritersFenced": True, "writersRunning": [], "sourceStoppedAt": fenced_at,
                 "sourceVolumeIdentity": self.bound["sourceVolumeIdentity"], "sourceFenceSha256": fence}

    def observe_source(self) -> dict:
        fence = observe_fence(sibling("historical_migration"), self.bound)
        if fence != self.bound["sourceFenceSha256"]:
            raise CutoverBlocked("source fence was interrupted")
        return {"observedAt": int(time.time()), "writersRunning": [],
                "postgresRunning": False, "sourceFenceSha256": fence,
                "sourceVolumeIdentity": self.bound["sourceVolumeIdentity"]}

    def backup_and_verify(self) -> dict:
        recovery = sibling("recovery")
        self.observe_source()
        recovery.check_backup_guard(self.root, self.descriptor)
        recovery.backup(Namespace(installation=self.root, output=self.backup_output, identity=self.identity))
        archive_digest = backup_digest(self.backup_output)
        with recovery.secure_identity(self.identity) as (_, age_identity, _):
            manifest = recovery.verify_file(self.backup_output, age_identity)
        recovery.assert_restore_inventory(manifest)
        if manifest["installationId"] != self.bound["installationId"]:
            raise CutoverBlocked("verified backup does not match the authorized source installation")
        if backup_digest(self.backup_output) != archive_digest:
            raise CutoverBlocked("the archive changed during backup verification")
        self.observe_source()
        self.bound["backupSetId"] = manifest["backupSetId"]
        self.bound["sourceIntegritySha256"] = archive_digest
        return {"backupSetId": manifest["backupSetId"], "backupVerification": "VERIFIED",
                "backupSourceStoppedAt": self.bound["sourceStoppedAt"],
                "sourceVolumeIdentity": self.bound["sourceVolumeIdentity"],
                "sourceIntegritySha256": archive_digest}

    def reconstruct(self) -> dict:
        recovery = sibling("recovery")
        self.observe_source()
        if backup_digest(self.backup_output) != self.bound["sourceIntegritySha256"]:
            raise CutoverBlocked("the verified archive changed before reconstruction")

        def bind(root, project):
            bind_target(root, self.root, self.bound["operationId"], project)

        restored = recovery.restore(Namespace(
            backup=self.backup_output, identity=self.identity, destination=self.target_destination,
            fresh_cluster=True, normalize_historical_roles=False,
        ), cutover_source=bind, cutover_override=VALIDATION_OVERRIDE)
        self.observe_source()
        # The reconstruction report is the only source: it records the bound backup, target project and checks.
        reports = self.target_destination / "recovery-reports"
        reconstruction_path = reports / "fresh-cluster-reconstruction.json"
        reconstruction = json.loads(reconstruction_path.read_text(encoding="utf-8"))
        target = restored["isolatedComposeProject"]
        if (reconstruction["isolatedComposeProject"] != target
                or restored["backupSetId"] != self.bound["backupSetId"]):
            raise CutoverBlocked("reconstruction result does not match the authorized backup and destination")
        self.bound.update(targetProject=target, targetVolumeIdentity=volume_identity(f"{target}_postgres-data"))
        assert_target_stopped(sibling("historical_migration"), target)
        return {
            "backupSetId": reconstruction["backupSetId"],
            "targetProject": target,
            "targetVolumeIdentity": self.bound["targetVolumeIdentity"],
            "reconstructionReportSha256": hashlib.sha256(reconstruction_path.read_bytes()).hexdigest(),
            "catalogFingerprintIdentical": reconstruction["catalogFingerprintIdentical"],
            "rowCountsIdentical": reconstruction["rowCountsIdentical"],
            "bootstrapRoleRecreatedAsApplicationRole": reconstruction["bootstrapRoleRecreatedAsApplicationRole"],
            "roleModel": reconstruction["roleModel"],
            "keycloakDatabaseIsolated": reconstruction["functionalChecks"]["applicationRoleDeniedKeycloakDatabase"],
            "targetServicesStopped": True,
        }

    def validate_target(self) -> dict:
        recovery = sibling("recovery")
        historical = sibling("historical_migration")
        identity = sibling("installation_identity")
        root = self.target_destination
        target = self.bound["targetProject"]
        self.observe_source()
        if historical._memory_available_bytes() < historical.MIN_TARGET_START_MEMORY_BYTES:
            raise CutoverBlocked("insufficient memory for controlled target startup")
        if target_journal(root)[1]["operationId"] != self.bound["operationId"]:
            raise CutoverBlocked("target operation binding changed before validation")
        self.require_configuration(recovery)
        callback_port = validation_callback_port(recovery.env_values(root / ".env"))
        historical._host_ports_available([("127.0.0.1", callback_port), ("127.0.0.1", ISSUER_PORT)])
        network = historical._inspect_network(f"{target}_default")
        network_id = network["Id"]
        historical.verify_recovery_network(target, network_id)
        validated_configuration = configuration_digest(root, recovery)
        validation_error = None
        try:
            database = recovery.compose_cli(root, target, "up", "-d", "--no-build", "--pull", "never",
                                            "--wait", "--wait-timeout", "300", "postgres")
            if database.returncode:
                raise CutoverBlocked(f"target PostgreSQL did not start in isolation: {recovery.compose_failure(database)}")
            postgres = identity.postgres_container(target)
            password = identity.read_bootstrap_password(root)
            core_image = recovery.effective_release_values(root)["CORE_IMAGE"]
            migrations = historical.target_image_flyway_migrations(core_image)
            history = historical.flyway_history_from_target(postgres, "devlog_bootstrap", password)
            release = read_private_evidence(root / ".active-release").decode("ascii").strip()
            development = "v109Release" in self.bound
            validate_applied_release(historical, history, migrations, release, development)
            before = historical.postgres_logical_inventory(postgres, "devlog_bootstrap", password)
            up = recovery.compose_cli(root, target, "up", "-d", "--no-build", "--pull", "never", "--wait",
                                      "--wait-timeout", "300", *VALIDATION_SERVICES)
            if up.returncode:
                raise CutoverBlocked(f"target validation stack did not start healthy: {recovery.compose_failure(up)}")
            rows = validation_rows(historical, target, network_id)
            identity.verify_container_identity(self.bound["installationId"], ISSUER, compose_project=target)
            if recovery.verify_restored_installation_identity(root, target, self.bound["installationId"]) != "PRESENT_EXACT":
                raise CutoverBlocked("target database installation identity differs")
            if recovery.verify_restored_role_model(root, target) != "LEAST_PRIVILEGED":
                raise CutoverBlocked("target role model is not least privileged")
            sql = lambda statement: historical._psql(rows["postgres"]["Id"], "devlog_bootstrap",
                                                      password, "devlog_ai", statement)
            if identity.plan(lambda statement: "\n".join(sql(statement)),
                             self.bound["installationId"], ISSUER)["action"] != "NOOP":
                raise CutoverBlocked("target installation identity is not already protected")
            history = historical.flyway_history_from_target(rows["postgres"]["Id"], "devlog_bootstrap", password)
            validate_applied_release(historical, history, migrations, release, development)
            if development:
                fingerprint = sibling("deploy")._read_fingerprint(
                    root, {name: row["Id"] for name, row in rows.items()})
                if fingerprint != V109_FINGERPRINT:
                    raise CutoverBlocked("restored migration fingerprint differs from authenticated V109")
            if sql(RESERVATION_SQL) != ["true"]:
                raise CutoverBlocked("first-project reservation protection did not verify")
            counts = sql("SELECT (SELECT count(*) FROM public.projects), "
                         "(SELECT count(*) FROM public.project_commits);")
            if len(counts) != 1 or not re.fullmatch(r"[1-9]\d*\|[1-9]\d*", counts[0]):
                raise CutoverBlocked("representative project and history rows are missing")
            projects, project_history = map(int, counts[0].split("|"))
            credentials_ok, credential_count = recovery.recovery_credential_check(root, target)
            if not credentials_ok or credential_count < 1:
                raise CutoverBlocked("no stored AI credential was proven usable with the restored key")
            self.observe_source()
            keycloak_ip = rows["keycloak"]["NetworkSettings"]["Networks"][f"{target}_default"]["IPAddress"]
            with keycloak_login_relay(keycloak_ip, callback_port):
                authentication = verify_browser_access(sql, rows["ai-engine"]["Id"], callback_port)
            after = historical.postgres_logical_inventory(rows["postgres"]["Id"], "devlog_bootstrap", password)
            historical.compare_logical_inventories(before, after, [])
            validation_rows(historical, target, network_id)
            self.observe_source()
        except (Exception, KeyboardInterrupt) as error:
            validation_error = error
            raise
        finally:
            try:
                outcome = historical._fence_target_services(target)
                if not outcome["stopped"] or not outcome["restartDisabled"]:
                    raise CutoverBlocked("target could not be fenced after controlled validation")
            except Exception:
                if validation_error is not None:
                    detail = failure_diagnostic("TARGET_VALIDATED", validation_error)["detail"]
                    raise CutoverBlocked(f"{detail}; target fencing could not be verified") from validation_error
                raise
        target_fence = assert_target_stopped(historical, target)
        if configuration_digest(root, recovery) != validated_configuration:
            raise CutoverBlocked("target configuration changed during validation")
        return {
            "targetProject": target,
            **({"flywayV109Direct": "SUCCEEDED", "migrationFingerprint": fingerprint}
               if development else {"flywayV108Direct": "SUCCEEDED"}),
            "reservationProtection": "PASS",
            "keycloakUserAuthentication": "PASS",
            "keycloakAuthenticationMethod": "OPERATOR_BROWSER_AND_CORE_ACCESS",
            "keycloakOperatorConfirmationSha256": digest(
                [self.bound["operationId"], target, self.bound["backupSetId"], authentication]),
            "aiCredentialDecryptability": "PASS",
            "projectHistoryCheck": "PASS",
            "installationIdentity": "PRESENT_EXACT",
            "configurationVerified": True,
            "servicesHealthy": len(rows),
            "targetServicesStopped": True,
            "recoveryNetworkId": network_id,
            "targetConfigurationSha256": validated_configuration,
            "targetFenceSha256": target_fence,
            "projectRows": projects,
            "historyRows": project_history,
        }

    def require_configuration(self, recovery):
        root = self.target_destination
        with recovery.secure_identity(self.identity) as (_, age_identity, _):
            manifest = recovery.verify_file(self.backup_output, age_identity)
            if (manifest["backupSetId"] != self.bound["backupSetId"]
                    or manifest["installationId"] != self.bound["installationId"]):
                raise CutoverBlocked("authenticated configuration belongs to a different backup or installation")
            env_item = next(item for item in manifest["payloads"] if item["path"] == "installation/.env")
            original = recovery.read_authenticated_member(
                self.backup_output, age_identity, "installation/.env", env_item["sha256"])
        expected = recovery.parse_env(original.decode("utf-8"))
        actual = recovery.env_values(root / ".env")
        if actual != dict(expected, INSTALL_ROOT=str(root)):
            raise CutoverBlocked("destination configuration differs from the authenticated backup")
        for item in manifest["payloads"]:
            name = item["path"]
            if name.startswith(("installation/secrets/", "installation/releases/", "installation/development-candidates/")) or name in {
                    "installation/.active-release", "installation/.active-development-target.json",
                    "installation/.source-update-receipt.json"}:
                retained = root / Path(name).relative_to("installation")
                if retained.is_symlink() or recovery.digest_file(retained)[1] != item["sha256"]:
                    raise CutoverBlocked("destination release or protected setting differs from the authenticated backup")


def diagnose_source_recovery(root, backup, destination, operation_id, release_digest):
    """Evaluate the same live prerequisites without entering the execution path."""
    operations = sibling("operations")
    maintenance = sibling("maintenance")
    candidate_dir = Path(__file__).resolve().parent
    candidate_digest = operations.sha256_bytes(operations.read_regular(candidate_dir / operations.MANIFEST_NAME))
    _, manifest = operations.verify_directory(candidate_dir, candidate_digest)
    local = manifest["source"]["repository"] == operations.LOCAL_CANDIDATE_REPOSITORY
    deploy = sibling("deploy")
    descriptor = maintenance.acquire_observation_lock(root)
    try:
        selected = operations.classify(root)
        if local:
            if (selected.state != "SELECTED"
                    or release_digest not in manifest["applicationTargets"]
                    or {"kind": "operations", "operationsManifestSha256": selected.digest} not in manifest["predecessors"]):
                raise CutoverBlocked("candidate does not declare the selected Operations and application release")
        elif (manifest["source"]["repository"] != deploy.REPOSITORY
              or manifest["source"]["workflow"]["path"] != deploy.OPERATIONS_WORKFLOW
              or candidate_digest != selected.digest
              or candidate_dir != root / operations.VERSIONS_DIR / selected.digest
              or (release_digest != V109_RELEASE and release_digest not in manifest["applicationTargets"])):
            raise CutoverBlocked("official diagnosis requires the selected Operations distribution for this application release")
        if release_digest == V109_RELEASE:
            require_recovery_release(root, release_digest)
        if selected.manifest["source"]["repository"] == operations.LOCAL_CANDIDATE_REPOSITORY:
            operations.local_candidate_installation(root)
        original = read_journal(root)
        if original is None or original["operationId"] != operation_id:
            raise CutoverBlocked("source recovery operation does not match the durable cutover journal")
        recovery = read_source_recovery_journal(root)
        if recovery is not None and (recovery["operationId"] != operation_id or recovery["state"] != "IN_PROGRESS"):
            raise CutoverBlocked("source recovery journal is terminal or belongs to a different operation")
        # Already-held shared observation lock: inspect pending maintenance state
        # without attempting the exclusive lock used by installation.
        if maintenance.historical_operation_pending(root):
            raise CutoverBlocked("unresolved historical migration requires reconciliation")
        deploy.assert_no_pending_operation(root)
        observer = SourceRecoveryObservation(
            root, backup_output=backup, target_destination=destination,
            source_volume_identities=None, expected_release_manifest=release_digest,
            compose=candidate_dir / "compose.sh",
        )
        observation = observer.observe(original, recovery)
        if source_failure_resolved(root, original):
            raise CutoverBlocked("this failure is already reconciled; the source needs no recovery")
        target = observer.observe_target(original)
        source_recovery_preconditions(original, observation, target_closed=target["attributed"],
                                      now=time.time(), resuming=recovery is not None)
        return {
            "result": "COMPATIBLE",
            "kind": operations.LOCAL_CANDIDATE_REPOSITORY if local else "OFFICIAL_OPERATIONS_DIAGNOSTIC",
            "productionAuthorization": False, "operationId": operation_id,
            "candidateManifestSha256": candidate_digest,
            "installedOperationsManifestSha256": selected.digest,
            "historicalOperationsManifestSha256": observation["historicalOperationsManifestSha256"],
            "operationsTransitions": observation["operationsTransitions"],
            "sourceReleaseManifestSha256": release_digest,
            "sourceConfigurationSha256": observation["sourceConfigurationSha256"],
            "journaledConfigurationSha256": observation["sourceHistoricalConfigurationSha256"],
            "sourceFenceSha256": observation["sourceFenceSha256"],
            "sourceVolumesVerified": len(observation["sourceVolumeIdentities"]),
            "allSourceServicesStopped": observation["allSourceServicesStopped"],
            "operationalComposeResolved": True, "retainedTarget": target,
            "abandonsPreparedTarget": original["outcome"] == "IN_PROGRESS",
        }
    finally:
        os.close(descriptor)


def reconcile_pre_fence(root, backup, destination, operation_id, release_digest, *, diagnose):
    operations = sibling("operations")
    maintenance = sibling("maintenance")
    deploy = sibling("deploy")
    directory = Path(__file__).resolve().parent
    candidate_digest = hashlib.sha256(operations.read_regular(directory / operations.MANIFEST_NAME)).hexdigest()
    _, manifest = operations.verify_directory(directory, candidate_digest)
    selected = operations.classify(root)
    local = manifest["source"]["repository"] == operations.LOCAL_CANDIDATE_REPOSITORY
    if local and diagnose:
        if (selected.state != "SELECTED" or release_digest not in manifest["applicationTargets"]
                or {"kind": "operations", "operationsManifestSha256": selected.digest} not in manifest["predecessors"]):
            raise CutoverBlocked("diagnostic candidate does not bind the selected Operations and application release")
    else:
        require_recovery_release(root, release_digest)
        if directory != root / operations.VERSIONS_DIR / selected.digest or candidate_digest != selected.digest:
            raise CutoverBlocked("reconciliation requires the selected Operations manager")
        if local:
            operations.local_candidate_installation(root)
            if any(path.parent != root.parent for path in (backup, destination)):
                raise CutoverBlocked("local reconciliation paths must belong to the rehearsal workspace")
        elif (os.path.lexists(root / operations.LOCAL_CANDIDATE_MARKER)
              or manifest["source"]["repository"] != deploy.REPOSITORY
              or manifest["source"]["workflow"]["path"] != deploy.OPERATIONS_WORKFLOW):
            raise CutoverBlocked("reconciliation requires an official Operations distribution")
    descriptor = maintenance.acquire_observation_lock(root) if diagnose else maintenance.acquire(root)
    try:
        if maintenance.historical_operation_pending(root):
            raise CutoverBlocked("unresolved historical migration requires reconciliation")
        deploy.assert_no_pending_operation(root)
        record = read_journal(root)
        if not is_pre_fence_failure(record) or record["operationId"] != operation_id:
            raise CutoverBlocked("operation does not match the retained pre-fence failure")
        verify_installed_guard(root, executing=not diagnose)
        observer = SourceRecoveryObservation(
            root, backup_output=backup, target_destination=destination,
            source_volume_identities=None, expected_release_manifest=release_digest,
        )
        observation = observe_pre_fence_failure(observer, record)
        if not diagnose:
            with _journal_lock(root):
                _current(root, record)
                if not source_failure_resolved(root, record):
                    history_directory(root, create=True)
                    write_new_evidence(pre_fence_receipt_path(root, record),
                                       (json.dumps(observation, sort_keys=True) + "\n").encode())
                    source_failure_resolved(root, record)
        return {
            "result": "COMPATIBLE" if diagnose else "RECONCILED_PRE_FENCE",
            "operationId": operation_id,
            "sourceNeverFenced": True,
            "backupAndDestinationAbsent": True,
            "noReconstructionResources": True,
            "boundaryCrossed": False,
            "failedJournalSha256": observation["failedJournalSha256"],
            "nextPreparationConfigurationSha256": observation["configurationSha256"],
            "sourceVolumesVerified": len(observation["sourceObservation"]["volumeIdentities"]),
        }
    finally:
        os.close(descriptor)


def owner_source(root, record, *, restarted_after=None, additive_fd=None):
    """Re-establish the reconciled live source, allowing only an authenticated tooling transition."""
    maintenance = sibling("maintenance")
    if (not is_pre_fence_failure(record) or _boundary_crossed(record)
            or read_journal(root) != record or not source_failure_resolved(root, record)
            or maintenance.has_runtime_binding(root) or maintenance.historical_operation_pending(root)):
        raise CutoverBlocked("owner recovery requires a reconciled, never-fenced source")
    prior = read_source_recovery_journal(root)
    if prior and (prior["state"] != "SUCCEEDED" or prior["operationId"] == record["operationId"]):
        raise CutoverBlocked("conflicting source recovery")
    binding = record["binding"]
    installation = maintenance.installation_identity(root)
    if installation != binding["installationId"]:
        raise CutoverBlocked("owner recovery installation mismatch")
    receipt = json.loads(read_private_evidence(pre_fence_receipt_path(root, record)))
    observed = receipt["sourceObservation"]
    operations = sibling("operations")
    selected = operations.classify(root)
    recovery = sibling("recovery")
    if (selected.state != "SELECTED"
            or selected.manifest["source"]["repository"] != sibling("deploy").REPOSITORY):
        raise CutoverBlocked("owner recovery requires selected Operations")
    release = (root / ".active-release").read_text().strip()
    if additive_fd is not None and release == V109_RELEASE:
        # A protected deployment necessarily recreated the containers. Bind the
        # new identities to its verified journal, not to the pre-update IDs.
        verified_transition_source(root, additive_fd)
        if sibling("runtime_identity").volume_inventory(installation) != observed["volumeIdentities"]:
            raise CutoverBlocked("source storage differs after the protected update")
        observer = SourceRecoveryObservation(root, backup_output=None, target_destination=None,
                                             source_volume_identities=None, expected_release_manifest=release)
        if not observer.no_restore_resources_since(observed["observedAt"]):
            raise CutoverBlocked("conflicting reconstruction since pre-fence reconciliation")
        for row in sibling("historical_migration")._target_service_rows(installation):
            if row["HostConfig"]["RestartPolicy"]["Name"] != "unless-stopped":
                raise CutoverBlocked("updated service restart policy changed")
            if restarted_after is not None and (
                    datetime.datetime.fromisoformat(row["State"]["StartedAt"].replace("Z", "+00:00")).timestamp()
                    < restarted_after or row["RestartCount"] != 0):
                raise CutoverBlocked("updated service did not resume cleanly after protection")
        return configuration_digest(root, recovery)
    if not operations.declares_application_target(selected.manifest, channel="STABLE", manifest_sha256=release):
        raise CutoverBlocked("selected Operations cannot recover the current Stable source")
    authority = selected.manifest
    configuration = configuration_digest(root, recovery)
    if configuration != receipt["configurationSha256"]:
        previous = [p["operationsManifestSha256"] for p in selected.manifest["predecessors"]
                    if p["kind"] == "operations"]
        if (len(previous) != 1 or configuration_digest(root, recovery, operations_digest=previous[0])
                != receipt["configurationSha256"]):
            raise CutoverBlocked("reconciled source configuration changed")
        _, authority = operations.verify_directory(root / operations.VERSIONS_DIR / previous[0], previous[0])
    if not operations.declares_application_target(authority, channel="STABLE", manifest_sha256=release):
        raise CutoverBlocked("reconciled Operations did not authorize this exact source release")
    historical = sibling("historical_migration")
    historical.verified_release_provenance(root, release)
    observer = SourceRecoveryObservation(root, backup_output=None, target_destination=None,
                                         source_volume_identities=None, expected_release_manifest=release)
    policies = observer._expected_restart_policies()
    rows = historical._target_service_rows(installation)
    if (container_identity(rows) != binding["sourceContainersSha256"]
            or sibling("runtime_identity").volume_inventory(installation) != observed["volumeIdentities"]
            or not observer.no_restore_resources_since(observed["observedAt"])):
        raise CutoverBlocked("reconciled source containers, volumes or restore resources changed")
    verify_no_storage_users(historical, rows, original_services_allowed=True)
    if restarted_after is None and running_identity(rows) != observed["runningIdentitySha256"]:
        raise CutoverBlocked("source runtime changed since reconciliation")
    for row in rows:
        service = row["Config"]["Labels"]["com.docker.compose.service"]
        state = row["State"]
        if (state["Status"] != "running" or state["Health"]["Status"] != "healthy"
                or row["HostConfig"]["RestartPolicy"]["Name"] != policies[service]):
            raise CutoverBlocked("owner recovery requires the five healthy original services")
        if restarted_after is not None:
            started = datetime.datetime.fromisoformat(state["StartedAt"].replace("Z", "+00:00")).timestamp()
            if started < restarted_after or row["RestartCount"] != 0:
                raise CutoverBlocked("source did not resume cleanly from the protected capture")
    return configuration


def owner_accounts(root, subject, membership):
    if not _is_uuid(subject) or not _is_uuid(membership):
        raise CutoverBlocked("owner recovery requires one confirmed account and one membership UUID")
    identity = sibling("installation_identity")
    installation = sibling("maintenance").installation_identity(root)
    containers = identity.verify_container_identity(installation, ISSUER)
    agent = sibling("recovery").env_values(root / ".env")["KEYCLOAK_MCP_AGENT_PRINCIPAL_ID"]
    live = docker("exec", containers["core"], "printenv", "KEYCLOAK_MCP_AGENT_PRINCIPAL_ID").decode().strip()
    if not agent or live != agent:
        raise CutoverBlocked("configured agent identity is unavailable or inconsistent")
    sql = identity.psql_runner(root, containers["postgres"], identity.read_bootstrap_password(root))
    old = sql(f"SELECT principal_id FROM project_memberships WHERE id='{membership}' "
              "AND role='PROJECT_OWNER';").strip()
    if not _is_uuid(old) or agent.lower() in {old.lower(), subject.lower()}:
        raise CutoverBlocked("only a non-agent owner membership may be selected")
    result = docker("exec", "-e", "PGOPTIONS=-c default_transaction_read_only=on -c statement_timeout=5000",
                    containers["postgres"], "psql", "-XAt", "-U", "keycloak", "-d", "keycloak", "-c",
                    f"""SELECT count(*) FILTER (WHERE u.id='{subject}' AND u.enabled AND u.email_verified
                            AND u.service_account_client_link IS NULL),
                            count(*) FILTER (WHERE u.id='{old}')
                        FROM user_entity u JOIN realm r ON r.id=u.realm_id WHERE r.name='devlog'""")
    if result.strip() != b"1|0":
        raise CutoverBlocked("verified human recipient and orphaned owner required")


def recover_owner(args):
    maintenance = sibling("maintenance")
    root = maintenance.canonical_root(args.root)
    if maintenance.owner_manager_mode(root, os.getpid()) != args.mode:
        raise CutoverBlocked("use the absolute selected deploy.py with python3 -I -B")
    if any(os.environ.get(key) for key in ("DEVLOG_COMPOSE_PROJECT", "DEVLOG_RECOVERY_SAFE_MODE",
                                          "DEVLOG_COMPOSE_RELEASE_DIGEST", "DEVLOG_MAINTENANCE_FD")):
        raise CutoverBlocked("owner recovery refuses inherited runtime overrides")
    apply = args.mode == "apply"
    if apply and (not sys.stdin.isatty() or not _is_sha256(args.plan_digest)
                  or not args.backup_output or not args.recovery_identity):
        raise CutoverBlocked("apply requires an interactive terminal, plan digest and fresh backup inputs")
    fd = maintenance.acquire(root)
    try:
        maintenance.assert_available(root, fd)
        verify_installed_guard(root)
        record = read_journal(root)
        if not record or record["operationId"] != args.operation_id:
            raise CutoverBlocked("owner recovery requires the exact retained operation")
        configuration = owner_source(root, record)
        owner_accounts(root, args.subject, args.membership)
        env = dict(os.environ, DEVLOG_MAINTENANCE_FD=str(fd))
        command = [str(root / "compose.sh"), "recover-project-owner"]
        plan = subprocess.run([*command, "plan", args.subject, args.membership], cwd=root,
                              env=env, pass_fds=(fd,), stdin=subprocess.DEVNULL, capture_output=True)
        if plan.returncode:
            raise CutoverBlocked("Core refused the proposed owner recovery plan")
        if not apply:
            sys.stdout.buffer.write(plan.stdout)
            return 0
        if f"Plan digest: {args.plan_digest}".encode() not in plan.stdout.splitlines():
            raise CutoverBlocked("the approved ownership plan changed")
        backup = args.backup_output.absolute()
        identity = args.recovery_identity.absolute()
        if (backup.is_symlink() or identity.is_symlink() or os.path.lexists(backup)
                or backup.resolve() != backup or identity.resolve() != identity):
            raise CutoverBlocked("new canonical backup and private identity paths required")
        challenge = f"PROTECT-OWNER {record['binding']['installationId']} {args.operation_id} {args.plan_digest}"
        print(f"Stop and resume the original services for a verified cold backup at {backup}.\n{challenge}")
        if input("> ") != challenge:
            raise CutoverBlocked("owner protection was not confirmed")
        if owner_source(root, record) != configuration:
            raise CutoverBlocked("owner recovery source changed before capture")
        started = time.time()
        subprocess.run([str(root / "backup.sh"), str(backup), str(identity)], cwd=root, env=env,
                       pass_fds=(fd,), stdin=subprocess.DEVNULL, check=True)
        recovery = sibling("recovery")
        checksum = backup_digest(backup)
        with recovery.secure_identity(identity) as (_, private, _):
            manifest = recovery.verify_file(backup, private)
        recovery.assert_restore_inventory(manifest)
        if manifest["installationId"] != record["binding"]["installationId"] or backup_digest(backup) != checksum:
            raise CutoverBlocked("owner protection backup failed independent verification")
        historical = sibling("historical_migration")
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            rows = historical._target_service_rows(record["binding"]["installationId"])
            if len(rows) == 5 and all(r["State"].get("Health", {}).get("Status") == "healthy" for r in rows):
                break
            time.sleep(2)
        if owner_source(root, record, restarted_after=started) != configuration:
            raise CutoverBlocked("owner recovery source changed during capture")
        owner_accounts(root, args.subject, args.membership)
        print("Protection verified. Sign in again now for a fresh browser ID token.", flush=True)
        return subprocess.run([*command, "apply", args.subject, args.plan_digest, args.membership],
                              cwd=root, env=env, pass_fds=(fd,)).returncode
    finally:
        os.close(fd)


def _personal_owner_core(root: Path, fd: int, arguments: list[str], input_data: bytes = b"") -> bytes:
    env = dict(os.environ, DEVLOG_MAINTENANCE_FD=str(fd))
    command = [str(root / "compose.sh"), "personal-project-owner", *arguments]
    try:
        completed = subprocess.run(command, cwd=root, env=env, input=input_data,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   pass_fds=(fd,), timeout=90, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CutoverBlocked("the protected Core ownership command could not be completed") from error
    if completed.returncode:
        raise CutoverBlocked("Core refused the protected personal ownership operation")
    return completed.stdout


def _personal_baseline_core(root: Path, fd: int, arguments: list[str],
                            input_data: bytes = b"") -> bytes:
    env = dict(os.environ, DEVLOG_MAINTENANCE_FD=str(fd))
    installation = sibling("maintenance").installation_identity(root)
    if len(arguments) > 1 and arguments[1] == installation:
        arguments = [arguments[0], *arguments[2:]]
    command = [str(root / "compose.sh"), "personal-installation-baseline", *arguments]
    try:
        completed = subprocess.run(command, cwd=root, env=env, input=input_data,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   pass_fds=(fd,), timeout=90, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CutoverBlocked("the protected Core baseline command could not be completed") from error
    if completed.returncode:
        raise CutoverBlocked("Core refused the protected prospective-baseline operation")
    return completed.stdout


BASELINE_CONFIG_SCHEMA = "devlog-config-observation-v1"
BASELINE_CONFIG_CANONICALIZER = "devlog-config-canonical-v1"
BASELINE_REQUIRED_CONFIGURATION = (
    ".env", ".project", "compose.yaml", "keycloak/devlog-realm.json",
    "secrets/postgres-bootstrap", "secrets/devlog-db", "secrets/keycloak-db",
    "secrets/keycloak-admin", "secrets/devlog-service-auth",
    "secrets/devlog-credential-encryption",
)
BASELINE_OPTIONAL_CONFIGURATION = (
    ".development-policy.json",
)
BASELINE_RUNTIME_ENVIRONMENT = {
    "postgres": (
        "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD_FILE", "DEVLOG_DB_PASSWORD",
        "KEYCLOAK_DB_PASSWORD", "DEVLOG_STANDALONE_INSTALLATION_ID", "KEYCLOAK_ISSUER_URI",
    ),
    "keycloak": (
        "KC_DB", "KC_DB_URL", "KC_DB_USERNAME", "KC_DB_PASSWORD",
        "KC_BOOTSTRAP_ADMIN_USERNAME", "KC_BOOTSTRAP_ADMIN_PASSWORD", "KC_HOSTNAME",
        "KC_PROXY_HEADERS", "KC_HTTP_ENABLED", "KC_HOSTNAME_STRICT", "KC_HEALTH_ENABLED",
    ),
    "ai-engine": (
        "CORE_BASE_URL", "LLM_PROVIDER", "LLM_MODEL", "LLM_MAX_RETRIES",
        "EMBEDDING_PROVIDER", "ANTHROPIC_WORKSPACE_ID", "LLM_API_KEY", "EMBEDDING_API_KEY",
        "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENROUTER_API_KEY",
        "CHATGPT_OAUTH_ENABLED", "CHATGPT_REDIRECT_URI", "CHATGPT_EXT_AGENT_HOST_ID",
        "CHATGPT_OAUTH_STORE_PATH", "DEVLOG_BINDING_STORE_PATH", "DEVLOG_CREDENTIAL_STORE_PATH",
        "DEVLOG_CREDENTIAL_ENCRYPTION_KEY", "DEVLOG_SERVICE_AUTH_SECRET",
    ),
    "core": (
        "DB_URL", "DB_USERNAME", "DB_PASSWORD", "AI_ENGINE_BASE_URL", "AI_ENGINE_PUBLIC_BASE_URL",
        "COLLECTION_WORKSPACE_ROOT", "DEVLOG_SERVICE_AUTH_SECRET", "KEYCLOAK_ISSUER_URI",
        "KEYCLOAK_AUDIENCE", "DEVLOG_STANDALONE_INSTALLATION_ID", "DEVLOG_RECOVERY_SAFE_MODE",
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
        "KEYCLOAK_MCP_CLIENT_DECISION_PROJECTS", "KEYCLOAK_MCP_PROJECT_ADMINISTRATION_ENABLED", "SERVER_PORT",
        "SPRING_PROFILES_ACTIVE",
    ),
    "frontend": (),
}
# Set by the pinned image itself, never by Compose. Observed and bound like every other value.
BASELINE_IMAGE_ENVIRONMENT = {"keycloak": ("KC_RUN_IN_CONTAINER",)}
BASELINE_CONFIG_PREFIXES = (
    "DEVLOG_", "KEYCLOAK_", "KC_", "LLM_", "EMBEDDING_", "CHATGPT_", "RETRIEVAL_",
    "REPOSITORY_", "AI_ENGINE_", "DATABASE_", "DB_", "POSTGRES_", "OPENAI_",
    "ANTHROPIC_", "GEMINI_", "GOOGLE_", "OPENROUTER_",
)


def _baseline_json(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _baseline_hmac(secret: str, domain: str, value: bytes) -> str:
    subkey = hmac.new(secret.encode("ascii"), domain.encode("ascii"), hashlib.sha256).digest()
    return hmac.new(subkey, value, hashlib.sha256).hexdigest()


SELECTED_MANAGER_DOMAIN = "devlog-selected-manager-tip-v1"


def _personal_owner_stdin(lines: list[str], tip: str) -> bytes:
    """Serialize protected owner stdin: the ordered private lines, then the selected-manager tip line.

    Core reads this exact order. An empty tip line means no prospective baseline is recorded.
    """
    return "".join(value + "\n" for value in [*lines, tip]).encode("ascii")


def _prospective_baseline_recorded(root: Path, installation: str, fd: int) -> bool:
    """Ask the installation's own database whether a prospective baseline row exists (ADR-093 D6)."""
    if not re.fullmatch(r"devlog-[0-9a-f]{16}", installation):
        raise CutoverBlocked("the installation identity is malformed")
    # Two statements: PostgreSQL resolves every table a statement names, even in a branch it would not take.
    for query in (
            "SELECT to_regclass('prospective_installation_baselines') IS NOT NULL",
            "SELECT EXISTS (SELECT 1 FROM prospective_installation_baselines "
            "WHERE installation_id = '" + installation + "')"):
        try:
            completed = subprocess.run(
                [str(root / "compose.sh"), "exec", "-T", "postgres", "psql", "-X", "-U", "devlog_bootstrap",
                 "-d", "devlog_ai", "-v", "ON_ERROR_STOP=1", "-Atc", query],
                cwd=root, env=dict(os.environ, DEVLOG_MAINTENANCE_FD=str(fd)), stdin=subprocess.DEVNULL,
                capture_output=True, pass_fds=(fd,), timeout=30, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise CutoverBlocked("the prospective baseline state could not be read") from error
        if completed.returncode or completed.stdout.strip() not in (b"t", b"f"):
            raise CutoverBlocked("the prospective baseline state is malformed")
        if completed.stdout.strip() == b"f":
            return False
    return True


def _personal_owner_selected_manager_tip(root: Path, installation: str, fd: int) -> str:
    """ADR-093 D9/D1: authenticated selected-manager tip, or an empty line when no baseline is recorded.

    Core decides applicability. A wrong choice here can only cause a refusal, never a bypass.
    """
    if not sibling("maintenance").has_runtime_binding(root):
        # Only a released installation can hold a baseline. The retained pre-fence source also keeps
        # Compose commands blocked, so do not ask its database.
        return ""
    if not _prospective_baseline_recorded(root, installation, fd):
        return ""
    active = _baseline_runtime_observations(root, installation)
    secret = _baseline_secret(root)
    observation = _baseline_configuration_observation(root, active["rows"], secret)
    configuration_sha = hashlib.sha256(observation.encode("utf-8")).hexdigest()
    fields = [installation, active["operationsDigest"], active["candidateDigest"], active["releaseDigest"],
              BASELINE_CONFIG_SCHEMA, configuration_sha, active["runtimeSha256"], active["stateSha256"]]
    canonical = (SELECTED_MANAGER_DOMAIN + "\n" + "".join(value + "\n" for value in fields)).encode("utf-8")
    mac = _baseline_hmac(secret, SELECTED_MANAGER_DOMAIN, canonical)
    return "|".join(fields + [mac])


def _baseline_secret(root: Path) -> str:
    path = root / "secrets" / "devlog-service-auth"
    if (path.parent.is_symlink() or path.is_symlink() or not path.is_file()):
        raise CutoverBlocked("the existing installation protection-verification key is unavailable")
    info = path.stat(follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600):
        raise CutoverBlocked("the existing installation protection-verification key is unsafe")
    value = path.read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise CutoverBlocked("the existing installation protection-verification key is malformed")
    return value


def _baseline_configuration_observation(root: Path, rows: dict[str, dict], secret: str) -> str:
    """Canonical effective configuration evidence; raw values never leave this process."""
    members = []
    for relative in BASELINE_REQUIRED_CONFIGURATION:
        path = root / relative
        cursor = root
        unsafe_parent = False
        for component in Path(relative).parts[:-1]:
            cursor = cursor / component
            unsafe_parent = unsafe_parent or cursor.is_symlink()
        if unsafe_parent or path.is_symlink() or not path.is_file():
            raise CutoverBlocked("a required baseline configuration member is missing or unsafe")
        info = path.stat(follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise CutoverBlocked("a required baseline configuration member is not a regular file")
        if relative.startswith("secrets/") and (
                info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600):
            raise CutoverBlocked("a protected baseline secret has unsafe ownership or permissions")
        if info.st_size > 1_048_576:
            raise CutoverBlocked("a baseline configuration member exceeds its evidence bound")
        raw = path.read_bytes()
        digest = _baseline_hmac(
            secret, "devlog-prospective-config-member-v1", relative.encode("utf-8") + b"\0" + raw)
        members.append({
            "memberId": "file:" + relative,
            "source": "installation-filesystem:" + relative,
            "precedence": "exact-selected-installation-file",
            "present": True,
            "mode": stat.S_IMODE(info.st_mode),
            "commitment": digest,
            "commitmentKind": "HMAC-SHA256",
        })
    for relative in BASELINE_OPTIONAL_CONFIGURATION:
        path = root / relative
        cursor = root
        unsafe_parent = False
        for component in Path(relative).parts[:-1]:
            cursor = cursor / component
            unsafe_parent = unsafe_parent or cursor.is_symlink()
        if unsafe_parent or path.is_symlink():
            raise CutoverBlocked("an optional baseline configuration member is a symlink")
        present = path.exists()
        if present and not path.is_file():
            raise CutoverBlocked("an optional baseline configuration member is not a regular file")
        raw = path.read_bytes() if present else b""
        members.append({
            "memberId": "file:" + relative,
            "source": "installation-filesystem:" + relative,
            "precedence": "exact-selected-installation-file",
            "present": present,
            "mode": stat.S_IMODE(path.stat(follow_symlinks=False).st_mode) if present else None,
            "commitment": (_baseline_hmac(
                secret, "devlog-prospective-config-member-v1",
                relative.encode("utf-8") + b"\0" + raw) if present else None),
            "commitmentKind": "HMAC-SHA256",
        })

    if set(rows) != set(BASELINE_RUNTIME_ENVIRONMENT):
        raise CutoverBlocked("supported service inventory differs from the configuration contract")
    for service in sorted(rows):
        container_id = rows[service].get("ID")
        if not re.fullmatch(r"[a-f0-9]{12,64}", str(container_id)):
            raise CutoverBlocked("a service identity is unavailable for configuration observation")
        try:
            raw_env = subprocess.run(
                ["docker", "inspect", "--type", "container", "--format", "{{json .Config.Env}}",
                 container_id],
                cwd=root, stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=False,
            )
            if raw_env.returncode:
                raise ValueError
            if len(raw_env.stdout) > 2_097_152:
                raise ValueError
            environment = json.loads(raw_env.stdout)
            if not isinstance(environment, list) or len(environment) > 1024:
                raise ValueError
            parsed = {}
            for entry in environment:
                if not isinstance(entry, str) or "=" not in entry:
                    raise ValueError
                name, value = entry.split("=", 1)
                if (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or name in parsed
                        or len(entry) > 65_536):
                    raise ValueError
                parsed[name] = value
        except (OSError, subprocess.TimeoutExpired, ValueError, UnicodeDecodeError) as error:
            raise CutoverBlocked("effective service configuration could not be observed safely") from error
        image_names = BASELINE_IMAGE_ENVIRONMENT.get(service, ())
        for name, value in sorted(parsed.items()):
            if (name.startswith(BASELINE_CONFIG_PREFIXES)
                    and name not in (*BASELINE_RUNTIME_ENVIRONMENT[service], *image_names)):
                raise CutoverBlocked("an unsupported application configuration member was observed")
        for name in (*BASELINE_RUNTIME_ENVIRONMENT[service], *image_names):
            present = name in parsed
            value = parsed.get(name, "")
            raw = value.encode("utf-8")
            digest = (_baseline_hmac(
                secret, "devlog-prospective-config-member-v1",
                f"{service}.{name}\0".encode() + raw) if present else None)
            members.append({
                "memberId": f"container-env:{service}:{name}",
                "source": (f"image:{service}.environment.{name}" if name in image_names
                           else f"compose.yaml:services.{service}.environment.{name}"),
                "precedence": "effective-container-value-after-Compose-resolution",
                "present": present,
                "commitment": digest,
                "commitmentKind": "HMAC-SHA256",
            })
    observation = {
        "schemaVersion": "1",
        "canonicalizer": BASELINE_CONFIG_CANONICALIZER,
        "observationSchema": BASELINE_CONFIG_SCHEMA,
        "members": sorted(members, key=lambda member: member["memberId"]),
    }
    return _baseline_json(observation).decode("utf-8")


def _baseline_migration_fingerprint(root: Path, postgres_container: str) -> str:
    if not re.fullmatch(r"[a-f0-9]{12,64}", postgres_container):
        raise CutoverBlocked("verified PostgreSQL container identity is malformed")
    query = (
        "SELECT COALESCE(string_agg(COALESCE(version,'') || ':' || "
        "COALESCE(checksum::text,'') || ':' || success::text, E'\\n' "
        "ORDER BY installed_rank), '') FROM flyway_schema_history"
    )
    try:
        result = subprocess.run(
            ["docker", "exec", "-i", postgres_container, "psql", "-X", "-U", "devlog_bootstrap",
             "-d", "devlog_ai", "-v", "ON_ERROR_STOP=1", "-Atc", query],
            cwd=root, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CutoverBlocked("Flyway migration state could not be read") from error
    if result.returncode:
        raise CutoverBlocked("Flyway migration state could not be verified")
    try:
        history = result.stdout.decode("utf-8", "strict").strip().splitlines()
    except UnicodeDecodeError as error:
        raise CutoverBlocked("Flyway migration state is malformed") from error
    if not history or any(not row.endswith(":true") for row in history):
        raise CutoverBlocked("Flyway history is empty or contains an unsuccessful migration")
    return hashlib.sha256("\n".join(history).encode("utf-8")).hexdigest()


def _baseline_runtime_observations(root: Path, installation: str):
    deployment = sibling("deploy")
    released = _personal_owner_released_source(root)
    binding, release_digest = released
    if binding.get("installationId") != installation:
        raise CutoverBlocked("released runtime belongs to a different installation")
    target = deployment.active_development_target(root, release_digest)
    if target is None or not target.candidate_manifest_sha256:
        raise CutoverBlocked("the active authenticated Development target is unavailable")
    manifest = deployment.runtime_manifest(target.manifest, target)
    rows = deployment.observe_runtime(root, manifest, stopped=False)
    migration = _baseline_migration_fingerprint(root, rows["postgres"]["ID"])
    stable_services = {
        name: {
            "project": row.get("Project"),
            "image": row.get("Image"),
            "state": row.get("State"),
            "health": row.get("Health"),
            "restartPolicy": row.get("RestartPolicy"),
        }
        for name, row in sorted(rows.items())
    }
    runtime_sha = hashlib.sha256(_baseline_json({
        "installationId": installation,
        "releaseManifestSha256": release_digest,
        "services": stable_services,
    })).hexdigest()
    state_sha = hashlib.sha256(_baseline_json({
        "migrationFingerprint": migration,
        "servicesHealthy": stable_services,
        "writerState": "all supported application services running healthy",
        "maintenanceCoordinator": "exclusive-installation-lock-held",
    })).hexdigest()
    operations = sibling("operations")
    selected = (root / ".active-operations").read_text(encoding="ascii").strip()
    if not _is_sha256(selected):
        raise CutoverBlocked("the selected Operations identity is malformed")
    _, operations_manifest = operations.verify_directory(
        root / operations.VERSIONS_DIR / selected, selected,
    )
    return {
        "binding": binding,
        "releaseDigest": release_digest,
        "releaseManifest": manifest,
        "candidateDigest": target.candidate_manifest_sha256.removeprefix("sha256:"),
        "operationsDigest": selected,
        "operationsManifest": operations_manifest,
        "rows": rows,
        "migrationFingerprint": migration,
        "runtimeSha256": runtime_sha,
        "stateSha256": state_sha,
    }


def _baseline_protection(root: Path, backup: Path, identity: Path, installation: str, *, expected=None):
    recovery = sibling("recovery")
    initial_sha = backup_digest(backup)
    manifest = recovery.verify_file(backup, identity)
    recovery.assert_restore_inventory(manifest)
    if (manifest.get("installationId") != installation
            or manifest.get("consistency", {}).get("mode")
            != "all-compose-services-stopped; PostgreSQL cleanly stopped"
            or manifest.get("consistency", {}).get("writersVerifiedStopped") is not True):
        raise CutoverBlocked("encrypted protection did not independently verify stopped writers")
    backup_sha = backup_digest(backup)
    if not _is_sha256(backup_sha) or initial_sha != backup_sha:
        raise CutoverBlocked("encrypted protection digest is invalid")
    protection_id = manifest.get("backupSetId")
    if not _is_uuid(protection_id):
        raise CutoverBlocked("verified protection has no valid backup-set identity")
    manifest_sha = hashlib.sha256(_baseline_json(manifest)).hexdigest()
    if expected is not None and (protection_id, backup_sha, manifest_sha) != expected:
        raise CutoverBlocked("protection changed after EIRA issuance; revoke and reconcile before retry")
    return manifest, protection_id, backup_sha, manifest_sha


def _baseline_plan_digest(installation: str, issuer: str, subject: str, operation: str,
                          operations_digest: str, candidate_digest: str, release_digest: str,
                          config_sha: str, runtime_sha: str, state_sha: str,
                          protection_reference: str, protection_sha: str,
                          protection_evidence_sha: str) -> str:
    canonical = (
        "devlog-prospective-installation-baseline-v1\n"
        + installation + "\n" + issuer + "\n" + subject + "\n" + operation + "\n"
        + "ESTABLISH_PROSPECTIVE_BASELINE\n" + operations_digest + "\n" + candidate_digest + "\n"
        + release_digest + "\n" + BASELINE_CONFIG_SCHEMA + "\n" + config_sha + "\n"
        + runtime_sha + "\n" + state_sha + "\n" + protection_reference + "\n"
        + protection_sha + "\n" + protection_evidence_sha + "\n"
        + "historical:ops-15-to-ops-16-unresolved\n"
        + "historical:configuration-continuity-unresolved\n"
        + "historical:ownership-unattributed\n"
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _baseline_evidence_mac(installation: str, subject: str, operation: str,
                           operations_digest: str, candidate_digest: str, release_digest: str,
                           config_sha: str, runtime_sha: str, state_sha: str,
                           protection_reference: str, protection_sha: str,
                           protection_evidence_sha: str, service_secret: str) -> str:
    canonical = (
        "devlog-prospective-baseline-evidence-v1\n"
        + installation + "\n" + ISSUER + "\n" + subject + "\n" + operation + "\n"
        + operations_digest + "\n" + candidate_digest + "\n" + release_digest + "\n"
        + BASELINE_CONFIG_SCHEMA + "\n" + config_sha + "\n" + runtime_sha + "\n"
        + state_sha + "\n" + protection_reference + "\n" + protection_sha + "\n"
        + protection_evidence_sha + "\n"
    ).encode("utf-8")
    return _baseline_hmac(service_secret, "devlog-prospective-baseline-evidence-v1", canonical)


def _baseline_successor_evidence_mac(installation: str, predecessor_operations: str,
                                     successor_operations: str, candidate: str, release: str,
                                     configuration_sha: str, runtime_sha: str, state_sha: str,
                                     transition_sha: str, service_secret: str,
                                     application_transition: str = "") -> str:
    canonical = (
        "devlog-prospective-baseline-successor-v1\n"
        + installation + "\n" + predecessor_operations + "\n" + successor_operations + "\n"
        + candidate + "\n" + release + "\n" + BASELINE_CONFIG_SCHEMA + "\n"
        + configuration_sha + "\n" + runtime_sha + "\n" + state_sha + "\n"
        + transition_sha + "\n" + (application_transition or "") + "\n"
    ).encode("utf-8")
    return _baseline_hmac(
        service_secret, "devlog-prospective-baseline-successor-v1", canonical)


def _baseline_result_fields(output: bytes) -> dict:
    result = {}
    for line in output.decode("utf-8", "strict").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            if key in {"authorization", "operation", "expires", "plan", "capability"}:
                result[key] = value
    if (set(result) != {"authorization", "operation", "expires", "plan", "capability"}
            or not _is_uuid(result["authorization"]) or not _is_uuid(result["operation"])
            or not _is_sha256(result["plan"])
            or not re.fullmatch(r"[A-Za-z0-9_-]{43}", result["capability"])):
        raise CutoverBlocked("Core did not return a complete exact-plan baseline authorization")
    return result


def establish_prospective_baseline(args):
    """Establish the single prospective baseline under existing selected Operations controls."""
    maintenance = sibling("maintenance")
    root = maintenance.canonical_root(args.root)
    expected_mode = "prospective-baseline-" + args.mode
    if maintenance.owner_manager_mode(root, os.getpid()) != expected_mode:
        raise CutoverBlocked("use the absolute selected Operations manager under python3 -I -B")
    if any(os.environ.get(key) for key in (
            "DEVLOG_COMPOSE_PROJECT", "DEVLOG_RECOVERY_SAFE_MODE", "DEVLOG_COMPOSE_RELEASE_DIGEST",
            "DEVLOG_MAINTENANCE_FD")):
        raise CutoverBlocked("prospective baseline refuses inherited runtime overrides")
    if not _is_uuid(args.operation_id):
        raise CutoverBlocked("baseline operation identity must be an exact UUID")
    if args.mode in {"assess", "establish", "revoke"} and not _is_uuid(args.subject or ""):
        raise CutoverBlocked("direct human subject must be an exact UUID")
    if args.mode == "revoke" and not _is_uuid(args.authorization_id or ""):
        raise CutoverBlocked("baseline authorization identity must be an exact UUID")
    backup = args.backup_output.absolute() if args.backup_output else None
    identity = args.recovery_identity.absolute() if args.recovery_identity else None
    if args.mode == "establish" and (
            backup is None or identity is None or backup.is_symlink() or identity.is_symlink()
            or os.path.lexists(backup) or backup.resolve() != backup or identity.resolve() != identity):
        raise CutoverBlocked("establishment requires new canonical backup and private identity paths")
    if args.mode != "reconcile" and (
            not sys.stdin.isatty() or not sys.stderr.isatty()):
        raise CutoverBlocked("human authentication and exact confirmation require an interactive terminal")

    fd = maintenance.acquire(root)
    try:
        maintenance.assert_available(root, fd)
        verify_installed_guard(root)
        if maintenance.historical_operation_pending(root):
            raise CutoverBlocked("an unresolved historical operation prevents baseline establishment")
        installation = maintenance.installation_identity(root)
        if not re.fullmatch(r"devlog-[0-9a-f]{16}", installation):
            raise CutoverBlocked("installation identity is not eligible for prospective personal recovery")
        operation = str(uuid.UUID(args.operation_id))

        if args.mode == "reconcile":
            result = _personal_baseline_core(root, fd, ["reconcile", installation, operation])
            sys.stdout.buffer.write(result)
            return 0
        if args.mode == "revoke":
            confirmation = (
                f"REVOKE PERSONAL BASELINE AUTHORIZATION {args.authorization_id} "
                f"{installation} {args.subject}"
            )
            _challenge("Confirm revocation of this unused baseline authorization:\n" + confirmation,
                       confirmation)
            token = _personal_owner_proof("Fresh DevLog browser ID token for baseline revocation: ")
            result = _personal_baseline_core(root, fd, [
                "revoke", installation, operation, args.authorization_id, args.subject,
            ], (confirmation + "\n" + token + "\n").encode("ascii"))
            _personal_owner_evidence(root, "BASELINE_AUTHORIZATION_REVOKED", operation, {
                "authorizationId": args.authorization_id, "humanSubject": args.subject,
                "installationId": installation,
            })
            sys.stdout.buffer.write(result)
            return 0

        active = _baseline_runtime_observations(root, installation)
        service_secret = _baseline_secret(root)
        config = _baseline_configuration_observation(root, active["rows"], service_secret)
        config_sha = hashlib.sha256(config.encode("utf-8")).hexdigest()

        human_token = _personal_owner_proof("Fresh DevLog browser ID token for prospective baseline assessment: ")
        assessment = _personal_baseline_core(root, fd, [
            "assess", installation, operation, args.subject,
        ], (human_token + "\n").encode("ascii"))
        if args.mode == "assess":
            sys.stdout.buffer.write(assessment)
            return 0

        preliminary = hashlib.sha256(_baseline_json({
            "schemaVersion": 1,
            "operationId": operation,
            "installationId": installation,
            "issuer": ISSUER,
            "subject": args.subject,
            "operationsManifestSha256": active["operationsDigest"],
            "candidateManifestSha256": active["candidateDigest"],
            "releaseManifestSha256": active["releaseDigest"],
            "configurationObservationSha256": config_sha,
            "runtimeObservationSha256": active["runtimeSha256"],
            "stateObservationSha256": active["stateSha256"],
        })).hexdigest()
        _personal_owner_evidence(root, "BASELINE_PREPARATION_INTENT", operation, {
            "installationId": installation, "humanSubject": args.subject,
            "operationsManifestSha256": active["operationsDigest"],
            "candidateManifestSha256": active["candidateDigest"],
            "releaseManifestSha256": active["releaseDigest"],
            "configurationObservationSha256": config_sha,
            "runtimeObservationSha256": active["runtimeSha256"],
            "stateObservationSha256": active["stateSha256"],
            "preliminaryPlanSha256": preliminary,
        })
        protection_challenge = (
            f"PROTECT-PROSPECTIVE-BASELINE {installation} {operation} {preliminary}"
        )
        _challenge(
            "Review the read-only eligibility and preliminary plan. Confirm only the fresh "
            "encrypted protection step; this does not approve the final plan:\n" + protection_challenge,
            protection_challenge,
        )
        env = dict(os.environ, DEVLOG_MAINTENANCE_FD=str(fd))
        subprocess.run([str(root / "backup.sh"), str(backup), str(identity)], cwd=root, env=env,
                       pass_fds=(fd,), stdin=subprocess.DEVNULL, check=True)
        manifest, protection_reference, protection_sha, protection_evidence_sha = _baseline_protection(
            root, backup, identity, installation)

        # Backup stops every supported service and PostgreSQL. Re-observe after restart while
        # retaining the installation maintenance descriptor; never infer fencing from the lock.
        deployment = sibling("deploy")
        deadline = time.monotonic() + 300
        after = None
        while time.monotonic() < deadline:
            try:
                after = _baseline_runtime_observations(root, installation)
                break
            except Exception:
                time.sleep(2)
        if after is None:
            raise CutoverBlocked("services did not return to a healthy, observable state after protection")
        if (after["releaseDigest"] != active["releaseDigest"]
                or after["candidateDigest"] != active["candidateDigest"]
                or after["operationsDigest"] != active["operationsDigest"]
                or after["runtimeSha256"] != active["runtimeSha256"]
                or after["migrationFingerprint"] != active["migrationFingerprint"]):
            raise CutoverBlocked("runtime, storage, migration, writer, or release state drifted during protection")
        after_config = _baseline_configuration_observation(root, after["rows"], service_secret)
        if after_config != config:
            raise CutoverBlocked("effective protected configuration changed during backup and restart")
        expected_release = sibling("recovery").effective_release_values(root)
        expected_images = {key: value for key, value in expected_release.items()
                           if key.endswith("_IMAGE") and value}
        if manifest.get("release") != expected_images:
            raise CutoverBlocked("verified protection release identity differs from the active runtime")

        runtime_sha = after["runtimeSha256"]
        state_sha = hashlib.sha256(_baseline_json({
            "migrationFingerprint": after["migrationFingerprint"],
            "servicesHealthy": {
                name: {
                    "project": row.get("Project"), "image": row.get("Image"),
                    "state": row.get("State"), "health": row.get("Health"),
                    "restartPolicy": row.get("RestartPolicy"),
                }
                for name, row in sorted(after["rows"].items())
            },
            "writerState": "backup verified all supported application writers and PostgreSQL stopped",
            "maintenanceCoordinator": "exclusive-installation-lock-held-through-core-reconciliation",
        })).hexdigest()
        plan = _baseline_plan_digest(
            installation, ISSUER, args.subject, operation, after["operationsDigest"],
            after["candidateDigest"], after["releaseDigest"], config_sha, runtime_sha, state_sha,
            protection_reference, protection_sha, protection_evidence_sha,
        )
        exact_confirmation = (
            f"AUTHORIZE PERSONAL PROSPECTIVE BASELINE {installation} {operation} {plan}"
        )
        print("Final prospective-baseline plan (secret-free):", flush=True)
        print(json.dumps({
            "installationId": installation,
            "scope": "PERSONAL",
            "humanSubject": args.subject,
            "operationId": operation,
            "operationsManifestSha256": after["operationsDigest"],
            "candidateManifestSha256": after["candidateDigest"],
            "releaseManifestSha256": after["releaseDigest"],
            "configurationSchema": BASELINE_CONFIG_SCHEMA,
            "configurationObservationSha256": config_sha,
            "runtimeObservationSha256": runtime_sha,
            "stateObservationSha256": state_sha,
            "protectionReference": protection_reference,
            "protectionSha256": protection_sha,
            "protectionEvidenceSha256": protection_evidence_sha,
            "finalPlanSha256": plan,
            "historicalLimitations": [
                "ops-15-to-ops-16 continuity unresolved",
                "historical configuration continuity unresolved",
                "historical ownership attribution unresolved",
            ],
        }, sort_keys=True, indent=2), flush=True)
        _personal_owner_evidence(root, "BASELINE_INTENT", operation, {
            "installationId": installation, "humanSubject": args.subject,
            "operationsManifestSha256": after["operationsDigest"],
            "candidateManifestSha256": after["candidateDigest"],
            "releaseManifestSha256": after["releaseDigest"],
            "configurationObservationSha256": config_sha,
            "runtimeObservationSha256": runtime_sha, "stateObservationSha256": state_sha,
            "protectionReference": protection_reference, "protectionSha256": protection_sha,
            "protectionEvidenceSha256": protection_evidence_sha, "finalPlanSha256": plan,
            "backupSetId": manifest["backupSetId"],
        })
        _challenge("Confirm only this exact final baseline plan:\n" + exact_confirmation,
                   exact_confirmation)
        authorization_token = _personal_owner_proof(
            "Fresh DevLog browser ID token for exact final baseline authorization: ")
        local_mac = _baseline_evidence_mac(
            installation, args.subject, operation, after["operationsDigest"],
            after["candidateDigest"], after["releaseDigest"], config_sha, runtime_sha, state_sha,
            protection_reference, protection_sha, protection_evidence_sha, service_secret,
        )
        core_fields = [
            after["operationsDigest"], after["candidateDigest"], after["releaseDigest"],
            BASELINE_CONFIG_SCHEMA, config_sha, runtime_sha, state_sha, protection_reference,
            protection_sha, protection_evidence_sha, local_mac,
        ]
        core_args = ["authorize", installation, operation, args.subject, *core_fields]
        authorize_input = (
            config + "\n" + exact_confirmation + "\n" + authorization_token + "\n"
        ).encode("utf-8")
        try:
            auth_output = _personal_baseline_core(root, fd, core_args, authorize_input)
        except CutoverBlocked:
            # Issuance may have committed even if the command response was lost. Reconcile
            # the exact operation before any retry and revoke an unconsumed authority whose
            # one-time capability cannot be recovered from the manager process.
            status = _personal_baseline_core(root, fd, ["reconcile", installation, operation])
            status_text = status.decode("utf-8", "strict")
            state_line = next((line for line in status_text.splitlines()
                               if line.startswith("Baseline state: ")), "")
            if (state_line == "Baseline state: ESTABLISHED"
                    and f"plan={plan}" in status_text and "baseline=" in status_text):
                sys.stdout.buffer.write(status)
                _personal_owner_evidence(root, "BASELINE_RECONCILED", operation, {
                    "finalPlanSha256": plan, "coreResult": status_text.strip(),
                })
                return 0
            if state_line == "Baseline state: ISSUED" and f"plan={plan}" in status_text:
                auth_id = next((line.partition("=")[2] for line in status_text.splitlines()
                                if line.startswith("authorization=")), "")
                if not _is_uuid(auth_id):
                    raise CutoverBlocked("issued baseline authority could not be reconciled by identity")
                revoke_confirmation = (
                    f"REVOKE PERSONAL BASELINE AUTHORIZATION {auth_id} {installation} {args.subject}"
                )
                _challenge(
                    "Core issued authority but its one-time capability was not received. Revoke it "
                    "before retrying:\n" + revoke_confirmation,
                    revoke_confirmation,
                )
                revoke_token = _personal_owner_proof(
                    "Fresh DevLog browser ID token for lost-response authorization revocation: ")
                revoked = _personal_baseline_core(root, fd, [
                    "revoke", installation, operation, auth_id, args.subject,
                ], (revoke_confirmation + "\n" + revoke_token + "\n").encode("ascii"))
                _personal_owner_evidence(root, "BASELINE_AUTHORIZATION_REVOKED", operation, {
                    "authorizationId": auth_id, "finalPlanSha256": plan,
                    "reconciliation": "Core issued but response was lost; capability not retried",
                })
                raise CutoverBlocked(
                    "Core issuance was reconciled and revoked; review and restart with a new operation")
            if state_line != "Baseline state: NOT_STARTED":
                _personal_owner_evidence(root, "BASELINE_UNKNOWN", operation, {
                    "finalPlanSha256": plan, "reconciliation": status_text.strip(),
                })
                raise CutoverBlocked("Core issuance outcome is uncertain; preserve evidence and reconcile")
            raise CutoverBlocked("Core confirms no authorization was issued; review before restarting")
        authorization = _baseline_result_fields(auth_output)
        if authorization["operation"] != operation or authorization["plan"] != plan:
            raise CutoverBlocked("Core authorization differs from the durable final-plan intent")
        _personal_owner_evidence(root, "BASELINE_AUTHORIZED", operation, {
            "authorizationId": authorization["authorization"], "finalPlanSha256": plan,
            "expiresAt": authorization["expires"], "installationId": installation,
        })
        apply_token = _personal_owner_proof(
            "Fresh DevLog browser ID token for baseline consumption: ")
        # Recheck the exact selected Operations, protected configuration and runtime directly
        # before the Core transaction. Any drift after authorization requires revocation.
        final_active = _baseline_runtime_observations(root, installation)
        final_config = _baseline_configuration_observation(root, final_active["rows"], service_secret)
        if (final_config != config or final_active["runtimeSha256"] != runtime_sha
                or final_active["releaseDigest"] != after["releaseDigest"]
                or final_active["operationsDigest"] != after["operationsDigest"]
                or final_active["migrationFingerprint"] != after["migrationFingerprint"]):
            raise CutoverBlocked("state changed after EIRA issuance; revoke and reconcile before retry")
        _personal_owner_evidence(root, "BASELINE_APPLY_INTENT", operation, {
            "authorizationId": authorization["authorization"], "finalPlanSha256": plan,
            "installationId": installation,
        })
        apply_args = [
            "apply", installation, operation, args.subject, authorization["authorization"],
            *core_fields,
        ]
        apply_input = (
            config + "\n" + exact_confirmation + "\n" + apply_token + "\n"
            + authorization["capability"] + "\n"
        ).encode("utf-8")
        # A failed protection check is a refusal before dispatch, never a lost Core response.
        _baseline_protection(root, backup, identity, installation,
                             expected=(protection_reference, protection_sha, protection_evidence_sha))
        try:
            result = _personal_baseline_core(root, fd, apply_args, apply_input)
        except CutoverBlocked:
            # The Core receipt is authoritative. Never blindly repeat the transaction.
            result = _personal_baseline_core(root, fd, ["reconcile", installation, operation])
            state_line = next((line for line in result.decode("utf-8", "strict").splitlines()
                               if line.startswith("Baseline state: ")), "")
            reconciliation = result.decode("utf-8", "strict")
            if (state_line == "Baseline state: ESTABLISHED"
                    and f"authorization={authorization['authorization']}" in reconciliation
                    and f"plan={plan}" in reconciliation
                    and "baseline=" in reconciliation):
                sys.stdout.buffer.write(result)
                _personal_owner_evidence(root, "BASELINE_RECONCILED", operation, {
                    "authorizationId": authorization["authorization"],
                    "finalPlanSha256": plan, "coreResult": result.decode("utf-8", "replace").strip(),
                })
                return 0
            if (state_line == "Baseline state: ISSUED"
                    and f"authorization={authorization['authorization']}" in reconciliation
                    and f"plan={plan}" in reconciliation):
                revoke_confirmation = (
                    f"REVOKE PERSONAL BASELINE AUTHORIZATION {authorization['authorization']} "
                    f"{installation} {args.subject}"
                )
                _challenge(
                    "Core proves the baseline transaction did not commit. Revoke the unused "
                    "authorization; do not retry the critical effect:\n" + revoke_confirmation,
                    revoke_confirmation,
                )
                revoke_token = _personal_owner_proof(
                    "Fresh DevLog browser ID token for unused baseline authorization revocation: ")
                revoked = _personal_baseline_core(root, fd, [
                    "revoke", installation, operation, authorization["authorization"], args.subject,
                ], (revoke_confirmation + "\n" + revoke_token + "\n").encode("ascii"))
                _personal_owner_evidence(root, "BASELINE_AUTHORIZATION_REVOKED", operation, {
                    "authorizationId": authorization["authorization"], "finalPlanSha256": plan,
                    "reconciliation": "Core confirmed no baseline receipt; unused authority revoked",
                })
                raise CutoverBlocked(
                    "Core confirmed no baseline receipt and revoked the unused authority; review and restart")
            _personal_owner_evidence(root, "BASELINE_UNKNOWN", operation, {
                "authorizationId": authorization["authorization"], "finalPlanSha256": plan,
                "reconciliation": result.decode("utf-8", "replace").strip(),
            })
            raise CutoverBlocked("Core outcome is uncertain; preserve evidence and reconcile without retry")
        _personal_owner_evidence(root, "BASELINE_ESTABLISHED", operation, {
            "authorizationId": authorization["authorization"], "finalPlanSha256": plan,
            "backupSetId": manifest["backupSetId"], "coreResult": result.decode("utf-8").strip(),
        })
        sys.stdout.buffer.write(result)
        return 0
    finally:
        os.close(fd)


def _personal_owner_protection_mac(root: Path, installation: str, project: str,
                                   beneficiary: str, approver: str, backup_set: str,
                                   backup_sha256: str, release_sha256: str,
                                   plan_digest: str | None) -> str:
    secret_path = root / "secrets" / "devlog-service-auth"
    if secret_path.is_symlink() or not secret_path.is_file():
        raise CutoverBlocked("the installation protection-verification key is unavailable")
    info = secret_path.stat()
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1:
        raise CutoverBlocked("the installation protection-verification key has unsafe ownership or mode")
    secret = secret_path.read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{64}", secret):
        raise CutoverBlocked("the installation protection-verification key is malformed")
    subkey = hmac.new(secret.encode("ascii"),
                      b"devlog-personal-owner-protection-key-v1", hashlib.sha256).digest()
    canonical = (
        "devlog-personal-owner-protection-v1\n" + installation + "\n" + ISSUER + "\n"
        + project + "\n" + beneficiary + "\n" + approver + "\n" + backup_set + "\n"
        + backup_sha256 + "\n" + release_sha256 + "\n"
        + (plan_digest if plan_digest else "-") + "\n"
    ).encode("utf-8")
    return hmac.new(subkey, canonical, hashlib.sha256).hexdigest()


def _personal_owner_verified_backup(root: Path, backup: Path, identity_path: Path,
                                    installation: str) -> tuple[dict, str]:
    recovery = sibling("recovery")
    manifest = recovery.verify_file(backup, identity_path)
    recovery.assert_restore_inventory(manifest)
    if manifest.get("installationId") != installation:
        raise CutoverBlocked("verified backup belongs to a different installation")
    try:
        uuid.UUID(manifest["backupSetId"])
    except (KeyError, ValueError, TypeError) as error:
        raise CutoverBlocked("verified backup has no valid backup-set identity") from error
    digest = backup_digest(backup)
    if not _is_sha256(digest):
        raise CutoverBlocked("verified backup digest is invalid")
    return manifest, digest


def _personal_owner_proof(prompt: str) -> str:
    try:
        token = getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt) as error:
        raise CutoverBlocked("human identity proof was not supplied") from error
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", token):
        raise CutoverBlocked("human identity proof was malformed")
    return token


def _personal_owner_human(root: Path, subject: str) -> None:
    if not _is_uuid(subject):
        raise CutoverBlocked("a confirmed human subject UUID is required")
    identity = sibling("installation_identity")
    maintenance = sibling("maintenance")
    containers = identity.verify_container_identity(
        maintenance.installation_identity(root), ISSUER, compose_project=maintenance.runtime_project(root))
    agent = sibling("recovery").env_values(root / ".env").get("KEYCLOAK_MCP_AGENT_PRINCIPAL_ID", "")
    if not _is_uuid(agent) or agent.lower() == subject.lower():
        raise CutoverBlocked("the configured agent identity is missing or cannot be a human beneficiary")
    result = docker(
        "exec", "-e", "PGOPTIONS=-c default_transaction_read_only=on -c statement_timeout=5000",
        containers["postgres"], "psql", "-XAt", "-U", "keycloak", "-d", "keycloak", "-c",
        f"""SELECT count(*) FROM user_entity u JOIN realm r ON r.id=u.realm_id
             WHERE r.name='devlog' AND u.id='{subject}' AND u.enabled AND u.email_verified
               AND u.service_account_client_link IS NULL""",
    )
    if result.strip() != b"1":
        raise CutoverBlocked("the beneficiary must be an enabled, verified direct human account")


def _personal_operator_enrollments(root: Path, installation: str, subject: str) -> dict[str, str]:
    """Read the recorded state of every enrollment of one human, by enrollment operation.

    Core replays a known operation without telling whether it is still in effect, so its reply alone cannot
    prove that an operator is active or revoked.
    """
    if not re.fullmatch(r"devlog-[0-9a-f]{16}", installation) or not _is_uuid(subject):
        raise CutoverBlocked("the operator enrollment identity is malformed")
    containers = sibling("installation_identity").verify_container_identity(
        installation, ISSUER, compose_project=sibling("maintenance").runtime_project(root))
    output = docker(
        "exec", "-e", "PGOPTIONS=-c default_transaction_read_only=on -c statement_timeout=5000",
        containers["postgres"], "psql", "-XAt", "-v", "ON_ERROR_STOP=1", "-U", "devlog_bootstrap",
        "-d", "devlog_ai", "-c",
        f"""SELECT operation_id || ' ' || state FROM personal_installation_operator_enrollments
             WHERE installation_id='{installation}' AND issuer='{ISSUER}' AND operator_subject='{subject}'""",
    )
    states = {}
    for line in output.decode("ascii", "replace").splitlines():
        operation, _, state = line.partition(" ")
        if not _is_uuid(operation) or state not in {"ACTIVE", "REVOKED"}:
            raise CutoverBlocked("the recorded operator enrollment state is malformed")
        states[operation] = state
    return states


def _personal_owner_operation(args, on_source: bool) -> str:
    """The identifier that Core records for this operation.

    On the retained source, --operation-id names the reconciled pre-fence operation that proves the source.
    Core accepts an identifier once, so each enrollment, grant and revocation there needs its own.
    """
    requested = args.recovery_operation_id
    if not on_source:
        if requested is not None:
            raise CutoverBlocked("--recovery-operation-id applies only to the retained source")
        return str(uuid.UUID(args.operation_id))
    changes = args.mode in {"enroll", "apply", "revoke-operator"}
    if (requested is None and changes) or (requested is not None and not _is_uuid(requested)):
        raise CutoverBlocked("a new UUID is required as --recovery-operation-id; keep it to reconcile the outcome")
    operation = str(uuid.UUID(requested or args.operation_id))
    if changes and operation == str(uuid.UUID(args.operation_id)):
        raise CutoverBlocked("--recovery-operation-id must differ from the retained pre-fence operation")
    return operation


def _personal_owner_evidence(root: Path, action: str, operation_id: str, details: dict) -> None:
    installation = sibling("maintenance").installation_identity(root)
    identity = sibling("installation_identity")
    evidence = {
        "installationId": installation,
        "issuer": ISSUER,
        "recordedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "action": f"PERSONAL_OWNER_{action}_{operation_id}_{uuid.uuid4().hex}",
        **details,
    }
    identity.write_evidence(root, evidence)


def _personal_owner_released_source(root: Path) -> tuple[dict, str]:
    """Bind a released installation to its active application.

    The runtime binding names the release of the cutover and never changes. After an update, only the completed
    deployment record proves the active release; the binding does so while no update has been recorded.
    """
    maintenance = sibling("maintenance")
    binding = maintenance.released_runtime(root, verify_volumes=True)
    if binding is None:
        raise CutoverBlocked("personal bootstrap enrollment requires a verified released runtime")
    release = (root / ".active-release").read_text(encoding="ascii").strip()
    record = maintenance.read_record(root)
    if record is None:
        expected = binding.get("releaseManifestSha256")
    elif record["outcome"] == "SUCCEEDED":
        expected = record["target"]["manifestSha256"]
    else:
        raise CutoverBlocked("the latest application update is not a verified success")
    if not _is_sha256(release) or release != expected:
        raise CutoverBlocked("released application selection differs from its verified deployment")
    return binding, release


def _challenge(prompt: str, expected: str) -> None:
    try:
        print(prompt, flush=True)
        answer = input("Type the exact confirmation: ")
    except (EOFError, KeyboardInterrupt) as error:
        raise CutoverBlocked("human confirmation was not supplied") from error
    if not secrets.compare_digest(answer, expected):
        raise CutoverBlocked("the exact operation confirmation did not match")


def _core_plan_digest(output: bytes) -> str:
    for line in output.decode("utf-8", "strict").splitlines():
        if line.startswith("Plan digest: "):
            digest = line.removeprefix("Plan digest: ").strip()
            if _is_sha256(digest):
                return digest
    raise CutoverBlocked("Core did not return a valid exact-plan digest")


def _core_authorization(output: bytes) -> dict:
    fields = {}
    for line in output.decode("utf-8", "strict").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            if key in {"authorization", "operation", "expires", "digest", "capability"}:
                fields[key] = value
    if (set(fields) != {"authorization", "operation", "expires", "digest", "capability"}
            or not _is_uuid(fields["authorization"]) or not _is_uuid(fields["operation"])
            or not _is_sha256(fields["digest"])
            or not re.fullmatch(r"[A-Za-z0-9_-]{43}", fields["capability"])):
        raise CutoverBlocked("Core did not return a complete bounded authorization")
    return fields


def recover_personal_owner(args):
    """Protected, selected-Operations enrollment and one-project additive owner recovery."""
    maintenance = sibling("maintenance")
    root = maintenance.canonical_root(args.root)
    expected_mode = "additive-" + args.mode
    if maintenance.owner_manager_mode(root, os.getpid()) != expected_mode:
        raise CutoverBlocked("use the absolute selected Operations manager under python3 -I -B")
    if any(os.environ.get(key) for key in (
            "DEVLOG_COMPOSE_PROJECT", "DEVLOG_RECOVERY_SAFE_MODE", "DEVLOG_COMPOSE_RELEASE_DIGEST",
            "DEVLOG_MAINTENANCE_FD")):
        raise CutoverBlocked("personal ownership recovery refuses inherited runtime overrides")
    fd = maintenance.acquire(root)
    try:
        maintenance.assert_available(root, fd)
        verify_installed_guard(root)
        record = read_journal(root)
        released_enrollment = (
            args.mode == "enroll" and args.enrollment_mode == "FRESH_BOOTSTRAP"
            and (record is None or record.get("outcome") == "SUCCEEDED")
        )
        released_revocation = (
            args.mode in {"revoke-operator", "revoke-authorization"}
            and (record is None or record.get("outcome") == "SUCCEEDED")
        )
        if released_enrollment or released_revocation:
            released_source = _personal_owner_released_source(root)
            source_configuration = None
        else:
            if not record or record["operationId"] != args.operation_id:
                raise CutoverBlocked("the exact retained pre-fence operation is required")
            source_configuration = owner_source(root, record, additive_fd=fd)
            released_source = None
        env = dict(os.environ, DEVLOG_MAINTENANCE_FD=str(fd))
        installation = (maintenance.installation_identity(root) if released_source is not None
                        else record["binding"]["installationId"])
        operation = _personal_owner_operation(args, released_source is None)
        source = {} if released_source is not None else {"sourceOperationId": record["operationId"]}

        if args.mode == "reconcile":
            result = _personal_owner_core(root, fd, ["reconcile", installation, operation])
            sys.stdout.buffer.write(result)
            return 0

        if args.mode == "revoke-operator":
            if not _is_uuid(args.operator):
                raise CutoverBlocked("operator revocation requires the exact enrolled human subject")
            _personal_owner_human(root, args.operator)
            confirmation = f"REVOKE PERSONAL OPERATOR {installation} {args.operator}"
            _challenge("Confirm the exact personal operator revocation:\n" + confirmation, confirmation)
            proof_one = _personal_owner_proof("Fresh DevLog ID token for operator revocation proof 1: ")
            proof_two = _personal_owner_proof(
                "Sign in again; fresh ID token for distinct operator revocation proof 2: ")
            result = _personal_owner_core(root, fd, [
                "revoke-operator", installation, args.operator, operation,
            ], (confirmation + "\n" + proof_one + "\n" + proof_two + "\n").encode("ascii"))
            if "ACTIVE" in _personal_operator_enrollments(root, installation, args.operator).values():
                raise CutoverBlocked("the operator is still active; this operation identifier was already used")
            _personal_owner_evidence(root, "OPERATOR_REVOKED", operation, {
                **source, "subject": args.operator, "coreResult": result.decode("utf-8").strip(),
            })
            sys.stdout.buffer.write(result)
            return 0

        if args.mode == "revoke-authorization":
            if not _is_uuid(args.operator) or not _is_uuid(args.authorization_id):
                raise CutoverBlocked("authorization revocation requires exact authorization and operator UUIDs")
            _personal_owner_human(root, args.operator)
            confirmation = (
                f"REVOKE PERSONAL OWNER AUTHORIZATION {args.authorization_id} {args.operator}"
            )
            _challenge("Confirm the exact one-time authority revocation:\n" + confirmation, confirmation)
            proof = _personal_owner_proof("Fresh DevLog ID token for enrolled operator revocation: ")
            result = _personal_owner_core(root, fd, [
                "revoke-authorization", installation, args.authorization_id, args.operator,
            ], (confirmation + "\n" + proof + "\n").encode("ascii"))
            _personal_owner_evidence(root, "AUTHORIZATION_REVOKED", operation, {
                **source, "authorizationId": args.authorization_id, "subject": args.operator,
                "coreResult": result.decode("utf-8").strip(),
            })
            sys.stdout.buffer.write(result)
            return 0

        if args.mode == "enroll":
            if not _is_uuid(args.subject) or args.enrollment_mode not in {
                    "LEGACY_EXCEPTIONAL", "FRESH_BOOTSTRAP"}:
                raise CutoverBlocked("enrollment requires one exact human and an allowed personal mode")
            _personal_owner_human(root, args.subject)
            backup = args.backup_output.absolute()
            identity_path = args.recovery_identity.absolute()
            if (backup.is_symlink() or identity_path.is_symlink() or os.path.lexists(backup)
                    or backup.resolve() != backup or identity_path.resolve() != identity_path):
                raise CutoverBlocked("enrollment requires new canonical protection paths")
            if _personal_operator_enrollments(root, installation, args.subject).get(operation) == "REVOKED":
                raise CutoverBlocked("this enrollment was revoked; use a new operation identifier")
            challenge = f"PROTECT-PERSONAL-OPERATOR {installation} {operation} {args.subject}"
            _challenge("A fresh encrypted cold backup is required before operator enrollment.\n" + challenge,
                       challenge)
            started = time.time()
            subprocess.run([str(root / "backup.sh"), str(backup), str(identity_path)], cwd=root, env=env,
                           pass_fds=(fd,), stdin=subprocess.DEVNULL, check=True)
            recovery = sibling("recovery")
            manifest = recovery.verify_file(backup, identity_path)
            recovery.assert_restore_inventory(manifest)
            if manifest.get("installationId") != installation or backup_digest(backup) == "":
                raise CutoverBlocked("enrollment backup failed independent installation verification")
            historical = sibling("historical_migration")
            project = maintenance.runtime_project(root)
            deadline = time.monotonic() + 300
            while time.monotonic() < deadline:
                rows = historical._target_service_rows(project)
                if len(rows) == 5 and all(r["State"].get("Health", {}).get("Status") == "healthy" for r in rows):
                    break
                time.sleep(2)
            if len(rows) != 5 or any(
                    r["State"].get("Status") != "running"
                    or r["State"].get("Health", {}).get("Status") != "healthy" for r in rows):
                raise CutoverBlocked("all five released services must resume healthy after enrollment protection")
            if released_source is not None:
                if _personal_owner_released_source(root) != released_source:
                    raise CutoverBlocked("released source identity changed during operator enrollment protection")
            elif owner_source(root, record, restarted_after=started, additive_fd=fd) != source_configuration:
                raise CutoverBlocked("source identity changed during operator enrollment protection")
            approval = f"ENROLL PERSONAL OPERATOR {installation} {args.subject}"
            _challenge("Confirm the exact personal operator enrollment:\n" + approval, approval)
            token_one = _personal_owner_proof("Fresh DevLog ID token for operator proof 1: ")
            token_two = _personal_owner_proof("Sign in again; fresh ID token for distinct operator proof 2: ")
            payload = (approval + "\n" + token_one + "\n" + token_two + "\n").encode("ascii")
            output = _personal_owner_core(root, fd, [
                "enroll", installation, args.subject, args.enrollment_mode, operation,
            ], payload)
            if _personal_operator_enrollments(root, installation, args.subject).get(operation) != "ACTIVE":
                raise CutoverBlocked("the operator enrollment is not active; preserve evidence and reconcile")
            _personal_owner_evidence(root, "ENROLLED", operation, {
                **source, "subject": args.subject, "enrollmentMode": args.enrollment_mode,
                "backupSetId": manifest.get("backupSetId", ""), "coreResult": output.decode("utf-8").strip(),
            })
            sys.stdout.buffer.write(output)
            return 0

        if args.mode == "plan":
            if not (_is_uuid(args.project) and _is_uuid(args.subject)
                    and _is_uuid(args.operator) and args.backup_output and args.recovery_identity):
                raise CutoverBlocked("planning requires exact project, human, operator, and verified backup paths")
            _personal_owner_human(root, args.subject)
            protection_backup = args.backup_output.absolute()
            protection_identity = args.recovery_identity.absolute()
            if (protection_backup.is_symlink() or protection_identity.is_symlink()
                    or protection_backup.resolve() != protection_backup
                    or protection_identity.resolve() != protection_identity):
                raise CutoverBlocked("plan protection paths must be canonical and non-symlink")
            manifest, backup_sha256 = _personal_owner_verified_backup(
                root, protection_backup, protection_identity, installation)
            release_digest = (root / ".active-release").read_text(encoding="ascii").strip()
            if not _is_sha256(release_digest):
                raise CutoverBlocked("active source release identity is unavailable")
            plan_mac = _personal_owner_protection_mac(
                root, installation, args.project, args.subject, args.operator,
                manifest["backupSetId"], backup_sha256, release_digest, None)
            beneficiary_token = _personal_owner_proof("Fresh DevLog ID token for beneficiary: ")
            operator_token = _personal_owner_proof("Fresh DevLog ID token for enrolled operator: ")
            output = _personal_owner_core(root, fd, [
                "plan", installation, args.project, args.subject, args.operator, manifest["backupSetId"],
                backup_sha256, release_digest,
            ], _personal_owner_stdin([beneficiary_token, operator_token, plan_mac],
                                     _personal_owner_selected_manager_tip(root, installation, fd)))
            sys.stdout.buffer.write(output)
            return 0

        if args.mode != "apply":
            raise CutoverBlocked("unsupported personal ownership operation")
        if not (_is_uuid(args.project) and _is_uuid(args.subject) and _is_uuid(args.operator)
                and args.backup_output and args.recovery_identity):
            raise CutoverBlocked("apply requires exact project, human, operator, and fresh protection paths")
        _personal_owner_human(root, args.subject)
        backup = args.backup_output.absolute()
        identity_path = args.recovery_identity.absolute()
        if (backup.is_symlink() or identity_path.is_symlink() or os.path.lexists(backup)
                or backup.resolve() != backup or identity_path.resolve() != identity_path):
            raise CutoverBlocked("apply requires new canonical backup and private identity paths")

        # Core accepts one authorization for each operation. Refuse a used identifier before stopping the services.
        known = re.findall(rb"^Recovery state: ([A-Z_]+)$",
                           _personal_owner_core(root, fd, ["reconcile", installation, operation]), re.MULTILINE)
        if known != [b"NOT_FOUND"]:
            state = known[0].decode("ascii") if len(known) == 1 else "UNKNOWN"
            raise CutoverBlocked(f"this recovery operation is already {state}; reconcile it, "
                                 "or use a new --recovery-operation-id for another attempt")

        # A first protected capture supplies the immutable protection reference that is bound into
        # the Core plan. The mutation has not yet been authorized at this point.
        protection_challenge = f"PROTECT-ADDITIVE-OWNER {installation} {operation} {args.project}"
        _challenge("Review the project and source; then authorize a fresh encrypted cold backup.\n"
                   + protection_challenge, protection_challenge)
        started = time.time()
        subprocess.run([str(root / "backup.sh"), str(backup), str(identity_path)], cwd=root, env=env,
                       pass_fds=(fd,), stdin=subprocess.DEVNULL, check=True)
        checksum = backup_digest(backup)
        manifest, verified_digest = _personal_owner_verified_backup(root, backup, identity_path, installation)
        if verified_digest != checksum or backup_digest(backup) != checksum:
            raise CutoverBlocked("additive recovery protection failed independent verification")
        try:
            protection_reference = str(uuid.UUID(manifest["backupSetId"]))
        except (KeyError, ValueError, TypeError) as error:
            raise CutoverBlocked("verified backup does not expose a UUID protection reference") from error
        historical = sibling("historical_migration")
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            rows = historical._target_service_rows(installation)
            if len(rows) == 5 and all(r["State"].get("Health", {}).get("Status") == "healthy" for r in rows):
                break
            time.sleep(2)
        if owner_source(root, record, restarted_after=started, additive_fd=fd) != source_configuration:
            raise CutoverBlocked("authoritative source changed during protection capture")
        release_digest = (root / ".active-release").read_text(encoding="ascii").strip()
        if not _is_sha256(release_digest):
            raise CutoverBlocked("active source release identity is unavailable")

        beneficiary_token = _personal_owner_proof("Fresh DevLog ID token for beneficiary plan: ")
        operator_token = _personal_owner_proof("Fresh DevLog ID token for enrolled operator plan: ")
        plan_mac = _personal_owner_protection_mac(
            root, installation, args.project, args.subject, args.operator,
            protection_reference, checksum, release_digest, None)
        core_plan_args = [
            "plan", installation, args.project, args.subject, args.operator, protection_reference,
            checksum, release_digest,
        ]
        plan = _personal_owner_core(root, fd, core_plan_args, _personal_owner_stdin(
            [beneficiary_token, operator_token, plan_mac],
            _personal_owner_selected_manager_tip(root, installation, fd)))
        digest = _core_plan_digest(plan)
        sys.stdout.buffer.write(plan)

        _personal_owner_evidence(root, "INTENT", operation, {
            **source, "projectId": args.project, "beneficiary": args.subject, "operator": args.operator,
            "planSha256": digest, "protectionReference": protection_reference,
            "backupSetId": manifest.get("backupSetId", ""),
        })
        exact_approval = (
            f"AUTHORIZE PERSONAL PROJECT OWNER {installation} {args.project} {args.subject} {digest}"
        )
        _challenge("Review the exact Core plan above and approve only this operation:\n" + exact_approval,
                   exact_approval)

        auth_beneficiary = _personal_owner_proof("Fresh DevLog ID token for beneficiary authorization: ")
        auth_operator = _personal_owner_proof("Fresh DevLog ID token for enrolled operator authorization: ")
        authorization_mac = _personal_owner_protection_mac(
            root, installation, args.project, args.subject, args.operator,
            protection_reference, checksum, release_digest, digest)
        if owner_source(root, record, additive_fd=fd) != source_configuration:
            raise CutoverBlocked("authoritative source changed before recovery authorization")
        auth_output = _personal_owner_core(root, fd, [
            "authorize", installation, args.project, args.subject, args.operator, protection_reference,
            checksum, release_digest, operation, digest,
        ], _personal_owner_stdin([exact_approval, auth_beneficiary, auth_operator, authorization_mac],
                                 _personal_owner_selected_manager_tip(root, installation, fd)))
        authorization = _core_authorization(auth_output)
        if authorization["operation"] != operation or authorization["digest"] != digest:
            raise CutoverBlocked("Core authorization does not match the durable manager intent")
        _personal_owner_evidence(root, "AUTHORIZED", operation, {
            **source, "projectId": args.project, "beneficiary": args.subject, "operator": args.operator,
            "authorizationId": authorization["authorization"], "planSha256": digest,
            "protectionReference": protection_reference, "expiresAt": authorization["expires"],
        })

        apply_beneficiary = _personal_owner_proof("Fresh DevLog ID token for beneficiary apply: ")
        apply_operator = _personal_owner_proof("Fresh DevLog ID token for enrolled operator apply: ")
        apply_mac = _personal_owner_protection_mac(
            root, installation, args.project, args.subject, args.operator,
            protection_reference, checksum, release_digest, digest)
        if owner_source(root, record, additive_fd=fd) != source_configuration:
            raise CutoverBlocked("authoritative source changed before recovery apply")
        try:
            result = _personal_owner_core(root, fd, [
                "apply", installation, authorization["authorization"], operation, args.project,
                args.subject, args.operator, protection_reference, checksum, release_digest, digest,
            ], _personal_owner_stdin([apply_beneficiary, apply_operator, authorization["capability"], apply_mac],
                                     _personal_owner_selected_manager_tip(root, installation, fd)))
        except CutoverBlocked:
            # The Core receipt is authoritative after a lost response. Never repeat the mutation
            # until this exact operation has been reconciled.
            result = _personal_owner_core(root, fd, ["reconcile", installation, operation])
            if b"Recovery state: APPLIED" in result:
                pass
            elif b"Recovery state: ISSUED" in result:
                # Atomic Core state proves apply did not commit. Revoke the now-unusable
                # capability under a separate exact human confirmation; do not retry the grant.
                revoke_confirmation = (
                    f"REVOKE PERSONAL OWNER AUTHORIZATION {authorization['authorization']} {args.operator}"
                )
                _challenge("Core reconciliation proves no grant receipt. Revoke the unused authority:\n"
                           + revoke_confirmation, revoke_confirmation)
                revoke_token = _personal_owner_proof("Fresh DevLog ID token for enrolled operator revocation: ")
                _personal_owner_core(root, fd, [
                    "revoke-authorization", installation, authorization["authorization"], args.operator,
                ], (revoke_confirmation + "\n" + revoke_token + "\n").encode("ascii"))
                _personal_owner_evidence(root, "REVOKED", operation, {
                    **source, "authorizationId": authorization["authorization"], "planSha256": digest,
                    "reconciliation": "ISSUED; grant transaction did not commit",
                })
                raise CutoverBlocked("unused authority was revoked after reconciliation; review and restart approval")
            else:
                _personal_owner_evidence(root, "UNKNOWN", operation, {
                    **source, "authorizationId": authorization["authorization"], "planSha256": digest,
                    "reconciliation": result.decode("utf-8", "replace").strip(),
                })
                raise CutoverBlocked("Core outcome is not proven; preserve evidence and reconcile")
        _personal_owner_evidence(root, "APPLIED", operation, {
            **source, "authorizationId": authorization["authorization"], "projectId": args.project,
            "beneficiary": args.subject, "planSha256": digest,
            "protectionReference": protection_reference, "coreResult": result.decode("utf-8").strip(),
        })
        sys.stdout.buffer.write(result)
        return 0
    finally:
        os.close(fd)


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    owner = commands.add_parser("owner-recovery", help="protected V107 recovery on a reconciled pre-fence source")
    owner.add_argument("mode", choices=("plan", "apply"))
    owner.add_argument("--root", required=True)
    owner.add_argument("--operation-id", required=True)
    owner.add_argument("--subject", required=True)
    owner.add_argument("--membership", required=True)
    owner.add_argument("--plan-digest")
    owner.add_argument("--backup-output", type=Path)
    owner.add_argument("--recovery-identity", type=Path)
    additive_owner = commands.add_parser(
        "additive-owner-recovery",
        help="protected personal-operator enrollment and additive owner grant",
    )
    additive_owner.add_argument(
        "mode", choices=("enroll", "plan", "apply", "reconcile", "revoke-operator", "revoke-authorization"),
    )
    additive_owner.add_argument("--root", required=True, type=Path)
    additive_owner.add_argument("--operation-id", required=True)
    additive_owner.add_argument(
        "--recovery-operation-id",
        help="retained source only: new UUID for this enrollment, grant or revocation; keep it to reconcile",
    )
    additive_owner.add_argument("--subject")
    additive_owner.add_argument("--operator")
    additive_owner.add_argument("--project")
    additive_owner.add_argument("--authorization-id")
    additive_owner.add_argument("--enrollment-mode", choices=("LEGACY_EXCEPTIONAL", "FRESH_BOOTSTRAP"))
    additive_owner.add_argument("--backup-output", type=Path)
    additive_owner.add_argument("--recovery-identity", type=Path)
    prospective_baseline = commands.add_parser(
        "prospective-baseline",
        help="establish or reconcile the one-time personal installation trust baseline",
    )
    prospective_baseline.add_argument(
        "mode", choices=("assess", "establish", "reconcile", "revoke"),
    )
    prospective_baseline.add_argument("--root", required=True, type=Path)
    prospective_baseline.add_argument("--operation-id", required=True)
    prospective_baseline.add_argument("--subject")
    prospective_baseline.add_argument("--authorization-id")
    prospective_baseline.add_argument("--backup-output", type=Path)
    prospective_baseline.add_argument("--recovery-identity", type=Path)
    reconcile_parser = commands.add_parser("reconcile", help="read-only status of the cutover journal")
    reconcile_parser.add_argument("root")
    inputs = argparse.ArgumentParser(add_help=False)
    inputs.add_argument("--root", required=True, help="already migrated standalone source root")
    inputs.add_argument("--backup-output", required=True, type=Path)
    inputs.add_argument("--recovery-identity", required=True, type=Path)
    inputs.add_argument("--target-destination", required=True, type=Path)
    commands.add_parser("preflight", parents=[inputs], help="read-only preparation prerequisites")
    run_parser = commands.add_parser("run", parents=[inputs],
                                     help="prepare and validate a fresh cluster; do not activate it")
    run_parser.add_argument("--operation-id", required=True, help="UUID for preparation and separate release")
    run_parser.add_argument("--confirm-production-run", action="store_true",
                            help="required acknowledgement; additional identity-bound prompts are mandatory")
    recovery_inputs = argparse.ArgumentParser(add_help=False)
    recovery_inputs.add_argument("--root", required=True, type=Path)
    recovery_inputs.add_argument("--backup-output", required=True, type=Path)
    recovery_inputs.add_argument("--target-destination", required=True, type=Path)
    recovery_inputs.add_argument("--operation-id", required=True)
    recovery_inputs.add_argument("--expected-release-manifest", required=True)
    commands.add_parser("diagnose-source-recovery", parents=[recovery_inputs],
                        help="read-only recovery compatibility with a local candidate or selected official Operations")
    commands.add_parser("diagnose-pre-fence", parents=[recovery_inputs],
                        help="read-only proof that a terminal preparation failure never fenced the source")
    reconcile_parser = commands.add_parser("reconcile-pre-fence", parents=[recovery_inputs],
                                          help="record verified pre-fence reconciliation without touching services")
    reconcile_parser.add_argument("--confirm-pre-fence-reconciliation", action="store_true")
    recovery_parser = commands.add_parser(
        "recover-source", parents=[recovery_inputs],
        help="explicitly return to the original source after any stop before the write boundary",
    )
    recovery_parser.add_argument("--source-volume-identities", required=True,
                                 help="JSON object of all four previously observed source volume digests")
    recovery_parser.add_argument("--confirm-source-recovery", action="store_true",
                                 help="required acknowledgement; exact identity-bound prompt is also mandatory")
    args = parser.parse_args(argv)
    if args.command == "owner-recovery":
        return recover_owner(args)
    if args.command == "additive-owner-recovery":
        if not _is_uuid(args.operation_id):
            raise CutoverBlocked("personal ownership operation ID is malformed")
        return recover_personal_owner(args)
    if args.command == "prospective-baseline":
        return establish_prospective_baseline(args)
    if args.command == "reconcile":
        print(json.dumps(reconcile(Path(args.root).resolve(strict=True)), sort_keys=True))
        return 0
    if args.command in {"recover-source", "diagnose-source-recovery", "diagnose-pre-fence", "reconcile-pre-fence"}:
        if not _is_uuid(args.operation_id):
            raise CutoverBlocked("source recovery operation identity is malformed")
        root = args.root.resolve(strict=True)
        if root != args.root.absolute():
            raise CutoverBlocked("source recovery root must be canonical")
        backup = args.backup_output.resolve(strict=False)
        destination = args.target_destination.resolve(strict=False)
        if any(path.is_symlink() for path in (args.root, args.backup_output, args.target_destination)):
            raise CutoverBlocked("source recovery paths must not be symlinks")
        if (root == destination or root in destination.parents or destination in root.parents
                or root in backup.parents or destination in backup.parents
                or backup == destination or backup in destination.parents or destination in backup.parents):
            raise CutoverBlocked("source recovery paths must be separate and non-nested")
        if not _is_sha256(args.expected_release_manifest):
            raise CutoverBlocked("source release identity is invalid")
        if args.command in {"diagnose-pre-fence", "reconcile-pre-fence"}:
            diagnose = args.command == "diagnose-pre-fence"
            if not diagnose and not args.confirm_pre_fence_reconciliation:
                raise CutoverBlocked("pre-fence reconciliation requires explicit confirmation")
            print(json.dumps(reconcile_pre_fence(root, backup, destination, args.operation_id,
                                                args.expected_release_manifest, diagnose=diagnose), sort_keys=True))
            return 0
        if args.command == "diagnose-source-recovery":
            result = diagnose_source_recovery(root, backup, destination, args.operation_id, args.expected_release_manifest)
            print(json.dumps(result, sort_keys=True))
            return 0
        if not args.confirm_source_recovery:
            raise CutoverBlocked("--confirm-source-recovery is required; no production action was started")
        if not sys.stdin.isatty():
            raise CutoverBlocked("source recovery requires an interactive operator terminal")
        operations = sibling("operations")
        deploy = sibling("deploy")
        selected = require_recovery_release(root, args.expected_release_manifest)
        _, manifest = operations.verify_directory(
            Path(__file__).resolve().parent, selected["operationsManifestSha256"],
        )
        if manifest["source"]["repository"] == operations.LOCAL_CANDIDATE_REPOSITORY:
            operations.local_candidate_installation(root)
            if any(path.parent != root.parent for path in (backup, destination)):
                raise CutoverBlocked("local recovery paths must belong to the rehearsal workspace")
        elif (os.path.lexists(root / operations.LOCAL_CANDIDATE_MARKER)
              or manifest["source"]["repository"] != deploy.REPOSITORY
              or manifest["source"]["workflow"]["path"] != deploy.OPERATIONS_WORKFLOW):
            raise CutoverBlocked("source recovery requires selected official Operations")
        try:
            volumes = json.loads(args.source_volume_identities)
        except ValueError as error:
            raise CutoverBlocked("source volume identity input is malformed") from error
        historical = sibling("historical_migration")
        if (type(volumes) is not dict or set(volumes) != set(historical.TARGET_PERSISTENT_VOLUMES)
                or any(not _is_sha256(value) for value in volumes.values())):
            raise CutoverBlocked("complete volume identity input is invalid")
        actions = SourceRecoveryActions(
            root, backup_output=backup, target_destination=destination,
            source_volume_identities=volumes,
            expected_release_manifest=args.expected_release_manifest,
        )
        result = run_source_recovery(root, actions, args.operation_id, None)
        print(json.dumps({
            "result": result["state"],
            "operationId": result["operationId"],
            "recoveryId": result["recoveryId"],
            "lastStage": result["events"][-1]["stage"],
        }, sort_keys=True))
        return 0
    if args.command == "run" and not args.confirm_production_run:
        raise CutoverBlocked("--confirm-production-run is required; no production action was started")
    if args.command == "run" and not sys.stdin.isatty():
        raise CutoverBlocked("production cutover requires an interactive operator terminal")
    if args.command == "run" and not _is_uuid(args.operation_id):
        raise CutoverBlocked("operation identity is malformed")
    root = Path(args.root).resolve(strict=True)
    destination = args.target_destination.resolve(strict=False)
    if destination == root or root in destination.parents or destination in root.parents:
        raise CutoverBlocked("source and target paths must be separate, non-nested installations")
    if any(path.is_symlink() for path in (Path(args.root), args.target_destination,
                                         args.backup_output, args.recovery_identity)):
        raise CutoverBlocked("cutover paths must not be symlinks")
    actions = OperatorActions(root, backup_output=args.backup_output.resolve(strict=False),
                              identity=args.recovery_identity.resolve(strict=True), target_destination=destination)
    if args.command == "preflight":
        print(json.dumps(actions.preflight(), sort_keys=True))
        return 0
    run(root, actions, operation_id=args.operation_id)
    print(json.dumps(reconcile(root), sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt) as error:
        detail = failure_diagnostic("PREFLIGHT_PASSED", error)["detail"]
        sys.exit(f"Fresh cutover blocked: {detail}")
