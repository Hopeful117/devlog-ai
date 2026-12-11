# Story 0297 — Standalone update to a V107 release: analysis

Status: analysis only. No release, update, or compatibility evidence has been
produced. Story 0297 remains IN_PROGRESS.

## Current state

- The **active runtime release is rc.19** (`target-rc19-0297/.active-release` =
  manifest `61ebfb51547370718e75cf1415a6be70cfd6360dc9a89774c2691f9ba19bc881`,
  `releaseVersion` v0.4.0-rc.19, schema V106).
- rc.20 (manifest `1526ce3f0713422bbb10fbb9e953a38cc5b3e493d9648460b7786fcdbfe20998`)
  was adopted as **reconciliation tooling only**. It did not replace the active
  application release.
- The historical migration journal is `SUCCEEDED / CUTOVER_COMPLETE` (operation
  `26fa1aefc936401096c44452cfd60c96`).
- The required compatibility transition is therefore **rc.19 (V106) → new release
  containing V107**.
- Both shipped manifests declare `upgradeCompatibility.pairs: []`. No published
  pair covers any upgrade, including rc.19 → V107.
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
   line. The rc.20 tooling adoption is not an application release and is not a
   source for a V107 target; the source is rc.19 and must be proven as such.

Do not invent an upgrade pair. The manager refusing an unproven pair is the
intended behaviour.

## Evidence required before any update

Per Story 0296 (AC03 / AC05 / AC14 style):

- A disposable standalone installation on the **exact source release rc.19**
  (manifest `61eb…`, schema V106), populated with synthetic data.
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
   installation on rc.19 and defer recovery.
2. Authorize the disposable compatibility-evidence campaign on the rc.19 source.
3. Decide whether to stop the disposable rehearsal stack
   `devlog-83496eda407d2733`, which is still running and which this work has not
   touched.

Until (1) and (2) are authorized, the owner recovery command can be run against
the **current** installation only if its schema already includes V107, which it
does not. The recovery therefore waits on the update.

## Focused validation completed (local, disposable data)

| Check | Result |
|---|---|
| `ProjectOwnerRecoveryMigrationPostgresTest`: V1, V54, V106 data, then V107; existing project, membership, and receipt unchanged; audit tables empty; append-only enforced | Passed |
| `ProjectOwnerRecoveryCommandPostgresTest` (new): `plan` then `apply` through `ProjectOwnerRecoveryCommand.invoke` on a real database; only the selected membership moves; re-apply reports `Already applied` | Passed |
| `ProjectOwnerRecoveryCommandTest`: identity refused before database access; digest and membership required; installation and issuer mismatch refused | Passed (3) |
| `ProjectOwnerRecoveryPostgresTest`: service-level preservation, stale plan, conflict, rollback, idempotence | Passed (8) |
| `test_owner_recovery_wrapper`, `test_historical_migration`, `test_local_candidate`, `test_candidate_guard`, `test_maintenance`, `test_deploy`, `test_recovery`, `test_operation_reconciliation` (`python3 -m unittest`) | Passed (200 tests across these suites) |
| Manager refuses an unproven pair (empty `upgradeCompatibility.pairs`) without reading or mutating runtime | Covered by `test_deploy` |

Not run here: a full disposable rc.19 installation upgraded to a V107 release
through the manager. No V107 release bundle exists, so there is no target to
upgrade to. The evidence above covers the migration, the data-preservation
contract, and the recovery behaviour on a real PostgreSQL 17 schema built from
V1, V54, V106, and V107.

## Proposed release procedure (requires separate authorization)

1. Merge this branch to `main` (done for the command; this PR adds the analysis
   and the command-level test).
2. Authorize a release candidate from `main` that contains V107. The release
   workflow produces the artifacts, manifest, and provenance attestation.
3. Run the candidate-upgrade campaign defined in the Story 0296 runbook:
   pinned official schema-v3 source rc.19 (manifest `61ebfb51…`, V106) on a disposable target,
   upgraded to the candidate. Preserve the checklist above. Bind source and target
   schema fingerprints, the unchanged secret contract, and a digest-bound passing
   test report.
4. Publish the exact pair only if that evidence exists. The runbook says the
   workflow publishes no pair otherwise.
5. Only then can the deployment manager return `COMPATIBLE` for rc.19 → candidate
   on the production installation, through `deploy.sh preflight` and `update`.
   Production is not touched before that.

## Supported candidate source contract (schema-v3 correction)

- Candidate validation accepts an official **schema-v2 or schema-v3** standalone
  source (`SUPPORTED_SOURCE_SCHEMAS` in `tools/release/candidate_upgrade.py`).
  Every source is pinned by the exact SHA-256 of its `release-manifest.json`, and
  must pass digest, release-identity, bundle, and full manifest validation.
- Schema support is not upgrade compatibility. A pair is supported only when its
  declaration is backed by observed passing evidence bound to the exact source
  and target identities. An empty pair list authorizes no update.
- Schema v1 and unknown schemas are refused. Legacy v1/v2 installed tooling still
  rejects v3 manifests.
- `bootstrap-controls` remains a legacy migration for Story 0293 installations
  that predate the lock, and accepts only a schema-v2 source. Installations on
  schema-v3 controls do not run it.
