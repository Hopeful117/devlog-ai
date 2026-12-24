"""The succession check refuses a missing or different succession, and runs before any Development archive is signed.

The check itself needs Docker and the published candidate; these tests cover its decisions without them.
"""

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "operations"))
import succession_check as check  # noqa: E402

WORKFLOW = HERE.parents[1] / ".github" / "workflows" / "operations-release.yml"
OLD, NEW = ("1" * 64, "2" * 64), ("3" * 64, "4" * 64)


def manifest(*targets, version="ops-36", predecessor="a" * 64):
    return {
        "operationsVersion": version,
        "applicationTargets": [{"channel": "DEVELOPMENT", "candidateManifestSha256": candidate,
                                "releaseManifestSha256": release} for candidate, release in targets],
        "predecessors": [{"kind": "legacy"}, {"kind": "operations", "operationsManifestSha256": predecessor}],
    }


class TargetTest(unittest.TestCase):
    def test_only_applications_declared_by_both_versions_are_kept(self):
        self.assertEqual(check.common_targets(manifest(OLD, NEW), manifest(NEW, ("5" * 64, "6" * 64))), [NEW])

    def test_versions_without_a_common_application_are_refused(self):
        stable = dict(manifest(), applicationTargets=["7" * 64])
        for predecessor in (manifest(OLD), stable):
            with self.assertRaisesRegex(SystemExit, "no Development application"):
                check.common_targets(predecessor, manifest(NEW))

    def test_the_newest_application_is_the_one_no_other_replaces(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Path(directory)
            for (candidate, _), replaced in ((OLD, "9" * 64), (NEW, OLD[1])):
                (store / candidate).mkdir()
                (store / candidate / "candidate-manifest.json").write_text(json.dumps(
                    {"compatibility": {"predecessorManifestSha256": "sha256:" + replaced}}))
            self.assertEqual(check.newest_target([NEW, OLD], store), NEW)
            (store / NEW[0] / "candidate-manifest.json").write_text(json.dumps(
                {"compatibility": {"predecessorManifestSha256": "sha256:" + "9" * 64}}))
            with self.assertRaisesRegex(SystemExit, "ambiguous"):
                check.newest_target([OLD, NEW], store)


class NextVersionTest(unittest.TestCase):
    def test_it_keeps_the_files_and_names_only_the_tested_version(self):
        original, written = manifest(NEW), {}
        with patch.object(check.operations, "read_manifest_bytes"), patch.object(
                check.build_operations_bundle, "write_archive",
                side_effect=lambda output, files, raw: written.update(files=files, manifest=json.loads(raw), raw=raw)):
            digest = check.next_archive("b" * 64, original, {"deploy.py": b"code"}, Path("unused"))
        self.assertEqual(digest, check.sha(written["raw"]))
        self.assertEqual(written["files"], {"deploy.py": b"code"})
        self.assertEqual(written["manifest"], dict(original, operationsVersion="ops-37", predecessors=[
            {"kind": "legacy"}, {"kind": "operations", "operationsManifestSha256": "b" * 64}]))


class ReceiptTest(unittest.TestCase):
    def setUp(self):
        self.installation = SimpleNamespace(
            baseline="baseline", installation="devlog-1", candidate=NEW[0], release=NEW[1])
        self.expected = [("a" * 64, "b" * 64, "c" * 64)]

    def receipt(self, **changes):
        content = {
            "installationId": "devlog-1", "predecessorOperationsManifestSha256": "a" * 64,
            "successorOperationsManifestSha256": "b" * 64, "archiveSha256": "c" * 64,
            "candidateManifestSha256": NEW[0], "releaseManifestSha256": NEW[1],
            "applicationTransition": {
                "fromCandidateManifestSha256": NEW[0], "fromReleaseManifestSha256": NEW[1],
                "toCandidateManifestSha256": NEW[0], "toReleaseManifestSha256": NEW[1]},
        }
        content.update(changes.pop("bound", {}))
        text = json.dumps(content)
        return {"baseline": "baseline", "installation": "devlog-1", "predecessor": "a" * 64, "successor": "b" * 64,
                "candidate": NEW[0], "release": NEW[1], "transition": check.sha(text.encode()),
                "application": check.sha(text.encode()), "content": text, **changes}

    def test_the_exact_succession_is_accepted(self):
        check.verify_receipts([self.receipt()], self.expected, self.installation)

    def test_a_missing_or_additional_succession_is_refused(self):
        for receipts in ([], [self.receipt(), self.receipt()]):
            with self.assertRaisesRegex(SystemExit, "recorded instead of 1"):
                check.verify_receipts(receipts, self.expected, self.installation)

    def test_every_different_field_is_refused(self):
        for name in self.receipt():
            with self.subTest(name), self.assertRaisesRegex(SystemExit, "does not match the exact versions"):
                check.verify_receipts([self.receipt(**{name: None})], self.expected, self.installation)
        for name in json.loads(self.receipt()["content"]):
            with self.subTest(bound=name), self.assertRaisesRegex(SystemExit, name):
                check.verify_receipts([self.receipt(bound={name: "0" * 64})], self.expected, self.installation)

    def test_an_installation_without_a_recorded_succession_is_refused(self):
        installed = {"result": "INSTALLED", "operationsManifestSha256": "b" * 64}
        recorded = dict(installed, prospectiveBaselineSuccessor={"coreReconciliation": "Recorded baseline=x"})
        check.verify_result(recorded, "b" * 64)
        for result in (installed, dict(installed, prospectiveBaselineSuccessor={"deferred": "later"}),
                       dict(recorded, result="ALREADY_SELECTED"), dict(recorded, operationsManifestSha256="d" * 64)):
            with self.subTest(result), self.assertRaises(SystemExit):
                check.verify_result(result, "b" * 64)


class InterpreterTest(unittest.TestCase):
    """The provenance check is skipped for the exact unsigned archives, and for nothing else."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)
        self.archive, self.other = self.work / "tested.tar.gz", self.work / "other.tar.gz"
        self.archive.write_bytes(b"tested")
        self.other.write_bytes(b"other")
        self.manager = self.work / "deploy.py"
        self.manager.write_text(
            "from pathlib import Path\n"
            "class DeploymentBlocked(Exception): pass\n"
            "def genuine(*_): raise DeploymentBlocked('genuine provenance check')\n"
            "def install_operations(root, archive, *, bundle_value=None, verify_provenance=genuine):\n"
            "    verify_provenance(Path(archive), {}, None)\n"
            "    return {'command': Path('/proc/self/cmdline').read_bytes().decode().split(chr(0))[1:-1]}\n"
            "if __name__ == '__main__': genuine()\n")
        self.python = check.interpreter(self.work, [self.archive])

    def call(self, *arguments):
        return subprocess.run([str(self.python), "-I", "-B", str(self.manager), *map(str, arguments)],
                              capture_output=True, text=True, check=False)

    def test_the_tested_archive_runs_under_the_genuine_command_line(self):
        arguments = ["install-operations", self.work, self.archive, "--bundle=unsigned"]
        completed = self.call(*arguments)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(json.loads(completed.stdout)["command"],
                         ["-I", "-B", str(self.manager), *map(str, arguments)])

    def test_another_archive_is_refused(self):
        completed = self.call("install-operations", self.work, self.other, "--bundle=unsigned")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("accepts only its own archives", completed.stderr)

    def test_other_commands_keep_the_genuine_check(self):
        for arguments in (["reconcile", self.work], ["install-operations", self.work, self.archive]):
            completed = self.call(*arguments)
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("genuine provenance check", completed.stderr)


class StartTest(unittest.TestCase):
    def setUp(self):
        self.installation = object.__new__(check.Installation)
        self.installation.root, self.installation.project = Path("root"), "dlrestore-1"
        self.installation.installation, self.installation.release = "devlog-1", NEW[1]
        self.installation.environment = {}
        for target, options in (("run", {}), ("Installation.put", {}), ("time.sleep", {}), (
                "runtime_identity.volume_inventory", {"return_value": {}})):
            module, _, name = target.rpartition(".")
            owner = check
            for part in filter(None, module.split(".")):
                owner = getattr(owner, part)
            patcher = patch.object(owner, name, **options)
            patcher.start()
            self.addCleanup(patcher.stop)

    @staticmethod
    def services(health="healthy", restarts=0):
        return {f"dlrestore-1-{name}-1": {
            "Status": "running", "ExitCode": 0, "OOMKilled": False, "Health": {"Status": "healthy"}, "restarts": 0,
            **({"Health": {"Status": health}, "restarts": restarts} if name == "core" else {})}
            for name in check.maintenance.SERVICES}

    def test_a_service_that_starts_again_is_awaited_and_reported(self):
        states = [{}, self.services("unhealthy", 1), self.services("healthy", 1)]
        with patch.object(check.Installation, "services", side_effect=states):
            self.assertEqual(self.installation.start(), 1)

    def test_a_service_that_never_becomes_healthy_is_refused_with_its_logs(self):
        logs = subprocess.CompletedProcess([], 0, b"the reason")
        with patch.object(check.Installation, "services", return_value=self.services("unhealthy", 9)), \
                patch.object(check.time, "monotonic", side_effect=[0, 500]), \
                patch.object(check.subprocess, "run", return_value=logs) as docker, \
                self.assertRaisesRegex(SystemExit, r"core-1: running, unhealthy.*9 restart(?s:.*)the reason"):
            self.installation.start()
        self.assertEqual(docker.call_count, 1)


class CleanupTest(unittest.TestCase):
    def test_a_failure_still_removes_the_disposable_installation(self):
        archives = {"old": ("a" * 64, manifest(NEW, version="ops-35"), {}), "new": ("b" * 64, manifest(NEW), {})}
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(check, "read_archive", side_effect=lambda path: copy.deepcopy(archives[path.name])), \
                patch.object(check, "next_archive"), patch.object(check, "newest_target", return_value=NEW), \
                patch.object(check, "interpreter"), patch.object(check, "Installation") as installation:
            installation.return_value.start.side_effect = SystemExit("refused")
            with self.assertRaisesRegex(SystemExit, "refused"):
                check.check(Path("new"), Path("old"), Path(directory), Path(directory))
        installation.return_value.remove.assert_called_once_with()

    def test_a_different_predecessor_is_refused_before_anything_starts(self):
        archives = {"old": ("c" * 64, manifest(NEW), {}), "new": ("b" * 64, manifest(NEW), {})}
        with patch.object(check, "read_archive", side_effect=lambda path: archives[path.name]), \
                patch.object(check, "Installation") as installation, \
                self.assertRaisesRegex(SystemExit, "exactly the supplied predecessor"):
            check.check(Path("new"), Path("old"), None, Path("unused"))
        installation.assert_not_called()


class WorkflowTest(unittest.TestCase):
    def test_development_archives_are_checked_before_they_are_uploaded_and_signed(self):
        workflow = yaml.safe_load(WORKFLOW.read_text())
        steps = workflow["jobs"]["build"]["steps"]

        def position(text):
            found = [index for index, step in enumerate(steps) if text in step.get("run", "") + step.get("uses", "")]
            self.assertEqual(len(found), 1, text)
            return found[0]

        tested = position("succession_check.py")
        for index in (tested, position("oras_1.5.0_linux_amd64.tar.gz")):
            self.assertEqual(steps[index]["if"], "${{ inputs.development_only }}")
            self.assertNotIn("continue-on-error", steps[index])
            self.assertIn("set -euo pipefail", steps[index]["run"])
        self.assertLess(position("prepublication_gate.py"), tested)
        self.assertLess(position("oras_1.5.0_linux_amd64.tar.gz"), tested)
        self.assertLess(tested, position("actions/upload-artifact"))
        self.assertEqual(workflow["jobs"]["attest"]["needs"], "build")


if __name__ == "__main__":
    unittest.main()
