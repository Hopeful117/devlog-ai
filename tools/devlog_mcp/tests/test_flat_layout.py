"""The MCP supervisor tooling imports and verifies from a flat installed operations directory.

The operations archive ships these modules as flat files beside release.py (ADR-090 D19), with no
checkout around them. The same source must import there and must find the verifier beside it.
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
FLAT = {"mcp_runtime.py": "runtime.py", "mcp_distribution.py": "distribution.py",
        "mcp_status.py": "status.py", "mcp_deploy.py": "deploy.py"}


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class FlatInstalledLayoutTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(tempfile.mkdtemp(prefix="devlog-mcp-flat-"))
        for flat, source in FLAT.items():
            shutil.copy(SOURCE / source, self.directory / flat)
        (self.directory / "release.py").write_text("print('stub verifier')\n", encoding="utf-8")
        self.saved_path = list(sys.path)
        sys.path.insert(0, str(self.directory))

    def tearDown(self) -> None:
        sys.path[:] = self.saved_path
        for name in list(sys.modules):
            if name in {"mcp_runtime", "mcp_distribution", "mcp_status", "mcp_deploy"}:
                del sys.modules[name]
        shutil.rmtree(self.directory, ignore_errors=True)

    def test_flat_modules_import_without_a_checkout(self) -> None:
        status = load(self.directory / "mcp_status.py", "mcp_status_flat")
        deploy = load(self.directory / "mcp_deploy.py", "mcp_deploy_flat")
        self.assertTrue(callable(status.main))
        self.assertTrue(callable(deploy.prepare_verified_release))

    def test_verifier_resolves_beside_the_installed_modules(self) -> None:
        distribution = load(self.directory / "mcp_distribution.py", "mcp_distribution_flat")
        verifier, working_directory = distribution.release_verifier(Path("/nonexistent-checkout"))
        self.assertEqual(verifier, self.directory / "release.py")
        self.assertEqual(working_directory, self.directory)

    def test_checkout_verifier_wins_when_present(self) -> None:
        distribution = load(self.directory / "mcp_distribution.py", "mcp_distribution_checkout")
        checkout = Path(tempfile.mkdtemp(prefix="devlog-mcp-checkout-"))
        try:
            (checkout / "tools/release").mkdir(parents=True)
            (checkout / "tools/release/release.py").write_text("", encoding="utf-8")
            verifier, working_directory = distribution.release_verifier(checkout)
            self.assertEqual(verifier, checkout / "tools/release/release.py")
            self.assertEqual(working_directory, checkout)
        finally:
            shutil.rmtree(checkout, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
