# Story 0314 — Measurement Report (Phase B)

**Verdict: "do not activate" semantic Story search.** One threshold out of thirteen is missed: it
delivers a Story for every question that has no answer in the Stories. It also clearly finds more
Stories when the question uses other words.

One real run, on 2026-12-26 and 2026-12-27, at code `bf71ff0c` and corpus `a53625db`. Every row is in
[results.json](../../../ai-engine/evaluations/scenarios/story-0314-story-hybrid-v1/results.json).
Nothing was changed after the first real result.

## Thresholds

One Story per question. For the ADR row, the left column is the result without any Story search.

| Measure | Words only | Words and semantics | Required | Met |
|---|---|---|---|---|
| Close vocabulary, main and held-out (8) | 8 | 7 | At most one lost | Yes |
| Paraphrase, main (8) | 1 | 5 | At least 3 | Yes |
| Paraphrase, held-out (3) | 0 | 3 | At least 1 | Yes |
| Expected passage, where both deliver the Story (10) | 9 | 9 | Not lower | Yes |
| **Story without relevant evidence, main (3)** | **1** | **3** | **Not higher** | **No** |
| Story without relevant evidence, held-out (1) | 1 | 1 | Not higher | Yes |
| Expected ADR (73) | 70 | 69 | At most one lost | Yes |
| Limits and provenance (1,032 rows) | — | 100 % | 100 % | Yes |
| Semantic search available | — | Every question | Every question | Yes |
| Provider calls per question | — | 1 | At most 1 | Yes |
| Added latency, p95 | — | 143 ms | At most 150 ms | Yes |
| Provider calls, whole run | — | 1,066 | At most 1,100 | Yes |
| Words only against Story 0311 | 0 differences | — | Identical, two rows corrected | Yes |

- **Close vocabulary lost:** `V05`. Story 0100 (distance 0.223) passed before the expected 0233 (0.232).
- **ADR lost:** `0277 T01`. Words-only search loses the same one: the Story slot costs it, not semantics.
- **Latency** is close to its limit and excludes the question vector. One machine, one run.

## Why the threshold is missed

The nearest Story is accepted when its distance is at most 0.40. There is almost always one.

| Question without answer | Story delivered | Distance |
|---|---|---|
| `N01` | 0122 | 0.388 |
| `N02` | 0111 | 0.376 |
| `N03` | 0130 | 0.357 |
| `T08` (held-out) | 0304 | 0.390 |

**Lowering 0.40 is not a clear fix.** Some correct Stories are just as far: 0.358 (`X04`), 0.364
(`X09`) and 0.391 (`X03`). On the validated questions alone a lower limit would look perfect, because
their correct first results stop at 0.334. That limit would be chosen from the answers, so these
questions cannot prove it.

## For information, no threshold

Each cell is Stories found / expected passages delivered / questions.

| Category | Words, 1 Story | Semantics, 1 Story | Words, 2 Stories | Semantics, 2 Stories |
|---|---|---|---|---|
| Close vocabulary, main | 6/6/6 | 5/5/6 | 6/6/6 | 6/6/6 |
| Close vocabulary, held-out | 2/1/2 | 2/1/2 | 2/1/2 | 2/1/2 |
| Paraphrase, main | 1/1/8 | 5/4/8 | 1/1/8 | 5/4/8 |
| Paraphrase, held-out | 0/0/3 | 3/3/3 | 0/0/3 | 3/3/3 |
| Similar Stories, main | 1/1/3 | 3/2/3 | 2/2/3 | 3/2/3 |
| Similar Stories, held-out | 0/0/1 | 0/0/1 | 0/0/1 | 0/0/1 |
| Historical, main | 1/1/2 | 2/1/2 | 1/1/2 | 2/1/2 |
| Story and ADR, main | 0/0/2 | 1/1/2 | 2/1/2 | 2/1/2 |
| Story and ADR, held-out | 0/0/1 | 1/1/1 | 1/1/1 | 1/1/1 |
| Added paraphrases, main | 0/0/9 | 6/5/9 | 0/0/9 | 7/6/9 |
| Added paraphrases, held-out | 0/0/3 | 1/1/3 | 0/0/3 | 2/1/3 |

- The added held-out paraphrases gained less (1/3) than the validated ones (3/3).
- With two Stories, three ADR questions are lost instead of one, with or without semantics.
- Words-only search is not silent either: it delivers a Story for 75 of the 85 ADR questions, against
  79 with semantics. Whether those Stories help was not judged.

## Provider use

- 1,066 requests: 936 chunks, 129 questions and one refused for quota. 866,959 tokens.
- **Daily limit observed:** the provider refused the 999th request of 2026-12-26. The run resumed the
  next day without sending anything twice. This suggests about 1,000 requests per day.
- Both indexes were complete: 93 ADRs (277 chunks) and 290 Stories (659 chunks).

## Limits

- Few questions: one changes a rate by 12 to 100 points. Only four have no answer.
- The agent wrote the questions and the system; the owner validated the questions.
- The measurement covers the documents delivered, not the quality of an agent's answers.
- The held-out questions are now known. They cannot validate a correction.

## Clean-up

The local database, its volume, the vectors and the repository copy were deleted on 2026-12-27. The
installation was not touched. Logs and results stay outside the repository. No key-shaped text was
found in them; the agent never opened the key file, which the owner deleted the same day.
