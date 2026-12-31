# Story 0325 — Answer at the Current Revision and Name Missing Files

## Status

**IMPLEMENTED on 2026-12-31, not yet accepted.** The project owner validated D1 to D3, the repository analysis and the
implementation plan. See [implementation-report.md](implementation-report.md). Not registered in DevLog.

**DevLog preflight:** one Story Agent run returned `NOT_ESTABLISHED` on a stale revision (`be39d47d`) and brought no
prior decision. Everything below was read in the repository at `47300098`, and in the logs and database (read only) of an
installation running `2a442ebe`.

## Objective

A Story Context request that names no revision is answered from the current code of the repository. A requested file that
does not exist at that revision is named to the caller and to the model before the model is called.

## Problem

`RepositoryContextAdapter.resolveRevisionScope` takes, in order: the requested revision, the Story `targetCommit`, the
target revision of the analysis behind the latest project profile, then the current revision.

"Latest project profile" is `findFirstByProjectIdOrderByGeneratedAtDescIdDesc`: it ignores the status of the analysis.
A profile is stored before the AI step, so an analysis that later fails still sets the revision of every answer.

Observed on `trading-os` on 2026-12-31:

| Fact | Value |
|---|---|
| Revision answered | `ef9552ac` (2026-09-24), from analysis `0751464e`, `TIMED_OUT`/failed on 2026-10-01 |
| Commits behind `origin/main` | 1014 |
| Freshness baseline reported at the same time | `21b1d529` (2026-08-25), a third revision |
| Requested files checked at `ef9552ac` | 4 of 4 absent, including the Story document asked about |
| Warning naming an absent file in the model input or response | none (recorded only in the internal loss ledger) |
| Result | two requests failed with `GROUNDING_MISSING_EVIDENCE` |

The same requests sent with `revision=6b7567e7` no longer failed on grounding: one completed, the other failed with
`PROVIDER_INCOMPLETE_RESPONSE`, which this Story does not address.

The revision alone does not explain every grounding failure: see Out of Scope.

## Validated decisions

1. **D1 — Default revision.** Without a requested revision and without a Story `targetCommit`, use the current revision
   of the source. The analysis target revision is no longer a source of the answered revision.
   *This changes design point 2 of [Story 0242](../0242-story-context-revision-pinning/story.md).*
   - Rejected: keep the analysis revision but skip failed analyses. `trading-os` would fall back to an August revision,
     older than today's.
2. **D2 — Missing requested file.** Name it and continue; never refuse the request. A Story may legitimately name a file
   it is about to create.
3. **D3 — Repository unreachable.** If the current revision cannot be fetched, fail with the existing source
   unavailability error. Do not fall back silently to an older revision.

## Design

### Revision

- Resolution order becomes: requested revision, Story `targetCommit`, current revision of the source.
- The result carries `revisionSource=SOURCE_CURRENT_REVISION`. `AnsweredRevision.state` then already treats the request
  as following the head (ADR-062 D15): no change to the project freshness state.
- `ANALYSIS_TARGET_REVISION` is no longer produced. The constant stays, so that stored snapshots remain readable.
- Accepted knowledge and facts still come from the last analysis. Freshness keeps saying `behind: ANALYSIS`.
- Unchanged: requested revision (fail closed on mismatch), investigation actions (pinned to the task's revision),
  documentary context, and requests with neither Story nor question, which resolve no scope today.

### Missing files

- After the revision is resolved and before the AI task is submitted, Core compares each requested file with the file
  list of that revision.
- For each absent path, Core adds `REQUESTED_FILE_NOT_FOUND:<path>` to the context warnings.
- The warning must reach the projection sent to the model and the response of `devlog_story_agent`, and must not be
  dropped by their size bounds.
- "Absent" means not in the file list. A file that is present but too large, excluded or unreadable keeps its current
  diagnostics.
- This completes the existing `QUESTION_TARGET_<n>=UNAVAILABLE` check, which the limit of eight collector diagnostics
  can drop. See [repository-analysis.md](repository-analysis.md).

## Acceptance Criteria

1. With a failed analysis as the latest project profile, a question without revision or Story is answered at the current
   head, with `revisionSource=SOURCE_CURRENT_REVISION`.
2. The same holds with a completed but older analysis.
3. A commit pushed after the last analysis is visible to the next request without a baseline refresh.
4. A requested revision and a Story `targetCommit` keep their priority.
5. A requested path absent from the resolved revision appears by name in the response warnings and in the model's input,
   on the first call, before any generation.
6. A request mixing present and absent files completes and uses the present ones.
7. A path present at the revision never produces the warning.
8. With the repository unreachable, the request fails and no AI task is submitted.

## Tests

- `RepositoryContextAdapterTest`: the resolution order, including a failed and an older analysis.
- Collector or adapter test: present, absent and mixed requested files.
- Projection test: the warning survives the bounds.
- Regression on the retrieval tests that build a scope with `ANALYSIS_TARGET_REVISION`.
- On a disposable installation: replay the two `trading-os` requests without `revision`.

## Out of Scope

- The abstention contract: an uncited `NOT_ESTABLISHED` summary is still rejected (lot 2).
- The output ceiling and `PROVIDER_INCOMPLETE_RESPONSE` (lot 3).
- Passage budget for requested files (lot 4).
- Why the `trading-os` baseline analyses failed, and automatic baseline refresh.

## Risks

- No new network dependency: `WorkspaceManager.synchronize` already fetches the source on every such request.
- That method deletes and re-clones the workspace when a fetch fails, so an unreachable host also loses the local
  clone. This exists today and is not changed here.
- Code evidence and accepted knowledge can now describe different revisions. This is already reported by freshness.
- Answers are no longer reproducible by default between two commits. A caller that needs it passes `revision`.
