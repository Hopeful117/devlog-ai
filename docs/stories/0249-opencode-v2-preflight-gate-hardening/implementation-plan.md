# Story 0249 — Implementation Plan

## Status and authorization boundary

**Approved by the owner on 2026-11-26; implementation explicitly authorized.
One isolated V2 2.4.1 negative runtime scenario was separately authorized and
passed. Global-profile installation and other runtime scenarios are not
authorized by that request.**

This plan authorized only the implementation scope it describes after the
owner explicitly approved implementation. The later runtime request authorized
only the V2 2.4.1 negative missing-handoff scenario. It does not authorize other
runtime experiments, installation into the normal user profile,
platform upgrade/downgrade, inspection or cleanup of the historical partial
0248 profile, commit, push, merge, or changes to Claude, the Companion, DevLog
Core, MCP/REST, or shared contracts. Runtime validation requires separate
authorization.

Repository baseline was
`94fdd24c19189c6f9fb633511a04eb667ee5efe5`. Story and Repository Analysis are
in the current uncommitted Story worktree. Implementation and deterministic
validation are complete. No runtime experiment or global-profile installation
has been made.

## Goal

Correct the confirmed OpenCode V2 2.4.1 bypass and the related result/handoff
classification risks using the smallest deterministic OpenCode-specific Gate.
Preserve the existing set of governed agents/operations and unrelated tool
behavior. Support claims are made only for exact host/SDK tuples whose native
contract is source-verified; runtime compatibility remains unclaimed until
the separately authorized runtime matrix is executed.

## Plan principles

1. Reproduce before correcting. Preserve the Story 0248 native observation of
   the exact V2 `subagent` event with `input.agent === "explore"` and no
   handoff, then add a deterministic regression that denies that shape. The
   pre-change runtime reproduction is recorded in Story 0248; do not claim the
   new Gate has passed a runtime scenario.
2. Verify contracts before coding. Do not implement aliases, event shapes,
   nested-dispatch assumptions, or loader behavior from memory or unversioned
   docs.
3. Keep a thin host adapter and deterministic Gate policy. Normalize only
   verified native input into a small canonical delegation request, then apply
   the existing governed-agent policy. Do not extract Companion logic or create
   a generic plugin framework.
4. Treat the host hook's terminal status, DevLog execution envelope, task
   status, and textual handoff as distinct evidence. Platform success is not
   DevLog success.
5. Deny governed requests whenever required evidence cannot be structurally
   validated. Never create a synthetic successful preflight or ask an AI model
   to make the allow/deny decision.
6. Keep source/package installation independent from the normal user profile.
   Any actual deployment remains a separate human action.
7. Preserve test, runtime, review, human-acceptance, and Git-delivery states as
   separate evidence.

## Phase 0 — Resolve approval and policy preconditions

Recorded preconditions and decisions:

- Owner approval of this Implementation Plan and explicit implementation
  authorization were received on 2026-11-26.
- Implementation target is limited to the confirmed OpenCode V2 native
  `subagent` input observed on service CLI `2.4.1`, using the pinned
  `@opencode/plugin@2.4.0` hook API. Source-level implementation does not itself
  establish runtime compatibility. The exact pair's isolated runtime
  validation remains separately authorized.
- Legacy CLI `1.18.11` and V2 CLI `2.4.0` are not compatibility targets in this
  implementation. Existing aliases are retained as deterministic compatibility
  inputs only; do not claim native support for those releases.
- Owner decisions recorded on 2026-11-26:
  - `FAILED_NON_BLOCKING` is not successful preflight evidence. It may authorize
    governed delegation only with a structurally valid handoff explicitly
    reporting DevLog failure/unavailability, including task ID when one exists,
    known limitations, and that context is unavailable/unvalidated. Do not
    invent missing facts; bind to the same session and project.
  - A valid handoff may be reused for distinct governed calls only in the same
    session/project, for at most five minutes from issuance. Replay does not
    extend the TTL; cross-session/project use is denied.
  - Deny ambiguous/malformed identities on recognized delegation candidates;
    preserve unrelated tools and valid non-governed agents.
- Distinguish source-context freshness from handoff age. The current Gate
  accepts its `COMPLETED` path without inspecting freshness, so preserve that
  behavior: a structurally complete terminal `COMPLETED` result may authorize
  while retaining its exact `PARTIALLY_FRESH`, `STALE`, truncation and warning
  metadata. Never relabel it `FRESH`. The five-minute expiry applies to the
  handoff, not source freshness.
- If native contracts require broadening or weakening the existing
  governed-agent set, STOP for explicit owner direction. Do not silently change
  it.

## Phase 1 — Verify the native contracts and ownership

The following contract evidence was recorded before source implementation:

1. Verify and cite the V2 `2.4.1` event observation from Story 0248 and the
   official `@opencode/plugin@2.4.0` source at OpenCode tag `v2.4.0`,
   commit `44aed4fd144611879046ae923c25541f913780ad`. This source exposes
   `execute.before`/`execute.after` with `tool`, `codemode`, `sessionID`,
   caller `agent`, `messageID`, `id`, and unknown `input`; after events
   distinguish `completed`/`result` from `error`/`error`.
2. Verify from repository source the DevLog Story Agent response contract:
   `mcp-server/.../DevLogStoryAgentTool.java` returns a JSON execution with
   terminal `status`, `aiTaskId`/`snapshotId`, `result`, and `diagnostics`;
   completed responses carry result analysis, scope, freshness/accounting where
   available, and `diagnostics.status`. The hook's completed status alone is
   insufficient.
3. Verify for this target:
   - native delegation tool name(s), aliases, and exact input schema;
   - whether `agent` at the hook-event top level is caller identity and how the
     target identity is represented in tool input;
   - hook registration, ordering, mutation rules, rejection behavior, result
     and error shapes, and plugin load/disposal behavior;
   - direct MCP, Code Mode outer `execute`, nested tool, nested delegation,
     interruption/cancellation, and terminal events that are actually
     supported;
   - session, parent/child, project/workspace and call identity available to
     the Gate, including cleanup/lifecycle notifications;
   - install/discovery and removal semantics for that exact release.
4. Treat actual `AiTaskStatus` as `CREATED`, `SUBMITTED`, `PROCESSING`,
   `COMPLETED`, `FAILED`, or `TIMED_OUT`; Core marks only `COMPLETED`, `FAILED`,
   and `TIMED_OUT` terminal. Treat `NOT_ESTABLISHED` as an envelope/result
   status where present, not a new task status. Do not invent `CANCELLED`;
   represent host cancellation according to the verified host event contract.
5. Legacy 1.18.11 and V2 2.4.0 are intentionally outside implementation
   support claims and remain `NOT_EVALUATED`; no platform changes are allowed
   to investigate them.
6. Inspect project agent configuration and preserve the current policy that
   `explore` is governed. Any additional governed identity must be backed by
   canonical policy and explicit approval.

**Phase gate:** if the V2 event shape, DevLog envelope, or project/workspace
scope cannot be determined, stop and present the missing evidence before
choosing an implementation shape. Legacy is intentionally unsupported rather
than silently inferred.

## Phase 2 — Add the exact failing regression

After Phase 1:

- Add a deterministic event fixture copied from the sanitized Story 0248 V2
  observation:

  ```js
  {
    tool: "subagent",
    input: {
      agent: "explore",
      description: "synthetic",
      prompt: "synthetic request without DEVLOG_PREFLIGHT",
    },
    sessionID: "synthetic-parent-session",
    agent: "synthetic-caller-agent",
    id: "synthetic-call",
  }
  ```

- Assert the current implementation does not recognize/govern it (red
  regression) before correction, then assert deterministic denial and the
  exact `DEVLOG_PREFLIGHT_REQUIRED` outcome after correction.
- Preserve the distinction between top-level hook `agent` (caller) and
  `input.agent` (V2 target) in fixtures and names.
- Add matching verified legacy contract fixtures; do not label the existing
  Gate's aliases “native legacy schema” until Phase 1 verifies them.

## Phase 3 — Minimal normalization and policy implementation

Approved repository-managed package path:

```text
opencode-mod/devlog-preflight-gate/
  package.json
  src/
    plugin.js
    plugin-adapter.js
    entry.js
    gate.js
  test/
    plugin-adapter.test.js
    installer.test.js
    gate.test.js
  scripts/
    install.mjs
    remove.mjs
    safe-paths.mjs
  README.md
```

The plan intentionally uses a small package local to OpenCode and keeps the
Companion package untouched. If the audited package or install conventions
show a better established repository location, return for owner approval
instead of silently changing this candidate path.

Planned responsibilities:

- `plugin.js`: export OpenCode V2's plain `{ id, setup }` shape. Avoid requiring
  runtime SDK installation because the disposable installer copies source files
  only; source-level hook behavior remains checked against SDK 2.4.0.
- `plugin-adapter.js`: register hooks through the exact verified host API, translate
  only verified hook events, and delegate the before-hook decision to the pure
  gate function.
- `gate.js`: normalize the verified native delegation contract; parse a
  structured DevLog result/handoff contract; evaluate governed policy
  deterministically; manage bounded, short-lived authorization metadata.
- Tests use Node's built-in `node:test` initially to avoid adding a dependency.
  If the verified runtime requires a different supported test runner, document
  and approve that change before adding dependencies.
- Do not put policy in `.opencode/agent/explore.md`; agent instructions explain
  handoff construction, while the deterministic Gate enforces it.

### Delegation normalization contract

The pure normalizer should return an explicit classification, not a boolean:

```text
NOT_A_DELEGATION
GOVERNED_DELEGATION(target, caller, session, project/location, call)
NON_GOVERNED_DELEGATION(target, caller, session, project/location, call)
AMBIGUOUS_GOVERNED_CANDIDATE(reason, available identities)
```

Names/fields in this conceptual record must match verified SDK fields in code.
Rules:

- recognize native delegation tools only from verified tool names;
- recognize V2 `input.agent` for the confirmed V2 2.4.1 event; retain legacy
  `task`/`subagent_type`/`subagentType` checks only as compatibility behavior
  already present in the installed Gate, without asserting legacy host support;
- if multiple supplied identity aliases conflict, classify as ambiguous and
  deny the candidate rather than choosing one;
- missing, empty, malformed, or unexpected identity on a recognized delegation
  operation cannot create an ungoverned bypass; preserve non-delegation tool
  behavior;
- retain existing `explore` governance; do not silently gate all subagents or
  add new governed agents.

### Preflight result and handoff contract

- Parse the host `execute.after` discriminator first. `status: "error"` or an
  MCP error is unsuccessful regardless of the tool call settling normally.
- Parse DevLog's actual structured result using a versioned, strict parser.
  Positive evidence requires a terminal successful result, required task and
  result identity, structurally valid context metadata and scope, and no
  diagnostic indicating timeout, failure, missing result, or contract error.
- `CREATED`, `SUBMITTED`, `PROCESSING`, `FAILED`, `TIMED_OUT`,
  `NOT_ESTABLISHED`, malformed/missing result, or transport/protocol error
  never grants governed delegation. `FAILED_NON_BLOCKING` follows the separate
  owner-approved failure-handoff rule above; it must never be represented as
  successful DevLog evidence.
- Establish a strict handoff representation consistent with
  `.opencode/agent/explore.md`, including project slug, intent, tool/status,
  task/snapshot identity, freshness/truncation/bounds/warnings/trust-tier
  summary, and known limitations. A structured fenced JSON block such as
  `DEVLOG_PREFLIGHT_V1` is a candidate encoding; freeze the format only after
  testing how the native host exposes the prompt and documenting it in the
  OpenCode agent instructions.
- Compare handoff identity/status/scope with the successful result recorded by
  the Gate for the same authenticated host session and project context. Plain
  text markers alone are never proof.
- Do not require source context to be `FRESH` merely because the handoff is
  current. Preserve documented freshness, truncation, grounding and warnings;
  accept only the same terminal-completion condition as the existing Gate,
  with the new structural checks. A stale/partial label is not relabeled or
  treated as success independently of the DevLog `COMPLETED` status.
- Do not persist raw prompts/results. Keep only bounded sanitized metadata
  required to match task, scope, issue time/expiry and call; logs contain
  decision code and pseudonymous IDs only.
- Enforce the owner-approved five-minute, same-session/project reuse policy.
  Duplicate event/call IDs must not mint, extend, or transfer authorization.
- If the host does not expose enough trusted information to bind a handoff to
  the current project/session, fail closed for governed delegation and report
  the compatibility limitation. Do not infer project identity from arbitrary
  prompt text.

## Phase 4 — Deterministic regression suite

Implement the matrix below as table-driven unit/contract tests. The first row
is the red-before-fix regression. Add fixture version, source commit, and
capture provenance to each native event fixture.

| Test group | Input/condition | Required result |
|---|---|---|
| Confirmed V2 regression | V2 `subagent`, target `agent:"explore"`, no handoff | DENY; exact diagnostic; no allow state |
| Positive V2 | Valid structured completed result + matching handoff/scope | ALLOW |
| Hook status | Host `execute.after` `error`; malformed after event | DENY |
| DevLog pending | `CREATED`, `SUBMITTED`, `PROCESSING` | DENY |
| DevLog unsuccessful | `FAILED`, `TIMED_OUT`, `NOT_ESTABLISHED` | DENY, except owner-approved `FAILED_NON_BLOCKING` workflow handoff below |
| Non-blocking failure | `FAILED_NON_BLOCKING` with the full owner-approved failure handoff | ALLOW only under that conditional policy; never mark as successful context |
| Non-blocking failure incomplete | Missing failure disclosure, task ID when available, limitations, or unavailable/unvalidated statement | DENY |
| Tool-vs-task status | Host tool completed but DevLog task unsuccessful | DENY |
| Structural failure | `STRUCTURAL_CONTRACT_ERROR` / protocol error / invalid envelope | DENY |
| Incomplete completion | Missing both task/snapshot IDs, result, or required scope on `COMPLETED` | DENY |
| Handoff validation | Missing marker/block, invalid JSON/schema/version, empty fields, wrong status | DENY |
| Handoff expiry | Handoff age at or beyond five minutes | DENY |
| Source freshness | Terminal `COMPLETED` with exact `STALE`/`PARTIALLY_FRESH` metadata | Preserve metadata; do not relabel or independently reject |
| Identity aliases | Single verified alias; matching aliases; conflicting aliases | Correct normalized identity; conflict DENY |
| Unexpected values | Wrong types, null, empty, whitespace, arrays/objects | DENY for ambiguous delegation candidate |
| Unrelated tool | Normal non-delegation tool | Existing behavior/no new rejection |
| Non-governed agent | Valid known non-governed delegation | Existing behavior preserved |
| Session/project scope | Handoff from another session or project/location | DENY |
| Concurrency | Parallel sessions/projects with different results | No cross-session/project state leakage |
| Replay | Duplicate event ID and repeated valid handoff | No duplicated/extended/transferable grant; distinct same-session/project calls may reuse within the five-minute TTL |
| Lifecycle cleanup | Plugin disposal and max-state eviction | Bounded state removed; no later authorization. Session-end cleanup only if a supported native hook is verified |
| Exceptions | Parser/hook/logging exception | Governed request does not become allowed; logs sanitized |
| Companion independence | Gate tests with no Companion and a mock Companion observer present | Same Gate decisions; no shared dependency |
| Code Mode | Outer `execute`, nested calls and nested delegation | Cover only verified host-supported hook surfaces; unknown remains UNKNOWN |
| Installation | Install/upgrade/rollback/remove against disposable config root | Deterministic and leaves normal profile untouched |

Tests must not use actual MCP credentials, external network, real repository
content, or mutate the normal profile.

## Phase 5 — Packaging and documentation

- Make the Gate source and tests canonical in the approved repository package.
- The Gate host entrypoint has no runtime npm dependency; source hook behavior
  is checked against the pinned SDK source described above. Avoid mutable
  `latest` references.
- Document the exact tested OpenCode CLI/service and SDK tuples, supported and
  unverified operations, minimum prerequisites, and the known `FAILED` policy.
- Provide an installer workflow that targets an explicit destination. By
  default, tests install only to a temporary config root. Do not write the
  user's global `~/.config/opencode/plugins` from tests or the implementation
  task.
- If OpenCode's verified version-specific package/config commands are not
  sufficient for deterministic rollback/removal, include narrowly scoped
  `scripts/install.mjs`, `scripts/remove.mjs`, and safe path validation in the
  Gate package. Require an explicit target config path, reject symlinked paths,
  refuse to overwrite unowned files, and test version-matched remove/install
  update and rollback in a temporary directory. Never default the target to
  the user's HOME.
- Verify install/update/rollback/removal in a disposable config directory,
  including preservation of unrelated plugins and configuration.
- Do not require Claude users to install or load this OpenCode package.
- Change `.opencode/agent/explore.md` only if the accepted handoff format
  requires a matching instruction update. No Claude or backend docs are in
  scope.

## Phase 6 — Isolated runtime validation

Run only after:

1. Implementation Plan approval;
2. explicit implementation authorization;
3. separate explicit runtime authorization for isolated experiments;
4. policy TTL/replay questions resolved;
5. exact binary/plugin/SDK artifacts and cleanup checks verified.

Use `runtime-validation-protocol.md`; do not run Desktop UI. The V2 negative
and positive scenarios are mandatory. Legacy is executed only with the
existing 1.18.11 binary in the disposable environment and is reported
`NOT_EVALUATED` if compatibility cannot be established safely.

## Phase 7 — Quality, review and acceptance

1. Run focused built-in test suite and package checks.
2. Run deterministic tests across all verified fixtures.
3. Execute authorized runtime matrix and record all skipped/unavailable rows.
4. Inspect final diff for scope, secrets, profile writes, and unintended
   Claude/backend/Companion changes.
5. Obtain independent security and general engineering review because this is
   a governance enforcement boundary.
6. Present test, runtime, review, and limitation evidence separately.
7. Wait for explicit human Story acceptance; neither a green test nor a merged
   PR qualifies as runtime compatibility.
8. Git delivery is a separate authorized stage; this plan itself does not
   commit or push.

## Expected implementation change set

Candidate, subject to Phase 1 findings and owner approval:

- `opencode-mod/devlog-preflight-gate/package.json`
- `opencode-mod/devlog-preflight-gate/src/entry.js`
- `opencode-mod/devlog-preflight-gate/src/plugin.js`
- `opencode-mod/devlog-preflight-gate/src/plugin-adapter.js`
- `opencode-mod/devlog-preflight-gate/src/gate.js`
- `opencode-mod/devlog-preflight-gate/test/plugin-adapter.test.js`
- `opencode-mod/devlog-preflight-gate/test/gate.test.js`
- `opencode-mod/devlog-preflight-gate/test/installer.test.js`
- `opencode-mod/devlog-preflight-gate/scripts/install.mjs` and
  `scripts/remove.mjs` only if the verified native install commands cannot
  provide the required reversible installation contract
- `opencode-mod/devlog-preflight-gate/README.md`
- `docs/stories/0249-opencode-v2-preflight-gate-hardening/story.md`
- `docs/stories/0249-opencode-v2-preflight-gate-hardening/runtime-validation-protocol.md`
- `docs/stories/0249-opencode-v2-preflight-gate-hardening/implementation-report.md`
- `.opencode/agent/explore.md` only if a format/documentation update is justified.

No file in this list is changed by preparation of this plan. If contract
discovery requires changing Claude, shared contracts, MCP/REST, backend
authorization, Companion, or the global profile, STOP and seek new scope
approval.

## Risks and stop conditions

- Native legacy input/hook contract differs from the current V2 SDK or cannot
  be verified: do not claim legacy support; return for support-scope decision.
- Host does not provide reliable project/session identity at the Gate boundary:
  fail closed or stop; never replace identity with prompt text.
- OpenCode host does not allow reliable negative/positive subagent runtime
  evidence in isolation: leave acceptance criteria unverified; do not claim
  runtime enforcement.
- The Gate's result parser cannot distinguish DevLog terminal success from
  wrapper transport success: no governed delegation is allowed until the
  contract is resolved.
- TTL/reuse policy would alter delegation workflow: wait for owner decision.
- Installation/removal cannot be proven reversible without touching the normal
  profile: do not deploy; report blocker.
- Any cross-platform/shared change, unexpected credential access, or cleanup
  ambiguity: STOP and report.

## Plan readiness

**Approved; implementation authorized; deterministic checks pass; isolated
V2-N runtime scenario PASS as recorded in `implementation-report.md` and
`runtime-validation-protocol.md`.** The positive runtime scenario and remaining
matrix are NOT_RUN; no global plugin has been changed, and no commit/push has
been created.
