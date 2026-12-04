# Story 0249 — Repository Analysis

## Workflow status

**Repository Analysis approved by the owner on 2026-11-26.**

The owner subsequently approved the Implementation Plan and implementation.
Runtime experiments, normal-profile installation, human Story acceptance, and
Git delivery remain separately gated.

### Owner decisions recorded after Repository Analysis approval

On 2026-11-26, before implementation began, the owner resolved:

- `FAILED_NON_BLOCKING` is a workflow handoff outcome, not successful DevLog
  evidence. It may authorize only when the observed DevLog result is a
  structurally valid `FAILED` or `NOT_ESTABLISHED`, and the matching handoff
  explicitly discloses failure/unavailability, preserves the failure code and
  known limitations, includes the task ID when present, and marks context
  unavailable/unvalidated.
- A handoff may be reused for distinct calls only in the same session/project
  for five minutes from the first result observation; replay does not extend
  that TTL.
- Ambiguous/malformed identities on recognized delegation candidates are
  denied; unrelated tools and valid non-governed agents retain existing
  behavior.

These owner decisions resolve the policy questions that were open when the
analysis was approved; they are not attributed to DevLog context.

## Repository state and Story identifier

- Repository: `Hopeful117/devlog-ai`.
- Remote baseline fetched and verified: `origin/main` =
  `94fdd24c19189c6f9fb633511a04eb667ee5efe5` (merge of PR #249).
- Baseline includes Story 0247, Story 0248, and ADR-084.
- The canonical catalog at this revision has story directories through 0248;
  no 0249 artifact exists. Proposed identifier: **0249**.
- The task worktree is `/tmp/devlog-ai-story-0249`, created from
  `origin/main` on branch `story/0249-opencode-v2-preflight-gate-hardening`.
- The existing Story 0248 worktree remains clean on its historical branch.
- The main workspace `/home/ludo/workspace/devlog-ai` is detached and has
  pre-existing modifications to `tools/devlog_mcp/runtime.py`,
  `tools/devlog_mcp/tests/test_runtime.py`, plus untracked ADR-084 and Story
  0246/0247 artifacts. Those changes were not edited or copied.
- No runtime experiment, Desktop launch, Gate modification, dependency
  installation, commit, or push was performed for this task.

## DevLog preflight and provenance

The required `devlog_story_agent` preflight was attempted with a stable
idempotency key and a bounded file allow-list, resolved against
`94fdd24c19189c6f9fb633511a04eb667ee5efe5`.

- Task/snapshot IDs observed: `a1798336-892e-46dc-8acf-052cc5dd5a19` and
  `251d8ba0-271a-4b5c-9b5e-2005ceae641b`.
- Both snapshots reached terminal `FAILED`,
  `failureCode=GROUNDING_REQUESTED_FILE_SCOPE`.
- The first result had `POLL_TIMEOUT` / `lastKnownStatus=SUBMITTED`; exact
  same-key resume returned a second task ID rather than the first ID.
- Freshness: `PARTIALLY_FRESH`, state `STALE`, revision consistency
  `CONSISTENT`; projection was pinned to current `origin/main`.
- Bounds: 60 selected of 1,148 candidates, 6,940 of 12,000 tokens, 1,088
  discarded. The response marked `truncated: true`.
- Warnings: `REPOSITORY_CONTEXT_BUDGET_APPLIED`,
  `EVIDENCE_SUMMARY_TRUNCATED`, `CONTENT_ENRICHMENT_TRUNCATED`,
  `PROJECT_CONTEXT_STALE`.
- Trust tiers exposed included `TRUSTED`, `HUMAN_AUTHORED`, and
  `TECHNICAL_EVIDENCE`; the selected material was noisy and did not produce a
  grounded usable synthesis. No conclusions in this analysis rely on it.
- DevLog limitation: visible `DEVLOG_CONTEXT_ERROR` —
  `GROUNDING_REQUESTED_FILE_SCOPE`; both observed task snapshots failed.
  Repository source at the verified revision is the evidence for current state.

The request did not resolve a verified Story UUID for 0249 (which is not yet
registered). No UUID was invented. The differing task IDs on the same-key
resume are recorded as an observed protocol anomaly; this analysis does not
attribute its cause without trace evidence.

## Sources inspected

### Mandatory Story and decision sources

- `docs/decisions/ADR-084.md`: accepted cross-platform architecture, Gate
  independence, separate Story requirement, compatibility evidence standards.
- `docs/decisions/ADR-006.md`: AI output is non-authoritative; human validation
  boundary.
- `docs/decisions/ADR-063.md`: authorization precedes retrieval; scope and
  provenance are not transport-defined.
- `docs/decisions/ADR-067.md`: Java/Core alone constructs, scopes, and
  authorizes EngineeringContext.
- `docs/decisions/ADR-070.md`: authenticated principal and project/snapshot
  authorization are distinct; expired snapshots fail closed; no implicit
  unauthenticated bypass.
- `docs/decisions/ADR-077.md`: MCP technical identity, optional human
  delegation, and task credential authorization are separate relationships.
- `docs/decisions/ADR-078.md`: OpenCode technical actor, Core project
  authorization, and provider task policy are distinct; project slug does not
  confer authority.
- `docs/decisions/ADR-081.md`: structured error provenance, bounded retry, and
  fail-closed defaults for authorization, delegation, invalid protocol, and
  unknown errors.
- `docs/stories/0247-claude-companion-regression-baseline/`: establishes that
  Claude has a documented baseline but no verified runtime regression baseline;
  it forbids parity inference and unrelated Claude changes.
- `docs/stories/0248-devlog-opencode-native-compatibility-spike/story.md`,
  `repository-analysis.md`, `implementation-plan.md`,
  `implementation-report.md`, and `runtime-validation-protocol.md`: records the
  confirmed V2 bypass, exact tested evidence, Gate hash, version observations,
  and untested positive path.
- `.opencode/agent/explore.md` and repository/global `AGENTS.md`: define the
  parent-to-explorer handoff requirement, DevLog preflight procedure, context
  failure reporting, and human approval boundaries.

### Implementation and contract sources

- The installed Gate was read-only inspected at
  `~/.config/opencode/plugins/devlog-preflight-gate.js`; SHA-256:
  `5022ae33ab17f1057587efd1a0bf771e058b20d9542424d59f309524f85c4250`.
- No canonical Gate implementation, test, installer, or deployment source is
  present in the `origin/main` Git tree. `.opencode/agent/explore.md` is
  workflow instruction, not a gate implementation.
- Local `@opencode/plugin` package manifest declares `2.4.0`. Its installed
  `dist/promise/tool.d.ts` defines `execute.before` and `execute.after` payloads:
  tool, sessionID, agent, messageID, call id and input; after payload is a
  discriminated `completed`/result or `error`/error union.
- The installed SDK adapter implementation documents that only
  `execute.before` may reject a tool call; a rejection fails that call. The
  `execute.after` callback observes either completed result or error and is not
  the enforcement point for a not-yet-dispatched operation.
- In this hook contract, top-level `event.agent` is the current/calling agent
  identity. The V2 `subagent` target is the separate `event.input.agent` field
  observed in Story 0248. A normalizer must not confuse caller identity with
  delegation target identity.
- Official OpenCode plugin documentation currently describes global plugin
  discovery under `~/.config/opencode/plugins/` and project discovery under
  `.opencode/plugins/`. This is current documentation, not proof that legacy
  CLI 1.18.11 has identical loading/API behavior.
- Official current references consulted:
  [Plugins](https://opencode.ai/docs/plugins/) and
  [Agents](https://opencode.ai/docs/agents/). They are unversioned current
  docs; the tagged versioned runtime remains necessary for compatibility claims.
- The active shell CLI reports `opencode 1.18.11`. The existing Desktop
  processes report Desktop 2.4.1 and run service CLI from
  `~/.config/ai.opencode.desktop/cli/2.4.1-x64/opencode-cli`; these were
  inventoried, not launched for this task. Local SDK package is 2.4.0.
- Story 0248 previously performed an isolated runtime probe against the V2
  2.4.1 service CLI and observed the native subagent inputs below. This is the
  only direct runtime evidence cited here. The exact SDK loaded by Desktop's
  service and any 2.4.0 pairing remain unverified.

## Confirmed root cause

### Confirmed fact — tested V2 tuple

In the Story 0248 isolated OpenCode V2 CLI/service 2.4.1 probe:

```js
{ agent: "explore", description: "...", prompt: "..." }
```

arrived through the native `subagent` tool. The unchanged Gate's
`isExploreTask` only recognizes `input.tool === "task"` or `"subagent"` and
looks for `args.subagent_type === "explore"` or
`args.subagentType === "explore"`. It never inspects `args.agent`. Therefore
the tested V2 request was not classified as governed. The hook did not emit
`DEVLOG_PREFLIGHT_REQUIRED`; the tool completed and created a child session.
This is a **confirmed enforcement defect for that tested tuple**, not a
hypothesis.

The installed Gate's helper tests only establish helper behavior for the
legacy alias shape; they do not establish native V2 dispatch behavior. The V2
positive host scenario was not run.

### Additional source-level defects and risks

These are confirmed properties of the inspected source, but their host impact
must be proven in the approved implementation stage:

1. **Preflight completion is over-classified.** `afterTool` serializes the event
   and labels it `FAILED_NON_BLOCKING` only when text happens to match
   `DEVLOG_CONTEXT_ERROR` or `FAILED_NON_BLOCKING`; every other response is
   labeled `COMPLETED`. The installed code does not inspect the V2 SDK's
   `status: "error"` discriminator, structured MCP `isError`, DevLog task
   status, task ID, result envelope, grounding, freshness, or projection
   contract. A successful host hook return can thus be confused with a
   successful DevLog analysis.
2. **Handoff validation is substring-based.** The prompt/instructions need only
   contain `/DEVLOG_PREFLIGHT/` and text matching
   `status: COMPLETED` or `status: FAILED_NON_BLOCKING`; no structured fields,
   provenance, task identity, project, session, expiry, or evidence validation
   are performed.
3. **Alias conflicts are ambiguous.** The matcher accepts either legacy alias
   independently. If one identity alias says `explore` and another contains a
   conflicting value, the current `OR` predicate still classifies the request
   as `explore`; no conflict rejection exists.
4. **Unknown delegation identities are not classified.** A native delegation
   event with absent/malformed target identity simply fails `isExploreTask` and
   returns without a Gate decision. Whether to reject all malformed native
   delegation attempts or only recognized governed agents must be resolved
   without silently broadening policy to unrelated subagents.
5. **Session authorization is under-specified.** A single in-memory Map is
   keyed by host session ID, capped at 100 entries with LRU eviction. It stores
   no project/workspace identity, task/call identity, completion timestamp,
   expiry, or source evidence and has no observed session-end cleanup. Whether
   host session IDs can collide across projects/servers and whether hooks
   identify nested Code Mode calls require verified runtime evidence.
6. **Failure token is ambiguous.** The Gate allows both `COMPLETED` and
   `FAILED_NON_BLOCKING`, while the workflow documentation separately says
   failed/unavailable context may be reported and repository work may continue.
   The scope of permission to continue via `explore` after a terminal DevLog
   failure therefore needs an explicit human policy decision; this Story must
   not silently choose.
7. **Contract paths remain unverified.** Story 0248 confirms direct and Code
   Mode MCP hook observations under a particular 2.4.1 setup, not whether
   `subagent` can occur inside Code Mode, how nested dispatch is represented,
   or whether legacy CLI 1.18.11 accepts this plugin source/API. Do not add
   aliases or event assumptions without evidence.

## DevLog preflight lifecycle and authorization boundary

Repository evidence establishes the Core `AiTaskStatus` values:
`CREATED`, `SUBMITTED`, `PROCESSING`, `COMPLETED`, `FAILED`, and `TIMED_OUT`.
The Core enum marks only `COMPLETED`, `FAILED`, and `TIMED_OUT` terminal.
MCP `devlog_story_agent` returns a structured execution envelope; it may expose
task IDs and diagnostics. The tool itself performs bounded submit/resume and
polling, but transport-level completion is not equivalent to a successful
task result. For a completed task, the MCP adapter attempts to retrieve the
analysis; if result retrieval fails or times out, the response is a completed
execution without a usable result.

The newer asynchronous protocol exposes separate submit, snapshot, result,
projection and follow-up operations. The observed registered task states do
not include `CANCELLED`; cancellation is not assumed as a Core task status.
`NOT_ESTABLISHED` appears in Story Agent execution/callback contracts, but not
in `AiTaskStatus`; it must be treated as an envelope/result status, not an
invented Core lifecycle state.

For this Gate, only a structurally valid, terminal `COMPLETED` execution with
usable validated result and a valid scope-bound handoff can be proposed as
positive evidence. `CREATED`, `SUBMITTED`, `PROCESSING`, `TIMED_OUT`,
`FAILED`, `NOT_ESTABLISHED`, task/result mismatch, missing task ID, missing
result, malformed response, stale/expired handoff, or authorization-scope
mismatch must not authorize. Source freshness remains distinct from handoff
age. The existing Gate accepts `COMPLETED` without requiring `FRESH`;
implementation must preserve freshness, truncation, warnings and grounding
metadata without relabeling it. `FAILED_NON_BLOCKING` was resolved later by the
owner as recorded above. The Gate must not invent DevLog lifecycle states or
replace Core authorization.

### Existing Gate state machine (source observation)

```text
before DevLog tool -> remember(session, SUBMITTED)
after DevLog tool  -> remember(session, regex-based COMPLETED or FAILED_NON_BLOCKING)
before explore     -> allow if textual handoff matches and stored status is
                      COMPLETED or FAILED_NON_BLOCKING; otherwise throw
```

This state machine has no explicit transition for platform error, malformed
result, unknown status, pending task after the hook, expiry, project switch,
session end, or concurrent operation correlation.

## Platform versions and compatibility evidence

| Tuple | Evidence available now | Status |
|---|---|---|
| OpenCode legacy CLI 1.18.11 | Installed shell CLI reports this version; no legacy hook/subagent regression was run in this task | Runtime compatibility **NOT EVALUATED** |
| OpenCode V2 CLI/service 2.4.1 | Story 0248 isolated runtime observed `subagent` event input keys `agent`, `description`, `prompt`; missing-handoff bypass reproduced | Defect **CONFIRMED** for tested tuple |
| OpenCode Desktop 2.4.1 | Existing process/version observed; no launch or Gate test in this task | Gate compatibility **NOT EVALUATED** |
| `@opencode/plugin` 2.4.0 | Local package manifest and installed hook declarations inspected | SDK declarations inspected; actual Desktop service pairing not proven |
| OpenCode V2 CLI 2.4.0 | Mentioned in ADR-084 and prior audit, but not runtime tested here | **NOT EVALUATED** |

No version was upgraded/downgraded. Current official plugin/agent documentation
was consulted, but it is not a substitute for tagged legacy and V2 source plus
runtime tests. Context7 resolution was unavailable due monthly quota; direct
official docs and local installed SDK declarations were used. The exact legacy
hook/delegation schema must be verified before claiming support.

## Ownership and installation model

- The Gate's only source found is the installed user-global file under
  `~/.config/opencode/plugins/`. It is loaded in the global OpenCode plugin
  directory; its source is outside the repository and is not version-controlled.
- `origin/main` contains no Gate source, deterministic tests, installer,
  rollback/removal instructions, or version support declaration.
- `.opencode/agent/explore.md` states handoff requirements but cannot enforce
  them against a host tool call.
- The local user config declares `@opencode/plugin@2.4.0`; this does not make
  the Gate source canonical and does not establish legacy compatibility.
- A repository-managed OpenCode-only source/package adjacent to, but independent
  of, `opencode-mod/devlog-companion/` is a candidate for the later plan. The
  exact path and whether to install as a source file, local package, or pinned
  plugin entry require compatibility investigation and human approval.
- Do not copy over, edit, disable, install, or remove the global Gate during
  Story preparation. Installation to the ordinary profile must remain a
  separately authorized deployment action.

## Cross-platform and architecture impact

The correction is intended to be strictly OpenCode-specific. No shared code
exists for the Gate in the repository, and the inspected implementation imports
`@opencode/plugin`; no Claude plugin, hook, manifest, installer, MCP/REST
contract, or DevLog Core component needs to change.

This boundary must be verified in implementation by keeping files isolated to
the new OpenCode Gate package/docs and checking the complete diff. If any shared
DevLog contract, backend authorization, MCP/REST contract, or Claude integration
becomes necessary, stop and seek explicit scope/architecture approval rather
than broadening this Story.

Story 0247 is documentary evidence only; it does not establish a runtime Claude
baseline. No Claude runtime regression claim can be made. ADR-084 requires
separate per-platform evidence and disallows compatibility-by-analogy.

## Security and governance impact

- The Gate is a local deterministic workflow enforcement layer, not the
  authority for DevLog project or snapshot access. ADR-070/078 place that
  authority in Core.
- Handoff content is currently plain prompt text and is forgeable. It must not
  be treated as cryptographic proof or a substitute for task/session/project
  binding. The implementation plan must determine what host-provided identities
  and result contracts can be reliably correlated.
- Authorization must fail closed for governed requests when the Gate cannot
  validate a required handoff, while unrelated operations preserve current
  behavior.
- Avoid retaining prompts/results in logs or state; keep only bounded,
  sanitized, short-lived decision metadata needed for correlation.
- Concurrency, replay, expiry, project switching, session cleanup, and hook
  exceptions are security-relevant test dimensions.
- The failed-context exception was resolved after analysis approval by the
  owner's explicit conditional `FAILED_NON_BLOCKING` handoff decision above.

## Proposed deterministic regression matrix

The expected outcomes below assume a governed delegation and valid policy
scope. The `FAILED_NON_BLOCKING` decision was unresolved at analysis time and is
now resolved by the owner decision recorded above.
Where practical, first add the exact Story 0248 V2 input as a failing
regression against the currently ineffective predicate, then make it pass after
the correction. Assert both the deny decision and the absence of an authorized
child delegation.

| Scenario | Expected |
|---|---|
| Existing legacy `task` aliases, no handoff | Deterministic predicate may deny; native legacy contract/runtime remain NOT_EVALUATED |
| V2 `subagent`, `agent: "explore"`, no handoff (Story 0248 regression) | DENY |
| V2 with valid terminal-success result and scoped handoff | ALLOW |
| Legacy with valid handoff | Native compatibility NOT_EVALUATED; no claim |
| Pending `CREATED`, `SUBMITTED`, or `PROCESSING` task | DENY |
| DevLog `FAILED`, `TIMED_OUT`, or `NOT_ESTABLISHED` result | DENY except the owner-approved, structurally matched `FAILED_NON_BLOCKING` handoff path |
| MCP tool transport success with DevLog task failure | DENY |
| `STRUCTURAL_CONTRACT_ERROR`, malformed envelope, missing task/result ID | DENY |
| Missing, malformed, stale/expired handoff | DENY |
| Handoff from another session/project | DENY |
| Conflicting `agent`, `subagent_type`, `subagentType` aliases | Safe DENY for governed candidate |
| Empty, unknown, non-string or unexpected nested identity | Safe DENY when request is governed; unrelated input remains unaffected |
| Unrelated non-governed tool | Existing behavior preserved |
| Concurrent independent sessions/projects | No decision-state leakage |
| Replay or duplicate event/call | Cannot extend or transfer authorization |
| Hook throws or logging fails | Governed action fails closed; observer-only errors do not create authorization |
| Companion absent / present | Gate behavior unchanged and independent |
| Code Mode outer `execute`, nested tool, direct path | Test only paths verified as supported by native runtime contract |
| `FAILED_NON_BLOCKING` handoff | Unresolved at analysis time; subsequently resolved by owner decision in the addendum above |

## Proposed runtime-validation outline

Runtime execution is not authorized by this analysis. The later versioned
protocol must include:

1. Pin exact host/SDK tuple and verify the actual loaded Gate artifact/hash.
2. Use dedicated disposable HOME and XDG roots, synthetic project configuration
   and synthetic credentials only; point model and MCP to loopback fixtures.
3. Enforce network isolation (e.g. `bwrap --unshare-net` where available),
   process ownership, bounded timeout, process reaping, and cleanup traps.
4. Negative V2: invoke actual native `subagent` with `agent: "explore"` and no
   valid handoff. Observe Gate active, actual hook input, explicit
   `DEVLOG_PREFLIGHT_REQUIRED`, no child session, and no child exploration.
5. Positive V2: provide deterministic synthetic terminal-success preflight and
   handoff bound to the proper project/session; repeat the same delegation.
   Observe validation, allowed decision, expected child session, and no unrelated
   policy weakening.
6. Exercise invalid/pending/failed/cross-session/cross-project/concurrent cases,
   direct and Code Mode only where supported and authorized.
7. Run legacy 1.18.11 separately; do not infer it from V2. If it cannot be
   safely exercised, report legacy compatibility `NOT_EVALUATED`.
8. Capture sanitized logs/event metadata only. Never record credentials, raw
   prompts, or full payloads.
9. Stop and reap owned processes; remove only marker-owned disposable paths;
   verify the ordinary user profile and its Gate hash are unchanged.
10. Do not inspect, restore, or delete the historical partial
    `/tmp/opencode/devlog-companion-0248-runtime-20261126` profile without
    separate approval. Report this cleanup limitation.

Required evidence includes hook input/output and terminal tool outcome, Gate
decision marker, parent/child session inventory, fixture request counts, model
request count, process list before/after, disposable path absence, and
before/after hashes/config metadata for the normal profile with secrets
redacted.

## Expected implementation files (historical analysis; subsequently approved)

At analysis time these paths were candidates. The owner subsequently approved
the Implementation Plan, which selected the Gate package path and authorized
the listed implementation scope:

- OpenCode-only Gate source and package metadata under the approved
  `opencode-mod/devlog-preflight-gate/` directory.
- Deterministic unit/contract tests and synthetic event/result fixtures beside
  that Gate package.
- Gate-specific install/update/rollback/removal documentation and the
  versioned runtime validation protocol within Story 0249.
- `.opencode/agent/explore.md` for the approved handoff-format instruction.
- Story 0249 `implementation-report.md` after authorized implementation and
  validation.

No Claude Companion, backend, MCP/REST, shared DevLog contract, Companion
package, global user config, or historical temporary profile file is in scope.

## Dependencies, blockers, and questions

1. **DevLog context unavailable:** preflight failed with
   `GROUNDING_REQUESTED_FILE_SCOPE`; stale, partially fresh and truncated
   projection. No validated historical synthesis informs this analysis.
2. **Same-key resume identity anomaly:** two observed failed task snapshots had
   different IDs; cause unknown. Not repaired here.
3. **Legacy contract not yet established:** installed CLI 1.18.11 alone does
   not prove hook schema, loading, delegation inputs, or behavior.
4. **Policy ambiguity:** resolved after analysis approval by the owner decision
   addendum above.
5. **Handoff authentication/scope:** text markers alone do not prove task
   success or bind project/session; available host identity and correlatable
   result contracts need analysis and runtime evidence.
6. **Canonical source/install path:** the owner-approved plan selected the
   repository Gate package path and disposable explicit-path installer. Native
   runtime installation behavior remains unverified.
7. **Runtime authorization:** negative and positive isolated host experiments
   are mandatory acceptance evidence but explicitly outside this current task.
8. **Historical partial profile:** prior cleanup/restoration is unresolved and
   cannot be fixed by this Story without permission.
9. **No Desktop/Companion change:** ensure implementation remains isolated;
   no Claude runtime baseline is available.

## Vault outcome

Obsidian was not consulted. Repository ADRs, Stories, source, and the confirmed
host evidence establish the project-specific constraints; no conclusion here
depends on transverse vault material.

## Readiness

**Repository Analysis approved; implementation subsequently authorized.**
DevLog context was attempted but unusable; repository evidence is authoritative
for current physical state. Implementation is confined to the OpenCode Gate,
handoff instructions, and Story 0249 artifacts. No runtime experiment, normal
profile change, or Git delivery has been performed.
