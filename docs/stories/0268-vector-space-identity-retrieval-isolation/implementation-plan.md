# Story 0268 — Implementation Plan

**PROPOSED. Not authorized.** Implementation starts only after human
validation of the Story design (D1–D6) and of this plan.

## 1. Core identity model

1. Add `retrieval/space/VectorSpaceIdentity` (record) with:
   - `canonicalKey()` producing
     `vs1:{provider}:{resolvedModel}:{dims}:{metric}:{profile}`
   - component validation (non-blank, no `:`, provider and metric lower-cased)
2. Add `retrieval/space/VectorSpaceProperties`
   (`devlog.retrieval.embedding.space.provider|resolved-model|profile`), with
   **no defaults**. Add commented placeholders to `application.properties`
   (`RETRIEVAL_EMBEDDING_SPACE_*`).
3. Add `retrieval/space/VectorSpaceIdentityResolver`:
   - `Optional<VectorSpaceIdentity> expected()`: empty when the configuration is
     incomplete
   - `Optional<VectorSpaceIdentity> observed(EmbeddingResponse)`: built from
     `configuredProvider`, `resolvedModel`, `dimensions` and
     `vectorSpaceProfile`, with the metric fixed to `cosine`
   - `boolean compatible(EmbeddingResponse)`: `expected` equals `observed`
   The resolver takes no credential or quota inputs, so independence holds by
   construction.

## 2. AI Engine (additive only)

1. Add `vector_space_profile: str` to `app/schemas/embedding.py`
   `EmbeddingResponse`, set from `result.vector_space_format` in
   `embedding_service.py`. Keep `vector_space_id` unchanged.
2. Add a golden test: Gemini `DOCUMENT` and `QUERY` request bodies are pinned
   to `asymmetric-search-text-v1`. A changed transformation must change the
   profile.
3. No new authority, no corpus access, no provider calls in tests (mocked HTTP
   only).

## 3. Core client and DTO

1. Add `@JsonProperty("vector_space_profile") String vectorSpaceProfile` to the
   `EmbeddingResponse` record. The legacy constructor sets `default-v1`.
2. `RestEmbeddingClient` requires `vectorSpaceProfile` to be non-null (a
   structural check that stays in the existing invalid branch). **No identity
   comparison in the client** (D6).

## 4. Migration `V104__add_vector_space_identity.sql`

```sql
ALTER TABLE retrieval_documents ADD COLUMN vector_space_id VARCHAR(255);
ALTER TABLE retrieval_adr_index_coverage ADD COLUMN vector_space_id VARCHAR(255);

ALTER TABLE retrieval_documents
  ADD CONSTRAINT ck_retrieval_documents_embedding_space
  CHECK (embedding IS NULL OR vector_space_id IS NOT NULL) NOT VALID;

DROP INDEX idx_retrieval_documents_adr_scope;
CREATE INDEX idx_retrieval_documents_adr_scope ON retrieval_documents
  (project_id, source_repository_id, source_revision, index_generation_id,
   vector_space_id, source_id)
  WHERE source_type = 'ADR_DOCUMENT' AND status = 'CURRENT' AND embedding IS NOT NULL;

CREATE INDEX idx_retrieval_documents_project_space ON retrieval_documents
  (project_id, vector_space_id)
  WHERE source_type <> 'ADR_DOCUMENT' AND status = 'CURRENT' AND embedding IS NOT NULL;
```

- No data backfill. Legacy rows keep `NULL` and are excluded (D5).
- `NOT VALID` enforces the check on new writes only. Legacy rows go through
  re-embed via the upsert, which sets `vector_space_id`.
- The migration is purely additive. Roll forward only, consistent with existing
  practice. Applied only in Testcontainers; **no operational database
  migration**.
- Update `AiUserConfigurationPostgresIntegrationTest` from `"103"` to
  `"104"`.

## 5. Write paths

1. `RetrievalDocumentRepository`:
   - `findExistingIndexState` also returns `vectorSpaceId`
   - `upsertWithEmbedding` and `updateCompatibleDocumentWithoutEmbedding`
     bind `vector_space_id`. The latter additionally requires
     `vector_space_id = :vectorSpaceId`.
2. `RetrievalDocumentIndexingServiceImpl.index`:
   - no expected identity → `EMBEDDING_FAILED` (or a new `SPACE_UNCONFIGURED`
     result if reviewers prefer); no call is made
   - skip only when the content hash **and** `vectorSpaceId` match the expected
     identity
   - after embedding, `resolver.compatible(response)` must be true, otherwise
     `EMBEDDING_FAILED` and nothing is persisted
   - persist `expected.canonicalKey()`
3. `AdrIndexingRunService`: `sameRun` and `acceptInventory` compare
   `coverage.vectorSpaceId` with the expected key. A new generation stores the
   key. `RetrievalAdrIndexCoverage` gains the field.

## 6. Read paths

1. `findByProjectIdAndSimilarityNative`: add
   `AND vector_space_id = :vectorSpaceId`. The default method gains the
   parameter.
2. `findAdrCandidates`: add `AND d.vector_space_id = :vectorSpaceId` and the
   join `c.vector_space_id = d.vector_space_id`. Keep `embedding_model` as is.
3. `SemanticRetrievalContextCollector`:
   - `collect`: return empty if there is no expected identity. Verify the query
     response with `resolver.compatible` before querying, then pass the key.
   - `discoverAdrCandidates`: coverage must match the expected key (in addition
     to revision and status). Verify the query response, then pass the key.
4. Top-K guarantee: run each vector query in a transaction with
   `SET LOCAL hnsw.iterative_scan = strict_order` when the installed pgvector
   supports it (checked once via `pg_extension.extversion`). Otherwise use an
   exact (non-index) scan for the filtered query. This is decision point **P4**
   below. The integration test enforces the criterion either way.

## 7. ADR amendment (proposed)

Add **ADR-080 D13 — Vector space identity** (an amendment, not a new ADR):
the identity definition (D1), Core authority, profile semantics (D2), the
pre-ranking filter (D4) and exclusion of unproven vectors (D5). Also clarify
D11: `embedding_model` remains provenance and is not compatibility. This is
written only after human acceptance of the design.

## 8. Test strategy

All tests use mocked or fake embedding clients and Testcontainers
`pgvector/pgvector:pg17`. No live provider.

| Level | Test | Criterion |
|---|---|---|
| Unit | `VectorSpaceIdentityTest`: canonical key, normalization, rejection of `:` or blank, equality, no credential or quota input | AC5, AC9 |
| Unit | `VectorSpaceIdentityResolverTest`: expected empty when partially configured; observed from response; mismatch per component | AC4, AC8 |
| Unit | `RetrievalDocumentIndexingServiceTest`: skip versus re-embed on space change; mismatch not persisted; unconfigured → no call | AC4, AC7, AC8 |
| Unit | `SemanticRetrievalContextCollectorTest`: both paths pass the key; mismatching query → empty; unconfigured → empty | AC1, AC4, AC8 |
| Unit | `AdrIndexingAdminServiceTest` / run service: changed key → new generation | AC6 |
| Unit | `RestEmbeddingClientTest`: missing profile → invalid; mismatch does not reach quota failure | AC4 |
| Integration | `RetrievalDocumentPostgresIntegrationTest`: two spaces with the same model string and dimensions; **top-K with nearer incompatible vectors**; `NULL` legacy rows with JSONB identity excluded and still present; ADR coverage join on space; records `extversion` | AC1, AC2, AC3, AC10 |
| Integration | Flyway through V104; version assertion updated | AC10 |
| Integration | Quota scope integration: mismatch leaves the `embedding_quota_scopes` state `AVAILABLE` | AC4 |
| AI Engine | `test_embeddings.py`: `vector_space_profile` present; `test_gemini_embeddings.py`: golden role transformation → profile | AC9 |

Commands (focused first, then broad):

```bash
./backend/mvnw -pl backend test -Dtest='VectorSpaceIdentity*Test,RetrievalDocumentIndexingServiceTest,SemanticRetrievalContextCollectorTest,RestEmbeddingClientTest,AdrIndexingAdminServiceTest,RetrievalDocumentPostgresIntegrationTest,AiUserConfigurationPostgresIntegrationTest'
cd ai-engine && python -m pytest tests/test_embeddings.py tests/test_gemini_embeddings.py -v
./backend/mvnw -pl backend -am clean verify -B
./backend/mvnw -pl mcp-server -am verify -B
cd ai-engine && python -m pytest -q
```

The frontend is unaffected. It is not run unless shared contracts change.

## 9. Operational constraints

All flags stay disabled. No space configuration is added to compose or prod
properties. No Gemini call, no real embeddings, no ingestion, no operational
migration, no deployment, no push or merge without separate authorization.

## 10. Decision points for human validation

- **P1 (D1):** Core derives identity from its own configuration and verifies
  reported facts. The AI Engine `vector_space_id` becomes diagnostic only.
  *Recommended.*
- **P2 (D5):** Do not backfill `vector_space_id` from 0266 JSONB metadata, and
  exclude all legacy vectors. *Recommended:* the JSONB value was never
  Core-verified, and the flags were disabled.
- **P3:** Use a dedicated `vector_space_id` column (readable key) rather than a
  digest or JSONB. *Recommended:* indexable and auditable.
- **P4:** Top-K enforcement: iterative HNSW scan when available, otherwise an
  exact scan. *Recommended,* given ADR-only volumes.
- **P5 (D3):** The project-wide channel stays generation-less, using exclusion
  plus re-embed in place. *Recommended:* generations for it are a separate
  Story.
- **P6:** Record the change as an ADR-080 D13 amendment rather than a new
  ADR. *Recommended.*
- **P7 (D6):** Identity mismatch is not recorded as a quota failure.
  *Recommended.*
