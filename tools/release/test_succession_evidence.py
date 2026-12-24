"""Permanent publications refuse without an accepted, confirmed succession rehearsal."""

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "operations"))
import build_operations_bundle as builder  # noqa: E402
import succession_evidence as evidence  # noqa: E402

WORKFLOWS = HERE.parents[1] / ".github" / "workflows"
SOURCE = "a" * 40
ON_MAIN = {"GITHUB_REPOSITORY": evidence.REPOSITORY, "GITHUB_REF": "refs/heads/main"}


def record(**changes):
    return {
        "applicationSourceSha": SOURCE, "candidateManifestSha256": "1" * 64,
        "establishingOperationsManifestSha256": "2" * 64, "successorOperationsManifestSha256": "3" * 64,
        "successorFilesSha256": "4" * 64, "runId": 123, "runAttempt": 2, "runHeadSha": "b" * 40,
        "acceptedOn": "2026-12-24", **changes,
    }


def run(**changes):
    return {
        "id": 123, "run_attempt": 2, "head_sha": "b" * 40, "head_branch": "main", "event": "workflow_dispatch",
        "path": evidence.REHEARSAL_WORKFLOW, "status": "completed", "conclusion": "success",
        "display_title": "Succession rehearsal " + "1" * 64 + " " + "3" * 64,
        "repository": {"full_name": evidence.REPOSITORY},
        "head_repository": {"full_name": evidence.REPOSITORY}, **changes,
    }


class Scratch(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def registry(self, *records, **changes):
        path = self.root / "list.json"
        path.write_text(json.dumps({"schemaVersion": 1, "rehearsals": list(records), **changes}))
        return path


class RegistryTest(Scratch):
    def test_the_committed_list_is_valid(self):
        self.assertIsInstance(evidence.load(), list)

    def test_an_exact_record_loads(self):
        self.assertEqual(evidence.load(self.registry(record())), [record()])

    def test_malformed_lists_and_records_refuse(self):
        missing = record()
        del missing["runHeadSha"]
        cases = [
            self.registry(schemaVersion=2), self.registry(schemaVersion=True), self.registry(extra=1),
            self.registry(rehearsals={}),
        ]
        for path in cases:
            with self.assertRaises(evidence.EvidenceRefusal):
                evidence.load(path)
        for bad in (
            missing, record(note="x"), record(applicationSourceSha="a" * 39), record(successorFilesSha256="4" * 65),
            record(candidateManifestSha256="1" * 64 + "\n"), record(candidateManifestSha256=None),
            record(runId="123"), record(runId=True), record(runAttempt=0), record(acceptedOn="yesterday"),
            record(acceptedOn="20261224"), record(acceptedOn=None),
            record(successorOperationsManifestSha256="2" * 64), "text",
        ):
            with self.subTest(bad=bad), self.assertRaises(evidence.EvidenceRefusal):
                evidence.load(self.registry(bad))

    def test_unreadable_duplicate_keys_and_repeated_runs_refuse(self):
        for content in ("{", '{"schemaVersion":1,"rehearsals":[],"rehearsals":[]}'):
            path = self.root / "bad.json"
            path.write_text(content)
            with self.assertRaises(evidence.EvidenceRefusal):
                evidence.load(path)
        with self.assertRaises(evidence.EvidenceRefusal):
            evidence.load(self.root / "absent.json")
        with self.assertRaises(evidence.EvidenceRefusal):
            evidence.load(self.registry(record(), record(applicationSourceSha="c" * 40)))


class RunTest(unittest.TestCase):
    def test_the_exact_run_is_accepted(self):
        self.assertEqual(evidence.require("applicationSourceSha", SOURCE, records=[record()],
                                          reader=lambda _: run()), record())

    def test_any_difference_refuses(self):
        for changes in (
            {"id": 124}, {"run_attempt": 1}, {"head_sha": "c" * 40}, {"head_branch": "topic"}, {"event": "push"},
            {"path": ".github/workflows/quality.yml"}, {"display_title": "Succession rehearsal"},
            {"status": "in_progress"}, {"conclusion": "failure"}, {"conclusion": None}, {"repository": None},
            {"repository": {"full_name": "someone/devlog-ai"}}, {"head_repository": {"full_name": "someone/fork"}},
        ):
            with self.subTest(changes=changes), self.assertRaises(evidence.EvidenceRefusal):
                evidence.require("applicationSourceSha", SOURCE, records=[record()], reader=lambda _: run(**changes))

    def test_another_source_or_an_empty_list_refuses_without_asking_github(self):
        def reader(_):
            self.fail("GitHub must not be asked")
        for records in ([], [record(applicationSourceSha="c" * 40)]):
            with self.assertRaises(evidence.EvidenceRefusal):
                evidence.require("applicationSourceSha", SOURCE, records=records, reader=reader)

    def test_a_second_valid_record_is_enough(self):
        records = [record(runId=122), record()]
        found = evidence.require("applicationSourceSha", SOURCE, records=records, reader=lambda _: run())
        self.assertEqual(found["runId"], 123)

    def test_the_recorded_attempt_is_read_and_failures_refuse(self):
        def answer(code, out="", err=""):
            return subprocess.CompletedProcess([], code, out, err)
        with patch.object(evidence.subprocess, "run", return_value=answer(0, json.dumps(run()))) as call:
            self.assertEqual(evidence.read_run(record()), run())
        self.assertEqual(call.call_args.args[0],
                         ["gh", "api", "repos/Hopeful117/devlog-ai/actions/runs/123/attempts/2"])
        for outcome in (answer(1, err="HTTP 404"), answer(0, "[]"), answer(0, "not json"), answer(0, "null")):
            with patch.object(evidence.subprocess, "run", return_value=outcome), \
                    self.assertRaises(evidence.EvidenceRefusal):
                evidence.read_run(record())
        for error in (FileNotFoundError(), subprocess.TimeoutExpired("gh", 60)):
            with patch.object(evidence.subprocess, "run", side_effect=error), \
                    self.assertRaises(evidence.EvidenceRefusal):
                evidence.read_run(record())


class FilesIdentityTest(Scratch):
    def build(self, version, sha):
        args = argparse.Namespace(
            output=str(self.root / version), version=version, source_sha=sha, workflow_sha=sha,
            workflow_path=".github/workflows/operations-release.yml", legacy_release=[],
            operations_predecessor=[], application_target=["5" * 64])
        return Path(builder.build(args)["archive"])

    def archive(self, *members):
        path = self.root / "made.tar.gz"
        with tarfile.open(path, "w:gz") as bundle:
            for name, data in members:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                bundle.addfile(info, io.BytesIO(data))
        return path

    def test_version_and_source_do_not_change_it_but_any_file_does(self):
        first = self.build("ops-1", "a" * 40)
        identity = evidence.files_identity(first)
        self.assertEqual(identity, evidence.files_identity(self.build("ops-2", "b" * 40)))
        changed = self.root / "changed.py"
        changed.write_bytes(builder.SOURCES["deploy.py"].read_bytes() + b"\n")
        # deploy.py is outside the entry points, so controlSetSha256 alone would not see this change.
        with patch.dict(builder.SOURCES, {"deploy.py": changed}):
            self.assertNotEqual(identity, evidence.files_identity(self.build("ops-3", "a" * 40)))

    def test_ambiguous_or_unreadable_archives_refuse(self):
        manifest = json.dumps({"files": {"a.py": "1" * 64}}).encode()
        name = evidence.MANIFEST_NAME
        evidence.files_identity(self.archive((name, manifest)))
        for members in (
            [], [(name, manifest), (name, manifest)], [(name, b"{}")], [(name, b"[]")], [(name, b"not json")],
            [(name, b'{"files":{}}')], [(name, b'{"files":{"a.py":"short"}}')], [(name, b'{"files":{"a.py":1}}')],
        ):
            with self.subTest(members=members), self.assertRaises(evidence.EvidenceRefusal):
                evidence.files_identity(self.archive(*members))
        for path in (self.root / "absent.tar.gz", HERE / "succession_evidence.py"):
            with self.assertRaises(evidence.EvidenceRefusal):
                evidence.files_identity(path)


class CommandTest(Scratch):
    def call(self, *arguments, environment=ON_MAIN, records=(), answer=None):
        output = io.StringIO()
        with patch.dict(os.environ, environment, clear=True), \
                patch.object(evidence, "load", return_value=list(records)), \
                patch.object(evidence, "read_run", return_value=answer), \
                contextlib.redirect_stdout(output):
            code = evidence.main(list(arguments))
        return code, output.getvalue()

    def test_the_application_passes_only_with_its_rehearsal(self):
        code, output = self.call("application", SOURCE, records=[record()], answer=run())
        self.assertEqual(code, 0)
        self.assertIn("run 123, attempt 2", output)
        for arguments in ({"records": []}, {"records": [record()], "answer": run(conclusion="failure")}):
            with self.assertRaises(SystemExit) as refused:
                self.call("application", SOURCE, **arguments)
            self.assertIn("Permanent publication refused", str(refused.exception.code))

    def test_only_main_of_this_repository_and_full_sources_are_checked(self):
        for environment in ({}, {**ON_MAIN, "GITHUB_REF": "refs/heads/topic"},
                            {**ON_MAIN, "GITHUB_REPOSITORY": "someone/fork"}):
            with self.assertRaises(SystemExit):
                self.call("application", SOURCE, environment=environment, records=[record()], answer=run())
        with self.assertRaises(SystemExit):
            self.call("application", SOURCE[:12], records=[record()], answer=run())

    def test_the_real_command_refuses_with_a_nonzero_status(self):
        done = subprocess.run([sys.executable, "-B", str(HERE / "succession_evidence.py"), "application", "0" * 40],
                              env={**os.environ, **ON_MAIN}, capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 1)
        self.assertIn("no accepted succession rehearsal", done.stderr)


class WiringTest(unittest.TestCase):
    """Every permanent publication path reaches the check before anything is built, signed or published."""

    def steps(self, name, job):
        workflow = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
        return workflow, workflow["jobs"][job]["steps"]

    def position(self, steps, text):
        found = [index for index, step in enumerate(steps) if text in str(step)]
        self.assertTrue(found, text)
        return found[0]

    def test_the_stable_release_checks_in_its_first_job(self):
        workflow, steps = self.steps("release.yml", "preflight")
        step = steps[self.position(steps, "succession_evidence.py")]
        self.assertEqual(step["run"], 'python3 tools/release/succession_evidence.py application "$SOURCE_SHA"')
        self.assertFalse({"if", "continue-on-error"} & step.keys())
        for job in ("build", "stage", "attest", "publish"):
            self.assertIn("preflight", workflow["jobs"][job]["needs"])

    def test_the_continuation_checks_the_origin_source_before_signing(self):
        _, steps = self.steps("release-continue.yml", "continue")
        check = self.position(steps, 'succession_evidence.py application "$source_sha"')
        self.assertFalse({"if", "continue-on-error"} & steps[check].keys())
        self.assertIn("set -euo pipefail", steps[check]["run"])
        self.assertLess(check, self.position(steps, "actions/attest@"))

    def test_permanent_operations_check_the_built_archive_before_signing(self):
        workflow, steps = self.steps("operations-release.yml", "build")
        check = self.position(steps, "succession_evidence.py operations")
        self.assertEqual(steps[check]["if"], "${{ !inputs.development_only }}")
        self.assertEqual(steps[check]["if"], workflow["jobs"]["publish"]["if"])
        self.assertNotIn("continue-on-error", steps[check])
        self.assertLess(self.position(steps, "prepublication_gate.py"), check)
        self.assertLess(check, self.position(steps, "actions/upload-artifact"))
        self.assertEqual(workflow["jobs"]["attest"]["needs"], "build")
        self.assertEqual(workflow["jobs"]["publish"]["needs"], "attest")


if __name__ == "__main__":
    unittest.main()
