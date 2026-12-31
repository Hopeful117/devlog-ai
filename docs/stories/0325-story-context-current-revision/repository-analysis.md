# Repository Analysis — Story 0325

Status: **approved by the project owner on 2026-12-31**. Read at `47300098`; runtime facts from an installation running `2a442ebe`.

**DevLog preflight:** Story Agent task `7dac3d25`, pinned to `47300098`, ended `FAILED`
(`PROVIDER_INCOMPLETE_RESPONSE`). No DevLog context was used. Obsidian was unavailable.

## Correction to the Story

The Story said nothing names an absent file. In fact:

- `ContextLossLedger.requestedFileOutcomes` records `REQUESTED_FILE_NOT_FOUND`; it was present in the context snapshot of
  the three failed tasks. It is not in the model projection or the response.
- `RepositoryStructureCollector.recordDiscoveryOutcome` (Story 0283) already emits `QUESTION_TARGET_<n>=UNAVAILABLE`.
- That warning was lost. `RepositoryContextEngine.collectCandidates` keeps at most `MAX_COLLECTOR_DIAGNOSTICS = 8`
  collector warnings (Story 0271 D2). Task `44e4ae92` holds exactly eight, all `QUESTION_DISCOVERY_*` counters.

## Revision: what changes

`RepositoryContextAdapter.resolveRevisionScope` is the only place to change; `analysisTargetRevision` and
`analysisRepository` become unused there.

| Path | Effect |
|---|---|
| Story Agent and canonical context, with a question or a Story without `targetCommit` | Now answered at the current head |
| `getEngineeringContext` with a Story without `targetCommit` | Same change |
| Requested revision, Story `targetCommit`, documentary context | Unchanged |
| No Story and no question | Unchanged: no scope; collectors already read the current head |
| Investigation actions | Unchanged: pinned to the task's revision |
| Freshness (`AnsweredRevision`) | Already handles `SOURCE_CURRENT_REVISION` |
| Idempotent retry after a push | The operation digest holds the requested revision, not the resolved one: same task returned |

## Missing files: what the design must respect

- Compare against the files of the revision, not the scanner result: the scanner skips oversized, non UTF-8 and excluded
  files, which would be reported absent.
- The existing check only matches a target as a directory prefix; it must also match the exact path.
- `createGuidance` keeps only 10 requested files. All requested files must be checked.
- The warning must not compete for the 8 diagnostic slots.
- The existing check runs only for question-driven requests; the new one must run whenever a revision is resolved.

## Tests

- `RepositoryContextAdapterStoryAwareCandidateTest` (around line 220) asserts that the analysis baseline is synchronized.
  It states the old behavior and must be rewritten.
- `RepositoryContextAdapterTest`: resolution order with a failed and an older analysis.
- `RepositoryContextEngineTest` (line 468) asserts the cap of 8; keep it, and add that a missing-file warning survives.
- `RepositoryRevisionScopeTest`, `AnsweredRevisionTest`, `SemanticAdrCandidateOmissionTest`: use the constant, which stays.

## Risks

1. **Semantic ADR and Story discovery may be omitted more often.** `SemanticRetrievalContextCollector.usableGeneration`
   returns `COVERAGE_REVISION_MISMATCH` when the indexed corpus differs from the corpus at the answered revision. At the
   head this happens whenever those documents changed since indexing. Lexical discovery still works. The warning that
   says so is itself subject to the cap of 8.
2. Code evidence may be newer than accepted knowledge; freshness reports `behind: ANALYSIS`.
3. A new head means a rebuild of the revision-keyed lexical index.

## Not verified

- Whether the projection or response size bounds can drop a context warning.
- The effect of D1 on `StoryChangeBriefingServiceImpl` for Stories without `targetCommit`.
- How often the ADR corpus differs from its indexed generation on a real installation.
- No test was run.

## Recommendation

Proceed. D1 to D3 stand. Accept risk 1 for this Story and keep re-indexing separate. Complete the existing missing-file
check instead of adding a second mechanism.
