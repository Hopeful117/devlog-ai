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
directory and a `PREPARING` record for inspection; do not retry against those
resources blindly. Inspect and reconcile them before proceeding. This
preparation path must itself come from an independently verified release
bundle; `v0.4.0-rc.3` does not contain this Story 0297 change.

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

Use retention and recovery-key custody policies independent of the installation
and backup storage. Schedule a maintenance window appropriate to the full
shutdown, volume scan, encryption, authentication, and service restart. An old
application image is not a data rollback, and data restoration may discard
later writes. Existing-installation migration, destructive restore, automatic
activation, application rollback, secret rotation, and cloud backup remain
outside this workflow.

## Historical Compose migration

The historical-migration helper in this repository is not included in
`v0.4.0-rc.3` and is not an independently verified migration-manager release.
Its presence in source does not establish operational readiness or authorize its
use against an installation.
Do not treat these commands as an authorization to operate on an installation.
The approved Story 0297 procedure is sequential on the same host and requires
separate later authorization for maintenance/backup/migration and cutover.

The helper's read-only identity inventory records container/image identities,
Compose inputs, declared environment-file digests, ports and mounts without
reading container environments or emitting secret values. Store its descriptor
in a private location: it contains local configuration paths and fingerprints.
During the authorized maintenance window, after all historical services have
been stopped, `verify-stopped` rechecks the source identity and ensures no
running container still references its data. It streams the Keycloak
`/opt/keycloak/data` tree from the stopped source container to an in-memory
hashing reader; it does not write or modify the container.

The current source helper also has `backup-historical`, `verify-backup`,
`restore-volumes`, `export-keycloak`, and `import-keycloak` commands. They are
implementation/test interfaces only, not a released operator workflow. The
capture requires a private descriptor, a stopped and identity-matched source,
no running source-data mount users, the exact source credential-encryption
key, a verified persistent Story 0295 `age` pair, an operator-supplied recovery
identity, and a trusted separate destination with capacity. The resulting
archive is authenticated-encrypted and bound to the source fingerprint and
recovery recipient; verification fully decrypts, validates every member and
source identity before publication.

The synthetic fresh-volume restore verifies release/installation binding,
rejects pre-existing target volumes, and restores only PostgreSQL, AI Engine,
and workspace data without starting services. The Keycloak export command
uses the stopped source's exact image against a memory-backed copy of H2.
`import-keycloak` requires the target PostgreSQL service to be the only running
target service. It provisions the target Keycloak database and role using the
authenticated historical PostgreSQL superuser credentials staged in private
memory-backed storage, executes the selected release's digest-pinned Keycloak
CLI import, and requires a post-import export comparison before it can advance
the operation journal. A disposable Keycloak 26.0.8 H2-export to PostgreSQL
import/export exercise was performed on an internal-only Docker network. The
offline import/export commands ran, but the strict realm configuration
comparison detected Keycloak-normalized values (including default timeout
attributes, client/protocol-mapper settings, and registration-policy lists);
the comparator correctly failed closed. A password-grant probe also returned
HTTP 400 and did not pass. The probe used a grant disabled on the bundled
`devlog-core` client (`directAccessGrantsEnabled: false`), so it was not a valid
credential-usability test and does not establish why authentication failed. The
supported client flow is interactive authorization code; the synthetic user
completed that flow against both the H2 source and PostgreSQL-backed target
with the same OIDC subject. A target-issued token also reached Core: the
synthetic `PROJECT_OWNER` received HTTP 200 for its project and HTTP 404 for an
existing unowned project. This is positive synthetic credential/authorization
evidence, not proof of all historical identities, credentials, or authorization
relationships. Do not relax the configuration comparison without defining and
testing an explicit, semantically safe normalization contract.
Neither helper establishes full application data/authorization preservation,
Flyway V106 behavior on the restored database, controlled Core startup, health,
or cutover. No live capture, restore, or migration has been performed. Do not
execute the helpers until the separate operational authorization and all Story
0297 preconditions are satisfied.

`start-target` durably records the Flyway-possible boundary, then invokes the
selected installation's Compose entry point with image pulls disabled and
recovery-safe mode enabled for PostgreSQL, Keycloak, AI Engine, and Core only;
it does not start the frontend or assert service health. A nonzero result leaves
the operation unresolved. After extracting a redacted target history and
independently establishing that the supplied SQL directory belongs to the
verified target, operation-bound `verify-flyway --expected-latest 106` compares
checksums and records success only when V106 is present. This evidence still
does not validate the data transformation or authorization behavior.
`inspect-operation` reports the journal without clearing or resolving it.

An interrupted operation can be inspected without changing its journal:

```sh
python3 -I historical_migration.py inspect-operation --target /path/to/installation
```

This is evidence reporting only. An unresolved stage is never cleared or
authorized for retry by this command; reconcile source and target state under
the operation owner before any further mutation.

The official target evaluated first is `v0.4.0-rc.3` (manifest SHA-256
`ff8a194015ca0122c2b1d6c1abc7f2ff5624d7f7535457cd52eab754b3891b9a`).
Its source and the observed application image tag both contain the same
V1–V105 Flyway migration files, byte-for-byte; the historical database's
installed checksums still require read-only verification against the protected
capture. `rc.3` provides no historical-migration declaration or migration
helper. Its Keycloak and PostgreSQL artifacts identify Keycloak 26.0.8 and
PostgreSQL 17.12/pgvector 0.8.7. The assessed historical Keycloak image is
also 26.0.8, and the historical Postgres image's available registry digests
match the release. These identities do not by themselves prove data migration
or successful target startup.

For Keycloak, preserve the complete historical container writable layer in the
authenticated Story 0295-derived backup. On a protected copy of the stopped
source data, use the exact Keycloak 26.0.8 image's offline `kc.sh export
--dir ... --users different_files` command. Import the resulting full CLI export
into the fresh standalone PostgreSQL-backed Keycloak database with the same
Keycloak version and `kc.sh import --dir ... --override false`. Keep export
files in a private memory-backed location; they contain personal data, client
credentials and password hashes. Do not use the Admin Console partial export,
startup bootstrap realm JSON, a live database copy, or an H2-to-PostgreSQL file
copy as the transfer mechanism.

The CLI export/import is a realm and user transfer, not a complete Keycloak
backup: upstream documents that user/admin events, persisted sessions,
workflow state and revoked tokens are not exported. The full H2 state remains
preserved in the verified backup; users may need to authenticate again. After
import and target export, compare offline inventories without printing their
contents:

```sh
python3 -I historical_migration.py compare-keycloak \
  --source-export /dev/shm/devlog-keycloak-source-export \
  --target-export /dev/shm/devlog-keycloak-target-export
```

The comparison binds realm configuration, stable user IDs, credentials,
attributes, role/group membership and client configuration by digests. It is
focused evidence only; it does not replace the required authenticated login and
Core project-authorization checks. The upstream procedure is documented in
[Keycloak 26.0.8 realm import/export](https://www.keycloak.org/docs/26.0.8/server_admin/#_export_import).
