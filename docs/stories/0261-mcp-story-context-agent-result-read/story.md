# Story 0261 — Authenticated MCP Read Access to Story Context Results

## Status

**TECHNICALLY ACCEPTED — 2026-12-26 by the human project owner.**

Recorded under decision D3 of the [epic closure
review](../../investigations/revue-cloture-agent-response-reliability.md), from existing
evidence only.

- **Evidence:** integrated; 18 focused tests passed; the tool returned the complete
  result of `12947606` on 2026-12-26.
- **Limits:** the full suite was not run when the implementation report was written.
- **Functional validation:** observed on one read.
- **DevLog registry:** `REGISTERED`, unchanged by this decision.

Earlier status, kept as history:

**IMPLEMENTATION COMPLETE — HUMAN ACCEPTANCE PENDING.**

This Story is locally numbered `0261`; availability in the DevLog/global Story
registry has not been verified. It is linked to the open
[Agent Response Reliability Epic](../../epics/agent-response-reliability/epic.md)
and does not accept or close that Epic, Story 0260, or Story 0184.

## Goal

Allow an authorized MCP consumer to retrieve the complete persisted response
for an existing Story Context Agent AiTask without submitting a task,
dispatching generation, or changing the result.

## Scope

Add one authenticated read-only MCP tool following the existing
`StoryContextAgentProtocolTool` conventions. Reuse
`DevlogProjectContextClient.getStoryContextAgentResultAuthenticated` and the
existing Core `/story-context-agent/tasks/{aiTaskId}/result` endpoint.

No new REST endpoint, Core business logic, database access from MCP,
pagination/transport mechanism, task submission, generation, result mutation,
or retrieval-policy change is in scope.

## Requirements

1. Require the authenticated MCP principal and a nonblank transport bearer;
   forward the bearer and existing delegation proof to the Core client.
2. Preserve Core authorization, project ownership/isolation, AiTask/result
   association, not-found behavior, and immutable persisted-result semantics.
   MCP must not independently authorize or reconstruct the result.
3. Return the complete response supplied by the existing Core endpoint as
   serialized JSON, without intentionally truncating, summarizing, or
   transforming its fields.
4. The operation is read-only: it must not create/reserve an AiTask, invoke a
   provider, generate a response, or alter the stored result.
5. Follow the naming, error-mapping, principal-propagation, and serialization
   patterns of adjacent Story Context Agent MCP tools.

## Acceptance Criteria

1. An authenticated caller can read the complete response for an existing
   authorized AiTask through the MCP tool.
2. Tests verify that the MCP bearer and delegation proof are forwarded to the
   existing Core result-read client method and that the returned response is
   serialized without field loss.
3. Missing authentication fails before any Core call.
4. Core not-found and authorization-denied outcomes fail closed using the
   established MCP error mapping; a task belonging to another project is not
   disclosed.
5. Tests verify that the operation does not call task submission, task
   reservation, follow-up, or any provider-facing operation.
6. No Core endpoint, persistence schema, Story Context response contract, or
   stored result is changed.
7. Focused MCP tests pass; no full-suite run is required by this Story.

## Constraints

- Use only the existing Core endpoint and authenticated client method.
- Do not access PostgreSQL from MCP.
- Do not weaken delegated-scope or user/project authorization.
- Do not add response pagination or a new transport contract without a
  demonstrated need.
- A complete MCP tool response does not guarantee that every downstream MCP
  client displays or retains the full payload; report any such consumer-side
  truncation separately.
- No staging, commit, push, merge, or deployment is authorized by this Story.

## Repository Analysis

Approved by the human on 2026-11-30. The existing authenticated Core result
route and MCP client method are reusable; the missing piece is the MCP tool
adapter. The DevLog/global Story registry was not queried because this mission
prohibits a generated Story Agent task; the local number remains provisional.

## Implementation Plan

See [`implementation-plan.md`](implementation-plan.md). Approved by the human
on 2026-11-30.

## Implementation Report

See [`implementation-report.md`](implementation-report.md). Human acceptance
remains pending.
