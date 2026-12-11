# Story 0297 — Same-host maintenance procedure (prepared, not authorized)

Status: **PREPARED, NOT AUTHORIZED.** Nothing below has been run against the
live installation for the migration. Every step that writes needs the operator
authorization named in that step. Secret values never appear in commands,
arguments or logs. Prompts read them interactively or from operator-held files.

**Target release.** The first release that contains this procedure's tooling
(`release-target` operational transition, internal recovery network, isolated
recovery frontend, UNKNOWN fencing) is the migration target. Build it from the
reviewed, merged `main` revision and verify its attestations independently.
Earlier candidates (for example `v0.4.0-rc.16`) do not contain the internal
recovery network and must not be used as the target.

## Readiness (2026-12-11)

| Item | State |
|---|---|
| Source fingerprint | `827e4571…98522`. Confirmed by retained-evidence inventory (`INVENTORIED`, no secrets read). |
| Historical Compose inputs | **Exception pending.** 5 inputs `RETAINED_UNVERIFIABLE` and 1 `UNKNOWN_AT_CAPTURE`; see *Historical input exception*. Not accepted. |
| D-CONFIG binding | Disposition file `dispositions-827e4571437b3149.json` is the file named below. Its binding depends on the Compose inputs above and is re-checked at preflight. Operator acceptance pending. |
| D-KEYCLOAK | Target-only key replacement implemented and merged. Operator acceptance pending. |
| GitHub CLI | **Installed**: `gh` 2.106.1 from the official `cli.github.com` apt repository (system package, `/usr/bin/gh`). A user-local `~/.local/bin/gh` of the same version shadows it in `PATH`. ≥ 2.49 is required by `bootstrap.sh`. |
| `age` pair | `/usr/local/bin/age` and `age-keygen`, root-owned, 0755. |
| Recovery identity | **Present** as an owner-only file in the operator's home directory. Its custody copy (step 1) is still an operator task. Its public recipient is derived with `configure-recipient`, which prints only the recipient. |
| Recovery network | Created **internal** during preparation and verified before any target container starts (Docker does not allow changing it later). |
| Prepared target, full `preflight` | **Not done.** Needs the target release and an operator-chosen persistent directory. |

## Sequence

1. **Recovery identity custody (operator only).** Keep an independent protected
   copy of the recovery identity and record its custody. Never place it in the
   installation, the recovery kit, the backup directory, Git or logs. Copy only
   the public `age1…` recipient into the target `.env` after step 2.
2. **Host prerequisite and target preparation.**
   - Confirm `gh --version` reports ≥ 2.49.
   - Run `bootstrap.sh fetch VERSION`.
   - Run `bootstrap.sh install MANIFEST BUNDLE DIR --prepare-only`, with `DIR`
     a new persistent path outside the source, worktree, `/tmp` and the backup
     location.

   This creates only an isolated **internal** network and four empty volumes.
   No service starts.
3. **Read-only inventory and preflight.** The migration tool is not installed
   at the target root. It is executed from the deployment-manager archive that
   the installer stored in `DIR/releases/<manifest-sha256>/`, and the tool checks
   its own identity against that archive's inventory. Extract the archive into a
   new directory `MANAGER` (outside the source, worktree, `/tmp` and backups) and
   run the tool from `MANAGER/tools/standalone/`. Never copy the tool from a Git
   checkout: a modified copy is refused by design.
   - `python3 -I MANAGER/tools/standalone/historical_migration.py inventory
     --output PRIVATE.json --source-project devlog-ai --retain-from
     <accepted descriptor>`.
   - `… preflight --descriptor PRIVATE.json --target DIR
     --target-manifest-sha256 SHA --dispositions
     ~/.config/devlog-ai/historical-migration/dispositions-827e4571437b3149.json`.

   Expect `PREFLIGHT_READY` and an `authorizationStatement`. Any drift, or any
   input that the accepted exception does not cover, stops here.
4. **Maintenance authorization (operator).** Run `migrate-destination …
   --identity "$HOME/devlog-recovery.agekey" --backup-output
   /separate/path/historical.age --authorize "<statement>"`. In order:
   1. stop the source, then back up and fully verify;
   2. restore into fresh volumes;
   3. convert Keycloak offline: source H2 export, SMTP and revoked-token
      deadline checks, **replacement of every imported realm key**, PostgreSQL
      import, identity comparison and key-replacement check, journaled;
   4. start in recovery-safe mode, after the key evidence and the deadline.
      The frontend runs isolated on the internal network with **no published
      host ports**; Core validates its issuer through it;
   5. run Flyway and closed validation, ending at `TARGET_VALIDATED`.
5. **Cutover authorization and operational transition (operator).** Run
   `authorize-cutover`, then `release-target`. Do not run a manual Compose
   startup: `release-target` performs the transition and verifies it itself.
   Its order:
   1. verify target identity, the recovery network, persistent volume
      ownership and network membership (exactly this installation's services;
      foreign containers are refused, never disconnected);
   2. check that the operational host ports are free (see *Source port release*);
   3. journal the new-write boundary;
   4. stop only the identified target containers, replace the internal network,
      and start the normal topology (persistent volumes are kept);
   5. verify the operational topology in Docker (network not internal, exact
      membership, running services, frontend publishing only the release's
      bindings, Core not in recovery mode);
   6. journal `CUTOVER_COMPLETE` and `SUCCEEDED` only after verification.
6. **Fresh authentication (operator).** Sign in through the frontend with an
   existing user. The token's key ID must not be one of the historical key IDs:
   the evidence lists the imported providers, and their keys are disabled. The
   user's project must be reachable and an unowned project denied. MCP clients
   reconnect only under their own authorization and Story 0294 checks.

## Source port release

The operational topology publishes `FRONTEND_PORT` (chosen for the target) and
`127.0.0.1:18084` (the issuer origin). While the historical source runs, its
Keycloak holds `0.0.0.0:18084`, so `release-target` refuses. Before
`authorize-cutover`:

- the source must stay **stopped**. Stop it with `docker stop` (not Compose
  down, which removes containers). A manual stop keeps `restart: unless-stopped`
  from reviving the source after a daemon restart;
- confirm `18084` and `FRONTEND_PORT` are free on `127.0.0.1`;
- never restart the source to read it. Read-only evidence is taken from the
  stopped source's retained descriptor.

## Failure boundary

- **Steps 1–3** change nothing in the source or target. Stop at any failure.
- **Key replacement.** It happens inside the Keycloak import stage. A failure
  before or during the import, or a failed key check, leaves the journal short
  of `KEYCLOAK_IMPORTED`, marked interrupted or uncertain. `start-target` and
  the Compose guard then refuse every target start. Reconcile read-only; never
  retry blindly.
- **Before the new-write boundary,** a port or ownership refusal leaves the
  operation resumable. Resolve the cause and run `release-target` again.
- **After the new-write boundary** (`release-target` step 3), any failure is
  journaled `UNKNOWN`. The release **fences** the target before recording the
  failure evidence: it stops this installation's services and sets
  `restart: no` on them, so no automatic restart can accept writes. The fence
  outcome is recorded in `operational-transition-failure.json`.
- **Reconciliation of UNKNOWN.** Inspect read-only. Nothing is restored
  automatically, the source is not restarted automatically, and an uncertain
  migration is not retried. The operator decides the next step from the
  evidence, and a restore is always into a fresh destination from the verified
  backup.
- In every case: no automatic rollback, no in-place restore, no deletion of the
  source or backup.

## Historical input exception (pending, not accepted)

Five Compose inputs are `RETAINED_UNVERIFIABLE` (content no longer present,
only the captured digest is retained) and one is `UNKNOWN_AT_CAPTURE` (never
present at capture). They are the Compose files of the source services
(`backend`, `ai-engine`, `frontend`, `postgres`). Until an exception is recorded:

- source identity is confirmed by fingerprint only, and configuration
  dispositions cannot be fully checked against the Compose inputs;
- no input may be reported as verified, and no file may be recreated to
  stand in for a missing one unless its content matches the retained digest.

An exception may be accepted only after establishing that these inputs do not
compromise source identity, complete encrypted backup and recovery, the
preservation of authoritative data, or a safe historical source restart before
the new-write boundary. It must list each input with its status and digest,
and its limitations.

## Residual risk

Until `release-target`, the recovery-safe containers can be reached from host
processes through their container IPs on the internal network. Accepted under
the trusted-host model. With the key replacement in place, no historical token
or action link verifies there; only tokens minted by the target itself after its
start could be used.
