# Story 0290 — Configuration Ownership & Defaults

**CONFIGURATION_OWNERSHIP_AND_DEFAULTS_FINAL_ACCEPTANCE**

Story 0290 (`55cdc7c7-39cf-4543-8f0d-275dd69efa9e`) is canonically
`IN_PROGRESS`, based on `6b4bf0d90e28742a0a2f923959756f2afa1ff7bf`. This
report records the implementation's final scoped acceptance evidence. The
Story remains `IN_PROGRESS` until effective integration; this does not accept
ADR-089 or authorize merge.

The approved foundation is ADR-089 (still `DRAFT`), Story 0288's
`configuration-catalog.json`, `rationalization-review.md`, and acceptance
report, plus Story 0289's provider-independent startup behavior. No general
configuration re-inventory was performed.

## Authority and consumer contract

| Value | Owner and precedence | Consumers and validation | Mismatch/compatibility contract |
|---|---|---|---|
| `AI_ENGINE_PUBLIC_BASE_URL` | Installation networking. In standard Compose, an explicit non-empty value wins; otherwise the local public origin is derived from `AI_ENGINE_PORT` (default `18081`). | Compose supplies the same resolved value to Core and AI Engine. Core uses it to construct browser-facing OAuth and API-key enrollment links; Engine uses its scheme to set OAuth-session cookie `Secure`. Engine validates an absolute HTTP(S) URL. | It is not `AI_ENGINE_BASE_URL`. Invalid non-empty values are not rewritten; Engine rejects startup and the standard Compose dependency does not allow Core to start against an unhealthy Engine. Supported custom Compose topology must override the shared input, not split the two service values. |
| `AI_ENGINE_BASE_URL` / `CORE_BASE_URL` | Installation topology, independently owned internal service routes. | Core calls `http://ai-engine:8000`; Engine calls `http://backend:8080`. | These container-network endpoints remain separate from any browser/public origin. No address is inferred from arbitrary request headers. |
| `backendBaseUrl` | Frontend build configuration; standard production and development values are empty. Explicit build-time overrides remain supported. | Frontend services append `/api/...`; packaged nginx forwards same-origin `/api/` requests to Core. `ng serve` has its separate development proxy. | Standard same-origin routing is retained, not newly introduced. No runtime configuration framework or new endpoint variable was added. |
| `oidc.url`, issuer, realm, client and redirects | Existing identity/build configuration is retained. The identity-service origin and token issuer remain distinct from the application and AI Engine origins. | Angular Keycloak initialization consumes the compiled OIDC URL/realm/client; Core validates the configured issuer and audience. | No derivation or identity change was made. Safe derivation remains unresolved because the current evidence does not establish a general mapping between browser origin, Keycloak origin/issuer, realm, client registration, and redirect allowlists. |
| CORS, provider callback, frontend return URL | Existing separately configured contracts remain unchanged. | CORS is a browser-origin allowlist; provider OAuth callback and frontend return are distinct URLs. | Changing the public Engine origin does not silently rewrite any of these values. Custom deployments must configure their own valid callback/CORS/redirect contract. |

## Simplification measurement

For the local published-port case represented by `.env.example`, the old
template exposed two coordinated edits: change `AI_ENGINE_PORT` and also
change the copied `AI_ENGINE_PUBLIC_BASE_URL` value to the same loopback port.
The new template exposes the port and leaves the public URL unset, so the
standard Compose expression derives it. The measured decision count for this
case is therefore **2 → 1**.

The parameter itself was **not removed**: `AI_ENGINE_PUBLIC_BASE_URL` remains
an explicit optional override for custom hostnames and reverse proxies. It is
now **derived by default** for the standard loopback topology. `AI_ENGINE_PORT`
is **retained**. `backendBaseUrl` remains a relative-by-default,
build-time custom-topology option; `oidc.url` remains unchanged. No
catalog-wide reduction is claimed.

The standard Compose model sends one resolved public-origin value to both
consumers. An explicit valid override remains authoritative. The internal
service URLs remain unchanged. An arbitrary service-specific override in a
custom Compose overlay can still deliberately create a mismatch; such
split-service configuration is outside the shared-input contract and must be
corrected at the installation configuration source. When both values are
syntactically valid but differ, Core still builds OAuth/enrollment links from
its configured value and Engine still selects cookie `Secure` from its own
configured scheme; there is no cross-service startup comparison. An invalid
Engine URL instead fails Engine settings validation and prevents the standard
Compose dependency from becoming healthy.

## Acceptance criteria

| AC | Result | Evidence / limitation |
|---|---|---|
| AC01 — Authority and consumers | PASS | Matrix above traces Core, Engine, frontend, nginx, and identity consumers; distinguishes public, internal, browser, and issuer URLs. |
| AC02 — Standard installation | PASS | A changed local AI Engine host port now derives its matching public origin without a second standard setting. Other topology decisions remain explicit where they are not safely derivable. |
| AC03 — AI Engine public origin | PASS | Isolated Compose renders showed the same default-derived and explicit-override values in both Core and Engine; internal Core→Engine URL stayed `http://ai-engine:8000`. |
| AC04 — Frontend routing | PASS | Frontend defaults remain relative; the packaged nginx `/api/` route and development proxy were inspected. The isolated authenticated browser E2E traversed the frontend proxy to Core. |
| AC05 — Identity | PASS — retained | No OIDC behavior changed. The identity origin is not inferred from application origin; derivation remains deferred pending explicit issuer/client/redirect mapping proof. |
| AC06 — Precedence and mismatch | PASS for standard Compose; custom split overlays remain an installation responsibility | The final Compose matrix below demonstrates unset, empty, changed port, valid explicit override, and invalid explicit values. Standard Compose uses the same interpolation expression for both consumers. Engine application validation rejects invalid values at startup; it does not fall back to the derived URL. A custom overlay can independently replace one service's environment value; no cross-service validator exists, and that pre-existing custom-topology limitation was not introduced or widened by this shared-input change. |
| AC07 — Compatibility | PASS | Existing `.env` values and explicit Compose overrides are not migrated or rewritten. Development frontend proxy and explicit build-time frontend URLs remain intact. |
| AC08 — Security | PASS within tested scope | Core's OAuth and enrollment URL tests use the configured public base URL and assert the resulting browser-facing paths; Engine tests assert cookie `Secure` is absent for configured HTTP and present for configured HTTPS. Link construction uses injected configuration rather than request host/forwarding headers; internal Core↔Engine endpoints remain separate. Browser E2E used synthetic Keycloak authentication and real frontend/API requests, but bypassed browser OIDC login; API-key enrollment's external boundary was mocked. No real external OAuth exchange or production TLS reverse proxy was evaluated. |
| AC09 — Regressions | PASS | Provider-free isolated Engine reported `NOT_CONFIGURED` for generation and embedding. `DOCUMENTARY_STRICT` integration tests passed with zero generation, embedding, submission, investigation, ingestion, and indexing boundary events. No budget or ranking source was changed. |
| AC10 — Measured simplification | PASS for the stated local-port scenario | The documented paired edit is reduced from two values to one. The public-URL parameter remains as an optional override; there is no global catalog reduction. |

## Validation evidence

All commands ran from the dedicated worktree and used synthetic data. No real
provider or external generation/embedding call was made.

| Validation | Result |
|---|---|
| Compose render with no input overrides | Core and Engine both received `http://127.0.0.1:18081`; Core's internal Engine URL remained `http://ai-engine:8000`. |
| Compose render with `AI_ENGINE_PORT=19481` | Both public-origin consumers resolved to `http://127.0.0.1:19481`; internal service address was unchanged. |
| Compose render with explicit `AI_ENGINE_PUBLIC_BASE_URL=https://ai.custom.example` and port `19481` | Both consumers retained the explicit HTTPS origin; the internal service address was unchanged. |
| Final AC06 Compose interpolation matrix | Unset and empty both resolve to `http://127.0.0.1:18081`; port `19481` with no public override resolves to `http://127.0.0.1:19481`; explicit HTTPS resolves unchanged to both services; invalid `ai-engine:8000` also remains unchanged in both rendered service environments. Every case retained internal `AI_ENGINE_BASE_URL=http://ai-engine:8000`. |
| AC06 application validation | Existing `test_settings_reject_invalid_public_url` calls Engine settings validation with `ai-engine:8000` and requires a `ValueError` naming `AI_ENGINE_PUBLIC_BASE_URL`. This demonstrates rejection rather than silent replacement. The focused Engine test suite had already passed (21 tests); no application correction was necessary. |
| AC06 divergence boundary | In the tracked standard Compose file both services interpolate the same variable with the same fallback, so the supported model cannot render divergent values. A custom overlay may explicitly override one service; then Core constructs its configured link and Engine applies cookie security from its independently configured scheme. There is no cross-service equality check. This custom-overlay responsibility is documented and was not broadened by Story 0290. |
| Isolated Compose startup, project `devlog-story0290` | Built and started with distinct host ports `19480`–`19484`, unique project volumes, synthetic Keycloak identity, and no provider. Engine health reported generation and embedding `NOT_CONFIGURED`; frontend and Keycloak became healthy. Active installation ports `18080`–`18084` were occupied and left untouched. |
| Python focused tests | `uv run --extra dev pytest tests/test_config.py tests/test_chatgpt_auth.py -q`: 21 passed, including explicit/default/invalid public URL and HTTP/HTTPS cookie cases. |
| Core OAuth and API-key connection-intent tests | Maven reactor command targeting `OAuthConnectionIntentServiceTest,ApiKeyConnectionIntentServiceTest`: 8 passed. |
| Frontend unit tests | `npx ng test --coverage --watch=false`: 335 passed. |
| Frontend Playwright | 3 passed against the isolated stack at frontend host ports `19483` and `19583`. Both runs used the same frontend image ID (`sha256:d65f761db3e9b4686c32fe3ff04940680fdf2ef8a7face3259d5c566727b3fe2`). Global setup obtained a token for a synthetic Keycloak user; project API traffic traversed the frontend same-origin `/api` proxy in both cases. Provider handoff was intercepted/mocked; this was not a browser OIDC login or external provider exchange. |
| Documentary strict integration | `DocumentaryContextCoreHttpIntegrationTest`: 3 passed. Boundary counters were generation=0, embedding=0, submission=0, investigation=0, ingestion=0, indexing=0. The suite used a disposable Testcontainers PostgreSQL instance; its schema migrations were applied only to that empty ephemeral database. |
| Frontend static checks/build | `npm run lint`, `npm run format:check`, and `npm run build` passed. Build reported the existing `project-maintenance-section.scss` budget warning (135 bytes over 4.00 kB). |
| Diff hygiene | `git diff --check` passed after implementation review and again during final acceptance. |

### Evidence classification

- **Demonstrated directly:** Compose interpolation precedence (including unset
  and empty), unchanged internal service endpoint, Core OAuth/enrollment URL
  construction from configured public origin, Engine HTTP/HTTPS cookie
  attributes, Engine rejection of an invalid origin, and frontend same-origin
  API requests through the packaged proxy.
- **Simulated:** isolated Keycloak token setup and API-key enrollment handoff in
  Playwright. No real external provider exchange occurred.
- **Preserved without modification:** OIDC issuer/realm/client/redirect
  registrations, frontend build-time `backendBaseUrl` overrides, provider
  callback/frontend return URL settings, CORS allowlists, credential ownership,
  budgets, ranking, and `DOCUMENTARY_STRICT` behavior.
- **Not evaluated:** real production TLS reverse proxy, real provider OAuth,
  external generation/embedding, active-installation behavior, and custom
  operator overlays that deliberately split the two service values.
- **Deferred decision:** deriving `oidc.url` remains out of scope until the
  identity origin, issuer, realm, client and registered redirects have a
  proven compatible mapping.

The invalid-URL behavior was also covered by the Engine configuration unit
test. Compose configuration rendering is the evidence for propagation and
priority; no full startup was attempted with invalid settings.

## Remaining limits and decisions

- OIDC URL derivation remains intentionally unchanged. A future change must
  preserve issuer identity, realm, client registration, redirect allowlists,
  CORS, and token validation; no automatic migration is authorized here.
- HTTPS behavior was covered by unit tests and an explicit HTTPS configuration
  render, not by an external TLS reverse-proxy/browser deployment.
- The authenticated browser E2E used a real isolated Keycloak token but
  used synthetic authentication to exercise the real frontend and Core API
  through the same-origin proxy. It bypassed the browser OIDC login flow in the
  existing E2E mode. The API-key enrollment handoff was mocked; no credential
  was enrolled into the test Engine. Reusing the same frontend image ID on two
  host ports demonstrates portability only across those two tested port
  mappings, not independence from all installation configuration.
- A deliberately divergent per-service override in a custom Compose overlay
  is not automatically reconciled or rejected. Its consumer-specific behavior
  is explicit and deterministic, but unsupported by the shared installation
  contract; overlays must preserve the shared input.
- No migration of existing installations, active-installation change,
  identity change, provider call, external AI operation, or canonical Story
  completion was performed. Git commit/push/PR are conditional on final
  acceptance checks; merge remains prohibited without explicit human approval
  of the final HEAD.
