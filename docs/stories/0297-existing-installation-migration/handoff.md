# Story 0297 — Engineering Handoff

**Purpose:** durable handoff for continuation by Claude. This records the
implementation and evidence available in the Story 0297 worktree; it does not
accept the Story or authorize any operational action.

## Project and Story Identity

- Project: DevLog AI, repository `Hopeful117/devlog-ai`.
- Canonical Story: [story.md](story.md), Story 0297 — Existing Installation
  Migration.
- Canonical DevLog Story UUID: `cb1e6e7e-b5a7-410e-9d53-ecb498c7926c`.
- Approved/base revision: `9171c4efcd608fe98f0bfe073f54ee874d080593`.
- Implementation branch: `docs/phase-09-existing-installation-migration`.
- Initial worktree HEAD equals the approved base and `origin/main`:
  `9171c4efcd608fe98f0bfe073f54ee874d080593`.
- Local implementation checkpoint (contains the implementation and handoff):
  `991c2bfb9f63211c2723bde13918f2b6bf68a8fd`. A later handoff-only metadata
  commit, if present, does not replace this checkpoint.
- Story lifecycle: **IN_PROGRESS**. Human approval and implementation
  authorization were recorded for 2026-12-08. Operational maintenance,
  backup/migration, release publication, MCP reconnection and cutover each
  remain separately authorized scopes.
- Relevant governing context:
  - ADR-089, Installation & Lifecycle, remains **DRAFT**; Story 0297 does not
    accept or change it.
  - Story 0292: release identity, provenance and verification contract.
  - Story 0293: official standalone distribution and the accepted
    `v0.4.0-rc.3` evidence/waiver.
  - Story 0294: MCP lifecycle safeguards and operational runbook.
  - Story 0295: authenticated backup, independent key custody and fresh
    destination recovery.
  - Story 0296: maintenance lock, operation recording and deployment guards.
  - Roadmap position: Phase 09, Existing Installation Migration.

The Story’s local status block records DevLog context as
`PROVIDER_INCOMPLETE_RESPONSE`, stale and truncated, task
`d4409cd2-032c-4cdc-9fe5-18ec61b9398c`. A later OpenCode checkpoint reported a
same-key resume failure for task/snapshot
`682caa47-8b9c-4556-a6f5-eeee6b3f2f67`, operation
`da1b3d66-21b4-44ef-9ca2-09d625ad235d`, resolved revision
`9171c4efcd608fe98f0bfe073f54ee874d080593`. These records differ; both report
unusable/incomplete context. Do not silently reconcile their task identifiers.
The canonical Story and current repository are the usable sources.

## Product and Engineering Objectives

Installation & Lifecycle is an **enabling initiative**. Agent Response Quality
is the next primary product priority. The goal is one bounded, operator-invoked
migration of the observed historical installation to a positively identified
Story 0293 standalone destination—not a general migration framework or a
supported-updater claim.

Continue at a pace that protects authoritative user data and credentials,
preserves engineering quality, and uses proportionate validation. Reuse
accepted evidence rather than repeating successful campaigns. Keep synthetic
and disposable evidence distinct from operational evidence. No implementation
result by itself authorizes touching the active installation.

## Current Implementation

The worktree changes at the approved base are all traceable to Story 0297. They
were already present as uncommitted Story work before this handoff. No staged
changes or separate unrelated edits were found. Existing Story 0295 recovery
and Story 0296 maintenance/release files are modified only for the Story 0297
reuse and safety requirements.

Pre-checkpoint Git inventory:

- Modified tracked: `docs/roadmap.md`,
  `tools/release/build_deployment_manager.py`,
  `tools/release/test_release.py`, `tools/standalone/README.md`,
  `tools/standalone/bootstrap.sh`, `tools/standalone/maintenance.py`,
  `tools/standalone/recovery.py`, `tools/standalone/test_maintenance.py`,
  `tools/standalone/test_recovery.py`.
- Untracked Story files: `backend/src/test/java/com/hopeful117/devlogai/historicalmigration/HistoricalV105ToV106FlywayIntegrationTest.java`,
  `docs/stories/0297-existing-installation-migration/story.md`,
  `docs/stories/0297-existing-installation-migration/handoff.md`,
  `tools/standalone/historical_migration.py`,
  `tools/standalone/test_bootstrap_preparation.py`,
  `tools/standalone/test_historical_migration.py`.
- No generated test artifacts are in the repository status. The temporary
  evidence directories are listed under “Existing Validation Evidence” and
  must remain outside Git.

### Implemented mechanisms

- `tools/standalone/historical_migration.py`
  - `collect_descriptor`, `descriptor_from_inspect`, `write_descriptor`:
    read-only, redacted Docker/Compose source identity and private descriptor.
  - `verify_stopped`, `verify_no_external_mount_users`: source identity,
    stopped-service and shared-mount-user preconditions.
  - `backup_historical`, `verify_historical_file`: source-bound authenticated
    archive capture and verification using Story 0295 recovery primitives.
  - `restore_historical_volumes`: fresh target-volume checks and restoration of
    PostgreSQL, AI Engine and workspace volumes, with volume snapshots and
    journal stages.
  - `export_historical_keycloak`, `import_historical_keycloak`,
    `keycloak_export_inventory`, `keycloak_export_difference_report`,
    `compare_keycloak_exports`: exact-image offline Keycloak conversion and
    redacted fail-closed inventory comparison.
  - `new_operation_record`, `advance_operation_record`,
    `mark_operation_uncertain`, `inspect_operation`: private monotonic
    source/target-bound journal and read-only interruption inspection.
  - `start_historical_target`, `verify_operation_flyway`: recovery-safe
    PostgreSQL/Keycloak/AI/Core start without frontend and journal-bound V106
    Flyway history/checksum check.
  - CLI subcommands include `inventory`, `verify-stopped`, `backup-historical`,
    `verify-backup`, `restore-volumes`, `export-keycloak`, `import-keycloak`,
    `start-target`, `verify-flyway`, and `inspect-operation`.
- `tools/standalone/bootstrap.sh`: `install … --prepare-only` verifies its
  normal release inputs, extracts the bundle, creates a fresh installation
  identity/configuration and records preparation; it creates only a uniquely
  named labeled Docker network and four empty labeled volumes. It does not
  start services or execute Flyway. The path is not contained in published
  `v0.4.0-rc.3`.
- `tools/standalone/maintenance.py`: validates the historical journal and
  blocks ordinary Compose changes and standalone backups while an operation is
  unresolved. Only narrowly identified recovery-safe starts are allowed.
- `tools/standalone/recovery.py`: uses root-managed persistent `age` and
  `age-keygen` from supported system paths; enforces same-directory
  installation/version policy. Existing authenticated backup behavior remains
  the recovery foundation.
- `tools/standalone/README.md`: preparation, age/recovery-kit requirements,
  historical helper limits and Keycloak procedure. Its password-grant and
  successful authorization-code/Core evidence wording was reconciled during
  handoff.
- `tools/release/build_deployment_manager.py` and
  `tools/release/test_release.py`: include and contract-test the helper as a
  manager resource.
- `backend/src/test/java/com/hopeful117/devlogai/historicalmigration/HistoricalV105ToV106FlywayIntegrationTest.java`:
  actual Flyway migration-history replay and representative preservation test.
- `docs/roadmap.md` and `docs/stories/0297-existing-installation-migration/story.md`:
  Phase 09 registration and current canonical AC evidence matrix.
- `tools/standalone/test_historical_migration.py`,
  `test_bootstrap_preparation.py`, `test_maintenance.py`, and `test_recovery.py`:
  focused fixture, fail-closed, recovery, journal and preparation coverage.

### Incomplete integration

These are component/helper interfaces, not yet one coherent authorized
operator workflow. In particular:

1. There is no single command that validates authorization and then sequences
   source quiescence, backup, full backup verification, fresh restore, Keycloak
   conversion, controlled target start, validation and terminal reporting.
2. The current restore path creates its migration journal after backup
   verification. The explicit operation authorization/journal boundary must
   precede backup execution, as required by AC07.
3. There is no complete effective configuration reconciliation or full
   logical-preservation inventory for Core, AI stores/keys, workspaces,
   authorization and Keycloak.
4. Journal support includes target validation and cutover stages, but a
   complete target validation/cutover workflow and separate cutover
   authorization are not implemented. Do not add a cutover action that could
   open traffic implicitly.
5. `maintenance.py` recognizes a `migrate-destination` manager process name,
   but `historical_migration.py` does not currently register that CLI command.
   Reconcile this seam when designing the bounded workflow; do not assume the
   absent command exists.
6. The preparation-only verified-release path has local test-double evidence,
   not a real external-attestation/real-Docker end-to-end CLI campaign.

## Architecture and Approved Decisions

Preserve the decisions already recorded in the canonical Story; do not reopen
or broaden them:

- Sequential same-host execution. No mandatory parallel installation
  campaign, second host, VM or paid infrastructure.
- Historical source and destination have separate identities, projects,
  networks, volumes and configuration. Never transform historical storage
  in-place or mount it writable as target storage.
- Capture one source-bound authenticated encrypted backup, preserving source
  containers, images, H2 state, data, configuration and recovery inputs.
- Fully verify backup/decryption/member integrity and representative fresh
  destination recovery before data migration or activation.
- Operational `age` and `age-keygen` must be the supported persistent,
  root-managed pair in a trusted system path. The private recovery identity is
  operator-supplied and held under separate custody; the independently verified
  recovery kit must work without the worktree or active installation.
- Convert Keycloak from a protected copy using the exact supported offline
  H2 export / PostgreSQL import path; do not copy H2 files into PostgreSQL or
  substitute bootstrap realm JSON. Preserve identities, credentials, clients
  and Core authorization.
- Keep a durable, monotonic migration journal. Ambiguity after a write means
  inspect/reconcile; never blindly retry, auto-rollback, restore in place or
  clean up.
- Fail closed on unknown identity, configuration, migration, recovery,
  credential, release or runtime state.
- Require explicit maintenance/backup/migration authorization and separate
  cutover authorization. Story implementation approval is not either.
- Do not delete the source or verified backup. No dependency on development
  worktrees, `/tmp`, agent sessions or temporary operational resources.
- Do not introduce new architecture, generic framework or ADR status change.

## Existing Validation Evidence

The latest recorded test run was on the uncommitted Story 0297 worktree based
on `9171c4efcd608fe98f0bfe073f54ee874d080593`; the local checkpoint includes
the new preparation CLI test and reconciled evidence text. No successful
campaign is being repeated for this handoff.

| Evidence | Provenance and exact available command/location | Limits |
|---|---|---|
| 83 standalone tests | From the repository root: `python3 -m unittest discover -s tools/standalone -p 'test_*.py' -q`. Result: 83 passed. Sources: `tools/standalone/test_*.py`. | Automated tests/fixtures; do not interpret as operational migration. |
| 29 release-contract tests | From `tools/release`: `python3 -m unittest -q test_release.py`. Result: 29 passed. | Release contract test suite only, not an official release publication. |
| Python/shell/diff checks | `python3 -m py_compile tools/standalone/historical_migration.py tools/standalone/test_bootstrap_preparation.py`; `bash -n tools/standalone/bootstrap.sh`; `git diff --check`. | Syntax/whitespace checks, not behavioral acceptance. |
| Historical authenticated backup/archive verification | Synthetic source/identity/archive cases in `tools/standalone/test_historical_migration.py`, reusing Story 0295 `recovery.py`; real `age` CLI was used in disposable tests after upstream v1.2.1 Linux/amd64 archive verification. | Synthetic/disposable, not a backup of the live installation. No operational backup was made. |
| Fresh-volume restore | `restore_historical_volumes` tests and authenticated synthetic archive fixtures in `tools/standalone/test_historical_migration.py`; validates fresh target volumes and leaves services stopped. | Test-harness Docker/subprocess evidence, not an actual live recovery. |
| Actual empty Docker preparation | Prior disposable Docker exercise invoked the preparation primitive with a synthetic installation identity; created only labeled network/four empty volumes, recorded IDs and no service/Flyway start. | Resources were cleaned. No durable raw Docker log or full real attestation-backed install output remains. |
| Preparation-only CLI | `test_install_cli_prepare_only_with_verified_fixture_and_mocked_services` in `tools/standalone/test_bootstrap_preparation.py`; uses valid generated v2 manifest/bundle and the real local manifest/bundle/extraction path. | GitHub attestation and Docker are deterministic test doubles. Not genuine external attestation verification or a real-Docker full CLI run. |
| Flyway V1–V105 → V106 | `backend/src/test/java/com/hopeful117/devlogai/historicalmigration/HistoricalV105ToV106FlywayIntegrationTest.java`; actual PostgreSQL 17 Testcontainers/Flyway replay, checksums/history, representative project and membership preservation and V106 behavior. | Integration fixture, not a restored production database. The prior execution’s exact shell command was not retained in the available evidence. The project-standard focused command is `./backend/mvnw -pl backend test -Dtest=HistoricalV105ToV106FlywayIntegrationTest`; do not claim that exact invocation was recorded. |
| Keycloak H2 → PostgreSQL | Disposable Keycloak 26.0.8 source/target conversion on an internal-only Docker network; authorization-code login succeeded for a synthetic user on both with the same OIDC subject. A target-issued token returned Core HTTP 200 for a synthetic owned project and 404 for an existing unowned project. | Synthetic identity and authorization cases only. Does not prove all historical identities, credentials, memberships, revocations or data preservation. Raw exports, tokens and probe outputs were cleaned; only redacted conclusions in the Story/README remain. |
| Persistent dependency policy | `test_recovery.py` tests the persistent executable resolver, same-directory `age`/`age-keygen`, version floor and rejection of ambient PATH/temp tools. | Host did **not** receive a persistent system install. `age` was absent from the trusted system path at assessment; verified binaries remained under the temporary evidence directory below. |

Temporary evidence still present at handoff (not repository files): the
worktree itself `/tmp/opencode/story-0296-analysis`; disposable prior
Story 0296 validation directories `/tmp/opencode/story0296-validation.txSd3C`
(about 274 MiB), `/tmp/opencode/story0296-validation.restart-proof`
(about 274 MiB), `/tmp/opencode/story0296-validation.changed-ai`
(about 236 MiB); `/tmp/opencode/story0297-age-verified` (about 8.3 MiB,
verified tool material); and `/tmp/opencode/story0297-release-check` (about
8 KiB). The validation directories contain fixture installs, `.env`/secret
files and large encrypted `.age` artifacts; treat them as sensitive. Do not
copy them into Git or delete them during continuation without the owner’s
direction. Disposable Keycloak exports, probe files and Docker test resources
from Story 0297 were cleaned; their raw field-level evidence is no longer
available.

The original DevLog services remained running throughout the Story 0297
implementation; no service restart, live migration, backup, cutover or MCP
reconnection was performed.

## Keycloak Unresolved Differences

The comparison is intentionally strict. The retained redacted evidence records
the complete **available categories** below, but the original JSON-pointer
report and source/target export values were not preserved. Therefore exact
per-client paths, scalar values and list members are **not available** and must
not be fabricated.

| Difference category | Source → destination as retained | Version and known semantics | Why still blocking / next investigation |
|---|---|---|---|
| Default-valued attributes | Source omitted/default representation → destination emitted an explicit default-valued attribute (exact paths and values not retained). | Both sides were Keycloak 26.0.8 in the disposable conversion. An explicit default may be behaviorally equivalent only if that exact attribute’s version-specific default and context are established. | No blanket ignore. On a protected repeatable export, retain only redacted JSON paths plus scalar source/destination values; trace each exact attribute to Keycloak 26.0.8 source and test effective behavior. |
| Protocol-mapper claim defaults | Source mapper omitted some fields → target export added claim/default fields; exact mapper IDs, paths and values not retained. | Mapper defaults can affect tokens/claims; syntactic omission is not proof of same emitted claims. | Identify mapper/provider and exact field/value on both exports. Verify exact-version provider default and compare representative issued ID/access tokens and Core claim interpretation before narrowly normalizing. |
| Post-logout redirect attribute | Target difference includes `post.logout.redirect.uris` value `+`; source-side exact representation and client/path identity were not retained. | Keycloak upstream describes `+` as inheriting the client’s valid login redirect URIs for post-logout redirects ([upstream issue #10135](https://github.com/keycloak/keycloak/issues/10135)). Keycloak 26.0.8 `RedirectUtils` validates redirects against the provided allow-list; exact source and target effective allow-lists were not retained. | This may change the set of accepted logout destinations and is security-sensitive. Keep blocking. On protected copies, identify exact client, source/target `redirectUris`, post-logout config and run positive/negative logout redirect probes against both exact-version instances. Do not equate absence with `+`. |
| Policy/composite list ordering | Same reported policy/composite list category, reordered between exports; exact paths, members and order not retained. | Some Keycloak collections may be set-like; that is field-specific and cannot be generalized to all JSON arrays. Composite membership affects authorization semantics. | Recover exact list paths and entries, inspect Keycloak 26.0.8 model/import/export handling, and prove ordering is immaterial for those fields only. Keep ordered comparison elsewhere. |

The upstream primary source already consulted includes Keycloak 26.0.8
`services/src/main/java/org/keycloak/protocol/oidc/utils/RedirectUtils.java`,
Keycloak 26.0.8 Server Administration Guide, and upstream issue #10135. The
exact source/target export report is gone; a fresh evidence capture is needed
before any normalization. Do not weaken `compare_keycloak_exports` or change
the fail-closed comparator based on these categories alone.

The earlier HTTP 400 password-grant probe is **not** evidence of unusable
preserved credentials: the bundled `devlog-core` client has
`directAccessGrantsEnabled: false`. The correct synthetic authentication
evidence is the successful authorization-code flow on both instances with the
same subject. Do not retry the prohibited/disabled grant and do not overstate
the synthetic result.

## Remaining Implementation

These are unfinished authorized Story tasks, separate from deferred
operational evidence:

1. **Resolve Keycloak semantics first.** Start with
   `tools/standalone/historical_migration.py`:
   `keycloak_export_difference_report` and `compare_keycloak_exports`, then
   the Keycloak import/export tests in
   `tools/standalone/test_historical_migration.py`. Obtain a protected copy of
   the prior redacted report if available; otherwise make a narrowly scoped
   disposable export only if needed. Record exact paths/values without secrets.
   Do not repeat the successful whole conversion/login campaign unless a
   specific proposed normalization invalidates that evidence.
2. **Build one bounded operator-invoked migration workflow.** First inspect
   `historical_migration.py:main`, `backup_historical`,
   `restore_historical_volumes`, `export_historical_keycloak`,
   `import_historical_keycloak`, `start_historical_target`,
   `verify_operation_flyway`, and `tools/standalone/maintenance.py`. Reuse these
   functions, Story 0295 `recovery.py`, Story 0296 locking and compose guards,
   and the existing journal. Add no second archive or recovery mechanism.
   Implement explicit operation authorization before backup; bind source,
   selected verified target, backup-set identity and journal before first
   mutation; sequence stop/check → backup → full verify → fresh restore →
   Keycloak conversion/comparison → controlled start → Flyway/data checks.
   Failures/uncertainty must retain the journal and block automatic retry,
   rollback, in-place restore and cleanup. Keep cutover a separate explicit
   authorization. Ensure no path starts normal frontend/public traffic.
3. **Finish configuration and preservation reconciliation.** Reuse
   `descriptor_from_inspect` and `reconcile_historical_secrets`; map effective
   source/target settings and prove provider credential bytes/key, required
   identity/authorization configuration, PostgreSQL/SQLite logical inventories,
   workspace paths/content and declared exclusions. Keep values redacted.
   Unknown or ambiguous settings block.
4. **Complete journal-bound validation and focused failure coverage.**
   Reconcile the `migrate-destination` process-name/CLI mismatch. Add tests only
   for new workflow boundaries and relevant failures: authorization refusal,
   invalid source/release/backup, Keycloak mismatch, partial restore/start,
   Flyway uncertainty and interrupted stage. Do not run a new campaign of
   already successful tests.
5. **Establish release readiness.** Bind the exact selected official immutable
   release to the historical source/schema/configuration evidence. Do not
   assert compatibility from matching tags or migration version. Determine if
   the migration helper must be in a new official artifact; if so, use a
   separately authorized legitimate release campaign, real attestations and
   independent verification. Never manufacture an upgrade pair.
6. **Prepare for operational review only after evidence supports it.**
   Resolve AC01–AC07/AC12 implementation evidence first. AC08–AC11 require
   later operational authorization and must remain UNKNOWN until actually
   evidenced. No Story completion or cutover by Claude.

## Acceptance Criteria

The full canonical wording remains in [story.md](story.md), under “Acceptance
criteria.” Do not edit or weaken it. Current status in the canonical Story’s
“Implementation evidence status” table:

| AC | Current status |
|---|---|
| AC01 | **PARTIAL** — source identity/stopped checks exist; full effective configuration, stores and external writers remain. |
| AC02 | **PARTIAL** — real V1–V105 → V106 fixture replay; installed source checksums and official release/helper compatibility remain unverified. |
| AC03 | **PARTIAL** — encrypted archive and fresh restore mechanisms/tests plus actual empty-storage Docker evidence; external attestation/real-Docker full CLI path, live backup, complete inventory and persistent host prerequisites remain. |
| AC04 | **PARTIAL — BLOCKED** — synthetic Keycloak auth/subject/Core checks passed, but realm configuration comparison still finds unresolved differences; complete preservation is unproven. |
| AC05 | **UNKNOWN** — no complete redacted effective configuration before/after comparison. |
| AC06 | **PARTIAL** — stop/shared-mount checks exist; writers, capacity, isolation and actual sequential operation remain. |
| AC07 | **PARTIAL** — journal/guards exist; coherent operator workflow, target validation and cutover authorization path remain. |
| AC08–AC10 | **UNKNOWN** — no isolated OpenCode client, official JAR observation, supervisor event or operational reconnect evidence. |
| AC11 | **UNKNOWN** — no actual migration, target validation or cutover. |
| AC12 | **PARTIAL** — 83 standalone and 29 release-contract tests pass; complete preservation, operational and MCP/cutover failures are not covered. |

No separate Story 0297 `acceptance-report.md` currently exists. The canonical
Story matrix is the acceptance evidence record; avoid duplicating it. Story
0293 and 0296 acceptance reports remain linked inputs, not replacements.

## Release and Operational Requirements

- Operational Acceptance (ADR-090 D19): every operations transition must verify the installed version against
  its own authenticated manifest, not against the inventory of the running code. An operations release is
  acceptable for production only when the official ops-1 transition regression (`InstalledOps1Test` in
  `tools/standalone/test_operations.py`) passes on the exact revision published, and the published archive
  was acquired and verified through `bootstrap.sh fetch-operations`.

- `v0.4.0-rc.3` was the first evaluated target. Its manifest SHA-256 is
  `ff8a194015ca0122c2b1d6c1abc7f2ff5624d7f7535457cd52eab754b3891b9a`.
  It is an official v2 release with Keycloak 26.0.8/PostgreSQL 17.12 and
  V1–V105 application migrations; it contains no Story 0297 migration helper.
- Story 0292 policy requires manifest, immutable artifacts and genuine
  attestations independently verified. The test-double attestation used for
  the new local CLI test is not a release proof.
- Story 0296’s deferred genuine v3 target manifest, full manager package,
  compatibility report and artifacts remain a separate applicable release
  requirement. Do not publish solely for Story closure and do not create an
  unsupported historical compatibility pair.
- Publication, maintenance/backup/migration and cutover/MCP reconnection are
  distinct later authorizations. Story implementation authorization grants
  none of them.
- Proposed operation remains sequential on the existing host: complete
  source/config/resource preflight and writer fencing; stop the historical
  source; create and fully verify authenticated backup; restore to fresh
  separate destination storage; perform Keycloak conversion and preservation
  checks; run only controlled recovery-safe target startup and validation;
  obtain separate cutover authorization before changing entry points.
- Keep source and backup. Before any new authoritative target write, source
  return is only considered after fencing target and confirming source
  integrity. After a new target write, no automatic source restart or in-place
  restore; reconcile/recover into fresh storage. Never infer rollback from an
  image change. No automatic destructive recovery, source deletion, frontend
  activation or MCP reconnection.

## Environment and Tooling

- Current working tree is under `/tmp/opencode/story-0296-analysis`. This is a
  temporary worktree path; the local checkpoint commit is required to make the
  implementation independent of that path. Current branch is
  `docs/phase-09-existing-installation-migration`.
- Story assessment recorded Docker Engine 29.1.3, a shared active daemon,
  limited available memory, overlapping host ports, a historical hybrid
  worktree-backed deployment, and `age` absent from a trusted persistent
  system path. Recheck operational conditions only under later authorization.
- Age tools verified for disposable tests were under
  `/tmp/opencode/story0297-age-verified`; they were not installed into the
  persistent host system paths. Do not mistake them for an operational
  dependency install.
- Required operational tools include supported `age` and `age-keygen` in the
  same root-managed persistent system directory, Docker/Compose, Python, the
  selected verified release and operator-held recovery identity. Never put
  credentials/recovery identity in source, handoff, test output, temp release
  artifacts or Git.
- DevLog context and Context7 limitations are recorded above. Context7 returned
  “Monthly quota exceeded”; exact-version Keycloak upstream source/docs and
  repository evidence were used instead. No external documentation lookup
  overrides the canonical Story or current code.

## Recommended Resume Point

1. Read this handoff and canonical `story.md`; confirm branch tip and clean
   committed checkpoint before editing.
2. Resolve the Keycloak diff inventory without weakening the comparator.
3. In parallel where safe, inspect `historical_migration.py:main` and the
   backup/restore entry points to design the single operator workflow and
   pre-backup authorization journal boundary.
4. Reconcile configuration/preservation and journal stages, then add only
   focused tests for newly integrated behavior.
5. Re-run only affected validation, update the Story’s AC table and prepare an
   evidence-based operational-review report. Do not claim Story completion.

**First code location:** `tools/standalone/historical_migration.py`, starting at
`main()` and its CLI parser; trace the existing journal creation in
`restore_historical_volumes()` back to `backup_historical()` to fix the
authorization-before-backup boundary. For Keycloak, begin at
`keycloak_export_difference_report()` / `compare_keycloak_exports()`.

### Ready-to-use Claude resume prompt

> Resume authorized Story 0297 implementation from the local checkpoint on
> branch `docs/phase-09-existing-installation-migration`. Read
> `docs/stories/0297-existing-installation-migration/story.md` and
> `docs/stories/0297-existing-installation-migration/handoff.md` first; use the
> Story’s implementation evidence table as canonical acceptance status.
> Continue only the already approved implementation scope; no new
> architectural approval is required for those existing decisions. Prioritize
> the unresolved Keycloak semantic differences, then complete the bounded
> operator workflow, configuration/preservation checks, journal transitions
> and focused failure coverage as described in the handoff. Reuse successful
> evidence and do not repeat campaigns without a change that invalidates them.
> Preserve all work. No live installation changes, live backup/migration,
> service restart, MCP reconnection, cutover, release publication, push, merge
> or Story completion. Keep operational authorization, source/backup retention,
> fail-closed recovery and separate cutover authorization intact.

## Continuation 2026-12-09 (Claude) — implementation ready for operational review

Base: checkpoint `586cfe54`; changes are uncommitted in the worktree of
branch `claude/resume-devlog-story-0297-0392a0` (fast-forwarded from the
checkpoint). The canonical Story's "Implementation evidence status" and
"Release requirement" sections were updated; the AC wording was not.

- **Keycloak resolved.** Fresh disposable 26.0.8 round trip (repository realm +
  synthetic user, `--network none`/internal network, memory-limited): 57 strict
  differences in six categories, each traced to 26.0.8 source and handled by
  the version-bound `keycloak-26.0.8-default-materialization-v1` profile in
  `keycloak_effective_realm`. Strict mode and all other differences still
  block. Synthetic exports retained at the `/dev/shm/kc0297.*` path recorded in
  `/tmp/kc0297-scratch-path`; containers, network and generated passwords
  were removed. Keycloak 26.0.8 source files used are under `/tmp/kc2608src`.
- **Workflow.** `preflight` → `migrate-destination --authorize STATEMENT`
  (authorize → stop-source → backup-operation → restore → export/import
  Keycloak with pre-Flyway inventory → start-target → verify-target-flyway →
  validate-target) → `authorize-cutover` → `release-target`;
  `close-pre-mutation` for failures before any target write.
- **Defects fixed.** Fingerprint used runtime `NetworkSettings.Ports`
  (cleared on stop); restore refused the volumes created by
  `--prepare-only`; restore created the journal after backup; operation-bound
  Flyway relied on operator-supplied history/SQL (removed, now read from the
  target database and Core image).
- **Human decisions pending.** (1) Dispositions for the 90 live settings that
  the target cannot express, or a release that supports them. (2) Release
  publication authorization (`rc.3` lacks the bundle files). (3) Later
  maintenance/migration and cutover/MCP authorizations.
- **Validation.** 107 standalone + 29 release-contract tests; py_compile,
  `bash -n`, `git diff --check`. Not re-run: the Flyway Testcontainers replay
  (no backend change).

### Continuation 2026-12-09 (b) — release expresses historical settings

Uncommitted on top of `bee37ec5`. `compose.yaml` passes 29 optional settings
as `${KEY:-default}` (defaults equal `application.properties` /
`ai-engine/app/core/config.py`, guarded by a contract test) and six provider
API keys from optional `secrets/` files read by `compose.sh`. Ambient values
are unset, and recovery-safe mode forces providers and credentials off.
`config.example` and `SECRET_CONTRACT` are unchanged: their digests gate the
supported upgrade path (`candidate_upgrade.py`, `deploy.py`).
`CHATGPT_OAUTH_STORE_PATH` is fixed to `/data/ai-oauth.sqlite3`; the
target's relative default would have ignored the restored OAuth store.

Migration maps these keys exactly (`setting:` / `optional-secret:`), appends
absent `.env` keys, blocks unrepresentable values and pre-existing provider
secret files. The private disposition file was regenerated outside Git:
53 keys, previous version kept as `*.v1-89.json`. The live read-only
classification is `CONFIGURATION_RECONCILED`.
Validation: 116 standalone + 54 release tests, `docker compose config` render
with synthetic values, `bash -n`, py_compile.

### Post-integration review 2026-12-09 (main `53606799`)

PR #318 integrated the implementation, so older entries mentioning
uncommitted changes or 90 unsupported settings are superseded (90 → 89 after
`SPRING_PROFILES_ACTIVE`; now 36 mapped + 53 dispositions). Re-verified
read-only: the 53 are all equal in effect to the target. Six of the seven
previously labelled "not read by the target Core" are in fact consumed: Spring
4.1 legacy relaxed binding was verified with the real jar, the AI Engine and
the JVM read the others, and their values equal the target defaults.
`DEVLOG_MCP_HUMAN_CONFIRMATION_SECRET` is inert in Core.

The Keycloak revoked-token exclusion needs a start-time safeguard (see the
Story risks). Release proposal: `v0.4.0-rc.4` from authorized `main`. DevLog
preflight failed (`PROVIDER_INCOMPLETE_RESPONSE`, projection stale at
`9171c4ef`).

### Pre-rc.4 security correction 2026-12-09

Keycloak revocation safety is implemented. The source stop journals
`sourceStoppedAt`. The offline conversion reads `MAX(REVOKED_TOKEN.EXPIRE)`
from the isolated H2 copy, using the exact image with `--network none`
(verified against a disposable 26.0.8 H2). It journals `tokenSafetyDeadline`
with evidence `keycloak-token-safety.json`. `start-target` and the Compose
guard refuse before the deadline, and the journal stays at `KEYCLOAK_IMPORTED`.
The conversion fails closed on SMTP-configured realms, because consumed action
tokens could be reused. Disposition records D-CONFIG and D-KEYCLOAK are in
`dispositions.md`, pending acceptance. Validation: 125 standalone tests; no
earlier campaign was repeated, because the correction only adds a read and a
time gate.

### Keycloak disposition and maintenance preparation 2026-12-09

D-KEYCLOAK is revised to a target-only key replacement in every realm,
including `master`: new providers are added, then every imported key provider
is disabled. Both historical assumptions stay UNKNOWN. Current source SMTP:
none in either realm (read-only H2 copy, deleted).

- Recovery kit: `~/devlog-recovery-kit/v0.4.0-rc.4`.
- Inventory: fingerprint unchanged; D-CONFIG bindings valid for rc.4.
- Procedure and rc.4 limitations: `maintenance-procedure.md`. The two
  limitations are no structural gate before normal startup, and local host
  reachability of internal networks.

Not ready for maintenance authorization yet.

### Key-replacement correction 2026-12-09 (authorized)

`import_historical_keycloak` now imports a private copy in which every
imported realm key provider is disabled and replaced by a generated provider
of the same type. Providers with imported key material fail closed. After the
import, the identity comparison excludes key providers, and
`verify_keycloak_key_replacement` requires exactly the planned change. The
evidence digest `keycloakKeyReplacementSha256` is journaled at
`KEYCLOAK_IMPORTED`. `start-target` and the Compose guard refuse without it.

- Exact-image check: 4 `master` providers disabled and replaced; served JWKS
  shares no key ID with the source.
- Standalone tests: 130.
- The migration target becomes the next release; `rc.4` stays published but
  is not used.

### Phase 10 — Operational Acceptance: durability incident (2026-12-09)

**Incident.** After a host restart, the historical source's Compose inputs
under `/tmp/opencode/…` were gone. The source fingerprint changed
(`827e4571…` → `de24dfd1…`), which stalled D-CONFIG. The fingerprint was
rebound (PR #322) after confirming that service settings, environment key
names, mounts, ports and identities did not change. Nothing was restored
from temporary paths.

**Correction (branch `fix/0297-transient-compose-identity`).** The defect was
the identity model, not the restart itself: the source fingerprint bound Compose
file locations, working directory and file modes that the host restart
removed from `/tmp`. Version 2 inventories bind Compose and environment-file
content digests only, and block when an input is absent. The legacy capture
`827e4571…` is adopted with `inventory --retain-from`, which reproduces it
exactly. Its inputs are classified explicitly. Five Compose inputs under
`/tmp/opencode/…` are `RETAINED_UNVERIFIABLE`: their digests were captured, but
the files are absent, so their content cannot be reverified. One Postgres
Compose input is `UNKNOWN_AT_CAPTURE`: it was already absent at capture. The
remaining 22 inputs are present and match their captured digests. This is
development evidence only: no operational migration, acceptance or release is
implied.

**Requirement before closing the Installation & Lifecycle initiative.** The
final standalone installation must:
- depend on no temporary directory for persistent resources;
- depend on no development repository, Git worktree or agent session;
- keep its deployment configuration and required executables across host
  restarts;
- keep a stable, verifiable installation identity;
- support maintenance, updates and recovery without the original development
  environment.

**Assessment (repository and host evidence, not a campaign).**
- Persistent state lives in Docker named volumes (`postgres-data`,
  `keycloak-data`, `ai-data`, `core-workspaces`), in `secrets/` and in the
  installation root (`releases/`, `.active-release`, `.project`, `.env`).
  None of it is under `/tmp`, a worktree or an agent path.
- Runtime uses of `/dev/shm` are transient only: key staging, export and
  work directories, which the code clears afterwards. Temporary files are
  acceptable under the requirement.
- Services use `restart: unless-stopped`. After this boot, the source
  containers came back without intervention, which confirms restart behaviour.
- Executables: `age`/`age-keygen` are root-owned in `/usr/local/bin`;
  Docker is persistent. The GitHub CLI needed by `bootstrap.sh` is not yet
  installed persistently (it is 2.45.0; ≥ 2.49 is required). This is an
  installation prerequisite, not a runtime dependency.
- The recovery kit lives under `~/devlog-recovery-kit/`, outside worktrees.
  Its identity is generated by the operator and kept separately.

**Defect to correct before initiative closure (not in this migration).**
Migration preflight binds the historical source to the paths of its Compose
inputs, which may be temporary. The inventory should record the content of
those inputs (digest) in the operator-held descriptor and in the backup
evidence, so a restart or cleanup cannot change the identity. This is a
distributed change and needs its own authorization. It is not implemented
here.

**Operator decision pending.** Authorize a Phase 10 change that keeps the
historical source's Compose inputs with the operation evidence, or accept the
current binding for this migration only.

### rc.6 operational readiness (2026-12-10)

> **Historical evidence.** This section records the state at rc.6. It does not
> supersede the current operational requirements: the active tooling release is
> `v0.4.0-rc.9`, and the Phase 10 sections below and in `docs/roadmap.md`
> (including mandatory architectural acceptance) govern further preparation.

**Release.** `v0.4.0-rc.6` is published from source `f3f1a0672bddcabed438e8e2cae30fdc5fe8e6d6`
(run `48431425929`). The manifest is v3, the five files and three images carry
release-build attestations, the compatibility report is empty, and the deployment
package contains the rc.6 `historical_migration.py` byte-identical to `main`.

**Verified tools (persistence checked 2026-12-10).**
- `age` v1.2.1 in `/usr/local/bin`, root-owned, present across restarts.
- Docker 29.1.3 (`docker` and `containerd` enabled) and Compose v2.40.3.
- Python 3.12.3 at `/usr/bin/python3`.
- `~/.local/bin` is on PATH through `~/.profile`.
- `gh` at `/usr/bin` is 2.45.0 and too old for `bootstrap.sh` (requires ≥ 2.49).
  The verified replacement is gh 2.106.1, whose release tarball SHA-256 is
  `1bbab1a7006c882dcfb729ea48dd592958b0a681b38da26692018f941955266d`; the
  installed binary's SHA-256 is `d7c84653fee9e492ca7da25ba8619635e9d7b6d6d7ce3f1f0e0dea67bb61675c`.
  It must be installed persistently under `~/.local/bin` (not `/tmp`).

**Recovery kit.** `~/devlog-recovery-kit/v0.4.0-rc.6` holds `recover.sh` and
`recovery.py`, byte-identical to the signed bundle inventory and to the rc.5 kit,
plus `release-manifest.json` and `KIT-PROVENANCE.json`. It contains no private identity.
The recovery identity is not yet generated; it is an operator action in separate custody.

**Historical source.** The official rc.6 tooling adopted the legacy descriptor
with `inventory --retain-from`, producing a 0600 descriptor. The fingerprint is
`827e4571437b3149230447ff63746881a34eeaf767e8d4515d0b516707a98522`, and the
classification is 22 `PRESENT_VERIFIED`, 5 `RETAINED_UNVERIFIABLE` and 1
`UNKNOWN_AT_CAPTURE`. The D-CONFIG target-contract blobs (`compose.yaml`,
`application.properties`, `config.py`, `logging.py`, `interaction_trace.py`) are
unchanged between the recorded commit and rc.6. No disposition acceptance is recorded.

**Blocker.** Preflight requires a prepared target directory (`bootstrap.sh install … --prepare-only`).
It has not been created.

**Deferred release-engineering improvements.**
- Maven download from `repo.maven.apache.org` inside BuildKit failed transiently
  in two of three `v0.4.0-rc.6` attempts (`wget: Failed to fetch`). Add retry or a mirror
  and pin the download checksum.
- Re-running a failed release run reports `success` while the build, attest and publish
  jobs are skipped because they only run on attempt 1. Make the workflow fail, or
  require a fresh dispatch, when attempt 1 is not the one publishing.
- `historical_migration.py` maps a missing target directory to "unexpected failure;
  operation state must be reconciled". Report the missing prerequisite explicitly.

## Phase 10 — Release rc.9 partial publication and recovery (2026-12-10)

- **Release:** `v0.4.0-rc.9` from `35933d07d52e64b7ae6b84f6e6af3185a2f52479` (main after PR #329). The run was dispatched twice: run `48452810838` failed in the MCP test job on a transient Maven download, before publish; run `48453873458` built and attested all seven subjects, then failed in the final publish step with `gh: Not Found (HTTP 404)`.
- **State after the failed run:** the tag `v0.4.0-rc.9` existed at the exact source SHA; draft `476081791` held the six staged assets, unpublished.
- **Diagnosis:** the 404 was not reproduced. The only unguarded read after the tag-creation `POST` is an immediate read of that tag or of the draft; the script has no retry for either. Read-after-write lag is the most likely cause but is not proven.
- **Verification before finalization (read-only):** the six staged assets match the API digests and the manifest; the five file subjects and the three image subjects verify with `gh attestation verify` against the release-build predicate, the release workflow and source `35933d07`.
- **Finalization:** the existing draft was published as a prerelease (same body, `make_latest=false`) without rebuilding, re-attesting, or creating a tag or draft. Anonymous metadata, tag, downloads (byte-identical to staged), jar checksum, attestations, and the migration provenance reconciliation all pass.
- **Release-engineering defect (to consolidate in Phase 10):** the publish path is not idempotent after tag creation. A post-`POST` read failure leaves a tag and draft that block a fresh dispatch (`check_tag_absent`) and gives no automatic resume. Proposed minimal path: make the finalization steps resumable against an existing tag at the same SHA and an existing verified draft, with bounded retries on read-after-write reads, and a readback before each irreversible step. No general workflow refactor is proposed.
- **Not authorized and not performed:** migration, backup, source stop, active-installation change, cutover, disposition approval, Story 0297 completion.

## Phase 10 — rc.12 import failure, source restart, secret-file contract and recovery assessment (2026-12-10)

- **Authorized run:** `migrate-destination` for `rc.12` (target `devlog-d0fd9b25cac49810`, release manifest `1a59b97f…`, preflight `66b43bf7…`, backup `backups/historical-rc12.age`). The run stopped the historical source, wrote the backup, restored the source data into the target volumes (`writeBoundary: RESTORED_SOURCE_DATA`), completed the Keycloak export (`KEYCLOAK_EXPORTED`) and then failed at `import-keycloak` with exit status 1. Failure evidence: `failure-import-keycloak-cd2ec1f19fa3.json` (classification `MIGRATION_BLOCKED`, `secretValuesReported: false`). No retry or resume was performed.
- **Failure cause (producer-consumer contract defect):** `_read_installation_secret` rejected any LF, but `bootstrap.sh` writes every secret as `openssl rand … > file`, i.e. value plus one LF. The migration's own writers (`reconcile_historical_secrets`, optional secrets) wrote the value with no LF. The two sides disagreed, and no test exercised the reader with a real bootstrap-generated file; the workflow fixtures wrote values without an LF, which masked the defect.
- **Canonical contract established:** a secret file is the value followed by exactly one LF, as produced by `bootstrap.sh`. `compose.sh` (`read_secret`, `read_optional_secret`, via `$(<file)`) and the Postgres image entrypoint (`file_env`, via `$(< file)`) strip that LF and accept it. `deploy.py` (`read_text().rstrip("\n")`) accepts it. The unterminated form already written by reconcile is also accepted by the consumers, so the reader accepts either form and rejects any other LF, CR or NUL.
- **Correction (branch `fix/0297-secret-file-contract`, not committed):** the reader accepts exactly one optional trailing LF and reads raw bytes (universal-newline `read_text` had silently accepted CRLF, which `compose.sh` rejects); the migration writers now emit the canonical LF form. Regression tests in `BootstrapSecretFileContractTest` execute the real generation loop extracted verbatim from `bootstrap.sh`; three of them fail on `origin/main`. Fast Validation Gate: 55 release and 202 standalone tests pass, pyflakes clean.
- **Bounded consumer review (findings, not changed here):** `deploy.py` accepts `\r\n` (its `read_text` normalises CRLF before `rstrip`), while `compose.sh` rejects a carriage return. This is an inconsistency in release-verification tooling and needs a release-tooling change, so it is recorded rather than altered in this correction. `recovery.py` (`Path(...).read_text().strip()` for the in-container credential key) is lenient but does not create a mismatch.
- **Target state after the failure:** the target was never started and has no containers or volume users. Its volumes hold the restored source data. `secrets/devlog-db`, `devlog-service-auth`, `devlog-credential-encryption` and `embedding-api-key` were rewritten by reconcile at 06:04 local, but `rotate_restored_database_role` (called at `historical_migration.py` after `_provision_target_keycloak_database`) never ran, so the restored `devlog` role still carries the historical password and the target's `devlog-db` does not authenticate to it. The target files were not edited manually and remain preserved with the journal, backup and failure evidence.
- **Source reconciliation and restart (authorized conditional restart):** `verify-stopped` returned `SOURCE_STOPPED_IDENTITY_MATCHED` with the source fingerprint unchanged. The restart preconditions in the README were met (target fenced, no new authoritative write, `release-target` never run). The five historical containers were started by exact descriptor container ID in dependency order (postgres, keycloak, ai-engine, backend, frontend). Health afterwards: backend liveness and readiness `UP`; frontend HTTP 200 on 18083; postgres, keycloak and ai-engine healthy. The source is live again and has accepted writes since the backup, so the backup no longer represents its current state.
- **Recovery architecture assessment:**
  - *Journal:* `KEYCLOAK_EXPORTED`, `IN_PROGRESS`, `retryOrRollbackAuthorized: false`. Existing controls forbid resuming from this checkpoint; the assessment does not add an automatic resume.
  - *Backup reuse:* the backup is valid evidence of the restore procedure but is not a valid input for a new migration once the source has run: its consistency and freshness guarantee is bound to the stopped state at `sourceStoppedAt`. Reusing it would weaken source freshness.
  - *Restored target volumes:* partially prepared, with a secret/role mismatch and no authorised recovery path that preserves the journal boundary; reusing them would bypass the boundary.
  - *Conclusion:* a complete new migration is necessary. The smallest safe path is: fix published in a release that carries the corrected tooling (identity reconciled), a fresh destination path, a new stop of the source, a new backup, a fresh preflight and a new explicit authorization. That path needs a release (rc.13) and is not started here.
- **Limitations still open:** the loopback-trust superuser check in Keycloak provisioning is not effective (only the superuser flag is checked); real bodies of `historical_preflight`, `validate_historical_target`, `verify_target_flyway_from_database` and the CLI dispatch are not executed by the test suite; the seven stopped-source checks require a real stop.
- **Not performed:** commit or push of either branch, rc.13 publication, new migration, cutover, target secret edits, deletion of the target, backup or journal.
- **Epic status:** Story 0297 remains open. This section is evidence for the Phase 10 architectural acceptance and does not declare acceptance.

## Phase 10 architectural acceptance items (recorded 2026-12-12)

- **Mandatory: local candidate validation without external registry writes.** The rc.22 to rc.23 rehearsal could run only after the candidate images were pushed to GHCR under the staging tag `run-9297001-1`. Candidate OCI archives cannot be loaded into the classic overlay2 store, and the candidate checks compare against ghcr digest references. The architecture must validate local candidates without remote writes.
- Verified OCI-to-runtime image identity (manifest digest to loaded runtime image) without substituting mutable tags.
- Early Buildx and infrastructure prerequisite checks (the `OCI exporter is not supported for the docker driver` failure surfaced only after a long build).
- Artifact reuse between runs, with explicit provenance.
- Identical migration and preservation guarantees between local and CI validation.
- Deployment package dependency completeness and explicit execution contracts: the rc.23 deployment-manager package does not contain `operations.py`, which its `deploy.py` loads from the same directory, so it cannot run standalone. Its execution contract must name the selected operations layout, and the package must be complete or refuse explicitly.
- Documentation and installed entry-point consistency: the runbook names `tools/standalone/deploy.sh`, but an installed root has no `deploy.sh`. The selected manager is `operations/<selected manifest digest>/deploy.py`. Documentation and the installed entry points must agree.
- Preflight sequencing and early compatibility assessment: the selected ops-4 manager refused rc.23 only at preflight ("does not declare this application release"). Operations-target compatibility should be checked before the release is published or the operator is asked to approve, not discovered at preflight.
- Accurate distinction between lock metadata and actual lock ownership: `.standalone-maintenance.lock` contents (PID) are informational and were stale, while `flock` ownership is the real signal. Acquisition rewrites the metadata. Operator and documentation wording must not treat PID text as proof of a held lock.
- Durable recovery-kit maintenance: the rc.23 kit at `/home/ludo/devlog-recovery-kit/v0.4.0-rc.23` was built from verified official artifacts with provenance. It is on the same host and disk, so independent physical storage remains UNCONFIRMED. Older kits (rc.4–rc.8) are not a current recovery kit.
- Deterministic prerequisite validation (story 0297 correction, 2026-12-12): capability checks are deterministic and pipefail-safe; the release preflight and the installer share one gate (`require_gh_attestation_flag`); genuine missing capabilities are distinguished from command execution failures; validation failures produce actionable diagnostics; the validation infrastructure has regression coverage (`tools/standalone/test_attestation_capability.py`). Local and CI prerequisite checks must share equivalent behaviour.
- Strict separation of non-production candidate evidence (for example `devlog-compatibility-v0.4.0-rc.23.json` produced locally) from official production provenance.
- **Mandatory: PostgreSQL least-privilege role model (story 0297, 2026-12-12).** Historical installs created the application role as the initdb superuser (`POSTGRES_USER=devlog`), so `devlog` was SUPERUSER and could alter the identity table, the cluster and the keycloak database. The required model is `devlog` NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS, the keycloak database not connectable by PUBLIC, and the postgres maintenance database owned by `devlog_bootstrap`. Operations implements it as `deploy.py harden-roles` (operator confirmation, maintenance lock, fresh verified backup, transactional apply, verified postcondition, evidence). Historical migration applies it to the restored target before FLYWAY_VERIFIED is accepted, and the restore check fails closed on a superuser application role or a PUBLIC-connectable keycloak database. Validated on a disposable migrated fixture (hardening, identity denial, keycloak separation, owner CONNECT retained, rerun NOOP) and by a real Core startup against the hardened role. **Not closed:** objects owned by `devlog` (tables and functions in `public`, the `vector` extension) keep owner-derived DDL and DROP rights; a non-superuser owner can still drop the `vector` extension with CASCADE, which removes dependent columns. Moving ownership is a separate change. Production has not been modified. Applying the model to production requires the explicit operator command and a fresh verified backup. Recovery policy: a compliant backup is preserved and validated without mutation. A positively identified historical superuser model is normalized in the isolated destination only when the operator passes `--normalize-historical-roles` to `recovery.py restore`; the source backup is never modified, and the transformation is recorded in `recovery-reports/role-model-normalization.json`. Any other role state fails closed. Normalization runs after PostgreSQL starts and before any application service, so no Core or Keycloak session runs with the historical superuser role.
- **Mandatory: supported, provenance-preserving repair of installed operations distributions (story 0297, 2026-12-12).** After ops-7 was activated in production, the operator ran the installed `deploy.py` with `python3 -I` but without `-B`. It wrote five CPython bytecode files into `operations/<ops-7 digest>/__pycache__/`, and the strict inventory then refused the selected version, as designed. No supported command could restore the version without reinstalling or switching selection. The incident was reconciled as a one-time, human-authorized operational exception. Under the maintenance lock, a scratch tool checked official provenance (archive digest, attestation subject, signer workflow and digest) and every declared file (digest, bytes against the official archive, mode, type). It confirmed that the only extra entries were the five bytecode files generated from the declared sources. It removed only those files and the empty directory, then re-ran strict verification. Evidence: `.operations-reconciliation/20261212T165836Z-OPS7-BYTECODE.json` in the production root. Services were not restarted and declared files were not modified. The architecture needs a supported repair mechanism that refuses anything it cannot attribute and verifies against official provenance before and after. It should be a reviewed operator command that records evidence, not ad-hoc tooling. A general repair framework is out of scope for this incident. The defect itself is corrected by a bytecode guard in every installed Python entry point. `operations.install` now verifies the selected version after activation and restores the previous selection on failure. The prepublication gate runs the installed manager without `-B` after activation and re-verifies the strict inventory.

- **Blocker: harden-roles cannot apply to the historical production cluster (story 0297, 2026-12-12).** The production `devlog` role is PostgreSQL OID 10, the cluster bootstrap superuser created by `POSTGRES_USER=devlog` at initdb. PostgreSQL refuses to remove SUPERUSER from that role (`permission denied to alter role ... The bootstrap superuser must have the SUPERUSER attribute`). The operator ran `harden-roles` on ops-7 and confirmed at the prompt. It took a fresh backup (`backups/rc19-ops7-role-hardening-20261212.age`) and failed at the first mutation. The single transaction rolled back, so no role, keycloak or ownership state changed. The disposable fixtures used earlier did not reproduce OID 10, so their validation did not cover this case. Two consequences: (1) `harden-roles` should refuse before taking any backup when the application role is the bootstrap superuser; (2) the least-privilege model needs a separate design, such as a new non-bootstrap application role with ownership transfer and an application connection change, which is out of scope for operations and needs an explicit decision. No hardening evidence was written because the failure happened before the evidence step.

## PostgreSQL role architecture candidate (story 0297, 2026-12-12)

- **Status: preferred candidate, not an accepted production migration.** Production has not been changed for this.
- **Facts.** The production application role `devlog` is PostgreSQL OID 10, the cluster bootstrap superuser created by an earlier initdb with `POSTGRES_USER=devlog`. PostgreSQL cannot demote it. The current release compose initializes with `POSTGRES_USER: devlog_bootstrap`, so a fresh cluster creates `devlog` as a non-superuser. The application keeps the `devlog` name and its configuration.
- **Preferred route: restore into a genuinely fresh PostgreSQL 17 cluster** through the supported recovery path, then cut over. The in-place alternative (new owner role, ownership reassignment, datasource user change in a new release, and a NOLOGIN superuser left behind) is rejected as the higher-risk option.
- **Validation evidence (PR #372, `tools/standalone/validate_fresh_cluster_restore.sh`, disposable copy of a restored volume).** Three categories, which must not be merged:
  1. **Demonstrated: PostgreSQL logical reconstruction is feasible.** The application database and the keycloak database were streamed (`pg_dump -Fc | pg_restore`) into a fresh PostgreSQL 17 cluster built by the current bootstrap. The fresh cluster has one superuser (`devlog_bootstrap`); `devlog` is not OID 10 and has no elevated attributes. The catalog fingerprint (relations, functions, schemas, triggers, owners, ACLs) and the row count of every application table match the source. Flyway history rows match the source (108 rows; Flyway itself was not run). The identity row matches. The reservation trigger fires for the application role and is rolled back. pgvector works. The keycloak database is not connectable by PUBLIC after the REVOKE, and its owner is unchanged. Extension owners differ from the source (`devlog` in the source, `devlog_bootstrap` in the fresh cluster); this is reported, not normalized.
  2. **Not yet validated: complete operational migration.** Not covered: running Flyway validation, Keycloak realm user authentication (only database-role password login was tested), the AI Engine SQLite state in the `ai-data` volume, Core and Keycloak startup against the reconstructed cluster, and the supported `recovery.py restore` path producing a fresh cluster. The source volume was copied read-only and the copy was started; the original was never started.
  3. **Not authorized: production cutover.** No production role, ownership, backup, container or volume change has been made for this.
- **Remaining validation before any migration release:** run the supported recovery path into a fresh destination (`--normalize-historical-roles` is not sufficient because the physical restore keeps OID 10); validate Flyway with Core startup; authenticate a Keycloak realm user; check AI Engine SQLite state; confirm the extension owner decision. No production cutover and no release for the assessment.
- **Blocker for production.** `harden-roles` refuses an OID 10 application role before confirmation, backup or mutation (`UNSUPPORTED_BOOTSTRAP_SUPERUSER`, PR #370). The production failure of 2026-12-12 is recorded as an operational failure. Hardening was not applied.

## Candidate rehearsal observations (story 0297, protected integration)

- The existing candidate rehearsal now records four observations in `candidate-observations.json` beside the compatibility report (not part of the attested report schema): `v108Migration` (Flyway 108 succeeded), `ownershipAssignmentCommand` (the `ProjectOwnershipAssignmentCommand` class is present in the core application jar), `terminalOperationJournal` (the manager's terminal update result is `SUCCEEDED`; no separate journal file is read), and `restartPolicy` (`RESTORED`). Any value other than its expected outcome fails the rehearsal.
- These observations are produced by the same rehearsal execution. They are verified by unit tests with mocked external calls. They have not yet run against a live stack; the next rehearsal (the official one) exercises them.
- Recovery-kit storage independence remains **unconfirmed**. OpenCode acceptance remains **outstanding**: the STDIO harness is not OpenCode evidence.
- This is non-production candidate evidence. It is not official release provenance.

## Production source-recovery correction (2026-12-13)

- **Incident:** operation `d69c59bd-12b0-4db1-8be5-d8963f9647d8` is terminal `FAILED_PRE_BOUNDARY` at `SOURCE_FENCED`; the source is stopped, and no backup, target reconstruction, or write-boundary stage exists. The five original containers, their four persistent volume identities, source configuration, and selected rc.23 application release were observed unchanged. Production restart and migration retry remain separately unauthorized.
- **Cause and correction:** Docker does not guarantee `ContainerJSON.Mounts` array order. The old combined fingerprint hashed that order, so consecutive reads of unchanged containers could conflict. Fingerprinting now sorts canonical full mount records while preserving container IDs and image IDs. Legacy journals are matched only against exact old-format fingerprints, by trying a bounded permutation set (720 per service; 10,000 total candidates maximum); ambiguity or a mismatch blocks recovery. Volume identities remain independently checked.
- **Recovery and journal guarantees:** `recover-source` accepts only the terminal fenced pre-boundary state, performs live identity/configuration/release/volume and target checks before and after the identity-bound interactive confirmation, then records durable `AUTHORIZED` and `SOURCE_START_REQUESTED` events in a separate recovery journal before starting anything. It holds the actual maintenance flock throughout startup and verification, reuses existing containers without recreation, restores restart policies from the verified selected release, and records `SOURCE_VERIFIED` only after all five containers report healthy and all policies and source identities match. An interrupted or partial startup remains `IN_PROGRESS` and is resumable only after fresh checks and a new confirmation. The original terminal migration journal is preserved byte-for-byte; an already successful recovery cannot be replayed.
- **Operations activation prerequisite:** ops-8 is the exact current selected Operations predecessor (manifest SHA-256 `9e83005b692f54526da916aad958f0f1f27287ce0aa732c62ffa5bb126dd8b8`; official archive SHA-256 `01d1cac0c6586af137d57947feedb60306cdceb474aefa8bfe770b0690faaddd`). It is now pinned as an allowed predecessor for ops-9. The staged Operations activation manager gets a narrow maintenance-lock exception only when it is the `deploy.py install-operations` process and the journal is exactly `FAILED_PRE_BOUNDARY` at `SOURCE_FENCED` with no write-boundary event. This supports the documented `bootstrap.sh activate-operations` path while the application stack remains stopped; it does not permit Compose changes, recovery, journal edits, or migration.
- **Disposable activation fixture:** the Operations prepublication gate now drives the documented `bootstrap.sh activate-operations` path (which extracts and runs the attested archive's staged `deploy.py install-operations`) against a separate fixture with rc.23 selected, Flyway V108 represented, five stopped services with restart policy `no`, a terminal `FAILED_PRE_BOUNDARY` journal, and a released runtime whose four volume identities must verify. A fixture-only GitHub verifier supplies candidate provenance; no production substitution exists. The fixture refuses any container inspection/start command and asserts the application selector and terminal journal remain unchanged. The production recovery and migration were not run.
- **Distribution and production boundary:** this source correction must be included in the official ops-9 archive and attestation. Activation must use the existing `bootstrap.sh fetch-operations` then `bootstrap.sh activate-operations` pipeline, not a local replacement, direct selector edit, or maintenance bypass. After release provenance and inventory are independently verified, production Operations activation and source recovery still require their separately authorized operator actions. PostgreSQL migration, cutover, ownership changes, and volume deletion remain out of scope.
- **Validation provenance:** the earlier global 720-test result predates the final focused changes and is retained as earlier evidence only. Final targeted checks are reported separately; CI must validate the integrated revision. Story 0297 remains `IN_PROGRESS`.

### Local Operations recovery loop

From the repository, use the existing cached Docker daemon and a new private
`rehearsal-*` workspace. Supply the immutable application release directory
(`releases/<application-manifest-sha>`), the previously acquired and verified
Operations predecessor release directory, and any cached image with `/bin/sh`
and `true`. A cached application image can serve as the runtime because the
fixture overrides its entry point. The five fixture services have no published
ports, no production data, and do not run the application or Flyway.

```sh
python3 -B tools/operations/local_candidate.py init "$WORKSPACE" \
  --application-release "$APP_RELEASE_DIR" --predecessor-release "$OPS_RELEASE_DIR" \
  --image "$CACHED_IMAGE"
python3 -B tools/operations/local_candidate.py replace "$WORKSPACE"
python3 -B tools/operations/local_candidate.py recover "$WORKSPACE"
```

`recover` uses the selected candidate manager, real maintenance lock and
guard, and a terminal confirmation. After success or a partial start, use
`reset` to reconstruct the fenced failure with the same containers and
volumes. Use `replace` after a code edit to build and select new candidate bytes
without changing the fixture. The command summaries report wall-clock timings.

To check the actual stopped installation, use the separate read-only command:

```sh
python3 -B tools/operations/local_candidate.py diagnose \
  --root "$SOURCE" --operation-id "$OPERATION" \
  --expected-release-manifest "$APP_MANIFEST" \
  --backup-output "$BACKUP_PATH" --target-destination "$DESTINATION"
```

It builds and stages a local candidate outside the installation and reads the
live recovery prerequisites under the existing shared observation lock. The
result covers the journal-bound volume fence, operational Compose resolution,
declared Operations transition, and exact historical configuration. A
`COMPATIBLE` result grants no production authorization. The production recovery
entry point still requires selected official Operations and operator
confirmation.

The human owner accepted this as the reference workflow for Operations
development. Recorded on this workstation: candidate build **0.095 s**,
replacement **1.09 s**, fixture reset **2.22 s**, replay **7.20 s**, and
production read-only diagnosis **1.69 s**. Replay reached `SOURCE_VERIFIED`
with five healthy original fixture containers, four original volumes, restored
restart policies and unchanged failed journal and application selector.
Unrelated fixture configuration drift was refused. The focused suites passed
192 tests. Production diagnosis matched the journaled combined fence and the
pre-ops-9 configuration; the five production services remained stopped and
the production selectors, journal and maintenance-lock bytes were unchanged.
No application rebuild or release was needed to obtain this evidence.

For official recovery, verify and activate the attested Operations
distribution through `bootstrap.sh`. Then run its selected
`deploy.py fresh-cutover diagnose-source-recovery` with the same five arguments
as `diagnose` above. The official command requires the executing distribution
to match the selected Operations inventory and declare the exact application
manifest. Diagnosis is read-only and carries no startup authorization.

Promotion check: the pinned ops-9 predecessor was independently verified
against the official archive attestation. The local ops-10 package passed the
prepublication gate, including activation over ops-9 on the disposable fenced
fixture, with no change to the application selector or failed journal.

Protected integration for PR #376 stopped at the Fast Validation Gate in
run `49095046068`: the inventory test refused fixture-specific code in the
shipped Operations modules. The local correction confines fixture ownership
checks to the local archive and fixture locking to the local workflow. The
inventory test and 35 other focused tests passed, the fixture reached
`SOURCE_VERIFIED` in 7.64 s, and the corrected local ops-10 prepublication gate
passed over ops-9. A fresh read-only production diagnosis returned
`COMPATIBLE`. The correction is local pending authorization for another CI run;
production remains fenced on ops-9.

## Pre-fence reconciliation and full local lifecycle (2026-12-13)

The official ops-10 source recovery succeeded. The next production preparation,
`84942b15-df32-4bdb-aa2e-69298cabab4c`, ended `FAILED_PRE_BOUNDARY` at
`MAINTENANCE_LOCKED`. All five original services stayed healthy. No source
fence, backup, fresh destination, or write-boundary intent was recorded. The
prior failed journal was archived byte-for-byte; the new failure and the prior
recovery journal remain in place.

The local correction binds preparation to effective installation configuration
and verified selected release/Operations inputs. Container, mount and volume
identities and the running source observation are bound independently. Archive
and recovery records remain in the authenticated backup inventory and have
their own validation; creating them does not change the configuration digest.
Failures record the failed check and safe detail. For a terminal pre-fence
failure, reconciliation verifies continuous source runtime and original restart
policies, identity/configuration, absent backup and destination, and absence of
new restore resources. For ops-10 journals without a running observation it
requires the prior successful recovery, its matching preserved fence, and
container start times preceding that recovery's completion. The installed
`reconcile-pre-fence` command requires `--confirm-pre-fence-reconciliation` and
records a separate receipt bound to the exact failed journal; it does not edit
that journal or start services. A new preparation requires its own operation
ID and interactive confirmation.

Use the existing local candidate workflow to exercise both boundaries:

```sh
python3 -B tools/operations/local_candidate.py lifecycle "$WORKSPACE" \
  --application-release "$APP_RELEASE_DIR" --predecessor-release "$OPS_RELEASE_DIR" \
  --image "$CACHED_IMAGE"

python3 -B tools/operations/local_candidate.py diagnose --pre-fence \
  --root "$SOURCE" --operation-id "$FAILED_OPERATION" \
  --expected-release-manifest "$APP_MANIFEST" \
  --backup-output "$BACKUP_PATH" --target-destination "$DESTINATION"
```

`lifecycle` uses a new private `rehearsal-*` workspace and disposable
containers. It exercises locking, journal archival, authenticated encrypted
backup and restore transport, closed validation, separate cutover
authorization, network replacement, runtime publication and final
reconciliation. PostgreSQL reconstruction and application/browser checks use
fixture observations; this supplements the existing actual reconstruction
rehearsal and is not new database or production validation evidence. The
fresh release path recreates only the identified destination containers when
replacing their recovery network, preserving the bound volumes. The
`diagnose --pre-fence` command is read-only and does not apply the receipt or
authorize another production attempt.

Local operation `274fd967-a8e3-4121-a6bd-4c15b2b5c232` reached
`CUTOVER_COMPLETE`: the final fixture receipt verified four volume identities
and five healthy services with restored restart policies. The prior fixture
journal was byte-identical after archival. The staged candidate returned
`COMPATIBLE` for the production failure and verified four source volume
identities; production selectors, journals, lock bytes, and source container
IDs remained unchanged. The corrected Operations tooling is local only.
