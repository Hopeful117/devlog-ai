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

**Current state at this checkpoint:** the storage prerequisite is resolved;
commissioning remains blocked by the absence of a legitimate owner grant
mechanism for an already-owned project with unattributed historical owners.
The clarified B1 disposition is no longer a blocker. No owner transfer or
additive grant, Keycloak client creation, writer transition, permanent
activation, Desktop configuration change, or permanent successor update was
performed. Original and recovered databases, backups, signed Operations
artifacts, Desktop preparation and documentary staging evidence remain
preserved.

## Continuation — storage prerequisite and ownership architecture decision (2026-12-18)

The source installation and selectors were rechecked before the official
read-only `fresh-cutover preflight`: installation
`devlog-cda8c6278d8748ec`, active rc.23 manifest
`2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d`,
and ops-11 manifest
`6e2f99fcce958a36c554124e8fc3c60ac87669129b82d556bb1021cd4d496495`.
The authorized `rehearsal-0297` BuildKit cache was inspected on its named
builder: all 96 cache records were marked reclaimable, none was in use, and
the builder had been inactive since 2026-12-12. Its targeted cache-only prune
recovered exactly **5,390,000,576 bytes**. The separate rehearsal registry
volume and running containers were not removed. The other authorized builder
cache `hdil08-36baa336` was not touched.

The official source preflight then returned **PASS**:

- minimum reconstruction free bytes: `5,897,074,030`;
- source volume bytes: `1,607,777,402`;
- backup destination: the existing private external custody volume.

This is only the official preflight. It did not create a cold backup, alter the
database, establish a writer fence, or authorize cutover. Recheck capacity and
all applicable protection evidence at the next operation gate.

### Ownership architecture blocker

The current repository confirms the bounded finding: V107 reassigns identified
existing owner memberships, while V108 initial assignment refuses an already
owned project. The historical owner investigation remains inconclusive; no
orphan membership may be selected by inference. The current personal human
identity is verified, but identity alone does not authorize a new membership.

Two DevLog preanalysis invocations failed with execution errors and returned no
usable result. No same-key retry was made, and no Story Agent assistance or
DevLog synthesis is claimed. This architecture preparation was performed from
the pinned repository under the explicit task authorization. Repository
precedent for a human-approved documentary preflight exception exists in Story
0283 § “Documentary preflight — human exception”; it is not a standing waiver
and does not authorize implementation. Any implementation-time exception must
be explicit, bounded and approved if DevLog remains unavailable.

The proposed Core-owned, exact-project additive recovery, its independent
approver authority, security analysis, draft Story scope, focused acceptance
criteria and required human approvals are in the
[HD-IL-13 additive ownership decision package](hd-il-13-additive-project-ownership-decision-package.md).
That document is a proposal only. No code, migration, authorization endpoint,
Operations change, owner grant, client provisioning or installation mutation
has been performed. ADR-092 remains ACCEPTED, ADR-090 remains PROPOSED, A3 and
Freshness B1 are preserved, and global Operational Acceptance remains
suspended.

## Continuation — approved additive-ownership direction and review gates (2026-12-18)

The human approved HD-IL-13 architecture decisions D1–D10: a separate
Core-owned additive recovery operation; preservation of historical ownership;
same-human recipient/approver eligibility for a personal installation with
logically distinct proofs and explicit plan approval; temporary narrow recovery
authority; exact one-project/one-human scope; transactional, append-only,
replay-safe execution; protected source deployment; forward-only extension of
the V108 ledger without changing prior migration semantics; a new ADR and
implementation Story with only necessary normative/Operations updates; and
final human review before implementation. This does not authorize implementation,
authority provisioning, an ownership grant, source mutation, writer transfer,
Desktop adoption, or commissioning.

The direction is recorded in [ADR-093](../decisions/ADR-093.md), which remains
DRAFT pending final review and canonical acceptance. The detailed implementation
scope and acceptance proposal remain unnumbered in the
[decision package](hd-il-13-additive-project-ownership-decision-package.md).
The canonical Story registry lookup for 0298 failed with `DevLog backend is
unavailable`; no allocation, UUID, or successful registry result is claimed.
The failed Story Agent preanalysis requests were not retried.

The approved lifecycle reference checkout at
`547c5616373ee20f0c19230cd51c689870bd6556` contains relevant REQ-04 ownership
recovery and identity-preservation clauses and OW-03/05/06 workflow obligations.
The reviewed clauses do not presently require a normative REQ amendment; the
exact Operations workflow still needs a bounded implementation-specific
procedure. This reference is not present in the product checkout and its
working tree contains unrelated changes, so it must be revalidated as an
authoritative source before implementation.

Two implementation gates remain open. First, the concrete trust root and
lifecycle for the temporary narrow recovery authority—issuance, installation
binding, approval, expiry, revocation/consumption, audit, and uncertain
failure—are not established. Existing recovery encryption material is not
authorization by implication. Second, no exact signed Operations/Application
pair containing the new Core operation and migration has demonstrated
compatibility with the current source predecessor. The existing ops-501315
evidence does not establish that future compatibility.

The earlier storage prerequisite remains a point-in-time preflight PASS only.
No cold backup, database change, implementation, grant, authority provisioning,
Operations activation, writer fence/transfer, permanent activation, Desktop
provisioning, or global Operational Acceptance has occurred. ADR-092 remains
ACCEPTED, ADR-090 remains PROPOSED, ADR-089 retains its existing disposition,
A3 and Freshness B1 remain in force, and global Operational Acceptance remains
suspended. Original/recovered data, backups, signed artifacts, and staging
evidence remain preserved.

## Continuation — ADR-093 implementation and validation checkpoint (2026-12-18)

The preceding review-gate section records the pre-implementation state. The
later explicit HD-IL-13 assignment authorized implementation under the
provisional Story. ADR-093 is now accepted as a documentary human decision;
this is not a claim of a DevLog Decision registry UUID or registry transition.
The provisional Story and registry exception remain in force, and the failed
Story Agent preanalysis requests were not retried.

### Implemented and validated

- Added the forward-only V109 migration for personal operator enrollment,
  recovery authorizations, append-only lifecycle evidence, and the additive
  V108 ownership receipt extension. V107 and V108 SQL files remain unchanged.
- Added the Core-local typed operation with fresh, issuer/audience/subject-
  bound human ID-token validation, distinct proof IDs, a domain-separated
  protection attestation, exact plan confirmation, ten-minute single-use
  authorization, transactional insertion/consumption/receipt, replay
  reconciliation, and explicit revocation.
- Added the selected-Operations bridge and maintenance-mode checks. The Core
  subprocess inherits the live maintenance-lock descriptor. Authorization
  revocation remains available through the selected manager to recover an
  issued capability whose response was lost. Fresh-bootstrap enrollment and
  subsequent revocation can use the verified released-runtime path without
  requiring a historical failed-cutover journal.
- Full standalone Operations tests: **770 passed** at the prior checkpoint
  after correcting fixtures that intentionally apply/compare only through
  V108. Latest focused reruns after adding explicit revocation and
  released-bootstrap actions passed: maintenance **24 passed**, fresh-cutover
  **83 passed**. The selected-manager check uses a real child-process argv test
  (not a mocked command line) and now recognizes the exact additive subcommand;
  the final 773-test run had **772 pass and one environment failure**:
  `test_bootstrap_preparation` requires at least 5 GiB free, while the shared
  filesystem had 2.2 GiB free. No Docker resources were pruned because the
  remaining caches/volumes are not established as disposable. A subsequent
  final run remains subject to that same storage prerequisite.
- Docker-backed Core service, migration, and command tests: **13 passed** in
  the latest focused run, including operator replacement, expiry, authorization
  revocation replay, exact grant replay, rollback, concurrent duplicate apply,
  and migration append-only guards.
- The repository-wide backend `./backend/mvnw -pl backend -am clean verify -B`
  passed after updating the stale Flyway expectation to V109: **2,407 tests,
  0 failures, 0 errors, 5 skipped**, and the JaCoCo coverage gate passed.
  Existing deprecation, annotation-processing, and dynamic Mockito-agent
  warnings remain; the build completed successfully.
- The earlier Docker-backed installation-identity run remains valid:
  **54 passed**, with its legacy V108 fixture explicitly scoped through V108.

### Not commissioned / remaining acceptance evidence

No artifact pair has yet been built and independently verified against the
actual source predecessor. No application or Operations activation, operator
enrollment, ownership grant, source writer transfer, permanent activation,
actual human access/denial check, strict documentary retrieval, Claude Desktop
adoption, or protected successor update occurred. No fresh production backup
was created or restored. These are not inferred from synthetic tests.

The final standalone rerun after the real-process manager recognition fix
cannot pass its 5 GiB prerequisite in the observed 2.2 GiB filesystem state.
Backup/restore round-trip evidence, exact signed artifact compatibility, and remaining
Story acceptance criteria still require validation. ADR-092 remains ACCEPTED,
ADR-090 PROPOSED, ADR-089 retains its disposition, A3 and Freshness B1 remain
in force, and global Operational Acceptance remains suspended.

At this earlier checkpoint, the narrowly scoped exact-candidate
source-update permit/manager transition and isolated database dump/restore
round-trip had not yet been implemented. The continuation below records their
subsequent implementation and focused evidence. Commissioning remains
unperformed, and this work is not a complete or ready-to-merge Story.

## Continuation — bounded cache cleanup and recovery-gate implementation (2026-12-18)

The previously authorized second cache was inspected on the named
`hdil08-36baa336` builder before cleanup. It had been inactive since
2026-12-16 20:29 UTC; all ten retained Buildx history entries were completed or
errored and roughly 42–43 hours old. The verbose inventory contained 77 cache
records, all reclaimable and none shared. The targeted
`docker buildx prune --builder hdil08-36baa336 --all --force` reported
**3.671 GB reclaimed**. The builder, BuildKit container/configuration,
registry, installation containers, and volumes were left intact. A subsequent
builder inspection reports **0 B cache**. No default-builder or Docker-wide
prune was run.

Filesystem evidence is separate from Buildx's cache-reclaimed report. The
pre-cleanup `df -h` observation was only rounded to 2.2 G; the first exact
post-cleanup measurement was 4,295,004,160 bytes free. A later measurement
recorded 4,290,752,512 bytes free (short by 1,077,956,608 bytes against 5 GiB).
After the full standalone suite and focused backend tests, the latest observed
root/Docker free space is **2,390,495,232 bytes**, a **2,978,213,888-byte
shortfall** against 5 GiB. Free space can fluctuate while backend verification
is running. The external custody volume has 187,853,750,272 bytes free, but
does not expand Docker's internal volume-copy space.

The selected rc.23 / ops-11 **read-only official `fresh-cutover preflight`**
was rerun with a fresh, unused external backup path and the existing
permanent-personal destination path. It refused with
`insufficient space for the retained backup, reconstruction and scratch`.
No backup, target destination, source transition, or installation data was
created or changed. The 5 GiB bootstrap test was not rerun: the prerequisite is
still unmet, and it was neither lowered nor bypassed.

### AC15 and AC18 implementation/validation progress

- The selected-Operations `development-update` route now uses an exact,
  typed one-time source-transition confirmation only when no Development
  policy exists. The generated permit binds installation, exact source,
  candidate and embedded release digests, selected Operations digest,
  compatibility evidence, verified backup-set ID and confirmation digest.
  It is journaled as issued after backup verification and durably consumed
  before target staging/activation. It cannot grant permanent Development
  eligibility; a subsequent transition from an active Development source is
  refused. Existing exact predecessor, ADR-092 candidate verification,
  selected-Operations, compatibility, maintenance-lock, backup and runtime
  checks remain in the path. Post-update checks re-observe the selected
  Operations identity, retained source manifest, active target and runtime.
- Focused standalone tests passed: **58 deployment-manager**, **25
  maintenance**, **27 operation-reconciliation**, and **83 fresh-cutover**
  tests. These include an end-to-end synthetic one-time permit/journal test,
  exact-confirmation refusal, no-policy/permanent-eligibility separation, and
  preservation of an existing historical cutover journal.
- Added an isolated PostgreSQL 17 custom-format `pg_dump`/`pg_restore` test
  using separate synthetic databases for pre-operation and post-operation
  snapshots. The focused class passed **10 tests**. The round-trip verified
  installation identity, V109 schema/guard triggers, active enrollment,
  issued-versus-consumed authorization state, historical and new membership,
  receipt count, append-only receipt-event enforcement, and exact replay
  against only the isolated post-operation restore. This is database-level
  evidence; it is not a full encrypted installation restore or an operation
  against the authoritative installation.
- The complete standalone suite was rerun after these changes: **776 tests
  ran; 775 passed and one failed solely at the unchanged 5-GiB disk-space
  prerequisite** in `test_install_cli_prepare_only_with_verified_fixture_and_mocked_services`.
  The fixture invokes the real bootstrap command, which correctly refused
  because the internal filesystem was below 5 GiB. No threshold was lowered
  or bypassed. All other standalone tests passed, including the new one-time
  permit path. This is not a fully green standalone suite.
- Focused backend validation passed: **13 tests, 0 failures/errors**, covering
  the isolated PostgreSQL recovery round-trip, V109 migration/provenance
  constraints, and existing AI-user-configuration integration. The full
  backend `./backend/mvnw -pl backend -am verify -B` gate completed
  **BUILD SUCCESS**: **2,408 tests, 0 failures, 0 errors, 5 skipped**; JaCoCo
  coverage checks passed. Surefire logged that it killed the fork JVM 30
  seconds after `System.exit(0)` and emitted subsequent Testcontainers
  connection-refused/shutdown warnings, but Maven reported test results and a
  successful reactor build. Preserve those warnings as validation context;
  they did not change the reported exit status.

DevLog Story Agent preflight was attempted for this continuation but returned
an execution error with no context result. The current repository Story and
accepted ADR-093 remain the basis for this implementation; no canonical
registry identifier or DevLog acceptance is asserted. No commit, push, PR,
integration, or commissioning action has occurred.
## Continuation — PostgreSQL fixture volume leakage correction (2026-12-18)

The bounded Docker resource investigation confirmed an anonymous-volume leak in
three direct PostgreSQL fixture implementations. The PostgreSQL image declares
`/var/lib/postgresql/data` as a Docker volume; the fixtures removed containers
without `-v`, and setup/readiness failures could bypass teardown. This confirms
a leakage mechanism, not the origin of the entire anonymous-volume inventory.

- `tools/standalone/test_installation_identity.py`
- `tools/standalone/test_keycloak_provisioning_template.py`
- `tools/standalone/test_operational_rehearsal.py`

The 11 explicitly authorized `ops6-ident-*` containers were revalidated against
the exact candidate ledger immediately before removal. Each was a running
`pgvector/pgvector:pg17` fixture container with one `local` anonymous volume at
`/var/lib/postgresql/data`, no other container reference, no bind or published
port, and no active matching test/reproduction process. They were removed by
exact container name with `docker rm -f -v`. Post-removal inspection confirmed
all 11 containers and their 11 mapped anonymous volumes absent. Twenty-two
protected DevLog/Trading OS/BuildKit volume identities and metadata were
unchanged. Filesystem available bytes on `/var/lib/docker` increased from
2,385,829,888 to 2,943,512,576: **557,682,688 bytes observed**. This is actual
filesystem availability, distinct from Docker's reported per-volume estimates.
At this historical measurement, free space remained below the unchanged 5-GiB
bootstrap gate; the later exact cleanup and recovered-capacity measurement are
recorded in the continuation below.

The three fixture families now register exact-identity cleanup before
`docker run`, attach fixture/run ownership labels, verify image, labels,
anonymous local volume and sole container reference, and remove only that
container ID with `docker rm -f -v`. Cleanup is idempotent and runs through the
test framework after assertions and handled setup/readiness errors. Interpreter
exit and SIGTERM use best-effort scoped cleanup; SIGKILL, host failure and
Docker-daemon failure are not guaranteed cleanup paths. No historical orphan
cleanup was added.

Focused lifecycle validation passed: nine mocked command-level cases and two
real Docker-backed cases. The real cases confirmed the exact PostgreSQL
anonymous volume disappeared after successful startup and after an injected
readiness failure. The validation left no `devlog-fixture-cleanup-*` containers;
the exact container and volume IDs were checked in each case. Python
compilation and `git diff --check` passed. No full standalone/backend campaign
was started, and this result does not replace the previous standalone result
(775 PASS, one environmental capacity failure) or validate the other modified
HD-IL-13 code.

An independent read-only security review of the HD-IL-13 ownership
recovery, V109 controls, Operations boundary, and fixture cleanup reported PASS
with no material security issue identified. It did not execute the code or
independently verify deployed Docker-daemon/database-role permissions.

The exact 1,608-volume ledger was reconciled against the current Docker daemon:
all members still exist, are `local` anonymous volumes, have zero container
references, and resolve to the expected directory under the verified Docker
root. The privileged structural scan classified **all 1,608 as C — PostgreSQL
structure, provenance insufficient**. Each has the five PostgreSQL directory
markers and matches the marker signature of a fresh `pgvector/pgvector:pg17`
fixture created and removed through the corrected helper. Comparison of
shallow depth/type and logical-size aggregates against that reference found
240 exact matches, one depth/type-only match with different logical sizes, and
1,367 marker-only matches. These signatures do not establish per-run ownership
or prove the contents are disposable; no member meets class A or B.

The scan measured 77,689,610,240 allocated bytes summed across these volume
paths, versus the 85,774,030,000-byte Docker estimate. The allocated sum is not
claimed as independently reclaimable capacity, and it does not change the
disposition. At this inventory checkpoint no volume from this set had been
removed. The exact private
classification ledger is `/tmp/opencode/hdil13-anonymous-volume-classification.csv`;
the verified reference signature is
`/tmp/opencode/hdil13-postgres-fixture-reference-structure.json`. The grouped
cleanup approval package was **empty at that checkpoint**; no safe exact
removal set had yet been proposed without provenance and retention evidence.
The later exact conditional-authorization package and its bounded execution
are documented below.

The inspection's first attempt exposed a parser defect for Docker's
newline-separated container IDs. The script was corrected before the
successful privileged scan. The implementation is committed and pushed in PR
[#398](https://github.com/Hopeful117/devlog-ai/pull/398), whose nine CI checks
passed on head `59b80f13e7e5410e4168f71e2948cd025b1ca9c3`; it was merged at
`2bdb648e2f6a2886d54cffc4bd10c741111e6102`. At that checkpoint, filesystem
availability remained below 5 GiB, so operational cutover was suspended. The
DevLog Story Agent context lookup previously failed with a null tool error; a
bounded continuation lookup also returned a null execution error, so no DevLog
context was available for this continuation. Canonical registry reconciliation
remains pending.

## Continuation — exact 240-volume encrypted preservation (2026-12-18)

The approved preservation operation revalidated the exact cohort against the
private 1,608-volume ledger and current Docker state: 240 exact shallow
structural matches, all still class C (PostgreSQL structure, provenance
insufficient), with no current container references. The other 1,368 ledger
members were excluded. The measured allocated-byte sum for the 240 was
`9,713,381,376`; Docker's approximate per-volume estimate summed to
`9,672,000,000`. Neither figure is a claim of reclaimable capacity. No class
was changed, and structural similarity does not establish synthetic origin,
ownership, or disposability.

The cohort was recorded in a mode-0400 private manifest with SHA-256
`54961a5571b5e4c9e9cf5e353631ceeb47cb2f5c0a843e8a90b2643fcacaa581`.
The manifest, verification report, and approval-only deletion package are
encrypted on the verified external ext4 device. All 240 per-volume archives
were written directly to that device using age encryption, with tar PAX
metadata, numeric ownership, ACLs, extended attributes and sparse-file
handling retained. Each archive independently passed age authentication and
tar listing; the ciphertext SHA-256 and byte count are recorded in the private
verification report. The aggregate encrypted archive size is
`10,044,251,520` bytes. The encrypted manifest was decrypted to a hash sink
and matched the private manifest exactly. External filesystem free space after
the archives and encrypted metadata was `177,808,617,472` bytes.

One representative was restored to isolated tmpfs scratch using a
network-disabled, read-only container and compared against the authenticated
archive, including ownership, ACL and extended-attribute checks. The compare
passed; PostgreSQL was not started. The restore contained `postmaster.pid`,
which was treated only as preserved file data. The scratch contents were
cleared after verification.

The original approval-only package named the exact 240 candidates and bound
them to the manifest and per-archive hashes. At that historical point it
recorded approval as REQUIRED and deletion as NOT PERFORMED. Every member
remains class C; the package did not claim disposability or itself authorize
deletion. The later exact-cohort authorization and execution are recorded
below. No wildcard, prune, or direct Docker-root deletion was used; 1,368
excluded volumes remain untouched.

### Conditional-removal authorization and initial execution status

At the initial guard check, the operator had conditionally authorized removal
of only the exact 240-member manifest cohort, subject to complete per-volume
archive/source correspondence and fresh Docker eligibility checks. The first immediate
pre-removal guard found active Playwright processes; it stopped before creating
an execution ledger or invoking Docker volume removal. A later read-only check
still found nine Playwright-related processes and live rehearsal/test
containers. At that time **zero source volumes had been removed** and no
removal-ledger record existed. This initial refusal was later superseded by the
bounded inspection and exact removal evidence in the continuation below. The
1,368 originally excluded ledger members remain outside the authorized cohort.

The most recent internal Docker filesystem availability measurement at that
historical checkpoint was
`2,876,289,024` bytes, still below the unchanged 5-GiB commissioning
requirement at that initial check. This was a point-in-time free-space
measurement, not an estimate of reclaimable bytes; the subsequent measurement
and exact removal outcome are recorded below. Permanent destination
`/home/ludo/devlog-standalone/permanent-personal` is still absent. The
standalone adoption, protected operational sequence, Claude Desktop
interaction, and canonical DevLog registry reconciliation have not been
demonstrated; no global Operational Acceptance is claimed.

## Continuation — resolved execution guard and recovered capacity (2026-12-18)

The previously detected processes were inspected by exact PID, command, parent,
working directory, start age, and a bounded CPU sample. They were
`npm exec @playwright/mcp@latest` servers spawned by the OpenCode CLI, not
Playwright test runners. Two were idle at 0 CPU seconds over the two-second
sample; one of the previously detected servers exited during inspection. These
are independent browser MCP services; no process was terminated. Live
rehearsal containers were left running. A fresh current-container mount
reconciliation found zero references to the exact 240 approved candidates.
The earlier broad Playwright regex was a conservative temporary guard in a
one-off script, not a normative repository or Operations lock.

Before removal, the exact 240 manifest members, all 1,368 exclusions, Docker
volume identity/driver/labels/mountpoints, archive mount UUID, archive
availability and SHA-256 digests, and existing source-to-archive comparison
evidence were reconciled. Each candidate then received a fresh exact-name
identity/reference check and matching archive digest check immediately before
ordinary non-forced Docker removal. All 240 removals succeeded; none was
skipped. A private mode-0600 execution ledger records per-volume outcomes and
the post-operation reconciliation. The 240 candidate names are absent, all
1,368 excluded original volumes remain present, and the 240 encrypted archives
remain on the external device. All members retain class C; no provenance or
synthetic origin was inferred.

Measured Docker-filesystem availability changed from `2,873,356,288` bytes to
`12,586,942,464` bytes, an observed recovery of `9,713,586,176` bytes. The
5-GiB requirement is now met; this does not establish that later backup,
reconstruction, staging, or scratch requirements will fit. A post-removal audit
reauthenticated and rehashed all 240 external archives and reconfirmed all 1,368
exclusions; its later point-in-time internal free-space check was
`12,501,409,792` bytes. The official focused bootstrap preparation test passed
(1 test). The first full standalone discovery attempt exceeded its 120-second
command timeout (exit 137). A subsequent full run completed successfully:
787 tests in 429.330 seconds, `OK`. The reported
`HistoricalFlywayStageTest.test_stage_is_idempotent_on_a_repeated_run` case
also passed when rerun alone. No source activation or destination bootstrap
occurred.

### Artifact production status

The latest earlier Development candidate workflow run was run 13 at source
`ddbba248f26b1118e77a21f02e5ecde9f2135e10`, before the merged HD-IL-13
implementation on current main. It is not evidence for the current candidate.
Run 14 was dispatched against exact current `main`
`2bdb648e2f6a2886d54cffc4bd10c741111e6102`, with the verified Stable
predecessor `v0.4.0-rc.23` manifest digest
`2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d`.
Run 14 completed successfully. The exact-source Fast Validation, MCP,
frontend unit/build and SPA smoke, Maven/JaCoCo, AI Engine provider-free tests,
locked AI Engine image smoke, aggregate quality gate, and candidate
build/rehearsal/publication jobs succeeded. The operations-tooling quality
subjob was skipped by the impact classifier; Operations integrity is covered
by the separate signed Operations workflow below. The run source is exact
`main` SHA `2bdb648e2f6a2886d54cffc4bd10c741111e6102`.

The candidate was acquired and reverified locally through the repository's
candidate verifier, including its manifest, OCI payload and every required
attestation. Its manifest content identity is
`sha256:67b83597cd7c2ad135386edcc75ecaf3b69060ab4993e02b3cbdbf7a465435b6`;
the OCI manifest-package envelope is
`sha256:747d6509b0a49ea67d5032b5c4c241223b000edf0d3cf2b08d28b2922482f3b5`.
The immutable candidate payload is
`sha256:8fbe113b637e8391fa682ffad199a2e6c46053ce8d142d3ba78797d8d59060a9`.
The immutable Development image subjects are Core
`sha256:2057cda96877ddd6bb5d9763c8cf6efc54d107b71f99255ebe21756e5b897c8c`,
AI Engine
`sha256:91ab6a97ee788a20290f183ef03773b63032ff21fd862831cf48d189a6f4b632`,
and Frontend
`sha256:b406414d02d52ec47d5f0c305fee6ca8cbb8322cfba25180868f3bbd3a1d0545`.
The MCP artifact digest is
`sha256:91c36066f5bbdd4b4e096ec66f318bcb91b63530dff4a40e79f40c1fb88b4794`;
the embedded release-manifest digest is
`b0a580e6ea3028087fbebdc3bd47a89ec354579bce6df35660b370b965e6659e`.
The candidate's exact predecessor manifest is the currently selected
`v0.4.0-rc.23` digest
`2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d`.
The signed compatibility report passed the official isolated rehearsal
against that predecessor.

Development-only Operations workflow run 17
([#50358206816](https://github.com/Hopeful117/devlog-ai/actions/runs/50358206816))
was dispatched from the same exact `main` SHA, declaring the candidate/release
pair and the source installation's selected `ops-11` manifest as its supported
Operations predecessor. It failed before archive creation because the supplied
version `ops-50353398255` exceeded the repository's six-digit `ops-N` version
format. No archive was attested or published by this run.

Run 18
([#50358646118](https://github.com/Hopeful117/devlog-ai/actions/runs/50358646118))
was dispatched with valid, unused version `ops-12` and the identical
Development-only candidate/release/predecessor inputs. It completed
successfully: deterministic bundle validation, prepublication acceptance,
attestation signing, and the workflow's online/offline provenance checks all
passed. The permanent-release job was correctly skipped for this
Development-only build.

The acquired archive's SHA-256 is
`4f771912e2564a948c1ca25c71e50377e0d3d3c9f6346af6770cc705b06a1226`;
the exact `ops-12` manifest digest is
`28d3d07066e0105a2ac1c2377622f805343a2eb727f043dc1f48d1c11e2afa95`.
Its signed predicate binds those identities to repository
`Hopeful117/devlog-ai`, source and workflow SHA
`2bdb648e2f6a2886d54cffc4bd10c741111e6102`, and workflow
`.github/workflows/operations-release.yml`. The installer verifier accepted the
downloaded Sigstore bundle for the exact archive. All 24 manifest-listed files
and their digests were independently verified. The manifest declares exact
Development candidate/release pair
`67b83597cd7c2ad135386edcc75ecaf3b69060ab4993e02b3cbdbf7a465435b6` /
`b0a580e6ea3028087fbebdc3bd47a89ec354579bce6df35660b370b965e6659e`, and
its sole Operations predecessor is the actual source's selected `ops-11`
manifest `6e2f99fcce958a36c554124e8fc3c60ac87669129b82d556bb1021cd4d496495`.

The official source fresh-cutover preflight passed read-only against the
current source installation, with the current `ops-11` selected. It reported
minimum reconstruction free bytes `5,897,762,158` and source volume bytes
`1,608,006,778`; the current host capacity observation was
`12,438,433,792` bytes free. The subsequent supported `ops-11` selected-manager
`install-operations` invocation rejected `ops-12` before installation because
the predecessor's Operations manifest validator accepts only Stable string
application targets, whereas this Development-only `ops-12` manifest declares
a structured Development target. The prepublication rehearsal used current
main tooling and therefore did not establish backward compatibility with the
actual installed `ops-11` manager. No Operations selector or application
selector changed, no `ops-12` directory was installed, no fresh backup was
created, and the permanent destination remains absent. Source inspection
confirms the rejected boundary is the legacy `applicationTargets` validator;
do not bypass it by invoking an unselected manager or editing source controls.

Accordingly `ops-12` is authentic and internally valid but is **not eligible
for this source installation**. The protected Operations-selection gate is
blocked pending a supported compatibility path. No application activation,
ownership grant, writer transfer, Desktop adoption, or successor update has
occurred. Previously signed Operations evidence `ops-501315` remains
historical and does not replace a compatible exact-current-source artifact.
Canonical registry reconciliation remains unavailable; no global Operational
Acceptance is claimed.

## Exceptional installation recovery authority — concrete contract proposal (2026-12-19)

**PROPOSED — design only; not accepted architecture or implementation authority.**
Repository basis: `59b80f13e7e5410e4168f71e2948cd025b1ca9c3`. The retained
checkpoint states installation `devlog-cda8c6278d8748ec`, selected `ops-23`,
and active V109, but this design did not inspect the live installation. The
historical `ops-15`→`ops-16` edge and historical configuration continuity
remain unresolved; neither is repaired, inferred, nor reopened here.

### Executive conclusion and exact blocker

The only proportionate candidate grounded in current contracts is a
**host-rooted, human-authenticated, Core-authorized, one-time prospective
baseline ceremony**. Its initial root is not historical ownership, a
pre-existing recovery credential, backup-key possession, or IdP administration.
It is a new human architectural decision that, for this personal installation,
the combination of (a) control of the local installation execution context,
(b) fresh human authentication validated by Core against the configured issuer,
and (c) exact human confirmation of a plan bound to the exact installation is
sufficient to create *prospective* recovery authority. This combination proves
current control and authentication within the accepted host/IdP threat model;
it does not independently prove who originally owned or commissioned the
installation.

No existing record inspected establishes an earlier human-to-installation
binding or pre-established recovery credential. ADR-093 D2 already specifies
the analogous combination for operator enrollment, but expressly does not
authorize it to create a pre-enrollment exceptional authority or baseline.
That narrowly scoped normative extension, plus a Core-owned authority/receipt
implementation, is indispensable. The design is **not ready for implementation
authorization** until the human accepts the new trust assumption and ADR-093
extension. Authenticated introduction via the stated ops-23 manager is
plausible through `deploy.py:install_operations`, but exact signed successor
compatibility and a later successor are not evidenced here. This is a material
release gate, not a presumed pass.

### Applicable contracts and three authority domains

- **ADR-092 §§1–7, “Manager eligibility and activation”:** Development
  provenance is separate from Stable; eligibility, compatibility, protection,
  confirmation and activation are distinct. It confers no remote or
  operational authority.
- **ADR-093 D1–D5, D2a, “Non-authorization”:** Java Core owns domain
  authorization; operator enrollment needs exact installation, fresh
  Core-validated human token, local maintenance context and exact confirmation;
  enrollment is durable and append-only; temporary grants are exact-plan,
  short-lived, single-use; Operations supplies protection/serialization and
  cannot write domain state directly. Host/DB or IdP administration alone and
  backup keys are insufficient. No new signing-key infrastructure is
  authorized.
- **Story 0295:** encrypted consistent protection, recovery-key custody,
  authenticated verification and isolated restore are distinct from live
  authorization.
- **Story 0297 and its maintenance procedure:** exact source identity,
  protected operation, current writer, maintenance serialization and separate
  cutover authorization remain required.
- **HD-IL-13 provisional Story, “Required contracts” 1–9:** personal
  designation comes only from explicit enrollment; host control/token alone
  does not create owner rights; typed Core operation and forward-only durable
  evidence are required. That provisional Story does not approve this new
  baseline operation.

Authority levels remain non-inheriting:

1. **Exceptional Installation Recovery Authority (EIRA):** a temporary
   authorization for one baseline-establishment operation, one installation,
   one subject, one exact plan and protection evidence. It is not a permanent
   role and has no restore, deployment, maintenance-bypass, writer-transfer,
   operator-enrollment or project-membership permissions.
2. **Trusted Personal Installation Operator:** existing ADR-093 durable
   enrollment and its subsequent narrowly scoped operations. Baseline/EIRA
   does not enroll the operator.
3. **Project Owner:** project-level Core membership. Neither EIRA nor operator
   status grants it.

The same person may separately authenticate and act in these domains. This is
not independent dual-person control.

### Trust-root inventory and candidate comparison

| Candidate | What exists / proves | Current-installation result |
|---|---|---|
| A. Existing recovery authority | ADR-093 contains operator-bound recovery authorization for additive ownership, issued only after enrollment. Story 0295 backup key proves decryption capability/protection only. | No pre-enrollment authority with baseline scope is established. Reusing the ownership receipt would violate its subject and purpose. |
| B. Earlier human binding | ADR-093 specifies how a binding is created; inspected checkpoint has no established prior binding. Current IdP account control proves present authentication only. | Reject for this installation; do not infer an earlier enrollment. |
| C. Dedicated credential | No pre-established recovery credential/provisioning root is evidenced. A credential generated now proves only possession of itself. | Cannot bootstrap current legitimacy. Do not reuse backup key or add signing infrastructure. Could be separately designed for clean future installations only if its initial enrollment root is defined. |
| D. Personal recovery ceremony | ADR-093 provides reusable local maintenance, Core-validated human-token, exact-confirmation, and append-only evidence patterns. | Smallest candidate, conditional on explicit human acceptance that this is a new host-rooted prospective authority and a narrow ADR-093 extension. |
| E. External authority | No existing external recovery service or certificate infrastructure is established. | Out of scope; if indispensable, this exceeds the approved complexity boundary and recovery direction should be suspended. |

Evidence categories must not be conflated: ID token = current identity
authentication; maintenance context = local installation control; runtime and
configuration observation = current state; backup = recoverability; exact
confirmation = human intent for a stated plan; only the proposed normative
decision makes their combination eligible to authorize this exceptional
prospective operation.

### Recommended authority contract and bootstrap

**Eligible actor:** a human subject authenticated by the configured DevLog
issuer using the existing Core OIDC validation contract, acting locally through
the selected, authenticated Operations manager. An agent/service subject is
ineligible. No claim is made that this person is the historical owner.

**Authority representation:** no permanent identity role and no independently
generated signing key. Java Core creates a short-lived, random, single-use
`BASELINE_ESTABLISHMENT` authorization only after validating the exact human
proof, installation binding, read-only plan, independently verified
operation-specific protection, and explicit exact-plan confirmation. Persist
only the capability hash and bindings, with append-only issuance/consumption
events. Bind installation ID/class, issuer, human subject, operation ID,
selected Operations manifest/provenance, active Development candidate/release,
configuration observation digest/version, current runtime/storage/migration/
writer observations, protection identity, plan digest, expiry and confirmation.
Core is issuer and verifier; Operations is a typed transport/execution
coordinator, not an authority issuer. The existing Core OIDC verifier
authenticates the token; the existing signed Operations provenance verifier
authenticates the manager. The database/Core receipt verifier is authenticated
as part of the selected application runtime. All of these are inside the
explicit host/IdP trust boundary, not independent evidence against their total
compromise.

Concrete sequence:

1. **Read-only eligibility:** selected manager authenticates its own exact
   signed bundle and installation identity; confirms personal-installation
   class, selected Operations and active application identities, writer,
   storage, runtime and migration state. It records the historical gaps as
   limitations. Unknown writer, unexplained current drift, conflicting writer,
   unresolved critical operation or unsupported manager refuses. No mutation.
2. **Human authentication:** human supplies a fresh issuer/audience/subject-
   bound token; Core validates it. This proves current authentication only.
3. **Initial authority establishment:** after the human is shown the stated
   host-rooted trust limitation, Core validates local-maintenance context and
   the subject-bound token. It does not silently persist a standing EIRA.
   Initial establishment is coupled to the proposed baseline transaction;
   no separate credential-enrollment step can self-authorize. If Core cannot
   validate the human proof or exact installation, refuse.
4. **Current-state plan:** Operations builds a canonical plan including the
   versioned configuration observation and all state/protection identities.
   Human reviews the concrete plan and confirms its exact digest. Plan changes
   invalidate confirmation.
5. **Protection:** acquire fresh encrypted protection using Story 0295;
   independently verify authenticated contents and restore-check evidence in
   an isolated path. Key possession authorizes no operation. Failure refuses.
6. **Serialization and revalidation:** acquire existing maintenance lock;
   re-read/bind the plan inputs. Core revalidates token freshness, installation,
   exact plan, protection, authority eligibility and no prior baseline. Lock
   contention or changed inputs refuse.
7. **Durable intent and effect:** write the existing durable journal intent,
   then Core atomically consumes the one-time authorization and records the
   immutable baseline receipt and consumption evidence. No Operations direct
   database write. Exact replay returns the same receipt; different replay
   refuses.
8. **Reconciliation:** after interruption, reconcile journal against Core
   receipt while serialized. Do not retry an uncertain effect until the
   receipt establishes whether it committed. If neither durable intent nor
   effect exists, re-plan and obtain fresh confirmation/protection/authorization;
   never revive expired authority.
9. **Separate operator enrollment:** only after baseline is independently
   verifiable, run the existing ADR-093 enrollment operation with its own
   fresh proof, local context, protection and confirmation. Then, separately,
   ownership recovery follows ADR-093's existing subject/project/plan/
   authorization contract.

Atomic unit: Core authorization consumption plus immutable baseline receipt
and append-only event. Operations journal intent and Core outcome are
reconciled, not treated as one cross-store transaction. Exact successful replay
is idempotent; conflicting replay, repeated reset and unresolved outcome refuse.
Revocation is available only before consumption through a protected Core
transition; expiry is short-lived (proposed ten minutes, matching ADR-093 D3).

**Normative change:** a narrow ADR-093 amendment must explicitly authorize
this one pre-enrollment, personal-installation, host-rooted prospective
operation and its trust assumption, while preserving all current exclusions.
A distinct accepted decision is needed if the human prefers not to amend
ADR-093. No REQ/OW change is established as necessary by the inspected
contracts, but the canonical requirements decision register must be checked
before acceptance. No amendment is made here.

### Configuration-observation and baseline contract

Proposed versioned observation (`schemaVersion` plus canonicalizer/verifier
version) enumerates effective configuration members, source and precedence;
binds installation identity, selected Operations manifest, active candidate
and release manifests, observation time, and exact bytes/metadata semantics.
Canonicalization must define UTF-8/line endings, path ordering, JSON
normalization where applicable, symlink rejection, absent-vs-empty treatment,
and allowed file modes. Future verifiers must understand the recorded schema
and reject unknown required members rather than compare an opaque digest.

Public/non-secret members may be represented by canonical values or hashes.
Secret values must not enter ordinary receipts; hashing low-entropy secrets is
not confidentiality. Secret-member verification uses the already-required
encrypted protection to retain exact underlying bytes plus a keyed commitment
inside that protected set; ordinary baseline evidence contains only member
identifier/version and verification result. A future verifier authenticates
and decrypts through the existing protected recovery process, reproduces the
commitment, then discards plaintext. This is a proposed format, not a current
capability. Any legitimate configuration change requires a governed,
authenticated successor observation; it cannot overwrite the baseline or
rewrite historical receipts.

The immutable baseline records exact EIRA subject/issuer and authorization
reference, operation/plan, establishing manager and artifact provenance,
installation, application, configuration observation, current state,
protection, time, and explicit historical limitations. Consumers must verify
scope, integrity, current applicability and required successor chain, then
still perform their own authorization, compatibility, protection, confirmation
and writer checks. “Baseline exists, therefore allow” is prohibited.
Invalid/inapplicable if integrity fails, installation/artifact binding differs,
configuration or runtime has unexplained drift, protection cannot be verified,
required verifier version is unsupported, or operation receipt is uncertain.
It cannot establish past data integrity or absence of compromise.

### Eligibility and refusal

Eligible scope is only the exact existing personal installation. Require exact
authenticated installation and selected Operations, authenticated active
Development application, known current authoritative writer, explicit retained
historical gaps, reproducible current configuration, known runtime/storage/
migration state, fresh independently verified protection, eligible human
token, exact confirmation, and effective exclusive serialization.

Refuse managed/multi-tenant scope; wrong installation; unauthenticated or
incompatible artifact; unknown human, agent impersonation, host/IdP proof
failure; unauthorized purpose; missing/expired/revoked/consumed authority;
plan substitution or replay conflict; current configuration/runtime/storage/
migration drift; unknown/conflicting writer; invalid protection; lock failure;
missing confirmation; unresolved critical outcome; attempted ownership,
operator enrollment, restore, deployment, transfer or repeat reset. The known
historical gap is preserved as a limitation, not treated as a current critical
outcome or as permission to ignore one.

### Authenticated implementation availability

`tools/standalone/deploy.py:install_operations` (lines 772–811) verifies the
incoming Operations provenance before acquiring the maintenance lock, checks
released runtime support, then calls `operations.install` for versioned
selection. `tools/standalone/operations.py` validates a selected predecessor
against declared predecessor support (around lines 512–519). This is the
existing candidate introduction mechanism; it is not an unauthenticated local
execution path and does not inherently need operator enrollment or the future
baseline. However, the current repository contains no verified ops-24 bundle
and this design did not inspect ops-23's live selected manifest. Thus it is
**not established** that the new manager will be accepted by ops-23, that
maintenance eligibility permits this exact path, or that a subsequent
compatible successor exists. The exact signed predecessor declaration,
artifact provenance, actual ops-23 compatibility, and at least one later
successor are mandatory pre-publication gates. If they cannot be met, stop:
do not install by invoking an unselected manager, altering signed files or
bypassing continuity. This is an unresolved feasibility prerequisite, not a
reason to assume an automatic successor will solve it.

### Focused threat and failure assessment

| Threat | Control / assumption | Residual response |
|---|---|---|
| Unauthorized human claim / wrong identity | Core validates issuer, audience, subject and freshness; only local exact-installation ceremony; host/IdP are trusted boundaries. | A compromised IdP or host can impersonate; refuse identity mismatch. |
| Host access mistaken for historical ownership | Receipt explicitly labels host-rooted prospective authorization and historical unknowns. | Historical ownership remains unproven. |
| IdP admin impersonation | No claim to resist IdP compromise; exact token validation only. | Refuse invalid token; compromised trusted issuer remains residual risk. |
| Self-generated recovery credential / backup key misuse | No signing credential; backup key only protects data. | No credential bootstrap; reject as authority. |
| Agent impersonation | Human token and interactive exact confirmation; no service subject. | A compromised host can still manipulate local interaction; refuse non-human claims. |
| Wrong installation/plan/operation or replay | Core-bound installation, operation and plan; short expiry, one-use hash, atomic consumption. | Exact replay returns same receipt; conflicting replay refuses. |
| Interrupted before/after consumption; uncertain baseline | Durable intent, atomic Core receipt, serialized reconciliation. | No blind retry; reconcile first, otherwise stop. |
| State/config substituted after verification | Exact plan and observation revalidated under lock; artifact/runtime bindings. | Drift refuses; host compromise remains. |
| Historical evidence rewritten | Append-only receipt; no write path to historical journals/receipts. | No historical continuity claim. |
| Baseline used for owner/writer authority or reset | Typed operation and consumer-specific gates; no scope inheritance; one baseline only. | Refuse out-of-scope use and unexplained reset. |
| Successor misinterprets baseline | Versioned verifier contract and required consumer tests; unknown versions fail closed. | Unsupported successor refuses. |

These are proposed controls, not validated behavior. No claim is made against a
fully compromised host/DB administrator or IdP.

### Concrete implementation impact and validation

| Component | Existing responsibility | Conditional adaptation | Relative effort / validation |
|---|---|---|---|
| `tools/standalone/fresh_cutover.py` | Protected owner/cutover flows, exact confirmation and Core typed calls. | Dedicated baseline plan/authorize/apply/reconcile CLI path; no reuse of `FRESH_BOOTSTRAP` or legacy owner modes. | Medium; focused plan mutation, refusal, interruption tests. |
| `tools/standalone/maintenance.py` | Installation identity, lock, availability and runtime checks. | Bind baseline plan and revalidate under existing exclusive lock. | Low-medium; concurrency and drift tests. |
| `tools/standalone/deploy.py`, `operations.py` | Signed provenance, versioned manager install, selected predecessor validation. | Permit only authenticated compatible introduction and encode successor baseline support. | Medium; actual signed predecessor compatibility gate. |
| Java Core authorization and receipt services (ADR-093’s owning Core path) | OIDC validation, typed ownership authorization, durable operation evidence. | New EIRA type, plan validation, one-use lifecycle, immutable baseline receipt and reconciliation. | High; transaction/replay/issuer/installation tests. |
| Core persistence / forward migration | ADR-093 extends V108 ledger and adds enrollment/authorization evidence. | New distinct baseline event/receipt semantics; never edit prior migrations. | Medium-high; migration and append-only/restore tests. |
| Configuration observation module (exact current path not established in inspected excerpts) | `deploy.py:protected_configuration` currently hashes selected files, including secret paths, and is not a reproducible semantic contract. | Versioned allow-list/canonicalizer and protected secret verification. | Medium-high; canonicalization, secret non-disclosure and future-reader tests. |
| Baseline consumers | Existing continuity/eligibility logic requires authenticated evidence. | Explicitly accept prospective evidence only for prospective continuity; preserve each consumer's operation-specific gates. | Medium-high; consumer matrix and unknown-version fail-closed tests. |

No new microservice, identity provider, external trust service, signing PKI,
general trust registry or maintenance coordinator is proposed. Database schema
change and durable EIRA/baseline records are required. No identity-provider
configuration change or new cryptographic credential provisioning is
required. If Core cannot bind/validate the existing human proof without a new
identity subsystem, stop and escalate.

Smallest validation after separate implementation authorization: focused Core
issuer/subject/installation and exact-plan tests; no-token/agent/wrong-subject
negative tests; configuration canonicalization and secret-disclosure tests;
protection + maintenance integration; expiry/revocation/replay/interruption
and uncertain-outcome reconciliation tests; preservation of historical
receipts; exact signed ops-23 introduction and one later successor; then
existing complete assessment path before any artifact publication. Do not run
these tests as part of this design task. No paid VM or unrelated recovery
campaign is justified by current contracts.

### Ordering, remaining work and human decisions

Required order if later approved: **architecture decision → implementation and
isolated validation → authenticated compatible manager introduction →
separately confirmed EIRA/baseline ceremony → ordinary ADR-093 operator
enrollment → protected ownership reconciliation → separately authorized
additive ownership recovery → access proof → network/cutover gates → strict
documentary readiness → actual Claude Desktop adoption → protected recurring
Development update.** Baseline does not waive any later gate or automatically
enroll the operator.

Relative effort: normative decision is small but material; Core EIRA/receipt
and transaction semantics high; configuration observation medium-high;
Operations integration and downstream continuity medium-high; authenticated
introduction/successor unknown until exact artifacts; focused tests plus
mandatory CI medium-high. Actual baseline is a separate protected operation.
Ownership/access remains high, cutover high, Desktop adoption medium, recurring
update medium-high. The authority is a bounded cross-component extension only
if it reuses current OIDC, maintenance, protection, provenance and typed Core
patterns. External trust infrastructure would exceed the boundary and should
cause suspension of this recovery direction.

Material decisions for the human:

1. **Accept host-rooted prospective initial authority?** Recommend accept only
   with explicit acknowledgement that local installation control plus fresh
   Core-validated issuer authentication and exact confirmation authorize a new
   prospective trust boundary, but prove neither historical ownership nor
   absence of prior compromise. A compromised host administrator or IdP can
   subvert it. Affects ADR-093 D2/D2a and its explicit host/IdP boundaries.
   Alternative: reject and suspend current-installation recovery; external
   authority is outside scope.
2. **Approve distinct Core-owned EIRA and immutable baseline receipt?**
   Recommend one exact-plan-bound, short-lived, revocable-before-use,
   single-use authorization atomically consumed with its receipt; no standing
   role and no permission inheritance. Requires Core code and forward schema
   migration; affects ADR-093 D1/D3/D4/D5. Rejecting leaves no current
   pre-enrollment authorization path.
3. **Approve the versioned reproducible configuration-observation contract?**
   Recommend protected secret verification and fail-closed future
   interpretation as specified. Rejecting means the baseline cannot address
   configuration continuity safely.
4. **Require authenticated ops-23 introduction and one later compatible
   successor as hard release gates?** Recommend yes; exact compatibility is
   presently unknown and must be demonstrated, never inferred. If not feasible,
   do not publish/install the mechanism and suspend this recovery direction.

These decisions authorize no code, migration, artifact, authority enrollment,
baseline establishment, or operational mutation. The exact missing prerequisite
is human acceptance of the host-rooted trust assumption plus a normative
ADR-093 extension; actual successor compatibility is a separate evidence gate.

**No implementation, live installation access, artifact production, credential
provisioning or operational mutation occurred.** Existing worktree edits were
preserved. HD-IL-13 remains incomplete; Global Operational Acceptance remains
suspended.

## Continuation — actual Operations predecessor compatibility correction (2026-12-18)

The human explicitly approved the reviewed compatibility-gate implementation,
normal Git/PR/CI/merge integration, publication and verification of the
Operations-only bridge, exact predecessor registration, a Development-target
Operations successor, and continuous continuation through the existing
commissioning sequence. This is authorization only; none of those later
operational outcomes is inferred from approval.

The prepublication gate now validates the exact supplied predecessor archive,
official release record and Sigstore attestation before loading the manager
implementation from that authenticated archive. It exercises that predecessor
manager against the incoming Operations artifact in a disposable installation,
including wrong-predecessor and malformed-target refusals, exact Stable-target
acceptance, wrong Stable-target refusal, and preservation of the Stable
application selector. The selected incoming manager's channel-specific target
checks remain separate from the current-manager rehearsal.

The independent review's Stable-target test gap was corrected. Follow-up review
requested focused archive path tests; symlink and FIFO refusal cases were added
and passed. Validation: 788 standalone tests passed before those final focused
cases; the focused Operations suite passed 67 tests afterward, including both
archive-path cases. The final local prepublication rehearsal used the exact
authenticated `ops-11` manager and passed for a locally built Stable-target
`ops-13` bundle, Operations manifest digest
`3d172c5e035f61e8ca6d0a70c16864483488c06228c4cbe866aed034201632b6`.
The preserved signed `ops-12` Development-target artifact was still refused
by actual `ops-11` with `operations application targets are malformed`.
Prepublication evidence is not final artifact verification: `ops-13` remains
unpublished, and no final signed chain or actual-source Operations transition
has yet been demonstrated. `actionlint` and `pyflakes` were unavailable
locally; CI checks remain outstanding.

The current authoritative source remains
`/home/ludo/devlog-standalone/target-rc19-0297`, installation
`devlog-cda8c6278d8748ec`, on Stable rc.23 / Operations ops-11. No actual-source
Operations transition, protected application activation, operator enrollment,
ownership grant, writer transfer, permanent destination, or Claude Desktop
adoption has occurred in this continuation. Preserve the previous ops-12
refusal as historical evidence. Canonical DevLog registry status remains
unknown because the Story Agent returned a null execution error; do not infer
or fabricate registry identifiers/status.

## Continuation — signed Stable-target Operations bridge published (2026-12-18)

PR [#399](https://github.com/Hopeful117/devlog-ai/pull/399) merged at
`04a558cac61314677a9612759b8d246fe3d016d9`. All nine checks completed
successfully after merge; the Operations tooling validator and Fast Validation
Gate passed, and unrelated application checks were skipped by the impact
classifier.

Official Operations workflow run
[50376163016](https://github.com/Hopeful117/devlog-ai/actions/runs/50376163016)
completed successfully and published release [ops-13](https://github.com/Hopeful117/devlog-ai/releases/tag/ops-13)
from `main`. GitHub release assets list archive
`devlog-operations-ops-13.tar.gz` (SHA-256
`7c06b7372b9834840b7cb30eefac8e7104c27013b2f23ec999051cf3931dd9d1`) and its
Sigstore bundle. Downloaded archive bytes matched GitHub's displayed asset
digest; the archive contains 25 members and its Operations manifest hashes to
`e3cac561677ed83b46eef15dee9a9062c6e0258369e88de35f5054cf917580e3`.
The manifest binds Stable rc.23
`2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d` and exact
ops-11 predecessor `6e2f99fcce958a36c554124e8fc3c60ac87669129b82d556bb1021cd4d496495`.
The official workflow's prepublication, online and bundled attestation checks
all succeeded. The exact ops-13 manifest and archive digests have been added to
the supported Operations predecessor registry in a follow-up change; that
registry PR must merge before publishing a Development-target successor.

This is release-chain evidence, not installation evidence. The actual source
still requires fresh state, capacity, protection, health, writer and recovery
revalidation before any supported installation operation. No Operations
selector change, application activation, ownership operation, permanent
cutover, Desktop interaction, successor artifact, canonical DevLog registry
reconciliation, or global Operational Acceptance is asserted.

## Continuation — Development successor attested; selected-manager inventory gate (2026-12-18)

PR [#400](https://github.com/Hopeful117/devlog-ai/pull/400) merged at
`c363b9f46b9c69940ce408dd2e5e4c49606dd861` after the Operations validator,
Fast Validation Gate and final quality gate succeeded. The exact ops-13 archive
and manifest identities are now present in
`tools/operations/supported-operations-predecessors.json`.

Development-only Operations workflow
[50378403180](https://github.com/Hopeful117/devlog-ai/actions/runs/50378403180)
completed successfully on retry attempt 2. The first attempt's checkout failed
because GitHub returned HTTP 503; no bundle was produced on that attempt. The
documented failed-job rerun rebuilt the same inputs from `main` commit
`c363b9f46b9c69940ce408dd2e5e4c49606dd861`, attested the artifact, and skipped
the permanent publication job as requested. Its exact archive SHA-256 is
`b32a0a01eba977b31d401f980832a45238e07c4d24426147ec85dc8226a29124` and
Operations manifest SHA-256 is
`13fec7671abe6b9e218b460968bd5dd23625a24a12450d17b56bc920f612288f`.
The manifest declares ops-13
`e3cac561677ed83b46eef15dee9a9062c6e0258369e88de35f5054cf917580e3` as its
exact Operations predecessor, Stable rc.23
`2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d`, and the
previously verified Development pair
`67b83597cd7c2ad135386edcc75ecaf3b69060ab4993e02b3cbdbf7a465435b6` /
`b0a580e6ea3028087fbebdc3bd47a89ec354579bce6df35660b370b965e6659e`.
Downloaded workflow artifacts confirmed the archive, embedded manifest,
predicate and prepublication summary digest agreement; the prepublication gate
and official online/bundled attestation checks passed. This remains a
Development-only workflow artifact; it has no permanent tag or release.

### Actual-source bridge installation refusal

The supported installation command was invoked using the source's selected
authenticated `ops-11` manager, the published ops-13 archive and its downloaded
Sigstore bundle. The local installer verifier accepted the official
provenance/bundle before the manager then refused without selecting or
installing anything:
`operations version inventory does not match its manifest`.

Read-only reconciliation of
`/home/ludo/devlog-standalone/target-rc19-0297/operations/6e2f99fcce958a36c554124e8fc3c60ac87669129b82d556bb1021cd4d496495`
found no missing manifest-listed files and no file digest mismatch; all 23
declared files match. The directory has one undeclared extra entry,
`__pycache__`, which makes the selected manager inventory fail closed. No files
were deleted or edited. After refusal, `.active-release` remains
`2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d` and
`.active-operations` remains
`6e2f99fcce958a36c554124e8fc3c60ac87669129b82d556bb1021cd4d496495`;
installation identity remains `devlog-cda8c6278d8748ec`, and
`permanent-personal` remains absent. At the observation, `/var/lib/docker`
reported `11,992,813,568` free bytes; this is only a point-in-time measurement,
not authority to proceed past the manager refusal.

**Stop condition:** do not manually delete `__pycache__`, alter the selected
installation, use a different manager, weaken inventory verification, or retry
around this gate. Preserve the signed ops-12 refusal and all downloaded signed
artifacts. First establish a supported, provenance-preserving method to restore
the exact selected ops-11 inventory, then revalidate current state, health,
capacity, protection and recovery before any retry. No application activation,
operator enrollment, additive ownership grant, writer transfer, permanent
cutover, Desktop interaction, permanent successor release, canonical DevLog
registry reconciliation, or global Operational Acceptance is claimed. Context7
was unavailable due quota exhaustion; current GitHub CLI documentation was not
checked locally. The actual failed command used the repository's existing
selected-manager path; no new library API or configuration was introduced.

## Continuation — explicitly authorized one-time ops-11 inventory restoration (2026-12-18)

The human explicitly authorized one exceptional, cache-only integrity
remediation despite the legacy ordinary maintenance refusal, limited to
installation `devlog-cda8c6278d8748ec`, selected `ops-11`
(`6e2f99fcce958a36c554124e8fc3c60ac87669129b82d556bb1021cd4d496495`), and
historical operation `84942b15-df32-4bdb-aa2e-69298cabab4c`. The authorization
permitted moving only the identified undeclared `__pycache__` into a private
quarantine. It did not authorize changing signed manager contents, journals,
selectors, application data, or using the exception for subsequent maintenance
or Operations installation. This authorization is not ordinary maintenance
approval and is not reusable.

### Historical reconciliation and current source state

The selected manager's read-only `fresh_cutover.py reconcile` was rerun before
remediation. It reported operation
`84942b15-df32-4bdb-aa2e-69298cabab4c` as `RECONCILED_PRE_FENCE`,
`blocksNewOperation: false`, `boundaryCrossed: false`, last stage
`MAINTENANCE_LOCKED`. The retained private pre-fence receipt has the same
operation ID, binds the exact failed-journal SHA-256
`444fdd2a74675ed1bdfc208b8bf9951ffbc6e452d5b735c293c3f66fed54c3a6`, and
records `SOURCE_NEVER_FENCED`. No inference was made from the separate
successful recovery journal for operation
`d69c59bd-12b0-4db1-8be5-d8963f9647d8`.

Immediately before the move, and again while holding the existing
per-installation maintenance lock exclusively and nonblocking, the installation
identity, rc.23 and ops-11 selectors, exact journal hashes, exact receipt,
backup/destination absence, and source runtime were checked. All five
installation-labeled services were running and healthy; their container IDs
matched the retained verified deployment record. The four named installation
volume identity digests matched the source binding, including PostgreSQL.
Docker available capacity was `11,895,795,712` bytes against the unchanged
`5,896,877,422`-byte requirement. No competing installation manager process was
found and the exclusive kernel lock was obtained.

This lock provided serialization only. The legacy ordinary maintenance policy
was **not** considered approved or bypassed for subsequent work. The bounded
exception applied only while moving the exact cache entry.

### Quarantine and genuine integrity result

The cache directory was
`/home/ludo/devlog-standalone/target-rc19-0297/operations/6e2f99fcce958a36c554124e8fc3c60ac87669129b82d556bb1021cd4d496495/__pycache__`.
It contained one regular user-owned file,
`operations.cpython-312.pyc`, mode `0644`, size 35,030 bytes, SHA-256
`e2f019d966dbbadd3ebe09769055b8654d890e9aed1506be93a21d4c7f9cea6b`. Its
timestamp-based bytecode header matched the signed module's timestamp and size.
That is consistent with ordinary Python-generated bytecode; its origin is not
proven.

Only that directory was moved, without deletion, to:

`/tmp/opencode/hdil13-ops11-cache-quarantine/ops11-6e2f99fcce958a36c554124e8fc3c60ac87669129b82d556bb1021cd4d496495-pycache-20261218T213214Z-fac11c4e2cac484c8640d6f338bed266`

The quarantine is on the same filesystem, private, outside the selected
manager and protected installation inventories. Pre- and post-move evidence is
preserved alongside it in private JSON files. The cache's file digest is
unchanged.

After the move, the **unmodified** selected `ops-11` `verify_directory()` and
`classify()` both passed: selected state `SELECTED`, exact manifest digest
`6e2f99fc…`, 23 declared files, no undeclared entries. Application and
Operations selectors and all three operational journal hashes were unchanged.
No cache regenerated during the `python3 -I -B` integrity checks or subsequent
supported reconciliation. The manager's launch paths set
`sys.dont_write_bytecode`; its Operations shim and relevant Python child
invocations use `-I -B`. This establishes the prevention behavior of those
supported paths, not the historical origin of the quarantined bytecode.

### Supported reconciliation succeeded; ordinary maintenance still refuses

Using the selected manager's supported command with the actual explicit
pre-fence confirmation, the `reconcile-pre-fence` command returned
`RECONCILED_PRE_FENCE`, `sourceNeverFenced: true`,
`backupAndDestinationAbsent: true`, `noReconstructionResources: true`,
`boundaryCrossed: false`, and verified all four source volumes. No source
restore, source fence, backup creation, journal rewrite, or destination
activation occurred.

After this supported reconciliation and restored manager integrity, the
unmodified ordinary `maintenance.acquire()` was tested separately. It still
refused with:

`an unresolved fresh cutover blocks other maintenance operations`

This is the residual legacy-manager policy defect: ordinary acquisition checks
the same-operation source-recovery journal rather than honoring the validated
pre-fence receipt. The explicit exception is exhausted. It was not extended to
`ops-13` installation, application activation, or any other maintenance
operation. The cache quarantine must not be repeated or restored into the
selected manager.

Read-only deployment reconciliation now reports the exact selected `ops-11`
identity and five healthy rc.23 services; its migration fingerprint remains
`UNKNOWN`. No `ops-13` or `ops-14` transition was attempted. Application
selection remains rc.23, Operations selection remains ops-11, and the intended
permanent destination is absent. Protected activation, enrollment, ownership
recovery, writer transfer, Desktop adoption, successor update and canonical
registry reconciliation remain incomplete; global Operational Acceptance
remains suspended.

**Next mandatory gate:** the human-authorized cache-only correction restored
integrity but did not make ordinary maintenance available. Do not extend the
exception. A supported resolution of the selected ops-11 same-operation
maintenance refusal is required before installing the existing ops-13 bridge.
The DevLog Story Agent preflight again returned a null execution error; this
section records only repository and actual-source evidence.

## 2026-12-18 — Actual signed Operations chain installed; source preflight refused

**Correction to the previous next gate.** Ordinary ops-11 acquisition really
refused. It was incorrect to infer that `install-operations` would also refuse.
Signed ops-11 `maintenance.py:196–203,316–333` recognizes the real activation
manager and admits a terminal pre-fence failure through `recovery_tool_activation`.
This is distinct from ordinary maintenance and from `recover-source`. It tests
the terminal stage, not the receipt. The earlier inventory refusal occurred
*after* installation-specific admission. No bootstrap change, journal edit,
new recovery authority or further cache exception was necessary.

**Evidence precision for the previous intervention:** runtime and capacity
were sampled before the quarantine lock. The in-lock checks covered selectors,
identity, journal hashes, reconciliation, path absence, cache and the inventory
refusal. The prior successful recovery was historical continuity evidence in
the legacy observer, never same-operation recovery. The private evidence
retains the exact quarantine location.

### Operations-only procedure and results

1. Reverified all three pinned archives with their bundled GitHub attestations,
   official workflow and source digests on main, hosted runner restriction,
   exact predicates, subjects and embedded manifests. The signed ops-11
   archive was `a8f781dac5553c37031e2ed91d9b24f2904259f4d3d725b8e7eb151b02432c4d`
   from `c1c8f26f8c6c647c7689b24a39127aa45c073dfa`. The ops-13 and ops-14
   identities are the ones recorded above. No artifacts were rebuilt.
2. In a disposable installation with a synthetic terminal pre-fence journal,
   the real signed predecessor CLIs rejected lock contention, then installed
   both final archives in sequence. Replays returned `ALREADY_SELECTED`.
   The application selector and journal were unchanged. This tests activation
   admission, not receipt validation by the installer.
3. Before each real transition, check the selected manager, exact rc.23,
   deployment and historical migration status, and operation
   `84942b15-df32-4bdb-aa2e-69298cabab4c` under the observation lock. The
   receipt SHA-256 `f4668c9b6f6ffc28423f936827fae90e92714e7736fb6d540cd91c97bab7cd90`
   matched the established evidence; reconciliation returned
   `RECONCILED_PRE_FENCE`, no boundary crossing, no new-operation block.
   The bound historical backup and destination and permanent destination
   were absent. Verify live container and running identities, four volume
   identities, no external storage users, healthy services and free space.
   Save private intent before calling the selected manager. Release the
   observation lock; it is not the installer's exclusive lock.
4. Run `python3 -I -B <selected>/deploy.py install-operations <root> <archive>
   --bundle <bundle>` once per hop. The signed installer rechecks provenance,
   takes its own exclusive maintenance lock, checks pending operations,
   classifies the predecessor, verifies inventory and performs atomic selection
   and post-verification (ADR-090). The external observations are **not**
   assertions that this legacy installer repeats every live check under lock.
   On uncertainty, reconcile actual selection and inventory before any retry.
5. **INSTALLED** ops-11 → ops-13 (`e3cac561…`), then **INSTALLED** ops-13 →
   ops-14 (`13fec767…`). Both reconciled `SELECTED`, `RESTORED` restart policy,
   same `devlog-cda8c6278d8748ec` / rc.23. All three observations matched on
   protected configuration, journals, five healthy running identities and four
   volume identities; minimum free space 11,710,361,600 bytes. Exact inventory
   and Stable eligibility passed after each hop. The selected ops-14 manager
   also accepted the exact Development pair above. Intent, installer output
   and final observations are retained privately. The source remains writer.

### Protected source activation — BLOCKED

The selected ops-14 `development-preflight` with the exact candidate, private
store, new backup destination and recovery identity returned `Development
channel is not explicitly enabled for this installation`. No candidate
activation, backup or confirmation occurred. `deploy.py:128–139,2357–2388`
requires `development_policy()` during materialization before either command
can reach the missing-policy fallback. This contradicts the one-time path in
ADR-093 and the Story. Do not opt the source into permanent Development.

`UNKNOWN` is the reconciliation fallback on an observer exception, not evidence
of migration success or failure. The selected observer reported migration
history or AI schema unavailable. The signed `compose-guard` explicitly refused
`exec` for the retained cutover (`maintenance.py:837–855`); ordinary update
acquisition and backup have separate restrictions at 399–419 and 938–955.
Operations installation does not inspect or migrate the database. Application
preflight must match source fingerprint `22986d55ebb634b2fb01e726b6656ab4caa01492a55b3b19a057e715bc7f668f`
and post-migration must match `15f1b7608f360da813d5bc0d9cff33d5b8c98415e01131ceee9cd84bea7db6b3`.
Neither is an observed value here. Permanent cutover separately validates
actual image migrations against restored history. Signed `fresh_cutover.py:2264–2286`
requires V108 before and after validation, incompatible with the candidate's
V109. Resolve these signed application-path contracts before source mutation;
do not unlock generic Compose or substitute an older ledger.

Enrollment, ownership, access checks, permanent cutover, strict readiness,
Desktop adoption and successor demonstration remain unexecuted. The targeted
DevLog activation-policy request returned a null execution error; registry
status remains unknown. Global Operational Acceptance remains suspended.

## Contract alignment after the signed ops-14 refusal

The approved correction retains the exact candidate and release recorded
above. The Development Core image at
`sha256:2057cda96877ddd6bb5d9763c8cf6efc54d107b71f99255ebe21756e5b897c8c`
was acquired by digest. Reading its JAR using the historical migration
inspector produced all 109 repository migration checksums, including V109
`-1425619701`. This is image evidence, not the live database fingerprint.

* **Eligibility.** The selected manager can materialize the one named pair
  for preflight only after verifying the original reconciled source, absent
  policy and selected targets. It rechecks eligibility under lock. A malformed
  policy cannot fall back to a transition. The existing challenge and fresh
  verified protection precede permit issuance. Consumption is journaled at
  `STAGING_TARGET`. The consumed receipt is retained separately from the
  mutable journal excluded by backup. It cannot authorize another transition.
* **Observation.** The restricted path checks the retained operation, digest,
  receipt, original installation, volumes, image and service identities under
  observation or maintenance serialization. It executes only the fixed Flyway
  history aggregation and isolated AI schema reader against pinned container
  IDs. No generic Compose `exec` admission is added. Reconciliation retains
  `UNKNOWN` on failure. The update manager's backup, pull, creation, startup
  and pre-migration recovery operations have distinct journal stages.
* **Recovery.** The protected V109 release must match its authenticated
  candidate, successful transition and re-observed deployment. After
  recreation use its verified container IDs and the historical volume
  identities. Fresh preparation checks migration evidence again under lock.
  Validation compares restored Flyway history to the actual Core image
  before and after startup and checks the restored fingerprint. V109 has
  distinct handoff evidence; V108 records keep their original interpretation.
* **Destination.** Preservation of the consumed source receipt is separate
  from granting destination eligibility. The reconstructed Desktop and
  predecessor path requires the completed local binding, exact volumes and
  explicit `PERMANENT_PERSONAL` policy. Later deployments use their own
  verified operation records.
* **Distribution.** `ops-14` has no public release. The Development-only
  workflow retrieves its bundle and attestation from run `50378403180`;
  the predecessor gate verifies the registered archive and manifest, workflow
  signature and exact predicate before loading the manager. The two artifacts
  were independently downloaded and the actual predecessor accepted the
  unsigned rehearsal archive and rejected the wrong predecessor and malformed
  target. This does not establish a signed successor.

### Isolated contract rehearsal, 2026-12-19

The local, unsigned rehearsal manifest
`25ce43d54568b4f919fc2fb801aae2db0108cc9f0f2bbf88ce07598c698b4b88`
ran on synthetic `devlog-c662c2f4c0964f6c` using rc.23 and the authenticated
candidate. The installed CLI observed source fingerprint
`22986d55ebb634b2fb01e726b6656ab4caa01492a55b3b19a057e715bc7f668f`,
completed protected activation without a permanent policy, and reconciled
`15f1b7608f360da813d5bc0d9cff33d5b8c98415e01131ceee9cd84bea7db6b3`.
Restart-policy replay and retained release provenance passed. The ordinary
Compose stop attempt in an earlier fixture was refused as required. The
offline recovery test stopped only its own verified fixture container IDs.

The initial restore rejected zero padding at the authenticated tar boundary.
Both passes now drain the same buffered reader and reject nonzero trailing
data, additional members and failed authenticated EOF. The subsequent
105-payload encrypted backup `2dc0a379-e0e0-45ca-8601-1c27d6e6bd23`
restored to `dlrestore-1e454291991a43f7` with identical catalog and row
counts, exact installation identity, least-privileged roles, one decryptable
fixture credential, healthy services and blocked external networking. The
consumed receipt was byte-identical; the mutable deployment journal was absent.
The disposable projects were removed and checked for residual resources.

The host rejected automatic network creation with `all predefined address
pools have been fully subnetted`. The rehearsal used explicit private
non-overlapping subnets only in the isolated fixture. The official recovery
and subsequent operational network creation still require available Docker
address space before fencing. No existing network was reclaimed. These
results are not human authentication, ownership, a writer transfer or
observations of the authoritative database. Operational Acceptance is suspended.

### Official ops-15 installation and authoritative preflight, 2026-12-19

[PR #404](https://github.com/Hopeful117/devlog-ai/pull/404) merged at
`96df250d904a6da7fa9cd5b84994f32ec83ba522` after all nine CI checks passed.
[Run 50469820512](https://github.com/Hopeful117/devlog-ai/actions/runs/50469820512)
built and attested Development-only `ops-15` from that exact main revision.
Permanent publication was skipped. Independent verification matched the
workflow, source revision, predicate, archive, 24 inventory entries, exact
ops-14 predecessor, retained rc.23 and the single Development pair.

- Archive SHA-256: `582a8b2a14752f56589569e824db8d8bc11f10bac486456f77988ab0fd9f4520`.
- Operations manifest SHA-256: `89e08cd29a74962ab63107e74afafce0ec122874d590957b7f8b2dc1e9394aca`.
- Signed CLI rehearsal: competing lock refused, `INSTALLED`, then
  `ALREADY_SELECTED`; the application and terminal journal remained intact.
- Actual `devlog-cda8c6278d8748ec`: after durable intent and current-state
  checks, the selected ops-14 manager installed the authenticated successor.
  Reconciliation returned `SELECTED`. Five healthy services, four volume
  identities, protected configuration, historical journals, receipt and
  original writer matched the pre-install observation. More than 5 GiB
  remained free. The application is still Stable rc.23.
- Both installed `development-preflight` and `reconcile` independently read
  `22986d55ebb634b2fb01e726b6656ab4caa01492a55b3b19a057e715bc7f668f`
  on the actual source. The earlier `UNKNOWN` is superseded by this live
  observation. The candidate was `COMPATIBLE`, backup readiness `VERIFIED`,
  permit `REQUIRED_AFTER_CONFIRMATION_AND_VERIFIED_BACKUP`. The protection
  path was still unused and journals unchanged after preflight.

Resume by checking current identities, serialization, free space and unused
protection path again. The operator must supply the exact one-time challenge
before the protected update can stop services. There is no live V109
observation, permit, ownership grant, writer transfer or Desktop proof yet.
Resolve Docker network capacity before fresh preparation. Operational
Acceptance remains suspended.

### Protected source activation and ownership boundary, 2026-12-19

After [PR #405](https://github.com/Hopeful117/devlog-ai/pull/405), the
operator supplied the exact one-time confirmation naming the original
installation, rc.23, candidate, release and ops-15 manifest. The revalidated
preflight matched the prior compatible plan. Current source, free space,
absence of a permanent designation and unused protection path were checked,
and intent persisted before invoking the installed manager.

* Source operation `59f68331f24d45618933b6c18f47ab11` completed
  `SUCCEEDED` / `VERIFIED`, migration `SUCCEEDED`, restart policy `RESTORED`.
  The encrypted rc.23 protection set `386fabce-a727-4470-b141-14154135d78c`
  was independently verified; archive SHA-256
  `d25082e362b87f58491957bf24c136bc2249a2e4dd57e23d836e165f031e3e84`.
* The journaled permit was `CONSUMED`, with matching confirmation digest,
  permit digest, exact deployment and verified backup-set ID. The retained
  receipt matched the completed journal byte-for-byte, SHA-256
  `22127081d19b61cf241e234b19277d8a7d6415dfda611abf1efa557dc7ccb66c`.
  No permanent Development policy was created.
* Installed reconciliation verified the exact candidate and release, with
  `runtimeIdentityMatchesJournal: true`. The live observed fingerprint is
  `15f1b7608f360da813d5bc0d9cff33d5b8c98415e01131ceee9cd84bea7db6b3`.
  All five services were healthy with restored restart policies. The four
  volume identities, protected configuration, historical migration, cutover
  and recovery journals and pre-fence receipt matched the pre-update checks.
  The original installation remains the sole writer; no destination exists.

**Next gate:** selected ops-15 `fresh-cutover additive-owner-recovery
reconcile` for the retained pre-fence operation returned `Core refused the
protected personal ownership operation`. This is not a `NOT_FOUND` result.
The installed manager passes `[reconcile, installation, operation]` to
`compose.sh`, which inserts the installation again. Core requires exactly
`[personal-project-owner, reconcile, installation, operation]`. The same
duplication affects enrollment and the other typed modes. The wrapper
suppresses subprocess diagnostics, so the argument mismatch is proven but
other refusal causes cannot be excluded. No enrollment, authorization,
grant or human identity proof was attempted.

Do not replay activation or rewrite the receipt. A further tooling change
must preserve ops-15 as the exact activation authority. Both
`transition_deployment` and the reconstructed Desktop selection currently
require equality with the selected Operations digest. Installing a different
manager alone cannot satisfy that contract. Resolve the bounded successor
authority and test the actual manager → Compose → Core path before enrollment.
Network capacity remains a separate prerequisite before fencing. Global
Operational Acceptance remains suspended.

### Bounded ownership, network, and successor-continuity implementation, 2026-12-19

Work resumed in isolated worktree `/tmp/opencode/hdil13-v109`, branch
`hdil13-ops16-continuity`, based on `97b05f45`. The original `ops-15` activation
receipt and active V109 application were read and verified without mutation:
operation `59f68331f24d45618933b6c18f47ab11`, activation Operations manifest
`89e08cd29a74962ab63107e74afafce0ec122874d590957b7f8b2dc1e9394aca`, and
current selected Operations manifest still the same digest. No successor was
installed or inferred.

The bounded implementation addresses three observed gaps:

- `compose.sh` validates the Operations-supplied installation ID and forwards
  the typed Core ownership arguments without inserting a duplicate identity.
  The wrapper argv tests cover accepted, wrong, and missing installation IDs.
- When Docker's automatic address pools are exhausted, bootstrap selects an
  installation-specific `/28` after observing existing Docker IPAM and host
  routes. It creates only the named installation network with that explicit
  subnet, records a private Compose override, and verifies the same subnet
  through recovery and operational transitions. It does not alter daemon
  pools or reclaim existing networks. A live isolated fixture network was
  created at `10.253.240.0/28`, checked for exact identity/subnet and no
  endpoints, then removed by its exact ID; absence after removal was verified.
- Operations successors targeting the active Development application retain
  their exact archive and attestation bundle and journal an
  installation-bound transition. Verification requires an exact predecessor
  chain to the original V109 activation manager, valid signed successor
  artifacts, installed inventory equality, successful installation evidence,
  unchanged application/runtime identities, and the unchanged original source
  activation receipt. Desktop selection and fresh-cutover eligibility use the
  same continuity check; V109 is not reactivated.

Focused validation passed: 63 deployment-manager tests, 85
bootstrap/historical-workflow tests, 165 fresh-cutover/Operations/acquisition
tests, and 4 Desktop-selection tests. Python compilation, Bash syntax checks,
and `git diff --check` passed. A read-only live continuity check found zero
successors and confirmed selection still equals the original activation
manager. Independent security review reported PASS with no material issue
identified. The independent engineering review found one changed-bundle retry
gap; that was corrected and regression-tested, and the reviewer confirmed the
targeted finding resolved. Changes remain uncommitted.

DevLog Story Agent context retrieval again failed with an execution error and
provided no context; the prior failed lookup was not retried identically.
These results are repository/runtime evidence only. No Operations successor
artifact has been published or installed, and no ownership enrollment/grant,
writer transfer, permanent destination, Desktop interaction, or recurring
update has occurred. Strict documentary readiness remains blocked; human
commissioning and global Operational Acceptance remain incomplete.

The independent engineering review subsequently identified a retry-integrity
gap: an `INSTALLING` retry checked the retained attestation bundle but did not
bind the incoming bundle to that recorded identity. The retry now requires the
incoming bundle SHA-256 to equal the transition intent before installation, and
a regression test proves a changed bundle is refused. Deployment-manager tests
now pass **64 tests**, including the new case; a combined deployment,
fresh-cutover and Operations run passed **229 tests**. The reviewer confirmed
the targeted finding resolved and noted that the regression exercises the
shared retry guard directly rather than invoking the entire install flow; the
install path calls that guard before installation. No operational state
changed while correcting or testing it.

PR #407's required CI then failed in the Fast Validation Gate: its summary
reported 799 tests, 4 errors, and 47 skipped. The local gate reproduced the
failure with 802 tests and 4 errors. Direct verbose discovery identified two
historical-migration fixtures, each represented twice among the error reports,
that did not write the new prepared-network record before invoking target start
or Keycloak import. Both fixtures now record the expected installation-owned
`/28`, and
the two failing tests plus the complete `test_historical_migration` module
(92 tests) pass locally. The complete Fast Validation Gate has been started
again and passed: **802 tests, 0 failures/errors**. Local candidate identity:
`449f776043a29a5441a9a455f0416a116b7147742905e47573964ceaf34a8d32`. This local
validation evidence is not CI or release attestation. The correction was
committed as `45228543dc263bc96c96444ddb8f151f54993a2b`, pushed to PR #407, and
validated by all nine required checks in run `50480370903`. PR #407 merged to
main as `aed4c1728dc06a9cca7a81601dfff914033d8918`. No production or Docker
installation state changed during this validation.

### Post-merge successor-distribution gate

The authenticated ops-15 archive and attestation were reacquired from the
original successful Development-only run `50469820512`. The archive digest
`582a8b2a14752f56589569e824db8d8bc11f10bac486456f77988ab0fd9f4520` and
manifest digest `89e08cd29a74962ab63107e74afafce0ec122874d590957b7f8b2dc1e9394aca`
match the recorded evidence; `gh attestation verify` succeeded with the exact
operations-release workflow, source ref and source/workflow digest
`96df250d904a6da7fa9cd5b84994f32ec83ba522`, the required predicate, and
hosted-runner restriction.

Repository inspection exposed a required distribution gap before an ops-16
successor can be produced: ops-15 is Development-only, so it has no public
release for the normal predecessor fetch path, and neither the exact ops-15
manifest/archive pair nor its originating run is recognized by the operations
predecessor registry/workflow. The successor workflow must acquire and verify
these exact original run artifacts, with no rebuild or repeat activation.
The current follow-up change adds only this exact predecessor identity and
original signed-run acquisition path. Focused predecessor-resolution and
workflow-binding tests pass. All 68 Operations tests passed before a final
assertion was added to the predecessor test; that test was rerun and passed.
With the workflow-pinned `actionlint` installed in an isolated temporary
environment, Operations integrity passed: workflow lint and deterministic
bundle check. A local, unsigned ops-16 rehearsal archive
(`f2f683d41d1472ce346c0fde9c741167cd1c55c4ef4587a998bceccd3a3e824b`,
manifest `86d4fd8c96e633ab19b14a9235c526fb386c3aaef68cddff4b16c5c6055765ff`)
passed the full disposable prepublication gate against authenticated ops-15,
preserving the exact Stable and Development application target set. It is not
the official release artifact. PR #408 passed its required checks and merged
to `main` as `2dc334be505b6da511594f88b20cf6283e2b428f`; the complete Fast
Validation Gate's test command passed 803 tests locally, but its local evidence
record remained `BLOCKED`: the scoped candidate identity changed during the
check, so exact-subject proof was unavailable (`sourceStable: false`). The
official PR Fast Validation Gate passed.

The official Development-only ops-16 release was dispatched as run
`50483173710` from that merge. Its hosted prepublication gate passed, naming
ops-15 manifest `89e08cd29a74962ab63107e74afafce0ec122874d590957b7f8b2dc1e9394aca`
as exact predecessor and retaining Stable rc.23 plus the same Development
target. The official archive SHA-256 is
`e1b5b10637127ebf8868c1e52a25c4fc2961521eaa22fa0178624aba44ff657a`;
manifest SHA-256 is
`c83b8e32232ff9b8d3bb66a381c093add254f62b6a2a2668bc3ccf0727a3f81a`.
`gh attestation verify` succeeded against the exact hosted
`operations-release.yml` workflow, `main` source/workflow digest, predicate,
and hosted-runner policy. The selected ops-15 manager installed this official
bundle successfully; the selected Operations digest is now ops-16, while the
active application remains rc.23 and the live V109 fingerprint and services
remain unchanged.

**Mandatory continuity blocker:** the installed ops-15 manager predates the
transition-journal implementation in ops-16. Consequently it installed the
authenticated successor without creating the installation-bound
`.operations-transition-history/<ops-16-manifest>/transition.json` record or
retaining its archive/bundle under that history. Read-only ops-16 continuity
verification therefore fails with `Operations transition evidence is
unavailable`, and the protected additive-owner reconciliation is blocked with
`V109 Operations successor continuity is not established`. This is not a
missing-activation or application-health failure: the original V109 activation
receipt and active application are unchanged, and the installation reconciles
with healthy services. Do not fabricate retrospective transition evidence,
repeat activation, or enroll/grant an owner. A governed recovery path is
required to bridge the first successor installed by a predecessor that cannot
write the new journal. No enrollment, authorization, grant, destination
creation, writer transfer, Desktop session, or recurring update occurred.
DevLog Story Agent retrieval previously failed twice with
`Error invoking method: execute null`; canonical registry status remains
unknown. Global Operational Acceptance remains suspended.

### Exact first-edge retrospective recovery implementation

The scoped recovery change is on branch
`hdil13-first-ops-transition-recovery`, based on `01febc8d47400f25355217276195641a81fca1b2`.
It adds a one-installation, exact-identity retrospective bridge for the
authenticated ops-15→ops-16 edge only. The bridge verifies the original V109
activation bytes, both recovered and installed Operations inventories and
attestations, the exact Development target, current source/runtime identity, and
an explicit edge-specific operator confirmation. It does not weaken the
ordinary missing-transition failure or authorize application activation,
migration, ownership, enrollment, writer transfer, or cutover.

The resulting reconciliation is deliberately not represented as a
contemporaneous transition journal. It records the known installer-result
fields as a canonicalized projection of the operator-session output and
explicitly marks the raw output, event time, historical runtime/migration
snapshot, and install-time attestation-bundle digest as unavailable. Current
runtime evidence is separately timestamped. No source reconciliation has been
executed, and no ownership or cutover action has occurred.

Validation evidence for this revision: the standalone suite passed 812 tests
before the final evidence-label edits; after those edits, the focused
continuity tests passed (12) and Operations tests passed (69). Python
compilation, predecessor JSON validation, and `git diff --check` passed.
These results are local evidence only; mandatory CI must validate the exact
integrated revision before the governed source reconciliation can proceed.
Global Operational Acceptance remains suspended.

## Human-approved suspension of Installation & Lifecycle — 2026-12-21

The human approved suspension of the entire operational epic after reviewing
the remaining-work assessment in the preceding work checkpoint. The rationale
is substantial remaining effort, low estimation confidence, unresolved
integration risks, and opportunity cost for product development. Agent Response
Reliability is now the primary development priority. This entry records the
decision only; it is not operational acceptance, completion, cancellation, or
a waiver, and it authorizes no operational implementation, validation campaign,
artifact publication, or installation change.

The existing lifecycle dispositions remain unchanged: Phases 06–08 retain
their scope-limited accepted/completed status and exceptions; Phase 09 / Story
0297 remains `IN_PROGRESS`; Phase 10 and the epic closure gate remain
outstanding; global Operational Acceptance remains suspended. HD-IL-13 remains
provisional and unaccepted. PR #418 remains open and unmerged at
`6c2ae136bc8a3e31e7b80da2183d9a7fa44d446b`. Its nine successful CI checks are
not operational evidence. AC33 remains an unresolved merge blocker; AC34
remains an unresolved publication blocker. The isolated operation
`dcbad391a67249b99c451304d32b6274` remains `UNKNOWN` at `TARGET_SELECTED`;
encrypted backup `8c3423d5-878c-4402-bd7a-0a83ec833673` was independently
verified. No successor consumption, publication, commissioning, or global
acceptance is claimed.

Preserve PR #418 and its branch/commit, the unmerged V110/EIRA/D8/Operations
implementation, authoritative installation and its data/identities/
configuration/backups, isolated fixture and journal, verified backup, and
unrelated worktree modifications. Do not merge, publish, delete the branch,
modify either installation, or resume operational work under this decision.
Existing security, provenance, authentication, protection, reconciliation and
single-writer requirements remain mandatory.

Canonical DevLog registry reconciliation for the provisional HD-IL-13 Story
remains unresolved: bounded Story Agent requests failed with execution errors,
so no registry identifier or lifecycle transition is inferred.

The 2026-12-21 assessment estimates, with low confidence, 4–7 active days
optimistically (2–4 weeks realistically) for a minimum useful workflow on the
existing installation, 8–15 days (3–6 weeks) for HD-IL-13, and 20–35 days
(6–12 weeks) for full epic closure; artifact/CI and human-gate elapsed time is
additional. A fresh standalone route is only a possible non-equivalent
alternative and does not establish continuity with current data or identity.
Any future resumption must first reassess actual product needs across personal
development/daily use, reliable installation/update, historical recovery/
migration, and external-user distribution/production acceptance. That future
reassessment is not authorization to weaken or remove current requirements and
is not performed here.

## 2026-12-21 — Resumption, V110 checkpoint, and AC33 coverage

The human resumed HD-IL-13 (see the Story and roadmap resumption sections).
This section records the read-only checkpoint, the V110 fixture finding, and the
AC33 coverage mapping. It is not validation or acceptance.

- **Authoritative installation:** Flyway V109 (success); no V110. Active application
  is the Development candidate `67b83597…` (V109 build, digest `2057cda9…`). Selected
  Operations is ops-23 (`c04577…`), with transition records ops-17 through ops-23
  SUCCEEDED and no ops-16 transition record. The earlier "ops-15 activated, ops-16
  installed" handover is stale.
- **V110 fixture:** operation `dcbad391…` remains `TARGET_SELECTED` / `UNKNOWN`. The
  pinned candidate's core `2057cda9…` contains V109 only (source `2bdb648e`, PR #398).
  V110 exists only in PR #418 head `6c2ae136`. The fixture's substituted local
  rehearsal image contains V110 but has no registry digest, so the existing
  verification rule correctly refuses it. No retry, no push, no activation.
- **PR #418 head `6c2ae136bc8a3e31e7b80da2183d9a7fa44d446b`:** nine required check
  runs are attached to this exact head (run `50667530547`, `pull_request`, SUCCESS).
- **AC33:** coverage matrix recorded in the Story. Gaps G1 (Core ownership consumer
  does not verify successor continuity to the selected manager) and G2 (current
  application applicability is not bound in Core) remain open and require a human
  decision. One unsupported-schema refusal regression test was added. AC33 is not
  satisfied. AC34 is not claimed.
- **Canonical registry:** HD-IL-13 status remains UNKNOWN.
- **Unresolved, not diagnosed here:** frontend 401 and MCP 404 operational
  observations.
