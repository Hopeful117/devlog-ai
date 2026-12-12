"""Candidate rehearsal observations and the expected-fingerprint isolation contract.

No Docker, Compose or database is started: every external call is replaced.
"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import candidate_upgrade
import release


class ExpectedCandidateFingerprintTests(unittest.TestCase):
    def test_passes_six_isolation_arguments_and_raw_manifest_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory) / "work"
            target_dir = Path(directory) / "candidate"
            work.mkdir()
            target_dir.mkdir()
            raw = b'{"schemaVersion": 3, "releaseVersion": "v0.4.0-rc.23"}'
            (target_dir / release.MANIFEST).write_bytes(raw)
            candidate = {"schemaVersion": 3}
            identity_file = Path(directory) / "identity"
            predecessor_dir = Path(directory) / "predecessors"

            class Stop(Exception):
                pass

            with patch.object(candidate_upgrade, "isolated_fixture", side_effect=Stop) as fixture:
                with self.assertRaises(Stop):
                    candidate_upgrade.expected_candidate_fingerprint(
                        work, target_dir, candidate, identity_file, predecessor_dir,
                    )

            fixture.assert_called_once()
            args = fixture.call_args.args
            self.assertEqual(len(args), 6)
            self.assertEqual(args, (work, target_dir, candidate, raw, predecessor_dir, identity_file))
            self.assertIsInstance(args[3], bytes)


class CandidateObservationTests(unittest.TestCase):
    def observe(self, *, migration: str = "true", probe: str = "AVAILABLE", result: dict | None = None):
        outcome = {"result": "SUCCEEDED", "restartPolicy": "RESTORED"} if result is None else result

        def fake_sql(root, database, statement):
            self.assertIn("flyway_schema_history", statement)
            self.assertIn("version='108'", statement)
            return migration

        def fake_action(root, *args, timeout=360):
            self.assertEqual(args[:3], ("exec", "-T", "core"))
            self.assertEqual(args[3:], candidate_upgrade.OWNERSHIP_COMMAND_PROBE)
            return probe

        with patch.object(candidate_upgrade, "sql", side_effect=fake_sql), \
                patch.object(candidate_upgrade, "action", side_effect=fake_action):
            return candidate_upgrade.candidate_observations(Path("/nonexistent"), outcome)

    def test_all_observations_recorded_when_expected(self) -> None:
        observed = self.observe()
        self.assertEqual(observed, {
            "v108Migration": "SUCCEEDED", "ownershipAssignmentCommand": "AVAILABLE",
            "terminalOperationJournal": "SUCCEEDED", "restartPolicy": "RESTORED",
        })

    def test_missing_v108_success_fails(self) -> None:
        with self.assertRaises(Exception):
            self.observe(migration="false")

    def test_unavailable_ownership_command_fails(self) -> None:
        with self.assertRaises(Exception):
            self.observe(probe="")

    def test_non_succeeded_terminal_journal_fails(self) -> None:
        with self.assertRaises(Exception):
            self.observe(result={"result": "FAILED_PRE_MIGRATION", "restartPolicy": "RESTORED"})

    def test_unrestored_restart_policy_fails(self) -> None:
        with self.assertRaises(Exception):
            self.observe(result={"result": "SUCCEEDED", "restartPolicy": "NOT_RESTORED"})


if __name__ == "__main__":
    unittest.main()
