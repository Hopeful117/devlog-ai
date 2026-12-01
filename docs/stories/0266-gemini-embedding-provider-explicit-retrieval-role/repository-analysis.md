# Repository Analysis — Story 0266

## Scope and evidence

This is the approved baseline analysis for Gemini embedding provider and
explicit retrieval role implementation. The repository base is
`d8640d7eb5e68b27234f51892777ad3559c88cbe` on
`feature/gemini-semantic-retrieval`. It was approved by the human on
2026-12-01 with D1–D3 recorded in the canonical Story. No Story Agent,
external provider call, indexing, or operational activation was performed.

## Existing AI Engine contract

- `ai-engine/app/api/embeddings.py` exposes the existing stateless
  `/api/v1/embeddings` endpoint and delegates to `EmbeddingService`.
- `ai-engine/app/schemas/embedding.py` currently accepts `texts` and `model`;
  it has no document/query role.
- `ai-engine/app/services/embedding_service.py` calls an `EmbeddingProvider`
  protocol and derives dimensions from the first vector. It currently returns
  the requested model string and does not validate result count, each vector's
  dimension, finite values or provider-reported identity.
- `ai-engine/pyproject.toml` already declares both `httpx` and
  `google-genai`. The proposed implementation can use the existing `httpx`
  dependency; this Story must not install or add an SDK dependency.
- `ai-engine/app/core/config.py` and
  `ai-engine/app/core/dependencies.py:get_embedding_service` support independent
  OpenAI provider/key settings from Story 0262. Explicit selection currently
  supports only `openai`; ChatGPT OAuth remains unavailable for embeddings.
- `ai-engine/app/providers/openai.py` implements the provider-side embedding
  call. The generation provider factory is separate and must remain unchanged.
- The endpoint maps `EmbeddingProviderUnavailable` to HTTP 503; no stable
  provider-neutral error taxonomy currently distinguishes quota, auth, invalid
  input, transient failure and invalid response.

## Existing Core contract and retrieval

- `backend/.../retrieval/client/RestEmbeddingClient.java` calls the same
  internal endpoint using an `EmbeddingRequest` of texts/model and maps
  `EmbeddingResponse` (vectors/model/dimensions).
- `EmbeddingClientProperties` provides timeout and default model; current
  default is `text-embedding-3-small`.
- `RetrievalDocumentIndexingServiceImpl` and
  `SemanticRetrievalContextCollector` require 1536 dimensions.
- ADR indexing and semantic retrieval are already separate Core paths;
  the semantic channel and source-scoped ADR indexing flags are disabled by
  default in `backend/src/main/resources/application.properties`.
- The existing durable queue retries failed embeddings up to three attempts.
  Durable quota suspension is not present and belongs to a later Story.
- `retrieval_documents` uses `vector(1536)`, records `embedding_model`, and ADR
  coverage is model-scoped. The broader non-ADR semantic query path does not
  consistently isolate by embedding model; correct vector-space isolation is a
  separate later Story and semantic use here remains ADR-only.
- Existing RRF combines independently ranked lists. No retrieval ranking,
  selection, context-building, or authorization change is needed for this
  provider-adapter Story.

## Relevant accepted architecture and precedent

- ADR-080 D3/D4 assigns semantic retrieval and lifecycle authority to Java Core
  while Python exposes stateless embedding computation.
- ADR-080 D5/D11 treats vectors as a reconstructible projection and requires
  model/version provenance.
- ADR-080 D7 requires graceful degradation; D8 permits RRF without comparing
  cross-channel raw scores.
- Story 0262 establishes independent embedding provider/credentials without
  changing generation or the Core-owned requested model.
- Story 0263 establishes a source-scoped, non-mutating ADR indexing pipeline
  with flags disabled by default.
- The user-approved product scope is internal DevLog development/use only;
  third-party distribution is excluded. Operational Free Tier activation,
  no-billing evidence, and Google terms/data-processing validation remain a
  separate approval gate.

## Provider contract findings from official documentation

The current Gemini REST interface uses
`POST /v1beta/models/{model}:embedContent` and an `EmbedContentRequest` with
`model`, `content.parts[].text`, and
`output_dimensionality`. Gemini Embedding 2 is named
`gemini-embedding-2`; its documented output dimensionality includes 1536 and
its input limit is 8192 tokens. It returns an embedding object with values and
statistics; the adapter must verify the response shape and requested vector
dimension rather than assuming success.

For Embedding 2, the documented text conventions distinguish document and
query inputs using text instructions (for example `title: … | text: …` and
`task: search result | query: …`); this model does not use Embedding 001's
`task_type` mechanism. A request can carry only one content item for an
embedding result; a multi-content request must not be interpreted as producing
one independent vector per input. The implementation must therefore issue one
content per input or use the non-Batch per-content REST operation in a way that
preserves one-to-one mapping. The paid Batch API is out of scope.

The REST error envelope carries a structured Google status/code/message.
Normalize status/code without forwarding raw message/body. At minimum,
`RESOURCE_EXHAUSTED`/HTTP 429 is quota/rate limit; authentication/permission
codes are auth failures; invalid argument/request codes are invalid input;
timeouts and selected server/unavailable failures are transient; successful
HTTP with an invalid body is invalid provider response.

Google documents pricing tiers and project-level quotas but those do not
establish this account's quota or guarantee cost containment. The user has
explicitly prohibited billing activation. This Story must make no live request
and cannot claim that configuration alone guarantees no charges.

## Gaps and bounded direction

The smallest coherent change is to add an explicit provider-neutral role to
the internal request, adapt it to Gemini's documented input format in the AI
Engine, and tighten technical validation/error mapping around the existing
service and endpoint. Core must supply the role for indexing and query
embedding. Existing OpenAI behavior and generation construction remain
unchanged.

The Gemini REST response does not declare the serving model identity. Per D1,
the adapter records the exact allowlisted request target
`models/gemini-embedding-2` as resolved identity with provenance
`REQUEST_TARGET`, and leaves the provider-declared model absent. Configured
provider, requested model, resolved model, dimensions and provenance remain
separate response/index metadata.

The existing queue's three-attempt policy is not safe quota suspension; do not
expand this Story to durable queue scheduling. Gemini Embedding 2 documents an
8192-token input limit and silent truncation. Per D3, send the documented
`embedContentConfig.autoTruncate=false`, inspect returned token usage when
available, do not add `countTokens` or an estimated tokenizer, and fail closed
if the no-truncation contract/evidence cannot be enforced. Deterministic
chunking remains deferred.

## Focused validation strategy

- AI Engine unit/API tests with mocked HTTP transport: role translation,
  request model/dimensionality, distinct content per input, response mapping,
  cardinality, dimensions, finite values, model identity and error categories.
- Prove `autoTruncate=false` is sent, reported token usage above 8192 is rejected,
  and malformed usage evidence does not lead to partial acceptance.
- Provider resolution tests: dedicated Gemini credential isolation, missing
  configuration fail-closed, no fallback, no startup network request.
- Regression tests for independent OpenAI embedding configuration and
  ChatGPT OAuth generation behavior.
- Backend tests proving both ADR indexing and query call sites supply the
  correct role while preserving response DTO compatibility and existing
  1536-dimension validation.
- Focused AI Engine/Backend tests followed by full module suites, and
  `git diff --check`.

## Explicitly out of scope

Real Gemini calls/keys, SDK installation, Batch API, billing or operational
activation, ingestion/indexing, deployment, configuration edits, durable quota
suspension, vector-space migration/isolation changes, chunking, retrieval
ranking/selection changes, broader corpus indexing, Story Agent calls, and
residual Stories 0264/0265 investigation or repair.
