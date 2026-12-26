# Story 0262 — Independent Embedding Provider Configuration

## Workflow record

**TECHNICALLY ACCEPTED — 2026-12-26 by the human project owner.**

Recorded under decision D3 of the [epic closure
review](../../investigations/revue-cloture-agent-response-reliability.md), from existing
evidence only.

- **Evidence:** the registry records completion at `9ef054a5`; the embedding provider
  is configured independently on the installation.
- **Limits:** no implementation report.
- **Functional validation:** not a quality criterion of this Epic.
- **DevLog registry:** `COMPLETED`, unchanged by this decision.

Earlier status, kept as history:

Requirements, Repository Analysis, and Implementation Plan were approved by the
human in the implementation mission. Implementation is explicitly authorized.
DevLog lifecycle registration and transition are tracked separately; this
artifact does not claim Story acceptance.

Linked to the open [Agent Response Reliability Epic](../../epics/agent-response-reliability/epic.md).

## Goal

Allow the AI Engine to use OpenAI Platform for embeddings independently from
the LLM provider used for generation, so ChatGPT OAuth can remain the generation
provider while embeddings use a separately supplied OpenAI API key.

## Requirements

1. Add independent `EMBEDDING_PROVIDER` and `EMBEDDING_API_KEY` configuration.
2. Reuse `OpenAiLlmProvider` and its existing `embed` operation.
3. Do not change `build_llm_provider`, ChatGPT OAuth, the current generation
   provider/model, or any generation contract.
4. When independent embedding configuration is absent, preserve historical
   behavior for compatible providers and preserve embedding unavailability for
   ChatGPT OAuth.
5. When independent configuration is present, use only that provider and its
   dedicated credentials. Reject incomplete or incompatible configuration;
   never silently fall back to the generation provider.
6. Never use OAuth credentials as an OpenAI Platform API key and never expose
   secrets in logs, exceptions, or diagnostics.
7. Preserve the existing Backend/AI Engine HTTP contract. The model requested by
   the Backend remains authoritative (`text-embedding-3-small` currently); do
   not add a redundant model setting. Preserve the expected 1536 dimensions.
8. Constructing the service/client must not make an external request at startup.
9. Update Compose and the minimum operational configuration documentation.
   Never add a real credential to the repository.

## Acceptance Criteria

- With `LLM_PROVIDER=openai_chatgpt` and independent OpenAI embedding
  configuration, generation remains on ChatGPT OAuth and embeddings use the
  dedicated OpenAI API key.
- The generation and embedding credentials are distinct.
- Missing/incompatible explicit embedding configuration fails clearly without
  fallback to generation.
- Historical behavior is preserved when independent configuration is absent.
- The HTTP request/response contract and requested model are unchanged; vectors
  remain 1536-dimensional.
- Tests use simulated providers only; no external calls occur at startup or in
  tests.
- No secret appears in logs, exceptions, or diagnostics; no real key is added.

## Scope

Only independent embedding provider configuration, resolution, Compose wiring,
minimum operational documentation, and focused tests. No general provider
rationalization, user configuration flow, UI, new credential system, local
models, routing, or generation-provider change.

## Approved Repository Analysis

- `ai-engine/app/core/config.py` owns environment-backed AI Engine settings.
- `ai-engine/app/core/dependencies.py:get_embedding_service` currently resolves
  embeddings from `llm_provider`; `openai_chatgpt` is explicitly unavailable.
- `ai-engine/app/providers/openai.py` already implements both generation and
  `embed`; `embed` uses the model supplied by the request. The provider
  constructor creates a client but makes no request.
- `ai-engine/app/services/embedding_service.py` and
  `ai-engine/app/api/embeddings.py` implement the existing embedding contract.
- `ai-engine/tests/test_embeddings.py` provides the focused HTTP/provider test
  base; provider and configuration tests should be added alongside it.
- Backend model default remains `text-embedding-3-small` and its indexing
  service checks for 1536 dimensions. No model setting is needed in the AI
  Engine.
- The minimum change is isolated configuration plus embedding-service
  resolution, Compose variables, operator documentation, and tests. Generation
  provider construction remains untouched.

## Approved Implementation Plan

1. Add independent settings for the embedding provider and key, with explicit
   validation for supported/incomplete combinations and no credential values
   in validation messages.
2. Change only `get_embedding_service`: use the independent provider exclusively
   when explicitly selected; otherwise preserve the existing provider-dependent
   behavior. Reuse `OpenAiLlmProvider`, passing request model values through
   its existing `embed` call.
3. Wire optional `EMBEDDING_PROVIDER` and `EMBEDDING_API_KEY` into the AI Engine
   Compose service; document secure external provisioning and behavior when
   unset. Do not commit credentials.
4. Add simulated tests for resolution, credential separation, compatibility,
   invalid/incomplete configuration, no fallback, HTTP contract, requested
   model, dimensions, provider errors, secret redaction, and ChatGPT OAuth
   generation regression.
5. Validate with focused AI Engine tests and configuration/documentation checks.
   No live provider calls or startup probes.

## Human Decisions

The names `EMBEDDING_PROVIDER` and `EMBEDDING_API_KEY`, independent OpenAI
selection, reuse of `OpenAiLlmProvider`, existing Backend model authority, and
1536 dimensions are explicitly approved. No additional design decision is
requested.
