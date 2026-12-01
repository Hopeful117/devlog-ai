# Story 0266 — Gemini Embedding Provider and Explicit Retrieval Role

## Status

**ACCEPTED — 2026-12-01 by the human project owner.**

**Accepted on 2026-12-01 by the human project owner** (decision B2, recorded
during Story 0270 Phase B preparation). Acceptance covers the implementation
merged to `main` through PR #257. It does not authorize live provider calls,
indexing, flag activation, deployment or operational migration; those remain
governed by Story 0270 Phase B.

Canonical repository Story number: `0266`. Canonical DevLog Story UUID:
`03d22fbe-0b11-486d-900f-87ee08003d93`. The number was checked using the
deterministic `resolve_engineering_story` operation (not found before
registration), registered using `register_engineering_story`, and transitioned
to `IN_PROGRESS` from base commit
`d8640d7eb5e68b27234f51892777ad3559c88cbe`. No Story Agent was called. This
Story is linked to the open
[Semantic Retrieval Provider Integration Epic](../../epics/semantic-retrieval-provider-integration/epic.md);
implementation is authorized, but live provider calls, indexing, deployment
and operational activation are not.

## Goal

Add Google Gemini Embedding 2 as an explicitly selected, independent
AI Engine embedding provider while allowing Java Core to identify whether each
embedding input is a document or a retrieval query. Keep the existing endpoint
and provider-independent contract, preserve all existing providers and
generation behavior, and normalize provider outcomes for Core.

## Requirements

1. Reuse the existing `EmbeddingService` and `/api/v1/embeddings` endpoint.
   Do not add a second embedding endpoint or retrieval logic to Python.
2. The target internal request requires an explicit `DOCUMENT` or `QUERY` role.
   Java Core selects it; AI Engine only adapts it. For rolling deployment, the
   AI Engine may accept a missing role only for legacy providers that do not use
   one; Gemini rejects a missing role. Updated Core callers always send it.
   This is a temporary compatibility bridge, not an implicit target role.
3. Add explicit independent Gemini embedding-provider selection and dedicated
   Gemini credential configuration. A selected provider with missing or
   invalid configuration fails closed; it never falls back to generation or
   another embedding provider.
4. Use the fixed resolved Gemini model `gemini-embedding-2` and request
   `output_dimensionality: 1536`; reject any different requested model instead
   of silently switching. Preserve ChatGPT OAuth and generation configuration.
5. Translate role-specific provider instructions in the Gemini adapter:
   - document: use the documented `title: … | text: …` input convention;
   - query: use the documented `task: search result | query: …` convention.
   These provider-specific strings and request fields must not leak into the
   Java/Core contract.
6. Submit each input as a distinct provider content so each input has a
   corresponding vector. Do not combine independent documents into one
   aggregated content and do not use the paid Batch API.
7. Use Google's documented REST API over the existing HTTP-capable stack; do
   not install a provider SDK. Provider client construction must make no
   outbound request.
8. Report configured provider, requested model, resolved model, provider-
   declared model if present, effective dimensions and identity provenance as
   distinct metadata. Gemini's current `embedContent` response does not declare
   model identity; record the exact allowlisted model path sent in the request
   as resolved identity with provenance `REQUEST_TARGET`, never as a
   provider-declared identity. No model switching is allowed.
9. Validate response cardinality, 1536 dimensions and numeric/finite values.
10. Gemini Embedding 2 has an 8192-token input limit and Google documents
    silent truncation above it. Set the official
    `embedContentConfig.autoTruncate` field to `false` on every request and
    validate returned `usageMetadata.promptTokenCount` when present. Do not
    use character/token estimates as proof. The documented `autoTruncate=false`
    contract is the primary guard; reject any reported token count above the
    limit and fail closed if the provider rejects or does not honor that
    contract. No
    auxiliary `countTokens` request is introduced. Do not silently truncate,
    accept partial results, aggregate vectors or implement document chunking.
11. Normalize provider failures into a stable internal outcome sufficient for
    Core to distinguish:
    - quota/rate limit;
    - invalid authentication/authorization;
    - invalid input/request;
    - retryable/transient provider/network failure;
    - malformed or contract-invalid provider response.
    Preserve safe status/code/retry metadata when available; never expose
    credentials or provider response bodies containing sensitive input.
12. Preserve existing OpenAI embedding behavior and the rolling compatibility
    path above. Do not implement durable quota suspension, model-space migration,
    chunking, provider fallback, semantic flag activation, or operational
    indexing in this Story.
13. No real API key, Google call, live embedding, ingestion, billing change,
    deployment, or operational configuration modification is permitted.

## Acceptance Criteria

1. A simulated Gemini transport verifies the exact REST method/path and request
   shape for `gemini-embedding-2`, including `output_dimensionality: 1536` and
   role-specific input instruction.
2. Tests show that N independent inputs produce N distinct content entries and
   require exactly N corresponding returned embeddings; the adapter does not
   aggregate multiple documents into one content.
3. `DOCUMENT` and `QUERY` are transmitted from Core via the provider-neutral
   contract and translated only by the Gemini adapter.
4. Responses distinguish configured provider, requested model, resolved model,
   optional provider-declared model, effective dimensions and identity
   provenance. Gemini model identity uses `REQUEST_TARGET`; it is not falsely
   reported as provider-declared. No alternate model is silently selected.
5. Cardinality mismatch, wrong dimensions, non-finite values, malformed JSON
   and empty/missing vectors fail as a normalized invalid-provider-response.
6. Every simulated Gemini request contains `embedContentConfig.autoTruncate:
   false`. Returned token usage above 8192 is rejected. No character/token
   estimate or auxiliary `countTokens` request is used.
7. Simulated 429/quota, auth, invalid-input, transient 5xx/timeout, and
   malformed-response cases map to distinct stable error categories and safe
   metadata. Tests prove secrets, request text and raw provider bodies are not
   leaked in logs or client-facing errors.
8. Explicit Gemini selection uses only the dedicated Gemini credential and
   never falls back to OpenAI, Google paid routing, or the generation provider.
   Missing/invalid explicit configuration fails closed.
9. Existing OpenAI independent embedding configuration and all generation
   provider behavior, including ChatGPT OAuth, pass regression tests unchanged.
10. Existing compatible embedding callers remain covered by compatibility
   tests; newly modified Core call sites set `DOCUMENT` or `QUERY` explicitly.
11. Tests use mock HTTP/provider transports only. There are no startup probes or
    external requests.
12. Semantic and ADR-indexing flags remain disabled by default and unchanged;
    no operational configuration, database schema, retrieval selection or
    indexing behavior is changed in this Story.

## Scope

AI Engine embedding request/response contract and provider adapter; minimal
Java Core request construction to supply an explicit role; focused tests and
minimum developer documentation for the provider contract.

No persistent storage/schema change, retrieval policy change, actual provider
activation, configuration deployment, indexing run, durable quota suspension,
vector-space migration, chunking implementation, or evaluation campaign.

## Constraints

- Java Core owns corpus, document/query role, authorization, budgets, revisions,
  future chunking, retrieval and context construction.
- AI Engine remains repository-blind and owns only provider authentication,
  HTTP adaptation, technical response validation and error normalization.
- ChatGPT OAuth remains the generation provider.
- No automatic fallback to any other provider or tier.
- No SDK installation, Batch API, real credential, external request, billing
  activation, ingestion, deployment, or operational configuration edit.
- All semantic/indexing flags remain disabled.
- Do not investigate or repair residual anomalies from Stories 0264/0265.
- Free Tier operational activation and Google terms/data-processing validation
  remain a separate human gate; this Story cannot imply authorization or a
  zero-cost guarantee.

## Implementation verification record

Technical implementation and validation preceded the human acceptance recorded
in the Status section (2026-12-01). DevLog records the Story as `COMPLETED`
with target commit `a836fb44`.

- Backend clean verification passed: 2,100 tests, 0 failures, 0 errors, 2
  skipped; packaging and JaCoCo checks passed. The one initial failure during
  this stabilization was an existing migration-version assertion fixed to
  recognize V103; see the linked 0267 stabilization record.
- MCP clean verification passed: 179 tests, 0 failures, 0 errors; packaging
  passed. Its integration-test context now explicitly supplies test-only quota
  properties.
- AI Engine full suite passed: 1,094 tests. Frontend stabilization checks passed
  (lint, format, 335 unit tests, production build and 2 Playwright smoke tests);
  these are release-quality evidence, not 0266 acceptance criteria.
- V103 was exercised by Backend PostgreSQL 17 Testcontainers tests; no
  operational database was migrated.
- `git diff --check` passes for the reviewed changes. Remote PR checks and
  human acceptance remain separate gates; neither is implied here. No live
  provider request, embedding, ingestion, billing change, or operational
  activation occurred.

## Repository Analysis

See [`repository-analysis.md`](repository-analysis.md). Prepared from the
validated worktree at `d8640d7eb5e68b27234f51892777ad3559c88cbe`; approved by
the human on 2026-12-01 with D1–D3 below.

## Implementation Plan

See [`implementation-plan.md`](implementation-plan.md). Approved for
implementation by the human on 2026-12-01 with D1–D3 below.

## Dependencies

- Reuses [ADR-080 — Hybrid Retrieval Architecture](../../decisions/ADR-080.md).
- Reuses [Story 0262 — Independent Embedding Provider Configuration](../0262-independent-embedding-provider-configuration/story.md).
- Reuses [Story 0263 — Source-Scoped Non-Mutating ADR Indexing](../0263-source-scoped-non-mutating-adr-indexing/story.md).
- Enables, but does not implement, the later Epic Stories for durable quota
  suspension, vector-space identity/isolation, deterministic chunking and
  controlled ADR indexing, Free Tier activation, and functional evaluation.

## Human design decisions

### D1 — Model identity and vector-space provenance

Keep distinct fields for configured provider, requested model, resolved model,
provider-declared model when available, effective dimensions, and identity
provenance. Gemini's documented embedding response has vector values but does
not declare a serving model ID; report the fixed exact request target
`models/gemini-embedding-2` as resolved model with provenance `REQUEST_TARGET`,
not as provider-declared. Reject a request for any other model. Preserve these
fields additively in response and index metadata so the later vector-space
isolation Story can consume them.

### D2 — Explicit retrieval role and rolling compatibility

The target request contract requires `DOCUMENT` or `QUERY`; Core assigns it,
AI Engine translates it, and role is never inferred. During a rolling deploy,
the AI Engine may accept role omission only for legacy providers that do not
consume roles. Gemini fails closed without a role. Update every Core caller
(document indexing and semantic query) to send an explicit role. Deploy the
AI Engine compatibility version before the Backend role-sending version.
Existing providers continue to receive their existing input unchanged.

### D3 — Input limits and silent truncation

Google documents an 8192-token limit for Gemini Embedding 2 and warns that
over-limit content can be silently truncated. Set the documented REST
`embedContentConfig.autoTruncate=false`; the API contract defines this as
disabling silent truncation and is the primary guard. Validate
`usageMetadata.promptTokenCount` when returned and reject evidence above 8192.
Public `countTokens` documentation
does not establish model-specific support for this embedding model, so do not
add an auxiliary request or guessed tokenizer. If the provider rejects or does
not honor the explicit no-truncation setting, or reports evidence above the
limit, fail closed and keep real activation blocked. No Java chunking is
introduced.

## References

- [Semantic Retrieval Provider Integration Epic](../../epics/semantic-retrieval-provider-integration/epic.md)
- [ADR-080 — Hybrid Retrieval Architecture](../../decisions/ADR-080.md)
- [Story 0262 — Independent Embedding Provider Configuration](../0262-independent-embedding-provider-configuration/story.md)
- [Story 0263 — Source-Scoped Non-Mutating ADR Indexing](../0263-source-scoped-non-mutating-adr-indexing/story.md)
- [Gemini API embeddings guide](https://ai.google.dev/gemini-api/docs/embeddings)
- [Gemini Embedding 2 model](https://ai.google.dev/gemini-api/docs/models/gemini-embedding-2)
- [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing)
- [Gemini API terms](https://ai.google.dev/gemini-api/terms)
