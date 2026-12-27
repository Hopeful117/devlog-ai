# Story 0313 — Hybrid Retrieval of Engineering Stories

## Status

**DESIGN VALIDATED — 2026-12-26 by the human project owner**, including the acceptance criteria and
the five decisions listed at the end. **Implemented, merged and accepted by the
owner the same day** ([PR 492](https://github.com/Hopeful117/devlog-ai/pull/492)). Not deployed. No Story was
indexed or sent to a provider. See the [implementation report](implementation-report.md). Not registered
in DevLog.

- **Epic:** [Hybrid RAG V2](../../epics/hybrid-rag-v2/epic.md), Story S3 (increment B, code only).
- **Architecture:** [ADR-080](../../decisions/ADR-080.md) D15 to D20, accepted on 2026-12-26.
- **Depends on:** Stories [0311](../0311-question-driven-story-lexical-discovery/story.md) and
  [0312](../0312-corpus-scoped-document-index/story.md), both accepted.
- **Base revision:** `de22aad2` (`origin/main`).
- **DevLog preflight:** `devlog_story_agent` was not called, because it uses an AI provider.
  Context comes from the repository.

## Objective

Let a question find a relevant Engineering Story even when it uses other words than the Story.
Everything is built and tested with a simulated provider, and stays disabled by default.

**This Story sends nothing to a provider.** Real indexing and quality measurement belong to S4.

## Problem

Story 0311 finds Stories by their words. It works when the question uses the Story's vocabulary (6
of 6) and fails on paraphrases and most French questions (1 of 8). This is below the 0.80 threshold
set in the epic for starting increment B.

Story 0312 made the index safe for a second corpus, but nothing connects Stories to it:

| Missing part | Where |
|---|---|
| Semantic search is written for ADRs only | `SemanticRetrievalContextCollector` |
| Each channel would pay for its own question vector | Same class |
| No code combines word matches and semantic matches for Stories | `StoryLexicalDiscovery` |
| The Story excerpt is chosen by question words only, so a paraphrase gets the start of the file | `StoryExcerptBuilder` |
| No Story can be indexed, by design | `CorpusIndexingPolicy` |
| An agent cannot check, start or follow a Story index | REST and MCP |

### Measurements

Read-only, without any provider call.

**Corpus at the base revision:** 292 Stories, 666 chunks, 13 at most in one Story. This fits the
800 / 800 ceilings. The content guard finds nothing in these chunks.

**Which document comes first?** By default a question gets **one** Story slot, so only the first
place counts. I compared orderings on the published ADR results of Story 0279: 73
questions with an expected ADR, 12 without.

| Order | Expected ADR first | In the first two |
|---|---|---|
| Lexical only | 32 / 73 | 43 / 73 |
| Current ADR fusion | 43 / 73 | 56 / 73 |
| Current fusion, best semantic match first when its distance is ≤ 0.30 | 51 / 73 | 60 / 73 |
| **Best semantic match always first, then fusion** | **57 / 73** | **62 / 73** |

- Against the current fusion, the last rule gains 18 questions and loses 4.
- On the 12 keyword questions, it is right 12 times, like the fusion.
- For 10 of the 12 questions without an answer, semantic search returns nothing at all.

The reason is arithmetic. With the ADR settings, a document among the first three lexical results
that is also tenth in the semantic results beats a best semantic match absent from those three
(0.037 against 0.025). ADRs have several slots to absorb this. Stories have one.

**Limits of this evidence.** These are ADRs, not Stories. Some of these questions were already used
to tune ADR settings. It guides the design; it does not predict Story results. S4 measures them.

## Scope

1. **Semantic search per corpus.** Apply the existing ADR search and its omission reasons to Stories.
2. **One question vector** shared by both corpora.
3. **Fusion and first-place rule** for Stories.
4. **Excerpt** guided by the matched chunks.
5. **Indexing switch and trigger rules** for Stories, disabled by default.
6. **Readiness, start and status** for Stories, through REST and MCP.
7. **Text-free diagnostics and trace.**

## Out of scope

- Any real indexing, provider call, activation or deployment (S4).
- ADR ranking. The table above suggests a possible gain for ADRs too, but that is another decision.
- Slots, context budgets, distances and the default maximum of one Story.
- The project-wide channel, provider batching, and database entities such as Insights.
- **The standalone installation.** Its compose file passes no Story setting to the backend, not
  even the Story 0311 flag. Stories cannot be enabled there until it does. This is a prerequisite
  of S4 and needs its own authorization.

## Design

### Flags

| Property | Default | Effect |
|---|---|---|
| `devlog.retrieval.story-lexical.enabled` | `false` | Exists. Master switch of Story discovery |
| `devlog.retrieval.story-semantic.enabled` | `false` | New. Adds semantic search. No effect without the first one |
| `devlog.retrieval.story-indexing.enabled` | `false` | New. Allows Stories to be scheduled and sent |
| `devlog.retrieval.story-fusion.semantic-first-distance` | `0.40` | New. First-place rule; `0` turns it off |

- Turning `story-semantic` off returns exactly to increment A.
- Turning `story-indexing` off stops sending before the next document. The active index stays usable.
- Flags are a technical barrier, not the authorization. D20 also requires a recorded human decision,
  written and signed in S4 as it was for ADRs in Story 0270.

### One question vector

Today the ADR search checks the index, calls the provider and searches, in one method. These steps
are separated:

1. For each enabled corpus, check that its active index is usable.
2. If at least one is usable, check the question with the content guard and request **one** vector.
3. Search each usable corpus with that vector.

The result is kept for the request, **including a failure**: a refused or failed call is not tried
again for the second corpus. If no index is usable, nothing is sent. Strict documentary lookup
never uses this path.

### Fusion

1. Lexical candidates keep the Story 0311 rule: at least half of the question's terms.
2. Semantic candidates are checked: eligible path, expected identifier, not the main Story, not
   already present through a relation.
3. Both lists are fused by RRF with the validated ADR settings: first three lexical results,
   weights 1.0 and 1.5, `k` = 60.
4. **First-place rule.** If the best semantic Story is within `semantic-first-distance`, it goes
   first. The others keep the fused order.
5. Story 0311 slots apply unchanged. Stories and ADRs are never compared by score.

At 0.40, the rule applies to every semantic result, because search already stops at that distance.
This is the ADR rule of Story 0273 with a wider threshold. It stays within D19: RRF inside
the corpus, slots between corpora.

If one channel is omitted, the other works alone. **Without semantic results, the output is
identical to increment A.**

### Excerpt

- The title and stated status stay first, as today.
- Then up to two matched chunks, best first, then lexical passages if space remains.
- A chunk is used only if its position and hash match the file read again at the analyzed revision.
  Indexed text is never delivered.
- A chunk larger than the space left gives its best window by question words, or its beginning when
  no word matches. The median Story chunk has 4,600 characters and a document often gets about
  2,400, so this case is common.

A Story found by words only keeps its current excerpt. Registry status and markers are unchanged.

### When a Story index is built

ADR indexing starts at any import once its flag is on. For Stories that would send 666 chunks with
no visible decision, so the rule is stricter:

| Situation | Result |
|---|---|
| First index | Explicit start only |
| New import, active index with the same model, space and chunker | Automatic update. Unchanged chunks reuse their vectors |
| New import, no active index, or the configuration changed | Nothing. Status shows that an explicit start is needed |
| Previous update failed | Retried at the next import, as for ADRs |

In the last 59 merges, updates would have cost 73 chunks in total.

### Readiness, start and status

Three new MCP tools and their REST endpoints, on the services that Story 0312 made corpus-aware:

| Tool | Effect |
|---|---|
| `get_story_indexing_readiness` | Read-only checks and plan: documents, chunks, provider calls. Works while indexing is disabled |
| `start_story_indexing` | Starts an index. Refused while `story-indexing.enabled` is off |
| `get_story_indexing_status` | Active index, candidate, queue and quota |

**Separate tools are a safety choice.** With a `corpus` option on the ADR tools, someone who had
allowed `start_adr_indexing` permanently would also have allowed sending Stories, and the approval
request would say "ADR". For the same reason, delegated readers need a new `STORY_INDEXING_READ`
scope. Owner and configured agent rules are those of ADRs. ADR tools do not change.

### Diagnostics

- `STORY_SEMANTIC_DISCOVERY_OMITTED:<reason>`, with the existing ADR reasons and revisions. A
  disabled channel gives no warning.
- The Story trace adds semantic paths, distances, chunk positions, and whether the first-place rule
  changed the order. It contains no text.
- `discoveryChannels` lists the real channels of each delivered Story.

## Acceptance criteria

| ID | Criterion |
|---|---|
| AC-1 | With a simulated provider, a Story that shares no word with the question goes from indexing to the final context, with path, revision, exact ranges and registry status. |
| AC-2 | With `story-semantic` off, output is identical to increment A. With `story-lexical` also off, it is identical to today. |
| AC-3 | Provider failure, quota suspension, guard refusal, missing or unusable index: the Story result is identical to increment A, with a typed reason. |
| AC-4 | At most one question vector is requested per request, for both corpora, including after a failure. None is requested when no index is usable or in strict mode. |
| AC-5 | ADR candidates, order, distances and excerpts are unchanged. The ADR reference of Story 0312 still passes. With a Story flag on, ADRs only lose what the Story 0311 slot already takes. |
| AC-6 | Fusion and first-place rule: tested with both channels, one channel, ties, threshold at 0, and a best match already in a relation. |
| AC-7 | Slots, 12,000 characters and 6,000 tokens hold. At most one Story by default, two at most by setting. |
| AC-8 | Delivered text always comes from the file at the analyzed revision. A hash mismatch drops the chunk, not the Story. |
| AC-9 | With `story-indexing` off, nothing is scheduled or sent, with every other flag on. Turning it off during indexing stops sending before the next document. |
| AC-10 | An import never starts a first Story index, nor a full rebuild after a configuration change. |
| AC-11 | A real-size plan (292 Stories, 666 chunks) completes on PostgreSQL with the simulated provider. A second index with one changed Story sends only its new chunks. |
| AC-12 | Two projects, two sources and two vector spaces stay isolated. A Story is never returned as an ADR, nor the reverse. |
| AC-13 | The three tools enforce project access. An ADR-only delegated scope cannot read or start Story indexing. ADR tools are unchanged. |
| AC-14 | Added latency is at most 150 ms at p95 with a warm index at real size, excluding the question vector. |
| AC-15 | Warnings, traces and logs contain no question or document text. |

## Tests

- **PostgreSQL integration:** full path with simulated vectors, real-size corpus, incremental update,
  isolation, both corpora in one request.
- **Failure:** provider error, quota, incompatible vector, index replaced during the request.
- **Unit:** fusion, first-place rule, excerpt, trigger rules, flags.
- **API and MCP:** access, refusal while disabled, unchanged ADR tools. **CI does not run the MCP
  server tests**, so they are run locally and reported.
- **Regression:** ADR reference, Story 0311 and 0312 tests, default configuration tests.

The Story 0312 test proving that no Story is ever sent must change: it will prove it with
`story-indexing` off. The implementation report lists every changed test.

Simulated vectors prove that the parts are connected. **They say nothing about search quality.**

## Implementation outline

| Step | Work |
|---|---|
| 1 | Separate index check, question vector and search. No behaviour change, ADR reference green |
| 2 | Story semantic search, fusion, first-place rule and trace |
| 3 | Excerpt guided by matched chunks |
| 4 | Indexing switch, trigger rules, readiness and status |
| 5 | REST endpoints and MCP tools |
| 6 | Real-size test, latency, full suites, report |

**Effort:** M to L. The epic estimated M; agent access and trigger rules add work.

## Risks

- **A wrong Story replaces a right one.** With one slot, a bad first semantic match removes the
  lexical Story. S4 keeps its limit: at most one close-vocabulary question lost against increment A.
- **Noise.** Semantic search can deliver a Story where increment A delivered none. The markers and
  the single slot limit the effect.
- **ADR side effect during Story indexing.** Both corpora share one provider quota. If Story indexing
  suspends it, ADR questions also fall back to lexical search, with a typed reason. S4 must plan
  indexing at a quiet time.
- **ADR regression.** Step 1 changes shared code. The reference test covers it.
- **Settings borrowed from ADRs.** Weights and distances are not tuned for Stories. They are frozen
  here and must not be adjusted after the S4 results.

## Validated decisions

Validated by the human project owner on 2026-12-26:

1. **This design and its acceptance criteria**, including the new Story number 0313.
2. **Put the best semantic match first**, up to distance 0.40. The alternatives are the ADR threshold
   of 0.30, or pure RRF. Both keep the settings identical to ADRs, but put the right document first
   less often in the measurement above.
3. **Require an explicit first index**, unlike ADRs.
4. **Add three separate Story tools** instead of a `corpus` option on the ADR tools.
5. **Leave the standalone installation out**, as a prerequisite of S4.

Local commits and implementation were authorized separately the same day. This does not authorize
push, indexing, transmission of Stories to a provider, activation or deployment.
