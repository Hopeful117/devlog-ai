import tempfile
import unittest
from pathlib import Path
from unittest import mock

import historical_migration as m


class RehearsalIssuerRelayGateTest(unittest.TestCase):
    """The relay exists only for the verified local issuer origin, never for other hosts."""

    def test_refuses_issuers_other_than_the_verified_local_origin(self) -> None:
        for issuer in (
            "https://devlog.localhost:18184/realms/devlog",
            "http://example.com:18184/realms/devlog",
            "http://devlog.localhost/realms/devlog",
        ):
            with self.subTest(issuer=issuer), mock.patch.object(m.subprocess, "run") as run:
                with self.assertRaises(m.MigrationBlocked):
                    m._start_rehearsal_issuer_relay(
                        Path(tempfile.gettempdir()), "devlog-test", "image@sha256:" + "a" * 64, issuer,
                    )
                run.assert_not_called()

    def test_relay_scripts_are_valid_python(self) -> None:
        compile(m.REHEARSAL_RELAY_SCRIPT, "<relay>", "exec")
        compile(m.REHEARSAL_RELAY_CHECK, "<check>", "exec")


if __name__ == "__main__":
    unittest.main()
