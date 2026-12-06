# Story 0209 / Story 0285 Overlap Matrix

## Reconciliation basis

Pinned repository revision: `4904a20b92220ada5da98f720bf1dc0ffac4392e`.

Targeted sources: Story 0209's objective, scope and acceptance criteria;
implementation report; pinned Core/Python validators; replay fixtures and
focused test files; Story 0210's analysis/plan/report and acceptability
baseline; the 0209 references in Story 0220/0210; and the canonical DevLog
lifecycle lookup.

The 0209 repository artifacts describe `IMPLEMENTATION IN PROGRESS` and
human acceptance pending. Its implementation report records passing focused
Python tests, 44 backend tests, compilation and whitespace checks, while
explicitly leaving live-provider quality and qualitative faithfulness
`NOT_EVALUATED`. The DevLog record is `REGISTERED` without a target revision.
No separate acceptance report or human acceptance decision was found in the
targeted sources. The records are not equivalent: the lifecycle state is not
evidence of absent code, and implementation evidence is not acceptance.

Human decision D1 resolves the 0285 scope without resolving 0209's acceptance:
0209 is the reusable technical foundation; its lifecycle, documents, historical
outputs and verdicts remain unchanged. Stories 0210/0222 are reused only as
evaluation mechanisms and do not gain production authority.

## Capability matrix

| Capability / obligation | 0209 objective or AC | Evidence at pinned revision | Classification for 0285 | 0285 treatment |
|---|---|---|---|---|
| Objective-summary grounding metadata | Explicit grounding for objective summary; AC requires Core validation | Java/Python schemas and validators; fixture for missing summary grounding; implementation report records focused tests passed | **Existing and demonstrated** for the deterministic contract | Reuse unchanged; no duplicate grounding mechanism |
| Authorized-reference membership | Reject unknown/unauthorized summary and finding references | Core allow-list validation; unauthorized objective fixture; causal resolver tests reject unknown refs | **Existing and demonstrated** for membership/authorization | Reuse; ensure any new per-claim refs pass same Core-owned authorization |
| Classification/output-classification consistency | Validate summary classification and align output-classification entries | Java/Python validators and missing/duplicate classification fixtures; report records tests passed | **Existing and demonstrated** structurally | Reuse; do not interpret this as semantic correctness |
| Revision, provenance and digest preservation | Preserve existing revision/provenance/digest checks | Existing Core snapshot contracts and resolver tests; story 0209 report says preserved | **Existing and demonstrated** for identity/integrity contracts | Reuse unchanged; distinguish identity from entailment |
| Finding-level evidence | 0209 ensures finding evidence is present and evaluates insufficient finding evidence | Fixture removes evidence from a finding; provider-free evaluator reports deterministic grounding result | **Existing and demonstrated** for structural presence | Keep as default for simple findings; do not duplicate |
| Truncated-context behavior | Preserve abstention requirements; fixture deliberate truncation | Truncated objective fixture and existing budget/truncation paths | **Existing and demonstrated** for deterministic truncation constraints | Reuse, add only claim-level scenario interaction if needed |
| Response-quality dimensions | Architecture/decision understanding, history, constraints, temporal distinction, complementary evidence, semantic completeness | Replay evaluator and 0209 report list separate dimensions; provider-free fixtures run | **Existing but insufficiently demonstrated** semantically | Reuse historical deterministic dimensions; do not claim they prove claim entailment |
| Semantic faithfulness/relevance/sufficiency | 0209 explicitly warns structural validity does not prove correctness | Report explicitly says qualitative faithfulness and live provider quality are `NOT_EVALUATED` | **Existing evidence is insufficient**; capability not deterministically established | 0285's principal evaluation target; requires claim-level human semantic assessment, not Core rule |
| Multiple propositions in one conclusion | No general claim-level acceptance criterion | Findings can contain compound prose and one shared grounding list; no general claim-to-reference association | **Missing** as a general representation | Add optional claim entries only for material compound/qualified conclusions |
| Evidence specific to each proposition | Finding references apply to whole finding | General finding grounding is a shared list; causal `EvidenceAssertion` links one reference/locator to a causal assessment | **Missing** for ordinary claims; **partially implemented** in causal-only path | Add claim-specific mappings where useful; do not generalize causal fields/thresholds |
| Qualifications and limitations per proposition | General uncertainty/missing-information exists | Result supports `uncertainties` and `missingInformation`, but not a uniform claim-specific qualification | **Partially implemented** | Reuse existing uncertainty; attach concise qualification to a claim only where it materially bounds interpretation |
| Complementary evidence | 0209 fixture expects complementary evidence baseline | 0209 fixture establishes deterministic evaluation fixture is accepted by evaluator; does not map each proposition to each source | **Partially implemented** | Keep fixture and distinguish joint support from independent claim-specific support |
| Contradictory general evidence | 0209 includes insufficient/truncated tests, not general contradictions | Causal-only roles include `CONTRADICTORY_EVIDENCE`; Story 0210 baseline has contradiction metadata for acceptability | **Partially implemented**, not represented generally in response | Optional claim outcome may state contradiction; AI interprets, Core validates only structure/authorized evidence |
| Inference insufficiently established | Causal contract has `NOT_ESTABLISHED`; general response has uncertainty and abstention | Causal contract and follow-up status support explicit non-establishment; ordinary findings lack per-claim state | **Partially implemented** | Reuse uncertainty/partial answers; add claim-level `NOT_ESTABLISHED` only for material claim attribution |
| Simple answer without exhaustive decomposition | 0209 is finding/summary-oriented | Current structure works at summary/finding granularity | **Existing** | Keep claim-level detail optional; no mandatory atomization |
| Acceptability statuses | Not 0209's purpose | Story 0210's evaluation-only classifier and baseline already exist | **Out of 0285 scope** | Reuse; do not add another overall acceptability enum |
| Abstention/confidence evaluation | Not 0209's production contract goal | Story 0222 artifacts implement evaluation-only reports; acceptance/oracle status unresolved | **Out of 0285 scope**, related input | Do not duplicate or convert to production authority |
| Retrieval/delivery/investigation behavior | Not the claim-support gap | Stories 0282/0283/0284 and ADR-087 govern these capabilities | **Out of 0285 scope** | Regression-only; no ranking, S4, Query Understanding, delivery or time-budget changes |
| Human acceptance of Story 0209 | Not shown as complete | Story/report pending; DevLog `REGISTERED`; no targeted acceptance record | **Unresolved governance state** | Preserve lifecycle; human adjudication remains separate from 0285 |

## Determination

Story 0209 is a **reusable technical foundation**, not an empty or superseded
Story. Its deterministic structural controls and provider-free fixtures are
present and reported as passing. It is not canonically accepted based on the
evidence reviewed; its lifecycle must remain untouched. Its documented
qualitative limitation—semantic faithfulness is not demonstrated—is exactly
where 0285 should focus.

Therefore 0285 does not need to resume or reproduce the 0209 implementation
scope. It must explicitly reuse 0209's contract tests and replay inputs as
regressions. If implementation reveals a 0209 acceptance defect, report it for
human scope adjudication rather than silently broadening 0285 or changing 0209.

## Approved implementation constraints (D2–D8)

- `claimSupport` is optional per material claim, reuses the three existing
  classification values and the four accepted statuses, and carries
  AI-authored interpretations rather than Core truth verdicts. P1 selects its
  exact DTO placement.
- Core enforces D3 reference and qualification requirements, effective
  allow-list membership, provenance/scope/revision and Core-only admission of
  investigation evidence. An absent reference on `NOT_ESTABLISHED` means the
  authorized context does not establish support; it does not assert repository-
  wide absence.
- Coherence checks remain typed/structural. No textual heuristics, semantic
  truth validator or deterministic contradiction resolution is allowed.
- Claim detail is proportional: no exhaustive atomization, duplicate findings,
  or claim that Core can detect every complex response missing claimSupport.
- Evidence absence, partial/complementary support, contradiction,
  intent/implementation divergence and temporal/scope differences remain
  distinct.
- P1 must verify strict provider schemas and the full provider → Core callback
  → canonical result → MCP/REST consumer round-trip. Historical results remain
  readable and unmodified; no independent claim persistence is introduced.
- No new ADR is needed for this additive extension. Preserve ADR-006, ADR-063,
  ADR-066, ADR-067 and ADR-087 and revisit only on a substantive boundary
  change.

## Human boundary

This matrix reconciles repository evidence and lifecycle metadata; it does not
accept Story 0209, change its status, infer a human decision, or settle any
semantic-quality oracle.
