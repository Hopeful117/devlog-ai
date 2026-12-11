"""Compatibility semantics for the AI Engine SQLite stores (ADR-090 operations distribution).

Some AI Engine stores create their tables lazily, inside a store constructor that runs on first use of
its API (``CREATE TABLE IF NOT EXISTS``). Whether those tables exist therefore reflects use, not migration
state. The release contract (``lazy_schema_contract.json``, generated from the exact application commits by
``generate_lazy_schema_contract.py``) declares every such table with the structure that its own DDL derives.

For each SQLite object in a store:

* a lazy table that is absent is acceptable (the store has not been used);
* a lazy table that is present with exactly the derived structure is acceptable, and is normalized away, so
  the compatibility representation is the same as for the absent case;
* a lazy table with any other structure fails closed;
* any table, view, trigger or index that the contract does not declare fails closed;
* strict tables keep their exact stored row in the representation, as do Flyway history and user_version.

The observer below is the same code that runs inside the AI Engine container and that tests run locally.
"""

from __future__ import annotations

import hashlib
import inspect
import json
from pathlib import Path

CONTRACT_PATH = Path(__file__).with_name("lazy_schema_contract.json")
STORE_FILES = ("ai-bindings.sqlite3", "ai-credentials.sqlite3", "ai-oauth.sqlite3")


class SchemaContractError(RuntimeError):
    """An AI Engine SQLite state the release contract does not accept. The message names the object."""


def normalized_sql(sql):
    return " ".join((sql or "").split())


def table_structure(connection, table):
    """Structure of one table as stored by SQLite, independent of file layout and page order."""
    quoted = '"' + table.replace('"', '""') + '"'
    columns = [[row[1], row[2], row[3], row[4], row[5]]
               for row in connection.execute(f"PRAGMA table_info({quoted})")]
    foreign_keys = [list(row[2:]) for row in connection.execute(f"PRAGMA foreign_key_list({quoted})")]
    indexes = []
    for row in connection.execute(f"PRAGMA index_list({quoted})"):
        index = '"' + row[1].replace('"', '""') + '"'
        index_columns = [[item[0], item[2]] for item in connection.execute(f"PRAGMA index_info({index})")]
        indexes.append([row[3], row[2], row[4], index_columns])  # origin, unique, partial, columns
    objects = [[kind, name, owner, normalized_sql(sql)] for kind, name, owner, sql in connection.execute(
        "SELECT type, name, tbl_name, COALESCE(sql, '') FROM sqlite_master WHERE tbl_name = ? ORDER BY type, name",
        (table,))]
    return {"columns": columns, "foreignKeys": foreign_keys,
            "indexes": sorted(indexes, key=repr), "objects": objects}


def observe_stores(directory):
    """Read-only observation of the three AI Engine stores in ``directory``. Missing files raise."""
    import sqlite3
    from pathlib import Path as LocalPath

    observed = {}
    for name in ("ai-bindings.sqlite3", "ai-credentials.sqlite3", "ai-oauth.sqlite3"):
        path = LocalPath(directory) / name
        if not path.is_file():
            raise FileNotFoundError(name)
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            user_version = connection.execute("PRAGMA user_version").fetchone()[0]
            schema = [list(row) for row in connection.execute(
                "SELECT type,name,tbl_name,COALESCE(sql,'') FROM sqlite_master "
                "WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name")]
            tables = {}
            for (table,) in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
                tables[table] = table_structure(connection, table)
        finally:
            connection.close()
        observed[name] = {"userVersion": user_version, "schema": schema, "tables": tables}
    return observed


def _observer_source() -> str:
    body = "\n\n".join(inspect.getsource(function)
                       for function in (normalized_sql, table_structure, observe_stores))
    return ("import json, sys\n\n" + body +
            "\n\nprint(json.dumps(observe_stores(sys.argv[1]), sort_keys=True, separators=(',', ':')))\n")


OBSERVER_SOURCE = _observer_source()


def load_contract(path: Path = CONTRACT_PATH) -> dict:
    contract = json.loads(Path(path).read_text(encoding="utf-8"))
    if contract.get("schemaVersion") != 1 or sorted(contract.get("stores", {})) != sorted(STORE_FILES):
        raise SchemaContractError("AI Engine lazy schema contract is malformed")
    return contract


def normalize(observed: dict, contract: dict) -> dict:
    """Compatibility representation of observed stores. Raises SchemaContractError on any unaccepted object."""
    stores = contract["stores"]
    if sorted(observed) != sorted(stores):
        raise SchemaContractError("AI Engine store set differs from the release contract")
    normalized = {}
    for database in sorted(observed):
        data = observed[database]
        store = stores[database]
        lazy = store["lazyTables"]
        strict = store["strictTables"]
        if data["userVersion"] != store["userVersion"]:
            raise SchemaContractError(f"AI Engine store {database} has an unexpected user_version")
        for table, structure in data["tables"].items():
            if table in lazy:
                if structure != lazy[table]["structure"]:
                    raise SchemaContractError(
                        f"lazy AI Engine store object {table} in {database} has an incompatible structure")
            elif table not in strict:
                raise SchemaContractError(f"unexpected SQLite table {table} in {database}")
        kept = []
        for row in data["schema"]:
            owner = row[2]
            if owner in lazy:
                continue  # verified above through the table's complete object list
            if owner in strict:
                kept.append(row)
                continue
            raise SchemaContractError(f"unexpected SQLite object {row[1]} in {database}")
        normalized[database] = {"userVersion": data["userVersion"], "schema": kept}
    return normalized


def state_digest(history_lines: list, sqlite_state: dict) -> str:
    state = {"flyway": "\n".join(history_lines), "sqlite": sqlite_state}
    return hashlib.sha256(json.dumps(state, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
