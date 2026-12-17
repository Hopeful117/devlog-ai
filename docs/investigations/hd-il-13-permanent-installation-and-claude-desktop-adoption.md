# HD-IL-13 — Permanent installation and Claude Desktop adoption

**PARTIAL — BLOCKED before writer transfer.** No permanent Development
activation, human access proof, Desktop adoption or permanent update has been
claimed. The existing writer remains in service. No global Operational Acceptance.

## Authority and starting point

On 2026-12-17 the human accepted [HD-IL-12](hd-il-12-trusted-development-distribution-and-operational-validation.md)
for disposable validation only and authorized the 15 HD-IL-13 decisions,
including protected inspection, commissioning, single-writer cutover, Claude
Desktop, strict documentary readiness and a protected successor. Initial
checkout `devlog-ai-product-ops-integration` was clean on `hd-il-12-execution`;
HEAD and remote main were `5c062916554d209c0590883390ace11cc448e491`
([#391](https://github.com/Hopeful117/devlog-ai/pull/391)). Work continued on
`hd-il-13-permanent-adoption`. Direct evidence only; no Story Agent or pilot.
ADR-092 remains ACCEPTED, ADR-090 PROPOSED. A3, Freshness B1, suspended
Installation & Lifecycle acceptance and Agent Response Reliability obligations
remain in force.

## Data, recovery and writer selection

- **PASS — identity and retention.** The stopped HD-IL-09 container, image ID,
  internal network ID, PostgreSQL bind and read-only backup mounts correspond
  to the [recovery record](hd-il-09-isolated-real-data-recovery.md). Offline
  `pg_controldata` on a read-only mount showed `shut down`. The V105 dump
  and globals hashes still match `57c90066707c3b826c868039f67a691155a4067c8fe4eadada9f5b05ef6157de`
  and `0698ec182dfc6c5b10cd0919c77334a0e30d87aa5c50c36d8ec5ce9a0418458e`.
  Neither that database nor the stopped legacy Compose database was started.
- **Observed writer:** `~/devlog-standalone/target-rc19-0297`, installation
  `devlog-cda8c6278d8748ec`, five healthy pinned services, active rc.23
  `2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d`,
  selected `ops-11`, four installation-owned volumes. Historical cutover
  `26fa1aefc936401096c44452cfd60c96` completed. The later failed operation
  `84942b15-df32-4bdb-aa2e-69298cabab4c` has a `SOURCE_NEVER_FENCED`
  receipt. Its source is running; the previous failure is not a new fence.
  Other running DevLog groups identified as rehearsals use different storage.
- **Do not promote the standalone database copy.** A repeatable-read,
  read-only comparison with the retained HD-IL-09 V108 inventory matched
  59 of 65 table counts and multiset fingerprints, including all 11 projects,
  8 memberships, 11 sources, 301 insights, 58 decisions and 6 AI associations.
  Differences: Flyway history, source freshness, repository sync jobs
  (893 vs 4,335), ADR coverage, indexing queue and first-project receipt
  (0 vs 1). The writer had 670 sync jobs created after the dump timestamp.
  This comparison uses the historical inventory, not a second restore.
  The recovered bind lacks the complete installation, identity, other three
  volumes and final writer consistency. Replacing the writer with it would
  lose state. Use the existing writer's supported fresh-cutover mechanism,
  whose final capture requires its own fence and backup.
- **PASS — bounded recovery checks.** Private age identity matched the
  installed recipient. Independent verification authenticated historical set
  `e4c9ab34-fa5f-41ba-92c0-207834f58a15` for this installation and retained
  rc.23. Read-only offline AI store integrity and credential decryption checks
  passed. Secrets remained private. Selected `fresh-cutover preflight` exited
  successfully. At measurement, Docker had 5,948,198,912 bytes free against
  5,896,877,422 required; recheck immediately before preparation and allow
  for subsequent 5 GiB update preflight. External storage had ~176 GiB free.
  Historical verification does not establish a fresh backup or permission to
  ignore B1. No fresh backup, recovery drill, fence or writer intent executed.

## Distribution evidence

Both attempt-1 candidate inventories were reverified in private external
storage. The [HD-IL-12 digest tables](hd-il-12-trusted-development-distribution-and-operational-validation.md#first-genuine-candidate--v000-dev50118235377)
record the exact Core, AI Engine, Frontend, OCI envelope, compatibility and
payload hashes for the same two immutable candidates.

| Subject | Initial | Successor |
|---|---|---|
| Version | `v0.0.0-dev.50118235377` | `v0.0.0-dev.50129347850` |
| Source | `a61315d7a0ef4574c4c230e936c551276d334042` | `ddbba248f26b1118e77a21f02e5ecde9f2135e10` |
| Candidate | `e761bf2b8e1d2c7ce42b40742497ddbe452ce2694c075f91d37cf3fe1b238b13` | `a87c79b9e27c25c43ad5defc84dd5e8df8c11fe8ab0bda698e82a0cf1335cf15` |
| Embedded release | `b4a69b725e0b90f1c711de509b4975b7067f0f044a706cd443f3405a9611ed0d` | `a08a09c50f1e7928aacaf759f154cbdc94b6db807417b461d745086d103501cb` |
| MCP JAR | `986002c87433794fce6bdd43dc929b32e91932e2151570d0d072759adeaaa2f2` | `fca3b3521aed22e345e41599ce60fec873330d337390545b6fe0e8aa8265db5e` |

The initial pair names exactly rc.23; the successor names exactly the initial
embedded release. These are potential targets, not proof of installation.
Reverified run `50134252724` archive `c3c3c2f42614320890a4a667cbdf54a8a917cd4373fdd867e27cbcf6722ca5d5`,
manifest `6dcc7be9db1858a6cb7355df0809f7cad5ccc2a77255bf85f825300a68e48095`:
both target pairs, but only ops-1 as an Operations predecessor. **Ineligible**
to replace ops-11. Official acquisition and attestation of ops-11 matched
the selected manifest `6e2f99fcce958a36c554124e8fc3c60ac87669129b82d556bb1021cd4d496495`,
archive `a8f781dac5553c37031e2ed91d9b24f2904259f4d3d725b8e7eb151b02432c4d`.
[#392](https://github.com/Hopeful117/devlog-ai/pull/392) pinned this predecessor
after a local transition gate and 75 Operations tests passed. CI `50171395815`
passed on `13c0dca64cee192adeadda1cc89ca8ae467c4263`, merged at
`c11e6a668d0d7d0cabe630d8d34b98db169747a6`.

[Run 50172208407](https://github.com/Hopeful117/devlog-ai/actions/runs/50172208407)
built and attested `ops-501313` at that merge. Integrity, deterministic build
and attestation passed; permanent publication was skipped. Archive
`be21791fb3f050a2e807d10a1226675bc62000e8621313b8bd31163bfc2a085a`,
manifest `0cd56b075f2f4e64c3e3755bcad5aaf6eb89041a3d2e6005e6164a104b44e860`.
Online and bundled provenance checks passed. The verified inventory declares
ops-11 and exactly the two Development pairs above. Not installed.

## Identity and Desktop blockers

The Core installation ID and issuer match `http://devlog.localhost:18084/realms/devlog`.
The only enabled human account has no verified email and no direct membership
in any project. None of four `devlog-ai` owner principals matches a realm user.
The [owner recovery procedure](../stories/0297-existing-installation-migration/project-owner-recovery-procedure.md)
requires the operator to identify the intended personal account and **one**
orphaned membership for this project. V108 assignment refuses an already
owned project. Fresh cutover requires an actual allowed and denied project
for the same human subject plus private-browser login. Fencing now would
leave preparation unable to pass that check.

**Lifecycle conflict:** the installed ops-11 `maintenance.py compose-guard`
refused `recover-project-owner` with `an unresolved fresh cutover blocks
Compose changes` (guard alone, no recovery invoked). `source_recovery_succeeded`
requires a successful recovery for that same operation. In contrast,
`fresh_cutover.source_failure_resolved` accepts the pre-fence receipt for a
new preparation. `backup-guard` also restricts capture with a retained cutover
journal. A receipt does not authorize ordinary writes. An approved way to
perform protected owner recovery before preparation is required. Do not remove
the journal, invoke Core directly or manufacture a source recovery. Exclude
the configured agent principal from any human transfer.

Claude Desktop and Java 21 are installed; no running Claude process observed.
Its mode-0600 configuration has one DevLog entry pointing to an OpenCode
launcher. An exact private backup was compared before any proposed edit.
Core accepts the configured Desktop actor in its client list, but the actor
is absent from the `devlog` realm. The existing private secret file does not
prove authentication. Provision the intended confidential service client
through operator-controlled Keycloak administration and verify audience and
project scope. Do not substitute another client's secret or a human identity.
No client configuration changed. Desktop startup, discovery, delegation,
authenticated reads, denial and post-update reconnect: **NOT EXECUTED**.

## Documentary readiness

HD-IL-09 had a database-only recovery and no installation workspace.
`RepositoryContextAdapter` uses `GitWorkspaceManager.openDocumentaryCheckout`:
strict reads require a detached HEAD matching any requested or Story revision.
The active `devlog-ai` source points to the expected GitHub repository and
main. At inspection its freshness was `STALE`, observed revision `5c062916554d209c0590883390ace11cc448e491`,
baseline `d5a12ce57b6f4dfbb3b65d888dffc2f5c60d1cf8`, ingested revision and
detached workspace HEAD `e51a90cb79d5548c801520292b66b4d22eb4a614`. ADR coverage
was incomplete. Git refused the root-owned checkout under Core UID 999.
Read-only inspection as its owner confirmed origin and HEAD, but the observed
revision object was missing. A separate private checkout obtained exactly
`5c062916554d209c0590883390ace11cc448e491` from GitHub and passed `git fsck`,
detached HEAD, clean tracked tree and no-alternates checks. It is not the
active workspace. Re-evaluate the exact revision at commissioning and use
the installation-owned source path with correct ownership. No trust
exception, ingestion, indexing or substitution. Authenticated strict
retrieval remains **BLOCKED**.

## Operator commands and limits

These are supported command forms, not a transcript of successful commissioning.
Keep all results local. In Bash, with `CUSTODY` a private external directory,
the following checks are read-only:

```bash
S="$HOME/devlog-standalone/target-rc19-0297"
T="$HOME/devlog-standalone/permanent-personal"
K="$HOME/devlog-recovery.agekey"
M="$S/operations/$(cat "$S/.active-operations")"
capture=(--root "$S" --backup-output "$CUSTODY/source.age" --recovery-identity "$K" --target-destination "$T")
python3 -I -B "$M/deploy.py" fresh-cutover reconcile "$S"
python3 -I -B "$M/deploy.py" fresh-cutover preflight "${capture[@]}"
```

**Stop here while blocked.** After the lifecycle conflict, account, B1,
protection, storage and membership decisions are resolved, use the linked
owner procedure (`./compose.sh recover-project-owner plan "$DESTINATION"
"$MEMBERSHIP_ID"` then `./compose.sh recover-project-owner apply "$DESTINATION"
"$PLAN_DIGEST" "$MEMBERSHIP_ID"` from the source, fresh ID token only at the
hidden prompt). Verify access and denial. Repeat preflight. Use a new UUID
`OP` and unused backup path. Preparation, authorization and release are
separate decisions; review each journal and its exact confirmation before
proceeding. The two confirmation variables are operator-supplied statements.

```bash
python3 -I -B "$M/deploy.py" fresh-cutover run "${capture[@]}" --operation-id "$OP" --confirm-production-run
python3 -I -B "$M/historical_migration.py" authorize-cutover --target "$T" --operation-id "$OP" --fresh-backup "$CUSTODY/source.age" --confirm "$AUTHORIZE"
python3 -I -B "$M/historical_migration.py" release-target --target "$T" --operation-id "$OP" --fresh-backup "$CUSTODY/source.age" --confirm "$RELEASE"
```

Only after verifying source fencing, successful release, destination runtime,
ownership and retained data, use the independently verified extracted manager
under `B/verified` (`B` holds the signed Operations run artifacts). Create the
explicit installation-owned policy once, refusing an existing path.

```bash
O=0cd56b075f2f4e64c3e3755bcad5aaf6eb89041a3d2e6005e6164a104b44e860
python3 -I -B "$B/verified/deploy.py" install-operations "$T" "$B/devlog-operations-ops-501313.tar.gz" --bundle "$B/devlog-operations-ops-501313.sigstore.jsonl"
test "$(cat "$T/.active-operations")" = "$O" || exit 1
(umask 077; set -C; printf '%s\n' '{"schemaVersion":1,"enabled":true,"scope":"PERMANENT_PERSONAL"}' > "$T/.development-policy.json") || exit 1
```

Recurring, from a host with authenticated `gh`, ORAS and Docker: set `C` to
`sha256:` plus the exact candidate digest above, initial first. Use a new
`BACKUP` path each time. Stop on any failure. Inspect protection and confirm
the exact interactive challenge only after reviewing the plan.

```bash
D="$T/operations/$O/deploy.py"
python3 -I -B "$D" development-inspect "$T" "$C"
python3 -I -B "$D" development-preflight "$T" "$C" "$BACKUP" "$K"
python3 -I -B "$D" development-update "$T" "$C" "$BACKUP" "$K"
python3 -I -B "$T/operations/$O/recovery.py" verify --backup "$BACKUP" --identity "$K"
```

For Desktop, install the reviewed `tools/devlog_mcp/standalone.py` and
the authenticated `operations.py` from `B/verified` together in a private
installation-owned directory. Replace only the existing `devlog` command
with `/usr/bin/python3` and arguments `-I`, `-B`, absolute installed
`standalone.py`, canonical destination root and pinned Operations digest
(literal values, no shell expansion). Retain the dedicated actor and secret
file settings. The launcher checks the journal, Operations selection, exact
candidate, runtime and credential path, then delegates to the signed
production supervisor. Reverification requires access to attestations.
Quit and reopen Desktop after each update. Before advancing, verify its
actual process ancestry, loaded JAR digest, initialize, tools discovery,
authenticated bounded read and denial. No adoption inferred from unit tests.

Local validation: 14 focused and 160 total MCP tests passed (non-fatal
unclosed-stream ResourceWarnings). The extracted signed manager loaded;
its production supervisor verified both external MCP artifacts against their
embedded release records. This does not prove a Desktop session. The exact
B1 decision was not located in the HD-IL references checked. Agent Response
Reliability resumption remains deferred pending operational proof.

## Continuation — reconciled source owner protection (2026-12-17)

The preceding sections are the historical checkpoint at
[#393](https://github.com/Hopeful117/devlog-ai/pull/393), CI `50173124984`,
remote main `e08ed14da97ce83d5e4dccece5fe67677d2f4c91` at resumption.
The operator confirmed the running rc.23 installation as the authoritative
source. Its selectors still matched rc.23 and ops-11. The single enabled
human now has verified email. Three owner rows pass the read-only orphan
and non-agent checks; operator identification is outstanding. Do not select
by order. The fourth owner is the configured agent and is excluded.

**Correction to the earlier source instructions:** direct `compose.sh`
recovery remains blocked on this journal. Use the dedicated selected-manager
entry point below only after installing the corrected signed controls.
The existing receipt is necessary, never sufficient. The manager holds the
installation lock, verifies the retained failure, installation, configuration
(including at most one authenticated Operations successor), original Stable
authority, five healthy containers, restart policies, volumes, continuous
runtime and absence of competing storage users or new restore resources.
It checks the actual realm, orphan, configured agent and operator selection.
Only the selected manager may invoke the existing V107 wrapper here; the
backup and original-service restart exceptions also require its apply-mode
backup subprocess. Neither a general Compose unlock nor a successful source
recovery is recorded.

```bash
# S, K and CUSTODY as above. Obtain the two confirmed UUIDs locally.
M="$S/operations/$(cat "$S/.active-operations")"
owner=(--root "$S" --operation-id 84942b15-df32-4bdb-aa2e-69298cabab4c
       --subject "$DESTINATION" --membership "$MEMBERSHIP_ID")
python3 -I -B "$M/deploy.py" fresh-cutover owner-recovery plan "${owner[@]}"
# Only after reviewing the exact plan and satisfying protection and capacity gates:
python3 -I -B "$M/deploy.py" fresh-cutover owner-recovery apply "${owner[@]}" \
  --plan-digest "$PLAN_DIGEST" --backup-output "$CUSTODY/owner-before.age" --recovery-identity "$K"
```

Apply replans before the identity-bound challenge, runs the installed cold
backup and independently verifies its encrypted inventory, checks the original
services after restart, then delegates fresh proof and transactional application
to the existing wrapper and Core. Sign in again after service restart. A failed
proof after restart requires reconciliation: the old continuity observation
cannot be replayed. Never reuse this capture for cutover. The final fenced
capture and each update still require their own protection.

The Story 0297 [handoff](../stories/0297-existing-installation-migration/handoff.md)
and operational architecture assessment bind migration freshness to the
stopped source. Searches of tracked requirements, decisions, history, lifecycle
and investigation records found references to Freshness B1 but no governing
B1 text or numeric window. The unrelated repository-freshness §8-B1 is not
a backup rule. Obtain the authoritative reference or explicit decision before
critical mutation.

At this checkpoint all six candidate image references were cached. Docker
free space was 5,902,344,192 bytes for 1,607,761,018 source-volume bytes:
5,319,314 bytes above preparation minimum and a projected 1,074,125,946
byte **shortfall** after one same-size copy against the 5 GiB update floor,
before other staging costs. External custody had 188,041,220,096 bytes free;
it does not extend Docker storage. Recheck at every gate.

## Continuation — preserve the exact source recovery contract (2026-12-18)

[#394](https://github.com/Hopeful117/devlog-ai/pull/394) merged at
`aefba54814e5c90b75b57074efb53a812b66d3c0` after CI `50176700299`.
102 focused and 767 standalone tests passed locally. The source checks
passed read-only under the observation lock; actual source recovery for
the current failure remains false and pre-fence reconciliation true.
Run `50178551959` attested `ops-501314`, archive
`40cde93f09a08cd8a8b02cc0391a4fc61d2e1bbda5453bb03376d3ced4a0a785`,
manifest `879c4b60548b0c4ce5ea90551ba350892011b32158f53d66f8181621a8628560`.
Both provenance checks passed. **Do not install ops-501313 or ops-501314
for this transition.** Neither declares rc.23 for `recover-source` after
a failed fence. The earlier destination-only installation instructions
are superseded: protective controls are needed on the source first.

The Development artifact workflow now accepts an explicit
`retain_source_release` only for an exact Stable digest already authorized
by the single verified Operations predecessor. The gate rejects unrequested
or additional Stable entries and still checks both typed Development pairs.
This does not publish a Stable release. The owner manager also requires the
selected controls to authorize source recovery. Local validation: 11 gate
tests, 76 Operations tests, workflow lint, deterministic build and a local
gate with official ops-11 and all three identities passed.

**Capacity remains blocking.** The later measurement was 4,152,922,112
bytes free, 1,744,102,766 below preparation and 2,823,548,026 below the
one-copy-plus-update estimate. 36 recent anonymous dangling volumes were
observed after testing; their individual provenance was not established.
No global cleanup or deletion of those volumes was performed.

**Desktop provisioning pending.** A private, secret-free client import
was prepared under external `inspection/devlog-mcp-claude-desktop.json`
from the repository realm contract. After protection is established,
the operator imports it into realm `devlog` only if that exact ID is absent.
It is a confidential OIDC service account, client credentials only, with
`devlog-core` access-token audience; no blanket roles. Store the generated
secret separately in a new private file, preserving the old one until
verification. Core recognizes this actor and applies the existing agent
allow-list (3 of 11 projects including `devlog-ai`, 8 outside it). No
successful token issuance, allowed read or denial is inferred from configuration.

**Strict workspace pending.** At the next sampling the active source still
reported `e08ed14da97ce83d5e4dccece5fe67677d2f4c91` while remote main
was already `aefba54814e5c90b75b57074efb53a812b66d3c0`. An exact GitHub
fetch of the observed revision passed detached HEAD, origin, no alternates,
fsck and clean status checks. The pinned rc.23 Core image as UID:GID 999:999
also passed these Git checks at `/var/lib/devlog-ai/workspaces/<active-source-id>`
in isolated ephemeral storage without networking. This is staging evidence,
not the installation workspace. Recheck the authorized revision before
commissioning, preserve the old checkout, and verify the actual installed
path and authenticated `/api/v1/projects/devlog-ai/engineering-context/documentary-v1`
with `executionMode=DOCUMENTARY_STRICT` and the explicit revision.

## Signed controls checkpoint — 2026-12-18

**PARTIAL — actual preflight refused insufficient storage.** [#395](https://github.com/Hopeful117/devlog-ai/pull/395)
passed CI `50179788881` and merged at `30a527096f56476a5779914a5d6d7d5bae8980a0`.
[Run 50181616741](https://github.com/Hopeful117/devlog-ai/actions/runs/50181616741)
validated, built and attested `ops-501315` from that exact main revision.
Permanent publication was skipped. Archive
`af2b9f9c1f82e5bf82bc64ef36e7b9b43c36f12cb0bc9bdf85a75cf29279e678`,
manifest `25e008cb137d8760bcdb542f3362db98dcd075fd35e7c455b891ae11d1cb4da7`.
Both online and bundled provenance checks passed. The verified manifest
declares the actual selected ops-11 predecessor, the exact rc.23 source
and both Development pairs above. Signed owner-source checks passed against
the running installation under the observation lock. The account check
identified three possible human transfers and rejected the configured
agent. No plan, confirmation, ownership transfer or cold capture was run.

**Resume only after resolving storage, B1 and operator selection.** Use
the retained `artifacts/ops-501315` directory as `B`, after reverification.
Activate once on the source under the existing Operations lock, then verify
the selection, source identity and application selector before the owner
commands above:

```bash
O=25e008cb137d8760bcdb542f3362db98dcd075fd35e7c455b891ae11d1cb4da7
python3 -I -B "$B/verified/deploy.py" install-operations "$S" \
  "$B/devlog-operations-ops-501315.tar.gz" --bundle "$B/devlog-operations-ops-501315.sigstore.jsonl"
test "$(cat "$S/.active-operations")" = "$O" || exit 1
test "$(cat "$S/.active-release")" = 2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d || exit 1
M="$S/operations/$O"
```

Verify the restored destination inherited this exact selection before
creating the permanent policy. Use this `O` for the update commands and
Desktop pin. Do not replay the older installation block. The current
`ops-11` preparation check returned `insufficient space for the retained
backup, reconstruction and scratch` with external backup storage already
selected. Source remains active. No destination, Desktop adoption, protected
permanent update or product resumption is evidenced.

## Prerequisite resolution checkpoint — 2026-12-18

Remote `main` was rechecked at
`78bec956922b821b714d0c66f58d01b9c09f6d11`; the working branch starts from
that exact revision. Earlier integrated corrections #394–#396 and the signed
`ops-501315` remain intact.

### Historical owner identity: bounded investigation, unresolved

Read-only inspection reused the running Core and Keycloak databases, the
accepted Story 0297 owner-identity gap and recovery procedure, and the retained
migration/backup metadata. No database was restored. The active Core database
has no owner-recovery or ownership-grant history yet. `project_memberships`
has no creation timestamp or provenance column. The retained HD-IL-09
pre/post migration inventories report table counts and content digests, not
membership row values; the migration and backup descriptors contain no
per-membership identity mapping. The current Keycloak realm has no user whose
ID matches any of the three human candidates; the configured agent principal
also remains excluded.

There are limited, non-conclusive distinctions in current Core operational
records:

| Membership prefix | Read-only evidence | What it does not establish |
|---|---|---|
| `3d6acec1…` | Its orphan principal has one AI user-configuration record; no matching credential association/binding or human delegation record was found. | Who created or controlled that configuration. |
| `59fb06fb…` | Its orphan principal has an AI credential association and credential bindings. | The human identity behind them; credential material was not inspected. |
| `610f69ff…` | Its orphan principal has an AI credential association and a delegation grant involving the configured OpenCode technical actor. | Whether the grant was initiated by this operator or who controlled its human principal. |

These are account-activity clues, not reliable identity attribution. Historical
records do not permit a safe selection. Do not select or transfer any of these
memberships by inference. The operator may recognize a candidate from their
own historical account/configuration records and then confirm it locally; if
not, preserve the memberships untouched and defer owner recovery (or recover
only independently identified memberships). No identifiers beyond the
already known UUID prefixes, private data, or secrets are needed in chat.

### Freshness B1: clarified, not a blocker for want of a universal backup rule

The operator clarified that B1 sets no arbitrary numeric threshold and
requires no new production timer/configuration. Mandatory protection controls
remain; critical operations must refuse absent, stale, or unknown evidence.
Final writer cutover requires a consistent final capture after all applicable
writers are fenced, and protection evidence cannot be reused after intervening
writes invalidate its applicability. Other operations follow their own
normative contracts.

In particular, this installation's **owner-recovery** apply contract
explicitly takes fresh backup inputs, performs its cold backup and independent
verification, and verifies the original services after restart. The **writer
cutover** contract requires the final fenced capture. This does not create a
new universal cold-backup-before-every-mutation policy. The earlier request
for an additional B1 definition and the “B1 unresolved” blocker are
superseded.

### Storage: current refusal and bounded options

The official rc.23 `ops-11` read-only preflight was rerun with the external
cold-backup destination and still refused:
`insufficient space for the retained backup, reconstruction and scratch`.
The internal filesystem had about 4.13 GB free; the external custody volume
had about 187.85 GB free. External storage is suitable for the backup and
staged checkout, but does not expand Docker's internal volume-copy space.

Non-destructive Docker inspection reports `docker system df` reclaimable
figures of 10.58 GB images, 2.84 GB stopped/created containers, 83.36 GB
volumes, and 599 MB build cache. These are **not safe-to-delete estimates**:
they include unrelated projects, preserved source/recovery resources, and
volumes with unestablished ownership. Do not prune or remove them.
Builder-specific `docker buildx du` showed cache estimates of 3.67 GB for
`hdil08-36baa336`, 5.39 GB for `rehearsal-0297`, 1.94 GB for
`story0292-piscina-87cbce7`, and 4.55 GB for `default`; these are also
reclaimable cache estimates, not guaranteed filesystem gains. The builders
serve other work and the default cache includes recent DevLog builds. No
cache was pruned.

Proportionate options for the operator's disk review are: retain the already
available external volume for backup/staging; identify and explicitly approve
a specific non-production BuildKit cache/builder for targeted cleanup only
after confirming no active build depends on it; or free/extend internal
capacity by an operator-selected host-level method. Avoid all Docker-wide
pruning, volumes, images, containers, OpenCode history, and Docker relocation.
Rerun the official preflight after any operator-approved change; no
commissioning proceeds on an estimate.

### Claude Desktop identity and Keycloak contract

The prepared private JSON matches the repository's OIDC client pattern:
dedicated client ID `devlog-mcp-claude-desktop`, confidential client,
service account enabled, browser/direct-grant flows disabled, audience mapper
for `devlog-core` on access tokens only, and `fullScopeAllowed=false`. It
contains no credential. The Core actor and existing project allow-list are
the authorization boundary; the service account must not be assigned broad
realm roles or used as a human identity. The real allowed and denied reads
remain to be demonstrated after protection and provisioning.

Official [Keycloak 26.0.8 Server Administration Guide](https://www.keycloak.org/docs/26.0.8/server_admin/)
confirms confidential-client credentials, client-credentials service-account
tokens, and limiting/verifying token audiences. Its console import discussion
documents importing a SAML XML descriptor; it does not establish that this
OIDC JSON file is a supported Admin Console import format. Therefore do not
ask the operator to import it blindly. After owner protection succeeds,
operator-controlled provisioning should create/configure this one OIDC
client in realm `devlog` using the prepared values (or use Import only if the
console accepts it and its preview exactly matches them), generate and store
its own secret privately, then verify the service-account token's exact
`client_id` and `devlog-core` audience. No other client credentials,
human identity, or blanket roles are acceptable. Preserve the existing
Desktop configuration until the installation-bound launcher and
authenticated allow/deny checks pass.

### Documentary workspace refresh

The newly observed active-source revision was
`30a527096f56476a5779914a5d6d7d5bae8980a0`, an ancestor of verified remote
`main`. An exact detached checkout was fetched to external staging and passed
clean-status, origin, no-alternates and `git fsck` checks; its tree is
`9d93705a4ef9688773262c84f048fb4c673f66e7`. This remains staging, not the
installation-owned workspace. Recheck the source revision at commissioning
and prove strict authenticated documentary retrieval from the actual
installation path. No ingestion, indexing or provider-backed analysis was
performed.

**Current state:** commissioning remains blocked by insufficient internal
storage and unresolved human membership identity. The clarified B1 disposition
is no longer a blocker. No owner transfer, Keycloak client creation, human
login, writer transition, permanent activation, Desktop configuration change,
or permanent successor update was performed. Original databases and backups
remain preserved.
