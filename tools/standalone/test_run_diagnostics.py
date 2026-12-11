"""Subprocess failures keep the operation, exit status and bounded redacted diagnostics, never argv."""

import sys
from pathlib import Path
import unittest

import deploy


class RunDiagnosticsTest(unittest.TestCase):
    def test_operation_names_omit_arguments_and_keep_the_script_and_subcommand(self):
        self.assertEqual(deploy.operation_name(
            [sys.executable, "-I", "/x/recovery.py", "preflight", "--identity", "/secret/id"]),
            f"{Path(sys.executable).name} recovery.py preflight")
        self.assertEqual(deploy.operation_name(["/x/compose.sh", "exec", "-T", "core"]), "compose.sh exec")
        self.assertEqual(deploy.operation_name(["docker", "image", "inspect", "img"]), "docker image")
        self.assertEqual(deploy.operation_name(["age-keygen", "-y", "/tmp/k"]), "age-keygen")

    def test_redaction_removes_secret_shapes_and_named_environment_values(self):
        raw = (b"error AGE-SECRET-KEY-1ABCDEFGHJKLMNPQRSTUVWXYZ0123456789ABCDEFGHJKLMNPQRST "
               b"token eyJhbGciOi.payload123.sig456 password=hunter2hunter2 "
               b"https://user:pw1234567@host/x ghp_abcdefghijklmnop value-from-env-ABCDEFGH")
        text = deploy.redacted_tail(raw, {"DB_PASSWORD": "value-from-env-ABCDEFGH"})
        for secret in ("AGE-SECRET-KEY-1ABC", "eyJhbGciOi", "hunter2hunter2", "pw1234567",
                       "ghp_abcdefghijklmnop", "value-from-env-ABCDEFGH"):
            self.assertNotIn(secret, text)
        self.assertIn("<redacted>", text)

    def test_tail_is_bounded_to_the_last_lines_and_limit(self):
        raw = ("line\n" * 2000).encode()
        self.assertLessEqual(len(deploy.redacted_tail(raw, {})), deploy.DIAGNOSTIC_LIMIT)
        self.assertEqual(deploy.redacted_tail(b"", {}), "no diagnostic output")

    def test_failure_reports_status_and_diagnostic_without_arguments(self):
        with self.assertRaises(deploy.DeploymentBlocked) as caught:
            deploy.run_command(
                [sys.executable, "-c",
                 "import sys; sys.stderr.write('persistent age must be root-owned token=abc123secretvalue'); sys.exit(7)",
                 "--identity", "/very/sensitive/identity/path"],
                cwd=Path("."))
        message = str(caught.exception)
        self.assertIn("exited with status 7", message)
        self.assertIn("persistent age must be root-owned", message)
        self.assertNotIn("abc123secretvalue", message)
        self.assertNotIn("/very/sensitive/identity/path", message)

    def test_missing_executable_is_reported_as_not_started(self):
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "could not start: no-such-tool"):
            deploy.run_command(["no-such-tool-0297"], cwd=Path("."))


if __name__ == "__main__":
    unittest.main()
