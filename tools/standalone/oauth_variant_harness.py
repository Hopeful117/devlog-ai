"""Functional evidence for the oauth_transactions legacy variant (maintainer tool, not shipped).

Runs the real OAuthSessionStore from an AI Engine source tree against synthetic SQLite stores, so the compatibility
claim rests on behaviour, not only on static SQL inspection.

Usage (from a checkout that contains the release commit or an extracted `git archive <commit> ai-engine` tree,
with the ai-engine runtime dependencies installed):

  python3 -I tools/standalone/oauth_variant_harness.py <ai-engine root> <scratch directory> canonical|legacy

`canonical` creates a fresh store through the constructor. `legacy` first creates the base table of the observed
variant (lazy_schema_variants.json: baseDdl), inserts one pre-upgrade transaction, and then lets the constructor apply
its in-place upgrades. Only synthetic values are used. Output is one JSON document with the observed structure and
the outcome of every store operation; identical output across releases and the two scenarios is the evidence.
"""

import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_LEGACY = ("CREATE TABLE oauth_transactions (state TEXT PRIMARY KEY, session_id TEXT NOT NULL, "
               "verifier TEXT NOT NULL, nonce TEXT NOT NULL, redirect_uri TEXT NOT NULL, "
               "scopes TEXT NOT NULL, created_at TEXT NOT NULL)")
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def structure(path):
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return {
            "table_info": [list(row) for row in connection.execute("PRAGMA table_info(oauth_transactions)")],
            "index_list": [list(row[:5]) for row in connection.execute("PRAGMA index_list(oauth_transactions)")],
            "sql": connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='oauth_transactions'").fetchone()[0],
        }
    finally:
        connection.close()


def attempt(oauth, action):
    try:
        return {"ok": action()}
    except oauth.OAuthError as error:
        return {"error": str(error)}


def run(root, directory, scenario):
    sys.path.insert(0, root)
    from app.services import chatgpt_oauth as oauth

    path = Path(directory) / "ai-oauth.sqlite3"
    legacy_row = None
    if scenario == "legacy":
        connection = sqlite3.connect(path)
        connection.execute(BASE_LEGACY)
        connection.execute("INSERT INTO oauth_transactions VALUES (?,?,?,?,?,?,?)",
                           ("legacy-state", "session-legacy", "verifier-legacy", "nonce-legacy",
                            "https://example.invalid/callback", "openid", NOW.isoformat()))
        connection.commit()
        connection.close()
    store = oauth.OAuthSessionStore(str(path))
    result = {"structure": structure(path)}

    if scenario == "legacy":
        legacy_row = attempt(oauth, lambda: store.consume_transaction(
            "legacy-state", "session-legacy", ttl_seconds=10**9).client_id)
        result["pre_upgrade_row_consume"] = legacy_row
        store.release_transaction("legacy-state", "session-legacy")

    def transaction(state, session):
        return oauth.OAuthTransaction(state=state, session_id=session, verifier=f"v-{state}",
                                      nonce=f"n-{state}", redirect_uri="https://example.invalid/callback",
                                      scopes="openid", client_id="dynamic_agent_client", created_at=NOW)

    store.save_transaction(transaction("state-1", "session-1"))
    store.save_transaction(transaction("state-2", "session-2"))
    result["consume_wrong_session"] = attempt(oauth, lambda: store.consume_transaction("state-1", "other", 10**9))
    consumed = attempt(oauth, lambda: store.consume_transaction("state-1", "session-1", 10**9))
    if "ok" in consumed:
        value = consumed["ok"]
        result["consume_once"] = {"ok": [value.state, value.client_id, value.created_at.isoformat(), value.intent_id]}
    else:
        result["consume_once"] = consumed
    result["consume_twice"] = attempt(oauth, lambda: store.consume_transaction("state-1", "session-1", 10**9))
    store.release_transaction("state-1", "session-1")
    result["consume_after_release"] = attempt(
        oauth, lambda: store.consume_transaction("state-1", "session-1", 10**9).state)
    result["consume_expired"] = attempt(oauth, lambda: store.consume_transaction("state-2", "session-2", 0))

    store.set_session("session-1", "handle-1", "CONNECTED", "openid")
    result["session_get"] = store.get_session("session-1")
    store.set_session("session-1", None, "DISCONNECTED", "")
    result["session_update"] = store.get_session("session-1")
    result["session_missing"] = store.get_session("unknown")

    store.save_completion("code-1", "intent-1", "handle-c", "subject-1", "openid", "dynamic_agent_client")
    result["completion_get"] = attempt(oauth, lambda: store.get_completion("code-1", "intent-1", 10**9)[:2])
    store.acknowledge_completion("code-1", "intent-1")
    result["completion_discard_after_ack"] = store.discard_completion("code-1", "intent-1")
    store.save_completion("code-2", "intent-2", "handle-d", "subject-2", "openid", "dynamic_agent_client")
    result["completion_discard"] = store.discard_completion("code-2", "intent-2")

    store.queue_revocation("handle-r")
    store.queue_revocation("handle-r")
    result["revocations_pending"] = store.pending_revocations()
    store.complete_revocation("handle-r")
    result["revocations_after_complete"] = store.pending_revocations()

    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        result["rows_per_table"] = {
            table: connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            for table in ("oauth_transactions", "oauth_sessions", "oauth_completions", "oauth_revocations")
        }
    finally:
        connection.close()
    return result


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[3] not in {"canonical", "legacy"}:
        raise SystemExit(__doc__)
    print(json.dumps(run(sys.argv[1], sys.argv[2], sys.argv[3]), sort_keys=True, default=str))
