# Story 0285 — Evidence-Grounded Response

## Status

**TECHNICAL ACCEPTANCE CONFIRMED — 2026-12-26 by the human project owner.**

Recorded under decision D3 of the [epic closure
review](../../investigations/revue-cloture-agent-response-reliability.md), from existing
evidence only.

- **Evidence:** technical scope accepted earlier; integrated by PR 293; the registry
  records completion at `d6401949`.
- **Limits:** real-model semantic quality was not measured.
- **Functional validation:** deferred to Product Value Validation.
- **DevLog registry:** `COMPLETED`, unchanged by this decision.

Earlier status, kept as history:

**TECHNICAL ACCEPTANCE ACCEPTED — GIT INTEGRATION IN PROGRESS**

The human accepted the technical scope of AC-01–AC-23, the `claimSupport`
contract, decisions D1–D8, the targeted prompt correction and the provider-free
evidence. Git delivery is authorized and in progress; merge and lifecycle
closure are not authorized. Canonical DevLog Story UUID:
`f85f40df-de2c-444d-a5b6-28b1ee6aeda4`. DevLog records `IN_PROGRESS` with base
revision `4904a20b92220ada5da98f720bf1dc0ffac4392e`, independently confirmed
by Story-number lookup. `IN_PROGRESS` remains the canonical lifecycle state
until integration and a separate human closure authorization. Real-model
semantic quality remains `NOT_RUN` / `NOT_EVALUATED`; Product Value Validation,
production readiness and runtime activation are not claimed or authorized.

## Human-approved decisions

- **D1 — Story 0209:** reuse its existing technical controls and fixtures;
  canonical acceptance remains unresolved. Do not modify its lifecycle,
  historical documents or verdicts. Reuse 0210/0222 evaluation mechanisms
  without granting them production authority.
- **D2 — `claimSupport`:** an optional per-claim support detail is approved.
  Reuse `FACTUAL_EXTRACTION`, `AI_INTERPRETATION`, `RECOMMENDATION` and the
  statuses `SUPPORTED`, `PARTIALLY_SUPPORTED`, `NOT_ESTABLISHED`,
  `CONTRADICTED`. These are AI Engine interpretations, never Core truth
  verdicts. P1 selects the smallest compatible placement inside existing
  `GroundingMetadata`; `claimSupport: []` means no per-claim detail is needed.
- **D3 — Core invariants:** `SUPPORTED` requires authorized references;
  `PARTIALLY_SUPPORTED` requires authorized references and non-empty
  qualification; `NOT_ESTABLISHED` requires non-empty qualification and may
  have no references; `CONTRADICTED` requires authorized references and
  non-empty qualification. With no references, `NOT_ESTABLISHED` means no
  supporting evidence is available in the authorized context, not that the
  information is absent everywhere in the repository. Core reuses its
  authorization, provenance, revision, snapshot and investigation-evidence
  admission rules. An AI-supplied reference never grants authorization.
- **D4 — response coherence:** finding prose, classification, qualification
  and claim-support metadata must not deterministically contradict one another
  where the contract permits a structural check. Do not use naïve text
  comparison, keyword matching or an artificial semantic validator.
  Prompt instructions must not present `NOT_ESTABLISHED`/`CONTRADICTED` claims
  as established facts and must distinguish supported from unestablished
  portions of partial claims. Typed status/reference/qualification invariants
  are checked deterministically; semantic agreement between prose and these
  values remains a review concern, not a Core text-validation rule.
- **D5 — proportionality:** retain finding-level grounding for simple answers.
  Use `claimSupport` when material propositions differ in evidence,
  qualification, complementary-source association, contradiction or
  important limitation. Do not exhaustively decompose simple answers, duplicate
  every finding, or claim Core can deterministically detect every complex
  finding that lacks claim support.
- **D6 — evidence distinctions:** distinguish absent evidence, partial
  evidence, complementary evidence, contradictory evidence, intent-versus-
  implementation divergence, and temporal/scope differences. Do not equate
  absence with contradiction or automatically classify documentation/code
  divergence as a real contradiction. Preserve relevant source references and
  qualifications without deterministic conflict resolution.
- **D7 — compatibility:** perform P1 before application contract changes.
  Inspect provider strict schemas, DTOs, callbacks, mappings, historical
  results, replays and MCP/REST consumers. Prove claim/reference/status/
  qualification round-trip through AI Engine → Core callback → canonical
  result → affected MCP/REST consumers. Historical results remain readable and
  unchanged. Reuse normal result storage; no new claim persistence/table or
  memory migration. A compatible versioned evolution is allowed; submit any
  material incompatibility for human arbitration before implementation.
- **D8 — ADR:** no new ADR for the approved additive extension. Reconsider only
  if responsibilities, trust, governance, contract compatibility, persistence,
  promotion or execution guarantees change substantively. Preserve ADR-006,
  ADR-063, ADR-066, ADR-067 and ADR-087.

## Objective

Make material conclusions in Story Context responses easier to verify by
associating compound or qualified claims with their own evidence and explicit
limitations, while preserving the existing Core/AI responsibility boundary.

Story 0285 addresses semantic support at the claim level. It builds on (but does
not declare acceptance of) the deterministic grounding and evaluation
implementation recorded under Story 0209. A valid, authorized citation remains
necessary but is not a deterministic proof that the cited passage entails the
claim.

## Context and relationship to Story 0209

At the pinned revision, Story 0209's objective-summary grounding, finding-level
grounding checks, output-classification consistency checks and provider-free
response-quality fixtures are present. Its implementation report records
passing focused Python and backend tests. Its Story still says
`IMPLEMENTATION IN PROGRESS`, its report says human acceptance is pending, and
the canonical DevLog lifecycle lookup is `REGISTERED` without a target
revision. No separate acceptance report or human acceptance decision was found
in the targeted sources. Accordingly:

- treat 0209 as an existing, reusable technical baseline;
- do not treat `REGISTERED` as proof that no implementation exists;
- do not treat code, tests or an implementation report as human acceptance;
- do not close, replace, supersede or change 0209's lifecycle in this Story.

The attached [overlap matrix](overlap-matrix.md) records the capability-by-
capability reconciliation and evidence.

## Existing capabilities to preserve and reuse

- Core-issued authorized references, snapshot/revision scope, provenance and
  digests.
- Structural grounding and classification checks, including the 0209
  objective-summary checks and deterministic replay dimensions.
- Existing distinctions between factual extraction, interpretation and
  recommendation; ordinal confidence; causal relationship categories; causal
  `NOT_ESTABLISHED`; and partial responses with uncertainty/missing information.
- Causal evidence locators and snapshot binding only where a causal assessment
  is requested. This specialized mechanism is a design reference, not a mandate
  to make all findings causal assessments.
- Story 0210's evaluation-only acceptability states and Story 0222's abstention/
  confidence evaluation. 0285 must not recreate these classifiers.
- Stories 0282–0284 evidence delivery, discovery, bounded investigation,
  finalization and temporal behavior. No retrieval or budget changes are in
  scope.

## Proposed minimal contract direction

Retain existing finding-level `grounding` unchanged as the default for simple
single-proposition responses. Add optional `claimSupport` details only for
material propositions that have different evidence or qualifications, rely on
complementary evidence whose association should be explicit, or have important
contradiction/unresolved limitations. Do not require exhaustive decomposition
or duplicate every finding.

P1 places `claimSupport` on the existing `GroundingMetadata` shared by the
objective summary and findings. An entry describes one material proposition
within that owning item and uses the existing classification vocabulary.
Existing finding-level output-classification checks remain unchanged. Empty
`claimSupport` means no per-claim detail is needed.

The compact claim entry has:

- the proposition being assessed (one independently checkable proposition,
  without mechanically splitting every short/simple answer);
- its existing claim classification (fact, interpretation or recommendation);
- references specific to that proposition, selected from the existing Core
  allow-list;
- the support outcome `SUPPORTED`, `PARTIALLY_SUPPORTED`,
  `NOT_ESTABLISHED` or `CONTRADICTED`;
- a non-empty qualification for `PARTIALLY_SUPPORTED`,
  `NOT_ESTABLISHED` and `CONTRADICTED`; `SUPPORTED` does not require one.

`SUPPORTED`, `PARTIALLY_SUPPORTED` and `CONTRADICTED` require one or more
authorized evidence references. `NOT_ESTABLISHED` may have none, but must then
explicitly qualify that supporting evidence is unavailable in the authorized
context; this does not establish that the information is absent elsewhere.
Absence of evidence is not contradiction.

This is the P1-selected additive wire shape. Strict provider output includes
`claimSupport` explicitly (an empty array when unused); historical payloads
that omit the field remain readable as an empty collection. Do not copy
causal-only fields such as
cause/effect endpoints, causal evidence roles, causal thresholds or locators
into general claims. Reuse reference authorization, provenance, immutable
snapshot resolution and existing uncertainty semantics; only add claim-level
association and outcome semantics where the current finding-level list cannot
express them.

The AI Engine remains responsible for interpreting evidence, identifying
claims, comparing passages and proposing support/contradiction outcomes.
Finding prose, classifications, qualifications and `claimSupport` must be
coherent. Where contract structure enables a deterministic check, Core enforces
the invariant; it does not use naïve text comparison or keyword matching to
infer semantics. Core enforces shape, allowed enum values, non-empty
qualifications, reference authorization, scope/revision/provenance, admitted
investigation evidence and mechanically checkable status/reference consistency.
Core must not claim to prove relevance, entailment, semantic sufficiency,
absence of omitted claim support, contradiction resolution or truth.

## Scope

### In scope

- Add the smallest optional `claimSupport` representation required to associate
  evidence and qualification with material propositions inside an existing
  conclusion.
- Trigger claim detail when material propositions differ in evidence or
  qualification, when complementary evidence association matters, or when
  material contradictions/unresolved limits need to be explicit. Preserve
  finding-level grounding for simple answers; do not duplicate every finding or
  require exhaustive decomposition.
- Preserve separate claim-to-reference mappings when multiple claims rely on
  different or complementary evidence.
- Represent explicit qualifications, evidence gaps, complementary evidence,
  contradictions, intent/implementation divergences, temporal/scope differences
  and non-established inferences without upgrading them through confidence
  alone or resolving them deterministically.
- Add deterministic Core validation and defensive AI Engine validation only
  for structural/deterministic invariants.
- Add provider-free contract, mutation and replay scenarios that distinguish
  deterministic guarantees from semantic judgments.
- Reuse existing 0209/0210/0222 and 0280/0282/0283/0284 artifacts as historical
  inputs without changing their verdicts or acceptance state.
- Reconcile the current-state documentation for Story 0284 and ADR-087 in the
  planned documentary integration, preserving historical acceptance evidence.
- Preserve the Story 0284 one-shot/direct FINAL/investigation paths and all
  ADR-087 temporal guarantees; do not add a systematic generation or validation
  call.

### Out of scope

- Reimplementing 0209's summary/finding grounding, reference authorization,
  output classification, truncation checks or existing response-quality
  dimensions.
- Reimplementing 0210 acceptability or 0222 abstention/confidence evaluation.
- Automatically proving semantic truth, relevance, entailment, completeness or
  contradiction resolution.
- A second LLM call, LLM judge in normal CI, or autonomous verification loop.
- New retrieval, ranking, S4, Query Understanding, embeddings, ingestion,
  indexing, memory, persistence or promotion behavior.
- Changes to ADR-006 trust/promotion semantics, ADR-087 execution/time limits,
  provider budgets, retries, generation counts, or Stories 0282–0284 behavior.
- Live provider campaigns, production activation or product-value claims.
- Changing any Story/ADR lifecycle or historical verdict.

## Acceptance criteria

### Contract and responsibility

1. [x] Existing finding-level grounding and objective-summary grounding remain
   available; 0209 controls are reused and not redundantly reimplemented.
2. [x] Material distinct propositions can carry their own authorized evidence,
   qualification and support outcome when their support differs or needs
   independent auditing.
3. [x] Simple responses retain finding-level grounding without forced claim
   splitting; claimSupport is not a duplicate of every finding.
4. [x] Multiple claims can cite different evidence, and complementary sources
   can be associated with one claim without treating each source as sufficient
   alone.
5. [x] The four statuses follow D3 exactly: `SUPPORTED` requires authorized
   references; `PARTIALLY_SUPPORTED` requires authorized references and
   non-empty qualification; `NOT_ESTABLISHED` requires non-empty qualification
   and may omit references only while stating that support is unavailable in
   the authorized context; `CONTRADICTED` requires authorized references and
   non-empty qualification. Absence of evidence is not contradiction, and
   temporal/scope or intent/implementation differences are not automatically
   contradictions.
6. [x] Core rejects malformed entries and references that are unknown,
   unauthorized, out of scope or wrong-revision; dynamic evidence is accepted
   only through existing Core admission rules. AI-supplied references never
   grant authorization.
7. [x] Python performs defensive structural validation only; the AI Engine
   interprets evidence and proposes status/classification. Existing
   `FACTUAL_EXTRACTION`, `AI_INTERPRETATION` and `RECOMMENDATION` meanings and
   Core authority are preserved.
8. [x] Prompt instructions preserve the distinction between supported,
    partially supported, not established and contradicted propositions.
    Deterministic checks cover only typed status/reference/qualification
    invariants; no naive text comparison, keyword matching or artificial
    semantic validator is added. Semantic agreement between prose and metadata
    remains a human-review concern.
9. [x] Valid references, provenance, digests, confidence and structural
   consistency are not represented as proof of entailment, relevance,
   sufficiency or truth; Core does not claim to detect every complex finding
   missing claimSupport.
10. [x] Causal validation remains specialized and unchanged; causal roles,
    locators and thresholds are not generalized to ordinary claims.
11. [x] One-shot, direct FINAL, investigation and partial-answer paths remain
    available. No systematic second LLM validation, extra generation, retry,
    correction, timeout, budget or ADR-087 temporal change is introduced.
12. [x] The chosen minimal contract is compatible with strict provider schemas,
    callback DTOs, canonical result storage, historical results/replays and
    affected MCP/REST consumers. The full AI Engine → callback Core → canonical
    result → consumer round-trip is tested; no incompatible change is hidden as
    additive.

### Evaluation and evidence

13. [x] Provider-free tests cover valid/invalid structures, every status rule,
    empty/missing qualifications, reference authorization, scope/revision/
    provenance, dynamic-evidence admission, claim-specific attribution and
    mechanically detectable coherence.
14. [x] Independent deterministic fixtures include multiple claims with
    different evidence, complementary sources, supported plus unestablished
    propositions, contradictory evidence, intent/implementation and temporal/
    scope distinctions, and a simple answer without claimSupport.
15. [x] Historical regressions include applicable 0209 grounding/truncation
    fixtures, 0210 acceptability, 0222 abstention/confidence, 0280 claim-oracle,
    0282 delivery-integrity, 0283 discovery/loss and 0284 bounded-investigation
    cases. All historical outputs and digests remain unchanged.
16. [x] Existing historical lifecycle/verdicts remain unchanged: 0209
    `REGISTERED` with acceptance unresolved; 0210 and 0222 lifecycles unchanged;
    0280 `IN_PROGRESS` / `INCONCLUSIVE`; 0282 `COMPLETED` with AC-9
    `PARTIALLY_DEMONSTRATED`; 0283 and 0284 `COMPLETED`, with 0284's historical
    acceptance limitations preserved.
17. [x] Test reports separate deterministic structural results from semantic
    review. Provider-free or scripted-provider checks are not reported as proof
    that a real model decomposes, interprets or qualifies claims correctly.
18. [x] Real-model semantic quality is `NOT_RUN`/`NOT_EVALUATED` unless
    separately authorized; if later authorized, use pinned inputs,
    independently reviewed claim-level oracles and human scoring. No Product
    Value Validation or production-readiness claim is inferred.

### Governance and documentation

19. [x] Story 0209 remains unmodified and its lifecycle is not changed; its
    acceptance status is reported as unresolved.
20. [x] Story 0210 and 0222 evaluation-only mechanisms are reused without
    duplication or production authority; their lifecycles remain unchanged.
21. [x] ADR-006, ADR-063, ADR-066, ADR-067 and ADR-087 are preserved. No new
    ADR is created for the approved additive change; reconsider only if a
    substantive architecture, responsibility, trust, governance,
    incompatibility, persistence/promotion or execution-guarantee change is
    required.
22. [x] The minimal 0284/ADR-087 reconciliation updates current-state wording
    only, preserves historical reports/checkpoints/verdicts/limitations and
    does not imply production activation.
23. [x] No runtime configuration, active budget, ranking, S4, Query
    Understanding, retrieval/delivery, unrelated lifecycle, other worktree,
    new claim persistence, memory migration or automatic knowledge promotion
    is changed.

## Validation scenarios

Detailed scenarios, expected deterministic oracles and semantic-review
boundaries are in the [Implementation Plan](implementation-plan.md).

## Governing context

- ADR-006, ADR-063, ADR-066, ADR-067, ADR-087.
- Stories 0209, 0210, 0222, 0280, 0282, 0283 and 0284.
- The Repository Analysis and overlap matrix in this directory.

## Decisions reserved for human arbitration if discovered

1. Any material wire incompatibility or migration requirement discovered by P1.
2. Any need to change architecture, trust, governance, persistence/promotion or
   execution guarantees beyond D1–D8.
3. Whether a separately authorized real-model semantic evaluation is needed
   after provider-free technical completion. It is not part of this
   authorization.

## Authorization boundary

Implementation is authorized by the human and the canonical DevLog lifecycle
is `IN_PROGRESS`. This document does not authorize provider calls, configuration changes, live
evaluation, other Story lifecycle transitions, commit, push, merge, PR,
deployment or human acceptance.
