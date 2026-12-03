# Story 0276 — ADR Chunk-Aware Excerpts

## Status and workflow record

**DESIGN VALIDATED — 2026-12-02 by the human project owner** (D1–D5 as
written; Q1–Q3 with the recommended answers: `TRUNCATED` status with an
`EXCERPT:` reason, K = 2, section gold accepted as drafted). Section gold
`story-0276-adr-section-gold-v1` `OWNER_VALIDATED` on 2026-12-02 before any
simulation (SHA-256 `9661ac42…`). Registered in DevLog, UUID
`063491cc-1692-4fb8-bbb9-b51271fc7c07`. Phase A authorized by the owner on
2026-12-02. **Phase A accepted — 2026-12-03 by the human project owner.**
Phase B run on 2026-12-03 under the owner's authorization: **D5 not met**
(held-out v2 regression guard), Story returned to the owner without tuning.
**Owner decision — 2026-12-03:** D5 not met, so the Story is not accepted
against D5. Phase A is **kept in production** (net frozen gain +0.18 on long
ADRs, one held-out regression). The remaining limits go to a follow-up
Story: chunk 0 as one hit among others, near-tied hits, the share cut just
after a heading, measured on new questions. Prepared on `claude/story-0276-adr-chunk-excerpts` from
`origin/main` at `9775cbaf` (Stories 0274 and 0275 merged and deployed).
Follow-up of the Story 0274 remaining limit "78 % of admitted ADRs truncated",
in the
[Semantic Retrieval Provider Integration](../../epics/semantic-retrieval-provider-integration/epic.md)
Epic. DevLog preflight and repository evidence:
[repository-analysis.md](repository-analysis.md).

## Problem

Story 0274 shares the 25,000-character document budget fairly between the
five admitted documents, so most ADRs are admitted as a prefix of about
5,000 characters. Recall@5 counts an ADR as found as soon as it is admitted,
whatever part of it reaches the agent.

A replay of the Story 0275 captures (fair share recomputed from the ADR sizes
at the pinned revision) gives, for the expected ADRs of paraphrase questions:

| Set | Expected ADRs admitted | Truncated | Median share of the file delivered |
|---|---|---|---|
| Frozen P01–P12 | 15 | 14 | 0.23 |
| Held-out v2 V01–V08 | 8 | 5 | 1.0 |

The `## Decision` heading is inside the prefix in 21 of 23 cases, but in long
ADRs the part that answers the question is a later sub-decision or an
amendment. Examples:

- P03, vector space isolation: ADR-080 D13 starts at 12,865 characters.
- P10, chunking: ADR-080 D14 starts at 15,292.
- P07: ADR-062 §5 "Reads declare freshness" starts at 6,953.
- P09: ADR-077 Decision starts at 12,845.
- P12: ADR-068 §3 and §5 start at 5,929 and 7,305.

For about half of the frozen expected ADRs, the agent therefore receives the
ADR's Context and the first decisions, not the answer.

The semantic channel already knows which part matched. It ranks ADR
**chunks** (Story 0269, ADR-080 D14), then groups them per ADR by best distance
and drops the chunk identity. `retrieval_document_chunks` keeps each chunk's
`ordinal`, `start_byte`, `end_byte` and `chunk_hash`.

## Decisions proposed

### D1 — Chunk-level semantic hits

The ADR semantic query also returns, for each candidate ADR, its best chunks
(at most **K = 2**, distance ≤ the semantic max distance, from the existing
bounded pre-fetch): ordinal, byte range, `chunk_hash`, distance. ADR ranking,
grouping and limit are unchanged (`min(distance)`, same tie-break, ADR-080
D14). `AdrCandidate` gains the chunk list; existing constructors pass an empty
list.

### D2 — Excerpt admission

When an admitted ADR is longer than its fair share **and** has chunk hits, its
body is an excerpt instead of a prefix:

1. **Header:** the start of the file up to the end of its `Status` section,
   bounded to 800 characters, so that ADR status parsing (ADR-063 §42.7
   stage 4) keeps working.
2. **Matched chunks:** the content of the matched chunks, in document order,
   until the share is used. A chunk that does not fit is cut at the share.
   Adjacent ranges are merged.

The ranges are taken from the file read at the resolved revision through the
secure reader. The collector recomputes the chunks with `AdrMarkdownChunker`
and uses a chunk only if its `chunk_hash` matches. **Indexed text is never
evidence** (ADR-080 D14): the stored offsets only choose which bytes of the
pinned file are admitted. If no chunk matches, or the best chunk is the first
one, the ADR keeps the prefix.

The following keep the prefix:

- ADRs found only lexically, or only through a Story reference;
- Stories and the main Story;
- requests without a semantic channel.

Unchanged:

- the document budget (5 / 20,000 / 25,000);
- slots, admission order and fair share;
- the Story 0243 rule that an oversized document is admitted rather than
  excluded.

### D3 — Declared partial evidence

The content status stays `TRUNCATED`, the existing state that ADR-063 §42.7
asks to reuse, so there is no contract change. Two things mark an excerpt:

- the reason is `EXCERPT:chunks=<ordinals>` instead of `CONTENT_TRUNCATED`;
- a visible separator line `[… excerpt: lines omitted …]` sits between
  non-adjacent ranges.

The admission reason becomes `ADMITTED_EXCERPT`. The excerpt depends only on
the file at the pinned revision and the chunk hits, so it is deterministic for
a given semantic ranking.

### D4 — Traceability

`AdrDiscoveryTrace.SemanticHit` gains its chunks (ordinal, distance), and the
trace records the admitted character ranges per ADR. Capture v2 carries both
as optional fields, so older captures still load. The harness rebuilds the
prefix variant from the same capture, as `HYBRID_UNFILTERED` does for
Story 0275.

### D5 — Measuring run and decision rule (fixed before the run)

**Section gold set** (new):
`ai-engine/evaluations/scenarios/story-0276-adr-section-gold-v1/manifest.json`.

- It covers the 20 paraphrase questions of the frozen set (P01–P12) and of
  held-out v2 (V01–V08). For each expected ADR it lists one or more accepted
  headings.
- A section is **delivered** when its heading line and the first
  min(500, section length) characters of its body are in the admitted text.
- The agent drafted it from headings only, before any excerpt simulation. It
  must be owner-validated before any use.

**Metric:** *section delivered@5* is the share of expected (question, ADR)
pairs whose ADR is admitted and has at least one accepted section delivered.

**Phase B** replays the frozen set (24) and held-out v2 (12) at the merge
revision: about 36 query embeddings, Gemini Free tier. The Story is accepted
when all hold:

- frozen section delivered@5 with excerpts ≥ prefix variant + 0.15, both from
  the same captures;
- held-out v2 section delivered@5 with excerpts ≥ prefix variant (short ADRs:
  no regression required, a gain is not expected);
- frozen paraphrase hybrid recall@5 ≥ 0.931 and keyword recall@5 = 1.0
  (admission unchanged);
- frozen negative false positives ≤ 0.5.

Otherwise the report records the values and the Story returns to the owner
without tuning in the same run.

### Prefix baseline (validated gold, before Phase A)

Fair share replayed on the Story 0275 captures (admitted lists as captured,
ADR sizes at each capture's revision, same rule as `admitWithinBudget`),
scored against the owner-validated section gold:

| Set | Pairs | ADR admitted | Section delivered | Section delivered@5 |
|---|---|---|---|---|
| Frozen P01–P12 | 17 | 15 | 5 | **0.294** |
| Held-out v2 V01–V08 | 8 | 8 | 8 | **1.0** |

Admitted but not delivered (frozen): P03, P04 and P10 (ADR-080), P05
(ADR-069, ADR-063), P07 (ADR-059, ADR-062), P09 (ADR-077), P11 (ADR-051),
P12 (ADR-068).

What this means for the D5 rule:

- With unchanged admission, the frozen maximum is 15/17 = 0.882, and the
  threshold is ≥ 0.444.
- Held-out v2 is saturated, so it acts as a regression guard. An excerpt must
  not replace a delivered section with a worse chunk.

These values are recomputed from the Phase B captures, through the prefix
variant of D4.

## Phase A implementation record

- **D1.**
  - `RetrievalDocumentRepository.findAdrCandidates` keeps the pre-fetch and
    ADR grouping. It adds `ordinal` and `chunk_hash` to `nearest` and an
    aggregate `chunks`: `ordinal:hash:distance`, best first, only within the
    distance bound.
  - `AdrVectorHit.getChunks()`.
  - `SemanticRetrievalContextCollector`:
    - `ChunkHit(ordinal, chunkHash, distance)`;
    - `parseChunkHits` keeps at most `MAX_CHUNK_HITS_PER_ADR = 2` and skips
      malformed entries;
    - `AdrCandidate` gains `chunks`, with a 3-argument constructor kept.
  - ADR ranking is unchanged (Postgres IT).
- **D2 / D3.**
  - `AdrExcerptBuilder` (new, pure):
    - recomputes the chunks with `AdrMarkdownChunker` from the normalized
      pinned file and keeps a hit only if its ordinal and `chunk_hash` match;
    - header up to the end of `Status`, at most 800 characters;
    - the best chunk is served first, chunks are emitted in document order,
      with separators;
    - empty result, and so the prefix is kept, when: no valid hit, the best
      hit is chunk 0, the file fits, or fewer than 200 characters are left for
      chunks.
  - `DocumentBodyCollector.admitWithinBudget`: for a non-main ADR read
    `TRUNCATED` that has chunk hits, the whole file is read through the secure
    reader, then the excerpt is built within the same fair share.
    - Status `TRUNCATED`, reason `EXCERPT:chunks=…`, admission reason
      `ADMITTED_EXCERPT`.
    - The ADR status is parsed from the excerpt.
    - Lexical-only ADRs, Stories and requests without a semantic channel are
      unchanged.
- **D4.**
  - `AdrDiscoveryTrace`:
    - `SemanticHit` gains `chunks` (`ChunkTrace(ordinal, distance)`);
    - new `shares` (path → limit read) and `excerpts` (path → `CharRange`s);
    - existing constructors kept.
  - Capture v2 serializes them with no protocol change.
  - Harness: new module `ai-engine/evaluations/adr_sections.py` (variants
    `EXCERPT` and `PREFIX` from the same capture).
    - It reads the ADRs from `--adr-dir` and records their SHA-256. It never
      runs git.
    - `adr_retrieval.py` is unchanged; it ignores the new fields.
- **Deviation from the plan (harness).** The prefix variant uses the share
  recorded in the same run. An excerpt shorter than its share leaves slightly
  more budget to the following documents than the prefix run would. This
  slightly favours the prefix variant of later ADRs, a conservative bias for
  the D5 comparison.
- **Tests.**
  - `AdrExcerptBuilderTest` (6);
  - `DocumentBodyCollectorTest`: `oversizedSemanticAdrIsAdmittedAsHeaderPlusMatchedChunk`,
    `lexicalOnlyOrHitlessAdrKeepsThePrefix`, `chunkHashMismatchKeepsThePrefix`;
  - `RetrievalDocumentPostgresIntegrationTest.adrCandidatesCarryTheirBestChunksWithoutChangingTheRanking`;
  - `SemanticAdrCandidateOmissionTest.chunkHitsAreParsedBestFirstBoundedAndTolerateMalformedEntries`;
  - `RetrievalCaptureServiceTest.storyExcerptTraceFieldsAreCapturedWithoutText`;
  - `ai-engine/tests/test_adr_sections_evaluation.py` (6, including the gold
    lint).
- **Verification (2026-12-02/03, one suite at a time, `MAVEN_OPTS=-Xmx768m`).**
  - Backend `verify`: 2,273 tests, 0 failures, 2 skipped (unchanged). The
    Postgres/pgvector ITs ran.
  - MCP server: 190, 0 failures.
  - AI Engine: 1,142 passed (1,136 plus the 6 new ones).

## Phase B run log (2026-12-03, agent-driven, owner-authorized)

- **Deployment.**
  - Backend built from the merge `0526f34e`
    (`devlog-ai-backend:story0276-0526f34e`).
  - Verified `pg_dump` (60/60 tables, 0 errors).
  - Environment diff limited to the image and capture on (local overlay
    only).
  - AI Engine, Postgres, frontend and Keycloak untouched.
- **Coverage.** Generation `10c9d359…` at `0526f34e`: `COMPLETE`, 85/85
  ADRs, 244 chunks, 0 provider calls.
- **Run.**
  - 24 frozen and 12 held-out v2 questions through
    `get_engineering_context(question, revision=0526f34e)`, sent
    sequentially.
  - 36 v2 captures, no ADR warning.
  - **36 query embeddings, all HTTP 200**; quota `AVAILABLE` before and
    after.
- **Clean-up.** Capture off, mount removed, backend redeployed without error
  (`main` build).
- **Artifacts.**
  - Captures: `ai-engine/evaluations/captures/story-0276-run1-{frozen,heldout-v2}/`.
  - Results: `ai-engine/evaluations/results/story-0276-adr-retrieval-run1-{frozen,heldout-v2}.json`,
    `story-0276-adr-sections-run1.json`.
  - Report: `docs/evaluation/story-0276-adr-chunk-excerpts-report.md`.

**Outcome. D5 not met.**

- Frozen section delivered@5: 0.294 (prefix) → **0.471** with excerpts
  (threshold 0.444, met). P03, P09 and P10 gained.
- Held-out v2: 1.0 → **0.875** (guard not met). V05 / ADR-052 lost: two
  chunk hits almost tied, the end-of-file chunk won over chunk 0.
- Recall, keyword and false positives are unchanged (0.931, 1.0, 0.5).
- Missed gains:
  - best hit is chunk 0 (P07, P11);
  - the share cut the excerpt just after the heading (P04);
  - the semantic chunk is not the gold section (P05, P12).
- Excerpt admission is live on `main` (no feature flag). Owner decision
  required: keep, revert, or follow up (see the report).

## Acceptance criteria

1. Chunk hits are returned without changing ADR ranking; a repository test
   covers K and the distance bound.
2. An oversized semantically matched ADR is admitted as header + matched
   chunks within its share, status `TRUNCATED`, reason `EXCERPT:…`,
   admission reason `ADMITTED_EXCERPT`.
3. A `chunk_hash` mismatch, no chunk hit, a lexical-only ADR, a Story or a
   request without semantic channel keeps the prefix exactly as today.
4. Budget totals, slots and order are unchanged (existing Story 0274 tests
   stay green).
5. The ADR status is still parsed from an excerpt.
6. Trace and capture carry chunk hits and admitted ranges; older captures load.
7. Full backend, MCP and AI Engine suites pass, run one at a time.
8. Section gold owner-validated before any simulation; Phase B report with
   the D5 verdict.

## Non-goals

- Changing the chunker (`adr-markdown-v1`), the index or re-embedding.
- Changing budgets, the number of slots, fusion or the lexical cut-off.
- Excerpts for lexical-only ADRs (no section signal without the semantic
  channel) or for Stories.
- Summaries or any generated text in the context.

## Open questions for the owner

- **Q1** Keep `TRUNCATED` with an `EXCERPT:` reason (recommended, no contract
  change), or add an `EXCERPTED` content status in `devlog-contracts`?
- **Q2** K = 2 chunks per ADR (recommended: a share of about 5,000 characters
  holds one chunk of up to 5,500 bytes plus the header, the second is used
  only when chunks are short)?
- **Q3** Is the draft section gold acceptable (accepted headings per
  question), or should some questions accept other sections?
