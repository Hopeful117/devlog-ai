"""Build evidence contract: strict shape, complete origin admission, publication state and binding."""

import copy
import hashlib
import unittest
from unittest.mock import patch

import evidence
import release

VERSION = "v0.4.0-rc.21"
SOURCE = "a" * 40
WORKFLOW = "b" * 40
RUN_ID = 48797509184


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
        "workflow": {"path": ".github/workflows/release.yml", "sha": WORKFLOW, "runId": RUN_ID,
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
    return {"name": evidence.ORIGIN_RUN_NAME, "path": evidence.ORIGIN_WORKFLOW, "id": RUN_ID,
            "run_attempt": 1, "head_sha": WORKFLOW}


def job(name, conclusion="success", **overrides):
    value = {"name": name, "conclusion": conclusion, "run_id": RUN_ID, "run_attempt": 1, "head_sha": WORKFLOW}
    value.update(overrides)
    return value


def jobs(**overrides):
    """The complete origin job set. Overrides map a REQUIRED_JOBS key or 'attest'/'publish' to a conclusion."""
    result = [job(name) for name in evidence.REQUIRED_JOBS.values()]
    result.append(job(evidence.ATTEST_JOB, overrides.get("attest", "failure")))
    result.append(job(evidence.PUBLISH_JOB, overrides.get("publish", "skipped")))
    for key, name in evidence.REQUIRED_JOBS.items():
        if key in overrides:
            result = [{**item, "conclusion": overrides[key]} if item["name"] == name else item for item in result]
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


def with_manifest(value, manifest_digest="c" * 64):
    return {**value, "assets": value["assets"] + [{"name": "release-manifest.json",
                                                    "digest": f"sha256:{manifest_digest}"}]}


def tag(sha=SOURCE, kind="commit"):
    return {"ref": f"refs/tags/{VERSION}", "object": {"sha": sha, "type": kind}}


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
            evidence.build_record(identity(attempt=2), inventory(), {},
                                  {"sourceVersion": "v", "sourceManifestSha256": digest("s"), "result": "PASS"})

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

    def test_uppercase_digests_are_rejected(self):
        changed = record()
        name = next(iter(changed["assets"]))
        changed["assets"][name] = changed["assets"][name].upper()
        with self.assertRaisesRegex(release.ReleaseError, "asset digests"):
            evidence.validate_record(changed)


class AdmissionTest(unittest.TestCase):
    def setUp(self):
        self.rec = record()

    def admit(self, run_value=None, jobs_value=None, draft_value=None, images_value=None, tag_value=None):
        return evidence.admit(
            self.rec,
            run_value if run_value is not None else run(),
            jobs_value if jobs_value is not None else jobs(),
            draft_value if draft_value is not None else draft(self.rec),
            images_value if images_value is not None else images(self.rec),
            tag_value,
        )

    def assertRefused(self, pattern, **kwargs):
        with self.assertRaisesRegex(release.ReleaseError, pattern):
            self.admit(**kwargs)

    def test_a_consistent_unpublished_origin_is_admitted_as_staged(self):
        self.assertEqual(self.admit(), "staged")

    def test_a_different_workflow_run_is_refused(self):
        self.assertRefused("not the release workflow", run_value={**run(), "name": "CI"})

    def test_a_different_run_identity_is_refused(self):
        self.assertRefused("identity mismatch", run_value={**run(), "id": 1})

    def test_a_run_dispatched_from_another_revision_is_refused(self):
        self.assertRefused("recorded workflow revision", run_value={**run(), "head_sha": "c" * 40})

    def test_a_rerun_attempt_cannot_be_admitted_as_origin(self):
        self.assertRefused("attempt must be 1", run_value={**run(), "run_attempt": 2})

    def test_every_required_origin_job_must_have_succeeded(self):
        for key in evidence.REQUIRED_JOBS:
            with self.subTest(job=key):
                self.assertRefused("incomplete, failed or ambiguous", jobs_value=jobs(**{key: "failure"}))
                self.assertRefused("incomplete, failed or ambiguous", jobs_value=jobs(**{key: "cancelled"}))

    def test_a_missing_required_origin_job_is_refused(self):
        for name in evidence.REQUIRED_JOBS.values():
            with self.subTest(job=name):
                partial = [item for item in jobs() if item["name"] != name]
                self.assertRefused("missing or ambiguous", jobs_value=partial)

    def test_a_duplicated_required_job_is_ambiguous_and_refused(self):
        duplicate = jobs() + [job(evidence.REQUIRED_JOBS["build"])]
        self.assertRefused("missing or ambiguous", jobs_value=duplicate)

    def test_jobs_from_another_attempt_or_run_are_not_origin_evidence(self):
        for bad in ({"run_attempt": 2}, {"run_id": 1}, {"head_sha": "c" * 40}):
            with self.subTest(bad=bad):
                wrong = [job(name, **bad) if name == evidence.REQUIRED_JOBS["quality"]
                         else job(name) for name in evidence.REQUIRED_JOBS.values()]
                wrong += [job(evidence.ATTEST_JOB, "failure"), job(evidence.PUBLISH_JOB, "skipped")]
                self.assertRefused("not bound to the origin run", jobs_value=wrong)

    def test_an_unexpected_attestation_or_publication_conclusion_is_refused(self):
        self.assertRefused("attestation evidence", jobs_value=jobs(attest="in_progress"))
        self.assertRefused("publication evidence", jobs_value=jobs(publish="neutral"))

    def test_a_missing_attestation_job_is_refused(self):
        partial = [item for item in jobs() if item["name"] != evidence.ATTEST_JOB]
        self.assertRefused("missing or ambiguous", jobs_value=partial)

    def test_a_draft_created_by_someone_else_is_refused(self):
        self.assertRefused("created by the release workflow", draft_value=draft(self.rec, author={"login": "ludo"}))

    def test_a_draft_for_another_tag_or_commit_is_refused(self):
        self.assertRefused("identity does not match", draft_value=draft(self.rec, tag_name="v0.4.0-rc.22"))
        self.assertRefused("identity does not match", draft_value=draft(self.rec, target_commitish="c" * 40))

    def test_a_modified_asset_is_refused(self):
        changed = draft(self.rec)
        changed["assets"][0]["digest"] = "sha256:" + "0" * 64
        self.assertRefused("digest mismatch", draft_value=changed)

    def test_an_extra_asset_other_than_the_manifest_is_refused(self):
        changed = draft(self.rec)
        changed["assets"].append({"name": "extra.bin", "digest": "sha256:" + "1" * 64})
        self.assertRefused("do not match", draft_value=changed)

    def test_a_mismatched_staged_image_is_refused(self):
        wrong = images(self.rec)
        wrong["core"] = "0" * 64
        self.assertRefused("Staged image digests", images_value=wrong)

    def test_a_tag_at_another_commit_is_refused(self):
        self.assertRefused("does not point at", tag_value=tag(sha="c" * 40))

    def test_a_tag_object_that_is_not_a_commit_is_refused(self):
        self.assertRefused("does not point at", tag_value=tag(kind="tag"))

    def test_a_partially_published_tag_with_a_draft_is_tag_created(self):
        self.assertEqual(self.admit(tag_value=tag()), "tag-created")

    def test_an_uploaded_manifest_on_a_draft_is_admitted_for_identical_bytes_later(self):
        self.assertEqual(self.admit(draft_value=with_manifest(draft(self.rec))), "manifest-uploaded")

    def test_a_published_release_with_its_tag_and_all_assets_is_published(self):
        published = with_manifest(draft(self.rec, draft=False))
        self.assertEqual(self.admit(draft_value=published, tag_value=tag(), jobs_value=jobs(publish="failure")),
                         "published")

    def test_a_published_release_without_its_tag_is_refused(self):
        published = with_manifest(draft(self.rec, draft=False))
        self.assertRefused("not the complete release", draft_value=published)

    def test_a_published_release_without_the_manifest_is_refused(self):
        self.assertRefused("not the complete release", draft_value=draft(self.rec, draft=False), tag_value=tag())

    def test_a_published_release_by_someone_else_is_refused(self):
        published = with_manifest(draft(self.rec, draft=False, author={"login": "ludo"}))
        self.assertRefused("created by the release workflow", draft_value=published, tag_value=tag())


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
        self.assertEqual(predicate["origin"]["runId"], RUN_ID)
        self.assertEqual(predicate["origin"]["workflowSha"], WORKFLOW)
        self.assertEqual(predicate["continuation"]["workflow"], evidence.CONTINUE_WORKFLOW)
        self.assertEqual(predicate["continuation"]["runId"], 55)
        self.assertNotEqual(predicate["origin"], predicate["continuation"])


if __name__ == "__main__":
    unittest.main()
