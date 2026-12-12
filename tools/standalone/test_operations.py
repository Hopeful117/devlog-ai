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
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "operations"))
import operations  # noqa: E402
import build_operations_bundle  # noqa: E402
import deploy  # noqa: E402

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
        with self.assertRaisesRegex(operations.OperationsError, "unexpected inventory"):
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
    def test_provenance_refuses_when_attestation_verification_fails(self):
        manifest = {"source": {"sha": "a" * 40, "workflow": {"sha": "b" * 40}}}
        failed = subprocess.CompletedProcess(["gh"], 1, stdout="", stderr="no attestation")
        with patch.object(deploy.subprocess, "run", return_value=failed):
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "verification failed"):
                deploy.verify_operations_provenance(Path("/nonexistent.tar.gz"), manifest)

    def test_provenance_requires_the_operations_signer_and_predicate(self):
        manifest = {"source": {"sha": "a" * 40, "workflow": {"sha": "b" * 40}}}
        ok = subprocess.CompletedProcess(["gh"], 0, stdout=json.dumps([{"ok": True}]), stderr="")
        with patch.object(deploy.subprocess, "run", return_value=ok) as run:
            deploy.verify_operations_provenance(Path("/x.tar.gz"), manifest)
        command = run.call_args.args[0]
        self.assertIn(f"{deploy.REPOSITORY}/{deploy.OPERATIONS_WORKFLOW}", command)
        self.assertIn(deploy.OPERATIONS_PREDICATE, command)
        self.assertIn("b" * 40, command)
        self.assertIn("--deny-self-hosted-runners", command)

    def test_an_empty_attestation_result_is_refused(self):
        manifest = {"source": {"sha": "a" * 40, "workflow": {"sha": "b" * 40}}}
        empty = subprocess.CompletedProcess(["gh"], 0, stdout="[]", stderr="")
        with patch.object(deploy.subprocess, "run", return_value=empty):
            with self.assertRaisesRegex(deploy.DeploymentBlocked, "no attestation"):
                deploy.verify_operations_provenance(Path("/x.tar.gz"), manifest)


class ImmutableVersionTest(unittest.TestCase):
    """A running operations version must not gain files: its inventory is verified exactly."""

    def test_manager_and_entry_points_never_write_bytecode_into_their_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            version = Path(directory) / "operations" / "v"
            version.mkdir(parents=True)
            for name in ("deploy.py", "maintenance.py", "operations.py", "verify_manifest.py",
                          "release.py", "ghcr.py", "check_content.py", "recovery.py",
                          "schema_contract.py", "lazy_schema_contract.json",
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


if __name__ == "__main__":
    unittest.main()
