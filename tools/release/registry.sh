#!/usr/bin/env bash
set -euo pipefail

directory=$1
[[ "$GITHUB_RUN_ATTEMPT" == 1 ]] || { echo "Use a fresh dispatch."; exit 1; }
owner=${GITHUB_REPOSITORY%/*}
repository=${GITHUB_REPOSITORY#*/}

# Do not push into a known non-private or inaccessible package.
for component in core ai-engine frontend; do
    package="${repository,,}-$component"
    if metadata=$(gh api "users/$owner/packages/container/$package" 2>&1); then
        visibility=$(jq -er .visibility <<< "$metadata")
        [[ "$visibility" == private ]] || { echo "GHCR package is not private: $package"; exit 1; }
    elif ! grep -Eq '\(HTTP 404\)$' <<< "$metadata"; then
        echo "Cannot check GHCR package metadata: $package"
        exit 1
    fi
done

printf '%s' "$GH_TOKEN" | docker login ghcr.io --username "$GITHUB_ACTOR" --password-stdin >/dev/null
trap 'docker logout ghcr.io >/dev/null 2>&1 || true' EXIT
for component in core ai-engine frontend; do
    name="ghcr.io/${GITHUB_REPOSITORY,,}-$component"
    destination="$name:run-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
    skopeo copy --all --preserve-digests --digestfile "$directory/$component.pushed" \
        --dest-authfile "${DOCKER_CONFIG:-$HOME/.docker}/config.json" \
        "oci-archive:$directory/$component.tar" "docker://$destination"
    expected=$(<"$directory/$component.digest")
    pushed=$(<"$directory/$component.pushed")
    [[ "$expected" == "$pushed" ]] || { echo "OCI export and registry digest differ: $component"; exit 1; }
    echo "Staged $name@$pushed"
done
