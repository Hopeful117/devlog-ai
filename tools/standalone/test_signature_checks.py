"""Story 0317: signature checks are retried only on a passing failure, explained, and never weakened."""

import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "release")]
import deploy  # noqa: E402
import fresh_cutover  # noqa: E402
import release  # noqa: E402

candidate = deploy.development_candidate
SESSION = candidate.SIGNATURE_SESSION
SECRET = "ghp_" + "S3cr3t" * 6
# What gh writes, by class. The first passing message was observed with gh 2.89.0 without access to Sigstore;
# the messages marked "genuine" with gh 2.106.1 on real signatures.
SAMPLES = {
    candidate.PASSING: (
        "error creating Sigstore verifier: no valid Sigstore verifiers could be initialized",
        "HTTP 502: Bad Gateway (https://api.github.com/x)", "HTTP 503: Service Unavailable",
        "Get \"https://ghcr.io/v2/\": net/http: TLS handshake timed out",
        "dial tcp 1.2.3.4:443: i/o timeout", "context deadline exceeded",
        "proxyconnect tcp: dial tcp 127.0.0.1:9: connect: connection refused",  # genuine: network cut
        "read tcp: connection reset by peer", "dial tcp: connect: connection refused",
        "dial tcp: lookup api.github.com: no such host", "error connecting to api.github.com",
        "Temporary failure in name resolution", "unexpected EOF"),
    candidate.RATE_LIMITED: ("HTTP 403: API rate limit exceeded", "HTTP 429: Too Many Requests"),
    candidate.SETUP: ("To get started with GitHub CLI, please run:  gh auth login", "HTTP 401: Bad credentials"),
    candidate.REFUSED: (
        "verifying with issuer \"sigstore.dev\": failed to verify signature",
        "no attestations found for subject", "HTTP 404: Not Found",
        "Error: verifying with issuer \"sigstore.dev\"",  # genuine: altered archive
        "Error: expected BuildSignerDigest to be 000, got 40a9",  # genuine: wrong signer
        "expected SourceRepositoryDigest to be abc, got def",  # genuine: wrong source
        "Error: error getting bundle version: validation error: unsupported media type:",  # genuine: damaged bundle
        # A refusal stays a refusal even when its text also looks like a network failure.
        "verifying with issuer \"sigstore.dev\": HTTP 503 connection reset"),
    candidate.UNKNOWN: ("", "something new", "tls: failed to verify certificate: x509: unknown authority"),
}
COMMAND = ["gh", "attestation", "verify", "oci://example@sha256:" + "a" * 64]


class Gh:
    """Answers gh calls in order: an exception, an error text, or None for a valid signature."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []
        self.timeouts = []
        self.lock = threading.Lock()

    def __call__(self, command, **options):
        with self.lock:
            self.calls.append(list(command))
            self.timeouts.append(options["timeout"])
            answer = self.answers.pop(0) if self.answers else None
        if isinstance(answer, Exception):
            raise answer
        if answer is None:
            return subprocess.CompletedProcess(command, 0, "[1]", "")
        return subprocess.CompletedProcess(command, 1, "", f"{answer} {SECRET}")


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ))
        candidate.SignatureChecks.begin()
        self.sleep = self.enterContext(patch.object(candidate.time, "sleep"))
        self.checks = candidate.SignatureChecks()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def refused(self, gh, command=COMMAND):
        with self.assertRaises(candidate.SignatureFailure) as caught:
            self.checks.run(command, "subject", runner=gh)
        return caught.exception


class RetryTest(SessionTest):
    def test_each_known_message_has_its_class(self):
        for name, messages in SAMPLES.items():
            for message in messages:
                with self.subTest(name=name, message=message):
                    self.assertEqual(candidate.classify_signature_failure(1, message), name)
        self.assertEqual(candidate.classify_signature_failure(4, ""), candidate.SETUP)

    def test_a_passing_failure_is_retried_with_the_identical_check(self):
        passing = SAMPLES[candidate.PASSING][0]
        gh = Gh(passing, subprocess.TimeoutExpired(COMMAND, 180), None)
        self.assertEqual(self.checks.run(COMMAND, "subject", runner=gh), "[1]")
        self.assertEqual(gh.calls, [COMMAND] * 3)
        self.assertEqual([call.args[0] for call in self.sleep.call_args_list], [2.0, 5.0])

    def test_only_a_passing_failure_is_retried(self):
        for name, messages in SAMPLES.items():
            if name == candidate.PASSING:
                continue
            for message in messages:
                with self.subTest(name=name, message=message):
                    gh = Gh(message)
                    self.assertEqual(self.refused(gh).category, name)
                    self.assertEqual(len(gh.calls), 1)
        missing = Gh(FileNotFoundError("gh"))
        self.assertEqual(self.refused(missing).category, candidate.SETUP)
        self.assertEqual(len(missing.calls), 1)
        self.sleep.assert_not_called()

    def test_a_refusal_after_a_passing_failure_is_final(self):
        gh = Gh("HTTP 502", SAMPLES[candidate.REFUSED][0])
        self.assertEqual(self.refused(gh).category, candidate.REFUSED)
        self.assertEqual(len(gh.calls), 2)

    def test_a_lasting_outage_ends_after_three_attempts(self):
        gh = Gh(*["HTTP 503"] * 9)
        failure = self.refused(gh)
        self.assertEqual((failure.category, failure.attempts, len(gh.calls)), (candidate.PASSING, 3, 3))

    def test_one_command_and_the_tools_it_starts_share_one_minute(self):
        clock = [0.0]
        self.sleep.side_effect = lambda seconds: clock.__setitem__(0, clock[0] + seconds)

        def slow(command, **options):
            clock[0] += min(20.0, options["timeout"])
            return subprocess.CompletedProcess(command, 1, "", "HTTP 503")

        with patch.object(candidate.time, "monotonic", side_effect=lambda: clock[0]):
            for _ in range(6):
                self.refused(slow)
        # Six first attempts of 20 s are the checks themselves. Everything beyond them is retries.
        self.assertLessEqual(clock[0] - 6 * 20.0, candidate.SIGNATURE_RETRY_SECONDS + 1)
        self.assertLess(float(os.environ[SESSION]), 3)

    def test_a_malformed_or_larger_limit_never_extends_the_retries(self):
        for value in ("", "x", "nan", "-5"):
            with self.subTest(value=value):
                os.environ[SESSION] = value
                gh = Gh("HTTP 503")
                self.refused(gh)
                self.assertEqual(len(gh.calls), 1)
        os.environ[SESSION] = "inf"
        self.refused(Gh(*["HTTP 503"] * 3))
        self.assertLessEqual(float(os.environ[SESSION]), candidate.SIGNATURE_RETRY_SECONDS)

    def test_without_a_session_there_is_one_attempt_and_no_reuse(self):
        del os.environ[SESSION]
        gh = Gh("HTTP 503", None, None)
        self.assertEqual(self.refused(gh).attempts, 1)
        self.checks.run(COMMAND, "subject", runner=gh)
        self.checks.run(COMMAND, "subject", runner=gh)
        self.assertEqual(len(gh.calls), 3)
        self.assertNotIn(SESSION, os.environ)


class ReuseTest(SessionTest):
    def setUp(self):
        super().setUp()
        self.file = self.root / "archive"
        self.file.write_bytes(b"signed")
        self.command = ["gh", "attestation", "verify", str(self.file)]

    def test_a_valid_check_is_reused_until_forgotten(self):
        gh = Gh()
        copy = self.root / "copy"
        copy.write_bytes(b"signed")
        for path in (self.file, copy, self.file):
            self.checks.run([*self.command[:3], str(path)], "subject", runner=gh)
        self.assertEqual(len(gh.calls), 1)
        self.checks.forget()
        self.checks.run(self.command, "subject", runner=gh)
        self.assertEqual(len(gh.calls), 2)

    def test_changed_content_or_arguments_are_checked_again(self):
        gh = Gh()
        self.checks.run(self.command, "subject", runner=gh)
        self.checks.run([*self.command, "--source-digest", "other"], "subject", runner=gh)
        self.file.write_bytes(b"forged")
        self.checks.run(self.command, "subject", runner=gh)
        self.assertEqual(len(gh.calls), 3)

    def test_a_failure_is_never_reused(self):
        refusal = SAMPLES[candidate.REFUSED][0]
        gh = Gh(refusal, refusal, None)
        self.refused(gh, self.command)
        self.refused(gh, self.command)
        self.checks.run(self.command, "subject", runner=gh)
        self.assertEqual(len(gh.calls), 3)

    def test_a_file_replaced_during_its_check_is_not_remembered(self):
        def replace(command, **_options):
            calls.append(command)
            self.file.write_bytes(b"replaced")
            return subprocess.CompletedProcess(command, 0, "[1]", "")
        calls = []
        self.checks.run(self.command, "subject", runner=replace)
        self.file.write_bytes(b"signed")
        self.checks.run(self.command, "subject", runner=replace)
        self.assertEqual(len(calls), 2)

    def test_an_image_without_a_digest_is_never_remembered(self):
        gh = Gh()
        for _ in range(2):
            self.checks.run([*self.command[:3], "oci://example:latest"], "subject", runner=gh)
        self.assertEqual(len(gh.calls), 2)

    def test_parallel_checks_keep_their_order_and_one_refusal_refuses_all(self):
        self.assertEqual(self.checks.each(lambda value: value * 2, [(n,) for n in range(20)]),
                         [n * 2 for n in range(20)])
        gh = Gh(None, None, SAMPLES[candidate.REFUSED][0])
        with self.assertRaises(candidate.SignatureFailure):
            self.checks.each(lambda n: self.checks.run([*COMMAND, str(n)], "subject", runner=gh),
                             [(n,) for n in range(5)])

    def test_the_manager_forgets_when_it_takes_the_lock(self):
        deploy.signature_checks.entries["earlier"] = {"output": "[1]"}
        with patch.object(deploy.maintenance, "acquire", return_value=7) as acquire:
            self.assertEqual(deploy.acquire_lock(self.root, timeout=3.0), 7)
        acquire.assert_called_once_with(self.root, timeout=3.0)
        self.assertEqual(deploy.signature_checks.entries, {})


class ExplanationTest(SessionTest):
    """Each class reaches the operator through the general errors, without gh output or arguments."""

    MANIFEST = {"operationsVersion": "ops-9", "source": {
        "repository": deploy.REPOSITORY, "sha": "a" * 40,
        "workflow": {"path": deploy.OPERATIONS_WORKFLOW, "sha": "b" * 40}}}

    def failures(self):
        archive = self.root / "archive"
        archive.write_bytes(b"signed")
        for name, messages in SAMPLES.items():
            with self.subTest(name=name), patch.object(subprocess, "run", Gh(*[messages[0]] * 3)):
                yield name, archive

    def check(self, text, name):
        self.assertIn(candidate.SIGNATURE_EXPLANATIONS[name], text)
        for hidden in (SECRET, "--signer-digest", "b" * 40, str(self.root)):
            self.assertNotIn(hidden, text)

    def test_manager_and_cutover_journal(self):
        for name, archive in self.failures():
            with self.assertRaises(deploy.DeploymentBlocked) as caught:
                deploy.verify_operations_provenance(archive, self.MANIFEST)
            self.check(str(caught.exception), name)
            self.assertIn("ops-9", str(caught.exception))
            try:
                raise deploy.DeploymentBlocked("evidence is unavailable") from caught.exception
            except deploy.DeploymentBlocked as error:
                general = error
            self.check(deploy.explained(general, str(general)), name)
            detail = fresh_cutover.failure_diagnostic("MAINTENANCE_LOCKED", general)["detail"]
            self.check(detail, name)
            again = fresh_cutover.CutoverBlocked(f"preparation stopped: {detail}")
            again.__cause__ = general
            repeated = fresh_cutover.failure_diagnostic("PREFLIGHT_PASSED", again)["detail"]
            self.assertEqual(repeated.count(candidate.SIGNATURE_EXPLANATIONS[name]), 1)

    def test_other_errors_stay_withheld(self):
        error = deploy.DeploymentBlocked(SECRET)
        self.assertEqual(fresh_cutover.failure_diagnostic("X", error)["detail"],
                         "DeploymentBlocked (raw details withheld)")
        self.assertEqual(deploy.explained(error, "general"), "general")

    def test_development_candidate(self):
        manifest = {"build": {"workflowSha": "b" * 40}, "source": {"revision": "a" * 40}}
        for name, archive in self.failures():
            with self.assertRaises(candidate.CandidateError) as caught:
                candidate.verify_attestation(archive, manifest, "sha256:" + "c" * 64, runner=subprocess.run)
            self.check(str(caught.exception), name)

    def identity(self):
        return {"releaseVersion": "v1.0.0-rc.1", "source": {"repository": release.REPOSITORY, "sha": "a" * 40},
                "workflow": {"sha": "b" * 40, "runId": 1, "attempt": 1}}

    def test_release_verifier_does_not_call_an_outage_an_invalid_signature(self):
        for name, archive in self.failures():
            unavailable = name in (candidate.PASSING, candidate.RATE_LIMITED, candidate.SETUP)
            with patch.object(release, "observe_attestations", return_value="present"), \
                    self.assertRaises(release.ReleaseError) as caught:
                release.verify_subject(self.identity(), "asset", "c" * 64, archive)
            self.assertEqual("do not verify" in str(caught.exception), not unavailable)
            self.check(candidate.explain_signature_failure(caught.exception), name)

    def test_manager_keeps_only_the_explanation_of_the_release_verifier(self):
        path = self.root / "release-manifest.json"
        path.write_text("{}")
        report = f"{SECRET}\n{candidate.SIGNATURE_REPORT}fixed explanation\nother {SECRET}\n".encode()
        for output, expected in ((report, "verification failed: fixed explanation"),
                                 (SECRET.encode(), "verification failed")):
            with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1, None, output)), \
                    self.assertRaises(deploy.DeploymentBlocked) as caught:
                deploy.verify_manifest_with_release_tool(path, artifacts=False)
            self.assertTrue(str(caught.exception).endswith(expected), str(caught.exception))
            self.assertNotIn(SECRET, str(caught.exception))


FAKE_GH = r'''#!/bin/sh
echo "$*" >> "$GH_LOG_FILE"
count=$(wc -l < "$GH_LOG_FILE")
if [ "$count" -le "$GH_FAILURES" ]; then echo "$GH_MESSAGE" >&2; exit 1; fi
cat "$GH_ANSWER"
'''


class CommandLineTest(unittest.TestCase):
    """The genuine scripts with a gh stand-in in PATH."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name, text in (("gh", FAKE_GH), ("sleep", f'#!/bin/sh\necho "$1" >> {self.root}/slept\n')):
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)
        self.log = self.root / "calls"
        self.answer = self.root / "answer"
        self.answer.write_text("[]")

    def environment(self, message, failures):
        self.log.write_text("")
        with contextlib.suppress(FileNotFoundError):
            (self.root / "slept").unlink()
        return {**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}", "GH_LOG_FILE": str(self.log),
                "GH_MESSAGE": f"{message} {SECRET}", "GH_FAILURES": str(failures), "GH_ANSWER": str(self.answer)}

    def calls(self):
        return self.log.read_text().splitlines()

    def bootstrap(self, message, failures):
        script = (f"source {HERE / 'bootstrap.sh'}; "
                  f"if signature_check {self.root}/output gh attestation verify x --format json; then echo valid; "
                  f"else echo \"$SIGNATURE_REASON\"; fi")
        return subprocess.run(["bash", "-c", script], env=self.environment(message, failures),
                              capture_output=True, text=True, check=True)

    def test_bootstrap_uses_the_same_classes_as_the_manager(self):
        phrases = {candidate.PASSING: "could not be reached", candidate.RATE_LIMITED: "request limit",
                   candidate.SETUP: "not signed in", candidate.REFUSED: "do not use this material",
                   candidate.UNKNOWN: "unrecognised reason"}
        for name, messages in SAMPLES.items():
            for message in messages:
                with self.subTest(name=name, message=message):
                    result = self.bootstrap(message, 99)
                    self.assertIn(phrases[name], result.stdout)
                    self.assertNotIn(SECRET, result.stdout + result.stderr)
                    self.assertEqual(len(self.calls()), 3 if name == candidate.PASSING else 1)

    def test_bootstrap_recovers_from_a_passing_failure(self):
        result = self.bootstrap("HTTP 503", 2)
        self.assertEqual(result.stdout.strip(), "valid")
        self.assertEqual((self.root / "slept").read_text().split(), ["2", "5"])
        self.assertEqual(set(self.calls()), {"attestation verify x --format json"})

    def test_bootstrap_reports_a_missing_gh_as_setup(self):
        script = f"source {HERE / 'bootstrap.sh'}; signature_check /dev/null absent-gh || echo \"$SIGNATURE_REASON\""
        result = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True)
        self.assertIn("not signed in", result.stdout)

    def test_the_cause_crosses_from_the_release_verifier_to_the_manager(self):
        """deploy.py starts release.py, which starts gh."""
        identity = {"releaseVersion": "v0.4.0-rc.30", "source": {"repository": release.REPOSITORY, "sha": "a" * 40},
                    "workflow": {"path": release.WORKFLOW, "sha": "b" * 40, "runId": 1, "attempt": 1}}
        images = {name: f"{release.image_name(release.REPOSITORY, name)}@sha256:{str(index) * 64}"
                  for index, name in enumerate(release.COMPONENTS, 1)}
        manifest = self.root / "release-manifest.json"
        manifest.write_text(json.dumps(release.manifest_for(
            identity, {"images": images, "mcp": {"asset": release.JAR, "sha256": "a" * 64}})))
        for name, message in ((candidate.SETUP, "HTTP 401: Bad credentials"),
                              (candidate.PASSING, "HTTP 503: Service Unavailable")):
            with self.subTest(name=name):
                environment = {**self.environment(message, 99), SESSION: "0"}
                with patch.dict(os.environ, environment), self.assertRaises(deploy.DeploymentBlocked) as caught:
                    deploy.verify_manifest_with_release_tool(manifest, artifacts=False)
                self.assertIn(candidate.SIGNATURE_EXPLANATIONS[name], str(caught.exception))
                self.assertNotIn(SECRET, str(caught.exception))
                self.assertEqual(len(self.calls()), 1)

    def test_the_manager_command_line_starts_a_session_and_prints_the_cause(self):
        """The genuine __main__ of deploy.py, reaching gh through install-operations."""
        source = (HERE / "deploy.py").read_text()
        entry = source.index('if __name__ == "__main__":')
        script = self.root / "entry.py"
        script.write_text(
            f"import sys; sys.path[:0] = [{str(HERE)!r}]\nfrom deploy import *\nimport deploy\n"
            "from deploy import signature_checks, installation_identity, maintenance, development_candidate\n"
            "development_candidate.time.sleep = lambda _seconds: None\n"
            "def main():\n"
            "    try:\n"
            "        signature_checks.run(['gh', 'attestation', 'verify', 'x'], 'Operations ops-9')\n"
            "    except development_candidate.SignatureFailure as error:\n"
            "        raise DeploymentBlocked('evidence is unavailable') from error\n" + source[entry:])
        result = subprocess.run([sys.executable, "-B", str(script)], env=self.environment("HTTP 503", 99),
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr.strip(), (
            "Deployment blocked: evidence is unavailable: signature of Operations ops-9, 3 attempts: "
            + candidate.SIGNATURE_EXPLANATIONS[candidate.PASSING]))
        self.assertEqual(len(self.calls()), 3)


if __name__ == "__main__":
    unittest.main()
