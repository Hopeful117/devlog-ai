#!/usr/bin/env bash
set -euo pipefail

directory=$1
[[ "$GITHUB_RUN_ATTEMPT" == 1 ]] || { echo "Use a fresh dispatch."; exit 1; }
tooling=$(dirname "$0")
tag="run-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
python3 "$tooling/ghcr.py" check --staging-tag "$tag"

printf '%s' "$GH_TOKEN" | docker login ghcr.io --username "$GITHUB_ACTOR" --password-stdin >/dev/null
trap 'docker logout ghcr.io >/dev/null 2>&1 || true' EXIT
for component in core ai-engine frontend; do
    name=$(python3 "$tooling/ghcr.py" image-name "$component")
    destination="$name:$tag"
    skopeo copy --all --preserve-digests --digestfile "$directory/$component.pushed" \
        --dest-authfile "${DOCKER_CONFIG:-$HOME/.docker}/config.json" \
        "oci-archive:$directory/$component.tar" "docker://$destination"
    expected=$(<"$directory/$component.digest")
    pushed=$(<"$directory/$component.pushed")
    [[ "$expected" == "$pushed" ]] || { echo "OCI export and registry digest differ: $component"; exit 1; }
    echo "Staged $name@$pushed"
done
