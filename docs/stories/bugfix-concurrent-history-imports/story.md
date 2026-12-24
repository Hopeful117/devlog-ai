# Bugfix — Two overlapping history imports of one source fail with an internal error

## Status

Accepted by the human on 2026-12-24 and merged into `main` as `89fdd433`
([PR 465](https://github.com/Hopeful117/devlog-ai/pull/465)). The known
limitations below were part of the accepted result.

This is a corrective Story of the
[Agent Response Reliability Epic](../../epics/agent-response-reliability/epic.md).
It has no Story number and no DevLog registry entry; allocating one is a human
decision. Implementation was authorized by the human on 2026-12-24.

## Problem

An import checks whether each commit exists, then inserts it. When two imports of
the same source overlap, neither sees the commits the other has not yet
committed. Both insert them, and the second transaction fails with an internal
error. Imports are started by users, by agents, by the scheduled repository
synchronization, by project understanding and by event analysis.

## Cause

`GitWorkspaceManager` locks a source only while it moves the checkout. That lock
is released before the import writes to PostgreSQL, and long before the
transaction commits.

Reproduced on PostgreSQL 17 with overlapping transactions and real Git
repositories:

| Case | Result before the correction |
|---|---|
| Two imports of one source, through either `importHistory` method | The second violates `uk_project_commit_source_hash` |
| Imports of two sources of one project with the same Story number | The second violates `uq_engineering_story_project_number` |
| The checkout moves after an import resolved its revision | The import stores the Story catalogue of the other revision, without an error |

## Correction

The correction uses the transaction-scoped PostgreSQL advisory locks already used
for AI task submission. They are released only when the transaction commits or
rolls back.

- **Per source.** Both `importHistory` methods take the lock before checking
  which commits exist. `importHistory(repositoryId, revision)` takes it before
  moving the checkout.
- **Per project.** The Story catalogue synchronization takes a second lock,
  because Story numbers are unique in a project, not in a source.
- **Revision.** The catalogue is read with the existing `readPinned` guard. An
  import whose checkout has moved restores the exact revision it resolved. If the
  checkout moves again, or for a direct catalogue synchronization, the answer is
  a conflict (`409`), never a mixed catalogue.

The locks are always taken in the order source, then project. No integrity error
is caught, no constraint changes and there is no schema migration.

## Behaviour of the second import

It waits for the first one. If the first commits, the second counts its commits
as existing. If the first rolls back, the second imports everything.

This is not request idempotency: each call still runs its own import. Clients
must still not repeat an import whose outcome is unknown.

## Acceptance criteria

1. Overlapping imports of one source both succeed, through either method.
2. Commits, parents and changed files are stored once, with none missing.
3. Each result counts what that import did.
4. An import of another project does not wait.
5. Each import uses the revision it resolved, for commits and for Stories.
6. A failed import releases its locks, and a later import succeeds.
7. An unrelated integrity error is still an error.

## Known limitations

- A waiting import keeps its database connection. Behind the installed proxy it
  can exceed 60 seconds, and `sync_project_history` then reports an unknown
  outcome.
- Two sources of one project can wait for each other during the catalogue step.
  If both contain the same Story number, the last one to finish decides its title
  and path, as before.
- Registering a Story by hand at the same moment as a synchronization is not
  covered by the project lock.
- The retained installation does not have this change until a later grouped update.
