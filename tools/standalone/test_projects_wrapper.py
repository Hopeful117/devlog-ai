"""compose.sh projects: the operator reads Core's plan, types the slug, and only then is that plan applied."""

import shutil
import unittest

from test_owner_recovery_wrapper import HERE, INSTALLATION, OwnerRecoveryWrapperTest

DIGEST = "b" * 64
REPOSITORY = "00000000-0000-4000-8000-000000000001"


class ProjectsWrapperTest(unittest.TestCase):
    run_wrapper = OwnerRecoveryWrapperTest.run_wrapper
    recorded_calls = OwnerRecoveryWrapperTest.recorded_calls
    SECRETS = OwnerRecoveryWrapperTest.SECRETS

    def setUp(self):
        OwnerRecoveryWrapperTest.setUp(self)
        shutil.copy(HERE / "compose.yaml", self.root / "compose.yaml")
        self.answer_plan()

    def answer_plan(self, knowledge=0, changes="true", extra="", code=0):
        """Docker answers like Core: a plan for `plan`, one line otherwise."""
        plan = (f"Operation: X\nProject: Obsolete (obsolete), ACTIVE{extra}\n  repositories: 1\n"
                f"accepted-knowledge={knowledge}\nchanges={changes}\ndigest={DIGEST}\n")
        (self.root / "plan.txt").write_text(plan, encoding="utf-8")
        docker = self.root.parent / "bin" / "docker"
        docker.write_text(
            "#!/bin/sh\n"
            f"printf '%s\\n' \"$*\" >> '{self.calls}'\n"
            f"cat >> '{self.stdin_seen}'\n"
            f"case \"$*\" in *' projects plan '*) cat '{self.root}/plan.txt'; exit {code};; esac\n"
            "echo done\n", encoding="ascii")
        docker.chmod(0o755)

    def applied(self):
        return [call.split("app.jar ")[1] for call in self.recorded_calls() if " projects apply " in call]

    def test_typed_slug_applies_exactly_the_plan_shown(self):
        result = self.run_wrapper(["projects", "delete", "obsolete"], stdin=b"obsolete\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"repositories: 1", result.stdout)
        self.assertIn(b"permanently", result.stdout)
        self.assertNotIn(b"digest=", result.stdout)
        self.assertEqual(self.applied(), [f"projects apply {INSTALLATION} DELETE obsolete - {DIGEST}"])
        self.assertEqual(self.stdin_seen.read_text(), "", "the operator's answers must not reach Core")

    def test_every_operation_reaches_core(self):
        for arguments, expected in (
                (["archive", "obsolete"], "ARCHIVE obsolete -"),
                (["reactivate", "obsolete"], "REACTIVATE obsolete -"),
                (["agent", "obsolete", "open"], "OPEN_TO_AGENT obsolete -"),
                (["agent", "obsolete", "close"], "CLOSE_TO_AGENT obsolete -"),
                (["source", "obsolete", REPOSITORY, "follow"], f"FOLLOW_SOURCE obsolete {REPOSITORY}"),
                (["source", "obsolete", REPOSITORY, "unfollow"], f"UNFOLLOW_SOURCE obsolete {REPOSITORY}")):
            self.calls.unlink(missing_ok=True)
            result = self.run_wrapper(["projects", *arguments], stdin=b"obsolete\n")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.applied(), [f"projects apply {INSTALLATION} {expected} {DIGEST}"])
        self.calls.unlink()
        self.assertEqual(self.run_wrapper(["projects", "list"]).returncode, 0)
        self.assertTrue(self.recorded_calls()[0].endswith(f"projects list {INSTALLATION}"))

    def test_adding_a_project_applies_the_branch_and_digest_shown(self):
        url = "https://github.com/me/tool"
        for arguments, asked in ((["My Tool", url], "-"), (["My Tool", url, "next"], "next")):
            self.calls.unlink(missing_ok=True)
            self.answer_creation()
            result = self.run_wrapper(["projects", "add", *arguments], stdin=b"my-tool\n")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(b"Owner: the owner of mine", result.stdout)
            self.assertNotIn(b"digest=", result.stdout)
            self.assertNotIn(b"slug=", result.stdout)
            calls = [call.split("app.jar ")[1] for call in self.recorded_calls() if "-creation" in call]
            self.assertEqual(calls, [f"projects plan-creation {INSTALLATION} My Tool {url} {asked}",
                                     f"projects apply-creation {INSTALLATION} My Tool {url} trunk {DIGEST}"])
        self.assertEqual(self.stdin_seen.read_text(), "")

    def test_an_addition_that_is_refused_or_not_confirmed_applies_nothing(self):
        url = "https://github.com/me/tool"
        for options, answer in (({}, b"My Tool\n"), ({}, b""), ({"code": 1}, b"my-tool\n"),
                                ({"branch": "-x"}, b"my-tool\n"), ({"slug": ""}, b"\n")):
            self.answer_creation(**options)
            result = self.run_wrapper(["projects", "add", "My Tool", url], stdin=answer)
            self.assertEqual(result.returncode, 1)
        self.assertEqual([call for call in self.recorded_calls() if "apply-creation" in call], [])

    def answer_creation(self, slug="my-tool", branch="trunk", code=0):
        self.answer_plan(code=code)
        (self.root / "plan.txt").write_text(
            "Operation: CREATE\nProject: My Tool (my-tool)\nOwner: the owner of mine\n"
            f"slug={slug}\nbranch={branch}\ndigest={DIGEST}\n", encoding="utf-8")
        docker = self.root.parent / "bin" / "docker"
        docker.write_text(docker.read_text().replace("' projects plan '", "' projects plan-creation '"))

    def test_any_other_answer_applies_nothing(self):
        for answer in (b"", b"\n", b"Obsolete\n", b"yes\n", b"obsolete \n"):
            result = self.run_wrapper(["projects", "delete", "obsolete"], stdin=answer)
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"Nothing was changed", result.stderr)
        self.assertEqual(self.applied(), [])

    def test_accepted_knowledge_needs_a_second_confirmation(self):
        self.answer_plan(knowledge=3)
        for answers in (b"obsolete\n", b"obsolete\nobsolete\n", b"DELETE KNOWLEDGE\n"):
            self.assertEqual(self.run_wrapper(["projects", "delete", "obsolete"], stdin=answers).returncode, 1)
        self.assertEqual(self.applied(), [])
        result = self.run_wrapper(["projects", "delete", "obsolete"], stdin=b"obsolete\nDELETE KNOWLEDGE\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.applied(), [f"projects apply {INSTALLATION} DELETE obsolete - {DIGEST} "
                                          "--accepted-knowledge-confirmed"])

    def test_archiving_a_project_with_knowledge_needs_only_the_slug(self):
        self.answer_plan(knowledge=3)
        self.assertEqual(self.run_wrapper(["projects", "archive", "obsolete"], stdin=b"obsolete\n").returncode, 0)
        self.assertEqual(len(self.applied()), 1)

    def test_nothing_is_asked_when_core_refuses_or_has_nothing_to_change(self):
        self.answer_plan(changes="false")
        result = self.run_wrapper(["projects", "archive", "obsolete"], stdin=b"obsolete\n")
        self.assertEqual((result.returncode, self.applied()), (0, []))
        self.answer_plan(code=1)
        result = self.run_wrapper(["projects", "archive", "obsolete"], stdin=b"obsolete\n")
        self.assertEqual((result.returncode, self.applied()), (1, []))

    def test_wrong_usage_an_older_core_and_a_refused_guard_stop_before_docker(self):
        for arguments in ([], ["delete"], ["delete", "a", "b"], ["rename", "a"], ["list", "a"],
                          ["source", "a", REPOSITORY], ["source", "a", REPOSITORY, "pause"],
                          ["add", "a"], ["add", "a", "b", "c", "d"], ["agent", "a"], ["agent", "a", "toggle"]):
            result = self.run_wrapper(["projects", *arguments])
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"Usage", result.stderr)
        older = (self.root / "compose.yaml").read_text().replace("PROJECT_ADMINISTRATION", "OTHER")
        (self.root / "compose.yaml").write_text(older)
        result = self.run_wrapper(["projects", "delete", "obsolete"], stdin=b"obsolete\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"Update it first", result.stderr)
        self.assertEqual(self.recorded_calls(), [])


if __name__ == "__main__":
    unittest.main()
