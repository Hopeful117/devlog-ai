# Story 0273 — Implementation Plan

**Proposed, not authorized.** It assumes the recommended options P1–P5.

## Phase A — no provider call

### Step A1 — Admission shortfall (D1)

- Collector test with the real ADR files at `8d222f4c` (test resources or a
  workspace fixture) and the Story 0272 P01 rankings (lexical full list,
  semantic top 10) injected through mocks; assert which candidates are
  admitted and why.
- Extend `AdrDiscoveryTrace` with `admissions`: for each fused ADR up to the
  cap, `ADMITTED`, `SKIPPED:<reader reason>`, `UNAVAILABLE` or
  `BUDGET_EXHAUSTED`. Capture v2 stays compatible (new optional field); the
  harness reports the reasons.
- If the shortfall is a defect (for example a budget or limit applied twice),
  fix it within the existing ADR-079 values and record the cause in the Story.

### Step A2 — Bounded fusion input (D2)

- `DocumentBodyCollector`: pass `lexicalRankedAdrReferences` cut to the first
  `devlog.retrieval.fusion.lexical-depth` entries (default 10) to
  `fuseReferences`; keep every lexical hit as a candidate.
- Property in `application.properties` and Compose
  (`RETRIEVAL_FUSION_LEXICAL_DEPTH`, default 10); `ComposeRetrievalDefaultsTest`.
- Tests: depth 10 changes the P01-like order so that a strong semantic hit
  with a weak lexical rank comes first; lexical-only candidates are still
  admitted when slots remain; no semantic hits → unchanged order.

### Step A3 — Semantic floor (D3)

- After the priority sort, if the top semantic hit has distance ≤
  `devlog.retrieval.fusion.semantic-floor-distance` (default 0.30) and is not
  among the admitted candidates, it replaces the lowest-ranked admitted ADR.
- Property and Compose variable (`RETRIEVAL_FUSION_SEMANTIC_FLOOR_DISTANCE`);
  `0` disables.
- Tests: floor admits the hit; floor 0 equals D2 alone; a hit above the floor
  is not forced; no semantic hits → no effect.

### Step A4 — Verification

Focused tests, then the full suites one at a time (backend, MCP, AI Engine).

## Phase B — measuring run (separate authorization)

1. Merge Phase A; build and redeploy the backend (backup, env diff), capture
   on in the local overlay only.
2. Ensure ADR coverage is `COMPLETE` at the merge revision (expected 0
   provider calls).
3. Send the 24 frozen gold questions through
   `get_engineering_context(question, revision)`, sequentially.
4. Run the harness; compare with the Story 0272 run 1 result; apply the D4
   rule; write `docs/evaluation/story-0273-adr-hybrid-composition-report.md`
   and commit the reduced captures.
5. Turn capture off, redeploy, record the quota.

Budget: 24 query embeddings, Gemini Free tier.

## Test strategy summary

| AC | Covered by |
|---|---|
| 1 | A1 reproduction test and trace tests |
| 2 | A2 fusion tests |
| 3 | A3 floor tests |
| 4 | A2/A3 property tests, `ComposeRetrievalDefaultsTest` |
| 5 | Phase B report |
| 6 | A4 full suites |
