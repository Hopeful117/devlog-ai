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
if [[ -n "${COMPATIBILITY_SOURCE_VERSION:-}" || -n "${COMPATIBILITY_SOURCE_MANIFEST_SHA256:-}" ]]; then
    [[ -n "${COMPATIBILITY_SOURCE_VERSION:-}" && -n "${COMPATIBILITY_SOURCE_MANIFEST_SHA256:-}" ]] || {
        echo "Candidate validation requires both exact source inputs." >&2
        exit 1
    }
    reservation=$(bash "$tooling/github-release.sh" reserve "$directory")
    [[ "$reservation" =~ ^draft_id=([0-9]+)$ ]]
    draft_id=${BASH_REMATCH[1]}
    bash "$tooling/registry.sh" "$directory" >&2
    env -u GH_TOKEN -u GITHUB_TOKEN python3 "$tooling/candidate_upgrade.py" "$tooling/../standalone/deploy.py" "$directory" \
        "$COMPATIBILITY_SOURCE_VERSION" "$COMPATIBILITY_SOURCE_MANIFEST_SHA256" >&2
    bash "$tooling/github-release.sh" upload "$directory" "$draft_id"
    printf '%s\n' "$reservation"
else
    bash "$tooling/github-release.sh" prepare "$directory"
    bash "$tooling/registry.sh" "$directory" >&2
fi
printf 'inventory=%s\n' "$(jq -c . "$directory/inventory.json")"
