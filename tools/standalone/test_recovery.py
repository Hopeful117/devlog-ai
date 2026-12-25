import hashlib
import io
import json
import os
from pathlib import Path
import contextlib
import shutil
import subprocess
import stat
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

import recovery


AGE = shutil.which("age")
AGE_KEYGEN = shutil.which("age-keygen")


class PersistentAgeDependencyTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="age-dependency-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.system_bin = self.root / "system-bin"
        self.system_bin.mkdir(mode=0o700)

    def install_fixture_tool(self, name):
        path = self.system_bin / name
        path.write_text("#!/bin/sh\nexit 0\n")
        path.chmod(0o700)
        return path

    def test_resolver_accepts_only_root_managed_persistent_directory_executable(self):
        executable = self.install_fixture_tool("age")
        resolved = recovery.persistent_executable(
            "age", search_dirs=(self.root / "absent-bin", self.system_bin),
            expected_uid=os.geteuid(),
        )
        self.assertEqual(Path(resolved), executable.resolve())

    def test_resolver_rejects_writable_or_non_executable_dependency(self):
        executable = self.install_fixture_tool("age")
        executable.chmod(0o777)
        with self.assertRaisesRegex(recovery.RecoveryError, "root-owned, non-writable"):
            recovery.persistent_executable(
                "age", search_dirs=(self.system_bin,), expected_uid=os.geteuid(),
            )
        executable.chmod(0o600)
        with self.assertRaisesRegex(recovery.RecoveryError, "root-owned, non-writable"):
            recovery.persistent_executable(
                "age", search_dirs=(self.system_bin,), expected_uid=os.geteuid(),
            )

    def test_ambient_path_temporary_binary_is_not_an_operational_dependency(self):
        temp_age = self.install_fixture_tool("age")
        temp_keygen = self.install_fixture_tool("age-keygen")
        empty_system_bin = self.root / "missing-system-bin"
        empty_system_bin.mkdir(mode=0o700)
        with (
            mock.patch.object(recovery, "AGE_SYSTEM_DIRS", (empty_system_bin,)),
            mock.patch.object(recovery.shutil, "which", side_effect=lambda name: {
                "age": str(temp_age), "age-keygen": str(temp_keygen),
            }.get(name)),
        ):
            with self.assertRaisesRegex(
                    recovery.RecoveryError, "persistent age is required; install it"):
                recovery.age_binary()

    def test_age_and_age_keygen_must_share_a_persistent_installation(self):
        other_bin = self.root / "other-system-bin"
        other_bin.mkdir(mode=0o700)
        age = self.install_fixture_tool("age")
        keygen = other_bin / "age-keygen"
        keygen.write_text("#!/bin/sh\nexit 0\n")
        keygen.chmod(0o700)
        with (
            mock.patch.object(
                recovery, "persistent_executable", return_value=str(keygen),
            ),
            self.assertRaisesRegex(
                recovery.RecoveryError, "same persistent installation",
            ),
        ):
            recovery.age_keygen_binary(str(age))

    def test_age_version_requirement_is_enforced_without_installing_or_downloading(self):
        with (
            mock.patch.object(recovery, "persistent_executable", side_effect=[
                "/usr/local/bin/age", "/usr/local/bin/age-keygen",
            ]),
            mock.patch.object(recovery.subprocess, "check_output", return_value=b"v1.2.0"),
        ):
            with self.assertRaisesRegex(recovery.RecoveryError, "age v1.2.1 or later"):
                recovery.age_binary()


@unittest.skipUnless(AGE and AGE_KEYGEN, "age CLI is required")
class RecoveryArchiveTest(unittest.TestCase):
    def setUp(self):
        # These tests exercise actual age encryption/recovery streams. Resolver
        # policy is covered separately above; keep the disposable tools scoped
        # to this test process instead of installing them on the host.
        tools = {"age": AGE, "age-keygen": AGE_KEYGEN}
        self.tools_patch = mock.patch.object(
            recovery, "persistent_executable",
            side_effect=lambda name, *args, **kwargs: tools[name],
        )
        self.tools_patch.start()
        self.addCleanup(self.tools_patch.stop)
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
                     declare_missing=False, schema_version=1, extra_payload_count=0):
        member_name = unsafe_path or "installation/.project"
        members = []
        archive_bytes = io.BytesIO()
        # Match production, which writes the encrypted backup as a pipe.
        with tarfile.open(fileobj=archive_bytes, mode="w|") as archive:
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
            for index in range(extra_payload_count):
                name = f"installation/extra/{index:03d}.bin"
                data = bytes([index % 251]) * (10 * 1024 + index)
                info = tarfile.TarInfo(name)
                info.size = len(data)
                info.mode = 0o600
                archive.addfile(info, io.BytesIO(data))
                members.append({
                    "path": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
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

    def test_large_streaming_archive_consumes_tar_padding_before_authenticated_eof(self):
        path = self.encrypt(self.make_archive(extra_payload_count=100))
        manifest = recovery.verify_file(path, self.identity)
        self.assertEqual(len(manifest["payloads"]), 101)

    def test_nonzero_bytes_after_tar_end_marker_are_rejected(self):
        raw = self.make_archive(extra_payload_count=100) + b"unexpected trailing bytes"
        path = self.encrypt(raw)
        with self.assertRaisesRegex(recovery.RecoveryError, "data follows the embedded manifest"):
            recovery.verify_file(path, self.identity)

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

    def test_development_runtime_identity_uses_retained_candidate_subjects(self):
        root = self.root / "development-install"
        release_dir = None
        retained = root / "development-candidates" / "candidate-staging"
        retained.mkdir(parents=True)
        image_digests = {
            "core": "1" * 64, "ai-engine": "2" * 64, "frontend": "3" * 64,
        }
        release = {
            "artifacts": {
                "images": {
                    name: f"ghcr.io/hopeful117/devlog-ai-release-{name}@sha256:{value}"
                    for name, value in image_digests.items()
                },
            },
            "infrastructure": {"images": {
                "postgres": {"image": "pgvector/pg17@sha256:" + "4" * 64},
                "keycloak": {"image": "quay.io/keycloak/keycloak:26.0@sha256:" + "5" * 64},
            }},
        }
        release_raw = json.dumps(release).encode()
        digest = hashlib.sha256(release_raw).hexdigest()
        release_dir = root / "releases" / digest
        release_dir.mkdir(parents=True)
        (release_dir / "release-manifest.json").write_bytes(release_raw)
        artifacts = {
            name: {
                "digest": "sha256:" + value,
                "reference": f"ghcr.io/hopeful117/devlog-ai-development-{name}@sha256:{value}",
            }
            for name, value in image_digests.items()
        }
        for index, name in enumerate(
                ("mcp", "standalone", "deploymentManager", "compatibilityReport", "releaseManifest"),
                start=6):
            payload = name.encode()
            artifacts[name] = {"digest": "sha256:" + hashlib.sha256(payload).hexdigest()}
            (retained / f"{name}.artifact").write_bytes(payload)
        artifacts["releaseManifest"]["digest"] = "sha256:" + hashlib.sha256(release_raw).hexdigest()
        candidate_raw = (
            json.dumps(
                {
                    "channel": "DEVELOPMENT", "artifacts": artifacts,
                    "compatibility": {
                        "evidenceSha256": artifacts["compatibilityReport"]["digest"],
                        "predecessorManifestSha256": "sha256:" + "9" * 64,
                    },
                },
                ensure_ascii=True, sort_keys=True, separators=(",", ":"),
            ) + "\n"
        ).encode()
        candidate_digest = hashlib.sha256(candidate_raw).hexdigest()
        final_retained = retained.parent / candidate_digest
        retained.rename(final_retained)
        retained = final_retained
        (retained / "candidate-manifest.json").write_bytes(candidate_raw)
        (retained / "releaseManifest.artifact").write_bytes(release_raw)
        evidence = {
            "candidateManifestSha256": "sha256:" + candidate_digest,
            "attestations": [
                {"subject": label, "verificationResult": []}
                for label in (
                    "candidate-manifest", "payload", "core", "ai-engine", "frontend",
                )
            ],
        }
        evidence_raw = (
            json.dumps(evidence, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode()
        (retained / "verification-evidence.json").write_bytes(evidence_raw)
        marker = {
            "schemaVersion": 1, "channel": "DEVELOPMENT",
            "candidateManifestSha256": candidate_digest,
            "releaseManifestSha256": digest,
            "operationsManifestSha256": "c" * 64,
            "installationScope": "DISPOSABLE",
        }
        root.mkdir(exist_ok=True)
        (root / ".env").write_text("")
        policy_raw = json.dumps({
            "schemaVersion": 1, "enabled": True, "scope": "DISPOSABLE",
        }).encode()
        (root / ".development-policy.json").write_bytes(policy_raw)
        (root / ".active-release").write_text(digest + "\n")
        (root / ".active-development-target.json").write_text(json.dumps(marker))
        observed = recovery.effective_release_values(root)
        expected = {
            f"{name.upper().replace('-', '_')}_IMAGE":
                artifacts[name]["reference"] for name in image_digests
        }
        self.assertEqual({name: observed[name] for name in expected}, expected)
        backup_manifest = {"release": {
            **expected,
            "POSTGRES_IMAGE": release["infrastructure"]["images"]["postgres"]["image"],
            "KEYCLOAK_IMAGE": release["infrastructure"]["images"]["keycloak"]["image"],
        }}
        protected = "\n".join(f"{key}={value}" for key, value in backup_manifest["release"].items()).encode()
        recovery.validate_release_configuration(
            backup_manifest, protected, (digest + "\n").encode(), release_raw,
            json.dumps(marker).encode(), candidate_raw, evidence_raw, policy_raw,
        )
        marker["candidateManifestSha256"] = "0" * 64
        (root / ".active-development-target.json").write_text(json.dumps(marker))
        with self.assertRaisesRegex(recovery.RecoveryError, "recovery evidence"):
            recovery.effective_release_values(root)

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

    def test_backup_fails_closed_when_writer_remains_after_quiescence(self):
        installation = self.root / "writer-installation"
        installation.mkdir()
        (installation / ".project").write_text("devlog-writer0295\n")
        (installation / ".env").write_text("fixture=true\n")
        (installation / "recovery.py").write_text("# disposable harness\n")
        (installation / "backup.sh").write_bytes(
            (Path(recovery.__file__).parent / "backup.sh").read_bytes())
        (installation / "backup.sh").chmod(0o755)
        compose_log = self.root / "compose.log"
        python_bin = self.root / "bin"
        python_bin.mkdir()
        (installation / "secrets").mkdir()
        secret_value = "SYNTHETIC_SECRET_SHOULD_NOT_APPEAR"
        for secret in (
            "postgres-bootstrap", "devlog-db", "keycloak-db",
            "keycloak-admin", "devlog-service-auth",
            "devlog-credential-encryption",
        ):
            (installation / "secrets" / secret).write_text(secret_value)
        compose = installation / "compose.sh"
        compose.write_text(
            "#!/bin/sh\n"
            "set -eu\n"
            "case \"$1\" in\n"
            "  ps) printf '%s\\n' '{\"Service\":\"core\",\"State\":\"running\"}' ;;\n"
            "  stop|start) printf '%s:%s\\n' \"$1\" \"$2\" >> \"$COMPOSE_LOG\" ;;\n"
            "  *) exit 0 ;;\n"
            "esac\n")
        compose.chmod(0o755)
        shutil.copyfile(Path(__file__).with_name("maintenance.py"), installation / "maintenance.py")
        real_python = shutil.which("python3")
        wrapper = python_bin / "python3"
        wrapper.write_text(
            f"#!{real_python}\n"
            "import os, sys\n"
            "args = sys.argv[1:]\n"
            "if args[:2] == ['-I', '-B']: args = ['-I'] + args[2:]\n"
            "real = os.environ['REAL_PYTHON']\n"
            "if len(args) >= 2 and args[0] == '-I' and args[1] == '-':\n"
            "    raise SystemExit(0)  # disposable preflight stub\n"
            "if len(args) >= 3 and args[0] == '-I' and args[1].endswith('recovery.py') and args[2] == 'backup':\n"
            "    open(os.environ['SNAPSHOT_MARKER'], 'w').write('snapshot started')\n"
            "    raise SystemExit(0)\n"
            "os.execv(real, [real, *args])\n")
        wrapper.chmod(0o755)
        output = self.root / "writer-backup.age"
        result = subprocess.run(
            [str(installation / "backup.sh"), str(output), str(self.identity)],
            capture_output=True,
            text=True,
            check=False,
            env={
                **os.environ,
                "PATH": f"{python_bin}:{os.environ['PATH']}",
                "REAL_PYTHON": real_python,
                "COMPOSE_LOG": str(compose_log),
                "SNAPSHOT_MARKER": str(self.root / "snapshot-started"),
            },
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("one or more Compose writers remain running", result.stderr)
        self.assertNotIn(secret_value, result.stderr)
        self.assertNotIn("VERIFIED", result.stdout)
        self.assertFalse(output.exists())
        self.assertFalse((self.root / "snapshot-started").exists())
        self.assertIn("stop:core", compose_log.read_text())
        self.assertIn("start:core", compose_log.read_text())

    def test_backup_cannot_report_success_when_final_directory_sync_fails(self):
        installation = self.root / "sync-installation"
        installation.mkdir()
        (installation / ".project").write_text("devlog-sync0296\n")
        for name in ("maintenance.py", "backup.sh"):
            shutil.copyfile(Path(recovery.__file__).with_name(name), installation / name)
        compose = installation / "compose.sh"
        compose.write_text("#!/bin/sh\nexit 0\n")
        for name in ("backup.sh", "compose.sh"):
            (installation / name).chmod(0o700)
        output = self.root / "candidate.age"
        real_python = shutil.which("python3")
        bin_path = self.root / "bin"
        bin_path.mkdir()
        wrapper = bin_path / "python3"
        wrapper.write_text(f"""#!{real_python}
import os
from pathlib import Path
import sys

args = sys.argv[1:]
if args[:2] == ["-I", "-B"]: args = ["-I"] + args[2:]
if args[:2] == ["-I", "-"]:
    if "os.fsync" in sys.stdin.read():
        assert Path(os.environ["FINAL_PATH"]).read_bytes() == b"encrypted fixture"
        raise SystemExit(1)
    raise SystemExit(0)
if args[0] == "-I" and args[1].endswith("recovery.py") and args[2] == "backup":
    Path(args[args.index("--output") + 1]).write_bytes(b"encrypted fixture")
    raise SystemExit(0)
os.execv(sys.executable, [sys.executable, *args])
""")
        wrapper.chmod(0o700)
        result = subprocess.run(
            [str(installation / "backup.sh"), str(output), str(self.identity)], capture_output=True,
            env={**os.environ, "PATH": f"{bin_path}:{os.environ['PATH']}", "FINAL_PATH": str(output)},
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"final backup path durability could not be verified", result.stderr)
        self.assertNotIn(b"VERIFIED", result.stdout)
        self.assertEqual(list(self.root.glob(".candidate.age.candidate.*")), [])

    def make_restore_failure_backup(self, *, padding=0):
        release = {
            "CORE_IMAGE": "fixture/core@sha256:" + "a" * 64,
            "AI_ENGINE_IMAGE": "fixture/ai@sha256:" + "b" * 64,
            "FRONTEND_IMAGE": "fixture/frontend@sha256:" + "c" * 64,
            "POSTGRES_IMAGE": "fixture/postgres@sha256:" + "d" * 64,
            "KEYCLOAK_IMAGE": "fixture/keycloak@sha256:" + "e" * 64,
        }
        installation = {
            ".project": b"devlog-test0295\n",
            ".env": ("\n".join(f"{key}={value}" for key, value in release.items())
                     + "\n").encode(),
            "compose.yaml": b"services: {}\n",
            "compose.sh": b"#!/bin/sh\nexit 0\n",
            "secrets/postgres-bootstrap": b"synthetic fixture\n",
            "secrets/devlog-db": b"synthetic fixture\n",
            "secrets/keycloak-db": b"synthetic fixture\n",
            "secrets/keycloak-admin": b"synthetic fixture\n",
            "secrets/devlog-service-auth": b"synthetic fixture\n",
            "secrets/devlog-credential-encryption": b"synthetic fixture\n",
            "development-candidates/candidate/candidate-manifest.json": b"{}\n",
        }
        payloads = []
        archive_bytes = io.BytesIO()
        with tarfile.open(fileobj=archive_bytes, mode="w") as archive:
            for name, data in installation.items():
                path = f"installation/{name}"
                info = tarfile.TarInfo(path)
                info.size = len(data)
                info.mode = 0o755 if name == "compose.sh" else 0o600
                archive.addfile(info, io.BytesIO(data))
                payloads.append({
                    "path": path, "size": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "mode": info.mode, "kind": "file",
                })
            for volume_name in recovery.VOLUME_NAMES:
                nested_bytes = io.BytesIO()
                with tarfile.open(fileobj=nested_bytes, mode="w") as nested:
                    marker = b"fixture"
                    info = tarfile.TarInfo("sentinel")
                    info.size = len(marker)
                    nested.addfile(info, io.BytesIO(marker))
                data = nested_bytes.getvalue()
                path = f"volumes/{volume_name}.tar"
                info = tarfile.TarInfo(path)
                info.size = len(data)
                info.mode = 0o600
                archive.addfile(info, io.BytesIO(data))
                payloads.append({
                    "path": path, "size": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "mode": 0o600, "kind": "docker-volume-tar",
                })
            manifest = {
                "schemaVersion": 1,
                "backupSetId": "12345678-1234-1234-1234-123456789abc",
                "createdAt": "2026-12-08T00:00:00+00:00",
                "installationId": "devlog-test0295",
                "release": release,
                "platform": "linux/amd64",
                "ageVersion": "v1.2.1",
                "consistency": {
                    "mode": "fixture",
                    "startedAt": "2026-12-08T00:00:00+00:00",
                    "writersVerifiedStopped": True,
                },
                "payloads": payloads,
            }
            raw_manifest = (
                json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n"
            ).encode()
            info = tarfile.TarInfo("manifest.json")
            info.size = len(raw_manifest)
            info.mode = 0o600
            archive.addfile(info, io.BytesIO(raw_manifest))
        return self.encrypt(archive_bytes.getvalue() + bytes(padding), name="restore-failure.age"), manifest

    def test_post_start_restore_failure_quarantines_and_stops_isolated_services(self):
        backup, _manifest = self.make_restore_failure_backup()
        destination = self.root / "isolated-failed-restore"
        source_installation = self.root / "untouched-source"
        source_installation.mkdir()
        source_sentinel = source_installation / "sentinel.txt"
        source_sentinel.write_text("unchanged source fixture\n")
        source_before = source_sentinel.read_bytes()
        started_projects = []
        stopped_projects = []
        compose_roots = []

        def fake_run(command, *args, **kwargs):
            if command[:4] == ["docker", "compose", "version", "--short"]:
                return subprocess.CompletedProcess(command, 0, stdout=b"v2.24.0\n", stderr=b"")
            if command[:3] == ["docker", "image", "inspect"]:
                return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")
            if command and command[0].endswith("/compose.sh"):
                if command[1] == "up":
                    started_projects.append(kwargs["env"]["DEVLOG_COMPOSE_PROJECT"])
                elif command[1] == "stop":
                    stopped_projects.append(kwargs["env"]["DEVLOG_COMPOSE_PROJECT"])
                return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")
            return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")

        def consume_volume(payload, *_args, **_kwargs):
            while payload.read(recovery.CHUNK):
                pass

        def fake_compose_cli(root, *_args, **_kwargs):
            compose_roots.append(Path(root).resolve())
            return subprocess.CompletedProcess([], 0, stdout=b"", stderr=b"")

        args = type("Args", (), {
            "backup": str(backup),
            "identity": str(self.identity),
            "destination": str(destination),
        })()
        standard_output = io.StringIO()
        with (
            mock.patch.object(recovery, "age_binary", return_value=AGE),
            mock.patch.object(recovery, "assert_isolated_destination"),
            mock.patch.object(recovery, "run_checked"),
            mock.patch.object(recovery, "compose_cli", side_effect=fake_compose_cli),
            mock.patch.object(recovery, "extract_volume_member", side_effect=consume_volume),
            mock.patch.object(recovery, "return_volumes_to_services"),
            mock.patch.object(recovery, "prepare_restored_role_model",
                              return_value={"action": "PRESERVED_COMPLIANT", "evidence": "x"}),
            mock.patch.object(recovery, "isolated_checks",
                              side_effect=recovery.RecoveryError("injected post-start verification failure")),
            mock.patch.object(recovery.subprocess, "run", side_effect=fake_run),
            contextlib.redirect_stdout(standard_output),
        ):
            with self.assertRaisesRegex(recovery.RecoveryError, "injected post-start"):
                recovery.restore(args)

            self.assertTrue((destination / "RECOVERY-QUARANTINED").is_file())
            # PostgreSQL starts first, then the remaining services: two up calls, one stop on failure.
            self.assertEqual(len(started_projects), 2)
            self.assertEqual(stopped_projects, started_projects[:1])
            self.assertTrue(compose_roots)
            self.assertEqual(set(compose_roots), {destination.resolve()})
            self.assertNotIn("VERIFIED_ISOLATED_RESTORE", standard_output.getvalue())
            self.assertEqual(source_sentinel.read_bytes(), source_before)

            with self.assertRaisesRegex(recovery.RecoveryError, "new, empty path"):
                recovery.restore(args)
            self.assertEqual(len(started_projects), 2)



    def test_fresh_cluster_restore_starts_postgres_then_reconstructs_before_other_services(self):
        # Exercise both authenticated passes with zero padding beyond tarfile's read buffer.
        backup, _manifest = self.make_restore_failure_backup(padding=32768)
        destination = self.root / "fresh-order"
        events = []

        def fake_run(command, *args, **kwargs):
            if command[:4] == ["docker", "compose", "version", "--short"]:
                return subprocess.CompletedProcess(command, 0, stdout=b"v2.24.0\n", stderr=b"")
            if command and command[0].endswith("/compose.sh") and command[1] == "up":
                events.append(("up", "postgres" if "postgres" in command else "rest"))
            return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")

        def fake_reconstruct(root, project, manifest):
            events.append(("reconstruct", None))
            return {"action": "FRESH_CLUSTER", "evidence": "fresh-cluster-reconstruction.json",
                    "result": "LEAST_PRIVILEGED"}

        def fake_checks(*_args):
            return {"postgres": "VERIFIED"}

        args = type("Args", (), {
            "backup": str(backup), "identity": str(self.identity),
            "destination": str(destination), "normalize_historical_roles": False, "fresh_cluster": True,
        })()
        with (
            mock.patch.object(recovery, "age_binary", return_value=AGE),
            mock.patch.object(recovery, "assert_isolated_destination"),
            mock.patch.object(recovery, "run_checked"),
            mock.patch.object(recovery, "compose_cli",
                              return_value=subprocess.CompletedProcess([], 0, stdout=b"", stderr=b"")),
            mock.patch.object(recovery, "extract_volume_member",
                              side_effect=lambda payload, *_a, **_k: payload.read()),
            mock.patch.object(recovery, "return_volumes_to_services",
                              side_effect=lambda *_: events.append(("return volumes", None))),
            mock.patch.object(recovery, "prepare_restored_role_model") as prepare,
            mock.patch.object(recovery, "reconstruct_fresh_cluster", side_effect=fake_reconstruct),
            mock.patch.object(recovery, "isolated_checks", side_effect=fake_checks),
            mock.patch.object(recovery, "assert_fresh_target"),
            mock.patch.object(recovery.subprocess, "run", side_effect=fake_run),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            # A usual umask, so that a folder left to the default mode is visible to this test.
            self.addCleanup(os.umask, os.umask(0o022))
            recovery.restore(args)

        # The next Development update refuses a candidate folder that others can read.
        folders = {path.relative_to(destination).as_posix(): stat.S_IMODE(path.stat().st_mode)
                   for path in destination.rglob("*") if path.is_dir()}
        self.assertLessEqual({"secrets", "development-candidates", "development-candidates/candidate"}, set(folders))
        self.assertEqual({name: oct(mode) for name, mode in folders.items() if mode != 0o700}, {})
        prepare.assert_not_called()
        self.assertEqual(events, [("return volumes", None), ("up", "postgres"), ("reconstruct", None),
                                  ("up", "rest")])
        self.assertFalse((destination / "RECOVERY-IN-PROGRESS").exists())

    def test_fresh_cluster_and_historical_normalization_are_mutually_exclusive(self):
        backup, _manifest = self.make_restore_failure_backup()
        destination = self.root / "fresh-and-normalize"
        args = type("Args", (), {
            "backup": str(backup), "identity": str(self.identity),
            "destination": str(destination), "normalize_historical_roles": True, "fresh_cluster": True,
        })()
        with mock.patch.object(recovery, "age_binary", return_value=AGE):
            with self.assertRaisesRegex(recovery.RecoveryError, "mutually exclusive"):
                recovery.restore(args)
        self.assertFalse(destination.exists())

    def test_fresh_cluster_source_volume_is_separate_and_postgres_data_stays_empty(self):
        mounts = []

        def fake_popen(command, **_kwargs):
            mounts.append(command)
            stdin = io.BytesIO()

            class Process:
                def __init__(self):
                    self.stdin = stdin

                def wait(self):
                    return 0

                def kill(self):
                    pass

            return Process()

        def fake_effective_release_values(_root):
            return {"POSTGRES_IMAGE": "fixture/postgres@sha256:" + "d" * 64}

        for fresh, logical, expected in (
            (True, "postgres-data", "dlrestore-test_postgres-source"),
            (True, "keycloak-data", "dlrestore-test_keycloak-data"),
            (False, "postgres-data", "dlrestore-test_postgres-data"),
        ):
            mounts.clear()
            with (
                mock.patch.object(recovery.subprocess, "Popen", side_effect=fake_popen),
                mock.patch.object(recovery.subprocess, "run",
                                  return_value=subprocess.CompletedProcess([], 1, stdout=b"", stderr=b"")),
                mock.patch.object(recovery, "effective_release_values", side_effect=fake_effective_release_values),
            ):
                recovery.extract_volume_member(io.BytesIO(b"x"), self.root, "dlrestore-test",
                                               f"volumes/{logical}.tar", fresh_source=fresh)
            mount = [part for part in mounts[0] if part.startswith("type=volume,")]
            self.assertEqual(mount, [f"type=volume,source={expected},target=/restore"])

    def return_volumes(self, *, account=b"999:999\n", chown=0, remaining=b"", observed=0):
        commands = []

        def fake_run(command, **_kwargs):
            commands.append(command)
            if "chown" in command:
                return subprocess.CompletedProcess(command, chown, stdout=b"")
            if "find" in command:
                return subprocess.CompletedProcess(command, observed, stdout=remaining)
            return subprocess.CompletedProcess(command, 0, stdout=account)

        images = {"POSTGRES_IMAGE": "postgres@sha256:a", "CORE_IMAGE": "core@sha256:b",
                  "AI_ENGINE_IMAGE": "ai@sha256:c"}
        with (mock.patch.object(recovery.subprocess, "run", side_effect=fake_run),
              mock.patch.object(recovery, "effective_release_values", return_value=images)):
            return recovery.return_volumes_to_services(self.root, "dlrestore-test"), commands

    def test_restored_volumes_return_to_the_account_their_own_image_declares(self):
        owners, commands = self.return_volumes()
        self.assertEqual(owners, {"ai-data": "999:999", "core-workspaces": "999:999"})
        changes = [command for command in commands if "chown" in command]
        self.assertEqual([part for command in changes for part in command if part.startswith("type=volume,")],
                         ["type=volume,source=dlrestore-test_ai-data,target=/restore",
                          "type=volume,source=dlrestore-test_core-workspaces,target=/restore"])
        for command in changes:
            # -h: a symbolic link inside the volume is changed itself, never what it points to.
            self.assertEqual(command[-4:], ["-R", "-h", "999:999", "/restore"])
        for command in commands:
            self.assertIn("--pull=never", command)
            self.assertEqual(command[command.index("--network") + 1], "none")
        checks = [command for command in commands if "find" in command]
        self.assertEqual([command[command.index("find") + 1] for command in checks], ["ai@sha256:c", "core@sha256:b"])
        for command in checks:
            self.assertNotIn("--user", command)
            self.assertTrue(any(part.endswith(",readonly") for part in command))

    def test_restore_refuses_volumes_that_did_not_return_to_their_service(self):
        for account in (b"", b"0:0\n", b"999:0\n", b"devlog\n", b"999:999 /etc\n"):
            with self.subTest(account=account), self.assertRaisesRegex(recovery.RecoveryError, "service account"):
                self.return_volumes(account=account)
        for outcome in ({"chown": 1}, {"remaining": b"/restore/left"}, {"observed": 1}):
            with self.subTest(outcome=outcome), self.assertRaisesRegex(recovery.RecoveryError, "returned to its service"):
                self.return_volumes(**outcome)

    def test_fresh_cluster_reconstruction_removes_source_helper_on_refusal(self):
        commands = []
        source_root = self.root / "fresh-reconstruction"
        source_root.mkdir()

        def fake_run(command, *args, **kwargs):
            commands.append(list(command))
            if command[:2] == ["docker", "inspect"]:
                return subprocess.CompletedProcess(
                    command, 0, stdout=b"/dlrestore-test-logical-source|dlrestore-test_postgres-source;", stderr=b"")
            if command[:3] == ["docker", "volume", "inspect"]:
                return subprocess.CompletedProcess(command, 0, stdout=b"dlrestore-test_postgres-source\n",
                                                   stderr=b"")
            return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")

        def fake_sql(runner, database, statement):
            if "devlog_installation.identity" in statement:
                return ["devlog-0000000000000000"]
            return []

        manifest = {"backupSetId": "b", "installationId": "devlog-cda8c6278d8748ec"}
        with (
            mock.patch.object(recovery, "effective_release_values",
                              return_value={"POSTGRES_IMAGE": "fixture/postgres@sha256:" + "d" * 64}),
            mock.patch.object(recovery.subprocess, "run", side_effect=fake_run),
            mock.patch.object(recovery, "_sql", side_effect=fake_sql),
            mock.patch.object(recovery.time, "sleep"),
            mock.patch.object(recovery, "compose_cli",
                              return_value=subprocess.CompletedProcess([], 0, stdout=b"a" * 64 + b"\n",
                                                                       stderr=b"")),
        ):
            with self.assertRaisesRegex(recovery.RecoveryError, "does not match the authenticated backup"):
                recovery.reconstruct_fresh_cluster(source_root, "dlrestore-test", manifest)

        self.assertIn(["docker", "rm", "-f", "-v", "dlrestore-test-logical-source"], commands)
        self.assertIn(["docker", "volume", "rm", "dlrestore-test_postgres-source"], commands)
        self.assertFalse((source_root / "recovery-reports").exists())

    def test_fresh_cluster_streams_without_persistent_dump_files(self):
        dump_commands = []
        original_popen = subprocess.Popen

        class FakeStream:
            def __init__(self):
                self.closed = False

            def close(self):
                self.closed = True

        class FakeDump:
            def __init__(self, command, **_kwargs):
                dump_commands.append(command)
                self.stdout = FakeStream()

            def wait(self):
                return 0

            def poll(self):
                return 0

        class FakeRestore:
            def __init__(self, command, **_kwargs):
                dump_commands.append(command)

            def wait(self):
                return 0

            def poll(self):
                return 0

        with mock.patch.object(recovery.subprocess, "Popen", side_effect=lambda c, **k: (
                FakeDump(c, **k) if "pg_dump" in c else FakeRestore(c, **k))):
            self.assertEqual(recovery._stream_database("src", "dst", "devlog_ai"), (0, 0, []))
        self.assertTrue(all("-f" not in command for command in dump_commands))
        self.assertTrue(all(not any(part.endswith(".dump") for part in command) for command in dump_commands))
        self.assertIs(original_popen, subprocess.Popen)


    def test_failed_owned_removal_is_reported_not_ignored(self):
        failures = []

        def fake_run(command, *args, **kwargs):
            if command[:2] == ["docker", "inspect"]:
                return subprocess.CompletedProcess(command, 0, stdout=b"/src|vol;", stderr=b"")
            if command[:3] == ["docker", "volume", "inspect"]:
                return subprocess.CompletedProcess(command, 0, stdout=b"vol\n", stderr=b"")
            if command[:2] == ["docker", "ps"]:
                return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")
            return subprocess.CompletedProcess(command, 1, stdout=b"", stderr=b"injected removal failure")

        with mock.patch.object(recovery.subprocess, "run", side_effect=fake_run):
            recovery._remove_owned_resources("src", "vol", failures)
        self.assertIn("source helper removal failed", failures)
        self.assertIn("source volume removal failed", failures)

    def test_foreign_helper_is_not_removed(self):
        failures = []
        commands = []

        def fake_run(command, *args, **kwargs):
            commands.append(list(command))
            if command[:2] == ["docker", "inspect"]:
                return subprocess.CompletedProcess(command, 0, stdout=b"/other|vol;", stderr=b"")
            return subprocess.CompletedProcess(command, 1, stdout=b"", stderr=b"")

        with mock.patch.object(recovery.subprocess, "run", side_effect=fake_run):
            recovery._remove_owned_resources("src", "vol", failures)
        self.assertIn("source helper ownership could not be verified; it was not removed", failures)
        self.assertNotIn(["docker", "rm", "-f", "-v", "src"], commands)

    def test_interrupted_stream_kills_and_reaps_both_processes(self):
        events = []

        class Stream:
            closed = False

            def close(self):
                self.closed = True

        class Process:
            def __init__(self, command, **_kwargs):
                self.stdout = Stream()
                self.running = True
                self.name = "pg_dump" if "pg_dump" in command else "pg_restore"

            def poll(self):
                return None if self.running else 0

            def kill(self):
                events.append(("kill", self.name))
                self.running = False

            def wait(self):
                if self.name == "pg_restore" and not events:
                    raise KeyboardInterrupt
                events.append(("reap", self.name))
                return 0

        with mock.patch.object(recovery.subprocess, "Popen", side_effect=lambda c, **k: Process(c, **k)):
            with self.assertRaises(KeyboardInterrupt):
                recovery._stream_database("src", "dst", "devlog_ai")
        self.assertIn(("kill", "pg_dump"), events)
        self.assertIn(("reap", "pg_dump"), events)


class VolumeStreamOrderingTest(unittest.TestCase):
    """Volume archives are GNU tar --sort=name output: depth-first, siblings sorted."""

    def _gnu_tar(self, tree):
        temp = tempfile.TemporaryDirectory(prefix="volume-order-")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name) / "tree"
        for relative, kind in tree:
            path = root / relative
            if kind == "d":
                path.mkdir(parents=True, exist_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"")
        output = subprocess.run(
            ["tar", "--create", "--file=-", "--directory", str(root),
             "--sort=name", "--format=pax", "."],
            stdout=subprocess.PIPE, check=True,
        ).stdout
        return output

    def _stream(self, payload):
        return recovery.HashingReader(io.BytesIO(payload))

    @unittest.skipUnless(shutil.which("tar"), "GNU tar is required")
    def test_real_gnu_tar_sibling_prefix_order_is_accepted(self):
        # Depth-first output places "base/1/f" before the sibling "base-x";
        # a global lexicographic comparison wrongly rejected this order.
        payload = self._gnu_tar([
            ("base/1/f", "f"), ("base-x/g", "f"),
        ])
        recovery.validate_volume_stream(self._stream(payload))

    @unittest.skipUnless(shutil.which("tar"), "GNU tar is required")
    def test_real_gnu_tar_nested_tree_is_accepted(self):
        payload = self._gnu_tar([
            ("base/1/f", "f"), ("base/1.x", "d"), ("global/pg_control", "f"),
            ("pg_wal/0001", "f"), ("pg_xact/0000", "f"), ("postgresql.conf", "f"),
        ])
        recovery.validate_volume_stream(self._stream(payload))

    @unittest.skipUnless(shutil.which("tar"), "GNU tar is required")
    def test_producer_stores_hard_links_as_independent_files(self):
        # Git object stores hard-link files; the producer must emit each as a
        # regular file, never a link entry the validator rejects.
        temp = tempfile.TemporaryDirectory(prefix="volume-hardlink-")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name) / "tree"
        (root / "objects").mkdir(parents=True)
        (root / "objects" / "a").write_bytes(b"object-content")
        os.link(root / "objects" / "a", root / "objects" / "b")
        command = recovery.volume_command("devlog-ai_devlog-workspaces", "helper:image")
        self.assertIn("--hard-dereference", command)
        tar_arguments = command[command.index("helper:image") + 1:]
        tar_arguments = [f"--directory={root}" if item == "--directory=/source" else item
                         for item in tar_arguments]
        output = subprocess.run(["tar", *tar_arguments], stdout=subprocess.PIPE,
                                check=True).stdout
        recovery.validate_volume_stream(self._stream(output))
        restored = Path(temp.name) / "restored"
        restored.mkdir()
        subprocess.run(["tar", "--extract", "--file=-", "--directory", str(restored)],
                       input=output, check=True)
        self.assertEqual((restored / "objects" / "a").read_bytes(), b"object-content")
        self.assertEqual((restored / "objects" / "b").read_bytes(), b"object-content")

    def test_hard_link_entries_remain_rejected(self):
        nested = io.BytesIO()
        with tarfile.open(fileobj=nested, mode="w") as archive:
            info = tarfile.TarInfo("a")
            info.size = 0
            archive.addfile(info, io.BytesIO())
            link = tarfile.TarInfo("b")
            link.type = tarfile.LNKTYPE
            link.linkname = "a"
            archive.addfile(link)
        with self.assertRaises(recovery.RecoveryError):
            recovery.validate_volume_stream(self._stream(nested.getvalue()))

    def test_duplicate_directory_after_its_sibling_is_rejected(self):
        nested = io.BytesIO()
        with tarfile.open(fileobj=nested, mode="w") as archive:
            for name, kind in (("a", tarfile.DIRTYPE), ("a/x", tarfile.REGTYPE),
                               ("b", tarfile.DIRTYPE), ("a", tarfile.DIRTYPE)):
                info = tarfile.TarInfo(name)
                info.type = kind
                info.size = 0
                archive.addfile(info, io.BytesIO())
        with self.assertRaises(recovery.RecoveryError):
            recovery.validate_volume_stream(self._stream(nested.getvalue()))

    def test_child_before_its_parent_directory_is_rejected(self):
        nested = io.BytesIO()
        with tarfile.open(fileobj=nested, mode="w") as archive:
            info = tarfile.TarInfo("missing/file")
            info.size = 0
            archive.addfile(info, io.BytesIO())
        with self.assertRaises(recovery.RecoveryError):
            recovery.validate_volume_stream(self._stream(nested.getvalue()))

    def test_depth_limit_fails_closed(self):
        nested = io.BytesIO()
        with tarfile.open(fileobj=nested, mode="w") as archive:
            path = ""
            for index in range(4):
                path = f"{path}/d{index}" if path else f"d{index}"
                info = tarfile.TarInfo(path)
                info.type = tarfile.DIRTYPE
                archive.addfile(info, io.BytesIO())
        with mock.patch.object(recovery, "MAX_VOLUME_DEPTH", 2):
            with self.assertRaises(recovery.RecoveryError):
                recovery.validate_volume_stream(self._stream(nested.getvalue()))

    def test_unsafe_and_escaping_paths_remain_rejected(self):
        for name in ("/absolute", "a/../../escape", "a\\b"):
            with self.subTest(name=name):
                nested = io.BytesIO()
                with tarfile.open(fileobj=nested, mode="w") as archive:
                    info = tarfile.TarInfo(name)
                    info.size = 0
                    archive.addfile(info, io.BytesIO())
                with self.assertRaises(recovery.RecoveryError):
                    recovery.validate_volume_stream(self._stream(nested.getvalue()))


    def test_compose_version_accepts_v2_and_later_majors_and_refuses_older(self):
        self.assertEqual(recovery.compose_version(b"2.40.3\n"), (2, 40, 3))
        self.assertEqual(recovery.compose_version(b"v5.1.3"), (5, 1, 3))
        self.assertIsNone(recovery.compose_version(b"not a version"))
        self.assertLess(recovery.compose_version(b"1.29.2"), (2, 0, 0))
        # Restore keeps its 2.24 minimum for isolated networking; newer majors satisfy it.
        self.assertLess(recovery.compose_version(b"2.23.9"), (2, 24, 0))
        self.assertGreaterEqual(recovery.compose_version(b"5.1.3"), (2, 24, 0))

    def test_untrusted_system_directory_is_named_in_the_refusal(self):
        # Use the current uid as the expected owner so only the directory's
        # world-writable mode can refuse; the message must name that directory.
        import re
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / "age"
            executable.write_bytes(b"#!/bin/sh\n")
            executable.chmod(0o755)
            Path(directory).chmod(0o777)
            with self.assertRaisesRegex(recovery.RecoveryError,
                                        "untrusted system directory: " + re.escape(directory)):
                recovery.persistent_executable("age", search_dirs=(Path(directory),),
                                               expected_uid=os.getuid())
            Path(directory).chmod(0o755)


class RestoredInstallationIdentityTest(unittest.TestCase):
    """Story 0297: restored identity is preserved exactly; missing or conflicting identity fails closed."""

    INSTALLATION = "devlog-0123456789abcdef"
    ISSUER = "http://devlog.localhost:18084/realms/devlog"

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / ".env").write_text(f"KEYCLOAK_ISSUER_URI={self.ISSUER}\n", encoding="ascii")

    def run_check(self, answers):
        replies = list(answers)

        def fake_compose(root, project, *args, recovery=True):
            return subprocess.CompletedProcess(args, 0, stdout=replies.pop(0), stderr=b"")

        with mock.patch.object(recovery, "compose_cli", side_effect=fake_compose):
            return recovery.verify_restored_installation_identity(self.root, "dlrestore-x", self.INSTALLATION)

    def test_exact_identity_is_preserved(self):
        state = self.run_check([b"t", f"1|{self.INSTALLATION}|{self.ISSUER}".encode()])
        self.assertEqual(state, "PRESENT_EXACT")

    def test_conflicting_installation_fails_closed(self):
        with self.assertRaisesRegex(recovery.RecoveryError, "conflicts"):
            self.run_check([b"t", f"1|devlog-fedcba9876543210|{self.ISSUER}".encode()])

    def test_conflicting_issuer_fails_closed(self):
        with self.assertRaisesRegex(recovery.RecoveryError, "conflicts"):
            self.run_check([b"t", f"1|{self.INSTALLATION}|http://evil.example/realms/devlog".encode()])

    def test_duplicate_or_empty_identity_is_malformed_and_fails_closed(self):
        with self.assertRaisesRegex(recovery.RecoveryError, "malformed"):
            self.run_check([b"t", f"2|{self.INSTALLATION}|{self.ISSUER}".encode()])
        with self.assertRaisesRegex(recovery.RecoveryError, "malformed"):
            self.run_check([b"t", b"0||"])

    def test_lost_identity_with_reservation_contract_present_fails_closed(self):
        with self.assertRaisesRegex(recovery.RecoveryError, "missing"):
            self.run_check([b"f", b"1"])

    def test_historical_pre_convergence_backup_is_reported_not_regenerated(self):
        replies = [b"f", b"0"]
        calls = []

        def fake_compose(root, project, *args, recovery_flag=True, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, stdout=replies.pop(0), stderr=b"")

        with mock.patch.object(recovery, "compose_cli", side_effect=fake_compose):
            state = recovery.verify_restored_installation_identity(self.root, "dlrestore-x", self.INSTALLATION)
        self.assertEqual(state, "ABSENT_HISTORICAL_PRE_CONVERGENCE")
        # Read-only: no statement in the restored database writes.
        for args in calls:
            self.assertNotRegex(" ".join(args).upper(), r"\b(INSERT|UPDATE|DELETE|CREATE|GRANT)\b")

    def test_unconfigured_issuer_fails_closed_before_any_query(self):
        (self.root / ".env").write_text("OTHER=1\n", encoding="ascii")
        with mock.patch.object(recovery, "compose_cli") as compose:
            with self.assertRaisesRegex(recovery.RecoveryError, "issuer is not configured"):
                recovery.verify_restored_installation_identity(self.root, "dlrestore-x", self.INSTALLATION)
        compose.assert_not_called()


class RestoredRoleModelTest(unittest.TestCase):
    """Story 0297 (Phase 10): recovery policy for the application role model. Compliant backups are preserved,
    a recognized historical superuser model is normalized only with explicit authorization, and every other
    state fails closed. The fake compose helper answers the exact statements the policy sends."""

    COMPLIANT = {
        "database": "devlog_ai", "currentUser": "devlog_bootstrap", "currentUserSuperuser": True,
        "applicationRoleExists": True,
        "applicationRole": {"superuser": False, "createdb": False, "createrole": False, "bypassrls": False,
                            "replication": False},
        "keycloakDatabaseExists": True, "keycloakDatabaseOwner": "keycloak", "publicConnectKeycloak": False,
        "applicationConnectKeycloak": False, "postgresDatabaseOwner": "devlog_bootstrap",
        "applicationOwnedDatabases": None,
    }

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.identity = recovery._identity_module()
        self.manifest = {"backupSetId": "backup-1", "installationId": "devlog-0123456789abcdef"}

    def historical(self, **changes):
        value = json.loads(json.dumps(self.COMPLIANT))
        value["applicationRole"].update(superuser=True, createdb=True, createrole=True, bypassrls=True)
        value["publicConnectKeycloak"] = True
        value["postgresDatabaseOwner"] = "devlog"
        value.update(changes)
        return value

    def database(self, state):
        sent = []

        def fake_compose(root, project, *args, recovery=True, input_bytes=None):
            statement = input_bytes.decode("utf-8")
            sent.append(statement)
            if statement == self.identity.ROLE_ASSESS_SQL:
                return subprocess.CompletedProcess(args, 0, stdout=json.dumps(state).encode(), stderr=b"")
            if statement == self.identity.ROLE_HARDEN_SCRIPT:
                state.clear()
                state.update(self.COMPLIANT)
                return subprocess.CompletedProcess(args, 0, stdout=b"", stderr=b"")
            raise AssertionError("unexpected statement sent to the destination")

        return fake_compose, sent

    def run_policy(self, state, normalize):
        fake, sent = self.database(state)
        with mock.patch.object(recovery, "compose_cli", side_effect=fake):
            result = recovery.prepare_restored_role_model(self.root, "dlrestore-x", self.manifest, normalize)
        return result, sent

    def test_compliant_backup_is_preserved_without_mutation(self):
        result, sent = self.run_policy(json.loads(json.dumps(self.COMPLIANT)), normalize=False)
        self.assertEqual(result["action"], "PRESERVED_COMPLIANT")
        self.assertFalse(any("ALTER ROLE" in statement for statement in sent))
        evidence = json.loads((self.root / "recovery-reports" / recovery.ROLE_MODEL_EVIDENCE).read_text())
        self.assertEqual(evidence["action"], "PRESERVED_COMPLIANT")
        self.assertIs(evidence["sourceBackupModified"], False)

    def test_compliant_backup_is_not_mutated_even_when_normalization_is_authorized(self):
        result, sent = self.run_policy(json.loads(json.dumps(self.COMPLIANT)), normalize=True)
        self.assertEqual(result["action"], "PRESERVED_COMPLIANT")
        self.assertFalse(any("ALTER ROLE" in statement for statement in sent))

    def test_historical_model_without_authorization_fails_closed(self):
        state = self.historical()
        fake, sent = self.database(state)
        with mock.patch.object(recovery, "compose_cli", side_effect=fake):
            with self.assertRaisesRegex(recovery.RecoveryError, "explicit normalization authorization"):
                recovery.prepare_restored_role_model(self.root, "dlrestore-x", self.manifest, False)
        self.assertFalse(any("ALTER ROLE" in statement for statement in sent))
        self.assertTrue(state["applicationRole"]["superuser"])

    def test_historical_model_with_authorization_is_normalized_and_recorded(self):
        result, sent = self.run_policy(self.historical(), normalize=True)
        self.assertEqual(result["action"], "NORMALIZED_HISTORICAL")
        self.assertEqual(result["result"], "LEAST_PRIVILEGED")
        self.assertEqual(sent.count(self.identity.ROLE_HARDEN_SCRIPT), 1)
        evidence = json.loads((self.root / "recovery-reports" / recovery.ROLE_MODEL_EVIDENCE).read_text())
        self.assertEqual(evidence["classification"], "HISTORICAL_SUPERUSER")
        self.assertEqual(evidence["authorization"], "EXPLICIT_NORMALIZE_HISTORICAL_ROLES")
        self.assertEqual(evidence["transformation"], self.identity.ROLE_HARDEN_SCRIPT_SHA256)
        self.assertTrue(evidence["before"]["applicationRole"]["superuser"])
        self.assertFalse(evidence["after"]["applicationRole"]["superuser"])
        self.assertIs(evidence["sourceBackupModified"], False)
        self.assertEqual((self.root / "recovery-reports" / recovery.ROLE_MODEL_EVIDENCE).stat().st_mode & 0o777, 0o600)

    def test_unknown_or_conflicting_states_are_refused_without_mutation(self):
        cases = {
            "keycloak owned by the application role": self.historical(keycloakDatabaseOwner="devlog"),
            "unexpected owned database": self.historical(applicationOwnedDatabases=["devlog_ai", "extra"]),
            "replication attribute": self.historical(applicationRole={
                "superuser": True, "createdb": True, "createrole": True, "bypassrls": True, "replication": True}),
            "non-superuser partial hardening": self.historical(applicationRole={
                "superuser": False, "createdb": False, "createrole": False, "bypassrls": False,
                "replication": False}, postgresDatabaseOwner="devlog"),
            "non-superuser create attribute": self.historical(applicationRole={
                "superuser": False, "createdb": True, "createrole": False, "bypassrls": False,
                "replication": False}),
            "unexpected postgres owner": self.historical(postgresDatabaseOwner="keycloak"),
        }
        for label, state in cases.items():
            with self.subTest(label):
                fake, sent = self.database(state)
                with mock.patch.object(recovery, "compose_cli", side_effect=fake):
                    with self.assertRaises(recovery.RecoveryError):
                        recovery.prepare_restored_role_model(self.root, "dlrestore-x", self.manifest, True)
                self.assertFalse(any("ALTER ROLE" in statement or "REVOKE" in statement
                                     for statement in sent))

    def test_never_hardened_native_backup_is_refused_with_the_remedy_even_when_authorized(self):
        for normalize in (False, True):
            with self.subTest(normalize=normalize):
                state = json.loads(json.dumps(self.COMPLIANT))
                state.update(publicConnectKeycloak=True, applicationConnectKeycloak=True,
                             applicationOwnedDatabases=["devlog_ai"])
                fake, sent = self.database(state)
                with mock.patch.object(recovery, "compose_cli", side_effect=fake):
                    with self.assertRaisesRegex(recovery.RecoveryError, "run harden-roles.*take a new backup"):
                        recovery.prepare_restored_role_model(self.root, "dlrestore-x", self.manifest, normalize)
                self.assertEqual(sent, [self.identity.ROLE_ASSESS_SQL])

    def test_other_deviations_do_not_receive_the_never_hardened_message(self):
        for change in ({"postgresDatabaseOwner": "devlog"},
                       {"applicationRole": dict(self.COMPLIANT["applicationRole"], createdb=True)}):
            with self.subTest(change=change):
                state = {**self.COMPLIANT, "publicConnectKeycloak": True, **change}
                with self.assertRaisesRegex(self.identity.IdentityBlocked, "neither the compliant model"):
                    self.identity.classify_roles(state)

    def test_verification_requires_the_compliant_model(self):
        fake, _ = self.database(self.historical())
        with mock.patch.object(recovery, "compose_cli", side_effect=fake):
            with self.assertRaisesRegex(recovery.RecoveryError, "not compliant"):
                recovery.verify_restored_role_model(self.root, "dlrestore-x")
        fake, _ = self.database(json.loads(json.dumps(self.COMPLIANT)))
        with mock.patch.object(recovery, "compose_cli", side_effect=fake):
            self.assertEqual(recovery.verify_restored_role_model(self.root, "dlrestore-x"), "LEAST_PRIVILEGED")

    def test_destination_read_failure_fails_closed(self):
        def failing(root, project, *args, recovery=True, input_bytes=None):
            return subprocess.CompletedProcess(args, 1, stdout=b"", stderr=b"boom")

        with mock.patch.object(recovery, "compose_cli", side_effect=failing):
            with self.assertRaisesRegex(recovery.RecoveryError, "could not be read or changed"):
                recovery.prepare_restored_role_model(self.root, "dlrestore-x", self.manifest, True)

if __name__ == "__main__":
    unittest.main()


class StreamHelpersTest(unittest.TestCase):
    """Real subprocess and tar streams; only the external command is a real local process."""

    def test_stream_command_hashes_real_output(self):
        size, digest = recovery.stream_command(
            [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'abc')"])
        self.assertEqual(size, 3)
        self.assertEqual(digest, hashlib.sha256(b"abc").hexdigest())

    def test_stream_command_fails_closed_on_nonzero_exit(self):
        with self.assertRaises(recovery.RecoveryError):
            recovery.stream_command(
                [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'x'); sys.exit(3)"])

    def _tar_with_stream(self, expected_digest):
        archive_bytes = io.BytesIO()
        with tarfile.open(fileobj=archive_bytes, mode="w") as archive:
            info = tarfile.TarInfo("payload")
            info.size = 7
            recovery.stream_into_tar(
                archive, info,
                [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'payload')"],
                expected_digest)
        return archive_bytes.getvalue()

    def test_stream_into_tar_accepts_matching_digest(self):
        payload = self._tar_with_stream(hashlib.sha256(b"payload").hexdigest())
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r") as archive:
            self.assertEqual(archive.extractfile("payload").read(), b"payload")

    def test_stream_into_tar_rejects_changed_content(self):
        with self.assertRaises(recovery.RecoveryError):
            self._tar_with_stream(hashlib.sha256(b"other").hexdigest())


class RecoveryComposeProjectBindingTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_binding_is_owner_only_and_cannot_be_replaced(self):
        path = self.root / ".compose-project"
        recovery.bind_recovery_compose_project(self.root, "dlrestore-aaaaaaaaaaaaaaaa")
        recovery.bind_recovery_compose_project(self.root, "dlrestore-aaaaaaaaaaaaaaaa")
        with self.assertRaisesRegex(recovery.RecoveryError, "different destination"):
            recovery.bind_recovery_compose_project(self.root, "dlrestore-bbbbbbbbbbbbbbbb")
        self.assertEqual(path.read_text(), "dlrestore-aaaaaaaaaaaaaaaa\n")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_symlinked_binding_is_refused(self):
        target = self.root / "other"
        target.write_text("dlrestore-aaaaaaaaaaaaaaaa\n")
        (self.root / ".compose-project").symlink_to(target)
        with self.assertRaisesRegex(recovery.RecoveryError, "unsafe"):
            recovery.bind_recovery_compose_project(self.root, "dlrestore-bbbbbbbbbbbbbbbb")

    def test_malformed_binding_or_project_is_refused(self):
        path = self.root / ".compose-project"
        path.write_text("not-a-project\n")
        path.chmod(0o600)
        with self.assertRaisesRegex(recovery.RecoveryError, "malformed"):
            recovery.bind_recovery_compose_project(self.root, "dlrestore-bbbbbbbbbbbbbbbb")
        with self.assertRaisesRegex(recovery.RecoveryError, "malformed"):
            recovery.bind_recovery_compose_project(self.root, "other")
