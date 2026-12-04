# Story 0250 — Repository Analysis

## Workflow status

**Repository Analysis approved by the owner on 2026-11-26.**

The owner approved the Story and this analysis on 2026-11-26. This does not
approve the separately prepared Implementation Plan or authorize
implementation, dependency installation, runtime experiments, or profile
changes.

## Repository state and Story identifier

- Analyzed repository/worktree:
  `/home/ludo/workspace/devlog-ai-story-0248`.
- Branch: `story/0248-opencode-native-compatibility-spike`.
- HEAD: `13c27737a97f7b86a00a0011b80bd4c92c671f78`; worktree was clean before
  this Story preparation.
- The tracked catalog in this checkout ends at Story 0248.
- A separate checkout `/tmp/devlog-ai-story-0249` is on
  `story/0249-opencode-v2-preflight-gate-hardening`, HEAD
  `94fdd24c19189c6f9fb633511a04eb667ee5efe5`; it contains the Story 0249
  artifacts and Gate package as untracked work. These were inspected
  read-only. This is not the active repository baseline and these files were
  not copied or modified.
- No Story 0250 existed in either inspected checkout. This Story uses 0250 to
  avoid collision with the separately prepared 0249 artifact. Before
  registration/implementation, the owner should confirm the central catalog or
  DevLog registry has not advanced independently.

## DevLog preflight and context boundary

- `devlog_story_agent` called for `projectSlug=devlog-ai`, without `storyId`
  (no verified UUID for this new Story), with idempotency key
  `runtime-validation-harness-v1-analysis-20261126`.
- Task/snapshot: `d431ca08-3b4b-49f8-a113-0088225df487`, terminal
  `COMPLETED`; resolved revision `94fdd24c19189c6f9fb633511a04eb667ee5efe5`.
- Freshness: `PARTIALLY_FRESH`, state `STALE`, revision consistency
  `CONSISTENT`; baseline context predates the resolved revision.
- Bounds: 60 selected of 1,153 candidates, 7,145 of 12,000 tokens, 1,093
  discarded; response marked `truncated:true`. Warnings include repository
  budget, truncated evidence/content enrichment, skipped enrichment, and stale
  project context. Synthesis confidence was `LOW`.
- DevLog context was useful only as an alert that Story 0248 had unclosed
  runtime evidence gaps and Story 0247 was documentary rather than runtime
  certification. It did not supply cited content for ADR-084, Story 0249, or
  the Gate package. No implementation or historical claim in this analysis
  relies on uncited DevLog synthesis.
- Context7 lookup for current OpenCode documentation failed because the monthly
  quota is exhausted. This is a documentation limitation; version-specific
  runtime APIs remain unknown until verified from a pinned, authoritative
  source. No API assumption is promoted from memory.
- Vault consultation was not necessary for this bounded integration-runtime
  harness proposal; no vault content informed the analysis.

## Sources inspected

### Governing architecture and related Stories

- `docs/decisions/ADR-084.md`: accepted architecture is **multi-platform by
  design, native by implementation**. It requires independent platform
  adapters, evidence-based versioned compatibility claims, failure isolation,
  and explicit unknown/incomplete states. Its validation section requires
  deterministic adapter/contract evidence and versioned manual runtime
  protocols until automation is reproducible. It rejects generic cross-product
  frameworks and hypothetical shared abstractions.
- `docs/stories/0247-claude-companion-regression-baseline/story.md`: baseline
  is documentary and explicitly does not certify a Claude runtime. It forbids
  compatibility-by-analogy and treats runtime work as separately authorized.
- `docs/stories/0248-devlog-opencode-native-compatibility-spike/`: contains
  the OpenCode compatibility protocol, analysis, plan, and report. The
  evidence is tuple- and path-specific; it records the OpenCode 2.4.1
  `subagent` negative result and explicitly preserves untested and inconclusive
  cases. It does not supply a reusable runner.
- Story 0249 artifacts in the sibling checkout: current Story, analysis, plan,
  report, protocol, Gate package and tests were inspected. The report preserves
  V2-N negative runtime **PASS**, V2-P positive runtime **INCONCLUSIVE**, and
  the later `full_codemode:true` exposure probe **INCONCLUSIVE**. The latter
  was a harness failure, not a Gate or flag verdict.

### Repository test and package conventions

- `opencode-mod/devlog-companion/package.json` uses ESM, Node's built-in
  `node:test`, a lockfile for its SDK/build toolchain, and explicit scripts for
  test/typecheck/build/package. Its README distinguishes unit/build success
  from runtime qualification.
- `opencode-mod/devlog-companion/tests/model.test.js` demonstrates existing
  deterministic Node tests for sanitization, event/state semantics, cleanup,
  malformed values, unknown outcomes, and scoped state. It is a useful style
  reference, not a harness library.
- The Story 0249 Gate package uses ESM and built-in `node:test`, has no
  runtime npm dependency, and separates pure policy from its OpenCode hook
  adapter. The package/test source lives only in the other untracked worktree
  at this baseline; do not assume it is already part of current HEAD.
- The repository has no root JavaScript workspace/package convention. The
  current companion package is the closest Node-specific convention. Existing
  Java, Python, and frontend test commands remain module-local.
- No `runtime-tests/` directory exists in the analyzed checkout. The proposed
  layout is therefore a new location requiring plan approval, not an existing
  convention.

## Recovery inventory: retained Story 0249 exposure artifacts

The retained external directory
`/tmp/devlog-ai-story-0249-runtime-artifacts/full-codemode-exposure/` was
read-only inspected and left intact.

| Artifact | Existing responsibility | Reuse assessment |
|---|---|---|
| `mcp-fixture.mjs` | Local stdio MCP fixture implementing `initialize` and `tools/list`, exposing one synthetic `devlog_story_agent`, logging method categories | Reuse its protocol behavior and synthetic tool shape after tests, bounded writes, startup/termination handling, and fixture revisioning. It intentionally has no `tools/call` handler, so Scenario C needs an extension or a separate fixture case. |
| `run-probe.mjs` | Loopback OpenAI-compatible model stub, OpenCode launch, explicit synthetic provider/model settings, local paths, feature flag, and an execution timeout | Reuse the deterministic static SSE response and request-metadata projection. It is not yet a reusable runner: paths/CLI/flag are hard-coded; there is no tested process ownership protocol, durable phase/result contract, or robust `finally` cleanup. |
| `run-probe-executed.mjs` | File named as the executed runner | Its current SHA-256 equals corrected `run-probe.mjs`; it is not evidence that the corrected code was executed. Do not use its filename as validation provenance. |
| `config.template.json` | Sanitized OpenCode configuration with provider, model/context/output/tool capability, MCP fixture and `full_codemode:true` | Reuse as a source example, not as the final generator: it hard-codes the flag and paths and omits a verified explicit plugin-candidate contract. |
| `runtime-observer.template.js` | Read-only plugin/model/tool/agent registry and selected host-event observer | Reuse its allowlisted summary idea only after the event/API contract is checked for the pinned version. In the failed run, snapshots were triggered by provider/model/agent updates before MCP connection; they did not establish the post-connect registry. Compaction observation did not survive. |
| `evidence/summary.json` | Sanitized run/result summary | Reuse as historical evidence only. It explicitly records the summary `ReferenceError`, missing request inventory/exit status, one parent/no children, and `INCONCLUSIVE`. |
| `evidence/observer-snapshots-sanitized.json` | Sanitized registry snapshots | Reuse as an example of allowable sanitized fields and of the pre-MCP timing gap; it is not a valid effective post-MCP registry result. |
| `README.md` | Reconstructed invocation and cleanup procedure, limitations and result | Reuse constraints, but replace hard-coded environment/version paths with explicit validated arguments and tested lifecycle/cleanup commands. |

The directory does not retain the original V2-P runner/config, raw provider
requests, raw OpenCode log/database, a separate MCP-methods log, or the
pre-correction runner bytes. The README, summary, and this table preserve those
known boundaries. The external artifacts must not be deleted or silently
treated as repository-owned or runtime-validated.

### Confirmed failure and correction state

- The authorized `full_codemode:true` run reached OpenCode, loaded the Gate,
  connected to the local MCP fixture, and completed `tools/list`. The MCP
  fixture recorded zero `tools/call`; one parent and zero child sessions were
  found.
- Observer snapshots occurred before MCP connection. The post-connect
  effective registry and model-facing tool inventory were not captured.
- After the CLI closed, summary construction referenced
  `directMcpToolNames`, while the actual local variable was
  `directMcpNames`. The runner threw `ReferenceError` before persisting its
  provider-request records and final summary. This is a confirmed harness
  defect.
- The retained corrected runner now maps the `directMcpNames` variable into
  the summary's `directMcpToolNames` property and appends provider request
  metadata to JSONL immediately as each request arrives. That addresses the
  known late-summary data-loss category in code, but the corrected runner has
  **not passed runtime validation** and must be tested deterministically before
  reuse.
- Additional observed gaps in the retained runner: hard-coded CLI and root
  prefix; no durable PID/process identity manifest; no reliable `finally`
  cleanup path; end-of-run-only OpenCode log inspection; no post-MCP snapshot
  trigger; and no deterministic tests for crash/timeout/partial evidence.
  These must be addressed in the harness, not copied as-is.
- The static stub's response contains no tool-call delta. The surviving
  fixture evidence alone cannot prove which tool schema was sent in the
  missing provider request record. The exposure result remains **INCONCLUSIVE**;
  no causal flag or Gate conclusion follows.

## Architecture analysis

The proposed separation is consistent with ADR-084 if kept deliberately small:

- A platform-neutral result contract is a concrete reusable responsibility
  because scenario, runner, runtime, evidence, cleanup and configuration
  outcomes must not be conflated regardless of host. Keep this to schema and
  classification semantics; do not create a cross-platform runner API.
- Scenario steps and OpenCode events/configuration are native under
  `runtime-tests/opencode/`. No Claude adapter or directory with placeholder
  code is needed for V1.
- The candidate result-contract folder is justified if the final schema has
  no OpenCode-specific fields in its common outcome envelope. OpenCode-only
  evidence belongs in adapter-specific records.
- Node is the lowest-cost current implementation choice: both existing
  OpenCode packages are ESM, use built-in `node:test`, and the Gate has no
  runtime dependency. A separate dependency should require an explicit,
  evidenced gap.
- External network isolation, process-group ownership, CLI version extraction,
  profile generation and fixture supervision are host/OS runtime concerns;
  they must not be hidden inside a platform-neutral scenario model. V1's
  supported OS/isolation mechanism remains an implementation-plan decision.
- Do not rely on undocumented OpenCode internal APIs for effective registries
  or compaction. The approved plan must pin one runtime and prove which
  supported observation surfaces exist. Otherwise report the field unknown;
  the harness must still persist partial evidence.

## Current risks, dependencies, and unknowns

1. **No maintained harness exists.** The retained probe is a one-off
   reconstruction outside Git and lacks deterministic failure tests.
2. **OpenCode runtime observation contract is not fully verified here.**
   Context7 was unavailable; the pinned 2.4.1 documentation/source and
   effective event path need verification before using registry or compaction
   signals.
3. **Operating-system isolation is unresolved.** The retained run used Linux
   `bwrap --unshare-net`; V1 must not silently generalize this to macOS/Windows
   or fall back to a non-isolated launch.
4. **Runtime target/version selection is unresolved.** Story 0249 tested CLI
   2.4.1 on Linux x86_64. The 0248/0249 SDK contract references do not prove
   which SDK the actual runtime loaded.
5. **Gate candidate source state is split.** The Gate package and tests are
   untracked in the 0249 sibling worktree, not in this checkout's tracked
   baseline. Scenario D/E must explicitly select a candidate by path/revision/
   hash; it must not find or mutate the normal installed Gate.
6. **Scenario D/E require separate runtime authorization.** They support the
   eventual 0249 work but are not authorized or executed by this analysis or
   by acceptance of the harness Story.
7. **Evidence retention needs policy.** Sanitized results should be durable
   outside the disposable profile but need a bounded, user-visible retention
   and deletion mechanism. Raw profiles/logs/databases should not become
   permanent artifacts.
8. **DevLog registration metadata is incomplete in local `TOOLS.md`.** It
   identifies `projectSlug=devlog-ai`, but has no project UUID/base URL and
   the prescribed local lifecycle helper is not established in this checkout.
   No registration side effect was attempted with guessed values.
9. **Potential Story-number drift.** 0250 avoids the extant 0249 worktree
   artifact, but the remote/central catalog was not queried and may have
   changed independently from this checkout.

## Validation performed for this analysis

- Read-only inspection of ADR-084, Stories 0247/0248, Story 0249 worktree
  artifacts, current OpenCode Companion package/tests, Gate package/tests and
  retained external runtime artifacts.
- Confirmed the current worktree was clean before Story artifacts were created.
- No runtime experiment, test suite, package install, OpenCode launch, Gate
  modification, Companion/backend/Claude change, or Git integration operation
  was performed.
- Context7 lookup was attempted and unavailable due to quota exhaustion.

## Recommendation

**Repository Analysis is ready for human review.** The requirements are
implementable without changing ADR-084, Gate policy, Companion features, Claude,
or backend behavior. The strongest minimal direction is a Node-based
OpenCode-only adapter with local fixtures, incremental evidence, strict
process/profile ownership, and a narrow platform-neutral result schema.

The implementation plan must resolve the selected V1 OS/isolation tuple,
supported OpenCode executable and version-check procedure, supported
post-MCP/model-facing observation path, process ownership/cleanup model, and
sanitized evidence retention before implementation authorization. No
implementation or runtime validation is authorized by this analysis.

## Vault Outcome

- Vault consulted: no; this preparation is grounded in repository architecture,
  current package/test sources, and the retained sanitized artifacts.
- Outcome: **no vault action**.
- No conclusion depends on transverse vault knowledge.
