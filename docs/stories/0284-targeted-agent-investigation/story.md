# Story 0284 — Targeted Agent Investigation

## Status

**TECHNICALLY ACCEPTED — IMPLEMENTATION COMPLETE.** The human accepted
AC-1–AC-19 and the provider-free D4 correction on 2026-12-06, subject to the
documented evidence and limitations in the
[acceptance report](acceptance-report.md). The canonical lifecycle remains
`COMPLETED` at target revision
`4904a20b92220ada5da98f720bf1dc0ffac4392e`, independently read back from DevLog.
Completion does not authorize production activation, provider/embedding calls,
live evaluation, or imply production readiness.

Reference revision: `1c23cb12b02d8c22f11b34934af7ec494da403c9`.

Canonical DevLog Story UUID:
`a40d42f0-91cd-44a1-bc3b-9026cb87a7aa`. Lifecycle read-back confirmed
`COMPLETED` with base commit
`1c23cb12b02d8c22f11b34934af7ec494da403c9` and target commit
`4904a20b92220ada5da98f720bf1dc0ffac4392e`.

## Epic

[Agent Response Reliability](../../epics/agent-response-reliability/epic.md)

## Objective

When the initial authorized context cannot answer an engineering question,
allow a selectively invoked, incremental investigation to obtain only the
additional authorized evidence needed to answer it, while preserving prior
evidence, source/revision provenance, grounding, existing budgets, and an
honest partial or abstaining response.

Investigation must not be systematic: directly answerable questions should
retain the existing one-shot path.

## Design Preflight Exception

For the design phase, the owner explicitly authorized a documentary
preflight instead of the usual generative Story Agent preflight. It used the
architectural investigation, Epic roadmap, applicable ADRs, existing bounded
investigation work, Stories 0282 and 0283 and their reports, and source code
pinned to the reference revision. DevLog's non-generative engineering-context
capability was used for relevant validated context. The exception does not
change general project policy and does not automatically apply to any
implementation phase.

## Implementation Preflight Exception

For implementation of Story 0284 only, the owner separately authorized a
documentary preflight using this approved design, applicable ADRs, bounded
investigation work, Stories 0282/0283 and their implementation reports, and
the pinned source checkout. No generative Story Agent was invoked. The direct
DevLog context lookup at the pinned revision returned stale/truncated context
with no selected evidence; it is not treated as authoritative. The repository
checkout and accepted design/ADRs remain the evidence for implementation.
This exception does not modify general project policy and does not authorize
provider or embedding execution.

## Problem

Core already supports bounded `SEARCH_EVIDENCE` and `READ_EVIDENCE_RANGE`
actions, and the opt-in Python protocol already has PLAN, ACTION, and FINAL
phases. Core authorizes and executes actions against the task's pinned project,
path, and revision, accounts usage, persists action results in task-owned
investigation state, and validates final grounding.

However, a context-provider result or an incomplete initial projection does not
by itself determine whether another retrieval can help. The design must
separate an answerable question from evidence-selection loss, undiscovered
evidence, contradiction, unsupported relationships, and evidence that is
unavailable or outside scope. It must also demonstrate incremental utility,
not merely exercise another loop turn.

## Approved Smallest Coherent Increment

1. Keep the existing one-shot execution as the default and compatibility path.
   No investigation guidance means the AI cannot initiate an action.
2. Treat `guidance.investigation.enabled=true` as task-scoped prior
   authorization for a *potential* investigation, not as a requirement to
   investigate. Core's deterministic eligibility checks enforce that
   authorization, scope, revision, and existing budgets; diagnostics may
   establish loss, impossibility, or ineligibility but absence of a loss
   diagnostic does not establish semantic sufficiency or bar an otherwise
   authorized investigation.
3. In an eligible, authorized path, let the first useful AI generation return
   either a directly validatable FINAL result or one targeted ACTION proposal.
   Do not add a separate LLM call solely to classify the question. Core
   independently validates and executes each proposed action.
4. Reuse Core `SEARCH_EVIDENCE` / `READ_EVIDENCE_RANGE`, preserving the
   immutable initial snapshot and appending only bounded, validated action
   results and grounding additions to task-owned investigation state.
5. Deduplicate exact repeated action requests, evidence identities, and prompt
   evidence deterministically while preserving content needed for reasoning.
   Measure per-generation serialized content and cumulative serialized content;
   local deduplication alone is not a claim of reduced cumulative transmission.
6. Reserve output capacity for a FINAL generation and its already-permitted
    corrective generation within the existing cumulative provider-output
    ceiling. Derive the reserve from the effective authorized per-call
    allowance and existing retry policy; do not invent a ratio or increase a
    limit. Stop non-final generation/action work before it encroaches on the
    reserve.
7. End with a grounded answer, partial answer, or abstention. Expose bounded
   stop reason and separate authorized, observed, and estimated usage.

This proposal adds no retrieval capability, index, persistence system,
configuration, budget ceiling, ranking, Query Understanding, S4, or default
activation. It reuses the existing per-task guidance fields and does not add
persistent permission. The approved versioned contracts are
`story-context-agent-protocol/v3` and
`story-context-investigation-trace/v2`; historical versions and behavior
remain unchanged.

## Evidence-Gap Taxonomy

| State | Observable evidence | Design treatment |
|---|---|---|
| Directly resolvable | Initial authorized evidence contains citable support and has no relevant loss signal | Finish through one-shot path; do not investigate |
| Identified but not delivered | Existing diagnostics identify a candidate/unit omitted or truncated before provider-visible projection | Eligible for a targeted read/search if exact authorized target is available |
| Not discovered | No known candidate supports the missing answer | Investigation may propose a bounded search within existing scope; discovery result is not assumed |
| Contradictory | Two or more authorized evidence items conflict | Preserve both; investigate only a concrete resolution question; never choose by confidence/rank alone |
| Relationship unproven | Co-presence or separate facts do not establish the requested causal/relational edge | Search for explicit relation evidence; otherwise report relation unknown |
| Inaccessible / out of scope | Core returns unavailable/rejected, or target is not authorized at pinned revision | Stop that path; no broader scope, HEAD fallback, or inferred evidence |

The stages are distinct:

1. The requester authorizes a possible investigation for this task.
2. Java Core deterministically evaluates task-level eligibility, scope,
   revision, and remaining budgets.
3. The first AI generation evaluates semantic evidence need and returns either
   a validatable FINAL result or one targeted ACTION proposal.
4. Java Core validates and executes that action, or rejects it. The AI cannot
   alter the authorized envelope.

Deterministic signals can establish authorization, identity, budget, known
delivery loss, known impossibility, exact repeated requests, and terminal
state. They cannot in general establish semantic sufficiency for an arbitrary
question. Absence of a loss diagnostic is therefore not a sufficient reason
to deny an otherwise eligible, pre-authorized investigation.

## Existing Mechanisms and Reuse

- PLAN/ACTION/FINAL and typed proposals are already implemented in
  `story_context_analysis_generation_service.py` and
  `story_context_investigation.py`. The loop already finalizes when no action
  fits or a step cap is reached, and the prompt discourages repeated/rejected
  locators.
- Core action authorization, action-ID deduplication, path/revision binding,
  bounded execution, accounting, and persistence already exist in
  `StoryContextInvestigationActionService` and
  `InvestigationCapabilityActionValidator`.
- The existing guidance is task-scoped: `enabled`, `budget`, and
  `allowedPathPrefixes` are accepted at submission, then Core derives
  project/revision from the canonical task context. Absence of enabled
  guidance leaves the one-shot path. Today, however, enabled initialization
  sets `requiredEvidence=true` and the runtime requires PLAN first; it does not
  yet mean “potential investigation that may end directly.”
- `SEARCH_EVIDENCE` reuses Story 0283's question-driven, bounded candidate
  discovery and exact-target prioritization under existing ceilings.
- `READ_EVIDENCE_RANGE` reuses Story 0257's pinned, bounded source/test range
  resolution and Story 0282's intact evidence-unit delivery guarantees where
  those guarantees apply. Search and read preserve canonical references and
  provenance.
- Story 0257 keeps dynamic results separate from the immutable initial
  context/projection snapshot; Story 0258 exposes a bounded read-only trace
  from persisted Core state and labels runtime protocol observations separately.
- Action-ID idempotency is distinct from canonical action equivalence. The
  proposed deterministic action key excludes `actionId` and includes protocol
  version, task/execution scope (project, pinned revision, authorized path
  prefixes), capability kind, and all execution-relevant parameters: exact
  query/path prefix/result and byte/token limits for search; exact path/range
  and limits for read. Explanatory purpose text is not part of execution
  identity. No claim is made that differently worded searches are semantically
  equivalent.
- Evidence deduplication uses Core-canonical reference, source/revision, and
  locator (with content identity as a consistency check); it does not replace
  useful evidence content with a digest.
- For each generation, record serialized evidence/request bytes where the
  existing boundary can measure them; cumulative serialized volume is the sum
  over generations, not the deduplicated local ledger size. Provider input
  tokens remain observed, estimated, or unknown as appropriate.
- Final validation must continue to admit only evidence backed by the initial
  grounding contract or successful persisted Core actions. Evidence presence
  does not establish a causal relation.

## Acceptance Criteria — Approved (AC-1–AC-19)

1. **Direct answer without opt-in:** a provider-free case uses the historical
   one-shot route unchanged; investigation actions are impossible.
2. **Useful incremental evidence:** a distinct provider-free case has a
   material answer gap in the initial context; an authorized targeted action
   obtains the missing evidence, which is added without replacing prior
   evidence and can support the previously unresolved answer.
3. **0283 discovery reuse:** an independent question/corpus fixture discovers
   an eligible source, test, or explicitly scoped document not in the initial
   candidate set using existing bounded discovery behavior.
4. **Targeted read integrity:** a bounded read returns only the requested
   in-scope, pinned-revision evidence unit/range with truthful locator and
   canonical provenance.
5. **Incremental context:** previously acquired evidence remains available;
   exact action equivalence is detected even with a new actionId; duplicate
   evidence is not added twice; immutable initial snapshot digests do not
   change. Per-generation and cumulative serialized volume are measured
   separately; no reduction is claimed unless the cumulative measurement shows
   it.
6. **Sufficiency stop:** after the evidence needed by the fixture is obtained,
   the run proceeds to FINAL without a redundant search/read.
7. **No progress / exhausted budget:** deterministic empty, unavailable,
   rejected, duplicate, or no-new-evidence outcomes and exhausted action,
   byte/token, elapsed, or provider-output caps produce bounded stop reasons;
   usable prior evidence may still yield an honest partial FINAL where the
   existing contract permits.
8. **Authorization, revision, grounding:** out-of-scope paths, changed source,
   revision mismatch, forged references, and unsupported evidence are rejected
   before use; no fallback to current HEAD; final claims cite only Core-
   authorized evidence.
9. **No invented relationship:** evidence co-presence without an explicit
   relation never grounds causal/relational claims; unresolved relations remain
   unknown or partial.
10. **Explicit accounting:** traces distinguish logical generations, network
    attempts/retries where observable, search actions, reads, authorized
    ceilings, observed usage, and estimates. Unknown measurements remain
    unknown, not zero. No limits are increased.
11. **Compatibility and non-regression:** v1 one-shot behavior, existing
     v2 action contracts, Story 0282/0283 behavior, revision pinning, grounding,
     and historical verdicts remain unchanged. Provider-free tests make zero
     external provider/network calls.
12. **Direct answer without opt-in:** a directly answerable question without
     investigation guidance stays on the historical one-shot path and performs
     no investigation action.
13. **Direct answer with opt-in:** an authorized, directly resolvable question
     with sufficient output/time budgets returns a complete, directly
     validatable FINAL in one logical generation and performs no action. This
     uses the approved versioned protocol.
14. **Unsignaled semantic gap:** an authorized eligible question can produce a
     targeted action from the first generation even when deterministic loss
     diagnostics are absent.
15. **No opt-in:** the model cannot initiate investigation when task-scoped
     guidance is absent or disabled.
16. **Canonical action equivalence:** a repeated exact canonical action with
     a new `actionId` returns its prior outcome and does not execute Core
     retrieval again.
17. **FINAL reserve:** provider-free budget-pressure tests prove that no
     non-final generation/action consumes capacity reserved for FINAL and its
     already-permitted correction; insufficient budgets stop before an unsafe
     action, and available evidence is finalized.
18. **Serialization/accounting:** measure serialized content/request volume
     per generation and cumulative across the execution; separate that from
     provider-reported/estimated input tokens.
19. **Permission/snapshot preservation:** actions cannot expand authorized
     project, path prefixes, revision, capabilities, or task lifetime; the
     initial snapshot remains immutable.

The test matrix must include an independent fixture not derived from historical
Q5/Q5 bis or Q8 questions. Its corpus and oracle are constructed independently
and held out from implementation tuning.

## Approved Human Decisions

1. Separate task-scoped authorization, deterministic Core eligibility,
   semantic need proposed by AI, and Core validation/execution. No loss
   diagnostic does not establish sufficiency or prohibit otherwise eligible
   authorized investigation.
2. Approve first-generation complete FINAL or targeted ACTION, with additive
   `story-context-agent-protocol/v3` and
   `story-context-investigation-trace/v2`; preserve historical contracts and
   traces without migration.
3. Keep opt-in and its existing scope/budgets task-scoped; no action is
   mandatory and there is no per-action confirmation.
4. Reserve FINAL capacity inside current output/time policies, including the
   existing single FINAL corrective generation; do not increase budgets or
   alter retry policy.
5. Use deterministic exact action identity and evidence identity/provenance/
   locator deduplication; make no claim of semantic query equivalence.
6. Measure generations, retries, callbacks, actions, tokens, serialized
   volume, and durations distinctly; unavailable values remain unknown.
7. Preserve provider-free validation, AC-1–AC-19, and all restrictions in this
   Story. No production activation, provider/embedding calls, live campaign,
   active configuration changes, budget increase, or Git integration.
8. No new ADR is required while existing responsibility, permission, trust,
   grounding, budget, and retry policies remain unchanged. Stop for
   architectural review if they must change.

## Out of Scope

Agent-framework refactor; new tools; new index or web search; persistent
cross-run/project memory; broad response-policy rewrite; global cost
optimization; configuration, ranking, S4, Query Understanding, budget, or
generation-policy changes; default enablement; live/provider/embedding calls;
ingestion, reindexing, or campaign execution.

## Governing Artifacts

- ADR-006, ADR-063, ADR-067, ADR-069, ADR-079, ADR-085, ADR-086.
- [Epic roadmap](../../epics/agent-response-reliability/epic.md).
- [Bounded analyst architecture investigation](../../investigations/story-context-agent-to-bounded-analyst-and-retrieval-strategy.md).
- Stories 0184, 0230, 0231, 0244, 0257, 0258, 0282, and 0283 and their applicable reports.

## Final Design Decisions — D1–D8

This addendum records the human's final design decisions and supersedes any
contrary or less-specific proposal above. These decisions are accepted for
provider-free implementation. Production activation and provider/live
evaluation remain unauthorized.

### D1 — Hybrid trigger

Keep four stages distinct: requester authorization; deterministic Core
eligibility; AI assessment of semantic evidence need; Core validation and
execution of each action. Loss diagnostics may identify known loss,
impossibility, or ineligibility. Their absence is not proof of semantic
sufficiency and cannot alone prohibit investigation when authorization and
eligibility otherwise hold.

### D2 — First useful generation

The first generation on an authorized investigation-capable path should return
either a complete, directly validatable FINAL or a targeted ACTION proposal.
Do not add a separate classification generation.

The Pydantic decision union already has FINAL and ACTION variants. However,
current v2 prompt/runtime semantics require PLAN first; initialization also
requires evidence from an action result; and Core's v1 trace requires PLAN as
the first event. The target is therefore not currently supported end-to-end.
The minimal change is to permit first-generation FINAL/ACTION in orchestration
and prompting, validate a zero-action FINAL against initial Core-authorized
grounding, and represent the first decision truthfully in the Core trace.
The human approved a new decision-protocol version and trace version (v3 / v2,
respectively). Implement these as new versioned contracts while preserving
historical contracts and behavior. Do not migrate old snapshots or rewrite
historical traces.

A FINAL signal/stop reason alone is not a valid answer. FINAL must contain the
complete structured result and pass existing parsing, grounding and Core
callback validation.

Expected logical-generation counts: no opt-in, historical one-shot path
(normally one generation); opt-in and directly answerable (one generation,
FINAL, zero actions, provided budgets allow); opt-in and evidence gap (one
initial ACTION generation, then one decision generation after each executed
action, normally N+1 generations for N actions ending in FINAL). Corrective
generations are separately counted. Provider/network retries do not add
logical generations.

### D3 — Task-scoped opt-in

Preserve one-shot by default. `guidance.investigation.enabled=true`, its
existing budget, and `allowedPathPrefixes` authorize a potential investigation
for this task only; they do not require an action. Absent/false opt-in means
the AI cannot initiate investigation. There is no persistent permission,
per-action human confirmation, production activation, or AI-controlled scope
extension. Core derives project/revision and enforces the task's path,
capability and budget envelope on each action.

Compatibility finding: current `enabled=true` initializes required-evidence
mode and PLAN-first execution. Retaining the fields is compatible at the
request-shape level, but changing their runtime meaning to allow zero-action
FINAL requires the approved protocol/runtime evolution above.

### D4 — FINAL capacity reserve

[ADR-087](../../decisions/ADR-087.md) formalizes the approved D4-T1–D4-T7
correction for Core temporal authority and logical operation deadlines.

### Human D4 temporal acceptance — 2026-12-06

The human accepts the targeted provider-free demonstrations and explicitly
accepts: logical deadlines may prevent otherwise eligible retries; policies
that cannot fit useful investigation work in the existing envelope may use
FINAL-only; unknown operation caps prevent new actions; cancellation does not
guarantee remote work or billing interruption; and uninstrumented measures
remain `UNKNOWN`. No provider-capability uniformity is required. These
decisions do not increase budgets, transport timeouts, or retries. They do not
establish real-provider answer quality, guaranteed finalization, provider
savings, or production readiness.

Reserve capacity for a FINAL generation and the existing permitted corrective
generation on FINAL validation failure inside, not in addition to, the
existing cumulative `maximumProviderOutputTokens`. Derive the reserve from
the effective existing per-call allowance: Core-authorized `maxOutputTokens`
capped by the engine's existing generation policy, multiplied by the number
of FINAL attempts already permitted by the existing one-corrective-retry
policy, and bounded by the task's cumulative ceiling. No ratio or new maximum
is introduced. Provider-incomplete output remains terminal under existing
policy and does not authorize an extra retry.

Before any non-final generation or action, its permitted output allowance must
leave the final reserve untouched. Include observed output from initial,
ACTION/PLAN, invalid, and corrective generations in cumulative consumption.
A corrective generation before FINAL may use only capacity above the reserve;
the first FINAL and its already-permitted correction may use the reserve.
Unknown output usage is not zero: stop further generation/actions. If the task
ceiling cannot support the existing minimum generation allowance plus the
derived reserve, stop before actions with a bounded insufficient-budget
outcome. Do not borrow from the reserve or increase the ceiling.

This is a capacity reservation, not a guarantee of provider completion,
valid output, or successful response. For duration, derive finalization
headroom only from reliable existing per-provider-call timeout and
task/callback deadline policies, including already-configured retry limits
where applicable; permit more actions only when the existing elapsed budget
leaves this headroom. If the remaining final-call time cannot be established,
stop further actions; never invent a duration ratio or extend the deadline.

### D5 — Incremental context and identities

Keep the initial snapshot immutable and task-owned investigation state as the
only dynamic state. Distinguish:

- **Action-ID idempotency:** retry of the same ID/request returns its canonical
  prior result.
- **Canonical action equivalence:** a deterministic key excludes `actionId`
  and includes protocol version, task/execution, project, pinned revision,
  authorized path-prefix set, capability, and all execution-affecting
  parameters. Search includes exact query, path prefix and result/byte/token
  limits; read includes exact path, line range and limits. Exclude explanatory
  purpose and volatile accounting fields. Do not claim semantic equivalence
  between differently worded searches.
- **Evidence deduplication:** use Core canonical reference, source/revision
  and locator; use content identity only as a consistency check. Preserve
  distinct locators and useful evidence content.
- **Per-generation serialized volume:** measure the serialized request/evidence
  content at each generation where existing boundaries permit.
- **Cumulative serialized volume:** sum serialized volume across generations.
  Local deduplication does not prove a reduction in cumulative retransmission.

Preserve all evidence content needed for reasoning; do not substitute digests
for useful evidence or add memory infrastructure.

### D6 — Accounting

Count logical generations separately from network attempts and retries.
Count provider retries and OAuth refresh HTTP requests as network attempts,
not model generations; count Core callback attempts separately from logical
actions and Core executions. Distinguish AI-proposed, Core-authorized, actually
executed, and duplicate/rejected/unavailable actions, with outcome and stop
reason. An idempotent callback retry is not a second execution. Count one
search/read action by its canonical request and record whether Core executed
it or returned a duplicate prior result.

Keep input/output tokens separate. Provider usage is observed; local token
estimates are labeled estimates; absent values remain unknown. Report
authorized ceilings separately from consumption. Separate provider, OAuth,
callback, Core-action, and total elapsed measurements when reliably available;
also distinguish per-phase from cumulative duration. Reuse existing
instrumentation only; do not alter retry policies or budgets.

### D7 — Provider-free acceptance cases

The approved AC-1–AC-19 above are binding. In particular they cover direct
one-shot without opt-in, direct FINAL with opt-in, unsignaled semantic gaps,
useful newly grounded evidence, search/read reuse, retention, canonical
deduplication, no-progress stops, FINAL reservation, authorization/revision/
forged-reference negatives, unsupported relationships, historical protocol
compatibility, separated accounting, and immutable scope/snapshot. No
criterion may be weakened to fit a fixture.

### D8 — ADR assessment

No new ADR is required if implementation preserves the accepted architecture:
ADR-006 trust/promotion; ADR-063 Core retrieval/composition; ADR-067 Core
capability governance and Python probabilistic execution; ADR-068 typed
references/grounding; ADR-069 canonical immutable context boundary; ADR-079
layered budgets; ADR-085/086 bounded documentary discovery. Protocol versioning
is a contract evolution, not by itself a responsibility change. The per-task
opt-in, hybrid trigger, and reserve remain bounded by those decisions.

If implementation changes the meaning or duration of authorization, grants
persistent/broader permission, changes a responsibility, weakens grounding,
or changes budget/retry policy, stop and submit that policy change for separate
human architecture review and ADR determination.

## Protocol and ADR Boundary

The current decision schema union contains PLAN, ACTION, and FINAL variants,
but the v2 prompt and runtime require PLAN first; the callback's v1 protocol
trace also requires PLAN as its first event. A complete FINAL or targeted
ACTION on the first generation therefore requires a versioned protocol/trace
semantics change and corresponding Core validation. No contract is changed by
this design text; implementation adds the approved versions additively and
preserves historical validation and traces.

No new ADR is required if implementation preserves the accepted Core/Python
responsibility boundary, per-task authorization, trust/grounding rules,
revision-pinned retrieval, immutable initial snapshot, and existing ceilings.
The protocol version and final-reserve policy are approved. If implementation
alters a standing architectural responsibility or permission policy, stop for
separate architecture review and determine whether an ADR is required.
