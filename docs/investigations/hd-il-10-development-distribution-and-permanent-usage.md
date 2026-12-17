# HD-IL-10 — Development Distribution and Permanent Usage

**Status:** Architecture preparation completed. The human disposition
authorizes HD-IL-11 local implementation and disposable synthetic validation;
it does not authorize publication, installation, activation, client
configuration, or an operational campaign.

## 1. Scope and evidence boundary

This investigation records the human-approved two-path direction:

1. **Development:** repeated, exact-source candidate updates for development
   and representative validation without official Stable publication.
2. **Stable:** separately authorized, trusted official distribution for
   durable installation and managed-client use.

It also considers permanent installation of the recovered HD-IL-09 database
and ongoing DevLog use, without accessing or restarting the stopped destination.
HD-IL-09's accepted boundary and limitations are recorded in its report and the
HD-IL-08 checkpoint.

Repository state inspected for this work:

- Product worktree: `/home/ludo/workspace/devlog-ai-product-ops-integration`,
  branch `reconcile/product-operations-integration`, HEAD
  `c667f2aad9e270079aa068fa097047e1adb6a2b6`.
- Lifecycle reference worktree: `/home/ludo/workspace/devlog-ai-reconciliation`,
  HEAD `547c5616373ee20f0c19230cd51c689870bd6556`. It contains pre-existing
  modified and untracked work; it was inspected read-only and not changed.
- The product worktree had only the pre-existing untracked HD-IL-08/09 reports
  before this assignment. Those reports were preserved.
- DevLog context lookup previously returned
  `STRICT_LOOKUP_UNAVAILABLE`; Story Agent execution returned
  `Error invoking method: execute null`. Per the assignment, neither was
  retried. Conclusions below distinguish repository evidence from inference.
- Context7's monthly quota was previously exhausted and was not retried.
  Claude-client-specific product support claims therefore remain unverified.
  The available Claude Code MCP documentation was consulted for orientation,
  not as evidence of this product's client adoption or compatibility.

The lifecycle reference documents approved REQ-11 and TA-07 direction:
independent Application, Operations, and MCP distribution identities;
candidate/official separation; conditional exact-artifact and evidence reuse;
explicit compatibility; immutable finalized releases; and publication,
acquisition, selection, activation, and observed runtime as separate states.
These documents provide approved requirements/workflow context, not an
amendment to ADR-090. ADR-090 remains **PROPOSED**. HD-IL-11 records the
Development/Stable candidate decision separately in proposed ADR-092.

## 2. Current evidence and gaps

### Development and Stable distribution

- The existing `.github/workflows/release.yml` is a manually dispatched
  official-release path. It validates an exact source SHA, builds the
  application images and supporting assets, attests, and publishes according
  to its configured authorization inputs.
- Local `tools/release/build.sh` can build from an exact committed SHA, but its
  output and the HD-IL-08/09 candidate artifacts are `UNTRUSTED_LOCAL`. This is
  not CI evidence, official provenance, Stable eligibility, or installation
  authority.
- `tools/release/candidate_upgrade.py` and the local candidate evidence
  mechanisms support bounded candidate checks; they do not supply a durable,
  trusted per-commit distribution channel.
- Candidate validation workflow artifacts have bounded retention (the
  inspected workflow uses GitHub Actions artifacts), and the official
  `artifact_store.py` reuses independently verified official releases only.
  ADR-090 D11 explicitly excludes validation-run candidate artifacts from that
  official cache. Therefore a short-lived workflow artifact is not a suitable
  permanent Development update channel.
- No implemented, trusted, durable Development distribution path was
  established. A Git push changes source availability, not the MCP JAR or
  runtime artifact a client executes.
- Stable distribution and Development candidate distribution must not share
  eligibility or provenance claims. Stable must remain the existing
  explicitly authorized official release path unless a later approved design
  changes it.

### Permanent installation and recovered data

- The standalone installation contract keeps immutable, identifiable release
  material separate from configuration, secrets, persistent data, backups,
  recovery keys, and mutable operation state.
- The existing deployment manager's official update/preflight path is
  fail-closed and official-release-oriented. It does not establish that a local
  candidate or the HD-IL-09 destination is eligible for installation or
  adoption.
- The stopped HD-IL-09 destination contains the recovered DevLog database only.
  The supported standalone topology also has a separately managed Keycloak
  database, identity/configuration state, workspaces, AI Engine stores and
  encryption keys, secrets/references, and operational state. No complete
  installation transfer, authoritative identity binding, or in-place transition
  of the recovered database was demonstrated.
- No safe minimum transition can be selected from the current evidence without
  first establishing the supported installation's exact identity, schema and
  compatibility, backup/recovery set, and permitted ownership/cutover effects.
  The source database/storage and the retained HD-IL-09 destination remain
  off-limits under this assignment.

### Permanent DevLog/MCP usage

- The MCP artifact probe in HD-IL-08/09 established STDIO initialization and
  tool discovery, not client adoption.
- Story 0294's current runbook supports only its existing OpenCode local STDIO
  path and requires independently verified release material. It explicitly
  does not claim support for other clients.
- Claude Code and Claude Desktop are distinct possible targets; repository
  evidence does not establish which is intended, nor a supported Claude launch,
  authentication/delegation, permanent path, update, reload/reconnect, or
  runtime-version observation procedure. Do not configure either client.
- Bearer forwarding and delegation remain owned by the existing supervisor and
  Core authorization paths. A client protocol handshake or stored config is
  not evidence of effective client configuration, authorized access, or
  adoption.

### Strict documentary retrieval

The HD-IL-09 strict documentary request returned HTTP 503
`SOURCE_REVISION_UNAVAILABLE`. It did not establish strict engineering-context
retrieval or freshness. Current source inspection shows that
`openDocumentaryCheckout` requires an already existing local checkout whose
`.git/HEAD` is a full SHA matching the requested revision when one is supplied;
unlike the normal current-revision path, it does not clone or recover the
checkout. A missing or mismatched workspace is therefore a plausible cause,
not a proven explanation of the HD-IL-09 failure. No sync, refresh, re-index,
or source reconstruction is authorized.

## 3. Proposed architecture for human decision

The following is intentionally **unnumbered proposed decision text**. ADR-091
already exists on the inspected lifecycle line of history, while ADR-090 is
specific to Operations and remains proposed. Do not assign a new ADR number or
silently rewrite either record until repository/Git numbering authority and
the intended canonical integration point are resolved.

### Human-approved direction and bounded implementation choice

1. **Two distinct distribution paths.** Development provides rapid,
   exact-source candidate acquisition and validation. Stable provides
   explicitly authorized official releases. Development candidates are never
   presented as Stable, official, or production-ready.
2. **Candidate identity and trust.** Every candidate identifies the exact
   source revision, build/run, artifact digests, declared inputs, validation
   evidence and conditions. Candidate evidence remains candidate-scoped and
   cannot confer official provenance. Mutable tags or version labels do not
   replace content digests.
3. **Durable acquisition.** The Development path must retain candidate bytes
   and their subject-bound metadata long enough for intended repeated
   acquisition, with an explicit bounded retention and availability contract.
   Do not rely solely on short-lived workflow artifacts or the official-only
   artifact cache. Reuse an artifact or proof only when its own identity,
   origin, compatibility, scope, trust and conditions remain applicable.
4. **Fail-closed installation eligibility.** Development candidates may enter
   only an explicitly designated disposable or permanent personal installation
   path after explicit opt-in and compatibility checks. The existing Stable
   deployment contract must continue to reject candidates. Candidate
   acquisition, verification, preparation, selection, activation and observed
   runtime remain separate assertions.
5. **Stable unchanged by default.** Stable continues through the existing
   official trust, release, attestation, remote verification, acquisition and
   compatibility contract. Publication remains separate from installation,
   migration, MCP adoption and activation.
6. **Permanent identity and data ownership.** A permanent installation must
   have durable installation-owned paths and stable identity. Immutable
   versioned artifacts remain separate from mutable configuration, secrets,
   identity-provider state, databases, workspaces, backups, keys and operation
   evidence. Transfer or recovery must preserve logical identity while
   establishing one authoritative writer; restore does not activate.
7. **Managed-client support is named and evidenced.** Claude Desktop is the
   human-selected future target. No support or adoption is established.
   Launch, authentication/delegation, effective configuration,
   process/artifact identity, update and safe reconnection need independent
   validation. Do not infer them from MCP protocol compatibility or change
   client configuration in HD-IL-11.
8. **Strict source readiness is explicit.** Strict documentary operations
   require an existing, correctly bound source checkout and requested
   revision. Before any separately authorized commissioning, diagnose the
   workspace/revision binding read-only and stop on mismatch. Never silently
   fall back to normal source resolution, synchronization, indexing, or
   knowledge generation.

This direction is consistent with approved REQ-11/TA-07 principles and the
human disposition for HD-IL-11. The durable candidate channel and trust-policy
boundary are recorded in proposed ADR-092. Permanent installation transition
and strict-source repair remain separately deferred.

## 4. HD-IL-11 implementation authorization and exclusions

The human authorized HD-IL-11 architecture finalization, local implementation,
focused tests and disposable synthetic validation. This authorization does
not include:

1. **Resolve governance and scope.** Reconcile this proposal with canonical
   REQ-11/TA-07, ADR-089/090 and the existing ADR-091 lineage; identify the
   canonical decision artifact and versioning authority. Keep ADR-090 proposed
   until human disposition.
2. **Specify Development candidate contract.** Select the acquisition/storage
   mechanism and retention/availability policy; bind candidate source/build/
   artifact/evidence identities; define candidate eligibility and explicit
   refusal at every Stable boundary. Prove ordinary correction does not require
   official publication.
3. **Specify Stable coexistence.** Map each Application, Operations and MCP
   unit to the approved independent identity and compatibility contracts.
   Reconcile ADR-090's `ops-N` proposal with TA-07's independent per-unit
   SemVer direction without retroactively renaming historical releases.
4. **Design permanent installation transition.** Inventory the complete
   installation data/identity set and current authoritative writer using
   authorized, read-only evidence. Define compatibility, verified recovery,
   target ownership, staged preparation, interruption reconciliation, explicit
   cutover, rollback/recovery limits and cleanup ownership. Treat HD-IL-09
   storage as a stopped recovery artifact unless separately authorized; do not
   assume it is the target installation database.
5. **Prepare the selected managed client.** Claude Desktop is selected for
   future work. Verify current client documentation and design a separate
   client-specific launch/configuration/authentication and safe-update
   procedure alongside the existing OpenCode path. No config edits or adoption
   claims are authorized here.
6. **Commission strict documentary access separately.** After a new bounded
   authorization, read-only establish project source ID, local workspace
   existence, HEAD and requested revision correspondence. Any source fetch,
   sync, refresh, indexing, or knowledge generation requires explicit separate
   authority; do not use these as automatic recovery.
7. **Validate in increasing risk order.** Documentary contract tests; exact
   source candidate build/acquisition and tamper/identity refusal; disposable
   Development installation/update and interruption reconciliation; Stable
   trust/remote verification; isolated named-client adoption/reconnect; only
   then separately authorized permanent installation/data transition. Keep
   evidence subject-bound and candidate trust distinct.
8. **Human gates.** Human acceptance remains separate from implementation.
   Obtain separate explicit authorization for source changes, CI/client
   configuration, publication, installation, database migration/cutover,
   client activation, or service restart. Operational Acceptance and Story
   acceptance remain human decisions.

## 5. Consolidated human authorization request

The human disposition for HD-IL-11 resolves the following:

1. HD-IL-11 may finalize the Development/Stable architecture, implement
   locally, run focused tests and validate only with disposable synthetic
   resources. Human ADR acceptance remains a separate gate.
2. Development candidate eligibility may include a specifically designated
   permanent personal installation; the earlier disposable-only restriction
   is rejected. This does not authorize permanent activation or mutation.
3. Claude Desktop is selected as the future client target. Configuration and
   adoption remain unauthorized.
4. The recovered HD-IL-09 destination, original database/storage and protected
   backup remain outside scope. No restart, connection, query, mount, read,
   alteration, restoration or migration is authorized.
5. Story 0297 and Stories 0300–0302 dispositions, Freshness B1, A3, M-07/M-08,
   Installation & Lifecycle suspension and Operational Acceptance `NOT
   STARTED` remain unchanged.
6. No remote workflow dispatch, publication, GHCR mutation, permission change,
   existing-installation mutation, permanent activation, AI provider, pilot,
   sync/indexing or privileged host operation is authorized.

## 6. HD-IL-09 bounded disposition

The human disposition recorded with this checkpoint accepts HD-IL-09 only
within its demonstrated recovery and read-access boundaries. This does not
resolve `SOURCE_REVISION_UNAVAILABLE`, promote `UNTRUSTED_LOCAL` artifacts,
establish freshness or strict documentary retrieval, authorize restart or
integration of the retained destination, establish permanent installation
compatibility, or grant Story/Operational Acceptance. See the bounded
acceptance record in `hd-il-09-isolated-real-data-recovery.md`.

## 7. Validation and limits

- No application, test, workflow, runtime, client configuration, installation,
  database, Docker resource, or external service was changed or exercised.
- No tests/builds, release workflow, remote CI, publication, sync, indexing,
  provider call, pilot, Story Agent, or AI provider was invoked.
- The HD-IL-09 destination was not restarted, connected to, queried, remounted,
  or altered. Its source database/storage was not accessed.
- A prior read-only Docker metadata inspection recorded in this investigation
  exceeded the intended boundary: the container was exited, restart policy
  `no`, and no ports were published. It was not a database connection or data
  mutation. Do not repeat that inspection.
- The lifecycle reference checkout was not modified; its existing dirty work
  remains untouched.
- `git diff --check` and final worktree/diff inspection are the intended
  documentary validation. This report does not claim operational readiness,
  Claude support, strict retrieval success, or human acceptance beyond the
  bounded HD-IL-09 disposition above.
