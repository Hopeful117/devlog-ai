"""compose.sh recover-project-owner: the supported operator invocation reaches the Core command intact."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
INSTALLATION = "devlog-0123456789abcdef"
DESTINATION = "92cb6415-6593-49d5-9158-118e28c7f226"
MEMBERSHIP = "00000000-0000-4000-8000-000000000009"
DIGEST = "a" * 64
# Records each guard call; exits 1 (refusal) when the directory contains a refuse-guard marker.
STUB_GUARD = """import os, sys
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "guard-calls.txt"), "a", encoding="ascii") as stream:
    stream.write(" ".join(sys.argv[1:]) + "\\n")
sys.exit(1 if os.path.exists(os.path.join(here, "refuse-guard")) else 0)
"""


class OwnerRecoveryWrapperTest(unittest.TestCase):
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
        (self.root / ".project").write_text(INSTALLATION + "\n", encoding="ascii")
        shutil.copy(HERE / "compose.sh", self.root / "compose.sh")
        shutil.copy(HERE / "maintenance.py", self.root / "maintenance.py")
        # Stub guard: the real Story 0297 guard needs a PostgreSQL container and is covered by
        # test_installation_identity.py. This records the call and refuses when refuse-guard exists.
        (self.root / "installation_identity.py").write_text(STUB_GUARD, encoding="ascii")
        fake = Path(temporary.name) / "bin"
        fake.mkdir()
        self.calls = Path(temporary.name) / "calls.txt"
        self.stdin_seen = Path(temporary.name) / "stdin.txt"
        docker = fake / "docker"
        # Records each invocation's arguments and the stdin it was given, then succeeds.
        docker.write_text(
            "#!/bin/sh\n"
            f"printf '%s\\n' \"$*\" >> '{self.calls}'\n"
            f"cat >> '{self.stdin_seen}' 2>/dev/null || true\n"
            "exit 0\n",
            encoding="ascii",
        )
        docker.chmod(0o755)
        self.environment = {"PATH": f"{fake}:/usr/bin:/bin", "HOME": temporary.name}

    def run_wrapper(self, arguments, stdin=b""):
        return subprocess.run(
            ["bash", str(self.root / "compose.sh"), *arguments],
            cwd=self.root, env=self.environment, input=stdin,
            capture_output=True, timeout=120,
        )

    def recorded_calls(self):
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def test_plan_reaches_the_core_command_with_the_installation_identity(self):
        result = self.run_wrapper(["recover-project-owner", "plan", DESTINATION, MEMBERSHIP])
        self.assertEqual(result.returncode, 0, result.stderr)
        call = self.recorded_calls()[0]
        self.assertIn(
            f"exec -T core java -jar /app/app.jar recover-project-owner plan {INSTALLATION} {DESTINATION} {MEMBERSHIP}",
            call)

    def test_apply_passes_the_identity_proof_on_stdin_and_the_digest_as_an_argument(self):
        result = self.run_wrapper(
            ["recover-project-owner", "apply", DESTINATION, DIGEST, MEMBERSHIP],
            stdin=b"fixture.id.token\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        call = self.recorded_calls()[0]
        self.assertIn(
            f"exec -T core java -jar /app/app.jar recover-project-owner apply {INSTALLATION} {DESTINATION} "
            f"{DIGEST} {MEMBERSHIP}", call)
        self.assertEqual(self.stdin_seen.read_text().strip(), "fixture.id.token")

    def test_assignment_plan_reaches_the_core_assignment_command(self):
        result = self.run_wrapper(["assign-project-owner", "plan", DESTINATION, MEMBERSHIP])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            f"exec -T core java -jar /app/app.jar assign-project-owner plan {INSTALLATION} {DESTINATION} {MEMBERSHIP}",
            self.recorded_calls()[0])

    def test_assignment_apply_passes_the_identity_proof_on_stdin(self):
        result = self.run_wrapper(
            ["assign-project-owner", "apply", DESTINATION, DIGEST, MEMBERSHIP], stdin=b"fixture.id.token\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.stdin_seen.read_text().strip(), "fixture.id.token")

    def test_the_selection_guard_refusal_blocks_the_core_command(self):
        (self.root / "refuse-guard").write_text("", encoding="ascii")
        result = self.run_wrapper(["recover-project-owner", "plan", DESTINATION, MEMBERSHIP])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.recorded_calls(), [])

    def test_the_selection_guard_receives_the_memberships_before_any_apply(self):
        result = self.run_wrapper(
            ["recover-project-owner", "apply", DESTINATION, DIGEST, MEMBERSHIP],
            stdin=b"fixture.id.token\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        guard = (self.root / "guard-calls.txt").read_text().splitlines()
        self.assertEqual(guard, [f"owner-selection {self.root} {MEMBERSHIP}"])

    def test_usage_errors_are_refused_before_any_container_is_started(self):
        for arguments in (
            ["recover-project-owner"],
            ["recover-project-owner", "plan", DESTINATION],
            ["recover-project-owner", "publish", DESTINATION, MEMBERSHIP],
        ):
            with self.subTest(arguments=arguments):
                result = self.run_wrapper(arguments)
                self.assertEqual(result.returncode, 1)
                self.assertIn("Usage", result.stderr.decode("utf-8", errors="replace"))
        self.assertEqual(self.recorded_calls(), [])


if __name__ == "__main__":
    unittest.main()
