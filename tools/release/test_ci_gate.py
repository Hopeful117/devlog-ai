import os
from pathlib import Path
import re
import subprocess
import unittest


GATE = Path(__file__).with_name("quality-gate.sh")
RELEASE_WORKFLOW = Path(__file__).parents[2] / ".github/workflows/release.yml"
APPLICATION_JOBS = {
    "MAVEN_STATUS": "success",
    "FRONTEND_STATUS": "success",
    "FRONTEND_E2E_STATUS": "success",
    "AI_ENGINE_RUNTIME_STATUS": "success",
    "AI_ENGINE_TESTS_STATUS": "success",
}
# Everything required (release mode, or a mixed or shared change).
ALL_REQUIRED = APPLICATION_JOBS | {
    "IMPACT_STATUS": "success",
    "APPLICATION_REQUIRED": "true",
    "OPERATIONS_REQUIRED": "true",
    "OPERATIONS_STATUS": "success",
    "RUN_FAST_VALIDATION": "true",
    "FAST_VALIDATION_STATUS": "success",
}
# Operations-only pull request: application jobs were intentionally not required and skipped.
OPERATIONS_ONLY = {
    "IMPACT_STATUS": "success",
    "APPLICATION_REQUIRED": "false",
    "OPERATIONS_REQUIRED": "true",
    "OPERATIONS_STATUS": "success",
    "RUN_FAST_VALIDATION": "true",
    "FAST_VALIDATION_STATUS": "success",
    **{key: "skipped" for key in APPLICATION_JOBS},
}
# Application-only pull request: operations validation was intentionally not required.
APPLICATION_ONLY = ALL_REQUIRED | {
    "OPERATIONS_REQUIRED": "false",
    "OPERATIONS_STATUS": "skipped",
}


def run_gate(**overrides):
    """Run the gate from an empty environment. A None override removes that variable."""
    environment = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")} | ALL_REQUIRED
    for key, value in overrides.items():
        if value is None:
            environment.pop(key, None)
        else:
            environment[key] = value
    return subprocess.run(["bash", str(GATE)], env=environment, capture_output=True, text=True)


class GateAssertions:
    def assertPasses(self, result):
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def assertFails(self, result):
        self.assertNotEqual(result.returncode, 0, result.stdout)


class QualityGateTest(GateAssertions, unittest.TestCase):

    def test_all_required_jobs_and_fast_gate_must_succeed(self):
        self.assertPasses(run_gate())

    def test_failed_cancelled_or_skipped_required_gate_fails_closed(self):
        for status in ("failure", "cancelled", "skipped"):
            with self.subTest(status=status):
                self.assertFails(run_gate(FAST_VALIDATION_STATUS=status))

    def test_external_gate_mode_accepts_only_an_intentionally_skipped_local_gate(self):
        self.assertPasses(run_gate(RUN_FAST_VALIDATION="false", FAST_VALIDATION_STATUS="skipped"))
        for status in ("success", "failure", "cancelled"):
            with self.subTest(status=status):
                self.assertFails(run_gate(RUN_FAST_VALIDATION="false", FAST_VALIDATION_STATUS=status))

    def test_required_application_job_failed_cancelled_or_skipped_fails(self):
        for key in APPLICATION_JOBS:
            for status in ("failure", "cancelled", "skipped"):
                with self.subTest(job=key, status=status):
                    self.assertFails(run_gate(**{key: status}))


class ImpactGateTest(GateAssertions, unittest.TestCase):
    def test_operations_only_change_passes_with_application_jobs_skipped(self):
        result = run_gate(**OPERATIONS_ONLY)
        self.assertPasses(result)

    def test_operations_only_change_still_requires_operations_success(self):
        for status in ("failure", "cancelled", "skipped"):
            with self.subTest(status=status):
                self.assertFails(run_gate(**(OPERATIONS_ONLY | {"OPERATIONS_STATUS": status})))

    def test_application_only_change_passes_with_operations_skipped(self):
        self.assertPasses(run_gate(**APPLICATION_ONLY))

    def test_not_required_application_job_that_failed_still_fails(self):
        for status in ("failure", "cancelled"):
            with self.subTest(status=status):
                self.assertFails(run_gate(**(OPERATIONS_ONLY | {"MAVEN_STATUS": status})))

    def test_impact_classification_must_succeed_and_fails_closed_when_missing(self):
        for status in ("failure", "cancelled", "skipped", ""):
            with self.subTest(status=status):
                self.assertFails(run_gate(**(OPERATIONS_ONLY | {"IMPACT_STATUS": status})))
        self.assertFails(run_gate(**(OPERATIONS_ONLY | {"IMPACT_STATUS": None})))

    def test_missing_requirement_flags_are_treated_as_required(self):
        # Without a requirement flag every component is required; skipped application jobs then fail.
        self.assertFails(run_gate(**(OPERATIONS_ONLY | {"APPLICATION_REQUIRED": None})))
        self.assertFails(run_gate(**(OPERATIONS_ONLY | {"OPERATIONS_REQUIRED": None, "OPERATIONS_STATUS": "skipped"})))

    def test_unknown_requirement_value_is_treated_as_required(self):
        self.assertFails(run_gate(**(OPERATIONS_ONLY | {"APPLICATION_REQUIRED": "no"})))

    def test_required_operations_job_skipped_fails(self):
        self.assertFails(run_gate(**(ALL_REQUIRED | {"OPERATIONS_STATUS": "skipped"})))


class ReleaseWorkflowPermissionTest(unittest.TestCase):
    def jobs(self):
        text = RELEASE_WORKFLOW.read_text()
        body = text.split("\njobs:\n", 1)[1]
        return dict(re.findall(r"(?ms)^  ([a-z][a-z-]*):\n(.*?)(?=^  [a-z][a-z-]*:\n|\Z)", body))

    def test_jobs_reading_the_staged_draft_can_see_draft_releases(self):
        readers = {name: job for name, job in self.jobs().items() if "github-release.sh" in job}
        self.assertTrue({"attest", "publish"} <= set(readers))
        for name, job in readers.items():
            if "github-release.sh check" in job and "github-release.sh fetch" not in job:
                continue
            with self.subTest(job=name):
                self.assertRegex(job, r"(?m)^      contents: write$")


if __name__ == "__main__":
    unittest.main()
