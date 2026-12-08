#!/usr/bin/env bash
set -euo pipefail
set +x
root=$(cd "$(dirname "$0")" && pwd)
cd "$root"

compose_command=${1:-}
if [[ "$compose_command" == -* || -L "$root/.active-release" || -L "$root/releases" ]]; then
  printf 'Installation blocked: unsupported Compose invocation or unsafe release selector.\n' >&2
  exit 1
fi
# Installation paths, image pins and application settings come from the
# selected Compose input and this installation's .env, not ambient overrides.
unset COMPOSE_FILE COMPOSE_ENV_FILES CORE_IMAGE AI_ENGINE_IMAGE FRONTEND_IMAGE \
  POSTGRES_IMAGE KEYCLOAK_IMAGE FRONTEND_PORT KEYCLOAK_ISSUER_URI \
  KEYCLOAK_ISSUER_ORIGIN AI_ENGINE_PUBLIC_BASE_URL
export INSTALL_ROOT="$root"
selected_release_digest=${DEVLOG_COMPOSE_RELEASE_DIGEST:-}
if [[ -n "$selected_release_digest" ]]; then
  [[ "$selected_release_digest" =~ ^[0-9a-f]{64}$ ]] || {
    printf 'Installation blocked: staged release selector is malformed.\n' >&2
    exit 1
  }
  python3 -I "$root/maintenance.py" compose-release-guard "$root" \
    --fd "${DEVLOG_MAINTENANCE_FD:-}" --compose-command "$selected_release_digest"
fi
case "$compose_command" in
  up|start|restart|stop|down|kill|pause|unpause|rm|create|run|watch|scale)
    for arg in "${@:2}"; do
      case "$arg" in
        -p|-p?*|--project-name|--project-name=*|-f|-f?*|--file|--file=*|\
        --project-directory|--project-directory=*|--env-file|--env-file=*)
          printf 'Installation blocked: Compose project and files are selected by this installation.\n' >&2
          exit 1
          ;;
      esac
    done
    if [[ -z "${DEVLOG_MAINTENANCE_FD:-}" ]]; then
      exec python3 -I "$root/maintenance.py" run-locked "$root" --compose-command compose.sh -- "$@"
    fi
    ;;
esac
python3 -I "$root/maintenance.py" compose-guard "$root" \
  --fd "${DEVLOG_MAINTENANCE_FD:-}" --compose-command "$compose_command"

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
if [[ "${DEVLOG_RECOVERY_SAFE_MODE:-false}" != "true" && "$compose_project" != "$installation_id" ]]; then
  printf 'Installation blocked: Compose project override does not match .project identity.\n' >&2
  exit 1
fi
export DEVLOG_STANDALONE_INSTALLATION_ID="$installation_id"
compose_file="$root/compose.yaml"
if [[ -n "$selected_release_digest" || -f "$root/.active-release" ]]; then
  active_digest=$selected_release_digest
  if [[ -z "$active_digest" ]]; then active_digest=$(<"$root/.active-release"); fi
  [[ "$active_digest" =~ ^[0-9a-f]{64}$ ]] || {
    printf 'Installation blocked: active release selector is malformed.\n' >&2
    exit 1
  }
  release_dir="$root/releases/$active_digest"
  [[ -d "$release_dir" && ! -L "$release_dir" && -f "$release_dir/release-manifest.json" && ! -L "$release_dir/release-manifest.json" ]] || {
    printf 'Installation blocked: selected immutable release is incomplete.\n' >&2
    exit 1
  }
  [[ "$(sha256sum "$release_dir/release-manifest.json" | cut -d' ' -f1)" == "$active_digest" ]] || {
    printf 'Installation blocked: selected release manifest digest mismatch.\n' >&2
    exit 1
  }
  [[ -f "$release_dir/compose.yaml" && ! -L "$release_dir/compose.yaml" ]] || {
    printf 'Installation blocked: selected release Compose input is missing.\n' >&2
    exit 1
  }
  compose_file="$release_dir/compose.yaml"
  profile=$(python3 -I "$root/maintenance.py" compose-profile "$root" --compose-command "$active_digest")
  if [[ "$profile" == maintenance ]]; then
    [[ -f "$release_dir/compose-maintenance.yaml" && ! -L "$release_dir/compose-maintenance.yaml" ]] || {
      printf 'Installation blocked: migration-safe Compose profile is missing.\n' >&2
      exit 1
    }
    compose_file="$release_dir/compose-maintenance.yaml"
  fi
fi
compose=(docker compose --env-file .env --project-name "$compose_project" -f "$compose_file")
if [[ "${DEVLOG_RECOVERY_SAFE_MODE:-false}" == "true" ]]; then
  [[ -f "$root/recovery.override.yaml" ]] || {
    printf 'Recovery blocked: isolated Compose override is missing.\n' >&2
    exit 1
  }
  export REPOSITORY_OBSERVATION_ENABLED=false
  export RETRIEVAL_BACKFILL_ENABLED=false
  export RETRIEVAL_ADR_INDEXING_ENABLED=false
  compose+=(-f "$root/recovery.override.yaml")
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
