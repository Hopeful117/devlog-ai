"""Run the real github-release.sh against fixture GitHub state through a fake gh.

The fake answers only the endpoints the script uses and records every mutation,
so each test can assert both the outcome and that nothing was deleted or
published when it must not be.
"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "github-release.sh"
VERSION = "v0.4.0-rc.21"
SOURCE = "a" * 40
OTHER = "c" * 40
BUNDLE = f"devlog-install-{VERSION}-linux-amd64.tar.gz"
MANAGER = f"devlog-deploy-{VERSION}.tar.gz"
COMPATIBILITY = f"devlog-compatibility-{VERSION}.json"
BASE = ["devlog-mcp.jar", "devlog-mcp.jar.sha256", BUNDLE, MANAGER, COMPATIBILITY]
MANIFEST = b'{"fixture": true}\n'
MANIFEST_DIGEST = "sha256:" + hashlib.sha256(MANIFEST).hexdigest()

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, subprocess, sys
from pathlib import Path
state = json.loads(Path(os.environ["FAKE_GH_STATE"]).read_text())
args = sys.argv[1:]
log = Path(os.environ["FAKE_GH_STATE"]).with_suffix(".log")
with log.open("a") as handle:
    handle.write(" ".join(args) + "\n")
if args[:1] != ["api"]:
    sys.exit("fake gh: unsupported command")
method = args[args.index("--method") + 1] if "--method" in args else "GET"
jq = args[args.index("--jq") + 1] if "--jq" in args else None
path = next(arg for arg in args[1:] if arg.startswith("repos/") or arg.startswith("/repos/")
            or "api.github.com" in arg or arg.startswith("https://"))
path = path.replace("https://api.github.com/", "").lstrip("/")
if method == "DELETE":
    with log.open("a") as handle:
        handle.write("MUTATION DELETE " + path + "\n")
    sys.exit(0)
if method != "GET" and "-f" not in args:
    sys.exit(f"fake gh: unexpected mutation {method} {path}")
if path.endswith("/releases") or "/releases?" in path:
    body = state["releases"]
elif "/releases/" in path and path.rsplit("/", 1)[-1].isdigit():
    body = next((r for r in state["releases"] if str(r["id"]) == path.rsplit("/", 1)[-1]), None)
    if body is None:
        sys.stderr.write("gh: Not Found (HTTP 404)\n"); sys.exit(1)
elif "/git/ref/tags/" in path:
    if state.get("tag_error"):
        sys.stderr.write(state["tag_error"] + "\n"); sys.exit(1)
    if state.get("tag") is None:
        sys.stderr.write("gh: Not Found (HTTP 404)\n"); sys.exit(1)
    body = state["tag"]
elif path.endswith("repos/Hopeful117/devlog-ai"):
    body = {"visibility": "public"}
else:
    sys.stderr.write("fake gh: endpoint not modelled\n"); sys.exit(2)
text = json.dumps(body)
if jq:
    text = subprocess.run(["jq", "-r", jq], input=text, capture_output=True, text=True, check=True).stdout
sys.stdout.write(text if text.endswith("\n") else text + "\n")
'''


def asset(name, digest=None):
    return {"name": name, "id": abs(hash(name)) % 10**6, "state": "uploaded",
            "digest": digest or "sha256:" + "1" * 64, "size": 1}


def release(**overrides):
    value = {"id": 478294597, "draft": True, "prerelease": True, "tag_name": VERSION,
             "target_commitish": SOURCE, "assets": [], "author": {"login": "github-actions[bot]"}}
    value.update(overrides)
    return value


class GithubReleaseFixtureTest(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="gh-fixture-"))
        self.addCleanup(shutil.rmtree, self.directory, True)
        bindir = self.directory / "bin"
        bindir.mkdir()
        fake = bindir / "gh"
        fake.write_text(FAKE_GH)
        fake.chmod(0o755)
        self.state = self.directory / "state.json"
        self.env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}",
                    "FAKE_GH_STATE": str(self.state), "GITHUB_REPOSITORY": "Hopeful117/devlog-ai",
                    "GITHUB_RUN_ATTEMPT": "1", "RELEASE_VERSION": VERSION, "SOURCE_SHA": SOURCE,
                    "REPOSITORY_VISIBILITY": "public", "GH_TOKEN": "fixture-not-a-secret"}
        self.staged = self.directory / "staged"
        self.staged.mkdir()
        (self.staged / "inventory.json").write_text(json.dumps({
            "mcp": {"asset": "devlog-mcp.jar"},
            "standalone": {"asset": BUNDLE}, "deploymentManager": {"asset": MANAGER},
            "compatibilityReport": {"asset": COMPATIBILITY},
        }))
        (self.staged / "release-manifest.json").write_bytes(MANIFEST)

    def set_state(self, releases, tag=None, tag_error=None):
        state = {"releases": releases, "tag": tag}
        if tag_error:
            state["tag_error"] = tag_error
        self.state.write_text(json.dumps(state))

    def run_op(self, *args):
        return subprocess.run(["bash", str(SCRIPT), *args], env=self.env, capture_output=True, text=True, check=False)

    def mutations(self):
        log = self.state.with_suffix(".log")
        return log.read_text() if log.exists() else ""

    def test_discard_empty_removes_only_this_runs_empty_placeholder(self):
        self.set_state([release()])
        result = self.run_op("discard-empty")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("MUTATION DELETE repos/Hopeful117/devlog-ai/releases/478294597", self.mutations())

    def test_discard_empty_preserves_a_draft_that_holds_assets(self):
        self.set_state([release(assets=[asset("devlog-mcp.jar")])])
        result = self.run_op("discard-empty")
        self.assertEqual(result.returncode, 0)
        self.assertIn("preserved for continuation", result.stdout)
        self.assertNotIn("MUTATION", self.mutations())

    def test_discard_empty_refuses_an_empty_reservation_for_another_revision(self):
        self.set_state([release(target_commitish=OTHER)])
        result = self.run_op("discard-empty")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("MUTATION", self.mutations())

    def test_discard_empty_refuses_several_matching_releases(self):
        self.set_state([release(), release(id=1)])
        result = self.run_op("discard-empty")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("MUTATION", self.mutations())

    def test_discard_empty_is_a_no_op_without_a_reservation(self):
        self.set_state([])
        result = self.run_op("discard-empty")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("MUTATION", self.mutations())

    def test_a_second_run_cannot_discard_a_published_release(self):
        self.set_state([release(draft=False)])
        result = self.run_op("discard-empty")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("MUTATION", self.mutations())

    def test_reservation_check_refuses_when_a_draft_already_holds_the_version(self):
        self.set_state([release(assets=[asset("x")])])
        result = self.run_op("check")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already reserves this version", result.stdout)

    def test_observe_tag_reports_an_absent_tag_as_an_empty_object(self):
        self.set_state([], tag=None)
        result = self.run_op("observe-tag")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {})

    def test_observe_tag_refuses_a_service_error_instead_of_reporting_absence(self):
        self.set_state([], tag_error="gh: Bad Gateway (HTTP 502)")
        result = self.run_op("observe-tag")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "")

    def test_publish_refuses_a_tag_at_another_commit_without_mutation(self):
        assets = [asset(name) for name in BASE]
        self.set_state([release(assets=assets)], tag={"object": {"sha": OTHER, "type": "commit"}})
        result = self.run_op("publish", str(self.staged), "478294597")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not point at the verified source", result.stdout)
        self.assertNotIn("MUTATION", self.mutations())

    def test_publish_refuses_a_draft_whose_uploaded_manifest_differs(self):
        assets = [asset(name) for name in BASE] + [asset("release-manifest.json", "sha256:" + "9" * 64)]
        self.set_state([release(assets=assets)], tag=None)
        result = self.run_op("publish", str(self.staged), "478294597")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Uploaded manifest differs", result.stdout)
        self.assertNotIn("MUTATION", self.mutations())

    def test_publish_refuses_a_published_release_whose_manifest_differs_and_never_changes_it(self):
        assets = [asset(name) for name in BASE] + [asset("release-manifest.json", "sha256:" + "9" * 64)]
        self.set_state([release(draft=False, assets=assets)], tag={"object": {"sha": SOURCE, "type": "commit"}})
        result = self.run_op("publish", str(self.staged), "478294597")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Published manifest differs", result.stdout)
        self.assertNotIn("MUTATION", self.mutations())

    def test_publish_refuses_a_published_release_that_does_not_own_the_tag(self):
        assets = [asset(name) for name in BASE] + [asset("release-manifest.json", MANIFEST_DIGEST)]
        self.set_state([release(draft=False, assets=assets)], tag={"object": {"sha": OTHER, "type": "commit"}})
        result = self.run_op("publish", str(self.staged), "478294597")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not own the exact tag", result.stdout)
        self.assertNotIn("MUTATION", self.mutations())

    def test_publish_refuses_when_several_records_match_the_version(self):
        self.set_state([release(), release(id=1)])
        result = self.run_op("publish", str(self.staged), "478294597")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("MUTATION", self.mutations())

    def test_fetch_refuses_an_unexpected_asset_before_downloading_anything(self):
        assets = [asset(name) for name in BASE] + [asset("rogue.bin")]
        self.set_state([release(assets=assets)])
        destination = self.directory / "fetched"
        result = self.run_op("fetch", str(destination), "478294597")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("do not match this version's identity", result.stdout)
        self.assertFalse((destination / "rogue.bin").exists())
        self.assertNotIn("releases/assets", self.mutations())


if __name__ == "__main__":
    unittest.main()
