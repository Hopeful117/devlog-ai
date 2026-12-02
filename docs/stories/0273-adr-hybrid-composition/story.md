# Story 0273 — ADR Hybrid Retrieval Composition

## Status and workflow record

**DESIGN VALIDATED — 2026-12-02 by the human project owner**, with the
recommended options P1–P5 (D1–D4 as written), then revised by the owner
(default lexical depth 3, held-out set added). Phase A accepted on
2026-12-02; Phase B run on 2026-12-02 under the owner's authorization.
**Story ACCEPTED — 2026-12-02 by the human project owner**: D4 rule met
(paraphrase hybrid recall@5 0.29 → 0.65, +36.1 points; keyword 1.0; negative
false positives unchanged), held-out hybrid 0.75 vs lexical 0.625, and the
Compose document budget (1–2 ADRs admitted) recorded as the remaining limit.

Registered in DevLog (`COMPLETED`, base `7db64d01`, target `c51279f3`), UUID
`116ce02d-9ec5-4008-8474-6ab025159f44`. Prepared from `origin/main` at `7db64d01` (Story 0272 accepted and merged).
Follow-up of the Story 0272 finding, in the
[Semantic Retrieval Provider Integration](../../epics/semantic-retrieval-provider-integration/epic.md)
Epic.

## Problem

Story 0272 measured ADR retrieval on 24 owner-validated questions
(`docs/evaluation/story-0272-adr-hybrid-retrieval-report.md`):

| Paraphrase questions | Recall@5 | First result correct |
|---|---|---|
| Lexical alone | 0.38 | 1/12 |
| Semantic alone | 0.94 | 11/12 |
| Hybrid (production) | 0.29 | 3/12 |

The semantic channel finds the right ADRs; the composition loses them. In 8
of 12 paraphrase questions the semantic top 5 held an expected ADR and none
was admitted. Three causes, from the code and the captures:

1. **Lexical discovery returns the whole corpus.**
   `AdrDocumentDiscoveryIndex.search` scores every ADR sharing at least one
   question term and returns all of them, with no cut-off (85 of 85 for every
   question). This follows Story 0260 ("all matching paths can enter the
   existing document admission step; do not impose a new selected-document
   quota").
2. **RRF fuses a full ranking with a short one.** Every semantic hit also has
   a lexical rank, so RRF (k=60, weights 1.0/1.0) compresses scores (86–94 in
   P01) and weak lexical top ranks stay ahead of strong semantic ranks. An
   offline recomputation reproduces the production order on 21 of 21
   questions: the code is correct, the inputs are unbalanced.
3. **Fewer ADRs are admitted than the budget allows.** The document budget
   (5 documents, 4,000 characters per document, 12,000 in total) should admit
   3 truncated ADRs, yet the captures show 1 ADR in 6 questions and 2 in 13.
   The cause is **not identified yet**: the files are far below the reader's
   1 MiB limit, and the run's backend logs were lost when the container was
   recreated.

## Goal

Make the hybrid composition keep the semantic channel's value without losing
the lexical channel's, and measure it with the frozen Story 0272 evaluation.

## Design (proposed)

### D1 — Explain and fix the admission shortfall first

Reproduce one Story 0272 capture (P01: fused order 049, 048, 052, 006, 035;
only 049 admitted) in a collector test against the real ADR files at
`8d222f4c`, find why the following candidates are not admitted, and fix it
if it is a defect. Add a per-candidate admission reason to the Story 0272
`AdrDiscoveryTrace` (admitted, skipped with the reader reason, or budget
exhausted) so that the next evaluation explains every non-admitted ADR.

### D2 — Balance the fusion inputs

Fuse the semantic ranking with the **lexical top N** (default N = the semantic
`max-results`, 10) instead of the full lexical list. All lexical matches stay
candidates and can still be admitted (Story 0260: no new selected-document
quota); only the RRF input is bounded. Configurable:
`devlog.retrieval.fusion.lexical-depth` (default 10). With no semantic hits,
the order stays the lexical order as today.

### D3 — Guarantee one confident semantic hit

When the top semantic hit has a cosine distance at or below a confidence
threshold (default 0.30, from the Story 0272 distribution: expected ADRs
averaged 0.278, unexpected 0.341), it is admitted even if the fused order
would not reach it, replacing the lowest-ranked admitted ADR. Configurable:
`devlog.retrieval.fusion.semantic-floor-distance` (`0` disables it). This is a
reserved admission slot, not a new quota.

### D4 — Measure with the frozen Story 0272 evaluation

Re-run the Story 0272 gold set, unchanged (digest `9df6359a…`), with the same
harness and capture v2, at the merge revision. Decision rule, fixed before
the run:

- **accept the composition change** if HYBRID recall@5 on paraphrases rises
  by at least **30 points** over the Story 0272 HYBRID baseline (0.29), keyword
  recall@5 stays at 1.0, and negative false positives do not rise;
- **partial** if the gain is between 10 and 30 points (report which of D2/D3
  helped, from the trace);
- **no effect** below 10 points.

Budget: 24 query embeddings (Gemini Free tier), run sequentially as in
Story 0272; 32 with the held-out set added by the owner's decision below.

## Out of scope

- Changing the document budget values (ADR-079 context budgets), unless D1
  shows the shortfall is a defect in how the budget is applied.
- Changing lexical scoring or the Story 0260 candidate set itself.
- Project-wide semantic retrieval, other document types, or a new model.
- Changing RRF k or channel weights (D2 balances the inputs instead).

## Acceptance criteria

1. A collector test reproduces the Story 0272 P01 case; the admission
   shortfall is explained, and fixed if it is a defect. The trace records an
   admission reason for every fused ADR.
2. Fusion uses the lexical top N; all lexical matches remain admission
   candidates; with no semantic hits the order is unchanged (regression tests).
3. A top semantic hit within the floor distance is admitted; with the floor
   at 0 the behaviour equals D2 alone (tests).
4. Defaults and the two properties are documented; Compose exposes them.
5. Phase B: the frozen Story 0272 evaluation is re-run at the merge revision
   within 24 calls, and the report applies the D4 rule against the Story 0272
   baseline.
6. Backend, MCP and AI Engine suites stay green.

## Decision points

- **P1:** bound the RRF input rather than the lexical candidate set (D2).
  *Recommended:* it keeps Story 0260's rule (every lexical match can be
  admitted) and only changes the ranking input. Alternative: a lexical
  relevance cut-off in discovery, which reverses Story 0260's "no new quota"
  decision.
- **P2:** semantic floor at 0.30 (D3). *Recommended* as a starting value from
  the measured distances; it is configurable and can be disabled.
- **P3:** D1 first, before D2/D3. *Recommended:* an admission defect would
  distort any fusion change.
- **P4:** D4 thresholds (30 points gain, keyword 1.0, no rise in false
  positives). *Recommended:* 30 points takes HYBRID from 0.29 to about the
  0.6 range, halfway to semantic alone.
- **P5:** Phase A (D1–D3, no provider call) and Phase B (D4 run, separately
  authorized). *Recommended*, as in Stories 0270 and 0272.

## Governing decisions

- ADR-079 (context budgets), ADR-080 (D6 similarity never changes trust, D7,
  D8 RRF fusion, D14), ADR-085 (question-driven discovery).
- Story 0260 (bounded lexical ADR discovery, no new selected-document quota),
  Story 0272 (evaluation, gold set, capture v2, finding).
- Epic invariant 5: lexical retrieval remains the safe fallback.

## Phase A implementation record (2026-12-02)

Implemented as designed (D1–D3, P1–P5), with no provider call and no
migration.

- **D1 — Admission shortfall explained; not a code defect.** The running
  backend uses the Compose defaults `REPOSITORY_CONTEXT_DOCUMENT_MAX_CHARS=20000`
  and `REPOSITORY_CONTEXT_DOCUMENT_MAX_TOTAL_CHARS=25000` (commit `70cc2972`,
  "chore: expose context runtime limits", 2026-11-04, outside any Story or
  ADR), not the `application.properties` values 4,000 / 12,000. With 20,000
  characters per document, one long ADR (about 15 KB) is read almost in full,
  leaving 10,000 for the next one, so 1–2 ADRs are admitted depending on ADR
  length. The budget loop applies these values correctly. Per the validated
  design, the values are not changed here; the admission loop was extracted
  into `admitWithinBudget` (unchanged rules) and the trace now records
  `admissions` per considered ADR (`ADMITTED`, `ADMITTED_TRUNCATED`,
  `BUDGET_EXHAUSTED`, `SKIPPED:<reason>`, `UNAVAILABLE`).
- **D2 — Bounded fusion input.** `devlog.retrieval.fusion.lexical-depth`
  (default 10, `0` = whole list): only the lexical top N enter RRF; every
  lexical match stays a candidate and can be admitted (Story 0260).
- **D3 — Semantic floor.** `devlog.retrieval.fusion.semantic-floor-distance`
  (default 0.30, `0` = off). If the top semantic ADR is within the floor and
  was not admitted, admission is re-run with it in place of the
  lowest-ranked admitted ADR; the trace records `semanticFloorApplied`.
- Compose exposes `RETRIEVAL_FUSION_LEXICAL_DEPTH` and
  `RETRIEVAL_FUSION_SEMANTIC_FLOOR_DISTANCE`; the harness reports admission
  reasons and the floor per question.

### Offline simulation on the Story 0272 captures (finding for P1/P2)

Recomputing the order from the 24 real captures (expected ADR in the top 2 of
the order; admission itself depends on ADR length):

| Lexical depth | Floor | Paraphrase top 1 | Paraphrase top 2 | Keyword top 2 |
|---|---|---|---|---|
| whole list (today) | off | 3/12 | 4/12 | 8/8 |
| 10 (validated default) | off | 3/12 | 4/12 | 8/8 |
| 10 | 0.30 | 6/12 | 7/12 | 8/8 |
| 5 | 0.30 | 6/12 | 8/12 | 8/8 |
| 3 | 0.30 | 6/12 | **11/12** | 8/8 |

**The validated default depth 10 has no effect on this data**; the floor
does. Depth 3 with the floor gives the best order. Caveat: these values are
tuned on the same 24 questions the Phase B run would measure, so a Phase B
result with a tuned default would be optimistic. The defaults are kept as
validated (10 and 0.30) until the owner decides.

Tests: `DocumentBodyCollectorTest` (3 new: deployed-budget admission reasons,
bounded fusion input with lexical matches kept as candidates, semantic floor
on/off/strict), `ComposeRetrievalDefaultsTest` (new defaults),
`test_adr_retrieval_evaluation.py` (admission reasons and floor reported).

Full suites (one at a time):

- Backend `./backend/mvnw -pl backend -am clean verify -B`: **2,251 tests,
  0 failures, 0 errors, 2 skipped**; all JaCoCo checks met.
- MCP `./backend/mvnw -pl mcp-server -am verify -B`: **190 tests,
  0 failures**; coverage checks met.
- AI Engine `pytest -q`: **1,130 passed**, 0 failed.

### Owner decision (2026-12-02): depth 3 and a held-out set

From the simulation, the owner set the default lexical depth to **3** (floor
stays 0.30), revising the validated default of 10, and added a **held-out
set** to Phase B so that the tuning on the Story 0272 questions is checked on
unseen questions.

- Default changed in `DocumentBodyCollector`, `application.properties`,
  Compose and `ComposeRetrievalDefaultsTest`.
- Held-out set `ai-engine/evaluations/scenarios/story-0273-adr-retrieval-heldout-v1/manifest.json`:
  8 paraphrase questions (H01–H08) on ADRs not used as paraphrase targets in
  the Story 0272 set, drafted after the depth was chosen and not used for
  tuning. Lint test: title-word overlap, existing paths, content guard, no
  overlap with the Story 0272 questions. **Validated as the oracle by the
  human project owner on 2026-12-02** (status `OWNER_VALIDATED`, unchanged
  questions and expected ADRs). Frozen digest (SHA-256)
  `9d0bca2b24028e3240480847f3a35ae5bd908ffbb7efadda742f3ab33a72c6cb`.
- The harness evaluates a paraphrase-only set (metrics, no D4 verdict).

Phase B therefore runs **32 query embeddings**: the frozen Story 0272 set (24,
D4 rule) and the held-out set (8). The held-out set has no earlier baseline:
its hybrid result is compared with lexical alone and semantic alone, all
three derived from the same run.

Full suites after the change (one at a time): Backend **2,251 tests,
0 failures, 2 skipped**, JaCoCo met; MCP **190 tests, 0 failures**, coverage
met; AI Engine **1,133 passed**.

Open: the separately authorized Phase B run.

## Phase B run log (2026-12-02, agent-driven, owner-authorized)

- **Deployment.** Backend built at `c51279f3` (PR #271 merge; CI did not run
  because of a GitHub Actions outage; the code was verified locally).
  Verified `pg_dump` (60/60 tables, 0 errors). Environment diff limited to
  the image, capture on with a host bind mount (local overlay only), and the
  two new settings (`RETRIEVAL_FUSION_LEXICAL_DEPTH=3`,
  `RETRIEVAL_FUSION_SEMANTIC_FLOOR_DISTANCE=0.30`). AI Engine, Postgres,
  frontend and Keycloak untouched.
- **Coverage.** Re-index generation `5b2e96c6…` at `c51279f3`: `COMPLETE`,
  85/85 ADRs, 244/244 chunks, **0 provider calls**.
- **Run (17:20–17:24Z).** 24 frozen and 8 held-out questions through
  `get_engineering_context(question, revision=c51279f3)`, sequentially:
  32 v2 captures, **32 query embeddings, all HTTP 200**, quota `AVAILABLE`
  before and after.
- **Clean-up.** Capture off, mount removed, backend redeployed without error.
- **Artifacts.** Reduced captures (paths, ranks, distances, admission
  reasons; no text) in `ai-engine/evaluations/captures/story-0273-run1-frozen/`
  and `...-heldout/`; results in `ai-engine/evaluations/results/`; report
  `docs/evaluation/story-0273-adr-hybrid-composition-report.md`.

**Outcome.** D4 rule **met**: paraphrase hybrid recall@5 **0.29 → 0.65**
(+36.1 points, threshold 30), keyword recall 1.0, negative false positives
unchanged. Held-out set: hybrid 0.75 vs lexical 0.625 (semantic alone 1.0).
Remaining limit: the Compose document budget admits only 1–2 ADRs per
question (see the report).
