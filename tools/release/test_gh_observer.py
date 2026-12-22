import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import gh_observer

# A controlled stand-in for gh: reports exactly what it received and behaves as told.
FAKE = """#!{python} -IB
import hashlib, json, os, signal, sys
args = sys.argv[1:]
if args == ["--version"]:
    print("gh version 0.0.0-fake"); raise SystemExit(0)
with open({counter!r}, "a") as handle:
    handle.write("x\\n")
environment = open("/proc/self/environ", "rb").read().split(b"\\0")
report = {{"args": args, "cwd": os.getcwd(), "env": sorted(item.decode() for item in environment if item),
          "stdin": sys.stdin.read()}}
sys.stdout.write(json.dumps(report)); sys.stdout.flush()
sys.stderr.buffer.write(b"raw \\xff stderr\\n" + os.environ.get("FAKE_STDERR", "").encode()); sys.stderr.flush()
if os.environ.get("FAKE_SIGNAL"):
    os.kill(os.getpid(), signal.SIGTERM)
raise SystemExit(int(os.environ.get("FAKE_EXIT", "0")))
"""


class ObserverTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        self.bin = self.work / "bin"
        self.bin.mkdir()
        self.counter = self.work / "count"
        fake = self.bin / "gh"
        fake.write_text(FAKE.format(python=sys.executable, counter=str(self.counter)))
        fake.chmod(0o700)
        self.log = self.work / "log.jsonl"
        self.shim = self.work / "shim"
        self.base_path = f"{self.bin}:/usr/bin:/bin"
        self.genuine = gh_observer.install(self.shim, self.log, self.base_path)

    def call(self, observed, args, extra=None, cwd=None):
        path = f"{self.shim}:{self.base_path}" if observed else self.base_path
        env = {"PATH": path, "HOME": str(self.work), **(extra or {})}
        return subprocess.run(["gh", *args], env=env, cwd=cwd or self.work, input=b"yes\n",
                              capture_output=True, check=False)

    def test_identical_arguments_environment_cwd_stdin_and_streams(self):
        args = ["attestation", "verify", "a file with  spaces", "--repo", "o/r", "", "$(x) ; *", "é"]
        extra = {"MARKER": "kept value", "GH_TOKEN": "synthetic-token-value"}
        direct = self.call(False, args, extra)
        observed = self.call(True, args, extra)
        self.assertEqual(direct.stdout, observed.stdout)
        self.assertEqual(direct.stderr, observed.stderr)
        self.assertEqual(direct.returncode, observed.returncode)
        report = json.loads(observed.stdout)
        self.assertEqual(report["args"], args)
        self.assertEqual(report["stdin"], "yes\n")
        self.assertEqual(report["cwd"], str(self.work))

    def test_no_locale_variable_is_added_to_the_genuine_environment(self):
        report = json.loads(self.call(True, ["x"]).stdout)
        self.assertEqual(report["env"], sorted([f"HOME={self.work}", f"PATH={self.base_path}"]))

    def test_failure_and_signal_status_preserved(self):
        for extra in ({"FAKE_EXIT": "4"}, {"FAKE_EXIT": "1"}, {"FAKE_SIGNAL": "1"}):
            with self.subTest(extra=extra):
                direct, observed = self.call(False, ["x"], extra), self.call(True, ["x"], extra)
                self.assertEqual(direct.returncode, observed.returncode)
                self.assertNotEqual(observed.returncode, 0)
        self.assertEqual(self.call(True, ["x"], {"FAKE_SIGNAL": "1"}).returncode, -signal.SIGTERM)

    def test_invoked_exactly_once_without_recursion(self):
        self.assertEqual(self.genuine, str(self.bin / "gh"))
        self.assertEqual(self.call(True, ["x"]).returncode, 0)
        self.assertEqual(self.counter.read_text().count("x"), 1)
        self.assertEqual(len(gh_observer.records(self.log)), 1)
        with self.assertRaises((RuntimeError, FileExistsError)):
            gh_observer.install(self.shim, self.log, f"{self.shim}:{self.base_path}")

    def test_record_is_sanitized_bounded_and_separate(self):
        token = "ghs_" + "A" * 30
        noisy = f"Authorization: {token} token={token} " + "z" * 600
        result = self.call(True, ["x", token], {"GH_TOKEN": token, "FAKE_STDERR": noisy, "FAKE_EXIT": "1"})
        self.assertIn(token.encode(), result.stderr)  # the caller still receives the original bytes
        text = self.log.read_text()
        self.assertNotIn(token, text)
        row = gh_observer.records(self.log)[0]
        self.assertLessEqual(len(row["stderr"]), 220)
        self.assertTrue(row["present"]["GH_TOKEN"])
        self.assertEqual(row["exit"], 1)
        self.assertEqual(os.stat(self.log).st_mode & 0o777, 0o600)

    def test_missing_token_guidance_stays_readable(self):
        message = "To use GitHub CLI, set the GH_TOKEN environment variable. Example: GH_TOKEN: ${{ github.token }}"
        self.assertEqual(gh_observer.sanitize(message), message)

    def test_unwritable_log_does_not_change_the_result(self):
        os.mkdir(self.log)
        self.assertEqual(self.call(True, ["x"], {"FAKE_EXIT": "3"}).returncode, 3)

    def test_subject_identity_and_required_verifications(self):
        manifest = self.work / "candidate-manifest.json"
        manifest.write_text("{}")
        self.call(True, ["attestation", "verify", str(manifest)])
        self.call(True, ["attestation", "verify", "oci://ghcr.io/o/devlog-ai-core@sha256:aa"], {"FAKE_EXIT": "1"})
        rows = gh_observer.records(self.log)
        self.assertEqual([row["stage"] for row in rows], ["candidate-manifest", "core"])
        self.assertEqual([row["sequence"] for row in rows], [1, 2])
        self.assertEqual(gh_observer.missing_verifications(rows, [rows[0]["digest"], "sha256:aa"]), ["sha256:aa"])


@unittest.skipUnless(shutil.which("gh"), "genuine gh is not installed")
class GenuineGhTest(unittest.TestCase):
    def test_genuine_gh_remains_the_authority(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            base = os.environ["PATH"]
            gh_observer.install(work / "shim", work / "log", base)
            for args in (["--version"], ["attestation", "verify", str(work / "absent"), "--repo", "o/r"]):
                direct, observed = (subprocess.run(["gh", *args], cwd=work, capture_output=True, check=False,
                                                   env={"PATH": path, "HOME": directory})
                                    for path in (base, f"{work / 'shim'}:{base}"))
                self.assertEqual((direct.returncode, direct.stdout, direct.stderr),
                                 (observed.returncode, observed.stdout, observed.stderr))


if __name__ == "__main__":
    unittest.main()
