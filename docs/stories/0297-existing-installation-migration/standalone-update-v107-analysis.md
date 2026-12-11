# Story 0297 — Standalone update to a V107 release: analysis

Status: analysis only. No release, update, or compatibility evidence has been
produced. Story 0297 remains IN_PROGRESS.

## Current state

- The rc.19 installation runs with rc.20 tooling adopted (historical migration
  journal `SUCCEEDED / CUTOVER_COMPLETE`, operation
  `26fa1aefc936401096c44452cfd60c96`).
- The production-like target `target-rc19-0297` is not modified by this work.
- V107 (`project_owner_recoveries`, `project_owner_recovery_changes`, append-only
  triggers) exists on `main` (merge commit `8ffbf207`) but is **not in any
  published release**.

## Why the update cannot be performed yet

1. **No supported V107 release exists.** Releases are published only by the
   release workflow, which requires separate authorization. That authorization
   has not been given.
2. **No compatibility pair covers the transition.** The Story 0296 runbook says
   an accepted compatibility pair must bind the verified source manifest digest,
   all artifact identities, source and target configuration contracts, the
   unchanged secret contract, source and target schema fingerprints, and a
   digest-bound passing test report. The deployment manager returns
   `COMPATIBLE` only for a unique exact source-to-target declaration. The runbook
   states that releases with no proven upgrade pair intentionally return
   incompatible, and that a fresh-database test or semver ordering is not
   upgrade evidence.
3. **Schema-changing forward transitions are unproven** for this installation
   line. The rc.20 tooling adoption on rc.19 is not a supported source pair for a
   V107 target and must not be reused as one without evidence.

Do not invent an upgrade pair. The manager refusing an unproven pair is the
intended behaviour.

## Evidence required before any update

Per Story 0296 (AC03 / AC05 / AC14 style):

- A disposable standalone installation on the **exact source release** (rc.20
  source), populated with synthetic data.
- An upgrade of that disposable installation to the **candidate V107 release**
  through the Story 0296 manager (`deploy.sh preflight` then `update`).
- A digest-bound passing test report and schema fingerprints for source and
  target.
- Preservation proof for each item in the checklist below.
- A release-workflow run that publishes the pair only if that exact evidence
  exists (see the runbook's evidence section).

## Preservation checklist (for the rehearsal and for production)

| Item | How to verify |
|---|---|
| Installation identity (`devlog-<16 hex>`, `.project`) | Unchanged before and after |
| Authoritative data (projects, memberships, stories, decisions, etc.) | Row counts and sampled content unchanged; V107 adds empty tables only |
| Standalone first-project receipt (`standalone_first_project`) | Byte-identical row before and after |
| PostgreSQL data volumes | Backup taken and verified before update; restore path tested |
| Keycloak configuration and identities | Realm export or DB comparison; redirect and web origins unchanged; no user deleted |
| AI Engine credentials and binding | Secret files unchanged; binding still valid; no credential re-issued |
| Operator configuration (`.env`, secret contract) | Digest unchanged; secret contract unchanged |
| Recovery and historical evidence (`.historical-evidence/`, journal) | Copied and digest-checked before and after |
| Workspace data (cloned repos, worktrees) | Unchanged |

## Migration-specific expectations

- V107 is additive: two new tables and two triggers. Its test
  `ProjectOwnerRecoveryMigrationPostgresTest` checks that V1, V54, and V106 data
  survives unchanged and that the audit tables start empty.
- Post-update application rollback is compatibility-sensitive. Do not restart
  an old image against a V107 schema unless its exact declaration covers that
  pair (runbook rule).

## Decisions needed from the operator

1. Authorize release publication of a V107-containing release, or keep the
   project on rc.20 and defer recovery.
2. Authorize the disposable compatibility-evidence campaign on the rc.20 source.
3. Decide whether to stop the disposable rehearsal stack
   `devlog-83496eda407d2733`, which is still running and which this work has not
   touched.

Until (1) and (2) are authorized, the owner recovery command can be run against
the **current** installation only if its schema already includes V107, which it
does not. The recovery therefore waits on the update.
