# Story 0277 — ADR Excerpt Allocation with Chunk 0: Measuring Run Report

**Date:** 2026-12-03. **Revision (questions pinned, backend build):**
`f588d2f4610a6c0fdb0e3363b5ad8e24c7e46bcd` (merge of PR #278, Phase A).

## Protocol

49 questions were sent sequentially through
`get_engineering_context(question, revision=f588d2f4)`:

- held-out v3 (13, new, owner-validated);
- frozen (24);
- held-out v2 (12).

They were captured with `story-0272-adr-capture/v2`, where chunk hits now
carry their character ranges (D3), and evaluated offline:

```bash
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0277-run1-frozen --revision f588d2f4610a6c0fdb0e3363b5ad8e24c7e46bcd
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0277-run1-heldout-v2 --revision f588d2f4610a6c0fdb0e3363b5ad8e24c7e46bcd --gold evaluations/scenarios/story-0275-adr-retrieval-heldout-v2/manifest.json
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0277-run1-heldout-v3 --revision f588d2f4610a6c0fdb0e3363b5ad8e24c7e46bcd --gold evaluations/scenarios/story-0277-adr-excerpt-heldout-v3/manifest.json
python -m evaluations.adr_sections --gold <story-0276 section gold + held-out v3 questions> --captures …frozen --captures …heldout-v2 --captures …heldout-v3 --adr-dir <checkout at f588d2f4>/docs/decisions
```

Settings:

- budget 5 / 20,000 / 25,000;
- fusion depth 3, semantic floor 0.30;
- lexical cut-off 0.5;
- at most 2 chunk hits per ADR;
- `RETRIEVAL_ADR_EXCERPT_ENABLED=true` (D1 live);
- project-wide semantic retrieval off.

ADR coverage `COMPLETE` at `f588d2f4` (generation `035219db…`, 85/85, 244
chunks, 0 indexing calls; the run started after the automatic re-index
finished). **49 query embeddings, all HTTP 200**; quota `AVAILABLE` before
and after.

## Results

### Section delivered@5 (same captures, four variants)

| Corpus | Pairs | Prefix | R0 (Story 0276) | **D1 (live)** |
|---|---|---|---|---|
| Frozen P01–P12 | 17 | 0.294 | 0.471 | **0.471** |
| Held-out v2 V01–V08 | 8 | 1.0 | 0.875 | **1.0** |
| Held-out v3 T01–T13 | 13 | 0.154 | **0.538** | **0.385** |
| All | 38 | 0.395 | 0.579 | 0.553 |

- **Replay check.** `replayMismatches` is empty for all 38 pairs: the live
  Java D1 excerpt equals the Python D1 replay.
- **D1 vs R0, held-out v3.**
  - D1 gains T13 (ADR-060: the early section is kept by the prefix).
  - D1 loses T03 (ADR-024 §4), T06 (ADR-053 §6) and T09 (ADR-064 §7). In
    each, chunk 0 was the second hit and the answer was in the other matched
    chunk, which D1 serves only after the prefix has used the share.
- **D1 vs R0, held-out v2.** D1 gains V05 (ADR-052), the Story 0276
  regression.
- **Held-out v3 admission.**
  - Hybrid recall@5 is 0.769: 3 of 13 expected ADRs are not admitted (T01,
    T02, T05).
  - The semantic channel alone reaches 1.0. Lexical scores 0.385; hybrid
    MRR is 0.471.

### Admission (unchanged by design)

| Metric | Story 0276 | Story 0277 |
|---|---|---|
| Frozen paraphrase hybrid recall@5 | 0.931 | 0.931 |
| Frozen keyword hybrid recall@5 | 1.0 | 1.0 |
| Frozen negative false positives | 0.5 | 0.5 |
| Held-out v2 paraphrase recall@5 / negative false positives | 1.0 / 0.5 | 1.0 / 0.5 |

## D4 verdict (rule fixed before the run)

| Criterion | Threshold | Measured | Met |
|---|---|---|---|
| Held-out v3: D1 ≥ prefix | ≥ 0.154 | 0.385 | yes |
| Held-out v3: D1 ≥ R0 | ≥ 0.538 | 0.385 | **no** |
| Held-out v2 section delivered@5 | = 1.0 | 1.0 | yes |
| Frozen section delivered@5 | ≥ 0.471 | 0.471 | yes |
| Frozen recall / keyword / false positives | 0.931 / 1.0 / ≤ 0.5 | 0.931 / 1.0 / 0.5 | yes |

**D4 not met.** On new questions, D1 delivers fewer sections than the
Story 0276 rule: 5 vs 7 of 13. Under the pre-registered rule, the Story
returns to the owner without tuning in this run.

## Analysis (diagnosis only)

- When chunk 0 is the second hit, neither rule dominates. The answer was in
  the prefix in V05 and T13, and in the other chunk in T03, T06 and T09.
  Across the 38 pairs, R0 delivers 22 and D1 21, both far above the prefix
  (15).
- The Story 0277 estimate came from the diagnosis questions only (frozen and
  held-out v2), where D1 could only gain. The new held-out v3 shows the cost
  that the earlier sets did not contain.
- The decision is a choice between two signals that the system does not
  currently tell apart: the prefix (Status, Context, first decisions) or the
  best-matching later chunk.

## Candidate directions (for the owner; not evaluated here)

- **Split the share when chunk 0 is the second hit.** For example, half to
  the prefix and half to the other chunk. Earlier rule R3 split equally
  between all hits and lost elsewhere; a split limited to this case has not
  been measured.
- **Larger share for semantically matched ADRs.** Gives room for both
  ranges. This changes the Story 0274 fair share.
- **Section-level ranking** (finer chunks): needs a new index generation.

## Operational state

- The backend runs `devlog-ai-backend:story0277-f588d2f4` (= `main`) with
  capture off and **D1 live** (`RETRIEVAL_ADR_EXCERPT_ENABLED=true`).
- Options for the owner:
  - keep D1 (removes the V05-type regression, loses 2 of 13 on held-out v3
    against R0);
  - revert D1 to R0 (code change);
  - set the switch to `false` (prefix for every ADR; worst on long ADRs).

## Deviation (harness)

During the analysis, `adr_sections.py` reported the R0/D1 replays of the
frozen and held-out v2 sets as unreplayable. An ADR admitted whole has no
traced chunk ranges, because no excerpt is ever built for it. The harness
mistook it for a pre-Story 0277 capture.

Fixed: an ADR admitted whole replays as the whole file under every rule, and
a new test was added. Production code is unaffected. The held-out v3 values
were identical before and after the fix.

## Artifacts

- `ai-engine/evaluations/captures/story-0277-run1-{frozen,heldout-v2,heldout-v3}/`
  (24 / 12 / 13 reduced captures, no response text).
- `ai-engine/evaluations/results/story-0277-adr-retrieval-run1-{frozen,heldout-v2,heldout-v3}.json`,
  `story-0277-adr-sections-run1.json` (ADR SHA-256 recorded).
