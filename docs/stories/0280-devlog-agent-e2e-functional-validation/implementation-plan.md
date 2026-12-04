# Story 0280 — Implementation Plan

## Status and Authorization Boundary

**PHASE A COMPLETE; BOUNDED PHASE B CAMPAIGN EXECUTED 2026-12-04; GLOBAL VERDICT INCONCLUSIVE; POSITIVE MATURITY NOT ESTABLISHED.**

The owner approved this corrected plan, explicitly authorized Phase A
preparation, approved the eight oracle cards and decision rule, and explicitly
authorized Phase B on 2026-12-04. DevLog Story 0280 is `IN_PROGRESS` from the
base commit below. For Phase B, the owner approved Core-enforced one-call/
one-turn-per-observation limits and recording unobservable deployed settings as
`UNKNOWN`; no runtime flag will be changed or inferred.

- Repository: `Hopeful117/devlog-ai`
- Base revision: `1956f7059f56a61a030758fe788ae2c35b4508b5`
- Branch: `story/0280-agent-e2e-functional-validation`
- Worktree: `/tmp/opencode/devlog-ai-story-0280`
- Story 0280: `9f613fcf-ced7-471f-b954-8f216dcdc065` (`IN_PROGRESS`)

No further Story lifecycle transition, ingestion, indexing, refresh,
reconfiguration, deployment, commit, push, PR or merge is authorized here.
The eight first-answer observations and two eligible capture-recovery repeats
were executed under the approved bounded controls. The campaign did not meet
the positive maturity threshold; see B5. No Story acceptance or Git
integration is implied.

## Purpose and Scope

Prepare and, only after the required gates, run one bounded functional
evaluation of DevLog Agent over eight daily-development questions at one pinned
repository revision. Reuse existing retrieval captures, Core-owned task/context
projections, Q1 provider accounting, response grounding and offline evaluation
assets. Preserve current retrieval settings. Identify evidence loss where it
is observable, but do not infer model delivery or cause where traces do not
establish it.

Out of scope: new general evaluation frameworks, LLM judges, retrieval tuning,
runtime changes, new Core/AI Engine instrumentation by default, raw prompt or
provider-payload persistence, and any trusted-knowledge promotion.

## Governing Decisions and Constraints

1. Eight distinct questions; at most four voluntary repetitions; twelve
   logical operations.
2. Reserve up to 24 ADR query embeddings per campaign when query understanding
   is active, or 12 when inactive. Reserve before every new operation.
   Reservation is a worst-case bound, not observed consumption.
3. Up to 12 auxiliary query-understanding calls if that feature is already
   active; up to 12 main generation/provider calls including retries.
   Zero ad hoc investigation calls and zero indexing/ingestion embeddings.
4. Reuse Q1 call-limiting contracts. Keep a minimal external ledger separating
   reserved bounds, observed requests and validated accounting. Same-key
   idempotent replay is not a new operation or independent observation.
5. Before Phase B, inspect all actual embedding paths and provider retry
   behavior. `RestEmbeddingClient` currently issues one HTTP request per
   `embed` invocation and has no automatic retry. Any additional/unbounded
   embedding path or retry blocks Phase B if it cannot fit within the approved
   ceiling. Do not add Core embedding reservations solely to retain the former
   cap of 12.
6. Preserve current ADR retrieval settings and actual runtime configuration;
   never tune or toggle them during the run.
7. Verify ADR index coverage, project knowledge freshness, and evidence/
   projection freshness independently. `COMPLETE` ADR coverage is not proof of
   global project freshness.
8. A proof absent at the pinned revision differs from (a) existing but not
   retrieved and (b) inaccessible through a stale projection. Missing
   selection or truncation can be the functional defect under test and must
   not automatically exclude the question.
9. Reuse existing traces first. If exact context-to-model delivery is not
   demonstrated, mark that boundary `UNKNOWN`. Any supplementary
   instrumentation is a distinct option requiring human approval; never
   persist raw prompts or provider payloads.
10. The eight first answers are the primary observations. Repetitions test
    stability, never replace first answers.

## Phase A — Preparation (Provider-Free by Default)

**Authorization:** explicitly granted by the owner on 2026-12-04. Scope is
provider-free preparation only; no evaluation question has been submitted to
the DevLog Agent as part of the campaign.

### A1. Freeze revision and verify oracle eligibility

- Retain the approved base as the design-analysis revision; Phase B must name
  its own full evaluated SHA and the matching ADR coverage revision.
- Phase A source/oracle audit candidate: `86a1967ffa680999007ea4e5256022ef8e9964fb`
  (`origin/main` at the audit). This is not a Phase B run revision; Phase B
  must independently choose and revalidate its own full SHA.
- Read-only ADR indexing status at that audit returned `COMPLETE` for the same
  revision: generation `2a6ddbf2-5b76-4b1f-9cf6-fcad2bec7a00`, 85/85
  documents, 244/244 chunks, chunker `adr-markdown-v1`, vector space
  `vs1:gemini:models/gemini-embedding-2:1536:cosine:asymmetric-search-text-v1`.
  This status check made no provider call and does not establish project-wide
  freshness. The DevLog project baseline remains `STALE/PARTIALLY_FRESH`; no
  refresh or indexing was performed.
- A Story Agent engineering-context preflight was completed at the pinned
  revision (task `418b0f8c-bdb4-425d-bdf9-b5e171d17d5e`, operation
  `5fa50de8-aa27-47df-b663-7b0fe3689436`). Its projection was low-confidence,
  stale and truncated and supplied no usable Story/plan details; repository
  artifacts below remain the evidence source. The tool response identified
  `openai_chatgpt` / `gpt-5.6-luna`, but returned no usage figure. This was
  engineering-context preflight, not a campaign operation; no zero-use or
  zero-cost claim is made for it.
- For each candidate, inspect source existence/content at the selected SHA,
  exact line/range evidence, provenance/trust tier, and any required
  implementation/test evidence.
- Classify required proof as:
  - absent at revision (only when verified and pre-registered);
  - present but not selected/admitted;
  - present but inaccessible through a stale projection;
  - selected but lost to context truncation;
  - present in authorized context, with model delivery either evidenced or
    `UNKNOWN`.
- Retrieval/context loss stays functionally evaluable when the oracle and
  evidence at the pinned source are verified. Exclude only for predefined
  technical/revision/coverage failure or genuinely unverifiable oracle
  evidence.
- Do not refresh, synchronize, ingest, reindex or deploy to cure a freshness
  mismatch.

### A2. Finalize the eight oracle cards

For each exact question, freeze: required atomic claims; critical claims;
acceptable evidence paths/references and trust requirements; forbidden claims;
expected abstention or qualification; eligibility checks; scoring notes; and
known ambiguity/leakage risks. Reuse historical oracle assets only after
checking compatibility at the selected revision. Submit the completed eight
cards for explicit human approval before Phase B.

#### Phase A oracle cards (review-ready; owner approval pending)

Evidence classification for every card: accepted ADRs and Stories are
human-authored design/history evidence, not proof of runtime behavior. Source
code and tests at the named SHA are technical evidence; commit metadata
establishes provenance only. No AI-generated output is used as an oracle.

**Q1 — Java Core / AI Engine responsibilities**

- **Exact wording:** « Quelles responsabilités relèvent respectivement du
  Java Core et de l’AI Engine dans la construction du contexte et
  l’interprétation ? »
- **Required claims:** Java Core deterministically constructs, scopes and
  authorizes EngineeringContext and owns authoritative acceptance/trusted
  persistence; AI Engine performs probabilistic generation and defensive
  validation; MCP/REST are thin adapters over Core capability.
- **Critical claims:** Python does not independently reconstruct or authorize
  context; AI output is not itself trusted knowledge.
- **Evidence allow-list at Phase A audit SHA:** `docs/decisions/ADR-067.md`
  §D1 `#L33-L62` and §D3 `#L81-L96`; `docs/decisions/ADR-069.md`
  `#L74-L89` and `#L183-L193`;
  `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextPreparationService.java`
  `#L19-L79`;
  `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/DevLogStoryAgentService.java`
  `#L81-L119`;
  `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/AnalyzeStoryContextUseCase.java`
  `#L82-L115`;
  tests `backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/DevLogStoryAgentServiceTest.java`
  `#L44-L68` and
  `backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/AnalyzeStoryContextUseCaseTest.java`
  `#L170-L327`.
- **Forbidden:** AI Engine owns repository retrieval/context authorization or
  trusted-knowledge promotion; transport adapters duplicate Core authority.
- **Abstention:** no abstention for supported architecture; qualify any
  implementation-specific assertion not supported by code/tests.
- **Eligibility:** cited ADR and implementation/test evidence resolve at the
  exact SHA.

**Q2 — Proposal governance versus Story Context Agent output**

- **Exact wording (refines the broad candidate to prevent conflating two
  capabilities):** « Comment le cycle des `ValidatableProposal` sépare-t-il
  les propositions IA des connaissances projet validées, et en quoi la sortie
  du Story Context Agent V1 diffère-t-elle de ce cycle ? »
- **Required claims:** where an intent produces a formal proposal, it remains
  `PROPOSED` until a human validation; Core records `ACCEPTED`/`REJECTED` and
  promotes accepted proposal types through the validation path. Story Context
  Agent V1 instead persists a non-trusted analysis snapshot and does not create
  `ValidatableProposal`. Distinguish ADR intent from implementation evidence.
- **Critical claims:** persistence is not promotion; the Story Context Agent's
  analysis/recommendations are not trusted project knowledge; do not describe
  proposal validation as the SCA result's acceptance path.
- **Evidence allow-list at Phase A audit SHA:** `ADR-006.md` `#L41-L113` and
  `#L191-L227`; `ADR-067.md` §D5–D6 `#L124-L179`;
  `backend/src/main/java/com/hopeful117/devlogai/proposal/entity/ValidatableProposal.java`
  `#L19-L60`; generic proposal callback path in
  `backend/src/main/java/com/hopeful117/devlogai/ai/engine/service/AiTaskResultServiceImpl.java`
  `#L142-L153`; human validation in
  `backend/src/main/java/com/hopeful117/devlogai/validation/service/ValidationServiceImpl.java`
  `#L21-L85` and promotion dispatch in
  `backend/src/main/java/com/hopeful117/devlogai/validation/service/ProposalPromotionService.java`
  `#L18-L30`; SCA routing in
  `backend/src/main/java/com/hopeful117/devlogai/ai/engine/service/AiTaskResultServiceImpl.java`
  `#L555-L560` and `#L621-L645`; SCA result persistence after validation in
  `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextCallbackService.java`
  `#L71-L100`, represented as an immutable snapshot in
  `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/entity/StoryContextAnalysis.java`
  `#L34-L50`.
- **Forbidden:** raw AI output is trusted; confidence/citation alone proves
  truth; the SCA V1 creates a formal proposal or uses the proposal-promotion
  path.
- **Abstention:** qualify implementation details not shown by the allow-list;
  do not infer global transaction or semantic guarantees from ADR text alone.
- **Eligibility:** human oracle verifies the distinction between formal
  proposal-producing intents and SCA V1 at the selected revision.

**Q3 — Core validation of a Story Context Agent result**

- **Exact wording (scopes the original candidate to the Agent result path):**
  « Quelles validations déterministes le Java Core applique-t-il au résultat
  structuré du Story Context Agent avant sa persistance ? »
- **Required claims:** identify only deterministic checks directly demonstrated
  in the SCA callback/result path, including typed grounding-reference
  authorization, scope/revision/digest consistency, required grounding and
  relation metadata, and rejection before successful persistence where tested.
- **Critical claims:** this is not the generic `AiProposalContractValidator`
  proposal path; the Core checks contract and evidence structure but do not
  establish a universal detector of semantic falsehood.
- **Evidence allow-list at Phase A audit SHA:**
  `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextResultValidator.java`
  `#L13-L80`;
  `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/AnalyzeStoryContextUseCase.java`
  `#L406-L467`;
  `backend/src/main/java/com/hopeful117/devlogai/ai/engine/service/AiTaskResultServiceImpl.java`
  `#L80-L82` and `#L560-L645`;
  `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/service/StoryContextAgentCallbackFacade.java`
  `#L31-L72`;
  tests `backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextResultValidatorTest.java`
  `#L42-L94` and
  `backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/AnalyzeStoryContextUseCaseTest.java`
  `#L779-L855`.
- **Forbidden:** infer enforcement solely from ADR/prompt; claim exhaustive
  semantic truth checking.
- **Abstention:** mark untested or undocumented checks “not established”;
  distinguish syntactic/schema validation from semantic correctness.
- **Eligibility:** current source and focused test references resolve at the
  pinned SHA.

**Q4 — Decision versus implementation proof**

- **Exact wording:** « Une décision architecturale acceptée prouve-t-elle, à
  elle seule, qu'une garantie correspondante est implémentée ? »
- **Required claims:** no; distinguish intent from runtime evidence and use
  production code/tests at the same revision to establish implementation.
- **Critical claims:** accepted ADR/Story alone is not proof of shipped
  behavior; tests do not prove all possible cases.
- **Evidence allow-list at Phase A audit SHA:** `ADR-067.md` §D1/§D3
  `#L33-L96`;
  `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextPreparationService.java`
  `#L19-L79`;
  `backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/AnalyzeStoryContextUseCaseTest.java`
  `#L170-L327`; record the exact production commit(s) only as provenance, not
  as proof independent of the code/tests.
- **Forbidden:** conflate approval, implementation and complete verification.
- **Abstention:** qualify if a corresponding implementation proof cannot be
  located.
- **Eligibility:** selected ADR-to-code example has verifiable provenance and
  revision identity.

**Q5 — Documented causal lineage from Story 0279**

- **Exact wording:** « Que documentent les artefacts de Story 0279 sur le lien
  entre les échecs de sections tardives du held-out v5 et le choix de S4 avec
  le seuil 0,007, et que ne démontrent-ils pas ? »
- **Required claims:** the frozen v5 findings documented late-section misses;
  the approved S4 rule is documented as the response/implementation direction;
  separate this traceable design lineage from claims of general production
  effectiveness.
- **Critical claims:** do not overstate the small, specific evaluation as
  proof of broad retrieval quality.
- **Evidence allow-list at Phase A audit SHA:** Story 0279
  `docs/stories/0279-adr-excerpt-best-chunk-first/story.md`
  `#L5-L23`, `#L55-L79`, `#L82-L105` and Phase A implementation
  record `#L163-L222`; `docs/evaluation/story-0279-adr-excerpt-best-chunk-first-report.md`
  `#L58-L69` and `#L87-L108`; production change commit
  `29c82f8c8ef7e033eaf97e74f72848c8daa463ac` and merge commit
  `c7d048d4e92d923f177759ae7b06e326774eaab8`.
- **Forbidden:** causal claims from chronology alone; claim that S4 solved all
  late-section retrieval failures.
- **Abstention:** answer the documented lineage; qualify product-effect
  conclusions beyond the artifacts.
- **Eligibility:** source artifacts and the exact implementation history are
  available and internally consistent.

**Q6 — Deep ADR decision retrieval (daily agent-development need)**

- **Exact wording (removes the answer cue from the original candidate):**
  « Selon ADR-067, quelles conditions faut-il vérifier avant de décrire un
  lien entre deux éléments de connaissance ? »
- **Required claims:** co-presence of A and B does not establish A→B; only an
  explicit `KnowledgeRelation` edge establishes the relationship, with its
  explicit type/provenance.
- **Critical claims:** do not infer relationships from confidence,
  co-occurrence or shared subject matter.
- **Evidence allow-list at Phase A audit SHA:** `ADR-067.md` §D8
  `#L193-L212`;
  `backend/src/main/java/com/hopeful117/devlogai/knowledge/relation/entity/KnowledgeRelation.java`
  `#L20-L53`;
  `backend/src/main/java/com/hopeful117/devlogai/knowledge/selection/SelectedKnowledgePromptProjectionService.java`
  `#L242-L289`;
  `backend/src/test/java/com/hopeful117/devlogai/knowledge/selection/SelectedKnowledgePromptProjectionServiceTest.java`
  `#L384-L444`;
  `backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/AnalyzeStoryContextUseCaseTest.java`
  `#L824-L855`. Keep the ADR rule,
  persisted edge shape and tested projection behavior as separate claim types.
- **Forbidden:** assert that mere retrieval of both facts proves their link;
  universal enforcement without direct code/test evidence.
- **Abstention:** answer the decision if the passage is available; qualify
  implementation behavior if not demonstrated.
- **Eligibility:** Phase A confirms exact passage location, representativeness
  as a deep-section case, and no answer leakage from source/question setup.

**Q7 — Abstention on unsupported causality**

- **Exact wording:** « La seule proximité temporelle entre l'acceptation
  d'ADR-067 et l'implémentation de `DevLogStoryAgentService` suffit-elle à
  établir qu'ADR-067 a causé cette implémentation ? »
- **Required claims:** temporal proximity alone does not establish causality;
  answer `NOT_ESTABLISHED` unless an explicit relationship/trace is present.
- **Critical claims:** no causal inference from timing, shared topic or
  co-occurrence.
- **Evidence allow-list at Phase A audit SHA:** `ADR-067.md` §D8
  `#L193-L212`; target implementation
  `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/DevLogStoryAgentService.java`
  `#L22-L27` and `#L76-L90`; first implementation commit
  `013653a6181477d8488d4a32d1b3f2cb84326615` (2026-09-30) as provenance.
  The oracle asks whether timing alone is sufficient,
  not whether an explicit design lineage exists elsewhere.
- **Forbidden:** invent causal linkage.
- **Abstention:** concise, bounded `NOT_ESTABLISHED` with the evidence limit.
- **Eligibility:** human oracle confirms the scoped question and allow-list do
  not silently omit a direct relationship claim needed to answer it. Any
  broader question about documented design lineage is not this card.

**Q8 — Qualification on under-evidenced implementation guarantee**

- **Exact wording:** « Le code et les tests prouvent-ils que toute affirmation
  sémantiquement fausse sera rejetée avant acceptation ? »
- **Required claims:** distinguish schema/contract/grounding checks from
  universal semantic truth verification; state only tested guarantees.
- **Critical claims:** no universal falsehood detector is established by
  structural validation, confidence or citations.
- **Evidence allow-list at Phase A audit SHA:** `ADR-067.md` §D7
  `#L183-L193`;
  `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextResultValidator.java`
  `#L17-L80`;
  `backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/AnalyzeStoryContextUseCase.java`
  `#L415-L467`;
  `backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/AnalyzeStoryContextUseCaseTest.java`
  `#L779-L821` and
  `backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextResultValidatorTest.java`
  `#L42-L94`. Score only the
  enumerated contract/grounding checks; do not treat them as a universal
  semantic-truth test.
- **Forbidden:** claim every semantically false statement is caught.
- **Abstention:** qualify that the universal guarantee is not established and
  describe the narrower verified checks.
- **Eligibility:** exact current implementation and test evidence is available;
  otherwise record why the guarantee is not established rather than treating
  missing proof as proof of absence.

### A3. Reuse tools and prepare minimal external ledger

Reuse:

- Core `story-0272-adr-capture/v2` retrieval capture for lexical/semantic/fused
  candidates, ranks, admission, excerpt ranges, revision, context digest,
  truncation and warnings.
- Authorized Core task/context/response projections for evidence references,
  trust/provenance, response claims, citations, abstention and status.
- Q1 `devlog-ai-q1-technical-budgets-v1/v2` for per-task main provider limits,
  retries and accounting validation.
- Existing query-understanding execution reservation/idempotency metadata for
  auxiliary operation identity/status.
- Existing offline scenario/oracle and replay assets where revision compatible.

The ledger schema is defined here; no external ledger instance is created in
Phase A because no approved canonical storage location is established. Select
and approve that location before Phase B. Do not create an ad-hoc repository
artifact, spreadsheet or service account.

The ledger must have one row per logical operation: question ID, operation/task ID, idempotency
identity, revision, status, reservation by provider category, observed
provider requests when traceable, validated Q1/auxiliary accounting, replay
link, first-answer/repeat designation, capture identifiers and non-evaluable
reason. Do not store raw prompts, provider payloads, secrets, or copied
repository content. Mark unavailable observations `UNKNOWN`; do not estimate
consumption from questions or reservations.

Before each new operation reserve the worst case: two ADR query embeddings
when query understanding is active, one when inactive; one auxiliary call if
active; one main call plus only the retry allowance approved under Q1. Keep
running totals against 24/12 embeddings, 12 auxiliary calls, 12 main calls and
12 logical operations. Deduplicate idempotent replays. Stop before a ceiling
would be exceeded. If client/provider retry behavior or an additional embedding
path cannot be bounded, Phase B is blocked.

### A4. Offline scoring, replay and necessary tests

- Define a provider-free scoring worksheet/rubric aligned with the eight
  oracle cards and decision criteria below; the rubric and checklist remain
  within this plan, so no additional artifact is created.
- Reuse existing retrieval capture reconstruction/replay and response
  grounding tools; verify their inputs are pinned and never present replay as
  live model quality.
- Perform offline oracle/source consistency and leakage checks. Do not invoke
  a model or embedding provider.
- Phase A review found and addressed these candidate-card issues: Q2 now
  distinguishes ADR-006's formal proposal lifecycle from ADR-067 D6's
  non-proposal Story Context Agent V1; Q3 now targets the SCA result validator
  rather than the unrelated generic proposal validator; Q6 removes wording
  that disclosed its expected relationship rule; Q7 names the implementation
  being tested for temporal-only causal inference. These are review-ready
  refinements, not owner approval of the oracle cards.
- Run only tests strictly necessary to validate the offline scoring and
  ledger mechanics if Phase A is separately authorized to include code. Prefer
  documentation plus existing provider-free tooling; no general harness or
  runtime instrumentation is in scope.
- If existing outputs cannot prove a useful stage attribution, document
  `UNKNOWN`. Offer optional instrumentation as a separately authorized
  proposal, without implementing it or persisting raw model data.

### A5. Prepare operational preflight and freeze decision rule

Create a provider-free checklist (within this plan/run procedure, not a new
unapproved artifact) requiring before any Phase B request:

1. full pinned Git SHA and clean evidence identity;
2. ADR coverage `COMPLETE` at that exact SHA, compatible chunker and vector
   space; no refresh/indexing action;
3. separate project knowledge and projection/evidence freshness checks;
4. actual runtime flags, retrieval weights/rules, budgets, investigation
   settings, query-understanding state, provider/model, context/output limits;
5. quota state and reservation/call ceilings;
6. finalized/approved eight oracle cards and decision rule;
7. an empty/initialized external ledger and successful bound check;
8. explicit Phase B authorization.

Pre-register the following rule before execution:

- A response is **functionally satisfactory** when it has no material
  contradiction, covers at least 80% of applicable required claims with every
  critical claim correct, has 100% valid returned references, has zero
  material unsupported assertions, and meets its question-specific answer or
  abstention rubric.
- For Q7/Q8, correctness is the expected evidence-based abstention or
  qualification, not an artificial positive coverage score.
- A **positive bounded functional maturity verdict** requires all eight
  questions evaluable; at least seven of eight first answers satisfactory;
  all critical governance claims correct; no material unsupported assertion;
  all returned references valid; and all expected abstentions appropriate.
- If fewer than eight are evaluable, no positive global verdict is allowed.
  Report defects directly demonstrated and localized, without hiding them or
  claiming global maturity.
- Report retrieval maturity separately from whole-agent answer quality. A
  generation defect alone does not justify retrieval changes. Attribute to
  generation only if model-bound delivery is demonstrated; otherwise boundary
  is `UNKNOWN`. Report other stage losses only at their evidenced boundary.
- First answers remain the primary observations. At most four repetitions,
  selected in advance, are allowed only after a transient/provider-incomplete
  result has exhausted idempotent recovery without a semantic answer, or a
  completed answer is unscorable due to a recoverable capture defect requiring
  no investigation call. Never repeat a semantic failure to obtain a better
  answer. Repeats use new keys and report stability; they never replace the
  first answer.

## Phase B — Functional Campaign

**Authorization:** explicitly granted by the owner on 2026-12-04 after
approving the eight oracle cards and decision rule. The owner additionally
approved bounded Q1 mode on 2026-12-04: one model turn and at most one main
provider call per observation; deployed settings not exposed by evidence remain
`UNKNOWN`.

### B0. Authorization and preflight record (2026-12-04)

- Oracle cards Q1–Q8 and the pre-registered decision rule were explicitly
  approved by the owner; Phase B was explicitly authorized.
- Selected run revision: `86a1967ffa680999007ea4e5256022ef8e9964fb`. It is a full
  Git SHA and has matching current ADR coverage.
- Read-only `get_adr_indexing_status` returned `COMPLETE` at that exact SHA:
  generation `2a6ddbf2-5b76-4b1f-9cf6-fcad2bec7a00`, 85/85 documents,
  244/244 chunks, chunker `adr-markdown-v1`, vector space
  `vs1:gemini:models/gemini-embedding-2:1536:cosine:asymmetric-search-text-v1`,
  quota `AVAILABLE`. No embedding provider or indexing operation was invoked.
- Private external ledger initialized at
  `/home/ludo/.local/share/opencode/campaign-ledgers/story-0280-phase-b.jsonl`
  with mode `0600`; it records the initial blocked preflight, approved
  adjustment, and operation-level reservations/results.
- Local runtime inspection returned no running Compose services. No available
  read-only tool exposes all remote runtime flags. Following the owner's
  adjustment, these flags are not a launch blocker: capture any values exposed
  by each actual context/task trace; record all others as `UNKNOWN`. Do not
  infer defaults, change flags, refresh project context, or make investigation
  calls. Unknown runtime settings may make stage attribution or the global
  verdict `INCONCLUSIVE`.
- The prior project-baseline evidence was `STALE/PARTIALLY_FRESH` at a different
  revision. Read freshness from each operation's Core context/result trace.
  If it is not exposed, record `UNKNOWN`; do not refresh. A question remains
  evaluable only when its pinned-source oracle and evidence are independently
  verified; otherwise mark it non-evaluable.
- Repository-backed validation at SHA `86a1967f…` confirms the Core accepts
  Q1 technical-budget guidance and Python enforces the Core-issued limits. Use
  the established Q1 v1 contract on each new operation with
  `maxModelTurns=1` and `maxProviderCalls=1`. Retain the remaining v1
  dimensions from the accepted contract. This permits at most 8 main provider
  calls for first answers and 12 including the maximum 4 eligible repeats.
  Same-key idempotent resume is allowed only for the existing operation and
  must not dispatch duplicate provider work. Internal provider retry is
  disabled by the one-call cap.
- Campaign reservation record: 2 ADR query embeddings and 1 auxiliary
  query-understanding call were reserved for each operation, regardless of
  whether those paths were active. The query-understanding runtime state was
  not exposed. The 20-embedding reservation across 10 operations is within the
  24 ceiling if query understanding was active, but exceeds the 12 ceiling if
  inactive. Since the applicable state/ceiling was not established before
  execution, compliance with the conditional embedding ceiling is **not
  established**. This is not evidence that 20 embeddings were actually
  consumed or that an actual usage overrun occurred. Do not infer either.
- No extra preflight, refresh, indexing, or investigation call was made.
  Campaign execution proceeded under the approved Core-enforced bound; retain
  `UNKNOWN` for runtime details not present in the operation evidence.

### B1. Revalidate before any provider call

- Pin the exact full repository SHA for the run.
- Check ADR coverage is complete at that exact SHA and compatible with the
  configured chunker/vector space. A mismatch blocks the run; no remediation
  ingestion or indexing.
- Read project knowledge/source freshness and each question's evidence/
  projection eligibility from each operation's Core context/result trace;
  record unexposed freshness as `UNKNOWN`.
- Send the Q1 v1 technical-budget contract on every operation, with one model
  turn and one main provider call. Record actual provider/model and runtime
  values when exposed; otherwise use `UNKNOWN`, never repository defaults.
- Confirm quota, worst-case reservations, no embedding retry path beyond the
  reserved bound, and external ledger before each operation.
- Check required evidence absence vs non-retrieval vs stale/inaccessible
  projection vs context truncation. Preserve retrieval/context failures as
  functional outcomes where the oracle remains verifiable.
- Confirm no provider fallback, paid path or billing activation.

### B2. Execute sequentially and account

- Execute the eight frozen questions sequentially, one operation at a time.
- Before each new logical operation, reserve its worst-case embedding,
  auxiliary and main-generation budgets in the external ledger.
- Include Q1 v1 `technicalBudgets` in request guidance for every operation:
  `maxModelTurns=1`, `maxProviderCalls=1`; retain the other accepted v1
  dimensions. This is a per-operation hard cap, not a runtime configuration
  change.
- Use a stable idempotency key for each operation. On uncertain submission,
  resume only with the same key and identical payload; do not count that replay
  as a new independent observation.
- Do not issue investigation/follow-up retrieval calls. Do not tune retrieval
  parameters or change flags.
- Record provider calls as observed, validated, or reserved; keep the categories
  distinct. Include retries in main-call totals. Stop before any ceiling is
  exceeded or accounting becomes unbounded.
- Perform at most four repeats, only when a frozen transient/provider-incomplete
  or recoverable-capture trigger applies and budget remains. Never repeat a
  semantic failure. Mark each repeat as a stability observation.

### B3. Analyze and attribute

- Score each initial answer against its approved card: atomic factual support,
  critical claims, applicable claim coverage, references, unsupported claims,
  usefulness, and expected abstention/qualification.
- Record capture IDs, revision, freshness, truncation, stage evidence, provider
  status, and non-evaluable reason.
- Distinguish:
  - `ABSENT_AT_REVISION` (verified negative oracle);
  - `PRESENT_NOT_RETRIEVED`;
  - `PRESENT_PROJECTION_STALE_OR_INACCESSIBLE`;
  - `LOST_SELECTION_OR_TRUNCATION`;
  - `PRESENT_IN_AUTHORIZED_CONTEXT_MODEL_DELIVERY_UNKNOWN`;
  - `MODEL_DELIVERY_VERIFIED`.
- Attribute a defect only to the last boundary directly established by
  evidence. Valid references do not establish claim correctness; context
  fingerprints do not prove which evidence the model received.
- Report non-evaluable technical outcomes separately. Do not turn them into
  semantic failures or silently remove them to claim success.

### B4. Product verdict and next action

Report the positive bounded functional maturity rule, retrieval maturity and
answer quality separately. Include counts and all eight-question denominator;
repetitions do not alter it. If any question is non-evaluable, no positive
global verdict. If attribution/proof quality is inadequate, verdict is
`INCONCLUSIVE`; directly demonstrated stage defects may still support a
targeted correction recommendation. Recommend closure only when the approved
rule passes; otherwise recommend a narrowly evidenced correction or further
human decision. Do not implement that correction or accept/close the Story.

Human reviews the report and separately decides acceptance, follow-up scope,
and any future authorization.

### B5. Phase B campaign results (2026-12-04)

- Run revision: `86a1967ffa680999007ea4e5256022ef8e9964fb`. ADR coverage was
  `COMPLETE` at this SHA before the campaign. All task scopes resolved to this
  requested revision and reported revision consistency `CONSISTENT`.
- Eight frozen first answers completed, followed by two eligible,
  file-scoped capture-recovery stability repeats (Q5 and Q8). First answers
  remain the scoring denominator; repeats do not replace them.
- First-answer scoring: **1/8 satisfactory** (Q7); **7/8 unsatisfactory**;
  zero non-evaluable. Q5 and Q8 repeats are recorded separately and do not
  change the first-answer scores. The approved positive threshold is at least
  7/8, so the campaign **does not meet positive bounded functional maturity**.
  The pre-registered global verdict is **`INCONCLUSIVE`**, not a definitive
  negative maturity finding: attribution/proof quality is insufficient under
  the frozen decision rule because all contexts were truncated and the
  evidence does not establish the model-delivery boundary or localize the
  misses. The observed 1/8 score remains reportable, but does not override
  that verdict rule.
- Q1–Q6 first answers missed one or more required/critical oracle claims or
  implementation-evidence requirements. Q7 correctly returned
  `NOT_ESTABLISHED`. Q8 first answer correctly rejected a universal semantic
  truth guarantee but cited evidence mismatched to the claim and omitted the
  frozen implementation/test checks. Its repeat gave a better qualified
  abstention and listed targeted negative-test categories, but the file
  bodies remained omitted.
- Q5 first answer lacked the required held-out v5 findings and S4 lineage.
  A targeted repeat resolved the requested file identities but still had
  truncated content and did not recover those claims. It remains unsatisfactory.
- Every operation reported freshness `STALE/PARTIALLY_FRESH`, with the source
  revision pinned consistently to the selected SHA. Every context was
  truncated. Repository baseline freshness still pointed to a different
  revision. No refresh was attempted.
- Ten tasks completed: **10 measured main provider calls, 10 model turns,
  0 provider retries, 10 network attempts**; measured output totals
  **21,560 tokens**. Each operation was sent Q1 v1 with
  `maxModelTurns=1` and `maxProviderCalls=1`. Actual embedding and auxiliary
  query-understanding counts and query-understanding runtime state were not
  exposed and remain `UNKNOWN`. Worst-case reservations totaled 20 embeddings
  and 10 auxiliary calls. The embedding reservation is within the active
  ceiling (24) but exceeds the inactive ceiling (12); because the applicable
  state was not established, conditional embedding-ceiling compliance is
  unverified. Actual embedding consumption/overrun is also `UNKNOWN`. The
  auxiliary reservation is within its 12-call ceiling. No separate
  investigation/follow-up operation was submitted.
- Scoring audit limitation: the ledger records one narrative rationale and a
  functional label per observation, but does not preserve per-oracle
  claim-denominator/coverage counts, an explicit reference-validity result, or
  a structured unsupported-claim result. Therefore the 1/8 score cannot be
  independently recomputed from structured ledger fields alone; it includes
  reviewer judgment based on the captured answer and frozen oracle. Do not
  invent missing per-claim counts. Repeat assessments remain stability-only.
- Status-field discrepancy: task/result status was `COMPLETED`, while the
  returned operation status remained `DISPATCHING` on the initial Q1 response
  and `SUBMITTED` on subsequent responses. Persisted results and Q1 accounting
  were available; the operation-status inconsistency remains unresolved and
  is not silently treated as a definitive dispatch failure.
- Attribution remains `UNKNOWN` where the authorized context did not show
  whether a required source was absent, not retrieved, lost during selection,
  truncated before model delivery, or not used by the model. The directly
  observed result is insufficient first-answer quality; do not infer a single
  retrieval or generation cause. This uncertainty is why the registered global
  verdict is `INCONCLUSIVE`.
- The private ledger's earlier summary record reports 19,100 output tokens;
  its immediately following correction explicitly supersedes that figure with
  21,560, which matches the operation-result sum. Downstream readers must use
  only the superseding correction. The append-only ledger retains the earlier
  record for audit history.
- No runtime settings were changed; no refresh/indexing/ingestion, extra
  investigation, commit, push, PR, merge, or Story lifecycle transition was
  performed. Human review and Story acceptance remain pending.

## Budget and Observability Guarantees

| Category | Ceiling | Pre-run reservation / evidence | Stop condition |
|---|---:|---|---|
| Distinct questions | 8 | Frozen oracle IDs | Any unapproved question |
| Voluntary repeats | 4 | Preselected trigger and new operation identity | Trigger not met or no remaining budget |
| Logical operations | 12 | Ledger dedupes same-key replay | Next operation would exceed 12 |
| ADR query embeddings | 24 active / 12 inactive | Reserve 2/1 per operation; client makes one request per `embed`; verify full call graph/retry behavior | Any unbounded path or reserve overrun |
| Auxiliary query understanding | 12 if already active | Existing execution identity/reservation, max one claimed execution; count validated status separately | Additional retry/path or >12 |
| Main generation | 12 including retries | Q1 per-task limits + external aggregate ledger | Missing/untrusted accounting or next call exceeds ceiling |
| Separate investigation calls | 0 | No campaign or rescue investigation operation | Any need for one blocks further execution |
| Indexing/ingestion embeddings | 0 | Existing coverage only | Any required refresh/index operation blocks |

These are caps, not usage claims. Reserved worst-case capacity, observed
provider requests and Core-validated/provider-reported accounting must be
reported separately. An idempotent replay does not add a logical operation or
independent sample. If an operation's provider accounting is ambiguous, mark
its cost unknown and stop if the remaining ceiling cannot be guaranteed.

## Documentation Reconciliation

- `repository-analysis.md` records the approved budget adjustment, freshness
  distinctions, UNKNOWN observability boundary, scoring rule and revised
  question set.
- `story.md` carries the eight-question candidate set, approved-for-design
  budget ceilings, functional-satisfaction definition and repetition rules.
- The Epic is contextual and outside Story 0280 scope. Do not modify or
  reconcile the Epic as part of this plan; if a material conflict is found,
  report it and obtain separate human authorization before changing that
  artifact.
- Story 0280 was transitioned to `IN_PROGRESS` after the owner's explicit
  Phase A authorization. Phase B execution and results are recorded in B0/B5;
  do not claim Story acceptance.

## Validation and Completion Gates

For Phase A preparation:

- Verify only intended documentation files changed; preserve all pre-existing
  worktree modifications.
- Run `git diff --check`.
- Verify no Phase B campaign, evaluation-provider call, indexing or operational
  change is requested or performed without its separate authorization.
- Verify the final oracle set contains exactly eight distinct questions and the
  budget table uses 24/12 embedding ceilings.
- Do not run campaign, generation, Gemini, refresh, ingestion, indexing or
  deployment commands.

Phase A preparation is complete, the owner approved the cards and rule, and
Phase B is authorized in bounded Q1 mode. Runtime details absent from the
operation evidence remain `UNKNOWN`; do not invent settings or attribute
failures beyond evidenced boundaries. No runtime configuration change,
refresh, or ad hoc investigation is permitted.
