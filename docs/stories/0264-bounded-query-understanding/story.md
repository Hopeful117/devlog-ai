# Story 0264 — Bounded Query Understanding for Story Context

## Status

**NOT ACCEPTED — disposition recorded on 2026-12-26 by the human project owner.**

Recorded under decision D3 of the [epic closure
review](../../investigations/revue-cloture-agent-response-reliability.md), from existing
evidence only.

- **Integrated:** yes (`668bd09f`); provider-free tests passed.
- **Why it is not accepted:** the only live run ended in `FALLBACK` after a provider
  error (HTTP 400), so no benefit is demonstrated.
- **State:** disabled, and it stays disabled.
- **Functional validation:** deferred to Product Value Validation.
- **DevLog registry:** `IN_PROGRESS`, unchanged by this decision.

Earlier status, kept as history:

**IMPLEMENTED — functional acceptance pending**

The human project owner approved the Repository Analysis, Implementation Plan,
auxiliary persistence, additive migration V99, balanced fusion, and
implementation/testing on 2026-11-30. Technical finalization is authorized
subject to no blocking regression. This status does not constitute functional
acceptance.

This Story does not create a new Epic, reopen Story 0260, authorize real
provider calls, live AI tasks, embeddings, synchronization, deployment, pushes,
merges, or functional acceptance. A dedicated local commit is authorized;
integration into the shared workspace is not.

## Epic

- [Epic - Fiabiliser les reponses DevLog](../../epics/agent-response-reliability/epic.md)

## Problem

Question-driven Story Context requests can miss relevant documentary evidence
when the wording of the question differs from the wording of the canonical
documents. A bounded query-understanding step may provide a short
reformulation and a bounded list of search concepts before Core performs
document discovery. It must remain an auxiliary discovery aid, not an
autonomous agent, evidence source, grounding authority, or trusted knowledge
producer.

## Goal

For eligible question-driven Story Context Agent submissions, optionally obtain
a short structured query-understanding result from the existing ChatGPT OAuth
provider, perform deterministic original and enriched lexical discovery over
the same authorized scope, and construct the existing canonical snapshot from
the Core-owned result.

The capability is disabled by default and must be reversible without changing
other retrieval workflows or production budgets.

## Governing Artifacts

- ADR-006 — AI Proposal and Knowledge Promotion Workflow
- ADR-063 — Engineering Context Retrieval and Composition Architecture
- ADR-067 — DevLog Engineering Story Context Agent
- ADR-069 — Canonical Engineering Context Boundary
- ADR-079 — Multi-Layer Context Budgets and Provider-Incomplete Diagnostics
- ADR-080 — Hybrid Retrieval Architecture
- Story 0112 — DevLog Engineering Story Context Agent
- Story 0177 — Evaluate Hybrid Retrieval for Story Context
- Story 0201 — Lexical Full-Text Search
- Story 0204 — Hybrid Fusion: RRF Integration
- Story 0226 — Durable AI Task Lifecycle and Timeout Recovery
- Story 0260 — referenced only as an existing bounded work item; its scope is
  not changed by this Story

## Design Corrections

### A — Probabilistic output and deterministic metadata

The AI Engine receives only the original question and the authorized
query-understanding instructions. It receives no project document, context
pack, repository content, or embedding input.

The AI Engine may generate only:

- one bounded reformulation;
- a bounded list of bounded search concepts.

It must not generate a digest, version, correlation identifier, provenance,
scope, evidence reference, or other technical metadata. Core deterministically
produces and validates the contract version, question digest, correlation
identity, provenance, and all scope/revision bindings. Core verifies that the
result is bound to the original question.

Generated reformulations and concepts are query hints only. They are never
evidence, citations, grounding references, facts, or trusted knowledge.

### B — Balanced fusion policy

The human approved balanced interleaving of the original and enriched lexical
ranked lists instead of the candidate weighted RRF policy. The implementation
must preserve deterministic canonical-identity deduplication and ordering.
Weighted RRF remains available only as a comparison candidate; it is not the
production policy. The implementation report must state which materialization
observations were and were not validated.

The bounded validation is expected to establish that:

- the original search contributes effectively;
- enriched search can admit newly discovered documents;
- observed gains are not neutralized;
- documentary regressions are bounded;
- candidates are deduplicated by canonical identity; and
- equal inputs produce deterministic output.

The observation must include effective materialization under current budgets.
It must not optimize only for ADR-006 or ADR-067, create a new benchmark, or
run an exhaustive parameter campaign. `RetrievalFusionService`, lexical and
semantic RRF parameters, document budgets, admission ceilings, Knowledge Floor,
and existing hybrid retrieval behavior are not modified by this Story.

### C — Lifecycle and immutability

Core must authorize eligibility and reserve the idempotent query-understanding
execution before provider invocation and before quota consumption. Repeated
requests with the same compatible idempotency key must reuse the same
reservation/result; conflicting payloads must fail closed. Concurrent
submissions must not create duplicate provider work.

The implementation must preserve authorization ordering, concurrency guarantees,
revision consistency, existing `AiTask` business states, immutable canonical
snapshot semantics, and existing context/projection/question digests. It must
not repurpose a business state or make the canonical snapshot mutable to avoid
a migration. If the current structure cannot satisfy these invariants, the
Repository Analysis must identify the minimal structural change and stop for
human resolution before implementation.

## Scope

### In scope

- Reversible, disabled-by-default Core feature activation.
- Eligibility limited to question-driven Story Context Agent submissions.
- Pre-provider authorization and idempotent reservation.
- Short structured AI query-understanding contract using the existing ChatGPT
  OAuth provider and existing structured-generation mechanisms.
- Deterministic validation, original-question binding, bounded output limits,
  timeout and invalid-output handling, with no autonomous LLM retry.
- Original lexical search and enriched lexical search over the same authorized
  project/source/revision scope.
- Deterministic weighted fusion candidate, canonical-identity deduplication,
  provenance of both query paths, and construction of the existing canonical
  final snapshot.
- Original lexical fallback when query understanding is disabled, unavailable,
  timed out, rejected, invalid, or ineligible.
- Auxiliary persistence/representation consistent with existing immutable
  execution snapshots, without promoting generated data to evidence or trust.
- Deterministic tests for lifecycle, concurrency, idempotence, isolation,
  fallback, fusion, immutability, question fidelity, and grounding separation.

### Out of scope

- New Epic, autonomous agent loop, follow-up retrieval loop, or generic agent
  framework.
- Documents, ContextPack, repository access, database access, embeddings, or
  vector search in the AI Engine.
- Any provider other than the existing ChatGPT OAuth provider.
- Autonomous LLM retries or fallback to a paid provider.
- Changes to existing retrieval fusion services, lexical/semantic RRF
  parameters, document budgets, admission ceilings, Knowledge Floor, grounding
  rules, investigation mechanisms, or non-Story-Context workflows.
- New benchmark, exhaustive optimization campaign, real provider call, real
  AiTask, synchronization, deployment, checkpoint mutation, or live evaluation.
- Treating reformulations/concepts as evidence, citability, grounding support,
  or trusted knowledge.

## Core / AI Engine Contract

Core sends a versioned, bounded query-understanding request containing the
original question and only the instructions and execution identity needed by
the authorized provider call. Technical metadata is Core-owned.

AI Engine returns a strict, short structured result containing only:

```text
reformulation: bounded string
concepts: bounded ordered list of bounded strings
```

Core rejects malformed, oversized, empty, question-mismatched, or otherwise
unauthorized output. The result is stored, when required for execution
provenance, as non-trusted auxiliary execution data, not as a citable context
item.

## Acceptance Criteria

### AC-1 — Eligibility and kill switch

The feature is disabled by default, can be enabled and disabled without schema
or code rollback, runs only for eligible question-driven Story Context Agent
requests, and never invokes a provider for other workflows or ineligible
requests.

### AC-2 — Deterministic contract boundary

The AI Engine output contains only the bounded reformulation and concepts.
Digests, contract version, correlation identifiers, scope, revision and
provenance are generated by Core. Core validates binding to the exact original
question and rejects malformed or over-limit output.

### AC-3 — Safe reservation and idempotence

Authorization occurs before quota consumption and provider invocation.
Compatible repeated submissions reuse one reservation/result; conflicting
idempotency payloads fail closed; concurrent submissions cannot cause duplicate
provider work; interruption after provider start, timeout, and ambiguous
completion preserve existing task semantics and do not trigger an ambiguous
retry.

### AC-4 — Same-scope double lexical discovery

Original and enriched lexical searches use the same authorized project, source,
revision, trust, and currentness scope. No enriched term can broaden scope or
become a grounding reference.

### AC-5 — Fusion validation and determinism

The three existing questions and reformulations are used to validate the
candidate 2:1 weighted RRF/constant-60 policy before parameters are fixed.
Results demonstrate original-search contribution, enriched-document admission,
non-neutralized gains, bounded documentary regressions, canonical
identity-based deduplication, and deterministic materialization under current
budgets. Existing retrieval services and parameters remain unchanged.

### AC-6 — Fallback and failure behavior

Disabled, unauthorized, unavailable, invalid, timed-out, or interrupted query
understanding falls back to the original lexical search without broadening
scope, retrying ambiguously, or changing the canonical question.

### AC-7 — Snapshot and provenance integrity

The canonical snapshot remains immutable and preserves existing question,
context, projection, and execution digests. Auxiliary query-understanding
data records bounded deterministic provenance and is never exposed as evidence,
citable reference, grounding support, or trusted knowledge.

### AC-8 — Isolation and concurrency

Tests prove project/source/revision isolation, concurrent submission behavior,
idempotency-key conflict handling, authorization ordering, and absence of calls
in non-eligible workflows.

### AC-9 — Deterministic validation coverage

Existing test infrastructure covers timeout, invalid output, fallback, kill
switch, no autonomous retry, no embeddings, no real provider call, question
fidelity, canonical deduplication, snapshot immutability, and grounding
separation. No new harness is created.

### AC-10 — Existing behavior preserved

Document budgets, admission ceilings, Knowledge Floor, existing lexical and
hybrid fusion, investigation workflows, grounding rules, trust guarantees, and
all non-eligible retrieval workflows remain unchanged and their existing tests
continue to pass.

## Required Human Decisions Before Implementation

1. Approve the Repository Analysis for this Story.
2. Approve the Implementation Plan.
3. Resolve any structural incompatibility found between pre-provider
   reservation and the existing immutable `AiTask`/snapshot model before code
   changes.
4. Approve the final implementation through the existing acceptance workflow.

## Non-Authorization Notice

Implementation is authorized by the human approval recorded above. Functional
acceptance remains a separate human gate.

## Operational Observation Record — 2026-12-01

The single operational observation authorized through Story 0265 is complete.
It does not establish functional acceptance for this Story:

- Query Understanding execution `963d82af-5958-4356-a892-0d7fee83a2df`
  ended in `FALLBACK` with `QUERY_UNDERSTANDING_PROVIDER_FAILURE` after
  1.129 seconds. The recorded response was HTTP 400, `Invalid HTTP request
  received.` No reformulation or concepts were accepted. The original-query
  fallback completed the final analysis.
- A provider attempt had started. Available evidence does not establish whether
  an auxiliary remote generation occurred; do not infer that it did not.
- The result did not demonstrate a qualitative retrieval improvement.
- Query Understanding was disabled again after the observation. No embedding,
  investigation action, ingestion, or checkpoint change was made.

See the shared campaign record in [Story 0265](../0265-canonical-story-agent-execution-and-explicit-reanalysis/story.md)
and the [Epic](../../epics/agent-response-reliability/epic.md) for the
revision and operation-state anomalies. Functional acceptance remains pending.
