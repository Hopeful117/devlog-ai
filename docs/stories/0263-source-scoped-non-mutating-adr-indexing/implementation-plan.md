# Implementation Plan — Story 0263

## Approved plan

### 1. Narrow Git-object read abstraction

Add a focused abstraction in the collection/retrieval boundary, backed by the
existing argument-safe Git command execution facilities. It must:

- require an exact hexadecimal commit identifier and verify the resolved object
  is that commit;
- enumerate only the authorized commit's `docs/decisions` tree with bounded,
  unambiguous output (NUL-delimited paths);
- read only regular blob objects from that same commit;
- never fetch, clone, checkout, reset, clean, or mutate shared workspaces;
- bound process duration/output and report process error/truncation explicitly;
- receive IDs and paths as separate process arguments, never shell text.

### 2. Inventory integration and safety

Change `AdrRepositoryDocumentInventory` to use the object reader for both
inventory and document-content reads. Retain source/project authorization,
filename rule, 512-document/8 MiB/60-second limits, canonical source identity,
provenance and SHA-256 hashes.

Reject or mark incomplete candidate paths represented by symlinks (mode
`120000`), gitlinks/submodules (`160000`), non-blob entries, invalid paths or
unavailable objects. Do not follow link targets. A complete empty inventory is
valid only after successful complete tree enumeration. Any timeout, truncation,
process error or limit failure fails the inventory and cannot finalize coverage.

### 3. Targeted administrative API and service

Reuse a route only if it offers explicit administrative indexing permission,
project authorization and source isolation. Otherwise add the minimal
source-scoped REST route under the approved shape:

`POST /api/v1/projects/{projectId}/sources/{sourceId}/retrieval/adr/backfill`

The service:

1. Authenticates and checks the approved admin/indexing authority (not context
   read alone).
2. Verifies project access, active eligible Git source, and source membership.
3. Checks ADR indexing and targeted-trigger flags; does not require global
   startup backfill to be enabled.
4. Reads `ingestedRevision` from Core, not the request.
5. Calls `AdrIndexingRunService.schedule` using the authoritative revision,
   preserving its lock/check/reuse behavior. A mismatch/race returns a conflict
   or explicit non-scheduled result and creates no incoherent generation.
6. Returns `202 Accepted` with generation ID, authoritative revision and
   initial queue/processing state; it does not wait for embeddings.

### 4. Flags and global isolation

Keep separate meanings for ADR indexing, targeted administrative trigger,
global startup backfill and ADR semantic search. Reuse existing flags where
their meaning is unambiguous; add only a minimal targeted flag if necessary,
default false and wired through application properties/Compose. Do not change
the scheduler. Test targeted scheduling while global backfill is false and
prove no other source is queued.

### 5. Pipeline and persistence

Do not create another pipeline. Keep manifest, durable queue, workers, retries,
generation-scoped idempotence, locking, authoritative-revision checks,
stale-job rejection, coverage finalization and deletion reconciliation in the
existing services. No V98 change. No migration unless implementation reveals
a necessary schema change that is substantively justified and separately
reported before scope expansion.

### 6. Tests

- Real isolated Git repositories: B read while working checkout is A; changed,
  added and deleted documents; assert exact B content and unchanged HEAD,
  index and worktree after success and failures.
- Exact commit validation, absent objects, malformed/unavailable paths,
  symlinks, gitlinks/submodules, non-blob entries, command failures,
  truncation, count/bytes/time limits.
- Inventory completeness vs established empty repository; prove incomplete
  paths cannot complete coverage or delete prior rows.
- REST authentication, admin permission, project access, source membership,
  inactive/ineligible source, feature flags and cross-source isolation.
- Targeted trigger with global backfill disabled; flags-disabled no-schedule;
  idempotence and concurrent revision-change handling.
- PostgreSQL/pgvector integration only for durable queue, lock, generation,
  retries, stale guards, finalization and deletion behavior.
- Re-run existing ADR indexing tests; run focused affected backend tests and
  `git diff --check`. No external sync, live embedding or actual backfill.

### Deployment and risk

No deployment is part of this Story. Keep all flags disabled by default.
Operational indexing later requires explicit flags, valid embedding
configuration from Story 0262, and an authorized administrator.

### Human decisions

No further design decision is required. Endpoint shape, async 202 response,
source isolation, direct Git object reads, global-backfill independence and
test guarantees are approved.
