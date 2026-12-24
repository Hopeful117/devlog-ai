# HD-IL-13 AC34: publication plan

> **Historical record, added to `main` on 2026-12-24.** This plan was followed with changes: ops-30 established the baseline and ops-31 consumed it. The expiry dates below no longer
> block a successor: Development versions are now kept as `ops-dev-N` prereleases (ADR-090 D18), so far only from ops-35. The decisions in force and the accepted evidence are in
> [ADR-093](../decisions/ADR-093.md) and the [HD-IL-13 Story](../stories/HD-IL-13-ADDITIVE-OWNERSHIP/story.md). AC34 was accepted on
> 2026-12-23 and HD-IL-13 closed on 2026-12-24. Statuses, open questions and "not approved" below describe the time of writing.

**Status when written:** proposal, 2026-12-22. Steps 0 to 4 are approved and done. Decisions 1 to 3 are
accepted. ops-26 is published (step 5), with a new role; ops-27 and the full rehearsal are not approved. It is not an ADR and changes no decision. It details P2–P4 of the [candidate lineage proposal](hd-il-13-ac34-candidate-lineage-proposal.md).
AC34 and operational acceptance remain open.

Statements are source readings of `main` at `6b0e5b9d` unless marked *executed*.

## Summary

Three publications, in this order: a Development candidate, `ops-25`, then `ops-26`. Two small pull requests to `main`
surround them. No Stable release and no permanent Operations release.

| Step | Action | Unlocks | Can it be undone? |
|---|---|---|---|
| 0 | Keep verified copies of ops-13 to ops-24 | Evidence survives expiry | Yes |
| 1 | PR A to `main`: cutover fix and gate fix | A bundle that can finish a cutover | Yes, by a revert commit |
| 2 | Publish the candidate (V111, predecessor V109) | Exact digests for ops-25 to declare | **No** |
| 3 | Publish ops-25 (predecessor ops-23) | Genuine cutover, then update to the candidate | **No** (attestation) |
| 4 | PR B to `main`: pin ops-25 | ops-26 may name ops-25 | Yes, by a revert commit |
| 5 | Publish ops-26 (predecessor ops-25) | A distinct successor to consume the baseline | **No** (attestation) |
| 6 | Disposable rehearsal with published artifacts | AC34 evidence for human review | Yes, disposable |

Each step needs its own approval. Approving this plan approves none of them.

## The deadline

Operations run artifacts are deleted after 14 days. All times are UTC.

| Artifact | Expires | Needed for |
|---|---|---|
| ops-14 | 2027-01-01 20:10 | Evidence only |
| ops-15 (run `50469820512`) | **2027-01-02 09:18** | Reaching V109 in the rehearsal |
| ops-16 to ops-22 | 2027-01-02 11:44 to 15:16 | The installed chain up to ops-23 |
| ops-23 (run `50505785939`) | **2027-01-02 15:37** | Building ops-25; the installed chain |
| ops-24 (run `50941206935`) | 2027-01-05 01:06 | Not used by this plan |

- Step 3 must run before ops-23 expires: the workflow downloads it from its original run.
- Step 6 in CI must run before ops-15 expires, for the same reason.
- Step 5 must run within 14 days of step 3.

Step 0 preserves the evidence, but the workflows do not read preserved copies. If a date is missed, a reviewed
workflow change is needed to supply the same bytes from another place. The digests and attestations stay valid.

## Step 0: preserve the expiring artifacts

- **Contents:** for each version, the archive, its `.sigstore.jsonl` bundle and its predicate. About 4 MB in total.
- **Done 2026-12-22** (human approval: "Yes, save them"). ops-13 to ops-24 are in a private archive, on the
  operator's computer only. All 12 attestations passed the product's provenance check against the saved bundles, and
  all digests match the repository pins. A tampered copy was refused. `SHA256SUMS` covers every file.
- **Limit:** this is one copy on one disk, and the workflows do not read it. The dates above still apply to steps 3 and 6.

## Step 1: PR A to `main`

**Done 2026-12-22** (human approval: "Merge it once CI passes"):
[Hopeful117/devlog-ai#423](https://github.com/Hopeful117/devlog-ai/pull/423), merge commit `f999cb29`, all required checks
passed. The text below is the original proposal.

Candidates and Operations bundles are built only from `main`, which still has the cutover defect.

1. **Cutover fix:** `842110d4`, limited to `tools/standalone/recovery.py` and its contract test. Without it,
   `fresh-cutover run` stops with a `KeyError` in every published version checked (*executed*).
2. **Gate fix:** `predecessor_application_selection` in `tools/operations/prepublication_gate.py` refuses any
   predecessor that declares more than one application target (*executed* against the function on `main`). ops-25 must
   declare two, so ops-26 would be refused. Proposal: run the existing install exercise once per declared target,
   and still refuse malformed or empty target lists. This checks more cases and removes no check.

The AC34 implementation branch is **not** merged. [Hopeful117/devlog-ai#421](https://github.com/Hopeful117/devlog-ai/pull/421)
(ops-24 pin) is not needed and stays as it is.

**Stop if** the full standalone, Operations and release suites do not pass.

## Step 2: the Development candidate

**Done 2026-12-22** (human approval: "Accept and run once"): run `51113858798`, version `v0.0.0-dev.51113858798`.
Candidate `e5de5f7c7d49088ae59fd33632b5a3d916381da51b5c329e6ba4c2a1f1e6657e`, release
`b1fdf0b1318e3b0d9bee51c1a9675a1ae979fe4146cb44ce1cd00a6581730daa`. Downloaded separately and verified. The text below is the original
proposal.

Workflow `development-candidate.yml`, from `main` after PR A.

| Input | Value |
|---|---|
| `predecessor_release_version` | `v0.0.0-dev.50353398255` |
| `predecessor_manifest_sha256` | `b0a580e6ea3028087fbebdc3bd47a89ec354579bce6df35660b370b965e6659e` |
| `predecessor_candidate_sha256` | `67b83597cd7c2ad135386edcc75ecaf3b69060ab4993e02b3cbdbf7a465435b6` |

- **Contents:** images for core, AI engine and frontend; the payload and candidate manifest; five attestations.
  Version `v0.0.0-dev.<run id>`. Migrations go up to V111, and Core includes the baseline command.
- **Built-in check:** the workflow rehearses V109 to the candidate before it publishes. It refuses if the
  configuration digest changed. `config.example` has not changed between the V109 source and `main`.
- **Why a new one:** the existing V111 candidate does not name V109 as its predecessor.
- **Stop if** the rehearsal fails. Nothing is published in that case.

## Step 3: ops-25

**Done 2026-12-22** (human approval: "Yes, run once"): run `51119450445`, manifest
`45da47a3d422b856b98104ef206fc7830642e391ba9420dd89de83e831eff59a`. Verified and archived. Step 5 must run before
2027-01-05 17:12 UTC. The text below is the original proposal.

Workflow `operations-release.yml`, from `main`.

| Input | Value |
|---|---|
| `operations_version` | `ops-25` |
| `development_only` | `true` |
| `application_targets` | `67b83597cd7c2ad135386edcc75ecaf3b69060ab4993e02b3cbdbf7a465435b6:b0a580e6ea3028087fbebdc3bd47a89ec354579bce6df35660b370b965e6659e,e5de5f7c7d49088ae59fd33632b5a3d916381da51b5c329e6ba4c2a1f1e6657e:b1fdf0b1318e3b0d9bee51c1a9675a1ae979fe4146cb44ce1cd00a6581730daa` |
| `bootstrap_operations_predecessor` | `c04577d64174f8e776b1313fd5ceeb82c781fd12710a529aa8b0a04a6e14d5e8` (ops-23) |

- **Contents:** the corrected manager. A run artifact with an attestation; no tag and no GitHub Release.
- **Why both targets:** V109 is active when ops-25 is installed. If ops-25 omits it, the install is not refused, but
  **no transition is recorded**. The gap cannot be filled later. The MCP connector's Development selection checks that
  chain, so Claude Desktop adoption would be blocked.
- **Stop if** the prepublication gate fails. It runs before attestation.

## Step 4: PR B to `main`

**Done 2026-12-22** (human approval: "Merge once CI passes"):
[Hopeful117/devlog-ai#424](https://github.com/Hopeful117/devlog-ai/pull/424), merge commit `8cda11c3`. The text below is the
original proposal.

Add one ops-25 entry to `authenticated-bootstrap-predecessors.json`: manifest, archive and attestation digests, source
commit and run ID, all read from the step 3 run. Update the test that lists the pins. This cannot be prepared earlier.

## Step 5: ops-26

**Published 2026-12-22, with a changed role** (human approval: "Approve, publish once"): run `51159313453`, manifest
`bc19262a5366b800ca53c788df471cc33528e7641d71611b7fea96a39b9b01e0`. Verified and archived. Expires 2027-01-05 20:17 UTC.

Rehearsals found three product defects in ops-25, all fixed on `main`
([Hopeful117/devlog-ai#425](https://github.com/Hopeful117/devlog-ai/pull/425),
[Hopeful117/devlog-ai#426](https://github.com/Hopeful117/devlog-ai/pull/426),
[Hopeful117/devlog-ai#427](https://github.com/Hopeful117/devlog-ai/pull/427)). The baseline fix cannot be tested in memory, so
ops-26 was published first. It declares **both** targets, performs the cutover and establishes the baseline. The role
described below passes to **ops-27**. Remaining, each with its own approval:

1. Rehearse up to the baseline with ops-26, in place of ops-25's cutover and baseline roles in step 6.
2. Pin ops-26 on `main`.
3. Publish ops-27 (predecessor ops-26, candidate target only) before ops-26 expires.
4. Run the full rehearsal, with ops-27 consuming the baseline.

**Found before the rehearsal (2026-12-22):** ops-26 cannot establish the baseline either. Its configuration check refuses a
variable that the pinned Keycloak image always sets. The fix is merged
([Hopeful117/devlog-ai#428](https://github.com/Hopeful117/devlog-ai/pull/428)). After it, ops-27 (both targets) takes over
the baseline and **ops-28** consumes it.

**ops-27 published 2026-12-22** (human approval: "Approve, publish once"): run `51166681836`, predecessor ops-25, manifest
`2eea36dd7424b58489afb8ce32fe69d91812728f73719ea1858b8d747a958e86`. Verified and archived. Expires 2027-01-05 20:52 UTC.
ops-26 is skipped, so the four points above now read ops-27 for ops-26 and ops-28 for ops-27.

**Rehearsed and refused 2026-12-22** (run `51169903105`): on this route ops-25 cannot install any later version, so ops-26 and
ops-27 are both unusable here. The fix is merged to `main` as `82c59ba8`. **ops-28** names **ops-23** as its predecessor,
performs the cutover and establishes the baseline, and **ops-29** consumes it.

**ops-28 published 2026-12-22** (human approval: "Approve, publish once"): run `51181108867`, predecessor ops-23, manifest
`d5fb061cb7e4e2db4c16340103aaa449b3bc7a3d736d945cf93c01885e42a083`. Verified and archived. Expires 2027-01-05 22:02 UTC.

**Rehearsed 2026-12-22** (run `51183562436`): everything passed up to the baseline command, which exited successfully. Reading
the baseline back was refused by a wrapper argument check (`reconcile`), so it is not confirmed. The fix and the ops-28 pin are merged to `main` as `9e587406`.

**ops-29 published 2026-12-23** (human approval: "Approve, publish once"): run `51194419454`, predecessor ops-28, manifest
`0607632700a4a22712aa6e112e5ac4cf9f37bd2197284caa46bb11f4cb974a47`. Verified and archived. Expires 2027-01-05 23:11 UTC.

**Rehearsed 2026-12-23** (run `51196923680`): baseline established and confirmed by Core; the succession was refused by a faulty
query in ops-28, also present in ops-29. Both are unusable for AC34. The fix is merged to `main` as `0a7ba942`.

**ops-30 published 2026-12-23** (human approval: "Approve, publish once"): run `51209334262`, predecessor ops-23, manifest
`1fa2bece11a0b9b2909727d879bc43853ba381c7deb1c055ed0be48c17229ebd`. Verified and archived. Expires 2027-01-06 00:34 UTC.
Next, each needing its own approval: pin ops-30 on `main`; publish **ops-31** (predecessor ops-30); one CI rehearsal (before
2027-01-02 09:18 UTC).

The text below is the original proposal and the earlier order change.

Same workflow, `development_only=true`, `operations_version=ops-26`, `application_targets` set to the step 2 pair only,
and `bootstrap_operations_predecessor` set to the ops-25 manifest digest.

- **Contents:** the same manager code unless `main` has changed. It is distinct by version, predecessor and targets.
- **Role:** the successor AC34 requires. Installing it with its attestation bundle records baseline succession.
- V109 is omitted on purpose: by then the candidate is active.

**Order changed** (human approval: "Approve new order", 2026-12-22): points 1 to 4 of step 6, plus baseline establishment
under ops-25, are rehearsed first. ops-26 is published only if they pass; the full rehearsal then runs with ops-26. Only
the succession itself still needs ops-26 to be published before it can be rehearsed (P2).

## Step 6: rehearsal with the published artifacts

On disposable infrastructure, with synthetic data and credentials:

1. Install rc.19 and reach V109 with ops-15.
2. Install ops-16 to ops-23, then ops-25, in order. The ops-15 to ops-16 install must be run by ops-16's own code: ops-15
   does not record transitions, and the retrospective repair is hard-wired to the authoritative installation.
3. Complete the fresh cutover and release the runtime, with no in-memory replacement of any file.
4. Create the Development designation, then update to the candidate.
5. Establish the baseline under ops-25, then install ops-26 and verify that it consumes the baseline.

**Rehearsal code still to write:** the chain in point 2, Keycloak administrator access, the job token and the
service-agent identity for point 5.

**Pass** means every step succeeds with published bytes only. The result is evidence for review, not acceptance.

**If it fails:** the published artifacts stay published, unused. A product defect means a new candidate, new
Operations versions, or both. Numbers are never reused.

## What cannot be undone

- **Attestations** (steps 2, 3 and 5) stay in a public transparency log.
- **Candidate images and manifests** are public. They could be deleted, but copies may already exist.
- **ops-25 and ops-26 files** expire after 14 days; their attestations do not.

This plan does not touch the permanent installation. Its cutover would be a separate decision: past the write boundary,
recovery goes forward only, although the stopped source is kept.

## Alternative considered

Give each bundle one target and leave the gate unchanged: ops-25 (V109), ops-26 (candidate), ops-27 (candidate). It
lets the cutover be proven before the candidate is published. **Not recommended:** ops-26 would not declare the active
V109, so the chain breaks as described in step 3. It also needs one more publication and one more pin.

## Decisions needed

1. **AC34 wording.** AC34 requires the successor to consume the baseline "before artifact publication", but the
   rehearsal needs these three Development publications. Proposal: read "artifact publication" as Stable or permanent
   Operations publication. Without this ruling, AC34 cannot be met by this route.
2. **Publication gate (P4).** `main` has no baseline gate for candidates; the implementation branch has one that cannot
   pass yet. Proposal: publish step 2 from `main` without it, recorded as an explicit exception for this candidate only.
3. **Gate fix** in step 1, because it changes a publication control.
4. **Designation.** No product command creates `.development-policy.json`; the operator creates it by hand after the
   cutover. `DISPOSABLE` was approved for the
   rehearsal fixture, but the product refuses it for the first update of a released target and accepts only
   `PERMANENT_PERSONAL`. That scope still needs approval for the fixture. The project rule that every
   procedure be drivable by an agent makes this a gap for permanent adoption.
5. **Each merge, publication and rehearsal**, separately.

## Not verified

- The V109 to candidate update, including V110 and V111, on a released runtime.
- Baseline establishment and succession in this lineage.
- The ops-16 to ops-25 chain in a fixture, including the first recorded install.
- A two-target bundle going through the complete Operations workflow.
- The earlier full cutover pass (run `51102014453`, *executed*) used ops-15 with the corrected `recovery.py` in memory.
  No published bundle has completed a cutover.
