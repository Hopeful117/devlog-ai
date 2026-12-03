# Story 0277 — ADR Excerpt Allocation with Chunk 0

## Status and workflow record

**DESIGN VALIDATED — 2026-12-03 by the human project owner** (D1–D4 as
written; Q1–Q3 with the recommended answers: D1 accepted, switch default
`true`, held-out v3 accepted as drafted). Held-out v3 `OWNER_VALIDATED` on
2026-12-03 before any simulation (SHA-256 `6244ed88…`). Registered in DevLog, UUID
`aaaf398d-8488-40d8-92bd-73b89af0d9e3`. Phase A authorized by the owner on
2026-12-03. **Phase A accepted — 2026-12-03 by the human project owner**
(including the rewritten Story 0276 test). Phase B run on 2026-12-03 under
the owner's authorization: **D4 not met** (held-out v3: D1 0.385 < R0 0.538),
Story returned to the owner without tuning.
**Owner decision — 2026-12-03:** D4 not met, so the Story is not accepted
against D4. **D1 is kept in production** (`RETRIEVAL_ADR_EXCERPT_ENABLED=true`):
R0 and D1 are within one pair of each other (22 vs 21 of 38). D1 never
delivers less than the prefix when chunk 0 is a hit, and when it misses, the
agent still gets the ADR's beginning. No further allocation tuning; the larger
remaining loss is admission (held-out v3 hybrid recall@5 0.769). Prepared on `claude/story-0277-adr-excerpt-allocation` from
`origin/main` at `92d20a96` (Story 0276 Phase A and Phase B merged; Phase A
kept in production by owner decision on 2026-12-03). This is the follow-up
Story the owner asked for, in the
[Semantic Retrieval Provider Integration](../../epics/semantic-retrieval-provider-integration/epic.md)
Epic. DevLog preflight and repository evidence:
[repository-analysis.md](repository-analysis.md).

## Problem

The Story 0276 Phase B results (`docs/evaluation/story-0276-adr-chunk-excerpts-report.md`):

| Section delivered@5 | Prefix | Excerpt (Story 0276) |
|---|---|---|
| Frozen, 17 pairs | 0.294 | 0.471 |
| Held-out v2, 8 pairs | 1.0 | **0.875** |

The excerpt rule ignores chunk 0 unless it is the **best** hit, in which
case it keeps the prefix. When chunk 0 is the **second** hit, the excerpt is
the Status header plus the other chunk, and the beginning of the ADR is
dropped.

V05 (ADR-052) shows this case:

- chunk 2 at 0.2954 and chunk 0 at 0.2992;
- the end-of-file chunk won;
- the Decision sections that answered the question, inside the prefix, were
  lost.

This case is common: in the Story 0276 captures, 62 admitted ADRs have
chunk 0 among their two hits.

Excerpt admission also has no switch: Phase A is live with no way to turn it
off without a code change.

## Offline estimate

The production excerpt can be replayed exactly from the Story 0276
captures, which carry chunk hits and shares. The replay uses the ADR files at
`0526f34e` and the chunk boundaries computed by the Java chunker
`adr-markdown-v1`. Python replica: **25/25 excerpt ranges identical** to
production. Candidate allocation rules on the same captures (no provider
call):

| Rule | Frozen | Held-out v2 | Changed pairs |
|---|---|---|---|
| R0 — Story 0276 (best hit on chunk 0 keeps the prefix) | 0.471 | 0.875 | — |
| R1 — chunk 0 counted as a hit, best hit served first | 0.471 | 0.875 | none |
| R2 — every hit served in document order | 0.412 | 1.0 | V05 +, P10 − |
| R3 — share split equally between hits | 0.412 | 0.875 | P07 +, P11 +, P06 −, P08 −, P10 − |
| **R4 — when chunk 0 is a hit, the prefix is served first** | **0.471** | **1.0** | **V05 +** |

R4 was also tested with a near-tie condition: chunk 0 served first only
when its distance is within ε of the best. Every ε from 0.005 to 1.0 gives
the same result, so R4 needs no tuned threshold.

Not solved by any rule without losses:

- P07 and P11: the gold section is in chunk 1, just past the share;
- P04: the share cuts the excerpt 235 characters too early;
- P05 and P12: the semantic chunk is not the gold section.

These questions were used for the diagnosis, so D4 measures on new ones.

## Decisions proposed

### D1 — Chunk 0 as a hit: the prefix is served first

When chunk 0 is among an ADR's chunk hits, the excerpt starts with the
prefix up to the end of chunk 0, cut to the share. The other matched chunks
follow in document order with whatever share remains. Since chunk 0 is
usually as long as the share, the result is in practice the prefix. This
extends the Story 0276 rule "best hit on chunk 0 keeps the prefix" to "any
hit on chunk 0 keeps the prefix first".

Unchanged:

- the excerpt for ADRs whose hits exclude chunk 0;
- the `chunk_hash` check;
- the Status header;
- the separators;
- status `TRUNCATED` and reason `EXCERPT:chunks=…`;
- admission reasons;
- the budget.

### D2 — Excerpt switch

Property `devlog.retrieval.adr-excerpt.enabled`, Compose
`RETRIEVAL_ADR_EXCERPT_ENABLED`, default `true` (current behaviour). With
`false`, every ADR is admitted as a prefix, exactly as before Story 0276. The
chunk hits are still traced.

### D3 — Replayable trace

`AdrDiscoveryTrace.ChunkTrace` gains the chunk's character range in the
normalized file (`start`, `end`). From the same capture, without the Java
chunker, the harness can then rebuild:

- the prefix variant;
- the Story 0276 rule (R0);
- the D1 rule.

The capture stays at protocol v2, with optional fields.

### D4 — Measuring run and decision rule (fixed before the run)

New **held-out v3** set,
`ai-engine/evaluations/scenarios/story-0277-adr-excerpt-heldout-v3/manifest.json`:

- 13 paraphrase questions on long ADRs never used by any earlier set;
- T01–T11 target a section that starts after the first 5,000 characters;
- T12–T13 target an early section and guard the prefix;
- drafted from headings only, to be owner-validated before any simulation.

Phase B replays the frozen set (24), held-out v2 (12) and held-out v3 (13) at
the merge revision: about 49 query embeddings, Gemini Free tier.

The Story is accepted when all hold:

- held-out v3 section delivered@5 with D1 ≥ the prefix variant, and ≥ the
  Story 0276 rule (R0), all from the same captures;
- held-out v2 section delivered@5 = 1.0;
- frozen section delivered@5 ≥ 0.471;
- frozen paraphrase recall@5 ≥ 0.931, keyword recall@5 = 1.0, negative
  false positives ≤ 0.5.

Otherwise the report records the values and the Story returns to the owner
without tuning in the same run.

## Phase A implementation record

- **D1 (`AdrExcerptBuilder`).**
  - A hash-verified hit on chunk 0 becomes the range `[0, end of chunk 0]`
    and replaces the Status header. Every range is then served in document
    order, so the prefix comes first.
  - If only the prefix receives budget, the result is empty: plain prefix
    admission.
  - Hits without a valid chunk 0 produce exactly the Story 0276 excerpt. A
    chunk 0 hit with a bad hash is ignored.
  - This supersedes the Story 0276 early return "best hit on chunk 0 keeps
    the prefix", which is now a special case.
  - Updated test: `hashMismatchOrFirstChunkOrShortDocumentKeepsThePrefix`
    checked the old early return with a chunk 0 shorter than the limit. It
    now checks chunk 0 alone and chunk 0 filling the limit.
- **D2.**
  - `devlog.retrieval.adr-excerpt.enabled` (default `true`), Compose
    `RETRIEVAL_ADR_EXCERPT_ENABLED`, `ComposeRetrievalDefaultsTest`.
  - When off, every ADR is a prefix and the chunk hits and their ranges are
    still traced.
- **D3.**
  - `ChunkTrace(ordinal, distance, start, end)`: the range is set only for
    hits verified against the admitted file, otherwise `-1`; the 2-argument
    constructor is kept.
  - `AdrExcerptBuilder.verifiedChunkRanges` computes the ranges. The
    collector reads the whole ADR once for every admitted, truncated
    semantic ADR with hits.
  - `adr_sections.py` adds the replayed variants `R0` (Story 0276) and `D1`,
    plus `replayMismatches` (D1 replay vs live excerpt). Captures without
    ranges report `None`.
- **Replay validation (before the run, no provider call).** The Story 0276
  captures were enriched in a temporary copy with the Java chunker ranges:
  - R0 replay identical to the live Story 0276 excerpt for **149/149**
    admitted ADRs;
  - D1 replay: frozen 0.471, held-out v2 1.0, the same as the design
    estimate.
- **Tests.**
  - `AdrExcerptBuilderTest`: `chunkZeroHitServesThePrefixFirstThenTheOtherChunk`,
    `chunkZeroWithAnInvalidHashIsIgnoredAndTheStory0276ExcerptApplies`;
  - `DocumentBodyCollectorTest`: `disabledExcerptSwitchRestoresPrefixAdmission`
    and the traced chunk range;
  - capture serialization of `start`;
  - harness: R0/D1 replay tests, unreplayable old captures,
    `test_story_0277_heldout_v3_is_validated_new_and_targets_late_sections`.
- **Verification (2026-12-03, one suite at a time, `MAVEN_OPTS=-Xmx768m`).**
  - Backend `verify`: 2,276 tests, 0 failures, 2 skipped (unchanged).
  - MCP server: 190, 0 failures.
  - AI Engine: 1,146 passed (1,142 plus 4 new).

## Phase B run log (2026-12-03, agent-driven, owner-authorized)

- **Deployment.**
  - Backend built from the merge `f588d2f4`
    (`devlog-ai-backend:story0277-f588d2f4`).
  - Verified `pg_dump` (60/60 tables, 0 errors).
  - Environment diff limited to the image, capture on (local overlay) and
    the new `RETRIEVAL_ADR_EXCERPT_ENABLED=true` (merged Compose default).
  - AI Engine, Postgres, frontend and Keycloak untouched.
- **Coverage.** The sync moved coverage to `f588d2f4` (generation
  `035219db…`, 85/85, 244 chunks, 0 provider calls). The run started only
  after the re-index was `COMPLETE`.
- **Run.**
  - 13 held-out v3, 24 frozen and 12 held-out v2 questions, sent
    sequentially.
  - 49 v2 captures with chunk ranges, no ADR warning.
  - **49 query embeddings, all HTTP 200**; quota `AVAILABLE`.
- **Clean-up.** Capture off, mount removed, backend redeployed without error
  (`main` build, D1 live).
- **Artifacts.**
  - Captures: `ai-engine/evaluations/captures/story-0277-run1-{frozen,heldout-v2,heldout-v3}/`.
  - Results: `ai-engine/evaluations/results/story-0277-*.json`.
  - Report: `docs/evaluation/story-0277-adr-excerpt-allocation-report.md`.
- **Harness fix (deviation).** An ADR admitted whole was reported as
  unreplayable. It now replays as the whole file, with a test. Production is
  unaffected.

**Outcome. D4 not met.**

| Section delivered@5 | Prefix | R0 | D1 (live) |
|---|---|---|---|
| Frozen | 0.294 | 0.471 | 0.471 |
| Held-out v2 | 1.0 | 0.875 | 1.0 |
| Held-out v3 | 0.154 | 0.538 | 0.385 |

- Java D1 equals the Python replay (0 mismatches).
- When chunk 0 is the second hit, the answer was in the prefix twice (V05,
  T13) and in the other chunk three times (T03, T06, T09).
- Recall, keyword recall and false positives are unchanged.
- Owner decision required: keep D1, revert to R0, or switch off (see the
  report).

## Acceptance criteria

1. With chunk 0 among the hits, the admitted text starts with the prefix up
   to the end of chunk 0 (within the share). The other hits follow in
   document order.
2. Hits without chunk 0 produce exactly the Story 0276 excerpt (existing
   tests unchanged).
3. `RETRIEVAL_ADR_EXCERPT_ENABLED=false` restores prefix admission for every
   ADR; property and Compose default `true`; `ComposeRetrievalDefaultsTest`.
4. `ChunkTrace` carries the chunk's character range; older captures still
   load; the harness rebuilds the prefix, R0 and D1 variants.
5. Held-out v3 is owner-validated before any simulation; a lint test checks
   that its ADRs are unused by earlier sets and that its headings exist.
6. Full backend, MCP and AI Engine suites pass, run one at a time.
7. Phase B report with the D4 verdict.

## Non-goals

- Trimming chunk 0 to make room for chunk 1 (P07, P11).
- Changing the share or the budget (P04).
- Changing the chunker, the index or the number of chunk hits.

## Open questions for the owner

- **Q1** Is D1 acceptable although it only fixes the regression case and does
  not add gains on the diagnosis questions (frozen unchanged at 0.471)?
  Recommended: yes. It removes a regression with no measured loss and makes
  the excerpt measurable on new questions.
- **Q2** Keep the switch default at `true` (recommended), or `false` until
  Phase B confirms D1?
- **Q3** Is the draft held-out v3 acceptable (questions and accepted
  headings)?
