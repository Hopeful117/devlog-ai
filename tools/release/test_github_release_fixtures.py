"""Run the real github-release.sh against fixture GitHub state through a fake gh.

The fake answers only the endpoints the script uses and records every mutation,
so each test can assert both the outcome and that nothing was deleted or
published when it must not be.
"""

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

    def set_state(self, releases, tag=None):
        self.state.write_text(json.dumps({"releases": releases, "tag": tag}))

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
        self.set_state([release(assets=[{"name": "devlog-mcp.jar", "digest": "sha256:" + "1" * 64}])])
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
        self.set_state([release(assets=[{"name": "x", "digest": "sha256:" + "1" * 64}])])
        result = self.run_op("check")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already reserves this version", result.stdout)

    def test_publish_refuses_when_the_tag_already_exists(self):
        self.set_state([release()], tag={"object": {"sha": SOURCE, "type": "commit"}})
        result = self.run_op("publish", str(self.directory), "478294597")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("tag already exists", result.stdout)
        self.assertNotIn("MUTATION", self.mutations())


if __name__ == "__main__":
    unittest.main()
