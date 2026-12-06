# Story 0289 — Provider-independent Bootstrap

## Acceptance result

**PROVIDER_INDEPENDENT_BOOTSTRAP_READY_FOR_MERGE**

All AC01–AC10 have local implementation evidence on branch
`story/0289-provider-independent-bootstrap`, based on
`3ef77898391f311bc1c0a8ada14c750e9b22aa61`. Story
`14426cfa-338c-4b77-a37b-1c75086a158f` remains `IN_PROGRESS`; this report does
not accept or close it. ADR-089 remains `DRAFT`.

The report distinguishes isolated runtime evidence from simulated test evidence.
No provider, external generation, external embedding, operational ingestion,
synchronization, or indexing was invoked. The active installation was not used
or evaluated.

## AC01–AC10 evidence

| Criterion | Result | Evidence and boundary |
|---|---|---|
| AC01 — Provider-free standard startup | PASS | Isolated Compose stack started with blank `LLM_PROVIDER` / `EMBEDDING_PROVIDER` and no provider credentials. AI Engine `/health` returned `healthy`, `generationCapability=NOT_CONFIGURED`, `embeddingCapability=NOT_CONFIGURED`, and `chatgptEnrollment=NOT_CONFIGURED`; Core health was `UP`. |
| AC02 — Distinct capability conditions | PASS | Engine health/configuration tests, provider-resolution tests, Core execution-authorization tests, and embedding configuration tests exercise capability, provider, credential, and task-binding distinctions. Generation and embedding configuration are separate. |
| AC03 — No implicit fallback | PASS | AI Engine configuration/provider tests cover no provider, explicit `mock`, explicit supported providers, and independent embedding-provider behavior. No unset provider selects `mock` or another provider. |
| AC04 — No implicit AI effects on startup/recovery | PASS | On isolated startup, `ai_tasks`, `retrieval_indexing_queue`, `repository_sync_jobs`, and `retrieval_documents` each contained zero rows. Simulated missing-embedding tests prove no provider I/O and preserve queued work without consuming attempts. |
| AC05 — Non-generative availability | PASS | Playwright traversed authenticated project list/detail/overview against the isolated Core. A browser visit to `/settings/ai` used the synthetic identity and received HTTP 200 from live `/api/v1/ai/catalog` and `/api/v1/ai/configuration`. `DocumentaryContextCoreHttpIntegrationTest`: 3 passed, including `DOCUMENTARY_STRICT` behavior and zero generation, embedding, submission, investigation, ingestion, and indexing boundary events. |
| AC06 — Existing configuration and identity preservation | PASS — human-arbitrated | Explicit provider and mock settings retain their behavior; preference, identity, association, credential, and binding contracts remain unchanged and are covered by targeted tests. Human arbitration accepts that the former implicit Compose `openai_chatgpt` and Engine `mock` defaults become provider-unconfigured: lack of an explicit value is not a user choice. No compatibility parameter, installation marker, fallback, or migration was added. |
| AC07 — Protected invariants | PASS | No budget, ranking, or `DOCUMENTARY_STRICT` implementation was changed. The documentary integration suite passed with the expected strict boundaries. |
| AC08 — Truthful, redacted diagnostics | PASS | Provider-free health returned capability labels without secret values while application health remained healthy. The authenticated settings page and live Core configuration/catalog endpoints loaded successfully. |
| AC09 — Recovery and revocation | PASS | Targeted Core task timeout/recovery, credential association/revocation outbox, authorization, embedding quota, and queue tests passed. Revocation and maintenance mechanisms remain enabled. |
| AC10 — Retain and resume blocked work | PASS | Persisted queue fixtures remain `PENDING`, clear their claim, retain zero attempts, and expose `EMBEDDING_PROVIDER_NOT_CONFIGURED` when capability is absent. Tests cover ready task-scoped provider bindings, rejection of non-ready/mismatched/expired/revoked execution bindings, and authorization-gated manual quota resumption. Provider configuration alone does not grant authorization or trigger bulk resumption. |

### AC06 compatibility and migration deferral

The approved behavior change is limited to the implicit defaults:

- Former Compose default `openai_chatgpt` → provider not configured.
- Former Engine default `mock` → provider not configured.
- Explicit provider selection → preserved.
- Explicit `mock` selection → preserved.

Existing installations whose behavior depended only on an inherited default
will therefore start without that provider selected. **Existing Installation
Migration** is responsible for identifying the effective pre-update behavior,
distinguishing explicit configuration from inherited defaults, offering a
deliberate way to preserve prior behavior, validating the target configuration,
and avoiding silent changes to credentials or preferences. That migration is
deferred; Story 0289 does not migrate or inspect the active installation.

## Final validation

- **AI Engine:** full `uv run --locked --extra dev python -m pytest -q
  --junitxml=/tmp/opencode/story-0289-ai-engine-junit.xml` run: 1,216 tests;
  0 failures, 0 errors, 0 skips; 229.190 seconds; completed without interruption.
- **Core — persisted-work/recovery group:** 40 tests passed, 0 failures/errors,
  across workflow, embedding client, backfill, queue processor/gate, and quota
  service tests.
- **Core — authorization/configuration/revocation group:** 54 tests passed,
  0 failures/errors.
- **Core — additional targeted group:** 50 tests passed, 0 failures/errors.
  These are separate invocations and are not summed as unique tests.
- **MCP / `DOCUMENTARY_STRICT`:** 3 tests passed, 0 failures/errors.
- **Frontend browser:** 3 Playwright tests passed: SPA shell, authenticated
  project journey, and AI-settings enrollment UI. A separate Playwright browser
  visit verified live authenticated catalog/configuration responses (200/200)
  from the isolated provider-free Core.
- **Frontend quality:** lint and Prettier checks passed; Angular unit tests:
  60 files / 335 tests passed; production build succeeded. Build reported the
  existing `project-maintenance-section.scss` budget warning (135 bytes over
  its 4.00 kB budget).
- **Compose / isolated runtime:** Compose configuration validation passed;
  full Docker image build and isolated stack health checks passed. The isolated
  database began with all four work/document tables empty. `git diff --check`
  passed.
- **Dependency install note:** `npm ci` reported 50 dependency audit findings
  (1 low, 29 moderate, 16 high, 4 critical). No dependency or lockfile changes
  were made to address these unrelated findings.

## Configuration-surface measure

- One existing logical parameter: `LLM_PROVIDER`.
- Three defaults harmonized: `.env.example`, Compose, and AI Engine settings.
- New parameters: zero.
- Standard startup requires no real provider or provider credential.

This is not a claim of global configuration-catalog reduction.

## Isolated resources and limits

The Story-specific Compose project used ports 19080–19084, a dedicated network,
synthetic Keycloak identity, synthetic secrets, and dedicated Postgres,
workspace, and AI-binding volumes. Services are stopped after validation.
Containers and the following volumes are retained:

- `devlog-story0289-test_devlog-postgres-data`
- `devlog-story0289-test_devlog-workspaces`
- `devlog-story0289-test_devlog-ai-bindings`

The temporary Compose inputs and synthetic environment remain under
`/tmp/opencode/provider-bootstrap-0289/`. The generated browser bearer-token
fixture was removed. The active installation on ports 18080–18084 remained
running and untouched. No real provider credentials were read or used.

`gitleaks` was not installed; final secret review was manual. Test fixtures
contain synthetic credential strings only.
