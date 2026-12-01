# Implementation Report - Story 0257

## Status

**ACCEPTED — 2026-11-28.**

The human project owner explicitly accepted Story 0257 on 2026-11-28, confirming
AC-1 through AC-11 and the validation results below. The acceptance and this
report do not mark the Epic complete. A single local commit is authorized; no
project-remote push, provider call or live evaluation is authorized.

## Human Acceptance

Decision: **ACCEPTED** by the human project owner on 2026-11-28.

The human confirmed all acceptance criteria AC-1 through AC-11 using the
evidence mapped below and accepted the following remaining reservations:

- **Story ID 0257:** local availability is demonstrated; DevLog/global registry
  availability was not checked offline. Verify before DevLog registration or
  remote integration.
- **Migration V97:** migration compatibility against migrations on other
  branches must be checked before integration onto a newer branch. Do not
  renumber it in this commit.
- **Story Agent HTTP 500:** remains a separate anomaly with no established
  causal relation to the number collision. The repository workflow does not
  require successful Story Agent analysis for this acceptance; no re-run was
  performed.
- **Response quality:** this Story's technical results do not establish
  qualitative improvement in DevLog Agent responses. Measure that at a later
  Agent Response Reliability Epic gate.

## Result

Core retrieves authorized source and test ranges from the task's pinned Git
revision, including lines outside the bounded initial enrichment prefix. It
persists investigation actions separately from the submitted context snapshot
and grounds callback citations only against successful, task-owned persisted
reads. The initial context snapshot and its digest remain unchanged.

The implementation uses the approved `AiTask.investigation_state` JSONB boundary.
Production scope, prompts, budgets, providers, search behavior and the A/B/C
harness were not expanded.

## Identity Reconciliation

| Artifact | Previous identity/reference | Current identity/reference | Change |
|---|---|---|---|
| Story folder | `docs/stories/0246-revision-pinned-evidence-range-resolution/` | `docs/stories/0257-revision-pinned-evidence-range-resolution/` | Renamed this Story's local folder |
| `story.md` | Story 0246 | Story 0257 | Updated title/status and recorded the identity reconciliation |
| `repository-analysis.md` | Story 0246 | Story 0257 | Updated title/authorization identity; retained historical analysis and added reconciliation |
| `implementation-plan.md` | Story 0246 | Story 0257 | Updated title/authorization identity; added actual execution record |
| `implementation-report.md` | Not present | Story 0257 | Added the repository-standard implementation report with validation evidence |
| Epic reference | No reverse link | Story 0257 link | Added a related-story link under Epic references |
| Roadmap | No story-specific reference | No change | The roadmap contains no individual Story registry/reference to migrate |
| Production/tests | No Story-number dependency found | No change | No technical references to 0246 were identified |

The other Story 0246, “MCP Renewal Supervisor Race,” is not present in or
modified by this worktree's Story directory. Its canonical folder and documents
remain intact in the locally available `origin/main` tree.

The locally available branches/worktrees and `origin/main` show Story 0256 as
the highest numbered Story and no Story 0257 before this migration. The
repository requires an explicit `storyNumber` for `register_engineering_story`;
no automatic allocator was found. Because this mission was offline and did not
query the DevLog registry, global availability of 0257 cannot be established.
The human approved 0257 as this Story's local identity.

## Acceptance-Criteria Evidence

| Criterion | Evidence |
|---|---|
| AC-1: source range beyond initial prefix | `InvestigationCapabilityExecutionServiceTest.readRangeRecoversLinesDiscardedByDocumentEnrichmentAtPinnedRevision`; Core integration `dynamicallyReadRangeIsPersistedGroundedByCallbackAndTaskScoped` |
| AC-2: test-file range | `InvestigationCapabilityExecutionServiceTest.testFileRangeUsesThePinnedDocumentResolver`; `PinnedInvestigationGitIntegrationTest.sourceAndTestRangesComeFromPinnedCommitNotHeadOrMutableWorkspace` |
| AC-3: requested revision, not HEAD; unavailable revision fails closed | `PinnedInvestigationGitIntegrationTest.sourceAndTestRangesComeFromPinnedCommitNotHeadOrMutableWorkspace`; `unavailablePinnedRevisionFailsClosedWithoutHeadFallback` |
| AC-4: Story evidence retained; unsupported evidence remains unavailable | `InvestigationCapabilityExecutionServiceTest.readReturnsOnlyRequestedLineRange`; `emptyResultsAreExplicitAndDoNotInventEvidence`; `unavailableStoryDocumentRemainsExplicitlyUnavailable` |
| AC-5: scope/source/revision rejection before unauthorized read | `InvestigationCapabilityExecutionServiceTest.mismatchedEvidenceSourceIsRejectedBeforePinnedDocumentRead`, `rejectsRevisionMismatchBeforeRepositoryAccess`, `rejectsOutOfScopeReadPathBeforeRepositoryAccess`, and `missingStoryRevisionScopeIsExplicitlyUnavailable` |
| AC-6: truthful ranges and EOF/empty-file behavior | `requestedRangePastEndOfPinnedFileIsUnavailableRatherThanEmptySuccess`, `partialEndOfFileRangeReportsOnlyTheLinesActuallyReturned`, and `emptyFileHasNoReadableLineRange` |
| AC-7: existing budgets and reader controls | `InvestigationCapabilityExecutionServiceTest` and `StoryContextInvestigationActionServiceTest` cover bounded results, accounting and persisted action state; the focused suite passed |
| AC-8: dynamic grounding and immutable initial snapshot | `TaskSnapshotEvidenceResolverTest.resolvesPinnedRangeFromSeparatePersistedInvestigationStateWithoutMutatingSnapshot`; Core integration `dynamicallyReadRangeIsPersistedGroundedByCallbackAndTaskScoped` |
| AC-9: initial enrichment limits/regression | `SelectedFileContentEnricherTest`; initial enrichment limits were not changed |
| AC-10: deterministic, provider-free tests | Local Git fixtures (including a temporary local bare-repository push) and Testcontainers-backed Core tests; no Q1 oracle or named DevLog classes are used |
| AC-11: no provider or external network call | Maven ran with `-o`; fixtures use local Git repositories and local Testcontainers only |

## Cross-Task Grounding Proof

The initial negative callback fixture accidentally submitted Task B with a
submission digest equivalent to Task A. The idempotency/reuse behavior therefore
returned Task A's already-terminal task, causing the duplicate callback to be
ignored before the intended cross-task authorization assertion. This was a
fixture defect, not evidence of a production authorization bypass.

The fixture now gives Task B a distinct causal question and verifies:

1. Task B has its own task identity and no successful read in its initial state.
2. A citation to Task A's range is rejected and no Task B analysis is persisted.
3. A forged alias/range is rejected.
4. After Task B performs its own authorized `READ_EVIDENCE_RANGE`, the same
   canonical range reference can be grounded and persisted for Task B.
5. Task A's investigation state remains unchanged, and both tasks retain their
   original context snapshots and digests.

## Validation

| Command | Result |
|---|---|
| Focused Core/investigation/grounding tests (`StoryContextCoreIntegrationTest`, `PinnedInvestigationGitIntegrationTest`, `InvestigationCapabilityExecutionServiceTest`, `StoryContextInvestigationActionServiceTest`, `TaskSnapshotEvidenceResolverTest`, `StoryContextResultValidatorTest`) | 52 tests; 0 failures, 0 errors, 0 skipped |
| `./mvnw -o test` | BUILD SUCCESS; 1,991 tests; 0 failures, 0 errors, 0 skipped |
| `git diff --check` | PASS |

The full test run emitted connection-pool teardown warnings after local
Testcontainers databases had closed; the test process reported BUILD SUCCESS
and zero test failures or errors.

The pinned-Git fixture creates and pushes only to a temporary local bare
repository under its test workspace. It does not contact or push to a project
remote.

## Separate HTTP 500 Anomaly

The previously observed HTTP 500 during Story Agent analysis is a separate,
unresolved anomaly. No causal relationship to the Story-number collision has
been demonstrated. The Story Agent was not relaunched for this mission. The
previous DevLog context retrieval had completed as task/snapshot
`274e42ce-3422-4857-993e-5823199ea5ab`, but was marked stale and truncated and
provided no decisive identity-allocation rule. The
repository workflow does not state a successful Story Agent analysis as a
prerequisite to human acceptance; if a separate governance authority imposes
that requirement, human acceptance must wait for that gate.

## Governance and Delivery

- Identity reconciliation: local draft 0246 → Story 0257. The distinct existing
  Story 0246 remains untouched.
- Status: accepted by the human project owner on 2026-11-28.
- The human authorized one coherent local implementation commit:

  `fix(investigation): resolve evidence ranges at pinned revisions`

- Include the implementation, migration, tests, and this Story's documents.
  Exclude unrelated pre-existing changes, generated files, credentials and
  personal configuration.
- No project-remote push is authorized.
