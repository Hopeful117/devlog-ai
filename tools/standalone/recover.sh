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

if [[ $# != 3 ]]; then
  printf 'Usage: %s BACKUP_SET.age AGE_IDENTITY_FILE FRESH_DESTINATION\n' "$0" >&2
  exit 2
fi
[[ ! -L "$2" && -f "$2" && -r "$2" ]] || {
  printf 'Restore blocked: provide a readable, non-symlink age identity file.\n' >&2
  exit 2
}
[[ ! -e "$3" && ! -L "$3" ]] || {
  printf 'Restore blocked: destination must not exist; no files were changed.\n' >&2
  exit 2
}
python3 -I -B "$ops/recovery.py" restore \
  --backup "$1" --identity "$2" --destination "$3"
