# Story 0291 — Configuration Surface Reduction & Validation

## Status and authority

Implementation is authorized by the human for the scope and acceptance
criteria below. Canonical DevLog UUID:
`0eb57ecf-f091-4a9a-865c-05fb9a76597a`. Canonical status is `IN_PROGRESS`,
base commit `1c0c2773ef55da891603ba386ff51958595e893b`.
Reference revision and implementation base are identical.

ADR-089 remains `DRAFT`. This is the final planned Configuration Architecture
increment, subject to acceptance. It does not authorize Release Engineering,
Standalone Distribution, Deployment Management, installation migration, or
deployment.

```text
DEVLOG_PREFLIGHT: DOCUMENTARY_EXCEPTION
STORY_AGENT_EXECUTED: false
SCOPE: FINAL_CONFIGURATION_ARCHITECTURE_IMPLEMENTATION
REFERENCE_REVISION: 1c0c2773ef55da891603ba386ff51958595e893b
```

The preflight exception is limited to this Story. The operational validation of
`DOCUMENTARY_STRICT` remains suspended during Deployment Modernization.

## Objective

Complete the bounded configuration foundations needed by Release Engineering
and Standalone Distribution: preserve provider-independent bootstrap, make
critical configuration behavior proportionately validatable and diagnosable,
and document a concise standard-installation contract. Do not repeat Story
0288's broad inventory.

## Foundation and boundaries

Use ADR-089 and the accepted reports and results of Stories 0288, 0289, and
0290. ADR-089 remains `DRAFT`; do not manufacture a canonical ADR transition.

Preserve:

- Provider-independent startup and explicit provider/mock configuration.
- Identity, credentials, preferences, bindings, Core authorization, and AI
  Engine credential ownership.
- The distinction between application health and AI capability availability.
- Budgets, ranking, `DOCUMENTARY_STRICT`, and reverse-proxy trust boundaries.
- Explicit valid configurations, supported profiles, and test injection.

Out of scope: general configuration inventory, identity redesign, central
configuration service, general validation framework, `DEVLOG_MCP_JAR`, legacy
secret deprecation, budget/ranking changes, Release Engineering, Standalone
Distribution, migrations, deployment, real provider calls, external
generation/embedding, operational ingestion/synchronization/indexing, and
V1–V3.

Do not modify other worktrees or commit, push, or merge before human review.
Use only isolated test resources and synthetic identities, data, and secrets.
Run heavy suites sequentially. Preserve all pre-existing worktree changes.

## Scope

### A — Configuration surface

Retain `analysisPollingIntervalMs` as an internal profile value: development
2,000 ms and default 5,000 ms. Preserve test injection/overrides. Do not move
or remove it unless a concrete additional installation benefit is demonstrated.
Other reductions are limited to already identified, demonstrably redundant
settings with immediate benefit and proven compatibility. No numerical target
is imposed; no additional removal is acceptable when the evidence does not
justify it.

### B — Bounded critical-configuration validation

Select a bounded subset from Story 0288's existing catalog, prioritizing
security, data protection, authentication, startup, interservice
communications, and normal operation. For each selected parameter record its
owner, consumers, current validation, required/optional status, validation
point, absence and invalid-value behavior, operational consequence, gap, and
disposition.

Examine public origins, internal endpoints, OIDC issuer/audience, database
connection configuration, and secrets required for specific operations or
capabilities. Reuse component-native validation; do not duplicate sufficient
framework/infrastructure checks, alter identity contracts, add implicit
cross-service startup checks, or create a central configuration service.

### C — Error and diagnostic policy

Distinguish:

- required invalid configuration;
- optional configuration absent;
- capability unavailable;
- explicit invalid configuration (never silently replace it);
- infrastructure failure;
- installation inconsistency.

Consolidate existing diagnostics only where needed. Do not create a new
cross-cutting error model if current contracts can express these categories.
When evidence permits, identify the component, non-sensitive parameter name,
problem, impact, and corrective action. Redact secrets, tokens, credentials,
sensitive URLs, connection strings, and sensitive underlying exception text.
Do not claim an installation inconsistency unless observed. Preserve truthful
process health when an optional provider is absent.

### D — Minimal standard-installation contract

Produce one concise reference document usable by future Release Engineering and
Standalone Distribution. Do not make it an executable format, general schema,
or configuration manager. Distinguish:

- Human decisions: durable storage/recovery, initial identity, and necessary
  exposure/custom topology.
- Generated/derived values: installation identifiers, local ports/origins,
  internal endpoints, and other deterministic values; state whether each is
  implemented now or future work.
- Secrets: locally generated secrets or protected references and their storage
  responsibilities.
- Internal parameters: budgets, ranking, cadences, and technical controls.
- Advanced overrides: identity, database, reverse proxy, topology, providers,
  and explicitly enabled capabilities.
- Deferred responsibilities and their future owners: overlay cross-validation
  (Deployment Management), installation identity, migrations, credential
  rotation/restoration, data protection/recovery, and MCP distribution/lifecycle.

Do not claim future mechanisms already exist.

## Acceptance criteria

1. **AC01 — Provider-independent bootstrap:** Story 0289 guarantees remain;
   standard startup needs no real AI provider or AI credential.
2. **AC02 — Critical authorities:** owners, consumers, constraints, and
   consequences are identified for the selected bounded parameter set.
3. **AC03 — Proportionate reduction:** only concrete, justified simplifications
   are implemented; internal parameters and test/explicit overrides remain.
4. **AC04 — Local validation:** selected critical settings receive
   risk-proportionate validation at the correct component boundary; sufficient
   existing validation is reused and remaining gaps are qualified.
5. **AC05 — Absence and invalidity:** optional absence, invalid settings, and
   unavailable capabilities remain distinct; no dangerous fallback is added.
6. **AC06 — Actionable diagnostics:** affected errors identify a corrective
   action when known.
7. **AC07 — Sensitive-data protection:** affected logs, API errors, startup
   errors, and diagnostic surfaces disclose no secrets, credentials, or tokens.
8. **AC08 — Compatibility:** valid explicit configurations, profiles,
   identities, credentials, budgets, ranking, and `DOCUMENTARY_STRICT` remain
   intact.
9. **AC09 — Installation contract:** one consolidated document distinguishes
   decisions, generated/derived values, secrets, internal parameters, advanced
   overrides, and present versus future mechanisms.
10. **AC10 — Architecture readiness:** deferred limits and owners are explicit;
    no unarbitrated critical defect in the selected scope blocks Release
    Engineering preparation. Historical parameters need not all be removed.

## Validation expectations

Reuse existing tests and component-native mechanisms. Cover selected critical
settings valid/invalid; required/optional; standard/development profiles;
provider absent and explicitly configured/mock; explicit overrides; redacted
diagnostics with synthetic sensitive values; independent capabilities;
relevant authentication/interservice behavior; and regression contracts for
`DOCUMENTARY_STRICT`, budgets, and ranking.

Use isolated Compose projects, non-conflicting ports, dedicated volumes,
synthetic identities, and independent synthetic secrets. Explicitly label
simulations. Do not use active credentials, call real providers, or claim
arbitrary overlay validation. Report exact test results, skips, and
interruptions.

## Deliverables

- This canonical Story.
- A bounded critical-configuration ownership/validation matrix.
- Only the application changes justified by evidence, with focused tests.
- A concise standard-installation contract.
- An AC01–AC10 acceptance report, simplification assessment, deferred-owner
  matrix, exact diff, and proposed Configuration Architecture closure.
- No duplicate of Story 0288's full catalog.

Story remains `IN_PROGRESS` until effective integration. Stories 0286–0290
remain `COMPLETED`; ADR-088 remains `ACCEPTED`; ADR-089 remains `DRAFT`.
Operational validation of Story 0287 remains suspended.
