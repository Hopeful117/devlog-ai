# Story 0263 — Source-Scoped Non-Mutating ADR Indexing

## Workflow record

**TECHNICALLY ACCEPTED — 2026-12-26 by the human project owner.**

Recorded under decision D3 of the [epic closure
review](../../investigations/revue-cloture-agent-response-reliability.md), from existing
evidence only.

- **Evidence:** the registry records completion at `3a2e0c54`.
- **Limits:** on the installation, the last indexing failed (`ADR Git object operation
  failed`, revision `e51a90cb`), so coverage is `INCOMPLETE`.
- **Functional validation:** not established on the current installation.
- **DevLog registry:** `COMPLETED`, unchanged by this decision.

Earlier status, kept as history:

Requirements, Repository Analysis, and Implementation Plan were approved by the
human in the implementation mission. Implementation is explicitly authorized.
DevLog lifecycle registration and transition are tracked separately; this
artifact does not claim Story acceptance.

Linked to the open [Agent Response Reliability Epic](../../epics/agent-response-reliability/epic.md).

## Goal

Allow an explicitly authorized administrator to queue ADR indexing for exactly
one eligible repository source at its authoritative `ingestedRevision`, while
reading Git objects without mutating the shared repository workspace.

## Requirements

1. Verify project access, source ownership by that project, active/eligible Git
   repository status, administrative indexing permission, and relevant flags.
2. Determine `ingestedRevision` in Core. Never accept a client-supplied target
   revision. Require an exact commit object equal to the authoritative revision;
   reject branches, tags, and arbitrary Git expressions.
3. Inventory ADR paths and read contents exclusively from that commit's tree and
   blobs. Do not use `WorkspaceManager.synchronize` for this inventory/read
   path. Do not fetch, clone, checkout, reset, clean, or otherwise mutate the
   shared workspace or synchronization checkpoints.
4. Bound enumeration and reads by the existing document-count, byte, and time
   limits; preserve path validation, canonical source identity, provenance,
   and document hashes.
5. Explicitly handle invalid paths, symlinks, submodules, non-regular blob
   entries, missing Git objects, failed/truncated Git output, and limit/time
   failures. Never follow a symlink or submodule outside the authorized commit.
6. Distinguish a successfully established absence of ADR documents from an
   inability to enumerate/read the repository. Partial or failed inventory
   never creates complete coverage or permits deletion reconciliation.
7. Provide an explicit source-scoped administrative trigger. Prefer an existing
   mechanism only if it enforces all requirements; otherwise expose a minimal
   REST endpoint following project conventions, with `202 Accepted` for
   successful asynchronous scheduling.
8. The trigger determines the target revision in Core and reuses
   `AdrIndexingRunService`, the existing manifest, durable queue, retries,
   generations, workers, idempotence and transaction guards. No second
   pipeline.
9. Distinguish ADR indexing enablement, administrative trigger enablement,
   global startup backfill, and semantic search enablement. The targeted
   trigger must work with global backfill disabled, subject to explicit
   targeted-operation flags; all remain disabled by default.
10. Preserve stale-generation rejection, coverage finalization and deletion
    reconciliation only after complete coverage. Handle a revision change
    between request and scheduling without creating an incoherent generation.
11. No change to V98, budgets, document cap, Knowledge Floor, ranking/RRF,
    selection, retention policy, or general scheduler. No migration absent a
    demonstrated substantive necessity.

## Acceptance Criteria

- A real test repository positioned at revision A can be inventoried/read at
  authorized commit B, with inventory and contents exclusively from B.
- HEAD, index, working files, and synchronization checkpoints remain unchanged
  on success and failure.
- Missing objects, invalid revision/path, symlink/submodule/non-blob entries,
  failed/truncated output, and exceeded limits fail explicitly or produce
  incomplete coverage; none can complete coverage or delete existing docs.
- Administrative requests require authentication, appropriate administrative
  indexing permission, project access, source/project membership, eligible
  source, authoritative revision, and required flags.
- Client input cannot select a revision. A successful request returns 202 with
  the generation/processing identity and authoritative revision.
- The trigger queues work for only the requested source, even when global
  startup backfill is disabled; no other source receives work.
- A revision change during request/schedule cannot create a generation for a
  non-authoritative revision.
- Existing durable pipeline, idempotence, retries, stale-work rejection,
  transaction guards, complete-coverage checks, and deletion semantics pass
  targeted regression tests.
- No live embedding, real provider call, semantic activation, actual backfill,
  workspace mutation, scheduler change, migration, or external repository
  synchronization occurs.

## Scope

Non-mutating exact-commit ADR inventory/content reads and one source-scoped
administrative queue trigger. No temporary worktree, general repository
manager, global scheduler change, second indexing pipeline, or retrieval policy
change.

## Approved Repository Analysis

- `AdrRepositoryDocumentInventory` currently authorizes project/source and
  enforces the ADR filename rule, limits (512 documents, 8 MiB, 60 seconds),
  path/symlink checks, secure content reading, canonical identity and hashes.
  It calls `WorkspaceManager.synchronize` both for inventory and for each
  document read.
- `GitWorkspaceManager.synchronize` operates on the shared per-source path and
  may clone, fetch, clean, checkout and reset it; it is therefore unsuitable
  for this operation.
- `AdrIndexingRunService.schedule` locks and checks the authoritative ingested
  revision, reuses a compatible generation or creates coverage plus the durable
  inventory queue row. The queue worker, manifest, stale guards and
  `finalizeCoverage` implement the existing pipeline and deletion gate.
- `AdrRepositoryBackfillJob` is a separate startup process that iterates all
  active Git sources when both global indexing and global backfill flags are
  enabled. The targeted administrative trigger must not depend on it.
- Current flags include ADR indexing, ADR global backfill and ADR semantic
  search. Add a separate disabled-by-default targeted-trigger flag only if the
  existing responsibilities cannot express the approved distinction.
- The approved design is direct Git object/tree/blob reading at a validated
  exact commit, through a narrow abstraction and existing argument-safe Git
  execution facilities. No worktree and no general repository manager.
- The REST trigger should return asynchronously and use the existing run
  service. Authorization must be stronger than context-read permission.

## Approved Implementation Plan

1. Introduce a focused Git object reader abstraction for exact commit
   verification, bounded tree enumeration and authorized blob reads. Pass
   validated object IDs/paths as separate Git arguments; do not invoke a shell.
2. Replace only the inventory/read dependency on `WorkspaceManager.synchronize`.
   Reuse existing limits, canonical identity, hashing, provenance, and path
   policy. Treat symlinks, submodules and non-blob candidate entries as unsafe
   or incomplete; detect missing objects, command errors, truncation and
   time/size/count bounds.
3. Add a service-level administrative operation that checks project/source
   authorization, eligibility, flags, then reads `ingestedRevision` in Core
   and calls the existing `AdrIndexingRunService`. Preserve locking/revision
   checks against races and do not accept a revision from the client.
4. Reuse an existing administrative route only if it meets all conditions;
   otherwise add the minimal REST endpoint
   `POST /api/v1/projects/{projectId}/sources/{sourceId}/retrieval/adr/backfill`
   (final path follows conventions), returning `202 Accepted` with generation
   identity, authoritative revision and initial processing state.
5. Separate targeted-trigger availability from global startup backfill and
   semantic-search activation. Reuse current flags where possible; introduce
   only a minimal targeted flag if necessary, default false. Demonstrate
   targeted scheduling while global backfill remains false.
6. Add real isolated Git repository tests for A-vs-B reads and non-mutation;
   cover object/path/symlink/submodule/limit/timeout failures. Add REST auth,
   project/source isolation, flags, revision race, and idempotence tests. Use
   PostgreSQL/pgvector integration tests where durable queue/transaction/
   generation guarantees are under test. Reuse existing ADR indexing tests.
7. Run only focused Java/backend tests required by affected modules and
   `git diff --check`; do not perform real indexing, provider calls, external
   repository sync, deployment, or Git integration.

## Human Decisions

Exact-commit object reading, administrative source-scoped triggering, 202
asynchronous response, global-backfill independence, disabled-by-default
flags, test strategy and all preserved retrieval invariants are explicitly
approved. No further design decision is requested.
