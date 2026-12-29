# Story 0324 — An Interrupted Update Never Blocks the Next One

## Status

**IMPLEMENTED on 2026-12-29, merged, awaiting acceptance.** The project owner validated D1 to D3 the same day, with the
implementation. Published in ops-43 and
[rehearsed on a disposable copy](../../investigations/repetition-v117-ops-43.md). [Installed](../../investigations/mise-a-jour-v117-ops-43.md) on 2026-12-29. Not registered in DevLog.

**DevLog preflight:** `DEVLOG_CONTEXT_ERROR`, no DevLog tool in this session. Everything below was read in the repository.
The first case was met on a real update. The others came from reading the code, and were tried during the implementation.

## Objective

An update that stops before the database migration leaves DevLog running in its old version, and can simply be started again.

## Problem

| What happens before the migration | Today | Evidence |
|---|---|---|
| A step fails, such as an image download | The old version restarts, but every later update and Operations installation is refused | [V115 report](../../investigations/mise-a-jour-v115-ops-41.md), `active_development_target` |
| The update is killed: Ctrl-C, closed terminal, power cut | Services can stay stopped. The operation stays open, `reconcile` only reads, and no command closes it | `deploy_under_lock` catches `Exception` only; `assert_available` |
| Images are missing on the machine | They are downloaded after DevLog is stopped and backed up, so a slow network extends the outage and an error triggers the first case | `deploy_under_lock`, `compose pull` |

The first case loses no information. The failed operation still records the active version as its **source**, with the same
identity as before. The manager looks only at the **target** of the last operation and requires a success.

## Design

### 1. Recognise the active version after a failed update

One function gives the identity of the active release: the target of the last operation if it succeeded, or its source if it
failed before the migration. The three readers that need this identity use it: resolving the active release, preparing the next
update, and the database role checks.

Every other check stays: signed candidate, manifest digest, marker, policy, running images and migration fingerprint. An
operation whose migration was possible or unknown is never accepted this way. The one-time first transition is out of scope and
stays refused, because its permit is not kept in the failed record.

### 2. Download before stopping

After the confirmation, and before the first record is written, the manager downloads the five images by digest and checks that
they are present. If this fails, DevLog has never stopped and nothing needs to be repaired. After the backup, the manager only
checks that the images are still present, without contacting a registry.

### 3. Close an update that was killed

`deploy.sh abandon-update ROOT` handles an operation that is still open. It takes the maintenance lock, so it is refused while
an update is running. It then:

1. requires that the record says the migration was not attempted. This is reliable because the manager writes "migration
   possible" to disk before it selects the new version;
2. checks that the selected version, the containers and their images are those of the source;
3. shows the operation and asks for confirmation;
4. starts the original containers, waits until they are healthy, compares the migration fingerprint with the source's, and
   records the operation as failed before the migration.

If it is interrupted, the same command resumes it. In every other case it changes nothing and gives the existing recovery path.
`reconcile` and the refusal message of the next update name the command when it applies.

## Validated decisions

1. **D1 — Scope.** The three parts together. Part 1 alone fixes the defect that was met, but leaves the killed
   update, which is worse because DevLog can stay stopped.
2. **D2 — Closing a killed update.** An explicit command with a confirmation, not an automatic repair at the next
   update. You then see that an update was cut before anything restarts.
3. **D3 — Delivery.** One Operations version, ops-43, installed first. It then performs the update that brings
   Story 0323, which is therefore protected already.

## Acceptance Criteria

1. After a failure at each stage before the migration, the old version is healthy and a second attempt succeeds.
2. Two failures in a row do not block the third attempt, and a new Operations version can be installed after a failure.
3. A failed download leaves the same containers running without a restart, and writes no operation record.
4. Once the services are stopped, no image registry is contacted before the migration.
5. After a kill at each stage before the migration, `abandon-update` restores the old version and the next update succeeds.
6. `abandon-update` changes nothing if the migration was possible, a version or container differs, or an update is running.
7. Successful updates keep the same record format, readable by ops-42.
8. A disposable installation is updated from V116 to V117 after a failed download, a failure after the backup and a kill.

## Risks

- **A weaker check.** Accepting a failed operation touches the rule that protects updates. The change is limited to one function,
  and tests cover each refused state.
- **Installations that are already blocked.** ops-43 is installed by the older manager, which refuses in that state. The kept
  installation is not in it. Repairing such a case remains a separate, manual operation.
- **Disk space.** The new images are present before the backup is made. The existing 5 GiB check runs before the download, so it is
  repeated after it.

## Out of Scope

Failures during or after the migration, automatic data rollback, the first transition from a source installation, the two
deferred Phase 10 obligations, and any publication or installation.

## Effort

**M**: one function, one step moved, one command and failure tests at each stage. No migration, and no change to Core, the MCP
server or the web interface. Publishing ops-43 and updating the installation each need their own agreement.

## Implementation record — 2026-12-29

### Differences from the design

- An image that is already on the machine is not requested from its registry at all.
- A failure while the first record is written is now also closed as failed before the migration.
- The original containers cannot be compared with identifiers from before the kill, because the record does not hold them.
  `abandon-update` checks their images, volumes and project against the signed source, and that they do not change while it runs.
  The manager creates no container before it records that a migration is possible.
- A release may declare no migration fingerprint. The result then says `NOT_DECLARED` instead of `VERIFIED`.
- Ctrl-C now ends with a sentence that points to `reconcile`.

### Trial on a disposable installation

This branch's Operations files managed a published V115 application and updated it to the published V116. The V116 to V117 update
of criterion 8 needs a published V117 candidate: it belongs to the rehearsal before installation.

| Check | Result |
|---|---|
| Failed download | Refused. No container restarted, record unchanged |
| Failure after the backup | The old version is healthy again at V115 |
| Next attempt, killed with its child processes during the backup | The five services stay stopped and the next update is refused: the second case of the problem is real |
| `reconcile`, then `abandon-update` | The command is named, then the old version is healthy after 36 s, migration fingerprint verified |
| Following update | Succeeded in 75 s after two operations closed without migration. No image downloaded, V116, data preserved |

The faults were injected by a wrapper around the `docker` command. Each stage before the migration, two failures in a row and the
refusals of `abandon-update` are covered by unit tests. Installing a new Operations version after a failure was not tried for
real, because it needs a signed successor: a unit test covers the check that refused it.

The V116 to V117 update of criterion 8 was then done with the published versions, after a failed download, a failure after the
backup and a kill: see the [rehearsal report](../../investigations/repetition-v117-ops-43.md).
