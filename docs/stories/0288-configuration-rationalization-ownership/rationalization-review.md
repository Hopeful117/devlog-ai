# Story 0288 — Configuration Rationalization & Ownership

Reference: `29515198a7eb910b497390d130accdce13b68828`. This report is
documentary, not a change to installation behavior or an authorization to
implement. Story 0288 is `IN_PROGRESS`
(`89b65a64-35e8-4c1d-86bf-a1e2eac9e34e`, base = reference, no target).
ADR-089 is human-approved in content, `DRAFT` and not Git-integrated.

```text
DEVLOG_PREFLIGHT: DOCUMENTARY_EXCEPTION
STORY_AGENT_EXECUTED: false
SCOPE: CONFIGURATION_RATIONALIZATION_AND_OWNERSHIP_COMPLETION
```

**Result:** there is one bounded, reproducible static catalog and a concrete
target contract. The highest-value change is to remove real AI provider setup
from the installation's critical path, while retaining provider preferences,
credentials and task authorization in their existing domains. A second change
is to configure the installation topology once and derive proven relationships.
Changing the file format without addressing these couplings would preserve the
complexity. No reduction has yet been obtained at runtime.

## Catalog, scope and baseline

[`configuration-catalog.json`](configuration-catalog.json) is the data source.
JSON supports repeated bindings and provenance, and explicit unknowns without
flattening list-valued fields. `bindingEvidence` is the raw inventory:
`[component, representation, name]` plus source line, role and, when safe, a
declared scalar. Entries tie that inventory to distinct parameter candidates
and decisions. `aliases` are representations of an entry in the scoped source
flow, **not** five interchangeable ways of setting it everywhere;
`dependencies` preserves directed composition and fallback edges. The original
ten IDs and their individual review were retained. In particular,
`database.connection` now represents JDBC targeting, not its username/password;
`frontend.auth.endpoint` represents the browser origin, not the realm/issuer;
and `SCA_CALLBACK_SECRET` is a conditional fallback, not an alias for every
service secret.

Reproduce from the dedicated worktree:

```sh
python3 docs/stories/0288-configuration-rationalization-ownership/catalog-static.py --check
python3 docs/stories/0288-configuration-rationalization-ownership/catalog-static.py --baseline
```

The script reads **Git blobs at the pinned revision**, not the active
environment, stores, Keycloak clients, token files or `.env`. It reads Core
and MCP properties, Java property references and binding declarations, Python
literal reads and selected settings consumers, versioned Compose service
settings and interpolation, `.env.example`, frontend environment and proxy,
selected Keycloak import fields, container images and commands, workflow and
build settings, MCP launch/deploy/status options, and selected Core persisted
fields. Technical references and original mode are carried per binding.
Arbitrary strings are withheld; `[sourceOnly]` means see the cited versioned
declaration, not an active value. Secret defaults are redacted; known empty
inputs are distinguished from an unavailable default.

| Family | Scoped keys | Reconciled candidate IDs | Reviewed / static binding / routing or declaration only |
|---|---:|---:|---:|
| 1. Bootstrap, network, storage | 51 | 30 | 1 / 18 / 11 |
| 2. Authentication, identity, secrets | 108 | 47 | 3 / 35 / 9 |
| 3. Providers, models, preferences | 64 | 29 | 2 / 27 / 0 |
| 4. Execution, budgets, retrieval, flags | 184 | 79 | 3 / 73 / 3 |
| 5. MCP server and supervisor | 36 | 30 | 1 / 21 / 8 |
| 6. Frontend | 22 | 22 | 0 / 22 / 0 |
| 7. Build, CI, deployment | 75 | 75 | 0 / 62 / 13 |
| 8. Internal and historical | 167 | 132 | 0 / 110 / 22 |
| **Total** | **707** | **444** | **10 / 368 / 66** |

- **1,194 pinned files searched**, 1,304 deduplicated occurrences by scoped
  key/reference/role, **190 unique env/interpolation spellings**. After
  reconciling literal one-to-one mappings and selected shared bindings, 111
  entries have multiple distinct spellings; 263 scoped representations are in
  excess of one per entry. These are separate measures, never added together.
  `444` is a count of **identity groups in this catalog**, not of all
  installation settings or of individually validated product parameters.
- Evidence levels: 10 individually retained reviews, 368 code/contract
  binding candidates (the consumer can be the loader, framework or build
  step), 19 routed without a proved consumer, 47 declaration-only. The last
  two classes are listed by ID; 46 entries have unknown responsibility.
  Generic suggested authority is not confirmation of current ownership.
  All 444 effective installed values and the full distribution of live
  ownership/precedence are unmeasured. Of these entries, 434 have not
  undergone the same individual review as the original ten.
- **103 distinct base Compose interpolation names** form the known operator
  input surface of that file, not 103 mandatory decisions. **Three** distinct
  blank default inputs must be supplied or generated for the default
  `openai_chatgpt`/OAuth branch to validate: `CHATGPT_EXT_AGENT_HOST_ID`,
  `DEVLOG_CREDENTIAL_ENCRYPTION_KEY`, and `DEVLOG_SERVICE_AUTH_SECRET`.
  This is a startup lower bound for that branch, not the count of operator
  choices or of cross-stack readiness requirements.
- **Four directly exposed AI UI inputs** in the inspected UI: provider,
  model, Advanced output limit and conditional API-key entry. Authentication
  method follows provider in this UI and is stored separately. Connection,
  save, test and revoke are operations rather than configuration fields.
  Evidence: `frontend/src/app/features/ai-configuration/simple-ai-configuration-page.{ts,html}`.
  Total user/admin exposure across alternate install modes is **unknown**.
- The bounded Playwright/CI named-input set has **four spellings**, with
  `PLAYWRIGHT_SERVE` present in both launcher and CI: the static serve flag,
  serve port, base URL and pinned evaluation repository input. These are
  dev/test inputs, not an exhaustive total. Workflow action inputs and test
  topology are separate scoped bindings, not additional spellings of these names.
- **Ten** groups have multiple component scopes, including the shared
  PostgreSQL name routed by Compose. This is a lower bound for shared
  settings; several shared **contracts** in the matrix below connect distinct
  parameters. **Ten** groups have differing whitelisted scalars; see the
  exact list in JSON. Role/path matter: container vs host port and build poll
  cadence are expected scope differences. This metric does not cover
  redacted values, general URL drift, incomplete/empty defaults or effective
  deployment differences.
- Action counts are disjoint by primary action in JSON: **357 preserve, 26
  retain-protected**, four scoped retain variants, **four** candidates to
  derive, **one** to internalize, **one** to relocate, **two** to investigate
  for potential deprecation, 46 investigate, one investigate derivation,
  and two investigate divergence. Tags `G`/`H` do not override the responsibility
  class (e.g. `B` for a credential). Unknowns do not get a removal recommendation.
- **Target projection (a distinct denominator)**: two standard operator
  decisions for a new installation (durability/recovery and initial admin
  identity), zero required AI-provider inputs, three non-secret AI preference
  controls retained after startup, plus credential enrollment when chosen.
  Remote/external topology requires other decisions; there is no percentage
  reduction calculated across different populations.

**Coverage limits.** The scan is not a general language parser: composed
keys, reflective access, framework/distribution-specific injection and
environment forwarding are bounded by the patterns in the script. It does
not inventory every transitive library option. Some keycardinalities (e.g.
build step occurrences) measure declared controls even if users cannot edit
them. Current authoritative local shell/profile values, Keycloak's live DB
and client inventory, all third-party MCP client configs, and actual user
rows were not inspected. The previous installation evidence shows the
`phase-b-compose.sh` carry-forward mechanism and deployment overlays;
observed setting **names** include `JAVA_TOOL_OPTIONS`,
`REPOSITORY_OBSERVATION_ENABLED`, `DEVLOG_REPOSITORY_OBSERVATION_ENABLED`,
`KEYCLOAK_MCP_AGENT_PRINCIPAL_ID`, `RETRIEVAL_ADR_*` and `EMBEDDING_*`.
Their machine-specific values are excluded; named JVM settings for observation
and Query Understanding have code references in the pinned catalog. Neither
the overlay name nor the relaxed Spring spelling proves an applied value.

## Precedence and defaults

The following chains describe the relevant source contracts. They do not
assert that every branch was exercised or that an active service received
the result.

| Mode | Effective chain in the studied configuration | Verification |
|---|---|---|
| Compose base / E2E | Interpolation uses exported shell, then selected env-file or normal `.env` discovery, then expression fallback; later files overlay service settings. Service `environment` is a separate step, overriding same-name image `ENV`. An explicit `run -e` is a one-off override, not a default of `up`. | [Compose source and tests](https://github.com/docker/compose/blob/main/pkg/e2e/compose_environment_test.go) and offline render described below. `.env.example` is not loaded implicitly. |
| Core and Java MCP direct | In ordinary launch: CLI argument, application JSON, JVM system property, OS env, external/profile/bundled config data, binding or code default in that order. A directly supplied canonical property can supersede an application placeholder, while the env alias supplies the placeholder value. This does not equate related names or imply simultaneous resolution. | [Spring configuration order](https://github.com/spring-projects/spring-boot/blob/main/documentation/spring-boot-docs/src/docs/antora/modules/reference/pages/features/external-config.adoc), both Java properties files; no JVM launched. Core `prod` changes JPA/docs/logging, not runtime provider preferences. |
| Core flags from shell/overlays | `JAVA_TOOL_OPTIONS` `-D` input and service env are separate sources. For observation, the placeholder in Core is `REPOSITORY_OBSERVATION_ENABLED`; another spelling must be established against the binder rather than inferred. | Layer named in earlier local inventory. No replay of active overrides. |
| AI Engine direct / packaged | Injected process env, then explicit Python default and conditional fallbacks; settings parsed, validated and cached. For Gemini LLM key: Gemini-specific, then Google-specific, then generic; independent embedding requires its own compatible provider/key. A user preference row does not change `Settings`. | `ai-engine/app/core/config.py:56–241`, `app/core/dependencies.py:32–88,144–188`. Core readiness and the `/health` endpoint are distinct. |
| MCP supervised | Parent env/defaults, then child env export: bearer, issuer, JWKS and actor are written by the supervisor, audience defaulted if absent. Child Java still resolves its own property sources. Deploy `--target` can override the candidate destination, not the path the running supervisor watches. | `tools/devlog_mcp/runtime.py:338–380,881–898`, `deploy.py:193–226`; no reconnect, restart or token acquisition. |
| Frontend | Build selects the Angular environment; installed nginx proxies `/api`; development has separate proxy configuration. Forge/CI or build variables are not browser runtime overrides unless explicitly relayed. | `frontend/angular.json:34–75`, `frontend/src/environments/environment*.ts`, `frontend/nginx.conf:14–21`, `frontend/proxy.conf.json`; no build. |
| Data and identity | PostgreSQL bootstrap inputs are mapped to client connection settings by Compose, not to an automatic rotation of existing roles. Keycloak realm import is a bootstrap source; identity already persisted is separate. Core user rows determine preferences per principal and readiness metadata; authorization/binding is checked at execution. | `docker-compose.yml:43–46,193–243`, `docker/keycloak/devlog-realm.json`, `AiUserConfigurationService.java:110–158`, ADR-074/075/077. No persisted values read. |

| Declared difference | Direct/bundled | Base Compose or build source | Disposition |
|---|---|---|---|
| LLM provider | `mock` | `openai_chatgpt` (also example) | Material bootstrap difference; keep both current behaviors until explicit inactive semantics. |
| OAuth enabled | `false` | `true` (also example) | Coupled to provider; not proof of any external call. |
| LLM timeout | 90 s | 90 s; example 30 s if imported | Why example differs unresolved. |
| Core HTTP read timeout | 5 s | 100 s | Distinct from provider timeout; preserve pending deadline review. |
| Core context max tokens | 6000 | 12000 | Material budget difference, no normalization authorized. |
| Documentary char limits | 4000/file, total 12000 | 20000/document, total 25000 | Preserve named policy; these are document limits, not file enrichment limits. |
| Lexical full-text | `false` | `true` | Deterministic retrieval difference; no ranking change. |
| Core `server.port` | 18080 | 8080 internally, default 18080 host publication | Different network scopes, deliberate topology in seed files. |
| Frontend polling | dev 2000 ms | build default 5000 ms | Different build scopes. Do not equate with Story Agent poll. |
| Issuer | supervisor loopback, Core blank direct | base uses `devlog.localhost`; E2E overrides Core/Keycloak to `host.docker.internal` | Endpoint difference, not another identity model; E2E does not rewrite the frontend issuer setup. |

**Offline evidence:** rendered only versioned Compose files with an isolated
environment and `--env-file /dev/null`, selected non-sensitive keys from
`config --format json`, then repeated with `LLM_TIMEOUT_SECONDS=71` and with
the versioned E2E overlay. The base emitted the Compose defaults above;
the shell variant emitted `71`; the E2E variant changed the Core issuer
and preserved the inspected budgets. This is an experiment on Compose
resolution, **not** on running services. Java/Python resolution and persisted
precedence above are code/contract findings.

## Shared parameters and contracts (AC14)

The identity listed is either a JSON group ID or a named contract connecting
independently configurable groups. Use the existing installation inputs and
Core authorization; no central configuration service is proposed.

| Shared identity or related contract | Current sources, consumers and mismatch | Proposed owner, distribution and cutover checks |
|---|---|---|
| `identity.oidc.issuer`, `.audience` | Core and MCP verify; supervisor supplies issuer to child. Keycloak hostname, frontend origin, realm, browser client ID and token audience are distinct; a blank verifier audience omits that check. Issuer/audience mismatch rejects authenticated use. | Installation identity owner distributes verifier values from explicit issuer and registrations. Test browser login and both verifiers before cutover; preserve subjects, audience and memberships. No blank-audience fallback. |
| `identity.oidc.jwks` and token endpoint | Supervisor derives a local default and uses separate token and key endpoints; MCP consumes the JWKS endpoint. A wrong endpoint/keys can break authentication; changing the endpoint does not change issuer equivalence. | Installation identity owner; decide allowed URL derivation and enforce issuer/reachability, TLS and rotating keys. Preserve legitimate overridden locations until validated. |
| `identity.mcp.agent-principal`; actor/allowlist/project scope | Core expects allowlisted actors plus agent identity and scope; launcher expects one actor. MCP can resolve a local technical actor while Core rejects undelegated or out-of-project use. Token bearer, delegation token and delegation audience are different. | Identity owner registers actors; Core owns membership and delegation. Map existing actors individually; authorize each client and retain human delegation checks. No implicit user reassignment; see `RequestAuthenticatedPrincipalResolver.java`, `FailClosedMcpAuthenticatedPrincipalProvider.java`, ADR-077. |
| `mcp.authentication.transport-bearer` | Supervisor acquires short-lived bearer and supplies Java MCP; stale/mismatched credentials make authenticated calls fail. Direct MCP and supervised paths differ. | Identity provider issues to the authorized actor; supervisor renews under its existing contract. Verify reconnect, in-flight handling and no credential exposure; no copied tokens or fallback to human identity. |
| `network.core.mcp-base-url` and directional internal endpoints | Launcher/status/MCP use their caller's Core address; AI Engine `CORE_BASE_URL`, Core `AI_ENGINE_BASE_URL` and nginx upstream are separate. A DNS/port mistake can isolate only one path. | Installation networking owns a topology with caller locations and distinct public/internal addresses. Preserve explicit port/origin overrides; validate direction, reachability and auth without inferring health from another caller. |
| `network.ai.public-base-url`, `frontend.auth.endpoint`, browser/CORS/callbacks | Core builds enrollment links, Engine uses its public-origin scheme for the cookie `Secure` choice. CORS, provider OAuth callback, browser return URL and frontend public OIDC endpoint differ. Changing host publication alone does not update them. | Installation networking and identity owners publish validated origins; derive only within selected topology. Verify redirects/browser-origin policy and scopes before changing any current URL. |
| `postgresql.env.postgres_db`; `database.connection`, DB login | `POSTGRES_DB` is a Compose input to initialization and to the constructed JDBC URL; default port is a publication choice. `POSTGRES_USER/PASSWORD` are mapped to Core client settings, not synonyms for durable roles. `pg_isready` alone does not prove credentials or schema. | Installation DB administrator owns durable database identity and rotations; bootstrap wires ref to target driver config; preserve volume and identities and confirm actual role/schema, not just container health. |
| `service.authentication.secret`; legacy callback/HMAC | Dedicated secret is consumed by Core and Engine; Engine uses nonempty primary then `SCA_CALLBACK_SECRET`, Core can resolve a defined blank primary before the nested fallback. Invalid signature can return 401; missing binding auth can return 503. Human-confirmation signer is separate; its full route/consumer is not proved. | Installation security owns secret distribution and rotation. Verify both directions, clock windows and empty-input behavior; no retirement until legacy callers and signer consumers proven. Core authorization unaffected. |
| `ai.execution.output-token-ceiling`, timeouts and policy budgets | `LLM_MAX_OUTPUT_TOKENS` feeds both Core Story Context preflight and AI Engine fallback/cap. Engine may lower an authorized allowance; cannot increase it on Story Context. Other modes can supply explicit allowances. Core task recovery, HTTP timeouts, Engine provider/callback retries and MCP submit/poll are distinct; poll timeout need not cancel a task. | Core owns task policy and authorized ceiling; Engine enforces compatible limits, operator owns network timing. Compare units/values and compatibility before rollout; **open:** which safe mismatch blocks startup vs operation. Preserve budget/ranking and no fallback. Evidence: `StoryContextBudgetPreflight.java`, `ai-engine/app/providers/base.py:49–128`, `DevLogStoryAgentTool.java:370–424`. |
| Artifact + process path (`mcp.artifact.path`) | `deploy --target`, client commands and the supervisor watch may refer to different paths. Publication or probe success does not prove the active client loaded the checksum. | Installation owner resolves release artifact; verify loaded hash, compatibility and per-client reload/reconnect without touching unrelated clients. Preserve deliberate overrides. |
| Core preference/association ↔ AI Engine credential/binding | One principal owns the non-secret choice and opaque association; Engine owns encrypted credential. Missing key/handle or actor mismatch must not choose another credential. | Core retains preference and task authority; Engine retains secret ownership. Migrate as a consistent set, no conversion of historical technical actors to humans. |

Evidence roots for the matrix: `docker-compose.yml:43–82,127–178,193–243`,
`backend/src/main/resources/application.properties:6–14,90–100`,
`ai-engine/app/api/chatgpt_auth.py:33–89`, `ai-engine/app/api/bindings.py:26–65`,
`tools/devlog_mcp/runtime.py:338–380,881–898`, Java sources cited above and
their binding-level references in JSON. Policy for unknown consumers: keep
the parameter and current compatibility paths; the indicated target owner is
a recommendation or an explicit open decision.

## Standard installation contract (proposal)

Standard means a new **local, single installation** on supported host
resources with packaged PostgreSQL/identity, explicit local origin, and
documentary/runtime capabilities depending on the installed release. It does
not assume existing credentials, document workspaces, public exposure,
external database or remote provider access.

| Input or value | Handling in proposed standard | Constraint |
|---|---|---|
| Durable storage and recovery location | **Mandatory decision 1:** accept or select durable data and backup locations. | No worktree or temp path; data stores and protection explicit. |
| Initial administrator | **Mandatory decision 2:** identify/provision authorized first admin. | No known credential defaults; actual identity and authorization required. |
| Installation/project namespace, fixed per-service bind addresses and container names | Generate local collision-safe installation metadata; derive service addresses by topology. | Check free ports, isolation, transitions and compatibility; do not generate a second product identity. |
| Frontend public origin, internal Core/Engine endpoints, browser issuer and audience/realm/client registration | Safe local defaults from approved topology; derive only documented internal routes, redirect origins, and container-to-container addresses. | Browser and process endpoints are not aliases; a nonstandard hostname or access policy is an admin override. |
| PostgreSQL database name/role, URL and persistence | Supply installation database/default role, derive connection URL from topology and chosen DB name. | Verify actual database and schema; existing DB inputs override only with explicit mapping. |
| DB password, Core↔Engine auth, identity bootstrap material, Engine storage-encryption material where needed | Separate protected **locally generated secrets** or explicit references; no plaintext in manifest/logs. | Stable on restart, backup and recovery; encryption material lifecycle before first credential write. MCP client secret only upon authorized client enrollment. |
| PostgreSQL/identity image, service limits, core flags, HTTP and UI defaults | Installed release sets internal defaults; keep technical controls outside normal UI. | This proposal supplies no new budgets, ranking values or migrations. |
| Generation and embedding settings | No configured/active external provider in standard bootstrap; neither implicit `mock` nor auto-enable a real one. | Confirm no latent worker wakes, including retained jobs or sync/index pipelines; no external test on startup. |
| Personal AI preferences | After login, use existing provider/model configuration and optional Advanced policy; provider key/OAuth flows use existing Engine stores. | Requires explicit user choice and authorized connection; selection is not authorization. |
| Advanced overrides | External identity/db, public exposure, independently configured retrieval/provider capabilities, intentional dev/mock mode. | Typed and authorized when needed, diagnostics redacted; not part of standard questions. |

Illustration of decisions and derived state, **not a supported file format**
or a set of executable environment variables:

```text
Operator chooses: durable installation + backup locations
Operator provisions: first local admin with restricted access
Installation derives: local browser origin, internal service routes, database target
Installation generates or resolves: database/auth/bootstrap secret references
Runtime capabilities: Core/documentary as validated; generation inactive; embedding inactive
After login: user may explicitly connect a supported provider and choose a model
Advanced overrides: none
```

### Functional matrix

`Ø` = no configured execution provider; `M` = deliberate test/mock; `U` =
configured but unavailable (provider/model/credential); `N` = configured
and reachable but request lacks required authorization; `A` = usable with
authorization. Cells describe the **target**, conditioned by source and
service/operation authorization. A provider state does not grant project
access. “Available” never means tested on the active runtime.

| Feature | Current source evidence | Ø / M / U / N / A, target | Dependencies or remaining verification |
|---|---|---|---|
| Login and authenticated access | Frontend OIDC setup in `app.config.ts:20–35` and Core auth configuration independent of a provider preference row. | Available in all five states. | Identity, route-specific permission, successful UX journey; health is not login. |
| Projects and repository/source CRUD | `ProjectServiceImpl.java:27–115`, `SourceServiceImpl.java:24–69` use persisted state; distinguish CRUD from remote Git. | Available in all five states. | Membership by operation; legacy REST readiness/authorization coverage not inferred. |
| Existing knowledge and ADR/Story reads | `DecisionServiceImpl.java:68–85`, `InsightServiceImpl.java:43–65`, `EngineeringStoryServiceImpl.java:77–102`, `ProjectHistorySearchServiceImpl.java:57–100` are persistence/keyword paths. | Available in all five states if rows exist; no reconstruction on absence. | Authorized reads; current catalog status differs from historical document text. |
| `DOCUMENTARY_STRICT` | Dedicated route, deterministic allowlist and local checkout enrichment: `EngineeringContextController.java:31–51,66–110`, `RepositoryContextEngine.java:46–50,120–130`, ADR-088. | Available in all states **only** on a compatible verified strict route, with readable revision/authorization; fail closed otherwise. | Runtime lookup validation 0287 suspended; no legacy context request substituted. |
| Deterministic sync/ingestion | `ScheduledRepositoryChangeDetector.java:36–64,82–116` can enqueue repository work; `RepositorySyncJobExecutor.java:48–86` processes it. Main app and observation configuration both enable scheduling. | An independently authorized operation in all states; not triggered by standard startup. | Git may contact a remote. Observation switch is not proof of scheduler quiescence. Test initialized and restored queues in isolation before rollout. |
| Enrichment | Strict file/symbol enrichers operate on local objects; other enrichment paths have separate execution needs. | Proven local enrichment in all states; AI enrichment only in A, or explicit test fixture in M when supported. | Never infer provider independence from the term “enrichment”; verify selected route. |
| Semantic retrieval | Collector needs a fresh query embedding with compatible space; independent embedding config and legacy dispatch coexist (`SemanticRetrievalContextCollector.java:91–135,182–245`, `app/core/dependencies.py:144–188`). | Disabled by standard; optional **separately enabled** embedding capability in any generation state, only with compatible credentials, flags and authorized operation. M supports fixtures, not a real provider. | Existing vectors alone do not enable search; retained ADR jobs require separate startup gating. |
| Story Agent | Core checks credential binding and Engine provider/model compatibility (`AiTaskExecutionAuthorizationService.java:45–68,75–95`, `task_processing_service.py:79–94`). | Ø unavailable; M is not a substitute for user-bound Agent; U reports unavailable; N refuses; A permitted only with exact binding and applicable project/delegation. | No `DOCUMENTARY_STRICT` fallback or substitution; preserve existing temporal and budget contracts. |
| Analysis and generation | `AnalysisWorkflowServiceImpl.java:72–124,152–168` separates deterministic preparation and AI submission; `ProjectUnderstandingService.java:38–54` uses credential binding. Generic legacy endpoint differs. | Deterministic sub-operations only when independently scoped in any state; generation Ø disabled, M test only in supported paths, U unavailable, N refused, A per existing contract. | Do not claim legacy scope coverage; no automatic preparation/analysis on startup. |
| Provider settings, connect and test | Catalog, persistent settings, `NOT_CONFIGURED`, signed enrollment, readiness and test routes exist. Compose chooses a real provider by default; Python direct uses `mock`; no supported absence enum in Engine settings. | Catalog/preferences view after login in all states; explicit connect/enroll when enabled and authorized. U preserves choice; N disables execution even if `READY`; controlled test is separate from task execution. | External OAuth/test only on requested approved operation. Validate that Ø is usable beyond process health; no silent model replacement. |

`ai-engine/app/main.py` validates settings at startup; `/health` reports
process health (`ai-engine/app/api/health.py`), not readiness to authenticate
or perform a bound task. No real provider or embedding test was run.

## Migration, provider epic, and first application changes

**Preserve before simplifying.** Create a redacted old/new mapping by source,
purpose and authority; mark unset, explicit, inherited and invalid separately.
Retain flags, endpoint/issuer identity and configured values at first
cutover. Never auto-select a provider/model for an existing user or convert a
technical actor to a human. Verify isolated restoration of the Core PostgreSQL
store (including memberships, preferences, association handles, bindings,
intents and migrations), Keycloak identity state (realm import is not a
backup), AI Engine encrypted store **with its key**, and adjacent OAuth and
binding stores. Include workspace and documentary checkpoints. Resolve queued
jobs, expiring grants/bindings and partial in-flight operations before an
upgrade. Compare identifiers and authorize read-only inspection; rotate or
re-enroll only with a deliberate decision. Stop a future cutover if backup
coherence, credential readability, schema compatibility or rollback are
unproved. See migrations V54, V58–V70, `AiUserConfiguration.java`,
`AiCredentialAssociation.java`, `ai-engine/app/security/credential_store.py`,
ADR-075/076/077 and draft ADR-089.

**Epic boundary.** Deployment Modernization owns installation bootstrap,
process defaults, capability declaration, consistent transport inputs and
migration tooling. [Simplify AI Provider & Model Configuration](../../epics/simplify-ai-provider-model-configuration/epic.md)
owns the user journey, catalog, preference semantics, readiness, enrollment
and model selection. Stories 0163–0170 and source code show reusable
`AiProviderCatalogService`, `AiUserConfigurationService`, signed OAuth/API
key intent services, AI Engine credential store/service auth, task-scoped Core
bindings, and the same frontend save path for Simple/Advanced. The historical
0168/0170 implementation reports cover bounded OAuth start/API-key or mock
scenarios, not a fully validated provider-free standard or all live journeys.
Keep the epics separate and reconcile capability contracts before changing
startup; no new preference table, credential store or authorization model.

**Recommended implementation slices after separate authorization:**

1. Establish an explicit inactive **execution capability** for the standard
   install and a provider-free bootstrap journey, reusing current settings,
   readiness and authorization boundaries. Prove process health, login and
   project/documentary views separately. Cover fresh/migrated installs,
   test-only mock, missing credential, unauthorized task, closure of latent
   scheduler/queue effects and fail-closed legacy API paths. Keep current
   installs on their explicit settings. Do not add a silent `none`→mock
   fallback or reinterpret user `NOT_CONFIGURED` as an installation toggle.
2. Derive only the installation-local frontend origin/internal upstream and
   MCP artifact selection from explicit topology/release. Keep unusual
   deployments scoped, document config provenance sans secrets, require
   mismatch checks in the shared-parameter matrix. Do not equate the app
   health endpoint with a verified deployment or modify trust boundaries.
3. Inventory and verify historical aliases and less visible tunables before
   narrowing operator surface. Keep existing service secret, budgets,
   ranking and feature flags behavior until the respective verification and
   decision. In particular, do not drop SCA/human-confirmation keys simply
   because a standard stack doesn't expose them.

Open decisions are bounded to later implementation: exact inactive response
contract on legacy paths, safe scheduling and treatment of retained work,
Keycloak DB/backup architecture, supported topologies and verifiers, and
operator override and drift policy. They do not require a separate
architecture exercise to use the present documentary results.

## Documentary acceptance review

`Supported` below means that the documentary outcome has evidence in this
bounded study. It does not imply implementation, live test or human acceptance.

| Criterion | Result | Evidence and limitations |
|---|---|---|
| AC01 — Consumers and sources | Supported, bounded | JSON `bindingEvidence`, explicit candidate roles and 66 routing/declaration gaps; reviewed scope and omissions above. No unspecified consumer used to justify change. |
| AC02 — Priorities and defaults | Supported, with scope | Precedence matrix, ten reproducible scalar differences and selected offline Compose checks. Java/Python and persisted resolution verified by source, not a replay of active configuration. |
| AC03 — Classification | Supported | JSON `responsibility`, mode/evidence and `UNKNOWN`; G/H action tags separate. No decision inferred merely from naming. |
| AC04 — Justified actions | Supported | `ACTION_REVIEW` records the affected settings, contracts, reasons and required verification. Deprecation candidates are investigation only. |
| AC05 — Standard no-provider design | Supported as design | Bootstrap and functional matrix show current limitations, affected paths and gates, including queued effects. No change or runtime proof. |
| AC06 — Preserve choices and credentials | Supported as strategy | Migration section and shared identity/association rows; ADR-074/075/076/077. Restore compatibility is future work. |
| AC07 — Preserve budgets/ranking/strict | Supported | Default and shared matrices identify those constraints, including distinct ceilings and ADR-088; repository changes are documentary. |
| AC08 — No secrets in catalog | Supported | Pinned input only, value allowlist/redaction, no `.env` read, active credentials not queried. |
| AC09 — Separate facts and proposals | Supported | Evidence grades, static/default vs effective distinction, separately labeled standard target and open decisions. |
| AC10 — Quantitative baseline | Supported, bounded | Reproducible derived counts, explicit denominators and unknowns for whole-installation exposure; no false reduction claim. |
| AC11 — Standard contract | Supported as design | Individual bootstrap, generated, derived, protected, post-startup and advanced inputs; non-executable example. |
| AC12 — Functional states | Supported as design | Function × state matrix cites current code and gives separate Ø/M/U/N/A behavior and verification limits. |
| AC13 — Epic dependencies | Supported | Existing implementations and historical evidence linked, ownership and safe ordering explicit, no duplicated model. |
| AC14 — Shared authority and consistency | Supported, bounded | Ten cross-component catalog groups plus distinct related contracts, mismatch, proposed owner or open decision, and migration checks. Does not claim live agreement. |

No application/provider, build, deployment, runtime configuration, restart,
ingestion, indexing, synchronization, embedding, rehydration, permission or
Git integration action was performed. No V1–V3 or EngineeringContext runtime
call. Story 0286/0287 and ADR-088 are unchanged; Story 0287 operational
validation remains suspended.
