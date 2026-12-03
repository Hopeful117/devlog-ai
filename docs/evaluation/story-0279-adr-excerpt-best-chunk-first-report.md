# Story 0279 — ADR Excerpt Best Chunk First: Measuring Run Report

**Date:** 2026-12-03. **Revision (questions pinned, backend build):**
`c7d048d4e92d923f177759ae7b06e326774eaab8` (merge of the Phase A PR).

## Protocol

85 questions were sent one after another through
`get_engineering_context(question, revision=c7d048d4)`:

- frozen (24);
- held-out v2 (12);
- held-out v3 (13);
- held-out v4 (20);
- held-out v5 (16).

Captures used `story-0272-adr-capture/v2` and were evaluated offline:

```bash
python -m evaluations.adr_sections --gold <story-0276 section gold + held-out v3 questions> --captures evaluations/captures/story-0279-run2-frozen --captures evaluations/captures/story-0279-run2-heldout-v2 --captures evaluations/captures/story-0279-run2-heldout-v3 --adr-dir <checkout at c7d048d4>/docs/decisions
python -m evaluations.adr_sections --gold evaluations/scenarios/story-0279-adr-section-gold-v4/manifest.json --captures evaluations/captures/story-0279-run2-heldout-v4 --adr-dir <checkout at c7d048d4>/docs/decisions
python -m evaluations.adr_sections --gold evaluations/scenarios/story-0279-adr-excerpt-heldout-v5/manifest.json --captures evaluations/captures/story-0279-run2-heldout-v5 --adr-dir <checkout at c7d048d4>/docs/decisions
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0279-run2-<set> --revision c7d048d4e92d923f177759ae7b06e326774eaab8 [--gold <set manifest>]
```

Settings:

- `RETRIEVAL_ADR_EXCERPT_ENABLED=true`;
- `RETRIEVAL_ADR_EXCERPT_NEAR_TIE_DISTANCE=0.007` (D1 = rule S4, live);
- ADR fusion weights: semantic 1.5, lexical 1.0 (Story 0278);
- budget 5 / 20,000 / 25,000;
- project-wide semantic retrieval off.

Run conditions:

- ADR coverage `COMPLETE` at `c7d048d4` before the run;
- **85 query embeddings, all HTTP 200**;
- 85 captures, each question exactly once, all at revision `c7d048d4`, none
  with ADR warnings;
- quota `AVAILABLE`.

## Results

### Section delivered@5

| Set | Pairs | **S4 (live)** | D1 replay | R0 replay | S4 replay |
|---|---|---|---|---|---|
| Frozen | 17 | **0.529** | 0.529 | 0.529 | 0.529 |
| Held-out v2 | 8 | **1.0** | 1.0 | 0.875 | 1.0 |
| Held-out v3 | 13 | **0.769** | 0.462 | 0.692 | 0.769 |
| Diagnosis total | 38 | **27** | 23 | 25 | 27 |
| Held-out v4 sections | 13 | **0.923** (12) | 0.923 | 0.923 | 0.923 |
| **Held-out v5** | 16 | **0.562** (9) | 0.312 (5) | 0.562 | 0.562 |

`replayMismatchesS4` is empty for all 67 pairs, so the live excerpt equals
the S4 replay everywhere.

`replayMismatches` (live against the D1 replay) lists the pairs where the
best-first branch fired:

- frozen: P03, P05, P09, P12, with no change in outcome;
- held-out v3: T01, T02, T03, T06, T09; T02, T03, T06 and T09 are gained,
  and T01 stays delivered;
- held-out v5: Z02, Z07, Z08, Z15, Z16; Z07, Z08, Z15 and Z16 are gained,
  and Z02 stays missed.

V05 and T13 (near-tie, section in the prefix) are still delivered.

All figures match the Phase A exact replay.

### Admission (unchanged)

The admission metrics of frozen, held-out v2, held-out v3 and held-out v4 are
identical to the Story 0278 run in every numeric field except latency:

- frozen paraphrase 0.944 / 0.771;
- frozen keyword 1.0 / 1.0;
- frozen negative false positives 0.5;
- held-out v2 recall 1.0;
- held-out v3 paraphrase 1.0 / 0.579;
- held-out v4 paraphrase 0.917 / 0.618.

Held-out v5 (first admission measurement): hybrid paraphrase recall 0.9375,
MRR 0.729. One expected ADR is not admitted, and that question (Z10) is
outside the scope of this Story.

## D4 verdict (rule fixed before the run)

| Criterion | Threshold | Measured | Met |
|---|---|---|---|
| Held-out v5 sections, S4 live | ≥ D1 replay + 2 = 7 | 9 | yes |
| Diagnosis sets (38 pairs) | ≥ D1 replay = 23 | 27 | yes |
| V05 and T13 delivered | both | both | yes |
| Held-out v4 sections | ≥ D1 replay = 12 | 12 | yes |
| Held-out v2 sections | = 1.0 | 1.0 | yes |
| Admission vs Story 0278 run | unchanged | identical | yes |
| S4 replay mismatches | 0 | 0 | yes |

**D4 met.**

## Analysis (diagnosis only)

- The near-tie branch was not exercised by any new question. As in the
  Phase A replay, the threshold rests on V05 and T13 only.
- **Z02** (gap 0.0083) takes the best-first branch, but the expected section
  lies in neither the best chunk nor the extended prefix.
- The remaining v5 misses (Z01, Z04, Z06, Z09, Z13) occur with chunk 0 first
  or absent, so S4 does not apply there. Z10 is an admission miss.

## Operational state

- The backend ran `devlog-ai-backend:story0279-c7d048d4` (= `main`) with
  capture on for the run.
- Afterwards, capture was turned off and the backend redeployed with the same
  image and S4 live (see the Story run log for coverage and quota).

## Artifacts

- `ai-engine/evaluations/captures/story-0279-run2-{frozen,heldout-v2,heldout-v3,heldout-v4,heldout-v5}/`:
  24 / 12 / 13 / 20 / 16 reduced captures, with no response text.
- `ai-engine/evaluations/results/story-0279-adr-retrieval-run2-{frozen,heldout-v2,heldout-v3,heldout-v4,heldout-v5}.json`.
- `ai-engine/evaluations/results/story-0279-adr-sections-run2-{diagnosis,heldout-v4,heldout-v5}.json`
  (ADR SHA-256 recorded).
