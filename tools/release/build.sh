#!/usr/bin/env bash
set -euo pipefail

source_dir=$(realpath "$1")
output=$(realpath -m "$2")
tooling=$(realpath "$(dirname "$0")")
mkdir -p "$output"
test "$(git -C "$source_dir" rev-parse HEAD)" = "$SOURCE_SHA"

work=$(mktemp -d)
for context in java ai-engine frontend; do
    mkdir "$work/$context"
done
# Export only committed Dockerfile inputs. No .git data, checkout credentials,
# untracked overrides or workspace files enter any BuildKit context.
git -C "$source_dir" archive "$SOURCE_SHA" -- \
    pom.xml backend/Dockerfile backend/.mvn backend/mvnw backend/pom.xml backend/src \
    devlog-contracts/pom.xml devlog-contracts/src mcp-server/pom.xml mcp-server/src \
    | tar -xf - -C "$work/java"
git -C "$source_dir" archive "$SOURCE_SHA" -- \
    ai-engine/Dockerfile ai-engine/.dockerignore ai-engine/pyproject.toml ai-engine/uv.lock \
    ai-engine/README.md ai-engine/app ai-engine/scripts/runtime_smoke.py \
    | tar -xf - -C "$work/ai-engine" --strip-components=1
git -C "$source_dir" archive "$SOURCE_SHA" -- \
    frontend/Dockerfile frontend/.dockerignore frontend/package.json frontend/package-lock.json \
    frontend/angular.json frontend/tsconfig.json frontend/tsconfig.app.json frontend/tsconfig.spec.json \
    frontend/public frontend/src frontend/nginx.conf \
    | tar -xf - -C "$work/frontend" --strip-components=1
python3 -I "$tooling/check_content.py" "$work"

build_image() {
    local component=$1 dockerfile=$2 context=$3 package
    local cache
    package=$(python3 -I "$tooling/ghcr.py" image-name "$component")
    mapfile -t cache < <(cache_args "$component")
    docker buildx build \
        --platform linux/amd64 --provenance=false \
        ${cache[@]+"${cache[@]}"} \
        --label "org.opencontainers.image.source=https://github.com/$GITHUB_REPOSITORY" \
        --label "org.opencontainers.image.revision=$SOURCE_SHA" \
        --label "org.opencontainers.image.version=$RELEASE_VERSION" \
        --tag "$package:run-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT" \
        --metadata-file "$output/$component.build.json" \
        --output "type=oci,dest=$output/$component.tar" \
        --file "$work/$context/$dockerfile" "$work/$context"
    jq -er '."containerimage.digest" | select(test("^sha256:[0-9a-f]{64}$"))' \
        "$output/$component.build.json" > "$output/$component.digest"
    # Log only resolved Docker material identities when furnished by BuildKit.
    jq -c '[."buildx.build.provenance".materials[]? |
        select(.uri | startswith("pkg:docker/")) | {uri, digest}]' \
        "$output/$component.build.json"
}

# Build caches are a performance mechanism only. Digests below come from this
# build's own output, never from a cache, and BuildKit keys cache entries by
# content, so a stale entry cannot change the bytes that are recorded.
cache_args() {
    local scope=$1
    # The GitHub cache backend needs the runner's cache endpoint. Without it the
    # build runs uncached instead of failing.
    if [[ "${RELEASE_BUILD_CACHE:-}" == gha && -n "${ACTIONS_RUNTIME_TOKEN:-}" && -n "${ACTIONS_CACHE_URL:-}" ]]; then
        printf '%s\n' --cache-from "type=gha,scope=release-$scope" --cache-to "type=gha,mode=max,scope=release-$scope"
    fi
}

docker buildx version
mapfile -t mcp_cache < <(cache_args mcp)
docker buildx build --platform linux/amd64 --provenance=false \
    ${mcp_cache[@]+"${mcp_cache[@]}"} \
    --output "type=local,dest=$output" --file "$tooling/mcp.Dockerfile" "$work/java"
python3 -I -m zipfile -l "$output/devlog-mcp.jar" > "$output/mcp-jar-entries.txt"
grep -q '^BOOT-INF/classes/' "$output/mcp-jar-entries.txt"
(cd "$output" && sha256sum devlog-mcp.jar > devlog-mcp.jar.sha256)

build_image core backend/Dockerfile java
build_image ai-engine Dockerfile ai-engine
build_image frontend Dockerfile frontend

# Assemble only the reviewed standalone runtime resources from the exact
# source revision; no repository checkout, application build context, or data.
standalone="$work/tools/standalone"
git -C "$source_dir" archive "$SOURCE_SHA" -- tools/standalone | tar -xf - -C "$work"
# Use the archive timestamp from the exact source commit to make bytes reproducible.
source_epoch=$(git -C "$source_dir" show -s --format=%ct "$SOURCE_SHA")
python3 -I "$tooling/build_install_bundle.py" "$standalone" "$output" \
    "$RELEASE_VERSION" "$SOURCE_SHA" "$source_epoch"
python3 -I "$tooling/build_deployment_manager.py" "$source_dir" \
    "$(dirname "$(dirname "$tooling")")" "$output" \
    "$RELEASE_VERSION" "$source_epoch"
