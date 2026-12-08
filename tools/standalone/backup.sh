#!/usr/bin/env bash
set -euo pipefail
set +x

root=$(cd "$(dirname "$0")" && pwd)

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

python3 -I - "$root/recovery.py" "$root" "$backup_output" "$identity_file" <<'PY'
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
while IFS= read -r service; do
  [[ -n "$service" ]] && was_running+=("$service")
done < <("$root/compose.sh" ps --format json | python3 -c '
import json,sys
for line in sys.stdin:
    if not line.strip(): continue
    item=json.loads(line)
    if item.get("State") == "running": print(item.get("Service", ""))
')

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
      "$root/compose.sh" start "$service" >/dev/null 2>&1 || {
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
    "$root/compose.sh" stop "$service" >/dev/null
  fi
done

remaining=$("$root/compose.sh" ps --format json | python3 -c '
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

python3 -I "$root/recovery.py" backup \
  --installation "$root" --output "$candidate" --identity "$identity_file" >/dev/null

# Do not publish a verified candidate unless the original service state has
# also been restored successfully.
for service in "${services[@]}"; do
  if [[ " ${was_running[*]} " == *" $service "* ]]; then
    "$root/compose.sh" start "$service" >/dev/null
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
digest=$(sha256sum "$backup_output" | cut -d' ' -f1)
printf '{"result":"VERIFIED","backup":"%s","encryptedSha256":"%s"}\n' \
  "$backup_output" "$digest"
