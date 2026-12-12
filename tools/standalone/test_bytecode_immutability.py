"""Installed operations directories stay immutable: a manager invocation writes no bytecode beside them.

Regression for the ops-7 installation failure: an installed manager invoked without -B wrote __pycache__
beside its modules, and the strict inventory check then refused the selected version.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class InstalledManagerBytecodeTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.installed = Path(temporary.name) / "operations-version"
        self.installed.mkdir()
        for source in HERE.glob("*.py"):
            shutil.copy(source, self.installed / source.name)

    def run_manager(self, script: str, *arguments: str) -> subprocess.CompletedProcess:
        # Deliberately without -B: this is the invocation shape that produced the defect.
        env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
        return subprocess.run([sys.executable, "-I", str(self.installed / script), *arguments],
                              cwd=self.installed.parent, capture_output=True, timeout=120, check=False, env=env)

    def test_deploy_manager_writes_no_bytecode_beside_itself(self):
        self.run_manager("deploy.py", "identity-assess", "/nonexistent-installation")
        self.assertFalse((self.installed / "__pycache__").exists())

    def test_recovery_and_maintenance_write_no_bytecode(self):
        self.run_manager("recovery.py", "--help")
        self.run_manager("maintenance.py", "--help")
        self.assertFalse((self.installed / "__pycache__").exists())


if __name__ == "__main__":
    unittest.main()
