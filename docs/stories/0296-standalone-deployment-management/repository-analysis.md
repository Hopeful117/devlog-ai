# Story 0296 — Implementation-Oriented Repository Analysis

## Workflow status

**Repository Analysis approved by the human owner on 2026-12-08.**

Story 0296 is human-approved. This analysis completed the Repository Analysis
stage and was explicitly approved before Implementation Planning. It does not
supersede the approved Implementation Plan or authorize release publication,
active-installation changes, or historical installation migration.

The `REPOSITORY_ANALYSIS: APPROVED_BY_HUMAN` marker in the original proposal
records the earlier Phase 08 proposal analysis; it does not approve this
implementation-oriented analysis.

## Repository state and scope

- Integrated baseline: `83aeddcbf20d2f1f9b8e1c5a27abe0bc685bf0d8`, merge commit
  for PR #315. Its first parent is `3212a073a608eb0c598d441862fee9dab9f00777`
  and second parent is proposal commit `c91887b11627f4ed09cb8f1435549455deb2efe6`.
- Analysis checkout: clean, detached worktree at the integrated baseline before
  this analysis artifact was added. The main workspace has unrelated existing
  modifications; they were not inspected further or changed.
- Story: `docs/stories/0296-standalone-deployment-management/story.md`,
  canonical DevLog UUID `6655553c-0bb6-4edb-afd0-50187e621829`.
- DevLog lifecycle remains `REGISTERED`. Do not start it at this stage; the
  workflow starts the lifecycle only after Implementation Plan approval.
- No implementation, release publication, active or historical installation
  operation, ADR status change, or unrelated refactoring was performed.
- Curated Obsidian context was not consulted. The Story is bounded by the
  repository's canonical lifecycle architecture and implementation; no
  transverse note was identified as necessary to establish the current
  repository state.

## DevLog context and evidence limits

A targeted `devlog_story_agent` request used the canonical Story UUID, scoped
files and the integrated revision. It resolved revision
`83aeddcbf20d2f1f9b8e1c5a27abe0bc685bf0d8` and returned task/snapshot
`43f38900-b3c7-496e-9da6-a872a0296b53`, but terminated with
`PROVIDER_INCOMPLETE_RESPONSE` and no usable analysis. Freshness was `STALE`;
the source had ingested only through `3212a073a608eb0c598d441862fee9dab9f00777`,
and the response was truncated (`1,285` candidates; `32` selected). The result
was not retried, and no indexing, ingestion, or provider repair was attempted.

All implementation findings below are grounded in the current repository at
the integrated baseline. The failed DevLog result contributes no technical
claims.

## Governing Story and architecture

- Story 0296’s six work packages and AC01–AC16 are the implementation boundary.
  The authorized subject is only a positively identified installation created
  by the supported Story 0293 standalone flow.
- [ADR-089](../../decisions/ADR-089.md) distinguishes release, installation,
  configuration, runtime, and data/recovery identity. Its invariants require
  explicit authorized operations, durable separately managed releases,
  truthful observation, protected configuration and secrets, and separation of
  application rollback from data recovery. It rejects premature full
  orchestration, a full lifecycle state machine, and an administration service.
  ADR-089 remains `DRAFT`.
- Story 0292 supplies official release identity, artifact provenance and strict
  manifest verification. Story 0293 supplies the fresh standalone installation
  contract. Story 0294 supplies guarded MCP artifact preparation and
  diagnostics. Story 0295 supplies encrypted, integrity-verified backup and
  isolated fresh-destination recovery. Reuse these contracts; do not duplicate
  them.
- Historical DevLog installation migration and effective MCP client path,
  adoption, observation and reconnection remain Phase 09. Neither is part of
  this Story.

## Existing implementation and reusable mechanisms

### Release identity, artifacts and manifests

- `tools/release/release.py` defines closed manifest shapes for schema v1 and
  v2 (`validate_manifest`, lines 371–403); v2 adds the standalone bundle and
  pinned infrastructure inventory. It validates canonical JSON shape, exact
  release identity, source/workflow/run identity, immutable component digests,
  source-pinned configuration/migration references and attestation subjects.
  `read_verified_manifest` also verifies the manifest attestation.
- The v2 validation claim at `manifest_for` is only
  `same-release-components-on-fresh-test-database`. It is not an upgrade
  compatibility claim.
- `tools/standalone/verify_manifest.py` is a separate, dependency-free external
  installer verifier. It accepts standalone-installable v2 only, requires an
  exact field set and the same fresh-install validation scope, and validates
  bundle inventory and contents before extraction.
- `tools/standalone/bootstrap.sh fetch` downloads and validates the manifest,
  bundle and their attestations; `install` re-verifies trust and content before
  creating a new installation. `tools/release/test_release.py` covers strict
  identity, v1/v2 shapes, historical v1 fixture behavior and the external v2
  installer verifier.
- **Important current-state gap:** bootstrap copies bundle files into the new
  installation root and writes component image references into `.env`; it
  does not retain the verified release manifest or a separately versioned
  installed release directory. Existing `.env` does retain pinned application
  and infrastructure images, while `.project` identifies the Compose
  installation. Exact source-release provenance therefore cannot be assumed
  from the present installed files alone.
- The small compatibility-contract extension belongs in the existing release
  producer/verifier and standalone pre-install trust verifier, with coordinated
  tests. Retain the v1/v2 paths exactly. A new target manifest schema can carry
  a bounded list of source-to-target compatibility declarations. Each
  declaration should identify a source release by its verified manifest
  digest and exact artifact/configuration/migration identities, state the
  tested source database/configuration scope, and be covered by the target
  manifest's existing attestation. The target's own artifact identities are
  already in that attested manifest; do not place a target manifest's
  self-digest in its own compatibility declaration.
- The contract must bind the release pair and both ends of the migration
  transition without relying on version ordering. Do not claim compatibility
  for every historical release. If an installed source cannot be tied to one
  exact verified source identity, or no declaration covers its observed
  configuration and migration state, return unknown/incompatible and stop.
  Test fixtures must be clearly fixture-only and must not extend public release
  claims.

### Standalone install, Compose and runtime observation

- `tools/standalone/compose.sh` roots commands at the installation directory,
  reads required local secrets with format checks, derives installation
  identity from `.project`, and passes an explicit Compose project name. This
  is the strongest existing reusable installation identity boundary, but
  `DEVLOG_COMPOSE_PROJECT` can override the project name. A deployment operation
  must reject or deliberately normalize that override and verify the effective
  Compose project against the captured `.project` identity before every action;
  otherwise its lock/operation identity, backup volume names and Compose target
  can diverge.
- `tools/standalone/compose.yaml` consumes image identities from `.env`,
  mounts installation-owned data volumes and secrets, and starts Core after
  PostgreSQL, Keycloak and AI Engine are healthy. Core is the schema-changing
  component; the repository README and bootstrap state that Flyway applies
  migrations when Core starts.
- `tools/standalone/bootstrap.sh status` and `diagnose.sh` provide Compose
  status output only. They do not currently prove release-manifest identity,
  the running container image digest, full health, or database compatibility.
  `bootstrap.sh install` is fresh-install-only and refuses an existing target.
- The current deployment surface has no separately staged release tree,
  active-release selector, update command, durable installation operation
  record, maintenance lock, or update recovery/reconciliation operation.
- **Release/configuration separation is a material implementation point:** the
  current installer copies a bundle into the installation root and stores image
  references beside operator configuration in `.env`. The plan must specify a
  minimal, durable way to retain immutable release inputs and select exact
  target component digests without replacing user-owned settings, secrets, or
  installation identity. It must not assume a ready-made atomic release
  selector exists.

### Backup and maintenance serialization

- `tools/standalone/backup.sh` performs read-only recovery preflight, records
  which known Compose services were running, stops them in dependency-aware
  order, verifies no Compose writer remains, calls the existing encrypted
  snapshot/verification path, restores the prior service set, and only then
  publishes the verified candidate. Its traps restore prior service state and
  clean candidate artifacts on failure/interruption.
- `tools/standalone/recovery.py` owns backup inventory, named-volume and
  installation-file checks, recovery-key custody checks, encrypted snapshot
  creation, full verification, atomic no-overwrite publication, and isolated
  restore. `tools/standalone/test_recovery.py` covers interrupted backup cleanup,
  active-writer refusal, secret-redacted failures and isolated recovery
  failures. These are reusable mechanisms, not a deployment lock.
- **There is no current maintenance lock.** Backup itself stops services and
  snapshots volumes; a deployment doing the same concurrently could invalidate
  consistency or restart services unexpectedly.
- Recommended ownership for planning: one top-level maintenance operation owns
  one per-installation OS advisory lock from before its final preflight through
  terminal operation-record persistence and post-operation verification. A
  direct backup invocation must acquire that same lock. When deployment calls
  backup as a nested phase, it must reuse the already-held lock rather than
  block on a second acquisition or expose an unguarded “skip lock” mode. A
  shared lock helper can validate the canonical installation lock descriptor;
  a child process can inherit the same locked open-file description. The
  implementation plan must choose and test the exact interface, descriptor
  lifetime, canonical lock path, and failure behavior. Do not treat
  environment-variable assertions or caller-supplied “already locked” booleans
  as proof of ownership.
- Do the initial read-only preflight before asking for the single operator
  authorization. Then acquire the lock and repeat all mutable/race-sensitive
  checks (installation identity and files, current active digests/runtime,
  schema/configuration compatibility, backup prerequisites, resources, and
  absence/reconciliation of a prior operation). If a check changed, release
  without backup/deployment and ask the operator to review the new result.
- Backup restores the prior running-service set when it returns. Deployment
  must account for that behavior explicitly: retain the lock across both stages
  and avoid an unprotected writer window after the backup snapshot. A bounded
  integration path is for the deployment owner to record the original running
  service set, stop and verify all writers before invoking the existing backup
  entry point, then let backup observe that all services were already stopped.
  Its existing service-restoration logic will then leave them stopped, so the
  verified snapshot remains the pre-deployment recovery point. If backup fails
  before migration, the deployment owner may restore only the original service
  set after revalidating the old release. Preserve this failure/cleanup behavior
  in tests. No second workflow may start while backup or deployment owns the
  lock.

### Migration boundary and observability

- Migration is implicit in Core startup, not exposed as a separate operator
  command. `tools/standalone/bootstrap.sh` queries
  `flyway_schema_history` after a fresh start and checks for successful rows;
  it does not provide a pre-start deployment migration boundary.
- To satisfy AC05/AC09 and the human's explicit migration-boundary constraint,
  persist and durably flush a `MIGRATION_POSSIBLE`/equivalent boundary before
  invoking any Compose operation capable of starting Core (including a broad
  `up` that may create dependencies and start Core). Starting Core can run
  Flyway; therefore a record written after process launch is too late. Keep
  the pre-boundary setup staged so non-migrating services can be started or
  checked separately if needed.
- The preflight needs the current migration history and successful/failed or
  partial state before deployment; `flyway_schema_history` alone cannot be
  reduced to a maximum version without checking failed rows, checksums and
  exact source/target evidence. The target's migration assets are
  source-pinned, but there is no currently implemented exact-pair test/result
  declaration.
- After writing the possible-migration boundary, any crash or uncertain Core
  startup is treated as migration attempted/unknown—not as a safe pre-migration
  failure. Reconciliation is read-only: inspect the durable record, actual
  running image identities, container state, database Flyway history and
  service health. If these do not establish one safe state, report `UNKNOWN`,
  leave services/data untouched, keep the verified backup, and direct the
  operator to human reconciliation and Story 0295's fresh-destination restore.
  Never blindly retry, auto-downgrade, or restore over the source data.

## Minimal operation and identity record

No current durable-operation record exists. Keep the record bounded to what is
necessary to prevent unsafe progress and explain an interrupted operation:

- schema/version for this record format;
- random operation ID and explicit phase/status;
- canonical installation root identity plus `.project` value and the
  installation filesystem identity captured under lock;
- exact source and target verified release-manifest digests and component
  artifact identities;
- backup-set ID, verified result and installation/source binding;
- last durably completed stage;
- migration boundary state (`NOT_POSSIBLE`, `POSSIBLE/UNKNOWN`, verified result)
  and captured schema-history evidence needed for reconciliation;
- terminal/interrupted outcome and timestamps.

Do not store secrets, secret values, recovery identities, provider credentials,
or full environment contents. Use installation-private permissions, atomic
replacement and durability appropriate to a crash record. Before every
mutating stage, re-check that the root and `.project` still match the captured
installation identity; pass one immutable operation context to backup and
deployment. A path swap, identity mismatch, malformed record, nonterminal
record, or conflicting active release blocks mutation. The exact serialization
and fsync mechanics are Implementation Plan decisions, not settled here.

## Disposable validation strategy and existing test seams

Existing focused seams are `tools/release/test_release.py` and
`tools/standalone/test_recovery.py`; there is no standalone deployment manager
or update test suite yet. The Story's disposable strategy can reuse the
supported bootstrap and recovery architecture, but it must not invoke the
historical installation.

Plan for validation in this order:

1. Pure manifest/compatibility contract tests: known exact pair accepted;
   absent, malformed, duplicate, unsupported, wrong artifact digest,
   configuration/migration mismatch, unknown state and version-order-only
   cases rejected. Preserve official v1/v2 fixtures and current standalone v2
   install verification.
2. Read-only preflight tests proving refusal leaves Compose state, active image
   identities, configuration, secrets and data untouched.
3. Disposable supported source installation plus fixture target release. Use
   the production manifest verifier and immutable image identities; keep
   fixtures clearly non-public and do not claim a public compatibility pair.
4. Seed synthetic Core rows, Keycloak identity, AI Engine credential encrypted
   with the exact fixture key, workspace content, `.env`, secrets and
   `.project`; verify all protected state and identity after the successful
   update.
5. Test direct-backup lock acquisition, deployment-owned lock during nested
   backup, second-process contention, owner reporting, process exit release,
   and absence of a deadlock or unguarded nested path.
6. Inject interruption before migration, after the durable migration boundary,
   during Flyway, and after migration before health verification. Verify the
   boundary is persisted before Core can start; stale/uncertain operations
   permit read-only reconciliation only; no automatic migration retry,
   downgrade, restore or false success.
7. Test target health/image/schema observation and diagnostics with missing,
   stale, mixed and unknown observations. Keep MCP client adoption and
   Phase 09 effective-path/reconnection evidence explicitly unknown/deferred.
8. Use unique Compose project names, paths, networks and volumes; enforce
   resource limits and isolation checks; use only synthetic data and no real
   provider/external generation calls. Refuse validation if a disposable
   environment cannot be distinguished from an existing installation.

No validation was run as part of this analysis. No active installation was
started or changed.

## Concrete risks and dependencies

1. **No verified upgrade pair exists in current release evidence.** The current
   claim only covers same-release components on a fresh test database. A
   target release with exact-pair source/configuration/schema evidence is a
   prerequisite to any real update; fixture evidence validates mechanism only.
2. **Installed release provenance is not retained as a complete manifest.**
   Current `.env` image pins may allow component matching, but exact source,
   manifest and compatibility evidence may be unavailable locally. Define
   fail-closed source identification and behavior when the official source
   manifest cannot be obtained.
3. **Manifest schema has multiple consumers.** `release.py`, external
   `verify_manifest.py`, bootstrap fetch/install, release publication workflow,
   fixtures and tests must evolve coherently while historical v1/v2 validation
   remains unchanged. A mismatch could make valid releases unverifiable or
   accidentally install an unqualified manifest.
4. **No durable release-slot model exists.** Current bundle files are installed
   at the installation root and `.env` mixes image pins with local settings.
   The plan must keep target assets separately staged and preserve operator
   settings/secrets without broad installer redesign.
5. **Lock ownership crosses shell and Python boundaries.** The backup entry
   point currently launches Python and Compose itself and restores services.
   Nested ownership, inherited descriptors, stale files, process termination,
   root/path identity and lock-release behavior need explicit tests; lock
   presence alone must not be interpreted as a live owner.
6. **Flyway runs as a Core startup side effect.** The potential-migration
   marker must be persisted before Core can launch. Failures after that point
   can be ambiguous, and version number alone may not represent partial or
   checksum-divergent history.
7. **Post-migration application rollback is compatibility-sensitive.** Do not
   restart the old image unless its exact compatibility declaration covers the
   observed schema; data restoration remains separate, destructive only under
   an independently authorized procedure, and never automatic here.
8. **Story 0295 backup changes service state.** Its restoration of previously
   running services must be coordinated with deployment while the same
   maintenance lock remains held; deployment must not interpret backup success
   as proof that no service writer can resume.
9. **Story 0293 retains an explicit acceptance waiver.** Use only its declared
   supported flow and clearly state limits; do not silently broaden platform or
   installation support.
10. **Phase 09 MCP evidence is unresolved.** An update can verify the DevLog
    standalone runtime without proving MCP client adoption or reconnection.
    Preserve the existing separation and status.
11. **Availability objectives are unspecified.** Current evidence supports an
    operator-visible maintenance window, not zero downtime.

## Repository Analysis conclusion

The Story is implementable within the existing architecture, but only after an
Implementation Plan resolves the bounded cross-cutting contracts above. The
smallest coherent implementation surface appears to be:

- a versioned target-release compatibility declaration and coordinated strict
  producer/consumer validation;
- supported-installation/source identity and read-only preflight;
- a shared per-installation maintenance-lock owner with an explicit
  lock-preserving nested backup path;
- a minimal atomic operation record, written before any Core/Flyway-capable
  start;
- staged immutable target inputs, controlled Compose activation and truthful
  read-only reconciliation;
- disposable integration/failure-injection tests and operator documentation.

This is not approval of any detailed field schema, lock API, operation-record
serialization, command interface, or release compatibility pair. The
Implementation Plan must remain within the accepted work packages and ACs,
reuse existing mechanisms, and must not introduce a general orchestration
framework.

**Repository Analysis ready for human review.**

**Next stage after explicit approval:** Implementation Planning. Stop here until
the human approves this exact Repository Analysis.
