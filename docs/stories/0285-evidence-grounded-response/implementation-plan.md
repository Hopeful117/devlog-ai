# Implementation Plan — Story 0285 Evidence-Grounded Response

## Purpose and authorization

This plan is approved for implementation by the human, based on repository
revision `4904a20b92220ada5da98f720bf1dc0ffac4392e`. Canonical DevLog
registration and transition to `IN_PROGRESS` are required before application
code changes. No provider, embedding, ingestion, index, live campaign or runtime
configuration is authorized.

## Approved decisions D1–D8

- **D1:** reuse Story 0209's existing grounding and provider-free evaluation;
  its canonical acceptance remains unresolved and its lifecycle/history are
  immutable here. Reuse 0210/0222 evaluation mechanisms without production
  authority.
- **D2:** implement optional `claimSupport` detail using the three existing
  classifications and the four accepted statuses. Statuses are AI Engine
  interpretations, not Core truth verdicts. P1 selects the smallest compatible
  name/placement.
- **D3:** `SUPPORTED`: authorized references required. `PARTIALLY_SUPPORTED`:
  authorized references and non-empty qualification required.
  `NOT_ESTABLISHED`: non-empty qualification required, references optional; with
  no references, state that evidence is unavailable in the authorized context,
  not absent throughout the repository. `CONTRADICTED`: authorized references
  and non-empty qualification required. Core remains the only authority for
  reference authorization, provenance, scope/revision, snapshots and admission
  of investigation evidence.
- **D4:** keep finding prose, classification, qualifications and claim support
  coherent. Add no naive text comparison, keyword matching or artificial
  semantic validator. Update generation instructions; enforce only
  mechanically checkable invariants and document semantic-only inconsistencies.
- **D5:** preserve finding-level grounding for simple responses. Use
  claimSupport when material propositions differ in evidence/qualification,
  complementary association matters, or important contradictions/limitations
  need explicit treatment. Do not duplicate every finding or require exhaustive
  decomposition. Core cannot claim to detect all missing claimSupport.
- **D6:** distinguish absence, partial and complementary evidence,
  contradictions, intent/implementation divergence and temporal/scope
  differences. Do not equate absence with contradiction or automatically
  classify code/documentation divergence; retain sources and qualification and
  do not resolve conflicts deterministically.
- **D7:** P1 inventories strict provider schemas, DTOs, callbacks, mappings,
  historical results/replays and MCP/REST consumers. Demonstrate the complete
  output round-trip; preserve history; use existing result persistence only.
  No new claim table, memory persistence or migration. A material
  incompatibility blocks implementation pending human arbitration.
- **D8:** no new ADR for the additive extension. Reconsider only for a
  substantive responsibility, trust, governance, incompatible-contract,
  persistence/promotion or execution-guarantee change. Preserve ADR-006,
  ADR-063, ADR-066, ADR-067 and ADR-087.

## Design summary

Retain existing finding-level grounding as the normal representation. P1
selects optional `claimSupport` inside each existing `GroundingMetadata`
instance. This is the narrowest shared location on objective summaries and
findings and reuses the existing Core allow-list validation path. Entries are
proportional to material propositions with distinct evidence/qualification,
meaningful complementary-source association, or important contradiction/
unresolved limits. No exhaustive decomposition or duplicate finding list.

Candidate shape to validate during implementation:

```json
{
  "claimSupport": [
    {
      "claim": "One independently checkable proposition",
      "classification": "FACTUAL_EXTRACTION",
      "evidenceReferences": ["Core-authorized-reference-A"],
      "status": "SUPPORTED",
      "qualification": null
    }
  ]
}
```

`classification` reuses the existing allowed values
`FACTUAL_EXTRACTION`, `AI_INTERPRETATION`, `RECOMMENDATION`. Statuses are the
accepted `SUPPORTED`, `PARTIALLY_SUPPORTED`,
`NOT_ESTABLISHED`, `CONTRADICTED`. They are AI interpretations, not deterministic
Core verdicts. D3 validation is exact: `SUPPORTED` and `CONTRADICTED` require
authorized references; `PARTIALLY_SUPPORTED` requires authorized references
and a non-empty qualification; `NOT_ESTABLISHED` requires a non-empty
qualification and may omit references. If omitted, the qualification means the
authorized context does not establish support, not that no repository evidence
exists. Core validates shape, accepted classification/status, qualification
bounds, reference authorization and scope/revision/provenance, and the existing
admission rules for investigation evidence. An outcome does not prove
entailment. Do not add a parallel generic claim model.

Do not require claim entries for simple responses. For compound conclusions,
include one entry per material proposition whose support differs, whose
qualification matters, or whose evidence needs to be independently audited.
Do not split prose into trivial fragments. This policy is semantic and must be
evaluated by independent human review, not guaranteed by a schema.

## Boundaries and invariants

1. Java Core remains authoritative for context construction, authorization,
   provenance, revision/snapshot binding, deterministic validation and callback
   acceptance.
2. Python remains responsible for probabilistic interpretation and defensive
   validation; no Python context reconstruction or trusted persistence.
3. Evidence identity continues to use the existing Core-issued references.
   Optional resource/navigation values do not grant grounding authority.
4. Causal locators, roles, thresholds and causal answer validation remain
   specialized. Reuse proven resolver behavior only if the new contract needs
   it; do not generalize its causal-specific semantics.
5. Finding-level grounding, Story 0209 response-quality dimensions, Story 0210
   acceptability and Story 0222 abstention/confidence evaluation are reused,
   not reimplemented.
6. No second LLM validation call, prompt-generation retry, generation count,
   timeout, action cap or budget increase is allowed.
7. No semantic correctness, relevance, entailment or truth claim is inferred
   from authorization, schema validity, a digest, confidence or citation count.
8. No changes to ADR-006 promotion, ADR-087 time behavior, retrieval, ranking,
   S4, Query Understanding, delivery, ingestion, indexing or production
   configuration.

## Work packages

### P1 — Contract and compatibility inventory

**P1 INVENTORY COMPLETE — wire round-trip assertion remains a P3 verification.**
P1 findings against the pinned source:

- The shared Java result and Python provider schema both place existing
  finding-level `grounding` on the objective summary and each finding.
  `GroundingMetadata` is therefore the smallest common extension point.
- `provider_result_to_internal` serializes provider output by alias; callback
  payloads retain the nested result. Core validates the callback before storing
  the normal JSON `analysis_snapshot`. Query service converts that snapshot to
  the shared result DTO; REST response and MCP tool serialize/read that result.
- Java record constructors normalize null collections to empty collections;
  an omitted historical JSON property therefore remains readable. Python uses
  `extra="forbid"`, so a `model_validator(mode="before")` will normalize a
  missing historical `claimSupport` to `[]` while the new provider schema keeps
  the property required. This permits strict providers to receive a required
  array (empty when unused) without making old callbacks/replays invalid.
- ChatGPT derives a strict schema with its strict-schema helper; OpenRouter
  submits `model_json_schema()` with `strict: true`; Gemini submits the model
  schema for structured output; Anthropic submits it as a tool input schema.
  Keeping `claimSupport` required and typed as an array in generated schemas
  avoids optional-property incompatibility. Legacy acceptance is a parse-time
  compatibility rule, not a weakening of generated schemas.
- No consumer-specific protocol version, migration, or new persistence is
  required: this is nested in the existing result snapshot and absent legacy
  fields normalize to empty. Existing stored bytes/digests are not rewritten.
- Adding a typed field necessarily changes today's provider/output-schema and
  prompt-content digests. The historical replay and its capture digests remain
  untouched. Replay-only loading now separates “replay this captured
  historical artifact” from “validate this scenario against the current
  production prompt/schema”; it continues to compare the unchanged scenario
  reproducibility values with the replay capture. The default scenario loader
  remains strict for current-contract validation/live use.
- The selected property is `claimSupport` on `GroundingMetadata`. Each entry
  has `claim`, existing `classification`, `evidenceReferences`, `status`, and
  nullable `qualification`. Its classification uses the existing three-value
  vocabulary; support status is the four-value accepted vocabulary. References
  reuse `EvidenceRef` and the existing Core effective allow-list path.
- Trigger guidance is limited to material propositions with distinct
  evidence/qualification, meaningful complementary-source association, or
  important contradiction/unresolved limits; no exhaustive decomposition or
  duplicate finding list.
- Provider-to-MCP/REST round-trip is testable through the real schema,
  callback validator, canonical JSON storage and read serializer; the
  provider-free end-to-end assertion is scheduled in P3 before P1-dependent
  implementation is considered complete.

No material incompatibility was found in the inspected source contract. Do not
add a parallel claim model or result persistence path.

### P2 — Deterministic contract validation

- Implement the approved optional structure in the smallest selected
  shared/Core and Python contract location, preserving default handling for
  legacy results and provider schema requirements for strict structured output.
- Reuse the existing three classification values. Validate allowed support
  statuses, bounded claim/qualification strings, reference membership in the
  effective Core allow-list, and existing snapshot/revision/provenance rules.
- Enforce D3 exactly: `SUPPORTED` and `CONTRADICTED` require non-empty
  authorized references; `PARTIALLY_SUPPORTED` requires non-empty authorized
  references and non-empty qualification; `NOT_ESTABLISHED` requires
  non-empty qualification and may omit references. If references are absent,
  prompt the AI to say that the authorized context does not establish the
  claim, not that no repository evidence exists.
- Ensure supplied references are authorized by Core, including dynamic
  investigation evidence only after existing Core admission checks. Never
  derive authorization from an AI-supplied reference.
- Add deterministic cross-field checks only where typed values enable them.
  Keep the existing output-classification/grounding consistency. Do not inspect
  prose with substring, keyword or naive text-match logic. A validator cannot
  prove that the finding prose agrees semantically with a status; record that
  limitation and evaluate it separately.
- Do not validate natural-language entailment, infer a contradiction, or
  choose the correct side of a conflict.
- Preserve causal V2/V3 validation and existing 0209 checks.

### P3 — Provider-free tests and replay

- **Frozen before behavior-changing code:** S1–S12 in
  `claim-support-oracles.json`, pinned to the base revision, with deterministic
  assertions and semantic review questions separated. These are scenario
  expectations, not evidence that a real model passed. Do not tune them during
  implementation; semantic evaluation remains `NOT_RUN`/`NOT_EVALUATED`.
- Add deterministic contract tests for all structural status/ref/qualification
  mutations, strict provider schema requirements, legacy result parsing, and
  output-mapping/callback/canonical-result/MCP/REST round-trip.
- Demonstrate a provider-free end-to-end flow using the actual prompt schema,
  parsing/mapping, Core callback validator, canonical storage and applicable
  read path. Simulate only the provider generation; do not replace Core
  validation/mapping with a test-only shortcut.
- Cover one multi-claim result with distinct references and a simple result
  without claimSupport.
- Add independent response fixtures with human-reviewed expected claim
  boundaries and evidence attribution. Keep expected semantic labels separate
  from deterministic pass/fail fields.
- Reuse historical fixtures without changing their captured digests, expected
  outcomes or prior verdicts. Replay-only mode must parse legacy results via
  backward-compatible defaults while preserving strict current-contract
  validation for live/current scenario loading.
- Run only provider-free tests; do not call any model or external embedding
  service.
- Scripted output validates transport/contract mechanics only, not real-model
  decomposition, interpretation or qualification quality.

### P4 — Documentation and final technical report

- Document the new fields, their non-guarantees and compatibility behavior.
- Reconcile only the present-state statements in the 0284 Story, ADR-087 and
  Epic that are stale at the pinned revision; do not rewrite historical
  reports, test evidence, verdicts or limitations. If the acceptance report
  needs context, append a dated lifecycle note rather than editing its
  historical checkpoint.
- Preserve 0284's limits: completion does not imply production activation.
- Keep the documentation delta minimal and scoped to:
  - `docs/stories/0284-targeted-agent-investigation/story.md`: replace the
    current `IN_PROGRESS`/integration-in-progress statement with the verified
    completed lifecycle at target `4904a20b92220ada5da98f720bf1dc0ffac4392e`;
    retain the existing acceptance boundary and non-activation caveat.
  - `docs/decisions/ADR-087.md`: retain ADR status `Accepted`; update only the
    stale integration-progress sentence to say the associated 0284
    implementation is complete at the verified target, without claiming
    production activation.
  - `docs/epics/agent-response-reliability/epic.md`: update the 0284 roadmap
    item from `IN_PROGRESS` to `COMPLETED` and remove only the stale ongoing
    integration wording.
  - `docs/stories/0284-targeted-agent-investigation/acceptance-report.md`:
    preserve its historical checkpoint, tests, verdict and limitations. If a
    current-state pointer is necessary, append a clearly dated lifecycle note
    referencing the later verified completion; do not rewrite the old status
    in place.
  - Leave the historical 0284 Repository Analysis and Implementation Plan
    unchanged.
- Report Story 0209's technical evidence separately from its unresolved
  canonical acceptance.
- Do not create an ADR unless a substantive architecture/trust/contract/
  persistence/governance change becomes necessary. Raise that decision before
  implementing such a change.

## Acceptance-to-work mapping (AC-01–AC-23)

| Criteria | Work package / validation evidence |
|---|---|
| AC-01, AC-03 | Reuse current finding/objective grounding; P3 simple no-claimSupport case |
| AC-02, AC-04 | P1 location decision; P2 mapping; P3 distinct and complementary reference fixtures |
| AC-05 | P2 exact status/qualification/ref mutation matrix; S4/S5/S10 human oracle |
| AC-06 | P2 effective allow-list checks and dynamic-evidence admission mutation tests |
| AC-07, AC-09 | P2 Core/Python boundary and no semantic-proof tests/docs |
| AC-08 | P2 typed cross-field invariants only; prompt review and human semantic cases |
| AC-10, AC-11 | Existing causal tests and one-shot/direct FINAL/investigation/ADR-087 regression |
| AC-12 | Strict provider schemas; legacy decode; callback/storage/MCP/REST round-trip |
| AC-13, AC-14 | Frozen S1–S10 fixtures and deterministic mutation suite |
| AC-15, AC-16 | Historical fixture/digest comparisons and preserved status report |
| AC-17, AC-18 | Report classifies deterministic results vs semantic NOT_RUN/NOT_EVALUATED |
| AC-19, AC-20 | 0209, 0210 and 0222 records/tests reused; no lifecycle mutation |
| AC-21 | ADR comparison; no new ADR absent substantive scope change |
| AC-22 | Minimal 0284/ADR-087 current-state reconciliation, history preserved |
| AC-23 | Final diff/config/lifecycle/worktree and persistence scope review |

## Validation scenarios

All fixture oracles below require independent human review before a semantic
result is claimed. Provider-free contract assertions are deterministic; the
model's choice of claim, evidence relevance or outcome is not.

| ID | Scenario | Deterministic/provider-free oracle | Semantic property requiring human review |
|---|---|---|---|
| S1 | Simple factual answer with one finding | Existing finding grounding accepted; no claim-support entry required | Whether the concise proposition is faithful |
| S2 | Compound conclusion: two claims with different source references | Claim entries preserve separate authorized references and pass scope checks | Correct decomposition and whether each passage supports its claim |
| S3 | Complementary evidence jointly supports one claim | Both authorized refs can be associated with the same claim; no false single-source requirement | Whether the combination actually supports the proposition |
| S4 | Partial conclusion: one supported claim and one unsupported subclaim | Supported entry has refs; unsupported entry is qualified and `NOT_ESTABLISHED`; response can remain partial | Whether the boundary between supported and unsupported is correct |
| S5 | Possible divergence between current implementation and normative ADR/Story | Both sources retain distinct authorized provenance/revisions; no deterministic contradiction is inferred | Whether this is a real contradiction and accurate intent-versus-implementation explanation |
| S6 | Mere temporal/co-occurrence evidence offered for causation | Existing causal contract continues to reject affirmative causal status if it violates causal rules | Whether a general non-causal claim avoids implying causation |
| S7 | Missing, unauthorized, stale-revision, fabricated or non-admitted dynamic claim reference | Core rejects invalid reference/scope or denies dynamic reference absent its existing persisted-action admission; no callback acceptance | Not a semantic judgment |
| S8 | Status mutation matrix: `SUPPORTED`, `PARTIALLY_SUPPORTED` or `CONTRADICTED` without refs; missing/empty required qualification; `NOT_ESTABLISHED` without qualification | Deterministic contract rejection; `NOT_ESTABLISHED` without refs is allowed with required qualification | Not a semantic judgment |
| S9 | Truncated or incomplete context | Existing 0209 truncation and abstention checks remain in force; optional claim status cannot bypass them | Whether remaining claims are appropriately bounded |
| S10 | Conflicting evidence with a bounded answer | Both evidence sources can be represented; no structural rule silently chooses a winner | Whether conflict description and qualification are fair |
| S11 | Existing causal locator and snapshot-digest cases | Existing resolver tests continue to pass unchanged | No new generic entailment promise |
| S12 | Historical 0209/0210/0222/0280/0282/0283/0284 cases | Existing expected deterministic outcomes and verdict labels preserved | Historical live-model quality remains not established |

The frozen oracle file is the independent scenario contract and is not a
behavioral test fixture. It was captured before application changes against
repository revision `4904a20b92220ada5da98f720bf1dc0ffac4392e`. S1–S10 cover
new semantic cases; S11–S12 are historical regression material, not proof of
new semantic quality. Do not tune a scenario and claim independent validation
from that same scenario. Semantic scoring remains for human review.

## Required validation commands after authorization

Run focused tests first, adapting class/file names to the final implementation:

```bash
./backend/mvnw -pl backend -am test \
  -Dtest=StoryContextResultValidatorTest,AnalyzeStoryContextUseCaseTest,TaskSnapshotEvidenceResolverTest,StoryContextCoreIntegrationTest

python3 -m pytest \
  ai-engine/tests/test_story_context_analysis_generation_service.py \
  ai-engine/tests/test_story_context_response_quality.py \
  ai-engine/tests/test_story_context_analysis_wire_contract.py -q

./backend/mvnw -pl mcp-server -am test \
  -Dtest=StoryContextAnalysisToolTest -Dsurefire.failIfNoSpecifiedTests=false
```

Run broader backend and AI Engine tests if focused results justify it. Report
blocked commands exactly; do not claim unexecuted tests passed. No live provider
test is part of this plan.

## Risks and mitigations

- **Contract compatibility:** additive internal fields may still break strict
  schemas or consumers. Mitigate with P1 inventory and explicit versioning/
  compatibility tests before implementation.
- **Overclaiming from status labels:** `SUPPORTED` can be mistaken for an
  authoritative Core verdict. Mitigate with naming/documentation that makes
  the producer and epistemic limitation explicit; Core checks consistency,
  not truth.
- **Unnecessary decomposition:** requiring claim lists for every answer adds
  cost and noise. Keep support optional and focused on material compound or
  qualified conclusions.
- **False contradiction resolution:** a deterministic validator cannot decide
  which source is correct. Preserve both provenance records and require
  semantic qualification.
- **Oracle leakage:** fixtures can encode the implementation's assumptions.
  Keep an independent human-reviewed scenario set and report any overlap.
- **0209 acceptance ambiguity:** reuse its code/tests without changing its
  lifecycle or claiming acceptance; surface any defect as a separate human
  scope decision.
- **Historical status drift:** change only current-state documentation and
  preserve historical acceptance checkpoints and verdicts.

## ADR recommendation

**No new ADR is recommended for the scoped additive, non-persistent response
contract**, provided P1 confirms it preserves Core's deterministic authority,
AI Engine's probabilistic role, existing trust/promotion, and ADR-087 execution
semantics. Reconsider only before implementation if the design needs
incompatible contracts, semantic truth authority in Core, new persistence/
promotion, or changed governance/boundaries. Do not create an ADR solely to
record ordinary additive implementation detail.

## Exit report (after authorized implementation)

The implementation report must state changed files, tests actually run,
deterministic results, semantic evaluation status, unrun live evaluation,
compatibility outcome, Story 0209 lifecycle limitation, preserved historical
verdicts, ADR decision and any unresolved human choices. Human acceptance,
commit, push, merge, PR, deployment and lifecycle transitions remain separate
authorizations.
