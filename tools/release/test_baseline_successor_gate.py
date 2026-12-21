"""Fake-backed contract tests for the AC34 gate binding. Not operational rehearsal evidence."""

import json
import tempfile
import unittest
from pathlib import Path

import baseline_successor_gate as gate

INSTALLATION = "devlog-0123456789abcdef"
PREDECESSOR = "1" * 64
SUCCESSOR = "2" * 64
CANDIDATE = "3" * 64
RELEASE = "4" * 64
TRANSITION = "5" * 64
BASELINE = "11111111-1111-4111-8111-111111111111"
RECEIPT = "22222222-2222-4222-8222-222222222222"
OPERATION = "33333333-3333-4333-8333-333333333333"
AUTHORIZATION = "44444444-4444-4444-8444-444444444444"
RUN = {"runId": "9000000001", "sourceSha": "a" * 40}
EXPECTED = {
    "installationId": INSTALLATION,
    "predecessorOperationsManifestSha256": PREDECESSOR,
    "successorOperationsManifestSha256": SUCCESSOR,
    "candidateManifestSha256": CANDIDATE,
    **RUN,
}
ESTABLISH_OUTPUT = (
    f"Established prospective baseline {BASELINE}; operation {OPERATION}; "
    f"authorization {AUTHORIZATION}; plan {'6' * 64}.\n"
)


def establishment_outcome(**overrides):
    outcome = {
        "exitCode": 0, "backupCreated": True, "tokensObtained": 3, "confirmationsSupplied": 2,
        "output": ESTABLISH_OUTPUT, "installationId": INSTALLATION,
        "predecessorOperationsManifestSha256": PREDECESSOR,
        "candidateManifestSha256": CANDIDATE, "releaseManifestSha256": RELEASE,
    }
    outcome.update(overrides)
    return outcome


def receipt_line(**overrides):
    fields = {"baseline": BASELINE, "receipt": RECEIPT, "predecessor": PREDECESSOR,
              "successor": SUCCESSOR, "transition": TRANSITION}
    fields.update(overrides)
    return (f"Recorded baseline={fields['baseline']} receipt={fields['receipt']} "
            f"predecessor={fields['predecessor']} successor={fields['successor']} "
            f"transition={fields['transition']}")


def successor_outcome(line=None, **overrides):
    if line is None:
        line = receipt_line()
    outcome = {
        "installResult": {
            "result": "INSTALLED", "installationId": INSTALLATION,
            "prospectiveBaselineSuccessor": {"coreReconciliation": line,
                                             "transitionEvidenceSha256": TRANSITION},
        },
        "candidateManifestSha256": CANDIDATE, "releaseManifestSha256": RELEASE,
    }
    outcome.update(overrides)
    return outcome


MISSING = object()


class Recorder:
    def __init__(self, value):
        self.value = value
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return self.value


class GateBindingTest(unittest.TestCase):
    def run_gate(self, establishment=MISSING, successor=MISSING, expected=EXPECTED, migrations=("110", "111")):
        establish = Recorder(establishment_outcome() if establishment is MISSING else establishment)
        install = Recorder(successor_outcome() if successor is MISSING else successor)
        with tempfile.TemporaryDirectory() as output:
            try:
                report = gate.run_gate(output, expected=expected, migrations=set(migrations),
                                       establish=establish, install_successor=install)
            except gate.GateRefusal:
                self.assertFalse((Path(output) / gate.REPORT_NAME).exists())
                raise
            written = json.loads((Path(output) / gate.REPORT_NAME).read_text())
        return report, written, establish, install

    def test_passes_when_every_identity_is_bound_to_this_run(self):
        report, written, _, _ = self.run_gate()
        self.assertEqual(report, written)
        self.assertEqual(report["establishment"]["baselineId"], BASELINE)
        self.assertEqual(report["successor"]["baselineId"], BASELINE)
        self.assertEqual(report["successor"]["transitionEvidenceSha256"], TRANSITION)
        self.assertEqual(report["runId"], RUN["runId"])

    def test_refuses_successor_consuming_a_different_baseline(self):
        with self.assertRaisesRegex(gate.GateRefusal, "different baseline"):
            self.run_gate(successor=successor_outcome(receipt_line(baseline="77777777-7777-4777-8777-777777777777")))

    def test_refuses_wrong_predecessor_or_successor_in_receipt(self):
        with self.assertRaisesRegex(gate.GateRefusal, "different predecessor"):
            self.run_gate(successor=successor_outcome(receipt_line(predecessor="8" * 64)))
        with self.assertRaisesRegex(gate.GateRefusal, "different successor"):
            self.run_gate(successor=successor_outcome(receipt_line(successor="8" * 64)))

    def test_refuses_transition_digest_not_matching_the_receipt(self):
        outcome = successor_outcome()
        outcome["installResult"]["prospectiveBaselineSuccessor"]["transitionEvidenceSha256"] = "8" * 64
        with self.assertRaisesRegex(gate.GateRefusal, "transition digest"):
            self.run_gate(successor=outcome)

    def test_refuses_different_installation_on_either_side(self):
        with self.assertRaisesRegex(gate.GateRefusal, "different installation"):
            self.run_gate(establishment=establishment_outcome(installationId="devlog-fedcba9876543210"))
        outcome = successor_outcome()
        outcome["installResult"]["installationId"] = "devlog-fedcba9876543210"
        with self.assertRaisesRegex(gate.GateRefusal, "different installation"):
            self.run_gate(successor=outcome)

    def test_refuses_establishment_on_unexpected_predecessor(self):
        with self.assertRaisesRegex(gate.GateRefusal, "expected authenticated predecessor"):
            self.run_gate(establishment=establishment_outcome(predecessorOperationsManifestSha256="8" * 64))

    def test_refuses_candidate_mismatch_on_either_side(self):
        with self.assertRaisesRegex(gate.GateRefusal, "different application candidate"):
            self.run_gate(establishment=establishment_outcome(candidateManifestSha256="8" * 64))
        with self.assertRaisesRegex(gate.GateRefusal, "different application candidate"):
            self.run_gate(successor=successor_outcome(candidateManifestSha256="8" * 64))

    def test_refuses_release_change_between_establishment_and_successor(self):
        with self.assertRaisesRegex(gate.GateRefusal, "different release"):
            self.run_gate(successor=successor_outcome(releaseManifestSha256="8" * 64))

    def test_refuses_deferred_or_absent_continuity(self):
        deferred = successor_outcome()
        deferred["installResult"]["prospectiveBaselineSuccessor"] = {"deferred": "unresolved"}
        absent = successor_outcome()
        del absent["installResult"]["prospectiveBaselineSuccessor"]
        for outcome in (deferred, absent, None, {"installResult": {"result": "FAILED"}}):
            with self.subTest(outcome=outcome), self.assertRaises(gate.GateRefusal):
                self.run_gate(successor=outcome)

    def test_refuses_no_baseline_and_formatted_but_unbound_lines(self):
        for line in ("NO_BASELINE", "Recorded baseline=x receipt=y predecessor=z successor=w transition=q",
                     receipt_line() + " extra"):
            with self.subTest(line=line), self.assertRaises(gate.GateRefusal):
                self.run_gate(successor=successor_outcome(line))

    def test_refuses_ambiguous_establishment_output(self):
        with self.assertRaisesRegex(gate.GateRefusal, "exactly one baseline"):
            self.run_gate(establishment=establishment_outcome(output=ESTABLISH_OUTPUT * 2))

    def test_refuses_establishment_without_human_evidence_or_backup(self):
        for outcome in (establishment_outcome(tokensObtained=0),
                        establishment_outcome(confirmationsSupplied=0),
                        establishment_outcome(backupCreated=False),
                        establishment_outcome(exitCode=1)):
            with self.subTest(outcome=outcome), self.assertRaises(gate.GateRefusal):
                self.run_gate(establishment=outcome)

    def test_refuses_missing_expected_identities_before_any_step(self):
        establish, install = Recorder(establishment_outcome()), Recorder(successor_outcome())
        incomplete = {key: value for key, value in EXPECTED.items() if key != "successorOperationsManifestSha256"}
        with tempfile.TemporaryDirectory() as output:
            with self.assertRaises(gate.GateRefusal):
                gate.run_gate(output, expected=incomplete, migrations={"110", "111"},
                              establish=establish, install_successor=install)
        self.assertEqual((establish.calls, install.calls), (0, 0))

    def test_refuses_candidate_without_v111_before_any_step(self):
        with self.assertRaisesRegex(gate.GateRefusal, "V111"):
            self.run_gate(migrations=("110",))

    def test_successor_must_differ_from_predecessor(self):
        with self.assertRaises(gate.GateRefusal):
            self.run_gate(expected={**EXPECTED, "successorOperationsManifestSha256": PREDECESSOR})


class PublicationVerificationTest(unittest.TestCase):
    def write_report(self, directory, **overrides):
        report = {"schemaVersion": 2, "result": "PASS", "runId": RUN["runId"],
                  "sourceSha": RUN["sourceSha"], "candidateManifestSha256": CANDIDATE}
        report.update(overrides)
        path = Path(directory) / gate.REPORT_NAME
        path.write_text(json.dumps(report))
        return path

    def test_accepts_only_a_report_of_this_run_source_and_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.write_report(directory)
            gate.verify_report(path, run_id=RUN["runId"], source_sha=RUN["sourceSha"], candidate_sha=CANDIDATE)
            for kwargs in ({"run_id": "1"}, {"source_sha": "b" * 40}, {"candidate_sha": "8" * 64}):
                with self.subTest(kwargs=kwargs), self.assertRaises(gate.GateRefusal):
                    base = {"run_id": RUN["runId"], "source_sha": RUN["sourceSha"], "candidate_sha": CANDIDATE}
                    gate.verify_report(path, **{**base, **kwargs})

    def test_refuses_missing_or_unreadable_report(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(gate.GateRefusal):
                gate.verify_report(Path(directory) / "absent.json", run_id="1", source_sha="a", candidate_sha="b")


if __name__ == "__main__":
    unittest.main()
