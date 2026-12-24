# Provisional Engineering Story — Governed Additive Project Ownership

## Status and authority

**PROVISIONAL — implementation authorized by the explicit HD-IL-13 assignment
dated 2026-12-18; canonical registry allocation pending.**

**CLOSED by the human on 2026-12-24, with the limits listed in the last section. Canonical registry allocation is still
pending.** Earlier statements in this document that HD-IL-13 remains open are historical. So are the statements
that AC34 is not started, not claimed or a blocker: see "AC34 accepted" below.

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

On 2026-12-18, the human explicitly approved the reviewed actual-predecessor
compatibility implementation and authorized its normal commit/PR/CI/merge
workflow, publication and verification of the Operations-only bridge,
registration of its exact authenticated predecessor identity, production of
the Development-target Operations successor, and continuous continuation of
the already approved commissioning sequence. This records authorization, not
completion or acceptance of any operational objective.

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
the actual-source Operations compatibility gate. The human subsequently
explicitly approved the bounded actual-predecessor compatibility correction,
the permanent Operations-only bridge and exact predecessor registration, a
Development-target Operations successor, and continuous continuation through
the already authorized commissioning sequence. This approval does not establish
that any publication, installation, protected operation, ownership change,
writer transfer, or Desktop interaction has occurred.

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

### Publication status (2026-12-20)

The isolated update stopped at `TARGET_SELECTED` with an image identity
mismatch. Operation `dcbad391a67249b99c451304d32b6274` remains `UNKNOWN`;
encrypted backup `8c3423d5-878c-4402-bd7a-0a83ec833673` verified independently.
The retained Development candidate does not bind the local V110 build.
The request to produce V110 early remains subject to AC34. No successor
consumption or publication is claimed.

### Compatibility-gate implementation and review

The prepublication gate now verifies the supplied predecessor's exact archive,
manifest inventory, release record and Sigstore attestation before loading and
executing that predecessor's own manager. In its isolated installation it
checks incoming archive acceptance, refusal of a wrong predecessor and
malformed target, exact Stable-target acceptance, refusal of a different
Stable identity, and preservation of the Stable application selector. The
selected incoming manager's Development-target identity checks remain
channel-specific. The current-manager rehearsal remains a separate check and
does not substitute for predecessor behavior.

The independent review's Stable-target coverage finding was corrected. Its
follow-up requested focused non-regular/symlink archive tests; those tests were
added and passed. Validation evidence: the full standalone suite passed 788
tests before the final two focused archive-path cases were added; the
Operations-focused suite then passed 67 tests, and the added archive-path test
passed individually. The final local prepublication rehearsal using the exact
authenticated `ops-11` manager passed for the `ops-13` Stable-target bundle
(local Operations manifest
`3d172c5e035f61e8ca6d0a70c16864483488c06228c4cbe866aed034201632b6`).
The authenticated `ops-11` manager also continued to refuse the preserved
signed `ops-12` Development-target archive. These are implementation and
prepublication evidence only: `ops-13` has not yet been officially published,
and this is not final signed-chain or actual-source commissioning evidence.
`actionlint` and `pyflakes` were unavailable locally and are not claimed as
passed; repository CI remains required.

At this checkpoint the source remains on rc.23 / `ops-11`, the permanent
destination is absent, and no new Operations release or registry entry,
application activation, ownership grant, writer transfer, or Desktop
interaction has occurred. Canonical DevLog Story/ADR registry reconciliation
remains pending because the prior Story Agent returned a null execution error;
no canonical identifier or status is inferred.

## Implementation exclusions and stop conditions

Do not publish Stable, weaken release attestation, change unrelated GitHub
permissions, introduce broad privileges, alter old migrations, transfer
historical identities, use direct SQL, drop lifecycle journals, disable
protection, prune unrelated Docker resources, start another writer, delete
recovery material, or run provider evaluations. The original exclusion of
Agent Response Reliability work is superseded by the human-approved
2026-12-21 suspension recorded below.

Stop only at a demonstrated architectural contradiction, mandatory security or
protection failure, unavailable prerequisite, uncertain critical outcome, or
human-only action. At each stop preserve all source/data/backup/signed-artifact
evidence and report the exact gate and smallest next action.

## Official Operations bridge publication

The compatibility correction merged as [PR #399](https://github.com/Hopeful117/devlog-ai/pull/399)
at `04a558cac61314677a9612759b8d246fe3d016d9`. All nine PR check runs reached
success after merge; the Operations tooling validator and Fast Validation Gate
passed, while unrelated application suites were skipped by impact classification.

The official Operations release workflow run
[50376163016](https://github.com/Hopeful117/devlog-ai/actions/runs/50376163016)
completed successfully on `main` and published the Operations-only `ops-13`
release. The release tag resolves to the same main commit. Its archive SHA-256
is `7c06b7372b9834840b7cb30eefac8e7104c27013b2f23ec999051cf3931dd9d1`;
the embedded Operations manifest SHA-256 is
`e3cac561677ed83b46eef15dee9a9062c6e0258369e88de35f5054cf917580e3`.
The manifest declares the exact Stable rc.23 target
`2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d` and
the authenticated `ops-11` predecessor
`6e2f99fcce958a36c554124e8fc3c60ac87669129b82d556bb1021cd4d496495`.
GitHub lists both the archive and Sigstore bundle as release assets; the
workflow's online and offline attestation verification and prepublication gate
completed successfully. The exact ops-13 manifest and archive digests are now
added to the supported predecessor registry so a successor can name this
verified bridge. That registry change still requires its own CI/merge before
the successor workflow may consume it.

This is publication and artifact evidence only. No `ops-13` installation,
application activation, enrollment, ownership grant, writer transfer,
permanent destination, Desktop adoption, successor artifact, canonical DevLog
registry reconciliation, or global Operational Acceptance is claimed.

## Development successor artifact and selected-manager inventory refusal

PR [#400](https://github.com/Hopeful117/devlog-ai/pull/400) merged at
`c363b9f46b9c69940ce408dd2e5e4c49606dd861`; its Fast Validation Gate and
Operations tooling checks passed. The merged predecessor registry now contains
the exact `ops-13` archive and manifest digests above.

Development-only Operations workflow run
[50378403180](https://github.com/Hopeful117/devlog-ai/actions/runs/50378403180)
completed successfully on retry attempt 2. Attempt 1 failed at checkout with a
GitHub HTTP 503 before producing a bundle; the workflow's documented failed-job
rerun rebuilt the same declared inputs. The successful run attested the
Development-only `ops-14` artifact and skipped permanent publication. Its
archive SHA-256 is
`b32a0a01eba977b31d401f980832a45238e07c4d24426147ec85dc8226a29124`; its
Operations manifest SHA-256 is
`13fec7671abe6b9e218b460968bd5dd23625a24a12450d17b56bc920f612288f`.
The manifest names exact predecessor `ops-13`
(`e3cac561677ed83b46eef15dee9a9062c6e0258369e88de35f5054cf917580e3`),
Stable rc.23 target
`2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d`, and the
previously verified and authorized Development candidate/release pair
`67b83597cd7c2ad135386edcc75ecaf3b69060ab4993e02b3cbdbf7a465435b6` /
`b0a580e6ea3028087fbebdc3bd47a89ec354579bce6df35660b370b965e6659e`.
Downloaded run artifacts matched the embedded predicate and summary digests;
the official gate passed and the attestation job completed its online and
bundled verification. This is a run artifact, not a permanent Operations
release or an installed successor.

The first supported actual-source bridge installation was then attempted
through the selected authenticated `ops-11` manager. The local installer
verifier accepted the official provenance/bundle, then the manager refused
before changing the selection with
`operations version inventory does not match its manifest`.
Read-only inspection found the selected `ops-11` directory contains an extra
`__pycache__` entry: all 23 manifest-listed files are present and match their
hashes, with no missing files. The source selectors remain rc.23 /
`ops-11`, the permanent destination remains absent, and no application,
ownership, writer, or Desktop operation occurred. Do not remove the cache,
alter the installation, invoke another manager, or retry by bypassing this
inventory check. Determine a supported, provenance-preserving way to restore
the selected manager's exact inventory before any installation retry. Global
Operational Acceptance remains suspended.

## One-time authorized cache quarantine; ordinary maintenance still blocked

The human explicitly authorized a single cache-only integrity remediation
despite the ordinary ops-11 maintenance refusal, limited to installation
`devlog-cda8c6278d8748ec`, selected manager
`6e2f99fcce958a36c554124e8fc3c60ac87669129b82d556bb1021cd4d496495`, and
historical operation `84942b15-df32-4bdb-aa2e-69298cabab4c`. The authorization
did not waive mandatory security guarantees and did not extend to installing
Operations artifacts or any further maintenance.

With the existing per-installation kernel maintenance lock exclusively held,
the exact single undeclared `__pycache__` directory was reversibly moved to a
private quarantine outside the selected manager. Its contents and metadata
were preserved. No signed file, manifest, selector, operational journal,
application data, credential, service or backup was changed. The 23 declared
files were again checked against the authenticated ops-11 archive. The genuine,
unmodified `verify_directory()` and `classify()` then passed, with exact
selected identity and no undeclared entries. The quarantine and pre/post
evidence are recorded in the existing HD-IL-13 investigation; private
host-specific evidence remains outside the repository.

The actual supported `reconcile-pre-fence` command also succeeded for the exact
operation, verifying the source was never fenced, the boundary was not crossed,
no backup/destination or reconstruction resources existed, and all four source
volumes. It did not rewrite the historical journal or use the unrelated
operation's recovery journal.

The normal `maintenance.acquire()` gate was then tested independently and
still refused with `an unresolved fresh cutover blocks other maintenance
operations`. The one-time exception is exhausted and does not authorize an
ops-13 install. The source remains on rc.23 / ops-11; no application activation
or other commissioning mutation occurred. Global Operational Acceptance
remains suspended pending a supported resolution of this exact legacy-manager
maintenance refusal.

## 2026-12-18 — Operations installed; one-time application path blocked

The previous ordinary refusal stands, but it does not govern the signed
`install-operations` entry point. The existing pre-fence activation branch
worked without extending the quarantine exception. After a signed CLI
rehearsal, the source actually transitioned ops-11 → ops-13 → ops-14.
Both returned `INSTALLED` and reconciled as `SELECTED`. Application rc.23,
the source writer, service identities, volumes and journals were preserved.

Selected ops-14 preflight requires permanent policy before it reaches the
ADR-093 one-time transition. Migration observation remains `UNKNOWN` under
the retained Compose guard. Fresh validation requires V108 despite the V109
candidate. See the [commissioning investigation](../../investigations/hd-il-13-permanent-installation-and-claude-desktop-adoption.md)
for the exact controls and results. Protected application activation and all
downstream demonstrations remain blocked. Global Operational Acceptance is
suspended.

## Contract alignment authorized after #403

The human authorized one combined Operations correction for the exact
Stable-to-Development transition, restricted migration observation and V109
reconstruction, including their required protection, ownership and permanent
update interactions. The earlier ops-14 preflight refusal remains evidence.
No new canonical Story identifier or acceptance state is implied.

The transition is a planning path on the reconciled original source only.
Human confirmation, independent backup verification and durable consumption
remain mandatory before staging. The migration observer uses the verified
container identities and fixed reads; the ordinary Compose `exec` guard stays
closed. V109 requires the exact Development pair, observed migration evidence
and direct image/history equality. A consumed source receipt is historical
evidence; use on the released destination additionally requires its own
permanent designation. See the [commissioning investigation](../../investigations/hd-il-13-permanent-installation-and-claude-desktop-adoption.md)
for validation and operational status.

The isolated rc.23 → V109 activation and encrypted fresh-cluster restore
passed on 2026-12-19 after aligning both authenticated archive readers.
The host's automatic Docker network allocation failed; the isolated proof
used explicit fixture-only addressing. Production commissioning requires
available network capacity before fencing. Human acceptance remains pending.

After [PR #404](https://github.com/Hopeful117/devlog-ai/pull/404) and
[Development-only run 50469820512](https://github.com/Hopeful117/devlog-ai/actions/runs/50469820512),
signed ops-15 was independently verified, rehearsed and installed on the
original source. The active application remains rc.23. Official preflight
returned `COMPATIBLE` with verified backup readiness and the same measured
source fingerprint as reconciliation. The next gate is exact human
confirmation for protected one-time activation. See the investigation for
artifact identities and commissioning limits. Operational Acceptance remains
suspended; canonical registry reconciliation is pending.

On 2026-12-19 the operator confirmed the exact transition and signed ops-15
activated V109 on the authoritative source. Independent backup verification,
consumed permit, live fingerprint, five healthy services and four preserved
volumes are recorded in the commissioning investigation. The original source
remains the only writer. The read-only additive reconciliation command was
refused; the Operations wrapper duplicates the installation argument expected
by Core. AC14 and human commissioning remain open. Any successor must preserve
the original activation identity and address the selected-manager equality
checks before installation. No enrollment or project grant occurred.

## 2026-12-19 — bounded invocation, networking, and successor continuity

The implementation continuation is isolated on `hdil13-ops16-continuity`,
based on `97b05f45`. The original `ops-15` activation remains the authority;
its receipt and active V109 application were verified read-only. The selected
Operations digest still equals the exact manager recorded at activation, so
no successor relationship is being inferred.

The approved bounded changes:

- correct the shared Compose-to-Core ownership invocation by validating and
  forwarding the manager-supplied installation identity exactly once;
- allocate an explicit installation-owned Docker `/28` only after observing
  current IPAM and host routes, preserve its subnet through the internal and
  operational network checks, and avoid daemon-wide or unrelated network
  changes; and
- preserve signed Operations successor artifacts and require authenticated,
  exact predecessor/install evidence plus unchanged application, runtime, and
  original activation identity in both fresh-cutover and Desktop eligibility.

Validation passed: deployment-manager (63), bootstrap/historical workflow
(85), fresh-cutover/Operations/acquisition (165), and Desktop selection (4)
focused tests; Python compilation; Bash syntax; and `git diff --check`. A live
isolated `/28` fixture was created, verified empty and exact, and removed by
its exact ID. Read-only inspection confirmed zero installed successors and
unchanged V109/ops-15 selection. Independent security review passed with no
material issue identified; an independent engineering review is pending.

These are implementation and focused validation results, not commissioning
acceptance. No successor artifact was published or installed, and no operator
enrollment, ownership grant, destination creation, writer transfer, Desktop
interaction, or recurring update occurred. DevLog context retrieval failed
with an execution error; no canonical registry identity or status is inferred.
The source remains the sole writer and global Operational Acceptance remains
suspended.

The independent engineering review found that an interrupted Operations
installation retry did not compare the incoming attestation bundle with the
bundle digest recorded in its durable intent. The retry now refuses any
incoming bundle whose digest differs, and a regression test covers that case.
The deployment-manager suite passes **64 tests** after the correction. The
combined deployment/fresh-cutover/Operations suite passes **229 tests**. The
reviewer confirmed the targeted finding resolved and noted that the regression
exercises the shared retry guard directly rather than invoking the entire
installation flow; the install path calls that guard before installation. No
live installation state changed.

PR #407's Fast Validation Gate subsequently failed with four errors. Local
verbose discovery reproduced those errors in two historical-migration fixtures
which omitted the new prepared-network record before target start/Keycloak
import. The fixtures now bind the expected installation ID and `/28`.
Both failing tests pass, as does the full `test_historical_migration` module
(92 tests). The complete Fast Validation Gate then passed with 802 tests and
zero failures/errors (local candidate identity
`449f776043a29a5441a9a455f0416a116b7147742905e47573964ceaf34a8d32`). This is
local validation, not CI or release attestation. Commit
`45228543dc263bc96c96444ddb8f151f54993a2b` passed all nine required PR checks
in run `50480370903`; PR #407 merged as
`aed4c1728dc06a9cca7a81601dfff914033d8918`. No production installation state
changed.

Post-merge inspection found ops-15 is an authenticated Development-only
predecessor without a public release. The Operations successor workflow did
not yet resolve its exact manifest/archive identity or reacquire the original
signed run `50469820512`. A follow-up change now pins those verified bytes and
their original run for Development-only successor validation; focused tests
pass. With the workflow-pinned `actionlint` installed in an isolated temporary
environment, Operations integrity passed (workflow lint and deterministic
bundle validation); the focused exact-predecessor tests passed after the final
archive-digest assertion. An unsigned local ops-16 rehearsal archive passed
the disposable prepublication gate against authenticated ops-15 with the
recorded Stable and Development target set; it was not published or installed.
Full gate/PR validation remain pending. DevLog Story Agent context retrieval
failed twice with an execution error, so canonical registry status remains
unknown. No signed ops-16 release, ownership grant, writer transfer, Desktop
session, or recurring update is claimed.

PR #408 subsequently merged to `main` as
`2dc334be505b6da511594f88b20cf6283e2b428f`; the Fast Validation Gate passed
803 tests, although its local evidence remained `BLOCKED` because the scoped
candidate identity changed during the check (`sourceStable: false`); the
official PR gate passed. Official Development-only ops-16 run `50483173710` passed its
hosted prepublication gate and attestation verification. Its archive digest is
`e1b5b10637127ebf8868c1e52a25c4fc2961521eaa22fa0178624aba44ff657a` and its
manifest digest is
`c83b8e32232ff9b8d3bb66a381c093add254f62b6a2a2668bc3ccf0727a3f81a`.
Selected ops-15 installed it successfully without changing the active rc.23
application, original V109 activation receipt, or observed healthy runtime.

Commissioning is now blocked at the first successor continuity edge:
ops-15 predates the transition-journal code and did not retain the ops-16
archive/bundle or create its installation-bound transition record. Selected
ops-16 therefore refuses the continuity check, and additive-owner reconciliation
reports `V109 Operations successor continuity is not established`. Do not
fabricate retrospective evidence, replay activation, or attempt ownership
enrollment/grant until a governed recovery path resolves that edge. No
destination, writer transfer, Desktop session, or recurring update exists;
the original source remains the sole writer and global Operational Acceptance
remains suspended. DevLog canonical registry status remains unknown after the
previous Story Agent execution errors.

## Human-approved suspension — 2026-12-21

The human approved suspension of the entire Installation & Lifecycle epic and
made Agent Response Reliability the primary development priority. This
provisional Story is suspended, not completed, accepted, cancelled, or waived;
its provisional reference and unresolved canonical registry reconciliation
remain unchanged. No lifecycle status or canonical Story identifier is inferred.

PR #418 remains open and unmerged at
`6c2ae136bc8a3e31e7b80da2183d9a7fa44d446b`. Its nine successful CI checks do
not constitute operational acceptance. AC33 remains an unresolved merge
blocker: consumers must establish integrity, installation binding, supported
schema, current applicability, and authenticated successor continuity. AC34
remains an unresolved publication blocker: an authenticated Operations
introduction from exact ops-23 and a compatible later successor must consume
the baseline before artifact publication. No successor consumption or
publication is claimed.

Preserve the authoritative installation, data, identities, configuration,
backups and artifacts; the isolated fixture and its unresolved
`TARGET_SELECTED` operation `dcbad391a67249b99c451304d32b6274`; independently
verified encrypted backup `8c3423d5-878c-4402-bd7a-0a83ec833673`; and all
unrelated worktree modifications. Do not merge or publish PR #418, delete its
branch, modify either installation, or resume operational implementation under
this suspension. The existing accepted security, provenance, authentication,
protection, reconciliation, and single-writer requirements remain in force.

## AC33 / AC34 distinction — normative clarification (2026-12-21)

This clarification distinguishes the approved requirement text from the
documentary labels "merge blocker" and "publication blocker" used in PR #418
handover records. It records no acceptance and changes no requirement.

**AC33 (text, lines 453–455 of this file):** each prospective consumer checks
integrity, installation binding, schema support, current applicability and
authenticated successor continuity while retaining its own operation-specific
gates. The text names no release, publication, registry, or candidate
requirement and does not require execution with a published or registry-pinned
V110 candidate. Its evidence is consumer-side verification, which the PR head
implements in part: integrity and installation-binding checks and successor
continuity (`deploy.py` `verify_operations_successor_continuity`, with
`test_deploy.py` continuity tests). The schema-support and current-applicability
checks have not yet been mapped to specific code and tests on this head. The
merge timing ("before merge") is not stated in the approved text; it is a
documentary classification.

**AC34 (text, lines 456–460 of this file):** an authenticated Operations
introduction names the exact ops-23 predecessor, is validated by running that
predecessor's implementation against isolated synthetic state, and does not add
ops-23 to the legacy predecessor registry; one later compatible successor
consumes the baseline before artifact publication. The approved text requires
the consuming successor to be validated before artifact publication. It does
not require the publication itself to precede merge.

**Distinct operations (not identical evidence):**
- Pushing a candidate image to the registry for rehearsal is storage, not
  publication. In `development-candidate.yml`, the `Rehearse exact candidate
  against the designated official predecessor` step (line 193) runs before the
  `Publish digest-bound Development image subjects` step (line 218); the
  rehearsal therefore precedes any registry push of the image subjects.
- Attestation (lines 260–289) and the discovery reference (line 299) are
  candidate eligibility steps, distinct from both storage and publication.
- Publication of artifacts is the step AC34 gates.

**Circularity assessment:** no circular dependency is established by the
approved text. AC33 can be satisfied by consumer-side verification and isolated
tests before merge. AC34 is gated by a successor consumption that the existing
rehearsal design runs before publication. The remaining blocker is operational:
the workflow accepts `refs/heads/main` only (`authorize` job, line 42 step), so
the rehearsal of a genuine V110 candidate cannot run from PR #418's head without
either a merge or a separately approved workflow change. Whether that is
acceptable is a human decision, not something this clarification resolves.

No implementation change was identified for AC33 within this clarification.
No workflow change, merge, push, publication, or installation mutation was made.

## AC33 coverage matrix — PR #418 head `6c2ae136` (2026-12-21)

Scope: AC33 only, as approved text (lines 453–455). AC34 is not claimed. Status
labels: IMPLEMENTED AND VERIFIED (code inspected and a test exercises it),
IMPLEMENTED BUT NOT VERIFIED (code inspected, no test exercises that branch),
PARTIALLY IMPLEMENTED, MISSING, NOT APPLICABLE.

Prospective consumers identified: (C1) Core ownership recovery
(`PersonalOwnershipRecoveryService`); (C2) Core successor continuity
(`ProspectiveInstallationBaselineService.recordSuccessor`); (C3) Python
continuity verification (`deploy.verify_operations_successor_continuity`,
called from `fresh_cutover.transition_deployment`); (C4) Python successor
recording (`deploy.record_baseline_successor`).

| Obligation | C1 Core ownership | C2 Core successor | C3 Python continuity | C4 Python successor record |
|---|---|---|---|---|
| Integrity | IMPLEMENTED AND VERIFIED: append-only baseline (V110 trigger), DB CHECKs, baseline↔consumed-authorization join (`PersonalOwnershipRecoveryService` 478–503; test `prospectiveBaselineConsumesExactPlanAuthorityAtomicallyAndReconcilesReadOnly`, line 140) | IMPLEMENTED AND VERIFIED: config-observation SHA-256 and local-context MAC (`validateSuccessorEvidence` 482–502; tests `typedCoreCommand…` 329, conflicting replay in test 140) | IMPLEMENTED AND VERIFIED: archive and attestation-bundle SHA-256, `record` before/after equality (`deploy.py` 1681 ff; `test_deploy.py` 1724, 2145, 2202) | IMPLEMENTED BUT NOT VERIFIED for the successor-record hash field: `transition_sha` is computed but only the MAC covers it (`deploy.py` 1865 ff; covered indirectly by `test_operations.py` 1231) |
| Installation binding | IMPLEMENTED AND VERIFIED: `installation_id`/`issuer` in the baseline join and `requireInstallation` (519–530; test 140) | IMPLEMENTED AND VERIFIED: `requireInstallation` (line 345–346; test 140) | IMPLEMENTED AND VERIFIED: `record.installationId` equals `installation_identity` (1681 ff; `test_deploy.py` 1724) | IMPLEMENTED AND VERIFIED: transition uses `maintenance.installation_identity(root)`; test 1231 |
| Supported schema | IMPLEMENTED BUT NOT VERIFIED for the unsupported-value refusal: `configuration_schema_version`, `schemaVersion`, `canonicalizer`, `observationSchema` checked (489–493); no test names an unsupported schema for this consumer | IMPLEMENTED AND VERIFIED for refusal: `requireJsonSchema` 598–612 and `CONFIGURATION_SCHEMA` check; new test `successorContinuityRefusesUnsupportedConfigurationSchemaBeforeRecording` (`PersonalOwnershipRecoveryServicePostgresTest`) refuses schemaVersion "2" with no receipt written | IMPLEMENTED AND VERIFIED for manifest schema: `test_operations.py` 667 (unsupported manifest schema refused); transition `schemaVersion` = 1 checked (1681 ff) | IMPLEMENTED: migration `version '110' AND success` is required (`record_baseline_successor`); not separately tested |
| Current applicability | PARTIALLY IMPLEMENTED: baseline manifests are compared only with the authorization's manifests (496–498). The Core consumer does not compare them with the currently selected Operations or active application. The Python caller does that check (see C3) | PARTIALLY IMPLEMENTED: successor candidate and release come from evidence and are stored; they are not compared with the baseline's candidate/release. The Python caller requires the exact active application (`record_baseline_successor`) | IMPLEMENTED AND VERIFIED for the V109 source: `transition_deployment` checks V109 candidate, `.active-release`, and `active_development_target`; `test_deploy.py` 904 | IMPLEMENTED AND VERIFIED for live handoff: selected successor equals `operationsDigest` and declares the exact active target (1902–1909); `test_operations.py` 1231 |
| Authenticated successor continuity | MISSING IN CORE: `requireProspectiveBaseline` does not read `prospective_installation_successor_receipts` and has no selected-manager tip. Continuity is enforced by the Python caller (C3) before Core is invoked | IMPLEMENTED AND VERIFIED: predecessor must equal the latest receipt or the baseline manifest (452–456); conflicting replay refused; wrong lineage tested (test 140, around line 250–264) | IMPLEMENTED AND VERIFIED: exact chain walk to the selected manager, retrospective bridge only for the first edge (`deploy.py` 1681 ff; tests 1724–2202) | IMPLEMENTED AND VERIFIED: `record_baseline_successor` refuses unresolved outcomes and requires the selected successor (1865–1909; test 1231) |
| Operation-specific gates | IMPLEMENTED AND VERIFIED: exact confirmation, fresh human proofs, operator enrollment exclusion, protection attestation (tests 329, 439, 557, 636) | IMPLEMENTED AND VERIFIED: authorization consumed by exact baseline; expiry and revocation tests (test 486) | IMPLEMENTED AND VERIFIED: permit consumption and journal (`test_deploy.py` 904) | NOT APPLICABLE beyond existing maintenance locks (test `test_maintenance.py` 454) |

### Gaps found

- **G1 (C1, continuity) — MISSING IN CORE.** The Core ownership consumer does not
  verify authenticated successor continuity to the currently selected Operations
  manager. It relies on the Python caller, which checks file-level transition
  continuity. Closing G1 in Core needs the selected manager tip (or its MAC) to
  cross the protected Core command boundary, and it changes the ownership plan
  digest and command contract. That is a cross-layer contract change, not a
  bounded implementation fix.
- **G2 (C1 and C2, applicability) — PARTIALLY IMPLEMENTED.** Core does not bind
  the current application identity to the baseline or the latest successor. The
  Python caller does this for C3 and C4. Whether a successor may change the
  application identity is not stated in the approved text; this is a
  requirement question, not a defect.
- **G3 (refusal tests) — PARTIALLY CLOSED.** The unsupported-schema refusal for
  C2 now has a regression test (`successorContinuityRefusesUnsupportedConfigurationSchemaBeforeRecording`,
  focused run: 17 tests, 0 failures, 0 errors, Testcontainers PostgreSQL 17). Still
  unverified: the unsupported-schema refusal for C1 (baseline-consumer path, needs
  a full baseline fixture) and the successor-record hash field in C4.

Correction made: one regression test, a test-only change in
`PersonalOwnershipRecoveryServicePostgresTest.java`. No production code changed.

### Required human decision

Decide whether G1 must be closed in Core before AC33 can be marked satisfied,
and whether successors may change the application identity (G2). Options:
(a) accept Python-enforced continuity for C1 as the approved design, and
mark AC33 satisfied after G3 tests are added; (b) add a verified selected-tip
argument to the Core ownership command, which is a contract change requiring
approval.

AC33 is therefore **not satisfied** by this matrix. AC34 is not claimed.

## Human-approved resumption — 2026-12-21 (supersedes the suspension above)

The human resumed the Installation & Lifecycle epic and HD-IL-13 from this
checkpoint; the suspension above is historical record. This is a documentary
resumption record that claims no completion, acceptance, merge, publication,
activation, or operational acceptance, and it does not reset any AC or lifecycle
status. The canonical registry status remains UNKNOWN.

Read-only checkpoint, 2026-12-21 (authoritative installation `devlog-cda8c6278d8748ec`):
- Flyway `devlog_ai` is at V109 (success). Migration V110 is not applied.
- Active application is the Development candidate `67b83597…` (release `b0a580…`,
  `v0.0.0-dev.50353398255`). Running core is `sha256:816681…`, which is
  digest `2057cda9…`. The rc.23 → V109 transition is recorded as SUCCEEDED.
- Selected Operations is ops-23 (`c04577…`). The transition history holds
  ops-17 through ops-23, all SUCCEEDED. There is no ops-16 transition record.
- The earlier handover's "ops-15 activated, ops-16 installed" description is
  therefore stale. Current observation supersedes it; the ops-16 record gap remains
  unexplained.

V110 isolated fixture (`devlog-0123456789abcdef`): operation `dcbad391…` remains
`TARGET_SELECTED` / `UNKNOWN`. The pinned Development candidate's core digest
`2057cda9…` contains V109 only. The source revision `2bdb648e` (PR #398) has no
V110 migration, so the candidate genuinely lacks V110. V110 exists only in PR #418
head `6c2ae136`. A local, unpublished rehearsal image (`run-60600000001-1`, no
registry digest) contains V110 and was substituted under the pinned identity. The
existing verification rule correctly refuses that substitution. No activation was
retried. No image was pushed.

PR #418 head `6c2ae136bc8a3e31e7b80da2183d9a7fa44d446b`: the nine required check
runs are attached to this exact head (run `50667530547`, `pull_request`, all SUCCESS).

The AC33 coverage matrix above records the mapping. The workflow gate
(`refs/heads/main` only, `development-candidate.yml` `authorize`) is unchanged.
The official build, publication, and merge are not authorized by this record.

## AC33 implementation — ADR-093 D9 and D10 (2026-12-21)

Approved decisions D1 (Core-owned successor continuity) and D2 (authenticated
application identity transitions) are recorded in [ADR-093](../../decisions/ADR-093.md)
as D9 and D10. This section records their implementation and supersedes the
G1/G2 status in the matrix above. The matrix above is kept as the historical
record of PR #418 head `6c2ae136`.

Implementation summary:
- **C1 (Core ownership).** `PersonalOwnerRecoveryCommand` (plan, authorize, apply)
  reads one extra protected stdin line: the selected-manager tip
  (`installation|successor|candidate|release|schema|configSha|runtimeSha|stateSha|mac`).
  `ProspectiveInstallationBaselineService.parseSelectedManagerTip` verifies its
  MAC under domain `devlog-selected-manager-tip-v1` with `DEVLOG_SERVICE_AUTH_SECRET`.
  `PersonalOwnershipRecoveryService.requireSelectedManagerContinuity` requires the tip
  to name the latest recorded successor (or the baseline when no receipt exists),
  its candidate and release, and its configuration/runtime/state observations.
  The tip digest is bound into the plan digest, which moves to `personal-additive-owner-v2`.
- **C2 (Core successor).** `SuccessorEvidence` carries `applicationTransitionSha256`,
  covered by the successor MAC and stored in `prospective_installation_successor_receipts.application_transition_sha256`
  (V110). A candidate or release change without a transition is refused;
  replay compares the stored transition.
- **C3 (Python continuity).** Unchanged.
- **C4 (Python successor record).** `record_baseline_successor` passes the
  transition hash as the fourteenth Core argument and binds it into the local MAC;
  V110 presence is required before any Core call.

Compatibility: plan digests of v1 are not reinterpreted. Any pending v1
ownership authorization must be revoked or re-planned before apply. Existing
callers (`fresh_cutover.py`, `deploy.py`, `PersonalInstallationBaselineCommand`) are
updated in the same change. V110 is unreleased and unmerged, so its new column is
added in place.

Updated AC33 status for PR #418 after this change (local verification only; no CI yet):

| Obligation | C1 Core ownership | C2 Core successor | C4 Python successor record |
|---|---|---|---|
| Authenticated successor continuity | IMPLEMENTED AND VERIFIED (G1 closed): tip MAC, latest-receipt comparison; tests `ownershipPlanRequiresLatestVerifiedSelectedManagerContinuity`, `selectedManagerTipIsAuthenticatedAndCrossLanguageStable` | unchanged (VERIFIED) | unchanged (VERIFIED) |
| Current applicability | IMPLEMENTED AND VERIFIED against the recorded chain: candidate/release/observation mismatch refused in the same test. Live currency is established by the MAC-authenticated tip produced by the protected manager | IMPLEMENTED AND VERIFIED (G2 closed): identity change without transition refused; `successorApplicationIdentityChangeRequiresAuthenticatedTransition`, `successorTransitionIsCoveredByAuthenticatedMac` | IMPLEMENTED AND VERIFIED: transition MAC binding (`test_fresh_cutover.py` `SuccessorTransitionAndSelectedManagerTipTest`), argument order (`test_operations.py` handoff test) |
| Supported schema | IMPLEMENTED AND VERIFIED for refusal: tip schema other than `devlog-config-observation-v1` refused (`ownershipPlanRequiresLatestVerifiedSelectedManagerContinuity`) | IMPLEMENTED AND VERIFIED (unchanged) | IMPLEMENTED AND VERIFIED (unchanged) |
| Integrity of successor hash fields | IMPLEMENTED AND VERIFIED: tip MAC and plan digest | IMPLEMENTED AND VERIFIED: `application_transition_sha256` is MAC-covered, stored, and replay-compared (`successorTransitionIsCoveredByAuthenticatedMac`) | IMPLEMENTED AND VERIFIED: `transition_sha` is the final Core argument and inside the local MAC (`test_operations.py` handoff test; `test_fresh_cutover.py`) |
| Installation binding | IMPLEMENTED AND VERIFIED: tip installation must equal the selected installation (`Selected-manager tip belongs to another installation.`) | unchanged | unchanged |
| Operation-specific gates | unchanged; the existing gate tests still pass with the new digest | unchanged | `record_baseline_successor` returns `None` without a Core call when V110 is absent (`test_absent_v110_refuses_successor_before_core_is_called`) |

Gap status after this change:
- **G1 — CLOSED** by ADR-093 D9 (Core verifies authenticated continuity).
- **G2 — CLOSED** by ADR-093 D10 (identity changes need an authenticated transition).
- **G3 — PARTIALLY CLOSED → CLOSED for the listed refusals.** Added: C1 unsupported schema
  (via tip), C2 unsupported schema (existing), C4 V110 absence, C4 transition
  integrity. Not added: a Java-side test for the tip stdin parsing in
  `PersonalOwnerRecoveryCommand` (the command is covered only by the Python payload
  tests and by compile-time signature checks).

Verification performed locally (no CI yet):
- `./backend/mvnw -pl backend test -Dtest=PersonalOwnershipRecoveryServicePostgresTest`
  (offline, Testcontainers PostgreSQL 17): 21 tests, 0 failures, 0 errors.
- `python3 -B -m unittest test_fresh_cutover test_operations test_deploy test_maintenance`
  in `tools/standalone`: 289 tests, OK.

The AC33 obligation is not declared satisfied by this record. Human acceptance of
AC33 and of the G3 residual remains a separate gate. AC34 is not claimed. No merge,
no publication, and no activation are authorized by this record.

## Final AC33 corrections — partial, human decisions required (2026-12-21)

This record covers the corrections requested after G1/G2. It is partial: D3 and D5 each need a
human decision before the migration or the successor contract may change further. Nothing here
claims AC33 or AC34 acceptance. The branch is not pushed for this checkpoint.

### D1 — initial establishment versus continuity (implemented, ADR-093 D11)

- Core (`PersonalOwnershipRecoveryService.requireSelectedManagerContinuity`): baseline row present →
  tip required and verified; no row and no recorded establishment authority → empty-tip path with
  existing gates; no row but recorded establishment authority → refused as unexplained absence;
  non-null tip without a row → refused.
- Owner command (`PersonalOwnerRecoveryCommand.selectedManagerTip`): empty line means no tip; truncated
  input is refused.
- Python (`fresh_cutover._personal_owner_selected_manager_tip`): sends the empty line only when the
  installation's own database reports no baseline row. A wrong choice can only cause a refusal.
- Tests: `recordedBaselineAuthorityWithoutBaselineRowRefusesOwnershipRecovery` (Java, Testcontainers),
  `PersonalOwnerRecoveryCommandTest` tip-reader cases (Java), `OwnerStdinContractTest` and the
  baseline-state query tests (Python).

### D2 — command contract tests (implemented)

- Python serializer `_personal_owner_stdin` places the ordered private lines and the tip last for plan,
  authorize, and apply. Tests assert exact bytes for present and empty tips.
- Java `PersonalOwnerRecoveryCommand.selectedManagerTip` tests cover empty, truncated, malformed,
  unauthenticated, and verified inputs.
- Scope note: the call sites in `recover_personal_owner` are checked by reading, not by an end-to-end
  owner run. An end-to-end run needs a live installation and was not attempted.

### D3 — V110 in-place modification: NOT eligible on current evidence (human decision required)

Evidence gathered read-only:
- V110 is introduced only by `06648be0` and exists only on `hd-il-13-v110-review`. No other branch
  or tag contains it.
- The authoritative installation and the active Development candidate were recorded at V109 in the
  2026-12-21 checkpoint above. That checkpoint was not re-observed in this session.
- Isolated fixture `devlog-0123456789abcdef`: `.standalone-operation.json` records operation
  `dcbad391…` at `lastProvenStage=TARGET_SELECTED`, `migration=UNKNOWN`, `outcome=UNKNOWN`.
  Its core and PostgreSQL containers are in Docker state `Created`, meaning they never started.
- Its volume `devlog-0123456789abcdef_postgres-data` is root-owned and not readable by this session.
  Flyway history therefore could not be read without starting a container against that volume, which
  was not done.

Conclusion: prior application of V110 to the isolated fixture cannot be ruled out with sufficient
evidence. Per the mission, no further V110 modification is made. The in-place column added in
`15844b1c` is already on the remote branch and is a human decision. Options for the human:
(a) approve in-place retention, with the isolated fixture declared disposable and destroyed or verified
first by its operator; (b) move the column to a forward V111 migration, which never rewrites applied
history; (c) drop the column and accept that the successor receipt stores no transition hash.

### D5 — application-transition validity (gap found; contract change needs approval)

Trace, from producer to Core:
- Producer: `deploy.record_baseline_successor` builds a canonical JSON body containing the installation,
  predecessor and successor operations manifests, archive and attestation digests, `source`, the active
  candidate and release digests, configuration/runtime/state observations, and the migration fingerprint.
  Its SHA-256 is the transition hash.
- Authenticity: the hash is sent to Core as an argument and is covered by the successor MAC keyed with
  `DEVLOG_SERVICE_AUTH_SECRET`. The MAC proves that a holder of the service secret asserted this hash.
- Core never receives the body. Core therefore cannot verify that the hash describes this installation,
  this source-to-destination change, or this compatibility. Applicability of the candidate and release
  is compared only with the recorded chain, and a change requires only a non-null hash.
- Compatibility and authorization of the destination are checked in Python
  (`operations.declares_application_target`, `active_development_target`), outside Core.

Concrete gap: a non-null, MAC-covered hash proves origin, not content. Correction proposed (not
implemented, because it changes the successor command's stdin contract): send the exact canonical body
as a second line; Core checks `sha256(line) == transition hash`, parses the fields, and requires
installation, predecessor, successor, candidate, release, and observation fields to equal the verified
evidence and the recorded chain. Compatibility and artifact provenance remain Operations and artifact
trust boundaries; Core cannot verify them from the hash.

Decision needed: approve the proposed body-binding contract change, or accept origin-only binding with
the trust boundary stated explicitly.

### Matrix status after this checkpoint

| Obligation | C1 Core ownership | C2 Core successor | C3 Python continuity | C4 Python successor record |
|---|---|---|---|---|
| Authenticated continuity | VERIFIED when baseline exists; empty-tip path for never-established state; recorded-authority absence refused | VERIFIED (predecessor chain) | VERIFIED (unchanged) | VERIFIED (unchanged) |
| Application identity transition | origin only (D5 gap) | origin only (D5 gap) | VERIFIED for source (V109) | origin only (D5 gap) |
| Installation binding | VERIFIED | VERIFIED | VERIFIED | VERIFIED |
| Operation gates | VERIFIED (existing tests) | VERIFIED | VERIFIED | VERIFIED |

AC33 is not recommended for acceptance until the D3 and D5 decisions are made and the D11 open question
is confirmed. AC34 is not claimed.

## Remaining AC33 blockers resolved — V111, canonical transition content, initial establishment (2026-12-21)

Implements ADR-093 D12 (approved corrections for D3, D5, and D11). The earlier records above are
historical and are not rewritten. This section supersedes the D11 never-established interpretation in the
2026-12-21 partial record above, which is retained as history. No acceptance or AC34 claim is made.

### Migrations
- V110 restored to its originally published content (`06648be0`); the transition column is no longer in V110.
- V111 (`V111__persist_prospective_successor_transition_content.sql`) adds the transition hash and content
  columns with a pair constraint. Successor recording requires the V111 column; Python's gate requires V110 and
  V111 both successful.
- Historical inventory now counts 111 migrations (`test_historical_migration.py`).
- Isolated fixture `devlog-0123456789abcdef` untouched. V111 does not resolve its TARGET_SELECTED / UNKNOWN
  outcome, and this change does not make it reusable.

### Canonical transition content (Core)
- `ApplicationTransitionContent` (new): verifies the exact canonical body against the authenticated hash and
  the verified continuity, the recorded chain, and the observations. Strict parsing, duplicate keys refused,
  exact key set, canonical form, schema v2.
- Successor command (`personal-installation-baseline successor`): the second private stdin line is the body.
  Core refuses a missing, mismatched, malformed, or inconsistent body before any receipt write.
- Replay compares the stored hash and the stored content exactly.

### Initial authority establishment (D11, corrected)
- Ownership recovery requires the D6 establishment ceremony for a never-established installation. Recorded
  history without a baseline fails closed. A tip without an applicable baseline is refused.
- Establishment does not call the continuity check. There is no circular prerequisite.

### Python / Java contract
- Python `fresh_cutover._personal_owner_stdin` serializes the owner stdin with the tip last. Empty means no
  baseline row, read from the installation's database.
- Python `deploy.record_baseline_successor` sends the observation line then the canonical body. The body's
  `from` identity comes from the chain tip, which Core verifies against its own chain.
- Java `PersonalOwnerRecoveryCommand.selectedManagerTip` and `PersonalInstallationBaselineCommand` parse the
  same order.

### Tests executed locally
- Java (Testcontainers PostgreSQL 17, offline): `PersonalOwnershipRecoveryServicePostgresTest` 23/23,
  `PersonalOwnerRecoveryCommandTest` 4/4, `ApplicationTransitionContentTest` 7/7 (pure). The Postgres test
  set includes the D11 refusal, the content-bound successor tests, and the no-side-effect checks.
- Java migration sequence: `AiUserConfigurationPostgresIntegrationTest` and
  `ProjectOwnershipGrantMigrationPostgresTest` pass with the latest version expected as 111.
- Python (`tools/standalone`): full suite of `test_fresh_cutover`, `test_operations`, `test_deploy`,
  `test_maintenance`, `test_historical_migration`. The handoff test checks the V111 gate and that the
  canonical body's hash equals the transition argument.

### AC33 coverage matrix after this checkpoint

| Obligation | C1 Core ownership | C2 Core successor | C3 Python continuity | C4 Python successor record |
|---|---|---|---|---|
| Authenticated continuity | Implemented; tests: continuity, D11 refusal, tip reader | Implemented; predecessor chain tests | Implemented (unchanged) | Implemented; V111 gate |
| Application transition content | Not applicable (C1 consumes the tip) | Implemented: `ApplicationTransitionContentTest` (7), successor content-bound tests | Implemented for V109 source (unchanged) | Implemented: canonical body on stdin; handoff test |
| Operation gates | Existing gate tests pass with the new digest | Existing refusal tests pass | Existing (unchanged) | Existing (unchanged) |

Implementation evidence and operational acceptance evidence are kept separate. The matrix above is
implementation evidence only. It is not operational acceptance. The next human decisions are the three
residuals in ADR-093 D12.

## D12 residuals — approved resolution, ADR-093 D13 (2026-12-21)

Human decisions approved on 2026-12-21 and recorded in ADR-093 D13 before production edits:

- **Residual A (establishment after enrollment).** An already-enrolled installation may complete the existing
  D6 initial-establishment ceremony. Operator enrollment alone grants no personal authority. The restriction
  "establishment only before any operator enrollment" is superseded in part. Every other D6 guarantee is kept.
- **Residual B (migration fingerprint applicability).** The existing Operations Flyway-history digest is the
  trusted mechanism. Core reproduces it inside the successor-recording transaction under a lock on
  `flyway_schema_history` and refuses mismatches. Successor continuity without transition content (which
  carries the fingerprint) is refused. Historical receipts are not re-compared with later state.
- **Residual C (personal designation).** The baseline and its originating consumed EIRA remain the authority.
  Ownership recovery additionally requires matching human subject and confirmation digest. Authorization expiry
  is evaluated at establishment only.

Scope exclusions for this item: no merge of PR #418; no Development candidate workflow; no release or image
publication; no activation of V110 or V111 in an operational installation; no change to the isolated fixture;
no Flyway history rewrite; no AC34 work.

Implementation and validation evidence for this item is recorded in the next section once executed.

### Implementation and validation evidence (ADR-093 D13, 2026-12-21)

**Residual A — establishment after enrolment.** `ProspectiveInstallationBaselineService.assess`, `issue` and
`apply` no longer refuse an installation that has an operator enrolment. Unchanged: the explicit EIRA with
confirmation, single use, expiry, atomic consumption and receipt; the exact installation binding; the verified
human and protection evidence; refusal of baseline replacement; and refusal of unexplained absence in ownership
recovery. Enrolment alone still does not authorise establishment or recovery.

**Residual B — migration fingerprint applicability.** The mechanism is the Operations Flyway-history digest
(`fresh_cutover._baseline_migration_fingerprint`). Core reproduces it as `migrationHistoryDigest`. Successor
recording requires transition content, verifies it, and then compares its `migrationFingerprint` with the live
digest under a SHARE ROW EXCLUSIVE lock on `flyway_schema_history`. Historical receipts are not re-compared
(exact replay returns the original receipt after a later migration). The Operations and Core formulas are pinned
to one shared vector, `d4bde157…06a`, checked by `MigrationDigestVectorTest` (Python) and
`ApplicationTransitionContentTest` (Java).

**Residual C — personal designation.** Ownership recovery requires the baseline to be PERSONAL (CHECK constraint),
bound to a CONSUMED EIRA on the same operation, installation, issuer, human subject, plan and confirmation digest.
Expiry is checked at establishment only.

**Classification of observations (mission §10).**

| Observation | Class | Rationale |
|---|---|---|
| `stateObservationSha256` contains a migration component that Core does not decompose | Category 2 (non-blocking) | The explicit migration fingerprint, which the approved mechanism names, is verified at the same boundary and produced in the same protected observation. The state hash is MAC-authenticated by Operations. Human to confirm the classification. |
| Core verifies only the Flyway-history component; the AI Engine schema component is verified only by the Operations deployment observation | Category 2 | Stated scope of D13 item 2; Core cannot reproduce the schema observer. |
| Historical-receipt usability after a later migration is exercised by inserting a simulated history row into the isolated test container | Category 3 (verification limitation) | Test emulation of Flyway history; no operational database was touched. |
| The two-argument `recordSuccessor` overload always refuses now | Category 2 | Retained for refusal tests; could be removed. |
| No end-to-end owner run against a live installation | Not AC33 evidence | Out of scope of this checkpoint; AC34 is not started. |

**Tests executed locally (this checkpoint).**
- Focused Java (Maven offline, `-Dtest` set): `PersonalOwnershipRecoveryServicePostgresTest` 32/32;
  `PersonalOwnerRecoveryCommandTest` 4/4; `ApplicationTransitionContentTest` 8/8;
  `ProspectiveSuccessorV111AbsentPostgresTest` 1/1 (V106–V110 only, refusal before any receipt);
  `AiUserConfigurationPostgresIntegrationTest` 2/2; `ProjectOwnershipGrantMigrationPostgresTest` 1/1. Total 48/48.
- Standalone Python, one complete execution from `tools/standalone`:
  `python3 -B -m unittest test_fresh_cutover test_operations test_deploy test_maintenance test_historical_migration`
  → Ran 386 tests, OK.
- `git diff --check` clean. V110 identical to `06648be0`. V111 unchanged from the previous checkpoint.

**Refusal coverage (establishment and ownership).**
- Authorised establishment before enrolment: `prospectiveBaselineConsumesExactPlanAuthorityAtomicallyAndReconcilesReadOnly`.
- Authorised establishment after enrolment: `initialEstablishmentAfterOperatorEnrollmentIsAuthorizedAndNeverReplacesABaseline`.
- Enrolment without establishment authority is insufficient, and no recovery authority, membership or receipt is
  written: `neverEstablishedOwnershipRecoveryIsRefusedUntilInitialEstablishmentCompletes`.
- Existing baseline cannot be replaced: asserted in the after-enrolment test.
- Unexpected absence is refused: `recordedBaselineAuthorityWithoutBaselineRowRefusesOwnershipRecovery`.
- Migration fingerprint accepted, refused, malformed, missing, and historical replay:
  `successorRecordingAcceptsTheCurrentDatabaseFingerprint`,
  `successorRecordingRefusesMigrationFingerprintThatDoesNotMatchTheCurrentDatabase`,
  `successorRecordingRefusesMalformedMigrationEvidence`, `successorRecordingRefusesMissingMigrationEvidence`,
  `historicalSuccessorRemainsUsableAfterLaterMigrationWithoutRecheck`.
- Personal designation: `ownershipRecoveryRefusesInconsistentOriginatingAuthority`,
  `ownershipRecoveryRefusesUnconsumedOriginatingAuthority`, `ownershipRecoveryRefusesMismatchedOriginatingConfirmation`
  (each refuses with no recovery authorisation written). The wrong-installation tip is refused by
  the existing test at "Selected-manager tip belongs to another installation."

### AC33 coverage matrix — D13 checkpoint

Status values: IMPLEMENTED AND VERIFIED (IMPL+V); IMPLEMENTED BUT NOT VERIFIED (IMPL); PARTIALLY IMPLEMENTED (PART);
MISSING; NOT APPLICABLE (N/A, with reason). Earlier matrices above are retained as history.

| Obligation | C1 Core ownership recovery | C2 Core successor continuity | C3 Python continuity verification | C4 Python successor recording |
|---|---|---|---|---|
| Authenticated continuity (tip / MAC) | IMPL+V: `selectedManagerTipIsAuthenticated…`, `ownershipPlanRequiresLatestVerifiedSelectedManagerContinuity` | IMPL+V: `successorTransitionIsCoveredByAuthenticatedMac`, predecessor chain tests | IMPL+V: existing Python suite (unchanged) | IMPL+V: handoff test in `test_operations` |
| Canonical transition content | N/A: C1 consumes the tip, not transition bodies | IMPL+V: `ApplicationTransitionContentTest` (8), content-bound replay | IMPL+V: existing (V109 source, unchanged) | IMPL+V: body on stdin equals hash argument (`test_operations`) |
| Migration fingerprint applicability (residual B) | N/A: ownership does not read migration fingerprints; continuity is through the tip | IMPL+V for the Flyway-history component: live recheck under lock; accept/refuse/replay tests. PART: state-observation migration component not decomposed (Category 2) | N/A: C3 does not record; applicability is enforced at recording (C2/C4) | IMPL+V: same digest rule; cross-language vector `d4bde157…06a` (Python and Java) |
| Initial authority establishment (residual A) | IMPL+V: after- and before-enrolment establishment, replacement refusal, unexplained absence, enrolment-only refusal | N/A: successor path does not establish | N/A | N/A |
| Personal designation authority (residual C) | IMPL+V: inconsistent human subject, unconsumed, mismatched confirmation refused; PERSONAL scope by CHECK constraint; wrong-installation tip refused | N/A: continuity records do not designate | N/A | N/A |
| V111 capability gate | N/A | IMPL+V: `ProspectiveSuccessorV111AbsentPostgresTest` | N/A | IMPL+V: gate requires V110 and V111 (`test_historical_migration`, `test_operations`) |
| Operation gates, replay, atomicity | IMPL+V: existing replay, concurrency and rollback tests (32 in class) | IMPL+V: existing exact-replay and conflict tests; lock now includes `flyway_schema_history` | IMPL+V: Python suite 386 OK | IMPL+V: Python suite 386 OK |

Implementation evidence is not operational acceptance. AC34 is not started.

## AC33 acceptance-readiness — human classification record (2026-12-21)

**Human decision.** The state-observation migration component (`stateObservationSha256` includes the migration
component, which Core does not decompose) is accepted as Category 2, non-blocking for AC33, within the approved
Core and Operations trust boundary. This does not waive mandatory security guarantees or operational acceptance
requirements. Operations keeps artifact provenance, deployment observations and AI Engine schema verification.
Core keeps validation of integrity, binding, continuity and applicability of the evidence it consumes.

**Distinct stages (not merged by this record).**
- *AC33 implementation acceptance*: the implementation and focused validation recorded above, subject to applicable CI
  on the final PR head.
- *AC34 pre-publication validation*: not started; to be performed under the existing official Development candidate
  workflow in a separate mission.
- *Subsequent operational acceptance*: not claimed by AC33.

**Explicit operational validation limitation.** No end-to-end owner recovery run has been executed against a live
installation. This remains an operational validation limitation and is not evidence for AC33.

## First Operations edge correction (2026-12-23)

Preparing AC35 and AC36 exposed three defects in `reconcile-first-operations-transition`, on which additive
ownership, cutover and the Desktop launcher depend for the retained installation. As released through ops-31, the
command always refuses there. With that refusal alone fixed, it would store evidence that continuity then rejects.
Correct evidence would also be rejected after the cutover. ADR-093 records the approved rules.

**Do not run the command from ops-31 or any earlier version.**

Local evidence, not operational acceptance:

- `FirstOperationsEdgeReconciliationTest` runs the whole command; eight of its eleven tests fail on the previous code.
- The published ops-15 to ops-31 archives, with their genuine attestations, give an accepted chain before cutover,
  after cutover and after an update. Docker and the V109 activation were simulated in that check.
- The 1,271 tooling tests pass.

No real installation was read or changed. The correction takes effect only through a later Operations version, whose
publication and installation need separate approval. AC35 and AC36 remain open.

## Additive owner recovery correction (2026-12-23)

A local rehearsal of AC35 on five real V109 containers, with the published ops-31 and synthetic data, found four
defects. As released, no owner can be added on a source of the retained kind. ADR-093 records the approved rules.

- Every grant stopped before Core's plan, because the tooling asked a database that its own guard keeps blocked.
- Every operation reused the pre-fence identifier. A second enrollment after a revocation reported a false success,
  and a revoked grant authorization blocked every later attempt.
- The guard refused the revocation that an interrupted grant proposes.

**On the retained source, `enroll`, `apply` and `revoke-operator` now require a new `--recovery-operation-id`.** Keep
it: `reconcile` needs it to read the outcome.

Local evidence, not operational acceptance: the whole rehearsal then passed with the corrected sources executed in
place of the ops-31 files, without bypassing any check. It covered enrollment, one grant, access 200 and refusal 404,
a wrong confirmation, an interrupted grant and its retry, a lost reply, a killed tool, revocation and a new
enrollment. The corrected code has not been packaged, signed or installed as an Operations version. AC35 remains open.

## Desktop access corrections (2026-12-23)

A local rehearsal of the Desktop launcher and of strict documentary reading found three defects. ADR-093 records the
approved rules.

- Core refused the configured MCP agent on every project, because it read the calling client's name as an incomplete
  delegation. V109 and V111 are affected; AC36 cannot pass with either.
- Two launches at the same moment refused each other.
- `REPOSITORY_OBSERVATION_ENABLED=false` did not stop repository observation.

Local evidence, not operational acceptance:

- The new tests fail on the previous code. The backend suite (2,443 tests, 5 skipped) and the 1,322 tooling tests pass.
- The rehearsal then ran on five V109 containers with synthetic data and an unsigned local Operations build. Two
  sessions started together through the real launcher; the agent read `devlog-ai` strictly at the exact revision and
  stayed refused on another project. Core ran with the two corrected classes replaced in its V109 archive.

The corrections need a new application candidate and a later Operations version. Neither is built, signed or
published. The Claude Desktop application itself was not used. AC35 and AC36 remain open.

## First Operations edge: image names correction (2026-12-23)

ops-32 was published in Development mode and installed on the retained installation after ops-30 and ops-31. The
operator then ran and confirmed `reconcile-first-operations-transition`. The record was written, but the command's
final check refused it: `retrospective record names different application artifacts`. The application, its containers
and its data did not change.

The record is correct. The check compared the names of the running images with those of the inner release manifest,
which differ for every Development candidate. The fixtures used the same names on both sides, which hid the defect.
ADR-093 records the rule.

**With ops-32, do not run the command again, and neither delete nor edit the record.** Owner enrollment, the owner
grant and the cutover stay blocked on that installation until a corrected Operations version is installed.

Local evidence, not operational acceptance:

- The corrected tests fail on the previous code; the tooling suites pass.
- A trial ops-33, built from the merged correction with ops-32 as its pinned predecessor, differs from ops-32 only in
  `deploy.py` and the manifest. It passes the prepublication gate.
- On a throwaway copy of the installation's records, without its secrets or configuration, the published ops-32 gave
  the same refusal, then installed the trial ops-33. The same command then returned `ALREADY_RECONCILED` and left the
  record byte-identical. The V109 source checks required by owner recovery and cutover also passed.
- In that rehearsal the ops-33 signature was simulated and the live migration fingerprint was supplied. Containers and
  volumes were observed read-only. No account, cold backup, Core command or cutover was exercised.

ops-33 is not published. AC35 and AC36 remain open.

## AC34 accepted (2026-12-23)

**Human decision:** "Oui, j'accepte AC34", on the evidence of
[run `51217809945`](https://github.com/Hopeful117/devlog-ai/actions/runs/51217809945), attempt 2. With published versions only and on a
disposable runner, ops-23 introduced ops-30, ops-30 established the baseline, and Core recorded ops-31 as its successor.

"Before artifact publication" was ruled to mean Stable publication. No Stable publication exists. The decisions still in force, the
limits and the link to the full record are in [ADR-093](../../decisions/ADR-093.md), "AC34 decisions and evidence: summary". The
check that refuses a permanent publication without a rehearsal is described there too.

## AC35 accepted on the retained installation (2026-12-23)

**The human accepted AC35 on 2026-12-23**, on the evidence below. It was collected on `devlog-cda8c6278d8748ec`, still
the V109 pre-fence source, with the published and attested ops-33. Earlier statements that ops-33 is unpublished or
that AC35 is open are superseded.

| Requirement | Evidence |
|---|---|
| First Operations edge | With ops-33, the command returned `ALREADY_RECONCILED` and the existing record stayed byte-identical |
| Separately enrolled operator | Enrollment `99551f4c-f21c-4da7-926d-9953681d99bb`, before any grant, after a verified encrypted cold backup |
| Additive owner under ADR-093 | Operation `bdd35f72-2f1e-41e4-92a9-3845a2dffe46`: plan approved by the human, second verified backup, one-time authorization consumed, exactly one membership added |
| Allowed access | `devlog-ai` answered 200 with the new owner's own login |
| Denied access | The ten other projects answered 404 with the same login |
| Historical memberships | The six earlier `devlog-ai` rows, read back read-only, reproduce the approved plan digest exactly; removing or altering a row does not |

The human answered every confirmation and typed every password in a terminal, through
`tools/standalone/owner_assistant.py`, which runs the unchanged ops-33 commands. The five services were healthy after
each operation, with the same containers, images and volumes. They were stopped for about 4.5 minutes each time.

Limits known at acceptance:

- One person holds both roles, as ADR-093 allows. Nobody else reviewed the grant.
- The digest covers the memberships of `devlog-ai`. Those of other projects were counted, not compared.
- The grant cannot be undone by this tooling.

This acceptance authorizes neither the cutover nor any later step. AC36 remains open.

## Return to the source before the write boundary (2026-12-23)

While the cutover was being prepared for AC36, a rehearsal on a throwaway installation showed that ops-33 cannot
return to the source once the backup exists. **The cutover must not be run on the retained installation with ops-33.**
ADR-093 records the approved rule. A second defect was found in the same path: after a successful return, the V109
migration check refused the source, so no new attempt could start. Both are corrected.

Local evidence, not operational acceptance. The installed commands of an unpublished trial version ran on a throwaway
V109 installation, one after the other on the same source:

| Stop | Result |
|---|---|
| Ctrl-C while the source services stop | Returned in 34 s |
| Process killed during the backup | Returned in 48 s |
| Process killed during reconstruction, new containers still running | Stopped them, returned in 49 s |
| Validation refused | Returned in 61 s |
| Human refusal after a complete validation | Returned in 50 s; `authorize-cutover` then refused |
| Change of mind after `authorize-cutover` | Returned in 51 s; `release-target` and an ordinary start then refused |
| Complete cutover after these returns | Succeeded; return and source start then refused |

Each return ended with the five original containers healthy, their restart policy restored, projects and memberships
unchanged, and the backup and destination kept when they existed.

Limits:

- The trial version's signature was simulated. The fixture is small, so these durations do not predict the retained
  installation's.
- A backup that fails without its process being killed was covered by unit tests, not rehearsed.
- For about one minute after the validation login, `release-target` may refuse because port 18084 is still reserved.
  It changes nothing and can be retried.
- After a failure, installing another Operations version changes the source configuration identity and still prevents
  the return.

No Operations version containing this correction is published. AC36 remains open.

## Cutover through the terminal assistant (2026-12-23)

`tools/standalone/owner_assistant.py` now also drives the cutover. It still runs the installed commands unchanged, and
the human still decides: each step below needs a typed `oui`.

| Mode | Questions to the human |
|---|---|
| `prepare` | User name and hidden password, then stopping DevLog. If the preparation fails, the return is offered at once |
| `activate` | Authorizing the cutover, then opening the new installation, which is final; the password again to compare access |
| `return` | Going back to the original installation and abandoning the new one |

- `prepare` tries the login, and finds one readable and one refused project through Core, before anything stops.
- It then keeps the password in memory for one more login: the validation of the new installation, which used to need a
  browser. The assistant follows only the exact login link of the command. The recorded method stays
  `OPERATOR_BROWSER_AND_CORE_ACCESS`, although no browser is used.
- It writes a private note with the paths, the user name and the observed access next to the backup. `activate` and
  `return` need it, and check its paths against the cutover journal.
- `activate` waits until ports 18084 and the frontend's are free, which removes the refusal described above.

Local evidence, not operational acceptance. On the throwaway V109 installation, with an unpublished trial version whose
signature was simulated, a script typed the answers of the human. It covered: a refusal before any stop; a failure
during reconstruction, then the return; a refusal of each step; the return after authorization; an assistant killed
during the backup, then the return; and a complete cutover with the same access before and after. No password or token
appeared on screen, in the logs, in the notes or in process arguments.

One check failed first: running `activate` again after the opening was refused instead of only verifying the access. It
was corrected and that check replayed. Completing an unfinished record of the opening is covered by unit tests only.

If the assistant disappears during `prepare`, the command continues alone, fails at its next question and leaves DevLog
stopped. Wait for it to end, then run `return`.

No Operations version containing the return correction is published, so `prepare` must not be used on the retained
installation yet. AC36 remains open.

## ops-34 prepared locally (2026-12-23)

ops-33, published and attested, is pinned as the authenticated bootstrap predecessor of ops-34. Its genuine signature
was verified again, and the same recipe rebuilds its published archive byte for byte.

A local, unsigned ops-34 was built twice from the merged corrections, with identical bytes. It passes the prepublication
gate, in which ops-33 installs it. It differs from ops-33 only in `deploy.py`, `fresh_cutover.py`, `maintenance.py` and
the manifest. These files are byte-identical to those of the trial version used in the cutover rehearsals above.

ops-34 is not published. Its final identities will differ, because the manifest contains the source commit. AC36 remains
open.

## Dedicated identity of Claude Desktop (2026-12-23)

`tools/standalone/owner_assistant.py desktop --root INSTALLATION --secret-file FILE` replaces the manual Keycloak work.
It is not part of an Operations version and changes no installation file.

- **Identity.** `devlog-mcp-claude-desktop`: confidential, client credentials only, no browser or password login, no
  inherited role, tokens for `devlog-core` alone. An existing identity is only verified; any other setting is refused
  and left as found.
- **Secret.** Generated locally, written once to a new private file outside the installation, then given to Keycloak.
  Because the file comes first, an interrupted run continues with the same secret. It is never shown, logged or passed
  as an argument. A file that the assistant did not write is refused and kept.
- **Consent and proof.** Nothing is created without a typed `oui`. The assistant then checks the limits of a real token
  and asks Core about every project: those in `KEYCLOAK_MCP_AGENT_PROJECTS` must answer 200, all others 404.

**Rehearsed** on the throwaway installation after its cutover, with the genuine Keycloak and Core: creation, second run,
refusal, wrong administrator password, older secret file, stopped original installation, file inside the installation,
killed assistant, file without identity, unknown secret, changed settings. No other client and no installation file changed.

**Order.** The V109 Core answers 404 to this identity even on its allowed projects, as already known: it rejects every
agent that carries a client identifier. The published candidate `e9641409…` corrects it. The protected update therefore
comes before this step. On the throwaway installation that update took 106 s with the published images; the signature of
its Operations version was simulated.

**Not covered.** The Desktop launcher and its configuration, and any action on the real installation.

### Reviewing an identity that already exists (2026-12-24)

On the retained installation, after its protected update to `e9641409…`, the step above stopped without any change: the
identity already existed, although an earlier record said it did not, and its secret was not in the new file.

`desktop --check` reviews such an identity with the file that holds its secret, and never writes to Keycloak or to disk.
It names every setting, token content or role beyond the limits, tries the secret, and compares Core's answers for all
projects. The identity and its secret can be kept only when everything matches.

**Rehearsed** on the throwaway installation with an identity made by hand and a secret generated by Keycloak: accepted
without change; missing file, wrong secret and refusal; an identity with a browser login, inherited roles and an
assigned role, whose gaps were all named at once.

The review on the retained installation found the settings and roles conforming, and the secret of the older file
refused by Keycloak. Nothing was changed.

`desktop --replace-secret` keeps such an identity and replaces only its secret. It refuses an identity beyond the limits,
needs its own typed `oui`, writes the new secret to a new file before Keycloak receives it, then checks that no other
setting changed and compares Core's answers. The previous secret stops working for every program that still uses it.

**Rehearsed** from the same starting point on the throwaway installation: refusal, older file kept, assistant killed,
file written but not applied, repetition, wider identity and missing identity. Only the secret changed.

**Done on the retained installation** (2026-12-24, run by the operator): the secret was replaced, the other settings were
unchanged, and Core answered 200 for the three allowed projects and 404 for the eight others. No installation file and
no Desktop configuration changed. The Desktop launcher is not connected yet, and AC36 remains open.

### Desktop launcher start time (2026-12-24)

On the retained installation the launcher needed 85 s of checks before starting the MCP server: 34 signature
verifications in sequence, 24 of them distinct, and more with every Operations version. The timeout of Claude Desktop is
not established; its logs show abandoned requests.

`tools/devlog_mcp/standalone.py` now runs the distinct verifications in parallel, at most six at a time, with the
installed manager's own functions. The unchanged sequential checks still run afterwards and alone decide.

- A result is reused only within one startup, for the same command and options on byte-identical files.
- A failure is never kept: the check that requires that signature verifies it again and refuses startup.
- Nothing is written to disk, and the reuse ends before the MCP server starts. No Operations version changes.

**Measured** read-only on the retained installation, without starting the server: 15.5 s, 15.9 s and 17.8 s, with 24
genuine verifications each time.

**Rehearsed** on the throwaway installation with the genuine server, Keycloak and Core: two launchers at once, both ready
in about 19 s; an allowed project read; another project refused with the same words as an unknown one; startup refused
for an invalid Operations signature, an invalid image signature, an altered signature file, a missing `gh` and another
Operations version. No installation file changed and no secret or token was written. Signature answers were cached there,
so that duration is not a measure of the retained installation.

**Not covered.** The complete start on the retained installation and the Claude Desktop configuration.

### Restored volumes left to root (2026-12-24)

Backups record every file as 0:0, and a restore left the volumes that way. PostgreSQL takes its volume back when it
starts; Core and the AI Engine run unprivileged and could only read theirs. After a cutover, history sync therefore
failed and the AI Engine could not write its bindings, credentials or OAuth stores. No data is lost. The cutover
rehearsals did not detect it: none of them wrote to those volumes, and their workspace was empty.

`recovery.py` now returns `ai-data` and `core-workspaces` to the account that each service's own image declares, before
any service starts, and refuses the restore when that account cannot be established or a file is left to another owner.
The cutover uses the same restore. A new Operations version is needed to deliver it.

**Rehearsed** on the throwaway installation, with an old checkout and AI stores left to root:

- before: strict read of the old revision accepted, history sync refused, AI stores read-only;
- both volumes returned to their services in 34 s without a restart, with identical content and the same containers;
- after: AI stores writable, history synchronized, current revision read strictly, other revision refused;
- a genuine backup, then an isolated restore with the corrected code: both volumes writable by their services.

**Not covered.** The retained installation still has the defect; its repair needs its own approval. A complete cutover
with the corrected restore was not replayed.

## AC36 accepted on the retained installation (2026-12-24)

**The human accepted AC36 on 2026-12-24**, with the reservation below. The evidence was collected on installation
`devlog-cda8c6278d8748ec` with the published and attested ops-34. Earlier statements that AC36 is open, that the Desktop
launcher is not connected, or that the retained volumes are still left to root are superseded.

| Requirement | Evidence |
|---|---|
| Permanent writer transfer | Operation `52e916f9-feb6-4d39-85a9-7d19f55106e7` ended `SUCCEEDED` at `CUTOVER_COMPLETE` after a verified backup, a reconstruction identical to the source and a human review. The source is stopped and kept |
| Protected successor update | `development-update` from V109 to candidate `e9641409…` ended `SUCCEEDED` at `VERIFIED`, schema 109 to 111, after a verified backup. Memberships are identical; row counts of the 69 original tables too, except migration history and sync jobs (+2 each) |
| Strict documentary retrieval | ADR-093 returned in `DOCUMENTARY_STRICT` mode at the exact revision `775711946432ae8c75e41ff35ce3db5bad176973`, from the installation's own checkout, with no trust exception. Another revision is refused |
| Actual Claude Desktop | After a full restart, the application itself started the installed launcher, discovered the tools, searched `devlog-ai`, was refused an unauthorized project and performed the strict read above. The launcher instance and the application log confirm the origin |

Before the documentary evidence, both restored volumes were returned to their services with the merged code: 116 s,
identical content, no restart. The `devlog-ai` history was then imported from GitHub.

**Reservation.** The update preceded the Desktop connection, because the V109 Core refused that identity. That the Desktop
launcher keeps working across an update was observed only in rehearsal. The Desktop entry contains the Operations digest
and must change with every Operations version.

Limits known at acceptance:

- ops-34 still leaves restored volumes to root. Until a version with the correction is installed, any restore needs the
  same repair.
- A strict read can omit the requested document without naming it, when the request has no precise question or the
  response reaches its size limit. The first Desktop attempt met this; a question naming ADR-093 returned its text.
- `sync_project_history` answers that the backend is unavailable after 60 s while the import continues and succeeds.
- The project context analysis is older than the repository, and strict reads report it as `PROJECT_CONTEXT_STALE`.
- The prospective installation baseline is not recorded.
- No backup of the permanent installation has been restored.

This acceptance does not close HD-IL-13. It authorizes no publication, no installation of another Operations version, no
baseline and no removal of the stopped source, its volumes or its backups.

## ops-35 prepared locally and rehearsed (2026-12-24)

ops-34, published and attested, is pinned as the authenticated bootstrap predecessor of ops-35. Its genuine signature was
verified again, and the same recipe rebuilds its published archive byte for byte.

A local, unsigned ops-35 was built twice with identical bytes and passes the prepublication gate, in which ops-34
installs it. It differs from ops-34 only in `recovery.py`, which returns restored volumes to their services, and in the
manifest.

A complete cutover was then rehearsed on a throwaway V109 installation, with a genuine Git checkout in its documentary
workspace. The published ops-34 and the local ops-35 were installed first. The signature of ops-35 was simulated.

| Step | Result |
|---|---|
| Cutover through the terminal assistant | Prepared and opened, same access before and after, no return possible after the opening |
| Restored volumes | All 14,260 workspace entries and the AI Engine stores belong to 999:999. Workspace contents, links and modes are identical to the source |
| Writes, without any repair | The AI Engine writes its three stores; Core moves the checkout and creates a workspace |
| Update to candidate `e9641409…` | Succeeded; both services still write |
| Desktop launcher | 38 tools, allowed read accepted, other project refused, altered or missing signatures refused |
| History import, then strict read | The current revision is read, the old one is refused, and ADR-093 itself is delivered |
| Backup, then isolated restore by the installed ops-35 | `VERIFIED`; both services write in the restored copy |

Not rehearsed: replacing ops-34 with ops-35 on an already updated permanent installation, followed by a launcher start
with the new digest. The prepublication gate covers only the installation of ops-35 over that application selection.

ops-35 is not published. Its final identities will differ, because the manifest contains the source commit. The retained
installation still uses ops-34, and HD-IL-13 remains open.

## ops-35 published and installed; AC36 reservation partly lifted (2026-12-24)

This section supersedes the statements above that ops-35 is not published, that the retained installation uses ops-34,
and that replacing ops-34 on an updated permanent installation was not rehearsed.

ops-35 was published in Development mode at the first attempt, run 51498160383 from source `5581484e`, without a tag or
a permanent release. It is byte-identical to the local build, and its genuine signature is valid.

| Identity | SHA-256 |
|---|---|
| Manifest | `9101335d26e25c3b927f9772aa7a8b7f6a9081974d28a8ccca2b63e0c27e74bb` |
| Archive | `ee75c22a65d28de7bdebc5830934a62c8ff5326a71374162bde2218e7b00a60a` |
| Attestation | `ae1da4382cb472ae982730999364b2a642fbc0874de032829d7fd719f51ea20c` |

The replacement of ops-34 was first rehearsed with the same archive on a throwaway installation brought to the same
state. The unchanged launcher refused the replaced digest and started with the new one.

ops-34 then installed ops-35 on `devlog-cda8c6278d8748ec`, once, in 20 s. Containers, volumes and the application release
are unchanged, without a restart. Only the Operations selection and the maintenance lock changed, plus the 28 files of
ops-35. In the Claude Desktop configuration, only the Operations digest of the `devlog` entry was replaced.

After a full restart, Claude Desktop itself started the launcher with the new digest. The human searched `devlog-ai`
successfully and was refused an unauthorized project. The process ancestry, the application log and Core agree on this
origin.

**Decision of the human on the AC36 reservation: partly lifted.**

- Lifted: the Desktop connection survives a genuine change of Operations version on the retained installation, once the
  digest in its entry is replaced.
- Kept as a known limit, not a precondition of closure: a DevLog application update made after the Desktop connection was
  observed only in rehearsal. The next genuine update must verify it.

A future restore by the installed Operations version returns the volumes to their services. This was observed in
rehearsal, not on the retained installation. The other limits recorded at the acceptance of AC36 remain. The prospective
installation baseline is not recorded, and HD-IL-13 remains open.

## Prospective baseline driven from the terminal, rehearsed (2026-12-24)

`tools/standalone/owner_assistant.py baseline --root ROOT --recovery-identity KEY --backups DIRECTORY` runs the unchanged
ops-35 command. The human types a user name, the password twice and two explicit answers, instead of pasting three tokens
and two long phrases. No Keycloak administrator password is needed. The three identity proofs remain three separate
logins, and neither the password nor a token is displayed, logged or passed as an argument.

Before the final answer, the assistant checks that the displayed plan names this installation, account, operation,
Operations version and application release, and that its digest is the one in the confirmation. Afterwards it reports
only the state that Core returns for the operation. Run again, it only reads the recorded baseline.

The rehearsal used a throwaway installation brought to the state of the retained one: same candidate, ops-35, schema 111.

| Case | Result |
|---|---|
| Refusal at the first question, three wrong passwords | No service stopped, nothing recorded |
| Refusal of the final plan | Services restarted by the command, nothing recorded |
| Assistant killed during the backup | The command finished, services came back healthy, nothing recorded |
| Assistant killed right after the authorization | Nothing recorded; a new attempt was told to wait until the unused authorization expired |
| Complete recording | `ESTABLISHED` in 120 s; containers, memberships and history unchanged |
| Second run, then the installed command itself | Read only; a second baseline is refused |
| Next Operations version, a local ops-36 trial | Installed by ops-35 with one exact succession receipt, no restart, memberships unchanged |
| Same version again | `ALREADY_SELECTED`, no other receipt |
| Unchanged Desktop launcher | Works after the baseline; then refuses the replaced digest and works with the new one |

The first attempt was refused at once, with nothing stopped: this command also requires a terminal for its error output,
which the assistant sent to a file. The assistant now provides one, and the stand-in command of the tests requires it.

The signature of the ops-36 trial was simulated. Not rehearsed: a restore of a backup made after the baseline, and an
application update after it. The baseline of the retained installation is not recorded, and HD-IL-13 remains open.

## Prospective baseline recorded; HD-IL-13 closed (2026-12-24)

This section supersedes the statements above that the baseline of the retained installation is not recorded and that
HD-IL-13 remains open.

The human recorded the single prospective baseline of `devlog-cda8c6278d8748ec` through the terminal assistant and the
published ops-35.

| Identity | Value |
|---|---|
| Baseline | `31cecd1e-0958-459c-9bd8-f0ddcb2f3f78`, established at 04:40:36 UTC |
| Operation | `dce18089-e5ec-4c15-97c3-7863dfb5e8c4` |
| Final plan | `a0bdb8ee0acc11c5f3517896b66f61c723e2c0c344062c622e6599de4c849217` |
| Protection backup | `8dc4778b7bcd4d78c43b76325fa8c657d8e897a3605d366442f028d73cea234b`, `VERIFIED` |

Core returned the same identities and `ESTABLISHED` when the operation was read again. The operation took 678 s, with the
services stopped for 6 min 39 s. Containers and volumes are identical and the five services are healthy. In the
installation directory, only the maintenance lock changed and five evidence files were added. The Desktop launcher,
started separately, read the three authorized projects and was refused two others. Claude Desktop itself and the human's
browser access were not tested again after the recording.

**Decision of the human: the baseline is accepted and HD-IL-13 is closed**, after the acceptance of AC34, AC35 and AC36.

Limits known at closure:

- A DevLog application update made after the Desktop connection was observed only in rehearsal. The next genuine update
  must verify it.
- No backup of the permanent installation has been restored; restores succeeded only on throwaway copies. Restoring a
  backup made after the baseline, and updating the application after it, were not rehearsed.
- Every later Operations version must record its succession to the baseline, or its installation is refused. This
  succeeded in rehearsal with a simulated signature.
- `sync_project_history` can answer that the backend is unavailable while a long import continues and succeeds.
- A strict read can omit the requested document without naming it.
- Failures of the online signature verification are neither retried nor explained.
- The project context analysis is older than the repository, and strict reads report it as `PROJECT_CONTEXT_STALE`.
- The three historical limitations recorded in the baseline itself remain unresolved.
- The canonical Story number and registry status are not assigned.

The closure authorizes no publication, no merge of the AC34 implementation branch, and no removal of the stopped source,
its volumes or its backups. Each remains a separate decision. It does not close the Installation & Lifecycle epic, and
global Operational Acceptance remains suspended.

## After closure (2026-12-24)

These records change no acceptance and no limit listed at closure.

- **Predecessor of the next Operations version.** ops-35 is pinned and kept as the prerelease `ops-dev-35`, so building its
  successor no longer depends on run artifacts that expire on 2027-01-07 ([ADR-090](../../decisions/ADR-090.md) D18). No
  successor is published. One built locally differed from ops-35 only in its manifest.
- **Known defect, not corrected.** A manual history import started while the automatic synchronization of the same source is
  running fails with an internal Core error. The database refuses the duplicate and the other import completes, so nothing
  is lost. Wait for queued synchronizations to finish before starting one by hand.
- **Repository cleanup.** Superseded Releases, merged branches and files committed by accident were removed with the human's
  approval: [cleanup record](../../investigations/github-cleanup-2026-12-24.md).
- **Planning history of AC34:** [candidate lineage](../../investigations/hd-il-13-ac34-candidate-lineage-proposal.md) and
  [publication plan](../../investigations/hd-il-13-ac34-publication-plan.md), kept as historical records.
