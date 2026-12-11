"""Build evidence contract: strict shape, origin admission, draft and image binding."""

import copy
import hashlib
import unittest
from unittest.mock import patch

import evidence
import release

VERSION = "v0.4.0-rc.21"
SOURCE = "a" * 40
WORKFLOW = "b" * 40


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def inventory():
    images = {component: f"ghcr.io/hopeful117/devlog-ai-release-{component}@sha256:{digest(component)}"
              for component in ("core", "ai-engine", "frontend")}
    return {
        "images": images,
        "mcp": {"asset": "devlog-mcp.jar", "sha256": digest("jar")},
        "standalone": {"asset": f"devlog-install-{VERSION}-linux-amd64.tar.gz", "sha256": digest("bundle")},
        "deploymentManager": {"asset": f"devlog-deploy-{VERSION}.tar.gz", "sha256": digest("manager")},
        "compatibilityReport": {"asset": f"devlog-compatibility-{VERSION}.json", "sha256": digest("report")},
    }


def identity(attempt=1):
    return {
        "releaseVersion": VERSION,
        "source": {"repository": "Hopeful117/devlog-ai", "sha": SOURCE},
        "workflow": {"path": ".github/workflows/release.yml", "sha": WORKFLOW, "runId": 48797509184,
                     "attempt": attempt},
    }


def assets(inv):
    return {name: digest(name) for name in evidence.draft_files(inv)}


def record():
    inv = inventory()
    return evidence.build_record(
        identity(), inv, assets(inv),
        {"sourceVersion": "v0.4.0-rc.19", "sourceManifestSha256": digest("source"), "result": "PASS"},
    )


def run():
    return {"name": evidence.ORIGIN_RUN_NAME, "path": evidence.ORIGIN_WORKFLOW, "id": 48797509184,
            "run_attempt": 1, "head_sha": WORKFLOW}


def jobs(**overrides):
    result = [
        {"name": "Reserve, validate candidate and stage verified bytes", "conclusion": "success"},
        {"name": "Attest the staged artifact identities", "conclusion": "failure"},
        {"name": "Verify remote artifacts and finalize the public prerelease", "conclusion": "skipped"},
    ]
    for item in result:
        if item["name"].startswith("Attest") and "attest" in overrides:
            item["conclusion"] = overrides["attest"]
    return result


def draft(rec, **overrides):
    value = {
        "id": 478294597, "draft": True, "prerelease": True, "tag_name": VERSION,
        "target_commitish": SOURCE, "author": {"login": evidence.BOT},
        "assets": [{"name": name, "digest": f"sha256:{digest_value}"}
                   for name, digest_value in rec["assets"].items()],
    }
    value.update(overrides)
    return value


def images(rec):
    return {component: reference.split("@sha256:")[1]
            for component, reference in rec["inventory"]["images"].items()}


class EvidenceShapeTest(unittest.TestCase):
    def test_a_built_record_validates(self):
        evidence.validate_record(record())

    def test_unexpected_or_missing_keys_are_rejected(self):
        for mutate in (lambda r: r.update(extra=1), lambda r: r.pop("assets")):
            with self.subTest():
                changed = record()
                mutate(changed)
                with self.assertRaisesRegex(release.ReleaseError, "unexpected shape"):
                    evidence.validate_record(changed)

    def test_continuation_cannot_be_recorded_as_an_original_build(self):
        with self.assertRaisesRegex(release.ReleaseError, "attempt 1"):
            evidence.build_record(identity(attempt=2), inventory(), {}, {"sourceVersion": "v", "sourceManifestSha256": digest("s"), "result": "PASS"})

    def test_origin_attempt_other_than_one_is_rejected(self):
        changed = record()
        changed["origin"]["attempt"] = 2
        with self.assertRaisesRegex(release.ReleaseError, "origin identity"):
            evidence.validate_record(changed)

    def test_a_modified_asset_digest_set_is_rejected(self):
        changed = record()
        changed["assets"].pop(release.JAR)
        with self.assertRaisesRegex(release.ReleaseError, "asset digests"):
            evidence.validate_record(changed)

    def test_a_release_without_a_compatibility_pair_is_recorded_as_not_evaluated(self):
        changed = record()
        changed["compatibility"] = dict(evidence.NOT_EVALUATED)
        evidence.validate_record(changed)

    def test_non_pass_compatibility_is_rejected(self):
        changed = record()
        changed["compatibility"]["result"] = "FAIL"
        with self.assertRaisesRegex(release.ReleaseError, "compatibility"):
            evidence.validate_record(changed)

    def test_uppercase_or_short_digests_are_rejected(self):
        changed = record()
        name = next(iter(changed["assets"]))
        changed["assets"][name] = changed["assets"][name].upper()
        with self.assertRaisesRegex(release.ReleaseError, "asset digests"):
            evidence.validate_record(changed)


class AdmissionTest(unittest.TestCase):
    def setUp(self):
        self.rec = record()

    def admit(self, run_value=None, jobs_value=None, draft_value=None, images_value=None):
        return evidence.admit(
            self.rec,
            run_value if run_value is not None else run(),
            jobs_value if jobs_value is not None else jobs(),
            draft_value if draft_value is not None else draft(self.rec),
            images_value if images_value is not None else images(self.rec),
        )

    def test_consistent_observations_are_admitted(self):
        self.assertTrue(self.admit())

    def assertRefused(self, pattern, **kwargs):
        with self.assertRaisesRegex(release.ReleaseError, pattern):
            self.admit(**kwargs)

    def test_a_different_workflow_run_is_refused(self):
        self.assertRefused("not the release workflow", run_value={**run(), "name": "CI"})

    def test_a_different_run_identity_is_refused(self):
        self.assertRefused("identity mismatch", run_value={**run(), "id": 1})

    def test_a_run_dispatched_from_another_revision_is_refused(self):
        self.assertRefused("recorded workflow revision", run_value={**run(), "head_sha": "c" * 40})

    def test_a_rerun_attempt_cannot_be_admitted_as_origin(self):
        self.assertRefused("attempt must be 1", run_value={**run(), "run_attempt": 2})

    def test_a_failed_staging_is_refused(self):
        failed = [{"name": "Reserve, validate candidate and stage verified bytes", "conclusion": "failure"}]
        self.assertRefused("staging did not complete", jobs_value=failed)

    def test_an_already_published_origin_is_refused(self):
        published = jobs() + [{"name": "Verify remote artifacts and finalize the public prerelease",
                               "conclusion": "success"}]
        self.assertRefused("already published", jobs_value=published)

    def test_a_draft_created_by_someone_else_is_refused(self):
        self.assertRefused("created by the release workflow", draft_value=draft(self.rec, author={"login": "ludo"}))

    def test_a_draft_for_another_tag_or_commit_is_refused(self):
        self.assertRefused("identity does not match", draft_value=draft(self.rec, tag_name="v0.4.0-rc.22"))
        self.assertRefused("identity does not match", draft_value=draft(self.rec, target_commitish="c" * 40))

    def test_a_modified_asset_is_refused(self):
        changed = draft(self.rec)
        changed["assets"][0]["digest"] = "sha256:" + "0" * 64
        self.assertRefused("digest mismatch", draft_value=changed)

    def test_an_extra_asset_is_refused(self):
        changed = draft(self.rec)
        changed["assets"].append({"name": "extra.bin", "digest": "sha256:" + "1" * 64})
        self.assertRefused("do not match", draft_value=changed)

    def test_a_mismatched_staged_image_is_refused(self):
        wrong = images(self.rec)
        wrong["core"] = "0" * 64
        self.assertRefused("Staged image digests", images_value=wrong)


class WriteFromStagedBytesTest(unittest.TestCase):
    def test_record_is_written_from_observed_bytes_and_passing_pair_only(self):
        import json
        import tempfile
        from pathlib import Path as P
        inv = inventory()
        with tempfile.TemporaryDirectory() as tmp:
            directory = P(tmp)
            for name in evidence.draft_files(inv):
                (directory / name).write_bytes(name.encode())
            (directory / inv["compatibilityReport"]["asset"]).write_text(json.dumps({
                "pairs": [{"result": "PASS", "sourceReleaseVersion": "v0.4.0-rc.19",
                           "sourceManifestSha256": digest("source")}]}))
            release.write_json(directory / "inventory.json", inv)
            with patch.object(release, "release_identity", return_value=identity()):
                written = evidence.write_record(directory, identity())
            self.assertEqual(written["compatibility"]["result"], "PASS")
            self.assertEqual(written["assets"][release.JAR], hashlib.sha256(release.JAR.encode()).hexdigest())
            self.assertEqual(json.loads((directory / evidence.RECORD).read_text())["kind"], evidence.KIND)

    def test_a_failing_or_ambiguous_pair_is_not_recorded(self):
        import json
        import tempfile
        from pathlib import Path as P
        inv = inventory()
        with tempfile.TemporaryDirectory() as tmp:
            directory = P(tmp)
            for name in evidence.draft_files(inv):
                (directory / name).write_bytes(name.encode())
            (directory / inv["compatibilityReport"]["asset"]).write_text(json.dumps({
                "pairs": [{"result": "FAIL", "sourceReleaseVersion": "v", "sourceManifestSha256": digest("s")}]}))
            release.write_json(directory / "inventory.json", inv)
            with patch.object(release, "release_identity", return_value=identity()):
                with self.assertRaisesRegex(release.ReleaseError, "did not pass"):
                    evidence.write_record(directory, identity())


class ContinuationPredicateTest(unittest.TestCase):
    def test_predicate_separates_origin_build_from_continuation(self):
        predicate = evidence.continuation_predicate(record(), 55, 1, "d" * 40)
        self.assertEqual(predicate["origin"]["runId"], 48797509184)
        self.assertEqual(predicate["origin"]["workflowSha"], WORKFLOW)
        self.assertEqual(predicate["continuation"]["workflow"], evidence.CONTINUE_WORKFLOW)
        self.assertEqual(predicate["continuation"]["runId"], 55)
        self.assertNotEqual(predicate["origin"], predicate["continuation"])


if __name__ == "__main__":
    unittest.main()
