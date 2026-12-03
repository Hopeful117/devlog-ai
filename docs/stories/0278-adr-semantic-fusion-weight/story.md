# Story 0278 — ADR Semantic Fusion Weight

## Status and workflow record

**DESIGN VALIDATED — 2026-12-03 by the human project owner** (D1–D3 as
written; Q1–Q2 with the recommended answers: semantic weight 1.5, held-out v4
accepted as drafted). Held-out v4 `OWNER_VALIDATED` on 2026-12-03 before any
simulation (SHA-256 `101b1daa…`). Registered in DevLog, UUID
`c8e8277d-16d7-4725-b930-1698196fad07`. Phase A authorized by the owner on
2026-12-03. **Phase A accepted — 2026-12-03 by the human project owner**
(with the corrected order explanation and the pinned Story 0273 test). Phase B
authorized and run on 2026-12-03; D3 met. **STORY ACCEPTED — 2026-12-03 by the
human project owner**, with D1 kept live (ADR semantic weight 1.5). Prepared on `claude/story-0278-adr-admission` from
`origin/main` at `cffdb04e` (Stories 0276 and 0277 merged; D1 excerpts live).
This Story targets the larger remaining loss named by the owner after
Story 0277: ADR **admission**. It belongs to the
[Semantic Retrieval Provider Integration](../../epics/semantic-retrieval-provider-integration/epic.md)
Epic. DevLog preflight and repository evidence:
[repository-analysis.md](repository-analysis.md).

## Problem

In the Story 0277 Phase B captures (revision `f588d2f4`), 5 expected ADRs of
paraphrase questions are not admitted:

| Question | Expected ADR | Semantic rank | Eligible lexical rank | Admitted instead |
|---|---|---|---|---|
| T01 | ADR-016 | 3 | — | lexical-only ADR-058, ADR-084 |
| T05 | ADR-049 | 3 | — | lexical-only ADR-027, ADR-080, ADR-076 |
| P02 | ADR-020 | 3 | — | lexical-only ADR-069, ADR-059, ADR-063 |
| T02 | ADR-018 | 5 | — | lexical-only ADR-080, ADR-042 |
| P05 | ADR-014 | — | — | not found by either channel |

Held-out v3 hybrid recall@5 is 0.769, while the semantic channel alone
reaches 1.0.

The cause is the fusion: RRF with equal weights (k = 60) over the lexical
top 3 (Story 0273 D2) and the semantic ranking. The resulting order
alternates lexical 1, semantic 1, lexical 2, semantic 2, lexical 3. The five
slots therefore go to the lexical top 3 and the semantic top 2. A semantic
rank-3 ADR always loses to the third lexical-only ADR, even after the
Story 0275 cut-off has kept only lexical hits covering half the question.

## Offline estimate

The fusion can be replayed exactly from the captures (eligible lexical list,
semantic ranking). The replica mirrors `RetrievalFusionService` and the
collector order:

- 0–100 score rounded half-up;
- ties broken by eligible lexical position, then ADR number.

It reproduces **49/49** admitted lists of the Story 0277 run. Candidate rules
on the same captures:

| Rule | Frozen paraphrase recall@5 / MRR | Held-out v2 recall / MRR | Held-out v3 recall / MRR | Keyword recall / MRR | Negative false positives |
|---|---|---|---|---|---|
| Current (equal weights, depth 3) | 0.931 / 0.604 | 1.0 / 0.687 | 0.769 / 0.471 | 1.0 / 1.0 | 0.5 / 0.5 |
| Lexical depth 2 | 0.931 / — | 1.0 / — | 0.769 / — | 1.0 | 0.5 |
| Lexical depth 1 | 0.944 / — | 1.0 / — | 0.923 / — | 1.0 | 0.5 |
| 3 slots reserved for the semantic top 3 | 0.972 / 0.604 | 1.0 / 0.687 | 0.923 / 0.501 | 1.0 / 1.0 | 0.5 |
| **Semantic weight 1.5 (lexical 1.0)** | **0.944 / 0.771** | **1.0 / 0.771** | **1.0 / 0.579** | **1.0 / 1.0** | **0.5** |

Semantic weights 1.2 to 2.0 give identical results (plateau). Between 1.0
and 1.2 the results vary (1.02: v3 0.923; 1.1: v3 1.0, lower MRR). The
chosen 1.5 sits in the middle of the plateau, away from the unstable region.

Effect on the order (corrected during Phase A, see the implementation
record):

1. ADRs found by both channels stay first.
2. Then come the semantic-only ADRs, in semantic order.
3. Lexical-only ADRs follow.

A semantic-only ADR at rank *n* outranks a lexical-only rank 1 as soon as
1.5/(60+*n*) > 1/61, that is *n* < 31, and the semantic list holds at most
10 ADRs. With 1.2 the bound is *n* < 13, which is why 1.2–2.0 form a plateau.
Lexical evidence therefore acts as a booster for ADRs the semantic channel
also found, and as a fallback after it. The measured figures above come from
the exact replay and are unaffected by this correction.

These questions were used for the diagnosis, so D3 measures on a new set.

## Decisions proposed

### D1 — ADR-specific semantic fusion weight

The question-driven ADR fusion in `DocumentBodyCollector` uses its own weights:

- semantic `devlog.retrieval.adr-fusion.semantic-weight`, default **1.5**;
- lexical `devlog.retrieval.adr-fusion.lexical-weight`, default 1.0;
- Compose `RETRIEVAL_ADR_FUSION_SEMANTIC_WEIGHT` /
  `RETRIEVAL_ADR_FUSION_LEXICAL_WEIGHT`.

The global `devlog.retrieval.fusion.*-weight` used by
`DeterministicEvidenceRanker` is unchanged, so evidence ranking outside ADR
discovery is not affected.

Unchanged:

- k = 60;
- lexical depth 3;
- the lexical cut-off (Story 0275);
- the semantic floor (Story 0273 D3);
- the 0–100 rounding and the tie-breaks;
- the budget and the excerpts.

Setting both weights to 1.0 restores the current order exactly.

### D2 — Replay of the equal-weight order

The harness (`adr_retrieval.py`) gains a condition `HYBRID_EQUAL_WEIGHTS`. It
rebuilds the current fused order from the same capture, using the replica
above, which is checked against production. With and without D1 then come
from one live run, as `HYBRID_UNFILTERED` does for Story 0275. The capture
protocol is unchanged: eligible lexical list and semantic ranking are already
traced.

### D3 — Measuring run and decision rule (fixed before the run)

New **held-out v4** set,
`ai-engine/evaluations/scenarios/story-0278-adr-admission-heldout-v4/manifest.json`:

- 20 questions: 12 paraphrase, 4 keyword, 4 negative;
- on ADRs never used by any earlier set;
- drafted from ADR titles and decision openings, owner-validated before any
  simulation.

Phase B replays held-out v4 (20), frozen (24), held-out v2 (12) and held-out
v3 (13) at the merge revision: about 69 query embeddings, Gemini Free tier.

The Story is accepted when all hold:

- **held-out v4:**
  - paraphrase hybrid recall@5 with D1 ≥ equal-weight replay, and MRR not
    lower;
  - keyword recall@5 = 1.0 with keyword MRR not lower than equal weights;
  - negative false positives not higher than equal weights;
- **frozen:** paraphrase recall@5 ≥ 0.931, keyword recall 1.0, negative false
  positives ≤ 0.5;
- **held-out v2:** recall 1.0;
- **sections:** frozen section delivered@5 ≥ 0.471 and held-out v2 = 1.0
  (admission changes must not cost delivered sections).

Otherwise the report records the values and the Story returns to the owner
without tuning in the same run.

## Phase A implementation record

- **D1.**
  - `RetrievalFusionService.fuseReferences(lexical, semantic, k, lexicalWeight, semanticWeight)`
    overload; the existing 3-argument method delegates to it with the global
    weights, so `DeterministicEvidenceRanker` is unchanged (its 11 tests are
    unchanged and green).
  - `DocumentBodyCollector` passes `devlog.retrieval.adr-fusion.lexical-weight`
    (1.0) and `…semantic-weight` (1.5) to the ADR fusion.
  - `application.properties`, Compose `RETRIEVAL_ADR_FUSION_{LEXICAL,SEMANTIC}_WEIGHT`,
    `ComposeRetrievalDefaultsTest`.
- **Correction of the design explanation (found by the D1 test).** With
  1.5/1.0, every semantic-only ADR of the (at most 10) semantic ranking
  outranks every lexical-only ADR of the lexical top 3. The order is: both
  channels, then semantic-only, then lexical-only. It does not alternate as
  first written. The "Effect on the order" paragraph was corrected. The
  offline figures came from the exact replay and are unchanged.
- **D2.** `adr_retrieval.py`:
  - `weighted_hybrid` (exact mirror: eligible lexical top 3, k = 60, 0–100
    rounded half-up, eligible position, ADR number) and condition
    `HYBRID_EQUAL_WEIGHTS`;
  - test: it reproduces **49/49** admitted lists of the Story 0277 captures
    (equal weights live).
- **Tests.**
  - `RetrievalFusionServiceTest.explicitWeightsOverrideTheGlobalOnesWithoutChangingThem`;
  - `DocumentBodyCollectorTest`:
    `semanticWeightAdmitsTheSemanticRankThreeAheadOfTheLexicalOnlyRankThree`,
    `equalAdrWeightsReproduceTheStory0273Order`;
  - `fusionUsesOnlyTheLexicalTopNButKeepsEveryLexicalMatchAsCandidate` (Story
    0273 D2) now pins 1.0/1.0, because it checks the lexical depth with an
    equal-weight score;
  - harness: equal-weight replay (49/49), semantic-first order;
  - held-out v4 lint.
- **Verification (2026-12-03, one suite at a time, `MAVEN_OPTS=-Xmx768m`).**
  - Backend `verify`: 2,279 tests, 0 failures, 2 skipped (unchanged).
  - MCP server: 190, 0 failures.
  - AI Engine: 1,150 passed.

## Phase B run log

Phase B authorized by the owner on 2026-12-03. Report:
[story-0278-adr-semantic-fusion-weight-report.md](../../evaluation/story-0278-adr-semantic-fusion-weight-report.md).

- **Deployment.**
  - Image `devlog-ai-backend:story0278-4998762c` (merge revision `4998762c`).
  - Verified `pg_dump` beforehand (60 tables, 0 errors).
  - The env diff showed only the image, capture and the new ADR fusion
    variables (1.5 / 1.0).
  - Capture ran in the local overlay only.
  - ADR coverage `COMPLETE` at `4998762c`.
- **Run.**
  - 69 questions sent one after another: held-out v4 20, frozen 24,
    held-out v2 12, held-out v3 13.
  - 69 embeddings, all HTTP 200; 69 captures, no ADR warnings.
  - Interrupted once (client usage limit) after 52 questions, then resumed
    at V09 on the same backend; no duplicates.
- **D3 met.**
  - Held-out v4 paraphrase: recall 0.917 = equal weights; MRR 0.618 against
    0.486. Gained W05, lost W01 (ADR-003, lexical-only).
  - Held-out v4 keyword 1.0 / 1.0; negative false positives 0.0, same as
    equal weights.
  - Frozen 0.944 / 1.0 / 0.5; held-out v2 1.0.
  - Section delivered: frozen 0.529, held-out v2 1.0.
  - Held-out v3: recall 1.0 (was 0.769), section delivered 0.462 (was
    0.385).
- **After the run.**
  - Capture turned off; the env diff showed only the capture variables.
  - Backend redeployed with D1 live (1.5 / 1.0).
  - Coverage still `COMPLETE` at `4998762c` (85/85, 244 chunks).
  - Quota `AVAILABLE`.

## Acceptance criteria

1. The ADR fusion uses the ADR-specific weights; global fusion weights and
   `DeterministicEvidenceRanker` are untouched (test).
2. With semantic weight 1.5, a semantic rank-3 ADR is admitted ahead of a
   lexical-only rank-3 ADR (collector test); with 1.0/1.0 the current order
   is reproduced exactly (test).
3. Properties and Compose variables with defaults 1.5 / 1.0;
   `ComposeRetrievalDefaultsTest`.
4. `HYBRID_EQUAL_WEIGHTS` reproduces the Story 0277 admitted lists (49/49
   test fixture).
5. Held-out v4 owner-validated before any simulation; a lint test checks it
   is new and covers the three classes.
6. Full backend, MCP and AI Engine suites pass, run one at a time.
7. Phase B report with the D3 verdict.

## Non-goals

- Changing k, the lexical depth, the cut-off, the semantic floor or the
  semantic max distance.
- ADRs found by neither channel (P05 / ADR-014).
- Project-wide semantic retrieval (still off) and the global fusion weights.

## Open questions for the owner

- **Q1** Default semantic weight 1.5? Recommended: yes, the middle of the
  measured 1.2–2.0 plateau.
- **Q2** Is the draft held-out v4 acceptable (questions and expected ADRs;
  W06 expects ADR-034 and ADR-048)?
