# Story 0285 — Technical Evidence and Acceptance Handoff

## Status and boundary

**Human technical acceptance recorded; Git integration remains in progress.**
Acceptance applies to the provider-free technical scope only. It does not change
Story 0285's canonical `IN_PROGRESS` lifecycle, assess real-model semantic
quality, claim Product Value Validation, or authorize production activation.
Canonical DevLog Story UUID: `f85f40df-de2c-444d-a5b6-28b1ee6aeda4`;
registered base revision: `4904a20b92220ada5da98f720bf1dc0ffac4392e`.

The DevLog applicability check was completed by non-generative Story lookup,
which confirmed the Story identity, `IN_PROGRESS` status, and base revision.
No generative Story Agent, external provider or embedding call, activation, or
lifecycle transition was performed. Commit, push and PR are authorized by the
human and are being carried out in this delivery. Merge is not authorized.
Historical verdicts and other worktrees were not changed. The frozen S1–S12 oracle remains
`FROZEN_BEFORE_IMPLEMENTATION`; its semantic evaluation is `NOT_RUN`, with
human scoring `NOT_EVALUATED`.

## Evidence and validation

- Python full suite before the final targeted test additions: passed, 1,204
  collected tests. Post-correction validation is recorded below.
- Python post-change focused suite:
  `uv run --locked --extra dev python -m pytest -q
  tests/test_story_context_analysis_wire_contract.py
  tests/test_evaluation_harness.py` — passed.
- Backend full verification:
  `./backend/mvnw -pl backend -am clean verify -B` — `BUILD SUCCESS`;
  2,325 tests, 0 failures, 0 errors, 5 skips; JaCoCo checks met. Coverage:
  instruction 84.76%, branch 64.72%, line 84.47%, method 86.00%.
- Backend focused post-change verification:
  `./backend/mvnw -pl backend -am test
  -Dtest=StoryContextCoreIntegrationTest,StoryContextResultValidatorTest,StoryContextAnalysisQueryServiceTest,StoryContextAnalysisControllerTest
  -Dsurefire.failIfNoSpecifiedTests=false` — passed, 43 tests, 0 failures,
  0 errors, 2 skips.
- The two focused Core skips are the Q1-C cases
  `invalidPlanRetryFailureCallbackIsAcceptedPersistedAndReadBackThroughCore`
  and `invalidPlanRecoveryExecutesCoreEvidenceAndPersistsGroundedFinalCallback`;
  both require `-Dq1.core.fullPython=true`. Three additional skips in the full
  backend run are Story 0282 fixture integrations requiring a configured
  Python executable. Their provider-free rerun is recorded below.
- MCP `StoryContextAnalysisToolTest`: passed, 8 tests, 0 failures/errors/skips
  (targeted run completed earlier in this work).
- `git diff --check`: clean. Sonar scan was not run: `.env` and
  `scripts/quality-scan.sh` are absent; no scan was attempted.
- One intermediate focused run failed because the test assumed a `resource`
  property on a typed grounding allow-list entry. The test was corrected to
  use distinct authorized references directly; the subsequent focused run
  passed.

### Residual AC-13/14 validation

- Java targeted tests:
  `./backend/mvnw -pl backend -am test
  -Dtest=AnalyzeStoryContextUseCaseTest,StoryContextResultValidatorTest,StoryContextInvestigationActionServiceTest,StoryContextCoreIntegrationTest
  -Dsurefire.failIfNoSpecifiedTests=false` — `BUILD SUCCESS`; 80 tests,
  0 failures, 0 errors, 2 Q1-C skips. The added allow-list mutations and
  expanded Core callback/readback scenario passed.
- Python targeted tests:
  `uv run --locked --extra dev python -m pytest -q
  tests/test_story_context_analysis_wire_contract.py
  tests/test_evaluation_harness.py` — passed, all collected tests in both
  files. This includes callback mapping and tampered captured-replay rejection.
- Q1-C opt-in scenarios:
  `./backend/mvnw -pl backend -am test
  '-Dtest=StoryContextCoreIntegrationTest#invalidPlanRetryFailureCallbackIsAcceptedPersistedAndReadBackThroughCore+invalidPlanRecoveryExecutesCoreEvidenceAndPersistsGroundedFinalCallback'
  -Dq1.core.fullPython=true
  '-Dq1.core.technicalBudgets={"maxModelTurns":8,"maxProviderCalls":8,"maxToolOrActionOperations":8,"maxReadBytesPerOperation":64000,"maxReadTokensPerOperation":8000,"maxWallClockSeconds":120,"maxOutputTokensPerResponse":32768}'
  -Dsurefire.failIfNoSpecifiedTests=false` — passed, 2 tests, 0 failures,
  0 errors, 0 skips. The first attempt omitted the required
  `q1.core.technicalBudgets` test property and both tests errored before
  starting their Python bindings; rerun with the existing Q1 test envelope
  passed. The bindings report zero external provider and network calls.
- Story 0282 opt-in integrations before the payload correction:
  `./backend/mvnw -pl backend -am test
  -Dtest=Story0282PassageDeliveryIntegrationTest
  -Dstory0282.python=/tmp/opencode/devlog-story-0285-design/ai-engine/.venv/bin/python
  -Dsurefire.failIfNoSpecifiedTests=false` — all 3 previously skipped tests
  executed: `q5BisAndQ8BisReachTheInMemoryMockBoundaryFromSelectedArtifacts`
  and `independentSyntheticCaseAndQ7DoNotManufactureRelations` passed;
  `questionDiscoversAndDeliversIndependentEvidence` failed at its existing
  serialized-request-size assertion (`Story0282PassageDeliveryIntegrationTest.java:243`).
  Its 3/3 expected markers were delivered, but the measured complete mock
  request was 197,469 bytes against the fixture's unchanged 196,726-byte
  ceiling. No baseline/oracle was changed or bypassed. The two passing cases
  show the in-memory mock boundary; no external provider or embedding call
  was made. The failure and its post-correction rerun are retained here
  without changing a previously accepted Story verdict.
- Replay mutation test evidence: a captured Story Context replay with
  `SUPPORTED` and no evidence reference is rejected by the replay output
  schema (`REPLAY_SCHEMA_INVALID`); the replay-only captured digest path does
  not bypass the claim-support structural contract. Existing strict current
  scenario loading still rejects archived prompt/schema digests when replay
  mode is not explicitly selected.

### Story 0282 request-size regression: diagnosis and correction

The canonical DevLog lookup `resolve_engineering_story` reconfirmed Story 0285
as `IN_PROGRESS` at base `4904a20b92220ada5da98f720bf1dc0ffac4392e`.
The diagnosis used that local revision and the isolated worktree. No
generative Story Agent was called.

The unchanged `0283-independent` integration supplied the same Core input to
three in-process mock captures: the pinned prompt builder and output model
loaded from Git, the Story 0285 implementation before correction, and the
corrected implementation. Within the comparison, all three used the same
projection, expected markers, request inputs and limits, locked Python
environment, and Story 0282 serializer:
`json.dumps(asdict(captured), ensure_ascii=False, separators=(",", ":"), default=str)`
encoded as UTF-8. Both the schema embedded in `user_message` and the separate
`expected_output_schema` field are counted. The measurement covers the full
captured `Prompt`, not a production HTTP envelope. The diagnostic wrapper
was temporary and did not store the prompt or change the integration fixture,
bridge, or oracle.

| Contribution (UTF-8 bytes) | 0285 before vs. pinned 0284 | 0285 after vs. pinned 0284 |
|---|---:|---:|
| New instructions, including escaping in `user_message` | +1,583 | +824 |
| Embedded schema, including escaping in `user_message` | +1,045 | +1,045 |
| Separate `expected_output_schema` | +907 | +907 |
| Other fields | 0 | 0 |
| **Total delta vs. pinned 0284** | **+3,535** | **+2,776** |
| **Full captured request (pinned 0284: 193,934)** | **197,469** | **196,710** |
| **Against the unchanged 196,726-byte ceiling** | **743 over** | **16 under** |

The historical 196,726-byte ceiling is the earlier baseline documented in
Story 0283, distinct from the pinned 0284 comparison. Of the 907 direct schema
bytes, 640 are the `ClaimSupport` definition, 144 the status enum, and 123 the
property and required-field entry in `GroundingMetadata`. Those totals include
169 bytes of generated title annotations and 48 bytes of length constraints;
no description was added. The embedded schema adds the same 907 bytes plus
138 bytes of outer JSON escaping. No null or empty collection was added to
the serialized request by this change; the schema's nullable qualification
type is part of the structured contract. Callback fields are outside this
request measurement. The prompt ID and content digest changed with the
instructions, with zero byte delta. No other request field changed.

The correction is limited to the four Story 0285 instruction lines in
`ai-engine/app/prompts/story_context_analysis.py`. It leaves the fields and
enum lists to the schema and combines repeated status/reference and
qualification rules. It retains proportional claim detail, authorized
references, non-empty qualifications, scoped abstention, distinct and
complementary support, conflict handling and the distinction between
structural validity and truth. The provider schema is byte-identical before
and after the correction, including required `claimSupport` and required
nullable `qualification`. No schema content was removed from the request.

The diagnostic integration passed after correction. The three captures
matched on the Core projection (133,738 bytes), all three exact projected
passages (216 bytes), their authorized references and ranges, and all 3/3
expected markers (174 useful bytes). The Story 0282 bridge still checked
exact passage occurrence in the captured request, provenance/ranges and
grounding admission. Comparison of the full user message outside the
claim-support schema and instructions found no difference. The correction
does not change retrieval, delivery, ranking, Query Understanding, S4,
allowances, investigation paths or ADR-087 time limits.

### Post-correction validation

- AI Engine full suite: `uv run --offline --locked --extra dev python -m
  pytest -o addopts= -q` — **1,207 passed**. The production prompt builder
  changed, so the entire affected Python module suite was rerun.
- Focused Python: `.venv/bin/python -m pytest -o addopts= -q
  tests/test_story_context_analysis_prompt.py
  tests/test_story_context_analysis_wire_contract.py
  tests/test_story_context_response_quality.py
  tests/test_evaluation_harness.py` — 168 passed, including strict provider
  shape, legacy normalization, all four claim statuses, replay digest and
  malformed-capture checks, and Story 0284 direct FINAL and temporal checks.
- Archived Story Context replay: `.venv/bin/python -m evaluations.runner
  engineering-story-context-analysis-v1` — `EVALUATED`, structural validity
  `VALID`, deterministic grounding `PASSED`, gate `PASSED`. This reads the
  existing capture and its digests; it does not evaluate new model semantics.
- Backend provider-free run:
  `UV_OFFLINE=true ./backend/mvnw -o -pl backend -am test
  -Dtest=Story0282PassageDeliveryIntegrationTest,StoryContextCoreIntegrationTest
  -Dstory0282.python=/tmp/opencode/devlog-story-0285-design/ai-engine/.venv/bin/python
  -Dq1.core.fullPython=true
  '-Dq1.core.technicalBudgets={"maxModelTurns":8,"maxProviderCalls":8,"maxToolOrActionOperations":8,"maxReadBytesPerOperation":64000,"maxReadTokensPerOperation":8000,"maxWallClockSeconds":120,"maxOutputTokensPerResponse":32768}'
  -Dsurefire.failIfNoSpecifiedTests=false` — `BUILD SUCCESS`; **15 passed**
  (3 Story 0282, 12 Core), 0 failures, errors or skips. This includes both
  previously skipped Q1-C cases and the Core claim-support readback.
- With the normal isolated Python executable and no diagnostic wrapper,
  `questionDiscoversAndDeliversIndependentEvidence` measured **196,707
  bytes** (19 below the ceiling) and again delivered 3/3 expected markers
  and all 216 projected passage bytes. The separately generated Core
  projection was three bytes smaller (133,735 vs. 133,738); the paired
  **197,469 → 196,710** comparison above is the measurement on identical
  input. The other two Story 0282 integration tests passed their own
  assertions.
- The previous Java/MCP verification and JaCoCo results remain applicable:
  no Java, contract, or MCP change was made during the correction. The Core
  integrations that cross the Python prompt boundary were selected for rerun.

### Files changed during residual validation

The AC-13/14 completion added or extended tests in:

- `backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/StoryContextCoreIntegrationTest.java`
- `backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/AnalyzeStoryContextUseCaseTest.java`
- `backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextResultValidatorTest.java`
- `backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextInvestigationActionServiceTest.java`
- `ai-engine/tests/test_story_context_analysis_wire_contract.py`

The regression correction changed only
`ai-engine/app/prompts/story_context_analysis.py` and this report. Historical
fixtures, digests and verdicts, the frozen S1–S12 oracle and active
configuration are unchanged.

## AC-01–AC-23 evidence matrix

| AC | Technical evidence / disposition |
|---|---|
| 01 | **Demonstrated** — existing objective and finding grounding retained; existing 0209 controls reused. |
| 02 | **Demonstrated** — `claimSupport` is optional per-claim grounding metadata; multi-claim callback/storage path covered. |
| 03 | **Demonstrated** — legacy omission normalizes to empty; simple-answer path remains available without forced decomposition. |
| 04 | **Demonstrated** — distinct claim references covered in the Core persisted callback integration and Python mapping tests. Complementary-source association is supported by contract/reference-list shape; semantic sufficiency is not evaluated. |
| 05 | **Demonstrated structurally** — validator tests cover status/reference/qualification invariants. |
| 06 | **Demonstrated in targeted validation** — Core retains allow-list, scope/revision/provenance and dynamic-evidence admission checks; relevant resolver and validator tests pass. No AI reference grants authorization. |
| 07 | **Demonstrated** — Python validation is defensive; Core remains callback authority. |
| 08 | **Demonstrated structurally; semantic coherence not evaluated** — prompt distinctions and typed invariants; no prose keyword/text semantic validator. |
| 09 | **Demonstrated as a boundary** — documentation does not equate references, digests, confidence or status with truth/entailment. |
| 10 | **Demonstrated by regression evidence** — causal validation remains specialized; full backend suite passed. |
| 11 | **Demonstrated by regression evidence** — existing direct/final/investigation paths and backend suite; no new generation loop or budget behavior. |
| 12 | **Demonstrated technically** — schema, legacy parsing, callback, canonical storage, MCP and REST serialization checks; new Core multi-claim persistence and REST claim-support assertions pass. |
| 13 | **Demonstrated structurally/provider-free** — Core typed allow-list checks reject unknown/out-of-scope, wrong-revision, and mismatched-provenance entries; non-citable investigation evidence is rejected when cited by `claimSupport`; Core status/qualification tests reject the required missing-reference and missing/empty-qualification cases; legacy grounding requirements remain enforced; captured historical replay validation rejects a malformed `SUPPORTED` claim. No redundant permutation matrix was added. |
| 14 | **Demonstrated deterministically/provider-free** — S3, S4, S5 and S10 now pass through Core callback validation, canonical storage and query readback, with complementary refs, partial/unestablished claims, uncertainty/missing-information, distinct documentary/technical provenance, and conflicting refs/status/qualification retained. Existing proofs are reused for the other deterministic oracles. Semantic quality remains unevaluated. |
| 15 | **Demonstrated by regression evidence** — full Python suite, archived replay and all three opt-in Story 0282 integrations pass after the prompt correction. The independent-discovery request is below the unchanged ceiling and delivers all expected evidence. The earlier full backend and coverage results are retained. Historical fixtures, digests and verdicts are unchanged. |
| 16 | **Demonstrated by scope inspection** — no historical lifecycle/verdict transition was performed; prior verdicts remain as recorded. |
| 17 | **Demonstrated** — report separates deterministic checks from semantic review and scripted/provider-free evidence. |
| 18 | **Demonstrated** — real-model quality `NOT_RUN` / `NOT_EVALUATED`; Product Value Validation and production readiness not claimed. |
| 19 | **Demonstrated by scope inspection** — Story 0209 was not modified; acceptance remains unresolved. |
| 20 | **Demonstrated by scope inspection** — 0210/0222 evaluation-only mechanisms reused; no lifecycle changes. |
| 21 | **Demonstrated by scope inspection** — no new ADR; ADR-006/063/066/067/087 preserved. |
| 22 | **Demonstrated by diff scope** — 0284/ADR-087/Epic present-state reconciliation only; historical report/checkpoints preserved. |
| 23 | **Demonstrated by diff/status scope review** — no runtime activation/configuration, retrieval/ranking/S4/embedding, lifecycle, persistence/migration, or other-worktree operation was performed. Worktree contains authorized uncommitted changes. |

## S1–S12 scenario results

| Scenario | Deterministic evidence | Semantic status |
|---|---|---|
| S1 Simple answer | Existing finding-grounding behavior, optional/empty `claimSupport` compatibility and strict provider required-property schema covered by passing tests. | `NOT_EVALUATED` |
| S2 Distinct claims | Multi-claim Core callback persists two distinct authorized refs; Python mapping preserves both claims and references. | `NOT_EVALUATED` |
| S3 Complementary evidence | Passing Core callback/query test preserves two authorized references on one claim; Python provider-to-callback mapping also preserves both. No claim of joint semantic sufficiency. | `NOT_EVALUATED` |
| S4 Supported plus unestablished | Passing Core callback/query test preserves `SUPPORTED` with refs and `NOT_ESTABLISHED` with qualification/no refs, plus uncertainty and missing-information fields. | `NOT_EVALUATED` |
| S5 Intent/implementation divergence | Passing Core callback/query test preserves distinct documentary and technical references, their separate provenance, claim qualifications and outcomes. No automatic intent/behavior classifier is claimed. | `NOT_EVALUATED` |
| S6 Causal boundary | Existing causal test coverage retained; full backend passed. | `NOT_EVALUATED` |
| S7 Reference admission | Passing Core allow-list mutation tests cover scope, revision, project and provenance; Core action-service test confirms non-citable dynamic evidence remains unavailable to claim validation; unknown references fail the existing allow-list checks. | Not applicable |
| S8 Status mutations | Passing Core validator/Python schema tests cover references required for `SUPPORTED`, `PARTIALLY_SUPPORTED`, `CONTRADICTED`, and non-empty qualification required for the applicable statuses. | Not applicable |
| S9 Incomplete context | Existing provider-free truncation/abstention prompt and response-quality regressions were reused; claim support does not replace existing objective/finding grounding. | `NOT_EVALUATED` |
| S10 Conflicting evidence | Passing Core callback/query test retains both opposed refs, `CONTRADICTED` status and qualification without winner selection. No semantic fairness scoring. | `NOT_EVALUATED` |
| S11 Causal regression | Full backend regression passed; causal-specific resolver remains specialized. | `NOT_EVALUATED` |
| S12 Historical regression | All three opt-in Story 0282 integrations pass after correction. The paired independent-discovery measurement is 197,469 → 196,710 bytes, below the unchanged 196,726-byte ceiling, with all expected markers retained. The archived replay gate and full Python suite also pass. | `NOT_EVALUATED` |

## ADR and unresolved evidence

**ADR decision:** no new ADR is indicated for the approved additive,
non-persistent response contract. Existing responsibility, trust, and execution
boundaries remain unchanged.

The report does not claim model semantic quality, complete human-reviewed
fixture coverage, or comprehensive end-to-end execution of every S1–S12
scenario. In particular, S3’s joint evidentiary sufficiency, S4/S5/S10 semantic
interpretation, and general prose-to-claim agreement require human review or a
separately authorized evaluation. Provider-free tests do not supply that
evidence. The full backend run logged transient Testcontainers/PostgreSQL
connection-pool shutdown warnings despite a successful build and passing test
counts; no test failure was attributed to them.

## Handoff

**TECHNICAL ACCEPTANCE ACCEPTED BY HUMAN — Git integration in progress.** The
human explicitly accepted all 23 criteria in their provider-free technical
scope, including AC-13/14, the contract, D1–D8 and the targeted Story 0282
correction. The 21 previously accepted criteria, their evidence and historical
verdicts are preserved. Real-model semantic quality remains
`NOT_RUN` / `NOT_EVALUATED`; Product Value Validation and production activation
are not claimed. Canonical Story 0285 lifecycle remains `IN_PROGRESS`. Merge
and lifecycle closure remain unauthorized and pending separate human action.
