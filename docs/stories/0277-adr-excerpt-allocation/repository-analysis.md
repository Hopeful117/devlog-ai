# Story 0277 — Repository Analysis

Repository at `92d20a96`. ADR coverage `COMPLETE` at `0526f34e` (generation
`10c9d359…`, 85/85 ADRs, 244 chunks); ADR files are identical at `92d20a96`.

## DevLog preflight

`devlog_story_agent`, task `ee4c7d2f-e60e-4d8c-9592-f63fe762506b`, pinned to
`0526f34e`:

- `COMPLETED`, confidence LOW, freshness `PARTIALLY_FRESH`;
- budget truncated.

It confirmed the Story 0276 D2 behaviour: Status header plus matched chunks,
prefix fallback when the best hit is chunk 0, best chunk served first. It
found no accepted decision that fixes the split between the prefix and the
matched chunks. Repository check: ADR-063 §42.7 (bounded, deterministic
truncation; `TRUNCATED` reused) and ADR-080 D14 (indexed text is never
evidence) are both unaffected by D1–D3.

## Code path

- `repositorycontext/collector/AdrExcerptBuilder.build` currently:
  - returns empty when `hits.getFirst().ordinal() == 0`;
  - skips any other hit with `ordinal <= 0`;
  - allocates the share best-first.

  D1 changes these two lines of logic: chunk 0 becomes a range `[0, end of
  chunk 0]`, served first.
- `DocumentBodyCollector.admitWithinBudget`: the excerpt is attempted for a
  non-main ADR read `TRUNCATED` with hits; D2 adds the switch there.
- `AdrDiscoveryTrace.ChunkTrace(ordinal, distance)`: D3 adds `start` and
  `end`. The collector already recomputes the chunks, so their ranges are
  available. Ranges come only from hash-verified chunks; others keep `-1`.
- Harness: `ai-engine/evaluations/adr_sections.py` (variants `EXCERPT`,
  `PREFIX`); D3 adds `R0` and `D1` replays.

## Offline replay

The replay scripts are kept outside the repository. The Java chunker dumped
the character ranges of the 244 chunks at `0526f34e`, and a Python replica of
`AdrExcerptBuilder` was run on the 36 Story 0276 captures:

- 25/25 excerpt ranges identical to production;
- section delivered@5 identical (frozen 0.471, held-out v2 0.875).

Rule comparison: see story.md. Admitted ADRs with chunk 0 among their two
hits: 62. The distance gap between the two hits is often small: 15 below
0.0101.
