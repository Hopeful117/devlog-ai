# Story 0283 — Question-Driven Evidence Discovery

## Status

**TECHNICALLY ACCEPTED — 2026-12-26 by the human project owner.**

Recorded under decision D3 of the [epic closure
review](../../investigations/revue-cloture-agent-response-reliability.md), from existing
evidence only.

- **Evidence:** integrated by PR 291 (`1c23cb12`); acceptance verdicts are in the
  implementation report. The registry status quoted below is outdated.
- **Limits:** verdicts cover the frozen provider-free scope; later corrections changed
  ranking and allocation.
- **Functional validation:** one real question on 2026-12-26; the rest is deferred to
  Product Value Validation.
- **DevLog registry:** `COMPLETED`, unchanged by this decision.

Earlier status, kept as history:

**Design accepted; implementation authorized by the owner.** Base:
`aef835b6f1aab79ad0abbd4baf6c532dd07a5d05`.
DevLog Story `9a3b5cbf-8217-481e-8b18-59e8e47cfb83`, `IN_PROGRESS`.
[Epic: Agent Response Reliability](../../epics/agent-response-reliability/epic.md).

## Objective

For an explicit engineering question, let Java Core discover relevant code,
test and documentary evidence within the authorized repository revision, and
deliver enough intact, traceable evidence to make the discovery useful within
existing ceilings. If a necessary artifact cannot be delivered, report the
stage and reason rather than letting a citation or filename imply its body was
available.

## Why this increment

Story 0260 adds question-driven ADR discovery; Story 0282 delivers passages from
artifacts that already entered selection. Q5 bis shows that discovery and
delivery are independent: both requested files entered selection, but one lost
its content and the other lost a qualification across a passage boundary. Q5
bis does not, by itself, demonstrate a discovery miss. An independent fixture
must prove that the proposed discovery reaches evidence previously absent from
the candidate set.

The [repository analysis](repository-analysis.md) records the Q5 bis evidence
and limits. Story 0282 remains `COMPLETED`, AC-9
`PARTIALLY_DEMONSTRATED`, and the Story 0280 evaluation `INCONCLUSIVE`.

## Approved scope

- Preserve the explicit question as an information-need signal distinct from
  intent, guidance, authorization and Story relationships. Reuse the existing
  Core request path.
- Add bounded deterministic candidate discovery for eligible tracked source,
  test and documentation files within resolved path scope. For non-ADR
  documentation, begin with explicitly requested authorized files or
  directories, or existing eligible Story relations. Use existing candidate
  identity, ranking, selection and typed grounding.
- Establish continuity from candidate to projection: take an explicit content
  allocation decision for each authorized exact-file request; share the
  existing file, character and token limits across targeted and general
  enrichment. A requested directory bounds a search, rather than promising a
  body for every descendant.
- Deliver intact, source-locatable units, or explain why an intact unit did
  not fit. Account for discovery, rejection and projection losses separately.
  Remove redundant text and optional generic bodies before sacrificing useful
  complementary units, while retaining mandatory knowledge and grounding
  requirements.

The [implementation plan](implementation-plan.md) records the approved sequence
and decisions D1–D3. [ADR-086](../../decisions/ADR-086.md) covers the limited
documentation extension; the existing ADR channels are unchanged.
Provider-free results are recorded in the [implementation report](implementation-report.md).

## Acceptance criteria

All criteria are provider-free and compare against a pinned baseline using the
same inputs, corpus and configured ceilings unless the fixture is explicitly
testing a revision or question change.

| ID | Criterion |
|---|---|
| AC-1 | With the same intent, guidance and authorized scope, changing only the explicit question changes the relevant discovery results on a contrasting pair of questions. At least one relevant artifact absent from the baseline **candidate set** is discovered and nominated. Blank/no-question paths preserve existing behavior. |
| AC-2 | Source, test and eligible Markdown are exercised. Candidate, materialized content and grounding resolve to the same authorized source, normalized path and pinned revision. Forbidden paths, symlink escapes, unrelated sources and content found only at another revision never reach selection or grounding. |
| AC-3 | For a fitting fixture, newly discovered evidence traverses existing selection, content admission and serialization; a provider-free test double observes its exact ranges, text and reference. For a non-fitting fixture, the trace identifies the stage and reason; discovery or a valid reference alone does not count as delivery. |
| AC-4 | Under file, character and token pressure, authorized exact-file requests get an explicit terminal content outcome, including those absent before selection. Where the required units fit together, generic preloads cannot crowd them out. Where they do not, omissions are deterministic, distinguish the limiting resource, and do not silently substitute unrelated or older content. |
| AC-5 | Preserve complete supported units, including a split qualification and a table row with its required headers or a test assertion with its setup. If no complete unit fits or its boundaries cannot be determined, omit it with a reason; no partial unit is presented as complete. Noncontiguous units retain separate exact ranges. |
| AC-6 | A bounded, text-free trace distinguishes unavailable, not searched or not discovered, discovered, not selected, selected without body, admitted, evicted and projected. It exposes caps, material reasons and reserve used/released. Typed grounding and trust remain unchanged; unsupported causal language is not asserted by the fixture output or accepted as a demonstrated relation. |
| AC-7 | Run existing targeted-delivery and historical-contract checks; replay Q5 bis and Q8 bis as regressions using their existing oracles, and include Q7 or an equivalent no-evidence case. A separate scenario exercises new discovery across code, tests and docs without any Q5/Q8 identities, paths or terms in runtime logic. |
| AC-8 | Report judged-useful evidence units, their UTF-8 bytes and local token estimates, alongside total projection and full serialized mock-request bytes and input estimates. On a localized-question fixture with duplicate/generic filler, deliver more of the frozen required evidence at no greater total request bytes than baseline. No configured context, read or generation ceiling increases. |

## Out of scope

New indexes, RAG, embedding calls for the new channel, search infrastructure,
scope expansion, ranking weights, S4, Query Understanding, semantic retrieval
configuration, multi-turn investigation, new trust or lifecycle rules, and
raising any budget. No live run is authorized.

Provider-free acceptance can demonstrate delivery through the serialized test
boundary. It cannot establish model attention, live answer quality, production
latency or economic benefit. Any such claim needs separately authorized
evidence. The Epic's closure criteria are unchanged.
