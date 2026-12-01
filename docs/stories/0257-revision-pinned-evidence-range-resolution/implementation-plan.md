# Implementation Plan - Story 0257

## Status

**APPROVED BY HUMAN ON 2026-11-28 - IMPLEMENTATION AUTHORIZED WITHIN STORY 0257.**

The human approved the plan and the distinct `AiTask.investigation_state` JSONB
execution record. The submitted `contextSnapshot` and initial
`aiReferenceMappingSnapshot` remain immutable after submission.

## Scope

Change only Core handling and validation of `READ_EVIDENCE_RANGE` for
`SOURCE_FILE` and `TEST_FILE`, plus the minimum task-owned persistence/grounding
work approved by the human. Preserve the current initial context, action
contracts and budgets. Do not change `SEARCH_EVIDENCE`, Python, prompts,
providers, models or campaign tooling.

## Planned Changes

1. **Core source resolution**
   - Extend `InvestigationCapabilityExecutionService` to resolve source/test
     content for a valid read action using the existing
     `EvidenceResolutionFacade`/`PinnedDocumentEvidenceResolver`.
   - Derive the internal `document:{sourceId}:{path}@{revision}` reference from
     the Core-owned `RepositoryRevisionScope` and authorized evidence; never
     accept a caller-selected source or resolver reference.
   - Require evidence kind to be `SOURCE_FILE` or `TEST_FILE`; verify path,
     provenance source ID, project and action revision before resolving.
   - Verify the returned payload path and revision exactly. Map unavailable,
     mismatched or unsupported resolution through existing fail-closed outcomes.

2. **Range and budget handling**
   - Extract only the requested 1-based inclusive range from resolved pinned
     content.
   - Apply the existing bytes/tokens limits to summary plus returned range and
     retain existing cumulative action accounting.
   - Preserve `CollectorLimits` maximum file size and read timeout.
   - Define exact EOF/empty-file behavior using existing typed outcomes and
     truthful returned bounds. Reject wholly unavailable ranges; expose partial
     EOF ranges only with actual returned bounds.
   - Do not increase any limit or use the Java symbol-input limit for file
     resolution.

3. **Dynamic evidence retention and final grounding**
   - Persist mutable usage/actions/results/dynamic grounding additions in
     `AiTask.investigation_state`; do not mutate the submitted projection,
     `contextSnapshot`, initial grounding contract or initial reference mapping.
   - Extend Core's final evidence resolver to accept a dynamic range only when
     backed by the persisted successful action result for the same typed
     reference, project, source, revision, provenance and line interval.
   - Resolve and hash the exact range content. Reject references/locators without
     a matching action result. Preserve the original initial-snapshot resolution
     path unchanged.
   - Preserve existing trust classification and allow-list authority; no
     provider-supplied reference can add its own authority.

4. **Tests**
   - Retain both initial reproduction tests; change only the
     `READ_EVIDENCE_RANGE` regression from empty-result expectation to successful
     beyond-prefix retrieval once the implementation exists.
   - Add local, synthetic two-commit repository fixtures to prove requested
     revision versus HEAD behavior without network.
   - Add source/test, Story/non-supported type, path/source/project/revision
     authorization, no-read-on-rejection, resolution failure and no-fallback
     cases.
   - Cover inclusive line bounds, in-prefix, beyond-prefix and crossing-prefix
     reads, partial/wholly past EOF, invalid range, empty file, blank lines and
     actual returned locator.
   - Cover existing action byte/token and cumulative budgets, reader max-size
     and timeout behavior, action accounting, exact provenance and dynamic final
     grounding. Verify the initial snapshot digest and content remain unchanged.

## Validation Sequence

1. Run focused `InvestigationCapabilityExecutionServiceTest`,
   `StoryContextInvestigationActionServiceTest`,
   `TaskSnapshotEvidenceResolverTest`, pinned document resolver tests, and
   `SecureRepositoryContentReaderTest`.
3. Run the relevant investigation, evidence-resolution, snapshot, budget,
   grounding and Story Context backend test classes.
4. Run provider-free integration simulations only if the repository command is
   confirmed not to contact a network or provider.
5. Run `./backend/mvnw -pl backend -am clean verify -B` if local dependencies
   are available; do not install dependencies from a remote source during this
   mission.
6. Run `git diff --check`, inspect the complete diff/status, and verify no other
   checkout, prompt, policy, budget, provider, harness or oracle changed.
7. Report test counts and limitations. Stop for human Story acceptance; no
   commit or push.

## Risks and Decision Points

- **Snapshot/grounding persistence:** use the human-approved separate
  `AiTask.investigation_state` record. Keep initial task context and mapping
  unchanged; final Core validation must prove dynamic citations from persisted
  successful action results.
- **Read cost:** the existing pinned document resolver loads a complete file
  before returning it. This is bounded by `CollectorLimits` size and timeout,
  but the maximum and exact test seam must be verified before implementation.
  If those bounds are absent or insufficient, stop and propose a minimal safe
  read interface rather than bypassing them.
- **EOF representation:** current contract does not explicitly define actual
  returned bounds for a partial range or a result for a wholly out-of-file
  range. Use existing outcomes and bounded diagnostics; do not add a protocol
  status without separate approval.
- **Canonical identity:** initial repository file references may not encode
  revision in their string form. The typed task mapping and grounding contract
  must bind the reference to project/revision/provenance and the exact dynamic
  range; do not attach different content to a reference without that binding.
- **Offline build:** Maven may require dependencies not already cached. Do not
  access remote repositories; report an unavailable validation if so.

## Explicit Non-Goals

- No initial content policy change.
- No global or per-action budget increase.
- No prompt/model/provider changes.
- No SEARCH behavior changes.
- No Python repository access or new retrieval architecture.
- No live evaluation, oracle influence, staging, commit or push.

## Execution Record

The approved plan was implemented without changing its functional scope.
Final validation results and acceptance-criteria evidence are recorded in
`implementation-report.md`. The human accepted Story 0257 on 2026-11-28 and
authorized one local commit under the subsequent acceptance mission. The earlier
implementation-phase no-commit boundary is preserved as historical scope;
push remains unauthorized.
