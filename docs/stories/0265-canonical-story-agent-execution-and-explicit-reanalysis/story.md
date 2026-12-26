# Story 0265 — Canonical Story Agent Execution and Explicit Reanalysis

## Status

**TECHNICAL ACCEPTANCE CONFIRMED — 2026-12-26 by the human project owner.**

Recorded under decision D3 of the [epic closure
review](../../investigations/revue-cloture-agent-response-reliability.md), from existing
evidence only.

- **Evidence:** technical acceptance was already recorded in the status below. On
  2026-12-26, one operation created one task, at the requested revision.
- **Limits:** anomalies A and B of 2026-12-01 were not replayed. A completed run still
  returned the operation status `TASK_CREATED`.
- **Functional validation:** pending; deferred to Product Value Validation.
- **DevLog registry:** `IN_PROGRESS`, unchanged by this decision.

Earlier status, kept as history:

**IMPLEMENTED — TECHNICAL ACCEPTANCE APPROVED; ONE OPERATIONAL OBSERVATION COMPLETED; FUNCTIONAL ACCEPTANCE PENDING.**

The human project owner approved the Repository Analysis, Implementation Plan,
and P2 controlled-failure amendment on 2026-11-30. The implementation and
targeted technical validation are complete. On 2026-12-01, the human project
owner separately authorized technical finalization, corrective deployment, and
exactly one bounded OAuth-backed functional observation. That observation is
complete but does not constitute functional acceptance; human review remains
pending. No push, merge, or Epic closure is authorized.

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
- The previously reported operational-call incident remains outside this
  Story's implementation scope. The one separately authorized observation is
  recorded below; it does not reinterpret or expand the incident record.
- The authorized deployment and single observation are complete.
  **Operational functional acceptance remains pending** because the result
  used a different revision than requested and Query Understanding fell back.

This technical status does not close Story 0264 or the Agent Response
Reliability Epic.

## Operational Observation and Residual Anomalies — 2026-12-01

### Observation record

- Project `f3d56247-aada-4a76-982b-e6802c0b309c`, source
  `7819103b-37e7-4e15-95ec-fff9a12d21e4`; requested revision
  `4e0391d71861193e6f6e5ba312b1e8070bdbe060`.
- One operation: `d74c5701-1a95-4cbd-a95b-c5f8650d47b5`.
- Query Understanding execution: `963d82af-5958-4356-a892-0d7fee83a2df`.
- AiTask and snapshot: `506072f7-42f3-46b5-bafe-3de3f9abab66`.
- Provider/model: `openai_chatgpt` / `gpt-5.6-luna`.
- One HTTP submission returned `202`; the client polled using GET and retrieved
  the result. No HTTP replay, second operation, or second AiTask was observed.
- The AiTask completed. The persisted operation remains `SUBMITTED` with
  `dispatch_state=ACCEPTED`; do not change this historical state as part of this
  record.
- Query Understanding entered `FALLBACK` with
  `QUERY_UNDERSTANDING_PROVIDER_FAILURE`, HTTP 400,
  `Invalid HTTP request received.`, after 1.129 seconds. No reformulation or
  concepts were accepted. A provider attempt had started, but available
  evidence does not prove whether an auxiliary remote generation occurred.
- The final answer was `NOT_ESTABLISHED`, confidence `LOW`. The historical
  analysis was also `NOT_ESTABLISHED`, confidence `LOW`; no qualitative
  improvement was demonstrated.
- The snapshot reports `STALE` / `PARTIALLY_FRESH`, 1,221 candidates, 60
  selected, 1,161 discarded, 9,648 measured selection tokens, and a 12,000-token
  context budget. Provider output usage and cost were not measured/exposed.
- Query Understanding was disabled after the observation. No embedding,
  investigation action, ingestion, checkpoint change, migration, or code
  change was part of the observation campaign.

### A — Revision resolution mismatch (**P0 recommended**)

- Requested revision:
  `4e0391d71861193e6f6e5ba312b1e8070bdbe060`.
- Resolved and analyzed revision:
  `d5a12ce57b6f4dfbb3b65d888dffc2f5c60d1cf8`.
- `revisionSource=ANALYSIS_TARGET_REVISION`;
  `revisionConsistency=MISMATCH`.
- The source freshness/checkpoint still reports the requested revision. The
  cause remains unknown. Do not assume a revision mentioned in natural-language
  guidance was transmitted as a structured Core request parameter.

### B — Operation terminal-state inconsistency (**P1 recommended**)

- AiTask `506072f7-42f3-46b5-bafe-3de3f9abab66` is `COMPLETED`.
- Operation `d74c5701-1a95-4cbd-a95b-c5f8650d47b5` remains `SUBMITTED`;
  `dispatch_state=ACCEPTED`.
- The cause remains unknown. Preserve the historical operation and task states;
  no repair or replay is authorized by this record.

### C — Query Understanding provider failure (**P1 recommended**)

- Query Understanding execution `963d82af-5958-4356-a892-0d7fee83a2df` ended
  `FALLBACK` with `QUERY_UNDERSTANDING_PROVIDER_FAILURE`.
- Recorded failure: HTTP 400, `Invalid HTTP request received.`, after 1.129
  seconds. No reformulation or concepts were accepted; the original-query
  fallback completed the final analysis.
- A provider attempt had started. Whether an auxiliary remote generation
  occurred is unknown and must not be reported as zero without evidence.

### Operational Compose note

When recreating Backend from a worktree, explicitly load the canonical
environment file:
`--env-file /home/ludo/workspace/devlog-ai/.env`.
Preserve the validated deployment overrides and never put secret values in
Story documentation.

## Constraints

- Design and implementation validation did not use a real provider or
  operational AiTask. The separately authorized single operational
  observation is documented above and does not constitute acceptance.
- No embedding, operational migration, or checkpoint/corpus change was made
  during design/implementation validation or the observation. A code-reviewed
  additive schema migration may be proposed when required by the approved
  persistence design.
- No widened context budgets, new framework, push, or closure of Story 0264 or
  the Epic.
- Keep implementation scoped to the two demonstrated defects; do not broaden
  into general caching, benchmarking, AI orchestration, or AiTask redesign.
- Do not begin the Gemini Embedding study.
- The single authorized Story 0264/0265 observation is complete. This record
  authorizes no further observation, retry, or correction; human review remains
  pending.
