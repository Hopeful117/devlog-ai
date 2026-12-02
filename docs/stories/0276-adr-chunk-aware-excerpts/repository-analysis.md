# Story 0276 — Repository Analysis

Repository at `9775cbaf`. ADR coverage `COMPLETE` at `9775cbaf` (generation
`1ff84615…`, 85/85 ADRs, 244 chunks, 0 provider calls), quota `AVAILABLE`.

## DevLog preflight

`devlog_story_agent`, task `24e57b2f-bed3-4f32-ad2c-1179f572faa9`, pinned to
`9775cbaf`:

- `COMPLETED`, confidence LOW, freshness `PARTIALLY_FRESH` (baseline
  `d5a12ce5`);
- budget truncated (11,998 of 12,000 tokens).

It found no decision that forbids non-prefix excerpts. It flagged that the
Story 0243, ADR-063 and ADR-080 D14 texts were retained only in part.
Everything below was therefore checked directly in the repository.

## Governing decisions

- **ADR-063 §42.7, bounded retrieval.**
  - It requires bounded per-document and total content, "one large document
    cannot consume all document capacity", and "deterministic ordering and
    deterministic truncation".
  - It requires reuse of `COMPLETE` / `TRUNCATED` / `SKIPPED` / `UNAVAILABLE`.
  - Stage 4 parses the ADR status from the admitted body, hence the D2 header.
  - It does not say that truncation must keep a prefix.
- **Story 0243 D1 (R4).** An oversized document is admitted truncated with
  status `TRUNCATED` and a reason, instead of being excluded. It keeps that
  rule, and does not specify which part is kept.
- **ADR-080 D14 (Story 0269).**
  - Chunks form a reconstructible projection that stores byte ranges and
    hashes, not text.
  - ADR retrieval groups chunks per ADR by best distance and applies `LIMIT`
    to ADRs.
  - "The candidate-only contract is unchanged: indexed text is never
    evidence."
  - D2 keeps this: admitted bytes come from the pinned file read by the
    secure reader; the index only chooses the ranges.
- **Story 0274 D2.** The fair share is unchanged; the excerpt fills the same
  share.

## Code path

- `RetrievalDocumentRepository.findAdrCandidates` (around line 170):
  - the `nearest` CTE ranks chunks (`ORDER BY distance, source_id, ordinal`,
    `LIMIT :prefetch`, with `adrChunkPrefetch(limit) = min(limit × 8, 200)`);
  - the outer query keeps `min(distance)` per ADR;
  - projection `AdrVectorHit(sourceId, sourcePath, distance)`.
  - D1 adds `ch.ordinal` and `ch.chunk_hash` to `nearest`, plus an aggregate
    of the best chunks per ADR (for example
    `string_agg(ordinal || ':' || chunk_hash || ':' || distance, ',' ORDER BY distance, ordinal)`),
    filtered to K in Java. Byte ranges are not needed: the collector
    recomputes them.
- `SemanticRetrievalContextCollector.discoverAdrCandidatesWithDiagnostics`:
  maps hits to `AdrCandidate(sourceId, path, distance)` (line 319).
- `DocumentBodyCollector`:
  - the semantic loop (around line 397) records `SemanticHit(path, distance)`;
  - `admitWithinBudget` (line 498) computes the fair share and calls
    `contentReader.read(workspace, path, limit)`
    (`collection/collector/SecureRepositoryContentReader.java:27`), which
    returns a prefix.
  - D2 reads the file whole (the collector already does so for the Story with
    `DISCOVERY_MAX_CHARACTERS`), applies `AdrMarkdownChunker.normalize` and
    `chunk`, checks `chunk_hash`, and builds header + chunks within the share.
- `AdrMarkdownChunker` (`adr-markdown-v1`): a pure function of the content.
  Offsets are UTF-8 bytes of the normalized content, so the excerpt must cut
  on those bytes and then decode them. Chunks are at most 5,500 bytes
  including the breadcrumb, and the breadcrumb is not part of the file range.
- Capture: `repositorycontext/capture/CaptureRecordV2.java`,
  `RetrievalCaptureService.java`; harness `ai-engine/evaluations/adr_retrieval.py`.

## Offline estimate (no provider call)

Fair share replayed on the Story 0275 captures with the ADR sizes at the
pinned revisions (script kept outside the repository; same rule as
`admitWithinBudget`):

- frozen paraphrases: 15 expected ADRs admitted, 14 truncated, median 23 % of
  the file delivered;
- held-out v2: 8 admitted, 5 truncated, median 100 %.

Sections that answer the question and start after the prefix (from
headings, before any gold validation):

- ADR-080 D13 (P03) and D14 (P10);
- ADR-077 Decision (P09);
- ADR-062 §5 (P07) and probably ADR-059 §3 (P07);
- ADR-068 §3 and §5 (P12);
- ADR-069 §15 (P05);
- ADR-051 §5 and §6 (P11).

That is about 8 of 15 frozen pairs, the upper bound of the D5 gain. The
prefix baseline on the section gold will be computed after the owner
validates the gold set.

## Risks

- **Chunk hits depend on the query embedding.** The excerpt is deterministic
  for a given semantic ranking, which already decides admission.
- **The best chunk may miss the expected section** (the semantic channel
  matched another part). D5 measures this against the prefix on the same
  captures.
- **Contradictory context from Story 0243 readers.** Consumers that assume
  `TRUNCATED` means a prefix could misread an excerpt. The `EXCERPT:` reason
  and the separator make it explicit; open question Q1.
