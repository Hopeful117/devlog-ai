# Story 0258 — Repository Analysis

## Status

**APPROVED — HUMAN APPROVAL RECORDED 2026-11-28; IMPLEMENTATION AUTHORIZED.**

The approval authorizes this analysis within Story 0258 and its approved
contract constraints. It does not accept the Story.

## Question

Where does the C investigation trace become unavailable, and what is the
smallest authenticated, task-scoped path to expose the already persisted Core
action facts and the AI Engine protocol transitions without changing execution
authority?

## Findings

### Facts

1. `StoryContextInvestigationActionService.executeInternal` persists bounded
   action metadata, canonical results, usage, and a ledger in
   `AiTask.investigationState`.
2. The task entity stores `investigation_state` separately from
   `context_snapshot`.
3. `StoryContextAgentCallbackFacade` records final investigation accounting
   and `investigationStopReason` in the context snapshot. The Python generation
   service accumulates action results locally while driving PLAN/ACTION/FINAL.
4. `AuthorizedStoryContextSnapshotReader` checks the existing delegated
   `MCP_STORY_AGENT_READ_RESULT` scope, project authorization, task type, and TTL
   before materializing an `AiTaskResponse`.
5. `AiTaskResponse` and `AiTaskMapper` do not expose `investigationState`; the
   mapper explicitly ignores it. The authenticated MCP snapshot call therefore
   returns task/result metadata but not the Core action ledger.
6. The current C live adapter records the MCP execution and final response.
   The runner writes trace events only when one of its recognized raw
   `investigationTrace`/`toolTrace` fields is present. No such Core action
   projection is currently attached to C's output.
7. The existing Companion context trace is task/tool-call observability, not a
   query of `AiTask.investigationState`; it does not supply the missing
   Core capability result ledger.
8. The historical Gate 4 C `trace/events.json` is exactly `[]`. No corresponding
   Core action ledger was found among the Gate 4 artifact files. The narrative
   report cannot replace it.

### Supported Interpretation

The earliest confirmed loss for Core-owned action evidence is the authenticated
task snapshot projection boundary: the actions are persisted on the task but
the authorized read DTO does not include them. The Python runtime's PLAN/FINAL
transition facts are a separate source; Core cannot authoritatively recreate
those transitions from its action ledger.

### Resolved by the approved implementation decision

- The callback has no persisted PLAN/ACTION_DISPATCHED/FINAL event list; the
  bounded `investigationProtocol` field is required for new investigations.
- The route and response envelope are fixed by the approved Story: the
  task-scoped Core route is `/api/v1/story-context-agent/tasks/{aiTaskId}/investigation-trace`
  and response contract is `core-investigation-trace/v1`.
- The Python callback field is `investigationProtocol` with contract version
  `story-context-investigation-trace/v1`, task/execution/correlation identity,
  and bounded ordered events.
- The business MCP tool implementation is not present in this checkout. The
  existing tool call is documented, but its domain adapter source is external
  to the authorized worktree. No Runtime change is authorized. If no authorized
  source for a domain adapter is available, Core/Python/harness work continues
  while real MCP integration remains an explicit limitation.

## Current Flow

```text
AI Engine decides PLAN/ACTION/FINAL
  -> action request over authenticated Core callback
  -> Core validates task binding and executes capability
  -> Core persists action metadata/result/usage in investigationState
  -> callback persists final stop reason/accounting
  -> authenticated snapshot reader authorizes task read
  -> AiTaskMapper omits investigationState
  -> Core action ledger is absent from evaluation raw trace
```

The Core write path is present. The confirmed gap is read exposure and adapter
collection, with a separate unresolved question for protocol transition capture.

## Existing Boundaries to Reuse

- `AuthorizedStoryContextSnapshotReader.authorize` for authentication, grant,
  project ownership, task type, and TTL behavior.
- Task identity and `executionId`/`actionId` already stored in the Core
  investigation metadata.
- Existing authenticated MCP transport/client patterns for Story Context
  snapshot and result reads.
- Runner immutable RAW artifact and trace directory conventions.
- Story 0257's existing bounded range result and provenance, unchanged.

## Constraints and Risks

- Do not return the full `AiTask` or raw JSONB maps. Project only allow-listed
  trace fields to avoid exposing provider/credential bindings, full prompt data,
  private reasoning, or unrelated task snapshots.
- `requestDigest` includes provider and credential-binding identity and is not
  a safe substitute for arguments. It must not be exposed as a reversible
  payload or used to claim arguments were captured.
- Stored canonical Core action results may contain evidence content. The
  benchmark trace should prefer references, ranges, revision, trust/citability,
  and digests unless content is explicitly necessary and approved.
- Core action records alone do not prove an AI Engine FINAL transition.
  Attribution and correlation must remain explicit.
- A mismatch between Core action state and runtime protocol events must produce
  an incomplete trace, not a synthesized successful sequence.
- The read surface must stay authenticated and task/project bound; no direct
  database or internal endpoint bypass from the harness.

## Proposed Bounded Direction

Expose a dedicated read-only trace projection for one authorized task using the
existing `MCP_STORY_AGENT_READ_RESULT` boundary. Return a versioned response
with separate Core-owned action records and AI Engine-originated protocol
events. Keep the trace task-scoped, ordered, and bounded by existing action,
reference, and response limits. Persist the minimum callback metadata needed
to preserve phase transitions; its absence in the current callback has been
confirmed by repository inspection.

This direction follows D2 and the exact response/callback versions and route
were approved in the human implementation decision on 2026-11-28.

## Validation Plan

After approval, exercise a provider-free end-to-end fixture through the real
Core service/controller and MCP adapter, not a fabricated trace. Assert action
and callback records are actually persisted and returned. Exercise all
authorization, incompleteness, duplicate, failure, and no-investigation cases
listed in Story 0258. Verify zero external provider/network calls and inspect
artifacts for secrets and oracle leakage.

## Gate

**Implementation authorized** after human approval of this Analysis, Story
0258 and its Implementation Plan on 2026-11-28. The approval does not authorize
MCP Runtime changes, external network/provider calls, live runs or acceptance.
