#!/usr/bin/env bash
set -euo pipefail
set +x
ops=$(cd "$(dirname "$0")" && pwd)
# The operations shim provides DEVLOG_INSTALL_ROOT. Running a script directly from an
# installation root remains supported; a versioned operations directory always holds
# operations-manifest.json, so it can never be mistaken for an installation root.
root=${DEVLOG_INSTALL_ROOT:-}
if [[ -z "$root" ]]; then
  [[ ! -e "$ops/operations-manifest.json" ]] || {
    printf 'Installation blocked: operations entry point requires DEVLOG_INSTALL_ROOT.\n' >&2
    exit 1
  }
  root=$ops
fi
cd "$root"

compose_command=${1:-}
source_recovery_config=false
if [[ "$compose_command" == source-recovery-config ]]; then
  # Resolve the operational profile without lifting the maintenance fence.
  [[ $# == 1 ]] || exit 1
  source_recovery_config=true
  compose_command=config
  set -- config --format json
  unset DEVLOG_COMPOSE_RELEASE_DIGEST DEVLOG_RECOVERY_SAFE_MODE DEVLOG_MAINTENANCE_FD DEVLOG_COMPOSE_PROJECT
fi
if [[ "$compose_command" == -* || -L "$root/.active-release" || -L "$root/releases" ]]; then
  printf 'Installation blocked: unsupported Compose invocation or unsafe release selector.\n' >&2
  exit 1
fi
# Installation paths, image pins and application settings come from the
# selected Compose input and this installation's .env, not ambient overrides.
unset COMPOSE_FILE COMPOSE_ENV_FILES CORE_IMAGE AI_ENGINE_IMAGE FRONTEND_IMAGE \
  POSTGRES_IMAGE KEYCLOAK_IMAGE FRONTEND_PORT KEYCLOAK_ISSUER_URI \
  KEYCLOAK_ISSUER_ORIGIN AI_ENGINE_PUBLIC_BASE_URL \
  LLM_PROVIDER LLM_MODEL LLM_MAX_RETRIES EMBEDDING_PROVIDER ANTHROPIC_WORKSPACE_ID \
  CHATGPT_OAUTH_ENABLED CHATGPT_REDIRECT_URI CHATGPT_EXT_AGENT_HOST_ID \
  REPOSITORY_OBSERVATION_ENABLED RETRIEVAL_BACKFILL_ENABLED RETRIEVAL_ADR_INDEXING_ENABLED \
  RETRIEVAL_ADR_ADMIN_TRIGGER_ENABLED RETRIEVAL_ADR_SEMANTIC_ENABLED \
  RETRIEVAL_LEXICAL_FULLTEXT_ENABLED RETRIEVAL_STORY_LEXICAL_ENABLED RETRIEVAL_EMBEDDING_MODEL \
  RETRIEVAL_EMBEDDING_SPACE_PROVIDER RETRIEVAL_EMBEDDING_SPACE_RESOLVED_MODEL \
  RETRIEVAL_EMBEDDING_SPACE_PROFILE RETRIEVAL_EMBEDDING_QUOTA_PROVIDER \
  RETRIEVAL_EMBEDDING_QUOTA_SCOPE RETRIEVAL_EMBEDDING_QUOTA_AGENT_RESUME_ENABLED \
  REPOSITORY_CONTEXT_MAX_TOKENS REPOSITORY_CONTEXT_DOCUMENT_MAX_CHARS \
  REPOSITORY_CONTEXT_DOCUMENT_MAX_TOTAL_CHARS AI_ENGINE_READ_TIMEOUT DEVICE_BASE_URL \
  KEYCLOAK_MCP_ACTOR_CLIENT_ID KEYCLOAK_MCP_AGENT_PRINCIPAL_ID KEYCLOAK_MCP_AGENT_PROJECTS \
  KEYCLOAK_MCP_CLIENT_DECISION_PROJECTS KEYCLOAK_MCP_PROJECT_ADMINISTRATION_ENABLED
export INSTALL_ROOT="$root"
selected_release_digest=${DEVLOG_COMPOSE_RELEASE_DIGEST:-}
if [[ -n "$selected_release_digest" ]]; then
  [[ "$selected_release_digest" =~ ^[0-9a-f]{64}$ ]] || {
    printf 'Installation blocked: staged release selector is malformed.\n' >&2
    exit 1
  }
  python3 -I -B "$ops/maintenance.py" compose-release-guard "$root" \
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
      exec python3 -I -B "$ops/maintenance.py" run-locked "$root" --compose-command compose.sh -- "$@"
    fi
    ;;
esac
guard_command=$compose_command
if [[ "$compose_command" == personal-project-owner ]]; then
  case "${2:-}" in
    plan) guard_command=personal-project-owner:plan ;;
    enroll) guard_command=personal-project-owner:enroll ;;
    revoke-operator) guard_command=personal-project-owner:revoke-operator ;;
    authorize|apply) guard_command=personal-project-owner:apply ;;
    revoke-authorization) guard_command=personal-project-owner:revoke-authorization ;;
    reconcile) guard_command=personal-project-owner:reconcile ;;
    *) printf 'Personal ownership recovery blocked: unsupported operation.\n' >&2; exit 1 ;;
  esac
fi
if [[ "$compose_command" == personal-installation-baseline ]]; then
  case "${2:-}" in
    assess) guard_command=personal-installation-baseline:assess ;;
    authorize) guard_command=personal-installation-baseline:authorize ;;
    apply) guard_command=personal-installation-baseline:apply ;;
    reconcile) guard_command=personal-installation-baseline:reconcile ;;
    successor) guard_command=personal-installation-baseline:successor ;;
    revoke) guard_command=personal-installation-baseline:revoke ;;
    *) printf 'Prospective installation baseline blocked: unsupported operation.\n' >&2; exit 1 ;;
  esac
fi
python3 -I -B "$ops/maintenance.py" compose-guard "$root" \
  --fd "${DEVLOG_MAINTENANCE_FD:-}" --compose-command "$guard_command"

read_secret() {
  local name=$1 pattern=$2 value
  if [[ ! -f "secrets/$name" || ! -r "secrets/$name" ]]; then
    printf 'Installation blocked: required local secret file secrets/%s is missing or unreadable.\n' "$name" >&2
    return 1
  fi
  value=$(<"secrets/$name")
  # Canonical form is the value plus at most one LF. $(<file) drops every
  # trailing LF, so the raw byte count rejects extra terminators.
  if (( $(wc -c < "secrets/$name") - ${#value} > 1 )) || [[ ! "$value" =~ $pattern ]]; then
    printf 'Installation blocked: local secret file secrets/%s has an invalid format.\n' "$name" >&2
    return 1
  fi
  printf '%s' "$value"
}

# Provider credentials are optional local secret files; an absent file means
# no credential, never an ambient environment value.
read_optional_secret() {
  local name=$1 value
  if [[ ! -e "secrets/$name" && ! -L "secrets/$name" ]]; then
    return 0
  fi
  if [[ -L "secrets/$name" || ! -f "secrets/$name" || ! -r "secrets/$name" ]]; then
    printf 'Installation blocked: optional local secret file secrets/%s is unsafe or unreadable.\n' "$name" >&2
    return 1
  fi
  value=$(<"secrets/$name")
  if (( $(wc -c < "secrets/$name") - ${#value} > 1 )) || [[ ! "$value" =~ ^[[:graph:]]+$ || ${#value} -gt 4096 ]]; then
    printf 'Installation blocked: optional local secret file secrets/%s has an invalid format.\n' "$name" >&2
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
LLM_API_KEY=$(read_optional_secret llm-api-key)
EMBEDDING_API_KEY=$(read_optional_secret embedding-api-key)
ANTHROPIC_API_KEY=$(read_optional_secret anthropic-api-key)
GEMINI_API_KEY=$(read_optional_secret gemini-api-key)
GOOGLE_API_KEY=$(read_optional_secret google-api-key)
OPENROUTER_API_KEY=$(read_optional_secret openrouter-api-key)
export LLM_API_KEY EMBEDDING_API_KEY ANTHROPIC_API_KEY GEMINI_API_KEY GOOGLE_API_KEY OPENROUTER_API_KEY

installation_id="devlog-$(basename "$root" | tr -cd 'a-zA-Z0-9' | cut -c1-30)"
if [[ -f "$root/.project" ]]; then
  installation_id=$(<"$root/.project")
fi
[[ "$installation_id" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}$ ]] || {
  printf 'Installation blocked: invalid Compose project identity.\n' >&2
  exit 1
}
compose_project_identity=$installation_id
if [[ -e "$root/.compose-project" || -L "$root/.compose-project" ]]; then
  [[ ! -L "$root/.compose-project" && -f "$root/.compose-project" ]] || {
    printf 'Installation blocked: Compose project binding is unsafe.\n' >&2
    exit 1
  }
  read -r binding_uid binding_mode binding_links < <(stat -c '%u %a %h' -- "$root/.compose-project") || {
    printf 'Installation blocked: Compose project binding metadata is unavailable.\n' >&2
    exit 1
  }
  [[ "$binding_uid" == "$EUID" && "$binding_mode" == "600" && "$binding_links" == "1" ]] || {
    printf 'Installation blocked: Compose project binding ownership or permissions are unsafe.\n' >&2
    exit 1
  }
  compose_project_identity=$(<"$root/.compose-project")
  [[ "$compose_project_identity" =~ ^dlrestore-[0-9a-f]{16}$ ]] || {
    printf 'Installation blocked: Compose project binding is malformed.\n' >&2
    exit 1
  }
fi
compose_project=${DEVLOG_COMPOSE_PROJECT:-$compose_project_identity}
[[ "$compose_project" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}$ ]] || {
  printf 'Installation blocked: invalid Compose project identity.\n' >&2
  exit 1
}
if [[ "$compose_project" != "$compose_project_identity" &&
      ( "$compose_project_identity" != "$installation_id" || "${DEVLOG_RECOVERY_SAFE_MODE:-false}" != "true" ) ]]; then
  printf 'Installation blocked: Compose project override does not match the installation binding.\n' >&2
  exit 1
fi
if [[ -f "$root/.fresh-cutover-target.json" && "${DEVLOG_RECOVERY_SAFE_MODE:-false}" == "true" && "$compose_command" == up ]]; then
  # A bare up starts every service. The preparer must name its closed service set.
  case "${@: -1}" in
    postgres|keycloak|ai-engine|core) ;;
    *) printf 'Recovery blocked: fresh validation must name backend services.\n' >&2; exit 1 ;;
  esac
  for arg in "${@:2}"; do
    if [[ "$arg" == frontend ]]; then
      printf 'Recovery blocked: frontend must remain stopped during fresh validation.\n' >&2
      exit 1
    fi
  done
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
  profile=operational
  if [[ "$source_recovery_config" == false ]]; then
    profile=$(python3 -I -B "$ops/maintenance.py" compose-profile "$root" --compose-command "$active_digest")
  fi
  if [[ "$profile" == maintenance ]]; then
    [[ -f "$release_dir/compose-maintenance.yaml" && ! -L "$release_dir/compose-maintenance.yaml" ]] || {
      printf 'Installation blocked: migration-safe Compose profile is missing.\n' >&2
      exit 1
    }
    compose_file="$release_dir/compose-maintenance.yaml"
  fi
fi
compose=(docker compose --env-file .env --project-name "$compose_project" -f "$compose_file")
if [[ -e "$root/.target-network.override.yaml" || -L "$root/.target-network.override.yaml" ]]; then
  python3 -I - "$root" "$installation_id" <<'PY'
import json,os,stat,sys
from pathlib import Path
root=Path(sys.argv[1]); installation=sys.argv[2]
record_path=root/".target-preparation.json"; override=root/".target-network.override.yaml"
try:
    record=json.loads(record_path.read_text(encoding="utf-8"))
    network=record["network"]; subnet=network["subnet"]
    info=override.stat(follow_symlinks=False)
    expected=("networks:\n  default:\n    ipam:\n      config:\n        - subnet: "+subnet+"\n").encode("ascii")
    if (record["installationId"]!=installation or network["name"]!=installation+"_default"
            or not network["internal"] or not isinstance(subnet,str)
            or not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid()
            or info.st_nlink!=1 or stat.S_IMODE(info.st_mode)!=0o600
            or override.is_symlink() or override.read_bytes()!=expected):
        raise ValueError
except (OSError,UnicodeError,ValueError,KeyError,TypeError):
    raise SystemExit(1)
PY
  compose+=(-f "$root/.target-network.override.yaml")
fi
if [[ "${DEVLOG_RECOVERY_SAFE_MODE:-false}" == "true" ]]; then
  [[ -f "$root/recovery.override.yaml" ]] || {
    printf 'Recovery blocked: isolated Compose override is missing.\n' >&2
    exit 1
  }
  export REPOSITORY_OBSERVATION_ENABLED=false
  export RETRIEVAL_BACKFILL_ENABLED=false
  export RETRIEVAL_ADR_INDEXING_ENABLED=false
  # Isolated recovery keeps AI provider selection and credentials disabled.
  export LLM_PROVIDER= EMBEDDING_PROVIDER= CHATGPT_OAUTH_ENABLED=false
  for credential in LLM_API_KEY EMBEDDING_API_KEY ANTHROPIC_API_KEY GEMINI_API_KEY \
    GOOGLE_API_KEY OPENROUTER_API_KEY; do
    export "$credential="
  done
  compose+=(-f "$root/recovery.override.yaml")
fi
if [[ "${1:-}" == recover-project-owner ]]; then
  # plan:  compose.sh recover-project-owner plan DESTINATION MEMBERSHIP...          (read-only)
  # apply: compose.sh recover-project-owner apply DESTINATION PLAN_DIGEST MEMBERSHIP...  (token on stdin)
  if [[ $# -lt 4 || ( "${2:-}" != plan && "${2:-}" != apply ) || ! "$installation_id" =~ ^devlog-[0-9a-f]{16}$ || ! -f .project ]]; then
    printf 'Usage from an installed standalone: %s recover-project-owner plan DESTINATION MEMBERSHIP...\n' "$0" >&2
    printf '       %s recover-project-owner apply DESTINATION PLAN_DIGEST MEMBERSHIP...\n' "$0" >&2
    exit 1
  fi
  # Story 0297: refuse a selection with two memberships on one project before anything is
  # prompted or applied. Core validates per membership against the pre-state only.
  if [[ "$2" == plan ]]; then selection=("${@:4}"); else selection=("${@:5}"); fi
  python3 -I -B "$ops/installation_identity.py" owner-selection "$root" "${selection[@]}" >/dev/null || exit 1
  if [[ "$2" == apply && -t 0 ]]; then
    if ! read -rs -p 'Fresh DevLog browser ID token of the destination (input hidden): ' identity_proof; then
      printf '\nOwnership recovery blocked: no identity proof was entered.\n' >&2
      exit 1
    fi
    printf '\n' >&2
    printf '%s\n' "$identity_proof" | "${compose[@]}" exec -T core \
      java -jar /app/app.jar recover-project-owner "$2" "$installation_id" "${@:3}"
    exit
  fi
  exec "${compose[@]}" exec -T core java -jar /app/app.jar recover-project-owner "$2" "$installation_id" "${@:3}"
fi
if [[ "${1:-}" == personal-project-owner ]]; then
  # This command is accepted only from the selected Operations additive-owner manager
  # while it holds the installation maintenance descriptor.
  if [[ $# -lt 4 || -z "${DEVLOG_MAINTENANCE_FD:-}" \
        || ! "$installation_id" =~ ^devlog-[0-9a-f]{16}$ || ! -f .project \
        || "${3:-}" != "$installation_id" ]]; then
    printf 'Personal ownership recovery blocked: selected protected Operations manager required.\n' >&2
    exit 1
  fi
  # Operations already supplies the installation identity. Validate it here and
  # forward the typed Core contract unchanged; injecting it again shifts every
  # command's positional arguments and makes Core refuse the request.
  exec "${compose[@]}" exec -T core java -jar /app/app.jar personal-project-owner "${@:2}"
fi
if [[ "${1:-}" == personal-installation-baseline ]]; then
  # Only the selected prospective-baseline workflow may reach the typed Core command.
  # Shortest valid call: reconcile OPERATION_ID. Core requires each mode's exact argument count.
  if [[ $# -lt 3 || -z "${DEVLOG_MAINTENANCE_FD:-}" \
        || ! "$installation_id" =~ ^devlog-[0-9a-f]{16}$ || ! -f .project ]]; then
    printf 'Prospective installation baseline blocked: selected protected Operations manager required.\n' >&2
    exit 1
  fi
  exec "${compose[@]}" exec -T core java -jar /app/app.jar \
    personal-installation-baseline "$2" "$installation_id" "${@:3}"
fi
if [[ "${1:-}" == assign-project-owner ]]; then
  # Story 0297 (V108): explicit assignment to ownerless projects only.
  # plan:  compose.sh assign-project-owner plan DESTINATION PROJECT_ID...               (read-only)
  # apply: compose.sh assign-project-owner apply DESTINATION PLAN_DIGEST PROJECT_ID...  (token on stdin)
  if [[ $# -lt 4 || ( "${2:-}" != plan && "${2:-}" != apply ) || ! "$installation_id" =~ ^devlog-[0-9a-f]{16}$ || ! -f .project ]]; then
    printf 'Usage from an installed standalone: %s assign-project-owner plan DESTINATION PROJECT_ID...\n' "$0" >&2
    printf '       %s assign-project-owner apply DESTINATION PLAN_DIGEST PROJECT_ID...\n' "$0" >&2
    exit 1
  fi
  if [[ "$2" == apply && -t 0 ]]; then
    if ! read -rs -p 'Fresh DevLog browser ID token of the destination (input hidden): ' identity_proof; then
      printf '\nOwnership assignment blocked: no identity proof was entered.\n' >&2
      exit 1
    fi
    printf '\n' >&2
    printf '%s\n' "$identity_proof" | "${compose[@]}" exec -T core \
      java -jar /app/app.jar assign-project-owner "$2" "$installation_id" "${@:3}"
    exit
  fi
  exec "${compose[@]}" exec -T core java -jar /app/app.jar assign-project-owner "$2" "$installation_id" "${@:3}"
fi
if [[ "${1:-}" == projects ]]; then
  # Story 0322 (ADR-095 D3): the operator lists, follows, archives and deletes projects.
  # Core prints a plan, the operator types the slug, then Core applies exactly that plan.
  projects_usage() {
    printf 'Usage from an installed standalone:\n' >&2
    printf '  %s projects list\n' "$0" >&2
    printf '  %s projects add NAME REPOSITORY_URL [BRANCH]\n' "$0" >&2
    printf '  %s projects source SLUG REPOSITORY_ID follow|unfollow\n' "$0" >&2
    printf '  %s projects agent SLUG open|close\n' "$0" >&2
    printf '  %s projects archive|reactivate|delete SLUG\n' "$0" >&2
    exit 1
  }
  [[ "$installation_id" =~ ^devlog-[0-9a-f]{16}$ && -f .project ]] || projects_usage
  # An older Core does not know this command and would start a second application instead.
  if ! grep -q KEYCLOAK_MCP_PROJECT_ADMINISTRATION_ENABLED "$compose_file"; then
    printf 'Nothing was changed: the installed DevLog version has no "projects" command. Update it first.\n' >&2
    exit 1
  fi
  projects_core() {
    # stdin stays for the operator's answers.
    "${compose[@]}" exec -T core java -jar /app/app.jar projects "$1" "$installation_id" "${@:2}" </dev/null
  }
  projects_ask() {
    local answer=
    printf '%s' "$1" >&2
    IFS= read -r answer || true
    if [[ "$answer" != "$2" ]]; then
      printf '\nNothing was changed: the confirmation does not match.\n' >&2
      exit 1
    fi
  }
  if [[ "${2:-}" == add && ( $# == 4 || $# == 5 ) ]]; then
    # Story 0323. An older Core answers with its own usage, before anything is asked.
    projects_plan=$(projects_core plan-creation "$3" "$4" "${5:--}") || exit 1
    projects_slug=$(sed -n 's/^slug=\([a-z0-9][a-z0-9-]*\)$/\1/p' <<<"$projects_plan")
    projects_branch=$(sed -n 's/^branch=\([A-Za-z0-9_][A-Za-z0-9._/+#@-]*\)$/\1/p' <<<"$projects_plan")
    projects_digest=$(sed -n '$s/^digest=\([0-9a-f]\{64\}\)$/\1/p' <<<"$projects_plan")
    if [[ -z "$projects_slug" || -z "$projects_branch" || -z "$projects_digest" ]]; then
      printf 'Nothing was changed: Core returned no usable plan.\n' >&2
      exit 1
    fi
    sed '/^slug=/,$d' <<<"$projects_plan"
    projects_ask "Type the project slug to confirm: " "$projects_slug"
    projects_core apply-creation "$3" "$4" "$projects_branch" "$projects_digest"
    exit
  fi
  projects_repository=-
  case "${2:-}:$#:${5:-}" in
    list:2:) projects_core list; exit ;;
    source:5:follow) projects_operation=FOLLOW_SOURCE projects_repository=$4 ;;
    source:5:unfollow) projects_operation=UNFOLLOW_SOURCE projects_repository=$4 ;;
    agent:4:)
      case "$4" in
        open) projects_operation=OPEN_TO_AGENT ;;
        close) projects_operation=CLOSE_TO_AGENT ;;
        *) projects_usage ;;
      esac ;;
    archive:3:) projects_operation=ARCHIVE ;;
    reactivate:3:) projects_operation=REACTIVATE ;;
    delete:3:) projects_operation=DELETE ;;
    *) projects_usage ;;
  esac
  projects_slug=$3
  projects_plan=$(projects_core plan "$projects_operation" "$projects_slug" "$projects_repository") || exit 1
  # Core writes these three lines last; stored text cannot add a line to the plan.
  projects_digest=$(sed -n '$s/^digest=\([0-9a-f]\{64\}\)$/\1/p' <<<"$projects_plan")
  projects_changes=$(sed -n 's/^changes=\(true\|false\)$/\1/p' <<<"$projects_plan")
  projects_knowledge=$(sed -n 's/^accepted-knowledge=\([0-9]\{1,\}\)$/\1/p' <<<"$projects_plan")
  if [[ -z "$projects_digest" || -z "$projects_changes" || -z "$projects_knowledge" ]]; then
    printf 'Nothing was changed: Core returned no usable plan.\n' >&2
    exit 1
  fi
  sed '/^accepted-knowledge=/,$d' <<<"$projects_plan"
  if [[ "$projects_changes" == false ]]; then
    printf 'Already in this state: nothing to change.\n'
    exit 0
  fi
  if [[ "$projects_operation" == DELETE ]]; then
    printf 'This deletes the project permanently. The Git repository itself is not touched.\n'
  fi
  projects_ask "Type the project slug to confirm: " "$projects_slug"
  projects_confirmed=()
  if [[ "$projects_operation" == DELETE && "$projects_knowledge" != 0 ]]; then
    projects_ask "It holds $projects_knowledge accepted knowledge item(s), lost for good. Type DELETE KNOWLEDGE to confirm: " \
      'DELETE KNOWLEDGE'
    projects_confirmed=(--accepted-knowledge-confirmed)
  fi
  projects_core apply "$projects_operation" "$projects_slug" "$projects_repository" "$projects_digest" \
    ${projects_confirmed[@]+"${projects_confirmed[@]}"}
  exit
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
