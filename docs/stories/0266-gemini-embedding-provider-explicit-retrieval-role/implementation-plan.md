# Implementation Plan — Story 0266

## Approved plan — implementation authorized 2026-12-01

### 1. Provider-neutral internal role contract

- Extend the internal embedding request with a required enum/string enum
  `DOCUMENT` / `QUERY`.
- Update Java Core's embedding request DTO/client and its two ADR-related
  call paths: document indexing sends `DOCUMENT`; live semantic query sends
  `QUERY`.
- Preserve the endpoint. Deploy AI Engine first with a tested compatibility
  window: role omission accepted only for legacy providers that ignore role;
  Gemini rejects it. Then Core sends role from every call site. Existing
  providers receive their existing text unchanged.
- Do not expose Google task names, request fields, prefixes, credentials or
  response DTOs in Core.

### 2. Gemini provider adapter and configuration

- Add a narrowly scoped Gemini embedding adapter in AI Engine using the
  repository's existing async HTTP conventions/dependency; do not install an
  SDK.
- Resolve it only when the independent embedding provider is explicitly set
  to Gemini. Require its own credential setting; reject incomplete/unsupported
  combinations at configuration/service resolution with secret-safe errors.
- Keep `build_llm_provider`, ChatGPT OAuth, generation model and generation
  credentials untouched. Do not add fallback routing.
- Construct the client without sending startup probes.

### 3. REST request construction and input validation

- Call the documented `embedContent` REST endpoint for
  `gemini-embedding-2`; request `output_dimensionality: 1536`.
- Translate `DOCUMENT` into the documented title/text instruction convention
  and `QUERY` into the documented search-result/query instruction convention.
- Send each input as its own content/request so result-to-input order and
  cardinality remain one-to-one. Use one synchronous `embedContent` call per
  input; do not combine documents or use `batchEmbedContents` or asynchronous
  Batch API.
- Set documented `embedContentConfig.autoTruncate` to `false` on every request;
  this is the primary guard against silent truncation. Validate
  `usageMetadata.promptTokenCount` when returned and reject a count above 8192.
  Do not add a `countTokens` auxiliary request: official docs do not establish
  its support for `gemini-embedding-2`. Fail closed if the no-truncation
  contract is rejected or evidence exceeds the limit. No guessed tokenizer,
  character heuristic, or chunking.
- Ensure timeout and bounded response-body handling follow existing AI Engine
  HTTP patterns.

### 4. Response identity and technical validation

- Parse the documented singular `embedding.values` field from each response.
  Exactly one separate request per input establishes order/cardinality.
- Validate vector length is exactly 1536, all values are finite numbers, and
  response/usage fields required by the safety contract are present.
- Establish and record actual provider/model identity from an authoritative
  response field if documented. Gemini does not return a serving model ID in
  `EmbedContentResponse`; record configured provider, requested model, resolved
  exact HTTP target (`models/gemini-embedding-2`), null provider-declared model,
  effective dimensions, and `REQUEST_TARGET` provenance. Do not claim that the
  request target was provider-declared.
- Add identity metadata to the response and retrieval-document metadata so
  later vector-space isolation can consume it. Preserve current
  `embedding_model` lifecycle semantics.
- Update `EmbeddingService` only as needed so compatible providers keep their
  existing behavior while invalid provider output is rejected consistently.

### 5. Stable normalized provider errors

- Introduce a provider-neutral error category and safe metadata sufficient for
  Core to distinguish quota/rate limit, authentication, invalid input,
  transient failure and invalid provider response.
- Map Google HTTP/status codes from its structured error envelope. Treat
  HTTP 429/`RESOURCE_EXHAUSTED` as quota; map auth/permission and invalid
  argument separately; classify timeout and appropriate 5xx/unavailable as
  transient.
- Do not return or log API keys, input text, raw error bodies or unbounded
  provider messages. Preserve only bounded safe status/code/retry information.
- Do not implement durable pause/resume behavior in the worker.

### 6. Tests and compatibility

- AI Engine mocked transport tests for exact path/body/auth header, role
  formatting, dimensions, distinct request contents, response order, identity,
  cardinality, vectors and every normalized error category.
- Negative tests for provider-reported over-limit input, malformed/missing
  response, wrong count/dimension/model, non-finite values, and secret/body
  redaction. Oversize enforcement uses Google's explicit `autoTruncate=false`
  rejection contract rather than a local token estimate.
- Provider selection/configuration tests for dedicated key, explicit
  fail-closed selection and no fallback; verify service/client construction
  makes no outbound call.
- Regression tests for existing OpenAI embedding configuration, legacy
  embedding behavior where retained, and unchanged ChatGPT OAuth generation.
- Backend tests for role selection at indexing vs query sites. Preserve all
  current model/dimension guard behavior.
- Run focused AI Engine and Backend tests and `git diff --check`; no live API,
  key, indexing, deployment, or operational flag change.

## Dependencies and sequencing

- Depends on the existing endpoint/provider boundary from Story 0262 and the
  ADR indexing path from Story 0263.
- Enables later durable quota suspension and vector-space identity work; does
  not provide those guarantees.
- Deterministic chunking must precede any operational indexing of documents
  larger than the provider's limit.
- Controlled Free Tier activation remains a separate product/legal/operations
  approval and is not inferred from passing tests or this Story's completion.
- Hybrid retrieval evaluation follows only after explicit activation approval,
  quota handling, vector-space isolation and chunking are resolved.

## Human decisions incorporated

- D1: distinguish configured provider, requested/resolved model,
  provider-declared model, effective dimensions and identity provenance.
  Gemini's resolved identity is the exact request target, not a provider claim.
- D2: require explicit `DOCUMENT`/`QUERY` on the target contract, update both
  Core call paths and retain a tested temporary compatibility path for older
  OpenAI callers during rolling deployment. Gemini rejects missing roles.
- D3: send `autoTruncate=false` as the documented no-truncation guard, inspect
  provider token usage when returned, add no auxiliary token-count call, and
  fail closed if the provider rejects the guard or reports an over-limit
  input. Keep real activation disabled if the guarantee is not demonstrated.
- Canonical Story 0266 was resolved, registered and transitioned to
  `IN_PROGRESS` before implementation. This Story is authorized.
