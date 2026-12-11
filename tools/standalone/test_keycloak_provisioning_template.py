"""Keycloak database provisioning must not copy template1.

A restored historical cluster can record a collation version for template1 that
the target operating system does not provide. PostgreSQL then refuses
CREATE DATABASE from the default template. The provisioning therefore names
template0 explicitly.

The unit test checks the statement sent to PostgreSQL. The gated test reproduces
the refusal on a disposable PostgreSQL built from the pinned target image digest,
using the same locale and a fabricated stale template1 record. It never touches a
real installation.
"""

import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import historical_migration as migration

PINNED_IMAGE = "pgvector/pgvector@sha256:0a547a6067fdea4eec4cfb0887c4ddae2e91b1932cecc071541c14ee318312ce"
HEX_SECRET = "ab" * 32


def _docker(*args, check=True, input_bytes=None):
    return subprocess.run(["docker", *args], input=input_bytes, capture_output=True,
                          timeout=120, check=check)


HEALTHY_INVENTORY = b"devlog_ai|f|2.36|2.36\npostgres|f|2.41|2.36\ntemplate1|t|2.41|2.36\n"


class ProvisioningStatementTest(unittest.TestCase):
    def _run_provisioning(self, create_returncode=0, inventory=HEALTHY_INVENTORY,
                          collatable_indexes=b"0\n"):
        self.statements = []

        def fake_run(argv, input=None, stdout=None, stderr=None, timeout=None, check=False):
            payload = input or b""
            self.statements.append(payload)
            if b"rolsuper" in payload:
                return subprocess.CompletedProcess(argv, 0, stdout=b"true\n", stderr=b"")
            if b"FROM pg_database WHERE datname='keycloak';" in payload:
                return subprocess.CompletedProcess(argv, 0, stdout=b"0\n", stderr=b"")
            if b"datcollversion" in payload:
                return subprocess.CompletedProcess(argv, 0, stdout=inventory, stderr=b"")
            if b"amname" in payload:
                return subprocess.CompletedProcess(argv, 0, stdout=collatable_indexes, stderr=b"")
            if b"CREATE DATABASE" in payload:
                return subprocess.CompletedProcess(argv, create_returncode, stdout=b"", stderr=b"")
            if b"count(*)" in payload:
                return subprocess.CompletedProcess(argv, 0, stdout=b"1\n", stderr=b"")
            return subprocess.CompletedProcess(argv, 0, stdout=b"", stderr=b"")

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with mock.patch.object(migration, "_read_installation_secret", return_value=HEX_SECRET), \
                    mock.patch.object(migration.subprocess, "run", side_effect=fake_run):
                migration._provision_target_keycloak_database(root, "container", "devlog", "pw")
        return self.statements

    def test_keycloak_database_is_created_from_template0(self):
        statements = self._run_provisioning()
        # The first line sent on stdin is the password; the statement follows it.
        create = [s.split(b"\n", 1)[1] for s in statements if b"CREATE DATABASE" in s]
        self.assertEqual(create, [b"CREATE DATABASE keycloak OWNER keycloak TEMPLATE template0;\n"])
        self.assertNotIn(b"TEMPLATE template1", b"".join(statements))

    def test_refused_creation_still_blocks_without_echoing_database_output(self):
        with self.assertRaises(migration.MigrationBlocked) as context:
            self._run_provisioning(create_returncode=1)
        self.assertEqual(str(context.exception), "target Keycloak database provisioning failed")

    def test_stale_record_without_collatable_indexes_does_not_block(self):
        # Matches the historical cluster: postgres and template1 record 2.41,
        # the OS provides 2.36, and postgres holds no collation-dependent keys.
        statements = self._run_provisioning()
        self.assertTrue(any(b"TEMPLATE template0" in s for s in statements))

    def test_stale_record_with_collatable_indexes_blocks_before_creation(self):
        with self.assertRaises(migration.MigrationBlocked) as context:
            self._run_provisioning(inventory=b"devlog_ai|f|2.41|2.36\ntemplate1|t|2.41|2.36\n",
                                   collatable_indexes=b"25\n")
        self.assertIn("devlog_ai", str(context.exception))
        self.assertFalse(any(b"CREATE DATABASE" in s for s in self.statements))


class CollationInventoryTest(unittest.TestCase):
    def test_healthy_and_template_only_inventories_pass(self):
        self.assertEqual(migration.collation_version_mismatches(
            "devlog_ai|f|2.36|2.36\ntemplate0|t||2.36\ntemplate1|t|2.41|2.36\n"), [])

    def test_user_database_mismatch_is_reported_by_name(self):
        self.assertEqual(migration.collation_version_mismatches(
            "a|f|2.36|2.36\nb|f|2.41|2.36\nc|f|2.41|2.41\n"), ["b"])

    def test_missing_recorded_version_is_not_a_mismatch(self):
        self.assertEqual(migration.collation_version_mismatches("c|f||2.36\n"), [])

    def test_malformed_inventory_blocks(self):
        with self.assertRaises(migration.MigrationBlocked):
            migration.collation_version_mismatches("devlog_ai|2.36|2.36\n")


def _docker_available() -> bool:
    try:
        _docker("version", "--format", "{{.Server.Version}}")
        _docker("image", "inspect", PINNED_IMAGE)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


@unittest.skipUnless(_docker_available(), "docker and the pinned target image are required")
class DisposableCollationReproductionTest(unittest.TestCase):
    """Reproduces the production refusal and proves the template0 statement avoids it."""

    def setUp(self):
        self.name = f"devlog-collation-fixture-{int(time.time())}"
        _docker("run", "-d", "--name", self.name, "--pull", "never",
                "-e", "POSTGRES_HOST_AUTH_METHOD=trust", PINNED_IMAGE)
        for _ in range(60):
            if _docker("exec", self.name, "pg_isready", "-U", "postgres", check=False).returncode == 0:
                break
            time.sleep(1)

    def tearDown(self):
        _docker("rm", "-f", self.name, check=False)

    def _sql(self, statement: str) -> subprocess.CompletedProcess:
        return _docker("exec", "-i", self.name, "psql", "-U", "postgres", "-d", "postgres",
                       "-Atq", "-v", "ON_ERROR_STOP=1", check=False,
                       input_bytes=statement.encode("ascii"))

    def test_default_template_is_refused_and_template0_succeeds(self):
        self.assertEqual(self._sql("CREATE ROLE keycloak LOGIN;\n").returncode, 0)
        # Disposable fixture only: record a collation version the OS does not provide.
        self.assertEqual(self._sql(
            "SET allow_system_table_mods=on; "
            "UPDATE pg_database SET datcollversion='2.41' WHERE datname='template1';\n"
        ).returncode, 0)

        refused = self._sql("CREATE DATABASE keycloak OWNER keycloak;\n")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn(b"collation version mismatch", refused.stderr)

        created = self._sql("CREATE DATABASE keycloak OWNER keycloak TEMPLATE template0;\n")
        self.assertEqual(created.returncode, 0, created.stderr)
        encoding = self._sql(
            "SELECT pg_encoding_to_char(encoding) || ' ' || datcollate FROM pg_database "
            "WHERE datname='keycloak';\n")
        self.assertEqual(encoding.stdout.strip(), b"UTF8 en_US.utf8")


if __name__ == "__main__":
    unittest.main()
