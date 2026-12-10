import json
import tempfile
import unittest
from pathlib import Path

import historical_migration as m

SECRET_VALUE = "super-secret-value-0123456789abcdef"
IDENTIFIER = "0f3c9a7e-1b2d-4c5e-8f90-abcdef123456"


class KeycloakStructureDiagnosticTest(unittest.TestCase):
    def _write(self, directory: Path, name: str, payload: object) -> None:
        (directory / name).write_text(json.dumps(payload), encoding="utf-8")

    def test_reports_kinds_and_shaped_paths_without_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp) / "source", Path(tmp) / "target"
            source.mkdir()
            target.mkdir()
            self._write(source, "devlog-realm.json", {
                "realm": "devlog", "secret": SECRET_VALUE, "id": IDENTIFIER,
                "users": [{"username": "alice", "enabled": True}],
                "clients": [{"clientId": "web"}],
            })
            self._write(target, "devlog-realm.json", {
                "realm": "devlog", "secret": "other-" + SECRET_VALUE, "id": "x",
                "users": [{"username": "alice", "enabled": "yes"}, {"username": "bob"}],
                "extra": 1,
            })
            self._write(source, "master-users-0.json", {"users": []})

            shape = m.keycloak_structure_shape(source, target)

            self.assertEqual(shape["files"]["devlog-realm.json"], "DIFFERS")
            self.assertEqual(shape["files"]["master-users-0.json"], "ONLY_SOURCE")
            kinds = shape["differenceKindCounts"]
            self.assertIn("VALUE", kinds)
            self.assertIn("TYPE", kinds)
            self.assertIn("LENGTH", kinds)
            self.assertIn("ONLY_SOURCE", kinds)
            self.assertIn("ONLY_TARGET", kinds)
            rendered = json.dumps(shape)
            self.assertNotIn(SECRET_VALUE, rendered)
            self.assertNotIn("alice", rendered)
            self.assertNotIn(IDENTIFIER, rendered)

    def test_matching_exports_report_no_differences(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp) / "source", Path(tmp) / "target"
            source.mkdir()
            target.mkdir()
            payload = {"realm": "devlog", "clients": [{"clientId": "web"}]}
            self._write(source, "devlog-realm.json", payload)
            self._write(target, "devlog-realm.json", payload)

            shape = m.keycloak_structure_shape(source, target)

            self.assertEqual(shape["files"], {"devlog-realm.json": "MATCHED"})
            self.assertEqual(shape["differenceKindCounts"], {})
            self.assertEqual(shape["shapes"], [])


if __name__ == "__main__":
    unittest.main()
