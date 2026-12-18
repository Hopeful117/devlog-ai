"""Focused lifecycle tests for owned Docker-backed PostgreSQL fixtures."""

from __future__ import annotations

import json
import subprocess
import unittest
from unittest import mock

from docker_fixture_lifecycle import cleanup_owned_postgres_fixture, start_postgres_fixture


IMAGE = "pgvector/pgvector:pg17"
FIXTURE = "test.fixture"
NAME = "ops6-ident-test-run"
VOLUME = "a" * 64


class FixtureDocker:
    def __init__(self, *, container=True, owned=True, anonymous=True, references=1,
                 run_returncode=0):
        self.container = container
        self.owned = owned
        self.anonymous = anonymous
        self.references = references
        self.run_returncode = run_returncode
        self.calls = []
        self.removed = False

    def __call__(self, *args, check=True, **kwargs):
        self.calls.append(args)
        stdout = b""
        stderr = b""
        returncode = 0
        if args[:2] == ("run", "-d"):
            returncode = self.run_returncode
        elif args[:2] == ("inspect", "--format"):
            if not self.container:
                returncode, stderr = 1, f"Error: No such object: {args[-1]}".encode()
            else:
                labels = {
                    "devlog.test.fixture": FIXTURE if self.owned else "other.fixture",
                    "devlog.test.run": NAME,
                }
                mounts = [{
                    "Type": "volume",
                    "Name": VOLUME,
                    "Destination": "/var/lib/postgresql/data",
                }]
                stdout = (
                    json.dumps(labels) + "\t" + IMAGE + "\t" + json.dumps(mounts) +
                    "\t" + "b" * 64
                ).encode()
        elif args[:2] == ("volume", "inspect"):
            if self.removed:
                returncode, stderr = 1, f"Error: No such object: {args[-1]}".encode()
            else:
                labels = {"com.docker.volume.anonymous": ""} if self.anonymous else {}
                stdout = ("local\t" + json.dumps(labels)).encode()
        elif args[:2] == ("ps", "-aq"):
            stdout = ("b" * 12 + "\n").encode() * self.references
        elif args[:3] == ("rm", "-f", "-v"):
            self.container = False
            self.removed = True
        return subprocess.CompletedProcess(args, returncode, stdout, stderr)


class DummyCase:
    def __init__(self):
        self.cleanups = []

    def addCleanup(self, function, *args, **kwargs):
        self.cleanups.append((function, args, kwargs))

    def doCleanups(self):
        while self.cleanups:
            function, args, kwargs = self.cleanups.pop()
            function(*args, **kwargs)


def start(case, docker, wait_ready=lambda _name: None):
    return start_postgres_fixture(
        case, docker, name=NAME, fixture=FIXTURE, image=IMAGE,
        run_args=("-e", "POSTGRES_PASSWORD=test-only"), wait_ready=wait_ready,
    )


class DockerFixtureLifecycleTests(unittest.TestCase):
    def test_successful_fixture_registers_before_run_and_removes_anonymous_volume(self):
        case, docker = DummyCase(), FixtureDocker()
        start(case, docker)
        self.assertEqual(docker.calls[0][0:2], ("run", "-d"))
        self.assertEqual(len(case.cleanups), 1)
        case.doCleanups()
        self.assertIn(("rm", "-f", "-v", "b" * 64), docker.calls)
        self.assertTrue(docker.removed)

    def test_assertion_failure_still_runs_registered_cleanup(self):
        docker = FixtureDocker()
        case = DummyCase()
        start(case, docker)
        try:
            raise AssertionError("representative failed assertion")
        except AssertionError:
            case.doCleanups()
        self.assertTrue(docker.removed)

    def test_readiness_timeout_runs_registered_cleanup(self):
        case, docker = DummyCase(), FixtureDocker()
        with self.assertRaisesRegex(TimeoutError, "not ready"):
            start(case, docker, lambda _name: (_ for _ in ()).throw(TimeoutError("not ready")))
        case.doCleanups()
        self.assertTrue(docker.removed)

    def test_setup_failure_after_start_runs_registered_cleanup(self):
        case, docker = DummyCase(), FixtureDocker()
        start(case, docker)
        with self.assertRaisesRegex(RuntimeError, "setup failed"):
            raise RuntimeError("setup failed")
        case.doCleanups()
        self.assertTrue(docker.removed)

    def test_partial_container_creation_failure_cleans_exact_fixture_identity(self):
        case, docker = DummyCase(), FixtureDocker(run_returncode=1)
        with self.assertRaisesRegex(RuntimeError, "did not start"):
            start(case, docker)
        case.doCleanups()
        self.assertIn(("inspect", "--format", mock.ANY, NAME), docker.calls)
        self.assertTrue(docker.removed)

    def test_cleanup_is_idempotent_when_fixture_is_already_absent(self):
        docker = FixtureDocker(container=False)
        cleanup_owned_postgres_fixture(docker, name=NAME, fixture=FIXTURE, run_id=NAME, image=IMAGE)
        cleanup_owned_postgres_fixture(docker, name=NAME, fixture=FIXTURE, run_id=NAME, image=IMAGE)
        self.assertFalse(any(call[:3] == ("rm", "-f", "-v") for call in docker.calls))

    def test_cleanup_refuses_unrelated_or_protected_container(self):
        docker = FixtureDocker(owned=False)
        with self.assertRaisesRegex(RuntimeError, "ownership labels"):
            cleanup_owned_postgres_fixture(docker, name=NAME, fixture=FIXTURE, run_id=NAME, image=IMAGE)
        self.assertFalse(any(call[:3] == ("rm", "-f", "-v") for call in docker.calls))

    def test_cleanup_refuses_named_volume(self):
        docker = FixtureDocker(anonymous=False)
        with self.assertRaisesRegex(RuntimeError, "non-anonymous"):
            cleanup_owned_postgres_fixture(docker, name=NAME, fixture=FIXTURE, run_id=NAME, image=IMAGE)
        self.assertFalse(any(call[:3] == ("rm", "-f", "-v") for call in docker.calls))

    def test_cleanup_refuses_shared_volume(self):
        docker = FixtureDocker(references=2)
        with self.assertRaisesRegex(RuntimeError, "shared or referenced"):
            cleanup_owned_postgres_fixture(docker, name=NAME, fixture=FIXTURE, run_id=NAME, image=IMAGE)
        self.assertFalse(any(call[:3] == ("rm", "-f", "-v") for call in docker.calls))


@unittest.skipUnless(
    subprocess.run(["docker", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   check=False).returncode == 0
    and subprocess.run(["docker", "image", "inspect", IMAGE], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=False).returncode == 0,
    "local Docker daemon and PostgreSQL image are required",
)
class DockerFixtureCleanupIntegrationTest(unittest.TestCase):
    def _docker(self, *args, check=True):
        result = subprocess.run(["docker", *args], capture_output=True, timeout=120, check=False)
        if check and result.returncode:
            raise RuntimeError(result.stderr.decode("utf-8", "replace")[-300:])
        return result

    def _wait_ready(self, name):
        for _ in range(60):
            result = self._docker("exec", name, "pg_isready", "-U", "postgres", check=False)
            if result.returncode == 0:
                return
        raise TimeoutError("local PostgreSQL fixture did not become ready")

    def test_real_anonymous_volume_is_removed_after_success(self):
        name = f"devlog-fixture-cleanup-{NAME}-success"
        case = DummyCase()
        start_postgres_fixture(
            case, self._docker, name=name, fixture=FIXTURE, image=IMAGE,
            run_args=("-e", "POSTGRES_PASSWORD=test-only"), wait_ready=self._wait_ready,
        )
        inspect = self._docker("inspect", "--format", "{{json .Mounts}}", name)
        mounts = json.loads(inspect.stdout.decode())
        volumes = [m["Name"] for m in mounts if m["Type"] == "volume"]
        self.assertEqual(len(volumes), 1)
        self._docker("volume", "inspect", *volumes)
        markers = self._docker(
            "exec", name, "sh", "-ec",
            'for marker in PG_VERSION base global pg_wal pg_tblspc; do '
            'test -e "/var/lib/postgresql/data/$marker" && printf "%s=present\\n" "$marker"; done',
        ).stdout.decode().splitlines()
        self.assertEqual(markers, [
            "PG_VERSION=present", "base=present", "global=present",
            "pg_wal=present", "pg_tblspc=present",
        ])
        case.doCleanups()
        self.assertNotEqual(self._docker("inspect", name, check=False).returncode, 0)
        self.assertNotEqual(self._docker("volume", "inspect", *volumes, check=False).returncode, 0)

    def test_real_readiness_failure_cleans_before_propagating(self):
        name = f"devlog-fixture-cleanup-failed-{NAME}"
        case = DummyCase()
        with self.assertRaisesRegex(TimeoutError, "injected readiness failure"):
            start_postgres_fixture(
                case, self._docker, name=name, fixture=FIXTURE, image=IMAGE,
                run_args=("-e", "POSTGRES_PASSWORD=test-only"),
                wait_ready=lambda _n: (_ for _ in ()).throw(TimeoutError("injected readiness failure")),
            )
        # Docker anonymous names are not prefixed; capture the exact mount identity from
        # the surviving fixture container registered before the injected readiness error.
        mounts = json.loads(self._docker("inspect", "--format", "{{json .Mounts}}", name).stdout.decode())
        fixture_volumes = [m["Name"] for m in mounts if m["Type"] == "volume"]
        for cleanup, args, kwargs in case.cleanups:
            cleanup(*args, **kwargs)
        case.cleanups.clear()
        self.assertNotEqual(self._docker("inspect", name, check=False).returncode, 0)
        self.assertEqual(len(fixture_volumes), 1)
        self.assertNotEqual(
            self._docker("volume", "inspect", *fixture_volumes, check=False).returncode, 0
        )


if __name__ == "__main__":
    unittest.main()
