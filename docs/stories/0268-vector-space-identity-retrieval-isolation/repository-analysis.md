# Story 0268 — Repository Analysis

Reference: `origin/main` at `86311ae47e696de8080e4b991ef7c89a593961ec`.
Evidence comes from the repository only. The DevLog `get_engineering_context`
read for this intent returned no evidence sections: its context revision was
`d5a12ce5`, older than PR #257, with status `STALE` and a truncated response.
No generative Story Agent call was made.

## 1. Embedding contract (Stories 0262 and 0266)

| Location | Fact |
|---|---|
| `retrieval/client/dto/EmbeddingRequest` | `texts`, `model`, `role` (`DOCUMENT`/`QUERY`). |
| `retrieval/client/dto/EmbeddingResponse` | Carries `configured_provider`, `requested_model`, `resolved_model`, `provider_declared_model`, `identity_provenance` and `vector_space_id`. A legacy constructor synthesizes `legacy:{model}:{dims}:default-v1`. |
| `ai-engine/app/services/embedding_service.py:89` | **The AI Engine computes** `vector_space_id = f"{provider}:{resolved_model}:{dims}:{vector_space_format}"`. |
| `ai-engine/app/providers/embedding_result.py` | `vector_space_format` defaults to `default-v1`. Gemini sets `asymmetric-search-text-v1`. |
| `ai-engine/app/providers/gemini_embeddings.py` | Requested model `gemini-embedding-2`, resolved model `models/gemini-embedding-2`, provenance `REQUEST_TARGET`, 1536 dimensions. |
| `ai-engine/app/providers/openai.py` | `resolved_model` is the provider-declared model, or the request target when the provider declares none. Profile `default-v1`. |
| `retrieval/client/RestEmbeddingClient.java:50-60` | Rejects null identity fields, `dims != 1536`, a `requested_model` mismatch and non-finite values. **Does not compare provider, resolved model or profile with any expectation.** |

Gap: the profile reaches Core only inside the `vector_space_id` string.
Deriving identity in Core requires an explicit field (an additive
`vector_space_profile`).

## 2. Persistence

| Object | Identity columns today |
|---|---|
| `retrieval_documents` (V83, V98) | `embedding vector(1536)`, `embedding_model VARCHAR(100)` (requested model), `index_generation_id`, `source_revision`. A global HNSW cosine index. |
| `retrieval_documents.metadata.embeddingIdentity` | 0266 JSONB copy of the response identity, including the Python `vectorSpaceId`. Not indexed, not filtered. |
| `retrieval_adr_index_coverage` (V98) | `generation_id`, `target_revision`, `embedding_model`, `status`. One row per (project, source). |
| `embedding_quota_scopes` (V103) | Key `(provider, scope_id)`, independent of model. Not related to vector space. |

The last migration is `V103`. `AiUserConfigurationPostgresIntegrationTest:43`
pins the Flyway version to `"103"` and must move to `"104"`.

## 3. Write paths

- `RetrievalDocumentIndexingServiceImpl.index`: the skip condition is
  `contentHash` plus `requestedModel.equals(existing.embeddingModel)` plus
  `hasEmbedding`. On embed, it checks `requestedModel` and 1536 dimensions, then
  persists `embedding.model()` and the JSONB identity.
- `RetrievalDocumentPersistenceService.persist` delegates to
  `upsertWithEmbedding` and `updateCompatibleDocumentWithoutEmbedding`, both
  keyed on the model string.
- `AdrIndexingRunService`: `sameRun` and `acceptInventory` compare
  `coverage.embeddingModel` with `configuredModel`, which is the requested
  model string.
- `RetrievalDocumentBackfillJob` and `RetrievalIndexingQueueProcessorDelegate`
  both go through `indexingService.index`, so one change covers both.
- `markEmbeddingStaleBySourceType` (operator null-out by model) has **no
  caller** in main code. It stays untouched. D5 forbids using it for legacy
  handling.

## 4. Read paths (semantic)

| Path | Filter before `ORDER BY ... LIMIT` | Isolated? |
|---|---|---|
| `findByProjectIdAndSimilarityNative`, used by `SemanticRetrievalContextCollector.collect` (flag `devlog.retrieval.semantic.enabled`) | `project_id`, `source_type <> 'ADR_DOCUMENT'`, `status`, `embedding IS NOT NULL`, distance | **No model or identity filter: confirmed defect.** The query vector's identity is not checked either. |
| `findAdrCandidates`, used by `discoverAdrCandidates` and then `DocumentBodyCollector` (flag `adr-semantic.enabled`) | project, repository, revision, generation, `embedding_model`, joins on `COMPLETE` coverage, freshness and active source | Partially. Isolated by requested-model string only. |

`DocumentBodyCollector` (around lines 336–375) validates the canonical ADR
source ID and path, then fuses with `RetrievalFusionService.fuseReferences`
(RRF over references, no distances). Fusion and deduplication need no change
once the inputs are isolated.

## 5. Quota interaction (Story 0267)

`RestEmbeddingClient` admits through `EmbeddingQuotaScopeService`. It calls
`recordProviderFailure("INVALID_PROVIDER_RESPONSE")` for structurally invalid
responses and `recordSuccess` otherwise. An identity check placed *inside* the
client's invalid branch would count configuration mismatches as provider
failures, so D6 places it above the client. Quota keys have no model or space
input, which satisfies "identity independent of QuotaScope" by construction.

## 6. Vector index and top-K

- The image is `pgvector/pgvector:pg17` in both compose and Testcontainers.
- An HNSW index scan applies `WHERE` filters after the approximate scan. Without
  iterative scans (pgvector ≥ 0.8, `hnsw.iterative_scan`), a filtered query can
  return fewer than K rows. This is a recall risk, not an isolation risk:
  incompatible rows are still never returned.
- The installed extension version is not asserted anywhere. The plan adds a
  test that records `extversion` and enforces the top-K criterion.

## 7. Tests available for reuse

- `RetrievalDocumentPostgresIntegrationTest` already builds ADR coverage and
  vectors with `vector(f)` helpers and verifies scope isolation. It is the
  natural home for space-isolation and top-K tests.
- `SemanticRetrievalContextCollectorTest`, `RetrievalDocumentIndexingServiceTest`,
  `RestEmbeddingClientTest`, `AdrIndexingAdminServiceTest`,
  `RetrievalIndexingQueueProcessorTest`.
- AI Engine: `test_embeddings.py`, `test_gemini_embeddings.py`,
  `test_independent_embedding_provider.py`.

## 8. Related state and divergences

- Story 0266: the repository record says `IN_PROGRESS`, but DevLog canonical
  status is **`COMPLETED`** (completedAt `2026-12-01T04:19:32Z`, targetCommit
  `a836fb44`). This is a divergence that needs human reconciliation. It is not
  resolved here.
- Story 0267: `IN_PROGRESS` in both records, with no human acceptance.
- ADR-080 D11 defines `embedding_model` as "model identifier + version". It
  does not define provider, profile or space identity. D13 is proposed below.
- ADR-080 D7 (exponential backoff) versus 0267 quota suspension: a known
  follow-up recorded in the handoff. Not touched.
