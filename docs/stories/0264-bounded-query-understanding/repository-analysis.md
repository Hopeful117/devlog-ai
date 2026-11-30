# Story 0264 — Repository Analysis

## Stage

**Repository Analysis approved by the human project owner — 2026-11-30**

This artifact records the analysis that preceded implementation. The analysis
itself used no provider call, real `AiTask`, embedding, synchronization,
checkpoint mutation, or Git integration. Implementation authorization is
recorded in the canonical Story and implementation report.

## Repository and Governance State

- Repository: `devlog-ai`
- HEAD: detached at `7ecc1680`
- Worktree: already modified before this Story:
  - `tools/devlog_mcp/runtime.py`
  - `tools/devlog_mcp/tests/test_runtime.py`
  - untracked `docs/decisions/ADR-084.md`
  - untracked Story 0246 and 0247 directories
- Story formalization added:
  - `docs/stories/0264-bounded-query-understanding/story.md`
- No existing files were reverted or overwritten.
- DevLog registration succeeded:
  - canonical Story number: **0264**
  - DevLog Story UUID: `7d5a18e6-b402-46bd-881e-940a37f3de06`
  - status: `REGISTERED`
- DevLog confirmed that Story 0260 is not registered. 0264 was selected as the
  next number after the registered 0263; no new Epic was created.

## DevLog Preflight

The mandatory preflight used `devlog_story_agent` with the registered Story
UUID and stable idempotency key
`story-0264-repository-analysis-preflight-v1`.

The first result was `POLL_TIMEOUT` with `lastKnownStatus=SUBMITTED`; the exact
same request and key were resumed once as required. The terminal result was
`GROUNDING_REQUESTED_FILE_SCOPE`.

The preflight nevertheless established bounded metadata:

- task/snapshot: `56b643cf-2b0c-440d-bc4e-cf42867c1380`
- resolved evidence revision: `d5a12ce57b6f4dfbb3b65d888dffc2f5c60d1cf8`
- context/projection digests were returned
- context was truncated and stale/partially fresh
- freshness revision differed from evidence revision

**DEVLOG_CONTEXT_ERROR:** no usable grounded synthesis was returned. Conclusions
below rely on the current repository and accepted ADRs/Stories, not on an
unverified AI synthesis.

## Relevant Accepted Constraints

### Confirmed

1. **Core authority is preserved.** ADR-063 and ADR-067 require Java/Core to
   own scope, revision, retrieval, candidate identity, trust, grounding and
   result acceptance. Python may only execute bounded probabilistic generation.
2. **AI output is not trusted.** ADR-006/ADR-067 prohibit treating generated
   query terms as evidence, citations, grounding support or trusted knowledge.
3. **Existing retrieval budgets remain authoritative.** `RepositoryContextEngine`
   collects, ranks, selects and enriches under configured budgets. The current
   default evidence ceiling is 60 and token ceiling is 6000.
4. **Existing fusion must not be changed.** `RetrievalFusionService` and
   `DeterministicEvidenceRanker` already implement the existing lexical/semantic
   RRF path. Story 0264 must not alter that service or its parameters.
5. **Existing contracts are strict and versioned.** The AI Engine validates
   Story Context projection, identity, digests and grounding metadata.
6. **Existing snapshots are execution-scoped.** `AiTask.contextSnapshot` is
   populated from the Core canonical context and is used for immutable snapshot
   identity and callback validation.

### Current retrieval path

`StoryContextPreparationService` calls
`EngineeringContextFacadeImpl.getCanonicalEngineeringContext(...)`, which
delegates to `RepositoryContextAdapter`. The adapter includes the question in
the deterministic selection text and calls `RepositoryContextService.build`
with the existing scope and revision. `RepositoryContextEngine` then performs
collector aggregation, ranking, budgeted selection, enrichment, and digest
construction. This is the correct insertion boundary for an auxiliary
query-understanding result, provided the original search is retained and both
searches use the same scope.

### Current fusion path

`RetrievalFusionService` accepts lexical and semantic ranked lists, uses
configurable weights and `k`, and returns deterministic scores keyed by the
evidence `reference`. `DeterministicEvidenceRanker` identifies semantic
retrieval through provenance and otherwise uses the existing term model.
Existing tests cover shared candidates, channel-only candidates, rank
monotonicity, configurable weights and empty semantic fallback. These tests do
not validate Story 0264's two lexical query lists or its three previously
studied questions; that validation belongs in the implementation plan/tests,
without creating a new benchmark.

## Correction Resolution

### A — Result versus metadata

Resolved in the Story contract: the AI Engine returns only a bounded
reformulation and bounded concepts. Core computes question digest, contract
version, correlation identity, scope, revision and provenance, then validates
the result against the exact original question. No digest is requested from the
LLM.

The current AI Engine has reusable structured-generation seams:
`StoryContextAnalysisPromptBuilder`, `LlmProvider.generate_structured`, strict
Pydantic contract models, and the ChatGPT OAuth provider. The current Story
Context generation service has an existing corrective retry for its rich
analysis contract. Story 0264 must not reuse that retry for query
understanding: the new bounded operation needs no autonomous LLM retry and
must fail to original lexical fallback.

### B — Fusion validation

The current repository supports deterministic candidate fusion and canonical
reference ordering, but no evidence was found that the 2:1/60 proposal has
already been validated for this exact auxiliary double-lexical materialization.
The three studied questions and reformulations must therefore be treated as
existing fixtures/observations to replay, not as a new benchmark or an
optimization campaign.

The plan must add a bounded validation using current budgets and assert:
original contribution, enriched-only admission, gain preservation, bounded
regressions, canonical deduplication, and repeatability. It must not change
`RetrievalFusionService`, lexical/semantic RRF settings, selector ceilings,
Knowledge Floor, or grounding rules.

### C — Lifecycle and immutability

The current lifecycle has useful primitives:

- `AnalyzeStoryContextUseCase` performs authorization, validates intent,
  computes submission/idempotency digests, acquires a database advisory lock,
  detects conflicts/replays, and supports a reservation path.
- `AiTaskRepository` provides idempotency lookups and pessimistic locks.
- `StoryContextSubmissionService.reserveCredentialBinding` creates the main
  `AiTask`, authorizes and binds the provider without dispatching it.
- `AiTask` stores immutable identity fields, context snapshot, digests, status,
  and bounded lifecycle diagnostics.

However, the current reservation is for the **main Story Context task**, not
for a pre-provider auxiliary query-understanding phase. It creates and
persists the main canonical context before authorization and does not provide
an independent durable state for “query understanding reserved/processing/
completed/failed” before the final document discovery and canonical snapshot.
Appending query-understanding output to `contextSnapshot` after it is persisted
would violate the requested immutability guarantee. Reusing an existing
business state would conflate task phases.

This is a material structural incompatibility, not something to hide in a
mutable snapshot. The minimum safe design decision required before
implementation is an execution-scoped, Core-owned auxiliary reservation/result
representation (or an explicitly approved equivalent extension) with:

- authorization-before-consumption;
- idempotency-key and request-digest binding;
- concurrency serialization and conflict detection;
- bounded terminal states for provider interruption/timeout/invalid output;
- immutable auxiliary result and deterministic provenance;
- a one-way handoff into one final immutable canonical Story Context snapshot;
- preservation of existing main `AiTask` states and all existing digests.

The plan must first determine whether an existing repository-consistent
representation can satisfy this without a new table. If not, it must present
the smallest migration/entity change for human resolution before production
implementation. No implementation authorization is inferred from this
analysis.

## Eligible Scope and Fallback

Eligibility can be enforced at the Story Context entry point and intent
identity, before the existing submission path. Non-question-driven requests,
investigation workflows, project understanding, analysis workflows and all
other retrieval paths must not invoke query understanding.

The original lexical query must always be retained as a first-class channel.
Any disabled flag, authorization failure, provider timeout, invalid/oversized
output, ambiguous interruption or unavailable ChatGPT OAuth binding must
produce deterministic original-lexical fallback. No paid-provider fallback and
no ambiguous retry is permitted.

## Security and Trust Findings

- No embeddings are needed or permitted for this Story.
- The AI Engine must receive no repository documents or ContextPack.
- Reformulation/concept strings must be excluded from allowed grounding
  references and citable evidence resolution.
- Query-understanding provenance may be retained as bounded technical
  execution metadata, but must not enter the evidence trust map.
- Project/source/revision scope must be bound by Core before either lexical
  search is executed.
- Existing authorization and budget preflight must remain before any actual
  provider dispatch.

## Required Tests Identified

The existing test infrastructure is suitable. Relevant current tests include
`StoryContextSubmissionServiceTest`, `StoryContextCoreIntegrationTest`,
`StoryContextResultValidatorTest`, `StoryContextBudgetPreflightTest`,
`AiTaskServiceTest`, `AiTaskTimeoutRecoveryServiceTest`,
`RepositoryContextEngineTest`, `RepositoryContextAdapter*Test`, and
`RetrievalFusionServiceTest`.

The implementation plan must map tests for:

- authorization before provider call and quota consumption;
- compatible idempotent repetition;
- concurrent submissions and conflicting keys;
- interruption after provider start, timeout, invalid output and no
  autonomous retry;
- kill switch and all non-eligible workflow paths;
- original lexical fallback;
- same project/source/revision isolation;
- original-question preservation and deterministic digest ownership;
- canonical identity deduplication and deterministic ordering;
- immutable canonical snapshot and immutable auxiliary representation;
- generated terms never entering evidence references or grounding allow-lists;
- no embedding/provider call outside the bounded eligible operation.

No real provider, real AI task, embedding, synchronization, or live evaluation
may be used.

## ADR Sufficiency

ADR-006, ADR-063, ADR-067, ADR-069, ADR-079 and ADR-080 cover the authority,
trust, retrieval, budget, scope, fusion and snapshot principles sufficiently
for analysis. No new ADR is justified at this stage.

The auxiliary pre-provider reservation representation is an implementation
contract decision that must be resolved in the Implementation Plan or escalated
for human approval if it requires a new persistence boundary. It must not be
silently introduced as a new architectural decision.

## Analysis Conclusion

The bounded capability is compatible with the Core/AI boundary and existing
retrieval pipeline in principle, but implementation is blocked until the
auxiliary pre-provider reservation/result representation is explicitly planned
without mutating the canonical snapshot or reusing an unrelated `AiTask` state.
The fusion policy also remains a candidate until the required bounded replay of
the three existing questions is documented in the plan.

**Recommendation:** approve this Repository Analysis only to permit the next
workflow stage, Implementation Planning. Do not treat it as implementation
authorization.
