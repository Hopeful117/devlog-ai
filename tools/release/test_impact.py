import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import impact

HERE = Path(__file__).resolve().parent


class ClassifyTest(unittest.TestCase):
    def test_operations_only_change_requires_only_operations(self):
        result = impact.classify(["tools/standalone/deploy.py", "tools/operations/validate.sh",
                                  "tools/standalone/test_operations.py", "docs/decisions/ADR-090.md"])
        self.assertEqual(result["operations_required"], True)
        self.assertEqual(result["application_required"], False)
        self.assertFalse(result["unknown"])

    def test_application_only_change_does_not_require_operations(self):
        result = impact.classify(["backend/src/main/java/Foo.java", "frontend/src/app.ts"])
        self.assertTrue(result["application_required"])
        self.assertFalse(result["operations_required"])

    def test_mixed_change_requires_both(self):
        result = impact.classify(["tools/standalone/deploy.py", "ai-engine/app/main.py"])
        self.assertTrue(result["application_required"])
        self.assertTrue(result["operations_required"])

    def test_shared_contract_requires_everything(self):
        for path in ("tools/release/release.py", "tools/release/check_content.py",
                     "tools/release/quality-gate.sh", "devlog-contracts/src/Foo.java",
                     ".github/workflows/quality.yml", "docker-compose.yml",
                     "tools/standalone/compose.yaml"):
            with self.subTest(path=path):
                result = impact.classify([path])
                self.assertTrue(result["application_required"])
                self.assertTrue(result["operations_required"])

    def test_operations_workflow_is_operations_not_shared(self):
        result = impact.classify([".github/workflows/operations-release.yml"])
        self.assertFalse(result["application_required"])
        self.assertTrue(result["operations_required"])

    def test_operational_lazy_schema_files_are_operations_only(self):
        for path in ("tools/standalone/schema_contract.py", "tools/standalone/lazy_schema_contract.json",
                     "tools/standalone/lazy_schema_variants.json"):
            with self.subTest(path=path):
                result = impact.classify([path])
                self.assertFalse(result["application_required"])
                self.assertTrue(result["operations_required"])

    def test_tools_that_read_application_sources_stay_shared(self):
        # Their checks read ai-engine sources, a genuine application dependency.
        for path in ("tools/standalone/test_lazy_schema_contract.py",
                     "tools/standalone/generate_lazy_schema_contract.py",
                     "tools/standalone/oauth_variant_harness.py"):
            with self.subTest(path=path):
                result = impact.classify([path])
                self.assertTrue(result["application_required"])
                self.assertTrue(result["operations_required"])

    def test_docs_and_readme_require_nothing(self):
        result = impact.classify(["docs/stories/0297/story.md", "README.md"])
        self.assertFalse(result["application_required"])
        self.assertFalse(result["operations_required"])
        self.assertFalse(result["unknown"])

    def test_unrecognised_path_fails_closed_to_everything(self):
        for path in ("new-top-level/thing.txt", "backend/../escape.py", "/etc/passwd", "a\\b"):
            with self.subTest(path=path):
                result = impact.classify(["docs/x.md", path])
                self.assertTrue(result["unknown"])
                self.assertTrue(result["application_required"])
                self.assertTrue(result["operations_required"])

    def test_empty_change_set_fails_closed_to_everything(self):
        result = impact.classify([])
        self.assertTrue(result["unknown"])
        self.assertTrue(result["application_required"])
        self.assertTrue(result["operations_required"])


class GitHubOutputTest(unittest.TestCase):
    def git(self, cwd, *args):
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

    def test_cli_reads_the_real_diff_and_writes_the_gate_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                   "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
            (repo / "tools/standalone").mkdir(parents=True)
            (repo / "tools/standalone/deploy.py").write_text("a\n")
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True, env=env)
            base = self.git(repo, "rev-parse", "HEAD")
            subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=repo, check=True)
            (repo / "tools/standalone/deploy.py").write_text("b\n")
            subprocess.run(["git", "commit", "-qam", "ops"], cwd=repo, check=True, env=env)
            head = self.git(repo, "rev-parse", "HEAD")
            output = repo / "github-output"
            cwd = os.getcwd()
            try:
                os.chdir(repo)
                self.assertEqual(impact.main(["classify", "--base", base, "--head", head,
                                              "--github-output", str(output)]), 0)
            finally:
                os.chdir(cwd)
            self.assertEqual(output.read_text(),
                             "application_required=false\noperations_required=true\n")

    def test_malformed_sha_is_refused(self):
        with self.assertRaises(SystemExit):
            impact.changed_paths("main", "HEAD")

    def test_git_failure_fails_the_job(self):
        with self.assertRaises(SystemExit):
            impact.changed_paths("0" * 40, "1" * 40)


class ClassificationRulesTest(unittest.TestCase):
    def test_every_operations_exact_entry_exists(self):
        for path in sorted(impact.OPERATIONS_EXACT):
            with self.subTest(path=path):
                self.assertTrue((HERE.parents[1] / path).exists(), path)


if __name__ == "__main__":
    unittest.main()
