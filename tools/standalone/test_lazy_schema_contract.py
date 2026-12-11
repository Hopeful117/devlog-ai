"""Lazy AI Engine store semantics: fingerprints, fail-closed structure checks and data preservation.

All stores are synthetic. Each lazy table is created with the DDL that the release contract derives from the
exact application source, and every representative row is inserted with plain SQL. The real observer code
(the string shipped to the AI Engine container) and the real deploy.database_fingerprint path are exercised.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import tempfile
import unittest

import deploy
import generate_lazy_schema_contract as generator
import schema_contract as sc

REPOSITORY = Path(__file__).resolve().parents[2]
MIGRATIONS = REPOSITORY / "backend/src/main/resources/db/migration"
CREDENTIAL_STORE = REPOSITORY / "ai-engine/app/security/credential_store.py"
PUBLISHED_SOURCE = "44414fc0c5023a748a1c59c117575920025662184431294c7eb50ccf91b5466b"
PUBLISHED_TARGET = "c361b6f642857eabf96e862d6a68a05a9f14d2e46c20d1f7b7bfcc1c4b9ae2ee"
# provider_credentials is strict, but its stored shape also depends on the constructor's in-place upgrades
# (credential_store.py EncryptedCredentialStore.__init__), which run on every start. Replayed here in the same
# order so the synthetic store has the production shape.
CREDENTIAL_UPGRADES = (
    "ALTER TABLE provider_credentials ADD COLUMN scopes TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE provider_credentials ADD COLUMN client_id TEXT",
    "ALTER TABLE provider_credentials ADD COLUMN subject TEXT",
    "ALTER TABLE provider_credentials ADD COLUMN id_token BLOB",
    "ALTER TABLE provider_credentials ADD COLUMN credential_kind TEXT NOT NULL DEFAULT 'OAUTH'",
)


def flyway_checksum(path):
    """Flyway's checksum for a SQL migration: CRC-32 over UTF-8 lines, BOM and line endings excluded.

    Reproduces all 106 checksums recorded in the production Flyway history.
    """
    import zlib
    data = Path(path).read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    crc = 0
    for line in data.decode("utf-8").splitlines():
        crc = zlib.crc32(line.encode("utf-8"), crc)
    return crc - (1 << 32) if crc >= (1 << 31) else crc


def flyway_lines(upto):
    files = {}
    for path in MIGRATIONS.glob("V*__*.sql"):
        number = int(re.match(r"V(\d+)__", path.name).group(1))
        files[number] = path
    assert sorted(files) == list(range(1, max(files) + 1)), "migrations must be contiguous"
    return [f"{number}:{flyway_checksum(files[number])}:true" for number in range(1, upto + 1)]


CONTRACT = sc.load_contract()
LAZY_DDL = {db: {table: entry["ddl"] for table, entry in store["lazyTables"].items()}
            for db, store in CONTRACT["stores"].items()}
STRICT_DDL = {db: {table: entry["ddl"] for table, entry in store["strictTables"].items()}
              for db, store in CONTRACT["stores"].items()}


def create_store(directory, database, *, lazy=True, strict=True, extra=()):
    path = Path(directory) / database
    connection = sqlite3.connect(path)
    try:
        if strict:
            for ddl in STRICT_DDL[database].values():
                connection.execute(ddl)
            if database == "ai-credentials.sqlite3":
                for statement in CREDENTIAL_UPGRADES:
                    connection.execute(statement)
        if lazy:
            for ddl in LAZY_DDL[database].values():
                connection.execute(ddl)
        for statement in extra:
            connection.execute(statement)
        connection.commit()
    finally:
        connection.close()
    return path


def observe(directory):
    return sc.observe_stores(directory)


def representation(directory):
    return sc.normalize(observe(directory), CONTRACT)


ROWS_PER_TABLE = 3
VARIANTS = json.loads(sc.VARIANTS_PATH.read_text(encoding="utf-8"))
LEGACY_VARIANT = VARIANTS["variants"]["ai-oauth.sqlite3"]["oauth_transactions"][0]
LEGACY_OAUTH_SQL = LEGACY_VARIANT["sql"]


def populate(directory):
    """Synthetic binding, revocation, enrollment and OAuth records in every declared lazy table.

    Columns come from the contract's derived structure, so the inserted shape tracks the application DDL.
    """
    for database, store in CONTRACT["stores"].items():
        connection = sqlite3.connect(Path(directory) / database)
        try:
            for table, entry in store["lazyTables"].items():
                columns = entry["structure"]["columns"]
                names = ", ".join(f'"{column[0]}"' for column in columns)
                marks = ", ".join("?" for _ in columns)
                rows = []
                for i in range(ROWS_PER_TABLE):
                    row = []
                    for name, kind, *_ in columns:
                        if kind.upper() == "INTEGER":
                            row.append(i)
                        elif kind.upper() == "BLOB":
                            row.append(f"{table}-{name}-{i}".encode())
                        else:
                            row.append(f"{table}-{name}-{i}")
                    rows.append(row)
                connection.executemany(f'INSERT INTO "{table}" ({names}) VALUES ({marks})', rows)
            connection.commit()
        finally:
            connection.close()


def table_digest(directory, database):
    connection = sqlite3.connect(f"file:{Path(directory) / database}?mode=ro", uri=True)
    try:
        digest = hashlib.sha256()
        for (table,) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
            for row in connection.execute(f'SELECT * FROM "{table}" ORDER BY rowid'):
                digest.update(repr((table, row)).encode())
        return digest.hexdigest()
    finally:
        connection.close()


class ContractProvenanceTest(unittest.TestCase):
    def test_contract_declares_both_releases_with_identical_derived_structures(self):
        self.assertEqual(sorted(CONTRACT["releases"]), ["v0.4.0-rc.19", "v0.4.0-rc.22"])
        for store in CONTRACT["stores"].values():
            for table, entry in store["lazyTables"].items():
                self.assertIsInstance(entry["structure"], dict, table)

    def test_contract_ddl_matches_the_exact_application_sources_in_this_repository(self):
        """Every declared DDL is the DDL of the current source, so a source change forces a contract review."""
        for database, store in CONTRACT["stores"].items():
            found = {}
            for path in generator.STORE_SOURCES[database]:
                text = (REPOSITORY / path).read_text(encoding="utf-8")
                for table, ddl in generator.create_statements(text):
                    found[table] = ddl
            declared = {**store["lazyTables"], **store["strictTables"]}
            self.assertEqual(sorted(found), sorted(declared), database)
            for table, entry in declared.items():
                self.assertEqual(sc.normalized_sql(found[table]), sc.normalized_sql(entry["ddl"]), table)

    def test_strict_credential_upgrades_in_the_fixture_are_the_constructor_upgrades(self):
        source = CREDENTIAL_STORE.read_text(encoding="utf-8")
        self.assertIn("ADD COLUMN scopes TEXT NOT NULL DEFAULT ''", source)
        self.assertIn("ADD COLUMN credential_kind TEXT NOT NULL DEFAULT 'OAUTH'", source)
        for column, definition in (("client_id", "TEXT"), ("subject", "TEXT"), ("id_token", "BLOB")):
            self.assertIn(f'("{column}", "{definition}")', source)
        self.assertEqual(len(CREDENTIAL_UPGRADES), 5)

    def test_recorded_rc22_source_digests_match_this_repository(self):
        for path, expected in CONTRACT["releases"]["v0.4.0-rc.22"]["sources"].items():
            digest = hashlib.sha256((REPOSITORY / path).read_bytes()).hexdigest()
            self.assertEqual(digest, expected, f"{path} changed since the rc.22 contract; regenerate and review")


class FingerprintSemanticsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def test_published_source_and_target_fingerprints_are_reproduced_from_repository_migrations(self):
        """The rc.22 pair is consistent with the migrations and the lazy-store normalization.

        Source: Flyway V1..V106 with uninitialized lazy stores (the declared rc.19 state).
        Target: Flyway V1..V107 with the same stores (V107 adds no SQLite object).
        """
        create_store(self.directory, "ai-bindings.sqlite3", lazy=False)
        create_store(self.directory, "ai-credentials.sqlite3", lazy=False)
        create_store(self.directory, "ai-oauth.sqlite3", lazy=False)
        state = representation(self.directory)
        self.assertEqual(sc.state_digest(flyway_lines(106), state), PUBLISHED_SOURCE)
        self.assertEqual(sc.state_digest(flyway_lines(107), state), PUBLISHED_TARGET)

    def test_uninitialized_lazy_stores_are_acceptable_and_equal_the_declared_representation(self):
        create_store(self.directory, "ai-bindings.sqlite3", lazy=False)
        create_store(self.directory, "ai-credentials.sqlite3")
        create_store(self.directory, "ai-oauth.sqlite3", lazy=False)
        state = representation(self.directory)
        self.assertEqual(state["ai-bindings.sqlite3"]["schema"], [])
        self.assertEqual(state["ai-oauth.sqlite3"]["schema"], [])
        self.assertEqual(sc.state_digest(flyway_lines(106), state), PUBLISHED_SOURCE)

    def test_correctly_initialized_lazy_stores_normalize_to_the_same_representation(self):
        uninitialized = Path(tempfile.mkdtemp(dir=self.directory))
        create_store(uninitialized, "ai-bindings.sqlite3", lazy=False)
        create_store(uninitialized, "ai-credentials.sqlite3")
        create_store(uninitialized, "ai-oauth.sqlite3", lazy=False)
        initialized = Path(tempfile.mkdtemp(dir=self.directory))
        create_store(initialized, "ai-bindings.sqlite3")
        create_store(initialized, "ai-credentials.sqlite3")
        create_store(initialized, "ai-oauth.sqlite3")
        self.assertEqual(representation(initialized), representation(uninitialized))

    def test_representative_records_survive_observation_and_keep_the_same_fingerprint(self):
        create_store(self.directory, "ai-bindings.sqlite3")
        create_store(self.directory, "ai-credentials.sqlite3")
        create_store(self.directory, "ai-oauth.sqlite3")
        populate(self.directory)
        before = {db: table_digest(self.directory, db) for db in sc.STORE_FILES}
        state = representation(self.directory)
        self.assertEqual(sc.state_digest(flyway_lines(106), state), PUBLISHED_SOURCE)
        self.assertEqual({db: table_digest(self.directory, db) for db in sc.STORE_FILES}, before)
        for database, store in CONTRACT["stores"].items():
            connection = sqlite3.connect(f"file:{self.directory / database}?mode=ro", uri=True)
            try:
                for table in store["lazyTables"]:
                    count = connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                    self.assertEqual(count, ROWS_PER_TABLE, table)
            finally:
                connection.close()

    def test_changed_flyway_history_changes_the_fingerprint(self):
        create_store(self.directory, "ai-bindings.sqlite3", lazy=False)
        create_store(self.directory, "ai-credentials.sqlite3")
        create_store(self.directory, "ai-oauth.sqlite3", lazy=False)
        state = representation(self.directory)
        lines = flyway_lines(106)
        tampered = list(lines)
        tampered[41] = tampered[41].replace(":true", ":false")
        self.assertNotEqual(sc.state_digest(tampered, state), PUBLISHED_SOURCE)
        changed = list(lines)
        version, checksum, _ = changed[10].split(":")
        changed[10] = f"{version}:{int(checksum) + 1}:true"
        self.assertNotEqual(sc.state_digest(changed, state), PUBLISHED_SOURCE)


class FailClosedTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def stores(self, oauth_extra=(), bindings_extra=(), bindings_replace=None):
        create_store(self.directory, "ai-bindings.sqlite3", extra=bindings_extra)
        create_store(self.directory, "ai-credentials.sqlite3")
        create_store(self.directory, "ai-oauth.sqlite3", extra=oauth_extra)
        if bindings_replace:
            bindings_replace()

    def assertIncompatible(self, table):
        with self.assertRaisesRegex(sc.SchemaContractError, f"lazy AI Engine store object {table} .* incompatible"):
            representation(self.directory)

    def recreate(self, database, table, ddl):
        path = self.directory / database
        connection = sqlite3.connect(path)
        try:
            connection.execute(f"DROP TABLE {table}")
            connection.execute(ddl)
            connection.commit()
        finally:
            connection.close()

    def test_extra_column_fails_closed(self):
        self.stores()
        self.recreate("ai-bindings.sqlite3", "revoked_credential_handles",
                      "CREATE TABLE revoked_credential_handles (credential_handle TEXT PRIMARY KEY, "
                      "revoked_at TEXT NOT NULL, note TEXT)")
        self.assertIncompatible("revoked_credential_handles")

    def test_changed_column_type_fails_closed(self):
        self.stores()
        self.recreate("ai-bindings.sqlite3", "revoked_credential_handles",
                      "CREATE TABLE revoked_credential_handles (credential_handle TEXT PRIMARY KEY, "
                      "revoked_at INTEGER NOT NULL)")
        self.assertIncompatible("revoked_credential_handles")

    def test_missing_not_null_constraint_fails_closed(self):
        self.stores()
        self.recreate("ai-bindings.sqlite3", "ai_credential_bindings",
                      "CREATE TABLE ai_credential_bindings (binding_id TEXT PRIMARY KEY, task_id TEXT NOT NULL, "
                      "provider TEXT NOT NULL, credential_handle TEXT NOT NULL, expires_at TEXT)")
        self.assertIncompatible("ai_credential_bindings")

    def test_different_primary_key_fails_closed(self):
        self.stores()
        self.recreate("ai-bindings.sqlite3", "ai_credential_bindings",
                      "CREATE TABLE ai_credential_bindings (binding_id TEXT NOT NULL, task_id TEXT NOT NULL, "
                      "provider TEXT NOT NULL, credential_handle TEXT NOT NULL, expires_at TEXT NOT NULL, "
                      "PRIMARY KEY (binding_id, task_id))")
        self.assertIncompatible("ai_credential_bindings")

    def test_extra_index_on_a_lazy_table_fails_closed(self):
        self.stores(oauth_extra=("CREATE INDEX oauth_sessions_status ON oauth_sessions (status)",))
        self.assertIncompatible("oauth_sessions")

    def test_changed_default_fails_closed(self):
        self.stores()
        self.recreate("ai-oauth.sqlite3", "oauth_sessions",
                      "CREATE TABLE oauth_sessions (session_id TEXT PRIMARY KEY, credential_handle TEXT, "
                      "status TEXT NOT NULL, scopes TEXT NOT NULL DEFAULT 'openid')")
        self.assertIncompatible("oauth_sessions")

    def test_unexpected_table_fails_closed(self):
        self.stores(oauth_extra=("CREATE TABLE oauth_shadow (x TEXT)",))
        with self.assertRaisesRegex(sc.SchemaContractError, "unexpected SQLite table oauth_shadow in ai-oauth"):
            representation(self.directory)

    def test_unexpected_view_fails_closed(self):
        self.stores(bindings_extra=("CREATE VIEW bindings_view AS SELECT * FROM ai_credential_bindings",))
        with self.assertRaisesRegex(sc.SchemaContractError, "unexpected SQLite object bindings_view"):
            representation(self.directory)

    def test_unexpected_trigger_on_a_lazy_table_fails_closed(self):
        self.stores(bindings_extra=(
            "CREATE TRIGGER t AFTER INSERT ON revoked_credential_handles BEGIN SELECT 1; END",))
        # The trigger belongs to the lazy table's object list, so the table's structure no longer matches.
        self.assertIncompatible("revoked_credential_handles")

    def test_unexpected_trigger_on_a_strict_table_changes_the_fingerprint(self):
        create_store(self.directory, "ai-bindings.sqlite3", lazy=False)
        create_store(self.directory, "ai-credentials.sqlite3", lazy=False)
        create_store(self.directory, "ai-oauth.sqlite3", lazy=False)
        connection = sqlite3.connect(self.directory / "ai-credentials.sqlite3")
        connection.execute("CREATE TRIGGER t AFTER INSERT ON provider_credentials BEGIN SELECT 1; END")
        connection.commit()
        connection.close()
        # Strict owners keep their exact rows, so the extra trigger is part of the compared state.
        self.assertNotEqual(sc.state_digest(flyway_lines(106), representation(self.directory)), PUBLISHED_SOURCE)

    def test_unexpected_user_version_fails_closed(self):
        self.stores()
        connection = sqlite3.connect(self.directory / "ai-oauth.sqlite3")
        connection.execute("PRAGMA user_version = 7")
        connection.commit()
        connection.close()
        with self.assertRaisesRegex(sc.SchemaContractError, "unexpected user_version"):
            representation(self.directory)

    def test_a_legacy_oauth_layout_that_is_not_registered_fails_closed(self):
        self.stores()
        self.recreate("ai-oauth.sqlite3", "oauth_transactions",
                      "CREATE TABLE oauth_transactions (state TEXT PRIMARY KEY, session_id TEXT NOT NULL, "
                      "verifier TEXT NOT NULL, nonce TEXT NOT NULL, redirect_uri TEXT NOT NULL, "
                      "scopes TEXT NOT NULL, created_at TEXT NOT NULL, client_id TEXT NOT NULL "
                      "DEFAULT 'other_client', intent_id TEXT, intent_signature TEXT, "
                      "intent_principal_id TEXT, consumed_at TEXT)")
        self.assertIncompatible("oauth_transactions")

    def test_registered_legacy_oauth_layout_is_accepted_and_normalized_like_absence(self):
        self.stores()
        self.recreate("ai-oauth.sqlite3", "oauth_transactions", LEGACY_OAUTH_SQL)
        absent = Path(tempfile.mkdtemp(dir=self.directory))
        create_store(absent, "ai-bindings.sqlite3")
        create_store(absent, "ai-credentials.sqlite3")
        create_store(absent, "ai-oauth.sqlite3", lazy=False)
        self.assertEqual(representation(self.directory), representation(absent))


class LegacyOAuthVariantTest(unittest.TestCase):
    """The registered oauth_transactions variant: exact, evidenced, preserving, and bounded."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def legacy_database(self, *, with_rows=True, sql=LEGACY_OAUTH_SQL):
        path = self.directory / "ai-oauth.sqlite3"
        connection = sqlite3.connect(path)
        for ddl in STRICT_DDL.get("ai-oauth.sqlite3", {}).values():
            connection.execute(ddl)
        for ddl in LAZY_DDL["ai-oauth.sqlite3"].values():
            if "oauth_transactions" not in ddl:
                connection.execute(ddl)
        connection.execute(sql)
        if with_rows:
            for i in range(ROWS_PER_TABLE):
                connection.execute(
                    "INSERT INTO oauth_transactions (state, session_id, verifier, nonce, redirect_uri, scopes, "
                    "created_at, client_id, intent_id, intent_signature, intent_principal_id, consumed_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (f"state-{i}", f"session-{i}", f"verifier-{i}", f"nonce-{i}", "https://example.invalid/cb",
                     "openid", "2026-12-04T00:00:00+00:00", "dynamic_agent_client", None, None, None, None))
        connection.commit()
        connection.close()
        for database in ("ai-bindings.sqlite3", "ai-credentials.sqlite3"):
            create_store(self.directory, database)
        return path

    def test_registered_structure_is_the_replay_of_its_recorded_base_and_upgrades(self):
        connection = sqlite3.connect(":memory:")
        connection.execute(LEGACY_VARIANT["baseDdl"])
        for statement in LEGACY_VARIANT["constructorUpgrades"]:
            connection.execute(statement)
        self.assertEqual(sc.table_structure(connection, "oauth_transactions"), LEGACY_VARIANT["structure"])
        self.assertEqual(connection.execute(
            "SELECT sql FROM sqlite_master WHERE name='oauth_transactions'").fetchone()[0], LEGACY_OAUTH_SQL)

    def test_registered_upgrades_are_the_constructor_upgrades_of_both_releases(self):
        """The upgrade statements are string constants of the constructor, in the file whose digest the contract
        records for rc.19 and rc.22. Adjacent literals are merged by the parser, so the comparison is exact."""
        import ast
        path = "ai-engine/app/services/chatgpt_oauth.py"
        self.assertEqual(hashlib.sha256((REPOSITORY / path).read_bytes()).hexdigest(),
                         CONTRACT["releases"]["v0.4.0-rc.22"]["sources"][path])
        self.assertEqual(CONTRACT["releases"]["v0.4.0-rc.19"]["sources"][path],
                         CONTRACT["releases"]["v0.4.0-rc.22"]["sources"][path])
        constants = {node.value for node in ast.walk(ast.parse((REPOSITORY / path).read_text(encoding="utf-8")))
                     if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        for statement in LEGACY_VARIANT["constructorUpgrades"]:
            if "intent_id TEXT" in statement or "intent_signature TEXT" in statement:
                continue  # generated from the f-string template checked below
            self.assertIn(statement, constants)
        # intent_id and intent_signature come from one f-string template in the constructor's column loop.
        self.assertIn('f"ALTER TABLE oauth_transactions ADD COLUMN {column} TEXT"',
                      (REPOSITORY / path).read_text(encoding="utf-8"))
        self.assertEqual(
            sorted(c for c in LEGACY_VARIANT["constructorUpgrades"] if "intent_" in c),
            ["ALTER TABLE oauth_transactions ADD COLUMN intent_id TEXT",
             "ALTER TABLE oauth_transactions ADD COLUMN intent_principal_id TEXT",
             "ALTER TABLE oauth_transactions ADD COLUMN intent_signature TEXT"])

    def test_legacy_rows_are_preserved_by_observation_and_keep_the_representation(self):
        path = self.legacy_database()
        before = table_digest(self.directory, "ai-oauth.sqlite3")
        state = representation(self.directory)
        self.assertEqual(table_digest(self.directory, "ai-oauth.sqlite3"), before)
        self.assertEqual(sc.state_digest(flyway_lines(106), state), PUBLISHED_SOURCE)
        self.assertEqual(sc.state_digest(flyway_lines(107), state), PUBLISHED_TARGET)
        connection = sqlite3.connect(path)
        try:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM oauth_transactions").fetchone()[0],
                             ROWS_PER_TABLE)
        finally:
            connection.close()

    def test_pre_upgrade_rows_gain_the_default_and_keep_their_values(self):
        connection = sqlite3.connect(":memory:")
        connection.execute(LEGACY_VARIANT["baseDdl"])
        connection.execute("INSERT INTO oauth_transactions VALUES (?,?,?,?,?,?,?)",
                           ("s", "sess", "v", "n", "u", "openid", "2026-12-04T00:00:00+00:00"))
        for statement in LEGACY_VARIANT["constructorUpgrades"]:
            connection.execute(statement)
        row = connection.execute("SELECT state, session_id, client_id, consumed_at FROM oauth_transactions").fetchone()
        self.assertEqual(row, ("s", "sess", "dynamic_agent_client", None))

    def test_a_variant_with_an_extra_index_fails_closed(self):
        self.legacy_database(with_rows=False)
        connection = sqlite3.connect(self.directory / "ai-oauth.sqlite3")
        connection.execute("CREATE INDEX oauth_tx_session ON oauth_transactions (session_id)")
        connection.commit()
        connection.close()
        with self.assertRaisesRegex(sc.SchemaContractError, "oauth_transactions .* incompatible"):
            representation(self.directory)

    def test_a_variant_with_a_different_default_fails_closed(self):
        self.legacy_database(with_rows=False, sql=LEGACY_OAUTH_SQL.replace(
            "DEFAULT 'dynamic_agent_client'", "DEFAULT 'other'"))
        with self.assertRaisesRegex(sc.SchemaContractError, "oauth_transactions .* incompatible"):
            representation(self.directory)

    def test_a_variant_with_a_changed_column_type_fails_closed(self):
        self.legacy_database(with_rows=False, sql=LEGACY_OAUTH_SQL.replace(
            "consumed_at TEXT", "consumed_at INTEGER"))
        with self.assertRaisesRegex(sc.SchemaContractError, "oauth_transactions .* incompatible"):
            representation(self.directory)

    def test_a_variant_with_an_extra_trigger_fails_closed(self):
        self.legacy_database(with_rows=False)
        connection = sqlite3.connect(self.directory / "ai-oauth.sqlite3")
        connection.execute("CREATE TRIGGER tx_audit AFTER INSERT ON oauth_transactions BEGIN SELECT 1; END")
        connection.commit()
        connection.close()
        with self.assertRaisesRegex(sc.SchemaContractError, "oauth_transactions .* incompatible"):
            representation(self.directory)

    def test_the_registry_refuses_entries_without_evidence(self):
        contract = sc.load_contract()
        broken = self.directory / "variants.json"
        registry = json.loads(sc.VARIANTS_PATH.read_text(encoding="utf-8"))
        del registry["variants"]["ai-oauth.sqlite3"]["oauth_transactions"][0]["validation"]
        broken.write_text(json.dumps(registry), encoding="utf-8")
        with self.assertRaisesRegex(sc.SchemaContractError, "lacks identity or evidence"):
            sc.load_contract(variants_path=broken)
        self.assertIn("ai-oauth.sqlite3", contract["variants"])


class DeployMechanismTest(unittest.TestCase):
    """database_fingerprint through its real compose-exec path, with a fake compose that runs the same
    observer code against a synthetic store directory and serves a synthetic Flyway history."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "root"
        self.root.mkdir()
        self.stores = Path(temporary.name) / "data"
        self.stores.mkdir()
        flyway = Path(temporary.name) / "flyway.txt"
        flyway.write_text("\n".join(flyway_lines(106)) + "\n", encoding="utf-8")
        compose = self.root / "compose.sh"
        compose.write_text(
            "#!/usr/bin/env python3\n"
            "import os, subprocess, sys\n"
            "args = sys.argv[1:]\n"
            "if 'postgres' in args:\n"
            "    sys.stdout.write(open(os.environ['FAKE_FLYWAY']).read())\n"
            "    sys.exit(0)\n"
            "if 'ai-engine' in args:\n"
            "    code = args[args.index('-c') + 1]\n"
            "    sys.exit(subprocess.run([sys.executable, '-c', code, os.environ['FAKE_STORES']]).returncode)\n"
            "sys.exit(2)\n", encoding="utf-8")
        compose.chmod(compose.stat().st_mode | stat.S_IXUSR)
        self.addCleanup(lambda: [os.environ.pop(key, None) for key in ("FAKE_FLYWAY", "FAKE_STORES")])
        os.environ["FAKE_FLYWAY"] = str(flyway)
        os.environ["FAKE_STORES"] = str(self.stores)

    def test_fingerprint_through_the_real_path_matches_the_published_source_state(self):
        create_store(self.stores, "ai-bindings.sqlite3")
        create_store(self.stores, "ai-credentials.sqlite3")
        create_store(self.stores, "ai-oauth.sqlite3")
        populate(self.stores)
        self.assertEqual(deploy.database_fingerprint(self.root), PUBLISHED_SOURCE)

    def test_fingerprint_through_the_real_path_accepts_the_registered_legacy_oauth_layout(self):
        create_store(self.stores, "ai-bindings.sqlite3")
        create_store(self.stores, "ai-credentials.sqlite3")
        connection = sqlite3.connect(self.stores / "ai-oauth.sqlite3")
        for table, ddl in LAZY_DDL["ai-oauth.sqlite3"].items():
            if table != "oauth_transactions":
                connection.execute(ddl)
        connection.execute(LEGACY_OAUTH_SQL)
        connection.commit()
        connection.close()
        self.assertEqual(deploy.database_fingerprint(self.root), PUBLISHED_SOURCE)

    def test_fingerprint_through_the_real_path_refuses_an_incompatible_lazy_object(self):
        create_store(self.stores, "ai-bindings.sqlite3")
        create_store(self.stores, "ai-credentials.sqlite3")
        create_store(self.stores, "ai-oauth.sqlite3")
        connection = sqlite3.connect(self.stores / "ai-bindings.sqlite3")
        connection.execute("DROP TABLE revoked_credential_handles")
        connection.execute("CREATE TABLE revoked_credential_handles (credential_handle TEXT, revoked_at TEXT)")
        connection.commit()
        connection.close()
        with self.assertRaisesRegex(deploy.DeploymentBlocked, "revoked_credential_handles"):
            deploy.database_fingerprint(self.root)


if __name__ == "__main__":
    unittest.main()
