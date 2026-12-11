"""Continuation provenance: origin signer first, declared continuation signer second, never a substitute."""

import json
import unittest
from unittest.mock import patch

import evidence
import release

REPO = "Hopeful117/devlog-ai"
ORIGIN_SHA = "b" * 40
CONTINUE_SHA = "d" * 40
DIGEST = "e" * 64


def identity():
    return {
        "releaseVersion": "v0.4.0-rc.21",
        "source": {"repository": REPO, "sha": "a" * 40},
        "workflow": {"path": release.WORKFLOW, "sha": ORIGIN_SHA, "runId": 48797509184, "attempt": 1},
    }


def predicate():
    record = {
        "origin": {"runId": 48797509184, "attempt": 1},
        "source": {"repository": REPO, "sha": "a" * 40},
        "releaseVersion": "v0.4.0-rc.21",
    }
    record["origin"]["workflow"] = {"sha": ORIGIN_SHA}
    return evidence.continuation_predicate(record, 55, 1, CONTINUE_SHA)


def statement(predicate_type, body):
    return [{"verificationResult": {"statement": {
        "predicateType": predicate_type, "predicate": body,
        "subject": [{"name": "devlog-mcp.jar", "digest": {"sha256": DIGEST}}],
    }}}]


class ContinuationProvenanceTest(unittest.TestCase):
    def verify(self, outputs, continuation=None):
        calls = []

        def fake_run(command, *, stage, cwd=None):
            calls.append(command)
            result = outputs.pop(0)
            if isinstance(result, Exception):
                raise result
            return json.dumps(result)

        with patch.object(release, "run", side_effect=fake_run):
            release.verify_subject(identity(), "devlog-mcp.jar", DIGEST, "devlog-mcp.jar", continuation)
        return calls

    def origin_ok(self):
        return statement(release.PREDICATE_TYPE, identity())

    def declared(self, body=None):
        return {"predicate": body if body is not None else predicate(), "workflowSha": CONTINUE_SHA}

    def test_origin_attestation_is_accepted_without_consulting_continuation(self):
        calls = self.verify([self.origin_ok()], self.declared())
        self.assertEqual(len(calls), 1)
        self.assertIn(f"{REPO}/{release.WORKFLOW}", calls[0])

    def test_missing_origin_attestation_without_declaration_is_refused(self):
        with self.assertRaisesRegex(release.ReleaseError, "does not bind"):
            self.verify([statement(release.PREDICATE_TYPE, {"other": True})])

    def test_declared_continuation_signs_only_with_its_own_signer_and_predicate(self):
        calls = self.verify([statement(release.PREDICATE_TYPE, {"other": True}),
                             statement(release.CONTINUATION_PREDICATE, predicate())], self.declared())
        continuation_call = calls[1]
        self.assertIn(f"{REPO}/{release.CONTINUE_WORKFLOW}", continuation_call)
        self.assertIn(CONTINUE_SHA, continuation_call)
        self.assertIn(release.CONTINUATION_PREDICATE, continuation_call)
        self.assertNotIn(f"{REPO}/{release.WORKFLOW}", continuation_call)

    def test_continuation_for_another_origin_run_is_refused(self):
        other = predicate()
        other["origin"]["runId"] = 1
        with self.assertRaisesRegex(release.ReleaseError, "does not bind"):
            self.verify([statement(release.PREDICATE_TYPE, {}),
                         statement(release.CONTINUATION_PREDICATE, other)], self.declared())

    def test_unavailable_verification_fails_closed_for_both_paths(self):
        error = release.ReleaseError("unavailable")
        with self.assertRaises(release.ReleaseError):
            self.verify([error, error], self.declared())


class ContinuationIdentityTest(unittest.TestCase):
    def base_env(self):
        return {"RELEASE_VERSION": "v0.4.0-rc.21", "SOURCE_SHA": "a" * 40, "GITHUB_REPOSITORY": REPO,
                "GITHUB_WORKFLOW_SHA": CONTINUE_SHA, "GITHUB_RUN_ID": "55", "GITHUB_RUN_ATTEMPT": "1"}

    def test_a_continuation_identity_names_the_origin_build_not_its_own_run(self):
        env = {**self.base_env(), "RELEASE_ORIGIN_RUN_ID": "48797509184", "RELEASE_ORIGIN_ATTEMPT": "1",
               "RELEASE_ORIGIN_WORKFLOW_SHA": ORIGIN_SHA}
        with patch.dict("os.environ", env, clear=True):
            identity_value = release.release_identity()
        self.assertEqual(identity_value["workflow"], {"path": release.WORKFLOW, "sha": ORIGIN_SHA,
                                                       "runId": 48797509184, "attempt": 1})

    def test_a_continuation_cannot_claim_a_rerun_of_the_origin(self):
        env = {**self.base_env(), "RELEASE_ORIGIN_RUN_ID": "48797509184", "RELEASE_ORIGIN_ATTEMPT": "2",
               "RELEASE_ORIGIN_WORKFLOW_SHA": ORIGIN_SHA}
        with patch.dict("os.environ", env, clear=True):
            with self.assertRaisesRegex(release.ReleaseError, "first attempt"):
                release.release_identity()

    def test_without_an_override_the_run_identity_is_the_current_run(self):
        env = {**self.base_env(), "GITHUB_WORKFLOW_SHA": ORIGIN_SHA}
        with patch.dict("os.environ", env, clear=True):
            self.assertEqual(release.release_identity()["workflow"]["runId"], 55)


if __name__ == "__main__":
    unittest.main()
