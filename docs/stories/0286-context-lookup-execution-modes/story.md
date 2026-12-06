# Story 0286 — Context Lookup & Execution Modes

## Status and scope

Analysis and design approved; implementation authorized with the mandatory refinements below. Reference and base: `d64019492b25ca29c32cb4a539428e529ebb510b`. Technical acceptance and integration are separate gates.

Coding agents need to consult existing evidence without automatically asking DevLog to interpret it. The existing lookup can invoke embedding and MCP can omit every proof while retaining Core's selection count. This Story adds an explicit strict documentary lookup and a bounded, useful MCP representation of that lookup.

## Decisions

1. **D1 — Modes:** Context Lookup reads existing evidence; Context Analysis interprets authorized context (prefer one-shot where sufficient); Agent Investigation obtains complementary evidence under existing controls. The latter two keep their existing entry points.
2. **D2 — Strict execution:** `executionMode=DOCUMENTARY_STRICT` is opt-in. Use `get_documentary_engineering_context` in MCP and the strict-only versioned Core route, never the historical lookup tool or route. Verify Core's applied-mode attestation. No generation, embedding, analysis submission, investigation action, ingestion, indexing, global configuration change, implicit escalation or fallback.
3. **D3 — Shared Core:** Reuse authorization, revision handling, evidence collection, ranking, selection, enrichment and trust projection. Admit explicitly compatible components only. Omit optional incompatible channels with diagnostics; fail closed when a required capability cannot run safely.
4. **D4 — Delivery:** Distinguish candidates, Core selection and transport delivery. Strict MCP returns valid JSON within 25,000 Java string characters (UTF-16 code units), including diagnostics. Preserve proof identity, provenance, trust, and necessary qualifications. Skip an oversized proof and try the next in Core order. Preserve existing counters and digest semantics.
5. **D5 — Preflight:** Prepare a policy proposal. Adoption requires integration, availability, validation in the target runtime and explicit human authorization.
6. **D6 — No escalation:** Direct analysis or investigation is allowed only when separately requested and authorized; lookup never starts either.
7. **D7 — Compatibility:** Preserve historical paths, consumers, results and the guarantees of Stories 0282–0285 and ADR-006/063/066/067/087.
8. **D8 — Boundaries:** No temporal applicability engine, invalidation, `claimSupport` consolidation, new memory or index, ranking/S4/Query Understanding changes, or Product Value Validation.

## Acceptance criteria

| ID | Required outcome |
|---|---|
| AC-01 | Explicit strict lookup works with or without a question. |
| AC-02 | The guarantee is independent of both global semantic channel settings. |
| AC-03 | No generation or embedding boundary is invoked, with providers configured or unavailable. |
| AC-04 | No analysis submission or investigation action occurs; no ingestion or indexing is triggered. |
| AC-05 | Errors or empty results do not trigger a fallback. |
| AC-06 | Inability to apply or confirm the guarantee fails closed with a structured error. |
| AC-07 | Only Core attests the applied mode; a missing or inconsistent attestation is rejected. |
| AC-08 | Project identity, requested/resolved repository revision and knowledge revision/freshness are distinct and explicit. |
| AC-09 | Delivered evidence preserves identity, references, provenance, trust and necessary qualifications. |
| AC-10 | Strict MCP success and error JSON obey the final serialized 25,000-character limit. |
| AC-11 | `selectedCount` retains its Core meaning; returned and omitted evidence identities are accounted separately. |
| AC-12 | Content omissions are visible; evidence and section occurrences are consistent and a partial representation is identified. |
| AC-13 | No useful evidence delivered is diagnostic, not proof of absence. |
| AC-14 | Deliver at least one useful proof if it and the mandatory envelope fit; document why if none fits. Do not silently shorten passages or count pointer-only evidence as useful. |
| AC-15 | If the mandatory envelope cannot fit, emit a bounded structured error. |
| AC-16 | Historical no-mode requests retain their behavior. |
| AC-17 | Historical analysis and investigation, including ADR-087 semantics, remain unchanged. |
| AC-18 | Historical context digests retain their original scope, distinct from delivery. |
| AC-19 | Core budgets, historical ceilings, oracles, fixtures and digests are unchanged. |
| AC-20 | A provider-free integration scenario crosses MCP, HTTP, Core selection and projection and the bounded response. |
| AC-21 | Technical non-invocation, documentary usability and semantic quality are reported separately; semantic quality and product value remain `NOT_RUN` / `NOT_EVALUATED`. |
| AC-22 | Preflight proposals are not applied before runtime validation and human authorization. |
| AC-23 | An old Core never receives a strict request on a route capable of legacy generation or embedding. |
| AC-24 | New or undeclared collectors cannot silently run on the strict path. |
| AC-25 | An oversized proof does not block a later admissible proof; counts, omissions, order and qualifications remain coherent. |
| AC-26 | Missing, incompatible or stale capability information never permits legacy fallback. |

See [implementation plan](implementation-plan.md) and [ADR-088](../../decisions/ADR-088.md).
