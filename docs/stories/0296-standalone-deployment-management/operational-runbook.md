# Story 0296 — Standalone Update Runbook

## Scope and trust bootstrap

This procedure applies only to positively identified Story 0293 standalone
installations on Linux/amd64. It does not update the historical DevLog
installation, publish releases, transform configuration/secrets, or complete
the deferred Phase 09 MCP work.

The deployment manager is a separate release asset. **Do not execute or extract
its code before verifying the complete package.** For a legacy v2 installation,
use host-installed `curl`, `jq`, `sha256sum`, `tar`, and GitHub CLI:

1. Download the official `release-manifest.json` and the manifest-declared
   `deploymentManager.asset` from the exact official release.
2. Verify the manifest attestation first, using the existing release policy:
   repository `Hopeful117/devlog-ai`, signer workflow
   `Hopeful117/devlog-ai/.github/workflows/release.yml`, signer digest and
   source digest equal to the manifest's `workflow.sha`, source ref
   `refs/heads/main`, no self-hosted runners, and predicate
   `https://github.com/Hopeful117/devlog-ai/attestations/release-build/v1`.
   Inspect the verified statement's source, workflow, predicate and exact
   `release-manifest.json` subject.
3. Compare the manager package SHA-256 with
   `artifacts.deploymentManager.sha256`. Retrieve its attestation bundle from
   the GitHub attestations API for that digest, verify the package offline with
   the same policy and `--signer-digest <workflow.sha>`, then inspect the
   statement to confirm the exact package subject and release predicate.
4. Only after both verifications succeed, extract the package to a new private
   temporary directory and inspect its contents. Do not copy extracted files
   into an installation or execute them before verification.

A v1/v2 installed verifier is not upgraded to trust schema v3. Do not use
mutable `.env` values to infer trusted source identity. The manager resolves a
candidate source only from the target's signed exact-pair declarations and
checks the configured and observed runtime identities against that verified
source manifest.

`bootstrap-controls` is a legacy migration only: it applies to Story 0293
installations that predate the shared maintenance lock and therefore accepts
only an official schema-v2 source. Installations already on schema-v3 controls
do not run it.

Existing Story 0293 installations predate the shared maintenance lock. Before
an update, obtain the exact official source's v2 `release-manifest.json` and
standalone bundle in a separate directory. The manager verifies the manifest
attestation and checks the bundle and its inventory against the signed digest.
Use the installation's existing `compose.sh stop` command to stop all services.
Reserve this maintenance window for bootstrap: close other operator sessions
that can run the legacy controls and finish any backup or recovery first.
The older controls do not yet participate in the lock. Run:

```sh
bash /path/to/verified-manager/tools/standalone/deploy.sh \
  bootstrap-controls /path/to/installation /path/to/official-v2-source
```

The command checks the official layout, all five stopped containers, pinned
image identities, and Compose ownership of the data volumes. Confirm the
control-only change when prompted. It installs the lock-aware Compose,
backup, recovery and maintenance controls and leaves services stopped. If
interrupted, keep services stopped and rerun the same verified manager
bootstrap after checking for legacy processes. Once complete, manually start
the original release through the new `compose.sh`; update preflight requires
that release to be healthy. Use the installed `compose.sh` and `backup.sh`
for subsequent operations.

## Read-only preflight and operator update

Before any service or release change, stage the verified target manifest and
all release files together in a private target directory: the standalone
bundle, manager package, compatibility report, `devlog-mcp.jar`, and
`devlog-mcp.jar.sha256`. The manager re-verifies target provenance and artifact
digests; image identities are verified from the manifest and registry.
Existing releases
with no proven upgrade pair intentionally return incompatible; a fresh-database
test or semver ordering is not upgrade evidence.

```sh
bash /path/to/verified-manager/tools/standalone/deploy.sh \
  preflight /path/to/installation /path/to/verified-target \
  /protected-backup-location/devlog-backup-YYYY-MM-DD.age \
  "$HOME/devlog-recovery.agekey"
```

The two backup arguments can be omitted for an identity and compatibility
check; the result then explicitly says backup readiness was not checked.
Preflight reports source, target, configuration, secret, runtime, database
migration, disk and Compose identities without printing secret contents. It
fails closed for missing evidence, unhealthy services, an unknown/partial
migration history, nonmatching configuration/secret contracts, or any mismatch
between `.project`, configured identity, volumes, containers and actual images.
Refusal does not stop services, move the active selector, change data, or claim
a backup.

After preflight succeeds, give one explicit authorization through `update`.
Choose a new backup destination outside the installation and provide the
operator-held age identity. If the source predates backup support, follow
Story 0295 to configure its matching public `BACKUP_AGE_RECIPIENT` first.
The command displays source/target identities and downtime, then asks once.
A declined prompt performs no update operation.

```sh
bash /path/to/verified-manager/tools/standalone/deploy.sh \
  update /path/to/installation /path/to/verified-target \
  /protected-backup-location/devlog-backup-YYYY-MM-DD.age \
  "$HOME/devlog-recovery.agekey"
```

After confirmation, the manager acquires the same per-installation advisory
lock as independent backup and repeats mutable preflight under that lock. It
downloads the missing target images while DevLog still runs (Story 0324): if this
fails, nothing was stopped or recorded. It then
durably records operation identity, selected exact releases and stage; records
the original service state; stops and confirms all writers; invokes the
existing Story 0295 backup while retaining the lock; verifies the encrypted
backup and its source installation/release identity; stages an immutable
manifest-digest-keyed release; and activates it only after the backup is
verified. User `.env`, secrets and persistent data remain outside immutable
release files.

The operation record is redacted and atomically persisted before each external
side effect. The lock file is stable and is not removed. Independent backup
continues to restore its original service set; a deployment-owned nested backup
inherits and validates the already-held lock and leaves stopped services
stopped. Contention waits for up to three seconds and reports an operation ID
and owner PID when available. Run each installation through its own local
controls; raw Docker commands are outside this lock.

## Migration, interruption and recovery

Before starting any target service, the manager durably writes
`migration=POSSIBLE`. It recreates the target containers without starting
them and checks every container's identity, mounts and disabled restart policy.
It then starts only those containers. The manager proves the exact target
schema and service health, verifies protected configuration, and durably
records successful deployment and migration plus the observed container IDs.
Only then does it restore normal restart policies on those containers. The
operation reports complete success only after observing all policies restored.

Ordinary supported Compose `up`, `start` and `restart` commands are refused
while an unresolved operation record exists. The restart-disabled target
profile prevents ordinary daemon restart policies from starting target
containers before that deployment outcome is proven. A restart of the shared
Docker daemon was not exercised. The operation record and OS lock are distinct:
process exit releases the lock; it does not resolve an interrupted operation.

Inspect an interrupted operation with the read-only command:

```sh
bash /path/to/verified-manager/tools/standalone/deploy.sh \
  reconcile /path/to/installation
```

Reconciliation reports observed containers/images, migration fingerprint and
the last proven stage. It never resumes, retries, downgrades, activates or
restores. Missing or contradictory observations remain `UNKNOWN`. Automatic
return to the old application is allowed only if the durable record proves the
migration boundary was never crossed and the previous identity is intact.
After `POSSIBLE`, absence of logs or an interrupted process does not prove that
migration did not run.

If an update failed before the migration, the manager restarted the original
services and the next update can be started normally. If an update was killed
before the migration (Ctrl-C, closed terminal, power cut), its operation stays
open and services may stay stopped. Reconciliation then reports
`"nextCommand": "abandon-update"` (Story 0324):

```sh
bash /path/to/verified-manager/tools/standalone/deploy.sh \
  abandon-update /path/to/installation
```

It asks for one confirmation, starts the original containers, checks their
health and migration fingerprint, and closes the operation. If it is
interrupted, run it again. It refuses while an update is running, and as soon
as a migration was possible.

If reconciliation reports `RESTART_POLICY_PENDING`, deployment and migration
already succeeded; only restart-policy restoration is incomplete. An
interruption may have applied the policy to a subset of the verified target
containers. Run the independently verified manager's
`restore-restart-policy /path/to/installation`. Under the same maintenance
lock, it verifies the official selected manifest and exact observed target
containers, updates only policies still pending, and records completion.
It never starts or recreates services or repeats migration. If the expected
containers are missing or changed, it refuses rather than acting on substitutes.
It reports observed service states separately, so a stopped service is not
reported as healthy. Keep the installation on the verified target; this is not
a data recovery or rollback procedure.

For uncertain or failed post-boundary state, preserve data and the verified
backup. Use Story 0295's verified **fresh-destination isolated recovery**
procedure; never restore in place, point the recovered Compose project at
source volumes, or treat an older image as data rollback. Keep the age identity
and encrypted backup independently protected.

## Evidence and deferred work

An accepted compatibility pair must bind the verified source manifest digest,
all application/MCP/standalone/infrastructure artifact identities, source and
target configuration contracts, the unchanged secret contract, source and
target schema fingerprints, and a digest-bound passing test report. In a
separately authorized release campaign, the release workflow can use one
pinned official source to produce evidence from a disposable candidate upgrade.
The source may be an official schema-v2 or schema-v3 standalone release, pinned
by the exact SHA-256 of its `release-manifest.json`. Each source must pass the
same digest, release-identity, bundle and full manifest validation as any
verified release; schema support is not itself an upgrade claim. Schema v1 and
other schemas are refused. The candidate needs no attested target declaration; the
observations bind source and target before report, artifact, and final manifest
attestation. The workflow publishes no pair unless that exact evidence exists. Current v3
releases may carry an empty pair list and remain installable; they do not
authorize upgrades.

No update claims successful MCP client adoption, effective-path activation,
supervisor observation, session reconnection or any other deferred Phase 09
criterion. No release is published solely for Story validation.
