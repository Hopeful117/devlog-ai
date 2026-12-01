# Story 0270 — Phase A4: Agent-Drivable MCP Server Deployment (gap G11)

**ACCEPTED 2026-12-01** (design validated and implementation accepted: A4-D1–D7, A4-P1–P3). This was prepared on
2026-12-01, after Phase A3 (PR #263) was merged at `21c2cb90`.

## Gap G11

The agent cannot make new DevLog MCP tools available to itself.

- **How the server runs.** The MCP client starts the supervisor
  `tools/devlog_mcp/runtime.py`, which spawns
  `java -jar $DEVLOG_MCP_JAR` (default:
  `/home/ludo/workspace/devlog-ai/mcp-server/target/mcp-server-0.0.1-SNAPSHOT.jar`)
  and relays stdio.
- **Replacing the child is already possible, but only for token renewal.**
  `_renew` stops the child, starts a new one with the next `generation`,
  replays the client's `initialize` and `notifications/initialized`, and
  discards older-generation output. Any other child exit ends the whole
  session.
- **The client never learns about new tools.** It keeps the tool list from its
  first handshake. Even a reloaded child exposing new tools stays invisible:
  this session still sees 32 DevLog tools, while `main` exposes 37.
- **The agent cannot reconnect the server.** DevLog is a user-config server.
  The agent's reconnect tool only re-dials claude.ai connectors and plugin
  servers, so a reconnect is a manual action for the human.
- **The current jar path is fragile.** It points into a source checkout's
  `target/` directory, so a `mvn clean` or a build there swaps or removes the
  running server's jar.

## Evidence gathered (2026-12-01, local probe, no backend call)

The `main` jar, built at `21c2cb90`, was launched standalone over stdio with
a dummy token:

- The `initialize` result capabilities are
  `tools.listChanged: true`, `resources.listChanged: true` and
  `prompts.listChanged: true`.
- `tools/list` returns 37 tools, including the 5 Phase A3 tools.

So the server legitimately advertises list changes, and a standalone
handshake probe works as validation before a swap.

## Design (proposed)

### A4-D1 — The runtime runs from a private jar snapshot

Before spawning a child, the runtime copies `DEVLOG_MCP_JAR` into its instance
state directory (`<state>/jar/<sha256>.jar`) and launches the child from that
snapshot. A rebuild, `mvn clean` or partial write of the source path can
therefore never affect the running server. The manifest records `jarSha256`.

### A4-D2 — Reload trigger: a change of the configured jar

A watcher thread polls the configured path's identity (inode, size, mtime)
every 2 s. A change that stays stable for two consecutive polls, with a
SHA-256 different from the loaded snapshot, raises a reload request. The
deploy tool (A4-D5) installs a new jar by writing a temporary file in the
same directory and renaming it atomically, so the watcher never sees a partial
file.

### A4-D3 — Reload reuses the renewal path, without renewing the token

- **Wait for quiet:** the reload waits until no operation is outstanding. It
  never interrupts an in-flight tool call. While waiting, new client requests
  are queued exactly as during a renewal.
- **Swap:** `stop_child("JAR_RELOAD")`, then
  `start_child(replay_initialize=True)` from the new snapshot, then
  `ensure_ready`, then replay of `notifications/initialized`. The existing
  `generation` guard keeps output from the old child from reaching the client.
- **Events:** `MCP_JAR_RELOAD_REQUESTED`, `…_STARTED`, `…_COMPLETED` and
  `…_FAILED`, each carrying the old and new SHA-256.

### A4-D4 — The client is told to refresh

After a successful swap, the runtime writes to the client
`notifications/tools/list_changed`, and also `resources/…` and `prompts/…`.
It does so only for capabilities that the **new** child's `initialize`
response declares with `listChanged: true`. The client then re-lists tools
without reconnecting.

### A4-D5 — Automatic rollback

If the new child fails its handshake or exits during the swap, the runtime
relaunches the **previous snapshot** with the same replay, emits
`MCP_JAR_RELOAD_FAILED` with `rolledBack=true`, and keeps the session alive. A
broken jar can never take DevLog MCP offline.

### A4-D6 — Agent deploy command

`python3 -m tools.devlog_mcp.deploy --jar <path>`, or `--build <commit>`,
which builds the jar in a temporary worktree:

1. Probe the candidate standalone: `initialize`, then `tools/list`. Optional
   `--expect-tool` names must be present. Any failure stops here, and nothing
   is installed.
2. Install it at `DEVLOG_MCP_JAR` with an atomic rename.
3. Wait, with a timeout, for `MCP_JAR_RELOAD_COMPLETED` or `…_FAILED` in the
   running instance's event log.
4. Print a JSON result: old and new SHA-256, tool count, rollback flag.

### A4-D7 — Scope

There is no change to the Java server (it already declares `listChanged`), to
token or auth handling, or to the MCP client configuration. The `DEVLOG_MCP_JAR`
path stays as it is.

## Acceptance criteria

1. **Snapshot isolation:** deleting or rewriting the configured jar path does
   not affect the running child. The manifest shows the loaded SHA-256.
2. **Trigger:** an atomic replacement with different content raises exactly
   one reload. A partial write (unstable identity) or identical content
   raises none.
3. **Quiet swap:** with one outstanding tool call, the reload waits until it
   completes. The call's response is delivered and nothing is interrupted.
   Requests arriving during the swap are served by the new child.
4. **Client refresh:** after the swap, the client receives
   `notifications/tools/list_changed`, plus `resources` and `prompts` when the
   new child declares them. No stale-generation output reaches the client.
5. **Rollback:** a new jar that fails its handshake leads to the previous
   snapshot being relaunched, `MCP_JAR_RELOAD_FAILED` with `rolledBack=true`,
   and the session still answering requests.
6. **Deploy command:** a probe failure installs nothing. Success installs
   atomically and reports the reload outcome. Missing `--expect-tool` names
   fail before installation.
7. **Live proof in this environment:** after merging and deploying `main` with
   the deploy command, **this agent session** sees the 5 Phase A3 tools without
   any human reconnect. If the client turns out not to honor `list_changed`,
   the gap is recorded as a client-side limitation with evidence, and
   escalated.
8. The existing `tools/devlog_mcp/tests` pass, and the Backend, MCP and AI
   Engine suites stay green.

## Test plan

- `tools/devlog_mcp/tests/test_runtime.py`: new cases using the existing
  fake-child and session harness:
  - snapshot copy
  - watcher stability, identical-content and partial-write cases
  - a deferred reload with one outstanding operation
  - the notification order after the swap
  - stale-generation suppression
  - rollback on handshake failure
- `tools/devlog_mcp/tests/test_deploy.py`: a probe against a fake stdio
  server (success, missing tool, handshake timeout), atomic install, and
  event-wait outcomes (completed, failed, timeout).
- Live acceptance (AC7), executed only with the owner's go at deployment.

## Decision points

- **A4-P1:** treat this as Story 0270 Phase A4, rather than as a separate
  Story on MCP runtime infrastructure. *Recommended:* it is the last blocker
  of 0270 Phase B, and keeps the gap history in one place.
- **A4-P2:** trigger the reload by a change of the configured jar (watcher),
  rather than an explicit trigger file or signal. *Recommended:* the deploy
  command needs only an atomic install, and a stray rebuild can no longer
  break the running server thanks to A4-D1.
- **A4-P3:** add automatic rollback to the previous snapshot. *Recommended:*
  without it, a bad jar would take DevLog MCP offline, and only a human
  reconnect could recover.

## Implementation and validation record (2026-12-01)

**Phase A4 was accepted on 2026-12-01 by the human project owner.** The
acceptance does not authorize deployment. AC7 (live proof) remains to be
executed after the one-time bootstrap of a new supervisor process.

Implemented as designed (A4-D1–D7, A4-P1–P3), with no Java or client
configuration change:

- **`tools/devlog_mcp/runtime.py`:**
  - `snapshot_jar`, `file_sha256` and `jar_identity` helpers.
  - The child runs from `<instance>/jar/<sha256>.jar`, and the manifest records
    `jarSha256`.
  - `forward_gate`: a reload can only start between two forwards.
  - `JAR_RELOAD` is a replacement stop code, like `TOKEN_RENEWAL`, so it does
    not end the session.
  - The capabilities of each `initialize` response are captured.
  - `watch_jar`: a 2 s poll (`DEVLOG_MCP_JAR_WATCH_SECONDS`, 0 disables it);
    reload on new, stable content only.
  - `reload_jar`: quiet acquisition, with up to 30 s of waiting per attempt
    and `MCP_JAR_RELOAD_DEFERRED` when busy. It replays the handshake, sends
    `notifications/*/list_changed` for the capabilities the new child
    declares, and rolls back automatically to the previous snapshot.
  - The watcher thread is started with the session.
- **`tools/devlog_mcp/deploy.py`:** `--jar` or `--build COMMIT`, then
  `--expect-tool`, a standalone probe (`initialize` + `tools/list`, dummy
  token), atomic install, a wait on the instances' events, and a JSON result
  with an exit code.

Tests (`ai-engine/.venv/bin/python -m pytest -q tools/devlog_mcp/tests`):
**111 passed, plus 18 subtests** (94 existing, unchanged and green).

| Criterion | Test |
|---|---|
| AC1 | `test_jar_reload.py` (8 tests, real stdio child through `fake_mcp_server.py`): snapshot isolation (configured jar deleted, child keeps serving). |
| AC3, AC4 | Swap, handshake replay with no leaked `initialize` response, `tools` + `resources` notifications, new tools served. |
| AC5 | Rollback on handshake failure: previous jar restored, session alive. |
| AC3 | The in-flight request is answered by the old child before the swap. |
| AC3 | A busy session defers, then succeeds. |
| AC4 | No notification for undeclared capabilities. |
| AC2 | Watcher: one reload for new content, none for identical content, disabled at 0. |
| AC6 | `test_deploy.py` (9 tests): probe success and death, missing tool and probe failure install nothing, atomic install with completed reload, rolled-back reload reported as failed, unchanged jar, timeout and no instance, dead or stopped instances ignored. |

The tests were repeated 5 times with no flakiness.

**Real-jar check:** `deploy.probe` on the `main` jar (`21c2cb90`) returns 37
tools, `listChanged` for tools, resources and prompts, and the 5 Phase A3
tools.

Not validated:

- **AC7 (live proof)** requires deploying to the running supervisor. The
  current supervisor process predates A4: it has no watcher. Activating A4
  once needs a new supervisor process, which only a client reconnection or a
  new session provides. After that, every later MCP deployment is
  agent-drivable.
- **CI does not run `tools/devlog_mcp/tests`.** These tests are verified
  locally only; adding them to CI is a recommended follow-up.
- The Backend, MCP and AI Engine suites were not rerun: no Java or AI Engine
  file changed.

## Deployment and live proof (2026-12-01)

- **Bootstrap.** Only `tools/devlog_mcp/` of the main checkout was restored to
  `main` (`daa9c612`), with the owner's agreement. The working tree only was
  changed; HEAD `7ecc1680`, the 33 other uncommitted files and the 3 stashes
  are untouched. A backup is in
  `~/backups/devlog-ai/main-checkout-tools-devlog_mcp-20261201T233904/`. The
  owner then reconnected DevLog once. The new supervisor (instance
  `d2472015…`, pid 1577924) started the child from its snapshot
  `237bb592…` (the old jar, 32 tools).
- **Deploy.** `python3 -m tools.devlog_mcp.deploy --build daa9c612
  --expect-tool …` (×5) returned `COMPLETED`: `sha256 20c68bc5…`, 37 tools,
  `listChangedNotified` for tools, resources and prompts. The events show
  `REQUESTED → STARTED → child replaced → READY → COMPLETED` within about 4 s,
  under the same supervisor pid.
- **AC7: demonstrated.** The 5 Phase A3 tools became available in the running
  agent session **without any reconnection**.
- **Minor finding.** The new event codes (`JAR_RELOAD`,
  `JAR_RELOAD_INITIALIZE_RESPONSE`, `SESSION_BUSY`) render as
  `MCP_UNKNOWN_DIAGNOSTIC`, because they are missing from the runtime's
  diagnostic catalog. This is cosmetic, and it is fixed in Phase A3b.

