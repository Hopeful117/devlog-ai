# Story 0297 — Same-host maintenance procedure (prepared, not authorized)

Status: **PREPARED, NOT AUTHORIZED.** Nothing below has been run against the
live installation. Every step that writes needs the operator authorization
named in that step. Secret values never appear in commands, arguments or
logs. Prompts read them interactively or from operator-held files.

**Target release.** The release that contains the target-only Keycloak key
replacement, authorized 2026-12-09 (proposed `v0.4.0-rc.5`). It must be built
from the reviewed, merged revision and its attestations verified
independently. `v0.4.0-rc.4` (source `d5933ec4`) stays published, but it is
not the migration target: it could replace keys only after `release-target`,
with no structural gate and a window where host processes could reach the
containers.

## Readiness (2026-12-09)

| Item | State |
|---|---|
| Source fingerprint | `827e4571…98522`. Unchanged; read-only inventory 2026-12-09. |
| D-CONFIG binding | Valid at rc.4. Disposition file digest unchanged; all five contract blobs and the bundle `compose.yaml` (`0f15e6fe`) match. The correction does not touch them; re-check against the new release's bundle. Operator acceptance pending. |
| D-KEYCLOAK | Helper-implemented target-only key replacement. Operator acceptance pending. |
| Current source SMTP | None in `devlog` or `master` (read-only). |
| `age` pair | `/usr/local/bin/age` v1.2.1 and `age-keygen`, root-owned, 0755. Recording the release's Sigsum verification is still an operator task (README). |
| Recovery kit | `~/devlog-recovery-kit/v0.4.0-rc.4` (`recover.sh`, `recovery.py`, `release-manifest.json`, `KIT-PROVENANCE.json`, read-only). Verified chain: attested manifest → bundle → bundle inventory → files. Re-extract from the new release after it is verified; the correction does not change `recover.sh` or `recovery.py`. |
| Recovery identity | **Not created.** The operator generates it and keeps it in separate custody (step 1). |
| Persistent GitHub CLI | **Missing.** `bootstrap.sh` needs `gh attestation verify --bundle` (gh ≥ 2.49); the host has 2.45.0. |
| Prepared target, full `preflight` | **Not done.** They need the new release, the persistent GitHub CLI and the operator's choice of directory. |

## Sequence

1. **Recovery identity (operator only).** In a trusted terminal, run
   `umask 077; age-keygen -o "$HOME/devlog-recovery.agekey"`, then
   `chmod 600`. Make an independent protected copy and record the custody.
   Never place it in the installation, the kit, the backup directory, Git or
   logs. Copy only the public `age1…` recipient into the target `.env` after
   step 2.
2. **Host prerequisite and target preparation.**
   - Install a GitHub CLI ≥ 2.49 persistently through the host's package
     management.
   - Run `bootstrap.sh fetch VERSION`.
   - Run `bootstrap.sh install MANIFEST BUNDLE DIR --prepare-only`, with `DIR`
     a new persistent path outside the source, worktree, `/tmp` and the
     backup location.

   This creates only an isolated network and four empty volumes. No service
   starts.
3. **Read-only inventory and preflight.**
   - `python3 -I DIR/historical_migration.py inventory --output PRIVATE.json`.
   - `… preflight --descriptor PRIVATE.json --target DIR
     --target-manifest-sha256 SHA --dispositions
     ~/.config/devlog-ai/historical-migration/dispositions-827e4571437b3149.json`.

   Expect `PREFLIGHT_READY` and an `authorizationStatement`. Any drift stops
   here.
4. **Maintenance authorization (operator).** Run `migrate-destination …
   --identity "$HOME/devlog-recovery.agekey" --backup-output
   /separate/path/historical.age --authorize "<statement>"`. In order:
   1. stop the source, then back up and fully verify;
   2. restore into fresh volumes;
   3. convert Keycloak offline: source H2 export, SMTP and revoked-token
      deadline checks, **replacement of every imported realm key**, PostgreSQL
      import, identity comparison and key-replacement check, journaled;
   4. start in recovery-safe mode, only after the key evidence and the
      deadline, with no frontend;
   5. run Flyway and closed validation, ending at `TARGET_VALIDATED`.
5. **Cutover authorization (operator).** Run `authorize-cutover`, then
   `release-target`, then `./compose.sh up -d`. Core is recreated, with no
   cached JWKS, and the frontend starts.
6. **Fresh authentication (operator).** Sign in through the frontend with an
   existing user. The token's key ID must not be one of the historical key
   IDs: the evidence lists the imported providers, and their keys are
   disabled. The user's project must be reachable and an unowned project
   denied. MCP clients reconnect only under their own authorization and Story
   0294 checks; their restarted processes fetch the new keys.

## Failure boundary

- **Steps 1–3** change nothing in the source or target. Stop at any failure.
- **Key replacement.** It happens inside the Keycloak import stage. A
  failure before or during the import, or a failed key check, leaves the
  journal short of `KEYCLOAK_IMPORTED`, marked interrupted or uncertain.
  `start-target` and the Compose guard then refuse every target start.
  Reconcile read-only; never retry blindly.
- **Before a new target write,** return to the source only after fencing
  the target and confirming the source is intact.
- **After `release-target`,** recovery is a restore into a fresh destination
  from the verified backup.
- In every case: no automatic rollback, no in-place restore, no deletion of
  the source or backup, no automatic source restart.

**Residual note.** Until `release-target`, the recovery-safe containers can
be reached by host processes through their container IPs (Docker 29.1.3,
`internal: true` network; disposable check). With the key replacement in
place, no historical token or action link verifies there. Only tokens minted
by the target itself after its start could be used.
