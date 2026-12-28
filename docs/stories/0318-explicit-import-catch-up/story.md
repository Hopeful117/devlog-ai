# Story 0318 — An Explicit Import Brings DevLog Up to Date

## Status

**ACCEPTED — 2026-12-28 by the human project owner**, with decisions D1 to D3 as proposed and the limitations listed
below, including that neither the installed application nor a real embedding provider was tried. Delivered in PR #501.
Not released, and not registered in DevLog.

- **Epic:** [Mémoire toujours à jour](../../epics/living-project-memory/epic.md), Story S1.
- **Base revision:** `10efab97` (`origin/main`).
- **DevLog preflight:** `DEVLOG_CONTEXT_ERROR`. No DevLog tool is available in this session. Every statement below
  comes from reading the repository, or from a test named in the verification record.

## Objective

After a successful import of the default branch, DevLog knows that it has caught up, and the enabled indexes follow.
Starting a failed ADR index again really starts it again.

## Problem

**An import does not count as catching up.** `sync_project_history` calls
`POST /api/v1/project-history/repositories/{id}/imports`. It stores the commits and the Story catalogue, then stops.
Only `RepositorySyncJobExecutor` calls `recordIngestedRevision`, and only the repository detector creates its jobs. With
the detector disabled, as on the retained installation, the ingested revision never moves, however many imports succeed.
ADR indexing reads that revision, so it keeps working on the old one.

**A failed ADR index cannot be restarted.** For the same revision, `CorpusIndexingRunService` returns the `INCOMPLETE`
candidate unless `retryFailed` is true. `AdrIndexingAdminService` passes `false` for ADRs and `true` for Stories. The
caller receives `ACCEPTED`, but nothing runs.

## Design

### The import advances the checkpoint

When the import request names no revision, Core resolves the default branch. After that import commits:

1. Record the resolved revision as observed, through `ProjectFreshnessService`. This also creates the row for a new project.
2. Check that the previous ingested revision is an ancestor of the new one, through the commits and parents just stored.
3. Record the ingested revision. The existing event then updates the enabled indexes.

No second fetch is made: the revision is the one the import resolved. The observation and the ingestion are written
only by `ProjectFreshnessService`, as today.

Steps 2 and 3 run under the import lock of the source, in one transaction. The sync job uses the same guarded path. An
older import that finishes late therefore cannot move the checkpoint backwards.

### The answer says what happened

The import result gains one field, `checkpoint`:

| Value | Meaning |
|---|---|
| `ADVANCED` | DevLog now represents this revision |
| `UNCHANGED` | It already did, or a newer revision is already recorded |
| `NOT_APPLICABLE` | A revision was named, so the checkpoint was left alone |
| `DIVERGED` | Git history was rewritten; the commits are stored, the checkpoint is not moved |
| `FAILED` | The commits are stored, but the checkpoint could not be written; importing again is safe |

Existing fields do not change. The descriptions of `sync_project_history` and `docs/mcp-tools.md` explain the field.

### An explicit start retries

`AdrIndexingAdminService.schedule` passes `retryFailed=true` for ADRs too. A `PENDING` or running candidate is still
returned as it is, so a repeated call creates no second run. The automatic update after an import keeps `false`: it does
not retry a failure on the same revision.

Unchanged chunks are still reused, and the budgets, quota and content guard still apply.

## Consequence to accept

On an installation with ADR indexing enabled, **an explicit import can now send changed ADR chunks to the embedding
provider**. Today only the detector causes this. Nothing is sent when ADR indexing is disabled, and Story
indexing keeps its own switch.

## Decisions for the owner

1. **D1 — Accept that consequence for ADRs.** *Proposed:* yes. The alternative is to advance the checkpoint without
   updating the index, which leaves the two out of step again.
2. **D2 — Only the default branch counts.** *Proposed:* an import of a named revision, even the default branch by name,
   never moves the checkpoint. This stays simple and cannot mark an old commit as current.
3. **D3 — Report, do not repair, a rewritten history.** *Proposed:* yes. Repair is outside this epic.

## Acceptance criteria

- **AC-1** With the detector disabled, an import without a revision advances the observed and ingested revisions to the
  resolved commit, for an existing project and for a new one.
- **AC-2** With ADR indexing enabled, that import schedules one ADR generation at that revision. With it disabled, it
  schedules nothing.
- **AC-3** An import of a named revision changes neither checkpoint nor index.
- **AC-4** Two overlapping imports, or an import and a sync job, leave the newest revision recorded.
- **AC-5** A diverged history stores the commits, keeps the checkpoint and returns `DIVERGED`.
- **AC-6** If the checkpoint write fails, the commits remain stored, the answer is `FAILED`, and a new import repairs it.
- **AC-7** An explicit ADR start on an `INCOMPLETE` generation creates a new one. On a pending or complete one, it does not.
- **AC-8** An active index stays usable while the new one is built.
- **AC-9** Access rules do not change: owner or configured agent only.
- **AC-10** No analysis, AI task or proposal is created. No migration is needed.

Tests: unit tests for each value, and PostgreSQL integration tests with real Git repositories for AC-1 to AC-8, using a
fake embedding provider. The full backend and MCP suites pass.

## Implementation record — 2026-12-28

- `RepositoryCheckpointService` is the only caller of `recordIngestedRevision`. `ExplicitHistoryImportService` runs the
  import, lets it commit, then updates the checkpoint. The REST route returns the new `checkpoint` field.
- **Change from the first design:** ancestry is read from the stored commit graph, not with Git. The check then runs
  inside the lock without depending on a working copy that another operation may move or rebuild. The sync job also keeps
  its Git check before importing.
- A sync job that finds a newer revision already recorded ends as completed.
- An inactive source is refused before any import, as before.

### Verification

- `ExplicitHistoryImportPostgresIntegrationTest`: 12 tests with real Git repositories and PostgreSQL 17, detector
  disabled, covering AC-1 to AC-8. The embedding client is a mock and is never called.
- AC-9: existing HTTP access tests. AC-10: the same 12 tests find no AI task or analysis, and no migration was added.
- Backend: 2,681 tests, no failure, 5 reported as skipped. MCP server: 262 tests, no failure. The backend suite was run in parts,
  because the machine was too slow for one run.
- Not checked: the installed application, a real embedding provider, and the time taken on a very long history.

## Known limits

- Someone must still ask for the import until Story S4 of the epic.
- Failed sync jobs and visible failure causes belong to S2.
- Understanding and event analyses also import commits. They do not move the checkpoint, as today.
- The retained installation gets this only with a later application and Operations version.

## Out of scope

Enabling the detector, any indexing or provider call on a real installation, publication, deployment, registry changes
and Story semantic search.
