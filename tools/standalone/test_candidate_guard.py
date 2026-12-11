"""Candidate guard recognition: explicit, bound to operation, target and resources."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import maintenance_candidate as candidate
import local_candidate

SOURCE = "a" * 64
RELEASE = "b" * 64
INSTALLATION = "devlog-0123456789abcdef"
PREFLIGHT = "c" * 64
KEEP = object()


class CandidateGuardPolicyTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "rehearsal-x" / "root"
        self.root.mkdir(parents=True)
        self.descriptor = {"project": "devlog-rehearsal-0a1b2c3d", "sourceFingerprint": SOURCE}
        self.marker = {
            "kind": "LOCAL_CANDIDATE_TARGET", "nonProduction": True, "productionAuthorization": False,
            "targetRoot": str(self.root), "installationId": INSTALLATION,
            "releaseManifestSha256": RELEASE,
        }
        self.journal = {
            "targetInstallationId": INSTALLATION, "targetManifestSha256": RELEASE,
            "sourceFingerprint": SOURCE, "outcome": "IN_PROGRESS",
        }
        self.argv = self.make_argv()

    def make_argv(self, **overrides):
        values = {
            "source": SOURCE, "target": INSTALLATION, "release": RELEASE,
            "root": str(self.root), "project": "devlog-rehearsal-0a1b2c3d",
        }
        values.update(overrides)
        return ["/usr/bin/python3", "/work/local_candidate.py", "migrate-destination",
                "--descriptor", "/run/descriptor.json", "--target", values["root"],
                "--authorize",
                f"MIGRATE-HISTORICAL source={values['source']} target={values['target']} "
                f"release={values['release']} preflight={PREFLIGHT}",
                "--identity", "/run/identity.agekey"]

    def decide(self, argv=KEEP, journal=KEEP, marker=KEEP, descriptor=KEEP):
        return candidate.candidate_manager_argv_ok(
            self.argv if argv is KEEP else argv, self.root,
            self.journal if journal is KEEP else journal,
            self.marker if marker is KEEP else marker,
            self.descriptor if descriptor is KEEP else descriptor,
        )

    def test_legitimate_candidate_manager_is_recognized(self):
        self.assertTrue(self.decide())

    def test_candidate_against_a_production_target_is_rejected(self):
        self.assertFalse(self.decide(marker=None))
        self.assertFalse(self.decide(marker={**self.marker, "nonProduction": False}))
        self.assertFalse(self.decide(marker={**self.marker, "productionAuthorization": True}))

    def test_mismatched_operation_and_resource_identities_are_rejected(self):
        self.assertFalse(self.decide(argv=self.make_argv(source="d" * 64)))
        self.assertFalse(self.decide(argv=self.make_argv(target="devlog-ffffffffffffffff")))
        self.assertFalse(self.decide(argv=self.make_argv(release="e" * 64)))
        self.assertFalse(self.decide(argv=self.make_argv(root="/elsewhere/root")))
        self.assertFalse(self.decide(journal={**self.journal, "outcome": "INTERRUPTED"}))
        self.assertFalse(self.decide(journal={**self.journal, "targetInstallationId": "devlog-ffffffffffffffff"}))
        self.assertFalse(self.decide(descriptor={**self.descriptor, "sourceFingerprint": "f" * 64}))

    def test_non_rehearsal_sources_are_rejected(self):
        self.assertFalse(self.decide(descriptor={**self.descriptor, "project": "devlog-ai"}))
        self.assertFalse(self.decide(descriptor={**self.descriptor, "project": "devlog-prod"}))

    def test_unrelated_processes_are_denied(self):
        self.assertFalse(self.decide(argv=["/usr/bin/python3", "-c", "print(1)"]))
        self.assertFalse(self.decide(argv=["/usr/bin/python3", "/x/historical_migration.py",
                                           "migrate-destination"]))
        self.assertFalse(self.decide(argv=["/usr/bin/python3", "/x/local_candidate.py", "preflight"]))
        self.assertFalse(self.decide(argv=["/usr/bin/python3", "/x/evil.py", "migrate-destination"]))
        self.assertFalse(self.decide(argv=[]))

    def release_argv(self, operation="0" * 32, confirm=None, root=None):
        return ["/usr/bin/python3", "/work/local_candidate.py", "release-target",
                "--target", root or str(self.root), "--operation-id", operation,
                "--confirm", confirm or f"RELEASE-HISTORICAL-TARGET operation={operation}"]

    def test_candidate_release_is_bound_to_the_journal_operation_and_its_statement(self):
        journal = {**self.journal, "operationId": "0" * 32}
        self.assertTrue(self.decide(argv=self.release_argv(), journal=journal))
        self.assertFalse(self.decide(argv=self.release_argv(operation="1" * 32), journal=journal))
        self.assertFalse(self.decide(argv=self.release_argv(confirm="RELEASE"), journal=journal))
        self.assertFalse(self.decide(argv=self.release_argv(root="/elsewhere/root"), journal=journal))
        self.assertFalse(self.decide(argv=self.release_argv(),
                                     journal={**journal, "outcome": "UNKNOWN"}))
        self.assertFalse(self.decide(argv=self.release_argv(), journal=journal,
                                     descriptor={**self.descriptor, "project": "devlog-ai"}))
        self.assertFalse(self.decide(argv=self.release_argv(), journal=journal, marker=None))

    def test_candidate_guard_routes_every_official_call_and_nothing_else(self):
        official = (Path(candidate.ROOT) / "maintenance.py").read_text()
        compose = local_candidate.candidate_compose_text(
            "\n".join(['python3 -I "$root/maintenance.py" compose-guard "$root"'] * 4))
        self.assertNotIn('"$root/maintenance.py"', compose)
        self.assertEqual(compose.count('"$root/maintenance_candidate.py"'), 4)
        self.assertIn("def is_historical_manager", official)


class OfficialGuardUnchangedTest(unittest.TestCase):
    def test_official_module_keeps_its_own_manager_recognition(self):
        path = Path(candidate.ROOT) / "maintenance.py"
        spec = importlib.util.spec_from_file_location("devlog_fresh_official", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertIs(
            module.is_historical_manager.__module__ == "devlog_fresh_official", True)
        # The candidate patch lives only in the candidate guard's own module object.
        self.assertIsNot(module.is_historical_manager, candidate._candidate_is_historical_manager)


if __name__ == "__main__":
    unittest.main()
