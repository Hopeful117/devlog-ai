# Story 0282 — Targeted and Traceable Evidence Delivery

## Status

**TECHNICALLY ACCEPTED — 2026-12-26 by the human project owner.**

Recorded under decision D3 of the [epic closure
review](../../investigations/revue-cloture-agent-response-reliability.md), from existing
evidence only.

- **Evidence:** the registry records completion at `23c02fb6`; provider-free evidence
  is in the implementation report.
- **Limits:** AC-9 remains `PARTIALLY_DEMONSTRATED`, an accepted limitation.
- **Functional validation:** deferred to Product Value Validation.
- **DevLog registry:** `COMPLETED`, unchanged by this decision.

Earlier status, kept as history:

**IN_PROGRESS — design accepted and provider-free implementation authorized by owner.**

Story 0282 is the next sequential repository number after 0281 at base revision
`21831e07fa51f830765dc3736ebaa17e59342ba7`. Canonical DevLog identity:
`49e7fc71-add0-4cf6-be48-255614e81323`, status `IN_PROGRESS`, base commit
`21831e07fa51f830765dc3736ebaa17e59342ba7`. The identity and status were read
back after registration and after the authorized start transition.

## Objective

When Core has already selected and authorized a relevant repository artifact,
deliver the exact, question-relevant passage from that artifact to the
Story Context Agent instead of relying only on a generic summary or a
prefix-truncated body. Preserve the passage's source, immutable revision,
path, exact line range, artifact type, provenance and Core-assigned trust
tier through projection and serialization.

The change is a bounded **evidence-composition and projection** increment. It
does not add candidates, broaden scope, alter retrieval ranking, increase any
configured budget, or establish that a model used or correctly interpreted a
delivered passage.

## Background

The 2026-12-04 architectural investigation and Story 0280's pinned evidence
confirmed two concrete examples:

- Q5 bis selected the requested report and Story, but supplied prefixes that
  did not reach the v5 result table or the end of the relevant S4 discussion.
- Q8 bis selected source and test artifacts, but their bodies were omitted
  after content budget exhaustion.

Story 0280 retains its historical `INCONCLUSIVE` verdict and remains an
evaluation artifact separate from functional validation of the Agent. Its
oracles may be used as provider-free validation fixtures only; neither
question identity nor oracle paths may be encoded in production selection.

## In Scope

- Reuse Core's selected evidence, pinned `RepositoryRevisionScope`,
  `SecureRepositoryContentReader`, typed references and existing selection,
  allocation, grounding and projection mechanisms.
- Locate bounded relevant windows in already selected and authorized source
  files, tests and Markdown. Deterministic signals may include the request
  question, terms, selected symbols/declarations, Markdown headings and local
  content. The exact scoring and merge policy is proposed in the
  Implementation Plan for approval.
- Reserve a bounded share of the existing effective context budget for
  useful passages; evict lower-value or redundant selected text when needed,
  and record the reason. No budget or configured ceiling may increase.
- Carry passage text once, with exact line ranges and revision/provenance
  metadata, through the Core projection and the serialized request observed
  by a provider-free test double.
- Reuse and, if required, version `ContextLossLedger` for bounded passage
  outcome accounting. Use existing `InteractionTrace` identities/fingerprints
  where relevant without adding raw-prompt persistence.
- Preserve compatibility for already persisted v1/v2 snapshots and strict
  Python contracts through an explicit additive, versioned projection
  evolution if new wire fields are required.

## Out of Scope

- New retrieval infrastructure, indexes, providers, semantic corpus expansion,
  Query Understanding activation, multi-turn investigation or prompt rewrite.
- Changes to ADR retrieval scope, weights, candidate admission, S4 or historic
  evaluation criteria.
- Increased selection, projection, model-input or output budgets; operational
  configuration changes; live/provider campaigns; ingestion or reindexing.
- Q5/Q8-specific code, oracle paths or expected answers in production.
- Python-side repository access, context reconstruction, selection, trust
  assignment or reference authorization.
- Repair of general MCP, lifecycle or accounting defects.
- Acceptance, closure or changes to the Epic's official closure criteria.

## Architectural Constraints

1. Java Core remains the only authority for project/story scope, requested and
   resolved revisions, candidate selection, passage selection, trust,
   provenance, typed references, grounding authorization and deterministic
   budgets.
2. Passage selection can operate only on evidence already present in the
   Core-selected context and authorized for the exact request and revision.
   It may reduce/reorder that set; it may not retrieve a missing artifact or
   create a new citable reference.
3. AI Engine receives a versioned projection and remains a probabilistic
   interpreter with defensive validation. It does not locate source passages
   or widen the allow-list.
4. Passage delivery is not proof of provider use, claim support, semantic
   correctness or product value. The runtime evidence boundary must report
   only what it directly establishes.
5. Existing budgets are hard ceilings. If a valid bounded allocation cannot
   be made, Core fails closed or emits the explicit loss state; it must not
   silently expand the budget.

## Acceptance Criteria

### AC-1 — Bounded, question-aware passage discovery

For source, test and Markdown artifacts that are already selected and
authorized, deterministic Core logic can choose one or more bounded passages
using the question and relevant symbols, titles/headings and content. Selection
is stable for identical inputs, merges overlapping ranges, and contains no
special cases for Q5, Q8, fixture paths or oracle identifiers.

The chosen unit retains enough surrounding context to interpret the evidence:
for example, a complete conditional branch/assertion, its enclosing method or
a coherent Markdown section/paragraph. Do not prefer a shorter passage merely
because it is shorter when that would make it ambiguous.

### AC-2 — Pinned source and exact ranges

Each rendered passage maps to the exact path and resolved revision used by
the request, has a well-defined inclusive line range, and matches the text
read from that immutable revision. Concurrent reads of the same path at two
different revisions cannot cross-contaminate workspace, body, range, digest
or provenance.

### AC-3 — Recoverable reservation, existing budgets and eviction

The initial passage target is 25% of the effective existing context budget.
It is a recoverable allocation target, not a rigid partition: unused capacity
returns to general context, and useful passages may use additional general
capacity when it is available. The final request remains within every existing
global/per-stage ceiling. Do not select or add content solely to fill the
target. Evictions are deterministic, justified and traceable; important
existing evidence is not systematically sacrificed for passage text. No
configuration default or runtime setting is increased, and no campaign to
optimize the 25% value is in scope.

### AC-4 — Provenance, trust and authorization coherence

The serialized projection preserves source identity, resolved revision,
canonical path, line range, artifact kind, provenance and the trust tier
assigned by Core. Every passage belongs to an evidence item in the pinned
canonical context, and its reference is in the applicable Core-issued
grounding allow-list. A passage outside file/story scope, from another
revision, with an excluded trust class, or without authorization is rejected
before its content can be projected or cited.

### AC-5 — Single representation and explicit outcomes

Passage text is represented once in the serialized context; range metadata
does not duplicate it. Bounded accounting distinguishes `AVAILABLE`,
`SELECTED`, `PASSAGE_LOCALIZED`, `PASSAGE_ADMITTED`, `PASSAGE_EVICTED`,
`PASSAGE_PROJECTED` and `PASSAGE_SERIALIZED`, as well as not-selected,
unavailable and authorization/scope rejection. These are separate states, not
interchangeable claims. Aggregate counts remain correct when detail rows hit
their cap. Historical `ContextLossLedger` snapshots remain readable.

### AC-6 — Versioned contract compatibility

If passage range or outcome fields alter a wire contract, Core and AI Engine
negotiate an explicit new projection/contract version and strict schemas
accept that version only. Existing v1/v2 projections and stored snapshots
remain readable and unchanged. Unsupported mixed-version combinations fail
closed with a bounded version diagnostic.

### AC-7 — Serialized-request proof, not usage inference

A provider-free capture at the existing serialized model-call boundary
demonstrates that the exact passage text, range, revision and trust metadata
are present in the request submitted to a mock provider. The test stores the
capture only in memory and asserts the exact serialized body. It does not
invoke an external provider, persist raw prompts/payloads, or classify the
passage as delivered to an external provider or consumed/used by the model.

### AC-8 — Required provider-free scenarios

Tests cover Q5 bis and Q8 bis using historical oracles as validation inputs;
an independent synthetic case; the Q7 negative control; same path at two
revisions with concurrent reads; out-of-scope and unauthorized evidence;
existing budget ceilings and eviction; overlapping/repeated passages;
trust/reference consistency; old snapshot compatibility; and passage presence
at the mock-provider boundary. Production behavior remains generic.

### AC-9 — Before/after accounting

At the same pinned revision, question, existing configuration and oracle
fixture, report before/after: selected artifacts; expected proofs actually
delivered; useful passage characters; duplicate/redundant representation;
serialized request bytes/characters; token estimates at comparable boundaries
and their measurement status; loss reasons; and any regressions on other
evidence. Estimates are labeled estimates, not provider measurements.
Provider-free gains are not described as live semantic-quality improvements
or actual provider cost savings.

### AC-10 — Negative control and boundary honesty

The Q7 oracle remains correctly qualified as `NOT_ESTABLISHED` on the same
evidence. The implementation and tests distinguish `PASSAGE_SERIALIZED` from
`MODEL_USE_UNKNOWN`; no acceptance criterion treats delivery alone as a
correct answer.

### AC-11 — No scope or governance expansion

No candidate retrieval/ranking, ADR weights, S4, semantic corpus, model,
provider, production configuration, budget ceiling, evaluation threshold,
Story 0280 result or Epic closure criterion changes. Story 0280 remains
`INCONCLUSIVE` and its result is not reclassified.

## Gates

The owner accepted the design and explicitly authorized provider-free
implementation subject to decisions D1–D9 recorded in this Story and its
Implementation Plan. Canonical registration, identity/status read-back and the
authorized `IN_PROGRESS` transition with the exact base SHA are required
before source changes. The accepted authorization does not permit provider
calls, a live campaign, deployment, lifecycle completion, or Git integration.
Story acceptance and Epic closure remain separate human decisions.

## Human Decisions Incorporated

- **D1:** initial 25% passage allocation is recoverable; capacity can flow in
  either direction within unchanged ceilings; no fill-to-target, no
  systematic sacrifice of important evidence, no percentage-optimization
  campaign.
- **D2:** passage discovery is generic, deterministic and limited to selected
  authorized artifacts; preserve coherent semantic units and necessary context.
- **D3:** test existing contracts before adding fields; `sca/v3` is allowed
  only if needed; v1/v2 snapshots remain immutable and readable; avoid
  duplicated passage text and any general SCA redesign.
- **D4:** distinguish availability, selection, localization, admission,
  eviction, projection and serialized-request presence. The simulated
  boundary proves neither external provider delivery nor model use.
- **D5:** measure expected-proof delivery, useful/redundant content, serialized
  request size, comparable token estimates, loss reasons and regressions.
  Provider estimates are not actual consumption.
- **D6:** the six-axis Epic roadmap is accepted. A future direct-repository
  versus DevLog-assisted investigation benchmark remains a product goal; the
  2026-12-04 architectural investigation is a possible reference case, not
  part of this Story.
- **D7–D9:** use the verified base/worktree, register and start canonically,
  reuse the applicable preflight without a new generation, run provider-free
  validation only, and preserve all explicit exclusions and Git/lifecycle
  boundaries.

## Governing Decisions and Related Work

- ADR-063 — Engineering Context Retrieval and Composition Architecture.
- ADR-067 — DevLog Engineering Story Context Agent.
- ADR-069 — Canonical Engineering Context Boundary.
- ADR-079 — Multi-Layer Context Budgets and Provider-Incomplete Diagnostics.
- Story 0280 — functional evaluation, verdict `INCONCLUSIVE`.
- Story 0276/0277/0279 — ADR excerpts and evaluation; their retrieval decisions
  remain unchanged.
- Stories 0178, 0209, 0210, 0220, 0230/0231, 0257–0259 and 0260/0265 as
  dependencies or adjacent response/retrieval work to reconcile during review.

## Human Technical Acceptance Record — 2026-12-04

The owner accepted the technical implementation for integration with an
explicit reservation:

- AC-1–AC-8, AC-10 and AC-11 are accepted on the provider-free evidence
  documented in `implementation-plan.md`.
- AC-9 remains `PARTIALLY_DEMONSTRATED`; it is not a complete pass. The
  reservation covers the absence of a historical quantified redundant-volume
  measurement, limited complementary-evidence regression coverage, and no
  measurement of actual provider consumption.
- The four evaluated scenarios total 36,995 estimated tokens before and
  37,579 after (**+584 estimated tokens, +1.58%**). This local comparison is
  limited to those scenarios and does not establish actual provider usage or
  exhaustive economic efficiency.
- Deeper economic characterization is deferred to the Epic's Product Value
  Validation roadmap axis. No new measurement campaign or optimization is
  included in this Story.
- Documentary verdict: `TECHNICAL_IMPLEMENTATION_ACCEPTED_WITH_RESERVATION`.
  This is not a lifecycle status and does not modify the acceptance criteria.
  The canonical lifecycle remains `IN_PROGRESS` until integration and a
  separate human closure decision. Story 0280 remains `INCONCLUSIVE`, and the
  Epic's official closure criteria remain unchanged.
