# DevLog release candidate contract — v1

This contract covers production and verification of a candidate. The
[installation contract](../0291-configuration-surface-reduction-validation/standard-installation-contract.md)
continues to govern configuration ownership. Publication produces an *available*
release. Installation identity, what is installed, and what is actually running
belong to later lifecycle operations.

## Trigger and prerequisites

After review, merge the workflow through the ordinary protected `main` process.
Obtain separate human approval to dispatch it. In GitHub Actions, select
**DevLog Release Candidate → Run workflow → main** and provide:

- `release_version`: an unused `v`-prefixed SemVer prerelease, initially
  `v0.4.0-rc.1`. Internal Maven, Python and frontend versions are independent.
- `source_sha`: the full lowercase Git SHA. It must exist in the authorized
  `main` history captured by the dispatch and in the fetched `origin/main`.
  Select the reviewed integration revision when producing the first candidate.
- `confirm_public_release_assets`: affirm the publication audience when the
  repository is public. At implementation review `Hopeful117/devlog-ai` was
  `public`, so final Release assets will be public. The workflow rechecks
  visibility before publication and never changes visibility or access rules.

The shared `quality.yml` checks the exact source SHA. A separate read-only
runner tests the MCP module from that SHA. The release build uses the three
existing image Dockerfiles and exports the Java 21 Maven reactor's executable
MCP JAR from a BuildKit sandbox. `uv.lock`, `package-lock.json`, Maven descriptors
and wrapper files are source-pinned build inputs. The build logs report
tool versions and BuildKit-resolved Docker materials when provided. Base-image
tags, OS repositories and some upstream runner/tools can change; bit-for-bit
reproducibility is not claimed.

### GitHub access

| Stage | Job token rights |
|---|---|
| Preflight, shared quality and MCP tests | `contents: read` |
| Build and stage | `contents: write` for the restricted draft and `packages: write` for private OCI staging |
| Attest | `contents: read`, `attestations: write`, `id-token: write` |
| Verify and publish | `contents: write`, `packages: read`, `attestations: write`, `id-token: write` |

The release workflow runs on explicit dispatch from `main`. PR quality remains
read-only. There is no deploy action, release environment, or additional
permanent secret. The workflow uses the GitHub job token and GitHub's
attestation identity on hosted runners. Build and staging share a job so
unpublished binaries never pass through Actions artifact storage on this
public repository. All source builds run inside BuildKit sandboxes, without
access to publish credentials, the Docker socket or the runner's filesystem.
Tests that need Testcontainers run on separate read-only runners.
Only identity metadata crosses jobs. Verification and finalization share a
fresh runner with draft access, and do not pass the job token to the smoke
environment.

Before the first dispatch, a maintainer must confirm the namespaces
`ghcr.io/hopeful117/devlog-ai-{core,ai-engine,frontend}` are either new or
private and accessible to this repository's job token. A `404` under the
review credentials does not distinguish an absent package from an inaccessible
one. GHCR creates first uploads private by default. The workflow rejects
known non-private packages before push and requires a private metadata result
and authenticated pull afterward. If the job token cannot query package
metadata, link/access a package, create the release tag/draft, or produce or
verify an attestation, publication stops. Do not change settings or supply a
standing token as a workaround without human approval. Public Release assets
and attestation metadata do not grant pull access to the private images.
Consumers of images need an authorized GHCR credential with read access to all
three private packages; a GitHub Release or its manifest does not grant that
access. A consumer outside the repository must separately be granted package
access by an authorized maintainer. The draft's uploaded JAR and checksum are
restricted to authorized repository users and workflow credentials; after the
Release is finalized, its assets are public because this repository is public.
Thus image distribution remains access-controlled while the JAR, checksum and
manifest become publicly downloadable. Consumers that cannot use authorized
GHCR credentials can verify the JAR and manifest but cannot retrieve or run the
three images. Runners need the stage-specific token rights in the table above;
consumers need `packages: read`-equivalent access to each private image and no
GitHub write permission. Staged and published digests and GitHub Release assets
are retained under existing policies.

## Manifest and verification

`release-manifest.json` is strict JSON. `manifestSchemaVersion` is `1`;
`releaseVersion` labels the candidate, `source` gives repository and exact
source SHA, and `workflow` records workflow path, signing revision, run ID and
attempt. The workflow SHA can differ from the requested source SHA.

`artifacts.images` contains the exact Core, AI Engine and Frontend OCI names
plus SHA-256 digests. Attempt tags are for staging and retention, never
consumer identity. `artifacts.mcp` contains `devlog-mcp.jar` and its SHA-256;
the separate `.sha256` asset gives the same hash. `contracts` links to the
configuration contract and migration sources *at the source SHA*. These
links introduce neither a configuration schema version nor a database
schema version. `validatedPlatforms`, `validation`, and `provenance` describe
the tested scope, required proof policy, run and subject lookups. The manifest
contains no credentials or installation-specific state.

The verifier enforces exact components, OCI repository and digest syntax,
distinct image digests, MCP SHA-256, trusted external release identity,
required proof references, and the declared compatibility scope. It rejects
duplicate JSON keys and extra fields. OCI digests identify image content;
matching the JAR checksum checks byte integrity. Neither authenticates the
publisher.

The workflow signs the four staged artifact subjects (three OCI image digests
and the MCP JAR SHA-256) using the pinned `actions/attest` action and the
GitHub-hosted run's attestation permissions. Its custom predicate records the
release version, requested source repository/SHA, workflow path/SHA and exact
run ID/attempt. During remote verification, `gh attestation verify` is required
to validate the attestation against the expected repository, workflow path,
workflow signer digest, `refs/heads/main`, workflow source digest, predicate
type and hosted-runner policy. The verifier then compares the verified
statement's subject name/digest and full predicate byte-for-byte with the
expected release identity. Consequently the signed subject links to the OCI
content digest or JAR bytes, and the signed predicate links those bytes to the
version, source revision and exact run/attempt. The `release-manifest.json`
file is generated only after remote artifact verification and runtime smoke;
it is separately attested as a subject under the same identity policy. A
checksum is only an integrity comparison and is not a signature or publisher
authentication. This is the reviewed workflow's signed build statement; it
is not an independently reproducible build guarantee.

With an authenticated, attestation-capable GitHub CLI and authorized GHCR login, download
all three GitHub Release assets to one directory. Confirm the trusted source
and workflow/run identifiers from the approved release record independently
of the downloaded manifest. Set `RELEASE_VERSION`, `SOURCE_SHA`,
`GITHUB_REPOSITORY`, `GITHUB_WORKFLOW_SHA`, `GITHUB_RUN_ID` and
`GITHUB_RUN_ATTEMPT` to those exact values, then run
`python3 tools/release/release.py verify-artifacts <download-directory>` from
the trusted tooling checkout. The verifier checks the manifest signature,
the JAR and all three digest-addressed OCI subjects. A missing, unsupported or
invalid proof blocks publication. If the GitHub service cannot provide this
policy at first dispatch, consider an existing managed Sigstore-based
attestation workflow subject to a separate human review; there is no
checksum-only fallback.

## Publication, isolation and recovery

1. Preflight checks inputs and visible releases/tags. After shared quality and
   all four builds, the write-scoped staging step also checks drafts, reserves
   the unused version and uploads the JAR and checksum to that exact draft ID.
   The create response's numeric release ID is authoritative for subsequent
   reads. Reservation confirmation requires the complete matching-release
   listing to contain only that ID and a direct read to confirm the same ID,
   version, source revision, draft/prerelease state and empty asset list; the
   tag must still be absent. A successful listing that does not yet show the
   created ID, or a direct-read 404, is inconclusive and is retried at most
   three times (with 1- and 2-second delays). No second draft is created during
   reconciliation. A different/multiple ID, mismatched draft identity/state,
   tag conflict, authorization/infrastructure failure, or malformed response
   stops immediately; persistent non-observation also fails closed without
   uploading assets.
2. The workflow stages images privately without changing their digests, then
   attests the exact build output identities. A failure can leave individually
   usable images, an incomplete draft, or attestations. No release is available.
3. A fresh job downloads the JAR and checksum from the reserved draft,
   verifies their integrity and provenance, and pulls exact image digests from
   GHCR and verifies provenance, platform and source labels. It starts the
   images on an internal network, with no host ports, a new PostgreSQL
   volume, a synthetic OIDC realm, and independent synthetic secrets. No
   installed data, live identity or provider is used. It checks AI Engine
   capability health, Core reachability, the frontend and its Core proxy,
   then starts the JAR with Java 21 and checks STDIO discovery without
   calling any MCP tool. It disposes of its own test resources.
4. The verified manifest is created and attested. The job adds the manifest
   to the exact draft ID, downloads all three assets again, compares bytes
   and checks the asset identities before and after finalization. It creates
   the exact Git tag using a create-only operation and verifies the ref.
   Publication does not run an installer or deploy anything.

Dispatches share one concurrency group; do not queue multiple releases or
use GitHub's rerun feature. An attempt never overwrites an existing draft,
tag or asset. If a dispatch fails before reservation, a maintainer may start
a fresh dispatch after verifying the version is unreserved. If artifacts or
a draft remain, preserve the run and review what was written. Prefer a new
prerelease number; reusing the failed number requires an explicit,
independently verified human decision that its draft/tag are unpublished
and have been retired. The workflow never deletes historical artifacts.
If the response to final publication is lost, inspect the draft ID, tag,
assets and proofs before retrying anything. GitHub does not provide an atomic
transaction for inspecting assets, creating a tag and publishing a draft.
Maintainers must leave the reserved draft and tag under workflow control
during dispatch. The workflow serializes its own attempts, detects visible
changes, and verifies the result; it cannot prevent out-of-band maintainer
writes. After publication, signed subjects remain the verification authority
even if repository settings allow edits to release assets.

Compatibility is limited to this component combination on Linux/amd64 and
the Java 21 STDIO smoke test. The smoke harness uses source-controlled test
fixtures and a fresh schema, not a pre-existing installation. It validates
neither an installer nor full user workflows, additional platforms,
upgrades, rollback, restore, or reconnection of existing MCP clients.
