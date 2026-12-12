"""Installation identity convergence against real PostgreSQL 17 (Story 0297).

Each database test starts a disposable container (pgvector/pgvector:pg17, the production image) with
the production bootstrap role name. The migrated fixture applies the real V1-V108 migration SQL and
never seeds an identity row. The native fixture runs the real postgres-init.sh. Nothing here touches
an installation or its secrets.
"""

import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import time
import unittest
import uuid

import installation_identity as identity
from unittest import mock

HERE = Path(__file__).resolve().parent
MIGRATIONS = HERE.parents[1] / "backend" / "src" / "main" / "resources" / "db" / "migration"
INIT_SCRIPT = HERE / "postgres-init.sh"
IMAGE = "pgvector/pgvector:pg17"
INSTALLATION = "devlog-0123456789abcdef"
OTHER_INSTALLATION = "devlog-fedcba9876543210"
PROJECT = "00000000-0000-4000-8000-00000000a001"
MEMBERSHIP = "00000000-0000-4000-8000-00000000a002"
PROJECT_B = "00000000-0000-4000-8000-00000000a003"
MEMBERSHIP_B = "00000000-0000-4000-8000-00000000a004"


def docker(*args, input_bytes=None, check=True):
    completed = subprocess.run(["docker", *args], input=input_bytes, capture_output=True, timeout=600, check=False)
    if check and completed.returncode:
        raise RuntimeError(f"docker {args[0]} failed: {completed.stderr.decode('utf-8', 'replace')[-400:]}")
    return completed


def start_container(password: str) -> str:
    name = f"ops6-ident-{uuid.uuid4().hex[:10]}"
    docker("run", "-d", "--name", name,
           "-e", "POSTGRES_USER=devlog_bootstrap", "-e", f"POSTGRES_PASSWORD={password}",
           "-e", "POSTGRES_DB=postgres", IMAGE)
    for _ in range(120):
        if docker("exec", name, "pg_isready", "-U", "devlog_bootstrap", check=False).returncode == 0:
            # Give the initdb-time server a moment to finish restarting on the final cluster.
            time.sleep(2)
            if docker("exec", name, "pg_isready", "-U", "devlog_bootstrap", check=False).returncode == 0:
                return name
        time.sleep(1)
    raise RuntimeError("disposable PostgreSQL did not become ready")


def psql_as(container: str, user: str, database: str, sql: str) -> None:
    completed = docker("exec", "-i", "-u", "postgres", container, "psql", "-X", "-q", "-v", "ON_ERROR_STOP=1",
                       "-U", user, "-d", database, "-f", "-", input_bytes=sql.encode("utf-8"), check=False)
    if completed.returncode:
        raise RuntimeError(completed.stderr.decode("utf-8", "replace")[-600:])


def create_application_database(container: str) -> None:
    psql_as(container, "devlog_bootstrap", "postgres",
            "CREATE ROLE devlog LOGIN PASSWORD 'test-only-devlog';\n"
            "CREATE DATABASE devlog_ai OWNER devlog;\n")
    psql_as(container, "devlog_bootstrap", "devlog_ai", "CREATE EXTENSION IF NOT EXISTS vector;\n")


def apply_migrations(container: str) -> None:
    """Real V1..V108 SQL in version order, as the application role, through one ON_ERROR_STOP session."""
    files = sorted(MIGRATIONS.glob("V*__*.sql"), key=lambda path: int(re.match(r"V(\d+)__", path.name).group(1)))
    assert len(files) == 108, len(files)
    script = "\n".join(path.read_text(encoding="utf-8") + "\n;\n" for path in files)
    psql_as(container, "devlog", "devlog_ai", script)


def run_sql_for(container: str, password: str):
    return identity.psql_runner(None, container, password)


class DisposableDatabase(unittest.TestCase):
    def setUp(self) -> None:
        self.password = secrets.token_hex(32)
        self.container = start_container(self.password)

    def tearDown(self) -> None:
        docker("rm", "-f", self.container, check=False)

    def run_sql(self):
        return run_sql_for(self.container, self.password)

    def scalar(self, sql: str) -> str:
        return self.run_sql()(sql).strip()

    def migrated_without_identity(self) -> None:
        create_application_database(self.container)
        apply_migrations(self.container)
        psql_as(self.container, "devlog", "devlog_ai",
                "INSERT INTO projects (id, name, slug, description, status, created_at, updated_at)\n"
                f"VALUES ('{PROJECT}', 'migration-fixture', 'migration-fixture', 'synthetic', 'ACTIVE',\n"
                "        '2026-01-02T03:04:05Z', '2026-01-02T03:04:05Z');\n"
                "INSERT INTO project_memberships (id, principal_id, project_id, role)\n"
                f"VALUES ('{MEMBERSHIP}', 'synthetic-existing-subject', '{PROJECT}', 'PROJECT_OWNER');\n")

    def native_initialized(self) -> None:
        # Real postgres-init.sh, then the real migrations, as on a fresh standalone volume.
        docker("cp", str(INIT_SCRIPT), f"{self.container}:/tmp/postgres-init.sh")
        completed = docker("exec", "-u", "postgres",
                           "-e", f"DEVLOG_STANDALONE_INSTALLATION_ID={INSTALLATION}",
                           "-e", f"KEYCLOAK_ISSUER_URI={identity.ISSUER}",
                           "-e", "DEVLOG_DB_PASSWORD=test-only-devlog",
                           "-e", "KEYCLOAK_DB_PASSWORD=test-only-keycloak",
                           "-e", "POSTGRES_USER=devlog_bootstrap", "-e", "POSTGRES_DB=postgres",
                           self.container, "bash", "/tmp/postgres-init.sh", check=False)
        if completed.returncode:
            raise RuntimeError(completed.stderr.decode("utf-8", "replace")[-600:])
        apply_migrations(self.container)


class PureDecisionTests(unittest.TestCase):
    def healthy(self, **overrides):
        base = {
            "database": "devlog_ai", "currentUser": "devlog_bootstrap", "currentUserSuperuser": True,
            "identitySchemaExists": True, "identitySchemaOwner": "devlog_bootstrap",
            "identityTableExists": True, "identityTableOwner": "devlog_bootstrap",
            "identityColumns": [["singleton", "boolean", "NO"], ["installation_id", "text", "NO"],
                                ["issuer", "text", "NO"]],
            "identityPrimaryKey": "singleton", "applicationSchemaUsage": True,
            "applicationTableSelect": True, "v106Table": True, "v107Table": True, "v108Table": True,
            "reservationFunction": True, "reservationTrigger": True, "projectCount": 1,
        }
        base.update(overrides)
        return base

    def test_absent_identity_converges_when_database_is_at_v108(self):
        fields = self.healthy(identitySchemaExists=False, identityTableExists=False)
        self.assertEqual(identity.decide(fields, None, {"rows": 0, "receipts": 0}, INSTALLATION, identity.ISSUER),
                         "CONVERGE")

    def test_exact_identity_is_a_noop(self):
        self.assertEqual(identity.decide(self.healthy(), [[True, INSTALLATION, identity.ISSUER]],
                                         {"rows": 0, "receipts": 0}, INSTALLATION, identity.ISSUER), "NOOP")

    def test_conflicting_identity_is_refused_without_overwrite(self):
        with self.assertRaisesRegex(identity.IdentityBlocked, "will not be overwritten"):
            identity.decide(self.healthy(), [[True, OTHER_INSTALLATION, identity.ISSUER]],
                            {"rows": 0, "receipts": 0}, INSTALLATION, identity.ISSUER)

    def test_duplicate_identity_cardinality_is_refused(self):
        with self.assertRaisesRegex(identity.IdentityBlocked, "exactly one row"):
            identity.decide(self.healthy(), [[True, INSTALLATION, identity.ISSUER]] * 2,
                            {"rows": 0, "receipts": 0}, INSTALLATION, identity.ISSUER)

    def test_wrong_owner_or_permissions_are_refused(self):
        with self.assertRaisesRegex(identity.IdentityBlocked, "ownership"):
            identity.decide(self.healthy(identitySchemaOwner="someone_else"),
                            [[True, INSTALLATION, identity.ISSUER]], {"rows": 0, "receipts": 0},
                            INSTALLATION, identity.ISSUER)
        with self.assertRaisesRegex(identity.IdentityBlocked, "permissions"):
            identity.decide(self.healthy(applicationTableSelect=False), [[True, INSTALLATION, identity.ISSUER]],
                            {"rows": 0, "receipts": 0}, INSTALLATION, identity.ISSUER)

    def test_partial_schema_is_refused(self):
        with self.assertRaisesRegex(identity.IdentityBlocked, "partially present"):
            identity.decide(self.healthy(identityTableExists=False), None, {"rows": 0, "receipts": 0},
                            INSTALLATION, identity.ISSUER)

    def test_receipt_without_identity_is_ambiguous(self):
        with self.assertRaisesRegex(identity.IdentityBlocked, "ambiguous"):
            identity.decide(self.healthy(identitySchemaExists=False, identityTableExists=False), None,
                            {"rows": 1, "receipts": 1}, INSTALLATION, identity.ISSUER)

    def test_non_bootstrap_or_wrong_database_is_refused(self):
        with self.assertRaisesRegex(identity.IdentityBlocked, "superuser"):
            identity.decide(self.healthy(currentUserSuperuser=False), None, {"rows": 0, "receipts": 0},
                            INSTALLATION, identity.ISSUER)
        with self.assertRaisesRegex(identity.IdentityBlocked, "application database"):
            identity.decide(self.healthy(database="postgres"), None, {"rows": 0, "receipts": 0},
                            INSTALLATION, identity.ISSUER)

    def test_missing_migration_state_is_refused(self):
        with self.assertRaisesRegex(identity.IdentityBlocked, "v108Table"):
            identity.decide(self.healthy(v108Table=False, identitySchemaExists=False,
                                         identityTableExists=False),
                            None, {"rows": 0, "receipts": 0}, INSTALLATION, identity.ISSUER)

    def test_malformed_identity_and_issuer_are_refused_before_any_sql(self):
        for bad in ("devlog-XYZ", "devlog-0123456789abcdef\n", "devlog-0123456789ABCDEF", "", None):
            with self.assertRaises(identity.IdentityBlocked):
                identity.converge_script(bad, identity.ISSUER)
        with self.assertRaises(identity.IdentityBlocked):
            identity.converge_script(INSTALLATION, "http://evil.example/realms/devlog")

    def test_script_is_one_transaction_with_postconditions(self):
        script = identity.converge_script(INSTALLATION, identity.ISSUER)
        self.assertTrue(script.startswith("BEGIN;"))
        self.assertTrue(script.rstrip().endswith("COMMIT;"))
        self.assertIn("reserve_standalone_first_project", script)
        self.assertIn("installation identity postcondition failed", script)
        self.assertNotIn("DROP", script.upper())


class MigratedInstallationTests(DisposableDatabase):
    def test_convergence_establishes_identity_and_preserves_data(self):
        self.migrated_without_identity()
        self.assertEqual(identity.plan(self.run_sql(), INSTALLATION, identity.ISSUER)["action"], "CONVERGE")
        # The V106 trigger was never installed on the migrated database (the defect under repair).
        self.assertEqual(self.scalar("SELECT count(*) FROM pg_trigger WHERE tgname='reserve_standalone_first_project'"),
                         "0")

        outcome = identity.converge(self.run_sql(), INSTALLATION, identity.ISSUER)
        self.assertEqual(outcome["result"], "CONVERGED")
        self.assertEqual(self.scalar("SELECT installation_id || ' ' || issuer FROM devlog_installation.identity"),
                         f"{INSTALLATION} {identity.ISSUER}")
        self.assertEqual(self.scalar("SELECT pg_get_userbyid(nspowner) FROM pg_namespace "
                                     "WHERE nspname='devlog_installation'"), "devlog_bootstrap")
        self.assertEqual(self.scalar("SELECT has_table_privilege('devlog','devlog_installation.identity','SELECT')"),
                         "t")
        self.assertEqual(self.scalar("SELECT count(*) FROM pg_trigger WHERE tgname='reserve_standalone_first_project'"),
                         "1")
        # Preservation of existing projects and memberships.
        self.assertEqual(self.scalar(f"SELECT name FROM projects WHERE id='{PROJECT}'"), "migration-fixture")
        self.assertEqual(self.scalar(f"SELECT principal_id FROM project_memberships WHERE id='{MEMBERSHIP}'"),
                         "synthetic-existing-subject")
        # No fabricated receipt: the reservation is closed with NULL receipt columns.
        self.assertEqual(self.scalar("SELECT count(*) FILTER (WHERE operation_id IS NULL) || ',' || "
                                     "count(*) FILTER (WHERE operation_id IS NOT NULL) FROM standalone_first_project"),
                         "1,0")

    def test_repeated_convergence_is_idempotent(self):
        self.migrated_without_identity()
        identity.converge(self.run_sql(), INSTALLATION, identity.ISSUER)
        counts = ("SELECT (SELECT count(*) FROM devlog_installation.identity) || ',' || "
                  "(SELECT count(*) FROM standalone_first_project)")
        before = self.scalar(counts)
        again = identity.converge(self.run_sql(), INSTALLATION, identity.ISSUER)
        self.assertEqual(again["result"], "ALREADY_CONVERGED")
        self.assertEqual(before, self.scalar(counts))
        self.assertEqual(before, "1,1")

    def test_conflicting_existing_identity_is_refused_and_unchanged(self):
        self.migrated_without_identity()
        psql_as(self.container, "devlog_bootstrap", "devlog_ai",
                "\n".join(f"{s};" for s in identity.IDENTITY_STATEMENTS) + "\n"
                f"INSERT INTO devlog_installation.identity VALUES (true, '{OTHER_INSTALLATION}', '{identity.ISSUER}');\n")
        with self.assertRaisesRegex(identity.IdentityBlocked, "will not be overwritten"):
            identity.converge(self.run_sql(), INSTALLATION, identity.ISSUER)
        self.assertEqual(self.scalar("SELECT installation_id FROM devlog_installation.identity"), OTHER_INSTALLATION)

    def test_failed_convergence_rolls_back_completely(self):
        self.migrated_without_identity()
        broken = identity.converge_script(INSTALLATION, identity.ISSUER).replace("COMMIT;", "SELECT 1/0;\nCOMMIT;")
        with self.assertRaises(identity.IdentityBlocked):
            self.run_sql()(broken)
        self.assertEqual(self.scalar("SELECT to_regnamespace('devlog_installation') IS NULL"), "t")
        self.assertEqual(self.scalar("SELECT count(*) FROM pg_trigger WHERE tgname='reserve_standalone_first_project'"),
                         "0")
        self.assertEqual(identity.plan(self.run_sql(), INSTALLATION, identity.ISSUER)["action"], "CONVERGE")

    def test_first_project_eligibility_stays_closed_after_convergence(self):
        self.migrated_without_identity()
        identity.converge(self.run_sql(), INSTALLATION, identity.ISSUER)
        # Deleting every project must not reopen first-project setup on a migrated installation.
        psql_as(self.container, "devlog", "devlog_ai",
                "DELETE FROM project_memberships; DELETE FROM projects;\n"
                "INSERT INTO projects (id, name, slug, description, status, created_at, updated_at)\n"
                f"VALUES ('{PROJECT_B}', 'later', 'later', 'synthetic', 'ACTIVE', now(), now());\n")
        self.assertEqual(self.scalar("SELECT count(*) FROM standalone_first_project WHERE operation_id IS NULL"), "1")
        self.assertEqual(self.scalar("SELECT count(*) FROM standalone_first_project WHERE operation_id IS NOT NULL"),
                         "0")

    def test_owner_selection_refuses_two_memberships_on_one_project(self):
        self.migrated_without_identity()
        psql_as(self.container, "devlog", "devlog_ai",
                "INSERT INTO projects (id, name, slug, description, status, created_at, updated_at)\n"
                f"VALUES ('{PROJECT_B}', 'second', 'second', 'synthetic', 'ACTIVE', now(), now());\n"
                "INSERT INTO project_memberships (id, principal_id, project_id, role) VALUES\n"
                f"('{MEMBERSHIP_B}', 'second-subject', '{PROJECT}', 'PROJECT_OWNER');\n")
        with self.assertRaisesRegex(identity.IdentityBlocked, "two selected memberships"):
            identity.owner_selection_conflicts(self.run_sql(), [MEMBERSHIP, MEMBERSHIP_B])
        identity.owner_selection_conflicts(self.run_sql(), [MEMBERSHIP])


class NativeInitializationTests(DisposableDatabase):
    def test_native_initialization_is_already_converged_and_matches_migrated_contract(self):
        self.native_initialized()
        self.assertEqual(identity.plan(self.run_sql(), INSTALLATION, identity.ISSUER)["action"], "NOOP")
        self.assertEqual(identity.converge(self.run_sql(), INSTALLATION, identity.ISSUER)["result"],
                         "ALREADY_CONVERGED")
        native_definition = self.scalar("SELECT pg_get_functiondef('reserve_standalone_first_project'::regproc)")
        # The contract installed by convergence on a migrated database must be the same function.
        other = start_container(self.password)
        try:
            migrated = DisposableDatabase()
            migrated.container = other
            migrated.password = self.password
            migrated.migrated_without_identity()
            identity.converge(migrated.run_sql(), INSTALLATION, identity.ISSUER)
            migrated_definition = migrated.scalar(
                "SELECT pg_get_functiondef('reserve_standalone_first_project'::regproc)")
        finally:
            docker("rm", "-f", other, check=False)
        self.assertEqual(native_definition, migrated_definition)

    def test_init_script_identity_matches_canonical_statements(self):
        # postgres-init.sh keeps its own copy (it cannot import Python); whitespace-insensitive drift check.
        squeezed = re.sub(r"\s+", "", INIT_SCRIPT.read_text(encoding="utf-8"))
        for statement in identity.IDENTITY_STATEMENTS:
            self.assertIn(re.sub(r"\s+", "", statement), squeezed)


RC23_CORE_IMAGE = os.environ.get(
    "DEVLOG_RC23_CORE_IMAGE",
    "ghcr.io/hopeful117/devlog-ai-release-core@sha256:15a0bd5f8f225fdd6fe4783ab884415715e68ce271128b1114a0154fdf6df85a",
)
OWNED_PROJECT = "00000000-0000-4000-8000-00000000c002"
ORPHAN_PROJECT = "00000000-0000-4000-8000-00000000c001"
OWNER_A = "00000000-0000-4000-8000-00000000c011"
OWNER_B = "00000000-0000-4000-8000-00000000c012"
DESTINATION = "92cb6415-6593-49d5-9158-118e28c7f226"


def core_flyway_migrated(container: str) -> None:
    """Migrate with the real rc.23 Core's own Flyway (V1..V108) on a fresh database: no identity row,
    no reservation trigger. This is the migrated-install state, produced by the shipped application."""
    create_application_database(container)
    name = f"ops6-core-flyway-{uuid.uuid4().hex[:8]}"
    docker("run", "-d", "--name", name, "--network", f"container:{container}",
           "-e", "DB_URL=jdbc:postgresql://127.0.0.1:5432/devlog_ai", "-e", "DB_USERNAME=devlog",
           "-e", "DB_PASSWORD=test-only-devlog", "-e", f"DEVLOG_STANDALONE_INSTALLATION_ID={INSTALLATION}",
           "-e", f"KEYCLOAK_ISSUER_URI={identity.ISSUER}", "-e", "KEYCLOAK_AUDIENCE=devlog-core",
           "-e", "AI_ENGINE_BASE_URL=http://127.0.0.1:9", "-e", "DEVLOG_SERVICE_AUTH_SECRET=" + "x" * 64,
           RC23_CORE_IMAGE)
    try:
        deadline = time.time() + 400
        version = ""
        while time.time() < deadline:
            probe = subprocess.run(
                ["docker", "exec", "-u", "postgres", container, "psql", "-U", "devlog", "-d", "devlog_ai",
                 "-Atc", "select coalesce(max(version::int),0) from flyway_schema_history where success"],
                capture_output=True, text=True, check=False)
            version = probe.stdout.strip() if probe.returncode == 0 else version
            if version == "108":
                return
            time.sleep(5)
        raise RuntimeError(f"Core Flyway did not reach V108 (last version {version!r})")
    finally:
        docker("rm", "-f", name, check=False)


AI_ENGINE_IMAGE = os.environ.get(
    "DEVLOG_RC23_AI_ENGINE_IMAGE",
    "ghcr.io/hopeful117/devlog-ai-release-ai-engine@sha256:93ff4540775cee549eee6c4633514dc64488992e2ed3fdaad3e842f31807c7e4",
)
# Serves the issuer's OIDC discovery document and a JWK set holding one throwaway RSA public key (__JWKS__).
# The Core's JWT decoder reads the JWK set at bean creation: a 404 or an empty set aborts startup. The plan
# commands never verify a token, so the key signs nothing and is generated fresh for each test run.
DISCOVERY_PY = (
    "import http.server, json\n"
    "issuer = 'http://devlog.localhost:18084/realms/devlog'\n"
    "discovery = json.dumps({'issuer': issuer, 'jwks_uri': issuer + '/protocol/openid-connect/certs',\n"
    "  'authorization_endpoint': issuer + '/protocol/openid-connect/auth',\n"
    "  'token_endpoint': issuer + '/protocol/openid-connect/token',\n"
    "  'id_token_signing_alg_values_supported': ['RS256']}).encode()\n"
    "jwks = '__JWKS__'.encode()\n"
    "routes = {'/realms/devlog/.well-known/openid-configuration': discovery,\n"
    "  '/realms/devlog/protocol/openid-connect/certs': jwks}\n"
    "class Handler(http.server.BaseHTTPRequestHandler):\n"
    "    def do_GET(self):\n"
    "        body = routes.get(self.path)\n"
    "        if body is None:\n"
    "            self.send_response(404); self.end_headers(); return\n"
    "        self.send_response(200)\n"
    "        self.send_header('Content-Type', 'application/json')\n"
    "        self.send_header('Content-Length', str(len(body)))\n"
    "        self.end_headers(); self.wfile.write(body)\n"
    "http.server.ThreadingHTTPServer(('0.0.0.0', 18084), Handler).serve_forever()\n"
)


def throwaway_jwks() -> str:
    """A JWK set with one freshly generated RSA public key, derived with the host's openssl."""
    key = subprocess.run(["openssl", "genrsa", "2048"], capture_output=True, check=True).stdout
    modulus = subprocess.run(["openssl", "rsa", "-noout", "-modulus"], input=key,
                             capture_output=True, check=True).stdout.decode("ascii").strip()
    raw = bytes.fromhex(modulus.split("=", 1)[1])
    import base64
    n = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    return '{"keys": [{"kty": "RSA", "kid": "ops6-stub", "alg": "RS256", "use": "sig", "n": "' + n + '", "e": "AQAB"}]}'


def discovery_script() -> str:
    return DISCOVERY_PY.replace("__JWKS__", throwaway_jwks())


class CoreNetwork:
    """Private network: PostgreSQL, a stub OIDC discovery endpoint for the issuer, and the Core command."""

    def __init__(self, container: str):
        self.container = container
        self.network = f"ops6-net-{uuid.uuid4().hex[:8]}"
        self.disco = f"ops6-disco-{uuid.uuid4().hex[:8]}"

    def start(self) -> None:
        docker("network", "create", self.network)
        docker("network", "connect", self.network, self.container)
        docker("run", "-d", "--name", self.disco, "--network", self.network, "--entrypoint", "python3",
               AI_ENGINE_IMAGE, "-c", discovery_script())
        for _ in range(120):
            if self.disco_ready():
                return
            time.sleep(1)
        raise RuntimeError("OIDC discovery stub did not start")

    def disco_ready(self) -> bool:
        probe = subprocess.run(["docker", "run", "--rm", "--network", self.network, "--entrypoint", "wget",
                                RC23_CORE_IMAGE, "-q", "-O-",
                                "http://" + self.disco_name() + ":18084/realms/devlog/.well-known/openid-configuration"],
                               capture_output=True, text=True, timeout=120, check=False)
        return probe.returncode == 0 and "issuer" in probe.stdout

    def disco_name(self) -> str:
        return self.disco

    def address(self, name: str) -> str:
        inspected = docker("inspect", "-f",
                           "{{ (index .NetworkSettings.Networks \"" + self.network + "\").IPAddress }}", name)
        return inspected.stdout.decode("ascii").strip()

    def java(self, *args: str):
        database = self.address(self.container)
        disco = self.address(self.disco)
        environment = ["-e", f"DB_URL=jdbc:postgresql://{database}:5432/devlog_ai", "-e", "DB_USERNAME=devlog",
                       "-e", "DB_PASSWORD=test-only-devlog", "-e", f"DEVLOG_STANDALONE_INSTALLATION_ID={INSTALLATION}",
                       "-e", f"KEYCLOAK_ISSUER_URI={identity.ISSUER}", "-e", "KEYCLOAK_AUDIENCE=devlog-core",
                       "-e", "AI_ENGINE_BASE_URL=http://127.0.0.1:9", "-e", "DEVLOG_SERVICE_AUTH_SECRET=" + "x" * 64]
        # The image ENTRYPOINT is already ["java", "-jar", "/app/app.jar"]: pass only the command arguments.
        # Repeating the java invocation made the Core read "java" as the command and start the Spring server.
        return subprocess.run(
            ["docker", "run", "--rm", "--network", self.network, "--add-host",
             f"devlog.localhost:{disco}", *environment, RC23_CORE_IMAGE, *args],
            capture_output=True, text=True, timeout=150, check=False)

    def stop(self) -> None:
        docker("rm", "-f", self.disco, check=False)
        docker("network", "rm", self.network, check=False)


def core_image_available() -> bool:
    return docker("image", "inspect", RC23_CORE_IMAGE, check=False).returncode == 0


@unittest.skipUnless(core_image_available(), "rc.23 Core image is not available locally")
class JavaOwnershipPlanningTest(DisposableDatabase):
    def setUp(self) -> None:
        super().setUp()
        self.core = None

    def tearDown(self) -> None:
        if self.core is not None:
            self.core.stop()
        super().tearDown()

    def java(self, *args):
        return self.core.java(*args)

    def fixture(self) -> None:
        core_flyway_migrated(self.container)
        self.core = CoreNetwork(self.container)
        self.core.start()
        psql_as(self.container, "devlog", "devlog_ai",
                "INSERT INTO projects (id,name,slug,description,status,created_at,updated_at) VALUES "
                f"('{ORPHAN_PROJECT}','orphan','orphan','s','ACTIVE',now(),now()),"
                f"('{OWNED_PROJECT}','owned','owned','s','ACTIVE',now(),now());\n"
                "INSERT INTO project_memberships (id,principal_id,project_id,role) VALUES "
                f"('{OWNER_A}','owner-a','{OWNED_PROJECT}','PROJECT_OWNER'),"
                f"('{OWNER_B}','owner-b','{OWNED_PROJECT}','PROJECT_OWNER');\n")

    def test_java_plans_refuse_before_convergence(self) -> None:
        self.fixture()
        result = self.java("assign-project-owner", "plan", INSTALLATION, DESTINATION,
                              ORPHAN_PROJECT)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not initialized for standalone setup", result.stdout + result.stderr)

    def test_java_plans_are_valid_after_convergence(self) -> None:
        self.fixture()
        identity.converge(self.run_sql(), INSTALLATION, identity.ISSUER)
        assign = self.java("assign-project-owner", "plan", INSTALLATION, DESTINATION,
                              ORPHAN_PROJECT)
        self.assertEqual(assign.returncode, 0, assign.stdout[-600:] + assign.stderr[-600:])
        self.assertRegex(assign.stdout, r"[0-9a-f]{64}")
        recover = self.java("recover-project-owner", "plan", INSTALLATION, DESTINATION,
                               OWNER_A)
        self.assertEqual(recover.returncode, 0, recover.stdout[-600:] + recover.stderr[-600:])
        self.assertRegex(recover.stdout, r"[0-9a-f]{64}")
        # Plans only: no apply is run, so no ownership row changes.
        self.assertEqual(self.scalar(f"SELECT count(*) FROM project_ownership_grants"), "0")
        self.assertEqual(self.scalar(f"SELECT count(*) FROM project_owner_recoveries"), "0")

    def test_java_refuses_assignment_to_an_owned_project(self) -> None:
        self.fixture()
        identity.converge(self.run_sql(), INSTALLATION, identity.ISSUER)
        result = self.java("assign-project-owner", "plan", INSTALLATION, DESTINATION,
                              OWNED_PROJECT)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already has an owner", result.stdout + result.stderr)

    def test_java_plan_accepts_two_memberships_on_one_project_so_the_wrapper_guard_is_required(self) -> None:
        # Documents the Core defect: plan() validates per membership against the pre-state only.
        self.fixture()
        identity.converge(self.run_sql(), INSTALLATION, identity.ISSUER)
        result = self.java("recover-project-owner", "plan", INSTALLATION, DESTINATION,
                              OWNER_A, OWNER_B)
        self.assertEqual(result.returncode, 0, result.stdout[-600:] + result.stderr[-600:])


@unittest.skipUnless(core_image_available(), "rc.23 Core image is not available locally")
class HistoricalFlywayStageTest(DisposableDatabase):
    """Exercises the real target Flyway stage (verify_target_flyway_from_database) with the convergence hook.

    Real: the Core-Flyway-migrated disposable database, the real Flyway history read and checksum
    validation against the repository migrations, and the real identity convergence. Patched: only the
    operation journal, the host container lookups and the secret read, which need a live installation.
    """

    def run_stage(self, *, preseed_conflict=None):
        import historical_migration as migration

        core_flyway_migrated(self.container)
        if preseed_conflict is not None:
            # A different, already-converged identity: the stage must refuse rather than overwrite it.
            identity.converge(self.run_sql(), preseed_conflict, identity.ISSUER)
        advanced, evidence, blocked = [], {}, []
        record = {"operationId": "op-1", "lastProvenStage": "TARGET_STARTED", "migration": "POSSIBLE",
                  "outcome": "IN_PROGRESS", "targetManifestSha256": "a" * 64}
        lock_path = Path(tempfile.mkstemp()[1])
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: lock_path.unlink(missing_ok=True))
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))

        def capture_advance(_root, _record, stage, **kwargs):
            advanced.append(stage)

        def capture_evidence(_root, _operation, name, value):
            evidence[name] = value
            return name

        patches = [
            mock.patch.object(migration, "_target_installation", return_value=(INSTALLATION, {"CORE_IMAGE": "x"})),
            mock.patch.object(migration, "wait_for_target_health", return_value=None),
            mock.patch.object(migration, "_target_service_rows", return_value=[
                {"Config": {"Labels": {"com.docker.compose.service": "postgres"}}, "Id": self.container}]),
            mock.patch.object(migration, "read_evidence", return_value={
                "targetLatestVersion": "108", "forwardVersions": ["106", "107", "108"]}),
            mock.patch.object(migration, "_read_installation_secret", return_value=self.password),
            mock.patch.object(migration, "_maintenance_lock", side_effect=lambda r, n: os.open(lock_path, os.O_RDONLY)),
            mock.patch.object(migration, "read_operation_record", return_value=record),
            mock.patch.object(migration, "advance_operation_record", side_effect=capture_advance),
            mock.patch.object(migration, "write_evidence", side_effect=capture_evidence),
            mock.patch.object(migration, "mark_operation_uncertain",
                              side_effect=lambda *a, **k: blocked.append(True)),
            mock.patch.object(migration, "target_image_flyway_migrations",
                              side_effect=lambda image: migration.flyway_migration_inventory(MIGRATIONS)),
            mock.patch.object(migration.installation_identity, "verify_container_identity",
                              return_value={}),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        return migration, root, advanced, evidence

    def test_stage_converges_identity_before_recording_flyway_verified(self):
        migration, root, advanced, evidence = self.run_stage()
        result = migration.verify_target_flyway_from_database(root, "op-1")
        self.assertEqual(result["installationIdentity"], "CONVERGED")
        self.assertEqual(advanced, ["FLYWAY_VERIFIED"])
        self.assertIn("installation-identity.json", evidence)
        self.assertEqual(evidence["installation-identity.json"]["result"], "CONVERGED")
        self.assertEqual(self.scalar("SELECT installation_id || ' ' || issuer FROM devlog_installation.identity"),
                         f"{INSTALLATION} {identity.ISSUER}")

    def test_stage_is_idempotent_on_a_repeated_run(self):
        migration, root, advanced, evidence = self.run_stage()
        migration.verify_target_flyway_from_database(root, "op-1")
        advanced.clear()
        result = migration.verify_target_flyway_from_database(root, "op-1")
        self.assertEqual(result["installationIdentity"], "ALREADY_CONVERGED")
        self.assertEqual(advanced, ["FLYWAY_VERIFIED"])

    def test_conflicting_identity_stops_the_stage_before_acceptance(self):
        migration, root, advanced, evidence = self.run_stage(preseed_conflict=OTHER_INSTALLATION)
        with self.assertRaisesRegex(migration.MigrationBlocked, "could not be established"):
            migration.verify_target_flyway_from_database(root, "op-1")
        self.assertNotIn("FLYWAY_VERIFIED", advanced)
        self.assertEqual(self.scalar("SELECT installation_id FROM devlog_installation.identity"), OTHER_INSTALLATION)


if __name__ == "__main__":
    unittest.main()
