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

- `release_version`: an unused `v`-prefixed SemVer prerelease. The next
  approved target is `v0.4.0-rc.2`; the `v0.4.0-rc.1` attempt was abandoned
  unpublished. Internal Maven, Python and frontend versions are independent.
- `source_sha`: the full lowercase Git SHA. It must exist in the authorized
  `main` history captured by the dispatch and in the fetched `origin/main`.
  Select the reviewed integration revision when producing the first candidate.
- `confirm_public_release_assets=true`: explicitly authorize public OCI
  staging and public GitHub Release assets from `Hopeful117/devlog-ai`.
  The workflow requires that repository to be public and rechecks its
  visibility before draft creation and finalization.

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
| Preflight | `contents: read`, `packages: read` |
| Shared quality and MCP tests | `contents: read` |
| Build and stage | `contents: write` for the restricted draft and `packages: write` for authorized OCI staging |
| Attest | `contents: read`, `attestations: write`, `id-token: write` |
| Verify and publish | `contents: write`, `attestations: write`, `id-token: write`; public OCI retrieval needs no package grant |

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

### Public destinations and provisioning

The official OCI destinations are `ghcr.io/hopeful117/devlog-ai-release-core`,
`ghcr.io/hopeful117/devlog-ai-release-ai-engine`, and
`ghcr.io/hopeful117/devlog-ai-release-frontend`. The public repository
`Hopeful117/devlog-ai` is the source, release authority, GitHub Release
target, and native attestation repository. The retired `rc.1` package names,
digests and attestations are excluded from `rc.2`.

All three packages must already exist and return public metadata for the exact
owner, name, container type and repository association. In preflight and
before staging the workflow reads the
[public user-package metadata](https://docs.github.com/en/rest/packages/packages#get-a-package-for-a-user).
Staging also checks the bounded version listing for conflicts with the exact
`run-<run-id>-<attempt>` tag. A missing or unreadable package, including HTTP
404, never authorizes creation. A malformed response, wrong association or
unknown tag availability blocks. These observations cannot make a registry
push atomic with package administration; avoid concurrent edits or writes.

Before any real dispatch, the owner inventories each exact name, including
untagged versions, and reconciles its repository link and **Manage Actions
access**. Do not overwrite any existing version or use a package of uncertain
identity. [GHCR creates a package private by default on first
push](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry).
If a destination is confirmed absent in the owner's inventory, a first push
of a separately approved `scratch` marker with a unique setup tag may be
needed. Use a reviewed, owner-authorized operation with native Actions
`packages: write`, containing only a fixed public text file and the public
repository association label. No candidate code, data or dependencies go
into that marker. If the package already exists, skip the first push.
After separate authorization, the owner uses **Package settings → Danger
Zone → Change visibility → Public** on each verified package that needs it.
GitHub documents that [public visibility cannot be reverted to
private](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility).
Keep write access limited to the intended repository and reviewed workflows;
no forks or PR jobs need package write privileges. Confirm public metadata
and anonymous access to the setup digest (or an identified existing version)
before dispatch. Do not create a PAT or let the release pipeline change
visibility or access settings.

### Boundary before exposure

The native workflow checks the exact source SHA and runs the shared and MCP
quality jobs before building. Release tooling exports explicit, tracked
Dockerfile inputs from that commit into separate Java, AI Engine and Frontend
contexts; `.git`, untracked `.env`, installation state and runner credentials
are outside these contexts. The Dockerfiles use explicit copy instructions;
the build receives no publication token or secret build arguments.

Before any reservation, artifact upload or OCI push, the staging entry point
checks explicit public authorization, the digests and exact four-artifact
inventory, the JAR/checksum, OCI platform and source labels, and targeted
content rules. It checks OCI config and history, the manifest/config/layer
hashes, and every distributed layer, including files removed in a later
layer. The JAR and nested ZIP/JAR entries are inspected without execution.
Known token formats, private key material, sensitive configuration literals
and installation paths block. Public certificates are allowed; the exact
public GnuTLS self-test keys are allowed only in the system GnuTLS library.
Malformed or unsupported required formats block; logs do not reveal matches
or potentially sensitive paths. This is bounded screening, not proof of the
absence of all possible secrets or a dependency audit.

Public OCI staging after these checks is intentional. A staging tag or an
accessible digest does not identify an official release. Only the published
GitHub prerelease and its verified, attested manifest identify the officially
validated combination. A failed run can leave accessible staging images and
an unpublished draft without an official candidate. Publication, installation
and activation are separate; an ordinary merge triggers no publication or
deployment.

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

Download all three GitHub Release assets publicly to one directory. Fetch the
OCI references by digest without GHCR credentials. Use the attestation-capable
GitHub CLI for cryptographic verification. Confirm the trusted source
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
2. The workflow stages images publicly after content validation, without changing their digests, then
   attests the exact build output identities. A failure can leave individually
   usable images, an incomplete draft, or attestations. No release is available.
3. A fresh job downloads the JAR and checksum from the reserved draft with
   the job token, verifies their integrity and provenance, and pulls exact
   image digests from GHCR with an empty registry credential configuration.
   It verifies provenance, platform and source labels, then starts the
   images on an internal network, with no host ports, a new PostgreSQL
   volume, a synthetic OIDC realm, and independent synthetic secrets. No
   installed data, live identity or provider is used. It checks AI Engine
   capability health, Core reachability, the frontend and its Core proxy,
   then starts the JAR with Java 21 and checks STDIO discovery without
   calling any MCP tool. It disposes of its own test resources.
4. The verified manifest is created and attested. The job adds the manifest
   to the exact draft ID, downloads all three assets again, compares bytes
   and checks the asset identities before and after finalization. It creates
   the exact Git tag using a create-only operation and verifies the ref. A
   subsequent unauthenticated read checks the published ID/tag and compares
   all three public download assets with the verified bytes. A failed public
   readback requires investigation; it does not automatically delete or
   roll back an already published object.
   Publication does not run an installer or deploy anything.

Dispatches share one concurrency group; do not queue multiple releases or
use GitHub's rerun feature. An attempt never overwrites an existing draft,
tag or asset. If a dispatch fails before reservation, a maintainer may start
a fresh dispatch after verifying the version is unreserved. If artifacts or
a draft remain, preserve the run and review what was written. Prefer a new
prerelease number; reusing the failed number requires an explicit,
independently verified human decision that its draft/tag are unpublished
and have been retired. The workflow never deletes historical artifacts.
The abandoned `v0.4.0-rc.1` is permanently excluded from production.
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

## Finalization protocol for v0.4.0-rc.2

1. Review the local correction and approve integration. Commit, push, and
   open a dedicated PR; require the six normal CI checks on its exact HEAD.
   After human approval, merge that HEAD and independently verify the
   integration SHA on `origin/main`.
2. Complete the separate public-package provisioning if required. Verify that
   `v0.4.0-rc.2` has no conflicting draft, Release, tag or active dispatch.
   Obtain separate authorization for one fresh dispatch on `main` with that
   version, the full approved source SHA and `confirm_public_release_assets=true`.
3. Let the workflow build all four artifacts, screen them, confirm the
   reservation and stage the exact bytes. Attest, retrieve by digest/checksum,
   verify cryptographic provenance, run the provider-free smoke, attest and
   verify the manifest, finalize, and compare the public readback.
4. Independently re-read the published Release and tag and check the public
   asset URLs and OCI digests. Report the job, provenance, smoke and public
   availability evidence against AC01–AC12 and PUB-01–PUB-10.
   Preserve the `rc.1` draft and historical
   evidence. On failure, stop for arbitration without cleanup, rerun or
   release substitution. Close Story 0292 only after human acceptance.
