# Implementation Plan — Story 0284 Targeted Agent Investigation

## Status

**APPROVED FOR PROVIDER-FREE IMPLEMENTATION — HUMAN AUTHORIZATION GRANTED.**

Approved implementation baseline revision:
`1c23cb12b02d8c22f11b34934af7ec494da403c9`.

The human approved the reconciled Story, Repository Analysis, D1–D8,
AC-1–AC-19, and implementation scope. Implementation is authorized only
provider-free in the isolated worktree. This plan does not authorize provider
or embedding calls, production activation, live evaluation, configuration or
budget changes, Git integration, or Story completion.

DevLog Story UUID `a40d42f0-91cd-44a1-bc3b-9026cb87a7aa` is `IN_PROGRESS`
with base commit `1c23cb12b02d8c22f11b34934af7ec494da403c9` (canonical
read-back confirmed).

## Objective

Demonstrate that selective use of the existing bounded investigation path can
obtain a specific missing, authorized evidence item and make a previously
unsupported answer supportable, without disrupting directly resolvable
one-shot requests or exceeding existing ceilings.

## Governing Constraints

- Java/Core remains authoritative for eligibility policy, scope, source and
  revision identity, authorization, action execution, limits, provenance,
  grounding, persistence, and final acceptance.
- AI Engine may propose an evidence need/action and interpret results. Its
  semantic sufficiency judgment does not authorize actions or evidence.
- Preserve the immutable initial context/projection snapshot; persist
  incremental action results only in the existing task-owned investigation
  state.
- Add the approved, additive `story-context-agent-protocol/v3` and
  `story-context-investigation-trace/v2`; reuse
  `SEARCH_EVIDENCE` and `READ_EVIDENCE_RANGE`. No new capability or retrieval
  architecture.
- Preserve all existing action and investigation ceilings. Do not equate
  authorized ceilings with observed consumption or estimates.
- Preserve one-shot behavior and its default routing. No default
  multi-turn activation.
- No provider, embedding, web, ingestion, reindexing, or live campaign.
- Preserve Story 0282 `COMPLETED`, AC-9 `PARTIALLY_DEMONSTRATED`, Story 0283
  `COMPLETED`, Story 0280 `INCONCLUSIVE`, and Epic closure criteria.
- No new ADR is required while implementation remains within accepted ADRs.
  Re-open architecture review if approved
  scope requires a new persistent policy contract, budget dimension/ceiling,
  broader discovery, or trust/grounding change.

## Approved Work Plan

### 1. Freeze the evaluation contract

- **Frozen independent fixture:** a disposable pinned Git repository contains
  `src/main/java/fixture/cache/CacheRefreshPolicy.java` with
  `public static final int MAX_STALE_SECONDS = 45;`. The question is “How many
  seconds may a cached response remain stale before proactive refresh?” The
  initial candidate set/projection excludes this path and has no supporting
  fact; the frozen oracle is that the maximum is 45 seconds. Search is expected
  to discover the exact file; a bounded read is expected to return the
  declaration with canonical source, pinned revision and locator. The test
  oracle only changes from unsupported to supportable when that content and
  grounding reach the final validator. Reference presence alone is not a pass.
  Fixture, question, initial omission, oracle, and locator are frozen before
  behavior changes and are not tuned from historical Q5/Q8 cases.
- Freeze a contrasting directly answerable case, a co-present-facts/no-causal-
  relation negative, unavailable/out-of-scope and wrong-revision negatives,
  forged-reference negative, no-progress stop, and exact action replay with a
  different actionId. Include both SEARCH_EVIDENCE and READ_EVIDENCE_RANGE.
- Capture baseline one-shot route, initial candidate/projection, diagnostics,
  snapshot digests, serialized mock-request bytes, and per-generation and
  cumulative values at the available boundaries.
- Baseline Core hard ceilings at the pinned revision: steps 100; retrieval
  calls 100; evidence items 1,000; bytes 10,000,000; estimated tokens
  2,000,000; elapsed 600,000 ms; provider output 100,000 tokens. Capability
  limits remain search 20 results and read 1 result, with existing byte/token
  caps. Frozen AC fixture budget: steps 2; retrieval calls 2; evidence items
  10; bytes 64,000; estimated tokens 8,000; elapsed 60,000 ms; provider output
  4,000. Effective per-call `maxOutputTokens` is capped at 512, below existing
  4,096-token prompt-test input. Existing Story 0184 baseline input remains
  separately fixed at steps 2, retrieval calls 2, evidence items 4, bytes
  4,000, estimated tokens 1,000, elapsed 10,000 ms, provider output 1,000,
  per-call output 1,000. All before/after Core hard ceilings and these fixture
  ceilings must be identical; no test may raise a ceiling to make a case pass.
- Baseline run before behavioral edits: Python investigation + Story 0184
  behavioral tests, 24 passed (`uv run --locked --extra dev python -m pytest
  -q tests/test_story_context_investigation.py
  tests/test_story0184_bounded_behavioral_baseline.py`). Java Core investigation
  action + callback tests, 15 passed
  (`./backend/mvnw -pl backend test
  -Dtest=StoryContextInvestigationActionServiceTest,StoryContextAgentCallbackFacadeTest`).
  No provider or embedding call was made.

### 2. Implement the approved hybrid trigger and versioned protocol

- Preserve historical one-shot behavior when opt-in is absent/false.
- With task-scoped opt-in and Core eligibility, allow the first generation to
  return complete FINAL or targeted ACTION; do not add a classification turn.
- Loss diagnostics may identify known loss/impossibility/ineligibility, but
  their absence is not a veto on an otherwise eligible authorized task.
- Core alone validates eligibility and each action against task, project,
  pinned revision, authorized prefixes, capabilities, and current budgets.
- Implement v3/v2 additively and explicitly selected by Core for opted-in
  execution. Preserve historical v2 validation/behavior; do not migrate or
  rewrite old snapshots/traces. Never fabricate PLAN as an initial event.

### 3. Reuse the current investigation execution path

- Route opted-in eligible requests through v3 orchestration.
- Require the AI proposal to identify the missing fact/relationship and
  bounded target/query/purpose.
- Execute only existing search/read action contracts through Core validation.
- Preserve results across turns, deduplicate by existing canonical identity
  and action idempotency, and avoid re-adding equivalent content.
- Preserve exact source/revision, path, locator, provenance, trust, and
  grounding; fail closed on missing/mismatched authorization.
- Finalize when evidence is sufficient, no useful progress occurs, an action
  repeats, evidence is unavailable, or an existing cap is exhausted. Return a
  grounded partial answer when allowed by the existing result contract.

### 4. Account and trace actual work

Extend only existing bounded traces/projections if needed. Report separately:

- logical provider generations, including corrective generations;
- transport attempts/retries only where observed by the existing client;
- Core search and read actions and their outcomes;
- authorized maximum and observed usage for output tokens, action bytes,
  estimated retrieval tokens, elapsed phases, steps and evidence items.

Missing or uncertain values must be represented as unknown/incomplete rather
than zero. Do not add a counter that cannot be sourced reliably.

### 5. Validate provider-free and preserve compatibility

- Focused unit tests for trigger outcomes, action selection, deduplication,
  sufficiency/no-progress termination, and accounting.
- Core integration tests for exact scope/revision, persisted evidence,
  grounding, and immutable initial snapshot.
- AI Engine tests for protocol transitions, retention, no redundant action,
  and final partial/abstaining output.
- Independent provider-free fixture proves an answer becomes supportable only
  after the targeted evidence is delivered and grounded.
- Re-run existing one-shot, Story 0282 delivery, Story 0283 discovery, and
  investigation contract regressions.
- Confirm zero external provider/network calls and unchanged ceilings.

### 6. Versioned protocol selection and historical compatibility

- Add explicit, Core-authorized selection of `story-context-agent-protocol/v3`
  for opted-in task executions. Absence of opt-in selects the historical
  one-shot route; it must never implicitly select v3.
- Implement `story-context-investigation-trace/v2` for new v3 executions,
  where the initial protocol event is the actual first FINAL or ACTION (or
  PLAN only if that decision is actually emitted).
- Preserve v2 decision/trace validation and behavior for historical/current
  v2 executions. Do not migrate old snapshots or rewrite historical traces.
- Validate selected protocol against task initialization, authorization,
  callback correlation, and permitted action set in Core.

## Acceptance-Criteria Traceability

| Story criterion | Planned evidence |
|---|---|
| AC-1 direct answer, no investigation | Routing test proves zero action and unchanged one-shot contract |
| AC-2 additional evidence obtained and useful | Held-out fixture changes answer from unsupported to grounded |
| AC-3 Story 0283 discovery reuse | Candidate absent initially is found by bounded question-driven search |
| AC-4 targeted read integrity | Pinned locator/range and provenance integration assertions |
| AC-5 context retention/no duplication | Initial snapshot digest unchanged; prior/dynamic ledger retained; duplicate omitted |
| AC-6 stop at sufficient evidence | Trace ends in FINAL without extra action after oracle evidence arrives |
| AC-7 deterministic no-progress/budget stop | Empty, unavailable, repeated, and exhausted fixture outcomes |
| AC-8 authorization/revision/grounding | Negative Core tests; no HEAD fallback; final claim references authorized action result |
| AC-9 no invented causal relation | Negative fixture with co-presence but no explicit relation |
| AC-10 explicit accounting | Trace assertions distinguish generation/action/read, limits, observed, estimated, and unknown |
| AC-11 compatible contracts | One-shot and existing v2/story regression suites unchanged and passing |
| AC-12 direct, no opt-in | Historical route; zero investigation action |
| AC-13 direct, opt-in | v3 complete FINAL in one generation; zero actions |
| AC-14 unsignaled gap | First v3 generation can propose targeted action without loss diagnostic |
| AC-15 no authorization | No opt-in prevents dispatch/execution |
| AC-16 exact action key | New actionId, same canonical request: prior result, no second effective search |
| AC-17 FINAL reserve | Budget pressure preserves FINAL/correction capacity; insufficient budget stops before action and finalizes available evidence |
| AC-18 serialized-volume measures | Per-generation bytes and cumulative byte sum asserted separately from tokens |
| AC-19 permission/snapshot | No scope growth or initial snapshot mutation |

## Approved Decisions — No Further Approval Gate

The human has approved D1–D8, additive v3 decision protocol/v2 trace,
AC-1–AC-19, the provider-free scope, and implementation authorization. Live
value validation, provider/embedding use, production activation, active
configuration changes, budget changes, Git integration, and Story completion
remain unauthorized.

## Risks / Stop Conditions

- Absence of loss diagnostics is not semantic sufficiency. Use the approved
  opt-in plus AI first-generation semantic need proposal, with Core authority
  over eligibility and execution.
- Full prior evidence is currently included in subsequent prompts. If
  deduplication cannot reduce retransmission without losing model-visible
  evidence, preserve correctness and report the limitation; do not replace
  content with hashes as an optimization.
- Any need to change existing budgets, retrieval/ranking, S4, Query
  Understanding, default routing, accepted ADRs, or Epic closure criteria is
  outside this plan and requires separate approval.
- Provider-free success demonstrates contract and fixture behavior only, not
  live model use or general product value.

## Final Design Decisions — Plan Reconciliation

This addendum supersedes conflicting assumptions above and records accepted
D1–D8. Implementation is authorized within the provider-free scope; protocol
contracts remain unchanged until the v3/v2 additions are implemented.

### Trigger and protocol work

- Preserve one-shot by default. Per-task `guidance.investigation.enabled=true`
  authorizes potential investigation, not mandatory action; absent/false opt-in
  makes investigation unavailable to the AI. Reuse existing budget and
  `allowedPathPrefixes`; Core derives project/revision and enforces the scope
  for every action. No persistent permission or per-action human approval.
- Core deterministically checks task eligibility, scope, revision, capabilities
  and budget. Loss diagnostics may identify known loss/impossibility/
  ineligibility; absence of loss diagnostics must not alone block an otherwise
  authorized investigation.
- First AI generation on the authorized investigation path returns either
  complete FINAL or a targeted ACTION. No separate classification generation.
  Existing PLAN-first v2 semantics do not support this end-to-end: runtime
  rejects initial FINAL/ACTION, `requiredEvidence` currently requires an
  action result, and trace v1 requires PLAN first. The minimum technical scope
  is to revise state-machine/prompt handling, validate zero-action FINAL
  against initial authorized grounding, and persist truthful first-decision
  trace semantics.
- Implement the approved `story-context-agent-protocol/v3` and
  `story-context-investigation-trace/v2` as additive contracts. Preserve v2
  PLAN-first behavior and historical trace validation; do not migrate prior
  task snapshots/traces. Core must explicitly authorize protocol selection.
- Logical generations: one-shot normally one; opted-in direct FINAL one;
  investigation with N actions normally N+1, plus corrective generations.
  Provider retries, OAuth refreshes, and Core callback attempts are separately
  counted network events, not generations.

### Final capacity reserve

Derive the per-generation output allowance `L` from the existing Core-
authorized `maxOutputTokens`, capped by the active engine policy. Derive
`R_FINAL` as one FINAL-generation allowance plus the existing permitted
single corrective generation for FINAL validation failure, each bounded by
`L` and the reserve bounded by the existing cumulative
`maximumProviderOutputTokens`. This follows existing retry policy and
introduces no ratio, configuration, or larger budget. Provider-incomplete
output remains terminal and is not retried.

Before a non-final generation/action, permit it only if its allowance can be
capped to the remaining cumulative output tokens minus `R_FINAL` while
respecting the existing 256-token generation minimum. Count all observed
output, including invalid and corrective generations. Pre-FINAL corrective
generations use only capacity above the reserve; FINAL and its already-
permitted corrective retry use the reserve. If usage becomes unknown, stop.
If the task budget cannot accommodate the existing minimum non-final
generation plus the reserve, stop
before actions with a bounded insufficient-budget result. A reserve is
capacity only; it cannot guarantee provider success or a valid answer.

For elapsed time, derive finalization headroom only from reliable existing
effective provider-call timeout, task, and callback deadline policies,
including already-configured retry limits where applicable. Do not dispatch
more actions unless remaining time leaves that headroom. If the bound is
unknown, stop additional actions; do not invent a time ratio or extend the
task deadline. The existing cumulative elapsed ceiling is unchanged.

### Canonical action and evidence identity

In the existing task-owned action ledger, compute a deterministic canonical
action key excluding `actionId`. Include protocol version, task/execution,
project, pinned revision, authorized-prefix set, capability kind and every
execution-affecting field:

- search: exact query string, path prefix, result limit, byte limit, token
  limit;
- read: exact path, start/end line, result/byte/token limits.

Exclude purpose text and volatile provider-accounting fields. Canonical
serialization must be stable. Do not equate differently phrased queries
semantically. Same-key/new-actionId requests return the persisted prior
outcome without a second Core execution; same actionId with changed request
remains a conflict.

Deduplicate evidence separately by canonical reference, source/revision, and
locator, using content identity as a consistency check. Preserve distinct
locators and full useful content. The immutable initial snapshot is unchanged;
dynamic results remain task-owned.

### Volume and usage accounting

At each generation, measure serialized request/evidence bytes at the existing
request boundary where reliable; cumulative serialized volume is the sum of
per-generation volume. Do not infer transmission reduction from local
deduplication and do not replace evidence with digests. Keep provider-reported
input/output tokens, estimated input tokens, and unknown values distinct.

Count logical generations/corrections, provider HTTP attempts/retries, OAuth
refresh attempts, Core callback attempts, logical search/read requests, and
actual Core executions separately. Include idempotent callbacks/actions as
attempt observations but not as duplicate logical executions. Reuse existing
provider/evaluation instrumentation; do not change retry policies. If
production persistence does not expose a counter, mark it unknown rather than
zero.

The independent held-out fixture remains mandatory. All validation is
provider-free; no budget, retry, ranking, S4, Query Understanding or default
activation changes are included.

### ADR and remaining approval gates

No new ADR is required if implementation stays within ADR-006, 063, 067, 068,
069, 079, 085, and 086: trust; deterministic Core retrieval and authorization;
Core/Python responsibilities; typed grounding; immutable context boundary;
layered budgets; and bounded discovery. Protocol versioning is explicitly
approved contract evolution, not by itself a responsibility change. If
implementation changes the authorization's persistence/scope, expands
permissions, changes Core/Python authority, weakens grounding, or changes
budget/retry policy, stop for architecture review and determine whether an ADR
is required.

Implementation must preserve the following accepted decisions:

1. Additive v3 decision protocol / v2 investigation trace; preserve legacy
   behavior and do not migrate snapshots/traces.
2. Derive `R_FINAL` from the existing per-call policy and one permitted
   corrective FINAL generation; stop on insufficient capacity or unknown
   usage.
3. Use a reliable existing elapsed-time bound; if unavailable, stop further
   actions.
4. Use the specified canonical exact-action identity; do not infer semantic
   equivalence.
5. Reuse observable volume/provider/OAuth/callback metrics; unavailable
   measurements remain unknown.
