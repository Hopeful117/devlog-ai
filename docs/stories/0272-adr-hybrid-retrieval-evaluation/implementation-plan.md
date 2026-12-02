# Story 0272 — Implementation Plan

**Proposed, not authorized.** It assumes the recommended options P1–P5:
Phase A has no live call; Phase B needs its own authorization.

## Phase A — gold set, capture v2, harness (no provider call)

### Step A1 — Gold set draft (D1)

- `ai-engine/evaluations/scenarios/story-0272-adr-retrieval-v1/manifest.json`:
  24 entries `{id, class: PARAPHRASE|KEYWORD|NEGATIVE, question,
  expectedAdrPaths[]}`.
- The agent drafts it from the ADR corpus at the coverage revision.
  Paraphrase questions must not reuse distinctive title words of their target
  ADRs (a lint test checks token overlap against ADR titles).
- `ai-engine/tests/test_adr_retrieval_gold_set.py`: schema, class counts,
  unique ids, existing paths at the pinned revision (fixture list), title
  overlap rule for paraphrases, no content-guard pattern.
- **Gate:** the human owner validates the set; the SHA-256 digest of the
  manifest is recorded in the Story.

### Step A2 — Capture protocol v2 (D2, Java Core)

- `DocumentBodyCollector`: build an `AdrDiscoveryTrace` (lexical ranking,
  semantic ranking with distances, fused order, admitted ADR paths) only when
  capture is enabled; return it in `CollectionResult` (new optional field).
- `RepositoryContextEngine`: pass the trace and the request question to
  `RetrievalCaptureService.capture`.
- `RetrievalCaptureService`/`CaptureRecord`: protocol
  `story-0272-adr-capture/v2`; `question` = request question when present;
  `condition` from `devlog.retrieval.adr-semantic.enabled`; `adrDiscovery`
  object; `warnings` (the Story 0271 ADR warnings). No document text.
- Tests: capture off → no file and no trace computed; v2 record content;
  question vs intent; the trace has no text fields; the existing capture tests
  stay green.

### Step A3 — Harness (D2, D4)

- `ai-engine/evaluations/adr_retrieval.py`: loads v2 captures and the gold
  set; derives LEXICAL, SEMANTIC and HYBRID per question; computes recall@5,
  MRR, noise, false positives on negatives, channel-only contributions,
  distance distributions, latency; applies the decision rule; writes a JSON
  result and a Markdown table.
- `hybrid_retrieval.py` v1 loader unchanged.
- `ai-engine/tests/test_adr_retrieval_evaluation.py`: hand-made v2 fixtures
  covering each recommendation branch, determinism, and rejection of a capture
  whose question or revision does not match the gold set.

### Step A4 — Verification

Focused tests first, then the full suites **one at a time**:
`./backend/mvnw -pl backend -am clean verify -B`,
`./backend/mvnw -pl mcp-server -am verify -B`,
`ai-engine/.venv/bin/python -m pytest -q`.

## Phase B — live run and report (separate authorization)

1. Merge Phase A; redeploy the backend (backup and env diff first) with
   `RETRIEVAL_CAPTURE_ENABLED=true` and a host-mounted
   `RETRIEVAL_CAPTURE_OUTPUT_DIR` in the local overlay only.
2. Make sure ADR coverage is `COMPLETE` at the pinned revision (sync and
   re-index if `main` moved; expected 0 provider calls).
3. Record the quota state. Send the 24 questions with
   `get_engineering_context(question, revision)`, sequentially, ≥ 1 s apart.
   Stop on a quota suspension and let automatic recovery resume (Story 0270
   A5).
4. Repeat the run once for reproducibility (optional, ≤ 24 more calls).
5. Run the harness; write
   `docs/evaluation/story-0272-adr-hybrid-retrieval-report.md`; commit the
   reduced captures (references, ranks, distances).
6. Turn capture off again (overlay), redeploy, record the quota state.

Budget: 24 query embeddings, at most 48. Gemini Free tier only.

## Migration and compatibility

No database migration, no new production endpoint. Capture v2 is additive
and opt-in; the v1 loader keeps working.

## Test strategy summary

| AC | Covered by |
|---|---|
| 1 | A1 gold-set tests and the human validation gate |
| 2 | A2 capture tests |
| 3 | A3 harness tests |
| 4 | Phase B run log (quota before and after, calls counted from AI Engine logs) |
| 5 | Phase B report |
| 6 | A4 full suites |
