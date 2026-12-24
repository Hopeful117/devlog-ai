# Bugfix — A long history import is reported as an unavailable backend

## Status

Accepted by the human on 2026-12-24 and merged into `main` as `19ded320`
([PR 462](https://github.com/Hopeful117/devlog-ai/pull/462)). The known
limitations below were part of the accepted result.

This is a corrective Story of the
[Agent Response Reliability Epic](../../epics/agent-response-reliability/epic.md).
It has no Story number and no DevLog registry entry; allocating one is a human
decision. Implementation was authorized by the human on 2026-12-24.

## Problem

`sync_project_history` answered "DevLog backend is unavailable" after 60 seconds
while the import continued and succeeded. An agent could conclude that nothing
had happened and start the import again.

## Cause

The MCP client sets no read timeout. The installed launcher reaches Core through
the frontend's nginx port, and `frontend/nginx.conf` sets no
`proxy_read_timeout` for `/api/`, so the nginx default of 60 seconds applies.
nginx then answers `504`, while Core keeps working.

`CoreCallPolicy.map` reported every `5xx` as an unavailable backend. The generic
`RestClientException` branch has the same defect for timeouts and broken
connections, but it is not the path taken by the installed route.

Reproduced on 2026-12-24 with the repository's `nginx.conf` in disposable
containers and a simulated Core that needs 64 seconds: the client received `504`
after 60.1 seconds, and the simulated Core finished 4 seconds later. The
original incident's logs were not examined.

## Corrected contract

Only `sync_project_history` changes. ADR-081 already forbids replaying a
mutation whose result is ambiguous.

| What MCP observes | Answer |
|---|---|
| A result from Core | That result, unchanged |
| No connection was made | `TRANSIENT_INFRASTRUCTURE`, as before |
| `4xx` | Same classification as before |
| `5xx` with Core's own error body | `CORE_INTERNAL_ERROR`: Core reported a failure |
| `5xx` without Core's error body | `OPERATION_OUTCOME_UNKNOWN` |
| Timeout, broken connection, or unreadable or empty result | `OPERATION_OUTCOME_UNKNOWN` |

`OPERATION_OUTCOME_UNKNOWN` has category `UNKNOWN`, `retryable: false` and action
`RECONCILE_OPERATION_STATUS`. Its message says that the import may still be
running, or may have succeeded or failed, that it must not be repeated
automatically, and how to look at the stored commits.

Core's error body is recognized by its `status` field matching the HTTP status
and a non-empty `code`. None of its text is copied.

## What is not possible today

Core has no status or identifier for an import. MCP therefore cannot confirm that
an import is still running, or that a lost one succeeded. Stored commits are not
linked to a request, so no such claim is made. Confirming those states needs a
new Core contract, which is outside this Story.

## Acceptance criteria

1. A lost response is never reported as a success, a failure or an unavailable backend.
2. A refused connection is still reported as an unavailable backend.
3. A failure reported by Core is reported as a failure.
4. Authentication, authorization, conflict and rate-limit errors are unchanged.
5. The import is submitted exactly once in every case.
6. No backend text, address or token appears in the error.
7. Other tools keep their existing error mapping.

## Known limitations

- Other tools that change data still report a proxy timeout as an unavailable backend.
- The 60-second limit is unchanged; long imports still lose their response.
- The MCP runtime's operator diagnostics do not know the new code and show their
  generic unknown entry. That runtime belongs to Operations and is not changed.
- The retained installation does not have this change until a later grouped update.
