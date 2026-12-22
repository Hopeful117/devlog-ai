#!/usr/bin/env python3
"""Story 0297 operator-workflow boundaries: authorization, journal, data, cutover."""

import hashlib
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import unittest
import uuid
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import historical_migration as migration


INSTALLATION = "devlog-0123456789abcdef"
FINGERPRINT = "f" * 64


def make_target(test: unittest.TestCase) -> tuple[Path, str]:
    target = Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, target, True)
    target.chmod(0o700)
    (target / ".project").write_text(INSTALLATION + "\n")
    (target / ".env").write_text("")
    (target / "compose.sh").write_text("#!/bin/sh\n")
    (target / "compose.sh").chmod(0o700)
    shutil.copyfile(Path(migration.__file__).with_name("maintenance.py"),
                    target / "maintenance.py")
    manifest = {"infrastructure": {"images": {
        "postgres": {"image": "example/postgres@sha256:" + "4" * 64},
        "keycloak": {"image": "example/keycloak@sha256:" + "5" * 64},
    }}}
    encoded = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(encoded).hexdigest()
    release = target / "releases" / digest
    release.mkdir(parents=True)
    (release / "release-manifest.json").write_bytes(encoded)
    (release / "compose.yaml").write_text("services:\n  postgres:\n    restart: unless-stopped\n")
    (release / "compose-maintenance.yaml").write_text("services:\n  postgres:\n    restart: \"no\"\n")
    (release / "compose.yaml").chmod(0o600)
    (release / "compose-maintenance.yaml").chmod(0o600)
    (target / ".active-release").write_text(digest + "\n")
    secrets = target / "secrets"
    secrets.mkdir(mode=0o700)
    for name in ("postgres-bootstrap", "devlog-credential-encryption"):
        (secrets / name).write_text("b" * 64)
        (secrets / name).chmod(0o600)
    return target, digest


def write_preparation(target: Path, digest: str) -> None:
    record = {
        "recordVersion": 1, "installationId": INSTALLATION, "manifestSha256": digest,
        "state": "EMPTY_STORAGE_PREPARED",
        "network": {
            "name": f"{INSTALLATION}_default", "id": "n" * 64, "internal": True,
            "subnet": "10.253.240.0/28",
        },
        "volumes": {name: {"name": f"{INSTALLATION}_{name}", "state": "EMPTY_CREATED"}
                    for name in migration.TARGET_PERSISTENT_VOLUMES},
        "applicationServicesStarted": False, "flywayExecuted": False,
    }
    path = target / ".target-preparation.json"
    path.write_text(json.dumps(record))
    path.chmod(0o600)


def recovery_network_row(**overrides) -> dict:
    row = {
        "Id": "n" * 64, "Driver": "bridge", "Internal": True, "Containers": {},
        "IPAM": {"Config": [{"Subnet": "10.253.240.0/28"}]},
        "Labels": {"com.docker.compose.project": INSTALLATION,
                   "com.docker.compose.network": "default"},
    }
    row.update(overrides)
    return row


def storage_docker(nonempty: str | None = None, label_project: str = INSTALLATION,
                   network: dict | None = None):
    def run(command, **kwargs):
        if command[:3] == ["docker", "network", "inspect"]:
            return SimpleNamespace(returncode=0, stdout=json.dumps(
                recovery_network_row(**(network or {}))).encode())
        if command[:3] == ["docker", "volume", "inspect"]:
            logical = command[-1].split("_", 1)[1]
            return SimpleNamespace(returncode=0, stdout=json.dumps({
                "com.docker.compose.project": label_project,
                "com.docker.compose.volume": logical,
            }).encode())
        if command[:3] == ["docker", "run", "--pull=never"]:
            volume = next(part for part in command if part.startswith("type=volume"))
            full = nonempty is not None and f"_{nonempty}," in volume
            return SimpleNamespace(returncode=0, stdout=b"/v/PG_VERSION\n" if full else b"")
        return SimpleNamespace(returncode=1, stdout=b"")
    return run


def env_row(service: str, env: list[str]) -> dict:
    return {"Config": {"Labels": {"com.docker.compose.service": service}, "Env": env}}


class ConfigurationClassificationTest(unittest.TestCase):
    def inspected(self, **extra):
        base = {
            "backend": ["DB_USERNAME=devlog", "DB_PASSWORD=x", "PATH=/bin",
                        "KEYCLOAK_ISSUER_URI=http://devlog.localhost:18084/realms/devlog",
                        "DB_URL=jdbc:postgresql://postgres:5432/devlog_ai"],
            "ai-engine": ["DEVLOG_CREDENTIAL_ENCRYPTION_KEY=" + "A" * 43 + "=","CORE_BASE_URL=http://backend:8080"],
            "keycloak": ["KC_HOSTNAME=http://devlog.localhost:18084"],
            "postgres": ["POSTGRES_DB=devlog_ai", "POSTGRES_USER=devlog", "POSTGRES_PASSWORD=p"],
            "frontend": ["NGINX_VERSION=1"],
        }
        for service, values in extra.items():
            base[service.replace("_", "-")] = base[service.replace("_", "-")] + values
        return [env_row(service, values) for service, values in base.items()]

    images = {"backend": {"PATH=/bin"}, "ai-engine": set(), "keycloak": set(),
              "postgres": set(), "frontend": {"NGINX_VERSION=1"}}

    def test_known_settings_reconcile_without_values(self):
        report = migration.classify_historical_configuration(self.inspected(), self.images, {})
        self.assertEqual(report["result"], "CONFIGURATION_RECONCILED")
        self.assertEqual(report["classification"]["backend"]["PATH"], "IMAGE_DEFAULT")
        self.assertEqual(report["classification"]["backend"]["DB_PASSWORD"],
                         "MAPPED_SECRET_EXACT_BYTES")
        self.assertEqual(report["classification"]["keycloak"]["KC_HOSTNAME"],
                         "EQUALS_MAPPED_ISSUER_ORIGIN")
        self.assertNotIn("devlog.localhost", json.dumps(report))

    def test_unsupported_or_conflicting_settings_block_until_dispositioned(self):
        inspected = self.inspected(ai_engine=["LOG_LEVEL=debug"],
                                   backend=["KEYCLOAK_AUDIENCE=other"])
        report = migration.classify_historical_configuration(inspected, self.images, {})
        self.assertEqual(report["result"], "BLOCKED")
        self.assertEqual(report["blockingKeys"], [
            "ai-engine:LOG_LEVEL", "backend:KEYCLOAK_AUDIENCE",
        ])
        self.assertNotIn("debug", json.dumps(report))
        dispositions = {"ai-engine": {"LOG_LEVEL": migration.DISPOSITION_EXCLUDE}}
        report = migration.classify_historical_configuration(inspected, self.images, dispositions)
        self.assertEqual(report["blockingKeys"], ["backend:KEYCLOAK_AUDIENCE"])
        self.assertEqual(report["classification"]["ai-engine"]["LOG_LEVEL"],
                         "EXCLUDED_BY_HUMAN_DISPOSITION")

    def test_provider_retrieval_and_mcp_settings_map_without_dispositions(self):
        inspected = self.inspected(
            ai_engine=["LLM_PROVIDER=openai", "LLM_API_KEY=sk-provider-value",
                       "EMBEDDING_API_KEY=", "CHATGPT_OAUTH_ENABLED=true",
                       "CHATGPT_OAUTH_STORE_PATH=/data/ai-oauth.sqlite3"],
            backend=["RETRIEVAL_ADR_SEMANTIC_ENABLED=true",
                     "KEYCLOAK_MCP_AGENT_PROJECTS=devlog-ai,other",
                     "DEVICE_BASE_URL=http://host.docker.internal:7777"],
        )
        report = migration.classify_historical_configuration(inspected, self.images, {})
        self.assertEqual(report["result"], "CONFIGURATION_RECONCILED", report["blockingKeys"])
        rows = report["classification"]
        self.assertEqual(rows["ai-engine"]["LLM_PROVIDER"], "MAPPED_SETTING_EXACT_VALUE")
        self.assertEqual(rows["ai-engine"]["LLM_API_KEY"], "MAPPED_SECRET_EXACT_BYTES")
        self.assertEqual(rows["ai-engine"]["EMBEDDING_API_KEY"], "EQUALS_TARGET_CONTRACT")
        self.assertEqual(rows["ai-engine"]["CHATGPT_OAUTH_STORE_PATH"], "EQUALS_TARGET_CONTRACT")
        self.assertEqual(rows["backend"]["KEYCLOAK_MCP_AGENT_PROJECTS"],
                         "MAPPED_SETTING_EXACT_VALUE")
        encoded = json.dumps(report)
        for value in ("openai", "sk-provider-value", "host.docker.internal", "other"):
            self.assertNotIn(value, encoded)

    def test_unrepresentable_or_relocated_values_block(self):
        inspected = self.inspected(
            ai_engine=["LLM_MODEL=model with space", "GEMINI_API_KEY=has space",
                       "CHATGPT_OAUTH_STORE_PATH=data/ai-oauth.sqlite3"],
            backend=["DEVICE_BASE_URL=http://x/$HOME", "RETRIEVAL_EMBEDDING_MODEL="],
        )
        report = migration.classify_historical_configuration(inspected, self.images, {})
        self.assertEqual(report["blockingKeys"], [
            "ai-engine:CHATGPT_OAUTH_STORE_PATH", "ai-engine:GEMINI_API_KEY",
            "ai-engine:LLM_MODEL", "backend:DEVICE_BASE_URL",
            "backend:RETRIEVAL_EMBEDDING_MODEL",
        ])
        self.assertEqual(report["classification"]["backend"]["RETRIEVAL_EMBEDDING_MODEL"],
                         "NOT_REPRESENTABLE_IN_TARGET")
        # An empty value the target default would replace needs a human disposition.
        report = migration.classify_historical_configuration(
            inspected, self.images,
            {"backend": {"RETRIEVAL_EMBEDDING_MODEL": migration.DISPOSITION_EXCLUDE}},
        )
        self.assertEqual(report["classification"]["backend"]["RETRIEVAL_EMBEDDING_MODEL"],
                         "TARGET_VALUE_ACCEPTED_BY_HUMAN_DISPOSITION")
        self.assertNotIn("backend:RETRIEVAL_EMBEDDING_MODEL", report["blockingKeys"])

    def test_fixed_target_value_needs_disposition_but_critical_value_cannot_be_waived(self):
        inspected = self.inspected(backend=["SPRING_PROFILES_ACTIVE=prod",
                                            "KEYCLOAK_AUDIENCE=other"])
        dispositions = {"backend": {"SPRING_PROFILES_ACTIVE": migration.DISPOSITION_EXCLUDE,
                                    "KEYCLOAK_AUDIENCE": migration.DISPOSITION_EXCLUDE}}
        report = migration.classify_historical_configuration(inspected, self.images, dispositions)
        self.assertEqual(report["classification"]["backend"]["SPRING_PROFILES_ACTIVE"],
                         "TARGET_VALUE_ACCEPTED_BY_HUMAN_DISPOSITION")
        self.assertIn("backend:KEYCLOAK_AUDIENCE", report["blockingKeys"])
        self.assertIn("backend:KEYCLOAK_AUDIENCE", report["staleDispositions"])

    def test_stale_disposition_and_issuer_conflict_block(self):
        report = migration.classify_historical_configuration(
            self.inspected(), self.images,
            {"backend": {"NO_SUCH_KEY": migration.DISPOSITION_EXCLUDE}},
        )
        self.assertEqual(report["staleDispositions"], ["backend:NO_SUCH_KEY"])
        self.assertEqual(report["result"], "BLOCKED")
        inspected = self.inspected()
        inspected[2]["Config"]["Env"] = ["KC_HOSTNAME=http://elsewhere:1"]
        report = migration.classify_historical_configuration(inspected, self.images, {})
        self.assertIn("keycloak:KC_HOSTNAME", report["blockingKeys"])

    def test_disposition_file_is_source_bound_and_names_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "dispositions.json"
            path.write_text(json.dumps({
                "dispositionVersion": 1, "sourceFingerprint": FINGERPRINT,
                "dispositions": {"backend": {"LOG_LEVEL_APP": migration.DISPOSITION_EXCLUDE}},
            }))
            self.assertEqual(migration.load_configuration_dispositions(path, FINGERPRINT),
                             {"backend": {"LOG_LEVEL_APP": migration.DISPOSITION_EXCLUDE}})
            with self.assertRaisesRegex(migration.MigrationBlocked, "do not match"):
                migration.load_configuration_dispositions(path, "e" * 64)
            path.write_text(json.dumps({
                "dispositionVersion": 1, "sourceFingerprint": FINGERPRINT,
                "dispositions": {"backend": {"LOG_LEVEL_APP": "MAP_TO=debug"}},
            }))
            with self.assertRaisesRegex(migration.MigrationBlocked, "unsupported"):
                migration.load_configuration_dispositions(path, FINGERPRINT)


class PreparedStorageTest(unittest.TestCase):
    def test_prepared_empty_storage_is_accepted_and_nonempty_refused(self):
        target, digest = make_target(self)
        write_preparation(target, digest)
        with mock.patch.object(migration.subprocess, "run", side_effect=storage_docker()):
            result = migration.verify_prepared_target_storage(target, INSTALLATION, digest, "img")
        self.assertEqual(result["emptyVolumes"], sorted(migration.TARGET_PERSISTENT_VOLUMES))
        with mock.patch.object(migration.subprocess, "run",
                               side_effect=storage_docker(nonempty="postgres-data")):
            with self.assertRaisesRegex(migration.MigrationBlocked, "not empty"):
                migration.verify_prepared_target_storage(target, INSTALLATION, digest, "img")
        with mock.patch.object(migration.subprocess, "run",
                               side_effect=storage_docker(label_project="devlog-ai")):
            with self.assertRaisesRegex(migration.MigrationBlocked, "identity changed"):
                migration.verify_prepared_target_storage(target, INSTALLATION, digest, "img")

    def test_unprepared_or_mismatched_target_is_refused(self):
        target, digest = make_target(self)
        with self.assertRaisesRegex(migration.MigrationBlocked, "prepare-only"):
            migration.verify_prepared_target_storage(target, INSTALLATION, digest, "img")
        write_preparation(target, "0" * 64)
        with self.assertRaisesRegex(migration.MigrationBlocked, "does not prove"):
            migration.verify_prepared_target_storage(target, INSTALLATION, digest, "img")


class RecoveryTopologyTest(unittest.TestCase):
    """The recovery network is internal from preparation; startup verifies it in Docker."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_preparation_record_without_internal_network_is_refused(self):
        target, digest = make_target(self)
        write_preparation(target, digest)
        record = json.loads((target / ".target-preparation.json").read_text())
        del record["network"]["internal"]
        (target / ".target-preparation.json").write_text(json.dumps(record))
        with mock.patch.object(migration.subprocess, "run", side_effect=storage_docker()):
            with self.assertRaisesRegex(migration.MigrationBlocked, "recovery topology"):
                migration.verify_prepared_target_storage(target, INSTALLATION, digest, "img")

    def test_observed_non_internal_network_is_refused_before_any_startup(self):
        with mock.patch.object(migration.subprocess, "run",
                               side_effect=storage_docker(network={"Internal": False})):
            with self.assertRaisesRegex(migration.MigrationBlocked, "recovery topology"):
                migration.verify_recovery_network(INSTALLATION, "n" * 64)

    def test_network_identity_and_compose_labels_are_verified(self):
        for network in ({"Id": "m" * 64}, {"Driver": "overlay"},
                        {"Labels": {"com.docker.compose.project": "other"}},
                        {"Labels": {"com.docker.compose.project": INSTALLATION,
                                    "com.docker.compose.network": "other"}}):
            with self.subTest(network=network), mock.patch.object(
                    migration.subprocess, "run", side_effect=storage_docker(network=network)):
                with self.assertRaisesRegex(migration.MigrationBlocked, "recovery topology"):
                    migration.verify_recovery_network(INSTALLATION, "n" * 64)

    def test_internal_network_with_matching_identity_is_accepted(self):
        with mock.patch.object(migration.subprocess, "run", side_effect=storage_docker()):
            migration.verify_recovery_network(INSTALLATION, "n" * 64)
            migration.verify_recovery_network(INSTALLATION, "n" * 64, require_empty=True)

    def test_occupied_network_is_refused_only_when_empty_is_required(self):
        occupied = {"Containers": {"abc": {"Name": "postgres"}}}
        with mock.patch.object(migration.subprocess, "run",
                               side_effect=storage_docker(network=occupied)):
            migration.verify_recovery_network(INSTALLATION, "n" * 64)
            with self.assertRaisesRegex(migration.MigrationBlocked, "in use"):
                migration.verify_recovery_network(INSTALLATION, "n" * 64, require_empty=True)

    def test_network_inspection_failure_fails_closed(self):
        failing = SimpleNamespace(returncode=1, stdout=b"")
        with mock.patch.object(migration.subprocess, "run", return_value=failing):
            with self.assertRaisesRegex(migration.MigrationBlocked, "cannot be verified|recovery"):
                migration.verify_recovery_network(INSTALLATION, "n" * 64)

    def frontend_docker(self, row: dict):
        def run(command, **kwargs):
            if command[:3] == ["docker", "container", "ls"]:
                return SimpleNamespace(returncode=0, stdout=b"fid\n")
            if command[:3] == ["docker", "container", "inspect"]:
                return SimpleNamespace(returncode=0, stdout=json.dumps([row]).encode())
            return SimpleNamespace(returncode=1, stdout=b"")
        return run

    def test_isolated_frontend_publishes_no_host_ports(self):
        isolated = {
            "State": {"Running": True},
            "HostConfig": {"PortBindings": {}},
            "NetworkSettings": {"Ports": {"8080/tcp": None}},
        }
        with mock.patch.object(migration.subprocess, "run",
                               side_effect=self.frontend_docker(isolated)):
            self.assertEqual(migration.verify_recovery_frontend_isolation(INSTALLATION), [])

    def test_frontend_host_port_publication_is_refused(self):
        published = {
            "State": {"Running": True},
            "HostConfig": {"PortBindings": {"18084/tcp": [{"HostPort": "18084"}]}},
            "NetworkSettings": {"Ports": {"18084/tcp": [
                {"HostIp": "127.0.0.1", "HostPort": "18084"}]}},
        }
        with mock.patch.object(migration.subprocess, "run",
                               side_effect=self.frontend_docker(published)):
            with self.assertRaisesRegex(migration.MigrationBlocked, "publishes host ports"):
                migration.verify_recovery_frontend_isolation(INSTALLATION)

    def test_stopped_frontend_is_refused(self):
        stopped = {"State": {"Running": False}, "HostConfig": {"PortBindings": {}},
                   "NetworkSettings": {"Ports": {}}}
        with mock.patch.object(migration.subprocess, "run",
                               side_effect=self.frontend_docker(stopped)):
            with self.assertRaisesRegex(migration.MigrationBlocked, "publishes host ports"):
                migration.verify_recovery_frontend_isolation(INSTALLATION)

    def test_prepared_network_id_is_read_from_the_preparation_record(self):
        target, digest = make_target(self)
        write_preparation(target, digest)
        self.assertEqual(migration._prepared_network_id(target, INSTALLATION), "n" * 64)
        self.assertEqual(
            migration._prepared_network_subnet(target, INSTALLATION), "10.253.240.0/28",
        )
        record = json.loads((target / ".target-preparation.json").read_text())
        record["network"]["internal"] = False
        (target / ".target-preparation.json").write_text(json.dumps(record))
        with self.assertRaisesRegex(migration.MigrationBlocked, "recovery network"):
            migration._prepared_network_id(target, INSTALLATION)
        with self.assertRaisesRegex(migration.MigrationBlocked, "subnet"):
            migration._prepared_network_subnet(target, INSTALLATION)


class AuthorizationTest(unittest.TestCase):
    def preflight(self, digest, result="PREFLIGHT_READY"):
        statement = (f"{migration.AUTHORIZATION_PREFIX} source={FINGERPRINT} "
                     f"target={INSTALLATION} release={digest} preflight={'9' * 64}")
        return {
            "result": result, "sourceFingerprint": FINGERPRINT, "preflightSha256": "9" * 64,
            "authorizationStatement": statement if result == "PREFLIGHT_READY" else None,
            "configuration": {"blockingKeys": ["ai-engine:LLM_PROVIDER"]},
        }

    def test_declined_or_mismatched_authorization_changes_nothing(self):
        target, digest = make_target(self)
        with mock.patch.object(migration, "historical_preflight",
                               return_value=self.preflight(digest)):
            with self.assertRaisesRegex(migration.MigrationBlocked, "does not match"):
                migration.authorize_historical_operation(
                    Path("d"), target, digest, None, "yes please")
        self.assertIsNone(migration.read_operation_record(target))
        with mock.patch.object(migration, "historical_preflight",
                               return_value=self.preflight(digest, "PREFLIGHT_BLOCKED")):
            with self.assertRaisesRegex(migration.MigrationBlocked, "LLM_PROVIDER"):
                migration.authorize_historical_operation(Path("d"), target, digest, None, "")
        self.assertIsNone(migration.read_operation_record(target))

    def test_authorization_journal_and_backup_set_precede_any_mutation(self):
        target, digest = make_target(self)
        preflight = self.preflight(digest)
        with (mock.patch.object(migration, "historical_preflight", return_value=preflight),
              mock.patch.object(migration, "read_descriptor", return_value={"x": 1}),
              mock.patch.object(migration, "verified_tooling_identity",
                                return_value={"toolingSha256": "e" * 64}),
              mock.patch.object(migration.subprocess, "run") as run):
            result = migration.authorize_historical_operation(
                Path("d"), target, digest, None, preflight["authorizationStatement"])
        run.assert_not_called()
        record = migration.read_operation_record(target)
        self.assertEqual(record["lastProvenStage"], "AUTHORIZED")
        self.assertEqual(record["backupSetId"], result["backupSetId"])
        self.assertEqual(record["sourceFingerprint"], FINGERPRINT)
        self.assertEqual(migration.read_evidence(target, record["operationId"], "preflight.json"),
                         preflight)
        evidence = target / migration.EVIDENCE_DIRECTORY / record["operationId"]
        self.assertEqual(evidence.stat().st_mode & 0o777, 0o700)
        with (mock.patch.object(migration, "historical_preflight", return_value=preflight),
              mock.patch.object(migration, "read_descriptor", return_value={"x": 1}),
              mock.patch.object(migration, "verified_tooling_identity",
                                return_value={"toolingSha256": "e" * 64})):
            with self.assertRaisesRegex(migration.MigrationBlocked, "unresolved"):
                migration.authorize_historical_operation(
                    Path("d"), target, digest, None, preflight["authorizationStatement"])

    def test_pre_mutation_closure_only_before_target_write_and_archives_record(self):
        target, digest = make_target(self)
        write_preparation(target, digest)
        record = migration.new_operation_record(target, FINGERPRINT, str(uuid.uuid4()), digest)
        migration.advance_operation_record(target, record, "SOURCE_STOPPED")
        with (mock.patch.object(migration, "_target_installation",
                                return_value=(INSTALLATION, {"POSTGRES_IMAGE": "img"})),
              mock.patch.object(migration.subprocess, "run", side_effect=storage_docker())):
            with self.assertRaisesRegex(migration.MigrationBlocked, "explicitly confirmed"):
                migration.record_pre_mutation_failure(target, record["operationId"], "no")
            closed = migration.record_pre_mutation_failure(
                target, record["operationId"],
                f"ABANDON-PRE-MUTATION operation={record['operationId']}")
        self.assertEqual(closed["result"], "OPERATION_CLOSED_BEFORE_TARGET_WRITE")
        self.assertFalse(closed["historicalSourceRestartedByHelper"])
        replacement = migration.new_operation_record(target, FINGERPRINT, str(uuid.uuid4()), digest)
        self.assertNotEqual(replacement["operationId"], record["operationId"])
        self.assertTrue((target / f".historical-migration.{record['operationId']}.json").is_file())
        for stage in ("SOURCE_STOPPED", "BACKUP_VERIFIED", "RESTORE_POSSIBLE"):
            migration.advance_operation_record(target, replacement, stage)
        with self.assertRaisesRegex(migration.MigrationBlocked, "may have written"):
            migration.record_pre_mutation_failure(target, replacement["operationId"])


class SourceStopAndBackupTest(unittest.TestCase):
    def authorized(self):
        target, digest = make_target(self)
        record = migration.new_operation_record(target, FINGERPRINT, str(uuid.uuid4()), digest)
        descriptor = {"sourceFingerprint": FINGERPRINT, "components": {
            service: {"containerId": f"{index:02d}" * 32}
            for index, service in enumerate(migration.SOURCE_STOP_ORDER)
        }}
        migration.write_evidence(target, record["operationId"], "source-descriptor.json", descriptor)
        return target, digest, record, descriptor

    def test_stop_uses_authorized_container_ids_in_order_and_never_removes(self):
        target, _, record, descriptor = self.authorized()
        commands = []
        observed = {"sourceFingerprint": FINGERPRINT,
                    "components": {"keycloak": {"containerId": "kc"}}}
        with (mock.patch.object(migration, "validate_descriptor", side_effect=lambda d: d),
              mock.patch.object(migration, "collect_descriptor", return_value=observed),
              mock.patch.object(migration, "verify_stopped"),
              mock.patch.object(migration, "verify_no_external_mount_users"),
              mock.patch.object(migration, "running_container_inspect", return_value=[]),
              mock.patch.object(migration, "inspect_stopped_keycloak_data", return_value={}),
              mock.patch.object(migration.subprocess, "run",
                                side_effect=lambda c, **k: commands.append(c)
                                or SimpleNamespace(returncode=0))):
            result = migration.stop_historical_source(target, record["operationId"])
        self.assertEqual([c[-1] for c in commands], [
            descriptor["components"][s]["containerId"] for s in migration.SOURCE_STOP_ORDER])
        self.assertTrue(all(c[:2] == ["docker", "stop"] for c in commands))
        self.assertFalse(result["containersRemoved"])
        stopped = migration.read_operation_record(target)
        self.assertEqual(stopped["lastProvenStage"], "SOURCE_STOPPED")
        # Token-safety anchor: recorded only after the verified stop.
        self.assertIsInstance(stopped["sourceStoppedAt"], int)

    def test_changed_source_identity_blocks_before_any_stop(self):
        target, _, record, _ = self.authorized()
        with (mock.patch.object(migration, "validate_descriptor", side_effect=lambda d: d),
              mock.patch.object(migration, "collect_descriptor",
                                return_value={"sourceFingerprint": "e" * 64}),
              mock.patch.object(migration.subprocess, "run") as run):
            with self.assertRaisesRegex(migration.MigrationBlocked, "changed since authorization"):
                migration.stop_historical_source(target, record["operationId"])
        run.assert_not_called()
        self.assertEqual(migration.read_operation_record(target)["lastProvenStage"], "AUTHORIZED")

    def test_backup_uses_journal_backup_set_and_reverifies_before_advancing(self):
        target, _, record, _ = self.authorized()
        migration.advance_operation_record(target, record, "SOURCE_STOPPED")
        seen = {}

        def fake_backup(args):
            seen["backup_set_id"] = args.backup_set_id
            return {"result": "VERIFIED", "encryptedSha256": "c" * 64}

        recovery = SimpleNamespace(secure_identity=mock.MagicMock())
        recovery.secure_identity.return_value.__enter__.return_value = (None, "id", "age1x")
        manifest = {"backupSetId": record["backupSetId"], "sourceFingerprint": FINGERPRINT,
                    "recoveryRecipient": "age1x", "payloads": [], "ageVersion": "v1.2.1"}
        with (mock.patch.object(migration, "backup_historical", side_effect=fake_backup),
              mock.patch.object(migration, "_recovery_module", return_value=recovery),
              mock.patch.object(migration, "verify_historical_file", return_value=manifest)):
            result = migration.backup_for_operation(target, record["operationId"],
                                                    Path("/x/backup.age"), Path("/x/id"))
        self.assertEqual(seen["backup_set_id"], record["backupSetId"])
        self.assertTrue(result["independentlyReverified"])
        self.assertEqual(migration.read_operation_record(target)["lastProvenStage"],
                         "BACKUP_VERIFIED")

    def test_backup_with_foreign_identity_does_not_advance(self):
        target, _, record, _ = self.authorized()
        migration.advance_operation_record(target, record, "SOURCE_STOPPED")
        recovery = SimpleNamespace(secure_identity=mock.MagicMock())
        recovery.secure_identity.return_value.__enter__.return_value = (None, "id", "age1x")
        manifest = {"backupSetId": str(uuid.uuid4()), "sourceFingerprint": FINGERPRINT,
                    "recoveryRecipient": "age1x", "payloads": [], "ageVersion": "v"}
        with (mock.patch.object(migration, "backup_historical",
                                return_value={"encryptedSha256": "c" * 64}),
              mock.patch.object(migration, "_recovery_module", return_value=recovery),
              mock.patch.object(migration, "verify_historical_file", return_value=manifest)):
            with self.assertRaisesRegex(migration.MigrationBlocked, "does not match"):
                migration.backup_for_operation(target, record["operationId"],
                                               Path("/x/b"), Path("/x/id"))
        self.assertEqual(migration.read_operation_record(target)["lastProvenStage"],
                         "SOURCE_STOPPED")


class LogicalPreservationTest(unittest.TestCase):
    def test_inventory_reports_counts_and_digests_without_row_values(self):
        outputs = [
            ["public|projects", "public|flyway_schema_history"],
            ["0|2|" + "a" * 32, "1|105|" + "b" * 32, "ext|vector|0.8.0"],
        ]
        scripts = []

        def fake_run(command, **kwargs):
            scripts.append(kwargs["input"].split(b"\n", 1)[1])
            return SimpleNamespace(returncode=0, stdout="\n".join(outputs.pop(0)).encode())

        with mock.patch.object(migration.subprocess, "run", side_effect=fake_run):
            inventory = migration.postgres_logical_inventory("pg", "devlog", "p" * 8)
        self.assertEqual(inventory["tables"]["public.projects"], {"rows": 2, "contentMd5": "a" * 32})
        self.assertEqual(inventory["extensions"], {"vector": "0.8.0"})
        self.assertTrue(all(s.startswith(b"BEGIN TRANSACTION READ ONLY;") for s in scripts))
        self.assertIn(b'FROM "public"."projects" AS t', scripts[1])

    def test_comparison_allows_only_evidenced_v106_additions(self):
        before = {"tables": {"public.projects": {"rows": 2, "contentMd5": "a" * 32},
                             "public.flyway_schema_history": {"rows": 105, "contentMd5": "b" * 32}},
                  "extensions": {"vector": "0.8.0"}}
        after = json.loads(json.dumps(before))
        after["tables"]["public.flyway_schema_history"] = {"rows": 106, "contentMd5": "c" * 32}
        after["tables"]["public.standalone_first_project"] = {"rows": 0, "contentMd5": ""}
        result = migration.compare_logical_inventories(before, after, ["106"])
        self.assertEqual(result["addedEmptyTables"], ["public.standalone_first_project"])
        cases = {
            "changed row": ("public.projects", {"rows": 2, "contentMd5": "d" * 32}),
            "unexpected table": ("public.other", {"rows": 0, "contentMd5": ""}),
            "non-empty reservation": ("public.standalone_first_project",
                                      {"rows": 1, "contentMd5": "e" * 32}),
        }
        for name, (table, value) in cases.items():
            with self.subTest(name):
                changed = json.loads(json.dumps(after))
                changed["tables"][table] = value
                with self.assertRaisesRegex(migration.MigrationBlocked, table):
                    migration.compare_logical_inventories(before, changed, ["106"])
        missing = json.loads(json.dumps(after))
        del missing["tables"]["public.projects"]
        with self.assertRaisesRegex(migration.MigrationBlocked, "public.projects"):
            migration.compare_logical_inventories(before, missing, ["106"])

    def test_target_migrations_are_read_from_the_core_image_jar(self):
        sql = b"CREATE TABLE a (id int);\r\nSELECT 1;\r\n"
        jar = io.BytesIO()
        with zipfile.ZipFile(jar, "w") as archive:
            archive.writestr("BOOT-INF/classes/db/migration/V106__first.sql", sql)
            archive.writestr("BOOT-INF/classes/application.yml", b"x")
        tar_stream = io.BytesIO()
        with tarfile.open(fileobj=tar_stream, mode="w") as archive:
            info = tarfile.TarInfo("app.jar")
            info.size = len(jar.getvalue())
            archive.addfile(info, io.BytesIO(jar.getvalue()))
        commands = []

        def fake_run(command, **kwargs):
            commands.append(command)
            if command[:2] == ["docker", "create"]:
                return SimpleNamespace(returncode=0, stdout=("a" * 64 + "\n").encode())
            if command[:2] == ["docker", "cp"]:
                return SimpleNamespace(returncode=0, stdout=tar_stream.getvalue())
            return SimpleNamespace(returncode=0, stdout=b"")

        with mock.patch.object(migration.subprocess, "run", side_effect=fake_run):
            migrations = migration.target_image_flyway_migrations("core@sha256:" + "1" * 64)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "V106__first.sql"
            path.write_bytes(sql)
            self.assertEqual(migrations, {"106": migration.flyway_sql_checksum(path)})
        self.assertIn("--network", commands[0])
        self.assertEqual(commands[-1][:2], ["docker", "rm"])


class _ContextStack:
    """Starts several patchers, yields their mocks by name, and stops them all."""

    def __init__(self, patchers):
        self.patchers = patchers
        self.started = []

    def __enter__(self):
        mocks = {}
        for name, patcher in self.patchers.items():
            mocks[name] = patcher.start()
            self.started.append(patcher)
        return mocks

    def __exit__(self, *exc):
        for patcher in reversed(self.started):
            patcher.stop()
        return False


class HealthAndCutoverTest(unittest.TestCase):
    def rows(self, services, safe=True, health="healthy"):
        return [{"Config": {"Labels": {"com.docker.compose.service": name},
                            "Env": ["DEVLOG_RECOVERY_SAFE_MODE=true" if safe else "X=1"]},
                 "State": {"Running": True, "Health": {"Status": health}}} for name in services]

    def test_health_requires_exact_closed_service_set_in_recovery_safe_mode(self):
        services = ["postgres", "keycloak", "ai-engine", "core", "frontend"]
        with mock.patch.object(migration, "_target_service_rows", return_value=self.rows(services)):
            self.assertTrue(migration.wait_for_target_health(INSTALLATION)["recoverySafeMode"])
        with mock.patch.object(migration, "_target_service_rows",
                               return_value=self.rows(services + ["mcp"])):
            with self.assertRaisesRegex(migration.MigrationBlocked, "unexpected target service"):
                migration.wait_for_target_health(INSTALLATION)
        with mock.patch.object(migration, "_target_service_rows",
                               return_value=self.rows(services, safe=False)):
            with self.assertRaisesRegex(migration.MigrationBlocked, "recovery-safe"):
                migration.wait_for_target_health(INSTALLATION)
        with mock.patch.object(migration, "_target_service_rows",
                               return_value=self.rows(services, health="unhealthy")):
            with self.assertRaisesRegex(migration.MigrationBlocked, "healthy"):
                migration.wait_for_target_health(INSTALLATION, sleep=lambda _: None)

    def test_cutover_needs_its_own_authorization_and_release_records_write_boundary(self):
        target, digest = make_target(self)
        write_preparation(target, digest)
        record = migration.new_operation_record(target, FINGERPRINT, str(uuid.uuid4()), digest)
        for stage in migration.OPERATION_STAGES[1:migration.OPERATION_STAGES.index("TARGET_VALIDATED") + 1]:
            kwargs = {}
            if stage == "FLYWAY_POSSIBLE":
                kwargs["migration"] = "POSSIBLE"
            if stage == "FLYWAY_VERIFIED":
                kwargs["migration"] = "SUCCEEDED"
            migration.advance_operation_record(target, record, stage, **kwargs)
        operation = record["operationId"]
        migration.write_evidence(target, operation, "target-validation.json", {})
        migration.write_evidence(target, operation, "source-descriptor.json", {})
        with self.assertRaisesRegex(migration.MigrationBlocked, "target remains closed"):
            migration.authorize_historical_cutover(target, operation, "go")
        with self.assertRaisesRegex(migration.MigrationBlocked, "CUTOVER_AUTHORIZED"):
            migration.release_historical_target(
                target, operation, f"{migration.RELEASE_PREFIX} operation={operation}")
        result = migration.authorize_historical_cutover(
            target, operation, f"{migration.CUTOVER_PREFIX} operation={operation} target={INSTALLATION}")
        self.assertFalse(result["entryPointsChanged"])
        with self.release_mocks() as mocks:
            released = migration.release_historical_target(
                target, operation, f"{migration.RELEASE_PREFIX} operation={operation}")
        mocks["ports"].assert_called_once_with(
            [("127.0.0.1", 18209), ("127.0.0.1", migration.OPERATIONAL_ISSUER_PORT)])
        mocks["reconcile"].assert_called_once()
        final = migration.read_operation_record(target)
        self.assertEqual(released["writeBoundary"], "NEW_AUTHORITATIVE_TARGET_WRITE")
        self.assertTrue(released["operationalTopologyVerified"])
        self.assertEqual((final["lastProvenStage"], final["outcome"]),
                         ("CUTOVER_COMPLETE", "SUCCEEDED"))
        self.assertTrue(released["entryPointsChangedByHelper"])
        self.assertFalse(released["mcpReconnectedByHelper"])
        self.assertTrue((target / migration.EVIDENCE_DIRECTORY / operation
                         / "operational-topology.json").is_file())

    def authorized_for_release(self):
        target, digest = make_target(self)
        write_preparation(target, digest)
        record = migration.new_operation_record(target, FINGERPRINT, str(uuid.uuid4()), digest)
        for stage in migration.OPERATION_STAGES[1:migration.OPERATION_STAGES.index("CUTOVER_AUTHORIZED") + 1]:
            kwargs = {"migration": "POSSIBLE"} if stage == "FLYWAY_POSSIBLE" else {}
            if stage == "FLYWAY_VERIFIED":
                kwargs = {"migration": "SUCCEEDED"}
            if stage == "CUTOVER_AUTHORIZED":
                migration.write_evidence(target, record["operationId"], "target-validation.json", {})
                migration.write_evidence(target, record["operationId"], "source-descriptor.json", {})
            migration.advance_operation_record(target, record, stage, **kwargs)
        return target, record["operationId"]

    def release_mocks(self, **overrides):
        """Docker-dependent release steps; each is observable and can be overridden."""
        values = {
            "validate_descriptor": mock.patch.object(
                migration, "validate_descriptor", side_effect=lambda d: d),
            "collect_descriptor": mock.patch.object(migration, "collect_descriptor", return_value={}),
            "verify_stopped": mock.patch.object(migration, "verify_stopped"),
            "target": mock.patch.object(
                migration, "_target_installation", return_value=(INSTALLATION, {})),
            "prepared": mock.patch.object(
                migration, "_prepared_network_id", return_value="n" * 64),
            "network": mock.patch.object(migration, "verify_recovery_network"),
            "volumes": mock.patch.object(migration, "_verify_target_volume_ownership"),
            "network_inspect": mock.patch.object(migration, "_inspect_network", return_value={}),
            "membership": mock.patch.object(migration, "_verify_target_membership", return_value=[]),
            "fence": mock.patch.object(
                migration, "_fence_target_services",
                return_value={"containers": 5, "stopped": True, "restartDisabled": True}),
            "env": mock.patch.object(migration, "_recovery_module", return_value=SimpleNamespace(
                env_values=lambda path: {"FRONTEND_PORT": "18209"})),
            "ports": mock.patch.object(migration, "_host_ports_available"),
            "reconcile": mock.patch.object(migration, "_reconcile_operational_network"),
            "health": mock.patch.object(migration, "wait_for_target_health", return_value={}),
            "topology": mock.patch.object(
                migration, "verify_operational_topology",
                return_value={"networkId": "x" * 64, "internal": False}),
        }
        values.update(overrides)
        return _ContextStack(values)

    def test_release_blocked_port_is_refused_before_any_mutation(self):
        target, operation = self.authorized_for_release()
        with self.release_mocks(ports=mock.patch.object(
                migration, "_host_ports_available",
                side_effect=migration.MigrationBlocked("operational host port 18084 is not available"))) as mocks:
            with self.assertRaisesRegex(migration.MigrationBlocked, "not available"):
                migration.release_historical_target(
                    target, operation, f"{migration.RELEASE_PREFIX} operation={operation}")
        mocks["reconcile"].assert_not_called()
        record = migration.read_operation_record(target)
        self.assertEqual((record["lastProvenStage"], record["outcome"], record["writeBoundary"]),
                         ("CUTOVER_AUTHORIZED", "IN_PROGRESS", "NONE"))

    def test_foreign_container_on_recovery_network_refuses_before_boundary(self):
        target, operation = self.authorized_for_release()
        with self.release_mocks(membership=mock.patch.object(
                migration, "_verify_target_membership",
                side_effect=migration.MigrationBlocked(
                    "recovery network has containers outside the exact target set"))) as mocks:
            with self.assertRaisesRegex(migration.MigrationBlocked, "outside the exact target set"):
                migration.release_historical_target(
                    target, operation, f"{migration.RELEASE_PREFIX} operation={operation}")
        mocks["reconcile"].assert_not_called()
        mocks["fence"].assert_not_called()
        record = migration.read_operation_record(target)
        self.assertEqual((record["lastProvenStage"], record["outcome"], record["writeBoundary"]),
                         ("CUTOVER_AUTHORIZED", "IN_PROGRESS", "NONE"))

    def test_failure_after_boundary_fences_target_and_records_the_fence(self):
        target, operation = self.authorized_for_release()
        with self.release_mocks(reconcile=mock.patch.object(
                migration, "_reconcile_operational_network",
                side_effect=migration.MigrationBlocked("operational target startup failed"))) as mocks:
            with self.assertRaises(migration.MigrationBlocked):
                migration.release_historical_target(
                    target, operation, f"{migration.RELEASE_PREFIX} operation={operation}")
        mocks["fence"].assert_called_once_with(INSTALLATION)
        failure = migration.read_evidence(target, operation, "operational-transition-failure.json")
        self.assertEqual(failure["fence"], {"containers": 5, "stopped": True, "restartDisabled": True})
        record = migration.read_operation_record(target)
        self.assertEqual(record["outcome"], "UNKNOWN")
        self.assertNotIn(record["lastProvenStage"], {"CUTOVER_COMPLETE"})

    def test_failed_fence_is_recorded_and_the_original_failure_still_propagates(self):
        target, operation = self.authorized_for_release()
        with self.release_mocks(
                reconcile=mock.patch.object(migration, "_reconcile_operational_network",
                                            side_effect=migration.MigrationBlocked("startup failed")),
                fence=mock.patch.object(migration, "_fence_target_services",
                                        side_effect=RuntimeError("docker unavailable"))):
            with self.assertRaisesRegex(migration.MigrationBlocked, "startup failed"):
                migration.release_historical_target(
                    target, operation, f"{migration.RELEASE_PREFIX} operation={operation}")
        failure = migration.read_evidence(target, operation, "operational-transition-failure.json")
        self.assertEqual(failure["fence"], {"error": "RuntimeError"})
        self.assertEqual(migration.read_operation_record(target)["outcome"], "UNKNOWN")

    def test_failure_after_new_write_boundary_is_journaled_unknown_with_evidence(self):
        target, operation = self.authorized_for_release()
        with self.release_mocks(reconcile=mock.patch.object(
                migration, "_reconcile_operational_network",
                side_effect=migration.MigrationBlocked("target services could not be stopped"))):
            with self.assertRaisesRegex(migration.MigrationBlocked, "could not be stopped"):
                migration.release_historical_target(
                    target, operation, f"{migration.RELEASE_PREFIX} operation={operation}")
        record = migration.read_operation_record(target)
        self.assertEqual((record["lastProvenStage"], record["outcome"], record["writeBoundary"]),
                         ("CUTOVER_AUTHORIZED", "UNKNOWN", "NEW_AUTHORITATIVE_TARGET_WRITE"))
        failure = migration.read_evidence(target, operation, "operational-transition-failure.json")
        self.assertEqual(failure["failureClass"], "MigrationBlocked")
        self.assertFalse((target / migration.EVIDENCE_DIRECTORY / operation
                          / "operational-topology.json").exists())


OPERATIONAL_NETWORK = f"{INSTALLATION}_default"
FRONTEND_PORT_VALUE = 18209


def operational_rows(frontend_ports=None, extra_ports=None, running=True):
    ports = frontend_ports if frontend_ports is not None else {
        "8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(FRONTEND_PORT_VALUE)}],
        "18084/tcp": [{"HostIp": "127.0.0.1", "HostPort": "18084"}],
    }
    rows = []
    for index, service in enumerate(sorted(migration.OPERATIONAL_SERVICES)):
        published = ports if service == "frontend" else (extra_ports if service == "postgres" else {})
        rows.append({
            "Id": f"{index:064x}",
            "Config": {"Labels": {"com.docker.compose.service": service,
                                  "com.docker.compose.project": INSTALLATION}, "Env": []},
            "State": {"Running": running, "Health": {"Status": "healthy"}},
            "NetworkSettings": {"Networks": {OPERATIONAL_NETWORK: {}}, "Ports": published or {}},
        })
    return rows


def operational_network(**overrides):
    rows = operational_rows()
    network = {
        "Id": "a" * 64, "Internal": False, "Driver": "bridge",
        "Labels": {"com.docker.compose.project": INSTALLATION,
                   "com.docker.compose.network": "default"},
        "Containers": {row["Id"]: {} for row in rows},
    }
    network.update(overrides)
    return network


class OperationalTopologyTest(unittest.TestCase):
    def verify(self, rows=None, network=None):
        with (mock.patch.object(migration, "_target_service_rows",
                                return_value=rows if rows is not None else operational_rows()),
              mock.patch.object(migration, "_inspect_network",
                                return_value=network or operational_network())):
            return migration.verify_operational_topology(INSTALLATION, "b" * 64, FRONTEND_PORT_VALUE)

    def test_conforming_operational_topology_is_accepted(self):
        result = self.verify()
        self.assertEqual(result["networkId"], "a" * 64)
        self.assertFalse(result["internal"])
        self.assertEqual(len(result["frontendPublishedPorts"]), 2)

    def test_internal_or_previous_network_is_refused(self):
        with self.assertRaisesRegex(migration.MigrationBlocked, "operational network"):
            self.verify(network=operational_network(Internal=True))
        with self.assertRaisesRegex(migration.MigrationBlocked, "operational network"):
            self.verify(network=operational_network(Id="b" * 64))

    def test_extra_or_missing_frontend_ports_are_refused(self):
        extra = {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(FRONTEND_PORT_VALUE)}],
                 "18084/tcp": [{"HostIp": "127.0.0.1", "HostPort": "18084"}],
                 "9000/tcp": [{"HostIp": "0.0.0.0", "HostPort": "19000"}]}
        with self.assertRaisesRegex(migration.MigrationBlocked, "published ports differ"):
            self.verify(rows=operational_rows(frontend_ports=extra))
        with self.assertRaisesRegex(migration.MigrationBlocked, "published ports differ"):
            self.verify(rows=operational_rows(frontend_ports={}))

    def test_non_frontend_host_port_publication_is_refused(self):
        published = {"5432/tcp": [{"HostIp": "0.0.0.0", "HostPort": "5432"}]}
        with self.assertRaisesRegex(migration.MigrationBlocked, "unexpected host ports"):
            self.verify(rows=operational_rows(extra_ports=published))

    def test_membership_and_service_set_must_match(self):
        network = operational_network()
        network["Containers"].pop(next(iter(network["Containers"])))
        with self.assertRaisesRegex(migration.MigrationBlocked, "membership"):
            self.verify(network=network)
        rows = operational_rows()
        rows.pop()
        with self.assertRaisesRegex(migration.MigrationBlocked, "closed set"):
            self.verify(rows=rows)

    def test_stopped_service_is_refused(self):
        with self.assertRaisesRegex(migration.MigrationBlocked, "not running"):
            self.verify(rows=operational_rows(running=False))

    def test_taken_operational_host_port_is_detected_without_mutation(self):
        holder = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        holder.bind(("127.0.0.1", 0))
        holder.listen()
        taken = holder.getsockname()[1]
        try:
            with self.assertRaisesRegex(migration.MigrationBlocked, "not available"):
                migration._host_ports_available([("127.0.0.1", taken)])
        finally:
            holder.close()
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.bind(("127.0.0.1", 0))
        free = probe.getsockname()[1]
        probe.close()
        migration._host_ports_available([("127.0.0.1", free)])


class OwnershipAndFenceTest(unittest.TestCase):
    def network(self, containers):
        return {"Id": "c" * 64, "Internal": True, "Containers": {cid: {} for cid in containers}}

    def test_exact_target_membership_is_accepted(self):
        rows = operational_rows()
        with mock.patch.object(migration, "_target_service_rows", return_value=rows):
            result = migration._verify_target_membership(
                INSTALLATION, self.network([row["Id"] for row in rows]))
        self.assertEqual(len(result), len(rows))

    def test_foreign_attached_container_is_refused_not_disconnected(self):
        rows = operational_rows()
        with (mock.patch.object(migration, "_target_service_rows", return_value=rows),
              mock.patch.object(migration.subprocess, "run") as run):
            with self.assertRaisesRegex(migration.MigrationBlocked, "outside the exact target set"):
                migration._verify_target_membership(
                    INSTALLATION, self.network([row["Id"] for row in rows] + ["f" * 64]))
        run.assert_not_called()

    def test_duplicate_or_missing_service_identity_is_refused(self):
        rows = operational_rows()
        duplicate = rows + [dict(rows[0], Id="e" * 64)]
        with mock.patch.object(migration, "_target_service_rows", return_value=duplicate):
            with self.assertRaisesRegex(migration.MigrationBlocked, "ambiguous"):
                migration._verify_target_membership(INSTALLATION, self.network([]))
        with mock.patch.object(migration, "_target_service_rows", return_value=rows[:-1]):
            with self.assertRaisesRegex(migration.MigrationBlocked, "closed set"):
                migration._verify_target_membership(INSTALLATION, self.network([]))

    def test_foreign_project_label_is_refused(self):
        rows = operational_rows()
        rows[0]["Config"]["Labels"]["com.docker.compose.project"] = "devlog-other"
        with mock.patch.object(migration, "_target_service_rows", return_value=rows):
            with self.assertRaisesRegex(migration.MigrationBlocked, "ownership"):
                migration._verify_target_membership(INSTALLATION, self.network([]))

    def test_fence_stops_and_disables_restart_only_for_target_containers(self):
        rows = operational_rows()
        commands = []

        def fake_run(command, **kwargs):
            commands.append(command)
            return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

        with (mock.patch.object(migration, "_target_service_rows", return_value=rows),
              mock.patch.object(migration.subprocess, "run", side_effect=fake_run)):
            outcome = migration._fence_target_services(INSTALLATION)
        ids = sorted(row["Id"] for row in rows)
        self.assertEqual(outcome, {"containers": 5, "stopped": True, "restartDisabled": True})
        self.assertEqual(sorted(commands[0][4:]), ids)
        self.assertEqual(commands[1][:4], ["docker", "update", "--restart", "no"])
        self.assertEqual(sorted(commands[1][4:]), ids)
        flat = [part for command in commands for part in command]
        self.assertNotIn("rm", flat)
        self.assertNotIn("volume", flat)
        self.assertNotIn("-v", flat)

    def test_health_report_states_whether_frontend_is_running(self):
        rows = operational_rows()
        for row in rows:
            row["Config"]["Env"] = ["DEVLOG_RECOVERY_SAFE_MODE=true"] if row["Config"]["Labels"][
                "com.docker.compose.service"] == "core" else []
        with mock.patch.object(migration, "_target_service_rows", return_value=rows):
            report = migration.wait_for_target_health(INSTALLATION, timeout_seconds=0,
                                                      sleep=lambda _: None)
        self.assertTrue(report["frontendRunning"])
        self.assertTrue(report["recoverySafeMode"])


class OperationalReconcileTest(unittest.TestCase):
    def test_only_identified_services_are_stopped_and_volumes_are_never_touched(self):
        rows = operational_rows()
        for row in rows:
            row["NetworkSettings"]["Networks"] = {f"{INSTALLATION}_default": {}}
            row["State"]["Running"] = True
        recovery = operational_network(Id="c" * 64, Internal=True,
                                       Containers={row["Id"]: {} for row in rows})
        empty = dict(recovery, Containers={})
        commands = []

        def fake_run(command, **kwargs):
            commands.append((command, kwargs))
            return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            compose = root / "compose.sh"
            compose.write_text("#!/bin/sh\nexit 0\n")
            compose.chmod(0o700)
            lock_fd = os.open(os.devnull, os.O_RDONLY)
            self.addCleanup(os.close, lock_fd)
            with (mock.patch.object(migration, "_target_service_rows", return_value=rows),
                  mock.patch.object(migration, "_inspect_network", side_effect=[recovery, empty]),
                  mock.patch.object(migration.subprocess, "run", side_effect=fake_run)):
                migration._reconcile_operational_network(root, INSTALLATION, "c" * 64, lock_fd)

        docker = [command for command, _ in commands if command[0] == "docker"]
        stop = [command for command in docker if command[:2] == ["docker", "stop"]]
        self.assertEqual(len(stop), 1)
        self.assertEqual(sorted(stop[0][4:]), sorted(row["Id"] for row in rows))
        disconnects = [command for command in docker if command[:3] == ["docker", "network", "disconnect"]]
        self.assertEqual(len(disconnects), len(rows))
        self.assertEqual([command[:3] for command in docker if command[:3] == ["docker", "network", "rm"]],
                         [["docker", "network", "rm"]])
        destructive = [command for command in docker
                       if command[:2] in (["docker", "volume"], ["docker", "rm"])
                       or "-v" in command or "--volumes" in command]
        self.assertEqual(destructive, [])
        compose_calls = [(command, kwargs) for command, kwargs in commands if command[0] == str(root / "compose.sh")]
        self.assertEqual(len(compose_calls), 2)
        for command, kwargs in compose_calls:
            self.assertEqual(kwargs["env"]["DEVLOG_RECOVERY_SAFE_MODE"], "false")
            self.assertEqual(kwargs["env"]["DEVLOG_MAINTENANCE_FD"], str(lock_fd))
            self.assertNotIn("-f", command)
        self.assertIn("--wait", compose_calls[0][0])
        self.assertEqual(compose_calls[0][0][-3:], ["postgres", "keycloak", "ai-engine"])
        self.assertEqual(compose_calls[1][0][-2:], ["frontend", "core"])


class MigrateDestinationTest(unittest.TestCase):
    def args(self, target, digest):
        return SimpleNamespace(
            target=target, target_manifest_sha256=digest, descriptor=Path("/d"),
            dispositions=None, authorize="statement", identity=Path("/id"),
            backup_output=Path("/b/backup.age"),
        )

    def test_sequence_runs_in_proven_order_and_stops_before_cutover(self):
        target, digest = make_target(self)
        order = []
        record = {"sourceFingerprint": FINGERPRINT, "targetInstallationId": INSTALLATION}

        def step(name):
            return lambda *a, **k: order.append(name) or {"result": name}

        with mock.patch.multiple(
            migration,
            verified_tooling_identity=lambda *a, **k: {"toolingSha256": "e" * 64},
            authorize_historical_operation=lambda *a, **k: order.append("authorize")
            or {"result": "authorize", "operationId": "a" * 32},
            stop_historical_source=step("stop"), backup_for_operation=step("backup"),
            restore_historical_volumes=step("restore"),
            export_historical_keycloak=step("export"),
            import_historical_keycloak=step("import"),
            start_historical_target=step("start"),
            verify_target_flyway_from_database=step("flyway"),
            validate_historical_target=step("validate"),
            read_operation_record=lambda root: record,
        ):
            result = migration.migrate_destination(self.args(target, digest))
        self.assertEqual(order, ["authorize", "stop", "backup", "restore", "export",
                                 "import", "start", "flyway", "validate"])
        self.assertFalse(result["cutoverPerformed"])
        self.assertTrue(result["backupRetained"])

    def test_backup_failure_closes_pre_mutation_and_later_failure_needs_reconciliation(self):
        target, digest = make_target(self)
        closed = []
        base = dict(
            verified_tooling_identity=lambda *a, **k: {"toolingSha256": "e" * 64},
            authorize_historical_operation=lambda *a, **k: {"operationId": "a" * 32},
            stop_historical_source=lambda *a: {},
            read_operation_record=lambda root: {"operationId": "a" * 32,
                                                "outcome": "IN_PROGRESS",
                                                "sourceFingerprint": FINGERPRINT},
            record_pre_mutation_failure=lambda *a: closed.append(a),
            inspect_operation=lambda root: {"result": "OPERATOR_RECONCILIATION_REQUIRED"},
        )
        with mock.patch.multiple(migration, **base, backup_for_operation=mock.Mock(
                side_effect=migration.MigrationBlocked("insufficient backup destination capacity"))):
            with self.assertRaisesRegex(migration.MigrationBlocked, "stopped at backup"):
                migration.migrate_destination(self.args(target, digest))
        self.assertEqual(len(closed), 1)
        closed.clear()
        with mock.patch.multiple(
                migration, **base, backup_for_operation=lambda *a: {},
                restore_historical_volumes=lambda *a, **k: {},
                export_historical_keycloak=lambda *a: {},
                import_historical_keycloak=mock.Mock(
                    side_effect=migration.MigrationBlocked("Keycloak inventory differs"))):
            with self.assertRaisesRegex(migration.MigrationBlocked,
                                        "stopped at import-keycloak.*RECONCILIATION"):
                migration.migrate_destination(self.args(target, digest))
        self.assertEqual(closed, [])


if __name__ == "__main__":
    unittest.main()


class TargetComposeWrapperTest(unittest.TestCase):
    """compose.sh passes provider credentials only from optional secret files."""

    def run_wrapper(self, *, optional=None, environment=None, project_binding=None, command=("config",)):
        here = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "install"
            (root / "secrets").mkdir(parents=True, mode=0o700)
            shutil.copy2(here / "compose.sh", root / "compose.sh")
            (root / "maintenance.py").write_text("import sys\nsys.exit(0)\n")
            (root / "compose.yaml").write_text("services: {}\n")
            (root / "recovery.override.yaml").write_text("services: {}\n")
            (root / ".env").write_text("LLM_PROVIDER=openai\n")
            (root / ".project").write_text("devlog-0123456789abcdef")
            if project_binding is not None:
                (root / ".compose-project").write_text(project_binding + "\n")
                (root / ".compose-project").chmod(0o600)
                (root / ".fresh-cutover-target.json").write_text("{}")
            for name in ("postgres-bootstrap", "devlog-db", "keycloak-db",
                         "keycloak-admin", "devlog-service-auth"):
                (root / "secrets" / name).write_text("a" * 64)
            (root / "secrets" / "devlog-credential-encryption").write_text("A" * 43 + "=")
            for name, value in (optional or {}).items():
                (root / "secrets" / name).write_text(value)
            bin_dir = Path(temporary) / "bin"
            bin_dir.mkdir()
            fake = bin_dir / "docker"
            fake.write_text(
                "#!/bin/sh\n"
                "for k in LLM_PROVIDER LLM_API_KEY EMBEDDING_API_KEY CHATGPT_OAUTH_ENABLED; do\n"
                "  eval \"v=\\${$k-UNSET}\"; printf '%s=%s\\n' \"$k\" \"$v\"\n"
                "done\n"
                "printf 'INSTALLATION_ID=%s\\n' \"${DEVLOG_STANDALONE_INSTALLATION_ID-UNSET}\"\n"
                "printf 'COMPOSE_PROJECT=%s\\n' \"${DEVLOG_COMPOSE_PROJECT-UNSET}\"\n"
            )
            fake.chmod(0o755)
            env = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "HOME": temporary,
                   "LLM_PROVIDER": "ambient", "LLM_API_KEY": "ambient",
                   "EMBEDDING_API_KEY": "ambient", **(environment or {})}
            result = subprocess.run(["bash", str(root / "compose.sh"), *command],
                                    capture_output=True, env=env, timeout=30)
            values = dict(line.split("=", 1) for line in result.stdout.decode().splitlines()
                          if "=" in line)
            return result, values

    def run_owner_wrapper(self, command):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "install"
            (root / "secrets").mkdir(parents=True, mode=0o700)
            shutil.copy2(Path(migration.__file__).with_name("compose.sh"), root / "compose.sh")
            (root / "compose.sh").chmod(0o700)
            (root / ".project").write_text("devlog-0123456789abcdef\n")
            (root / ".env").write_text("")
            (root / "maintenance.py").write_text("import sys\nsys.exit(0)\n")
            for name in ("postgres-bootstrap", "devlog-db", "keycloak-db",
                         "keycloak-admin", "devlog-service-auth"):
                (root / "secrets" / name).write_text("a" * 64)
            (root / "secrets" / "devlog-credential-encryption").write_text("A" * 43 + "=")
            binary = Path(temporary) / "docker"
            binary.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
            binary.chmod(0o700)
            return subprocess.run(
                ["bash", str(root / "compose.sh"), *command],
                capture_output=True, timeout=30,
                env={"PATH": f"{temporary}:{os.environ['PATH']}", "HOME": temporary,
                     "DEVLOG_MAINTENANCE_FD": "42"},
            )

    def test_optional_secret_file_is_the_only_credential_source(self):
        result, values = self.run_wrapper(optional={"llm-api-key": "sk-file-value\n"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(values["LLM_API_KEY"], "sk-file-value")
        self.assertEqual(values["EMBEDDING_API_KEY"], "")
        # The provider comes from .env interpolation, never the ambient shell.
        self.assertEqual(values["LLM_PROVIDER"], "UNSET")

    def test_recovery_safe_mode_disables_providers_and_credentials(self):
        result, values = self.run_wrapper(
            optional={"llm-api-key": "sk-file-value"},
            environment={"DEVLOG_RECOVERY_SAFE_MODE": "true"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(values["LLM_PROVIDER"], "")
        self.assertEqual(values["LLM_API_KEY"], "")
        self.assertEqual(values["CHATGPT_OAUTH_ENABLED"], "false")

    def test_malformed_optional_secret_blocks(self):
        result, _ = self.run_wrapper(optional={"embedding-api-key": "has space"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"secrets/embedding-api-key has an invalid format", result.stderr)
        self.assertNotIn(b"has space", result.stderr)

    def test_isolated_compose_binding_preserves_application_installation_identity(self):
        project = "dlrestore-0123456789abcdef"
        result, values = self.run_wrapper(
            project_binding=project,
            environment={"DEVLOG_COMPOSE_PROJECT": project},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(values["INSTALLATION_ID"], "devlog-0123456789abcdef")
        self.assertEqual(values["COMPOSE_PROJECT"], project)

    def test_isolated_compose_binding_rejects_mismatched_runtime_project(self):
        result, _ = self.run_wrapper(
            project_binding="dlrestore-0123456789abcdef",
            environment={"DEVLOG_COMPOSE_PROJECT": "dlrestore-fedcba9876543210"},
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"installation binding", result.stderr)

    def test_fresh_validation_refuses_implicit_start_and_explicit_frontend(self):
        project = "dlrestore-0123456789abcdef"
        environment = {"DEVLOG_RECOVERY_SAFE_MODE": "true", "DEVLOG_MAINTENANCE_FD": "42"}
        for command in (("up", "-d"), ("up", "-d", "frontend", "core")):
            with self.subTest(command=command):
                result, _ = self.run_wrapper(project_binding=project, environment=environment, command=command)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"Recovery blocked:", result.stderr)
        result, _ = self.run_wrapper(project_binding=project, environment=environment, command=("up", "-d", "core"))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_owner_core_contract_forwards_installation_exactly_once(self):
        installation = "devlog-0123456789abcdef"
        operation = "84942b15-df32-4bdb-aa2e-69298cabab4c"
        result = self.run_owner_wrapper(
            ("personal-project-owner", "reconcile", installation, operation),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        args = result.stdout.decode().splitlines()
        self.assertEqual(args[-4:], ["personal-project-owner", "reconcile", installation, operation])
        self.assertEqual(args[-4:].count(installation), 1)

    def test_owner_core_contract_refuses_wrong_or_missing_installation(self):
        installation = "devlog-0123456789abcdef"
        for supplied in ("devlog-fedcba9876543210",):
            result = self.run_owner_wrapper(
                ("personal-project-owner", "reconcile", supplied, "84942b15-df32-4bdb-aa2e-69298cabab4c"),
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"selected protected Operations manager required", result.stderr)
        result = self.run_owner_wrapper(
            ("personal-project-owner", "reconcile", "84942b15-df32-4bdb-aa2e-69298cabab4c"),
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"selected protected Operations manager required", result.stderr)

    def test_baseline_wrapper_gives_core_its_exact_argument_count(self):
        installation = "devlog-0123456789abcdef"
        # What the manager passes after the mode, and the count PersonalInstallationBaselineCommand requires.
        for mode, supplied, required in (("reconcile", 1, 4), ("assess", 2, 5), ("revoke", 3, 6),
                                         ("successor", 11, 14), ("authorize", 13, 16), ("apply", 14, 17)):
            with self.subTest(mode=mode):
                values = [f"value-{index}" for index in range(supplied)]
                result = self.run_owner_wrapper(("personal-installation-baseline", mode, *values))
                self.assertEqual(result.returncode, 0, result.stderr)
                args = result.stdout.decode().splitlines()
                core = args[args.index("personal-installation-baseline"):]
                self.assertEqual(core, ["personal-installation-baseline", mode, installation, *values])
                self.assertEqual(len(core), required)

    def test_baseline_wrapper_refuses_a_missing_operation(self):
        result = self.run_owner_wrapper(("personal-installation-baseline", "reconcile"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"selected protected Operations manager required", result.stderr)


def write_realm(directory: Path, name: str = "devlog", **fields) -> Path:
    directory.mkdir(exist_ok=True)
    realm = {"realm": name, "accessTokenLifespan": 300, "ssoSessionMaxLifespan": 36000,
             "ssoSessionMaxLifespanRememberMe": 0, "smtpServer": {},
             "clients": [{"clientId": "devlog-core", "attributes": {}}]}
    realm.update(fields)
    (directory / f"{name}-realm.json").write_text(json.dumps(realm))
    return directory


def key_provider(identifier, provider_id="rsa-generated", **config):
    material = {"rsa-generated": {"privateKey": ["p-" + identifier], "certificate": ["c-" + identifier]},
                "hmac-generated": {"secret": ["s-" + identifier], "kid": ["k-" + identifier]}}
    return {"id": identifier, "name": provider_id, "providerId": provider_id, "subComponents": {},
            "config": {"priority": ["100"], **material.get(provider_id, {"secret": ["s-" + identifier]}),
                       **config}}


class KeycloakKeyReplacementTest(unittest.TestCase):
    """Story 0297 target-only replacement of every imported realm key."""

    def export(self, root: Path, providers_by_realm: dict) -> Path:
        directory = root / "export"
        for name, providers in providers_by_realm.items():
            write_realm(directory, name, components={"org.keycloak.keys.KeyProvider": providers})
        (directory / "devlog-users-0.json").write_text(json.dumps({"realm": "devlog", "users": []}))
        return directory

    def imported_target(self, root: Path, prepared: Path) -> Path:
        """Simulate Keycloak import + export: replacements receive fresh key material."""
        target = root / "target"
        shutil.copytree(prepared, target)
        for path in target.glob("*-realm.json"):
            realm = json.loads(path.read_text())
            for provider in realm["components"]["org.keycloak.keys.KeyProvider"]:
                if provider["name"].endswith(migration.KEY_REPLACEMENT_SUFFIX):
                    provider["config"]["secret"] = ["fresh-" + provider["id"]]
            path.write_text(json.dumps(realm))
        return target

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.export(self.root, {
            "master": [key_provider("m-rsa"), key_provider("m-hmac", "hmac-generated",
                                                           algorithm=["HS512"])],
            "devlog": [key_provider("d-rsa"), key_provider("d-aes", "aes-generated")],
        })
        self.before = {path.name: path.read_bytes() for path in self.source.iterdir()}

    def test_every_realm_key_is_disabled_and_replaced_without_copying_material(self):
        plan = migration.prepare_keycloak_key_replacement(self.source, self.root / "import")
        self.assertEqual(sorted(plan), ["devlog", "master"])
        self.assertEqual({path.name: path.read_bytes() for path in self.source.iterdir()},
                         self.before)                              # source export unchanged
        self.assertTrue((self.root / "import" / "devlog-users-0.json").is_file())
        for name, entries in plan.items():
            realm = json.loads((self.root / "import" / f"{name}-realm.json").read_text())
            providers = {p["id"]: p for p in realm["components"]["org.keycloak.keys.KeyProvider"]}
            self.assertEqual(len(providers), 4)
            for entry in entries:
                imported = providers[entry["importedId"]]["config"]
                self.assertEqual((imported["enabled"], imported["active"]), (["false"], ["false"]))
                replacement = providers[entry["replacementId"]]
                self.assertEqual(replacement["providerId"], entry["providerId"])
                self.assertEqual(replacement["config"]["enabled"], ["true"])
                self.assertFalse(set(replacement["config"]) & migration._KEY_MATERIAL_CONFIG)
        hmac = next(e for e in plan["master"] if e["providerId"] == "hmac-generated")
        realm = json.loads((self.root / "import" / "master-realm.json").read_text())
        replacement = next(p for p in realm["components"]["org.keycloak.keys.KeyProvider"]
                           if p["id"] == hmac["replacementId"])
        self.assertEqual(replacement["config"]["algorithm"], ["HS512"])

    def test_imported_or_missing_key_material_fails_closed(self):
        for providers, message in (
                ([key_provider("x", "rsa")], "cannot be replaced by generation"),
                ([key_provider("x", "java-keystore")], "cannot be replaced by generation"),
                ([], "missing or malformed")):
            with self.subTest(message=message, providers=providers):
                root = Path(tempfile.mkdtemp(dir=self.root))
                source = self.export(root, {"devlog": providers})
                with self.assertRaisesRegex(migration.MigrationBlocked, message):
                    migration.prepare_keycloak_key_replacement(source, root / "import")

    def test_post_import_verification_accepts_only_the_planned_change(self):
        plan = migration.prepare_keycloak_key_replacement(self.source, self.root / "import")
        target = self.imported_target(self.root, self.root / "import")
        evidence = migration.verify_keycloak_key_replacement(self.source, target, plan)
        self.assertTrue(evidence["allImportedProvidersDisabled"])
        self.assertEqual(evidence["realms"]["master"]["importedProvidersDisabled"], 2)
        rendered = json.dumps(evidence)
        self.assertNotIn("p-m-rsa", rendered)
        self.assertNotIn("fresh-", rendered)
        report = migration.compare_keycloak_exports(self.source, target, None, True)
        self.assertEqual(report["result"], "IDENTITY_INVENTORY_MATCHED")
        with self.assertRaisesRegex(migration.MigrationBlocked, "inventory differs"):
            migration.compare_keycloak_exports(self.source, target)

        def mutated(change):
            copy = Path(tempfile.mkdtemp(dir=self.root)) / "target"
            shutil.copytree(target, copy)
            path = copy / "devlog-realm.json"
            realm = json.loads(path.read_text())
            change(realm["components"]["org.keycloak.keys.KeyProvider"], plan["devlog"])
            path.write_text(json.dumps(realm))
            return copy

        def by_id(providers, identifier):
            return next(p for p in providers if p["id"] == identifier)
        cases = {
            "still enabled": lambda ps, e: by_id(ps, e[0]["importedId"])["config"].update(enabled=["true"]),
            "passive only": lambda ps, e: by_id(ps, e[0]["importedId"])["config"].pop("enabled"),
            "altered": lambda ps, e: by_id(ps, e[0]["importedId"])["config"].update(priority=["5"]),
            "no material": lambda ps, e: by_id(ps, e[0]["replacementId"])["config"].pop("secret"),
            "reused material": lambda ps, e: by_id(ps, e[0]["replacementId"])["config"].update(
                {key: value for key, value in by_id(ps, e[0]["importedId"])["config"].items()
                 if key in migration._KEY_MATERIAL_CONFIG}),
            "inactive replacement": lambda ps, e: by_id(ps, e[0]["replacementId"])["config"].update(
                active=["false"]),
            "extra provider": lambda ps, e: ps.append(key_provider("extra")),
            "missing replacement": lambda ps, e: ps.remove(by_id(ps, e[0]["replacementId"])),
        }
        for label, change in cases.items():
            with self.subTest(label):
                with self.assertRaises(migration.MigrationBlocked):
                    migration.verify_keycloak_key_replacement(self.source, mutated(change), plan)

    def test_start_requires_matching_key_replacement_evidence(self):
        target, digest = make_target(self)
        record = migration.new_operation_record(target, FINGERPRINT, str(uuid.uuid4()), digest)
        with self.assertRaisesRegex(migration.MigrationBlocked, "lacks the Keycloak key replacement"):
            migration.require_key_replacement(target, record)
        evidence = {"result": "IMPORTED_REALM_KEYS_DISABLED", "allImportedProvidersDisabled": True}
        record["keycloakKeyReplacementSha256"] = migration.write_evidence(
            target, record["operationId"], "keycloak-key-replacement.json", evidence)
        self.assertEqual(migration.require_key_replacement(target, record), evidence)
        path = (target / migration.EVIDENCE_DIRECTORY / record["operationId"]
                / "keycloak-key-replacement.json")
        path.write_text(json.dumps({**evidence, "note": "x"}, sort_keys=True,
                                   separators=(",", ":")) + "\n")
        with self.assertRaisesRegex(migration.MigrationBlocked, "does not match the journal"):
            migration.require_key_replacement(target, record)

    def test_key_replacement_field_is_written_once_at_import(self):
        target, digest = make_target(self)
        record = migration.new_operation_record(target, FINGERPRINT, str(uuid.uuid4()), digest)
        with self.assertRaisesRegex(migration.MigrationBlocked, "cannot be written at this stage"):
            migration.advance_operation_record(
                target, record, "SOURCE_STOPPED",
                evidence={"keycloakKeyReplacementSha256": "a" * 64})


class KeycloakTokenSafetyTest(unittest.TestCase):
    """Story 0297 revoked-token and action-token safety boundary."""

    T0 = 1_900_000_000

    def export_dir(self, **fields) -> Path:
        directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory, True)
        return write_realm(directory / "export", **fields)

    def test_deadline_is_bound_by_persisted_revocations_not_current_settings(self):
        export = self.export_dir()
        safety = migration.keycloak_token_safety(export, self.T0, 2, self.T0 + 4000)
        # A revocation recorded under an older, longer lifespan dominates the
        # current 300 s setting.
        self.assertEqual(safety["deadline"], self.T0 + 4000 + 60)
        self.assertEqual(safety["configuredAccessTokenBoundSeconds"], 300)
        self.assertEqual(safety["revokedTokenCount"], 2)
        none = migration.keycloak_token_safety(export, self.T0, 0, 0)
        self.assertEqual(none["deadline"], self.T0 + 60)
        expired = migration.keycloak_token_safety(export, self.T0, 1, self.T0 - 5)
        self.assertEqual(expired["deadline"], self.T0 + 60)
        self.assertFalse(safety["valuesReported"])

    def test_lifespan_overrides_and_issuance_modes(self):
        bound = migration.keycloak_access_token_bound
        base = {"accessTokenLifespan": 300, "accessTokenLifespanForImplicitFlow": 900,
                "ssoSessionMaxLifespan": 36000, "ssoSessionMaxLifespanRememberMe": 72000}
        self.assertEqual(bound({**base, "clients": [{"implicitFlowEnabled": True}]}), 900)
        self.assertEqual(bound({**base, "clients": [
            {"attributes": {"access.token.lifespan": "1800"}}]}), 1800)
        self.assertEqual(bound({**base, "clients": [
            {"attributes": {"access.token.lifespan": " "}}]}), 300)
        # -1 means "until the SSO session maximum", remember-me aware.
        self.assertEqual(bound({**base, "clients": [
            {"attributes": {"access.token.lifespan": "-1"}}]}), 72000)
        with self.assertRaisesRegex(migration.MigrationBlocked, "unbounded"):
            bound({**base, "ssoSessionMaxLifespan": 0, "ssoSessionMaxLifespanRememberMe": 0,
                   "clients": [{"attributes": {"access.token.lifespan": "-1"}}]})
        for override in ("-5", "1e3", 60):
            with self.subTest(override=override), \
                    self.assertRaisesRegex(migration.MigrationBlocked, "ambiguous"):
                bound({**base, "clients": [{"attributes": {"access.token.lifespan": override}}]})

    def test_missing_or_ambiguous_validity_evidence_fails_closed(self):
        with self.assertRaisesRegex(migration.MigrationBlocked, "missing or ambiguous"):
            migration.keycloak_token_safety(
                self.export_dir(accessTokenLifespan=None), self.T0, 0, 0)
        with self.assertRaisesRegex(migration.MigrationBlocked, "implicit-flow"):
            migration.keycloak_token_safety(
                self.export_dir(clients=[{"implicitFlowEnabled": True}]), self.T0, 0, 0)
        with self.assertRaisesRegex(migration.MigrationBlocked, "inconsistent"):
            migration.keycloak_token_safety(self.export_dir(), self.T0, 0, self.T0)
        with self.assertRaisesRegex(migration.MigrationBlocked, "verified end"):
            migration.keycloak_token_safety(self.export_dir(), 0, 0, 0)
        empty = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, empty, True)
        with self.assertRaisesRegex(migration.MigrationBlocked, "realms are missing"):
            migration.keycloak_token_safety(empty, self.T0, 0, 0)

    def test_revocation_state_is_read_offline_with_the_exact_image(self):
        seen = []

        def run(command, **kwargs):
            seen.append(command)
            return SimpleNamespace(returncode=0, stdout=b"N\nDEVLOG_REVOKED=3:1900000300\n")

        with mock.patch.object(migration.subprocess, "run", side_effect=run):
            self.assertEqual(
                migration.read_source_revoked_tokens(Path("/dev/shm/x"), "sha256:" + "a" * 64),
                (3, 1_900_000_300))
        command = seen[0]
        self.assertEqual(command[command.index("--network") + 1], "none")
        self.assertIn("sha256:" + "a" * 64, command)
        for stdout, code in ((b"DEVLOG_REVOKED=x\n", 0), (b"", 0),
                             (b"DEVLOG_REVOKED=1:2\n", 1),
                             (b"DEVLOG_REVOKED=1:2\nDEVLOG_REVOKED=1:3\n", 0)):
            with self.subTest(stdout=stdout, code=code), mock.patch.object(
                    migration.subprocess, "run",
                    return_value=SimpleNamespace(returncode=code, stdout=stdout)):
                with self.assertRaisesRegex(migration.MigrationBlocked, "cannot be read"):
                    migration.read_source_revoked_tokens(Path("/dev/shm/x"), "img")

    def test_deliverable_action_tokens_fail_closed(self):
        export = self.export_dir(smtpServer={"host": "smtp.example.test", "from": "a@b.test"})
        with self.assertRaisesRegex(migration.MigrationBlocked, "action tokens.*rotation"):
            migration.keycloak_token_safety(export, self.T0, 0, 0)

    def journaled(self, deadline: int) -> tuple[Path, dict]:
        target, digest = make_target(self)
        record = migration.new_operation_record(target, FINGERPRINT, str(uuid.uuid4()), digest)
        sha = migration.write_evidence(target, record["operationId"],
                                       "keycloak-token-safety.json", {"deadline": deadline})
        for stage in ("SOURCE_STOPPED", "BACKUP_VERIFIED", "RESTORE_POSSIBLE",
                      "SOURCE_RESTORED", "KEYCLOAK_EXPORT_POSSIBLE", "KEYCLOAK_EXPORTED"):
            evidence = {"SOURCE_STOPPED": {"sourceStoppedAt": self.T0},
                        "KEYCLOAK_EXPORTED": {"tokenSafetyDeadline": deadline,
                                              "tokenSafetyEvidenceSha256": sha}}.get(stage)
            migration.advance_operation_record(target, record, stage, evidence=evidence)
        return target, record

    def test_startup_refused_before_deadline_and_allowed_after(self):
        target, record = self.journaled(self.T0 + 600)
        before = (target / migration.OPERATION_RECORD_NAME).read_bytes()
        with self.assertRaisesRegex(migration.TokenSafetyHold, "held until .*resume with start-target"):
            migration.require_token_safety(target, record, now=self.T0 + 599)
        self.assertEqual((target / migration.OPERATION_RECORD_NAME).read_bytes(), before)
        evidence = migration.require_token_safety(target, record, now=self.T0 + 600)
        self.assertEqual(evidence["deadline"], self.T0 + 600)

    def test_missing_or_tampered_deadline_evidence_blocks(self):
        target, digest = make_target(self)
        record = migration.new_operation_record(target, FINGERPRINT, str(uuid.uuid4()), digest)
        with self.assertRaisesRegex(migration.MigrationBlocked, "lacks the Keycloak token-safety"):
            migration.require_token_safety(target, record, now=self.T0 * 2)
        target, record = self.journaled(self.T0 + 10)
        path = target / migration.EVIDENCE_DIRECTORY / record["operationId"] / "keycloak-token-safety.json"
        path.write_text(json.dumps({"deadline": self.T0}) + "\n")
        with self.assertRaisesRegex(migration.MigrationBlocked, "does not match the journal"):
            migration.require_token_safety(target, record, now=self.T0 * 2)

    def test_deadline_survives_restart_and_interruption_and_is_write_once(self):
        target, record = self.journaled(self.T0 + 600)
        reread = migration.read_operation_record(target)          # fresh process view
        self.assertEqual(reread["tokenSafetyDeadline"], self.T0 + 600)
        migration.mark_operation_uncertain(target, reread, "INTERRUPTED")
        self.assertEqual(migration.read_operation_record(target)["tokenSafetyDeadline"],
                         self.T0 + 600)
        target2, record2 = self.journaled(self.T0 + 5)
        with self.assertRaisesRegex(migration.MigrationBlocked, "cannot be written at this stage"):
            migration.advance_operation_record(
                target2, record2, "KEYCLOAK_IMPORT_POSSIBLE",
                evidence={"tokenSafetyDeadline": self.T0})
        target3, digest3 = make_target(self)
        record3 = migration.new_operation_record(target3, FINGERPRINT, str(uuid.uuid4()), digest3)
        with self.assertRaisesRegex(migration.MigrationBlocked, "cannot be written at this stage"):
            migration.advance_operation_record(
                target3, record3, "SOURCE_STOPPED", evidence={"tokenSafetyDeadline": 1})

    def test_compose_guard_refuses_target_start_before_deadline(self):
        import importlib.util
        target, record = self.journaled(self.T0 + 600)
        key_sha = migration.write_evidence(
            target, record["operationId"], "keycloak-key-replacement.json",
            {"result": "IMPORTED_REALM_KEYS_DISABLED", "allImportedProvidersDisabled": True})
        for stage, kwargs in (("KEYCLOAK_IMPORT_POSSIBLE", {}),
                              ("KEYCLOAK_IMPORTED",
                               {"evidence": {"keycloakKeyReplacementSha256": key_sha}}),
                              ("FLYWAY_POSSIBLE", {"migration": "POSSIBLE"}),
                              ("TARGET_START_POSSIBLE", {})):
            migration.advance_operation_record(target, record, stage, **kwargs)
        spec = importlib.util.spec_from_file_location("maintenance_guard_test", target / "maintenance.py")
        maintenance = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(maintenance)
        self.assertEqual(maintenance.read_historical_record(target)["tokenSafetyDeadline"],
                         self.T0 + 600)
        fd = maintenance.acquire(target)
        self.addCleanup(os.close, fd)
        argv = ["maintenance.py", "compose-guard", str(target), "--fd", str(fd),
                "--compose-command", "up"]
        guards = (
            mock.patch.object(sys, "argv", argv),
            mock.patch.object(maintenance, "lock_owner_pid", return_value=os.getpid()),
            mock.patch.object(maintenance, "is_historical_manager", return_value=True),
            mock.patch.object(maintenance, "is_ancestor", return_value=True),
            mock.patch.dict(os.environ, {"DEVLOG_RECOVERY_SAFE_MODE": "true"}),
        )
        with guards[0], guards[1], guards[2], guards[3], guards[4]:
            with mock.patch.object(maintenance.time, "time", return_value=self.T0 + 599):
                with self.assertRaisesRegex(maintenance.MaintenanceError, "blocks Compose changes"):
                    maintenance.main()
            with mock.patch.object(maintenance.time, "time", return_value=self.T0 + 600):
                maintenance.main()
            journal = json.loads((target / migration.OPERATION_RECORD_NAME).read_text())
            journal.pop("keycloakKeyReplacementSha256")
            (target / migration.OPERATION_RECORD_NAME).write_text(json.dumps(journal))
            with mock.patch.object(maintenance.time, "time", return_value=self.T0 + 600):
                with self.assertRaisesRegex(maintenance.MaintenanceError, "blocks Compose changes"):
                    maintenance.main()


class BootstrapSecretFileContractTest(unittest.TestCase):
    """Producer-consumer contract: bootstrap.sh secret files and the migration reader/writer."""

    HEX_NAMES = ("postgres-bootstrap", "devlog-db", "keycloak-db",
                 "keycloak-admin", "devlog-service-auth")

    def generate_with_bootstrap(self, root: Path) -> None:
        """Run bootstrap.sh's own secret-generation loop, extracted verbatim."""
        source = (Path(__file__).resolve().parent / "bootstrap.sh").read_text(encoding="utf-8")
        match = re.search(r"^    for name in postgres-bootstrap .*?^    done$", source,
                          re.MULTILINE | re.DOTALL)
        self.assertIsNotNone(match, "bootstrap.sh no longer contains the secret generation loop")
        script = "set -euo pipefail\nroot=\"$1\"\n" + match.group(0) + "\n"
        subprocess.run(["bash", "-c", script, "bootstrap-secrets", str(root)], check=True)

    def write_secret(self, root: Path, name: str, content: str) -> None:
        path = root / "secrets" / name
        path.write_text(content)
        path.chmod(0o600)

    def make_root(self, temporary: str) -> Path:
        root = Path(temporary) / "install"
        (root / "secrets").mkdir(parents=True, mode=0o700)
        return root

    def test_reader_accepts_bootstrap_generated_secret_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = self.make_root(temporary)
            self.generate_with_bootstrap(root)
            for name in self.HEX_NAMES:
                raw = (root / "secrets" / name).read_bytes()
                self.assertEqual(len(raw), 65, name)
                self.assertEqual(raw[-1:], b"\n", name)
                value = migration._read_installation_secret(root, name)
                self.assertRegex(value, r"^[0-9a-f]{64}$", name)
            key = migration._read_installation_secret(root, "devlog-credential-encryption")
            self.assertRegex(key, r"^[A-Za-z0-9+/]{43}=$")

    def test_reader_accepts_unterminated_form_already_written_by_reconcile(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = self.make_root(temporary)
            self.write_secret(root, "devlog-db", "b" * 64)
            self.assertEqual(migration._read_installation_secret(root, "devlog-db"), "b" * 64)

    def test_reader_rejects_extra_or_embedded_line_breaks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = self.make_root(temporary)
            for content in ("c" * 64 + "\n\n", "c" * 32 + "\n" + "c" * 32 + "\n", "c" * 64 + "\r\n", "\n"):
                self.write_secret(root, "devlog-db", content)
                with self.assertRaisesRegex(migration.MigrationBlocked, "invalid format"):
                    migration._read_installation_secret(root, "devlog-db")

    def test_reconcile_writer_emits_the_bootstrap_canonical_form(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = self.make_root(temporary)
            self.generate_with_bootstrap(root)
            replacement = b"d" * 64
            migration._replace_installation_secret(root, "devlog-db", replacement)
            raw = (root / "secrets" / "devlog-db").read_bytes()
            self.assertEqual(raw, replacement + b"\n")
            self.assertEqual(migration._read_installation_secret(root, "devlog-db"), "d" * 64)

    def test_writer_refuses_values_outside_the_file_contract(self):
        with self.assertRaises(migration.MigrationBlocked):
            migration._canonical_secret_file_bytes(b"abc\ndef")
        with self.assertRaises(migration.MigrationBlocked):
            migration._canonical_secret_file_bytes(b"")
