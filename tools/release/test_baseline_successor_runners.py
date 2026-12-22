"""Contract tests for the AC34 runner orchestration, with every dependency injected.

These exercise ordering, binding and redaction only. They are not operational rehearsal evidence.
"""

import contextlib
import json
import tempfile
import sys as _sys
import unittest
from pathlib import Path
from pathlib import Path

import baseline_successor_gate as gate
import baseline_successor_runners as runners
from test_baseline_successor_gate import (
    AUTHORIZATION, BASELINE, CANDIDATE, ESTABLISH_OUTPUT, INSTALLATION, PREDECESSOR, RELEASE, RUN, SUCCESSOR,
    TRANSITION, RECEIPT, receipt_line,
)

SOURCE = "b" * 40
MIGRATIONS = {"110", "111"}


class Fakes:
    """Injected fixture, ceremony and Operations stand-ins that record their calls."""

    def __init__(self, *, establish_output=ESTABLISH_OUTPUT, receipt=None, deferred=False,
                 exit_code=0, selected_digest=PREDECESSOR):
        self.calls = []
        self.establish_output = establish_output
        self.receipt = receipt if receipt is not None else receipt_line()
        self.deferred = deferred
        self.exit_code = exit_code
        self.selected_digest = selected_digest

    @contextlib.contextmanager
    def open_fixture(self, expected_predecessor):
        self.calls.append(("open", expected_predecessor))
        if self.selected_digest != expected_predecessor:
            raise gate.GateRefusal("isolated fixture does not select the expected predecessor")
        yield {"installationId": INSTALLATION, "root": "root"}
        self.calls.append(("cleanup",))

    def build_successor(self):
        self.calls.append(("build",))
        return "archive", SUCCESSOR

    def establish_step(self, fixture):
        self.calls.append(("establish",))
        return runners.establish(
            run_baseline=self.run_baseline, root=fixture["root"], installation=fixture["installationId"],
            predecessor=PREDECESSOR, observed={"candidateManifestSha256": CANDIDATE,
                                               "releaseManifestSha256": RELEASE},
            operation_id=AUTHORIZATION, subject="55555555-5555-4555-8555-555555555555", image="img",
            identity="identity", human=runners.ephemeral_credentials())

    def run_baseline(self, root, operation, subject, *, image, username, password, identity):
        self.calls.append(("ceremony",))
        return {"exitCode": self.exit_code, "output": self.establish_output, "backupCreated": True,
                "tokensObtained": 3, "confirmationsSupplied": 2}

    def consume_step(self, fixture, archive):
        self.calls.append(("consume", archive))
        result = {"result": "INSTALLED", "installationId": INSTALLATION}
        if self.deferred:
            result["prospectiveBaselineSuccessor"] = {"deferred": "unresolved"}
        else:
            result["prospectiveBaselineSuccessor"] = {
                "coreReconciliation": self.receipt, "transitionEvidenceSha256": TRANSITION}
        return runners.consume(
            install_operations=lambda root, path: result, observe=lambda root: {
                "candidateManifestSha256": CANDIDATE, "releaseManifestSha256": RELEASE},
            root=fixture["root"], successor_archive=archive)


def run(fakes, directory, migrations=MIGRATIONS):
    return runners.rehearse(
        directory, run_id=RUN["runId"], source_sha=SOURCE, candidate_sha=CANDIDATE,
        migrations=migrations, predecessor_sha=PREDECESSOR,
        build_successor=fakes.build_successor, open_fixture=fakes.open_fixture,
        establish_step=fakes.establish_step, consume_step=fakes.consume_step)


class RehearsalOrderingTest(unittest.TestCase):
    def test_builds_establishes_then_consumes_and_writes_a_bound_report(self):
        fakes = Fakes()
        with tempfile.TemporaryDirectory() as directory:
            report = run(fakes, directory)
            self.assertTrue((Path(directory) / gate.REPORT_NAME).exists())
        self.assertEqual(report["successor"]["baselineId"], BASELINE)
        order = [call[0] for call in fakes.calls]
        self.assertEqual(order, ["build", "open", "establish", "ceremony", "consume", "cleanup"])

    def test_refused_establishment_never_reaches_successor_installation(self):
        fakes = Fakes(exit_code=1)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(gate.GateRefusal):
                run(fakes, directory)
            self.assertFalse((Path(directory) / gate.REPORT_NAME).exists())
        self.assertNotIn("consume", [call[0] for call in fakes.calls])

    def test_wrong_predecessor_on_fixture_refuses_before_any_ceremony(self):
        fakes = Fakes(selected_digest="8" * 64)
        with tempfile.TemporaryDirectory() as directory, self.assertRaisesRegex(gate.GateRefusal, "predecessor"):
            run(fakes, directory)
        self.assertNotIn("ceremony", [call[0] for call in fakes.calls])

    def test_missing_v111_refuses_before_building_anything(self):
        fakes = Fakes()
        with tempfile.TemporaryDirectory() as directory, self.assertRaisesRegex(gate.GateRefusal, "V111"):
            run(fakes, directory, migrations={"110"})
        self.assertEqual(fakes.calls, [])

    def test_deferred_successor_is_refused_without_a_report(self):
        fakes = Fakes(deferred=True)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(gate.GateRefusal, "deferred"):
                run(fakes, directory)
            self.assertFalse((Path(directory) / gate.REPORT_NAME).exists())

    def test_substituted_receipt_for_another_baseline_is_refused(self):
        fakes = Fakes(receipt=receipt_line(baseline="77777777-7777-4777-8777-777777777777"))
        with tempfile.TemporaryDirectory() as directory, self.assertRaisesRegex(gate.GateRefusal, "different baseline"):
            run(fakes, directory)


class DistinctSuccessorTest(unittest.TestCase):
    def test_a_successor_identical_to_the_establishing_manager_is_refused_before_the_fixture(self):
        fakes = Fakes()
        fakes.build_successor = lambda: ("archive", PREDECESSOR)  # the manager would be its own successor
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(gate.GateRefusal):
                run(fakes, directory)
        self.assertFalse(any(call[0] in {"open", "establish", "consume"} for call in fakes.calls))


class ActivationContractTest(unittest.TestCase):
    CANDIDATE = "eb71785d6c1a2d1c3eedc205d88f657c58185a88d84c0f1d1a4b89b084a7df9a"

    def test_activation_calls_the_production_development_update_with_explicit_confirmation(self):
        calls = []

        def run_manager(argv, stdin):
            calls.append((argv, stdin))
            return {"exitCode": 0}

        runners.activate_development(run_manager, "/root", self.CANDIDATE, "/backup", "/identity")
        self.assertEqual(calls, [(["development-update", "/root", "sha256:" + self.CANDIDATE, "/backup", "/identity"], "yes\n")])

    def test_activation_refuses_a_non_digest_candidate_before_running_anything(self):
        with self.assertRaises(gate.GateRefusal):
            runners.activate_development(lambda *a, **k: self.fail("must not run"), "/r", "latest", "/b", "/i")

    def test_a_failed_activation_is_refused(self):
        with self.assertRaises(gate.GateRefusal):
            runners.activate_development(lambda *a, **k: {"exitCode": 1}, "/r", self.CANDIDATE, "/b", "/i")


class PublishedCandidateWiringTest(unittest.TestCase):
    CANDIDATE = "eb71785d6c1a2d1c3eedc205d88f657c58185a88d84c0f1d1a4b89b084a7df9a"
    ESTABLISHER = runners.ESTABLISHING_OPERATIONS_SHA

    def test_successor_builder_names_only_the_establisher_and_targets_development(self):
        import sys as _sys
        import types
        from unittest import mock

        captured = {}
        fake = types.SimpleNamespace(build=lambda args: captured.update(vars(args)) or {
            "archive": "/w/successor.tar.gz", "operationsManifestSha256": "f" * 64})
        with mock.patch.dict(_sys.modules, {"build_operations_bundle": fake}):
            archive, sha = runners.build_successor_bundle(
                Path("/w"), self.ESTABLISHER, self.CANDIDATE, "3" * 64, "a" * 40, "b" * 40)
        self.assertEqual(captured["bootstrap_operations_predecessor"], self.ESTABLISHER)
        self.assertEqual(captured["development_target"], [f"{self.CANDIDATE}:{'3' * 64}"])
        self.assertEqual(captured["application_target"], [])
        self.assertEqual(captured["operations_predecessor"], [])
        self.assertEqual(captured["legacy_release"], [])
        self.assertEqual((str(archive), sha), ("/w/successor.tar.gz", "f" * 64))

    def test_successor_builder_refuses_a_non_digest_establisher(self):
        with self.assertRaises(gate.GateRefusal):
            runners.build_successor_bundle(Path("/w"), "latest", self.CANDIDATE, "3" * 64, "a" * 40, "b" * 40)

    def test_published_candidate_release_must_match_the_declared_digest(self):
        import tempfile as _tempfile
        from unittest import mock
        import types

        with _tempfile.TemporaryDirectory() as directory:
            Path(directory, "releaseManifest.artifact").write_bytes(b"not the declared bytes")
            manifest = {"artifacts": {"releaseManifest": {"digest": "sha256:" + "0" * 64}},
                        "source": {"revision": "a" * 40}}
            fake = types.SimpleNamespace(verify_candidate=lambda path, **kw: (manifest, "sha256:" + self.CANDIDATE))
            with mock.patch.dict(_sys.modules, {"development_candidate": fake}):
                with self.assertRaises(gate.GateRefusal):
                    runners.load_published_candidate(directory)

    def test_published_candidate_yields_its_exact_identities_when_digests_agree(self):
        import hashlib
        import tempfile as _tempfile
        from unittest import mock
        import types

        body = b'{"manifestSchemaVersion": 3}\n'
        with _tempfile.TemporaryDirectory() as directory:
            Path(directory, "releaseManifest.artifact").write_bytes(body)
            manifest = {"artifacts": {"releaseManifest": {"digest": "sha256:" + hashlib.sha256(body).hexdigest()}},
                        "source": {"revision": "a" * 40}}
            fake = types.SimpleNamespace(verify_candidate=lambda path, **kw: (manifest, "sha256:" + self.CANDIDATE))
            with mock.patch.dict(_sys.modules, {"development_candidate": fake}):
                identities = runners.load_published_candidate(directory)
        self.assertEqual(identities["candidateSha"], self.CANDIDATE)
        self.assertEqual(identities["releaseSha"], hashlib.sha256(body).hexdigest())
        self.assertEqual(identities["sourceSha"], "a" * 40)


class StandaloneAssetViewTest(unittest.TestCase):
    def _published(self, directory, payload, declared_sha):
        import hashlib
        import json as _json

        Path(directory, "standalone.artifact").write_bytes(payload)
        Path(directory, "deploymentManager.artifact").write_bytes(b"dm")
        Path(directory, "compatibilityReport.artifact").write_bytes(b"cr")
        release = {"artifacts": {
            "standalone": {"asset": "devlog-install-test.tar.gz", "sha256": declared_sha},
            "deploymentManager": {"asset": "dm-test", "sha256": hashlib.sha256(b"dm").hexdigest()},
            "compatibilityReport": {"asset": "cr-test", "sha256": hashlib.sha256(b"cr").hexdigest()}}}
        Path(directory, "releaseManifest.artifact").write_text(_json.dumps(release))
        return Path(directory)

    def test_the_verified_bytes_are_exposed_under_the_declared_name_and_the_store_is_untouched(self):
        import hashlib
        import tempfile as _tempfile

        payload = b"standalone bytes"
        with _tempfile.TemporaryDirectory() as store, _tempfile.TemporaryDirectory() as view:
            published = self._published(store, payload, hashlib.sha256(payload).hexdigest())
            before = sorted(p.name for p in published.iterdir())
            result = runners.materialize_standalone_asset(published, Path(view) / "v")
            self.assertEqual((result / "devlog-install-test.tar.gz").read_bytes(), payload)
            self.assertEqual((result / "dm-test").read_bytes(), b"dm")
            self.assertEqual((result / "cr-test").read_bytes(), b"cr")
            self.assertTrue((result / "release-manifest.json").exists())
            self.assertEqual(sorted(p.name for p in published.iterdir()), before)

    def test_a_standalone_artifact_that_differs_from_the_release_digest_is_refused(self):
        import tempfile as _tempfile

        with _tempfile.TemporaryDirectory() as store, _tempfile.TemporaryDirectory() as view:
            published = self._published(store, b"tampered", "0" * 64)
            with self.assertRaises(gate.GateRefusal):
                runners.materialize_standalone_asset(published, Path(view) / "v")


class FailureDiagnosticTest(unittest.TestCase):
    def test_the_failure_record_names_the_underlying_cause_and_stays_redacted(self):
        import tempfile as _tempfile

        try:
            try:
                raise RuntimeError("compose up exited with status 1; diagnostic: image pull denied")
            except RuntimeError as cause:
                raise ValueError("Disposable prospective baseline did not start (unknown).") from cause
        except ValueError as error:
            with _tempfile.TemporaryDirectory() as directory:
                record = json.loads(Path(runners.write_failure(directory, error)).read_text())
        self.assertIn("image pull denied", record["reason"])
        self.assertIn("did not start", record["reason"])


class CredentialHygieneTest(unittest.TestCase):
    def test_ephemeral_credentials_are_unique_and_scoped_to_the_rehearsal(self):
        first, second = runners.ephemeral_credentials(), runners.ephemeral_credentials()
        self.assertNotEqual(first["password"], second["password"])
        self.assertTrue(first["username"].startswith("rehearsal-"))

    def test_redaction_removes_ephemeral_values_and_token_shapes(self):
        credentials = runners.ephemeral_credentials()
        text = (f"login {credentials['password']} admin {credentials['adminPassword']} "
                "token eyJhbGciOi.abcdefghij.klmnopqrstu")
        redacted = runners.redact(text)
        self.assertNotIn(credentials["password"], redacted)
        self.assertNotIn(credentials["adminPassword"], redacted)
        self.assertNotIn("eyJhbGciOi", redacted)
        self.assertIn("[REDACTED]", redacted)

    def test_failure_record_contains_no_ephemeral_value(self):
        credentials = runners.ephemeral_credentials()
        with tempfile.TemporaryDirectory() as directory:
            path = runners.write_failure(directory, gate.GateRefusal(f"leaked {credentials['password']}"))
            content = path.read_text()
        self.assertNotIn(credentials["password"], content)
        self.assertEqual(json.loads(content)["result"], "REFUSED")

    def test_provisioned_subject_must_be_an_exact_uuid(self):
        self.assertEqual(runners.require_subject("55555555-5555-4555-8555-555555555555"),
                         "55555555-5555-4555-8555-555555555555")
        with self.assertRaises(gate.GateRefusal):
            runners.require_subject("not-a-uuid")


WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "development-candidate.yml"


class WorkflowGateOrderingTest(unittest.TestCase):
    """Static contract: the AC34 gate runs before any image or payload publication, fails closed,
    and its success is verified against this run's identities."""

    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")
        start = self.text.index("\n      - name: Rehearse AC34")
        end = self.text.index("\n      - name: Publish digest-bound", start)
        self.gate_step = self.text[start:end]
        self.publish_index = self.text.index("\n      - name: Publish digest-bound")

    def test_gate_precedes_every_publication_step(self):
        for name in ("Publish digest-bound", "Create and attest candidate manifest", "Publish immutable"):
            with self.subTest(step=name):
                index = self.text.find("\n      - name: " + name)
                self.assertNotEqual(index, -1)
                self.assertGreater(index, self.text.index("\n      - name: Rehearse AC34"))
        self.assertLess(self.text.index("\n      - name: Rehearse AC34"), self.publish_index)

    def test_gate_failure_is_not_tolerated_and_success_is_verified(self):
        self.assertNotIn("continue-on-error", self.gate_step)
        self.assertIn("exit \"$status\"", self.gate_step)
        self.assertIn("rm -f built/baseline-successor-gate.json", self.gate_step)
        self.assertIn("baseline_successor_gate.py verify", self.gate_step)
        self.assertIn("--run-id \"$GITHUB_RUN_ID\"", self.gate_step)
        self.assertIn("--candidate-sha \"$candidate_sha\"", self.gate_step)

    def test_no_secret_or_registry_credential_is_introduced(self):
        self.assertNotIn("secrets.", self.gate_step)
        self.assertNotIn("password", self.gate_step.lower())


    def test_ops_predecessor_is_downloaded_from_the_pinned_run_before_the_gate(self):
        start = self.text.index("\n      - name: Download the pinned authenticated ops-23")
        download = self.text[start:self.text.index("\n      - name: Rehearse AC34", start)]
        self.assertLess(start, self.text.index("\n      - name: Rehearse AC34"))
        self.assertIn("workflowRunId", download)
        self.assertIn("gh run download", download)
        self.assertIn("-n operations-bundle", download)
        self.assertIn("-n operations-attestation", download)
        self.assertIn("OPERATIONS_PREDECESSOR_DIR", download)
        self.assertIn("actions: read", self.text)

    def test_pinned_predecessor_run_matches_the_authenticated_pin(self):
        import json
        pins = json.loads((Path(__file__).resolve().parents[2] / "tools" / "operations"
                           / "authenticated-bootstrap-predecessors.json").read_text())
        ops23 = next(pin for pin in pins["predecessors"] if pin["operationsVersion"] == "ops-23")
        self.assertEqual(ops23["manifestSha256"], runners.OPERATIONS_PREDECESSOR_SHA)
        self.assertEqual(ops23["workflowRunId"], "50505785939")
        download = self.text.split("Download the pinned")[1].split("Rehearse AC34")[0]
        self.assertIn(ops23["manifestSha256"], download)


if __name__ == "__main__":
    unittest.main()


class ReleaseComposeRegistryMappingTest(unittest.TestCase):
    def test_installed_release_compose_names_the_mapped_local_references(self):
        import types
        import candidate_upgrade as cu

        ghcr = "ghcr.io/hopeful117/devlog-ai-release-core@sha256:" + "a" * 64
        local = "localhost:5000/devlog-ai-release-core@sha256:" + "a" * 64

        def writer(template, output, release_dir, manifest):
            Path(output).write_text(f"image: {ghcr}\nimage: ${{POSTGRES_IMAGE}}\n", encoding="utf-8")

        stub = types.SimpleNamespace(make_release_compose=writer,
                                     release_images=lambda manifest: {"core": ghcr, "postgres": "pg"})
        import os
        os.environ["RELEASE_REGISTRY_OVERRIDE"] = json.dumps({ghcr: local})
        try:
            cu.map_release_compose_images(stub)
            cu.map_release_compose_images(stub)  # idempotent: wrapping twice must not double-map
            self.assertEqual(stub.release_images(None), {"core": local, "postgres": "pg"})
            with tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "compose.yaml"
                stub.make_release_compose(None, output, None, None)
                text = output.read_text(encoding="utf-8")
        finally:
            os.environ.pop("RELEASE_REGISTRY_OVERRIDE", None)
        self.assertIn(f"image: {local}", text)
        self.assertNotIn("ghcr.io", text)
        self.assertIn("${POSTGRES_IMAGE}", text)

    def test_no_override_leaves_the_installer_writer_untouched(self):
        import types
        import os
        import candidate_upgrade as cu

        def writer(*args):
            return None

        stub = types.SimpleNamespace(make_release_compose=writer, release_images=lambda manifest: {})
        os.environ.pop("RELEASE_REGISTRY_OVERRIDE", None)
        cu.map_release_compose_images(stub)
        self.assertIs(stub.make_release_compose, writer)
        self.assertFalse(hasattr(stub.release_images, "rehearsal_registry_mapping"))


class FixtureEnvironmentMappingTest(unittest.TestCase):
    def test_the_fixture_environment_keeps_the_rehearsal_registry_mapping(self):
        import os
        from unittest import mock
        import candidate_upgrade as cu

        mapping = json.dumps({"ghcr.io/x@sha256:" + "a" * 64: "localhost:5000/x@sha256:" + "a" * 64})
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            identity = work / "identity.age"
            identity.write_text("x")
            with mock.patch.dict(os.environ, {"RELEASE_REGISTRY_OVERRIDE": mapping}), \
                    mock.patch.object(cu, "prepare_fixture"), \
                    mock.patch.object(cu, "assert_isolation"), \
                    mock.patch.object(cu.shutil, "which", return_value="/usr/bin/docker"), \
                    mock.patch.object(cu.deploy, "run_command", return_value="age1recipient"):
                _root, environment = cu.isolated_fixture(work, work, {}, b"{}", work, identity)
        self.assertEqual(environment["RELEASE_REGISTRY_OVERRIDE"], mapping)


class PredecessorSourceIdentityTest(unittest.TestCase):
    def test_the_fixture_source_matches_the_declared_predecessor_and_differs_from_the_target(self):
        import hashlib
        predecessor = b'{"releaseVersion": "v0.4.0-rc.20"}'
        target = b'{"releaseVersion": "v0.0.0-dev.1"}'
        declared = "sha256:" + hashlib.sha256(predecessor).hexdigest()
        runners.require_predecessor_identity(declared, predecessor, target)
        with self.assertRaises(gate.GateRefusal):
            runners.require_predecessor_identity("sha256:" + "0" * 64, predecessor, target)
        with self.assertRaises(gate.GateRefusal):
            runners.require_predecessor_identity(declared, predecessor, predecessor)

    def test_the_candidate_is_never_its_own_fixture_source(self):
        import hashlib
        candidate = b'{"releaseVersion": "v0.0.0-dev.1"}'
        declared = "sha256:" + hashlib.sha256(b"other").hexdigest()
        with self.assertRaises(gate.GateRefusal):
            runners.require_predecessor_identity(declared, candidate, candidate)


class PredecessorControlsRetentionTest(unittest.TestCase):
    def _predecessor(self, directory):
        import io
        import tarfile
        import candidate_upgrade as cu
        manifest = {"artifacts": {"deploymentManager": {"asset": "pkg.tar.gz"}}}
        (directory / "release-manifest.json").write_text(json.dumps(manifest))
        with tarfile.open(directory / "pkg.tar.gz", "w:gz") as archive:
            info = tarfile.TarInfo("placeholder")
            info.size = 0
            archive.addfile(info, io.BytesIO(b""))
        return cu

    def test_the_source_predecessor_is_not_partially_retained(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as directory:
            predecessor = Path(directory) / "1526ce"
            predecessor.mkdir()
            cu = self._predecessor(predecessor)
            root = Path(directory) / "root"
            root.mkdir()
            with mock.patch.object(cu.deploy.operations, "release_control_set", return_value=True), \
                    mock.patch.object(cu.deploy.operations, "ENTRY_POINTS", ()):
                cu.install_predecessor_controls(root, predecessor, retain=False)
            self.assertFalse((root / "releases").exists())

    def test_a_distinct_predecessor_keeps_its_retained_controls(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as directory:
            predecessor = Path(directory) / "1526ce"
            predecessor.mkdir()
            cu = self._predecessor(predecessor)
            root = Path(directory) / "root"
            root.mkdir()
            with mock.patch.object(cu.deploy.operations, "release_control_set", return_value=True), \
                    mock.patch.object(cu.deploy.operations, "ENTRY_POINTS", ()):
                cu.install_predecessor_controls(root, predecessor, retain=True)
            self.assertTrue((root / "releases" / "1526ce" / "release-manifest.json").is_file())


class ProtectedUpdateTokenTest(unittest.TestCase):
    """The job token is read before the fixture clears the environment (run 51070192245)."""

    def activation_environment(self, job_token):
        import os
        import subprocess
        from unittest import mock

        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        work = Path(temporary.name)
        root = work / "devlog-fixture"
        published = work / "store" / "development" / "candidates" / ("c" * 64)
        for directory in (root, published):
            directory.mkdir(parents=True)
        names = ("baseline_interactive_rehearsal", "candidate_upgrade", "deploy", "fresh_cutover",
                 "release", "authenticated_bootstrap_predecessors")
        fakes = {name: mock.MagicMock() for name in names}
        cu, deploy = fakes["candidate_upgrade"], fakes["deploy"]
        fakes["release"].MANIFEST = "release-manifest.json"
        fakes["authenticated_bootstrap_predecessors"].verify_directory.side_effect = (
            lambda directory, sha: ({"manifestSha256": sha}, work / "archive", None))
        cu.isolated_fixture.return_value = (root, {"PATH": "/usr/bin", "HOME": str(work)})
        deploy.operations.classify.side_effect = [
            mock.Mock(state="SELECTED", digest=runners.OPERATIONS_PREDECESSOR_SHA),
            mock.Mock(state="SELECTED", digest=runners.ESTABLISHING_OPERATIONS_SHA)]
        deploy.development_policy.return_value = {"scope": "DISPOSABLE"}
        deploy.operations.VERSIONS_DIR = "operations"
        cu.action.return_value = ""
        captured = {}
        self.fixture_root = root

        def protected_update(command, **kwargs):
            captured.update(kwargs["env"])
            self.manager_command = command
            (root / ".active-development-target.json").write_text("{}")
            return subprocess.CompletedProcess(command, 0, "", "")

        environment = {"PATH": os.environ["PATH"]}
        if job_token:
            environment["GH_TOKEN"] = job_token
        with mock.patch.dict(_sys.modules, fakes), mock.patch.dict(os.environ, environment, clear=True), \
                mock.patch.object(runners.subprocess, "run", protected_update):
            dependencies = runners.real_dependencies(
                work, work, work, "image", establisher_directory=work,
                published={"releaseBytes": b'{"source": {}}', "releaseSha": "a" * 64,
                           "candidateSha": "c" * 64, "directory": str(published)})
            with dependencies["open_fixture"](None) as fixture:
                self.fixture = fixture
        return captured

    def test_job_token_reaches_the_protected_update(self):
        self.assertEqual(self.activation_environment("synthetic-job-token")["GH_TOKEN"],
                         "synthetic-job-token")

    def test_protected_update_runs_the_selected_installed_manager(self):
        self.activation_environment(None)
        self.assertEqual(self.manager_command[3], str(
            self.fixture_root / "operations" / runners.ESTABLISHING_OPERATIONS_SHA / "deploy.py"))

    def test_baseline_receives_the_identity_that_matches_the_backup_recipient(self):
        self.activation_environment(None)
        self.assertEqual(self.fixture["identity"].name, "fixture-identity.age")

    def test_no_token_is_invented_without_one(self):
        self.assertNotIn("GH_TOKEN", self.activation_environment(None))


class DisposablePolicyTest(unittest.TestCase):
    def test_the_disposable_policy_is_created_once_with_the_validated_schema(self):
        import os
        import stat
        import sys
        tools = Path(__file__).resolve().parents[1]
        for directory in ("standalone", "operations"):
            if str(tools / directory) not in sys.path:
                sys.path.insert(0, str(tools / directory))
        with tempfile.TemporaryDirectory() as directory:
            runners.write_disposable_policy(directory)
            path = Path(directory) / ".development-policy.json"
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(json.loads(path.read_text())["scope"], "DISPOSABLE")
            with self.assertRaises(FileExistsError):
                runners.write_disposable_policy(directory)
