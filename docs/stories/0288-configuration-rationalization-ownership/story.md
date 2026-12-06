# Story 0288 — Configuration Rationalization & Ownership

## Status and scope

Human authorized the documentary investigation and approved its scope and
criteria. The human accepted the documentary results; see the
[acceptance report](acceptance-report.md). The canonical Story remains
`IN_PROGRESS` (`89b65a64-35e8-4c1d-86bf-a1e2eac9e34e`), with base
`29515198a7eb910b497390d130accdce13b68828` and no target commit. This does not
authorize Git integration, canonical completion, implementation, or deployment.
[ADR-089](../../decisions/ADR-089.md) has human-approved content and remains
documentary `DRAFT` pending integration and canonical formalization.

The objective is to reduce intrinsic configuration complexity, not simply move
environment variables to another format. Determine why each significant
parameter exists, its actual consumers, sources and precedence, decision owner,
authorization, type, validation, defaults, sensitivity, dependencies, change
frequency, restart requirements, business and security impact, external effects,
potential derivation and continuing need for configurability.

Include Core, AI Engine, frontend, MCP server and supervisor, Compose,
PostgreSQL, Keycloak, launch and deployment scripts, build and CI workflows,
and persistent application configuration. Distinguish build, installation,
startup, runtime and persisted preferences. Track indirect mechanisms and
unresolved consumers; never claim an unverified static inventory is exhaustive.

Classify responsibility as installation/bootstrap, secrets/credentials, user
preferences, administrator policies, technical internals, advanced or
experimental overrides, derivable, and potentially historical/deprecatable
(A–H). Responsibility and recommended action may be separate dimensions;
derivability never removes a secret's protection requirements. No classification
authorizes a change or deletion.

Produce an evidence-grounded parameter catalog, consumers and aliases,
precedence/default matrix, actionable rationalization recommendations,
reproducible quantitative baseline, current/target comparison, minimal standard
installation contract and illustrative example, provider-state functional
matrix, preference/credential preservation strategy, provider-epic boundary,
and proposed subsequent Configuration Architecture application changes. Do not
perform those application changes. Separate facts, hypotheses,
recommendations and unknowns, and report incomplete coverage.

## Acceptance criteria

1. Parameters in the approved scope are linked to consumers and sources, with explicit unknowns.
2. Studied launch modes have a verified precedence/default matrix; no difference is called an error without evidence.
3. Each parameter is classified with justification or marked `UNKNOWN`.
4. Each proposed deletion, derivation or move identifies contracts, consumers, risks and required decisions.
5. Standard startup without an active provider is designed and effects on existing installations identified, without runtime changes.
6. Preservation of existing user choices and credentials is proposed consistently with ADR-074/075.
7. Budgets, ranking and documentary guarantees are identified as constraints without modification.
8. The catalog contains no secrets or sensitive values.
9. The report distinguishes demonstrated behavior, documentary intent, hypotheses and open decisions.
10. A reproducible quantitative complexity baseline has counting rules, coverage and unknowns.
11. A standard target configuration distinguishes mandatory parameters, defaults, derivations, secrets and user choices.
12. Function-level behavior without an active provider is distinguished from mock and from lack of execution authorization.
13. Responsibilities and dependencies with the provider simplification epic are established without duplicating existing contracts.
14. Shared parameters have an identified target authority or explicit open decision and a consistency strategy.

## Constraints

Investigation and design only. No application, provider, credential, default,
budget, ranking, active configuration, schema, deployment, external generation,
embedding, ingestion, synchronization or indexing change. No Story Agent or
EngineeringContext runtime call. Story 0286 and Story 0287 remain `COMPLETED`;
ADR-088 remains `ACCEPTED`; Story 0287 operational validation is suspended.
