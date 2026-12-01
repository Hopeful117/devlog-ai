# Repository Analysis - Story 0257

## Status

**APPROVED BY HUMAN ON 2026-11-28 - IMPLEMENTATION AUTHORIZED WITH THE SEPARATE TASK-STATE DESIGN BELOW.**

## Repository State

- Repository: `/home/ludo/workspace/devlog-ai`
- Worktree: `/home/ludo/workspace/devlog-ai/.claude/worktrees/mcp-devlog-repair-adbcf2`
- Branch: `claude/devlog-responses-reliability-9ea9a2`
- HEAD: `a85c259df6f6c5d2c337dc5ce548de24e4407290`
- Staging area: empty
- Pre-existing modifications at mission start: the two provider-free reproduction
  tests in `SelectedFileContentEnricherTest` and
  `InvestigationCapabilityExecutionServiceTest`; preserved.
- No untracked files at mission start.
- Other checkouts were not modified.

## Question

Can `READ_EVIDENCE_RANGE` retrieve source/test lines outside the initial
enrichment prefix at the task's pinned revision, while retaining exact scope,
source identity, budgets, citable evidence and the immutable initial snapshot?

## Findings

### Current loss point

`RepositoryContentPolicy` defaults to six enriched files, 4,000 characters per
file and 12,000 characters total. `SelectedFileContentEnricher` passes its
computed remaining character limit to `SecureRepositoryContentReader.read`;
that reader returns a safe prefix with status `TRUNCATED`. This is the intended
initial-context policy, not an implementation defect.

`InvestigationCapabilityExecutionService.projectResult` currently calls
`slice(evidence.content().text(), startLine, endLine)` for a read action.
For ordinary `SOURCE_FILE`/`TEST_FILE` evidence this is the already-enriched,
possibly truncated prefix. A valid requested line beyond that prefix can
therefore be represented as `RESULTS` with empty content. Two deterministic
tests in this worktree demonstrate both behaviors.

### Existing pinned-resolution seam

- `EvidenceResolutionFacade` dispatches canonical references to family
  resolvers.
- `PinnedDocumentEvidenceResolver` accepts a `document:{sourceId}:{path}@{revision}`
  reference, synchronizes that exact revision, checks the resolved revision, and
  reads through `SecureRepositoryContentReader.readComplete`.
- The reader enforces repository-relative path containment, excludes configured
  paths and symlinks, bounds file size through `CollectorLimits`, and applies a
  read timeout.
- `InvestigationCapabilityExecutionService.resolveEvidence` already uses this
  seam for `ENGINEERING_STORY` documents. Ordinary source/test files currently
  are not resolved through it.
- `RepositoryContextAdapter` requires exactly one active source for a pinned
  execution and builds a `RepositoryRevisionScope` carrying project, source,
  revision and workspace identity.

This provides a plausible reuse path. It does not authorize a client-supplied
source or reference: Core must derive the document reference only after checking
the selected evidence's path/provenance against the action scope and pinned
revision scope.

### Range and action contract

- `READ_EVIDENCE_RANGE` uses 1-based line numbers, inclusive start/end, with a
  maximum of 500 lines.
- `InvestigationCapabilityActionValidator` checks action identity, project,
  revision, path syntax/scope, capability limits and remaining cumulative
  budgets before retrieval.
- The action carries existing `maximumBytes` and `maximumTokens`; the execution
  service applies them to the returned summary/content. Action service accounting
  records result bytes and estimated tokens.
- Current slicing uses `split("\\R", -1)`, so a final line terminator produces a
  terminal empty element. Current code returns an empty slice when start is past
  available lines and silently shortens a partial EOF range, while reporting
  requested rather than actual bounds. There is no established explicit EOF
  outcome in the result contract.

### Evidence identity, grounding and dynamic results

- Source/test evidence has canonical Core references and provenance in the
  initial `RepositoryContext`; the task's typed AI-reference mapping scopes
  evidence to the execution/project revision.
- `StoryContextInvestigationActionService` persists action results in the
  `investigation.actions` portion of `AiTask.contextSnapshot`, appends citable
  entries to the snapshot grounding contract and updates
  `aiReferenceMappingSnapshot`.
- `TaskSnapshotEvidenceResolver` currently resolves final evidence assertions
  only against `selectedKnowledgeSnapshot.context.repositoryEvidence`. It
  requires `content.status == COMPLETE` and resolves locators/digests against
  that initial snapshot. It does not consult `investigation.actions`.
- Therefore simply returning new range text under an existing file reference is
  insufficient to prove final citations against that text. For an initially
  truncated reference, the callback's current resolver cannot bind the later
  range from the action record.

## Governing Contract and Conflict

ADR-069 §13 says the submitted execution snapshot is immutable after
`SUBMITTED`; callback data may append validation outcome and non-trusted result
data. §14 also says callback results cannot add a grounding reference. ADR-068
requires Core-authorized typed references and deterministic resolution.
ADR-063 §44 allows shared, revision-aware resolution while keeping authorization,
retrieval and grounding policy with their existing owners. Stories 0184, 0230 and
0231 require Core-authorized bounded reads, exact revision, provenance,
canonical references, unchanged budgets and fail-closed behavior.

The source resolver extension itself fits these boundaries. The complete
requested feature does not yet have an approved persistence/grounding seam:
current action code mutates `contextSnapshot` after submission, while the
requested implementation must preserve the initial snapshot and make dynamically
returned ranges usable by final grounding.

**Resolution:** the human approved a distinct task-owned `AiTask.investigation_state`
JSONB record. It will hold bounded action results, usage and dynamic grounding
additions. The submitted `contextSnapshot`, initial grounding contract and
`aiReferenceMappingSnapshot` remain unchanged after submission. Final Core
validation may derive a transient typed mapping from initial authority plus
successful persisted action results, and must resolve the exact cited locator
against those results. This does not grant authority based on callback input.

## Proposed Bounded Approach (Conditional)

Following the human-approved architecture decision:

1. Keep `RepositoryContentPolicy`, initial enrichment, and the submitted
   projection/snapshot unchanged.
2. For `SOURCE_FILE`/`TEST_FILE` read actions only, verify the repository
   evidence and its `originatingFile`, repository source ID, project and resolved
   revision against the authorized action and `RepositoryRevisionScope`.
3. Build the internal canonical `document:` reference in Core and resolve through
   `EvidenceResolutionFacade`; verify returned path and revision.
4. Extract the requested range from the bounded reader result, then enforce the
   existing action byte/token limits. Never send the full file to Python.
5. Keep the existing Story resolution branch and fail-closed behavior for all
   other evidence kinds.
6. Persist the exact bounded result, usage and any Core-authorized dynamic
   grounding additions in `AiTask.investigation_state`, distinct from the
   immutable submitted projection and initial reference mapping. Final Core
   grounding resolves the requested locator against that record and verifies
   its reference, source, project, revision, provenance and returned line bounds.
7. Define truthful existing-outcome behavior for EOF, empty files and partial
   ranges; add no protocol status unless no existing outcome can represent it.

The persistence/grounding item is not authorized for implementation until the
human resolves the ADR-069 conflict. Do not choose a new table, snapshot mutation
or grounding extension by inference.

## DevLog Context Limitation

No DevLog Story Agent or other remote/provider-backed preflight was invoked
because this mission prohibits provider and external network calls. Repository
Stories, ADRs and current code were used; no external engineering-memory
freshness claim is made.

## Approval Gate

The human approved this Repository Analysis, the Implementation Plan and the
separate task-state persistence/grounding design on 2026-11-28. Production
implementation is authorized within Story 0257 only.

## Implementation Reconciliation

The findings above describe the repository before implementation. The approved
separate `AiTask.investigation_state` boundary resolved the persistence and
grounding concern. Implementation and validation evidence are recorded in
`implementation-report.md`. The human accepted Story 0257 on 2026-11-28;
remaining accepted reservations are recorded in the Story and implementation
report.
