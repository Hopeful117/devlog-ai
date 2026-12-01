# Story 0270 — Repository Analysis

Reference: `origin/main` at `ddd1745f`, which includes Stories 0268 and 0269.
Evidence comes from the repository and from Google's public Gemini API pages,
read on 2026-12-01. No provider call and no generative Story Agent call were
made.

## 1. Activation surface today

| Surface | State | Consequence |
|---|---|---|
| `docker-compose.yml` backend env `RETRIEVAL_SEMANTIC_ENABLED` | default **`true`** | The project-wide channel is on in the operational stack. It is inert only because `embedding.space.*` is empty (0268). |
| `RETRIEVAL_LEXICAL_FULLTEXT_ENABLED` | default `true` | Unaffected. |
| `RETRIEVAL_ADR_INDEXING_ENABLED` / `_BACKFILL_` / `_ADMIN_TRIGGER_` / `_ADR_SEMANTIC_` | default `false` | ADR indexing and retrieval are off. |
| Backend env: `RETRIEVAL_EMBEDDING_MODEL`, `RETRIEVAL_EMBEDDING_SPACE_*`, `RETRIEVAL_EMBEDDING_QUOTA_*`, `RETRIEVAL_ADR_MAX_*` | **not passed by Compose** | They cannot be set without editing Compose. The model default `text-embedding-3-small` is rejected by the Gemini adapter (`REQUESTED_MODEL_NOT_SUPPORTED`). |
| AI Engine env `EMBEDDING_PROVIDER`, `EMBEDDING_API_KEY` | passed, empty | With no independent provider, the AI Engine falls back to the LLM provider. ChatGPT OAuth is reported "unavailable" for embeddings. |
| `.env.example` | only `GEMINI_API_KEY=` (LLM) | No embedding activation documentation. |

## 2. Expected Gemini identity (from Stories 0266 and 0268)

- Requested model `gemini-embedding-2`; resolved model
  `models/gemini-embedding-2`; 1536 dimensions; profile
  `asymmetric-search-text-v1`.
- Core space key:
  `vs1:gemini:models/gemini-embedding-2:1536:cosine:asymmetric-search-text-v1`.
- `RestEmbeddingClient` checks shape and identity fields. Core verifies the
  space after each call (0268). There is **no way to check the configuration
  before a call**: the AI Engine exposes only `POST /api/v1/embeddings`,
  `/health` and an LLM configuration test.

## 3. Quota and budgets

- `EmbeddingQuotaScopeService.status()` exposes the scope state, and
  `GET /api/v1/admin/retrieval/embedding-quota-suspension` serves it. The
  defaults are provider label `configured` and scope `default`.
- Story 0269 budgets (32 / 400 / 400) and the dry-run plan are available. The
  current corpus has **85 ADRs → 244 chunks**, so a first full run makes about
  244 provider calls.
- Every context request with `adr-semantic.enabled` embeds the question once
  (the query side).

## 4. Data leaving the system

- Indexing sends the ADR chunk texts (`docs/decisions`, internal design
  documents).
- Querying sends the question text built by the Story Agent or context
  request. It may quote Story or repository content.
- Corpus scan on `ddd1745f`: **0** email addresses, **0** key-like tokens
  (`sk-`, `AIza`, `ghp_`, PEM private keys, JWT-like) and **0** `/home/` paths.
  No check exists for future ADRs or for queries.

## 5. Google public terms and pricing (2026-12-01; terms effective 2026-03-23)

- **Unpaid services:** content may be used to provide, improve and develop
  Google products and ML. Human reviewers may read inputs and outputs, after
  the data is disconnected from the account, key and project. Users must
  **not** submit sensitive, confidential or personal information.
- **Paid services:** not used for product improvement; logged for a limited
  time for abuse, safety and legal purposes.
- **Paid status:** Gemini API use is paid only through a Cloud project with an
  **active billing account**. AI Studio upgrades a project to Tier 1 once
  billing is set up.
- **Pricing for `gemini-embedding-2`:** free-tier text input is free of
  charge; paid is $0.20 per 1M text input tokens. The "used to improve our
  products" row says Yes on free and No on paid.
- **Limits:** applied per project, not per key; the daily quota resets at
  midnight Pacific. The exact free-tier RPM/TPM/RPD for embedding models were
  **not found** on the page read. The human must read them from the project's
  AI Studio rate-limit view.
- **Region:** if API clients are made available to users in the EEA,
  Switzerland or the UK, only paid services may be used. The paid-service data
  terms are described as applying in those regions. How this applies to
  internal, single-developer use is **not interpreted here** (Decision Record
  Q4).

## 6. Code locations for Phase A

- Compose and env: `docker-compose.yml` (backend and AI Engine services),
  `.env.example`.
- AI Engine: `app/api/embeddings.py` (router), `app/core/dependencies.py`
  (`get_embedding_service`), `app/providers/gemini_embeddings.py` (constants),
  `app/providers/openai.py`, `app/schemas/embedding.py`.
- Core:
  - `retrieval/space/VectorSpaceIdentityResolver`
  - `retrieval/chunking/AdrIndexingPlanService` and `AdrChunkPlanner` (plan
    and budgets)
  - `retrieval/quota/EmbeddingQuotaScopeService.status()`
  - `retrieval/service/AdrIndexingAdminService.resolveTarget` (owner, gate,
    source and revision guard)
  - `AdrIndexingRunService.acceptInventory` (guard placement before queuing)
  - `SemanticRetrievalContextCollector.discoverAdrCandidates` and `collect`
    (query guard placement)
- Core → AI Engine HTTP: `retrieval/config/EmbeddingClientConfig`
  (`embeddingRestClient`), which is reusable for the descriptor GET.

## 7. Divergences and open items

- Story 0266 status differs between the repository (`IN_PROGRESS`) and DevLog
  (`COMPLETED`). Stories 0266 and 0267 have no recorded human acceptance.
  Phase B depends on their behaviour (the Gemini adapter and quota
  suspension), so the human may want to settle their acceptance first
  (decision point P7).
- Starting the backend in Phase B applies migrations V103–V105 to the
  operational database. That is an operational migration and needs explicit
  authorization within Phase B.
