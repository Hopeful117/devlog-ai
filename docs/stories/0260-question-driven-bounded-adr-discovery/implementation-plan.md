# Story 0260 — Follow-up Implementation Plan

## Status

**APPROVED FOR IMPLEMENTATION — 2026-11-30. IMPLEMENTATION COMPLETE; PRODUCT ACCEPTANCE PENDING.**

This plan covers only the authorized correction to unintended embedding side
effects during question-only deterministic ADR discovery. It does not reopen
the lexical retrieval design or accept Story 0260.

## Scope

Preserve the bounded lexical index, five-document admission limit, context
budgets, Knowledge Floor, ranking/selection policies, grounding, and all
relation-based document behavior. Do not activate vector retrieval or change
Stories 0200–0206.

## Planned Changes

1. In `DocumentBodyCollector`, distinguish question-only ADR discovery from
   relationship-eligible ADR materialization using the existing
   `DocumentCandidate.questionDiscovered()` and
   `relationshipDiscovered()` provenance.
2. Publish `AdrDocumentProcessedEvent` for an ADR only when it is eligible via
   the existing relationship path. A question-only discovered/read document
   remains ordinary pinned documentary evidence but does not emit the indexing
   event. A document found by both routes retains relationship eligibility and
   emits at most one event.
3. Do not add a global event disable, change the listener/indexing service, or
   reuse `RETRIEVAL_SEMANTIC_ENABLED` as an indexing switch. This is a narrow
   correction at the point where a read-only question-discovery operation
   currently produces an unrelated indexing side effect.
4. During documentation reconciliation, add a bounded implementation note to
   Story 0260 recording that question-only deterministic discovery does not
   request embeddings, while relation-based indexing events remain unchanged.
   Do not rewrite or expand Story 0260's original acceptance criteria or status.

## Story 0205 Compatibility

Story 0205 describes ADR change detection and event-driven indexing as a
document-maintenance responsibility. The current implementation instead emits
`AdrDocumentProcessedEvent` while materializing any selected ADR and handles it
through an immediate `@EventListener` that calls the indexing service directly.

This plan preserves relationship-based ADR events and limits the correction to
question-only discovery reads, which are not document-change signals. It does
not redesign the event/queue contract or alter Stories 0200–0206. If
implementation inspection shows that question-only and relationship
eligibility cannot be distinguished reliably at the event boundary, stop and
report that conflict rather than suppressing legitimate events or introducing
a new global indexing mode.

## Validation

Run focused provider-free tests only:

- `AdrDocumentDiscoveryIndexTest` remains unchanged and proves deterministic,
  bounded, revision-scoped retrieval on temporary fixtures.
- Extend `DocumentBodyCollectorTest` to prove question-only discovery emits no
  `AdrDocumentProcessedEvent`; relation-discovered ADRs still emit it; and
  dual-discovered ADRs are deduplicated and preserve relationship behavior.
- Add an event-boundary assertion using mocks to prove the question-only path
  does not invoke `RetrievalDocumentIndexingService`/`EmbeddingClient`, while
  the existing relation path remains eligible for indexing. No real provider,
  database write, or embedding call is permitted.
- Run the targeted collector, discovery-index, and retrieval-listener tests;
  inspect `git diff --check`.

No full suite, live Core, project-repository indexing, or external provider is
required.

## Risks and Stop Conditions

- The current listener is synchronous and the indexing service may call the
  embedding client when the document hash is new; the semantic-query disabled
  flag does not prevent this.
- Do not claim that all Story-linked context construction is provider-free:
  relationship-eligible document events intentionally remain intact.
- Stop if preserving relationship events requires changing the approved
  Story 0205 event/queue contract or broadening the scope into a pipeline
  redesign.
- Lexical cross-language relevance remains unresolved by design; do not alter
  ranking, thresholds, or budgets in this plan.

## Approval Gate

Implementation is unauthorized until this exact plan is explicitly approved.
