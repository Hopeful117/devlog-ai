import copy
import json
import os
import socket
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import release
import development_candidate as development
import check_content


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
            for path in (release.CONFIGURATION, f"{release.MIGRATIONS}/fixture.sql",
                         "tools/standalone/infrastructure.json"):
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

    def test_v2_bundle_manifest_is_strict_and_preserves_four_v1_subjects(self):
        inventory = {
            **self.inventory,
            "standalone": {
                "asset": release.bundle_asset(VERSION),
                "sha256": "b" * 64,
                "sourceSha": SOURCE,
                "platform": "linux/amd64",
                "compatibilityScope": release.INSTALL_COMPATIBILITY,
                "inventorySha256": "c" * 64,
            },
            "infrastructure": {
                "platform": "linux/amd64",
                "images": {
                    "postgres": {
                        "image": "pgvector/pgvector:pg17@sha256:" + "d" * 64,
                        "indexDigest": "sha256:" + "4" * 64,
                        "version": "PostgreSQL 17.12; pgvector 0.8.7",
                        "platform": "linux/amd64",
                    },
                    "keycloak": {
                        "image": "quay.io/keycloak/keycloak:26.0@sha256:" + "e" * 64,
                        "indexDigest": "sha256:" + "5" * 64,
                        "version": "Keycloak 26.0.8",
                        "platform": "linux/amd64",
                    },
                },
            },
        }
        manifest = release.manifest_v2_for(self.identity, inventory)
        release.validate_manifest(manifest, self.identity)
        self.assertEqual(manifest["manifestSchemaVersion"], 2)
        self.assertEqual(len(manifest["artifacts"]["images"]), 3)
        self.assertEqual(
            set(manifest["provenance"]["attestations"]),
            {*[value.split("@", 1)[0] for value in self.images.values()],
             release.JAR, release.bundle_asset(VERSION)},
        )

        invalid_manifests = []
        extra_top_level = copy.deepcopy(manifest)
        extra_top_level["installable"] = True
        invalid_manifests.append(extra_top_level)
        wrong_bundle_source = copy.deepcopy(manifest)
        wrong_bundle_source["artifacts"]["standalone"]["sourceSha"] = WORKFLOW_SHA
        invalid_manifests.append(wrong_bundle_source)
        wrong_platform = copy.deepcopy(manifest)
        wrong_platform["artifacts"]["standalone"]["platform"] = "linux/arm64"
        invalid_manifests.append(wrong_platform)
        wrong_bundle_reference = copy.deepcopy(manifest)
        wrong_bundle_reference["provenance"]["attestations"][release.bundle_asset(VERSION)] = (
            "https://example.test/untrusted"
        )
        invalid_manifests.append(wrong_bundle_reference)
        wrong_infrastructure = copy.deepcopy(manifest)
        wrong_infrastructure["infrastructure"]["images"]["keycloak"]["image"] = (
            "quay.io/keycloak/keycloak:26.0@sha256:" + "d" * 64
        )
        invalid_manifests.append(wrong_infrastructure)
        unknown_infrastructure_shape = copy.deepcopy(manifest)
        unknown_infrastructure_shape["infrastructure"]["images"]["postgres"]["mutableTag"] = (
            "pgvector/pgvector:pg17"
        )
        invalid_manifests.append(unknown_infrastructure_shape)
        for invalid in invalid_manifests:
            with self.subTest(invalid=invalid), self.assertRaises(release.ReleaseError):
                release.validate_manifest(invalid, self.identity)

    def test_official_rc2_v1_manifest_fixture_remains_historically_valid(self):
        fixture = Path(__file__).parent / "fixtures" / "rc2-release-manifest.v1.json"
        manifest = release.read_json(fixture)
        identity = {
            key: manifest[key] for key in ("releaseVersion", "source", "workflow")
        }
        self.assertEqual(manifest["releaseVersion"], "v0.4.0-rc.2")
        self.assertEqual(manifest["manifestSchemaVersion"], 1)
        release.validate_manifest(manifest, identity)

    def test_v3_compatibility_contract_is_bounded_exact_and_report_bound(self):
        pair = {
            "source": {
                "manifestSha256": "1" * 64,
                "releaseVersion": "v0.4.0-rc.2",
                "sourceSha": "3" * 40,
                "artifacts": {
                    "core": "4" * 64, "ai-engine": "5" * 64,
                    "frontend": "6" * 64, "mcpSha256": "7" * 64,
                    "standaloneSha256": "8" * 64,
                    "postgresImageSha256": "9" * 64,
                    "keycloakImageSha256": "a" * 64,
                },
            },
            "configuration": {"sourceSha256": "9" * 64, "targetSha256": "9" * 64},
            "secretContractSha256": "b" * 64,
            "migration": {"sourceFingerprint": "c" * 64, "targetFingerprint": "d" * 64},
            "evidence": {
                "asset": f"devlog-compatibility-{VERSION}.json", "sha256": "e" * 64,
            },
        }
        contract = {"schemaVersion": 1, "pairs": [pair]}
        inventory = {
            **self.inventory,
            "standalone": {
                "asset": release.bundle_asset(VERSION), "sha256": "f" * 64,
                "sourceSha": SOURCE, "platform": "linux/amd64",
                "compatibilityScope": release.INSTALL_COMPATIBILITY,
                "inventorySha256": "0" * 64,
            },
            "infrastructure": {
                "platform": "linux/amd64",
                "images": {
                    "postgres": {
                        "image": "pgvector/pgvector:pg17@sha256:" + "d" * 64,
                        "indexDigest": "sha256:" + "4" * 64,
                        "version": "PostgreSQL 17.12; pgvector 0.8.7", "platform": "linux/amd64",
                    },
                    "keycloak": {
                        "image": "quay.io/keycloak/keycloak:26.0@sha256:" + "e" * 64,
                        "indexDigest": "sha256:" + "5" * 64,
                        "version": "Keycloak 26.0.8", "platform": "linux/amd64",
                    },
                },
            },
            "deploymentManager": {
                "asset": f"devlog-deploy-{VERSION}.tar.gz", "sha256": "5" * 64,
            },
            "compatibilityReport": dict(pair["evidence"]),
        }
        report = {
            "schemaVersion": 1,
            "targetReleaseVersion": VERSION,
            "targetSourceSha": SOURCE,
            "targetArtifacts": {
                "core": "1" * 64, "ai-engine": "2" * 64, "frontend": "3" * 64,
                "mcpSha256": "a" * 64, "standaloneSha256": "f" * 64,
                "deploymentManagerSha256": "5" * 64,
                "postgresImageSha256": "d" * 64, "keycloakImageSha256": "e" * 64,
            },
            "pairs": [{
                "sourceManifestSha256": pair["source"]["manifestSha256"],
                "sourceReleaseVersion": pair["source"]["releaseVersion"],
                "sourceSha": pair["source"]["sourceSha"],
                "sourceArtifacts": pair["source"]["artifacts"],
                "configuration": pair["configuration"],
                "secretContractSha256": pair["secretContractSha256"],
                "migration": pair["migration"],
                "result": "PASS",
                "checks": list(release.CANDIDATE_CHECKS),
            }],
        }
        release.validate_v3_inventory(inventory, self.identity)
        release.validate_compatibility_contract(contract, inventory)
        release.validate_compatibility_report(report, contract, inventory, self.identity)
        manifest = release.manifest_v3_for(self.identity, inventory, contract)
        release.validate_manifest(manifest, self.identity)
        self.assertEqual(manifest["manifestSchemaVersion"], 3)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "compatibilityReport.artifact").write_bytes(development.canonical_bytes(report))
            raw = development.canonical_bytes(manifest)
            (root / "releaseManifest.artifact").write_bytes(raw)
            envelope = {
                "source": {"revision": SOURCE},
                "compatibility": {"predecessorManifestSha256": "sha256:" + pair["source"]["manifestSha256"]},
                "artifacts": {
                    **{name: {"digest": ref.split("@")[1]} for name, ref in self.images.items()},
                    **{name: {"digest": "sha256:" + inventory[name]["sha256"]}
                       for name in ("mcp", "standalone", "deploymentManager", "compatibilityReport")},
                    "releaseManifest": {"digest": development.manifest_identity(raw)},
                },
            }
            development._validate_embedded_release(root, envelope)
            envelope["compatibility"]["predecessorManifestSha256"] = "sha256:" + "0" * 64
            with self.assertRaises(development.CandidateError):
                development._validate_embedded_release(root, envelope)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "release-manifest.json"
            path.write_text(json.dumps(manifest))
            verifier = Path(__file__).parents[1] / "standalone" / "verify_manifest.py"
            result = subprocess.run(
                [sys.executable, "-I", str(verifier), str(path)],
                capture_output=True, text=True,
            )
            if result.returncode:
                spec = __import__("importlib.util", fromlist=["spec_from_file_location"])
                module_spec = spec.spec_from_file_location("standalone_manifest_validator", verifier)
                module = spec.module_from_spec(module_spec)
                module_spec.loader.exec_module(module)
                module.validate(path)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), inventory["standalone"]["asset"])
            directory = path.parent
            for key in ("standalone", "deploymentManager"):
                artifact = directory / inventory[key]["asset"]
                artifact.write_text(key)
                inventory[key]["sha256"] = release.file_sha256(artifact)
            report["targetArtifacts"]["standaloneSha256"] = inventory["standalone"]["sha256"]
            report["targetArtifacts"]["deploymentManagerSha256"] = inventory["deploymentManager"]["sha256"]
            report_path = directory / inventory["compatibilityReport"]["asset"]
            release.write_json(report_path, report)
            # The runner starts with no supported pair and only finalizes
            # evidence after the disposable validation returns all observations.
            import candidate_upgrade

            release.write_json(report_path, release.compatibility_report(self.identity, inventory, []))
            inventory["compatibilityReport"]["sha256"] = release.file_sha256(report_path)
            release.write_json(directory / "inventory.json", inventory)
            baseline = report_path.read_bytes()
            self.assertEqual(release.compatibility_from_report(directory, inventory, self.identity)["pairs"], [])
            with patch.object(candidate_upgrade, "validate_candidate",
                              side_effect=release.ReleaseError("unhealthy candidate")):
                with self.assertRaisesRegex(release.ReleaseError, "unhealthy candidate"):
                    candidate_upgrade.record_candidate(directory, self.identity, "v0.4.0-rc.2", "1" * 64)
            self.assertEqual(report_path.read_bytes(), baseline)
            observations = {"v108Migration": "SUCCEEDED", "ownershipAssignmentCommand": "AVAILABLE",
                            "terminalOperationJournal": "SUCCEEDED", "restartPolicy": "RESTORED"}
            incomplete = {**report["pairs"][0], "checks": [], "observations": observations}
            with patch.object(candidate_upgrade, "validate_candidate", return_value=incomplete):
                with self.assertRaises(release.ReleaseError):
                    candidate_upgrade.record_candidate(directory, self.identity, "v0.4.0-rc.2", "1" * 64)
            self.assertEqual(report_path.read_bytes(), baseline)
            valid = {**report["pairs"][0], "observations": observations}
            with patch.object(candidate_upgrade, "validate_candidate", return_value=valid):
                candidate_upgrade.record_candidate(directory, self.identity, "v0.4.0-rc.2", "1" * 64)
            inventory = release.read_json(directory / "inventory.json")
            inventory["compatibilityReport"]["sha256"] = release.file_sha256(report_path)
            pair["evidence"] = dict(inventory["compatibilityReport"])
            path.unlink()
            derived = release.compatibility_from_report(directory, inventory, self.identity)
            self.assertEqual(derived, contract)
            release.write_attestation_inputs(directory, inventory, self.identity)
            self.assertFalse(path.exists())
            final = release.manifest_v3_for(self.identity, inventory, derived)
            self.assertEqual(final["upgradeCompatibility"], contract)
            self.assertNotIn(release.MANIFEST, release.subjects(inventory))
            self.assertNotIn(release.MANIFEST, report["targetArtifacts"])
            for bad in ({"result": "FAIL"}, {"checks": []}, {"migration": {}}):
                rejected = copy.deepcopy(report)
                rejected["pairs"][0].update(bad)
                release.write_json(report_path, rejected)
                with self.assertRaisesRegex(release.ReleaseError, "SHA-256"):
                    release.compatibility_from_report(directory, inventory, self.identity)
                changed = {**inventory, "compatibilityReport": {
                    **inventory["compatibilityReport"], "sha256": release.file_sha256(report_path),
                }}
                with self.assertRaises(release.ReleaseError):
                    release.compatibility_from_report(directory, changed, self.identity)
            release.write_json(report_path, report)
            with patch.object(release, "check_jar"), patch.object(release, "observe_attestations", return_value="present"), \
                    patch.object(release, "verify_attestation") as attest:
                release.verify_artifacts(inventory, directory, self.identity, compatibility=contract)
                for key in ("standalone", "deploymentManager", "compatibilityReport"):
                    asset = inventory[key]
                    attest.assert_any_call(self.identity, asset["asset"], asset["sha256"],
                                           directory / asset["asset"])
                (directory / inventory["deploymentManager"]["asset"]).write_text("tampered manager")
                with self.assertRaisesRegex(release.ReleaseError, "deploymentManager asset failed SHA-256"):
                    release.verify_artifacts(inventory, directory, self.identity, compatibility=contract)

        invalid_contracts = []
        duplicate = copy.deepcopy(contract)
        duplicate["pairs"].append(copy.deepcopy(pair))
        invalid_contracts.append(duplicate)
        too_many = copy.deepcopy(contract)
        too_many["pairs"] = [dict(pair, source={**pair["source"], "manifestSha256": f"{i:064x}"})
                             for i in range(release.MAX_COMPATIBILITY_PAIRS + 1)]
        invalid_contracts.append(too_many)
        unsupported = copy.deepcopy(contract)
        unsupported["pairs"][0]["unexpected"] = True
        invalid_contracts.append(unsupported)
        mismatched_report = copy.deepcopy(report)
        mismatched_report["targetArtifacts"]["core"] = "9" * 64
        for invalid in invalid_contracts:
            with self.subTest(invalid=invalid), self.assertRaises(release.ReleaseError):
                release.validate_compatibility_contract(invalid, inventory)
        with self.assertRaises(release.ReleaseError):
            release.validate_compatibility_report(mismatched_report, contract, inventory, self.identity)

    def test_external_install_manifest_validator_enforces_v2_and_exact_shape(self):
        inventory = {
            **self.inventory,
            "standalone": {
                "asset": release.bundle_asset(VERSION),
                "sha256": "0" * 64,
                "sourceSha": SOURCE,
                "platform": "linux/amd64",
                "compatibilityScope": release.INSTALL_COMPATIBILITY,
                "inventorySha256": "0" * 64,
            },
            "infrastructure": {
                "platform": "linux/amd64",
                "images": {
                    "postgres": {
                        "image": "pgvector/pgvector:pg17@sha256:" + "d" * 64,
                        "indexDigest": "sha256:" + "4" * 64,
                        "version": "PostgreSQL 17.12; pgvector 0.8.7",
                        "platform": "linux/amd64",
                    },
                    "keycloak": {
                        "image": "quay.io/keycloak/keycloak:26.0@sha256:" + "e" * 64,
                        "indexDigest": "sha256:" + "5" * 64,
                        "version": "Keycloak 26.0.8",
                        "platform": "linux/amd64",
                    },
                },
            },
        }
        validator = Path(__file__).parents[1] / "standalone" / "verify_manifest.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "files"
            source.mkdir()
            for name in check_content.INSTALL_BUNDLE_FILES:
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("reviewed resource\n")
            files = [
                {"path": name, "sha256": release.file_sha256(source / name)}
                for name in sorted(check_content.INSTALL_BUNDLE_FILES - {"maintenance.py"})
            ]
            (source / "maintenance.py").unlink()
            inventory_raw = (json.dumps(
                {"schemaVersion": 1, "files": files}, indent=2, sort_keys=True,
            ) + "\n").encode()
            (source / "bundle-inventory.json").write_bytes(inventory_raw)

            def create_bundle(destination, extra=False):
                with __import__("tarfile").open(destination, "w:gz") as archive:
                    for path in sorted(source.rglob("*")):
                        if path.is_file():
                            archive.add(path, arcname=path.relative_to(source).as_posix())
                    if extra:
                        data = b"unexpected\n"
                        info = __import__("tarfile").TarInfo("unexpected.txt")
                        info.size = len(data)
                        import io
                        archive.addfile(info, io.BytesIO(data))

            bundle = root / inventory["standalone"]["asset"]
            create_bundle(bundle)
            inventory["standalone"]["sha256"] = release.file_sha256(bundle)
            inventory["standalone"]["inventorySha256"] = __import__("hashlib").sha256(
                inventory_raw
            ).hexdigest()
            manifest = release.manifest_v2_for(self.identity, inventory)
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(manifest))
            command = [sys.executable, "-I", str(validator), str(manifest_path)]
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
            bundle_command = [*command, "--bundle", str(bundle), "--extract", str(root / "extract")]
            result = subprocess.run(bundle_command, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertTrue((root / "extract" / "bootstrap.sh").is_file())
            create_bundle(bundle, extra=True)
            inventory["standalone"]["sha256"] = release.file_sha256(bundle)
            tampered_manifest = release.manifest_v2_for(self.identity, inventory)
            manifest_path.write_text(json.dumps(tampered_manifest))
            invalid_bundle_command = [*command, "--bundle", str(bundle)]
            self.assertNotEqual(
                subprocess.run(invalid_bundle_command, capture_output=True).returncode, 0,
            )
            manifest["unexpected"] = True
            manifest_path.write_text(json.dumps(manifest))
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            manifest_path.write_text(json.dumps(release.manifest_for(self.identity, self.inventory)))
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)

    def test_install_bundle_inventory_is_closed_and_digest_bound(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "files"
            source.mkdir()
            for name in check_content.INSTALL_BUNDLE_FILES:
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("reviewed resource\n")
            files = [
                {"path": name, "sha256": release.file_sha256(source / name)}
                for name in sorted(check_content.INSTALL_BUNDLE_FILES)
            ]
            inventory_raw = (json.dumps(
                {"schemaVersion": 1, "files": files}, indent=2, sort_keys=True,
            ) + "\n").encode()
            (source / "bundle-inventory.json").write_bytes(inventory_raw)

            def archive(name):
                target = root / name
                with __import__("tarfile").open(target, "w:gz") as tar:
                    for path in sorted(source.rglob("*")):
                        if not path.is_file():
                            continue
                        tar.add(path, arcname=path.relative_to(source).as_posix())
                return target

            bundle = archive("bundle.tar.gz")
            identity = {
                "sha256": release.file_sha256(bundle),
                "inventorySha256": __import__("hashlib").sha256(inventory_raw).hexdigest(),
            }
            check_content.scan_install_bundle(bundle, identity)

            (source / "unreviewed.txt").write_text("unexpected content\n")
            tampered = archive("tampered.tar.gz")
            tampered_identity = {
                "sha256": release.file_sha256(tampered),
                "inventorySha256": identity["inventorySha256"],
            }
            with self.assertRaises(check_content.ContentError):
                check_content.scan_install_bundle(tampered, tampered_identity)

    def test_real_install_bundle_builder_emits_canonical_inventory_and_passes_screening(self):
        tooling = Path(__file__).parent
        resources = Path(__file__).parents[1] / "standalone"
        validator = Path(__file__).parents[1] / "standalone" / "verify_manifest.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "built"
            subprocess.run(
                [
                    sys.executable, "-I", str(tooling / "build_install_bundle.py"),
                    str(resources), str(output), VERSION, SOURCE, "1700000000",
                ],
                check=True, capture_output=True,
            )
            metadata = release.read_json(output / "bundle.json")
            bundle_identity = metadata["bundle"]
            bundle = output / bundle_identity["asset"]
            bundle_digest_before_validation = release.file_sha256(bundle)
            with __import__("tarfile").open(bundle, "r:gz") as archive:
                members = {member.name: member for member in archive.getmembers()}
                inventory_raw = archive.extractfile("bundle-inventory.json").read()
            self.assertEqual(
                set(members),
                set(check_content.INSTALL_BUNDLE_FILES) | {"bundle-inventory.json"},
            )
            executable = {
                "backup.sh", "bootstrap.sh", "compose.sh", "diagnose.sh",
                "postgres-init.sh", "recover.sh",
            }
            current_umask = os.umask(0)
            os.umask(current_umask)
            for name, member in members.items():
                self.assertTrue(member.isfile(), name)
                expected_mode = (
                    0o755 if name in executable else
                    0o666 & ~current_umask if name == "bundle-inventory.json" else
                    0o644
                )
                self.assertEqual(member.mode & 0o777, expected_mode, name)
                self.assertEqual((member.uid, member.gid, member.uname, member.gname), (0, 0, "", ""))
                self.assertEqual(member.mtime, 1700000000)
            with bundle.open("rb") as stream:
                gzip_header = stream.read(10)
            self.assertEqual(gzip_header[4:8], b"\0\0\0\0")
            generated_inventory = json.loads(inventory_raw)
            expected_paths = [
                "README.md", "backup.sh", "bootstrap.sh", "compose.sh", "compose.yaml",
                "config.example", "diagnose.sh", "infrastructure.json",
                "keycloak-secrets.sh", "keycloak/devlog-realm.json",
                "maintenance.py", "postgres-init.sh", "recover.sh", "recovery.py", "verify_manifest.py",
            ]
            self.assertEqual(
                [entry["path"] for entry in generated_inventory["files"]],
                expected_paths,
            )
            self.assertLess(
                expected_paths.index("keycloak-secrets.sh"),
                expected_paths.index("keycloak/devlog-realm.json"),
            )
            self.assertEqual(bundle_identity["sourceSha"], SOURCE)
            self.assertEqual(bundle_identity["platform"], "linux/amd64")
            self.assertEqual(
                bundle_identity["compatibilityScope"],
                release.INSTALL_COMPATIBILITY,
            )
            self.assertEqual(
                metadata["infrastructure"],
                json.loads((resources / "infrastructure.json").read_text()),
            )

            check_content.scan_install_bundle(bundle, {
                "sha256": bundle_identity["sha256"],
                "inventorySha256": bundle_identity["inventorySha256"],
            })
            inventory = {
                **self.inventory,
                "standalone": bundle_identity,
                "infrastructure": metadata["infrastructure"],
                "deploymentManager": {"asset": f"devlog-deploy-{VERSION}.tar.gz", "sha256": "1" * 64},
                "compatibilityReport": {"asset": f"devlog-compatibility-{VERSION}.json", "sha256": "2" * 64},
            }
            manifest = release.manifest_v3_for(self.identity, inventory, {"schemaVersion": 1, "pairs": []})
            release.validate_manifest(manifest, self.identity)
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(manifest))
            result = subprocess.run(
                [sys.executable, "-I", str(validator), str(manifest_path),
                 "--bundle", str(bundle)],
                capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertEqual(release.file_sha256(bundle), bundle_digest_before_validation)
            self.assertEqual(
                __import__("hashlib").sha256(inventory_raw).hexdigest(),
                bundle_identity["inventorySha256"],
            )

            # The exact-byte screen remains fail-closed for incomplete and
            # non-canonical inventories, even when their enclosing digest is
            # updated to match the modified tarball.
            for case in ("incomplete", "unordered"):
                with self.subTest(case=case):
                    modified = copy.deepcopy(generated_inventory)
                    if case == "incomplete":
                        modified["files"].pop()
                    else:
                        modified["files"][7], modified["files"][8] = (
                            modified["files"][8], modified["files"][7],
                        )
                    bad_raw = (json.dumps(modified, indent=2, sort_keys=True) + "\n").encode()
                    tampered = root / f"{case}.tar.gz"
                    with __import__("tarfile").open(bundle, "r:gz") as source_archive:
                        members = {
                            member.name: source_archive.extractfile(member).read()
                            for member in source_archive.getmembers()
                            if member.isfile()
                        }
                    members["bundle-inventory.json"] = bad_raw
                    with __import__("tarfile").open(tampered, "w:gz") as target_archive:
                        for name, data in members.items():
                            info = __import__("tarfile").TarInfo(name)
                            info.size = len(data)
                            target_archive.addfile(info, __import__("io").BytesIO(data))
                    with self.assertRaises(check_content.ContentError):
                        check_content.scan_install_bundle(tampered, {
                            "sha256": release.file_sha256(tampered),
                            "inventorySha256": __import__("hashlib").sha256(bad_raw).hexdigest(),
                        })

    def test_deployment_manager_builder_is_deterministic_and_exactly_inventoried(self):
        repository = Path(__file__).parents[2]
        builder = Path(__file__).with_name("build_deployment_manager.py")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            outputs = [root / "first", root / "second"]
            for output in outputs:
                subprocess.run(
                    [sys.executable, "-I", str(builder), str(repository), str(repository),
                     str(output), VERSION, "1700000000"],
                    check=True, capture_output=True,
                )
            metadata = release.read_json(outputs[0] / "deployment-manager.json")
            package = outputs[0] / metadata["asset"]
            self.assertEqual(metadata["sha256"], release.file_sha256(package))
            second = outputs[1] / metadata["asset"]
            self.assertEqual(package.read_bytes(), second.read_bytes())
            with __import__("tarfile").open(package, "r:gz") as archive:
                names = {member.name for member in archive.getmembers()}
                inventory = json.load(archive.extractfile("manager-inventory.json"))
                for entry in inventory["files"]:
                    member = archive.getmember(entry["path"])
                    self.assertTrue(member.isfile())
                    self.assertEqual(archive.extractfile(member).read(),
                                     (repository / entry["path"]).read_bytes())
                    self.assertEqual(entry["sha256"], release.file_sha256(repository / entry["path"]))
            expected = {
                "tools/release/check_content.py", "tools/release/development_candidate.py",
                "tools/release/ghcr.py",
                "tools/release/release.py", "tools/standalone/backup.sh",
                "tools/standalone/compose.sh", "tools/standalone/compose.yaml",
                "tools/standalone/deploy.py", "tools/standalone/deploy.sh",
                "tools/standalone/historical_migration.py", "tools/standalone/installation_identity.py",
                "tools/standalone/fresh_cutover.py", "tools/standalone/operations.py",
                "tools/standalone/runtime_identity.py",
                "tools/standalone/maintenance.py", "tools/standalone/recover.sh", "tools/standalone/recovery.py",
                "tools/standalone/verify_manifest.py",
            }
            self.assertEqual(names, expected | {"manager-inventory.json"})
            self.assertEqual({entry["path"] for entry in inventory["files"]}, expected)

    def test_postgres_bootstrap_preinstalls_vector_without_escalating_core_role(self):
        init = Path(__file__).parents[1] / "standalone" / "postgres-init.sh"
        script = init.read_text()
        create_database = script.index("CREATE DATABASE devlog_ai OWNER devlog;")
        connect_devlog = script.index("\\connect devlog_ai", create_database)
        install_vector = script.index("CREATE EXTENSION IF NOT EXISTS vector;", connect_devlog)
        self.assertLess(create_database, connect_devlog)
        self.assertLess(connect_devlog, install_vector)
        self.assertNotRegex(script, r"ALTER ROLE\s+devlog\s+SUPERUSER")

    def test_compose_rejects_missing_or_malformed_secrets_before_docker(self):
        wrapper = Path(__file__).parents[1] / "standalone" / "compose.sh"
        maintenance_helper = Path(__file__).parents[1] / "standalone" / "maintenance.py"
        fixtures = {
            "postgres-bootstrap": "1" * 64,
            "devlog-db": "2" * 64,
            "keycloak-db": "3" * 64,
            "keycloak-admin": "4" * 64,
            "devlog-service-auth": "5" * 64,
            "devlog-credential-encryption": "A" * 43 + "=",
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "compose.sh").write_bytes(wrapper.read_bytes())
            (root / "maintenance.py").write_bytes(maintenance_helper.read_bytes())
            (root / ".project").write_text("standalone-fixture\n")
            secrets = root / "secrets"
            secrets.mkdir()
            trace = root / "docker-called"
            docker = root / "docker"
            docker.write_text('#!/bin/bash\nprintf called > "$DOCKER_TRACE"\n')
            docker.chmod(0o755)
            env = {**os.environ, "PATH": f"{root}:{os.environ['PATH']}", "DOCKER_TRACE": str(trace)}
            command = ["bash", str(root / "compose.sh"), "config", "--quiet"]
            for name, value in fixtures.items():
                (secrets / name).write_text(value + "\n")

            for name, value in fixtures.items():
                secret = secrets / name
                for invalid, diagnostic in (
                    (None, "missing or unreadable"), ("malformed-fixture-value", "invalid format"),
                ):
                    with self.subTest(secret=name, invalid=invalid):
                        if invalid is None:
                            secret.unlink()
                        else:
                            secret.write_text(invalid)
                        result = subprocess.run(command, env=env, capture_output=True, text=True)
                        self.assertEqual(result.returncode, 1)
                        self.assertIn(f"secrets/{name}", result.stderr)
                        self.assertIn(diagnostic, result.stderr)
                        self.assertNotIn("malformed-fixture-value", result.stderr)
                        self.assertFalse(trace.exists())
                        self.assertEqual(result.stdout, "")
                        secret.write_text(value + "\n")
            result = subprocess.run(command, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(trace.read_text(), "called")

    def test_conflicting_port_leaves_destination_available_for_retry(self):
        bootstrap = Path(__file__).parents[1] / "standalone" / "bootstrap.sh"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "installation"
            command = [
                "bash", "-c", 'source "$1"; prepare_destination "$2" "$3" "$4"',
                "destination-test", str(bootstrap), str(root),
            ]
            with socket.socket() as occupied, socket.socket() as standby:
                occupied.bind(("127.0.0.1", 0))
                standby.bind(("127.0.0.1", 0))
                ports = [str(occupied.getsockname()[1]), str(standby.getsockname()[1])]
                standby.close()
                for port_order in (ports, ports[::-1]):
                    with self.subTest(frontend=port_order[0], issuer=port_order[1]):
                        result = subprocess.run([*command, *port_order], capture_output=True, text=True)
                        self.assertEqual(result.returncode, 1)
                        self.assertIn("invalid or unavailable", result.stderr)
                        self.assertFalse(root.exists())

            result = subprocess.run([*command, *ports], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(root.stat().st_mode & 0o777, 0o700)

            existing_file = root / "existing-data"
            existing_file.write_text("preserve")
            result = subprocess.run([*command, *ports], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("choose an unused path", result.stderr)
            self.assertEqual(existing_file.read_text(), "preserve")
            self.assertEqual(list(root.iterdir()), [existing_file])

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
            with patch.object(release, "observe_attestations", return_value="present"), \
                    patch.object(release, "verify_attestation") as verify:
                release.verify_artifacts(inventory, directory, self.identity)
            self.assertEqual(verify.call_count, 4)
            # A lookup or verification failure is never accepted as provenance.
            with patch.object(release, "observe_attestations", return_value="present"), patch.object(
                release, "run", side_effect=release.ReleaseError("Required OCI subject unavailable."),
            ), self.assertRaisesRegex(release.ReleaseError, "do not verify"):
                release.verify_artifacts(inventory, directory, self.identity)
            with patch.object(release, "observe_attestations", side_effect=release.ReleaseError(
                    release.UNAVAILABLE)), self.assertRaisesRegex(release.ReleaseError, "unavailable"):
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
            (path / "devlog-mcp.jar").write_bytes(b"synthetic JAR")
            (path / "devlog-mcp.jar.sha256").write_text("checksum\n")
            (path / "devlog-install-v0.4.0-rc.1-linux-amd64.tar.gz").write_text(
                "devlog-install-v0.4.0-rc.1-linux-amd64.tar.gz\n"
            )
            (path / "devlog-deploy-v0.4.0-rc.1.tar.gz").write_text(
                "devlog-deploy-v0.4.0-rc.1.tar.gz\n"
            )
            (path / "devlog-compatibility-v0.4.0-rc.1.json").write_text(
                "devlog-compatibility-v0.4.0-rc.1.json\n"
            )
            (path / "inventory.json").write_text(json.dumps({
                "standalone": {"asset": "devlog-install-v0.4.0-rc.1-linux-amd64.tar.gz"},
                "deploymentManager": {"asset": "devlog-deploy-v0.4.0-rc.1.tar.gz"},
                "compatibilityReport": {"asset": "devlog-compatibility-v0.4.0-rc.1.json"},
            }))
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
        print(json.dumps({"object": {"sha": source, "type": "commit"}}))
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
            for index, name in enumerate(("devlog-mcp.jar", "devlog-mcp.jar.sha256",
                                          "devlog-install-v0.4.0-rc.1-linux-amd64.tar.gz",
                                          "devlog-deploy-v0.4.0-rc.1.tar.gz",
                                          "devlog-compatibility-v0.4.0-rc.1.json",
                                          "release-manifest.json"))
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
    names = ("devlog-mcp.jar", "devlog-mcp.jar.sha256",
             "devlog-install-v0.4.0-rc.1-linux-amd64.tar.gz",
             "devlog-deploy-v0.4.0-rc.1.tar.gz",
             "devlog-compatibility-v0.4.0-rc.1.json", "release-manifest.json")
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
            return result, trace.read_text() if trace.exists() else ""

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
            (root / "devlog-install-v0.4.0-rc.1-linux-amd64.tar.gz").write_bytes(b"synthetic bundle")
            (root / "inventory.json").write_text(json.dumps({
                "standalone": {"asset": "devlog-install-v0.4.0-rc.1-linux-amd64.tar.gz"}
            }))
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
            standalone = source / "tools" / "standalone"
            (standalone / "keycloak").mkdir(parents=True)
            for name, content in {
                "README.md": "bundle documentation\n",
                "backup.sh": "#!/bin/bash\n",
                "bootstrap.sh": "#!/bin/bash\n",
                "compose.yaml": "services: {}\n",
                "compose.sh": "#!/bin/bash\n",
                "config.example": "FRONTEND_PORT=18083\n",
                "diagnose.sh": "#!/bin/bash\n",
                "infrastructure.json": '{"platform":"linux/amd64","images":{}}\n',
                "keycloak-secrets.sh": "#!/bin/bash\n",
                "keycloak/devlog-realm.json": '{"realm":"devlog"}\n',
                "postgres-init.sh": "#!/bin/bash\n",
                "recover.sh": "#!/bin/bash\n",
                "recovery.py": "print('recovery')\n",
                "verify_manifest.py": "print('validator')\n",
                "maintenance.py": "print('maintenance')\n",
                "deploy.py": "print('deployment')\n",
                "historical_migration.py": "print('historical migration')\n",
                "fresh_cutover.py": "print('fresh reconstruction')\n",
                "operations.py": "print('operations')\n",
                "runtime_identity.py": "print('runtime identity')\n",
                "installation_identity.py": "print('identity')\n",
                "deploy.sh": "#!/bin/bash\n",
            }.items():
                (standalone / name).write_text(content)
            commands = {
                "git": """
test "$1" = -C && test "$2" = "$SOURCE_DIR"
case "$3" in
    rev-parse) printf "%s\\n" "$SOURCE_SHA" ;;
    archive) test "$4" = "$SOURCE_SHA" && tar -cf - -C "$SOURCE_DIR" tools/standalone ;;
    show) printf '1700000000\n' ;;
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
if [[ "$1" == -I && "$2" != -m || "$1" == - ]]; then
    exec "$REAL_PYTHON" "$@"
fi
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
            self.assertEqual(result.returncode, 0, (result.stderr.decode(), result.stdout.decode()))


if __name__ == "__main__":
    unittest.main()
