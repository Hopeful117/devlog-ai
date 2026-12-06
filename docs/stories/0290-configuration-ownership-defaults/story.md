# Story 0290 — Configuration Ownership & Defaults

## Status and authority

Implementation is authorized by the human for the scope and acceptance
criteria below. DevLog canonical UUID:
`55cdc7c7-39cf-4543-8f0d-275dd69efa9e`. Canonical status is `IN_PROGRESS`,
with base commit
`6b4bf0d90e28742a0a2f923959756f2afa1ff7bf` and no target commit.

The approved reference revision and implementation base are
`6b4bf0d90e28742a0a2f923959756f2afa1ff7bf`. ADR-089 remains `DRAFT`; its
human-approved content is the architectural foundation for this bounded
increment, not a canonically accepted ADR. Story 0288's catalog,
`rationalization-review.md`, and acceptance report are the documentary basis.
No general re-inventory of its 444 logical candidate groups is in scope.

```text
DEVLOG_PREFLIGHT: DOCUMENTARY_EXCEPTION
STORY_AGENT_EXECUTED: false
SCOPE: CONFIGURATION_OWNERSHIP_AND_DEFAULTS_IMPLEMENTATION
REFERENCE_REVISION: 6b4bf0d90e28742a0a2f923959756f2afa1ff7bf
```

## Objective

Reduce redundant network-configuration decisions required for a standard
installation by specifying and implementing explicit authorities, consumers,
defaults, derivations, distribution, precedence, validation, and mismatch
behavior. Internal network complexity must not become an installation user's
configuration burden.

## Approved scope

### AI Engine public origin

Establish an installation-owned authority for the public origin consumed by
Core and AI Engine, with an explicit distribution contract and deterministic
validation/precedence. Preserve the distinctions between public origin,
internal Engine address, OAuth/enrollment endpoints, cookie behavior, and
custom topologies. Do not silently allow Core and Engine to diverge.

### Frontend API base URL

Prefer the existing same-origin `/api` route for standard installations where
the current proxy contract permits it. Preserve valid explicit custom
topologies and development/test profiles. Examine build-time embedding and
whether one frontend artifact can safely serve multiple installation
topologies; do not claim runtime configurability or artifact reuse unless
demonstrated.

### Frontend OIDC URL

Change only behavior proven compatible with identity contracts. Keep distinct
the application origin, identity-service origin, OIDC issuer, realm, client
registration, and redirect URLs. If safe derivation would require an
unauthorized identity-model redesign or migration, retain the existing
behavior and document the specific unresolved decision without blocking
independent changes.

## Out of scope and invariants

Do not modify `analysisPollingIntervalMs`, `DEVLOG_MCP_JAR`,
`sca.callback.secret`, `devlog.mcp.human-confirmation.secret`, provider
credentials, user preferences, budgets, ranking, or `DOCUMENTARY_STRICT`.
Do not implement Release Engineering, MCP distribution, or migration of
existing installations. Do not introduce a central configuration service.

Preserve Story 0289's provider-independent startup and explicit provider
configurations; identity, preferences, bindings, and credentials; Core's
business and authorization authority; AI Engine credential and provider
execution responsibilities; and ADR-088's strict documentary guarantees.
Do not deploy to or modify the active installation. Do not call a real
provider, perform external generation/embedding, or perform operational
ingestion, synchronization, indexing, or V1–V3 work.

Never derive a trusted origin from arbitrary HTTP headers. Preserve reverse
proxy trust boundaries, HTTPS behavior, CORS, OAuth/enrollment, cookies,
redirects, issuer validation, token validation, and authorization. Do not
expose secrets in diagnostics.

Use isolated Compose resources, distinct ports and volumes, and synthetic
identities/data. Do not reuse active configuration or credentials. Run heavy
suites sequentially. Do not modify other worktrees or commit, push, or merge
before human review.

## Acceptance criteria

1. **AC01 — Authority and consumers:** Identify owners and trace consumers;
   specify each applicable contract.
2. **AC02 — Standard installation:** Determine required endpoints with fewer
   redundant user decisions.
3. **AC03 — AI Engine public origin:** Core and Engine use consistent values
   under an explicit distribution contract, distinct from the internal
   address.
4. **AC04 — Frontend routing:** Standard API routing uses same origin where
   applicable, preserving explicitly configured topologies.
5. **AC05 — Identity:** Any OIDC URL change preserves identity contracts;
   otherwise document the exact unresolved derivation and retain working
   behavior.
6. **AC06 — Precedence and mismatch:** Defaults, valid overrides, derivations,
   invalid values, and inconsistent values have deterministic documented
   behavior. Never silently replace a valid explicit configuration.
7. **AC07 — Compatibility:** Preserve explicit configurations, development
   profiles, and custom topologies in scope; do not silently migrate identity,
   credentials, or preferences.
8. **AC08 — Security:** Preserve affected authentication, OAuth, cookies,
   redirects, and trust boundaries.
9. **AC09 — Regressions:** Preserve Story 0289 behavior, budgets, ranking, and
   `DOCUMENTARY_STRICT`.
10. **AC10 — Measured simplification:** Quantify before/after decisions and
    redundant values; distinguish removed, derived, retained, relocated, and
    avoided decisions. Do not claim a catalog-wide reduction.

## Validation expectations

Automated tests and isolated validation must cover standard and development
profiles, explicit endpoints, custom hosts, reverse proxies, distinct public
and internal origins, invalid/inconsistent settings, authenticated browser
journeys, API routing, OAuth/enrollment, cookies, redirects, provider-free
startup, and `DOCUMENTARY_STRICT`.

Simulate external OAuth boundaries with synthetic identities and credentials.
No real provider call is permitted. If the frontend becomes independent of a
previously build-embedded value, demonstrate reuse of the same artifact across
the relevant topologies; otherwise make no such claim.

## Deliverables

- This canonical Story and implementation.
- An authority/consumer matrix, derivation and precedence contracts, and
  compatibility analysis.
- Focused unit/integration tests and isolated validation evidence.
- An AC01–AC10 acceptance report, measured before/after simplification,
  exact diff, and remaining decisions.
- No duplicate copy of the complete Story 0288 catalog.

Story remains `IN_PROGRESS` until effective integration. Stories 0286–0289
remain `COMPLETED`; ADR-088 remains `ACCEPTED`; ADR-089 remains `DRAFT`.
Operational validation of Story 0287 remains suspended.
