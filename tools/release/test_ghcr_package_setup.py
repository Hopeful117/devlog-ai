"""Regression tests for the actual GHCR setup workflow shell block."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/ghcr-package-setup.yml"
PACKAGES = (
    "devlog-ai-release-core",
    "devlog-ai-release-ai-engine",
    "devlog-ai-release-frontend",
)
RUN_ID = "123456"
ATTEMPT = "1"
TAG = f"setup-{RUN_ID}-{ATTEMPT}"
DIGESTS = {
    component: f"sha256:{str(index) * 64}"
    for index, component in enumerate(("core", "ai-engine", "frontend"), 1)
}


def workflow_shell_block():
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    step = lines.index("      - name: Create only the fixed synthetic marker images")
    run_line = next(i for i in range(step, len(lines)) if lines[i].strip() == "run: |")
    indent = len(lines[run_line]) - len(lines[run_line].lstrip())
    body = []
    for line in lines[run_line + 1 :]:
        if line.strip() and len(line) - len(line.lstrip()) < indent + 2:
            break
        body.append(line[indent + 2 :] if line.strip() else "")
    return textwrap.dedent("\n".join(body)).rstrip() + "\n"


def embedded_python(shell_block):
    match = re.search(
        r"(?ms)^check_absent\(\) \{\n.*?^\s+python3 - .*?<<'PY'\n"
        r"(.*?)\nPY\n",
        shell_block,
    )
    if not match:
        raise AssertionError("Could not extract Python from the real check_absent function.")
    return textwrap.dedent(match.group(1)) + "\n"


def check_function(shell_block):
    match = re.search(
        r"(?ms)^check_absent\(\) \{\n.*?^\}\n(?=\nfor name in )",
        shell_block,
    )
    if not match:
        raise AssertionError("Could not extract the real check_absent Bash function.")
    return match.group(0)


class GhcrSetupWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shell_block = workflow_shell_block()
        cls.python_block = embedded_python(cls.shell_block)
        cls.function = check_function(cls.shell_block)
        cls.real_python = shutil.which("python3")
        if not cls.real_python:
            raise unittest.SkipTest("python3 is required to exercise the workflow.")

    def run_workflow(
        self, responses=None, docker_failure=None, shell_suffix="", shell_source=None
    ):
        with tempfile.TemporaryDirectory(prefix="ghcr-setup-regression-") as directory:
            tmp = Path(directory)
            bindir = tmp / "bin"
            bindir.mkdir()
            (tmp / "responses.json").write_text(
                json.dumps(responses if responses is not None else []), encoding="utf-8"
            )
            (tmp / "python3").write_text(
                textwrap.dedent(
                    f"""\
                    #!{self.real_python}
                    import json
                    import os
                    import sys
                    import urllib.error
                    import urllib.request

                    args = (
                        sys.argv[2:]
                        if len(sys.argv) > 1 and sys.argv[1] == "-"
                        else sys.argv[1:]
                    )
                    with open(os.environ["GHCR_ARGS_LOG"], "a", encoding="utf-8") as log:
                        log.write(json.dumps(args) + "\\n")
                    plan_path = os.environ["GHCR_RESPONSES"]
                    with open(plan_path, encoding="utf-8") as plan_file:
                        plan = json.load(plan_file)
                    counter_path = os.environ["GHCR_API_COUNTER"]
                    try:
                        with open(counter_path, encoding="utf-8") as counter_file:
                            request_index = [int(counter_file.read())]
                    except FileNotFoundError:
                        request_index = [0]
                    def fake_urlopen(request, timeout=15):
                        if request_index[0] >= len(plan):
                            raise AssertionError("Unexpected extra API request")
                        item = plan[request_index[0]]
                        request_index[0] += 1
                        with open(counter_path, "w", encoding="utf-8") as counter_file:
                            counter_file.write(str(request_index[0]))
                        if item.get("error"):
                            raise OSError("simulated network error")
                        status = item["status"]
                        if status >= 400:
                            raise urllib.error.HTTPError(
                                request.full_url, status, "simulated", {{}}, None
                            )
                        return FakeResponse(status, item.get("body", "").encode())
                    class FakeResponse:
                        def __init__(self, status, body):
                            self.status = status
                            self.body = body
                        def __enter__(self):
                            return self
                        def __exit__(self, *args):
                            return False
                        def read(self, limit):
                            return self.body
                    urllib.request.urlopen = fake_urlopen
                    source = sys.stdin.read()
                    sys.argv = [sys.argv[0], *args]
                    exec(compile(source, "<workflow-python>", "exec"), {{"__name__": "__main__"}})
                    """
                ),
                encoding="utf-8",
            )
            (tmp / "python3").chmod(0o755)
            (tmp / "docker").write_text(
                textwrap.dedent(
                    """\
                    #!/usr/bin/env bash
                    set -euo pipefail
                    printf '%s\\n' "$*" >> "$GHCR_DOCKER_LOG"
                    if [[ "$1" == push ]]; then
                      count=$(grep -c '^push ' "$GHCR_DOCKER_LOG")
                      [[ -z "${GHCR_FAIL_PUSH_AT:-}" || "$count" != "$GHCR_FAIL_PUSH_AT" ]] || exit 44
                      image="$2"
                      image_tag="${image##*:}"
                      image="${image%:*}"
                      component="${image##*/devlog-ai-release-}"
                      case "$component" in
                        core) digest=$(printf '1%.0s' {1..64}) ;;
                        ai-engine) digest=$(printf '2%.0s' {1..64}) ;;
                        frontend) digest=$(printf '3%.0s' {1..64}) ;;
                        *) exit 45 ;;
                      esac
                      printf '%s: digest: sha256:%s\\n' "$image_tag" "$digest"
                    fi
                    """
                ),
                encoding="utf-8",
            )
            (tmp / "docker").chmod(0o755)
            shell_path = tmp / "workflow.sh"
            shell_path.write_text(
                (self.shell_block if shell_source is None else shell_source) + shell_suffix,
                encoding="utf-8",
            )
            shell_path.chmod(0o755)
            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{bindir}:{tmp}:{env['PATH']}",
                    "GH_TOKEN": "simulated-token",
                    "GITHUB_REPOSITORY": "Hopeful117/devlog-ai",
                    "GITHUB_REF": "refs/heads/main",
                    "GITHUB_ACTOR": "Hopeful117",
                    "GITHUB_RUN_ID": RUN_ID,
                    "GITHUB_RUN_ATTEMPT": ATTEMPT,
                    "RUNNER_TEMP": str(tmp),
                    "GHCR_RESPONSES": str(tmp / "responses.json"),
                    "GHCR_API_COUNTER": str(tmp / "api-counter"),
                    "GHCR_ARGS_LOG": str(tmp / "python-args.jsonl"),
                    "GHCR_DOCKER_LOG": str(tmp / "docker.log"),
                    "GHCR_FAIL_PUSH_AT": str(docker_failure or ""),
                }
            )
            result = subprocess.run(
                ["bash", str(shell_path)],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            docker_log = (
                (tmp / "docker.log").read_text()
                if (tmp / "docker.log").exists()
                else ""
            )
            args = [
                json.loads(line)
                for line in (tmp / "python-args.jsonl").read_text().splitlines()
            ] if (tmp / "python-args.jsonl").exists() else []
            return result, docker_log.splitlines(), args

    @staticmethod
    def absent_observations(count=18):
        return [{"status": 404}, {"status": 404}] * (count // 2)

    def test_real_workflow_passes_name_and_tag_and_pushes_three_images(self):
        result, docker, args = self.run_workflow(self.absent_observations())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(args), 9)
        expected = [
            [PACKAGES[0], TAG],
            [PACKAGES[1], TAG],
            [PACKAGES[2], TAG],
            [PACKAGES[0], TAG],
            [PACKAGES[0], TAG],
            [PACKAGES[1], TAG],
            [PACKAGES[1], TAG],
            [PACKAGES[2], TAG],
            [PACKAGES[2], TAG],
        ]
        self.assertEqual(args, expected)
        pushes = [line for line in docker if line.startswith("push ")]
        self.assertEqual(len(pushes), 3)
        for component, package in zip(("core", "ai-engine", "frontend"), PACKAGES):
            self.assertIn(
                f"Created synthetic setup image ghcr.io/hopeful117/{package}"
                f"@{DIGESTS[component]} (tag {TAG})",
                result.stdout,
            )
        self.assertEqual(
            pushes,
            [f"push ghcr.io/hopeful117/{package}:{TAG}" for package in PACKAGES],
        )
        self.assertIn("not proof of absence", result.stdout)

    def test_package_allowlist_missing_argument_and_invalid_tag_fail_before_docker(self):
        for suffix, message in (
            ('check_absent "devlog-ai-release-unknown" "$tag"\n', "Unapproved GHCR package"),
            ('check_absent "devlog-ai-release-core"\n', "expects exactly a package name and setup tag"),
            ('check_absent "devlog-ai-release-core" "setup-123456-2"\n', "unexpected setup tag"),
        ):
            with self.subTest(message=message):
                result, docker, _ = self.run_workflow(
                    [],
                    shell_source="set -euo pipefail\ntag=" + TAG + "\n" + self.function + "\n",
                    shell_suffix=suffix,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertEqual(docker, [])

    def test_python_rejects_missing_argument_and_invalid_tag(self):
        for args, message in (
            (["devlog-ai-release-core"], "expects exactly 2 arguments"),
            (["devlog-ai-release-core", "setup-123456-2"], "Invalid synthetic setup tag"),
        ):
            suffix = (
                f"python3 - {' '.join(json.dumps(arg) for arg in args)} "
                f"<<'PY'\n{self.python_block}PY\n"
            )
            result, docker, _ = self.run_workflow(
                [],
                shell_source="set -euo pipefail\n" + suffix,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)
            self.assertEqual(docker, [])

    def test_http_200_403_500_and_network_errors_fail_closed_before_login(self):
        cases = (
            ([{"status": 200}], "Destination exists"),
            ([{"status": 403}], "HTTP 403"),
            ([{"status": 500}], "HTTP 500"),
            ([{"error": True}], "Package API unavailable"),
            ([{"status": 404}, {"status": 403}], "HTTP 403"),
            ([{"status": 404}, {"status": 500}], "HTTP 500"),
        )
        for responses, message in cases:
            with self.subTest(message=message):
                result, docker, _ = self.run_workflow(responses)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertFalse(any(line.startswith("login ") for line in docker))
                self.assertFalse(any(line.startswith("push ") for line in docker))

    def test_visible_versions_and_exact_tag_conflict_fail_closed(self):
        for body, message in (
            ("[]", "Package versions are visible"),
            (
                json.dumps(
                    [{"metadata": {"container": {"tags": [TAG]}}}]
                ),
                "Synthetic setup tag already exists",
            ),
        ):
            responses = [{"status": 404}, {"status": 200, "body": body}]
            result, docker, _ = self.run_workflow(responses)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)
            self.assertEqual(docker, [])

    def test_precondition_is_rechecked_before_build_and_before_each_push(self):
        responses = self.absent_observations()
        # Initial inventory succeeds; the first per-image check detects a contradiction.
        responses[6] = {"status": 200}
        result, docker, _ = self.run_workflow(responses)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Destination exists", result.stderr)
        self.assertTrue(any(line.startswith("login ") for line in docker))
        self.assertFalse(any(line.startswith("buildx build ") for line in docker))
        self.assertFalse(any(line.startswith("push ") for line in docker))

    def test_partial_push_failure_stops_without_retry(self):
        result, docker, _ = self.run_workflow(
            self.absent_observations(), docker_failure=2
        )
        self.assertNotEqual(result.returncode, 0)
        pushes = [line for line in docker if line.startswith("push ")]
        self.assertEqual(len(pushes), 2)
        self.assertIn("core", pushes[0])
        self.assertIn("ai-engine", pushes[1])
        self.assertFalse(any("frontend" in line for line in pushes))


if __name__ == "__main__":
    unittest.main()
