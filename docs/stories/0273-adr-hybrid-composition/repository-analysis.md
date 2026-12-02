# Story 0273 — Repository Analysis

Analysed at `origin/main` `7db64d019bdf834082dbe79bf7a2a4f994c96211` on
2026-12-02.

## DevLog preflight

`devlog_story_agent` (revision `7db64d01`, key
`story-0273-composition-preflight-1`, task `01298687…`): `COMPLETED`,
confidence `LOW`; the bodies of the requested files were truncated. It
identified Story 0260 as related and confirmed the budget values from the
Story 0272 report, but could not name a governing ADR for the lexical scoring,
the RRF parameters or the budget. It also showed the ADR semantic warning at
`7db64d01` (coverage still at `8d222f4c`). Everything below comes from direct
repository reading.

## 1. Lexical discovery (`AdrDocumentDiscoveryIndex`)

- `search(question)`: tokenizes the question (stop words removed), and for
  every query term adds `idf × (1 + log tf) / sqrt(termCount)` to each ADR
  containing it. **Every ADR with at least one shared term is returned**,
  sorted by relevance, with no limit or threshold.
- Story 0260 (status "implementation complete — product observation
  pending") fixed this: "all matching paths can enter the existing document
  admission step. Do not impose a new selected-document quota." Safety limits
  (512 ADRs, 8 MiB, 60 s) bound the index build, not the result.

## 2. Fusion (`RetrievalFusionService.fuseReferences`)

- RRF: `w_l/(k + rank_l) + w_s/(k + rank_s)`, normalized to 0–100 against
  the maximum, rounded to an integer. k = 60 (passed by
  `DocumentBodyCollector`), weights `devlog.retrieval.fusion.lexical-weight`
  and `semantic-weight` (default 1.0).
- Returns an empty map when the semantic list is empty (lexical order then
  stays as today).
- `DocumentPriorityComparator` sorts ADRs by the fused score, then lexical
  relevance, then ADR number.

## 3. Admission (`DocumentBodyCollector`)

- `docCandidates.sort(priorityComparator)`, then
  `limit(max-selected = 5)`, then a budget loop:
  `effectiveMaxPerDoc = min(4000, remaining)`; the reader returns the file
  truncated to that size; `remaining -= text.length()`; skipped or
  unavailable reads are dropped with a log line.
- Arithmetic: 3 truncated ADRs fit in 12,000 characters. Observed in the
  Story 0272 captures: 1 ADR in 6 questions, 2 in 13, 4 in 1. ADR files at
  `8d222f4c` range from 2.4 to 22 KB, far below the reader limit
  (`devlog.collection.max-file-size`, 1 MiB). **Cause unknown**; the backend
  logs of the run were lost on container recreation. Story 0273 D1 traces it.

## 4. Data from Story 0272 used for the design

- Semantic distances: expected ADRs mean 0.278 (0.135–0.385); unexpected mean
  0.341 (0.213–0.398); `max-distance` 0.4.
- Paraphrase first-result accuracy: semantic 11/12, lexical 1/12.
- Fused scores in P01: 94, 91, 91, 90, 86 for the top 5; the semantic
  top-1 (ADR-004) was 6th.

## 5. Tests touching the area

`DocumentBodyCollectorTest` (fusion, cap, Story 0271/0272 cases),
`RetrievalFusionServiceTest`, `DocumentPriorityComparatorTest`,
`AdrDocumentDiscoveryIndexTest`, `SemanticAdrCandidateOmissionTest`,
`ComposeRetrievalDefaultsTest`.

## 6. Conflicts and risks

- **Story 0260:** bounding the lexical *candidate set* would reverse its "no
  new selected-document quota" decision. D2 bounds only the *fusion input*;
  every lexical match stays an admission candidate. The owner decides (P1).
- **ADR-079:** budget values are out of scope; if D1 finds the shortfall is a
  defect in applying the budget, the fix stays within the existing values.
- **ADR-080 D6:** the semantic floor (D3) uses distance only to reserve an
  admission slot, never to change trust tiers.
- **Evaluation validity:** the gold set is frozen; re-using it on a changed
  system is the intended comparison, but 24 questions remain a signal, not a
  proof.
