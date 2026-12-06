# Story 0287 — Technical acceptance report

## Repository state and governance

- Dedicated worktree: `/tmp/opencode/story0287-documentary-evidence-integrity`
- Branch: `story/0287-documentary-evidence-integrity`
- Reference/base and HEAD: `38fd8aba1dff5913994e8ac14b04738fbe3097ca`
- Story 0287 remains `IN_PROGRESS`; no lifecycle completion or Git integration action was performed.
- Story 0286 remains `COMPLETED`; ADR-088 remains `ACCEPTED`.
- DevLog runtime context/Story Agent calls, providers, embeddings, real generation, ingestion, synchronization, indexing and V1–V3 runtime calls were not performed.
- Operational verdict remains `DOCUMENTARY_LOOKUP_PARTIALLY_VALIDATED`; semantic quality is `NOT_RUN`; Product Value Validation is `NOT_EVALUATED`.

## Implementation summary

The authorized changes address the three bounded defects in the Story: canonical structured Story evidence can be delivered without passage text when its identity and provenance qualify; explicit, valid Story identity is preserved through existing Core selection subject to authorization and existing budgets; and freshness projection retains the established revision/checkpoint distinctions. Tests were added at mapper, selector, delivery and actual MCP-handler → HTTP → Core integration boundaries. No new selection pipeline, ranking bonus, global budget, persistence, or public contract was introduced.

The actual HTTP integration exercises production project-membership authorization. Its test fixture maps known test credentials to principals; it does not replace or stub `CoreProjectAuthorizationService`.

## Validation evidence

### Focused verification

Executed from the dedicated worktree:

```bash
./backend/mvnw -B -o -pl backend,mcp-server -am \
  -Dtest=BudgetedDiverseEvidenceSelectorTest,DocumentaryContextDeliveryTest,DocumentaryContextCoreHttpIntegrationTest \
  -Dsurefire.failIfNoSpecifiedTests=false test
```

Result: `BUILD SUCCESS`. Surefire reports:

- `BudgetedDiverseEvidenceSelectorTest`: 13 passed.
- `DocumentaryContextDeliveryTest`: 7 passed.
- `DocumentaryContextCoreHttpIntegrationTest`: 3 passed.

The related mapper test report records 18 passed, 0 failures/errors/skips. The earlier completed focused run also exercised it; the final focused command selected the three classes above.

The integration tests cover authorized preservation; an outsider without project membership; wrong-project, missing and malformed Story identifiers; and strict lookup without `storyId` in a fixture with competing Stories and decisions. Assertions include no fabricated evidence/status, no explicit-preservation explanation or special delivery marker without an ID, unchanged candidate scores, existing budget limits, and no observed generation, embedding, submission, investigation, ingestion or indexing effects. The test verifies no new task/queue rows for the exercised lookups.

Exact integration evidence:

- AC-287-13: `DocumentaryContextCoreHttpIntegrationTest.explicitStoryPreservationRespectsProjectAuthorizationAndCanonicalScope` executes the authorized positive control and negative outsider, wrong-project Story, nonexistent Story UUID, and malformed UUID cases through the MCP handler/real Core HTTP route. It checks refusal/no leaked Story content for unauthorized and wrong-project cases, no fabricated evidence for the missing ID, HTTP 400 for malformed identity, and no task/queue or instrumented external-boundary effects.
- AC-287-14: `DocumentaryContextCoreHttpIntegrationTest.documentaryStrictWithoutStoryIdUsesOrdinarySelectionAndExistingBudgets` executes strict lookup with a null Story ID and two canonical Stories plus competing decisions. It asserts the request scope has no Story ID, no explicit-preservation selection reason/marker, ordinary decision selection, existing item/token ceilings, unchanged scores, and no explicit-preservation score explanation.
- Integrated delivery of canonical Story status and the relevant accepted ADR passage is asserted in `strictMcpLookupCrossesHttpAndRealCoreSelectionWithoutExecutingExternalBoundaries`.
- Historical paths: the pre-existing strict route/MCP operation remains separate from legacy requests, and delivery tests still admit an existing passage-based Story representation. No legacy route, historical analysis/investigation path, ranking policy, score, or global budget is changed. Story 0286’s strict integration boundary checks remain in the same executed integration class; its 26-criterion acceptance evidence remains documented in the Story 0286 report. This does not claim that every historical regression suite was rerun here.

### Broader regression evidence and incident

- The earlier broad backend run recorded 2,331 tests passed and 5 skipped; its MCP Story Agent integration had one HTTP 500 because the test context omitted `story-context.output-token-ceiling`.
- The failure was configuration/test-context setup (`IllegalStateException: Operational Story Context output ceiling is not configured`), before final AI submission. The deterministic test client was used; no external provider was called.
- The targeted rerun with `-Dstory-context.output-token-ceiling=2500` passed (1 test). This is a test-process property only; no application configuration or budget was changed.
- A prior MCP-wide run reported 199 tests with one error, attributable to that same missing property. The targeted corrected rerun passed the Story Agent test. The complete broad suite was not rerun after the focused Story 0287 tests; therefore a fully green post-change broad suite is **not claimed**.
- Story 0286's acceptance report records its historical technical validation, including the 26-criterion matrix and applicable Story 0282 integration; it is provenance, not a substitute for rerunning all historical suites in this Story's worktree.

## Acceptance criteria matrix

| Criterion | Evidence and disposition |
|---|---|
| AC-287-01 | Delivery tests cover canonical structured Story qualification, all lifecycle statuses, and target present/absent without synthesizing a target. |
| AC-287-02 | Delivery qualification tests cover malformed/incoherent identity and provenance, unknown status, supplied target validation, noncanonical same-reference evidence, and unchanged legitimate historical admission. |
| AC-287-03 | Integrated fixture distinguishes canonical lifecycle status from conflicting pinned Story-file text; the evidence remains separately sourced. |
| AC-287-04 | Delivery tests exercise oversized evidence followed by admissible evidence, Unicode/escaping and the final serialized-size bound. |
| AC-287-05 | Delivery tests preserve Core selected count/digest semantics and verify distinct-identity accounting, omissions, partial delivery and delivered-reference coherence. |
| AC-287-06 | Mapper tests cover current, partially fresh and stale checkpoint combinations while retaining source and revision information. |
| AC-287-07 | Mapper tests cover unknown/no-baseline/historical/source-mismatch and unavailable/incompatible checkout uncertainty, including historical baseline verification. |
| AC-287-08 | Integrated MCP → HTTP → Core → MCP fixture asserts delivery of canonical `COMPLETED` Story evidence and relevant accepted ADR passage at the pinned revision; generic competitors remain present. |
| AC-287-09 | Instrumented test boundaries assert zero observed lookup-attributable generation, embedding, analysis submission, investigation, ingestion and indexing activity; task/queue counts remain unchanged. This is limited to instrumented boundaries, not a universal absence claim. |
| AC-287-10 | Story 0286's 26 criteria and provider-free oracles are preserved by scope/diff review; its prior acceptance report is linked evidence. Applicable Story 0282–0285 regression claims are limited to recorded prior runs; no complete rerun of all those suites is claimed here. |
| AC-287-11 | Selector and HTTP integration tests demonstrate authorized explicit identity preserved through existing selection/projection when within existing budgets, despite generic competitors. |
| AC-287-12 | Delivery tests keep canonical Story identity distinct from `STORY_DOCUMENT` and lexical/same-reference representations. |
| AC-287-13 | HTTP integration tests cover outsider, wrong-project, unavailable/missing and malformed identifiers; no fabricated status/evidence or privilege is returned. Existing budget/transport insufficiency remains truthful in delivery tests. |
| AC-287-14 | Integration tests show the rule is strict-only and identity-driven; without `storyId`, no arbitrary Story receives the special rule. Scores and existing budgets are asserted unchanged; remaining selection is ordinary. |

## Static V1–V3 documentary check — not executed

All three operational requests remain **unexecuted**, as required. Documentary revision `T` is exactly `38fd8aba1dff5913994e8ac14b04738fbe3097ca`; `git cat-file` confirmed that each target below exists at `T`, and `git diff T -- <target>` was empty.

| Protocol | Target(s) at T | Static sufficiency check | Runtime status |
|---|---|---|---|
| V1 | Story 0286 or ADR-088, as allowed by the V1 oracle | ADR-088 at T states `ACCEPTED` and explicitly says this does not attest runtime availability or technical acceptance. This satisfies the ADR alternative. The Story 0286 story file does not itself assert canonical lifecycle completion. | NOT RUN; static ADR alternative present |
| V2 | Story 0286 and ADR-088 | ADR-088 is `ACCEPTED`. **Incompatibility:** neither the Story 0286 story file nor its acceptance report at T supplies the requested canonical `COMPLETED` lifecycle proof; the report instead says the last confirmed state was `IN_PROGRESS`. Do not treat technical acceptance prose or the later canonical DevLog status read as documentary evidence at T. | NOT RUN; V2 oracle not statically satisfied |
| V3 | Story 0286, ADR-088 and `docs/discoveries/high-value-deterministic-engineering-relationships.md` | The discovery at T describes revision-scoped associations, provenance, and that decision applicability is separate. ADR-088 says freshness and coverage remain distinct from truth or applicability; Story 0286 scopes repository evidence to revisions. These sources support the requested distinctions, but the discovery alone does not establish a particular proposition's current applicability. | NOT RUN; static distinctions present, no runtime sufficiency claim |

The runtime/documentary revision distinction, maximum of three calls, preservation of original server JSON, and exact UTF-16 length measurement are mandatory for any separately authorized future execution. No fallback or fourth call is allowed. No runtime result, freshness claim, or semantic sufficiency is inferred from this static check. The exact request payloads and scenario-specific oracles must be carried forward verbatim from the human-authorized protocol; this report does not reconstruct or modify them.

## Diff integrity, limitations and readiness

- `git diff --check` passed at the final review checkpoint.
- Changed implementation files are limited to the authorized mapper, selector and documentary delivery paths; associated tests cover those paths and the HTTP integration. The Story directory contains only its canonical `story.md`, approved `implementation-plan.md`, and required `acceptance-report.md`.
- This report records technical acceptance evidence, not Git integration or lifecycle completion. Story 0287 remains `IN_PROGRESS`; this report does not authorize merge, deployment, operational lookup, or V1–V3 runtime execution.
- Broad post-change suite verification and V1–V3 runtime evaluation remain outstanding by design/authorization.
- The V2 documentary lifecycle-status mismatch above is an operational protocol incompatibility, not an AC-287 technical test failure. It must be resolved by authoritative source/documentation before V2 runtime execution; this report does not change the V2 request or oracle.

**Readiness: `READY_FOR_HUMAN_REVIEW`** for technical/documentary review only. This is not Story acceptance, operational validation, semantic quality validation, or Product Value Validation.
