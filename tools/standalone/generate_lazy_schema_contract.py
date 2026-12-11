"""Derive lazy_schema_contract.json from the exact application commits that the compatibility pairs name.

Maintainer tool, not shipped in the operations bundle. It reads AI Engine store sources with
``git show <commit>:<path>`` (never the working tree), extracts each ``CREATE TABLE IF NOT EXISTS`` statement
from the source constants, derives the structure by executing that DDL in SQLite, and refuses to write a
contract unless every named release derives identical structures.

Usage:
  python3 tools/standalone/generate_lazy_schema_contract.py --repo . \\
      --release v0.4.0-rc.19=<commit> --release v0.4.0-rc.22=<commit> --output tools/standalone/lazy_schema_contract.json
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

import schema_contract

# Which application source declares which SQLite file. The API-key enrollment service defaults to the
# binding store (api_key_enrollment.py: intent_store_path defaults to settings.binding_store_path).
STORE_SOURCES = {
    "ai-bindings.sqlite3": ("ai-engine/app/services/binding_registry.py",
                            "ai-engine/app/services/api_key_enrollment.py"),
    "ai-credentials.sqlite3": ("ai-engine/app/security/credential_store.py",),
    "ai-oauth.sqlite3": ("ai-engine/app/services/chatgpt_oauth.py",),
}
# Strict by decision, not by mechanism: provider_credentials is created by a lazily constructed store too,
# but the published rc.22 source fingerprint (44414fc0...) includes its exact row. Treating it as lazy would
# change that published compatibility representation, so it stays strict and is compared exactly.
STRICT_TABLES = {"ai-credentials.sqlite3": ("provider_credentials",)}
USER_VERSION = 0
CREATE = re.compile(r"CREATE TABLE IF NOT EXISTS (\w+)")


def git_show(repo: Path, commit: str, path: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{path}"],
                          capture_output=True, check=True).stdout


def create_statements(source: str) -> list[tuple[str, str]]:
    statements = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            match = CREATE.search(node.value)
            if match:
                statements.append((match.group(1), node.value))
    return statements


def derive(ddl: str, table: str) -> dict:
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute(ddl)
        return schema_contract.table_structure(connection, table)
    finally:
        connection.close()


def build(repo: Path, releases: dict[str, str]) -> dict:
    sources = {}
    for release, commit in releases.items():
        sources[release] = {}
        for paths in STORE_SOURCES.values():
            for path in paths:
                sources[release][path] = git_show(repo, commit, path)

    stores = {}
    for database, paths in STORE_SOURCES.items():
        per_release = {}
        for release in releases:
            found = {}
            for path in paths:
                for table, ddl in create_statements(sources[release][path].decode("utf-8")):
                    if table in found:
                        raise SystemExit(f"{release}: {table} is declared twice in {database}")
                    found[table] = (ddl, path)
            per_release[release] = found
        table_sets = {release: sorted(found) for release, found in per_release.items()}
        if len({tuple(names) for names in table_sets.values()}) != 1:
            raise SystemExit(f"releases declare different lazy tables for {database}: {table_sets}")
        first = next(iter(per_release.values()))
        lazy, strict = {}, {}
        for table in sorted(first):
            structures = {}
            for release, found in per_release.items():
                ddl, path = found[table]
                structures[release] = (derive(ddl, table), schema_contract.normalized_sql(ddl), path)
            values = {release: value[0] for release, value in structures.items()}
            if len({json.dumps(value, sort_keys=True) for value in values.values()}) != 1:
                raise SystemExit(f"releases derive different structures for {database}:{table}")
            ddl_texts = {schema_contract.normalized_sql(found[table][0]) for found in per_release.values()}
            if len(ddl_texts) != 1:
                raise SystemExit(f"releases declare different DDL for {database}:{table}")
            entry = {"declaredIn": structures[next(iter(releases))][2],
                     "ddl": first[table][0], "structure": next(iter(values.values()))}
            if table in STRICT_TABLES.get(database, ()):
                strict[table] = {"ddl": entry["ddl"], "declaredIn": entry["declaredIn"]}
            else:
                lazy[table] = entry
        missing = set(STRICT_TABLES.get(database, ())) - set(first)
        if missing:
            raise SystemExit(f"strict tables not declared by {database} sources: {sorted(missing)}")
        stores[database] = {"userVersion": USER_VERSION, "lazyTables": lazy, "strictTables": strict}

    return {
        "schemaVersion": 1,
        "releases": {release: {"commit": commit,
                               "sources": {path: hashlib.sha256(data).hexdigest()
                                           for path, data in sorted(sources[release].items())}}
                     for release, commit in releases.items()},
        "stores": stores,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--release", action="append", required=True, metavar="VERSION=COMMIT")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    releases = {}
    for item in args.release:
        version, _, commit = item.partition("=")
        if not re.fullmatch(r"v\d+\.\d+\.\d+-rc\.\d+", version) or not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise SystemExit(f"invalid release pin: {item}")
        releases[version] = commit
    if len(releases) < 2:
        raise SystemExit("at least two releases are required so that derived structures can be compared")
    contract = build(args.repo, releases)
    args.output.write_text(json.dumps(contract, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "tables": {db: sorted(store["lazyTables"])
                                                          for db, store in contract["stores"].items()}},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
