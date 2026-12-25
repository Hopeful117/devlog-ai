# Story 0283 — Implementation Plan

**Accepted and authorized for implementation — 2026-12-05.** The owner
approved the [repository analysis](repository-analysis.md),
[ADR-086](../../decisions/ADR-086.md), AC-1–AC-8, and this sequence and matrix.

- **D1 — Allocation under saturation.** Preserve mandatory knowledge and
  grounding. Aim for one usable unit per explicit file before further units
  or optional generic bodies. Reuse existing relevance, then break ties by
  canonical identity; report the limiting resource and exclusion reason,
  returning unused reservations. No new scores or full-delivery guarantee.
  *Amended 2026-12-25 for discovered files, with step 3 of section 2: ranking and
  allocation use the score discovery already computes. See the
  [corrective Story](../bugfix-discovery-relevance-delivery/story.md).*
- **D2 — Compatibility.** No new wire contract is authorized. Stop affected
  work and seek human approval for versioning if historical compatibility
  cannot be preserved.
- **D3 — Implementation preflight.** The owner separately authorized a
  documented read-only preflight using the accepted design, applicable ADRs,
  pinned code and Q5 bis snapshot. No Story Agent call. This exception is
  limited to Story 0283 and does not change general preflight policy.

## 1. Freeze the comparison and the admissible scope

- Start from the approved revision and pin all fixtures. Record the current
  candidates, selected items, missing bodies, typed references, passage
  bytes, full serialized request bytes and local token estimates before any
  behavior change. Freeze expected evidence units independently of the
  implementation. Reuse historical Q5 bis, Q8 bis and Q7 oracles; preserve
  them as evaluation-only inputs.
- Define the effective search set as the intersection of existing Core
  authorization, resolved source/revision, eligible file kinds, and any
  applicable requested paths. Distinguish an exact file request from a
  directory search boundary. An authorization failure or absent revision
  never falls back to current checkout or another source. Reuse secure
  canonical path and content-reader checks; enforce scope before any
  content read, and again at candidate and projection boundaries.
- Freeze the existing effective per-file, aggregate read, file and time
  bounds for the chosen scan path. The collector's 40 file-candidate cap,
  200 requested-read cap and 96,000-byte per-file gate are existing bounds,
  not additive discovery allowances. Share the effective limits with work
  already performed on the same path; use stricter internal limits when
  necessary. Capture count/byte/time omissions. Do not copy the ADR index's
  limits into an independent non-ADR pool.

## 2. Add a bounded candidate path in Core

1. Follow the normal Story Agent and EngineeringContext entry points through
   `StoryContextPreparationService`/`EngineeringContextFacadeImpl` to
   `ContextRequest.question`. Keep the intent objective, guidance and the
   explicit question distinct. Legacy/no-question paths produce no new
   candidates and retain their current behavior. No new transport or intent.
2. Extend the existing revision-scoped repository collector path. Within
   authorized eligibility, reuse bounded inventory, canonical path and
   lexical/content matching primitives. Check question terms, exact symbols
   and text signals in a bounded subset even when the file path is neutral.
   Record why a candidate was nominated and which bound stopped a search.
   Treat matches as candidate hints; avoid full body materialization for the
   context before selection.
3. Nominate the candidate before `RepositoryContextEngine` ranks and selects.
   Deduplicate by canonical source/path/revision and evidence identity under
   existing rules; retain discovery channels and required typed references
   without replicating the body merely to represent different views. Keep the
   current ranker, weights, diversity, S4 and ADR-only semantic channel. Do not
   call `SEARCH_EVIDENCE` or introduce a follow-up.

## 3. Preserve a minimal path from selected artifact to intact body

1. At admission/allocation, account for authorized exact-file targets before
   optional generic body allocations. Preserve existing mandatory knowledge
   floors and the shared ceilings. Allocate opportunities across exact
   targets first where feasible (one usable unit per target before extra
   units from the same file). Prefer deterministic allocation rather than a
   full-body guarantee. If targets exhaust the ceiling, report which were
   excluded and where; return unused reservations to general enrichment.
2. Extend the locator/admission path to choose complete, bounded source units.
   Start with structures the existing readers can reliably identify: a
   Markdown paragraph or continued list item, a table row with the header
   needed to interpret it, a declaration and bounded body, or a test
   assertion with the local setup it depends on. Fragmented spans keep their
   own ranges. Re-evaluate the **whole** unit against character and token
   capacity, including metadata and separators. If it does not fit, choose
   a smaller independently meaningful unit or omit it with a typed reason.
   Do not truncate at a line or token boundary and claim the original unit
   survived. Where boundaries cannot be determined reliably, account for
   that limit explicitly; do not infer general semantic equivalence.
3. Reconcile preloaded and new bodies via the existing enricher and budget
   accounting. Reuse a single materialized passage across references where
   the contract already permits, and prefer removing duplicate/optional
   generic material to dropping complementary units. Measure the complete
   serialized request including scope, context, grounding, metadata and
   prompt instructions; a reduction in one field alone is not success.
   Preserve the completion-policy classifier and fail-closed output limit.

## 4. Carry evidence and loss outcomes through existing contracts

Use the candidate identity and current loss/diagnostic facilities to link
discovery, candidacy, selection, admitted ranges and projection. Distinguish
ineligible or unavailable, not searched because of a cap, no match in the
searched set, not selected, file opportunity exhausted, character limit,
token limit, no complete supported unit, evicted and projected. Aggregate
discard counts and include bounded details for exact targets and material
losses. Do not emit inaccessible paths or raw search/prompt text in new
diagnostics.

`StoryContextAgentProjectionV1` and `ContextLossLedger` remain Core-owned.
Reuse existing fields or internal diagnostics if sufficient; do not add
unknown fields to a strict historical projection. If a necessary wire change
cannot be expressed compatibly, stop for a scoped versioning decision and
test explicit reader compatibility before adoption. Keep persisted old
snapshots unchanged. The mock records the evidence at the serialized
AI Engine/provider-double boundary; report live visibility as unknown unless
measured separately.

## 5. Provider-free verification matrix

| Fixture | Required observations |
|---|---|
| Independent pinned repository: implementation, test and Markdown explain a boundary whose terms are absent from filenames | Capture baseline absence of at least one relevant **candidate**. A question match nominates it, existing selection admits it, and exact useful ranges reach the mock. Vary only the question with fixed intent and guidance. Include a same-named sibling outside scope and a second revision with different content. |
| Delivery under pressure | Mix exact-file targets, a requested directory, generic preloads and duplicate references. Show target content delivery where it fits, deterministic stage-specific exclusions where it does not, and reserve return. Exercise file count separately from character and token exhaustion. Repeat to prove stable ordering. |
| Semantic integrity | A two-line qualification reverses the possible interpretation; a table row needs its header; code/test needs its local setup. Assert exact content/ranges with sufficient budget and explicit omission if even one usable unit cannot fit. Never silently turn a quotation into a stronger claim. |
| Historical regressions | Q5 bis: check the report result table and qualification and the complementary Story outcome against the frozen oracle. Q8 bis: check code and test traces. Q7/no evidence: explicit absence and no invented dependency. A loss reason is evidence of honest accounting, not equivalent to a delivered required unit. Replay old `sca/v1`–`sca/v3` contracts and the no-question path. |
| Scope, grounding and consumption | Reject traversal, symlink escapes, revision/source mismatch and unadmitted references. Keep trust tiers unchanged and reject unsupported causal promotion in the existing validation path. Assert no provider, embedding, extra retrieval turn, index or ingestion calls for the new channel. |
| Volume and cost visibility | Same scoped localized request at baseline and candidate: compare judged-useful coverage, useful UTF-8 bytes and estimated tokens, total projected and full mock-request bytes, estimate, loss reasons and observed local discovery work. Require more frozen required evidence at no greater total request bytes on the filler fixture. Report regressions transparently on the remaining cases. |

Use the existing Core collector/selector/enricher and pinned-revision
integration tests, Story 0282 composition and mock boundary tests, and existing
Python wire/grounding compatibility checks. After authorization, run targeted
tests first, then the affected provider-free suites and applicable repository
quality checks. Record execution in the [implementation report](implementation-report.md).
Test-double validation does not demonstrate quality, latency or cost of
actual model responses.
