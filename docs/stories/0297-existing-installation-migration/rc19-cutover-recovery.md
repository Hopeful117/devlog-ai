# Story 0297 — rc.19 cutover failure: recovery path A

Status: the correction is validated locally. Production reconciliation, rc.20 publication, target restart, historical source restart and cutover are **not authorized**. Story 0297 remains IN_PROGRESS.

## Root cause

`release-target` was missing from the `is_historical_manager` allowlist in `tools/standalone/maintenance.py`. The release recorded the new-write boundary, removed the recovery network, and then called the installation's `compose.sh up`. Inside that call:

- `compose-profile` did not recognise the manager as an ancestor, so it returned `maintenance` instead of `steady`.
- `compose-guard` did not recognise the lock owner as the historical manager, so it refused the start with `unresolved historical migration <id> blocks Compose changes`.

Compose exited with code 1 and the release fenced the target. The journal was left `UNKNOWN`, `CUTOVER_AUTHORIZED`, `NEW_AUTHORITATIVE_TARGET_WRITE`. The released rc.19 tooling has no command that can reconcile this state.

## Production state (read-only evidence)

- Journal: `outcome UNKNOWN`, `lastProvenStage CUTOVER_AUTHORIZED`, `writeBoundary NEW_AUTHORITATIVE_TARGET_WRITE`, `migration SUCCEEDED`, operation `26fa1aefc936401096c44452cfd60c96`. It has not been edited.
- Fenced containers:
  - all five were created and started between 03:38:01Z and 03:41:01Z, before `target-validation.json` (03:42:09Z);
  - all stopped between 03:45:52Z and 03:45:53Z, before the failure evidence (03:45:54Z);
  - restart policy is `no`, and no container is attached to a network;
  - their Compose files are `compose-maintenance.yaml` and `recovery.override.yaml`. No operational container was ever created.
- No network exists for `devlog-cda8c6278d8748ec`.
- Data: the earlier investigation found the Postgres shutdown checkpoint wrote 0 buffers, and no volume file changed after 03:45:52Z. Absence of evidence is not proof.
- The historical source is stopped and retained. The backups and the fenced rc.18 evidence are untouched.

## Correction

- `maintenance.py`: `release-target` is recognised as the historical manager. A regression test spawns a real process with that argv.
- `historical_migration.py`:
  - **Compose diagnostics.** A refused operational Compose start keeps its bounded, secret-redacted output as `operational-compose-output.json`.
  - **No overwritten evidence.** Failure and topology evidence from later attempts get numbered names, so earlier records are never replaced. The `UNKNOWN` journal mark is written even when evidence cannot be.
  - **New `reconcile-operation` command,** limited to the state above:
    - *Assessment (read-only).* Checks:
      - the executing tooling against the selected release manifest digest;
      - the runtime release provenance;
      - that the historical source is stopped and no target network exists;
      - that the fenced containers are exactly the validated ones;
      - the PostgreSQL control file, read through a read-only mount with no network.

      It returns the post-boundary write evidence class, a digest, and the exact statement to authorize.
    - *Authorized decision.* The statement `RECONCILE-HISTORICAL operation=<id> target=<installation> decision=RESUME_CUTOVER assessment=<digest>` is accepted only for the same assessment, re-run at apply time. The command then:
      - keeps the `UNKNOWN` journal byte for byte;
      - stages the selected manifest and deployment-manager archive under `releases/<digest>`;
      - records the helpers' previous bytes in `tooling-adoption-<tag>.json` before any change, then moves each helper from its recorded previous version to the selected one;
      - writes `reconciliation-<tag>.json`;
      - reopens the journal with `reconciliationSha256`.

      The boundary is never lowered. `.active-release`, the images and the Compose inputs are unchanged. Nothing is started.
  - **`release-target` resume.** For a reconciled operation, the release re-verifies the reconciliation evidence by digest, that no target network exists, and that every service is stopped. It then performs only the operational start and its verification.
- `local_candidate.py` / `maintenance_candidate.py`: the disposable boundary can run `authorize-cutover`, `release-target` and `reconcile-operation`, but only against a marked target. The candidate guard recognises `release-target` only for the journal's exact operation and release statement. Candidate evidence remains non-production.

## Local validation

- Unit tests: `test_operation_reconciliation.py` (27 tests, covering each interruption point, each forward-only blocker, and informational write classification) and new cases in `test_candidate_guard.py`, `test_local_candidate.py` and `test_maintenance.py`.
- Local fast gate (`tools/release/fast-validation.sh`): exit 0 in 78 s. 55 release tests and 383 standalone tests passed, and pinned pyflakes found no undefined names.
- Disposable end-to-end run on real Docker (run before the intent-plan and write-window changes below, which were not re-run end to end; the target has since reached SUCCEEDED and cannot be reused). The target was the existing local-candidate target `rehearsal-B/target41-internal-seed02` (installation `devlog-c97e68c899b9decc`, rc.16 runtime, already migrated and validated, recovery-safe), run directory `rehearsal-B/run-reconcile-0297`:
  1. `authorize-cutover` → `CUTOVER_AUTHORIZED`.
  2. `release-target` with the target's installed rc.16 guard, which has no cutover support. Compose exit 1 → fenced, `UNKNOWN`, same journal state as production. The new `operational-compose-output.json` captured the guard refusal text.
  3. `reconcile-operation` assessment, run twice with an identical digest. Verdict `RECONCILABLE`:
     - real `pg_controldata` reported `shut down`;
     - the shutdown checkpoint wrote 0 buffers, so post-boundary writes are `NONE_EVIDENCED`;
     - the source was stopped, and no network existed;
     - `maintenance.py` and `recovery.py` were listed to adopt.

     No helper container was left behind.
  4. Authorized `reconcile-operation`, using a local, non-production tooling release built from this working tree (manifest digest prefix `0068cdb83e82b59d`). It preserved the `UNKNOWN` journal byte for byte, adopted the helpers, and reopened the journal to `IN_PROGRESS`.
  5. Resumed `release-target`, which took 45 s. Results:
     - `TARGET_RELEASED_FOR_OPERATOR_CUTOVER` with `resumedAfterReconciliation: true`; the journal is `SUCCEEDED`, `CUTOVER_COMPLETE`;
     - all five services healthy, recreated from the operational `compose.yaml` with `restart: unless-stopped`;
     - Core no longer in recovery-safe mode;
     - frontend `127.0.0.1:18209` returned HTTP 200, and the issuer discovery on `127.0.0.1:18084` returned HTTP 200.

  The disposable target was then stopped through its Compose wrapper, so port 18084 is free.

Limits, stated as is:

- The disposable failure came from an older guard with no cutover branch, not from the rc.19 allowlist gap. Both refuse with the same guard message. The allowlist itself is covered by the real-process unit test.
- The run used a local tooling release, so it proves the code path, not official provenance.
- Only one disposable run was made.
- The data-state check applies to PostgreSQL only. For Keycloak and AI Engine data, the evidence is the container timeline alone.

## Proposed production reconciliation (each step needs explicit authorization)

1. **Publish rc.20** from the integrated revision that contains this correction, through the official release workflow. Verify its manifest and attestations as for rc.19, and extract the rc.20 deployment manager into a new directory. *Needs: rc.20 publication authorization.*
2. **Inspect (read-only)** with the rc.20 manager:
   `historical_migration.py inspect-operation --target target-rc19-0297`.
   Expected: `supportedReconciliation: reconcile-operation`.
3. **Assess (read-only; starts one short-lived, network-less helper that mounts the PostgreSQL volume read-only):**
   `historical_migration.py reconcile-operation --target target-rc19-0297 --operation-id 26fa1aefc936401096c44452cfd60c96 --tooling-release <rc.20 release dir> --tooling-manifest-sha256 <rc.20 manifest digest>`.
   Review the verdict, the PostgreSQL state and the write-evidence class. If the verdict is `NOT_RECONCILABLE`, stop: recovery path B applies. *Needs: authorization to run the read-only assessment on production.*
4. **Reconcile:** the same command with `--authorize "<statement printed by step 3>"`. This adopts the rc.20 helpers and reopens the journal. Nothing is started. *Needs: explicit production reconciliation authorization for that exact statement.*
5. **Resume the cutover:**
   `historical_migration.py release-target --target target-rc19-0297 --operation-id 26fa1aefc936401096c44452cfd60c96 --confirm "RELEASE-HISTORICAL-TARGET operation=26fa1aefc936401096c44452cfd60c96"`.
   Then run the post-cutover validation already defined (health, topology, frontend and OIDC, restart policies, terminal state). *Needs: explicit cutover resume authorization.*

Not repeated in any step: backup, restore, Keycloak conversion, Flyway, source shutdown. Not done by any step: historical source restart, MCP activation, deletion of protected resources.

## Forward-only reconciliation safety model

Reconciliation recovers the migrated destination **forward**. It does not roll back to the historical source, restore an earlier state, or discard anything. So it does not need to prove that no write occurred after the boundary. Any write that did occur is legitimate destination state and is preserved. This includes PostgreSQL (`devlog_ai` and `keycloak`), Keycloak identities, credentials, roles, clients and authorization configuration, AI Engine stores, and Core workspaces. Keycloak data is authoritative, not disposable.

The assessment blocks only on conditions that make a forward start unsafe. Each invariant, and the check that establishes it (`FORWARD_ONLY_INVARIANTS` in the assessment):

| Invariant | Established by |
|---|---|
| Historical source stopped and fenced | The retained source descriptor is re-collected; the source must be stopped with a matching identity. |
| Destination is the sole authoritative candidate | The journal is this operation, `UNKNOWN` after the new-write boundary; no operational topology was recorded. |
| Destination storage identity preserved | The four persistent volumes carry this installation's Compose ownership labels; the PostgreSQL control data is read read-only. |
| Destination storage integrity | The PostgreSQL cluster was cleanly shut down. |
| Runtime images and schema unchanged | Every container is the validated one: created and started before `target-validation.json`, from the recovery-safe Compose files, with a recorded image identity. Runtime release provenance is re-verified. Schema changes come only from Core's Flyway, and Core's image is the validated one. |
| No conflicting writer or unauthorized transition | Every service is stopped, with restart disabled and no network; no target network exists; no PostgreSQL checkpoint after the recorded failure. |
| All destination data retained | Volumes are never removed or rewritten. No data-path content sits in a container's writable layer, where container recreation at the operational start would discard it. |
| No restore, downgrade, overwrite or discard | Reconciliation changes only the installed helpers (under the adoption plan), the journal (archived byte for byte, then reopened) and new evidence files. |

### Post-boundary write classification (informational)

The assessment still reports `postBoundaryWriteEvidence` as `NONE_EVIDENCED`, `POSSIBLE` or `NOT_DETERMINED`, with `postBoundaryWriteEvidenceIsInformational: true`. It does not block on its own. It is built from two observations:

1. **Persistent volumes since validation.** A read-only, network-less helper from the target's PostgreSQL image counts entries in the four volumes newer than `target-validation.json`. Any entry gives `POSSIBLE`; a failed check gives `NOT_DETERMINED`.
2. **PostgreSQL shutdown checkpoint buffers.** Zero is one observation, not proof.

`NONE_EVIDENCED` does not prove that no write occurred (`postBoundaryWriteEvidenceIsConclusive: false`). The assessment never claims that no write occurred.

### Measured on the disposable destination

Check 1 was run against the disposable destination `devlog-c97e68c899b9decc`, between its validation and its failed start. It found 458 entries newer than validation, all in PostgreSQL: 435 relation files under `base/`, 13 under `global/`, and a few files for statistics, WAL, transactions and the postmaster. Modification times cannot separate a checkpoint that flushes earlier writes from a new write. That window is classified `POSSIBLE` and kept as evidence; under the forward-only model it no longer blocks. The `docker diff` check on the same containers found no data-path content in any writable layer (Keycloak's data directory is the `keycloak-data` volume), so the data-retention gate passes.

Production has not been assessed. The first production assessment needs its own authorization (step 3 below).

## Adoption interruption model

The reconciliation has six durable steps, and each one is safe to interrupt:

1. Archive the `UNKNOWN` journal byte for byte (atomic, idempotent under the same tag).
2. Stage the selected manifest and deployment-manager archive under `releases/<digest>` (atomic rename).
3. Write `tooling-adoption-<tag>.json` before any helper changes. It records each helper's previous bytes and the selected digest.
4. Replace each helper with its selected bytes, one atomic replacement at a time. Each helper is either its recorded previous version (replace it), or its selected version (leave it), or neither (stop, and do not touch it).
5. Write `reconciliation-<tag>.json` once.
6. Reopen the journal atomically (`IN_PROGRESS`, `reconciliationSha256`).

An interruption leaves one of these states. None is ambiguous:

- Before step 3: nothing changed, except the archive and the staged release.
- After step 3, before or during step 4: some helpers are at the selected version and some are at their recorded previous version. The plan identifies both sets, and the same statement resumes the adoption. The assessment digest excludes the installed-helper state, so the statement does not change.
- After step 4: the helpers are all at the selected version. The rerun writes the evidence and reopens the journal.
- After step 5, before step 6: the same rerun reuses the existing evidence and reopens the journal.
- A helper edited by hand, to neither version, stops the run before it is touched.

Tests in `test_operation_reconciliation.py` interrupt steps 3 to 6, check the state each time, and then resume.

## Fallback

Use recovery path B (a fresh destination from the verified backup `rc19-candidate-0297`) only if the production assessment is `NOT_RECONCILABLE` (a forward-only invariant fails), or if the resumed start fails in a way this command cannot reconcile. Path A and path B are not pursued at the same time.
