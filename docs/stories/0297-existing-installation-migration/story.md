# Story 0297 — Existing Installation Migration

## Status and authority

**IN_PROGRESS — implementation authorized by the human owner.**
This is the Phase 09 increment in the ADR-089 Installation & Lifecycle
progression. It concerns migration of the currently observed historical DevLog
installation to a positively identified Story 0293 standalone target. It does
not accept ADR-089 or authorize release publication, backup, migration,
installation changes, client activation, or cutover.

```text
STORY_NUMBER: 0297
PHASE: 09 — Existing Installation Migration
REFERENCE_REVISION: 9171c4efcd608fe98f0bfe073f54ee874d080593
ASSESSMENT_DATE: 2026-12-08
REPOSITORY_ANALYSIS: ACCEPTED_AT_REPORTED_EVIDENCE_LEVELS
STORY_APPROVAL: APPROVED_BY_HUMAN
IMPLEMENTATION_AUTHORIZATION: GRANTED_BY_HUMAN
DEVLOG_BASE_COMMIT: 9171c4efcd608fe98f0bfe073f54ee874d080593
DEVLOG_STORY_UUID: cb1e6e7e-b5a7-410e-9d53-ecb498c7926c
DEVLOG_CONTEXT: FAILED — PROVIDER_INCOMPLETE_RESPONSE; projection STALE and
  truncated; indexed source revision f8b3c3b6d29c567c02d5df19042bbd0bc9bd91cc
DEVLOG_CONTEXT_TASK: d4409cd2-032c-4cdc-9fe5-18ec61b9398c
DEVLOG_STATUS: IN_PROGRESS
DEVLOG_REGISTRATION: COMPLETED
```

The read-only assessment was authorized by the human owner. It did not stop,
restart, reconfigure, or modify any service or installation; did not run
migrations, repository synchronization, provider calls, backup, or recovery;
and checked secret presence and applicable formats without disclosing values.
Any unverified identity, provenance, compatibility, or recovery property
below remains **UNKNOWN**.
The canonical Phase 09 obligations in Story 0294 and the roadmap are preserved;
this Story does not reopen or rewrite completed Story acceptance criteria.

## Objective and scope

Migrate the identified historical DevLog installation to a new, separately
identified Story 0293 standalone installation using one bounded,
operator-invoked migration during an authorized same-host maintenance window.
Preserve authoritative data, human and provider identities, credentials,
configuration choices, workspaces and MCP client choices. Prove the exact
source-to-target compatibility and recovery boundary before cutover.
Preserve the historical containers, data, configuration and recovery inputs
throughout the operation.

This is a one-installation migration, not an update to a supported Story 0293
installation, a general deployment manager, a new orchestration platform, or a
generic migration framework.

## Read-only live installation assessment

The following is observed evidence, not an inference from checked-in development
Compose files:

| Area | Observed state and evidence level |
|---|---|
| Deployment/layout | Docker context `default`; Docker Engine 29.1.3. All five DevLog services were running and Compose-labelled with project name `devlog-ai`, but do **not** share one reproducible Compose root. Backend and AI Engine use `/tmp/opencode/devlog-story-0286-deploy/docker-compose.yml` plus `/home/ludo/.config/devlog-ai/compose/devlog-ai-story0264-deploy-disabled.yml`, `story265-backend-deploy.yml`, `story265-backend-auth-agent-id.yml`, `phase-b-activation.yml`, `deployment-images.yml`, and `/tmp/opencode/devlog-story-0286-target-images.yml`. Frontend uses `/home/ludo/.local/share/opencode/worktree/25d67b/deploy-hotfix-aef835b6/docker-compose.yml`, the shared config overrides, and `/tmp/opencode/devlog-main-4904a20b-images.yml`. PostgreSQL refers to `/tmp/opencode/devlog-ai-story-0227/docker-compose.yml`; Keycloak refers to `/home/ludo/workspace/devlog-ai/docker-compose.yml`. These paths and per-container Compose hashes identify a hybrid, worktree-dependent deployment. No `.project` identity was present at these Compose roots and no single active release manifest was established. **Classification: historical Compose installation; not supported Story 0293 updater input.** |
| Running application artifacts | Backend container `24ffb757aebab9cc172a9cb59aa37f3bd32940a8fcd599c9c826e758387dcfba` and AI Engine container `c61958dd626960f561f36215ab324a1981c3846b388ee2811fe0f0987f9e5f04` use locally tagged `main-38fd8aba1dff5913994e8ac14b04738fbe3097ca` images with local image IDs `sha256:1e36887f305ee8368c103d776c40869e572f8c499c6459f7d4473cb1cc5d98f2` and `sha256:af1f160d985364079060d910cd524f6f402b5466652b97c5dc65ab40f7cfb83e`. Frontend container `f49da9bd28841097e756cbe0da2c7c008fa3f8ec7addea282add0bd50e034abb` uses `main-4904a20b`, local image ID `sha256:7a1d63243941c5ae7ec7c0aa9c988766ddc63e9136cb366be889851a9755c2a4`. These are observed local content identities; release provenance and exact source revisions are **UNKNOWN**. |
| PostgreSQL | Container `b50a62f501c4227508eb2bccf6e6956132a63f847ae2f0ff8e66073a217348c5` (`devlog-postgres`), image reference `pgvector/pgvector:pg17`, local image ID `sha256:8bce63b3aa8181e9c040468016e7df9c82fb9400c40df9e731752bed2965d8ef`, named volume `devlog-ai_devlog-postgres-data` mounted at `/var/lib/postgresql/data`. Read-only SQL observed PostgreSQL 17.12, database `devlog_ai` (about 865 MiB), and Flyway version 105 as the latest successful migration. No separate Keycloak database was present in the database listing. Cluster roles, extension metadata and the complete row-level data inventory remain to be captured by an authorized migration snapshot. |
| AI Engine stores and key | Container `devlog-ai-engine` mounts named volume `devlog-ai_devlog-ai-bindings` at `/data`. Read-only file inventory found `ai-bindings.sqlite3`, `ai-credentials.sqlite3`, and `ai-oauth.sqlite3`; these hold binding/revocation, encrypted provider credentials, and OAuth/session/revocation state respectively. `DEVLOG_CREDENTIAL_ENCRYPTION_KEY` is present and decodes to the expected 32-byte key format; its value was not read or disclosed. The database files were mode 0644 inside the container volume. The host `.env` is mode 0600. No credential rows were read. |
| Workspaces | Backend mounts named volume `devlog-ai_devlog-workspaces` at `/var/lib/devlog-ai/workspaces`. Full contents, local modifications, repository remotes, and ownership have not been enumerated; all are user data until positively classified otherwise. |
| Keycloak | Container `51a8363fee1020e5f540e47be2e172b3d15b24acaac7e15b1dd7fdf0c8a724ab` uses `quay.io/keycloak/keycloak:26.0`, local image ID `sha256:e447933b6a5015646c24a1b927a40202ce07adbadac839e7a1f99c463d68a224`, command `start-dev --import-realm`. It has no persistent data mount. Read-only inspection found `keycloakdb.mv.db` and its trace file under `/opt/keycloak/data` in the container writable layer. The only bind mount is the repository realm import directory at `/opt/keycloak/data/import`, read-only; that JSON is provisioning input, not a backup of live users, credentials, clients, or realm state. Exact supported export/conversion mechanics and current identity contents are **UNKNOWN**. |
| Secrets/configuration | The source `.env` exists with mode 0600. Application secrets are injected into container environments; no values were displayed. The host OpenCode config is mode 0644 and the DevLog MCP launcher is mode 0700; configured secret/token files observed under the OpenCode config directory are mode 0600. Required formats were checked only where necessary and without printing values. Effective precedence, all overrides, and a complete redacted configuration inventory remain to be captured before migration. |
| MCP client and runtime | OpenCode config declares an enabled local `devlog` server through `/home/ludo/.config/opencode/devlog-mcp-start.sh`, with working directory `/home/ludo/workspace/devlog-ai`. Two supervisor instances are currently `RUNNING` under the same OpenCode CLI service parent; each has a live Java child using a JAR whose SHA-256 is `588fc47d5d51e7b6b6a190078ef6ac1ca94bd5f4036ccc5761dbdb989f85ce07`. Their separate instance IDs are `9f5972f40562533456d15882` and `53333bab035b2ce3ed144be3`. Current session DevLog tool calls succeeded, but the individual client/session-to-supervisor association, effective native MCP entry, official JAR release identity, terminal reload event for that artifact, and safe reconnection behavior are **UNKNOWN**. No client or supervisor was changed or reconnected. |
| Resources and backups | Host reports 12 CPUs, about 16 GiB RAM, 61 GiB free disk, about 1.1 GiB currently available memory, and about 3.3 GiB free swap. The Docker daemon is shared with unrelated active containers. Host ports observed were 18080 (Backend), 18081 (AI Engine), 18082 (PostgreSQL), 18083 (Frontend), and 18084 (Keycloak), each bound on IPv4 and IPv6 wildcard addresses. `/home/ludo/backups/devlog-ai` exists, but accessible files were `.dump`, logs and metadata; three files were unreadable to this assessment. Completeness, encryption, installation binding, freshness, and restorability are **UNKNOWN**. `age` was not on the assessed host path. No verified Story 0295 backup set or recovery identity was established. |

This is enough to reject use of the Story 0296 supported-installation updater
against the current source. It is not enough to assert that every historical
data item or configuration override has been found. The implementation must
repeat and complete a redacted read-only inventory immediately before taking
any authorized migration action; new or unclassified source state is included,
not silently discarded.

## Repository evidence and release dependencies

- [ADR-089](../../decisions/ADR-089.md) supplies the lifecycle invariants and
  remains `DRAFT`. Its representative isolated restore requirement can be
  met on the same host, using separate storage and access controls while the
  historical stack is stopped.
- [Stories 0292](../0292-release-engineering-foundation/release-contract.md) and
  [0293](../0293-standalone-distribution-foundation/acceptance-report.md)
  provide official release verification and the standalone distribution.
  At assessment, the published candidates were `v0.4.0-rc.2` (manifest v1)
  and `v0.4.0-rc.3` (manifest v2); `rc.1` was an unpublished draft. Evaluate
  verified `rc.3` first. Its source revision (`5bc916cfbad108a430540127ef903cb89d43ad4b`)
  includes `V106__record_standalone_first_project.sql`. That identifies a
  forward step to check from observed V105; it does not establish that the
  full Flyway history matches, that the step is safe on the existing data, or
  that Keycloak and configuration can be migrated.
- Reuse an existing official release if its verified standalone artifacts
  and focused historical migration evidence cover the actual source. Bind
  that evidence to observed source images, schema/storage and configuration
  fingerprints and the independently verified immutable target identities.
  Keep installation-specific evidence protected; do not fabricate an
  official source release or encode this result as a standalone upgrade pair.
  If the minimum safe path requires changed distributed artifacts or release
  resources, use a separately authorized official campaign for that target:
  reviewed source, required quality checks, immutable artifacts, genuine
  attestations and independent verification under Story 0292 policy. A
  publication decision depends on the migration needs, not Story completion.
- [Story 0295](../0295-data-protection-and-recovery/story.md) supplies the
  authenticated backup and fresh-destination recovery contract. The existing
  standalone backup command does not cover this historical layout. Reuse its
  format, encryption, verification and recovery controls, extending capture
  only for the observed source. [Story 0296](../0296-standalone-deployment-management/acceptance-report.md)
  supplies applicable maintenance locking, interruption recording and runtime
  safeguards. The updater does not accept this source.
- Preserve the Story 0296 obligation to verify genuine v3 target manifest,
  complete deployment-manager package, exact compatibility report and
  corresponding immutable artifacts in the next legitimate applicable release
  campaign. The integration exception does not authorize a trust bypass.
  Collect applicable deferred evidence without manufacturing a standalone pair
  or publishing solely for that obligation. The prior same-schema evidence and
  untested shared Docker daemon restart retain their original limits.

## Work packages and sequential same-host migration

1. **WP1 — Preflight source, release and host.** Revalidate source container
   and image IDs, Compose inputs, configuration precedence, persistent mounts,
   roles/extensions and full Flyway history, SQLite stores, Keycloak storage,
   workspace inventory and required secret metadata. Record drift and resolve
   ambiguity before proceeding. Select the verified official target and
   establish the historical compatibility method, including focused checks
   for unproven transformations. Identify who controls ingress, writers,
   startup and recovery on the shared host. Budget an authorized outage;
   confirm space for the retained source, encrypted backup, restore/target
   data and bounded scratch space, plus memory, swap, ports and network
   isolation after the source stops. Recheck capacity before target startup. Reuse existing host
   resources; a second host, VM or jointly running stacks are unnecessary.
2. **WP2 — Quiesce and verify recovery.** Close user and MCP write entry
   points, drain or safely pause in-flight work, and prevent scheduled, queued
   and out-of-band writers from restarting. Stop source services as needed for
   a consistent capture, with Keycloak stopped cleanly before capturing H2.
   Keep the historical Keycloak container and its writable layer intact:
   stopping is allowed within the maintenance scope; removal or recreation is
   not a migration step. Capture and fully verify one authenticated-encrypted,
   source-bound backup covering PostgreSQL data and migration history,
   required roles/extensions, all three SQLite stores and their exact key,
   workspaces, live H2 state, effective configuration and necessary secrets.
   Preserve the source containers, images, mounts and restart inputs; finish
   stopping remaining source services before starting the target.
3. **WP3 — Restore and migrate to separate storage.** Verify representative
   restore from the backup into fresh, isolated storage on the same host while
   the source is stopped. Use the actual destination for applicable restore
   checks before transforming its data; use narrowly scoped scratch storage
   only when a specific recovery check needs it. Proceed only after the
   verified backup and applicable restore checks pass. Use a fresh Story 0293
   installation identity with separate project, network, volumes and
   configuration. Never mount historical volumes as writable target storage
   or transform H2 or PostgreSQL in place. Validate the full Flyway baseline
   and apply only the supported forward path on the destination. Preserve
   Core records and relationships, engineering history and retrieval data;
   preserve SQLite/bindings, encrypted credentials and their exact key, and
   workspace contents including local changes and unavailable remotes.
   Apply only documented configuration mappings; never regenerate, rotate or
   silently substitute existing credentials.
4. **WP4 — Migrate identity and validate the actual target.** Use a
   documented, version-supported H2-to-PostgreSQL Keycloak path proven on a
   protected copy. Preserve realms, user IDs and credential usability, roles,
   memberships, required clients and client credentials. Verify the migrated
   issuer/subject relationships used by Core and demonstrate that existing
   users can authenticate and reach their authorized projects and resources
   without privilege changes. Bootstrap realm import or copying H2 files into
   PostgreSQL does not meet this requirement. Start only the destination under
   controlled access; use applicable recovery-safe controls to keep providers,
   repository sync, indexing, retrieval backfills and scheduled/retained work
   inert. Validate actual migration results, preserved data and service health
   before reopening normal use.
5. **WP5 — Verify MCP and cut over.** Apply the MCP safeguards below. Under
   explicit cutover authorization, switch only verified entry points to the
   validated target and reopen normal use with the source still stopped.
   Leave an unverified MCP entry disabled or outside the switch; do not
   report it as adopted or treat the outstanding evidence as satisfied.

### Recovery and cutover boundaries

| Boundary | Required evidence and consequence |
|---|---|
| Source quiescence | All authoritative writers are fenced and in-flight work is resolved or safely held. Keep this fence through capture and cutover, including after process interruption. |
| Verified backup | Before target migration or activation, verify the authenticated archive, embedded manifest, member checks, full decryptability, source binding and required restore inputs. Use Story 0295 separate key custody, restrictive permissions and redacted diagnostics. Historic dumps do not qualify without verification. Confirm supported `age` and `age-keygen` executables installed together in a root-managed persistent system path, plus the matching operator-supplied recovery identity, before taking the outage; `age` was not on the assessed host path. Prepare and independently verify the recovery script kit outside the active installation. No persistent plaintext staging. |
| Target migration | Record the migration boundary before the first destination transformation or startup that can migrate data. Record the last proven stage; ambiguous or failed operations block blind retry, automatic rollback and destructive cleanup. Historical storage stays untouched. |
| Controlled validation | Keep public/user writer entry points closed and allow only bounded operator checks against the actual target. The restore and planned migration of source data are distinct from new operational writes. Account for validation side effects; if a check creates authoritative state that must be retained, it crosses the new-write boundary. |
| Operational cutover and first new authoritative write | Reopen writes only on the verified target, under operator authorization, with the historical source still fenced. Before any new authoritative target write, returning to the source may be considered only after confirming the target is fenced and the source’s data, configuration and runtime integrity remain established. After such a write, historical restart is not a safe default: reconcile or recover into a fresh destination with the target’s newer state accounted for. Never reverse Flyway by changing an image, automatically restore in place, or delete historical data as part of completion. |

### MCP adoption and reconnection

Reuse [Story 0294’s runbook](../0294-mcp-distribution-and-lifecycle/operational-runbook.md):
verify and prepare the official JAR without activation. Use an isolated
OpenCode test client on the same host before touching an existing client
entry. Correlate client/session, native effective configuration, installation-owned
artifact and watched paths, actual started process and JAR checksum, successful
`initialize` and `tools/list`, and the intended supervisor’s terminal
loaded-checksum observation. These are separate observations. Do not infer
adoption from a declaration, staging or reload.

Retain the multiple-active-instance refusal unless the intended client can
be safely isolated through normal client controls. With operational
authorization, the operator may reconnect only the positively associated
client after it is stopped or disconnected, and verify the new instance and
checksum. Preserve existing explicit overrides and unrelated clients; never
terminate or forcibly reconnect an active or unassociated session. Any
unavailable identity or observation remains `UNKNOWN`. Application cutover
does not establish MCP adoption or discharge the deferred obligation.

## Acceptance criteria

**AC01 — Source classification and identity.** A redacted, repeatable,
read-only preflight identifies this exact historical Compose source and all
running component/container identities, image content identities, Compose
inputs, ports, mounts, configuration sources and persistent stores. It reports
that this source is not a Story 0293-supported updater input. Missing, changed,
ambiguous or unclassified observations block before mutation.

**AC02 — Official target and historical migration compatibility.** The target
is an official release whose manifest, immutable artifacts and attestations
are verified under Story 0292 policy. Separate historical migration evidence
establishes migration support. The migration record links observed source
identity, configuration and schema/storage versions to the verified target. Identify any
forward changes from V105 and their prerequisites before execution; confirm
the expected Flyway and Keycloak outcomes on the migrated target. No
compatibility is inferred from version order, matching tags, prior same-schema
evidence, image availability or publication. A standalone upgrade declaration
is required only where that contract actually applies.

**AC03 — Complete, verified recovery set.** Before migration, the operator
receives a redacted inventory proving that one installation-bound backup
contains and verifies PostgreSQL cluster metadata/data, AI Engine stores and
their exact encryption key, workspace contents, Keycloak live identity data,
required source configuration, secret material and recovery inputs. Backup
encryption, integrity, decryptability and structure checks reuse Story 0295.
Prove representative recovery in fresh isolated storage before transforming
target data; this can use the actual destination on the same host with the
source stopped. Missing `age`, recovery identity, capacity, permissions,
backup member, identity binding or restore evidence blocks migration and
activation. Record target configuration and its relationship to the backup
without exposing secret values.

**AC04 — Authoritative data and identity preservation.** Tests compare complete
source/target logical inventories and representative record identities for
DevLog Core data and authorization relationships, engineering history and
retrieval data/projections, Flyway state, credential bindings and successful
decryption with the exact key, OAuth/session/revocation state, workspace
paths/content, and Keycloak realms, clients, users, roles and credential
usability. The target uses persistent PostgreSQL-backed Keycloak storage.
Existing user identifiers still map to the right Core principals and permit
access to their existing projects and resources. Historical storage remains
intact and separate. Every intentionally transformed, expirable or excluded
item is listed with evidence and human-approved disposition; otherwise it is
preserved.

**AC05 — Configuration and secret preservation.** A redacted before/after
comparison shows user-owned settings, explicit overrides, provider credential
bytes and key, authorization settings and unrelated client entries preserved.
The target’s required settings are valid under its exact release contract.
Only documented, necessary field mappings are applied; secret values never
appear in output, diagnostics, logs, manifests or test reports. Unresolved or
ambiguous configuration blocks migration.

**AC06 — Sequential same-host execution and no external side effects.** The
historical installation is quiesced and stopped before the controlled target
starts. The target uses separate project/network/volumes and non-colliding
ports; released ports may be reused under the cutover controls. No
simultaneous authoritative writers, AI provider calls, repository
sync/indexing, retrieval backfills, scheduled or retained work, or unrelated
integration activation occurs during validation. Resource and shared-daemon
checks confirm headroom and isolation. No second stack, machine, VM, paid
infrastructure or shared daemon restart is required.

**AC07 — Operator-controlled failure behavior.** One explicit operation
authorization precedes backup/migration execution; a separate operational
cutover authorization is required before switching traffic or user entry
points. Declining execution or failing initial preflight blocks the operation
before mutation. Declining cutover leaves the target closed to normal use.
Interruption or uncertainty after a write records the last proven stage and
blocks blind retry, automatic rollback, in-place restore, or cleanup. The
verified backup and historical state remain available. Historical restart is
considered only before new authoritative target writes and after source
integrity and target fencing are verified. Data restoration uses a fresh
isolated destination under Story 0295 safeguards.

**AC08 — MCP effective configuration and artifact identity.** Using a dedicated
isolated OpenCode test client, record the client version/invocation and effective
server entry, including session association, command, argument/path identity,
installation-owned artifact and watched paths, and overrides without printing
secrets. Observe the actual client-started process and hash its JAR; tie that
hash to the independently verified selected release. Associate the intended
operational client separately before changing it. A declared configuration
path or staged file alone is insufficient.

**AC09 — Successful MCP exchange and supervisor observation.** The isolated
client completes MCP `initialize` and `tools/list` against the intended server.
The intended supervisor instance is independently identified and emits its
terminal successful loaded-artifact observation for the same JAR checksum.
Client adoption, protocol success and supervisor observation are separately
reported. Missing identity, event, checksum match or terminal result remains
`UNKNOWN` and blocks adoption claims.

**AC10 — Safe operator-controlled reconnection.** Reconnect only the positively
identified client after it is confirmed stopped/disconnected and the operator
has authorization for that action. Record new process/instance identity,
successful MCP exchange and actual loaded checksum. Do not terminate, rewrite,
reconnect or affect active/unassociated instances, unrelated clients, or
existing user overrides. Preserve the current multiple-active-instance refusal
unless the operator has safely isolated the intended client through normal
client controls.

**AC11 — Cutover and truthful final state.** After the release, backup,
migration, preservation and health checks pass on the actual target, the
authorized operator may open normal use only on validated entry points. An
MCP entry switches only if its own checks pass; unresolved MCP evidence stays
open and must not be reported as adoption, reconnection or full Story success.
The report distinguishes source, selected release, configured and observed
active components, migration outcome and MCP outcome. Record the write
boundary and retain the source and verified backup.

**AC12 — Minimal failure, compatibility and operator documentation.** Focused
automated and isolated integration checks cover mismatched source fingerprint,
unknown schema/configuration, absent/invalid release proof, forward migration
failure, missing/wrong credential key, Keycloak export/restore failure,
incomplete/corrupt backup, resource shortage, partial transfer, multiple MCP
instances, failed protocol exchange, absent supervisor observation, reconnect
refusal and interrupted cutover. Documentation identifies evidence, unknowns,
operator actions, source/target preservation and recovery boundaries without
claiming a generic compatibility guarantee.

## Validation strategy and reuse

- Add focused tests for the historical-source inventory/descriptor, migration
  adapter, configuration mapping, fail-closed recovery preflight and operation
  record. Reuse existing Story 0292 release-verifier tests, Story 0293 install
  controls, Story 0294 MCP lifecycle checks, Story 0295 authenticated backup and
  isolated restore checks, and Story 0296 maintenance/update controls where
  contracts overlap.
- Validate the actual migrated installation before reopening normal use.
  Reuse applicable prior evidence; use focused disposable tests only for
  unproven mechanisms or material risks, such as the Keycloak storage
  conversion and any unsupported Flyway assumptions. Validate Keycloak against
  the exact source/target versions and primary documentation, including
  representative credential and Core authorization checks. No full parallel
  migration or standalone acceptance campaign is required.
- Use the isolated OpenCode client for the deferred Story 0294 checks, and
  confirm the actual intended entry’s associations and observations before
  operational adoption. Do not retroactively pass Story 0294 AC03/AC04/AC11
  or alter other completed Stories’ evidence levels.
- Report each criterion as verified, partial, failed or `UNKNOWN`, with
  provenance and redacted evidence. Keep focused disposable-test evidence
  separate from authorized operational migration evidence.

## Later authorization scopes

The following are distinct authorizations for operations, not additional
mandatory workflow gates:

1. **Story approval and implementation authorization:** the owner approved the
   Story and authorized implementation on 2026-12-08. This does not authorize
   operational release publication, live backup/migration, MCP reconnection or
   cutover.
2. **Official release publication:** if needed, authorize the smallest
   legitimate campaign for the chosen target and applicable deferred release
   evidence. Story completion is not a prerequisite.
3. **Maintenance, backup and migration execution:** authorize the maintenance
   window and source quiescence, protected data and credential handling,
   backup and restore checks, and migration and controlled validation of the
   separate destination.
4. **Operational cutover and MCP reconnection:** authorize switching verified
   user/client entry points, reopening normal use and any positively identified
   reconnection. This scope excludes unrelated client changes, destructive
   recovery and source deletion.

The Story itself authorizes none of these operations. No authorization is
inferred from Story registration, approval, release availability, successful
tests, or completion of another scope.

## Implementation evidence status

The bounded operator workflow is implemented and the implementation is
**ready for operational review**. This does not complete the Story: AC08–AC11
need authorized operational evidence, and execution needs a published release
that contains the workflow (see "Release requirement" below) plus the human
configuration dispositions listed under AC05 and the Keycloak exclusion
disposition under AC04. The implementation is integrated in `main` at
`53606799` (PR #318). Status is limited to repository,
disposable-test and read-only observation evidence; no live backup, migration,
service restart, MCP change or cutover was performed. DevLog context for the
2026-12-09 continuation also failed (`GROUNDING_MISSING_EVIDENCE`, stale
projection at `d5a12ce5`, task `0f09a9c6-1ea2-41e7-b0fa-3148d3893567`); the
canonical Story, repository and exact-version upstream source were used.

| Criterion | Status | Evidence / remaining blocker |
|---|---|---|
| AC01 | **PARTIAL — implemented** | `inventory` + `preflight` re-verify the source fingerprint (container/image IDs, Compose inputs, declared port bindings, mounts) before authorization, at stop, before target start and at release, and report that the source is not a supported updater input. The fingerprint now uses declared `HostConfig.PortBindings`; it previously used runtime `NetworkSettings.Ports`, which Docker clears on stop, so a running-time inventory could never match the stopped source (test added). `preflight` classifies every container setting by key name. A read-only run against the live source (2026-12-09, names only) reproduced fingerprint `827e4571…a98522`. Remaining: the authorized pre-maintenance run against a prepared target. |
| AC02 | **PARTIAL — release needed** | Before any Flyway, the workflow verifies the restored source's history against checksums read from the digest-verified target Core image's JAR (no operator-supplied SQL), records the forward versions, and after startup verifies all of them applied. The V1–V105 → V106 Testcontainers replay remains representative evidence. `v0.4.0-rc.3` cannot be the target: its bundle has no `maintenance.py`, `recovery.py`, `--prepare-only` path or helper. A new official release containing this Story's code is required. |
| AC03 | **PARTIAL — implemented** | The backup set ID is allocated in the authorization journal and embedded in the archive; the published file is independently re-verified by full decryption before `BACKUP_VERIFIED`. Restore now targets the verified-empty, labelled volumes created by `install --prepare-only`; before this change restore refused those volumes, so the two documented steps could not run in sequence. Restored volumes are re-hashed against their authenticated snapshots. Persistent `/usr/local/bin/age` and `age-keygen` (root-owned, v1.2.1, SHA-256 identical to the Sigsum-verified upstream binaries, installed 2026-12-08 outside this implementation) are accepted by the Story 0295 resolver. Remaining: operational capture/restore and the independently stored recovery kit. |
| AC04 | **PARTIAL — implemented (no longer blocked)** | Keycloak: a fresh disposable 26.0.8 round trip reproduced 57 strict differences in six categories. Each was traced to Keycloak 26.0.8 source and is handled only by the version-bound `keycloak-26.0.8-default-materialization-v1` profile; every other difference, including explicit or extended post-logout allow-lists, still fails closed, and user inventories are compared strictly. With the profile the synthetic export matched. Data: with only target PostgreSQL running, a read-only per-table row count and order-independent content digest is recorded; after startup every pre-existing table must be identical, only the empty V106 table may be added, and AI stores must decrypt with the exact key. Prior synthetic authorization-code/subject/Core checks stand. Remaining: operational inventories, and the operator sign-in plus project-access check on the real target. Events, sessions, in-progress flows, revoked tokens and single-use action-token markers are not exported by Keycloak (H2 kept in backup). Revocation safety is enforced by a journaled start deadline. Before any target start, every imported realm key, `master` included, is disabled and replaced by a generated key. A key-specific post-import check is journaled (`keycloakKeyReplacementSha256`), so no historical access, refresh, offline or action token verifies on the target. Validated on the exact 26.0.8 image. The human disposition record D-KEYCLOAK in `dispositions.md` awaits acceptance. |
| AC05 | **PARTIAL — human decision required** | Every historical setting is classified: exact secret/setting mapping, equal to the target contract, replaced by target topology, image default, or blocked. A difference from a target-fixed value, or an unsupported setting, needs a source-bound, key-name-only human disposition (`EXCLUDE_TARGET_DEFAULT`). Identity- and data-critical settings cannot be waived. The first live classification found 90 settings the `rc.3`-era standalone configuration could not express; it became 89 once `SPRING_PROFILES_ACTIVE` matched the target-fixed value. The release change integrated by PR #318 (`main` `53606799`) expresses the provider, ChatGPT OAuth, retrieval/ADR, MCP actor, repository-context and timeout settings as optional `.env` keys (`${KEY:-default}` in `compose.yaml`, `config.example` unchanged to keep the upgrade configuration digest) and provider API keys as optional `secrets/` files read only by `compose.sh` (ambient values ignored; recovery-safe mode forces providers and credentials off). It also fixes the ChatGPT OAuth store at `/data/ai-oauth.sqlite3` inside the restored volume (the target default was a non-persistent relative path). Re-classified read-only against the live source (2026-12-09, names only): `CONFIGURATION_RECONCILED` with 36 settings now mapped exactly and 53 remaining key-name dispositions. Post-integration review (2026-12-09, read-only, values compared in memory): all 53 are equal in effect to the target. 46 equal the effective target defaults. 7 lie outside the target Compose contract: Spring legacy relaxed binding (`DEVLOG_EVALUATION_LIVE_BOOTSTRAP_ENABLED`, `DEVLOG_REPOSITORY_OBSERVATION_ENABLED`, `LOGGING_LEVEL_ORG_SPRINGFRAMEWORK_TRANSACTION`), AI Engine (`AI_TRACE_LEVEL`, `LOG_LEVEL`), JVM (`JAVA_TOOL_OPTIONS`, whose four `-D` properties equal the target defaults), and `DEVLOG_MCP_HUMAN_CONFIRMATION_SECRET`, which no Core property consumes and which equals the exactly mapped service-auth secret that the MCP signer uses as fallback. The earlier label "not read by the target Core" was inaccurate for six of the seven. The 53 dispositions still need human acceptance (record D-CONFIG in `dispositions.md`). |
| AC06 | **PARTIAL — implemented** | The source is stopped by authorized container ID before capture, and re-verified stopped with no other container using its data before restore, target start, validation and release. Target startup is refused below 2 GiB available memory. Only PostgreSQL, Keycloak, AI Engine and Core start, in recovery-safe mode; validation refuses a running frontend or a Core without recovery-safe mode. Separate project/network/volumes come from preparation. Remaining: operational capacity and port observations. |
| AC07 | **PARTIAL — implemented** | The explicit authorization statement binds source, target, release and the reviewed preflight digest; a missing or mismatched statement or a failed preflight creates no journal. Each step requires its predecessor stage. Failures before any target write close the operation as `FAILED_PRE_MUTATION` after re-proving empty target storage; later failures leave `INTERRUPTED`/`UNKNOWN` with no retry, rollback, in-place restore or cleanup. Cutover needs its own statement; `release-target` records the new-write boundary before the guards allow normal use. The helper never starts the frontend, switches entry points or reconnects MCP. Remaining: operational execution. |
| AC08–AC10 | **UNKNOWN** | No isolated OpenCode client, effective client/session association, official JAR observation, supervisor event or reconnection evidence. Story 0294 tooling and operational authorization are required. |
| AC11 | **UNKNOWN** | No actual migration, target validation or cutover. |
| AC12 | **PARTIAL** | 130 standalone tests (38 historical helper/Keycloak/journal/configuration-mapping, 40 workflow-boundary, Keycloak token-safety, key-replacement and `compose.sh` wrapper tests, and the bootstrap, deploy, maintenance and recovery suites; the workflow tests cover authorization refusal, preflight drift, configuration conflicts and dispositions, prepared-storage tampering, source identity change, foreign backup set, logical data change, unexpected or non-empty new table, unhealthy/frontend/non-safe-mode target, Flyway image checksums, pre-mutation closure, interrupted later stage, cutover refusal, token-safety deadline derivation, lifespan overrides, ambiguous evidence, start refusal before the deadline and resumption after it, journal persistence across interruption, deliverable action tokens) and 54 release tests (29 release-contract) pass. Covered here: mismatched source fingerprint, unknown configuration, forward-migration verification, Keycloak mismatch, corrupt backup, resource shortage, partial transfer, interrupted operation, cutover refusal. MCP multiple-instance, protocol, supervisor and reconnect cases belong to the Story 0294 tooling and stay unverified for this installation. |

### Release requirement

Exactly one legitimate official release campaign, under separate publication
authorization, from a reviewed revision containing Stories 0295–0297:

- install bundle with the Story 0297 `bootstrap.sh` (`install --prepare-only`),
  `maintenance.py` (historical journal guards) and `recovery.py` (persistent
  `age` policy);
- deployment-manager package with `historical_migration.py` beside its
  `recovery.py` (already listed in `tools/release/build_deployment_manager.py`);
- Story 0292 provenance: immutable digest-pinned artifacts, genuine
  attestations, independent verification;
- the Story 0296 deferred obligation (genuine v3 manifest, complete manager
  package and compatibility report) satisfied by the same campaign, without a
  manufactured historical upgrade pair;
- Keycloak 26.0.8 retained (the semantic profile is bound to it), and the
  V106-only forward path re-established by the workflow against the new Core
  image.

- the optional provider, ChatGPT OAuth, retrieval/ADR, MCP actor,
  repository-context and timeout settings and the optional provider secret
  files integrated by PR #318 (see AC05 and `tools/standalone/README.md`),
  with `config.example` and the secret contract unchanged so the supported
  upgrade digests stay equal.

Settings outside the target Compose contract and settings equal to the
target default remain explicit human dispositions (53, all equal in effect;
see AC05).

## Material risks and unresolved constraints

- Keycloak realm-configuration differences from the CLI round trip are
  resolved only for the six exact-version default categories documented in
  `tools/standalone/README.md`. A different Keycloak version or any other
  difference blocks. Broader identity, event/session/workflow/revocation
  preservation is limited by Keycloak's CLI export; the historical H2 state
  stays in the backup and the container is preserved.
- Full source Flyway history compatibility with `rc.3` or another selected
  target, representative V106 execution, required configuration mappings,
  credential recoverability and the complete historical backup remain
  unverified. These are execution
  prerequisites, not waived acceptance criteria.
- A root-owned `age`/`age-keygen` v1.2.1 pair is now present in
  `/usr/local/bin`, byte-identical to the Sigsum-verified upstream binaries;
  its installation was not performed by this implementation. The operator
  still has to prepare and independently verify the recovery kit and keep the
  recovery identity in separate custody.
- Superseded 2026-12-09: the live source initially carried 90 settings with
  no target representation. After PR #318, 36 are mapped exactly and the 53
  remaining dispositions are equal in effect to the target (AC05). They still
  need explicit human acceptance.
- Keycloak exclusions (AC04) need a human-approved disposition. Online and
  offline sessions are persisted by Keycloak 26.0.8 but not exported, so every
  browser and MCP client must re-authenticate. Persisted revoked access-token
  IDs (`REVOKED_TOKEN`) are not exported either. Realm signing keys are, so a
  token revoked at the source and not yet expired would again pass Keycloak's
  own checks until its expiry. Core validates JWTs locally and never consulted
  that list. **Safeguard implemented (pre-`rc.4` security correction):** the
  conversion reads `MAX(REVOKED_TOKEN.EXPIRE)` offline. Keycloak writes each
  expiry as at least the token's `exp + 1`, so this bound does not depend on
  past settings. The conversion then journals the deadline
  `max(revoked expiry, sourceStoppedAt) + 60 s`. `start-target` and the
  Compose guard refuse token-serving start before it, and the journal stays
  resumable. Consumed single-use action-token markers are also lost, and
  admins can choose any per-request lifespan, so conversion fails closed when
  any realm can deliver action tokens by e-mail (SMTP configured). The
  alternative is a separately authorized key rotation. Records awaiting
  acceptance: `dispositions.md`. **Superseding correction (authorized 2026-12-09):**
  the conversion also disables every imported realm key provider and adds
  generated replacements before the first target start. This removes both
  unknown historical assumptions (SMTP use, revoked-token persistence). It
  needs a release after `v0.4.0-rc.4`; see `maintenance-procedure.md`.
- Capacity is a point-in-time observation on a shared daemon. If the sequential
  plan cannot meet capacity or isolation after the source stops, identify the
  exact constraint and propose the smallest safe alternative before
  proceeding. No parallel infrastructure is presumed.
- Effective MCP session associations and safe reconnection remain `UNKNOWN`.
  A shared watched path or unresolved supervisor association blocks the
  affected client change.

## Non-blocking improvements for future consolidation

- Improve reusable diagnostics for Compose configuration ownership and
  OpenCode client/session-to-supervisor association beyond this installation.
- Add durable, externally managed recovery-key and backup-custody checks to
  routine operational diagnostics.

The migrated installation must already be independent of development worktrees
and temporary paths, with only the required endpoints exposed. Fix material
architecture, security and data-protection defects that prevent safe migration
or normal use in this scope. Installation & Lifecycle is an enabling
initiative; Agent Response Quality remains the next primary product priority.
Broader architectural, technical and governance audits follow both initiatives.

## Phase 09 reconciliation — 2026-12-24

The human accepted Claude Desktop as the reference client for the personal
operational scope. This section compares the criteria with evidence already
collected. It runs no new check, accepts no criterion and does not complete the
Story, which remains `IN_PROGRESS`.

| Criteria | Evidence already collected | Position |
|---|---|---|
| AC01, AC02, AC05, AC06, AC07, AC11 | Migration operation `26fa1aefc936401096c44452cfd60c96` ended `SUCCEEDED / CUTOVER_COMPLETE`. The configuration and Keycloak dispositions were accepted on 2026-12-12. | Evidence exists. Formal acceptance is still to be recorded. |
| AC03 | Backup and restore were part of the completed migration. | **Not established.** Independent storage of the recovery kit is unconfirmed, and no backup of the permanent installation has been restored. |
| AC04 | The owner identity gap was accepted on 2026-12-11 and repaired additively for `devlog-ai`. | **Open.** Ten other projects still refuse that login. |
| AC08, AC09, AC10 | Claude Desktop is accepted as the reference client for personal use. | **Not met as written.** AC08 and AC09 require an isolated OpenCode client, and OpenCode is unverified. |
| AC12 | None for the OpenCode and MCP failure cases. | **Unverified.** |

The upgrade between two official Stable releases carried over from Story 0296
is also not established. Personal readiness does not amount to global
Operational Acceptance, which remains suspended.
