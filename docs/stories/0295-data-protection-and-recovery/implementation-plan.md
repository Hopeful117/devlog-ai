# Story 0295 — Implementation Plan and Approval Record

## Approval and authority

- Canonical Story: `docs/stories/0295-data-protection-and-recovery/story.md`
- DevLog Story UUID: `ae3aa593-42bb-4026-bcc8-663f37f32b2e`
- Approved baseline: `cba700338a97d643b587764bc1d7d1701381414f`
- Plan approval: Human approval recorded in the user instruction for this implementation session, after `STORY_0295_IMPLEMENTATION_PLAN_READY_FOR_REVIEW` was presented.
- Implementation authorization: Explicitly granted in the same human instruction.
- Story scope and AC01–AC11 remain unchanged.
- DevLog lifecycle: `IN_PROGRESS`, started at the approved baseline SHA above.

The approved plan preserves the canonical WP identities. The bounded-streaming
adjustment is an implementation design within the approved confidentiality and
integrity contract; it does not permit persistent plaintext staging, a weakened
AC05, or custom cryptography.

## Dependency order and package mapping

### WP1 — Persistence and compatibility contract

- Inventory and preserve the PostgreSQL cluster metadata, both databases,
  required extensions, all AI Engine SQLite stores, workspaces, installation
  identity, release/configuration, secrets, and exact credential-encryption
  key.
- Record compatibility identity, schema/tool versions, recovery dependencies,
  and unknown classifications (unknown data defaults to inclusion).
- Add an operator-facing contract for supported standalone installations,
  backup/recovery prerequisites, custody, retention responsibilities, and
  compatibility limits.

### WP2 — Backup-set creation

- Add one operator-invoked, fail-closed backup workflow with a single declared
  consistency boundary. Preflight all inputs and destination before quiescing.
- Quiesce and verify all relevant writers across Core, AI Engine, Keycloak,
  repositories/workspaces, and supporting operational state; restore the
  previous running state on every exit path.
- Capture both PostgreSQL databases and cluster/role/extension metadata,
  consistent SQLite snapshots, complete workspace contents, installation
  configuration, and required secrets into a versioned archive with a
  canonical embedded manifest.
- Write the encrypted set to a fresh destination and publish it atomically only
  after complete verification. Never overwrite an existing set.

### WP3 — Confidentiality and integrity

- Require the explicit configured public recipient and an operator-supplied
  recovery identity for each backup verification and restore session. Keep
  `age` optional for ordinary startup but mandatory for these operations; never
  download, install, or upgrade it implicitly.
- Minimum tested CLI: `age` v1.2.1, official FiloSottile Linux/amd64 release
  archive. The release's published Sigsum proof was checked with the upstream
  `sigsum-generic-2025-1` policy and the release-published age Sigsum public
  keys before extracting the validation binary under
  `/tmp/opencode/story-0295-tools`. This is the compatibility floor, not a
  requirement to install the latest release.
- Supported operator packaging procedure: obtain the matching upstream
  `age-vX.Y.Z-linux-amd64.tar.gz` and proof using the HTTPS age release endpoint;
  verify the proof against the upstream published Sigsum keys/policy before
  extraction; install it through the operator's approved host package or
  administrator-managed tool path. Backup/recovery preflight checks
  `age --version` and rejects versions below v1.2.1. DevLog startup does not
  depend on age. The application never installs, downloads, or upgrades it.
- Preflight executable,
  version/capabilities, key correspondence, permissions, capacity, and
  destination before stopping services.
- Stream plaintext payload into encryption and consume the entire encrypted
  stream during authenticated decryption. Successful `age` exit, full archive
  parse, embedded-manifest checks, every required payload digest, and
  PostgreSQL/SQLite readability checks are all required before success.
- Avoid full-size plaintext copies. Use only protected temporary storage
  technically required by archive creation/decryption, with restrictive
  permissions, capacity checks, swap-exposure assessment, interruption cleanup,
  and explicit failure if safe capacity is unavailable. Never fall back to
  persistent plaintext staging.
- Keep the required installation credential-encryption key only in the
  encrypted payload. Do not log secrets or claim a sender signature.

### WP4 — Isolated restore and verification

- Perform read-only validation of the encrypted set, recovery identity,
  embedded manifest, compatibility, required members, and destination before
  writes.
- Require a fresh empty destination with a unique installation identity,
  Compose project/network/port/volume names, isolated network, and no collision
  with active resources. Never use destructive overwrite/clean semantics.
- Restore in dependency order: protected configuration and secret material;
  PostgreSQL roles, databases, extensions; AI Engine stores and exact
  encryption key; workspace and Keycloak operational state; then isolated
  service configuration.
- Keep background schedules, persisted queues, provider credentials and
  external integrations inert or blocked during verification. No automatic
  activation or outbound provider call.
- Verify representative Core records, Keycloak identity/database state,
  AI Engine stores and credential decryptability, workspace contents, and
  isolated application health. Emit a redacted report with verified, failed,
  and unknown outcomes.

### WP5 — Failure and operator procedure

- Define redacted, actionable failures for missing/unsupported `age`, missing
  or incorrect keys, insufficient scratch capacity, active writers, interrupted
  capture, corrupt/truncated archives, manifest/payload mismatch, incompatible
  release/schema, restore failures, and destination collisions.
- On backup failure, remove temporary plaintext/key material, leave no
  successful or published set, and restore the source installation's previous
  service state where applicable.
- On restore failure, leave the source untouched and quarantine/mark the
  isolated destination unusable; retries require a new fresh destination.
- Document expected maintenance window, key custody/loss, retention, safe retry,
  recovery order, compatibility boundaries, and distinction between
  application rollback and data restoration.

## AC01–AC11 coverage and validation

The canonical Story defines AC numbered 1–11; these are referred to here as
AC01–AC11 without changing their text.

| Criterion | Planned evidence |
|---|---|
| AC01 | Inventory and preservation/compatibility contract covering every included store and unknown data. |
| AC02 | One operator backup set; inspect manifest and payload inventory for all required data and secrets. |
| AC03 | Failure-injection with a writer that cannot quiesce; prove no coherent-success result is published. |
| AC04 | Inspect recipient/key handling, encrypted artifact, manifests/logs, and encrypted inclusion of the exact credential key. |
| AC05 | Full authenticated decrypt to EOF, successful process exit, manifest/member digest checks, format readability, and tamper/truncation/wrong-key cases. |
| AC06 | Refuse existing/non-empty/colliding restore destinations before writes; prove source remains unchanged. |
| AC07 | Restore compatible stores/configuration in dependency order and only in isolated services. |
| AC08 | Distinct checks for Core, Keycloak identity, AI Engine credential decryption, workspace, and application health. |
| AC09 | Representative disposable-data backup and actual isolated restoration; no paid services or live provider calls. |
| AC10 | Failure injection, redacted actionable output, quarantine behavior, and safe retry to a new destination. |
| AC11 | Operator procedure covering retention, key custody, maintenance window, compatibility, ordering, and rollback distinction. |

Focused validation includes shell/Python tests for preflight, manifest,
compatibility, redaction, tampering, missing payload, wrong key, interrupted
backup, quiescence, cleanup, destination refusal, isolation, and side-effect
suppression. Required integration evidence is an actual representative backup
and restoration using disposable data and existing test infrastructure,
verifying recovered Core data, Keycloak identity state, AI Engine credential
decryptability, workspace contents, and application health. Run relevant
regression tests and repository-mandated checks; do not broaden into unrelated
validation campaigns.

## Human clarification record

The human approved the implementation plan subject to binding clarifications:
retain canonical WP responsibilities; use an actually tested minimum `age`
version without implicit installation; implement protected bounded streaming
without weakening AC05; verify quiescence and recover service state; restore
only into a fresh isolated destination with external side effects prevented;
perform representative actual restoration; and stop before commit, push,
integration, or Story closure. The human explicitly authorized extraction of
the upstream v1.2.1 Linux/amd64 release into the disposable external validation
directory, not system-wide installation.
