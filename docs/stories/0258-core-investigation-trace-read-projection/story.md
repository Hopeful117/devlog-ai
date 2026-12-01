# Story 0258 - Core Investigation Trace Read Projection

## Status

**ACCEPTED — 2026-11-28.**

The human explicitly approved this Story, its Repository Analysis and its
Implementation Plan, and authorized implementation provider-free on
2026-11-28. Approval includes the contract constraints below and the
implementation mission. The human accepted the implementation and its local
provider-free validation on 2026-11-28 after reviewing the completed
acceptance-criteria evidence.

Acceptance is limited to this Story's implementation and local validation. It
does not accept or complete the Epic, authorize live validation, or establish
qualitative superiority of DevLog AI. The deployment/runtime MCP-to-Core
connectivity reservation remains accepted.

Local identity is `0258`; availability in the DevLog/global registry was not
verified because this mission forbids external network/provider calls.
Verify global availability before DevLog registration or remote integration.
The dependent migration V97's compatibility with migrations on other branches
must be checked before integration onto a newer branch; do not renumber it here.

## Epic

[Fiabiliser les réponses DevLog pour les agents](../../epics/agent-response-reliability/epic.md)

## Context

Gate 4 reported that treatment C executed `SEARCH_EVIDENCE` and received eight
results, while its persisted `trace/events.json` is `[]`. The historical file
is preserved as empty; this Story concerns prospective observability only.

Core already persists capability action metadata and results on the owning
`AiTask.investigationState`. The authenticated task-snapshot projection currently
does not expose that state. The AI Engine also owns protocol transitions such as
PLAN and FINAL; those must not be misattributed to Core.

## Goal

Expose the minimum bounded, factual, read-only event data needed for an
authorized evaluation adapter to reconstruct an investigation performed for
one task, without making the harness an authority over execution or business
state.

## Scope

- Reuse the existing authenticated Story Context task-read boundary and its
  `MCP_STORY_AGENT_READ_RESULT` grant/project checks.
- Add a task-scoped trace projection over persisted Core investigation actions,
  outcomes, evidence identities/ranges/provenance, budget accounting, and
  callback stop reason.
- Preserve event authority explicitly:
  - Core is authoritative for authorization, capability execution/results,
    scope, references, and Core budgets.
  - AI Engine is authoritative for its observable protocol transitions and
    transition/stop reasons.
  - The harness only correlates and persists those observations.
- If the existing callback cannot preserve the required PLAN/ACTION/FINAL
  transitions, add a bounded protocol-event field to the existing callback
  contract; Core must validate its task/execution/action correlation and must
  not treat it as evidence that a capability succeeded. The current callback
  does not persist these transitions, so the field is required for new
  investigations under this contract.
- Carry the projection through the existing MCP-authenticated transport and
  evaluation adapter into immutable raw trace artifacts.
- Add provider-free integration and security regression scenarios.

## Out of Scope

- General-purpose observability infrastructure or public unauthenticated
  endpoints.
- Model chain-of-thought, hidden reasoning, prompts, credentials, bearer or
  delegation tokens, or credential-binding secrets.
- Changes to authorization policy, capability execution, grounding rules,
  evidence retrieval semantics, budgets, prompts, or treatment scope.
- Reconstructing Gate 4 C events from its narrative report.
- Live provider calls, benchmark execution, oracle changes, or semantic scoring.

## Acceptance Criteria

1. Only a principal authorized for the task's project and existing result-read
   permission can retrieve its trace; a task outside the principal's project or
   grant is indistinguishable from not found.
2. The projection is read-only, task-scoped, bounded, correlated, and includes
   only an explicit allow-list of fields. It omits full evidence content where
   references, ranges, digests, and provenance suffice.
3. Core-originated events are derived from persisted Core task/action state;
   runtime-originated transitions are labeled as such and are not represented
   as Core decisions.
4. The projection preserves event order, action identity, capability, relevant
   bounded arguments, authorization/execution outcome, references/ranges,
   revision/provenance, Core budget usage, errors, and terminal stop reason
   when those values exist.
5. Missing or malformed correlation, duplicated events, or an executed Core
   action absent from the returned trace produces an explicitly incomplete
   trace; events are never synthesized to make a trace complete.
6. A legitimate run with no investigation actions is explicitly distinguishable
   from an action-bearing run whose trace is missing or incomplete.
7. An authenticated provider-free integration scenario reconstructs the
   actual ordered SEARCH_EVIDENCE, READ_EVIDENCE_RANGE, complementary
   Story 0257 evidence, persisted result, FINAL transition, and stop reason.
8. Negative tests cover denied access, cross-project/task access, refused and
   failed actions, missing events, duplicates, incorrect correlation, and
   legitimate no-investigation.
9. The trace contains no oracle content and the scenario records zero external
   provider and network calls.
10. The Q1 manifest, accepted oracle, scope, budgets, prompt, treatment
    identities, and historical artifacts remain unchanged.
11. Existing callbacks without a trace remain backward-compatible; for a new
    investigation using this contract, absent/malformed trace data is explicitly
    `INCOMPLETE` and cannot establish comparative eligibility.

## Approved Contract Constraints

- Core read route: `GET
  /api/v1/story-context-agent/tasks/{aiTaskId}/investigation-trace`.
- Required read grant: `MCP_STORY_AGENT_READ_RESULT`, using the existing
  authenticated principal, project authorization, task-type and TTL checks.
- Trace response version: `core-investigation-trace/v1`.
- Python callback envelope version:
  `story-context-investigation-trace/v1`, carried as `investigationProtocol`.
- Python-originated events are observations, never proof of Core authorization
  or execution. Core actions and outcomes are projected from persisted
  `AiTask.investigationState`.
- The harness owns `runId -> aiTaskId/executionId/correlationId` correlation;
  Core receives no harness authority.
- Capture `SEARCH_EVIDENCE` arguments only within a strict bound and through
  secret-aware redaction. If safe capture cannot be guaranteed, omit the query
  text and expose only a dedicated digest/length plus an explicit
  `argumentCapture` status. Never represent a redacted/truncated query as the
  full original argument.
- No prompt, model-private reasoning, provider credential/binding identity,
  token, `requestDigest`, raw task JSON, full evidence content or unbounded
  exception text may be exposed.
- No MCP Runtime, supervision, retry, transport-lifecycle, or permission
  broadening changes are authorized. A domain MCP tool/adaptor may be added
  only if its implementation is present in an authorized checkout; otherwise
  report that integration boundary as blocked and continue independent work.
- Existing task-owned investigation persistence is reused. No new general
  event-store infrastructure or database migration is authorized absent a
  demonstrated necessity and a separate human decision.

## Required Validation

- Focused backend tests for the task-scoped trace projection and its
  authorization boundary.
- Focused MCP Server tests if the authenticated transport signature changes.
- AI Engine callback/schema and evaluation-adapter tests if the callback
  projection changes.
- Provider-free integrated scenario covering the ordered actions and
  persisted-result boundary.
- `./mvnw -o test` for Java changes and targeted project-local pytest suites for
  Python changes.
- `git diff --check`; inspect raw artifacts for secret/oracle leakage.

## Human Gates

Story, Repository Analysis and Implementation Plan were explicitly approved,
and implementation was authorized provider-free on 2026-11-28. Human
acceptance of the implementation and validation was recorded on 2026-11-28.
No ADR is authorized or currently required by this bounded projection.

## Dependencies

- Story 0184 — Bounded Story Context Investigation.
- Story 0226 — Durable AI Task Lifecycle and Timeout Recovery.
- Story 0227 — DevLog Context Availability and Bounded Resume.
- Story 0237 — A/B/C Harness Validity.
- Stories 0244 and 0245 — Investigation retrieval/finalization behavior.
- Story 0257 — Revision-Pinned Evidence Range Resolution (accepted; behavior
  remains unchanged).
