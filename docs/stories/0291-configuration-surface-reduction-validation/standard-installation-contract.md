# DevLog AI — minimal standard-installation contract

This is a human-readable preparation contract for future Release Engineering
and Standalone Distribution. It is not an executable schema, installer, or
claim that distribution mechanisms exist.

## Human decisions

- Select where durable database and workspace data live and how they will be
  backed up and recovered.
- Establish the initial authorized identity and decide whether the installation
  is local-only or exposed through a custom domain/reverse proxy.
- Choose any non-standard service topology and explicitly enabled capabilities.

## Generated or derived values

- Standard Compose currently derives the AI Engine public origin from the
  configured local port unless an explicit non-empty public origin is supplied.
- Standard internal service routes and local ports are topology values in the
  current Compose configuration. A packaged installation identity and
  installer-generated unique ports/identifiers are future work.
- Provider-free standard startup is implemented. Provider selection is explicit;
  no real AI provider or AI credential is required for bootstrap.

## Secrets and protected references

- `DEVLOG_SERVICE_AUTH_SECRET` protects service authentication;
  `DEVLOG_CREDENTIAL_ENCRYPTION_KEY` protects stored credentials. They are
  required for their corresponding operations, not as a condition of basic
  provider-free health.
- Supply secrets through the deployment's protected secret mechanism; do not
  put them in source control, public URLs, logs, or diagnostic output.
- Secret generation, protected-reference integration, rotation, backup, and
  restoration workflow are future Release Engineering / Deployment Management
  responsibilities.

## Internal parameters

Database connection settings, service endpoints, authentication boundaries,
provider/model selection, timeouts, retries, budgets, ranking controls, and
polling cadence are technical settings, not ordinary installation decisions.
Keep existing explicit settings and test overrides. `analysisPollingIntervalMs`
is 2,000 ms in development and 5,000 ms by default.

## Advanced overrides

Supported advanced concerns include OIDC identity settings, database
connection/storage, reverse-proxy/public-origin configuration, service
topology, explicit providers, and operation-specific capabilities. An explicit
invalid value must be corrected, not silently replaced by a default.

## Deferred responsibilities and owners

| Responsibility | Future owner | Current boundary |
|---|---|---|
| Cross-overlay/cross-service configuration validation | Deployment Management | Deferred; no general overlay validator or implicit startup comparison |
| Installation identity and generated installation values | Release Engineering / Standalone Distribution | Not implemented |
| Database migrations and upgrade sequencing | Release Engineering | Runtime migration behavior exists; packaged upgrade lifecycle is not established here |
| Credential rotation, data protection, backup and recovery | Deployment Management / Release Engineering | Operational lifecycle is not established by this contract |
| MCP server packaging, distribution and lifecycle | Standalone Distribution | Not implemented |
| Provider onboarding and capability activation | Product/service owners with Release Engineering | Existing capability-specific setup remains explicit |

Deployment readiness must be assessed against these deferred owners; this
document does not claim their work is complete.
