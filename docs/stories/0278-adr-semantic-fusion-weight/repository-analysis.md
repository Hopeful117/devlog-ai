# Story 0278 — Repository Analysis

Repository at `cffdb04e`. ADR coverage `COMPLETE` at `f588d2f4` (ADR files
unchanged since).

## DevLog preflight

`devlog_story_agent`, task `ae2b1eb1-c1b6-4f11-8762-d493d0aa75d8`, pinned to
`f588d2f4`:

- `COMPLETED`, confidence LOW, budget truncated.

Findings:

- ADR-080 D8 fixes RRF with k = 60 over independently ranked channels.
- Story 0273 recorded equal weights (1.0/1.0) as the configuration in use and
  lexical depth 3.
- `RetrievalFusionService` already takes configurable lexical and semantic
  weights.

No accepted decision makes equal weights a constraint or forbids a higher
semantic weight. Repository check of ADR-080 D8: it prescribes RRF and k, not
the channel weights.

## Code path

- `repositorycontext/ranking/RetrievalFusionService`:
  - `lexicalWeight` and `semanticWeight` come from
    `devlog.retrieval.fusion.{lexical,semantic}-weight` (1.0);
  - `fuseReferences` normalizes by `(lexicalWeight + semanticWeight)/(k+1)`
    and rounds half-up to 0–100.
- **Shared service.** It is used both by `DocumentBodyCollector` (ADR fusion,
  around line 445) and by `DeterministicEvidenceRanker` (general evidence
  ranking). A global weight change would alter the normalized scores of
  every evidence item. D1 therefore adds ADR-specific weights, passed
  explicitly to the ADR fusion call (for example a `fuseReferences` overload
  taking weights).
- Collector order:
  - category priority, then fused score;
  - then eligible lexical position (Story 0275: ineligible hits are not
    candidates);
  - then ADR number.

## Offline replay

The replay script is kept outside the repository. It mirrors the
normalization, half-up rounding and tie-breaks, and reproduces 49/49 admitted
lists of the Story 0277 captures.

Two replica bugs were found and fixed before the comparison:

- missing rounding;
- tie-break on the full lexical list instead of the eligible one.

Both are documented so that the D2 harness condition implements the exact
rule.
