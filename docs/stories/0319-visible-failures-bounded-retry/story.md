# Story 0319 — Visible Failures and Bounded Retry

## Status

**ACCEPTED by the human project owner on 2026-12-29.** Design validated and implementation authorized on 2026-12-28. The human project owner accepted D1 to D5 as proposed.
This does not authorize activation, indexing on the installation, release or installation. Not registered in DevLog.

- **Epic:** [Mémoire toujours à jour](../../epics/living-project-memory/epic.md), Story S2.
- **Architecture:** [ADR-062, amendment D8 to D12](../../decisions/ADR-062.md#amendment--failure-retry-and-visibility-2026-12-28),
  accepted with this Story.
- **Depends on:** [Story 0318](../0318-explicit-import-catch-up/story.md), accepted.
- **Base revision:** `d1111633` (`origin/main`).
- **DevLog preflight:** `DEVLOG_CONTEXT_ERROR`. No DevLog tool is available in this session. Every statement below
  comes from reading the repository. Nothing was reproduced or run.

## Objective

A passing failure repairs itself. A lasting one stops costing anything, and says what failed, since when, and what to
do. Today the owner can only find out by reading logs or asking for the index status.

## Problem

DevLog follows a repository in three steps: observe its head, import it, index it.

| Step | What happens on failure today | What the owner sees |
|---|---|---|
| Observe | Tried again at every pass, 5 minutes by default | Nothing: a log line only |
| Import | The job is `FAILED`. The next detector pass creates another one, without end | Nothing: no route or screen reads the jobs |
| Index | Each document job is tried 3 times, 30 seconds apart by default. Then the generation is `INCOMPLETE` for that revision | A short message, only through `get_adr_indexing_status` |

Consequences:

- **An outage of a few minutes can stop an index** until the repository changes or someone restarts it.
  [ADR-080](../../decisions/ADR-080.md) D7 asks for exponential backoff there; the code has none.
- **A rewritten history fails forever**, with one new job and one fetch at each pass.
- **The cause is lost.** `Git object operation failed` replaces every Git error of the indexing reader. That is why the
  December cause is only probable: the message kept nothing more, and the logs were gone.
- **A timeout looks like a rewritten history.** The sync job treats every failure of its ancestry check as divergence.

## Design

### Three kinds of result

| Kind | Examples | Behaviour |
|---|---|---|
| **Waiting** | Provider quota suspended, provider not configured | Not a failure. Uses no attempt; the existing recovery applies |
| **Passing** | Network, timeout, permission, database, provider error, anything unknown | Retried with growing delays |
| **Lasting** | Rewritten history, index budget exceeded, content refused by the guard | Never retried on the same revision |

An unknown error counts as passing: a retry is bounded, while stopping too early needs a person.

### Delays

After a failure, DevLog tries again after **5 minutes, 30 minutes, 2 hours, then 8 hours**. That is four retries over
about ten and a half hours. Then:

- **Import:** one attempt a day. It calls no provider, and a long outage then ends without anyone acting.
- **Index:** no further attempt on that revision, because each one can call the embedding provider.

An explicit import or index start always runs at once. A new revision gives a lasting failure one new attempt, since
the cause may be gone.

### Import

The detector still creates the jobs. Before creating one, it reads the previous failed job of the same series and waits
until its next attempt is due. A series is made of the failed jobs that started from the current ingested revision, so
any success ends it. A failed job records its code, attempt number and next attempt.

Only Git's explicit "not an ancestor" answer counts as divergence, or an old revision that a full copy of the
repository no longer holds. Any other failure of that check is passing.

### Index

The queue processor, which already runs every 30 seconds, restarts a failed ADR generation when it is due. It uses the
same path as an explicit start and carries the attempt number over. Chunks already embedded are reused, and the budgets,
quota and content guard apply to each attempt. The active index stays in service.

**Automatic retry applies to ADRs only**, the scope accepted in E2. A failed Story index still needs an explicit start.

### Causes that can be read

Each failure stores a code from a closed list. Raw messages, paths and addresses stay in the logs.

`SOURCE_UNREACHABLE`, `WORKSPACE_PERMISSION`, `REVISION_MISSING`, `HISTORY_DIVERGED`, `GIT_TIMEOUT`,
`EMBEDDING_FAILED`, `INDEX_BUDGET_EXCEEDED`, `CONTENT_BLOCKED`, `INTERNAL`.

The Git reader of the index recognizes these causes from the exit code and error output it already captures. What it
does not recognize becomes `INTERNAL`.

Four more codes explain a step that waits or was never started: `EMBEDDING_QUOTA_SUSPENDED`,
`EMBEDDING_NOT_CONFIGURED`, `IMPORT_NEEDED` and `INDEX_NOT_STARTED`.

### Where it is shown

The freshness summary served to clients gains one additive list, `followUp`, with one entry per source and step. The
summary placed in AI contexts does not change.

| Field | Content |
|---|---|
| `step` | `OBSERVE`, `IMPORT` or `ADR_INDEX` |
| `state` | `OK`, `RUNNING`, `WAITING`, `RETRYING`, `ATTENTION` or `DISABLED` |
| `code`, `since`, `attempts`, `nextAttemptAt` | The last failure, when known. A step that only waits may have a `code` alone |
| `action` | `NONE`, `IMPORT_AGAIN`, `START_INDEX`, `CHECK_ACCESS`, `CHECK_CONFIGURATION`, `REVIEW_HISTORY` or `REVIEW_CONTENT` |

`ATTENTION` means that DevLog no longer expects to succeed alone. The block reaches agents through
`get_project_baseline_status` and the freshness resource, which already return this summary. The project page shows a
short sentence and the action for each step that is not `OK`. Buttons use existing routes and the existing write rights.

The existing `status` and `guidance` do not change. Making them agree with every surface is Story S3.

### Data

One migration adds nullable columns: failure code and next attempt on `repository_sync_jobs`; failure code, attempt and
next attempt on `retrieval_corpus_generations`. A small table, `repository_observation_failures`, holds the last failed
observation, because the first one can fail before a freshness row exists. Older rows stay valid: an old failure
without a code is shown as `INTERNAL`. An old failed ADR index gets its first automatic retry only after a new import
or an explicit start, so **installing this version sends nothing by itself**.

## Decisions accepted on 2026-12-28

1. **D1 — Delays.** *Accepted:* 5 minutes, 30 minutes, 2 hours, 8 hours.
2. **D2 — After the last retry.** *Accepted:* imports continue once a day; indexes stop. This refines the epic, which
   only says "bounded".
3. **D3 — Automatic ADR retry may call the provider.** *Accepted:* yes, within E2 and the current budgets. It replaces
   the Story 0270 activation rule that asked for a new authorization after each `INCOMPLETE`.
4. **D4 — Show it in the existing freshness block.** *Accepted:* yes. No notification, email or new page.
5. **D5 — ADR-062.** *Accepted:* accept it with its amendment.

## Acceptance criteria

- **AC-1** A passing import failure is retried at the planned times, never earlier, and at most once a day after that.
- **AC-2** A success, including an explicit import, ends the series. The next failure starts again at 5 minutes.
- **AC-3** A rewritten history is tried once per observed revision. A timeout of the ancestry check is not divergence.
- **AC-4** A passing ADR index failure is restarted automatically four times at most for one revision. Budget and content
  refusals are not.
- **AC-5** A retry sends only the chunks that have no reusable vector.
- **AC-6** A suspended quota or a missing provider uses no attempt and shows `WAITING`.
- **AC-7** A failed Story index is never restarted automatically.
- **AC-8** A restart of Core loses neither attempts nor due times, and creates no extra attempt.
- **AC-9** Each code is produced by a test of its real cause. No message, path, address or secret appears in the summary.
- **AC-10** The summary and the project page show each state and its action. A reader without write access gets no button.
- **AC-11** With the detector disabled, `OBSERVE` is `DISABLED`, and index retries still work. In recovery-safe mode,
  nothing is retried.
- **AC-12** After the migration of existing data, no provider call starts without a new import or an explicit start.
- **AC-13** Existing fields, access rules and the active index do not change. No analysis, AI task or proposal is created.

Tests use a controlled clock, PostgreSQL, real Git repositories and a fake embedding provider. The backend, MCP and
frontend suites pass.

## Risks

| Risk | Answer |
|---|---|
| Repeated provider calls | Four retries per revision, vectors reused, budgets and quota unchanged |
| A lasting cause classified as passing | The delays bound it, then `ATTENTION` |
| Git error text changes with its version | Unknown text becomes `INTERNAL`, never a wrong action |
| Two instances of Core retry together | Single instance is already assumed by the detector; generation locks still prevent two candidates |

## Out of scope

Repairing a rewritten history, notifications, one consistent status everywhere (S3), enabling the detector on the
installation (S4), Story semantic search, and any publication or installation.

**Effort:** M, about the double of Story 0318: one migration, three backend areas and one screen.

## Implementation notes

- **Recovery-safe mode** now also stops the detector. Before, an enabled detector turned scheduling back on, and all
  scheduled work with it.
- **ADR backfill at startup** no longer restarts a failed index: a restart of Core is not a new attempt. It still builds
  a missing index.
- **Without the detector**, a failed import shows `ATTENTION` at once, because nothing would retry it.
- **A repeated observation failure** shows `ATTENTION` after about ten and a half hours. The detector keeps trying.
- **A suspended quota** that only a person can lift shows `ATTENTION`, not `WAITING`.

Known limit: a document that the import refuses, such as a Story without a valid title, is `INTERNAL`. The page does not
name the document; the log does.
