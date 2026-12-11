"""One release file inventory for acquisition and preflight.

Regression: the v0.4.0-rc.22 publication path fetched standalone, manager and compatibility files but
not devlog-mcp.jar and its checksum, which the deployment preflight requires. The inventory is now
derived once from the signed manifest, and both consumers use it.
"""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import deploy
import verify_manifest

REPOSITORY = Path(__file__).resolve().parents[2]
BOOTSTRAP = REPOSITORY / "tools" / "standalone" / "bootstrap.sh"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def v3_manifest(payloads: dict) -> dict:
    """A schema-v3 shaped manifest whose declared files carry the digests of the given payloads."""
    def artifact(name):
        return {"asset": name, "sha256": sha(payloads[name])}
    return {
        "manifestSchemaVersion": 3,
        "releaseVersion": "v0.4.0-rc.99",
        "artifacts": {
            "standalone": artifact("devlog-install-v0.4.0-rc.99-linux-amd64.tar.gz"),
            "deploymentManager": artifact("devlog-deploy-v0.4.0-rc.99.tar.gz"),
            "compatibilityReport": artifact("devlog-compatibility-v0.4.0-rc.99.json"),
            "mcp": {"asset": "devlog-mcp.jar", "sha256": sha(payloads["devlog-mcp.jar"])},
            "images": {},
        },
    }


class ReleaseInventoryTest(unittest.TestCase):
    def setUp(self):
        self.payloads = {
            "devlog-install-v0.4.0-rc.99-linux-amd64.tar.gz": b"standalone",
            "devlog-deploy-v0.4.0-rc.99.tar.gz": b"manager",
            "devlog-compatibility-v0.4.0-rc.99.json": b"{}",
            "devlog-mcp.jar": b"jar-bytes",
        }
        self.manifest = v3_manifest(self.payloads)

    def test_inventory_includes_the_mcp_jar_and_its_checksum(self):
        names = [name for name, _ in verify_manifest.required_file_digests(self.manifest)]
        self.assertIn("devlog-mcp.jar", names)
        self.assertIn("devlog-mcp.jar.sha256", names)

    def test_checksum_entry_carries_the_signed_jar_digest(self):
        digests = dict(verify_manifest.required_file_digests(self.manifest))
        self.assertEqual(digests["devlog-mcp.jar.sha256"], sha(self.payloads["devlog-mcp.jar"]))

    def test_preflight_refuses_missing_mcp_jar_before_the_release_tool_runs(self):
        # Regression: a target directory without the declared MCP jar must be refused in place,
        # without invoking the release verifier, which would otherwise fail late and opaquely.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "release-manifest.json"
            path.write_text(json.dumps(self.manifest))
            for name, payload in self.payloads.items():
                if name == "devlog-mcp.jar":
                    continue
                (Path(directory) / name).write_bytes(payload)
            with patch.object(deploy.subprocess, "run", side_effect=AssertionError("release tool ran")):
                with self.assertRaisesRegex(deploy.DeploymentBlocked, "devlog-mcp.jar"):
                    deploy.verify_manifest_with_release_tool(path, artifacts=True)

    def test_every_inventory_file_is_present_for_a_complete_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "release-manifest.json"
            path.write_text(json.dumps(self.manifest))
            for name, _digest in verify_manifest.required_file_digests(self.manifest):
                if name.endswith(".sha256"):
                    (Path(directory) / name).write_text(f"{sha(self.payloads['devlog-mcp.jar'])}  devlog-mcp.jar\n")
                else:
                    (Path(directory) / name).write_bytes(self.payloads[name])
            completed = subprocess.CompletedProcess([], 0)
            with patch.object(deploy.subprocess, "run", return_value=completed) as run:
                deploy.verify_manifest_with_release_tool(path, artifacts=True)
            run.assert_called_once()

    def test_bootstrap_takes_its_file_list_from_the_signed_manifest(self):
        text = BOOTSTRAP.read_text(encoding="utf-8")
        self.assertIn("--required-files", text)
        # No second, hand-written list of release assets may exist beside the manifest-derived one.
        self.assertIsNone(re.search(r'for subject in "\$manager"', text))
        self.assertNotIn('"$base/$subject"', text)

    def test_attestation_lookup_is_anonymous_unless_a_token_is_set(self):
        text = BOOTSTRAP.read_text(encoding="utf-8")
        self.assertIn('if [[ -n "${GH_TOKEN-}" || -n "${GITHUB_TOKEN-}" ]]; then', text)
        self.assertIn("https://api.github.com/repos/Hopeful117/devlog-ai/attestations/sha256:", text)

    def test_anonymous_lookup_uses_curl_without_credentials_and_reports_rate_limit(self):
        # Anonymous acquisition must not require gh credentials; a rate-limited lookup must say when it resets.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bindir = root / "bin"
            bindir.mkdir()
            (bindir / "gh").write_text("#!/bin/sh\necho gh-used >&2\nexit 99\n")
            (bindir / "curl").write_text(
                "#!/usr/bin/env python3\n"
                "import sys\n"
                "headers = sys.argv[sys.argv.index('--dump-header') + 1]\n"
                "open(headers, 'w').write('HTTP/2 403\\nx-ratelimit-remaining: 0\\nx-ratelimit-reset: 1797008948\\n')\n"
                "sys.exit(22)\n")
            for name in ("gh", "curl"):
                (bindir / name).chmod(0o755)
            work = root / "work"
            work.mkdir()
            script = f"source {BOOTSTRAP}; WORK_DIR={work}; attestation_document {'a' * 64} devlog-mcp.jar"
            env = {key: value for key, value in __import__("os").environ.items()
                   if key not in ("GH_TOKEN", "GITHUB_TOKEN")}
            env["PATH"] = f"{bindir}:{env['PATH']}"
            result = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("gh-used", result.stderr)
            self.assertIn("rate limit reached", result.stderr)
            self.assertIn("1797008948", result.stderr)
            self.assertIn("GH_TOKEN", result.stderr)

    def test_production_verification_has_no_fixture_substitution(self):
        # Fixture behaviour exists only in the candidate harness (tools/release), never in shipped code.
        shipped = ["deploy.py", "operations.py", "maintenance.py", "verify_manifest.py", "recovery.py"]
        for name in shipped:
            text = (REPOSITORY / "tools" / "standalone" / name).read_text(encoding="utf-8").lower()
            for word in ("fixture", "trial"):
                self.assertNotIn(word, text, f"{name} contains {word!r}")
        release_text = (REPOSITORY / "tools" / "release" / "release.py").read_text(encoding="utf-8").lower()
        self.assertNotIn("fixture", release_text)
        self.assertNotIn("trial", release_text)

if __name__ == "__main__":
    unittest.main()
