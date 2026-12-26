# Implementation Report — Story 0311

**Date:** 2026-12-26. **Accepted by the human project owner** the same day, after the merge of
[PR 490](https://github.com/Hopeful117/devlog-ai/pull/490). The channel is implemented and
**disabled by default**; nothing was deployed or activated, and no provider was called.

## Conclusion

- Lexical discovery finds an old Story when the question uses its words: 6 of 6 main questions
  and 2 of 2 held-out questions.
- It does not solve paraphrases or most French questions: 1 of 8 main, 0 of 3 held-out.
- With two Stories, three ADR questions lose their expected document over the five ADR sets.
  Under the rule validated before the run, **the default maximum is therefore one Story**.
- One Story also has a cost: it misses S03, C01, C02 and T07, where the expected Story was second.

## Repository state

- Branch `feat/0311-story-lexical-discovery`, from `a53625db`. Merged into `main` as `217b8ad7`.
- Measured code: `c9708dc7`. The only later code change is the default maximum, from 2 to 1.
- Governing decision: ADR-080 D15, D16, D19.

## Acceptance criteria

| ID | Result | Evidence |
|---|---|---|
| AC-1 | Met | Integration test with 31 Stories; the oldest reaches the final context |
| AC-2 | Met | Integration tests with and without a main Story |
| AC-3 | Met | Tests for the five registry situations; markers present on all delivered Stories of the run |
| AC-4 | Met | Tests: paths, unnumbered Story, other files, symbolic link, revision and source mismatch |
| AC-5 | Met | Slot tests; explicit files keep their text; 12,000 characters and 6,000 tokens hold |
| AC-6 | Met, one reserve | Ranges rebuild the delivered text exactly, also after a budget cut. See the marker limit below |
| AC-7 | Met | Typed omission; ADR results kept |
| AC-8 | Met on content | See below |
| AC-9 | Met | Strict lookup delivers a Story; the semantic collector is never called for Stories |
| AC-10 | Met: 6/6 | Threshold was 5/6 |
| AC-11 | Met: 0 lost with one Story, 1 with two | Story 0272 set, semantic search off |
| AC-12 | Met | Never more than two. N02 and T08 still receive an unrelated Story: 1 of 3 main, 1 of 1 held-out |
| AC-13 | Met: 7.1 ms p95 | Limit was 150 ms. First request: 280 ms with the channel, 70 ms without |
| AC-14 | Published | Tables below and `results.json` |

**AC-8 detail.** The old and new code were run on the 117 questions of the six sets with the flag
off. Contexts are identical, except `occurredAt` values taken from the clock. These also change
between two runs of the old code. The context digest cannot be compared across processes: with
the old code alone, 0 of 117 digests are stable between two runs. The 277 ADR
chunks of the corpus, text and hashes included, are byte-identical.

## Story questions

Expected Story delivered in the final context with readable text.

| Category | Main, max 1 | Main, max 2 | Held-out, max 1 | Held-out, max 2 |
|---|---|---|---|---|
| Close vocabulary | 6/6 | 6/6 | 2/2 | 2/2 |
| Paraphrase | 1/8 | 1/8 | 0/3 | 0/3 |
| Similar Stories | 1/3 | 2/3 | 0/1 | 0/1 |
| Historical | 1/2 | 1/2 | — | — |
| Story and ADR (Story) | 0/2 | 2/2 | 0/1 | 1/1 |
| **Total with an expected Story** | **9/21** | **12/21** | **2/7** | **3/7** |
| No evidence, Story delivered (noise) | 1/3 | 1/3 | 1/1 | 1/1 |

The expected ADR is delivered for the three Story-and-ADR questions in every configuration.

Failure causes:

- **Not found:** P02, P05, P06, P07 and T04 do not reach the lexical list at all (different words
  or different language).
- **Term threshold:** S02 (lexical rank 1), P01 (5), T06 (5), P08 (21), T05 (22), P03 (50) and
  T03 (76) contain less than half of the question terms.
- **Rank:** H02 is sixth among eligible Stories.
- **Slot:** S03, C01, C02 and T07 are second, so they need a maximum of two.

A failed question often receives another Story instead of nothing. This is noise.
The threshold was not changed after these results.

## Effect on ADRs

Questions with at least one expected ADR delivered.

| Set | Questions | Off | Max 1 | Max 2 |
|---|---|---|---|---|
| Story 0272 | 20 | 13 | 13 | 12 |
| Story 0275 held-out | 8 | 7 | 7 | 5 |
| Story 0277 held-out | 13 | 5 | 5 | 5 |
| Story 0278 held-out | 16 | 12 | 12 | 12 |
| Story 0279 held-out | 16 | 15 | 15 | 15 |
| **Total, semantic off** | **73** | **52** | **52** | **49** |
| **Published hybrid order, replayed** | **73** | **71** | **70** | **66** |

The hybrid row combines the published ADR order with the number of Stories actually admitted.
Both views lead to the same default. With one Story, one question (T02 of the 0277 set) loses its
ADR in the hybrid replay. A live hybrid check stays in S4.

## Implementation decisions

- **Content enricher, not listed in the design.** `SelectedFileContentEnricher` replaces document
  text by its own passages on every question. This removed the stated status of a Story and made
  its ranges false. Discovered Stories now keep their passages; budget cuts still apply and the
  ranges are adjusted. ADR behaviour is unchanged.
- **Common core.** The ADR index and chunker now share their code with Stories. Public ADR types
  and output are unchanged.
- **Registry.** One query per request. An unreadable registry gives `UNAVAILABLE`, never a guess.

## Known limitations

- A single blank line between two delivered parts is shown as "lines omitted", although nothing
  useful is missing. Found after the freeze, so left unchanged.
- The enricher also replaces the ADR excerpts of Story 0276 on question-driven requests. This
  behaviour existed before and is outside this Story.
- The measurement uses real limits, ranking, 20 recent Stories and 20 commits, but no Insights,
  Facts or commit differences from the database. Real competition can be stronger.
- The agent wrote both the questions and the system; the owner validated the questions.
- No model answer was evaluated.

## Verification

```
./backend/mvnw -pl backend -am clean verify -B     BUILD SUCCESS
backend: Tests run: 2575, Failures: 0, Errors: 0, Skipped: 5
ai-engine evaluation tests (pytest, existing suites)   passed
```

The full backend suite ran after the default was set to one Story. Not run: frontend tests, the
other Python tests (no Python change) and any test against the installation.

Replay: `StoryDiscoveryMeasurement` in the backend tests describes its environment variables.
Data: `ai-engine/evaluations/scenarios/story-0311-story-lexical-v1/`.

## Commit and push

Merged through [PR 490](https://github.com/Hopeful117/devlog-ai/pull/490) with the owner's authorization.
Registry change, deployment, activation: no.
