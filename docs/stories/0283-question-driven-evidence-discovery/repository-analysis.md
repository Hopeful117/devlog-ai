# Story 0283 — Repository Analysis

**Accepted by the owner — 2026-12-05.** Repository and deployment evidence are anchored
to `aef835b6f1aab79ad0abbd4baf6c532dd07a5d05`. The next available number,
0283, was verified against `origin/main` and the read-only DevLog catalog. No
Story was registered during design. The documents are prepared in an isolated worktree.

## Documentary preflight — human exception

The project owner explicitly waived the **generative** DevLog preflight for
this design phase. No Story Agent execution was performed or claimed. The
exception did not amend general preflight policy. The owner subsequently
granted a distinct implementation-only exception (D3), using these canonical
sources and the pinned repository without a generative Story Agent call.

Inputs: the [Epic roadmap](../../epics/agent-response-reliability/epic.md),
the 2026-12-04 architectural investigation as recorded in [Story 0282's
background](../0282-targeted-and-traceable-evidence-delivery/story.md#background)
and [repository analysis](../0282-targeted-and-traceable-evidence-delivery/repository-analysis.md),
the historical [Story 0280 evaluation](../0280-devlog-agent-e2e-functional-validation/story.md),
[Story 0260](../0260-question-driven-bounded-adr-discovery/story.md), and the
reports for [Evidence Delivery Budget Coordination](../0282-targeted-and-traceable-evidence-delivery/implementation-report.md)
and [Operational Output Ceiling Governance](../0175-story-context-complex-response-completion/implementation-report.md).
The investigation was used through its repository references and recorded
findings; a separate underlying transcript was not required or verified.
An exact-title search of the Obsidian vault returned no matching notes; no
vault content informed the design.

Accepted [ADR-006](../../decisions/ADR-006.md),
[ADR-063](../../decisions/ADR-063.md), [ADR-067](../../decisions/ADR-067.md),
[ADR-069](../../decisions/ADR-069.md), [ADR-079](../../decisions/ADR-079.md)
and [ADR-085](../../decisions/ADR-085.md) govern trust, Core authority,
projections, layered budgets and document discovery respectively.
The pinned repository confirms current behavior; a persisted result remains an
AI interpretation. Status from the DevLog catalog and the owner's decision
take precedence over the historical `IN_PROGRESS` wording in the source
Story 0282. This analysis does not change it.

## Q5 bis post-hotfix — established observations

Operation `199b36d5-a66f-4d09-8efd-b4eacddd4cf8`; persisted task/snapshot
`a57b3990-f656-4414-aae3-b63d57d144f4`; Core correlation
`ff097f2b-3a85-450f-9507-22c5694e6ddf`. The `devlog-ai` scope had no
`storyId`. It requested the Story and evaluation report for 0279. Requested
and resolved Git revision were both the design SHA. Engineering baseline
freshness remained `STALE`/`PARTIALLY_FRESH`, separate from the consistent
repository revision. Sources for the following table are the read-only
authenticated MCP snapshot and completed result, and the task-correlated
AI Engine events `provider_request_output_allowance` and
`provider_usage_measured` from the controlled run.

| Stage | Observation |
|---|---|
| Selection | Both requested files were selected; 1,278 candidates, 60 selected, 5,021 context tokens accounted by Core under a 12,000 limit. This count is not provider input. |
| Locator and admission | The locator ran. One passage of the report was `PASSAGE_LOCALIZED`, `PASSAGE_ADMITTED`, then `PASSAGE_PROJECTED` in `sca/v3`, with six segments on lines 1, 9, 21, 101, 107 and 122. The Story had no passage or body: `ENRICHED_FILE_LIMIT`. |
| Semantic unit lost | The projection retained report line 107 but not its continuation on line 108, “or absent”. The result incorrectly restricted five v5 misses to cases where chunk 0 was first; the report says first **or absent**. This links a concrete loss of qualification to the error without claiming that the loss alone caused the model's wording. |
| Essential evidence absent | The v5 table and S4 comparison were outside the delivered segments: 9/16 S4, 5/16 D1 replay, 9/16 R0 replay, and four gains on the best-first branch. Near-tie limitations and admission caveats were also absent. See the [report, lines 44–108](../../evaluation/story-0279-adr-excerpt-best-chunk-first-report.md#L44-L108). |
| Budget coordination | Character reserve 7,816, used 3,202, released 4,614. Target 3,000 estimated passage tokens; 1,954 available, 243 used, 1,711 released; 60 general tokens used. These are aggregate accounting values, not the size of the single projected passage. Both reserves operated, yet did not protect the exact-file slot or the semantic unit. |
| Output | Core authorized `REDUCED` at 2,500 (minimum 2,048); AI Engine sent 2,500. One observed generation: 113,341 input, 1,529 output tokens, 405 reasoning tokens reported, 30,980 ms. The owner accepted Generation Output Limit Governance **for this generation**. |
| Functional result | `NOT_ESTABLISHED`. The comparison run had no targeted passage and 102,261 provider input tokens. This run used more input; with the revision change and non-deterministic generation, no economic or causal improvement is demonstrated. |
| Unmeasured | Exact provider-bound evidence visibility is `AUTHORIZED_NOT_MEASURED`; projection does not prove prompt visibility, model attention or use. The count of query embeddings consumed was not demonstrated. |

## Targeted source findings at the pinned revision

| Boundary | Verified behavior and consequence |
|---|---|
| Request → discovery | `DevLogStoryAgentService` and `StoryContextPreparationService` pass the question and pin to `EngineeringContextFacadeImpl`; `RepositoryContextEngine.build` constructs `ContextRequest` with the question. `DocumentBodyCollector` uses it for ADR candidate discovery. `RepositoryStructureCollector.produceFileLevelEvidence` builds source/test/config and requested-file candidates from the secure scan with a 40-item cap; the bounded content-assisted `rankRequestedCandidates` uses the **intent objective**, not `request.question()`. Some question signals exist; propagation into a distinct, bounded non-ADR candidate path is the missing link. |
| Candidate → selection | `RepositoryContextEngine.compose` ranks, selects, then enriches. `BudgetedDiverseEvidenceSelector` preserves existing requested-file and diversity behavior, subject to budgets. A path priority is not a new access grant. Discovery hits cannot skip selection or become citable by themselves. |
| Selection → body | `SelectedContentAllocationPolicy` does include `request.question()`. `SelectedFileContentEnricher.enrichEvidence` checks `maxEnrichedFiles` **before** the secure read/locator. The 0282 hotfix reallocates preloaded generic characters and returns unused capacity; it does not reserve remaining file opportunities for exact requests or bound what counts as an intact semantic unit. |
| Locator → projection | `QuestionAwarePassageLocator.locateComplementary` builds and merges bounded line windows; a whole line/window does not guarantee a whole paragraph, list item or table assertion. The `endLine` of the first segment is not the extent of all segments. `StoryContextAgentProjectionV1` persists typed references, revision and ranges; `ContextLossLedger` accounts for losses. Neither a projected reference nor `COMPLETE` on a bounded body proves full-file or model visibility. |
| Possible reuse and its limits | `SecureRepositoryScanner`, `SecureRepositoryContentReader` and `RepositoryRevisionScope` supply inventory, safety and revision seams. Story 0231's `SEARCH_EVIDENCE` and `InvestigationCapabilityExecutionService.requestedFiles` show bounded path filtering, but the action is a task-level investigation path, not a second candidate authority. Reuse only compatible read and matching primitives; do not invoke the action or start a loop. |
| Whole request | `StoryContextSubmissionService` estimates prompt input and authorizes output separately through `StoryContextBudgetPreflight`. Q5 bis estimated 75,084 prompt input tokens at Core versus 113,341 provider input tokens. A local context or text cap alone does not bound the full request at that same number. Budget traces and full serialized request measurements require distinct denominators. |

## Alternatives and recommendation

| Option | Assessment |
|---|---|
| Discover more candidates first; defer delivery changes | Small diff, but reproduces Q5 bis's ambiguity: proof can be found and still leave the answer with only a path or incomplete fragment. Not an acceptable demonstration of the value of discovery. |
| Ship a separate delivery prerequisite | Isolates bugs and would be justified if delivery needed a new architecture or wire contract before discovery. Current gaps can use the existing selector, enricher, secure reader and loss ledger. Make the delivery behavior an internal dependency and test it separately inside 0283. |
| Integrate minimal delivery guarantees with bounded deterministic discovery | **Recommended.** Adds no search service, new retrieval provider, ranker or budget. Makes discovery and delivery independently measurable while proving their continuity on new evidence. |
| General search/index, larger budgets, Python reconstruction or multi-turn rescue | Rejected: broader cost and trust surface, weaker attribution, and incompatible with this slice's constraints. |

ADR-085 explicitly authorizes only the initial ADR documentary slice, and
keeps ADR-063 §42.5 in force for other document categories until separately
decided. [ADR-086](../../decisions/ADR-086.md) therefore isolates
one narrow decision: allow question-driven discovery of **authorized,
explicitly path-bounded non-ADR documentation**, without automatic general
roadmap/document discovery. The owner accepted this narrow decision. The
existing Story-related documentation and ADR channels are preserved.

## Hypotheses, unknowns and design gates

- **Hypothesis:** conserving exact-file opportunities and intact local units
  can improve useful evidence density without increasing the total request
  when generic/duplicated context is present. Validate on a baseline-matched
  provider-free fixture, not from the one live comparison.
- **Hypothesis:** bounded lexical/content signals add previously absent files
  for some questions. They can still miss paraphrases or corpus items outside a
  scan cap. No universal recall or readiness claim.
- **Unknown:** the exact joint time/read headroom for a discovery pass at
  repository scale, and whether traces can fit existing strict schemas
  without a new projection version. Measure locally within the existing
  limits; omit safely if limits are insufficient. Propose a separate version
  decision only if existing channels cannot carry required diagnostics.
- **Unknown:** exact provider visibility, count of embedding calls in the
  historical run, and the balance of live quality/latency/cost. These are not
  acceptance claims of 0283.
- **Guard:** if a smaller projection changes Core's completion class,
  preserve the existing classifier and fail-closed output authorization.
  A rejected non-REDUCED request at 2,500 is not permission to inflate
  budgets, manufacture truncation or relabel the request.

**Decision:** the owner approved the analysis, ADR, plan and provider-free
matrix for implementation. This approval does not authorize closure or Git
integration.
