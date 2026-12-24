import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest

import operations_publication as publication

VERSION = "ops-1"
SOURCE = "a" * 40
OTHER = "b" * 40


class FakeHost:
    """In-memory GitHub Release host with the same surface as GhHost. Records every write."""

    def __init__(self):
        self.tag = None          # commit sha of the lightweight tag, when it exists
        self.release_state = None  # None | {"draft", "prerelease", "target", "assets": {name: bytes}}
        self.writes = []
        self.fail_upload_after = None
        self.download_override = {}
        self.lag_reads = 0  # reads after creation that do not yet show the new draft

    def tag_commit(self, version):
        return self.tag

    def release(self, version):
        if self.lag_reads and self.release_state is not None:
            self.lag_reads -= 1
            return None
        if self.release_state is None:
            return None
        return {
            "draft": self.release_state["draft"],
            "prerelease": self.release_state.get("prerelease", False),
            "target": self.release_state["target"],
            "assets": {name: {"name": name} for name in self.release_state["assets"]},
        }

    def create_draft(self, version, source_sha):
        self.writes.append(("create", version))
        self.release_state = {"draft": True, "prerelease": version.startswith("ops-dev-"),
                              "target": source_sha, "assets": {}}

    def upload(self, version, path):
        if self.fail_upload_after is not None and len(self.release_state["assets"]) >= self.fail_upload_after:
            raise RuntimeError("simulated interruption during upload")
        self.writes.append(("upload", path.name))
        self.release_state["assets"][path.name] = path.read_bytes()

    def download(self, version, name, directory):
        data = self.download_override.get(name, self.release_state["assets"][name])
        target = directory / name
        target.write_bytes(data)
        return target

    def publish(self, version):
        self.writes.append(("publish", version))
        self.tag = self.release_state["target"]
        self.release_state["draft"] = False


class PublicationTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.archive = self.root / "devlog-operations-ops-1.tar.gz"
        self.archive.write_bytes(b"archive bytes")
        self.bundle = self.root / "bundle.jsonl"
        self.bundle.write_text('{"mediaType": "application/vnd.dev.sigstore.bundle.v0.3+json"}\n')
        self.record = self.root / "operations-release.json"
        self.record.write_text(json.dumps({
            "operationsVersion": VERSION,
            "archiveSha256": hashlib.sha256(b"archive bytes").hexdigest(),
            "operationsManifestSha256": "1" * 64,
            "controlSetSha256": "2" * 64,
            "source": {"repository": "Hopeful117/devlog-ai", "sha": SOURCE},
            "workflow": {"path": ".github/workflows/operations-release.yml", "sha": "c" * 40},
        }, sort_keys=True))
        self.host = FakeHost()

    def publish(self, host=None, **options):
        return publication.publish(VERSION, SOURCE, self.archive, self.bundle, self.record,
                                   host or self.host, **options)

    def test_a_development_version_is_published_only_under_its_own_prerelease_tag(self):
        self.assertEqual(self.publish(development=True), "created")
        self.assertEqual(self.host.writes[0], ("create", "ops-dev-1"))
        self.assertEqual(self.host.writes[-1], ("publish", "ops-dev-1"))
        self.assertTrue(self.host.release_state["prerelease"])
        self.assertEqual(set(self.host.release_state["assets"]), set(publication.asset_names(VERSION)))
        writes = list(self.host.writes)
        self.assertEqual(self.publish(development=True), "unchanged")
        self.assertEqual(self.host.writes, writes)

    def test_a_development_tag_is_never_a_version_that_acquisition_accepts(self):
        tag = publication.development_tag("ops-35")
        self.assertEqual(tag, "ops-dev-35")
        self.assertIsNone(publication.VERSION.fullmatch(tag))
        for bad in ("ops-0", "ops-dev-35", "ops-1/../x"):
            with self.subTest(version=bad), self.assertRaises(publication.PublicationConflict):
                publication.development_tag(bad)

    def test_a_development_release_that_is_not_a_prerelease_is_refused(self):
        for draft in (True, False):
            with self.subTest(draft=draft):
                self.host.tag = None if draft else SOURCE
                self.host.release_state = {"draft": draft, "prerelease": False, "target": SOURCE, "assets": {}}
                with self.assertRaisesRegex(publication.PublicationConflict, "prerelease"):
                    self.publish(development=True)
                self.assertEqual(self.host.writes, [])

    def test_first_publication_creates_draft_uploads_all_assets_then_publishes(self):
        self.assertEqual(self.publish(), "created")
        self.assertFalse(self.host.release_state["draft"])
        self.assertEqual(self.host.tag, SOURCE)
        self.assertEqual(self.host.writes[0], ("create", VERSION))
        self.assertEqual(self.host.writes[-1], ("publish", VERSION))
        self.assertEqual(set(self.host.release_state["assets"]),
                         set(publication.asset_names(VERSION)))

    def test_rerun_of_a_finished_publication_changes_nothing(self):
        self.publish()
        writes = list(self.host.writes)
        self.assertEqual(self.publish(), "unchanged")
        self.assertEqual(self.host.writes, writes)

    def test_interrupted_publication_resumes_and_uploads_only_missing_assets(self):
        self.host.fail_upload_after = 1
        with self.assertRaises(RuntimeError):
            self.publish()
        self.assertTrue(self.host.release_state["draft"])
        self.assertIsNone(self.host.tag)
        self.host.fail_upload_after = None
        self.host.writes.clear()
        self.assertEqual(self.publish(), "resumed")
        uploads = [name for kind, name in self.host.writes if kind == "upload"]
        self.assertEqual(len(uploads), 2)
        self.assertFalse(self.host.release_state["draft"])

    def test_modified_draft_asset_is_refused_and_never_replaced(self):
        self.host.release_state = {"draft": True, "target": SOURCE,
                                   "assets": {publication.asset_names(VERSION)[0]: b"tampered"}}
        with self.assertRaisesRegex(publication.PublicationConflict, "digest differs"):
            self.publish()
        self.assertNotIn(("publish", VERSION), self.host.writes)
        self.assertEqual(self.host.release_state["assets"][publication.asset_names(VERSION)[0]], b"tampered")

    def test_published_release_with_a_different_digest_is_refused(self):
        self.publish()
        name = publication.asset_names(VERSION)[1]
        self.host.download_override = {name: b"changed"}
        with self.assertRaisesRegex(publication.PublicationConflict, "published asset digest differs"):
            self.publish()

    def test_published_release_missing_an_asset_is_refused(self):
        self.publish()
        del self.host.release_state["assets"][publication.asset_names(VERSION)[2]]
        with self.assertRaisesRegex(publication.PublicationConflict, "exactly the expected assets"):
            self.publish()

    def test_extra_asset_on_a_draft_is_refused(self):
        self.host.release_state = {"draft": True, "target": SOURCE,
                                   "assets": {"unexpected.bin": b"x"}}
        with self.assertRaisesRegex(publication.PublicationConflict, "assets this release does not own"):
            self.publish()

    def test_conflicting_tag_is_refused_before_any_write(self):
        self.host.tag = OTHER
        with self.assertRaisesRegex(publication.PublicationConflict, "different commit"):
            self.publish()
        self.assertEqual(self.host.writes, [])

    def test_draft_targeting_another_commit_is_refused(self):
        self.host.release_state = {"draft": True, "target": OTHER, "assets": {}}
        with self.assertRaisesRegex(publication.PublicationConflict, "different commit"):
            self.publish()
        self.assertEqual(self.host.writes, [])

    def test_published_release_without_its_tag_is_refused(self):
        self.host.release_state = {"draft": False, "target": SOURCE, "assets": {}}
        with self.assertRaisesRegex(publication.PublicationConflict, "without its tag"):
            self.publish()

    def test_modified_archive_is_refused_before_any_remote_read(self):
        self.archive.write_bytes(b"tampered archive")
        with self.assertRaisesRegex(publication.PublicationConflict, "does not match the archive"):
            self.publish()
        self.assertEqual(self.host.writes, [])

    def test_record_for_another_source_or_version_is_refused(self):
        record = json.loads(self.record.read_text())
        for key, value in (("source", {"sha": OTHER}), ("operationsVersion", "ops-2")):
            with self.subTest(field=key):
                changed = dict(record, **{key: value})
                self.record.write_text(json.dumps(changed))
                with self.assertRaises(publication.PublicationConflict):
                    self.publish()
        self.record.write_text(json.dumps(record))

    def test_malformed_inputs_are_refused(self):
        for bad in ("latest", "ops-0", "ops-1/../x"):
            with self.subTest(version=bad), self.assertRaises(publication.PublicationConflict):
                publication.publish(bad, SOURCE, self.archive, self.bundle, self.record, self.host)
        with self.assertRaises(publication.PublicationConflict):
            publication.publish(VERSION, "short", self.archive, self.bundle, self.record, self.host)
        self.bundle.write_text("not json\n")
        with self.assertRaisesRegex(publication.PublicationConflict, "JSON lines"):
            self.publish()

    def test_cli_reports_refusals_with_nonzero_exit(self):
        self.archive.write_bytes(b"tampered")
        code = publication.main(["publish", "--version", VERSION, "--repo", "o/r", "--source-sha", SOURCE,
                                 "--archive", str(self.archive), "--bundle", str(self.bundle),
                                 "--record", str(self.record)])
        self.assertEqual(code, 1)

    def test_draft_that_is_not_yet_visible_is_read_back_after_a_lag(self):
        self.host.lag_reads = 2
        pauses = []
        result = publication.publish(VERSION, SOURCE, self.archive, self.bundle, self.record,
                                     self.host, pause=pauses.append)
        self.assertEqual(result, "created")
        self.assertEqual(pauses, [0, 1])
        self.assertEqual(self.host.writes[-1], ("publish", VERSION))

    def test_persistent_readback_failure_stops_before_any_upload(self):
        self.host.lag_reads = 1000
        with self.assertRaisesRegex(publication.PublicationConflict, "could not be read back"):
            publication.publish(VERSION, SOURCE, self.archive, self.bundle, self.record,
                                self.host, pause=lambda attempt: None)
        self.assertEqual([kind for kind, _ in self.host.writes], ["create"])


class GhHostTest(unittest.TestCase):
    """The real GhHost against a fake gh executable that returns recorded CLI output."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.gh = self.root / "gh"
        self.gh.write_text(
            "#!/bin/sh\n"
            "case \"$*\" in\n"
            "  *'release view ops-1'*) cat \"$FAKE_VIEW\" ;;\n"
            "  *'release view ops-9'*) echo 'release not found' >&2; exit 1 ;;\n"
            "  *) echo 'unexpected' >&2; exit 2 ;;\n"
            "esac\n")
        self.gh.chmod(self.gh.stat().st_mode | stat.S_IXUSR)
        self.view = self.root / "view.json"
        os.environ["FAKE_VIEW"] = str(self.view)
        self.addCleanup(os.environ.pop, "FAKE_VIEW", None)

    def test_draft_is_parsed_from_a_direct_tag_read(self):
        self.view.write_text(json.dumps({"tagName": "ops-1", "isDraft": True,
                                         "targetCommitish": SOURCE, "assets": [{"name": "a.tar.gz"}]}))
        host = publication.GhHost("o/r", gh=str(self.gh))
        self.assertEqual(host.release("ops-1"), {"draft": True, "prerelease": False, "target": SOURCE,
                                                 "assets": {"a.tar.gz": {"name": "a.tar.gz"}}})

    def test_only_a_development_draft_is_created_as_a_prerelease(self):
        calls = []
        host = publication.GhHost("o/r", gh=str(self.gh))
        host._run = lambda *args, **options: calls.append(args)
        host.create_draft("ops-1", SOURCE)
        host.create_draft("ops-dev-35", SOURCE)
        self.assertNotIn("--prerelease", calls[0])
        self.assertIn("Operations ops-1", calls[0])
        self.assertIn("--prerelease", calls[1])
        self.assertIn("Operations ops-35 (Development)", calls[1])
        for call in calls:
            self.assertIn("--draft", call)
            self.assertIn("--latest=false", call)

    def test_missing_release_is_none_and_other_failures_are_refused(self):
        host = publication.GhHost("o/r", gh=str(self.gh))
        self.assertIsNone(host.release("ops-9"))
        with self.assertRaises(publication.PublicationConflict):
            host.release("ops-2")

    def test_a_different_tag_in_the_answer_is_refused(self):
        self.view.write_text(json.dumps({"tagName": "ops-2", "isDraft": True, "targetCommitish": SOURCE, "assets": []}))
        with self.assertRaisesRegex(publication.PublicationConflict, "different tag"):
            publication.GhHost("o/r", gh=str(self.gh)).release("ops-1")


if __name__ == "__main__":
    unittest.main()
