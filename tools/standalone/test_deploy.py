from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import deploy
import recovery
import runtime_identity


class Fixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "installation"
        self.root.mkdir()
        self.project = "devlog-0000000000000296"
        (self.root / ".project").write_text(self.project + "\n")
        (self.root / ".env").write_text(f"INSTALL_ROOT={self.root}\n")

    def enter(self, *args, **kwargs):
        return self.enterContext(patch.object(deploy, *args, **kwargs))


class DevelopmentCandidatePolicyTest(Fixture):
    def enable_development(self, scope="DISPOSABLE"):
        policy = self.root / deploy.DEVELOPMENT_POLICY
        policy.write_text(json.dumps({
            "schemaVersion": 1, "enabled": True, "scope": scope,
        }, sort_keys=True) + "\n")
        policy.chmod(0o600)
        return policy

    def make_candidate(self, store):
        helper = deploy.development_candidate
        candidate_dir = store / "development" / "candidates" / ("a" * 64)
        candidate_dir.mkdir(parents=True)
        candidate_value = {
            "schemaVersion": 1, "channel": "DEVELOPMENT",
            "source": {"repository": helper.REPOSITORY, "revision": "1" * 40,
                       "ref": "refs/heads/main"},
            "build": {"workflow": helper.WORKFLOW, "workflowSha": "2" * 40,
                      "runId": "123", "runAttempt": 1},
            "validation": {"workflow": helper.WORKFLOW, "runId": "123", "runAttempt": 1,
                           "subjectRevision": "1" * 40, "result": "SUCCESS"},
            "payload": {"reference": f"{helper.CANDIDATE_PACKAGE}@sha256:{'3' * 64}",
                        "digest": "sha256:" + "3" * 64},
            "artifacts": {},
            "compatibility": {"predecessorManifestSha256": "sha256:" + "4" * 64,
                              "evidenceSha256": "sha256:" + "5" * 64},
        }
        payload = {}
        names = {
            "mcp": "mcp.tar.gz", "standalone": "standalone.tar.gz",
            "deploymentManager": "manager.tar.gz",
            "compatibilityReport": "compatibility.json",
        }
        for component in helper.COMPONENTS:
            data = ("synthetic-" + component).encode()
            digest = "sha256:" + hashlib.sha256(data).hexdigest()
            artifact = {"sourceRevision": "1" * 40, "digest": digest}
            if component in helper.COMPONENTS[:3]:
                artifact["reference"] = (
                    f"ghcr.io/hopeful117/devlog-ai-development-{component}@{digest}"
                )
            else:
                payload[f"{component}.artifact"] = data
            candidate_value["artifacts"][component] = artifact
        candidate_value["compatibility"]["evidenceSha256"] = (
            candidate_value["artifacts"]["compatibilityReport"]["digest"]
        )
        release = {
            "manifestSchemaVersion": 3, "releaseVersion": "v1.2.3-development",
            "source": {"repository": helper.REPOSITORY, "sha": "1" * 40},
            "artifacts": {
                "images": {
                    component: candidate_value["artifacts"][component]["reference"]
                    for component in helper.COMPONENTS[:3]
                },
                **{
                    key: {"asset": filename, "sha256": candidate_value["artifacts"][key]["digest"][7:]}
                    for key, filename in names.items()
                },
            },
            "infrastructure": {"images": {}},
            "upgradeCompatibility": {"pairs": []},
        }
        release_raw = json.dumps(release, sort_keys=True).encode()
        candidate_value["artifacts"]["releaseManifest"]["digest"] = (
            "sha256:" + hashlib.sha256(release_raw).hexdigest()
        )
        payload["releaseManifest.artifact"] = release_raw
        for filename, raw in payload.items():
            (candidate_dir / filename).write_bytes(raw)
        manifest_raw = helper.canonical_bytes(candidate_value)
        (candidate_dir / "candidate-manifest.json").write_bytes(manifest_raw)
        candidate_id = helper.manifest_identity(manifest_raw)
        (candidate_dir / "verification-evidence.json").write_bytes(helper.canonical_bytes({
            "schemaVersion": 1, "candidateManifestSha256": candidate_id,
            "attestations": [
                {"subject": label, "verificationResult": []}
                for label in (
                    "candidate-manifest", "payload", "core", "ai-engine", "frontend",
                )
            ],
        }))
        final_directory = candidate_dir.parent / candidate_id[7:]
        candidate_dir.rename(final_directory)
        return candidate_id, final_directory

    def test_development_candidate_is_refused_without_explicit_policy(self):
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "not explicitly enabled"):
            deploy.development_policy(self.root)

    def test_no_policy_does_not_authorize_an_ordinary_stable_installation(self):
        candidate = "sha256:" + deploy.maintenance._fresh_cutover_module().V109_CANDIDATE
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "reconciled Stable source"):
            deploy.materialize_development_target(self.root, candidate, self.root / "stage",
                                                  source_transition=True)
        (self.root / deploy.DEVELOPMENT_POLICY).symlink_to(self.root / "missing")
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "undesignated"):
            deploy.transition_source(self.root, candidate)
        self.assertFalse((self.root / "stage").exists())

    def test_development_policy_rejects_broad_permissions_and_unknown_scope(self):
        path = self.enable_development()
        path.chmod(0o644)
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "not explicitly enabled"):
            deploy.development_policy(self.root)
        path.chmod(0o600)
        path.write_text(json.dumps({
            "schemaVersion": 1, "enabled": True, "scope": "ANY_INSTALLATION",
        }))
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "policy is invalid"):
            deploy.development_policy(self.root)

    def test_development_inspection_requires_exact_active_predecessor_and_never_activates(self):
        self.enable_development("PERMANENT_PERSONAL")
        raw = b"synthetic active manifest"
        active = hashlib.sha256(raw).hexdigest()
        (self.root / ".active-release").write_text(active + "\n")
        release_dir = self.root / "releases" / active
        release_dir.mkdir(parents=True)
        (release_dir / "release-manifest.json").write_bytes(raw)
        identity = "sha256:" + "7" * 64
        store = self.root / "development-store"
        candidate_dir = store / "development" / "candidates" / identity[7:]
        candidate_dir.mkdir(parents=True)
        embedded = json.dumps({"releaseVersion": "v1.2.3-development"}).encode()
        (candidate_dir / "releaseManifest.artifact").write_bytes(embedded)
        value = {
            "source": {"revision": "1" * 40},
            "compatibility": {
                "predecessorManifestSha256": "sha256:" + active,
                "evidenceSha256": "sha256:" + "5" * 64,
            },
            "payload": {"digest": "sha256:" + "6" * 64},
        }
        self.enterContext(patch.object(deploy.development_candidate, "acquire_candidate",
                                       return_value=identity))
        self.enterContext(patch.object(deploy.development_candidate, "verify_candidate",
                                       return_value=(value, identity)))
        self.enterContext(patch.object(
            deploy, "require_selected_operations",
            return_value={"operationsManifestSha256": "9" * 64},
        ))
        self.enterContext(patch.object(
            deploy, "verify_manifest_with_release_tool", return_value={},
        ))
        observed = deploy.inspect_development_candidate(str(self.root), identity, store)
        self.assertEqual(observed["result"], "CANDIDATE_VERIFIED")
        self.assertEqual(observed["scope"], "PERMANENT_PERSONAL")
        self.assertEqual(observed["activation"], "NOT_PERFORMED")
        self.assertEqual(observed["runtime"], "NOT_OBSERVED")
        self.assertEqual(observed["embeddedReleaseManifestSha256"], hashlib.sha256(embedded).hexdigest())

    def test_development_inspection_refuses_candidate_for_another_predecessor(self):
        self.enable_development()
        raw = b"active"
        active = hashlib.sha256(raw).hexdigest()
        (self.root / ".active-release").write_text(active + "\n")
        release_dir = self.root / "releases" / active
        release_dir.mkdir(parents=True)
        (release_dir / "release-manifest.json").write_bytes(raw)
        identity = "sha256:" + "7" * 64
        self.enterContext(patch.object(deploy.development_candidate, "acquire_candidate",
                                       return_value=identity))
        self.enterContext(patch.object(deploy.development_candidate, "verify_candidate", return_value=({
            "source": {"revision": "1" * 40},
            "compatibility": {"predecessorManifestSha256": "sha256:" + "8" * 64},
        }, identity)))
        self.enterContext(patch.object(
            deploy, "verify_manifest_with_release_tool", return_value={},
        ))
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "exact active predecessor"):
            deploy.inspect_development_candidate(str(self.root), identity)

    def test_development_inspection_requires_exact_operations_channel_target(self):
        self.enable_development()
        raw = b"active"
        active = hashlib.sha256(raw).hexdigest()
        (self.root / ".active-release").write_text(active + "\n")
        release_dir = self.root / "releases" / active
        release_dir.mkdir(parents=True)
        (release_dir / "release-manifest.json").write_bytes(raw)
        identity = "sha256:" + "7" * 64
        store = self.root / "store"
        candidate_dir = store / "development" / "candidates" / identity[7:]
        candidate_dir.mkdir(parents=True)
        (candidate_dir / "releaseManifest.artifact").write_text('{"releaseVersion":"v1.2.3-development"}')
        self.enterContext(patch.object(deploy.development_candidate, "acquire_candidate",
                                       return_value=identity))
        self.enterContext(patch.object(deploy.development_candidate, "verify_candidate", return_value=({
            "source": {"revision": "1" * 40},
            "compatibility": {"predecessorManifestSha256": "sha256:" + active,
                              "evidenceSha256": "sha256:" + "5" * 64},
            "payload": {"digest": "sha256:" + "6" * 64},
        }, identity)))
        self.enterContext(patch.object(
            deploy, "verify_manifest_with_release_tool", return_value={},
        ))
        self.enterContext(patch.object(
            deploy, "require_selected_operations",
            side_effect=deploy.DeploymentBlocked("selected Operations does not authorize candidate"),
        ))
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "does not authorize candidate"):
            deploy.inspect_development_candidate(str(self.root), identity, store)

    def test_materializes_only_verified_development_payload_for_the_shared_stager(self):
        self.enable_development()
        store = self.root / "store"
        candidate_id, candidate_dir = self.make_candidate(store)
        (candidate_dir / "compatibilityReport.artifact").write_bytes(b"tampered")
        with patch.object(
            deploy.development_candidate, "_validate_embedded_release",
        ), patch.object(
            deploy, "require_selected_operations",
            return_value={"operationsManifestSha256": "9" * 64},
        ):
            with tempfile.TemporaryDirectory() as temporary:
                with self.assertRaisesRegex(
                    deploy.DeploymentBlocked, "target verification failed",
                ):
                    deploy.materialize_development_target(
                        self.root, candidate_id, Path(temporary) / "target",
                        store=store, verifier=lambda *_args: [],
                    )

    def test_verified_candidate_materializes_embedded_release_assets_without_changing_identity(self):
        self.enable_development()
        store = self.root / "store"
        candidate_id, _candidate_dir = self.make_candidate(store)
        with patch.object(
            deploy.development_candidate, "_validate_embedded_release",
        ), patch.object(
            deploy, "require_selected_operations",
            return_value={"operationsManifestSha256": "9" * 64},
        ):
            with tempfile.TemporaryDirectory() as temporary:
                target_dir = Path(temporary) / "target"
                target = deploy.materialize_development_target(
                    self.root, candidate_id, target_dir, store=store,
                    verifier=lambda *_args: [],
                )
                self.assertEqual(target.channel, "DEVELOPMENT")
                self.assertEqual(target.candidate_manifest_sha256, candidate_id)
                self.assertEqual(
                    hashlib.sha256(target.manifest_bytes).hexdigest(),
                    target.release_manifest_sha256,
                )
                for filename in (
                    "release-manifest.json", "mcp.tar.gz", "standalone.tar.gz",
                    "manager.tar.gz", "compatibility.json",
                ):
                    self.assertTrue((target_dir / filename).is_file(), filename)

    def test_stable_target_resolver_never_accepts_development_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "candidate-manifest.json").write_text("{}")
            with patch.object(
                deploy, "verify_manifest_with_release_tool",
                side_effect=deploy.DeploymentBlocked("official verification failed"),
            ) as stable_verifier:
                with self.assertRaisesRegex(deploy.DeploymentBlocked, "official verification failed"):
                    deploy.resolve_stable_target(directory, artifacts=True)
                stable_verifier.assert_called_once()

    def test_runtime_observation_binds_candidate_selector_and_refuses_cross_channel(self):
        manifest_digest = "a" * 64
        candidate_digest = "b" * 64
        distribution = {
            "candidateManifestSha256": candidate_digest,
            "operationsManifestSha256": "c" * 64,
            "installationScope": "DISPOSABLE",
        }
        (self.root / ".active-release").write_text(manifest_digest + "\n")
        (self.root / ".active-development-target.json").write_text(json.dumps({
            "schemaVersion": 1, "channel": "DEVELOPMENT",
            "candidateManifestSha256": candidate_digest,
            "releaseManifestSha256": manifest_digest,
            "operationsManifestSha256": distribution["operationsManifestSha256"],
            "installationScope": "DISPOSABLE",
        }))
        with patch.object(deploy, "observe_runtime", return_value={"core": {"Image": "dev"}}) as observe:
            self.assertEqual(
                deploy.observe_target(
                    self.root, {}, manifest_digest, identity_only=True,
                    candidate_manifest_sha256=candidate_digest, distribution=distribution,
                )["core"]["Image"],
                "dev",
            )
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "exact operation target"):
                deploy.observe_target(
                    self.root, {}, manifest_digest, candidate_manifest_sha256="d" * 64,
                    distribution=distribution,
                )
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "Stable target"):
                deploy.observe_target(self.root, {}, manifest_digest)
        self.assertEqual(observe.call_count, 1)

    def test_active_development_predecessor_requires_journal_and_retained_candidate_identity(self):
        source_digest = "a" * 64
        candidate_digest = "b" * 64
        operations_digest = "c" * 64
        source = {
            "manifestSha256": source_digest, "releaseVersion": "v1.0.0-rc.1",
            "components": {
                name: str(index) * 64 for index, name in enumerate((
                    "core", "ai-engine", "frontend", "mcpSha256", "standaloneSha256",
                    "postgresImageSha256", "keycloakImageSha256",
                ), start=1)
            },
        }
        release_raw = json.dumps({
            "manifestSchemaVersion": 3, "releaseVersion": "v1.0.0-rc.2",
            "source": {"sha": "1" * 40}, "artifacts": {},
        }).encode()
        release_digest = hashlib.sha256(release_raw).hexdigest()
        release_dir = self.root / "releases" / release_digest
        release_dir.mkdir(parents=True)
        (release_dir / "release-manifest.json").write_bytes(release_raw)
        retained = self.root / "development-candidates" / candidate_digest
        retained.mkdir(parents=True)
        (retained / "releaseManifest.artifact").write_bytes(release_raw)
        (retained / "verification-evidence.json").write_text(json.dumps({
            "schemaVersion": 1, "candidateManifestSha256": "sha256:" + candidate_digest,
            "attestations": [],
        }))
        candidate = {
            "source": {"revision": "1" * 40},
            "compatibility": {
                "predecessorManifestSha256": "sha256:" + source_digest,
                "evidenceSha256": "sha256:" + "5" * 64,
            },
            "payload": {"digest": "sha256:" + "d" * 64},
        }
        distribution = {
            "channel": "DEVELOPMENT", "candidateManifestSha256": candidate_digest,
            "payloadDigest": "sha256:" + "d" * 64,
            "compatibilityEvidenceSha256": "5" * 64,
            "sourceRevision": "1" * 40,
            "verificationEvidenceSha256": "e" * 64,
            "operationsManifestSha256": operations_digest,
            "installationScope": "DISPOSABLE",
            "predecessorManifestSha256": source_digest,
        }
        target = {
            "manifestSha256": release_digest, "releaseVersion": "v1.0.0-rc.2",
            "components": source["components"], "distribution": distribution,
        }
        record = deploy.maintenance.new_record(self.root, source, target)
        record["outcome"] = "SUCCEEDED"
        record["migration"] = "SUCCEEDED"
        record["lastProvenStage"] = "DEPLOYMENT_VERIFIED"
        record["backupSetId"] = "f" * 36
        record["verifiedContainers"] = {name: f"{index:012x}" for index, name in enumerate(
            deploy.SERVICES, start=1,
        )}
        deploy.maintenance.write_record(self.root, record)
        (self.root / ".active-release").write_text(release_digest + "\n")
        (self.root / ".active-development-target.json").write_text(json.dumps({
            "schemaVersion": 1, "channel": "DEVELOPMENT",
            "candidateManifestSha256": candidate_digest,
            "releaseManifestSha256": release_digest,
            "operationsManifestSha256": operations_digest,
            "installationScope": "DISPOSABLE",
        }))
        with patch.object(
            deploy.development_candidate, "verify_candidate",
            return_value=(candidate, "sha256:" + candidate_digest),
        ):
            active = deploy.active_development_target(self.root, release_digest)
        self.assertEqual(active.channel, "DEVELOPMENT")
        self.assertEqual(active.candidate_manifest_sha256, "sha256:" + candidate_digest)
        self.assertEqual(active.manifest_bytes, release_raw)

        # Story 0324: failures before the migration leave this same release active, however many there are.
        candidate_check = patch.object(
            deploy.development_candidate, "verify_candidate",
            return_value=(candidate, "sha256:" + candidate_digest),
        )
        following = {**source, "manifestSha256": "7" * 64, "releaseVersion": "v1.0.0-rc.3", "distribution": {
            **distribution, "candidateManifestSha256": "8" * 64, "predecessorManifestSha256": release_digest}}
        failed = deploy.maintenance.new_record(self.root, target, following)
        for outcome, migration, accepted in (
                ("FAILED_PRE_MIGRATION", "NOT_ATTEMPTED", True), ("IN_PROGRESS", "NOT_ATTEMPTED", False),
                ("IN_PROGRESS", "POSSIBLE", False), ("UNKNOWN", "UNKNOWN", False)):
            with self.subTest(outcome=outcome, migration=migration), candidate_check:
                failed.update(outcome=outcome, migration=migration, lastProvenStage="RESTORING_SOURCE")
                deploy.maintenance.write_record(self.root, failed)
                if accepted:
                    self.assertEqual(deploy.active_development_target(self.root, release_digest), active)
                else:
                    with self.assertRaisesRegex(deploy.DeploymentBlocked, "does not match retained candidate"):
                        deploy.active_development_target(self.root, release_digest)
        # The failed target itself is never taken for the active release, and other source evidence is still compared.
        failed.update(outcome="FAILED_PRE_MIGRATION", migration="NOT_ATTEMPTED")
        failed["source"] = {**target, "distribution": {**distribution, "sourceRevision": "2" * 40}}
        deploy.maintenance.write_record(self.root, failed)
        with candidate_check, self.assertRaisesRegex(deploy.DeploymentBlocked, "does not match retained candidate"):
            deploy.active_development_target(self.root, release_digest)

    def test_development_update_uses_shared_confirmation_backup_lock_and_execution_path(self):
        target_directory = self.root / "resolved-target"
        target_directory.mkdir()
        candidate_id = "sha256:" + "b" * 64
        verified = deploy.VerifiedTarget(
            "DEVELOPMENT", {}, b"{}", "c" * 64, candidate_id,
            self.root / "candidate", "sha256:" + "d" * 64, {},
        )
        plan = {
            "source": {"releaseVersion": "v1.0.0-rc.1"},
            "target": {
                "releaseVersion": "v1.0.0-rc.2",
                "distribution": {"candidateManifestSha256": "b" * 64},
            },
            "installationId": "devlog-0000000000000296",
            "verifiedTarget": verified,
        }
        backup = self.root.parent / "backup.age"
        identity = self.root.parent / "identity.txt"
        preflights = []
        backup_checks = []
        executions = []

        def preflight(*args, **kwargs):
            preflights.append((args, kwargs))
            return plan

        def check_backup(*args):
            backup_checks.append(args)

        def execute(*args):
            executions.append(args)
            return {"result": "SUCCEEDED"}

        with patch.object(deploy, "preflight", side_effect=preflight), \
                patch.object(deploy, "validate_backup_prerequisites", side_effect=check_backup), \
                patch.object(deploy, "deploy_under_lock", side_effect=execute):
            output = io.StringIO()
            result = deploy.update(
                str(self.root), str(target_directory), str(backup), str(identity),
                input_stream=io.StringIO("yes\n"), output_stream=output,
                verified_target=verified,
            )
        self.assertEqual(result["result"], "SUCCEEDED")
        self.assertEqual(len(preflights), 2)
        self.assertEqual(len(backup_checks), 2)
        self.assertEqual(len(executions), 1)
        self.assertEqual(executions[0][4]["verifiedTarget"], verified)
        self.assertIn(candidate_id, output.getvalue())
        self.assertIn("verified backup", output.getvalue())

    def test_one_time_source_update_requires_exact_candidate_operations_confirmation(self):
        target_directory = self.root / "resolved-target"
        target_directory.mkdir()
        verified = deploy.VerifiedTarget(
            "DEVELOPMENT", {}, b"{}", "c" * 64, "sha256:" + "b" * 64,
            self.root / "candidate", "sha256:" + "d" * 64, {},
        )
        plan = {
            "source": {"manifestSha256": "a" * 64, "releaseVersion": "v1.0.0-rc.1"},
            "target": {
                "manifestSha256": "c" * 64,
                "releaseVersion": "v1.0.0-rc.2",
                "distribution": {"candidateManifestSha256": "b" * 64},
            },
            "operations": {"operationsManifestSha256": "e" * 64},
            "targetPolicy": {"scope": "ONE_TIME_SOURCE_UPDATE"},
            "installationId": "devlog-0000000000000296",
            "verifiedTarget": verified,
        }
        confirmation = (
            "AUTHORIZE ONE-TIME SOURCE UPDATE devlog-0000000000000296 "
            + "a" * 64 + " " + "b" * 64 + " " + "c" * 64 + " " + "e" * 64
        )
        backup = self.root.parent / "backup.age"
        identity = self.root.parent / "identity.txt"
        captured = []

        def preflight(*args, **kwargs):
            captured.append(kwargs)
            return plan

        def execute(*args, **kwargs):
            captured.append(kwargs)
            return {"result": "SUCCEEDED"}

        with patch.object(deploy, "preflight", side_effect=preflight), \
                patch.object(deploy, "validate_backup_prerequisites"), \
                patch.object(deploy, "deploy_under_lock", side_effect=execute):
            result = deploy.update(
                str(self.root), str(target_directory), str(backup), str(identity),
                input_stream=io.StringIO(confirmation + "\n"), output_stream=io.StringIO(),
                verified_target=verified, source_update_permit=True,
            )
        self.assertEqual(result["result"], "SUCCEEDED")
        self.assertEqual(captured[0]["allow_source_transition"], True)
        self.assertEqual(captured[1]["allow_source_transition"], True)
        self.assertEqual(
            captured[2]["source_update_confirmation_sha256"],
            hashlib.sha256(confirmation.encode("ascii")).hexdigest(),
        )

    def test_one_time_source_update_rejects_nonexact_confirmation_before_lock(self):
        target_directory = self.root / "resolved-target"
        target_directory.mkdir()
        verified = deploy.VerifiedTarget(
            "DEVELOPMENT", {}, b"{}", "c" * 64, "sha256:" + "b" * 64,
            self.root / "candidate", "sha256:" + "d" * 64, {},
        )
        plan = {
            "source": {"manifestSha256": "a" * 64, "releaseVersion": "v1.0.0-rc.1"},
            "target": {
                "manifestSha256": "c" * 64,
                "releaseVersion": "v1.0.0-rc.2",
                "distribution": {"candidateManifestSha256": "b" * 64},
            },
            "operations": {"operationsManifestSha256": "e" * 64},
            "installationId": "devlog-0000000000000296",
        }
        with patch.object(deploy, "preflight", return_value=plan), \
                patch.object(deploy, "validate_backup_prerequisites"), \
                patch.object(deploy.maintenance, "acquire") as acquire, \
                patch.object(deploy, "deploy_under_lock") as execute:
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "exact source-update confirmation"):
                deploy.update(
                    str(self.root), str(target_directory), str(self.root.parent / "backup"),
                    str(self.root.parent / "identity"), input_stream=io.StringIO("yes\n"),
                    output_stream=io.StringIO(), verified_target=verified,
                    source_update_permit=True,
                )
        acquire.assert_not_called()
        execute.assert_not_called()

    def test_declined_development_update_never_acquires_lock_or_executes(self):
        target_directory = self.root / "resolved-target"
        target_directory.mkdir()
        verified = deploy.VerifiedTarget(
            "DEVELOPMENT", {}, b"{}", "c" * 64, "sha256:" + "b" * 64,
            self.root / "candidate", "sha256:" + "d" * 64, {},
        )
        plan = {
            "source": {"releaseVersion": "v1.0.0-rc.1"},
            "target": {"releaseVersion": "v1.0.0-rc.2"},
            "installationId": "devlog-0000000000000296",
        }
        with patch.object(deploy, "preflight", return_value=plan), \
                patch.object(deploy, "validate_backup_prerequisites"), \
                patch.object(deploy.maintenance, "acquire") as acquire, \
                patch.object(deploy, "deploy_under_lock") as execute:
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "operator declined"):
                deploy.update(
                    str(self.root), str(target_directory), str(self.root.parent / "backup"),
                    str(self.root.parent / "identity"), input_stream=io.StringIO("no\n"),
                    output_stream=io.StringIO(), verified_target=verified,
                )
        acquire.assert_not_called()
        execute.assert_not_called()

    def development_pair(self):
        """An active Development release and its successor, with everything outside signatures simulated."""
        self.enable_development()
        source_components = {
            "core": "1" * 64, "ai-engine": "2" * 64, "frontend": "3" * 64,
            "mcpSha256": "4" * 64, "standaloneSha256": "5" * 64,
            "postgresImageSha256": "6" * 64, "keycloakImageSha256": "7" * 64,
        }
        source_images = {
            name: f"ghcr.io/hopeful117/devlog-ai-release-{name}@sha256:{source_components[name]}"
            for name in deploy.COMPONENTS
        }
        source_manifest = {
            "manifestSchemaVersion": 3, "releaseVersion": "v1.0.0-rc.1",
            "source": {"sha": "1" * 40},
            "artifacts": {
                "images": source_images,
                "mcp": {"sha256": source_components["mcpSha256"]},
                "standalone": {"asset": "source.tar.gz", "sha256": source_components["standaloneSha256"]},
                "deploymentManager": {"asset": "manager.tar.gz", "sha256": "8" * 64},
            },
            "infrastructure": {"images": {
                "postgres": {"image": "pgvector/pg17@sha256:" + source_components["postgresImageSha256"]},
                "keycloak": {"image": "quay.io/keycloak/keycloak:26.0@sha256:" +
                             source_components["keycloakImageSha256"]},
            }},
        }
        source_raw = json.dumps(source_manifest, sort_keys=True).encode()
        source_digest = hashlib.sha256(source_raw).hexdigest()
        source_path = self.root / "releases" / source_digest / "release-manifest.json"
        source_path.parent.mkdir(parents=True)
        source_path.write_bytes(source_raw)
        (self.root / ".active-release").write_text(source_digest + "\n")

        def candidate_for(manifest, refs):
            return {
                "source": {"revision": manifest["source"]["sha"]},
                "payload": {"digest": "sha256:" + "d" * 64},
                "compatibility": {
                    "predecessorManifestSha256": "sha256:" + source_digest,
                    "evidenceSha256": "sha256:" + "8" * 64,
                },
                "artifacts": {
                    name: {"digest": "sha256:" + image.rsplit("@sha256:", 1)[1],
                           "reference": refs[name]}
                    for name, image in manifest["artifacts"]["images"].items()
                },
            }

        source_dev_refs = {
            name: f"ghcr.io/hopeful117/devlog-ai-development-{name}@sha256:{source_components[name]}"
            for name in deploy.COMPONENTS
        }
        source_candidate = candidate_for(source_manifest, source_dev_refs)
        source_candidate["compatibility"]["predecessorManifestSha256"] = "sha256:" + "9" * 64
        source_envelope = {
            **source_candidate,
            "source": {"revision": source_manifest["source"]["sha"]},
        }
        source_evidence = {"attestations": [{"source": "synthetic"}]}
        source_target = deploy.VerifiedTarget(
            "DEVELOPMENT", source_manifest, source_raw, source_digest,
            "sha256:" + "a" * 64, self.root / "source-candidate",
            "sha256:" + "d" * 64, source_evidence, source_envelope,
        )
        source_distribution = {
            "channel": "DEVELOPMENT", "candidateManifestSha256": "a" * 64,
            "payloadDigest": "sha256:" + "d" * 64,
            "compatibilityEvidenceSha256": "8" * 64,
            "sourceRevision": source_manifest["source"]["sha"],
            "verificationEvidenceSha256": hashlib.sha256(
                deploy.development_candidate.canonical_bytes(source_evidence),
            ).hexdigest(),
            "operationsManifestSha256": "9" * 64,
            "installationScope": "DISPOSABLE",
            "predecessorManifestSha256": "9" * 64,
        }
        previous_target = {
            **deploy.identity_from_manifest(source_manifest, source_raw),
            "distribution": source_distribution,
        }
        previous_record = {
            "outcome": "SUCCEEDED", "target": previous_target,
            "lastProvenStage": "VERIFIED",
        }

        target_components = {**source_components, "core": "b" * 64, "frontend": "c" * 64}
        target_images = {
            name: f"ghcr.io/hopeful117/devlog-ai-release-{name}@sha256:{target_components[name]}"
            for name in deploy.COMPONENTS
        }
        pair = {
            "source": {
                "manifestSha256": source_digest, "releaseVersion": source_manifest["releaseVersion"],
                "sourceSha": source_manifest["source"]["sha"], "artifacts": source_components,
            },
            "configuration": {"sourceSha256": "1" * 64, "targetSha256": "1" * 64},
            "secretContractSha256": hashlib.sha256(
                json.dumps(deploy.SECRET_CONTRACT, sort_keys=True, separators=(",", ":")).encode(),
            ).hexdigest(),
            "migration": {"sourceFingerprint": "source-db", "targetFingerprint": "target-db"},
            "result": "PASS",
        }
        target_manifest = {
            "manifestSchemaVersion": 3, "releaseVersion": "v1.0.0-rc.2",
            "source": {"sha": "2" * 40},
            "artifacts": {
                "images": target_images,
                "mcp": {"sha256": target_components["mcpSha256"]},
                "standalone": {"asset": "target.tar.gz", "sha256": target_components["standaloneSha256"]},
                "deploymentManager": {"asset": "manager.tar.gz", "sha256": "8" * 64},
            },
            "infrastructure": source_manifest["infrastructure"],
            "upgradeCompatibility": {"pairs": [pair]},
        }
        target_raw = json.dumps(target_manifest, sort_keys=True).encode()
        target_directory = self.root / "candidate-target"
        target_directory.mkdir()
        (target_directory / "release-manifest.json").write_bytes(target_raw)
        target_dev_refs = {
            name: f"ghcr.io/hopeful117/devlog-ai-development-{name}@sha256:{target_components[name]}"
            for name in deploy.COMPONENTS
        }
        target_envelope = candidate_for(target_manifest, target_dev_refs)
        target_envelope["source"]["revision"] = target_manifest["source"]["sha"]
        target_envelope["compatibility"]["evidenceSha256"] = "sha256:" + "8" * 64
        target_identity = "sha256:" + "e" * 64
        target_verified = deploy.VerifiedTarget(
            "DEVELOPMENT", target_manifest, target_raw,
            hashlib.sha256(target_raw).hexdigest(), target_identity,
            self.root / "target-candidate", "sha256:" + "d" * 64,
            source_evidence, target_envelope,
        )
        (target_verified.candidate_directory / "releaseManifest.artifact").parent.mkdir()
        (target_verified.candidate_directory / "releaseManifest.artifact").write_bytes(target_raw)
        (self.root / "compose.yaml").write_text("services: {}\n")
        rows = {name: {"ID": "f" * 12, "Image": source_dev_refs.get(name, "infra")}
                for name in deploy.SERVICES}
        rows["postgres"]["Image"] = source_manifest["infrastructure"]["images"]["postgres"]["image"]
        rows["keycloak"]["Image"] = source_manifest["infrastructure"]["images"]["keycloak"]["image"]
        self.enterContext(patch.object(deploy, "check_installation", return_value={}))
        self.enterContext(patch.object(deploy, "component_refs", return_value=source_components))
        self.enterContext(patch.object(deploy, "require_selected_operations", return_value={
            "operationsManifestSha256": "f" * 64,
        }))
        self.enterContext(patch.object(deploy, "active_development_target", return_value=source_target))
        self.enterContext(patch.object(deploy.maintenance, "read_record", return_value=previous_record))
        self.enterContext(patch.object(
            deploy.development_candidate, "verify_candidate",
            side_effect=lambda path: (
                (source_envelope, "sha256:" + "a" * 64)
                if Path(path) == source_target.candidate_directory
                else (target_envelope, target_identity)
            ),
        ))
        def fake_verified_bundle(_directory, _manifest, destination):
            destination.mkdir()
            (destination / "compose.yaml").write_text("services: {}\n")
        self.enterContext(patch.object(deploy, "verified_bundle", side_effect=fake_verified_bundle))
        self.enterContext(patch.object(deploy, "configuration_digest", return_value="1" * 64))
        self.enterContext(patch.object(deploy, "observe_runtime", return_value=rows))
        self.enterContext(patch.object(deploy, "database_fingerprint", return_value="source-db"))
        self.enterContext(patch.object(deploy.shutil, "disk_usage", return_value=type(
            "Usage", (), {"free": 6 * 1024**3},
        )()))
        self.enterContext(patch.object(deploy, "protected_configuration", return_value={}))
        stable_verifier = self.enterContext(patch.object(
            deploy, "verify_manifest_with_release_tool",
            side_effect=AssertionError("Development target/source must not use Stable verifier"),
        ))
        return source_target, target_verified, target_directory, source_digest, stable_verifier

    def test_preflight_accepts_exact_development_to_development_predecessor(self):
        _, target_verified, target_directory, source_digest, stable_verifier = self.development_pair()
        plan = deploy.preflight(
            str(self.root), str(target_directory), verified_target=target_verified,
        )
        self.assertEqual(plan["source"]["distribution"]["candidateManifestSha256"], "a" * 64)
        self.assertEqual(plan["target"]["distribution"]["candidateManifestSha256"], "e" * 64)
        self.assertEqual(plan["compatibilityPair"]["sourceManifestSha256"], source_digest)
        stable_verifier.assert_not_called()
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "only from a non-Development predecessor"):
            deploy.preflight(
                str(self.root), str(target_directory), verified_target=target_verified,
                allow_source_transition=True,
            )

    def test_preflight_after_a_failed_update_starts_from_the_same_predecessor(self):
        _, target_verified, target_directory, _, _ = self.development_pair()
        first = deploy.preflight(str(self.root), str(target_directory), verified_target=target_verified)
        failed = {"outcome": "FAILED_PRE_MIGRATION", "lastProvenStage": "RESTORING_SOURCE",
                  "operationId": "a" * 32, "migration": "NOT_ATTEMPTED",
                  "source": first["source"], "target": first["target"]}
        with patch.object(deploy.maintenance, "read_record", return_value=failed):
            again = deploy.preflight(str(self.root), str(target_directory), verified_target=target_verified)
        self.assertEqual(again, first)
        for outcome in ("IN_PROGRESS", "UNKNOWN"):
            with patch.object(deploy.maintenance, "read_record", return_value={**failed, "outcome": outcome}), \
                    self.assertRaises((deploy.DeploymentBlocked, deploy.maintenance.MaintenanceError)):
                deploy.preflight(str(self.root), str(target_directory), verified_target=target_verified)

    def test_development_preflight_cli_redacts_internal_configuration_and_manifest(self):
        target = deploy.VerifiedTarget(
            "DEVELOPMENT", {}, b"{}", "a" * 64, "sha256:" + "b" * 64,
            self.root / "candidate", "sha256:" + "c" * 64, {}, {},
        )
        result = {
            "result": "COMPATIBLE",
            "sourceManifest": {"internal": "manifest"},
            "sourceManifestBytes": b"private manifest",
            "sourceRuntimeManifest": {"internal": "runtime"},
            "protectedConfiguration": {"credential": "must-not-print"},
            "verifiedTarget": target,
            "targetPolicy": {"internal": "policy"},
            "backupReadiness": "NOT_CHECKED",
        }
        output = io.StringIO()
        with patch.object(sys, "argv", [
            "deploy.py", "development-preflight", str(self.root), "sha256:" + "b" * 64,
        ]), patch.object(sys, "stdout", output), \
                patch.object(deploy, "materialize_development_target", return_value=target), \
                patch.object(deploy, "preflight", return_value=result):
            deploy.main()
        rendered = output.getvalue()
        self.assertIn('"result": "COMPATIBLE"', rendered)
        self.assertNotIn("private manifest", rendered)
        self.assertNotIn("must-not-print", rendered)
        self.assertNotIn("sourceManifest", rendered)
        self.assertNotIn("targetPolicy", rendered)

    def signatures_of_one_update(self):
        """Every gh signature check of a complete Development update, as (phase, subject)."""
        source, target, directory, _, _ = self.development_pair()
        checks = deploy.development_candidate.SignatureChecks()
        self.enter("signature_checks", checks)
        calls, phase = [], ["before confirmation"]

        def gh(command, **_options):
            calls.append((phase[0], command[3]))
            return subprocess.CompletedProcess(command, 0, "[1]", "")

        answers = deploy.development_candidate.verify_candidate  # the simulated answers of the fixture

        def verify_candidate(path):
            result = answers(path)
            checks.each(checks.run, [
                (["gh", "attestation", "verify", f"oci://{part}@{result[1]}"], part)
                for part in ("manifest", "payload", *deploy.COMPONENTS)])
            return result

        def active(*_args):
            deploy.development_candidate.verify_candidate(source.candidate_directory)
            return source

        def install_release(root, _directory, manifest, _digest, verified_target):
            # The two places where the real function checks signatures.
            deploy.runtime_manifest(manifest, verified_target)
            deploy.retain_development_candidate(root, verified_target)

        def command(argv, **_options):
            if argv[1:2] == ["stop"]:
                phase[0] = "services stopped"
            return ""

        genuine_acquire = deploy.maintenance.acquire

        def acquire(*args, **options):
            phase[0] = "after confirmation"
            return genuine_acquire(*args, **options)

        def runtime(*_args, **_options):
            created = (self.root / ".active-release").read_text().strip() == target.release_manifest_sha256
            return {name: {"ID": ("e" if created else "f") * 11 + str(index), "State": "created",
                           "RestartPolicy": "no", "Image": name}
                    for index, name in enumerate(deploy.SERVICES)}

        self.enterContext(patch.object(deploy.subprocess, "run", gh))
        self.enterContext(patch.object(deploy.development_candidate, "verify_candidate", verify_candidate))
        self.enterContext(patch.object(deploy.maintenance, "acquire", acquire))
        self.enterContext(patch.object(deploy.maintenance, "is_deployment_manager", return_value=True))
        self.enterContext(patch.object(deploy.operations, "classify", return_value=SimpleNamespace(
            as_dict=lambda: {"operationsManifestSha256": "f" * 64})))
        for name, options in (
                ("active_development_target", {"side_effect": active}),
                ("install_release", {"side_effect": install_release}),
                ("run_command", {"side_effect": command}),
                ("observe_runtime", {"side_effect": runtime}),
                ("validate_backup_prerequisites", {}), ("retain_source_manifest", {}), ("durable_stage", {}),
                ("verify_backup", {"return_value": {"backupSetId": "backup"}}),
                ("database_fingerprint", {"side_effect": lambda *_args, **_options: (
                    "target-db" if phase[0] == "services stopped" else "source-db")}),
                ("restore_verified_restart_policy", {"side_effect": runtime})):
            self.enter(name, **options)
        deploy.development_candidate.verify_candidate(target.candidate_directory)  # materialization, in main()
        result = deploy.update(str(self.root), str(directory), str(self.root.parent / "backup"),
                               str(self.root.parent / "identity"), input_stream=io.StringIO("yes\n"),
                               output_stream=io.StringIO(), verified_target=target)
        self.assertEqual(result["result"], "SUCCEEDED")
        return calls

    def test_one_update_checks_each_signature_once_per_phase_and_none_while_stopped(self):
        with patch.dict(os.environ, {deploy.development_candidate.SIGNATURE_SESSION: "60"}):
            calls = self.signatures_of_one_update()
        self.assertEqual(Counter(phase for phase, _ in calls),
                         {"before confirmation": 10, "after confirmation": 10})
        self.assertEqual(len(set(calls)), 20, "a signature was checked twice in one phase")

    def test_without_an_installation_session_every_check_is_repeated_as_before(self):
        with patch.dict(os.environ):
            os.environ.pop(deploy.development_candidate.SIGNATURE_SESSION, None)
            calls = self.signatures_of_one_update()
        self.assertEqual(Counter(phase for phase, _ in calls),
                         {"before confirmation": 25, "after confirmation": 30, "services stopped": 10})
        self.assertEqual(len({subject for _, subject in calls}), 10)


class ControlBootstrapTest(Fixture):
    def setUp(self):
        super().setUp()
        self.bundle = self.root.parent / "legacy"
        self.bundle.mkdir()
        for name in ("compose.yaml", "bootstrap.sh", "keycloak-secrets.sh", "postgres-init.sh", "compose.sh"):
            for directory in (self.bundle, self.root):
                (directory / name).write_text(f"legacy {name}\n")

    def install(self, response):
        return deploy.install_legacy_controls(
            self.root, {}, self.bundle, io.StringIO(response), io.StringIO(),
        )

    def test_declined_bootstrap_does_not_replace_controls(self):
        before = (self.root / "compose.sh").read_bytes()
        self.enter("check_legacy_installation")
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "declined"):
            self.install("no\n")
        self.assertEqual((self.root / "compose.sh").read_bytes(), before)
        self.assertFalse((self.root / "maintenance.py").exists())

    def test_bootstrap_refuses_unrecognized_installation_files(self):
        self.enter("check_installation", return_value={})
        self.enter("release_images", return_value={})
        runtime = self.enter("observe_runtime")
        (self.root / "compose.sh").write_text("unrecognized control")
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "controls are unknown"):
            self.install("yes\n")
        runtime.assert_not_called()
        self.assertFalse((self.root / "maintenance.py").exists())

    def test_bootstrap_blocks_running_services(self):
        self.enter("check_installation", return_value={})
        self.enter("release_images", return_value={})
        check = self.enter("observe_runtime", side_effect=deploy.DeploymentBlocked("must be observed stopped"))
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "observed stopped"):
            self.install("yes\n")
        check.assert_called_once_with(self.root, {}, stopped=True)
        self.assertFalse((self.root / "maintenance.py").exists())

    def test_confirmed_bootstrap_installs_shared_controls_without_starting_services(self):
        self.enter("check_installation", return_value={})
        self.enter("release_images", return_value={})
        check = self.enter("observe_runtime")
        self.enter("assert_no_legacy_backup_process")
        self.enterContext(patch.object(deploy.maintenance, "is_deployment_manager", return_value=True))
        result = self.install("yes\n")
        self.assertEqual(result["result"], "CONTROLS_INSTALLED")
        self.assertEqual(tuple(result["controls"]), deploy.CONTROL_FILES)
        self.assertTrue(all(call.kwargs == {"stopped": True} for call in check.call_args_list))
        for name in deploy.CONTROL_FILES:
            self.assertEqual((self.root / name).read_bytes(), Path(deploy.__file__).with_name(name).read_bytes())


class DeploymentFailureTest(Fixture):
    def setUp(self):
        super().setUp()
        self.target = self.root.parent / "target"
        self.target.mkdir()
        (self.target / "release-manifest.json").write_text("{}")
        self.digest = hashlib.sha256(b"{}").hexdigest()
        keys = (
            "core", "ai-engine", "frontend", "mcpSha256", "standaloneSha256",
            "postgresImageSha256", "keycloakImageSha256",
        )
        self.identities = [
            {"manifestSha256": digest, "releaseVersion": version, "components": dict.fromkeys(keys, "a" * 64)}
            for digest, version in (("b" * 64, "v1.0.0-rc.1"), (self.digest, "v1.0.0-rc.2"))
        ]
        self.plan = {
            "source": self.identities[0],
            "target": self.identities[1],
            "sourceManifest": {},
            "installationId": self.project,
            "compatibilityPair": {"migration": {"targetFingerprint": "expected"}},
            "protectedConfiguration": {},
            "configured": {},
            "verifiedTarget": deploy.VerifiedTarget(
                "STABLE", {}, b"{}", self.digest, None, None, None, None,
            ),
            "operations": {"operationsManifestSha256": "9" * 64},
            "targetPolicy": None,
        }
        self.rows = {name: {"ID": name, "RestartPolicy": "no"} for name in deploy.SERVICES}
        self.created = {name: {"ID": f"{index:064x}", "State": "created", "RestartPolicy": "no",
                               "Image": f"fixture-{name}"}
                         for index, name in enumerate(deploy.SERVICES, start=1)}
        self.selector = self.root / ".active-release"
        self.fd = deploy.maintenance.acquire(self.root)
        self.addCleanup(os.close, self.fd)
        self.commands = []
        self.enter("retain_source_manifest")
        self.enter("protected_configuration", return_value={})
        installed = self.root / "releases" / self.digest
        installed.mkdir(parents=True)
        (installed / "release-manifest.json").write_text("{}")
        self.enter("install_release")
        self.enter("release_images", return_value={"core": "image-core", "frontend": "image-frontend"})
        self.enter("observe_runtime", side_effect=[self.rows, self.rows, self.rows, self.rows, self.created])
        self.enter("compose_status", return_value=self.rows)
        self.enter("wait_source_healthy")
        self.backup = self.enter("verify_backup", return_value={"backupSetId": "a" * 36})
        self.observed = self.enter("observe_target", return_value=self.created)
        self.fingerprint = self.enter("database_fingerprint", return_value="expected")
        self.send = self.enter("run_command", side_effect=self.run_command)

    def run_command(self, command, **kwargs):
        self.commands.append(command[1:3])
        record = deploy.maintenance.read_record(self.root)
        if command[1] in {"create", "up"}:
            self.assertEqual(record["migration"], "POSSIBLE")
            self.assertEqual(record["backupSetId"], "a" * 36)
            self.assertEqual(self.selector.read_text().strip(), self.digest)
            self.assertEqual(kwargs["pass_fds"], (self.fd,))
        if command[:2] == ["docker", "update"]:
            self.assertEqual((record["outcome"], record["migration"], record["lastProvenStage"]),
                             ("SUCCEEDED", "SUCCEEDED", "DEPLOYMENT_VERIFIED"))
            self.assertEqual(kwargs["pass_fds"], (self.fd,))
            for row in self.created.values():
                if row["ID"] in command[4:]:
                    row["RestartPolicy"] = "unless-stopped"
        return ""

    def execute(self, **kwargs):
        return deploy.deploy_under_lock(
            self.root, self.target, self.root.parent / "backup", self.root.parent / "identity",
            self.plan, self.fd, **kwargs,
        )

    def test_one_time_source_transition_consumes_exact_permit_in_operation_journal(self):
        candidate_id = "sha256:" + "c" * 64
        source_manifest_bytes = b"verified stable predecessor manifest"
        source_digest = hashlib.sha256(source_manifest_bytes).hexdigest()
        source_release_dir = self.root / "releases" / source_digest
        source_release_dir.mkdir(parents=True)
        (source_release_dir / "release-manifest.json").write_bytes(source_manifest_bytes)
        candidate_directory = self.root / "candidate-source"
        candidate_directory.mkdir()
        evidence = {"schemaVersion": 1, "candidateManifestSha256": candidate_id,
                    "attestations": []}
        artifact_digests = {
            "core": "1" * 64, "ai-engine": "2" * 64, "frontend": "3" * 64,
        }
        candidate_manifest = {
            "payload": {"digest": "sha256:" + "d" * 64},
            "compatibility": {"predecessorManifestSha256": "sha256:" + source_digest},
            "artifacts": {
                name: {
                    "digest": "sha256:" + digest,
                    "reference": f"ghcr.io/hopeful117/devlog-ai-development-{name}@sha256:{digest}",
                }
                for name, digest in artifact_digests.items()
            },
        }
        target_manifest = {
            "manifestSchemaVersion": 3,
            "releaseVersion": "v1.0.0-rc.2",
            "source": {"sha": "e" * 40},
            "artifacts": {
                "images": {
                    name: f"ghcr.io/hopeful117/devlog-ai-release-{name}@sha256:{digest}"
                    for name, digest in artifact_digests.items()
                },
                "mcp": {"sha256": "4" * 64},
                "standalone": {"sha256": "5" * 64},
                "infrastructure": {},
            },
            "infrastructure": {"images": {
                "postgres": {"image": "pgvector/pg17@sha256:" + "6" * 64},
                "keycloak": {"image": "quay.io/keycloak/keycloak:26.0@sha256:" + "7" * 64},
            }},
            "upgradeCompatibility": {"pairs": [{
                "source": {"manifestSha256": source_digest},
            }]},
        }
        raw = json.dumps(target_manifest, sort_keys=True).encode()
        self.digest = hashlib.sha256(raw).hexdigest()
        target_path = self.target / "release-manifest.json"
        target_path.write_bytes(raw)
        verified = deploy.VerifiedTarget(
            "DEVELOPMENT", target_manifest, raw, self.digest, candidate_id,
            candidate_directory, candidate_manifest["payload"]["digest"], evidence,
            {
                "source": {"revision": "e" * 40},
                "compatibility": {"evidenceSha256": "f" * 64},
            },
        )
        self.plan["verifiedTarget"] = verified
        self.plan["source"] = {**self.plan["source"], "manifestSha256": source_digest}
        self.plan["targetChannel"] = "DEVELOPMENT"
        self.plan["targetPolicy"] = {"scope": "ONE_TIME_SOURCE_UPDATE"}
        self.plan["operations"] = {"operationsManifestSha256": "9" * 64}
        self.plan["target"] = deploy.identity_for_target(
            verified, self.plan["operations"], self.plan["targetPolicy"],
        )
        self.plan["target"]["releaseVersion"] = target_manifest["releaseVersion"]
        self.plan["target"]["components"].update({
            "core": artifact_digests["core"],
            "ai-engine": artifact_digests["ai-engine"],
            "frontend": artifact_digests["frontend"],
        })
        def retain_release(root, target_dir, _manifest, digest, _verified_target=None):
            release_dir = root / "releases" / digest
            release_dir.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(target_dir / "release-manifest.json",
                            release_dir / "release-manifest.json")
        self.enter("install_release", side_effect=retain_release)
        with patch.object(
            deploy.development_candidate, "verify_candidate",
            return_value=(candidate_manifest, candidate_id),
        ), patch.object(
            deploy.operations, "classify",
            return_value=type("SelectedOperations", (), {
                "as_dict": lambda _self: self.plan["operations"],
            })(),
        ):
            result = self.execute(source_update_confirmation_sha256="9" * 64)
        record = deploy.maintenance.read_record(self.root)
        self.assertEqual(record["target"], self.plan["target"])
        self.assertEqual(record["lastProvenStage"], "VERIFIED")
        self.assertEqual(record["sourceUpdatePermit"]["state"], "CONSUMED")
        self.assertEqual(
            record["sourceUpdatePermit"]["permitSha256"],
            record["target"]["distribution"]["sourceUpdatePermitSha256"],
        )
        self.assertFalse((self.root / deploy.DEVELOPMENT_POLICY).exists())
        self.assertEqual(result["targetLifecycle"]["verified"], self.plan["target"])
        marker = json.loads((self.root / ".active-development-target.json").read_text())
        self.assertEqual(marker["candidateManifestSha256"], "c" * 64)
        self.assertEqual(marker["releaseManifestSha256"], self.digest)
        self.assertEqual(marker["installationScope"], "ONE_TIME_SOURCE_UPDATE")
        raw = (self.root / ".source-update-receipt.json").read_bytes()
        self.assertEqual(recovery.transition_receipt(raw, self.project, marker), record)
        with self.assertRaises(recovery.RecoveryError):
            recovery.transition_receipt(raw, "devlog-aaaaaaaaaaaaaaaa", marker)
        for field in ("candidateManifestSha256", "releaseManifestSha256", "operationsManifestSha256"):
            with self.subTest(field=field), self.assertRaises(recovery.RecoveryError):
                recovery.transition_receipt(raw, self.project, {**marker, field: "8" * 64})
        permit = record["sourceUpdatePermit"]
        permit["state"] = "ISSUED"
        permit["permitSha256"] = deploy.source_update_permit_digest(permit)
        record["target"]["distribution"]["sourceUpdatePermitSha256"] = permit["permitSha256"]
        unconsumed = (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode()
        with self.assertRaises(recovery.RecoveryError):
            recovery.transition_receipt(unconsumed, self.project, marker)

    def assert_no_recovery_or_retry(self):
        self.assertNotIn(["start", "core"], self.commands)
        self.assertEqual(sum(command[0] == "up" for command in self.commands), 1)
        self.assertFalse(any(command[0] in {"down", "restore"} for command in self.commands))

    def test_backup_failure_prevents_activation_and_only_starts_original_containers(self):
        self.backup.side_effect = deploy.DeploymentBlocked("backup failed")
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "backup failed"):
            self.execute()
        self.assertFalse(self.selector.exists())
        self.assertTrue(all(command[0] != "up" for command in self.commands))
        self.assertEqual([cmd[1] for cmd in self.commands if cmd[0] == "start"], list(deploy.SERVICES))
        record = deploy.maintenance.read_record(self.root)
        self.assertEqual((record["migration"], record["outcome"]), ("NOT_ATTEMPTED", "FAILED_PRE_MIGRATION"))

    STAGES_BEFORE_MIGRATION = ("CONFIRMED", "QUIESCING", "WRITERS_STOPPED", "BACKUP_VERIFIED", "STAGING_TARGET",
                               "TARGET_STAGED", "TARGET_IMAGES_READY")

    def stop_at(self, name, error):
        """The stage is recorded, then the update fails or is killed."""
        stage = deploy.durable_stage

        def stopped(root, record, current):
            stage(root, record, current)
            if current == name:
                raise error

        return patch.object(deploy, "durable_stage", side_effect=stopped)

    def fresh_attempt(self):
        self.commands.clear()
        self.selector.unlink(missing_ok=True)
        deploy.observe_runtime.side_effect = [self.rows, self.rows, self.rows, self.rows, self.created]

    def test_a_failure_at_each_stage_before_migration_keeps_the_source_active_and_allows_another_attempt(self):
        for name in self.STAGES_BEFORE_MIGRATION:
            with self.subTest(stage=name):
                self.fresh_attempt()
                with self.stop_at(name, deploy.DeploymentBlocked("injected")), \
                        self.assertRaisesRegex(deploy.DeploymentBlocked, "injected"):
                    self.execute()
                record = deploy.maintenance.read_record(self.root)
                self.assertEqual(record["outcome"], "FAILED_PRE_MIGRATION")
                self.assertEqual(deploy.active_release_identity(record), self.identities[0])
                deploy.assert_no_pending_operation(self.root)
        self.fresh_attempt()
        self.assertEqual(self.execute()["result"], "SUCCEEDED")
        self.assertEqual(deploy.active_release_identity(deploy.maintenance.read_record(self.root)), self.identities[1])

    def test_a_failed_or_interrupted_download_stops_and_records_nothing(self):
        for error in (deploy.DeploymentBlocked("registry unavailable"), KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__):
                self.fresh_attempt()

                def command(argv, **kwargs):
                    self.commands.append(argv[1:3])
                    if argv[1] == "pull":
                        raise error
                    raise deploy.DeploymentBlocked("no such image")

                self.send.side_effect = command
                with self.assertRaises(type(error)):
                    self.execute()
                self.assertEqual(self.commands, [["image", "inspect"], ["pull", "--quiet"]])
                self.assertIsNone(deploy.maintenance.read_record(self.root))

    def test_only_missing_images_are_downloaded_and_no_registry_is_contacted_once_stopped(self):
        present = {"image-frontend"}
        sequence = []

        def command(argv, **kwargs):
            sequence.append(argv[1:])
            if argv[1:3] == ["image", "inspect"] and argv[-1] not in present:
                raise deploy.DeploymentBlocked("no such image")
            if argv[1] == "pull":
                present.add(argv[-1])
            return self.run_command(argv, **kwargs)

        self.send.side_effect = command
        self.execute()
        pulls = [argv for argv in sequence if argv[0] == "pull"]
        self.assertEqual(pulls, [["pull", "--quiet", "--platform", "linux/amd64", "image-core"]])
        self.assertLess(sequence.index(pulls[0]), min(i for i, argv in enumerate(sequence) if argv[0] == "stop"))

    def test_space_is_checked_again_after_the_download(self):
        with patch.object(deploy.shutil, "disk_usage", return_value=SimpleNamespace(free=1)), \
                self.assertRaisesRegex(deploy.DeploymentBlocked, "5 GiB"):
            self.execute()
        self.assertIsNone(deploy.maintenance.read_record(self.root))

    def test_reconcile_names_the_command_only_while_it_applies(self):
        self.prepare_abandon()
        self.killed()
        self.enter("database_fingerprint", return_value="expected")
        with patch.object(deploy.maintenance, "acquire_observation_lock", side_effect=lambda _root: os.dup(self.fd)):
            self.assertEqual(deploy.reconcile(str(self.root))["nextCommand"], "abandon-update")
            self.abandon()
            self.assertIsNone(deploy.reconcile(str(self.root))["nextCommand"])

    def abandon(self, answer="yes\n"):
        # The command takes the lock itself, as a new process does after the update was killed.
        with patch.object(deploy, "acquire_lock", side_effect=lambda _root: os.dup(self.fd)):
            return deploy.abandon_update(str(self.root), input_stream=io.StringIO(answer), output_stream=io.StringIO())

    def prepare_abandon(self):
        self.source_manifest = {"upgradeCompatibility": {"pairs": [{"migration": {"targetFingerprint": "expected"}}]}}
        self.enter("check_installation", return_value={})
        self.enter("require_selected_operations", return_value={})
        self.enter("target_from_operation_record", side_effect=lambda _root, identity: (
            self.assertEqual(identity, self.identities[0]), (self.source_manifest, None))[1])
        self.observed.return_value = self.rows

    def test_an_update_killed_at_each_stage_before_migration_can_be_abandoned_then_started_again(self):
        self.prepare_abandon()
        for name in self.STAGES_BEFORE_MIGRATION:
            with self.subTest(stage=name):
                self.fresh_attempt()
                with self.stop_at(name, KeyboardInterrupt()), self.assertRaises(KeyboardInterrupt):
                    self.execute()
                with self.assertRaisesRegex(deploy.maintenance.MaintenanceError, "abandon-update closes it"):
                    deploy.maintenance.assert_available(self.root, self.fd)
                self.commands.clear()
                result = self.abandon()
                self.assertEqual((result["result"], result["migrationFingerprint"]), ("UPDATE_ABANDONED", "VERIFIED"))
                self.assertEqual(self.commands, [["start", service] for service in deploy.SERVICES])
                record = deploy.maintenance.read_record(self.root)
                self.assertEqual(record["outcome"], "FAILED_PRE_MIGRATION")
                self.assertEqual(deploy.active_release_identity(record), self.identities[0])
        self.fresh_attempt()
        self.observed.return_value = self.created
        self.assertEqual(self.execute()["result"], "SUCCEEDED")

    def killed(self):
        self.fresh_attempt()
        with self.stop_at("WRITERS_STOPPED", KeyboardInterrupt()), self.assertRaises(KeyboardInterrupt):
            self.execute()
        self.commands.clear()

    def test_an_interrupted_abandonment_is_resumed_by_the_same_command(self):
        self.prepare_abandon()
        self.killed()

        def interrupt(argv, **kwargs):
            self.run_command(argv, **kwargs)
            if argv[1:] == ["start", "core"]:
                raise KeyboardInterrupt

        self.send.side_effect = interrupt
        with self.assertRaises(KeyboardInterrupt):
            self.abandon()
        record = deploy.maintenance.read_record(self.root)
        self.assertEqual((record["outcome"], record["lastProvenStage"]), ("IN_PROGRESS", "RESTORING_SOURCE"))
        self.send.side_effect = self.run_command
        self.assertEqual(self.abandon()["result"], "UPDATE_ABANDONED")
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "no open update"):
            self.abandon()

    def test_abandonment_changes_nothing_when_it_is_refused(self):
        self.prepare_abandon()
        self.killed()
        before = deploy.maintenance.read_record(self.root)
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "kept the update open"):
            self.abandon("\n")
        self.observed.side_effect = deploy.DeploymentBlocked("active release selector does not name")
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "selector does not name"):
            self.abandon()
        self.observed.side_effect = None
        self.assertEqual((deploy.maintenance.read_record(self.root), self.commands), (before, []))
        for outcome, migration, stage in (("IN_PROGRESS", "POSSIBLE", "MIGRATION_POSSIBLE"),
                                          ("UNKNOWN", "UNKNOWN", "TARGET_STARTED")):
            with self.subTest(migration=migration):
                record = {**before, "outcome": outcome, "migration": migration, "lastProvenStage": stage}
                deploy.maintenance.write_record(self.root, record)
                with self.assertRaisesRegex(deploy.DeploymentBlocked, "may have started its migration"):
                    self.abandon()
                self.assertEqual((deploy.maintenance.read_record(self.root), self.commands), (record, []))

    def test_abandonment_is_not_recorded_when_the_original_state_is_not_proven(self):
        self.prepare_abandon()
        self.killed()
        self.fingerprint.return_value = "another state"
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "fingerprint"):
            self.abandon()
        self.fingerprint.return_value = "expected"
        self.observed.side_effect = [self.rows, self.created]
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "containers changed"):
            self.abandon()
        self.assertEqual(deploy.maintenance.read_record(self.root)["outcome"], "IN_PROGRESS")

    def test_a_running_update_cannot_be_abandoned(self):
        self.prepare_abandon()
        with self.assertRaisesRegex((deploy.DeploymentBlocked, deploy.maintenance.MaintenanceError), "busy|running|lock"):
            deploy.abandon_update(str(self.root), input_stream=io.StringIO("yes\n"), output_stream=io.StringIO())

    def test_interruption_before_migration_leaves_unresolved_record_and_does_not_start(self):
        self.backup.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.execute()
        self.assertFalse(self.selector.exists())
        self.assertFalse(any(command[0] in {"up", "start"} for command in self.commands))
        record = deploy.maintenance.read_record(self.root)
        self.assertEqual((record["migration"], record["lastProvenStage"]), ("NOT_ATTEMPTED", "WRITERS_STOPPED"))
        with self.assertRaisesRegex(deploy.maintenance.MaintenanceError, "requires read-only reconciliation"):
            deploy.maintenance.assert_available(self.root, self.fd)

    def test_interruption_during_migration_preserves_durable_marker(self):
        def interrupt(command, **kwargs):
            self.run_command(command, **kwargs)
            if command[1] == "up":
                raise KeyboardInterrupt
        self.send.side_effect = interrupt
        with self.assertRaises(KeyboardInterrupt):
            self.execute()
        self.assert_no_recovery_or_retry()
        record = deploy.maintenance.read_record(self.root)
        self.assertEqual((record["migration"], record["lastProvenStage"]), ("POSSIBLE", "TARGET_CREATED"))

    def test_reused_container_with_restart_policy_blocks_any_target_start(self):
        self.created["core"] = {"ID": "core", "State": "created", "RestartPolicy": "unless-stopped"}
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "target activation is unresolved"):
            self.execute()
        self.assertNotIn(["up", "-d"], self.commands)

    def test_health_failure_before_restart_restoration_does_not_report_operational_success(self):
        self.observed.side_effect = [self.created, deploy.DeploymentBlocked("target health failed")]
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "restart policy incomplete"):
            self.execute()
        self.assert_no_recovery_or_retry()
        record = deploy.maintenance.read_record(self.root)
        self.assertEqual((record["migration"], record["outcome"]), ("SUCCEEDED", "SUCCEEDED"))
        self.assertEqual(record["lastProvenStage"], "DEPLOYMENT_VERIFIED")

    def test_interruption_before_durable_deployment_proof_enables_no_restart_policy(self):
        write = deploy.maintenance.write_record

        def interrupt(root, record):
            if record["lastProvenStage"] == "DEPLOYMENT_VERIFIED":
                raise KeyboardInterrupt
            write(root, record)

        with patch.object(deploy.maintenance, "write_record", side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.execute()
        self.assertEqual(deploy.maintenance.read_record(self.root)["outcome"], "IN_PROGRESS")
        self.assertTrue(all(row["RestartPolicy"] == "no" for row in self.created.values()))
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "requires a verified successful deployment"):
            deploy.restore_verified_restart_policy(self.root, {}, self.fd, healthy=False)

    def test_interruption_mid_policy_update_is_repeatable_without_redeployment(self):
        def interrupt(command, **kwargs):
            if command[:2] == ["docker", "update"]:
                self.run_command(command[:5], **kwargs)
                raise KeyboardInterrupt
            return self.run_command(command, **kwargs)

        self.send.side_effect = interrupt
        with self.assertRaises(KeyboardInterrupt):
            self.execute()
        record = deploy.maintenance.read_record(self.root)
        self.assertEqual((record["outcome"], record["lastProvenStage"]),
                         ("SUCCEEDED", "DEPLOYMENT_VERIFIED"))
        self.assertEqual(sum(row["RestartPolicy"] == "unless-stopped" for row in self.created.values()), 1)
        with self.assertRaisesRegex(deploy.maintenance.MaintenanceError, "restore-restart-policy"):
            deploy.maintenance.assert_available(self.root, self.fd)
        original_id = self.created["core"]["ID"]
        self.created["core"]["ID"] = "f" * 64
        before = list(self.commands)
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "no longer matches"):
            deploy.restore_verified_restart_policy(self.root, {}, self.fd, healthy=False)
        self.assertEqual(self.commands, before)
        self.created["core"]["ID"] = original_id
        self.send.side_effect = self.run_command
        deploy.restore_verified_restart_policy(self.root, {}, self.fd, healthy=False)
        self.assertEqual(deploy.maintenance.read_record(self.root)["lastProvenStage"], "VERIFIED")
        self.assert_no_recovery_or_retry()

    def test_interruption_after_policy_changes_retries_only_the_terminal_record(self):
        stage = deploy.durable_stage

        def interrupt(root, record, name):
            if name == "VERIFIED":
                raise KeyboardInterrupt
            stage(root, record, name)

        with patch.object(deploy, "durable_stage", side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.execute()
        self.assertEqual(deploy.maintenance.read_record(self.root)["lastProvenStage"], "DEPLOYMENT_VERIFIED")
        before = list(self.commands)
        for _ in range(2):
            deploy.restore_verified_restart_policy(self.root, {}, self.fd, healthy=False)
        self.assertEqual(self.commands, before)
        self.assertEqual(deploy.maintenance.read_record(self.root)["lastProvenStage"], "VERIFIED")

    def test_migration_mismatch_stops_target_and_preserves_backup_identity(self):
        self.fingerprint.return_value = "wrong"
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "target activation is unresolved"):
            self.execute()
        self.assert_no_recovery_or_retry()
        self.assertIn(["stop"], self.commands)
        record = deploy.maintenance.read_record(self.root)
        self.assertEqual((record["migration"], record["outcome"]), ("UNKNOWN", "UNKNOWN"))
        self.assertEqual(record["backupSetId"], "a" * 36)


class PreflightRefusalTest(Fixture):
    def test_compose_project_mismatch_is_rejected_before_observing_services(self):
        with patch.dict(os.environ, {"DEVLOG_COMPOSE_PROJECT": "another-project"}):
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "does not match"):
                deploy.check_installation(self.root)

    def test_compose_cli_cannot_redirect_a_mutating_operation_to_another_project(self):
        wrapper = Path(deploy.__file__).with_name("compose.sh")
        for args in (["--project-name", "another"], ["-panother"], ["--file=other.yml"]):
            with self.subTest(args=args):
                result = subprocess.run(["bash", str(wrapper), "up", *args], capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"project and files are selected by this installation", result.stderr)

    def test_empty_compatibility_contract_does_not_read_or_mutate_runtime(self):
        self.enter("check_installation", return_value={})
        self.enter("require_selected_operations", return_value={})
        self.enter("component_refs", return_value={})
        (self.root / "release-manifest.json").write_text("{}\n")
        command = self.enter("run_command")
        self.enter("verify_manifest_with_release_tool", return_value={
            "manifestSchemaVersion": 3, "upgradeCompatibility": {"schemaVersion": 1, "pairs": []},
        })
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "no unique exact"):
            deploy.preflight(str(self.root), str(self.root))
        command.assert_not_called()
        self.assertFalse((self.root / deploy.maintenance.RECORD_NAME).exists())
        self.assertFalse((self.root / deploy.maintenance.LOCK_NAME).exists())

    def test_flyway_failed_row_cannot_be_a_supported_fingerprint(self):
        self.enterContext(patch.object(deploy.subprocess, "run", side_effect=[
            subprocess.CompletedProcess([], 0, stdout=b"1:123:true\n2:456:false\n"),
            subprocess.CompletedProcess([], 0, stdout=b"{}"),
        ]))
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "unsuccessful"):
            deploy.database_fingerprint(self.root)

    def test_restricted_observer_has_no_compose_or_shell_fallback(self):
        ids = {"postgres": "1" * 64, "ai-engine": "2" * 64}
        with patch.object(deploy.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)) as run:
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "unavailable"):
                deploy._read_fingerprint(self.root, ids)
        postgres, ai = [call.args[0] for call in run.call_args_list]
        self.assertEqual(postgres[:4], ["docker", "exec", ids["postgres"], "psql"])
        self.assertTrue(postgres[-1].startswith("SELECT "))
        self.assertNotIn(";", postgres[-1])
        self.assertEqual(ai, ["docker", "exec", ids["ai-engine"], "python", "-I", "-B", "-c",
                              deploy.schema_contract.OBSERVER_SOURCE, "/data"])

    def test_unknown_health_and_wrong_compose_project_are_not_runtime_evidence(self):
        image = "fixture@sha256:" + "a" * 64
        self.enter("release_images", return_value={"core": image})
        command = self.enter("run_command")
        status = self.enter("compose_status")
        for project, health, message in (
            ("another-project", "healthy", "container project"),
            (self.project, "unknown", "observed healthy"),
        ):
            with self.subTest(project=project, health=health):
                status.return_value = {"core": {
                    "ID": "a" * 12, "Image": image, "Project": project,
                    "State": "running", "Health": health,
                }}
                with self.assertRaisesRegex(deploy.DeploymentBlocked, message):
                    deploy.observe_runtime(self.root, {})
        command.assert_not_called()

    def test_symlinked_secret_directory_is_rejected(self):
        outside = self.root.parent / "other-secrets"
        outside.mkdir()
        (self.root / "secrets").symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "secret directory.*unsafe"):
            deploy.check_installation(self.root)


class ReleasedRuntimeTest(Fixture):
    runtime = "dlrestore-0123456789abcdef"

    def setUp(self):
        super().setUp()
        self.run_process = subprocess.run
        self.marker = self.root / runtime_identity.RECEIPT_FILE
        self.project_file = self.root / runtime_identity.PROJECT_FILE
        self.project_file.write_text(self.runtime + "\n")
        self.project_file.chmod(0o600)
        self.rows = [
            {"Name": f"{self.runtime}_{volume}", "Driver": "local", "CreatedAt": "2026-12-12T12:00:00Z",
             "Mountpoint": f"/docker/volumes/{self.runtime}_{volume}/_data",
             "Labels": {"com.docker.compose.project": self.runtime, "com.docker.compose.volume": volume}}
            for volume in runtime_identity.VOLUMES
        ]
        self.docker = self.enterContext(patch.object(runtime_identity.subprocess, "run",
                                                    side_effect=self.inspect_volumes))
        self.record = {
            "version": 1, "operationId": "12345678-1234-1234-1234-123456789abc",
            "installationId": self.project, "project": self.runtime,
            "destinationSha256": runtime_identity.destination_digest(self.root),
            "releaseManifestSha256": "a" * 64,
            "volumeIdentities": runtime_identity.volume_inventory(self.runtime),
        }
        self.write_receipt(self.record)
        (self.root / "secrets").mkdir()
        self.enter("validate_secret_files")

    def inspect_volumes(self, args, **_kwargs):
        self.assertEqual(args, ["docker", "volume", "inspect", *(row["Name"] for row in self.rows)])
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(self.rows).encode())

    def write_receipt(self, record):
        self.marker.write_text(json.dumps(record))
        self.marker.chmod(0o600)

    def test_updater_preflight_resolves_runtime_mounts_and_rejects_source_project_override(self):
        image = "fixture@sha256:" + "a" * 64
        self.enter("release_images", return_value={"postgres": image})
        status = self.enter("compose_status", return_value={"postgres": {
            "ID": "a" * 12, "Image": image, "Project": self.runtime, "State": "running", "Health": "healthy",
        }})
        destination = deploy.VOLUME_MOUNTS["postgres"][1]
        local_id = "sha256:" + "b" * 64
        command = self.enter("run_command", side_effect=[
            json.dumps([local_id, [{"Name": f"{self.runtime}_postgres-data", "Type": "volume",
                                    "Destination": destination}], "unless-stopped",
                        str(self.root), str(self.root / ".env")]),
            local_id,
            json.dumps(self.rows[0]["Labels"]),
        ])
        self.assertEqual(deploy.check_installation(self.root)["INSTALL_ROOT"], str(self.root))
        self.assertEqual(deploy.observe_runtime(self.root, {})["postgres"]["RestartPolicy"], "unless-stopped")
        self.assertEqual(command.call_args.args[0][-1], f"{self.runtime}_postgres-data")
        status.return_value["postgres"]["Project"] = self.project
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "container project"):
            deploy.observe_runtime(self.root, {})
        with patch.dict(os.environ, {"DEVLOG_COMPOSE_PROJECT": self.project}):
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "does not match"):
                deploy.check_installation(self.root)

    def test_runtime_identity_rejects_a_rehearsal_tag_in_place_of_the_pinned_image_reference(self):
        expected = {
            "core": "ghcr.io/hopeful117/devlog-ai-release-core@sha256:" + "a" * 64,
            "ai-engine": "ghcr.io/hopeful117/devlog-ai-release-ai-engine@sha256:" + "b" * 64,
            "frontend": "ghcr.io/hopeful117/devlog-ai-release-frontend@sha256:" + "c" * 64,
        }
        rows = {
            service: {
                "Project": self.project,
                "Service": service,
                "Image": f"ghcr.io/hopeful117/devlog-ai-development-{service}:run-123-1",
                "ID": "d" * 64,
            }
            for service in expected
        }
        with patch.object(deploy, "compose_status", return_value=rows), \
                patch.object(deploy.maintenance, "runtime_project", return_value=self.project), \
                patch.object(deploy, "release_images", return_value=expected):
            with self.assertRaisesRegex(
                deploy.DeploymentBlocked,
                "container project or image does not match the verified installation",
            ):
                deploy.observe_runtime(self.root, {})

    def test_new_release_does_not_change_runtime_or_backup_installation_identity(self):
        (self.root / ".active-release").write_text("b" * 64 + "\n")
        self.assertEqual(deploy.maintenance.runtime_project(self.root, verify_volumes=True), self.runtime)
        self.assertEqual(recovery.backup_compose_project(self.root, self.project), self.runtime)
        self.assertEqual(deploy.reconcile(str(self.root)), {
            "result": "NO_PENDING_OPERATION", "installationId": self.project, "composeProject": self.runtime,
        })

    def test_replaced_volume_is_rejected_even_with_the_original_name_and_labels(self):
        self.rows[0]["CreatedAt"] = "2026-12-12T13:00:00Z"
        with self.assertRaisesRegex(deploy.maintenance.MaintenanceError, "runtime identity"):
            deploy.maintenance.runtime_project(self.root, verify_volumes=True)
        with self.assertRaisesRegex(recovery.RecoveryError, "differ"):
            recovery.backup_compose_project(self.root, self.project)

    def test_pending_or_conflicting_binding_never_grants_lifecycle_access(self):
        for record in (
            {"operationId": self.record["operationId"], "project": self.runtime, "source": "/retained-source"},
            dict(self.record, installationId="devlog-1111111111111111"),
            dict(self.record, destinationSha256="b" * 64),
        ):
            with self.subTest(record=record), self.assertRaises(deploy.maintenance.MaintenanceError):
                self.write_receipt(record)
                deploy.check_installation(self.root)

    def test_identity_checks_use_runtime_postgres_and_preserve_application_identity(self):
        identity = deploy.installation_identity
        self.enter("require_selected_operations")
        postgres = self.enterContext(patch.object(identity, "postgres_container", return_value="pg-test"))
        match = self.enterContext(patch.object(identity, "verify_container_identity"))
        self.enterContext(patch.object(identity, "read_bootstrap_password"))
        self.enterContext(patch.object(identity, "psql_runner"))
        check = self.enterContext(patch.object(identity, "plan", return_value={"action": "NOOP"}))
        self.assertEqual(deploy.identity_assess(str(self.root))["installationId"], self.project)
        postgres.assert_called_once_with(self.runtime)
        match.assert_called_once_with(self.project, identity.ISSUER, compose_project=self.runtime)
        self.assertEqual(check.call_args.args[1], self.project)

    def test_owner_selection_reads_from_released_runtime(self):
        identity = deploy.installation_identity
        postgres = self.enterContext(patch.object(identity, "postgres_container", return_value="pg-test"))
        match = self.enterContext(patch.object(identity, "verify_container_identity"))
        self.enterContext(patch.object(identity, "read_bootstrap_password"))
        self.enterContext(patch.object(identity, "psql_runner"))
        check = self.enterContext(patch.object(identity, "owner_selection_conflicts"))
        identity.main(["owner-selection", str(self.root), self.record["operationId"]])
        postgres.assert_called_once_with(self.runtime)
        match.assert_called_once_with(self.project, identity.ISSUER, compose_project=self.runtime)
        self.assertEqual(check.call_args.args[1], [self.record["operationId"]])

    def test_operations_candidate_must_resolve_the_same_runtime_before_selection(self):
        archive = self.root / "fixture.tar.gz"
        archive.touch()
        manifest = {"files": {}}
        self.enterContext(patch.object(deploy.operations, "extract_archive", return_value=b"{}"))
        self.enterContext(patch.object(deploy.operations, "read_manifest_bytes", return_value=manifest))
        self.enterContext(patch.object(deploy.operations, "classify",
                                       return_value=deploy.operations.State("LEGACY")))
        activate = self.enterContext(patch.object(deploy.operations, "install", return_value={"result": "INSTALLED"}))
        self.enterContext(patch.object(deploy.maintenance, "assert_available"))
        command = self.enter("run_command", return_value=self.project)
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "does not support"):
            deploy.install_operations(str(self.root), str(archive), verify_provenance=lambda *_: None)
        manifest["files"]["runtime_identity.py"] = "a" * 64
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "does not resolve"):
            deploy.install_operations(str(self.root), str(archive), verify_provenance=lambda *_: None)
        activate.assert_not_called()
        command.return_value = self.runtime
        report = deploy.install_operations(str(self.root), str(archive), verify_provenance=lambda *_: None)
        self.assertEqual(report["installationId"], self.project)
        activate.assert_called_once()

    def test_normal_compose_restart_uses_sealed_runtime_without_the_source(self):
        for name in ("compose.sh", "maintenance.py", "runtime_identity.py"):
            shutil.copy2(Path(deploy.__file__).with_name(name), self.root / name)
        (self.root / "compose.sh").chmod(0o700)
        for name in deploy.SECRET_CONTRACT["secrets"]:
            value = "A" * 43 + "=" if name == "devlog-credential-encryption" else "a" * 64
            (self.root / "secrets" / name).write_text(value + "\n")
        (self.root / "compose.yaml").write_text("services: {}\n")
        binary = self.root.parent / "docker"
        binary.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = volume ]; then\n"
            f"  printf '%s\\n' '{json.dumps(self.rows)}'\n"
            "else\n"
            "  printf '%s\\n' \"$DEVLOG_STANDALONE_INSTALLATION_ID\" \"$*\"\n"
            "fi\n"
        )
        binary.chmod(0o700)
        result = self.run_process([str(self.root / "compose.sh"), "restart", "core"], capture_output=True,
                                  env={"PATH": f"{binary.parent}:/usr/bin:/bin"}, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.decode().splitlines()[0], self.project)
        self.assertIn(f"--project-name {self.runtime}", result.stdout.decode())


class IdentityConvergenceTest(Fixture):
    """identity-converge: operator confirmation before any mutation; NOOP needs neither prompt nor backup."""

    SHA = "a" * 64
    INSTALLATION = "devlog-0123456789abcdef"

    def setUp(self):
        super().setUp()
        self.release = self.root / "releases" / self.SHA
        self.release.mkdir(parents=True)
        (self.release / "release-manifest.json").write_text("{}")

    def arrange(self, states):
        remaining = list(states)
        self.enter("check_installation", return_value={})
        self.enter("require_selected_operations", return_value={})
        self.enterContext(patch.object(deploy.maintenance, "canonical_root", return_value=self.root))
        self.enterContext(patch.object(deploy.maintenance, "installation_identity", return_value=self.INSTALLATION))
        self.enterContext(patch.object(deploy.maintenance, "acquire",
                                       side_effect=lambda *a, **k: os.open(os.devnull, os.O_RDONLY)))
        self.enterContext(patch.object(deploy.maintenance, "read_record",
                                       return_value={"outcome": "SUCCEEDED", "target": {"manifestSha256": self.SHA}}))
        self.enter("verify_manifest_with_release_tool", return_value={})
        self.enter("identity_from_manifest", side_effect=lambda manifest, raw: {"manifestSha256": self.SHA})
        self.enter("observe_runtime", return_value={name: {"Image": "img-" + name} for name in deploy.SERVICES})
        identity = deploy.installation_identity
        self.enterContext(patch.object(identity, "postgres_container", return_value="pg"))
        self.enterContext(patch.object(identity, "verify_container_identity", return_value={}))
        self.enterContext(patch.object(identity, "read_bootstrap_password", return_value="pw"))
        self.enterContext(patch.object(identity, "psql_runner", return_value=lambda sql: ""))
        self.enterContext(patch.object(identity, "plan", side_effect=lambda *a: remaining.pop(0)))
        self.enterContext(patch.object(identity, "write_evidence", return_value=Path("evidence.json")))
        self.enterContext(patch.object(identity, "converge", return_value={
            "result": "CONVERGED", "before": states[0], "after": {"observed": {"fields": {"after": True}}}}))
        return {
            "validate": self.enter("validate_backup_prerequisites"),
            "backup": self.enter("verify_backup", return_value={"backupSetId": "b-1"}),
            "converge": identity.converge,
            "evidence": identity.write_evidence,
        }

    @staticmethod
    def state(action, **fields):
        return {"action": action, "observed": {"fields": {"identityTableExists": False, **fields},
                                                "rows": None, "reservation": {"count": 0}}}

    def converge(self, answer):
        return deploy.identity_converge(str(self.root), str(self.root.parent / "b.age"),
                                        str(self.root.parent / "id.txt"),
                                        input_stream=io.StringIO(answer), output_stream=io.StringIO())

    def test_noop_reports_converged_without_prompt_backup_or_mutation(self):
        noop = self.state("NOOP", identityTableExists=True)
        mocks = self.arrange([noop])
        output = io.StringIO()
        result = deploy.identity_converge(str(self.root), str(self.root.parent / "b.age"),
                                          str(self.root.parent / "id.txt"),
                                          input_stream=io.StringIO(""), output_stream=output)
        self.assertEqual(result["result"], "ALREADY_CONVERGED")
        self.assertEqual(output.getvalue(), "")
        mocks["validate"].assert_not_called()
        mocks["backup"].assert_not_called()
        mocks["converge"].assert_not_called()
        mocks["evidence"].assert_called_once()

    def test_confirmed_convergence_shows_identity_then_backs_up_then_converges(self):
        target = self.state("CONVERGE")
        mocks = self.arrange([target, target])
        output = io.StringIO()
        result = deploy.identity_converge(str(self.root), str(self.root.parent / "b.age"),
                                          str(self.root.parent / "id.txt"),
                                          input_stream=io.StringIO("yes\n"), output_stream=output)
        self.assertEqual(result["result"], "CONVERGED")
        self.assertIn(self.INSTALLATION, output.getvalue())
        self.assertIn(deploy.installation_identity.ISSUER, output.getvalue())
        mocks["backup"].assert_called_once()
        mocks["converge"].assert_called_once()
        self.assertEqual(mocks["evidence"].call_args.args[1]["backupSetId"], "b-1")

    def test_decline_changes_nothing(self):
        target = self.state("CONVERGE")
        mocks = self.arrange([target])
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "declined"):
            self.converge("no\n")
        mocks["validate"].assert_not_called()
        mocks["backup"].assert_not_called()
        mocks["converge"].assert_not_called()
        mocks["evidence"].assert_not_called()

    def test_end_of_input_is_a_cancellation(self):
        target = self.state("CONVERGE")
        mocks = self.arrange([target])
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "declined"):
            self.converge("")
        mocks["backup"].assert_not_called()
        mocks["converge"].assert_not_called()

    def test_state_changed_after_confirmation_blocks_before_backup(self):
        before = self.state("CONVERGE")
        drifted = self.state("CONVERGE", identitySchemaExists=True)
        mocks = self.arrange([before, drifted])
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "changed after confirmation"):
            self.converge("yes\n")
        mocks["backup"].assert_not_called()
        mocks["converge"].assert_not_called()

    def test_failed_verified_backup_blocks_convergence(self):
        target = self.state("CONVERGE")
        mocks = self.arrange([target, target])
        mocks["backup"].side_effect = deploy.DeploymentBlocked("verified backup does not match")
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "verified backup"):
            self.converge("yes\n")
        mocks["converge"].assert_not_called()


class RoleHardeningTest(Fixture):
    """harden-roles: operator confirmation before any mutation; a hardened model needs neither prompt nor backup."""

    SHA = "b" * 64
    INSTALLATION = "devlog-0123456789abcdef"
    HARDENED = {
        "database": "devlog_ai", "currentUser": "devlog_bootstrap", "currentUserSuperuser": True,
        "applicationRoleExists": True,
        "applicationRole": {"superuser": False, "createdb": False, "createrole": False, "bypassrls": False},
        "keycloakDatabaseExists": True, "keycloakDatabaseOwner": "keycloak", "publicConnectKeycloak": False,
        "applicationConnectKeycloak": False, "postgresDatabaseOwner": "devlog_bootstrap",
        "applicationOwnedDatabases": None,
    }
    SUPERUSER = dict(HARDENED, applicationRole={"superuser": True, "createdb": True, "createrole": True,
                                                "bypassrls": True},
                     publicConnectKeycloak=True, postgresDatabaseOwner="devlog")

    def setUp(self):
        super().setUp()
        self.release = self.root / "releases" / self.SHA
        self.release.mkdir(parents=True)
        (self.release / "release-manifest.json").write_text("{}")

    def arrange(self, observations):
        remaining = list(observations)
        self.enter("check_installation", return_value={})
        self.enter("require_selected_operations", return_value={})
        self.enterContext(patch.object(deploy.maintenance, "canonical_root", return_value=self.root))
        self.enterContext(patch.object(deploy.maintenance, "installation_identity", return_value=self.INSTALLATION))
        self.enterContext(patch.object(deploy.maintenance, "acquire",
                                       side_effect=lambda *a, **k: os.open(os.devnull, os.O_RDONLY)))
        self.enterContext(patch.object(deploy.maintenance, "read_record",
                                       return_value={"outcome": "SUCCEEDED", "target": {"manifestSha256": self.SHA}}))
        self.enter("verify_manifest_with_release_tool", return_value={})
        self.enter("identity_from_manifest", side_effect=lambda manifest, raw: {"manifestSha256": self.SHA})
        self.enter("observe_runtime", return_value={name: {"Image": "img-" + name} for name in deploy.SERVICES})
        identity = deploy.installation_identity
        self.enterContext(patch.object(identity, "postgres_container", return_value="pg"))
        self.enterContext(patch.object(identity, "verify_container_identity", return_value={}))
        self.enterContext(patch.object(identity, "read_bootstrap_password", return_value="pw"))
        self.enterContext(patch.object(identity, "psql_runner", return_value=lambda sql: ""))
        self.enterContext(patch.object(identity, "assess_roles",
                                       side_effect=lambda run_sql: {"fields": remaining.pop(0)}))
        self.enterContext(patch.object(identity, "write_evidence", return_value=Path("evidence.json")))
        self.enterContext(patch.object(identity, "harden_roles", return_value={
            "result": "HARDENED", "before": {}, "after": {"observed": {"fields": {"after": True}}}}))
        return {
            "validate": self.enter("validate_backup_prerequisites"),
            "backup": self.enter("verify_backup", return_value={"backupSetId": "b-2"}),
            "harden": identity.harden_roles,
            "evidence": identity.write_evidence,
        }

    def harden(self, answer):
        return deploy.harden_roles(str(self.root), str(self.root.parent / "b.age"),
                                   str(self.root.parent / "id.txt"),
                                   input_stream=io.StringIO(answer), output_stream=io.StringIO())

    def test_hardened_model_reports_without_prompt_backup_or_mutation(self):
        mocks = self.arrange([self.HARDENED])
        output = io.StringIO()
        result = deploy.harden_roles(str(self.root), str(self.root.parent / "b.age"),
                                     str(self.root.parent / "id.txt"),
                                     input_stream=io.StringIO(""), output_stream=output)
        self.assertEqual(result["result"], "ALREADY_HARDENED")
        self.assertEqual(output.getvalue(), "")
        mocks["validate"].assert_not_called()
        mocks["backup"].assert_not_called()
        mocks["harden"].assert_not_called()
        mocks["evidence"].assert_called_once()

    def test_a_failed_update_does_not_prevent_the_observation_of_the_active_release(self):
        self.arrange([self.HARDENED])
        active, other = {"manifestSha256": self.SHA}, {"manifestSha256": "c" * 64}
        for record, accepted in (
                ({"outcome": "FAILED_PRE_MIGRATION", "source": active, "target": other}, True),
                ({"outcome": "UNKNOWN", "source": active, "target": other}, False)):
            with patch.object(deploy.maintenance, "read_record", return_value=record):
                if accepted:
                    self.assertEqual(self.harden("")["result"], "ALREADY_HARDENED")
                else:
                    with self.assertRaisesRegex(deploy.DeploymentBlocked, "verified successful deployment"):
                        self.harden("")

    def test_confirmed_hardening_shows_change_then_backs_up_then_hardens(self):
        mocks = self.arrange([self.SUPERUSER, self.SUPERUSER])
        output = io.StringIO()
        result = deploy.harden_roles(str(self.root), str(self.root.parent / "b.age"),
                                     str(self.root.parent / "id.txt"),
                                     input_stream=io.StringIO("yes\n"), output_stream=output)
        self.assertEqual(result["result"], "HARDENED")
        self.assertIn("NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS", output.getvalue())
        self.assertIn(self.INSTALLATION, output.getvalue())
        mocks["backup"].assert_called_once()
        mocks["harden"].assert_called_once()
        self.assertEqual(mocks["evidence"].call_args.args[1]["backupSetId"], "b-2")
        self.assertEqual(mocks["evidence"].call_args.args[1]["action"], "HARDEN_ROLES")

    def test_bootstrap_superuser_application_role_is_refused_before_prompt_backup_or_mutation(self):
        bootstrap = dict(self.SUPERUSER, applicationRoleBootstrapSuperuser=True)
        mocks = self.arrange([bootstrap])
        output = io.StringIO()
        with self.assertRaisesRegex(deploy.installation_identity.IdentityBlocked, "^UNSUPPORTED_BOOTSTRAP_SUPERUSER"):
            deploy.harden_roles(str(self.root), str(self.root.parent / "b.age"), str(self.root.parent / "id.txt"),
                                input_stream=io.StringIO("yes\n"), output_stream=output)
        self.assertEqual(output.getvalue(), "")
        mocks["validate"].assert_not_called()
        mocks["backup"].assert_not_called()
        mocks["harden"].assert_not_called()
        mocks["evidence"].assert_not_called()

    def test_decline_changes_nothing(self):
        mocks = self.arrange([self.SUPERUSER])
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "declined"):
            self.harden("no\n")
        mocks["validate"].assert_not_called()
        mocks["backup"].assert_not_called()
        mocks["harden"].assert_not_called()
        mocks["evidence"].assert_not_called()

    def test_end_of_input_is_a_cancellation(self):
        mocks = self.arrange([self.SUPERUSER])
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "declined"):
            self.harden("")
        mocks["backup"].assert_not_called()
        mocks["harden"].assert_not_called()

    def test_state_changed_after_confirmation_blocks_before_backup(self):
        drifted = dict(self.SUPERUSER, publicConnectKeycloak=False)
        mocks = self.arrange([self.SUPERUSER, drifted])
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "changed after confirmation"):
            self.harden("yes\n")
        mocks["backup"].assert_not_called()
        mocks["harden"].assert_not_called()

    def test_failed_verified_backup_blocks_hardening(self):
        mocks = self.arrange([self.SUPERUSER, self.SUPERUSER])
        mocks["backup"].side_effect = deploy.DeploymentBlocked("verified backup does not match")
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "verified backup"):
            self.harden("yes\n")
        mocks["harden"].assert_not_called()


class OperationsSuccessorContinuityTest(Fixture):
    def setUp(self):
        super().setUp()
        self.installation = "devlog-0000000000000296"
        self.old = "c" * 64
        self.release = "b" * 64
        self.candidate = "a" * 64
        self.activation = {
            "operationId": "59f68331f24d45618933b6c18f47ab11",
            "target": {
                "manifestSha256": self.release,
                "distribution": {
                    "channel": "DEVELOPMENT",
                    "installationScope": "ONE_TIME_SOURCE_UPDATE",
                    "candidateManifestSha256": self.candidate,
                    "operationsManifestSha256": self.old,
                },
            },
        }
        self.receipt = self.root / ".source-update-receipt.json"
        self.receipt.write_text(json.dumps({"operationId": self.activation["operationId"]}) + "\n")
        self.receipt.chmod(0o600)
        self.raw_manifest = b"authenticated operations manifest"
        self.successor = hashlib.sha256(self.raw_manifest).hexdigest()
        self.target = {
            "channel": "DEVELOPMENT", "candidateManifestSha256": self.candidate,
            "releaseManifestSha256": self.release,
        }
        self.manifest = {
            "operationsVersion": "ops-16", "applicationTargets": [self.target],
            "predecessors": [{"kind": "operations", "operationsManifestSha256": self.old}],
            "files": {},
        }
        directory, archive, bundle = deploy._operations_transition_paths(self.root, self.successor)
        directory.mkdir(parents=True, mode=0o700)
        archive.write_bytes(b"exact signed archive")
        archive.chmod(0o600)
        bundle.write_bytes(b"exact offline bundle")
        bundle.chmod(0o600)
        snapshot = {
            "installationId": self.installation, "composeProject": self.installation,
            "releaseManifestSha256": self.release, "candidateManifestSha256": self.candidate,
            "operationsManifestSha256": self.old, "containers": {"core": {"id": "container"}},
            "volumeIdentities": {"postgres-data": "volume"},
        }
        self.record = {
            "schemaVersion": 1, "state": "SUCCEEDED", "result": "INSTALLED",
            "installationId": self.installation, "predecessorManifestSha256": self.old,
            "successorManifestSha256": self.successor, "operationsVersion": "ops-16",
            "archiveSha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "attestationBundleSha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
            "applicationTargets": [self.target],
            "activeApplication": {
                "releaseManifestSha256": self.release,
                "candidateManifestSha256": self.candidate,
            },
            "sourceUpdateReceiptSha256": hashlib.sha256(self.receipt.read_bytes()).hexdigest(),
            "before": snapshot, "after": snapshot,
        }
        (directory / "transition.json").write_text(json.dumps(self.record) + "\n")
        (directory / "transition.json").chmod(0o600)
        self.enterContext(patch.object(
            deploy.operations, "verify_directory",
            side_effect=[(b"old", {"applicationTargets": [self.target]}),
                         (self.raw_manifest, self.manifest)],
        ))
        self.enterContext(patch.object(
            deploy.operations, "extract_archive", return_value=self.raw_manifest,
        ))
        self.enterContext(patch.object(
            deploy.operations, "read_manifest_bytes", return_value=self.manifest,
        ))
        self.enterContext(patch.object(deploy, "verify_operations_provenance"))

    def test_exact_signed_successor_and_actual_transition_evidence_are_required(self):
        chain = deploy.verify_operations_successor_continuity(
            self.root, self.activation,
            {"state": "SELECTED", "operationsManifestSha256": self.successor},
        )
        self.assertEqual(len(chain), 1)
        self.assertEqual(chain[0]["predecessorManifestSha256"], self.old)
        deploy.verify_operations_provenance.assert_called_once()

    def test_exact_authenticated_chain_can_be_bounded_at_recovery_successor(self):
        chain = deploy.verify_operations_successor_continuity(
            self.root, self.activation,
            {"state": "SELECTED", "operationsManifestSha256": self.successor},
            through_digest=self.old,
        )
        self.assertEqual(len(chain), 1)
        self.assertEqual(chain[0]["successorManifestSha256"], self.successor)
        self.assertEqual(chain[0]["predecessorManifestSha256"], self.old)

    def test_malformed_continuity_boundary_is_refused(self):
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "boundary is malformed"):
            deploy.verify_operations_successor_continuity(
                self.root, self.activation,
                {"state": "SELECTED", "operationsManifestSha256": self.successor},
                through_digest="ops-16",
            )

    def test_incorrect_terminal_identity_is_not_treated_as_reached(self):
        with self.assertRaisesRegex(
                deploy.DeploymentBlocked, "authenticated Operations successor transition evidence is missing"):
            deploy.verify_operations_successor_continuity(
                self.root, self.activation,
                {"state": "SELECTED", "operationsManifestSha256": self.successor},
                through_digest="d" * 64,
            )

    def test_wrong_installation_binding_is_refused(self):
        self.record["installationId"] = "devlog-wrong-installation"
        directory, _, _ = deploy._operations_transition_paths(self.root, self.successor)
        (directory / "transition.json").write_text(json.dumps(self.record) + "\n")
        with self.assertRaisesRegex(
                deploy.DeploymentBlocked, "transition evidence is inconsistent"):
            deploy.verify_operations_successor_continuity(
                self.root, self.activation,
                {"state": "SELECTED", "operationsManifestSha256": self.successor},
                through_digest=self.old,
            )

    def test_conflicting_transition_snapshots_are_refused(self):
        self.record["after"] = dict(self.record["after"], operationsManifestSha256="f" * 64)
        directory, _, _ = deploy._operations_transition_paths(self.root, self.successor)
        (directory / "transition.json").write_text(json.dumps(self.record) + "\n")
        with self.assertRaisesRegex(
                deploy.DeploymentBlocked, "transition evidence is inconsistent"):
            deploy.verify_operations_successor_continuity(
                self.root, self.activation,
                {"state": "SELECTED", "operationsManifestSha256": self.successor},
                through_digest=self.old,
            )

    def test_substituted_intermediate_archive_is_refused(self):
        _, archive, _ = deploy._operations_transition_paths(self.root, self.successor)
        archive.write_bytes(b"substituted archive")
        with self.assertRaisesRegex(
                deploy.DeploymentBlocked, "transition evidence is inconsistent"):
            deploy.verify_operations_successor_continuity(
                self.root, self.activation,
                {"state": "SELECTED", "operationsManifestSha256": self.successor},
                through_digest=self.old,
            )

    def test_substituted_intermediate_attestation_bundle_is_refused(self):
        _, _, bundle = deploy._operations_transition_paths(self.root, self.successor)
        bundle.write_bytes(b"substituted attestation bundle")
        with self.assertRaisesRegex(
                deploy.DeploymentBlocked, "transition evidence is inconsistent"):
            deploy.verify_operations_successor_continuity(
                self.root, self.activation,
                {"state": "SELECTED", "operationsManifestSha256": self.successor},
                through_digest=self.old,
            )

    def test_cyclic_predecessor_chain_is_refused(self):
        self.record["predecessorManifestSha256"] = self.successor
        self.manifest["predecessors"] = [{
            "kind": "operations", "operationsManifestSha256": self.successor,
        }]
        directory, _, _ = deploy._operations_transition_paths(self.root, self.successor)
        (directory / "transition.json").write_text(json.dumps(self.record) + "\n")
        with self.assertRaisesRegex(
                deploy.DeploymentBlocked, "cyclic or exceeds its bound"):
            deploy.verify_operations_successor_continuity(
                self.root, self.activation,
                {"state": "SELECTED", "operationsManifestSha256": self.successor},
                through_digest=self.old,
            )

    def install_chain(self, length):
        """Record `length` successive versions, each with its own manifest and transition."""
        manifests, raws, predecessor = {self.old: {"applicationTargets": [self.target]}}, {}, self.old
        for number in range(length):
            raw = f"manifest {number}".encode()
            archive_bytes = f"archive {number}".encode()
            digest = hashlib.sha256(raw).hexdigest()
            manifests[digest] = dict(self.manifest, operationsVersion=f"ops-{number + 16}", predecessors=[
                {"kind": "operations", "operationsManifestSha256": predecessor}])
            raws[archive_bytes], manifests[raw] = raw, manifests[digest]
            directory, archive, bundle = deploy._operations_transition_paths(self.root, digest)
            directory.mkdir(parents=True, mode=0o700)
            archive.write_bytes(archive_bytes)
            bundle.write_bytes(b"bundle")
            (directory / "transition.json").write_text(json.dumps(dict(
                self.record, predecessorManifestSha256=predecessor, successorManifestSha256=digest,
                operationsVersion=f"ops-{number + 16}", archiveSha256=hashlib.sha256(archive_bytes).hexdigest(),
                attestationBundleSha256=hashlib.sha256(b"bundle").hexdigest())))
            for path in directory.iterdir():
                path.chmod(0o600)
            predecessor = digest
        deploy.operations.verify_directory.side_effect = lambda _, digest: (b"", manifests[digest])
        deploy.operations.extract_archive.side_effect = lambda archive, _: raws[archive.read_bytes()]
        deploy.operations.read_manifest_bytes.side_effect = manifests.__getitem__
        return {"state": "SELECTED", "operationsManifestSha256": predecessor}

    def test_a_history_longer_than_one_manifest_list_is_verified_entirely(self):
        length = deploy.operations.MAX_DECLARATIONS + 2
        chain = deploy.verify_operations_successor_continuity(
            self.root, self.activation, self.install_chain(length))
        self.assertEqual(len(chain), length)
        self.assertEqual(deploy.verify_operations_provenance.call_count, length)

    def test_a_history_beyond_its_own_bound_is_refused(self):
        with patch.object(deploy, "MAX_OPERATIONS_TRANSITIONS", 3):
            selected = self.install_chain(4)
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "cyclic or exceeds its bound"):
                deploy.verify_operations_successor_continuity(self.root, self.activation, selected)
            boundary = json.loads((self.root / deploy.OPERATIONS_TRANSITION_HISTORY
                                   / selected["operationsManifestSha256"] / "transition.json").read_text())
            chain = deploy.verify_operations_successor_continuity(self.root, self.activation, {
                "state": "SELECTED", "operationsManifestSha256": boundary["predecessorManifestSha256"]})
            self.assertEqual(len(chain), 3)

    def test_missing_transition_evidence_refuses_version_only_successor(self):
        path = self.root / deploy.OPERATIONS_TRANSITION_HISTORY / self.successor / "transition.json"
        path.unlink()
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "partial Operations transition directory"):
            deploy.verify_operations_successor_continuity(
                self.root, self.activation,
                {"state": "SELECTED", "operationsManifestSha256": self.successor},
            )

    def test_unrelated_or_incompatible_successor_refuses(self):
        self.record["predecessorManifestSha256"] = "d" * 64
        path = self.root / deploy.OPERATIONS_TRANSITION_HISTORY / self.successor / "transition.json"
        path.write_text(json.dumps(self.record) + "\n")
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "predecessor relationship"):
            deploy.verify_operations_successor_continuity(
                self.root, self.activation,
                {"state": "SELECTED", "operationsManifestSha256": self.successor},
            )

    def test_retry_rejects_different_incoming_attestation_bundle(self):
        directory, archive, retained_bundle = deploy._operations_transition_paths(
            self.root, self.successor,
        )
        before = self.record["before"]
        intent = dict(self.record, state="INSTALLING")
        intent.pop("result")
        intent.pop("after")
        (directory / "transition.json").write_text(json.dumps(intent) + "\n")
        changed_bundle = self.root / "different-attestation.sigstore.jsonl"
        changed_bundle.write_bytes(b"different offline bundle")
        changed_bundle.chmod(0o600)
        with self.assertRaisesRegex(
                deploy.DeploymentBlocked, "uncertain Operations transition"):
            deploy._begin_operations_transition(
                self.root, self.old, self.successor, archive, changed_bundle,
                self.manifest, before,
            )
        self.assertNotEqual(
            hashlib.sha256(changed_bundle.read_bytes()).hexdigest(),
            hashlib.sha256(retained_bundle.read_bytes()).hexdigest(),
        )


class RetrospectiveFirstOperationsEdgeTest(Fixture):
    def setUp(self):
        super().setUp()
        self.case = json.loads(json.dumps(deploy.FIRST_OPERATIONS_TRANSITION))
        self.case["installationId"] = self.project
        self.case["activationOperationId"] = "59f68331f24d45618933b6c18f47ab11"
        self.case["sourceStableManifestSha256"] = "d" * 64
        self.case["applicationCoreArtifactSha256"] = "e" * 64
        release_manifest = {
            "releaseVersion": "v0.0.0-dev.test",
            "artifacts": {"images": {
                "core": "ghcr.io/hopeful117/devlog-ai-release-core@sha256:"
                        + self.case["applicationCoreArtifactSha256"],
                "ai-engine": "ghcr.io/hopeful117/devlog-ai-release-ai-engine@sha256:" + "f" * 64,
                "frontend": "ghcr.io/hopeful117/devlog-ai-release-frontend@sha256:" + "1" * 64,
            }},
            "infrastructure": {"images": {}},
        }
        # As published: the inner release manifest and the candidate name the same digests differently.
        self.runtime_images = {name: image.replace("-release-", "-development-")
                               for name, image in release_manifest["artifacts"]["images"].items()}
        self.candidate = {"artifacts": {name: {"reference": image, "digest": image.partition("@")[2]}
                                        for name, image in self.runtime_images.items()}}
        self.enterContext(patch.object(
            deploy.development_candidate, "verify_candidate",
            side_effect=lambda directory: (self.candidate, "sha256:" + directory.name)))
        release_bytes = json.dumps(release_manifest, sort_keys=True, separators=(",", ":")).encode()
        self.case["applicationReleaseManifestSha256"] = hashlib.sha256(release_bytes).hexdigest()
        self.case["applicationCandidateManifestSha256"] = "b" * 64
        self.case["migrationFingerprint"] = "c" * 64
        self.case["predecessor"] = {
            "version": "ops-15",
            "manifestSha256": hashlib.sha256(b"ops15 manifest").hexdigest(),
            "archiveSha256": hashlib.sha256(b"ops15 archive").hexdigest(),
            "attestationBundleSha256": hashlib.sha256(b"ops15 bundle").hexdigest(),
            "sourceSha": "1" * 40,
            "workflowRunId": "123",
        }
        self.case["successor"] = {
            "version": "ops-16",
            "manifestSha256": hashlib.sha256(b"ops16 manifest").hexdigest(),
            "archiveSha256": hashlib.sha256(b"ops16 archive").hexdigest(),
            "attestationBundleSha256": hashlib.sha256(b"ops16 bundle").hexdigest(),
            "sourceSha": "2" * 40,
            "workflowRunId": "456",
        }
        self.case["historicalInstallResult"] = {
            "installationId": self.project,
            "operationsManifestSha256": self.case["successor"]["manifestSha256"],
            "operationsVersion": "ops-16",
            "previousState": "SELECTED",
            "result": "INSTALLED",
        }
        activation_bytes = json.dumps({
            "installationId": self.project,
            "operationId": self.case["activationOperationId"],
        }, sort_keys=True, separators=(",", ":")).encode() + b"\n"
        self.case["activationEvidenceSha256"] = hashlib.sha256(activation_bytes).hexdigest()
        for name in (".source-update-receipt.json", deploy.maintenance.RECORD_NAME):
            path = self.root / name
            path.write_bytes(activation_bytes)
            path.chmod(0o600)
        release_dir = self.root / "releases" / self.case["applicationReleaseManifestSha256"]
        release_dir.mkdir(parents=True)
        (release_dir / "release-manifest.json").write_bytes(release_bytes)
        self.target = {
            "channel": "DEVELOPMENT",
            "candidateManifestSha256": self.case["applicationCandidateManifestSha256"],
            "releaseManifestSha256": self.case["applicationReleaseManifestSha256"],
        }
        self.ops15 = {
            "operationsVersion": "ops-15",
            "applicationTargets": [self.target],
            "predecessors": [{"kind": "operations", "operationsManifestSha256":
                              "13fec7671abe6b9e218b460968bd5dd23625a24a12450d17b56bc920f612288f"}],
        }
        self.ops16 = {
            "operationsVersion": "ops-16",
            "applicationTargets": [self.target],
            "predecessors": [{"kind": "operations", "operationsManifestSha256":
                              self.case["predecessor"]["manifestSha256"]}],
        }
        self.ops17 = {
            "operationsVersion": "ops-17",
            "applicationTargets": [self.target],
            "predecessors": [{"kind": "operations", "operationsManifestSha256":
                              self.case["successor"]["manifestSha256"]}],
        }
        self.activation = {
            "operationId": self.case["activationOperationId"],
            "source": {
                "manifestSha256": self.case["sourceStableManifestSha256"],
                "releaseVersion": "v0.4.0-rc.23",
            },
            "target": {
                "manifestSha256": self.case["applicationReleaseManifestSha256"],
                "components": {"core": self.case["applicationCoreArtifactSha256"]},
                "distribution": {
                    "operationsManifestSha256": self.case["predecessor"]["manifestSha256"],
                    "candidateManifestSha256": self.case["applicationCandidateManifestSha256"],
                },
            },
        }
        self.evidence_dir = (
            self.root / deploy.OPERATIONS_RETROSPECTIVE_HISTORY
            / self.case["successor"]["manifestSha256"] / "evidence"
        )
        self.evidence_dir.mkdir(mode=0o700, parents=True)
        self.artifacts = {
            "ops15-archive.tar.gz": b"ops15 archive",
            "ops15-attestation.sigstore.jsonl": b"ops15 bundle",
            "ops16-archive.tar.gz": b"ops16 archive",
            "ops16-attestation.sigstore.jsonl": b"ops16 bundle",
        }
        result_bytes = (
            json.dumps(self.case["historicalInstallResult"], sort_keys=True, separators=(",", ":"))
            + "\n"
        ).encode()
        self.artifacts["historical-install-result-projection.json"] = result_bytes
        for name, raw in self.artifacts.items():
            path = self.evidence_dir / name
            path.write_bytes(raw)
            path.chmod(0o600)
        now = "2026-12-19T12:30:00Z"
        facts = [
            "No contemporaneous Operations transition journal or installation-time runtime snapshot exists.",
            "The attestation-bundle digest used by the historical installer was not durably recorded.",
            "The raw historical installer output was not retained as a standalone host artifact; only its operator-session fields are available.",
        ]
        install_hash = hashlib.sha256(result_bytes).hexdigest()
        self.record = {
            "schemaVersion": 1,
            "kind": "RETROSPECTIVE_FIRST_OPERATIONS_TRANSITION",
            "state": "RECONCILED",
            "installationId": self.project,
            "historicalActivationOperationId": self.case["activationOperationId"],
            "historicalActivationEvidenceSha256": self.case["activationEvidenceSha256"],
            "sourceUpdateReceiptSha256": self.case["activationEvidenceSha256"],
            "predecessorManifestSha256": self.case["predecessor"]["manifestSha256"],
            "successorManifestSha256": self.case["successor"]["manifestSha256"],
            "predecessorArchiveSha256": self.case["predecessor"]["archiveSha256"],
            "successorArchiveSha256": self.case["successor"]["archiveSha256"],
            "predecessorWorkflowRunId": self.case["predecessor"]["workflowRunId"],
            "successorWorkflowRunId": self.case["successor"]["workflowRunId"],
            "predecessorRecoveredBundleSha256": self.case["predecessor"]["attestationBundleSha256"],
            "successorRecoveredBundleSha256": self.case["successor"]["attestationBundleSha256"],
            "historicalAttestationBundleSha256": None,
            "historicalInstallResult": self.case["historicalInstallResult"],
            "historicalInstallResultSha256": install_hash,
            "evidenceDigests": {
                "ops15Archive": self.case["predecessor"]["archiveSha256"],
                "ops15Bundle": self.case["predecessor"]["attestationBundleSha256"],
                "ops16Archive": self.case["successor"]["archiveSha256"],
                "ops16Bundle": self.case["successor"]["attestationBundleSha256"],
                "installResult": install_hash,
            },
            "applicationTarget": self.target,
            "applicationIdentity": {
                "releaseVersion": "v0.0.0-dev.test",
                "coreArtifactSha256": self.case["applicationCoreArtifactSha256"],
                "runtimeImages": self.runtime_images,
            },
            "historicalEvidence": {
                "installerExecution": "OPERATOR_SESSION_RESULT",
                "previousSelectedOperationsManifestSha256": self.case["predecessor"]["manifestSha256"],
                "installedOperationsManifestSha256": self.case["successor"]["manifestSha256"],
                "historicalEventTime": "NOT_PERSISTED",
                "historicalRuntimeSnapshot": "NOT_PERSISTED",
                "historicalMigrationObservation": "NOT_PERSISTED",
                "historicalAttestationBundleSha256": "NOT_PERSISTED",
            },
            "unavailableHistoricalFacts": facts,
            "applicationTarget": self.target,
            "reconciledAt": now,
            "historicalCurrentObservedAt": now,
            "operatorAuthorization": {
                "source": "EXPLICIT_HD-IL-13_HUMAN_AUTHORIZATION",
                "scope": "FIRST_OPS15_TO_OPS16_EDGE_ONLY",
                "confirmedAt": "2026-12-19T12:29:00Z",
                "confirmationPhraseSha256": hashlib.sha256(
                    (f"RECONCILE FIRST OPERATIONS EDGE {self.project} "
                     f"{self.case['successor']['manifestSha256']}").encode(),
                ).hexdigest(),
            },
            "recoveryManagerManifestSha256": "e" * 64,
            "recoveryObservation": {
                "observedAt": now,
                "runtimeSnapshot": {"installationId": self.project},
                "migrationFingerprint": self.case["migrationFingerprint"],
                "activeOperationsManifestSha256": "e" * 64,
            },
        }
        record_path = self.evidence_dir.parent / "reconciliation.json"
        record_path.write_text(json.dumps(self.record, sort_keys=True) + "\n")
        record_path.chmod(0o600)

    def verify_edge(self):
        """Run the genuine edge verification; only installed inventories and archive contents are supplied."""
        installed = {
            self.case["predecessor"]["manifestSha256"]: self.ops15,
            self.case["successor"]["manifestSha256"]: self.ops16,
            "e" * 64: self.ops17,
        }

        def verify_directory(path, digest):
            return b"manifest", installed[digest]

        def extract_archive(archive, staged):
            staged.mkdir(parents=True, exist_ok=True)
            (staged / "deploy.py").write_text("# genuine historical manager has no transition journal\n")
            return b"manifest"

        with (
            patch.object(deploy, "FIRST_OPERATIONS_TRANSITION", self.case),
            patch.object(deploy.operations, "verify_directory", side_effect=verify_directory),
            patch.object(deploy, "_verify_recovered_first_edge_artifact",
                         side_effect=[self.ops15, self.ops16]),
            patch.object(deploy.operations, "extract_archive", side_effect=extract_archive),
            patch.object(deploy, "verify_operations_successor_continuity") as direct,
        ):
            return direct, deploy._verify_retrospective_first_operations_edge(
                self.root, self.activation, self.case["successor"]["manifestSha256"],
            )

    def test_exact_first_edge_is_accepted_only_as_retrospective_evidence(self):
        direct, accepted = self.verify_edge()
        self.assertEqual(accepted["state"], "RECONCILED")
        # Only the recovery manager's own descent from ops-16 goes through ordinary continuity.
        direct.assert_called_once_with(
            self.root, self.activation, {"state": "SELECTED", "operationsManifestSha256": "e" * 64},
            through_digest=self.case["successor"]["manifestSha256"])

    def test_first_edge_refuses_images_other_than_the_candidates_own(self):
        record_path = self.evidence_dir.parent / "reconciliation.json"
        recorded = self.record["applicationIdentity"]
        inner = {name: image.replace("-development-", "-release-") for name, image in self.runtime_images.items()}
        other = dict(self.runtime_images, core=self.runtime_images["core"][:-64] + "9" * 64)
        for images in (inner, other):
            record = dict(self.record, applicationIdentity=dict(recorded, runtimeImages=images))
            record_path.write_text(json.dumps(record, sort_keys=True) + "\n")
            with self.subTest(core=images["core"]), \
                    self.assertRaisesRegex(deploy.DeploymentBlocked, "different application artifacts"):
                self.verify_edge()
        record_path.write_text(json.dumps(self.record, sort_keys=True) + "\n")
        self.candidate["artifacts"]["core"]["digest"] = "sha256:" + "9" * 64
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "differs from embedded release identity"):
            self.verify_edge()

    def test_exact_v109_target_comparison_normalizes_candidate_digest_prefix(self):
        case = {
            "applicationReleaseManifestSha256": "b" * 64,
            "applicationCandidateManifestSha256": "a" * 64,
        }
        active = deploy.VerifiedTarget(
            "DEVELOPMENT", {"releaseVersion": "v0.0.0-dev.50353398255"},
            b"", "b" * 64, "sha256:" + "a" * 64, None, None, None,
        )
        self.assertTrue(deploy._is_exact_first_v109_development_target("b" * 64, active, case))
        unprefixed = deploy.VerifiedTarget(
            "DEVELOPMENT", {"releaseVersion": "v0.0.0-dev.50353398255"},
            b"", "b" * 64, "a" * 64, None, None, None,
        )
        self.assertTrue(deploy._is_exact_first_v109_development_target("b" * 64, unprefixed, case))
        self.assertFalse(deploy._is_exact_first_v109_development_target("c" * 64, active, case))
        self.assertFalse(deploy._is_exact_first_v109_development_target("b" * 64, None, case))

    def test_original_v109_runtime_identity_uses_unbound_installation_project_and_volumes(self):
        expected = {name: name * 64 for name in ("a", "b", "c", "d")}

        class RuntimeIdentity:
            VOLUMES = ("a", "b", "c", "d")

            @staticmethod
            def volume_inventory(project):
                self.assertEqual(project, self.project)
                return expected

        with (
            patch.object(deploy.maintenance, "has_runtime_binding", return_value=False),
            patch.object(deploy.maintenance, "runtime_project", return_value=self.project),
            patch.object(deploy.maintenance, "_runtime_identity_module", return_value=RuntimeIdentity),
        ):
            result = deploy._verify_original_v109_runtime_identity(self.root, self.project)
        self.assertEqual(result, {"project": self.project, "volumeIdentities": expected})

    def test_original_v109_runtime_identity_refuses_binding_mismatch_or_missing_volumes(self):
        with patch.object(deploy.maintenance, "has_runtime_binding", return_value=True):
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "unbound V109 source"):
                deploy._verify_original_v109_runtime_identity(self.root, self.project)
        with (
            patch.object(deploy.maintenance, "has_runtime_binding", return_value=False),
            patch.object(deploy.maintenance, "runtime_project", return_value="other-project"),
        ):
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "Compose project"):
                deploy._verify_original_v109_runtime_identity(self.root, self.project)

        class IncompleteRuntimeIdentity:
            VOLUMES = ("a", "b", "c", "d")

            @staticmethod
            def volume_inventory(project):
                return {"a": "a" * 64}

        with (
            patch.object(deploy.maintenance, "has_runtime_binding", return_value=False),
            patch.object(deploy.maintenance, "runtime_project", return_value=self.project),
            patch.object(deploy.maintenance, "_runtime_identity_module",
                         return_value=IncompleteRuntimeIdentity),
        ):
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "volume identity is incomplete"):
                deploy._verify_original_v109_runtime_identity(self.root, self.project)

    def test_retrospective_bridge_does_not_accept_a_different_successor(self):
        self.assertIsNone(deploy._verify_retrospective_first_operations_edge(
            self.root, self.activation, "f" * 64,
        ))

    def test_record_refuses_a_substituted_recovered_attestation_bundle(self):
        path = self.evidence_dir / "ops16-attestation.sigstore.jsonl"
        path.write_bytes(b"substituted")
        path.chmod(0o600)
        with (
            patch.object(deploy, "FIRST_OPERATIONS_TRANSITION", self.case),
            self.assertRaisesRegex(deploy.DeploymentBlocked, "evidence bytes changed"),
        ):
            deploy._verify_retrospective_first_operations_edge(
                self.root, self.activation, self.case["successor"]["manifestSha256"],
            )

    def test_record_refuses_a_different_activation_receipt(self):
        path = self.root / ".source-update-receipt.json"
        path.write_text("{}\n")
        path.chmod(0o600)
        with (
            patch.object(deploy, "FIRST_OPERATIONS_TRANSITION", self.case),
            self.assertRaisesRegex(deploy.DeploymentBlocked, "not bound to the exact activation"),
        ):
            deploy._verify_retrospective_first_operations_edge(
                self.root, self.activation, self.case["successor"]["manifestSha256"],
            )

    def test_retrospective_recovery_refuses_a_predecessor_that_had_journaling(self):
        installed = {
            self.case["predecessor"]["manifestSha256"]: self.ops15,
            self.case["successor"]["manifestSha256"]: self.ops16,
            "e" * 64: self.ops17,
        }

        def verify_directory(path, digest):
            return b"manifest", installed[digest]

        def extract_archive(archive, staged):
            staged.mkdir(parents=True, exist_ok=True)
            (staged / "deploy.py").write_text("OPERATIONS_TRANSITION_HISTORY = '.operations-transition-history'\n")
            return b"manifest"

        with (
            patch.object(deploy, "FIRST_OPERATIONS_TRANSITION", self.case),
            patch.object(deploy.operations, "verify_directory", side_effect=verify_directory),
            patch.object(deploy, "_verify_recovered_first_edge_artifact",
                         side_effect=[self.ops15, self.ops16]),
            patch.object(deploy.operations, "extract_archive", side_effect=extract_archive),
            patch.object(deploy, "verify_operations_successor_continuity"),
            self.assertRaisesRegex(deploy.DeploymentBlocked, "predecessor was required"),
        ):
            deploy._verify_retrospective_first_operations_edge(
                self.root, self.activation, self.case["successor"]["manifestSha256"],
            )

    def test_continuity_uses_retrospective_evidence_only_for_exact_first_edge(self):
        old = self.case["predecessor"]["manifestSha256"]
        successor = self.case["successor"]["manifestSha256"]
        historical_manifest = {"applicationTargets": [self.target]}
        retrospective = {
            "predecessorManifestSha256": old,
            "kind": "RETROSPECTIVE_FIRST_OPERATIONS_TRANSITION",
        }
        with (
            patch.object(deploy, "FIRST_OPERATIONS_TRANSITION", self.case),
            patch.object(deploy.operations, "verify_directory", return_value=(b"old", historical_manifest)),
            patch.object(deploy, "_verify_retrospective_first_operations_edge",
                         return_value=retrospective) as verifier,
        ):
            result = deploy.verify_operations_successor_continuity(
                self.root, self.activation,
                {"state": "SELECTED", "operationsManifestSha256": successor},
            )
        self.assertEqual(result, [retrospective])
        verifier.assert_called_once_with(
            self.root, self.activation, successor, authenticated=frozenset())

    def test_retrospective_record_resumes_an_interrupted_write_and_replays_exactly(self):
        temporary = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(temporary) / "fresh-installation"
        root.mkdir()
        (root / ".project").write_text(self.project + "\n")
        result_bytes = self.artifacts["historical-install-result-projection.json"]
        artifacts = {
            "ops15Archive": self.artifacts["ops15-archive.tar.gz"],
            "ops15Bundle": self.artifacts["ops15-attestation.sigstore.jsonl"],
            "ops16Archive": self.artifacts["ops16-archive.tar.gz"],
            "ops16Bundle": self.artifacts["ops16-attestation.sigstore.jsonl"],
            "installResult": result_bytes,
        }
        assessment = {
            "installationId": self.project,
            "historicalActivationEvidenceSha256": self.case["activationEvidenceSha256"],
            "historicalActivationOperationId": self.case["activationOperationId"],
            "sourceUpdateReceiptSha256": self.case["activationEvidenceSha256"],
            "predecessorManifestSha256": self.case["predecessor"]["manifestSha256"],
            "successorManifestSha256": self.case["successor"]["manifestSha256"],
            "historicalInstallResult": self.case["historicalInstallResult"],
            "applicationTarget": self.target,
            "applicationIdentity": self.record["applicationIdentity"],
            "migrationFingerprint": self.case["migrationFingerprint"],
            "runtimeSnapshot": {"installationId": self.project},
            "activeOperationsManifestSha256": "e" * 64,
            "backupSetId": "backup-set",
            "sourceVolumeIdentity": "volume-identity",
            "currentConfigurationSha256": "8" * 64,
            "currentObservedAt": "2026-12-19T12:31:00Z",
            "unavailableHistoricalFacts": self.record["unavailableHistoricalFacts"],
            "operatorAuthorization": {
                "source": "EXPLICIT_HD-IL-13_HUMAN_AUTHORIZATION",
                "scope": "FIRST_OPS15_TO_OPS16_EDGE_ONLY",
                "confirmedAt": "2026-12-19T12:30:59Z",
                "confirmationPhraseSha256": hashlib.sha256(
                    (f"RECONCILE FIRST OPERATIONS EDGE {self.project} "
                     f"{self.case['successor']['manifestSha256']}").encode(),
                ).hexdigest(),
            },
        }
        original_writer = deploy._write_atomic_private_transition_file
        writes = 0

        def interrupt_after_one_artifact(path, value):
            nonlocal writes
            writes += 1
            if writes == 2:
                raise OSError("simulated interruption")
            return original_writer(path, value)

        with patch.object(deploy, "FIRST_OPERATIONS_TRANSITION", self.case):
            with patch.object(deploy, "_write_atomic_private_transition_file",
                              side_effect=interrupt_after_one_artifact):
                with self.assertRaisesRegex(OSError, "simulated interruption"):
                    deploy._persist_first_operations_edge_reconciliation(
                        root, assessment, artifacts,
                    )
            resumed = deploy._persist_first_operations_edge_reconciliation(
                root, assessment, artifacts,
            )
            self.assertEqual(resumed["result"], "RECONCILED")
            record_path = (
                root / deploy.OPERATIONS_RETROSPECTIVE_HISTORY
                / self.case["successor"]["manifestSha256"] / "reconciliation.json"
            )
            original_record = record_path.read_bytes()
            self.assertEqual(record_path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(resumed["record"]["historicalAttestationBundleSha256"], None)
            activation_path = root / deploy.maintenance.RECORD_NAME
            activation_path.write_text("{}\n")
            activation_path.chmod(0o600)
            activation_before = activation_path.read_bytes()
            with (
                patch.object(deploy.maintenance, "read_record", return_value=self.activation),
                patch.object(deploy, "_verify_retrospective_first_operations_edge",
                             return_value=resumed["record"]),
            ):
                replay = deploy._persist_first_operations_edge_reconciliation(
                    root, assessment, artifacts,
                )
            self.assertEqual(replay["result"], "ALREADY_RECONCILED")
            self.assertEqual(record_path.read_bytes(), original_record)
            self.assertEqual(activation_path.read_bytes(), activation_before)

    def test_retrospective_record_refuses_conflicting_replay_evidence(self):
        temporary = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(temporary) / "fresh-installation"
        root.mkdir()
        (root / ".project").write_text(self.project + "\n")
        artifacts = {
            "ops15Archive": self.artifacts["ops15-archive.tar.gz"],
            "ops15Bundle": self.artifacts["ops15-attestation.sigstore.jsonl"],
            "ops16Archive": self.artifacts["ops16-archive.tar.gz"],
            "ops16Bundle": self.artifacts["ops16-attestation.sigstore.jsonl"],
            "installResult": self.artifacts["historical-install-result-projection.json"],
        }
        conflicting = dict(artifacts, ops16Bundle=b"substituted attestation")
        with (
            patch.object(deploy, "FIRST_OPERATIONS_TRANSITION", self.case),
            self.assertRaisesRegex(deploy.DeploymentBlocked, "differs from the exact approved case"),
        ):
            deploy._persist_first_operations_edge_reconciliation(
                root, {"installationId": self.project}, conflicting,
            )
        self.assertFalse((root / deploy.OPERATIONS_RETROSPECTIVE_HISTORY).exists())


class FirstOperationsEdgeReconciliationTest(Fixture):
    """The whole one-installation command, on an installation whose first edge has no journal.

    Archives, inventories, records, journals and configuration are real files. Only Docker, the operator's
    terminal and the signature service are replaced.
    """

    VERSIONS = ("ops-15", "ops-16", "ops-17", "ops-18")
    RECOVERY_MANAGER = "ops-18"

    def published(self, version, predecessor):
        """Return the archive and attestation bundle of one Operations version."""
        contents = {name: b"# " + version.encode() + b"\n" for name in deploy.operations.FILES}
        files = {name: hashlib.sha256(raw).hexdigest() for name, raw in contents.items()}
        manifest = {
            "schemaVersion": deploy.operations.SCHEMA_VERSION, "operationsVersion": version,
            "source": {"repository": deploy.REPOSITORY, "sha": "a" * 40,
                       "workflow": {"path": deploy.OPERATIONS_WORKFLOW, "sha": "a" * 40}},
            "files": files,
            "controlSetSha256": deploy.operations.control_set_digest(
                {name: files[name] for name in deploy.operations.ENTRY_POINTS}),
            "predecessors": [{"kind": "operations", "operationsManifestSha256": predecessor}],
            "applicationTargets": [self.target],
        }
        members = {**contents, deploy.operations.MANIFEST_NAME: json.dumps(manifest, sort_keys=True).encode()}
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz") as archive:
            for name, raw in members.items():
                member = tarfile.TarInfo(name)
                member.size = len(raw)
                archive.addfile(member, io.BytesIO(raw))
        return stream.getvalue(), b"bundle of " + version.encode()

    def private(self, relative, raw):
        path = self.root / relative
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_bytes(raw)
        path.chmod(0o600)
        return path

    def setUp(self):
        super().setUp()
        # Hundreds of small synthetic files are written per test; their durability is not under test.
        self.enterContext(patch.object(os, "fsync"))
        self.fresh = deploy.maintenance._fresh_cutover_module()
        self.services = dict(zip(deploy.maintenance.SERVICES, (c * 64 for c in "12345")))
        self.volumes = {name: c * 64 for name, c in zip(runtime_identity.VOLUMES, "6789")}
        release_raw = self.application()
        # As published: the signed release manifest and the candidate name the same digests differently.
        self.runtime_manifest = json.loads(release_raw)
        images = self.runtime_manifest["artifacts"]["images"]
        images.update({name: image.replace("-release-", "-development-") for name, image in images.items()})
        self.release = hashlib.sha256(release_raw).hexdigest()
        self.target = {"channel": "DEVELOPMENT", "candidateManifestSha256": self.candidate,
                       "releaseManifestSha256": self.release}
        self.install_files(release_raw)
        self.publish_chain()
        self.activate_v109()
        self.record_pre_fence_operation()
        self.snapshot = {"releaseManifestSha256": self.release, "candidateManifestSha256": self.candidate,
                         "containers": self.services, "volumeIdentities": self.volumes}
        for version in self.VERSIONS[2:]:
            self.journal(version)
        self.addCleanup(setattr, deploy, "__file__", deploy.__file__)
        self.select(self.RECOVERY_MANAGER)
        self.case = {
            **deploy.FIRST_OPERATIONS_TRANSITION, "installationId": self.project,
            "activationEvidenceSha256": hashlib.sha256(self.activation_raw).hexdigest(),
            "sourceStableManifestSha256": "d" * 64, "applicationReleaseManifestSha256": self.release,
            "applicationCandidateManifestSha256": self.candidate,
            "applicationCoreArtifactSha256": self.core, "migrationFingerprint": "c" * 64,
            "predecessor": self.pinned("ops-15"), "successor": self.pinned("ops-16"),
            "historicalInstallResult": {
                "installationId": self.project, "operationsVersion": "ops-16", "previousState": "SELECTED",
                "operationsManifestSha256": self.digests["ops-16"], "result": "INSTALLED"},
        }
        self.replace_external_systems()

    def application(self):
        """Choose the active V109 candidate and return its release manifest."""
        self.core, self.candidate = "e" * 64, "b" * 64
        return json.dumps({
            "releaseVersion": "v0.0.0-dev.50353398255",
            "artifacts": {"images": {name: f"ghcr.io/example/x-release-{name}@sha256:{digest}" for name, digest in (
                ("core", self.core), ("ai-engine", "f" * 64), ("frontend", "1" * 64))}},
            "infrastructure": {"images": {}},
        }, sort_keys=True).encode()

    def install_files(self, release_raw):
        self.private(f"releases/{self.release}/release-manifest.json", release_raw)
        for name in ("compose.yaml", "compose-maintenance.yaml"):
            self.private(f"releases/{self.release}/{name}", b"services: {}\n")
        for name in ("postgres-init.sh", "keycloak-secrets.sh", "keycloak/devlog-realm.json", "secrets/example"):
            self.private(name, b"input\n")
        self.private(".active-release", (self.release + "\n").encode())

    def publish_chain(self):
        self.artifacts, self.digests, self.manifests = {}, {}, {}
        predecessor = "13fec7671abe6b9e218b460968bd5dd23625a24a12450d17b56bc920f612288f"
        for version in self.VERSIONS:
            archive, bundle = self.published(version, predecessor)
            path = self.root.parent / f"{version}.tar.gz"
            path.write_bytes(archive)
            self.root.parent.joinpath(f"{version}.jsonl").write_bytes(bundle)
            staged = self.root.parent / version
            raw = deploy.operations.extract_archive(path, staged)
            predecessor = hashlib.sha256(raw).hexdigest()
            shutil.copytree(staged, self.root / deploy.operations.VERSIONS_DIR / predecessor)
            self.artifacts[version] = archive, bundle
            self.digests[version] = predecessor
            self.manifests[version] = json.loads(raw)

    def pinned(self, version):
        archive, bundle = self.artifacts[version]
        return {"version": version, "manifestSha256": self.digests[version],
                "archiveSha256": hashlib.sha256(archive).hexdigest(),
                "attestationBundleSha256": hashlib.sha256(bundle).hexdigest(),
                "sourceSha": self.manifests[version]["source"]["sha"], "workflowRunId": "1"}

    def activate_v109(self):
        components = {name: "2" * 64 for name in (
            "ai-engine", "frontend", "mcpSha256", "standaloneSha256", "postgresImageSha256",
            "keycloakImageSha256")}
        permit = {
            "schemaVersion": 1, "permitId": "3" * 32, "installationId": self.project,
            "sourceManifestSha256": "d" * 64, "candidateManifestSha256": self.candidate,
            "targetManifestSha256": self.release, "operationsManifestSha256": self.digests["ops-15"],
            "predecessorManifestSha256": "d" * 64,
            "backupSetId": deploy.FIRST_OPERATIONS_TRANSITION["backupSetId"],
            "compatibilityEvidenceSha256": "4" * 64, "confirmationSha256": "5" * 64, "state": "CONSUMED",
        }
        permit["permitSha256"] = deploy.source_update_permit_digest(permit)
        record = {
            "recordVersion": deploy.maintenance.RECORD_VERSION, "installationId": self.project,
            "operationId": deploy.FIRST_OPERATIONS_TRANSITION["activationOperationId"],
            "source": {"manifestSha256": "d" * 64, "releaseVersion": "v0.4.0-rc.23",
                       "components": {**components, "core": "7" * 64}},
            "target": {"manifestSha256": self.release, "releaseVersion": "v0.0.0-dev.50353398255",
                       "components": {**components, "core": self.core},
                       "distribution": {
                           "channel": "DEVELOPMENT", "candidateManifestSha256": self.candidate,
                           "payloadDigest": "sha256:" + "8" * 64, "compatibilityEvidenceSha256": "4" * 64,
                           "sourceRevision": "9" * 40, "verificationEvidenceSha256": "a" * 64,
                           "operationsManifestSha256": self.digests["ops-15"],
                           "installationScope": "ONE_TIME_SOURCE_UPDATE", "predecessorManifestSha256": "d" * 64,
                           "sourceUpdatePermitSha256": permit["permitSha256"]}},
            "lastProvenStage": "VERIFIED", "backupSetId": permit["backupSetId"], "migration": "SUCCEEDED",
            "outcome": "SUCCEEDED", "verifiedContainers": self.services, "sourceUpdatePermit": permit,
        }
        self.activation = record
        self.activation_raw = (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode()
        self.private(".source-update-receipt.json", self.activation_raw)
        self.private(deploy.maintenance.RECORD_NAME, self.activation_raw)

    def record_pre_fence_operation(self):
        """It ran on rc.23 with ops-11: its containers and configuration can never be observed again."""
        self.cutover = {
            "operationId": "84942b15-df32-4bdb-aa2e-69298cabab4c", "outcome": "FAILED_PRE_BOUNDARY",
            "stages": [{"stage": "MAINTENANCE_LOCKED"}],
            "binding": {"installationId": self.project, "sourceVolumeIdentity": self.volumes["postgres-data"],
                        "sourceContainersSha256": "0" * 64, "sourceConfigurationSha256": "0" * 64},
        }
        journal = self.private(self.fresh.JOURNAL_NAME, json.dumps(self.cutover).encode())
        receipt = self.fresh.pre_fence_receipt_path(self.root, self.cutover)
        self.pre_fence = {
            "version": 1, "operationId": self.cutover["operationId"], "result": "SOURCE_NEVER_FENCED",
            "failedJournalSha256": hashlib.sha256(journal.read_bytes()).hexdigest(),
            "configurationSha256": "0" * 64,
            "sourceObservation": {"runningIdentitySha256": "0" * 64, "backupPathSha256": "0" * 64,
                                  "volumeIdentities": self.volumes, "observedAt": 1},
        }
        self.receipt = self.private(receipt.relative_to(self.root), json.dumps(self.pre_fence).encode())

    def journal(self, version, root=None):
        root = root or self.root
        predecessor = self.VERSIONS[self.VERSIONS.index(version) - 1]
        path = deploy._begin_operations_transition(
            root, self.digests[predecessor], self.digests[version],
            self.root.parent / f"{version}.tar.gz", self.root.parent / f"{version}.jsonl",
            self.manifests[version], self.snapshot)
        deploy._complete_operations_transition(root, path, self.snapshot, "INSTALLED")

    def select(self, version):
        for name in deploy.operations.ENTRY_POINTS:
            deploy.operations._write_atomic(self.root / name, deploy.operations.shim_bytes(name), 0o755)
        deploy.operations.activate(self.root, self.digests[version])
        manager = self.root / deploy.operations.VERSIONS_DIR / self.digests[version] / "deploy.py"
        deploy.__file__ = str(manager)

    def replace_external_systems(self):
        historical = SimpleNamespace(_target_service_rows=lambda project: [])
        identity = SimpleNamespace(volume_inventory=lambda project: self.volumes, VOLUMES=runtime_identity.VOLUMES)
        siblings = {"historical_migration": historical, "runtime_identity": identity}
        real_sibling = self.fresh.sibling
        self.enterContext(patch.object(
            self.fresh, "sibling", side_effect=lambda name: siblings.get(name) or real_sibling(name)))
        self.enterContext(patch.object(self.fresh, "read_journal", side_effect=lambda root: self.cutover))
        self.enterContext(patch.object(self.fresh, "verify_no_storage_users"))
        self.enterContext(patch.object(deploy.maintenance, "_fresh_cutover_module", return_value=self.fresh))
        self.enterContext(patch.object(deploy.maintenance, "assert_available"))
        self.enterContext(patch.object(deploy.maintenance, "acquire", side_effect=lambda *a, **k: os.dup(0)))
        self.enter("FIRST_OPERATIONS_TRANSITION", self.case)
        self.enter("_verify_original_v109_runtime_identity")
        self.enter("active_development_target", return_value=deploy.VerifiedTarget(
            "DEVELOPMENT", self.runtime_manifest, b"", self.release, "sha256:" + self.candidate, None, None, None))
        self.enter("database_fingerprint", return_value="c" * 64)
        self.enter("target_from_operation_record", return_value=(self.runtime_manifest, None))
        candidate = {"artifacts": {name: {"reference": image, "digest": image.partition("@")[2]}
                                   for name, image in self.runtime_manifest["artifacts"]["images"].items()}}
        self.enterContext(patch.object(deploy.development_candidate, "verify_candidate",
                                       side_effect=lambda directory: (candidate, "sha256:" + directory.name)))
        self.enter("observe_target", side_effect=lambda *a, **k: {
            name: {"ID": value} for name, value in self.services.items()})
        self.enter("_operations_runtime_snapshot", side_effect=lambda root: self.snapshot)
        self.provenance = self.replace_signature_service()

    def replace_signature_service(self):
        return self.enter("verify_operations_provenance")

    def reconcile(self, answer=None):
        paths = []
        for version in ("ops-15", "ops-16"):
            paths += [self.root.parent / f"{version}.tar.gz", self.root.parent / f"{version}.jsonl"]
        phrase = f"RECONCILE FIRST OPERATIONS EDGE {self.project} {self.digests['ops-16']}"
        with patch("builtins.input", return_value=answer or phrase), patch("builtins.print"):
            return deploy.reconcile_first_operations_transition(str(self.root), *map(str, paths))

    def continuity(self):
        chain = deploy.verify_operations_successor_continuity(self.root, self.activation)
        return [item["successorManifestSha256"] for item in chain]

    def expected_chain(self):
        return [self.digests[version] for version in reversed(self.VERSIONS[1:])]

    def assert_nothing_written(self):
        self.assertFalse((self.root / deploy.OPERATIONS_RETROSPECTIVE_HISTORY).exists())

    def test_a_later_manager_reconciles_the_edge_and_continuity_accepts_it(self):
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "."):
            self.continuity()
        result = self.reconcile()
        self.assertEqual(result["result"], "RECONCILED")
        record = result["record"]
        self.assertEqual(record["recoveryManagerManifestSha256"], self.digests[self.RECOVERY_MANAGER])
        self.assertEqual(
            record["recoveryObservation"]["configurationSha256"],
            self.fresh.configuration_digest(self.root, self.fresh.sibling("recovery")))
        self.assertEqual(self.continuity(), self.expected_chain())
        self.assertEqual(self.reconcile()["result"], "ALREADY_RECONCILED")

    def test_continuity_survives_the_cutover_and_a_later_update(self):
        self.reconcile()
        record = self.root / deploy.maintenance.RECORD_NAME
        # The capture made for the cutover does not carry this record; the update that follows writes its own.
        captured = {name for name, _ in recovery_entries(self.root)}
        self.assertNotIn(f"installation/{record.name}", captured)
        self.assertIn("installation/.source-update-receipt.json", captured)
        self.assertIn(f"installation/{deploy.OPERATIONS_RETROSPECTIVE_HISTORY}/{self.digests['ops-16']}"
                      "/reconciliation.json", captured)
        record.unlink()
        self.assertEqual(self.continuity(), self.expected_chain())
        self.private(record.name, b'{"operationId":"another update"}\n')
        self.assertEqual(self.continuity(), self.expected_chain())

    def test_continuity_authenticates_each_transition_once(self):
        self.reconcile()
        self.provenance.reset_mock()
        self.continuity()
        self.assertEqual(self.provenance.call_count, len(self.VERSIONS))

    def test_one_refused_transition_refuses_the_whole_chain_in_sequence_or_in_parallel(self):
        self.reconcile()
        genuine = self.provenance.side_effect
        for session in (None, "60"):
            for refused in self.VERSIONS:
                with self.subTest(session=session, refused=refused), patch.dict(os.environ):
                    os.environ.pop(deploy.development_candidate.SIGNATURE_SESSION, None)
                    if session:
                        os.environ[deploy.development_candidate.SIGNATURE_SESSION] = session

                    def provenance(archive, manifest, bundle=None):
                        self.assertTrue(archive.is_file() and bundle.is_file())
                        if manifest["operationsVersion"] == refused:
                            raise deploy.DeploymentBlocked("invalid signature")

                    self.provenance.side_effect = provenance
                    with self.assertRaisesRegex(deploy.DeploymentBlocked, "invalid signature"):
                        self.continuity()
                    self.provenance.side_effect = genuine
                    self.assertEqual(self.continuity(), self.expected_chain())

    def test_a_changed_receipt_is_refused_after_reconciliation(self):
        self.reconcile()
        changed = {**self.activation, "backupSetId": "0" * 36}
        self.private(".source-update-receipt.json", json.dumps(changed).encode())
        with self.assertRaises(deploy.DeploymentBlocked):
            self.continuity()
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "not bound to the exact activation"):
            deploy._verify_retrospective_first_operations_edge(
                self.root, self.activation, self.digests["ops-16"])

    def test_the_assessment_requires_the_operation_record_to_equal_the_receipt(self):
        changed = {**self.activation, "verifiedContainers": dict(
            zip(self.services, reversed(self.services.values())))}
        self.private(deploy.maintenance.RECORD_NAME, json.dumps(changed).encode())
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "not byte-identical"):
            self.reconcile()
        self.assert_nothing_written()

    def test_changed_containers_are_refused(self):
        self.services = {**self.services, "core": "0" * 64}
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "containers differ from the original V109"):
            self.reconcile()
        self.assert_nothing_written()

    def test_any_changed_volume_is_refused(self):
        observed = self.volumes
        for name in observed:
            with self.subTest(volume=name):
                self.volumes = {**observed, name: "0" * 64}
                with self.assertRaisesRegex(deploy.DeploymentBlocked, "source volumes differ"):
                    self.reconcile()
        self.assert_nothing_written()

    def test_a_missing_intermediate_transition_is_refused(self):
        shutil.rmtree(self.root / deploy.OPERATIONS_TRANSITION_HISTORY / self.digests["ops-17"])
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "transition evidence is missing"):
            self.reconcile()
        self.assert_nothing_written()

    def test_the_edge_successor_cannot_reconcile_its_own_installation(self):
        self.select("ops-16")
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "new authenticated selected successor"):
            self.reconcile()
        self.assert_nothing_written()

    def test_a_recovery_manager_outside_the_verified_chain_is_refused(self):
        self.reconcile()
        path = (self.root / deploy.OPERATIONS_RETROSPECTIVE_HISTORY / self.digests["ops-16"]
                / "reconciliation.json")
        record = json.loads(path.read_text())
        for version in ("ops-15", "ops-16"):
            with self.subTest(manager=version):
                record["recoveryManagerManifestSha256"] = self.digests[version]
                record["recoveryObservation"]["activeOperationsManifestSha256"] = self.digests[version]
                self.private(path.relative_to(self.root), json.dumps(record).encode())
                with self.assertRaises(deploy.DeploymentBlocked):
                    self.continuity()

    def test_a_wrong_confirmation_writes_nothing(self):
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "did not match"):
            self.reconcile("yes")
        self.assert_nothing_written()


def recovery_entries(root):
    """The installation files the real capture selects, without requiring a complete installation."""
    with patch.object(recovery, "fail"):
        return recovery.installation_files(root, root.parent / "backup.age")


if __name__ == "__main__":
    unittest.main()
