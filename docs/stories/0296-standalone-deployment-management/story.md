# Story 0296 — Standalone Deployment Management

## Status and authority

**COMPLETED — human accepted with the bounded official-v3-provenance exception
recorded in the acceptance report.** Canonical DevLog lifecycle transitioned to
`COMPLETED` at integrated revision
`f8b3c3b6d29c567c02d5df19042bbd0bc9bd91cc` after protected PR #316 integration.
All AC01–AC16 evidence levels and partial criteria remain as reported; this
closure does not claim genuine official v3 provenance, schema-changing upgrade
compatibility, or shared Docker daemon restart validation.

This is the proposed Phase 08 increment in the ADR-089 Installation & Lifecycle
progression. It covers operator-invoked updates of supported standalone
installations created through Story 0293. It does not accept ADR-089, authorize
an active-installation change, authorize a release publication, or include the
Phase 09 migration of the historical DevLog installation.

```text
STORY_NUMBER: 0296
PHASE: 08 — Deployment Management
REFERENCE_REVISION: 3212a073a608eb0c598d441862fee9dab9f00777
APPROVED_BASELINE: 83aeddcbf20d2f1f9b8e1c5a27abe0bc685bf0d8
REPOSITORY_ANALYSIS: APPROVED_BY_HUMAN
IMPLEMENTATION_PLAN: APPROVED_BY_HUMAN
DEVLOG_CONTEXT: RETRIEVED — stale/partially fresh, truncated; ADR-089 and Phase 09 context not established
DEVLOG_STORY_UUID: 6655553c-0bb6-4edb-afd0-50187e621829
DEVLOG_BASE_COMMIT: 83aeddcbf20d2f1f9b8e1c5a27abe0bc685bf0d8
DEVLOG_STATUS: COMPLETED
DEVLOG_CONTEXT_TASK: 1e49c611-f10c-421f-8dbc-ce7f856cd0ae
IMPLEMENTATION_AUTHORIZATION: GRANTED_BY_HUMAN
INTEGRATED_REVISION: f8b3c3b6d29c567c02d5df19042bbd0bc9bd91cc
INTEGRATION_PR: 316
```

The accepted evidence levels and bounded acceptance exception are recorded in
the [acceptance report](acceptance-report.md). The exception permits integration
and closure only; it does not bypass production trust verification. Phase 09
effective-path, MCP adoption, supervisor-observation, safe reconnection, and
historical installation migration remain deferred, separately authorized work.

## Objective and repository evidence

Provide one bounded, operator-invoked workflow for updating a supported
standalone installation from its identified current release to a different
verified release whose compatibility with that exact installation is
established. Preserve configuration, secrets, installation identity, and
authoritative data; report the selected, installed, and actually active release
separately. Never treat a successful download, container start, or image
replacement as proof that the deployment or its database migration succeeded.

The current repository establishes these foundations and gaps:

- [ADR-089](../../decisions/ADR-089.md) keeps release, installation, runtime,
  configuration, and data/recovery lifecycles distinct. It calls for explicit
  installation operations, durable separately managed releases and redacted
  operation records, truthful observation, and incremental management rather
  than a full lifecycle state machine, administration service, or CLI.
- [Story 0292](../0292-release-engineering-foundation/story.md) and
  `tools/release/release.py` provide strict release identity and provenance
  verification. The current manifest identifies source-pinned configuration
  and migration references, but its tested compatibility claim is
  `same-release-components-on-fresh-test-database`; it does not establish an
  upgrade path from one release/schema/configuration to another.
- [Story 0293](../0293-standalone-distribution-foundation/story.md) provides
  the supported Linux/amd64 fresh-install foundation: a verified standalone
  bundle, installation-local `.project`, `.env` and secret files, Compose
  inputs, and a basic status command. Its bootstrap installs fresh; it is not
  an update manager. Its acceptance report preserves the explicit waiver and
  unverified criteria; this Story does not reopen or upgrade that evidence.
- [Story 0294](../0294-mcp-distribution-and-lifecycle/story.md) and
  `tools/devlog_mcp/deploy.py` provide verified MCP artifact preparation,
  guarded explicit deployment, atomic replacement, and supervisor diagnostics.
  Effective client path, adoption, observation and reconnection remain
  unknown/partial and deferred to Phase 09.
- [Story 0295](../0295-data-protection-and-recovery/story.md) provides the
  operator-invoked, integrity-verified backup and fresh-destination isolated
  recovery workflow. It does not provide in-place restore, automatic rollback,
  or a deployment transaction.

## Scope

The supported subject is a single, healthy standalone installation whose
identity and files can be positively recognized as created by the supported
Story 0293 flow. Unknown, incomplete, or historical layouts fail closed and
remain Phase 09 work.

The workflow must:

1. Identify the installation, current verified release, configured release,
   and observed active component identities without printing secret values.
2. Select and verify one official target release using the existing release
   trust and artifact-verification mechanisms. Do not duplicate or weaken
   provenance verification.
3. Assess compatibility for the exact current-to-target pair, including
   component/platform identity, database schema and migration path,
   configuration contract, and secret names/formats/availability. Compatibility
   must be supported by versioned, source-pinned release evidence. Extend the
   strict release-manifest contract by the smallest necessary versioned
   addition; preserve historical v1/v2 verification. Do not infer upgrade
   compatibility from semantic version ordering, matching component names, or
   fresh-database tests.
4. Perform a read-only preflight before requesting operator authorization.
   Refuse when current/active identity, health, compatibility, required
   configuration or secrets, migration state, disk/runtime prerequisites, or
   backup readiness is missing, mismatched, or unknown.
5. After one explicit operator authorization for the operation, create and
   verify a Story 0295 backup set before changing the active release or starting
   a database migration. Bind the backup report to the installation and current
   release identity. If backup creation or verification fails, do not deploy.
6. Stage the target as an immutable, separately identified release, preserving
   installation-owned configuration, secrets, identity, and data. Activate it
   only through an explicit operator-invoked operation; release publication or
   availability alone has no effect.
7. Serialize maintenance operations for this installation, including
   deployment and backup, with a per-installation advisory OS file lock held
   for the operation (using the existing Linux/Python runtime). Process exit
   releases the lock. Keep only a minimal durable operation record sufficient
   to identify the operation, source/target release, completed stage, migration
   boundary, and terminal or interrupted outcome. This is not a general
   lifecycle state machine.
8. Verify post-deployment service health, observed component/image identities,
   release version, and database migration history before reporting success.
   Keep selected, staged/installed, configured, and actually active identities
   distinct; partial or unobservable state is never aggregate success.
9. Provide actionable, redacted failure and interruption diagnostics and
   operator recovery guidance. Do not retry uncertain migrations or imply that
   changing application images restores data.

### Database and recovery behavior

- Treat Flyway migrations as potentially irreversible. A target may be used
  only when its verified compatibility evidence covers the exact current
  release/configuration and database migration state.
- Before database migration begins, a failure must leave the active release and
  authoritative data unchanged. A non-destructive return to the prior
  application release is permitted only while evidence proves no migration was
  attempted and the prior identity is intact.
- If migration has started and fails, or its outcome is uncertain, stop rather
  than automatically restarting an incompatible application version. Preserve
  the data and verified backup; report the observed/unknown schema state and
  require operator reconciliation.
- After migration succeeds but deployment or health verification fails, do not
  automatically downgrade application images or restore data. An older image
  may be used only when explicit compatibility evidence proves it supports the
  observed schema and an operator authorizes that action.
- Recovery guidance must point to Story 0295's verified backup and
  fresh-destination isolated restore procedure. It must not turn that procedure
  into in-place destructive restoration or automatic cutover. No automatic
  restore or destructive rollback is in scope.
- An interrupted operation releases its process lock, but its nonterminal
  operation record blocks another deployment from proceeding automatically.
  The next invocation performs read-only reconciliation only; if migration,
  active release, or data state cannot be established, report `UNKNOWN` and
  provide the recovery procedure rather than resuming or rolling back blindly.

### MCP boundary

Reuse Story 0294's verified MCP artifact preparation and read-only identity
diagnostics where relevant. Do not bypass its explicit activation safeguards,
rewrite client configuration, terminate active sessions, or claim client
adoption from artifact installation or supervisor reload. Keep all deferred
Phase 09 effective-path, compatibility, client-adoption,
supervisor-observation, and reconnection obligations open and independently
reported. An unknown MCP observation must remain `UNKNOWN`; it must not be
promoted into a successful deployment claim.

## Non-goals

- Migration, cutover, or replacement of the historical DevLog installation;
  that remains Phase 09.
- Any modification of an active installation as part of this Story's
  implementation or validation. Validation uses disposable installations only.
- General-purpose deployment framework, full persistent lifecycle state
  machine, administration service, new orchestration platform, or
  multi-installation manager.
- Automatic updates, unattended deployment, automatic destructive rollback,
  in-place restore, or automatic data recovery/cutover.
- Cloud infrastructure, paid services, release publication, or a requirement
  for another dedicated machine.
- Reimplementation of release/provenance verification, Compose management,
  MCP supervision, backup, or recovery mechanisms already provided by Stories
  0292–0295.
- Completion, waiver, or rewriting of any deferred Phase 09 MCP evidence.
- Changes to ADR-089 status, product response-quality priority, provider
  configuration, or unrelated code/documentation.

## Work packages

1. **Upgrade compatibility contract** — add the smallest strict, versioned
   target-release declaration of compatible source release identity, database
   migration state, configuration contract, and secret requirements. Preserve
   historical manifest verification; reject absent, malformed, or untested
   upgrade claims.
2. **Installation identity and preflight** — identify supported installations
   and actual active state; compare installed/current/selected identities;
   verify exact source-target, configuration, secret, schema and runtime
   compatibility; provide read-only redacted diagnostics.
3. **Serialized operator operation** — implement a per-installation maintenance
   lock and minimal durable operation record. Ensure backup and deployment
   cannot race or operate on a different installation identity. Stale or
   contradictory records block automatic progress.
4. **Verified backup and explicit activation** — invoke and verify the existing
   Story 0295 backup flow after operator authorization; stage the verified
   target separately; deploy exact pinned artifacts through existing
   installation/Compose mechanisms without replacing user-owned configuration
   or secrets.
5. **Migration, verification and failure handling** — expose migration boundary
   and result; verify service readiness, component identity, release version
   and schema; implement fail-closed behavior before, during and after
   migration, including interruption reconciliation and explicit recovery
   guidance.
6. **Operator procedure and isolated validation** — document prerequisites,
   compatibility meanings, authorization, backup, downtime, status, failure
   states, safe recovery, and MCP/Phase 09 boundaries; validate with disposable
   supported standalone installations.

## Acceptance criteria

| ID | Criterion |
|---|---|
| AC01 — Supported installation identity | The operation accepts only a positively identified Story 0293-supported standalone installation. Installation identity, current release, configured release, and observed active component identities are separately reported. Historical, incomplete, mismatched, or unknown layouts fail closed without modifying them. |
| AC02 — Verified target release | The selected target is verified by the existing official release/provenance and artifact checks before it is staged or activated. Missing, invalid, mixed, or digest-mismatched assets fail closed; no duplicate or weaker verification path is introduced. |
| AC03 — Exact upgrade compatibility | A strict, source-pinned, versioned target-release contract declares the exact compatible source release identity and tested configuration/database migration scope. The verifier rejects absent, unknown, malformed, or unsupported compatibility data. No version-ordering inference or broad compatibility claim is made. Historical manifest v1/v2 behavior remains intact. |
| AC04 — Configuration and secret preservation | Preflight checks configuration-contract compatibility and required secret presence/format/permissions without exposing values. User configuration, secret bytes, credentials and installation identity remain unchanged. If a target requires a transformation or new secret, preflight blocks and documents the operator action; it does not transform, regenerate, rotate, or silently substitute values. |
| AC05 — Database migration safety | Preflight reads and validates the current database migration history against the declared source/target compatibility. Unknown, partially applied, or unsupported migration state blocks deployment. Migration outcome is reported separately from application health; no migration is claimed reversible without evidence. |
| AC06 — Read-only preflight and operator authorization | Release, installation, runtime, configuration, secret, database, resource, backup and maintenance-lock checks complete before any release activation or migration. A single explicit operator authorization is required before backup/deployment begins. Refusal or preflight failure leaves the active release and authoritative data unchanged. |
| AC07 — Verified pre-deployment backup | Before active-release change or migration, the existing Story 0295 workflow creates and fully verifies a backup bound to the same installation and current release. Backup failure, identity mismatch, missing recovery prerequisites, or failed verification blocks deployment. No backup mechanism is duplicated. |
| AC08 — Concurrency control | Concurrent backup/deployment maintenance for one installation cannot overlap in a way that permits competing writers or stopping services unexpectedly. A local per-installation lock has one clear owner and releases on process exit. Concurrent attempts fail or wait according to a documented bounded policy and report the owning operation without leaking secrets. |
| AC09 — Minimal interruption record | Each operation records only its identity, source/target releases, last proven stage, migration boundary/outcome, and terminal/interrupted status using durable redacted storage. A process-held advisory OS file lock prevents concurrent operations and releases on process exit; a nonterminal record is reconciled read-only. Uncertain state blocks automatic retry, resume, activation, or rollback. No general lifecycle state machine is introduced. |
| AC10 — Controlled deployment | The target is staged separately and activated only by the authorized operator operation using the exact verified component identities and existing Compose controls. Configuration, secrets, data and installation identity remain separate from immutable release artifacts. Publication, download, or staging alone does not activate a release. |
| AC11 — Truthful post-deployment status | Success requires healthy required services, observed target component identities, the expected release version, and a validated migration result. Selected, staged/installed, configured and active release identities are separately exposed. Partial, stale, unavailable, or unknown observations cannot produce success. Diagnostics are actionable and secret-redacted. |
| AC12 — Failure and recovery boundaries | Failures before migration preserve the active release and data. Failures during/after migration stop unsafe automatic image rollback, report schema and operation uncertainty, preserve the verified backup, and provide operator recovery guidance using Story 0295's fresh-destination restore. No automatic destructive restoration, in-place restore, or cross-schema rollback occurs. |
| AC13 — MCP safeguards retained | MCP artifacts and status use Story 0294 mechanisms where applicable. Client configuration is not rewritten, active sessions are not interrupted, and MCP activation does not bypass existing guards. Phase 09 effective-path, adoption, supervisor-observation, and reconnection evidence remains explicitly deferred and is never reported as passed. |
| AC14 — Isolated upgrade and preservation evidence | A disposable supported standalone installation is upgraded between a representative compatible source/target pair. Tests prove preservation of synthetic authoritative Core data, Keycloak identity, AI Engine encrypted credential state with its exact key, workspaces, configuration, secrets, and installation identity. No active or historical installation is accessed or modified. |
| AC15 — Negative and interruption validation | Focused tests cover incompatible release/configuration/secret/schema rejection, failed backup, lock contention, interruption before migration, interruption during migration, post-migration health failure, stale operation records, and unknown runtime/migration observations. No case emits false success, blindly retries migration, or triggers destructive recovery. |
| AC16 — Operator documentation | Documentation explains supported installation scope, release compatibility evidence, preflight, the single authorization point, backup and downtime, operation status, failure/interruption behavior, application-image versus data recovery, secret redaction, and the unchanged Phase 09 MCP obligations. |

## Validation strategy

Use disposable supported standalone installations with unique Compose project
identities, networks, volumes, paths and synthetic identities/data. Bound
resource use and refuse to run if isolation from existing installations cannot
be established. Do not require paid infrastructure or another dedicated
machine.

1. Validate strict compatibility-contract positives and negatives, including
   exact source/target release identities, database migration states,
   configuration contracts, secret requirements, malformed data, and
   unsupported historical manifests. Confirm existing release attestation
   verification remains the only trust path.
2. Create one disposable installation using the supported standalone flow and
   two test release fixtures representing an explicitly compatible pair.
   Exercise the operator-invoked upgrade using immutable digests and the
   production compatibility verifier. Test fixtures must not be represented as
   published or generally supported release pairs.
3. Seed synthetic Core records, Keycloak identity, AI Engine credential data
   encrypted by the installation's exact key, workspace contents, configuration
   and secret files. Compare identities and protected content before and after
   successful upgrade; never print or persist secret values in evidence.
4. Prove incompatibility is rejected during read-only preflight without
   stopping services, changing the active selector, altering data/configuration,
   or claiming a backup/deployment occurred.
5. Verify the Story 0295 backup and full verification path is reused before
   activation; inject a backup failure and prove target activation/migration is
   not attempted.
6. Run two overlapping deployment/maintenance attempts. Prove one lock owner,
   deterministic refusal/bounded wait for the other, redacted diagnostics, and
   no overlapping service writer/backup activity.
7. Inject failures and process interruption before activation, after activation
   but before migration, during migration, and after migration but before final
   health verification. Verify operation records, process-lock release,
   truthful active/schema state, refusal to blindly resume or downgrade, and
   explicit Story 0295 recovery guidance.
8. Confirm all disposable services and volumes are uniquely named and isolated;
   no real provider calls, external generation/embedding, repository
   synchronization, release publication, active-installation writes, or
   historical-installation migration occur.

The implementation must record exact release identities and evidence for the
compatible test pair. If no real supported release pair is available, the
disposable test pair validates the mechanism only; it does not establish a
public compatibility claim or authorize publication.

## Risks and dependencies

- **Compatibility evidence is currently insufficient for upgrades.** Current
  release manifests claim same-release components on a fresh test database.
  Until a target release contains verified exact-pair upgrade evidence, the
  correct result is `INCOMPATIBLE_OR_UNKNOWN` and no deployment.
- **Database migration may be irreversible or partially applied.** The
  operation must distinguish application rollback from data recovery and leave
  uncertain post-migration state for operator reconciliation.
- **Story 0295 backup requires a maintenance/quiescence window and separately
  custodied recovery identity.** Failure to obtain and verify a recovery set is
  a hard deployment block.
- **Secrets/configuration may be only partially machine-inspectable.** Compare
  metadata and required formats without exposing values; treat inability to
  prove compatibility as unknown.
- **Story 0293 acceptance preserves a human waiver and unverified criteria.**
  This proposal is limited to the supported distribution flow and does not
  retroactively certify those criteria.
- **MCP effective-path/adoption observations remain deferred.** The deployment
  report must retain the boundary between the DevLog standalone release and
  separately managed MCP client activation.
- **Availability and downtime objectives are not currently specified.** The
  proposal assumes a bounded operator-visible maintenance window and makes no
  zero-downtime claim.

## Remaining human decisions

No additional product-direction decision is required to review this bounded
proposal. Reviewers should confirm the proposed strict target-release
compatibility declaration and its exact-pair semantics. The detailed manifest
field shape, operation-record format, and command interface belong in
implementation planning after this Story is approved; no implementation or
release is authorized by this proposal.

The Story does not accept ADR-089. Installation & Lifecycle remains an enabling
initiative; improving DevLog response quality remains the primary product
priority.
