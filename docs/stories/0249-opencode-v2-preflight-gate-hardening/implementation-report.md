# Story 0249 — Implementation Report

## Repository state

- Branch: `story/0249-opencode-v2-preflight-gate-hardening`
- HEAD: `94fdd24c19189c6f9fb633511a04eb667ee5efe5`
- Worktree: modified; changes are uncommitted.

## Governance and authorization

- Governing architecture: ADR-084; DevLog trust and task lifecycle contracts
  remain Core-owned.
- Authorized Story: 0249, implementation explicitly authorized by the owner on
  2026-11-26.
- V2-N passed; V2-P and one separately authorized, isolated
  `full_codemode:true` exposure probe were attempted. Runtime matrix completion,
  installation into the normal profile, Git delivery, and human Story
  acceptance remain separate and incomplete.

## Files changed

- `.opencode/agent/explore.md`: documents the versioned structured handoff.
- `opencode-mod/devlog-preflight-gate/`: adds a dependency-free OpenCode V2
  plugin entry, hook adapter, pure gate, bounded installer/remover, tests, and
  package documentation.
- `docs/stories/0249-opencode-v2-preflight-gate-hardening/`: Story, approved
  plan, repository analysis reconciliation, runtime protocol, and this report.

## Implementation summary

The Gate recognizes OpenCode V2 `subagent` requests targeting `explore`,
validates them against a structured DevLog result captured from the host hook,
and binds authorization to session, project/location, intent, task/snapshot
identity, and handoff metadata. It enforces same-session/project reuse for less
than five minutes, fails closed on malformed or ambiguous governed identities,
and bounds/clears retained state. The owner-approved `FAILED_NON_BLOCKING`
handoff path remains explicitly unavailable/unvalidated and is only accepted
when it matches an observed structural DevLog failure.

The source-context freshness value is preserved exactly; `STALE` or
`PARTIALLY_FRESH` is not relabeled. Legacy aliases are retained as predicate
inputs, but legacy host compatibility is not claimed.

## Validation performed

- `npm test` — **PASS**, 27 tests, 0 failures, using Node `v26.10.0`.
- `npm run check` — **PASS**, `node --check` for Gate, plugin, and installer
  modules.
- `npm pack --dry-run` — **PASS**, package contents enumerated; no tarball was
  produced.
- `git diff --check` — **PASS**.
- Validation dimensions:

  | Dimension | Status |
  |---|---|
  | Negative runtime, V2 CLI 2.4.1 | **PASS** (previously recorded; not repeated) |
  | Positive runtime, V2 CLI 2.4.1 | **INCONCLUSIVE** (MCP tool absent from effective model tool snapshot; no delegation) |
  | `full_codemode:true` exposure hypothesis, V2 CLI 2.4.1 | **INCONCLUSIVE** (runner failed to persist model-request metadata; no direct-vs-Code-Mode conclusion) |
  | Deterministic tests | **PASS**, 27 tests |
  | Legacy compatibility | **NOT_EVALUATED** |
  | Code Mode compatibility | **NOT_EVALUATED** |
  | Runtime session isolation/concurrency | **NOT_EVALUATED**; only the single parent/no-child inventory was observed in V2-P |
  | Cross-platform non-regression | **NOT_EVALUATED** |
  | Human Story acceptance | **PENDING** |
- Installer/remover deterministic tests use temporary directories and verify
  explicit paths, collision refusal, modified-file refusal, and reversible
  removal, static symlink refusal, and version-matched update/rollback. The
  disposable runtime profiles were removed; the normal profile was not changed.
- Source/API contract references checked: OpenCode V2 `2.4.1` event
  observation from Story 0248 and official OpenCode tag `v2.4.0`,
  commit `44aed4fd144611879046ae923c25541f913780ad`. Context7 lookup was
  unavailable due to quota exhaustion; source checks used the pinned official
  repository source.

## Not validated

- The isolated V2 CLI 2.4.1 negative missing-handoff runtime scenario is
  **PASS**. The separately authorized positive scenario is **INCONCLUSIVE**:
  MCP connected and completed `tools/list`, but its tool was absent from the
  model's effective tool snapshot, so no preflight `tools/call`, native
  delegation, Gate decision, or child session occurred. Expiry/concurrency,
  direct/Code Mode variants, and remaining runtime rows are
  **NOT_RUN / NOT_EVALUATED**. Desktop was not launched.
- No global-profile installation, platform upgrade/downgrade, external
  credential use, or network-connected validation.
- OpenCode V2 `2.4.1` behavior beyond the negative missing-handoff scenario,
  legacy `1.18.11`, and V2 `2.4.0` compatibility remain **NOT_EVALUATED**.
- Positive governed native delegation, Code Mode/nested paths,
  Companion-present/absent, runtime expiry, and other version tuples remain
  unverified.
- Independent engineering review: **PASS WITH FINDINGS**. The reviewer
  identified missing update/rollback documentation and coverage; this was
  addressed with a version-matched remove/install procedure and deterministic
  old/new package tests. The manifest now records the package version.
- Independent security review: **PASS WITH FINDINGS**. Static symlink-path
  escape was identified and addressed by rejecting symlinked roots/components
  in install/remove and adding external-file preservation tests.
- Residual installer limitation: path checks are not race-resistant against a
  hostile local process concurrently replacing directories (TOCTOU). The
  scripts document that the config root must not be concurrently modified.
- Runtime `V2-N`: **PASS** on OpenCode CLI `2.4.1`. A loopback-only model stub
  exposed and issued one native `subagent(agent:"explore")` call without a
  handoff; the active Gate logged `DEVLOG_PREFLIGHT_REQUIRED`. The temporary
  database contained one parent session and zero child sessions; the next
  model request carried the parent's tool-result turn, with no child model
  request observed. The CLI exited 0 after the rejection. The temporary
  profile was removed and the installed Gate's SHA-256 matched before/after.
- An earlier setup-only smoke reached model resolution with a deliberately
  unavailable model and produced no tool event. It is **INCONCLUSIVE** for Gate
  behavior and is not counted as a pass.
- Runtime `V2-P`: **INCONCLUSIVE** on the same CLI 2.4.1 tuple. The host loaded
  the Gate entrypoint and connected to a local stdio MCP fixture (`tools=1`);
  the fixture completed `initialize`/`tools/list`. The loopback model received
  two requests, but neither exposed the MCP tool, and the fixture saw no
  `tools/call`. Thus there was no preflight result, native `subagent` invocation,
  Gate decision, or child session. The CLI exited 0 with exactly one parent and
  zero child sessions. Plugin setup/hook activation was not independently
  confirmed in this positive run. The full sanitized observation and the
  distinction from a PASS are recorded in `runtime-validation-protocol.md`.
- A separately authorized single-variable exposure probe set
  `experimental.full_codemode:true` while retaining the reconstructed V2-P
  synthetic tuple, declared 32768 context and 2048 output limit. OpenCode
  loaded the Gate and connected to the local MCP fixture. The observer
  snapshots preceded MCP connection; the runner then crashed after CLI
  termination on a summary `ReferenceError` before persisting model-request
  metadata. Sanitized inventory found one parent and zero child sessions; the
  fixture recorded zero tool calls. Direct MCP exposure, Code Mode `execute`
  exposure, effective post-connect registry, CLI exit status, and compaction
  are **NOT_DETERMINED**. The hypothesis probe is **INCONCLUSIVE**, does not
  supersede V2-P, and was not repeated. Corrected runner and sanitized artifacts
  are preserved outside the repository at
  `/tmp/devlog-ai-story-0249-runtime-artifacts/full-codemode-exposure/`.
- The positive test's disposable profile and its copied Gate were removed;
  no owned test process remains. The normal Gate and config hashes match their
  read-only pre-run observations. A pre-existing Desktop service process was
  not touched. The isolated host's models.dev request was blocked by network
  isolation; model traffic that occurred stayed on loopback.
- Human Story acceptance and Git delivery have not occurred.

## Context and limitations

DevLog preflight was attempted before implementation, but the Story Agent
returned `FAILED` with `GROUNDING_REQUESTED_FILE_SCOPE`; the observed
projection was `PARTIALLY_FRESH` / `STALE` and truncated (60 selected of 1,148
candidates), with stale-context and truncation warnings. Same-key resume
unexpectedly returned a different task ID. No historical conclusion in this
report relies on that failed context; current repository artifacts and the
versioned source contract were used for the implementation.

## Git delivery

- Commit created: **NO**
- Push performed: **NO**
- Human Story acceptance: **NOT_REQUESTED**

## Readiness

**READY_FOR_HUMAN_REVIEW of implementation, V2-N negative PASS, and V2-P
INCONCLUSIVE evidence; BLOCKED for positive runtime acceptance and compatibility
claims.** The `full_codemode:true` hypothesis remains unresolved because the
single authorized probe did not preserve model-facing request evidence. Any
further runtime experiment requires renewed human authorization. Human Story
acceptance remains pending.
