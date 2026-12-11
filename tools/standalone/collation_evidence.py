#!/usr/bin/env python3
"""Build amcheck evidence for the collation assessment on a disposable copy.

The evidence says that every btree index which holds a collation-dependent
key was verified with ``bt_index_check(index, heapallindexed => true)`` in the
pinned runtime, against one exact catalog snapshot. It never touches the
historical source or the fenced target: the container must be a disposable
copy whose name starts with ``devlog-collation-evidence-``. The copy's data is
made by the operator from a read-only volume copy.

Usage (run from the standalone tools directory):

    python3 collation_evidence.py --container devlog-collation-evidence-123 \
        --runtime-image 'pgvector/pgvector:pg17@sha256:...' \
        --output ~/devlog-standalone/readonly-reconciliation-0297/collation-evidence.json
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import historical_migration as migration

DISPOSABLE_PREFIX = "devlog-collation-evidence-"
AMCHECK_SQL = """
CREATE EXTENSION IF NOT EXISTS amcheck;
CREATE TEMP TABLE amcheck_result (name text, error text);
DO $$
DECLARE r record;
BEGIN
  FOR r IN
    SELECT n.nspname || '.' || c.relname AS name
    FROM pg_index i
    JOIN pg_class c ON c.oid = i.indexrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    JOIN pg_am am ON am.oid = c.relam AND am.amname = 'btree'
    WHERE n.nspname NOT IN ('pg_catalog', 'information_schema', 'pg_toast')
      AND n.nspname NOT LIKE 'pg_temp%' AND n.nspname NOT LIKE 'pg_toast_temp%'
    ORDER BY 1
  LOOP
    BEGIN
      PERFORM bt_index_check(r.name::regclass, true);
      INSERT INTO amcheck_result VALUES (r.name, NULL);
    EXCEPTION WHEN OTHERS THEN
      INSERT INTO amcheck_result VALUES (r.name, SQLERRM);
    END;
  END LOOP;
END $$;
SELECT name, coalesce(error, '') FROM amcheck_result ORDER BY 1;
"""


def _run(container: str, user: str, database: str, sql: str) -> list[str]:
    result = subprocess.run(
        ["docker", "exec", "-i", container, "psql", "-X", "-q", "-U", user, "-d", database,
         "-v", "ON_ERROR_STOP=1", "-Atq", "-F", "|"],
        input=sql.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=900, check=False,
    )
    if result.returncode:
        raise migration.MigrationBlocked(f"disposable copy query failed in {database}")
    return [line for line in result.stdout.decode("utf-8").splitlines() if line]


def build_evidence(container: str, user: str, runtime_image: str) -> dict:
    if not container.startswith(DISPOSABLE_PREFIX):
        raise migration.MigrationBlocked("evidence may only be built on a disposable copy")

    def run_sql(database: str, sql: str) -> list[str]:
        return _run(container, user, database, sql)

    rows, dependents = migration.collect_collation_inventory(run_sql)
    snapshot = migration.collation_snapshot_sha256(rows, dependents)
    databases = {}
    for row in rows:
        objects = dependents.get(row["name"])
        if objects is None:
            raise migration.MigrationBlocked(
                f"dependent objects of {row['name']} cannot be read on the copy")
        if not objects:
            continue
        result = []
        for line in run_sql(row["name"], AMCHECK_SQL):
            fields = line.split("|", 1)
            if len(fields) != 2:
                raise migration.MigrationBlocked("amcheck output is malformed")
            result.append(fields)
        checked = sorted(name for name, _ in result)
        errors = sum(1 for _, error in result if error)
        databases[row["name"]] = {"errors": errors, "checkedIndexes": checked}
    return {
        "schema": migration.COLLATION_EVIDENCE_SCHEMA,
        "method": migration.COLLATION_EVIDENCE_METHOD,
        "snapshotSha256": snapshot,
        "runtimeImage": runtime_image,
        "databases": databases,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Build amcheck evidence on a disposable copy.")
    parser.add_argument("--container", required=True)
    parser.add_argument("--user", default="devlog")
    parser.add_argument("--runtime-image", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        evidence = build_evidence(args.container, args.user, args.runtime_image)
    except migration.MigrationBlocked as error:
        print(json.dumps({"result": "EVIDENCE_NOT_BUILT", "detail": str(error)}, sort_keys=True))
        return 1
    descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(evidence, stream, indent=2, sort_keys=True)
        stream.write("\n")
    errors = sum(entry["errors"] for entry in evidence["databases"].values())
    print(json.dumps({
        "result": "EVIDENCE_BUILT" if errors == 0 else "EVIDENCE_HAS_ERRORS",
        "snapshotSha256": evidence["snapshotSha256"],
        "databases": {name: {"errors": entry["errors"],
                             "checkedIndexes": len(entry["checkedIndexes"])}
                      for name, entry in evidence["databases"].items()},
    }, sort_keys=True))
    return 0 if errors == 0 else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
