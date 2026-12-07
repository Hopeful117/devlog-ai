# Story 0292 — implementation evidence

**RELEASE_ENGINEERING_FOUNDATION_READY_FOR_HUMAN_REVIEW**

- UUID: `025a90ac-0692-4f46-814c-1d8b1c77aee0`; canonical status: `IN_PROGRESS`.
- Base and verified `origin/main`: `075ebba63d2cd9a556d22afec79970b2c96a40ad`.
- Branch: `story/0292-release-engineering-foundation`.
- Worktree: `/tmp/opencode/devlog-story-0292`.
- `DEVLOG_PREFLIGHT: DOCUMENTARY_EXCEPTION`; `STORY_AGENT_EXECUTED: false`;
  scope `RELEASE_ENGINEERING_FOUNDATION_GIT_INTEGRATION`. DevLog confirms
  canonical status `IN_PROGRESS`; the exception applies only to this authorized
  integration phase.

## AC01–AC12

| AC | Pre-publication status | Evidence and remaining boundary |
|---|---|---|
| 01 — Identity | Demonstrated locally; GitHub conflicts simulated | Version/SHA parser, Git ancestry on real test refs, no HEAD substitution, tests against existing draft/release and tag. |
| 02 — Controlled trigger | Demonstrated statically | `workflow_dispatch`, `main` guard, shared quality bound to the exact SHA. No ordinary push trigger to produce or deploy. |
| 03 — Complete artifact build | Local build demonstrated; remote run pending | Existing Dockerfiles and Maven reactor produced three Linux/amd64 images and the MCP JAR locally. The workflow reuses exact-source quality and packages the MCP JAR in BuildKit. |
| 04 — Artifact identity | Demonstrated deterministically; remote copy pending | Complete three-image inventory, OCI digest preservation on copy, separate JAR SHA-256, corruption and missing-artifact tests. |
| 05 — Manifest | Demonstrated locally | Exact schema and coherence checks, source-pinned URLs, required validation/provenance references, duplicate/extra fields refused. |
| 06 — Provenance and trust | Policy and negative paths simulated; remote proof pending | Verify GitHub signature and repository/workflow/revision policy, then compare signed subject and source/run claims. Runner OIDC, GitHub attestations and remote proof retrieval not exercised. |
| 07 — Publication safety | Simulated | Draft and create-only tag, readback before finalization, failure/partial/changed asset, version conflict and tag race tests. GitHub API integration pending. |
| 08 — Remote artifact validation | Mechanism implemented; remote proof pending | Fresh job fetches exact GHCR images and the JAR from the reserved draft, then checks the three draft assets by reading them back. No remote release artifact fetched in this implementation phase. |
| 09 — Provider-free runtime | Local smoke passed; remote proof pending | Isolated fresh database and identity fixture, disabled external capabilities, Core/Engine/frontend checks and MCP STDIO discovery without any tool execution. |
| 10 — Privilege and confidentiality | Policy and local visibility check demonstrated; job rights pending | Least privilege by job, guarded target audience, private GHCR check, fixed diagnostics, no permanent secret. Actual package access and job token grants pending. |
| 11 — Compatibility | Locally demonstrated in the bounded scope; remote platform proof pending | Linux/amd64, Java 21 MCP, same-release combination against fresh test data only. No rollback, recovery or upgrade claim. |
| 12 — Lifecycle separation | Demonstrated statically | Neither workflows nor scripts activate a release; smoke fixture has no host ports, deployment target or installed volumes. |

## Validation and GitHub prerequisites

- `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tools/release -v`:
  **15 passed**. Publish operations use a simulated `gh`; cryptographic
  verification results are simulated and no provider is used.
- `actionlint` 1.7.11 on both workflows, `bash -n` on release scripts and
  `docker compose … config --quiet` on the isolated fixture: passed.
- `bash backend/mvnw -pl mcp-server -am clean verify -B`: the initial 120 s
  attempt timed out. The longer attempt passed Core (2,335 tests, 5 skipped,
  no errors/failures) and the contracts module; MCP had 202 tests, 0 failures
  and 1 error. The MCP–Core test fixture did not load Core's existing output
  ceiling from its separate application configuration. The fixture now
  supplies that value explicitly; the runtime budget configuration is unchanged.
  The targeted rerun passed (1 test, 0 failures/errors/skips). Local reactor
  packaging passed with tests omitted in the packaging step; the executable
  JAR was repackaged with `BOOT-INF` and its SHA-256 verified.
- The exact MCP-only selector used by the release workflow passed all
  **202 tests**, with no failures, errors or skips. Surefire terminated its
  forked JVM after the normal exit grace period; Maven returned `BUILD SUCCESS`.
  The `DOCUMENTARY_STRICT` fixtures recorded zero generation, embedding,
  submission, investigation, ingestion and indexing.
- Three local Linux/amd64 image builds (`docker buildx build --load`) and
  isolated smoke passed. Project `devlog-release-smoke-166f68e08c84f83a`
  verified AI Engine health and `NOT_CONFIGURED` capabilities, read-only
  embedding configuration, isolated OIDC discovery, Core health, frontend
  HTML and proxy authentication rejection, and MCP STDIO tool discovery.
  Project containers, network and volume were removed. The local image tags,
  JAR and logs under `/tmp/opencode/devlog-0292-local.azz5c7` are evidence only.
- An independent synthetic OCI export with an isolated `docker-container`
  builder produced the same digest in Buildx metadata and the OCI archive
  descriptor. The default local Docker driver did not support OCI export.
  The workflow uses the container builder; the synthetic builder was removed.
- The new MCP BuildKit Dockerfile independently exported an executable JAR
  under `/tmp/opencode/devlog-0292-sandbox.M2FVhx`. Isolated-mode ZIP
  inspection found `BOOT-INF/classes`, the checksum verified, and the exported
  JAR passed STDIO initialization and tool discovery with networking disabled.
- GitHub default workflow permissions visible to the review account: `read`;
  workflow approval of PR reviews disabled. These are repository defaults,
  not proof that a future job will receive its explicitly requested grants.
- Repository visibility is `public`; published Release assets will be public.
  The explicit dispatch option is required in that case. The three target
  package metadata lookups returned HTTP 404 under review credentials;
  neither namespace absence nor job-token access is proven by that.
- No remote `v0.4.0-rc.1` tag or Release was found. The first dispatch must
  recheck availability and all actual policy permissions. No administrative
  GitHub changes were performed.
- Remote-dependent guarantees (GitHub OIDC/attestation issuance, protected
  registry access and copy, draft upload/readback and final publish) remain
  gated on the authorized dispatch. The local `gh` lacks `gh attestation`;
  the workflow checks the required CLI policy on the hosted runner before
  staging. The recorded local proof is not a production release attestation.
- Context7 quota prevented further documentation queries; relevant official
  [GitHub attestation](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations),
  [GHCR](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry),
  [Releases API](https://docs.github.com/en/rest/releases/releases) and
  [Buildx](https://docs.docker.com/reference/cli/docker/buildx/build/)
  contracts were consulted directly. Documentation does not establish
  runtime behavior in this repository.

## Diff and delivery boundary

- `.github/workflows/quality.yml`: exact-source reuse and stricter aggregate
  success check; PR continues to use its original event SHA and read access.
- `.github/workflows/release.yml`: dispatch, quality, build, draft reservation,
  staging, verification and explicit prerelease finalization.
- `tools/release/build.sh`, `registry.sh`, `github-release.sh`: archive and
  package production, identity-preserving staging, guarded draft/tag
  publication.
- `tools/release/mcp.Dockerfile`: isolated Maven packaging of the MCP JAR;
  no source build executes directly on the runner holding staging credentials.
- `tools/release/release.py`: input/manifest contracts, artifact integrity and
  provenance verification.
- `tools/release/smoke.compose.yml`, `smoke.py`: isolated no-rebuild runtime
  fixture, provider-free and MCP STDIO checks.
- `tools/release/test_release.py`: deterministic and simulated failure cases.
- `mcp-server/src/test/java/hopefull117/devlogai_mcp/mcp_server/integration/DevLogStoryAgentCoreHttpIntegrationTest.java`:
  make the Core output ceiling explicit in the synthetic MCP integration fixture.
- `story.md`, `release-contract.md`, `acceptance-report.md`: Story, operator
  contract and evidence.

No application source, deployment configuration or active installation changed.
No commit, push, merge, remote tag, GHCR publication, Release, or workflow
dispatch was performed. ADR-089 remains `DRAFT` and Story 0287 operational
validation remains suspended.

The security review identified premature exposure through public Actions
artifact storage and draft identity guards that could be stronger. The
implementation now stages binaries only in private GHCR packages and the
restricted Release draft, operates on a specific draft ID, requires complete
version lookups, and rechecks the verified asset identities around release
finalization. Consumer mode requires an attested manifest; staging mode is
explicitly separate. The remaining out-of-band maintainer race is documented
in the contract.
The follow-up review identified host execution of Maven next to write
credentials. MCP tests now run on a separate read-only runner and the
write-scoped runner packages the JAR inside a BuildKit sandbox, like the
three images. Host-side inspection uses Python isolated mode and never changes
the working directory to the selected source checkout; a simulated build checks
both properties.
The targeted independent follow-up closed the outstanding high finding and
reported no material issues in the revised build-to-staging boundary.

## Remaining release evidence

After review, authorize commit/push and PR; require the shared protected-branch
checks and separate approval of the merge. Then authorize the explicit
`v0.4.0-rc.1` dispatch for the reviewed full `main` SHA and confirm the audiences
and access. Capture actual build, attestation, package digest/visibility,
artifact-based runtime and draft asset readback evidence, independently reread
the published combination, and return for human acceptance. Release Engineering
cannot be declared complete until that candidate is produced and verified.

## Reservation correction and first remote attempt

The authorized first dispatch was run `47693311333`, attempt 1, using
`.github/workflows/release.yml` at workflow/source revision
`eb6a90ce1d93c2838a37285ec4e54c1c3d785afa`, with
`release_version=v0.4.0-rc.1` and
`confirm_public_release_assets=true`. Authorization, shared quality (including
the aggregate), and the read-only MCP tests passed. The build and complete
inventory validation passed. The job failed at “Reserve version and stage JAR
in the restricted draft”, before GHCR staging, attestation, remote retrieval,
smoke, or finalization. The failed-step log contains only
“Draft is no longer the sole version reservation”; it does not contain the
create response, reservation listing, or direct-read response. It therefore
does not prove a concurrent reservation or eventual-consistency behavior.

After the run, GitHub showed draft/release ID `471489616`, version
`v0.4.0-rc.1`, target revision
`eb6a90ce1d93c2838a37285ec4e54c1c3d785afa`, draft state, and zero assets. The
tag ref was absent and no published release was found. The runner did build
temporary OCI archives and a JAR; no remote image staging occurred, no
attestations were issued, and these build outputs are not retained or treated
as remotely verified artifacts. The logged ephemeral OCI digests are not
release references.

The deterministic defect identified in the reservation guard was its immediate
equality check: an empty successful list, a different ID, and multiple IDs all
collapsed to the same failure, with no bounded reconciliation and no explicit
classification. The correction retains exact-ID, version, source, draft,
prerelease, empty-assets, unique-listing and tag-absence checks. It retries
only successful-but-not-yet-observable listings and a direct-read 404, at most
three observations with 1- and 2-second delays; it never creates another draft.
Conflicting identities, malformed data, tag conflicts and authorization or
infrastructure errors fail immediately. Persistent uncertainty fails closed
before assets are uploaded. This is a conservative correction; the first-run
logs do not establish which transient/concurrent condition, if any, occurred.

Deterministic `tools/release/test_release.py` simulations pass for immediate
visibility, listing visibility after a retry, temporary direct-read 404,
persistent non-observation, conflicting/multiple IDs, wrong ID/version/source,
published state, a tag conflict, invalid JSON, and authorization/infrastructure
errors. The tests assert no second draft and no asset upload on failure.

Out-of-scope first-run observations: Node.js 20 deprecation warnings were
reported for pinned actions; the frontend SCSS warning exceeded its 4.00 kB
budget by 135 bytes; `npm ci` reported 50 audit findings (1 low, 29 moderate,
16 high, 4 critical). The aggregate count is not an exploitability assessment.
The run log contains no advisory/package-path evidence sufficient to determine
whether any critical finding directly affects a release artifact. This remains
an explicit security review blocker before publication; no dependency
remediation was attempted.

At this addendum, no rerun, tag creation, GHCR staging, attestation, published
release, deployment or installation occurred. Story 0292 remains
`IN_PROGRESS`; this correction is not integrated and awaits human review.

## Targeted frontend dependency security qualification

An isolated, lockfile-only audit was run on 2026-12-06 against frontend
`package.json` and `package-lock.json` from source revision
`eb6a90ce1d93c2838a37285ec4e54c1c3d785afa`. The lockfile Git blob is
`5dc036bd324dd278920ed8c797cac1cb0715dc7d`; its SHA-256 is
`ef9fb2469faa732fd9338f3c475fdb5d661387db270d5d20b95280fe4ac05afc`.
The package.json Git blob is `c1c399bff269d55c3d2346d5faab8590d015e44b`.
The structured report is retained outside the repository at
`/tmp/opencode/story0292-npm-audit.zPoIpM/audit.json`. The command was
`npm audit --json --package-lock-only`, run from a temporary copy with user and
global npm config disabled and no credentials. Tool versions were Node
`v26.10.0` and npm `11.19.1`; this is not a claim that those are the Node/npm
versions in the release build container.

This current audit reports 50 package-level vulnerability entries: 1 low, 29
moderate, 16 high and 4 critical, across the lock's 676 reported dependency
nodes. These counts are not exploitability counts and differ neither by
assumption nor endorsement from the earlier run's observed counts. The four
critical package entries reduce to **three distinct critical advisories**:
`@angular/build` is an aggregate entry via `piscina` and `vite`, not a fourth
independent advisory.

| Critical entry / locked version | Advisory and conditions | Candidate applicability |
|---|---|---|
| `cross-spawn` 7.0.6, transitive development dependency (also reached from CLI/lint tool chains) | [GHSA-ghv9-86vm-4v8m / CVE-2026-137199](https://github.com/advisories/GHSA-ghv9-86vm-4v8m), affected `<7.1.0`, fixed in 7.1.0. The advisory requires Windows batch-file execution with crafted arguments; it explicitly says other platforms are unaffected. | **Not applicable to the observed candidate build/runtime path:** release builds target Linux/amd64, including the Node 22 Alpine frontend build stage; the final image is Nginx and static output. Windows developer use is outside this candidate qualification. |
| `piscina` 5.2.0, transitive development dependency of `@angular/build` 22.0.7 | [GHSA-67c8-pqhq-4rmx / CVE-2026-102992](https://github.com/advisories/GHSA-67c8-pqhq-4rmx), affected `<5.3.2`, fixed in 5.3.2. It is an RCE gadget if `Object.prototype` has already been polluted and attacker-controlled inherited `ThreadPool.options` are consumed. | **Applicability uncertain in the privileged build pipeline.** It is a build-time dependency, not a declared frontend runtime dependency. The release workflow executes the frontend build in the BuildKit build job, whose job permissions include `contents: write` and `packages: write`; however, `GH_TOKEN` is explicitly supplied only to separate reservation/staging steps, not the build command or Docker build context. The build container is sandboxed. A targeted search of frontend application source found no `Object.prototype`, `__proto__`, or `JSON.parse` use that demonstrates a pollution primitive, but this does not prove no primitive exists in all executed dependency code. The required pollution-to-gadget path and the effect of this advisory on the privileged build boundary have not been independently ruled out. |
| `proxy-addr` 2.0.7, transitive development dependency through Angular CLI → MCP SDK → Express | [GHSA-jqcg-44mw-7w3h / CVE-2026-90711](https://github.com/advisories/GHSA-jqcg-44mw-7w3h), affected `<2.0.8`, fixed in 2.0.8. It requires Express proxy-address processing with a misconfigured short IPv4-mapped IPv6 trust subnet. | **Not applicable to the observed candidate runtime:** the package is marked development-only in the lock. The final frontend image copies only `dist/frontend/browser/` into unprivileged Nginx; it does not copy `node_modules`. The configured runtime proxy is Nginx to the Java backend, not an Express service using `proxy-addr`. |
| `@angular/build` 22.0.7, direct development dependency | npm marks this aggregate critical through `piscina` and `vite`; it is not a distinct advisory in addition to the transitive findings above. | **Build-time presence confirmed;** its downstream Piscina finding retains the uncertainty described above. |

No evidence shows the critical packages incorporated into the final frontend
image: all four lock entries are development-only, and the Dockerfile's runtime
stage copies the generated browser distribution rather than `node_modules`.
This establishes image composition boundaries from source configuration, not
byte-for-byte inspection of the ephemeral first-run OCI archive. The first
run's attestation gates never ran; in any case, provenance binds source and
artifact identity and is not evidence that dependencies are vulnerability-free.

The production-only audit also reports one high Zod finding and three high
Angular Router SSR advisories; these are separate from the critical-count
summary above:

| Production audit entry | Advisory and conditions | Candidate applicability |
|---|---|---|
| `zod` 4.4.2, transitive through `@angular/forms` | [GHSA-mrhx-c7xc-m3w5](https://github.com/advisories/GHSA-mrhx-c7xc-m3w5), affected `<4.6.6`; oversized constrained-collection validation can exhaust memory. The advisory requires application use of the affected Zod validation path with attacker-controlled input. | **No application-level Zod use was found** in frontend source. Angular Forms 22.0.8 declares Zod as a dependency, but inspection of the published `forms.mjs`, `signals.mjs`, and `_validation_errors-chunk.mjs` entry/chunk files found no Zod reference. The audit establishes lockfile presence, not that Zod is bundled or invoked by this SPA. No browser-bundle dependency trace was performed, so absence from the actual bundle is not claimed. |
| `@angular/router` 22.0.8, direct production dependency | [GHSA-ff3f-86qr-9cv3](https://github.com/advisories/GHSA-ff3f-86qr-9cv3), [GHSA-62vg-58rm-qff7](https://github.com/advisories/GHSA-62vg-58rm-qff7), and [GHSA-57xq-rjx2-v5xh](https://github.com/advisories/GHSA-57xq-rjx2-v5xh), affecting the listed Angular 22 versions in SSR-specific denial-of-service conditions. | **Not applicable to the observed candidate serving path:** `angular.json` configures a browser-only `@angular/build:application` target with no server target, the frontend Dockerfile copies only `dist/frontend/browser/` into unprivileged Nginx, and no SSR server entry point or `@angular/ssr` dependency is present in the application configuration. The package-lock mentions `@angular/ssr` only as an optional peer of `@angular/build`. This is a repository/configuration assessment, not a byte-for-byte audit of the ephemeral image. |

**Publication security gate:** the Piscina finding is not shown to be
exploitable, but the available evidence is insufficient to rule out the
high-impact RCE gadget in the frontend build executed within a write-permission
job. Before publication, obtain security-owner arbitration or remove this
uncertainty with the minimum compatible frontend build-tool update that brings
Piscina to at least 5.3.2 (likely through an `@angular/build` release that
resolves the fixed version), then rerun the lockfile audit and relevant frontend
build/quality checks. The production-only audit's `zod` and Angular Router
findings were separately reviewed as described above; neither demonstrates an
additional direct exposure in the configured candidate runtime, although
actual browser-bundle composition was not independently traced. No dependency
or lockfile change was made.

The audit qualification used the current npm advisory feed, so it is a
time-bounded snapshot. Context7 documentation lookup was unavailable due to
quota; advisory conditions and fixed ranges were checked on the linked
GitHub-reviewed advisory pages. No personal npm configuration or credential
was used.

## Piscina build-time remediation evidence

The approved remediation was performed in the dedicated worktree based on
integrated `main` revision `87cbce7e6675614eeeab98d636244ae7c973a055`.
Only the direct `@angular/build` specification changes, from `^22.0.7` to
`^22.2.0`; there is no override and no other direct Angular dependency
specification or resolved version changed. The lock resolves
`@angular/build` 22.2.0 and `piscina` 5.3.2. Angular CLI remains 22.0.7 and
the directly declared Angular framework/compiler packages remain 22.0.8.
The lock also resolves the builder's compatible optional peers at 22.0.8;
these do not become direct manifest dependencies. No force or legacy peer
resolution flag was used. A normal npm lock-only update selected incompatible
optional Angular 22.3.2 peers and failed with `ERESOLVE` under both npm
11.19.1 and the declared npm 10.9.8. The successful lock was generated by npm
10.9.8 using temporary optional-peer constraints in an isolated copy, then
verified against the final manifest and installed with ordinary `npm ci`.
The isolated constraints are not present in the worktree manifest.

On 2026-12-07, structured `npm audit --json --package-lock-only` reports from
isolated copies of the before and after manifests/locks were compared using
the same npm 10.9.8 and advisory feed. The package-level totals changed from
50 (1 low, 29 moderate, 16 high, 4 critical) to 48 (1 low, 30 moderate,
15 high, 2 critical). The `piscina` package entry and its critical
`GHSA-67c8-pqhq-4rmx` advisory are absent after the change. The two remaining
critical package entries are `cross-spawn` and `proxy-addr`; this bounded
remediation does not claim to resolve them or make the full dependency audit
clean. `@angular/build` is still reported through a separate low-severity Vite
finding. The machine-readable reports are retained outside the repository at
`/tmp/opencode/story0292-npm-audit-before/audit.json` and
`/tmp/opencode/story0292-npm-audit-after/audit.json`; results are time-bounded
to the observed advisory feed.

Validation on the dedicated worktree:

- `npm ci` with npm 10.9.8 installed 665 packages and left the lockfile
  unchanged (SHA-256
  `1aa65d1d6e2d32c0847eeda90edab6495d685f438439ba60e5a1579cf8106e08`).
- `npx ng test --coverage --watch=false` passed all 335 tests across 60 files
  when run with CPU affinity limited to two cores. An initial unrestricted run
  under host load had 12 test timeouts; the isolated rerun passed.
- `npm run build`, `npm run lint`, and `npm run format:check` passed. The build
  retains the existing 4.13 kB SCSS budget warning (135 bytes over 4.00 kB).
- `PLAYWRIGHT_SERVE=true PLAYWRIGHT_SERVE_PORT=18184 npx playwright test
  tests/playwright-test.spec.ts` passed both SPA smoke E2E tests.
- Buildx performed a no-cache Linux/amd64 build of the existing Dockerfile,
  including container `npm ci` and production build. The resulting unprivileged
  Nginx image served the SPA shell in a local smoke check; a local `backend`
  host mapping was supplied because the existing Nginx config resolves that
  upstream at startup. No application or Dockerfile changes were made.
- `git diff --check` passed. Only `frontend/package.json` and
  `frontend/package-lock.json` change the dependency graph; this acceptance
  report contains the corresponding evidence update. No application source or
  Dockerfile was changed.

This dependency remediation does not complete Story 0292 or authorize a
release dispatch, publication, deployment, merge, or human acceptance. Story
0292 remains `IN_PROGRESS`; the remediation PR and its CI checks remain subject
to review, and all release-production gates remain separate.
