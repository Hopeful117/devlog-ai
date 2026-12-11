# Story 0297 — Phase 10 CI/CD rationalization assessment

Status: assessment and acceptance scope. No workflow is changed by this document. Story 0297 remains IN_PROGRESS.

## Baselines and targets

| Measure | Baseline | Engineering target |
|---|---|---|
| Local fast validation gate (`tools/release/fast-validation.sh`) | ~77 s baseline; 83.7 s wall in the 0297 run (55 release tests, 365 standalone tests) | no target set yet; to be proposed after measurement |
| Pull request CI | ~6 min | ~3 min |
| Release candidate pipeline | ~15 min | ~8 min |

Targets are engineering objectives for Phase 10. They are not release policy and do not change the release quality policy.

## Workflow structure as read

- `fast-validation.yml` (reusable, 10 min timeout): runs `tools/release/fast-validation.sh`.
- `quality.yml`: triggered on `pull_request` and via `workflow_call`. Jobs: `fast-validation` (calls `fast-validation.yml`), `quality` (Maven `clean verify` with JaCoCo, 5.2–5.8 min critical path), `frontend` (lint, format, unit tests, build), `frontend-e2e` (Playwright SPA smoke), `ai-engine-runtime` (`docker build` of the AI Engine image), `ai-engine-tests` (pytest provider-free), `quality-gate` (aggregate).
- `release.yml` (`workflow_dispatch`): `preflight` (source SHA and release version authorization, 10 min), `fast-validation` (reusable), `quality` (calls `quality.yml` with `run_fast_validation: false`, on the exact release source SHA), `mcp-quality` (MCP reactor module tests on a read-only runner, 30 min timeout), `build` (`tooling/tools/release/build.sh`, `docker buildx build --platform linux/amd64 --provenance=false`, 80 min timeout), `attest` (10 min), `publish` (25 min).
- `ghcr-package-setup.yml`: package setup, 15 min timeout.

## Expensive suites and their locations

1. Maven `clean verify` with JaCoCo (`quality` job). It runs in the PR and again in every release candidate on the same logical source. It is the largest single critical-path item, at 5.2–5.8 min.
2. `frontend` and `frontend-e2e`. Playwright installs Chromium with `--with-deps` on every run, which is a recurring cost.
3. `ai-engine-runtime` builds the AI Engine image from source in CI without a registry cache. The release `build` job uses buildx with no cache-from or cache-to, so the release build of the image starts cold (5.7 min for the build step in the baseline).
4. `mcp-quality` runs the MCP module tests on a separate runner. It takes about 4.1 min in the baseline. It needs only `fast-validation`, so it runs in parallel with `quality` and does not extend the critical path while it is shorter than `quality`.

## Duplicated validations

- The fast validation gate runs in the PR (via `quality.yml`) and again on the release source through the `fast-validation` job of `release.yml`. This is deliberate for exact-SHA authority, but it repeats the same ~77 s of work on the same source when the release source SHA equals a PR head.
- Full `quality` runs once for the PR head and again for the release source SHA. When the integrated main revision equals the PR head, the second run is pure repetition.
- Maven test coverage overlaps with `mcp-quality`, which narrows its test selection to the MCP module but still rebuilds the reactor with `-am`.

## Critical path

Release critical path: `preflight` → `fast-validation` → `quality` (Maven 5.2–5.8 min) → `build` (5.7 min, cold image build) → `attest` → `publish`. `mcp-quality` runs in parallel with `quality` and joins `build` through `needs`. The serialization between `quality` and `build` is an explicit `needs` edge. It is required for authority (no build from unverified source) and is kept.

## Change-based selection (proposal, not implemented in 0297)

- Path filters for the frontend jobs (`frontend/**`), the AI Engine jobs (`ai-engine/**`), and the MCP tests (`mcp-server/**`, `backend/**` shared modules).
- Maven selection with `-pl` plus `-am` based on changed modules, for PR runs only. Release runs keep the full `verify`.
- Changes restricted to documentation or `docs/**` should not trigger Maven, frontend, or Playwright.

Any selection must keep `quality-gate` as a required aggregate that fails when a skipped job was required.

## Quality evidence reuse

Reuse of a PR's green quality evidence by the release pipeline is allowed only when all of these hold:

- the evidence is bound to the exact integrated source revision (the release `source_sha`, not the PR head);
- the workflow identity that produced the evidence is trusted (same repository, same workflow path, default-branch workflow definition);
- the workflow configuration hash matches (no workflow edits between evidence and release);
- the required checks that produced the evidence are listed as required in the branch protection;
- artifact provenance (the uploaded reports) is verifiable against the source SHA.

Until those five conditions are implemented and tested, the release pipeline re-runs the shared quality checks on the exact source. This is the current behavior and is kept.

## Caching

- BuildKit: the release `build` job should use `docker/setup-buildx-action` with a GitHub Actions cache backend (`cache-from`/`cache-to type=gha`). This is a candidate change. It must not change the image digest contract or the provenance flags (`--provenance=false` is an existing decision).
- Dependency caching: Maven already uses `actions/setup-java` `cache: maven` and `actions/cache`. npm uses `setup-node` `cache: npm`. `uv` cache is not configured in `quality.yml` and should be measured before adding it.
- Playwright browsers: cache `~/.cache/ms-playwright` keyed on the Playwright version lock, so `--with-deps` runs less often.

## Build Once Promote Many

The release build produces an image from the exact source. A promotion model would build once per SHA and promote the same digest to release, instead of rebuilding for release. Feasibility depends on `build.sh` being deterministic for the same source and on the attestation covering the digest. That is not verified yet and is listed as an open item.

## Serialization

Independent jobs run in parallel today: `frontend`, `frontend-e2e`, `ai-engine-runtime`, `ai-engine-tests`, and `quality` all need only `fast-validation`, and `mcp-quality` needs only `fast-validation` too. The serialization that remains is intentional: `build` waits for `quality` and `mcp-quality` so that no image is built from unverified source, and `publish` waits for `attest`. Whether `build` must wait for every quality job, or only for the ones that cover the built artifact, is an open question for Phase 10.

## Repeated builds

- The AI Engine image is built in `quality.yml` (`ai-engine-runtime`) and again in `release.yml` (`build`). These are separate builds of the same source with no shared cache.
- The backend Maven build runs in `quality` and the `build` job builds the backend image through `build.sh`. Whether the image build recompiles the backend is not verified in this assessment; that needs to be read from `backend/Dockerfile` before any artifact reuse is designed. Reuse of a compiled artifact would need a verified artifact handoff, which is not implemented.

## Phase 10 acceptance scope

In scope for Phase 10, recorded here:

1. Measure each job's duration from the workflow runs (PR and release) and confirm the baseline numbers above.
2. Evaluate path filters and Maven `-pl`/`-am` selection on PR runs, with `quality-gate` kept as the aggregate required check.
3. Add BuildKit GHA cache to the release build, with the digest and provenance contract unchanged, and measure the cold versus warm build.
4. Cache Playwright browsers and measure.
5. Decide on quality evidence reuse only after the five conditions above are implemented and tested.
6. Decide on Build Once Promote Many after determinism of `build.sh` is shown.

Out of scope for 0297: a broad CI refactor, any change to the release quality policy, any change to the release gate that protects the rc.18 and production migration path, and any change that alters the published image digest contract.

## Mandatory architectural acceptance topics

These are acceptance criteria for Phase 10. They are not a refactoring request during Story 0297.

### 1. Elimination of redundant expensive CI executions

Status after PR #349 (merged as `cc6f78b0`): the same source is validated by the PR run and again by the release run. Required: release reuses PR evidence only under the trust conditions in "Quality evidence reuse", otherwise re-runs. Until then the redundancy is accepted and measured, not removed.

### 2. Dependency-aware validation and build selection

Selection is by changed path groups (frontend, ai-engine, mcp-server, backend shared modules, docs-only). Each skipped job must be covered by the aggregate `All Quality Checks Passed`, which must fail when a required job was skipped by mistake. Not implemented in 0297.

### 3. Trusted quality evidence reuse

Covered by the five conditions in "Quality evidence reuse" (exact integrated revision, trusted workflow identity, configuration hash, required checks, artifact provenance). Not implemented.

### 4. Build and dependency caching

BuildKit GitHub Actions cache for the release build, Playwright browser cache, and a measured decision on `uv` cache. Image digests and provenance flags stay unchanged. Not implemented.

### 5. Complete local operational validation without official publication

Local validation must cover the operational path (preparation, preflight, fast gate) on disposable resources without requiring a published release. The local candidate path in `tools/standalone/local_candidate.py` (marker `.local-candidate.json`) exists for this purpose. Observed limit: the official tooling gate refuses a local candidate by design, so a local candidate can prove wiring but cannot produce an official `PREFLIGHT_READY` verdict.

### 6. Safe reconciliation or abandonment of interrupted PREPARING installations

Observed: `bootstrap.sh install --prepare-only` writes a `PREPARING` record with `O_EXCL` and only then creates the network and volumes. If it is interrupted, the record stays `PREPARING` and the installer refuses to rewrite it or to reuse the network identity. The preflight correctly refuses such a target (`does not prove fresh empty storage`). In 0297 the stale disposable target was abandoned by hand (no Docker objects existed; its directory was removed). There is no supported command for this. Required before Phase 10 acceptance: a documented, agent-drivable abandonment and reconciliation procedure that verifies no Docker objects exist for the installation identity, records the abandonment, and never touches a target that has a journal or volumes.

### 7. Docker resource ownership, cleanup and lifecycle

Ownership is by Compose labels: `com.docker.compose.project=<installationId>` on networks and volumes. Observed in 0297: address-pool exhaustion came from many disposable `devlog-<hex>_default` networks, each with one fixture container, and no lifecycle tooling reclaimed them. Required: every disposable installation records its owner and creation context, and a cleanup command removes only resources whose labels and recorded identity match. Explicitly preserved in 0297: the historical source, the fenced rc.18 target and its network, the interrupted journal, and the two unrelated five-container environments (`devlog-83496eda407d2733`, `devlog-c97e68c899b9decc`).

### Local candidate separation

Local candidate evidence is never production authorization and never official provenance. Enforced by: the marker refusal in `verified_tooling_identity` (historical_migration.py), and the separate `local_candidate.py` identity. Any report must label a local-candidate result as local.

## Cutover failure requirements (rc.19 operational startup, 0297)

Observed: `release-target` was missing from the `is_historical_manager` allowlist in `maintenance.py`. The compose profile therefore stayed `maintenance`, and the cutover guard refused the operational `up` after the write boundary had been recorded. The journal was left `UNKNOWN`, and no supported command could reconcile it. The compose output was discarded, so the cause was only found by reproduction. Correction (recovery path A, see [rc19-cutover-recovery.md](rc19-cutover-recovery.md)): the allowlist entry with a regression test, redacted compose output written to `operational-compose-output.json`, and a supported `reconcile-operation` command.

Status of each requirement after recovery path A:

- 1 is implemented for the operational start.
- 3 is implemented for `release-target` only. A general check is still open.
- 4 was exercised once on a disposable local-candidate target, on a release that has no cutover support. It is not part of any automated suite yet.
- 5 is implemented for one state only: an `UNKNOWN` cutover after the write boundary. Fence-and-abandon and the other uncertain stages are still open.
- 6 is implemented for that same state only.
- 2 and 7 are open.

Requirements for Phase 10 acceptance:

1. Durable, secret-safe Compose failure diagnostics. Every operational start persists a bounded, redacted output tail to the operation evidence directory. The failure detail is too short (300 characters) to carry it.
2. Operational configuration validation before any irreversible transition. The profile, guard, and service set are checked before the write boundary is recorded.
3. Subcommand coverage. Every subcommand that starts operational services must be recognised by the manager allowlist, and a test must fail when one is missing.
4. Disposable validation of the full cutover path (authorize, release, operational start, validation) before any publication.
5. Supported reconciliation of `UNKNOWN` and interrupted operations. This is a read-only inspection plus a journaled, agent-drivable decision (resume or fence-and-abandon). The journal is never edited by hand.
6. Recovery without unnecessary repetition. A verified target resumes from its last proven stage. Backup, restore, Keycloak conversion, and Flyway are not repeated.
7. Dedicated post-restore evidence for PostgreSQL collation and `template0` provisioning. Indirect evidence was accepted for 0297, and this gap is recorded here.

## Not done in this document

- No workflow was edited.
- No CI run was measured for this document. The baselines are the figures recorded for 0297, not new measurements.
- The change-based selection and cache changes are proposals and need validation on a branch before adoption.

## Mandatory architectural acceptance requirements (recorded after the rc.21 candidate failure)

The failed rc.21 candidate job (an environmental `age` ownership refusal that surfaced
only after a full build) showed a systemic gap between release infrastructure and
operational requirements. These requirements are mandatory for Phase 10 acceptance:

1. **Shared operational prerequisite contracts.** Candidate and release gates call the
   same validators production uses (`recovery.require_update_prerequisites`,
   `candidate_upgrade.verify_source`, `deploy.release_images`). Workflow-specific
   scripts must not duplicate business rules.
2. **Early failure detection.** Every candidate prerequisite that does not depend on
   built artifacts runs in the `preflight` job, before fast validation and the build.
   Artifact-dependent validation remains at its later stage.
3. **Actionable and secret-safe diagnostics.** Subprocess failures report the operation
   (name and subcommand, never arguments), the exit status, and a bounded, redacted
   stderr tail. Inline code and secret-shaped values never appear in messages.
4. **Local candidate validation independent of public publication.** The prerequisite
   gate runs locally against the exact pinned source and reproduces CI failures without
   publishing anything.
5. **Elimination of unnecessary repeated validation.** A gate failure must not require
   a full build to surface; repeated release attempts are reserved for changes that the
   local gate cannot prove.
6. **Measurable reduction of CI/CD iteration time.** The environmental gate's local
   measurement (rc.19 source, this host): satisfied in about 12 s; the CI-style refusal
   of a user-owned `age` in about 0.25 s, against roughly 7.5 minutes of build before the
   same failure in run 48773501823.

The full Phase 10 optimization program is not implemented by this record.
