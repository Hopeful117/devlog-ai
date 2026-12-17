"""Candidate source acceptance: schema-v2 and schema-v3 sources, pinned by exact digest and fully validated."""

import copy
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import os
import sys
import tempfile

import candidate_upgrade
import release

RELEASE_WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "release.yml"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone"))
import recovery  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "official-v0.4.0-rc.19-release-manifest.json"
RC19 = "v0.4.0-rc.19"


def canonical(manifest):
    return json.dumps(manifest, indent=2, sort_keys=True).encode() + b"\n"


class CandidateSourceTest(unittest.TestCase):
    def setUp(self):
        self.raw = FIXTURE.read_bytes()
        self.manifest = json.loads(self.raw)
        self.digest = hashlib.sha256(self.raw).hexdigest()

    def test_official_schema_v3_rc19_is_accepted_with_its_exact_digest(self):
        manifest = candidate_upgrade.verify_source_manifest(self.manifest, self.raw, RC19, self.digest)
        self.assertEqual(manifest["manifestSchemaVersion"], 3)
        self.assertEqual(manifest["releaseVersion"], RC19)

    def test_development_predecessor_requires_its_own_workflow_before_acquisition(self):
        candidate = candidate_upgrade.deploy.development_candidate
        with patch.dict(os.environ, {"GITHUB_WORKFLOW_REF": "Hopeful117/devlog-ai/.github/workflows/release.yml@refs/heads/main"}), \
                patch.object(candidate, "acquire_candidate") as fetch:
            with self.assertRaisesRegex(release.ReleaseError, "Development workflow"):
                candidate_upgrade.development_source(Path("."), RC19, self.digest, "a" * 64)
            fetch.assert_not_called()

    def test_development_source_binds_both_digests_and_projects_only_runtime_images(self):
        candidate = candidate_upgrade.deploy.development_candidate
        workflow = self.manifest["workflow"]
        version = f"v0.0.0-dev.{workflow['runId']}"
        inventory = {**self.manifest["artifacts"], "infrastructure": self.manifest["infrastructure"]}
        names = ("standalone", "deploymentManager", "compatibilityReport")
        for name in names:
            inventory[name]["asset"] = inventory[name]["asset"].replace(RC19, version)
            inventory[name]["sha256"] = hashlib.sha256(name.encode()).hexdigest()
        identity = {"source": self.manifest["source"], "workflow": workflow, "releaseVersion": version}
        raw = canonical(release.manifest_v3_for(identity, inventory, self.manifest["upgradeCompatibility"]))
        digest = hashlib.sha256(raw).hexdigest()
        images = {name: ref.replace("-release-", "-development-") for name, ref in inventory["images"].items()}
        envelope = {
            "build": {"runId": str(workflow["runId"]), "workflowSha": workflow["sha"]},
            "artifacts": {"releaseManifest": {"digest": "sha256:" + digest},
                          **{name: {"reference": ref} for name, ref in images.items()}},
        }
        sha = "a" * 64
        ref = f"{candidate.REPOSITORY}/{candidate.WORKFLOW}@refs/heads/main"
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"GITHUB_WORKFLOW_REF": ref}), \
                patch.object(candidate, "acquire_candidate", return_value="sha256:" + sha), \
                patch.object(candidate, "verify_candidate", return_value=(envelope, "sha256:" + sha)):
            retained = Path(tmp) / "development-store" / "development" / "candidates" / sha
            retained.mkdir(parents=True)
            (retained / "releaseManifest.artifact").write_bytes(raw)
            for name in names:
                (retained / f"{name}.artifact").write_bytes(name.encode())
            source = Path(tmp) / "source"
            source.mkdir()
            with self.assertRaisesRegex(release.ReleaseError, "mismatch"):
                candidate_upgrade.development_source(source, version, "b" * 64, sha)
            projected, original = candidate_upgrade.development_source(source, version, digest, sha)
            self.assertEqual(projected["artifacts"]["images"], images)
            self.assertEqual(original, raw)
            self.assertEqual((source / release.MANIFEST).read_bytes(), raw)

    def test_digest_mismatch_is_rejected_before_any_schema_or_identity_decision(self):
        with self.assertRaisesRegex(release.ReleaseError, "digest mismatch"):
            candidate_upgrade.verify_source_manifest(self.manifest, self.raw, RC19, "0" * 64)

    def test_malformed_expected_digest_is_rejected(self):
        with self.assertRaisesRegex(release.ReleaseError, "exact source manifest SHA-256"):
            candidate_upgrade.verify_source_manifest(self.manifest, self.raw, RC19, "not-a-digest")

    def test_a_different_release_version_is_rejected(self):
        with self.assertRaisesRegex(release.ReleaseError, "schema-v2 or schema-v3"):
            candidate_upgrade.verify_source_manifest(self.manifest, self.raw, "v0.4.0-rc.18", self.digest)

    def test_schema_v1_and_unknown_schemas_are_rejected_even_with_a_matching_digest(self):
        for schema in (1, 4, "3", 3.0):
            with self.subTest(schema=schema):
                changed = copy.deepcopy(self.manifest)
                changed["manifestSchemaVersion"] = schema
                raw = canonical(changed)
                with self.assertRaisesRegex(release.ReleaseError, "schema-v2 or schema-v3"):
                    candidate_upgrade.verify_source_manifest(
                        changed, raw, RC19, hashlib.sha256(raw).hexdigest())

    def test_schema_v2_source_still_goes_through_the_same_full_validation(self):
        # Synthetic v2 shape: the gate must accept schema 2 and delegate to the
        # shared validator. The real validator is patched here only to observe
        # the delegation; v2 artifact construction is covered in test_publication.
        changed = copy.deepcopy(self.manifest)
        changed["manifestSchemaVersion"] = 2
        raw = canonical(changed)
        digest = hashlib.sha256(raw).hexdigest()
        with patch.object(release, "validate_manifest") as validator:
            manifest = candidate_upgrade.verify_source_manifest(changed, raw, RC19, digest)
        validator.assert_called_once()
        self.assertEqual(manifest["manifestSchemaVersion"], 2)

    def test_tampered_schema_v3_source_fails_full_provenance_validation(self):
        # Digest is recomputed for the tampered bytes, so only the full manifest
        # validator (identity, artifact and attestation binding) can refuse it.
        tampered = copy.deepcopy(self.manifest)
        tampered["artifacts"]["standalone"]["sha256"] = "f" * 64
        raw = canonical(tampered)
        with self.assertRaises(release.ReleaseError):
            candidate_upgrade.verify_source_manifest(tampered, raw, RC19, hashlib.sha256(raw).hexdigest())

    def test_schema_support_alone_does_not_create_an_upgrade_pair(self):
        # Accepting a source manifest is not compatibility evidence: the pair
        # contract stays empty for the official rc.19 manifest.
        self.assertEqual(self.manifest["upgradeCompatibility"], {"pairs": [], "schemaVersion": 1})


    def test_candidate_age_is_installed_into_a_trusted_root_owned_path(self):
        # Recovery preflight refuses user-owned executables; the candidate job must
        # install the pinned age into a trusted system path instead of PATH-prepending.
        workflow = RELEASE_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("sudo install -o root -g root -m 0755 age/age /usr/bin/age", workflow)
        self.assertIn("sudo install -o root -g root -m 0755 age/age-keygen /usr/bin/age-keygen", workflow)
        self.assertNotIn('>> "$GITHUB_PATH"', workflow)

    def test_recovery_refuses_a_user_owned_age_outside_system_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / "age"
            copy.write_bytes(b"#!/bin/sh\n")
            copy.chmod(0o755)
            if os.geteuid() == 0:
                self.skipTest("ownership test needs a non-root owner")
            with patch.object(recovery, "AGE_SYSTEM_DIRS", (Path(directory),)):
                with self.assertRaisesRegex(recovery.RecoveryError, "root-owned"):
                    recovery.persistent_executable("age")


if __name__ == "__main__":
    unittest.main()
