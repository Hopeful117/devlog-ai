# Story 0293 — human acceptance with explicit verification waiver

**Disposition: COMPLETED — accepted with an explicit waiver of the remaining
dedicated standalone-installation acceptance campaign.**

On 2026-12-07, the human project owner accepted the official `v0.4.0-rc.3`
release and its existing implementation, integration, release, provenance,
runtime-smoke, and independent verification evidence as sufficient for current
development objectives. The owner explicitly waived provisioning or requesting
additional hardware and waived another dedicated acceptance campaign. The
environmental limitation is acknowledged and accepted.

This is a human acceptance decision, not a technical pass of unexecuted tests.
The AC statuses below preserve the evidence established before the waiver.
No new lifecycle status is introduced. ADR-089 remains `DRAFT`.

## Established evidence

- Official public prerelease `v0.4.0-rc.3`, Release ID `472270945`, was
  published from authorized source
  `5bc916cfbad108a430540127ef903cb89d43ad4b` by successful release workflow
  run `47819091884`, attempt 1.
- Anonymous Release assets matched their published SHA-256 values. The v2
  manifest and standalone bundle provenance were independently verified under
  the expected repository, workflow, signer, source revision, and predicate
  policy. The bundle passed the canonical manifest, digest, inventory, and
  closed-content checks before safe extraction.
- The official `bootstrap fetch v0.4.0-rc.3` path subsequently succeeded in an
  empty credential environment. Public digest-addressed reads confirmed the
  three application images and the PostgreSQL/pgvector and Keycloak image
  manifests for `linux/amd64`.
- The release workflow passed its exact-byte artifact screening, shared quality
  and MCP checks, publication/provenance checks, and provider-free remote
  runtime smoke. The smoke did not perform the standalone browser-first-user
  journey, run MCP tools, or establish standalone persistence behavior.
- Historical `rc.1` and `rc.2` releases were not modified. No candidate stack,
  configuration, secret, synthetic identity, volume, or installation data was
  created during the independent verification.

## AC01–AC18 evidence status

| AC | Preserved status | Evidence and limitation |
|---|---|---|
| AC01 — Canonical v2 manifest | **PASS** | Exact v2 manifest was validated; release-tooling checks passed; signed subjects bind the three application images, MCP JAR, and bundle. |
| AC02 — Historical v1 | **PASS** | Historical v1 validation passed; published `rc.2` remains unchanged and is not classified as standalone-installable. |
| AC03 — Bundle identity and source binding | **PASS** | Manifest, bundle signature, source SHA, run identity, platform, compatibility scope, and bundle digest agree. |
| AC04 — Bundle minimization and screening | **PASS** | Release workflow exact-byte screening and independent inventory/content verification passed. |
| AC05 — Non-circular initial trust | **PASS** | External verifier checked manifest and bundle before safe extraction; bundle content was not the trust root. |
| AC06 — Anonymous official retrieval | **PASS** | Anonymous Release assets, attestations, and digest-addressed application/infrastructure image manifests were verified without GitHub or GHCR credentials. |
| AC07 — No checkout or local build | **BLOCKED — waived** | Official inputs were fetched and verified, but a clean installation was not run. |
| AC08 — Immutable infrastructure selection | **PASS** | Manifest pins PostgreSQL/pgvector and Keycloak by digest; anonymous `linux/amd64` manifest reads and release smoke passed. |
| AC09 — Minimal first-install journey | **BLOCKED — waived** | No standalone installation, first-user provisioning, or browser OIDC journey was executed. |
| AC10 — Local secret protection | **NOT TESTED — waived** | No installation configuration or secrets were generated. |
| AC11 — PostgreSQL and Keycloak initialization | **PARTIAL — waived remainder** | Release smoke checked the exact runtime combination and OIDC discovery; fresh-install database/user separation and Keycloak state persistence were not independently established. |
| AC12 — Fresh database migrations | **PARTIAL — waived remainder** | Core health passed against the release smoke database; fresh standalone migration-history acceptance was not independently established. |
| AC13 — Network and identity boundaries | **PARTIAL — waived remainder** | Release smoke passed OIDC discovery, frontend proxy, and the authenticated frontend-to-Core boundary; browser PKCE login and project authorization were not tested. |
| AC14 — Provider-free runtime | **PARTIAL — waived remainder** | Provider-free health/configuration smoke passed; absence of all provider calls and implicit synchronization/indexing in a standalone installation was not established. |
| AC15 — Persistent-state recreation test | **NOT TESTED — waived** | No synthetic state seeding or container recreation campaign was run. |
| AC16 — Source and active-install isolation | **PARTIAL — waived remainder** | Independent verification was checkout-free and did not touch active installations; standalone Compose isolation/recreation was not exercised. |
| AC17 — Fail-closed diagnostics | **NOT TESTED — waived** | No official-install negative-path campaign was run. |
| AC18 — Release and lifecycle boundary | **PARTIAL — waived remainder** | Separate release authorization, protected publication, official retrieval/verification, and historical-release preservation are evidenced; standalone installation validation remains outstanding. |

The approved WP01–WP09 mapping was not present in the checked-out canonical
Story or repository documentation and was not inferred. The AC01–AC18 contract
above remains the acceptance evidence record.

## Waiver, environmental limits, and accepted residual risks

The dedicated campaign was not safe or practical on the available host: its
Docker daemon contains active installations, and the host had approximately
0.8 GiB available memory and 2.9 GiB free swap at the final resource check.
Starting a multi-service candidate stack there would violate isolation and risk
active workloads. No VM was provisioned or started.

The owner accepts, for current development objectives, the residual uncertainty
that a fresh standalone installation may expose defects in secret-file
protection, database initialization and least-privilege separation, fresh
migrations, browser/OIDC and authorization, provider-free behavior, persistent
state recreation, source/installation isolation, and fail-closed diagnostics.
This waiver is not evidence that these risks are absent and does not authorize
an existing-installation migration, destructive operation, or use of real user
data or credentials.

## Additional evidence during actual migration

When an existing installation migration is separately authorized, capture
proportionate operational evidence from that real product use without treating
it as retroactive test coverage: verify the official release identity and
installed MCP JAR checksum; inspect the effective client configuration and
supervisor-loaded artifact; verify authentication, reconnect behavior, and
client compatibility without interrupting unrelated active sessions; and
observe secret handling, service readiness, and data preservation. Any
operation involving existing user data, credentials, backups, restoration, or
destructive schema changes must retain its separate authorization, backup and
recovery safeguards, and explicit go/no-go checks. Do not infer successful
rollback or restore from an application-image rollback.

## Lifecycle and delivery boundary

The canonical Story lifecycle is the existing `IN_PROGRESS` to `COMPLETED`
transition, which records a target commit. The project owner's explicit
acceptance decision is recorded here; the Story is completed at target commit
`5bc916cfbad108a430540127ef903cb89d43ad4b`. No new status or governance
mechanism is introduced.

This acceptance does not change ADR-089's `DRAFT` status or authorize a commit,
push, deployment, durable installation, or existing-installation migration.
