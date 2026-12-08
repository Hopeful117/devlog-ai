# Story 0295 — Data Protection & Recovery

## Status and authority

**PROPOSED — for human review; no implementation authorization.**

This is the proposed Phase 07 increment in the ADR-089 Installation & Lifecycle
progression. It is intentionally limited to a verifiable local backup set and
safe restoration of the supported standalone installation. It does not accept
ADR-089, authorize changes to an active installation, or authorize destructive
restoration.

## Context and repository evidence

ADR-089 §Data Protection and Recovery requires recovery planning across
PostgreSQL, AI Engine stores and their encryption keys, Keycloak identity,
workspaces, configuration, secret references, and necessary operational state.
It explicitly rejects treating a realm export as a complete backup or assuming
Flyway migrations are reversible, and requires representative restoration in
isolation before existing-installation migration.

The current standalone Compose topology uses:

- One PostgreSQL named volume containing separate `devlog_ai` and `keycloak`
  databases. `postgres-init.sh` also creates the `devlog` and `keycloak` roles
  and installs the `vector` extension in `devlog_ai`.
- One AI Engine named volume containing SQLite binding, encrypted credential,
  and OAuth/session/revocation state. The credential database is encrypted with
  `DEVLOG_CREDENTIAL_ENCRYPTION_KEY`; restoring rows without the exact key does
  not restore usable credentials.
- One workspace volume mounted at the Core repository-workspace root.
- Installation-local `.env`, `secrets/`, `.project`, release manifest/config,
  and imported Keycloak realm configuration. The bootstrap creates distinct
  database, Keycloak-admin, service-auth, and credential-encryption secrets.

The standalone Keycloak service explicitly uses PostgreSQL (`KC_DB=postgres`,
database `keycloak`) and has a named `/opt/keycloak/data` volume. Its live
identity state is therefore not inferred from that volume: the `keycloak`
database in the shared PostgreSQL volume is the configured database. The realm
JSON is bootstrap/import configuration, not a backup of live identity data.

The separate development `docker-compose.yml` does not set `KC_DB`; Keycloak
26.0’s repository-declared `start-dev` configuration therefore uses its
development database default. That is distinct from the standalone topology
and is not evidence that the standalone Keycloak database is unpersisted.
Official Keycloak database documentation confirms `dev-file` as the default;
the repository’s standalone Compose settings are the authority for the
standalone mode.

Repository audit found persistent named volumes and isolated operational
`pg_dump` examples, but no canonical end-to-end backup-set, cross-store
consistency, integrity-verification, or restoration procedure.

### Persistence inventory and disposition

| Store / artifact | Authority and recovery treatment |
|---|---|
| PostgreSQL `devlog_ai` | Authoritative Core domain and user state, including project/source records, memberships, human/trusted knowledge, task/analysis state, migration history, and persisted operational queues. Back up the entire database; do not prune persisted-but-untrusted proposals or queues based only on trust tier. |
| PostgreSQL `keycloak` | Authoritative live Keycloak realm, client, user, and identity state in standalone mode. Back up with required database owner/role and cluster metadata. The checked-in/imported realm JSON is only provisioning input, not a reconstruction of live identity data. |
| PostgreSQL cluster metadata | Required database roles/owners, database definitions, extension availability/version, and installation identity needed to restore ownership and connectivity. Preserve both standalone databases from one consistency boundary. |
| AI Engine `ai-bindings.sqlite3` | Authoritative binding/credential associations and related enrollment state. Preserve the full store. |
| AI Engine `ai-credentials.sqlite3` | Authoritative encrypted provider credentials/tokens. Preserve the full store together with the exact `DEVLOG_CREDENTIAL_ENCRYPTION_KEY`; without the key, ciphertext is not recoverable. |
| AI Engine `ai-oauth.sqlite3` | Contains both short-lived OAuth transactions and persistent session/completion/revocation state. Some expired transaction rows may be disposable under their TTL contract, but include the complete consistent store in the initial backup rather than filtering rows. |
| Core workspace volume | User/project repository checkouts and possibly local modifications. A clean clone may be reconstructible from an accessible remote, but local changes, removed remotes, and inaccessible repositories are not. Treat the full workspace as user data and preserve it. |
| Installation `.env`, `secrets/`, `.project`, release manifest/config and scripts | Required configuration, identity, release compatibility, and credentials. Preserve configuration and secret material inside the protected backup; never put values in the manifest or logs. |
| Keycloak `/opt/keycloak/data` volume | Separate filesystem/operational state in the standalone Compose topology, not the configured live identity database. Inventory its contents and preserve non-reconstructible operational state; do not add another volume or treat it as a substitute for backing up PostgreSQL. |
| Database indexes, embedding/retrieval projections, caches, container layers | Some structures are rebuildable from canonical rows, repository sources, and provider/model availability, but rebuilding may be incomplete or expensive. The first recovery implementation should include the complete database rather than omit these by assumption. Pinned images can be re-pulled by digest; disposable container layers and ordinary caches need not be backed up. |
| Runtime logs and temporary OAuth transaction rows | Potentially useful diagnostics or expirable transient state, not a complete source of truth. Retention and redaction rules must be verified before classifying any persisted operational record as disposable. |

This is a repository-grounded initial classification. The implementation must
validate actual volume contents and schema/store versions without exposing
secret values; unclassified or version-unknown data defaults to inclusion.

## Objective

Provide an operator-invoked, integrity-verifiable, confidential backup set and
a non-destructive isolated restoration path for the supported standalone
installation. Restoration must recover required data and installation
configuration together, report what was verified, and never overwrite or
activate an existing installation implicitly.

## Scope

- Inventory and classify the standalone installation’s authoritative,
  reconstructible, and disposable data, including database roles, secrets,
  encryption keys, workspaces, and release/configuration identity.
- Create an operator-invoked backup set with one explicit consistency boundary
  across PostgreSQL, AI Engine SQLite stores, workspaces, and required
  installation configuration.
- Record format/tool versions, installation and release identity, component
  compatibility, backup time/window, payload inventory, and cryptographic
  checksums in a non-secret manifest.
- Protect sensitive backup payloads with authenticated encryption and
  restrictive filesystem permissions. Keep the backup-protection key outside
  the backup set; include the installation’s credential-encryption key only
  inside the protected payload. Never log secret values.
- Verify set completeness, checksums, decryptability, and readable database /
  SQLite backup structure before reporting backup success.
- Restore only into a new, empty, isolated destination, using the exact
  compatible release identity recorded by the backup. Restore required
  databases, roles and extensions, AI Engine stores and their encryption key,
  workspace data, and installation configuration in dependency order.
- Run bounded post-restore checks in isolation and produce a redacted report
  distinguishing verified, failed, and unknown outcomes.

## Non-goals

- Scheduled backups, cloud backup services, paid infrastructure, a general
  deployment manager, orchestration framework, or backup platform.
- Zero-downtime multi-store snapshots. The initial workflow may require an
  explicit maintenance/quiescence window.
- Restoring over an existing installation, in-place destructive restore,
  automatic rollback, live installation migration, or automatic activation.
- Assuming external Git remotes remain available or treating workspaces as
  disposable caches. Preserve workspace contents unless a separate verified
  classification proves an item reconstructible.
- Reconstructing lost user/provider credentials, regenerating lost encryption
  keys, or reversing Flyway migrations.
- Treating generated embeddings, indexes, caches, container layers, realm
  import files, or a PostgreSQL dump alone as a complete backup.

## Work packages

1. **Persistence and compatibility contract** — inventory stores and owners;
   classify authoritative, reconstructible, and disposable records; define the
   consistency window and matching release/schema compatibility requirements.
2. **Backup-set creation** — quiesce writers, capture PostgreSQL cluster
   identity/roles plus both databases, obtain consistent SQLite snapshots,
   snapshot workspaces and installation inputs, then write a versioned manifest
   and checksums.
3. **Confidentiality and integrity** — select a vetted authenticated-encryption
   mechanism and recovery-key custody contract; enforce restrictive permissions;
   reject missing, modified, truncated, or undecryptable payloads without
   claiming success.
4. **Isolated restore and verification** — preflight the complete set and
   compatibility before writing; restore to a fresh destination in dependency
   order; start the matching components only in isolation; verify representative
   Core data, Keycloak identity/database availability, AI Engine store access
   and credential decryption, workspace presence, and service health.
5. **Failure and operator procedure** — make partial backup/restore failures
   explicit; leave the source installation unchanged; quarantine incomplete
   destinations; document recovery-key loss, incompatibility, and safe retry
   behavior without logging secrets.

## Acceptance criteria

1. A documented inventory identifies every included store, its authoritative
   owner, reconstructibility, sensitivity, version identity, and backup
   treatment. Unknown classifications are explicit and default to preservation.
2. One operator-invoked backup operation creates a versioned set for a single
   declared installation and compatible release; the set includes both
   PostgreSQL databases and required cluster/role/extension metadata, all
   required AI Engine SQLite state, workspace contents, installation identity,
   configuration, secret references, and the secret material required to
   decrypt included credentials.
3. The backup has a defined consistency boundary across stores. The operation
   either verifies that writes were quiesced for the snapshot or fails closed;
   it does not label independently timed, potentially inconsistent copies as a
   coherent backup.
4. Sensitive payloads are authenticated-encrypted with a separately held
   recovery key. The key is not stored in the same backup set; the required
   `DEVLOG_CREDENTIAL_ENCRYPTION_KEY` is present only inside the protected
   payload. Logs and manifests contain no secret values.
5. Before reporting success, verification checks every payload’s presence,
   size and digest, validates the manifest and format/version compatibility,
   authenticates/decrypts the protected set, and confirms database/SQLite
   backup structures are readable. Corruption, missing files, wrong keys, and
   interrupted creation never report success.
6. Restore performs read-only preflight before writing and refuses an existing
   or non-empty destination. It never uses destructive overwrite/clean
   semantics and never modifies the source installation.
7. Restore requires a compatible release/schema and recovery key, restores
   PostgreSQL roles/databases/extensions, AI Engine state and encryption key,
   workspaces, and required configuration in documented dependency order, then
   starts services only in the isolated destination.
8. Post-restore checks distinguish database restoration, Keycloak identity
   state, AI Engine state and credential decryptability, workspace recovery,
   and application health. A realm import or database dump alone cannot satisfy
   the complete-recovery result.
9. A representative isolated restore passes without external paid services or
   a live provider call. Tests cover tampering, missing payload, wrong recovery
   key, incompatible release/schema, interrupted backup, and non-empty
   destination refusal.
10. Failure output is redacted and actionable; incomplete destinations are
    clearly quarantined or marked unusable, and retry guidance cannot overwrite
    the source or a prior backup.
11. The operator procedure states backup retention and recovery-key custody
    responsibilities, expected maintenance window, compatibility limits,
    recovery ordering, and the distinction between application rollback and
    data restoration.

## Open design item for review

The repository currently has no established backup-encryption/key-custody
mechanism. The design review must select a vetted local authenticated-encryption
approach and explain how the separately held recovery key is provisioned,
protected, and tested. Do not invent a cryptographic format or store the only
recovery key beside its backup.

## Validation strategy

- Unit tests for manifest parsing, payload identity, confidentiality/error
  redaction, key mismatch, tampering, and compatibility rejection.
- Isolated integration test using temporary storage and disposable PostgreSQL
  and SQLite data; verify backup, restore, and representative recovered records.
- Failure-injection tests for interrupted creation, missing/corrupt payloads,
  unavailable recovery key, restore failure, and refusal to overwrite.
- No active installation, production data, destructive restore, live external
  provider, or paid infrastructure in validation.

## Readiness

`PHASE_07_STORY_READY_FOR_REVIEW` — proposed scope only. Human review must
resolve the open encryption/key-custody design item and authorize implementation
separately. No implementation is authorized by this proposal.
