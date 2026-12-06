# Repository Analysis — Story 0285 Evidence-Grounded Response

## Scope and evidence boundary

- Baseline: `4904a20b92220ada5da98f720bf1dc0ffac4392e`, the requested integrated reference.
- This analysis is limited to the Story Context response contract, its Core and AI Engine validation, the relevant evaluation artifacts, Stories 0209/0210/0222/0265 and Stories 0282–0284, and the directly governing ADRs.
- The isolated worktree is clean at the pinned revision. No application code, runtime configuration, tests, provider, embedding, ingestion, index, budget, or lifecycle state was changed.
- No generative Story Agent or other provider was called. DevLog's read-only Story lookup/list capabilities were used only to check number availability and lifecycle records; they are not treated as architectural evidence.
- The project roadmap explicitly places Evidence-Grounded Response after 0284 and calls for reconciliation of 0209, 0210, 0222 and 0265. This analysis does not reopen their historical results.

## Story availability and overlap

- No `0285` Story directory exists at the pinned baseline, and the read-only DevLog lookup reports Story 285 not found.
- There is a substantial predecessor, Story 0209 — *DevLog Agent Response Quality and Evidence Grounding*. Its implementation report records code and provider-free tests for objective-summary grounding, output-classification consistency, truncated/insufficient cases and complementary evidence. The pinned source contains this implementation (commit `78231fba`).
- Story 0209's repository Story still says `IMPLEMENTATION IN PROGRESS` and its report says human acceptance is pending. The DevLog lifecycle record is only `REGISTERED` with no base or target commit. These states conflict; neither is silently promoted to the other.
- Story 0210's repository artifacts and code include an evaluation-only acceptability classifier and provider-free baseline (commit `9cd7db53`). Its report says implementation is ready for human acceptance; the DevLog lifecycle record is `REGISTERED`.
- Story 0222's implementation report records an evaluation-only abstention/confidence implementation ready for human review; its proposed oracles still require independent human review. The DevLog lifecycle record is `REGISTERED`; this is not evidence of human acceptance.
- Story 0265 is explicitly still awaiting functional acceptance; DevLog reports it `IN_PROGRESS`. It concerns canonical execution and reanalysis, not semantic claim support.
- **Human arbitration for this design:** treat 0209 provisionally as an existing technical foundation whose canonical acceptance remains unresolved. Its lifecycle remains unchanged. This allows 0285 to define the distinct semantic claim-support gap without implying 0209 is accepted, absent, obsolete or superseded. The detailed reconciliation is in `overlap-matrix.md`.

## Existing mechanisms and actual guarantees

| Concern | Exists at the pinned revision | Limit / distinction that remains |
|---|---|---|
| Response shape | `StoryContextAnalysisResult` contains an objective summary; architecture, decision, evidence, historical, constraint and impacted-component findings; uncertainties; missing information; confidence; provenance; output classification; causal claims and a specialized causal assessment. | It is a structured analysis, not a general list of atomic claims with a separate support verdict for each subclaim. |
| Fact vs. interpretation vs. recommendation | `GroundingMetadata.classification` distinguishes `FACTUAL_EXTRACTION`, `AI_INTERPRETATION` and `RECOMMENDATION`; `grounded` and `outputClassification` are required to agree. ADR-067 D6/D7 defines their intended semantics. | The label is model output. Core can validate the allowed value and consistency, not prove that the prose is in fact an extraction or a sound interpretation. |
| Relationship language | `relationType` distinguishes `EXPLICIT`, `TEMPORAL_PROXIMITY`, `POSSIBLE_RELEVANCE` and `INFERRED_HYPOTHESIS`. ADR-067 D8 explicitly prevents confidence from promoting one category into another. | This is relationship metadata, not a general evidential-support grade for every claim. |
| Reference validity and use authorization | Core creates the typed `story-context-grounding/v1` allow-list for the task. The result validator checks cited references against it; dynamic investigation evidence is admitted only from successful persisted Core actions with matching project, revision, identity, provenance and citable evidence. | A reference can be syntactically valid yet fail authorization, scope, revision, provenance, relevance or sufficiency. Passing the allow-list check proves only authorized identity, not that the cited content supports the statement. |
| Provenance and revision | Core owns the context snapshot, context/projection digests, source/revision scope and typed references. The AI response carries provenance metadata. Causal V2 assertions are resolved against the immutable task snapshot; Core binds the locator, content and digest. | General findings carry a list of references at finding level, not a uniform per-claim mapping to exact content/ranges. A digest or source locator proves identity/integrity of content, not semantic entailment. |
| Grounding and semantic support | Core and Python enforce non-empty support references for factual/interpretative output, validate reference authorization, required classification, output-classification coherence and some structural invariants. Python performs defensive validation and one permitted corrective attempt for retryable contract errors. | Neither validator proves that the referenced passage is relevant, sufficient, non-contradictory, or semantically entails each assertion. `grounded=true` plus an allowed reference is not a semantic truth certificate. |
| Confidence | The response uses ordinal `HIGH` / `MEDIUM` / `LOW`; the provider contract is strict. ADR-067 and Story 0222 say confidence is not evidence and cannot override grounding, revision, freshness, truncation or acceptability. | Confidence is not calibrated proof. Story 0222's evaluation-only work must be reconciled, not duplicated or converted into a new production authority. |
| `NOT_ESTABLISHED` and abstention | Causal responses have `NOT_ESTABLISHED` and a typed evidence basis/role contract. Follow-ups support `COMPLETED`, `NOT_ESTABLISHED`, `FAILED`, and `TIMED_OUT`; uncertainties and missing-information fields support qualified/partial explanations. Story 0284 keeps FINAL available after bounded investigation and tests non-causal co-presence as `NOT_ESTABLISHED`. | General non-causal findings do not have a dedicated per-claim `NOT_ESTABLISHED` classification/status. A partial response is possible through supported findings plus uncertainty/missing-information, but there is no universal claim-level outcome contract. |
| Contradictions | Causal evidence has `CONTRADICTORY_EVIDENCE`, which prevents affirmative causal classification. Story 0210's evaluation-only acceptability input includes contradiction metadata and fails closed on a contradiction. | General conflicting code/docs/ADR assertions have no equivalent first-class contradiction collection in the production result. Detection and resolution remain semantic/model responsibilities; deterministic Core can preserve and scope the evidence, not select the true interpretation. |
| Context limits | Core projection accounting, `ContextLossLedger`, truncation and omission diagnostics distinguish evidence stages and preserve existing limits. Story 0282/0283 distinguish selected, delivered and serialized evidence. ADR-087 constrains v3 logical operation time and does not change one-shot or historical v2 behavior. | Absence of a delivery-loss diagnostic does not establish semantic sufficiency. Evidence arrival or provider serialization does not prove model use or correct interpretation. |
| Partial answers | The response can include supported findings, uncertainties and missing information; the investigation path can finalize from evidence already obtained. The one-shot path remains available, and 0284 v3 permits a first-generation direct FINAL without an action. | There is no reason to force all-or-nothing abstention or to require another generation when the current output can state the supported part and qualify the remainder. |

### Causal validation boundary

Core verifies the Core-owned causal question, authorized references, snapshot binding, locator resolution, content digest and structural admissibility. It enforces ceilings such as requiring direct relationship statements for `EXPLICITLY_DOCUMENTED`, multiple distinct resolved assertions for `STRONGLY_SUPPORTED`, and non-affirmative evidence roles for `NOT_ESTABLISHED`. The roles are still semantic interpretations produced by the model: these checks constrain contradictions within the declared contract but cannot determine whether natural-language evidence actually establishes causation. This is consistent with ADR-067 and the Story 0284 non-causal negative control; it is not a generic semantic truth validator.

## Targeted findings for the proposed axis

1. **The main gap is not reference validation.** The system already has Core-authorized, revision-bound, provenance-carrying citations. The unresolved property is whether each material claim is actually supported by the referenced evidence, at the strength and scope asserted.
2. **Granularity is a real contract limitation.** Findings such as a decision's `context`, `choice` and `rationale` share one grounding list. A valid list cannot show which source supports which subclaim or whether different subclaims have different status. Causal V2 has a bounded locator-based assertion structure, but it is specialized and should not be generalized without evidence that reuse is inadequate.
3. **Intent and implementation are distinguishable only by evidence type and semantic comparison today.** An ADR/Story can ground an intended rule; source/tests can ground observed behavior. The result can express both as findings, but it has no generic typed divergence outcome. A claim must not report intended architecture as shipped behavior without implementation evidence.
4. **Contradiction and uncertainty are unevenly represented.** Causal output has explicit conflicting evidence roles. Other response categories can describe uncertainty/missing information, but have no general contradiction object or claim-level support state.
5. **Current schemas already encode useful distinctions.** Before adding a type, enum or persistence model, test whether smaller/atomic findings plus existing grounding, uncertainty, missing-information, provenance and output-classification fields suffice. If claim-to-evidence mapping is required for reliable audit or later memory reuse, the design must justify the smallest additive representation and its compatibility/versioning separately.
6. **No deterministic semantic guarantee is available from Core alone.** Core can guarantee permissions, provenance, revision, identity, structural shape, contract consistency, reference membership, budget/time boundaries and callback acceptance. Relevance, entailment, synthesis quality, correct distinction of intent versus behavior, and whether a contradiction is resolved correctly remain semantic evaluation questions.

## Reuse and scope boundaries

- Reuse Story 0282's passage integrity and delivery evidence; do not redefine selection or passage delivery. Its AC-9 remains `PARTIALLY_DEMONSTRATED`.
- Reuse Story 0283's independent discovery and loss accounting; do not alter ranking, S4, Query Understanding or retrieval scope. Story 0283's provider-free report explicitly does not claim semantic model quality.
- Reuse Story 0284's authorized investigation, direct-final path, bounded actions, finalization and temporal envelope. Do not require investigation when the initial response is sufficient. Do not raise limits, add a generation, change timeout/retry behavior, or change historical protocols.
- Preserve Story 0280's `INCONCLUSIVE` verdict and historical denominator/oracle limitations. Its questions can be regression inputs, not the only oracles for the new axis.
- No change to ADR indexing, embedding, ingestion, runtime activation, persistence promotion, trust tier, S4, Query Understanding or budgets is implied.

## Evaluation evidence and limitations

- Story 0209's implementation report supports deterministic checks for missing/unauthorized grounding, output-classification mismatch, truncation, insufficient finding evidence and complementary evidence. It explicitly leaves live provider quality and qualitative faithfulness `NOT_EVALUATED`.
- Story 0210 already implements the evaluation-only acceptability classifier (`ACCEPTABLE`, `BOUNDED`, `INSUFFICIENT`, `STALE_OR_UNKNOWN`, `FAILED`, `NOT_EVALUATED`) and a provider-free baseline for coverage, contradiction, freshness, truncation and technical exclusion. Story 0285 must not recreate this overall acceptability classification.
- Story 0222's intended role is abstention correctness and ordinal confidence evaluation; no numeric confidence calibration or production prompt/contract changes are authorized by its existing scope.
- Story 0280 contains claim-level oracle concepts (required/critical claims, acceptable evidence, forbidden claims, qualification and abstention) and deliberately distinguishes accepted ADR intent from implementation proof. Its overall verdict remains `INCONCLUSIVE`; the material is historical evaluation input, not a passed quality baseline.
- Provider-free tests can demonstrate schema/contract behavior, authorization and revision integrity, structural claim/evidence associations if introduced, correct deterministic accounting, protection of budgets/permissions, and separation of technical failures from semantic denominators. They cannot demonstrate that a real model correctly interprets evidence.
- A real-model semantic evaluation would require a separately authorized run, pinned revision/model/configuration, independently reviewed claim-level oracles, blinded human scoring, explicit technical eligibility and no conflation of generation output with truth. No such run is authorized here.
- Future Product Value Validation is a separate stage: this Story cannot establish that DevLog improves engineering productivity, reduces rediscovery, or is preferable to direct repository investigation.

## ADR and architecture assessment

**Preliminary recommendation: no new ADR is indicated if Story 0285 reuses the existing Core/AI boundary, adds no new authority or persistence semantics, and evolves only the response/evaluation contract within ADR-067 D4/D6/D7/D8 and ADR-066.** An ADR would be warranted if the design changes Core's authority from deterministic validation to a claimed semantic truth decision, changes trust/promotion or memory reuse under ADR-006/ADR-067 D5, adds a new persistent claim-memory model, or changes the one-shot/investigation/time-budget contract governed by ADR-087. Those changes are currently outside scope.

## Story 0284 / ADR-087 documentary reconciliation for the next integration

The pinned repository contains active-state wording that is now stale against the supplied completed lifecycle and the read-only DevLog completion record (target commit `4904a20b…`):

- `docs/stories/0284-targeted-agent-investigation/story.md` — top status and lifecycle paragraphs still say integration is in progress / `IN_PROGRESS` and cite the earlier reference revision.
- `docs/decisions/ADR-087.md` — Status paragraph still says integration is in progress.
- `docs/epics/agent-response-reliability/epic.md` — roadmap item 3 still describes 0284 as `IN_PROGRESS` and integration as ongoing.
- `docs/stories/0284-targeted-agent-investigation/acceptance-report.md` — its status preamble and closing lifecycle notes report `IN_PROGRESS` at the historical acceptance checkpoint. These are historical observations; do not rewrite test verdicts, evidence, or limitations. If needed, add a dated current lifecycle note rather than rewriting the recorded checkpoint.
- `repository-analysis.md` and `implementation-plan.md` in the 0284 directory also record the earlier lifecycle state as part of their historical workflow artifacts; leave their analysis and plan evidence unchanged.

The minimal next-integration reconciliation is therefore to update only the current-state statements in the 0284 Story, ADR-087 and Epic, and optionally add a dated lifecycle note to the acceptance report while preserving its historical evidence and limitations. Production activation remains a separate authorization and must not be implied by Story completion or ADR acceptance.

## Approved implementation direction (D1–D8)

- **D1:** Story 0209 is the reusable technical foundation; its canonical
  acceptance remains unresolved. Do not change its lifecycle, documents or
  verdicts. Reuse 0210/0222 evaluation mechanisms without production authority.
- **D2–D3:** implement optional `claimSupport` with existing
  `FACTUAL_EXTRACTION`, `AI_INTERPRETATION`, `RECOMMENDATION` classifications
  and `SUPPORTED`, `PARTIALLY_SUPPORTED`, `NOT_ESTABLISHED`, `CONTRADICTED`
  statuses. Core enforces status-specific authorized-reference and
  non-empty-qualification requirements, and existing scope/revision/provenance/
  snapshot/admitted-investigation rules. No-reference `NOT_ESTABLISHED` means
  unsupported by the authorized context, not absent throughout the repository.
- **D4–D6:** maintain response coherence with structural checks only; use no
  naive text/keyword validator and make no semantic truth claim. Preserve
  distinctions among absence, partial/complementary evidence, contradiction,
  intent/implementation differences and temporal/scope differences. Claim
  detail is proportional; no exhaustive atomization, duplicate findings or
  deterministic resolution.
- **D7:** P1 verifies provider strict schemas and the complete provider→Core
  callback→canonical result→MCP/REST round-trip. Historical results remain
  readable and unchanged; use normal result storage, with no new claim
  persistence or memory migration. A substantive incompatibility blocks for
  human arbitration.
- **D8:** no new ADR for the additive extension. Preserve ADR-006/063/066/067/
  087; reconsider only if a substantive architectural, trust, governance,
  compatibility, persistence/promotion or execution-guarantee change is
  necessary.

Detailed proposed scope, acceptance criteria, work packages, validation scenarios and ADR recommendation are in `story.md` and `implementation-plan.md`. The lifecycle reconciliation matrix is in `overlap-matrix.md`.

## Workflow boundary

The human approved the four design documents and authorized implementation.
Canonical DevLog registration and transition to `IN_PROGRESS` are required
before application code changes. A documented exemption covers only the
generative Story Agent preflight; use validated design documents, pinned
repository code and canonical non-generative DevLog lifecycle tools. No
application implementation may begin if canonical registration or the required
status transition fails. No provider call, configuration change, live
evaluation, commit, push, merge, PR, deployment or other Story lifecycle
transition is authorized.
