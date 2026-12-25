"""Installation identity: canonical definition, assessment and bounded convergence (Story 0297).

Operations owns establishment of the database installation identity; Java Core only validates it
(FirstProjectProvisioning, ProjectOwnershipAssignmentService, ProjectOwnerRecoveryService).

Native standalone installs create the identity schema in postgres-init.sh on a fresh volume, before
Flyway runs V106. Historical migrations never run that script, so a migrated database has Flyway
V1-V108 applied but no identity. The V106 first-project reservation trigger is also missing there,
because V106 installs it only when the identity already exists.

This module is the single canonical definition of the identity schema and of the V106 reservation
contract, plus the read-only assessment and the one bounded, transactional, idempotent convergence
that establishes them for a migrated database. It refuses every conflicting or ambiguous state and
never overwrites an existing identity.

Convergence never fabricates a first-project receipt. For a migrated database it closes first-project
eligibility with a reservation row whose receipt columns are NULL, which Core already treats as
"closed, no receipt". The reservation trigger is installed as V106 defines it.

The module is shipped in the operations bundle and imported only by the selected operations version,
so it depends on the standard library alone.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import tempfile

import sys  # installed manager directories stay immutable: no bytecode is written beside them
sys.dont_write_bytecode = True
ISSUER = "http://devlog.localhost:18084/realms/devlog"
INSTALLATION = re.compile(r"devlog-[0-9a-f]{16}")
DATABASE = "devlog_ai"
APPLICATION_ROLE = "devlog"
RESERVATION_FUNCTION = "reserve_standalone_first_project"
RESERVATION_TRIGGER = "reserve_standalone_first_project"

# Canonical identity schema. postgres-init.sh cannot import this module (it runs inside the initdb
# entrypoint), so it keeps its own copy. tests/test_installation_identity.py compares the two.
IDENTITY_STATEMENTS = (
    "CREATE SCHEMA devlog_installation",
    "CREATE TABLE devlog_installation.identity ("
    "singleton BOOLEAN PRIMARY KEY DEFAULT true CHECK (singleton), "
    "installation_id TEXT NOT NULL, issuer TEXT NOT NULL)",
    f"GRANT USAGE ON SCHEMA devlog_installation TO {APPLICATION_ROLE}",
    f"GRANT SELECT ON devlog_installation.identity TO {APPLICATION_ROLE}",
)

# Identical to the V106 DO block that installs the reservation contract on a native install.
# Created only when absent, so repeated execution is safe.
RESERVATION_CONTRACT = f"""
DO $reservation$
BEGIN
    IF to_regproc('{RESERVATION_FUNCTION}') IS NULL THEN
        CREATE FUNCTION {RESERVATION_FUNCTION}() RETURNS trigger LANGUAGE plpgsql
        SET search_path = pg_catalog, public
        AS $function$
        BEGIN
            INSERT INTO public.standalone_first_project DEFAULT VALUES ON CONFLICT DO NOTHING;
            RETURN NEW;
        END;
        $function$;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger
                   WHERE tgname = '{RESERVATION_TRIGGER}'
                     AND tgrelid = 'public.projects'::regclass AND NOT tgisinternal) THEN
        CREATE TRIGGER {RESERVATION_TRIGGER} AFTER INSERT ON projects FOR EACH ROW
            EXECUTE FUNCTION {RESERVATION_FUNCTION}();
    END IF;
END;
$reservation$;
"""

# Closes first-project eligibility for a migrated database without a receipt. A row with NULL receipt
# columns passes the V106 CHECK (num_nonnulls = 0) and makes FirstProjectProvisioning refuse.
CLOSE_RESERVATION = (
    "INSERT INTO public.standalone_first_project DEFAULT VALUES ON CONFLICT DO NOTHING"
)

ASSESS_SQL = """
SELECT json_build_object(
  'database', current_database(),
  'currentUser', current_user,
  'currentUserSuperuser', (SELECT rolsuper FROM pg_roles WHERE rolname = current_user),
  'identitySchemaExists', to_regnamespace('devlog_installation') IS NOT NULL,
  'identitySchemaOwner', (SELECT pg_get_userbyid(nspowner) FROM pg_namespace
                          WHERE nspname = 'devlog_installation'),
  'identityTableExists', to_regclass('devlog_installation.identity') IS NOT NULL,
  'identityTableOwner', (SELECT pg_get_userbyid(relowner) FROM pg_class
                         WHERE oid = to_regclass('devlog_installation.identity')),
  'identityColumns', (SELECT json_agg(json_build_array(column_name, data_type, is_nullable)
                                      ORDER BY ordinal_position)
                      FROM information_schema.columns
                      WHERE table_schema = 'devlog_installation' AND table_name = 'identity'),
  'identityPrimaryKey', (SELECT string_agg(a.attname, ',' ORDER BY a.attnum)
                         FROM pg_constraint c
                         JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY (c.conkey)
                         WHERE c.conrelid = to_regclass('devlog_installation.identity')
                           AND c.contype = 'p'),
  'applicationSchemaUsage', CASE WHEN to_regnamespace('devlog_installation') IS NULL THEN false
                                 ELSE has_schema_privilege('{role}', 'devlog_installation', 'USAGE') END,
  'applicationTableSelect', CASE WHEN to_regclass('devlog_installation.identity') IS NULL THEN false
                                 ELSE has_table_privilege('{role}', to_regclass('devlog_installation.identity'), 'SELECT') END,
  'v106Table', to_regclass('standalone_first_project') IS NOT NULL,
  'v107Table', to_regclass('project_owner_recoveries') IS NOT NULL,
  'v108Table', to_regclass('project_ownership_grants') IS NOT NULL,
  'reservationFunction', to_regproc('{fn}') IS NOT NULL,
  'reservationTrigger', EXISTS (SELECT 1 FROM pg_trigger
                                WHERE tgname = '{fn}' AND tgrelid = 'public.projects'::regclass
                                  AND NOT tgisinternal),
  'projectCount', (SELECT count(*) FROM projects)
)::text;
""".format(role=APPLICATION_ROLE, fn=RESERVATION_TRIGGER)

IDENTITY_ROWS_SQL = (
    "SELECT json_agg(json_build_array(singleton, installation_id, issuer))::text "
    "FROM devlog_installation.identity;"
)
RESERVATION_ROWS_SQL = (
    "SELECT json_build_object('rows', count(*), "
    "'receipts', count(*) FILTER (WHERE operation_id IS NOT NULL), "
    "'closedWithoutReceipt', count(*) FILTER (WHERE operation_id IS NULL))::text "
    "FROM standalone_first_project;"
)


class IdentityBlocked(RuntimeError):
    """A refusal. The message names the state and never contains a secret."""


def validate_inputs(installation: str, issuer: str) -> None:
    """Shape checks only. Identity is established by the database assessment, not by patterns."""
    if not INSTALLATION.fullmatch(installation or ""):
        raise IdentityBlocked("installation identity is not a supported standalone identifier")
    if issuer != ISSUER:
        raise IdentityBlocked("configured issuer does not match the standalone issuer")


def assessment_fields(raw: str) -> dict:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as error:
        raise IdentityBlocked("database assessment is malformed") from error
    if not isinstance(value, dict):
        raise IdentityBlocked("database assessment is malformed")
    return value


def decide(assessment: dict, rows: list | None, reservation: dict | None,
           installation: str, issuer: str) -> str:
    """Return NOOP, CONVERGE, or raise IdentityBlocked. Pure: no SQL, so it is unit-testable.

    rows: identity rows as [singleton, installation_id, issuer], or None when the table is absent.
    reservation: counts from standalone_first_project, or None when the table is absent.
    """
    if assessment.get("database") != DATABASE:
        raise IdentityBlocked("connected database is not the DevLog application database")
    if assessment.get("currentUserSuperuser") is not True:
        raise IdentityBlocked("convergence requires the installation bootstrap superuser")
    for key in ("v106Table", "v107Table", "v108Table"):
        if assessment.get(key) is not True:
            raise IdentityBlocked(f"database is not at the required migration state ({key} missing)")

    schema_exists = assessment.get("identitySchemaExists") is True
    table_exists = assessment.get("identityTableExists") is True
    if not schema_exists and not table_exists:
        if reservation and reservation.get("receipts", 0) > 0:
            raise IdentityBlocked("a first-project receipt exists without an installation identity; "
                                  "the database is ambiguous and nothing was changed")
        return "CONVERGE"
    if not (schema_exists and table_exists):
        raise IdentityBlocked("installation identity schema and table are partially present; "
                              "nothing was changed")

    owner = assessment.get("identitySchemaOwner")
    if owner != assessment.get("currentUser") or assessment.get("identityTableOwner") != owner:
        raise IdentityBlocked("installation identity ownership does not match the bootstrap owner")
    expected_columns = [["singleton", "boolean", "NO"], ["installation_id", "text", "NO"],
                        ["issuer", "text", "NO"]]
    if assessment.get("identityColumns") != expected_columns or \
            assessment.get("identityPrimaryKey") != "singleton":
        raise IdentityBlocked("installation identity table structure is not the supported definition")
    if assessment.get("applicationSchemaUsage") is not True or \
            assessment.get("applicationTableSelect") is not True:
        raise IdentityBlocked("installation identity permissions are not the supported grants")
    if rows is None or len(rows) != 1:
        raise IdentityBlocked("installation identity cardinality is not exactly one row")
    singleton, stored_installation, stored_issuer = rows[0]
    if singleton is not True:
        raise IdentityBlocked("installation identity singleton is invalid")
    if stored_installation != installation or stored_issuer != issuer:
        raise IdentityBlocked("existing installation identity conflicts with the configured identity; "
                              "it will not be overwritten")
    if reservation and reservation.get("receipts", 0) > 0 and not assessment.get("reservationTrigger"):
        raise IdentityBlocked("first-project reservation trigger is missing for a recorded setup")
    return "NOOP"


def converge_script(installation: str, issuer: str) -> str:
    """One transaction: guard, establish identity, install the V106 contract, verify, commit."""
    validate_inputs(installation, issuer)
    statements = "\n".join(f"{statement};" for statement in IDENTITY_STATEMENTS)
    return "\n".join([
        "BEGIN;",
        "SET LOCAL lock_timeout = '10s';",
        "LOCK TABLE projects, standalone_first_project IN SHARE ROW EXCLUSIVE MODE;",
        "DO $guard$ BEGIN",
        "  IF to_regnamespace('devlog_installation') IS NOT NULL"
        " OR to_regclass('devlog_installation.identity') IS NOT NULL THEN",
        "    RAISE EXCEPTION 'installation identity changed during convergence';",
        "  END IF;",
        "  IF EXISTS (SELECT 1 FROM standalone_first_project WHERE operation_id IS NOT NULL) THEN",
        "    RAISE EXCEPTION 'first-project receipt changed during convergence';",
        "  END IF;",
        "END $guard$;",
        statements + ";",
        f"INSERT INTO devlog_installation.identity (singleton, installation_id, issuer) "
        f"VALUES (true, '{installation}', '{issuer}');",
        RESERVATION_CONTRACT,
        CLOSE_RESERVATION + ";",
        "DO $verify$ BEGIN",
        "  IF (SELECT count(*) FROM devlog_installation.identity) <> 1"
        f" OR NOT EXISTS (SELECT 1 FROM devlog_installation.identity WHERE singleton"
        f" AND installation_id = '{installation}' AND issuer = '{issuer}') THEN",
        "    RAISE EXCEPTION 'installation identity postcondition failed';",
        "  END IF;",
        f"  IF NOT has_schema_privilege('{APPLICATION_ROLE}', 'devlog_installation', 'USAGE')"
        f" OR NOT has_table_privilege('{APPLICATION_ROLE}', 'devlog_installation.identity', 'SELECT') THEN",
        "    RAISE EXCEPTION 'installation identity grant postcondition failed';",
        "  END IF;",
        f"  IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = '{RESERVATION_TRIGGER}'"
        " AND tgrelid = 'public.projects'::regclass AND NOT tgisinternal) THEN",
        "    RAISE EXCEPTION 'first-project reservation trigger postcondition failed';",
        "  END IF;",
        "  IF NOT EXISTS (SELECT 1 FROM standalone_first_project WHERE singleton"
        " AND operation_id IS NULL) THEN",
        "    RAISE EXCEPTION 'first-project eligibility postcondition failed';",
        "  END IF;",
        "END $verify$;",
        "COMMIT;",
        "",
    ])


def assess(run_sql) -> dict:
    """Read-only assessment. run_sql(statement) returns stdout text; raises on a database error."""
    fields = assessment_fields(run_sql(ASSESS_SQL))
    rows = None
    reservation = None
    if fields.get("identityTableExists") is True:
        raw = run_sql(IDENTITY_ROWS_SQL).strip()
        rows = json.loads(raw) if raw and raw != "null" else []
    if fields.get("v106Table") is True:
        reservation = json.loads(run_sql(RESERVATION_ROWS_SQL))
    return {"fields": fields, "rows": rows, "reservation": reservation}


def plan(run_sql, installation: str, issuer: str) -> dict:
    validate_inputs(installation, issuer)
    observed = assess(run_sql)
    action = decide(observed["fields"], observed["rows"], observed["reservation"], installation, issuer)
    return {"action": action, "observed": observed}


def converge(run_sql, installation: str, issuer: str) -> dict:
    """Plan, then apply one transactional script only when the plan says CONVERGE."""
    before = plan(run_sql, installation, issuer)
    if before["action"] == "NOOP":
        return {"result": "ALREADY_CONVERGED", "before": before, "after": None}
    run_sql(converge_script(installation, issuer))
    after = plan(run_sql, installation, issuer)
    if after["action"] != "NOOP":
        raise IdentityBlocked("post-convergence assessment did not establish the identity")
    return {"result": "CONVERGED", "before": before, "after": after}


# ---- Least-privilege role model (Story 0297, Phase 10 requirement) ---------------------------------
#
# Historical installs created the application role as the initdb superuser (POSTGRES_USER=devlog), so
# devlog was SUPERUSER and could alter the identity table, the cluster and the keycloak database. The
# application role must not hold any of those attributes. Ownership-derived privileges (objects owned by
# devlog) are reported, not changed here: moving object ownership is a separate, larger correction.

BOOTSTRAP_ROLE = "devlog_bootstrap"
KEYCLOAK_DATABASE = "keycloak"
POSTGRES_DATABASE = "postgres"
# PostgreSQL BOOTSTRAP_SUPERUSERID: the role created by initdb (POSTGRES_USER). It cannot be demoted.
BOOTSTRAP_SUPERUSER_OID = 10
ROLE_ATTRIBUTES_REQUIRED = {"superuser": False, "createdb": False, "createrole": False, "bypassrls": False}

ROLE_ASSESS_SQL = """
SELECT json_build_object(
  'database', current_database(),
  'currentUser', current_user,
  'currentUserSuperuser', (SELECT rolsuper FROM pg_roles WHERE rolname = current_user),
  'applicationRoleExists', EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}'),
  'applicationRoleBootstrapSuperuser', EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}'
                                              AND oid = {bootstrap_oid}),
  'applicationRole', (SELECT json_build_object('superuser', rolsuper, 'createdb', rolcreatedb,
                        'createrole', rolcreaterole, 'bypassrls', rolbypassrls,
                        'replication', rolreplication)
                      FROM pg_roles WHERE rolname = '{role}'),
  'keycloakDatabaseExists', EXISTS (SELECT 1 FROM pg_database WHERE datname = '{keycloak}'),
  'keycloakDatabaseOwner', (SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = '{keycloak}'),
  'publicConnectKeycloak', EXISTS (SELECT 1 FROM pg_database d,
                                   aclexplode(coalesce(d.datacl, acldefault('d', d.datdba))) a
                                   WHERE d.datname = '{keycloak}' AND a.grantee = 0
                                     AND a.privilege_type = 'CONNECT'),
  'applicationConnectKeycloak', EXISTS (SELECT 1 FROM pg_database d
                                        WHERE d.datname = '{keycloak}'
                                          AND has_database_privilege('{role}', d.oid, 'CONNECT')),
  'postgresDatabaseOwner', (SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = '{postgres}'),
  'applicationOwnedDatabases', (SELECT json_agg(datname ORDER BY datname) FROM pg_database
                                WHERE datdba = (SELECT oid FROM pg_roles WHERE rolname = '{role}'))
)::text;
""".format(role=APPLICATION_ROLE, keycloak=KEYCLOAK_DATABASE, postgres=POSTGRES_DATABASE,
           bootstrap_oid=BOOTSTRAP_SUPERUSER_OID)

# One transaction. Idempotent: every statement is safe to repeat. ALTER ROLE runs as the bootstrap
# superuser, which the convergence precondition already requires.
ROLE_HARDEN_SCRIPT = "\n".join([
    "BEGIN;",
    "SET LOCAL lock_timeout = '10s';",
    f"ALTER ROLE {APPLICATION_ROLE} NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;",
    "DO $keycloak$ BEGIN",
    f"  IF EXISTS (SELECT 1 FROM pg_database WHERE datname = '{KEYCLOAK_DATABASE}') THEN",
    f"    REVOKE CONNECT ON DATABASE {KEYCLOAK_DATABASE} FROM PUBLIC;",
    "  END IF;",
    "END $keycloak$;",
    f"ALTER DATABASE {POSTGRES_DATABASE} OWNER TO {BOOTSTRAP_ROLE};",
    "DO $verify$ BEGIN",
    f"  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APPLICATION_ROLE}' AND"
    " (rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls)) THEN",
    "    RAISE EXCEPTION 'application role attribute postcondition failed';",
    "  END IF;",
    f"  IF EXISTS (SELECT 1 FROM pg_database d, aclexplode(coalesce(d.datacl, acldefault('d', d.datdba))) a"
    f" WHERE d.datname = '{KEYCLOAK_DATABASE}' AND a.grantee = 0 AND a.privilege_type = 'CONNECT') THEN",
    "    RAISE EXCEPTION 'keycloak database is still connectable by PUBLIC';",
    "  END IF;",
    f"  IF NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = '{POSTGRES_DATABASE}'"
    f" AND datdba = (SELECT oid FROM pg_roles WHERE rolname = '{BOOTSTRAP_ROLE}')) THEN",
    "    RAISE EXCEPTION 'postgres database owner postcondition failed';",
    "  END IF;",
    "END $verify$;",
    "COMMIT;",
    "",
])


ROLE_HARDEN_SCRIPT_SHA256 = hashlib.sha256(ROLE_HARDEN_SCRIPT.encode("utf-8")).hexdigest()

def assess_roles(run_sql) -> dict:
    """Read-only role assessment. run_sql(statement) returns stdout text; raises on a database error."""
    return {"fields": assessment_fields(run_sql(ROLE_ASSESS_SQL))}


def decide_roles(fields: dict) -> str:
    """Return NOOP when the role model holds, HARDEN when it must be applied, or raise IdentityBlocked.
    Pure: no SQL, so it is unit-testable."""
    if fields.get("database") != DATABASE:
        raise IdentityBlocked("connected database is not the DevLog application database")
    if fields.get("currentUserSuperuser") is not True or fields.get("currentUser") != BOOTSTRAP_ROLE:
        raise IdentityBlocked("role hardening requires the installation bootstrap superuser")
    if fields.get("applicationRoleExists") is not True or not isinstance(fields.get("applicationRole"), dict):
        raise IdentityBlocked("application role is missing; role hardening refuses to continue")
    if fields.get("applicationRoleBootstrapSuperuser") is True:
        raise IdentityBlocked(
            "UNSUPPORTED_BOOTSTRAP_SUPERUSER: the application role "
            f"'{APPLICATION_ROLE}' is the PostgreSQL bootstrap superuser (oid {BOOTSTRAP_SUPERUSER_OID}, created by "
            "initdb). PostgreSQL cannot demote it, so role hardening is refused before any confirmation, backup or "
            "mutation. Nothing was changed. Remedy: a PostgreSQL role transition or a restore into a fresh "
            "cluster initialized with a non-application bootstrap role; harden-roles cannot perform either.")
    if fields.get("keycloakDatabaseExists") is True and fields.get("keycloakDatabaseOwner") == APPLICATION_ROLE:
        raise IdentityBlocked("application role owns the keycloak database; ownership is ambiguous "
                              "and nothing was changed")
    if fields.get("postgresDatabaseOwner") not in (BOOTSTRAP_ROLE, APPLICATION_ROLE):
        raise IdentityBlocked("postgres maintenance database has an unexpected owner; nothing was changed")
    attributes = fields["applicationRole"]
    attributes_hold = all(attributes.get(key) is value for key, value in ROLE_ATTRIBUTES_REQUIRED.items())
    if attributes_hold and fields.get("publicConnectKeycloak") is False \
            and fields.get("postgresDatabaseOwner") == BOOTSTRAP_ROLE:
        return "NOOP"
    return "HARDEN"


# Databases a historical superuser application role may own (the initdb-era ownership pattern). Any other
# owned database is an unknown ownership state and is refused.
HISTORICAL_OWNED_DATABASES = ("devlog_ai", "postgres")
HISTORICAL_SUPERUSER = "HISTORICAL_SUPERUSER"
COMPLIANT = "COMPLIANT"


def classify_roles(fields: dict) -> str:
    """Classify a restored role model: COMPLIANT, HISTORICAL_SUPERUSER, or raise IdentityBlocked.

    Anything not positively identified is refused. A recognized historical model is a superuser application
    role owning only the historical databases, with replication off and every other precondition of
    decide_roles satisfied. Pure: no SQL."""
    decision = decide_roles(fields)
    attributes = fields["applicationRole"]
    if attributes.get("replication") is not False:
        raise IdentityBlocked("application role replication attribute is set or unknown; nothing was changed")
    if decision == "NOOP":
        return COMPLIANT
    owned = set(fields.get("applicationOwnedDatabases") or [])
    if attributes.get("superuser") is True and owned <= set(HISTORICAL_OWNED_DATABASES):
        return HISTORICAL_SUPERUSER
    # Installations initialized before postgres-init.sh closed the keycloak database: only that access deviates.
    if fields.get("publicConnectKeycloak") is True \
            and decide_roles({**fields, "publicConnectKeycloak": False}) == "NOOP":
        raise IdentityBlocked(
            "KEYCLOAK_DATABASE_OPEN_TO_PUBLIC: the backup comes from an installation whose keycloak database "
            "still accepts connections from every role, because harden-roles was never applied to it. Nothing "
            "was changed. Remedy: run harden-roles on the source installation, then take a new backup and "
            "restore that one. Backups taken before the hardening, including the one harden-roles takes "
            "itself, stay refused.")
    raise IdentityBlocked("application role state is neither the compliant model nor the recognized historical "
                          "superuser model; nothing was changed")


def normalize_recovered_roles(run_sql, authorized: bool) -> dict:
    """Recovery-destination policy (Story 0297). Never touches the source backup; runs only on the isolated
    destination. A compliant role model is preserved and not mutated. A recognized historical superuser model
    is normalized only when the operator explicitly authorized it. Everything else fails closed."""
    observed = assess_roles(run_sql)
    classification = classify_roles(observed["fields"])
    if classification == COMPLIANT:
        return {"classification": classification, "action": "PRESERVED_COMPLIANT", "before": observed,
                "after": None}
    if not authorized:
        raise IdentityBlocked("the recovered backup carries the historical superuser role model; restore it with "
                              "explicit normalization authorization to normalize the isolated destination")
    outcome = harden_roles(run_sql)
    return {"classification": classification, "action": "NORMALIZED_HISTORICAL", "before": observed,
            "after": outcome["after"], "result": outcome["result"]}


def harden_roles(run_sql) -> dict:
    """Plan, then apply ROLE_HARDEN_SCRIPT only when the plan says HARDEN; verify the postcondition."""
    observed = assess_roles(run_sql)
    before = {"action": decide_roles(observed["fields"]), "observed": observed}
    if before["action"] == "NOOP":
        return {"result": "ALREADY_HARDENED", "before": before, "after": None}
    run_sql(ROLE_HARDEN_SCRIPT)
    after = assess_roles(run_sql)
    if decide_roles(after["fields"]) != "NOOP":
        raise IdentityBlocked("post-hardening assessment did not establish the least-privilege role model")
    return {"result": "HARDENED", "before": before, "after": {"action": "NOOP", "observed": after}}


# ---- Secret-safe PostgreSQL access over the installation's bootstrap credential ----------------

def read_bootstrap_password(root: Path) -> str:
    directory = root / "secrets"
    path = directory / "postgres-bootstrap"
    if directory.is_symlink() or path.is_symlink() or not path.is_file():
        raise IdentityBlocked("bootstrap database secret is missing or unsafe")
    info = path.stat(follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o077 or info.st_size > 4096):
        raise IdentityBlocked("bootstrap database secret permissions are unsafe")
    value = path.read_bytes().decode("ascii", "strict").rstrip("\n")
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise IdentityBlocked("bootstrap database secret does not match the release secret contract")
    return value


def postgres_container(installation: str) -> str:
    """The one running postgres service of this installation, verified from container labels."""
    listed = subprocess.run(
        ["docker", "container", "ls", "--quiet", "--filter",
         f"label=com.docker.compose.project={installation}",
         "--filter", "label=com.docker.compose.service=postgres"],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
    )
    ids = listed.stdout.decode("ascii", "strict").split() if listed.returncode == 0 else []
    if len(ids) != 1:
        raise IdentityBlocked("exactly one running PostgreSQL container for this installation is required")
    return ids[0]


def verify_container_identity(installation: str, issuer: str, *, compose_project: str | None = None) -> dict:
    """Verify the running core and postgres containers belong to this installation and issuer."""
    project = installation if compose_project is None else compose_project
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}", project):
        raise IdentityBlocked("Compose project identity is malformed")
    services = {}
    for service in ("core", "postgres"):
        listed = subprocess.run(
            ["docker", "container", "ls", "--quiet", "--filter",
             f"label=com.docker.compose.project={project}",
             "--filter", f"label=com.docker.compose.service={service}"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        ids = listed.stdout.decode("ascii", "strict").split() if listed.returncode == 0 else []
        if len(ids) != 1:
            raise IdentityBlocked(f"exactly one running {service} container is required")
        inspected = subprocess.run(["docker", "container", "inspect", ids[0]],
                                   stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False)
        if inspected.returncode:
            raise IdentityBlocked(f"{service} container could not be inspected")
        row = json.loads(inspected.stdout)[0]
        if row.get("State", {}).get("Running") is not True:
            raise IdentityBlocked(f"{service} container is not running")
        if project != installation and service == "postgres" and not any(
                mount.get("Type") == "volume" and mount.get("Name") == f"{project}_postgres-data"
                and mount.get("Destination") == "/var/lib/postgresql/data" for mount in row.get("Mounts", [])):
            raise IdentityBlocked("running PostgreSQL is not attached to its bound data volume")
        services[service] = {"id": ids[0][:12], "env": dict(
            item.split("=", 1) for item in row.get("Config", {}).get("Env", []) if "=" in item)}
    core_env = services["core"]["env"]
    if (core_env.get("DEVLOG_STANDALONE_INSTALLATION_ID") != installation
            or core_env.get("KEYCLOAK_ISSUER_URI") != issuer):
        raise IdentityBlocked("running core configuration does not match the installation identity and issuer")
    return {service: value["id"] for service, value in services.items()}


def psql_runner(root: Path, container: str, password: str):
    """Returns run_sql(statement) over the container's non-loopback address, scram-authenticated."""
    script = (
        'IFS= read -r PGPASSWORD; export PGPASSWORD; '
        'address=$(hostname -i | tr " " "\\n" | grep -v "^127[.]" | grep -v ":" | head -n 1); '
        '[ -n "$address" ] || exit 3; '
        f'exec psql -X -h "$address" -U devlog_bootstrap -d {shlex.quote(DATABASE)} '
        '-v ON_ERROR_STOP=1 -Atq -f -'
    )

    def run_sql(statement: str) -> str:
        try:
            completed = subprocess.run(
                ["docker", "exec", "-i", container, "bash", "-ec", script],
                input=password.encode("ascii") + b"\n" + statement.encode("utf-8"),
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise IdentityBlocked("PostgreSQL command could not run") from error
        if completed.returncode:
            detail = completed.stderr.decode("utf-8", "replace")
            detail = detail.replace(password, "[redacted]")[-400:]
            raise IdentityBlocked(f"PostgreSQL command failed (exit {completed.returncode}): {detail}")
        return completed.stdout.decode("utf-8", "strict")

    return run_sql


def owner_selection_conflicts(run_sql, membership_ids: list[str]) -> None:
    """Refuse a V107 selection that names two memberships of one project (Story 0297 defect).

    Core validates each membership against the pre-state only, so a selection with two owner
    memberships on one project passes plan() and then violates uk_project_membership_principal_project
    during apply(). Refusing here keeps the operator workflow from reaching that path. Core stays
    unchanged, and its validation is not weakened.
    """
    if not membership_ids or len(membership_ids) > 64:
        raise IdentityBlocked("select between 1 and 64 memberships")
    for value in membership_ids:
        if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", value):
            raise IdentityBlocked("a selected membership identifier is malformed")
    listed = ",".join(f"'{value}'" for value in membership_ids)
    raw = run_sql(
        "SELECT COALESCE(json_agg(json_build_array(project_id, cnt))::text, '[]') FROM ("
        f"SELECT project_id, count(*) AS cnt FROM project_memberships WHERE id IN ({listed}) "
        "GROUP BY project_id) grouped;"
    ).strip()
    rows = json.loads(raw)
    if any(row[1] > 1 for row in rows):
        raise IdentityBlocked(
            "two selected memberships belong to one project; V107 recovery moves one owner membership "
            "per project. Select a single membership for each project; nothing was changed")


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("assess").add_argument("root")
    commands.add_parser("owner-selection").add_argument("root")
    commands.choices["owner-selection"].add_argument("memberships", nargs="+")
    args = parser.parse_args(argv)
    try:
        root = Path(args.root).resolve(strict=True)
        installation = (root / ".project").read_text(encoding="ascii").strip()
    except (OSError, UnicodeError) as error:
        raise IdentityBlocked("installation root or identity file is missing or unreadable") from error
    project = installation
    if any(os.path.lexists(root / name) for name in (".compose-project", ".fresh-cutover-target.json")):
        spec = importlib.util.spec_from_file_location(
            "devlog_ownership_runtime", Path(__file__).with_name("runtime_identity.py"))
        runtime = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runtime)
        try:
            project = runtime.released_binding(root, installation, verify_volumes=True)["project"]
        except runtime.RuntimeIdentityError as error:
            raise IdentityBlocked(str(error)) from error
    container = postgres_container(project)
    verify_container_identity(installation, ISSUER, compose_project=project)
    run_sql = psql_runner(root, container, read_bootstrap_password(root))
    if args.command == "assess":
        result = plan(run_sql, installation, ISSUER)
        print(json.dumps({"action": result["action"]}, sort_keys=True))
    else:
        owner_selection_conflicts(run_sql, args.memberships)
        print(json.dumps({"result": "SELECTION_ACCEPTED"}, sort_keys=True))
    return 0


def write_evidence(root: Path, evidence: dict) -> Path:
    """Secret-free evidence, written atomically with owner-only permissions."""
    directory = root / ".identity-convergence"
    directory.mkdir(mode=0o700, exist_ok=True)
    os.chmod(directory, 0o700)
    name = f"{evidence['recordedAt'].replace(':', '').replace('-', '')}-{evidence['action']}.json"
    target = directory / name
    with tempfile.NamedTemporaryFile("w", dir=directory, delete=False, encoding="utf-8") as stream:
        json.dump(evidence, stream, sort_keys=True, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
        staged = stream.name
    os.chmod(staged, 0o600)
    os.replace(staged, target)
    return target


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except IdentityBlocked as error:
        raise SystemExit(f"Installation identity blocked: {error}")
