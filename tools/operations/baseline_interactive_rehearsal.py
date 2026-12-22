"""Test-side PTY driver for the real selected Operations baseline command."""

import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "standalone"))
import deploy  # noqa: E402
import fresh_cutover  # noqa: E402
import maintenance  # noqa: E402

AUTH_HELPER = HERE / "synthetic_oidc_auth.py"
TOKEN_PROMPTS = (
    "Fresh DevLog browser ID token for prospective baseline assessment:",
    "Fresh DevLog browser ID token for exact final baseline authorization:",
    "Fresh DevLog browser ID token for baseline consumption:",
)
CONFIRMATION = re.compile(
    r"^(?:PROTECT-PROSPECTIVE-BASELINE|AUTHORIZE PERSONAL PROSPECTIVE BASELINE) "
    r"devlog-[0-9a-f]{16} [0-9a-f-]{36} [0-9a-f]{64}$",
    re.MULTILINE,
)


def _oidc(root, image, mode, user, password, admin_username="", admin_password=""):
    project = maintenance.runtime_project(root)
    issuer = fresh_cutover.ISSUER
    data = {
        "mode": mode,
        "issuer": issuer,
        "clientId": "devlog-core",
        "redirectUri": "http://devlog.localhost:18083/oidc-rehearsal-callback",
        "username": user,
        "password": password,
    }
    if mode == "provision":
        data.update(adminUsername=admin_username, adminPassword=admin_password)
    completed = subprocess.run(
        [
            "docker", "run", "-i", "--rm", "--network", f"{project}_default",
            "--mount", f"type=bind,source={AUTH_HELPER},target=/tmp/oidc-rehearsal.py,readonly",
            "--entrypoint", "python", image, "/tmp/oidc-rehearsal.py",
        ],
        input=json.dumps(data).encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=45, check=False,
    )
    if completed.returncode:
        # The helper's last line names the failed step; it never holds a token or a password.
        reason = completed.stderr.decode("utf-8", "replace").strip().splitlines()[-1:]
        raise RuntimeError("isolated Keycloak synthetic-human flow failed: " + "".join(reason)[:300])
    return completed.stdout.decode("ascii")


def provision_human(root, *, image, username, password, admin_username, admin_password):
    """Provision via the isolated realm admin API; this credential is not the human proof."""
    return _oidc(root, image, "provision", username, password, admin_username, admin_password)


def run_baseline(root: Path, operation_id: str, subject: str, *, image: str,
                 username: str, password: str, identity: Path, confirmation_mode="accept", timeout=900):
    """Drive the selected manager with a real OIDC code-flow token and exact PTY input."""
    root = root.resolve(strict=True)
    selected = deploy.operations.classify(root)
    if selected.state != "SELECTED":
        raise RuntimeError("isolated rehearsal requires a selected Operations manager")
    manager = root / deploy.operations.VERSIONS_DIR / selected.digest / "deploy.py"
    backup = root.parent / f"baseline-{operation_id}.age"
    if confirmation_mode not in {"accept", "reject-missing", "reject-wrong"}:
        raise ValueError("unknown synthetic confirmation mode")
    command = [
        sys.executable, "-I", "-B", str(manager), "fresh-cutover", "prospective-baseline", "establish",
        "--root", str(root), "--operation-id", operation_id, "--subject", subject,
        "--backup-output", str(backup), "--recovery-identity", str(identity),
    ]
    environment = dict(os.environ)
    child, master = pty.fork()
    if child == 0:
        try:
            os.chdir(root)
            os.execve(command[0], command, environment)
        except BaseException:
            os._exit(127)
    output = bytearray()
    handled_tokens = dict.fromkeys(TOKEN_PROMPTS, 0)
    sent_confirmations = 0
    started = time.monotonic()
    status = None
    try:
        while time.monotonic() - started < timeout:
            ready, _, _ = select.select([master], [], [], 0.25)
            if ready:
                try:
                    chunk = os.read(master, 8192)
                except OSError:
                    chunk = b""
                if chunk:
                    output.extend(chunk)
            text = output.decode("utf-8", "replace").replace("\r\n", "\n")
            token_prompt = next(
                (prompt for prompt in TOKEN_PROMPTS
                 if text.count(prompt) > handled_tokens[prompt]),
                None,
            )
            if token_prompt is not None:
                token = _oidc(root, image, "authorize", username, password)
                os.write(master, token.encode("ascii") + b"\n")
                handled_tokens[token_prompt] += 1
                continue
            prompt_count = text.count("Type the exact confirmation:")
            if prompt_count > sent_confirmations:
                matches = list(CONFIRMATION.finditer(text))
                if not matches:
                    raise RuntimeError("Operations did not print a parseable exact test confirmation")
                expected = matches[-1].group(0)
                if confirmation_mode == "reject-missing":
                    answer = ""
                elif confirmation_mode == "reject-wrong":
                    answer = expected + " substituted"
                else:
                    answer = expected
                os.write(master, answer.encode("ascii") + b"\n")
                sent_confirmations += 1
                continue
            waited, child_status = os.waitpid(child, os.WNOHANG)
            if waited:
                status = child_status
                break
        else:
            os.kill(child, signal.SIGTERM)
            raise TimeoutError("isolated prospective-baseline command exceeded its timeout")
    finally:
        os.close(master)
        if status is None:
            try:
                _, status = os.waitpid(child, 0)
            except ChildProcessError:
                pass
    return {
        "exitCode": os.waitstatus_to_exitcode(status) if status is not None else 255,
        "output": output.decode("utf-8", "replace"),
        "backupCreated": backup.exists(),
        "identityCreated": identity.exists(),
        "tokensObtained": sum(handled_tokens.values()),
        "confirmationsSupplied": sent_confirmations,
    }
