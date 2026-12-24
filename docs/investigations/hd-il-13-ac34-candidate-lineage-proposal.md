# HD-IL-13 AC34: decision proposal for a new candidate lineage

> **Historical record, added to `main` on 2026-12-24.** This proposal explains why V109 was chosen as predecessor. The decisions in force and the accepted evidence are in
> [ADR-093](../decisions/ADR-093.md) and the [HD-IL-13 Story](../stories/HD-IL-13-ADDITIVE-OWNERSHIP/story.md). AC34 was accepted on
> 2026-12-23 and HD-IL-13 closed on 2026-12-24. Statuses, open questions and "not approved" below describe the time of writing.

**Status when written:** proposal for human decision, 2026-12-22. Nothing here is approved, implemented or published. It is not an ADR
or Story amendment. AC34 and operational acceptance remain open.

## Recommendation

Rehearse AC34 along the path your permanent installation would actually take: **V109 → fresh cutover → new candidate →
prospective baseline → successor**. Approve a feasibility rehearsal first, and no publication until it passes.

## Why V111 cannot finish AC34

Run [51072401638](https://github.com/Hopeful117/devlog-ai/actions/runs/51072401638) activated V111 successfully
(migrations 109–111, five healthy services, backup created). The remaining steps cannot follow from that state:

| Fact (read from source, not reached by execution) | Consequence |
|---|---|
| Baseline establishment requires a released fresh-cutover runtime. | An ordinary update fixture is refused. |
| The fresh cutover accepts only schema V108 (Stable) or the pinned V109 candidate. | rc.20 (V106) cannot be cut over, nor can a V111 installation. |
| An update requires the active release to equal the candidate's declared predecessor. | V111 (predecessor rc.20) cannot be applied to a V108 or V109 installation. |

So V111 also **cannot be applied to the permanent installation**, recorded at V109 (candidate `67b83597…`, release
`b0a580e6…`, ops-23) on 2026-12-21. That record was not re-observed. D95 stays valid: it ratifies what V111 declares, not
that V111 can reach a baseline.

## Proposed lineage

| Item | Proposal |
|---|---|
| Predecessor | V109 candidate `67b83597…`, release `b0a580e6…` (a Development predecessor, which the candidate workflow accepts) |
| New candidate | Built from `main` with V110 and V111, declaring that predecessor |
| Establishing manager | New Operations version that declares both V109 and the new candidate, succeeding ops-23 |
| Successor | A second Operations version, distinct from the first, naming it as predecessor |
| Installation order | Reach V109 → fresh cutover → update → baseline → install successor |

This replaces my earlier suggestion of an rc.23 predecessor. rc.23 would be an easier fixture, but its evidence would
not apply to a V109 installation.

## Decisions needed

**P1 — Lineage.** Which predecessor?

| Option | Gain | Cost |
|---|---|---|
| **V109 (recommended)** | Matches the permanent installation | Hardest fixture; feasibility unproven |
| rc.23 | Simpler fixture | Evidence does not apply to the permanent installation |
| Keep V111, remove the released-runtime requirement | Reuses published artifacts | Changes a product guard, needs an ADR-093 amendment and a new manager; V111 still cannot reach the permanent installation |
| Defer AC34 | No further cost | AC34 stays open |

ADR-093 D6 does not itself state a released-runtime requirement; the code does. If you consider that requirement
unintended, the third option becomes a defect fix and deserves a separate look.

**P2 — Successor attestation.** Installing the successor needs its attestation bundle. Proposal: publish it as a
`development_only` Operations run, which attests run artifacts and creates no release or tag (the way ops-24 was
produced). D21 is not extended. **You need to rule that such a run is not the "artifact publication" that AC34 requires
the successor to precede.**

**P3 — Publications and `main`.** Only after feasibility passes, and each approved separately:

1. One Development candidate (images, payload and attestations become public, and it cannot be withdrawn cleanly).
2. Two `development_only` Operations runs.
3. Changes on `main` to pin the predecessor managers (the successor can only name a pinned one).

**P4 — Publication gate.** The candidate workflow on `main` has no baseline gate; the AC34 branch adds one. Proposal:
publish from `main` before that gate is merged, because it cannot pass until this work is done. Confirm that this is
acceptable, since it means the new candidate is published without the gate.

## Feasibility rehearsal (the first approval)

Non-publishing, in a disposable fixture only. It answers, in this order, and stops at the first "no":

1. Can the fixture reach genuine V109? The supported route is rc.23 → a fresh cutover that really fails before the fence
   → reconciliation → the one-time V109 transition. Producing that failure without fabricating a journal is the main
   unknown.
2. Can that V109 installation complete the fresh cutover and keep a released runtime?
3. Does a `development-update` from a released V109 runtime work for a locally built, unpublished candidate, within the
   existing rehearsal substitutions? If it would need attestation the existing D21 scope does not cover, it stops here.
4. Do the baseline prerequisites hold: a configured service-agent identity (the current fixture sets none), the correct
   Keycloak admin, and the job token for the baseline and successor steps?

Fixes needed regardless: the Keycloak admin credentials and the token scope, both in the rehearsal runner.

**Effort and risk.** I have no basis for an estimate of the fixture work. It is substantially larger than the runner
fixes so far, and step 1 or 3 may show it is not possible without a new decision.

**Limits of the rehearsal.** A pass shows the sequence works on synthetic state. It does not establish the permanent
installation's condition, authorize any change to it, or constitute AC34 acceptance.

## Not verified

- The permanent installation's current state, including whether it still meets the fresh-cutover preconditions.
- Whether a candidate workflow run with a V109 predecessor passes its own compatibility rehearsal.
- Whether further guards exist after the ones listed. Each run so far has exposed one.

## Guarantees unchanged

No fabricated journals, selectors, attestations or Core records. No weakened guard. No change to protected installations
`devlog-cda8c6278d8748ec` or `devlog-0123456789abcdef`.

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
