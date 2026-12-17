# HD-IL-09 — Isolated Real-Data Recovery

**Disposition:** The specifically authorized HD-PVV-04 custom-format PostgreSQL
backup was restored to a new, isolated PostgreSQL 17 destination. The recovered
database passed V105 and V108 validation, preservation, role-boundary, and
append-only checks. A temporary provider-free Core runtime and the retained
candidate MCP JAR demonstrated authenticated read access to the recovered
project context. The destination is stopped and retained outside the repository.

**Human disposition:** HD-IL-09 is accepted only within those demonstrated,
bounded recovery and read-access objectives and their stated evidence limits.
This does not accept the unresolved strict documentary request, establish
freshness or full engineering-context retrieval, promote local artifacts,
authorize restarting or integrating the retained destination, establish
permanent-installation compatibility, or grant Story or Operational Acceptance.

This remains bounded recovery evidence, not production readiness, installation
or lifecycle acceptance, freshness certification, product-value evidence, MCP
client adoption, or authorization to restart the retained destination. The
human disposition accepts only the demonstrated scope stated above.

## Scope and governance

- Worktree: `/home/ludo/workspace/devlog-ai-product-ops-integration`
- Branch: `reconcile/product-operations-integration`
- HEAD: `c667f2aad9e270079aa068fa097047e1adb6a2b6`
- Preserved product baseline: `90e5f0edd6985652aa4cfce70fcdc3e7f3be21a1`
- Preserved lifecycle evidence baseline: `547c5616373ee20f0c19230cd51c689870bd6556`
- Governing recovery and migration context: Stories 0295 and 0297, the
  existing HD-IL-08 checkpoint, and the bounded HD-PVV-04 / HD-IL-06 records
  in the product-resumption worktree.
- DevLog context preflight: `devlog_story_agent` was attempted with a stable
  idempotency key and bounded files/question; it returned
  `Error invoking method: execute null`. No task/snapshot identity or fresh
  DevLog context was obtained. This report therefore distinguishes current
  repository evidence from the historical records cited above.
- The existing untracked HD-IL-08 report was preserved and minimally updated.
  No source, test, configuration, client configuration, or original database
  files were changed. No commit, push, publication, synchronization, indexing,
  provider call, or pilot action occurred.

## Backup identity and recovery artifacts

Protected subject:
`/home/ludo/backups/devlog-ai/hd-pvv04-20261216T152716Z/`

Final read-only hashes matched the HD-PVV-04 record:

| File | Bytes | SHA-256 |
|---|---:|---|
| `devlog_ai.pgdump` | 313,209,813 | `57c90066707c3b826c868039f67a691155a4067c8fe4eadada9f5b05ef6157de` |
| `globals.sql` | 667 | `0698ec182dfc6c5b10cd0919c77334a0e30d87aa5c50c36d8ec5ce9a0418458e` |

The source directory remained mode `0700`; both original files remained mode
`0600`. The dump was mounted read-only and remained byte-identical at the
final check. PostgreSQL 17.12 recognized the custom archive, read all 417
active TOC entries (15 comment lines were also present), and completed a full
non-restoring `pg_restore --exit-on-error --file=/dev/null` read. The prior
HD-PVV-04 note says “421 TOC entries (417 parsed entries)”; this run’s observed
active count and the historical wording discrepancy are both retained in the
external evidence rather than silently reconciled.

`globals.sql` was inspected without executing it. Its sole `devlog` role
definition carries superuser and other cluster-level privileges. No source
role definition or source password was replayed or reused.

The selected Core subject is the retained, locally built candidate from exact
source revision `c667f2aad9e270079aa068fa097047e1adb6a2b6`. Its OCI manifest
digest is `sha256:13abaa88172ace075e912bb2e7e3588f19498234e42e0b91ac532fb618d324be`;
its config digest is
`sha256:cb9afee8dc698b4464935fd72ad95b02d1229bb15f1949bd4b6fc1491548577f`.
The OCI labels, retained BuildKit metadata, exact-commit build contexts, and
embedded Core JAR agree on `c667f2a`. The earlier reported `36baa336` label
was a transcription of the isolated Buildx builder name, not the OCI revision
label. The embedded Core JAR SHA-256 is
`d970e50390ffc4cbfc9d2807422bb130eb9e969da4b1c6566cf526096884cdb4`.
The candidate MCP JAR SHA-256 is
`9e6b7bb2549ef44790b4bf706a3a8e597209b9f1a97d5e890cc0e6fbb74d0ad0`.
These remain `UNTRUSTED_LOCAL`, not official or signed release artifacts.

## Isolated destination and restore

- PostgreSQL image:
  `pgvector/pgvector:pg17@sha256:0a547a6067fdea4eec4cfb0887c4ddae2e91b1932cecc071541c14ee318312ce`
  (image ID `sha256:8bce63b3aa8181e9c040468016e7df9c82fb9400c40df9e731752bed2965d8ef`,
  PostgreSQL 17.12, Linux/amd64).
- Destination container: `hdil09-c667f2aa-postgres-v105`,
  ID `8c19f929467b6a9aee1c721568911f69d6337f65d5c1c8994dccdec4b4e8570a`.
- Private internal network: `hdil09-c667f2aa-isolated`,
  ID `dc9be0ead227f3241c0ff19675bb49223e141af6a0958a7886cfcf30e78615bc`,
  subnet `10.254.0.0/28`. It has no published ports and no endpoints while the
  destination is stopped.
- Database storage is a new external-filesystem bind directory:
  `/media/ludo/37309917-1b12-47ed-8d7d-c38960fc45f6/devlog-hd-il09/hd-il-09-20261216/postgres-data`.
  The stopped data directory occupies approximately 1.5 GiB. It is not a
  Docker volume on the nearly full root filesystem.
- Root filesystem was read-only; restart policy was `no`; backup and globals
  mounts were read-only. The first default Docker network allocation failed
  because its address pools were exhausted; route inspection found a free
  non-overlapping `/28`, and only the explicitly labeled internal network was
  then created.

The destination bootstrap role is `hdil09_bootstrap`. The database application
role `devlog` was created independently as `LOGIN`, `NOSUPERUSER`,
`NOCREATEDB`, `NOCREATEROLE`, `NOREPLICATION`, and `NOBYPASSRLS`. It owns
`devlog_ai` and the restored database objects, but is not a member of the
bootstrap role. The `vector` extension (0.8.7) was installed by the destination
bootstrap role.

The restore used `--no-owner --no-acl --exit-on-error`, connecting as the
destination `devlog` role. Only the dump’s `EXTENSION vector` and its extension
comment entries were excluded because the extension was preinstalled on the
destination. The restore completed without error. The original source
database/storage was never started, mounted, connected, or queried.

## Migration, preservation, and security results

Before Core startup, the restored Flyway history contained 105 distinct,
successful versioned SQL migrations through V105, with no failures. A
content-fingerprint inventory was captured across 60 existing public tables.
Candidate Core startup validated and advanced Flyway through V108; all 108
versioned SQL entries were successful and there were no failed entries.

After migration:

- All 59 pre-existing non-Flyway tables matched their pre-migration row counts
  and per-table row-content fingerprints.
- The only new tables were the five expected V106–V108 tables:
  `standalone_first_project`, `project_owner_recoveries`,
  `project_owner_recovery_changes`, `project_ownership_grants`, and
  `project_ownership_grant_changes`. All five were empty.
- The V106 conditional identity relation was absent, and its conditional
  `reserve_standalone_first_project` trigger was absent.
- UPDATE and DELETE attempts against each of the four V107/V108 append-only
  receipt/change tables were rejected by their triggers. All test rows and
  attempts were rolled back; zero test rows remained.
- The application role remained non-superuser and owned all 65 public tables.
  No source superuser role or credentials were imported.
- A second full content-fingerprint pass after the Core/MCP read checks
  matched the post-V108 inventory exactly; the read checks caused no database
  writes.

## Provider-free Core and MCP read checks

The candidate Core ran temporarily on the internal network with Flyway
enabled, recovery-safe scheduling enabled, repository observation disabled,
retrieval/backfill/indexing disabled, and an unreachable local AI endpoint.
No AI Engine or external provider was started or reachable. Core health
returned HTTP 200 on the isolated bridge address.

A temporary local RS256 issuer supplied short-lived test tokens. The owner
token subject came from an actual recovered `PROJECT_OWNER` membership for
`devlog-ai`; a second token used an unrelated synthetic subject. No membership
or identity row was changed, and token/subject values were not retained.

- Unauthenticated strict documentary request: HTTP 401.
- Unrelated synthetic subject: HTTP 404.
- The recovered owner reached source resolution, but the strict documentary
  request returned HTTP 503 `SOURCE_REVISION_UNAVAILABLE`: Core could not
  resolve the project’s current Git source revision. The source was not synced,
  refreshed, or reconstructed to bypass this blocker. This does **not** prove
  strict engineering-context retrieval or freshness.
- Separately, the retained candidate MCP JAR completed STDIO initialization
  and an authenticated `resources/read` of
  `devlog://projects/devlog-ai/context`. Core returned the recovered project
  identity and three project notes through the existing membership
  authorization contract. The full response was neither logged nor persisted.
  This demonstrates a bounded read-only project-context access, not successful
  strict documentary context, answer quality, freshness, client adoption, or
  an operational pilot.

The temporary Core container was stopped and removed after its private logs
were saved. The MCP STDIO container exited and was auto-removed. The temporary
OIDC server was stopped; its signing key, tokens, subject fixture, and
bootstrap environment file were wiped and removed. Destination credentials
remain in a mode-`0600` file outside the repository.

## Retention and remaining limits

PostgreSQL was stopped cleanly (exit code 0). Its container, bind-mounted data,
internal network, and destination credentials remain retained at the paths and
IDs above; no destination resource was reset or deleted. The container has no
restart policy and is not running. The retained candidate images and external
HD-IL-08 evidence remain untrusted local artifacts.

The authorized recovery objectives for archive readability, isolated real-data
restore, V105→V108 preservation/security checks, and provider-free authorized
Core/MCP project-context access are demonstrated within the limits stated
above. The strict documentary endpoint remains blocked on source revision
resolution. Freshness, full engineering-context retrieval, data correctness
outside the performed invariants, release provenance, production readiness,
human acceptance, lifecycle acceptance, product value, and MCP adoption are
not established. No HD-IL-08 synthetic gate or rehearsal was rerun.

Detailed private inventories, container/network identity, restore logs,
checksums, and security results are retained outside the repository under
`/media/ludo/37309917-1b12-47ed-8d7d-c38960fc45f6/devlog-hd-il09/hd-il-09-20261216/`
(directory mode `0700`; sensitive files mode `0600`). These files contain
recovery credentials and inventory fingerprints and must remain protected.

## Validation and Git state

- Backup SHA-256 and size checks: pass before restore and at final review.
- PostgreSQL 17.12 non-restoring archive read: pass.
- Real-data `pg_restore`: pass.
- Flyway V105 baseline and V106–V108 startup migration validation: pass.
- Existing-table preservation and five-empty-table comparison: pass.
- Append-only mutation rejection and destination role posture: pass.
- Core health and authorization status checks: pass as enumerated above;
  strict documentary data retrieval is blocked with `SOURCE_REVISION_UNAVAILABLE`.
- Authenticated MCP project-context resource read: pass; response content
  withheld from logs and repository.
- Post-read database inventory comparison: pass.
- Core/MCP/OIDC shutdown and stopped destination retention: pass.
- No source-code tests or full/synthetic validation gate were run because no
  implementation code changed.

Only the requested investigation documentation changed in this repository:
this report and the minimal HD-IL-08 addendum. No commit or remote Git action
was performed. Human review remains required.
