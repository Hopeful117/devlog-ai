# Implementation Plan — Story 0325

Status: **approved by the project owner on 2026-12-31**. Base: `origin/main` `47300098`. Java Core only: no AI Engine, MCP, frontend or
database change.

## Two differences with the approved documents

- **P1 — A separate presence check.** The analysis recommended completing the `QUESTION_TARGET_<n>` check. That check
  sees only 10 files, names them by index, matches directory prefixes and runs only for questions. The presence check
  therefore goes where the revision is resolved. `QUESTION_TARGET_<n>` and the loss ledger are left unchanged.
- **P2 — A bound on named files.** `files` has no maximum. At most 32 absent paths are named, followed by
  `REQUESTED_FILES_NOT_FOUND_OMITTED=<n>`.

## Steps

### 1. Default revision (D1, D3)

`projectcontext/RepositoryContextAdapter.java`

- `resolveRevisionScope`: pass only the Story `targetCommit` to `WorkspaceManager.synchronize`; `null` means the current
  head. The source is `SOURCE_STORY_TARGET` or `SOURCE_CURRENT_REVISION`.
- Remove `analysisTargetRevision` and the `AnalysisRepository` dependency.
- Keep `RepositoryRevisionScope.SOURCE_ANALYSIS_TARGET` for stored snapshots.
- D3 needs no new code: the failed fetch already propagates before any task is created. A test fixes this.

### 2. Missing requested files (D2)

- `repositorycontext/RepositoryRevisionScope.java`: add `missingRequestedFiles` (never null). Keep a constructor with
  the current arguments so that other callers do not change.
- Adapter: after the revision is resolved, check **every** requested file in the checked-out workspace, under
  `readPinned`. Use the existing path normalization, do not follow symbolic links, and never read outside the workspace:
  a path that would leave it counts as absent. An existing directory counts as present.
- `repositorycontext/RepositoryContextEngine.compose`: add `REQUESTED_FILE_NOT_FOUND:<path>` to the context warnings
  directly, not to the collector diagnostics. They are then outside the cap of 8 and inside the context digest.
- `filterByStoryScope` already copies the warnings.

Requests that resolve no revision (no Story, no question) get no check. The Story Agent always sends a question.

### 3. Tests

| Test | Case |
|---|---|
| `RepositoryContextAdapterStoryAwareCandidateTest` | Rewrite the baseline case: the head is used; failed and older analyses are ignored |
| `RepositoryContextAdapterTest` | Order: requested, Story target, head. Fetch failure propagates |
| Adapter, temporary directory | Present, absent, mixed, directory, `../`, symbolic link, more than 10 files, more than 32 absent |
| `RepositoryContextEngineTest` | Missing-file warnings survive eight collector diagnostics; the cap stays 8 |
| `StoryContextAgentProjectionV1` tests | The warning is in `freshness.warnings` and `accounting.warnings` |
| `DevLogStoryAgentService` tests | Unreachable source: failure, no AI task |
| Constructor users | Update the three direct `new RepositoryContextAdapter(...)` and the two `@InjectMocks` tests |

### 4. Verification

Run one suite at a time, with `MAVEN_OPTS=-Xmx768m`:

1. the focused tests above;
2. `./backend/mvnw -pl backend -am clean verify -B`;
3. `git diff` review against this plan.

### 5. Documentation

Search the MCP tool descriptions, `AGENTS.md` and `docs/` for the old resolution order; correct what describes current
behavior. Past Story documents stay as written. Add a short note in Story 0242 pointing to this decision. Then write the
implementation report.

## Acceptance criteria coverage

| Criteria | Step |
|---|---|
| 1 to 4 | 1 |
| 5 to 7 | 2 |
| 8 | 1, tests |

## Not in this plan

- Replaying the two `trading-os` requests on a disposable installation needs a model provider. It will be proposed
  separately after the tests pass.
- Commit, push and pull request need explicit authorization. Work happens on a new branch in this worktree.
- Re-indexing, and lots 2 to 4.
