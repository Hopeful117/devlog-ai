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

if [[ $# != 2 ]]; then
  printf 'Usage: %s BACKUP_SET.age AGE_IDENTITY_FILE\n' "$0" >&2
  exit 2
fi
[[ ! -L "$2" && -f "$2" && -r "$2" ]] || {
  printf 'Backup blocked: provide a readable, non-symlink age identity file.\n' >&2
  exit 2
}
backup_output=$(realpath -m "$1")
identity_file=$(realpath "$2")
cd "$root"

if [[ -z "${DEVLOG_MAINTENANCE_FD:-}" ]]; then
  exec python3 -I -B "$ops/maintenance.py" run-locked "$root" --compose-command backup.sh -- "$@"
fi
backup_mode=$(python3 -I -B "$ops/maintenance.py" backup-guard "$root" \
  --fd "${DEVLOG_MAINTENANCE_FD:-}")
project=$(<"$root/.project")
if [[ -e "$root/.compose-project" || -L "$root/.compose-project" ||
      -e "$root/.fresh-cutover-target.json" || -L "$root/.fresh-cutover-target.json" ]]; then
  project=$(python3 -I -B "$ops/maintenance.py" runtime-project "$root")
fi
if [[ "${DEVLOG_COMPOSE_PROJECT:-$project}" != "$project" \
      || "${DEVLOG_RECOVERY_SAFE_MODE:-false}" == "true" ]]; then
  printf 'Backup blocked: Compose execution does not match the installation identity.\n' >&2
  exit 2
fi

python3 -I -B - "$ops/recovery.py" "$root" "$backup_output" "$identity_file" <<'PY'
import importlib.util
import sys
from argparse import Namespace
spec = importlib.util.spec_from_file_location("devlog_recovery", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.preflight(Namespace(installation=sys.argv[2], output=sys.argv[3], identity=sys.argv[4]))
PY

# Snapshot only after all application writers and PostgreSQL have shut down
# cleanly. Record the original service set and restore only that set afterward.
services=(postgres keycloak ai-engine core frontend)
was_running=()
candidate="$(dirname "$backup_output")/.$(basename "$backup_output").candidate.$$.${RANDOM}"
[[ ! -e "$candidate" && ! -L "$candidate" ]] || {
  printf 'Backup blocked: candidate path already exists.\n' >&2
  exit 2
}
running=$("$ops/compose.sh" ps --format json | python3 -c '
import json,sys
for line in sys.stdin:
    if not line.strip(): continue
    item=json.loads(line)
    if item.get("State") == "running": print(item.get("Service", ""))
')
if [[ -n "$running" ]]; then
  if [[ "$backup_mode" == deployment ]]; then
    printf 'Backup blocked: deployment writers must already be stopped.\n' >&2
    exit 2
  fi
  mapfile -t was_running <<< "$running"
fi

cleanup_candidate_artifacts() {
  python3 - "$candidate" <<'PY' || return 1
from pathlib import Path
import sys
candidate = Path(sys.argv[1])
prefix = candidate.name + "."
for path in candidate.parent.iterdir():
    if path.name.startswith(prefix) and path.name.endswith(".partial"):
        if path.is_file() and not path.is_symlink():
            path.unlink()
PY
  rm -f -- "$candidate"
}

restore_services() {
  local status=$?
  local service
  for service in "${services[@]}"; do
    if [[ " ${was_running[*]} " == *" $service "* ]]; then
      "$ops/compose.sh" start "$service" >/dev/null 2>&1 || {
        printf 'Backup cleanup warning: could not restore service state for %s; run diagnose.sh.\n' "$service" >&2
        status=1
      }
    fi
  done
  cleanup_candidate_artifacts || {
    printf 'Backup cleanup warning: encrypted candidate artifacts may remain in the destination directory.\n' >&2
    status=1
  }
  exit "$status"
}
trap restore_services EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

for service in frontend core ai-engine keycloak postgres; do
  if [[ " ${was_running[*]} " == *" $service "* ]]; then
    "$ops/compose.sh" stop "$service" >/dev/null
  fi
done

remaining=$("$ops/compose.sh" ps --format json | python3 -c '
import json,sys
for line in sys.stdin:
    if line.strip():
        item=json.loads(line)
        if item.get("State") == "running": print(item.get("Service", ""))
')
if [[ -n "$remaining" ]]; then
  printf 'Backup blocked: one or more Compose writers remain running.\n' >&2
  exit 2
fi

python3 -I -B "$ops/recovery.py" backup \
  --installation "$root" --output "$candidate" --identity "$identity_file" >/dev/null

# Do not publish a verified candidate unless the original service state has
# also been restored successfully.
for service in "${services[@]}"; do
  if [[ " ${was_running[*]} " == *" $service "* ]]; then
    "$ops/compose.sh" start "$service" >/dev/null
  fi
done
was_running=()
trap - EXIT INT TERM HUP
if ! ln -- "$candidate" "$backup_output"; then
  cleanup_candidate_artifacts || true
  printf 'Backup blocked: output appeared during capture; refusing overwrite.\n' >&2
  exit 2
fi
cleanup_candidate_artifacts
if ! python3 -I - "$(dirname "$backup_output")" <<'PY'
import os
import sys

fd = os.open(sys.argv[1], os.O_RDONLY | os.O_DIRECTORY)
try:
    os.fsync(fd)
finally:
    os.close(fd)
PY
then
  printf 'Backup blocked: final backup path durability could not be verified.\n' >&2
  exit 2
fi
digest=$(sha256sum "$backup_output" | cut -d' ' -f1)
printf '{"result":"VERIFIED","backup":"%s","encryptedSha256":"%s"}\n' \
  "$backup_output" "$digest"
