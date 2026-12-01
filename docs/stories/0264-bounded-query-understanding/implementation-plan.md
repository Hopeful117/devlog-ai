# Story 0264 — Implementation Plan

## Stage

**Implementation Plan approved by the human project owner — 2026-11-30**

The human project owner approved this plan, auxiliary persistence, additive
migration V99, balanced fusion, and implementation/testing on 2026-11-30.
Deployment and shared-workspace integration remain out of scope; functional
acceptance remains pending.

## 1. Persistence Model

### Decision

Introduce one dedicated Core-owned persistence model:

`QueryUnderstandingExecution`

with a repository and service in a bounded
`queryunderstanding` package. It is deliberately **not** an `AiTask`, because
the query-understanding call is an auxiliary pre-provider operation that must
complete before the main immutable Story Context snapshot exists. Adding a new
`AiTaskType`, or reusing `CREATED`/`SUBMITTED` for this phase, would conflate
two business lifecycles and make the main task identity semantically
ambiguous.

The entity is an execution reservation/result record, not trusted knowledge
and not a retrieval document.

### Minimal fields

The migration/entity will contain only the data required for deterministic
replay, concurrency and safe fallback:

- generated `id`;
- project foreign key;
- optional Story foreign key or immutable Story identity;
- authorized source identity;
- resolved revision and revision-resolution source;
- original question and SHA-256 question digest;
- normalized request digest;
- idempotency-key hash and idempotency-scope hash;
- correlation identifier;
- lifecycle status;
- bounded provider-attempt metadata and deadline;
- validated reformulation/concepts JSONB result, nullable until terminal result;
- result digest, nullable for fallback;
- fallback/error code and bounded message;
- created, provider-started and terminal timestamps.

The original question and resolved revision are immutable columns. The result
JSONB is written once on a terminal transition; it is never patched after
`COMPLETED` or `FALLBACK`.

The record must not contain credentials, authorization headers, full prompts,
repository documents, ContextPack, embeddings, or raw provider output.

### Why a migration is necessary

The current `AiTask` row is created around the canonical Story Context
snapshot, and `contextSnapshot` is already treated as insert-only historical
evidence. The current reservation path reserves the **main** task and
credential binding; it has no independent pre-provider phase or terminal
fallback result. A dedicated table is therefore the smallest change that
preserves:

- existing `AiTask` states and callback semantics;
- canonical snapshot immutability;
- existing task/context/projection digests;
- a durable provider-attempt record after process interruption.

The migration should be one additive Flyway migration, with a unique
constraint on `(idempotency_key_hash, idempotency_scope_hash)` and indexes on
`project_id`, `status`, `deadline_at`, and the resolved source/revision fields.
No change to the `ai_tasks` table is planned.

## 2. Lifecycle and State Transitions

The auxiliary state machine is intentionally small:

```text
RESERVED
   -> PROCESSING
   -> COMPLETED
   -> FALLBACK
   -> TIMED_OUT
```

Allowed transitions:

- `RESERVED -> PROCESSING`: one Core worker claims the reservation.
- `RESERVED -> FALLBACK`: deterministic pre-dispatch rejection or disabled
  feature path, when a record is retained for provenance.
- `PROCESSING -> COMPLETED`: Core validates the strict AI result and stores it
  once.
- `PROCESSING -> FALLBACK`: timeout, provider failure, invalid output,
  unavailable OAuth binding, or ambiguous provider outcome; the original
  lexical query is authoritative.
- `PROCESSING -> TIMED_OUT`: only if the product contract needs a distinct
  terminal timeout classification; it is never retried automatically.

Terminal records are immutable. A repeated request reads the terminal result
or fallback and continues the same Core operation without another provider
call.

`AiTask` retains its existing lifecycle:

```text
CREATED -> SUBMITTED -> PROCESSING -> COMPLETED | FAILED | TIMED_OUT
```

Query Understanding never changes an `AiTask` state and never becomes the
main task’s analysis result.

## 3. Transaction Boundaries

The workflow is split into committed transactions:

### Transaction A — authorize and reserve

1. Validate authenticated principal and eligible workflow.
2. Resolve project, Story ownership, active source, and revision.
3. Normalize the original question and compute deterministic digests.
4. Acquire the existing advisory transaction lock keyed by the scoped
   idempotency key, or by the request digest when no key is supplied.
5. Read the existing reservation with a uniqueness-safe lookup.
6. Reject a same-key/different-request conflict.
7. Persist `RESERVED` with the immutable question/scope/revision.
8. Commit before any provider call or quota consumption.

### Transaction B — claim and dispatch

1. Lock the reservation row with `PESSIMISTIC_WRITE`.
2. Return a terminal result/fallback if one exists.
3. Change `RESERVED` to `PROCESSING`, set the provider-attempt timestamp and
   deadline, then commit.
4. Invoke the existing ChatGPT OAuth structured-generation path outside the
   database transaction.

### Transaction C — validate and terminalize

1. Re-lock the reservation.
2. If already terminal, discard the duplicate completion and return the
   stored outcome.
3. Validate output, question binding, bounds and deterministic metadata.
4. Persist either the validated auxiliary result or deterministic fallback.
5. Commit the terminal transition.

Only after the auxiliary execution is terminal does Core execute original and
enriched lexical discovery and construct the final canonical context and main
immutable `AiTask` snapshot. The final snapshot includes the deterministic
auxiliary provenance/result digest, but not generated concepts as evidence.

## 4. Idempotence and Concurrency

Reuse the established mechanisms rather than introducing a new orchestration
framework:

- existing SHA-256 canonical request-digest service;
- existing scoped idempotency-key hashing;
- existing PostgreSQL advisory transaction lock pattern from
  `AiTaskRepository`/live-evaluation preparation;
- a unique database constraint on key/scope;
- pessimistic row locking for claim and terminalization.

The idempotency scope includes operation name, project, principal/delegation
scope, Story identity, source identity, resolved revision and feature contract
version. The request digest includes the exact normalized original question,
requested files, intent and relevant bounded guidance.

Behavior:

- same key + same digest + same scope: reuse the existing execution;
- same key + different digest or scope: deterministic conflict;
- no key + same request digest: reuse the same execution under the digest lock;
- concurrent first submissions: one reservation is inserted; the other reads
  it after lock acquisition;
- concurrent claims: one transitions to `PROCESSING`; the other observes the
  in-flight record and does not call the provider;
- concurrent terminal completions: one wins; later calls return the immutable
  stored outcome.

## 5. Interruptions and Timeouts

Query Understanding is a recall optimization, so all uncertain outcomes fail
safe to original lexical discovery:

- timeout before provider invocation: `FALLBACK`;
- timeout or transport loss after provider attempt begins: `FALLBACK` with
  `PROVIDER_OUTCOME_UNKNOWN`;
- invalid or oversized structured output: `FALLBACK`;
- OAuth authorization/binding failure: `FALLBACK`;
- process interruption while `RESERVED`: a later claimant may claim once;
- process interruption while `PROCESSING`: a recovery/read path terminalizes
  to `FALLBACK` after the persisted deadline, without a new provider call;
- terminal result already present: reuse it; never retry ambiguously.

No autonomous LLM retry is added. Existing Story Context corrective retry
behavior remains limited to its existing analysis contract and is not reused
for this operation.

## 6. Java Core / AI Engine Contract

### Core request

Add a versioned bounded request contract, for example
`query-understanding/v1`, containing:

- original question;
- bounded instructions for reformulation and search concepts;
- Core-issued operation/correlation identity;
- authorized provider/model parameters;
- deterministic question digest and contract metadata where required by the
  transport.

No project documents, selected evidence, ContextPack, repository content or
embedding input is sent.

### AI Engine response

Add strict schema models and a structured-generation prompt that return only:

```json
{
  "reformulation": "bounded string",
  "concepts": ["bounded", "ordered", "strings"]
}
```

The schema enforces maximum string length, maximum concept count, maximum
concept length, non-blank values and no additional fields. The AI Engine does
not generate digests, scope, provenance, correlation IDs or evidence
references. It performs no autonomous retry and has no paid-provider fallback.

The implementation reuses the ChatGPT OAuth provider and structured-generation
infrastructure by adding a dedicated task type/prompt route in the existing AI
Engine dispatch path. It does not add a new provider abstraction or endpoint
family unless the current dispatch contract requires it.

### Core validation

Core verifies:

- protocol and contract version;
- exact original-question digest binding;
- output bounds and strict schema;
- deterministic normalization and concept ordering;
- provider/task correlation;
- immutable project/source/revision scope;
- absence of citation/evidence metadata in generated fields.

## 7. Fusion Policy

The implementation will use a dedicated deterministic auxiliary fusion step,
not modify `RetrievalFusionService` or the existing lexical/semantic RRF path.

Initially proposed candidate policy (not selected for production):

- run the original question and the validated reformulation/concept query
  against the same lexical discovery boundary;
- retain both ranked lists;
- combine by canonical evidence identity;
- use weighted reciprocal rank with original lexical contribution weight 2,
  enriched lexical contribution weight 1, and candidate constant `k=60`;
- preserve first-seen channel provenance for diagnostics while keeping one
  canonical candidate;
- use deterministic tie-breaking by canonical reference;
- pass only the fused candidate union into the existing Core rank/select/
  enrichment pipeline;
- preserve current budgets, ceilings, Knowledge Floor, and grounding.

Before fixing this policy in code, replay the three existing questions and
their already available reformulations through the current materialization.
Record only bounded deterministic observations:

- original-only hits;
- enriched-only hits admitted;
- shared hits;
- post-fusion ordering;
- selected versus discarded documents under current budgets;
- canonical duplicate count;
- regression/admission behavior;
- repeated-run equality.

The approved production policy is deterministic balanced interleaving of
original and enriched ranked lists with canonical-identity deduplication.
Weighted RRF remains comparison-only. The implementation report records the
available validation evidence and its limits; this plan does not claim the
three-question materialization acceptance checks are complete.

## 8. Pipeline Integration

Proposed Core flow:

```text
eligible question-driven request
  -> authorize + resolve stable project/source/revision
  -> reserve QueryUnderstandingExecution
  -> ChatGPT OAuth structured generation
  -> validate / terminalize result or fallback
  -> original lexical discovery
  -> optional enriched lexical discovery
  -> canonical identity deduplication + auxiliary fusion
  -> existing RepositoryContextEngine rank/select/enrich
  -> existing canonical context/projection/digests
  -> existing immutable AiTask snapshot and submission
```

The revision resolver currently embedded in
`RepositoryContextAdapter` should be extracted into a small deterministic
Core service reused by reservation and context construction. This avoids
resolving two different revisions and does not create a new retrieval
mechanism. Existing synchronization behavior remains the authority when the
normal pipeline resolves a Story revision; this Story does not trigger a
general synchronization.

The original question remains in the request echo, snapshot scope and
submission digest. Generated query terms remain auxiliary metadata only.

## 9. Migration

Add one Flyway migration after the current latest migration:

`V99__create_query_understanding_executions.sql`

The migration creates the dedicated table, foreign keys to project/source as
required by current schema conventions, status/check constraints where
consistent with existing migrations, the unique scoped idempotency index, and
bounded lookup indexes. No `ai_tasks` columns or status values are changed.

The migration must be tested through the existing backend migration/integration
test path. It must not be executed against a shared or production database as
part of this Story session.

## 10. Files and Components

### Core — planned additions

- `backend/src/main/java/.../queryunderstanding/entity/QueryUnderstandingExecution.java`
- `backend/src/main/java/.../queryunderstanding/entity/QueryUnderstandingStatus.java`
- `backend/src/main/java/.../queryunderstanding/repository/QueryUnderstandingExecutionRepository.java`
- `backend/src/main/java/.../queryunderstanding/service/QueryUnderstandingReservationService.java`
- `backend/src/main/java/.../queryunderstanding/service/QueryUnderstandingExecutionService.java`
- `backend/src/main/java/.../queryunderstanding/dto/...`
- `backend/src/main/resources/db/migration/V99__create_query_understanding_executions.sql`

### Core — planned modifications

- `StoryContextPreparationService` / `AnalyzeStoryContextUseCase`:
  eligibility and orchestration boundary;
- `RepositoryContextAdapter`:
  reuse extracted stable revision resolution and auxiliary lexical input;
- `StoryContextSubmissionService`:
  consume terminal auxiliary outcome before final snapshot construction;
- existing digest/authorization abstractions:
  reuse, not replace;
- Core contract module:
  versioned query-understanding request/result types;
- relevant configuration:
  disabled-by-default kill switch and bounded limits.

### AI Engine — planned additions/modifications

- `ai-engine/app/models/ai_task.py`
- `ai-engine/app/schemas/ai_task.py` or a dedicated strict schema module
- `ai-engine/app/prompts/query_understanding.py`
- `ai-engine/app/services/query_understanding_generation_service.py`
- `ai-engine/app/services/task_processing_service.py`
- `ai-engine/app/api/ai_tasks.py`
- existing ChatGPT OAuth provider tests and structured-generation fixtures

### Tests — planned additions/modifications

- Core reservation/idempotence/concurrency tests;
- Core lifecycle/fallback/timeout tests;
- Core query binding and snapshot immutability tests;
- same-scope lexical fusion/deduplication tests;
- targeted three-question materialization tests;
- AI Engine strict schema/prompt/provider-dispatch tests;
- existing Story Context regression tests.

No new harness or benchmark directory is planned.

## 11. Order of Implementation

1. Add focused contract and status definitions without wiring behavior.
2. Add the Flyway migration and immutable persistence entity/repository.
3. Implement deterministic scope/revision extraction/reuse.
4. Implement atomic reservation, idempotency conflict handling and row claim.
5. Implement strict AI Engine schema, prompt and ChatGPT OAuth dispatch with
   no retry.
6. Implement Core result validation and terminal fallback/recovery.
7. Implement original/enriched lexical discovery and canonical deduplication.
8. Add the candidate fusion step without modifying existing hybrid RRF.
9. Integrate terminal auxiliary output into final canonical context construction.
10. Add the kill switch and eligibility checks.
11. Add focused tests, then run existing Core and AI Engine Story Context
    suites.
12. Reconcile documentation only if contracts/configuration or runtime
    behavior require canonical documentation updates.

## 12. Tests and Acceptance Mapping

The plan will cover the Story acceptance criteria as follows:

- **AC-1:** configuration and eligibility tests; verify no provider call when
  disabled or outside Story Context.
- **AC-2:** strict AI schema, original-question digest ownership, invalid
  output and generated-metadata rejection tests.
- **AC-3:** repository uniqueness, advisory-lock concurrency, same-key replay
  and conflict tests; authorization-before-dispatch verification.
- **AC-4:** project/source/revision isolation tests for both lexical lists.
- **AC-5:** deterministic targeted replay of the three existing questions,
  admission/materialization/deduplication/repeatability assertions.
- **AC-6:** timeout, interruption, unavailable provider, invalid output and
  original lexical fallback tests.
- **AC-7:** insert-only auxiliary result and unchanged canonical snapshot
  digest/identity tests; generated terms absent from grounding allow-list.
- **AC-8:** concurrent claims, terminal race, scope isolation and no
  non-eligible invocation tests.
- **AC-9:** no retry, no embeddings, no real provider, no synchronization and
  no new harness checks.
- **AC-10:** existing retrieval, budget, Knowledge Floor, grounding, hybrid
  RRF and non-eligible workflow regression suites.

Validation commands after implementation authorization will be selected from
repository standards, at minimum:

```bash
./backend/mvnw -pl backend test
cd ai-engine && python -m pytest -q
```

The migration/integration path and any applicable quality checks will be
reported separately. No validation is claimed by this plan.

## 13. Risks and Limits

1. **Provider ambiguity:** a synchronous provider timeout after dispatch cannot
   prove whether the provider completed. The plan deliberately falls back
   without retrying, which may lose an enrichment opportunity but preserves
   correctness.
2. **Revision resolution:** extracting the resolver must preserve current
   source-selection and Story target-revision behavior exactly.
3. **Materialization loss:** enriched candidates may be discarded by existing
   budgets. The targeted three-question validation must observe this rather
   than silently raising limits.
4. **Contract compatibility:** Core and AI Engine strict contracts require
   versioned additive handling and fail-closed behavior for incompatible
   versions.
5. **Migration ordering:** the checkout contains V96, while the supplied
   operational state confirms V98 is already deployed. V99 is therefore
   reserved for this Story. Existing migration files must not be changed or
   repaired. If implementation discovers a newer operational version than V98,
   stop and request a version decision rather than renumbering history.
6. **Existing dirty worktree:** implementation must not include or overwrite
   the pre-existing runtime, test, ADR-085, Story 0246 or Story 0247 changes.

## Readiness Recommendation

This plan resolves the persistence correction by introducing the smallest
dedicated auxiliary execution record and preserves the existing `AiTask`
lifecycle and immutable canonical snapshot. It is ready for the human
Implementation Plan Approval gate.

Human approval of this plan is required before any implementation file or
migration is changed.
