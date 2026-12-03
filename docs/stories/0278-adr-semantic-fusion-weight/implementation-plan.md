# Story 0278 — Implementation Plan

**Proposed, not authorized.**

## Before Phase A

Owner validates the design (D1–D3, Q1–Q2) and held-out v4 (status
`OWNER_VALIDATED`, SHA-256 recorded).

## Phase A — no provider call

1. **D1.**
   - `RetrievalFusionService.fuseReferences(..., lexicalWeight, semanticWeight, k)`
     overload; the existing method keeps the global weights.
   - `DocumentBodyCollector`: `@Value` ADR weights (1.0 / 1.5) passed to the
     ADR fusion.
   - `application.properties`, `docker-compose.yml`,
     `ComposeRetrievalDefaultsTest`.
   - Tests:
     - semantic rank 3 beats lexical-only rank 3 with 1.5;
     - 1.0/1.0 reproduces the current order;
     - `DeterministicEvidenceRanker` is unchanged.
2. **D2.**
   - `adr_retrieval.py` condition `HYBRID_EQUAL_WEIGHTS`, mirroring
     normalization, half-up rounding and the eligible-position tie-break.
   - Test on fixtures from the Story 0277 captures (reproduces their
     admitted lists).
   - Held-out v4 lint test.
3. Focused tests, then the backend, MCP and AI Engine suites one at a time
   (`MAVEN_OPTS=-Xmx768m`).

## Phase B — measuring run (separate authorization)

1. Merge, redeploy:
   - verified `pg_dump`;
   - env diff (image, capture, the new ADR fusion variables);
   - capture in the local overlay only.
2. Coverage `COMPLETE` at the merge revision; wait for the automatic
   re-index before the run.
3. Held-out v4 (20), frozen (24), held-out v2 (12) and held-out v3 (13)
   questions, sent sequentially: about 69 query embeddings.
4. Harnesses, D3 verdict, report
   `docs/evaluation/story-0278-adr-semantic-fusion-weight-report.md`,
   reduced captures.
5. Capture off, redeploy, record the quota.
