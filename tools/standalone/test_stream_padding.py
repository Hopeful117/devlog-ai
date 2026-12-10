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
