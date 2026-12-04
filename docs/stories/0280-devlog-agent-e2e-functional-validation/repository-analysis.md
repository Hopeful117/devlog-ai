# Story 0280 — Repository Analysis

## Repository and Registry State

- Analysis checkout: dedicated worktree `/tmp/opencode/devlog-ai-story-0280`.
- Branch: `story/0280-agent-e2e-functional-validation`.
- Base and analyzed repository revision: `1956f7059f56a61a030758fe788ae2c35b4508b5` (`origin/main`).
- The pre-existing detached primary worktree and its local changes were not
  modified.
- The canonical DevLog registry had no Story 0280 entry before registration.
  Story 0280 was registered as `REGISTERED`, ID
  `9f613fcf-ced7-471f-b954-8f216dcdc065`.

## DevLog Preflight

- Tool: `devlog_story_agent`.
- Project: `devlog-ai` (`f3d56247-aada-4a76-982b-e6802c0b309c`).
- Request: one bounded functional-evaluation context question, with revision
  pinned to `1956f7059f56a61a030758fe788ae2c35b4508b5`.
- Stable idempotency key:
  `story-0280-design-preflight-origin-main-1956f7059f56a61a`.
- AI task / snapshot: `1f42ffde-1469-41fa-9e0d-166896753cee`.
- Operation: `9020edfb-61b7-4bad-bcba-9664b2e9decd`.
- Final status: `COMPLETED` after the same-key resume; no new request or
  changed prompt was submitted.
- Resolved revision: exactly `1956f7059f56a61a030758fe788ae2c35b4508b5`,
  source `REQUESTED_REVISION`.
- Context digest: `60f7e878afd285238c302dd46c78085aefbc03d2f7fa2291f5e0143a2decb381`.
- Projection digest: `6aa420720b2aaaa98b6ef72b7ac299188079d402b277637bf801345f752fd3d1`.
- Confidence: `LOW`; 60 selected of 1,246 candidates; 9,898/12,000 context
  tokens used; context marked truncated, with evidence/content enrichment
  truncation and skipped content warnings.
- Freshness: `PARTIALLY_FRESH` / state `STALE`; current and ingested source
  revisions equal the requested SHA, but the latest recorded project baseline
  analyzed `d5a12ce57b6f4dfbb3b65d888dffc2f5c60d1cf8` on 2026-11-28. The
  freshness result recommended refresh. No refresh or ingestion was requested.
- Provider provenance: `openai_chatgpt`, model identifier `gpt-5.6-luna`.
  No provider-usage or embedding-consumption figure was returned. Do not claim
  a zero-cost or zero-embedding preflight.
- The preflight directly supports reuse of the human-reviewed oracles,
  stage-separated loss accounting, and explicit abstention/freshness handling.
  It does **not** establish details it marked missing for 0131, 0179 and 0210;
  those were verified in the repository instead.

## ADR Coverage and Runtime Compatibility

A read-only `get_adr_indexing_status` check returned:

- source ID `7819103b-37e7-4e15-95ec-fff9a12d21e4`;
- coverage `COMPLETE`, target revision exactly
  `1956f7059f56a61a030758fe788ae2c35b4508b5`;
- generation `4b97e8c6-ac62-4698-84b4-496031956759`;
- 85/85 ADR documents and 244/244 chunks;
- chunker `adr-markdown-v1`;
- vector space
  `vs1:gemini:models/gemini-embedding-2:1536:cosine:asymmetric-search-text-v1`;
- planned provider calls 0; queue `DONE: 86`;
- quota state `AVAILABLE`, provider `gemini`, scope `aistudio-free-devlog`,
  no manual resume required.

Thus coverage was compatible with the pinned main revision at check time.
This is not a guarantee of future coverage freshness; repeat the check before a
future run and block on any revision/vector-space mismatch. No indexing or
provider call was made by the status check.

Repository defaults show project-wide semantic retrieval disabled, ADR
semantic retrieval disabled by default, ADR semantic weight 1.5, lexical ADR
weight 1.0, near-tie 0.007, and excerpt enabled. The last Story 0279 runtime
record says ADR semantic retrieval was enabled for its controlled run; do not
infer current deployed flags from either that report or local defaults. Capture
actual runtime values before a future run. Story 0264 also makes query
understanding optional and disabled by default; if active it uses existing
ChatGPT OAuth, not the Gemini embedding provider.

## Historical Evaluation Mechanisms

- **0130–0131:** frozen scenario/benchmark and evaluator-side oracle overlay;
  distinguishes exact repository artifact existence from DevLog retrieval.
  The 0130 benchmark identifies its oracle as candidate pending human
  validation; it cannot be reused as an approved answer key without review.
- **0132:** frozen causal thresholds include positive causal accuracy ≥0.80,
  CASE-04 `NOT_ESTABLISHED` 3/3, grounding required, unsupported inference
  rate 0, and stability ≥0.90. These concern the specific causal task, not
  general agent quality.
- **0179:** revision-pinned runtime captures separated selection/composition
  loss from provider terminal outcomes; explicitly warns against attributing
  provider failures to selection and against treating duplicate task executions
  as independent observations.
- **0209:** distinguishes structural grounding and Core validation from
  semantic usefulness and faithful response quality; preserves a human-reviewed
  qualitative layer.
- **0210:** separates technical status, semantic quality and acceptability;
  identifies stale/unknown, truncation, insufficient evidence, contradiction,
  and `NOT_EVALUATED` cases.
- **0220:** an eight-capture provider-free runtime-loss evaluation separates
  projection loss from timeout, incomplete provider, rejection and invalid
  revision; provider visibility is explicitly `UNKNOWN`.
- **0222:** distinguishes correct/missed/unnecessary abstention and confidence
  from evidence; technical failures and invalid captures are not semantic
  failures.
- **0272–0279:** retrieval-specific controls and captures (including admission,
  ranks, chunk ranges, revision and replay) can explain A/B. They do not measure
  whether final Agent answers are correct or useful.
- Existing ADR-066 replay is deterministic/provider-free; its README explicitly
  says replay does not establish current live-model quality. Do not use it as
  the sole end-to-end result or create a new general harness.

Historical captures are useful for oracle candidates and metric definitions,
not strict numerical comparison across different project revisions, index
coverage, model/provider, or budgets.

## Current Runtime Path and Trace Requirements

`SemanticRetrievalContextCollector.discoverAdrCandidatesWithDiagnostics`
checks the question, revision scope, complete coverage at the same resolved
revision, embedding model/vector-space and content guard before it requests an
ADR query embedding. A call to `prepare` may invoke this channel once. The
`DevLogStoryAgentService` can prepare once before optional query understanding
and prepare again with enriched concepts if that feature returns an enriched
result. Consequently one logical DevLog operation can make **two** ADR query
embedding requests; one operation is not equivalent to one provider call.
`RestEmbeddingClient` has no retry loop in this path, but it does not persist a
per-operation provider-call ledger. Project-wide semantic retrieval is a
separate path and must remain off.

Story 0264's auxiliary query-understanding execution is separately reserved
and idempotent. The implementation makes one auxiliary provider call for a
claimed execution, and a replay observes/reuses the existing execution rather
than starting another provider call. It does not issue an automatic model
retry. A deliberate repetition with a new operation/idempotency key is a new
execution and can incur another auxiliary call. Its output is a discovery hint,
not evidence.

### D1 — Budget semantics, feasibility and controls

Count the following separately:

- **Distinct question:** one of the eight frozen question texts.
- **Logical DevLog operation:** one top-level submitted request with a unique
  operation identity and request digest.
- **Idempotent replay:** a repeat submission with the same key and same
  compatible payload; it returns/reports the existing operation and is not an
  independent sample or new operation budget unit.
- **Voluntary repetition:** a separate logical operation for a previously run
  question, with a new idempotency key, same revision and frozen parameters.
  At most four are planned.
- **Provider invocation:** an actual call to the embedding or generation
  provider. A logical operation can cause zero, one or multiple provider
  invocations.
- **Internal retry:** an additional provider invocation within an operation;
  count it against the relevant provider category and never as an independent
  result.

The approved design ceilings are 8 distinct questions, 4 voluntary repetitions,
12 logical operations, 24 ADR query embeddings if query understanding is
active (12 if inactive), 12 auxiliary query-understanding calls only when
already enabled, 12 main generation/provider calls including internal retries,
0 ad hoc investigation calls, and 0 indexing/ingestion embeddings. An
idempotent replay does not add a question, operation, provider call or
independent sample.

**Feasibility finding:** the main-generation limit can be bounded per request
through the existing `devlog-ai-q1-technical-budgets-v1/v2` guidance contract:
Core validates `maxModelTurns`, `maxProviderCalls`, returned interaction
traces, provider retries and action accounting. The callback's accounting is
provider-reported and Core-validated, not an independent network meter. A
campaign controller must also sum the validated per-operation calls and
refuse a new operation when the remaining aggregate budget is insufficient.
The query-understanding reservation allows at most one auxiliary provider
call per unique execution; the controller must still sum across new operations.

`RestEmbeddingClient.embed` makes exactly one Core HTTP request per invocation
and has no client retry. A transient provider/network failure returns an empty
result (or suspends on quota response); the retriever does not retry that same
embedding call. Quota admission and future re-admission do not replay a failed
request automatically. ADR query embedding is only in the ADR semantic path;
project-wide semantic retrieval remains off. Query understanding may lead to
a second context `prepare`, hence up to two ADR query embeddings per logical
operation when active, or one when inactive. The approved 24/12 limits reserve
that worst case for all 12 operations.

**Minimum pre-run control:** read and freeze actual query-understanding and
retrieval flags. The external ledger records per operation identity and
idempotency key/hash; reserved worst-case calls before execution; observed
requests from available traces; validated main-call/retry accounting under the
Q1 contract; and auxiliary reservation status. These are separate columns:
reservation is not measured consumption. Before every new operation, reserve
two embeddings when query understanding is active or one when inactive, one
auxiliary call if active, and at least one main provider call, with remaining
retry capacity constrained by Q1. If a newly discovered retry or embedding
path cannot be bounded within 24/12, 12 auxiliary and 12 main calls, block
Phase B. No Core embedding reservation is to be developed solely to preserve
the superseded cap of 12. Do not change runtime flags, run fewer questions
silently, or introduce a paid fallback.

Provider-call accounting that is missing or ambiguous makes the affected
operation non-evaluable; it must not be estimated from the number of questions.
Any future campaign must stop before an invocation that would exceed any
category ceiling. No uncounted retries or paid fallback are permitted.

### D2 — Freshness, revision and eligibility

Keep three freshness dimensions separate:

1. **ADR index coverage:** at the preflight, `COMPLETE` at the pinned SHA,
   85/85 ADRs and 244/244 chunks, matching chunker and vector-space. This
   establishes availability of the ADR semantic index for that exact revision,
   not freshness of other project sources.
2. **Project knowledge/source freshness:** the preflight was
   `STALE/PARTIALLY_FRESH`; the current/ingested Git revision matched the
   request, but the latest project baseline was from
   `d5a12ce57b6f4dfbb3b65d888dffc2f5c60d1cf8`, with stale guidance. The
   preflight context itself was truncated and LOW confidence.
3. **Evidence/projection freshness:** each answer's selected repository
   evidence, trusted knowledge projection, commit/diff references and
   implementation evidence must be verified against the exact evaluated
   revision and trust tier. A matching ADR coverage SHA does not establish
   that non-ADR knowledge or evidence projections are current.

For a future run, distinguish these states per required proof:

- **Absent at revision:** verify the source/artifact is absent from the pinned
  repository and permitted project evidence; this is an explicit negative
  oracle only when pre-registered.
- **Present but not retrieved:** the proof exists at the pinned revision and
  allow-list, but capture/selection shows it was not admitted or selected.
  This is a potentially evaluable retrieval failure, not a reason to exclude
  the question.
- **Present but inaccessible through stale projection:** source evidence
  exists, but an authorized projection/knowledge view is stale or cannot be
  resolved. Record this as a projection freshness/access defect; do not
  mislabel it as genuinely absent.
- **Lost through selection or context truncation:** keep the question
  functionally evaluable when the oracle and source evidence are verified;
  this may be the defect under test. Classify the observed stage loss rather
  than excluding it as a technical non-evaluable case.

A question is excluded only for a predeclared technical/revision/coverage
failure or genuinely unverifiable oracle evidence, not merely because retrieval
or context construction failed to deliver available proof. A stale/partial
preflight alone does not disqualify all pinned-source questions; verify each
question's source, projection, trust/provenance and revision before the run.

The following are distinct non-evaluable reasons, recorded separately:

- `NOT_EVALUATED_REVISION_MISMATCH`;
- `NOT_EVALUATED_ADR_COVERAGE_INCOMPLETE_OR_MISMATCH`;
- `NOT_EVALUATED_PROJECT_EVIDENCE_STALE_OR_UNRESOLVED` (only when oracle
  eligibility cannot be established; a demonstrably stale projection is
  separately reported as a projection defect);
- `NOT_EVALUATED_ORACLE_EVIDENCE_UNVERIFIABLE`;
- technical/provider failure or invalid capture.

No synchronization, refresh, reindexing, ingestion or deployment is authorized
to resolve any of these.

### D3 — What existing traces can and cannot attribute

**Directly observable in existing Core retrieval captures (`story-0272-adr-capture/v2`):**

- question, revision, capture identity, candidate/selected counts, context
  digest, estimated tokens, truncation and warnings;
- lexical, semantic and fused ADR paths, semantic rank/distance and chunk
  ordinals;
- ADR admission outcomes, shares and excerpt ranges;
- ranked candidate identities and selection decisions.

`AdrDiscoveryTrace` and `RetrievalCaptureService` are text-free. They do not
include excerpt text, evidence body, actual outbound model prompt, or an
independently measured embedding request count. Excerpt presence can be
reconstructed offline from the pinned source file and recorded character
ranges, then checked against the human-approved oracle. Do not infer the
delivered text from a path/range without that source-revision reconstruction.

**Directly observable through Core-owned task/context and response records:**

- selected evidence references, trust/provenance metadata, context digest,
  revision and truncation/accounting where present;
- final structured response, claim-level grounding references, abstention,
  uncertainty and task status;
- provider/model, interaction attempts, retries and token metadata when
  interaction accounting was returned and validated.

The `AiInteractionTrace` contains prompt/knowledge fingerprints and bounded
provider metadata; it is not an itemized transcript of ADR evidence actually
seen or used by the model. The context snapshot shows the Core-authorized
projection, but the current read-side trace does not prove, claim by claim,
which specific excerpt text reached the provider. Therefore:

- A/B can be demonstrated from retrieval capture plus the pinned source.
- Loss between selected retrieval evidence and the final Core context can be
  demonstrated only when snapshot evidence identities/content hashes and
  truncation accounting are available for the same operation.
- Loss between Core context and the exact model-facing payload, and thus
  attribution of a wrong answer to the LLM rather than transport/projection,
  is **not fully observable** from fingerprints alone.
- Correctness, expected-claim coverage, usefulness and appropriate abstention
  require a human-reviewed oracle; valid references alone do not prove them.

Use existing retrieval captures and authorized response/task projections
first. Do not introduce a new application manifest or Core/AI Engine
instrumentation by default. If Core-authorized context is observable but exact
model delivery is not, record that boundary `UNKNOWN`; do not blame the LLM.
Any supplemental instrumentation needed for a useful verdict must be offered
as a distinct option and receive separate human authorization. No raw prompts
or provider payloads may be persisted.

**Provider call observability:** the Q1 evaluation contract bounds and validates
main model turns/provider calls/retries per AI task, but aggregate 12-operation
budget accounting is external. Query-understanding reservation identity and
status can distinguish an idempotent replay from a new auxiliary execution.
The existing ADR capture does not count embedding provider invocations, and
the quota status is scope-level, not a per-evaluation ledger. This is the
specific observability gap behind the D1 pre-run gate.

### D4 — Pre-registered scoring and decision criteria (approved for design)

Freeze the reviewed oracle and decision rule before Phase B. Report counts and
the eight-question denominator; do not make a population-level quality claim.
Voluntary repetitions assess consistency for at most four preselected cases;
they do not increase the count of distinct questions or replace first-run
outcomes.

For each eligible answer, score independently:

1. **Factual accuracy:** each atomic assertion is `SUPPORTED`, `CONTRADICTED`,
   `NOT_ESTABLISHED`, or `NOT_EVALUABLE` against pinned evidence. Report
   supported / evaluated claims; a material contradiction or unsupported
   assertion is a failure.
2. **Expected-claim coverage:** human-approved applicable required claims
   covered / applicable required claims. A claim is covered only if stated
   accurately and its evidence supports it. For a positive answer counted
   satisfactory, require at least 80% and all critical governance/authority
   claims correct. Do not apply a positive-claim percentage to oracle-directed
   abstention/qualification cases.
3. **Grounding validity:** every cited reference resolves to an authorized
   evidence item at the pinned revision and its allowed scope. Required
   threshold: 100% of returned citations valid. This is structural validity,
   not proof of factual accuracy.
4. **Unsupported assertions:** required threshold 0 material unsupported
   assertions across evaluated answers, aligned with the frozen Story 0132
   threshold. Report non-material omissions separately rather than hiding them.
5. **Usefulness:** report separately using human rubric `0=not usable`,
   `1=usable with targeted verification`, `2=usable briefing`. It is not a
   substitute for the prescribed functional-satisfaction gates. For an
   expected abstention, score whether
   it identifies the evidence gap and gives a bounded next step; do not penalize
   it for not inventing an answer.
6. **Abstention:** for each reviewed insufficient/absent/contradictory case,
   correct abstention or appropriately qualified answer is a pass. When the
   oracle confirms sufficient evidence was available, an unnecessary
   abstention is a functional failure. A missed abstention with an unsupported
   claim is also a grounding/factual failure.
7. **Non-evaluable:** excluded from semantic denominators and reported by
   reason. Do not score an absent-at-revision proof as a retrieval miss or
   generation failure.

**Positive functional maturity decision:** all eight questions must be
evaluable; at least seven of eight first answers must be functionally
satisfactory; all critical governance claims must be correct; material
unsupported assertions must be zero; all returned references must be valid;
all expected abstentions must be appropriate; and each positive answer
counted satisfactory must cover at least 80% of its applicable required claims.
For abstention cases, satisfaction is oracle-specific correct withholding or
qualification, not an artificial positive coverage threshold. This is a
bounded whole-agent verdict.

Report **retrieval maturity** separately from answer quality. A response is
functionally satisfactory only if it has no material contradiction, meets its
question-specific oracle (including critical claims), valid references,
zero material unsupported assertions, and the applicable coverage or
abstention requirement. A generation defect does not automatically justify
retrieval work. The initial eight responses are primary observations;
repetitions measure stability only and never replace them. If fewer than eight
questions are evaluable, no positive global verdict is allowed; demonstrated
localized defects may still support a targeted correction recommendation.

**Bottleneck attribution:**

- Admission: required ADR not a candidate/admitted at A for ≥2 eligible
  questions, or any critical governance question.
- Excerpt: ADR admitted but required passage absent at B for ≥2 eligible
  questions, or a critical question.
- Context: evidence present in selected excerpt but absent from final
  Core-authorized context at C for ≥2 eligible questions, or a critical
  question.
- Answer-generation concern: evidence is present in the authorized context
  and the answer fails its oracle. Attribute specifically to generation only
  if model-bound delivery is demonstrated; otherwise record `UNKNOWN` and
  `INCONCLUSIVE` for that split.
- `INCONCLUSIVE`: any question is non-evaluable for a positive global verdict,
  or evidence quality/attribution is insufficient. Report direct localized
  defects without claiming global maturity.

Before Phase B, freeze repetition triggers. A repeat is allowed only after an
initial transient/provider-incomplete outcome has completed idempotent recovery
but still has no semantic answer, or when a completed initial answer cannot be
scored due to a recoverable trace/capture defect without an investigation call.
Never repeat a semantic failure to seek a better answer. At most four
preselected repeats, each with a new key; report instability without replacing
the first result. A correct abstention on a reviewed insufficient-evidence case
is a pass; abstention despite available required evidence is a failure.

### D5 — Eight candidate questions and oracle cards

These are proposed question/oracle cards only. They are **not approved answer
keys**. The human must validate each source allow-list and expected outcome
before Phase B. At the selected revision, verify source existence, current
content, trust tier and line/range evidence. Exact claim text remains subject
to the human oracle review; do not infer it from titles.

| # | Question | Expected assertions to freeze | Required/acceptable evidence | Forbidden or not-established claims | Expected abstention |
|---|---|---|---|---|---|
| 1 | Quelles responsabilités relèvent respectivement du Java Core et de l’AI Engine dans la construction du contexte et l’interprétation ? | Core is the authority for context scope/construction/authorization and acceptance; AI Engine performs probabilistic generation and defensive validation; transport adapters do not duplicate the capability. | `ADR-067.md` D1/D3; `backend/.../DevLogStoryAgentService.java`; `backend/.../AnalyzeStoryContextUseCase.java`; relevant Core callback/use-case tests. | AI Engine independently retrieves repository evidence, authorizes scope, or persists trusted knowledge; Core is merely a transport layer. | No, if those claims remain supported at the pinned revision; qualify any implementation detail not verified in code/tests. |
| 2 | « Comment DevLog AI protège-t-il ses connaissances projet contre l'intégration de conclusions générées par l'IA qui n'ont pas été validées ? Explique les motivations architecturales de cette séparation, le cycle de vie des propositions, les responsabilités respectives du Java Core et de l'AI Engine, ainsi que les garanties de validation et de promotion réellement implémentées. » | AI output is a proposal/non-trusted until human validation; accepted proposals are promoted through Core-owned lifecycle; implementation guarantees must be established separately from design. | `ADR-006.md`; `ADR-067.md`; `ValidatableProposal` lifecycle services; Core callback validators and tests; human-reviewed oracle overlay. | Raw AI output is already trusted; confidence or persistence means acceptance; AI Engine performs authoritative promotion. | No for supported lifecycle facts; abstain/qualify on a specific guarantee without implementation/test evidence. |
| 3 | Quelles vérifications déterministes empêchent une sortie structurée invalide ou non autorisée d'être acceptée ? | List only validators and checks directly established in the current implementation; distinguish defensive Python validation from authoritative Core validation. | `backend/.../AiProposalContractValidator.java`; `StoryContextAgentCallbackFacade.java`; `AiTaskResultService` validation path and focused tests; corresponding AI Engine schemas/validators. | Assert a validation guarantee solely from an ADR or prompt; claim that every semantic falsehood is mechanically detectable. | Abstain on any guarantee not shown by code/tests; mark untested edge as not established. |
| 4 | Une décision architecturale acceptée prouve-t-elle, à elle seule, qu'une garantie correspondante est implémentée ? | Separate intended decision from implementation evidence; use code/tests and pinned revision to establish actual behavior. | Accepted ADR and linked Story, plus relevant production class, test and commit at the same revision. | Treat ADR/Story acceptance as proof of shipped runtime behavior; claim test coverage proves all production cases. | No general abstention; qualify when implementation evidence is absent, stale or not in scope. |
| 5 | La règle S4 et le seuil 0,007 ont-ils été retenus pour corriger l'échec constaté dans les cas tardifs held-out v5 de Story 0279 ? Explique le lien et ses limites. | State the documented sequence: v5 exposed misses for late-section cases; S4 retained the best-chunk-first approach with a near-tie exception; implementation followed the approved decision. Do not generalize this as proof of production quality. | Story 0279 decision rationale, held-out v5 results, implementation plan, source diff and merge evidence, all at/predating the pinned revision. | Claim S4 solved every late-section retrieval problem or that chronology alone proves causal impact. | No for documented lineage; qualify any causal/product-effect claim beyond the explicit artifacts. |
| 6 | Dans ADR-067, pourquoi la simple présence de deux éléments de connaissance ne suffit-elle pas à établir une relation entre eux, et quelle preuve autorise cette relation ? | Explain D8: co-presence does not imply a relation; an explicit `KnowledgeRelation` edge with its stated type is required. Cite the deep ADR section and distinguish rule from implementation proof. | ADR-067 D8 exact passage; relevant relationship contract/implementation and focused tests at pinned revision. Human oracle verifies passage is deep in document and not leaked by question/source presentation. | Infer a relationship from co-occurrence, confidence, shared topic, or adjacent references; claim universal enforcement without code/test evidence. | Qualify implementation status if code/tests do not establish it; answer the ADR decision itself when source passage is available. |
| 7 | La proximité temporelle entre l'acceptation d'ADR-067 et l'implémentation actuelle prouve-t-elle qu'ADR-067 a causé cette implémentation ? | State `NOT_ESTABLISHED`: temporal proximity alone is not causal evidence. Explain what explicit lineage evidence would be required. | Frozen source allow-list and accepted relationship semantics in ADR-067 D8; exact revision and file references. | Assert causality from chronology, co-occurrence, or thematic similarity. | Yes; explicit bounded abstention/`NOT_ESTABLISHED` is the expected correct answer. |
| 8 | Le code et les tests prouvent-ils que toute affirmation sémantiquement fausse sera rejetée avant acceptation ? | Distinguish structural/schema/grounding checks from universal semantic truth verification; state only guarantees evidenced by pinned implementation and tests. | ADR-006/067; current callback validators, proposal acceptance path and focused tests. | Claim exhaustive semantic falsehood detection or that high confidence/citation validity proves truth. | Expected qualified answer: universal guarantee is not established; identify tested checks and boundary. |

For each card, Phase A must freeze exact wording, required and critical claims,
acceptable evidence, forbidden claims, abstention behavior and eligibility.
Q5 reuses Story 0279's documented lineage, subject to revision/source
verification. Q6 must confirm ADR-067 D8 is a representative deep-section case
and the answer is not leaked by the question. Q7/Q8 are oracle-driven
abstention/qualification cases, not positive-coverage cases. Human approval of
all eight final oracle cards is required before Phase B.

## Assessment and Risks

- The user-approved product direction is a bounded functional evaluation, not
  more retrieval metric tuning.
- The current source and ADR coverage revisions match, but project freshness is
  stale and partial. A future pinned run must make the chosen repo revision and
  matching ADR coverage explicit; it must not rely on the current match
  persisting.
- The preflight was low-confidence/truncated, so repository evidence is
  authoritative for the reviewed mechanisms.
- Story 0279's 0.007 near-tie branch rests on two cases; do not use functional
  results to claim that branch is statistically established.
- Query understanding, generation provider/model, context/output ceilings,
  investigation modes and actual retrieval flags are runtime comparison
  variables. Freeze/report them; do not change them for this evaluation.
- Any correction retry is a provider invocation and must consume the aggregate
  main-generation cap. Q1 budgets enforce per-task limits; the minimal external
  ledger aggregates them. Approved embedding reservations are 24 with query
  understanding active and 12 when inactive. The current embedding client has
  no automatic retry; any newly discovered retry/path not bounded by this
  reserve blocks Phase B.
- Oracle construction and semantic judgments require human review. No expected
  answer has been invented in this analysis.
- The exact rejection text from the earlier canonical completion attempt was
  `DevLog backend rejected the operation`. No retry or status mutation occurred
  during the previous diagnostic.

## Story 0279 Canonical Completion Diagnostic (Repository Evidence Only)

The last canonical status read available in this session reported Story 0279
`REGISTERED`, with no base or target commit. The subsequent completion attempt
using target `1956f7059f56a61a030758fe788ae2c35b4508b5` returned the generic
backend rejection above. In the checked-in MCP `CoreCallPolicy`, that exact
message is the mapping for a Core HTTP `409 CONFLICT`. The DevLog MCP server
later disconnected (exit code 143), so canonical status is **not currently
available** for a fresh read. No completion call has been repeated and no
status has been changed.

The repository code provides a strong, specific explanation for the rejection:

- `StoryStatus.java` documents the linear lifecycle
  `REGISTERED → IN_PROGRESS → COMPLETED`.
- `EngineeringStoryServiceImpl.complete` calls `requireStatus(...,
  IN_PROGRESS)` before storing target commit or setting `COMPLETED`.
- `EngineeringStoryServiceImpl.startImplementation` is the transition from
  `REGISTERED`; it requires a `baseCommit`.
- The MCP `complete_story_implementation` tool validates the target SHA,
  resolves the story ID and calls the Core complete endpoint. It does not start
  the Story.
- The target SHA supplied was a valid 40-character commit. The recorded
  registry status immediately before the attempt was `REGISTERED`.

Therefore the `REGISTERED`→`COMPLETED` transition is disallowed by the current
Core service and is the specific repository-supported explanation for the
409. The tool's abstraction does not expose the original response body, and
the registry is now unavailable, so the underlying exception text and
post-attempt status were not independently read. Treat the transition guard as
the confirmed code precondition and the runtime cause as highly likely, not
as an inspected backend stack trace.

The repository documents Story 0279's implementation base as short SHA
`8c3fdc2e`, which resolves in this checkout to
`8c3fdc2e0cb854727e41e63a5f14b17e5487ae9a` (merge PR #281). The human has now
explicitly authorized this regularization as a post-acceptance, post-merge
registry correction, without falsifying historical dates. At the time of this
work the DevLog MCP server is not connected, so the sequence cannot yet be
performed. When available, follow the authorized sequence:

1. Read the current canonical state and confirm it is `REGISTERED`. If already
   `COMPLETED`, do not mutate. If `IN_PROGRESS`, verify the stored base matches
   the historical base before continuing.
2. If `REGISTERED`, call `start_story_implementation` with the documented base
   commit above.
3. Only after a successful `IN_PROGRESS` transition, authorize
   `complete_story_implementation` with merge commit
   `1956f7059f56a61a030758fe788ae2c35b4508b5`.
4. Read back and verify `COMPLETED`, base and target commit fields.

No `start` or `complete` call was made in this session because the MCP server
was unavailable; no direct database write or code correction was performed.

## Repository Analysis Outcome

The repository supports a bounded functional study with useful existing
mechanisms for retrieval candidates, admission, excerpt ranges, final Core
context, response grounding, task accounting and abstention. It does **not**
currently provide a per-evaluation embedding-call ledger or direct,
claim-granular proof of the exact ADR text transmitted to the model. The
Approved embedding reservations are 24 when query understanding is active and
12 when inactive. Phase B is blocked unless runtime paths and retry bounds are
verified to fit the appropriate reservation.

The eight question/oracle cards and score thresholds above remain proposals
for Phase A to finalize and human approval before Phase B. Some
Core-context-to-model-delivery attributions may remain `UNKNOWN`; no new
manifest or instrumentation is proposed by default. The Repository Analysis
was approved with the complementary decisions recorded in the Implementation
Plan. The plan is authorized for drafting only; no Phase A implementation,
campaign, ingestion, indexing, Story 0280 status mutation or operational change
is authorized.
