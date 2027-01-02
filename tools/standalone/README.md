# DevLog AI standalone installation bundle

This bundle is a Linux/amd64 standalone installation foundation for the exact
release named by its release manifest. Story 0296 adds an explicitly verified,
operator-invoked update manager; it is not a general deployment framework.

## Trust before execution

Do not run `bootstrap.sh`, `diagnose.sh`, or any other extracted file until
the release manifest and bundle have been independently verified. Use tools
already installed on the host. For GitHub CLI 2.106.1 or later:

1. Download `release-manifest.json` and the manifest-named bundle directly
   from the official `Hopeful117/devlog-ai` GitHub Release, without logging in.
2. Read the manifest's `source.sha`, `workflow.sha`, release version, bundle
   name and SHA-256. Download the manifest attestation bundle anonymously from
   `https://api.github.com/repos/Hopeful117/devlog-ai/attestations/sha256:<manifest-sha256>`.
   Extract `.attestations[].bundle` as JSONL and verify offline with the
   preinstalled `gh attestation verify release-manifest.json --repo
   Hopeful117/devlog-ai --bundle <bundle.jsonl> --signer-workflow
   Hopeful117/devlog-ai/.github/workflows/release.yml --signer-digest
   <workflow.sha> --source-ref refs/heads/main --source-digest <workflow.sha>
   --deny-self-hosted-runners --predicate-type
   https://github.com/Hopeful117/devlog-ai/attestations/release-build/v1
   --format json`. Require successful verification and inspect the JSON
   subject, source, workflow and predicate.
 3. Check that the manifest is schema v2 or v3, names this exact release and
   `linux/amd64`, pins all three application images and both infrastructure
   images by digest, and names the exact bundle filename and SHA-256.
4. Download the bundle attestation from the same API endpoint using the
   manifest-declared bundle SHA-256, then run `gh attestation verify` on the
   downloaded tarball with the same policy and its JSONL `--bundle`. Confirm
   its subject name and digest, source SHA, run identity, predicate,
   and platform match the manifest. Then independently compare the downloaded
   bundle SHA-256 with the manifest.
5. Only after every check succeeds, extract the archive and inspect
   `README.md`. Do not use a checksum as a replacement for attestation.

The manifest and bundle are external release subjects; bundle code is never
the trust root. A v1 manifest is not installable. If anonymous attestation
verification is unavailable, stop and request a policy decision; do not
weaken verification.

## Local install

Run the reviewed bootstrap from a trusted terminal:

```sh
./bootstrap.sh fetch vX.Y.Z-rc.N
./bootstrap.sh install ./release-manifest.json ./devlog-install-vX.Y.Z-rc.N-linux-amd64.tar.gz "$HOME/devlog-install"
```

It prepares a new installation directory, generates local credentials, and
starts a digest-pinned Compose topology. It does not configure an AI provider
or migrate an existing database. A port conflict found before creation leaves
the requested path unused. If Docker detects a late conflict, free the port
and resume the prepared installation as directed by the bootstrap diagnostic.

Optional application settings. The release reads provider selection
(`LLM_PROVIDER`, `LLM_MODEL`, `EMBEDDING_PROVIDER`, …), ChatGPT OAuth,
retrieval/ADR tuning, MCP actor settings, repository-context limits and the AI
read timeout from the installation `.env` as `${KEY:-default}` (see
`compose.yaml` for the exact keys and application defaults). An absent or
empty entry keeps the default, so a fresh installation stays provider-free.
These keys are deliberately not in `config.example`, whose digest is part of
the supported upgrade contract. Provider credentials are never read from
`.env` or the shell: `compose.sh` reads them only from optional 0600 files
`secrets/llm-api-key`, `embedding-api-key`, `anthropic-api-key`,
`gemini-api-key`, `google-api-key` and `openrouter-api-key`; an absent file
means no credential. Ambient shell values for these settings are ignored. In
isolated recovery mode the provider, ChatGPT OAuth and credentials are forced
off. The ChatGPT OAuth store is fixed at `/data/ai-oauth.sqlite3` in the
persistent AI Engine volume.

To establish a fresh destination before its controlled migration/startup,
prepare the verified bundle without starting services:

```sh
./bootstrap.sh install ./release-manifest.json ./devlog-install-vX.Y.Z-rc.N-linux-amd64.tar.gz \
  "$HOME/devlog-migration-target" --prepare-only
```

This mode performs the same manifest, bundle and attestation checks, lays out
the release-bound installation files and fresh local secrets, and creates a
uniquely identified Compose network plus the four empty persistent volumes. It
does not check/bind host service ports, pull images, create application
containers, start services or execute Flyway. The private
`.target-preparation.json` records the installation ID, release-manifest digest,
resource names/identity, and the explicit `applicationServicesStarted: false`
and `flywayExecuted: false` state. A failed/interrupted provisioning leaves the
directory and a `PREPARING` record; abandon it with the command below, then
prepare again at a new path. This preparation path must itself come from an independently verified release
bundle; `v0.4.0-rc.3` does not contain this Story 0297 change.

#### Abandon an interrupted preparation

```sh
./bootstrap.sh abandon-preparation "$HOME/devlog-migration-target"
./bootstrap.sh abandon-preparation "$HOME/devlog-migration-target" --confirm "STATEMENT"
```

The first command changes nothing: it lists what would be removed and prints
the statement to pass to the second. To prove that a volume is empty, it runs a
temporary read-only container from the installation's pinned PostgreSQL image,
which must already be on the host. If it is missing, the refusal names it.

Only the network and the four volumes of this preparation are removed, by exact
identity, and only when the record is still `PREPARING`, no container (running
or stopped) uses them, every volume is empty and the directory holds nothing
beyond what the installer wrote. Any doubt refuses before the first removal. A
completed preparation, an ordinary installation and a target with a migration
or update journal are always refused.

If the abandonment is itself interrupted, run both commands again. The record
ends as `ABANDONED`. Installation files, including unused secrets, are kept;
delete the directory yourself. Do not start an abandoned directory.

A record written before this command existed does not name its Docker engine.
The plan then prints the current engine: check that it is the right one.

### Set up the first authorized human

“Services and fresh database are healthy” means identity setup is pending.
Before anyone creates a project through the ordinary frontend:

1. As the local installation operator, open `http://devlog.localhost:18084/admin/`
   and sign in as `devlog-technical-admin` with the installation's
   `secrets/keycloak-admin` password. In the **devlog** realm, use **Users** to
   create or explicitly confirm the intended, enabled local human account.
   Give that person their own credential through Keycloak, and record the
   user's **ID** from the user details (the final segment of that page's URL).
   Do not select the master-realm administrator, a service account, a
   federated user, or an account identified only by a matching name or email.
   Do not grant a Keycloak role as a substitute for Core membership.
2. In a separate private browser window, have the intended human sign in at
   the installed DevLog frontend as themselves. If Keycloak prompts for a
   password change, complete it. With the browser Network panel recording
   across redirects, locate the successful `POST .../realms/devlog/protocol/openid-connect/token`
   for that login and take **only** the `id_token` value from its response.
   Use a trusted local browser and terminal. Do not copy the full response,
   export a network recording, use an online token decoder, or put a token
   in logs, shell arguments, or a file. Clear the clipboard and close the
   private window after use.
3. From the installation directory, invoke the local Core command and paste
   the fresh ID token at its hidden prompt:

   ```sh
   ./compose.sh provision-first-project CONFIRMED_KEYCLOAK_USER_ID "My first project"
   ```

   Core checks the token signature, the configured issuer, the bundled
   `devlog-core` audience and client, the ID token type, freshness, and an
   exact match between the signed `sub` and the confirmed user ID. The
   bundled client does not enable service accounts or password grants.
   The operator confirms the account is the intended person and does not
   use impersonation. The command needs local Docker access and does not
   use Keycloak admin credentials or expose a provisioning endpoint.
4. Open DevLog as that human and verify access to the named project. The
   command creates the project and that person's `PROJECT_OWNER` membership
   together, or commits neither. Only an eligible fresh standalone database
   can perform this operation. If interrupted after creating the Keycloak
   account, continue with that same account. If output is lost, sign in
   again for a fresh token and repeat the same subject and project name:
   Core returns the original project and operation IDs. A different request,
   an earlier ordinary project creation, or deletion/change of the original
   grant does not reopen setup. For an incorrect committed grant or a
   deleted account, stop for authorized recovery; do not reset setup.

The installer currently requires Docker Engine with Compose v2, GitHub CLI
with offline attestation-bundle verification, `jq`, `curl`, `sha256sum`,
`openssl`, Python 3, and `tar`. The installation directory must be outside a
source checkout and use a simple absolute path without whitespace. Secrets are generated into restrictive
installation-local files; Compose interpolates only values required by
environment-only consumers (Core, AI Engine, Keycloak, and PostgreSQL role
initialization). PostgreSQL's bootstrap password is read through its supported
`POSTGRES_PASSWORD_FILE`. Environment-only values are visible to privileged
Docker administrators through container configuration/process state. These
files are not an encrypted vault.

The PostgreSQL bootstrap identity installs the packaged `vector` extension in
the fresh DevLog database before Core starts. Core's `devlog` role remains
non-superuser and Flyway applies the source migration with
`CREATE EXTENSION IF NOT EXISTS`, which becomes a no-op for that preinstalled
extension. This bootstrap path is specific to a new empty volume; it does not
alter an existing database.

To see and manage projects from the installation's machine (Stories 0322 and 0323), without a token:

```bash
./compose.sh projects list
./compose.sh projects add NAME REPOSITORY_URL [BRANCH]
./compose.sh projects source SLUG REPOSITORY_ID follow|unfollow
./compose.sh projects agent SLUG open|close
./compose.sh projects archive|reactivate|delete SLUG
```

Each change shows its plan, then asks for the project's slug. Deleting a project that holds accepted knowledge asks a second
confirmation. A deletion is permanent and never touches the Git repository. Claude offers the same operations once
`KEYCLOAK_MCP_PROJECT_ADMINISTRATION_ENABLED=true` is set in `.env` and Core is recreated.

The same setting lets Claude change the Story Context answer allowance after a confirmation dialog
(`set_story_context_output_allowance`). Without it, only the enrolled installation operator can, from the `settings/ai` page.

It also lets Claude change where a repository keeps its ADRs and Engineering Stories (`set_source_document_roots`, or
`adrRoot` and `storyRoot` when a project is added); the defaults are `docs/decisions` and `docs/stories`. Changing a root
sends nothing to the embedding provider until an index is started.

An added project belongs to the only person who already owns projects here, and is open to Claude at once. The repository must
be public and answer over HTTPS. `projects agent` opens or withdraws that access without a restart. It does not change
`KEYCLOAK_MCP_AGENT_PROJECTS`: a project listed there stays open until the list is edited.

Search of Engineering Stories by the words of a question is off by default. `RETRIEVAL_STORY_LEXICAL_ENABLED=true` in
`.env`, then recreating Core, turns it on for every project; it calls no provider.

After installation, run Compose actions through `./compose.sh` so it loads
secret values without putting them in the non-secret `.env` file. Do not run
`docker compose config` or inspect container environment output where secrets
could be displayed.

The frontend is exposed through the selected loopback port. Keycloak's OIDC
and admin routes are reverse-proxied through a second loopback port, `18084`,
which is reserved by the current compiled frontend OIDC configuration. Core
and AI Engine have no host port. Use the printed `devlog.localhost` URL and do
not substitute an unrelated hostname.

Use `./diagnose.sh` from the installation directory for redacted service
status. Data volumes are persistent.

## Managed updates

The signed deployment manager is a separate release asset. Verify the signed
manifest, then verify the complete manager package against that manifest's
declared digest and the same repository/workflow/predicate policy before
extracting or executing it. Legacy schema-v2 installations must use this
independently verified manager; do not make their installed verifier accept
schema v3. The manager offers read-only preflight, one-confirmation update and
read-only reconciliation. Releases without a tested exact compatibility pair
are intentionally not upgradeable.

Read [the Story 0296 update runbook](https://github.com/Hopeful117/devlog-ai/blob/main/docs/stories/0296-standalone-deployment-management/operational-runbook.md)
for trust bootstrap, commands, lock/backup behavior, interruption handling and
Story 0295 recovery boundaries. Phase 09 MCP activation, adoption, observation
and reconnection remain deferred.

### When an update is interrupted

After a failure before the migration, DevLog runs in its old version and the update can be started again. If the update was
killed, run `abandon-update INSTALLATION` with the update manager first: it restarts the old version and closes the operation.
`reconcile INSTALLATION` says whether this applies. After the migration may have started, follow the runbook instead.

### When a signature check fails

`bootstrap.sh` and the managed commands name the subject and the cause. Every one of these cases is a refusal.

| Message | Meaning | What to do |
|---|---|---|
| could not be reached | Network failure, still present after at most three attempts | Check the network and run the command again |
| request limit is reached | GitHub quota | Wait, then run the command again |
| missing or not signed in | Local GitHub CLI problem | Repair it, then run the command again |
| missing, invalid, or not from the expected build | Genuine refusal, never retried | Do not use this material |
| unrecognised reason | GitHub CLI gave another message, never retried | Run `gh attestation verify` by hand |

Even when the attestation bundle is on disk, `gh` can need the network to obtain the Sigstore trust data. A managed command checks each signature once
before your confirmation and once again after it.

## Backup and recovery prerequisites

The operator-invoked backup and recovery workflow is specified by Story 0295.
`age` is not required to start or operate the ordinary installation. It is
required for backup creation, full authenticated backup verification, and
restoration; those commands fail before quiescing or writing if the supported
CLI is unavailable.

The supported CLI is upstream FiloSottile `age` v1.2.1 or later on Linux/amd64.
Both `age` and `age-keygen` must be installed together in `/usr/local/bin` or
`/usr/bin`, as root-owned executable files in root-owned directories that are
not group/world-writable. Operational recovery resolves these fixed persistent
system paths; it does not trust `PATH`, `/tmp`, a worktree, an agent session, or
an installation-local executable. Both tools must resolve from the same
directory, and `age --version` must report a supported version. Backup and
recovery check this before quiescing services, reading or staging the private
identity, or creating a destination. Missing, unsafe, split-install, or older
tools fail closed with an install/repair diagnostic; the scripts never download
or install dependencies.

### Persistent age installation and independent recovery kit

Before any maintenance window, the host operator installs the verified tools
persistently. Obtain the official Linux/amd64 release archive and matching
Sigsum proof from the upstream age release endpoint. Verify the archive using
the upstream-published verification keys and `sigsum-generic-2025-1` policy,
then inspect the verified archive and install its `age` and `age-keygen`
executables together into `/usr/local/bin` using the host's approved
administrator procedure (root ownership, mode 0755). If the host policy uses
`/usr/bin`, use its trusted package-management process instead. Record the age
release version, verification result, installed paths and executable digests in
the protected maintenance record. Reinstallation repeats this trusted
verification and installation procedure; do not rely on cached temporary
binaries or perform implicit downloads during backup or recovery.

Before maintenance, also prepare an independent recovery kit outside the active
installation and backup destination. Extract `recover.sh` and `recovery.py`
from the independently verified official standalone bundle, and verify both
files against that release's signed manifest/inventory before use. Preserve
their release identity and checksums with the protected recovery records. The
kit uses the host's persistent Python, Docker/Compose and `age` installations
and the operator-held recovery identity; it does not need the original DevLog
installation, worktree or agent session to remain available. Keep the private
recovery identity under separate custody, never in the installation, recovery
kit or backup directory. `/dev/shm` is used only for the short-lived, locked
identity staging required by the existing recovery implementation; it is not
an executable or recovery-kit location.

For official release verification details, see
[age's Sigsum instructions](https://github.com/FiloSottile/age/blob/main/SIGSUM.md).

### Key setup and backup

Generate and retain the recovery identity outside the installation and backup
destination. Keep an independently protected recovery copy; DevLog does not
escrow or recover it:

```sh
umask 077
age-keygen -o "$HOME/devlog-recovery.agekey"
chmod 600 "$HOME/devlog-recovery.agekey"
age-keygen -y "$HOME/devlog-recovery.agekey"
```

Copy only the printed `age1…` public recipient into
`BACKUP_AGE_RECIPIENT` in the installation `.env`. Never put the private
identity in the installation, a backup set, command arguments, or logs. Keep
the identity file mode 0600 or stricter. Losing every copy permanently loses
access to the corresponding backups.

Run the operator-invoked operation from a trusted terminal. The destination
must be a new path outside the installation:

```sh
./backup.sh /protected-backup-location/devlog-backup-2026-12-08.age \
  "$HOME/devlog-recovery.agekey"
```

Preflight checks the exact `age` version, recipient/identity match, locked
memory-backed key staging, pinned local images, named volumes, output path,
Docker and tar prerequisites before quiescing. The operation stops application
writers followed by PostgreSQL, verifies that no running container retains
access to a source volume, snapshots each Docker volume as a deterministic
stream, encrypts the archive directly to a private candidate file, fully
decrypts and verifies it, then restores only the services that were running
before the maintenance window. It publishes the backup atomically only after
the original service state is restored successfully. No plaintext archive is
written to persistent storage or copied in full to scratch. If the operation
fails, its encrypted candidate is removed and the prior service state is
restored where possible; inspect `diagnose.sh` if the command reports a service
restart failure.

The archive's authenticated embedded manifest lists the version, installation
and pinned release identities, consistency evidence, payload paths, sizes and
SHA-256 digests. The exact credential-encryption key and all installation
secrets are inside the encrypted payload and never in the manifest or report.
`age` authenticates the ciphertext; it does not identify or prove the sender.

### Verification and isolated recovery

Verification consumes the full ciphertext, requires a successful `age` exit,
checks the embedded manifest and every digest, validates the PostgreSQL data
volume and other volume archive paths, and refuses a wrong key, truncation,
corruption, missing payload, or unsupported format. Run it from the separately
verified recovery kit, not from an active installation or worktree:

```sh
RECOVERY_KIT="/srv/devlog-recovery-kit/<verified-release>"
python3 -I "$RECOVERY_KIT/recovery.py" verify \
  --backup /protected-backup-location/devlog-backup-2026-12-08.age \
  --identity "$HOME/devlog-recovery.agekey"
```

Restore only to a new destination outside source checkouts and active
installation mounts:

```sh
"$RECOVERY_KIT/recover.sh" /protected-backup-location/devlog-backup-2026-12-08.age \
  "$HOME/devlog-recovery.agekey" /srv/devlog-recovery-2026-12-08
```

Restore performs complete read-only cryptographic and compatibility preflight
before creating that destination. It uses a unique Compose project and named
volumes, removes host-published ports, puts services on an internal network,
disables Core scheduled processing, and keeps AI provider selection disabled.
Thus recovered queues remain inert and providers/integrations cannot call
external services during verification. It starts the matching pinned services
only in that isolated project, verifies PostgreSQL/Core, Keycloak identity,
AI Engine credential decryption, workspace presence, and service health, writes
a redacted report, then stops the isolated services. Scheduled processing,
startup backfills, and automatic requeueing of persisted repository-sync work
are disabled. This does not activate or modify the source installation. A failed
restore leaves a
`RECOVERY-QUARANTINED` marker; do not start or reuse that destination. A retry
requires another new path.

Restore refuses with `KEYCLOAK_DATABASE_OPEN_TO_PUBLIC` when the backup comes
from an installation initialized before `postgres-init.sh` closed the Keycloak
database to other roles, and never hardened since. On the source installation,
run `deploy.py harden-roles INSTALLATION BACKUP.age IDENTITY`, then take a new
backup and restore that one. The backup `harden-roles` takes itself precedes the
hardening and stays refused.

Use retention and recovery-key custody policies independent of the installation
and backup storage. Schedule a maintenance window appropriate to the full
shutdown, volume scan, encryption, authentication, and service restart. An old
application image is not a data rollback, and data restoration may discard
later writes. Existing-installation migration, destructive restore, automatic
activation, application rollback, secret rotation, and cloud backup remain
outside this workflow.

## Historical Compose migration

`historical_migration.py` performs Story 0297's single bounded migration of
the identified historical Compose installation into a fresh, separately
identified standalone installation on the same host. It is shipped in the
deployment-manager package next to `recovery.py`; it is **not** contained in
`v0.4.0-rc.3`, whose bundle also lacks `maintenance.py`, `recovery.py` and
`install --prepare-only`. A release that contains them, verified under the
release contract, is a prerequisite. The presence of this code does not
authorize its use: maintenance/backup/migration and cutover are separate
operator authorizations, and nothing here starts the frontend, switches entry
points, reconnects MCP clients, restarts the historical source or deletes the
source or backup.

### Sequential same-host procedure

1. **Prepare the target without starting it.** `bootstrap.sh install
   MANIFEST BUNDLE DIR --prepare-only` verifies the release, creates a fresh
   installation identity and only an isolated network plus four empty labelled
   volumes (`.target-preparation.json`). No service starts and Flyway does not
   run. The historical source may still be running.
2. **Inventory and preflight (read-only).** `inventory --output PRIVATE.json`
   records the source identity (container/image IDs, Compose and
   environment-file content digests, declared port bindings, mounts). Version 2
   identity binds Compose content, not file locations, working directory or
   file modes, so moving unchanged Compose inputs does not change the source.
   Compose or environment inputs that are absent at inventory block the run.
   A legacy version 1 capture is adopted only with
   `inventory --retain-from LEGACY.json --output PRIVATE.json`: the live
   container, image, mount and port evidence must reproduce the legacy
   fingerprint exactly. Each Compose and environment input is then in one of
   three explicit states, and the command prints them as `inputEvidence`:
   - `PRESENT_VERIFIED`: present now and matching its captured digest.
   - `RETAINED_UNVERIFIABLE`: captured with a digest but absent now. Its
     content is not reconstructed or reverified; only the captured digest,
     size and mode are kept, and the input is listed by name.
   - `UNKNOWN_AT_CAPTURE`: already absent when the legacy capture was made.
     It is never regenerated.
   A retained input that reappears with different content, or an
   `UNKNOWN_AT_CAPTURE` input that reappears at all, blocks the run. Version 2
   inventories never accept retained or unknown inputs. `preflight --descriptor … --target DIR
   --target-manifest-sha256 SHA [--dispositions FILE]` re-checks the source
   identity, the selected release package and local digest-pinned images, the
   verified-empty prepared storage, the persistent `age` pair, the exact AI
   credential key and the Keycloak versions, and classifies **every**
   historical container setting by key name. Values are never printed.

   Preflight also runs every backup prerequisite that is safe before the
   source is stopped, and reports each one as `VERIFIED_BEFORE_SHUTDOWN`,
   `BLOCKED` or `UNKNOWN`: helper and AI Engine image identity, the credential
   key, the live read-only AI store validation, `BACKUP_AGE_RECIPIENT` equal to
   the public key of `--identity`, the backup output location, its source
   separation, and its capacity estimate (`--identity` and `--backup-output`).
   The checks that only mean something for a stopped source are listed under
   `stoppedSourceChecks` as `REQUIRES_STOPPED_SOURCE`, with
   `stoppedSourceChecksPassed: false`. `PREFLIGHT_READY` therefore does not
   imply that those have passed; they run again at the backup stage. The
   Tooling is reconciled from three identities, and any mismatch blocks:
   **selected** — the manifest digest the operator authorizes, which must name
   `releases/DIGEST/release-manifest.json`; **installed** — the target's own
   `releases/DIGEST/` deployment-manager archive, whose SHA-256 the manifest
   names, whose members are hashed against its `manager-inventory.json` (exact
   member set, no extraction to disk), and whose `recovery.py`,
   `maintenance.py` and `verify_manifest.py` must equal the target-root copies;
   **executing** — the running `historical_migration.py`, `recovery.py`,
   `maintenance.py` and `verify_manifest.py`, which must equal their inventory
   entries. The migration itself is listed in the inventory and is not
   duplicated in the install bundle. No extra operator input is needed.

   Before preflight, set the recipient from the recovery identity. Only the
   public recipient is printed or written; the private identity is never
   displayed:

   ```sh
   python3 -I historical_migration.py configure-recipient --target DIR --identity RECOVERY_IDENTITY
   python3 -I historical_migration.py configure-recipient --target DIR --identity RECOVERY_IDENTITY --write
   ```

   Without `--write` the command only reports `RECIPIENT_CONSISTENT` or
   `RECIPIENT_NOT_CONFIGURED`. With `--write` it sets an empty recipient and
   refuses to replace a different one.
3. **Resolve configuration.** Settings are mapped exactly (secrets into
   target secret files; provider API keys into the optional secret files;
   issuer, public AI URL and the optional provider/retrieval/MCP settings above
   into `.env`, appending absent keys), must equal the target contract, are
   replaced by the target topology, or are image defaults. A value that an
   unquoted `.env` line or a secret file cannot carry unchanged (whitespace,
   `$`, quotes, `#`, backslash, backtick, non-ASCII) blocks, as does an empty
   source value where the target default is not empty. A pre-existing
   provider secret file in the target also blocks. Anything else, or a
   difference from a value the target release fixes, blocks until a human
   lists it in a source-bound disposition file:

   ```json
   {"dispositionVersion": 1, "sourceFingerprint": "<from preflight>",
    "dispositions": {"ai-engine": {"LOG_LEVEL": "EXCLUDE_TARGET_DEFAULT"}}}
   ```

   `EXCLUDE_TARGET_DEFAULT` means "the target release's behaviour applies";
   the historical value stays in the encrypted backup. Identity- and
   data-critical settings (database URL/user, Keycloak audience, store paths,
   issuer) cannot be waived. Stale dispositions also block.
4. **Authorize and run.** When preflight reports `PREFLIGHT_READY`, it prints
   an `authorizationStatement` that binds source fingerprint, target identity,
   release manifest and the digest of the reviewed preflight. The operator
   passes it verbatim:

   ```sh
   python3 -I historical_migration.py migrate-destination \
     --descriptor PRIVATE.json --target DIR --target-manifest-sha256 SHA \
     [--dispositions FILE] --identity RECOVERY_IDENTITY \
     --backup-output /trusted/separate/historical.age \
     --authorize "MIGRATE-HISTORICAL source=… target=… release=… preflight=…"
   ```

   A missing or different statement, or any preflight drift, changes nothing.
   If a stage fails, the operator sees its class and a safe message in the
   error. A durable, redacted `failure-<stage>-<id>.json` record (stage,
   classification, exception class, origin, tooling digest; mode 0600) is
   written in the operation evidence directory before the journal is closed.
   Only guard messages from this tooling keep their text. Other exception text
   is withheld as a length and digest, because pattern redaction cannot prove
   free text is free of secrets. If that record cannot be written, the error
   still reports the original classification and says the evidence was not
   persisted.
   Otherwise the journal is created (stage `AUTHORIZED`, backup-set identity
   pre-allocated) **before** any mutation, and the helper then:
   stops — never removes — the five authorized source containers by ID
   (frontend, backend, AI Engine, Keycloak, PostgreSQL), re-verifies them
   stopped with no other container using their data, and journals that
   verified end of source token issuance (`sourceStoppedAt`) → captures one
   source-bound authenticated backup bound to the journal's backup set and
   re-verifies the published file by full decryption → restores PostgreSQL,
   AI Engine and workspace volumes into the verified-empty prepared volumes and
   re-hashes each restored volume against its authenticated snapshot →
   converts Keycloak (exact source image offline H2 export, plus an offline
   read of the persisted revoked-token table and the Keycloak token-safety
   deadline below; target-only replacement of every imported realm key;
   exact target image PostgreSQL import; post-import export
   comparison) → with only target
   PostgreSQL running and before any Flyway, verifies the restored Flyway
   history against checksums read from the digest-verified target Core image
   and records a read-only logical inventory (per-table row count and
   order-independent content digest) → re-checks that the source is stopped and
   that at least 2 GiB of memory is available and that the token-safety
   deadline has passed, records the Flyway-possible
   boundary and starts PostgreSQL, Keycloak, AI Engine and Core in
   recovery-safe mode (no frontend) → waits for health, verifies the target
   Flyway history from its database (all forward versions applied) → validates
   that every pre-existing table is unchanged, that only the evidenced V106
   table was added and is empty, that the AI stores decrypt with the exact
   key, and that the source is still stopped. It ends at `TARGET_VALIDATED`,
   closed to normal use.

   Each step is also available separately (`authorize`, `stop-source`,
   `backup-operation`, `restore-volumes`, `export-keycloak`,
   `import-keycloak`, `start-target`, `verify-target-flyway`,
   `validate-target`) and refuses to run unless the journal is at its
   predecessor stage.

   **Keycloak token safety.** The CLI export keeps realm signing keys but
   not Keycloak 26.0.8's persisted revoked-token IDs (`REVOKED_TOKEN`) or its
   in-memory single-use action-token markers. If the target served tokens too
   early, a token revoked at the source but not yet expired would pass
   Keycloak's checks again. Keycloak writes each revocation's expiry as at
   least the token's own `exp + 1`, so the conversion reads
   `MAX(REVOKED_TOKEN.EXPIRE)` offline (`--network none`, exact source image,
   isolated H2 copy) and journals the deadline
   `max(revoked expiry, sourceStoppedAt) + 60 s`, with redacted evidence in
   `keycloak-token-safety.json`. This bound does not depend on past realm
   settings. Elapsed backup, restore and conversion time counts toward it.
   The deadline is an absolute time in the journal, so it survives
   interruption and restart. The 60 s margin covers host clock steps; it
   equals the Core JWT validator's default skew, and Keycloak itself checks
   `exp` with no skew. The access-token lifespans allowed by current
   settings are recorded only as a cross-check: they cover realm, implicit
   flow and client overrides, where `-1` means up to the SSO session
   maximum. `start-target` and the Compose guard refuse any token-serving
   start before the deadline. A refusal leaves the journal unchanged at
   `KEYCLOAK_IMPORTED`; resume with `start-target`, then
   `verify-target-flyway` and `validate-target`. Offline `kc.sh export` and
   `import` never serve tokens.

   The conversion fails closed if the revocation table cannot be read, if
   lifespans are missing or ambiguous, if the single-use-object SPI is
   reconfigured, or if any realm has an SMTP server. Action tokens (password
   reset, e-mail verification, admin-sent actions) are delivered by e-mail.
   Their consumed markers are lost, and admins can choose any per-request
   lifespan, so no setting bounds their reuse. The SMTP refusal stays as a
   conservative check, although the key replacement below already
   invalidates every historical action token. Redacted evidence is written
   once, mode 0600, under `DIR/.historical-evidence/OPERATION_ID/`.

   **Target-only key replacement.** Before the import, the helper writes a
   private import copy beside the source export (removed afterwards; the
   source export is unchanged). In every realm, `master` included, the copy
   disables each imported key provider (`enabled=false`, `active=false`)
   and adds a replacement of the same generated type and algorithm without
   key material. Keycloak 26.0.8 generates fresh keys for it on import.

   Keycloak verifies tokens only with enabled keys, and a merely passive key
   still verifies. Disabling the imported keys therefore invalidates every
   token issued with them: access and ID tokens (revoked or not, whatever
   their lifespan), refresh and offline tokens, every action link, consumed
   or not, and client-registration tokens. Core and MCP fetch the new JWKS
   when they start.

   Identities, credentials, clients, roles, memberships, subjects, issuer and
   audience are unchanged. Any provider holding imported (non-generated) key
   material fails closed. After the import, the identity comparison excludes
   only key providers. A separate check requires exactly the planned key
   change: each imported provider identical except disabled, and each
   replacement active with new material. Its redacted digest is journaled
   (`keycloakKeyReplacementSha256`, evidence `keycloak-key-replacement.json`).
   `start-target` and the Compose guard refuse any target start without it.
   Every historical session, token and action link ends; users and MCP
   clients sign in again.
5. **Operator validation.** Before cutover, sign in to the target issuer with
   an existing user through the normal authorization-code flow and confirm
   that the user reaches an existing project and is denied an unowned one.
   These checks need real user credentials and are not automated.
6. **Cutover — separate authorization.** `authorize-cutover --confirm
   "CUTOVER-HISTORICAL operation=ID target=INSTALLATION"` only records the
   decision. `release-target --confirm "RELEASE-HISTORICAL-TARGET
   operation=ID"` re-checks that the source is stopped, records the
   new-authoritative-write boundary and closes the journal; only then do the
   standalone maintenance guards allow normal `compose.sh up -d` (which
   restarts Core outside recovery-safe mode and starts the frontend). MCP
   client entries are switched only after their own Story 0294 checks.
   Declining cutover leaves the target closed.

### Fresh-cluster handoff for an already migrated installation

This is the bounded follow-up for an already migrated, identity-converged
standalone V108 installation. It does not replace the historical H2 migration.
Use the selected, verified Operations package and a separately authorized
maintenance window. The original source and authenticated archive are retained.

1. Use `python3 -I -B deploy.py fresh-cutover preflight --root SOURCE --backup-output
   BACKUP.age --recovery-identity IDENTITY --target-destination DESTINATION`
   to check the source, paths, required capacity, and current port assignments
   without entering preparation. Then, only after maintenance is authorized,
   run `python3 -I -B deploy.py fresh-cutover run --root SOURCE --backup-output
   BACKUP.age --recovery-identity IDENTITY --target-destination DESTINATION
   --operation-id UUID --confirm-production-run` from the verified tooling. The
   preparation prompt binds the exact source and destination. Use a new
   destination and an archive path outside both installations.
2. During validation, the frontend stays stopped. Open the generated sign-in
   URL in a private browser **on the migration host**. No container publishes a
   port. A temporary loopback relay forwards only the Keycloak login routes to
   the isolated target, and a loopback handler on the configured frontend port
   accepts the authorization callback. The helper uses the resulting token in memory to
   check read access to one existing project and denial to a second existing
   project. Do not complete credential resets, enrolment or other account changes
   during this check. If login, the callback, or either access check fails, the
   helper stops the target and records no validation pass.
3. Use `python3 -I -B deploy.py fresh-cutover reconcile SOURCE` for read-only
   status. `READY_FOR_SEPARATE_CUTOVER` means both stacks are stopped and the
   source journal holds the validated destination binding. Use the existing
   `historical_migration.py authorize-cutover` and `release-target` commands
   with `--target DESTINATION --operation-id UUID --fresh-backup BACKUP.age
   --confirm STATEMENT`. An empty statement prints the exact required statement
   without proceeding. Authorization records the decision alone; release
   rechecks the backup and both fences, records the new-write boundary, and
   uses the existing operational network transition.

Keep the source journal and original volumes with the retained source.
Operational startup keeps automatic restarts disabled until release verification
is durable. A completed release records a local binding to the same application
installation ID, the new Compose project, and the exact volumes. Ordinary
Compose restart, backup, ownership checks, Operations installation, and
standalone updates then use that binding without consulting the source.
Backups exclude that machine-local binding; recovery proves its own destination.
Future updates still require the normal signed compatibility declarations.

An interruption after the write boundary requires read-only reconciliation and
forward recovery. If the source journal already says `SUCCEEDED` but the local
binding could not be published, retrying the same authorized `release-target`
command verifies the completed release and finishes that publication only.

### Failure and recovery boundaries

- Failures while stopping the source or creating the backup (before any target
  write) close the operation as `FAILED_PRE_MUTATION` after re-proving the
  target volumes are still empty; the source is left stopped for the operator
  to restart, and a later operation archives the old journal. If the helper
  itself was killed in those stages, `close-pre-mutation --confirm
  "ABANDON-PRE-MUTATION operation=ID"` performs the same proof.
- From `RESTORE_POSSIBLE` onwards, any failure or uncertainty leaves the
  journal `INTERRUPTED`/`UNKNOWN`. The standalone maintenance guards then
  refuse ordinary Compose changes and backups. Nothing retries, rolls back,
  restores in place or cleans up automatically. `inspect-operation` reports
  the last proven stage without changing it.
- Historical restart is considered only before a new authoritative target
  write, after fencing the target and confirming source integrity. After
  `release-target`, recovery means restoring into a fresh destination with the
  target's newer state accounted for. The source containers, their H2 writable
  layer and the verified backup are never removed by the helper.

### Keycloak conversion evidence

Both the assessed historical Keycloak and the release's Keycloak are
26.0.8 (image `sha256:e447933b…`). Only the CLI path is supported: offline
`kc.sh export --dir … --users different_files` on a memory-backed H2 copy, and
`kc.sh import --dir … --override false` into the fresh PostgreSQL database.
Export files contain personal data, client credentials and password hashes;
they stay in private `/dev/shm` directories that the workflow removes after a
verified import. Admin Console partial exports, bootstrap realm JSON and H2
file copies are not transfer mechanisms. Upstream documents that events,
persisted sessions, workflow state and revoked tokens are not exported; the
full H2 state stays in the backup and users may need to sign in again.

An export → import → export round trip on the same 26.0.8 binary makes some
defaults explicit. When both images declare exactly 26.0.8, the comparison
applies the `keycloak-26.0.8-default-materialization-v1` profile, which
materializes only these defaults, each traced to 26.0.8 source:

| Field | Absent means | Source |
|---|---|---|
| realm `clientSessionIdleTimeout`, `clientSessionMaxLifespan`, `clientOfflineSessionIdleTimeout`, `clientOfflineSessionMaxLifespan` | `0` | JPA `RealmAdapter.getAttribute(name, 0)` |
| realm `oauth2DeviceCodeLifespan` / `oauth2DevicePollingInterval` | `600` / `5` | `OAuth2DeviceConfig` defaults |
| OIDC client `post.logout.redirect.uris` | `+` — both resolve to exactly the client's `redirectUris` | `OIDCAdvancedConfigWrapper.getPostLogoutRedirectUris`; import writes `+` in `DefaultExportImportManager.createClients` |
| bearer-only client `protocol` | `openid-connect` | `JpaRealmProvider.getClientScopes` ("Defaults to openid-connect"); `RepresentationToModel` import default |
| `userinfo.token.claim` on `oidc-acr-mapper`, `oidc-usersessionmodel-note-mapper`, `oidc-usermodel-realm-role-mapper`, `oidc-organization-membership-mapper` when `id.token.claim` is `true` | `true` | `OIDCAttributeMapperHelper.includeInUserInfo` backwards-compatibility branch; providers inherit `AbstractOIDCProtocolMapper.transformUserInfoToken` |
| order of `allowed-protocol-mapper-types` in the `allowed-protocol-mappers` registration policy (no duplicates) | order is immaterial | `ProtocolMappersClientRegistrationPolicy` uses `contains` only |

Any other difference — including an explicit post-logout allow-list, `+` with
extra URIs, a non-default timeout, a disabled userinfo claim, a protocol change
on a login-capable client, or a changed list membership — still fails closed.
A different or unknown Keycloak version gets the strict comparison. User
identities, credentials and memberships are always compared strictly.

The profile was validated on 2026-12-09 with a disposable, network-isolated
26.0.8 round trip using the repository realm plus one synthetic user: strict
comparison found 57 configuration paths in exactly the categories above; the
profiled comparison matched; user inventories matched. Earlier synthetic
evidence (authorization-code login with the same subject on both instances,
target token accepted by Core for an owned project and refused for an unowned
one) is unchanged. The bundled `devlog-core` client disables the password
grant, so password-grant probes are not credential tests. None of this proves
the historical installation's own identities; that is checked during the
authorized migration and by the operator sign-in step.

```sh
python3 -I historical_migration.py analyze-keycloak \
  --source-export /dev/shm/…/export --target-export /dev/shm/…-target \
  --semantic-profile keycloak-26.0.8-default-materialization-v1
```

Reference: [Keycloak 26.0.8 realm import/export](https://www.keycloak.org/docs/26.0.8/server_admin/#_export_import).
