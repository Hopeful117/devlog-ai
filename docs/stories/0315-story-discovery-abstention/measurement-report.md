# Story 0315 — Measurement Report (Phase B)

**Verdict: "do not activate".** Two thresholds out of nine are missed. The rule removes most of the
irrelevant Stories, but one too many remains, and the search is slightly too slow.

One real run, on 2026-12-28, at code `25e8f02d` and corpus `a53625db`. Every row is in
[results.json](../../../ai-engine/evaluations/scenarios/story-0315-story-abstention-v1/results.json).
Nothing was changed or measured again after the first real result.

## Thresholds

One Story per question. The rule is the minimum gap of 0.01.

| Measure | Words only | Semantics, no rule | Semantics with the rule | Required | Met |
|---|---|---|---|---|---|
| **Story delivered without an answer (20)** | 10 | 12 | **5** | **At most 4, and not more than words only** | **No** |
| Expected Story found (20) | 8 | 16 | 12 | At least 10, and at most 4 fewer than without the rule | Yes |
| Wrong Story, questions with an answer (20) | 9 | 4 | 1 | Not more than without the rule | Yes |
| Provider calls per question | — | — | 1 | At most 1 | Yes |
| **Added latency, p95** | — | — | **163 ms** | **At most 150 ms** | **No** |
| Limits and provenance (160 rows) | — | — | 100 % | 100 % | Yes |
| Semantic search available | — | — | Every question | Every question | Yes |
| Agent told when a Story is withheld | — | — | Every time | Every time | Yes |
| Provider calls, whole run | — | — | 701 | At most 750 | Yes |

## What the rule does

Each cell is Stories found / wrong Stories / Stories delivered without an answer / questions.

| Group | Words only | Semantics, no rule | Semantics with the rule |
|---|---|---|---|
| No answer, close to the project | 0/0/9/12 | 0/0/10/12 | 0/0/5/12 |
| No answer, other subject | 0/0/1/8 | 0/0/2/8 | 0/0/0/8 |
| Paraphrase | 1/6/0/10 | 7/3/0/10 | 5/1/0/10 |
| Close vocabulary | 4/1/0/5 | 5/0/0/5 | 5/0/0/5 |
| Similar Stories | 3/2/0/5 | 4/1/0/5 | 2/0/0/5 |

Of the Stories delivered over the 40 questions, 8 of 27 are expected with words only, 16 of 32 with
semantics alone, and 12 of 18 with the rule.

- **Four correct Stories are withheld:** `C01`, `C08`, `E01`, `E02`. In `E01` and `E02` the two nearest
  Stories were both correct: the risk named in the Story.
- **Three wrong Stories are withheld:** `C02`, `C09`, `E04`.

- **One more ADR in 14 questions.** When the rule removes a Story, its place goes to the next ADR. The
  ADRs are then the same as without any Story search, and none is lost. AC-5 said that the ADRs are
  unaffected, so it is not met to the letter. Whether the added ADR helps was not judged.

## Why the first threshold is missed

All five remaining questions are close to the project's subject. One Story stands out from the others
without answering the question:

| Question | Story delivered | Distance | Gap |
|---|---|---|---|
| `A03` | 0304 | 0.322 | 0.033 |
| `A05` | 0029 | 0.305 | 0.014 |
| `A07` | 0130 | 0.319 | 0.034 |
| `A08` | 0122 | 0.325 | 0.021 |
| `A11` | 0050 | 0.341 | 0.038 |

**A larger gap or a lower distance limit is not a clear fix.** The correct first results of the
paraphrases have distances from 0.297 to 0.385 and, when delivered, gaps from 0.019 to 0.058. Both
ranges overlap those of the table. A gap says that one Story is nearer than the others, not that it
answers the question.

On the Story 0314 results the same rule left no Story without an answer. That set had only four such
questions; these twenty give a more reliable, and worse, figure.

## Latency

The p95 was 143 ms in Story 0314 and is 163 ms here; the median is 145 ms. The rule only compares two
distances already computed. The machine was short of memory during this run, which may explain the
difference, but this was not checked. The threshold is missed either way.

## Provider use

- 701 requests: 659 chunks, 40 questions and two refused with a temporary error (503), sent again
  automatically. 624,662 tokens. The daily limit was not reached.
- The index was complete: 290 Stories, 659 chunks.

## Limits

- Few questions. With 5 out of 20, the real rate could be anywhere between about 11 % and 47 %.
- The agent wrote the questions and the system; the owner validated the questions.
- The measurement covers the documents delivered, not the quality of an agent's answers.
- These questions are now known. They cannot validate a correction.

## Clean-up

The local database, its volume, the vectors and the repository copy were deleted on 2026-12-28. The
installation was not touched. Logs and results stay outside the repository. No key-shaped text was
found in them; the agent never opened the key file, which the owner deleted the same day.
