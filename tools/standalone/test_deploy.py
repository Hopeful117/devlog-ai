import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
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

    def execute(self):
        return deploy.deploy_under_lock(
            self.root, self.target, self.root.parent / "backup", self.root.parent / "identity",
            self.plan, self.fd,
        )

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


if __name__ == "__main__":
    unittest.main()
