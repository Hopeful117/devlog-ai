# Bugfix — A long baseline refresh is reported as an unavailable backend

## Status

Accepted by the human on 2026-12-24 and merged into `main` as `882420a9`
([PR 467](https://github.com/Hopeful117/devlog-ai/pull/467)). The known
limitations below were part of the accepted result.

This is a corrective Story of the
[Agent Response Reliability Epic](../../epics/agent-response-reliability/epic.md).
It has no Story number and no DevLog registry entry; allocating one is a human
decision. The human asked for this correction on 2026-12-24.

## Problem

On 2026-12-24, `refresh_project_baseline` answered "DevLog backend is unavailable"
on the installed DevLog. nginx had returned `504` after 60 seconds, but Core
finished the request after 123 seconds and the AI analysis completed. The
analysis id was lost with the response.

An agent could believe that nothing had happened and call the tool again. Core
reuses an analysis that is still active, but a call made after it has finished
starts a second AI analysis.

## Correction

The refresh now follows the contract already accepted for
[`sync_project_history`](../bugfix-history-import-unknown-outcome/story.md),
through the same `CoreCallPolicy.mapMutation`:

- a proxy error, a timeout, a broken connection or an empty result gives
  `OPERATION_OUTCOME_UNKNOWN`, which is not retryable;
- a refused connection is still an unavailable backend;
- an error reported by Core is a confirmed failure, and `4xx` errors keep their
  classification.

The message explains how to find the analysis through the freshness summary and
asks the agent to consult the user before starting another refresh.
`get_project_baseline_status` only reads, so its errors are unchanged.

## Acceptance criteria

1. A lost response is never reported as a success, a failure or an unavailable backend.
2. Refused connections, `4xx` errors and errors reported by Core stay distinguishable.
3. The refresh is submitted exactly once, and no backend text appears in the error.
4. The message says how to check the state without repeating the refresh.
5. Reading the baseline status keeps its existing errors.

## Known limitations

- The response is still lost after 60 seconds, and the analysis id with it.
- The freshness summary changes only once Core has started the analysis. Until
  then, nothing shows that the refresh is running.
- `get_project_baseline_status` needs an analysis id. A client that has none and
  cannot read MCP resources must ask the user.
- Other tools that change data still report a proxy timeout as an unavailable backend.
- The retained installation does not have this change until a later grouped update.
