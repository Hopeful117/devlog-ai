"""The isolated recovery override must exist before any safe-mode startup.

compose.sh refuses DEVLOG_RECOVERY_SAFE_MODE=true without recovery.override.yaml.
The historical Keycloak import starts PostgreSQL in that mode, so it must write
the override itself rather than rely on the installation restore path.
"""

import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

import recovery


class RecoveryOverrideTest(unittest.TestCase):
    def test_writes_isolated_override_with_private_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            recovery.write_recovery_override(root)
            override = root / "recovery.override.yaml"
            self.assertTrue(override.is_file())
            self.assertEqual(stat.S_IMODE(override.stat().st_mode), 0o600)
            text = override.read_text(encoding="utf-8")
            self.assertIn("internal: true", text)
            self.assertIn("ports: !override []", text)

    def test_overwrites_stale_override_with_the_current_content(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "recovery.override.yaml").write_text("services: {}\n", encoding="utf-8")
            recovery.write_recovery_override(root)
            self.assertEqual(
                (root / "recovery.override.yaml").read_text(encoding="utf-8"),
                recovery.RECOVERY_OVERRIDE,
            )


if __name__ == "__main__":
    unittest.main()


class RecoverySafeStartupContractTest(unittest.TestCase):
    """Producer (write_recovery_override) and consumer (compose.sh safe mode), end to end."""

    SECRETS = {
        "postgres-bootstrap": "a" * 64, "devlog-db": "b" * 64, "keycloak-db": "c" * 64,
        "keycloak-admin": "d" * 64, "devlog-service-auth": "e" * 64,
        "devlog-credential-encryption": "A" * 43 + "=",
    }

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "installation"
        (self.root / "secrets").mkdir(parents=True)
        for name, value in self.SECRETS.items():
            (self.root / "secrets" / name).write_text(value + "\n", encoding="ascii")
        (self.root / ".env").write_text("POSTGRES_IMAGE=example\n", encoding="ascii")
        (self.root / ".project").write_text("devlog-0123456789abcdef\n", encoding="ascii")
        here = Path(__file__).resolve().parent
        shutil.copy(here / "compose.sh", self.root / "compose.sh")
        shutil.copy(here / "maintenance.py", self.root / "maintenance.py")
        fake = Path(temporary.name) / "bin"
        fake.mkdir()
        docker = fake / "docker"
        docker.write_text("#!/bin/sh\nexit 0\n", encoding="ascii")
        docker.chmod(0o755)
        self.environment = {
            "PATH": f"{fake}:/usr/bin:/bin", "HOME": temporary.name,
            "DEVLOG_RECOVERY_SAFE_MODE": "true",
        }

    def run_compose(self):
        return subprocess.run(
            ["bash", str(self.root / "compose.sh"), "config", "--quiet"],
            cwd=self.root, env=self.environment, capture_output=True, text=True, timeout=120,
        )

    def test_safe_mode_refuses_without_the_override_and_accepts_the_written_one(self):
        refused = self.run_compose()
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("override is missing", refused.stderr)
        recovery.write_recovery_override(self.root)
        accepted = self.run_compose()
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertNotIn("override is missing", accepted.stderr)
