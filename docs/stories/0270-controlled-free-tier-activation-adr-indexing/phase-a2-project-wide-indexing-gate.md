# Story 0270 — Phase A2: Project-Wide Indexing Gate (fix design)

**ACCEPTED 2026-12-01** (design validated and implementation accepted: A2-D1–D4, A2-P1–P3). This was prepared on
2026-12-01, after the authorized Phase B run was halted (see
[Phase B Execution Plan §8](phase-b-execution-plan.md)).

## Defect

Phase A D2 ("ADR-only scope is enforced, not assumed") gated the project-wide
**query** channel (`devlog.retrieval.semantic.enabled`) but not the
project-wide **indexing** path. On `main` (`0a041de0`), three paths can send
Insight, Story or Decision text to the configured embedding provider while
every retrieval flag is off:

| Path | Gate today | Effect once a provider is configured |
|---|---|---|
| `RetrievalIndexingEventListener` (Insight accepted, Story status changed, Decision changed) | none | queues `INSIGHT` / `STORY` / `DECISION` entries |
| `RetrievalIndexingQueueProcessor` → `RetrievalIndexingQueueProcessorDelegate` | none (every 30 s, the 10 oldest `PENDING`) | embeds queued entries through `RetrievalDocumentIndexingServiceImpl` |
| `RetrievalDocumentBackfillJob` | `devlog.retrieval.backfill.enabled` only | embeds every Insight, Story and Decision at startup |

Observed evidence: 15 `STORY` entries were queued and processed (and failed
for lack of a provider) on 2026-11-30 and 2026-12-01 with every flag off. With
Gemini configured, the next event would have sent text outside Decision Record
Q2 (ADRs and queries only) and outside the content guard. Nothing was sent:
0 quota leases, 0 vectors.

## Design (proposed)

### A2-D1 — One switch for the whole project-wide channel

`devlog.retrieval.semantic.enabled` governs both querying **and indexing**
Insights, Stories and Decisions. Indexing without querying has no purpose, and
one switch avoids a half-enabled channel. The readiness check
`PROJECT_WIDE_SEMANTIC_DISABLED` already requires it to be `false` for this
Epic.

### A2-D2 — Enforce at the choke point (defense in depth)

`RetrievalDocumentIndexingServiceImpl.index` is used only by the project-wide
channel (since 0269, ADRs go through `ChunkedAdrIndexingService`). When the
flag is off, it returns a new `IndexingResult.DISABLED` **before** reading
state or calling the embedding client. This single check covers the queue
delegate and the backfill job, including future callers.

### A2-D3 — Stop queuing and avoid ADR starvation

- **Listener:** when the flag is off, nothing is queued, so no backlog builds
  up.
- **Processor:** when the flag is off, pending selection is limited to
  `ADR_INVENTORY` and `ADR_DOCUMENT`. Non-ADR `PENDING` rows (created before
  the fix, or while the flag was briefly on) can therefore never sit at the
  head of the queue and starve ADR jobs. They stay `PENDING` and untouched.
- **Delegate:** a `DISABLED` result (a race with a flag change) puts the entry
  back to `PENDING` without consuming an attempt.

### A2-D4 — Existing rows are not rewritten

The 15 `FAILED` and 197 `DONE` historical rows are left as they are. No
migration is needed.

## Requirements

1. Add a `ProjectWideIndexingPolicy` (or equivalent) reading
   `devlog.retrieval.semantic.enabled`, shared by the listener, processor and
   indexing service.
2. Add `IndexingResult.DISABLED` and return it from the service with no
   repository or embedding interaction when the flag is off.
3. Gate the listener's queuing.
4. Add a processor selection restricted to ADR source types when the flag is
   off (a new repository query, `status = 'PENDING' AND source_type IN (...)`,
   ordered by `queued_at`, limit 10).
5. Delegate: on `DISABLED`, put the entry back to `PENDING` with no attempt
   increment.
6. Readiness: update the `PROJECT_WIDE_SEMANTIC_DISABLED` detail to state that
   it covers both indexing and querying. No new check.
7. No change to ADR chunked indexing, the content guard, the quota policy,
   flags' defaults or the migrations.

## Acceptance criteria

1. With `semantic.enabled=false`, an Insight acceptance, a Story status change
   or a Decision change queues nothing.
2. With the flag off, a pre-existing `PENDING` `STORY` entry older than a
   `PENDING` `ADR_DOCUMENT` entry does not block it. The ADR entry is
   processed, and the `STORY` entry stays `PENDING` with 0 attempts.
3. With the flag off, `RetrievalDocumentIndexingServiceImpl.index` returns
   `DISABLED` and makes **zero** `EmbeddingClient` calls. The backfill job with
   `backfill.enabled=true` therefore embeds nothing.
4. With `semantic.enabled=true`, today's behaviour is unchanged: the existing
   indexing, queue and backfill tests pass with the flag set to `true`.
5. ADR chunked indexing is unaffected by the flag (the existing 0269 tests
   pass with `semantic.enabled=false`).
6. The full Backend, MCP and AI Engine suites stay green. No provider call is
   made.

## Test plan

- Listener unit test: flag off → `verifyNoInteractions(queueRepository)`; flag
  on → one save.
- Indexing service: flag off → `DISABLED` and `verifyNoInteractions(embeddingClient, repository)`.
- Postgres integration (`RetrievalIndexingQueueProcessorTest`): a mixed queue
  with the flag off covers AC2; the delegate's `DISABLED` race leaves an entry
  `PENDING` with unchanged attempts.
- `RetrievalDocumentBackfillJobTest`: flag off with `backfill.enabled=true`
  gives zero embed calls. The existing assertions run with `semantic.enabled=true`.
- Regression: 0269 chunked indexing integration tests, and the readiness tests.

## Deployment after acceptance

Merge, then resume Phase B from Stage 1 step 3 with a rebuilt image. This needs
a renewed owner go, because the authorized run halted. The ADR content scope
and the content guard stay as they are. The ingestion defect (Story 0256 title
heading) is a separate blocker; see the Phase B Execution Plan §8.

## Decision points

- **A2-P1:** reuse `devlog.retrieval.semantic.enabled` for indexing, rather
  than a new `…indexing.enabled` flag. *Recommended:* one switch per channel.
- **A2-P2:** handle this inside Story 0270 as Phase A2, rather than as a new
  Story. *Recommended:* it completes 0270 D2, and Story 0270 is still
  `IN_PROGRESS`.
- **A2-P3:** leave existing non-ADR `PENDING` rows untouched, rather than
  marking them `SKIPPED`. *Recommended:* there are none today, and leaving
  them avoids rewriting history.

## Implementation and validation record (2026-12-01)

**Phase A2 was accepted on 2026-12-01 by the human project owner.** The
acceptance does not authorize deployment or resuming Phase B; both need a
renewed owner go.

Implemented as designed (A2-D1–D4):

- `retrieval/config/ProjectWideIndexingPolicy` reads
  `devlog.retrieval.semantic.enabled` and defines
  `ADR_SOURCE_TYPES = [ADR_INVENTORY, ADR_DOCUMENT]`.
- `RetrievalDocumentIndexingServiceImpl.index` returns the new
  `IndexingResult.DISABLED` first, before reading state or making any
  embedding call.
- `RetrievalIndexingEventListener` queues nothing while the channel is off.
- `RetrievalIndexingQueueProcessor` selects ADR jobs only while the channel is
  off, through the new repository query
  `findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc`.
- `RetrievalIndexingQueueProcessorDelegate` puts a `DISABLED` entry back to
  `PENDING` without consuming an attempt.
- `RetrievalDocumentBackfillJob` counts `DISABLED` as skipped.
- The readiness detail now states that the flag gates both indexing and
  querying.
- No migration, no default change, and no change to ADR chunked indexing or the
  content guard.

Tests:

| Criterion | Test |
|---|---|
| AC1 | `RetrievalIndexingEventListenerGateTest`: flag off → no queue interaction; flag on → 3 saves. |
| AC2 | `RetrievalDocumentPostgresIntegrationTest.disabledProjectWideChannelNeitherSendsNorStarvesAdrJobs`: an older pending STORY stays `PENDING` with 0 attempts, and the newer ADR job is picked up. |
| AC2 | `RetrievalIndexingQueueProcessorGateTest`: selection is ADR-only when off and full when on. |
| AC3 | `RetrievalDocumentIndexingServiceUnconfiguredSpaceTest.disabledProjectWideChannelReadsNothingAndSendsNothing`: `DISABLED`, with no repository, client or persistence interaction. |
| AC4 | The existing project-wide tests (indexing service, queue processor, backfill job, listener) now run with `semantic.enabled=true` and pass unchanged. |
| AC5 | The 0269 chunked indexing integration tests pass with the flag off. |

Full suites:

- Backend `./backend/mvnw -pl backend -am clean verify -B`: **2,207 tests,
  0 failures, 0 errors, 2 skipped**; JaCoCo checks met.
- MCP `./backend/mvnw -pl mcp-server -am verify -B`: **179 tests, 0 failures**.
- AI Engine `python -m pytest -q`: **1,098 passed** (no change).

Not validated: no deployment. The operational backend still runs
`main-0a041de0` without this fix. That is safe only because the AI Engine has
no embedding provider (soft rollback).
