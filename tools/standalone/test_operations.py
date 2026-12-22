"""Operations distribution: layout states, fail-closed refusals, resumable installs and shims.

Legacy predecessors are synthetic official-release directories built here, so the
suite does not depend on production files. The operations bundle is built from the
working tree by the real builder.
"""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "operations"))
import operations  # noqa: E402
import build_operations_bundle  # noqa: E402
import authenticated_bootstrap_predecessors  # noqa: E402
import deploy  # noqa: E402
import operations_predecessors  # noqa: E402
import prepublication_gate  # noqa: E402

LEGACY = {name: f"legacy predecessor {name}\n".encode() for name in operations.ENTRY_POINTS}
TARGET_APPLICATION = "c" * 64


def sha(data):
    return hashlib.sha256(data).hexdigest()


def make_release(root: Path, entries: dict[str, bytes], version: str = "v0.4.0-rc.1") -> Path:
    """An official-looking release directory: manifest named by its digest, package holding the entry points."""
    package = io.BytesIO()
    with tarfile.open(fileobj=package, mode="w:gz") as archive:
        for name, data in entries.items():
            info = tarfile.TarInfo(f"tools/standalone/{name}")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    package_bytes = package.getvalue()
    asset = f"devlog-deploy-{version}.tar.gz"
    raw = json.dumps({"releaseVersion": version,
                      "artifacts": {"deploymentManager": {"asset": asset, "sha256": sha(package_bytes)}}},
                     sort_keys=True).encode()
    directory = root / "releases" / sha(raw)
    directory.mkdir(parents=True)
    (directory / "release-manifest.json").write_bytes(raw)
    (directory / asset).write_bytes(package_bytes)
    return directory


def build_bundle(output: Path, legacy_dirs, predecessors=(), targets=(TARGET_APPLICATION,)) -> dict:
    # Only releases on the supported list may be predecessors; the synthetic ones are listed for this test.
    listed = [{"releaseVersion": json.loads((path / "release-manifest.json").read_bytes())["releaseVersion"],
               "manifestSha256": path.name} for path in legacy_dirs]
    with patch.object(build_operations_bundle, "load_supported_predecessors", return_value=listed):
        return _build(output, legacy_dirs, predecessors, targets)


def _build(output, legacy_dirs, predecessors, targets) -> dict:
    return build_operations_bundle.build(argparse.Namespace(
        output=str(output), version="ops-1", source_sha="a" * 40,
        workflow_path=".github/workflows/operations-release.yml", workflow_sha="b" * 40,
        legacy_release=[str(path) for path in legacy_dirs],
        operations_predecessor=list(predecessors), application_target=list(targets),
        development_target=[],
    ))


class OperationsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ops-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "installation"
        self.root.mkdir()
        (self.root / ".project").write_text("devlog-0123456789abcdef\n")
        self.legacy_dir = make_release(self.root, LEGACY)
        for name, data in LEGACY.items():
            (self.root / name).write_bytes(data)
        built = build_bundle(self.tmp / "bundle", [self.legacy_dir])
        self.archive = Path(built["archive"])
        self.manifest_bytes = None
        self.staged = self.tmp / "staged"
        self.manifest_bytes = operations.extract_archive(self.archive, self.staged)
        self.manifest = operations.read_manifest_bytes(self.manifest_bytes)
        self.digest = sha(self.manifest_bytes)

    def install(self):
        return operations.install(self.root, self.staged, self.manifest_bytes, self.manifest)

    @staticmethod
    def development(candidate, release):
        return {"channel": "DEVELOPMENT", "candidateManifestSha256": candidate * 64,
                "releaseManifestSha256": release * 64}

    def test_predecessor_compatibility_fixture_covers_every_declared_application(self):
        for targets, expected in (
            (["a" * 64], ["a" * 64]),
            ([self.development("c", "b")], ["b" * 64]),
            ([self.development("c", "b"), self.development("d", "e")], ["b" * 64, "e" * 64]),
            (["a" * 64, self.development("c", "b")], ["a" * 64, "b" * 64]),
        ):
            with self.subTest(targets=targets):
                self.assertEqual(prepublication_gate.predecessor_application_selections(
                    {"applicationTargets": targets}), expected)

    def test_predecessor_compatibility_fixture_refuses_empty_or_malformed_applications(self):
        valid = self.development("c", "b")
        for targets in (
            None, [], ["not-a-digest"], [valid, "not-a-digest"], [valid, valid], [valid, 7],
            [{"channel": "DEVELOPMENT", "releaseManifestSha256": "not-a-digest"}],
            [valid, dict(valid, channel="OTHER")],
        ):
            with self.subTest(targets=targets), self.assertRaisesRegex(
                prepublication_gate.GateFailure, "exact predecessor application identities",
            ):
                prepublication_gate.predecessor_application_selections({"applicationTargets": targets})

    def test_two_target_predecessor_is_exercised_with_each_application_active(self):
        def staged(name, version, predecessors, targets):
            # Synthetic predecessors are not on the reviewed list; only that lookup is replaced.
            with patch.object(build_operations_bundle.operations_predecessors, "resolve",
                              side_effect=lambda value: [(value, "ops-test")]):
                built = build_operations_bundle.build(argparse.Namespace(
                    output=str(self.tmp / name), version=version, source_sha="a" * 40,
                    workflow_path=".github/workflows/operations-release.yml", workflow_sha="b" * 40,
                    legacy_release=[], operations_predecessor=predecessors,
                    application_target=[], development_target=targets))
            directory = self.tmp / (name + "-staged")
            raw = operations.extract_archive(Path(built["archive"]), directory)
            return Path(built["archive"]), directory, raw, operations.read_manifest_bytes(raw)

        first, second = "c" * 64 + ":" + "b" * 64, "d" * 64 + ":" + "e" * 64
        _, directory, raw, _ = staged("two-target", "ops-3", ["f" * 64], [first, second])
        manager, predecessor = prepublication_gate.load_predecessor_manager(directory, sha(raw))
        archive, _, incoming_raw, incoming = staged("successor", "ops-4", [sha(raw)], [second])
        scratch = self.tmp / "scratch"
        scratch.mkdir()
        result = prepublication_gate.exercise_predecessor_install(
            manager, sha(raw), predecessor, archive, incoming, incoming_raw, scratch)
        self.assertEqual(result["exercisedPredecessorApplicationSelections"], ["b" * 64, "e" * 64])
        self.assertEqual(result["selectedIncomingOperationsManifestSha256"], sha(incoming_raw))
        self.assertEqual(
            sorted((path / ".active-release").read_text().strip()
                   for path in scratch.glob("*/predecessor-selected-installation")),
            ["b" * 64, "e" * 64])

    def test_application_targets_keep_stable_and_development_identities_disjoint(self):
        manifest = dict(self.manifest)
        candidate, embedded = "d" * 64, "e" * 64
        manifest["applicationTargets"] = [
            TARGET_APPLICATION,
            {"channel": "DEVELOPMENT", "candidateManifestSha256": candidate,
             "releaseManifestSha256": embedded},
        ]
        operations.validate_manifest(manifest)
        self.assertTrue(operations.declares_application_target(
            manifest, channel="STABLE", manifest_sha256=TARGET_APPLICATION,
        ))
        self.assertFalse(operations.declares_application_target(
            manifest, channel="DEVELOPMENT", manifest_sha256=TARGET_APPLICATION,
            candidate_sha256=candidate,
        ))
        self.assertTrue(operations.declares_application_target(
            manifest, channel="DEVELOPMENT", manifest_sha256=embedded,
            candidate_sha256=candidate,
        ))
        self.assertFalse(operations.declares_application_target(
            manifest, channel="DEVELOPMENT", manifest_sha256=embedded,
            candidate_sha256="f" * 64,
        ))

    def test_application_targets_reject_development_wildcards_and_duplicate_pairs(self):
        manifest = dict(self.manifest)
        target = {
            "channel": "DEVELOPMENT", "candidateManifestSha256": "d" * 64,
            "releaseManifestSha256": "e" * 64,
        }
        manifest["applicationTargets"] = [target]
        operations.validate_manifest(manifest)
        manifest["applicationTargets"] = [{**target, "candidateManifestSha256": "*"}]
        with self.assertRaises(operations.OperationsError):
            operations.validate_manifest(manifest)
        manifest["applicationTargets"] = [target, target]
        with self.assertRaises(operations.OperationsError):
            operations.validate_manifest(manifest)

    def test_operations_builder_emits_exact_typed_development_target(self):
        output = self.tmp / "development-ops"
        args = argparse.Namespace(
            output=str(output), version="ops-2", source_sha="a" * 40,
            workflow_path=".github/workflows/operations-release.yml",
            workflow_sha="b" * 40, legacy_release=[],
            operations_predecessor=[self.digest],
            application_target=[],
            development_target=["d" * 64 + ":" + "e" * 64],
            local_candidate=True,
        )
        built = build_operations_bundle.build(args)
        archive = Path(built["archive"])
        extracted = self.tmp / "development-ops-extracted"
        raw = operations.extract_archive(archive, extracted)
        manifest = operations.read_manifest_bytes(raw)
        self.assertEqual(manifest["applicationTargets"], [{
            "channel": "DEVELOPMENT",
            "candidateManifestSha256": "d" * 64,
            "releaseManifestSha256": "e" * 64,
        }])
    def _fail_post_activation(self, staged, raw, manifest):
        real_activate = operations.activate

        def activate_then_write_bytecode(root, digest):
            real_activate(root, digest)
            if digest == sha(raw):
                cache = root / operations.VERSIONS_DIR / digest / "__pycache__"
                cache.mkdir()
                (cache / "deploy.cpython-312.pyc").write_bytes(b"generated\n")

        with patch.object(operations, "activate", side_effect=activate_then_write_bytecode):
            with self.assertRaisesRegex(operations.OperationsError, "post-activation verification"):
                operations.install(self.root, staged, raw, manifest)

    def test_a_failed_post_activation_check_restores_a_legacy_predecessor_exactly(self):
        before = {name: (self.root / name).read_bytes() for name in operations.ENTRY_POINTS}
        self._fail_post_activation(self.staged, self.manifest_bytes, self.manifest)
        state = operations.classify(self.root)
        self.assertEqual(state.state, "LEGACY")
        self.assertEqual(state.control_set, operations.control_set_digest(
            {name: sha(data) for name, data in LEGACY.items()}))
        self.assertEqual({name: (self.root / name).read_bytes() for name in operations.ENTRY_POINTS}, before)
        self.assertFalse((self.root / operations.SELECTOR).exists())

    def test_a_failed_post_activation_check_restores_a_partial_install_to_its_predecessor(self):
        predecessor = operations.control_set_digest({name: sha(data) for name, data in LEGACY.items()})
        operations.preserve_legacy(self.root, predecessor)
        operations._write_atomic(self.root / operations.ENTRY_POINTS[0],
                                 operations.shim_bytes(operations.ENTRY_POINTS[0]), 0o755)
        self.assertEqual(operations.classify(self.root).state, "PARTIAL")
        self._fail_post_activation(self.staged, self.manifest_bytes, self.manifest)
        state = operations.classify(self.root)
        self.assertEqual((state.state, state.control_set), ("LEGACY", predecessor))
        for name, data in LEGACY.items():
            self.assertEqual((self.root / name).read_bytes(), data)

    def test_a_predecessor_proven_by_its_own_package_is_recognized_as_legacy(self):
        state = operations.classify(self.root)
        self.assertEqual(state.state, "LEGACY")
        self.assertEqual(state.control_set, operations.control_set_digest(
            {name: sha(data) for name, data in LEGACY.items()}))

    def test_install_selects_the_version_and_a_repeat_is_a_no_op(self):
        result = self.install()
        self.assertEqual(result["result"], "INSTALLED")
        self.assertEqual(result["previousState"], "LEGACY")
        state = operations.classify(self.root)
        self.assertEqual((state.state, state.digest), ("SELECTED", self.digest))
        self.assertEqual(self.install()["result"], "ALREADY_SELECTED")

    def test_predecessor_controls_are_preserved_for_restoration(self):
        self.install()
        preserved = self.root / operations.ROLLBACK_DIR / operations.control_set_digest(
            {name: sha(data) for name, data in LEGACY.items()})
        for name, data in LEGACY.items():
            self.assertEqual((preserved / name).read_bytes(), data)

    def test_root_entry_points_become_fixed_shims_of_the_selected_version(self):
        self.install()
        for name in operations.ENTRY_POINTS:
            self.assertEqual((self.root / name).read_bytes(), operations.shim_bytes(name))

    def test_unknown_root_controls_fail_closed(self):
        (self.root / "compose.sh").write_bytes(b"locally modified\n")
        with self.assertRaisesRegex(operations.OperationsError, "unknown or locally modified"):
            operations.classify(self.root)
        with self.assertRaises(operations.OperationsError):
            self.install()

    def test_a_tampered_selected_version_is_refused(self):
        self.install()
        (self.root / "operations" / self.digest / "backup.sh").write_text("# edited\n")
        with self.assertRaisesRegex(operations.OperationsError, "digest does not match"):
            operations.classify(self.root)

    def test_an_extra_file_in_a_selected_version_is_refused(self):
        self.install()
        (self.root / "operations" / self.digest / "rogue.sh").write_text("exit 0\n")
        with self.assertRaisesRegex(operations.OperationsError, "inventory does not match"):
            operations.classify(self.root)

    def test_an_undeclared_predecessor_is_refused_without_changing_the_installation(self):
        other = make_release(self.tmp / "other", {name: b"other\n" for name in operations.ENTRY_POINTS},
                             version="v0.4.0-rc.9")
        built = build_bundle(self.tmp / "undeclared", [other])
        staged = self.tmp / "undeclared-staged"
        raw = operations.extract_archive(Path(built["archive"]), staged)
        manifest = operations.read_manifest_bytes(raw)
        before = {name: (self.root / name).read_bytes() for name in operations.ENTRY_POINTS}
        with self.assertRaisesRegex(operations.OperationsError, "does not declare"):
            operations.install(self.root, staged, raw, manifest)
        self.assertEqual({name: (self.root / name).read_bytes() for name in operations.ENTRY_POINTS}, before)
        self.assertFalse((self.root / operations.SELECTOR).exists())

    def test_an_interrupted_install_resumes_to_the_selected_version(self):
        predecessor = operations.control_set_digest({name: sha(data) for name, data in LEGACY.items()})
        operations.preserve_legacy(self.root, predecessor)
        operations._write_atomic(self.root / operations.ENTRY_POINTS[0],
                                 operations.shim_bytes(operations.ENTRY_POINTS[0]), 0o755)
        self.assertEqual(operations.classify(self.root).state, "PARTIAL")
        result = self.install()
        self.assertEqual(result["previousState"], "PARTIAL")
        self.assertEqual(operations.classify(self.root).digest, self.digest)

    def test_an_interrupted_install_with_a_modified_remaining_file_still_fails_closed(self):
        predecessor = operations.control_set_digest({name: sha(data) for name, data in LEGACY.items()})
        operations.preserve_legacy(self.root, predecessor)
        operations._write_atomic(self.root / operations.ENTRY_POINTS[0],
                                 operations.shim_bytes(operations.ENTRY_POINTS[0]), 0o755)
        (self.root / operations.ENTRY_POINTS[1]).write_bytes(b"edited between attempts\n")
        with self.assertRaises(operations.OperationsError):
            operations.classify(self.root)

    def test_a_tampered_predecessor_package_is_not_provenance(self):
        package = next(self.legacy_dir.glob("devlog-deploy-*.tar.gz"))
        package.write_bytes(package.read_bytes() + b"tampered")
        self.assertEqual(operations.retained_legacy_control_sets(self.root), {})
        with self.assertRaises(operations.OperationsError):
            operations.classify(self.root)

    def test_an_archive_with_an_unexpected_member_is_refused(self):
        rogue = self.tmp / "rogue.tar.gz"
        with tarfile.open(rogue, "w:gz") as archive:
            info = tarfile.TarInfo("../escape.sh")
            info.size = 2
            archive.addfile(info, io.BytesIO(b"x\n"))
        with self.assertRaisesRegex(operations.OperationsError, "unexpected member"):
            operations.extract_archive(rogue, self.tmp / "rogue")

    def test_an_archive_missing_a_file_is_refused(self):
        partial = self.tmp / "partial.tar.gz"
        with tarfile.open(partial, "w:gz") as archive:
            for name in operations.FILES[:-1]:
                info = tarfile.TarInfo(name)
                data = self.staged.joinpath(name).read_bytes()
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
        with self.assertRaises(operations.OperationsError):
            operations.extract_archive(partial, self.tmp / "partial")

    def test_the_bundle_is_deterministic(self):
        first = build_bundle(self.tmp / "first", [self.legacy_dir])
        second = build_bundle(self.tmp / "second", [self.legacy_dir])
        self.assertEqual(first["archiveSha256"], second["archiveSha256"])
        self.assertEqual(first["operationsManifestSha256"], second["operationsManifestSha256"])

    def test_manifest_rejects_duplicate_keys_and_inconsistent_control_digests(self):
        with self.assertRaisesRegex(operations.OperationsError, "duplicate"):
            operations.read_manifest_bytes(b'{"schemaVersion": 1, "schemaVersion": 1}')
        manifest = json.loads(self.manifest_bytes)
        manifest["controlSetSha256"] = "0" * 64
        with self.assertRaisesRegex(operations.OperationsError, "control-set digest"):
            operations.validate_manifest(manifest)

    def test_a_manifest_rejects_a_predecessor_kind_it_does_not_know(self):
        manifest = json.loads(self.manifest_bytes)
        manifest["predecessors"] = [{"kind": "anything", "controlSetSha256": "1" * 64}]
        with self.assertRaisesRegex(operations.OperationsError, "predecessor"):
            operations.validate_manifest(manifest)


class ShimTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="ops-shim-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.version = self.root / "operations" / ("e" * 64)
        self.version.mkdir(parents=True)
        # A real versioned directory always holds its manifest; the stub mirrors that.
        (self.version / "operations-manifest.json").write_text("{}\n")
        for name in operations.ENTRY_POINTS:
            (self.root / name).write_bytes(operations.shim_bytes(name))
            (self.root / name).chmod(0o755)
            stub = self.version / name
            stub.write_text(
                "#!/usr/bin/env bash\nprintf '%s|%s|%s\\n' \"$DEVLOG_INSTALL_ROOT\" \"$(basename \"$0\")\" \"$*\"\n"
                if name.endswith(".sh") else
                "import os, sys\nprint(os.environ['DEVLOG_INSTALL_ROOT'], os.path.basename(__file__), *sys.argv[1:], sep='|')\n"
            )
            stub.chmod(0o755)

    def select(self, text):
        (self.root / operations.SELECTOR).write_text(text + "\n")

    def test_shell_shim_routes_to_the_selected_version_with_the_installation_root(self):
        self.select("e" * 64)
        result = subprocess.run([str(self.root / "compose.sh"), "ps", "--all"], capture_output=True, text=True,
                                check=True)
        self.assertEqual(result.stdout.strip(), f"{self.root}|compose.sh|ps --all")

    def test_python_shim_routes_to_the_selected_version_with_isolated_interpreter(self):
        self.select("e" * 64)
        result = subprocess.run([sys.executable, "-I", str(self.root / "maintenance.py"), "compose-guard", "x"],
                                capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), f"{self.root}|maintenance.py|compose-guard|x")

    def test_shims_refuse_without_a_selector_or_with_a_malformed_one(self):
        for text in (None, "../escape", "E" * 64, "f" * 64):
            with self.subTest(selector=text):
                selector = self.root / operations.SELECTOR
                if selector.exists():
                    selector.unlink()
                if text is not None:
                    self.select(text)
                result = subprocess.run([str(self.root / "compose.sh")], capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Installation blocked", result.stderr)

    def test_a_selector_naming_an_incomplete_version_refuses(self):
        self.select("d" * 64)
        result = subprocess.run([str(self.root / "backup.sh")], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("incomplete", result.stderr)

    def test_a_versioned_directory_cannot_be_used_as_an_installation_root(self):
        # The real script, not a stub: scripts run from inside a versioned directory require DEVLOG_INSTALL_ROOT.
        script = self.version / "compose.sh"
        shutil.copy(HERE / "compose.sh", script)
        script.chmod(0o755)
        result = subprocess.run([str(script)], capture_output=True, text=True, env={
            k: v for k, v in os.environ.items() if k != "DEVLOG_INSTALL_ROOT"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("requires DEVLOG_INSTALL_ROOT", result.stderr)

    def test_shim_content_is_fixed_per_entry_point_and_names_its_own_target(self):
        for name in operations.ENTRY_POINTS:
            self.assertEqual(operations.shim_bytes(name), operations.shim_bytes(name))
            self.assertIn(name.encode(), operations.shim_bytes(name))
            self.assertNotIn(b"__NAME__", operations.shim_bytes(name))


class SelectedOperationsGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ops-gate-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "installation"
        self.root.mkdir()
        (self.root / ".project").write_text("devlog-0123456789abcdef\n")
        legacy_dir = make_release(self.root, LEGACY)
        for name, data in LEGACY.items():
            (self.root / name).write_bytes(data)
        built = build_bundle(self.tmp / "bundle", [legacy_dir])
        staged = self.tmp / "staged"
        raw = operations.extract_archive(Path(built["archive"]), staged)
        self.digest = sha(raw)
        operations.install(self.root, staged, raw, operations.read_manifest_bytes(raw))

    def test_a_legacy_installation_is_refused_with_an_install_instruction(self):
        shutil.rmtree(self.root / operations.VERSIONS_DIR)
        (self.root / operations.SELECTOR).unlink()
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "install a verified operations bundle"):
            deploy.require_selected_operations(self.root)

    def test_another_copy_of_the_manager_is_refused(self):
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "selected operations version"):
            deploy.require_selected_operations(self.root)

    def test_the_selected_manager_is_accepted_and_an_undeclared_target_is_refused(self):
        selected = self.root / operations.VERSIONS_DIR / self.digest
        with patch.object(deploy, "__file__", str(selected / "deploy.py")):
            state = deploy.require_selected_operations(self.root, TARGET_APPLICATION)
            self.assertEqual(state["state"], "SELECTED")
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "does not declare this application"):
                deploy.require_selected_operations(self.root, "9" * 64)

    def test_an_installation_with_a_pending_operation_refuses_operations_changes(self):
        with patch.object(deploy.maintenance, "read_record", return_value={
                "outcome": "UNKNOWN", "lastProvenStage": "TARGET_IMAGES_READY"}):
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "pending"):
                deploy.assert_no_pending_operation(self.root)

    def test_a_provenance_failure_changes_nothing(self):
        def refuse(archive, manifest, bundle=None):
            raise deploy.DeploymentBlocked("operations provenance verification failed")
        other_root = self.tmp / "other"
        other_root.mkdir()
        (other_root / ".project").write_text("devlog-0123456789abcdef\n")
        legacy = make_release(other_root, LEGACY)
        for name, data in LEGACY.items():
            (other_root / name).write_bytes(data)
        built = build_bundle(self.tmp / "other-bundle", [legacy])
        with patch.object(deploy.maintenance, "acquire", return_value=os.open(os.devnull, os.O_RDONLY)):
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "provenance"):
                deploy.install_operations(str(other_root), built["archive"], verify_provenance=refuse)
        self.assertFalse((other_root / operations.SELECTOR).exists())
        self.assertFalse((other_root / operations.VERSIONS_DIR).exists())


class ProvenanceCommandTest(unittest.TestCase):
    manifest = {"source": {"sha": "a" * 40, "repository": deploy.REPOSITORY,
                           "workflow": {"sha": "b" * 40, "path": deploy.OPERATIONS_WORKFLOW}}}

    def test_provenance_refuses_when_attestation_verification_fails(self):
        failed = subprocess.CompletedProcess(["gh"], 1, stdout="", stderr="no attestation")
        with patch.object(deploy.subprocess, "run", return_value=failed):
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "verification failed"):
                deploy.verify_operations_provenance(Path("/nonexistent.tar.gz"), self.manifest)

    def test_provenance_requires_the_operations_signer_and_predicate(self):
        ok = subprocess.CompletedProcess(["gh"], 0, stdout=json.dumps([{"ok": True}]), stderr="")
        with patch.object(deploy.subprocess, "run", return_value=ok) as run:
            deploy.verify_operations_provenance(Path("/x.tar.gz"), self.manifest)
        command = run.call_args.args[0]
        self.assertIn(f"{deploy.REPOSITORY}/{deploy.OPERATIONS_WORKFLOW}", command)
        self.assertIn(deploy.OPERATIONS_PREDICATE, command)
        self.assertIn("b" * 40, command)
        self.assertIn("--deny-self-hosted-runners", command)

    def test_an_empty_attestation_result_is_refused(self):
        empty = subprocess.CompletedProcess(["gh"], 0, stdout="[]", stderr="")
        with patch.object(deploy.subprocess, "run", return_value=empty):
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "no attestation"):
                deploy.verify_operations_provenance(Path("/x.tar.gz"), self.manifest)

    def test_local_candidate_is_refused_before_attestation_lookup(self):
        manifest = {"source": dict(self.manifest["source"], repository=operations.LOCAL_CANDIDATE_REPOSITORY)}
        with patch.object(deploy.subprocess, "run") as run:
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "official release workflow"):
                deploy.verify_operations_provenance(Path("/x.tar.gz"), manifest)
        run.assert_not_called()


class ImmutableVersionTest(unittest.TestCase):
    """A running operations version must not gain files: its inventory is verified exactly."""

    def test_manager_and_entry_points_never_write_bytecode_into_their_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            version = Path(directory) / "operations" / "v"
            version.mkdir(parents=True)
            for name in ("deploy.py", "maintenance.py", "operations.py", "verify_manifest.py",
                          "release.py", "ghcr.py", "development_candidate.py",
                          "check_content.py", "recovery.py",
                          "schema_contract.py", "installation_identity.py", "lazy_schema_contract.json",
                          "lazy_schema_variants.json"):
                source = HERE / name if (HERE / name).exists() else HERE.parent / "release" / name
                shutil.copyfile(source, version / name)
            before = sorted(path.name for path in version.iterdir())
            completed = subprocess.run(
                [sys.executable, "-I", "-B", str(version / "deploy.py"), "--help"],
                capture_output=True, text=True, check=False, timeout=120,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(sorted(path.name for path in version.iterdir()), before)
            self.assertFalse((version / "__pycache__").exists())

    def test_every_python_launch_of_the_entry_points_suppresses_bytecode(self):
        for name in ("compose.sh", "backup.sh", "recover.sh"):
            text = (HERE / name).read_text(encoding="utf-8")
            for line in text.splitlines():
                if "python3 -I" in line and '"$ops/' in line:
                    self.assertIn("-I -B", line, f"{name}: {line.strip()}")
        shim = operations._PYTHON_SHIM
        self.assertIn('"-I", "-B"', shim)


OPS1_FIXTURE = HERE / "fixtures" / "operations" / "devlog-operations-ops-1.tar.gz"
OPS1_ARCHIVE_SHA256 = "9d2cb0eb076e1a9b0022e14a7d9ba105c979b0a42f40aeaba14637a58d1d12d0"
OPS1_MANIFEST_SHA256 = "75bc8763ab79676cbfa9d3f30ca1588f0e851d594a5170cb2a3eb5ff41f9ed35"


def forged_archive(directory: Path, version: str, contents: dict[str, bytes], predecessors: list[dict],
                   schema_version: int = operations.SCHEMA_VERSION) -> tuple[Path, bytes]:
    """An operations archive built from arbitrary contents, with an accurately computed manifest.

    Used to exercise transitions the real builder never produces (removed files, unsupported
    schema versions, missing capabilities). The manifest is still computed from the contents,
    so these archives are well-formed; only the transition under test is unusual.
    """
    files = {name: sha(data) for name, data in contents.items()}
    manifest = {
        "schemaVersion": schema_version,
        "operationsVersion": version,
        "source": {"repository": "Hopeful117/devlog-ai", "sha": "a" * 40,
                   "workflow": {"path": ".github/workflows/operations-release.yml", "sha": "b" * 40}},
        "files": files,
        "controlSetSha256": operations.control_set_digest({n: files[n] for n in operations.ENTRY_POINTS})
        if all(n in files for n in operations.ENTRY_POINTS) else "0" * 64,
        "predecessors": predecessors,
        "applicationTargets": [TARGET_APPLICATION],
    }
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    archive = directory / f"devlog-operations-{version}.tar.gz"
    directory.mkdir(parents=True, exist_ok=True)
    build_operations_bundle.write_archive(archive, contents, manifest_bytes)
    return archive, manifest_bytes


def current_contents() -> dict[str, bytes]:
    """The running code's own supported file set, as the real builder reads it."""
    return {name: build_operations_bundle.SOURCES[name].read_bytes() for name in operations.FILES}


class InstalledOps1Test(unittest.TestCase):
    """An installation whose selected version is the official ops-1 release, as the installer left it.

    The ops-1 directory is created from the committed official archive; the shims and selector are
    written exactly as an install of ops-1 would have left them. Everything after that goes through
    the real installer and selector.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ops-lifecycle-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "installation"
        self.root.mkdir()
        (self.root / ".project").write_text("devlog-0123456789abcdef\n")
        staged = self.tmp / "ops1-staged"
        self.ops1_manifest = operations.extract_archive(OPS1_FIXTURE, staged)
        self.assertEqual(sha(self.ops1_manifest), OPS1_MANIFEST_SHA256)
        self.ops1 = self.root / operations.VERSIONS_DIR / OPS1_MANIFEST_SHA256
        shutil.copytree(staged, self.ops1)
        for name in operations.ENTRY_POINTS:
            operations._write_atomic(self.root / name, operations.shim_bytes(name), 0o755)
        operations.activate(self.root, OPS1_MANIFEST_SHA256)
        self.ops1_snapshot = {p.name: p.read_bytes() for p in self.ops1.iterdir()}

    def ops3(self, predecessors=None, schema_version=None, contents=None, version="ops-3"):
        """Stage an incoming version through the real extraction path; return (staged dir, raw, manifest)."""
        if predecessors is None:
            predecessors = [{"kind": "operations", "operationsManifestSha256": OPS1_MANIFEST_SHA256}]
        self.counter = getattr(self, "counter", 0) + 1
        archive, _ = forged_archive(self.tmp / f"archive-{self.counter}", version,
                                    contents or current_contents(), predecessors,
                                    schema_version or operations.SCHEMA_VERSION)
        destination = self.tmp / f"staged-{self.counter}"
        raw = operations.extract_archive(archive, destination)
        return destination, raw, operations.read_manifest_bytes(raw)

    def test_official_ops1_is_selected_and_verifies_against_its_own_inventory(self):
        state = operations.classify(self.root)
        self.assertEqual((state.state, state.digest), ("SELECTED", OPS1_MANIFEST_SHA256))
        self.assertNotIn("schema_contract.py", self.ops1_snapshot)

    def test_ops1_to_ops3_transition_adds_files_and_keeps_ops1_immutable(self):
        staged, raw, manifest = self.ops3()
        ops1_files = set(json.loads(self.ops1_snapshot[operations.MANIFEST_NAME])["files"])
        self.assertEqual(set(manifest["files"]) - ops1_files,
                          {"schema_contract.py", "installation_identity.py", "lazy_schema_contract.json",
                           "lazy_schema_variants.json", "mcp_runtime.py", "mcp_distribution.py", "mcp_status.py",
                           "mcp_deploy.py", "fresh_cutover.py", "historical_migration.py", "runtime_identity.py",
                           "development_candidate.py"})
        result = operations.install(self.root, staged, raw, manifest)
        self.assertEqual((result["result"], result["previousState"]), ("INSTALLED", "SELECTED"))
        state = operations.classify(self.root)
        self.assertEqual((state.state, state.digest), ("SELECTED", sha(raw)))
        self.assertEqual({p.name: p.read_bytes() for p in self.ops1.iterdir()}, self.ops1_snapshot)
        self.assertEqual(operations.install(self.root, staged, raw, manifest)["result"], "ALREADY_SELECTED")

    def test_the_real_builder_output_installs_over_ops1_through_the_selector(self):
        built = build_operations_bundle.build(argparse.Namespace(
            output=str(self.tmp / "real"), version="ops-3", source_sha="a" * 40,
            workflow_path=".github/workflows/operations-release.yml", workflow_sha="b" * 40,
            legacy_release=[], operations_predecessor=[OPS1_MANIFEST_SHA256],
            application_target=[TARGET_APPLICATION]))
        staged = self.tmp / "real-staged"
        raw = operations.extract_archive(Path(built["archive"]), staged)
        manifest = operations.read_manifest_bytes(raw)
        self.assertEqual(sha(raw), built["operationsManifestSha256"])
        self.assertEqual(operations.install(self.root, staged, raw, manifest)["previousState"], "SELECTED")
        self.assertEqual(operations.classify(self.root).digest, built["operationsManifestSha256"])

    def test_removing_a_non_required_file_is_a_valid_version(self):
        contents = current_contents()
        del contents["ghcr.py"]
        staged, raw, manifest = self.ops3(contents=contents)
        self.assertNotIn("ghcr.py", manifest["files"])
        self.assertEqual(operations.install(self.root, staged, raw, manifest)["result"], "INSTALLED")
        self.assertEqual(operations.classify(self.root).state, "SELECTED")

    def test_a_version_without_a_required_capability_is_refused_before_anything_changes(self):
        contents = current_contents()
        del contents["operations.py"]
        with self.assertRaisesRegex(operations.OperationsError, "required capability"):
            self.ops3(contents=contents)
        self.assertEqual(operations.classify(self.root).digest, OPS1_MANIFEST_SHA256)

    def test_unsupported_manifest_schema_is_refused(self):
        with self.assertRaisesRegex(operations.OperationsError, "schema"):
            self.ops3(schema_version=2)

    def test_path_like_file_names_are_refused(self):
        contents = current_contents()
        contents["../escape.py"] = b"x\n"
        with self.assertRaisesRegex(operations.OperationsError, "malformed|unexpected member"):
            self.ops3(contents=contents)

    def test_an_undeclared_ops1_predecessor_is_refused_without_changing_the_selector(self):
        staged, raw, manifest = self.ops3(predecessors=[])
        with self.assertRaisesRegex(operations.OperationsError, "does not declare"):
            operations.install(self.root, staged, raw, manifest)
        self.assertEqual(operations.classify(self.root).digest, OPS1_MANIFEST_SHA256)

    def test_a_modified_predecessor_file_is_refused_and_nothing_is_activated(self):
        (self.ops1 / "backup.sh").write_text("# edited\n")
        with self.assertRaisesRegex(operations.OperationsError, "digest does not match"):
            operations.classify(self.root)
        staged, raw, manifest = self.ops3()
        with self.assertRaises(operations.OperationsError):
            operations.install(self.root, staged, raw, manifest)
        self.assertEqual(operations.selected_digest(self.root), OPS1_MANIFEST_SHA256)

    def test_an_extra_file_in_the_predecessor_is_refused(self):
        (self.ops1 / "rogue.py").write_text("exit 0\n")
        with self.assertRaisesRegex(operations.OperationsError, "inventory does not match"):
            operations.classify(self.root)

    def test_a_replaced_manifest_is_not_accepted_under_the_version_identity(self):
        manifest = json.loads(self.ops1_snapshot[operations.MANIFEST_NAME])
        manifest["operationsVersion"] = "ops-9"
        (self.ops1 / operations.MANIFEST_NAME).write_bytes(
            (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
        with self.assertRaisesRegex(operations.OperationsError, "version identity"):
            operations.classify(self.root)

    def test_a_modified_incoming_file_is_refused_when_staged_into_a_version(self):
        staged, raw, manifest = self.ops3()
        (staged / "deploy.py").write_bytes(b"tampered\n")
        with self.assertRaises(operations.OperationsError):
            operations.install(self.root, staged, raw, manifest)
        self.assertEqual(operations.selected_digest(self.root), OPS1_MANIFEST_SHA256)
        self.assertFalse((self.root / operations.VERSIONS_DIR / sha(raw)).exists())

    def test_an_interrupted_activation_leaves_ops1_selected_and_a_repeat_completes(self):
        staged, raw, manifest = self.ops3()
        with patch.object(operations, "activate", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                operations.install(self.root, staged, raw, manifest)
        self.assertEqual(operations.classify(self.root).digest, OPS1_MANIFEST_SHA256)
        self.assertEqual(operations.install(self.root, staged, raw, manifest)["result"], "INSTALLED")
        self.assertEqual(operations.classify(self.root).digest, sha(raw))

    def test_a_version_that_fails_post_activation_verification_is_not_left_selected(self):
        staged, raw, manifest = self.ops3()
        real_activate = operations.activate

        def activate_then_write_bytecode(root, digest):
            real_activate(root, digest)
            if digest == sha(raw):
                cache = root / operations.VERSIONS_DIR / digest / "__pycache__"
                cache.mkdir()
                (cache / "deploy.cpython-312.pyc").write_bytes(b"generated\n")

        with patch.object(operations, "activate", side_effect=activate_then_write_bytecode):
            with self.assertRaisesRegex(operations.OperationsError, "post-activation verification"):
                operations.install(self.root, staged, raw, manifest)
        state = operations.classify(self.root)
        self.assertEqual((state.state, state.digest), ("SELECTED", OPS1_MANIFEST_SHA256))

    def test_a_damaged_existing_target_version_is_refused_before_activation(self):
        staged, raw, manifest = self.ops3()
        target = self.root / operations.VERSIONS_DIR / sha(raw)
        shutil.copytree(staged, target)
        (target / "maintenance.py").write_bytes(b"damaged\n")
        with self.assertRaises(operations.OperationsError):
            operations.install(self.root, staged, raw, manifest)
        self.assertEqual(operations.selected_digest(self.root), OPS1_MANIFEST_SHA256)

    def test_a_pinned_official_fixture_has_the_recorded_identities(self):
        self.assertEqual(sha(OPS1_FIXTURE.read_bytes()), OPS1_ARCHIVE_SHA256)



class PublicationContractTest(unittest.TestCase):
    """ADR-090 D20: explicit operations predecessors, and a prepublication gate on the final archive."""

    OPS1 = OPS1_MANIFEST_SHA256
    TARGETS = ["61ebfb51547370718e75cf1415a6be70cfd6360dc9a89774c2691f9ba19bc881", TARGET_APPLICATION]

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ops-publication-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        import prepublication_gate
        self.prepublication_gate = prepublication_gate
        import operations_predecessors
        self.predecessors = operations_predecessors

    def test_predecessor_attestation_binds_exact_archive_and_release_record(self):
        archive = self.tmp / "archive.tar.gz"
        archive.write_bytes(b"authenticated operations archive")
        digest = sha(archive.read_bytes())
        record = {"operationsVersion": "ops-11", "archiveSha256": digest}
        statement = {
            "predicateType": self.prepublication_gate.OPERATIONS_PREDICATE,
            "predicate": record,
            "subject": [{"digest": {"sha256": digest}}],
        }
        completed = subprocess.CompletedProcess(
            ["gh"], 0, stdout=json.dumps([{
                "attestation": {},
                "verificationResult": {"statement": statement},
            }]), stderr="",
        )
        manifest = {
            "source": {
                "repository": self.prepublication_gate.OPERATIONS_REPOSITORY,
                "sha": "a" * 40,
                "workflow": {
                    "path": self.prepublication_gate.OPERATIONS_WORKFLOW,
                    "sha": "b" * 40,
                },
            },
        }
        with patch.object(self.prepublication_gate.subprocess, "run", return_value=completed):
            self.prepublication_gate.verify_predecessor_provenance(archive, self.tmp / "bundle", manifest, record)

        statement["subject"][0]["digest"]["sha256"] = "0" * 64
        completed.stdout = json.dumps([statement])
        with patch.object(self.prepublication_gate.subprocess, "run", return_value=completed):
            with self.assertRaisesRegex(SystemExit, "does not bind"):
                self.prepublication_gate.verify_predecessor_provenance(
                    archive, self.tmp / "bundle", manifest, record,
                )

    def test_predecessor_archive_must_be_a_regular_non_symlink_file(self):
        source = self.predecessor_dir()
        for kind in ("symlink", "fifo"):
            with self.subTest(kind=kind):
                directory = self.tmp / kind
                shutil.copytree(source, directory)
                archive = directory / OPS1_FIXTURE.name
                if kind == "symlink":
                    real_archive = directory / "archive-bytes"
                    archive.rename(real_archive)
                    archive.symlink_to(real_archive.name)
                else:
                    archive.unlink()
                    os.mkfifo(archive)
                with self.assertRaisesRegex(SystemExit, "safe regular file"):
                    self.prepublication_gate.supplied_predecessor(directory)

    def build(self, name, predecessors, targets=None, development=None):
        built = build_operations_bundle.build(argparse.Namespace(
            output=str(self.tmp / name), version="ops-4", source_sha="a" * 40,
            workflow_path=".github/workflows/operations-release.yml", workflow_sha="b" * 40,
            legacy_release=[], operations_predecessor=predecessors,
            application_target=targets or ([] if development else self.TARGETS),
            development_target=development or []))
        return Path(built["archive"])

    def predecessor_dir(self):
        directory = self.tmp / "predecessor"
        directory.mkdir(exist_ok=True)
        archive = directory / OPS1_FIXTURE.name
        shutil.copy(OPS1_FIXTURE, archive)
        with tarfile.open(archive, "r:gz") as packaged:
            manifest = operations.read_manifest_bytes(
                packaged.extractfile(operations.MANIFEST_NAME).read(),
            )
        (directory / "devlog-operations-ops-1.sigstore.jsonl").write_text("{}\n")
        (directory / "operations-release.json").write_text(json.dumps({
            "operationsVersion": "ops-1",
            "archiveSha256": sha(archive.read_bytes()),
            "operationsManifestSha256": OPS1_MANIFEST_SHA256,
            "controlSetSha256": manifest["controlSetSha256"],
            "source": {"repository": manifest["source"]["repository"],
                       "sha": manifest["source"]["sha"]},
            "workflow": manifest["source"]["workflow"],
        }, sort_keys=True) + "\n")
        return directory

    def gate(self, archive, predecessors=None, targets=None, development=None, retained=None):
        import prepublication_gate
        argv = ["--archive", str(archive), "--version", "ops-4"]
        if retained:
            argv += ["--retain-source-release", retained]
        for target in (development or targets or self.TARGETS):
            argv += ["--development-target" if development else "--application-target", target]
        for directory in (self.predecessor_dir(),) if predecessors is None else predecessors:
            argv += ["--predecessor-release", str(directory)]
        argv += ["--summary", str(self.tmp / "summary.json")]
        # Unit-test the current gate's post-boundary checks independently from
        # historical-manager compatibility. The latter is verified against the
        # actual signed ops-11 artifact by the release prepublication workflow.
        with patch.object(prepublication_gate, "verify_predecessor_provenance"), \
                patch.object(prepublication_gate, "load_predecessor_manager", return_value=(None, {})), \
                patch.object(prepublication_gate, "exercise_predecessor_install", return_value={
                    "authenticatedPredecessorVersion": "ops-test",
                }):
            return prepublication_gate.main(argv)

    def test_retained_source_is_explicit_and_pinned_to_verified_predecessor(self):
        source = "334d4724cbd533d6bc27c1b2c480a67d4cf320b7b218d7c6ad1b7529b6c4f4eb"
        pairs = ["a" * 64 + ":" + self.TARGETS[0]]
        archive = self.build("retain", [self.OPS1], targets=[source], development=pairs)
        self.assertEqual(self.gate(archive, development=pairs, retained=source), 0)
        with self.assertRaisesRegex(SystemExit, "application targets differ"):
            self.gate(archive, development=pairs)
        with self.assertRaisesRegex(SystemExit, "verified predecessor"):
            self.gate(archive, development=pairs, retained=self.TARGETS[0])
        with self.assertRaisesRegex(SystemExit, "verified predecessor"):
            self.gate(archive, targets=[source], retained=source)
        extra = self.build("extra", [self.OPS1], targets=[source, self.TARGETS[1]], development=pairs)
        with self.assertRaisesRegex(SystemExit, "application targets differ"):
            self.gate(extra, development=pairs, retained=source)

    def test_development_gate_requires_exact_pairs_without_stable_fallback(self):
        pairs = ["a" * 64 + ":" + self.TARGETS[0], "b" * 64 + ":" + self.TARGETS[1]]
        archive = self.build("development", [self.OPS1], development=pairs)
        self.assertEqual(self.gate(archive, development=pairs[::-1]), 0)
        with self.assertRaisesRegex(SystemExit, "application targets differ"):
            self.gate(archive, development=["a" * 64 + ":" + self.TARGETS[1], pairs[1]])
        with self.assertRaisesRegex(SystemExit, "application targets differ"):
            self.gate(archive, targets=self.TARGETS)
        with self.assertRaisesRegex(SystemExit, "application targets differ"):
            self.gate(self.build("stable", [self.OPS1]), development=pairs)

    def test_only_listed_operations_predecessors_resolve(self):
        resolve = self.predecessors.resolve
        self.assertEqual(resolve(self.OPS1), [(self.OPS1, "ops-1")])
        ops8 = "9e83005b692f54526da916aad958f0f1f27287ce0eaa732c62ffa5bb126dd8b8"
        self.assertEqual(resolve(ops8), [(ops8, "ops-8")])
        ops13 = "e3cac561677ed83b46eef15dee9a9062c6e0258369e88de35f5054cf917580e3"
        self.assertEqual(resolve(ops13), [(ops13, "ops-13")])
        ops15 = "89e08cd29a74962ab63107e74afafce0ec122874d590957b7f8b2dc1e9394aca"
        self.assertEqual(resolve(ops15), [(ops15, "ops-15")])
        entry = next(item for item in self.predecessors.load()
                     if item["operationsVersion"] == "ops-15")
        self.assertEqual(
            entry["archiveSha256"],
            "582a8b2a14752f56589569e824db8d8bc11f10bac486456f77988ab0fd9f4520",
        )
        ops16 = "c83b8e32232ff9b8d3bb66a381c093add254f62b6a2a2668bc3ccf0727a3f81a"
        self.assertEqual(resolve(ops16), [(ops16, "ops-16")])
        entry = next(item for item in self.predecessors.load()
                     if item["operationsVersion"] == "ops-16")
        self.assertEqual(
            entry["archiveSha256"],
            "e1b5b10637127ebf8868c1e52a25c4fc2961521eaa22fa0178624aba44ff657a",
        )
        ops17 = "16c1c273ac418c775227b7989a4e84680015c66257b7f9f288d9b7c7c120b3ba"
        self.assertEqual(resolve(ops17), [(ops17, "ops-17")])
        entry = next(item for item in self.predecessors.load()
                     if item["operationsVersion"] == "ops-17")
        self.assertEqual(
            entry["archiveSha256"],
            "2788921f63aa7e38fac23c61cd3f36af4469e2615054333c56d88bd00e6a9551",
        )
        ops18 = "f576a7c0f180c384f9f4c7125a3e496c575d781b2aa9ef8b63738ac6e3d5111a"
        self.assertEqual(resolve(ops18), [(ops18, "ops-18")])
        entry = next(item for item in self.predecessors.load()
                     if item["operationsVersion"] == "ops-18")
        self.assertEqual(
            entry["archiveSha256"],
            "59f969d5805196edb66b37e67e184534d5f4f4e8b41ff402600cb7d3c0406c88",
        )
        ops19 = "db94c1755c18582fcd2b36d2bd8957651e1a748700b01ea69fb0b29407661669"
        self.assertEqual(resolve(ops19), [(ops19, "ops-19")])
        entry = next(item for item in self.predecessors.load()
                     if item["operationsVersion"] == "ops-19")
        self.assertEqual(
            entry["archiveSha256"],
            "6817577ecad36e1f44c34c38ae4d6a7a4a7d8863b6cccba4b0be28d3e36c665b",
        )
        ops20 = "2495385e32b96cfbd9a2e402c418ebf88501155e15fc83b5a81a6edf78fa431f"
        self.assertEqual(resolve(ops20), [(ops20, "ops-20")])
        entry = next(item for item in self.predecessors.load()
                     if item["operationsVersion"] == "ops-20")
        self.assertEqual(
            entry["archiveSha256"],
            "6dd564b524ea32ca6ea13f1b8bb6a4c60069d466861ae29fb751f3643ceecbff",
        )
        ops21 = "40f8600e0e070455f119e98460b8ecf26d65a91fb656f965dc7544bc211bf652"
        self.assertEqual(resolve(ops21), [(ops21, "ops-21")])
        entry = next(item for item in self.predecessors.load()
                     if item["operationsVersion"] == "ops-21")
        self.assertEqual(
            entry["archiveSha256"],
            "82b320c5758e9be1f6a978b4f851ada344618fd06ca683cc4ddc28dd740bc311",
        )
        ops22 = "710e1fc5a17d07d6ad681ad1098272bf3b86c7031a6b63597d5a5782096f1243"
        self.assertEqual(resolve(ops22), [(ops22, "ops-22")])
        entry = next(item for item in self.predecessors.load()
                     if item["operationsVersion"] == "ops-22")
        self.assertEqual(
            entry["archiveSha256"],
            "7846a076854f7d6999c906b03e4cb360d0bb4767ac08fff77681ab9bbe07473a",
        )
        self.assertEqual(resolve(""), [])
        for declared in ("*", "0" * 64, "75BC" + self.OPS1[4:], self.OPS1[:-1],
                         f"{self.OPS1},{self.OPS1}", ops8[:-1]):
            with self.subTest(declared=declared):
                with self.assertRaises(SystemExit):
                    resolve(declared)

    def test_development_only_ops15_predecessor_uses_its_pinned_signed_run(self):
        workflow = (Path(__file__).resolve().parents[2] /
                    ".github/workflows/operations-release.yml").read_text()
        self.assertIn('if [[ "$version" == ops-15 ]]; then', workflow)
        self.assertIn(
            'gh run download 50469820512 -R "$GITHUB_REPOSITORY" -n operations-bundle',
            workflow,
        )
        self.assertIn(
            'gh run download 50469820512 -R "$GITHUB_REPOSITORY" -n operations-attestation',
            workflow,
        )
        self.assertIn('mv "$dest/operations-predicate.json" "$dest/operations-release.json"', workflow)

    def test_development_only_ops16_predecessor_uses_its_pinned_signed_run(self):
        workflow = (Path(__file__).resolve().parents[2] /
                    ".github/workflows/operations-release.yml").read_text()
        self.assertIn('if [[ "$version" == ops-16 ]]; then', workflow)
        self.assertIn(
            'gh run download 50483173710 -R "$GITHUB_REPOSITORY" -n operations-bundle',
            workflow,
        )
        self.assertIn(
            'gh run download 50483173710 -R "$GITHUB_REPOSITORY" -n operations-attestation',
            workflow,
        )

    def test_development_only_ops17_predecessor_uses_its_pinned_signed_run(self):
        workflow = (Path(__file__).resolve().parents[2] /
                    ".github/workflows/operations-release.yml").read_text()
        self.assertIn('if [[ "$version" == ops-17 ]]; then', workflow)
        self.assertIn(
            'gh run download 50491505460 -R "$GITHUB_REPOSITORY" -n operations-bundle',
            workflow,
        )
        self.assertIn(
            'gh run download 50491505460 -R "$GITHUB_REPOSITORY" -n operations-attestation',
            workflow,
        )

    def test_development_only_ops18_predecessor_uses_its_pinned_signed_run(self):
        workflow = (Path(__file__).resolve().parents[2] /
                    ".github/workflows/operations-release.yml").read_text()
        self.assertIn('if [[ "$version" == ops-18 ]]; then', workflow)
        self.assertIn(
            'gh run download 50494525212 -R "$GITHUB_REPOSITORY" -n operations-bundle',
            workflow,
        )
        self.assertIn(
            'gh run download 50494525212 -R "$GITHUB_REPOSITORY" -n operations-attestation',
            workflow,
        )

    def test_development_only_ops19_predecessor_uses_its_pinned_signed_run(self):
        workflow = (Path(__file__).resolve().parents[2] /
                    ".github/workflows/operations-release.yml").read_text()
        self.assertIn('if [[ "$version" == ops-19 ]]; then', workflow)
        self.assertIn(
            'gh run download 50496732569 -R "$GITHUB_REPOSITORY" -n operations-bundle',
            workflow,
        )
        self.assertIn(
            'gh run download 50496732569 -R "$GITHUB_REPOSITORY" -n operations-attestation',
            workflow,
        )

    def test_development_only_ops20_predecessor_uses_its_pinned_signed_run(self):
        workflow = (Path(__file__).resolve().parents[2] /
                    ".github/workflows/operations-release.yml").read_text()
        self.assertIn('if [[ "$version" == ops-20 ]]; then', workflow)
        self.assertIn(
            'gh run download 50498288159 -R "$GITHUB_REPOSITORY" -n operations-bundle',
            workflow,
        )
        self.assertIn(
            'gh run download 50498288159 -R "$GITHUB_REPOSITORY" -n operations-attestation',
            workflow,
        )

    def test_development_only_ops21_predecessor_uses_its_pinned_signed_run(self):
        workflow = (Path(__file__).resolve().parents[2] /
                    ".github/workflows/operations-release.yml").read_text()
        self.assertIn('if [[ "$version" == ops-21 ]]; then', workflow)
        self.assertIn(
            'gh run download 50499600442 -R "$GITHUB_REPOSITORY" -n operations-bundle',
            workflow,
        )
        self.assertIn(
            'gh run download 50499600442 -R "$GITHUB_REPOSITORY" -n operations-attestation',
            workflow,
        )

    def test_development_only_ops22_predecessor_uses_its_pinned_signed_run(self):
        workflow = (Path(__file__).resolve().parents[2] /
                    ".github/workflows/operations-release.yml").read_text()
        self.assertIn('if [[ "$version" == ops-22 ]]; then', workflow)
        self.assertIn(
            'gh run download 50503634678 -R "$GITHUB_REPOSITORY" -n operations-bundle',
            workflow,
        )
        self.assertIn(
            'gh run download 50503634678 -R "$GITHUB_REPOSITORY" -n operations-attestation',
            workflow,
        )

    def test_the_builder_refuses_an_unlisted_operations_predecessor(self):
        with self.assertRaises(SystemExit):
            self.build("unlisted", ["1" * 64])

    def test_the_builder_declares_the_listed_predecessor_exactly(self):
        manifest = operations.read_manifest_bytes(
            operations.extract_archive(self.build("listed", [self.OPS1]), self.tmp / "listed-staged"))
        declared = [item for item in manifest["predecessors"] if item["kind"] == "operations"]
        self.assertEqual(declared, [{"kind": "operations", "operationsManifestSha256": self.OPS1}])

    def test_the_gate_proves_the_candidate_transition_after_predecessor_compatibility(self):
        summary = self.tmp / "summary.json"
        self.assertEqual(self.gate(self.build("candidate", [self.OPS1])), 0)
        result = json.loads(summary.read_text())
        self.assertEqual(result["result"], "PASSED")
        self.assertEqual(result["predecessor"]["operationsManifestSha256"], self.OPS1)
        self.assertTrue(result["checks"]["idempotent"])
        self.assertTrue(result["checks"]["undeclaredPredecessorRefused"])
        self.assertTrue(result["checks"]["applicationSelectionUnchanged"])
        self.assertTrue(result["checks"]["installedManagerPreservesInventory"])
        self.assertTrue(result["checks"]["failedPreBoundaryActivation"]["failedPreBoundaryActivation"])
        self.assertEqual(result["checks"]["failedPreBoundaryActivation"]["sourceServicesStopped"], 5)
        self.assertEqual(result["checks"]["failedPreBoundaryActivation"]["sourceContainerCommandsIssued"], 0)

    def test_the_gate_refuses_a_candidate_whose_installed_manager_writes_into_its_own_directory(self):
        # The ops-7 defect: without the bytecode guard, running the installed manager without -B
        # writes __pycache__ beside its modules and the selected version no longer verifies.
        guard = b"sys.dont_write_bytecode = True"
        contents = {name: data.replace(guard, b"pass") for name, data in current_contents().items()}
        archive, _ = forged_archive(self.tmp / "unguarded", "ops-4", contents,
                                    [{"kind": "operations", "operationsManifestSha256": self.OPS1}])
        with self.assertRaisesRegex(SystemExit, "modified its own version directory after activation"):
            self.gate(archive, targets=[TARGET_APPLICATION])

    def test_the_gate_refuses_an_archive_that_declares_no_operations_predecessor(self):
        with self.assertRaises(SystemExit):
            self.gate(self.build("undeclared", []))

    def test_the_gate_refuses_a_predecessor_the_archive_does_not_declare(self):
        other = self.tmp / "other-predecessor"
        other.mkdir()
        forged_archive(other, "ops-1", current_contents(), [], operations.SCHEMA_VERSION)
        with self.assertRaises(SystemExit):
            self.gate(self.build("declared", [self.OPS1]), predecessors=[other])

    def test_the_gate_refuses_when_application_targets_differ_from_the_request(self):
        with self.assertRaises(SystemExit):
            self.gate(self.build("targets", [self.OPS1]), targets=[self.TARGETS[0]])

    def test_the_gate_refuses_a_predecessor_archive_that_no_longer_matches_the_list(self):
        directory = self.tmp / "tampered"
        directory.mkdir()
        (directory / OPS1_FIXTURE.name).write_bytes(OPS1_FIXTURE.read_bytes() + b"x")
        with self.assertRaises(SystemExit):
            self.gate(self.build("tampered", [self.OPS1]), predecessors=[directory])


class AuthenticatedBootstrapPredecessorTest(unittest.TestCase):
    """A pinned signed bootstrap is separate from the legacy Operations registry."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ops-bootstrap-predecessor-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        predecessor_build = build_operations_bundle.build(argparse.Namespace(
            output=str(self.tmp / "predecessor"), version="ops-99",
            source_sha="b" * 40, workflow_path=".github/workflows/operations-release.yml",
            workflow_sha="b" * 40, local_candidate=False, legacy_release=[],
            operations_predecessor=[], bootstrap_operations_predecessor="",
            application_target=[],
            development_target=["1" * 64 + ":" + "2" * 64],
        ))
        self.archive = Path(predecessor_build["archive"])
        original_dir = self.tmp / "original"
        original_bytes = operations.extract_archive(self.archive, original_dir)
        original_manifest = operations.read_manifest_bytes(original_bytes)
        self.digest = predecessor_build["operationsManifestSha256"]
        self.pin = {
            "operationsVersion": "ops-99",
            "manifestSha256": self.digest,
            "archiveSha256": sha(self.archive.read_bytes()),
            "attestationBundleSha256": "a" * 64,
            "repository": "Hopeful117/devlog-ai",
            "sourceSha": original_manifest["source"]["sha"],
            "workflowPath": ".github/workflows/operations-release.yml",
            "workflowRunId": "123456789",
            "workflowRunAttempt": 1,
        }

    def build(self):
        return build_operations_bundle.build(argparse.Namespace(
            output=str(self.tmp / "candidate"), version="ops-100",
            source_sha="c" * 40, workflow_path=".github/workflows/operations-release.yml",
            workflow_sha="d" * 40, local_candidate=False, legacy_release=[],
            operations_predecessor=[], bootstrap_operations_predecessor=self.digest,
            application_target=[],
            development_target=["1" * 64 + ":" + "2" * 64],
        ))

    def test_bootstrap_pin_is_not_added_to_the_supported_predecessor_registry(self):
        actual_ops23 = "c04577d64174f8e776b1313fd5ceeb82c781fd12710a529aa8b0a04a6e14d5e8"
        self.assertNotIn(actual_ops23, {
            item["manifestSha256"] for item in operations_predecessors.load()
        })
        pinned = authenticated_bootstrap_predecessors.resolve(actual_ops23)
        self.assertEqual(pinned["workflowRunId"], "50505785939")
        with self.assertRaises(operations_predecessors.PredecessorRefusal):
            operations_predecessors.resolve(actual_ops23)
        with self.assertRaises(authenticated_bootstrap_predecessors.BootstrapPredecessorRefusal):
            authenticated_bootstrap_predecessors.resolve("f" * 64)
        with patch.object(authenticated_bootstrap_predecessors, "resolve", return_value=self.pin):
            built = self.build()
        staged = self.tmp / "candidate-staged"
        manifest = operations.read_manifest_bytes(operations.extract_archive(Path(built["archive"]), staged))
        self.assertEqual(
            [item for item in manifest["predecessors"] if item["kind"] == "operations"],
            [{"kind": "operations", "operationsManifestSha256": self.digest}],
        )

    def test_prepublication_gate_runs_the_pinned_predecessor_implementation(self):
        bootstrap_dir = self.tmp / "bootstrap"
        bootstrap_dir.mkdir()
        archive = bootstrap_dir / "devlog-operations-ops-99.tar.gz"
        shutil.copyfile(self.archive, archive)
        bundle = bootstrap_dir / "devlog-operations-ops-99.sigstore.jsonl"
        bundle.write_text("{}\n")
        with patch.object(authenticated_bootstrap_predecessors, "resolve", return_value=self.pin):
            built = self.build()
        summary = self.tmp / "summary.json"
        with (
            patch.object(authenticated_bootstrap_predecessors, "resolve", return_value=self.pin),
            patch.object(authenticated_bootstrap_predecessors, "load", return_value=[self.pin]),
            patch.object(
                authenticated_bootstrap_predecessors, "verify_directory",
                return_value=(self.pin, archive, bundle),
            ),
        ):
            result = prepublication_gate.main([
                "--archive", built["archive"], "--version", "ops-100",
                "--development-target", "1" * 64 + ":" + "2" * 64,
                "--authenticated-bootstrap-predecessor", str(bootstrap_dir),
                "--summary", str(summary),
            ])
        self.assertEqual(result, 0)
        evidence = json.loads(summary.read_text())
        self.assertEqual(evidence["predecessor"]["operationsManifestSha256"], self.digest)
        self.assertEqual(evidence["authenticatedBootstrapPredecessor"]["workflowRunId"], "123456789")
        self.assertTrue(evidence["checks"]["undeclaredPredecessorRefused"])
        self.assertEqual(evidence["checks"]["transition"]["result"], "INSTALLED")


class Ops25BootstrapPinTest(unittest.TestCase):
    """The committed pin set names the attested ops-25 Development-only manager; the ops-23 pin is kept."""

    def test_ops25_is_pinned_next_to_the_unchanged_ops23_pin(self):
        pins = {item["operationsVersion"]: item for item in authenticated_bootstrap_predecessors.load()}
        self.assertEqual(pins["ops-23"]["manifestSha256"],
                         "c04577d64174f8e776b1313fd5ceeb82c781fd12710a529aa8b0a04a6e14d5e8")
        self.assertEqual(pins["ops-25"], {
            "operationsVersion": "ops-25",
            "manifestSha256": "45da47a3d422b856b98104ef206fc7830642e391ba9420dd89de83e831eff59a",
            "archiveSha256": "3a455b427218b3c00c40e39f9d6b4a2b624788eaf98c28bebb99a065b55f7b4a",
            "attestationBundleSha256": "c0a529ff2c4d46b4a40ea77a8afb9e0ba061a5040f8dc395fceb545649949ddc",
            "repository": "Hopeful117/devlog-ai",
            "sourceSha": "f999cb290bdb1973ece69eb544579883156ac30e",
            "workflowPath": ".github/workflows/operations-release.yml",
            "workflowRunId": "51119450445",
            "workflowRunAttempt": 1,
        })


class BootstrapManagerArchivePathTest(unittest.TestCase):
    """The archived predecessor manager resolves its archive path against its own working directory.

    The gate runs that manager with cwd=<installation root>. A relative archive path given to the gate
    must therefore be made absolute before the subprocess starts, or the manager refuses it as missing.
    """

    STUB = (
        "import pathlib\n"
        "class DeploymentBlocked(Exception):\n"
        "    pass\n"
        "def install_operations(root_value, archive_value, *, verify_provenance=None):\n"
        "    archive = pathlib.Path(archive_value).absolute()\n"
        "    if archive.is_symlink() or not archive.is_file():\n"
        "        raise DeploymentBlocked('operations archive is missing or unsafe')\n"
        "    return {'result': 'INSTALLED', 'previousState': 'SELECTED'}\n"
    )

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ops-archive-path-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.predecessor = self.tmp / "predecessor"
        self.predecessor.mkdir()
        (self.predecessor / "deploy.py").write_text(self.STUB)
        self.work = self.tmp / "work"
        (self.work / "dist").mkdir(parents=True)
        self.archive = self.work / "dist" / "devlog-operations-ops-99.tar.gz"
        self.archive.write_bytes(b"archive bytes")
        self.root = self.tmp / "installation" / "root"
        self.root.mkdir(parents=True)
        self.original_cwd = os.getcwd()
        self.addCleanup(os.chdir, self.original_cwd)
        os.chdir(self.work)

    def test_relative_archive_path_is_resolved_against_the_gate_not_the_installation(self):
        result = prepublication_gate.predecessor_manager_install(
            self.predecessor, self.root, Path("dist/devlog-operations-ops-99.tar.gz"),
        )
        self.assertEqual(result, {"result": "INSTALLED", "previousState": "SELECTED"})

    def test_absolute_archive_path_still_succeeds(self):
        result = prepublication_gate.predecessor_manager_install(
            self.predecessor, self.root, self.archive,
        )
        self.assertEqual(result["result"], "INSTALLED")

    def test_a_symlinked_archive_is_still_refused(self):
        link = self.work / "dist" / "link.tar.gz"
        link.symlink_to(self.archive)
        with self.assertRaises(prepublication_gate.GateFailure) as refused:
            prepublication_gate.predecessor_manager_install(
                self.predecessor, self.root, Path("dist/link.tar.gz"),
            )
        self.assertIn("operations archive is missing or unsafe", str(refused.exception))

    def test_a_missing_archive_is_still_refused(self):
        with self.assertRaises(prepublication_gate.GateFailure):
            prepublication_gate.predecessor_manager_install(
                self.predecessor, self.root, Path("dist/absent.tar.gz"),
            )


class BaselineSuccessorHandoffTest(unittest.TestCase):
    def test_selected_successor_handoff_binds_live_observations_and_core_receipt(self):
        root = Path(tempfile.mkdtemp(prefix="baseline-successor-handoff-"))
        self.addCleanup(shutil.rmtree, root, True)
        (root / ".project").write_text("devlog-0123456789abcdef\n")
        archive = root / "successor.tar.gz"
        bundle = root / "successor.sigstore.jsonl"
        archive.write_bytes(b"authenticated operations archive")
        bundle.write_bytes(b"verified test bundle")
        observation = json.dumps({
            "schemaVersion": "1",
            "canonicalizer": "devlog-config-canonical-v1",
            "observationSchema": "devlog-config-observation-v1",
            "members": [],
        }, separators=(",", ":"), sort_keys=True)
        active = {
            "operationsDigest": "4" * 64, "candidateDigest": "5" * 64,
            "releaseDigest": "6" * 64, "runtimeSha256": "7" * 64,
            "stateSha256": "8" * 64, "migrationFingerprint": "9" * 64, "rows": {},
        }

        class Fresh:
            BASELINE_CONFIG_SCHEMA = "devlog-config-observation-v1"

            @staticmethod
            def read_journal(_root):
                return None

            @staticmethod
            def _prospective_baseline_recorded(_root, _installation, _fd):
                return True

            @staticmethod
            def _baseline_runtime_observations(_root, _installation):
                return active

            @staticmethod
            def _baseline_secret(_root):
                return "1" * 64

            @staticmethod
            def _baseline_configuration_observation(_root, _rows, _secret):
                return observation

            @staticmethod
            def _baseline_successor_evidence_mac(*_args, **_kwargs):
                return "a" * 64

        manifest = {"source": {"repository": "Hopeful117/devlog-ai",
                               "sha": "b" * 40, "workflow": {"path": "release.yml", "sha": "c" * 40}}}
        responses = [
            subprocess.CompletedProcess([], 0, b"t", b""),
            subprocess.CompletedProcess([], 0, ("5" * 64 + " " + "6" * 64 + "\n").encode("ascii"), b""),
            subprocess.CompletedProcess(
                [], 0, b"Recorded baseline=x receipt=y predecessor=z successor=w transition=q\n", b""),
        ]
        with patch.object(deploy.maintenance, "historical_operation_pending", return_value=False), \
                patch.object(deploy.maintenance, "has_runtime_binding", return_value=True), \
                patch.object(deploy.maintenance, "_fresh_cutover_module", return_value=Fresh), \
                patch.object(deploy, "active_development_target", return_value=object()), \
                patch.object(deploy.operations, "declares_application_target", return_value=True), \
                patch.object(deploy.subprocess, "run", side_effect=responses) as run:
            result = deploy.record_baseline_successor(
                root, 31, "3" * 64, "4" * 64, archive, bundle, manifest,
            )
        self.assertEqual(result["coreReconciliation"].split()[0], "Recorded")
        self.assertEqual(run.call_count, 3)
        # V111 is the transition-persistence capability; V110 alone is insufficient.
        self.assertIn("('110', '111')", run.call_args_list[0].args[0][-1])
        core_call = run.call_args_list[2]
        self.assertIn("successor", core_call.args[0])
        self.assertEqual(core_call.kwargs["env"]["DEVLOG_MAINTENANCE_FD"], "31")
        # ADR-093 D5: Core receives the exact canonical body after the observation, and its hash is the argument.
        observation_line, body_line, trailing = core_call.kwargs["input"].decode().split("\n")
        self.assertEqual(observation_line, observation)
        self.assertEqual(trailing, "")
        self.assertEqual(hashlib.sha256(body_line.encode("utf-8")).hexdigest(), core_call.args[0][-1])
        body = json.loads(body_line)
        self.assertEqual(body["schemaVersion"], 2)
        self.assertEqual(body["applicationTransition"], {
            "fromCandidateManifestSha256": "5" * 64, "fromReleaseManifestSha256": "6" * 64,
            "toCandidateManifestSha256": "5" * 64, "toReleaseManifestSha256": "6" * 64,
        })
        self.assertEqual(body_line, json.dumps(body, sort_keys=True, separators=(",", ":")))
        # The authenticated application transition is the final Core argument and
        # the local MAC precedes it, so Core verifies both before recording.
        self.assertEqual(core_call.args[0][-2], "a" * 64)
        self.assertEqual(core_call.args[0][-1], result["transitionEvidenceSha256"])

    def test_absent_v110_refuses_successor_before_core_is_called(self):
        root = Path(tempfile.mkdtemp(prefix="baseline-successor-v110-"))
        self.addCleanup(shutil.rmtree, root, True)
        (root / ".project").write_text("devlog-0123456789abcdef\n")
        archive = root / "successor.tar.gz"
        archive.write_bytes(b"authenticated operations archive")
        fresh = Mock(spec=["read_journal"])
        fresh.read_journal.return_value = None
        responses = [subprocess.CompletedProcess([], 0, b"f\n", b"")]
        with patch.object(deploy.maintenance, "historical_operation_pending", return_value=False), \
                patch.object(deploy.maintenance, "has_runtime_binding", return_value=True), \
                patch.object(deploy.maintenance, "read_record", return_value=None), \
                patch.object(deploy.maintenance, "_fresh_cutover_module", return_value=fresh), \
                patch.object(deploy.subprocess, "run", side_effect=responses) as run:
            result = deploy.record_baseline_successor(
                root, 31, "3" * 64, "4" * 64, archive, None, {},
            )
        self.assertIsNone(result)
        self.assertEqual(run.call_count, 1)
        self.assertIn("psql", run.call_args.args[0])

    def succession(self, *, released, journal=None, resolved=True):
        fresh = Mock(spec=["read_journal", "source_failure_resolved", "_prospective_baseline_recorded"])
        fresh.read_journal.return_value = journal
        fresh.source_failure_resolved.return_value = resolved
        fresh._prospective_baseline_recorded.return_value = False
        root = Path(tempfile.mkdtemp(prefix="baseline-successor-none-"))
        self.addCleanup(shutil.rmtree, root, True)
        (root / ".project").write_text("devlog-0123456789abcdef\n")
        with patch.object(deploy.maintenance, "historical_operation_pending", return_value=False), \
                patch.object(deploy.maintenance, "read_record", return_value=None), \
                patch.object(deploy.maintenance, "has_runtime_binding", return_value=released), \
                patch.object(deploy.maintenance, "_fresh_cutover_module", return_value=fresh), \
                patch.object(deploy.subprocess, "run", return_value=subprocess.CompletedProcess(
                    [], 0 if released else 1, b"t\n", b"")) as run:
            result = deploy.record_baseline_successor(
                root, 31, "3" * 64, "4" * 64, root / "archive", None, {})
        return result, run.call_count

    def test_unreleased_source_with_a_reconciled_failed_cutover_accepts_a_successor(self):
        """Its guard refuses every Compose exec, and it cannot hold a baseline: do not query it."""
        journal = {"outcome": "FAILED_PRE_BOUNDARY"}
        self.assertEqual(self.succession(released=False, journal=journal), (None, 0))
        self.assertEqual(self.succession(released=False, journal=journal, resolved=False),
                         ({"deferred": "unresolved failed cutover outcome"}, 0))

    def test_released_installation_without_a_baseline_accepts_a_successor(self):
        self.assertEqual(self.succession(released=True), (None, 1))


if __name__ == "__main__":
    unittest.main()
