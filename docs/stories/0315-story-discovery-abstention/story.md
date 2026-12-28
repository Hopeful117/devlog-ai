# Story 0315 — Answering "No Relevant Story"

## Status

**ACCEPTED — 2026-12-28 by the human project owner, with the verdict "do not activate".** Two thresholds are missed; see the
[measurement report](measurement-report.md). The rule and semantic Story search stay off: nothing is
activated. The gap with AC-5, described in the Phase B record, was reported before the acceptance.

**Design validated — 2026-12-27 by the human project owner**, including the acceptance criteria and
the five decisions listed at the end. **Phase A authorized the same day**, see its record below. The
[40 questions](question-set.md) were validated by the owner on 2026-12-27 and are frozen. The
[transmission record](transmission-decision-record.md), signed on 2026-12-27 and executed on 2026-12-28, is
now used up. Not registered in DevLog.

- **Epic:** [Hybrid RAG V2](../../epics/hybrid-rag-v2/epic.md), follow-up to Story S4.
- **Architecture:** [ADR-080](../../decisions/ADR-080.md) D15 to D20. No change is expected: D19 sets a
  maximum number of Stories, so delivering none is allowed.
- **Depends on:** Story [0313](../0313-story-hybrid-retrieval/story.md) (code) and Story
  [0314](../0314-story-retrieval-measurement-and-activation/story.md) (measurement), both accepted.
- **DevLog preflight:** `devlog_story_agent` was not called, because it uses an AI provider. Context
  comes from the repository.

## Objective

When no Story clearly answers a question, deliver none, and say so. Keep most of the gain that
semantic search brings on questions asked in other words.

## Problem

[Story 0314](../0314-story-retrieval-measurement-and-activation/measurement-report.md) ended with "do
not activate". Semantic search found the Story for 5 paraphrases out of 8 instead of 1, but it also
delivered a Story for all four questions that have no answer. The nearest Story is accepted up to a
distance of 0.40, and there is almost always one.

A Story that has nothing to do with the question uses space in the context and can mislead the agent.

## Main choice: compare the first two Stories

A question with a real answer usually has **one Story closer than the others**. A question without an
answer has several Stories at almost the same distance. The rule uses that gap.

> When semantic search has run completely, deliver a discovered Story only if the best one is at least
> **0.01** closer than the second. Otherwise deliver none, even if words matched.

- If only one Story is within 0.40, the second counts as being at 0.40.
- If none is within 0.40, no Story is delivered.
- If semantic search could not run (disabled, quota, index not ready), nothing changes: words only.
- A Story named by the request is not concerned, nor are ADRs.

### What the published 0314 results give

Computed from the published distances, without any call: 40 questions with an expected Story, 4
without an answer, 85 ADR questions.

| Rule | Expected Story found (40) | Wrong Story (40) | Story without an answer (4) | Expected ADR lost | ADR questions that get a Story (85) |
|---|---|---|---|---|---|
| Words only | 11 | 24 | 2 | 1 | 75 |
| Semantics as today | 29 | 11 | 4 | 1 | 79 |
| Gap under 0.01: fall back to words | 27 | 11 | 2 | 1 | 77 |
| **Gap under 0.01: deliver none (proposed)** | **26** | **5** | **0** | **0** | **33** |

- The rule loses `T05`, `X03` and `X06`, and removes six wrong Stories.
- Falling back to words does not solve the problem: words also deliver a Story for `N02` and `T08`.
- The value is not fragile: between 0.009 and 0.0135 the same 26 Stories are found.
- A lower distance limit is worse. At 0.355 it finds the same 26 Stories, but keeps ten wrong ones instead of
  five.

**This table proves nothing.** The rule was found by looking at these answers, and only four questions
have no answer, all far from the project's subject. That is why Phase B needs new questions.

## Scope

### Phase A — Rule and questions, without any provider call

1. Add the rule to `StoryLexicalDiscovery`, with a setting
   `devlog.retrieval.story-fusion.min-distance-gap`. **Default 0: rule off**, behaviour of Story 0313
   unchanged.
2. Tell the agent: a warning code `STORY_DISCOVERY_NO_CLEAR_MATCH`, so that "nothing relevant" is not
   confused with "search unavailable".
3. Trace the measured gap and the decision, without document text.
4. Replay the 129 published rows in a test and check the last line of the table above.
5. Write 40 new questions, freeze them, and have the owner validate them.
6. Adapt the Story 0314 tool to this measurement. Rehearse it with simulated vectors.

### Phase B — One local measurement, after a new signature

The Story 0314 authorization is used up, and its vectors were deleted as planned.

| Planned transmission | Calls |
|---|---|
| Stories at `a53625db`, same revision as Story 0314 | 659 |
| New questions | 40 |
| **Total** | **699**, ceiling 750 |

This should fit in one day: about 1,000 requests a day were accepted during Story 0314.

**ADRs are not sent again.** For each ADR question, the rule can only give a result already published:
the one with semantic search, or the one without any Story. Both are known.

Compare three conditions: words only, semantics as today, semantics with the rule. Publish the
verdict even if it is bad, then delete the database and the vectors.

Activation is **not** part of this Story. After a good verdict, the owner can ask for a separate Story
that takes over the Phase C steps of Story 0314.

## Phase A record

No provider was called and the installation was not touched.

- **Rule:** in `StoryLexicalDiscovery`, off by default. The trace gains `distanceGap` and `withheld`, absent
  while the rule is off.
- **Story already named by the request:** it is removed before the gap is measured, so it does not hide its
  neighbours.
- **Replay (AC-7):** `StoryDistanceGapReplayTest` applies the production rule to the published 0314
  distances and finds 26 found, 5 wrong, 0 without an answer, and 33 ADR questions with a Story.
- **Questions:** [40 questions](question-set.md), written after the rule and its value.
- **Known to the agent:** words-only search needs no provider, so the rehearsal already gives its real
  totals on these questions: a Story for 10 of the 20 without an answer, the expected Story for 8 of the 20
  others. No question was changed after that. Nothing is known about semantic results.
- **Rehearsal:** complete in under 4 minutes with a simulated provider: two killed processes, four quota refusals, index
  complete (290 Stories), 705 requests as expected, measurement with the engine stopped, database and
  vectors deleted. The Story 0314 rehearsal still passes, and words-only search still gives the Story 0311
  results.
- **Tool:** the Story 0314 tool now also drives this measurement. See the
  [procedure](measurement-procedure.md).
- **Two extra checks**, both must pass: semantic search available for every question, and the agent
  warned each time a Story is withheld.
- **Full suites, before the questions were validated:** backend `clean verify`, 2,668 tests, no failure,
  5 skipped, coverage check met; AI Engine suite passes. Only the status of the questions and
  documentation changed afterwards.

## Phase B record

The full result is in the [measurement report](measurement-report.md).

| Criterion | State after Phase B |
|---|---|
| AC-1 to AC-4, AC-6, AC-7 | Met by the tests of Phase A. In the real run, every withheld Story was announced. |
| AC-5 | **Not met to the letter.** The rule does not change the ADR candidates or lose any ADR. But when it removes a delivered Story, the free place goes to one more ADR: 14 questions of 40. |
| AC-8 | Met. The questions were validated before any real result. |
| AC-9 | Met. Signed record, 701 calls of 750. |
| AC-10 | Met. Verdict published as measured; database and vectors deleted. |
| AC-11 | Met. The installation was not touched. |

## New questions

All are held-out: the rule and its value are fixed before they are written.

| Group | Number | Purpose |
|---|---|---|
| No answer, close to the project's subject | 12 | The hard case: plausible questions about DevLog that no Story covers |
| No answer, other subject | 8 | Same kind as in Story 0314 |
| Paraphrase | 10 | Check that the gain remains |
| Close vocabulary | 5 | Check that nothing simple is lost |
| Several similar Stories | 5 | The main risk: two good Stories at the same distance |

- For each question without an answer, the agent records how it searched the Stories. The owner confirms.
- If two Stories answer a question, both are accepted as expected.
- About a third of the questions are in French.
- No question reuses the expected Story of an earlier set.

## Success thresholds

One Story per question. All must be met; one miss means "do not activate".

| Measure | Required |
|---|---|
| Story delivered without an answer (20) | At most 4, and not more than words only |
| Expected Story found (20) | At least 10, and at most 4 fewer than without the rule |
| Wrong Story, questions with an answer (20) | Not more than without the rule |
| Provider calls per question | At most 1 |
| Added latency, p95 | At most 150 ms, without the question vector |
| Limits and provenance | 100 % |

**These counts stay small.** With 4 out of 20, the real rate could be anywhere between about 8 % and
42 %. A pass shows that the rule works on new questions, not that errors are rare.

## Rules for an honest measurement

- The value 0.01, the questions and the code are frozen before the first real call.
- One run counts. It is repeated only after a technical failure, before the results are read.
- After the first real result, any change needs a new Story and new questions.
- Published files contain identifiers, ranks, distances and counts. No document text and no vector.

## Acceptance criteria

| ID | Criterion |
|---|---|
| AC-1 | With the setting at 0, results are identical to Story 0313. |
| AC-2 | With the rule on, a gap below the value delivers no discovered Story, even when words match. A gap equal to it delivers. |
| AC-3 | Zero or one Story within 0.40 follows the rules above. |
| AC-4 | When semantic search did not run completely, the result is that of words only, with the existing warning. |
| AC-5 | A Story named by the request and the ADRs are unaffected by the rule. |
| AC-6 | The agent receives `STORY_DISCOVERY_NO_CLEAR_MATCH` when the rule withholds a Story. |
| AC-7 | The replay of the published 0314 rows gives 26 found, 5 wrong, 0 without an answer. |
| AC-8 | Phase A makes no provider call. The owner validates the 40 questions before any real result. |
| AC-9 | Nothing is sent before a new signed record. Actual calls stay within its ceiling. |
| AC-10 | The verdict is published as measured, and the database and vectors are deleted. |
| AC-11 | The installation is unchanged. |

## Tests

- **Unit:** gap below, equal and above the value; zero, one and several candidates; words matching
  while semantics hesitates; semantic search omitted; excluded and main Stories; invalid setting.
- **Integration (PostgreSQL, simulated vectors):** warning and trace up to the context, setting at 0.
- **Regression:** existing Story and ADR suites, and the replay of AC-7.

## Out of scope

- Changing the model, the provider, weights, the 0.40 limit or the number of Stories.
- Applying the rule to ADRs. They have several slots and their own settings.
- Judging relevance with an AI model.
- Indexing, updating or activating anything on the installation.
- Product Value Validation and the ADR-083 / Story 0236 divergence, which stay deferred.

## Risks

- **Two good Stories at the same distance.** The rule then delivers none. `T05` and `X06` are lost this
  way. The group "several similar Stories" measures it.
- **Index growth.** More Stories means closer neighbours, so the gap may shrink with time. The trace
  makes it visible.
- **Rule fitted to the past.** Phase B may fail. Semantic search then stays off.
- **Questions written by the agent.** The owner's validation is the only independent view.

**Effort:** A is S to M, B is S.

## Validated decisions

Validated by the human project owner on 2026-12-27:

1. **Deliver nothing when the gap is too small**, rather than fall back to words. Recommended: only
   this one removes all four false Stories of the published results. It would also hide a Story that words
   alone found; that happens once (`V05`), and semantics as today already misses it.
2. **Value 0.01**, chosen from the 0314 results and frozen now.
3. **40 new questions**, including 20 without an answer.
4. **Thresholds above**, notably at most 4 false Stories out of 20.
5. **Do not send the ADRs again**, for the reason given in Phase B.

This validation does not authorize the implementation or any transmission.
