import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import check_content
import ghcr
import release
import smoke


VERSION = "v0.4.0-test.29"
SOURCE = "1" * 40
ENV = {
    "GITHUB_REPOSITORY": ghcr.REPOSITORY, "RELEASE_VERSION": VERSION, "SOURCE_SHA": SOURCE,
    "GITHUB_WORKFLOW_SHA": "2" * 40, "GITHUB_RUN_ID": "42", "GITHUB_RUN_ATTEMPT": "1",
    "GITHUB_REF": "refs/heads/main", "REPOSITORY_VISIBILITY": "public", "CONFIRM_PUBLIC_ASSETS": "true",
}
TOOLS = Path(__file__).resolve().parent
SYNTHETIC_TOKEN = b"ghp_" + b"A" * 36
BUNDLE = release.bundle_asset(VERSION)
INFRASTRUCTURE = release.read_json(TOOLS.parent / "standalone" / "infrastructure.json")


def version(*tags):
    return {"metadata": {"container": {"tags": list(tags)}}}


def public_package(name):
    return {
        "owner": {"login": ghcr.OWNER}, "repository": {"full_name": ghcr.REPOSITORY},
        "name": name, "package_type": "container", "visibility": "public",
    }


class PublicDestinationTest(unittest.TestCase):
    def test_all_public_destinations_and_paginated_staging_tags(self):
        def metadata(path, token):
            self.assertEqual(token, "fixture")
            if "/versions?" in path:
                return [version()] * 100 if path.endswith("page=1") else [version("old-tag")]
            return public_package(path.rsplit("/", 1)[1])

        with patch.object(ghcr, "get_json", side_effect=metadata) as read:
            ghcr.check_destinations(ghcr.REPOSITORY, "fixture", "run-42-1")
        self.assertEqual(read.call_count, 9)

    def test_unknown_wrong_private_or_unlinked_destination_blocks(self):
        path = "/users/Hopeful117/packages/container/devlog-ai-release-core"
        approved = public_package("devlog-ai-release-core")
        for data in (
            None, {**approved, "name": "devlog-ai-core"},
            {**approved, "visibility": "private"}, {**approved, "repository": None},
            {**approved, "repository": {"full_name": "other/repo"}},
            {**approved, "owner": {"login": "other"}},
        ):
            with self.subTest(data=data), patch.object(ghcr, "get_json", return_value=data):
                with self.assertRaises(ghcr.RegistryError):
                    ghcr.check_package(path, "devlog-ai-release-core", "fixture")
        with self.assertRaises(ghcr.RegistryError):
            ghcr.image_name("other/repo", "core")

    def test_http_and_existing_tag_cannot_authorize_staging(self):
        for status in (401, 403, 404, 503):
            with self.subTest(status=status), patch.object(ghcr.http.client, "HTTPSConnection") as https:
                https.return_value.getresponse.return_value.status = status
                with self.assertRaisesRegex(ghcr.RegistryError, f"HTTP {status}"):
                    ghcr.get_json("/fixture", "fixture")
        for entries in ([version("run-42-1")], [{"metadata": {}}]):
            with self.subTest(entries=entries), patch.object(ghcr, "get_json", return_value=entries):
                with self.assertRaises(ghcr.RegistryError):
                    ghcr.check_unused_tag("/fixture", "run-42-1", "fixture")


def tar_member(archive, name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    archive.addfile(info, io.BytesIO(data))


def standalone_bundle(directory):
    resources = {
        name: f"synthetic resource: {name}\n".encode()
        for name in sorted(check_content.INSTALL_BUNDLE_FILES)
    }
    inventory = json.dumps({
        "schemaVersion": 1,
        "files": [
            {"path": name, "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in resources.items()
        ],
    }).encode()
    bundle = directory / BUNDLE
    with tarfile.open(bundle, "w:gz") as archive:
        for name, data in resources.items():
            tar_member(archive, name, data)
        tar_member(archive, "bundle-inventory.json", inventory)
    release.write_json(directory / "bundle.json", {
        "bundle": {
            "asset": BUNDLE,
            "sha256": release.file_sha256(bundle),
            "sourceSha": SOURCE,
            "platform": release.PLATFORM,
            "compatibilityScope": release.INSTALL_COMPATIBILITY,
            "inventorySha256": hashlib.sha256(inventory).hexdigest(),
        },
        "infrastructure": INFRASTRUCTURE,
    })


def candidate(directory, *, layer_secret=False, mcp_secret=False, invalid_layer=False):
    standalone_bundle(directory)
    manager = directory / f"devlog-deploy-{VERSION}.tar.gz"
    manager.write_bytes(b"synthetic manager package")
    release.write_json(directory / "deployment-manager.json", {
        "asset": manager.name, "sha256": release.file_sha256(manager),
    })
    jar = directory / release.JAR
    nested = io.BytesIO()
    with zipfile.ZipFile(nested, "w") as archive:
        archive.writestr("BOOT-INF/classes/app.properties",
                         "provider.api-key=fixture-not-a-real-credential" if mcp_secret else "provider.api-key=${API_KEY}")
    with zipfile.ZipFile(jar, "w") as archive:
        archive.writestr("BOOT-INF/lib/sample.jar", nested.getvalue())
    (directory / release.CHECKSUM).write_text(f"{release.file_sha256(jar)}  {release.JAR}\n")

    for component in ghcr.COMPONENTS:
        with tarfile.open(directory / f"{component}.tar", "w") as archive:
            def blob(data, media_type):
                digest = hashlib.sha256(data).hexdigest()
                tar_member(archive, f"blobs/sha256/{digest}", data)
                return {"digest": f"sha256:{digest}", "size": len(data), "mediaType": media_type}

            def layer(path, data):
                stream = io.BytesIO()
                with tarfile.open(fileobj=stream, mode="w") as files:
                    tar_member(files, path, data)
                payload = stream.getvalue()
                if not (invalid_layer and component == "frontend"):
                    payload = gzip.compress(payload)
                return blob(payload, "application/vnd.oci.image.layer.v1.tar+gzip")

            labels = {
                "org.opencontainers.image.source": f"https://github.com/{ghcr.REPOSITORY}",
                "org.opencontainers.image.revision": SOURCE, "org.opencontainers.image.version": VERSION,
            }
            config = blob(json.dumps({
                "os": "linux", "architecture": "amd64", "config": {"Labels": labels, "Env": ["LANG=C"]},
            }).encode(), "application/vnd.oci.image.config.v1+json")
            layers = [layer("payload.txt", SYNTHETIC_TOKEN if layer_secret and component == "frontend"
                            else component.encode()), layer(".wh.payload.txt", b"")]
            manifest = blob(json.dumps({"schemaVersion": 2, "config": config, "layers": layers}).encode(),
                            "application/vnd.oci.image.manifest.v1+json")
            tar_member(archive, "index.json", json.dumps({"manifests": [manifest]}).encode())
            (directory / f"{component}.digest").write_text(manifest["digest"] + "\n")


class ContentBoundaryTest(unittest.TestCase):
    def test_candidate_checks_all_layers_and_nested_jar_without_printing_values(self):
        for layer_secret, mcp_secret in ((False, False), (True, False), (False, True)):
            with self.subTest(layer_secret=layer_secret, mcp_secret=mcp_secret), tempfile.TemporaryDirectory() as work:
                candidate(Path(work), layer_secret=layer_secret, mcp_secret=mcp_secret)
                result = subprocess.run(
                    ["python3", str(TOOLS / "release.py"), "check-built", work],
                    env={**os.environ, **ENV}, capture_output=True,
                )
                self.assertEqual(result.returncode != 0, layer_secret or mcp_secret, result.stderr.decode())
                self.assertEqual((Path(work) / "inventory.json").exists(), not (layer_secret or mcp_secret))
                self.assertNotIn(SYNTHETIC_TOKEN, result.stderr)
                self.assertNotIn(b"fixture-not-a-real-credential", result.stderr)

    def test_candidate_gate_blocks_reservation_upload_and_push(self):
        for finding in ("layer", "digest", "layer-format", "authorization", "unknown-destination"):
            with self.subTest(finding=finding), tempfile.TemporaryDirectory() as work:
                directory = Path(work)
                candidate(directory, layer_secret=finding == "layer", invalid_layer=finding == "layer-format")
                if finding == "digest":
                    (directory / "frontend.digest").write_text("sha256:" + "f" * 64)
                # The real shell path must never reach an executable that can write remotely.
                for command in ("gh", "docker", "skopeo"):
                    executable = directory / command
                    executable.write_text('#!/bin/bash\nprintf hit >> "$WRITE_TRACE"\nexit 99\n')
                    executable.chmod(0o755)
                (directory / "sitecustomize.py").write_text("""
import http.client

class FixtureConnection:
    def __init__(self, host, timeout):
        assert host == "api.github.com"

    def request(self, method, path, headers):
        assert method == "GET"

    def getresponse(self):
        return type("Response", (), {"status": 404})()

    def close(self):
        pass

http.client.HTTPSConnection = FixtureConnection
""")
                result = subprocess.run(
                    ["bash", str(TOOLS / "stage.sh"), work], capture_output=True,
                    env={**os.environ, **ENV, "PATH": f"{directory}:{os.environ['PATH']}",
                         "PYTHONPATH": work, "GH_TOKEN": "fixture", "WRITE_TRACE": str(directory / "trace"),
                         "CONFIRM_PUBLIC_ASSETS": "false" if finding == "authorization" else "true"},
                )
                self.assertNotEqual(result.returncode, 0)
                if finding == "unknown-destination":
                    self.assertIn(b"HTTP 404", result.stderr)
                self.assertFalse((directory / "trace").exists(), result.stderr.decode())

    def test_public_certificate_is_not_a_private_key_and_installation_paths_are_blocked(self):
        check_content.scan_member(io.BytesIO(b"-----BEGIN CERTIFICATE-----\npublic-fixture"), "ca.pem")
        with self.assertRaises(check_content.ContentError):
            check_content.member_path("var/lib/devlog-ai/workspaces/fixture")
        check_content.member_path("app/fixture/.git", empty_git_marker=True)
        with self.assertRaises(check_content.ContentError):
            check_content.member_path("app/fixture/.git/config", empty_git_marker=True)

    def test_tracked_environment_file_is_blocked_before_build(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            for name in ("java", "ai-engine", "frontend"):
                (root / name).mkdir()
            (root / "java" / ".env.example").write_text("API_KEY=${API_KEY}\n")
            check_content.check_contexts(root)
            (root / "frontend" / ".env.local").write_text("API_KEY=synthetic-fixture\n")
            with self.assertRaises(check_content.ContentError):
                check_content.check_contexts(root)

    def test_oci_history_detects_literal_credential_after_another_env(self):
        identity = {"source": {"repository": ghcr.REPOSITORY, "sha": SOURCE}, "releaseVersion": VERSION}
        config = {
            "os": "linux", "architecture": "amd64", "config": {"Labels": {
                "org.opencontainers.image.source": f"https://github.com/{ghcr.REPOSITORY}",
                "org.opencontainers.image.revision": SOURCE, "org.opencontainers.image.version": VERSION,
            }},
            "history": [{"created_by": "ENV LANG=C API_KEY=fixture-not-a-real-credential"}],
        }
        with self.assertRaisesRegex(check_content.ContentError, "Literal credential"):
            check_content.inspect_config(config, identity)

    def test_conflicting_oci_metadata_blocks(self):
        with self.assertRaisesRegex(check_content.ContentError, "Duplicate OCI metadata field"):
            check_content.read_metadata(io.BytesIO(b'{"layers": [], "layers": []}'))

    def test_retired_release_version_is_rejected_at_preflight(self):
        result = subprocess.run(
            ["python3", str(TOOLS / "release.py"), "preflight", "."],
            env={**os.environ, **ENV, "RELEASE_VERSION": "v0.4.0-rc.1"}, capture_output=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"retired", result.stderr)


class CandidateStageTest(unittest.TestCase):
    def test_candidate_validation_precedes_upload_and_failure_cannot_emit_inventory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shutil.copyfile(TOOLS / "stage.sh", root / "stage.sh")
            directory = root / "built"
            directory.mkdir()
            (directory / "inventory.json").write_text('{"screened":true}')
            (root / "release.py").write_text('print("screened")')
            (root / "ghcr.py").write_text('print("checked")')
            (root / "registry.sh").write_text('printf "registry\\n" >> "$TRACE"\n')
            (root / "github-release.sh").write_text(
                'printf "%s\\n" "$1" >> "$TRACE"\n'
                'if [[ "$1" != upload ]]; then printf "draft_id=42\\n"; fi\n'
            )
            (root / "candidate_upgrade.py").write_text(
                'import os\n'
                'with open(os.environ["TRACE"], "a") as stream:\n'
                '    stream.write("validate\\n")\n'
                'assert "GH_TOKEN" not in os.environ and "GITHUB_TOKEN" not in os.environ\n'
                'raise SystemExit(int(os.environ["VALIDATION_STATUS"]))\n'
            )
            trace = root / "trace"
            environment = {
                **os.environ, "TRACE": str(trace), "REPOSITORY_VISIBILITY": "public",
                "CONFIRM_PUBLIC_ASSETS": "true", "GITHUB_RUN_ID": "42", "GITHUB_RUN_ATTEMPT": "1",
                "GH_TOKEN": "fixture", "GITHUB_TOKEN": "fixture",
                "COMPATIBILITY_SOURCE_VERSION": "v0.4.0-rc.3",
                "COMPATIBILITY_SOURCE_MANIFEST_SHA256": "1" * 64,
            }
            for status, steps in (
                ("0", ["reserve", "registry", "validate", "upload"]),
                ("1", ["reserve", "registry", "validate"]),
            ):
                with self.subTest(status=status):
                    trace.write_text("")
                    result = subprocess.run(
                        ["bash", str(root / "stage.sh"), str(directory)], capture_output=True,
                        env={**environment, "VALIDATION_STATUS": status},
                    )
                    self.assertEqual(result.returncode, int(status), result.stderr)
                    self.assertEqual(trace.read_text().splitlines(), steps)
                    self.assertEqual(b"inventory=" in result.stdout, status == "0")


class RemoteValidationTest(unittest.TestCase):
    def test_missing_or_unverifiable_attestation_blocks(self):
        with patch.dict(os.environ, ENV):
            identity = release.release_identity()
        for result in (b"[]", release.ReleaseError("Verification failed.")):
            with self.subTest(result=result), patch.object(
                release, "run", return_value=b"[]" if isinstance(result, bytes) else None,
                side_effect=None if isinstance(result, bytes) else result,
            ), self.assertRaises(release.ReleaseError):
                release.verify_attestation(identity, "fixture.jar", "a" * 64, Path("fixture.jar"))

    def test_failed_pull_or_health_probe_blocks_smoke(self):
        images = {"core": "fixture/core@sha256:" + "a" * 64, "ai-engine": "fixture/ai@sha256:" + "b" * 64,
                  "frontend": "fixture/frontend@sha256:" + "c" * 64}
        with patch.object(smoke, "docker", side_effect=release.ReleaseError("Pull failed.")) as docker:
            with self.assertRaisesRegex(release.ReleaseError, "Pull failed"):
                smoke.runtime(images, INFRASTRUCTURE, Path("fixture.jar"))
            docker.assert_called_once()
            self.assertEqual(docker.call_args.args[0][:3], ["pull", "--platform", "linux/amd64"])
        def healthy_dependencies(arguments, *, stage, env=None):
            if arguments[:2] == ["image", "inspect"]:
                return "linux/amd64 fixture"
            if arguments[0] == "run":
                self.assertEqual(arguments[-2:], [INFRASTRUCTURE["images"]["keycloak"]["image"], "--version"])
                return "Keycloak 26.0.8"
            if "psql" in arguments:
                return "PostgreSQL 17.12\n0.8.7"
            return ""

        with patch.object(smoke, "docker", side_effect=healthy_dependencies) as docker, patch.object(
            smoke, "expect_http", side_effect=release.ReleaseError("Health failed."),
        ):
            with self.assertRaisesRegex(release.ReleaseError, "Health failed"):
                smoke.runtime(images, INFRASTRUCTURE, Path("fixture.jar"))
            self.assertEqual(docker.call_args.args[0][-4:], ["down", "--volumes", "--timeout", "5"])

    def test_public_readback_requires_exact_tag_and_all_downloaded_bytes(self):
        for case in (
            "match", "wrong-tag", "wrong-bytes", "missing-download", "extra-pending-asset",
            "missing-bundle", "wrong-bundle-bytes", "bundle-download-failed",
        ):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as work:
                root = Path(work)
                manager = f"devlog-deploy-{VERSION}.tar.gz"
                compatibility = f"devlog-compatibility-{VERSION}.json"
                for name in (release.JAR, release.CHECKSUM, release.MANIFEST, BUNDLE,
                             manager, compatibility):
                    (root / name).write_bytes(name.encode())
                curl = root / "curl"
                curl.write_text("""#!/usr/bin/env python3
import json, os, sys

assert sys.argv[1] == "--disable"
assert not any(argument.startswith(("Authorization:", "--user")) for argument in sys.argv)
url = sys.argv[-1]
case = os.environ["PUBLIC_FIXTURE"]
version = os.environ["RELEASE_VERSION"]
bundle = f"devlog-install-{version}-linux-amd64.tar.gz"
manager = f"devlog-deploy-{version}.tar.gz"
compatibility = f"devlog-compatibility-{version}.json"
assets = ("devlog-mcp.jar", "devlog-mcp.jar.sha256", "release-manifest.json",
          bundle, manager, compatibility)
if "/releases/tags/" in url:
    listing = [{"name": name, "state": "uploaded"} for name in assets
               if case != "missing-bundle" or name != bundle]
    if case == "extra-pending-asset":
        listing.append({"name": "unknown", "state": "starter"})
    print(json.dumps({"id": 42, "tag_name": version, "draft": False, "prerelease": True,
                      "assets": listing}))
elif "/git/ref/tags/" in url:
    sha = "0" * 40 if case == "wrong-tag" else os.environ["SOURCE_SHA"]
    print(json.dumps({"object": {"type": "commit", "sha": sha}}))
else:
    asset = url.rsplit("/", 1)[1]
    assert asset in assets
    if asset == "release-manifest.json" and case in ("wrong-bytes", "missing-download"):
        if case == "missing-download":
            sys.exit(22)
        asset = "different-bytes"
    if asset == bundle and case in ("wrong-bundle-bytes", "bundle-download-failed"):
        if case == "bundle-download-failed":
            sys.exit(22)
        asset = "different-bundle-bytes"
    sys.stdout.write(asset)
""")
                curl.chmod(0o755)
                result = subprocess.run(
                    ["bash", str(TOOLS / "github-release.sh"), "verify-public", work, "42"],
                    env={**os.environ, **ENV, "PATH": f"{root}:{os.environ['PATH']}", "PUBLIC_FIXTURE": case},
                    capture_output=True,
                )
                self.assertEqual(result.returncode == 0, case == "match", result.stderr.decode())
