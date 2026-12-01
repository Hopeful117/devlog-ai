# Repository Analysis — Story 0263

## Approved context and scope

This records the human-approved, targeted analysis for Source-Scoped
Non-Mutating ADR Indexing. It is not a general retrieval or Git audit.

## Current implementation

- `AdrRepositoryDocumentInventory` checks active repository source ownership,
  enumerates `ADR-*.md` under `docs/decisions`, enforces 512-document, 8 MiB and
  60-second limits, applies path/symlink checks, reads through
  `SecureRepositoryContentReader`, and records canonical source IDs and SHA-256
  hashes.
- Both inventory and per-document reads call
  `WorkspaceManager.synchronize(source, revision)`.
- `GitWorkspaceManager.synchronize` uses a shared source workspace and can
  clone/fetch and recover through destructive clean/checkout/reset operations.
- `AdrIndexingRunService.schedule` locks the freshness row, verifies its
  `ingestedRevision`, reuses or creates a revision/model-scoped generation, and
  persists coverage plus the inventory queue job.
- Existing queue workers use the inventory manifest and current revision /
  generation guards. `finalizeCoverage` checks every queued document and only
  then reconciles obsolete ADR rows.
- `AdrRepositoryBackfillJob` enumerates every active Git source at application
  startup when global indexing and global backfill are enabled.
- Existing config distinguishes ADR indexing, global backfill and semantic
  search, but has no proven source-scoped administrative trigger.

## Gap and approved direction

The inventory pipeline is revision-aware but obtains content through a mutating
shared workspace. Replace that read path with a narrow, non-mutating Git object
reader bound to a validated exact commit. Use no temporary worktree and no
general repository infrastructure.

Expose an authenticated administrative request that scopes to one project and
one source. Core authorizes and checks eligibility, flags and source membership,
reads the authoritative `ingestedRevision`, then schedules through
`AdrIndexingRunService`. The request carries no revision. The targeted path must
work with global startup backfill disabled.

## Security and failure semantics

Validate exact commit IDs and their object type; pass validated IDs/paths as
separate process arguments. Do not shell-interpolate values. Never fetch or
mutate the workspace. Symlinks, gitlinks/submodules, non-blob entries, missing
objects, process errors/truncation, invalid paths and exceeded limits fail
closed. Distinguish complete empty inventory from any inability to prove
completeness. Incomplete generations cannot finalize or delete existing rows.

Administrative authorization must include an appropriate indexing/admin
permission, project access, source/project ownership, active/eligible source,
authoritative revision, and explicit flags. Read-only context authorization is
insufficient.

## Focused tests

Use isolated real Git repositories to prove reading B while the checkout is A
and to compare HEAD, index and working tree before/after success/failure.
Exercise changed/added/deleted ADRs, absent commits/objects, symlinks,
submodules, invalid paths, command output failures and inventory limits.
Exercise auth, project/source isolation, targeted-only queueing with global
backfill off, flags, idempotence and revision races. Use PostgreSQL/pgvector
only for durable queue, locking, generation and transactional deletion tests.
Preserve existing ADR pipeline regression tests; no real provider or indexing
run.

## Explicitly out of scope

Changing the scheduler, global backfill behavior, V98, migrations without
demonstrated necessity, retrieval budgets/ranking/RRF/Knowledge Floor/selection,
semantic activation, workspace management, or a second indexing pipeline.
