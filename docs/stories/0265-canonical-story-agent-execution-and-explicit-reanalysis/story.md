# Story 0265 — Canonical Story Agent Execution and Explicit Reanalysis

## Status

**IMPLEMENTED — TECHNICAL ACCEPTANCE APPROVED; OPERATIONAL FUNCTIONAL ACCEPTANCE PENDING.**

The human project owner approved the Repository Analysis, Implementation Plan,
and P2 controlled-failure amendment on 2026-11-30. The implementation and
targeted technical validation are complete. On 2026-12-01, the human project
owner separately authorized technical finalization, corrective deployment, and
exactly one bounded OAuth-backed functional observation. That observation is
not functional acceptance; human review remains pending. No push, merge, or
Epic closure is authorized.

## Epic

- [Agent Response Reliability Epic](../../epics/agent-response-reliability/epic.md)

## Decision and Context

The technical deployment of Story 0264 is accepted. Functional acceptance is
blocked by two demonstrated defects:

1. The canonical MCP `devlog_story_agent` path does not pass through Query
   Understanding orchestration.
2. `submissionDigest` currently imposes reuse of a prior analysis for a
   different operation with equivalent content, preventing intentional
   reanalysis.

This Story defines one corrective product capability. It is independent of the
Story 0264 evaluation protocol.

## Objective

Allow a user to explicitly request a new analysis of a previously analyzed
question, including after an Agent-engine change or an insufficient prior
answer. MCP and REST entry points must use the same business orchestration and
execution guarantees.

## Scope

Repository Analysis is limited to:

- `devlog_story_agent`;
- Story Context Agent controllers;
- `DevLogStoryAgentService`;
- `AnalyzeStoryContextUseCase`;
- context preparation;
- idempotency resolution and `submissionDigest`;
- `AiTask` uniqueness constraints and their consumers;
- `QueryUnderstandingExecution`;
- credential binding;
- MCP and REST contracts.

The analysis must identify all consumers of `submissionDigest` and reuse
behavior, and determine whether the constraints are Story Context-specific or
shared with other AiTask types. It must not become a general AI infrastructure
audit.

## Requirements

### A — Canonical orchestration

MCP and REST must converge on one Core-owned business orchestration that
performs, in order:

1. authorization;
2. source and revision resolution;
3. operation-identity resolution;
4. replay/reuse decision before provider calls;
5. Query Understanding reservation for eligible new operations;
6. context preparation;
7. immutable snapshot construction;
8. final AiTask submission.

Controllers and MCP adapters must not duplicate Query Understanding logic.
Python must not gain business, context, authorization, retrieval, or trust
authority. Preserve existing contracts and responsibilities wherever possible.

### B — Operation identity and reanalysis

Distinguish:

- transient transport/request identity;
- the caller-provided, stable operation idempotency key;
- request-content identity (`submissionDigest`).

The stable idempotency key identifies one logical analysis operation. A caller
starts a new analysis by supplying a distinct key, even when every content field
is unchanged. Replaying the same key and same request returns the same
execution/task. There is no `REUSE_EQUIVALENT` / `NEW_ANALYSIS` policy enum and
no automatic result reuse across distinct operations. Existing history/result
read operations remain the way to consult prior analyses without generation.

A new operation must preserve exactly the same question, project, source,
revision, files, budgets, and intent when requested. Do not modify the question,
add a nonce, or mint a new operation identity on each retry. Preserve the
existing follow-up behavior.

### C — Idempotency, concurrency, and history

Guarantee:

- replay of the same operation returns the same execution and task identities;
- a distinct operation with identical content creates a new Query Understanding
  execution when eligible and a new AiTask;
- replay of that distinct operation does not duplicate work;
- reuse of one key with incompatible input conflicts;
- concurrent requests for one operation reserve and submit only once;
- historical analyses remain available and unchanged.

`submissionDigest` identifies request content and must no longer force reuse or
uniqueness across distinct Story Context operations. Evolve its unique database
constraint narrowly and preserve the existing uniqueness/idempotency guarantees
for other AiTask types and historical rows. Do not rewrite or delete analyses.

### D — Query Understanding

For an eligible new operation with Query Understanding enabled:

- at most one auxiliary reservation and generation;
- exactly one final AiTask;
- replays reuse the reservation;
- lexical fallback, deadline enforcement, and late-result rejection remain;
- no database transaction remains open during network calls.

Replayed or reused operations cause no new auxiliary or final generation. A
new operation must not consume auxiliary generation and then unexpectedly reuse
an old final AiTask.

### E — Security and compatibility

Preserve project/source/user authorization, credential isolation, revision
checks, context limits, grounding, existing-client compatibility, and the
Query Understanding feature flag disabled by default. Reanalysis must be an
explicit request, not a way to bypass authorization or usage controls.

## Acceptance Criteria

Targeted validation with simulated providers must demonstrate:

1. A new MCP question traverses canonical orchestration.
2. Enabled Query Understanding executes on that path.
3. A distinct operation with the same content produces a new analysis.
4. Replaying one operation causes no additional calls and returns the same IDs.
5. Historical result consultation and follow-up cause no new initial analysis.
6. Concurrent requests for one operation do not duplicate work.
7. An incompatible request using the same key is rejected.
8. Historical analyses remain accessible and unchanged.
9. MCP and REST enforce the same business guarantees.
10. Story 0264 fallback and deadline behavior are preserved.
11. Other AiTask types retain their existing uniqueness and idempotency behavior.
12. No additional ingestion, indexing, or embedding consumption is introduced.
13. An integration test covers the actual MCP-to-Core path with a simulated
    provider, not only the Query Understanding service in isolation.
14. An interrupted operation replays its durable state without repeating
    context preparation, provider calls, task creation or dispatch.
15. Concurrent terminalization and stale-owner writes are fenced in PostgreSQL.
16. Each Query Understanding execution is durably associated with at most one
    originating operation; its completed result is available only to that
    operation.
17. Final AiTask, immutable snapshot and operation linkage commit or roll back
    together.
18. Dispatch engagement is persisted before HTTP. An ambiguous dispatch is
    never automatically repeated; a valid callback may resolve its task under
    the existing callback contract.
19. An equivalent new-key request is blocked before provider consumption when
    an earlier remote outcome is unknown. A matching explicit confirmation
    authorizes only the identified prior operation and canonical new request;
    stale or mismatched confirmation conflicts.
20. A distinct new key with no relevant unknown remote operation creates a new
    auxiliary execution when eligible and a new AiTask, even for identical
    content.

## Deliverables

- canonical Engineering Story;
- Repository Analysis;
- Implementation Plan;
- proposed MCP and REST contracts;
- operation-identity model;
- compatibility and persistence strategy;
- acceptance criteria;
- precise affected-file inventory.

Repository Analysis must determine whether an ADR is necessary. Do not create an
ADR merely to record implementation details. If an accepted architectural
decision must change, identify it and propose an explicit evolution.

## Human Architecture Resolution — 2026-11-30

The human project owner approved the Repository Analysis and resolved the
ADR-067 D5 question:

- Preserve ADR-067 D5 as written; do not authorize automatic cross-operation
  response reuse.
- Do not add a `REUSE_EQUIVALENT` / `NEW_ANALYSIS` policy.
- A new operation with the same question/content creates a new analysis.
- A replay of the same stable operation key and compatible request returns the
  same execution/task; reuse of that key with incompatible content conflicts.
- Historical result consultation is read-only and causes no generation.
- Existing follow-up semantics remain unchanged.
- `submissionDigest` is content identity, not cross-operation deduplication.

No ADR amendment or new ADR is required. The implementation must not use a
previous AI result as trusted context or mutate historical snapshots.

## Human Recovery Resolution — 2026-11-30

The human project owner approved controlled failure and durable replay instead
of transparent recovery of interrupted intermediate work:

- A replay of the same key returns the persisted operation state and never
  resumes interrupted work.
- An abandoned operation may be terminalized. A new key remains a distinct,
  intentional operation; no result is reused across operation keys.
- No remote generation with an unknown outcome is automatically retried.
- An equivalent new request is blocked before provider consumption if a prior
  operation has an unknown remote outcome. The response identifies that
  operation and warns of possible additional consumption. The caller must
  explicitly confirm that exact ambiguous operation for that exact new request.
  Stale or incompatible confirmation does not authorize execution.
- Persisted ownership/fencing protects Core orchestration writes. Authentic
  callbacks retain their independent identity/result validation and may resolve
  an already-dispatched task without reviving an interrupted orchestration.
- Query Understanding remains uniquely associated with its originating
  operation; a replay does not repeat preparation or generation.
- Final AiTask creation, immutable snapshot persistence and operation linkage
  are atomic. Final dispatch remains outside the transaction and its engagement
  is persisted first.

Transparent continuation of interrupted intermediate stages is deferred from
V1. The implementation must preserve V99 and historical data. These changes do
not amend ADR-067 D5 and do not introduce cross-operation result reuse.

## Implementation and Technical Validation — 2026-12-01

The canonical REST and MCP adapters use the same Core-owned operation
orchestration. The real MCP tool and HTTP client were exercised against a
random-port Core server backed by isolated PostgreSQL Testcontainers; only
provider-facing clients and test identity resolution were simulated.

Demonstrated results:

- The MCP-to-Core integration test passed with Query Understanding enabled.
  First operation and replay left cumulative simulated-provider counts at
  **1 auxiliary / 1 final**. A new key with identical content and its replay
  left them at **2 auxiliary / 2 final**.
- Each operation has distinct durable operation, Query Understanding and AiTask
  identities; each replay returns the same identities. The two analyses remain
  independently readable.
- A conflicting request with the same key returns HTTP 409 without another
  provider call. An abandoned reservation without an AiTask replays as terminal
  `INTERRUPTED`, preserving its operation identity and causing no polling,
  provider call, task creation, or dispatch.
- The MCP tool returns terminal interrupted/unknown-outcome states without
  polling or resubmitting. Explicit confirmation is required for a new operation
  after an unknown remote outcome.
- Targeted Backend and MCP suites: **106 tests executed, 104 passed, 2 skipped,
  0 failed**.
  Full Backend/MCP test compilation and `git diff --check` passed. Disposable
  PostgreSQL validation exercised the migration chain through V102 from the
  V99 baseline; this is not an operational migration.

Preserved constraints and deferred work:

- ADR-067 D5 remains unchanged. Distinct operations create fresh immutable,
  non-trusted snapshots; there is no cross-operation response reuse.
- Query Understanding remains disabled by default. Interrupted work is
  terminalized rather than transparently resumed; ambiguous remote outcomes
  require explicit confirmation. No embedding, indexing, ingestion, backfill,
  or checkpoint update was introduced by implementation validation.
- The accidental DevLog operational-call incident previously reported by the
  project owner remains outside this Story's implementation scope; this Story
  does not reinterpret or expand its separate record. No operational DevLog
  call is part of this finalization step.
- Deployment and one real functional observation are the next authorized
  phase, but have not yet been accepted. **Operational functional acceptance
  remains pending** until deployment checks, the single observation, and human
  review are complete.

This technical status does not close Story 0264 or the Agent Response
Reliability Epic.

## Constraints

- No real provider, operational AiTask, embedding, deployment, operational
  migration, or checkpoint/corpus change during implementation validation.
- No real provider, operational AiTask, embedding, deployment, operational
  migration, or checkpoint/corpus change during design and implementation
  validation. A code-reviewed additive schema migration may be proposed if the
  approved persistence design demonstrates it is required.
- No widened context budgets, new framework, push, or closure of Story 0264 or
  the Epic.
- Keep implementation scoped to the two demonstrated defects; do not broaden
  into general caching, benchmarking, AI orchestration, or AiTask redesign.
- Do not begin the Gemini Embedding study.
- Resume the Story 0264 real observation only after this Story is implemented
  and accepted, using the original question, revision, budgets, canonical MCP
  path, and explicit reanalysis capability.
