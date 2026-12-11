"""PostgreSQL collation compatibility for the historical physical restore.

Three controls share one classification (historical_migration.classify_collation_compatibility):

* the read-only preflight, before the historical source is stopped;
* the post-restore check, immediately before the Keycloak database is created;
* the Keycloak database itself is created from template0, never template1,
  because a restored template1 can record a collation version the target OS
  does not provide.

The unit tests exercise the contract with fake PostgreSQL answers. The gated
tests run the real catalog SQL on disposable PostgreSQL resources built from
the pinned target image digest. They never touch a real installation.
"""

import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import historical_migration as migration

PINNED_IMAGE = "pgvector/pgvector@sha256:0a547a6067fdea4eec4cfb0887c4ddae2e91b1932cecc071541c14ee318312ce"
HEX_SECRET = "ab" * 32
OS_VERSION = "2.36"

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
    marker = " -d "
    start = script.index(marker) + len(marker)
    return script[start:script.index(" -v ON_ERROR_STOP", start)].strip("'\"")


class ProvisioningStatementTest(unittest.TestCase):
    def _run_provisioning(self, *, create_returncode=0, inventory=HEALTHY_INVENTORY,
                          dependents=None, failing=(), evidence=None,
                          runtime_image=PINNED_IMAGE):
        self.statements = []
        dependents = dependents or {}

        def fake_run(argv, input=None, stdout=None, stderr=None, timeout=None, check=False):
            payload = input or b""
            self.statements.append(payload)
            if b"rolsuper" in payload:
                return subprocess.CompletedProcess(argv, 0, stdout=b"true\n", stderr=b"")
            if b"FROM pg_database WHERE datname='keycloak';" in payload:
                return subprocess.CompletedProcess(argv, 0, stdout=b"0\n", stderr=b"")
            if b"datcollversion" in payload:
                return subprocess.CompletedProcess(argv, 0, stdout=inventory.encode(), stderr=b"")
            if b"pg_index" in payload:
                database = _database_of(argv)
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
                migration._provision_target_keycloak_database(
                    root, "container", "devlog", "pw",
                    runtime_image=runtime_image, evidence=evidence)
        return self.statements

    def _created_from(self, statements):
        return [s.split(b"\n", 1)[1] for s in statements if b"CREATE DATABASE" in s]

    def test_keycloak_database_is_created_from_template0(self):
        statements = self._run_provisioning()
        self.assertEqual(self._created_from(statements),
                         [b"CREATE DATABASE keycloak OWNER keycloak TEMPLATE template0;\n"])
        self.assertNotIn(b"TEMPLATE template1", b"".join(statements))

    def test_refused_creation_still_blocks_without_echoing_database_output(self):
        with self.assertRaises(migration.MigrationBlocked) as context:
            self._run_provisioning(create_returncode=1)
        self.assertEqual(str(context.exception), "target Keycloak database provisioning failed")

    def test_historical_maintenance_database_without_dependents_does_not_block(self):
        statements = self._run_provisioning()
        self.assertTrue(self._created_from(statements))

    def test_user_database_with_dependents_and_matching_record_blocks_without_evidence(self):
        with self.assertRaises(migration.MigrationBlocked) as context:
            self._run_provisioning(dependents={"devlog_ai": "index-key|public.idx_a|btree:default\n"})
        self.assertIn("devlog_ai", str(context.exception))
        self.assertFalse(self._created_from(self.statements))

    def test_material_mismatch_blocks_before_creation(self):
        with self.assertRaises(migration.MigrationBlocked) as context:
            self._run_provisioning(
                inventory="devlog_ai|f|en_US.utf8|2.41|2.36\n",
                dependents={"devlog_ai": "index-key|public.idx_a|btree:default\n"})
        self.assertIn("devlog_ai", str(context.exception))
        self.assertFalse(self._created_from(self.statements))
        joined = b"".join(self.statements)
        self.assertNotIn(b"CREATE ROLE", joined)
        self.assertNotIn(b"ALTER ROLE", joined)

    def test_unreadable_dependents_block_provisioning(self):
        with self.assertRaises(migration.MigrationBlocked) as context:
            self._run_provisioning(failing=("postgres",))
        self.assertIn("postgres", str(context.exception))

    def test_runtime_image_is_required(self):
        with self.assertRaises(migration.MigrationBlocked):
            self._run_provisioning(runtime_image=None)


class CollationClassificationTest(unittest.TestCase):
    """Pure classification: verified, known mismatch, material, unknown."""

    OS = "2.36"

    def row(self, name="db", recorded="2.36", actual="2.36", collate="en_US.utf8", template=False):
        return {"name": name, "template": template, "collate": collate,
                "recorded": recorded, "actual": actual}

    def states(self, rows, dependents, evidence=None):
        result = migration.classify_collation_compatibility(
            rows, dependents, runtime_image=PINNED_IMAGE, evidence=evidence)
        return {name: value["state"] for name, value in result["databases"].items()}, result

    def test_matching_record_without_dependents_is_verified(self):
        states, result = self.states([self.row()], {"db": []})
        self.assertEqual(states["db"], migration.COLLATION_VERIFIED)
        self.assertEqual(result["result"], "COLLATION_RECONCILED")

    def test_stale_record_without_dependents_is_known_mismatch(self):
        states, result = self.states([self.row(recorded="2.41")], {"db": []})
        self.assertEqual(states["db"], migration.COLLATION_KNOWN_MISMATCH)
        self.assertEqual(result["result"], "COLLATION_RECONCILED")

    def test_stale_record_with_dependents_is_material(self):
        objects = [("index-key", "public.i", "btree:default")]
        states, result = self.states([self.row(recorded="2.41")], {"db": objects})
        self.assertEqual(states["db"], migration.COLLATION_MATERIAL)
        self.assertEqual(result["blocking"], ["db"])

    def test_inspection_failure_is_unknown_not_safe(self):
        states, result = self.states([self.row()], {"db": None})
        self.assertEqual(states["db"], migration.COLLATION_UNKNOWN)
        self.assertEqual(result["result"], "COLLATION_BLOCKED")

    def test_unsupported_database_locale_is_unknown(self):
        states, _ = self.states([self.row(collate="fr_FR.utf8")], {"db": []})
        self.assertEqual(states["db"], migration.COLLATION_UNKNOWN)

    def test_missing_os_version_is_unknown(self):
        states, _ = self.states([self.row(actual="")], {"db": []})
        self.assertEqual(states["db"], migration.COLLATION_UNKNOWN)

    def test_no_recorded_version_is_verified_only_without_dependents(self):
        states, _ = self.states([self.row(recorded="")], {"db": []})
        self.assertEqual(states["db"], migration.COLLATION_VERIFIED)
        states, _ = self.states([self.row(recorded="")],
                                {"db": [("index-key", "public.i", "btree:default")]})
        self.assertEqual(states["db"], migration.COLLATION_UNKNOWN)

    def evidence_for(self, rows, dependents, *, indexes=("public.i",), errors=0,
                     image=PINNED_IMAGE):
        snapshot = migration.collation_snapshot_sha256(rows, dependents)
        return {
            "schema": migration.COLLATION_EVIDENCE_SCHEMA,
            "method": migration.COLLATION_EVIDENCE_METHOD,
            "snapshotSha256": snapshot,
            "runtimeImage": image,
            "databases": {"db": {"errors": errors, "checkedIndexes": list(indexes)}},
        }

    def test_amcheck_evidence_verifies_matching_record_with_dependents(self):
        rows = [self.row()]
        dependents = {"db": [("index-key", "public.i", "btree:default")]}
        evidence = self.evidence_for(rows, dependents)
        states, result = self.states(rows, dependents, evidence)
        self.assertEqual(states["db"], migration.COLLATION_VERIFIED)
        self.assertEqual(result["result"], "COLLATION_RECONCILED")

    def test_evidence_is_rejected_when_snapshot_changes(self):
        rows = [self.row()]
        dependents = {"db": [("index-key", "public.i", "btree:default")]}
        evidence = self.evidence_for(rows, dependents)
        changed = {"db": [("index-key", "public.j", "btree:default")]}
        states, _ = self.states(rows, changed, evidence)
        self.assertEqual(states["db"], migration.COLLATION_UNKNOWN)

    def test_evidence_is_rejected_for_another_runtime_image(self):
        rows = [self.row()]
        dependents = {"db": [("index-key", "public.i", "btree:default")]}
        evidence = self.evidence_for(rows, dependents, image="postgres:17")
        states, _ = self.states(rows, dependents, evidence)
        self.assertEqual(states["db"], migration.COLLATION_UNKNOWN)

    def test_evidence_with_errors_or_missing_index_is_rejected(self):
        rows = [self.row()]
        dependents = {"db": [("index-key", "public.i", "btree:default")]}
        for kwargs in ({"errors": 1}, {"indexes": ("public.other",)}):
            with self.subTest(kwargs=kwargs):
                evidence = self.evidence_for(rows, dependents, **kwargs)
                states, _ = self.states(rows, dependents, evidence)
                self.assertEqual(states["db"], migration.COLLATION_UNKNOWN)

    def test_partition_keys_are_never_cleared_by_index_evidence(self):
        rows = [self.row()]
        dependents = {"db": [("index-key", "public.i", "btree:default"),
                             ("partition-key", "public.p", "en_US.utf8")]}
        evidence = self.evidence_for(rows, dependents)
        states, _ = self.states(rows, dependents, evidence)
        self.assertEqual(states["db"], migration.COLLATION_UNKNOWN)

    def test_evidence_with_wrong_method_is_ignored(self):
        rows = [self.row()]
        dependents = {"db": [("index-key", "public.i", "btree:default")]}
        evidence = self.evidence_for(rows, dependents)
        evidence["method"] = "pg_amcheck"
        states, _ = self.states(rows, dependents, evidence)
        self.assertEqual(states["db"], migration.COLLATION_UNKNOWN)


class CollationParsingTest(unittest.TestCase):
    def test_malformed_inventory_blocks(self):
        with self.assertRaises(migration.MigrationBlocked):
            migration.parse_collation_inventory(["devlog_ai|f|en_US.utf8|2.36"])

    def test_inventory_rejects_invalid_database_name(self):
        with self.assertRaises(migration.MigrationBlocked):
            migration.parse_collation_inventory(["bad name|f|en_US.utf8|2.36|2.36"])

    def test_malformed_dependents_block_and_unknown_kind_is_rejected(self):
        with self.assertRaises(migration.MigrationBlocked):
            migration.parse_collation_dependents(["index-key|only-two"])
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

    def test_evidence_loader_rejects_unknown_schema(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "evidence.json"
            path.write_text(json.dumps({"schema": "other"}), encoding="utf-8")
            with self.assertRaises(migration.MigrationBlocked):
                migration.load_collation_evidence(path)


class DisposableCollationReproductionTest(unittest.TestCase):
    """Reproduces the production refusal and proves the template0 statement avoids it."""

    @classmethod
    def setUpClass(cls):
        try:
            _docker("version", "--format", "{{.Server.Version}}")
            _docker("image", "inspect", PINNED_IMAGE)
        except (OSError, subprocess.SubprocessError):
            raise unittest.SkipTest("docker and the pinned target image are required")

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


class DisposableDependentObjectCoverageTest(unittest.TestCase):
    """The real catalog SQL must see every material object and nothing else."""

    EXPECTED = [
        ("expression-index", "public.idx_expr", "btree"),
        ("index-key", "public.idx_a", "btree:default"),
        ("index-key", "public.idx_b", "btree:en_US.utf8"),
        ("index-key", "public.idx_expr", "btree:default"),
        ("index-key", "public.idx_multi", "btree:default"),
        ("partition-key", "public.pt", "en_US.utf8"),
    ]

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
"""

    @classmethod
    def setUpClass(cls):
        try:
            _docker("version", "--format", "{{.Server.Version}}")
            _docker("image", "inspect", PINNED_IMAGE)
        except (OSError, subprocess.SubprocessError):
            raise unittest.SkipTest("docker and the pinned target image are required")

    def setUp(self):
        self.name = f"devlog-coverage-fixture-{int(time.time())}"
        _docker("run", "-d", "--name", self.name, "--pull", "never",
                "-e", "POSTGRES_HOST_AUTH_METHOD=trust", PINNED_IMAGE)
        for _ in range(60):
            if _docker("exec", self.name, "pg_isready", "-U", "postgres", check=False).returncode == 0:
                break
            time.sleep(1)
        _docker("exec", "-i", self.name, "psql", "-U", "postgres", "-d", "postgres", "-q",
                "-v", "ON_ERROR_STOP=1", input_bytes=b"CREATE DATABASE probe;\n")
        _docker("exec", "-i", self.name, "psql", "-U", "postgres", "-d", "probe", "-q",
                "-v", "ON_ERROR_STOP=1", input_bytes=self.SETUP.encode("ascii"))

    def tearDown(self):
        _docker("rm", "-f", self.name, check=False)

    def test_dependent_objects_match_the_expected_set(self):
        result = _docker("exec", "-i", self.name, "psql", "-U", "postgres", "-d", "probe",
                         "-Atq", "-F", "|", input_bytes=migration.COLLATION_DEPENDENTS_SQL.encode())
        objects = migration.parse_collation_dependents(result.stdout.decode().splitlines())
        self.assertEqual(objects, sorted(self.EXPECTED))


if __name__ == "__main__":
    unittest.main()
