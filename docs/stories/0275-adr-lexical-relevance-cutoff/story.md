# Story 0275 — ADR Lexical Relevance Cut-off

## Status and workflow record

**DESIGN VALIDATED — 2026-12-02 by the human project owner** (D1–D4 as
written, default threshold 0.5, Story 0260 rule superseded for
question-driven requests with a live semantic channel; Q2 recommended answer).
Held-out v2 owner-validated on 2026-12-02. **Phase A accepted — 2026-12-02
by the human project owner.** Phase B run on 2026-12-02 under the owner's
authorization. **Story ACCEPTED — 2026-12-02 by the human project owner**:
D4 met (frozen paraphrase hybrid recall@5 0.861 → 0.931, keyword 1.0,
negative false positives 1.0 → 0.5; held-out v2 recall 1.0 with and without
the cut-off, negative false positives 1.0 → 0.5), with the held-out v2 MRR
cost (0.792 → 0.688) recorded.
Registered in DevLog, UUID `080728bd-2998-4aa4-9893-63bc31b4dbdb`, base
`5a837749`. Prepared on `claude/story-0275-adr-lexical-cutoff`, stacked on the
Story 0274 branch (`5a837749`, accepted, not merged: GitHub Actions outage).
Follow-up of the Story 0274 remaining limits, in the
[Semantic Retrieval Provider Integration](../../epics/semantic-retrieval-provider-integration/epic.md)
Epic.

## Problem

Story 0274 measured (revision `c51279f3`):

- **Negative questions:** hybrid false positives 1.0. Four off-topic
  questions (frontend colours, on-call rotation, parking, app-store releases)
  each still receive ADRs.
- **Lexical noise:** lexical discovery returns on average 70 of 85 ADRs per
  question. Its top 3 feed the RRF fusion (Story 0273 D2) and the rest fill
  the five slots by lexical relevance. Three frozen paraphrases (P02, P05,
  P07) lose an expected ADR that the semantic channel ranks in its top 5.

Cause: `AdrDocumentDiscoveryIndex.search` returns every ADR sharing at least
one non-stop-word with the question. One shared generic term ("frontend",
"team", "application") is enough. Story 0260 chose this on purpose: "all
matching paths can enter the existing document admission step". With the
semantic channel now live, that rule lets weak lexical matches fill the
context for off-topic questions (negatives) and crowd out better semantic
matches (paraphrases).

## Offline estimate

A Python replica of the lexical index and the composition (BM25-like score,
RRF with the lexical top 3, priority order, five slots) reproduces production
exactly: 32/32 lexical rankings and 32/32 admitted sets of the Story 0274
captures. Candidate rules, on the same captures:

| Lexical rule | Frozen paraphrase | Held-out | Keyword | Negative FP |
|---|---|---|---|---|
| None (Story 0274) | 0.861 | 0.938 | 1.0 | 1.0 |
| Score ≥ 30 % of the top score | 0.861 | 0.938 | 1.0 | 1.0 |
| Top 10 lexical hits only | 0.903 | 0.938 | 1.0 | 1.0 |
| ≥ 2 distinct question terms matched | 0.861 | 0.938 | 1.0 | 0.75 |
| **≥ 50 % of distinct question terms matched** | **0.931** | **0.938** | **1.0** | **0.5** |
| ≥ 67 % of distinct question terms matched | 0.944 | 1.0 | 1.0 | 0.25 |

Score-relative and top-N rules do not change negatives: the five slots stay
full. Only a **term-coverage** rule removes off-topic matches. Above 50 %,
lexical discovery returns nothing for 6–14 of the 28 non-negative questions
and the result relies entirely on the semantic channel.

**Lexical-only mode.** When the semantic channel is unavailable (quota,
coverage at another revision — the case of every DevLog preflight run today
with `COVERAGE_REVISION_MISMATCH`), the same 50 % rule lowers paraphrase recall
from 0.375 to 0.194. The cut-off must therefore apply only when semantic
discovery actually ran.

The two remaining negative false positives are out of this Story's reach:
N02 matches 3 of 5 terms in ADR-072 ("call", "operations", "team"), and N04
gets one semantic hit at distance 0.395 (semantic max distance 0.40).

The threshold was chosen on the questions it is measured on; D4 adds new
questions to measure it without that bias.

## Decisions proposed

### D1 — Term-coverage eligibility for lexical ADR hits

A lexical hit is eligible only if it matches at least
`devlog.retrieval.adr-lexical.min-term-coverage` of the question's distinct
non-stop-word terms (default **0.5**; `0` disables, restoring Story 0260
behaviour). `AdrDocumentDiscoveryIndex.Hit` reports the matched-term count
and the question term count; the filter is applied in `DocumentBodyCollector`
before fusion and admission. Score, order and tie-break are unchanged.

**Owner decision required:** this supersedes the Story 0260 rule "all
matching paths can enter the existing document admission step" for
question-driven requests where D2 applies. ADR-085 is respected: it does not
prescribe a scoring formula or ranking algorithm and allows explicit
candidate limits.

### D2 — Only when the semantic channel ran

The cut-off applies only when semantic ADR discovery completed for the
request (no `ADR_SEMANTIC_DISCOVERY_OMITTED` warning). Otherwise every
lexical match stays eligible (current behaviour). Story-relation candidates
(ADRs referenced by a scoped Story) are never filtered.

### D3 — Traceability

`AdrDiscoveryTrace` keeps the full lexical ranking and adds the eligible
subset (`lexicalEligible`) and whether the cut-off applied. Capture v2 stays
compatible (new optional fields); the harness can then compute "with" and
"without" cut-off from the same live run.

### D4 — Measuring run and decision rule (fixed before the run)

Phase B replays the frozen set (24) and the Story 0273 held-out set (8), plus
a **new held-out set v2** (8 paraphrase + 4 negative questions, drafted and
owner-validated before any simulation on them). Budget: 44 query embeddings,
Gemini Free tier.

Story accepted when all hold:

- frozen paraphrase hybrid recall@5 ≥ 0.861 (no regression from Story 0274);
- frozen keyword hybrid recall@5 = 1.0;
- frozen negative false positives ≤ 0.5;
- on held-out v2, paraphrase recall with the cut-off ≥ recall without it
  (both computed from the same captures via D3), and negative false
  positives lower with the cut-off than without.

Otherwise the report records the values and the Story returns to the owner
without tuning in the same run.

## Acceptance criteria

1. A lexical hit below the coverage threshold is not a candidate when the
   semantic channel ran; it is when the channel was omitted.
2. Threshold `0` restores the Story 0274 candidate set exactly.
3. Story-relation ADR candidates are never filtered.
4. The trace and capture carry the full lexical ranking and the eligible
   subset; older captures still load in the harness.
5. Property and Compose variable with default 0.5; `ComposeRetrievalDefaultsTest`.
6. Full backend, MCP and AI Engine suites pass, run one at a time.
7. Held-out v2 owner-validated before the run; Phase B report with the D4
   verdict.

## Non-goals

- Changing lexical scoring, stop words or the index.
- Changing the semantic max distance (N04) or fusion parameters.
- Applying the cut-off to requests without a question.

## Phase A implementation record

- **Held-out v2.** `ai-engine/evaluations/scenarios/story-0275-adr-retrieval-heldout-v2/manifest.json`
  (8 paraphrase, 4 negative), `OWNER_VALIDATED` on 2026-12-02 before any
  simulation or run used it (SHA-256 `f6873daf…`); lint test
  `test_story_0275_heldout_v2_is_new_lint_clean_and_mixed`.
- **D1.** `AdrDocumentDiscoveryIndex.Hit` gains `matchedTerms` (distinct
  question terms present) and `SearchResult` gains `questionTerms`; score and
  order unchanged. Compatibility constructors report "unknown" (−1 / 0),
  which never filters. `DocumentBodyCollector` keeps a lexical hit when
  `matchedTerms ≥ coverage × questionTerms`. Property
  `devlog.retrieval.adr-lexical.min-term-coverage` (0.5), Compose
  `RETRIEVAL_ADR_LEXICAL_MIN_TERM_COVERAGE`.
- **D2.** The semantic ADR discovery call now runs before the lexical loop
  (warning order unchanged); the cut-off applies only when it returned no
  omission. A Story-relation candidate is never removed: an ineligible
  lexical hit simply does not mark it as question-discovered.
- **D3.** `AdrDiscoveryTrace` gains `lexicalEligible` and
  `lexicalCutoffApplied` (compatibility constructors kept); capture v2 carries
  them. The harness reads them and adds the condition `HYBRID_UNFILTERED`,
  which rebuilds the hybrid order without the cut-off from the same capture
  (RRF of the lexical top 3 with the semantic ranking, then lexical rank and
  ADR number). On the 32 Story 0274 captures it reproduces the admitted sets
  exactly (32/32).
- **Tests.** Index: `reportsDistinctMatchedQuestionTermsPerHitWithoutChangingTheOrder`.
  Collector: `lexicalHitsBelowTheTermCoverageAreDroppedWhenTheSemanticChannelRan`,
  `everyLexicalHitStaysWhenTheSemanticChannelWasOmitted`,
  `zeroCoverageRestoresEveryLexicalCandidate`,
  `storyRelationAdrIsNeverRemovedByTheCutoff`. Compose defaults. Harness:
  `test_story_0275_unfiltered_hybrid_rebuilds_the_order_without_the_cutoff`,
  `test_story_0275_heldout_v2_loads`.

## Phase B run log (2026-12-02, agent-driven, owner-authorized)

- **Deployment.** Backend built from the Phase A branch commit `a0d9e3e8`
  (`devlog-ai-backend:story0275-a0d9e3e8`; GitHub Actions outage). Verified
  `pg_dump` (60/60 tables, 0 errors). Environment diff limited to the image,
  `RETRIEVAL_ADR_LEXICAL_MIN_TERM_COVERAGE=0.5` and capture on (local overlay
  only). AI Engine, Postgres, frontend and Keycloak untouched.
- **Run.** Frozen 24 and H01–H06 pinned to `c51279f3` (coverage `COMPLETE`
  there). The owner merged PR #272 meanwhile; the sync re-indexed at
  `f5d4382f` (0 provider calls, ADR files identical). H07 then ran without
  the semantic channel and was excluded; H08 was not run. Held-out v2 (12)
  pinned to `f5d4382f`. **42 query embeddings, all HTTP 200**; quota
  `AVAILABLE` throughout.
- **Clean-up.** Capture off, mount removed, backend redeployed without error
  (still the `a0d9e3e8` build until the merge).
- **Artifacts.** `ai-engine/evaluations/captures/story-0275-run1-{frozen,heldout,heldout-v2}/`,
  `ai-engine/evaluations/results/story-0275-adr-retrieval-run1-{frozen,heldout-v2,heldout-partial}.json`,
  report `docs/evaluation/story-0275-adr-lexical-cutoff-report.md`.

**Outcome. D4 met**: frozen paraphrase hybrid recall@5 0.861 → **0.931**,
keyword 1.0, negative false positives 1.0 → **0.5**; held-out v2 paraphrase
recall 1.0 with and without the cut-off, negative false positives 1.0 →
**0.5**. Observed cost: held-out v2 MRR 0.792 → 0.688 (expected ADR one or two
ranks lower in three questions).

## Open questions for the owner

- **Q1** Default threshold 0.5 (recommended) or 0.67 (fewer false positives,
  but lexical becomes empty for half the questions)?
- **Q2** Should the eligible-hit filter also apply when the question has only
  one or two distinct terms? Recommended: yes (with one term the rule keeps
  any hit containing it; with two, hits matching either).
