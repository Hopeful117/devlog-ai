# Story 0264 — Implementation Report

## Status

**TECHNICAL IMPLEMENTATION COMPLETE — functional acceptance pending.**

The human project owner approved the Repository Analysis, Implementation Plan,
auxiliary persistence, additive migration V99, balanced fusion, and
implementation/testing on 2026-11-30. No functional acceptance, deployment,
push, merge, or shared-workspace integration is claimed.

## Repository State

- Branch: `story/0264-reconciliation`
- Comparison base: `3a2e0c546ea6174ce3c9c054e9b5860ed076781b`
- DevLog Story: `0264` (`7d5a18e6-b402-46bd-881e-940a37f3de06`), `IN_PROGRESS`
- Worktree: dedicated finalization worktree at `/tmp/opencode/story0264-reconciliation`

## Implementation Summary

Core now has a dedicated persisted auxiliary execution lifecycle, a disabled-
by-default feature flag, a bounded reservation deadline/recovery path, and a
separate deterministic lexical fusion component. The AI Engine exposes a
strict bounded query-understanding contract. Before generation it verifies
that the supplied credential binding belongs to the exact execution and
provider; query hints remain auxiliary and the existing canonical Core context
pipeline remains authoritative.

The approved production fusion is balanced interleaving, not weighted RRF.
The RRF implementation remains comparison-only.

## Validation

| Command/check | Result |
|---|---|
| Python query-understanding contract tests | 4 passed |
| Focused Backend suite (`QueryUnderstanding*Test`, lexical fusion, Story Context integration, repository adapter) | 28 tests, 0 failures/errors, 2 skipped |
| Backend persistence/defaults test after adding the Spring-default assertion | 3 tests, 0 failures/errors/skips; V99 applied only to isolated PostgreSQL Testcontainers |
| Full Python suite on clean base and Story worktree | Both have the same 41 failures; no Story-specific Python regression identified |
| `git diff --check` | Passed at final inspection |

The pre-existing Python failures include 34 stale `promptContentDigest`
fixtures plus failures involving `Output.implementation_preparation`,
`executionMode`, and a `PARTIAL` versus `PASS` expectation. The identical
failure signatures on the clean comparison base and feature branch show these
are not attributable to this Story.

## Limits and Outstanding Acceptance Evidence

- No real provider, OAuth call, embedding, live AI task, migration against a
  shared database, deployment, or runtime configuration change was performed.
- The three-question bounded materialization evidence for all fusion
  acceptance assertions was not completed as a live/provider exercise; no
  claim of qualitative retrieval improvement is made.
- Full functional acceptance, deployment readiness, and Epic closure remain
  pending human review.

## Bounded Transport Deadline Correction

The reservation's persisted `deadlineAt` is the single source of truth. It is
created when the auxiliary reservation is persisted and includes subsequent
Core authorization, binding registration, and AI Engine generation. Core
passes that same absolute deadline to the AI Engine; each outbound binding or
query-understanding HTTP request gets a client-local connect timeout and total
request/response timeout calculated from the remaining budget. The shared
`aiEngineRestClient` and the other AI Engine operation timeouts are unchanged.
The AI Engine rejects an already expired request and wraps the provider call in
an async timeout using the remaining budget. No retry is introduced.

The database reservation/claim/terminalization calls are separate transactions;
the synchronous network calls run between them, not within a transaction.
Expired processing executions terminalize as timed out. Completion rechecks
the persisted deadline and returns the persisted terminal state, so a late
provider response cannot replace timeout/fallback or enter enriched retrieval.
Idempotent replay of a terminal execution returns its stored result/fallback
without a second provider call.

The HTTP timeout cancels/abandons the local request and the AI Engine timeout
cancels its local provider coroutine. Neither action proves that the remote
OAuth/provider service stopped generating or stopped metering the request.
The original lexical retrieval remains the fallback. The feature flag remains
disabled by default.

The existing Compose `AI_ENGINE_READ_TIMEOUT=100s` continues to apply to other
AI Engine operations. Query Understanding uses a per-call JDK HTTP client whose
total request/response timeout and connect timeout are derived from the
reservation's remaining deadline; there is no connection-pool acquisition
wait on this per-call client.

## Git / Delivery Boundary

- No push, merge, deployment, shared-workspace mutation, or functional
  acceptance was performed.
- A dedicated local commit is authorized by the human owner; commit identity
  is `668bd09f` (`feat(retrieval): add bounded query understanding`).
- Readiness: `READY_FOR_HUMAN_REVIEW`, with the timeout-boundary limitation
  above explicitly unresolved.
