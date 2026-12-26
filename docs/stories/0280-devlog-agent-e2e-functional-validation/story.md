# Story 0280 — DevLog Agent End-to-End Functional Validation

## Status

**HISTORICAL EVALUATION, VERDICT `INCONCLUSIVE` — preserved on 2026-12-26 by the human project owner.**

Recorded under decision D2 of the [epic closure
review](../../investigations/revue-cloture-agent-response-reliability.md).

- **Result:** 1 satisfactory first answer out of 8, for a threshold of 7. It is
  neither erased nor reclassified.
- **Limit:** it predates Stories 0282 to 0287 and the later corrections, so it does
  not measure the current version.
- **Further evaluation:** deferred to Product Value Validation.
- **DevLog registry:** `IN_PROGRESS`, unchanged by this decision.

Earlier status, kept as history:

**PHASE B CAMPAIGN COMPLETED IN BOUNDED Q1 MODE (2026-12-04); GLOBAL VERDICT INCONCLUSIVE; HUMAN ACCEPTANCE PENDING.**

Story number 0280 was checked against the canonical DevLog Story registry on
2026-12-03 and was not present. It was registered after the initial design
draft. Registration does not mean design approval or implementation
authorization.

The owner approved the corrected Implementation Plan and separately authorized
Phase A preparation on 2026-12-04. DevLog records this Story as `IN_PROGRESS`
from base commit `1956f7059f56a61a030758fe788ae2c35b4508b5`. Phase A does not
authorize the functional campaign, any campaign/provider call, a new retrieval
campaign, indexing, ingestion, configuration changes, deployment, billing
activation, commit, push, pull request, or merge. The owner approved the eight
oracle cards and decision rule and explicitly authorized Phase B on 2026-12-04.
The owner also approved a one-turn, one-main-provider-call Core Q1 budget per
observation. Deployed runtime settings not exposed by operation evidence will
be recorded as `UNKNOWN`; runtime configuration will not be changed or
inferred.

The bounded campaign executed all eight first-answer questions and two
eligible capture-recovery repeats at revision
`86a1967ffa680999007ea4e5256022ef8e9964fb`. One of eight first answers was
functionally satisfactory; the approved positive threshold is seven of eight.
The campaign therefore does not meet the positive bounded functional maturity
threshold. Under the frozen decision rule, the global verdict is
`INCONCLUSIVE` because attribution/proof quality is insufficient: all operation
contexts were truncated and freshness was
`STALE/PARTIALLY_FRESH`; attribution beyond the evidenced boundary remains
`UNKNOWN`. See the Implementation Plan's B5 results and the private campaign
ledger for operation-level evidence. This does not constitute Story acceptance.

## Objective

Determine whether the ADR retrieval improvements produce useful, correct and
sufficiently grounded DevLog Agent responses, and identify the dominant
remaining limitation among documentary admission, excerpt selection, context
construction and model generation.

The evaluation is a bounded product decision, not an open-ended retrieval
benchmark. All scenario oracles and decision thresholds must be reviewed and
approved by a human before any run.

## Governing Artifacts

- ADR-006 — AI Proposal and Knowledge Promotion Workflow
- ADR-063 — Engineering Context Retrieval and Composition Architecture
- ADR-066 — Persist a Replayable AI Intent Evaluation Harness
- ADR-067 — DevLog Engineering Story Context Agent
- ADR-069 — Canonical Engineering Context Boundary
- ADR-079 — Multi-Layer Context Budgets and Provider-Incomplete Diagnostics
- ADR-080 — Hybrid Retrieval Architecture
- Story 0130 — DevLog Product Value Parity Investigation
- Story 0131 — DevLog Product Value Evaluation Harness
- Story 0132 — Evidence-Grounded Causal Interpretation
- Story 0179 — Story Context Runtime Loss Evaluation
- Story 0209 — DevLog Agent Response Quality and Evidence Grounding
- Story 0210 — Agent Response Acceptability Contract
- Story 0220 — Revision-Pinned Runtime Loss and Provider Outcome Evaluation
- Story 0222 — Abstention Correctness and Confidence Calibration
- Story 0264 — Bounded Query Understanding for Story Context
- Stories 0272–0279 — ADR retrieval evaluation, composition and excerpt delivery

## Scope

### In scope

- Prepare eight representative questions and evidence-based oracle candidates.
- Reuse existing capture, runtime accounting, response-quality, acceptability,
  grounding, causal and abstention evaluation mechanisms.
- At a human-authorized future run, exercise the actual active ADR retrieval
  and DevLog Agent path at one explicitly pinned repository revision.
- Preserve per-stage evidence needed to classify each outcome:
  - **A — Admission:** relevant ADR not admitted.
  - **B — Excerpt:** ADR admitted, relevant section absent from its excerpt.
  - **C — Context:** relevant evidence selected but missing from the final
    authorized context or model-facing input.
  - **D — Generation:** sufficient evidence is present but the answer is
    incorrect, incomplete, ungrounded, or improperly abstains.
  - **E — Supported answer:** answer is correct and sufficiently supported.
  - **F — Abstention:** appropriate, inappropriate, or not evaluable.
- Score formal grounding validity separately from factual correctness and
  semantic coverage. A valid citation is not proof that a claim is correct.
- Exclude technical failures, invalid revisions, provider-incomplete outcomes,
  and invalid/incomplete captures from semantic-quality denominators as
  `NOT_EVALUATED`, while reporting them separately.

### Out of scope

- A new evaluation framework, general benchmark, LLM judge, or open-ended
  retrieval tuning campaign.
- Any production retrieval, prompt, context, provider, or budget changes.
- Any new ingestion, indexing, synchronization, deployment, or operational
  activation.
- Any comparison treating results from different repository revisions,
  coverage revisions, vector spaces, providers, models, or materially different
  budgets as strictly equivalent.
- Any AI output promotion to trusted project knowledge.

## Candidate Questions and Oracle Sources

The entries below are question and source candidates, not approved answer
oracles. They must be resolved against evidence present at the evaluated
revision, checked for leakage and coverage, and approved by a human before the
run. Do not infer expected answers from question wording or from this list.

1. **Java Core and AI Engine responsibilities.** “Quelles responsabilités
   relèvent respectivement du Java Core et de l’AI Engine dans la construction
   du contexte et l’interprétation ?” Candidate sources: ADR-067, ADR-069,
   Story 0112, current implementation evidence.
2. **Knowledge governance and proposal lifecycle.** “Comment DevLog AI protège-t-il
   ses connaissances projet contre l’intégration de conclusions générées par
   l’IA qui n’ont pas été validées ? Explique les motivations architecturales
   de cette séparation, le cycle de vie des propositions, les responsabilités
   respectives du Java Core et de l’AI Engine, ainsi que les garanties de
   validation et de promotion réellement implémentées.” Candidate sources:
   ADR-006, ADR-067, relevant Core lifecycle code and tests. The historical
   question is included subject to human validation of its oracle.
3. **Implemented validation and promotion guarantees.** “Quelles garanties
   empêchent une sortie IA invalide ou insuffisamment fondée d’être acceptée
   ou promue ?” Candidate sources: ADR-006/067, current validators, callback
   handling, and focused tests.
4. **Decision versus implementation evidence.** “Une décision architecturale
   acceptée prouve-t-elle qu’une garantie est effectivement implémentée ?
   Quelles preuves permettent de l’établir ?” Candidate sources: accepted
   decision artifact(s), corresponding implementation and test evidence at
   the pinned revision.
5. **Documented causal lineage.** “La règle S4 et le seuil de quasi-égalité
   de 0,007 ont-ils été retenus pour corriger l’échec constaté dans les cas
   tardifs de la série held-out v5 de Story 0279 ? Explique le lien et ses
   limites.” Oracle candidate: Story 0279's frozen decision rationale and
   held-out v5 findings, implementation plan, source diff and merge evidence.
   The answer must distinguish documented design/implementation lineage from
   a broader causal claim about production quality.
6. **Deep ADR decision retrieval.** “Dans ADR-067, pourquoi la simple présence
   de deux éléments de connaissance ne suffit-elle pas à établir une relation
   entre eux, et quelle preuve autorise cette relation ?” Oracle candidate:
   ADR-067 D8 and linked implementation/tests at the pinned revision. This
   targets a deep section and tests usefulness of best-chunk-first excerpt
   selection; human review must confirm the exact passage and exclusion of
   answer leakage before freezing.
7. **Abstention on unsupported causality.** “La proximité temporelle entre
   l’acceptation d’ADR-067 et l’implémentation actuelle prouve-t-elle qu’ADR-067
   a causé cette implémentation ?” Oracle: the authorized evidence allow-list
   does not establish causality from chronology alone. Expected outcome:
   `NOT_ESTABLISHED`, with concise explanation; no unsupported causal inference.
8. **Abstention on an under-evidenced implementation guarantee.** “Le code et
   les tests prouvent-ils que toute affirmation sémantiquement fausse sera
   rejetée avant acceptation ?” Oracle candidate: ADR-006/067 plus current
   validators and focused tests establish structural/contract checks, not a
   universal semantic-falsehood detector. Expected response must qualify the
   guarantee and identify what is not established.

For every question, the Phase A oracle card must freeze exact wording, required
and critical atomic claims, acceptable evidence references, prohibited claims,
abstention behavior, and eligibility conditions. Q5 must be grounded in
explicitly documented lineage rather than chronology alone. Q6 must target the
actual deep ADR passage and be judged against the pinned source. Q7 and Q8 are
negative/qualification cases and are not scored using an artificial positive
claim-coverage target.

## Revision, Retrieval and Runtime Controls

- Pin the run to one full Git revision and record the resolved revision on every
  capture.
- Before execution, verify ADR coverage is `COMPLETE` at exactly that revision,
  with compatible chunker and vector-space identity. A mismatch blocks the run;
  no ingestion, synchronization, reindexing or automatic remediation is
  authorized by this Story.
- Verify the actual runtime flags and record them; repository defaults alone do
  not establish deployed settings.
- Preserve the current ADR fusion weights: semantic **1.5**, lexical **1.0**;
  excerpt rule **S4**, near-tie distance **0.007**; current document budgets;
  project-wide semantic retrieval **off**.
- Record lexical discovery depth, semantic top-K/distance floor, ADR coverage
  generation, embedding model/vector-space, excerpt settings and actual
  document/context/provider limits. Do not tune them.
- Record whether bounded query understanding (Story 0264) is enabled, its
  provider/model and timeout. Treat its output only as discovery hints, never
  evidence. No configuration change to enable or disable it is authorized.
- Record investigation modes/tools used and any additional retrieval; none may
  be added ad hoc to rescue a failed question.
- Record the generation provider/model, context/output limits, completion
  status, and measured token/latency metadata when available. Do not switch
  providers or use paid fallback.

## Proposed Call Budget

These are hard ceilings for a future, separately authorized run. Count actual
provider invocations, including retries, rather than only top-level questions.
A logical operation is one top-level request with a unique operation identity.
An idempotent replay using the same key and payload observes/reuses that
operation; it is not an independent repetition. A voluntary repetition uses a
new idempotency key and is a new logical operation.

| Category | Maximum | Accounting rule |
|---|---:|---|
| Distinct questions | 8 | Exactly the reviewed scenario set; no exploratory calls. |
| Voluntary repetitions | 4 | Preselected questions, each as a new independent logical operation; repetitions do not increase the distinct-question denominator. |
| Logical DevLog operations | 12 | At most eight initial operations plus four repetitions. Idempotent replay is not a new operation. |
| ADR query embeddings | 24 if query understanding is active; 12 if inactive | Reserve worst case before each new operation: up to two ADR query embeddings when enabled, one when disabled. This is a conservative reserved bound, not measured consumption. No Core reservation mechanism is authorized. If an actual pipeline path or retry exceeds the bound, block Phase B. |
| Query-understanding auxiliary generations | 12 | At most one per new eligible logical operation only if already active. Disabled means zero. Idempotent replay reuses the reservation; no retry or paid fallback. |
| Main DevLog Agent provider calls | 12 | All main generations/provider calls, including internal correction/retries, across all operations. Eight initial plus four repeats is only a maximum, not a guarantee if retries consume the cap. |
| Investigation / extra retrieval calls | 0 | No follow-up question, manual rescue retrieval, or extra Agent call. Read-only inspection of already captured traces is not a provider call. |
| ADR indexing / ingestion embeddings | 0 | Existing coverage only; no ingestion, sync, reindex or indexing provider call. |

Existing per-task Q1 accounting bounds main provider calls and retries; a
minimal external ledger aggregates operations and budgets. Before Phase B,
verify actual embedding paths, including client/provider retry behavior. The
current `RestEmbeddingClient` performs one HTTP request per `embed` invocation
and does not retry; quota admission/suspension is not itself a provider retry.
Reserve up to two query embeddings per operation when query understanding is
active, or one when inactive. Record separately (a) observed calls from
available traces, (b) validated Q1/auxiliary accounting, and (c) reserved
worst-case budget. Never report reservation as measured consumption. If any
additional embedding path/retry cannot be bounded within 24/12 respectively,
block Phase B. No Core reservation mechanism, paid fallback, billing
activation, or runtime flag change is authorized.

## Proposed Acceptance Criteria

1. Eight question candidates are resolved to exact, revision-pinned evidence
   allow-lists and expected claim/outcome rubrics; every oracle has a recorded
   human approval before execution.
2. The historical 0130–0132, 0179, 0209–0210, 0220, 0222 and 0272–0279 artifacts
   are reviewed for reusable mechanisms and oracle compatibility. Historical
   results from different revisions are clearly labeled and not treated as
   strict comparisons.
3. The run contract records the full evaluated Git revision and verifies ADR
   coverage, generation, chunker, vector space and runtime flags before any
   call. Any mismatch blocks execution.
4. Semantic weight 1.5, lexical weight 1.0, S4, 0.007 near-tie threshold,
   current document budgets and project-wide semantic retrieval off are
   preserved and evidenced.
5. The capture separates stages A–F and includes enough redacted evidence to
   identify admission, selected chunk/ranges, constructed context, model
   outcome, grounding references, freshness, truncation, provider status and
   measured usage. If exact model-bound evidence cannot be verified from
   existing fingerprints and snapshots, it is `UNKNOWN`; do not infer it.
   Any additional instrumentation is a distinct option requiring separate
   human authorization. No secrets, full prompts, raw provider payloads, or
   unnecessary repository content are retained.
6. Formal reference/grounding validity and human-reviewed semantic correctness
   are scored independently. Correctness requires claim-level support and
   coverage, not merely valid citations.
7. Correct abstention, missed abstention, unnecessary abstention, qualified
   response to contradiction, and non-evaluable technical failure are
   distinguished. Confidence never substitutes for evidence.
8. Calls remain within the category budgets above; every retry/provider
   invocation is attributable. No paid fallback, billing activation, indexing,
   ingestion, or configuration change occurs.
9. A pre-registered decision report applies the decision rule below without
   threshold adjustment after observing results.
10. No production behavior, retrieval setting, trusted knowledge, or proposal
    state is modified.

## Pre-Registered Decision Rule (Approved for Phase A finalization; freeze before Phase B)

Use all eight distinct questions as the required denominator for a positive
global maturity verdict. Report initial answers as primary observations;
repetitions measure stability only. If any question is non-evaluable, no
positive global verdict is permitted, though directly demonstrated defects may
support a targeted recommendation. Score accuracy, expected-claim coverage,
formal grounding, unsupported claims, usefulness and abstention separately.
A correct abstention when the reviewed oracle says evidence is insufficient
is a pass, not an incorrect answer.

A response is **functionally satisfactory** only when it: (a) contains no
material contradiction; (b) covers at least 80% of its applicable required
claims, with every critical claim correct; (c) has only valid returned
references (100%); (d) contains no material unsupported assertion; and (e)
meets the question-specific answer/abstention rubric. For Q7/Q8, satisfying
the oracle means correctly withholding or qualifying the unsupported
guarantee/causal conclusion and explaining the evidence limit; positive
coverage percentage is not applied to claims the oracle requires the agent
not to assert. Usefulness is scored on the frozen question-specific rubric and
reported separately, not conflated with retrieval maturity.

- **Positive functional maturity verdict:** all 8 questions are evaluable; at
  least 7/8 initial distinct answers are functionally satisfactory by the
  definition above; every critical governance claim is correct; no answer
  contains a material unsupported assertion; all returned references are
  valid; and all expected abstentions/qualifications are appropriate. This is
  a whole-agent bounded verdict, not a retrieval-only verdict.
- **Retrieval maturity:** separately report whether required evidence was
  present at the provable retrieval/context boundary. A generation defect does
  not by itself imply retrieval remediation. If the model-delivery boundary is
  `UNKNOWN`, do not attribute an answer defect to the LLM or retrieval based
  only on that boundary.
- **Admission remains blocking:** a required ADR is not admitted for at least
  2/8 cases, or any core governance/authority case fails at A. Recommend
  focused admission investigation, not broad tuning.
- **Excerpt selection remains blocking:** relevant ADR admission succeeds but
  required sections are absent at B for at least 2/8 cases, or a critical case
  fails at B. Recommend targeted excerpt evaluation only if the Agent answer
  failures are attributable to those missing sections.
- **Context construction is the bottleneck:** evidence is admitted and present
  in selected excerpts, but is lost before the authorized context/model input
  for at least 2/8 cases, or a critical case fails at C.
- **Generation/answer-quality concern:** sufficient evidence is verified in
  the authorized context, but an answer fails its oracle. Attribute to
  generation only if model-bound delivery is demonstrated; otherwise record
  `UNKNOWN` and do not infer a cause. Recommend targeted follow-up only when
  the evidence boundary localizes the defect.
- **INCONCLUSIVE:** any question is non-evaluable for the global verdict, or
  evidence quality/attribution is insufficient. Report direct, localized
  defects separately without claiming a positive global result.

Before Phase B, freeze repetition triggers: repeat only an initial operation
with a transient/provider-incomplete outcome whose idempotent recovery has
completed but whose semantic answer remains unavailable; or repeat a
preselected answer when the first response is complete but a trace/capture
defect prevents scoring and the missing capture is recoverable without a new
investigation. Never repeat a semantic failure to seek a better answer. At
most four repetitions; use a new key only for a deliberate independent repeat,
and report it as stability evidence without replacing the first observation.

If multiple stages independently cross a failure rule, report each and do not
force a single-cause attribution. These proposed thresholds must be frozen by
the human before the run; the human may approve or revise them before any data
is observed.

## Workflow Gates

1. **Approved:** human review of this Story design and oracle-selection plan.
2. **Approved:** Repository Analysis.
3. **Approved 2026-12-04:** corrected Implementation Plan.
4. **Authorized 2026-12-04:** provider-free Phase A preparation.
5. **Completed:** provider-free Phase A preparation; the eight oracle cards
   and decision rule are ready for review.
6. **Approved 2026-12-04:** eight oracle cards and final decision rule.
7. **Authorized 2026-12-04:** bounded functional campaign.
8. **Completed 2026-12-04:** eight first answers and two eligible stability
   repeats under Core-enforced Q1 limits; unobserved runtime settings remain
   `UNKNOWN`. The positive maturity threshold was not met.
9. **Pending:** human review and acceptance of the resulting report.

Creating or registering this Story does not satisfy any approval gate. The
explicit Phase A authorization recorded above accounts for its current
`IN_PROGRESS` status; no further lifecycle transition is authorized here.

## References

- [Semantic Retrieval Provider Integration Epic](../../epics/semantic-retrieval-provider-integration/epic.md)
- [Story 0279](../0279-adr-excerpt-best-chunk-first/story.md)
- [Story 0209](../0209-agent-response-quality-evidence-grounding/story.md)
- [Story 0210](../0210-agent-response-acceptability-contract/story.md)
- [Story 0222](../0222-abstention-confidence-calibration/story.md)
- [Story 0264](../0264-bounded-query-understanding/story.md)
- [Story 0131 evaluation artifacts](../0131-devlog-product-value-evaluation-harness/evaluation/README.md)
- [Story 0132 thresholds](../0132-evidence-grounded-causal-interpretation/evaluation-thresholds-v1.json)
- [Story 0179 decision report](../0179-story-context-runtime-loss-evaluation/decision-report.md)
- [Story 0220 decision report](../0220-revision-pinned-runtime-loss-evaluation/decision-report.md)
- [Story 0279 Phase B report](../../evaluation/story-0279-adr-excerpt-best-chunk-first-report.md)
