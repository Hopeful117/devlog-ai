# Repository Analysis — Story 0262

## Approved context and scope

This analysis records the human-approved, targeted repository analysis for
Independent Embedding Provider Configuration. It is not a new general provider
audit. The analysis and implementation plan were approved before implementation.

## Current behavior

- `ai-engine/app/core/config.py` defines `Settings` and validates LLM provider
  configuration.
- `ai-engine/app/core/dependencies.py:get_embedding_service` branches on
  `settings.llm_provider`. OpenAI generation configuration currently supplies
  the embedding client; ChatGPT OAuth returns an explicit unavailable provider.
- `ai-engine/app/providers/openai.py` provides `OpenAiLlmProvider.embed(texts,
  model)` through the OpenAI SDK. The requested model is passed to the SDK call.
- `ai-engine/app/services/embedding_service.py` wraps the provider and returns
  the existing model/dimensions/vector response.
- `ai-engine/app/api/embeddings.py` exposes the existing `/api/v1/embeddings`
  contract and maps unavailable-provider errors to the established response.
- `ai-engine/tests/test_embeddings.py` tests the contract using the mock
  provider and an unavailable provider.
- Backend configuration keeps `text-embedding-3-small` as the requested model;
  Backend indexing validates 1536 dimensions.

## Gap and bounded change

Embedding resolution is coupled to `LLM_PROVIDER`, so the deployed
`openai_chatgpt` generation setup cannot independently use OpenAI Platform
embeddings. Introduce only embedding-specific provider/key settings and resolve
the embedding service independently when explicitly configured. Keep
`build_llm_provider` and generation wiring unchanged. When the new configuration
is absent, preserve historical behavior. No embedding-model configuration is
added because the Backend request owns that contract.

## Security and compatibility

- Dedicated API-key configuration must never read or reinterpret ChatGPT OAuth
  credentials.
- Explicit but incomplete/unsupported embedding configuration must fail rather
  than fall back to the generation provider.
- No secret values may appear in validation errors, logs, or diagnostics.
- Client construction must be lazy with respect to network activity; no startup
  provider request.
- Existing HTTP shapes and 1536-dimensional expectation remain unchanged.

## Focused validation

Use simulated providers exclusively. Cover provider resolution, credential
isolation, legacy behavior, configuration errors, no-fallback behavior, HTTP
contract/model/dimensions, safe provider failures, secret redaction, and
ChatGPT OAuth generation regression. Do not make real provider calls.

## Explicitly out of scope

Provider framework/rationalization, user credential systems, UI, local models,
multi-provider routing, generation-provider/model changes, retrieval policy,
or index activation.
