# Story 0297 — rc.19 release recommendation

Status: recommendation only. rc.19 is NOT published. Story 0297 remains IN_PROGRESS.

## Consolidated correction

- Integrated revision: `cc6f78b0` (merge of PR #349, head `22868973`).
- PostgreSQL collation correction: Keycloak database created from `template0`; collation state classified read-only on the running source before shutdown; btree dependents verified after restore with `amcheck` before any role or database is created.
- All required checks passed on the exact head `22868973` before merge: Fast Validation Gate, Maven Tests and JaCoCo, Frontend Unit Tests and Build, Frontend E2E, AI Engine Locked Image Runtime Smoke, AI Engine Provider-Free Tests, All Quality Checks Passed. No review comments or reviews were open.

## Validation evidence

- Local fast gate: exit 0, 83.7 s wall (55 release tests, 365 standalone tests).
- Disposable PostgreSQL from the pinned digest: catalog SQL, template0 vs template1 refusal reproduction, amcheck transaction rollback.
- Restored-volume copy of the fenced target: 92 required btree indexes passed amcheck.
- Real `preflight` on a fresh disposable target (installation `devlog-6702797770f78512`): verdict `PREFLIGHT_BLOCKED`. Collation section: no blocking entries.

Limit, stated as is: the full preflight did NOT return `PREFLIGHT_READY`. The only verdict-determining blocker is the official tooling provenance check, which correctly refuses the unreleased tooling. This is not a defect in the PostgreSQL correction.

## Remaining material blockers for rc.19

Only items that prevent a safe rc.19 migration path:

1. **Official tooling provenance.** rc.19 must be built by the release pipeline from `cc6f78b0`, so that the official gate can reconcile the executing tooling with the verified release. Without it, the preflight on any official target stays blocked. Blocked until rc.19 is published by the user's decision.
2. **Recovery identity and backup destination on the real target.** These prerequisites were not exercised, because they need the real rc.19 target configuration. The verified historical backups exist (`historical.age`, `historical-rc12.age`, `historical-rc13.age` in `/home/ludo/devlog-standalone/backups`). The rc.19 preflight must still check the recipient and destination.
3. **Stopped-source checks.** These require the source to be stopped, which is inside the migration window. They cannot be pre-validated.
4. **Interrupted rc.18 journal.** `target-rc18-0297/.historical-migration.json` has `outcome: INTERRUPTED` and must stay as is. The rc.19 target must be a fresh installation path, never this journal's target.

## Not blockers for rc.19 (Phase 10 scope)

CI redundancy, change-based selection, caching, Build Once Promote Many, and the PREPARING abandonment procedure are recorded in [phase-10-ci-cd-assessment.md](phase-10-ci-cd-assessment.md). They are acceptance topics and do not block rc.19. The PREPARING abandonment gap is noted for the next iteration: an interrupted preparation is handled manually for now.

## Preserved (do not touch)

- Historical source compose project (`devlog-postgres`, `devlog-keycloak`, `devlog-backend`, `devlog-frontend`, `devlog-ai-engine`), still running.
- Fenced rc.18 target: network `devlog-e6df4f18492ea9c8_default` and exited container `devlog-e6df4f18492ea9c8-postgres-1`.
- Interrupted journal `target-rc18-0297/.historical-migration.json`, outcome `INTERRUPTED`.
- Verified historical backups in `/home/ludo/devlog-standalone/backups`.
- Unrelated five-container environments `devlog-83496eda407d2733` and `devlog-c97e68c899b9decc`.

## Explicit non-actions

- No rc.19 publication.
- No production migration retry, cutover, or source shutdown.
- No MCP reconnection.
- No full rehearsal relaunched.

## Decision needed from the user

Authorize the rc.19 release build from `cc6f78b0` (publication is outward-facing and requires explicit approval).
