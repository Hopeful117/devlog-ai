# DevLog AI standalone installation bundle

This bundle is a Linux/amd64 first-install foundation for the exact release
named by its release manifest. It is not a general deployment manager.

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
3. Check that the manifest is schema v2, names this exact release and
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
status. Data volumes are persistent. Backups, restoration, upgrades, rollback,
secret rotation, custom-domain TLS, and existing-installation migration are
outside this foundation.
