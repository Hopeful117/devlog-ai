"""Provenance classification: absent, origin, continuation, unverified, and lookup failure stay distinct."""

import json
import subprocess
import unittest
from unittest.mock import patch

import evidence
import release

REPO = "Hopeful117/devlog-ai"
ORIGIN_SHA = "b" * 40
CONTINUE_SHA = "d" * 40
OTHER_SHA = "f" * 40
DIGEST = "e" * 64
NAME = "devlog-mcp.jar"


def identity():
    return {
        "releaseVersion": "v0.4.0-rc.21",
        "source": {"repository": REPO, "sha": "a" * 40},
        "workflow": {"path": release.WORKFLOW, "sha": ORIGIN_SHA, "runId": 48797509184, "attempt": 1},
    }


def predicate(workflow_sha=CONTINUE_SHA, origin_run=48797509184):
    origin_identity = identity()
    origin_identity["workflow"]["runId"] = origin_run
    record = {
        "origin": {"runId": origin_run, "attempt": 1, "workflow": {"sha": ORIGIN_SHA}},
        "source": origin_identity["source"],
        "releaseVersion": "v0.4.0-rc.21",
    }
    return evidence.continuation_predicate(record, 55, 1, workflow_sha)


def statement(predicate_type, body, name=NAME, digest=DIGEST):
    return {"verificationResult": {"statement": {
        "predicateType": predicate_type, "predicate": body,
        "subject": [{"name": name, "digest": {"sha256": digest}}],
    }}}


class FakeGh:
    """Answers each gh attestation verify call in order. Exceptions are raised, not returned."""

    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = []

    def __call__(self, command, *, stage, cwd=None):
        self.calls.append(command)
        result = self.outputs.pop(0)
        if isinstance(result, Exception):
            raise result
        return json.dumps(result)


UNAVAILABLE_GH = release.ReleaseError("gh failed")


class ClassifyTest(unittest.TestCase):
    def classify(self, outputs, *, observed="present", continuation=None):
        fake = FakeGh(outputs)
        with patch.object(release, "observe_attestations", return_value=observed), \
                patch.object(release, "run", side_effect=fake):
            state = release.classify_subject(identity(), NAME, DIGEST, "artifact", continuation)
        return state, fake.calls

    def test_a_successful_lookup_without_attestations_is_verified_absence(self):
        state, calls = self.classify([], observed=release.ABSENT)
        self.assertEqual(state, release.ABSENT)
        self.assertEqual(calls, [])

    def test_origin_attestation_is_accepted_without_consulting_continuations(self):
        origin = [statement(release.PREDICATE_TYPE, identity())]
        state, calls = self.classify([origin])
        self.assertEqual(state, release.ORIGIN)
        self.assertEqual(len(calls), 1)
        self.assertIn(f"{REPO}/{release.WORKFLOW}", calls[0])

    def test_a_lookup_error_is_never_read_as_absence(self):
        with patch.object(release, "observe_attestations", side_effect=release.ReleaseError(release.UNAVAILABLE)), \
                patch.object(release, "run") as run:
            with self.assertRaisesRegex(release.ReleaseError, "unavailable"):
                release.classify_subject(identity(), NAME, DIGEST, "artifact")
            run.assert_not_called()

    def test_a_declared_continuation_is_pinned_to_its_own_signer_and_predicate(self):
        continuation = {"predicate": predicate(), "workflowSha": CONTINUE_SHA}
        state, calls = self.classify([
            UNAVAILABLE_GH,  # origin does not verify for this subject
            [statement(release.CONTINUATION_PREDICATE, predicate())],
        ], continuation=continuation)
        self.assertEqual(state, release.CONTINUATION)
        self.assertIn(f"{REPO}/{release.CONTINUE_WORKFLOW}", calls[1])
        self.assertIn(CONTINUE_SHA, calls[1])
        self.assertNotIn(f"{REPO}/{release.WORKFLOW}", calls[1])

    def test_without_a_declaration_a_bound_continuation_is_discovered_then_pinned(self):
        state, calls = self.classify([
            UNAVAILABLE_GH,  # origin does not verify
            [statement(release.CONTINUATION_PREDICATE, predicate())],  # discovery
            [statement(release.CONTINUATION_PREDICATE, predicate())],  # pinned verification
        ])
        self.assertEqual(state, release.CONTINUATION)
        self.assertIn(CONTINUE_SHA, calls[2])
        self.assertIn("--signer-digest", calls[2])

    def test_a_continuation_for_another_origin_run_is_not_discovered(self):
        state, _ = self.classify([
            UNAVAILABLE_GH,
            [statement(release.CONTINUATION_PREDICATE, predicate(origin_run=1))],
        ])
        self.assertEqual(state, release.UNVERIFIED)

    def test_a_pinned_verification_that_disagrees_is_unverified(self):
        state, _ = self.classify([
            UNAVAILABLE_GH,
            [statement(release.CONTINUATION_PREDICATE, predicate())],
            [statement(release.CONTINUATION_PREDICATE, predicate(workflow_sha=OTHER_SHA))],
        ])
        self.assertEqual(state, release.UNVERIFIED)

    def test_discovery_failure_is_unverified_not_absent(self):
        state, _ = self.classify([UNAVAILABLE_GH, UNAVAILABLE_GH])
        self.assertEqual(state, release.UNVERIFIED)


class ObserveAttestationsTest(unittest.TestCase):
    def observe(self, returncode, stdout="", stderr=""):
        done = subprocess.CompletedProcess(["gh"], returncode, stdout=stdout, stderr=stderr)
        with patch.object(release.subprocess, "run", return_value=done):
            return release.observe_attestations(REPO, DIGEST)

    def test_an_empty_list_is_absence(self):
        self.assertEqual(self.observe(0, json.dumps({"attestations": []})), release.ABSENT)

    def test_a_non_empty_list_is_presence(self):
        self.assertEqual(self.observe(0, json.dumps({"attestations": [{"bundle": {}}]})), "present")

    def test_a_not_found_answer_is_absence(self):
        self.assertEqual(self.observe(1, stderr="gh: Not Found (HTTP 404)\n"), release.ABSENT)

    def test_server_errors_are_unavailable(self):
        with self.assertRaisesRegex(release.ReleaseError, "unavailable"):
            self.observe(1, stderr="gh: Bad Gateway (HTTP 502)\n")

    def test_malformed_responses_are_unavailable(self):
        with self.assertRaisesRegex(release.ReleaseError, "unavailable"):
            self.observe(0, stdout="not json")
        with self.assertRaisesRegex(release.ReleaseError, "unavailable"):
            self.observe(0, stdout=json.dumps({"attestations": "many"}))


class PlanTest(unittest.TestCase):
    def test_only_absent_or_unverifiable_subjects_are_planned_and_verified_ones_are_not(self):
        import tempfile
        from pathlib import Path
        inventory = {
            "images": {"core": "ghcr.io/x/core@sha256:" + "1" * 64},
            "mcp": {"asset": NAME, "sha256": DIGEST},
        }
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            release.write_json(directory / "inventory.json", inventory)
            states = {"devlog-mcp.jar": release.ORIGIN, "core": release.ABSENT}
            with patch.object(release, "classify_subject",
                              side_effect=lambda identity_value, name, digest, artifact: states.get(name, release.ABSENT)):
                with patch.object(release, "subjects", return_value={
                        "devlog-mcp.jar": DIGEST, "core": "1" * 64}):
                    missing = evidence.plan(directory, identity())
            self.assertEqual(missing, [("core", "1" * 64)])
            self.assertTrue((directory / "missing-subjects.sha256").is_file())

    def test_an_unverified_subject_never_authorizes_a_new_attestation(self):
        import tempfile
        from pathlib import Path
        inventory = {"images": {}, "mcp": {"asset": NAME, "sha256": DIGEST}}
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            release.write_json(directory / "inventory.json", inventory)
            with patch.object(release, "classify_subject", return_value=release.UNVERIFIED), \
                    patch.object(release, "subjects", return_value={NAME: DIGEST}):
                with self.assertRaisesRegex(release.ReleaseError, "do not verify"):
                    evidence.plan(directory, identity())
            self.assertFalse((directory / "missing-subjects.sha256").exists())


if __name__ == "__main__":
    unittest.main()
