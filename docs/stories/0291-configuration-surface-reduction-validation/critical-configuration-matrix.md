# Story 0291 — Bounded critical-configuration matrix

This is a risk-prioritized selection, not a replacement for Story 0288's full
catalog. Validation points refer to the current implementation at the Story
0291 base.

| Parameter | Owner / consumers | Required? | Existing validation and point | Absence / invalidity / consequence | Gap and disposition |
|---|---|---|---|---|---|
| `AI_ENGINE_PUBLIC_BASE_URL` | Installation topology; AI Engine uses it for browser-facing enrollment links and cookie security; Core consumes the shared public origin for generated links | Optional when standard Compose derives it; needed for custom public topology | Compose derives the default from the configured public port; AI Engine parses/validates HTTP(S) URL during settings construction | Omitted uses the standard local origin; explicit invalid non-empty value fails Engine settings/startup rather than being rewritten | Preserve. Engine-local validation exists; no cross-service startup comparison is authorized |
| `AI_ENGINE_BASE_URL` / `CORE_BASE_URL` | Each service owns its internal route; Core calls Engine, Engine calls Core | Required for configured topology; defaults exist for direct runs | Native client URL construction and request failure behavior; no new startup reachability probe | Defaults serve local direct runs; invalid/unreachable endpoint causes communication failure | Preserve independent ownership; topology/reachability checks deferred, avoid startup coupling |
| OIDC issuer and audience | Core identity configuration; Spring Security resource-server JWT decoder/validator | Optional when OIDC auth is disabled; required for enabled OIDC | Conditional security configuration constructs issuer decoder and audience validator | Absent disables this OIDC chain; invalid issuer/configuration fails decoder setup; mismatched tokens are rejected | Existing framework boundary is proportionate; no identity contract change |
| `DB_URL`, `DB_USERNAME`, `DB_PASSWORD` | Installation/database; Core datasource, Hibernate and Flyway | Required for Core persistence; local development defaults remain | Spring datasource initialization, connection, schema validation and Flyway | Missing values may resolve to explicit development defaults; malformed/unavailable DB prevents normal startup | No duplicate URL validator or secret scanner. Production packaging/default policy belongs to Release Engineering |
| `DEVLOG_SERVICE_AUTH_SECRET` | AI Engine service-auth boundary; authenticated Core↔Engine requests and credential operations | Required only when protected operations are used | HMAC authenticator checks configured secret when dependencies are built/requests authenticated | Missing configuration makes protected capability unavailable/rejected; invalid requests fail auth | Preserve operation-scoped requirement; do not make provider-free health depend on it |
| `DEVLOG_CREDENTIAL_ENCRYPTION_KEY` | AI Engine credential store; stored provider/OAuth credentials | Required only for credential persistence/enrollment paths | Encrypted credential-store implementation validates/uses key on the relevant operation | Absent leaves enrollment/credential persistence unavailable; malformed key fails that operation | Preserve lazy/operation-scoped capability boundary; no startup requirement when unused |
| `LLM_PROVIDER`, provider credentials | AI Engine execution capability; generation and possibly embeddings | Optional for standard bootstrap; credentials required for selected external provider operations | Explicit provider selection and provider adapter validation; health distinguishes unconfigured from configured | Absent reports capability unavailable without making process unhealthy; explicit invalid provider/configuration is not silently replaced | Preserve provider-independent bootstrap and explicit mock/provider configuration |
| `analysisPollingIntervalMs` | Frontend internal cadence; analysis status polling | Internal default | Environment constants and test injection | Development 2,000 ms; default 5,000 ms | Preserve both values and overrides; no arbitrary reduction target |

## Evidence boundary

The database, issuer/audience, and service-auth settings are not given new
cross-component validation. A valid URL does not prove a route is reachable;
configured OIDC values do not prove an external identity provider is available;
and a passing service health endpoint does not prove every optional capability
is configured. These remain separate runtime facts.

## Reduction assessment

No additional configuration was removed. Story 0290 already delivered its
proven local-port simplification. Inspection found no further setting in this
bounded selection whose deletion offered an immediate benefit without changing
an explicit topology, test override, identity, persistence, or capability
contract. The polling interval is intentionally retained.

## Candidate implementation change

The embedding endpoint previously copied arbitrary `EmbeddingProviderUnavailable`
exception text into an HTTP 503 response. It now emits stable category/code
diagnostics, avoiding disclosure of sensitive exception text while preserving
the distinction between `NOT_CONFIGURED` and a configured-but-unavailable
provider. This endpoint-level normalization does not change provider
configuration or capability health.
