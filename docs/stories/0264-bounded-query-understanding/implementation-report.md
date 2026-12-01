# Story 0264 — Implementation Report

## Status

**IMPLEMENTED — functional acceptance pending.**

The human project owner approved the Repository Analysis, Implementation Plan,
auxiliary persistence, additive migration V99, balanced fusion, and
implementation/testing on 2026-11-30. One bounded operational observation was
performed under the separate Story 0265 authorization on 2026-12-01. No
functional acceptance, push, merge, or shared-workspace integration is claimed.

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

- One OAuth-backed operational AiTask completed under Story 0265. Query
  Understanding entered `FALLBACK`; the available record does not establish
  whether its failed auxiliary provider attempt reached a remote generator.
- The three-question bounded materialization evidence for all fusion
  acceptance assertions was not completed. The single observation made no
  qualitative retrieval improvement claim.
- Full functional acceptance, deployment readiness, and Epic closure remain
  pending human review.

## Operational Observation — 2026-12-01

- Operation `d74c5701-1a95-4cbd-a95b-c5f8650d47b5`; Query Understanding
  execution `963d82af-5958-4356-a892-0d7fee83a2df`; final AiTask/snapshot
  `506072f7-42f3-46b5-bafe-3de3f9abab66`.
- One logical operation and one final AiTask completed. One HTTP submission
  returned `202`; polling and result reads followed. No HTTP submission replay
  was observed.
- Query Understanding returned HTTP 400, `Invalid HTTP request received.`, and
  fell back to the original question. No reformulation or concepts were
  accepted. The final analysis confidence was `LOW` and its objective summary
  was `NOT_ESTABLISHED`.
- The context report recorded 1,221 candidates, 60 selected, 1,161 discarded,
  and 9,648 measured selection tokens against the 12,000-token budget.
- The requested and ingested revision was `4e0391d71861193e6f6e5ba312b1e8070bdbe060`,
  but the snapshot resolved `d5a12ce57b6f4dfbb3b65d888dffc2f5c60d1cf8`
  with `revisionSource=ANALYSIS_TARGET_REVISION` and
  `revisionConsistency=MISMATCH`. The cause is unknown.
- Query Understanding was disabled after the observation. See Story 0265 for
  all three residual anomalies and final runtime state.

Operational Compose recreations from a worktree must explicitly load the
canonical environment file with
`--env-file /home/ludo/workspace/devlog-ai/.env`. No secret values belong in
this report.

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
