# Implementation Plan

## Overview

Refactor the existing Core Story Context flows into one Core-owned operation
orchestrator used by both the canonical MCP adapter and the existing REST
adapter. Treat the caller's stable `Idempotency-Key` as the identity of one
logical operation and `submissionDigest` only as a digest of request content.
A different operation key with identical content creates a fresh context,
Query Understanding execution when eligible, immutable snapshot and final
AiTask. A replay of the same key and compatible request returns the same
operation/task; an incompatible replay conflicts before any provider call.

Use a Story Context-specific durable operation reservation so concurrency and
replay can be decided before Query Understanding, context preparation and
final AI dispatch, without holding a database transaction during external I/O.
Evolve the content-digest index narrowly, preserve historical rows and preserve
the current uniqueness behavior for other AiTask types.

No ADR change is required. The human architecture resolution preserves ADR-067
D5 exactly.

## Approved P2 Amendment — Controlled Failure and Durable Replay

Approved by the human project owner on 2026-11-30. This amendment supersedes
only the former transparent-recovery expectations in this Plan; canonical
orchestration, identity, authorization, immutable snapshots, provider
boundaries, migration preservation and transport requirements remain in force.

### Operation lifecycle

- Keep the stable caller key as the logical operation identity. Same key and
  same canonical request replays the persisted operation state; incompatible
  same-key input conflicts. A distinct key always means a distinct operation.
- Persist bounded ownership (`lease_owner_id`, `lease_expires_at`) and a
  monotonically increasing `fencing_token`. Acquisition, renewal, fencing and
  expired-operation terminalization use short row-locked PostgreSQL
  transactions. No connection or transaction spans a network call.
- Expired ownership does not restart work. If no remote consumption was
  engaged, the next replay may terminalize the abandoned operation. If an
  external result may exist, persist an explicit unknown outcome and do not
  retry it. Replay returns that durable state.
- Every orchestration write includes the current owner and fencing token.
  Stale attempts cannot create/link a task, start dispatch, or change operation
  state. Provider callbacks do not use the orchestration lease; they continue
  through the existing independent callback identity, signature, result and
  terminal-digest validation.

### Query Understanding association

- Add a unique nullable `story_context_operation_id` to
  `query_understanding_executions` and a matching nullable execution FK on the
  operation row. In the Query Understanding reservation transaction, insert or
  find the execution by operation identity and set the operation relation
  atomically.
- A query execution belongs to at most one operation. A replay reads that
  operation's execution only; identical content under another operation cannot
  reuse its reservation or result.
- `COMPLETED`, `FALLBACK`, and `TIMED_OUT` remain immutable. A persisted
  `PROCESSING` execution is ambiguous and never triggers another provider call.
  Existing deadline recovery, lexical fallback, credential binding and late
  result rejection remain authoritative.

### Final AiTask and dispatch

- In one local transaction, verify operation owner/token and identity; create
  the analysis, final AiTask and immutable snapshots; attach the AiTask to the
  operation; persist `TASK_CREATED` plus `dispatch_state=READY`. Any failure
  rolls the complete sequence back.
- Before HTTP dispatch, persist `dispatch_state=IN_FLIGHT` and the matching
  operation state in a short transaction guarded by the current fencing token.
  Then call the AI Engine with no transaction open. Persist acceptance and
  AiTask external metadata after the call, reloading the AiTask first so its
  `SUBMITTED` status is not overwritten by stale state (P1).
- Expiry in `READY` is safely terminalized without dispatch. Expiry in
  `IN_FLIGHT` becomes `REMOTE_OUTCOME_UNKNOWN`; it is never automatically
  redispatched, including when a crash occurred between recording engagement
  and sending HTTP. A valid callback may resolve the already-linked task but
  cannot revive orchestration or mutate its immutable snapshot.
- Reconstructing and transparently dispatching an unsubmitted task is deferred;
  no new generic dispatch framework is introduced.

### Equivalent new request after an unknown outcome

- Before any provider work for a new key, look for a prior same-scope operation
  with the same canonical `submissionDigest` and unresolved remote outcome.
- Return a diagnostic containing that prior `operationId`, its state, and the
  possibility of additional consumption. Do not execute the new operation until
  the caller supplies `confirmAmbiguousOperationId`.
- Bind the confirmation to the authenticated operation scope, exact prior
  operation ID, and canonical digest of the new request. Reject confirmation
  if the prior operation is no longer ambiguous, belongs to another scope, or
  the new request differs. The new key and its request identity remain
  unchanged throughout; confirmation only authorizes this one new operation.
- No matching unknown operation means no confirmation is required. No result or
  auxiliary execution is reused across operation keys.

### Persistence and tests

- Preserve V99 and historical rows. Use additive V102 for lease/fencing,
  operation-to-Query-Understanding association and dispatch state, subject to
  checking the available Flyway history. Do not edit V100/V101 solely because
  they are untracked; do not apply migrations operationally.
- Validate the chain from V99 in disposable PostgreSQL, including uniqueness
  and historical data. Test controlled terminalization, competing terminalizers,
  active/terminal replay, stale-token rejection, auxiliary association and
  immutability, atomic task rollback/link, ambiguous dispatch non-retry,
  callback resolution, and the bound new-operation confirmation. Transparent
  recovery of intermediate work is no longer an acceptance criterion.
- Preserve P1 tests and counts. Use simulated provider/credential clients only.

### ADR-067 D5 compatibility check

The accepted text requires:

> Each execution produces an immutable analysis snapshot. The snapshot is
> non-trusted AI output. A later execution must use a freshly constructed
> `EngineeringContext`. Previous analysis must NOT be implicitly reused as
> trusted context. Persistence does NOT mean promotion. Any future cross-run
> comparison, reuse or conversational memory requires explicit architecture
> authorization.

The approved Story semantics are compatible: a new operation is a later
execution and constructs fresh context and a distinct immutable non-trusted
snapshot; replay of the same operation returns that same execution and is not a
later execution; reading historical output does not generate or inject it into
new context. No cross-operation response reuse, comparison, or conversational
memory is introduced.

---

## Planned Changes

### 1. Canonicalize the Core operation orchestration

**Components:** `DevLogStoryAgentService`, `AnalyzeStoryContextUseCase`, both
Story Context Agent controllers.

1. Make one Core application service the owner of the full operation:
   authorization → source/revision resolution → operation reservation/replay
   decision → optional Query Understanding reservation and execution →
   canonical context preparation → immutable snapshot/task creation → final
   dispatch.
2. Route `StoryContextAgentProtocolController.submit` and
   `DevLogStoryAgentController.agentRequest` through that same application
   service. Keep controllers and MCP adapters as transport/mapping layers.
3. Keep Core authorization, canonical context, source/revision and credential
   binding as authoritative. Do not move any of these decisions to the MCP
   server or Python.
4. Reuse the repository's existing revision validation and
   `RepositoryContextAdapter` scope rules. Extract only the small source/revision
   resolution boundary needed to make the replay decision before expensive
   context construction or provider work; do not create a second repository
   resolver.
5. Ensure authorization runs before reservation, source access, credential
   issuance, or provider consumption.

### 2. Establish the stable operation contract and durable reservation

**Components:** Core Story Context request/response contracts, a new
Story-Context-specific operation persistence service/entity/repository, and
the REST/MCP adapters.

1. Keep the existing `Idempotency-Key` header as the caller-provided identity
   for one operation. Do not add a reuse-policy enum or a separate
   `REUSE_EQUIVALENT` / `NEW_ANALYSIS` switch.
2. Keep the content digest separate. Canonicalize and hash the full effective
   request, including project, Story, intent, exact question, files, guidance,
   effective budgets, source ID and resolved revision. Keep generated operation
   identifiers out of this digest.
3. Reuse the same key and same digest to return the same operation and reserved
   final task identity. Same key with a different digest returns a deterministic
   conflict before Query Understanding or final generation. A different key
   with the same digest is a distinct operation and must not query or return an
   earlier result.
4. Add a narrow durable reservation record, proposed as
   `story_context_operations`, containing a generated operation ID, hashed key
   and scope, request-content digest, authorized project/Story/source/revision
   identity, a preallocated final `aiTaskId`, optional Query Understanding
   execution ID, bounded status/failure metadata, and timestamps. Do not store
   the raw key. Uniqueness is scoped to the Story Context operation key and
   authorized principal/delegation scope.
5. Reserve in a short transaction with a database uniqueness/advisory-lock
   backstop. Commit before any Query Understanding, Git/context-preparation, AI
   Engine, or credential-binding HTTP call. Replays observe the durable
   operation state and do not claim or dispatch provider work.
6. Bind the eventual AiTask to the preallocated ID and operation reservation.
   The operation/status projection must report the same task ID through
   reservation, dispatch and terminal states. Keep an in-progress operation
   observable when context or Query Understanding has not yet produced an
   AiTask row, rather than returning a false terminal result or starting a
   duplicate.
7. Preserve compatibility: the canonical MCP tool already requires and
   forwards an idempotency key; keep its public arguments. Keep existing REST
   endpoints and optional header acceptance. A keyless legacy request is a new
   operation without a replay guarantee; clients requiring safe resumption must
   supply and retain the same key. Do not automatically retry a keyless or
   ambiguous operation.
8. Add operation identity/status to the Core response compatibly, retaining
   existing `aiTaskId`, `snapshotId`, status and result fields. Extend the
   authenticated status/snapshot lookup to represent a reserved operation
   whose final AiTask row is not yet materialized. MCP continues to return its
   established terminal result shape and bounded timeout diagnostics.
9. Keep read-only historical result/snapshot tools generation-free. Preserve
   follow-up request identity, authorization, snapshot relationship and current
   no-retrieval behavior unchanged.

### 3. Evolve digest uniqueness without changing other AiTask behavior

**Components:** Flyway migration and AiTask/operation persistence mappings.

1. Add an additive migration after V99. Preserve every historical AiTask,
   `submission_digest`, callback digest, snapshot and result unchanged.
2. Replace the global partial unique `submission_digest` index with:
   - a non-unique lookup index for Story Context content digests; and
   - a partial unique index for non-Story-Context AiTask rows with non-null
     `submission_digest`, preserving the existing uniqueness behavior for all
     other task types.
3. Retain the existing unique correlation and scoped AiTask idempotency
   constraints. Add the Story Context operation-key uniqueness to the new
   operation table, not by weakening global task identity rules.
4. Backfill operation records for historical Story Context AiTasks without
   changing their IDs, statuses, digests, timestamps or snapshots. Copy
   existing hashed idempotency identity where present. Do not infer or
   manufacture a link to a historical Query Understanding execution when the
   repository does not prove that association.
5. Test migration from the current V99 schema with both Story Context and
   non-Story-Context AiTask rows. Verify old task/result reads and same-key
   historical replay remain valid, and distinct new operations can share a
   content digest.
6. Document rollback limits: after two distinct Story Context tasks share one
   digest, the pre-Story-0265 binary's single-result digest lookup is not
   compatible with the new data. Do not restore the old unique index or delete
   history to force rollback. A rollback to old application images is safe only
   before duplicate-content operations are created; after that point recovery
   must be forward-fix/roll-forward unless a separately reviewed compatibility
   mechanism is implemented.

### 4. Integrate Query Understanding with the canonical operation

**Components:** `DevLogStoryAgentService` (or the selected canonical
orchestrator), `QueryUnderstandingExecutionService`,
`QueryUnderstandingReservationService`, and Query Understanding persistence.

1. Invoke Query Understanding only after the operation is authorized and
   durably reserved, and only for eligible requests when its existing
   disabled-by-default flag is enabled.
2. Bind its reservation to the Story Context operation ID. A new operation
   with identical question/content has its own Query Understanding execution;
   a replay looks up the existing operation and makes no auxiliary call.
3. Include resolved source and revision in the auxiliary identity. The current
   `requestDigest` omits revision; correct this without broadening the query
   scope.
4. Preserve authorization and credential isolation for each auxiliary
   execution. Reuse the existing bounded response contract, lexical fallback,
   timeout, late-result rejection and no-autonomous-retry behavior from Story
   0264.
5. Keep original/enriched lexical discovery in the same project/source/revision
   scope and preserve existing budgets, grounding and fusion behavior.
6. Persist the auxiliary execution identity/status on the operation reservation
   so terminal and in-progress replays never reserve a second execution.

### 5. Separate transactions from external calls

**Components:** canonical orchestrator, operation reservation service,
`StoryContextSubmissionService`, credential-binding clients and Query
Understanding service.

1. Keep transaction boundaries around operation reservation, Query
   Understanding claim/terminal updates, AiTask/snapshot persistence and
   operation-state updates only.
2. Ensure context preparation/repository synchronization, auxiliary provider
   calls, credential-binding registration HTTP calls and final AI Engine
   dispatch run with no database transaction open.
3. Use the existing durable AiTask lifecycle and bounded dispatch behavior.
   Do not add a queue, workflow engine, generic orchestration framework or
   autonomous retry.
4. After a network result, perform a short state transition transaction and
   reject late results using the existing deadline/operation-state checks.
   Ambiguous dispatch outcomes stay attached to the same operation and are not
   blindly redispatched.
5. Preserve the existing task ID, immutable snapshot, callback identity,
   grounding and provider credential-binding contracts.

### 6. Add validation at the real transport boundary

**Components:** Backend unit/PostgreSQL integration tests, MCP adapter tests
and an MCP-to-Core integration test with simulated providers.

1. Prove the actual `devlog_story_agent` MCP request traverses the canonical
   Core orchestration and, with Query Understanding enabled in test
   configuration, reaches a simulated auxiliary provider before final
   submission.
2. Exercise the same business matrix through the REST adapter.
3. Exercise the real V99-to-new-migration path in PostgreSQL and prove the
   existing non-Story-Context uniqueness invariant is unchanged.
4. Assert fake provider and credential HTTP clients are called with no active
   database transaction.
5. Keep tests isolated: no live OAuth, real provider, embedding, ingestion,
   checkpoint update or deployment.

---

## Files to Modify

- `docs/stories/0265-canonical-story-agent-execution-and-explicit-reanalysis/story.md` — approved operation semantics and human D5 resolution (already recorded).
- `docs/stories/0265-canonical-story-agent-execution-and-explicit-reanalysis/repository-analysis.md` — approved analysis and resolved decision (already recorded).
- `docs/epics/agent-response-reliability/epic.md` — Story 0265 Epic membership (already recorded).
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/controller/StoryContextAgentProtocolController.java` — thin adapter to canonical orchestration and operation status projection.
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/controller/DevLogStoryAgentController.java` — compatibility adapter to the same orchestration.
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/DevLogStoryAgentService.java` — make/use the canonical operation orchestration; authorize and resolve identity before Query Understanding.
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/AnalyzeStoryContextUseCase.java` — remove digest-based cross-operation result reuse; retain same-key conflict/replay semantics through the operation service.
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/DevLogStoryAgentRequest.java` — retain/validate compatible request fields and stable key semantics.
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextPreparationService.java` and `backend/src/main/java/com/hopeful117/devlogai/projectcontext/RepositoryContextAdapter.java` — reuse/extract exact source/revision resolution and preserve canonical scope without duplicating retrieval.
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextSubmissionService.java` — persist immutable snapshot/task under short transaction and dispatch outside it.
- `backend/src/main/java/com/hopeful117/devlogai/queryunderstanding/service/QueryUnderstandingExecutionService.java` and `QueryUnderstandingReservationService.java` — bind one auxiliary execution to the operation, include source/revision identity and preserve existing fallback/deadline rules.
- `backend/src/main/java/com/hopeful117/devlogai/ai/task/repository/AiTaskRepository.java` — replace singular digest lookup assumptions for Story Context with operation-scoped queries while preserving any non-SCA consumers.
- `mcp-server/src/main/java/hopefull117/devlogai_mcp/mcp_server/tool/DevLogStoryAgentTool.java` — keep the required stable key across bounded replay and understand the compatible operation-aware response/status.
- `mcp-server/src/main/java/hopefull117/devlogai_mcp/mcp_server/client/DevlogProjectContextClient.java` — map the backward-compatible response and authenticated operation-aware status if needed.

---

## Files to Create

- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/entity/StoryContextOperation.java` — durable operation identity, content digest, source/revision, lifecycle state and reserved final task identity.
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/repository/StoryContextOperationRepository.java` — scoped unique operation reservation, lock and status lookups.
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/service/StoryContextOperationService.java` — short transactional reserve/replay/conflict/state-transition operations; no provider/network calls.
- `backend/src/main/resources/db/migration/V102__controlled_story_context_operation_outcomes.sql` — additive lease/fencing, Query Understanding association and final-dispatch state, preserving V99 and historical rows. Verify Flyway history before implementation; do not modify V100/V101 based only on Git tracking state.
- Backend and MCP integration-test fixture(s) — real HTTP MCP-to-Core path with PostgreSQL and simulated AI Engine clients; exact test path to follow existing module conventions.

---

## Dependencies

- **Human workflow:** Repository Analysis and this plan's P2 controlled-failure amendment are approved. Implementation is authorized within Story 0265; implementation, provider, migration and Git integration constraints remain in force.
- **Internal:** `devlog-contracts` remains unchanged unless the response contract cannot be evolved compatibly in existing DTOs; prove necessity before changing it.
- **Persistence:** migration must be additive from deployed Flyway V99 and preserve historical data. No live/operational migration is part of this plan stage.
- **Providers:** no new provider or external library. Integration validation uses simulated provider and credential-binding clients only.
- **Ordering:** operation and request identity design → additive persistence/migration/backfill → canonical Core orchestration → transport convergence → transaction separation/Query Understanding integration → concurrency/PostgreSQL tests → MCP-to-Core integration tests → targeted full validation.
- **No new external dependency or framework.**

---

## Test Plan

### Unit and Core behavior

- Update `AnalyzeStoryContextUseCaseTest`:
  - same key + same content returns the same operation/task identity;
  - same key + different content conflicts before Query Understanding, context
    preparation, binding or final dispatch;
  - distinct keys + identical content do not call `findBySubmissionDigest`
    for reuse and produce distinct operations/tasks;
  - existing failed/expired operation handling does not silently duplicate a
    provider call.
- Add `StoryContextOperationServiceTest` for key hashing/scoping, content
  canonicalization, reserved IDs, state transitions and conflict behavior.
- Extend `QueryUnderstandingExecutionServiceTest`:
  - one auxiliary reservation per operation;
  - distinct operation keys produce distinct Q-understanding executions for
    identical content;
  - replay uses the same execution and makes no second provider call;
  - source/revision mismatches conflict;
  - disabled flag and existing fallback/deadline/late-result behavior remain.
- Add transaction-boundary assertions to fake credential and provider clients:
  `TransactionSynchronizationManager.isActualTransactionActive()` is false at
  each external call.

### PostgreSQL persistence and migration

- Extend `QueryUnderstandingExecutionPostgresTest` or add a focused
  `StoryContextOperationPostgresTest` to race concurrent same-key submissions
  and prove exactly one operation reservation, one auxiliary execution and one
  final task.
- Prove distinct operation keys with identical `submissionDigest` persist two
  independent Story Context tasks.
- Migrate a V99 database fixture containing historical Story Context and
  another AiTask type:
  - original IDs, snapshots, digests, statuses and result reads are unchanged;
  - historical idempotency identity is preserved/backfilled where present;
  - non-Story-Context digest uniqueness still rejects duplicates;
  - Story Context same-content operations are no longer rejected by content
    uniqueness.

### Transport integration

- Add an integration test that invokes the actual registered MCP
  `devlog_story_agent` adapter over its Core HTTP client against the Core
  application and PostgreSQL, with the AI Engine/credential clients simulated.
  Verify authorized scope, revision, operation key, Query Understanding and
  final AiTask identities end-to-end.
- Run the equivalent request matrix through `DevLogStoryAgentController`.
- Verify:
  1. a new MCP question enters canonical Query Understanding when enabled;
  2. same operation replay returns same IDs and adds zero calls;
  3. same content under a different key creates a second Q-understanding
     execution and AiTask;
  4. incompatible same-key request conflicts before provider work;
  5. concurrent same-key requests create one operation;
  6. historical result reads and existing follow-ups cause no new initial
     generation and remain available;
  7. AI Engine callbacks preserve immutable snapshot/grounding behavior;
  8. lexical fallback and Story 0264 deadline behavior remain unchanged;
  9. no repository ingestion, indexing, embedding or checkpoint write is added.

### Commands proposed

Run focused validation first:

```bash
./backend/mvnw -pl backend test -Dtest=AnalyzeStoryContextUseCaseTest,QueryUnderstandingExecutionServiceTest
./backend/mvnw -pl backend test -Dtest=StoryContextOperationServiceTest,StoryContextOperationPostgresTest
./backend/mvnw -pl mcp-server test -Dtest=DevLogStoryAgentToolTest
```

Run the new cross-module integration test using the repository's established
integration-test profile/command, then the broader backend/module validation:

```bash
./backend/mvnw -pl backend -am verify -B
./backend/mvnw -pl mcp-server test
git diff --check
```

Exact test selectors and integration profile must be verified against the
implementation and repository test configuration. These commands are proposed;
none have been run for Story 0265.

---

## Risks

1. **Operation reserved but process stops before final task creation.**
   A durable reservation could remain pending. Mitigation: persist bounded
   operation state/deadline, expose status, and reconcile only through the
   existing bounded lifecycle; do not automatically repeat an ambiguous
   provider operation.
2. **Duplicate content digests after dropping SCA uniqueness.**
   The pre-0265 app's singular `findBySubmissionDigest` can no longer safely
   read duplicate Story Context digests. Mitigation: replace all SCA singular
   lookup assumptions in the same release; preserve non-SCA unique index; make
   rollback boundary explicit and do not roll back to the old binary after
   duplicate content operations exist.
3. **Operation/task/Q-understanding records diverge.**
   Partial failures could leave one record bound and another absent. Mitigation:
   keep a Core-owned operation state machine with short atomic updates and
   unique operation linkage; test interruption at each persisted boundary.
4. **Concurrent replays race across different Core instances.**
   In-process synchronization is insufficient. Mitigation: database unique key
   and transaction advisory/row lock in PostgreSQL, exercised by concurrent
   integration tests.
5. **Current revision resolution performs repository synchronization.**
   This must not occur inside a long database transaction or change shared
   checkpoints as a side effect of the new operation reservation. Mitigation:
   reuse Core's existing exact revision authority, keep Git/network resolution
   outside DB transactions, and assert no checkpoint/ingestion side effects.
6. **REST callers omit `Idempotency-Key`.**
   Without a caller-stable key, safe replay cannot be guaranteed. Mitigation:
   preserve optional-header compatibility but define keyless calls as new
   independent operations and do not retry them automatically; document that
   callers needing replay safety must supply the same key.
7. **Final AI Engine dispatch currently occurs inside a transaction.**
   Moving it outside can expose the persisted task before dispatch and create
   ambiguous outcomes. Mitigation: commit task/snapshot/operation state first,
   use existing durable AiTask lifecycle and bounded diagnostics, and ensure
   replay never blindly redispatches.
8. **Credential binding or operation scope is weakened during convergence.**
   Mitigation: preserve current authenticated principal, project/delegation
   scope and separate auxiliary/final credential authorization; assert
   authorization happens before any consumption in both transport tests.
9. **Historical auxiliary executions cannot all be linked reliably.**
   The existing legacy Q-understanding scope differs from the canonical task
   scope. Mitigation: preserve historical auxiliary rows as-is, backfill only
   relations provable from stored identity, and never infer links or rewrite
   histories.

---

## Validation Checklist

- [ ] One Core-owned orchestration is called by canonical MCP and REST.
- [ ] Authorization and source/revision resolution occur before the operation
      reservation/replay decision.
- [ ] Same operation key and same request return the same operation/task IDs.
- [ ] Same key with incompatible content conflicts before any AI consumption.
- [ ] Different keys with identical content produce separate analyses and
      snapshots.
- [ ] `submissionDigest` remains content-only and is not used to return a
      different operation's result.
- [ ] Query Understanding is reserved once per eligible new operation; replay
      makes no auxiliary call.
- [ ] Query Understanding includes the resolved source and revision.
- [ ] Query Understanding remains disabled by default; lexical fallback,
      timeout, late-result rejection and bounded no-retry behavior are intact.
- [ ] Context, snapshot, task and grounding remain Core-owned and immutable.
- [ ] No transaction is active during Git/repository, credential-binding,
      Query Understanding provider or final AI Engine network calls.
- [ ] Same-key concurrent requests produce one reservation, one auxiliary
      execution and one final task.
- [ ] An abandoned operation is terminalized rather than transparently resumed;
      replay reports its durable state and produces no additional provider call.
- [ ] Expired ownership and concurrent terminalization cannot permit stale
      orchestration writes after a fencing-token change.
- [ ] The operation has a unique durable relation to its Query Understanding
      execution; completed results are reusable only within that operation.
- [ ] Analysis, final AiTask, immutable snapshots and operation linkage commit
      or roll back atomically.
- [ ] Dispatch engagement is persisted before HTTP. An ambiguous dispatch is
      not automatically repeated; an authenticated valid callback may resolve
      the linked task without reviving orchestration.
- [ ] A same-content new key with a prior unknown remote outcome is blocked
      before provider work, reports the prior operation and risk, and proceeds
      only with confirmation bound to that operation and the exact new request.
- [ ] Stale, incompatible, wrong-scope and replayed confirmations do not
      authorize an additional operation or provider call.
- [ ] V100 preserves historical task/result data and other AiTask-type
      uniqueness; SCA content digests may repeat across operations.
- [ ] Historical result reads and follow-up behavior are unchanged and do not
      trigger a new initial generation.
- [ ] MCP-to-Core integration test uses a simulated provider and the actual
      transport adapter.
- [ ] No ingestion, indexing, embedding, checkpoint mutation or budget increase
      is introduced.
- [ ] Story 0264 remains open pending its separate functional acceptance; Epic
      remains open.
- [ ] Documentation is reconciled for the new contract, migration and rollback
      boundary.

---

## Recommendation

**Implementation authorized — controlled-failure amendment approved 2026-11-30**

The human project owner approved this plan's controlled-failure P2 amendment.
This plan does not authorize real providers, operational tasks, migrations,
deployment, or Git integration.

Implementation Plan completed and approved for implementation within Story 0265.

---

## Execution Result — 2026-12-01

The approved implementation and targeted technical validation are complete;
the checklist above is the planned validation matrix, not a claim that every
listed exploratory case was run independently. The following acceptance
evidence was executed:

- The real MCP `DevLogStoryAgentTool` and HTTP client called a live Core HTTP
  server backed by PostgreSQL Testcontainers with Query Understanding enabled.
  Simulated provider counters were 1 auxiliary / 1 final after first operation
  and replay, then 2 / 2 after an identical-content new key and its replay.
- The test verified stable replay IDs, distinct operation/AiTask/Query
  Understanding identities, durable auxiliary association, and separate
  snapshot reads.
- The same-key incompatible request returned HTTP 409 without extra provider
  consumption. A pre-AiTask abandoned reservation replayed through the real MCP
  tool as terminal `INTERRUPTED`, with the operation ID preserved and no AiTask,
  polling, or provider call.
- Targeted Backend and MCP suites ran **106 tests: 104 passed, 2 skipped, 0
  failed**. Backend/MCP test compilation and `git diff --check` passed.
- Migration compatibility was exercised in disposable PostgreSQL from the V99
  baseline through V102. No operational migration has yet run.

The initial cross-module fixture returned HTTP 500 because it configured
`mock / mcp-http-test-v1`, a model absent from the deterministic catalog. The
fixture now uses the catalogued `mock / deterministic-v1`; production
validation and HTTP contracts remain unchanged.

ADR-067 D5 is preserved. The Story is implemented and technically accepted,
but deployment, the single authorized functional observation, and human
operational acceptance remain pending. The Agent Response Reliability Epic and
Story 0264 remain open.

### Maven packaging correction — 2026-12-01

The MCP test module's `DevLogStoryAgentCoreHttpIntegrationTest` imports Backend
classes from its test-scoped `devlog-ai-backend` dependency. The default Spring
Boot repackage goal previously replaced the Backend's main Maven artifact with
an executable archive, placing those classes under `BOOT-INF/classes` and
making them unavailable to the MCP test compiler.

The Backend now keeps its standard JAR as the main Maven artifact and attaches
the executable Spring Boot archive with the `exec` classifier. The Backend
Dockerfile consumes that explicit executable artifact. This preserves the
existing runtime contract while making the standard reactor artifact
class-loadable by MCP tests.

Validation from a clean Maven reactor build using an isolated Maven repository:

- `./backend/mvnw -B -Dmaven.repo.local=<isolated-repository> -pl
  backend,mcp-server -am clean package -DskipTests` succeeded. Backend and MCP
  production sources and all Backend/MCP test sources compiled; test execution
  was skipped only for this packaging command.
- The MCP-focused run selected
  `DevLogStoryAgentCoreHttpIntegrationTest`, `DevLogStoryAgentToolTest`,
  `StoryContextAgentProtocolToolTest`, and `StoryContextAnalysisToolTest`:
  **35 tests passed, 0 failed, 0 errors, 0 skipped**. The real MCP-to-Core
  integration test used isolated PostgreSQL and simulated provider clients.
  Its assertions verified 1 auxiliary / 1 final generation after first
  operation plus replay, 2 / 2 after an identical-content distinct operation
  plus replay, and no additional consumption for conflict or interrupted
  replay.
- The standard Backend JAR contains Backend classes at their normal classpath
  paths; the attached `-exec.jar` contains the Spring Boot launcher and classes
  under `BOOT-INF/classes`.
- `docker build --check -f backend/Dockerfile .` passed without warnings, and
  its explicit `*-exec.jar` copy pattern matches exactly one produced artifact.
- The deployed Backend and database were not rebuilt, restarted, or migrated.
