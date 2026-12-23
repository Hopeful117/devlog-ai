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

## AC34 rehearsal implementation (approved D20–D22)

**Status (superseded 2026-12-22 by D23–D28): the runners and gate are implemented and fake-backed-tested, but the isolated fixture cannot reach the required Development application foundation under the current enforcing code. AC34 is blocked on a further decision (see ADR-093 D27). Official rehearsal not executed. AC34 not accepted. Operational acceptance not claimed.**

Approved decisions applied:

- **D20 — ephemeral synthetic credentials.** `ephemeral_credentials()` in `tools/release/baseline_successor_runners.py` generates the synthetic human per run, passes them to the existing `provision_human` path over stdin, never writes them to files or argv, and redacts them from diagnostics. No GitHub secret or repository-stored credential is introduced.
- **D21 — existing provenance mechanism.** The ops-23 predecessor is verified through `authenticated_bootstrap_predecessors.verify_directory`, which checks the pinned archive and bundle bytes and the existing `deploy.verify_operations_provenance`. The successor bundle is built in-run and installed through the existing `candidate_upgrade` same-run path, which applies the digest-matched substitution for unpublished operations archives only. No new trust root and no change to production verifiers.
- **D22 — integration.** The gate runs in `development-candidate.yml` after the candidate rehearsal and before any image or payload publication.

Components:

- `tools/release/baseline_successor_gate.py` — binds the Core establishment line (`Established|Reconciled prospective baseline …`) and the Core successor receipt (`Recorded|Reconciled baseline= receipt= predecessor= successor= transition=`) to this run: installation identity, pinned predecessor, built successor digest, candidate manifest digest, release digest observed across both steps, and the transition digest. Refuses missing, mismatched, deferred, ambiguous, or malformed evidence. `verify` mode checks a report against the run ID, source SHA and candidate digest.
- `tools/release/baseline_successor_runners.py` — orders the real steps (build successor, open isolated fixture, establish, consume) and writes failure evidence to `baseline-successor-failure.json` with redaction. `real_dependencies()` is the only place that imports Docker, Keycloak or standalone-installer code.
- Workflow step: deletes any prior report, runs the gate, fails the job on refusal and writes the redacted refusal to the job summary, then verifies the report against the run's identities.

Remaining real-execution requirements (not yet satisfied):

1. **Ops-23 predecessor acquisition (implemented).** The workflow downloads `operations-bundle` and `operations-attestation` from the pinned run (`workflowRunId` of the ops-23 pin, the same layout `operations-release.yml` uses for its bootstrap predecessor) into `$RUNNER_TEMP/authenticated-ops-predecessor`. The bytes and provenance are checked by `verify_directory`, not trusted from the download. Remaining dependency: these artifacts must still be retained by GitHub (they were unexpired at the time of this change); an expired artifact makes the step fail closed. The job gains `actions: read` for this cross-run download.
2. **Active Development application policy.** The fixture refuses unless `.development-policy.json` and `.active-development-target.json` exist. Those files come from the production Development activation path (`fresh_cutover`/`recovery`), which the candidate-upgrade fixture does not run.
3. **Synthetic human subject.** `provision_human` is assumed to print the Keycloak subject as a UUID. That contract is unverified.
4. **Auth image.** The OIDC helper runs in the candidate AI-engine image, assumed to provide Python. Unverified.
5. **Operational execution.** The first real execution is the official GitHub Actions run, which the human must authorize separately.

Validation performed (fake-backed, unit or contract evidence only, not operational rehearsal evidence):

- `baseline_successor_gate` and `baseline_successor_runners` unit tests: 30 passing, covering binding, refusal, redaction, and the workflow ordering contract.
- Existing `test_release_workflows`, `test_development_candidate` and the rest of that suite: passing.
- Workflow YAML parses; the AC34 step precedes the publication step.


## AC34 scope clarification and feasibility outcome (ADR-093 D23–D28, 2026-12-22)

Authority: ADR-093 section "D23–D28". The previous AC34 wording ("authenticated introduction … and a demonstrated compatible successor are mandatory pre-publication gates") is kept unchanged; it is not reinterpreted in place.

**Four distinct stages (D26):**

1. Pre-publication Operations succession validation: AC34. Authenticated introduction of the ops-23 predecessor, authorized prospective baseline establishment, actual consumption by a compatible Operations successor, and applicability of the rehearsed application artifacts. Mandatory before publication.
2. Official artifact distribution and attestation: the Development candidate workflow's existing publish and attest operations, in their existing order.
3. Post-publication Development acquisition and activation: genuine authenticated acquisition and protected activation of the published, attested candidate. Mandatory before operational acceptance; tracked here, not waived (D24).
4. Final operational acceptance: separate gate; not claimed by passing stage 1.

**Unchanged guarantees (D25):** no new trust root; no candidate attestation substitution; D21 limited to the same-run provenance mechanism for unpublished Operations artifacts; production candidate verification, acquisition, authentication, authorization, protection and activation are unchanged.

**Feasibility outcome (D27): not feasible without a further decision.** `record_baseline_successor` requires V110 and V111 (deploy.py:1917) and an active Development selector for the exact release and candidate (deploy.py:1937, reader at deploy.py:585). The selector is written only by `activate_release` (deploy.py:2662) after a materialized, attested Development target (deploy.py:153). The only verified published Development candidate found (`v0.0.0-dev.50129347850`, source `0927a92`) predates V110 and V111. Therefore no supported configuration gives the isolated fixture a compatible application foundation before publication.

**Consequence for the runner.** `open_fixture` correctly refuses when `.development-policy.json` or `.active-development-target.json` is absent. It cannot be made to pass without fabricating the selector or substituting attestation, both prohibited. No change to production guards was made.

**Options requiring a human decision (not implemented):** (a) separately authorize publication of a V111 candidate, then rehearse AC34 against it before its activation, which requires a revised ordering decision; (b) revise the pre-publication scope to Operations succession alone with a separately approved fixture that does not consume the Development selector, which requires a production-guard decision; (c) keep AC34 open until a supported Development-selector path exists.

**Revised AC34 acceptance criteria (pending the option chosen):** the gate must still bind the observed successor receipt to the exact baseline, installation, predecessor, successor and applicable application identities; refuse `NO_BASELINE`, deferred recording, unresolved outcomes, missing receipts and mismatched identities; and fail closed. These criteria are not weakened by D23.

**Post-publication validation (mandatory, D24):** acquisition of the published attested Development candidate through the production path; protected activation; post-activation observation; operational acceptance gate.


## Exceptional V111 candidate publication (ADR-093 D29–D35, 2026-12-22)

Authority: ADR-093 section "D29–D35". Status before dispatch: authorized, not yet executed.

- **Bootstrap dependency demonstrated.** AC34 needs an authenticated application foundation with V110, V111 and an active Development selector. The selector is written only by `activate_release` (deploy.py:2662) after materialization and attestation (deploy.py:153). The published candidate `v0.0.0-dev.50129347850` (source `0927a92`) predates V110 and V111. The authoritative installation is at V109. The workflow publishes before attesting.
- **Exception (one-time).** One official Development candidate publication from `main` at `29ca3a27be3b39c256851dd16cfe13884ef3d25e`, containing AC33 and V110/V111, without the unmerged AC34 gate. Temporarily superseded requirement: the AC34 ordering in the Story's "mandatory pre-publication gates" wording. Restored after AC34 is demonstrated and the gate is merged.
- **Unchanged controls.** Artifact identity and provenance, attestation and verification, authentication, authorization, production guards, D21 scope.
- **Protected.** `devlog-cda8c6278d8748ec` and `devlog-0123456789abcdef` are not to be activated or modified.
- **AC34 status.** Open. Not demonstrated by the publication. Operational acceptance remains open.

**Exceptional publication attempt (D29–D35): failed before publication.** Run `50923453703` (attempt 1, `workflow_dispatch` on `main` at `29ca3a27`, predecessor `v0.4.0-rc.20`) passed authorization, fast validation, MCP tests, shared quality checks, and the build and image loads. It failed in "Rehearse exact candidate against the designated official predecessor" with `Candidate validation blocked: staged release inventory differs from the verified release` (`tools/standalone/deploy.py:2594`). Every publication, attestation, verification and discovery step was skipped. Nothing was published or attested. No retry was made; any new attempt needs separate authorization. Root cause not yet diagnosed: the target release directory already exists in the disposable rehearsal install with a different file set from the staged release.

**Diagnosis of run 50923453703 (2026-12-22).** Root cause established from code: `validate_candidate` passes the predecessor's own manifest digest as the source (`verify_source(..., manifest_sha)`, candidate_upgrade.py ~869). `prepare_fixture` then calls `install_predecessor_controls`, which retains `releases/<predecessor digest>` with only the manifest and deployment package, and `retain_source_release` installs the full source under the same digest. `install_release` (deploy.py:2594) refuses the differing directory. The production check is correct; the defect is in the rehearsal fixture assembly. Remediation: skip the control-only retention when the source is the predecessor (fix on branch `hd-il-13-rehearsal-inventory-fix`, targeted contract test). Not reproduced against real release bytes locally; the first confirmation is a future rehearsal run, which requires separate publication authorization.

## Exceptional V111 candidate publication — official attempt and authenticated candidate (2026-12-22)

Authority: ADR-093 D29–D35. Bootstrap publication only; AC34 and operational acceptance remain open.

- **Inputs of record.** PR #419 (merge `a7a8fa94460c3ab2e3f1ebacaca2a669aed20d50`, head `5cef1c97aaea360b1c40f4b9fa0ab4ab7e7a53e2`) corrects the rehearsal fixture predecessor double retention. Main contained AC33 (PR #418, `29ca3a27`), V110, V111, and not the unmerged AC34 gate step.
- **Official attempt.** Run `50931951219`, `workflow_dispatch` on `main`, attempt 1, source `a7a8fa94`, predecessor `v0.4.0-rc.20`, manifest `1526ce3f0713422bbb10fbb9e953a38cc5b3e493d9648460b7786fcdbfe20998`. Conclusion: success. Only one attempt was made.
- **Prior failed attempt (preserved).** Run `50923453703` on `29ca3a27` failed at the rehearsal with `staged release inventory differs from the verified release`. No publication occurred. PR #419 corrects that cause; its effect is demonstrated by the rehearsal step of run `50931951219`, which succeeded.
- **Rehearsal.** "Rehearse exact candidate against the designated official predecessor" succeeded. Subsequent publish, attest, verify, and discovery steps executed.
- **Candidate identities (verified).** Candidate manifest `sha256:eb71785d6c1a2d1c3eedc205d88f657c58185a88d84c0f1d1a4b89b084a7df9a`, channel DEVELOPMENT, version `v0.0.0-dev.50931951219`. Payload `sha256:a32c5fd21b506ff498dec3811f3362643efaee574df2e9878ef7c94e162806e9`. Release manifest `sha256:3d164c5944fc9a947ca7dcb66c7bf955437a0aca50d6c06c99e6f9bde6076c8e`. OCI envelope of the manifest package `sha256:9b6faac024d891c55ea6b7d986622078ce18d701239fe2082f38ae5171a9e4d8`. Source and workflow `a7a8fa94460c3ab2e3f1ebacaca2a669aed20d50`.
- **Artifact digests (candidate manifest).** core `sha256:a4e4d6e1881787c829ed2799666a7123f584dd9235be5c2c251697cbc5731ccd`; ai-engine `sha256:648810356375ff2b529823402407666c00fe6b2d9a584ecc080e040c8c526374`; frontend `sha256:9c5b9ab75af15add2d6e451ba9720bdf285918aa278676730ef5d502c2ab266e`; mcp `sha256:6cf92f8251d115a913be3d496fbfdd4e12f6cce7941a358be28736fdc0eae318`; standalone `sha256:d8d57321899c18545cf8a577c7f4cb901442905e3bc1fc84288e423251ec7965`; deploymentManager `sha256:30b2bd94d5e34c0a676a50a495bd3ace093360d8c0e12da294692292326ef8da`; compatibilityReport `sha256:4b36ac174fcd55b9e8175a04d397cdff10cc57524608569e7db37aec57b5fa75`.
- **Verification.** `development_candidate.py verify-public-destinations` returned `PUBLIC_DESTINATIONS_VERIFIED`. The candidate was acquired by its published identity through `acquire_candidate` (OCI resolve, pull, and the default `verify_attestation` path) into a temporary store, and `verify_candidate` confirmed `sha256:eb71785d…`. Acquisition is therefore by the production path. Activation was not performed.
- **Log line not used as identity.** The Fast Validation step printed `Candidate identity: 159885d2…`. That is not the published candidate identity and was not used.
- **Remaining for AC34.** Activation on a new synthetic isolated installation through the protected Development path, using the candidate identity above; the isolated fixture to consume `sha256:eb71785d…`; then the AC34 rehearsal assertions. Not executed in this checkpoint. AC34 remains open; operational acceptance remains open.

## Isolated activation feasibility — blocker (2026-12-22, new budget)

- **Registry access confirmed.** The Core image of the authenticated candidate pulled by digest (`ghcr.io/hopeful117/devlog-ai-development-core@sha256:a4e4d6e1…`). The candidate is therefore runnable without local OCI import.
- **Activation requirement.** Production Development activation requires a selected Operations manager that declares this exact candidate as DEVELOPMENT: `require_selected_operations` (deploy.py, target `declares_application_target`, channel DEVELOPMENT, candidate digest). The workflow that published the candidate does not publish an Operations release, and the selected ops-23 predecessor declares no such target.
- **Same-run Operations.** An Operations bundle that declares the candidate can be built in-run, but its installation provenance is accepted only through the D21 same-run mechanism, which is scoped to the rehearsal harness. Using it to activate the candidate would extend D21, which the decisions do not authorize. A published Operations release for the candidate would need separate publication authorization.
- **Ordering loop.** Continuity recording in `install_operations` depends on the Development target that the declaring Operations establishes (`establishes_active_target`, deploy.py ~2045–2058). Activation depends on the declaring Operations being selected. Whether the baseline and successor can be ordered without that loop was not established within this budget.

**Status:** activation not executed. No installation was created, modified or activated. AC34 remains open. Operational acceptance remains open.


## AC34 activation ordering dependency — targeted findings (ADR-093 D36–D40, 2026-12-22)

Outcome: **ARCHITECTURAL DECISION REQUIRED.** Details, source locations and the three options are recorded in ADR-093 section "D36–D40". Summary:

- An incoming Operations manager that does not declare the active Development target installs and selects without successor recording (`install_operations`, deploy.py ~2045–2090; `record_baseline_successor` only when `continuity_record` is set, ~2101).
- Development activation requires the selected manager to declare the exact candidate (`require_selected_operations`, `materialize_development_target`).
- Consequently the manager selected at activation and at baseline establishment is the declaring manager, not ops-23. The AC34 predecessor introduction requirement names ops-23. The gate's predecessor check would refuse, so the revised scenario is not AC34-compliant without a requirement decision.
- A declaring Operations publication would itself require another bootstrap exception.

Status: AC34 open. Operational acceptance open. No publication, activation, fixture or production change.


## AC34 compatible bootstrap amendment — D41–D47 (ADR-093, 2026-12-22)

- **D41:** the historical requirement that ops-23 itself establishes the prospective baseline is superseded by option A. It conflicted with the supported activation ordering (`require_selected_operations` requires the selected manager to declare the exact V111 candidate; ops-23 does not). Recorded in ADR-093 "D41–D47".
- **D42:** baseline establishment is authorized under the selected compatible authenticated Operations manager.
- **D43:** ops-23 lineage remains mandatory. Operations artifact lineage and baseline successor continuity are reported separately.
- **D44:** a distinct compatible Operations successor must consume the baseline through actual Core successor recording. A manager cannot be its own successor.
- **D45:** production guards, D21 and trust roots are unchanged.
- **D46:** one exceptional Operations publication is authorized solely to establish the compatible bootstrap manager, subject to the conditions listed in ADR-093.
- **D47:** AC34 remains open until every mandatory revised assertion is executed and evidenced. Operational acceptance remains open.

Status: AC34 open. Operational acceptance open.

## AC34 blocker B1 — stop (2026-12-22)

- AC34 is stopped at protected Development activation of the published V111 candidate.
- Rehearsal run 50958834150 refused with `one-time transition requires a reconciled Stable source`.
  `transition_source` admits that transition only for V109 from a reconciled pre-fence failure.
- The guard was not weakened and no V109 journal was fabricated.
- Full record: ADR-093 "AC34 blocker B1".
- Status: AC34 open and blocked. Operational acceptance open. No publication, activation or production change.

## AC34 D75–D80 execution outcome — contract conflict (2026-12-22)

- The authenticated V111 candidate names predecessor `2c935a…` (Stable rc.23). Its embedded release
  manifest's only `upgradeCompatibility` pair names `1526ce…` (rc.20).
- `deploy.py` requires both to equal the active release, so the V111 update is unreachable from any single
  installation. The one-time transition admits only V109.
- No runner change, policy, or dispatch was made. Stages A–E are not executed.
- Outcome: ARCHITECTURAL DECISION REQUIRED (which predecessor the V111 candidate supports). Full record:
  ADR-093, "D75–D80 execution outcome". Operational acceptance and AC34 acceptance remain open.

## Correction to the D75–D80 contract-conflict record (2026-12-22)

- The contract conflict recorded in the previous section is withdrawn. It was a misreading: the rc.23
  predecessor belongs to the V109 candidate (`67b83597…`), not to V111 (`eb71785d…`).
- The V111 candidate declares predecessor `sha256:1526ce3f…` (Stable `v0.4.0-rc.20`), which matches its
  release pair and compatibility report. No publication defect exists; no corrective PR is needed.
- The genuine V111 predecessor is rc.20. Its fixture feasibility and any execution require a separate decision.
- Full record: ADR-093, "Correction to D75–D80".

## AC34 rc.20 rehearsal runs (2026-12-22)

- Run `50966392633` on `b95736de`: refused on a partial rc.20 release directory. Fixed in `d07da990`.
- Run `50966962561` on `d07da990`: refused at protected activation, because the D69 policy was not created.
  Fixed locally (not pushed). Full record: ADR-093, "rc.20 rehearsal".
- Status: AC34 open. No activation, migration, baseline or successor assertion has executed. Operational acceptance open.

## AC34 suspension and attestation diagnosis — D88–D94 (2026-12-22)

- **Suspended:** all AC34 rehearsal dispatches (D88). The epic is not suspended.
- **Reconciled:** the D81 inconsistency was not confirmed; no corrective PR exists; no replacement artifact was published.
  The change of predecessor from rc.23 to rc.20 is NOT ESTABLISHED as a formal decision (D82 was not formally replaced).
- **Attestation (read-only):** the manifest and all five OCI subjects verify with the exact flags (exit 0).
  Five file artifacts return HTTP 404 but are not checked by the verifier. The protected-process failure is unexplained
  because `gh`'s stderr is discarded. Full record: ADR-093, "D88–D94".
- **Next (proposed):** one diagnostic-only step that reproduces the verifier's `gh` command inside the job with bounded,
  masked stderr. Needs separate approval. No dispatch.
- AC34 and operational acceptance remain open.


### D95–D102: ratification, reconciliation and one diagnostic execution

- **Ratified (D95):** rc.20 (`1526ce3f…`) is the legitimate predecessor of the existing V111 candidate `eb71785d…`,
  for that exact candidate only. Earlier NOT ESTABLISHED status is superseded for this candidate only.
- **Reconciled (D96):** D81–D87 were based on an erroneous V109→V111 predecessor attribution. No corrective
  distribution PR was implemented, and none is required.
- **Preserved (D97):** V111 candidate and ops-24 manager are retained. No replacement publication.
- **Diagnostic (D98–D101):** one diagnostic-only mode of `ac34-rehearsal.yml` (`mode=attestation-diagnostic`). It reuses
  the bundled ops-24 `development_candidate.py` `verify_attestation` for the five production subjects, in two
  environment contexts, with sanitized stderr ≤ 220 characters. Read-only. One dispatch authorized.
- **Not performed:** full rehearsal, `development-update`, activation, migration, baseline, successor, publication,
  merge, and any corrective implementation.
- **AC34 remains suspended (D102).** Operational acceptance remains open.
- **D101 result (run `50992149334`, head `632aaddb`):** all five production attestation subjects verified in both contexts
  with the bundled ops-24 verifier. Classification: DIAGNOSTIC PASSED — ORIGINAL FAILURE UNRESOLVED. The protected in-process
  call and the stderr of the failed `gh` invocation remain unobserved. AC34 remains suspended.

### D103–D110: instrumented rehearsal

- D101 accepted as evidence for the tested contexts only (D103).
- A transparent `gh` observer (`tools/release/gh_observer.py`) is limited to the protected-update process; the
  authenticated ops-24 bytes and production verification are unchanged (D104–D107).
- One instrumented dispatch (D108); continue on genuine success (D109); stop on failure (D110).
- Source-level finding before dispatch: `GH_TOKEN` is read inside the cleared fixture environment, so `294a7adb` never
  forwarded it. Earlier "token absence ruled out" statements were wrong. Not corrected in this campaign.
- **D108 result (run `51070192245`, head `90ef4186`):** ROOT CAUSE ESTABLISHED. The protected update's `gh` exited 4 with
  no `GH_TOKEN`: the rehearsal runner reads the token inside the cleared fixture environment. Correction proposed, not
  implemented. V111 activation, baseline and successor not executed. AC34 and operational acceptance remain open.
- **Approved correction:** the runner now captures the job token before the fixture environment is cleared (regression
  test added). One further instrumented rehearsal authorized; stop on failure.
- **Run `51071143806` (head `f588e740`):** token correction confirmed (five attestations pass in-process). Refused by the
  selected-operations guard because the runner runs a separate copy of ops-24. Stopped; correction proposed only.
- **Remaining-path check:** runner runs the installed ops-24 manager and uses the existing fixture identity. Baseline
  establishment needs a released fresh-cutover runtime the fixture does not create; successor continuity needs an
  attestation bundle an unpublished successor does not have. Both await a human decision.
- **Run `51072401638` (head `04ec456e`):** V111 activation succeeded (migrations 109–111, five healthy services, backup).
  Refused at synthetic-human provisioning; cause not established. Baseline and successor not executed.
- **Read-only study:** the V111 candidate (predecessor rc.20, V106) has no supported path to the released runtime the
  baseline requires; the successor needs an attested bundle; the Keycloak failure is a runner credential defect.
  Human decision needed on a new candidate lineage and successor attestation. AC34 remains open.

### V109 lineage feasibility (human approval: "Approve both", recorded 2026-12-22)

**Approved:** V109 as the predecessor of the new lineage (P1) and a non-publishing feasibility rehearsal in a disposable
fixture. **Not approved:** a successor attestation ruling (P2), any publication (P3), the publication-gate question (P4).

**Step 1, reach a genuine V109 runtime from published artifacts only: YES.** Run `51079814964` (head `3ab37742`,
mode `v109-lineage`): rc.19 install, ops-8, update to rc.22 and rc.23, ops-9/10/11/13/14/15, a `fresh-cutover run`
refused before the source fence (`FAILED_PRE_BOUNDARY` at `MAINTENANCE_LOCKED`), `reconcile-pre-fence`, then the one-time
`development-update` to V109 (active release `b0a580e6…`). The failure was induced by creating a file at the backup path
while the authorization prompt was open; no journal, selector or record was written by the harness. The run shows the
command succeeding and the active release; service health and migration rows were not probed separately.

Earlier dispatches failed on harness errors, each a refusal by an unchanged product guard: `51075765909` (fixture not
seeded before update), `51076497528` (restarting a source service broke the continuous-runtime proof), `51078185495`
(ops-14 has no one-time transition; ops-15 is the first that does). Four of four dispatches used.

**Step 2, complete a fresh cutover and keep a released runtime: NOT RUN.** Source reading: it needs `fresh-cutover run`,
`authorize-cutover` and `release-target`; target validation requires two projects with different access, project history,
a usable stored AI credential and a browser login by that user.

**Step 3, activate an unpublished candidate from the released runtime: NO (source reading).** `development-update`
verifies the candidate's GitHub attestation; D25 forbids a substitute.

**Step 4, establish the baseline at V109: NOT RUNNABLE (source reading).** V109's Core has no baseline command; it needs
V110 or later.

AC34 and operational acceptance remain open. No publication, no merge.

### V109 lineage, step 2: fresh cutover (human approval: "Yes, run step 2", 2026-12-22)

**Answer: NO with any published Operations version. A product defect stops `fresh-cutover run` at
`TARGET_RECONSTRUCTED`.**

`recovery.py` `reconstruct_fresh_cluster` writes `recovery-reports/fresh-cluster-reconstruction.json` without
`isolatedComposeProject`; `fresh_cutover.py` `reconstruct` reads that key and raises `KeyError`. Observed with ops-15
(run `51090189862`, head of the implementation branch). Source check: the writer also omits the key in ops-23, ops-24 and
`main`. The local-candidate fixture (`tools/operations/local_candidate.py`) writes the report itself, including the key,
and the cutover tests replace the reconstruction step, so neither exercises the real writer.

Reached before the failure: identity already converged, roles hardened, synthetic user and two projects seeded,
preparation authorized, source fenced, encrypted backup created and verified. Not reached, therefore unproven: target
validation (including the scripted browser login), `authorize-cutover`, `release-target`, released runtime.

Dispatches: `51083137810` (first observation), `51086872725` (a separate reconstruction diagnostic that did not
reproduce the failure; discarded), `51090189862` (observer on the real command; location established). Three of four
used; the last was not spent because no harness change can pass this point.

Consequence for the proposed lineage: it needs a corrected Operations bundle before the cutover, which is a publication
(P3, not approved). No product code was changed. AC34 and operational acceptance remain open.

### Correction of the reconstruction report (human approval: "Fix it, with test", 2026-12-22)

`reconstruct_fresh_cluster` now records `isolatedComposeProject`, the project of the restore it belongs to. The
cutover's comparison is unchanged and is not relaxed. `ReconstructionReportContractTest` connects the real writer to the
real `OperatorActions.reconstruct`, with only Docker, SQL and volume observations replaced: it failed with the
observed `KeyError` before the correction, checks the evidence against the journal's `TARGET_RECONSTRUCTED` rules, and
checks that a report from another target project is refused.

Unit-level evidence only. Published Operations bundles still contain the defect, and no real cutover has passed this
stage. Target validation, `authorize-cutover` and `release-target` remain unproven. Nothing published or merged.

### V109 lineage, later cutover stages (human approval: "Push and dispatch", 2026-12-22)

Run `51097750431` (head `9b0055ca`). **Feasibility only, not AC34 evidence:** `fresh-cutover run` used published ops-15
plus the corrected, unpublished `recovery.py` held in memory; the harness accepts that file only when it equals the
installed one plus the `isolatedComposeProject` field.

- `fresh-cutover run`: **PASS.** Reconstruction and target validation completed, including the synthetic user's login
  through the product's relay and the Core access and denial check.
- `authorize-cutover` (published ops-15): **PASS.**
- `release-target` (published ops-15): **refused**, "operational host port 18083 is not available", before the write
  boundary. The harness called it about 1.4 seconds after the cutover run ended. The product's port check was
  reproduced locally refusing a port whose login callback had just closed and accepting it after 64 seconds (TIME_WAIT). The
  runner's sockets were not inspected, so this is the established mechanism and the probable cause of that refusal.
- Released runtime: **not reached, unproven.**

The harness now waits for the two ports before `release-target`; this has not been run. All four approved dispatches are
used. An operator who releases within about a minute of the login would meet the same refusal; it is retryable.
AC34 and operational acceptance remain open. Nothing published or merged.

### V109 lineage, released runtime reached (human approval: "Push and dispatch", one further run, 2026-12-22)

Run `51102014453` (head `2917138a`): **success, every stage.** After waiting for the login ports, `release-target`
(published ops-15) ended the cutover `SUCCEEDED`. The released binding was read back with its volume identities verified:
release `b0a580e6…` (V109), five services running and healthy.

**Step 2 answer: YES with the report correction, NO with published Operations alone.** This remains a feasibility
result, not AC34 evidence: `fresh-cutover run` used the unpublished `recovery.py`, held in memory. It supports, without
proving, that the earlier `release-target` refusal was the port timing: the wait was the only harness change between runs.

Still open: a corrected Operations bundle and a candidate at V110 or later that names V109 as its predecessor (both
publications, P3), the successor attestation ruling (P2) and the publication gate (P4). Activating such a candidate
from the released runtime, the baseline and the successor have not been exercised. AC34 and operational acceptance
remain open. Nothing published or merged.

### Publication rulings and candidate dispatch (human approval: "Accept and run once", 2026-12-22)

1. **AC34 wording.** "Before artifact publication" means before a Stable release or a permanent Operations release.
   Development candidates and `development_only` Operations run artifacts do not count. This settles P2: the successor may
   be attested by a `development_only` run before the baseline rehearsal.
2. **Publication gate (P4).** One candidate, built from `main` at `f999cb29` with V109 as its predecessor, is published
   without a baseline gate. This is an exception for that candidate only, not a precedent.

The later proof is unchanged: baseline establishment and succession must pass a disposable rehearsal using published
artifacts only. ops-25, ops-26, their pins and that rehearsal each still need approval. No Stable release is authorized.

**Prerequisite merged** (human approval: "Merge it once CI passes"): Hopeful117/devlog-ai#423, merge commit `f999cb29`,
carries the reconstruction report correction and lets the prepublication gate exercise every application a predecessor
declares. **Preserved** (human approval: "Yes, save them"): verified local copies of ops-13 to ops-24.

One dispatch of `development-candidate.yml` was authorized: run `51113858798`.

**Result: published.** Run `51113858798` succeeded, including its V109 upgrade rehearsal on synthetic data.

- Candidate manifest `e5de5f7c7d49088ae59fd33632b5a3d916381da51b5c329e6ba4c2a1f1e6657e`
- Release manifest `b1fdf0b1318e3b0d9bee51c1a9675a1ae979fe4146cb44ce1cd00a6581730daa`
- Version `v0.0.0-dev.51113858798`, source `f999cb29`, predecessor release `b0a580e6…` (V109)

It was downloaded separately and passed the product's candidate and attestation verification. Its rehearsal upgraded an
ordinary installation, not a runtime released by a cutover. That case, the baseline and the successor remain unproven.
The authorized dispatch is used. AC34 and operational acceptance remain open.

### ops-25 attested (human approval: "Yes, run once", 2026-12-22)

Run `51119450445` on `main` at `f999cb29`: **success**, `development_only`, no tag or GitHub Release.

- Manifest `45da47a3d422b856b98104ef206fc7830642e391ba9420dd89de83e831eff59a`
- Archive `3a455b427218b3c00c40e39f9d6b4a2b624788eaf98c28bebb99a065b55f7b4a`
- Attestation bundle `c0a529ff2c4d46b4a40ea77a8afb9e0ba061a5040f8dc395fceb545649949ddc`

It names ops-23, declares V109 and the candidate from run `51113858798`, and contains the reconstruction report correction.
The prepublication gate passed. The downloaded archive passed the product's provenance check. The run artifacts expire on
2027-01-05 at 17:12 UTC; a verified local copy is kept. No cutover has been run with it. Its pin, ops-26 and the
disposable rehearsal still need approval. AC34 and operational acceptance remain open.

### ops-25 pinned; rehearsal order changed (human approval: "Approve new order", 2026-12-22)

Hopeful117/devlog-ai#424 pins ops-25 on `main` (merge commit `8cda11c3`; human approval: "Merge once CI passes").

ops-25 is rehearsed **before** ops-26 is published: chain ops-15 to ops-25, cutover, update to the candidate from run
`51113858798`, baseline establishment. ops-26 is published only if that passes, then the full rehearsal runs with ops-26.
Creating `.development-policy.json` with scope `DISPOSABLE` is approved on the disposable fixture only. Pushes, CI
dispatches and ops-26 still need separate approval. AC34 and operational acceptance remain open.

**Finding: `DISPOSABLE` cannot be used for this step.** `deploy.released_transition` accepts the first update of a released
target only with scope `PERMANENT_PERSONAL` and refuses `DISPOSABLE` ("no designated released personal destination").
Both cases were executed against the real function. The rehearsal code therefore writes `PERMANENT_PERSONAL` on its
disposable fixture. The guard is unchanged.

**Approved** (human approval: "Approve, run once", 2026-12-22): scope `PERMANENT_PERSONAL` on the disposable CI fixture only,
the push of this branch, and one dispatch of the ops-25 rehearsal without publication.

### ops-25 rehearsal result: failed at cutover authorization (2026-12-22)

Run `51125175896` at `2521ebb0`: **failure**. The single approved dispatch is used. Passed, with published artifacts only:
rc.19 to V109, ops-16 to ops-23 and ops-25 with every transition recorded, and `fresh-cutover run` under ops-25. That
proves the reconstruction report correction. `authorize-cutover` was then refused: "target preparation has no valid
installation-owned subnet". The write boundary was not reached.

**Cause: a product regression, present since ops-16.** Commit `65222f80` made the fresh handoff read a subnet from
`.target-preparation.json`. Only `bootstrap.sh` writes that file; a fresh cutover creates its target through a recovery
restore, which does not. The unit fixture wrote the file by hand, which hid the defect. No pinned manager from ops-16 to
ops-25 can complete a fresh cutover. ops-15 predates the check, which is why run `51102014453` passed this step.

Reproduced locally: without the hand-written file, 3 of the 5 `FreshHandoffTest` tests fail with this message. In a scratch
copy, removing the subnet comparison from the two fresh-handoff calls makes all 5 pass; the exact network identity,
internal topology and ownership checks remain, as in ops-15. No product code is changed by this record.

ops-25 stays attested but cannot serve as the cutover manager. A corrected version must take ops-26, and the baseline
successor becomes ops-27. The Development designation, candidate update, continuity check and baseline were not reached.
AC34 and operational acceptance remain open.

**Fix merged; rehearsal of the remaining stages** (human approvals: "Merge it once CI passes" and "Approve, run once",
2026-12-22): Hopeful117/devlog-ai#425, merge commit `a3ab3cde`, corrects the refusal on `main`. The next dispatch loads that
merged fix in memory for cutover authorization and release only; the installed ops-25 files stay as published, and both
versions of the code are checked by digest. A pass is feasibility evidence for the later stages, not AC34 evidence: the full
rehearsal with published versions still follows. ops-26 is not authorized.

### Rehearsal of the later stages: failed at the candidate update (2026-12-22)

Run `51136410769` at `ff95aa80`: **failure**. The single approved dispatch is used. New passes, with the merged handoff fix in
memory: `authorize-cutover`, `release-target` (cutover `SUCCEEDED`, five healthy services on V109) and the
`PERMANENT_PERSONAL` designation on the disposable fixture. `development-update` was then refused: "Development recovery
directory permissions are unsafe".

**Cause: a second product defect, in the restore.** Backups list files, not directories. `recovery.py` recreates folders with
`mkdir(mode=0o700, parents=True)`, but Python applies that mode only to the last folder; parents get the process default.
`development-candidates/` therefore comes back readable by others, and `retain_development_candidate` rightly refuses it.
The refusal happened while staging the candidate, after the backup and before activation and migration. The product's
pre-migration path then restarts V109; no restoration failure was reported. The same restore code is in ops-15 to ops-25 and on `main`, so any update to a Development candidate on a restored
target that holds an earlier candidate is affected.

The correction belongs in the restore (create every parent folder as `0700`); the permission check must stay. Continuity and
baseline were not reached. AC34 and operational acceptance remain open.

**Restore fix merged; second rehearsal of the later stages** (human approvals: "Merge once CI passes" and "Approve, run
once", 2026-12-22): Hopeful117/devlog-ai#426, merge commit `e646acfd`, makes the restore create every folder as `0700`. The next
dispatch loads both merged fixes in memory: the restore fix for the cutover, the handoff fix for authorization and
release. Installed ops-25 files stay as published, and all versions are checked by digest. A pass remains feasibility
evidence only. ops-26 is not authorized.

### Second rehearsal of the later stages: failed at the baseline (2026-12-22)

Run `51147514401` at `de0f5c63`: **failure**. The single approved dispatch is used. New passes, with both merged fixes in memory:
the update of the released target from V109 to the candidate from run `51113858798` (migrations 109, 110 and 111 applied) and
the selected manager's own continuity check over all 9 Operations transitions. `prospective-baseline establish` was then
refused before any login or confirmation: "released application selection differs from its runtime binding".

**Cause: a contradiction in the product.** The runtime binding written at the cutover names the release that was released
(V109) and updates do not change it. `_personal_owner_released_source` requires the active release to equal it. The baseline
also needs Core V110 or later, so the active release must have been updated. On this route both can never hold. The same rule
blocks fresh operator enrollment and revocation after any update.

`deploy._observe` already applies the intended rule: a completed update record proves the active release, and the binding
does so only when no update was recorded. The baseline's next step, `active_development_target`, checks that record against
the retained candidate as well. Reproduced locally; applying the same rule accepts the completed update and still refuses a
changed selector without a record, a record naming another release, and an unfinished update.

**Related, by reading only:** on a released target, `_personal_owner_human` and the enrollment health wait look up containers
by installation identity instead of the released Compose project, so operator enrollment is expected to refuse. The baseline
does not use them. No product code is changed by this record. AC34 and operational acceptance remain open.

### Baseline fix merged, order changed, and ops-26 published (2026-12-22)

**Fix merged** (human approval: "Merge once CI passes"): Hopeful117/devlog-ai#427, merge commit `f2bf7b3a`. A completed update
record now proves the active release for the baseline and for enrollment, and enrollment finds containers by the released
Compose project. Checked by tests only; neither has run on a real released installation.

**This fix cannot be rehearsed in memory.** The baseline command identifies its own process by its exact command line, which
must be the selected, published manager. Imitating that would defeat a security check. A published version is needed first.

**Order changed** (human approval: "Approve, publish once"): ops-26 is published before the baseline is proven. It replaces
the earlier order, where ops-26 was the baseline's successor and came after the proof. ops-26 now performs the cutover and
establishes the baseline. The distinct successor that consumes it becomes ops-27, which is not authorized.

**Published once, development only:** run `51159313453` from `main` at `f2bf7b3a`, **success**. No GitHub Release and no tag.

- Manifest `bc19262a5366b800ca53c788df471cc33528e7641d71611b7fea96a39b9b01e0`
- Archive `3b5d404bd4a0a150398e1873a7cb4e729ee0136c1b608a9901b22944f5f8abfd`
- Attestation bundle `4736fff7caa9a06d5547d3b1e8cedf56df1e86595d753965603f001db0c86644`
- Operations predecessor ops-25; application targets V109 and the candidate from run `51113858798`

The downloaded archive passed the product's provenance check and is byte-identical to a separate local build. A tampered copy
was refused. The prepublication gate passed from ops-25 with each target active. The run files expire 2027-01-05 20:17 UTC.

This proves the published bytes, not the lifecycle: no installation has used ops-26. The baseline and its succession remain
unproven. AC34 and operational acceptance remain open.

### ops-26 cannot establish the baseline: found before the rehearsal (2026-12-22)

One rehearsal with ops-26 was approved ("Approve, run once"). **It was not dispatched**: a local check showed that it could
not pass. Nothing was committed or pushed for it.

**Cause.** `_baseline_configuration_observation` refuses any container variable with a configuration prefix (`KC_`, `DEVLOG_`
and others) that is not in its list. The list holds only what Compose sets, but Docker also reports what the image sets. The
pinned Keycloak image always sets `KC_RUN_IN_CONTAINER`. The check runs before the first login, so every published version
with the baseline command, ops-26 included, refuses on every installation. The same check is used for baseline succession and
for the selected-manager tip. Existing tests used invented container variables without the image's own.

**Evidence:** the published ops-26 code, run against created but never started containers of the pinned Keycloak and
PostgreSQL images, refused Keycloak only. The three application images available locally were accepted; they are not proven
to be the candidate's.

**Fix merged** (human approval: "Merge once CI passes"): Hopeful117/devlog-ai#428, merge commit `69735b5c`. The variable is accepted for Keycloak only, recorded with the image as its source, and bound by
the same keyed digest. Unknown variables are still refused.

ops-26 stays published. It can still be used for the cutover and as a predecessor, but another version must establish the
baseline and a further one must consume it. Neither is authorized. AC34 and operational acceptance remain open.

### ops-27 published (2026-12-22)

**Approval:** "Approve, publish once". ops-27 follows ops-25 directly; ops-26 stays published and unused. ops-27 takes over the
cutover and the baseline, and ops-28 (not authorized) is the distinct successor that consumes it.

**Published once, development only:** run `51166681836` from `main` at `69735b5c`, **success**. No GitHub Release and no tag.

- Manifest `2eea36dd7424b58489afb8ce32fe69d91812728f73719ea1858b8d747a958e86`
- Archive `b7b8d32a073312c3bf9f8a03f51c2539cd1a862d08bd745d44b91687883d8f22`
- Attestation bundle `e07cab8124e8cab9fcd8c7ced33393414770b30e8cbda4d4e4c546b330b2ecc3`
- Operations predecessor ops-25; application targets V109 and the candidate from run `51113858798`

Before publication, the locally built bundle's own configuration check accepted all five services, using the candidate's exact
image configurations (read from the registry by digest) and its Compose file; no container was run. An unknown setting was
still refused. The downloaded archive passed the product's provenance check, is byte-identical to that build, and a tampered
copy was refused. The prepublication gate passed from ops-25 with each target active. Files expire 2027-01-05 20:52 UTC.

No installation has used ops-27. The baseline's logins, backup and Core steps remain unproven on this route. AC34 and
operational acceptance remain open.

### Rehearsal with ops-27 only (2026-12-22)

**Approval:** "Approve, run once" for one non-publishing dispatch, on the same throwaway installation and with the
`PERMANENT_PERSONAL` designation there only. The in-memory fixes are removed: the cutover, its authorization and the release
run the published ops-27 files. If the baseline fails, a diagnostic reports the recorded steps, Core's read-only state and the
service states. Checked locally first: the scripted login against the pinned Keycloak image returns an ID token with every
claim Core requires. A pass is evidence for review, not acceptance.

### ops-27 rehearsal: refused at its own installation (2026-12-22)

Run `51169903105` at `870116c5`: **failure**. The single approved dispatch is used. Everything up to ops-25 passed, including
the expected failed cutover, its reconciliation and the V109 transition. ops-25 then refused to install ops-27: "Core migration
state is unavailable before succession". The cutover and the baseline were not reached. Nothing was published.

**Cause.** ops-25 is the first version that asks the database about a baseline when it installs a successor. On a source whose
failed cutover was reconciled before fencing, the maintenance guard refuses every Compose `exec`, so the query fails. ops-23
does not ask, which is why ops-25 itself installed. Reproduced with the published guard. The query cannot matter there: only a
released installation can hold a baseline. The prepublication gate did not cover this state, and earlier rehearsals had no
version after ops-25.

**Consequence:** ops-25 cannot be followed by any version on this route, because the refusing code is the installed ops-25.
ops-26 and ops-27, which name only ops-25 as Operations predecessor, are therefore unusable here. The next version must name
ops-23.

**Related defect, found by reading and tested:** on a released installation at V111 without a baseline, any later Operations
version is refused as well ("the recorded application identity is unavailable or malformed"). If the baseline failed after a
real update, no corrected manager could be installed.

**Fix, merged to `main` as `82c59ba8` (pull request 429), published in ops-28:** an installation that is not released, or that has no recorded baseline, has nothing to continue,
so succession returns without a Core call. An unresolved failed cutover is still deferred, and an installation with a baseline
is checked as before. No guard is relaxed.

**Local check with the published installers** on a synthetic source holding a reconciled pre-fence failure (signature check,
active-target lookup and Docker snapshot simulated): ops-23 installs ops-25; ops-25 refuses ops-27 with the error above; ops-23
installs a trial ops-28 containing the fix, whose own succession step then returns without a refusal. This does not replace the
CI rehearsal. AC34 and operational acceptance remain open.

### ops-28 published (2026-12-22)

**Approval:** "Approve, publish once". ops-28 follows ops-23 directly; ops-25, ops-26 and ops-27 stay published and are not used
on this route. ops-28 takes over the cutover and the baseline, and ops-29 (not authorized) is the distinct successor that
consumes it.

**Published once, development only:** run `51181108867` from `main` at `82c59ba8`, **success**. No GitHub Release and no tag.

- Manifest `d5fb061cb7e4e2db4c16340103aaa449b3bc7a3d736d945cf93c01885e42a083`
- Archive `b2d9f6d7ed23d995fbb5a2f2b6eb0acdc542fe3ac09b4765d5870dcb5731181e`
- Attestation bundle `87553902598ec3d5e2659c04ae4df523b4688ab697ba8af38d9c5b69916e4878`
- Operations predecessor ops-23; application targets V109 and the candidate from run `51113858798`

The downloaded archive passed the product's provenance check, is byte-identical to the build checked locally beforehand, and a
tampered copy was refused. Apart from the manifest, only `deploy.py` differs from ops-27. The prepublication gate passed from
ops-23 with V109 active, and ops-23 installed this build in the simulated failed-cutover check above. Files expire 2027-01-05
22:02 UTC.

No installation has used ops-28. The baseline's logins, backup and Core steps remain unproven on this route. AC34 and
operational acceptance remain open.

### ops-28 rehearsal: baseline command completed, read-back refused (2026-12-22)

**Approval:** "Approve, run once". Run `51183562436` at `36b2eb46`: **failure**, at the last check. The single dispatch is used.
Nothing was published.

**Passed for the first time with published versions only, nothing replaced:** ops-23 installed ops-28 after the reconciled failed
cutover; the fresh cutover, its authorization and release; the candidate update (migrations 109, 110, 111); operations
continuity over nine recorded transitions.

**Baseline.** ops-28's `prospective-baseline establish` exited 0. In that code this follows only Core's successful `apply`, or a
reconciliation, which is impossible here (see below). The rehearsal's independent read-back, `prospective-baseline reconcile`,
was then refused, so the baseline is **inferred from the exit code, not confirmed by Core's receipt**. It is not claimed as proven.

**Cause of the refusal.** `compose.sh` requires at least four arguments for `personal-installation-baseline`, but the manager's
`reconcile` call has three, because the wrapper adds the installation identity itself. Every `reconcile` is refused before Core,
since the command was introduced. It is also the recovery path after a lost Core response, so establishment on ops-28 fails
closed there. No state is changed by the refusal. Succession does not use this call.

**Fix, merged to `main` as `9e587406` with the ops-28 pin (pull request 430), published in ops-29:** accept three arguments. Core still requires each mode's exact count, and the manager-only
guard is unchanged. A new test runs all six modes through the wrapper against Core's counts; only `reconcile` failed before.

**Consequence:** ops-28 can still establish the baseline and record a successor. ops-29 can carry the fix, read the baseline back
and consume it. AC34 and operational acceptance remain open.

### ops-29 published (2026-12-23)

**Approval:** "Approve, publish once". ops-29 is the distinct compatible successor of ops-28: ops-28 establishes the baseline and
ops-29 consumes it.

**Published once, development only:** run `51194419454` from `main` at `9e587406`, **success**. No GitHub Release and no tag.

- Manifest `0607632700a4a22712aa6e112e5ac4cf9f37bd2197284caa46bb11f4cb974a47`
- Archive `f1baf9c337b95453b6a2179307ad04e4b0206ca4be3f2c3ce1f92ce3a65d0879`
- Attestation bundle `4c50bd731e5a7eb91abfe403d56617cad9dd579970dc4098d8336b48b5e35db9`
- Operations predecessor ops-28; application targets V109 and the candidate from run `51113858798`

The downloaded archive passed the product's provenance check, is byte-identical to the build checked locally beforehand, and a
tampered copy was refused. Apart from the manifest, only `compose.sh` differs from ops-28. The prepublication gate passed from
ops-28 with each target active. Files expire 2027-01-05 23:11 UTC.

No installation has used ops-29. Recording a succession on an established baseline, and reading either back, remain unproven on
this route. AC34 and operational acceptance remain open.

### ops-29 rehearsal: baseline confirmed, succession refused (2026-12-23)

**Approval:** "Approve, run once". Run `51196923680` at `a0aca2e6`: **failure** at the succession. The single dispatch is used.
Nothing was published.

**Confirmed for the first time, with published versions only:** ops-28 established the prospective baseline. The run holds Core's
own establishment receipt for the exact operation, and exactly one stored baseline naming ops-28, the candidate and its release,
with its authorization consumed. Three real logins and two exact confirmations were used. Everything before it passed again.

**Not achieved:** ops-28 did not record ops-29 as successor. No succession is stored. The second half of AC34 remains unproven.

**Cause.** `_prospective_baseline_recorded` asks PostgreSQL for a boolean cast to text, which prints `true` or `false`, but accepts
only `t` or `f`. When the table is absent the statement errors instead, because PostgreSQL resolves every named table. The query
therefore never worked in any state. The fix of pull request 429 introduced it into succession, tested only with simulated
answers. The personal ownership commands use the same query and are affected too.

**Consequence:** ops-28 and ops-29 cannot record a successor on a target at V111, so ops-28 cannot be the establishing version. A
new establishing version naming ops-23, and a new distinct successor, are needed.

**Fix, merged to `main` as `0a7ba942` (pull request 431), published in ops-30:** two plain boolean queries. A new test runs the function against a real PostgreSQL in all states.

**Local check, beyond unit tests:** the real `record_baseline_successor` and `reconcile`, through the real `compose.sh`, against the
exact candidate Core image and PostgreSQL with V110 and V111 (guard, observations and active-target lookup simulated). Published
ops-29 code fails it; with the fix, a succession is recorded, a repeat is reconciled, a second successor continues the chain, a
wrong predecessor is refused, and the baseline is read back. A running ops-28 installer is recognized by the ops-29 guard. This
does not replace the CI rehearsal. AC34 and operational acceptance remain open.

### ops-30 published (2026-12-23)

**Approval:** "Approve, publish once". ops-30 follows ops-23 directly and replaces ops-28 as the establishing version; ops-28 and
ops-29 stay published and are not used for AC34. ops-31 (not authorized) is the distinct successor that consumes the baseline.

**Published once, development only:** run `51209334262` from `main` at `0a7ba942`, **success**. No GitHub Release and no tag.

- Manifest `1fa2bece11a0b9b2909727d879bc43853ba381c7deb1c055ed0be48c17229ebd`
- Archive `0d3a7c4d2da7841077fa42b12db67996a6cbfb6a696af1a180ee6b0cb254afa2`
- Attestation bundle `5088a3bc85850edf3f3677865db9c313c85e170a44836b5a6c33ebcb9d13c1fe`
- Operations predecessor ops-23; application targets V109 and the candidate from run `51113858798`

The downloaded archive passed the product's provenance check, is byte-identical to the build checked locally beforehand, and a
tampered copy was refused. Apart from the manifest, only `fresh_cutover.py` differs from ops-29. That build passed the
prepublication gate from ops-23, was installed by ops-23 in the simulated failed-cutover check, and completed the local
succession run described above. Files expire 2027-01-06 00:34 UTC.

No installation has used ops-30. AC34 and operational acceptance remain open.

### AC34 wording ruling and ops-31 published (2026-12-23)

**Human ruling:** "Valider et publier", in answer to a question that proposed this reading. In AC34, "before artifact publication"
means **Stable** publication. The consuming successor may therefore be published and attested as a Development version first,
because the rehearsal can only test an authenticated version. No Stable publication may happen before that rehearsal succeeds.
The requirement text is unchanged, and this ruling is not an acceptance.

**Local rehearsal before publication.** After repeated failed CI rehearsals, the human asked for a plan first. The whole end of the
route was run locally and found one defect: after an interruption that follows the manager switch, the newly selected version
could not finish its own transition; its predecessor could. Fixed on `main` as `30ab9e55` (pull request 432), which also pins ops-30.
The guard accepts the selected version only for its own open transition from an exactly declared predecessor.

**Published once, development only:** run `51216376708` from `main` at `30ab9e55`, **success**. No GitHub Release and no tag.

- Manifest `fc08be48435d201fe85fe37f492aee7c0fed7b6c10200ef555876b49faa0ecd1`
- Archive `546e74a71a85f3a30bd9d8a636a17adca924345f04d9f26fa3fd832a63474dcd`
- Attestation bundle `37a24c7b0f6bc72634e8bd086d4567ad8748f26dae831e4d229770dc5d5eb0d7`
- Operations predecessor ops-30; application targets V109 and the candidate from run `51113858798`

The archive passed the product's provenance check, is byte-identical to a local rebuild, and a tampered copy was refused. Apart from
the manifest, only `maintenance.py` differs from ops-30. Files expire 2027-01-06 01:16 UTC.

**Local rehearsal on the published files, genuine signatures: all 64 checks pass.** ops-16 to ops-23 and ops-30 install in order, ops-30
installs ops-31, Core records one succession, ops-31 reads the baseline back, and continuity covers 10 transitions. Cuts before
the switch, before Core and after Core's record all finish. Still simulated: the state of the five services, the activation, cutover
and update records, the baseline row, and the migration history except V110 and V111. This does not replace the CI rehearsal.

No installation has used ops-31. AC34 and operational acceptance remain open. The next rehearsal needs separate approval; if it
fails, the approach is reviewed with the human before any fix or new version.

### ops-31 rehearsal: stopped before the route by a failed download (2026-12-23)

**Approval:** "Préparer et lancer". Run `51217809945` at `1bbb75cc`: **failure** after 26 seconds. The single dispatch is used.

GitHub answered HTTP 504 to the download of the pinned ORAS tool, during runner preparation. The rehearsal script never started: no
installation was created, no Operations version was exercised and nothing was published. The run says nothing about ops-30, ops-31
or the route, either way. Another attempt needs separate approval.

**Correction:** the earliest expiry among the files this route downloads is ops-14's, 2027-01-01 20:10 UTC, not ops-15's. AC34 and
operational acceptance remain open.

### ops-31 rehearsal: the whole route passes (2026-12-23)

**Approval:** "Oui, relancer une fois". Run `51217809945`, attempt 2, same commit `1bbb75cc`, no change: **success** in 30 minutes. It
used published versions only, on a disposable runner. Nothing was published and no credential appears in the log.

- ops-30 names ops-23 as its Operations predecessor and was installed by the genuine ops-23, on a synthetic installation. ops-23 is
  not in the legacy predecessor registry.
- After the fresh cutover and the candidate update, ops-30 established baseline `d835a67c-2817-459c-9c63-bfa7ffb214e2` (operation
  `ffb3d73c-bb98-4ed4-a669-6097f8656a05`), with three real logins and two exact confirmations.
- ops-30 installed ops-31, and Core recorded the succession: receipt `829fd02c-cbac-4acc-8fdd-b9c2f899d56c`, transition
  `531f284edb15d595dad650cbdd46bf14b6de2e22dc0db342ab5051b3ca06127e`.
- ops-31 read the baseline back. Exactly one baseline and one succession are stored. Continuity covers 10 transitions, from 9 before.

This is the evidence for each part of AC34 under the recorded reading of "publication". No Stable publication exists. The interrupted
installation cases were exercised only in the local rehearsal. No protected installation was used. **AC34 awaits the human's
acceptance; this entry does not accept it.** Operational acceptance is separate and remains open.

### AC34 accepted by the human (2026-12-23)

**Human decision:** "Oui, j'accepte AC34", on the evidence of run `51217809945`, attempt 2, recorded above, and under the recorded
reading of "publication" as Stable publication. This supersedes earlier statements in this document that AC34 is open or blocked;
they stay as history.

This accepts AC34 only. It does not accept the Story, AC35, AC36 or any other criterion, and it authorizes no merge, no Stable
publication and no action on a protected installation. Operational acceptance remains open.
