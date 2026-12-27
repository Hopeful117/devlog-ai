# Story 0314 — Measurement and Controlled Activation of Story Retrieval

## Status

**ACCEPTED by the human project owner on 2026-12-27, with the decision "nothing is activated".** The
measurement missed one threshold, so its verdict is "do not activate"; see the
[measurement report](measurement-report.md). Story search, by words or semantic, stays off. Phase C
will not run under this Story: no indexing on the installation, deployment or activation is allowed.

The human project owner validated the [12 questions and 40 passages](question-set.md) on 2026-12-26,
with the correction of two Story 0311 rows described in the Phase A record. The
[transmission record](transmission-decision-record.md), signed the same day for one local
measurement, is now used up.

Design, acceptance criteria and the five decisions listed at the end validated by the human project
owner on 2026-12-26; Phase A and local commits authorized the same day. Not registered in DevLog.

- **Epic:** [Hybrid RAG V2](../../epics/hybrid-rag-v2/epic.md), Story S4.
- **Architecture:** [ADR-080](../../decisions/ADR-080.md) D15 to D20.
- **Depends on:** Stories [0311](../0311-question-driven-story-lexical-discovery/story.md),
  [0312](../0312-corpus-scoped-document-index/story.md) and
  [0313](../0313-story-hybrid-retrieval/story.md), all accepted.
- **Base revision:** `bb215626` (`origin/main`).
- **Authorization, signed and used:** [transmission decision record](transmission-decision-record.md).
- **DevLog preflight:** `devlog_story_agent` was not called, because it uses an AI provider. Two
  read-only tools gave the state of the installation.

## Objective

Find out, with the real provider, whether semantic search finds the right Stories. Then let the
owner decide whether to activate it.

## Main choice: measure before touching the installation

The measurement runs in a **separate local environment**. The installation is updated only if the
result is good and the owner agrees.

| | Measure locally first (proposed) | Index the installation, then measure |
|---|---|---|
| Installation if the result is bad | Unchanged | Already migrated. Going back means restoring a backup |
| Release work before knowing the result | None | Settings, candidate, operations release, update |
| Provider calls if the result is good | About 1,065, then about 700 on the installation | About 830 |
| Comparison with Story 0311 | Same documents, same questions | Different revision |

The cost of this choice is one more Story indexing, about 670 calls, only when the result is good.

## Current state

Read on 2026-12-26.

| Fact | Consequence |
|---|---|
| The installation runs `44e75c3d`, before Stories 0311 to 0313 | No Story search exists there yet, not even by words |
| Its ADR index is `INCOMPLETE` since 2026-12-11 | ADR questions there use word search only. The cause is not known |
| Its imported revision is still `e51a90cb` | A new import is needed before any indexing |
| ADR indexing is **enabled** there | **The next import sends new ADR chunks by itself**: 29 of 278 are new since `e51a90cb` |
| Its compose file passes no Story setting | Stories cannot be enabled there without a new operations release |
| Provider quota is `AVAILABLE`, free tier | Earlier limit observed: 30,000 tokens per minute. Daily limit unknown |

## Phases

Each phase needs its own explicit go. No phase starts the next one.

### Phase A — Prepare, without any provider call

1. Extend the Story 0311 measurement so that it uses a real index, the production search and the
   production embedding client. Reuse `StoryDiscoveryPipeline`, which already accepts them.
2. Before any result, write the **expected passage** of each question: the section that answers it.
   Story 0311 did not record it, and one threshold needs it.
3. Write 12 more paraphrase questions (decision 3).
4. Freeze questions, passages, settings and code revision. **The owner validates them.**
5. Rehearse the whole run with simulated vectors, including a quota suspension and a restart.

### Phase B — Measure, after the transmission record is signed

1. Start a throwaway local database and AI Engine. The owner puts the API key in a local file; the
   agent passes the file path and never reads the key.
2. Check readiness and the plan. Stop if they differ from the numbers below.
3. Index ADRs and Stories of `a53625db`, the revision used by Story 0311.
4. Ask each question once and keep its vector for every condition.
5. Compare three conditions: no Story search, words only, words and semantics.
6. Publish the verdict, **even if it is bad**. Delete the database and the vectors.

| Planned transmission, Phase B | Calls | Content |
|---|---|---|
| Stories | 659 | 290 documents, 2.66 million characters |
| ADRs | 277 | 93 documents, 1.15 million characters |
| Existing questions | 117 | 32 Story questions, 85 ADR questions |
| New questions, for information | 12 | To be written and validated in Phase A |
| **Total** | **1,065** | About 950,000 tokens, estimated at 4 characters per token |

At 30,000 tokens per minute this takes at least 32 minutes. An unknown daily limit can spread it over
several days. The content guard finds nothing in these chunks. This is not a guarantee.

The epic planned about 100 question vectors. The 85 ADR questions are needed to check, with real
vectors, that Stories do not push out expected ADRs.

### Phase C — Update and activate the installation

Only after a good verdict **and** a new explicit decision. Its detailed plan is written then, with
the exact versions. Known steps:

1. Pass the Story settings through the standalone compose file and the migration tools. All stay off
   by default.
2. Publish an application candidate and an operations release. Rehearse them with
   `succession_check.py` and `continuity_check.py`.
3. Back up, then update. **Migration `V114` cannot be undone in place**: going back means restoring
   that backup and losing what was recorded since.
4. Import the current revision. Check why the ADR index failed, then that it completes.
5. Check `get_story_indexing_readiness`, then the owner approves `start_story_indexing`: about 670
   calls.
6. Turn on Story search, first by words, then semantic. Check one real question.
7. Turn semantic search off, check that the result returns to words only, then turn it on again.

If the verdict is bad, semantic search stays off. The owner can still decide to use word search
alone, which needs no provider.

## Phase A record

No provider was called and the installation was not touched.

- **Tool:** `ai-engine/evaluations/story_retrieval_run_live.py` drives everything, as described in the
  [procedure](measurement-procedure.md). It uses the production embedding client, index and search, a
  throwaway PostgreSQL and the real AI Engine. The engine counts every request before it leaves and
  refuses the 1,101st. A real run is refused until questions, record and repository are ready.
- **Rehearsal:** complete in 6 minutes with a simulated provider and no network: two killed processes,
  four quota refusals including one that needs a manual resume, both indexes complete (93 and 290
  documents), 1,071 requests as expected, measurement with the engine stopped, database and vectors
  deleted. Simulated search results mean nothing and are not published.
- **Questions and passages:** 12 questions and 40 expected passages written before any real semantic
  result. Every passage was checked word for word against its section.
- **AC-5, words only against Story 0311:** 349 of 351 published rows are identical. The other two
  (`0275 V05` and `0277 T06`, without Story search) differ only in the size of the context, not in the
  delivered documents. Production stops parsing a Java file after 500 ms, and that limit was hit
  during the Story 0311 measurement: slowing down one file reproduces the published numbers exactly.
  The comparison uses the corrected values for these two rows and stays strict for everything else.
  The published file is unchanged. The new tool asks again when the limit is hit.
- **Known to the agent:** words-only search needs no provider, so the rehearsal already computes its
  results on the new questions and passages. No question or passage was changed after that.

**Remaining risk:** the plan is 1,065 calls for a ceiling of 1,100. Calls refused for quota count too,
so at most 35 can be lost. The tool spaces its calls to avoid them.

## Phase B record

The full result is in the [measurement report](measurement-report.md).

| Criterion | State after Phase B |
|---|---|
| AC-1 to AC-3 | Met. Questions, settings and code were frozen, and the record signed, before the first real call. |
| AC-4 | Met. 290 Stories and 93 ADRs indexed; 1,066 calls of 1,100. |
| AC-5 | Met, with the two corrected rows. |
| AC-6 | Met. All rows published, thresholds applied as written. |
| AC-7 | Met as far as the agent can check: it never read the key, and no key-shaped text was found. |
| AC-8 | Met. Database and vectors deleted, installation not touched. |
| AC-9 | Not applicable: the owner stopped after Phase B. |
| AC-10 | Met. Final state: nothing changed, decided by the owner on 2026-12-27. |

## Success thresholds

Validated with the epic on 2026-12-26, **unchanged here**. The table only turns them into counts, with
the default of one Story per question.

| Measure | Words only (Story 0311) | Required with semantics |
|---|---|---|
| Expected Story, close vocabulary | 6/6 main, 2/2 held-out | At most one question lost in total |
| Expected Story, paraphrase, main | 1/8 | **At least 3/8** (+0.20) |
| Expected Story, paraphrase, held-out | 0/3 | **At least 1/3** (+0.20) |
| Expected passage in the excerpt | Measured in Phase B | Not lower, on questions where both deliver the Story |
| Story delivered without relevant evidence | 1/3 main, 1/1 held-out | Not higher |
| Expected ADR delivered, 73 questions | Measured in Phase B, Story search off | At most one question lost |
| Limits, provenance, isolation | 100 % | 100 % |
| Provider calls per question | 0 | 1 at most |
| Added latency, p95 | 7 ms | At most 150 ms, without the question vector |

All thresholds must be met. **One miss means "do not activate"**, unless the owner decides otherwise
in writing. The categories without a threshold are published too, as is the result with two Stories.

**These thresholds are easy to pass on paraphrases.** With 8 and 3 questions, one question changes the
result by 12 or 33 points, and 3/8 still means that five Stories are missed. A pass shows a gain, not
good search. The owner should look at the counts, not only at the verdict.

## Rules for an honest measurement

- No setting, question or passage changes after the first real result. A fix means a new Story and
  new held-out questions.
- One run counts. It is repeated only after a technical failure, before the results are read.
- The held-out questions were already run once in Story 0311. They were not used for tuning.
- The agent wrote the questions and the system. The owner's validation is the only independent view.
- Published files contain identifiers, ranks, distances and counts. No document text and no vector.

## Acceptance criteria

| ID | Criterion |
|---|---|
| AC-1 | Questions, passages, settings and code revision are frozen and validated before the first real call. |
| AC-2 | Phase A makes no provider call. The full rehearsal passes with simulated vectors, with a quota suspension and a restart. |
| AC-3 | No Story leaves the machine before the transmission record is signed. |
| AC-4 | Phase B indexes 290 Stories and 93 ADRs completely. Actual calls are published and stay within the signed ceiling. |
| AC-5 | The words-only condition gives the same results as Story 0311. Otherwise the run stops. |
| AC-6 | The three conditions are published for every question, with the thresholds applied as written. |
| AC-7 | The key never appears in chat, logs, files or commits. |
| AC-8 | The local database and vectors are deleted after the verdict. The installation is unchanged by Phases A and B. |
| AC-9 | Phase C: backup verified, ADR and Story indexes complete, one real question checked, return to words only checked. |
| AC-10 | The final state is recorded: activated, words only, or nothing changed. |

If the owner stops after Phase B, AC-9 is recorded as not applicable and the Story can be accepted.

## Stop conditions

- A billing account is linked to the provider project.
- The content guard finds something, or the plan exceeds 1,100 calls.
- Quota is still suspended three days after the first call.
- The words-only results differ from Story 0311.

Stopping turns nothing on and leaves the installation as it was.

## Out of scope

- Changing weights, distances, slots, thresholds, model or provider.
- The project-wide channel, provider batching, and model answers.
- Product Value Validation and the ADR-083 / Story 0236 divergence, which stay deferred.
- Any other repository or project.

## Risks

- **Not enough gain.** Settings come from ADRs and were never tuned for Stories.
- **Noise.** Semantic search may deliver a Story for a question without an answer. One more such
  question fails the threshold.
- **Data use on the free tier.** Google may use submitted content, and people may read it. The
  repository is public, so these documents are already published. See the record.
- **Shared quota.** The local run has its own quota state but uses the same provider project. The
  installation sends nothing today, because its ADR index is not usable. An import there during
  Phase B would compete.
- **Index age.** An import during the first Story indexing leaves the index unusable until the next
  import (Story 0313). Phase C must avoid importing at that time.

**Effort:** A is S to M, B is S plus waiting, C is M because of the release steps.

## Validated decisions

Validated by the human project owner on 2026-12-26:

1. **This design and its acceptance criteria**, including the new Story number 0314.
2. **Measure locally before touching the installation.**
3. **Add 12 paraphrase questions** (9 main, 3 held-out), for information only. The thresholds keep
   applying to the validated set. Eleven questions are few.
4. **Re-index the ADRs locally** (277 calls) to measure with real competition. The alternative is to
   replay the published ADR order: fewer calls, weaker evidence.
5. **Write the detailed plan of Phase C only after the verdict.**

This validation does not sign the transmission record and authorizes no call.
