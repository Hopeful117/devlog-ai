# HD-IL-12 — Trusted Development Distribution and Operational Validation

**Status:** DEVELOPMENT CANDIDATE BLOCKED BEFORE PUBLICATION. All five
authorized Development packages remain public and linked to the intended
repository. Runs `50077937794` and `50084167901` passed authorization, source
validation, MCP, and shared quality, then failed in the disposable rehearsal
before publication. The local-image rehearsal correction is integrated and
advanced the update through `compose pull`; the latest run then failed during
target activation. Its harness output truncated the originating diagnostic, so
a bounded diagnostic-retention adjustment is being prepared before the next
candidate run. No candidate artifact was published and no installation was
changed.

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
indexing, Docker restart, pilots, and Story Agent/DevLog requests were not
performed.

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

## Blocker and next authorization boundary

The human completed the package-page changes. Read-only GitHub package metadata
now confirms all five packages are `public`, each is linked to
`Hopeful117/devlog-ai`, and each has exactly one version. The existing
`development_candidate.py check-destinations` preflight returned
`DESTINATIONS_READY` for an unused run tag. Anonymous manifest fetches with an
empty ORAS home directory succeeded for all five bootstrap tags. Thus the
package destination gate is ready. No undocumented API, alternate permission
grant, or unrelated package mutation was used.

No Development candidate workflow has yet been dispatched. As a result:

- No genuine candidate, GitHub Actions attestation, public immutable payload,
  or anonymous-public-access check has been established.
- No Operations authorization was created for a candidate.
- No disposable synthetic installation was prepared or updated.
- The remote protected update, successor identity, and knowledge-preservation
  demonstration remain unverified.

**Next step:** select the exact official Stable predecessor required by the
manual workflow inputs, then dispatch the authorized Development candidate
workflow from `main`. Verify the completed run and all candidate subjects
before proceeding to Operations authorization and the disposable installation
update.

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

## Final disposition

**PARTIAL COMPLETION — CANDIDATE PRODUCTION BLOCKED.** The workflow-history,
candidate-image, dynamic-module, tar-stream, and Compose-wrapper corrections
are integrated. Runs `50084167901` and `50090920697` failed during target
activation in disposable rehearsals, before publication. The latter's failure
was locally reproduced and traced to the mismatch between the rehearsal-only
image tag and the verified digest reference; an exact-map-only wrapper
translation and stronger bounded failure evidence are implemented and covered
by focused tests, but await PR/CI because GitHub's PR API is currently
returning HTTP 500. Candidate production and attestation verification,
acquisition, Operations authorization, and the disposable protected update
demonstration remain outstanding. No candidate was published and no permanent
installation was changed.
