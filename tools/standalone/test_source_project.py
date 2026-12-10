"""Independently identified historical sources.

The default source stays devlog-ai. Any other source must be named explicitly
at capture and is then fixed by its descriptor. A live devlog-ai stack must
never enter a synthetic descriptor, and a descriptor must not be reused under
a different project.
"""

import copy
import os
from pathlib import Path
import tempfile
import types
import unittest

import historical_migration as migration
from test_historical_migration import HistoricalInventoryTest

SYNTHETIC = "devlog-rehearsal-0a1b2c3d"


def rows_for(project: str, owner: "types.SimpleNamespace") -> list[dict]:
    rows = copy.deepcopy(HistoricalInventoryTest.containers(owner))
    for row in rows:
        row["Config"]["Labels"]["com.docker.compose.project"] = project
        if row["Config"]["Labels"]["com.docker.compose.service"] == "keycloak":
            # As in ComposeInputIdentityTest: Keycloak state lives in its writable layer.
            row["Mounts"] = []
    return rows


class SourceProjectTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        compose = root / "compose.yaml"
        env = root / ".env"
        compose.write_text("services: {}\n")
        env.write_text("TOKEN=not-read\n")
        self.owner = types.SimpleNamespace(config_root=root, compose=compose, env=env)

    def test_default_source_is_devlog_ai_and_every_component_agrees(self):
        descriptor = migration.descriptor_from_inspect(rows_for("devlog-ai", self.owner))
        self.assertEqual(descriptor["project"], migration.PROJECT)
        self.assertTrue(all(c["composeProject"] == "devlog-ai"
                            for c in descriptor["components"].values()))
        migration.validate_descriptor(descriptor)

    def test_synthetic_source_has_its_own_identity_and_validates(self):
        default = migration.descriptor_from_inspect(rows_for("devlog-ai", self.owner))
        synthetic = migration.descriptor_from_inspect(
            rows_for(SYNTHETIC, self.owner), project=SYNTHETIC)
        self.assertEqual(synthetic["project"], SYNTHETIC)
        self.assertNotEqual(synthetic["sourceFingerprint"], default["sourceFingerprint"])
        migration.validate_descriptor(synthetic)

    def test_live_devlog_ai_stack_never_enters_a_synthetic_descriptor(self):
        live = rows_for("devlog-ai", self.owner)
        for row in live:
            row["Id"] = "f" + row["Id"][1:]
        mixed = rows_for(SYNTHETIC, self.owner) + live
        synthetic = migration.descriptor_from_inspect(mixed, project=SYNTHETIC)
        expected = migration.descriptor_from_inspect(rows_for(SYNTHETIC, self.owner),
                                                     project=SYNTHETIC)
        self.assertEqual(synthetic["sourceFingerprint"], expected["sourceFingerprint"])

    def test_invalid_project_names_are_refused(self):
        for name in ("", "../escape", "has space", "-leading", "x" * 64):
            with self.subTest(name=name), self.assertRaisesRegex(
                    migration.MigrationBlocked, "project identity is invalid"):
                migration.descriptor_from_inspect(rows_for(SYNTHETIC, self.owner), project=name)

    def test_retained_descriptor_cannot_be_reused_under_another_project(self):
        synthetic = migration.descriptor_from_inspect(
            rows_for(SYNTHETIC, self.owner), project=SYNTHETIC)
        with self.assertRaisesRegex(migration.MigrationBlocked, "different project"):
            migration.descriptor_from_inspect(
                rows_for("devlog-ai", self.owner), project="devlog-ai", retained=synthetic)

    def test_tampered_component_project_is_refused(self):
        descriptor = migration.descriptor_from_inspect(
            rows_for(SYNTHETIC, self.owner), project=SYNTHETIC)
        descriptor["components"]["backend"]["composeProject"] = "devlog-ai"
        with self.assertRaisesRegex(migration.MigrationBlocked, "component is malformed|identity or fingerprint is invalid"):
            migration.validate_descriptor(descriptor)


if __name__ == "__main__":
    unittest.main()
