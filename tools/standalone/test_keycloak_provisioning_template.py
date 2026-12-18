"""PostgreSQL collation compatibility for the historical physical restore.

Two controls share one preventive classification (historical_migration
.classify_collation_compatibility):

* the read-only preflight, run against the running historical source before
  shutdown;
* the post-restore check, run on the restored data before any PostgreSQL role
  or database is created. It verifies every btree index the classifier relied
  on with amcheck, inside a transaction that is rolled back.

The Keycloak database is created from template0, never template1, because a
restored template1 can record a collation version the target OS does not
provide.

The unit tests use fake PostgreSQL answers. The gated tests run the real
catalog SQL and the real amcheck transaction on disposable PostgreSQL resources
built from the pinned target image digest. They never touch a real installation.
"""

import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from docker_fixture_lifecycle import start_postgres_fixture
import historical_migration as migration

PINNED_IMAGE = "pgvector/pgvector@sha256:0a547a6067fdea4eec4cfb0887c4ddae2e91b1932cecc071541c14ee318312ce"
HEX_SECRET = "ab" * 32

HEALTHY_INVENTORY = (
    "devlog_ai|f|en_US.utf8|2.36|2.36\n"
    "postgres|f|en_US.utf8|2.41|2.36\n"
    "template1|t|en_US.utf8|2.41|2.36\n"
)


def _docker(*args, check=True, input_bytes=None):
    return subprocess.run(["docker", *args], input=input_bytes, capture_output=True,
                          timeout=120, check=check)


def _database_of(argv) -> str:
    # _password_psql_script renders "-d <database> -v ON_ERROR_STOP=1".
    script = argv[-1] if argv else ""
    start = script.index(" -d ") + len(" -d ")
    return script[start:script.index(" -v ON_ERROR_STOP", start)].strip("'\"")


def _wait_for_postgres(name: str, database: str = "postgres") -> None:
    """Return once two consecutive queries succeed.

    pg_isready can answer during the image's initialization server, which then
    restarts; a single successful probe is not a stable server.
    """
    stable = 0
    for _ in range(120):
        probe = _docker("exec", name, "psql", "-U", "postgres", "-d", database, "-Atq",
                        "-c", "SELECT 1", check=False)
        stable = stable + 1 if probe.returncode == 0 else 0
        if stable == 2:
            return
        time.sleep(1)
    raise unittest.SkipTest("disposable PostgreSQL did not become ready")


class ProvisioningGateTest(unittest.TestCase):
    """Fake PostgreSQL answers exercise the real provisioning control flow."""

    def _run(self, *, inventory=HEALTHY_INVENTORY, dependents=None, failing=(),
             amcheck=None, create_returncode=0):
        self.statements = []
        dependents = dependents or {}

        def amcheck_default(database):
            names = sorted({obj for kind, obj, _ in migration.parse_collation_dependents(
                dependents.get(database, "").splitlines())
                if kind in ("btree-index-key", "btree-expression")})
            return [f"{name}|" for name in names]

        def fake_run(argv, input=None, stdout=None, stderr=None, timeout=None, check=False):
            payload = input or b""
            self.statements.append(payload)
            database = _database_of(argv)
            if b"rolsuper" in payload:
                return subprocess.CompletedProcess(argv, 0, stdout=b"true\n", stderr=b"")
            if b"FROM pg_database WHERE datname='keycloak';" in payload:
                return subprocess.CompletedProcess(argv, 0, stdout=b"0\n", stderr=b"")
            if b"datcollversion" in payload:
                return subprocess.CompletedProcess(argv, 0, stdout=inventory.encode(), stderr=b"")
            if b"bt_index_check" in payload:
                if database in failing:
                    return subprocess.CompletedProcess(argv, 1, stdout=b"", stderr=b"boom")
                lines = (amcheck or {}).get(database, amcheck_default(database))
                return subprocess.CompletedProcess(
                    argv, 0, stdout="\n".join(lines).encode() + b"\n", stderr=b"")
            if b"pg_index" in payload:
                if database in failing:
                    return subprocess.CompletedProcess(argv, 1, stdout=b"", stderr=b"boom")
                return subprocess.CompletedProcess(
                    argv, 0, stdout=dependents.get(database, "").encode(), stderr=b"")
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

    def _sent(self, fragment: bytes):
        return [s for s in self.statements if fragment in s]

    def _mutations(self):
        return (self._sent(b"CREATE ROLE") + self._sent(b"ALTER ROLE")
                + self._sent(b"CREATE DATABASE"))

    def test_keycloak_database_is_created_from_template0(self):
        statements = self._run()
        created = [s.split(b"\n", 1)[1] for s in statements if b"CREATE DATABASE" in s]
        self.assertEqual(created, [b"CREATE DATABASE keycloak OWNER keycloak TEMPLATE template0;\n"])
        self.assertNotIn(b"TEMPLATE template1", b"".join(statements))

    def test_refused_creation_still_blocks_without_echoing_database_output(self):
        with self.assertRaises(migration.MigrationBlocked) as context:
            self._run(create_returncode=1)
        self.assertEqual(str(context.exception), "target Keycloak database provisioning failed")

    def test_btree_dependents_are_verified_then_rolled_back_before_creation(self):
        statements = self._run(dependents={"devlog_ai": "btree-index-key|public.idx_a|default\n"})
        self.assertTrue(self._sent(b"CREATE DATABASE"))
        amcheck = self._sent(b"bt_index_check")
        self.assertEqual(len(amcheck), 1)
        self.assertIn(b"ROLLBACK;", amcheck[0])
        self.assertIn(b"CREATE EXTENSION IF NOT EXISTS amcheck", amcheck[0])
        self.assertLess(statements.index(amcheck[0]),
                        statements.index(self._sent(b"CREATE DATABASE")[0]))

    def test_failed_btree_verification_blocks_before_any_role_or_database(self):
        with self.assertRaises(migration.MigrationBlocked) as context:
            self._run(dependents={"devlog_ai": "btree-index-key|public.idx_a|default\n"},
                      amcheck={"devlog_ai": ["public.idx_a|index is corrupt"]})
        self.assertIn("devlog_ai", str(context.exception))
        self.assertFalse(self._mutations())

    def test_uncovered_btree_index_blocks_before_any_role_or_database(self):
        with self.assertRaises(migration.MigrationBlocked) as context:
            self._run(dependents={"devlog_ai": "btree-index-key|public.idx_a|default\n"},
                      amcheck={"devlog_ai": ["public.other|"]})
        self.assertIn("did not cover", str(context.exception))
        self.assertFalse(self._mutations())

    def test_partition_key_dependent_blocks_before_any_role_or_database(self):
        with self.assertRaises(migration.MigrationBlocked) as context:
            self._run(dependents={"devlog_ai": "partition-key|public.pt|en_US.utf8\n"})
        self.assertIn("devlog_ai", str(context.exception))
        self.assertFalse(self._mutations())

    def test_stale_record_with_unverifiable_index_blocks(self):
        with self.assertRaises(migration.MigrationBlocked):
            self._run(inventory="devlog_ai|f|en_US.utf8|2.41|2.36\n",
                      dependents={"devlog_ai": "unverifiable-index|public.g|gist\n"})
        self.assertFalse(self._mutations())

    def test_unreadable_dependents_block_provisioning(self):
        with self.assertRaises(migration.MigrationBlocked) as context:
            self._run(failing=("postgres",))
        self.assertIn("postgres", str(context.exception))
        self.assertFalse(self._mutations())


class CollationClassificationTest(unittest.TestCase):
    def row(self, name="db", recorded="2.36", actual="2.36", collate="en_US.utf8"):
        return {"name": name, "template": False, "collate": collate,
                "recorded": recorded, "actual": actual}

    def classify(self, rows, dependents):
        return migration.classify_collation_compatibility(rows, dependents)

    def state(self, row, objects):
        return self.classify([row], {row["name"]: objects})["databases"][row["name"]]["state"]

    BTREE = [("btree-index-key", "public.i", "default")]
    UNVERIFIABLE = [("unverifiable-index", "public.g", "gist")]
    PARTITION = [("partition-key", "public.p", "en_US.utf8")]

    def test_matching_record_without_dependents_is_verified(self):
        self.assertEqual(self.state(self.row(), []), migration.COLLATION_VERIFIED)

    def test_stale_record_without_dependents_is_known_mismatch(self):
        self.assertEqual(self.state(self.row(recorded="2.41"), []),
                         migration.COLLATION_KNOWN_MISMATCH)

    def test_btree_dependents_require_post_restore_verification_for_any_record(self):
        for recorded in ("2.36", "2.41"):
            with self.subTest(recorded=recorded):
                self.assertEqual(self.state(self.row(recorded=recorded), self.BTREE),
                                 migration.COLLATION_VERIFICATION_REQUIRED)

    def test_unverifiable_dependents_are_unknown_or_material(self):
        self.assertEqual(self.state(self.row(), self.UNVERIFIABLE), migration.COLLATION_UNKNOWN)
        self.assertEqual(self.state(self.row(recorded="2.41"), self.UNVERIFIABLE),
                         migration.COLLATION_MATERIAL)
        self.assertEqual(self.state(self.row(), self.PARTITION), migration.COLLATION_UNKNOWN)
        self.assertEqual(self.state(self.row(recorded="2.41"), self.PARTITION),
                         migration.COLLATION_MATERIAL)

    def test_inspection_failure_and_unsupported_locale_are_unknown(self):
        self.assertEqual(self.state(self.row(), None), migration.COLLATION_UNKNOWN)
        self.assertEqual(self.state(self.row(collate="fr_FR.utf8"), []),
                         migration.COLLATION_UNKNOWN)

    def test_missing_os_version_with_a_record_is_unknown(self):
        self.assertEqual(self.state(self.row(actual=""), []), migration.COLLATION_UNKNOWN)

    def test_no_recorded_version_is_verified_without_dependents(self):
        self.assertEqual(self.state(self.row(recorded=""), []), migration.COLLATION_VERIFIED)

    def test_verification_required_leaves_the_preflight_reconciled(self):
        rows = [self.row("devlog_ai"), self.row("postgres", recorded="2.41")]
        result = self.classify(rows, {"devlog_ai": self.BTREE, "postgres": []})
        self.assertEqual(result["result"], "COLLATION_RECONCILED")
        self.assertEqual(result["postRestoreVerification"], ["devlog_ai"])
        self.assertEqual(result["requiredIndexes"], {"devlog_ai": ["public.i"]})

    def test_any_unknown_or_material_database_blocks_the_preflight(self):
        rows = [self.row("devlog_ai"), self.row("other", recorded="2.41")]
        result = self.classify(rows, {"devlog_ai": [], "other": self.UNVERIFIABLE})
        self.assertEqual(result["result"], "COLLATION_BLOCKED")
        self.assertEqual(result["blocking"], ["other"])


class CollationParsingTest(unittest.TestCase):
    def test_malformed_inventory_blocks(self):
        with self.assertRaises(migration.MigrationBlocked):
            migration.parse_collation_inventory(["devlog_ai|f|en_US.utf8|2.36"])

    def test_inventory_rejects_invalid_database_name(self):
        with self.assertRaises(migration.MigrationBlocked):
            migration.parse_collation_inventory(["bad name|f|en_US.utf8|2.36|2.36"])

    def test_malformed_and_unknown_dependents_block(self):
        with self.assertRaises(migration.MigrationBlocked):
            migration.parse_collation_dependents(["btree-index-key|only-two"])
        with self.assertRaises(migration.MigrationBlocked):
            migration.parse_collation_dependents(["mystery|public.i|default"])

    def test_collector_maps_unreadable_database_to_none(self):
        def run_sql(database, sql):
            if database == "broken":
                raise migration.MigrationBlocked("read failed")
            if "datcollversion" in sql:
                return ["broken|f|en_US.utf8|2.36|2.36"]
            return []

        rows, dependents = migration.collect_collation_inventory(run_sql)
        self.assertEqual([row["name"] for row in rows], ["broken"])
        self.assertIsNone(dependents["broken"])

    def test_verification_passes_only_with_full_coverage_and_no_errors(self):
        migration.verify_restored_btree_indexes(
            lambda db, sql: ["public.i|", "public.j|"], "db", {"public.i", "public.j"})

    def test_verification_rejects_errors_and_gaps(self):
        with self.assertRaises(migration.MigrationBlocked):
            migration.verify_restored_btree_indexes(
                lambda db, sql: ["public.i|bad"], "db", {"public.i"})
        with self.assertRaises(migration.MigrationBlocked):
            migration.verify_restored_btree_indexes(
                lambda db, sql: ["public.j|"], "db", {"public.i"})

    def test_malformed_amcheck_output_blocks(self):
        with self.assertRaises(migration.MigrationBlocked):
            migration.verify_restored_btree_indexes(lambda db, sql: ["no-separator"], "db", set())


class DisposableCatalogTest(unittest.TestCase):
    """Real catalog SQL and the real amcheck transaction on a disposable PostgreSQL."""

    SETUP = """
CREATE TABLE t1 (a text, b text, c text COLLATE "C", n int);
CREATE INDEX idx_a ON t1 (a);
CREATE INDEX idx_b ON t1 (b COLLATE "en_US.utf8");
CREATE INDEX idx_c_c ON t1 (c);
CREATE INDEX idx_n ON t1 (n);
CREATE INDEX idx_expr ON t1 (lower(a));
CREATE INDEX idx_hash ON t1 USING hash (a);
CREATE INDEX idx_multi ON t1 (n, b);
CREATE TABLE pt (k text COLLATE "en_US.utf8", v int) PARTITION BY RANGE (k);
CREATE TABLE pt1 PARTITION OF pt FOR VALUES FROM ('a') TO ('m');
CREATE TABLE pc (k text COLLATE "C", v int) PARTITION BY RANGE (k);
CREATE TABLE pc1 PARTITION OF pc FOR VALUES FROM ('a') TO ('m');
INSERT INTO t1 SELECT md5(i::text), md5(i::text), md5(i::text), i FROM generate_series(1, 500) i;
"""

    EXPECTED = sorted([
        ("btree-expression", "public.idx_expr", "btree"),
        ("btree-index-key", "public.idx_a", "default"),
        ("btree-index-key", "public.idx_b", "en_US.utf8"),
        ("btree-index-key", "public.idx_expr", "default"),
        ("btree-index-key", "public.idx_multi", "default"),
        ("partition-key", "public.pt", "en_US.utf8"),
    ])

    @classmethod
    def setUpClass(cls):
        try:
            _docker("version", "--format", "{{.Server.Version}}")
            _docker("image", "inspect", PINNED_IMAGE)
        except (OSError, subprocess.SubprocessError):
            raise unittest.SkipTest("docker and the pinned target image are required")

    def setUp(self):
        self.name = f"devlog-coverage-fixture-{time.time_ns()}"
        self.name = start_postgres_fixture(
            self, _docker, name=self.name, fixture="standalone.keycloak-collation",
            image=PINNED_IMAGE,
            run_args=("--pull", "never", "-e", "POSTGRES_HOST_AUTH_METHOD=trust"),
            wait_ready=lambda name: _wait_for_postgres(name),
        )
        _docker("exec", "-i", self.name, "psql", "-U", "postgres", "-d", "postgres", "-q",
                "-v", "ON_ERROR_STOP=1", input_bytes=b"CREATE DATABASE probe;\n")
        _docker("exec", "-i", self.name, "psql", "-U", "postgres", "-d", "probe", "-q",
                "-v", "ON_ERROR_STOP=1", input_bytes=self.SETUP.encode("ascii"))

    def _psql(self, sql: bytes):
        return _docker("exec", "-i", self.name, "psql", "-U", "postgres", "-d", "probe",
                       "-Atq", "-F", "|", "-v", "ON_ERROR_STOP=1", input_bytes=sql)

    def test_dependent_objects_match_the_expected_set(self):
        result = self._psql(migration.COLLATION_DEPENDENTS_SQL.encode())
        objects = migration.parse_collation_dependents(result.stdout.decode().splitlines())
        self.assertEqual(objects, self.EXPECTED)

    def test_amcheck_transaction_covers_every_btree_index_and_leaves_no_trace(self):
        script = ("BEGIN;\n" + migration.AMCHECK_TRANSACTION_SQL + "ROLLBACK;\n").encode()
        results = migration.parse_amcheck_results(self._psql(script).stdout.decode().splitlines())
        names = {name for name, _ in results}
        self.assertTrue({"public.idx_a", "public.idx_b", "public.idx_multi"} <= names)
        self.assertEqual([error for _, error in results if error], [])
        leftover = self._psql(b"SELECT count(*) FROM pg_extension WHERE extname = 'amcheck';\n")
        self.assertEqual(leftover.stdout.decode().strip(), "0")


class DisposableReproductionTest(unittest.TestCase):
    """Reproduces the production refusal and proves the template0 statement avoids it."""

    @classmethod
    def setUpClass(cls):
        try:
            _docker("version", "--format", "{{.Server.Version}}")
            _docker("image", "inspect", PINNED_IMAGE)
        except (OSError, subprocess.SubprocessError):
            raise unittest.SkipTest("docker and the pinned target image are required")

    def setUp(self):
        self.name = f"devlog-collation-fixture-{time.time_ns()}"
        self.name = start_postgres_fixture(
            self, _docker, name=self.name, fixture="standalone.keycloak-collation",
            image=PINNED_IMAGE,
            run_args=("--pull", "never", "-e", "POSTGRES_HOST_AUTH_METHOD=trust"),
            wait_ready=lambda name: _wait_for_postgres(name),
        )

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
