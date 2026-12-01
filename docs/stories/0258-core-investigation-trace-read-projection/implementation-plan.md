# Story 0258 — Implementation Plan

## Status

**APPROVED FOR IMPLEMENTATION — 2026-11-28. HUMAN ACCEPTANCE PENDING.**

## Scope

Implement the D2 task-scoped read-only investigation trace projection and
provider-free end-to-end coverage. Do not change the accepted manifest, oracle,
scope, budgets, prompt, or Story 0257 behavior.

## Planned Changes

1. Add a Core response model dedicated to investigation trace reads. Include
   task/execution/correlation identity; ordered action identity, capability,
   bounded request details, authorization/execution outcome, result status,
   safe evidence references/ranges/revisions/provenance, usage/budget totals,
   errors, and persisted stop reason. Exclude raw evidence content, prompts,
   provider reasoning, credential binding IDs, tokens, and unrestricted task
   JSON.
2. Reuse `AuthorizedStoryContextSnapshotReader` authorization checks before
   reading trace state. Add a task-scoped service/controller path that returns
   not-found semantics for unauthorized or out-of-project tasks.
3. Add or adapt the domain MCP read operation
   `story_context_agent_get_investigation_trace_authenticated({aiTaskId})`
   only if its owner implementation is available in an authorized checkout.
   It calls the Core route through the existing authenticated boundary. Do not
   change the MCP Runtime or introduce an unauthenticated/internal bypass.
4. Extend the existing callback DTO/schema with required bounded
   `investigationProtocol` for new investigation callbacks. Its version is
   `story-context-investigation-trace/v1`; it includes task, execution and
   correlation identities plus a bounded sequence of PLAN,
   ACTION_DISPATCHED, FINAL or TERMINAL events. Python reports only observed
   phases/action IDs/capabilities/terminal reason, not hidden reasoning. Core
   validates identity, ordering, uniqueness and correspondence with actions;
   Core action authorization, result and budget fields remain sourced solely
   from Core state. Old callbacks without this optional field remain readable.
5. Extend the C evaluation adapter to read the trace by the returned task ID,
   verify task identity/correlation, preserve source-authority labels, and
   capture the returned events into immutable raw trace artifacts. Missing,
   duplicate, or contradictory event sets are marked incomplete.
6. Add backend, MCP, AI Engine, and harness tests for the positive and negative
   scenarios in the Story, including the exact Story 0257 range-read flow.

## Ordering

1. Confirm DTO/response allow-list against Story approval.
2. Implement Core projection and authorization tests.
3. Implement MCP authenticated passthrough and tests.
4. Implement callback phase-event transport only if the approved inspection
   confirms it is necessary.
5. Implement adapter collection and raw artifact regression tests.
6. Run focused offline suites, then the approved broader checks.
7. Review confidentiality, correlation, and negative cases before reporting.

## Validation Commands

Run focused test classes first, followed by the applicable offline module and
AI Engine suites. Expected checks:

```bash
./mvnw -o test
ai-engine/.venv/bin/python -m pytest <focused-investigation-trace-tests>
ai-engine/.venv/bin/python -m pytest ai-engine/tests/test_devlog_ai_abc_*.py
git diff --check
```

The integrated provider-free scenario must show zero external provider and
network calls. No live service, external network, credentials, or provider is
needed or authorized.

## Risks / Stop Conditions

- Stop before implementation if the approved read permission does not
  authorize the proposed task-scoped fields.
- Stop if the required event cannot be sourced without adding private model
  reasoning.
- Stop if the exact event owner/correlation cannot be established.
- Do not broaden existing project/task authorization or expose raw task state.
- Do not reconstruct Gate 4 C's empty trace.

## Approval Gate

Human approval of this exact Story, Repository Analysis and Implementation
Plan, with the contract constraints recorded in the Story, was granted on
2026-11-28. Implementation is authorized within this plan. Acceptance,
commit/push, provider calls, live execution and Gate 5 remain unauthorized.
