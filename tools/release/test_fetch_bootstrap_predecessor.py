"""A pinned Development predecessor comes from its prerelease, and only the exact pinned files are accepted."""

import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "operations"))
import authenticated_bootstrap_predecessors as bootstrap  # noqa: E402
import fetch_bootstrap_predecessor as fetcher  # noqa: E402

WORKFLOW = HERE.parents[1] / ".github" / "workflows" / "operations-release.yml"
ARCHIVE, BUNDLE = b"archive", b"{}\n"
DIGEST = "a" * 64
PIN = {
    "operationsVersion": "ops-99", "manifestSha256": DIGEST,
    "archiveSha256": hashlib.sha256(ARCHIVE).hexdigest(),
    "attestationBundleSha256": hashlib.sha256(BUNDLE).hexdigest(),
    "repository": "Hopeful117/devlog-ai", "sourceSha": "b" * 40,
    "workflowPath": ".github/workflows/operations-release.yml", "workflowRunId": "1", "workflowRunAttempt": 1,
}


class Host:
    def __init__(self, archive=ARCHIVE, bundle=BUNDLE):
        self.files = {"devlog-operations-ops-99.tar.gz": archive, "devlog-operations-ops-99.sigstore.jsonl": bundle}
        self.calls = []

    def download(self, tag, name, directory):
        self.calls.append((tag, name))
        if self.files.get(name) is None:
            raise subprocess.CalledProcessError(1, "gh")
        (directory / name).write_bytes(self.files[name])


class FetchTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name) / "predecessor"
        resolved = patch.object(bootstrap, "resolve", return_value=PIN)
        resolved.start()
        self.addCleanup(resolved.stop)

    def test_the_two_pinned_files_come_from_the_development_prerelease_and_are_verified(self):
        host, verified = Host(), []
        fetcher.fetch(DIGEST, self.directory, host=host, verify=lambda *args: verified.append(args))
        self.assertEqual(host.calls, [("ops-dev-99", name) for name in host.files])
        self.assertEqual(verified, [(self.directory, DIGEST)])

    def test_changed_files_are_refused_by_the_real_verification_and_removed(self):
        for changed in ({"archive": b"other"}, {"bundle": b"other"}):
            with self.subTest(changed=changed):
                with self.assertRaisesRegex(bootstrap.BootstrapPredecessorRefusal, "differ from the pin"):
                    fetcher.fetch(DIGEST, self.directory, host=Host(**changed))
                self.assertFalse(self.directory.exists())

    def test_a_missing_prerelease_or_file_is_refused_by_name(self):
        for missing in ("archive", "bundle"):
            with self.subTest(missing=missing):
                with self.assertRaisesRegex(bootstrap.BootstrapPredecessorRefusal, "ops-99 .* ops-dev-99"):
                    fetcher.fetch(DIGEST, self.directory, host=Host(**{missing: None}))
                self.assertFalse(self.directory.exists())

    def test_an_existing_destination_is_refused_and_kept(self):
        self.directory.mkdir()
        (self.directory / "kept").write_text("x")
        host = Host()
        with self.assertRaisesRegex(bootstrap.BootstrapPredecessorRefusal, "already exists"):
            fetcher.fetch(DIGEST, self.directory, host=host)
        self.assertEqual(host.calls, [])
        self.assertTrue((self.directory / "kept").exists())


class PinTest(unittest.TestCase):
    def test_an_unpinned_digest_never_reaches_the_network(self):
        host = Host()
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(bootstrap.BootstrapPredecessorRefusal):
            fetcher.fetch("f" * 64, Path(directory) / "new", host=host)
        self.assertEqual(host.calls, [])


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.jobs = yaml.safe_load(WORKFLOW.read_text())["jobs"]

    def test_the_predecessor_is_acquired_before_the_build_and_not_from_run_artifacts(self):
        steps = self.jobs["build"]["steps"]
        acquire = [i for i, step in enumerate(steps) if "fetch_bootstrap_predecessor.py" in step.get("run", "")]
        build = [i for i, step in enumerate(steps) if "build_operations_bundle.py" in step.get("run", "")]
        self.assertEqual((len(acquire), len(build)), (1, 1))
        self.assertLess(acquire[0], build[0])
        self.assertFalse([step for step in steps if "download-artifact" in step.get("uses", "")])

    def test_each_kind_of_version_has_one_publication_job_after_the_signature(self):
        for name, condition, development in (("publish", "${{ !inputs.development_only }}", False),
                                             ("publish-development", "${{ inputs.development_only }}", True)):
            with self.subTest(job=name):
                job = self.jobs[name]
                self.assertEqual((job["if"], job["needs"], job["permissions"]),
                                 (condition, "attest", {"contents": "write"}))
                command = job["steps"][-1]["run"]
                self.assertIn("operations_publication.py publish", command)
                self.assertEqual("--development" in command, development)
        writers = [name for name, job in self.jobs.items() if job["permissions"].get("contents") == "write"]
        self.assertEqual(writers, ["publish", "publish-development"])


if __name__ == "__main__":
    unittest.main()
