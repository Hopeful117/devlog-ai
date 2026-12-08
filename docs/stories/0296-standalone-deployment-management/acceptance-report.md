# Story 0296 — acceptance and verification record

**Disposition: Accepted at the reported evidence levels; bounded acceptance
exception authorizes protected integration and canonical closure.** This is not
a blanket technical pass of unverified provenance or untested scenarios.

On 2026-12-08, the human project owner accepted the representative functional
validation and authorized the bounded exception for unavailable genuine v3
target provenance. The exception permits integration and closure only. It does
not permit deployment of an unverified release, unsupported compatibility
claims, production trust substitution, relaxation of runtime safety controls,
or modification of an active installation.

The canonical acceptance-criteria wording below is reproduced from
[Story 0296](story.md). Evidence labels distinguish **verified runtime
evidence**, **automated test evidence**, **inspection evidence**, and
**functional evidence obtained with test-harness trust substitution**.
Partial, deferred, and untested requirements remain explicit; human acceptance
at a stated evidence level does not turn them into technical PASS results.

## AC01–AC16 evidence status

| ID | Original acceptance criterion | Status and evidence |
|---|---|---|
| AC01 — Supported installation identity | The operation accepts only a positively identified Story 0293-supported standalone installation. Installation identity, current release, configured release, and observed active component identities are separately reported. Historical, incomplete, mismatched, or unknown layouts fail closed without modifying them. | **Verified for exercised layout.** Runtime and automated tests checked official v2 identity/layout, mounts and immutable image identities; wrong roots, projects and controls were refused. Not evidence for historical installation migration. |
| AC02 — Verified target release | The selected target is verified by the existing official release/provenance and artifact checks before it is staged or activated. Missing, invalid, mixed, or digest-mismatched assets fail closed; no duplicate or weaker verification path is introduced. | **PARTIAL — bounded exception.** Genuine v1/v2 manifest and artifact verification, v3 package inventory/digest checks, subject selection, and tamper rejection were verified. Genuine GitHub workflow attestations for the exact v3 target manifest, complete manager package, and compatibility report are unavailable. Harness substitution was not used in production verification. Obtain genuine attestations in the next legitimate applicable release campaign. |
| AC03 — Exact upgrade compatibility | A strict, source-pinned, versioned target-release contract declares the exact compatible source release identity and tested configuration/database migration scope. The verifier rejects absent, unknown, malformed, or unsupported compatibility data. No version-ordering inference or broad compatibility claim is made. Historical manifest v1/v2 behavior remains intact. | **PARTIAL — functional evidence with test-harness trust substitution.** Exact-pair contract, report binding, configuration/schema fingerprints, and malformed, absent, duplicate, oversized and unsupported claim rejection were exercised; historical v1/v2 verification was retained. The v3 target/report lacks genuine official provenance, so no publicly supported pair or production upgrade claim is established. Keep the current release candidate’s pair list empty absent genuine evidence. |
| AC04 — Configuration and secret preservation | Preflight checks configuration-contract compatibility and required secret presence/format/permissions without exposing values. User configuration, secret bytes, credentials and installation identity remain unchanged. If a target requires a transformation or new secret, preflight blocks and documents the operator action; it does not transform, regenerate, rotate, or silently substitute values. | **Verified for the disposable fixture.** Runtime preservation checks retained protected files byte-for-byte, decrypted the stored credential with the exact original key, and retained installation identity; automated checks refused unsafe secret paths. |
| AC05 — Database migration safety | Preflight reads and validates the current database migration history against the declared source/target compatibility. Unknown, partially applied, or unsupported migration state blocks deployment. Migration outcome is reported separately from application health; no migration is claimed reversible without evidence. | **PARTIAL.** Runtime and automated evidence verified Flyway/SQLite fingerprints for the demonstrated **same-schema** transition and refusal of failed Flyway rows or mismatched fingerprints. A forward schema-changing migration was not demonstrated; do not claim one compatible or introduce an artificial production migration solely for validation. |
| AC06 — Read-only preflight and operator authorization | Release, installation, runtime, configuration, secret, database, resource, backup and maintenance-lock checks complete before any release activation or migration. A single explicit operator authorization is required before backup/deployment begins. Refusal or preflight failure leaves the active release and authoritative data unchanged. | **Verified for exercised paths.** Runtime and automated checks showed authorization before locked update, under-lock mutable revalidation, and no deployment changes on decline or incompatibility. |
| AC07 — Verified pre-deployment backup | Before active-release change or migration, the existing Story 0295 workflow creates and fully verifies a backup bound to the same installation and current release. Backup failure, identity mismatch, missing recovery prerequisites, or failed verification blocks deployment. No backup mechanism is duplicated. | **Verified at runtime.** The reused `age` backup was verified before activation and bound to the installation and retained source manifest. A separate managed-release backup verified and the original five containers resumed service. |
| AC08 — Concurrency control | Concurrent backup/deployment maintenance for one installation cannot overlap in a way that permits competing writers or stopping services unexpectedly. A local per-installation lock has one clear owner and releases on process exit. Concurrent attempts fail or wait according to a documented bounded policy and report the owning operation without leaking secrets. | **Verified through supported entrypoints.** Runtime contention refused an independent backup under the deployment lock; automated tests cover lock ownership, process-exit release and bounded contention. Raw Docker or other out-of-band writers are outside these supported controls and are not represented as serialized. |
| AC09 — Minimal interruption record | Each operation records only its identity, source/target releases, last proven stage, migration boundary/outcome, and terminal/interrupted status using durable redacted storage. A process-held advisory OS file lock prevents concurrent operations and releases on process exit; a nonterminal record is reconciled read-only. Uncertain state blocks automatic retry, resume, activation, or rollback. No general lifecycle state machine is introduced. | **Verified at runtime and by automated tests.** `POSSIBLE` was durably recorded before target creation/start; process death released the lock while retaining the unresolved record. Reconciliation left it unchanged and ordinary startup was refused. |
| AC10 — Controlled deployment | The target is staged separately and activated only by the authorized operator operation using the exact verified component identities and existing Compose controls. Configuration, secrets, data and installation identity remain separate from immutable release artifacts. Publication, download, or staging alone does not activate a release. | **PARTIAL — functional evidence with test-harness trust substitution.** Runtime exercised digest-keyed staging and controlled recreation with a different immutable, genuinely attested AI Engine image, using an exact-pair fixture whose target trust was substituted only in the harness. Exact v3 target provenance and an official supported deployment path remain unverified. |
| AC11 — Truthful post-deployment status | Success requires healthy required services, observed target component identities, the expected release version, and a validated migration result. Selected, staged/installed, configured and active release identities are separately exposed. Partial, stale, unavailable, or unknown observations cannot produce success. Diagnostics are actionable and secret-redacted. | **Verified for exercised fixtures.** Runtime and automated tests require observed health and migration evidence and keep selected, installed, configured and active identities distinct; failed startup did not report success. |
| AC12 — Failure and recovery boundaries | Failures before migration preserve the active release and data. Failures during/after migration stop unsafe automatic image rollback, report schema and operation uncertainty, preserve the verified backup, and provide operator recovery guidance using Story 0295's fresh-destination restore. No automatic destructive restoration, in-place restore, or cross-schema rollback occurs. | **PARTIAL.** Runtime/automated failure injection verified pre-boundary refusal and post-boundary fail-closed behavior, preserved backup, read-only reconciliation, restart refusal and no automatic downgrade/restore. Targeted automated tests cover the correction: durable successful deployment/migration precede restart enablement, and an interrupted restoration resumes only for the same target containers. The shared Docker daemon restart and actual cross-schema failure scenarios remain untested. |
| AC13 — MCP safeguards retained | MCP artifacts and status use Story 0294 mechanisms where applicable. Client configuration is not rewritten, active sessions are not interrupted, and MCP activation does not bypass existing guards. Phase 09 effective-path, adoption, supervisor-observation, and reconnection evidence remains explicitly deferred and is never reported as passed. | **Inspection evidence only.** Existing artifact verification and safeguards were retained; effective client/adoption state remains `UNKNOWN` and Phase 09 obligations remain open. No client adoption, supervisor observation, or reconnection is claimed. |
| AC14 — Isolated upgrade and preservation evidence | A disposable supported standalone installation is upgraded between a representative compatible source/target pair. Tests prove preservation of synthetic authoritative Core data, Keycloak identity, AI Engine encrypted credential state with its exact key, workspaces, configuration, secrets, and installation identity. No active or historical installation is accessed or modified. | **PARTIAL — functional evidence with test-harness trust substitution.** The disposable changed-image upgrade preserved all listed synthetic authoritative data and installation state, with a verified backup and same-schema fingerprint. The target v3 attestation was substituted only in the test harness; therefore the full official compatible-pair requirement is not passed. No active or historical installation was modified. |
| AC15 — Negative and interruption validation | Focused tests cover incompatible release/configuration/secret/schema rejection, failed backup, lock contention, interruption before migration, interruption during migration, post-migration health failure, stale operation records, and unknown runtime/migration observations. No case emits false success, blindly retries migration, or triggers destructive recovery. | **Verified at the stated evidence levels.** Runtime and automated cases cover the exercised incompatible pair, identity mismatch, backup failure, lock contention, interruption across the migration boundary, post-boundary health failure, contradictory records and restart refusal. This does not substitute for the untested shared Docker daemon restart. |
| AC16 — Operator documentation | Documentation explains supported installation scope, release compatibility evidence, preflight, the single authorization point, backup and downtime, operation status, failure/interruption behavior, application-image versus data recovery, secret redaction, and the unchanged Phase 09 MCP obligations. | **Inspection evidence.** The runbook covers trust bootstrap, authorization, downtime, backup, reconciliation, recovery boundaries and deferred Phase 09 obligations. |

## Explicit limitations and deferred verification

- **AC02 / AC03 / AC10 / AC14 — official v3 provenance:** obtain and independently
  verify genuine attestations for the exact v3 target manifest, complete
  deployment-manager package, exact compatibility report, and corresponding
  immutable release artifacts during the next legitimate applicable release
  campaign. Do not publish a release solely for this verification. The
  bounded acceptance exception authorizes protected integration and closure,
  not deployment or a production trust bypass.
- **Recorded validation-plan deviation:** implementation-plan WP6 anticipated
  genuine target test attestations and prohibited replacing them with a mock
  trust result. The accepted functional run substituted trust only for the
  private v3 target in its disposable harness because genuine target provenance
  was unavailable; genuine source/image attestations and production verifier
  behavior were retained. The human explicitly accepted this evidence level
  under the bounded exception. The plan is preserved; this deviation is not
  generalized to production or later release campaigns.
- **AC03 / AC05 — migration compatibility:** the accepted representative
  transition was same-schema. A forward schema-changing transition is
  unproven. Do not claim a schema-changing pair compatible without
  representative evidence for that exact transition; do not manufacture a
  production migration for validation.
- **AC12 — operational scenario:** shared Docker daemon restart behavior was
  not exercised. The restart-policy ordering and restoration tests simulate
  process interruption and a partial policy application; they do not prove
  shared-daemon behavior.
- The current release candidate retains an empty compatibility-pair declaration
  unless genuine supporting evidence is available. Production verification
  remains fail-closed. No supported upgrade is authorized until its exact
  compatibility and provenance evidence is established.
- No active or historical installation was changed, no release was published,
  and no destructive or automatic recovery was performed.

## Accepted validation evidence

- 38 standalone tests and 53 release tests passed with zero skips.
- Python compilation, shell syntax checks, release workflow lint, and
  `git diff --check` passed.
- The reused Story 0295 `age` v1.2.1 binaries matched the previously
  Sigsum-verified archive byte-for-byte.
- Disposable runtime evidence and logs are retained at
  `/tmp/opencode/story0296-validation.txSd3C`,
  `/tmp/opencode/story0296-validation.restart-proof`, and
  `/tmp/opencode/story0296-validation.changed-ai`. The changed-AI success log
  is `update-changed-ai.log`; failure reconciliation is `reconciliation.json`
  in the restart-proof directory.

## Final review corrections

1. **Restart-policy ordering.** `DEPLOYMENT_VERIFIED` records successful
   deployment and migration and binds the exact target container IDs before
   Docker can enable a restart policy. `VERIFIED` also requires observation of
   all policies restored. Read-only reconciliation reports pending restoration
   distinctly. Under the same maintenance lock, `restore-restart-policy`
   verifies the official selected manifest and actual container identities,
   applies only missing policies, and never starts services or retries
   migration. Automated tests cover interruption before the durable proof,
   during partial policy application (including replacement-container refusal),
   and after Docker succeeds but before operational completion is recorded.
2. **Candidate evidence.** The release workflow can validate one explicitly
   selected, digest-pinned official v2 source in a disposable project. The
   runner first observes the target schema in a disposable fresh instance,
   then validates from the official source using the real compatibility
   preflight and locked deployment path, an internal network, synthetic
   state, and a real verified backup. Before the final report exists, only
   the isolated harness supplies its private target descriptor; this input
   carries no supported compatibility claim. The runner records observed
   health, identities, preservation and migration fingerprints before deriving
   any declared pair. Automated tests verify
   pairless construction, failed/incomplete result refusal, report and artifact
   binding, and manifest construction after report generation without any
   final manifest digest in the report. Release workflow lint and script
   syntax checks passed.
3. **Related maintenance checks.** A stale lock descriptor can no longer reach
   any lock-covered Compose mutation during an unresolved operation. Backup
   publication syncs the final path's directory before reporting verification
   success. Tests reject stale descriptors and show that a simulated directory
   sync failure blocks backup success.

Post-correction automated checks: 42 standalone tests and 54 release tests
passed with zero skips. They supplement the accepted representative
changed-image evidence above.

The final non-publishing candidate run independently verified the official
`v0.4.0-rc.3` source manifest and bundle without GitHub credentials, measured
a fresh target schema, then ran the actual locked updater on a new disposable
source. It completed verified backup, target activation, restart-policy
restoration, and the fixture preservation checks. The report contained one
same-schema pair with source and target fingerprint
`44414fc0c5023a748a1c59c117575920025662184431294c7eb50ccf91b5466b`.
The non-publishing attestation-input and final-manifest steps consumed this
report, SHA-256 `5f95a76aef7406999b58f753be96c5f5a2dc19c4fabe2303a07a7ea6a7454a94`,
in `/tmp/opencode/story0296-candidate.ygJ6zL`. This private candidate reused
the official immutable runtime images and JAR, and built the v3 bundle and
manager locally. It establishes candidate evidence production, not official
v3 provenance or schema-changing compatibility.

## Lifecycle boundary

This report records human acceptance and its bounded exception, not Story
closure. Story 0296 remains `IN_PROGRESS` until protected integration succeeds
and its canonical DevLog lifecycle is completed with the integrated revision.
ADR-089 remains `DRAFT`. Installation & Lifecycle remains an enabling
initiative; improving DevLog response quality remains the primary product
priority.

## Authorization and evidence dependency assessment

- **Operational authorization:** Story 0296's prohibition on changing active or
  historical installations and publishing a release is limited to this Story's
  execution and validation scope. It does not prevent Phase 09 from proposing
  the operations needed to migrate the historical installation. Those concrete
  operations require their own appropriately scoped explicit authorization;
  Phase 09 analysis and Story completion do not need to precede authorization
  for work necessary to complete them.
- **Legacy controls and health preflight:** The documented sequence avoids a
  prerequisite loop: stop the supported legacy installation, bootstrap the
  independently verified lock-aware controls while services remain stopped,
  start the original release through those controls, establish health, then run
  read-only update preflight and the separately authorized update. This is not
  an instruction to bootstrap or update an active/historical installation
  during Story 0296.
- **Maintenance, backup, and recovery:** The deployment owns one lock and passes
  it to its nested backup after writers are stopped; an independent backup
  cannot overlap. An unresolved operation blocks ordinary startup but leaves
  read-only reconciliation and Story 0295's non-destructive fresh-destination
  verification/recovery path available. No recovery procedure clears the
  operation record or authorizes destructive/in-place restoration.
- **Official publication:** Story 0296's scope-specific no-publication rule
  does not prevent a later, separately authorized release campaign. Releases
  with no exact upgrade pairs remain publishable if all other release
  requirements pass.
- **Non-circular candidate path:** `check-built` starts with an empty report.
  After digest-verified OCI staging in a separately authorized campaign,
  `candidate_upgrade.py` verifies the official source and tests the disposable
  transition without a final compatibility declaration or a target
  attestation. The private trial descriptor is built from observed source and
  fresh target fingerprints, then passed through the real compatibility and
  deployment flow. The resulting report binds the tested artifacts, including the complete
  manager package, and is the input to the attestation stage. The final v3
  manifest then binds the verified report digest and is attested before
  publication. The production manager still requires genuine signed release
  provenance and an exact supported pair. The private validation descriptor
  and its results do not authorize deployment or populate the current release
  candidate's pair list.
