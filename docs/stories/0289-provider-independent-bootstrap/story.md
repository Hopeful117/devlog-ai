# Story 0289 — Provider-independent Bootstrap

## Status and authority

**IN_PROGRESS** — canonical Story UUID
`14426cfa-338c-4b77-a37b-1c75086a158f`. Implementation is authorized by the
human mandate dated 2026-12-06. Base revision:
`3ef77898391f311bc1c0a8ada14c750e9b22aa61`.

ADR-089 is the human-approved architectural foundation for this bounded
increment. It is Git-integrated but remains documentary and canonical `DRAFT`;
this Story does not manufacture its canonical acceptance. Scope is limited to
provider-independent bootstrap and preservation of existing execution,
recovery, and authorization boundaries.

## Objective

Allow a new standard installation to start and expose its non-generative
capabilities without a real AI provider or provider credential. Reuse existing
provider contracts, user preferences, credential bindings, enrollment
journeys, stores, and authorization. Do not add a second AI configuration
model or central configuration service.

## Acceptance criteria

1. **AC01 — Provider-free standard startup.** A new standard installation
   starts without selecting a real provider or supplying provider credentials.
   Startup health does not depend on AI capability availability.
2. **AC02 — Distinct capability conditions.** Existing authorities and
   diagnostics distinguish provider absent, explicitly configured mock,
   technically unavailable provider, missing credential, missing execution
   authorization, and capability available and authorized. Generation and
   embedding remain distinct capabilities; provider, user, binding, and
   authorization scope are not collapsed into a global Boolean.
3. **AC03 — No implicit fallback.** No missing, invalid, unavailable, or
   unauthorized provider silently selects mock or another provider. Existing
   explicit provider selections retain their meaning.
4. **AC04 — No implicit AI effects on startup/recovery.** Standard startup
   without a provider, and recovery of work whose required capability is
   unavailable, do not attempt generation, embedding, ingestion, indexing, or
   provider calls. No retry loop or hidden substitution is introduced.
5. **AC05 — Non-generative availability.** Non-generative features remain
   available according to their own dependencies, including authenticated
   journeys and `DOCUMENTARY_STRICT`; strict documentary access never falls
   back to generated or embedded retrieval.
6. **AC06 — Existing configuration and identity preservation.** Explicit
   existing configuration, preferences, identities, credentials, associations,
   and bindings are preserved. No silent provider substitution, credential
   migration, or identity change. The human arbitration recorded for final
   acceptance clarifies that absence of an explicit provider value is not a
   user choice: the former Compose default `openai_chatgpt` and Engine default
   `mock` become provider-unconfigured. Explicit provider and mock selections
   retain their behavior.
7. **AC07 — Protected invariants.** Budgets, ranking, and
   `DOCUMENTARY_STRICT` guarantees are unchanged.
8. **AC08 — Truthful, redacted diagnostics.** Diagnostics explain application
   health separately from capability readiness and authorization, and expose
   no credentials, tokens, or secret values.
9. **AC09 — Recovery and revocation.** Authorized deterministic recovery,
   security revocation, and maintenance continue when they do not require the
   unavailable capability. Schedulers and recovery are not disabled globally.
10. **AC10 — Retain and resume blocked work.** Work requiring an unavailable
    capability is retained and explicitly deferred using existing mechanisms
    where possible. It can resume only after capability availability and
    current execution authorization, binding, and validity checks all pass.
    Provider configuration alone does not authorize bulk resumption.

## Scope and analysis

Trace only paths directly relevant to the acceptance criteria:

- AI Engine startup, `LLM_PROVIDER` validation, provider factories/resolution,
  embedding configuration, and service construction;
- Core dispatch guards, per-user preference and credential binding, task
  execution authorization, durable task recovery, and readiness diagnostics;
- standard Compose defaults, while preserving explicit legacy, development,
  test, and mock configurations;
- frontend health/settings diagnostics and existing provider enrollment and
  configuration journeys;
- repository observation, synchronization/recovery, listeners,
  `ApplicationReadyEvent` backfills, indexing queues/workers, persisted tasks,
  schedulers, retries, and revocation.

For each automatic path, classify deterministic local work, network activity,
provider activity, authorization and persistence effects. Identify the
existing gate and prove whether dispatch was not attempted or was attempted and
failed. Retain work and avoid repeated retries when its required capability is
absent. Preserve explicitly authorized automatic behavior in existing
installations. Do not add persisted states or a general capability abstraction
unless existing contracts demonstrably cannot express the requirement.

## Compatibility constraints

Test separately: new standard installation; explicit existing configuration;
historical inherited default; development profile; and test profile with
explicit mock. Do not rewrite an explicit value as an installation default.
The human's final AC06 arbitration accepts that installations relying only on
the former implicit defaults become provider-unconfigured; it requires no
compatibility parameter, legacy-installation marker, fallback, or automatic
migration in this Story. The future Existing Installation Migration work must
identify the effective pre-update behavior and distinguish explicit settings
from inherited defaults, allow deliberate preservation of prior behavior,
validate the target configuration, and avoid silently changing credentials or
preferences. That migration is deferred and is not implemented here.

Do not modify active configuration, existing credentials or historical
secrets, identities or associations, budgets, ranking, authorization contracts
without demonstrated necessity, or unrelated recommendations from Story 0288.
No live deployment, active data migration, real provider call, external
generation/embedding, operational ingestion/synchronization/indexing, or V1–V3
execution.

## Validation and evidence

Run isolated provider-free automated tests with synthetic data, test stores,
persisted-work fixtures, and instrumented external boundaries. Cover:

- fresh standard startup with no provider credentials;
- explicit existing provider configuration, inherited historical default,
  explicit mock, and development/test profiles;
- absent, unavailable, configured-but-unauthorized, and simulated
  available-and-authorized states;
- generation and embedding independently available/unavailable;
- authenticated non-generative and strict documentary workflows;
- pending/recovered work, current authorization and binding rechecks, and
  authorized resumption;
- legitimate recovery, revocation, maintenance, retries, and schedulers.

Assertions must observe boundary invocation counts/events, distinguishing no
attempt from attempted failure. Verify no retry storms, no lost persisted
work, no secret leakage, and no active installation data or credentials used.
Isolated startup validation is permitted only with synthetic data, distinct
volumes, and controlled provider boundaries.

Deliver a behavior matrix, compatibility analysis, AC01–AC10 evidence report,
isolated startup evidence, exact diff, limitations, and a before/after measure
of configuration surface changed by this Story only. Do not claim reduction of
the 444 candidate groups from Story 0288.

## Governance

```text
DEVLOG_PREFLIGHT: DOCUMENTARY_EXCEPTION
STORY_AGENT_EXECUTED: false
SCOPE: PROVIDER_INDEPENDENT_BOOTSTRAP_IMPLEMENTATION
```

The exception is specific to this authorized Story; it does not change
permanent preflight policy. Operational validation of `DOCUMENTARY_STRICT`
remains suspended during Deployment Modernization. Story 0286, 0287, and 0288
remain `COMPLETED`; ADR-088 remains `ACCEPTED`; operational validation of
Story 0287 remains suspended.
