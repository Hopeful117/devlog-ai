# Story 0279 — Implementation Plan

**Design validated 2026-12-03; Phase A accepted 2026-12-03; Phase B run 2026-12-03, D4 met; Story accepted 2026-12-03.**

## Before Phase A

The owner validates the design (D1–D4, Q1–Q2). The held-out v4 sections and
held-out v5 are already `OWNER_VALIDATED`.

## Phase A — no provider call

1. **D1 in `AdrExcerptBuilder`.**
   - New overload `build(content, adrNumber, hits, limit, nearTieDistance)`.
     The existing signature delegates to it with a negative value, which
     keeps Story 0277 D1 exactly.
   - Best-first branch: Status header, then other matched chunks in rank
     order; any remainder extends the opening range up to the end of chunk 0;
     document-order output; existing separators.
   - Wiring:
     - `DocumentBodyCollector` reads
       `devlog.retrieval.adr-excerpt.near-tie-distance` (0.007) and passes
       it;
     - `application.properties`, `docker-compose.yml`
       (`RETRIEVAL_ADR_EXCERPT_NEAR_TIE_DISTANCE`),
       `ComposeRetrievalDefaultsTest`.
2. **Tests in `AdrExcerptBuilderTest`.**
   - Chunk 0 second with a large gap: best chunk first.
   - Gap ≤ threshold: identical to Story 0277 D1.
   - Chunk 0 first or absent: unchanged.
   - Negative threshold: Story 0277 D1.
   - Budget never exceeded; separators correct.
3. **D2 in `adr_sections.py`.**
   - Variant `S4`, an exact mirror of the Java allocation.
   - Fixture test on Story 0278 and v5 capture pairs with known outcomes.
   - Lint tests for the two new manifests (new questions, owner-validated,
     headings exist).
   - Re-compute the offline table with the exact variant and record any
     difference in the Story.
4. Focused tests, then the backend `verify`, MCP and AI Engine suites, one at
   a time (`MAVEN_OPTS=-Xmx768m`, no `-DargLine`).

## Phase B — measuring run (separate authorization)

1. Merge and redeploy:
   - verified `pg_dump`;
   - env diff covering the image, capture and the new variable;
   - capture enabled in the overlay only, with the capture directory at mode
     777.
2. Coverage `COMPLETE` at the merge revision; questions are pinned to the
   coverage revision.
3. 85 questions sent strictly one at a time (frozen, held-out v2, v3, v4,
   v5).
4. Harnesses, D4 verdict, report
   `docs/evaluation/story-0279-adr-excerpt-best-chunk-first-report.md`,
   reduced captures.
5. Capture off, redeploy, record the quota.
