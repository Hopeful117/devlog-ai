import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch


BOOTSTRAP = Path(__file__).with_name("bootstrap.sh")
REPOSITORY = Path(__file__).parents[2]
RELEASE_TOOLS = REPOSITORY / "tools" / "release"
STANDALONE_TOOLS = REPOSITORY / "tools" / "standalone"
sys.path.insert(0, str(RELEASE_TOOLS))
sys.path.insert(0, str(STANDALONE_TOOLS))
import release
import verify_manifest


class BootstrapPreparationTest(unittest.TestCase):
    def run_preparation(self, root, inventory=""):
        script = r'''
source "$1"
docker() {
  case "$1 $2" in
    "network ls") printf '%s\n' "$INVENTORY_NETWORKS" ;;
    "volume ls") printf '%s\n' "$INVENTORY_VOLUMES" ;;
    "network create") printf '%s\n' "network-id-test" ;;
    "volume create") printf '%s\n' "${@: -1}" ;;
    *) return 90 ;;
  esac
}
prepare_empty_storage "$2" devlog-0123456789abcdef "$(printf 'a%.0s' {1..64})"
'''
        return subprocess.run(
            ["bash", "-c", script, "test", str(BOOTSTRAP), str(root)],
            text=True,
            capture_output=True,
            check=False,
            env={
                "PATH": "/usr/bin:/bin",
                "INVENTORY_NETWORKS": inventory,
                "INVENTORY_VOLUMES": "",
            },
        )

    def test_preparation_records_only_new_empty_resources_without_starting_services(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = self.run_preparation(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            record = json.loads((root / ".target-preparation.json").read_text())
            self.assertEqual(record["installationId"], "devlog-0123456789abcdef")
            self.assertEqual(record["manifestSha256"], "a" * 64)
            self.assertEqual(record["network"]["id"], "network-id-test")
            self.assertEqual(set(record["volumes"]), {
                "postgres-data", "keycloak-data", "ai-data", "core-workspaces",
            })
            self.assertFalse(record["applicationServicesStarted"])
            self.assertFalse(record["flywayExecuted"])
            self.assertEqual(
                (root / ".target-preparation.json").stat().st_mode & 0o777,
                0o600,
            )

    def test_preparation_refuses_existing_target_resources_before_creation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = self.run_preparation(
                root, inventory="devlog-0123456789abcdef_default",
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("already exists", result.stderr)
            self.assertFalse((root / ".target-preparation.json").exists())

    def test_install_cli_prepare_only_with_verified_fixture_and_mocked_services(self):
        # Exercise the real manifest/bundle checks; replace remote attestation
        # retrieval/verification and Docker with bounded deterministic doubles.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "built-release"
            source_sha = "1" * 40
            version = "v0.4.0-rc.3"
            output.mkdir()
            bundle = output / release.bundle_asset(version)
            bundle_files = sorted(verify_manifest.V2_BUNDLE_FILES)
            inventory_raw = (
                json.dumps({
                    "schemaVersion": 1,
                    "files": [
                        {
                            "path": name,
                            "sha256": hashlib.sha256(
                                (REPOSITORY / "tools" / "standalone" / name).read_bytes(),
                            ).hexdigest(),
                        }
                        for name in bundle_files
                    ],
                }, indent=2, sort_keys=True) + "\n"
            ).encode()
            with tarfile.open(bundle, "w:gz") as archive:
                for name in bundle_files:
                    archive.add(
                        REPOSITORY / "tools" / "standalone" / name,
                        arcname=name,
                    )
                inventory_info = tarfile.TarInfo("bundle-inventory.json")
                inventory_info.size = len(inventory_raw)
                archive.addfile(inventory_info, io.BytesIO(inventory_raw))
            bundle_identity = {
                "asset": bundle.name,
                "sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
                "sourceSha": source_sha,
                "platform": "linux/amd64",
                "compatibilityScope": release.INSTALL_COMPATIBILITY,
                "inventorySha256": hashlib.sha256(inventory_raw).hexdigest(),
            }
            identity_env = {
                "GITHUB_REPOSITORY": "Hopeful117/devlog-ai",
                "RELEASE_VERSION": version,
                "SOURCE_SHA": source_sha,
                "GITHUB_WORKFLOW_SHA": "2" * 40,
                "GITHUB_RUN_ID": "42",
                "GITHUB_RUN_ATTEMPT": "1",
            }
            with patch.dict(os.environ, identity_env):
                identity = release.release_identity()
            images = {
                component: f"{release.image_name('Hopeful117/devlog-ai', component)}"
                f"@sha256:{str(index) * 64}"
                for index, component in enumerate(("core", "ai-engine", "frontend"), 1)
            }
            inventory = {
                "images": images,
                "mcp": {"asset": release.JAR, "sha256": "a" * 64},
                "standalone": bundle_identity,
                "infrastructure": json.loads(
                    (REPOSITORY / "tools" / "standalone" / "infrastructure.json")
                    .read_text(encoding="utf-8"),
                ),
            }
            manifest = release.manifest_v2_for(identity, inventory)
            manifest_path = output / "release-manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            shims = root / "shims"
            shims.mkdir()
            docker_log = root / "docker.log"
            (shims / "docker").write_text(
                """#!/bin/bash
printf '%s\\n' "$*" >> "$DOCKER_LOG"
case "$1 $2" in
  "compose version") exit 0 ;;
  "network ls"|"volume ls") exit 0 ;;
  "network create") printf '%s\\n' "network-id-from-cli" ;;
  "volume create") printf '%s\\n' "volume-id-from-cli" ;;
  *) exit 91 ;;
esac
""",
                encoding="utf-8",
            )
            (shims / "gh").write_text(
                """#!/usr/bin/env python3
import hashlib,json,os,sys
if "--help" in sys.argv:
    print("--bundle string")
    raise SystemExit(0)
target=sys.argv[3]
manifest=json.load(open(os.environ["MOCK_MANIFEST"],encoding="utf-8"))
predicate={key:manifest[key] for key in ("releaseVersion","source","workflow")}
statement={
  "predicateType":"https://github.com/Hopeful117/devlog-ai/attestations/release-build/v1",
  "predicate":predicate,
  "subject":[{"name":os.path.basename(target),"digest":{
    "sha256":hashlib.sha256(open(target,"rb").read()).hexdigest()}}],
}
print(json.dumps([{"verificationResult":{"statement":statement}}]))
""",
                encoding="utf-8",
            )
            (shims / "curl").write_text(
                """#!/usr/bin/env python3
import json,sys
output=sys.argv[sys.argv.index("-o")+1]
with open(output,"w",encoding="utf-8") as stream:
    json.dump({"attestations":[{"bundle":"offline-test-bundle"}]},stream)
""",
                encoding="utf-8",
            )
            (shims / "jq").write_text(
                "#!/bin/sh\nprintf '%s\\n' '{\"bundle\":\"offline-test-bundle\"}'\n",
                encoding="utf-8",
            )
            for shim in shims.iterdir():
                shim.chmod(0o700)

            install_root = root / "installation"
            result = subprocess.run(
                [
                    "bash", str(BOOTSTRAP), "install", str(manifest_path), str(bundle),
                    str(install_root), "--prepare-only",
                ],
                input="18083\nSynthetic Operator\n",
                text=True,
                capture_output=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": f"{shims}:/usr/bin:/bin",
                    "DOCKER_LOG": str(docker_log),
                    "MOCK_MANIFEST": str(manifest_path),
                },
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            preparation = json.loads(
                (install_root / ".target-preparation.json").read_text(),
            )
            self.assertEqual(preparation["state"], "EMPTY_STORAGE_PREPARED")
            self.assertEqual(preparation["installationId"],
                             (install_root / ".project").read_text().strip())
            self.assertEqual(preparation["manifestSha256"],
                             hashlib.sha256(manifest_path.read_bytes()).hexdigest())
            self.assertEqual(preparation["network"]["id"], "network-id-from-cli")
            self.assertEqual(
                {entry["state"] for entry in preparation["volumes"].values()},
                {"EMPTY_CREATED"},
            )
            self.assertFalse(preparation["applicationServicesStarted"])
            self.assertFalse(preparation["flywayExecuted"])
            self.assertNotIn("compose up", docker_log.read_text())
            self.assertNotIn("compose run", docker_log.read_text())


if __name__ == "__main__":
    unittest.main()
