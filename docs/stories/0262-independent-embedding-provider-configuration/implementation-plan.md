# Implementation Plan — Story 0262

## Approved plan

### Files and changes

1. `ai-engine/app/core/config.py`
   - Add optional `embedding_provider` and `embedding_api_key` settings using
     `EMBEDDING_PROVIDER` and `EMBEDDING_API_KEY`.
   - Normalize/validate the provider identifier. Require its dedicated key for
     OpenAI when explicitly selected. Never interpolate secret values into
     errors.
   - Do not add an embedding-model setting.
2. `ai-engine/app/core/dependencies.py`
   - Update only `get_embedding_service` resolution.
   - Explicit independent selection creates the existing OpenAI provider with
     the dedicated API key; request model continues to flow to `embed`.
   - If absent, preserve existing behavior, including ChatGPT OAuth
     unavailability. Explicit invalid selection fails closed.
   - Leave `build_llm_provider` and generation service factories unchanged.
3. `docker-compose.yml`
   - Add optional environment forwarding to the AI Engine service, with no
     secret value committed or defaulted into source.
4. Existing AI Engine configuration documentation
   - Document independent embedding variables, secure secret provisioning,
     unset behavior, and that the Backend supplies the model.
5. Focused AI Engine tests
   - Extend `ai-engine/tests/test_embeddings.py` and relevant configuration or
     provider tests using simulated clients/providers only.

### Security and contract

Preserve ChatGPT OAuth generation and all generation contracts. No OAuth
credential is reused for embeddings. No silent provider fallback. No secret
logging. Preserve `/api/v1/embeddings`, Backend-requested
`text-embedding-3-small`, and 1536 dimensions. No external call during startup.

### Tests

Test independent selection, credential separation, legacy compatibility,
missing/incompatible configuration, no fallback, HTTP payload/response/model,
dimensions, provider errors, redaction, and generation regression. Use mocks or
simulated SDK clients only. Execute focused AI Engine tests; no real provider
call.

### Deployment and residual risk

No deployment is part of this Story. Runtime activation later requires separately
provisioned OpenAI Platform credentials. Keep embedding/semantic indexing
disabled during this implementation.

### Human decisions

No further human decision is required; all configuration and compatibility
choices above were approved.
