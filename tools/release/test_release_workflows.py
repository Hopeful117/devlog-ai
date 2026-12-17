"""Workflow contracts: staging, attestation, cleanup and continuation keep their trust boundaries."""

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2] / ".github" / "workflows"
RELEASE = ROOT / "release.yml"
CONTINUE = ROOT / "release-continue.yml"


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def block(workflow, job):
    return workflow["jobs"][job]


def needs(workflow, job):
    value = block(workflow, job).get("needs", [])
    return set([value] if isinstance(value, str) else value)


def steps_text(workflow, job):
    return yaml.safe_dump(block(workflow, job)["steps"])


class ReleaseWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.workflow = load(RELEASE)

    def test_build_runs_in_parallel_with_quality_and_reserves_nothing(self):
        self.assertEqual(needs(self.workflow, "build"), {"preflight", "fast-validation"})
        text = steps_text(self.workflow, "build")
        for forbidden in ("github-release.sh", "stage.sh", "reserve", "GH_TOKEN"):
            self.assertNotIn(forbidden, text)

    def test_reservation_and_candidate_validation_wait_for_quality(self):
        self.assertEqual(needs(self.workflow, "stage"), {"preflight", "build", "quality", "mcp-quality"})
        self.assertIn("stage.sh built", steps_text(self.workflow, "stage"))

    def test_attestation_only_follows_staging_and_publication_only_follows_attestation(self):
        self.assertEqual(needs(self.workflow, "attest"), {"preflight", "stage"})
        self.assertEqual(needs(self.workflow, "publish"), {"preflight", "stage", "attest"})

    def test_attestation_has_bounded_attempts_and_fails_closed(self):
        attempts = [step for step in block(self.workflow, "attest")["steps"]
                    if str(step.get("uses", "")).startswith("actions/attest@")]
        self.assertEqual(len(attempts), 3)
        self.assertTrue(all(step.get("continue-on-error") is True for step in attempts))
        gate = [step for step in block(self.workflow, "attest")["steps"]
                if "grep -qw success" in str(step.get("run", ""))]
        self.assertEqual(len(gate), 1)

    def test_cleanup_discards_only_empty_reservations_after_an_unpublished_stage(self):
        job = block(self.workflow, "cleanup")
        self.assertIn("publish", needs(self.workflow, "cleanup"))
        self.assertIn("needs.stage.result == 'success'", job["if"])
        self.assertIn("discard-empty", steps_text(self.workflow, "cleanup"))
        self.assertNotIn("github-release.sh discard\n", steps_text(self.workflow, "cleanup"))

    def test_attempt_guards_keep_the_initial_release_strict(self):
        for job in ("build", "stage", "attest", "publish"):
            with self.subTest(job=job):
                self.assertIn("github.run_attempt == '1'", str(block(self.workflow, job)["if"]))

    def test_release_and_continuation_share_one_release_queue(self):
        continuation = load(CONTINUE)
        self.assertEqual(self.workflow["concurrency"]["group"], continuation["concurrency"]["group"])
        self.assertFalse(self.workflow["concurrency"]["cancel-in-progress"])
        self.assertFalse(continuation["concurrency"]["cancel-in-progress"])


class ContinuationWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.workflow = load(CONTINUE)
        self.text = CONTINUE.read_text(encoding="utf-8")

    def test_continuation_never_rebuilds_or_revalidates_the_candidate(self):
        for forbidden in ("build.sh", "stage.sh", "candidate_upgrade", "docker buildx", "mcp-quality"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.text)

    def test_continuation_refuses_reruns_of_itself(self):
        self.assertIn("github.run_attempt == '1'", str(block(self.workflow, "continue")["if"]))

    def test_continuation_attests_only_with_its_own_predicate_and_signer(self):
        self.assertNotIn("RELEASE_PREDICATE", self.text)
        self.assertNotIn("staged/predicate.json", self.text)
        self.assertIn("continuation/predicate.json", self.text)
        self.assertIn("release-continuation/v1", self.text)

    def test_continuation_identity_names_the_origin_build(self):
        self.assertIn("RELEASE_ORIGIN_RUN_ID", self.text)
        self.assertIn("RELEASE_ORIGIN_WORKFLOW_SHA", self.text)
        self.assertNotIn("GITHUB_RUN_ID:", self.text)

    def test_continuation_requires_explicit_public_confirmation_and_origin_admission(self):
        self.assertIn("CONFIRM_PUBLIC_ASSETS", self.text)
        self.assertIn("evidence.py admit", self.text)
        self.assertIn("evidence.py validate", self.text)

    def test_continuation_publishes_only_after_manifest_verification(self):
        steps = [step.get("name", "") for step in block(self.workflow, "continue")["steps"]]
        verify = next(i for i, name in enumerate(steps) if "Verify the manifest" in name)
        publish_step = next(i for i, name in enumerate(steps) if "publish once" in name)
        self.assertEqual(verify, publish_step)
        self.assertLess(steps.index("Verify every subject against its origin or declared continuation attestation"),
                        steps.index("Attest the validated manifest as this continuation"))

    def test_draft_and_tag_checks_stay_in_the_publish_operation(self):
        self.assertIn("github-release.sh publish", self.text)
        self.assertIn("github-release.sh verify-public", self.text)


class ContinuationReconciliationWiringTest(unittest.TestCase):
    """The continuation admits by publication state and re-decides subjects after every failed attempt."""

    def setUp(self):
        self.workflow = load(CONTINUE)
        self.text = CONTINUE.read_text(encoding="utf-8")

    def test_admission_observes_the_tag_and_branches_on_the_publication_state(self):
        self.assertIn("observe-tag", self.text)
        self.assertIn("--tag", self.text)
        self.assertIn("publication_state=$state", self.text)

    def test_every_retry_is_preceded_by_a_fresh_plan_and_guarded_by_missing_subjects(self):
        for attempt in ("subjects2", "subjects3"):
            with self.subTest(attempt=attempt):
                step = next(s for s in block(self.workflow, "continue")["steps"] if s.get("id") == attempt)
                self.assertIn("hashFiles('staged/missing-subjects.sha256')", str(step["if"]))
        plans = [s for s in block(self.workflow, "continue")["steps"]
                 if s.get("run") == "python3 tools/release/evidence.py plan staged"]
        self.assertEqual(len(plans), 3)

    def test_the_publication_step_is_idempotent_and_only_verifies_a_published_release(self):
        publish = next(s for s in block(self.workflow, "continue")["steps"] if "publish staged" in str(s.get("run", "")))
        self.assertIn("github-release.sh publish", publish["run"])


class DevelopmentCandidateWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.path = ROOT / "development-candidate.yml"
        self.workflow = load(self.path)
        self.text = self.path.read_text(encoding="utf-8")

    def test_is_manual_main_only_and_does_not_accept_a_candidate_source_sha(self):
        dispatch = self.workflow.get("on", self.workflow.get(True))
        self.assertEqual(set(dispatch), {"workflow_dispatch"})
        self.assertNotIn("source_sha", dispatch["workflow_dispatch"].get("inputs", {}))
        authorize = block(self.workflow, "authorize")
        script = next(step["run"] for step in authorize["steps"] if step.get("id") == "authorize")
        self.assertIn('test "$GITHUB_REF" = refs/heads/main', script)
        self.assertIn('test "$GITHUB_RUN_ATTEMPT" = 1', script)
        self.assertIn("github.sha", self.text)

    def test_build_and_publication_wait_for_all_exact_source_quality_gates(self):
        self.assertEqual(
            needs(self.workflow, "build-and-validate"),
            {"authorize", "quality", "mcp-quality"},
        )
        self.assertIn("fast-validation", needs(self.workflow, "quality"))
        self.assertIn("fast-validation", needs(self.workflow, "mcp-quality"))
        self.assertIn("test \"$(git -C ../source rev-parse HEAD)\" = \"$SOURCE_SHA\"", self.text)
        tooling_checkout = next(
            step for step in block(self.workflow, "build-and-validate")["steps"]
            if step.get("with", {}).get("path") == "tooling"
        )
        self.assertEqual(tooling_checkout["with"]["fetch-depth"], 0)

    def test_development_packages_are_precreated_and_public_and_attestations_are_distinct(self):
        self.assertIn("check-destinations", self.text)
        candidate_tool = (ROOT.parents[1] / "tools" / "release" / "development_candidate.py").read_text(
            encoding="utf-8",
        )
        self.assertIn("devlog-ai-development-manifests", candidate_tool)
        self.assertIn("devlog-ai-development-candidates", candidate_tool)
        self.assertIn("check-manifest-tag", self.text)
        self.assertGreaterEqual(self.text.count("actions/attest@"), 5)
        for step in block(self.workflow, "build-and-validate")["steps"]:
            if step.get("uses", "").startswith("actions/attest@"):
                self.assertFalse({"predicate-type", "predicate", "predicate-path", "sbom-path"} & step["with"].keys())
        self.assertNotIn("tools/release/stage.sh", self.text)
        self.assertNotIn("github-release.sh publish", self.text)

    def test_candidate_payload_artifacts_are_staged_before_manifest_creation(self):
        steps = block(self.workflow, "build-and-validate")["steps"]
        create = next(step for step in steps
                      if step.get("name") == "Create and attest candidate manifest, OCI payload and images")
        script = create["run"]
        self.assertLess(script.index("cp payload/*.artifact built/"),
                        script.index("development_candidate.py create built"))


class RetryPolicyWiringTest(unittest.TestCase):
    def test_every_external_read_in_the_continuation_is_retried(self):
        external = [line for line in CONTINUE.read_text(encoding="utf-8").splitlines()
                    if re.search(r"gh api \"?repos/|gh run download|skopeo inspect", line)
                    and "retry()" not in line]
        self.assertTrue(external)
        for line in external:
            with self.subTest(line=line.strip()):
                self.assertRegex(line, r"\bretry\b")


class BuildCacheGatingTest(unittest.TestCase):
    """Caches are opt-in per run and never fail the build when the runner cache endpoint is absent."""

    def cache_flags(self, env):
        import os
        import subprocess
        script = Path(__file__).with_name("build.sh").read_text(encoding="utf-8")
        function = script[script.index("cache_args()"):script.index("\n}\n", script.index("cache_args()")) + 3]
        command = f"{function}\ncache_args core"
        result = subprocess.run(["bash", "-c", command], capture_output=True, text=True,
                                env={"PATH": os.environ["PATH"], **env}, check=True)
        return result.stdout

    def test_no_cache_flags_without_the_opt_in(self):
        self.assertEqual(self.cache_flags({}), "")

    def test_no_cache_flags_without_the_runner_cache_endpoint(self):
        self.assertEqual(self.cache_flags({"RELEASE_BUILD_CACHE": "gha"}), "")

    def test_scoped_cache_flags_with_opt_in_and_endpoint(self):
        flags = self.cache_flags({"RELEASE_BUILD_CACHE": "gha", "ACTIONS_RUNTIME_TOKEN": "x",
                                  "ACTIONS_CACHE_URL": "y"})
        self.assertIn("type=gha,scope=release-core", flags)
        self.assertIn("mode=max,scope=release-core", flags)


if __name__ == "__main__":
    unittest.main()
