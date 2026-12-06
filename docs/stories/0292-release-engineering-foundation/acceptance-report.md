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
