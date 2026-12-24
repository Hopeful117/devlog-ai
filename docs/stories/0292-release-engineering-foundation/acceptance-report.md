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

## GHCR confidentiality incident and publication boundary correction

The human accepted SEC-01–SEC-10 for the scoped Piscina remediation and the
qualifications of the residual findings. PR #302 was merged at
`0f3f6f0a582563afd8030525f3ab4147fdb7ecbf`, with the initial release pipeline
and reservation fix already in its history. That integration SHA was both
the workflow and source revision of the second explicit dispatch,
[run `47746390745`, attempt 1](https://github.com/Hopeful117/devlog-ai/actions/runs/47746390745/attempts/1).
The input version was `v0.4.0-rc.1` with public Release assets explicitly
confirmed. Quality, the four builds, and staged artifact attestation issuance
succeeded. Reservation was functional on this execution: the corrected
step reserved draft [471802230](https://github.com/Hopeful117/devlog-ai/releases/tag/untagged-f384e947c812874a8f33)
and staged `devlog-mcp.jar` (SHA-256
`90eb16b1f580c54b37d17a0c792f671543a95286de7f326d594d912b30a01714`)
and `devlog-mcp.jar.sha256`. The log does not show whether reconciliation
was needed. The cause of the first reservation failure remains unknown.

The [staging log](https://github.com/Hopeful117/devlog-ai/actions/runs/47746390745/job/146391398539)
records the three writes on 2026-12-07 UTC. The
[verification job](https://github.com/Hopeful117/devlog-ai/actions/runs/47746390745/job/146393611091)
stopped at 04:14:28 UTC on `GHCR visibility is not private: devlog-ai-core`.
No Git tag, published Release, manifest, attestation verification, or remote
smoke resulted. The draft's numeric ID and two assets are retained. The
attestation bundles for the three exact OCI digests and JAR digest are
available by digest in the repository attestation API; they contain the
attempt-1 subjects and predicate. Reading a bundle is not verifying it.

The GitHub pages displayed `Public` and anonymous GHCR requests returned
`200` with the exact manifest digests on 2026-12-07 UTC (read-only
reconfirmation and layer examination around 04:29 UTC).

| Package owner: `Hopeful117`; tag: `run-47746390745-1` | Version ID | SHA-256 manifest digest | Staging log (UTC) |
|---|---:|---|---|
| `devlog-ai-core` | 1712464902 | `7046a225d0c305eaa8a146fc28cfd4861bcc61f9d7a3bc69c500be3326a68fbe` | 04:13:05 |
| `devlog-ai-ai-engine` | 1712466669 | `658bd70ad52e09183593b19df04ef8c2afe4d153f80b7b517f3c655553499464` | 04:13:38 |
| `devlog-ai-frontend` | 1712467738 | `5b1da8e75ce7105048fa70b698340e92ea48dddf6ffe79bc9ed4f20de413660e` | 04:13:57 |

These are staging timestamps, not the start of public exposure or package
creation timestamps. Each package page showed its link to `Hopeful117/devlog-ai`,
one tagged version, and a total download count of one at inspection.
That counter does not establish download timing or identity. The available
local API credentials lack `read:packages`; numeric package IDs, exact
creation dates, visibility history, untagged inventory and current Actions
ACLs were not independently readable. The staging guard at the old SHA
allowed a package metadata `404`. The log does not prove which branch of that
guard was taken or why the packages were public.

Read-only inspection verified the three manifests, three configs and 33
compressed layers by SHA-256. It examined OCI history and metadata and
scanned 24,059 regular files across all layers, including layers with
whiteouts. Core's runtime properties, AI Engine's copied source/configuration,
and the final Nginx configuration matched the public source revision. The
images also expose compiled Core and browser assets, system/runtime
dependencies and an AI Engine package cache containing upstream packages.
Core's nested dependency JARs were checked for common key/token formats.
Complete PEM blocks flagged in the two GnuTLS libraries matched public
upstream self-test fixtures. This static sample detected no live DevLog
secret, installation data or other confidential data; it does not rule out
unrecognized encodings, credentials or data. No image was executed, no value
from a credential match was printed, and no rotation was authorized.

**Containment pending human authorization:** preserve the signed subjects,
draft, run and redacted evidence. The owner should reconcile each exact
version ID/digest against the private administrative inventory, confirm
untagged versions and any consumers, then remove only the three named
versions if approved. Recheck anonymous retrieval by digest and tag after
removal; denial then cannot revoke copies already obtained. Do not remove
entire packages or unrelated versions as part of this proposal. No deletion
has taken place.

**Publication correction:** `v0.4.0-rc.1` is abandoned unpublished. The
approved strategy is fresh production of `v0.4.0-rc.2` after a separate
authorization. The common metadata check now gates preflight, OCI staging
and remote validation/finalization; uncertainty never authorizes a push.
The next candidate uses the new stable image names in the
[release contract](release-contract.md), with fresh provenance for those
exact names and digests. Native Actions access to private metadata and the
required private destinations are not yet demonstrated. No bootstrap push,
rerun, release dispatch, additional publication or deployment has occurred
in this correction. AC05, AC06, AC08, AC09 and AC10 still require real release
evidence; Story 0292 remains `IN_PROGRESS`.

### Containment recheck and synthetic bootstrap review gate

On 2026-12-07 at 04:38 UTC, the exact version pages and staging tag were
reconciled with the digest table above. Anonymous GHCR manifest requests by
digest and by `run-47746390745-1` all returned HTTP 200 with the expected
digest. A restricted local archive outside the temporary workspace retains
the unchanged original evidence, signed bundle lookups, redacted excerpts,
the new observation and SHA-256 checksums. The manifest, config and every OCI
layer digest were independently checked against the archive. No raw image
bytes or credential values were added to Git.

The running local installation's three component images were identified
through read-only Docker metadata. They used local `main-…` image tags with
no GHCR repository digests; no dependency on the exposed versions was found
in the active components or tracked build/run configuration. Other consumers
and untagged or alternative references remain unverified. The local GitHub
credential receives HTTP 403 with `read:packages` required for every version
lookup and for package inventory. No deletion request was sent. The owner
must use each exact version's **Delete version** action under GitHub Packages,
after matching the approved ID/digest/tag and checking consumers; never use
**Delete package**. Check administrative inventory and both anonymous
references afterward. The original observation of public access stands until
independently disproved after removal. Preserve the draft and attestations.

The public pages for all three approved replacement names returned 404.
Neither absence nor private visibility is proven. GitHub reports a protected
`main`, a public repository with zero forks observed, and a read-only default
job token; the checked-in PR workflow requests only `contents: read`.
GitHub documents that granular package access granted to a public repository
can also permit fork access. Repository defaults and the diagnostic's owner
trigger limit the reviewed workflow, but do not prove that other workflows
or untrusted refs cannot request package read access. No fork was created,
no package ACL was changed, and no synthetic push or native read proof has
occurred. Review `.github/workflows/ghcr-bootstrap.yml` and the package ACL
preconditions in the release contract before integrating or executing it.
Do not dispatch `DevLog Release Candidate` to qualify bootstrap.

## Containment closure and prospective public distribution

The owner reported removing the three old packages. The independent recheck
on 2026-12-07 at 04:54 UTC found 404 on the old package and exact-version
pages, no matching references in the redirected public versions listings,
and anonymous denial for all three digests and `run-47746390745-1` tags.
A known public GHCR control remained reachable. All three exact-version REST
reads returned 404; the administrative list returned 403, so full purge was
not verified. Reconciling these facts with the owner action establishes
confinement of the known public references, not deletion of copies obtained
earlier. The three OCI configs, 33 layers, redacted investigation evidence
and rechecks remain in the restricted durable local archive with checksums.
Static screening did not detect active DevLog secrets or installation data;
the known GnuTLS keys were public test vectors. This does not rule out
unrecognized secret formats. No rotation was requested.

The human accepted `GHCR_EXPOSED_VERSIONS_CONTAINED` within that scope.
`rc.1` remains permanently abandoned and unpublished. Its historical runs,
draft `471802230` with both assets, attestations and accepted dependency
qualification are preserved. **AC10 failed on `rc.1` under the then-current
private distribution contract.** The above incident and private-bootstrap
investigation sections are retained as historical evidence.

The owner subsequently approved public distribution, including OCI staging
before GitHub Release finalization after content checks. This policy applies
prospectively. `Hopeful117/devlog-ai` remains the source, Release and native
attestation repository. The retired private-bootstrap proposal is not part
of the workflow; its diff is retained separately in the restricted evidence
archive. BOOT-01–BOOT-08 are not applicable, not passed. The previous CONF
criteria are requalified as follows:

| Historical criteria | Prospective disposition |
|---|---|
| CONF-01, CONF-09 | Retained: exact names, consistent inventory and subjects. |
| CONF-02, CONF-05–07 | Replaced: positive identity/public metadata before build; content and conflict gates before staging; credential-free OCI retrieval, verified manifest and public Release readback. No private visibility gate. |
| CONF-03, CONF-04 | Retained as fail-closed destination checks: 404 or failed/invalid responses never authorize a push. Private-specific classifications are retired. |
| CONF-08 | Retained: minimum job permissions and protected write path. Anonymous readers need no registry grant. |
| CONF-10 | Retained with new negative paths: unsafe content, mismatched digest, uncertain destination and missing authorization block staging. |

| Criterion | Local or simulated evidence / real evidence still required |
|---|---|
| PUB-01 | Three exact public OCI names in the shared identity function and inventory verifier; requires real destination metadata and owner verification before dispatch. |
| PUB-02 | Owner decision recorded; the workflow requires a public repository and explicit authorization input. Real authorization is required for each dispatch. |
| PUB-03 | Local workflow ordering and synthetic screening of OCI blobs/layers, build metadata and nested JAR content before any artifact write. The real candidate must pass the same gate. |
| PUB-04 | Negative simulations block before reservation/upload/staging and redact matched values. |
| PUB-05 | The intended OCI retrieval path has no GHCR login or package grant. Real credential-free retrieval of all three `rc.2` digests is pending. |
| PUB-06 | The post-publication step uses unauthenticated downloads and byte comparison. Real public Release and tag verification are pending. |
| PUB-07 | Existing native signer, predicate and exact subject verification preserved; absent/failed proofs block in simulations. Real issuance and verification of all four subjects and the separate manifest are pending. |
| PUB-08 | Staging tags are not official release identifiers; draft readback, create-only tag and verified manifest remain necessary. Partial runs must be reported as such. |
| PUB-09 | Job declarations and dispatch checks reviewed locally; native staging rights remain to be established on the approved packages. |
| PUB-10 | Production remains separate from installation/activation; no active installation operation is included or performed. |

AC01–AC04, AC07 and AC11 retain their exact-version/source, artifact identity,
partial-publication and compatibility requirements. AC05 and AC06 still
require the real manifest and cryptographic provenance. AC08 now requires
anonymous OCI retrieval and a published public download check, while allowing
the job token to read the restricted draft. AC09 retains the remote,
provider-free smoke. AC10 applies the new authorization, content security,
write protection and redaction policy; AC12 still separates release
availability from installation and activation. No operational criterion is
promoted by the local simulations. No package provisioning, Git integration,
dispatch or production was performed for this revision.

Local validation passed all 32 release-tooling tests, shell syntax checks
and `git diff --check`. `actionlint` was unavailable; local YAML
parsing, inline shell syntax and structural workflow assertions do not
replace GitHub Actions validation. The three actual tracked build contexts
were exported and checked with Docker stubbed out. The content screening was
also replayed read-only against the three preserved `rc.1` OCI configurations
and all 33 layers; this is regression evidence, not candidate verification.
The three approved GHCR public pages returned 404 during preparation; this
is not proof of absence.
Owner inventory and separately authorized public provisioning remain
preconditions for `rc.2`.

## Final acceptance — v0.4.0-rc.2

The human accepted the production result and authorized Story 0292 closure
after documentary consolidation. The retained verdict is
**`FIRST_RELEASE_CANDIDATE_PUBLISHED_AND_VERIFIED`**. The earlier sections
above are historical evidence snapshots: their then-pending statements are
not rewritten. This final addendum records the subsequently completed,
operational evidence and supersedes those pending dispositions for `rc.2`
only. It does not reclassify `rc.1`.

### Exact release identity and artifacts

| Field | Final identity / evidence |
|---|---|
| Release | [`v0.4.0-rc.2`](https://github.com/Hopeful117/devlog-ai/releases/tag/v0.4.0-rc.2), GitHub Release ID `471905106`, published `2026-12-07T06:48:40Z`, `draft=false`, `prerelease=true`. The Release was deleted on 2026-12-24; the tag remains. See the [cleanup record](../../investigations/github-cleanup-2026-12-24.md). |
| Source | `Hopeful117/devlog-ai`, full commit `0da6dd6cb32cb850204958a05f03ef853f42b5dc`. The public tag ref resolves directly to that commit. |
| Workflow | `.github/workflows/release.yml`, workflow ID `443319815`, workflow SHA `0da6dd6cb32cb850204958a05f03ef853f42b5dc`. Workflow path, SHA, run ID and attempt are also recorded in the public manifest. |
| Production run | [Run `47765122624`, attempt 1](https://github.com/Hopeful117/devlog-ai/actions/runs/47765122624/attempts/1), event `workflow_dispatch`, actor and triggering actor `Hopeful117`; final conclusion `success`. Inputs were `release_version=v0.4.0-rc.2`, the exact source SHA above, and `confirm_public_release_assets=true`. |
| Core OCI | `ghcr.io/hopeful117/devlog-ai-release-core@sha256:7d5a41371ddea728960ea6093bc6842813fca337f1a1121b2b438eaf4e7483b1` |
| AI Engine OCI | `ghcr.io/hopeful117/devlog-ai-release-ai-engine@sha256:4cb97e0b2b27edb7c3f73ad1e476c602bf55f386b8063897f6a95ee4f8887c58` |
| Frontend OCI | `ghcr.io/hopeful117/devlog-ai-release-frontend@sha256:ca09b7ae5c03ae30caa0dde558ff541a770929fb985fb2504096192b96d6a67c` |
| MCP JAR | Exact asset name `devlog-mcp.jar`; SHA-256 `c1ba313ce371abb852b712961769e8f3d327ce510a3fd34712bba81d67bca61a`; size 39,475,003 bytes. The separately published `devlog-mcp.jar.sha256` is 81 bytes and verifies the anonymously downloaded JAR. |
| Manifest | Exact asset name `release-manifest.json`; SHA-256 `c58bd2c4fb4ac1bb4025907412763881b0e54970d023ffc739dd58899339f523`; size 2,604 bytes. Its public download was independently hashed and its content matches the release identity and artifact inventory. |

The manifest is the immutable artifact inventory for the candidate. It
contains only the three OCI references and MCP JAR identity as release
artifacts; it does not treat the administrative setup marker or its digest as
a release artifact.

### Provenance and operational evidence

The run's staged-artifact attestation is
[GitHub attestation record 77342911](https://github.com/Hopeful117/devlog-ai/attestations/77342911).
The separately created manifest attestation is
[GitHub attestation record 77343443](https://github.com/Hopeful117/devlog-ai/attestations/77343443).
The manifest also carries per-subject lookup references under
`https://api.github.com/repos/Hopeful117/devlog-ai/attestations/sha256:<digest>`
for the JAR, each of the three OCI digests, and the manifest digest
`c58bd2c4fb4ac1bb4025907412763881b0e54970d023ffc739dd58899339f523`.
The exact subject references are:

- JAR: `https://api.github.com/repos/Hopeful117/devlog-ai/attestations/sha256:c1ba313ce371abb852b712961769e8f3d327ce510a3fd34712bba81d67bca61a`
- Core: `https://api.github.com/repos/Hopeful117/devlog-ai/attestations/sha256:7d5a41371ddea728960ea6093bc6842813fca337f1a1121b2b438eaf4e7483b1`
- AI Engine: `https://api.github.com/repos/Hopeful117/devlog-ai/attestations/sha256:4cb97e0b2b27edb7c3f73ad1e476c602bf55f386b8063897f6a95ee4f8887c58`
- Frontend: `https://api.github.com/repos/Hopeful117/devlog-ai/attestations/sha256:ca09b7ae5c03ae30caa0dde558ff541a770929fb985fb2504096192b96d6a67c`
- Manifest: `https://api.github.com/repos/Hopeful117/devlog-ai/attestations/sha256:c58bd2c4fb4ac1bb4025907412763881b0e54970d023ffc739dd58899339f523`

The signed predicate type is
`https://github.com/Hopeful117/devlog-ai/attestations/release-build/v1`.

The workflow's `verify-staged` and `verify-manifest` operations completed
successfully in the remote-verification job. The source-pinned verifier calls
`gh attestation verify` for each exact subject and requires the verified
statement to match the trusted repository/workflow policy, signer/workflow
revision, source SHA, run identity, predicate type, artifact name and digest.
All required subject verifications therefore passed before finalization.
The run also records successful creation of attestations for four staged
subjects and for the validated manifest. Attestation issuance alone is not
used as a substitute for verification.

The production run records **“Exact four-artifact inventory and candidate
content checks passed”** before reservation, upload or OCI staging. The
three destination metadata checks passed, and the subsequent OCI staging
logs report the exact digests listed above. The remote-verification job then
fetched and checked the draft assets, ran verification with an isolated
anonymous GHCR configuration and without passing `GH_TOKEN` to the smoke
environment, and validated the manifest. Its provider-free smoke passed:
AI Engine capability health; provider-independent configuration read; test
OIDC discovery; Core health from AI Engine; Frontend HTML; authenticated
Frontend-to-Core boundary; and MCP STDIO `initialize` plus `tools/list`
without tool execution.

Only after these checks did the workflow attest the manifest, verify it,
finalize the draft and run public post-finalization verification. The final
step records **“Public Release assets and tag match the verified candidate.”**
Independent read-only checks additionally confirmed the Release metadata,
direct tag target, three anonymous OCI digest pulls, public manifest digest,
public JAR download and checksum. The historical draft `rc.1` ID
`471802230` remains `draft=true`, with its original `devlog-mcp.jar` and
`devlog-mcp.jar.sha256` assets unchanged.

### Final AC01–AC12 matrix

Evidence classes are identified per row: **static** means source/workflow or
contract inspection; **local** means a local validation; **simulation** means
deterministic negative-path tests; **CI** means the successful hosted checks;
**operational** means evidence from the actual `rc.2` production and
readback. The human accepts each criterion only within the documented scope.

| Criterion | Accepted result and evidence |
|---|---|
| AC01 — SemVer and exact revision | **Accepted.** Static input/ref/conflict guards plus operational dispatch, manifest, Release and tag all bind `v0.4.0-rc.2` to `0da6dd6cb32cb850204958a05f03ef853f42b5dc`; no silent substitution occurred. |
| AC02 — Controlled trigger | **Accepted.** Static `workflow_dispatch`/`main` controls; one authorized operational dispatch, attempt 1, with all exact inputs. The documented workflow has no ordinary-merge release or deployment trigger. |
| AC03 — Complete build | **Accepted.** Hosted shared-quality and MCP jobs passed; all four components were built from the same exact source revision and the build/stage job succeeded. |
| AC04 — Artifact identities | **Accepted.** Operational manifest and staging logs record three full OCI digests; the downloaded JAR's full SHA-256 matches the checksum asset. |
| AC05 — Versioned manifest | **Accepted.** The 2,604-byte schema-version-1 manifest binds source, workflow/run, platform, all four artifacts, provenance references, pinned contracts and bounded validation claims; its public SHA-256 is recorded above. |
| AC06 — Provenance | **Accepted.** Hosted signer created attestations for the four staged subjects and the manifest; exact subject/source/workflow/run/predicate verification succeeded under the configured policy before publication. |
| AC07 — Incomplete/conflicting publication | **Accepted.** Static guards and local deterministic failure simulations cover absent, partial, mismatched and conflicting states. Operational path reserved a fresh draft, verified exact contents and finalized only after successful checks; no overwrite occurred. |
| AC08 — Remote retrieval and readback | **Accepted.** Operational readback checked draft assets and anonymous GHCR retrieval. Independent anonymous pulls of all three full digest references and public Release/tag/JAR/manifest checks succeeded without rebuilding. |
| AC09 — Provider-free runtime | **Accepted.** CI passed; the isolated remote candidate smoke passed the seven checks listed above and made no tool execution or real provider call. |
| AC10 — Authorization and confidentiality | **Accepted for `rc.2` under the prospective public-distribution policy.** Explicit public authorization, exact inventory/content screening before exposure, public destination checks and scoped job permissions passed. No sensitive content was detected by the bounded screening. **Historical `rc.1` AC10 failure remains recorded and unchanged.** |
| AC11 — Compatibility claims | **Accepted within the manifest's scope only:** Linux/amd64, MCP Java 21, and same-release components against a fresh test database. No rollback, recovery, upgrade, ARM64 or desktop-OS compatibility is claimed. |
| AC12 — Lifecycle separation | **Accepted.** Static workflow/fixture boundaries and operational procedure establish publication/availability only. No installation, activation, deployment or active-installation replacement occurred. |

### Final PUB-01–PUB-10 matrix

| Criterion | Accepted result and evidence |
|---|---|
| PUB-01 — Exact OCI destinations | **Accepted.** Static identity/inventory rules and operational destination checks confirm the three named GHCR packages; manifest and anonymous pulls bind the full immutable digests above. |
| PUB-02 — Public authorization | **Accepted.** Owner approval is recorded in the task context; the actual dispatch carried `confirm_public_release_assets=true`, and the repository/destination authorization step passed. |
| PUB-03 — Pre-exposure screening | **Accepted.** Static ordering and synthetic screening regression tests precede writes; the actual `rc.2` exact-inventory/content screening passed before reservation or staging. |
| PUB-04 — Fail-closed negatives and redaction | **Accepted with evidence distinction.** Local deterministic negative-path tests establish that unsafe content, invalid/uncertain destinations, missing authorization and mismatches block publication and redact matches. Separately, the **nominal** `rc.2` operational screening passed. That nominal success is not claimed as execution of every negative path. |
| PUB-05 — Credential-free OCI reads | **Accepted.** Static consumer path uses no GHCR login/package grant for readback; actual workflow verification and independent isolated anonymous pulls succeeded for each exact digest. |
| PUB-06 — Public Release/tag verification | **Accepted.** The post-finalization workflow check and independent public metadata/tag/download/checksum/manifest checks passed. |
| PUB-07 — Attestation issuance and verification | **Accepted.** Four staged artifact subjects and the manifest were attested; the release verifier checked exact subject and identity claims successfully. The two attestation records and per-digest references are listed above. |
| PUB-08 — Staging is not release identity | **Accepted.** Static policy separates synthetic/staging tags from consumer identity; the final manifest contains only release artifact digests, and public verification confirmed the final candidate. |
| PUB-09 — Write controls | **Accepted within reviewed workflow scope.** Static job-level permissions and protected workflow path, operational public metadata checks, and successful authorized staging/publication establish the intended access path. This is not a claim about unreviewed workflows or package ACL changes outside this release. |
| PUB-10 — No install or activation | **Accepted.** Static lifecycle boundary and run/independent checks show no deployment, installation, activation or active-configuration change. |

### Preserved history and final limits

No earlier account is rewritten: the initial `rc.1` reservation failure,
subsequent reservation correction and its negative simulations, GHCR
visibility incident, owner-authorized confinement of known old image
references, historical `rc.1` AC10 failure, prospective public-distribution
decision, and integration of the publication-boundary corrections remain in
their original sections. The separately authorized synthetic provisioning
workflow first failed in run `47761316911`; the corrected workflow's
behavioral checks passed and run `47763851819` completed on the authorized
source. Its setup marker and common digest
`sha256:30fd4052b6f3f33c736ce3e1b8de04eaa5e9efd68a15a9f1b375a70384b90e48`
were administrative provisioning evidence only, not a release artifact.
The marker remains; no GHCR package or marker was removed or modified here.
The historical `rc.1` draft and assets remain intact, and `rc.1` is not
represented as conforming to its original contract.

The accepted SEC-01–SEC-10 qualifications remain as previously documented.
The prospective CONF-01–CONF-10 requalification above is retained.
BOOT-01–BOOT-08 remain **not applicable**, not passed. No acceptance
criterion was changed.

This prerelease establishes availability of distributed, verifiable,
mutually identified artifacts. It does **not** establish standalone
installation, updating an existing installation, data migration, restore,
rollback, ARM64, Windows/macOS support, operation with a real AI provider,
or the operational validation of Story 0287. Content screening is bounded
and is not universal proof that every possible secret is absent. `rc.2` is a
prerelease, not a stable release. The active installation was not replaced.
Stories 0286–0291 remain `COMPLETED`; ADR-088 remains `ACCEPTED`; ADR-089
remains `DRAFT`; Story 0287 operational validation remains suspended.

The canonical Story transition is intentionally separate from this report
and must be performed only after this document is integrated. At this
addendum's creation, the canonical Story 0292 status remains `IN_PROGRESS`.
The later documentation integration commit is not the source revision of
`v0.4.0-rc.2`. No new release, rerun, rebuild, installation, migration,
provider call, synchronization or projection refresh was performed.
