# Story 0260 — Question-Driven Bounded ADR Documentary Discovery

## Status

**TECHNICALLY ACCEPTED — 2026-12-26 by the human project owner.**

Recorded under decision D3 of the [epic closure
review](../../investigations/revue-cloture-agent-response-reliability.md), from existing
evidence only.

- **Evidence:** integrated; 24 focused tests passed; ADR-085 accepted.
- **Limits:** semantic ADR discovery is unavailable on the installation
  (`COVERAGE_NOT_COMPLETE`), and discovered ADRs can be displaced by code files.
- **Functional validation:** the product observation required by this Story is not
  established; deferred to Product Value Validation.
- **DevLog registry:** `REGISTERED`, unchanged by this decision.

Earlier status, kept as history:

**IMPLEMENTATION COMPLETE — PRODUCT OBSERVATION PENDING.**

ADR-085 was accepted on 2026-11-29. The human explicitly authorized this
bounded implementation, including a Core-local deterministic documentary
inventory/index and compatible internal Java contract changes. The targeted
deployment and one-shot product observation are authorized by the separate
human mission dated 2026-11-29. Story acceptance remains pending that product
observation; embeddings, vector retrieval, general project ingestion, and
knowledge refresh remain outside scope.

### Authorized follow-up — deterministic discovery side effects

On 2026-11-30, the human approved a targeted follow-up preserving the lexical
index, document admission limit, budgets, ranking, and selection policies.
Question-only discovered ADRs no longer emit the retrieval-indexing event;
relationship-eligible ADR events remain unchanged. This prevents embeddings
caused solely by question-driven document discovery. It is not a global
provider-free guarantee for relationship or mixed-discovery paths. Product
acceptance of Story 0260 remains pending.

The Story is linked to the open
[Agent Response Reliability Epic](../../epics/agent-response-reliability/epic.md).
It does not accept or close that Epic.

## Goal

Allow Story Context requests with an explicit question to discover relevant
repository ADRs at one authorized pinned revision, whether or not an
Engineering Story is associated with the request. Feed discovered ADR evidence
into the existing candidate, ranking, selection, projection, grounding, and
budget pipeline while preserving ADR-063's existing relation-based document
collection.

## Governing Decisions and Artifacts

- ADR-006 — AI Proposal and Knowledge Promotion Workflow.
- ADR-063 — Engineering Context Retrieval and Composition Architecture,
  including §§42.1–42.12 and canonical document-reference amendments.
- ADR-067 — DevLog Engineering Story Context Agent.
- ADR-068 — Typed AI-Facing References and Grounding Namespace Isolation.
- ADR-069 — Canonical Engineering Context Boundary.
- ADR-080 — Hybrid Retrieval Architecture; no channel activation is authorized.
- ADR-085 — Question-Driven Documentary Discovery.
- Story 0118 — Revision-Pinned Human-Authored Repository Documents in Story
  Context Analysis.
- Story 0184 — Bounded Story Context Investigation and Targeted Retrieval;
  remains open and unchanged.
- Stories 0200–0206 — Staged retrieval work; their gates and criteria remain
  unchanged and are not prerequisites for this Core-local document index.

## Repository Baseline and Reuse

The implementation reuses:

- `RepositoryContextAdapter` for project/source/revision scope and existing
  Story Context construction.
- `RepositoryContextService`, `RepositoryContextEngine`, and
  `ContextRequest` for collector, ranking, selection, enrichment, and
  projection flow.
- `DocumentBodyCollector` for relationship-based collection, document
  evidence construction, status parsing, event publication, and existing
  document budgets.
- `SecureRepositoryContentReader` for pinned-revision reads, path containment,
  symlink rejection, encoding checks, per-file size limit, and read timeout.
- `DocumentBudgetPolicy`, `DocumentPriorityComparator`, `EvidenceFactory`,
  `DocumentReference`, and the existing grounding/reference pipeline.
- Existing focused unit and integration test infrastructure.

The current `ContextRequest` does not carry a distinct question. The current
`DocumentBodyCollector` returns no documents when no Story is present. Current
lexical full-text searches do not cover ADR Markdown. The semantic collector's
index is not an independent pinned ADR source and remains disabled. This Story
does not enable or modify those lexical/vector channels.

## Functional and Contract Requirements

1. Carry the explicit question as a separate nullable field through the
   internal Java context-building request and collector contract.
2. Preserve existing constructors and overloads by delegating them to the
   new form with no question.
3. Pass the question from `RepositoryContextAdapter` to the repository-context
   build without routing it through `UserGuidance`.
4. Preserve signal roles:
   - question: information need and documentary discovery/relevance query;
   - intent: analysis kind and output contract;
   - profile: composition preferences;
   - guidance: explicit priorities, focus, and constraints.
5. With a nonblank question and a resolved revision scope, add relevant ADR
   documents discovered by question as ordinary `REPOSITORY_DOCUMENT`
   evidence candidates.
6. With no question, do not activate question-driven discovery. Existing
   intent-only ranking and relation-based document behavior remain unchanged.
7. When a Story is supplied, combine question-discovered ADRs with its
   explicitly related documents. Deduplicate on canonical
   source/path/revision identity without losing eligibility provenance.
8. Do not modify public REST, MCP, or Core/AI Engine contracts.

## Technical Design

### Question propagation and relevance

- Add `question` to internal `ContextRequest`; retain source-compatible
  constructors and the existing no-question path.
- Extend the internal `RepositoryContextService`/engine build path with a
  question-aware overload. Existing overloads delegate with `null`.
- `RepositoryContextAdapter` supplies its explicit request question as this
  field while retaining intent construction, profile planning, and guidance
  unchanged.
- For the existing deterministic evidence ranker, use a nonblank explicit
  question as its semantic-relevance query. If no question is present, retain
  the current intent objective behavior exactly. Guidance remains a separate
  relevance boost and is not concatenated into the question.

### ADR inventory and deterministic in-memory index

- Add a Core-local `AdrDocumentDiscoveryIndex`, with no database migration,
  external service, embedding, or persistent state.
- On a cache miss for `(projectId, sourceId, resolvedRevision)`, enumerate
  only direct `ADR-NNN.md` files under `docs/decisions` in the
  `SynchronizedWorkspace` already resolved for that revision.
- Sort inventory paths before processing. Do not follow symlinks or paths
  outside the workspace. Read file content only through
  `SecureRepositoryContentReader`.
- Build a compact deterministic inverted term index from complete ADR text,
  including Markdown title and body terms. Normalize case and Unicode
  deterministically, discard a fixed documented stop-word set, and compute
  deterministic document-frequency-weighted query scores. Do not use an LLM,
  embeddings, provider, status, trust, or retrieval score as authorization.
- Query only the question. Return matching canonical paths in score-descending
  order with path as the stable tie-breaker. The result set is bounded by the
  inventory safety limit; all matching paths can enter the existing document
  admission step. Do not impose a new selected-document quota.
- Keep an immutable index cache of at most two revision keys, using
  deterministic least-recently-used eviction. A request for another project,
  source, or revision cannot reuse an entry with a different key. Concurrent
  builds are serialized so only one cache-miss build mutates cache state.
- Bound index construction by at most 512 ADR paths, at most 8 MiB aggregate
  UTF-8 document text, the reader's existing per-file size and timeout limits,
  at most 1,000,000 indexed term occurrences, at most 100,000 unique terms,
  and a 60-second total construction deadline. If a bound is exceeded or a
  read is unavailable, do not publish a partial index as complete; return a
  bounded omission/diagnostic. These are discovery-index safety limits, not
  context-selection budgets.
- A cache miss (including after process restart or eviction) deterministically
  reconstructs the index from that exact pinned workspace. No repository
  content is indexed during this implementation run; tests use temporary
  local fixtures.
- The index stores only revision-keyed searchable terms and document paths,
  not authority or trusted domain knowledge. On a hit, read the selected
  document body again through `SecureRepositoryContentReader` at the pinned
  workspace revision. The repository body remains the evidence source.

The bounded cold-build cost is one inventory pass plus one secure read of each
eligible ADR, capped as above; a warm query performs only term tokenization and
inverted-index lookup and does not traverse or read ADR bodies. Index size is
bounded by the path, aggregate-text, and two-cache-entry limits.

### Candidate and evidence integration

- Extend `DocumentBodyCollector` to run question-driven discovery when a
  question exists even if `analysisContext.engineeringStories()` is empty.
- Preserve the existing current-Story read and explicit one-hop ADR/Story/
  roadmap references unchanged when a Story is present.
- Merge question matches into the existing `DocumentCandidate` collection.
  Use question-match relevance only to order question-discovered ADRs before
  applying the existing admission limit; preserve the existing relation-only
  ordering when the question is absent.
- A question-discovered ADR becomes candidate evidence only after the
  existing secure pinned body read succeeds. Create the same canonical
  `document:{sourceId}:{normalizedPath}@{revision}` reference and
  `HUMAN_AUTHORED` repository-document provenance as the relation-based path.
- Preserve document status parsing, event behavior, evidence-type
  classification, `DocumentBudgetPolicy`, context selection, adaptive
  selection, complementary allocation, Knowledge Floor, projection, and
  grounding allow-list behavior.
- A discovered candidate is not guaranteed to be admitted, selected, retained
  after allocation, projected, or provider-visible.
- No special ADR-006, ADR-067, or historical-observation identifiers or
  question terms may be hard-coded.

## Invariants

- Project authorization and project isolation are enforced before discovery.
- Exactly one unambiguous repository source and one immutable revision scope
  govern inventory, indexing, body reads, references, and context evidence.
- A missing/ambiguous scope fails closed; there is no HEAD or cross-source
  fallback.
- Index identity includes project, source, and full resolved revision.
- Index terms are deterministic discovery metadata and never a truth,
  freshness, trust, status, relevance authority, or grounding grant.
- Citable evidence requires body materialization and the exact canonical
  reference in Core's existing grounding allow-list.
- ADR bodies remain human-authored documentary evidence; no Decision,
  Insight, proposal, or trusted knowledge is created or promoted.
- The initial context snapshot remains immutable after construction.
- No question means no question-driven discovery and preserves current
  behavior.
- Story-linked collection remains available under the existing
  relationship-based rules.
- Existing document and context budgets are unchanged; no Knowledge Floor,
  adaptive selection, or complementary-allocation changes.
- Java/Core remains authoritative. Python receives only the existing
  authorized immutable projection.
- Stories 0200–0206 retain their scopes, acceptance criteria, and gates.

## Scope

### In scope

- Explicit nullable question propagation through internal Java context
  construction and deterministic ranking.
- Deterministic bounded ADR inventory/index and revision-scoped in-memory
  lifecycle.
- Question-discovered ADR candidate production and integration into the
  existing document/context pipeline.
- Provider-free tests using local temporary ADR fixtures.
- Bounded diagnostics for incomplete/failed index construction.

### Out of scope

- Documents other than repository ADR Markdown.
- New public REST, MCP, Core/AI Engine, or provider contracts.
- Lexical/vector collector activation, embeddings, RRF changes, or
  `retrieval_documents` indexing.
- Persistent index, database migrations, new infrastructure, general RAG,
  external search, or LLM reranking.
- Real project repository indexing or refresh during this Story's validation.
- Changes to public budgets, document-selection budget, Knowledge Floor,
  adaptive selection, complementary allocation, or grounding.
- Provider calls, new AiTasks, benchmarks, Q1 campaigns, new harnesses,
  deployment, or live product claims.
- Changes to Story 0184 or closure of the Agent Response Reliability Epic.

## Acceptance Criteria

### Question and no-question behavior

1. `ContextRequest` and the internal engine path expose the explicit question
   independently of `UserGuidance`.
2. Existing constructors/callers compile and produce the same behavior as
   before when no question is supplied.
3. Two different questions with identical intent, profile, and guidance
   produce question-specific ADR discovery and semantic relevance outcomes.
4. A no-question request does not build/query the ADR index and preserves
   existing intent-only ranking.

### Discovery and integration

5. A request with no Engineering Story discovers relevant ADRs from content
   terms even when the filename and ADR number do not contain the query terms.
6. Fixtures containing multiple unrelated ADRs show that only query-matching
   ADRs enter the discovered candidate set; discovery does not inject every
   indexed ADR.
7. Relevant discovered ADRs can pass through the existing admission,
   selection, and projection path with usable body content, subject to its
   existing budgets and policies.
8. A Story's explicitly referenced ADR remains discoverable and citable at the
   pinned revision; relation-only behavior and ordering remain unchanged.
9. If a document is discovered by both routes, one canonical candidate is
   emitted and diagnostics retain both eligibility reasons.
10. A discovered-but-not-selected ADR remains unselected when existing
    ranking, diversity, or budgets exclude it; no artificial quota or
    guaranteed selection is added.

### Revision, security, lifecycle, and cost

11. Tests prove project/source/revision cache-key isolation and that two
    revisions with different ADR bodies never share indexed terms or content.
12. Inventory path traversal, symlink, outside-workspace, malformed document,
    unavailable source/revision, and secure-reader failures fail closed or
    produce the documented bounded omission.
13. Index construction enforces the path count, aggregate UTF-8 byte,
    per-file, and elapsed-time bounds. An over-bound build is not cached as a
    complete index.
14. A warm query reuses its immutable `(project, source, revision)` index and
    causes no ADR body reads. A cache miss reconstructs deterministically;
    eviction and process restart do not change query results.
15. Instrumented fixture tests demonstrate the cold-build path reads no more
    than the eligible indexed ADRs once and the warm path reads zero ADR
    bodies before candidate materialization.
16. The index is in-memory/reconstructible and creates no database rows,
    embeddings, external requests, or domain knowledge.

### Trust and non-regression

17. Evidence has repository-document provenance, `HUMAN_AUTHORED`
    classification, pinned canonical reference, and resolved body content;
    relevance/index metadata alone does not enter the grounding allow-list.
18. No Decision, Insight, proposal, or validated knowledge is created.
19. Existing targeted tests for `DocumentBodyCollector`, relation extraction,
    revision resolution, ranking, adaptive selection, Knowledge Floor, and
    complementary content allocation pass unchanged.
20. All validation is provider-free and uses fixtures; no real repository
    index build or refresh occurs.

Provider-free completion establishes deterministic behavior on the fixtures
only. The Story remains pending final product acceptance until a later,
separately authorized real observation demonstrates usefulness for an actual
question without changing trust, budget, or retrieval policy.

## Dependencies and Gates

- ADR-085 is accepted.
- Stories 0200–0206 are not implementation dependencies for this in-memory
  ADR-only index. Their gates and criteria are preserved; this Story neither
  uses nor activates their indexed channels.
- Story 0184 remains open and is not a prerequisite for this initial
  question-driven candidate-discovery increment.
- Implementation is authorized by the mission, but final Story acceptance
  remains a separate human decision and requires the later product
  observation described above.

## Files Expected to Change

- `docs/decisions/ADR-085.md`
- `docs/epics/agent-response-reliability/epic.md`
- `docs/stories/0260-question-driven-bounded-adr-discovery/story.md`
- Internal Java context request/service, adapter, collector, candidate
  priority/ranking, and supporting index classes as required by the design.
- Focused backend tests for those components.

No AI Engine or public-contract files are expected to change.
