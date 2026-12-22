"""The rehearsal's own rules, without Docker: chain and pins, transition records, designation and refusals."""
import json
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import v109_lineage_rehearsal as rehearsal


class LineageRehearsalTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        silent = patch.object(rehearsal, "report")
        self.report = silent.start()
        self.addCleanup(silent.stop)

    def test_every_version_is_pinned_and_the_run_matches_the_bootstrap_pin(self):
        for version in ("ops-8", *rehearsal.BEFORE_V109, *rehearsal.AFTER_V109):
            pin = rehearsal.operations_pin(version)
            self.assertEqual(pin["operationsVersion"], version)
            if "workflowRunId" in pin:
                self.assertEqual(pin["workflowRunId"], rehearsal.RUNS[version])
        with self.assertRaisesRegex(rehearsal.StageFailed, "not pinned"):
            rehearsal.operations_pin("ops-999")

    def record(self, **values):
        path = self.root / rehearsal.deploy.OPERATIONS_TRANSITION_HISTORY / ("b" * 64) / "transition.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"state": "SUCCEEDED", "predecessorManifestSha256": "a" * 64, **values}))

    def test_transition_must_be_recorded_complete_and_from_the_exact_predecessor(self):
        with self.assertRaisesRegex(rehearsal.StageFailed, "no completed transition"):
            rehearsal.require_recorded_transition(self.root, "a" * 64, "b" * 64)
        self.record()
        rehearsal.require_recorded_transition(self.root, "a" * 64, "b" * 64)
        for values in ({"state": "INSTALLING"}, {"predecessorManifestSha256": "c" * 64}):
            self.record(**values)
            with self.subTest(values=values), self.assertRaises(rehearsal.StageFailed):
                rehearsal.require_recorded_transition(self.root, "a" * 64, "b" * 64)

    def test_corrected_code_is_only_ops_25_plus_each_merged_fix(self):
        standalone = Path(rehearsal.deploy.__file__).parent
        for name, fix, correct in (("historical_migration.py", "HANDOFF_FIX", rehearsal.corrected_handoff),
                                   ("recovery.py", "RESTORE_FIX", rehearsal.corrected_restore)):
            with self.subTest(name=name):
                installed = standalone / name
                self.assertNotEqual(correct(installed), installed.read_text(encoding="utf-8"))
                other = self.root / name
                other.write_bytes(installed.read_bytes() + b"\n")
                with self.assertRaisesRegex(rehearsal.StageFailed, "published in ops-25"):
                    correct(other)
                with patch.object(rehearsal, fix, getattr(rehearsal, fix)[:1]), \
                        self.assertRaisesRegex(rehearsal.StageFailed, "merged on main"):
                    correct(installed)

    def test_cutover_launcher_uses_the_corrected_restore_and_keeps_refusals(self):
        cutover = Path(rehearsal.deploy.__file__).with_name("fresh_cutover.py")
        corrected = self.root / "corrected-recovery.py"
        corrected.write_text(rehearsal.corrected_restore(cutover.with_name("recovery.py")), encoding="utf-8")
        arguments = ["preflight", "--root", str(self.root), "--backup-output", str(self.root / "b"),
                     "--recovery-identity", str(corrected), "--target-destination", str(self.root / "t")]
        command = [sys.executable, "-I", "-B", "-c"]
        launched = subprocess.run([*command, rehearsal.CORRECTED_CUTOVER, cutover, corrected, *arguments],
                                  capture_output=True, text=True)
        direct = subprocess.run([sys.executable, "-I", "-B", cutover.with_name("deploy.py"), "fresh-cutover",
                                 *arguments], capture_output=True, text=True)
        self.assertEqual((launched.returncode, launched.stdout), (1, ""), launched.stderr)
        self.assertIn(launched.stderr.strip().removeprefix("Deployment blocked: "), direct.stderr)
        probe = rehearsal.CORRECTED_CUTOVER.replace(
            "module.main(sys.argv[3:])", "print(hasattr(module.sibling('recovery'), 'make_private_parents'), "
            "module.sibling('recovery').__file__)")
        self.assertNotEqual(probe, rehearsal.CORRECTED_CUTOVER)
        seen = subprocess.run([*command, probe, cutover, corrected], capture_output=True, text=True)
        self.assertEqual(seen.stdout.split(), ["True", str(cutover.with_name("recovery.py"))], seen.stderr)

    def test_update_failure_reports_the_recorded_stage_and_keeps_the_refusal(self):
        (self.root / ".standalone-operation.json").write_text(
            json.dumps({"lastProvenStage": "STAGING_TARGET", "outcome": "FAILED_PRE_MIGRATION", "other": "x"}))
        with patch.object(rehearsal, "manager", side_effect=rehearsal.StageFailed("refused")), \
                self.assertRaisesRegex(rehearsal.StageFailed, "^refused$"):
            rehearsal.update_to_candidate(self.root, self.root, self.root)
        detail = self.report.call_args.kwargs
        self.assertEqual(detail["lastProvenStage"], "STAGING_TARGET")
        self.assertNotIn("other", detail)

    def test_in_memory_code_runs_as_the_installed_script(self):
        installed = Path(rehearsal.deploy.__file__).with_name("historical_migration.py")
        arguments = ["authorize-cutover", "--target", str(self.root), "--operation-id",
                     "00000000-0000-4000-8000-000000000000", "--fresh-backup", str(self.root / "b"), "--confirm", "x"]
        direct = subprocess.run([sys.executable, "-I", "-B", installed, *arguments], capture_output=True, text=True)
        launched = subprocess.run([sys.executable, "-I", "-B", "-c", rehearsal.IN_MEMORY, installed, *arguments],
                                  input=rehearsal.corrected_handoff(installed), capture_output=True, text=True)
        self.assertIn("destination has no fresh-cluster handoff", direct.stderr)
        self.assertEqual((launched.returncode, launched.stderr), (direct.returncode, direct.stderr))
        probe = subprocess.run([sys.executable, "-I", "-B", "-c", rehearsal.IN_MEMORY, installed, *arguments],
                               input=f"import sys, os\nsys.path.insert(0, {str(installed.parent)!r})\n"
                                     "import maintenance\nprint(maintenance.is_fresh_release_manager(os.getpid()))",
                               capture_output=True, text=True)
        self.assertEqual(probe.stdout.strip(), "True", probe.stderr)

    def test_designation_is_written_once_and_only_on_a_released_target(self):
        with self.assertRaisesRegex(rehearsal.StageFailed, "released target"):
            rehearsal.designate(self.root)
        self.assertEqual(list(self.root.iterdir()), [])
        with patch.object(rehearsal.runtime_identity, "has_binding", return_value=True):
            rehearsal.designate(self.root)
            with self.assertRaises(FileExistsError):
                rehearsal.designate(self.root)
        self.assertEqual(rehearsal.deploy.development_policy(self.root), rehearsal.DESIGNATION)
        path = self.root / rehearsal.deploy.DEVELOPMENT_POLICY
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_released_target_refuses_a_disposable_designation(self):
        """Why the rehearsal uses the permanent scope: the product's own rule."""
        with patch.object(rehearsal.runtime_identity, "has_binding", return_value=True), \
                patch.object(rehearsal, "DESIGNATION", dict(rehearsal.DESIGNATION, scope="DISPOSABLE")):
            rehearsal.designate(self.root)
        with patch.object(rehearsal.deploy.maintenance, "released_runtime", return_value={"project": "fixture"}), \
                self.assertRaisesRegex(rehearsal.deploy.DeploymentBlocked, "no designated released personal"):
            rehearsal.deploy.released_transition(self.root)

    def test_update_requires_the_candidate_release_and_all_three_migrations(self):
        with patch.object(rehearsal, "manager"), \
                patch.object(rehearsal, "active_release", return_value=rehearsal.V109_RELEASE), \
                self.assertRaisesRegex(rehearsal.StageFailed, "without selecting"):
            rehearsal.update_to_candidate(self.root, self.root, self.root)
        for applied, passes in (("109,110,111\n", True), ("109,110\n", False)):
            with self.subTest(applied=applied), patch.object(rehearsal, "manager"), \
                    patch.object(rehearsal, "active_release", return_value=rehearsal.CANDIDATE_RELEASE), \
                    patch.object(rehearsal.cu, "sql", return_value=applied):
                if passes:
                    rehearsal.update_to_candidate(self.root, self.root, self.root)
                else:
                    with self.assertRaisesRegex(rehearsal.StageFailed, "unexpected migrations"):
                        rehearsal.update_to_candidate(self.root, self.root, self.root)

    def test_continuity_must_cover_every_recorded_transition(self):
        with patch.object(rehearsal, "selected_manager", return_value=self.root / "deploy.py"):
            with patch.object(rehearsal, "sh", return_value=f"{len(rehearsal.AFTER_V109)}\n"):
                rehearsal.require_continuity(self.root)
            with patch.object(rehearsal, "sh", return_value="1\n"), \
                    self.assertRaisesRegex(rehearsal.StageFailed, "covers 1 transitions"):
                rehearsal.require_continuity(self.root)

    def baseline(self, exit_code, receipt):
        user = {"subject": "subject-1", "username": "u", "password": "p"}
        outcome = {"exitCode": exit_code, "tokensObtained": 3, "confirmationsSupplied": 2,
                   "output": "refused eyJhbGciOiJIUzI1NiJ9.payload.signature"}
        with patch.object(rehearsal.ceremony, "run_baseline", return_value=outcome), \
                patch.object(rehearsal, "manager", return_value=receipt), \
                patch.object(rehearsal, "active_release", return_value="r"), \
                patch.object(rehearsal.deploy.operations, "classify"):
            rehearsal.establish_baseline(self.root, self.root, user, "image")

    def test_baseline_needs_the_ceremony_and_cores_own_receipt(self):
        self.baseline(0, "Baseline state: ESTABLISHED\nsubject=subject-1\n")
        for receipt in ("Baseline state: ISSUED\nsubject=subject-1\n",
                        "Baseline state: ESTABLISHED\nsubject=someone-else\n"):
            with self.subTest(receipt=receipt), self.assertRaisesRegex(rehearsal.StageFailed, "does not report"):
                self.baseline(0, receipt)
        with self.assertRaisesRegex(rehearsal.StageFailed, "after 3 logins") as refused:
            self.baseline(1, "")
        self.assertNotIn("eyJ", str(refused.exception))


if __name__ == "__main__":
    unittest.main()
