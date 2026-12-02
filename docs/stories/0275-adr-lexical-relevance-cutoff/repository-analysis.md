# Story 0275 — Repository Analysis

Branch base `5a837749` (Story 0274, stacked). DevLog preflight
(`devlog_story_agent`, task `e0322556-3b1b-436e-8d0b-a6cce56e3e6e`):
`COMPLETED`, confidence LOW, freshness `PARTIALLY_FRESH`; it did not retain
the lexical index and contributed no decision. Everything below comes from
repository evidence.

## Lexical index (`AdrDocumentDiscoveryIndex`, Story 0260)

- Inverted index over complete ADR text at the pinned revision; terms are
  NFKC-lowercased `[\p{L}\p{N}]{2,}` tokens minus a fixed English/French
  stop-word list.
- Score per ADR: Σ over distinct question terms present of
  `log1p((N − df + 0.5)/(df + 0.5)) × (1 + ln tf) / sqrt(termCount)`, reported
  as an integer ×1000. Every ADR matching at least one term is returned,
  score-descending, path tie-break.
- `Hit(path, adrNumber, relevance)` carries no matched-term information.

## Governing decisions

- **Story 0260:** "all matching paths can enter the existing document
  admission step. Do not impose a new selected-document quota." D1 changes
  the first sentence for question-driven requests with a live semantic
  channel; it adds no selected-document quota.
- **ADR-085 §3:** discovery deterministic and bounded; candidate-count limits
  must be explicit; "does not prescribe a specific query-scoring formula …
  or ranking algorithm". D1 is compatible.

## Composition path (`DocumentBodyCollector`, Stories 0273–0274)

Lexical hits → candidates; RRF on lexical top 3 + semantic hits; priority
order (fused score, lexical relevance, ADR number); five slots; fair-share
budget; semantic floor. Semantic hits come from
`SemanticRetrievalContextCollector.discoverAdrCandidatesWithDiagnostics`,
which reports an omission reason when the channel did not run (Story 0271).

## Offline replica

An ad hoc Python replica (not committed) of the index scoring and the
composition reproduced 32/32 lexical rankings and 32/32 admitted sets of the
Story 0274 captures at `c51279f3`. Results in the Story table.

Negative questions under the 50 % rule:

| Question | Remaining match | Reason |
|---|---|---|
| N01 colours/theme | none | 2 of 6 terms at best |
| N02 on-call rotation | ADR-072 (3/5 terms) | generic terms "call", "operations", "team" |
| N03 parking | none | 1 of 4 terms |
| N04 app-store releases | semantic ADR-084 (0.395) | semantic channel, out of scope |

## Affected files (expected)

- `repositorycontext/AdrDocumentDiscoveryIndex.java`: `Hit` gains
  `matchedTerms`, `SearchResult` gains `questionTerms`.
- `repositorycontext/collector/DocumentBodyCollector.java`: eligibility
  filter (D1, D2), trace fields (D3).
- `repositorycontext/AdrDiscoveryTrace.java`, `capture/CaptureRecordV2.java`.
- `application.properties`, `docker-compose.yml`,
  `ComposeRetrievalDefaultsTest`.
- `ai-engine/evaluations/adr_retrieval.py`: read `lexicalEligible`, add a
  "HYBRID without cut-off" reconstruction where possible.
- New held-out set v2 manifest and its lint test.
