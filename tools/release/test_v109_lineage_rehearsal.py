"""The rehearsal's own rules, without Docker: chain and pins, transition records, designation and refusals."""
import json
import stat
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

    def test_the_corrected_candidates_only_authorizing_version_is_selected_before_the_update(self):
        self.assertEqual(rehearsal.AFTER_V109[-3:], ("ops-30", "ops-31", "ops-32"))
        self.assertIsNone(rehearsal.SUCCESSOR)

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

    def test_update_failure_reports_the_recorded_stage_and_keeps_the_refusal(self):
        (self.root / ".standalone-operation.json").write_text(
            json.dumps({"lastProvenStage": "STAGING_TARGET", "outcome": "FAILED_PRE_MIGRATION", "other": "x"}))
        with patch.object(rehearsal, "manager", side_effect=rehearsal.StageFailed("refused")), \
                self.assertRaisesRegex(rehearsal.StageFailed, "^refused$"):
            rehearsal.update_to_candidate(self.root, self.root, self.root)
        detail = self.report.call_args.kwargs
        self.assertEqual(detail["lastProvenStage"], "STAGING_TARGET")
        self.assertNotIn("other", detail)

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
            with patch.object(rehearsal, "sh", return_value="9\n"):
                rehearsal.require_continuity(self.root, 9)
            with patch.object(rehearsal, "sh", return_value="1\n"), \
                    self.assertRaisesRegex(rehearsal.StageFailed, "covers 1 transitions"):
                rehearsal.require_continuity(self.root, 9)

    BASELINE = {"baseline": "11111111-1111-4111-8111-111111111111", "subject": "subject-1", "operations": "a" * 64,
                "operation": "22222222-2222-4222-8222-222222222222"}

    def baseline(self, exit_code, output):
        user = {"subject": "subject-1", "username": "u", "password": "p"}
        outcome = {"exitCode": exit_code, "tokensObtained": 3, "confirmationsSupplied": 2, "output": output}
        with patch.object(rehearsal.ceremony, "run_baseline", return_value=outcome), \
                patch.object(rehearsal.uuid, "uuid4", return_value=self.BASELINE["operation"]), \
                patch.object(rehearsal, "baseline_diagnostic", return_value={}), \
                patch.object(rehearsal, "active_release", return_value="r"), \
                patch.object(rehearsal.deploy.operations, "classify") as classify:
            classify.return_value.digest = "a" * 64
            return rehearsal.establish_baseline(self.root, self.root, user, "image")

    def test_baseline_needs_the_ceremony_and_cores_receipt_for_this_operation(self):
        line = "x\r\nEstablished prospective baseline {baseline}; operation {operation}; authorization z; plan p.\r\n"
        self.assertEqual(self.baseline(0, line.format(**self.BASELINE)), self.BASELINE)
        for output in ("", line.format(**{**self.BASELINE, "operation": self.BASELINE["baseline"]})):
            with self.subTest(output=output), self.assertRaisesRegex(rehearsal.StageFailed, "without Core's"):
                self.baseline(0, output)
        with self.assertRaisesRegex(rehearsal.StageFailed, "after 3 logins") as refused:
            self.baseline(1, "refused eyJhbGciOiJIUzI1NiJ9.payload.signature")
        self.assertNotIn("eyJ", str(refused.exception))
        self.assertEqual(self.report.call_args.args, ("prospective baseline diagnostic", "INFO"))

    def test_succession_must_name_the_established_baseline_and_both_managers(self):
        self.enterContext(patch.object(rehearsal, "SUCCESSOR", "ops-31"))
        successor = rehearsal.operations_pin(rehearsal.SUCCESSOR)["manifestSha256"]
        good = (f"Recorded baseline={self.BASELINE['baseline']} receipt=r predecessor={'a' * 64} "
                f"successor={successor} transition=t")
        for recorded, accepted in ((good, True), (good.replace("Recorded", "Reconciled"), False),
                                   (good.replace("a" * 64, "b" * 64), False), (good.replace(successor, "c" * 64), False),
                                   (good.replace("1111", "3333"), False), (None, False)):
            result = {"result": "INSTALLED"}
            if recorded:
                result["prospectiveBaselineSuccessor"] = {"coreReconciliation": recorded}
            with self.subTest(recorded=recorded), \
                    patch.object(rehearsal, "install_operations", return_value="note\n" + json.dumps(result)), \
                    patch.object(rehearsal, "succession_diagnostic", return_value={}):
                if accepted:
                    rehearsal.consume_baseline(self.root, self.root, self.BASELINE)
                else:
                    with self.assertRaisesRegex(rehearsal.StageFailed, "did not record"):
                        rehearsal.consume_baseline(self.root, self.root, self.BASELINE)

    def test_read_back_requires_cores_receipt_and_exactly_the_expected_rows(self):
        published = patch.object(rehearsal, "SUCCESSOR", "ops-31")
        published.start()
        self.addCleanup(published.stop)
        base, successor = self.BASELINE, rehearsal.operations_pin(rehearsal.SUCCESSOR)["manifestSha256"]
        receipt = ("Baseline state: ESTABLISHED\noperation={operation}\ninstallation=i\nbaseline={baseline}\n"
                   "subject={subject}\nestablished=now\n").format(**base)
        application = f"{rehearsal.CANDIDATE}|{rehearsal.CANDIDATE_RELEASE}"
        stored = f"{base['baseline']}|{base['operation']}|subject-1|{'a' * 64}|{application}|CONSUMED\n"
        succession = f"{base['baseline']}|{'a' * 64}|{successor}|{application}|true\n"

        def check(receipt=receipt, stored=stored, succession=succession):
            with patch.object(rehearsal, "manager", return_value=receipt), \
                    patch.object(rehearsal.cu, "sql", side_effect=[stored, succession]):
                rehearsal.read_back(self.root, base)
        check()
        for change, message in (({"receipt": receipt.replace("ESTABLISHED", "ISSUED")}, "receipt differs"),
                                ({"receipt": receipt.replace("subject-1", "other")}, "receipt differs"),
                                ({"stored": stored.replace("CONSUMED", "ISSUED")}, "stored baseline"),
                                ({"stored": stored * 2}, "stored baseline"),
                                ({"succession": ""}, "stored succession"),
                                ({"succession": succession.replace("true", "false")}, "stored succession")):
            with self.subTest(change=change), self.assertRaisesRegex(rehearsal.StageFailed, message):
                check(**change)
        published.stop()  # without a published successor, Core must hold no succession at all
        check(succession="")
        with self.assertRaisesRegex(rehearsal.StageFailed, "stored succession"):
            check()

    def test_cutover_and_handoff_run_the_selected_managers_own_files(self):
        selected = self.root / "operations" / "deploy.py"
        user = {"subject": "s", "username": "u", "password": "p"}
        with patch.object(rehearsal, "terminal") as terminal:
            rehearsal.fresh_cutover_run(self.root, self.root, self.root / "key", user)
        self.assertEqual(terminal.call_args.args[1][:2], ["fresh-cutover", "run"])
        (self.root / ".fresh-cutover.json").write_text(json.dumps({
            "binding": {"targetProject": "t", "backupSetId": "b"}, "outcome": "SUCCEEDED",
            "stages": [{"stage": "TARGET_VALIDATED", "evidence": {}}]}))
        with patch.object(rehearsal, "selected_manager", return_value=selected), \
                patch.object(rehearsal, "sh") as command, \
                self.assertRaisesRegex(rehearsal.StageFailed, "authorize-cutover left the cutover SUCCEEDED"):
            rehearsal.handoff(self.root, self.root, "op", self.root / "b", self.root)
        self.assertEqual(command.call_args.args[0][1:5],
                         ["-I", "-B", selected.with_name("historical_migration.py"), "authorize-cutover"])

    def test_baseline_diagnostic_names_recorded_steps_and_keeps_secrets_out(self):
        evidence = self.root / ".identity-convergence"
        evidence.mkdir()
        for name in ("20261222T000001Z-PERSONAL_OWNER_BASELINE_INTENT_op-1_ab.json",
                     "20261222T000000Z-PERSONAL_OWNER_BASELINE_PREPARATION_INTENT_op-1_cd.json",
                     "20261222T000002Z-PERSONAL_OWNER_BASELINE_INTENT_op-2_ef.json"):
            (evidence / name).write_text("{}")
        with patch.object(rehearsal, "runtime_diagnostic", return_value={}), \
                patch.object(rehearsal.cu, "sql", side_effect=rehearsal.StageFailed(
                    "eyJhbGciOiJIUzI1NiJ9.payload.signature")):
            detail = rehearsal.baseline_diagnostic(self.root, "op-1")
        self.assertEqual(detail["recordedSteps"], ["BASELINE_PREPARATION_INTENT", "BASELINE_INTENT"])
        self.assertEqual(detail["coreState"], "[REDACTED]")


if __name__ == "__main__":
    unittest.main()
