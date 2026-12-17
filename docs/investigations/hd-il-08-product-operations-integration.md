# HD-IL-08 — Product & Operations Integration

**Disposition:** Scoped implementation and targeted Fast Validation Gate
remediation are committed locally; the corrected local gate passed, complete
candidate artifacts were rebuilt, and the bounded synthetic PostgreSQL
dump/restore and V105→V108 rehearsal passed. These remain untrusted local
evidence. No publication, real-data restoration, original database access,
permanent activation, client reconfiguration, provider call, pilot, or broad
lifecycle campaign was performed.

## Fixed subjects and governance

- Product source: `90e5f0edd6985652aa4cfce70fcdc3e7f3be21a1`
- Lifecycle evidence source: `547c5616373ee20f0c19230cd51c689870bd6556`
- Work branch: `reconcile/product-operations-integration`, based directly on
  the product source above.
- Authorized local commit: `36baa336b725c90779fe3ddeb8c88448795ebdd4`
  (`fix: reconcile product and operations integration`), parent
  `90e5f0edd6985652aa4cfce70fcdc3e7f3be21a1`. No merge, tag, or push.
- Targeted test-fixture correction: `c667f2aad9e270079aa068fa097047e1adb6a2b6`
  (`test: allocate explicit network for ownership planning`), parent
  `36baa336b725c90779fe3ddeb8c88448795ebdd4`. This changes only
  `tools/standalone/test_installation_identity.py`; no production behavior was
  changed. No merge, tag, or push.
- Implementation is confined to this worktree. The lifecycle checkout, MCP
  checkout, product-resumption checkout, original database, and HD-PVV-04
  backup remain protected and unchanged.
- ADR-090 A3, Freshness B1, M-07/M-08 deferral, lifecycle suspension, and the
  Product Value Validation dispositions remain unchanged.
- DevLog Story Agent preflight and same-key resume both failed with
  `Error invoking method: execute null`; no task/snapshot identity or fresh
  DevLog context was obtained. This report relies on the pinned local sources.

## Implemented

1. **V107/V108 migration compatibility.** `historical_migration.py` now reports
   the actual requested Flyway target version instead of hard-coding V105 and
   accepts only the append-only tables declared by applied V106, V107, and V108
   when comparing logical inventories. All pre-existing tables must still
   match, each new table must be empty, and unexpected tables or non-empty new
   tables still block. The migration SQL was not changed.
2. **Subject-bound cutover access check.** `fresh_cutover.py` now binds the
   expected project membership to the confirmed Keycloak subject, checks the
   browser token issuer/subject, addresses Core by project UUID, and requires a
   concealed `404` for the denied project. The paired regression tests reject
   mismatched subjects, malformed membership evidence and invalid project
   expectations.
3. **Local candidate evidence.** Adapted the existing local candidate evidence
   mechanism and its focused tests; the shared Fast Validation Gate invokes it,
   while its evidence remains `UNTRUSTED_LOCAL`. The recorded identity includes
   scoped staged, unstaged and untracked inputs, relevant files and validation
   conditions; source mutation during a check blocks an exact-subject pass.
   The workflow supplies the requested source SHA. The full local Fast
   Validation Gate completed against the committed subject but **failed**;
   see the exact result below. No remote workflow was started.
4. **Provisioning and database-role behavior.** Existing V106–V108
   provisioning, ownership-grant, recovery, and role-hardening mechanisms were
   preserved. Their PostgreSQL 17 tests were run on disposable Testcontainers
   databases; no production or original database was contacted.

## Validation and candidate artifact

- Focused Python regressions: **18 passed** across Flyway inventory/history,
  V107/V108 logical-table comparison, subject-bound access verification and
  candidate-evidence identity/tamper behavior; the candidate-evidence suite
  has 8 passing tests including wrong-source-SHA refusal. Full affected
  standalone suites also passed:
  `test_historical_migration` **92 passed** and `test_fresh_cutover` **77
  passed**.
- Synthetic PostgreSQL 17 tests: **28 passed** across project provisioning,
  ownership grants, owner recovery, V107/V108 migrations and ownership
  integration.
- Synthetic PostgreSQL 17 role/identity tests: **12 passed** across historical
  migration, least-privilege role hardening and installation identity
  convergence.
- `bash -n tools/release/fast-validation.sh` and `py_compile` for changed Python
  modules: **passed**.
- Exact committed-SHA build via `tools/release/build.sh` completed for
  `c667f2aad9e270079aa068fa097047e1adb6a2b6`. The initial build attempt failed
  because its external output `tmp/` parent did not exist; after creating the
  candidate output directories on the external candidate volume, the supported
  build succeeded. An earlier build of the pre-remediation `36baa336` candidate
  had encountered an Ubuntu mirror size/hash mismatch; its unmodified retry
  succeeded. The isolated Buildx builder `hdil08-36baa336` was used without
  changing the configured default builder.
  Candidate OCI image manifest digests:
  - Core: `sha256:13abaa88172ace075e912bb2e7e3588f19498234e42e0b91ac532fb618d324be`
  - AI Engine: `sha256:1ffacfc1090091ec98958757617f9722243d7bd6f76e1bc18a1b79822ece6cef`
  - Frontend: `sha256:88ec04b48232b95e2a9556a28fff431307ec5d76b956ffbcc78d665114008aaf`
  Core OCI config labels identify source revision
  `36baa336b725c90779fe3ddeb8c88448795ebdd4` and local version
  `v0.0.0-local.hdil08.c667f2aa`. The Core JAR extracted from that image is
  70,916,186 bytes, SHA-256
  `d970e50390ffc4cbfc9d2807422bb130eb9e969da4b1c6566cf526096884cdb4`.
  Its V106–V108 migration resource hashes match the committed SQL files.
  The build also produced the MCP JAR (SHA-256
  `9e6b7bb2549ef44790b4bf706a3a8e597209b9f1a97d5e890cc0e6fbb74d0ad0`),
  standalone bundle, and deployment-manager package. These are local,
  unattested candidate artifacts—not official releases, installation
  eligibility, migration-compatibility evidence, or MCP adoption.
- Candidate artifact directory:
  `/media/ludo/37309917-1b12-47ed-8d7d-c38960fc45f6/devlog-hd-il08/c667f2aad9e270079aa068fa097047e1adb6a2b6/artifacts/`;
  local evidence output is under the sibling `evidence/` directory keyed by
  run ID. The earlier failed-gate record remains under the `36baa336` evidence
  directory. These external
  artifacts are not committed or published.
- Local Fast Validation Gate: **FAIL** (exit 1), 738 tests, 436.349 seconds,
  `FAILED (errors=3)`. Candidate identity
  `75181ec452d59ceb75b038a6e81da17c305338b3c8a9488af5be153368458bdb`,
  HEAD `36baa336b725c90779fe3ddeb8c88448795ebdd4`, evidence record
  `3edf55a0-371f-4bdf-aa26-5aaf9c1fc4ab`,
  `trust=UNTRUSTED_LOCAL`. The evidence record intentionally stores only an
  output digest and summary, not raw test output; the three errors cannot be
  identified directly from that original record. Reproduction logs show the
  release suite passed (230 tests), while the standalone suite reproduced five
  errors in five `JavaOwnershipPlanningTest` methods during Docker network
  creation: Docker reported that all predefined address pools had been fully
  subnetted. This is the same failure class as the original three errors, but
  the original summary-only record does not identify their test names; it is
  not possible to prove which three of the five reproduced methods were the
  original failures. The test-only fixture now allocates an explicit,
  non-overlapping `/24` from `10.250.0.0/16` and retries Docker subnet-overlap
  failures. The focused five-test class passed in 108.052 seconds.
- Corrected candidate local Fast Validation Gate: **738 tests, 448.464
  seconds, exit 0**, run `5f330451-f851-42eb-8761-a07fdedcfc43`, candidate
  identity
  `9f54802763ee921bbfa8e86ae3dbab93f58d09f75ff1db7f712ee88b4df70e55`,
  evidence record SHA-256
  `b4cb63d2e82a7837b1bdcf080756dc9ad5f5b596e9d3c8bbc6cf32941925ec01`,
  `trust=UNTRUSTED_LOCAL`. This is not trusted CI evidence and does not
  establish application-wide validation or operational acceptance.
- The original `devlog_ai.pgdump` and `globals.sql` remain the protected custom
  dump/global SQL pair. Neither was read, restored, or passed to the lifecycle
  encrypted-archive verifier.

## Synthetic PostgreSQL recovery rehearsal

- Source and destination were newly created, separately labeled, internal
  Docker-network PostgreSQL 17 resources using the locally present pinned
  `pgvector/pgvector:pg17` image
  (`sha256:0a547a6067fdea4eec4cfb0887c4ddae2e91b1932cecc071541c14ee318312ce`).
  They used separate volumes and networks; no existing installation volume,
  protected backup, provider, or original database was accessed.
- Candidate Core JAR SHA-256:
  `d970e50390ffc4cbfc9d2807422bb130eb9e969da4b1c6566cf526096884cdb4`.
  Core/Flyway built the synthetic source through V105. Its 105 successful
  versioned Flyway entries and checksums matched the committed migration
  inventory. One synthetic project and one synthetic `PROJECT_OWNER`
  membership were inserted.
- A PostgreSQL custom-format dump was created (204,359 bytes; SHA-256
  `693a781519fb1d9e2b5dba0f64b0b224d4d659dec2d98dfd0a2fd092f1d1b23e`) and
  restored only to the separate destination. The destination preinstalled
  `vector` as its bootstrap owner; the restore list excluded only the dump's
  pgvector extension declaration and extension comment, then restored with
  `--no-owner --no-acl --exit-on-error`. Flyway history and both synthetic
  rows matched after restore.
- Candidate Core then applied V106–V108 on the restored destination. All 108
  successful versioned checksums matched the committed migration inventory.
  The lifecycle logical-inventory comparison passed across 60 existing tables:
  existing table contents were unchanged and only the five declared, empty
  V106/V107/V108 tables were added. Because this legacy-style source had no
  installation identity row, the V106 reservation table remained empty and
  its conditional trigger remained absent.
- UPDATE and DELETE attempts were rejected on all four V107/V108 append-only
  recovery/grant receipt tables; those test rows were rolled back. The
  destination `devlog` login was `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`,
  `NOREPLICATION`, and `NOBYPASSRLS`, and owned the database. A recovery-safe
  candidate Core runtime reached healthy state: an unauthenticated project
  request returned 401, the synthetic owner saw the project, and an unrelated
  subject did not. The runtime used a synthetic loopback OIDC issuer, disabled
  repository/retrieval background jobs, and had no reachable AI provider.
- Candidate MCP JAR SHA-256
  `9e6b7bb2549ef44790b4bf706a3a8e597209b9f1a97d5e890cc0e6fbb74d0ad0`
  completed a provider/backend-disconnected STDIO initialize and tools/list
  probe; 38 tools were listed, including `get_engineering_context` and
  `search_project_history`. This proves only protocol startup/tool discovery,
  not Claude compatibility or adoption.
- Detailed synthetic run evidence (resource IDs, checksums, inventories,
  Flyway validation, runtime authorization results and restore results) is
  retained outside the repository at:
  `/media/ludo/37309917-1b12-47ed-8d7d-c38960fc45f6/devlog-hd-il08/c667f2aad9e270079aa068fa097047e1adb6a2b6/recovery/`.
  The synthetic database resources are temporary and do not establish original
  backup restorability, real-data compatibility, operational readiness, or
  authorization to recover real data.

## Development-to-Usage path

1. Make and review changes in the dedicated integration worktree.
2. Run focused tests for the changed boundary; run the local candidate evidence
   gate only when a full release/standalone tooling check is authorized and
   appropriate.
3. For an official installable release, the current supported route is the
   manually dispatched `.github/workflows/release.yml`: it requires an
   authorized full `source_sha` and release version, runs the release gates,
   builds the runtime images and standalone/deployment-manager assets, and
   proceeds through public OCI staging and GitHub Release publication only when
   the explicit public-assets input is approved. The local `tools/release/build.sh`
   is not a dirty-worktree build: it exports Docker inputs with `git archive`
   from that exact committed SHA and labels the images with that SHA. The
   workflow's manifest and attestations bind the published artifacts to the
    authorized source/workflow. The local committed-source build above shows
    the existing builder can assemble a complete candidate for a committed
    SHA; it does not provide CI trust, attestations, publication, or release
    authorization.
4. For a later authorized Usage transition, obtain and independently verify
   the official manifest, standalone bundle, deployment-manager package and
   their required attestations as specified by
   `docs/stories/0296-standalone-deployment-management/operational-runbook.md`.
   Stage the complete verified target set beside the installation, run the
   manager's read-only `preflight`, and only after a separate explicit
   authorization run `update` with the approved backup destination and recovery
   identity. The manager rechecks under its maintenance lock, verifies the
   backup, then activates the immutable manifest-digest-keyed release while
   keeping configuration, secrets and persistent data outside release files.
 5. Keep local candidate evidence untrusted. Do not equate it with CI, signed
    provenance, publication, installation, activation or MCP adoption. MCP
    client adoption is a separate lifecycle step; the documented OpenCode
    procedure does not establish a Claude runtime path.
6. Before any Usage action, require a later human decision naming the exact
   artifact, target installation, compatible source/target schema, allowed
   effects and rollback/recovery boundary. This checkpoint grants no such
   authority.

The deployment manager's official update contract is useful workflow evidence,
not evidence that this local candidate is eligible for that contract.

## Exceptional isolated recovery preparation

This procedure is for a **future, separately authorized synthetic or recovery
subject only**. It is not permission to start, query, restore, migrate or alter
the original database or to use the protected backup.

### Preconditions that must be recorded before execution

- Identify a newly created disposable PostgreSQL 17 destination by exact
  container ID, volume ID, image digest, network ID and owner/run label. Confirm
  it is not the original database and has no external or shared mounts.
- Record the exact source dump and `globals.sql` paths and SHA-256 values from
  the existing HD-PVV-04 evidence; recheck byte identity immediately before
  any separately authorized restore. Preserve the originals read-only.
- Identify the exact Core JAR/image and its source revision. Establish that its
  migration resources include the unchanged V106–V108 SQL and that the
  lifecycle migration checker under this candidate accepts the actual
  source/target history. A matching version number or this report is not
  compatibility evidence.
- Define destination-only PostgreSQL roles explicitly. Do not replay global
  superuser attributes from `globals.sql`; keep bootstrap authority separate
  from the application role and verify the resulting least-privilege state.
- Record permitted reads/writes, allowed startup jobs, stop conditions, evidence
  custody and cleanup owner. Core startup, real-data restore, privilege changes,
  migration, MCP access and service activation each require explicit authority
  if they are to occur.

### Ordered procedure and stop conditions

1. Reconfirm exact backup identity, destination ownership/isolation, free
   capacity, image digest and recovery authority. If any value is unknown or
   differs from the authorization, stop before creating or modifying a
   destination.
2. Create only the explicitly authorized empty destination and isolated
   network. Do not mount, stop, inspect internally, or reuse any pre-existing
   installation volume or service.
3. Restore the custom-format database dump into that destination only, using
   the authorized destination role mapping. Do not restore over a source volume
   and do not blindly apply global role definitions.
4. Before application startup, inspect the restored schema and Flyway history.
   Establish V105 source checksums against the exact JAR migration inventory;
   reject missing, failed, duplicate or checksum-mismatched history.
5. If separately authorized, apply V106–V108 only on the isolated destination.
   Verify the exact expected Flyway history and schema; compare logical
   inventories so pre-existing tables are unchanged and only the documented
   empty V106/V107/V108 tables are added. Verify append-only mutation rejection
   and the explicit application/bootstrap role boundary.
6. Do not start Core or MCP as part of database recovery unless their exact
   artifact, role, startup effects, allowed requests and stop conditions are
   separately approved. Database restoration alone does not establish
   functional recovery, authorized access, freshness, product readiness or
   value.
7. Preserve the original backup and source. Clean up only newly created
   resources whose IDs and ownership were recorded for this run, after
   confirming no consumer remains and preserving evidence.

**Current execution status:** the bounded synthetic pg_dump/pg_restore and
candidate Core/Flyway V105→V108 rehearsal passed as described above. The
original backup identity/content, real-data restore correctness, authorization
to access it, and any separate operational authorization remain unresolved.
Accordingly this does not establish real-data recovery readiness.

## OpenCode-to-Claude conclusion and practical update path

- **A — Development:** supported at source/worktree level. The local commit
  and build from exact SHA establish a traceable local subject. You can develop
  with OpenCode and push source changes through the normal human-reviewed Git
  process, but a Git push does not make a new MCP artifact available to Claude.
  This checkpoint itself did not push.
- **B — Official distribution:** not established for this candidate. The
  manually dispatched release workflow, trusted CI checks, explicitly
  authorized public publication inputs, runtime smoke, and attestations were
  not run. Under the currently documented supported distribution contract,
  official end-user artifacts still require that full release workflow; there
  is no documented per-commit “validated update” channel that bypasses it.
- **C — Installation/Usage:** not authorized or demonstrated. Independently
  verified official artifacts and a separate target-specific decision are
  required. The local build is not migration-compatibility or recovery proof.
- **D — Claude/MCP adoption:** unsupported/unknown in the current repository
  contract. Story 0294 is explicitly limited to OpenCode STDIO and disclaims
  other clients. The MCP probe above establishes protocol initialize and tool
  discovery only. It does not show that Claude can run this artifact, that the
  current auth/configuration contract works in Claude, or that Claude adopts
  updates. A client-specific support/design and validation path would need
  human approval; no Claude configuration was inspected or changed.

### Can Claude use each pushed update without a full official release?

**Not via a currently supported, validated DevLog path.** A normal Git push
updates source, not a release artifact or the MCP JAR a client executes. The
local `tools/release/build.sh` output is explicitly an unattested candidate and
the current MCP deployment tooling accepts verified official release material;
using an arbitrary local JAR with Claude would be an unsupported manual
workaround, not a validated update. For the supported OpenCode route, each
distributed MCP update must be selected from a verified official release and
go through the documented prepare/install checks. Even then, installation or
supervisor reload is not proof of client adoption: the intended runtime entry,
actual process/JAR checksum, supervisor-observed checksum, and safe reconnect
must be checked separately. No current evidence establishes that workflow for
Claude.

### Permanent location, update, and version verification

- Keep durable installation-owned release directories immutable and
  versioned/digest-keyed. Keep `.env`, secrets, database volumes, workspaces,
  backups, recovery keys and mutable state outside those release directories.
  Never replace the active executable in place from an OpenCode worktree.
- For the supported standalone installation path, independently verify the
  official release manifest and its attestation, the deployment-manager
  package and attestation, and all target artifact digests. Stage the complete
  target set beside the installation. Run the verified manager's read-only
  `preflight` first; after a separate explicit authorization only, run `update`
  with a new external backup destination and operator-held recovery identity.
  The manager rechecks under its maintenance lock, verifies the backup, and
  activates an immutable manifest-digest-keyed release. Use its read-only
  `reconcile` after an interruption; it does not automatically retry, roll back
  or restore. See Story 0296's runbook.
- MCP distribution is separate from application installation. For supported
  OpenCode only, verify the official release and JAR SHA, prepare to a new
  unique installation-owned path without activation, then use the documented
  explicit deployment path only after identifying the effective client path
  and intended supervisor. Verify the selected and installed checksums
  separately from the supervisor-loaded checksum and client-started process;
  reconnect only an isolated intended client after it is stopped/disconnected,
  then verify the new process and loaded checksum. Do not force-reconnect an
  active or unrelated session. See Story 0294's runbook.
- A manifest digest/JAR SHA proves byte identity only when anchored to the
  separately verified release provenance; it does not prove installation or
  runtime adoption. Compare the source SHA and release identity in the verified
  manifest, installed artifact checksum, and runtime-observed checksum as
  separate evidence. For Claude, no supported command, permanent location,
  update procedure, reconnect protocol, or version-observation mechanism has
  been established.

### Separate authorization required for real-data recovery

The synthetic rehearsal does **not** authorize a real-data operation. Before
any future recovery, request a new, explicit, bounded authorization that names:

1. The exact HD-PVV-04 backup manifest/evidence identity and expected hashes for
   both `devlog_ai.pgdump` and `globals.sql`; an authorized read-only identity
   check must establish byte identity without exposing protected data.
2. The exact newly created destination container, volume, pinned image digest,
   private network, role mapping and operator responsible for verifying
   ownership/isolation. No source or existing installation volume is eligible.
3. The exact candidate/release identity, Core artifact digest and V106–V108
   migration resource hashes; the full restore/migration and preservation
   checks to be run, including failure/stop criteria.
4. Explicit permitted access and effects: whether to read protected backup
   bytes, restore only to the named empty destination, create destination-only
   roles, run candidate Core/Flyway, and perform bounded post-migration
   authorization/readiness checks. Specify whether background jobs and
   provider access are prohibited (default: disabled/no provider).
5. Evidence custody, secret handling, destination retention/cleanup, and a
   recovery/rollback boundary. Preserve the originals; do not restore in place,
   replay unrestricted global roles, activate a permanent service, or connect a
   client under this recovery authorization.

Until that decision exists, the protected backup remains untouched and real
backup identity, real-data restoration, and real-data V105→V108 compatibility
remain unknown.

The permanent deployment boundary remains installation-owned versioned
artifacts, with configuration, secrets, and persistent data outside immutable
release files. A future transition requires a human decision naming the
verified artifact and digest, exact installation/client target, compatible
source and target schema, permitted effects, backup, rollback/recovery
boundary, and any client-specific support contract.

## HD-IL-09 real-data recovery addendum

Under a later, separate bounded authorization, HD-IL-09 verified the
HD-PVV-04 backup hashes, restored the real dump to a new isolated PostgreSQL
17 destination, validated V105→V108 preservation/security, and demonstrated
authenticated project-context access through temporary provider-free Core and
MCP runtimes. The stopped destination is retained. The strict documentary
context path remains blocked by `SOURCE_REVISION_UNAVAILABLE`; see
[`hd-il-09-isolated-real-data-recovery.md`](hd-il-09-isolated-real-data-recovery.md)
for exact evidence, limits, and retained destination identity. The real-data
result supersedes this report’s earlier “backup remains untouched / real
recovery unknown” state only for the specifically authorized HD-IL-09 subject.
It does not change HD-IL-08’s original failed gate evidence, unavailable
original test identifiers, or synthetic validation results.

**Human disposition:** HD-IL-09 is accepted only within the demonstrated
recovery and authenticated read-access boundaries and their explicit
limitations. This does not resolve `SOURCE_REVISION_UNAVAILABLE`, establish
freshness or strict documentary retrieval, authorize destination restart or
integration, or establish permanent-installation compatibility or lifecycle
acceptance. The detailed bounded acceptance record is in the HD-IL-09 report.

## Final boundary

No human acceptance, operational guarantee, migration readiness for
installation, product-value evaluation or activation readiness is claimed. The
corrected local gate and synthetic restore rehearsal passed, but remain
untrusted/local and do not establish official distribution, installation,
Claude support/adoption, client reconfiguration, provider calls, lifecycle
resumption, or lifecycle acceptance. The original three failing test
identifiers remain unavailable because the original evidence retained only a
summary and output digest; the reproduction identifies the Docker
address-pool failure class, not a provable one-to-one mapping for the original
three errors. HD-IL-09’s separately authorized real-data recovery does not
alter these dispositions. Do not push, publish, activate, modify client
configuration, restart the retained destination, or resume the lifecycle
campaign under this checkpoint.
