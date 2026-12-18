"""Scoped cleanup for short-lived Docker-backed PostgreSQL test fixtures."""

from __future__ import annotations

import atexit
import json
import signal
import threading
import warnings


_ACTIVE_FIXTURES: dict[tuple[int, str], tuple] = {}
_INSPECT_FORMAT = "{{json .Config.Labels}}\t{{.Config.Image}}\t{{json .Mounts}}\t{{.Id}}"
_ORIGINAL_SIGTERM = None


def _handle_sigterm(signum, _frame) -> None:
    # Raising SystemExit enters Python's normal atexit path for scoped fixtures.
    raise SystemExit(128 + signum)


def _install_sigterm_handler() -> None:
    global _ORIGINAL_SIGTERM
    if threading.current_thread() is threading.main_thread() and _ORIGINAL_SIGTERM is None:
        _ORIGINAL_SIGTERM = signal.getsignal(signal.SIGTERM)
        signal.signal(signal.SIGTERM, _handle_sigterm)


def _restore_sigterm_handler_if_idle() -> None:
    global _ORIGINAL_SIGTERM
    if not _ACTIVE_FIXTURES and _ORIGINAL_SIGTERM is not None:
        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, _ORIGINAL_SIGTERM)
            _ORIGINAL_SIGTERM = None


def _text(value) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value or ""


def _missing_object(result) -> bool:
    message = _text(getattr(result, "stderr", "")) + _text(getattr(result, "stdout", ""))
    message = message.casefold()
    return any(marker in message for marker in ("no such object", "no such container", "no such volume", "not found"))


def _inspect(docker, *args):
    result = docker(*args, check=False)
    if result.returncode:
        if _missing_object(result):
            return None
        raise RuntimeError(f"Could not inspect owned Docker fixture: {_text(result.stderr)[-300:]}")
    return result


def cleanup_owned_postgres_fixture(docker, *, name: str, fixture: str, run_id: str, image: str) -> None:
    """Remove only this fixture's exact container and its own anonymous volume(s)."""
    result = _inspect(docker, "inspect", "--format", _INSPECT_FORMAT, name)
    if result is None:
        _ACTIVE_FIXTURES.pop((id(docker), name), None)
        _restore_sigterm_handler_if_idle()
        return

    fields = _text(result.stdout).strip().split("\t", 3)
    if len(fields) != 4:
        raise RuntimeError(f"Refusing cleanup: malformed inspect result for fixture {name}")
    try:
        labels, image_name, mounts, container_id = (
            json.loads(fields[0]), fields[1], json.loads(fields[2]), fields[3]
        )
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"Refusing cleanup: malformed ownership metadata for fixture {name}") from exc

    if labels.get("devlog.test.fixture") != fixture or labels.get("devlog.test.run") != run_id:
        raise RuntimeError(f"Refusing cleanup: fixture ownership labels do not match {name}")
    if image_name != image:
        raise RuntimeError(f"Refusing cleanup: image does not match the owned fixture {name}")

    anonymous_volumes = []
    for mount in mounts:
        if mount.get("Type") != "volume":
            raise RuntimeError(f"Refusing cleanup: unexpected non-volume mount on {name}")
        volume_name = mount.get("Name")
        volume_result = _inspect(docker, "volume", "inspect", "--format",
                                 "{{.Driver}}\t{{json .Labels}}", volume_name)
        if volume_result is None:
            continue
        volume_fields = _text(volume_result.stdout).strip().split("\t", 1)
        if len(volume_fields) != 2:
            raise RuntimeError(f"Refusing cleanup: malformed volume metadata for {name}")
        try:
            volume_labels = json.loads(volume_fields[1])
        except (TypeError, ValueError) as exc:
            raise RuntimeError(f"Refusing cleanup: malformed volume labels for {name}") from exc
        if volume_fields[0] != "local" or "com.docker.volume.anonymous" not in (volume_labels or {}):
            raise RuntimeError(f"Refusing cleanup: {name} has a non-anonymous or non-local volume")

        references = _inspect(docker, "ps", "-aq", "--filter", f"volume={volume_name}")
        if references is None:
            raise RuntimeError(f"Refusing cleanup: could not verify volume references for {name}")
        reference_ids = _text(references.stdout).split()
        if len(reference_ids) != 1 or not container_id.startswith(reference_ids[0]):
            raise RuntimeError(f"Refusing cleanup: volume {volume_name} is shared or referenced elsewhere")
        anonymous_volumes.append(volume_name)

    if not anonymous_volumes:
        raise RuntimeError(f"Refusing cleanup: PostgreSQL fixture {name} has no owned anonymous volume")
    removed = docker("rm", "-f", "-v", container_id, check=False)
    if removed.returncode and not _missing_object(removed):
        raise RuntimeError(f"Could not remove owned fixture {name}: {_text(removed.stderr)[-300:]}")

    for volume_name in anonymous_volumes:
        remaining = _inspect(docker, "volume", "inspect", volume_name)
        if remaining is not None:
            raise RuntimeError(f"Owned anonymous fixture volume remains after cleanup: {volume_name}")
    _ACTIVE_FIXTURES.pop((id(docker), name), None)
    _restore_sigterm_handler_if_idle()


def _cleanup_at_interpreter_exit() -> None:
    """Best-effort cleanup of this process's exact registered fixture identities."""
    for docker, name, fixture, run_id, image in list(_ACTIVE_FIXTURES.values()):
        try:
            cleanup_owned_postgres_fixture(
                docker, name=name, fixture=fixture, run_id=run_id, image=image
            )
        except Exception as exc:  # Never hide interpreter shutdown behind a cleanup error.
            warnings.warn(f"Could not clean owned test fixture {name}: {exc}", RuntimeWarning)


atexit.register(_cleanup_at_interpreter_exit)


def start_postgres_fixture(
    test_case,
    docker,
    *,
    name: str,
    fixture: str,
    image: str,
    run_args: tuple[str, ...] | list[str],
    wait_ready,
) -> str:
    """Register exact cleanup before creating a PostgreSQL container, then start and await it."""
    run_id = name
    cleanup_args = {
        "name": name,
        "fixture": fixture,
        "run_id": run_id,
        "image": image,
    }
    test_case.addCleanup(cleanup_owned_postgres_fixture, docker, **cleanup_args)
    _ACTIVE_FIXTURES[(id(docker), name)] = (docker, name, fixture, run_id, image)
    _install_sigterm_handler()

    result = docker(
        "run", "-d", "--name", name,
        "--label", f"devlog.test.fixture={fixture}",
        "--label", f"devlog.test.run={run_id}",
        *run_args, image,
    )
    if result.returncode:
        raise RuntimeError(f"PostgreSQL fixture container did not start: {_text(result.stderr)[-300:]}")
    wait_ready(name)
    return name
