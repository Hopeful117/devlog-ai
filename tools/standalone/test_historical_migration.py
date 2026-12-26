import base64
import hashlib
import io
import json
import re
from pathlib import Path
import shutil
import contextlib
import sys
import stat
from types import SimpleNamespace
import subprocess
import tempfile
import tarfile
import unittest
from unittest import mock
import uuid
import zlib
from contextlib import contextmanager

import historical_migration as migration


def write_prepared_network(root: Path, installation_id: str) -> None:
    record = {
        "installationId": installation_id,
        "state": "EMPTY_STORAGE_PREPARED",
        "network": {
            "name": f"{installation_id}_default",
            "id": "n" * 64,
            "internal": True,
            "subnet": "10.253.240.0/28",
        },
        "volumes": {},
    }
    (root / ".target-preparation.json").write_text(json.dumps(record) + "\n")


class HistoricalInventoryTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.config_root = Path(temporary.name)
        self.compose = self.config_root / "compose.yaml"
        self.env = self.config_root / ".env"
        self.compose.write_text("services: {}\n")
        self.env.write_text("TOKEN=must-not-be-read-or-returned\n")

    def test_operation_journal_is_private_monotonic_and_blocks_unresolved_work(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / ".project").write_text("devlog-0123456789abcdef\n")
            (root / ".project").chmod(0o600)
            record = migration.new_operation_record(
                root, "a" * 64, "12345678-1234-4234-8234-123456789abc",
                "b" * 64,
            )
            path = root / migration.OPERATION_RECORD_NAME
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(migration.read_operation_record(root), record)
            with self.assertRaisesRegex(migration.MigrationBlocked, "unresolved historical operation"):
                migration.new_operation_record(
                    root, "a" * 64, record["backupSetId"], "b" * 64,
                )
            with self.assertRaisesRegex(migration.MigrationBlocked, "cannot be skipped"):
                migration.advance_operation_record(root, record, "BACKUP_VERIFIED")
            for stage in (
                "SOURCE_STOPPED", "BACKUP_VERIFIED", "RESTORE_POSSIBLE",
                "SOURCE_RESTORED", "KEYCLOAK_EXPORT_POSSIBLE", "KEYCLOAK_EXPORTED",
                "KEYCLOAK_IMPORT_POSSIBLE", "KEYCLOAK_IMPORTED",
            ):
                migration.advance_operation_record(root, record, stage)
            with self.assertRaisesRegex(migration.MigrationBlocked, "before execution"):
                migration.advance_operation_record(root, record, "FLYWAY_POSSIBLE")
            migration.advance_operation_record(
                root, record, "FLYWAY_POSSIBLE", migration="POSSIBLE",
                write_boundary="RESTORED_SOURCE_DATA",
            )
            migration.mark_operation_uncertain(root, record, "INTERRUPTED")
            self.assertEqual(record["outcome"], "INTERRUPTED")
            self.assertEqual(record["migration"], "UNKNOWN")
            with self.assertRaisesRegex(migration.MigrationBlocked, "requires read-only reconciliation"):
                migration.new_operation_record(
                    root, "a" * 64, record["backupSetId"], "b" * 64,
                )

    def test_operation_journal_rejects_bad_backup_identity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / ".project").write_text("devlog-0123456789abcdef\n")
            record = {
                "recordVersion": 1,
                "operationId": "1" * 32,
                "targetInstallationId": "devlog-0123456789abcdef",
                "sourceFingerprint": "a" * 64,
                "backupSetId": "not-a-uuid" + "0" * 26,
                "targetManifestSha256": "b" * 64,
                "lastProvenStage": "AUTHORIZED",
                "migration": "NOT_ATTEMPTED",
                "writeBoundary": "NONE",
                "outcome": "IN_PROGRESS",
            }
            with self.assertRaises(migration.MigrationBlocked):
                migration.write_operation_record(root, record)

    def test_read_only_operation_inspection_preserves_unresolved_journal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / ".project").write_text("devlog-0123456789abcdef\n")
            record = migration.new_operation_record(
                root, "a" * 64, str(uuid.uuid4()), "b" * 64,
            )
            before = (root / migration.OPERATION_RECORD_NAME).read_bytes()
            report = migration.inspect_operation(root)
            after = (root / migration.OPERATION_RECORD_NAME).read_bytes()
            self.assertEqual(before, after)
            self.assertEqual(report["result"], "OPERATOR_RECONCILIATION_REQUIRED")
            self.assertEqual(report["lastProvenStage"], "AUTHORIZED")
            self.assertFalse(report["mutated"])
            self.assertFalse(report["retryOrRollbackAuthorized"])

    def test_journal_records_flyway_before_recovery_safe_core_start(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / ".project").write_text("devlog-0123456789abcdef\n")
            record = migration.new_operation_record(
                root, "a" * 64, str(uuid.uuid4()), "b" * 64,
            )
            for stage in (
                "SOURCE_STOPPED", "BACKUP_VERIFIED", "RESTORE_POSSIBLE",
                "SOURCE_RESTORED", "KEYCLOAK_EXPORT_POSSIBLE", "KEYCLOAK_EXPORTED",
                "KEYCLOAK_IMPORT_POSSIBLE", "KEYCLOAK_IMPORTED",
            ):
                migration.advance_operation_record(root, record, stage)
            migration.advance_operation_record(
                root, record, "FLYWAY_POSSIBLE", migration="POSSIBLE",
                write_boundary="RESTORED_SOURCE_DATA",
            )
            migration.advance_operation_record(root, record, "TARGET_START_POSSIBLE")
            migration.advance_operation_record(root, record, "TARGET_STARTED")
            self.assertEqual(record["migration"], "POSSIBLE")
            migration.advance_operation_record(
                root, record, "FLYWAY_VERIFIED", migration="SUCCEEDED",
            )
            self.assertEqual(record["lastProvenStage"], "FLYWAY_VERIFIED")
            self.assertEqual(record["migration"], "SUCCEEDED")

    def test_controlled_start_records_flyway_boundary_and_excludes_frontend(self):
        target = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, target, True)
        target.chmod(0o700)
        installation_id = "devlog-0123456789abcdef"
        (target / ".project").write_text(installation_id + "\n")
        write_prepared_network(target, installation_id)
        (target / ".env").write_text("")
        compose_script = target / "compose.sh"
        compose_script.write_text("#!/bin/sh\n")
        compose_script.chmod(0o700)
        shutil.copyfile(
            Path(migration.__file__).with_name("maintenance.py"),
            target / "maintenance.py",
        )
        manifest = {
            "artifacts": {"images": {
                "core": "example/core@sha256:" + "1" * 64,
                "ai-engine": "example/ai@sha256:" + "2" * 64,
                "frontend": "example/front@sha256:" + "3" * 64,
            }},
            "infrastructure": {"images": {
                "postgres": {"image": "example/postgres@sha256:" + "4" * 64},
                "keycloak": {"image": "example/keycloak@sha256:" + "5" * 64},
            }},
        }
        encoded = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
        digest = hashlib.sha256(encoded).hexdigest()
        release = target / "releases" / digest
        release.mkdir(parents=True)
        (release / "release-manifest.json").write_bytes(encoded)
        (release / "compose.yaml").write_text(
            "services:\n  postgres:\n    restart: unless-stopped\n",
        )
        (release / "compose-maintenance.yaml").write_text(
            "services:\n  postgres:\n    restart: \"no\"\n",
        )
        (release / "compose.yaml").chmod(0o600)
        (release / "compose-maintenance.yaml").chmod(0o600)
        (target / ".active-release").write_text(digest + "\n")
        record = migration.new_operation_record(
            target, "a" * 64, str(uuid.uuid4()), digest,
        )
        safety_sha = migration.write_evidence(
            target, record["operationId"], "keycloak-token-safety.json", {"deadline": 1000},
        )
        key_sha = migration.write_evidence(
            target, record["operationId"], "keycloak-key-replacement.json",
            {"result": "IMPORTED_REALM_KEYS_DISABLED", "allImportedProvidersDisabled": True},
        )
        stage_evidence = {
            "SOURCE_STOPPED": {"sourceStoppedAt": 900},
            "KEYCLOAK_EXPORTED": {"tokenSafetyDeadline": 1000,
                                  "tokenSafetyEvidenceSha256": safety_sha},
            "KEYCLOAK_IMPORTED": {"keycloakKeyReplacementSha256": key_sha},
        }
        for stage in (
            "SOURCE_STOPPED", "BACKUP_VERIFIED", "RESTORE_POSSIBLE",
            "SOURCE_RESTORED", "KEYCLOAK_EXPORT_POSSIBLE", "KEYCLOAK_EXPORTED",
            "KEYCLOAK_IMPORT_POSSIBLE", "KEYCLOAK_IMPORTED",
        ):
            migration.advance_operation_record(target, record, stage,
                                               evidence=stage_evidence.get(stage))
        migration.write_evidence(target, record["operationId"], "source-descriptor.json", {})
        migration.write_evidence(target, record["operationId"], "pre-migration-flyway.json",
                                 {"forwardVersions": ["106"]})
        commands = []
        source_guards = mock.patch.multiple(
            migration, validate_descriptor=mock.DEFAULT, collect_descriptor=mock.DEFAULT,
            verify_stopped=mock.DEFAULT, verify_no_external_mount_users=mock.DEFAULT,
            running_container_inspect=mock.DEFAULT,
        )

        def fake_run(command, **kwargs):
            commands.append((command, kwargs))
            if command[:3] == ["docker", "image", "inspect"]:
                return SimpleNamespace(
                    returncode=0, stdout=json.dumps([command[-1]]).encode(),
                )
            if command[:3] == ["docker", "container", "ls"]:
                return SimpleNamespace(returncode=0, stdout=b"postgres-id\n")
            if command[:3] == ["docker", "container", "inspect"]:
                return SimpleNamespace(returncode=0, stdout=json.dumps([{
                    "State": {"Running": True},
                    "Config": {"Labels": {"com.docker.compose.service": "postgres"}},
                }]).encode())
            if command[0] == str(compose_script):
                return SimpleNamespace(returncode=0, stdout=b"")
            return SimpleNamespace(returncode=1, stdout=b"")

        with (mock.patch.object(migration.subprocess, "run", side_effect=fake_run),
              source_guards as guards,
              mock.patch.object(migration, "_memory_available_bytes", return_value=1024**3)):
            # Tampered key-replacement evidence: refused before anything starts.
            key_path = (target / migration.EVIDENCE_DIRECTORY / record["operationId"]
                        / "keycloak-key-replacement.json")
            original = key_path.read_bytes()
            key_path.write_text(json.dumps({"result": "IMPORTED_REALM_KEYS_DISABLED",
                                            "allImportedProvidersDisabled": False}) + "\n")
            with mock.patch.object(migration.time, "time", return_value=2000):
                with self.assertRaisesRegex(migration.MigrationBlocked, "key replacement evidence"):
                    migration.start_historical_target(target, record["operationId"])
            key_path.write_bytes(original)
            self.assertEqual(migration.read_operation_record(target)["lastProvenStage"],
                             "KEYCLOAK_IMPORTED")
            self.assertFalse(any(c[0] == str(compose_script) for c, _ in commands))
            # Before the journaled Keycloak token-safety deadline: refused,
            # nothing started, journal unchanged and resumable.
            with mock.patch.object(migration.time, "time", return_value=999):
                with self.assertRaisesRegex(migration.TokenSafetyHold, "held until"):
                    migration.start_historical_target(target, record["operationId"])
            held = migration.read_operation_record(target)
            self.assertEqual((held["lastProvenStage"], held["outcome"]),
                             ("KEYCLOAK_IMPORTED", "IN_PROGRESS"))
            self.assertFalse(any(c[0] == str(compose_script) for c, _ in commands))
            with self.assertRaisesRegex(migration.MigrationBlocked, "memory headroom"):
                migration.start_historical_target(target, record["operationId"])
            self.assertEqual(migration.read_operation_record(target)["lastProvenStage"],
                             "KEYCLOAK_IMPORTED")
            guards["verify_stopped"].side_effect = migration.MigrationBlocked(
                "all historical source services must be stopped before capture")
            with self.assertRaisesRegex(migration.MigrationBlocked, "must be stopped"):
                migration.start_historical_target(target, record["operationId"])
            self.assertEqual(migration.read_operation_record(target)["migration"],
                             "NOT_ATTEMPTED")
        self.assertFalse(any(call[0][0] == str(compose_script) for call in commands))
        running = {"postgres", "keycloak", "ai-engine", "frontend", "core"}
        with (mock.patch.object(migration.subprocess, "run", side_effect=fake_run),
              source_guards,
              mock.patch.object(migration, "_memory_available_bytes", return_value=8 * 1024**3),
              mock.patch.object(migration, "_target_running_states",
                                return_value={name: name in running for name in running}),
              mock.patch.object(migration, "_prepared_network_id", return_value="n" * 64),
              mock.patch.object(migration, "verify_recovery_network") as network_check,
              mock.patch.object(migration, "verify_recovery_frontend_isolation",
                                return_value=[]) as frontend_check):
            report = migration.start_historical_target(target, record["operationId"])
        network_check.assert_called_with(
            record["targetInstallationId"], "n" * 64,
            expected_subnet="10.253.240.0/28",
        )
        frontend_check.assert_called_once_with(record["targetInstallationId"])
        self.assertEqual(report["result"], "RECOVERY_SAFE_TARGET_STARTED")
        self.assertTrue(report["frontendStarted"])
        self.assertEqual(report["frontendPublishedPorts"], [])
        self.assertEqual(migration.read_operation_record(target)["lastProvenStage"],
                         "TARGET_STARTED")
        compose_calls = [call for call in commands if call[0][0] == str(compose_script)]
        self.assertEqual(len(compose_calls), 2)
        self.assertIn("--wait", compose_calls[0][0])
        self.assertNotIn("core", compose_calls[0][0])
        self.assertIn("frontend", compose_calls[1][0])
        self.assertIn("core", compose_calls[1][0])
        compose_call = compose_calls[1]
        self.assertIn("--pull", compose_call[0])
        self.assertEqual(compose_call[1]["env"]["DEVLOG_RECOVERY_SAFE_MODE"], "true")
        self.assertEqual(
            compose_call[1]["env"]["DEVLOG_MAINTENANCE_FD"],
            str(compose_call[1]["pass_fds"][0]),
        )

    def test_flyway_checksums_match_line_normalized_crc_and_validate_versions_through_v111(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            sql = root / "V1__fixture.sql"
            sql.write_bytes(b"\xef\xbb\xbfSELECT 1;\r\nSELECT 2;\r\n")
            expected = zlib.crc32(b"SELECT 1;")
            expected = zlib.crc32(b"SELECT 2;", expected)
            expected = expected if expected < 0x80000000 else expected - 0x100000000
            self.assertEqual(migration.flyway_sql_checksum(sql), expected)

        migrations = migration.flyway_migration_inventory(
            Path(migration.__file__).resolve().parents[2]
            / "backend/src/main/resources/db/migration",
        )
        self.assertEqual(len(migrations), 114)
        self.assertIn("114", migrations)
        self.assertIn("113", migrations)
        self.assertIn("106", migrations)
        self.assertIn("107", migrations)
        self.assertIn("108", migrations)
        self.assertIn("109", migrations)
        self.assertIn("110", migrations)
        rows = [
            {"version": version, "checksum": checksum, "type": "SQL", "success": True}
            for version, checksum in migrations.items()
            if int(version) <= 105
        ]
        result = migration.validate_flyway_history(rows, (
            Path(migration.__file__).resolve().parents[2]
            / "backend/src/main/resources/db/migration"
        ))
        self.assertEqual(result["latestVersion"], "105")
        self.assertEqual(result["migrationCount"], 105)
        self.assertFalse(result["v106Applied"])
        rows[-1]["checksum"] += 1
        with self.assertRaisesRegex(migration.MigrationBlocked, "differs"):
            migration.validate_flyway_history(rows, (
                Path(migration.__file__).resolve().parents[2]
                / "backend/src/main/resources/db/migration"
            ))

    def test_flyway_history_can_be_validated_at_v108(self):
        migrations = migration.flyway_migration_inventory(
            Path(migration.__file__).resolve().parents[2]
            / "backend/src/main/resources/db/migration",
        )
        v108_migrations = {
            version: checksum for version, checksum in migrations.items() if int(version) <= 108
        }
        rows = [
            {"version": version, "checksum": checksum, "type": "SQL", "success": True}
            for version, checksum in v108_migrations.items()
        ]
        result = migration.validate_flyway_history(
            rows, v108_migrations, expected_latest="108",
        )
        self.assertEqual(result["latestVersion"], "108")
        self.assertEqual(result["migrationCount"], 108)
        self.assertTrue(result["v106Applied"])

    def test_v107_v108_history_and_additive_tables_are_supported(self):
        migrations = {
            "1": 11, "105": 15, "106": 16, "107": 17, "108": 18,
        }
        history = [
            {"version": version, "checksum": checksum, "type": "SQL", "success": True}
            for version, checksum in migrations.items()
        ]
        result = migration.validate_flyway_history(
            history, migrations, expected_latest="108",
        )
        self.assertEqual(result["latestVersion"], "108")
        self.assertEqual(result["migrationCount"], 5)

        original = {"rows": 2, "digest": "original"}
        history_before = {"rows": 105, "digest": "history-before"}
        before = {
            "tables": {
                "public.projects": original,
                "public.flyway_schema_history": history_before,
            },
            "extensions": ["vector"],
        }
        added = {
            "public.standalone_first_project": {"rows": 0, "digest": "empty"},
            "public.project_owner_recoveries": {"rows": 0, "digest": "empty"},
            "public.project_owner_recovery_changes": {"rows": 0, "digest": "empty"},
            "public.project_ownership_grants": {"rows": 0, "digest": "empty"},
            "public.project_ownership_grant_changes": {"rows": 0, "digest": "empty"},
        }
        after = {
            "tables": {
                **before["tables"],
                "public.flyway_schema_history": {"rows": 108, "digest": "history-after"},
                **added,
            },
            "extensions": ["vector"],
        }
        comparison = migration.compare_logical_inventories(
            before, after, ["106", "107", "108"],
        )
        self.assertEqual(comparison["result"], "LOGICAL_DATA_PRESERVED")
        self.assertEqual(set(comparison["addedEmptyTables"]), set(added))

        after["tables"]["public.project_ownership_grants"]["rows"] = 1
        with self.assertRaisesRegex(migration.MigrationBlocked, "differs"):
            migration.compare_logical_inventories(
                before, after, ["106", "107", "108"],
            )

        after["tables"]["public.project_ownership_grants"]["rows"] = 0
        after["tables"]["public.unapproved_table"] = {"rows": 0, "digest": "empty"}
        with self.assertRaisesRegex(migration.MigrationBlocked, "differs"):
            migration.compare_logical_inventories(
                before, after, ["106", "107", "108"],
            )

    def containers(self):
        services = ("backend", "ai-engine", "frontend", "postgres", "keycloak")
        result = []
        for index, service in enumerate(services, start=1):
            result.append({
                "Id": f"{index:064x}",
                "Name": f"/devlog-{service}",
                "Image": f"sha256:{index:064x}",
                "Config": {
                    "Image": f"example/{service}:local",
                    "Env": ({
                        "backend": [
                            "DB_USERNAME=devlog",
                            "DB_PASSWORD=" + "d" * 64,
                            "DEVLOG_SERVICE_AUTH_SECRET=" + "a" * 64,
                            "KEYCLOAK_ISSUER_URI="
                            "http://devlog.localhost:18084/realms/devlog",
                            "AI_ENGINE_PUBLIC_BASE_URL=",
                        ],
                        "ai-engine": [
                            "DEVLOG_CREDENTIAL_ENCRYPTION_KEY="
                            + base64.b64encode(b"k" * 32).decode(),
                            "DEVLOG_SERVICE_AUTH_SECRET=" + "a" * 64,
                        ],
                        "postgres": [
                            "POSTGRES_USER=devlog",
                            "POSTGRES_PASSWORD=" + "p" * 64,
                        ],
                    }.get(service, [])),
                    "Labels": {
                        "com.docker.compose.project": "devlog-ai",
                        "com.docker.compose.service": service,
                        "com.docker.compose.project.working_dir": str(self.config_root),
                        "com.docker.compose.project.config_files": str(self.compose),
                        "com.docker.compose.project.environment_file": str(self.env),
                    },
                },
                "State": {"Status": "running"},
                "HostConfig": {
                    "RestartPolicy": {"Name": "unless-stopped"},
                    "PortBindings": {"8080/tcp": [{"HostIp": "", "HostPort": "18080"}]},
                },
                "Mounts": ([{
                    "Type": "volume", "Name": "devlog-ai_devlog-keycloak",
                    "Source": "/var/lib/docker/volumes/keycloak/_data",
                    "Destination": "/opt/keycloak/data", "RW": True,
                }] if service == "keycloak" else [{
                    "Type": "volume", "Name": f"devlog-ai_{service}-data",
                    "Source": f"/var/lib/docker/volumes/{service}/_data",
                    "Destination": {
                        "postgres": "/var/lib/postgresql/data",
                        "ai-engine": "/data",
                        "backend": "/var/lib/devlog-ai/workspaces",
                        "frontend": "/data",
                    }[service], "RW": True,
                }]),
                "NetworkSettings": {"Ports": {
                    "8080/tcp": [{"HostIp": "0.0.0.0", "HostPort": "18080"}],
                }},
            })
        return result

    def test_fingerprint_uses_declared_ports_so_stopping_keeps_identity(self):
        running = migration.descriptor_from_inspect(self.containers())
        stopped_rows = self.containers()
        for row in stopped_rows:
            row["State"] = {"Status": "exited"}
            row["NetworkSettings"] = {"Ports": {}}
        stopped = migration.descriptor_from_inspect(stopped_rows)
        self.assertEqual(running["sourceFingerprint"], stopped["sourceFingerprint"])
        migration.verify_stopped(running, stopped)
        changed = self.containers()
        changed[0]["HostConfig"]["PortBindings"]["8080/tcp"][0]["HostPort"] = "18099"
        self.assertNotEqual(
            migration.descriptor_from_inspect(changed)["sourceFingerprint"],
            running["sourceFingerprint"],
        )

    def test_inventory_preserves_historical_identity_without_claiming_release(self):
        containers = self.containers()
        # The assessed Keycloak store is in its container writable layer.
        containers[-1]["Mounts"] = []
        descriptor = migration.descriptor_from_inspect(containers)
        self.assertEqual(descriptor["sourceReleaseIdentity"], None)
        self.assertEqual(
            descriptor["components"]["keycloak"]["keycloakDataStorage"],
            "CONTAINER_WRITABLE_LAYER",
        )
        self.assertRegex(descriptor["sourceFingerprint"], r"^[0-9a-f]{64}$")
        encoded = json.dumps(descriptor)
        self.assertNotIn("must-not-be-read-or-returned", encoded)
        self.assertEqual(
            descriptor["components"]["backend"]["environmentFiles"][0]["sha256"],
            hashlib.sha256(self.env.read_bytes()).hexdigest(),
        )

    def test_historical_secret_mapping_preserves_exact_values_without_reporting_them(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            secrets = root / "secrets"
            secrets.mkdir(mode=0o700)
            (root / ".env").write_text(
                "KEYCLOAK_ISSUER_URI=http://devlog.localhost:18084/realms/devlog\n"
                "KEYCLOAK_ISSUER_ORIGIN=http://devlog.localhost:18084\n"
                "AI_ENGINE_PUBLIC_BASE_URL=\n",
            )
            (root / ".env").chmod(0o600)
            for name in (
                "devlog-db", "devlog-service-auth", "devlog-credential-encryption",
            ):
                path = secrets / name
                path.write_bytes(b"x" * 32)
                path.chmod(0o600)
            inspected = self.containers()
            report = migration.reconcile_historical_secrets(root, inspected)
            generated = (secrets / "devlog-db").read_bytes().decode("ascii")
            self.assertRegex(generated, r"[0-9a-f]{64}")
            self.assertNotEqual(generated, "d" * 64)
            self.assertEqual(
                (secrets / "devlog-service-auth").read_bytes(), ("a" * 64).encode() + b"\n",
            )
            self.assertEqual(
                (secrets / "devlog-credential-encryption").read_bytes(),
                base64.b64encode(b"k" * 32) + b"\n",
            )
            self.assertFalse(report["secretValuesReported"])
            self.assertNotIn("a" * 64, json.dumps(report))
            target_env = (root / ".env").read_text()
            self.assertIn(
                "KEYCLOAK_ISSUER_URI=http://devlog.localhost:18084/realms/devlog",
                target_env,
            )
            self.assertIn(
                "KEYCLOAK_ISSUER_ORIGIN=http://devlog.localhost:18084",
                target_env,
            )
            self.assertTrue(all(
                (secrets / name).stat().st_mode & 0o777 == 0o600
                for name in (
                    "devlog-db", "devlog-service-auth",
                    "devlog-credential-encryption",
                )
            ))

    def _mapping_root(self, temporary):
        root = Path(temporary)
        secrets = root / "secrets"
        secrets.mkdir(mode=0o700)
        (root / ".env").write_text(
            "KEYCLOAK_ISSUER_URI=http://devlog.localhost:18084/realms/devlog\n"
            "KEYCLOAK_ISSUER_ORIGIN=http://devlog.localhost:18084\n"
            "AI_ENGINE_PUBLIC_BASE_URL=\n",
        )
        (root / ".env").chmod(0o600)
        for name in ("devlog-db", "devlog-service-auth", "devlog-credential-encryption"):
            path = secrets / name
            path.write_bytes(b"x" * 32)
            path.chmod(0o600)
        return root, secrets

    def _with_env(self, service, *entries):
        inspected = self.containers()
        row = next(item for item in inspected
                   if item["Config"]["Labels"]["com.docker.compose.service"] == service)
        row["Config"]["Env"].extend(entries)
        return inspected

    def test_provider_retrieval_and_mcp_settings_are_reconciled_exactly(self):
        inspected = self._with_env(
            "ai-engine", "LLM_PROVIDER=openai", "LLM_API_KEY=sk-provider-value",
            "EMBEDDING_API_KEY=", "CHATGPT_OAUTH_ENABLED=true",
        )
        backend = next(item for item in inspected
                       if item["Config"]["Labels"]["com.docker.compose.service"] == "backend")
        backend["Config"]["Env"].extend([
            "RETRIEVAL_ADR_SEMANTIC_ENABLED=true", "KEYCLOAK_MCP_AGENT_PROJECTS=devlog-ai",
            "RETRIEVAL_EMBEDDING_MODEL=",
        ])
        with tempfile.TemporaryDirectory() as temporary:
            root, secrets = self._mapping_root(temporary)
            report = migration.reconcile_historical_secrets(root, inspected)
            target_env = (root / ".env").read_text().splitlines()
            for line in ("LLM_PROVIDER=openai", "CHATGPT_OAUTH_ENABLED=true",
                         "RETRIEVAL_ADR_SEMANTIC_ENABLED=true",
                         "KEYCLOAK_MCP_AGENT_PROJECTS=devlog-ai"):
                self.assertIn(line, target_env)
            # Empty source value with a non-empty target default keeps the
            # target default (preflight required a human disposition).
            self.assertFalse(any(line.startswith("RETRIEVAL_EMBEDDING_MODEL=")
                                 for line in target_env))
            self.assertEqual((secrets / "llm-api-key").read_bytes(), b"sk-provider-value\n")
            self.assertEqual((secrets / "llm-api-key").stat().st_mode & 0o777, 0o600)
            self.assertFalse((secrets / "embedding-api-key").exists())
            self.assertEqual(report["reconciledOptionalSecretNames"], ["llm-api-key"])
            self.assertIn("LLM_PROVIDER", report["reconciledSettingNames"])
            self.assertNotIn("sk-provider-value", json.dumps(report))
            # An exact retry is idempotent.
            migration.reconcile_historical_secrets(root, inspected)
            self.assertEqual(len([line for line in (root / ".env").read_text().splitlines()
                                  if line.startswith("LLM_PROVIDER=")]), 1)

    def test_unexpected_target_provider_secret_blocks_before_any_write(self):
        inspected = self._with_env("ai-engine", "LLM_API_KEY=")
        with tempfile.TemporaryDirectory() as temporary:
            root, secrets = self._mapping_root(temporary)
            stray = secrets / "llm-api-key"
            stray.write_bytes(b"operator-value")
            stray.chmod(0o600)
            with self.assertRaisesRegex(migration.MigrationBlocked, "already exists"):
                migration.reconcile_historical_secrets(root, inspected)
            self.assertEqual((secrets / "devlog-db").read_bytes(), b"x" * 32)
            self.assertEqual(stray.read_bytes(), b"operator-value")

    def test_unrepresentable_setting_blocks_reconciliation(self):
        inspected = self._with_env("ai-engine", "LLM_MODEL=a b")
        with tempfile.TemporaryDirectory() as temporary:
            root, secrets = self._mapping_root(temporary)
            with self.assertRaisesRegex(migration.MigrationBlocked, "not representable"):
                migration.reconcile_historical_secrets(root, inspected)
            self.assertEqual((secrets / "devlog-db").read_bytes(), b"x" * 32)

    def test_target_release_expresses_every_mapped_setting(self):
        here = Path(__file__).resolve().parent
        compose = (here / "compose.yaml").read_text(encoding="utf-8")
        compose_sh = (here / "compose.sh").read_text(encoding="utf-8")
        config_keys = {
            line.split("=", 1)[0]
            for line in (here / "config.example").read_text(encoding="utf-8").splitlines()
            if "=" in line and not line.startswith("#")
        }
        repository = here.parents[1]
        properties = (repository / "backend/src/main/resources/application.properties").read_text(
            encoding="utf-8")
        ai_config = (repository / "ai-engine/app/core/config.py").read_text(encoding="utf-8")
        for key, default in migration.TARGET_OPTIONAL_SETTING_DEFAULTS.items():
            self.assertEqual(compose.count(f"{key}: ${{{key}:-{default}}}"), 1, key)
            self.assertRegex(compose_sh, rf"(?m)^unset [^\n]*(?:\\\n[^\n]*)*\b{key}\b", key)
            # config.example is part of the signed upgrade contract.
            self.assertNotIn(key, config_keys)
            backend = re.search(rf"\${{{key}:([^}}]*)}}", properties)
            if backend is not None:
                self.assertEqual(backend.group(1), default, key)
            else:
                self.assertIn(f'"{key}"', ai_config, key)
        for key in ("LLM_MODEL", "LLM_MAX_RETRIES"):
            self.assertIn(
                f'os.getenv("{key}", "{migration.TARGET_OPTIONAL_SETTING_DEFAULTS[key]}")',
                ai_config,
            )
        for key, name in migration.TARGET_OPTIONAL_SECRETS.items():
            self.assertEqual(compose.count(f"{key}: ${{{key}:-}}"), 1, key)
            self.assertIn(f"{key}=$(read_optional_secret {name})", compose_sh)
        self.assertIn("CHATGPT_OAUTH_STORE_PATH: /data/ai-oauth.sqlite3", compose)

    def test_historical_secret_mapping_rejects_mismatched_core_ai_auth(self):
        inspected = self.containers()
        inspected[1]["Config"]["Env"][1] = "DEVLOG_SERVICE_AUTH_SECRET=" + "b" * 64
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            secrets = root / "secrets"
            secrets.mkdir(mode=0o700)
            for name in (
                "devlog-db", "devlog-service-auth", "devlog-credential-encryption",
            ):
                path = secrets / name
                path.write_bytes(b"untouched")
                path.chmod(0o600)
            with self.assertRaisesRegex(migration.MigrationBlocked, "do not match"):
                migration.reconcile_historical_secrets(root, inspected)
            self.assertEqual((secrets / "devlog-db").read_bytes(), b"untouched")

    def test_unknown_or_missing_compose_services_fail_closed(self):
        containers = self.containers()
        with self.assertRaisesRegex(migration.MigrationBlocked, "incomplete"):
            migration.descriptor_from_inspect(containers[:-1])
        containers[-1]["Config"]["Labels"]["com.docker.compose.service"] = "worker"
        with self.assertRaisesRegex(migration.MigrationBlocked, "unknown or ambiguous"):
            migration.descriptor_from_inspect(containers)

    def test_target_storage_mount_is_not_misclassified_as_historical_layer(self):
        containers = self.containers()
        descriptor = migration.descriptor_from_inspect(containers)
        with self.assertRaisesRegex(migration.MigrationBlocked, "no longer matches"):
            migration.validate_descriptor(descriptor)

    def test_fresh_restore_refuses_preexisting_keycloak_target_volume(self):
        inspected = []

        def fake_run(command, **kwargs):
            if command[:3] == ["docker", "container", "ls"]:
                return SimpleNamespace(returncode=0, stdout=b"")
            if command[:3] == ["docker", "volume", "inspect"]:
                inspected.append(command[-1])
                if command[-1].endswith("_keycloak-data"):
                    return SimpleNamespace(returncode=0, stderr=b"")
                return SimpleNamespace(returncode=1, stderr=b"Error: no such volume")
            return SimpleNamespace(returncode=1, stderr=b"unexpected")

        with mock.patch.object(migration.subprocess, "run", side_effect=fake_run):
            with self.assertRaisesRegex(migration.MigrationBlocked, "already exists"):
                migration._docker_target_volume_state("devlog-0123456789abcdef")
        self.assertIn("devlog-0123456789abcdef_keycloak-data", inspected)

    def test_fingerprint_ignores_runtime_state_but_binds_container_identity(self):
        containers = self.containers()
        containers[-1]["Mounts"] = []
        before = migration.descriptor_from_inspect(containers)
        containers[0]["State"]["Status"] = "exited"
        after = migration.descriptor_from_inspect(containers)
        self.assertEqual(before["sourceFingerprint"], after["sourceFingerprint"])
        containers[0]["Id"] = "f" * 64
        changed = migration.descriptor_from_inspect(containers)
        self.assertNotEqual(before["sourceFingerprint"], changed["sourceFingerprint"])

    def test_stopped_verification_requires_exact_identity_and_every_service_exited(self):
        containers = self.containers()
        containers[-1]["Mounts"] = []
        descriptor = migration.descriptor_from_inspect(containers)
        observed_rows = self.containers()
        for row in observed_rows:
            row["State"]["Status"] = "exited"
        observed_rows[-1]["Mounts"] = []
        observed = migration.descriptor_from_inspect(observed_rows)
        migration.verify_stopped(descriptor, observed)
        observed_rows[0]["State"]["Status"] = "running"
        with self.assertRaisesRegex(migration.MigrationBlocked, "must be stopped"):
            migration.verify_stopped(
                descriptor, migration.descriptor_from_inspect(observed_rows),
            )

    def test_running_container_must_not_share_source_volume_or_bind_mount(self):
        containers = self.containers()
        containers[-1]["Mounts"] = []
        observed = migration.descriptor_from_inspect(containers)
        external = [{
            "Id": "f" * 64,
            "Mounts": [{
                "Type": "volume",
                "Name": "devlog-ai_backend-data",
                "Source": "/var/lib/docker/volumes/backend/_data",
            }],
        }]
        with self.assertRaisesRegex(migration.MigrationBlocked, "another running container"):
            migration.verify_no_external_mount_users(observed, external)

    def test_running_container_nested_bind_mount_is_treated_as_source_access(self):
        containers = self.containers()
        containers[-1]["Mounts"] = []
        observed = migration.descriptor_from_inspect(containers)
        source = self.config_root / "shared-tree"
        source.mkdir()
        observed["components"]["backend"]["mounts"].append({
            "type": "bind", "name": "", "source": str(source),
            "destination": "/workspace", "rw": True,
        })
        external = [{
            "Id": "f" * 64,
            "Mounts": [{
                "Type": "bind",
                "Source": str(source / "nested"),
            }],
        }]
        with self.assertRaisesRegex(migration.MigrationBlocked, "another running container"):
            migration.verify_no_external_mount_users(observed, external)

    def test_descriptor_requires_private_output_and_no_overwrite(self):
        containers = self.containers()
        containers[-1]["Mounts"] = []
        descriptor = migration.descriptor_from_inspect(containers)
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "source.json"
            migration.write_descriptor(target, descriptor)
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            self.assertEqual(
                migration.read_descriptor(target)["sourceFingerprint"],
                descriptor["sourceFingerprint"],
            )
            with self.assertRaisesRegex(migration.MigrationBlocked, "already exists"):
                migration.write_descriptor(target, descriptor)

    def keycloak_export(self, root, user_id="user-id", password_hash="protected-hash"):
        root.mkdir()
        (root / "devlog-realm.json").write_text(json.dumps({
            "id": "realm-id",
            "realm": "devlog",
            "enabled": True,
            "accessTokenLifespan": 300,
            "roles": {"realm": [{"id": "role-id", "name": "PROJECT_OWNER"}]},
            "clients": [{"id": "client-id", "clientId": "devlog-core"}],
            "components": {"org.keycloak.keys.KeyProvider": [
                {"id": "rsa-id", "name": "rsa-generated", "providerId": "rsa-generated",
                 "subComponents": {}, "config": {"priority": ["100"], "privateKey": ["old-private"],
                                                 "certificate": ["old-certificate"]}},
                {"id": "hmac-id", "name": "hmac-generated-hs512", "providerId": "hmac-generated",
                 "subComponents": {}, "config": {"priority": ["100"], "algorithm": ["HS512"],
                                                 "secret": ["old-secret"], "kid": ["old-kid"]}},
            ]},
        }))
        (root / "devlog-users-0.json").write_text(json.dumps({
            "realm": "devlog",
            "users": [{
                "id": user_id,
                "username": "sample-user",
                "enabled": True,
                "email": "private@example.invalid",
                "realmRoles": ["PROJECT_OWNER"],
                "credentials": [{
                    "id": "credential-storage-id",
                    "createdDate": 100,
                    "type": "password",
                    "credentialData": json.dumps({"algorithm": "pbkdf2"}),
                    "secretData": password_hash,
                }],
            }],
        }))

    def test_keycloak_transfer_compares_ids_credentials_and_memberships_without_disclosure(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            target = root / "target"
            self.keycloak_export(source)
            self.keycloak_export(target)
            report = migration.compare_keycloak_exports(source, target)
            self.assertEqual(report["result"], "IDENTITY_INVENTORY_MATCHED")
            self.assertEqual(report["userCount"], 1)
            self.assertEqual(report["usersWithCredentials"], 1)
            rendered = json.dumps(report)
            self.assertNotIn("protected-hash", rendered)
            self.assertNotIn("private@example.invalid", rendered)

    def test_keycloak_user_page_requires_matching_realm_wrapper(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "export"
            self.keycloak_export(root)
            page = root / "devlog-users-0.json"
            page.write_text(json.dumps({
                "realm": "other-realm",
                "users": [],
            }))
            with self.assertRaisesRegex(migration.MigrationBlocked, "page is malformed"):
                migration.keycloak_export_inventory(root)

    def test_keycloak_transfer_rejects_changed_user_identity_or_credential(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            target = root / "target"
            self.keycloak_export(source)
            self.keycloak_export(target, user_id="different-user-id")
            with self.assertRaisesRegex(migration.MigrationBlocked, "inventory differs"):
                migration.compare_keycloak_exports(source, target)

    def test_keycloak_export_rejects_escaping_user_ids_and_unknown_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "export"
            self.keycloak_export(root, user_id="")
            with self.assertRaisesRegex(migration.MigrationBlocked, "stable identity"):
                migration.keycloak_export_inventory(root)
            (root / "unexpected.json").write_text("{}")
            with self.assertRaisesRegex(migration.MigrationBlocked, "unclassified"):
                migration.keycloak_export_inventory(root)

    def keycloak_semantic_pair(self, root):
        """Source/target realm shapes reduced from the 2026-12-09 26.0.8 round trip."""
        source = {
            "id": "realm-id", "realm": "devlog", "enabled": True,
            "attributes": {"frontendUrl": ""},
            "clients": [
                {"id": "c1", "clientId": "admin-cli", "protocol": "openid-connect",
                 "bearerOnly": False, "redirectUris": [], "attributes": {}},
                {"id": "c2", "clientId": "devlog-realm", "bearerOnly": True,
                 "redirectUris": [], "attributes": {}},
                {"id": "c3", "clientId": "devlog-core", "protocol": "openid-connect",
                 "bearerOnly": False, "redirectUris": ["http://localhost/*"],
                 "attributes": {"post.logout.redirect.uris": "+"},
                 "protocolMappers": [{
                     "name": "Client ID", "protocol": "openid-connect",
                     "protocolMapper": "oidc-usersessionmodel-note-mapper",
                     "config": {"id.token.claim": "true", "access.token.claim": "true"},
                 }]},
            ],
            "clientScopes": [{"name": "acr", "protocol": "openid-connect", "protocolMappers": [{
                "name": "acr loa level", "protocol": "openid-connect",
                "protocolMapper": "oidc-acr-mapper",
                "config": {"id.token.claim": "true"},
            }]}],
            "components": {migration._KEYCLOAK_REGISTRATION_POLICY: [{
                "id": "p1", "name": "Allowed Protocol Mapper Types",
                "providerId": "allowed-protocol-mappers", "subType": "anonymous",
                "config": {"allowed-protocol-mapper-types": ["b-mapper", "a-mapper"]},
            }]},
        }
        target = json.loads(json.dumps(source))
        self.materialize_keycloak_import_defaults_value(target)
        target["components"][migration._KEYCLOAK_REGISTRATION_POLICY][0]["config"][
            "allowed-protocol-mapper-types"] = ["a-mapper", "b-mapper"]
        exports = {}
        for side, realm in (("source", source), ("target", target)):
            self.keycloak_export(root / side)
            (root / side / "devlog-realm.json").write_text(json.dumps(realm))
            exports[side] = root / side
        return exports["source"], exports["target"]

    @staticmethod
    def materialize_keycloak_import_defaults_value(realm):
        attributes = realm.get("attributes", {})
        for key, value in (("clientSessionIdleTimeout", "0"), ("clientSessionMaxLifespan", "0"),
                           ("clientOfflineSessionIdleTimeout", "0"),
                           ("clientOfflineSessionMaxLifespan", "0")):
            attributes.setdefault(key, value)
        for client in realm.get("clients", []):
            if client.get("bearerOnly") is True:
                client.setdefault("protocol", "openid-connect")
            if "attributes" in client:
                client["attributes"].setdefault("post.logout.redirect.uris", "+")
            for mapper in client.get("protocolMappers", []):
                mapper["config"].setdefault("userinfo.token.claim", "true")
        for scope in realm.get("clientScopes", []):
            for mapper in scope.get("protocolMappers", []):
                mapper["config"].setdefault("userinfo.token.claim", "true")

    def materialize_keycloak_import_defaults(self, root):
        path = root / "devlog-realm.json"
        realm = json.loads(path.read_text())
        self.materialize_keycloak_import_defaults_value(realm)
        path.write_text(json.dumps(realm))

    def test_keycloak_semantic_profile_accepts_only_proven_26_0_8_defaults(self):
        with tempfile.TemporaryDirectory() as temporary:
            source, target = self.keycloak_semantic_pair(Path(temporary))
            with self.assertRaisesRegex(migration.MigrationBlocked, "post.logout.redirect.uris"):
                migration.compare_keycloak_exports(source, target)
            report = migration.compare_keycloak_exports(
                source, target, migration.KEYCLOAK_SEMANTIC_PROFILE,
            )
            self.assertEqual(report["result"], "IDENTITY_INVENTORY_MATCHED")
            applied = report["materializedDefaults"]["source"]
            self.assertEqual(applied["client.attributes.post.logout.redirect.uris"], 2)
            self.assertEqual(applied["client.protocol(bearerOnly)"], 1)
            self.assertEqual(applied["protocolMapper.config.userinfo.token.claim"], 2)
            self.assertEqual(applied["component.allowed-protocol-mappers.order"], 1)
            self.assertNotIn("protected-hash", json.dumps(report))

    def test_keycloak_semantic_profile_keeps_non_default_values_fail_closed(self):
        cases = {
            "explicit post-logout allow-list": lambda realm: realm["clients"][0][
                "attributes"].__setitem__("post.logout.redirect.uris", "https://evil.invalid/*"),
            "plus with extra post-logout URI": lambda realm: realm["clients"][0][
                "attributes"].__setitem__("post.logout.redirect.uris", "+##https://evil.invalid/*"),
            "non-default session timeout": lambda realm: realm["attributes"].__setitem__(
                "clientSessionIdleTimeout", "60"),
            "userinfo disabled": lambda realm: realm["clientScopes"][0]["protocolMappers"][0][
                "config"].__setitem__("userinfo.token.claim", "false"),
            "protocol changed on login client": lambda realm: realm["clients"][1].__setitem__(
                "protocol", "saml"),
            "mapper type removed": lambda realm: realm["components"][
                migration._KEYCLOAK_REGISTRATION_POLICY][0]["config"].__setitem__(
                "allowed-protocol-mapper-types", ["a-mapper"]),
        }
        for name, mutate in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as temporary:
                source, target = self.keycloak_semantic_pair(Path(temporary))
                realm = json.loads((target / "devlog-realm.json").read_text())
                mutate(realm)
                (target / "devlog-realm.json").write_text(json.dumps(realm))
                with self.assertRaisesRegex(migration.MigrationBlocked, "inventory differs"):
                    migration.compare_keycloak_exports(
                        source, target, migration.KEYCLOAK_SEMANTIC_PROFILE,
                    )

    def test_keycloak_semantic_profile_requires_same_supported_version(self):
        profile = migration.KEYCLOAK_SEMANTIC_PROFILE
        self.assertEqual(migration.keycloak_semantic_profile("26.0.8", "26.0.8"), profile)
        self.assertIsNone(migration.keycloak_semantic_profile("26.0.8", "26.0.9"))
        self.assertIsNone(migration.keycloak_semantic_profile("26.1.0", "26.1.0"))
        self.assertIsNone(migration.keycloak_semantic_profile(None, "26.0.8"))
        with self.assertRaisesRegex(migration.MigrationBlocked, "unsupported"):
            migration.keycloak_effective_realm({}, "other-profile")

    def test_keycloak_data_snapshot_inventory_hashes_h2_stream_without_staging(self):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w") as archive:
            for name, value in (
                ("data/", b""),
                ("data/keycloakdb.mv.db", b"synthetic h2 data"),
                ("data/keycloakdb.trace.db", b"synthetic trace"),
            ):
                info = tarfile.TarInfo(name)
                info.type = tarfile.DIRTYPE if name.endswith("/") else tarfile.REGTYPE
                info.size = len(value)
                archive.addfile(info, io.BytesIO(value) if value else None)
        stream.seek(0)
        result = migration.summarize_keycloak_data_archive(stream)
        self.assertTrue(result["h2FilePresent"])
        self.assertEqual(result["fileCount"], 2)
        self.assertNotIn("synthetic h2 data", json.dumps(result))

    def test_keycloak_data_snapshot_rejects_traversal_and_missing_h2(self):
        for member_name in ("../escape", "data/keycloakdb.trace.db"):
            with self.subTest(member=member_name):
                stream = io.BytesIO()
                with tarfile.open(fileobj=stream, mode="w") as archive:
                    info = tarfile.TarInfo(member_name)
                    payload = b"fixture"
                    info.size = len(payload)
                    archive.addfile(info, io.BytesIO(payload))
                stream.seek(0)
                with self.assertRaises(migration.MigrationBlocked):
                    migration.summarize_keycloak_data_archive(stream)

    def historical_backup_fixture(
            self, recovery_recipient="age1" + "a" * 30, containers=None):
        containers = containers or self.containers()
        containers[-1]["Mounts"] = []
        for row in containers:
            row["State"]["Status"] = "exited"
        if not any(
                entry.startswith("DEVLOG_CREDENTIAL_ENCRYPTION_KEY=")
                for entry in containers[1]["Config"].get("Env", [])):
            containers[1]["Config"]["Env"][0] = (
                "DEVLOG_CREDENTIAL_ENCRYPTION_KEY="
                + base64.b64encode(b"k" * 32).decode()
            )
            containers[-1]["Config"]["Cmd"] = ["start-dev", "--import-realm"]
        key_text = next(
            entry.split("=", 1)[1]
            for entry in containers[1]["Config"].get("Env", [])
            if entry.startswith("DEVLOG_CREDENTIAL_ENCRYPTION_KEY=")
        )
        descriptor = migration.descriptor_from_inspect(containers)
        nested_volume = io.BytesIO()
        with tarfile.open(fileobj=nested_volume, mode="w") as archive:
            info = tarfile.TarInfo("data/")
            info.type = tarfile.DIRTYPE
            archive.addfile(info)
        nested_volume = nested_volume.getvalue()
        keycloak_data = io.BytesIO()
        with tarfile.open(fileobj=keycloak_data, mode="w") as archive:
            payload = b"synthetic h2 database"
            info = tarfile.TarInfo("data/keycloakdb.mv.db")
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))
        keycloak_data = keycloak_data.getvalue()
        descriptor_bytes = (
            json.dumps(descriptor, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode()
        inspected_bytes = (
            json.dumps(containers, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode()
        key = key_text.encode()
        path_map = {
            "source/descriptor.json": None,
            "source/container-inspect.json": None,
        }
        sources = {
            "source/descriptor.json": descriptor_bytes,
            "source/container-inspect.json": inspected_bytes,
            "source/secrets/devlog-credential-encryption": key,
            "source/path-map.json": b"",
            **{
                f"source/volumes/{service}.tar": nested_volume
                for service in migration.PERSISTENT_TARGETS
            },
            "source/keycloak-data.tar": keycloak_data,
        }
        path_map_bytes = (
            json.dumps(path_map, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode()
        sources["source/path-map.json"] = path_map_bytes
        kinds = {
            "source/descriptor.json": "inline",
            "source/container-inspect.json": "inline",
            "source/path-map.json": "inline",
            "source/secrets/devlog-credential-encryption": "inline",
            "source/keycloak-data.tar": "keycloak-data-tar",
            **{
                f"source/volumes/{service}.tar": "docker-volume-tar"
                for service in migration.PERSISTENT_TARGETS
            },
        }
        payloads = []
        for name, value in sources.items():
            payloads.append({
                "path": name,
                "size": len(value),
                "sha256": hashlib.sha256(value).hexdigest(),
                "kind": kinds[name],
                "mode": 0o600,
            })
        manifest = {
            "schemaVersion": migration.HISTORICAL_BACKUP_VERSION,
            "backupSetId": "12345678-1234-4234-8234-123456789abc",
            "createdAt": "2026-12-08T12:00:00+00:00",
            "sourceKind": "historical-compose",
            "sourceProject": migration.PROJECT,
            "sourceFingerprint": descriptor["sourceFingerprint"],
            "sourceComponents": {
                service: {
                    "containerId": component["containerId"],
                    "imageId": component["imageId"],
                    "imageReference": component["imageReference"],
                }
                for service, component in descriptor["components"].items()
            },
            "helperImageId": descriptor["components"]["postgres"]["imageId"],
            "ageVersion": "v1.2.1",
            "recoveryRecipient": recovery_recipient,
            "consistency": {
                "writersVerifiedStopped": True,
                "externalMountUsersVerifiedAbsent": True,
            },
            "payloads": payloads,
        }
        output = io.BytesIO()
        with tarfile.open(fileobj=output, mode="w") as archive:
            for name, value in sources.items():
                info = tarfile.TarInfo(name)
                info.size = len(value)
                info.mode = 0o600
                archive.addfile(info, io.BytesIO(value))
            encoded = (
                json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n"
            ).encode()
            info = tarfile.TarInfo("manifest.json")
            info.size = len(encoded)
            info.mode = 0o600
            archive.addfile(info, io.BytesIO(encoded))
        output.seek(0)
        return output, manifest

    def test_historical_backup_manifest_verifies_source_binding_and_all_stores(self):
        archive, manifest = self.historical_backup_fixture()
        verified = migration.read_and_verify_historical_tar(archive)
        self.assertEqual(verified["sourceFingerprint"], manifest["sourceFingerprint"])
        self.assertEqual(
            {item["path"] for item in verified["payloads"]},
            {item["path"] for item in manifest["payloads"]},
        )

    def test_historical_backup_rejects_payload_tampering_and_source_mismatch(self):
        archive, _ = self.historical_backup_fixture()
        raw = archive.getvalue().replace(b"synthetic h2 database", b"changed h2 database")
        with self.assertRaises(migration.MigrationBlocked):
            migration.read_and_verify_historical_tar(io.BytesIO(raw))

        archive, manifest = self.historical_backup_fixture()
        manifest["sourceFingerprint"] = "0" * 64
        # A manifest-only identity change is rejected against the embedded descriptor.
        original = archive.getvalue()
        with tarfile.open(fileobj=io.BytesIO(original), mode="r:") as source:
            members = [(item.name, source.extractfile(item).read()) for item in source]
        rewritten = io.BytesIO()
        with tarfile.open(fileobj=rewritten, mode="w") as output:
            for name, data in members:
                if name == "manifest.json":
                    data = (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode()
                info = tarfile.TarInfo(name)
                info.size = len(data)
                output.addfile(info, io.BytesIO(data))
        rewritten.seek(0)
        with self.assertRaises(migration.MigrationBlocked):
            migration.read_and_verify_historical_tar(rewritten)

    def test_age_encrypted_historical_archive_authenticates_and_binds_identity(self):
        recovery = migration._recovery_module()
        try:
            age = recovery.age_binary()
            keygen = recovery.age_keygen_binary(age)
        except recovery.RecoveryError as error:
            self.skipTest(str(error))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            identity = root / "recovery.agekey"
            generated = subprocess.run(
                [keygen, "-o", str(identity)], stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
            )
            self.assertEqual(generated.returncode, 0)
            identity.chmod(0o600)
            recipient = subprocess.check_output(
                [keygen, "-y", str(identity)], stderr=subprocess.DEVNULL,
            ).decode().strip()
            archive, _ = self.historical_backup_fixture(recipient)
            encrypted = root / "historical.age"
            with encrypted.open("wb") as output:
                result = subprocess.run(
                    [age, "--encrypt", "--recipient", recipient],
                    input=archive.getvalue(), stdout=output,
                    stderr=subprocess.DEVNULL, check=False,
                )
            self.assertEqual(result.returncode, 0)
            verified = migration.verify_historical_file(encrypted, identity)
            self.assertEqual(verified["recoveryRecipient"], recipient)

            ciphertext = bytearray(encrypted.read_bytes())
            ciphertext[-1] ^= 0x01
            encrypted.write_bytes(ciphertext)
            with self.assertRaises(migration.MigrationBlocked):
                migration.verify_historical_file(encrypted, identity)

    def test_historical_backup_pipeline_publishes_only_fully_verified_ciphertext(self):
        recovery = migration._recovery_module()
        try:
            age = recovery.age_binary()
            keygen = recovery.age_keygen_binary(age)
        except recovery.RecoveryError as error:
            self.skipTest(str(error))
        with tempfile.TemporaryDirectory() as source_temp, tempfile.TemporaryDirectory() as output_temp:
            source_root = Path(source_temp)
            output_root = Path(output_temp)
            compose = source_root / "compose.yaml"
            env = source_root / ".env"
            compose.write_text("services: {}\n")
            env.write_text("BACKUP=redacted\n")
            containers = self.containers()
            containers[-1]["Mounts"] = []
            containers[1]["Config"]["Env"][0] = (
                "DEVLOG_CREDENTIAL_ENCRYPTION_KEY="
                + base64.b64encode(b"k" * 32).decode()
            )
            for row in containers:
                row["State"]["Status"] = "exited"
            descriptor = migration.descriptor_from_inspect(containers)
            with tempfile.TemporaryDirectory() as keys:
                identity = Path(keys) / "identity"
                subprocess.run(
                    [keygen, "-o", str(identity)], stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    check=True,
                )
                identity.chmod(0o600)
                recipient = subprocess.check_output(
                    [keygen, "-y", str(identity)], stderr=subprocess.DEVNULL,
                ).decode().strip()

                payload_archive, manifest = self.historical_backup_fixture(
                    recipient, containers=containers,
                )
                with tarfile.open(fileobj=payload_archive, mode="r:") as archive:
                    payloads = {
                        member.name: archive.extractfile(member).read()
                        for member in archive.getmembers()
                        if member.name != "manifest.json"
                    }
                items = manifest["payloads"]
                inline = {
                    item["path"]: payloads[item["path"]]
                    for item in items if item["kind"] == "inline"
                }
                commands = {
                    item["path"]: ["fixture", item["path"]]
                    for item in items if item["kind"] in {
                        "docker-volume-tar", "keycloak-data-tar",
                    }
                }
                source_descriptor = source_root / "source.json"
                source_descriptor.write_text(json.dumps(descriptor))
                source_descriptor.chmod(0o600)
                output = output_root / "source-backup.age"
                args = SimpleNamespace(
                    descriptor=source_descriptor,
                    output=output,
                    identity=identity,
                    docker="docker",
                )

                def write_fixture_stream(archive, info, argv, expected_size, expected_digest):
                    payload = payloads[argv[1]]
                    archive.addfile(info, io.BytesIO(payload))
                    self.assertEqual(len(payload), expected_size)
                    self.assertEqual(hashlib.sha256(payload).hexdigest(), expected_digest)

                fake_subprocess = SimpleNamespace(
                    run=lambda command, **kwargs: SimpleNamespace(
                        returncode=0,
                        stdout=(command[-1] + "\n").encode(),
                    ),
                    check_output=subprocess.check_output,
                    Popen=subprocess.Popen,
                    DEVNULL=subprocess.DEVNULL,
                    PIPE=subprocess.PIPE,
                )
                with (
                    mock.patch.object(migration, "_recovery_module", return_value=recovery),
                    mock.patch.object(migration, "read_descriptor", return_value=descriptor),
                    mock.patch.object(migration, "docker_inspect", return_value=containers),
                    mock.patch.object(migration, "running_container_inspect", return_value=[]),
                    mock.patch.object(migration, "subprocess", fake_subprocess),
                    mock.patch.object(migration, "_historical_payload_plan",
                                      return_value=(items, {
                                          "inline": inline,
                                          "commands": commands,
                                          "filePaths": {},
                                      })),
                    mock.patch.object(migration, "_stream_command_to_tar",
                                      side_effect=write_fixture_stream),
                    mock.patch.object(recovery, "validate_postgres_volume"),
                    mock.patch.object(recovery, "validate_ai_volume"),
                ):
                    result = migration.backup_historical(args)
                self.assertEqual(result["result"], "VERIFIED")
                self.assertTrue(output.is_file())
                self.assertEqual(output.stat().st_mode & 0o777, 0o600)
                self.assertEqual(
                    migration.verify_historical_file(output, identity)["sourceFingerprint"],
                    descriptor["sourceFingerprint"],
                )

    def test_historical_volumes_restore_to_fresh_release_bound_storage_without_startup(self):
        recovery = migration._recovery_module()
        try:
            age = recovery.age_binary()
            keygen = recovery.age_keygen_binary(age)
        except recovery.RecoveryError as error:
            self.skipTest(str(error))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            identity = root / "identity"
            subprocess.run(
                [keygen, "-o", str(identity)], stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
            )
            identity.chmod(0o600)
            recipient = subprocess.check_output(
                [keygen, "-y", str(identity)], stderr=subprocess.DEVNULL,
            ).decode().strip()
            containers = self.containers()
            for row in containers:
                row["State"]["Status"] = "exited"
            containers[-1]["Mounts"] = []
            containers[1]["Config"]["Env"] = [
                "DEVLOG_CREDENTIAL_ENCRYPTION_KEY="
                + base64.b64encode(b"k" * 32).decode(),
                containers[1]["Config"]["Env"][1],
            ]
            archive, backup_manifest = self.historical_backup_fixture(
                recipient, containers=containers,
            )
            ciphertext = root / "source.age"
            with ciphertext.open("wb") as output:
                result = subprocess.run(
                    [age, "--encrypt", "--recipient", recipient],
                    input=archive.getvalue(), stdout=output,
                    stderr=subprocess.DEVNULL, check=False,
                )
            self.assertEqual(result.returncode, 0)

            target = root / "target"
            target.mkdir(mode=0o700)
            target_id = "devlog-0123456789abcdef"
            (target / ".project").write_text(target_id + "\n")
            (target / ".env").write_text(
                "KEYCLOAK_ISSUER_URI=http://devlog.localhost:18084/realms/devlog\n"
                "KEYCLOAK_ISSUER_ORIGIN=http://devlog.localhost:18084\n"
                "AI_ENGINE_PUBLIC_BASE_URL=\n",
            )
            (target / ".env").chmod(0o600)
            (target / "secrets").mkdir(mode=0o700)
            for secret_name in (
                "devlog-db", "devlog-service-auth", "devlog-credential-encryption",
            ):
                secret_path = target / "secrets" / secret_name
                secret_path.write_bytes(b"x" * 32)
                secret_path.chmod(0o600)
            (target / "compose.sh").write_text("#!/bin/sh\n")
            shutil.copyfile(Path(migration.__file__).with_name("maintenance.py"),
                            target / "maintenance.py")
            target_release = {
                "artifacts": {"images": {
                    "core": "example/core@sha256:" + "1" * 64,
                    "ai-engine": "example/ai@sha256:" + "2" * 64,
                    "frontend": "example/front@sha256:" + "3" * 64,
                }},
                "infrastructure": {"images": {
                    "postgres": {"image": "example/postgres@sha256:" + "4" * 64},
                    "keycloak": {"image": "example/keycloak@sha256:" + "5" * 64},
                }},
            }
            encoded_release = json.dumps(
                target_release, sort_keys=True, separators=(",", ":"),
            ).encode()
            target_manifest_sha = hashlib.sha256(encoded_release).hexdigest()
            release_dir = target / "releases" / target_manifest_sha
            release_dir.mkdir(parents=True)
            (release_dir / "release-manifest.json").write_bytes(encoded_release)
            (release_dir / "compose.yaml").write_text("services: {}\n")
            (target / ".active-release").write_text(target_manifest_sha + "\n")

            source_items = {
                item["path"]: item for item in backup_manifest["payloads"]
            }
            source_descriptor = migration.descriptor_from_inspect(containers)

            def fake_run(command, **kwargs):
                if command[:3] == ["docker", "image", "inspect"]:
                    return SimpleNamespace(
                        returncode=0, stdout=json.dumps([command[-1]]).encode(),
                        stderr=b"",
                    )
                if command[:3] == ["docker", "volume", "create"]:
                    return SimpleNamespace(
                        returncode=0, stdout=(command[-1] + "\n").encode(), stderr=b"",
                    )
                return SimpleNamespace(returncode=1, stdout=b"", stderr=b"unexpected")

            def consume_volume(reader, installation_id, logical, image):
                digest = hashlib.sha256()
                size = 0
                while block := reader.read(1024 * 1024):
                    size += len(block)
                    digest.update(block)
                self.assertGreater(size, 0)
                self.assertRegex(installation_id, r"^devlog-[0-9a-f]{16}$")

            def snapshot(command, kind):
                source_volume = next(
                    part.split("source=", 1)[1].split(",", 1)[0]
                    for part in command if "source=" in part
                )
                logical = source_volume.removeprefix(target_id + "_")
                service = {
                    "postgres-data": "postgres",
                    "ai-data": "ai-engine",
                    "core-workspaces": "backend",
                }[logical]
                item = source_items[f"source/volumes/{service}.tar"]
                return item["size"], item["sha256"]

            with (
                mock.patch.object(migration, "_recovery_module", return_value=recovery),
                mock.patch.object(
                    migration, "collect_descriptor", return_value=source_descriptor,
                ),
                mock.patch.object(migration, "running_container_inspect", return_value=[]),
                mock.patch.object(migration, "verify_no_external_mount_users"),
                mock.patch.object(migration, "_docker_target_volume_state"),
                mock.patch.object(migration, "_docker_storage_capacity"),
                mock.patch.object(migration, "subprocess", SimpleNamespace(
                    run=fake_run, DEVNULL=subprocess.DEVNULL, PIPE=subprocess.PIPE, STDOUT=subprocess.STDOUT,
                    Popen=subprocess.Popen, check_output=subprocess.check_output,
                )),
                mock.patch.object(migration, "_extract_historical_volume",
                                  side_effect=consume_volume),
                mock.patch.object(migration, "_snapshot_command", side_effect=snapshot),
                mock.patch.object(recovery, "validate_postgres_volume"),
                mock.patch.object(recovery, "validate_ai_volume"),
            ):
                with self.assertRaisesRegex(migration.MigrationBlocked, "BACKUP_VERIFIED"):
                    migration.restore_historical_volumes(
                        ciphertext, identity, target, target_manifest_sha,
                        backup_manifest["sourceFingerprint"], operation_id="0" * 32,
                    )
                record = migration.new_operation_record(
                    target, backup_manifest["sourceFingerprint"],
                    backup_manifest["backupSetId"], target_manifest_sha,
                )
                for stage in ("SOURCE_STOPPED", "BACKUP_VERIFIED"):
                    migration.advance_operation_record(target, record, stage)
                result = migration.restore_historical_volumes(
                    ciphertext, identity, target, target_manifest_sha,
                    backup_manifest["sourceFingerprint"], operation_id=record["operationId"],
                )
            self.assertEqual(result["result"], "HISTORICAL_VOLUMES_RESTORED")
            self.assertFalse(result["servicesStarted"])
            operation = migration.read_operation_record(target)
            self.assertEqual(operation["lastProvenStage"], "SOURCE_RESTORED")
            self.assertEqual(operation["writeBoundary"], "RESTORED_SOURCE_DATA")

    def test_keycloak_offline_export_uses_exact_image_and_advances_durable_stage(self):
        recovery = migration._recovery_module()
        try:
            age = recovery.age_binary()
            keygen = recovery.age_keygen_binary(age)
        except recovery.RecoveryError as error:
            self.skipTest(str(error))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            identity = root / "identity"
            subprocess.run(
                [keygen, "-o", str(identity)], stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
            )
            identity.chmod(0o600)
            recipient = subprocess.check_output(
                [keygen, "-y", str(identity)], stderr=subprocess.DEVNULL,
            ).decode().strip()
            containers = self.containers()
            for row in containers:
                row["State"]["Status"] = "exited"
            containers[-1]["Mounts"] = []
            containers[-1]["Config"]["Cmd"] = ["start-dev", "--import-realm"]
            containers[1]["Config"]["Env"] = [
                "DEVLOG_CREDENTIAL_ENCRYPTION_KEY="
                + base64.b64encode(b"k" * 32).decode(),
            ]
            archive, manifest = self.historical_backup_fixture(
                recipient, containers=containers,
            )
            backup = root / "historical.age"
            with backup.open("wb") as output_file:
                encrypted = subprocess.run(
                    [age, "--encrypt", "--recipient", recipient],
                    input=archive.getvalue(), stdout=output_file,
                    stderr=subprocess.DEVNULL, check=False,
                )
            self.assertEqual(encrypted.returncode, 0)

            target = root / "target"
            target.mkdir(mode=0o700)
            (target / ".project").write_text("devlog-0123456789abcdef\n")
            shutil.copyfile(
                Path(migration.__file__).with_name("maintenance.py"),
                target / "maintenance.py",
            )
            record = migration.new_operation_record(
                target, manifest["sourceFingerprint"], manifest["backupSetId"],
                "b" * 64,
            )
            for stage in (
                "SOURCE_STOPPED", "BACKUP_VERIFIED", "RESTORE_POSSIBLE",
                "SOURCE_RESTORED",
            ):
                migration.advance_operation_record(
                    target, record, stage,
                    write_boundary=("RESTORED_SOURCE_DATA" if stage == "SOURCE_RESTORED" else None),
                    evidence=({"sourceStoppedAt": 1_900_000_000}
                              if stage == "SOURCE_STOPPED" else None),
                )
            output = Path("/dev/shm") / f"keycloak-export-{root.name}"
            self.addCleanup(shutil.rmtree, output, True)
            keycloak_image = manifest["sourceComponents"]["keycloak"]["imageId"]
            seen_export_command = []

            def fake_run(command, **kwargs):
                if command[:3] == ["docker", "image", "inspect"] and "{{json .Config.Labels}}" in command:
                    return SimpleNamespace(returncode=0, stdout=json.dumps({
                        "version": "26.0.8", "org.opencontainers.image.version": "26.0.8",
                    }).encode())
                if command[:3] == ["docker", "image", "inspect"]:
                    return SimpleNamespace(
                        returncode=0, stdout=(keycloak_image + "\n").encode(),
                    )
                if command[:3] == ["docker", "run", "--pull=never"] and "java" in command:
                    self.assertIn("none", command)
                    return SimpleNamespace(returncode=0, stdout=b"DEVLOG_REVOKED=1:1900000500\n")
                if command[:3] == ["docker", "run", "--pull=never"]:
                    seen_export_command.extend(command)
                    transfer = next(
                        part.split("source=", 1)[1].split(",target=", 1)[0]
                        for part in command if "source=" in part and "target=/transfer" in part
                    )
                    self.keycloak_export(Path(transfer) / "generated")
                    generated = Path(transfer) / "generated"
                    for child in generated.iterdir():
                        child.rename(Path(transfer) / child.name)
                    generated.rmdir()
                    return SimpleNamespace(returncode=0, stdout=b"")
                return SimpleNamespace(returncode=1, stdout=b"")

            with (
                mock.patch.object(migration, "_recovery_module", return_value=recovery),
                mock.patch.object(migration, "subprocess", SimpleNamespace(
                    run=fake_run, DEVNULL=subprocess.DEVNULL, PIPE=subprocess.PIPE, STDOUT=subprocess.STDOUT,
                    Popen=subprocess.Popen, check_output=subprocess.check_output,
                )),
            ):
                report = migration.export_historical_keycloak(
                    backup, identity, target, record["operationId"], output,
                )
            self.assertEqual(report["result"], "KEYCLOAK_OFFLINE_EXPORT_VERIFIED")
            self.assertEqual(report["userCount"], 1)
            exported_record = migration.read_operation_record(target)
            self.assertEqual(exported_record["lastProvenStage"], "KEYCLOAK_EXPORTED")
            self.assertEqual(exported_record["tokenSafetyDeadline"], 1_900_000_560)
            self.assertEqual(report["tokenSafetyDeadline"], 1_900_000_560)
            self.assertFalse((output / ".source-data").exists())
            self.assertIn("export", seen_export_command)
            self.assertIn("different_files", seen_export_command)
            self.assertEqual(report["keycloakVersion"], "26.0.8")
            provenance = json.loads((output / ".source-keycloak.json").read_text())
            self.assertEqual(provenance["imageId"], keycloak_image)
            self.assertEqual(provenance["backupSetId"], record["backupSetId"])
            self.assertEqual(stat.S_IMODE((output / ".source-keycloak.json").stat().st_mode), 0o600)

    def test_keycloak_postgres_import_is_digest_bound_and_compares_target_export(self):
        target = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, target, True)
        target.chmod(0o700)
        installation_id = "devlog-0123456789abcdef"
        (target / ".project").write_text(installation_id + "\n")
        write_prepared_network(target, installation_id)
        (target / ".env").write_text("")
        (target / "secrets").mkdir(mode=0o700)
        for secret_name in ("postgres-bootstrap", "keycloak-db"):
            secret_path = target / "secrets" / secret_name
            secret_path.write_text("a" * 64)
            secret_path.chmod(0o600)
        (target / "compose.sh").write_text("#!/bin/sh\n")
        shutil.copyfile(
            Path(migration.__file__).with_name("maintenance.py"),
            target / "maintenance.py",
        )
        keycloak_ref = "example/keycloak@sha256:" + "5" * 64
        manifest = {
            "artifacts": {"images": {
                "core": "example/core@sha256:" + "1" * 64,
                "ai-engine": "example/ai@sha256:" + "2" * 64,
                "frontend": "example/front@sha256:" + "3" * 64,
            }},
            "infrastructure": {"images": {
                "postgres": {"image": "example/postgres@sha256:" + "4" * 64},
                "keycloak": {"image": keycloak_ref},
            }},
        }
        encoded = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
        manifest_sha = hashlib.sha256(encoded).hexdigest()
        release = target / "releases" / manifest_sha
        release.mkdir(parents=True)
        (release / "release-manifest.json").write_bytes(encoded)
        (release / "compose.yaml").write_text(
            "services:\n  postgres:\n    restart: unless-stopped\n",
        )
        (release / "compose-maintenance.yaml").write_text(
            "services:\n  postgres:\n    restart: \"no\"\n",
        )
        (release / "compose.yaml").chmod(0o600)
        (release / "compose-maintenance.yaml").chmod(0o600)
        (target / ".active-release").write_text(manifest_sha + "\n")
        backup_set_id = str(uuid.uuid4())
        record = migration.new_operation_record(
            target, "a" * 64, backup_set_id, manifest_sha,
        )
        for stage in (
            "SOURCE_STOPPED", "BACKUP_VERIFIED", "RESTORE_POSSIBLE",
            "SOURCE_RESTORED", "KEYCLOAK_EXPORT_POSSIBLE", "KEYCLOAK_EXPORTED",
        ):
            migration.advance_operation_record(
                target, record, stage,
                write_boundary="RESTORED_SOURCE_DATA" if stage == "SOURCE_RESTORED" else None,
            )

        source_base = Path("/dev/shm") / f"source-keycloak-{target.name}"
        source_base.mkdir(mode=0o700)
        self.addCleanup(shutil.rmtree, source_base, True)
        source_export = source_base / "export"
        (source_base / ".postgres-auth.json").write_text(json.dumps({
            "username": "devlog", "password": "p" * 64,
        }))
        (source_base / ".postgres-auth.json").chmod(0o600)
        (source_base / ".source-keycloak.json").write_text(json.dumps({
            "operationId": record["operationId"], "backupSetId": backup_set_id,
            "imageId": "sha256:" + "e" * 64, "version": "26.0.8",
        }))
        (source_base / ".source-keycloak.json").chmod(0o600)
        target_export = Path("/dev/shm") / f"target-keycloak-{target.name}"
        self.addCleanup(shutil.rmtree, target_export, True)
        self.keycloak_export(source_export)
        source_export.chmod(0o700)
        seen = []
        imported_from = []
        imported_files = {}

        def fake_run(command, **kwargs):
            if command[:3] == ["docker", "image", "inspect"] and "{{json .Config.Labels}}" in command:
                return SimpleNamespace(returncode=0, stdout=json.dumps({
                    "version": "26.0.8", "org.opencontainers.image.version": "26.0.8",
                }).encode())
            if command[:3] == ["docker", "image", "inspect"]:
                return SimpleNamespace(
                    returncode=0, stdout=json.dumps([keycloak_ref]).encode(),
                )
            if command[:3] == ["docker", "container", "ls"]:
                return SimpleNamespace(returncode=0, stdout=b"postgres-id\n")
            if command[:3] == ["docker", "container", "inspect"]:
                return SimpleNamespace(returncode=0, stdout=json.dumps([{
                    "State": {"Running": True},
                    "Config": {"Labels": {"com.docker.compose.service": "postgres"}},
                }]).encode())
            if command[:2] == ["docker", "exec"]:
                sql = kwargs.get("input", b"")
                if b"rolsuper" in sql:
                    # rolsuper::text is rendered by PostgreSQL as "true"/"false".
                    return SimpleNamespace(returncode=0, stdout=b"true\n", stderr=b"")
                return SimpleNamespace(
                    returncode=0,
                    stdout=b"1\n" if b"pg_get_userbyid" in sql else b"",
                )
            if command[:3] == ["docker", "run", "--pull=never"]:
                seen.append((command, kwargs.get("env", {})))
                if "import" in command:
                    mount = next(item for item in command if item.endswith("target=/transfer,readonly"))
                    imported_from.append(Path(mount.split(",")[1].removeprefix("source=")))
                    for path in imported_from[-1].iterdir():
                        imported_files[path.name] = path.read_text()
                if "export" in command:
                    # Simulate Keycloak: generated providers get fresh material.
                    for name, text in imported_files.items():
                        (target_export / name).write_text(text)
                    realm = json.loads((target_export / "devlog-realm.json").read_text())
                    for provider in realm["components"]["org.keycloak.keys.KeyProvider"]:
                        if provider["config"].get("enabled") == ["true"]:
                            provider["config"]["secret"] = ["new-" + provider["id"]]
                    self.materialize_keycloak_import_defaults_value(realm)
                    (target_export / "devlog-realm.json").write_text(json.dumps(realm))
                return SimpleNamespace(returncode=0, stdout=b"")
            return SimpleNamespace(returncode=1, stdout=b"")

        captured = []
        with (
            mock.patch.object(migration, "subprocess", SimpleNamespace(
                run=fake_run, DEVNULL=subprocess.DEVNULL, PIPE=subprocess.PIPE, STDOUT=subprocess.STDOUT,
                Popen=subprocess.Popen, check_output=subprocess.check_output,
            )),
            mock.patch.object(
                migration, "capture_pre_migration_evidence",
                side_effect=lambda *args: captured.append(args) or {"forwardVersions": ["106"]},
            ),
            mock.patch.object(migration, "rotate_restored_database_role") as rotate,
            mock.patch.object(migration, "_prepared_network_id", return_value="n" * 64),
            mock.patch.object(migration, "verify_recovery_network") as network_check,
        ):
            result = migration.import_historical_keycloak(
                source_export, target, record["operationId"], target_export,
            )
        rotate.assert_called_once()
        network_check.assert_called_once_with(
            record["targetInstallationId"], "n" * 64,
            expected_subnet="10.253.240.0/28",
        )
        self.assertEqual(result["result"], "KEYCLOAK_POSTGRES_IMPORT_VERIFIED")
        self.assertEqual(result["semanticProfile"], migration.KEYCLOAK_SEMANTIC_PROFILE)
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0][2:4], ("postgres-id", "devlog"))
        self.assertEqual(result["preMigration"], {"forwardVersions": ["106"]})
        self.assertEqual(result["userCount"], 1)
        self.assertEqual(migration.read_operation_record(target)["lastProvenStage"],
                         "KEYCLOAK_IMPORTED")
        # One import, then the matching export and its three confirmation exports.
        self.assertEqual(len(seen), 5)
        self.assertEqual(result["keycloakExportConvergence"],
                         {"converged": True, "attempts": 4, "matches": [True, True, True, True]})
        self.assertTrue(all("fixture-secret" not in " ".join(call[0]) for call in seen))
        self.assertTrue(all(call[1]["KC_DB_PASSWORD"] == "a" * 64 for call in seen))
        import_command = next(command for command, _ in seen if "import" in command)
        self.assertIn("--override", import_command)
        self.assertEqual(import_command[import_command.index("--override") + 1], "false")
        # Target-only key replacement: imported from a disabled-and-replaced copy,
        # which is removed afterwards; the source export is unchanged.
        self.assertEqual(imported_from, [source_base / "import"])
        self.assertFalse((source_base / "import").exists())
        imported_realm = json.loads(imported_files["devlog-realm.json"])
        providers = imported_realm["components"]["org.keycloak.keys.KeyProvider"]
        self.assertEqual(sorted(p["config"]["enabled"][0] for p in providers),
                         ["false", "false", "true", "true"])
        replacements = [p for p in providers if p["name"].endswith(migration.KEY_REPLACEMENT_SUFFIX)]
        self.assertEqual(len(replacements), 2)
        self.assertTrue(all(not set(p["config"]) & migration._KEY_MATERIAL_CONFIG for p in replacements))
        source_realm = json.loads((source_export / "devlog-realm.json").read_text())
        self.assertNotIn("enabled", source_realm["components"]["org.keycloak.keys.KeyProvider"][0]["config"])
        self.assertEqual(result["keyReplacement"], {"devlog": {
            "importedProvidersDisabled": 2, "replacementProvidersActive": 2}})
        journal = migration.read_operation_record(target)
        evidence = migration.require_key_replacement(target, journal)
        self.assertEqual(evidence["result"], "IMPORTED_REALM_KEYS_DISABLED")
        self.assertNotIn("old-secret", json.dumps(evidence))



class ComposeInputIdentityTest(unittest.TestCase):
    """Story 0297 Phase 10: Compose input locations are not source identity."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.config_root = Path(temporary.name)
        self.compose = self.config_root / "compose.yaml"
        self.env = self.config_root / ".env"
        self.compose.write_text("services: {}\n")
        self.env.write_text("TOKEN=must-not-be-read-or-returned\n")

    def containers(self):
        rows = HistoricalInventoryTest.containers(self)
        # The assessed Keycloak store is in its container writable layer.
        rows[-1]["Mounts"] = []
        return rows

    def relocate(self, rows, config_root):
        for row in rows:
            labels = row["Config"]["Labels"]
            labels["com.docker.compose.project.working_dir"] = str(config_root)
            labels["com.docker.compose.project.config_files"] = str(config_root / "compose.yaml")
            labels["com.docker.compose.project.environment_file"] = str(config_root / ".env")
        return rows

    def legacy_descriptor(self, unknown_path):
        """A version 1 capture where the Postgres Compose input was already absent."""
        components = migration.descriptor_from_inspect(self.containers())["components"]
        for service, component in components.items():
            component["composeWorkingDirectory"] = str(self.config_root)
            component["composeFiles"] = [migration._file_identity(str(self.compose))]
            component["environmentFiles"] = [migration._file_identity(str(self.env))]
        components["postgres"]["composeFiles"] = [
            {"path": unknown_path, "available": False, "sha256": None},
        ]
        rows = self.containers()
        for row in rows:
            if row["Config"]["Labels"]["com.docker.compose.service"] == "postgres":
                row["Config"]["Labels"]["com.docker.compose.project.config_files"] = unknown_path
        components["postgres"]["composeWorkingDirectory"] = str(self.config_root)
        return {
            "schemaVersion": migration.LEGACY_DESCRIPTOR_VERSION,
            "sourceKind": "historical-compose",
            "project": migration.PROJECT,
            "sourceReleaseIdentity": None,
            "components": components,
            "sourceFingerprint": migration.source_fingerprint(
                components, migration.LEGACY_DESCRIPTOR_VERSION,
            ),
        }, rows

    def test_moving_unchanged_compose_inputs_keeps_source_identity(self):
        before = migration.descriptor_from_inspect(self.containers())
        moved_root = self.config_root / "relocated"
        moved_root.mkdir()
        shutil.move(str(self.compose), str(moved_root / "compose.yaml"))
        shutil.move(str(self.env), str(moved_root / ".env"))
        rows = self.relocate(self.containers(), moved_root)
        after = migration.descriptor_from_inspect(rows)
        self.assertEqual(before["sourceFingerprint"], after["sourceFingerprint"])
        # Backup payloads follow the live location, never the stale stored path.
        self.assertIn(str((moved_root / "compose.yaml").resolve()), {
            str(path) for path in migration._source_paths(after)
        })

    def test_changed_compose_content_changes_source_identity(self):
        before = migration.descriptor_from_inspect(self.containers())
        self.compose.write_text("services: {backend: {}}\n")
        with self.assertRaisesRegex(migration.MigrationBlocked, "identity changed"):
            migration.verify_stopped(before, migration.descriptor_from_inspect(self.containers()))

    def test_missing_compose_input_is_blocked_without_retained_evidence(self):
        self.compose.unlink()
        with self.assertRaisesRegex(migration.MigrationBlocked, "retained legacy evidence"):
            migration.descriptor_from_inspect(self.containers())

    def test_container_image_mount_and_port_drift_still_change_identity(self):
        before = migration.descriptor_from_inspect(self.containers())
        drifted = self.containers()
        drifted[0]["Image"] = "sha256:" + "f" * 64
        self.assertNotEqual(
            migration.descriptor_from_inspect(drifted)["sourceFingerprint"],
            before["sourceFingerprint"],
        )
        drifted = self.containers()
        drifted[1]["HostConfig"]["PortBindings"]["8080/tcp"][0]["HostPort"] = "18099"
        self.assertNotEqual(
            migration.descriptor_from_inspect(drifted)["sourceFingerprint"],
            before["sourceFingerprint"],
        )
        drifted = self.containers()
        drifted[0]["Mounts"][0]["Name"] = "devlog-ai_other-backend"
        self.assertNotEqual(
            migration.descriptor_from_inspect(drifted)["sourceFingerprint"],
            before["sourceFingerprint"],
        )

    def test_legacy_capture_reproduces_identity_with_explicit_unknown_input(self):
        legacy, rows = self.legacy_descriptor("/gone/compose.yaml")
        legacy = migration.validate_descriptor(legacy, legacy_capture=True)
        adopted = migration.descriptor_from_inspect(rows, retained=legacy)
        self.assertEqual(adopted["sourceFingerprint"], legacy["sourceFingerprint"])
        self.assertEqual(adopted["schemaVersion"], migration.LEGACY_DESCRIPTOR_VERSION)
        self.assertEqual(adopted["contentProvenance"]["unknownInputs"], [{
            "service": "postgres", "role": "compose", "index": 0, "path": "/gone/compose.yaml",
        }])
        self.assertFalse(adopted["contentProvenance"]["reverifiable"])
        self.assertEqual(migration.validate_descriptor(adopted), adopted)

    def test_legacy_unavailable_input_is_rejected_without_adoption(self):
        legacy, _ = self.legacy_descriptor("/gone/compose.yaml")
        with self.assertRaisesRegex(migration.MigrationBlocked, "evidence is incomplete"):
            migration.validate_descriptor(legacy)

    def test_reappearing_unknown_input_is_blocked(self):
        reappeared = self.config_root / "reappeared.yaml"
        legacy, rows = self.legacy_descriptor(str(reappeared))
        legacy = migration.validate_descriptor(legacy, legacy_capture=True)
        reappeared.write_text("services: {postgres: {}}\n")
        with self.assertRaisesRegex(migration.MigrationBlocked, "UNKNOWN"):
            migration.descriptor_from_inspect(rows, retained=legacy)

    def test_retained_input_content_change_is_blocked(self):
        legacy, rows = self.legacy_descriptor("/gone/compose.yaml")
        legacy = migration.validate_descriptor(legacy, legacy_capture=True)
        self.compose.write_text("services: {tampered: {}}\n")
        with self.assertRaisesRegex(migration.MigrationBlocked, "content changed"):
            migration.descriptor_from_inspect(rows, retained=legacy)

    def test_provenance_must_list_exactly_the_unknown_inputs(self):
        legacy, rows = self.legacy_descriptor("/gone/compose.yaml")
        legacy = migration.validate_descriptor(legacy, legacy_capture=True)
        adopted = migration.descriptor_from_inspect(rows, retained=legacy)
        omitted = json.loads(json.dumps(adopted))
        omitted["contentProvenance"]["unknownInputs"] = []
        with self.assertRaisesRegex(migration.MigrationBlocked, "provenance is invalid"):
            migration.validate_descriptor(omitted)
        version_two = json.loads(json.dumps(adopted))
        version_two["schemaVersion"] = migration.DESCRIPTOR_VERSION
        with self.assertRaisesRegex(migration.MigrationBlocked, "identity or fingerprint|identity"):
            migration.validate_descriptor(version_two)

    def test_backup_paths_skip_only_absent_legacy_inputs(self):
        legacy, rows = self.legacy_descriptor("/gone/compose.yaml")
        legacy = migration.validate_descriptor(legacy, legacy_capture=True)
        adopted = migration.descriptor_from_inspect(rows, retained=legacy)
        paths = {str(path) for path in migration._source_paths(adopted)}
        self.assertIn(str(self.compose.resolve()), paths)
        self.assertNotIn("/gone/compose.yaml", paths)
        current = migration.descriptor_from_inspect(self.containers())
        self.assertIn(str(self.compose.resolve()), {
            str(path) for path in migration._source_paths(current)
        })



class RetainedEvidenceStatesTest(unittest.TestCase):
    """Three explicit evidence states for legacy Compose/environment inputs."""

    setUp = ComposeInputIdentityTest.setUp
    containers = ComposeInputIdentityTest.containers
    legacy_descriptor = ComposeInputIdentityTest.legacy_descriptor

    def adopt(self):
        legacy, rows = self.legacy_descriptor("/gone/compose.yaml")
        legacy = migration.validate_descriptor(legacy, legacy_capture=True)
        return legacy, rows

    def test_present_verified_input_is_not_listed_as_retained(self):
        legacy, rows = self.adopt()
        adopted = migration.descriptor_from_inspect(rows, retained=legacy)
        self.assertEqual(adopted["contentProvenance"]["retainedUnverifiableInputs"], [])
        summary = migration._input_evidence_summary(adopted)
        self.assertEqual(summary["PRESENT_VERIFIED"], 9)
        self.assertEqual(len(summary["UNKNOWN_AT_CAPTURE"]), 1)

    def test_captured_file_disappearing_after_inventory_is_retained_unverifiable(self):
        legacy, rows = self.adopt()
        captured = legacy["components"]["backend"]["composeFiles"][0]
        self.compose.unlink()
        adopted = migration.descriptor_from_inspect(rows, retained=legacy)
        # The identity is preserved exactly; the loss of re-verifiability is explicit.
        self.assertEqual(adopted["sourceFingerprint"], legacy["sourceFingerprint"])
        listed = adopted["contentProvenance"]["retainedUnverifiableInputs"]
        self.assertIn({
            "service": "backend", "role": "compose", "index": 0,
            "path": str(self.compose), "capturedSha256": captured["sha256"],
            "capturedSize": captured["size"], "capturedMode": captured["mode"],
        }, listed)
        self.assertEqual(len(listed), 4)
        summary = migration._input_evidence_summary(adopted)
        # Five environment files stay present and verified; four Compose inputs are retained.
        self.assertEqual(summary["PRESENT_VERIFIED"], 5)
        self.assertEqual(len(summary["RETAINED_UNVERIFIABLE"]), 4)
        self.assertEqual(migration.validate_descriptor(adopted), adopted)
        # Strict version 2 inventory is unchanged: a missing input still blocks.
        with self.assertRaisesRegex(migration.MigrationBlocked, "retained legacy evidence"):
            migration.descriptor_from_inspect(rows)

    def test_retained_input_reappearing_with_other_content_fails_closed(self):
        legacy, rows = self.adopt()
        self.compose.unlink()
        adopted = migration.descriptor_from_inspect(rows, retained=legacy)
        self.compose.write_text("services: {different: {}}\n")
        with self.assertRaisesRegex(migration.MigrationBlocked, "content changed"):
            migration.descriptor_from_inspect(rows, retained=adopted)

    def test_retained_input_reappearing_with_identical_content_is_accepted(self):
        legacy, rows = self.adopt()
        original = self.compose.read_text()
        self.compose.unlink()
        adopted = migration.descriptor_from_inspect(rows, retained=legacy)
        self.compose.write_text(original)
        again = migration.descriptor_from_inspect(rows, retained=adopted)
        self.assertEqual(again["sourceFingerprint"], legacy["sourceFingerprint"])

    def test_unknown_at_capture_input_reappearing_fails_closed(self):
        reappeared = self.config_root / "late.yaml"
        legacy, rows = self.legacy_descriptor(str(reappeared))
        legacy = migration.validate_descriptor(legacy, legacy_capture=True)
        reappeared.write_text("services: {postgres: {}}\n")
        with self.assertRaisesRegex(migration.MigrationBlocked, "UNKNOWN"):
            migration.descriptor_from_inspect(rows, retained=legacy)

    def test_retained_classification_cannot_be_forged_or_used_in_strict_v2(self):
        legacy, rows = self.adopt()
        self.compose.unlink()
        adopted = migration.descriptor_from_inspect(rows, retained=legacy)
        forged_digest = json.loads(json.dumps(adopted))
        forged_digest["contentProvenance"]["retainedUnverifiableInputs"][0]["capturedSha256"] = "0" * 64
        with self.assertRaisesRegex(migration.MigrationBlocked, "classification is invalid"):
            migration.validate_descriptor(forged_digest)
        invented = json.loads(json.dumps(adopted))
        invented["contentProvenance"]["retainedUnverifiableInputs"].append(
            dict(invented["contentProvenance"]["retainedUnverifiableInputs"][0],
                 service="postgres", role="environment", index=0),
        )
        with self.assertRaisesRegex(migration.MigrationBlocked, "classification is invalid"):
            migration.validate_descriptor(invented)
        version_two = json.loads(json.dumps(adopted))
        version_two["schemaVersion"] = migration.DESCRIPTOR_VERSION
        with self.assertRaises(migration.MigrationBlocked):
            migration.validate_descriptor(version_two)


class LocalDigestReferenceTest(unittest.TestCase):
    """Pinned references match Docker's digest-only RepoDigests."""

    DIGEST = "0a547a6067fdea4eec4cfb0887c4ddae2e91b1932cecc071541c14ee318312ce"

    def test_tagged_pinned_reference_matches_its_repository_digest(self):
        present = ["pgvector/pgvector@sha256:" + self.DIGEST]
        self.assertTrue(migration._local_digest_reference_present(
            "pgvector/pgvector:pg17@sha256:" + self.DIGEST, present))
        self.assertTrue(migration._local_digest_reference_present(
            "pgvector/pgvector@sha256:" + self.DIGEST, present))

    def test_digest_or_repository_mismatch_is_rejected(self):
        present = ["pgvector/pgvector@sha256:" + self.DIGEST]
        self.assertFalse(migration._local_digest_reference_present(
            "pgvector/pgvector:pg17@sha256:" + "1" * 64, present))
        self.assertFalse(migration._local_digest_reference_present(
            "other/pgvector:pg17@sha256:" + self.DIGEST, present))
        self.assertFalse(migration._local_digest_reference_present(
            "pgvector/pgvector:pg17", present))
        self.assertFalse(migration._local_digest_reference_present(
            "pgvector/pgvector:pg17@sha256:" + self.DIGEST, None))

    def test_registry_port_in_repository_is_preserved(self):
        self.assertTrue(migration._local_digest_reference_present(
            "localhost:5000/x:tag@sha256:" + self.DIGEST,
            ["localhost:5000/x@sha256:" + self.DIGEST]))

    def test_verify_local_images_accepts_tagged_references_from_docker(self):
        values = {"POSTGRES_IMAGE": "pgvector/pgvector:pg17@sha256:" + self.DIGEST}
        completed = SimpleNamespace(
            returncode=0,
            stdout=json.dumps(["pgvector/pgvector@sha256:" + self.DIGEST]).encode(),
        )
        with mock.patch.object(migration.subprocess, "run", return_value=completed):
            migration._verify_local_digest_images(values, ("POSTGRES_IMAGE",))
        missing = SimpleNamespace(returncode=0, stdout=b"[]")
        with mock.patch.object(migration.subprocess, "run", return_value=missing):
            with self.assertRaisesRegex(migration.MigrationBlocked, "not locally available"):
                migration._verify_local_digest_images(values, ("POSTGRES_IMAGE",))



class FailureDetailTest(unittest.TestCase):
    def test_unexpected_error_keeps_class_and_message(self):
        detail = migration._failure_detail(ValueError("bad payload length"))
        self.assertRegex(detail, r"^ValueError: <withheld: 18 characters, sha256 prefix [0-9a-f]{16}>$")

    def test_blocked_outcome_keeps_its_own_message(self):
        detail = migration._failure_detail(migration.MigrationBlocked("digest mismatch"))
        self.assertEqual(detail, "digest mismatch")

    def test_long_prose_is_bounded_and_marked(self):
        prose = " ".join(["stage detail"] * 200)
        detail = migration._failure_detail(RuntimeError(prose))
        self.assertTrue(detail.startswith("RuntimeError: <withheld: "))
        self.assertLessEqual(len(detail), 200)
        guard = migration._failure_detail(migration.MigrationBlocked(prose))
        self.assertTrue(guard.endswith("...<truncated>"))
        self.assertLessEqual(len(guard), 300 + len("...<truncated>"))

    def test_guard_messages_are_redacted_when_kept(self):
        detail = migration._failure_detail(migration.MigrationBlocked(f"bad {SECRET_TOKEN}"))
        self.assertNotIn(SECRET_TOKEN, detail)

    def test_message_free_error_names_only_its_class(self):
        self.assertRegex(migration._failure_detail(KeyError()),
                         r"^KeyError: <withheld: 0 characters, sha256 prefix [0-9a-f]{16}>$")

    def test_migrate_destination_reports_the_real_cause(self):
        args = SimpleNamespace(
            target=Path(tempfile.gettempdir()), descriptor=Path("d"),
            target_manifest_sha256="0" * 64, dispositions=Path("p"),
            authorize="x", backup_output=Path("o"), identity=Path("i"),
        )
        authorized = {"operationId": "op-1"}
        with mock.patch.object(migration, "authorize_historical_operation", return_value=authorized), \
             mock.patch.object(migration, "verified_tooling_identity", return_value={"toolingSha256": "d" * 64}), \
             mock.patch.object(migration, "stop_historical_source", side_effect=ValueError("docker says no")), \
             mock.patch.object(migration, "read_operation_record", return_value=None), \
             mock.patch.object(migration, "inspect_operation", return_value={"state": "NONE"}):
            with self.assertRaisesRegex(migration.MigrationBlocked,
                                        r"stopped at stop-source: ValueError: <withheld: 14 characters, sha256 prefix [0-9a-f]{16}>"):
                migration.migrate_destination(args)



SECRET_IDENTITY = "AGE-SECRET-KEY-1" + "QPZRYMZ" * 8
SECRET_PASSWORD = "hunter2-" + "x" * 8
SECRET_TOKEN = "Zm9vYmFyYmF6cXV4" * 4


class OperationalGapCorrectionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="gap-correction-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "target"
        self.root.mkdir(mode=0o700)

    def _operation_dir(self):
        op = str(uuid.uuid4().hex)
        return op

    def test_redaction_removes_identities_keys_and_long_tokens(self):
        text = (f"failed with {SECRET_IDENTITY} password={SECRET_PASSWORD} "
                f"blob {SECRET_TOKEN} path /srv/devlog/file")
        redacted = migration.redact_diagnostic(text)
        for secret in (SECRET_IDENTITY, SECRET_PASSWORD, SECRET_TOKEN):
            self.assertNotIn(secret, redacted)
        self.assertIn("<redacted-age-identity>", redacted)
        self.assertIn("password=<redacted>", redacted)
        self.assertIn("/srv/devlog/file", redacted)

    def test_persisted_failure_record_is_private_and_excludes_secrets(self):
        operation_id = self._operation_dir()
        error = migration.MigrationBlocked(f"secret {SECRET_IDENTITY} token={SECRET_TOKEN}")
        try:
            raise error
        except migration.MigrationBlocked as caught:
            evidence = migration.persist_failure_evidence(
                self.root, operation_id, "backup", caught,
                classification="MIGRATION_BLOCKED", tooling_sha256="a" * 64,
            )
        path = migration._evidence_directory(self.root, operation_id) / evidence["name"]
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        content = path.read_text(encoding="utf-8")
        self.assertNotIn(SECRET_IDENTITY, content)
        self.assertNotIn(SECRET_TOKEN, content)
        record = json.loads(content)
        self.assertEqual(record["stage"], "backup")
        self.assertEqual(record["classification"], "MIGRATION_BLOCKED")
        self.assertEqual(record["exceptionClass"], "MigrationBlocked")
        self.assertEqual(record["toolingSha256"], "a" * 64)
        self.assertFalse(record["secretValuesReported"])
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), evidence["sha256"])

    def test_unexpected_failure_keeps_class_and_origin_without_message_secrets(self):
        operation_id = self._operation_dir()
        try:
            raise OSError(f"cannot read {SECRET_PASSWORD}")
        except OSError as caught:
            evidence = migration.persist_failure_evidence(
                self.root, operation_id, "backup", caught,
                classification="UNEXPECTED", tooling_sha256="b" * 64,
            )
        record = json.loads((migration._evidence_directory(self.root, operation_id)
                             / evidence["name"]).read_text(encoding="utf-8"))
        self.assertEqual(record["exceptionClass"], "OSError")
        self.assertEqual(record["classification"], "UNEXPECTED")
        self.assertEqual(record["origin"]["module"], "test_historical_migration.py")
        self.assertNotIn(SECRET_PASSWORD, json.dumps(record))
        self.assertIn("withheld", record["message"])

    def test_durable_write_never_overwrites_an_existing_record(self):
        directory = self.root / "evidence"
        directory.mkdir(mode=0o700)
        migration._write_durable_json(directory, "failure-x.json", {"a": 1})
        with self.assertRaises(FileExistsError):
            migration._write_durable_json(directory, "failure-x.json", {"a": 2})
        self.assertEqual(json.loads((directory / "failure-x.json").read_text()), {"a": 1})
        self.assertEqual(sorted(p.name for p in directory.iterdir()), ["failure-x.json"])

    def test_failed_evidence_persistence_preserves_original_classification(self):
        args = SimpleNamespace(
            target=self.root, descriptor=Path("d"), target_manifest_sha256="0" * 64,
            dispositions=Path("p"), authorize="x", backup_output=Path("o"), identity=Path("i"),
        )
        authorized = {"operationId": uuid.uuid4().hex}
        with mock.patch.object(migration, "authorize_historical_operation", return_value=authorized), \
             mock.patch.object(migration, "verified_tooling_identity", return_value={"toolingSha256": "c" * 64}), \
             mock.patch.object(migration, "stop_historical_source",
                               side_effect=ValueError("docker says no")), \
             mock.patch.object(migration, "persist_failure_evidence",
                               side_effect=OSError("disk full")), \
             mock.patch.object(migration, "read_operation_record", return_value=None), \
             mock.patch.object(migration, "inspect_operation", return_value={"state": "NONE"}):
            with self.assertRaisesRegex(
                    migration.MigrationBlocked,
                    r"stopped at stop-source: ValueError: <withheld: 14 characters, sha256 prefix [0-9a-f]{16}>; "
                    r"failure evidence not persisted \(OSError\)"):
                migration.migrate_destination(args)

    def test_prerequisite_states_distinguish_verified_blocked_and_unknown(self):
        descriptor = {"components": {"postgres": {"imageId": "sha256:pg"}}}
        with mock.patch.object(migration, "_verify_image_identity"), \
             mock.patch.object(migration, "_credential_key_from_inspect",
                               return_value=("key", b"key")), \
             mock.patch.object(migration, "_verify_ai_store"):
            result = migration.backup_prerequisites_before_shutdown(
                self.root, descriptor, Path("d"), [], None, None,
            )
        self.assertEqual(result["states"]["helper-image-identity"], "VERIFIED_BEFORE_SHUTDOWN")
        self.assertEqual(result["states"]["ai-store-validation-live"], "VERIFIED_BEFORE_SHUTDOWN")
        self.assertEqual(result["states"]["recovery-recipient-consistency"], "UNKNOWN")
        self.assertEqual(result["states"]["backup-destination-location"], "UNKNOWN")
        self.assertEqual(result["states"]["capacity-estimate"], "UNKNOWN")

        with mock.patch.object(migration, "_verify_image_identity",
                               side_effect=migration.MigrationBlocked("image changed")), \
             mock.patch.object(migration, "_credential_key_from_inspect",
                               return_value=("key", b"key")), \
             mock.patch.object(migration, "_verify_ai_store"):
            blocked = migration.backup_prerequisites_before_shutdown(
                self.root, descriptor, Path("d"), [], None, None,
            )
        self.assertEqual(blocked["states"]["helper-image-identity"], "BLOCKED")
        self.assertEqual(blocked["blockers"][0]["check"], "helper-image-identity")

    def test_stopped_source_checks_are_declared_not_passed(self):
        self.assertIn("postgres-control-data-clean-shutdown", migration.STOPPED_SOURCE_CHECKS)
        self.assertIn("volume-stream-encryption-and-reverification", migration.STOPPED_SOURCE_CHECKS)

    def _patched_loader(self, recipient):
        real = migration._recovery_module()

        @contextmanager
        def fake(identity):
            yield (self.root, identity, recipient)
        real.secure_identity = fake
        return mock.patch.object(migration, "_recovery_module", return_value=real)

    def _env(self, recipient_line):
        env = self.root / ".env"
        env.write_text("FRONTEND_PORT=18080\n" + recipient_line + "\nPOSTGRES_IMAGE=x\n")
        env.chmod(0o600)
        return env

    def test_recipient_is_written_only_when_unset_and_stays_private(self):
        recipient = "age1" + "q" * 58
        env = self._env("BACKUP_AGE_RECIPIENT=")
        identity = self.root / "identity"
        with self._patched_loader(recipient):
            report_only = migration.configure_backup_recipient(self.root, identity, write=False)
            self.assertEqual(report_only["result"], "RECIPIENT_NOT_CONFIGURED")
            self.assertNotIn("BACKUP_AGE_RECIPIENT=age1", env.read_text())
            written = migration.configure_backup_recipient(self.root, identity, write=True)
            self.assertEqual(written["result"], "RECIPIENT_CONFIGURED")
            again = migration.configure_backup_recipient(self.root, identity, write=True)
            self.assertEqual(again["result"], "RECIPIENT_CONSISTENT")
        text = env.read_text()
        self.assertIn(f"BACKUP_AGE_RECIPIENT={recipient}", text)
        self.assertIn("FRONTEND_PORT=18080", text)
        self.assertEqual(env.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("AGE-SECRET-KEY", text)

    def test_different_existing_recipient_is_never_replaced(self):
        recipient = "age1" + "q" * 58
        env = self._env("BACKUP_AGE_RECIPIENT=age1" + "z" * 58)
        with self._patched_loader(recipient):
            with self.assertRaisesRegex(migration.MigrationBlocked, "refusing to replace"):
                migration.configure_backup_recipient(self.root, self.root / "i", write=True)
        self.assertIn("z" * 58, env.read_text())



class ToolingProvenanceTest(unittest.TestCase):
    """Selected release -> installed release -> executing tooling, fail closed."""

    FILES = {
        "tools/standalone/historical_migration.py": b"migration v1\n",
        "tools/standalone/recovery.py": b"recovery v1\n",
        "tools/standalone/maintenance.py": b"maintenance v1\n",
        "tools/standalone/verify_manifest.py": b"verify v1\n",
        "tools/release/ghcr.py": b"release tooling\n",
    }

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="provenance-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "target"
        self.root.mkdir(mode=0o700)
        self.executing = self.base / "executing"
        self.executing.mkdir()
        for path, content in self.FILES.items():
            if path.startswith("tools/standalone/"):
                (self.executing / Path(path).name).write_bytes(content)
        for name in ("recovery.py", "maintenance.py", "verify_manifest.py"):
            (self.root / name).write_bytes(self.FILES[f"tools/standalone/{name}"])

    def _archive(self, members, inventory_entries):
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as tar:
            inventory = json.dumps({"schemaVersion": 1, "files": inventory_entries},
                                   sort_keys=True).encode()
            for name, content in [("manager-inventory.json", inventory), *members]:
                info = tarfile.TarInfo(name)
                info.size = len(content)
                tar.addfile(info, io.BytesIO(content))
        return archive.getvalue()

    def _release(self, archive_bytes=None, inventory_override=None, manifest_sha_override=None,
                 members=None):
        members = list(self.FILES.items()) if members is None else members
        inventory_entries = inventory_override or [
            {"path": path, "sha256": hashlib.sha256(content).hexdigest()}
            for path, content in self.FILES.items()
        ]
        archive_bytes = archive_bytes or self._archive(members, inventory_entries)
        asset = "devlog-deploy-v0.0.0-test.tar.gz"
        manifest = json.dumps({"artifacts": {"deploymentManager": {
            "asset": asset,
            "sha256": hashlib.sha256(archive_bytes).hexdigest(),
        }}}, sort_keys=True).encode()
        manifest_sha = hashlib.sha256(manifest).hexdigest()
        release = self.root / "releases" / (manifest_sha_override or manifest_sha)
        release.mkdir(parents=True, mode=0o700)
        (release / "release-manifest.json").write_bytes(manifest)
        (release / asset).write_bytes(archive_bytes)
        return manifest_sha

    def _reconcile(self, manifest_sha):
        return migration.verified_tooling_identity(
            self.root, manifest_sha, executing_dir=self.executing)

    def test_matching_release_reconciles_all_three_identities(self):
        identity = self._reconcile(self._release())
        self.assertTrue(identity["reconciled"])
        self.assertRegex(identity["toolingSha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(identity["executingSha256"]["tools/standalone/historical_migration.py"],
                         hashlib.sha256(self.FILES["tools/standalone/historical_migration.py"]).hexdigest())

    def test_missing_installed_release_fails_closed(self):
        with self.assertRaisesRegex(migration.MigrationBlocked, "installed release directory"):
            self._reconcile("0" * 64)

    def test_altered_release_manifest_fails_closed(self):
        manifest_sha = self._release()
        (self.root / "releases" / manifest_sha / "release-manifest.json").write_bytes(b"{}")
        with self.assertRaisesRegex(migration.MigrationBlocked, "does not match the selected identity"):
            self._reconcile(manifest_sha)

    def test_archive_not_identified_by_manifest_fails_closed(self):
        archive = self._archive(list(self.FILES.items()), [
            {"path": p, "sha256": hashlib.sha256(c).hexdigest()} for p, c in self.FILES.items()])
        manifest_sha = self._release(archive_bytes=archive)
        release = self.root / "releases" / manifest_sha
        (release / "devlog-deploy-v0.0.0-test.tar.gz").write_bytes(archive + b"tampered")
        with self.assertRaisesRegex(migration.MigrationBlocked, "not the selected official artifact"):
            self._reconcile(manifest_sha)

    def test_archive_member_differing_from_inventory_fails_closed(self):
        entries = [{"path": p, "sha256": hashlib.sha256(c).hexdigest()} for p, c in self.FILES.items()]
        members = [(p, b"changed\n" if p.endswith("recovery.py") else c) for p, c in self.FILES.items()]
        with self.assertRaisesRegex(migration.MigrationBlocked, "does not match manager-inventory"):
            self._reconcile(self._release(inventory_override=entries, members=members))

    def test_extra_archive_member_outside_inventory_fails_closed(self):
        members = list(self.FILES.items()) + [("tools/standalone/extra.py", b"extra\n")]
        entries = [{"path": p, "sha256": hashlib.sha256(c).hexdigest()} for p, c in self.FILES.items()]
        with self.assertRaisesRegex(migration.MigrationBlocked, "do not match manager-inventory"):
            self._reconcile(self._release(inventory_override=entries, members=members))

    def test_inventory_must_list_the_migration_tooling(self):
        entries = [{"path": p, "sha256": hashlib.sha256(c).hexdigest()}
                   for p, c in self.FILES.items() if "historical_migration" not in p]
        members = [(p, c) for p, c in self.FILES.items() if "historical_migration" not in p]
        with self.assertRaisesRegex(migration.MigrationBlocked, "does not list the migration tooling"):
            self._reconcile(self._release(inventory_override=entries, members=members))

    def test_installed_helper_drift_fails_closed(self):
        manifest_sha = self._release()
        (self.root / "recovery.py").write_bytes(b"drifted\n")
        with self.assertRaisesRegex(migration.MigrationBlocked, "installed:recovery.py"):
            self._reconcile(manifest_sha)

    def test_executing_migration_drift_fails_closed(self):
        manifest_sha = self._release()
        (self.executing / "historical_migration.py").write_bytes(b"local edit\n")
        with self.assertRaisesRegex(migration.MigrationBlocked, "executing:historical_migration.py"):
            self._reconcile(manifest_sha)

    def test_unsafe_archive_member_name_fails_closed(self):
        members = list(self.FILES.items()) + [("../escape.py", b"x\n")]
        entries = [{"path": p, "sha256": hashlib.sha256(c).hexdigest()} for p, c in self.FILES.items()]
        with self.assertRaisesRegex(migration.MigrationBlocked, "unsafe or unexpected member"):
            self._reconcile(self._release(inventory_override=entries, members=members))

    def test_inventory_with_unexpected_keys_fails_closed(self):
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as tar:
            raw = json.dumps({"schemaVersion": 1, "files": [], "extra": True}).encode()
            info = tarfile.TarInfo("manager-inventory.json")
            info.size = len(raw)
            tar.addfile(info, io.BytesIO(raw))
        with self.assertRaisesRegex(migration.MigrationBlocked, "unsupported shape"):
            self._reconcile(self._release(archive_bytes=archive.getvalue(), members=[]))

    def test_symlinked_release_directory_fails_closed(self):
        manifest_sha = self._release()
        real = self.root / "releases" / manifest_sha
        moved = self.base / "moved"
        real.rename(moved)
        real.symlink_to(moved, target_is_directory=True)
        with self.assertRaisesRegex(migration.MigrationBlocked, "installed release directory"):
            self._reconcile(manifest_sha)


class HistoricalPayloadPlanTest(unittest.TestCase):
    """Runs the real payload plan; the backup tests mock it, which hid a NameError."""

    def test_plan_builds_inline_key_material_from_its_argument(self):
        key = b"credential-key-material\n"
        fingerprint = "f" * 64
        descriptor = {"sourceFingerprint": fingerprint, "project": migration.PROJECT,
                      "components": {
            "keycloak": {"containerId": "keycloak-container"},
            **{service: {"mounts": [{"destination": destination, "type": "volume",
                                     "name": f"vol-{service}"}]}
               for service, destination in migration.PERSISTENT_TARGETS.items()},
        }}
        recovery = mock.Mock()
        recovery.volume_command.return_value = ["docker", "run"]
        with (mock.patch.object(migration, "_recovery_module", return_value=recovery),
              mock.patch.object(migration, "descriptor_from_inspect",
                                return_value={"sourceFingerprint": fingerprint}),
              mock.patch.object(migration, "_source_paths", return_value=[]),
              mock.patch.object(migration, "_snapshot_command",
                                return_value=(1, "a" * 64))):
            items, sources = migration._historical_payload_plan(
                descriptor, [], "helper:image", key)
        member = "source/secrets/devlog-credential-encryption"
        self.assertEqual(sources["inline"][member], key)
        key_item = next(item for item in items if item["path"] == member)
        self.assertEqual(key_item["sha256"], hashlib.sha256(key).hexdigest())
        self.assertEqual(key_item["size"], len(key))


if __name__ == "__main__":
    unittest.main()


class CommandLineParserTest(unittest.TestCase):
    """Every operator subcommand must build its parser and accept --help."""

    def _run(self, argv):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["historical_migration.py", *argv]):
            with contextlib.redirect_stdout(out):
                with self.assertRaises(SystemExit) as raised:
                    migration.main()
        return raised.exception.code, out.getvalue()

    def test_every_subcommand_builds_and_shows_help(self):
        code, listing = self._run(["--help"])
        self.assertEqual(code, 0)
        names = sorted(set(re.findall(r"^\s{4}([a-z][a-z-]+)\s", listing, re.MULTILINE)))
        self.assertGreaterEqual(len(names), 10, listing)
        for name in names:
            with self.subTest(subcommand=name):
                code, _ = self._run([name, "--help"])
                self.assertEqual(code, 0)


class RestoredRoleRotationTest(unittest.TestCase):
    """Real rotation logic; only the Docker exec boundary is replaced."""

    def _root(self, temporary, secret):
        root = Path(temporary) / "target"
        secrets_dir = root / "secrets"
        secrets_dir.mkdir(parents=True)
        secrets_dir.chmod(0o700)
        (secrets_dir / "devlog-db").write_bytes(secret.encode("ascii"))
        (secrets_dir / "devlog-db").chmod(0o600)
        return root

    def test_rotation_sends_password_over_stdin_and_verifies_login(self):
        new = "e" * 64
        calls = []

        def fake_run(argv, **kwargs):
            calls.append((argv, kwargs))
            stdout = b"1\n" if kwargs.get("stdout") == subprocess.PIPE else b""
            return subprocess.CompletedProcess(argv, 0, stdout=stdout)

        with tempfile.TemporaryDirectory() as temporary:
            root = self._root(temporary, new)
            with mock.patch.object(migration.subprocess, "run", side_effect=fake_run):
                migration.rotate_restored_database_role(root, "pg-container", "devlog", "oldpw")
        self.assertEqual(len(calls), 2)
        for argv, kwargs in calls:
            self.assertNotIn(new, " ".join(argv))
            self.assertNotIn("oldpw", " ".join(argv))
        self.assertIn(b"ALTER ROLE devlog WITH PASSWORD '" + new.encode() + b"';",
                      calls[0][1]["input"])
        self.assertTrue(calls[0][1]["input"].startswith(b"oldpw\n"))
        self.assertIn(new.encode() + b"\nSELECT 1;", calls[1][1]["input"])

    def test_failed_verification_blocks(self):
        def fake_run(argv, **kwargs):
            if kwargs.get("stdout") == subprocess.PIPE:
                return subprocess.CompletedProcess(argv, 2, stdout=b"")
            return subprocess.CompletedProcess(argv, 0, stdout=b"")

        with tempfile.TemporaryDirectory() as temporary:
            root = self._root(temporary, "f" * 64)
            with mock.patch.object(migration.subprocess, "run", side_effect=fake_run):
                with self.assertRaisesRegex(migration.MigrationBlocked, "does not authenticate"):
                    migration.rotate_restored_database_role(root, "pg", "devlog", "old")

    def test_non_contract_secret_blocks_before_any_database_contact(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = self._root(temporary, "short")
            with mock.patch.object(migration.subprocess, "run") as run:
                with self.assertRaisesRegex(migration.MigrationBlocked, "release secret contract"):
                    migration.rotate_restored_database_role(root, "pg", "devlog", "old")
            run.assert_not_called()
