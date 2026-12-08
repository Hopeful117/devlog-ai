#!/usr/bin/env bash
set -euo pipefail
set +x

root=$(cd "$(dirname "$0")" && pwd)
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
python3 -I "$root/recovery.py" restore \
  --backup "$1" --identity "$2" --destination "$3"
