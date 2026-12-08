import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest import mock

import recovery


AGE = shutil.which("age")
AGE_KEYGEN = shutil.which("age-keygen")


@unittest.skipUnless(AGE and AGE_KEYGEN, "age CLI is required")
class RecoveryArchiveTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="story0295-test-")
        self.root = Path(self.temp.name)
        self.identity = self.root / "identity"
        subprocess.run([AGE_KEYGEN, "-o", str(self.identity)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.identity.chmod(0o600)
        self.recipient = subprocess.check_output(
            [AGE_KEYGEN, "-y", str(self.identity)], text=True, stderr=subprocess.DEVNULL,
        ).strip()
        self.payload = b"disposable recovery fixture; never a production credential"

    def tearDown(self):
        self.temp.cleanup()

    def make_archive(self, *, payload=True, unsafe_path=None, nested_volume=None,
                     declare_missing=False, schema_version=1):
        member_name = unsafe_path or "installation/.project"
        members = []
        archive_bytes = io.BytesIO()
        with tarfile.open(fileobj=archive_bytes, mode="w") as archive:
            if payload:
                data = nested_volume if nested_volume is not None else self.payload
                info = tarfile.TarInfo(member_name)
                info.size = len(data)
                info.mode = 0o600
                archive.addfile(info, io.BytesIO(data))
                members.append({
                    "path": member_name, "size": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "mode": 0o600, "kind": "file",
                })
            elif declare_missing:
                members.append({
                    "path": member_name, "size": len(self.payload),
                    "sha256": hashlib.sha256(self.payload).hexdigest(),
                    "mode": 0o600, "kind": "file",
                })
            manifest = {
                "schemaVersion": schema_version,
                "backupSetId": "12345678-1234-1234-1234-123456789abc",
                "createdAt": "2026-12-08T00:00:00+00:00",
                "installationId": "devlog-0123456789abcdef",
                "release": {
                    "CORE_IMAGE": "fixture/core:test",
                    "AI_ENGINE_IMAGE": "fixture/ai:test",
                    "FRONTEND_IMAGE": "fixture/frontend:test",
                    "POSTGRES_IMAGE": "fixture/postgres:test",
                    "KEYCLOAK_IMAGE": "fixture/keycloak:test",
                },
                "platform": "linux/amd64",
                "ageVersion": "v1.2.1",
                "consistency": {
                    "mode": "fixture",
                    "startedAt": "2026-12-08T00:00:00+00:00",
                    "writersVerifiedStopped": True,
                },
                "payloads": members,
            }
            raw = (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode()
            info = tarfile.TarInfo("manifest.json")
            info.size = len(raw)
            info.mode = 0o600
            archive.addfile(info, io.BytesIO(raw))
        return archive_bytes.getvalue()

    def encrypt(self, raw, name="backup.age", recipient=None):
        target = self.root / name
        with target.open("wb") as output:
            result = subprocess.run(
                [AGE, "--encrypt", "--recipient", recipient or self.recipient],
                input=raw, stdout=output, stderr=subprocess.DEVNULL, check=False,
            )
        self.assertEqual(result.returncode, 0)
        return target

    def test_complete_authenticated_stream_and_embedded_manifest_verify(self):
        path = self.encrypt(self.make_archive())
        manifest = recovery.verify_file(path, self.identity)
        self.assertEqual(manifest["schemaVersion"], 1)
        self.assertEqual(manifest["payloads"][0]["sha256"], hashlib.sha256(self.payload).hexdigest())

    def test_wrong_recovery_identity_fails_closed(self):
        path = self.encrypt(self.make_archive())
        other = self.root / "wrong-identity"
        subprocess.run([AGE_KEYGEN, "-o", str(other)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with self.assertRaises(recovery.RecoveryError):
            recovery.verify_file(path, other)

    def test_truncation_and_ciphertext_tampering_fail(self):
        original = self.encrypt(self.make_archive())
        raw = original.read_bytes()
        for label, damaged in (
            ("truncated", raw[:-1]),
            ("tampered", raw[:len(raw) // 2] + bytes([raw[len(raw) // 2] ^ 1]) + raw[len(raw) // 2 + 1:]),
        ):
            with self.subTest(label=label):
                path = self.root / f"{label}.age"
                path.write_bytes(damaged)
                with self.assertRaises(recovery.RecoveryError):
                    recovery.verify_file(path, self.identity)

    def test_payload_missing_from_archive_but_claimed_by_manifest_fails(self):
        raw = self.make_archive(payload=False, declare_missing=True)
        path = self.encrypt(raw)
        with self.assertRaises(recovery.RecoveryError):
            recovery.verify_file(path, self.identity)

    def test_unsupported_format_version_fails_closed(self):
        path = self.encrypt(self.make_archive(schema_version=999))
        with self.assertRaises(recovery.RecoveryError):
            recovery.verify_file(path, self.identity)

    def test_required_volume_missing_from_inventory_fails(self):
        with self.assertRaises(recovery.RecoveryError):
            recovery.assert_restore_inventory({"payloads": []})

    def test_release_identity_must_match_protected_install_configuration(self):
        manifest = {"release": {
            "CORE_IMAGE": "fixture/core@sha256:" + "a" * 64,
            "AI_ENGINE_IMAGE": "fixture/ai@sha256:" + "b" * 64,
            "FRONTEND_IMAGE": "fixture/frontend@sha256:" + "c" * 64,
            "POSTGRES_IMAGE": "fixture/postgres@sha256:" + "d" * 64,
            "KEYCLOAK_IMAGE": "fixture/keycloak@sha256:" + "e" * 64,
        }}
        env = "\n".join(f"{key}={value}" for key, value in manifest["release"].items())
        recovery.validate_release_configuration(manifest, env.encode())
        with self.assertRaises(recovery.RecoveryError):
            recovery.validate_release_configuration(
                manifest, env.replace("CORE_IMAGE=fixture/core@", "CORE_IMAGE=changed/core@").encode())

    def test_nonempty_restore_destination_is_refused_without_modification(self):
        backup = self.root / "backup.age"
        backup.write_bytes(b"not read because destination preflight must fail first")
        destination = self.root / "existing"
        destination.mkdir()
        sentinel = destination / "keep.txt"
        sentinel.write_text("unchanged")
        args = type("Args", (), {
            "backup": str(backup),
            "identity": str(self.identity),
            "destination": str(destination),
        })()
        with self.assertRaises(recovery.RecoveryError):
            recovery.restore(args)
        self.assertEqual(sentinel.read_text(), "unchanged")

    def test_unsafe_outer_archive_path_fails(self):
        path = self.encrypt(self.make_archive(unsafe_path="installation/../../escape"))
        with self.assertRaises(recovery.RecoveryError):
            recovery.verify_file(path, self.identity)

    def test_volume_archive_rejects_path_traversal(self):
        nested = io.BytesIO()
        with tarfile.open(fileobj=nested, mode="w") as archive:
            payload = b"fixture"
            info = tarfile.TarInfo("../outside")
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))
        reader = io.BytesIO(nested.getvalue())
        with self.assertRaises(recovery.RecoveryError):
            recovery.validate_volume_stream(recovery.HashingReader(reader))

    def test_volume_archive_rejects_duplicate_and_unordered_paths(self):
        for paths in (("same", "same"), ("z-last", "a-first")):
            with self.subTest(paths=paths):
                nested = io.BytesIO()
                with tarfile.open(fileobj=nested, mode="w") as archive:
                    for path in paths:
                        info = tarfile.TarInfo(path)
                        info.size = 0
                        archive.addfile(info, io.BytesIO())
                with self.assertRaises(recovery.RecoveryError):
                    recovery.validate_volume_stream(
                        recovery.HashingReader(io.BytesIO(nested.getvalue())))

    def test_identity_temp_is_private_and_memory_locked(self):
        with recovery.secure_identity(self.identity) as (directory, staged, recipient):
            self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
            self.assertEqual(staged.stat().st_mode & 0o777, 0o600)
            self.assertEqual(recipient, self.recipient)

    def test_interrupted_backup_pipeline_removes_candidate_and_identity_staging(self):
        installation = self.root / "installation"
        (installation / "secrets").mkdir(parents=True)
        (installation / ".project").write_text("devlog-test0295\n")
        images = {
            "CORE_IMAGE": "fixture/core@sha256:" + "a" * 64,
            "AI_ENGINE_IMAGE": "fixture/ai@sha256:" + "b" * 64,
            "FRONTEND_IMAGE": "fixture/frontend@sha256:" + "c" * 64,
            "POSTGRES_IMAGE": "fixture/postgres@sha256:" + "d" * 64,
            "KEYCLOAK_IMAGE": "fixture/keycloak@sha256:" + "e" * 64,
        }
        env = {"BACKUP_AGE_RECIPIENT": self.recipient, **images}
        (installation / ".env").write_text(
            "\n".join(f"{key}={value}" for key, value in env.items()) + "\n")
        (installation / "compose.yaml").write_text("services: {}\n")
        for secret in (
            "postgres-bootstrap", "devlog-db", "keycloak-db",
            "keycloak-admin", "devlog-service-auth",
            "devlog-credential-encryption",
        ):
            (installation / "secrets" / secret).write_text("synthetic disposable test value\n")
        output = self.root / "failed-backup.age"
        args = type("Args", (), {
            "installation": str(installation),
            "output": str(output),
            "identity": str(self.identity),
        })()
        container_query = subprocess.CompletedProcess(
            args=["docker", "ps"], returncode=0, stdout=b"", stderr=b"")
        original_run = subprocess.run

        def run_with_disposable_docker_result(command, *args, **kwargs):
            if command and command[0] == "docker":
                return container_query
            return original_run(command, *args, **kwargs)

        temp_keys_before = set(Path("/dev/shm").glob("devlog-recovery-*"))
        with (
            mock.patch.object(recovery, "run_checked"),
            mock.patch.object(
                recovery.subprocess, "run", side_effect=run_with_disposable_docker_result),
            mock.patch.object(recovery, "validate_postgres_volume"),
            mock.patch.object(recovery, "validate_ai_volume"),
            mock.patch.object(
                recovery, "stream_command",
                return_value=(7, hashlib.sha256(b"fixture").hexdigest())),
            mock.patch.object(
                recovery, "stream_into_tar",
                side_effect=recovery.RecoveryError("injected snapshot interruption")),
        ):
            with self.assertRaises(recovery.RecoveryError):
                recovery.backup(args)

        self.assertFalse(output.exists())
        self.assertEqual(list(self.root.glob(".failed-backup.age.*.partial")), [])
        self.assertEqual(set(Path("/dev/shm").glob("devlog-recovery-*")), temp_keys_before)


if __name__ == "__main__":
    unittest.main()
