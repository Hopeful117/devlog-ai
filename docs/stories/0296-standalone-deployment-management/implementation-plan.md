# Implementation Plan — Story 0296

## Approval and lifecycle record

**Plan status: APPROVED for implementation by the human owner on 2026-12-08.**

```text
STORY_UUID: 6655553c-0bb6-4edb-afd0-50187e621829
APPROVED_BASELINE: 83aeddcbf20d2f1f9b8e1c5a27abe0bc685bf0d8
REPOSITORY_ANALYSIS: HUMAN_APPROVED
IMPLEMENTATION_PLAN: HUMAN_APPROVED
IMPLEMENTATION_AUTHORIZATION: GRANTED
DEVLOG_BASE_COMMIT: 83aeddcbf20d2f1f9b8e1c5a27abe0bc685bf0d8
DEVLOG_STATUS: IN_PROGRESS
```

This records the human's explicit approval of the Implementation Plan and
authorization to implement Story 0296. DevLog's canonical `start_story_implementation`
transition recorded Story 0296 as `IN_PROGRESS` at the approved base commit.
This plan does not authorize release publication, active or historical
installation changes, ADR status changes, commit, push, or integration.

The human owner additionally approved a **separate operator-authorized legacy
control-bootstrap step** after implementation review found that deployed Story
0293 v2 installations do not yet have the shared-lock-aware backup and Compose
entrypoints. The bootstrap must verify the manager package first, require the
legacy services to be stopped and no legacy backup/recovery process active,
replace only the shared-lock management controls, and leave all services
stopped. Update authorization remains a separate later confirmation.

## Overview

Implement the six accepted work packages in order. Preserve existing release
verification and v1/v2 manifest behavior; add a strict v3 contract for bounded,
attested source-to-target compatibility. Keep release assets immutable and
installation configuration separate. Use one maintenance-lock owner across
deployment and backup, keep writers stopped continuously from backup through
target activation, and durably record a conservative migration boundary before
starting target services.

## Planned Changes

### WP1 — Upgrade compatibility contract (AC02–AC03)

1. Extend `tools/release/release.py` with **manifest schema v3**. Keep the
   existing v1/v2 validators and historical fixtures unchanged.
2. Add a closed, versioned compatibility declaration with a small explicit
   maximum of **eight** source pairs. Each pair identifies:
   - the source's verified manifest digest and release identity;
   - exact source and target artifact identities, with target identities taken
     from the target manifest itself;
   - source and target configuration-contract digests and the unchanged secret
     contract;
   - exact supported source and expected target migration-state fingerprints;
   - a digest-bound test-evidence report for that pair.
3. Add compatibility evidence and the deployment-manager asset as attested
   subjects. The report binds source manifest identity to the target release
   identity and target artifact digests. It must not include the target
   manifest's own digest. The v3 manifest attestation binds its contents; the
   source manifest attestation binds source artifacts. This avoids circular
   identity while authenticating both ends.
4. Update release build/staging to produce and attest these subjects before
   attesting the final manifest. Reject absent, duplicate, malformed,
   oversized, untested, or mismatched declarations.
5. Provide a separately attested deployment-manager asset for legacy v2
   installations whose bundled verifier cannot read v3. Verify that asset with
   the already-required host trust tooling and existing
   repository/workflow/predicate policy before executing it. The manager then
   applies normal production verification to the target manifest and
   artifacts. Do not make the legacy verifier accept v3 or add an unverified
   bootstrap path.

### WP2 — Installation identity and read-only preflight (AC01, AC04–AC06, AC11)

1. Add read-only preflight to the manager. Resolve a source only by fetching and
   verifying a candidate source manifest named by the target compatibility
   declaration, then match its exact component digests against both configured
   and observed runtime identities. Local `.env` values may prove equality;
   they must never construct or establish trusted release identity.
2. If source manifest/provenance, runtime identity, configuration, required
   secrets, or migration state is unavailable or mismatched, report
   `UNKNOWN`/incompatible and stop.
3. Preserve `.env` bytes and secret bytes. Require matching configuration and
   secret contracts; block and document any target requirement for
   transformation or a new secret.
4. Validate canonical installation root, `.project`, `.env` installation-root
   setting, data volumes, runtime containers, and effective Compose project as
   one installation. In normal backup/deployment, reject a
   `DEVLOG_COMPOSE_PROJECT` override unless it matches `.project`. Preserve
   Story 0295's isolated recovery override only in its narrowly scoped recovery
   path.
5. After operator confirmation and lock acquisition, repeat all mutable
   preflight checks. Failed revalidation leaves active release and data
   unchanged.

### WP3 — One maintenance-lock owner and minimal operation record (AC08–AC09)

1. Add a shared maintenance helper owning a stable per-installation advisory
   lock and bounded fail-fast contention policy. Report a redacted operation ID
   and owner metadata only when contention proves another process holds the
   lock.
2. Direct backup and deployment acquire the same lock. Deployment calls backup
   with the already-held lock descriptor; the child validates the canonical
   descriptor and installation identity and does not acquire a second lock. No
   environment flag or caller-supplied boolean may bypass locking. Every public
   backup entry point uses the helper.
3. Reject symlink/path changes and project identity mismatch under lock.
   Revalidate that Compose project, root, volumes, backup target, source
   release, and observed containers all refer to the same installation.
4. Maintain one small versioned, redacted operation record: operation ID,
   `.project` identity, source/target manifest digests, exact component
   identities, last proven stage, backup-set ID, migration outcome and
   terminal/interrupted state. It contains no secrets.
5. Update the record atomically using a private temporary file, file flush,
   atomic replacement and directory flush before each external side effect.
   Keep the lock file stable; process exit releases the OS lock, while a
   nonterminal operation record blocks automatic progress.
6. Provide the separately confirmed `bootstrap-controls ROOT VERIFIED_V2_SOURCE`
   command for
   existing Story 0293 installations. It must refuse while services are running
   or a legacy backup/recovery process is present and must not change user
   configuration, secrets, images or data.

### WP4 — Verified backup and controlled activation (AC07, AC10)

1. Keep target download/staging separate from the active installation. Verify
   the signed manager, target manifest, compatibility report, bundle, and
   artifacts with existing release mechanisms before activation.
2. Under the deployment-owned lock, record the original running-service set,
   stop and verify all writers, then call the existing Story 0295 backup path
   with the same lock descriptor. Because services are already stopped, nested
   backup observes none running and leaves them stopped. Verify the backup
   cryptographically and confirm its installation ID, source image identities
   and retained verified source manifest.
3. Preserve standalone backup behavior: independently invoked backup remains
   responsible for capturing and safely restoring the original service state
   on success or failure. Deployment owns service-state restoration if its
   pre-migration operation fails; nested backup does not restart writers.
4. Store verified source and target release evidence under immutable,
   manifest-digest-keyed release directories. Use one atomic active-release
   selector; keep user configuration, secrets and data outside those
   directories.
5. Update the stable Compose wrapper to resolve the selected release and
   installation-owned configuration/resources. Generate a deterministic
   release Compose input from the verified manifest and reviewed template; do
   not rely on implicit environment-file precedence or rewrite user `.env`
   settings.
6. Exclude only the transient maintenance lock and current operation record
   from Story 0295's backup archive so an in-flight transaction is not restored
   as a live operation. Retain release manifests and other installation
   evidence.

### WP5 — Migration boundary, status and reconciliation (AC05, AC11–AC12)

1. Before starting **any target service**, durably set `migration=POSSIBLE`.
   Core starts Flyway during startup; AI Engine code also creates and alters
   persistent SQLite tables. Do not assume only Core can mutate schema.
2. Start the selected target only after this marker is durable. Record each
   proven stage before the next side effect.
3. Validate source and target migration fingerprints, including failed/partial
   Flyway history and relevant persistent-store schema state. After startup,
   verify target component identities, required health, migration results and
   protected data. A version number alone is insufficient.
4. On interruption, perform read-only reconciliation under the maintenance
   lock. Inspect the record, actual containers/images, schema histories,
   installation identity and service health.
5. Automatic return to the prior application is permitted only while the
   record proves the migration boundary was never crossed and the previous
   identity is intact. After `POSSIBLE`, missing logs or an interrupted process
   do not prove migration was not attempted. Unknown state blocks automatic
   restart, retry, resume, downgrade or restore.
6. Failed or uncertain post-boundary operations leave data and backup intact,
   report `UNKNOWN` where needed, and direct the operator to Story 0295's
   fresh-destination isolated recovery. No in-place restore or automatic
   destructive recovery.
7. Make ordinary supported Compose start/restart commands consult the
   operation record and refuse to start writers while a nonterminal deployment
   is unresolved. Preserve an explicit, validated recovery-only path for Story
   0295 isolated restore. Assess Docker restart policies and test interruption
   behavior; do not broaden into a general lifecycle state machine.

### WP6 — Operator documentation and isolated validation (AC13–AC16)

1. Document signed-manager bootstrap, supported installation scope, preflight,
   one confirmation point, backup destination/recovery identity, downtime,
   status and failure/reconciliation procedures.
2. Keep MCP activation and Phase 09 effective-path, adoption,
   supervisor-observation and reconnection obligations explicitly deferred.
3. Validate with a disposable source/target pair, unique Compose
   project/network/volumes and synthetic data. Use the production compatibility
   verifier and deployment path. Test fixture bytes may be supplied by an
   isolated test resolver, but signatures, artifact digests and compatibility
   checks must not be skipped or replaced with a mock trust result.
4. Do not publish a release or persistent package. If genuine test attestations
   and digest-identical disposable images cannot be used without publication,
   report that runtime validation as blocked; do not weaken production trust to
   force a pass.

## Operator Command Contract

The signed deployment manager exposes:

- `bootstrap-controls ROOT VERIFIED_V2_SOURCE` — separately authorized migration of existing
  Story 0293 v2 management entrypoints to the shared-lock controls. Services
  must be stopped before bootstrap and remain stopped afterward.
- `preflight ROOT TARGET [BACKUP_PATH RECOVERY_IDENTITY]` — read-only identity,
  compatibility, configuration, migration, resource and backup-prerequisite
  report. The optional argument pair enables backup readiness verification.
- `update ROOT TARGET BACKUP_PATH RECOVERY_IDENTITY` — repeats preflight,
  displays source/target identities and planned downtime, then requests one
  explicit confirmation. After confirmation: lock, revalidate, quiesce, verify
  backup, stage and activate target, then verify outcome.
- `reconcile ROOT` — read-only inspection of a nonterminal operation. It never
  resumes, retries, downgrades or restores.

A manager downloaded for a legacy installation must be independently verified
before execution. This is a trust-bootstrap step, not an additional deployment
authorization gate.

## Files to Modify

- `tools/release/release.py`, `tools/release/test_release.py`, release fixtures:
  v3 manifest, compatibility report and attested-subject validation; preserve
  v1/v2 tests.
- `.github/workflows/release.yml` and existing release staging/publication
  helpers: build/attest manager and compatibility evidence; support
  non-publishing test evidence without changing production trust policy.
- `tools/release/build_install_bundle.py`, `tools/release/check_content.py`:
  include and strictly inventory updated standalone controls.
- `tools/standalone/verify_manifest.py`, `bootstrap.sh`: add v3 support for new
  installs; retain historical v2 behavior.
- `tools/standalone/compose.sh`, `compose.yaml`: support immutable release
  selection while preserving installation-owned settings, resources and Story
  0295 recovery mode.
- `tools/standalone/backup.sh`, `recovery.py`, `test_recovery.py`: shared-lock
  integration, nested lock reuse, narrowly scoped transient-record exclusions
  and regression coverage; preserve independent backup/restore behavior.
- `tools/standalone/README.md`: supported update and recovery procedures.

## Files to Create

- `tools/standalone/deploy.py`: preflight, update orchestration, runtime
  observation and read-only reconciliation.
- `tools/standalone/maintenance.py`: canonical lock ownership, inherited-lock
  validation and durable operation-record writes.
- `tools/standalone/deploy.sh`: deployment-manager entry point packaged as a
  separately attested asset.
- `tools/standalone/test_deploy.py`: compatibility, identity, lock,
  operation-record, deployment and failure-injection tests.
- `tools/release/build_deployment_manager.py`: deterministic packaging of the
  separately attested manager.
- `docs/stories/0296-standalone-deployment-management/operational-runbook.md`:
  operator procedure and Phase 09/MCP boundaries.

## Dependencies

- Story 0292 release identity, attestation and immutable artifact mechanisms.
- Story 0293 supported installation layout and Linux/amd64 boundary.
- Story 0295 verified backup/recovery identity and quiescence workflow.
- Host Docker/Compose and GitHub attestation-capable tooling already required by
  the supported standalone flow.
- A source release manifest and provenance retrievable for every declared
  compatibility pair. If unavailable, updates fail closed.
- Disposable runtime resources sufficient for the supported standalone
  topology. No paid infrastructure or dedicated machine is required.
- Implementation order: WP1 → WP2 → WP3 → WP4 → WP5 → WP6.

## Test Plan

| Coverage | Tests and evidence | ACs |
|---|---|---|
| Manifest/compatibility | v1/v2 regression fixtures; v3 exact-pair acceptance; wrong source/target digest, config or schema fingerprint; malformed/duplicate/oversized pairs; missing provenance/evidence; manager asset mismatch; non-circular binding | AC02–03 |
| Identity/preflight | supported vs unknown layout; source manifest lookup and runtime digest matching; `.project`, root, volume and Compose-project mismatch; `DEVLOG_COMPOSE_PROJECT` override; missing secret/config/schema evidence; prove refusal is read-only | AC01, AC04–06 |
| Lock and operation record | independent backup vs deployment contention; one lock owner; nested backup reuses descriptor without deadlock; process-exit lock release; atomic record interruption; identity divergence; stale/nonterminal record blocks writes | AC08–09 |
| Backup/activation | backup verification and identity binding; injected backup failure; no writer between snapshot and target start; independent backup restores its previous service state; target is staged separately and selector activation is explicit | AC07, AC10 |
| Migration/reconciliation | persist boundary before starting any mutating component; interrupt before and after boundary; failed/partial Flyway history; AI Engine store state; post-migration health failure; unknown runtime observations; no blind retry, downgrade or restore | AC05, AC11–12, AC15 |
| Preservation/MCP/docs | disposable Core rows, Keycloak identity, encrypted AI credentials with exact key, workspaces, config, secrets and installation identity survive; no secret values in evidence; Phase 09 obligations remain deferred | AC04, AC13–16 |

Focused checks, followed by isolated runtime validation and applicable normal
repository CI:

```bash
python3 -m unittest discover -s tools/release -p 'test_*.py'
python3 -m unittest discover -s tools/standalone -p 'test_*.py'
python3 -m py_compile tools/release/release.py tools/standalone/verify_manifest.py tools/standalone/deploy.py tools/standalone/maintenance.py
bash -n tools/standalone/*.sh
git diff --check
```

No validation is claimed before implementation. Do not run a release-publication
workflow.

## Risks

- **Legacy verifier cannot read v3:** independently attest and verify the
  deployment-manager asset before execution; do not weaken the installed v2
  verifier.
- **No upgrade pair is presently proven:** support only exact signed evidence;
  otherwise preflight blocks. Test-only evidence cannot become a public
  compatibility claim.
- **Lock ownership crosses Python and shell:** use one shared helper and
  inherited, validated lock descriptor; test every public backup entry point
  and nested path.
- **Backup currently restores the prior service set:** deployment stops writers
  before nested backup; backup observes them stopped and leaves them stopped.
  The deployment owner restores the old set only for a proven pre-migration
  failure.
- **Runtime identity can diverge from `.project`:** validate canonical root,
  `.project`, effective Compose project, volumes and observed containers
  before and after locking; reject unexpected overrides.
- **Several components may mutate persistent schemas:** persist `POSSIBLE`
  before any target service starts; treat uncertain post-boundary state as
  unknown.
- **Disposable attestation/runtime artifacts may be unavailable without
  publication:** use ephemeral test artifacts and exact production verification.
  If digest identity cannot be established, leave that validation blocked
  rather than adding a test bypass.
- **Story 0293 retains its explicit acceptance waiver; Phase 09 MCP evidence
  remains deferred:** do not broaden supported installation claims or report
  MCP adoption/reconnection as passed.

## Validation Checklist

- [ ] All six canonical work packages and AC01–AC16 are covered.
- [ ] v1/v2 manifest verification remains unchanged; v3 is strict and versioned.
- [ ] Compatibility is bounded, exact-pair, artifact/configuration/schema-bound
      and attested.
- [ ] Legacy source identity is verified from official manifests, never
      reconstructed from mutable `.env`.
- [ ] Manager bootstrap is verified before execution.
- [ ] Backup and deployment share one lock owner; nested backup cannot deadlock
      or bypass it.
- [ ] Compose override and installation identity mismatches fail closed.
- [ ] Writers remain stopped from verified backup through target activation.
- [ ] Migration boundary is durable before any target service starts.
- [ ] Interrupted/unknown operations reconcile read-only and cannot auto-resume,
      retry, downgrade or restore.
- [ ] Disposable preservation, negative, concurrency and interruption tests
      pass without publishing releases.
- [ ] Phase 09, historical migration, active-installation changes, ADR status
      changes and unrelated scope remain untouched.

## Recommendation

**Ready for implementation** was the technical recommendation presented to and
approved by the human owner. It did not itself grant authority; the explicit
human authorization is recorded above.
