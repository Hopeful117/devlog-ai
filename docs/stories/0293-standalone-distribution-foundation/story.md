# Story 0293 — Standalone Distribution Foundation

## Status and authority

**COMPLETED — human accepted with an explicit waiver of the remaining dedicated
standalone-installation acceptance campaign.** Acceptance evidence and the
unverified criteria remain distinguished in
[`acceptance-report.md`](acceptance-report.md); no unexecuted criterion is
represented as passed.

Canonical DevLog Story UUID: `84fc3077-75cc-4f09-b0c8-29ff402c4e6a`.
Canonical status is `COMPLETED`, recorded through the standard Story lifecycle
at target commit `5bc916cfbad108a430540127ef903cb89d43ad4b`. The project owner
accepted the official `v0.4.0-rc.3` release and independently verified
distribution evidence, and explicitly waived the remaining dedicated
installation campaign for current development objectives. This disposition
does not change any AC evidence status, claim a successful fresh installation,
authorize deployment or migration, or change ADR-089 from `DRAFT`.

The acceptance report and this status clarification are documentation-only;
their protected-branch integration does not authorize implementation, release,
deployment, or installation activity.

```text
STORY_NUMBER: 0293
STORY_UUID: 84fc3077-75cc-4f09-b0c8-29ff402c4e6a
REFERENCE_REVISION: 8dd61674bcfcdb4d32d54dfdd56e8b4386b80a0b
DEVLOG_PREFLIGHT: FAILED — PROVIDER_INCOMPLETE_RESPONSE
DEVLOG_SNAPSHOT: 0b0728dc-389e-47d9-bf86-5e78a0eb59e6
DEVLOG_RESULT: no persisted Story Context result; getResult returned not found
IMPLEMENTATION_AUTHORIZATION: APPROVED
```

The Story Agent preflight was submitted and resumed using the same request and
idempotency key. DevLog resolved the pinned revision consistently, but the
snapshot is `FAILED` with `PROVIDER_INCOMPLETE_RESPONSE`; its diagnostic says
no retry was attempted, and the authenticated result read returned `not found`.
The projection was `PARTIALLY_FRESH` / `STALE`, marked truncated, and reported
zero accepted reviews. No synchronization, ingestion, indexing, or projection
refresh was performed. The accepted design is the human-provided mandate and
the preceding repository-grounded design report; neither is represented as a
successful DevLog analysis.

Story 0292 (`025a90ac-0692-4f46-814c-1d8b1c77aee0`) remains `COMPLETED`.
Stories 0286–0291 remain `COMPLETED`. ADR-088 remains `ACCEPTED`; ADR-089
remains `DRAFT` and is the approved direction/invariants reference, not a
canonically accepted ADR. Operational validation of Story 0287 remains
suspended. No new ADR is proposed.

The release `v0.4.0-rc.2`, its source revision
`0da6dd6cb32cb850204958a05f03ef853f42b5dc`, and run `47765122624` attempt 1
are historical inputs only. They must not be changed or represented as a
standalone distribution. `v0.4.0-rc.3` is a proposed future candidate only;
its production requires separate human authorization.

## Objective

Deliver one coherent, verifiable first-installation path for DevLog AI that
works on Linux/amd64 without a DevLog AI source checkout, local application
builds, provider credentials, or access to an existing installation. Use
official GitHub Releases and Docker Compose, and consume the official
Core/AI Engine/Frontend images by immutable digest.

The deliverable is an installation foundation, not a general deployment
manager. It distributes and verifies a versioned installation bundle, prepares
separate local configuration and per-installation secrets, starts a tested
Compose topology, supports provider-free authenticated use, and provides
truthful diagnostics.

## Approved design decisions

1. One Story covers the useful first-installation path.
2. Distribution is through public GitHub Releases. A release contains a
   versioned, attested installation bundle and a versioned release manifest.
3. Manifest v2 adds the bundle identity and retains all four existing Story
   0292 artifact identities and proof requirements. Manifest v1 remains
   verifiable under its historical contract but never means “standalone
   installable.” `rc.2` remains v1 and unchanged.
4. The installation bundle is source-pinned to the same full source revision
   as the application artifacts. It contains only installation resources;
   it does not contain application images, a source checkout, real secrets,
   or installation data.
5. Initial trust is established by a recognized external attestation verifier,
   not by executing bundle contents. Before running any bundle-supplied
   bootstrap, the user obtains the manifest and bundle using trusted
   preinstalled tools and verifies both with the external verifier and
   standard digest checking. The manifest and bundle must be verifiable
   without a DevLog checkout, GitHub account, or PAT; anonymous verification
   must be demonstrated.
6. Docker Compose remains the runtime. Application and infrastructure images
   are selected by immutable digests for the declared platform and tested
   combination. No local application build is permitted.
7. Local secrets are generated cryptographically, unique per installation,
   stored separately from bundle/configuration, protected by restrictive
   permissions, and never printed in bootstrap output or diagnostics.
   Compose file-backed secrets may be used where supported. They are not an
   encrypted vault; privileged Docker administrators can inspect container
   configuration, mounts, or process state.
8. Keycloak state persists. Reuse the PostgreSQL deployment if verified
   compatible, with separate DevLog and Keycloak databases, technical
   identities, and least-privilege grants. Never reuse Core credentials for
   Keycloak.
9. A realm bundle contains no predefined human credentials or inappropriate
   static identities. The first human identity must be explicitly authorized;
   a Keycloak technical administrator is not a DevLog business principal.
10. Default exposure is local and minimal. Internal services remain private
    unless a tested browser/OIDC/callback path requires a host mapping.
11. First startup is provider-free. Provider selection, generation, and
    embedding remain unconfigured unless a user later configures them through
    existing product paths.
12. No full CLI, service, persistent lifecycle state machine, automatic update,
    rollback, backup/restore, existing-installation migration, MCP lifecycle,
    ARM64, or desktop-OS support is included.

## Scope

### In scope

- Evolve the strict release manifest contract and its validators/tests to v2.
- Preserve v1 verification behavior and historical verification of `rc.2`;
  explicitly reject unsupported versions and unknown schema shapes.
- Build and content-screen a minimal installation bundle from the exact release
  source revision. Bind its version, source, platform, compatibility,
  checksum, immutable identity, and required provenance policy into v2.
- Attest the bundle as an additional release subject without removing or
  weakening attestations and verification for the three OCI images, MCP JAR,
  or manifest.
- Include the minimum tested Compose file, Keycloak realm/import resources,
  PostgreSQL initialization resources if needed, a non-secret configuration
  example, a small bootstrap and diagnostic, and first-install documentation.
- Establish the initial trust sequence using an external verifier available
  before any bundle script is run. Verify the manifest first, then verify the
  bundle and its digest/provenance before extraction or execution.
- Demonstrate download and cryptographic verification from official public
  sources in a clean Linux/amd64 environment with no DevLog checkout and no
  GitHub login/PAT. If anonymous verification is blocked by external policy or
  tooling, stop for human arbitration; do not fall back to checksums alone.
- Add one maintainable bootstrap entry point, not a general-purpose CLI. It
  checks prerequisites, obtains/verifies approved release inputs, collects
  human choices, generates local configuration/secrets, pulls exact image
  digests, starts the services in dependency order, and reports actionable
  status without disclosing secret values.
- Define a durable installation layout that separates immutable release
  resources from configuration, secrets, minimal state, data, and diagnostics.
  Docker named volumes are acceptable for data; no single physical layout is
  mandated if these separation and persistence invariants are met.
- Use an isolated disposable Linux/amd64 validation installation and only
  synthetic identities, secrets, and data.

### Explicitly excluded

- Any change to `v0.4.0-rc.2`, its assets, manifest, attestation, tag, or GHCR
  packages; any mutation of the historical `rc.1` draft or assets.
- Dispatching or publishing `v0.4.0-rc.3` without separate explicit approval.
- Existing installation changes, data migration, MCP activation, real provider
  calls, generation/embedding, operational ingestion/synchronization/indexing,
  DOCUMENTARY_STRICT changes, or operational V1–V3.
- Automatic updates, full deployment management, complete CLI, administration
  service, rollback, backup/restore, secret rotation, Kubernetes, ARM64,
  Windows/macOS, or mandatory reverse proxy/TLS termination.
- Changes to budgets, ranking, or provider authorization boundaries.

## Functional requirements

1. The release page is the user-facing source for a selected official version.
   The bootstrap retrieves the manifest and the bundle without cloning source.
2. The bootstrap checks required tools, platform, permissions, available disk
   space, and selected local ports before starting containers. Missing
   prerequisites or port conflicts are diagnosed before claiming success.
3. The distribution verifier supports exactly the documented manifest
   versions. It applies the historical v1 contract to v1 releases and never
   infers standalone installability from a valid v1 manifest.
4. Manifest v2 validates required bundle fields: asset name, immutable digest
   identity, checksum, source revision, platform, compatibility scope, and
   required provenance reference/policy. It retains and validates all existing
   v1 source/workflow/run identity, three OCI references, MCP JAR checksum,
   platform, compatibility, and attestation data.
5. Duplicate keys, missing required values, unknown schema versions, unexpected
   fields, malformed identities, duplicate component digests, unsupported
   platforms, and inconsistent source/release identities fail closed.
6. Before extracting or executing any bundle-provided program, the documented
   trust preflight uses preinstalled external attestation-capable tooling to
   validate the manifest against the expected repository/workflow policy, then
   validates the bundle attestation, subject name/digest, source revision,
   workflow/run identity, predicate, and platform against that manifest. No
   bundle-supplied code participates in establishing initial trust. The
   verified bootstrap may repeat the checks defensively, but is not the trust
   root and cannot be the first verifier.
7. Both manifest and bundle verification work anonymously in the tested clean
   environment. No GHCR credentials, GitHub account, PAT, or DevLog checkout
   are required. If this cannot be demonstrated, publication/installation
   acceptance is blocked pending human arbitration; there is no checksum-only
   fallback.
8. The bundle contains only the resources required by the tested first-install
   topology. It excludes application image layers, source checkout/build
   contexts, development/test-only fixtures, runtime data, and real or
   predefined provider credentials. Content screening rejects disallowed
   secrets, private keys, installation state, and unexpected files before
   publication.
9. Every application image is pulled using the manifest’s exact digest
   reference. PostgreSQL/pgvector and Keycloak are also pinned by digest in the
   verified release contract. The exact upstream image identity, platform,
   versions, and tested compatibility are recorded; no broader compatibility
   is claimed.
10. Installation resources and all application/infrastructure identities are
    linked to one full source revision. The installer refuses mixed revisions,
    an absent asset, wrong digest, unsupported platform, or incomplete release
    inventory before starting services.
11. The bootstrap asks only for necessary human decisions: local ports and
    exposure, durable data location, and the explicitly authorized initial
    human identity. It derives only values supported by the existing
    configuration contract; it does not infer issuer, realm, client, or
    redirect settings from an unrelated URL.
12. Configuration, generated secrets, release resources, and persistent data
    are distinct. Secret values are cryptographically generated, unique per
    installation, stored outside the bundle and source repository with
    restrictive local permissions, and omitted from stdout/stderr, logs,
    summaries, and failure diagnostics.
13. For every selected service secret, the Story documents whether the actual
    image/component reads a mounted secret file. Where a component only
    accepts environment variables, any minimal adapter is explicit, tested,
    avoids value logging, and documents the visibility to privileged Docker
    users. No unsupported `_FILE` behavior is assumed.
14. PostgreSQL initialization creates separate DevLog and Keycloak databases
    and separate technical identities with least-privilege grants. Credentials
    are distinct and sourced from generated local secrets. If this topology
    proves incompatible with the selected Keycloak release, the implementation
    stops for a documented minimum-topology arbitration rather than silently
    sharing credentials or data.
15. Core runs Flyway migrations against a new disposable DevLog database.
    Startup is considered successful only after the migration history is
    valid and the required service readiness checks pass.
16. Keycloak realm import uses release-bundled, reviewed configuration without
    predefined real-user credentials. Keycloak’s database state is persistent.
    An explicitly approved synthetic human identity can authenticate through
    the actual browser OIDC flow; this identity is separately authorized in
    DevLog. The technical Keycloak administrator alone cannot satisfy this
    criterion.
17. The installed topology exposes only the tested frontend and identity
    endpoints required for the local browser/OIDC journey. Core, database, and
    AI Engine remain internal unless an evidenced callback flow requires a
    narrowly bound local endpoint. Core-to-AI Engine and frontend-to-Core
    communication use the configured internal/same-origin routes.
18. On first startup, AI Engine health reports generation and embedding as
    `NOT_CONFIGURED`; no mock or real provider is selected as fallback. No
    provider credentials are required, no external AI call occurs, and no
    installation-triggered synchronization, ingestion, or indexing occurs.
19. The bootstrap reports each required stage truthfully (verified, prepared,
    started, healthy, or failed), provides corrective next steps, and does not
    report installation success while any required service or user journey is
    unhealthy.
20. Failures for absent/invalid manifest, provenance, bundle, artifact,
    checksum/digest, resource inventory, configuration, required secret,
    prerequisite, port conflict, PostgreSQL initialization, Flyway migration,
    Keycloak readiness, or application startup are tested. Failure diagnostics
    are actionable and secret-redacted; unverified content is never executed.

## Acceptance criteria

| ID | Criterion |
|---|---|
| AC01 — Canonical v2 manifest | A strict v2 validator accepts the complete bundle-aware contract and preserves validation for all four existing Story 0292 artifact subjects and their proof policy. |
| AC02 — Historical v1 | Valid v1 manifests remain verifiable under the unchanged historical rules; the `rc.2` v1 manifest verifies without modification and is explicitly not classified as a standalone distribution. Unknown versions, duplicate keys, missing required fields, and unsupported shapes fail closed. |
| AC03 — Bundle identity and source binding | The published bundle is a named, immutable, checksummed and attested subject. Its source revision, release, Linux/amd64 platform, compatibility scope, inventory, and provenance requirements match the manifest and the application artifacts. |
| AC04 — Bundle minimization and screening | A deterministic inventory/content check proves the bundle contains only required installation resources and excludes source checkout, application images, development/test-only resources, runtime data, secrets, and credentials. Unsafe or unexpected content blocks publication. |
| AC05 — Non-circular initial trust | In a clean environment with no DevLog checkout, a documented preflight using preinstalled external tools validates the manifest and bundle against the approved publisher/workflow policy before extracting or executing any bundle content. The bundle bootstrap is not the trust root. Negative proof cases fail closed. |
| AC06 — Anonymous official retrieval | Manifest, bundle, attestations, and digest-addressed public images are retrieved from the official release/registry and verified without a GitHub account, PAT, or GHCR credential. If the required public verification flow cannot be demonstrated, AC06 fails and no weaker trust fallback is accepted. |
| AC07 — No checkout or local build | Installation succeeds in an environment with no DevLog source checkout, no repository mounts, and no Java/Python/Angular build. Every application image is pulled by the manifest’s immutable digest. |
| AC08 — Immutable infrastructure selection | PostgreSQL/pgvector and Keycloak references are digest-pinned, source/identity and platform are recorded, and only the exact tested combination is claimed. |
| AC09 — Minimal first-install journey | A new user can select an official version, verify prerequisites and release, make the required local/exposure/data/identity choices, generate configuration/secrets, start the stack, read diagnostics, open the frontend, and complete the tested browser OIDC login. |
| AC10 — Local secret protection | Per-installation secrets are cryptographically generated, distinct, stored outside release resources/repository with restrictive permissions, never printed or logged, and consumed through documented file mounts where supported. Environment-only consumers and privileged-Docker visibility are explicitly documented and tested. No shared default or provider credential is present. |
| AC11 — PostgreSQL and Keycloak initialization | A fresh PostgreSQL instance has separate DevLog and Keycloak databases and distinct least-privilege technical identities. Keycloak realm initialization is safe for a real installation, contains no predefined human credentials, and its state survives container recreation. |
| AC12 — Fresh database migrations | The initial Core startup applies the packaged Flyway migrations to a fresh isolated database and verifies a valid migration history before declaring Core ready. No existing database is migrated. |
| AC13 — Network and identity boundaries | Frontend-to-Core, Core-to-AI Engine, OIDC issuer/realm/client/redirect, and any required callback paths work in the tested local topology. Unneeded internal ports are not host-exposed; issuer and redirects are not guessed. |
| AC14 — Provider-free runtime | Core, AI Engine, Frontend, PostgreSQL/pgvector, and Keycloak reach the documented health state. AI generation and embedding remain `NOT_CONFIGURED`; no mock/real provider fallback, external provider call, or implicit external data operation occurs. |
| AC15 — Persistent-state recreation test | After seeding synthetic Core data, Keycloak user/realm state, and relevant AI Engine persistent state, all service containers are stopped, removed, and recreated while retaining only the declared persistent stores. The data, authorized identity, installation configuration, and provider-free status remain correct without accidental reinitialization. |
| AC16 — Source and active-install isolation | Validation uses a unique Compose project/network and unique named volumes; no active-installation volumes, secrets, identities, or data are accessed or modified. The source workspace is absent from the installer/runtime environment. |
| AC17 — Fail-closed diagnostics | Negative tests cover invalid/missing release proof and artifacts, tampered bundle, configuration/secret/prerequisite failures, port conflict, PostgreSQL/Keycloak initialization, migration, and service startup. Each case blocks success, avoids executing unverified content, and provides actionable redacted diagnostics. |
| AC18 — Release and lifecycle boundary | No `rc.2` or `rc.1` object changes. Production of a future candidate (proposed `v0.4.0-rc.3`) occurs only after separate human authorization and protected release checks. Installation validation uses the officially published, retrieved and verified candidate, not only a local bundle build. No active installation, rollback, backup/restore, or migration is performed. |

## Validation strategy

Use an isolated, disposable Linux/amd64 VM or equivalent clean runner. It must
not contain or mount a DevLog AI checkout and must not reuse containers,
networks, named volumes, secrets, credentials, or data from an active
installation.

1. Obtain the official release through its public entry point from the clean
   environment. Record exact version, manifest, bundle, attestation, image, and
   infrastructure identities.
2. Verify trust from the outside inward using tools already present in the
   clean environment: external verifier availability and policy → manifest
   attestation and schema → bundle attestation and digest → bundle extraction
   → reviewed bootstrap. Do not execute bundle code to establish the
   authenticity of that same bundle. Demonstrate anonymous operation.
   Include tampering, missing proof, wrong publisher/workflow, wrong subject,
   and unsupported manifest-version cases.
3. Install with unique local ports/project identity and generated synthetic
   secrets. Run without provider configuration, source checkout, local build,
   or pre-existing Docker images. Verify exact digest pulls and pinned
   infrastructure.
4. Verify PostgreSQL database/user separation, fresh Flyway history, Keycloak
   initialization, healthy Core/AI Engine/Frontend, browser frontend access,
   and a real isolated OIDC login with an explicitly authorized synthetic
   DevLog identity.
5. Assert generation/embedding are `NOT_CONFIGURED` and verify the absence of
   provider calls and implicit ingestion, synchronization, indexing, or
   embedding/generation effects.
6. Seed only synthetic Core, Keycloak, and relevant AI Engine state. Remove
   and recreate service containers while preserving the declared data stores.
   Verify state and identity survive and services do not silently reset their
   databases or configuration.
7. Exercise each AC17 failure with a fresh isolated namespace or safe fixture.
   Confirm nonzero/failed outcome, actionable redacted diagnostic, no false
   success, and no execution of an unverified bundle.
8. Keep the candidate-production gate separate: this Story does not authorize
   a release dispatch. After implementation review and separate explicit
   release authorization, produce the proposed candidate through the protected
   release workflow. Final distribution acceptance requires independently
   retrieving and installing that official candidate, not only testing a local
   build.

## Dependencies and implementation planning constraints

- ADR-089 (direction/invariants; remains `DRAFT`), ADR-088 (accepted strict
  context guarantees), Story 0289 provider-independent bootstrap, Story 0291
  standard installation contract, and Story 0292 release/provenance contract.
- Existing release workflow, strict manifest validator, attestation policy,
  content-screening tooling, three image Dockerfiles/artifacts, MCP JAR
  verification, `docker-compose.yml`, Keycloak realm import, Core Flyway
  migrations, and AI Engine persistent stores.
- The current development Compose builds applications from repository-relative
  contexts and bind-mounts `./docker/keycloak`; it is not the standalone
  distribution Compose. Replace or encapsulate those dependencies in the
  versioned bundle without changing the historical release.
- Existing image configuration consumes several secrets as environment
  variables. The implementation must inventory actual selected-image support
  for file-backed secrets and adapt only what is required; do not assume
  environment `_FILE` support.
- Reuse PostgreSQL only after testing separate databases, identities, least
  privilege, and Keycloak compatibility. Do not silently fall back to shared
  credentials.
- Test identity issuer, realm, client registration, browser origins and
  redirects from the actual bundled configuration and user journey. No
  arbitrary OIDC URL derivation is authorized.
- Establish and record the precise protected release-verification tooling
  requirements. Do not make bundle content its own trust root.
- Candidate name `v0.4.0-rc.3` is provisional; check tag/release/draft/run
  availability immediately before any separately authorized dispatch.

## Risks and explicit limitations

- Anonymous verification of GitHub attestations is an acceptance requirement,
  not an established fact. External tooling or service limitations block that
  path until human arbitration; checksums alone are insufficient.
- Strict v1 validation rejects unknown fields. The v2 transition must preserve
  historical `rc.2` verification and avoid accidentally treating v1 as
  installable.
- Keycloak’s present development Compose has no declared durable data volume.
  Persistence and the proposed shared-PostgreSQL topology require direct
  compatibility evidence.
- The current Compose exposes Core, AI Engine, and PostgreSQL host ports and
  contains weak defaults. The standard installation must not inherit these
  blindly.
- Keycloak image behavior, PostgreSQL initialization, component secret-file
  support, OIDC origin/redirect requirements, and container recreation
  persistence must be tested against exact pinned images. No untested
  compatibility is claimed.
- Docker administrators are privileged: mounted secret files and process
  environment are not protected from a hostile Docker administrator. This
  Story does not provide an encrypted vault, secret rotation, backup/restore,
  or protection against privileged host access.
- Database initialization and application migration are irreversible for some
  future data states; this Story validates only a fresh disposable install and
  does not claim rollback or migration of an existing installation.
- The required anonymous-trust, OIDC, or shared-PostgreSQL acceptance criteria
  may reveal an external constraint requiring human arbitration. Do not weaken
  provenance, identity, authorization, or persistence criteria to force a pass.

## Delivery and approval gates

This document records the approved design and acceptance contract. The human
approved implementation and the canonical Story transitioned from `REGISTERED`
to `IN_PROGRESS` at base revision `8dd61674bcfcdb4d32d54dfdd56e8b4386b80a0b`.

The project owner subsequently accepted Story 0293 with the explicit waiver
recorded in `acceptance-report.md`. The dedicated clean-install campaign is
waived, not completed. This acceptance does not authorize committing,
publishing, deploying, installing to a durable user location, modifying an
active installation, or migrating existing data; each applicable operation
retains its separate authorization and safeguards.
