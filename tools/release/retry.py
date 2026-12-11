"""Bounded retries for genuinely transient external failures.

Only failures that identify themselves as transient are retried (gateway errors,
timeouts, resets). A deterministic failure, such as a validation or verification
refusal, is returned at once: retrying it would only repeat the same refusal.
Backoff is exponential with full jitter and a hard cap. Diagnostics never echo
the command's arguments, which may contain tokens.
"""

import random
import re
import subprocess
import sys
import time

TRANSIENT = re.compile(
    r"\b(?:HTTP 5\d\d|50[234])\b|Bad Gateway|Service Unavailable|Gateway Timeout|"
    r"timed? ?out|Connection (?:reset|refused)|temporar(?:il)? unavailable|"
    r"tlog entry|i/o timeout|TLS handshake timeout",
    re.IGNORECASE,
)


def is_transient(output):
    return bool(TRANSIENT.search(output))


def backoff(attempt, base=5.0, cap=120.0, rng=random.random):
    """Full jitter: a uniform delay in [0, min(cap, base * 2**attempt)]."""
    return rng() * min(cap, base * (2 ** attempt))


def run_with_retries(run, attempts=3, base=5.0, cap=120.0, sleep=time.sleep, rng=random.random):
    """`run()` returns (returncode, stdout, stderr). Returns (returncode, attempts_used, stdout, stderr)."""
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    code, out, err = 1, "", ""
    for attempt in range(1, attempts + 1):
        code, out, err = run()
        if code == 0 or not is_transient(out + err) or attempt == attempts:
            return code, attempt, out, err
        sleep(backoff(attempt, base, cap, rng))
    return code, attempts, out, err


def main(argv):
    if "--" not in argv:
        raise SystemExit("usage: retry.py [--attempts N] [--base SECONDS] -- COMMAND ...")
    split = argv.index("--")
    options, command = argv[:split], argv[split + 1:]
    if not command:
        raise SystemExit("retry.py: no command given")
    attempts = int(options[options.index("--attempts") + 1]) if "--attempts" in options else 3
    base = float(options[options.index("--base") + 1]) if "--base" in options else 5.0

    def run():
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        return result.returncode, result.stdout, result.stderr

    code, used, out, err = run_with_retries(run, attempts=attempts, base=base)
    if code == 0:
        sys.stdout.write(out)
    else:
        kind = "transient" if is_transient(out + err) else "deterministic"
        print(f"Command failed after {used} attempt(s); failure class: {kind}.", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
