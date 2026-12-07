import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import release


SOURCE = "1" * 40
WORKFLOW_SHA = "2" * 40
REPO = "Hopeful117/devlog-ai"
VERSION = "v0.4.0-rc.1"
ENV = {
    "GITHUB_REPOSITORY": REPO, "RELEASE_VERSION": VERSION, "SOURCE_SHA": SOURCE,
    "GITHUB_WORKFLOW_SHA": WORKFLOW_SHA, "GITHUB_RUN_ID": "42", "GITHUB_RUN_ATTEMPT": "1",
}


class ReleaseContractTest(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, ENV):
            self.identity = release.release_identity()
        self.images = {
            component: f"{release.image_name(REPO, component)}@sha256:{str(index) * 64}"
            for index, component in enumerate(release.COMPONENTS, 1)
        }
        self.inventory = {"images": self.images, "mcp": {"asset": release.JAR, "sha256": "a" * 64}}

    def test_exact_release_request(self):
        for version in (VERSION, "v1.0.0-0", "v1.0.0-test.10+build.1"):
            release.validate_request(version, SOURCE)
        for version in ("v1.0.0", "0.4.0-rc.1", "v0.04.0-rc.1", "v1.0.0-01", "v1.0.0-a..b", VERSION + "\n"):
            with self.subTest(version=version), self.assertRaises(release.ReleaseError):
                release.validate_request(version, SOURCE)
        for invalid in ("main", SOURCE[:7], "f" * 41, "Z" * 40):
            with self.subTest(revision=invalid), self.assertRaises(release.ReleaseError):
                release.validate_request(VERSION, invalid)

    def test_git_ancestry_and_no_head_substitution(self):
        with tempfile.TemporaryDirectory() as directory:
            def git(*args):
                return subprocess.check_output(["git", "-C", directory, *args], stderr=subprocess.PIPE).decode().strip()

            git("init", "-b", "main")
            git("config", "user.name", "Release Test")
            git("config", "user.email", "release@example.test")
            for path in (release.CONFIGURATION, f"{release.MIGRATIONS}/fixture.sql"):
                fixture = Path(directory) / path
                fixture.parent.mkdir(parents=True, exist_ok=True)
                fixture.write_text("test fixture\n")
            git("add", ".")
            git("commit", "-m", "source")
            source = git("rev-parse", "HEAD")
            git("switch", "-c", "outside-main")
            git("commit", "--allow-empty", "-m", "outside main")
            outside = git("rev-parse", "HEAD")
            git("switch", "main")
            git("commit", "--allow-empty", "-m", "workflow")
            head = git("rev-parse", "HEAD")
            git("update-ref", "refs/remotes/origin/main", head)

            release.authorize_source(directory, source, head)
            for wrong_sha in (outside, SOURCE):
                with self.assertRaises(release.ReleaseError):
                    release.authorize_source(directory, wrong_sha, head)
            with self.assertRaises(release.ReleaseError):
                release.authorize_source(directory, source, source)

    def test_manifest_binds_exact_identity_and_scope(self):
        manifest = release.manifest_for(self.identity, self.inventory)
        release.validate_manifest(manifest, self.identity)
        for key, wrong in (
            ("manifestSchemaVersion", True),
            ("releaseVersion", "v0.4.0-rc.2"),
            ("source", {"repository": REPO, "sha": WORKFLOW_SHA}),
            ("validatedPlatforms", ["linux/arm64"]),
            ("contracts", {"configuration": "https://example.test/main", "migrations": "unknown"}),
            ("active", True),
        ):
            with self.subTest(key=key), self.assertRaises(release.ReleaseError):
                release.validate_manifest({**manifest, key: wrong}, self.identity)
        manifest["provenance"].pop("attestations")
        with self.assertRaises(release.ReleaseError):
            release.validate_manifest(manifest, self.identity)

    def test_all_artifacts_must_be_present_with_immutable_distinct_refs(self):
        for wrong in (
            {"core": self.images["core"]},
            {**self.images, "core": "ghcr.io/hopeful117/devlog-ai-release-core:latest"},
            {**self.images, "core": "ghcr.io/hopeful117/devlog-ai-core@sha256:" + "1" * 64},
            {**self.images, "core": self.images["core"][:-1]},
            {**self.images, "core": self.images["ai-engine"]},
            {**self.images, "core": self.images["core"][:-64] + "2" * 64},
        ):
            with self.subTest(wrong=wrong), self.assertRaises(release.ReleaseError):
                release.validate_inventory({**self.inventory, "images": wrong}, self.identity)

    def test_downloaded_jar_and_checksum_must_both_match(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            jar = directory / release.JAR
            checksum = directory / release.CHECKSUM
            jar.write_bytes(b"synthetic JAR")
            digest = release.file_sha256(jar)
            inventory = {**self.inventory, "mcp": {"asset": release.JAR, "sha256": digest}}
            checksum.write_text(f"{digest}  {release.JAR}\n")
            release.check_jar(inventory, directory)
            jar.write_bytes(b"other bytes")
            with self.assertRaisesRegex(release.ReleaseError, "JAR failed"):
                release.check_jar(inventory, directory)
            checksum.write_text(f"{'f' * 64}  {release.JAR}\n")
            with self.assertRaisesRegex(release.ReleaseError, "checksum asset"):
                release.check_jar(inventory, directory)
            checksum.unlink()
            with self.assertRaises(FileNotFoundError):
                release.check_jar(inventory, directory)

    def test_require_verified_subject_and_source_predicate(self):
        statement = {
            "predicateType": release.PREDICATE_TYPE, "predicate": self.identity,
            "subject": [{"name": release.JAR, "digest": {"sha256": "a" * 64}}],
        }
        response = [{"verificationResult": {"statement": statement}}]
        self.assertTrue(release.matches_attestation(response, self.identity, release.JAR, "a" * 64))
        self.assertFalse(release.matches_attestation([], self.identity, release.JAR, "a" * 64))
        self.assertFalse(release.matches_attestation(response, self.identity, release.JAR, "b" * 64))
        wrong_revision = copy.deepcopy(self.identity)
        wrong_revision["source"]["sha"] = WORKFLOW_SHA
        self.assertFalse(release.matches_attestation(response, wrong_revision, release.JAR, "a" * 64))
        with patch.object(release, "run", return_value=json.dumps(response).encode()) as verify:
            release.verify_attestation(self.identity, release.JAR, "a" * 64, Path(release.JAR))
        command = verify.call_args.args[0]
        self.assertIn(f"{REPO}/{release.WORKFLOW}", command)
        self.assertEqual(command[command.index("--source-digest") + 1], WORKFLOW_SHA)
        self.assertEqual(command[command.index("--signer-digest") + 1], WORKFLOW_SHA)
        self.assertIn("--deny-self-hosted-runners", command)

    def test_artifact_verifier_fails_when_a_remote_oci_subject_cannot_be_verified(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            (directory / release.JAR).write_bytes(b"synthetic JAR")
            digest = release.file_sha256(directory / release.JAR)
            (directory / release.CHECKSUM).write_text(f"{digest}  {release.JAR}\n")
            inventory = {**self.inventory, "mcp": {"asset": release.JAR, "sha256": digest}}
            with patch.object(release, "verify_attestation") as verify:
                release.verify_artifacts(inventory, directory, self.identity)
            self.assertEqual(verify.call_count, 4)
            with patch.object(
                release, "run", side_effect=release.ReleaseError("Required OCI subject unavailable."),
            ), self.assertRaisesRegex(release.ReleaseError, "OCI subject unavailable"):
                release.verify_artifacts(inventory, directory, self.identity)

    def test_duplicate_json_keys_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / release.MANIFEST
            manifest.write_text('{"manifestSchemaVersion":1,"manifestSchemaVersion":2}')
            with self.assertRaises(release.ReleaseError):
                release.read_json(manifest)

    def test_consumers_cannot_substitute_staging_inventory_for_signed_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            release.write_json(directory / "inventory.json", self.inventory)
            with self.assertRaises(FileNotFoundError):
                release.read_verified_manifest(directory, self.identity)


class PublishSimulationTest(unittest.TestCase):
    """Run the actual publication guard against a synthetic CLI, never GitHub."""

    def invoke(self, behavior):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            trace = path / "trace"
            for name in (release.JAR, release.CHECKSUM, release.MANIFEST):
                (path / name).write_text(name + "\n")
            gh = path / "gh"
            gh.write_text("""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

args = sys.argv[1:]
behavior = os.environ["FAKE_CASE"]
directory = Path(os.environ["FAKE_DIR"])
version = os.environ["RELEASE_VERSION"]
source = os.environ["SOURCE_SHA"]
trace = directory / "trace"
with trace.open("a") as log:
    log.write(" ".join(args) + "\\n")
history = trace.read_text()
endpoint = next(arg for arg in args[1:] if "repos/" in arg)
if "/assets?name=" in endpoint:
    sys.exit(1 if behavior == "upload-failure" else 0)
if endpoint.endswith("/releases?per_page=100"):
    if behavior == "existing-release" or "--method POST -f tag_name=" in history:
        print(42)
        if behavior == "lookup-failure":
            sys.exit(1)
elif "/git/ref/tags/" in endpoint:
    if behavior == "existing-tag" or "--method POST -f ref=refs/tags/" in history:
        print(source)
    else:
        print("gh: Not Found (HTTP 404)", file=sys.stderr)
        sys.exit(1)
elif endpoint.endswith("/git/refs"):
    sys.exit(1 if behavior == "tag-race" else 0)
elif endpoint.endswith("/releases"):
    print(42)
elif endpoint.endswith("/releases/42"):
    if "--method PATCH" not in args:
        assets = [
            {"id": 100 + index, "name": name, "state": "uploaded"}
            for index, name in enumerate(("devlog-mcp.jar", "devlog-mcp.jar.sha256", "release-manifest.json"))
        ]
        assets = [asset for asset in assets if f"/assets?name={asset['name']} --method" in history]
        if behavior == "missing-asset" and "/assets?name=release-manifest.json " in history:
            assets.pop()
        if behavior == "draft-changed" and "--method POST -f ref=refs/tags/" in history:
            assets[0]["id"] = 200
        print(json.dumps({
            "id": 42, "draft": "--method PATCH" not in history, "prerelease": True,
            "tag_name": version, "target_commitish": source, "assets": assets,
            "html_url": f"https://github.com/Hopeful117/devlog-ai/releases/tag/{version}",
        }))
elif "/releases/assets/" in endpoint:
    if behavior == "asset-unavailable":
        sys.exit(1)
    index = int(endpoint.rsplit("/", 1)[1]) - 100
    names = ("devlog-mcp.jar", "devlog-mcp.jar.sha256", "release-manifest.json")
    print("different bytes" if behavior == "asset-changed" else names[index])
else:
    print("private")
""")
            gh.chmod(0o755)
            script = Path(__file__).with_name("github-release.sh")
            env = {
                **os.environ, **ENV, "PATH": f"{path}:{os.environ['PATH']}",
                "REPOSITORY_VISIBILITY": "private", "FAKE_CASE": behavior, "FAKE_DIR": directory,
            }
            result = subprocess.run(
                ["bash", str(script), "prepare", str(path)], capture_output=True, check=False, env=env,
            )
            if result.returncode == 0:
                result = subprocess.run(
                    ["bash", str(script), "publish", str(path), "42"],
                    capture_output=True, check=False, env=env,
                )
            return result, trace.read_text()

    def test_existing_version_is_refused_before_any_mutation(self):
        for behavior in ("existing-release", "existing-tag"):
            with self.subTest(behavior=behavior):
                result, trace = self.invoke(behavior)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("--method POST", trace)

    def test_partial_or_inaccessible_release_assets_cannot_finalize(self):
        for behavior in ("upload-failure", "missing-asset", "asset-unavailable", "asset-changed", "lookup-failure"):
            with self.subTest(behavior=behavior):
                result, trace = self.invoke(behavior)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("/git/refs --method POST", trace)
                self.assertNotIn("--method PATCH", trace)

    def test_tag_race_does_not_finalize(self):
        result, trace = self.invoke("tag-race")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("--method PATCH", trace)

    def test_draft_change_after_readback_does_not_finalize(self):
        result, trace = self.invoke("draft-changed")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("/git/refs --method POST", trace)
        self.assertNotIn("--method PATCH", trace)

    def test_finalization_happens_after_readback_and_create_only_tag(self):
        result, trace = self.invoke("success")
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        last_download = trace.rindex("/releases/assets/")
        tag_creation = trace.index("/git/refs --method POST")
        publication = trace.index("--method PATCH")
        self.assertLess(last_download, tag_creation)
        self.assertLess(tag_creation, publication)


class ReservationSimulationTest(unittest.TestCase):
    """Exercise prepare against a synthetic GitHub CLI; never contact GitHub."""

    def invoke(self, behavior):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "devlog-mcp.jar").write_bytes(b"synthetic JAR")
            (root / "devlog-mcp.jar.sha256").write_text("checksum\n")
            trace = root / "trace"
            gh = root / "gh"
            gh.write_text("""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

args = sys.argv[1:]
case = os.environ["FAKE_CASE"]
root = Path(os.environ["FAKE_DIR"])
trace = root / "trace"
with trace.open("a") as out:
    out.write(" ".join(args) + "\\n")
history = trace.read_text()
endpoint = next((arg for arg in args if "repos/" in arg), "")
version = os.environ["RELEASE_VERSION"]
source = os.environ["SOURCE_SHA"]
list_calls = sum(line.count("/releases?per_page=100") for line in history.splitlines())
draft_reads = sum(line.count("/releases/471489616") for line in history.splitlines())
if endpoint.endswith("/releases?per_page=100"):
    if case == "unauthorized" and list_calls > 1:
        print("gh: Forbidden (HTTP 403)", file=sys.stderr); sys.exit(1)
    if case == "infrastructure" and list_calls > 1:
        print("gh: Service Unavailable (HTTP 503)", file=sys.stderr); sys.exit(1)
    if case in ("never-visible", "unauthorized", "infrastructure") and list_calls > 1:
        pass
    elif case == "visible-after-retry" and list_calls == 2:
        pass
    elif case == "conflict" and list_calls > 1:
        print("999")
    elif case == "multiple" and list_calls > 1:
        print("471489616\\n999")
    elif case == "published" and list_calls > 1:
        print("471489616")
    elif list_calls > 1:
        print("471489616")
    else:
        pass
elif endpoint.endswith("/git/ref/tags/" + version):
    if case == "tag-conflict" and list_calls > 1:
        print('{"ref":"refs/tags/' + version + '"}')
    else:
        print("gh: Not Found (HTTP 404)", file=sys.stderr); sys.exit(1)
elif endpoint.endswith("/releases/471489616"):
    if case == "draft-404-once" and draft_reads == 1:
        print("gh: Not Found (HTTP 404)", file=sys.stderr); sys.exit(1)
    elif case == "id-mismatch":
        print(json.dumps({"id": 999, "draft": True, "prerelease": True, "tag_name": version,
                          "target_commitish": source, "assets": []}))
    elif case == "version-mismatch":
        print(json.dumps({"id": 471489616, "draft": True, "prerelease": True, "tag_name": "v0.4.0-rc.2",
                          "target_commitish": source, "assets": []}))
    elif case == "source-mismatch":
        print(json.dumps({"id": 471489616, "draft": True, "prerelease": True, "tag_name": version,
                          "target_commitish": "f" * 40, "assets": []}))
    elif case == "published":
        print(json.dumps({"id": 471489616, "draft": False, "prerelease": True, "tag_name": version,
                          "target_commitish": source, "assets": []}))
    elif case == "invalid-json":
        print("{invalid")
    elif case in ("unauthorized", "infrastructure"):
        print("gh: Forbidden (HTTP 403)" if case == "unauthorized" else "gh: Service Unavailable (HTTP 503)",
              file=sys.stderr); sys.exit(1)
    else:
        print(json.dumps({"id": 471489616, "draft": True, "prerelease": True, "tag_name": version,
                          "target_commitish": source, "assets": []}))
elif endpoint == "repos/" + os.environ["GITHUB_REPOSITORY"]:
    print("private")
elif endpoint.endswith("/releases"):
    print("471489616")
elif "/assets?name=" in endpoint:
    pass
else:
    print("gh: unexpected endpoint " + endpoint, file=sys.stderr); sys.exit(2)
""")
            gh.chmod(0o755)
            result = subprocess.run(
                ["bash", str(Path(__file__).with_name("github-release.sh")), "prepare", str(root)],
                capture_output=True, check=False,
                env={
                    **os.environ, **ENV, "PATH": f"{root}:{os.environ['PATH']}",
                    "REPOSITORY_VISIBILITY": "private", "FAKE_CASE": behavior, "FAKE_DIR": str(root),
                },
            )
            return result, trace.read_text()

    def test_created_draft_is_confirmed_and_uploaded(self):
        for case in ("visible", "visible-after-retry", "draft-404-once"):
            with self.subTest(case=case):
                result, trace = self.invoke(case)
                self.assertEqual(result.returncode, 0, (result.stderr.decode(), result.stdout.decode(), trace))
                self.assertIn("draft_id=471489616", result.stdout.decode())
                self.assertEqual(trace.count(" --method POST -f tag_name="), 1)
                self.assertIn("/assets?name=devlog-mcp.jar --method POST", trace)

    def test_unobservable_reservation_fails_after_bounded_reads_without_recreating(self):
        result, trace = self.invoke("never-visible")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("remained temporarily unobservable", result.stderr.decode())
        self.assertEqual(trace.count(" --method POST -f tag_name="), 1)
        self.assertNotIn("/assets?name=", trace)
        self.assertEqual(trace.count("/releases?per_page=100"), 4)  # preflight plus three reads

    def test_conflicts_and_invalid_reservation_identity_fail_closed(self):
        for case in (
            "conflict", "multiple", "id-mismatch", "version-mismatch", "source-mismatch",
            "published", "tag-conflict", "invalid-json",
        ):
            with self.subTest(case=case):
                result, trace = self.invoke(case)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(trace.count(" --method POST -f tag_name="), 1)
                self.assertNotIn("/assets?name=", trace)

    def test_authorization_and_infrastructure_errors_are_not_absence(self):
        for case in ("unauthorized", "infrastructure"):
            with self.subTest(case=case):
                result, trace = self.invoke(case)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("temporarily unobservable", result.stderr.decode())
                self.assertEqual(trace.count(" --method POST -f tag_name="), 1)
                self.assertNotIn("/assets?name=", trace)


class BuildIsolationTest(unittest.TestCase):
    def test_build_tools_treat_the_source_checkout_as_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            commands = {
                "git": """
test "$1" = -C && test "$2" = "$SOURCE_DIR"
case "$3" in
    rev-parse) printf "%s\\n" "$SOURCE_SHA" ;;
    archive) test "$4" = "$SOURCE_SHA" && tar -cf - --files-from /dev/null ;;
    *) exit 1 ;;
esac
""",
                "docker": """
test "$PWD" != "$SOURCE_DIR" || exit 1
if [[ "$2" == build ]]; then
    [[ "${@: -1}" != "$SOURCE_DIR"* ]] || exit 1
fi
for arg in "$@"; do
    case "$arg" in
        type=local,dest=*) touch "${arg#*=local,dest=}/devlog-mcp.jar" ;;
        *.build.json) printf '{"containerimage.digest":"sha256:%064d"}\\n' 0 > "$arg" ;;
    esac
done
""",
                "python3": """
test "$PWD" != "$SOURCE_DIR" && test "$1" = -I || exit 1
if [[ "$2" == "$RELEASE_TOOLING/ghcr.py" || "$2" == "$RELEASE_TOOLING/check_content.py" ]]; then
    exec "$REAL_PYTHON" "$@"
fi
test "$2" = -m && test "$3" = zipfile
printf 'BOOT-INF/classes/\\n'
""",
            }
            for name, body in commands.items():
                command = root / name
                command.write_text("#!/usr/bin/env bash\nset -e\n" + body + "\n")
                command.chmod(0o755)
            script = Path(__file__).with_name("build.sh").resolve()
            result = subprocess.run(
                ["bash", str(script), str(source), str(root / "output")], cwd=root,
                capture_output=True, check=False,
                env={
                    **os.environ, **ENV, "PATH": f"{root}:{os.environ['PATH']}", "SOURCE_DIR": str(source),
                    "RELEASE_TOOLING": str(script.parent), "REAL_PYTHON": sys.executable,
                },
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())


if __name__ == "__main__":
    unittest.main()
