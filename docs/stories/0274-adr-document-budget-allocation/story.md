# Story 0274 — ADR Document Budget Allocation

## Status and workflow record

**DESIGN VALIDATED — 2026-12-02 by the human project owner** (D1–D4 as
written; Q1 and Q2 with the recommended answers: properties alignment left to
a separate Story, fair share applied everywhere). **Phase A accepted —
2026-12-02 by the human project owner**, with D1 limited to question-driven
requests (see the implementation record). Phase B run on 2026-12-02 under
the owner's authorization, on the unmerged Phase A build (GitHub Actions
outage). **Story ACCEPTED — 2026-12-02 by the human project owner**: D4 met
(frozen paraphrase hybrid recall@5 0.65 → 0.861, keyword 1.0, held-out
0.9375, no non-ADR document for question-only requests, 0 `BUDGET_EXHAUSTED`).
Registered in DevLog, UUID `d2d52793-af46-44b0-b296-b56b6a9856ff`, base
`c51279f3`. Prepared from `origin/main` at `c51279f3` (Story 0273 Phase A
merged; the Phase B report is in PR #272, not yet merged).
Follow-up of the Story 0273 remaining limit, in the
[Semantic Retrieval Provider Integration](../../epics/semantic-retrieval-provider-integration/epic.md)
Epic.

## Problem

Story 0273 Phase B showed that the semantic channel and the fused ranking now
hold the expected ADRs, but only one or two ADRs reach the context:

| Phase B (revision `c51279f3`) | ADMITTED | ADMITTED_TRUNCATED | BUDGET_EXHAUSTED |
|---|---|---|---|
| Frozen set, 24 questions | 24 | 24 | 48 |
| Held-out set, 8 questions | 8 | 8 | 16 |

Two causes, from the code and the captures (details in
[repository-analysis.md](repository-analysis.md)):

1. **An unrelated Story takes the first slot of a question-only request.**
   Without a `storyId`, `RepositoryContextAdapter` passes every project Story
   in `AnalysisContext.engineeringStories()`.
   `DocumentBodyCollector.collect` then treats `stories.getFirst()` as the
   main Story. That arbitrary Story gets category priority 0, one of the five
   document slots and about 12,000 characters of the 25,000-character budget.
   Its own ADR and Story references also become candidates. This is a defect:
   the request did not ask for a Story. It also affects `devlog_story_agent`
   calls made without `storyId`.
2. **The per-document cap lets one ADR take almost all the rest.** The
   Compose budget is 20,000 characters per document and 25,000 in total
   (raised in PR #245 so that a ~16,000-character `story.md` is admitted
   whole). ADRs have a median of 7,389 characters (p75 14,922, p90 24,865,
   max 62,530). The first admitted ADR can use up to 20,000 characters and
   the next one gets the remainder, truncated. Four ADR slots yield 1.9 ADRs
   on average.

## Offline estimate

A simulation replays the Phase B captures (fused order, ADR sizes at
`c51279f3`) under candidate allocation rules. It approximates production
(it does not replay the semantic floor), so the absolute values are
indicative (± 0.1); the comparison between rules is what matters.

| Rule | Frozen paraphrase recall@5 | Held-out recall@5 | ADRs admitted per question |
|---|---|---|---|
| Current (unrelated Story present, cap 20,000) | 0.61 | 0.63 | 1.9 |
| D1 only (no unrelated Story) | 0.82 | 0.88 | 3.0 |
| D1 + D2 fair share | 0.86 | 0.94 | 5.0 |
| D2 fair share with a 12,000-character Story (story-scoped request) | 0.86 | 0.94 | 4.0 |

The total document budget (25,000 characters) is unchanged in every rule,
so the prompt size does not grow.

## Decisions proposed

### D1 — A main Story only when the request names one

`DocumentBodyCollector` treats a Story as the main Story only when the
request is scoped to that Story (`storyId` resolved by the adapter). A
question-only request has no main Story, no Story-reference expansion, and
its five document slots go to the discovered ADRs. The scope is carried
explicitly (a field of `ContextRequest`), not inferred from the size of
`engineeringStories()`, because a project with a single Story would be
misread.

Story-scoped requests are unchanged: the named Story is admitted first, whole
when it fits the per-document cap (PR #245 intent preserved).

### D2 — Fair share of the remaining budget between the other documents

In `admitWithinBudget`, the main Story keeps its current limit
(`min(max-characters-per-document, remaining)`). Every other candidate gets

```text
limit = min(max-characters-per-document, remaining / candidates left)
```

A short document leaves its unused share to the following ones. No new
property: the rule derives from the existing three values. Admission order,
the Story 0243 truncation rule (oversized documents admitted `TRUNCATED`),
the admission reasons (Story 0273 D1) and the semantic floor (Story 0273 D3)
are unchanged.

Consequence, accepted by this design: about 80 % of admitted ADRs are
truncated to a prefix of 3,000–5,000 characters (Status, Context and usually
the start of the Decision). A section-aware excerpt is out of scope.

### D3 — Budget values unchanged

The Compose values stay 5 / 20,000 / 25,000. The `application.properties`
defaults (5 / 4,000 / 12,000) are not changed by this Story; the divergence
is recorded (see Open question Q1).

### D4 — Measuring run and decision rule (fixed before the run)

Phase B replays the frozen set (24 questions) and the held-out set (8) at the
merge revision, with the Story 0272 harness, as in Story 0273. Budget: 32 query
embeddings, Gemini Free tier.

Story accepted when all hold:

- frozen paraphrase hybrid recall@5 ≥ 0.80 (Story 0273: 0.65);
- frozen keyword hybrid recall@5 = 1.0;
- held-out hybrid recall@5 ≥ 0.75 (no regression);
- no capture with a non-ADR document admitted for a question-only request.

Otherwise the report records the measured values and the Story returns to the
owner without tuning in the same run.

## Acceptance criteria

1. A question-only request admits no Story document; covered by a collector
   test where `engineeringStories()` holds several Stories and no `storyId`.
2. A story-scoped request still admits its Story first and whole when it fits
   (regression test with a 16,000-character Story).
3. Fair share: with five ADRs larger than 5,000 characters and a 25,000
   budget, all five are admitted (`ADMITTED_TRUNCATED`); a short ADR passes
   its unused share to the next one; no budget is exceeded.
4. Admission reasons and the capture v2 trace are unchanged in format.
5. Full backend, MCP and AI Engine suites pass, run one at a time.
6. Phase B report with the D4 verdict and the reduced captures.

## Non-goals

- Changing the Compose or `application.properties` budget values.
- Section-aware ADR excerpts, summaries or chunk-level admission.
- Lexical relevance cut-off (negative-question false positives); separate work.
- Changing the selected-document quota (5) or the priority order.

## Phase A implementation record

- **D1 carrier.** The requested Story is carried by `RepositoryRevisionScope`
  (new nullable `storyId`, set by `RepositoryContextAdapter` from the
  resolved `storyId`). The scope is already the single execution scope
  "resolved once, propagated to all repository-context consumers"; this
  avoids a new `RepositoryContextService.build` signature. A 5-argument
  constructor keeps existing call sites unchanged.
- **D1 extent (implementation decision, for owner review).** The project
  Story list is ordered by creation date, newest first, so the legacy "first
  Story" is the most recently created Story. D1 is applied to
  question-driven requests only. Requests without a question (project
  analyses through `KnowledgeSelectionServiceImpl`) keep the legacy rule:
  changing them would change Insight and analysis generation, which this
  Story did not analyse. A separate Story can extend D1 there.
- **D2.** `admitWithinBudget` gives the main Story
  `min(maxPerDocument, remaining)` and every other document
  `min(maxPerDocument, remaining / documents left)`. The unused share of a
  short document goes only to the following ones, so a long document admitted
  before a short one can leave part of the total unused (documented in
  `chargesAggregateBudgetUsingActualRetainedContentLength`).
- **Updated tests (old allocation rule).**
  `deployedBudgetSharesTheTotalBetweenAdmittedAdrs` (was
  `deployedBudgetAdmitsOneLongAdrFullyAndTruncatesTheNextOne`),
  `enforcesTwelveThousandCharacterAggregateBudget`,
  `chargesAggregateBudgetUsingActualRetainedContentLength`,
  `boundsBodyMaterializationToFiveMetadataAdmittedDocuments` (read limits no
  longer fixed at 4,000).
- **New tests.** `questionWithoutStoryScopeAdmitsNoStoryEvenWhenTheProjectHasStories`,
  `storyScopedQuestionAdmitsItsStoryWholeFirst`,
  `fairShareAdmitsFiveLargeAdrsWithinTheTotal`,
  `shortAdrPassesItsUnusedShareToTheFollowingOnes`,
  `RepositoryContextAdapterTest.scopeNamesTheRequestedStoryOnlyWhenOneIsRequested`.

## Phase B run log (2026-12-02, agent-driven, owner-authorized)

- **Deployment.** GitHub Actions outage: Phase A not merged. Owner-authorized
  deviation: backend built from the branch commit `485c002f`
  (`devlog-ai-backend:story0274-485c002f`). Verified `pg_dump` (60/60 tables,
  0 errors). Environment diff limited to the image and capture on with a host
  bind mount (local overlay only). AI Engine, Postgres, frontend and Keycloak
  untouched.
- **Coverage.** Generation `5b2e96c6…` at `c51279f3`: `COMPLETE`, 85/85 ADRs,
  244 chunks, 0 provider calls. Questions pinned to `c51279f3` (ADR files
  identical on the branch).
- **Run (18:36–18:40Z).** 24 frozen and 8 held-out questions through
  `get_engineering_context(question, revision=c51279f3)`, sequentially:
  32 v2 captures, **32 query embeddings, all HTTP 200**, quota `AVAILABLE`
  before and after.
- **Clean-up.** Capture off, mount removed, backend redeployed without error
  (still the `485c002f` build until the merge).
- **Artifacts.** `ai-engine/evaluations/captures/story-0274-run1-frozen/` and
  `...-heldout/`, `ai-engine/evaluations/results/story-0274-adr-retrieval-run1-*.json`,
  report `docs/evaluation/story-0274-adr-document-budget-report.md`.

**Outcome. D4 met**: frozen paraphrase hybrid recall@5 0.65 → **0.861**,
keyword 1.0, held-out 0.75 → **0.9375**, no non-ADR document admitted for a
question-only request, 0 `BUDGET_EXHAUSTED`. Remaining: fused-order misses
(P02, P05, P07, H04), 78 % of admitted ADRs truncated, negative false
positives unchanged (lexical).

## Open questions for the owner

- **Q1** Should `application.properties` defaults be aligned with Compose
  (20,000 / 25,000) in this Story, or left for a separate configuration
  Story? Recommended: separate, to keep this diff focused.
- **Q2** Is the fair-share truncation (prefixes of ~3,000–5,000 characters)
  acceptable for story-scoped analyses, or should D2 apply to question-only
  requests only? Recommended: everywhere, measured by Phase B.
