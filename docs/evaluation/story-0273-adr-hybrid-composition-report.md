# Story 0273 — ADR Hybrid Retrieval Composition Report (run 1)

**Date:** 2026-12-02. **Revision:** `c51279f38e5220b3cd0d93eddca4c2d27b4b7ed7`
(PR #271). **Settings:** `lexical-depth=3`, `semantic-floor-distance=0.30`;
document budget unchanged (Compose: 5 documents, 20,000 characters per
document, 25,000 in total). **Vector space:**
`vs1:gemini:models/gemini-embedding-2:1536:cosine:asymmetric-search-text-v1`
(85 ADRs, 244 chunks, `COMPLETE`, re-index with 0 provider calls).
**Provider calls:** 32 query embeddings, all HTTP 200, Gemini Free tier;
quota `AVAILABLE` before and after.

Sets:

- frozen Story 0272 set (24 questions, SHA-256 `9df6359a…`), D4 rule;
- held-out set (8 paraphrase questions, SHA-256 `9d0bca2b…`), not used for
  tuning.

Reproduce:
`python -m evaluations.adr_retrieval --captures evaluations/captures/story-0273-run1-frozen --revision c51279f38e5220b3cd0d93eddca4c2d27b4b7ed7`
(add `--gold evaluations/scenarios/story-0273-adr-retrieval-heldout-v1/manifest.json`
with the `heldout` captures).

## Frozen set (24 questions)

| Class | Condition | Recall@5 | MRR | Noise | False positives |
|---|---|---|---|---|---|
| PARAPHRASE (12) | LEXICAL | 0.375 | 0.215 | 0.917 | — |
| PARAPHRASE | SEMANTIC | 0.944 | 0.958 | 0.750 | — |
| PARAPHRASE | **HYBRID** | **0.653** | **0.542** | **0.556** | — |
| KEYWORD (8) | LEXICAL | 1.000 | 0.875 | 0.800 | — |
| KEYWORD | SEMANTIC | 1.000 | 1.000 | 0.800 | — |
| KEYWORD | HYBRID | 1.000 | 1.000 | 0.365 | — |
| NEGATIVE (4) | LEXICAL | — | — | — | 1.00 |
| NEGATIVE | SEMANTIC | — | — | — | 0.25 |
| NEGATIVE | HYBRID | — | — | — | 1.00 |

Comparison with the Story 0272 baseline (same questions, same harness):

| Paraphrase, HYBRID | Story 0272 | Story 0273 | Change |
|---|---|---|---|
| Recall@5 | 0.292 | **0.653** | **+36.1 points** |
| MRR | 0.292 | 0.542 | +25.0 points |
| Noise | 0.792 | 0.556 | −23.6 points |
| Keyword recall@5 | 1.000 | 1.000 | 0 |
| Negative false positives | 1.00 | 1.00 | 0 |

**Story 0273 D4 rule (fixed before the run): accepted.** Gain +36.1 points
(threshold 30), keyword recall stays 1.0, negative false positives do not
rise. (The Story 0272 rule, hybrid vs lexical in the same run, now gives
`KEEP_HYBRID`: +27.8 points, noise −36.1 points, keyword drop 0.)

## Held-out set (8 questions, unseen during tuning)

| Condition | Recall@5 | MRR | Noise |
|---|---|---|---|
| LEXICAL | 0.625 | 0.406 | 0.825 |
| SEMANTIC | 1.000 | 0.875 | 0.750 |
| **HYBRID** | **0.750** | **0.688** | **0.521** |

Hybrid beats lexical on unseen questions (+12.5 points recall, +28 points
MRR, −30 points noise), but stays below semantic alone. The frozen-set gain is
partly helped by tuning on those questions; the held-out gain is the more
conservative estimate.

## What still limits the hybrid

- **Admission budget.** With the Compose budget (25,000 characters total,
  20,000 per document), most questions admit only 1–2 ADRs (frozen set: 1 ADR
  in 5 questions, 2 in 12, 3 in 2, 4 in 1). The trace records 48 ADRs
  `BUDGET_EXHAUSTED` on the frozen set and 16 on the held-out set. Semantic
  alone finds an expected ADR in its top 5 far more often than 1–2 slots can
  carry.
- **Semantic floor.** Applied in 1 frozen and 2 held-out questions; it is
  limited to the top semantic hit.
- **Negatives.** Lexical discovery always returns something, so the hybrid
  keeps a 100 % false-positive rate on the 4 negative questions (semantic
  alone: 25 %).
- Missed paraphrases (no expected ADR admitted): P06, P12 (frozen), H01
  (held-out).

## Limits

32 questions, one corpus, one model, one run. The depth was tuned on the
frozen set; the held-out set is small (8). Answer quality was not measured.

## Options for a follow-up (owner decision)

- Revisit the Compose document budget (20,000 / 25,000, from commit
  `70cc2972`, outside any Story) so that more than 1–2 ADRs are admitted,
  for example a per-document cap that keeps several ADRs in the total.
- Drop lexical-only ADRs whose lexical relevance is weak when the semantic
  channel has hits (would address the negative false positives).
- Re-run the same two sets after any such change.
