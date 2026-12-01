# Story 0261 — Implementation Plan

## Status

**APPROVED FOR IMPLEMENTATION — 2026-11-30. IMPLEMENTATION COMPLETE; HUMAN ACCEPTANCE PENDING.**

Story number `0261` remains provisional until global registry uniqueness can
be checked. No lifecycle registration or identity is fabricated.

## Scope

Add a read-only authenticated MCP tool for an existing Story Context Agent
result. Reuse the existing Core endpoint, MCP client, principal/delegation
propagation, and error-mapping conventions. No Core, REST, schema, runtime,
retrieval, or persistence changes.

## Planned Changes

1. Add a tool method to
   `StoryContextAgentProtocolTool`, following the neighboring authenticated
   snapshot/trace read adapters and using a stable descriptive name consistent
   with the `story_context_agent_*_authenticated` convention.
2. Resolve the authenticated MCP principal from the request context, require a
   nonblank bearer, and pass the bearer and delegation proof to
   `DevlogProjectContextClient.getStoryContextAgentResultAuthenticated(aiTaskId, ...)`.
3. Serialize the returned `StoryContextAnalysisResponse` directly with the
   existing `ObjectMapper`; do not summarize, filter, paginate, or reconstruct
   its fields.
4. Reuse the established authorized-read error mapping so missing/forbidden
   resources fail closed without disclosing cross-project task existence.
   Leave project and task association checks to the Core endpoint.
5. Do not call submit, reserve, follow-up, provider, or any mutating Core
   operation from the new tool.

## Validation

Extend `StoryContextAgentProtocolToolTest` with focused cases for:

- authenticated result read returns the serialized complete DTO and forwards
  the exact task ID, bearer, and delegation proof;
- absent principal or blank bearer fails before a Core call;
- Core not-found and forbidden responses use existing non-disclosing MCP
  behavior;
- the result read has no interactions with task submission, binding
  reservation, follow-up, or generation paths.

Run the focused MCP test class and `git diff --check`. Do not run full suites.
No live Core, database, provider, or external network is needed.

The MCP tool can return the full Core response; whether a downstream MCP
consumer displays or retains all of it is outside this adapter and must not be
claimed as guaranteed.

## Risks and Stop Conditions

- Preserve the endpoint's delegated `MCP_STORY_AGENT_READ_RESULT` scope and
  task/project authorization exactly; do not add an MCP-side authorization
  bypass or new Core endpoint.
- Confirm the existing MCP error helper's not-found wording is appropriate for
  a result read; only make a bounded error-message adjustment if tests show
  that the current helper reports the wrong operation.
- Do not add pagination or another response transport unless a demonstrated
  payload constraint makes the existing return contract unusable.

## Approval Gate

Implementation is unauthorized until this exact plan is explicitly approved.
