"""Verify the installed AI Engine can start and serve its health endpoint."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import Request, urlopen


def main() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    env = os.environ.copy()
    env["LOG_LEVEL"] = "DEBUG"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    output = ""
    try:
        deadline = time.monotonic() + 30
        last_error: Exception | None = None
        while time.monotonic() < deadline:
            if process.poll() is not None:
                break
            try:
                request = Request(
                    f"http://127.0.0.1:{port}/health",
                    headers={"X-Correlation-ID": "runtime-smoke"},
                )
                with urlopen(request, timeout=1) as response:
                    body = json.loads(response.read())
                    if (
                        response.status != 200
                        or body != {"status": "healthy"}
                        or response.headers.get("X-Correlation-ID") != "runtime-smoke"
                    ):
                        raise RuntimeError("AI Engine health response was invalid")
                break
            except (OSError, URLError) as exc:
                last_error = exc
                time.sleep(0.2)
        else:
            raise RuntimeError(f"AI Engine did not become ready: {last_error}")
        if process.poll() is not None:
            raise RuntimeError("AI Engine exited before serving its health endpoint")
    finally:
        if process.poll() is None:
            process.terminate()
        try:
            output, _ = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            output, _ = process.communicate()

    if "TypeError: get_logger()" in output:
        raise RuntimeError(f"OpenTelemetry logger compatibility failure:\n{output}")
    if '"logger": "app.http"' not in output or '"path": "/health"' not in output:
        raise RuntimeError(f"HTTP request logging was not observed:\n{output}")


if __name__ == "__main__":
    main()
