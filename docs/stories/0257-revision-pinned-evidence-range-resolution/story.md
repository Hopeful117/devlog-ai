# Story 0257 - Revision-Pinned Evidence Range Resolution

## Status

**ACCEPTED — 2026-11-28.**

Functional scope, Repository Analysis and Implementation Plan were approved by
the human on 2026-11-28. The human project owner accepted this implemented
Story on 2026-11-28 after confirming AC-1 through AC-11 and the recorded
backend, targeted-test and diff-check results.

**Identity reconciliation:** this local Story was initially drafted as 0246.
That number is already assigned to the separate “MCP Renewal Supervisor Race”
Story, which remains unchanged. This Story is now 0257; its scope and approval
history are unchanged.

The human approved the bounded `READ_EVIDENCE_RANGE` behavior and authorized
this Story, its Repository Analysis, its Implementation Plan, and implementation
on 2026-11-28. The approval includes the separate task-owned investigation state
described below, which leaves the submitted context snapshot and reference
mapping unchanged. The subsequent human acceptance is recorded below. No
provider call or live evaluation was performed. A local commit is authorized by
the current mission; no push is authorized.

## Human Acceptance

The human project owner explicitly accepted Story 0257 on 2026-11-28.
Acceptance covers AC-1 through AC-11, supported by the validation results in
`implementation-report.md`: 1,991 backend tests and 52 targeted tests passed
with zero failures or errors, and `git diff --check` passed.

Accepted reservations:

- 0257 is locally available; DevLog/global registry availability was not
  verified offline. Verify before registering it in DevLog or remote integration.
- Migration `V97__add_ai_task_investigation_state.sql` is part of this Story;
  check for migration-number conflicts before integrating onto a newer branch.
- The prior Story Agent HTTP 500 remains a separate, non-blocking anomaly; no
  causal link to the Story-number collision was established.
- This technical acceptance does not establish qualitative improvement in
  DevLog Agent responses; measure that at a later Epic gate.

## Epic

[Fiabiliser les réponses DevLog pour les agents](../../epics/agent-response-reliability/epic.md)

## Problem

`SelectedFileContentEnricher` intentionally bounds initial repository evidence
to six files, 4,000 characters per file and 12,000 characters in aggregate.
Ordinary source and test evidence is therefore a bounded prefix. The existing
`READ_EVIDENCE_RANGE` action slices that enriched text, so authorized lines
beyond the prefix are inaccessible. In the reproduced case the action reports
`RESULTS` with empty content for a line range that does not exist in the prefix.

## Goal

Allow Core to resolve an authorized `SOURCE_FILE` or `TEST_FILE` at the
investigation's exact pinned source and revision, then return only the requested
bounded line range. Initial context preparation, its policy and its diagnostics
remain unchanged.

## Governing Artifacts

- ADR-006 - AI Proposal and Knowledge Promotion Workflow
- ADR-063 - Engineering Context Retrieval and Composition Architecture
- ADR-067 - DevLog Engineering Story Context Agent
- ADR-068 - Typed AI References and Grounding
- ADR-069 - Canonical Engineering Context Boundary
- ADR-079 - Multi-Layer Context Budgets and Provider-Incomplete Diagnostics
- Story 0184 - Bounded Story Context Investigation and Targeted Retrieval
- Story 0230 - Core Citable Evidence Resolution for Story Context Investigation
- Story 0231 - Core Search Evidence Resolution for Story Context Investigation
- Story 0242 - Story Context Revision Pinning
- Story 0243 - Requested Evidence Content Delivery
- Story 0244 - Pinned Investigation Action Retrieval
- The human-approved Mission - Revision-Pinned Evidence Range Resolution

## In Scope

- Reuse Core's existing evidence-resolution facade and pinned document resolver
  to materialize source/test content at the action's pinned revision.
- Preserve action path authorization and additionally verify that evidence
  provenance, repository source identity, project and revision agree with the
  execution's `RepositoryRevisionScope`.
- Extract the requested range from the resolved source, not from the bounded
  initial content prefix; return only the requested range to the caller.
- Preserve existing byte, token, result-count, line-count, action-count and
  elapsed-time budgets, as well as reader path, file-size and timeout controls.
- Preserve canonical reference, source provenance, trust, revision and an
  accurate returned line locator.
- Make out-of-file ranges explicit; never return an empty or partial range as if
  it represented the entire requested range.
- Preserve Story-document resolution and fail-closed behavior for unsupported
  evidence types.
- Ensure final grounding can resolve a dynamically retrieved range without
  changing or broadening the immutable initial context snapshot.
- Keep dynamic investigation evidence distinct from initial selected evidence.
- Add provider-free tests for source/test kinds, pinned revisions, authorization,
  range boundaries, reader and action budgets, grounding and snapshot identity.

## Out of Scope

- Changes to initial enrichment limits, selection, ranking or retrieval policy.
- Changes to `SEARCH_EVIDENCE`, prompts, Python, providers, models, loop policy,
  global/action budgets, MCP Runtime or the A/B/C harness.
- Q1-specific behavior, oracle-based production selection, RAG, or direct
  repository access for Python.
- Relaxing reference, scope, revision, trust, provenance or grounding checks.
- Any live provider evaluation, commit, push or Story acceptance.

## Architectural Constraints

1. Java/Core remains authoritative for project, source, path, revision,
   authorization, evidence identity, trust, grounding and budgets.
2. Resolution uses the exact source and revision in the authorized
   `RepositoryRevisionScope`; missing or mismatched identity fails closed.
3. The document resolver and `SecureRepositoryContentReader` remain the only
   repository-content read path. Their path, maximum-file-size and timeout
   controls remain effective.
4. Python receives only the bounded range returned by Core.
5. The original submitted context/projection snapshot and its digest remain
   immutable. Dynamic results and dynamically authorized references are retained
   in a separate task-owned `investigation_state` record and validated by Core.
6. A dynamically returned range is citable only through a Core-authorized
   reference, matching source/project/revision/provenance and a locator whose
   resolved content is the persisted action result.
7. Existing action accounting remains authoritative and each action is
   accounted for exactly once.
8. Unsupported evidence types and failed resolution never fall back to the
   current repository HEAD or to another source.

## Acceptance Criteria

1. An authorized `SOURCE_FILE` range beyond the initial enriched prefix returns
   the matching content from the pinned revision.
2. The same behavior is available for `TEST_FILE`.
3. A two-revision fixture proves the result comes from the requested revision,
   even when another revision is available as HEAD; unavailable revisions fail
   explicitly.
4. Story evidence retains its existing resolution behavior; unsupported evidence
   types remain non-readable.
5. Out-of-scope, unknown, mismatched-source, mismatched-project, falsified-path
   and unauthorized-revision requests cause no unauthorized source read.
6. In-range, prefix-crossing, beyond-prefix, partially past EOF, wholly past EOF,
   invalid, empty-file and genuinely blank-line cases have explicit and truthful
   locators/results.
7. File-size, read-timeout, action bytes/tokens, cumulative budgets, action count
   and maximum range limits are unchanged and tested.
8. Dynamic result provenance and content can be validated for final grounding
   without mutating the submitted context/projection snapshot or weakening
   reference validation.
9. Initial context limits remain 6 files, 4,000 characters per file and 12,000
   characters total; the enrichment truncation regression remains green.
10. Tests are deterministic, provider-free and independent of Q1, named DevLog
    classes or the Q1 oracle.
11. No provider or external network call occurs.

## Required Gates

- Repository Analysis and Implementation Plan approved by the human on
  2026-11-28.
- ADR-069 immutable-snapshot / dynamic-result persistence boundary resolved by
  the approved separate `AiTask.investigation_state` JSONB record; the submitted
  `contextSnapshot` and `aiReferenceMappingSnapshot` remain unchanged after
  submission.
- Focused Core tests, applicable backend tests and `git diff --check`.
- Human Story acceptance remains separate from technical completion.

## Approved Persistence and Grounding Boundary

`AiTask.investigation_state` is mutable execution state, not part of the
submitted context/projection snapshot. It stores investigation usage, bounded
action results and Core-authorized dynamic grounding additions. Each action
remains serialized by the existing task row lock. The final Core evidence
resolver may construct an in-memory typed-reference view from the immutable
initial mapping plus only those dynamic references backed by successful,
persisted, in-scope action results. It must validate the requested locator
against that exact result. It must not write additions into
`contextSnapshot`, `aiReferenceMappingSnapshot` or the initial grounding
contract. No callback-supplied value creates authority.
