# HD-IL-12 — Trusted Development Distribution and Operational Validation

**Status: PASSED — disposable validation.** Both genuine Development candidates
were published, acquired and verified. The protected update from
`v0.0.0-dev.50118235377` to `v0.0.0-dev.50129347850` succeeded and preserved
the synthetic knowledge baseline. Earlier blockers below are chronological
evidence. See [protected transitions](#protected-transitions) for final results.

**Human acceptance (2026-12-17):** Accepted for the bounded Development
distribution and protected disposable update demonstrated here. This does
not accept permanent commissioning, client adoption or global Operational
Acceptance.

## Scope and authorization

This report records the bounded continuation of HD-IL-12. The requested report
path was absent when inspected, so this file records the current evidence rather
than implying that an earlier report was present in the checkout.

Human authorization dated 2026-12-17 permits initializing and making public
only these five newly initialized Development packages, plus minimal bootstrap
workflow changes:

- `ghcr.io/hopeful117/devlog-ai-development-core`
- `ghcr.io/hopeful117/devlog-ai-development-ai-engine`
- `ghcr.io/hopeful117/devlog-ai-development-frontend`
- `ghcr.io/hopeful117/devlog-ai-development-candidates`
- `ghcr.io/hopeful117/devlog-ai-development-manifests`

No Stable package, general permission, existing installation, protected
HD-IL-09 resource, or unrelated package was changed. The accepted ADR-092
boundary and its separation of Development and Stable remain in force. ADR-090
remains PROPOSED. Deferred permanent-installation commissioning, client
adoption, provider calls, real-data migration, real synchronization/ingestion/
indexing, Docker restart and pilots were not performed.

**Deviation (2026-12-17):** Despite the restriction on DevLog requests, the
agent attempted `devlog_story_agent` and repeated the same-key request during
continuation. Both returned null execution errors without task IDs or context.
Server-side execution cannot be established from those responses. Further
HD-IL-12 work uses repository and direct execution evidence only.

## Repository and context evidence

- Checkout: `/home/ludo/workspace/devlog-ai-product-ops-integration`
- Branch: `reconcile/product-operations-integration`
- Local HEAD: `ac4108bb6feeb0bb67eaf7b1d359d054185fa265`
- `origin/main`: `01d996272eca66aecf7bad13b5f200fdbb15e260`
- Worktree was clean before this report was created.
- The existing Development workflow checks that every destination is public,
  linked to `Hopeful117/devlog-ai`, and does not already contain the run tag.
  It rejects missing package metadata and would currently refuse to proceed.
- GitHub documentation identifies first publication as the package creation
  route and the package page as the supported interface for connecting a
  repository. First publication created the packages privately, as expected.
- Context7 had previously reported quota exhaustion; it was not retried.
  Current workflow and package contracts below are additionally grounded in
  repository source and live GitHub metadata.

## Confidentiality screening

Before any Development runtime artifact publication, the repository's existing
bounded `tools/release/check_content.py` scanner was run over the exact
committed build contexts exported from `origin/main`:

`01d996272eca66aecf7bad13b5f200fdbb15e260`

The committed Java/Core, AI Engine, and Frontend contexts passed. This checks
those build inputs only; it is not a substitute for the workflow's required
screening of the exact built OCI images, MCP JAR, and standalone bundle. Those
artifacts have not yet been built or published. The bootstrap marker content
was separately passed through the scanner before upload. It is an 86-byte
plain-text notice stating that it is not a release, candidate, executable, or
runtime artifact.

## Package bootstrap evidence

Using authenticated GHCR publication, a single tag
`bootstrap-hd-il-12` was initialized on each exact authorized destination.
Initially, all five were confirmed through GitHub package metadata as
`private`, with `repository: null`. Following the human's package-page changes,
final read-only metadata confirms that all five are `public`, linked to
`Hopeful117/devlog-ai`, and still have exactly one version. No other tag was
created.

| Package | Package ID | Version ID | OCI manifest digest |
|---|---:|---:|---|
| `devlog-ai-development-core` | 18077023 | 1786841024 | `sha256:2ca2b9b7bf5901a54ceaad8eec2f4273e5bcc00458a951d91eecd92224b525f4` |
| `devlog-ai-development-ai-engine` | 18077026 | 1786841584 | `sha256:024b0b7b97400a67c24bbd59f5d268850e700f921b67da1ea059a869e8720f1a` |
| `devlog-ai-development-frontend` | 18077027 | 1786841996 | `sha256:6cf468ba93693618b3a091cc15e1dd4f794b0224a18ae6f9a7c1870db1c360a7` |
| `devlog-ai-development-candidates` | 18077028 | 1786842337 | `sha256:7816b01448ac7fd2c97d460f7f24612ef1602ae4e8e4fd4bd94c97e11eb4a892` |
| `devlog-ai-development-manifests` | 18077031 | 1786842690 | `sha256:70ac18bdfe666cc29a6caaae4133c38e8a9abb979e9ba17e7923b4913f5024a2` |

These are bootstrap marker objects only. Their OCI digests are not candidate
identities or release evidence. No Stable package was modified.

## Historical checkpoint — before the first dispatch

The human completed the package-page changes. Read-only GitHub package metadata
confirmed all five packages were `public`, each linked to
`Hopeful117/devlog-ai`, with one version each at that point. The existing
`development_candidate.py check-destinations` preflight returned
`DESTINATIONS_READY` for an unused run tag. Anonymous manifest fetches with an
empty ORAS home directory succeeded for all five bootstrap tags. Thus the
package destination gate is ready. No undocumented API, alternate permission
grant, or unrelated package mutation was used.

At this checkpoint only the package destinations had been verified.

## Continuation — candidate workflow attempt

On 2026-12-17, workflow run
[`50051092236`](https://github.com/Hopeful117/devlog-ai/actions/runs/50051092236)
was dispatched from `main` at
`01d996272eca66aecf7bad13b5f200fdbb15e260`, with official Stable predecessor
`v0.4.0-rc.23` and manifest SHA-256
`2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d`.
Authorization, deterministic fast validation, shared quality checks, and MCP
quality all succeeded. The build job constructed local artifacts but failed at
`release.py preflight built` with:

`Release validation blocked: Source SHA is absent from fetched origin/main.`

The tooling checkout used the default shallow history. The job's compatibility
rehearsal, image/payload publication, candidate-manifest creation, attestations,
and manifest publication were all skipped. Read-only package metadata still
shows exactly one version in each of the five Development packages (the
existing bootstrap marker); no candidate was published.

PR [#380](https://github.com/Hopeful117/devlog-ai/pull/380) integrated the
`fetch-depth: 0` correction for only the workflow-revision `tooling` checkout
at commit `a7923d59414afdbe55b480f009e47b7451b37cab`. Its workflow-contract
test and all PR checks passed.

Two later candidate runs provide additional evidence:

- Run `50055918506` reached the MCP test job but failed before candidate build
  because the runner could not download Maven 3.9.16. The exact MCP reactor
  command subsequently passed locally: 202 tests, zero failures.
- Run `50058725542` passed authorization, fast validation, MCP, and all shared
  quality gates; build and content screening passed. It then failed during the
  compatibility rehearsal with `Candidate immutable image pull failed`.
  Publication, attestation, and manifest-discovery steps were skipped. Read-only
  metadata still shows exactly one version in each of the five Development
  packages, their original bootstrap marker.

The code path rewrote an unpublished target-image reference to this run's
Development tag and invoked `docker pull` on that tag, despite the image already
having been loaded locally and publication intentionally occurring only after
rehearsal. This was the leading explanation for the generic pull failure. PR
[#381](https://github.com/Hopeful117/devlog-ai/pull/381) integrated the local
image inspection and reference-specific pull diagnostics at
`da3d389f5a35bfce2c7fdd58274fecbe9abd5406`. Its required CI checks passed; no
package publication resulted from the run below.

Run `50064451292`, dispatched from `main` at
`da3d389f5a35bfce2c7fdd58274fecbe9abd5406` with the same verified Stable
predecessor, passed authorization, fast validation, MCP, and shared quality.
The corrected local-image check advanced rehearsal beyond the prior failure.
It then failed while installing the Operations manager with
`AttributeError: 'NoneType' object has no attribute '__dict__'` in Python 3.14
`dataclasses`, because `MANAGER_HARNESS` dynamically executed the manager module
without first registering it in `sys.modules`. The repository's standalone
credential-store test already documents this importlib/dataclasses requirement.
The local correction registers dynamically loaded modules before execution in
both `load_manager` and the CLI harness, and removes the temporary registration
if module execution raises. A regression test exercises dataclass loading and
checks harness ordering. PR #382 integrated this fix at
`3dbdb5295d6d55aaf1d91ea67b06721c88f1a234`; all required PR checks passed.

Run `50070234067`, dispatched from that commit with the same Stable predecessor,
passed authorization, fast validation, MCP tests, and shared quality. It then
advanced through manager installation and into the disposable update, but
failed when `backup.sh` verified its newly generated encrypted archive:
`Recovery blocked: data follows the embedded manifest`. The failure is
reproducible with an authenticated streaming tar containing 100 payload
members: the tar reader's internal buffering can leave valid zero padding in
its adapter while the verifier's subsequent raw pipe read mistakes remaining
bytes for post-manifest data. The verifier now drains through the tar adapter
and rejects any nonzero bytes after the archive end marker; this still permits
standard zero padding and preserves the authenticated EOF check. Regression
tests cover both a large streaming archive and nonzero trailing data. The
focused archive tests pass; the complete release-tooling suite passes (255
tests) and the complete standalone suite passes (760 tests). Read-only GHCR
metadata after the run confirms that each of the five Development packages still
contains only its original `bootstrap-hd-il-12` tag and no candidate digest.
No publication or candidate attestation step ran.

The earlier observation about `v0.4.0-rc.20` was a false lead: that constant
selects the Operations-control predecessor used by the disposable fixture. The
application compatibility pair is constructed from the verified Stable
manifest supplied to the workflow (`v0.4.0-rc.23`).

The DevLog Story Agent preflight was attempted twice with the same bounded
request and idempotency key, but both calls returned an execution error with no
diagnostic or task identity. No DevLog engineering context was available; this
report's continuation evidence is from the workflow, current repository, and
GitHub package metadata.

Run `50070234067` entered `validate_candidate`, verified the designated
Operations-control predecessor `v0.4.0-rc.20`, and proceeded into the isolated
transition. The application source used for compatibility remained the
verified Stable predecessor `v0.4.0-rc.23`. The run then failed during
pre-update backup verification, so it did not establish a completed
candidate-to-candidate transition or compatibility acceptance.

The tar-stream correction was integrated in PR
[#383](https://github.com/Hopeful117/devlog-ai/pull/383), merge commit
`0927a92be24f3adab07936baeed83d9e34af1e39`. Run
[`50077937794`](https://github.com/Hopeful117/devlog-ai/actions/runs/50077937794)
was dispatched from that commit with the same exact Stable predecessor. Source
validation, MCP, and all shared quality checks passed. The candidate build,
local image loading, and rehearsal startup advanced past prior blockers; the
rehearsal then failed in the protected update's target `compose pull`:

`failed to resolve reference "ghcr.io/hopeful117/devlog-ai-development-ai-engine:run-50077937794-1": not found`

This is expected publication ordering: the Development tags are intentionally
not published until the compatibility rehearsal passes. The candidate-specific
Docker wrapper already intercepted direct image pulls, but Compose's `pull`
subcommand bypassed it and contacted GHCR for the unpublished tag. The local
correction keeps this behavior scoped to the disposable target rehearsal: when
the target release digest is set, the wrapper inspects all three exact
Development image references already loaded by this run and returns success
only if every local image exists. It does not publish or pull a Development
image. New wrapper tests verify the three inspections occur without invoking
Compose pull, and that a missing local image fails closed. The focused wrapper
suite passes (14 tests), the full release-tooling suite passes (257 tests), and
Python compilation plus `git diff --check` pass. Run `50084167901` passed all
quality checks and advanced through rehearsal startup, the pre-update backup,
and target image preparation. Run `50090920697` also passed all quality checks
and reproduced the target activation failure before publication. Its retained
redacted traceback identified the cause: after `compose create`,
`observe_runtime` rejected the disposable target containers with
`container project or image does not match the verified installation`
(`tools/standalone/deploy.py:556`). The deployment manager then correctly
recorded activation as unresolved; the generic reconciliation message was the
wrapper, not the cause. The failure occurred before target containers were
verified and before publication. The traceback does not distinguish whether
Compose's reported project or image identity differed. The fixture was cleaned
up by the harness, so this run's operation journal and container metadata were
not retained.

A diagnostic-only harness correction captures the bounded Compose service
identity, container image/project labels, and operation-journal stage before
fixture cleanup on subsequent failures. It does not expose container
environments or secrets. Its focused release-tooling checks pass; the
correction is committed as `269fcd9f`, but could not yet be submitted as a PR
because GitHub's pull-request API returned HTTP 500 on repeated attempts.
Publication and attestation steps remain skipped. Read-only GHCR metadata must
be checked again before any later publication attempt.

## Runtime identity mismatch follow-up

The pushed branch was verified at `1f7f5837fdb55cb47150bf5ba2d4bddfcec038a9`,
with `269fcd9f` as its parent; remote `main` remained at
`a8f3e770d3e664f8fadf12092e5359d26d4cde1e`. No PR references either pushed
commit. After checking branch/commit PR associations and GitHub API health, one
additional PR creation attempt still returned HTTP 500. The manual compare URL
is `https://github.com/Hopeful117/devlog-ai/compare/main...hd-il-12-execution`.

Focused source tracing and local tests reproduced the concrete mismatch.
`deploy.runtime_manifest`/the target manifest and `observe_runtime` expect
digest-pinned release image references. For rehearsal only, the validated
`CANDIDATE_LOCAL_IMAGE_MAP` translates each release digest reference to a
Development `:run-<id>-1` local alias; the Compose overlay uses that alias so
the unpublished image can be created without pulling from GHCR. But before
this correction, the disposable Docker wrapper did not translate `compose ps`
image identity back to the exact digest reference, nor did it translate the
manager's `docker image inspect <digest-reference>` to its mapped local tag.
Consequently, `observe_runtime` compared the reported run tag against the
verified digest reference and rejected it before reaching the configuration
image-ID comparison.

The correction is confined to the candidate rehearsal Docker wrapper. It
translates only exact references and tags from the validated three-component
local map; unmapped runtime images remain unchanged and therefore fail the
manager's strict reference comparison. The normal manager still independently
compares the container's image configuration ID with the local mapped
image's configuration ID. This does not equate an OCI manifest digest with
the image configuration digest and does not change production identity checks.
Focused tests reproduce the refusal before normalization, verify exact
digest-to-alias round-tripping for Compose status and image inspection, reject
unmapped image aliases, and verify failure evidence reports expected and
observed project/image identities, local mapping and operation stage without
secrets. These changes remain unmerged and unvalidated by CI because PR
creation is blocked by GitHub HTTP 500. The complete release-tooling suite
passes (260 tests), as do the two focused standalone runtime identity tests;
Python compilation and `git diff --check` pass.

## Historical publication blockers

**PARTIAL COMPLETION — CANDIDATE MANIFEST BLOCKED.** The workflow-history,
candidate-image, dynamic-module, tar-stream, and Compose-wrapper corrections
are integrated. PR [#386](https://github.com/Hopeful117/devlog-ai/pull/386)
merged after all required CI passed on head
`08413238c71e43da50307338eff56f9939093819`; merge commit and current remote
`main` are `f2ab8caefa1a17e5252f0fa11f8c84966b3e5f0c`.

Run [`50102093132`](https://github.com/Hopeful117/devlog-ai/actions/runs/50102093132)
was dispatched from that `main` commit with the verified Stable predecessor
`v0.4.0-rc.23` (manifest SHA-256
`2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d`). Its
authorization, deterministic source validation, MCP tests, shared quality
checks, candidate build, and disposable compatibility rehearsal all passed.
The first publication action, pushing the Core image to
`ghcr.io/hopeful117/devlog-ai-development-core:run-50102093132-1`, failed with
`error from registry: permission_denied: write_package`. Candidate manifest
creation, all attestations, subject verification, and immutable manifest
discovery were skipped.

After the run, read-only GitHub package-version metadata showed exactly the
original `bootstrap-hd-il-12` version in each of the five authorized
Development packages, with no `run-50102093132-1` version. The build job
explicitly requested `packages: write`, and repository Actions is enabled.
This evidence establishes a registry authorization failure but does not
identify which package-level or token authorization setting denied the write.
No package access, workflow permissions, or credentials were changed to work
around it.

After the human resolved the package settings, read-only metadata confirmed
that all five exact packages were public, linked to `Hopeful117/devlog-ai`, and
had Actions Write access. Run
[`50107800950`](https://github.com/Hopeful117/devlog-ai/actions/runs/50107800950)
was then dispatched from `main` at
`f2ab8caefa1a17e5252f0fa11f8c84966b3e5f0c` with the same verified Stable
predecessor. Authorization, fast validation, MCP, backend, AI Engine, frontend,
SPA smoke, and all aggregate quality checks passed. The exact-source candidate
build and disposable compatibility rehearsal also passed. Publication created
the following run-tagged subjects before manifest construction failed:

| Authorized package | Run tag | OCI manifest digest / payload digest |
|---|---|---|
| `devlog-ai-development-core` | `run-50107800950-1` | `sha256:5c7dcb95d942a1ecf5425efa8869068fe299e8443ac36c24772139897b9a5539` |
| `devlog-ai-development-ai-engine` | `run-50107800950-1` | `sha256:58524b78b96869ed7fc9e63e918102391b043f648478176a2ce203578f93b2d2` |
| `devlog-ai-development-frontend` | `run-50107800950-1` | `sha256:5d8afd80573c6d15b1c8d7324b52d9c336e06c23a0bbd86adff103592d7a71c3` |
| `devlog-ai-development-candidates` | `run-50107800950-1` | `sha256:410cd3ea168ea5b9f3993c713a5d72a64c67d72dbb9b389f6642c6928e758984` |

The failing step was `Create and attest candidate manifest, OCI payload and
images`, before any attestation command or immutable manifest-package
publication. Its exact diagnostic was
`Development candidate refused: candidate payload artifact is missing or
unsafe`. The workflow assembled payload files under `payload/`, while
`development_candidate.py create built` required the corresponding
`*.artifact` files under `built/`. Read-only version metadata confirms the four
run-tagged versions above and only the bootstrap marker in the Development
manifests package. These partial subjects are not a verified or acquirable
candidate; no delete or tag rewrite was attempted.

A local workflow correction copies the assembled payload artifacts into the
manifest-construction directory before invoking `create`. A workflow-contract
regression test asserts this ordering. The focused workflow suite passes
(25 tests), the candidate-tool suite passes (19 tests), the complete release
suite passes (262 tests), and `git diff --check` passes. The successful CI and
rehearsal results above apply to the uncorrected `main` revision, not this
local correction.

At this checkpoint candidate attestations, acquisition and operational
validation were still outstanding. Run `50107800950` remains ineligible.

## PR #387 — pre-dispatch verification

The actual manifest shell step with synthetic inputs bound all five staged
file hashes. Inspection of the pinned `actions/attest` source (`detect.ts`,
`predicate.ts`) showed that a predicate type alone selects custom mode without
the required predicate. The workflow now requests built-in provenance and the
verifier still requires SLSA v1. A local OCI layout reproduced the unwanted
`payload/` prefix; publishing from inside that directory round-tripped all five
synthetic files flat. The verifier preserves `oci://` literally, orders evidence
by component, compares V3 bare hashes to candidate digest values and binds the
flat PASS report to the nested release pair, including the exact predecessor.
The expanded release suite passed 263 tests. These local checks establish no
remote provenance.

PR [#387](https://github.com/Hopeful117/devlog-ai/pull/387) passed CI
`50115992938` at `a7e888b6315dad06f276537987f58771bb817342`. The merged tree
matched the checked head and remote `main` at
`a61315d7a0ef4574c4c230e936c551276d334042`. Fresh dispatch
[`50118235377`](https://github.com/Hopeful117/devlog-ai/actions/runs/50118235377)
used that revision and the pinned `v0.4.0-rc.23` predecessor above.

## Development successor rehearsal

The original source resolver only materialized official Stable releases.
PR [#388](https://github.com/Hopeful117/devlog-ai/pull/388) added an optional
Development candidate digest restricted to the Development workflow on main.
The trial acquires and verifies that candidate, binds the embedded version,
run, workflow revision and release hash, and observes its Development images.
Only the disposable trial maps identical component digests to the inner V3
names for backup consistency. This does not establish operational update proof.
All 266 local release tests passed. CI `50119208821` passed for
`218e687e1239651c28ec78ddaf8b1940373f5638`; the merge tree matched that head
and remote `main` was verified at `8b304759bdfacae266cc8007af8af68cb861b88a`.

## First genuine candidate — `v0.0.0-dev.50118235377`

Run `50118235377` succeeded, including its own rehearsal, all five attestations,
subject verification and immutable discovery publication. Read-only GHCR
metadata matched all five packages. Anonymous discovery resolved the envelope.
`development_candidate.acquire_candidate` fetched the manifest and payload into
a private Development store. Re-verification of the stored bytes succeeded;
all five verified SLSA statements identified `50118235377/attempts/1`. Docker
pulled each Development image by its exact digest. SHA-256 values:

| Subject | Digest |
|---|---|
| Candidate manifest content | `e761bf2b8e1d2c7ce42b40742497ddbe452ce2694c075f91d37cf3fe1b238b13` |
| Discovery OCI envelope | `5dbef7c37174fad95b5c04150dc93eff88a52e3ac29642d5274f84721ed8989f` |
| Payload | `3a704e6a52a300367bd00ee7ffb6c04ec72d4cb296790e8cdc5e70a81d99c1ef` |
| Embedded release | `b4a69b725e0b90f1c711de509b4975b7067f0f044a706cd443f3405a9611ed0d` |
| Compatibility report | `addcd0fe58807b1c7d307097aa86a9fe74c775212b7adcd21cab038e768e450a` |
| Core | `45466bfe980454375a1714528186267071afd6e42be3e3fa457f615f382f6e41` |
| AI Engine | `408b15bff9a171222ce8ebad1417c072b9e6fc58412be8ae125e56112298196a` |
| Frontend | `ccd8cbe2f06381170da8cbdc32939a8120cb43ccfc912262a5c48b21856e7ad2` |

Successor run [`50122340310`](https://github.com/Hopeful117/devlog-ai/actions/runs/50122340310)
was dispatched from `8b304759` with the first candidate's exact version,
candidate manifest digest and embedded release digest.

The rehearsal stopped during backup: the offline AI SQLite and credential
check used a separate `docker run --pull=never` with the inner release name.
Only the Development reference existed at that digest. Publication was skipped.
The trial wrapper now translates that exact predecessor AI reference for the
offline Python check. A mismatched digest stays unmapped. The real recovery
check passed locally against the synthetic volume using the first Development
image, as did all 266 release tests.

PR [#389](https://github.com/Hopeful117/devlog-ai/pull/389) passed CI
`50127070868` and merged at `ddbba248f26b1118e77a21f02e5ecde9f2135e10`.
Fresh dispatch [50129347850](https://github.com/Hopeful117/devlog-ai/actions/runs/50129347850)
used that revision and the same exact first Development predecessor.

## Verified successor — `v0.0.0-dev.50129347850`

The fresh run passed its own quality and compatibility gates, published and
attested all five subjects, verified them and published immutable discovery.
GHCR metadata and anonymous discovery agreed with the workflow. Supported
acquisition and re-verification in the private store bound all five subjects
to `50129347850/attempts/1`. The declared predecessor is exactly the first
embedded release `b4a69b725e0b90f1c711de509b4975b7067f0f044a706cd443f3405a9611ed0d`.

| Subject | SHA-256 |
|---|---|
| Candidate manifest content | `a87c79b9e27c25c43ad5defc84dd5e8df8c11fe8ab0bda698e82a0cf1335cf15` |
| Discovery OCI envelope | `ebbcdbe1350970f643ab8a71942293203004d20e82992f821605c82d367f6fa5` |
| Payload | `7badc897e92f76132aba0354e80d38b30de467e6185c0b2b0fb3d923f3e5a794` |
| Embedded release | `a08a09c50f1e7928aacaf759f154cbdc94b6db807417b461d745086d103501cb` |
| Compatibility report | `13ee3efbdab974383e54338d4ead1a2988c94aab3fe8624c5d092b0ba039a3cf` |
| Core | `b3b5a40a0b698c0b61e63f2e2eeb05e6d06daa0ef1a80d4e1849f23831652fc5` |
| AI Engine | `2e90dde9005a96850e8a6f3a00627cb1aeea199cd6dcac8a2651c8d3b411925a` |
| Frontend | `6110ed419e9e4cbe4d8dfa308a161e67b0e9443424ced0682f840f630ed9e4da` |

## Operations and disposable installation

The rehearsal installer substitutes a local archive hash for Operations
provenance. To use the official signer and unmodified installer, PR
[#390](https://github.com/Hopeful117/devlog-ai/pull/390) added a Development-only
mode to the Operations workflow. It accepts candidate/release pairs, runs the
prepublication gate, retains signed run artifacts and skips permanent release
publication. The gate rejects cross-channel and mismatched declarations.
All 75 Operations tests, workflow lint and deterministic build passed locally.
CI `50129403337` passed; the merge tree matched the checked head and remote
`main` was verified at `a6d28e8fbb5c9a97d97d5a49072af8155c2b889c`.

The private `DISPOSABLE` fixture started from verified `v0.4.0-rc.23` with
`v0.4.0-rc.20` legacy controls. Docker's default pools were exhausted, so only
the fixture's internal network received an unused /28. All five services
were healthy with verified image identities and no published ports. The
synthetic baseline includes a project, Unicode knowledge event, milestone,
Keycloak user, workspace file and decryptable test credential.

[Operations run 50134252724](https://github.com/Hopeful117/devlog-ai/actions/runs/50134252724)
passed integrity, build, gate and attestation on `a6d28e8f`. Permanent publication
was skipped; no `ops-501293` tag was present. The downloaded archive SHA-256
was `c3c3c2f42614320890a4a667cbdf54a8a917cd4373fdd867e27cbcf6722ca5d5`.
Online and bundled provenance checks passed. Operations manifest
`6dcc7be9db1858a6cb7355df0809f7cad5ccc2a77255bf85f825300a68e48095`
declared only the two exact Development candidate/embedded-release pairs
tabulated above. Neither release matched as Stable. A direct Python call
was refused because the lock owner was not the manager. The official
`deploy.py install-operations --bundle` CLI verified the archive and installed
it from `LEGACY` on `devlog-83e2c51f9908e44d`.

## Protected transitions

The selected manager returned `CANDIDATE_VERIFIED` with `DISPOSABLE` scope
and `COMPATIBLE` with backup readiness `VERIFIED` before each confirmed
`development-update`. Both used the same installation, isolated Compose
network and signed Operations selection. No rehearsal image aliases or
provenance substitutions were active. The second update used the first
Development release as its observed source.

| Transition | Journal operation | Verified backup set |
|---|---|---|
| `v0.4.0-rc.23` → `v0.0.0-dev.50118235377` | `7d47b3c8f40948c89bae6fe33816dcb2` | `7d1fd6d0-3399-42fc-825c-df2c74de666d` |
| `v0.0.0-dev.50118235377` → `v0.0.0-dev.50129347850` | `925ec9fcb4a94ac784e0427bcb695d56` | `cc7169a2-160c-49d6-b2a5-610d1afefedd` |

Both journals ended `SUCCEEDED` / `VERIFIED`, migration `SUCCEEDED`, with
restart policy `RESTORED` and the maintenance lock available. Independent
`recovery.py verify` checks authenticated both encrypted backups, matched
their journal backup IDs and found the exact source manifests. Backup SHA-256
values in transition order:

- `b11ef326d3fa5f1bd51761792657f819d8a57d6c295ee24415e013ac35dfd452`
- `e8b73e24335c8224eb1abe977241f6261bc97caa7ae00923bb4d333b5945badc`

After each transition the active marker, retained verified candidate,
release bytes and journal agreed. All five observed container IDs matched
the journal. Docker inspection matched the pinned image contents and the
three Development references in the corresponding candidate table. PostgreSQL
and Keycloak retained their pinned identities. All five services were healthy
with `unless-stopped` restored.

The SHA-256 of fixture observations and the complete ordered knowledge-event
and milestone rows was `df3c07266997b14aba552752be5c6c73d9fa37781d4a291076e508db6df4b05e`
before the first update, after each update and before teardown. The project,
Keycloak identity, workspace contents and synthetic credential decryption
checks passed each time. This demonstrates synthetic preservation and backup
verification; no restore or real-data exercise was performed.

After final isolation checks, project-scoped teardown left zero fixture
containers, volumes or networks. The private journal was retained. Stable
publication, permanent installations and client configuration were outside
this validation. ADR-092 remains ACCEPTED, ADR-090 PROPOSED; A3, Freshness B1
and existing Installation & Lifecycle and Agent Response Reliability
dispositions are unchanged.
