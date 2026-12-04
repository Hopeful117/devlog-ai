# Story 0250 — Runtime Validation Harness V1

## Status

**Story definition and Repository Analysis approved by the owner on
2026-11-26. The owner approved the Implementation Plan and authorized the
repository implementation on 2026-11-27. Runtime authorization remains
separate and pending.**

This Story defines a small, version-controlled runtime harness for DevLog
platform integrations. It is an engineering-infrastructure Story, not a
Companion feature Story. Approval of this Story and its Repository Analysis
does not authorize implementation, runtime experiments, dependency
installation, or changes to a platform profile.

## Identifier and provenance

- The active repository catalog at HEAD `13c27737a97f7b86a00a0011b80bd4c92c671f78`
  contains Stories through 0248.
- Story 0249 is present as a prepared, untracked Story in the separate
  `/tmp/devlog-ai-story-0249` worktree, based on `94fdd24c19189c6f9fb633511a04eb667ee5efe5`.
- No Story 0250 exists in either inspected worktree. **0250** is selected to
  avoid colliding with the already-prepared Story 0249. The registry/catalog
  status of 0249 is not inferred from its presence in a separate worktree.
- The canonical repository for this preparation is the current
  `story/0248-opencode-native-compatibility-spike` worktree. Story 0249's
  worktree is read-only supporting evidence.

## Problem

Story 0249's V2 positive runtime attempt and its follow-up
`experimental.full_codemode:true` probe cannot currently be reproduced from
version-controlled infrastructure. The follow-up reached OpenCode and its MCP
fixture but its runner crashed while composing the final summary, before
persisting the model-facing tool inventory. That outcome is **INCONCLUSIVE**;
it is a confirmed harness reliability defect, not evidence of a Gate policy or
feature-flag defect.

Earlier disposable harnesses also drifted in configuration, omitted effective
model/tool and compaction observations, and discarded diagnostic context when
temporary profiles were removed. Reconstructing fixtures and cleanup commands
for each experiment has repeatedly cost evidence and reviewability.

## Objective

Create a minimal, reusable, version-controlled harness that can run bounded,
isolated OpenCode CLI scenarios against deterministic local model and MCP
fixtures; persist sanitized evidence as events occur; report scenario,
runner, runtime, evidence, cleanup, and configuration-integrity outcomes
separately; and support later, separately authorized resumption of Story 0249.

The harness must distinguish an infrastructure failure from behavior of the
plugin or Gate under test. It must never infer runtime success from a CLI exit
code alone.

## Architecture

Apply ADR-084's principle **multi-platform by design, native by implementation**:

- Define only demonstrated platform-independent responsibilities: a small
  result schema, shared outcome vocabulary, and evidence rules where these are
  genuinely common.
- Keep OpenCode configuration, runtime invocation, plugin selection, event
  capture, model/MCP fixtures, and process/profile lifecycle in a native
  OpenCode adapter.
- Keep host-specific configuration and evidence explicitly labeled. No
  synthetic common lifecycle or API is to be imposed on OpenCode and Claude.
- OpenCode is the only executable platform adapter in V1. Claude remains an
  explicit future compatibility consumer; this Story does not add a Claude
  adapter.
- Prefer Node.js built-ins and the repository's existing JavaScript test
  conventions. Add no dependency unless the approved plan establishes a
  concrete need.
- Do not add a generic orchestration framework, empty adapter directories, or
  abstractions for hypothetical products.

Candidate layout, subject to repository analysis and approved plan:

```text
runtime-tests/
├── README.md
├── shared/
│   └── result-contract/       # only the small cross-platform result contract
└── opencode/
    ├── fixtures/              # deterministic local model and MCP fixtures
    ├── profiles/              # templates, not user profiles or credentials
    ├── scenarios/             # OpenCode-specific scenario definitions
    ├── runner/                # invocation, evidence, process/profile lifecycle
    └── tests/                 # deterministic harness tests
```

`shared/result-contract` is justified only if the implementation establishes
that scenario outcome semantics are host-independent. Scenario definitions,
runtime adapters, configuration, evidence capture, and lifecycle remain under
`opencode/`. The final layout must follow repository conventions rather than
adopting this tree mechanically.

## V1 capabilities

The harness will provide:

- An explicitly selected absolute OpenCode executable; no implicit `PATH`
  resolution for the tested runtime.
- Version verification before scenario execution and a clear mismatch result.
- A unique disposable HOME/XDG/profile and synthetic project per run.
- Deterministic local model and synthetic MCP fixtures, with no external AI
  provider or DevLog credential.
- Explicit model tool capability, context/output limits, feature flags,
  agent permissions, and plugin candidate path/revision/hash.
- External-network isolation with a platform-specific isolation mechanism.
  V1 must fail closed if its selected isolation mechanism is unavailable; it
  must not silently continue without isolation.
- A bounded wall-clock execution time and ownership-tracked runtime/fixture
  processes; cleanup may terminate only processes started and identified by the
  harness.
- Incremental sanitized evidence writes independent of successful runner or
  CLI completion.
- A versioned machine-readable result document, plus append-only phase evidence.
- Disposable profile cleanup on success, failure, timeout, and interruption;
  sanitized evidence is retained separately from the disposable profile.

## Evidence and result semantics

The harness must capture, where observable and supported by the pinned runtime:

1. Runner startup and effective invocation inputs.
2. Runtime startup, selected executable/version, and termination.
3. Plugin loading, setup and hook registration evidence; distinguish direct
   observation from inference.
4. Effective model identity, declared limits/capabilities, and any supported
   runtime-observed values. Unobservable effective values remain `UNKNOWN`.
5. MCP connection and `tools/list` discovery.
6. Effective session tool registry and model-facing tool names/schemas, as
   distinct evidence surfaces.
7. Direct MCP exposure versus Code Mode-only exposure (`execute` or the
   verified runtime equivalent), without assuming tool names from unversioned
   documentation.
8. Compaction events and explicit absence/unavailability of telemetry.
9. MCP calls, native subagent attempts/dispatch, Gate decisions, and parent /
   child session inventory when applicable.
10. Cleanup outcome and configuration-integrity checks.

Each evidence phase is persisted as a bounded sanitized record when observed.
Raw prompts, credentials, environment dumps, complete provider responses,
unnecessary repository data, and raw tool payloads are not retained. Model
request evidence is limited to the fields required to classify model-facing
tools and the configured model/limits; tool schemas are structurally projected
and size-bounded.

The result contract must independently represent:

- `scenarioOutcome`: `PASS`, `FAIL`, `INCONCLUSIVE`, or `NOT_EVALUATED`.
- `runnerOutcome`: completed, failed, timed out, interrupted, or prerequisite
  failure, with a bounded reason.
- `runtimeOutcome`: started, normal termination, unexpected termination,
  startup failure, or unknown.
- `evidenceCompleteness`: complete, partial, absent, or unknown, with missing
  phases identified.
- `cleanupOutcome`: complete, failed, partial, or unknown.
- `configurationIntegrity`: verified unchanged, changed, not checked, or
  unknown, with applicable baseline hashes.

A runner exception after a model request is a runner failure and may leave a
scenario `INCONCLUSIVE`; it is not automatically a plugin `FAIL`. A missing
phase must be explicit, not represented by an empty successful-looking field.
Results must preserve the observation and the expected behavior separately.

## Initial OpenCode scenario catalog

### A — Runtime smoke

Start the selected isolated CLI, connect to the deterministic local model,
record startup/request/termination evidence, and verify cleanup and evidence
retention.

### B — MCP tool exposure

Run explicit configurations for `experimental.full_codemode:false` and
`experimental.full_codemode:true`, with all other declared scenario settings
held constant. Record MCP discovery, post-connection effective registry, and
model-facing names/schemas. Classify exposure as direct MCP, Code Mode-only, no
exposure, or unknown. The synthetic model always returns static text and must
not issue tool calls.

The observed classification and the configured expected result are separate.
The harness must collect enough evidence to call the outcome `PASS`, `FAIL`, or
`INCONCLUSIVE` under a version-specific expectation; it must not encode an
unverified universal expectation for either flag.

### C — Native MCP dispatch

Have the deterministic model issue one known synthetic MCP call and verify the
fixture's terminal result and host observation. Keep this independent of Gate
authorization and never use a real DevLog service.

### D — Gate negative delegation

Attempt the governed native delegation without a valid handoff; record the
native attempt, Gate denial, terminal host result, and absence of child
execution. This scenario is OpenCode-specific and is only run with the selected
Gate candidate.

### E — Gate positive delegation

Provide a contract-valid synthetic preflight result and matching handoff, then
record the allowed delegation and expected child session. This is a separate
scenario and result from D. It must not weaken policy or synthesize Gate state.

Scenarios D and E are intended to support future Story 0249 runtime
resumption. Harness readiness, their execution, their outcomes, and Story 0249
acceptance remain separately traceable. The harness Story must not close Story
0249 or convert its existing negative **PASS** or positive **INCONCLUSIVE**
into a different result.

## Deterministic self-validation

Use the existing Node built-in `node:test` style. Tests must include:

- Deterministic profile/config generation for both full Code Mode flag values,
  model limits/capabilities, MCP fixture identity, agent permissions, and
  explicit plugin selection.
- Runtime version match/mismatch and missing executable.
- Result classification for scenario behavior versus runner/runtime failures.
- Append-as-observed evidence, schema validation, bounded sanitization, and
  partial evidence recovery after an injected runner exception.
- The Story 0249 summary-failure category (exception after CLI termination and
  after model request); previous observations must still be recoverable.
- Timeout, unexpected CLI exit, model/MCP fixture startup failure, and
  termination of only owned processes.
- Cleanup on normal exit, setup failure, runtime failure, exception, timeout,
  and interruption; cleanup failure must remain visible.
- Before/after configuration-integrity checks and refusal to mutate normal
  profiles.
- Direct MCP, Code Mode-only, no-exposure, and insufficient-evidence
  classification without issuing tool calls in Scenario B.

`node --check` alone is not sufficient. Run deterministic unit/integration tests
and an authorized isolated smoke and exposure scenario before claiming harness
operation. Runtime tests must not be represented as Gate acceptance.

## Security, isolation, and retention

- Never modify the normal OpenCode profile, globally installed Gate, active
  Desktop service, Claude configuration, DevLog backend, or user credentials.
- Do not terminate a process unless the harness has recorded ownership and
  verified its process identity; PID reuse/ambiguous ownership fails closed.
- Use a cleared, allowlisted environment and loopback-only synthetic services.
- Baseline and verify hashes for relevant global configuration/plugin files
  without displaying their contents or secrets.
- Put generated profiles, databases, raw host logs, and fixtures outside
  tracked source paths. Keep raw runtime databases/logs in the disposable
  profile and delete them; preserve only explicitly sanitized evidence.
- Define a bounded retention policy for sanitized evidence, including a
  configurable evidence destination and a documented cleanup command. Do not
  make permanent retention or upload the default.

## Dependencies and relationship to Story 0249

- Story 0249 is the consumer and immediate unblock target. Its recorded V2-N
  negative runtime result remains **PASS**; V2-P and the
  `experimental.full_codemode:true` exposure probe remain **INCONCLUSIVE**.
- This Story builds reusable infrastructure and validates its own operation.
  It does not correct Gate policy, change the Gate package, rerun the failed
  probe, or accept Story 0249.
- Once 0250's harness implementation and its own authorized A/B checks are
  accepted, Story 0249 may select the harness and Gate candidate and request
  separate authorization for D/E. The D/E outcomes must be added to Story 0249
  as their own evidence; passing the harness Story is not a substitute.
- The corrected external probe runner is an unvalidated seed, not a dependency
  whose correctness is assumed.

## Proposed acceptance criteria

1. The retained Story 0249 artifacts are inventoried with reuse decisions,
   hashes/provenance, known defects, and explicit unvalidated status.
2. A small version-controlled harness is placed in a repository-approved
   location, with OpenCode as the only executable platform adapter.
3. Each run requires an explicit executable path and verifies the exact
   requested version before launching a scenario.
4. Disposable profile and synthetic project generation are deterministic and
   do not touch normal user configuration.
5. Reusable local model and MCP fixtures support static response and an
   explicit synthetic tool invocation; Scenario B cannot emit a tool call.
6. Model capabilities, context/output limits, feature flags, agent permissions,
   and plugin candidate selection are explicit in the sanitized run
   configuration.
7. External network isolation is enforced or the run fails before runtime
   startup; no unisolated fallback exists.
8. Sanitized evidence is durably appended during execution and remains
   recoverable after runner failure, timeout, or unexpected CLI termination.
9. Missing observations are explicit; direct and Code Mode-only exposure are
   distinguished only from model-facing request evidence.
10. The result contract separately reports scenario, runner, runtime, evidence,
    cleanup, and configuration-integrity outcomes.
11. A runner failure after model request cannot by itself classify the plugin
    or Gate as failed.
12. Owned process tracking and cleanup work on success and failure and never
    terminate unrelated OpenCode/Desktop processes.
13. Sanitization, partial recovery, cleanup, timeout, startup-failure,
    unexpected-exit, and runner-after-CLI-exit cases have deterministic tests.
14. An isolated Scenario A smoke proves local model connectivity, incremental
    evidence, runtime termination, and cleanup.
15. Scenario B runs both explicit `full_codemode` settings and persists enough
    evidence to classify each result; successful exposure is not required.
16. Scenario C can exercise a synthetic native MCP invocation independently of
    Gate policy.
17. The harness can select an explicit Gate candidate for later D/E use while
    keeping these outcomes separate from Story 0249 and from each other.
18. No implementation changes to Gate, Companion, Claude, DevLog backend,
    credentials, or normal platform configuration are included.
19. The implementation records actual pinned runtime, Node, relevant SDK,
    plugin candidate revision/hash, harness revision, scenario, sanitized
    effective/declared configuration, fixture revision, and invocation.
    Unsupported effective values are reported `UNKNOWN`.
20. ADR-084's independent native adapters, evidence-based compatibility,
    failure-isolation, and no-fabricated-event principles are preserved.

## Explicit non-goals

- Gate policy correction or acceptance of Story 0249.
- Companion feature work or a change to `opencode-mod/devlog-companion/`.
- Desktop automation, GUI rendering tests, RPC authorization, or Claude runtime
  adapter.
- Claude Companion refactoring, Shared Companion Core extraction, or a
  generic cross-product test framework.
- Trading OS integrations, backend/MCP/REST changes, global plugin deployment,
  or external provider/DevLog credentials.
- Runtime experiments in this Story without their own explicit authorization.

## Workflow and approval gates

1. Story definition and Repository Analysis were explicitly approved by the
   owner on 2026-11-26.
2. The Implementation Plan is a separate artifact and requires its own
   explicit approval.
3. Implementation requires explicit approval of that plan.
4. Runtime experiments and any selected OpenCode executable/profile require
   separate, explicit runtime authorization.
5. Deterministic validation, runtime results, independent review, human Story
   acceptance, and Git delivery are separate outcomes.

## Initial questions for Repository Analysis

- Which repository location best fits existing conventions for a Node-only
  cross-integration validation package?
- Which Node version and module/test style should be the supported harness
  baseline, given the current OpenCode Companion package and Story 0249 Gate?
- Which supported OpenCode CLI binary and network isolation mechanism are
  available for V1, and how can their exact version be checked without
  ambiguous PATH resolution?
- Which supported runtime observations expose post-MCP effective registries,
  model-facing tool schemas, and compaction events without relying on
  undocumented internal APIs?
- How can OpenCode-owned child processes be tracked and terminated without
  touching a pre-existing Desktop service?
- Which minimal result schema captures the shared outcome semantics without
  creating a speculative multi-platform abstraction?
- What evidence retention destination and lifetime are appropriate for
  sanitized run results?
- Which Story 0249 Gate candidate path/revision will the later D/E scenario
  select, given its current separate worktree and untracked state?
