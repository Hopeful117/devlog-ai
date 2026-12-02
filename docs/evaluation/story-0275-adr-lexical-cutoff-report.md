# Story 0275 — ADR Lexical Relevance Cut-off: Measuring Run Report

**Date:** 2026-12-02. **Backend code:** Story 0275 Phase A, commit `a0d9e3e8`
(branch build, stacked on Story 0274; not merged). **Settings:** lexical
term-coverage cut-off 0.5, lexical fusion depth 3, semantic floor 0.30,
Compose document budget 5 / 20,000 / 25,000, ADR semantic channel on,
project-wide semantic retrieval off.

## Protocol

Questions sent sequentially through
`get_engineering_context(question, revision)`; captures
`story-0272-adr-capture/v2` with the Story 0275 trace fields; harness:

```bash
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0275-run1-frozen --revision c51279f38e5220b3cd0d93eddca4c2d27b4b7ed7
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0275-run1-heldout-v2 --revision f5d4382faa593b0a740988f9f468cd576b467e31 --gold evaluations/scenarios/story-0275-adr-retrieval-heldout-v2/manifest.json
```

`HYBRID` is the production result with the cut-off; `HYBRID_UNFILTERED`
rebuilds, from the same capture, the result every lexical match would have
given (exact on the 32 Story 0274 captures).

## Results

### Frozen set (24 questions, revision `c51279f3`)

| Class | Condition | Recall@5 | MRR | Noise | False positives |
|---|---|---|---|---|---|
| PARAPHRASE | LEXICAL | 0.375 | 0.215 | 0.917 | — |
| PARAPHRASE | SEMANTIC | 0.944 | 0.958 | 0.750 | — |
| PARAPHRASE | HYBRID | **0.931** | 0.604 | 0.750 | — |
| PARAPHRASE | HYBRID_UNFILTERED | 0.861 | 0.604 | 0.783 | — |
| KEYWORD | HYBRID | **1.0** | 1.0 | 0.800 | — |
| KEYWORD | HYBRID_UNFILTERED | 1.0 | 1.0 | 0.800 | — |
| NEGATIVE | HYBRID | — | — | — | **0.5** |
| NEGATIVE | HYBRID_UNFILTERED | — | — | — | 1.0 |

Lexical candidates kept: N01 0/59, N03 0/1 (no ADR returned); N02 1/37
(ADR-072, "call", "operations", "team"); N04 1/41 plus a semantic hit
(ADR-069, ADR-084).

### Held-out set v2 (12 questions, revision `f5d4382f`, owner-validated before the run)

| Class | Condition | Recall@5 | MRR | False positives |
|---|---|---|---|---|
| PARAPHRASE | LEXICAL | 0.875 | 0.708 | — |
| PARAPHRASE | SEMANTIC | 1.0 | 0.854 | — |
| PARAPHRASE | HYBRID | **1.0** | 0.688 | — |
| PARAPHRASE | HYBRID_UNFILTERED | 1.0 | 0.792 | — |
| NEGATIVE | HYBRID | — | — | **0.5** |
| NEGATIVE | HYBRID_UNFILTERED | — | — | 1.0 |

Negatives: V10 and V12 return nothing; V11 one ADR (ADR-062); V09 ("dress
code for client meetings") keeps 10 of 45 lexical hits, since "code" and
"client" give 2 of 4 terms.

### Held-out set v1 (partial, informative only)

6 of 8 questions at `c51279f3` (see Deviations): hybrid recall@5 0.917, same
with and without the cut-off; lexical 0.667; semantic 1.0.

## D4 verdict (rule fixed before the run)

| Criterion | Threshold | Measured | Met |
|---|---|---|---|
| Frozen paraphrase hybrid recall@5 | ≥ 0.861 | 0.931 | yes |
| Frozen keyword hybrid recall@5 | = 1.0 | 1.0 | yes |
| Frozen negative false positives | ≤ 0.5 | 0.5 | yes |
| Held-out v2 paraphrase recall, with vs without cut-off | ≥ | 1.0 vs 1.0 | yes |
| Held-out v2 negative false positives, with vs without | lower | 0.5 vs 1.0 | yes |

**D4 met.** The offline estimate on the frozen set (0.931 / 0.5) matched the
live run exactly.

## Observations and limits

- **Rank cost on v2.** Recall is unchanged but MRR drops (0.792 → 0.688):
  in V04, V07 and V08 the expected ADR stays in the top 5 but moves down one
  or two places. With fewer lexical candidates, the RRF lexical top 3 now
  contains weaker matches that outrank the semantic hit. Not covered by D4;
  candidate follow-up.
- **Generic terms.** Remaining false positives come from common words
  ("code", "client", "team", "operations") and one semantic hit at 0.395.
  Term weighting (IDF-aware coverage) or a tighter semantic distance would be
  separate work.
- Latency (capture): mean 398 ms (frozen), 124 ms (v2).

## Deviations from the plan

- **Unmerged build.** Backend built from the Phase A branch commit
  `a0d9e3e8` (GitHub Actions outage), as for Story 0274.
- **Coverage revision changed mid-run.** The owner merged PR #272 during the
  run; the sync re-indexed ADRs at `f5d4382f` (0 provider calls; ADR files
  identical to `c51279f3`). From then on, requests pinned to `c51279f3` had
  no semantic channel. H07 was captured that way and excluded (no embedding
  call); H08 was not run. Held-out v2 was run pinned to `f5d4382f`. The
  frozen set (24) and H01–H06 had completed at `c51279f3` before the change.
- **Budget.** 42 query embeddings, all HTTP 200 (authorized: 44).
