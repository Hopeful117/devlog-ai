"""The standalone installer's real verification path, with gh and curl replaced by fixtures.

bootstrap.sh is sourced and its own verify_subject runs unchanged. Only the network tools
are fakes: each scenario decides what the attestation service and the signers answer.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
BOOTSTRAP = HERE / "bootstrap.sh"
VERIFY = HERE / "verify_manifest.py"
REPO = "Hopeful117/devlog-ai"
ORIGIN_SHA = "b" * 40
CONTINUE_SHA = "d" * 40
OTHER_SHA = "f" * 40
DIGEST = "e" * 64
SUBJECT = "devlog-mcp.jar"
CONTINUATION = "https://github.com/Hopeful117/devlog-ai/attestations/release-continuation/v1"
BUILD = "https://github.com/Hopeful117/devlog-ai/attestations/release-build/v1"

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
with Path(os.environ["FAKE_LOG"]).open("a") as handle:
    handle.write(" ".join(args) + "\n")
if args[:1] == ["api"]:
    # The attestation lookup goes through the authenticated client; the fixture answers it.
    if os.environ.get("FAKE_LOOKUP_FAILS") == "1":
        sys.exit(1)
    sys.stdout.write(Path(os.environ["FAKE_ATTESTATIONS"]).read_text())
    sys.exit(0)
if args[:2] != ["attestation", "verify"]:
    sys.exit(2)
signer = args[args.index("--signer-workflow") + 1]
pinned = args[args.index("--signer-digest") + 1] if "--signer-digest" in args else None
if signer.endswith("/release.yml"):
    if os.environ.get("FAKE_ORIGIN_FILE"):
        sys.stdout.write(Path(os.environ["FAKE_ORIGIN_FILE"]).read_text())
        sys.exit(0)
    sys.exit(1)
if signer.endswith("/release-continue.yml"):
    if pinned is None:
        if os.environ.get("FAKE_DISCOVERY_FILE"):
            sys.stdout.write(Path(os.environ["FAKE_DISCOVERY_FILE"]).read_text())
            sys.exit(0)
        sys.exit(1)
    if pinned == os.environ.get("FAKE_PIN") and os.environ.get("FAKE_PINNED_FILE"):
        sys.stdout.write(Path(os.environ["FAKE_PINNED_FILE"]).read_text())
        sys.exit(0)
    sys.exit(1)
sys.exit(1)
'''

FAKE_CURL = r'''#!/usr/bin/env python3
import os, shutil, sys
if os.environ.get("FAKE_LOOKUP_FAILS") == "1":
    sys.exit(22)
shutil.copy(os.environ["FAKE_ATTESTATIONS"], sys.argv[sys.argv.index("-o") + 1])
'''


def manifest():
    return {
        "releaseVersion": "v0.4.0-rc.21",
        "source": {"repository": REPO, "sha": "a" * 40},
        "workflow": {"path": ".github/workflows/release.yml", "sha": ORIGIN_SHA, "runId": 48797509184, "attempt": 1},
    }


def predicate(origin_run=48797509184, pin=CONTINUE_SHA):
    return {
        "kind": "release-continuation",
        "origin": {"runId": origin_run, "attempt": 1, "workflowSha": ORIGIN_SHA},
        "continuation": {"workflow": ".github/workflows/release-continue.yml", "workflowSha": pin,
                         "runId": 55, "attempt": 1},
        "source": {"repository": REPO, "sha": "a" * 40},
        "releaseVersion": "v0.4.0-rc.21",
    }


def results(predicate_type, body, digest=DIGEST):
    return [{"verificationResult": {"statement": {
        "predicateType": predicate_type, "predicate": body,
        "subject": [{"name": SUBJECT, "digest": {"sha256": digest}}],
    }}}]


class ContinuationConsumerTest(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="consumer-"))
        self.addCleanup(shutil.rmtree, self.directory, True)
        bindir = self.directory / "bin"
        bindir.mkdir()
        for name, body in (("gh", FAKE_GH), ("curl", FAKE_CURL)):
            path = bindir / name
            path.write_text(body)
            path.chmod(0o755)
        self.manifest = self.directory / "release-manifest.json"
        self.manifest.write_text(json.dumps(manifest()))
        self.log = self.directory / "calls.log"
        self.attestations = self.directory / "attestations.json"
        self.attestations.write_text(json.dumps({"attestations": [{"bundle": {"mediaType": "fixture"}}]}))
        self.env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "FAKE_LOG": str(self.log),
                    "FAKE_ATTESTATIONS": str(self.attestations)}

    def write(self, name, value):
        path = self.directory / name
        path.write_text(json.dumps(value))
        return str(path)

    def verify(self, **extra):
        work = self.directory / "work"
        work.mkdir(exist_ok=True)
        script = (
            f"source {BOOTSTRAP}; SCRIPT_DIR={HERE}; WORK_DIR={work}; "
            f"verify_subject {self.manifest} {SUBJECT} {DIGEST} {self.directory / SUBJECT}"
        )
        env = {**self.env, **extra}
        result = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, check=False)
        return result

    def calls(self):
        return self.log.read_text() if self.log.exists() else ""

    def test_an_origin_attestation_is_accepted_without_consulting_the_continuation_signer(self):
        origin = self.write("origin.json", results(BUILD, manifest()))
        result = self.verify(FAKE_ORIGIN_FILE=origin)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("release-continue.yml", self.calls())

    def test_a_bound_continuation_is_accepted_when_its_signer_digest_is_pinned_and_verified(self):
        discovery = self.write("discovery.json", results(CONTINUATION, predicate()))
        pinned = self.write("pinned.json", results(CONTINUATION, predicate()))
        result = self.verify(FAKE_DISCOVERY_FILE=discovery, FAKE_PIN=CONTINUE_SHA, FAKE_PINNED_FILE=pinned)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"--signer-digest {CONTINUE_SHA}", self.calls())
        # The continuation signer is never pinned to the origin build's digest.
        self.assertNotIn(f"release-continue.yml --signer-digest {ORIGIN_SHA}", self.calls())

    def test_a_continuation_for_another_origin_run_is_refused(self):
        discovery = self.write("discovery.json", results(CONTINUATION, predicate(origin_run=1)))
        pinned = self.write("pinned.json", results(CONTINUATION, predicate(origin_run=1)))
        result = self.verify(FAKE_DISCOVERY_FILE=discovery, FAKE_PIN=CONTINUE_SHA, FAKE_PINNED_FILE=pinned)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("neither as the origin build nor as a continuation", result.stderr)

    def test_a_pinned_verification_naming_another_signer_digest_is_refused(self):
        discovery = self.write("discovery.json", results(CONTINUATION, predicate()))
        pinned = self.write("pinned.json", results(CONTINUATION, predicate(pin=OTHER_SHA)))
        result = self.verify(FAKE_DISCOVERY_FILE=discovery, FAKE_PIN=CONTINUE_SHA, FAKE_PINNED_FILE=pinned)
        self.assertNotEqual(result.returncode, 0)

    def test_a_subject_with_no_attestation_at_all_is_refused(self):
        self.attestations.write_text(json.dumps({"attestations": []}))
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)

    def test_an_unavailable_attestation_service_is_refused_rather_than_trusted(self):
        result = self.verify(FAKE_LOOKUP_FAILS="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("attestation retrieval failed", result.stderr)

    def test_the_continuation_pins_only_statements_that_bind_the_origin(self):
        manifest_value = manifest()
        discovery = self.directory / "d.json"
        discovery.write_text(json.dumps(
            results(CONTINUATION, predicate(origin_run=1)) + results(CONTINUATION, predicate(pin=OTHER_SHA))))
        out = subprocess.run(
            ["python3", "-I", str(VERIFY), "--continuation-pins", str(self.manifest), str(discovery),
             SUBJECT, DIGEST], capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.split(), [OTHER_SHA])
        self.assertEqual(manifest_value["workflow"]["runId"], 48797509184)

    def test_the_continuation_match_requires_the_exact_pinned_signer(self):
        pinned = self.directory / "p.json"
        pinned.write_text(json.dumps(results(CONTINUATION, predicate(pin=CONTINUE_SHA))))
        ok = subprocess.run(["python3", "-I", str(VERIFY), "--continuation-match", str(self.manifest),
                             str(pinned), SUBJECT, DIGEST, CONTINUE_SHA], capture_output=True)
        wrong = subprocess.run(["python3", "-I", str(VERIFY), "--continuation-match", str(self.manifest),
                                str(pinned), SUBJECT, DIGEST, OTHER_SHA], capture_output=True)
        self.assertEqual(ok.returncode, 0)
        self.assertNotEqual(wrong.returncode, 0)


if __name__ == "__main__":
    unittest.main()
