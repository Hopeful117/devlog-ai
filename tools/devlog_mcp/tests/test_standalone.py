"""Verify the installation-bound Desktop selection before client authentication."""

import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch


spec = importlib.util.spec_from_file_location("desktop", Path(__file__).resolve().parents[1] / "standalone.py")
desktop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(desktop)


class DesktopSelectionTest(unittest.TestCase):
    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.root = Path(private.name)
        self.secret = self.root / "client"
        self.secret.touch(mode=0o600)
        self.enterContext(patch.dict(os.environ, {
            "KEYCLOAK_MCP_ACTOR_CLIENT_ID": "desktop",
            "DEVLOG_MCP_CLIENT_SECRET_FILE": str(self.secret),
            "DEVLOG_MCP_JAR": "/tmp/unverified",
        }))
        self.manager = Mock()
        maintenance = self.manager.maintenance
        maintenance.assert_available = Mock()
        maintenance.installation_identity.return_value = "installed"
        maintenance.acquire_observation_lock.side_effect = lambda _: os.open(self.root, os.O_RDONLY)
        self.digest = "d" * 64
        self.manager.require_selected_operations.return_value = {"operationsManifestSha256": self.digest}
        self.manager.historical_v109_activation.return_value = {"operationId": "activation"}
        self.manager.verify_operations_successor_continuity.return_value = []
        self.distribution = {"channel": "DEVELOPMENT", "installationScope": "PERMANENT_PERSONAL",
                             "operationsManifestSha256": self.digest,
                             "candidateManifestSha256": "a" * 64}
        self.record = {
            "outcome": "SUCCEEDED", "lastProvenStage": "VERIFIED", "installationId": "installed",
            "target": {"distribution": self.distribution, "manifestSha256": "b" * 64},
        }
        maintenance.read_record.return_value = self.record
        self.manager.installation_identity.ISSUER = "http://devlog.localhost:18084/realms/devlog"
        self.manager.env_values.return_value = {
            "KEYCLOAK_ISSUER_URI": self.manager.installation_identity.ISSUER,
            "FRONTEND_PORT": "18092", "KEYCLOAK_MCP_ACTOR_CLIENT_ID": "another,desktop",
        }

    def test_reconnect_resolves_each_verified_target_and_ignores_ambient_jar(self):
        for letter in ("a", "c"):
            self.distribution["candidateManifestSha256"] = letter * 64
            directory = self.root / (letter * 64)
            artifact = {"asset": "devlog-mcp.jar", "sha256": letter * 64}
            target = Mock(candidate_directory=directory, manifest={"artifacts": {"mcp": artifact}})
            self.manager.target_from_operation_record.return_value = ({}, target)
            settings, selected = desktop.select(self.root, self.manager, self.digest)
            self.assertEqual(selected, artifact)
            self.assertEqual(settings["DEVLOG_MCP_JAR"], str(directory / "mcp.artifact"))
            self.assertEqual(settings["DEVLOG_MCP_MODE"], "production")
            self.assertEqual(settings["DEVLOG_BACKEND_BASE_URL"], "http://127.0.0.1:18092")

    def test_disposable_or_unfinished_operation_refused_before_provenance(self):
        for item, key, value in ((self.distribution, "installationScope", "DISPOSABLE"),
                                 (self.distribution, "installationScope", "ONE_TIME_SOURCE_UPDATE"),
                                 (self.record, "lastProvenStage", "DEPLOYMENT_VERIFIED"),
                                 (self.record, "installationId", "other")):
            with patch.dict(item, {key: value}), self.assertRaises(RuntimeError):
                desktop.select(self.root, self.manager, self.digest)
        self.manager.target_from_operation_record.assert_not_called()
        self.distribution["operationsManifestSha256"] = "e" * 64
        self.manager.target_from_operation_record.return_value = ({}, Mock(
            candidate_directory=self.root, manifest={"artifacts": {"mcp": {"sha256": "c" * 64}}}))
        desktop.select(self.root, self.manager, self.digest)
        self.manager.verify_operations_successor_continuity.assert_called_with(
            self.root, {"operationId": "activation"},
            {"operationsManifestSha256": self.digest},
        )

    def test_consumed_source_receipt_requires_verified_released_destination(self):
        self.manager.maintenance.read_record.return_value = None
        self.manager.released_transition.side_effect = RuntimeError("no permanent designation")
        with self.assertRaisesRegex(RuntimeError, "no permanent designation"):
            desktop.select(self.root, self.manager, self.digest)
        self.manager.target_from_operation_record.assert_not_called()
        self.manager.released_transition.side_effect = None
        self.manager.released_transition.return_value = self.record
        self.distribution["installationScope"] = "ONE_TIME_SOURCE_UPDATE"
        self.manager.target_from_operation_record.return_value = (
            {}, Mock(candidate_directory=self.root, manifest={"artifacts": {"mcp": {"sha256": "c" * 64}}}))
        settings, _ = desktop.select(self.root, self.manager, self.digest)
        self.assertEqual(settings["DEVLOG_MCP_JAR"], str(self.root / "mcp.artifact"))

    def test_runtime_mismatch_or_unsafe_client_refuses_selection(self):
        self.manager.target_from_operation_record.return_value = ({}, Mock())
        self.manager.observe_target.side_effect = RuntimeError("wrong runtime")
        with self.assertRaisesRegex(RuntimeError, "wrong runtime"):
            desktop.select(self.root, self.manager, self.digest)
        self.manager.observe_target.side_effect = None
        self.secret.chmod(0o644)
        with self.assertRaisesRegex(RuntimeError, "private client"):
            desktop.select(self.root, self.manager, self.digest)
