# Story 0287 — Documentary Evidence Integrity

## Status and scope

Human-approved implementation scope. Reference revision: `38fd8aba1dff5913994e8ac14b04738fbe3097ca`. Story 0286 remains `COMPLETED`; ADR-088 remains `ACCEPTED`; operational verdict remains `DOCUMENTARY_LOOKUP_PARTIALLY_VALIDATED`.

A strict documentary lookup must distinguish the canonical DevLog lifecycle status of an Engineering Story from text in a historical Story file. Its freshness projection must also preserve the difference between a checkout and ingestion that match the served revision while the comparable Understanding baseline remains older.

Baseline instrumentation found the canonical Story in collector output, ranked candidates, selector output, both enrichment outputs, and the Core mapper's projected evidence. It was omitted only by MCP documentary delivery because the transport usability predicate did not admit structured `ENGINEERING_STORY` evidence without a passage. D1 therefore fixes that transport admission; D3 separately makes Core selection explicitly identity-driven rather than dependent on incidental ranking/floor order.

## Decisions

1. **D1 — Canonical Story evidence:** Admit a structured `ENGINEERING_STORY` without passage text only when identity/reference, Core provenance, canonical collector, trust tier and canonical status are all coherent. Preserve the target commit when present; never invent one. Do not equate current catalogue status with status at a historical SHA.
2. **D2 — Revision-scoped freshness:** Project the reconciled freshness checkpoints applicable to the revision actually served. Preserve `PARTIALLY_FRESH` when observation and ingestion match that revision but the comparable baseline is older. Do not transfer `CURRENT` or `PARTIALLY_FRESH` across revisions or sources. A historical resolved revision equal to baseline while observation is elsewhere projects `UNKNOWN / VERIFY_BASELINE`.
3. **D3 — Explicit context preservation:** In `DOCUMENTARY_STRICT`, a valid and authorized `storyId` explicitly identifies its canonical `ENGINEERING_STORY` for preservation through the existing Core selection/projection pipeline. Keep identified context conceptually distinct from discovered context without creating a second pipeline. This Story's rule applies only to the canonical Story named by `storyId`; it does not generally reserve files or other objects. Selection remains subject to authorization, project/scope, provenance, classification, evidence/token budgets and transport limits. No ranking bonus or post-projection injection.
4. Keep existing delivery bounds, counters, digest semantics, evidence order and historical admission paths. General ranking, weights, diversity, trust, budgets, public contracts, freshness policy and checkpoint persistence remain unchanged.
5. The provider-free integration must traverse MCP handler → HTTP → Core collection/ranking/selection/enrichment/projection → bounded MCP delivery and deliver both canonical Story status and a relevant accepted ADR passage. Historical file content remains an independent witness and cannot substitute for canonical status.
6. Preserve every Story 0286 acceptance criterion and provider-free oracle. Quality semantic evaluation remains `NOT_RUN`; Product Value Validation remains `NOT_EVALUATED`.

## Acceptance criteria

| ID | Required outcome |
|---|---|
| AC-287-01 | A canonical structured Story without passage or symbols is useful when identity, reference, Core source/collector, trust tier and any of `REGISTERED`, `IN_PROGRESS`, `COMPLETED` are valid. Preserve its target when present and never synthesize an absent target. |
| AC-287-02 | Qualification conditions are cumulative. Malformed or incoherent identity, status, source, collector, tier or supplied target do not gain the new structured admission. A noncanonical representation with the same reference does not gain it. Legitimate historical admission paths remain unchanged. |
| AC-287-03 | When canonical status is `COMPLETED` and the pinned Story file says `IN_PROGRESS`, deliver the canonical status and provenance separately; Git text cannot overwrite or impersonate it. |
| AC-287-04 | Oversized evidence does not block a later admissible proof. Preserve qualifications, valid JSON and the final 25,000 UTF-16-unit bound, including Unicode and escaping cases. |
| AC-287-05 | Preserve `selectedCount` and `contextDigest` for an identical Core projection. Apply the existing `projectedCount` semantics to distinct identities; returned plus omitted equals projected, partial counts only partial delivered representations, and sections cite delivered references only. |
| AC-287-06 | Independent checkpoints yield `CURRENT` for `R=O=B`, `PARTIALLY_FRESH` for `R=O=I≠B`, and `STALE` when ingestion and baseline lag `R=O`. Preserve source status, aggregate, guidance, warnings and revisions. |
| AC-287-07 | Unknown, no-baseline, historical, nonmatching-source and unavailable/incompatible checkout cases preserve uncertainty and do not silently promote freshness. Historical `R=B` while `O≠R` yields `UNKNOWN / VERIFY_BASELINE`. |
| AC-287-08 | Integrated MCP → HTTP → Core → MCP delivery contains canonical `ENGINEERING_STORY` `COMPLETED` with identity/provenance/target and an `ACCEPTED` ADR proof with relevant passage, path and revision. Historical `IN_PROGRESS` text cannot substitute. Generic competitors remain in the fixture. |
| AC-287-09 | Instrumented external boundaries show no forbidden invocation attributable to lookup: generation, embedding, analysis submission, investigation, ingestion, indexing or fetch/fallback. Report observation limits; do not claim universal absence from unobserved boundaries. |
| AC-287-10 | Preserve all 26 Story 0286 criteria and provider-free oracles without weakening historical fixtures, paths, budgets, or ADR-087 guarantees. Run applicable regressions for Stories 0282–0285. |
| AC-287-11 | A valid, authorized, explicitly requested canonical Story is preserved in Core selection and projection when it fits existing budgets. Generic competitors cannot silently displace it. |
| AC-287-12 | Lexical, documentary or partial representations do not silently replace the canonical `ENGINEERING_STORY` status; `STORY_DOCUMENT` and other representations remain distinct. |
| AC-287-13 | Unauthorized, wrong-project, invalid or unavailable Stories receive no preservation privilege and no fabricated evidence/status. Budget or transport impossibility remains an explicit, faithful insufficiency. |
| AC-287-14 | Preservation is strict-only, status-agnostic, identity-driven and has no score/ranking/global budget effect. Without `storyId`, no arbitrary Story receives the rule; existing complementary selection continues using remaining budgets. |

## Explicitly out of scope

No general ranking, S4, Query Understanding, budget, trust-boundary, public-contract or freshness-policy change; the explicitly scoped D3 selection preservation is the only selection change. No persistence, migration, index, ingestion, synchronization, deployment, accepted ADR change, Knowledge Provenance & Applicability implementation, semantic generation/provider/embedding call, or Product Value Validation.
