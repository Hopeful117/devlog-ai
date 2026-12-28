# Story 0316 — Abandoning an Interrupted Installation Preparation

## Status

**IMPLEMENTED — 2026-12-28, awaiting human review in the pull request.** The human project owner allowed commit
and push on 2026-12-28 and placed the control at the pull request. Decisions D1 to D3 are implemented as
proposed, and are confirmed or changed there. Story acceptance remains a separate human gate. Not registered
in DevLog.

- **Origin:** Phase 10 obligation deferred by D3 on 2026-12-24
  ([roadmap](../../roadmap.md)), topics 6 and 7 of the
  [Phase 10 assessment](../0297-existing-installation-migration/phase-10-ci-cd-assessment.md).
- **DevLog preflight:** `DEVLOG_CONTEXT_ERROR`. `devlog_story_agent` failed with
  `PROVIDER_INCOMPLETE_RESPONSE`, and `get_engineering_context` returned no evidence sections, at revision
  `be39d47d`, older than `main`. Every statement below comes from the repository at `e1e240c8`.

## Objective

Give the operator one supported command that abandons an interrupted `install --prepare-only`. It removes
only the Docker resources proven to belong to that preparation, and refuses in every other case.

## Problem

`prepare_empty_storage` in `tools/standalone/bootstrap.sh` works in this order:

| Step | Durable effect | State after an interruption here |
|---|---|---|
| 1 | installation directory, secrets, `.project` | no record, no Docker object |
| 2 | `.target-preparation.json`, `PREPARING` | record, possibly truncated |
| 3 | `.target-network.override.yaml` | record, no Docker object |
| 4 | network | network exists, its ID is not in the record |
| 5 | four volumes, one at a time | network and 0 to 4 volumes |
| 6 | record replaced by `EMPTY_STORAGE_PREPARED` | preparation complete |

After steps 2 to 5, nothing can continue or clean up: the installer refuses an existing directory, and the
migration preflight refuses the record. The README only says to inspect and reconcile by hand.

**`PREPARING` does not prove that the installation was never used.** `compose.sh` checks the network
fields of the record, not its state. An operator can therefore run `compose.sh up` on an interrupted
target. The record still says `PREPARING` while the volumes hold data. The command must verify Docker itself.

## Design

### Command

```sh
./bootstrap.sh abandon-preparation INSTALL_DIR                       # read-only plan
./bootstrap.sh abandon-preparation INSTALL_DIR --confirm "STATEMENT" # execution
```

The first form changes nothing. It lists what would be removed and prints the exact statement, which
binds the installation ID and the digest of the plan. If anything differs at execution, nothing is removed.

The code stays inside `bootstrap.sh`, which already ships in the bundle and in Operations. The signed file
lists do not change.

### Proof required before any removal

All of these must hold. Otherwise the command refuses and removes nothing.

1. **Record:** regular file, owned by the caller, mode 0600, one link, strict known shape, state `PREPARING`
   or `ABANDONING`, `applicationServicesStarted` and `flywayExecuted` false. Its ID equals `.project`, and
   every resource name derives from that ID.
2. **No sign of use:** the directory holds only what the installer writes, so any journal, marker or unknown
   entry refuses. It has not been moved or copied since (`INSTALL_ROOT`).
3. **No container**, running or stopped, carries the project label, uses a volume or is attached to the network.
4. **Network:** exact name and labels, internal, exact recorded subnet, no attached endpoint.
5. **Volumes:** exact name and labels, `local` driver without options, and **proven empty**.
6. **Nothing extra:** no other network or volume carries the project label.

The volume check reuses the existing migration proof: a read-only, network-less, temporary container
running an image already on the host, never pulled. If a volume exists and the pinned PostgreSQL image is
absent, the command refuses and names the image to pull.

### Execution

1. Take the installation maintenance lock without waiting. `prepare_empty_storage` takes the same lock, so a
   preparation still running cannot be abandoned.
2. Repeat every check, then durably set the record to `ABANDONING`.
3. Remove each volume by exact name, then the network by its inspected ID, checking identity again just
   before each removal. Never use `--force`, `prune` or a label-wide deletion.
4. Verify that nothing remains, then set the record to `ABANDONED`, with the date and what was removed.

If interrupted, a new plan and its confirmation resume from `ABANDONING`: a resource already absent is accepted, a
changed one is refused. On `ABANDONED`, it confirms the result and removes nothing.

**The directory is kept**, including its unused secrets. The operator deletes it by hand. A new
installation uses a new path, as today.

### Changes to the preparation itself

- Publish the record atomically, so a truncated record can no longer appear.
- Hold the maintenance lock during the preparation.
- Record the Docker engine ID. With another engine selected, all resources would look absent and the
  command would wrongly conclude that nothing remains. A record written before this change has no engine
  ID: the plan says so, and the operator confirms knowingly.

## Cases that stay refused

| Case | Reason |
|---|---|
| No record (interrupted at step 1, or a normal installation) | No Docker object was created by a preparation, and a normal installation looks the same. The message explains it. |
| Truncated record written by an older version | Nothing proves ownership. |
| `EMPTY_STORAGE_PREPARED` | The preparation is complete and usable. |
| Any container, any data, any unexpected label | The installation may be active. |

## Decisions for the owner

1. **D1 — Remove proven-empty volumes.** Topic 6 of the assessment says the command never touches a target
   that has volumes. Topic 7 allows cleanup of resources whose labels and recorded identity match. Read
   literally, topic 6 leaves an interruption at step 5 without a solution. *Proposed:* allow removal only
   with the full proof above, and refuse any volume that holds data.
2. **D2 — Abandon only, no resume.** *Proposed:* an interrupted preparation is never completed. Preparing
   again at a new path is simple and loses nothing.
3. **D3 — Keep the directory.** *Proposed:* the command never deletes files.

## Acceptance criteria

- **AC-1** Without `--confirm`, no file or Docker object changes.
- **AC-2** A preparation interrupted after each of steps 2 to 5, including between each volume, is abandoned
  completely.
- **AC-3** An abandonment interrupted after each of its own steps can be resumed.
- **AC-4** Each missing proof, tested one by one, causes a refusal with no removal.
- **AC-5** Another installation on the same engine keeps all its resources.
- **AC-6** A preparation still running, or another Docker engine, causes a refusal.
- **AC-7** A normal preparation still succeeds, and the migration preflight still accepts its record.
- **AC-8** Existing `tools/standalone` and `tools/release` suites pass. The README documents the command.

Tests use a simulated Docker that keeps state, and kill the real script at each step. A check on a real,
disposable Docker engine is run if one is available; otherwise the report says it was not done.

## Verification record — 2026-12-28

- **Simulated Docker:** `test_preparation_abandonment.py`. The preparation is killed with SIGKILL before and
  after each of its external commands. The abandonment is killed before and after each removal and around each
  record write. 19 Docker conditions and 16 directory conditions are each refused with nothing removed.
- **Real Docker 29.10.2, disposable engine:** preparation killed after the network, after two volumes and after
  four, then abandoned completely. A stopped container and a volume with data were refused. A normal
  preparation is still accepted by `verify_prepared_target_storage`. This check is not automated.
- **Suites:** `tools/release` passes. In `tools/standalone`, the 7 tests that fail in this environment are the
  same on `main`; all others pass, including the live PostgreSQL identity tests.

## Known limitations

- `compose.sh` does not read the state of the record, so it does not refuse to start an abandoned directory.
  The README says not to do it. Changing `compose.sh` was not part of this design.
- The command reaches an installation host only with a later release or Operations version. Nothing is
  published by this Story.

## Out of scope

The retained installation, any publication or release, the suspended Operational Acceptance, the other
Phase 10 obligations, interrupted migrations, cutovers and updates, and cleanup of older test networks.
Accepting this Story does not accept Phase 10.
