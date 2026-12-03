# Story 0278 — ADR Semantic Fusion Weight: Measuring Run Report

**Date:** 2026-12-03. **Revision (questions pinned, backend build):**
`4998762c31f7d326e63077d1a9c244e68ed1fa19` (merge of the Phase A PR).

## Protocol

69 questions were sent one after another through
`get_engineering_context(question, revision=4998762c)`:

- held-out v4 (20, new, owner-validated before any simulation): W01–W12
  paraphrase, X01–X04 keyword, Y01–Y04 negative;
- frozen (24);
- held-out v2 (12);
- held-out v3 (13).

Captures used `story-0272-adr-capture/v2` and were evaluated offline:

```bash
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0278-run1-heldout-v4 --revision 4998762c31f7d326e63077d1a9c244e68ed1fa19 --gold evaluations/scenarios/story-0278-adr-admission-heldout-v4/manifest.json
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0278-run1-frozen --revision 4998762c31f7d326e63077d1a9c244e68ed1fa19
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0278-run1-heldout-v2 --revision 4998762c31f7d326e63077d1a9c244e68ed1fa19 --gold evaluations/scenarios/story-0275-adr-retrieval-heldout-v2/manifest.json
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0278-run1-heldout-v3 --revision 4998762c31f7d326e63077d1a9c244e68ed1fa19 --gold evaluations/scenarios/story-0277-adr-excerpt-heldout-v3/manifest.json
python -m evaluations.adr_sections --gold <story-0276 section gold + held-out v3 questions> --captures …frozen --captures …heldout-v2 --captures …heldout-v3 --adr-dir <checkout at 4998762c>/docs/decisions
```

Settings:

- ADR fusion weights: semantic **1.5**, lexical 1.0 (D1 live);
- global fusion weights unchanged at 1.0 / 1.0;
- k = 60, lexical depth 3, lexical cut-off 0.5, semantic floor 0.30;
- budget 5 / 20,000 / 25,000;
- `RETRIEVAL_ADR_EXCERPT_ENABLED=true` (Story 0277 D1);
- project-wide semantic retrieval off.

Run conditions:

- ADR coverage `COMPLETE` at `4998762c` before the run;
- **69 query embeddings, all HTTP 200**;
- 69 captures, none with ADR warnings;
- quota `AVAILABLE`.

The run was interrupted once by a client-side usage limit after
52 questions. It resumed with V09 on the same backend instance and
configuration. No question was sent twice.

The equal-weight comparison (`HYBRID_EQUAL_WEIGHTS`, D2) is replayed from the
same captures.

## Results

### Admission recall@5 / MRR (hybrid)

| Corpus | D1 (semantic 1.5, live) | Equal weights (replay) | Semantic alone |
|---|---|---|---|
| Held-out v4 paraphrase (12) | **0.917 / 0.618** | 0.917 / 0.486 | 0.917 / 0.819 |
| Held-out v4 keyword (4) | 1.0 / 1.0 | 1.0 / 1.0 | 1.0 / 1.0 |
| Held-out v4 negative false positives (4) | 0.0 | 0.0 | 0.0 |
| Frozen paraphrase | **0.944 / 0.771** | 0.931 / 0.604 | — |
| Frozen keyword | 1.0 / 1.0 | 1.0 / 1.0 | — |
| Frozen negative false positives | 0.5 | 0.5 | 0.25 |
| Held-out v2 paraphrase | 1.0 / **0.771** | 1.0 / 0.688 | — |
| Held-out v2 negative false positives | 0.5 | 0.5 | 0.25 |
| Held-out v3 paraphrase | **1.0 / 0.579** | 0.769 / 0.471 | — |

The frozen, held-out v2 and held-out v3 values match the Phase A offline
estimate exactly.

**Held-out v4, per question (D1 against equal weights):**

- **W05 gained.** ADR-026 is semantic-only at rank 3, and D1 admits it
  ahead of the lexical-only ADRs.
- **W01 lost.** ADR-003 is lexical rank 2 and is not in the semantic
  ranking, so the five semantic-only ADRs fill the slots before it. This is
  the cost of the "both channels → semantic-only → lexical-only" order.
- **Other paraphrase questions:** the same ADRs are admitted, at an equal or
  better rank (W02, W04 and W11 move from rank 2 to rank 1).

### Section delivered@5 (Story 0276 metric)

| Corpus | Pairs | Live (D1 admission + Story 0277 excerpt) | Story 0277 run |
|---|---|---|---|
| Frozen | 17 | **0.529** | 0.471 |
| Held-out v2 | 8 | **1.0** | 1.0 |
| Held-out v3 | 13 | **0.462** | 0.385 |

`replayMismatches` is empty for all 38 pairs. Admitting more of the expected
ADRs also delivers more sections. On held-out v3, the expected ADR is now
admitted for all 13 questions, against 10 before.

## D3 verdict (rule fixed before the run)

| Criterion | Threshold | Measured | Met |
|---|---|---|---|
| Held-out v4 paraphrase recall, D1 vs equal weights | ≥ 0.917 | 0.917 | yes |
| Held-out v4 paraphrase MRR, D1 vs equal weights | ≥ 0.486 | 0.618 | yes |
| Held-out v4 keyword recall / MRR | 1.0 / ≥ 1.0 | 1.0 / 1.0 | yes |
| Held-out v4 negative false positives | ≤ 0.0 | 0.0 | yes |
| Frozen paraphrase / keyword / false positives | ≥ 0.931 / 1.0 / ≤ 0.5 | 0.944 / 1.0 / 0.5 | yes |
| Held-out v2 recall | = 1.0 | 1.0 | yes |
| Section delivered: frozen / held-out v2 | ≥ 0.471 / = 1.0 | 0.529 / 1.0 | yes |

**D3 met.**

## Analysis (diagnosis only)

- **New questions.** On held-out v4, the recall gain does not reproduce: one
  gain (W05) and one loss (W01). The improvement on these questions is in
  ranking (MRR +0.13), not in recall.
- **Diagnosis sets.** On the frozen, held-out v2 and held-out v3 sets, both
  recall and MRR improve.
- **The W01 loss is structural.** A lexical-only ADR can only be admitted
  when fewer than five ADRs are found by the semantic channel or by both
  channels. Lexical evidence now acts as a booster and a fallback, as stated
  in the corrected design.
- **Remaining gap to the semantic channel alone.** On held-out v4, the
  semantic channel alone reaches the same recall with a higher MRR (0.819).
  On negative questions, however, hybrid keeps the false-positive rate at or
  below the semantic one.

## Operational state

- The backend ran `devlog-ai-backend:story0278-4998762c` (= `main`) with
  capture on for the run.
- Afterwards:
  - capture turned off and the backend redeployed, same image, D1 live;
  - coverage `COMPLETE` (85/85, 244 chunks);
  - quota `AVAILABLE`, no manual resume required.

## Artifacts

- `ai-engine/evaluations/captures/story-0278-run1-{heldout-v4,frozen,heldout-v2,heldout-v3}/`:
  20 / 24 / 12 / 13 reduced captures, with no response text.
- `ai-engine/evaluations/results/story-0278-adr-retrieval-run1-{heldout-v4,frozen,heldout-v2,heldout-v3}.json`
  and `story-0278-adr-sections-run1.json` (ADR SHA-256 recorded).
