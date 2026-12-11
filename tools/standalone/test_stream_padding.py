"""Verification and encryption must agree on the full Docker tar stream.

Tar validators stop at the end-of-archive marker, but Docker and GNU tar append
padding after it. The recorded size and digest must cover that padding, or the
encryption pass reports a source change that never happened.
"""

import hashlib
import io
import sys
import tarfile
import unittest

import historical_migration as migration

EMITTER = """
import io, sys, tarfile
buffer = io.BytesIO()
with tarfile.open(fileobj=buffer, mode="w", format=tarfile.GNU_FORMAT) as archive:
    folder = tarfile.TarInfo("h2")
    folder.type = tarfile.DIRTYPE
    folder.mode = 0o755
    archive.addfile(folder)
    info = tarfile.TarInfo("h2/keycloakdb.mv.db")
    payload = b"historical payload"
    info.size = len(payload)
    archive.addfile(info, io.BytesIO(payload))
sys.stdout.buffer.write(buffer.getvalue())
sys.stdout.buffer.write(b"\\0" * %d)
"""


def argv(padding: int) -> list[str]:
    return [sys.executable, "-c", EMITTER % padding]


class StreamPaddingTest(unittest.TestCase):
    def full_stream(self, padding: int) -> bytes:
        import subprocess
        return subprocess.run(argv(padding), capture_output=True, check=True).stdout

    def test_snapshot_covers_trailing_padding(self):
        for kind in ("docker-volume-tar", "keycloak-data-tar"):
            for padding in (0, 512, 10240):
                with self.subTest(kind=kind, padding=padding):
                    full = self.full_stream(padding)
                    size, digest = migration._snapshot_command(argv(padding), kind)
                    self.assertEqual(size, len(full))
                    self.assertEqual(digest, hashlib.sha256(full).hexdigest())

    def test_encryption_accepts_unchanged_padded_stream(self):
        for kind in ("docker-volume-tar", "keycloak-data-tar"):
            with self.subTest(kind=kind):
                size, digest = migration._snapshot_command(argv(10240), kind)
                output = io.BytesIO()
                info = tarfile.TarInfo("payload.tar")
                info.size = size
                with tarfile.open(fileobj=output, mode="w") as archive:
                    migration._stream_command_to_tar(archive, info, argv(10240), size, digest)
                with tarfile.open(fileobj=io.BytesIO(output.getvalue())) as archive:
                    stored = archive.extractfile("payload.tar").read()
                self.assertEqual(hashlib.sha256(stored).hexdigest(), digest)

    def test_encryption_still_rejects_a_changed_stream(self):
        size, digest = migration._snapshot_command(argv(512), "docker-volume-tar")
        info = tarfile.TarInfo("payload.tar")
        info.size = size
        with tarfile.open(fileobj=io.BytesIO(), mode="w") as archive:
            with self.assertRaisesRegex(migration.MigrationBlocked, "changed between verification"):
                migration._stream_command_to_tar(archive, info, argv(10240), size, digest)


if __name__ == "__main__":
    unittest.main()


def padded_tar(padding: int) -> bytes:
    """A GNU tar stream with a Keycloak-style H2 member and trailing record padding."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.GNU_FORMAT) as archive:
        folder = tarfile.TarInfo("h2")
        folder.type = tarfile.DIRTYPE
        folder.mode = 0o755
        archive.addfile(folder)
        payload = b"historical payload"
        info = tarfile.TarInfo("h2/keycloakdb.mv.db")
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))
    return buffer.getvalue() + b"\0" * padding


class StreamConsumptionContractTest(unittest.TestCase):
    """Reproduces the stream-consumption mismatch without building a backup.

    A tar validator stops at the end-of-archive marker. Size and digest taken
    at that point omit the trailing padding, so they cannot match a member
    that was written and read to EOF.
    """

    def test_validator_stops_before_trailing_padding(self):
        recovery = migration._recovery_module()
        full = padded_tar(512)
        reader = recovery.HashingReader(io.BytesIO(full))
        migration.summarize_keycloak_data_archive(reader)
        self.assertLess(reader.size, len(full))
        self.assertEqual(len(full) - reader.size, 512)

    def test_drain_member_accounts_every_byte(self):
        recovery = migration._recovery_module()
        for padding in (0, 512, 10240):
            with self.subTest(padding=padding):
                full = padded_tar(padding)
                reader = recovery.HashingReader(io.BytesIO(full))
                migration.summarize_keycloak_data_archive(reader)
                recovery.drain_member(reader)
                self.assertEqual(reader.size, len(full))
                self.assertEqual(reader.digest.hexdigest(), hashlib.sha256(full).hexdigest())

    def test_volume_validator_then_drain_accounts_every_byte(self):
        recovery = migration._recovery_module()
        full = padded_tar(10240)
        reader = recovery.HashingReader(io.BytesIO(full))
        recovery.validate_volume_stream(reader)
        recovery.drain_member(reader)
        self.assertEqual(reader.size, len(full))
        self.assertEqual(reader.digest.hexdigest(), hashlib.sha256(full).hexdigest())


class CredentialKeyContractTest(unittest.TestCase):
    def test_only_lossless_base64_keys_are_representable(self):
        self.assertTrue(migration.credential_key_representable("A" * 43 + "="))
        self.assertTrue(migration.credential_key_representable("abc+/" * 8 + "abc+/" [:3] + "="))
        # URL-safe text is representable only when its canonical conversion is
        # lossless; this one carries non-zero padding bits and is refused.
        self.assertFalse(migration.credential_key_representable("A" * 42 + "_" + "="))
        self.assertFalse(migration.credential_key_representable("A" * 43))
        self.assertFalse(migration.credential_key_representable("A" * 43 + "=\n"))
