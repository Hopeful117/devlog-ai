import tempfile
import unittest
from pathlib import Path

import historical_migration as m


class KeycloakConvergenceTest(unittest.TestCase):
    """The verification export is repeated until a streak of matching exports."""

    def _run(self, outcomes, bound=None):
        """Each export writes the next outcome; the inventory is that outcome's text."""
        sequence = iter(outcomes)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "export"
            directory.mkdir()

            def run_export():
                (directory / "state.txt").write_text(next(sequence))

            result = m.converge_keycloak_verification_exports(
                run_export, directory, "S",
                inventory=lambda path: (path / "state.txt").read_text(),
                interval=0,
            )
            remaining = list(directory.iterdir())
            kept = (directory / "state.txt").read_text() if remaining else None
            return result, kept

    def test_divergent_first_export_then_streak_converges(self) -> None:
        result, kept = self._run(["X", "S", "S", "S", "S"])
        self.assertEqual(result, {"converged": True, "attempts": 5,
                                  "matches": [False, True, True, True, True]})
        self.assertEqual(kept, "S")

    def test_divergence_resets_the_streak(self) -> None:
        result, _ = self._run(["S", "S", "S", "X", "S", "S", "S", "S"])
        self.assertEqual(result, {"converged": True, "attempts": 8,
                                  "matches": [True, True, True, False, True, True, True, True]})

    def test_three_matches_are_not_enough(self) -> None:
        result, _ = self._run(["S", "S", "S"] + ["X"] * 12)
        self.assertFalse(result["converged"])
        self.assertEqual(result["attempts"], m.KEYCLOAK_CONVERGENCE_MAX_EXPORTS)
        self.assertEqual(result["matches"][:3], [True, True, True])
        self.assertFalse(any(result["matches"][3:]))

    def test_never_matching_export_is_bounded(self) -> None:
        result, kept = self._run(["X"] * m.KEYCLOAK_CONVERGENCE_MAX_EXPORTS)
        self.assertEqual(result, {"converged": False,
                                  "attempts": m.KEYCLOAK_CONVERGENCE_MAX_EXPORTS,
                                  "matches": [False] * m.KEYCLOAK_CONVERGENCE_MAX_EXPORTS})
        self.assertEqual(kept, "X")


if __name__ == "__main__":
    unittest.main()
