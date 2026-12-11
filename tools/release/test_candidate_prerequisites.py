"""Early candidate gate: prerequisites fail before any build, through the production validators."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import candidate_prerequisites as gate
import release

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "release.yml"
RC19 = "v0.4.0-rc.19"
RC19_SHA = "61ebfb51547370718e75cf1415a6be70cfd6360dc9a89774c2691f9ba19bc881"


def job_block(text, name):
    start = text.index(f"\n  {name}:\n") + 1
    following = [text.index(f"\n  {other}:\n", start + 1) for other in
                 ("fast-validation", "quality", "mcp-quality", "build", "attest", "publish")
                 if f"\n  {other}:\n" in text[start + 1:]]
    end = min(following) if following else len(text)
    return text[start:end]


class CandidatePrerequisitesTest(unittest.TestCase):
    def test_user_owned_age_is_refused_by_the_production_validator(self):
        import recovery
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / "age"
            if os.geteuid() == 0 or not Path("/usr/local/bin/age").exists():
                self.skipTest("needs a non-root owner and a pinned age to copy")
            shutil.copyfile("/usr/local/bin/age", copy)
            copy.chmod(0o755)
            with patch.object(recovery, "AGE_SYSTEM_DIRS", (Path(directory),)):
                with self.assertRaisesRegex(recovery.RecoveryError, "root-owned"):
                    gate.check(RC19, RC19_SHA)

    def test_gate_requires_exactly_the_source_version_and_digest(self):
        with self.assertRaisesRegex(release.ReleaseError, "Usage"):
            gate.main(["only-one-argument"])

    def test_preflight_job_runs_the_early_gate_before_any_build_job(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        preflight = job_block(text, "preflight")
        self.assertIn("Install pinned candidate backup tooling", preflight)
        self.assertIn("python3 tools/release/candidate_prerequisites.py", preflight)
        self.assertLess(preflight.index("Install pinned candidate backup tooling"),
                        preflight.index("candidate_prerequisites.py"))
        # The early gate (preflight) still precedes every build and every candidate step.
        build = job_block(text, "build")
        self.assertIn("needs: [preflight, fast-validation]", build)
        stage = job_block(text, "stage")
        self.assertIn("needs: [preflight, build, quality, mcp-quality]", stage)
        self.assertIn("Screen candidate bytes and validate the optional disposable upgrade", stage)

    def test_artifact_dependent_validation_is_not_in_the_early_gate(self):
        source = Path(gate.__file__).read_text(encoding="utf-8")
        for artifact_step in ("validate_candidate", "isolated_transition", "check_jar", "stage.sh"):
            self.assertNotIn(artifact_step, source)


if __name__ == "__main__":
    unittest.main()
