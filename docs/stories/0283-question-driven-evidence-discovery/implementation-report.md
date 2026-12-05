# Story 0283 — Implementation Report

## Repository state and governance

- Isolated worktree: `/tmp/opencode/story-0283-design`, detached at
  `aef835b6f1aab79ad0abbd4baf6c532dd07a5d05`.
- Canonical DevLog Story: `9a3b5cbf-8217-481e-8b18-59e8e47cfb83`,
  `IN_PROGRESS`, with the same base commit and no target commit. A lookup
  found no duplicate before registration. A separate read verified the
  returned UUID and status after start.
- ADR-086 is accepted. D1 (ordering under saturation), D2 (historical
  contracts), and D3 (implementation-only documentary preflight) are
  recorded in the [approved plan](implementation-plan.md). The preflight
  used the canonical design, governing ADRs, Q5 bis snapshot
  `a57b3990-f656-4414-aae3-b63d57d144f4`, and the pinned repository. DevLog
  was used for lifecycle and read-back; no generative Story Agent
  preflight was invoked.
- Story 0282 remains `COMPLETED`, AC-9 `PARTIALLY_DEMONSTRATED`; the Story
  0280 evaluation remains `INCONCLUSIVE`. The historical artifacts were
  not edited.

## Implementation and files

- `backend/.../repositorycontext/collector/RepositoryStructureCollector.java`:
  consumes the canonical explicit question already forwarded by Core.
  Nominates lexical matches for eligible source, test and explicitly
  scoped Markdown before the existing 40-file candidate cap. The question
  pass replaces the requested-path read pass for that request and reuses
  its relevance primitive, 200-read cap and 96,000-byte per-file gate.
  The collector enforces the shared byte and time limits and reports
  searched, unmatched, unsearched and capped counts.
- `backend/.../collection/{collector/SecureRepositoryContentReader.java,workspace/GitWorkspaceManager.java,workspace/SynchronizedWorkspace.java}`:
  bounds each input read; checks the Source and revision, and guards
  reads from the managed checkout against a concurrent revision change.
- `backend/.../repositorycontext/{selection/BudgetedDiverseEvidenceSelector.java,enrichment/SelectedFileContentEnricher.java}`:
  applies existing relevance and canonical identity to exact targets,
  reserves a first enrichment opportunity, returns unused capacity, and
  gives optional bodies the remainder. Duplicate direct-file and
  documentary bodies share one representation where the existing
  contracts allow it; their typed references remain distinct.
- `backend/.../repositorycontext/{enrichment/RepositoryPassageUnits.java,enrichment/QuestionAwarePassageLocator.java,RepositoryEvidenceContent.java}`:
  admits whole supported Markdown units and Java declaration/test bodies.
  Table rows carry their headers, and discontiguous ranges retain their
  own exact offsets. Offsets use Unicode code points to match the
  existing Python reader.
- `backend/.../projectcontext/RepositoryContextAdapter.java` and
  `backend/.../storycontextanalysis/usecase/ContextLossLedger.java`:
  retain authorized requested-file candidate and rejection information
  across Story filtering, and distinguish candidates without delivered
  content from paths that were unavailable.
- Backend tests update `RepositoryStructureCollectorTest`,
  `SelectedFileContentEnricherTest` and
  `Story0282PassageDeliveryIntegrationTest`.
  `ai-engine/evaluations/story0282_mock_boundary.py` measures the
  complete serialized in-memory request including schema and metadata.
- Documentation reconciliation: ADR-086, the 0283 Story, analysis, plan,
  this report, and the Epic roadmap record the scoped behavior and
  canonical start. Provider instructions and wire schemas are unchanged.
  The documentary preflight's targeted vault search found no relevant
  notes; no vault action was identified.

## Baseline and acceptance evidence

The initial baseline was captured before production edits. It was replayed
from an archive of the base revision with the final independent fixture
and test-only measurement bridge. The independent comparison uses the
same question, intent, guidance, scoped corpus, oracles and ceilings.
The configured defaults used by the fixture are 10,000 inspected files,
20,971,520 aggregate read bytes and a 10-second collection deadline;
the in-fixture context budget is 12,000 estimated tokens and 60 items.
Enrichment retains its six-file, 4,000-character per file and
12,000-character aggregate limits.

| Effective ceiling in matched independent fixture | Baseline | Story 0283 |
|---|---:|---:|
| Candidate files | 40 | 40 |
| Inspected files | 10,000 | 10,000 |
| Candidate content reads | 200 | 200 |
| Maximum bytes per candidate file | 96,000 | 96,000 |
| Aggregate repository read bytes | 20,971,520 | 20,971,520 |
| Collection deadline | 10 seconds | 10 seconds |
| Selected context items | 60 | 60 |
| Context token budget (local estimate) | 12,000 | 12,000 |
| Enriched files | 6 | 6 |
| Characters per enriched file | 4,000 | 4,000 |
| Aggregate enriched characters | 12,000 | 12,000 |
| Generation/output ceiling | unchanged; no increase | unchanged; no increase |

| Independent fixture | Baseline | Story 0283 |
|---|---:|---:|
| Direct file candidates | 40 | 40 |
| Required artifacts in the candidate set | 1/3 | 3/3 |
| Required units observed in serialized mock request | 1/3 | 3/3 |
| Useful UTF-8 bytes / estimated tokens | 87 / 22 | 174 / 44 |
| Projected passage UTF-8 bytes | 106 | 216 |
| Complete projection bytes | 136,575 | 133,738 |
| Complete serialized mock request bytes | 196,726 | 193,910 |
| Local estimate for complete mock request | 49,181 | 48,477 |

`Zulu.java` and `ZuluTest.java` were absent from the baseline candidate set.
Both are nominated, selected, admitted and projected in 0283. The Markdown
guide retains its whole qualification. Exact source ranges and the Core
grounding allow-list are checked at the mock boundary. The 2,816-byte
reduction is approximately 1.43% and applies only to this fixture. Q5 bis
and Q8 bis used more request bytes than their historical provider-free
fixture baselines (60,312 → 67,905 and 76,614 → 82,486, respectively); they
are regressions for evidence delivery, not request-volume improvement claims.

The final provider-free replay metrics from the existing affected-suite
artifact are:

| Replay | Full serialized mock request | Useful units / UTF-8 bytes | Observed outcome |
|---|---:|---:|---|
| Independent discovery | 193,910 bytes (baseline 196,726) | 3 / 174 (baseline 1 / 87) | Candidate set 3/3 vs 1/3; all three exact fixture units, their ranges and typed references reached the in-memory mock boundary. |
| Q5 bis | 67,905 bytes (historical fixture baseline 60,312) | 4 / 90 | Both requested artifacts produced passages. The report passage retains the v5 row with headers, gains and complete “first or absent” qualification; all asserted report markers passed. The complementary Story passage was also delivered (2,792 UTF-8 bytes), and its held-out-v5 / five-pairs / S2-and-S4 recovery markers passed. |
| Q8 bis | 82,486 bytes (historical fixture baseline 76,614) | 3 / 152 | Five passages were serialized across source, test and ADR artifacts; the expected Java branch, named rejecting test and ADR rule markers passed. |
| Q7 negative | 63,324 bytes | 3 / 88 | Two passages reached the mock boundary; projected relation map is empty and serialized output has no `CAUSED_BY`. This is a structural fixture result, not a model response. |

## Acceptance verdicts

Verdicts below are limited to the frozen, provider-free acceptance scope.
“PASS” means the stated fixture/assertions passed; it does not mean a live
model used the evidence or that all repositories/questions will behave alike.

| Criterion | Verdict | Evidence |
|---|---|---|
| AC-1 | **PASS** | With matched fixture scope and budgets, the independent question discovers and nominates both `Zulu.java` and `ZuluTest.java`, absent from the baseline candidate set; candidates with required artifacts rise 1/3 → 3/3. Contrasting-question and no-question collector tests passed. |
| AC-2 | **PASS** | The source, test and explicitly scoped Markdown fixture asserts source/revision/path-bound references and exact ranges. Same-name out-of-scope content and a symlink escape are excluded; changed checkout is rejected. |
| AC-3 | **PASS** | All three independent fixture units are observed through selection, admission, projection and serialized mock request. Non-fitting pressure cases assert stage and reason separately. A diagnosed omission is counted only as an omission, never as delivered evidence. |
| AC-4 | **PASS** | Pressure tests assert deterministic terminal target outcomes under file, character and token constraints, exact-target priority, canonical tie-break, resource reason and reserve release. Fitting targets are separately asserted delivered; the omission-metadata exhaustion case is explicitly diagnosed and is not counted as delivery. |
| AC-5 | **PASS** | The independent guide's full two-line qualification and Q5 bis's table row/headers/continuation are present in projected text; Q8 bis checks source and test units. Tests assert discontiguous ranges and omission where a whole unit does not fit. |
| AC-6 | **PASS** | Collector/selection/enrichment/loss-ledger tests assert bounded stage diagnostics and budget accounting. Grounding allow-list suppression and Q7's empty relation map/no `CAUSED_BY` assert that co-presence does not establish causality. |
| AC-7 | **PASS** | The affected Java suite ran Q5 bis, Q8 bis, Q7 and the independent scenario; the AI Engine suite passed its historical projection tests. Existing contract/no-question tests remain in the focused and broader runs. |
| AC-8 | **PASS — controlled fixture only** | At unchanged ceilings, the independent fixture delivers 3/3 required units instead of 1/3; useful bytes rise 87 → 174 while full mock request bytes fall 196,726 → 193,910 (2,816 bytes, about 1.43%). This is the localized-question controlled scenario specified by the Story, not an economic or live-operation result. |

## Validation and limitations

- Baseline command: `mvn -o -pl backend -am test
  -Dtest=Story0282PassageDeliveryIntegrationTest#questionDiscoversAndDeliversIndependentEvidence
  -Dsurefire.failIfNoSpecifiedTests=false -Dstory0283.measureBaseline=true
  -Dstory0282.python=<isolated-python>` in the archived baseline: **1 passed**.
- Final focused Core run (`mvn -o -pl backend -am test` with the changed
  collector, enrichment, selection, scope, ledger and mock-boundary test
  classes) on a copy of the final worktree: **86 passed**, none skipped.
- Affected Core suite: `mvn -o -pl backend -am test
  '-Dtest=**/repositorycontext/**/*Test,**/collection/**/*Test,**/storycontextanalysis/**/*Test,**/engineeringcontext/**/*Test,**/projectcontext/**/*Test'
  -Dsurefire.failIfNoSpecifiedTests=false -Dstory0282.python=<isolated-python>`:
  **800 tests, 0 failures, 0 errors, 2 skipped**. The two
  `StoryContextCoreIntegrationTest` skips are gated by `q1.core.fullPython`
  and exercise the separate Q1 full Python/Core callback path. The exact
  Maven command did not set `-Dq1.core.fullPython=true`; the property defaults
  false, so JUnit assumptions skipped
  `invalidPlanRetryFailureCallbackIsAcceptedPersistedAndReadBackThroughCore`
  and
  `invalidPlanRecoveryExecutesCoreEvidenceAndPersistsGroundedFinalCallback`.
  The opt-in full Python/Core lifecycle callbacks are outside the 0283
  affected-suite selection; the skips do not indicate test failures.
- AI Engine: `LLM_PROVIDER=mock <isolated-python> -m pytest -o addopts= -q -rs`:
  **1,167 passed**, none skipped. The initial parallel attempt failed in
  the Q1 simulation because its nested Maven harness and the independent
  Maven run shared build output; the sequential run passed. Its Q1
  simulation report records zero external network and provider calls.
- SonarQube is configured for `devlog-ai` in `backend/pom.xml`. No Sonar
  credentials are configured in the isolated worktree or supplied in the
  environment; no SonarQube quality gate is claimed.
- Whole-backend `mvn -o -pl backend -am verify -Dstory0282.python=<isolated-python>`:
  **2,307 tests, 0 failures, 0 errors, 2 skips**, with the same Q1 gates.
  JaCoCo passed at **84.54% line coverage** (22,379/26,470). Surefire
  forcibly shut down its fork 30 seconds after `System.exit(0)`; test
  accounting and Maven verification completed successfully. This run
  compiled before the last omission-diagnostic change. The final focused run
  on a copy of the final worktree passed 86/86 tests and covers the only
  post-global production/test changes listed below.
- Post-global change inventory: (1) `SelectedFileContentEnricher.java` adds
  the target-specific `QUESTION_TARGET_*_UNSTORED_CONTENT` diagnostic when
  the final allocation cannot retain content; (2)
  `SelectedFileContentEnricherTest.java` adds assertions for that token-budget
  exhaustion path and unchanged token accounting; (3)
  `implementation-report.md` was updated with final global-suite results,
  this acceptance evidence, metrics and review reconciliation. No other
  source or test file changed after the global Maven/JaCoCo run. Items (1)
  and (2) are included in the final 86-test focused run; item (3) is
  documentation-only and was checked with `git diff --check`.
- Evidence discovery is lexical and bounded. Unsupported or oversized
  units can be omitted. The full mock-envelope estimator is a local
  character-length approximation, not provider usage. No live quality,
  latency, economics, model use, or causal improvement is established.

At the provider-free validation checkpoint, no external provider call,
embedding, ingestion, reindexing, live campaign, configuration change,
deployment or Git integration had occurred. For the current delivery state,
the implementation is committed and pushed on
`story/0283-question-driven-evidence-discovery`; PR
[#291](https://github.com/Hopeful117/devlog-ai/pull/291) is open toward
`main`. No merge or deployment has occurred. Story 0283 remains
`IN_PROGRESS` pending PR checks and human authorization to close it.
