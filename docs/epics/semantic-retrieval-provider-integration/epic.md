# Epic — Semantic Retrieval Provider Integration

## Status

**PROPOSED — HUMAN REVIEW REQUIRED.**

This Epic records the approved product direction and proposed delivery
roadmap. It does not authorize implementation, operational provider
activation, billing changes, indexing, deployment, or Epic acceptance.
Each Engineering Story retains its own review and implementation gates.

## Product goal

Enable DevLog AI to use an explicitly configured embedding provider for
semantic retrieval while keeping retrieval authority and provider-independent
contracts in Java Core. The initial product scope is internal development and
internal use of DevLog AI; distribution to third-party users is out of scope.

The provider integration must be independently configurable from the
generation provider. ChatGPT OAuth remains the generation provider and is not
an embedding provider. No automatic provider fallback is permitted.

## Scope

- Add a provider-specific implementation behind the existing stateless AI
  Engine embedding endpoint and provider-independent Core client contract.
- Preserve Java Core authority over document/query role, corpus selection,
  permissions, budgets, revisions, indexing, retrieval and context creation.
- Initially index and retrieve ADR documents only, reusing the existing
  source-scoped ADR indexing pipeline, pgvector projection and hybrid retrieval.
- Keep lexical retrieval available and semantic/indexing flags disabled by
  default.
- Make provider/model identity and vector-space compatibility explicit before
  any provider-backed indexing or retrieval is enabled.
- Provide bounded quota/error behavior and deterministic document preparation
  before controlled operational use.

## Out of scope

- Third-party distribution or offering a Gemini-backed API Client to users.
- Enabling billing, accepting paid-tier use, or claiming that application
  configuration guarantees zero charges.
- Automatic fallback to OpenAI, paid Google service, or another provider.
- Replacing ChatGPT OAuth for generation.
- Python-side corpus access, retrieval, authorization, indexing or context
  construction.
- Indexing Stories, Insights, Decisions, commits, Facts or general repository
  content in this Epic's initial scope.
- Implementing or repairing residual findings from Stories 0264/0265.

## Architectural invariants

1. Java Core remains authoritative for corpus, role (`DOCUMENT` or `QUERY`),
   source/project authorization, budgets, revisions, chunking, retrieval and
   context construction.
2. The AI Engine remains repository-blind and performs only provider
   authentication, HTTP adaptation, response validation and provider-error
   normalization.
3. The internal embedding contract is provider-agnostic. Google request fields,
   task names and text instructions are translated inside the AI Engine
   adapter.
4. Provider/model/vector-space identity is explicit. Vectors from incompatible
   model spaces must never be compared or fused.
5. Provider failures do not silently select another provider. Lexical retrieval
   remains the safe fallback at the Core retrieval boundary.
6. Every operational flag remains disabled by default; no Story in this Epic
   alone authorizes a live call, actual indexing, deployment, or billing change.
7. Google Free Tier operational activation is a separate approval gate. This
   Epic does not assert that a no-billing configuration guarantees no charges
   or settles Google terms/data-processing questions.

## Proposed Engineering Stories

1. [Story 0266 — Gemini Embedding Provider and Explicit Retrieval Role](../../stories/0266-gemini-embedding-provider-explicit-retrieval-role/story.md)
2. [Story 0267 — Durable Embedding Quota Suspension](../../stories/0267-durable-embedding-quota-suspension/story.md)
3. [Story 0268 — Vector Space Identity and Retrieval Isolation](../../stories/0268-vector-space-identity-retrieval-isolation/story.md)
   (accepted 2026-12-01; semantic paths remain disabled).
4. [Story 0269 — Deterministic Document Chunking and Controlled ADR Indexing](../../stories/0269-deterministic-adr-chunking-controlled-indexing/story.md)
   (accepted 2026-12-01; ADR indexing remains disabled).
5. [Story 0270 — Controlled Free-Tier Activation and ADR Indexing](../../stories/0270-controlled-free-tier-activation-adr-indexing/story.md)
   (accepted 2026-12-02; 85 ADRs indexed on the Gemini Free tier with no
   billing, ADR semantic retrieval on, project-wide semantic retrieval off).
6. [Story 0271 — ADR Semantic Channel Revision Alignment and Diagnostics](../../stories/0271-adr-semantic-channel-revision-diagnostics/story.md)
   (accepted and validated live 2026-12-02; closes gap G10: the ADR semantic channel is
   silently empty when the analysis revision differs from the index coverage
   revision).
7. [Story 0272 — ADR Hybrid Retrieval Functional Evaluation](../../stories/0272-adr-hybrid-retrieval-evaluation/story.md)
   (accepted 2026-12-02: semantic alone recall@5 0.94 vs lexical 0.38 on
   paraphrases, but hybrid 0.29; pre-registered verdict `LEXICAL_SUFFICIENT`;
   finding: composition bottleneck, see
   `docs/evaluation/story-0272-adr-hybrid-retrieval-report.md`).
8. [Story 0273 — ADR Hybrid Retrieval Composition](../../stories/0273-adr-hybrid-composition/story.md)
   (accepted 2026-12-02: paraphrase hybrid recall@5 0.29 → 0.65 on the frozen
   set, 0.75 vs lexical 0.625 on an 8-question held-out set; RRF fed with the
   lexical top 3 and a 0.30 semantic floor; remaining limit: the Compose
   document budget admits 1–2 ADRs, see
   `docs/evaluation/story-0273-adr-hybrid-composition-report.md`).
9. [Story 0274 — ADR Document Budget Allocation](../../stories/0274-adr-document-budget-allocation/story.md)
   (accepted 2026-12-02: no unrelated Story for question-only requests and a
   fair share of the document budget; frozen paraphrase hybrid recall@5
   0.65 → 0.861, held-out 0.75 → 0.9375, 0 `BUDGET_EXHAUSTED`, see
   `docs/evaluation/story-0274-adr-document-budget-report.md`).
10. [Story 0275 — ADR Lexical Relevance Cut-off](../../stories/0275-adr-lexical-relevance-cutoff/story.md)
   (accepted 2026-12-02: lexical ADR hits must cover half of the question's
   terms when the semantic channel ran; frozen paraphrase recall@5
   0.861 → 0.931, negative false positives 1.0 → 0.5, confirmed on a new
   held-out set; MRR cost recorded, see
   `docs/evaluation/story-0275-adr-lexical-cutoff-report.md`).
11. [Story 0276 — ADR Chunk-Aware Excerpts](../../stories/0276-adr-chunk-aware-excerpts/story.md)
   (Phase A merged and kept in production by owner decision 2026-12-03; D5
   not met: frozen section delivered@5 0.294 → 0.471, but held-out v2
   1.0 → 0.875; a follow-up Story covers the remaining limits, see
   `docs/evaluation/story-0276-adr-chunk-excerpts-report.md`).
12. [Story 0277 — ADR Excerpt Allocation with Chunk 0](../../stories/0277-adr-excerpt-allocation/story.md)
   (Phase A merged; D4 not met on the new held-out v3, where D1 delivers
   0.385 vs 0.538 for the Story 0276 rule. D1 kept in production by owner
   decision on 2026-12-03, since the two rules are within one pair over 38. See
   `docs/evaluation/story-0277-adr-excerpt-allocation-report.md`).
13. [Story 0278 — ADR Semantic Fusion Weight](../../stories/0278-adr-semantic-fusion-weight/story.md)
   (accepted 2026-12-03. The ADR fusion uses semantic weight 1.5 and lexical
   weight 1.0, and D3 is met:
   - held-out v4: paraphrase recall 0.917, unchanged; MRR 0.486 → 0.618;
   - held-out v3: recall 0.769 → 1.0;
   - frozen: recall 0.931 → 0.944; sections delivered 0.471 → 0.529.
   Recorded cost: lexical-only ADRs are admitted only after semantic hits. See
   `docs/evaluation/story-0278-adr-semantic-fusion-weight-report.md`).
14. [Story 0279 — ADR Excerpt Best Chunk First](../../stories/0279-adr-excerpt-best-chunk-first/story.md)
   (accepted 2026-12-03. S4 with near-tie distance 0.007 is retained; on
   held-out v5, admission was 15/16 and sections delivered were 9/16. Z10 is
   an admission miss; Z02 and other section misses remain documented. The
   near-tie branch is supported by only two diagnosis cases. See
   `docs/evaluation/story-0279-adr-excerpt-best-chunk-first-report.md`).
15. [Story 0280 — DevLog Agent End-to-End Functional Validation](../../stories/0280-devlog-agent-e2e-functional-validation/story.md)
    (bounded Phase B campaign completed 2026-12-04; global verdict
    `INCONCLUSIVE`; human acceptance pending. One of eight first answers met
    the approved functional threshold. Truncated/stale operation context leaves
    attribution and proof quality insufficient; see the Story for its frozen
    decision rule and evidence limits.)

Stories 0266 and 0267 are materialized and merged to `main` through PR #257
(`86311ae4`). Their implementation and current technical validation are
recorded in their Story artifacts. The human project owner accepted both on
2026-12-01; the repository and DevLog both record them as accepted/completed.
Story 0270 separately records controlled indexing of 85 ADRs and ADR semantic
retrieval activation, with project-wide semantic retrieval off; current
operational flags must be verified rather than inferred from these historical
records. Story 0268 found that the project-wide semantic query was not isolated
by model or vector space; it implements Core-owned vector-space identity and
pre-ranking isolation (ADR-080 D13) and is accepted. Story 0279 is accepted in
the repository; the canonical registry last reported `REGISTERED`, and a
completion attempt returned a mapped Core 409. Repository lifecycle code
requires `IN_PROGRESS` before completion. Its post-attempt status remains
unverified because the DevLog MCP server was unavailable during the authorized
regularization attempt. Do not infer that the regularization has completed.
Story 0280's bounded Phase B campaign has completed with a global
`INCONCLUSIVE` verdict; human acceptance remains pending. Do not infer a
positive maturity or deployment decision from the campaign. Any remaining
roadmap placeholders retain their deferred requirements, sequencing details
and acceptance criteria until their dependencies and evidence are reviewed.

## Dependencies and gates

- Reuse ADR-080's additive semantic channel, Python stateless embedding
  boundary, pgvector projection, provenance and RRF; this Epic does not replace
  those decisions.
- Reuse Story 0262's independent embedding-provider configuration and
  `/api/v1/embeddings` endpoint.
- Reuse Story 0263's source-scoped, non-mutating ADR inventory and durable
  indexing pipeline.
- Story 0266 establishes the provider/role/error contract but does not enable
  indexing or retrieval.
- Story 0267 establishes durable provider-scope quota suspension and bounded
  recovery, but does not enable indexing or retrieval.
- Later work must establish vector-space isolation and deterministic chunking
  before controlled indexing.
- Story 5 requires a separate human decision on operational Free Tier
  activation, data handling/terms and the no-billing constraint. If those
  constraints cannot be demonstrated, do not activate the provider.
- Story 6 requires an authorized controlled evaluation after the prior gates;
  it does not itself authorize provider activation.

## Epic completion criteria — proposed

- The first implementation and subsequent Stories are individually accepted
  against their approved acceptance criteria.
- ADR-only indexing and retrieval remain source-scoped, provenance-preserving,
  model-isolated and disabled unless explicitly authorized.
- Quota conditions cannot cause an automatic paid-provider fallback or retry
  loop; durable quota suspension preserves queued work and the lexical path
  remains usable.
- Any operational Free Tier use has a distinct recorded approval and verified
  terms/data-handling basis; no billing is enabled.
- Hybrid retrieval quality is assessed through a controlled, reproducible
  evaluation before any broader product claim.

## References

- [ADR-080 — Hybrid Retrieval Architecture](../../decisions/ADR-080.md)
- [Story 0262 — Independent Embedding Provider Configuration](../../stories/0262-independent-embedding-provider-configuration/story.md)
- [Story 0263 — Source-Scoped Non-Mutating ADR Indexing](../../stories/0263-source-scoped-non-mutating-adr-indexing/story.md)
- [Google Gemini Embeddings](https://ai.google.dev/gemini-api/docs/embeddings)
- [Google Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing)
- [Google Gemini API terms](https://ai.google.dev/gemini-api/terms)
