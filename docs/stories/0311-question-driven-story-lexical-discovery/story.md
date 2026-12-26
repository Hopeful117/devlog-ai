# Story 0311 — Question-Driven Lexical Discovery of Engineering Stories

## Status

**DESIGN VALIDATED — 2026-12-26 by the human project owner**, including the acceptance
criteria, the question set and the rule on the default Story maximum. **Implementation
authorized the same day.** Not registered in DevLog.

**ACCEPTED — 2026-12-26 by the human project owner**, after local measurement and the merge of
[PR 490](https://github.com/Hopeful117/devlog-ai/pull/490). Acceptance does not activate the channel: it stays
disabled by default and is not deployed. The measured ADR cost sets the default maximum to one Story. See the
[implementation report](implementation-report.md).

- **Frozen question set:** `question-set.md`, SHA-256
  `55b31c1a172a50ab23d06542148a37dcb019f405427d26f58126566f568d20ea`.

- **Epic:** [Hybrid RAG V2](../../epics/hybrid-rag-v2/epic.md), Story S1 (increment A).
- **Architecture:** [ADR-080](../../decisions/ADR-080.md) D15, D16 and D19, accepted on
  2026-12-26.
- **Base revision:** `a53625db` (`origin/main`).
- **DevLog preflight:** `devlog_story_agent` was not called, because it uses an AI provider.
  Context comes from the repository and one read-only registry listing.

## Objective

For an explicit question, let Java Core find relevant Engineering Stories among all those in
the repository, and deliver a traceable excerpt with an honest status. No provider is called
and no context budget grows.

## Problem

- Only the 20 most recently created Stories are candidates, out of 290 documents. Today that
  means nothing older than Story 0284.
- Naming a target Story removes all the others.
- Text search covers the title only, and Markdown files are not discovered.
- Even as a candidate, a Story document is sorted after every ADR. With five document slots,
  it would almost never be admitted.

## Scope

1. **Corpus descriptor.** Describe the ADR and Story corpora: path rule, evidence kind and
   document number. Only these two exist.
2. **Lexical index.** Generalize `AdrDocumentDiscoveryIndex` to a corpus. Keep its scoring,
   limits, cache rule and safety checks. Each corpus has its own index and cache.
3. **Eligibility.** Accept `docs/stories/NNNN-*/story.md` at the pinned revision. Exclude the
   request's main Story and Stories already present through a relation.
4. **Relevance.** A Story needs at least half of the question's distinct terms. The ADR
   channel applies this rule only when semantic search ran; Stories always apply it.
5. **Registry link.** Load the project's Stories once, then match by path and by number.
6. **Admission.** Apply the D19 slots before the existing budget loop.
7. **Excerpt.** Deliver a status header and the best-matching passages, with exact ranges.
   Passages come from a new `story-markdown-v1` chunker, reused later by increment B.
8. **Diagnostics.** Add a text-free Story trace and typed omissions, separate from ADR ones.
9. **Measurement.** Freeze the [question set](question-set.md) and run a provider-free
   comparison against current behaviour.

A single flag, `devlog.retrieval.story-lexical.enabled`, controls the feature. It is `false`
by default. Enabling it on the installation is a separate human decision.

## Out of scope

- Embeddings, vector indexing, schema migration, coverage and generations (S2 and S3).
- Any change to ADR scoring, ranking weights, context budgets or the project-wide channel.
- Other files in Story directories and unnumbered Stories.
- Stemming, translation, synonyms, or tuning beyond the rules above.
- Changes to the registry, to Story statuses or to the 20-Story structured list.
- Deployment.

## Contracts

### Registry link

| Situation | `storyRegistryStatus` | Extra marker |
|---|---|---|
| Same path | Registry status | — |
| Same number, different path | Registry status | `REGISTRY_PATH_MISMATCH` |
| No registry entry | `UNREGISTERED` | — |
| Registry entry, no document at this revision | No document candidate | — |
| Registry cannot be read | `UNAVAILABLE` | Omission reason in the warnings |

Stories 0303 and 0304 exist in the repository but not in the registry, so the third case is
real. The registry holds the current status, not the status at the pinned revision; the
evidence says so.

### Delivered evidence

- Kind `STORY_DOCUMENT`, trust `HUMAN_AUTHORED`, source, path, revision and ranges.
- Registry status and Story identifier, kept separate from the status text in the file.
- `implementationEvidence=NOT_ESTABLISHED` and `applicability=NOT_ESTABLISHED`.
- These markers must be visible in the final context sent to the agent, not only in internal
  metadata.
- The header recognizes `Status` and `Statut`, as a section or as a line near the top
  (`**Status:**`, `> **Status**:`, `Statut :`). When none is found, the header says so. It
  never infers an acceptance.

A `REGISTERED` status does not mean "not implemented": 229 of the 288 registered Stories have
it, including delivered ones.

### Admission

Total slots remain 5, with 4,000 characters per document and 12,000 overall.

1. The main Story, when the request names one.
2. Up to three ADRs, in their current order.
3. Discovered Stories: at most two, or one when there is a main Story.
4. Remaining slots go to the other candidates in their current order.

The per-request maximum is a setting that can be lowered but never raised above D19. If no
Story is eligible, the result is identical to current behaviour.

Discovered Stories get a document score used by the existing ranker in the same way as the ADR
score. The key is new, so ADR evidence is unchanged.

### Diagnostics

- `STORY_LEXICAL_DISCOVERY_OMITTED:<reason>`, with the existing index reasons.
- The trace lists candidates, eligible Stories, ranks, and the admission outcome, including
  `CORPUS_SLOT_LIMIT`. It contains paths, numbers and ranges, never text.
- Finding no Story is never reported as proof that none exists.

## Acceptance criteria

| ID | Criterion |
|---|---|
| AC-1 | A relevant Story outside the 20 most recent is delivered in the final context with its path, revision, exact ranges and readable text. |
| AC-2 | Discovery works with and without a main Story. The main Story is never duplicated. |
| AC-3 | The five registry situations behave as specified. Registry status and file text are both visible when they differ. |
| AC-4 | Delivered text is re-read at the pinned revision. Another project, another source, a symbolic link, an unnumbered Story or another file of a Story directory is never delivered. |
| AC-5 | Slots follow the four rules above, including unused slots. All document, character and token limits hold. Explicitly requested files keep their priority. |
| AC-6 | A Story longer than its share is delivered as header plus matching passages. Omitted parts are marked and ranges match the file. |
| AC-7 | An index failure leaves ADR results intact and reports a typed omission. |
| AC-8 | With the flag off, evidence, order, diagnostics and digests equal the baseline. `adr-markdown-v1` output is byte-identical. |
| AC-9 | Strict documentary lookup can deliver discovered Stories. No embedding or other provider call is made by this feature in any mode. |
| AC-10 | On the frozen set, the expected Story is delivered for at least 5 of the 6 close-vocabulary questions (0.80). |
| AC-11 | At most one question of the Story 0272 ADR set loses all its expected ADRs compared with the same run with the flag off. |
| AC-12 | No question delivers more than two discovered Stories. The number of no-evidence questions that still receive a Story is reported. |
| AC-13 | With a warm index, added p95 latency is at most 150 ms on the frozen questions. Cold build time is reported. |
| AC-14 | Results for paraphrases, held-out questions, similar Stories and ADR competition are published, including poor ones. |

Delivered means present in the final context with readable text. Being a candidate or being
admitted before the final selection does not count.

## Measurement protocol

1. The owner validated the question set before any run. Its hash is recorded above.
2. The corpus is pinned to `a53625db`. Later documents, including this one, are not in it.
3. The set is run with the flag off, then on, on a local checkout with semantic search off.
   Nothing is deployed and the installation is not used.
4. Held-out questions are run once, after the code is frozen.
5. Thresholds are not changed after results. A failed criterion is reported as failed.

## Known tension: ADR displacement

An offline replay of the published Story 0279 hybrid captures gives the worst case. It covers
73 answerable questions with 79 expected ADRs, and assumes Stories always fill their slots.

| Slots left to ADRs | Expected ADRs delivered | Questions left without any expected ADR |
|---|---|---|
| 5 (today) | 75 | Baseline |
| 4 (one Story) | 74 | 1 more |
| 3 (two Stories) | 70 | 5 more |

On the Story 0272 set alone, the worst case with two Stories is one question, which AC-11
allows. On the other four sets it is four questions, and AC-11 does not see them. The real
effect depends on how often two Stories are eligible, which is not measured yet.

**Rule, validated on 2026-12-26:** keep the D19 maximum of two, also measure a maximum of one, and publish both
on all five ADR sets. If two Stories cost more than one question over the five sets, the default
becomes one. This stays within D19 and is decided before any result is known.

This run has semantic search off, so it cannot measure hybrid displacement directly. The five
sets are therefore also evaluated by combining their published ADR order with the Stories
actually admitted. The live hybrid check stays in S4.

## Implementation outline

| Area | Work |
|---|---|
| `AdrDocumentDiscoveryIndex` | Extract the common index and add the Story path rule |
| `retrieval/chunking` | Extract the common chunking core and add `story-markdown-v1` |
| `DocumentBodyCollector`, `DocumentPriorityComparator` | Story candidates, registry link, slots, evidence markers |
| `AdrExcerptBuilder` | Story equivalent with a bilingual status header |
| `DeterministicEvidenceRanker` | Read the Story document score |
| Trace, engine and capture | Add an optional Story trace |
| `ai-engine/evaluations` | Validated question manifest and Story metrics |

The registry is queried once per request, not once per Story.

## Tests

- **Unit:** corpus paths, term threshold, tie order, chunk ranges, status header in both
  languages, registry situations, slot combinations.
- **Integration:** question to final serialized context, with and without a main Story; final
  selection under pressure; strict mode; failed index.
- **Security:** other project and source, symbolic links, oversized files, changed revision.
- **Regression:** flag off, ADR chunk hashes, existing ADR, Story 0282, 0283 and 0287 tests.
- **No provider:** a test double fails if an embedding call is made for Stories.

## Risks

- **Noise.** Shared words are not shared meaning. The slot limit bounds this but does not
  remove it.
- **ADR displacement.** See above.
- **Final selection.** An admitted Story can still be dropped or displace code files. AC-1 and
  AC-10 measure the final context for this reason.
- **Old Story read as current state.** Markers reduce the risk; no model behaviour is tested.
- **Paraphrases and French questions.** Failures are expected and motivate increment B. They
  are not a reason to extend this Story.

## Validated decisions

Validated by the human project owner on 2026-12-26:

1. This design and its acceptance criteria.
2. The [question set](question-set.md): questions, expected documents and held-out split.
3. The rule on the default Story maximum (one or two).

Implementation was authorized separately on 2026-12-26. Push, pull request, deployment and
activation are not.
