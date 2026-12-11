"""Operations acquisition and activation with controlled fixtures (ADR-090 D18).

curl serves bytes from a fixture directory; gh answers attestation verification from a statement file
or fails. Nothing touches the network. Each test checks the observable outcome of the real bootstrap.sh.
"""

import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import tarfile
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
BOOTSTRAP = HERE / "bootstrap.sh"
VERSION = "ops-1"
OPS_PREDICATE = "https://github.com/Hopeful117/devlog-ai/attestations/operations-release/v1"
SOURCE = "a" * 40
WORKFLOW = "c" * 40

CURL = r'''#!/bin/sh
out=""; url=""
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out=$2; shift 2 ;;
    -*) shift ;;
    *) url=$1; shift ;;
  esac
done
name=${url##*/}
if [ ! -f "$FIXTURES/$name" ]; then exit 22; fi
cp "$FIXTURES/$name" "$out"
'''

GH = r'''#!/bin/sh
if [ "$1 $2" = "attestation verify" ]; then
  if [ -n "$FAIL_VERIFY" ]; then echo "verification failed" >&2; exit 1; fi
  cat "$STATEMENTS"
  exit 0
fi
echo "unexpected gh call: $*" >&2
exit 3
'''


def executable(path, text):
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class AcquisitionFixture:
    """A published-looking operations release: archive, attestation bundle, release record."""

    def __init__(self, root: Path, *, members=None):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.served = root / "served"
        self.served.mkdir()
        self.bin = root / "bin"
        self.bin.mkdir()
        self.marker = root / "marker"
        self.install_root = root / "installation"
        self.install_root.mkdir()
        executable(self.bin / "curl", CURL)
        executable(self.bin / "gh", GH)
        archive_members = members if members is not None else {
            "deploy.py": (
                "import os, pathlib, sys\n"
                "pathlib.Path(os.environ['MARKER']).write_text(' '.join(sys.argv[1:]))\n"
                "print('{}')\n").encode(),
        }
        self.archive_bytes = self._archive(archive_members)
        self.archive_name = f"devlog-operations-{VERSION}.tar.gz"
        self.bundle_name = f"devlog-operations-{VERSION}.sigstore.jsonl"
        self.record = {
            "operationsVersion": VERSION,
            "archiveSha256": hashlib.sha256(self.archive_bytes).hexdigest(),
            "operationsManifestSha256": "1" * 64,
            "controlSetSha256": "2" * 64,
            "source": {"repository": "Hopeful117/devlog-ai", "sha": SOURCE},
            "workflow": {"path": ".github/workflows/operations-release.yml", "sha": WORKFLOW},
        }
        self.statements = root / "statements.json"
        self.statements.write_text(json.dumps([{"verificationResult": {"statement": {
            "predicateType": OPS_PREDICATE,
            "predicate": self.record,
            "subject": [{"name": self.archive_name,
                         "digest": {"sha256": self.record["archiveSha256"]}}],
        }}}]))
        self.bundle_bytes = b'{"mediaType": "application/vnd.dev.sigstore.bundle.v0.3+json"}\n'
        self.publish()

    @staticmethod
    def _archive(members):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            for name, data in members.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        return buffer.getvalue()

    def publish(self, archive=None, record=None):
        """Serve the release. Passing different bytes simulates tampering in transit or at rest."""
        (self.served / self.archive_name).write_bytes(archive if archive is not None else self.archive_bytes)
        (self.served / self.bundle_name).write_bytes(self.bundle_bytes)
        served_record = record if record is not None else self.record
        (self.served / "operations-release.json").write_text(json.dumps(served_record, sort_keys=True))

    def environment(self, **extra):
        env = {key: value for key, value in os.environ.items() if not key.startswith("GH_")}
        env.update({
            "PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "FIXTURES": str(self.served),
            "STATEMENTS": str(self.statements),
            "MARKER": str(self.marker),
        })
        env.update(extra)
        return env

    def run(self, *args, **extra):
        return subprocess.run(["bash", str(BOOTSTRAP), *args], env=self.environment(**extra),
                              capture_output=True, text=True, check=False, timeout=120)


class FetchOperationsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.fixture = AcquisitionFixture(Path(temporary.name))
        self.destination = Path(temporary.name) / "downloaded"

    def test_anonymous_download_is_verified_and_kept(self):
        result = self.fixture.run("fetch-operations", VERSION, str(self.destination))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.destination / self.fixture.archive_name).read_bytes(), self.fixture.archive_bytes)
        self.assertTrue((self.destination / "operations-verification.json").is_file())
        self.assertFalse(self.fixture.marker.exists(), "fetch must never execute archive content")

    def test_modified_archive_is_refused(self):
        self.fixture.publish(archive=self.fixture.archive_bytes + b"tampered")
        result = self.fixture.run("fetch-operations", VERSION, str(self.destination))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not name this archive and record", result.stderr)

    def test_invalid_provenance_is_refused(self):
        result = self.fixture.run("fetch-operations", VERSION, str(self.destination), FAIL_VERIFY="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("provenance verification failed", result.stderr)

    def test_tampered_release_record_is_refused(self):
        tampered = dict(self.fixture.record, controlSetSha256="9" * 64)
        self.fixture.publish(record=tampered)
        result = self.fixture.run("fetch-operations", VERSION, str(self.destination))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not name this archive and record", result.stderr)

    def test_existing_destination_is_never_reused(self):
        self.destination.mkdir()
        result = self.fixture.run("fetch-operations", VERSION, str(self.destination))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already exists", result.stderr)

    def test_missing_release_asset_is_refused(self):
        (self.fixture.served / self.fixture.bundle_name).unlink()
        result = self.fixture.run("fetch-operations", VERSION, str(self.destination))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unavailable", result.stderr)

    def test_malformed_version_is_refused_before_any_download(self):
        for bad in ("v0.4.0-rc.22", "ops-0", "../ops-1"):
            with self.subTest(version=bad):
                result = self.fixture.run("fetch-operations", bad, str(self.destination))
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.destination.exists())


class ActivateOperationsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.fixture = AcquisitionFixture(self.root)
        self.downloaded = self.root / "downloaded"
        fetched = self.fixture.run("fetch-operations", VERSION, str(self.downloaded))
        self.assertEqual(fetched.returncode, 0, fetched.stderr)

    def test_verified_archive_is_activated_through_its_own_manager(self):
        result = self.fixture.run("activate-operations", str(self.fixture.install_root),
                                  str(self.downloaded), VERSION)
        self.assertEqual(result.returncode, 0, result.stderr)
        command = self.fixture.marker.read_text()
        self.assertIn("install-operations", command)
        self.assertIn("--bundle", command)

    def test_tampered_archive_is_refused_before_extraction(self):
        archive = self.downloaded / self.fixture.archive_name
        archive.write_bytes(archive.read_bytes() + b"tampered")
        result = self.fixture.run("activate-operations", str(self.fixture.install_root),
                                  str(self.downloaded), VERSION)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.fixture.marker.exists())

    def test_archive_with_a_link_member_is_refused_before_extraction(self):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            info = tarfile.TarInfo("deploy.py")
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            tar.addfile(info)
        linked = buffer.getvalue()
        fixture = AcquisitionFixture(self.root / "linked", members={})
        fixture.archive_bytes = linked
        fixture.record = dict(fixture.record, archiveSha256=hashlib.sha256(linked).hexdigest())
        fixture.statements.write_text(json.dumps([{"verificationResult": {"statement": {
            "predicateType": OPS_PREDICATE, "predicate": fixture.record,
            "subject": [{"name": fixture.archive_name, "digest": {"sha256": fixture.record["archiveSha256"]}}],
        }}}]))
        fixture.publish()
        target = self.root / "linked-downloaded"
        self.assertEqual(fixture.run("fetch-operations", VERSION, str(target)).returncode, 0)
        result = fixture.run("activate-operations", str(fixture.install_root), str(target), VERSION)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsafe member", result.stderr)
        self.assertFalse(fixture.marker.exists())

    def test_unverifiable_directory_is_refused(self):
        (self.downloaded / "operations-release.json").unlink()
        result = self.fixture.run("activate-operations", str(self.fixture.install_root),
                                  str(self.downloaded), VERSION)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.fixture.marker.exists())


if __name__ == "__main__":
    unittest.main()
