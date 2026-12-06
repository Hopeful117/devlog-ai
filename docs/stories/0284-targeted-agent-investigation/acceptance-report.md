# Story 0284 — Provider-Free Acceptance Report

## Status

**TECHNICAL ACCEPTANCE ACCEPTED — INTEGRATION IN PROGRESS.** The human accepted
AC-1–AC-19 and D4-T1–D4-T7 on 2026-12-06 after the targeted temporal review
below. This is provider-free technical acceptance only; it is not Story
completion, production activation, or a passing SonarQube gate. The canonical
Story lifecycle remains **IN_PROGRESS** until integration and separate
canonical closure.

Baseline: `1c23cb12b02d8c22f11b34934af7ec494da403c9` (detached worktree).
DevLog Story UUID: `a40d42f0-91cd-44a1-bc3b-9026cb87a7aa`.

## D4 Temporal Correction

[ADR-087](../../decisions/ADR-087.md) records D4-T1–D4-T7. The defect was the
absence of a preventive elapsed-time check and a reliable logical-operation
cap in normal runtime. Core's retrospective elapsed check and the independent
Q1 evaluation deadline did not protect time for FINAL.

Core now supplies `story-context-temporal-envelope/v1` in
`metadata.investigation.temporalEnvelope`: `issuedAt`, the existing task
`deadlineAt` and the credential `permissionsExpireAt` when bound. Core's
`maximumElapsedMillis` still caps cumulative usage. The engine converts UTC
to a non-renewable local monotone cutoff, takes the earlier of cumulative
time and task/permission time less the callback cap, and will not admit a
non-final generation or action unless its cap plus two FINAL slots fit.
It rechecks after each return and immediately before action dispatch.
An earlier Q1 deadline can narrow the envelope; no Q1 budget is needed.
The existing token reserve formula still applies independently.

| Existing source | New cap enforced around the complete local operation |
|---|---:|
| `Settings.llm_timeout_seconds = 90`; ChatGPT OAuth refresh plus stream | 180 s |
| Same timeout; OpenAI, OpenRouter, Anthropic, Gemini: at most two retries with 1 s and 2 s backoff | 273 s |
| `CoreCallbackClient` action timeout | 30 s |
| Callback: five attempts at 5 s plus retry delays of 0.1, 0.2, 0.4 and 0.8 s | 26.5 s |

These are enforced cancellation caps derived from existing settings; the
HTTP/SDK transport timeouts do not by themselves imply these wall bounds.
Core gates retrieval and terminal acceptance against the task and permission
deadlines and still validates cumulative usage, scope and grounding.

### Operating envelopes and observed outcomes

- The 26.5 s callback cap is reserved against the Core task/permission
  lifetime, not charged a second time to the 600 s cumulative investigation
  budget. The local work cutoff is
  `min(start + 600 s, min(task deadline, permission expiry) - 26.5 s)`.
  With the existing 720 s task deadline and 900 s binding TTL, this is
  `min(600 s, min(720 s, 900 s) - 26.5 s) = 600 s`. Callback retries execute
  under their own 26.5 s logical deadline and within the unspent task lifetime.
- At Core's existing 600 s cumulative ceiling, the existing task deadline
  rule gives 720 s and the default binding TTL is 900 s from issue. For the
  default Compose provider policy (ChatGPT OAuth), reserve 360 s for FINAL
  plus correction, and 26.5 s for the callback within task lifetime.
  Generation admission needs **more than 540 s**; action admission needs
  **more than 390 s**. The held-out Core/engine fixture uses this existing
  authorized envelope and these exact generation/action/callback caps with
  a scripted local provider: search, pinned read, then FINAL, without Q1.
  At 30 s, the default policy cannot preserve these slots; only a bounded
  direct FINAL is eligible.
- `390 s = 30 s action cap + 2 × 180 s generation caps`: an action may be
  dispatched only when strictly more than this remains before the work cutoff.
  The action result is followed by a separately admitted decision generation:
  if more than `180 + 2 × 180 = 540 s` remains, that intermediate generation
  may propose another action while preserving both FINAL slots; otherwise the
  prompt is switched to FINAL-only. Thus the 390 s check does not assume or
  double-count a mandatory intermediate generation. If a second action is
  proposed, it must independently pass the 390 s check again. A successful
  SEARCH → READ → FINAL path is possible when actual operation durations leave
  room for those separately checked caps; admission does not promise that
  every intermediate action will fit.
- In deterministic 550 s cases, the first hybrid turn can start. If it uses
  170 s, the 380 s remaining cannot admit a 30 s action plus the 360 s
  reserve. Alternatively, 5 s for the first turn and 3 s for the first action
  leave 542 s; a 160 s second turn leaves 382 s and the next action is
  refused before dispatch. Both cases keep the two FINAL slots available,
  including a simulated 179 s first FINAL and 179 s correction.
- The 273 s capped policies cannot admit a non-final generation under the
  existing 600 s maximum (`3 × 273 s = 819 s`). They can use FINAL-only
  within a live envelope. Unknown operation caps also prohibit new actions;
  an absent/invalid/expired Core envelope permits no generation or action.

### Cancellation and accounting

The local timer covers retries/backoff, OAuth and stream waits, action round
trips, and callback retries. Cancellation closes local transport scopes and
discards late results. Credential-store waits run off the event loop; already
running local I/O or remote work may finish, and a disconnected provider may
still charge. Core retains its idempotent action ledger and exact callback
replay. A timed-out action is not retried automatically; an unacknowledged
callback is not replaced with another terminal payload. Unreported token
usage stays `UNKNOWN`. A failed cancelled turn may persist its known output
lower bound separately; it cannot complete successfully with unknown output.
Provider quality, actual provider elapsed/billing, and an absolute finalization
guarantee are outside this evidence.

### Human decisions and acceptance limits

The human explicitly accepts that the logical deadline may prevent a transport
retry that existing retry policy would otherwise allow; policies whose
generation caps cannot fit the current envelope may run FINAL-only; unknown
required operation caps prohibit new actions; cancellation is local and does
not guarantee remote interruption or stop remote billing; and uninstrumented
measurements remain `UNKNOWN`. Provider capabilities are not required to be
uniform. No timeout, retry, or budget was increased.

Acceptance remains exclusively provider-free. It demonstrates neither real
model response quality, guaranteed finalization, provider cost savings, nor
production activation.

## Versioned Contract Documentation

- Opted-in tasks use `story-context-agent-protocol/v3`; Core may select a
  first-generation `ACTION` or `FINAL`. Historical v2 remains PLAN-first.
- The corresponding `story-context-investigation-trace/v2` starts with the
  actual proposed action, FINAL, or terminal event; Core validates action
  proposal/dispatch correlation. An additive `ACTION_SKIPPED` event identifies
  a proposal never dispatched under the temporal envelope. Historical v1
  traces and v2 PLAN-first runtime remain unchanged.
- The v3 trace carries per-generation and cumulative serialized-prompt byte
  measurements plus structured attempt metrics. Metrics unavailable at the
  current boundary are `null/UNKNOWN`; serialized bytes are not provider input
  tokens.
- Core remains authoritative for task identity, authorization, project/path/
  revision scope, action execution, budget accounting, grounding, and
  persistence. The initial context snapshot remains immutable.

## AC-1–AC-19 Matrix

| AC | Verdict | Evidence / limitation |
|---|---|---|
| 1 | DEMONSTRATED | Python wire-contract test proves absent opt-in uses one normal generation, completes, and emits no investigation trace. |
| 2 | DEMONSTRATED | `story0284IndependentFixtureDiscoversReadsAndGroundsOnlyAtPinnedRevision` proves the answer becomes grounded after Core returns the omitted evidence. |
| 3 | DEMONSTRATED | The independent fixture begins with no candidate path; Core search discovers the held-out source in the pinned local repository. |
| 4 | DEMONSTRATED | Integrated test asserts exact path, line 4, pinned revision, citable evidence, and canonical reference from Core. |
| 5 | DEMONSTRATED | The dynamic-range integration test proves the initial grounding contract and snapshot/digests remain unchanged while the successful dynamic action/reference is separately persisted; exact duplicate action and evidence identity tests prevent re-execution/re-addition. |
| 6 | DEMONSTRATED | Scripted fixture executes one search and one read, then FINAL; the binding asserts exactly three generations and no further action. |
| 7 | DEMONSTRATED | Controlled-clock cases refuse actions before dispatch for elapsed pressure or unknown capacity; prior evidence remains available for FINAL. Core rejects expired requests before retrieval and discards results returning past its deadline. Existing no-progress and budget-stop tests remain applicable. |
| 8 | DEMONSTRATED | v3 rejects a mismatched pinned revision before retrieval; forged dynamic evidence is rejected before persistence; the held-out v3 fixture advances mutable HEAD after task submission and still reads only the pinned revision/content. Existing pinned resolver coverage also verifies no HEAD-only fallback. |
| 9 | DEMONSTRATED | `test_story0284_co_present_facts_do_not_ground_a_causal_relationship` accepts the explicit `NOT_ESTABLISHED` outcome for two co-present facts and rejects an affirmative causal classification when both references have only `NON_CAUSAL_CONTEXT` roles. |
| 10 | DEMONSTRATED (ACCOUNTING) | v3 retains separate generation/action durations and attempts where observable. Provider elapsed uses monotonic duration; Core validates cancelled-output lower bounds separately. Uninstrumented OAuth/callback attempts, provider input, and unknown output remain `UNKNOWN`. |
| 11 | DEMONSTRATED | Full AI Engine suite, Story 0282 regressions, both historical Q1-C tests with the provider-free binding, and the changed Core focused suite pass. The unrelated full-backend optional tests and their skip reasons are recorded below. |
| 12 | DEMONSTRATED | Same absent-opt-in one-shot evidence as AC-1. |
| 13 | DEMONSTRATED | Python test accepts v3 direct FINAL in one generation, with zero actions and trace v2. |
| 14 | DEMONSTRATED | Python test proposes and dispatches a first-generation targeted action under v3 without requiring a loss diagnostic. |
| 15 | DEMONSTRATED | Absent investigation metadata follows the ordinary result contract; no investigation protocol/action is available to that execution. |
| 16 | DEMONSTRATED | Core action-service v3 test repeats an exact canonical action with a different `actionId`; it returns the prior outcome and records a duplicate rather than re-executing retrieval. |
| 17 | DEMONSTRATED | Tests exercise both reserves together, including hybrid ACTION under time pressure, progressive consumption, FINAL using retained evidence, its permitted correction, and cancellation of an otherwise eligible retry. This demonstrates availability of bounded slots, not guaranteed finalization. |
| 18 | DEMONSTRATED | Integrated fixture asserts per-generation serialized bytes and cumulative sum; unit tests distinguish measured values from unknown values. This measures serialized prompt UTF-8 bytes, not provider-observed input tokens. |
| 19 | DEMONSTRATED | Tests prove immutable initial snapshots/digests, pinned project/path/revision enforcement, expiry rejection, and terminal-task action rejection before retrieval. |

## Observed Provider-Free Scenario

- Independent question: “How many seconds may a cached response remain stale
  before proactive refresh?”
- The initial context excludes the source and the expected value.
- The fixture is committed only inside a temporary test repository; its SHA is
  obtained at runtime with `git rev-parse HEAD`, passed as the pinned revision,
  and not fabricated or hard-coded. The retained replay artifact records
  `9f07e32536f3f8dc718929c99e9fab49216cb47b`.
- The scripted local provider makes three logical generations: search action,
  read action, then grounded FINAL. The binding asserts zero external provider
  calls and zero external network calls.
- Core returns the exact requested line at the pinned revision; the persisted
  task and final analysis retain the canonical evidence reference and
  provenance. Initial snapshot JSON and digests are unchanged.
- The final integration asserts that cumulative serialized prompt bytes equal
  the sum of the three per-generation measurements. Before the temporal
  correction, one retained replay measured 20,997 + 21,763 + 22,561 =
  65,321 UTF-8 bytes. The scripted provider reports 300 output tokens total
  (100 each); input tokens remain unknown and are not inferred from bytes.

## D4 Files Under Review

- `ai-engine/app/core/{story_context_timing,dependencies}.py` and
  `ai-engine/app/services/{story_context_analysis_generation_service,interaction_trace}.py`:
  policy derivation, admission, local cancellation and monotonic accounting.
- `ai-engine/app/providers/{base,chatgpt,anthropic}.py` and
  `ai-engine/app/clients/core_callback_client.py`: attempt checkpoints,
  credential I/O, and action/result cap derivation.
- `ai-engine/app/schemas/ai_task_result.py`,
  `ai-engine/tests/test_story_context_analysis_wire_contract.py` and
  `ai-engine/evaluations/devlog_ai_abc_runner/q1_c_binding.py`: skipped-action
  trace, deterministic runtime tests and integrated replay.
- Under `backend/src/main/java/com/hopeful117/devlogai/`,
  `storycontextanalysis/service/{StoryContextTemporalEnvelope,StoryContextAgentCallbackFacade,AuthorizedStoryContextSnapshotReader}.java`,
  `storycontextanalysis/usecase/{StoryContextSubmissionService,StoryContextInvestigationActionService}.java`
  and `ai/engine/service/AiTaskResultServiceImpl.java` enforce and project
  Core's timing authority. `StoryContextCoreIntegrationTest`,
  `StoryContextInvestigationActionServiceTest` and
  `StoryContextAgentCallbackFacadeTest` cover the affected contracts.
- `docs/decisions/ADR-087.md` and the Story D4 section record the approved
  decisions and link the evidence. No historical Story verdicts were changed.

## D4 Validation

- AI Engine targeted suites (Story Context wire contract, Core callback
  client, Q1 accounting and causal contracts): **125 passed**.
- AI Engine full suite (`.venv/bin/python -m pytest -o addopts=`):
  **1,188 passed**. An earlier run had one Q1 simulation harness failure and
  1,187 passes; the subsequent full suite passed the same test, and both
  Q1 simulator boundary tests passed again in a separate serial run.
- Core focused suites (integration, submission, action service and
  capability validator, callback facade and result service, snapshot reader):
  **93 cases; 91 passed, 2 optional historical Q1 cases skipped**, no failures
  or errors. The isolated held-out test is selected in normal backend runs
  independently of Q1 observation-filtered runs.
- The first global Core `verify` ran alongside a Python suite that also
  invokes Maven against the same `target` tree. It reported missing compiled
  test classes: 2,320 cases, 11 errors, 5 skips, zero assertion failures.
  The serial `./backend/mvnw -o -pl backend -am verify -B` passed:
  **2,320 cases; 2,315 passed, 5 optional cases skipped**, no failures or
  errors. The full Core suite includes the held-out v3 fixture, which asserts
  the transmitted task deadline and binding expiry, pinned search/read/FINAL,
  unchanged snapshot digests, and `UNKNOWN` input tokens. JaCoCo reported
  22,638 / 26,735 backend lines covered (84.68%).
- The five optional cases all passed in an explicit provider-free Maven
  replay: **3 Story 0282 passage/discovery cases and 2 historical Q1-C
  lifecycle cases**, no failures, errors or skips. Q1-C used the existing
  v1 technical budgets from `devlog-ai-abc-first-test-manifest-v1.json`.
- `git diff --check`, whitespace checks on new text artifacts, Story/ADR
  relative link checks, and all 19 matrix entries were verified. HEAD and
  the worktree registrations remained unchanged.
- SonarQube (`devlog-ai`) was not run locally: no `SONAR_HOST_URL`/
  `SONAR_TOKEN` or worktree `.env` for the configured scan. This is not a
  passing SonarQube quality gate; mandatory PR CI checks remain pending on the
  final PR SHA. No frontend validation was required for the affected
  Java/Python surfaces.
- DevLog non-generative Story lookup confirmed `IN_PROGRESS` at the
  baseline. The earlier read-only engineering context was stale/truncated;
  the decisions and implementation evidence here use the canonical Story
  and worktree. No ingest or refresh was triggered.

## Validation Before the D4 Correction

- `uv run --locked --extra dev python -m pytest -q` — complete AI Engine suite
  passed before the temporal correction.
- An earlier full AI Engine run was stopped by the 120-second command timeout
  at 49% (exit 143); no test failure was reported before termination. The
  subsequent run above completed successfully with the longer timeout.
- `uv run --locked --extra dev python -m pytest -q tests/test_story_context_analysis_wire_contract.py`
  — passed after the final one-shot test was added.
- `uv run --locked --extra dev python -m pytest -q tests/test_causal_contract.py::test_story0284_co_present_facts_do_not_ground_a_causal_relationship`
  — passed.
- `./backend/mvnw -pl backend test -Dtest=StoryContextCoreIntegrationTest#story0284IndependentFixtureDiscoversReadsAndGroundsOnlyAtPinnedRevision`
  — passed.
- `./backend/mvnw -pl backend test -Dtest=StoryContextInvestigationActionServiceTest,StoryContextAgentCallbackFacadeTest,StoryContextSubmissionServiceTest,StoryContextCoreIntegrationTest`
  — passed: 39 tests, 0 failures/errors, 2 historical Q1-C tests skipped.
- `./backend/mvnw -o -pl backend test -Dtest=StoryContextCoreIntegrationTest,StoryContextInvestigationActionServiceTest,StoryContextAgentCallbackFacadeTest,AuthorizedStoryContextSnapshotReaderTest`
  — passed: 72 tests, 0 failures/errors; 2 historical Q1-C tests skipped in this unfiltered run.
- Both historical Q1-C integration cases were then explicitly run with
  `-Dq1.core.fullPython=true`, the existing `devlog-ai-q1-technical-budgets-v1`
  contract and its approved fixture envelope — 2 passed, 0 skipped. The binding
  confirms zero external provider and network calls.
- The held-out v3 integration was rerun after mutating fixture HEAD following
  submission — 1 passed and returned evidence from the original pinned revision.
- `InvestigationCapabilityActionValidatorTest` — 8 passed, including explicit
  elapsed-cap refusal.
- `./backend/mvnw -pl backend test -Dtest=Story0282PassageDeliveryIntegrationTest -Dstory0282.python=/tmp/opencode/story-0284-design/ai-engine/.venv/bin/python`
  — passed: 3 tests, including the independent Story 0283 discovery case.
- `./backend/mvnw -o -pl backend test` — Surefire reports contain 2,313 test
  cases: 2,308 executed and passed, 0 failures/errors, and 5 skipped.
  The five optional skips were: three Story 0282 cases requiring
  `-Dstory0282.python`, and two Q1-C bindings requiring `-Dq1.core.fullPython`;
  all five were subsequently executed with their provider-free mechanisms
  (3 + 2 passed).
- `git diff --check` — passed on the tracked diff before this acceptance
  addendum.

## Review Boundaries

No external provider or embedding call, generative Story Agent, ingestion, live
campaign, active configuration change, deployment, merge, or canonical Story
transition took place. Integration is authorized for this delivery only; Story
lifecycle remains `IN_PROGRESS` until integration and canonical closure.
