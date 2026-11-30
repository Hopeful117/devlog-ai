# Story 0265 — Repository Analysis

## Stage and authority

**Repository Analysis approved by the human project owner — 2026-11-30.**

This analysis is limited to Story Context Agent MCP/REST submission, Core
orchestration, request identity, Query Understanding reservation, credential
binding, persistence constraints, and directly related tests. No implementation
or provider execution was performed.

## Repository state

- Repository: `devlog-ai`
- Branch: `claude/devlog-responses-reliability-9ea9a2`
- HEAD: `4d69b083f43c59cb11d2e2ac8ae16703dfd920ca`
- Initial worktree was clean. The only current worktree change is this Story
  0265 directory.
- Story 0265 is registered in DevLog as
  `1f878402-38f8-4b52-944e-864c3c5a1757`, status `REGISTERED`, number 265.
- DevLog `list_project_stories` and the repository both showed 0264 as the
  latest Story before registration. Story 0265 is linked to the existing
  `agent-response-reliability` Epic; no Epic or Story 0264 state was changed.

## Context limitations

- The workspace mapping in `TOOLS.md` identifies `projectSlug: devlog-ai`, but
  does not provide the exact base URL/project UUID mapping required by the
  local lifecycle script. Registration was therefore performed with the
  official `register_engineering_story` MCP tool.
- The user explicitly prohibited an active preflight and operational AiTask /
  provider work. Accordingly, no `devlog_story_agent` context preflight was
  invoked. This Repository Analysis relies on the current repository, its
  accepted ADRs and Stories, and the preceding explicitly reported defect
  evidence. It does not rely on a new generated DevLog synthesis.
- Obsidian was not consulted; the repository contains directly applicable
  accepted architecture decisions and implementation evidence.

## Confirmed execution paths

### Canonical MCP tool path today

`mcp-server/.../DevLogStoryAgentTool.execute` is the MCP tool named
`devlog_story_agent`. It requires the caller's `idempotencyKey`, builds the
Story Context request, and forwards it through
`DevlogProjectContextClient.submitStoryContextAgentTask` to
`POST /story-context-agent/projects/{projectSlug}/tasks`. Its bounded
submission resume sends the same request with the same key; this is transport
replay, not an explicit new business analysis.

`StoryContextAgentProtocolController.submit` resolves the authenticated
principal and invokes `AnalyzeStoryContextUseCase.execute(...)`. That use case
checks idempotency/reuse and returns an existing task before it prepares
context. It has no call to `DevLogStoryAgentService` or
`QueryUnderstandingExecutionService`. Thus the MCP tool that produced the
historical result bypasses Query Understanding orchestration.

### Separate REST/legacy service path

`DevLogStoryAgentController` (`POST /api/v1/projects/{projectSlug}/story-agent`)
calls `DevLogStoryAgentService.execute(...)`. That service:

1. prepares Core-owned context first;
2. if wired/enabled, calculates Query Understanding request identity and calls
   `QueryUnderstandingExecutionService`;
3. may prepare context again with returned query terms; and
4. calls `AnalyzeStoryContextUseCase.executePrepared(...)` for final submission.

The final task lookup can still reuse an old `AiTask` by `submissionDigest`
after the auxiliary Query Understanding call. This is the demonstrated
auxiliary-consumption/final-reuse hazard. The service is marked as a separate
legacy REST path; it is not the MCP tool's orchestration.

The additional `StoryContextAgentProtocolTool.submitTask` uses the Core
asynchronous task endpoint but does not carry a user question or revision in
its contract and currently passes a null idempotency key. It is not a suitable
substitute for the high-level `devlog_story_agent` workflow.

## Identity and reuse findings

### Three identities are currently collapsed or incomplete

- MCP transport identity is the caller-provided `Idempotency-Key`. The MCP
  adapter preserves it when it performs its bounded uncertain-submission
  resumption.
- `AnalyzeStoryContextUseCase.submissionIdentity(...)` computes a
  `submissionDigest` from project, Story, intent, question, files and guidance;
  a pinned revision is included when present. It separately hashes and scopes
  the idempotency key by operation/project/principal/delegation identity.
- The current flow has no first-class identity for a user-intended *new
  logical analysis operation* that is distinct from both the above.

### Core behavior

Before context preparation, `AnalyzeStoryContextUseCase.existingSubmission`
acquires a PostgreSQL transaction advisory lock, looks up the scoped key, and
rejects a matching key bound to a different digest. If there is no key match,
it unconditionally looks up an equivalent `submissionDigest` and returns that
task unless the task is retired. The test
`equivalentRequestWithNewIdempotencyKeyReusesSubmissionDigest` asserts this
behavior directly.

Therefore:

- same key + same request is transport/business replay and returns the same
  task;
- same key + different request conflicts;
- a *different* key + equivalent request is also currently treated as reuse,
  even though it represents a new caller submission;
- `submissionDigest` is consequently functioning both as request-content
  identity and as a global deduplication identity, not merely as a snapshot
  digest.

This correctly protects retries from duplicate final generation, but currently
prevents intentional reanalysis. It also means the replay/reuse decision in the
canonical MCP path is made before context preparation and Query Understanding.

### Database scope and consumers

`V53__add_story_context_callback_digest.sql` creates the partial unique index
`uk_ai_task_sca_submission_digest` on `ai_tasks(submission_digest)` for every
non-null value. The field is on the shared `AiTask` entity/table, so the
constraint is physically global rather than scoped by `task_type`.

The targeted repository search found active production reads/writes of
`submissionDigest` only in `AnalyzeStoryContextUseCase` and
`StoryContextSubmissionService`, which implement Story Context Agent
submission. Existing unit tests for those paths cover equivalent reuse,
conflicting keys, and retiring failed/timed-out tasks. No other current
production AiTask consumer of this digest was found. The index must nevertheless
be treated as global until schema/data evidence establishes otherwise; dropping
it outright would remove the database backstop and would not be a safe
compatibility strategy.

### Query Understanding identity and reservation

`DevLogStoryAgentService` creates a Query Understanding `requestDigest` from
project, Story, intent, files and question, but currently omits pinned revision.
Its idempotency scope includes operation, project and principal. This identity
must be reconciled with the final operation identity and the exact resolved
source/revision before it can support explicit reanalysis safely.

`QueryUnderstandingReservationService.reserve` locks by the idempotency-key
hash (or request digest when no key exists) and reuses an existing execution;
the database has a unique key/scope constraint. `QueryUnderstandingExecution`
persists source, resolved revision, question, request digest, status, result,
and deadline. `QueryUnderstandingExecutionService` authorizes auxiliary
execution, claims a single RESERVED execution, performs the network call after
the claim transaction has returned, and persists completion/fallback/timeout
through separate service transactions. Its feature flag defaults to disabled.

Those are useful mechanisms to preserve, but the high-level MCP path does not
reach them. In addition, the high-level REST service reaches them before the
final AiTask equivalent-reuse decision, so it can spend auxiliary work and then
return an old final task.

## Transaction and authorization boundaries

- Protocol REST submission resolves the principal before invoking Core. The
  Core use case performs project authorization before its idempotency lookup
  and before context construction.
- The REST high-level service requires an authenticated principal and Query
  Understanding issues an auxiliary credential binding through the existing
  authorization service. The final submission uses Core-owned binding logic.
- `AnalyzeStoryContextUseCase.execute(...)` is annotated `@Transactional` and
  currently encloses context preparation, submission identity lookup and the
  call into submission. `StoryContextSubmissionService.submit(...)` is also
  `@Transactional`; in its dispatch path it registers the binding and calls
  `aiEngineClient.submit(prompt)` before the transactional method returns.
  Consequently, the current final AI Engine network submission can occur while
  a database transaction is open. The new orchestration must explicitly define
  short persistence/claim transactions around external calls, rather than
  assuming the Query Understanding claim pattern alone satisfies the
  no-transaction-during-network requirement.
- Preserve existing principal/project/source authorization, credential
  binding ownership and exact-revision validation. The operation identity must
  not act as an authorization token or broaden the current scope.

## Existing tests and important coverage gap

Relevant current tests include:

- `AnalyzeStoryContextUseCaseTest`:
  conflicting key is rejected before context construction;
  equivalent request under a new key reuses `submissionDigest`;
  failed/timed-out or expired-binding tasks are retired.
- `QueryUnderstandingExecutionServiceTest` and
  `QueryUnderstandingExecutionPostgresTest`: reservation lifecycle,
  authorization, service behavior and database constraints.
- `DevLogStoryAgentToolTest`: high-level MCP request forwarding and bounded
  same-key resumption.
- `StoryContextAgentProtocolToolTest`: asynchronous MCP adapter behavior.
- `StoryContextCoreIntegrationTest`: Core context/task/callback integration.

The inspected MCP tests mock the Core client, and the Query Understanding tests
exercise the service or persistence layer. The inspected tests do not establish
an end-to-end `devlog_story_agent` MCP request traversing Core Query
Understanding orchestration with a simulated provider. This supports the
Story's explicit requirement for a real MCP-to-Core integration path.

## Governing architecture and ADR assessment

### Decisions directly supporting the requested correction

- **ADR-067 D1/D2:** Core owns capability, authorization and invariants; Python
  owns probabilistic execution; MCP and REST are thin adapters over one Java
  application capability. The divergent paths are inconsistent with the
  accepted architecture; convergence itself does not require a new architectural
  direction.
- **ADR-067 D3, ADR-069:** Core alone constructs and authorizes canonical
  context; projections must not broaden it. The proposed orchestration must
  retain this boundary.
- **ADR-067 D5:** each successful execution creates an immutable,
  non-trusted snapshot; later execution uses freshly constructed context;
  prior analyses are not implicitly trusted context. It further says future
  cross-run comparison, reuse, or conversational memory requires explicit
  architecture authorization.
- **ADR-067 D6/D7 and ADR-006:** generated output is not trusted knowledge;
  Story Context Agent does not create formal proposals in V1; grounding and
  human validation remain separate from execution/reanalysis.
- **ADR-081 and Story 0214:** idempotency keys protect a business operation's
  replay, remain stable for permitted retry, and conflict when reused with
  incompatible input. A local MCP `operationId` is not a durable substitute.
- **Story 0264:** Query Understanding remains optional/disabled by default,
  bounded, credential-authorized, auxiliary and non-evidence; lexical fallback,
  deadlines and no autonomous generation retry remain in force.

### Human architecture resolution — 2026-11-30

The human project owner approved this Repository Analysis and resolved the
identified ADR-067 D5 question as follows:

- Preserve ADR-067 D5 exactly; do not authorize automatic reuse of an analysis
  across distinct operations.
- Do not add a `REUSE_EQUIVALENT` / `NEW_ANALYSIS` policy.
- A new operation with identical question/content creates a new analysis.
- A replay of the same stable operation key and compatible request returns the
  same execution/task; reuse of that key with incompatible input conflicts.
- Historical result consultation is read-only and causes no generation.
- Preserve existing follow-up semantics.
- `submissionDigest` identifies content only; it must not force cross-operation
  reuse or uniqueness.

This decision is compatible with D5: each distinct operation constructs a fresh
Core context and produces its own immutable, non-trusted snapshot; an exact
operation replay returns the original execution rather than creating a later
execution. Existing historical results remain queryable but are not injected
into new context.

**ADR outcome:** no ADR amendment or new ADR is required. The human decision
selects the D5-compatible semantics and does not change the accepted
architecture. This is recorded in the canonical Story 0265 artifact.

## Design implications and risk inventory

1. There must be a pre-provider Core decision after authorization and
   source/revision resolution: return the same operation on a compatible
   replay, reject an incompatible replay, or reserve a new operation. The
   decision must precede Query Understanding.
2. Transient transport request identity, stable operation idempotency key and
   content digest need distinct persisted meanings and conflict rules. A new
   operation key is caller-authorized and stable across retries; it must not be
   hidden in question/guidance or generated on each retry.
3. A Query Understanding reservation and final AiTask must be bound to the same
   logical operation identity and request compatibility checks. A distinct
   operation with identical content must receive its own auxiliary execution
   when eligible and its own final task.
4. The global unique digest index on `ai_tasks` conflicts with multiple
   immutable tasks for identical content. A targeted migration must preserve
   historical rows and other AiTask-type invariants while moving
   Story Context operation uniqueness to a stable operation identity.
5. To preserve replay/concurrency guarantees, reservation and task creation
   need database-level serialization/uniqueness. Provider calls must remain
   outside transactions, including final AI Engine dispatch and auxiliary
   provider calls.
6. The current Q-understanding request digest omits pinned revision. The chosen
   identity needs resolved source and revision, not just request text, so
   different corpus revisions cannot accidentally share auxiliary results.
7. Both HTTP entry points should become thin adapters to one application
   orchestration. Do not have controllers invoke Query Understanding directly
   or duplicate Core logic in MCP.

## Candidate affected files and surfaces

This is a discovery inventory; the final list belongs in the approved
Implementation Plan after the ADR question is resolved.

- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/controller/StoryContextAgentProtocolController.java`
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/controller/DevLogStoryAgentController.java`
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/AnalyzeStoryContextUseCase.java`
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/DevLogStoryAgentService.java`
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/DevLogStoryAgentRequest.java`
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextPreparationService.java`
- `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextSubmissionService.java`
- `backend/src/main/java/com/hopeful117/devlogai/queryunderstanding/service/QueryUnderstandingExecutionService.java`
- `backend/src/main/java/com/hopeful117/devlogai/queryunderstanding/service/QueryUnderstandingReservationService.java`
- Query Understanding and AiTask repository/entity mappings as determined by the approved persistence design.
- `backend/src/main/resources/db/migration/` — additive migration only if required by the chosen operation identity and uniqueness strategy.
- Backend tests:
  `AnalyzeStoryContextUseCaseTest`,
  `StoryContextCoreIntegrationTest`,
  Query Understanding service/PostgreSQL tests, and a new or extended MCP-to-Core integration test using a simulated provider.
- `mcp-server/src/main/java/hopefull117/devlogai_mcp/mcp_server/tool/DevLogStoryAgentTool.java`
- `mcp-server/src/main/java/hopefull117/devlogai_mcp/mcp_server/client/DevlogProjectContextClient.java`
- MCP tests for the high-level tool and its request contract.
- `devlog-contracts` only if a shared public MCP/REST request or response contract must change; repository analysis has not established that a shared contract type is necessary.

## Repository Analysis conclusion

The two reported defects are confirmed in the current repository. MCP and REST
currently enter different Core paths; only the separate high-level service
invokes Query Understanding. Core's content digest lookup returns an equivalent
existing task even with a different idempotency key. The global unique digest
index and Core's transaction boundary require deliberate compatibility and
concurrency design.

**Planning authorization:** the human has approved this Repository Analysis
and resolved the D5 question. Proceed to the Implementation Plan under the
recorded no-cross-operation-reuse semantics. Plan approval remains a separate
human gate before implementation.
