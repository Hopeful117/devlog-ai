# Story 0268 — Vector Space Identity and Retrieval Isolation

## Status and workflow record

**ACCEPTED — 2026-12-01 by the human project owner.**

Prepared on 2026-12-01 from `origin/main` at
`86311ae47e696de8080e4b991ef7c89a593961ec` (PR #257 merged, which includes Stories
0266 and 0267). Repository Story number `0268` was free in the canonical DevLog
registry when this record was prepared. DevLog UUID:
`fd8c25cd-1198-42ab-a959-ede7e74fd64a`.

On 2026-12-01 the human reviewer validated the design (D1–D6), the
Implementation Plan and decision points P1–P7, which authorizes implementation.
DevLog recorded the Story as `IN_PROGRESS` with base commit `86311ae4`. After
reviewing the implementation and validation record below, the human project
owner accepted the Story on 2026-12-01. Acceptance does not authorize push,
merge, flag activation, provider activation, indexing or operational
migration; those remain separate gates.

Linked to the
[Semantic Retrieval Provider Integration Epic](../../epics/semantic-retrieval-provider-integration/epic.md)
as roadmap item 3.

Supporting artifacts:

- [Repository Analysis](repository-analysis.md)
- [Implementation Plan](implementation-plan.md)

## Goal

Guarantee that no semantic retrieval path ever compares, ranks, truncates or
fuses vectors that come from incompatible embedding spaces. Two models that
both produce 1536-dimensional vectors are not compatible by default.

Java Core becomes the explicit authority for vector-space identity. The AI
Engine reports technical facts about each embedding call. Core derives the
canonical identity from its own configuration and accepts a vector only when
the reported facts match that identity exactly.

## Problem statement (verified on `86311ae4`)

1. The project-wide semantic query
   (`RetrievalDocumentRepository.findByProjectIdAndSimilarityNative`) filters
   only on `project_id`, `source_type`, `status` and `embedding IS NOT NULL`.
   It ranks every stored vector of any model before `LIMIT`. The historical
   anomaly is **still present**.
2. The ADR path filters on the `embedding_model` column. That column stores the
   *requested* model string, not provider, resolved model, dimensions or
   embedding profile. The same request string served by two providers or two
   profiles would be treated as compatible.
3. Story 0266 introduced a `vector_space_id` on the embedding response. It is
   **computed by the AI Engine** (`embedding_service.py`), stored by Core only
   inside `metadata.embeddingIdentity` (JSONB), and never used as a filter. Core
   does not derive or verify it.
4. The project-wide query path does not validate the query embedding identity
   at all beyond the generic client checks.

## Design decisions (proposed — require human validation)

### D1 — Explicit, deterministic, Core-owned vector-space identity

A `VectorSpaceIdentity` value in Java Core consists of:

- `provider`: canonical provider name, for example `gemini` or `openai`
- `resolvedModel`: the resolved model identifier, for example
  `models/gemini-embedding-2`
- `dimensions`: `1536`, fixed by the `vector(1536)` schema
- `distanceMetric`: `cosine`, fixed by `vector_cosine_ops` and the `<=>`
  operator
- `profile`: a versioned embedding profile that names the role-specific input
  transformations, for example `asymmetric-search-text-v1` or `default-v1`

Its canonical key is `vs1:{provider}:{resolvedModel}:{dimensions}:{metric}:{profile}`.
Each component is normalized: trimmed, lower-case for provider and metric, and
the `:` character is rejected inside components. The key is
human-readable, non-secret and stable.

Core gets the **expected** identity from explicit configuration
(`devlog.retrieval.embedding.space.provider`, `.resolved-model`, `.profile`).
There are no defaults: if any value is missing, no expected space exists and
every semantic path returns empty. Lexical retrieval is unaffected.

Core derives the **observed** identity of each response from the reported
`configured_provider`, `resolved_model`, `dimensions` and a new explicit
`vector_space_profile` field. The vector is used only when the observed
identity equals the expected identity. The AI Engine's `vector_space_id` string
is kept as diagnostic metadata only. It is never the authority.

Credentials, API keys, the `EmbeddingQuotaScope` (`provider`, `scope_id`) and
the DevLog project are **not** inputs to the identity. Rotating a key or
changing the quota scope therefore never requires reindexing.

### D2 — DOCUMENT and QUERY share one identity within a profile

The role (`DOCUMENT` or `QUERY`) is not part of the identity. A profile defines
the pair of role-specific transformations as one compatible space. Gemini's
`RETRIEVAL_DOCUMENT` and `RETRIEVAL_QUERY` task inputs belong to
`asymmetric-search-text-v1`. A query vector is compatible only with documents
of the same profile. Any change to a provider adapter's role transformation
must bump the profile version. An AI Engine golden test pins the
transformation to its profile.

### D3 — Incompatible identity change requires a new generation

- **ADR channel:** coverage records the `vector_space_id` of its generation.
  When the expected identity differs from the coverage identity, the next
  authorized indexing run creates a new generation, exactly as a revision change
  does today. Until it reaches `COMPLETE`, ADR semantic retrieval returns empty
  and lexical retrieval continues.
- **Project-wide channel (Insight, Story, Decision):** this channel has no
  generations. A row whose `vector_space_id` differs from the expected identity
  is excluded from retrieval and re-embedded by the next authorized backfill.
  The "unchanged content" skip requires the same content hash **and** the same
  `vector_space_id`. Introducing generations for this channel is out of scope.

### D4 — Isolation before ranking and top-K on every semantic path

Every vector query restricts `vector_space_id = :expected` in the SQL `WHERE`
clause, alongside the existing project, scope and status pre-filters, before
`ORDER BY distance` and `LIMIT`. A query never returns fewer compatible
candidates because incompatible vectors were nearer. This is enforced by an
integration test (see the acceptance criteria). RRF fusion and canonical ADR
deduplication stay unchanged, because they receive only isolated candidates.

### D5 — Unproven historical vectors are excluded, not deleted or attributed

Migration `V104` adds nullable `vector_space_id` columns and does **not**
backfill them. That includes rows that carry 0266's JSONB
`embeddingIdentity.vectorSpaceId`, because that value was never verified by
Core. Rows with `NULL` identity never match a filter and stay in place until an
authorized reindex replaces them. Nothing is deleted. A `NOT VALID` check
constraint makes every **new** write of a non-null embedding carry an identity,
without rewriting legacy rows.

### D6 — Identity mismatch is not a quota event

An identity mismatch is a configuration or contract error, not a provider
failure. The quota gate records the call outcome as it does today: a successful
provider response is a quota success. The identity check runs above the client:

- **Indexing:** the document fails as `EMBEDDING_FAILED` and is not persisted.
- **Query:** the semantic channel returns empty and lexical retrieval
  continues.

This preserves Story 0267's quota semantics without change.

## Requirements

1. Add a Core `VectorSpaceIdentity` value and a single resolver that both
   derives the expected identity from configuration and verifies responses.
   Every indexing and query path uses this one resolver.
2. Add an additive `vector_space_profile` field to the AI Engine embedding
   response. Its value comes from each provider's existing
   `vector_space_format`. The AI Engine keeps its current validation and gains
   no corpus, identity or retrieval authority.
3. Persist `vector_space_id` on `retrieval_documents` and
   `retrieval_adr_index_coverage` (migration `V104`).
4. Filter every semantic query by the expected `vector_space_id` before ranking
   and top-K.
5. Base the ADR coverage "same run" check, inventory acceptance and the
   indexing skip on `vector_space_id`. Keep `embedding_model` for provenance
   and backward compatibility.
6. Validate the identity of the query embedding in both collector paths
   (project-wide and ADR) before any vector query.
7. Keep all semantic, indexing and backfill flags disabled by default.
8. Make no change to RRF weights, ranking, the quota policy, chunking or
   provider selection.

## Acceptance Criteria

1. With two spaces that share dimensions (same requested model string,
   different provider or profile), the project-wide and ADR queries return only
   rows of the expected space.
2. **Top-K isolation:** with `N ≥ K` incompatible vectors nearer to the query
   than `K` compatible vectors, a query with `LIMIT K` returns exactly the `K`
   compatible vectors (PostgreSQL 17 with pgvector, Testcontainers).
3. Rows with `NULL` `vector_space_id`, including rows that carry 0266 JSONB
   identity metadata, are never returned. They remain present after migration.
4. A response whose provider, resolved model, dimensions or profile differs
   from the expected identity is not persisted, and the query falls back to
   lexical retrieval. The quota state is unchanged by the mismatch.
5. The identity is unaffected by credentials, quota provider and quota
   scope. Changing `RETRIEVAL_EMBEDDING_QUOTA_SCOPE` or the API key does not
   change the expected `vector_space_id`.
6. A changed expected identity causes a new ADR generation on the next
   authorized run. The previous coverage is not reported `COMPLETE` for the new
   identity.
7. The indexing skip re-embeds a row whose content hash is unchanged but whose
   `vector_space_id` differs.
8. A missing space configuration disables every semantic path without error.
9. `DOCUMENT` and `QUERY` responses of the same profile yield the same identity.
   A changed role transformation without a profile bump fails the AI Engine
   golden test.
10. Flyway migrates cleanly through `V104` on PostgreSQL 17 with pgvector.
    Existing semantic, quota and retrieval tests stay green.
11. No real Gemini call, real embedding, ingestion, operational migration,
    billing change, deployment or flag activation occurs.

## Out of scope

- Document chunking, ADR indexing activation, Free Tier activation and
  functional evaluation (Epic items 4–6).
- Introducing generations for the project-wide channel.
- Changing RRF weights, ranking, retry or quota policy.
- Residual Stories 0264/0265 anomalies.
- Deleting or rewriting legacy vectors.

## Governing decisions

- ADR-006 and ADR-067 (Core authority, AI Engine boundary).
- ADR-080 D2, D4, D5, D10 and D11. A proposed amendment that adds
  **D13 — Vector space identity** is described in the Implementation Plan and
  requires human acceptance.
- Stories 0262, 0263, 0266 and 0267.

## Implementation and validation record (2026-12-01)

Technical validation preceded and informed the human acceptance recorded above.

Implemented as planned (D1–D6, P1–P7):

- Core: `retrieval/space/VectorSpaceIdentity`, `VectorSpaceProperties`,
  `VectorSpaceIdentityResolver` and `VectorQueryIsolation`. The identity check
  runs in the indexing service and in both collector paths. ADR generations
  (`AdrIndexingRunService`) and persistence are bound to `vector_space_id`.
- Migration `V104__add_vector_space_identity.sql`: nullable columns, no
  backfill, `NOT VALID` check, and space-aware partial indexes.
- AI Engine: additive `vector_space_profile` field;
  `GEMINI_VECTOR_SPACE_PROFILE` pinned by a golden test.
- ADR-080 amendment D13 records the decision.
- Configuration: `devlog.retrieval.embedding.space.*` are empty by default, so
  every semantic path stays empty. No flag was enabled.

Validation (Testcontainers `pgvector/pgvector:pg17`, with mocked embedding
clients only):

- Backend `./backend/mvnw -pl backend -am clean verify -B`: **2,131 tests,
  0 failures, 0 errors, 2 skipped**; JaCoCo checks met.
- MCP `./backend/mvnw -pl mcp-server -am verify -B`: **179 tests, 0 failures**;
  coverage checks met.
- AI Engine `python -m pytest -q`: **1,095 passed**.
- AC2 top-K: with 80 nearer incompatible vectors and the planner forced onto
  HNSW (`enable_seqscan = off`), `LIMIT 3` returned exactly the 3 compatible
  vectors. The installed pgvector is `0.8.7`, so the strategy is
  `ITERATIVE_SCAN`.
- Frontend: not run; no frontend file or shared frontend contract changed.

Not validated:

- No real provider call, real embedding, ingestion, operational migration or
  deployment was performed (constraints of this mission).
- Behaviour on a pgvector version below 0.8, where the exact-scan fallback
  applies, is covered by unit tests only.
- A full first-run backend verify was interrupted by a client crash and rerun
  from the start; the results above come from the complete rerun.
