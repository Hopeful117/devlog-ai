# Provisional Engineering Story — Governed Additive Project Ownership

## Status and authority

**PROVISIONAL — implementation authorized by the explicit HD-IL-13 assignment
dated 2026-12-18; canonical registry allocation pending.**

Provisional reference: `HD-IL-13-ADDITIVE-OWNERSHIP`
Canonical Story number/UUID: **NOT ASSIGNED**
Governing decision: [ADR-093](../../decisions/ADR-093.md)
Baseline: `75614b933ad0df8d978b46f455b4a4a43565107b`

The human expressly authorized implementation, focused validation, commits,
push, PR, CI, integration, verified Development artifacts, protected source
activation, additive ownership recovery, and continuation of HD-IL-13
commissioning under this provisional documentary Story. The canonical DevLog
registry was unavailable and the failed Story Agent preanalysis requests must
not be retried. Reconcile this record with the canonical Story registry when
DevLog is operational; do not invent a Story number, UUID, task, synthesis, or
registry status.

ADR-093 is accepted as a documentary decision by the human, without a claimed
Decision registry UUID or registry transition. ADR-092 remains ACCEPTED,
ADR-090 PROPOSED, ADR-089 DRAFT, A3 and Freshness B1 remain in force, and
global Operational Acceptance remains suspended.

## Objective

Enable the verified human intended for the existing personal installation to
gain exactly one additive `PROJECT_OWNER` membership on the existing
`devlog-ai` project without changing any historical identity or membership.
Provide the minimum protected Core, persistence, Operations, bootstrap, and
deployment path required to establish the authority safely, activate the new
Core on the authoritative source, and continue the existing HD-IL-13
commissioning workflow.

## Approved direction

This Story implements the human-approved HD-IL-13 D1–D10 and C1–C10:

- Core owns a distinct exceptional additive ownership operation.
- The same human may be beneficiary and approver only for an explicitly
  enrolled personal installation; proofs and actions remain distinct.
- A trusted personal installation operator is distinct from project
  membership and ordinary domain permissions.
- Operator enrollment is explicit, durable, installation-bound, attributable,
  and protected; initial project creation does not silently enroll an operator.
- A temporary, exact-plan-bound, single-use authorization is consumed
  transactionally with the grant.
- Preserve host and identity-provider boundaries; do not claim protection
  against fully compromised host/DB administrators or identity provider.
- Use a forward migration extending V108 meanings without editing prior
  migrations or weakening V107/V108 guarantees.
- Add only the necessary protected Operations and bootstrap integration.
- Prove exact artifact compatibility after artifacts exist and before
  activation; compatibility is not an architecture-preparation prerequisite.
- Keep personal eligibility separate from Development eligibility.
- Keep human confirmation at protected operational and commissioning gates.

## Scope

### In scope

- Durable personal-installation operator enrollment and revocation evidence.
- Protected exceptional enrollment for the existing personal installation.
- The same explicit enrollment capability in future personal-installation
  bootstrap, without creating extra real installations for testing.
- Fresh human identity verification using the existing Core OIDC contract.
- A read-only one-project/one-beneficiary plan and canonical digest.
- Short-lived, revocable, single-use recovery authorization and exact local
  human confirmation.
- Atomic Core membership insertion, authorization consumption, V108-ledger
  receipt, and append-only change evidence.
- Selected-manager Operations plan/authorize/apply/reconcile integration,
  maintenance coordination, protection, durable intent, and uncertainty
  handling.
- Minimum exact-source protected update permit/manager adaptation needed to
  activate this Core on the current source, without copying permanent
  Development policy or weakening ADR-092.
- Isolated focused validation and genuine verified Development and signed
  Operations artifact production.
- Protected source application activation, operator enrollment, the one
  authorized additive grant, access verification, and direct continuation of
  HD-IL-13 after technical and human gates pass.
- Strict documentary readiness, Claude Desktop adoption, and genuine protected
  successor update as specified by the HD-IL-13 assignment.
- Provisional-to-canonical registry reconciliation when the service is
  available.

### Out of scope

- Managed-installation policy or two-human recovery procedures.
- General identity-provider, realm, or application-administration redesign.
- Ordinary/bulk membership administration, wildcard grants, owner removal, or
  ownership transfer.
- Historical owner attribution or changing any existing principal or
  membership.
- Weakening V107 or V108, direct SQL, or unrestricted REST/MCP recovery.
- Stable publication unless a demonstrated approved Development limitation
  makes it necessary and a separate human decision authorizes it.
- Global Operational Acceptance, unrelated lifecycle hardening, broad Docker
  cleanup, or any unrelated identity/retrieval/prompt policy.
- Agent Response Reliability implementation, pilot, or provider evaluation.
- HD-IL-14.

## Required contracts

1. **Personal designation:** only a durable successful enrollment record
   created by the selected verified Operations path establishes personal
   eligibility. A mutable config flag, Development designation, installation
   file possession, Keycloak realm administration, or ID token alone is
   insufficient.
2. **Operator trust root:** enrollment requires exact installation binding,
   local installation-administration context under the maintenance manager, a
   fresh Core-validated human token, and exact confirmation. Host/DB
   administrator and identity-provider compromise are explicit trusted-boundary
   assumptions, not claimed defenses.
3. **Enrollment:** one active operator per installation; conflicting/repeated
   enrollment refuses. Enrollment does not grant project access. Revocation is
   protected, attributable and append-only audited; re-enrollment requires the
   same explicit ceremony after revocation.
4. **Beneficiary and approver:** both are fresh verified human proofs. Same
   subject is permitted only for an enrolled personal installation and does
   not collapse the proof or confirmation steps.
5. **Authorization:** one operation, installation, issuer, project,
   beneficiary, approver, role, plan digest, and protection reference; expires
   after ten minutes, revocable before use, and single-use. Persist only a
   cryptographic hash of the bearer capability.
6. **Core operation:** exactly one new `PROJECT_OWNER` row for an existing
   owned project and beneficiary with no existing membership. Recheck all
   state under transaction/locking. Reconcile exact replay without applying
   twice.
7. **Persistence:** forward migration only. Extend V108 with distinct
   additive grant semantics and explicit provenance while retaining all
   historical rows and append-only protection. Membership, consumed
   authorization, grant receipt, and change evidence are atomic.
8. **Operations:** typed selected-manager operation only; no generic Compose
   unlock, raw SQL, arbitrary shell, REST/MCP path, or agent authority.
   Preserve existing journals, writer controls, protection, and recovery.
9. **Protected source update:** use a narrowly scoped exact-candidate,
   installation-bound, journaled one-time permit where permanent Development
   policy is absent. Preserve ADR-092 provenance and eligibility rules.
10. **Compatibility:** exact actual Application and Operations predecessors,
    candidate pair, migration, and recovery compatibility are verified after
    artifacts exist and before activation.
11. **No history rewrite:** V107 and V108 historical semantics and all
    pre-existing memberships remain unchanged.
12. **Human operation:** actual human authentication and exact approvals occur
    through the supported local interface. The agent must not impersonate,
    handle, request in chat, or provide the user's credentials or approval.
13. **Commissioning:** access is proven with actual human allowed access to
    `devlog-ai` and denial to an unrelated project. Continue the existing
    single-writer, strict-documentary, Desktop and successor gates; do not
    claim unobserved outcomes.

## Acceptance criteria

### Operator enrollment and authority

- **AC01:** no installation is eligible for this recovery merely because it
  has Development enabled or a mutable configuration value.
- **AC02:** exceptional legacy enrollment verifies installation identity,
  selected verified Operations, current local administration context, fresh
  human ID token, exact confirmation, and no conflicting active enrollment.
- **AC03:** future personal bootstrap exposes the same explicit enrollment
  ceremony; first-project creation alone does not enroll.
- **AC04:** enrollment and revocation are durably attributable and
  installation/issuer/subject bound. Conflicting or uncertain outcomes
  reconcile before retry.
- **AC05:** unauthorized local callers, unverified subjects, technical/service
  identities, delegated contexts, and wrong installation/issuer are refused.
- **AC06:** revocation prevents subsequent authorization issuance; re-enrollment
  is only possible through the governed ceremony after revocation.

### Additive grant

- **AC07:** planning is read-only and binds exactly one existing project and
  one human beneficiary without an existing membership. Ownerless projects,
  existing readers/owners, agent/service subjects, and all broader scopes
  refuse.
- **AC08:** plan digest binds installation, issuer, project, beneficiary,
  operator, action/role, current relevant state, authorization context, and
  protection reference; material drift invalidates approval.
- **AC09:** explicit approval issues one ten-minute, exact-plan, single-use
  authorization. Revoked, expired, consumed, cross-scope or modified
  authorization refuses.
- **AC10:** apply revalidates proofs and invariants under appropriate
  transaction/locks and atomically inserts one membership, consumes
  authorization, and persists the append-only grant/change evidence.
- **AC11:** rollback leaves no partial membership, receipt, consumed
  authorization, or misleading audit event. Exact replay reconciles; concurrent
  and conflicting requests cannot duplicate grants.
- **AC12:** audit includes installation, issuer, project, beneficiary,
  approver, authorization reference, operation, plan/protection references,
  inserted membership, outcome and time, but no raw token/capability/secret.
- **AC13:** V107 and V108 behavior is unchanged; V108 still rejects initial
  assignment to an already-owned project. Existing memberships remain
  unchanged.

### Operations, deployment, and recovery

- **AC14:** only the selected verified Operations manager can enroll,
  authorize, apply, revoke or reconcile; bypass attempts do not reach Core
  mutation.
- **AC15:** exact source update permit and journal preserve existing failed
  cutover evidence and do not claim historical success. Current source
  identity, active release, Operations and runtime are re-observed after the
  application update.
- **AC16:** operation requires current protection, maintenance coordination,
  durable intent and exact human confirmation; stale/missing/unknown required
  evidence refuses.
- **AC17:** exact signed Operations and Application compatibility is proven
  against the actual predecessor and migration before activation.
- **AC18:** isolated tests establish pre- and post-operation backup/restore
  semantics, including the grant receipt and authorization state.
- **AC19:** test coverage includes expiry, revocation, one-use, lost response,
  exact replay, concurrency, rollback, append-only enforcement, policy
  tampering, operator replacement, journal interruption, and V107/V108
  regressions.

### HD-IL-13 objective

- **AC20:** exactly one new intended human `PROJECT_OWNER` membership exists;
  all historical owner rows and principals are unchanged; actual access to
  `devlog-ai` succeeds and an unrelated project is denied for that human.
- **AC21:** the existing protected fresh-cutover workflow transfers at most
  one authoritative writer using a final fenced capture and independently
  verified protection. Original source and recovery resources remain
  preserved.
- **AC22:** strict authenticated documentary retrieval succeeds from the
  installation-owned workspace at the exact authorized revision without a
  trust exception or substitution.
- **AC23:** the actual Claude Desktop process loads the verified installation-
  owned MCP launcher/artifact, initializes, discovers tools, performs a
  bounded authorized read, and is denied unauthorized access.
- **AC24:** a genuine compatible successor candidate is applied through
  protected Operations; the post-update runtime and Claude Desktop use the
  actual successor identities, with protected data and ownership preserved.
- **AC25:** provisional Story and documentary ADR are reconciled with canonical
  registries when available. Any remaining registry limitation is reported
  without fabricated status.

## Validation

Use synthetic isolated fixtures for enrollment, Core, migration, concurrency,
Operations and recovery tests. Run focused backend and Operations tests first,
then the repository CI gates relevant to changed components. Reuse existing
evidence only where the changed code and contract leave it applicable.

Production source update, ownership grant, writer transfer, Desktop adoption,
and successor update are operational commissioning events, not substitutes for
tests. Each requires actual protected evidence and its mandatory human
confirmation. Never mutate the authoritative installation to create a test
fixture.

## Required implementation evidence

Record source commits, test outputs, migration behavior, operator enrollment
and revocation lifecycle, authorization issuance/consumption, operation
receipts, protected journal/protection evidence, exact artifact identities and
compatibility, actual human allowed/denied access, source and destination
writer observations, strict documentary retrieval, actual Claude Desktop
process/artifact evidence, successor update evidence, and registry
reconciliation state.

Do not claim acceptance for any unexecuted criterion. Do not claim human Story
acceptance on behalf of the human.

## Provisional implementation evidence — PostgreSQL fixture lifecycle

The 2026-12-18 HD-IL-13 continuation confirmed that three standalone PostgreSQL
fixture families removed containers without removing Docker-created anonymous
data volumes, with setup/readiness failures able to bypass ordinary teardown.
The exact 11 authorized residual `ops6-ident-*` containers were revalidated
against the candidate ledger and removed with `docker rm -f -v`; their attached
anonymous volumes are absent, protected volume identities were unchanged, and
observed filesystem availability increased by 557,682,688 bytes. At that
historical checkpoint availability remained below the unchanged 5-GiB
commissioning prerequisite; the exact subsequent recovery and current evidence
are recorded below.

The fixture implementations now register ownership-scoped cleanup immediately
before startup, verify fixture labels/image/anonymous-volume ownership and
exclusive reference, and remove only the inspected container ID and its
anonymous volume. Focused lifecycle tests passed (9 mocked cases; 2
Docker-backed success/readiness-failure cases); three existing Docker-backed
Keycloak/collation tests also passed with the corrected fixture lifecycle. No
residual test container or volume was observed. This does not claim cleanup
after SIGKILL, host or daemon failure.

The historical read-only inventory classified all 1,608 unreferenced anonymous
volumes as **C — PostgreSQL structure, provenance insufficient**. All match
the five marker signature of a real corrected-helper PostgreSQL fixture;
shallow structure/logical-size comparison found 240 exact reference matches,
one depth/type-only match, and 1,367 marker-only matches. These observations do
not identify their creating runs or prove contents disposable; none qualifies
as class A or B. Summed allocated bytes were 77,689,610,240, which is not an
independently reclaimable estimate or approval basis. Exact per-volume evidence
and the verified fixture signature are kept in private files under
`/tmp/opencode`; the investigation records the complete classification and
limitations.

### Provisional continuation — exact encrypted cohort removal

This continuation supersedes the earlier read-only inventory's statement that
no cleanup package was proposed and its contemporaneous below-threshold
availability measurement; it does not change the class C uncertainty assigned
to any volume.

The operator subsequently authorized conditional removal of only the exact
240-member encrypted-preservation manifest after per-volume correspondence and
fresh Docker eligibility checks. The broad Playwright process guard was a
temporary precaution in the one-off cleanup script, not a normative
repository/Operations lock. Bounded process inspection identified idle
OpenCode Playwright MCP servers rather than a running test campaign; one
process exited during observation. A fresh inspection of all current
containers found no mount of any approved candidate. Existing rehearsal
containers and the unrelated 1,368 historical volumes were not stopped or
removed.

All 240 external archive hashes and exact source identities were rechecked.
Each exact candidate was individually inspected for its local anonymous
volume identity, current container references, and matching archive before
ordinary non-forced `docker volume rm <exact-name>`; Docker's normal
reference refusal remained enabled. The private execution ledger records 240
successful removals, zero skips, all 240 names absent afterward, and all 1,368
excluded ledger members still present. The private ledger is
`/tmp/opencode/hdil13-preservation-private/execution-ledger.json`; it contains
the per-volume identities and is not included in this repository.

Filesystem availability increased from 2,873,356,288 to 12,586,942,464 bytes,
an observed increase of 9,713,586,176 bytes. The unchanged 5-GiB threshold is
now met. The official focused bootstrap preparation/capacity test passed
(1 test). The initial full standalone discovery exceeded a 120-second command
timeout (exit 137); a subsequent full run completed successfully with 787 tests
in 429.330 seconds (`OK`).

### Provisional continuation — current-main artifact and installed-manager gate

The current-main Development candidate from
`2bdb648e2f6a2886d54cffc4bd10c741111e6102` was acquired and independently
verified, including its attestations and isolated compatibility rehearsal
against the source installation's selected rc.23 release and `ops-11`.

Development-only Operations workflow run
[50358646118](https://github.com/Hopeful117/devlog-ai/actions/runs/50358646118)
completed successfully for `ops-12`. The exact archive SHA-256 is
`4f771912e2564a948c1ca25c71e50377e0d3d3c9f6346af6770cc705b06a1226`; its
Operations manifest SHA-256 is
`28d3d07066e0105a2ac1c2377622f805343a2eb727f043dc1f48d1c11e2afa95`.
The repository installer verifier accepted the downloaded Sigstore bundle,
and all 24 manifest-listed files verified. The artifact is bound to current
`main`, declares the exact Development candidate/release pair, and names the
actual source's selected `ops-11` as its sole Operations predecessor.

The actual source's official fresh-cutover preflight passed read-only. However,
the supported selected-manager `ops-11 install-operations` invocation refused
the verified `ops-12` archive before changing the source: `ops-11` accepts only
Stable string entries in `applicationTargets`, while `ops-12` declares the
exact Development target as a structured entry. The current-main
prepublication rehearsal did not establish compatibility with the actual
installed predecessor's parser. The source remains on rc.23 / `ops-11`;
no `ops-12` files or selector were installed, no fresh backup was created, and
the permanent destination remains absent. Do not bypass the selected-manager
contract or edit the source installation directly.

Accordingly, successful artifact signing and internal rehearsal do not satisfy
the actual-source Operations compatibility gate. Any bridge would require an
Operations version accepted by `ops-11` (Stable-only target semantics), then a
subsequent Development-target Operations version whose predecessor is
officially supported. The workflow currently obtains Operations predecessors
only from the committed supported-predecessor registry. Whether to authorize
that additional permanent Operations release and registry update is unresolved;
no such release, registry change, source activation, ownership grant, writer
transfer, or Desktop interaction is claimed. HD-IL-13 remains provisional and
unaccepted.

## Approved prospective-baseline extension (2026-12-19)

The human approved implementation of the exceptional prospective trust
baseline and the remaining HD-IL-13 commissioning sequence. This extends this
provisional Story; it does not create another Story, epic, or subsystem.
ADR-093 D6–D8 govern the new authority and evidence contract.

### Additional scope

- One Core-owned, exact-installation, pre-enrollment Exceptional Installation
  Recovery Authority (EIRA), established by selected verified Operations,
  fresh Core-validated direct-human authentication, local maintenance context,
  and exact final-plan confirmation.
- One immutable prospective baseline receipt per installation, atomically
  committed with EIRA consumption and append-only evidence; no reset or
  inherited ownership, operator, restore, deployment, or writer-transfer
  permission.
- A versioned, reproducible configuration observation limited to the members
  required by operator enrollment, ownership recovery, cutover, Development
  update, Operations succession, and applicable Desktop continuity. Secret
  commitments use the existing protected mechanism; values remain only in
  authenticated encrypted protection.
- Staged preliminary plan, authorized protection preparation, fresh
  independently verified protection, final re-observation and plan, fresh
  human confirmation, Core issuance/consumption, durable Operations intent,
  and reconciliation under the existing maintenance and writer controls.
- Only the exact current personal standalone installation is eligible.
  Managed, multi-tenant, unrelated, ambiguous, or unsupported installation
  classes refuse. The host, database administrator, and configured identity
  provider remain explicit trusted boundaries.
- Authenticated introduction from the actual ops-23 manifest and a
  demonstrated compatible successor are mandatory pre-publication gates.
- A narrow, exact-digest bootstrap path may acquire the original Development-only
  ops-23 workflow artifacts by their pinned run identity and verify the retained
  archive and Sigstore bundle offline. This path remains separate from
  `supported-operations-predecessors.json`, is Development-only, and does not
  change the Operations artifact distribution channel.
- Completion of the previously authorized operator enrollment, additive
  ownership recovery, permanent cutover, strict documentary readiness,
  Claude Desktop adoption, and one genuine protected recurring Development
  update, subject to their own human confirmation gates.

### Additional acceptance criteria

- **AC26:** EIRA can be established before operator enrollment and without
  historical ops-15→ops-16 continuity; current installation identity and
  personal scope are authenticated, explicitly designated and exact.
- **AC27:** EIRA binds all scope and final-plan evidence required by ADR-093;
  Core issues/verifies it and atomically consumes it with one baseline receipt.
  No caller boolean, environment flag, path assertion, agent identity, or
  backup key establishes authority.
- **AC28:** preliminary authorization is limited to protected preparation;
  actual protection is verified before final plan construction; final
  confirmation and fresh authentication bind the exact resulting plan.
- **AC29:** the existing maintenance lock is held across preparation through
  apply/reconcile; supported writers are fenced or quiesced as required and
  expected service restarts are re-observed. The lock alone is not writer
  fencing. Drift, invalidated protection, contention, uncertain effects and
  conflicting writers refuse.
- **AC30:** schema/canonicalizer version, effective configuration members,
  source/precedence and absent/empty semantics are explicit; secret values and
  guessable hashes never appear in ordinary evidence; protected reproduction
  is verified.
- **AC31:** original V109 activation, consumed permit, journals, receipts,
  backups, memberships and authoritative source data remain preserved;
  historical gaps remain unresolved and no historical edge is certified.
- **AC32:** baseline is immutable and single-establishment; exact successful
  replay is read-only reconciliation; conflicting replay, reset, invalid scope
  and unsupported observation schema refuse.
- **AC33:** each prospective consumer checks integrity, installation binding,
  schema support, current applicability and authenticated successor continuity
  while retaining its own operation-specific gates.
- **AC34:** authenticated Operations introduction names the exact ops-23
  predecessor and is validated using that predecessor implementation against
  isolated synthetic state without adding ops-23 to the legacy predecessor
  registry; one later compatible successor consumes the baseline before
  artifact publication.
- **AC35:** separately enrolled operator and additive owner use existing
  ADR-093 controls; actual allowed access to `devlog-ai` and denial for an
  unrelated project are demonstrated without changing historical memberships.
- **AC36:** permanent writer transfer, strict documentary retrieval, actual
  Claude Desktop process/tool/access verification, and a distinct protected
  successor update are demonstrated before HD-IL-13 completion is claimed.

## Provisional implementation evidence — authenticated ops-23 bootstrap path

The original Development-only Operations workflow run
[50505785939](https://github.com/Hopeful117/devlog-ai/actions/runs/50505785939),
attempt 1, completed successfully from `da7ce9862df170ff4d190f5b0cbb6a656ebb66ea`.
The original archive (`a3a5beac6f761a3b69802ee29cb1d254b1cbb6296689075331ebdf36f464e50a`),
manifest (`c04577d64174f8e776b1313fd5ceeb82c781fd12710a529aa8b0a04a6e14d5e8`),
and Sigstore bundle
(`a07a304a1491d31cce348f6728d0fd6ed0c727befdc2fdcd331d88439befb89d`) were
recovered from the authoritative installation's retained transition history.
The existing offline Operations provenance verifier accepted the archive and
bundle against the manifest's release workflow/source identities. The retained
transition receipt independently records the exact prior Operations manifest
`710e1fc5a17d07d6ad681ad1098272bf3b86c7031a6b63597d5a5782096f1243` and the
selected ops-23 manifest above.

The builder and release workflow now have a separate exact-pin acquisition
path for this non-release predecessor. It is mutually exclusive with the
normal Operations predecessor resolver and restricted to Development targets;
the legacy `supported-operations-predecessors.json` remains unchanged and does
not contain ops-23. The prepublication gate independently verifies the pinned
archive/bundle and invokes the extracted predecessor's own
`deploy.py install-operations` path and `operations.py` implementation against
disposable synthetic state. As with the existing prepublication contract, only
the not-yet-attested candidate's provenance check is substituted in this
pre-attestation test; the predecessor's archived provenance is independently
verified offline first.

The synthetic exact ops-23-to-successor gate passed, including refusal of an
undeclared predecessor, selection of the declared successor, preservation of
the predecessor directory and application selection, idempotent activation,
and the existing failed-pre-boundary activation checks. All 67 standalone
Operations tests and `tools/operations/integrity.sh` passed; the latter includes
workflow lint and deterministic bundle checks.

This is not a signed successor artifact or a live transition. It does **not**
establish that a later compatible successor consumes and validates the
prospective baseline; that successor-consumer gate remains outstanding, as do
artifact publication, Core/application exact-pair compatibility, and every
live commissioning criterion.

## Implementation exclusions and stop conditions

Do not publish Stable, weaken release attestation, change unrelated GitHub
permissions, introduce broad privileges, alter old migrations, transfer
historical identities, use direct SQL, drop lifecycle journals, disable
protection, prune unrelated Docker resources, start another writer, delete
recovery material, run provider evaluations, or begin Agent Response
Reliability work.

Stop only at a demonstrated architectural contradiction, mandatory security or
protection failure, unavailable prerequisite, uncertain critical outcome, or
human-only action. At each stop preserve all source/data/backup/signed-artifact
evidence and report the exact gate and smallest next action.
