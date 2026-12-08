#!/usr/bin/env bash
set -euo pipefail
set +x
root=$(cd "$(dirname "$0")" && pwd)
cd "$root"

read_secret() {
  local name=$1 pattern=$2 value
  if [[ ! -f "secrets/$name" || ! -r "secrets/$name" ]]; then
    printf 'Installation blocked: required local secret file secrets/%s is missing or unreadable.\n' "$name" >&2
    return 1
  fi
  value=$(<"secrets/$name")
  if [[ ! "$value" =~ $pattern ]]; then
    printf 'Installation blocked: local secret file secrets/%s has an invalid format.\n' "$name" >&2
    return 1
  fi
  printf '%s' "$value"
}

hex_secret='^[0-9a-f]{64}$'
read_secret postgres-bootstrap "$hex_secret" >/dev/null
DEVLOG_DB_PASSWORD=$(read_secret devlog-db "$hex_secret")
KEYCLOAK_DB_PASSWORD=$(read_secret keycloak-db "$hex_secret")
KC_DB_PASSWORD=$KEYCLOAK_DB_PASSWORD
KC_BOOTSTRAP_ADMIN_PASSWORD=$(read_secret keycloak-admin "$hex_secret")
DEVLOG_SERVICE_AUTH_SECRET=$(read_secret devlog-service-auth "$hex_secret")
DEVLOG_CREDENTIAL_ENCRYPTION_KEY=$(read_secret devlog-credential-encryption '^[A-Za-z0-9+/]{43}=$')
export DEVLOG_DB_PASSWORD KEYCLOAK_DB_PASSWORD KC_DB_PASSWORD KC_BOOTSTRAP_ADMIN_PASSWORD
export DEVLOG_SERVICE_AUTH_SECRET DEVLOG_CREDENTIAL_ENCRYPTION_KEY

installation_id="devlog-$(basename "$root" | tr -cd 'a-zA-Z0-9' | cut -c1-30)"
if [[ -f "$root/.project" ]]; then
  installation_id=$(<"$root/.project")
fi
[[ "$installation_id" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}$ ]] || {
  printf 'Installation blocked: invalid Compose project identity.\n' >&2
  exit 1
}
compose_project=${DEVLOG_COMPOSE_PROJECT:-$installation_id}
[[ "$compose_project" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}$ ]] || {
  printf 'Installation blocked: invalid Compose project identity.\n' >&2
  exit 1
}
export DEVLOG_STANDALONE_INSTALLATION_ID="$installation_id"
compose=(docker compose --env-file .env --project-name "$compose_project" -f compose.yaml)
if [[ "${DEVLOG_RECOVERY_SAFE_MODE:-false}" == "true" ]]; then
  [[ -f "$root/recovery.override.yaml" ]] || {
    printf 'Recovery blocked: isolated Compose override is missing.\n' >&2
    exit 1
  }
  export REPOSITORY_OBSERVATION_ENABLED=false
  export RETRIEVAL_BACKFILL_ENABLED=false
  export RETRIEVAL_ADR_INDEXING_ENABLED=false
  compose+=(-f recovery.override.yaml)
fi
if [[ "${1:-}" == provision-first-project ]]; then
  if [[ $# != 3 || ! "$installation_id" =~ ^devlog-[0-9a-f]{16}$ || ! -f .project ]]; then
    printf 'Usage from a fresh standalone installation: %s provision-first-project CONFIRMED_SUBJECT PROJECT_NAME\n' "$0" >&2
    exit 1
  fi
  if [[ -t 0 ]]; then
    if ! read -rs -p 'Fresh DevLog browser ID token (input hidden): ' identity_proof; then
      printf '\nProvisioning blocked: no identity proof was entered.\n' >&2
      exit 1
    fi
    printf '\n' >&2
    printf '%s\n' "$identity_proof" | "${compose[@]}" exec -T core \
      java -jar /app/app.jar provision-first-project "$installation_id" "$2" "$3"
    exit
  fi
  exec "${compose[@]}" exec -T core java -jar /app/app.jar provision-first-project "$installation_id" "$2" "$3"
fi
exec "${compose[@]}" "$@"
