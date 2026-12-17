# HD-IL-11 — Development Distribution Implementation Checkpoint

**Status:** LOCAL IMPLEMENTATION COMPLETE — Development target identity now
flows through the protected update, activation, runtime observation, journal,
restart restoration, and recovery paths. Remote publication and genuine-candidate
validation remain unverified and unauthorized. Historical checkpoints are
retained below. ADR-092 is accepted.

## Initial checkpoint snapshot

This checkpoint continues HD-IL-10 in the product checkout
`reconcile/product-operations-integration` at
`c667f2aad9e270079aa068fa097047e1adb6a2b6`. The three pre-existing untracked
HD-IL-08/09/10 reports were preserved. The lifecycle reference checkout was
read-only. No Story Agent/DevLog request was made under the explicit assignment
boundary.

Approved REQ-11 and OW-01/02 were read from the lifecycle reference lineage.
The current product tree contains the release and operations workflows,
attestation verifier, official-only artifact cache, standalone deployment
manager and their tests. These establish the current Stable trust boundary:
`release.py` pins the official release workflow and `refs/heads/main`, while
`artifact_store.py` refuses un-attested candidate artifacts.

### Decision record at the initial checkpoint

`docs/decisions/ADR-092.md` captures a proposed Development/Stable separation,
exact-subject candidate trust, explicit opt-in and preservation of Stable
verification. ADR-090 remains proposed. ADR-091 is present on the inspected
lifecycle lineage but not in this product checkout; it was not copied or
modified. ADR-092 is not represented as accepted.

HD-IL-10 was corrected to reflect the human disposition: local implementation
and disposable synthetic validation are authorized; permanent personal
installation eligibility is not restricted to disposable targets; Claude
Desktop is selected as a future client; remote publication, existing
installation mutation, permanent activation, and protected HD-IL-09 resources
remain excluded. The earlier read-only Docker metadata inspection is disclosed
and must not be repeated.

### Blocker at the initial checkpoint

The implementation was not started. The minimum secure Development trust
contract and the current Stable verifier are identified, but this checkpoint
does not yet define or implement a complete candidate artifact contract,
durable acquisition/retention mechanism, or a separately gated manager update
path. No exact Development workflow/attestation policy has been reconciled
against the existing build, continuation, manifest and GHCR publication
contracts. Proceeding with only a candidate label, local checksum or test
success would violate REQ-11's provenance and subject-binding requirements;
reusing the current verifier as-is would incorrectly conflate Development and
Stable trust.

Context7 returned a monthly-quota error for current GitHub Actions/CLI
documentation and was not retried. Repository workflows and established
contracts were inspected, but no current external API documentation was used
to validate a new workflow or acquisition mechanism.

### Validation and safety at the initial checkpoint

- No application, test, workflow, runtime or Deployment Manager code was
  changed.
- No tests, builds, workflow dispatches, publications, GHCR mutations or
  permission changes were performed.
- No database, Docker resource, installation or external service was accessed.
- The protected HD-IL-09 destination, source storage and backup were not
  inspected, started, connected, queried, mounted, read or altered.
- No client configuration, permanent activation, provider, pilot, sync or
  indexing was performed.
- ADR-090, Freshness B1, A3, M-07/M-08, Story 0297 and Stories 0300–0302
  dispositions, Installation & Lifecycle suspension and Operational Acceptance
  `NOT STARTED` remain unchanged.

### Next authorization boundary at the initial checkpoint

Resume with a concrete, human-reviewed candidate contract that names the
durable storage and retention policy, trusted workflow/source-ref policy,
attestation predicate and subject set, candidate manifest schema, compatibility
evidence, manager opt-in and refusal rules, and how all packaged units are
acquired without entering Stable's official-only cache. Then implement and
test only in this worktree and disposable synthetic resources. Remote execution,
publication, existing-installation changes, permanent activation and client
configuration continue to require separate authorization.

## Continuation — local implementation

The human accepted ADR-092 and its technical contracts on 2026-12-17. This
continues the same worktree and branch; it does not replace the historical
checkpoint above. The previous missing-contract blocker is resolved.

### Implemented locally

- Added a strict Development candidate envelope with canonical-byte identity,
  exact source/workflow/run fields, closed artifact inventory, Development-only
  immutable image references, and a declared compatibility predecessor.
- Added independent attestation checks for the candidate manifest, OCI payload,
  and each application image. Verification requires GitHub CLI success plus the
  expected predicate and exact subject; it pins repository, workflow, workflow
  digest, source ref/SHA, OIDC issuer and hosted-runner policy.
- Added closed payload assembly, digest-based OCI acquisition, package
  destination/tag preflight, and a private, locked, atomic
  `development/candidates` cache separate from Stable's official cache.
- Added a manually dispatched, `main`-only Development workflow with exact
  source checkout, required quality/MCP gates, disposable compatibility
  rehearsal, pre-existing-public-package checks, and separate Development
  image/payload/manifest packages and attestations.
- Added explicit per-installation Development policy parsing and a
  non-mutating `development-inspect` command. It verifies candidate identity and
  requires the active release manifest to match the candidate's declared
  predecessor, checks the embedded release identity, and requires the selected
  Operations bundle to declare the exact Development candidate and embedded
  release-manifest digest. It never selects or activates the candidate.
- Extended `applicationTargets` compatibly: existing Stable digest strings are
  unchanged; new Development entries are closed typed objects binding both the
  candidate-manifest SHA-256 and embedded release-manifest SHA-256. Wildcards,
  duplicate entries, wrong-channel matches and mismatched candidate identities
  are rejected. The Operations bundle builder accepts
  `--development-target <candidate-manifest-sha256>:<release-manifest-sha256>`.
- Packaged the verifier with the Deployment Manager and Operations bundle
  inventories. Stable verification and the official artifact cache remain
  separate; no Stable verifier fallback was added.

### Validation

- `tools/release`: Development candidate, workflow and Docker-wrapper tests
  passed (52 tests).
- `tools/standalone`: Operations and Deployment Manager tests passed (104 tests).
- Stable publication/source/cache regression tests passed (29 tests).
- Deployment Manager deterministic inventory and candidate wrapper tests passed
  (10 tests).
- The continuation's focused Operations/Development policy selection ran 13
  tests successfully, including exact typed Operations target construction,
  cross-channel refusal, and Development inspection refusal when Operations
  does not authorize the pair. These overlap earlier Operations tests and are
  not an additional disjoint suite count.
- After the Operations target and Development inspection integration changes,
  `python3 -m unittest test_operations test_deploy -q` from
  `tools/standalone` passed: 108 tests, exit status 0. This supersedes the
  earlier 104-test result for the current Operations/Deployment Manager tree;
  it is a suite count, not a claim that all tests are unique across historical
  runs.
- Python compilation and `git diff --check` passed.
- The new workflow was parsed by the repository's PyYAML test dependency.
  `actionlint` was unavailable; the workflow was not dispatched.
- ORAS 1.5.0 was downloaded to `/tmp/opencode` and its release checksum
  verified. No registry login, push, pull, remote attestation, package change or
  workflow dispatch was performed.

### Remaining implementation gap and safety boundary

The Operations target gate is now channel-aware, but the update lifecycle is
still Stable-only. `preflight`, `update`, `install_release`, activation,
successful deployment records, restart-policy restoration, and identity
observation still resolve targets using the Stable manifest verifier and
Stable-shaped journal identity. Development candidate identity is not yet
persisted with staged release material or journal state. `reconcile` therefore
cannot enforce the original Development policy/evidence after interruption.
The candidate verifier is not yet the authority at the common update boundary.

The only implemented Development CLI is:

```text
deploy.py development-inspect <installation-root> <candidate-manifest-sha256>
```

It is read-only and requires an authorized selected Operations bundle; it is
not an update command. The new builder option describes the exact target
declaration, but does not itself install or select that Operations bundle.
Stable `preflight`, `update`, staging, journal, activation and reconciliation
remain unchanged. Repeated Development-to-Development updates and a disposable
Development activation demonstration have not been implemented or executed.
Accordingly, do not claim Development staging, preflight, protected update,
runtime observation, recovery, or personal-install update capability.

Remote workflow execution, actual attestation production, GHCR publication and
package visibility/permissions remain unverified and unauthorized. No existing
installation, protected HD-IL-09 resource, client configuration, permanent
activation, database or backup was accessed or changed. ADR-090 remains
**PROPOSED**; Freshness B1, A3, M-07/M-08, Story 0297 and Stories 0300–0302
dispositions, Installation & Lifecycle suspension and Operational Acceptance
`NOT STARTED` remain unchanged.

**Disposition: PARTIAL COMPLETION.** The exact Operations authorization gap is
resolved locally. The remaining concrete defect is that the shared update and
recovery path cannot consume a typed Development target while retaining its
candidate identity and channel-specific verification evidence. The smallest
remaining implementation action is to add a Development target resolver and
carry its typed identity through preflight, immutable staging, journal,
activation/runtime observation and read-only reconciliation, with Development
reverification on every operational authority boundary. This remains within
HD-IL-11 and ADR-092; it is not an external prerequisite or architectural
blocker. No commit or push was created.

## Continuation — protected Development update lifecycle

The former lifecycle gap above is closed locally. This continuation supersedes
the earlier “Remaining implementation gap” disposition; that text is retained
as historical evidence of the state before this implementation.

### Implemented locally

- Added typed Stable/Development target resolution. Stable still uses only the
  official release verifier; Development candidate materialization, evidence
  checks, Operations authorization, and explicit installation policy are
  separate and fail closed.
- Routed `development-preflight` and `development-update` through the shared
  protected lifecycle, preserving its confirmation, verified-backup, lock,
  staging, migration, and activation boundaries. Preflight output omits
  internal manifests, policy, and protected configuration.
- Bound Development candidate digest, embedded release-manifest digest,
  payload, compatibility evidence, source revision, verification evidence,
  Operations bundle, installation scope, and exact predecessor in the
  operation identity. Retained candidate evidence is installed separately from
  the release directory and rechecked for repeat updates/reconciliation.
- Added Development-specific activation evidence and runtime image resolution.
  Stable observations do not accept Development evidence; automatic
  Development-to-Stable switching is refused. Repeated Development updates
  require the active Development predecessor’s retained evidence and journal.
- Extended backup/recovery validation to preserve and check Development
  candidate manifests, verification evidence, embedded release identity,
  policy designation, and Development image subjects. Existing Stable backup
  identity remains compatible.
- Added coverage for candidate identity through journal/activation, exact
  Development-to-Development predecessor matching, mismatch/refusal paths,
  shared update confirmation and backup gates, recovery evidence, and CLI
  preflight output redaction.

### Final local validation

- `python3 -m unittest test_deploy test_maintenance test_operations test_recovery -q`
  from `tools/standalone`: **199 tests passed**.
- `python3 -m unittest test_development_candidate test_release_workflows test_discard_and_wrapper -q`
  from `tools/release`: **52 tests passed**.
- Stable publication/source/cache regressions and deterministic Deployment
  Manager inventory test: **29 tests passed**.
- Python compilation, `git diff --check`, and explicit trailing-whitespace
  checks for the untracked workflow/decision/investigation/candidate files
  passed.
- Repository smoke/build tests use fixtures. No actual Development workflow
  dispatch, remote attestation, GHCR publication/acquisition, genuine
  candidate, or disposable installation update was performed.
- DevLog Story Agent context was attempted for this continuation but returned a
  null execution error. The implementation and validation claims above are
  based on the current repository and local test output, not DevLog context.

### Boundary and disposition

Local implementation and synthetic test coverage are complete for HD-IL-11.
Remote provenance production, package visibility/permissions, and genuine
candidate end-to-end execution remain unvalidated and unauthorized; this report
does not claim operational acceptance or permanent-install readiness. Protected
HD-IL-09 resources, credentials, database, and backup remain untouched. No
provider, pilot, synchronization, ingestion, indexing, client configuration,
or real-data migration was performed. ADR-090 remains **PROPOSED**; the
Installation & Lifecycle and Agent Response Reliability dispositions remain
unchanged. No commit, push, PR, tag, or remote workflow dispatch was created.

**Disposition: LOCAL IMPLEMENTATION COMPLETE; REMOTE PROOF PENDING.** Ready for
human review of the local implementation and validation evidence only.
