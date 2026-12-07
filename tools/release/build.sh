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
    package=$(python3 -I "$tooling/ghcr.py" image-name "$component")
    docker buildx build \
        --platform linux/amd64 --provenance=false \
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

docker buildx version
docker buildx build --platform linux/amd64 --provenance=false \
    --output "type=local,dest=$output" --file "$tooling/mcp.Dockerfile" "$work/java"
python3 -I -m zipfile -l "$output/devlog-mcp.jar" > "$output/mcp-jar-entries.txt"
grep -q '^BOOT-INF/classes/' "$output/mcp-jar-entries.txt"
(cd "$output" && sha256sum devlog-mcp.jar > devlog-mcp.jar.sha256)

build_image core backend/Dockerfile java
build_image ai-engine Dockerfile ai-engine
build_image frontend Dockerfile frontend

# Assemble only the reviewed standalone runtime resources from the exact
# source revision; no repository checkout, application build context, or data.
bundle_work="$work/install"
standalone="$work/tools/standalone"
mkdir -p "$bundle_work/keycloak"
git -C "$source_dir" archive "$SOURCE_SHA" -- tools/standalone | tar -xf - -C "$work"
install -m 0644 "$standalone/README.md" "$bundle_work/README.md"
install -m 0755 "$standalone/bootstrap.sh" "$bundle_work/bootstrap.sh"
install -m 0644 "$standalone/compose.yaml" "$bundle_work/compose.yaml"
install -m 0755 "$standalone/compose.sh" "$bundle_work/compose.sh"
install -m 0644 "$standalone/config.example" "$bundle_work/config.example"
install -m 0755 "$standalone/diagnose.sh" "$bundle_work/diagnose.sh"
install -m 0644 "$standalone/infrastructure.json" "$bundle_work/infrastructure.json"
install -m 0644 "$standalone/keycloak/devlog-realm.json" "$bundle_work/keycloak/devlog-realm.json"
install -m 0644 "$standalone/keycloak-secrets.sh" "$bundle_work/keycloak-secrets.sh"
install -m 0755 "$standalone/postgres-init.sh" "$bundle_work/postgres-init.sh"
install -m 0644 "$standalone/verify_manifest.py" "$bundle_work/verify_manifest.py"
python3 -I - "$bundle_work" <<'PY'
import hashlib,json,pathlib,sys
root=pathlib.Path(sys.argv[1])
files=[]
for path in sorted(p for p in root.rglob("*") if p.is_file()):
    rel=path.relative_to(root).as_posix()
    files.append({"path":rel,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()})
inventory={"schemaVersion":1,"files":files}
raw=(json.dumps(inventory,indent=2,sort_keys=True)+"\n").encode()
(root/"bundle-inventory.json").write_bytes(raw)
PY
# Use the archive timestamp from the exact source commit to make bytes reproducible.
source_epoch=$(git -C "$source_dir" show -s --format=%ct "$SOURCE_SHA")
python3 -I - "$bundle_work" "$output" "$RELEASE_VERSION" "$SOURCE_SHA" "$source_epoch" "$standalone/infrastructure.json" <<'PY'
import gzip,hashlib,json,pathlib,sys,tarfile
root,out,version,source,epoch,infra=sys.argv[1:]
root=pathlib.Path(root); out=pathlib.Path(out)
asset=f"devlog-install-{version}-linux-amd64.tar.gz"
raw=(root/"bundle-inventory.json").read_bytes()
tar_path=out/"bundle.tar"
with tarfile.open(tar_path,"w") as archive:
    for path in sorted(root.rglob("*")):
        if not path.is_file(): continue
        info=archive.gettarinfo(str(path),path.relative_to(root).as_posix())
        info.uid=info.gid=0
        info.uname=info.gname=""
        info.mtime=int(epoch)
        with path.open("rb") as stream: archive.addfile(info,stream)
with (out/asset).open("wb") as target, tar_path.open("rb") as source_tar:
    with gzip.GzipFile(fileobj=target,mode="wb",mtime=0) as compressed:
        while chunk:=source_tar.read(1024*1024): compressed.write(chunk)
tar_path.unlink()
digest=hashlib.sha256((out/asset).read_bytes()).hexdigest()
metadata={
 "bundle":{
   "asset":asset,"sha256":digest,"sourceSha":source,"platform":"linux/amd64",
   "compatibilityScope":"fresh-install-linux-amd64-v1",
   "inventorySha256":hashlib.sha256(raw).hexdigest(),
 },
 "infrastructure":json.loads(pathlib.Path(infra).read_text()),
}
(out/"bundle.json").write_text(json.dumps(metadata,indent=2,sort_keys=True)+"\n")
PY
