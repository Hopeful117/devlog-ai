"""Attestation capability gate: deterministic, pipefail-safe, distinct diagnostics.

A fake `gh` on PATH replaces the GitHub CLI. The wide-output case writes far more
help text after the matching line than a pipe buffer holds, so an early-closing
`grep -q` reproduces the SIGPIPE race deterministically.
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOOTSTRAP = HERE / "bootstrap.sh"
WORKFLOW = HERE.parents[1] / ".github" / "workflows" / "release.yml"

WIDE_HELP = (
    "Verify attestations.\n"
    "  -b, --bundle string   Path to bundle on disk\n"
    "  --signer-digest string  Enforce signer digest\n"
)

FAKE_GH = {
    # Matching flags first, then far more output than a pipe buffer holds.
    "wide": "printf '%s' \"$HELP\"\nhead -c 12000000 /dev/zero | tr '\\0' 'x'\nprintf '\\n'\n",
    "absent": "printf 'Verify attestations.\\n  --signer-digest string\\n'\n",
    "error": "printf 'gh: unexpected failure\\n' >&2\nexit 2\n",
}


class AttestationCapabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.bin = Path(self._tmp.name) / "bin"
        self.bin.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def install_gh(self, mode: str) -> None:
        script = self.bin / "gh"
        script.write_text("#!/usr/bin/env bash\n" + "HELP=" + _quote(WIDE_HELP) + "\n" + FAKE_GH[mode])
        script.chmod(0o755)

    def env(self) -> dict:
        return {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": os.environ.get("HOME", "/tmp")}

    def run_gate(self, flag: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", "-c", 'source "$1"; require_gh_attestation_flag "$2"', "gate", str(BOOTSTRAP), flag],
            capture_output=True, text=True, env=self.env(), timeout=120, check=False,
        )

    def test_wide_help_with_capability_passes(self) -> None:
        self.install_gh("wide")
        completed = self.run_gate("--bundle string")
        self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_early_closing_grep_pattern_reproduces_the_race(self) -> None:
        # Witness: the removed pattern fails on the same wide output, so the fake
        # reproduces the defect and the passing test above is a real regression check.
        self.install_gh("wide")
        completed = subprocess.run(
            ["bash", "-c", "set -euo pipefail; gh attestation verify --help 2>&1 | grep -q -- '--bundle string'"],
            capture_output=True, text=True, env=self.env(), timeout=120, check=False,
        )
        self.assertNotEqual(completed.returncode, 0)

    def test_missing_capability_is_reported_as_missing(self) -> None:
        self.install_gh("absent")
        completed = self.run_gate("--bundle string")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("'--bundle string' is unavailable", completed.stderr)
        self.assertIn("offline attestation bundle verification is required", completed.stderr)

    def test_gh_failure_is_reported_as_unreadable_not_missing(self) -> None:
        self.install_gh("error")
        completed = self.run_gate("--bundle string")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("could not be read", completed.stderr)
        self.assertNotIn("is unavailable", completed.stderr)

    def test_release_preflight_uses_the_shared_gate(self) -> None:
        text = WORKFLOW.read_text()
        self.assertIn("source tools/standalone/bootstrap.sh", text)
        self.assertIn("require_gh_attestation_flag --signer-digest", text)
        self.assertNotIn("gh attestation verify --help |", text)

    def test_installer_fetch_uses_the_shared_gate(self) -> None:
        text = BOOTSTRAP.read_text()
        self.assertIn("require_gh_attestation_flag '--bundle string'", text)
        self.assertNotIn("gh attestation verify --help 2>&1 | grep", text)


def _quote(value: str) -> str:
    return "'" + value.replace("'", "'\\''") + "'"


if __name__ == "__main__":
    unittest.main()
