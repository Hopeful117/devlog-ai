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
observed filesystem availability increased by 557,682,688 bytes. Current
availability remains below the unchanged 5-GiB commissioning prerequisite.

The fixture implementations now register ownership-scoped cleanup immediately
before startup, verify fixture labels/image/anonymous-volume ownership and
exclusive reference, and remove only the inspected container ID and its
anonymous volume. Focused lifecycle tests passed (9 mocked cases; 2
Docker-backed success/readiness-failure cases); three existing Docker-backed
Keycloak/collation tests also passed with the corrected fixture lifecycle. No
residual test container or volume was observed. This does not claim cleanup
after SIGKILL, host or daemon failure.

The 1,608 historical unreferenced anonymous volumes remain untouched. The
privileged read-only inventory classified all as **C — PostgreSQL structure,
provenance insufficient**. All match the five marker signature of a real
corrected-helper PostgreSQL fixture; shallow structure/logical-size comparison
found 240 exact reference matches, one depth/type-only match, and 1,367
marker-only matches. These observations do not identify their creating runs or
prove contents disposable; none qualifies as class A or B. Summed allocated
bytes are 77,689,610,240, which is not an independently reclaimable estimate
or approval basis. No cleanup package is proposed. Exact per-volume evidence
and the verified fixture signature are kept in private files under
`/tmp/opencode`; the investigation records the complete classification and
limitations.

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
