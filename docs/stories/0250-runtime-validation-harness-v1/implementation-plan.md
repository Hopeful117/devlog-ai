# Story 0250 — Implementation Plan

## Workflow status and authorization boundary

**Approved and implementation authorized by the owner on 2026-11-27 after
approval of the Story and Repository Analysis. Runtime execution remains
separately gated.**

Plan approval authorizes only the repository implementation described here.
It does not authorize OpenCode launches, plugin installation, runtime
experiments, normal-profile changes, or Story 0249 execution. Those remain
separate human authorization gates. This document records no runtime results.

## Goal and implementation boundary

Build a small Node-based runtime test package under the proposed
`runtime-tests/` tree. V1 has one executable native adapter: OpenCode CLI. The
package must run deterministic local fixtures in an isolated disposable
profile, persist sanitized evidence incrementally, return a structured outcome
even after partial failure, and clean up only owned processes and profile
artifacts.

Preserve ADR-084:

- Shared behavior is limited to a result schema and outcome semantics that are
  actually platform-independent.
- All CLI/plugin configuration, runtime event interpretation, fixtures,
  evidence collection, process lifecycle, and isolation remain native to the
  OpenCode adapter.
- Claude remains an explicit future consumer; no Claude code, adapter, test,
  configuration, or placeholder directory is added.
- No generic cross-product orchestrator, Companion Core, backend change, Gate
  policy change, or new runtime dependency is introduced.
- Compatibility is reported for the exact selected runtime tuple only.

## Proposed repository structure

```text
runtime-tests/
├── README.md
├── shared/
│   └── result-contract/
│       ├── result.schema.json
│       └── README.md
└── opencode/
    ├── fixtures/
    │   ├── model-stub.mjs
    │   └── mcp-fixture.mjs
    ├── profiles/
    │   └── base-config.template.json
    ├── scenarios/
    │   ├── runtime-smoke.json
    │   ├── mcp-tool-exposure.json
    │   ├── native-mcp-dispatch.json
    │   ├── gate-negative-delegation.json
    │   └── gate-positive-delegation.json
    ├── runner/
    │   ├── cli.mjs
    │   ├── config.mjs
    │   ├── evidence.mjs
    │   ├── lifecycle.mjs
    │   └── isolation-linux.mjs
    └── tests/
        ├── config.test.mjs
        ├── evidence.test.mjs
        ├── lifecycle.test.mjs
        ├── result.test.mjs
        └── runner-failures.test.mjs
```

This is a plan, not a requirement to create every listed file mechanically.
Combine small modules when that is clearer. The Linux isolation module is
platform-specific runtime infrastructure, not a second platform integration.
V1 runtime proof will use Linux x86_64 and `bwrap --unshare-net`, matching the
available isolated runtime evidence. No macOS/Windows isolation or support
claim is in V1. If `bwrap` or its required namespace behavior is unavailable,
the runner must stop before launching OpenCode.

## Component responsibilities

### Shared result contract

- Define schema version `runtime-validation-result/v1`.
- Keep one result envelope with independent scenario, runner, runtime,
  evidence-completeness, cleanup, and configuration-integrity fields.
- Validate required keys and enum values with a small dependency-free
  validator or tests against the JSON Schema; do not duplicate OpenCode
  configuration or lifecycle behavior here.
- OpenCode-specific phase evidence is carried as adapter-specific records, not
  promoted into a fictitious shared lifecycle.

### OpenCode scenario and configuration

- Accept the runtime executable as an explicit absolute path and expected
  version as input. Invoke that path for `--version`; reject mismatch before
  profile setup/runtime invocation.
- Generate a fresh run ID and distinct `profile/` and `evidence/` roots below
  an explicitly selected external artifact root. Reject roots inside the
  tracked checkout and refuse to reuse a non-empty run root.
- Build configuration from an allowlisted template and scenario values.
  Explicitly record model/provider identity, context/output limits, tool
  capability, feature flags, MCP fixture identity, agent permission switches,
  plugin candidate path and source hash.
- Clear the child environment and pass only required values such as synthetic
  API key, temporary HOME/XDG paths, locale, PATH needed by the selected
  executable, and fixture-specific paths. Never dump the environment.
- Resolve relative scenario paths under the run/project root; reject traversal
  and symlink escapes from owned paths.
- Canonicalize the generated JSON and persist its sanitized copy and hash
  before runtime startup. Record declared values separately from any values
  observed through supported host surfaces.

### Local fixtures

- Model fixture: local OpenAI-compatible HTTP endpoint on loopback with
  deterministic seeded modes: static no-tool response, selected MCP tool call,
  native subagent call, and malformed/error response for tests. Scenario B
  uses a mode that cannot emit a tool call. Persist only an allowlisted
  projection of each incoming request: model identity, declared request
  limits, message roles/counts, tool names, and bounded structural schema
  summaries/hashes. Do not persist prompt/message content or provider output.
- MCP fixture: local stdio JSON-RPC server with deterministic `initialize`,
  `tools/list`, and scenario-specific `tools/call` behavior. Log method name,
  fixture case, bounded status, and timestamp only. Scenario B's fixture must
  reject and count any `tools/call`; Scenario C may return only a fixed
  synthetic result.
- Both fixtures must expose startup readiness, write evidence incrementally,
  support bounded shutdown, and report startup/shutdown failures to the runner.

### Evidence writer

- Create a run manifest and `events.jsonl` before fixture/runtime startup.
- Append and flush each sanitized phase record as it is observed; one failed
  final summary must not erase earlier records.
- Use an allowlisted event schema with bounded fields and bounded record size.
  Raw prompts, tool payloads, raw model responses, credentials, and full host
  logs are prohibited.
- Record each expected phase as `OBSERVED`, `NOT_OBSERVED`, `NOT_SUPPORTED`,
  or `UNKNOWN`, with reason/provenance. This distinguishes no event from no
  observer.
- Write the final result to a temporary file, flush it, and rename atomically.
  A top-level exception handler records `runnerOutcome=FAILED`, retains the
  already-written event file, and attempts a final partial result. If final
  result persistence itself fails, the existing event log and an explicit
  process exit remain; the runner must not erase or overwrite evidence.

### Runtime and process lifecycle

- Spawn only the explicit OpenCode binary inside the isolation boundary; keep
  fixture processes and OpenCode in a harness-owned process group or an
  equivalent verified ownership tree.
- Before spawning, persist run ID, command (without secret values), PID after
  creation, process start identity where the OS exposes it, executable path,
  and ownership marker. Never select a process by executable name alone.
- Enforce a monotonic wall-clock deadline. On timeout/interruption, signal only
  verified owned process identities, wait for termination, and report any
  remaining process as cleanup failure. Never target a pre-existing Desktop
  service.
- Separate fixture startup, OpenCode startup, plugin load/setup evidence,
  MCP connection/discovery, effective registry, model request, compaction,
  MCP dispatch, subagent dispatch, Gate decision, session inventory,
  termination, and cleanup phases.
- Do not rely on successful CLI exit as proof of scenario success. Require the
  scenario's expected evidence and classify missing terminal evidence as
  `INCONCLUSIVE`.

### Sanitized evidence and retention

- Store the disposable profile under the run root and sanitized evidence in a
  sibling directory so profile cleanup cannot remove evidence.
- Keep raw OpenCode DB/logs only in the disposable profile and remove them with
  the profile. Never copy them into sanitized evidence by default.
- Provide an explicit listing and purge command restricted to exact
  marker-owned run IDs and the configured evidence root; never recursively
  delete a caller-supplied arbitrary path.
- Document that sanitized evidence is retained until explicit purge, with a
  suggested local retention limit, and that no automatic upload or repo copy is
  performed. The owner may choose the precise duration during implementation
  if existing repository policy supplies one.

## Result classification

The final machine-readable result must include:

```json
{
  "schemaVersion": "runtime-validation-result/v1",
  "runId": "opaque-local-run-id",
  "scenario": { "id": "opencode.mcp-tool-exposure", "outcome": "INCONCLUSIVE" },
  "runner": { "outcome": "FAILED", "reasonCode": "SUMMARY_BUILD_ERROR" },
  "runtime": { "outcome": "TERMINATED", "exitCode": 0, "signal": null },
  "evidence": {
    "completeness": "PARTIAL",
    "phases": {
      "mcp_tool_discovery": "OBSERVED",
      "model_request_assembly": "NOT_OBSERVED",
      "model_facing_tool_schemas": "UNKNOWN",
      "compaction": "UNKNOWN"
    }
  },
  "cleanup": { "outcome": "COMPLETE" },
  "configurationIntegrity": { "outcome": "VERIFIED_UNCHANGED" }
}
```

The schema must not prescribe that an infrastructure error is a scenario
`FAIL`. `scenarioOutcome` is determined from evidence about the behavior under
test; runner, runtime, evidence completeness, cleanup, and integrity remain
independent fields. Classification rules:

- `PASS`: sufficient evidence establishes that the scenario-specific expected
  behavior occurred. A later runner exception or a separate cleanup problem
  remains visible in its own field and does not retroactively turn the tested
  plugin/Gate behavior into `FAIL`.
- `FAIL`: sufficient evidence establishes that the scenario's configured
  expectation was not met or a prohibited behavior occurred; infrastructure
  failure by itself is never this evidence.
- `INCONCLUSIVE`: evidence is insufficient to decide behavior, including a
  runner failure that occurs before required evidence is persisted.
- `NOT_EVALUATED`: the scenario was not started because it was intentionally
  skipped or its prerequisites were not authorized/available.

`runnerOutcome` separately identifies complete, failed, timed out,
interrupted, or prerequisite-failed execution; `runtimeOutcome` identifies
startup failure, started/running, normal termination, unexpected exit, or
unknown. `evidenceCompleteness`, `cleanupOutcome`, and
`configurationIntegrity` never inherit scenario status automatically. There
is no aggregate PASS that hides a failed runner, incomplete evidence, cleanup
failure, or configuration-integrity failure.

For Scenario B, report `DIRECT_MCP`, `CODEMODE_ONLY`, `NO_EXPOSURE`, or
`UNKNOWN` as an observation. Expected exposure is a version/flag-specific
input backed by pinned evidence. No-exposure is `FAIL` only when the expected
behavior is established and the model request is captured; otherwise classify
the scenario `INCONCLUSIVE`. This prevents the prior failed summary from
becoming a false Gate or feature-flag verdict.

## Scenario execution plan

All runtime scenarios require a separate, explicit authorization identifying
the executable/version, scenarios, plugin candidate (if any), and run bound.
The implementation authorization alone is insufficient.

### A — Runtime smoke

1. Create and validate the isolated profile/project and local fixture roots.
2. Verify the explicitly selected CLI version and isolation primitive.
3. Start the deterministic model and (where the smoke contract includes MCP)
   local MCP fixture; persist readiness and fixture revision.
4. Start OpenCode with the synthetic model and bounded static response.
5. Require a captured local model request and static response, runtime terminal
   status, and incremental evidence.
6. Clean up only owned processes and profile; preserve sanitized evidence.
7. `PASS` only when all required phases and cleanup are evidenced.

### B — MCP tool exposure

Run two fresh profiles, one with
`experimental.full_codemode:false`, one with
`experimental.full_codemode:true`. The generated effective configs must differ
only in that flag, except for run IDs and paths. Hold runtime, model,
capabilities, context/output limits, MCP fixture/tool, plugin selection,
permissions, prompt, and other flags constant.

1. Verify MCP `initialize` and `tools/list` and record the connection.
2. Trigger/read the effective session registry after the MCP connection using
   a source-verified observation surface for the pinned runtime.
3. Send one model request; persist model-facing tool names and bounded schema
   summaries before returning a deterministic static text response.
4. Assert that the fixture receives zero `tools/call` and that the model stub
   emitted no tool call.
5. Classify the request as direct MCP, Code Mode-only, no exposure, or unknown.
6. Record effective context/limits and compaction events when observable;
   otherwise persist the explicit unknown reason.
7. Assess each feature-flag result against the separately recorded,
   version-specific expected behavior. No flag-level causal claim is made from
   an unpaired or incomplete run.

### C — Native MCP dispatch

1. Start fresh local model/MCP fixtures with the one explicitly seeded tool
   call enabled.
2. Verify the model-facing tool and tool-call delta, MCP fixture invocation,
   host execution result, and sanitized terminal evidence.
3. Keep the Gate absent or explicitly unselected so this tests host MCP
   dispatch only, not Gate authorization.
4. Require one exact synthetic fixture result and no unrelated/second tool
   call; classify missing dispatch/terminal evidence as inconclusive.

### D — Gate negative delegation

1. Require a separately selected and hashed Gate candidate from the resolved
   Story 0249 source/revision; do not look up or use the global Gate.
2. Configure the deterministic model to issue the pinned native
   `subagent(agent:"explore", ...)` request without a handoff.
3. Capture actual native attempt, `execute.before` Gate denial, host terminal
   result, and parent/child session inventory.
4. `PASS` requires the explicit expected denial and zero child sessions;
   tool result alone is insufficient. Never disable or bypass the Gate.

### E — Gate positive delegation

1. Use a fresh profile and the same explicitly selected, unchanged Gate
   candidate as a separately reported D run.
2. Configure the synthetic MCP fixture to return a contract-valid
   terminal-success preflight; provide the matching same-session/project
   handoff from that observed response.
3. Issue the same native delegation shape and capture allow decision,
   dispatch/terminal result, and exactly the expected child session.
4. `PASS` requires the Gate to correlate the observed fixture result and
   handoff and the host to create the expected child. No hand-injected Gate
   state, mocked hook event, or real DevLog data is allowed.

D/E results are future Story 0249 evidence candidates only. The 0249 owner must
authorize them separately and incorporate their results into 0249; 0250
acceptance does not satisfy 0249's positive-runtime criterion.

## Deterministic test plan

Use ESM and the repository's built-in `node:test` style. Test helpers may accept
injected process, clock, filesystem, event and result-writer boundaries; avoid
adding a mocking framework solely for these tests.

1. **Configuration generation:** stable sanitized output; explicit runtime,
   model, limits, capabilities, flags, MCP identity, permissions, and plugin
   candidate; two B configurations differ only in `full_codemode`; reject
   missing/relative executable, path traversal, symlink escape, and non-empty
   run root.
2. **Version verification:** exact expected version passes; mismatch,
   unparseable output, missing executable, or version command timeout prevents
   runtime start and yields `NOT_EVALUATED` scenario with prerequisite/runner
   reason.
3. **Result contract:** all enums, required phases, missing-evidence reasons,
   scenario/runner separation, and classification table.
4. **Evidence persistence and sanitization:** each event available before run
   completion; disallowed fields removed/rejected; bounds enforced; raw prompt,
   secret-like key/value, tool arguments, and model output absent; a final
   result summary cannot replace earlier JSONL records.
5. **Story 0249 failure reproduction:** arrange for the CLI to terminate after
   model request evidence is appended, then throw from summary composition
   (the same late `ReferenceError` category). Assert runner failure is recorded,
   prior model/MCP observations are readable, scenario is not automatically
   `FAIL`, and no record is lost or rewritten.
6. **Fixture startup failure:** model or MCP fixture fails readiness; runtime
   is not launched when the required fixture is unavailable; cleanup and
   failure outcome are recorded.
7. **Timeout/unexpected termination:** monotonic deadline fires; CLI exits
   early/non-zero or receives a signal; runtime outcome is distinct and only
   owned children are targeted.
8. **Process ownership:** create owned fake CLI/fixture children plus a
   simulated unrelated process; cleanup terminates only recorded identities;
   PID reuse/identity mismatch fails closed.
9. **Cleanup paths:** success, runner throw, fixture start failure, CLI
   unexpected exit, timeout and interruption; profile cleanup succeeds or
   yields explicit `FAILED` without deleting retained evidence.
10. **Partial recovery:** reconstruct a run result from manifest plus JSONL
    after simulated process death at each phase; all unobserved phases remain
    explicit.
11. **Exposure classification:** direct MCP, Code Mode-only, no exposure,
    schema missing, request missing, MCP discovery missing, and insufficient
    evidence; Scenario B test asserts zero fixture calls and zero model
    tool-call deltas.
12. **Configuration integrity:** pre/post sentinel hashes match; mismatch is
    visible and never silently repaired by the runner.

Run focused tests first, then the entire harness test suite, static checks and
package inspection. `node --check` is supplementary only. No backend/Maven,
frontend, Companion package, or Gate test suite is modified or required unless
an implementation dependency emerges and is separately reviewed.

## Runtime validation protocol deliverable

Create `runtime-validation-protocol.md` as a bounded, non-authorizing procedure
before any runtime run. It must include:

- Required runtime authorization, exact CLI path/version/hash, OS/architecture,
  Node version, relevant SDK status, Gate candidate revision/hash, and harness
  revision.
- Fresh unique profile/evidence paths, isolation preflight, fixture readiness,
  synthetic configuration and before-hashes.
- Separate commands/inputs for A, B false, B true, and C; D/E steps must be
  marked separately gated by Story 0249 runtime authorization.
- Expected evidence phase-by-phase, result classification conditions and
  explicit unknowns.
- Time bounds, fixture and CLI startup failure handling, owned-process
  termination, profile deletion, retained sanitized evidence, and after-hash
  checks.
- Do-not-run boundary: no real provider/DevLog credentials, no external network,
  no Desktop, no normal/global profile, no Claude, no backend, no Gate policy
  change, no commit/push/merge.
- Separate records for harness self-test, runtime scenario outcomes, and human
  Story acceptance.

The protocol is an implementation deliverable and its presence never
authorizes execution.

## Implementation sequence and stop conditions

1. Inspect repository and exact approved artifact revisions again before
   implementation; confirm Story 0249 Gate source/candidate is available only
   by explicit path.
2. Add the small result schema and deterministic contract tests.
3. Implement deterministic OpenCode config generation and allowlisted
   sanitization.
4. Reuse and adapt the retained model/MCP fixture logic with startup contracts
   and failure tests; do not copy the one-off runner wholesale.
5. Implement incremental evidence writer, then test the Story 0249 post-CLI
   summary exception before connecting it to OpenCode.
6. Implement explicit executable/version selection, Linux isolation,
   process ownership, deadline, profile lifecycle and cleanup; cover all
   failure paths with fake child processes.
7. Implement phase observation only against pinned, supported OpenCode surfaces.
   If effective registry, model schema, hook registration or compaction cannot
   be observed without undocumented APIs, report `UNKNOWN` and stop claiming
   that phase is validated.
8. Add scenario A–E definitions and classification. D/E may be supported
   without being run or accepted in this Story.
9. Create README and runtime protocol, including exact safe commands and
   evidence retention behavior.
10. Run focused and full deterministic harness tests, static checks, and
    package/content review.
11. After implementation and human approval of the plan, request separate
    runtime authorization. Execute only the authorized A/B cases for 0250;
    C and D/E require their own explicit named authorization.
12. Inspect the full diff and report per-criterion evidence, unexecuted rows,
    risks, cleanup and integrity results. Stop before commit/push/merge.

Stop and request human direction if:

- The selected OpenCode observation API is unsupported or cannot be versioned.
- The host cannot be isolated from external network without changing a normal
  profile or affecting the Desktop service.
- Reliable process ownership/cleanup cannot be proven.
- A required result or effective configuration value cannot be observed and
  the Story implicitly assumes it.
- The Gate candidate is absent, changes during execution, or differs from the
  approved candidate.
- Implementation would require a new dependency, another platform adapter,
  Gate policy change, Companion/backend change, or global configuration write.

## Planned files

- `runtime-tests/README.md`
- `runtime-tests/shared/result-contract/` (schema and focused tests/docs only
  if proven useful)
- `runtime-tests/opencode/fixtures/`
- `runtime-tests/opencode/profiles/`
- `runtime-tests/opencode/scenarios/`
- `runtime-tests/opencode/runner/`
- `runtime-tests/opencode/tests/`
- `docs/stories/0250-runtime-validation-harness-v1/runtime-validation-protocol.md`
- `docs/stories/0250-runtime-validation-harness-v1/implementation-report.md`

No Gate, Companion, Claude, backend, MCP contract, or user profile files are
planned for modification.

## Validation checklist

- [ ] Exact CLI path and requested version are explicit and verified before
      scenario start.
- [ ] Disposable HOME/XDG/profile and synthetic project are deterministic.
- [ ] Local fixtures require no real credential or external network.
- [ ] All config, permissions, model capabilities/limits, flags, and plugin
      candidate are explicit and sanitized.
- [ ] Evidence is appended incrementally and survives runner exceptions.
- [ ] Declared/effective values, missing observations and evidence provenance
      are distinguished.
- [ ] Direct MCP and Code Mode-only tool exposure have separate outcomes.
- [ ] Scenario, runner, runtime, evidence, cleanup, and config integrity results
      are independent.
- [ ] Timeout, fixture failure, unexpected exit, late runner failure, partial
      recovery, cleanup and process ownership have deterministic tests.
- [ ] A smoke and both feature-flag exposure cases have separately authorized
      runtime records; no tool call occurs in Scenario B.
- [ ] External network is isolated or execution fails closed.
- [ ] No unrelated OpenCode/Desktop process is terminated.
- [ ] Story 0249 existing PASS/INCONCLUSIVE records remain unchanged; D/E
      results remain independently attributable.
- [ ] No unsupported compatibility, Claude, GUI, or OS claim is made.
- [ ] No commit, push, merge, deployment, or Story closure occurs.

## Recommendation

**Implementation Plan approved and repository implementation authorized.**
Runtime execution requires its own separate authorization.
