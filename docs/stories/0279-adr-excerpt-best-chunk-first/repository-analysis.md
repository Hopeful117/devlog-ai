# Story 0279 — Repository Analysis

The repository is at `8c3fdc2e`: Story 0278 is merged, and ADR coverage is
`COMPLETE` at `8c3fdc2e`. The ADR files are identical to `4998762c`.

## DevLog preflight

`devlog_story_agent`, task `e48e20be-9e01-453c-9015-d6cdf8e76c9a`, pinned to
`4998762c`. Status `COMPLETED`, confidence LOW, budget truncated.

- No decision found that forbids splitting a document's share or changing the
  excerpt order.
- The full decision texts were not in the retained context, so the repository
  was checked directly (see below).

Repository checks:

- **Story 0274 D2.** Defines the fair share per document,
  `min(maxPerDocument, remaining / documents left)`. It says nothing on the
  order inside an excerpt.
- **Story 0276 D2/D3.** Define the header, the matched chunks within the
  share, and the `TRUNCATED` / `EXCERPT:` declaration. The best chunk is
  served first.
- **Story 0277 D1.** Puts the prefix first when chunk 0 is a hit. Kept by
  owner decision after D4 was not met; the report lists "split the share when
  chunk 0 is the second hit" as a candidate direction.
- **ADR-080 D14.** Requires chunks to be recomputed and hash-verified from the
  pinned file. D1 keeps this.

## Code path

- `repositorycontext/collector/AdrExcerptBuilder.build(content, adrNumber, hits, limit)`:
  - a pure function;
  - `prefixHit` selects document order;
  - allocation uses `separatorCost`, `MIN_CHUNK_CHARACTERS = 200` and
    `MAX_HEADER_CHARACTERS = 800`.
- `retrieval/collector/SemanticRetrievalContextCollector.ChunkHit(ordinal, chunkHash, distance)`:
  - hits are listed best first;
  - the distance is already available, so no query or index change is
    needed.
- `DocumentBodyCollector` (around line 609):
  - calls the builder when `devlog.retrieval.adr-excerpt.enabled`;
  - the new threshold is passed from a `@Value` beside it.
- `ai-engine/evaluations/adr_sections.py`:
  - `replay_excerpt(text, hits, limit, rule)` mirrors R0 and D1, with 0
    mismatches on 38 pairs;
  - captures carry `chunks[].distance` and ranges in `adrDiscovery.semantic`.

## Offline replay

The diagnosis script, `/tmp/s0279/diag.py`, is kept outside the repository.
It is approximate: separators are reserved conservatively.

| Corpus | D1 | R0 | S1 | S2 | S4 |
|---|---|---|---|---|---|
| Frozen (17 pairs) | 9 | 9 | 9 | 9 | 9 |
| Held-out v2 (8) | 8 | 7 | 7 | 7 | 8 |
| Held-out v3 (13) | 6 | 9 | 7 | 9 | 10 |
| Held-out v4 (13) | 12 | 12 | 12 | 12 | 12 |
| Held-out v5 (16) | 5 | 9 | 6 | 9 | 9 |

S4 threshold sensitivity on the diagnosis sets:

| Threshold | Pairs delivered |
|---|---|
| 0.0 – 0.003 | 25 |
| 0.004 – 0.005 | 26 |
| **0.006 – 0.0087** | **27** |
| 0.009 – 0.015 | 26 |
| 0.03 | 25 |

The value 0.007 was fixed before the v4 and v5 replays.
