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
| Historical Compose inputs | **Exception accepted** for this single migration: 5 inputs `RETAINED_UNVERIFIABLE` and 1 `UNKNOWN_AT_CAPTURE`, still unverified; see *Historical input exception*. |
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

   **PostgreSQL collation gate (read-only, before source shutdown).** The
   preflight reads the running historical source catalog in read-only
   transactions with the source superuser already present in its inspected
   configuration. Nothing is written, refreshed, reindexed or extended. The
   report field `collationCompatibility` classifies every database that accepts
   connections:

   | State | Meaning | Preflight |
   |---|---|---|
   | `VERIFIED_COMPATIBLE` | Recorded version equals the OS version (or none is recorded), and no collation-dependent object exists. | Passes |
   | `KNOWN_MISMATCH_NO_DEPENDENT_OBJECTS` | Recorded version differs from the OS, and no collation-dependent object exists. Stale metadata only. | Passes |
   | `VERIFICATION_REQUIRED_POST_RESTORE` | Only btree dependents exist. amcheck must verify them on the restored data before provisioning. Not treated as verified. | Passes, with a mandatory post-restore check |
   | `MATERIAL_INCOMPATIBILITY` | A stale record together with a dependent the migration cannot verify. | Blocks |
   | `UNKNOWN_INSUFFICIENT_EVIDENCE` | Inspection failed, the locale is not `en_US.utf8`, `C` or `POSIX`, the OS provides no version, or an unverifiable dependent exists with a matching record. | Blocks |

   Collation-dependent objects are btree index keys with a non-`C`/`POSIX`
   collation (explicit or default) and btree expression indexes. Those are
   verifiable. Index access methods other than btree, and partition keys with
   such a collation, are not verifiable by this path and block. Hash indexes are
   excluded. Deterministic collations keep equality byte-exact, so only ordering
   is affected.

   **Post-restore integrity (mandatory, on the restored data).** After the
   restore and before any PostgreSQL role or database is created, the
   classification runs again on the restored catalog. Every database in
   `VERIFICATION_REQUIRED_POST_RESTORE` must then pass amcheck: every btree index
   the classifier relied on is checked with `bt_index_check(index, true)`, every
   relied-on index must be covered, and no error may be reported. The check runs
   inside a transaction that creates the amcheck extension and is rolled back,
   so the restored catalog keeps no trace. It reads the restored data and
   changes nothing. The Keycloak database is then created from `template0`.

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
  outcome is recorded in `operational-transition-failure.json`. A refused
  Compose start also keeps its bounded, redacted output in
  `operational-compose-output.json`.
- **Reconciliation of UNKNOWN.** Inspect read-only. Nothing is restored
  automatically, the source is not restarted automatically, and an uncertain
  migration is not retried. The operator decides the next step from the
  evidence, and a restore is always into a fresh destination from the verified
  backup.
- **Supported reconciliation of an UNKNOWN cutover** (`reconcile-operation`).
  This covers one state only: `UNKNOWN`, `CUTOVER_AUTHORIZED`,
  `NEW_AUTHORITATIVE_TARGET_WRITE`, migration `SUCCEEDED`. Every other state is
  refused.
  1. Assess (read-only; no `--authorize`). The command checks:
     - the executing tooling against the selected release manifest digest;
     - that the historical source is still stopped;
     - that no target network exists;
     - that every fenced container is the one that was validated: created from
       the recovery-safe Compose files, started before `target-validation.json`,
       stopped before the recorded failure, `restart: no`, and detached;
     - the PostgreSQL control file, read through a read-only mount with no
       network (the database server is not started): it must show a clean
       shutdown with no checkpoint after the failure.
     
     - that no container's writable layer holds data-path content that the
       operational start would discard.
     
     Reconciliation is forward-only: the destination is resumed, never restored
     or rolled back, and any write after the boundary is preserved. It reports
     post-boundary write evidence as `NONE_EVIDENCED`, `POSSIBLE` or
     `NOT_DETERMINED`; this is informational and does not block. `NONE_EVIDENCED`
     is not proof that no write occurred. The invariants and their checks are in
     the recovery record. The result carries an assessment digest and the exact
     authorization statement.
  2. Authorize with
     `RECONCILE-HISTORICAL operation=<id> target=<installation> decision=RESUME_CUTOVER assessment=<digest>`.
     The command first repeats the assessment, and any change refuses the
     statement. It then:
     - keeps the `UNKNOWN` journal byte for byte
       (`.historical-migration.<id>.unknown-<tag>.json`);
     - stages the selected release manifest and deployment-manager archive under
       `releases/<digest>`;
     - writes `tooling-adoption-<tag>.json` before any helper changes. It records
       each installed helper's previous bytes and the selected digest;
     - moves each helper from its recorded previous bytes to the selected bytes,
       one atomic replacement at a time. A helper at neither version stops the run;
     - writes `reconciliation-<tag>.json` once;
     - only then reopens the journal (`IN_PROGRESS`, `reconciliationSha256`).

     An interruption at any point is resumed by running the same statement again.
     The statement does not depend on installed-helper state, so it stays valid.
     
     The write boundary is never lowered. The active runtime release (images,
     Compose inputs) is unchanged. Nothing is started.
  3. `release-target` with its usual statement resumes only the operational
     start, after it re-verifies the reconciliation evidence by digest, that no
     target network exists, and that every service is stopped. A second failure
     is journaled `UNKNOWN` again, with numbered evidence. If the operational
     Compose files had already recreated or restarted a container, that failure
     is not reconcilable by this command, because the containers are no longer
     the validated ones.
- **Collation blocks.** A preflight block by the collation gate changes nothing
  and stops before shutdown. A post-restore block after the source has stopped
  runs before any PostgreSQL role or database is created, so it leaves the
  restored catalog unchanged. It is reconciled the same way as any other
  uncertain stage. Neither path refreshes
  collation metadata or rebuilds indexes on the historical source or the fenced
  target; both require a separate, explicitly authorized decision.
- In every case: no automatic rollback, no in-place restore, no deletion of the
  source or backup.

## Historical input exception (accepted, single migration only)

**Status: ACCEPTED by the human architect for the single historical `devlog-ai`
source with fingerprint `827e4571437b3149230447ff63746881a34eeaf767e8d4515d0b516707a98522`
and its existing retained evidence. This is acceptance of historical uncertainty,
not verification of the unavailable files and not validation of the operational
migration.**

The six unavailable inputs keep their original evidence classifications. None is
reported as verified:

| # | Service(s) | Original path | Captured SHA-256 (size) | Classification |
|---|---|---|---|---|
| 1 | backend, ai-engine | `/tmp/opencode/devlog-story-0286-deploy/docker-compose.yml` | `0042d4fbf6318fb73ab6645d4243b4dd269c582b97b499b2c29c0fdcdf024998` (11229 B) | `RETAINED_UNVERIFIABLE` |
| 2 | ai-engine (same file as 1) | (as 1) | (as 1) | `RETAINED_UNVERIFIABLE` |
| 3 | backend, ai-engine | `/tmp/opencode/devlog-story-0286-target-images.yml` | `bdfca5d77139bc0bdadbe132b58c944017eae0901ab118f5b95b4c3925e5a4bf` (242 B) | `RETAINED_UNVERIFIABLE` |
| 4 | backend, ai-engine (same file as 3) | (as 3) | (as 3) | `RETAINED_UNVERIFIABLE` |
| 5 | frontend | `/tmp/opencode/devlog-main-4904a20b-images.yml` | `b11d0666664558711618140f8f1bd0db322baf754c23df7478f8788207c7db17` (178 B) | `RETAINED_UNVERIFIABLE` |
| 6 | postgres | `/tmp/opencode/devlog-ai-story-0227/docker-compose.yml` | none (never present at capture) | `UNKNOWN_AT_CAPTURE` |

A byte-identical copy of the file in rows 1–2 exists at a different path
(`/home/ludo/.local/share/opencode/worktree/25d67b/deploy-hotfix-aef835b6/docker-compose.yml`).
It is **not** substituted for the recorded path and is not used to reclassify
the inputs.

Accepted residual limitations (this migration only):

- historical Compose source definitions are not fully reproducible;
- the original PostgreSQL Compose definition is unavailable;
- the historical containers' stored Docker configuration is the available
  operational reference, not independent proof of the original Compose source;
- restarting preserved containers is a possible pre-cutover fallback, but a
  successful restart is not claimed or guaranteed;
- recreating historical containers from the missing Compose files is not an
  assured recovery path.

Not weakened by this exception: identity and fingerprint revalidation, exact
container and image identity checks, complete effective configuration from
Docker, image defaults and approved D-CONFIG dispositions, preservation of the
original containers, images, mounts, Keycloak writable layer and source data,
complete authenticated encrypted backup with representative restore before
target transformation, age tooling and recovery identity custody, and every
security, identity, migration, network, authorization and interruption safeguard.
Unexplained drift, missing authoritative data or unreconciled configuration
still refuse the migration. No missing file may be reported as verified, and the
general provenance policy for supported standalone installations is unchanged.

## Residual risk

Until `release-target`, the recovery-safe containers can be reached from host
processes through their container IPs on the internal network. Accepted under
the trusted-host model. With the key replacement in place, no historical token
or action link verifies there; only tokens minted by the target itself after its
start could be used.
