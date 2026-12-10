# Story 0297 — Operational Architecture Assessment (Installation & Lifecycle)

Status: assessment for review. No implementation, release, migration, or Story 0297 closure is authorized by this document. Decision status is recorded in §11: the principles below are accepted; the mechanisms are proposals. Evidence: repository at `origin/main` `d8fcab19`, PR #337 (`fix/0297-historical-manager-guard`), and the rc.9 → rc.13 operation records. Line references are to `tools/standalone/` unless stated.

## 1. Executive summary

Story 0297 has consumed thirteen release candidates, an interrupted rc.12 operation, an interrupted rc.13 operation, and roughly eight hours of operator time. Each failure was real, and each correction was narrow and correct for its own symptom. The pattern is systemic:

- **Contracts are duplicated, not owned.** Secret-file representation, environment parsing, stage names, and installation identity are each implemented in two to five places (bash, deploy.py, recovery.py, historical_migration.py, maintenance.py). Divergence between them is the most frequent defect class (rc.13 secret LF; rc.11 secret length; rc.10 undefined name).
- **Tests mock the component where the defect lives.** `test_historical_migration.py` has 62 mock sites and `test_historical_workflow.py` has 55. The maintenance guard, the payload plan, and the secret reader were all mocked when their defects were live. Defects therefore reached official releases and live operations.
- **Cross-process behaviour is only exercised live.** The guard decision depends on `/proc` command lines of a parent process; `compose.sh` start paths, `tar` stream semantics, and Keycloak CLI behaviour are only ever observed by running the real system, which costs a release or a production stop.
- **Recovery is conservative but incomplete.** The journal correctly refuses automatic replay after `RESTORE_POSSIBLE`, but there is no read-only reconciliation that proves the actual target state against the journal, so every interrupted operation becomes a manual investigation.
- **Release publication is not idempotent** (rc.9 partial publication; a transient Maven download failure during rc.11).

Recommendation: **do not attempt another migration until the BLOCKING items in §7 are complete.** The most important single item is an integrated local operational rehearsal (§5) that executes the real `migrate-destination` path, including `compose.sh` and the maintenance guard, against disposable resources. Consolidation of the secret/environment contract and removal of process-identity authorization are required before closure, and some are required before the rehearsal can be meaningful.

## 2. Failure-pattern analysis

For each operational failure: the immediate cause, the underlying weakness, why validation missed it, the earliest appropriate detection point, and whether the correction addresses the root or only the manifestation.

| # | Failure | Immediate cause | Underlying weakness | Why validation missed it | Earliest detection | Correction assessment |
|---|---|---|---|---|---|---|
| F1 | rc.9 backup "unexpected failure" with no diagnosis | Exception text was not persisted; only a generic failure was reported | No durable, redacted diagnostics contract for stage failures | Failure path never executed in tests; live-only | Test of the failure path with a forced exception | Root addressed for diagnostics (#328/#329: classification, exception class, origin, secret-free record) |
| F2 | Tar hard links rejected by the strict volume validator (`unsupported filesystem object`) | GNU tar emitted hard-link members; validator rejects link entries | Producer and consumer of the volume stream were never tested together | Stream tests used synthetic entries; mocks hid the real producer | Real GNU tar run against a volume (done manually, rc.10 era) | Root addressed for the contract (#331: `--hard-dereference`; validator unchanged; producer-consumer test) |
| F3 | rc.10 `NameError: credential_key` in the backup payload plan | Undefined name in a rarely executed branch | Standalone tests not run in CI; the plan was mocked | `pyflakes` would have flagged it; not run | Static analysis (seconds) | Root addressed for detection (#332 fix; #333 added pyflakes and the standalone suite to Fast Validation) |
| F4 | Standalone test suite never ran in CI | CI configuration omitted `tools/standalone` | Process gap: test discovery not owned by any gate | — | CI configuration review | Addressed (#333) |
| F5 | `authorize` followed by `migrate-destination` conflict; journal needed closure | Two commands with overlapping authorization semantics | Interface design: authorization is recorded by two commands | Not tested as a sequence | Command-sequence test | Manifestation only: `close-pre-mutation` closes the journal; the overlap remains |
| F6 | Background launch chain lost environment variables | Shell chaining (`cd && … && nohup … &`) | No supervised runner; operator-driven launch | Live-only | Dry run of the launch wrapper | Not addressed; a single script with explicit arguments was used afterward |
| F7 | rc.11 restore blocked: historical `DB_PASSWORD` (6 chars) violates the 64-hex target contract | Source secret does not satisfy target contract | Source-to-target secret representation not checked in preflight; restored role carried the historical password | Only discovered at restore | Preflight (classify source secret against target contract) | Partially addressed: the role is now rotated (#334); the preflight does not yet classify the source secret |
| F8 | rc.11 verification step was meaningless (loopback `trust`) | Release image PostgreSQL trusts loopback | Verification targeted an address that bypasses the auth being verified | Review of the verification logic, not runtime | Runtime check from a non-loopback address | Corrected (fail-closed non-loopback check). **Residual:** the superuser check in Keycloak provisioning is still ineffective under loopback trust (see §3.4) |
| F9 | Transient Maven download failure during rc.11 build | External network | Release build is not retried; publish requires first attempt | — | Release build retry | Not addressed: a fresh dispatch with identical inputs was used |
| F10 | rc.9 publish not idempotent after tag creation (draft and tag blocked fresh dispatch) | Post-`POST` read failure | Publication steps are not resumable against an existing tag and draft | Live-only | Release workflow review | Not addressed; rc.9 was finalized by hand (documented in the handoff) |
| F11 | rc.13 `keycloak-db` rejected (`invalid format`) | Producer writes value + LF (`bootstrap.sh`); reader rejects LF; migration writers emit no LF | Producer-consumer contract not single-sourced; test fixtures wrote values without LF | Fixtures mirrored the wrong representation | Real bootstrap-generated file in a unit test | Root addressed for this contract (#335); other consumers reviewed, one CRLF inconsistency recorded (`deploy.py`) |
| F12 | rc.13 start refused by the maintenance guard (`unresolved historical migration … blocks Compose changes`) | `is_historical_manager` required an absolute script path; the migration was started with a relative path | Authorization by ambient process identity (`/proc` cmdline + ancestry) | Every guard test mocked `is_historical_manager` | Real child process test | Root not addressed: basename fix (#337) removes the defect, but the mechanism is still fragile (see §3.5) |
| F13 | Port overlap between target and historical source (18083/18084) | Target `.env` reuses the source's published ports | Safety relies on stop order, not on a preflight check | Not checked; the migration sequence avoids it | Preflight host-port check | Not addressed |
| F14 | Preflight blocked by a reused backup path and a missing image | Operator reuse of `backups/historical.age`; image not pulled | — | Preflight **did** detect both before any mutation | — | Positive example: preflight blocks early |

**Recurring patterns**

- **P1 Duplicated contracts (F7, F11, F3):** the same rule is coded in several places, and divergence surfaces only at a live run.
- **P2 Mocks at the point of defect (F3, F11, F12, F2):** mocking the component under suspicion removes the only cheap detection.
- **P3 Live-only cross-process behaviour (F2, F6, F8, F12, F13):** defects that depend on processes, subprocess exit paths, or real services can only be observed in production or in a release.
- **P4 Non-idempotent publication and orchestration (F9, F10, F6):** recovery is manual because the steps cannot be replayed safely.
- **P5 Authorization by ambient state (F12, F6):** decisions depend on process identity or environment, not on journaled, verifiable evidence.
- **P6 Late preflight coverage (F7, F13, F8):** checks that could run before any stop are deferred to the live stage.

## 3. Current architecture and weaknesses

### 3.1 Component inventory (relationships)

| Component | Responsibility | Relationships and coupling |
|---|---|---|
| `bootstrap.sh` (bash) | Prepares an installation: writes `.env`, generates `secrets/` | Producer of the secret-file contract (LF-terminated); does not validate |
| `compose.sh` (bash) | Single Compose entry point; reads secrets and exports them | Consumer of secrets (strips LF via `$(<file)`); runs `maintenance.py compose-guard` before every Compose command |
| `maintenance.py` (copied into the install root) | Locks, maintenance state, Compose guard, historical-operation guard | Coupled to `historical_migration.py` by process identity (`/proc`, ancestry) and by lock-file metadata; invoked by `compose.sh` |
| `deploy.py` | Release-side deployment management; `SECRET_CONTRACT`; `env_values` | Duplicates `env_values` (also in `recovery.py`) and the secret contract; CRLF-tolerant reader |
| `recovery.py` | Backup and restore (Story 0295), volume streams, AI store check | Loaded dynamically by `historical_migration.py` (`_recovery_module`, by file path); reads `.env` and secrets separately |
| `historical_migration.py` (5,804 lines) | Story 0297 migration: preflight, stop, backup, restore, Keycloak export/import, target start, validation | 45 subprocess call sites; mixes secret reconciliation, env reconciliation, Docker, PostgreSQL, Keycloak, journal and CLI |
| Operation journal `.historical-migration.json` + `.historical-evidence/<id>/` | Durable stage record and evidence | Written by the migration; read by the maintenance guard; `inspect-operation` reports the stage only |
| `tools/release/*` and `.github/workflows/release.yml` | Release build, manifest, attestations, publication | Release manifest is the anchor for installation identity; publication not idempotent (F10) |
| `fast-validation.sh`, `quality.yml`, `fast-validation.yml` | Local and CI validation | Fast gate: pyflakes plus unit suites; no integrated runtime test of the migration |

### 3.2 Separation of responsibilities

- The migration owns too much: it implements validators, secret reconciliation, PostgreSQL role provisioning, Keycloak conversion, Docker orchestration and the CLI. Its 5,804 lines are a single unit of failure.
- The maintenance guard is correctly outside the migration, but its trust decision reaches back into the migration's process tree. The boundary is implicit.
- Recovery code is reused through dynamic file loading, which couples two Story-level components without a versioned interface.

### 3.3 Duplicated and inconsistent contracts

- **Secrets:** generated in `bootstrap.sh`; validated in `compose.sh` (pattern, LF stripped), `deploy.py` (`rstrip("\n")`, CRLF tolerated), `historical_migration.py` (one LF tolerated, CR rejected) and `recovery.py` (presence only, `strip()` in-container). The rc.13 correction aligned the migration side; `deploy.py` still accepts CRLF while `compose.sh` rejects it.
- **Environment files:** `env_values` in `deploy.py` and `recovery.py`, and an independent rewrite in `historical_migration.py` (`_reconcile_installation_environment`).
- **Stage names and record fields:** `OPERATION_STAGES`, `RECORD_FIELD_STAGES`, and the stage checks in `maintenance.py` are maintained by hand and must agree.
- **Locks:** `_maintenance_lock` in the migration and `flock` logic in `maintenance.py`.

### 3.4 Security-relevant residuals

- **Loopback trust in the release PostgreSQL image.** Loopback is `trust`; non-loopback connections require `scram-sha-256`. Any check that relies on loopback authentication proves nothing about password authentication. The Keycloak provisioning superuser check still uses loopback and is therefore not effective. Status: corrected in PR #339 (merged): every superuser and application-role operation now uses one password-authenticated non-loopback connection that fails closed. This is a correctness and security weakness in the release contract, not only in the migration.
- **Target `devlog-db` after an interrupted restore.** The rotation runs after provisioning; a failure in provisioning leaves the restored role with the historical password while the target's `devlog-db` file holds a new value (rc.12 evidence).

### 3.5 Authorization by process identity

`maintenance.py` grants the recovery-safe start by examining `/proc/<pid>/cmdline`, the lock owner's PID, and process ancestry, and by checking the journal stage. This is the mechanism that refused rc.13. The basename fix is correct for the present form, but it encodes a fragile invariant: any change in how the manager is launched (wrapper, interpreter, module invocation) can silently disable the start path. A process-identity check cannot be made decisive; it is a heuristic over the same user's processes.

### 3.6 Testability and unnecessary dependencies

- Internal mocks dominate the migration tests (62 and 55 sites). Mocks are appropriate for Docker and network boundaries, but here they also replace the component under test (the guard, the payload plan, the secret reader).
- Not realistically exercised by any test: `historical_preflight`, `validate_historical_target`, `verify_target_flyway_from_database`, the CLI dispatch of `migrate-destination`, the compose start path with the guard, the Keycloak `kc.sh` export/import round trip on real data, and the start of target services after cutover authorization.
- Dynamic loading of `recovery.py` by path and the `/proc` checks are unnecessary coupling: both can be replaced by explicit module imports and journaled capabilities.

## 4. Target architecture

### 4.1 Principles

1. **One owner per contract.** Secret representation, environment parsing, stage names and identity are defined once in a small shared Python module (`installation_contract.py`) imported by `deploy.py`, `recovery.py`, `historical_migration.py` and `maintenance.py`. `compose.sh` and `bootstrap.sh` keep their bash implementation but are verified against the shared module by a test that executes them.
2. **Authorization by caller-bound evidence, not by process identity (proposal; mechanism pending approval, §11.4).** The migration writes an operation-bound start capability (operation ID, stage, nonce, token-safety deadline) to the journal before calling `compose.sh`; `maintenance.py` accepts a start only when the journal contains the matching, unconsumed capability. Process checks remain as defence in depth, not as the decision.
3. **Stage contracts are declarative.** Each stage declares: preconditions, evidence it produces, whether it is retryable, the write boundary it crosses, and the recovery action on interruption. The stage table is the single source for the journal, the guard and the reconciliation command.
4. **Preflight checks everything that can be checked before a stop.** Including source secret classification against the target contract, host-port conflicts with the source, loopback-trust policy of the image, and image digests.
5. **Release code and rehearsal code are the same code.** The rehearsal runs the production CLI with a rehearsal identity recorded as such; production refuses that identity (§5.3).

### 4.2 Comparison of options

- **Incremental consolidation** (recommended first step): extract `installation_contract.py`; replace `/proc` authorization with journaled capabilities; add a read-only reconciliation command; add the rehearsal. Reuses the existing journal, evidence, preflight, `recovery.py` stream and restore code, and the Story 0295 tests. Effort: M–L.
- **Substantial restructuring** (split `historical_migration.py` into stage modules, replace the bash `compose.sh` with a Python orchestrator): higher risk during an active migration programme and no evidence that the present stage logic is wrong. Deferred until the rehearsal exists; it can then be done safely against it. Effort: L.

Recommendation: incremental consolidation now; the restructuring is DEFERRED and should be decided after the rehearsal shows which boundaries are actually fragile.

## 5. Validation strategy

### 5.1 Four levels

| Level | Purpose | Resources | Current state | Required change |
|---|---|---|---|---|
| 1. Local development | Logic and contract tests; static analysis | Python, bash, no Docker | Fast Validation Gate (pyflakes, 55 release, 205 standalone) | Add real-process tests for each contract (§5.2) |
| 2. Local operational rehearsal | Execute the real migration path against disposable resources | Local Docker, release images already pulled, synthetic historical Compose project with non-conflicting ports and fixture data | **Absent** | New (BLOCKING) |
| 3. Official release | Provenance, attestations, publication | GitHub Actions, GHCR, attestation | Working; not idempotent (F10) | Idempotent publication; retry of transient build failures (REQUIRED) |
| 4. Authorized production | Real installation, human statements | Production host | Working; each stage requires a statement | Unchanged; rehearsal reduces its failure rate |

### 5.2 Critical paths currently not exercised

- `migrate-destination` CLI dispatch to the stage functions.
- `historical_preflight`, `validate_historical_target`, `verify_target_flyway_from_database`.
- The `compose.sh up` start path with the guard (only the guard predicate is tested, and only with mocks outside the basename fix).
- Keycloak `kc.sh` export and import on real data, and the imported-realm key replacement.
- Volume stream creation and validation at scale (checked manually once).

Each of these becomes a Level 2 scenario; none needs a mock of its own subprocess boundary.

### 5.3 Rehearsal design (no second production installation, no paid infrastructure, no weakened provenance)

- Synthetic historical Compose project: small PostgreSQL, Keycloak and AI Engine fixtures, distinct project name and ports, created on the local Docker daemon. It reuses already-pulled release images.
- Runs the production CLI unmodified (`migrate-destination`, `compose.sh`, `maintenance.py`) against a disposable target directory.
- **Provenance:** the production manifest and attestation checks cannot pass for a locally built tree. The rehearsal therefore uses an explicit rehearsal identity (a distinct `release` value and a rehearsal marker in the journal). Production code paths refuse that identity, and the rehearsal's evidence is marked non-production. This preserves provenance: no release-identity check is removed, only a separate identity is accepted on a path that cannot authorize production work. This design needs review before implementation.
- Scenarios: full success to `TARGET_VALIDATED`; interruption at each stage followed by reconciliation; guard refusal and acceptance; a secret that violates the contract; a port conflict; a restore failure. The scenarios reuse the existing fixtures in `test_historical_*`, executed as real processes.

### 5.4 Mock policy

- Keep mocks for Docker daemon calls that are slow or external, for network, and for time.
- Do not mock: `maintenance.py` decisions, secret reading and writing, `compose.sh` argument handling, journal transitions, or the migration CLI dispatch.

## 6. Recovery and interruption strategy

### 6.1 Stage classification

| Stage group | Examples | Retry | Evidence required before retry | Never automatically replayed |
|---|---|---|---|---|
| Read-only | `preflight`, `verify-stopped`, `inspect-operation` | Yes | None (re-run is the evidence) | — |
| Pre-mutation | `AUTHORIZED`, `SOURCE_STOPPED`, `BACKUP_VERIFIED` | Only after closure (`close-pre-mutation`) and a fresh operation | Journal closed; target storage proven empty | Automatic continuation |
| Source stop and restart | `stop-source`, manual `docker start` | Stop: re-verify identity. Restart: target fenced, no authoritative write | `verify-stopped` result | Restart without fence proof |
| Backup | `backup-operation` | New backup after any source restart | Fresh stop, fresh backup | Reuse of a backup after the source has run |
| Restore into target volumes | `RESTORE_POSSIBLE` → `SOURCE_RESTORED` | No | Target storage reset (new target) | Any replay |
| Keycloak export | `KEYCLOAK_EXPORT_POSSIBLE` | Only from a re-verified stopped source with a new export | Fresh stop and export | Replay onto a previously imported database |
| Keycloak import | `KEYCLOAK_IMPORT_POSSIBLE` | Only if the target database is proven empty | Database inventory | Replay after any import began |
| Target start | `TARGET_START_POSSIBLE` | Only after the token-safety deadline; never before | Journal deadline and key-replacement proof | Start without deadline proof |
| Flyway, validation | `FLYWAY_POSSIBLE`, `TARGET_VALIDATED` | No | — | Automatic re-run |
| Cutover | `CUTOVER_AUTHORIZED`, `CUTOVER_COMPLETE` | No | New human statement | Any automation |

### 6.2 Interruption handling today

- Before `RESTORE_POSSIBLE`, failures close as `FAILED_PRE_MUTATION` after re-proving that target storage is empty; the source is left stopped for the operator. This is correct.
- From `RESTORE_POSSIBLE` onward, failures become `INTERRUPTED`, `retryOrRollbackAuthorized: false`, and `OPERATOR_RECONCILIATION_REQUIRED`. The journal refuses automatic action. This is correct but leaves every interruption to manual investigation.
- `inspect-operation` reports the last proven stage. It does not prove the actual state of target volumes, roles, or databases.

### 6.3 Required recovery capability

A read-only **reconciliation** command that compares the journal with the actual state (target volumes, role credentials against the secret contract, Keycloak database inventory, source container identity and state) and produces a classified report: safe-to-restart-source, safe-to-retry-stage, must-start-new-operation. It must not mutate, and it must produce the same report on re-run (idempotent). This is the smallest change that would have answered the rc.13 question directly.

### 6.4 Reuse of verified intermediate results

- A verified backup can be reused as evidence of the procedure but **not** as input to a new migration after the source has run (freshness).
- A restored target is not reusable: it carries partially written state and a credential mismatch (§3.4).
- Historical source restart is safe only with target fencing and identity verification (as performed twice).

## 7. Prioritized remediation plan

Effort: S (hours), M (1–3 days), L (1–2 weeks). Classification: BLOCKING (before another migration attempt), REQUIRED (before Installation & Lifecycle closure), DEFERRED (later comprehensive audit).

| # | Item | Class | Effort | Depends on | Acceptance criteria |
|---|---|---|---|---|---|
| 1 | Caller-bound start authorization replacing `/proc`-based authorization for the recovery-safe start (mechanism per §11.4; the journaled capability is a candidate, not mandated) | BLOCKING (proposal, pending design approval) | M | — | Guard accepts only the matching, unconsumed capability; relative, absolute and wrapped invocations behave identically; a process without a capability is refused; tests use real processes |
| 2 | Local operational rehearsal (Level 2) covering the full migration path to `TARGET_VALIDATED` on synthetic resources, with the rehearsal identity design of §5.3 reviewed | BLOCKING | L | 1 | Scenario passes end-to-end with the production CLI and real `compose.sh`; interruption at each stage yields the documented journal state; no production identity accepted on the rehearsal path |
| 3 | Loopback-trust remediation: make superuser and authentication checks use a non-loopback, password-authenticated path, or remove the reliance on loopback | BLOCKING | M | — | Keycloak provisioning superuser check exercised over a password-authenticated path; rehearsal demonstrates a refused wrong password |
| 4 | Preflight compatibility: classify source secrets as supported transformations or real incompatibilities, and classify host-port overlap with the historical source as sequential reuse (released by the stop before target start); only a listener that is not the historical source blocks | BLOCKING (revised: a short historical secret that is rotated is supported, not a failure; expected sequential port reuse is not an unconditional failure) | S | — | Covered by executable tests: short historical `DB_PASSWORD` is not rejected; source-held port is `SEQUENTIAL_SOURCE_REUSE`; foreign listener is `BLOCKED_LISTENER`. Implemented on branch `fix/0297-contracts-preflight` (merged in PR #339) |
| 5 | Single shared contract module (`installation_contract.py`) for secret representation, environment parsing and stage names, imported by all Python consumers; bash consumers verified by an executing test | REQUIRED | M | — | No duplicate `env_values`; `deploy.py` CRLF behaviour matches `compose.sh`; stage-table test fails when journal, guard and contract disagree |
| 6 | Read-only reconciliation command (§6.3) | REQUIRED | M | 2 | Same report on re-run; classifies the rc.12 and rc.13 states correctly from existing evidence (test vectors) |
| 7 | Mock reduction for migration and guard tests (§5.4) | REQUIRED | M | 2 | No mock on the guard, secret reader/writer, journal transitions, CLI dispatch; inventory listed in the assessment is covered by real-process tests |
| 8 | Idempotent release publication and transient-failure retry in the release build | REQUIRED | M | — | Re-running publication after a post-`POST` read failure resumes without a new tag; a transient download failure is retried within the same run; no change to attestation requirements |
| 9 | Supervised launch for long operations (a single script, explicit arguments, logs and exit status recorded) | REQUIRED | S | — | No shell chaining for migration launches; launch wrapper test covers environment propagation |
| 10 | Reduce the `authorize` / `migrate-destination` overlap (single authorization path, or documented sequence with a test) | REQUIRED | S | — | One command records authorization; sequence test covers the closure path |
| 11 | Split `historical_migration.py` into stage modules; replace the bash `compose.sh` orchestration with Python | DEFERRED | L | 2, 6 | Decided after the rehearsal shows the actual fragile boundaries |
| 12 | Comprehensive installation audit (code coverage targets are explicitly not a criterion) | DEFERRED | L | — | Later audit |

## 8. Explicit criteria for resuming Story 0297

Story 0297 may resume (a new migration attempt, against a new target, with its own preflight and human statement) only when all of the following hold:

1. The first remediation package (contracts, preflight compatibility, password-authenticated verification; §7 item 4 as revised) is merged and the Fast Validation Gate passes on merged `main`. The journaled start capability is a proposal and is not a precondition until its design is approved (§11).
2. The Level 2 rehearsal (item 2) passes its full scenario set on the merged code, with the evidence recorded in the handoff.
3. The rc.13 and rc.12 journals are preserved, and the rehearsal has reproduced the rc.12/rc.13 interruption points with the documented outcomes.
4. The release identity for the next release has been decided by a human, and the release is not published without a separate authorization.
5. A new backup path, a new target path and a new preflight are produced; no reuse of an interrupted target or backup.
6. A human issues the migration authorization statement for that preflight.

## 9. Explicit architectural acceptance criteria for epic closure

Installation & Lifecycle is closed only when:

1. A successful, fully rehearsed migration on a Level 4 installation has completed with no manual data repair.
2. Every contract in §3.3 has a single owner, and a test fails on any divergence.
3. No start authorization depends on process identity alone, and the start path is bound to the caller by a mechanism approved under §11.4. The journaled capability is one candidate; it is not mandatory by this criterion.
4. Each stage declared in §6.1 has its retryability and evidence requirements implemented and tested; the reconciliation command reports the state of each interrupted scenario.
5. Loopback-trust and superuser checks are exercised over a password-authenticated path.
6. Release publication is idempotent and transient build failures are retried, with attestations unchanged.
7. Mock inventory for the migration and guard is reduced as in item 7, and the critical paths in §5.2 are exercised by Level 1 or Level 2 tests.
8. The duplicated-contract, process-identity and launch-chaining weaknesses are recorded as resolved, with evidence, or explicitly accepted by a human.
9. The DEFERRED items are either scheduled in the comprehensive audit or accepted by a human.

## 10. Preserved evidence

- Journals and evidence: `~/devlog-standalone/rc12-target/.historical-migration.json`, `~/devlog-standalone/rc13-target/.historical-migration.json`, and their `.historical-evidence/` directories.
- Backups: `~/devlog-standalone/backups/historical.age` (rc.11), `historical-rc12.age`, `historical-rc13.age`.
- Failure records: `failure-import-keycloak-cd2ec1f19fa3.json` (rc.12), `failure-import-keycloak-da5e22356768.json` (rc.13).
- Logs: `~/devlog-standalone/logs/migrate-rc12.*`, `migrate-rc13.*`.
- Nothing in this assessment authorizes deletion or cleanup of these records.

## 11. Decision status and caller-binding analysis (2026-12-10)

### 11.1 Accepted architectural principles

These were accepted in review and constrain all later work:

- Targeted consolidation, not a rewrite. Reuse existing reliable components.
- Contracts, preflight and security validation come before a rehearsal.
- Distinguish supported transformations from real incompatibilities (for example, a short historical secret that is rotated is supported).
- Expected sequential port reuse is not an unconditional failure.
- PostgreSQL superuser and password verification must use a password-authenticated connection.
- Disposable rehearsal identity is kept strictly separate from trusted production provenance. No production bypass is controlled by a configurable rehearsal marker.
- Authorization must be demonstrated to bind to the caller before a mechanism is implemented.
- Fail closed; explicit human authorization for every stage that mutates state.
- Read-only reconciliation compares observed state with journaled state without modifying source or target.

### 11.2 Proposed mechanisms (not approved)

- The journaled start capability (§4.1, §7 item 1).
- The shared `installation_contract.py` module (§4.1, §7 item 5).
- The rehearsal design and its Level 2 scope (§5.3).
- The read-only reconciliation command (§6.3, §7 item 6).
- The BLOCKING / REQUIRED / DEFERRED classification of §7 is a proposal. Only the first remediation package is approved for immediate work, and no other BLOCKING item is mandatory until the architectural decision is recorded.

### 11.3 First remediation package: status

Merged into `main` as PR #339 (merge commit `eed23ceb`):

- `deploy.py` secret reader aligned to the canonical contract (one optional LF, CRLF and extra terminators rejected). Before: CRLF and double-LF were accepted. Now: rejected.
- `compose.sh` secret readers reject extra trailing terminators. Before: double LF was accepted. Now: rejected.
- Producer-consumer tests (`test_secret_contract.py`) run the `bootstrap.sh` generation loop verbatim and check it with `deploy.py`, `compose.sh` (extracted `read_secret`) and the historical reader. They cover canonical, unterminated, double-LF and CRLF forms.
- Superuser, ALTER and verification operations share one password-authenticated, non-loopback psql script that fails closed (exit 3). Tested against fake `hostname` and `psql` binaries.
- Preflight classifies host ports: `SEQUENTIAL_SOURCE_REUSE`, `BLOCKED_LISTENER` or `FREE`. Only a foreign listener blocks. Tested with a recorded `/proc/net` fixture.
- A short historical `DB_PASSWORD` is not rejected by reconcile (test added).

Validation: Fast Validation Gate passes (55 release tests; 213 standalone tests, against 202 on `origin/main`).

Not verified: a live preflight with a real port overlap, and the superuser path against a real PostgreSQL instance. Both need the Level 2 rehearsal or a real run.

### 11.4 Caller binding: demonstration and alternatives

Demonstration. An unrelated same-user process whose argument vector is `python3 -c … historical_migration.py migrate-destination` is accepted by `is_historical_manager` (guard-fix code, returns `True`). The check binds to argument strings, not to authorization.

Consequence. A journal entry with an unconsumed nonce is readable by any process running as the same user, so it is not proof that the caller is the authorized manager. The current check and any journal-only capability both rely on same-user trust.

Alternatives (decision pending):

1. **Keep argv/ancestry checks (status quo, with the basename fix in PR #337).** Smallest change. Fragile to launch changes; not proof of authorization.
2. **Scoped trusted invocation boundary.** The migration is the only caller that may start the target, through a dedicated helper that the guard recognises by a value only the helper holds (for example, a file descriptor inherited from the manager's maintenance lock, validated by its inode and held by a process whose executable is the verified tooling). Stronger than argv, still same-user.
3. **Signed capability with a separate key.** An HMAC over the operation ID, stage and nonce, with a key outside the journal. Strongest against journal tampering, but it adds a per-installation secret and a new contract. Rejected for proportionality unless the threat model changes.
4. **Move the start into the Python orchestrator (no guard path needed for internal calls).** Larger change; deferred until the rehearsal shows the boundary.

Threat model (same-user host, as in the existing trust model): accidental `compose.sh up` during a migration (refused by every alternative); replayed or stale start (refused by consumption and expiry in 2 and 3); start for another operation (refused by operation ID in 2 and 3); a hostile same-user process (not defended by any alternative; out of scope).

Recommendation for review: alternative 2 as the next step, with a rehearsal scenario that launches the manager through the real command form and a negative scenario with an impostor process. No mechanism is implemented until this is approved.
