# HD-IL-13 — Governed Additive Project Ownership Decision Package

**Status: architecture proposal recorded in review-state ADR-093.** No ownership
mechanism, database change, Operations change, owner grant, or installation
mutation is authorized by this document. It does not create an ADR or
Engineering Story registry identifier and does not accept or amend ADR-092, ADR-090,
ADR-089, A3, Freshness B1, or global Operational Acceptance.

## 1. Established problem

The permanent-installation commissioning needs the verified personal human
principal to access the existing `devlog-ai` project before writer fencing.
The project already has owner memberships, but none can be safely attributed
to that human. The existing owner-identity investigation found no reliable
historical mapping. Keep every historical subject and membership unchanged.

**DevLog context limitation:** two Story Agent preanalysis invocations failed
with execution errors before returning a result. The same failed request/key
was not retried. No DevLog synthesis, task, snapshot, or provider result is
claimed. This package relies on the pinned repository and the current source
installation evidence recorded in the existing HD-IL-13 report.

The repository has precedent for an explicitly human-approved exception to a
generative DevLog preflight during documentary analysis: Story 0283 §
“Documentary preflight — human exception”. That precedent expressly did not
amend general policy and separately required approval for implementation.
It is a precedent, not a standing waiver. For this architecture-only package,
the task's explicit instruction authorizes repository investigation and
decision preparation despite the two reported failures. That does not authorize
implementation. Any later implementation must have an explicit human
preflight exception if DevLog remains unavailable, or complete the normal
preflight if available.

## 2. Existing contracts and why they do not solve the case

- **Story 0297 accepted gap:** creating a human identity and reassigning an
  existing membership changes authoritative data and needs separate
  authorization. Story 0297 does not authorize creating an additional
  membership. The accepted recovery procedure explicitly says it does not
  create memberships.
- **V107 `recover-project-owner`:** takes selected existing owner membership
  IDs and changes their principal. It validates a fresh destination ID token,
  binds a plan digest, checks installation identity, serializes writes, and
  commits membership changes and append-only receipts in one transaction.
  It cannot represent additive access and must not be used by choosing an
  unattributed orphan.
- **V108 `assign-project-owner`:** assigns an initial owner only to an
  ownerless project, optionally promoting the destination's reader membership.
  It refuses any project that already has an owner. Changing this refusal to
  permit existing-owner projects would silently repurpose “initial assignment”
  and weaken its defined contract.
- **V108 receipt schema:** `project_ownership_grants` permits only
  `CREATION`/`ASSIGNMENT` and `HUMAN_CREATOR`/`OPERATOR`; plan-digest presence
  is constrained to assignments. Change rows permit `INSERTED`/`PROMOTED`.
  Reuse is possible at the table/append-only-trigger level, but not by
  pretending an exceptional human-authorized additive grant is an initial
  assignment.
- **Installation controls:** current Operations and fresh-cutover procedures
  provide installation identity, maintenance coordination, plan/apply,
  protected backup/recovery evidence, and explicit operator challenges.
  These controls are necessary operational gates, not by themselves a
  demonstrated independent authorization to grant project access.

Relevant sources: `ProjectOwnerRecoveryService`,
`ProjectOwnerRecoveryCommand`, `ProjectOwnershipAssignmentService`,
`ProjectOwnershipAssignmentCommand`, V107 and V108 migrations, Story 0297
`story.md`, `accepted-gap-project-owner-identity.md`, and
`project-owner-recovery-procedure.md`.

## 3. Proposed smallest coherent mechanism

Add a **Core-owned exceptional additive ownership recovery command**, reachable
only through a dedicated protected Operations path. It inserts one
`PROJECT_OWNER` membership for one verified human subject on one explicitly
approved existing project. It does not update, remove, transfer, or reinterpret
any existing membership.

This is not ordinary membership management and must not be exposed as an
unrestricted REST/MCP endpoint.

### Authorization and trust model

Proposed independent proof elements:

1. **Destination proof:** the destination signs in through the configured
   human client and supplies a fresh Core-validated ID token bound to the exact
   issuer, audience/client and destination `sub`, using the existing V107
   identity-verification contract.
2. **Temporary recovery authority:** Core independently validates a
   short-lived, narrowly scoped authority proof bound to this installation
   and exact plan. It is distinct from the recipient's ordinary ID token, the
   project membership being granted, and any technical agent identity.
3. **Exact human approval:** after reviewing a deterministic plan, the
   approver explicitly confirms the exact installation, project, destination
   subject, intended inserted role, plan digest, and backup/protection
   evidence. For an explicitly designated personal installation, the same
   human may be recipient and approver, but beneficiary proof, temporary
   authority proof, and exact confirmation remain logically distinct.
   Confirmation is not inferred from filesystem possession, email
   verification, an AI/agent request, or successful planning.

**Unresolved implementation gate:** the repository does not establish how the
temporary recovery authority is rooted, issued, installation-bound, approved,
expired, revoked/consumed, or independently verified. Existing recovery
encryption material is not authorization by implication. No Keycloak role,
filesystem token, signing key, or external identity-provider flow is selected
here. The implementation design must resolve this trust root and uncertain
failure behavior before implementation authorization can be considered.

Installation custody identifies which installation may execute the operation
and where its audit belongs; it does not identify the human recipient or grant
authority by itself. The installation ID and issuer must be read and checked
by Core against its own identity record. No credential, delegation, historical
owner identity, or agent identity is transferred.

### Scope and eligibility

- Exactly one existing project ID and one destination subject per operation;
  no wildcard, slug-only, batch, or blanket scope.
- Project exists in the bound installation and currently has one or more
  owner memberships. Existing owner rows and subject IDs remain byte-for-byte
  unchanged.
- Destination is a verified human principal authenticated for this issuer;
  reject service accounts, technical agents, delegated identities, and
  destination principals already holding a project membership (the exact
  policy for an existing reader requires explicit decision; recommended:
  reject rather than silently promote).
- Recovery authority and approval must be valid for the exact operation. For
  personal installations, recipient and approver may be the same human under
  D2, with logically distinct proofs; no reliance on project membership.
- Refuse when installation identity, issuer, project state, owner state,
  destination eligibility, authorization evidence, plan digest, maintenance
  lock, or protection evidence is missing, stale, ambiguous, or changed.

### Core, transaction, audit, replay, and concurrency

- Core is the sole business authorization authority. Operations may establish
  the maintenance/protection envelope and transport a bounded invocation; it
  cannot mutate the database or decide authorization.
- Separate read-only plan from apply. Canonically digest the complete
  installation ID, issuer, project ID, destination `sub`, approver `sub`,
  intended action, authorization evidence identity/expiry, and relevant
  state/version. Apply requires a fresh authorization bound to that exact plan
  and a distinct explicit confirmation.
- Recheck every condition inside the transaction. Acquire a bounded lock
  covering the project, membership uniqueness boundary, and receipt key;
  fail closed on timeout or changed plan. Insert one membership and its
  receipt/change record atomically.
- Idempotency key is unique for the authorized plan. An exact replay returns
  the original operation without another membership; a reused key with
  different content is refused. No concurrent duplicate may produce two
  memberships or misleading success.
- Failure before commit leaves neither membership nor receipt. Failure after
  an uncertain client response is reconciled by reading the unique operation
  receipt before retry; never “retry” with a new authorization for the same
  intended mutation until outcome is known.
- Audit is append-only and records installation/issuer, project, destination,
  approving human, operation ID, authorization type/reference, plan digest,
  inserted membership ID/action, and timestamp. Store no bearer or ID token.
  Audit/readback must not imply that historical owners were identified.

### Persistence choice

Prefer a forward migration that **extends V108's existing append-only grant
and change records**, rather than a parallel ownership ledger, if schema review
confirms those records can express all required provenance and the existing
append-only trigger remains effective. Likely changes include a distinct
`ADDITIVE_RECOVERY` grant kind, a distinct authenticated approver actor kind,
and `INSERTED` membership change semantics. The existing V108 receipt does not
currently persist installation/issuer or a first-class project authorization
type; the canonical digest alone is insufficiently reviewable for this
exception. Decide whether to add explicit fields/constraints or a narrowly
related append-only receipt table. Do not overload `ASSIGNMENT` or weaken its
constraints. V107 remains unchanged.

## 4. Maintenance, protection, backup, recovery, and Operations

The operation may run only under a dedicated owner-recovery maintenance mode:

- retain the active single writer; acquire the installation manager lock and
  verify exact source installation, active release and Operations identity;
- no conflicting cutover, restore, update, migration, or other writer
  transition; the selected manager explicitly recognizes this operation rather
  than generally unlocking Compose;
- require the operation-specific cold encrypted backup and independent
  verification already specified by the owner-recovery contract, plus original
  service/runtime continuity checks; invalidate the evidence after relevant
  writes or restarts;
- bind backup/recovery evidence to installation, operation plan and time;
  fail closed if stale, missing, incomplete, unverified, or capacity-inadequate;
- journal plan, protection, authorization, apply, and reconciliation stages
  without secrets; preserve the source and retained recovery inputs;
- after an uncertain result, reconcile Core receipt, membership, journal, and
  runtime before any retry or continuation.

Extend Operations with typed plan/apply/reconcile commands and explicit
allow-listing of this one operation, not a general maintenance exception.
The selected signed Operations artifact must declare compatibility with the
exact Development and release pair. Its gate must reject arbitrary shell,
Core-direct, database, or alternate-manager execution. Preserve existing
fresh-cutover protections and final fenced capture requirements. The additive
grant is a prerequisite to writer transfer, not a reason to perform that
transfer early.

Backup contents need no special ownership semantics if the existing
installation backup captures Core schema/data and its independently verifiable
recovery contract. The new receipt/membership must be included in protected
backup and restore verification. Test both a pre-operation restore and a
post-operation restore in isolated data; do not restore or mutate the live
installation during implementation.

## 5. Abuse analysis and mandatory invariants

| Threat | Required refusal/control |
|---|---|
| Local filesystem/Docker access used to self-grant | Filesystem/custody alone is not grant authority; Core requires separately authenticated approver authority and exact plan authorization. |
| Recipient bypasses the authority proof, or a technical actor self-approves | Require separate beneficiary authentication, temporary recovery authority, and exact human confirmation; the same human may perform the beneficiary and approval actions only for the approved personal-installation case. Reject agent/service subjects and delegated tokens. |
| Realm administrator grants blanket power | Dedicated narrow role only; no broad realm roles or blanket Core admin permission. Audit role provisioning as an external trust dependency. |
| Email verification mistaken for authorization | Email is at most an identity enrollment signal; never sufficient grant authority. |
| Orphan chosen by guess or historical credential clues | Add a new membership; never inspect/use orphan provenance to select or change historical rows. |
| Request changes after human review | Digest binds installation, exact project and destination; replan and require fresh approval on any change. |
| Replay or concurrent requests | Unique operation/idempotency constraint, transaction lock, atomic receipt, exact-replay reconciliation. |
| Partial database update or lost response | Membership and append-only audit commit together; reconcile by operation ID before retry. |
| Cross-installation / issuer confusion | Core verifies installation identity and issuer in DB/config and binds them into approval and digest. |
| Technical actor uses human credentials or authority | Separate principal kinds, clients, token validation and policy; no credential transfer or delegation inheritance. |
| Database shortcut bypasses Core | No operator SQL procedure; only Core command through the selected verified Operations manager. DB permissions and audit append-only controls remain intact. |
| Existing V107/V108 guarantees weakened | V107 unchanged; V108 still rejects already-owned projects for initial assignment; new action has separate type and tests. |
| Backup or journal replay hides current state | Fresh operation-specific protection, exact operation binding, journal reconciliation and no evidence reuse after invalidating writes. |

## 6. Alternatives and tradeoffs

1. **Locate and restore original identity provider/mapping.** Preserves historical
   membership semantics if authoritative records are found, but current bounded
   investigation found no mapping. Do not repeat that investigation without new
   evidence. Not a path for current commissioning absent new authoritative
   evidence.
2. **Choose an orphan and use V107.** Rejected: impersonates/relabels an
   unproven historical identity and changes existing data.
3. **Use V108 assignment or weaken its owner-exists guard.** Rejected: violates
   initial-owner contract and fails to preserve a distinct audit meaning.
4. **Create a second project or make the original ownerless.** Rejected:
   changes product data/access semantics and does not restore access to the
   existing project.
5. **Direct SQL/manual membership insert.** Rejected: bypasses Core business
   authorization, plan binding, transactional audit, and Operations protection.
6. **Core exceptional additive recovery proposed here.** Recommended as the
   narrowest path that preserves historical rows and grants the actual human
   exactly one project. Costs: one explicit authorization contract, Core
   implementation, likely migration, protected Operations integration, and
   recovery tests. It must not be implemented until the approved temporary
   narrow authority has a concrete, independently verifiable trust root and
   lifecycle.

## 7. Architectural decisions and canonical scope

### Approved direction and remaining gates

- **New ADR:** prepared as [ADR-093](../decisions/ADR-093.md), in DRAFT review
  state. The human approved additive architecture decisions D1–D10; final
  review and canonical acceptance remain separate. Do not silently amend
  accepted ADRs or claim ADR-089 acceptance. ADR-092 remains accepted and
  orthogonal; ADR-090 remains proposed.
- **New Engineering Story:** required for implementation. Story 0297 is an
  accepted migration Story with an explicitly accepted identity gap; adding
  memberships is not in its scope. Do not reopen or extend it silently.
  The complete proposal remains unnumbered. Canonical allocation is blocked
  until the authoritative registry can be checked; the failed lookup did not
  establish that Story 0298 is available.
- **Normative requirement amendment:** none is indicated by the reviewed
  approved REQ-04 §§11–13, 18–22. This trace used lifecycle reference revision
  `547c5616373ee20f0c19230cd51c689870bd6556`, absent from this product
  checkout; its working tree also contains unrelated changes. Revalidate
  authoritative source before implementation. Do not edit that checkout here.
- **Operational workflow amendment:** the exact implementation-specific
  operation must be reflected in the authoritative Operations workflow (OW-03
  authority-at-effects, OW-05 protection/recovery, and OW-06 identity
  transformation as applicable). Host control is not domain authority; no
  general unlock.
- **Protected update feasibility:** unestablished. Existing ops-501315
  evidence covers the observed rc.23/ops-11 and declared Development pairs,
  not a future Core candidate containing this operation and migration. Before
  any source change, prove exact predecessor compatibility, migration
  behavior, and Operations/Core pair compatibility.
- **Roadmap:** after approval, add a dependency/phase reference to the new
  Story if the roadmap's lifecycle tracking requires it. Do not create a
  roadmap item as if it were approved product scope now.

### Draft Story proposal — unnumbered, not canonical

**Working title:** Governed additive recovery of project ownership
**State:** unnumbered Story proposal; canonical allocation is blocked pending
an authoritative registry check. Implementation is not authorized.

**Goal:** allow a verified human beneficiary and an explicitly authorized
recovery approver—who may be the same human for a designated personal
installation, using logically distinct proofs and actions—to add one
`PROJECT_OWNER` membership to one selected existing project without altering
historical memberships or identities.

**In scope:** Core plan/apply authorization; distinct recovery-authority,
beneficiary and exact-approval proofs; exact installation/project/subject
binding; append-only transaction
receipt; replay/concurrency handling; dedicated Operations maintenance and
protection integration; isolated migration/backup/recovery validation; one
HD-IL-13 commissioning use after all gates pass.

**Out of scope:** bulk/ordinary membership administration; historical identity
attribution; V107 transfer changes; V108 initial assignment weakening; blanket
admin roles; new identity-provider architecture; HTTP/MCP self-service
endpoint; production execution before acceptance; any writer transition or
Claude client provisioning in this Story.

**Focused acceptance criteria:**

1. No historical membership or principal changes; exactly one new membership
   is possible for the authorized project and human destination.
2. Core independently validates a fresh recipient human proof, a distinct
   temporary recovery-authority proof, and explicit exact-plan approval.
   Recipient and approver may be the same human only for an explicitly
   designated personal installation; the proofs and actions remain distinct.
   Missing, stale, delegated, agent, service, mismatched, or
   wrong-issuer/audience evidence is refused.
3. Plan and explicit approval bind installation, issuer, exact project,
   destination, action, approver, protection evidence and digest; any change
   invalidates the plan.
4. Operation requires the selected maintenance manager, exclusive writer
   coordination, valid operation-specific encrypted backup/recovery proof,
   and exact operator confirmation; absent/stale/unknown evidence refuses.
5. Core rechecks under concurrency control and commits membership plus
   append-only receipt atomically; rollback leaves neither.
6. Exact replay is idempotent; conflicting replay and concurrent duplicate
   cannot create duplicate grants; uncertain outcomes reconcile by receipt.
7. V107 behavior is unchanged; V108 still refuses an already-owned project
   for initial assignment.
8. No HTTP/MCP path, raw SQL path, or technical actor can invoke an unbounded
   grant.
9. Backup/restore preserves the new membership and receipt; isolated restore
   tests establish pre- and post-operation recovery semantics.
10. Operations tests prove refused bypasses, lock/journal cleanup, protection
    gating and exact compatibility selection.
11. HD-IL-13 verifies actual allowed access to `devlog-ai` and denial to an
    unrelated project for the same human after the grant; no access is inferred
    from database rows alone.

**Required tests:** Core token/authority claim matrix; exact scope and
eligibility; plan digest drift; cross-installation/issuer refusal; table-lock
and concurrent apply; idempotency/replay; transaction rollback at each write;
append-only UPDATE/DELETE rejection; V107/V108 regression suite; Operations
plan/apply/refusal/journal/protection tests; backup inventory and isolated
pre/post restore; live allowed/denied access proof during HD-IL-13 (not a unit
test substitute).

## 8. HD-IL-13 commissioning integration

Storage prerequisite is now resolved: the authorized `rehearsal-0297`
BuildKit cache was verified as entirely reclaimable and inactive, then its
targeted cache prune recovered exactly **5,390,000,576 bytes**. The official
source rc.23 / ops-11 `fresh-cutover preflight` then returned **PASS** with
5,897,074,030 minimum reconstruction free bytes and 1,607,777,402 source
volume bytes. The second builder remains untouched. This is a preflight only:
no cold backup, owner operation, writer fence, transition, permanent activation,
or Desktop provisioning occurred.

Once this decision is accepted, the implementation Story is separately
authorized, and its tests/release gates pass:

1. verify source revision and signed Operations predecessor/candidate
   compatibility;
2. install only the approved protected Operations controls on the source;
3. run the exact project/destination plan and protected apply;
4. verify the append-only receipt, unchanged historical rows, human login,
   allowed `devlog-ai` access and denied unrelated-project access;
5. rerun official preflight and Freshness B1 applicability checks;
6. resume the existing HD-IL-13 commissioning gates in order, preserving all
   databases, backups, signed artifacts, Desktop preparation and documentary
   staging evidence.

Do not grant ownership, provision the Claude client, fence writers, activate
permanent Development, or update its successor while the new authorization is
unresolved.

## 9. Approval record and remaining gates

The human has approved D1–D10 and preparation of the architecture record.
Remaining review gates are the concrete temporary-authority trust root,
protected source-update feasibility, final ADR review/acceptance, and
canonical Story allocation. A registry lookup for Story 0298 failed because
the DevLog backend was unavailable; no Story number or registry result is
claimed. Earlier Story Agent preanalysis errors were not retried.

Before implementation: resolve those gates; allocate and register the
canonical Story; complete the normal DevLog preflight if available (or obtain
an explicit bounded exception if it remains unavailable); and obtain a
distinct human implementation authorization. After implementation review and
validation, separately authorize the one `devlog-ai` HD-IL-13 commissioning
grant. None is authorized now.

**Stop condition:** architecture preparation only. No production code,
database migration, authorization endpoint, Operations change, membership
grant, owner recovery, client provisioning, or installation mutation has been
performed.
