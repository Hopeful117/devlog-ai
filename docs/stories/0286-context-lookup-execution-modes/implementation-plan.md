# Story 0286 — Approved implementation plan

## Documentary preflight

`DEVLOG_PREFLIGHT_MODE: DOCUMENTARY_EXCEPTION` · `HUMAN_AUTHORIZATION: EXPLICIT` ·
`SCOPE: STORY_0286_IMPLEMENTATION` · `STORY_AGENT_EXECUTED: false`.

Explicit human exception, limited to Story 0286 implementation. Requested revision `d64019492b25ca29c32cb4a539428e529ebb510b` was confirmed as `main` and as the dedicated worktree base. `resolve_engineering_story` found no Story 0286 and confirmed Story 0285 `COMPLETED` at that revision. ADR-088 and the Story path were absent from the pinned tree. No Story Agent or `EngineeringContext` was executed: independent per-request non-embedding cannot be established on the historical runtime. No new freshness, coverage or trust projection was obtained; source analysis uses the pinned tree.

## Sequence

1. **Wire and lifecycle.** Independently verified on DevLog: Story `a490608a-51ad-459d-9faa-54e3fad539a4`, `IN_PROGRESS`, base `d64019492b25ca29c32cb4a539428e529ebb510b`. Freeze independent acceptance oracles. Use a distinct strict-only MCP operation and dedicated versioned REST route, each requiring the exact strict mode. Native REST callers must use that route too. Verify Core's attestation and return bounded structured errors. Neither client uses legacy lookup as a compatibility check.
2. **Execution.** Propagate the constraint through the existing Core context path. Explicitly admit deterministic collectors; inspect nested ADR discovery, enrichment, local revision resolution, downstream adapters, fallback and background side effects. Keep semantic settings and legacy execution unchanged. Omit optional incompatible channels visibly; fail closed on missing mandatory prerequisites.
3. **Transport.** Serialize the final JSON to measure its exact length. Preserve minimum metadata, reserve room for diagnostics, avoid duplicated proof content, and scan evidence in Core order without stopping at an oversized item. Keep delivered proofs intact or mark an explicitly safe partial representation; preserve provenance and qualifications. If the envelope alone does not fit, emit a small structured error. Maintain Core selection and digest unchanged.
4. **Validation.** Start with independent fixtures and focused tests, including old and incompatible Core, then traverse MCP → HTTP → Core → selection → projection. Enable both semantic channels in the test runtime and count generation, embedding, analysis submission, investigation and ingestion/indexing triggers. Run affected Maven suites sequentially when they share artifacts and preserve the historical Story 0282–0285 checks and ADR-087 verdict.
5. **Documentation and review.** Reconcile supported contracts; report each of the 26 criteria, counts, sizes and actual test outcomes. Prepare but do not adopt the preflight policy. Keep the Story `IN_PROGRESS` and await review without committing or integrating.

## Proposed preflight policy — not in force

For AGENTS.md: retain mandatory preflight where applicable. Select strict lookup when the consumer can interpret existing evidence; permit direct authorized Analysis or Investigation when needed. Continue only when the requested project/revision, applied mode, relevant provenance and artifacts are confirmed and coverage/freshness limitations do not affect the action. Narrow scope with a further lookup if useful. Stop on unsupported guarantees, unresolved prerequisites or material contradictions unless a separately authorized capability can resolve them. Never escalate automatically.

For `devlog-context`: record mode requested/applied, project, requested/resolved revision, knowledge freshness, references/trust, coverage, selected/delivered counts, warnings and why the evidence suffices or not. For a separately authorized analysis/investigation preserve the existing asynchronous task and authorization workflow. Transport success and raw candidate counts are not sufficiency evidence. Apply neither change before integration, runtime availability, runtime verification and explicit human authorization.

## Roadmap

1. Context Lookup & Execution Modes.
2. Knowledge Provenance & Applicability.
3. Human-Guided Knowledge Consolidation.
4. Knowledge Reuse & Targeted Investigation.

Product Value Validation follows separately.
