# Story 0270 — Implementation Plan

**PROPOSED. Not authorized.** Phase A starts only after human validation of
D1–D7 and of decision points P1–P7. Phase B (§7) additionally requires a
completed Activation Decision Record **and** a separate explicit
authorization for the run.

## 1. Compose and configuration (D2, D3)

- In `docker-compose.yml` (backend):
  - Change `RETRIEVAL_SEMANTIC_ENABLED` to `${RETRIEVAL_SEMANTIC_ENABLED:-false}`.
  - Add the following, all with inert defaults:
    - `RETRIEVAL_EMBEDDING_MODEL: ${RETRIEVAL_EMBEDDING_MODEL:-text-embedding-3-small}`
    - `RETRIEVAL_EMBEDDING_SPACE_PROVIDER`, `_RESOLVED_MODEL`, `_PROFILE`
      (default empty)
    - `RETRIEVAL_EMBEDDING_QUOTA_PROVIDER` (default `configured`) and
      `RETRIEVAL_EMBEDDING_QUOTA_SCOPE` (default `default`)
    - `RETRIEVAL_ADR_MAX_CHUNKS_PER_DOCUMENT` (32),
      `RETRIEVAL_ADR_MAX_CHUNKS_PER_GENERATION` (400),
      `RETRIEVAL_ADR_MAX_PROVIDER_CALLS_PER_GENERATION` (400)
- In `.env.example`, add a commented "Gemini free-tier ADR retrieval (Story
  0270)" block with the expected values. Every line stays commented. Write no
  secret and no "on" value.
- Add a test: a backend property/Compose consistency check (a small
  `ComposeRetrievalDefaultsTest` that parses `docker-compose.yml`) asserting
  `RETRIEVAL_SEMANTIC_ENABLED` defaults to `false` and the new variables exist
  with inert defaults.

## 2. AI Engine descriptor (D4)

- `GET /api/v1/embeddings/configuration` returns an
  `EmbeddingConfigurationResponse`:
  `{configured_provider, requested_model, resolved_model, dimensions,
  vector_space_profile, credential_configured}`.
  - **Gemini:** the provider constants (`GEMINI_EMBEDDING_MODEL`,
    `GEMINI_RESOLVED_MODEL`, `GEMINI_DIMENSIONS`,
    `GEMINI_VECTOR_SPACE_PROFILE`).
  - **OpenAI:** the configured model, the declared resolved model if known
    (otherwise the request target), 1536 and `default-v1`.
  - **Unconfigured or unavailable:** `configured_provider: null` and
    `credential_configured: false`.
- Each provider gains a pure `describe()` method. Configuration resolution
  shares logic with `get_embedding_service`, but **constructs no HTTP client
  and makes no request**.
- Tests:
  - an `httpx.MockTransport` that fails on any request
  - no key substring in the response
  - responses for gemini, openai and unconfigured setups
  - a schema with `extra="forbid"`

## 3. Core readiness (D5)

- `retrieval/activation/EmbeddingConfigurationClient` makes a `GET` through
  `embeddingRestClient`, with a timeout and defensive parsing. On failure it
  reports the check `AI_ENGINE_DESCRIPTOR_UNAVAILABLE`.
- `retrieval/activation/AdrActivationReadinessService.check(principal,
  projectId, sourceId)`:
  - uses `AdrIndexingAdminService.resolveTarget` semantics **except the
    admin-trigger gate**, so readiness can explain what is missing; owner
    authorization stays mandatory
  - runs checks C1–C8 from the Story (D5)
  - builds the plan through `AdrIndexingPlanService`'s internals (inventory and
    planner), with the content guard applied
- Controller:
  `GET /api/v1/projects/{projectId}/sources/{sourceId}/retrieval/adr/readiness`
  returns `{status: READY|BLOCKED, checks: [{id, passed, detail}], plan:
  {...}}`. `detail` never contains secrets or matched content.
- Tests:
  - service unit tests: one test per failing check, plus all-pass
  - WebMvc: owner and non-owner, and `verifyNoInteractions(embeddingClient)`
  - a field-type assertion that the readiness service has no `EmbeddingClient`
    dependency

## 4. Content guard (D6)

- `retrieval/guard/OutboundEmbeddingContentGuard` (`VERSION =
  "content-guard-v1"`): precompiled patterns, each with a name (`EMAIL`,
  `PRIVATE_KEY`, `OPENAI_KEY`, `GOOGLE_API_KEY`, `GITHUB_TOKEN`, `SLACK_TOKEN`,
  `JWT`, `AWS_ACCESS_KEY_ID`, `CREDENTIAL_ASSIGNMENT`).
  `List<GuardFinding> scan(String text)` returns pattern names and offsets
  only.
- **Indexing:** `AdrChunkPlanner` (or `AdrIndexingRunService.acceptInventory`
  before queuing) scans every planned chunk. On any finding:
  - the coverage becomes `INCOMPLETE`, with `lastError =
    "CONTENT_GUARD_BLOCKED: <path>#<ordinal> <PATTERN>"`
  - no job is queued
  - `AdrChunkPlan` gains `contentGuardFindings` (count plus safe descriptors),
    also reported by the dry run
- **Query:** `SemanticRetrievalContextCollector` (both `collect` and
  `discoverAdrCandidates`) scans the query text before `embed`. On a finding
  it returns empty and logs `CONTENT_GUARD_BLOCKED pattern=<NAME>` without the
  text.
- Tests:
  - per-pattern positive and negative golden strings
  - a near-miss negative corpus (`password` prose, example URLs)
  - the real ADR corpus passes
  - integration: `CONTENT_GUARD_BLOCKED` with zero jobs, and the collector
    skips the embed call (`verifyNoInteractions`)

## 5. Explicitly unchanged

No pacing (D7), no quota or retry change, no flag turned on, no AI Engine
provider logic change, no migration.

## 6. Test commands (Phase A)

```bash
./backend/mvnw -pl backend test -Dtest='OutboundEmbeddingContentGuard*Test,AdrActivationReadiness*Test,ComposeRetrievalDefaultsTest,AdrChunkPlannerTest,SemanticRetrievalContextCollectorTest,RetrievalDocumentPostgresIntegrationTest'
cd ai-engine && python -m pytest tests/test_embeddings.py tests/test_gemini_embeddings.py tests/test_independent_embedding_provider.py -v
./backend/mvnw -pl backend -am clean verify -B
./backend/mvnw -pl mcp-server -am verify -B
cd ai-engine && python -m pytest -q
```

## 7. Phase B runbook (operational — separate explicit authorization)

Prerequisites: Phase A is accepted and merged, the Activation Decision Record
is completed and signed, and the human gives an explicit authorization naming
this run.

1. **Human:** create or confirm the Google AI Studio project with **no Cloud
   Billing account linked**, and confirm the tier shows Free. Create the API
   key in that project. Enter it into the local `.env` yourself; it is never
   pasted into chat, commits or logs.
2. **Configuration** (`.env`; human-entered values for secrets):
   ```text
   EMBEDDING_PROVIDER=gemini
   EMBEDDING_API_KEY=<entered by the human>
   RETRIEVAL_EMBEDDING_MODEL=gemini-embedding-2
   RETRIEVAL_EMBEDDING_SPACE_PROVIDER=gemini
   RETRIEVAL_EMBEDDING_SPACE_RESOLVED_MODEL=models/gemini-embedding-2
   RETRIEVAL_EMBEDDING_SPACE_PROFILE=asymmetric-search-text-v1
   RETRIEVAL_EMBEDDING_QUOTA_PROVIDER=gemini
   RETRIEVAL_EMBEDDING_QUOTA_SCOPE=<non-secret project label>
   RETRIEVAL_SEMANTIC_ENABLED=false
   RETRIEVAL_ADR_INDEXING_ENABLED=true
   RETRIEVAL_ADR_ADMIN_TRIGGER_ENABLED=true
   RETRIEVAL_ADR_BACKFILL_ENABLED=false
   RETRIEVAL_ADR_SEMANTIC_ENABLED=false
   ```
3. **Database backup, then restart:** take a `pg_dump` of the operational
   database, then `docker compose up --build -d`. This applies V103–V105 (the
   operational migration authorized as part of this run). Check the Flyway
   version is 105.
4. **Readiness** must be `READY`; record the response. Any `BLOCKED` stops the
   run.
5. **Dry-run plan:** record the chunks, provider calls and digest. Check that
   the provider calls fit the free-tier RPD the human recorded; otherwise stop.
6. **Index:** `POST …/retrieval/adr/backfill` for the `devlog-ai` source.
   Monitor coverage (`expected_chunks` / `indexed_chunks` / `status`) and quota
   status. A quota suspension is expected behaviour: wait for automatic
   probes, and never force-resume repeatedly.
7. **Verify:** coverage is `COMPLETE`. Set `RETRIEVAL_ADR_SEMANTIC_ENABLED=true`
   and restart the backend. Run one context request (for example
   `get_engineering_context` on a design question) and record that semantic
   ADR candidates appear alongside lexical ones.
8. **Human after-check:** confirm in the Google console that the tier is still
   Free, billing is still absent, and the usage counters match the provider
   calls.
9. **Record the evidence** in the Story: readiness, plan, coverage, quota
   events, call counts, the human billing attestation, and any deviation.

**Rollback / kill switch** (any time, no data loss):
`RETRIEVAL_ADR_SEMANTIC_ENABLED=false` and
`RETRIEVAL_ADR_INDEXING_ENABLED=false`, optionally `EMBEDDING_PROVIDER=` with
no key, then restart the backend and AI Engine. The ADR semantic channel
returns empty, lexical retrieval is unchanged, and the chunk projection stays
in place. The migrations are additive, so no down-migration is needed. If
billing is ever found linked, stop immediately and roll back.

## 8. Decision points for human validation

- **P1 (D1):** keep one Story with two phases and two authorizations, rather
  than two Stories. *Recommended:* the evidence and guardrails stay together,
  and Phase B cannot start without its own authorization.
- **P2 (D2):** change the Compose default `RETRIEVAL_SEMANTIC_ENABLED` to
  `false`. *Recommended:* this is an observable default change, but it has no
  behavioural effect today because the channel is inert.
- **P3 (D4/D5):** add the AI Engine descriptor and the Core readiness endpoint.
  *Recommended:* misconfiguration is caught with zero provider calls.
- **P4 (D6):** add the content guard, blocking at indexing and skipping the
  semantic channel at query time. *Recommended:* it addresses Google's "no
  sensitive, confidential or personal information" rule on unpaid services.
  Its patterns are deliberately conservative.
- **P5 (D7):** no proactive pacing; rely on 0267 and the 0269 budgets.
  *Recommended.*
- **P6:** no ADR amendment for Phase A, because these are operational
  guardrails under ADR-080 D7, D13 and D14. *Recommended.* An amendment would
  be needed only if the reviewer wants the content guard recorded as an
  architectural invariant.
- **P7:** settle the human acceptance of Stories 0266/0267 (and the 0266
  status divergence) **before Phase B**, since Phase B exercises their code
  live. *Recommended.* This does not block Phase A.
