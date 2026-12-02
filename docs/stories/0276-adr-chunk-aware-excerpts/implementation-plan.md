# Story 0276 — Implementation Plan

**Proposed, not authorized.**

## Before Phase A

1. Owner validates the design (D1–D5, Q1–Q3) and the section gold
   (`story-0276-adr-section-gold-v1`, status set to `OWNER_VALIDATED`, SHA-256
   recorded).
2. Harness: `section_delivered` metric and gold loader, with a lint test
   (expected ADRs identical to the source corpora, headings exist at the
   pinned revision).
3. Prefix baseline on the Story 0275 captures (fair-share replay), recorded in
   the Story before Phase A.

## Phase A — no provider call

### A1 — Chunk hits (D1)

- `RetrievalDocumentRepository.findAdrCandidates`: add `ordinal` and
  `chunk_hash` to `nearest`, and aggregate the best chunks per ADR. ADR order
  and limit are unchanged.
- `AdrVectorHit.getChunks()`; `SemanticRetrievalContextCollector.ChunkHit(ordinal,
  chunkHash, distance)`; `AdrCandidate` with a chunk list (K = 2) and a
  compatibility constructor.
- Tests:
  - repository IT on pgvector (ranking unchanged, K, distance bound), if the
    existing IT setup allows, otherwise collector tests with a mocked
    projection;
  - parsing test.

### A2 — Excerpt (D2, D3)

- `DocumentBodyCollector`: keep the chunk hits per semantic ADR path.
- In `admitWithinBudget`, for a non-main ADR with hits whose full length
  exceeds the share:
  - read it whole, normalize, chunk, keep the hits whose hash matches and
    whose ordinal is above 0;
  - build header (≤ 800 characters, up to the end of `Status`) + chunks in
    document order, cut to the share, with a separator between non-adjacent
    ranges;
  - status `TRUNCATED`, reason `EXCERPT:chunks=…`, admission reason
    `ADMITTED_EXCERPT`.
- New helper `AdrExcerptBuilder` (pure, in `repositorycontext/collector`).
- Tests (`AdrExcerptBuilderTest`, `DocumentBodyCollectorTest`):
  - excerpt within the share;
  - hash mismatch → prefix;
  - ordinal 0 → prefix;
  - lexical-only ADR → prefix;
  - no semantic channel → prefix;
  - multibyte content cut on byte offsets;
  - ADR status parsed from the excerpt;
  - Story 0274 budget tests unchanged.

### A3 — Trace and capture (D4)

- `AdrDiscoveryTrace.SemanticHit` gains its chunks; admitted ranges per path.
- `CaptureRecordV2` gains optional fields.
- Harness: `HYBRID_PREFIX` rebuilt from the same capture, and section
  delivered@5 for both variants.

### A4 — Verification

Focused tests, then the backend, MCP and AI Engine suites one at a time
(`MAVEN_OPTS=-Xmx768m`, no `-DargLine`).

## Phase B — measuring run (separate authorization)

1. Merge Phase A, redeploy the backend:
   - verified `pg_dump`;
   - env diff;
   - capture on, in the local overlay only.
2. ADR coverage `COMPLETE` at the merge revision (0 provider calls expected).
3. Frozen (24) and held-out v2 (12) questions through
   `get_engineering_context(question, revision)`, sequentially: about 36
   query embeddings.
4. Harness, D5 verdict, report
   `docs/evaluation/story-0276-adr-chunk-excerpts-report.md`, reduced
   captures.
5. Capture off, redeploy, record the quota.

## Test strategy

| AC | Covered by |
|---|---|
| 1 | A1 |
| 2, 3, 5 | A2 |
| 4 | Existing Story 0274 tests |
| 6 | A3 |
| 7 | A4 |
| 8 | Before Phase A, Phase B report |
