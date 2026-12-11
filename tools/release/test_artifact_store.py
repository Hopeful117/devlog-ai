"""Digest-addressed store: reuse is limited to bytes that match their name and their own bundle.

These tests are hermetic: no network, no GitHub CLI. Provenance itself is exercised by the
disposable transition, which verifies real bundles offline; here the refusals are checked.
"""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import artifact_store  # noqa: E402


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def manifest_bytes() -> bytes:
    return json.dumps({
        "manifestSchemaVersion": 3,
        "releaseVersion": "v0.4.0-rc.99",
        "source": {"repository": "Hopeful117/devlog-ai", "sha": "1" * 40},
        "workflow": {"path": ".github/workflows/release.yml", "sha": "2" * 40, "runId": 1, "attempt": 1},
        "artifacts": {
            "standalone": {"asset": "install.tar.gz", "sha256": sha(b"install")},
            "deploymentManager": {"asset": "deploy.tar.gz", "sha256": sha(b"deploy")},
            "compatibilityReport": {"asset": "compat.json", "sha256": sha(b"{}")},
            "mcp": {"asset": "devlog-mcp.jar", "sha256": sha(b"jar")},
            "images": {},
        },
    }, sort_keys=True).encode()


class ArtifactStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name) / "store"
        (self.store / "objects").mkdir(parents=True)
        (self.store / "attestations").mkdir()
        self.directory = Path(self.tmp.name) / "release"
        self.directory.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_stored_object_with_wrong_bytes_is_refused_before_any_attestation_check(self):
        data = manifest_bytes()
        digest = sha(data)
        (self.store / "objects" / digest).write_bytes(data + b" tampered")
        with self.assertRaisesRegex(artifact_store.StoreError, "digest mismatch"):
            artifact_store.materialize_offline(digest, self.directory, self.store)

    def test_missing_bundle_is_refused_rather_than_accepted_unverified(self):
        data = manifest_bytes()
        digest = sha(data)
        (self.store / "objects" / digest).write_bytes(data)
        with patch.object(artifact_store.release, "verify_attestation",
                          side_effect=AssertionError("must not verify without a bundle")):
            with self.assertRaisesRegex(artifact_store.StoreError, "missing"):
                artifact_store.materialize_offline(digest, self.directory, self.store)
        self.assertFalse((self.directory / "release-manifest.json").exists())

    def test_bundle_that_does_not_verify_offline_is_refused(self):
        data = manifest_bytes()
        digest = sha(data)
        (self.store / "objects" / digest).write_bytes(data)
        (self.store / "attestations" / f"{digest}.jsonl").write_text("{}\n")
        with self.assertRaisesRegex(artifact_store.StoreError, "does not verify offline"):
            artifact_store.materialize_offline(digest, self.directory, self.store)


class CandidateEntryPointTest(unittest.TestCase):
    def test_candidate_never_updates_in_process(self):
        # An in-process update cannot satisfy the maintenance lock protocol; every operation is a CLI run.
        text = (Path(__file__).resolve().parent / "candidate_upgrade.py").read_text(encoding="utf-8")
        self.assertNotIn("installed.update(", text)
        self.assertNotIn("installed.install_operations(", text)
        self.assertNotIn("load_manager(staged", text)
        self.assertIn('run_manager_command(', text)


if __name__ == "__main__":
    unittest.main()
