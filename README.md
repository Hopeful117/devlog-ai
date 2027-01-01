# DevLog AI

> Build traceable, human-validated knowledge from a software repository.

DevLog AI analyzes Git repositories through deterministic collectors, builds an immutable project
context, and asks an AI engine for structured interpretations. AI output is never trusted directly:
it becomes a proposal that must be accepted by a human before it is promoted to immutable trusted
knowledge: an Insight or, for a bounded Git evolution, an Engineering Event.

The project includes a usable Angular MVP for the complete traceable interaction flow, REST APIs,
OpenAPI documentation, and traceable Deliverables generated from human-validated Insights.

## Current capabilities

- Create, edit, archive, and permanently delete projects, and manage their Git repository sources.
- Clone and synchronize repository workspaces at a branch, tag, or commit.
- Initialize or refresh project understanding on demand for one explicitly selected active Git
  Source, with history import and concurrency-safe reuse of equivalent active work.
- Collect versioned Facts about repository metadata, builds, Spring, Docker, documentation, and
  test structure.
- Derive deterministic, traceable Observations from Facts.
- Produce immutable Project Profile and AnalysisContext snapshots.
- Select intent-relevant knowledge deterministically with explicit budgets, metadata, and SHA-256 digests.
- Diagnose partial collection and expose analysis warnings.
- Run an asynchronous Core-to-AI workflow with correlation IDs, retries, and structured logs.
- Generate structured Insight Proposals from versioned Intents.
- Build deterministic, versioned Prompts with output contracts, traceability metadata, and content digests.
- Validate proposals manually and promote accepted Insight Proposals to immutable Insights.
- Explicitly analyze one complete non-root Git commit against its first parent, review grounded
  Engineering Event proposals individually, and query accepted events with full revision provenance.
- Retrieve Insights by project, analysis, type, and severity.
- Use an Angular engineering dashboard to manage Projects and Sources, launch guided Analyses,
  monitor deterministic and AI execution, review evidence, decide Proposals, and consult Insights.
- Generate traceable user-facing Deliverables exclusively from human-validated Insights.
- Build bounded, ranked Repository Context from multi-module source/test/configuration paths, Git
  history, changed files, ADRs, project documentation, and validated knowledge.
- Optionally index repository evidence in PostgreSQL/pgvector and combine lexical and semantic
  retrieval with deterministic reciprocal-rank fusion.
- Provide Engineering Story Context so external engineering workflows can use repository evidence
  for discovery and prioritization before verifying exact behavior in the current repository.
- Enrich a bounded set of selected source and test evidence with revision-traceable text while
  keeping configuration content excluded and the repository authoritative.
- Expose Core capabilities through the MCP Server, including project-scoped engineering context,
  Story Agent operations, history search, resources, delegation, and bounded runtime observability.
- Configure user-authorized ChatGPT OAuth or separately enrolled provider credentials without
  sending provider secrets through Core callbacks, MCP responses, prompts, or browser storage.

Capabilities that depend on deployment configuration or provider availability are explicitly
feature-flagged. The Mock provider remains available for deterministic local tests; it is not the
default Docker runtime.

## Knowledge pipeline

```text
Git repository
      ↓
Evidence → Facts → Observations → Project Profile
                                      ↓
                              AnalysisContext + Intent
                                      ↓
                           SelectedKnowledge snapshot
                                      ↓
                                  AI Engine
                                      ↓
                              Insight Proposal
                                      ↓
                              Human validation
                                      ↓
                            Trusted, immutable Insight
                                      ↓
                          Deliverable Generation
                                      ↓
                         Generated Deliverable
```

The Java Core owns repositories, deterministic knowledge, workflow state, validation, and trusted
Insights. Its Knowledge Selection Engine ranks, deduplicates, and budgets project knowledge for the
resolved Intent. The Python AI Engine only interprets the immutable `SelectedKnowledge` supplied by
the Core. It does not read repositories or create trusted knowledge directly.

Repository Evidence and Trusted Knowledge remain distinct. Deterministic evidence helps locate and
prioritize relevant project material; validated Insights carry human-approved interpretation. When
DevLog assists an engineering workflow, the current repository remains the source of truth for
implementation details and verification.

At the AI boundary, the Core sends a provider-independent `PromptRequest`. The AI Engine builds an
immutable `Prompt`, and the configured provider only adapts it to its API. Prompt versions,
SHA-256 content digests, provider/model identifiers, and selection digests are persisted with AI Tasks
without logging complete prompt content.

Prompt Version expresses the governed semantics of a template, while Prompt Digest identifies its
exact normalized rendered content. Both are retained on historical AI Tasks for audit and replay
verification.

## Architecture

| Component    | Technology                    | Responsibility                                           |
| ------------ | ----------------------------- | -------------------------------------------------------- |
| Core backend | Java 21, Spring Boot 4.1, JPA | Domain model, collection, orchestration, validation, API |
| AI Engine    | Python 3.12, FastAPI          | Intent-driven structured interpretation and provider boundary |
| Frontend     | Angular 22, RxJS, SCSS        | Reactive project workspace and Human-in-the-Loop review  |
| MCP Server   | Java, Spring AI MCP           | Agent tools/resources and delegated Core access          |
| Database     | PostgreSQL 17, pgvector, Flyway | Durable state, migrations, and optional retrieval index |
| Identity     | Keycloak 26                   | Local OIDC authentication and project authorization      |
| Runtime      | Docker Compose                | Local orchestration of all five services                 |

Important documentation:

- [Architecture](docs/architecture.md)
- [Knowledge model](docs/knowledge-model.md)
- [Pipeline](docs/pipeline.md)
- [Logging policy](docs/logging-policy.md)
- [AI Engine documentation](ai-engine/README.md)
- [Frontend documentation](frontend/README.md)
- [Manual MVP test guide](frontend/docs/manual-mvp-test.md)
- [Architecture Decision Records](docs/decisions/)
- [Roadmap](docs/roadmap.md)

## Quick start with Docker

### Requirements

- Docker Engine with the Compose plugin
- Git, only for cloning this repository
- Approximately 3 GB of free memory for the five services

The default Docker runtime uses the user-authorized ChatGPT OAuth provider. Select the Mock
provider explicitly when you need a deterministic credential-free environment.

### Installation

```bash
git clone <repository-url>
cd devlog-ai
docker compose up --build -d
docker compose ps
```

Wait until `frontend`, `postgres`, `ai-engine`, and `keycloak` are healthy and the backend is
running. Flyway applies the database migrations automatically when the backend starts. The frontend
requires a local Keycloak login; the imported development realm provides the local OIDC clients. For
the first local login, create a development user in the Keycloak admin console at
`http://devlog.localhost:18084/admin` using the local administrator credentials.

Available services:

| Service          | URL                                     |
| ---------------- | --------------------------------------- |
| Frontend         | http://devlog.localhost:18083           |
| Core API         | http://localhost:18080                  |
| Swagger UI       | http://localhost:18080/swagger-ui.html  |
| OpenAPI JSON     | http://localhost:18080/v3/api-docs      |
| AI Engine health | http://localhost:18081/health           |
| PostgreSQL       | `localhost:18082`                       |
| Keycloak         | http://devlog.localhost:18084           |

Docker Compose starts the complete frontend, PostgreSQL, Java Core, AI Engine, and Keycloak runtime.
The frontend serves its production build, supports Angular deep links, and forwards same-origin
`/api` requests to Java Core through the internal Compose network. Keycloak imports the development
realm from `docker/keycloak/devlog-realm.json`; do not use its default local credentials in a
production deployment.

Useful commands:

```bash
docker compose logs -f frontend backend ai-engine
docker compose stop
docker compose down
```

`docker compose down` preserves the database and repository workspaces in named volumes. Adding
`--volumes` deletes that local data.

## Configuration

Docker Compose accepts environment variables from the shell or a local `.env` file.

### Local ports

DevLog uses a dedicated host range while preserving conventional ports inside the Compose network:

| Variable         | Host default | Container target |
| ---------------- | ------------ | ---------------- |
| `BACKEND_PORT`   | `18080`      | `8080`           |
| `AI_ENGINE_PORT` | `18081`      | `8000`           |
| `POSTGRES_PORT`  | `18082`      | `5432`           |
| `FRONTEND_PORT`  | `18083`      | `8080`           |

Override any host publication through the shell or ignored `.env` file. Internal service URLs
continue to use `backend:8080`, `ai-engine:8000`, and `postgres:5432`.

The public AI Engine origin is shared with Core for browser-facing OAuth and enrollment links and
with the Engine for cookie security. In the standard loopback topology it follows `AI_ENGINE_PORT`;
set `AI_ENGINE_PUBLIC_BASE_URL` explicitly when a public hostname or reverse proxy changes that
origin. This is separate from Core's internal `AI_ENGINE_BASE_URL` (`http://ai-engine:8000`).
OAuth callback and frontend return URLs remain distinct endpoints and may require matching explicit
configuration for a custom topology.

### AI provider

The DevLog runtime defaults to ChatGPT OAuth for the internal DevLog Agent:

```bash
LLM_PROVIDER=openai_chatgpt \
CHATGPT_OAUTH_ENABLED=true \
docker compose up --build -d
```

For deterministic credential-free tests, explicitly select the mock provider:

```bash
LLM_PROVIDER=mock docker compose up --build -d
```

To use OpenAI with an API key:

```bash
LLM_PROVIDER=openai \
LLM_MODEL=gpt-5.6-luna \
LLM_API_KEY=<api-key> \
docker compose up --build -d
```

Main settings:

| Variable                     | Default        | Purpose                             |
| ---------------------------- | -------------- | ----------------------------------- |
| `LLM_PROVIDER`               | `openai_chatgpt` | `openai_chatgpt` for runtime OAuth, `mock` for tests, or another configured provider |
| `LLM_MODEL`                  | `gpt-5.6-luna` | Model used by the OpenAI provider   |
| `LLM_API_KEY`                | empty          | Required for API-key providers      |
| `CHATGPT_OAUTH_ENABLED`      | `true`         | Enables the runtime ChatGPT OAuth provider |
| `LLM_TIMEOUT_SECONDS`        | `30`           | LLM request timeout                 |
| `LLM_MAX_OUTPUT_TOKENS`      | unset          | Per-generation output ceiling. Unset: 6000 for Story Context in Core, 2500 for other AI Engine uses |
| `CORE_CALLBACK_MAX_ATTEMPTS` | `5`            | Maximum callback attempts           |
| `BACKEND_LOG_LEVEL_APP`      | `INFO`         | Application log level               |
| `AI_ENGINE_LOG_LEVEL`        | `INFO`         | AI Engine log level                 |
| `POSTGRES_DB`                | `devlog_ai`    | Database name                       |
| `POSTGRES_USER`              | `devlog`       | Database user                       |
| `POSTGRES_PASSWORD`          | `devlog`       | Local database password             |

`LLM_MAX_OUTPUT_TOKENS` is the shared per-generation operational ceiling for
Core authorization and AI Engine provider requests. Story Context fails closed
when this ceiling is absent, invalid, or below the active completion policy's
minimum (2,048 tokens for REDUCED, 4,096 for STANDARD, and 8,192 for COMPLEX
under the current policy). The 6,000 default permits REDUCED and STANDARD Story
Context and keeps the provider request at or below that ceiling; COMPLEX
requests fail closed unless a compatible higher value is explicitly configured.
This is a per-generation ceiling, not a cumulative task budget.

The installation operator can replace Core's ceiling at run time, from the
`settings/ai` page or the `set_story_context_output_allowance` MCP tool (from 256
to 32768, all projects, from the next request). The stored value takes precedence
over the variable in Core, and every change is kept. The AI Engine applies the
variable to Story Context only when it is set.

### Authentication and credentials

Local application authentication is provided by Keycloak. The Compose realm is imported from
`docker/keycloak/devlog-realm.json`; its development administrator defaults to `admin` / `admin` and
must be replaced outside local development. The frontend uses the `devlog-core` OIDC client and the
backend validates the `devlog-core` audience. MCP delegation uses a separate configured actor client
and agent principal.

ChatGPT OAuth credentials remain inside the AI Engine credential store. Core receives only bounded
status and an opaque binding; OAuth access tokens, refresh tokens, authorization codes, and API keys
must never be placed in `.env.example`, URLs, logs, prompts, callbacks, or browser storage. Provider
configuration and credential enrollment are available from `/settings/ai` when the corresponding
provider is enabled.

Additional provider credentials supported by the AI Engine include OpenAI API keys, Gemini, Anthropic,
and OpenRouter. User-configured credentials use encrypted AI Engine storage and do not silently fall
back to another provider or credential.

### Retrieval configuration

PostgreSQL runs the `pgvector/pgvector:pg17` image. Retrieval remains optional and independently
configurable:

| Variable                         | Compose default | Purpose                                      |
| -------------------------------- | --------------- | -------------------------------------------- |
| `RETRIEVAL_LEXICAL_FULLTEXT_ENABLED` | `true`      | Enable lexical retrieval                     |
| `RETRIEVAL_SEMANTIC_ENABLED`     | `true`          | Enable semantic retrieval when embeddings work |
| `RETRIEVAL_BACKFILL_ENABLED`     | `false`         | Enable embedding backfill                    |
| `RETRIEVAL_CAPTURE_ENABLED`      | `false`         | Capture bounded live evaluation data         |

The effective backend defaults can also be overridden by the Spring configuration. If semantic
retrieval is unavailable, the deterministic lexical/context pipeline remains authoritative; no
semantic result is treated as trusted knowledge.

Collector limits can be adjusted with `COLLECTION_MAX_FILES`, `COLLECTION_MAX_FILE_SIZE`,
`COLLECTION_MAX_TOTAL_BYTES`, `COLLECTION_MAX_FACTS_PER_TYPE`, and
`COLLECTION_COLLECTOR_TIMEOUT`.

For production-like backend behavior, set `SPRING_PROFILES_ACTIVE=prod`. This disables Swagger and
OpenAPI, disables JPA Open Session in View, and emits ECS-compatible structured JSON logs. Secrets
and non-default database credentials must be supplied by the deployment environment.

## Running an analysis from the dashboard

The normal MVP path is:

1. Ensure a Project exists in Core, then open http://devlog.localhost:18083/projects and select it.
2. Register and activate a Git repository Source in the Project workspace.
3. Choose a Core-provided Intent and optional structured User Guidance.
4. Create and explicitly launch the Analysis.
5. Monitor deterministic diagnostics and AI Task status on `/analyses/:id`.
6. Inspect provider/model, Guidance snapshot, selection and prompt versions/digests, and proposals.
7. Open **Review proposals** to process the Analysis queue without leaving the review workspace.

The review projection is available at
`GET /api/v1/analyses/{analysisId}/proposal-review?page=0&size=10`. It returns stable pending-first
ordering, Analysis-wide progress counts, bounded evidence summaries, persisted decisions, and
resulting Insights. The web interface uses one `POST /api/v1/validations` per proposal: only the
signed-in human project owner may decide, and Core records the account it verified. On projects that
enable it, the MCP tool `decide_proposals` submits a batch the user confirmed in the client (ADR-094).
No decision is automatic. The same kind of dialog lets Claude follow, archive or delete a project once the installation
enables it (ADR-095); `compose.sh projects` does it from the shell. The direct
`/proposals/{id}` API and `/proposals/:id` UI route remain the audit surfaces.
8. Open a Proposal, inspect its rationale and evidence, then explicitly accept or reject it.
9. Confirm that only a Core-accepted Proposal appears as an immutable validated Insight.

The frontend calls Java Core exclusively for analysis workflow. It does not construct prompts, accept
Proposals automatically, or expose provider credentials. When the Mock provider is selected, it
identifies itself as `mock` / `deterministic-v1` and returns zero Proposals unless deterministic test
output is configured.

With the default OAuth provider, connect an eligible ChatGPT account from `/settings/ai` before
launching an analysis. OAuth consent and provider eligibility are external prerequisites; use
`LLM_PROVIDER=mock` for a credential-free local workflow.

Project names and descriptions can be edited from the project cockpit. Editing preserves the
project UUID and slug, so existing project URLs remain stable. Permanent deletion is a separate
danger-zone action that requires entering the exact project name. It removes the project and its
DevLog-owned database records through transactional PostgreSQL cascades; it never deletes connected
remote Git repositories or filesystem workspaces.

For a complete Mock/provider walkthrough and troubleshooting, use the
[manual MVP test guide](frontend/docs/manual-mvp-test.md).

## Running an analysis through the API

The complete API is documented in Swagger. The minimal workflow is:

1. Create a project with `POST /api/v1/projects`.
2. Register a public Git repository with `POST /api/v1/sources`.
3. List available Intents with `GET /api/v1/intents`.
4. Create an analysis with `POST /api/v1/analyses`.
5. Start it with `POST /api/v1/analyses/{analysisId}/workflow`.
6. Inspect proposals with `GET /api/v1/proposals/analysis/{analysisId}`.

7. Accept or reject a proposal with `POST /api/v1/validations`.
8. Retrieve trusted knowledge with `GET /api/v1/insights/analysis/{analysisId}`.

Project management also exposes:

- `PUT /api/v1/projects/{slug}` to update the name and/or description while preserving the slug;
- `PATCH /api/v1/projects/{slug}/archive` for the reversible lifecycle action;
- `DELETE /api/v1/projects/{slug}` for permanent deletion, returning `204 No Content` after the
  complete database transaction succeeds.

Unknown projects use the standard `404 ENTITY_NOT_FOUND` response. Invalid updates return the
standard validation contract, and duplicate project names return `409 RESOURCE_CONFLICT`.

The versioned REST API is grouped by domain rather than by frontend screen. The main surfaces are:

| Area | Representative endpoints |
| ---- | ------------------------- |
| Projects and Sources | `/api/v1/projects`, `/api/v1/sources` |
| Analyses and AI tasks | `/api/v1/analyses`, `/api/v1/ai-tasks` |
| Proposals and validation | `/api/v1/proposals`, `/api/v1/validations`, `/api/v1/insights` |
| Deliverables | `/api/v1/deliverables` |
| Stories and change briefings | `/api/v1/projects/{projectId}/stories`, `/api/v1/projects/{projectSlug}/stories/{storyId}/change-briefing` |
| Decisions, milestones, artifacts, challenges | `/api/v1/decisions`, `/api/v1/milestones`, `/api/v1/artifacts`, `/api/v1/challenges` |
| Timeline and project context | `/api/v1/projects/{projectId}/timeline`, `/api/v1/projects/{projectSlug}/context` |
| History and evidence | `/api/v1/project-history`, `/api/v1/evidence/resolve` |
| AI configuration | `/api/v1/ai/catalog`, `/api/v1/ai/configuration` |

Swagger is the authoritative request and response contract for these APIs. The examples below focus
on the smallest complete workflows rather than reproducing the full endpoint catalog.

Project Understanding uses `POST /api/v1/projects/{projectId}/understanding-executions`. Its body
contains `sourceId`, optional `targetRevision`, and optional `userGuidance`. The Source must be an
active Git Source belonging to the Project. Core resolves `describe-project-v1`, snapshots Source
provenance, imports history, and returns an Analysis with outcome `CREATED` or `REUSED`. Equivalent
pending/running work is reused across clients; terminal work never prevents a later refresh.
Preparation failures create no Analysis, while failures after start retain a traceable failed
execution. Proposals still require explicit human validation before becoming Trusted Knowledge.

Repository freshness is checked only on explicit request. Use
`POST /api/v1/projects/{projectId}/freshness-checks` with `{"sourceId":"<uuid>"}` to fetch the
Source's current default commit and compare it with the latest completed default-revision
`describe-project/v1` understanding for that exact Source. The versioned result is `CURRENT`,
`PARTIALLY_FRESH`, `STALE`, `NO_BASELINE`, or `UNKNOWN`, with `behind` naming what is late. `CURRENT`
requires the import, the analysis and, when enabled, the ADR index to match that commit.
`GET /api/v1/projects/{projectId}/freshness-checks/latest?sourceId=<uuid>` reads the last successful
explicit result without contacting Git. A resolution failure returns
`503 SOURCE_REVISION_UNAVAILABLE` and preserves existing knowledge and the previous successful
check. Freshness guidance never launches understanding or validates proposals automatically.

### Maintenance Findings

Context-maintenance findings are exposed through the bounded read endpoint:

```text
GET /api/v1/projects/{projectId}/maintenance-findings
```

Deterministic maintenance evaluation is triggered explicitly through:

```text
POST /api/v1/projects/{projectId}/maintenance-findings/evaluations
```

The current evaluation slice can:

* create `STALE_PROJECT_UNDERSTANDING` when a persisted project freshness check
  reports `STALE` for an active Source;
* create `MISSING_PROJECTION_REFRESH` when active Sources exist without any
  persisted freshness check, meaning the freshness projection itself is missing
  for part of the Project.
* create `PROJECTION_REFRESH_GAP` when projection freshness is lagging behind
  repository changes;
* create `STALE_HUMAN_CONTEXT_INPUT` when human context inputs may be stale;
* create trusted-knowledge duplicate-debt findings from the existing duplicate
  audit for:
  * exact duplicates;
  * bounded semantic duplicate candidates;
  * review-oriented overlap such as richer-successor cases.

The evaluation response returns:

* `version`
* `projectId`
* `createdCount`
* `skippedCount`
* `createdFindings`

The response returns project-scoped operational records with explicit
classification:

* `contextSurface`
* `issueType`
* `severity`
* `status`
* `suggestedAction`
* `humanReviewRequired`
* `summary`
* `details`
* timestamps

#### Workflow Actions

Maintenance findings support a bounded human-reviewed remediation workflow:

**Standard Actions:**

* `POST /api/v1/projects/{projectId}/maintenance-findings/{findingId}/acknowledgements`
* `POST /api/v1/projects/{projectId}/maintenance-findings/{findingId}/dismissals`
* `POST /api/v1/projects/{projectId}/maintenance-findings/{findingId}/resolutions`

Each action records:

* who acted;
* when they acted;
* the action type;
* an optional or required rationale, depending on the action.

**Remediation Actions:**

For findings requiring corrective action, dedicated remediation endpoints are available:

* `POST /api/v1/projects/{projectId}/maintenance-findings/{findingId}/actions/refresh-projection`
  Triggers batch freshness check for all active sources.
  Available for: `PROJECTION_REFRESH_GAP`

* `POST /api/v1/projects/{projectId}/maintenance-findings/{findingId}/actions/archive-context-input`
  Archives the stale human context input.
  Available for: `STALE_HUMAN_CONTEXT_INPUT`

* `POST /api/v1/projects/{projectId}/maintenance-findings/{findingId}/actions/refresh-missing-projection`
  Triggers batch freshness check for missing projections.
  Available for: `MISSING_PROJECTION_REFRESH`

* `POST /api/v1/projects/{projectId}/maintenance-findings/{findingId}/actions/refresh-understanding`
  Chains freshness check with project understanding re-analysis.
  Available for: `STALE_PROJECT_UNDERSTANDING`

* `POST /api/v1/projects/{projectId}/maintenance-findings/{findingId}/actions/merge-duplicate`
  Merges exact duplicate insights, keeping the canonical one.
  Available for: `TRUSTED_KNOWLEDGE_EXACT_DUPLICATE`

* `POST /api/v1/projects/{projectId}/maintenance-findings/{findingId}/actions/resolve-semantic-duplicate`
  Resolves semantic duplicate insights based on assessment recommendations.
  Available for: `TRUSTED_KNOWLEDGE_SEMANTIC_DUPLICATE`

#### Workflow Coverage

| Finding Type | Acknowledge | Dismiss | Resolve | Auto-Resolve | Remediation Action |
|-------------|-------------|---------|---------|--------------|-------------------|
| PROJECTION_REFRESH_GAP | ✅ | ✅ | ✅ | ❌ | Refresh projection |
| STALE_PROJECT_UNDERSTANDING | ✅ | ✅ | ✅ | ✅ | Chain: freshness → understanding |
| MISSING_PROJECTION_REFRESH | ✅ | ✅ | ✅ | ✅ | Refresh missing projection |
| STALE_HUMAN_CONTEXT_INPUT | ✅ | ✅ | ✅ | ✅ | Archive context input |
| TRUSTED_KNOWLEDGE_EXACT_DUPLICATE | ✅ | ✅ | ✅ | ❌ | Merge exact duplicate |
| TRUSTED_KNOWLEDGE_SEMANTIC_DUPLICATE | ✅ | ✅ | ✅ | ❌ | Resolve semantic duplicate |
| TRUSTED_KNOWLEDGE_OVERLAP_REVIEW | ✅ | ✅ | ✅ | ❌ | Human review only |

### Engineering Story Context

The current asynchronous Story Agent protocol is exposed through versioned Core endpoints:

```text
GET  /api/v1/story-context-agent/projects/{projectSlug}/context
POST /api/v1/story-context-agent/projects/{projectSlug}/tasks
POST /api/v1/story-context-agent/projects/{projectSlug}/task-bindings
POST /api/v1/story-context-agent/tasks/{aiTaskId}/callback
GET  /api/v1/story-context-agent/tasks/{aiTaskId}/snapshot
GET  /api/v1/story-context-agent/tasks/{aiTaskId}/result
POST /api/v1/story-context-agent/tasks/{aiTaskId}/investigation/actions
POST /api/v1/story-context-agent/snapshots/{snapshotId}/follow-up
```

The protocol creates bounded, project-authorized context tasks and supports callbacks, snapshots,
results, bounded investigation actions, and follow-up requests. AI output remains transient until
Core validates the response; the current repository remains authoritative for implementation details.
The evaluation-only `task-bindings` endpoint reserves a user-bound task and credential binding
without dispatching provider work; it is used to prepare the isolated direct-investigator treatment.
The direct `POST /api/v1/projects/{projectSlug}/story-agent` adapter is also available for the
DevLog Story Agent integration.

The following endpoint is the older compatibility projection and remains useful for direct bounded
HTTP access:

Complete Engineering Stories should be submitted in a JSON request body so their size is not
limited by the HTTP request target:

```bash
curl -X POST \
  "http://localhost:18080/api/projects/<project-id>/engineering-story-context" \
  -H "Content-Type: application/json" \
  --data-binary '{"description":"<complete Engineering Story>"}'
```

The default response is the versioned Agent-Ready projection of `EngineeringStoryContext`. It keeps
the Project Context and selected Repository Context evidence, but replaces full score maps and
individual rejected-candidate decisions with final scores, bounded non-duplicated reasons and
aggregate counts. The adapter contract remains `repositoryContext.evidence` with stable
`reference` and `summary` fields.

Use `?detail=full` only for diagnostics and auditing. That mode returns the complete rich
Repository Context, including criterion weights, explanations, diagnostics and every selection
decision; it is intentionally not suitable for direct injection into an agent context window.

The compact response exposes both the authoritative `repositoryContextDigest` and a
projection-specific `projectionDigest`. Its accounting covers the canonical semantic JSON while
excluding generated time, digest and accounting fields to avoid self-reference. Complete HTTP wire
bytes may therefore be slightly larger. The projection uses a 32 KiB / 8,192 estimated-token
default limit and mechanically removes related references, extra reasons, declaration payloads,
content text and finally tail evidence when necessary. It never re-ranks evidence or promotes a
rejected candidate.

Selected `SOURCE_FILE` and `TEST_FILE` evidence may include a compact `content` object describing
complete, truncated, skipped, or unavailable bounded text. `CONFIG_FILE` and all other evidence
kinds remain content-free. Returned content comes from DevLog's synchronized Git revision and is
context for navigation; verify exact behavior against the current working repository.

Selected Java source/test evidence may also include an additive `symbols` object. It reports a
bounded outcome and structured classes, interfaces, records, enums, annotation declarations,
constructors, methods, annotations, parameters, modifiers, return types, and source locations from
the synchronized revision. This is syntax-only navigation context: DevLog does not infer method
behavior, calls, dependency resolution, framework wiring, or source/test relationships. Malformed,
unsupported, skipped, unavailable, and failed extraction remain explicit and do not remove path or
content evidence.
The symbol phase deterministically considers only the highest allocated files that fit both the
configured file limit and a reserved compact-outcome budget. Every considered file has an explicit
outcome; later selected Java evidence remains unchanged rather than receiving metadata that would
exceed the global context budget. A response warning identifies this bounded condition.
For compatibility with existing consumers and short descriptions, the GET operation remains
available:

```text
GET /api/projects/{projectId}/engineering-story-context?description={description}
```

Projection limits are configurable with:

- `ENGINEERING_STORY_AGENT_CONTEXT_MAX_BYTES` (default `32768`);
- `ENGINEERING_STORY_AGENT_CONTEXT_MAX_ESTIMATED_TOKENS` (default `8192`);
- `ENGINEERING_STORY_AGENT_CONTEXT_MAX_REASONS` (default `3`);
- `ENGINEERING_STORY_AGENT_CONTEXT_MAX_RELATED_REFERENCES` (default `3`).

DevLog logs bounded snapshot, Repository Context and projection durations. Adapter failures remain
non-blocking for Repository Analysis through the established `DEVLOG_CONTEXT_ERROR` fallback.

Example validation of an Insight Proposal:

```json
{
  "proposalId": "<proposal-uuid>",
  "decision": "ACCEPTED",
  "comment": "Reviewed against the referenced evidence.",
  "validatedBy": "<validator-uuid>",
  "insightSeverity": "INFO"
}
```

`insightSeverity` is mandatory when accepting an Insight Proposal because severity expresses human
business importance, not model confidence. Rejecting a proposal never creates an Insight.

Currently registered Intents are `describe-project-v1`, `generate-readme-v1`, and
`architecture-overview-v1`. Arbitrary free-form prompts are intentionally rejected.

An analysis may include optional, structured User Guidance without changing its Intent:

```json
{
  "projectId": "<project-uuid>",
  "type": "ARCHITECTURE_REVIEW",
  "intentId": "architecture-overview-v1",
  "userGuidance": {
    "focus": "Distributed architecture",
    "audience": "Recruiters",
    "levelOfDetail": "Concise",
    "writingStyle": "Pedagogical",
    "outputContext": "Portfolio",
    "priorities": ["Explain Docker before Spring Boot"]
  }
}
```

Guidance only controls emphasis and presentation. It cannot introduce Insight categories, alter
the output schema, weaken grounding rules, or override the selected Intent.

## MCP integration

The MCP Server is a thin transport adapter over Java Core capabilities. It exposes project-scoped
engineering context, Story Agent operations, project history search, and read-only resources for
Stories, Decisions, Insights, Engineering Events, commits, and freshness. It does not construct a
second context model and is not the authority for evidence identity, authorization, trust promotion,
or repository state.

MCP access uses bearer authentication and, where configured, Keycloak-backed delegation. The actor
client, agent principal, and allowed projects are deployment settings. OAuth provider tokens and
repository credentials never appear in MCP requests, responses, traces, or resources. The MCP module
is built separately from Core and follows the same authorization and trust boundaries.

## Importing deterministic project history

The first vertical slice of [ADR-035](docs/decisions/ADR-035.md) and
[ADR-036](docs/decisions/ADR-036.md) imports the Git history of a configured repository into Java
Core. It persists immutable factual commit metadata, ordered parents, first-parent file changes,
line statistics and binary-file flags. Repository identity plus the full commit hash is unique, so
re-importing the same history is idempotent.

Core also constructs a bounded `CommitDiffAnalysisContext` containing deterministic file
categories, language hints, directly modified ADR/roadmap references, evidence references and
truncation warnings. It stores no unrestricted raw patch and creates no trusted interpretation.
Future AI interpretation must enter through a versioned Intent and the existing immutable Proposal
validation lifecycle.

API endpoints:

- `POST /api/v1/project-history/repositories/{repositoryId}/imports`
- `GET /api/v1/project-history/projects/{projectId}/commits`
- `GET /api/v1/project-history/repositories/{repositoryId}/commits/{commitHash}/context`

The optional `revision` query parameter selects an explicit import target. Context limits are
configured with `HISTORY_CONTEXT_MAX_FILES` and `HISTORY_CONTEXT_MAX_CHANGED_LINES`.

## Repository-first analysis context

[ADR-037](docs/decisions/ADR-037.md) is implemented by a deterministic
`RepositoryContext` assembled during knowledge selection. It layers the current Analysis,
repository Facts and Observations, recent Git history, directly identified ADR and roadmap
knowledge, validated Insights, previous analyses and project documentation. Repository evidence is
ranked using the versioned Intent and optional User Guidance, but guidance cannot create evidence or
override repository facts.

The context is stored inside the immutable selected-knowledge snapshot of each AI task. Every item
contains an evidence reference, its repository layer, a bounded factual summary and related
references. The AI Engine accepts only those exact references in generated Proposals. No full
repository, unrestricted source file or raw Git diff is added to the prompt.

Repository-context limits are configurable with:

- `REPOSITORY_CONTEXT_MAX_EVIDENCE_ITEMS` (default `60`);
- `REPOSITORY_CONTEXT_MAX_SUMMARY_CHARACTERS` (default `500`);
- `REPOSITORY_CONTEXT_MAX_HISTORY_ITEMS` (default `20`);
- `REPOSITORY_CONTEXT_MAX_TOKENS` (default `6000`).

Selected source/test content adds three independent limits:

- `REPOSITORY_CONTEXT_CONTENT_MAX_FILES` (default `6`);
- `REPOSITORY_CONTEXT_CONTENT_MAX_CHARACTERS_PER_FILE` (default `4000`);
- `REPOSITORY_CONTEXT_CONTENT_MAX_TOTAL_CHARACTERS` (default `12000`).

These limits always remain subordinate to the complete Repository Context token budget.

Java symbol extraction has separate bounds:

- `REPOSITORY_CONTEXT_SYMBOL_MAX_FILES` (default `6`);
- `REPOSITORY_CONTEXT_SYMBOL_MAX_INPUT_CHARACTERS` (default `200000`);
- `REPOSITORY_CONTEXT_SYMBOL_MAX_SYMBOLS_PER_FILE` (default `40`);
- `REPOSITORY_CONTEXT_SYMBOL_MAX_TOTAL_SYMBOLS` (default `120`);
- `REPOSITORY_CONTEXT_SYMBOL_MAX_COMPONENT_CHARACTERS` (default `300`);
- `REPOSITORY_CONTEXT_SYMBOL_MAX_TOKENS` (default `1500`);
- `REPOSITORY_CONTEXT_SYMBOL_MAX_PARSE_DURATION` (default `500ms`);
- `REPOSITORY_CONTEXT_SYMBOL_MAX_TOTAL_DURATION` (default `2s`).

Symbols are extracted only after global selection and before bounded content allocation. Their token
allowance is part of, not additional to, the complete Repository Context budget. The phase reserves
compact outcome metadata before parsing and stops expanding its deterministic considered set when
the next outcome cannot fit.

### Repository Context Engine

[ADR-038](docs/decisions/ADR-038.md) turns repository-first selection into an explicit Core
pipeline:

```text
Context Profile
→ independent Context Collectors
→ deterministic Evidence Ranking
→ diverse Evidence Selection
→ token budget
→ RepositoryContext
```

The initial collectors cover the current Analysis, deterministic Facts and Observations, Git
history, and existing Core knowledge such as ADR decisions, roadmap milestones, validated Insights,
previous analyses and documentation artifacts. Collectors implement a common interface and carry
their identifier and version in extraction metadata, so adding a collector does not require changes
to the engine. Repository-structure collection recognizes source and test roots at module-relative
path boundaries and allocates its bounded file candidates across source, test and configuration
evidence before deterministic ranking and selection.

Profiles currently distinguish project state, architecture review, documentation, README
generation, release summary, knowledge extraction and history analysis. The context snapshot records
the selected profile, token allocation, ranking reasons, selected/discarded decisions and evidence
provenance. Context construction remains entirely inside Java Core; the AI Engine only interprets
the bounded result.

After path-level selection, a versioned enrichment phase may attach bounded source/test text. It
does not rerank evidence, read configuration content, or create trusted knowledge. When more
selected files are eligible than the content limit permits, the versioned allocation policy uses
the existing final score followed by uncapped typed semantic and guidance match strength; the
evidence reference is only the final deterministic tiebreaker. Each eligible content state exposes
the allocation policy, rank and bounded reasons. When the remaining token budget is tighter than
the character bounds, metadata for all eligible decisions is reserved first and the remaining
content budget is shared across the available slots. An early long file therefore cannot silently
consume either later content slots or their explanations. Final token estimates, decisions,
warnings and the digest are calculated from the returned evidence. The policy still reasons from path-level
metadata, not source semantics, and the current repository remains authoritative. See
[ADR-044](docs/decisions/ADR-044.md).

The rich Repository Context is an internal diagnostic and provenance model. The Engineering Story
endpoint derives a separate compact transport projection after final enrichment and accounting;
the projection does not change collection, ranking, selection or AI-task snapshots. See
[ADR-046](docs/decisions/ADR-046.md).

### Context Intelligence and Evidence scoring

[ADR-039](docs/decisions/ADR-039.md) adds a deterministic decision layer before the Context Engine.
Each versioned Intent references one or more predefined Context Profiles. The initial compositions
are:

- `describe-project-v1` → `project-state-v1` + `history-v1`;
- `architecture-overview-v1` → `architecture-v1` + `history-v1`;
- `generate-readme-v1` → `documentation-v1` + `project-state-v1`.

Context Intelligence composes the profile weighting and diversity policies into a versioned
`ContextPlan`. Evidence is then scored independently on semantic relevance, architectural
relevance, historical relevance, recency, deterministic source confidence, and User Guidance
alignment. The final 0–100 score is the weighted result of those visible criteria; collectors no
longer assign an arbitrary final relevance score.

The serialized score also retains uncapped semantic and guidance match strength for deterministic
post-selection allocation when several files saturate the same capped criterion. This precision
does not change global evidence ranking or diverse selection.

The baseline scoring policy remains deterministic lexical and metadata comparison. In addition, the
current repository contains an optional embedding index in PostgreSQL/pgvector, a semantic retrieval
collector, and reciprocal-rank fusion with lexical results. Embeddings and semantic retrieval are
feature-flagged and may be disabled when the configured embedding provider is unavailable. Evidence
confidence describes the reliability of its deterministic source (for example Git or validated
knowledge); it is not model confidence, business severity, or a truth probability. Every snapshot
records the profile composition, policy versions, criterion values, weights, final score and
explanations.

## Generating Deliverables

ADR-034 adds a second, deliberately separate AI responsibility. Analysis AI proposes knowledge;
Deliverable AI communicates knowledge that humans have already accepted. From a Project workspace,
choose one of `PROJECT_DESCRIPTION`, `README`, `ARCHITECTURE_SUMMARY`,
`PORTFOLIO_DESCRIPTION`, `TECHNICAL_SUMMARY`, or `BLOG_ARTICLE`, then specify audience, style,
language, and optional bounded guidance.

For the shortest user flow, accept one or more proposals, return to the source Analysis, then use
**Generate a Deliverable** immediately below its Validated Insights. This sends the Project and
Analysis scope to Core and opens the persisted result when generation completes.

Core selects only persisted `Insight` records. Facts, Observations, AnalysisContext, source code,
pending Proposals, and rejected Proposals never enter the Deliverable request. Every generated
result stores its source Insight IDs, generation time, prompt version/digest, provider, and model.

API endpoints:

- `POST /api/v1/deliverables`
- `GET /api/v1/deliverables/{id}`
- `GET /api/v1/deliverables/project/{projectId}`
- `GET /api/v1/deliverables/analysis/{analysisId}`

The Angular detail route is `/deliverables/:id`. Generated Markdown-compatible content is displayed
as safe text rather than injected HTML.

## Local development without Docker

### Requirements

- Java 21
- PostgreSQL 17 available on `localhost:18082`
- Python 3.10 or newer
- uv (Python project manager)
- Node.js 22 and npm for the Angular frontend
- Git

Create the PostgreSQL database and credentials expected by
`backend/src/main/resources/application.properties`, or override `DB_URL`, `DB_USERNAME`, and
`DB_PASSWORD`.

Start the AI Engine:

```bash
cd ai-engine
uv sync --locked --extra dev
LLM_PROVIDER=mock uv run --locked --extra dev uvicorn app.main:app --reload --port 18081
```

In another terminal, start the Core:

```bash
cd backend
./mvnw spring-boot:run
```

In another terminal, start Angular:

```bash
cd frontend
npm install
npm start
```

The standalone dashboard remains available at http://localhost:4200 and proxies `/api` to the
standalone Core at http://localhost:18080.

### Tests

```bash
cd backend
./mvnw test
```

Backend integration tests require PostgreSQL with the configured development credentials.

```bash
cd ai-engine
uv run --locked --extra dev pytest
```

```bash
cd frontend
npm test          # unit tests (Vitest via @angular/build:unit-test)
npm run build
```

Frontend end-to-end tests (Playwright, target the running Docker stack at
`http://localhost:18083`):

```bash
cd frontend
npx playwright install chromium   # once, downloads the browser binary
npm run e2e                       # run e2e tests
npm run e2e:report                # open the HTML report
```

Frontend unit tests can be run headless/non-watching for CI with `npx ng test --watch=false`.

### Backend coverage and local SonarQube

The backend Maven lifecycle runs the complete test suite, generates the JaCoCo XML report, and
enforces at least 80% bundle line coverage:

```bash
cd backend
./mvnw clean verify
```

SonarQube is an additional local quality signal. It is not a replacement for Maven tests or the
JaCoCo check. The project pins the official Sonar Maven scanner and uses project key `devlog-ai`.
The default server is `http://localhost:9000`; override it with `-Dsonar.host.url=<url>` when needed.

Create a Project Analysis Token in SonarQube under **My Account → Security**, then expose it only to
the current private shell session:

```bash
export SONAR_TOKEN='<private-project-analysis-token>'
cd backend
./mvnw clean verify sonar:sonar -Dsonar.qualitygate.wait=true
```

For repeated local use, the token may instead be stored as `SONAR_TOKEN=...` in the repository-root
`.env`, which Git ignores. Maven does not load that file automatically; load it from `backend` before
running the same command:

```bash
set -a
source ../.env
set +a
./mvnw clean verify sonar:sonar -Dsonar.qualitygate.wait=true
```

Never commit `.env` or place the token in `.env.example`, Maven settings, scripts, documentation, or
Story artifacts. An absent or rejected token must fail the scanner explicitly. A successful Maven
build, JaCoCo check, or scanner upload does not by itself mean that the SonarQube Quality Gate
passed; use the final scanner result and the project page in SonarQube as separate evidence.

Common failure boundaries:

- `No plugin found for prefix 'sonar'` means the project-declared scanner could not be resolved;
- HTTP `401` means `SONAR_TOKEN` is absent, invalid, expired, or unauthorized for `devlog-ai`;
- a connection failure means the configured SonarQube server is unavailable;
- a failed Quality Gate is a real quality result and must not be reported as successful validation.

The GitHub workflow in `.github/workflows/quality.yml` runs four quality jobs on pull requests:

- backend Maven tests, JaCoCo coverage, and uploaded test artifacts;
- frontend lint, formatting, headless unit tests with coverage, and production build;
- Playwright SPA smoke tests against a static production build;
- an aggregate quality gate that fails when any required job fails or is cancelled.

It does not submit to the developer's local SonarQube instance. Connecting CI to a securely
reachable SonarQube service is a separate infrastructure decision.

## Project status and next steps

Implemented foundations include the domain model, deterministic repository collection, diagnostic
reporting, immutable project profiles, AnalysisContext construction, deterministic knowledge
selection, intent-driven AI processing, human validation, production-oriented correlation logging,
immutable Insight promotion, and a reactive Angular dashboard covering the first complete
Project-to-Insight workflow. They also include validated-Insight-based Deliverable generation,
deterministic Git history and Engineering Event workflows, optional pgvector-backed hybrid retrieval,
MCP agent capabilities, Keycloak-backed application access, and bounded Story Agent context APIs.

The main remaining product work and limitations are:

- richer editable/exportable projections built from generated Deliverables;
- authenticated reviewer attribution in proposal validation; application authentication and project
  authorization are implemented, but the current MVP reviewer identity remains browser-local;
- richer comparison and document-projection interfaces;
- durable AI job execution instead of in-process background tasks;
- credential management for private repositories;
- production deployment, monitoring, and backup configuration;
- local-model support, if justified by a future ADR;
- provider eligibility, OAuth consent, and external service availability outside DevLog's control.

The authoritative roadmap is maintained in [docs/roadmap.md](docs/roadmap.md). Architectural changes
must remain consistent with the accepted ADRs in [docs/decisions](docs/decisions/).

## Design principles

- Deterministic evidence before probabilistic interpretation.
- The Core remains the source of truth.
- The AI Engine never reads repositories directly.
- AI output is a proposal, never trusted knowledge.
- Human validation is mandatory.
- Every Insight remains traceable to its Project, Analysis, proposal, Intent, context, Facts, and
  Evidence.
- Validated Insights are immutable and independent from their future presentation.
