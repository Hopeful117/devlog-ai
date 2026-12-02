# Story 0271 — Repository Analysis

Analysed at `origin/main` `e38e716367b06e53e6ef967a352c0c36e397c497` on
2026-12-02.

## DevLog preflight

`devlog_story_agent` (pinned to `e38e7163`, idempotency key
`story-g10-adr-revision-preflight-1`, task `8524f8a3…`): `COMPLETED`,
confidence `LOW`, freshness `STALE`/`PARTIALLY_FRESH`, revision `CONSISTENT`,
60 of 1,230 candidates selected, context truncated. The bodies of the four
requested files were skipped for budget, so DevLog could not establish the
revision precedence. It pointed to ADR-063 and ADR-085 and to
`DevLogStoryAgentService` diagnostics as a possible seam. Everything below
comes from direct repository reading; DevLog contributed only the relevant
ADR set.

## 1. Revision resolution

`projectcontext/RepositoryContextAdapter.resolveRevisionScope` (lines ~210–252):

1. no Story, no pin and no question → no scope (`null`);
2. pinned `revision` → workspace synchronized at that exact commit, otherwise
   fail closed; `REQUESTED_REVISION`;
3. otherwise `firstNonBlank(story.targetCommit, analysisTargetRevision(snapshot))`:
   `STORY_TARGET_COMMIT`, then `ANALYSIS_TARGET_REVISION`;
4. otherwise the source's current revision, `SOURCE_CURRENT_REVISION`.

`analysisTargetRevision` reads the target revision of the analysis behind
`snapshot.latestProjectProfile()`. For `devlog-ai` that is the baseline
analysis `02e5807e…` at `d5a12ce5` (2026-11-28).

The order was set by **Story 0242** (§Design 2), status *implemented, human
acceptance pending*; DevLog `REGISTERED`. Its motivation was campaign
reproducibility: the profile revision anchors trusted knowledge.

Consequences:
- a Story with a `targetCommit` (`COMPLETED` Stories) analyses at that commit;
- an `IN_PROGRESS` Story, or no Story, analyses at the baseline revision until
  the baseline is refreshed;
- a revision written only in `question` or `guidance` is ignored. This is
  the mechanism of anomaly A (agent-response-reliability Epic, campaign
  2026-12-01: requested `4e0391d7` in guidance, analysed `d5a12ce5`).

## 2. ADR discovery channels

Both are driven from `repositorycontext/collector/DocumentBodyCollector`
(`questionDriven` when `request.question()` is not blank).

| Channel | Entry point | Omission behaviour |
|---|---|---|
| Lexical | `AdrDocumentDiscoveryIndex.search(scope, workspace, question)` | `SearchResult.omitted(reason)`; reasons include `QUESTION_OR_REVISION_SCOPE_UNAVAILABLE`, `PINNED_SCOPE_MISMATCH` and index-build reasons. `DocumentBodyCollector` **only logs** it (`log.warn`, line ~303). |
| Semantic | `SemanticRetrievalContextCollector.discoverAdrCandidates(request)` | Returns `List.of()` for: flag off, no question, no revision scope, no coverage repository, coverage absent, status ≠ `COMPLETE`, revision ≠ coverage revision, model, space or chunker mismatch, content guard hit, embedding unavailable or incompatible, vector query failure. **No reason** is returned; only some branches log. |

Fusion: `retrievalFusionService.fuseReferences(lexical, semantic, 60)` (RRF).
A semantic hit on an existing candidate calls `withQuestionDiscovery(0)`, and
a new semantic candidate is built with the same flags as a lexical one. **The
channel is not recorded** on `DocumentCandidate` or on the resulting evidence.

ADR-085 §2: deduplication must not erase which discovery mode or relationship
made a document eligible. ADR-080 D6: similarity never changes trust. ADR-080
D7: graceful degradation "logs a bounded warning".

## 3. Warning and diagnostic paths

- `RepositoryContext` carries `warnings` (`List<String>`). `RepositoryContextEngine`
  adds, for example, `REPOSITORY_CONTEXT_BUDGET_APPLIED`; enrichers add
  `CONTENT_ENRICHMENT_*`.
- `RepositoryContextCollector.collect` returns only `List<RepositoryEvidence>`,
  so a collector has no direct warning channel today. `DocumentBodyCollector`
  will need one: a collector-level diagnostics extension, or a side channel on
  the request (implementation decision, see the plan).
- `EngineeringContextContractMapper` emits the contract `metadata.warnings`
  (for example `PROJECT_CONTEXT_STALE`).
- `StoryContextAgentProjectionV1` copies `freshness.warnings` and computes
  `revisionConsistency` (`MISMATCH` when the evidence revision differs from
  the freshness revision, with `revisionMismatch`).
- Observed live: the unpinned run showed `MISMATCH` (`d5a12ce5` vs
  `e38e7163`), but nothing about the ADR channels.

## 4. `get_engineering_context`

- MCP: `mcp-server/.../tool/EngineeringContextTool.getEngineeringContext(projectSlug, intent, files, storyId)`.
- REST: `GET /api/v1/projects/{projectSlug}/engineering-context` with
  `intent`, `files` and `storyId` (`EngineeringContextController`).
- Core: `EngineeringContextFacadeImpl.getEngineeringContext` calls
  `buildRepositoryContext(projectId, intent, projectContext, files, storyId)`:
  no question, no revision. So `questionDriven=false`, and neither ADR
  discovery channel runs.
- The canonical path, `getCanonicalEngineeringContext(…, question, revision, queryTerms)`,
  already supports both. It returns `CanonicalEngineeringContext`, whose
  `context()` is the same `EngineeringContext` contract type.

## 5. Tests touching the area

- `SemanticRetrievalContextCollector` tests (Story 0269/0270 ADR candidate
  tests), `DocumentBodyCollector` tests, `AdrDocumentDiscoveryIndex` tests,
  RRF fusion tests.
- `RepositoryContextAdapter` revision-scope tests (Story 0242).
- `EngineeringContextControllerWebMvcTest` / facade tests; MCP
  `EngineeringContextToolUnitTest`; `DevLogStoryAgentToolTest`.
- `StoryContextAgentProtocolV1Test` (projection contract).

## 6. Conflicts and risks

- **No ADR conflict found.** D1–D5 add diagnostics and provenance; pinning,
  the coverage check and fusion order are unchanged.
- **Story 0242 is not accepted.** Keeping its order (P1 recommended) doesn't
  reopen it. Changing it would.
- **Contract additions.** New warning codes and the `discoveryChannels`
  metadata key are additive. Consumers that validate a closed warning
  vocabulary must be checked (projection `warnings` is copied as is).
- **Privacy.** Warnings must not contain question text, chunk text or matched
  patterns (Story 0270 D6). SHAs and reason codes only.
