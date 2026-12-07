#!/usr/bin/env bash
set -euo pipefail

directory=$1
tooling=$(dirname "$0")
[[ "$REPOSITORY_VISIBILITY" == public && "$CONFIRM_PUBLIC_ASSETS" == true ]] || {
    echo "Public distribution was not explicitly authorized."
    exit 1
}
# The whole inventory and all content must pass before reservation, JAR upload
# or registry staging. The reservation and registry scripts recheck conflicts.
python3 "$tooling/release.py" check-built "$directory" >&2
python3 "$tooling/ghcr.py" check --staging-tag "run-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT" >&2
bash "$tooling/github-release.sh" prepare "$directory"
bash "$tooling/registry.sh" "$directory" >&2
printf 'inventory=%s\n' "$(jq -c . "$directory/inventory.json")"
