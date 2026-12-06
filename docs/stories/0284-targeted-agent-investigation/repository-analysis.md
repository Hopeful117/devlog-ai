# Repository Analysis — Story 0284 Targeted Agent Investigation

## Status and Scope

**APPROVED FOR IMPLEMENTATION — HUMAN AUTHORIZATION GRANTED.** Analysis is
pinned to `1c23cb12b02d8c22f11b34934af7ec494da403c9`. This is a targeted
inspection of the existing investigation path, not a general repository
audit.

Story 0284 was confirmed absent during the canonical pre-registration lookup.
Its registration and IN_PROGRESS transition are authorized through DevLog's
canonical interfaces. No generative Story Agent was invoked.

Canonical UUID `a40d42f0-91cd-44a1-bc3b-9026cb87a7aa` is now registered and
the canonical read-back confirms `IN_PROGRESS` at base commit
`1c23cb12b02d8c22f11b34934af7ec494da403c9`.

### Design preflight record

The user authorized a documentary preflight for the design phase. Sources
consulted: the bounded analyst architecture investigation; Epic roadmap;
ADRs 006, 063, 067, 069, 079, 085, 086; Stories 0184, 0231, 0244, 0257, 0258,
0282, 0283 and the relevant implementation reports; plus targeted source
inspection at the pinned revision. No generative Story Agent was invoked.

### Implementation preflight exception

The owner separately authorized a documentary preflight for Story 0284
implementation only, using the accepted design, applicable ADRs, bounded
investigation work, reports 0282/0283, and pinned source. No generative Story
Agent was invoked. The non-generative DevLog context lookup at the pinned
revision returned stale/truncated context, zero selected evidence, and a
freshness mismatch; it is not treated as authoritative. Repository source and
accepted design/ADRs remain the evidence. This exception is not general
project policy.

## Executive Assessment

The repository already has most execution primitives for bounded investigation.
The gap is the policy/protocol seam for **whether** to enter that loop and how
to prove that it adds useful evidence without reconstructing or resending the
full context. The approved increment reuses the loop and Core capabilities,
uses task-scoped opt-in plus deterministic Core eligibility and first-turn AI
semantic assessment, adds the approved additive protocol/trace versions, and
proves incremental utility provider-free.

The Epic roadmap at this revision explicitly says multi-turn use must be decided
by a separate Story and authorization after measuring residual losses and costs;
activation is out of scope. Story 0284 therefore must not imply activation or
change the roadmap's non-activation guard.

## Current Architecture at the Pinned Revision

### PLAN → ACTION → FINAL

`ai-engine/app/services/story_context_analysis_generation_service.py`
implements the opt-in investigation execution:

- begins with a PLAN decision;
- executes typed search/read actions sequentially through Core;
- carries full validated action-result evidence into subsequent prompts;
- transitions to FINAL when the step/action budget is reached or no action can
  fit, where policy permits;
- rejects repeated rejected locators and asks for a fresh proposal only for
  specific recoverable locator/scope/capability-limit feedback;
- uses corrective retry only for validation failures, with each generation
  counted against the cumulative output-token allowance.

`story_context_investigation.py` defines versioned typed proposals and stop
reasons. The AI Engine is probabilistic: PLAN/ACTION/FINAL choices and asserted
semantic sufficiency remain proposals/interpretations, not Core authority.

### Core actions and authority

`InvestigationCapabilityActionValidator` checks capability, unique action ID,
project and exact revision, authorized path, per-action ceilings, and cumulative
budgets. The registry permits `SEARCH_EVIDENCE` up to 20 results and
`READ_EVIDENCE_RANGE` one result, each bounded by existing byte/token limits.
`StoryContextInvestigationActionService` serializes task state, validates
protocol/task correlation, handles idempotent duplicate requests, executes via
the Core capability service, updates task-owned state and grounding, and
persists one bounded action record. Source/path/revision authorization and
final reference validation remain Core-controlled.

### Discovery and delivery reuse

- `SEARCH_EVIDENCE` uses Core retrieval and the question-driven repository
  collector. Story 0283 permits bounded nomination of eligible source/test
  candidates and narrowly scoped non-ADR documentation; source, revision, and
  canonical path are established before reads. It changes no ceiling and adds
  no index.
- `READ_EVIDENCE_RANGE` uses the pinned evidence resolver and secure repository
  reader (Story 0257) and returns only a requested bounded range. It fails
  closed on unavailable/mismatched sources, revision, path, or unsupported
  evidence type.
- Story 0282 protects intact, question-targeted evidence units within existing
  composition budgets. Its report explicitly limits results to provider-free
  composition/mock-boundary evidence; it does not demonstrate provider use or
  semantic improvement.

### State, grounding, traceability

Story 0257 keeps the original context/projection snapshot immutable and stores
bounded dynamic results and authorized grounding additions in task-owned
`investigation_state`. Final grounding can resolve only canonical references
backed by a successful persisted Core action. It does not convert dynamic
evidence into trusted project knowledge. Story 0258 exposes a bounded,
authenticated trace projection: Core action facts are derived from persisted
Core state; runtime protocol transitions are separately labeled observations.
It omits raw prompts and full content where references, bounded ranges,
provenance, and digests suffice.

The investigation prompt currently carries the full reasoning projection,
investigation state, and action results on successive generations. This
preserves prior evidence but creates a repeated-payload risk. Any optimization
must preserve required evidence and grounding, and must not silently replace
content with digests when the model needs the content to reason.

## Trigger Analysis

No single deterministic loss signal proves semantic sufficiency for every
engineering question. Core deterministically decides authorization and
eligibility; loss diagnostics may identify known loss, impossibility, or
ineligibility, but their absence alone cannot decide semantic sufficiency:

- answer-relevant evidence already present with no identified loss: prefer the
  one-shot route;
- known selected/targeted evidence omitted or truncated: a concrete gap exists;
- candidate absence or incomplete discovery: bounded search may be useful if
  scope allows;
- contradictory evidence: preserve both; investigate only a specific
  resolution question;
- requested relation absent: search for explicit relation evidence, not infer
  it from co-presence;
- unavailable/out-of-scope/revision-invalid evidence: stop that route and do
  not broaden or substitute current HEAD;
- duplicate/no-new evidence or exhausted bounds: stop and produce partial
  response if supported by prior evidence.

**Approved hybrid model (D1/D2):** requester opt-in authorizes a potential,
task-scoped investigation; Core deterministically evaluates eligibility,
scope, revision, capabilities, and budget; the first AI generation proposes
either a complete FINAL or a targeted ACTION based on semantic need; Core
validates and executes/refuses each action. Loss diagnostics can identify
known loss, impossibility, or ineligibility. Their absence cannot be treated
as semantic sufficiency or as a prohibition on an otherwise authorized,
eligible investigation. There is no separate classification generation.

The opt-in is the existing task-scoped `enabled`, budget, and
`allowedPathPrefixes` envelope. It authorizes the possibility, not mandatory
retrieval. No default activation, persistent permission, scope expansion, or
per-action confirmation is introduced.

## Budgets and Accounting

Existing Core investigation budget dimensions include steps, retrieval calls,
evidence items, bytes, estimated tokens, elapsed milliseconds, and provider
output tokens. Per-action capability bounds are separately enforced and
action limits are clamped to remaining capacity on the AI Engine side. They
must not be raised.

The design/report must distinguish:

| Measure | Meaning and authority |
|---|---|
| Authorized maximum | Core-issued task/action ceiling; not consumption |
| Logical generation | One intended PLAN/ACTION/FINAL/FINAL-correction generation |
| Network attempt | Actual transport request/attempt; only count when transport trace exposes it |
| Search action | Core-authorized `SEARCH_EVIDENCE` request and its persisted outcome |
| Read action | Core-authorized `READ_EVIDENCE_RANGE` request and its persisted outcome |
| Input tokens | Provider-reported if available; otherwise clearly labeled estimate or unknown |
| Output tokens | Observed provider usage where present; unknown usage is not zero and current code fails closed before another generation when cumulative usage cannot be established |
| Duration | Separate provider elapsed, Core action elapsed, and cumulative task elapsed; do not conflate |

Current code exposes provider generation count, elapsed, and output-token
accounting in callbacks/traces, but network retry attempts should be claimed
only if independently observable. Core action count and logical step count are
not interchangeable. Aggregated reports must preserve these distinctions and
include completeness/measurement-certainty status.

## Minimal Scope Recommendation

Reuse current opt-in loop, action registry, action endpoints, evidence resolver,
task-owned persistence, grounding audit, and trace projection. Add the approved
versioned v3 decision protocol and v2 investigation trace additively. Preserve
the existing v2 one-shot/investigation behavior, ceilings, ranking, S4, Query
Understanding, and default routing. Provider-free evaluation must prove that
useful evidence was obtained and used as a newly supportable grounded claim.

No new ADR is required if this remains within accepted ADRs 006, 063,
067, 069, 079, 085, and 086. Any proposal to change defaults, add budget
dimensions/ceilings, create generic persistence, broaden discovery, or alter
trust/grounding must stop for separate architectural review.

## Approved Provider-Free Matrix

| Case | Expected evidence and stop behavior |
|---|---|
| Directly answerable, no opt-in | Historical one-shot path, normally one logical generation; no investigation action |
| Directly answerable, opt-in | v3 returns complete FINAL in one logical generation; zero actions |
| Authorized semantic gap, no loss diagnostic | First generation can propose a targeted action; Core still validates |
| Missing evidence obtained | Initial evidence cannot support a target finding; targeted action obtains a fixture fact; final grounded result can now establish it |
| New 0283 discovery | Independent held-out question finds source/test/scoped doc absent from initial candidates |
| Exact range | Read yields requested intact unit/range with exact pinned source, revision, locator, and provenance |
| Incremental retention and identity | Initial plus dynamic evidence retained; exact action with new ID is not executed twice; initial snapshot immutable; duplicate evidence not re-added |
| Sufficient evidence | No redundant action after needed evidence acquired; transition to FINAL |
| No progress / exhausted | Empty/unavailable/rejected/repeated action or exhausted cap stops deterministically; preserve sufficient FINAL capacity and use available evidence |
| Auth/revision/grounding | No opt-in, cross-scope, incorrect revision, forged reference, or unsupported locator fails closed; only Core-authorized references ground claims |
| Unproven relationship | Co-present facts do not authorize a causal/relational claim |
| Accounting | Logical/corrective generations, provider/OAuth retries, callbacks, requested/authorized/executed actions, outcomes, tokens, serialized bytes and phase durations are distinct; unavailable values unknown |
| Compatibility | Historical one-shot and v2 decision/trace contracts/regressions pass without migration or changed ceilings |

At least one scenario must use an independently designed corpus/question, not
historical Q5/Q8 examples. The value oracle should assert a fact absent from
initial evidence but present in the pinned authorized source, and verify that
the investigation makes that answer newly supportable while keeping the full
grounding chain.

## Risks and Unknowns

- Existing loss diagnostics describe delivery stages, not semantic sufficiency.
- Current prompt construction resends full prior results; duplicate avoidance
  must not impair access to evidence content needed for reasoning.
- The task state may currently have no deterministic “eligible” bit/entry
  contract; whether to add one or use caller opt-in is unresolved.
- Existing one-shot and multi-turn routing may have a separate admission
  boundary; exact integration point requires plan-stage source mapping.
- Provider-free structural evidence cannot prove live model use or general
  answer quality. Story 0282's AC-9 remains `PARTIALLY_DEMONSTRATED`; Story
  0280 remains `INCONCLUSIVE`.
- Action retries, transport retries, and logical generations may not be
  represented with equal observability. Do not equate missing counters with
  zero attempts.

## Preserved Historical State

No historical artifacts or lifecycle records were changed. Preserve Story
0282 `COMPLETED`, its AC-9 `PARTIALLY_DEMONSTRATED`, Story 0283 `COMPLETED`,
and Story 0280 `INCONCLUSIVE`. The Epic closure criteria were not changed.

## Sources Inspected

- Epic: `docs/epics/agent-response-reliability/epic.md`.
- Architecture: `docs/investigations/story-context-agent-to-bounded-analyst-and-retrieval-strategy.md`.
- Decisions: ADR-006, ADR-063, ADR-067, ADR-069, ADR-079, ADR-085, ADR-086.
- Existing design: Story 0184 and its implementation plan.
- Bounded actions: Stories 0231, 0244, 0257, 0258.
- Delivery/discovery: Stories 0282 and 0283, implementation reports and analyses.
- Targeted implementation: `story_context_analysis_generation_service.py`,
  `story_context_investigation.py`, `InvestigationCapabilityActionValidator`,
  `InvestigationCapabilityRegistry`, and `StoryContextInvestigationActionService`.

## Final Design Decisions — Targeted Reconciliation

This section incorporates the human's D1–D8 decisions and supersedes
conflicting preliminary alternatives in this analysis. Implementation is
authorized only within the stated provider-free scope and restrictions.

### Trigger and generation counts

Use the four-stage hybrid model:

1. **Authorization:** requester opts in for this task.
2. **Eligibility:** Core deterministically validates task state, scope,
   revision, capability and remaining budget. Diagnostics can flag known loss,
   impossibility, or ineligibility; absence of a loss diagnostic is not proof
   of sufficiency and cannot alone prohibit investigation.
3. **Semantic evidence need:** the first AI generation returns either FINAL
   (a complete result) or a targeted ACTION proposal. No separate LLM
   classification generation.
4. **Action authority:** Core independently validates and executes/refuses
   each action. AI cannot change permissions, scope, revision, or limits.

Generation counts: no opt-in → historical one-shot path, normally one logical
generation; opt-in/directly resolvable → one logical generation returning
FINAL and no action if the protocol is evolved as described below; opt-in with
an evidence gap → one first ACTION generation plus a decision generation after
each action, normally N+1 logical generations for N actions ending in FINAL.
Every corrective generation adds one logical generation. Network retries and
OAuth refreshes are attempts, not generations.

### First FINAL/ACTION compatibility finding

The schema union in `story_context_investigation.py` already represents PLAN,
ACTION, and FINAL. This is only shape-level compatibility. End-to-end current
behavior is PLAN-first:

- the prompt directs PLAN on the first turn;
- `_process_investigation` rejects a first decision other than PLAN and
  requires at least one plan action;
- submission initializes `requiredEvidence=true`; `_complete_investigation`
  currently requires citable evidence from investigation action results, so an
  initial FINAL grounded solely in the original snapshot is rejected;
- Core's `story-context-investigation-trace/v1` validation requires PLAN as
  the first event.

Thus first-generation FINAL/ACTION is incompatible with current protocol
semantics, even though the decision union includes those variants. A FINAL
stop signal is not a complete result: the structured result must be present
and pass existing grounding, output, and callback validation.

Minimal change: update initial prompt/state-machine handling; admit and
validate first FINAL/ACTION; make zero-action FINAL validate against initial
Core-authorized grounding (not bypass grounding); persist truthful trace
events; and update Core trace validation. The human approved additive
`story-context-agent-protocol/v3` and
`story-context-investigation-trace/v2`, with a first-decision event model that
does not fabricate a PLAN event. Existing v2 PLAN-first consumers remain
compatible; old snapshots/traces are not migrated or rewritten.

The callback's result already contains structured analysis, interaction
traces, stop reason, generation count, provider elapsed, and output tokens.
However, the callback trace-order invariant and `requiredEvidence` checks
require changes. Provider-free tests must prove a zero-action FINAL can pass
without weakening initial-reference validation.

### Opt-in semantics and permission envelope

Targeted source inspection confirms the current request guidance accepts
`enabled`, `budget`, and `allowedPathPrefixes`; enabled requires budget and
prefixes. Core derives project and revision from canonical task context and
creates task-owned state with an execution ID. No guidance/false means no
investigation initialization and preserves one-shot behavior. This is
task-scoped; no permission persists across tasks.

Current semantics are stricter than D3's desired “potential investigation”:
enabled mode sets `requiredEvidence=true` and currently requires PLAN/action
evidence. The request shape can be reused, but the task-local runtime meaning
must change to permit a no-action FINAL. Core continues to validate each
action against task project, exact pinned revision, allowed prefixes, fixed
capability registry, and remaining budgets. AI-proposed fields never authorize
an expanded path, project, revision, capability, budget, or lifetime. No
per-action human confirmation is introduced.

### Incremental state, action identity, and serialized volume

The initial snapshot remains immutable. Task-owned investigation state holds
the dynamic action/result/usage/grounding ledger. Each generation currently
reconstructs and resends the initial reasoning projection, investigation
metadata, and relevant full prior results. Local state retention is not a
reduction in transmitted volume.

The approved deterministic action identity excludes `actionId` and includes:
protocol version; task/execution identity; project; pinned revision;
authorized-prefix set; capability kind; and all execution-affecting
parameters. For search these are exact query string, path prefix, result
limit, byte cap and token cap. For read these are exact path, line range and
the same caps. Exclude purpose prose and volatile provider accounting. Use
canonical serialization. Different query wording is not assumed semantically
equivalent. A new actionId with an exact same key returns the persisted prior
outcome rather than executing again; changed parameters constitute a different
action and still undergo Core authorization.

Deduplicate evidence independently using canonical reference, source/revision,
and locator; content identity is a consistency check, not a replacement for
useful content. Preserve distinct ranges. Instrument serialized request/evidence
bytes per generation and sum those values for cumulative serialized volume.
Only measured cumulative bytes can establish reduced retransmission. Report
provider-reported input tokens, local estimates, and unknown separately.

### FINAL reserve and elapsed-time rule

Current implementation has no protected final reserve: every turn can use the
remaining cumulative provider-output budget and `final_required` is a prompt/
validation constraint, not reserved capacity. Corrective calls consume the
same pool; under 256 remaining tokens the runner terminates.

The approved no-increase rule derives effective per-generation allowance `L` from
Core-authorized `maxOutputTokens`, capped by current engine generation policy.
Reserve `R_FINAL` for one FINAL generation plus the one corrective FINAL
generation already permitted by current validation-retry policy, each bounded
by `L`, and bounded in aggregate by the existing cumulative task ceiling `C`.
This derives the reserve from existing policy; it adds no ratio or ceiling.
Before each non-final generation/action, cap its allowance to
`remaining - R_FINAL`, and execute no action unless the existing minimum
generation allowance can still be met while preserving `R_FINAL`. Count all
measured output cumulatively, including failed/invalid/corrective generations.
A corrective generation before FINAL may consume only unreserved capacity;
the first FINAL and its existing corrective attempt may consume the reserve.
Provider-incomplete output remains terminal and does not gain a retry. Unknown
output usage fails closed before another generation/action. If the task ceiling
cannot support minimum non-final work plus `R_FINAL`, stop before action
execution with a bounded budget-insufficient result; do not borrow from the
reserve or raise the ceiling.

This is reserved capacity, not a guarantee of valid output or provider
success. Derive finalization headroom from reliable existing effective
provider-call timeout and task/callback deadline policies, including
already-configured retry limits where applicable. Continue actions only if
the existing elapsed budget leaves that headroom; if the bound is unknown,
stop actions rather than invent a duration ratio or extend the deadline. The
hard existing elapsed limit remains unchanged.

### Accounting distinctions

- Logical generations include initial FINAL/ACTION, each later decision, and
  each corrective generation.
- Provider network attempts include internal retries; OAuth refresh calls are
  separate network attempts, not generations or output tokens.
- Core callback HTTP retries are separate attempts. Correlate retries with
  actionId/canonical action key; do not count idempotent repeats as a second
  logical action or Core execution.
- Search/read logical requests and actual Core executions are separately
  observable; equivalent new-ID requests return prior outcomes.
- Input and output tokens remain separate. Provider observations, local
  estimates, and unknown measurements are labeled distinctly.
- Authorized ceilings are not consumption. Serialized bytes per generation
  and cumulative sum are not token usage.
- Provider, OAuth, callback, Core action, and total elapsed are separated when
  measured. Reuse reliable existing sources only; unavailable production trace
  fields remain unknown. Retry policy is unchanged.

Provider adapters and evaluation accounting instrument provider requests,
retries, and ChatGPT OAuth refresh attempts. These are network attempts, not
logical generations; OAuth refresh is not output-token usage. This
instrumentation is not automatically included in the persisted production
investigation trace.
Interaction traces provide per-generation records and provider usage where
available. Core callback retries and serialized request bytes also require a
reliable source before being claimed.

### ADR assessment

No new ADR is required if the implementation remains within existing
per-task authorization and preserves the architecture:

- ADR-006: AI output remains non-trusted until human validation.
- ADR-063: deterministic Core retrieval/composition, budgets, and relation
  semantics.
- ADR-067: Core owns capability/governance/authorization; Python owns
  probabilistic execution through authorized Core capabilities.
- ADR-068: canonical typed references and grounding.
- ADR-069: canonical immutable context/projection boundary.
- ADR-079: layered budget policy and measurement certainty.
- ADR-085/086: bounded ADR/document discovery and no implicit scope expansion.

Stories 0184/0257/0258 describe the bounded loop, task-owned dynamic state, and
trace projection but do not supersede these ADRs. First-decision protocol/
trace versioning is approved contract evolution, but does not by itself
change an architectural responsibility. A change to persistent
permission, scope expansion, Core/Python authority, trust/grounding, retry
policy, or budget policy would require separate human architecture review and
an ADR determination.

### Additional provider-free acceptance cases

Keep AC-1–AC-11 and add tests for:

12. Directly resolvable, no opt-in: unchanged one-shot route; zero investigation
    actions.
13. Directly resolvable, opted in: complete FINAL in one logical generation,
    no action, after approved protocol evolution.
14. Authorized semantic gap with no deterministic loss diagnostic can produce
    a targeted AI-proposed action.
15. No opt-in: an AI action cannot be dispatched or executed.
16. Exact canonical action repeated with a different actionId returns the
    prior outcome and does not execute Core twice.
17. Final reserve remains available under generation/action pressure; too-small
    budgets stop before an action.
18. Per-generation serialized volume and cumulative serialized volume are
    measured and asserted separately.
19. Permission envelope cannot be expanded by AI; project/path/revision/
    capability remain task-bound and initial snapshot digest remains unchanged.

All tests remain provider-free, preserve existing ceilings, use an independent
question/corpus, and preserve the historical Story 0282/0283/0280 verdicts.
