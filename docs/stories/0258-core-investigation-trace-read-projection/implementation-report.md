# Story 0258 — Implementation Report

## Status

**ACCEPTED — 2026-11-28.**

Implementation was authorized provider-free on 2026-11-28. This report records
the technical evidence accepted by the human project owner on 2026-11-28. It
does not authorize Gate 5.

## Human Acceptance

The human explicitly accepted Story 0258, its 11/11 criteria, the local
provider-free validation results below, and the documented absence of deployed
MCP/Core validation. The acceptance does not accept or complete the Epic, does
not authorize live validation, and does not establish qualitative superiority
of DevLog AI.

Accepted reservations:

- Global DevLog availability of local Story ID `0258` was not checked offline;
  verify before registration or remote integration.
- Migration V97 compatibility against migrations on other branches remains to
  be checked before integrating onto a newer branch; do not renumber it here.
- No deployed/live MCP-to-Core trace read was performed.
- No live result or historical Gate 4 trace was reconstructed or reclassified.

## Result

Core now exposes a task-scoped authenticated read-only investigation trace
projection through the existing result-read authorization boundary. The
projection combines Core-persisted actions and bounded evidence provenance
with explicitly labeled AI Engine protocol observations. Callback trace
validation rejects malformed correlation from the projection while preserving
the terminal business callback and marking the trace incomplete.

The authenticated MCP adapter carries the projection to evaluation artifacts.
The business MCP tool
`story_context_agent_get_investigation_trace_authenticated` is registered and
forwards the task ID plus authenticated bearer/delegation context to Core;
focused tests cover successful forwarding and rejection without a principal.
The provider-free A/B/C simulation uses actual Core-produced trace data for A
and C instead of fixture-invented traces. Raw evidence content, request digests,
prompts, provider reasoning, and credential identities are excluded.

## Acceptance-Criteria Evidence

| Criterion | Evidence |
|---|---|
| AC-1 — existing task/project/result-read authorization | `AuthorizedStoryContextSnapshotReaderTest` authorization, cross-project, delegation, and expiry tests; `StoryContextAgentProtocolControllerTest` |
| AC-2 — bounded explicit projection without evidence content | `traceProjectionUsesAllowListAndNeverReturnsEvidenceContent`; projection bounds actions/events/evidence and uses an allow-list |
| AC-3 — event authority is explicit | Projection labels persisted action data `CORE` and protocol transitions `AI_ENGINE_OBSERVATION` |
| AC-4 — ordered events, action identity, bounded arguments, provenance, accounting and stop reason | Core projection plus callback protocol validation; end-to-end `StoryContextCoreIntegrationTest` |
| AC-5 — incomplete correlation is not synthesized | `malformedProtocolEventCorrelationIsRejectedBeforeResultPersistence`; missing, duplicated and mismatched events return `INCOMPLETE` in `AuthorizedStoryContextSnapshotReaderTest` |
| AC-6 — no-investigation is distinct | `traceProjectionMarksMissingDuplicateAndMismatchedEventsIncompleteAndDistinguishesNoInvestigation` |
| AC-7 — provider-free ordered action integration | `StoryContextCoreIntegrationTest` with `q1.core.fullPython=true`; 3 tests passed, including Python/Core actions, callback and persistence |
| AC-8 — authorization and malformed/incomplete trace regressions | Reader authorization tests, callback facade tests, action-service tests, and trace-correlation tests listed above |
| AC-9 — no external provider/network calls or oracle content | A/B/C integration-simulation tests assert zero external provider/network calls; fixture and raw-artifact checks pass |
| AC-10 — benchmark and historical artifacts preserved | Frozen campaign manifest, B config, benchmark/oracle files, and Gate 4 report have no diff from HEAD |
| AC-11 — old callbacks remain compatible; missing trace is not comparative evidence | `AiTaskResultRequest` preserves an optional trace field; absent trace remains backward-compatible and projects as incomplete for initialized investigations |

## Validation

| Command | Result |
|---|---|
| `./mvnw -o -Dtest=StoryContextCoreIntegrationTest -Dq1.core.fullPython=true -Dmaven.compiler.useIncrementalCompilation=false test` | BUILD SUCCESS; 3 tests, 0 failures/errors/skips |
| `./mvnw -o -Dtest=AuthorizedStoryContextSnapshotReaderTest -Dmaven.compiler.useIncrementalCompilation=false test` | BUILD SUCCESS; 7 tests, 0 failures/errors/skips |
| `./mvnw -o test` (backend) | BUILD SUCCESS; 1,993 tests, 0 failures/errors/skips |
| `./mvnw -o -Dtest=StoryContextAgentProtocolToolTest test` (MCP Server) | BUILD SUCCESS; 5 tests, 0 failures/errors/skips, including authenticated trace forwarding and absent-principal denial |
| `./mvnw -o test` (MCP Server) | BUILD SUCCESS; 173 tests, 0 failures/errors/skips |
| Provider-free Q1 comparative/binding/runner suites | 144 passed |
| `ai-engine/.venv/bin/python -m pytest ai-engine/tests` | 994 passed (after Story 0259 clarification regressions) |
| `git diff --check` | PASS |

The full backend run emitted Testcontainers/Hikari teardown connection warnings
after local test databases had closed; Maven reported BUILD SUCCESS and zero
test failures or errors.

## Boundaries and Remaining Gates

- During implementation and validation, no provider call, live run, Gate 5,
  push, or merge was performed. The authorized local acceptance commits follow
  this report.
- Gate 4 historical files remain unchanged, including the historical empty C
  trace.
- No deployed/live MCP-to-Core trace read was performed; transport implementation
  and local tests are validated, while deployment/runtime connectivity remains
  outside this provider-free acceptance evidence.
- DevLog context retrieval completed as task
  `739af6d6-1897-45d6-ac9e-0278855943e2`, but was stale/partially fresh and
  truncated; it did not establish Story-specific decisions. Local approved
  Stories and plans remain the implementation references.
