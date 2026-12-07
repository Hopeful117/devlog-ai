import os
from pathlib import Path
import subprocess
import unittest


GATE = Path(__file__).with_name("quality-gate.sh")
APPLICATION_SUCCESS = {
    "MAVEN_STATUS": "success",
    "FRONTEND_STATUS": "success",
    "FRONTEND_E2E_STATUS": "success",
    "AI_ENGINE_RUNTIME_STATUS": "success",
    "AI_ENGINE_TESTS_STATUS": "success",
}


class QualityGateTest(unittest.TestCase):
    def run_gate(self, **overrides):
        environment = os.environ | APPLICATION_SUCCESS | {
            "RUN_FAST_VALIDATION": "true",
            "FAST_VALIDATION_STATUS": "success",
        } | overrides
        return subprocess.run(
            ["bash", str(GATE)],
            env=environment,
            capture_output=True,
            text=True,
        )

    def test_all_required_jobs_and_fast_gate_must_succeed(self):
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_failed_cancelled_or_skipped_required_gate_fails_closed(self):
        for status in ("failure", "cancelled", "skipped"):
            with self.subTest(status=status):
                result = self.run_gate(FAST_VALIDATION_STATUS=status)
                self.assertNotEqual(result.returncode, 0)

    def test_external_gate_mode_accepts_only_an_intentionally_skipped_local_gate(self):
        result = self.run_gate(
            RUN_FAST_VALIDATION="false",
            FAST_VALIDATION_STATUS="skipped",
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        for status in ("success", "failure", "cancelled"):
            with self.subTest(status=status):
                result = self.run_gate(
                    RUN_FAST_VALIDATION="false",
                    FAST_VALIDATION_STATUS=status,
                )
                self.assertNotEqual(result.returncode, 0)

    def test_failed_cancelled_or_skipped_application_job_fails(self):
        for key in APPLICATION_SUCCESS:
            for status in ("failure", "cancelled", "skipped"):
                with self.subTest(job=key, status=status):
                    result = self.run_gate(**{key: status})
                    self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
