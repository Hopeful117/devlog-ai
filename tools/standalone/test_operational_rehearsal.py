"""Level 2 operational rehearsal on disposable local resources.

Runs the real PostgreSQL image pinned in infrastructure.json, the password
authentication helper used by the migration, the historical operation journal
through the real migration CLI, and host-port classification against real
listeners. Each scenario uses a random container name and a temporary root that
Python removes. The Docker-backed scenarios are skipped only when Docker is
unavailable. Backup/restore and the Keycloak export/import round trip are not
covered here.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
import uuid

import historical_migration as migration

HERE = Path(__file__).resolve().parent
MIGRATION_CLI = HERE / "historical_migration.py"


def pinned_postgres_image() -> str:
    text = (HERE / "infrastructure.json").read_text(encoding="utf-8")
    match = re.search(r'"image": "(pgvector/pgvector:pg17@sha256:[0-9a-f]{64})"', text)
    if match is None:
        raise AssertionError("infrastructure.json no longer pins the PostgreSQL image")
    return match.group(1)


def docker_available() -> bool:
    try:
        return subprocess.run(["docker", "info"], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=60,
                              check=False).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


class PostgresRehearsalTest(unittest.TestCase):
    """Password authentication against the release image's HBA layout."""

    @classmethod
    def setUpClass(cls):
        if not docker_available():
            raise unittest.SkipTest("Docker is unavailable; live PostgreSQL rehearsal skipped")
        cls.image = pinned_postgres_image()
        cls.name = f"devlog-rehearsal-pg-{uuid.uuid4().hex[:12]}"
        cls.password = secrets.token_hex(32)

    def setUp(self):
        subprocess.run(["docker", "rm", "-f", self.name], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=False)
        run = subprocess.run(
            ["docker", "run", "-d", "--name", self.name, "-e",
             f"POSTGRES_PASSWORD={self.password}", self.image],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300, check=False,
        )
        if run.returncode:
            raise AssertionError(f"rehearsal PostgreSQL container did not start: {run.stderr!r}")
        deadline = time.monotonic() + 180
        while True:
            ready = subprocess.run(
                ["docker", "exec", self.name, "bash", "-c",
                 'pg_isready -h "$(hostname -i | tr " " "\\n" | grep -v "^127[.]" | grep -v ":" | head -n 1)" -U postgres'],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=False,
            )
            if ready.returncode == 0:
                break
            if time.monotonic() > deadline:
                raise AssertionError("rehearsal PostgreSQL did not become ready")
            time.sleep(1)

    def tearDown(self):
        subprocess.run(["docker", "rm", "-f", self.name], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=False)

    def run_password_psql(self, password: str, sql: str):
        script = migration._password_psql_script("postgres")
        return subprocess.run(
            ["docker", "exec", "-i", self.name, "bash", "-ec", script],
            input=(password + "\n" + sql).encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, check=False,
        )

    def test_correct_password_is_accepted_on_non_loopback_address(self):
        result = self.run_password_psql(self.password, "select 1;\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.decode("utf-8").strip(), "1")

    def test_incorrect_password_is_rejected_on_non_loopback_address(self):
        result = self.run_password_psql("not-the-password-" + secrets.token_hex(8), "select 1;\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotEqual(result.stdout.decode("utf-8").strip(), "1")

    def test_loopback_trust_residual_is_real(self):
        # Documents why the migration never uses a loopback check as password proof.
        result = subprocess.run(
            ["docker", "exec", "-e", "PGPASSWORD=wrong-" + secrets.token_hex(8), self.name,
             "psql", "-X", "-h", "127.0.0.1", "-U", "postgres", "-d", "postgres", "-Atq",
             "-c", "select 1"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class JournalRehearsalTest(unittest.TestCase):
    """Interrupted operation handling through the real migration CLI."""

    def make_root(self, temporary: str) -> Path:
        root = Path(temporary)
        (root / ".project").write_text("devlog-0123456789abcdef\n", encoding="utf-8")
        return root

    def test_interrupted_operation_is_reported_and_not_resolved(self):
        with tempfile.TemporaryDirectory(prefix="devlog-rehearsal-journal-") as temporary:
            root = self.make_root(temporary)
            record = migration.new_operation_record(
                root, digest("source-fingerprint"), str(uuid.uuid4()), digest("target-manifest"))
            for stage in migration.OPERATION_STAGES[1:migration.OPERATION_STAGES.index("BACKUP_VERIFIED") + 1]:
                migration.advance_operation_record(root, record, stage)
            migration.mark_operation_uncertain(root, record, "INTERRUPTED")

            cli = subprocess.run(
                ["python3", "-I", str(MIGRATION_CLI), "inspect-operation", "--target", str(root)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, check=False,
                cwd=str(root),
            )
            self.assertEqual(cli.returncode, 0, cli.stderr)
            report = json.loads(cli.stdout.decode("utf-8"))
            self.assertEqual(report["result"], "OPERATOR_RECONCILIATION_REQUIRED")
            self.assertEqual(report["outcome"], "INTERRUPTED")
            self.assertEqual(report["lastProvenStage"], "BACKUP_VERIFIED")
            self.assertFalse(report["mutated"])
            self.assertFalse(report["retryOrRollbackAuthorized"])

            # A new operation must not start over an unresolved one.
            with self.assertRaises(migration.MigrationBlocked):
                migration.new_operation_record(
                    root, digest("source-fingerprint"), str(uuid.uuid4()), digest("target-manifest"))

    def test_unresolved_migration_boundary_is_marked_unknown(self):
        with tempfile.TemporaryDirectory(prefix="devlog-rehearsal-boundary-") as temporary:
            root = self.make_root(temporary)
            record = migration.new_operation_record(
                root, digest("source-fingerprint"), str(uuid.uuid4()), digest("target-manifest"))
            last = migration.OPERATION_STAGES.index("KEYCLOAK_IMPORT_POSSIBLE")
            for stage in migration.OPERATION_STAGES[1:last + 1]:
                migration.advance_operation_record(root, record, stage)
            migration.mark_operation_uncertain(root, record, "UNKNOWN")
            self.assertEqual(migration.read_operation_record(root)["outcome"], "UNKNOWN")
            self.assertEqual(migration.inspect_operation(root)["result"],
                             "OPERATOR_RECONCILIATION_REQUIRED")


class HostPortRehearsalTest(unittest.TestCase):
    """Host port classification against real loopback listeners."""

    def test_listener_is_blocking_and_released_port_is_free(self):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            port = listener.getsockname()[1]
            listening = migration.listening_tcp_ports()
            self.assertIn(port, listening)
            blocked = migration.classify_host_port_overlap({"FRONTEND_PORT": port}, set(), listening)
            self.assertEqual(blocked["result"], "HOST_PORTS_BLOCKED")
            reused = migration.classify_host_port_overlap({"FRONTEND_PORT": port}, {port}, listening)
            self.assertEqual(reused["entries"][0]["state"], "SEQUENTIAL_SOURCE_REUSE")
            self.assertEqual(reused["result"], "HOST_PORTS_AVAILABLE")
        finally:
            listener.close()
        released = migration.listening_tcp_ports()
        self.assertNotIn(port, released)
        free = migration.classify_host_port_overlap({"FRONTEND_PORT": port}, set(), released)
        self.assertEqual(free["entries"][0]["state"], "FREE")


if __name__ == "__main__":
    unittest.main()
