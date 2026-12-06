#!/usr/bin/env bash
set -euo pipefail

source_dir=$(realpath "$1")
output=$(realpath -m "$2")
tooling=$(realpath "$(dirname "$0")")
mkdir -p "$output"
test "$(git -C "$source_dir" rev-parse HEAD)" = "$SOURCE_SHA"

build_image() {
    local component=$1 dockerfile=$2 context=$3
    local package="ghcr.io/${GITHUB_REPOSITORY,,}-$component"
    docker buildx build \
        --platform linux/amd64 --provenance=false \
        --label "org.opencontainers.image.source=https://github.com/$GITHUB_REPOSITORY" \
        --label "org.opencontainers.image.revision=$SOURCE_SHA" \
        --label "org.opencontainers.image.version=$RELEASE_VERSION" \
        --tag "$package:run-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT" \
        --metadata-file "$output/$component.build.json" \
        --output "type=oci,dest=$output/$component.tar" \
        --file "$source_dir/$dockerfile" "$source_dir/$context"
    jq -er '."containerimage.digest" | select(test("^sha256:[0-9a-f]{64}$"))' \
        "$output/$component.build.json" > "$output/$component.digest"
    # Log only resolved Docker material identities when furnished by BuildKit.
    jq -c '[."buildx.build.provenance".materials[]? |
        select(.uri | startswith("pkg:docker/")) | {uri, digest}]' \
        "$output/$component.build.json"
}

docker buildx version
docker buildx build --platform linux/amd64 --provenance=false \
    --output "type=local,dest=$output" --file "$tooling/mcp.Dockerfile" "$source_dir"
python3 -I -m zipfile -l "$output/devlog-mcp.jar" > "$output/mcp-jar-entries.txt"
grep -q '^BOOT-INF/classes/' "$output/mcp-jar-entries.txt"
(cd "$output" && sha256sum devlog-mcp.jar > devlog-mcp.jar.sha256)

build_image core backend/Dockerfile .
build_image ai-engine ai-engine/Dockerfile ai-engine
build_image frontend frontend/Dockerfile frontend
