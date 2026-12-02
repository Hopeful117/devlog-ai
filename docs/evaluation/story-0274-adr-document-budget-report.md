# Story 0274 — ADR Document Budget Allocation: Measuring Run Report

**Date:** 2026-12-02. **Repository revision (questions pinned):**
`c51279f38e5220b3cd0d93eddca4c2d27b4b7ed7`. **Backend code:** Story 0274
Phase A, commit `485c002f` (branch build, not yet merged; see Deviations).

## Protocol

Same protocol as Story 0273: the 24 frozen Story 0272 questions and the 8
Story 0273 held-out questions, sent sequentially through
`get_engineering_context(question, revision=c51279f3)`, captured with protocol
`story-0272-adr-capture/v2`, evaluated offline with the Story 0272 harness:

```bash
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0274-run1-frozen --revision c51279f38e5220b3cd0d93eddca4c2d27b4b7ed7
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0274-run1-heldout --revision c51279f38e5220b3cd0d93eddca4c2d27b4b7ed7 --gold evaluations/scenarios/story-0273-adr-retrieval-heldout-v1/manifest.json
```

Settings: Compose budget unchanged (5 documents, 20,000 per document, 25,000
total), lexical fusion depth 3, semantic floor 0.30, ADR semantic channel on,
project-wide semantic retrieval off. ADR coverage `COMPLETE` at `c51279f3`
(generation `5b2e96c6…`, 85/85 ADRs, 244 chunks); 0 indexing calls.

## Results

### Frozen set (24 questions)

| Class | Condition | Recall@5 | MRR | Noise | False positives |
|---|---|---|---|---|---|
| PARAPHRASE | LEXICAL | 0.375 | 0.215 | 0.917 | — |
| PARAPHRASE | SEMANTIC | 0.944 | 0.958 | 0.750 | — |
| PARAPHRASE | HYBRID | **0.861** | 0.604 | 0.783 | — |
| KEYWORD | LEXICAL | 1.0 | 0.875 | 0.800 | — |
| KEYWORD | SEMANTIC | 1.0 | 1.0 | 0.800 | — |
| KEYWORD | HYBRID | **1.0** | 1.0 | 0.800 | — |
| NEGATIVE | LEXICAL | — | — | — | 1.0 |
| NEGATIVE | SEMANTIC | — | — | — | 0.25 |
| NEGATIVE | HYBRID | — | — | — | 1.0 |

Harness (Story 0272 rule): `KEEP_HYBRID` (paraphrase gain 48.6 points over
lexical, noise −13.3 points, keyword drop 0).

### Held-out set (8 paraphrase questions)

| Condition | Recall@5 | MRR | Noise |
|---|---|---|---|
| LEXICAL | 0.625 | 0.406 | 0.825 |
| SEMANTIC | 1.0 | 0.875 | 0.750 |
| HYBRID | **0.9375** | 0.708 | 0.775 |

### Comparison with Story 0273 (same questions, same revision)

| Metric | Story 0273 | Story 0274 |
|---|---|---|
| Frozen paraphrase hybrid recall@5 | 0.65 | **0.861** |
| Frozen keyword hybrid recall@5 | 1.0 | 1.0 |
| Held-out hybrid recall@5 | 0.75 | **0.9375** |
| ADRs admitted per question (frozen) | 2.0 | **4.8** |
| `BUDGET_EXHAUSTED` admission reasons (frozen / held-out) | 48 / 16 | **0 / 0** |

Admission reasons (Story 0273 D1): frozen 25 `ADMITTED`, 91
`ADMITTED_TRUNCATED`; held-out 7 `ADMITTED`, 33 `ADMITTED_TRUNCATED`. Every
question-only capture fills its five slots with ADRs (one negative question
has a single ADR candidate). The semantic floor (Story 0273 D3) never fired:
the top semantic hit is now always admitted.

## D4 verdict (rule fixed before the run)

| Criterion | Threshold | Measured | Met |
|---|---|---|---|
| Frozen paraphrase hybrid recall@5 | ≥ 0.80 | 0.861 | yes |
| Frozen keyword hybrid recall@5 | = 1.0 | 1.0 | yes |
| Held-out hybrid recall@5 | ≥ 0.75 | 0.9375 | yes |
| Non-ADR document admitted for a question-only request | none | none | yes |

**D4 met.** The offline estimate (0.86 / 0.94) matched the live run.

## Remaining misses and limits

- Paraphrase misses (hybrid): P02 (ADR-020 found by the semantic channel only,
  ranked out of the top 5), P05 (ADR-063), P07 (ADR-059, ADR-062), H04. The
  semantic channel alone still scores higher (0.944 / 1.0); the remaining gap
  is the fused order, not the budget.
- **Truncation.** 78 % of admitted ADRs are prefixes (fair share of about
  5,000 characters). Recall counts admission; whether the admitted prefix
  holds the relevant section was not measured.
- **Negative questions.** Hybrid false positives stay at 1.0: lexical
  discovery matches every ADR (Story 0260 rule). Unchanged by this Story.
- Latency (capture): mean 374 ms (frozen), 618 ms (held-out).

## Deviations from the plan

- **Unmerged build.** GitHub Actions was in a major outage, so Phase A could
  not be merged. With the owner's authorization, the backend was built from
  the Phase A branch commit `485c002f` instead of merged `main`. The
  questions were pinned to `c51279f3`, whose ADR files are identical to the
  branch (Phase A changes no ADR), so ADR coverage applied unchanged. The
  backend keeps running this build until the merge, then is redeployed from
  `main`.
