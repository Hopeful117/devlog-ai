# Story 0277 — Implementation Plan

**Proposed, not authorized.**

## Before Phase A

Owner validates the design (D1–D4, Q1–Q3) and held-out v3 (status
`OWNER_VALIDATED`, SHA-256 recorded). Only then is held-out v3 used, with no
earlier simulation on it.

## Phase A — no provider call

1. **D1 (`AdrExcerptBuilder`).**
   - Chunk 0 among the hits becomes the range `[0, end of chunk 0]`, served
     first; the other hits follow in document order.
   - A best hit on chunk 0 with no other valid hit still returns empty
     (prefix).
   - Tests:
     - chunk 0 as second hit keeps the prefix (V05 shape);
     - chunk 0 plus a later chunk when the share exceeds chunk 0;
     - hits without chunk 0 unchanged (existing tests).
2. **D2 (switch).**
   - `@Value("${devlog.retrieval.adr-excerpt.enabled:true}")` in
     `DocumentBodyCollector`;
   - `application.properties`;
   - `docker-compose.yml` `RETRIEVAL_ADR_EXCERPT_ENABLED`;
   - `ComposeRetrievalDefaultsTest`;
   - collector test with the switch off.
3. **D3 (trace).**
   - `ChunkTrace(ordinal, distance, start, end)` with a compatibility
     constructor;
   - capture serialization test;
   - harness: `R0` and `D1` replays in `adr_sections.py` from capture data,
     tested on synthetic captures;
   - held-out v3 lint test.
4. Focused tests, then the backend, MCP and AI Engine suites one at a time
   (`MAVEN_OPTS=-Xmx768m`).

## Phase B — measuring run (separate authorization)

1. Merge, redeploy:
   - verified `pg_dump`;
   - env diff;
   - capture on, in the local overlay only.
2. Coverage `COMPLETE` at the merge revision (0 indexing calls).
3. Frozen (24), held-out v2 (12) and held-out v3 (13) questions, sent
   sequentially: about 49 query embeddings.
4. Harnesses, D4 verdict, report
   `docs/evaluation/story-0277-adr-excerpt-allocation-report.md`, reduced
   captures.
5. Capture off, redeploy, record the quota.
