#!/usr/bin/env bash
set -euo pipefail
STORE=""

fail() { printf 'Installation blocked: %s\n' "$1" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || fail "required tool '$1' is missing"; }
# Shared capability gate for the installer and the release preflight. The help text is
# captured before matching: piping into grep -q can close the pipe early, and under
# pipefail gh then dies on SIGPIPE, which looks like a missing capability.
require_gh_attestation_flag() {
  local flag=$1 attestation_help
  attestation_help=$(gh attestation verify --help 2>&1) \
    || fail "GitHub CLI attestation help could not be read (gh exited with an error); repair the GitHub CLI installation"
  grep -qF -- "$flag" <<<"$attestation_help" \
    || fail "GitHub CLI attestation capability '$flag' is unavailable; offline attestation bundle verification is required"
}
usage() { printf 'Usage: %s fetch VERSION [--store DIR] | fetch-operations OPS_VERSION NEW_DIR | activate-operations INSTALL_ROOT DIR OPS_VERSION | install VERIFIED_MANIFEST VERIFIED_BUNDLE INSTALL_DIR [--prepare-only] | status INSTALL_DIR\n' "$0"; }
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)

prepare_destination() {
  local root=$1 frontend_port=$2 issuer_port=$3 prepare_only=${4:-false}
  python3 -I - "$frontend_port" "$issuer_port" "$prepare_only" <<'PY' || fail "selected frontend or fixed OIDC port is invalid or unavailable; free the port or choose another frontend port"
import socket,sys
raw_ports=sys.argv[1:3]
prepare_only=sys.argv[3] == "true"
if any(not port.isascii() or not port.isdecimal() or len(port) > 5 for port in raw_ports):
    raise SystemExit(1)
ports=[int(raw) for raw in raw_ports]
if len(set(ports)) != len(ports): raise SystemExit(1)
for port in ports:
    if not 1024 <= port <= 65535: raise SystemExit(1)
    if prepare_only: continue
    with socket.socket() as sock:
        try: sock.bind(("127.0.0.1",port))
        except OSError: raise SystemExit(1) from None
PY
  (umask 077; mkdir -- "$root") || fail "could not create installation directory; check its parent and choose an unused path"
}

prepare_empty_storage() {
  local root=$1 installation_id=$2 manifest_digest=$3
  local network_name="${installation_id}_default" network_id network_subnet
  local volume volume_name
  local existing_networks existing_volumes

  existing_networks=$(docker network ls --format '{{.Name}}') \
    || fail "Docker network inventory is unavailable; target storage was not prepared"
  existing_volumes=$(docker volume ls --format '{{.Name}}') \
    || fail "Docker volume inventory is unavailable; target storage was not prepared"
  if grep -Fqx -- "$network_name" <<<"$existing_networks"; then
    fail "target network identity already exists; choose a fresh target installation path"
  fi
  for volume in postgres-data keycloak-data ai-data core-workspaces; do
    volume_name="${installation_id}_${volume}"
    if grep -Fqx -- "$volume_name" <<<"$existing_volumes"; then
      fail "target volume identity already exists; choose a fresh target installation path"
    fi
  done

  # The host's automatic Docker pools may be exhausted. Select one small,
  # installation-owned RFC1918 subnet only after checking current Docker IPAM
  # and host routes; never change daemon pools or reclaim another network.
  network_subnet=$(python3 -I - <<'PY' \
    || fail "no non-conflicting installation subnet is available; no existing network was changed"
import ipaddress,json,subprocess
def output(args):
    p=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                     text=True,check=False,timeout=60)
    if p.returncode: raise SystemExit(1)
    return p.stdout
ids=output(["docker","network","ls","-q"]).split()
networks=[]
if ids:
    for row in json.loads(output(["docker","network","inspect",*ids])):
        for item in (row.get("IPAM",{}).get("Config") or []):
            try: networks.append(ipaddress.ip_network(item["Subnet"],strict=False))
            except (KeyError,ValueError,TypeError): raise SystemExit(1)
routes=[]
for row in json.loads(output(["ip","-j","route","show","table","all"])):
    destination=row.get("dst")
    if destination and destination != "default":
        try: routes.append(ipaddress.ip_network(destination,strict=False))
        except ValueError: raise SystemExit(1)
pool=ipaddress.ip_network("10.253.240.0/20")
for candidate in pool.subnets(new_prefix=28):
    if not any(candidate.overlaps(item) for item in (*networks,*routes)):
        print(candidate)
        break
else:
    raise SystemExit(1)
PY
  )

  python3 -I - "$root" "$installation_id" "$manifest_digest" "$network_name" PREPARING "$network_subnet" <<'PY' \
    || fail "could not durably record target storage preparation boundary"
import json,os,sys,uuid
from pathlib import Path
root=Path(sys.argv[1])
path=root/".target-preparation.json"
if path.exists() or path.is_symlink(): raise SystemExit(1)
record={
    "recordVersion":1,
    "installationId":sys.argv[2],
    "manifestSha256":sys.argv[3],
    "state":sys.argv[5],
    "network":{"name":sys.argv[4],"id":None,"internal":True,"subnet":sys.argv[6]},
    "volumes":{
        name:{"name":f"{sys.argv[2]}_{name}","state":"NOT_CREATED"}
        for name in ("postgres-data","keycloak-data","ai-data","core-workspaces")
    },
    "applicationServicesStarted":False,
    "flywayExecuted":False,
}
fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
with os.fdopen(fd,"w",encoding="utf-8") as stream:
    json.dump(record,stream,sort_keys=True,separators=(",",":"))
    stream.write("\n")
    stream.flush()
    os.fsync(stream.fileno())
directory=os.open(root,os.O_RDONLY|getattr(os,"O_DIRECTORY",0))
try: os.fsync(directory)
finally: os.close(directory)
PY

  python3 -I - "$root" "$network_subnet" <<'PY' \
    || fail "could not durably bind the selected destination subnet"
import json,os,stat,sys
from pathlib import Path
root=Path(sys.argv[1]); subnet=sys.argv[2]
record_path=root/".target-preparation.json"
record=json.loads(record_path.read_text(encoding="utf-8"))
if record.get("state")!="PREPARING" or record["network"].get("subnet")!=subnet: raise SystemExit(1)
path=root/".target-network.override.yaml"
contents=("networks:\n  default:\n    ipam:\n      config:\n        - subnet: "+subnet+"\n").encode("ascii")
fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
with os.fdopen(fd,"wb") as stream:
    stream.write(contents); stream.flush(); os.fsync(stream.fileno())
directory=os.open(root,os.O_RDONLY|getattr(os,"O_DIRECTORY",0))
try: os.fsync(directory)
finally: os.close(directory)
PY

  # Recovery topology is fixed at creation: Compose reuses an existing network
  # without applying later override changes, so the target network is created
  # internal here and verified before any target container can start.
  network_id=$(docker network create --internal --subnet "$network_subnet" \
    --label "com.docker.compose.project=$installation_id" \
    --label "com.docker.compose.network=default" "$network_name") \
    || fail "could not provision the isolated target network; inspect the target before retrying"
  for volume in postgres-data keycloak-data ai-data core-workspaces; do
    volume_name="${installation_id}_${volume}"
    docker volume create \
      --label "com.docker.compose.project=$installation_id" \
      --label "com.docker.compose.volume=$volume" "$volume_name" >/dev/null \
      || fail "could not provision target storage; inspect the target before retrying"
  done

  python3 -I - "$root" "$network_id" "$network_subnet" <<'PY' \
    || fail "could not durably record prepared target storage"
import json,os,sys,uuid
from pathlib import Path
root=Path(sys.argv[1])
path=root/".target-preparation.json"
if path.is_symlink() or not path.is_file(): raise SystemExit(1)
record=json.loads(path.read_text(encoding="utf-8"))
if record.get("state") != "PREPARING": raise SystemExit(1)
if record["network"].get("subnet") != sys.argv[3]: raise SystemExit(1)
record["state"]="EMPTY_STORAGE_PREPARED"
record["network"]["id"]=sys.argv[2]
for volume in record["volumes"].values(): volume["state"]="EMPTY_CREATED"
temp=root/f".target-preparation.{uuid.uuid4().hex}.tmp"
fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
try:
    with os.fdopen(fd,"w",encoding="utf-8") as stream:
        json.dump(record,stream,sort_keys=True,separators=(",",":"))
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp,path)
    directory=os.open(root,os.O_RDONLY|getattr(os,"O_DIRECTORY",0))
    try: os.fsync(directory)
    finally: os.close(directory)
finally:
    temp.unlink(missing_ok=True)
PY
}

# Optional store export (fetch VERSION --store DIR): only origin-verified bytes and their bundle.
export_verified_subject() {
  [[ -n "$STORE" ]] || return 0
  cp "$1" "$STORE/objects/$2"
  cp "$WORK_DIR/attestation.bundle.jsonl" "$STORE/attestations/$2.jsonl"
}

# Anonymous by default: public releases must stay acquirable without credentials. A token, when set,
# selects the authenticated client, which has its own quota. Either way the bytes are verified below;
# the lookup only retrieves the attestation, it never decides trust.
attestation_document() {
  local digest=$1 subject=$2 headers="$WORK_DIR/attestation.headers"
  # Presence test only: no "NAME:-" form, which the release credential screen reads as an assignment.
  if [[ -n "${GH_TOKEN-}" || -n "${GITHUB_TOKEN-}" ]]; then
    gh api -H 'Accept: application/vnd.github+json' \
      "repos/Hopeful117/devlog-ai/attestations/sha256:$digest" \
      > "$WORK_DIR/attestations.json" 2>/dev/null \
      || fail "attestation retrieval failed for $subject (authenticated lookup; check the token and retry)"
    return 0
  fi
  if ! curl --fail --location --silent --show-error --proto '=https' --tlsv1.2 \
      --dump-header "$headers" --header 'Accept: application/vnd.github+json' \
      "https://api.github.com/repos/Hopeful117/devlog-ai/attestations/sha256:$digest" \
      -o "$WORK_DIR/attestations.json" 2>/dev/null; then
    if grep -qi '^x-ratelimit-remaining: *0' "$headers" 2>/dev/null; then
      reset=$(sed -n 's/^[Xx]-[Rr]ate[Ll]imit-[Rr]eset: *//p' "$headers" | tr -d '\r' | head -n 1)
      fail "attestation retrieval failed for $subject: anonymous GitHub API rate limit reached (resets at epoch ${reset:-unknown}). Retry after the reset, or set GH_TOKEN to use authenticated acquisition; a verified local store needs no lookup."
    fi
    fail "attestation retrieval failed for $subject: anonymous lookup unavailable. Retry later, or set GH_TOKEN."
  fi
}

verify_subject() {
  local manifest=$1 subject=$2 digest=$3 target=$4 workflow_sha
  local attestation_url
  workflow_sha=$(python3 -I - "$manifest" <<'PY'
import json,sys
m=json.load(open(sys.argv[1],encoding="utf-8"))
print(m["workflow"]["sha"])
PY
  ) || fail "release identity is invalid"
  attestation_document "$digest" "$subject"
  jq -er '.attestations | select(type == "array" and length > 0) | .[].bundle' \
    "$WORK_DIR/attestations.json" > "$WORK_DIR/attestation.bundle.jsonl" \
    || fail "attestation response did not contain a bundle for $subject"
  if verify_origin_attestation "$manifest" "$subject" "$digest" "$target"; then
    export_verified_subject "$target" "$digest"
    return 0
  fi
  verify_continuation_attestation "$manifest" "$subject" "$digest" "$target" \
    || fail "attestation for $subject verifies neither as the origin build nor as a continuation bound to it"
}

# The origin signer and its predicate are both exact. Returns non-zero, never accepts, on any mismatch.
verify_origin_attestation() {
  local manifest=$1 subject=$2 digest=$3 target=$4 workflow_sha
  workflow_sha=$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1],encoding="utf-8"))["workflow"]["sha"])' "$manifest") \
    || return 1
  gh attestation verify "$target" --repo Hopeful117/devlog-ai \
    --bundle "$WORK_DIR/attestation.bundle.jsonl" \
    --signer-workflow Hopeful117/devlog-ai/.github/workflows/release.yml \
    --signer-digest "$workflow_sha" --source-ref refs/heads/main \
    --source-digest "$workflow_sha" --deny-self-hosted-runners \
    --predicate-type https://github.com/Hopeful117/devlog-ai/attestations/release-build/v1 \
    --format json > "$WORK_DIR/verification.json" 2>/dev/null || return 1
  python3 -I - "$manifest" "$WORK_DIR/verification.json" "$subject" "$digest" <<'PY' >/dev/null 2>&1 \
    || return 1
import copy,json,sys
m=json.load(open(sys.argv[1],encoding="utf-8"))
expected={k:copy.deepcopy(m[k]) for k in ("releaseVersion","source","workflow")}
r=json.load(open(sys.argv[2],encoding="utf-8"))
ok=False
for item in r:
    statement=item.get("verificationResult",{}).get("statement",{})
    if statement.get("predicateType") != "https://github.com/Hopeful117/devlog-ai/attestations/release-build/v1":
        continue
    if statement.get("predicate") != expected:
        continue
    if {"name":sys.argv[3],"digest":{"sha256":sys.argv[4]}} in statement.get("subject",[]):
        ok=True
if not ok: raise SystemExit(1)
PY
}

# The continuation signer is accepted only when gh discovers it, the predicate binds this exact origin,
# and a second verification pins the signer to the digest that the verified predicate names.
verify_continuation_attestation() {
  local manifest=$1 subject=$2 digest=$3 target=$4 pin
  local base=https://github.com/Hopeful117/devlog-ai/attestations/release-continuation/v1
  local signer=Hopeful117/devlog-ai/.github/workflows/release-continue.yml
  gh attestation verify "$target" --repo Hopeful117/devlog-ai \
    --bundle "$WORK_DIR/attestation.bundle.jsonl" \
    --signer-workflow "$signer" --source-ref refs/heads/main \
    --deny-self-hosted-runners --predicate-type "$base" --format json \
    > "$WORK_DIR/continuation-discovery.json" 2>/dev/null || return 1
  while IFS= read -r pin; do
    [[ -n "$pin" ]] || continue
    gh attestation verify "$target" --repo Hopeful117/devlog-ai \
      --bundle "$WORK_DIR/attestation.bundle.jsonl" \
      --signer-workflow "$signer" --signer-digest "$pin" \
      --source-ref refs/heads/main --source-digest "$pin" \
      --deny-self-hosted-runners --predicate-type "$base" --format json \
      > "$WORK_DIR/continuation.json" 2>/dev/null || continue
    if python3 -I "$SCRIPT_DIR/verify_manifest.py" --continuation-match "$manifest" \
        "$WORK_DIR/continuation.json" "$subject" "$digest" "$pin" >/dev/null 2>&1; then
      return 0
    fi
  done < <(python3 -I "$SCRIPT_DIR/verify_manifest.py" --continuation-pins "$manifest" \
    "$WORK_DIR/continuation-discovery.json" "$subject" "$digest" 2>/dev/null)
  return 1
}

# Operations distribution (ADR-090 D18). Anonymous download of a permanent operations release, then
# verification of the exact archive bytes against the attested predicate before anything is extracted.
# The release record is never trusted by itself: it must equal the signed predicate, and the predicate
# must name the archive bytes. Nothing from the archive is executed until both checks pass.
OPS_PREDICATE=https://github.com/Hopeful117/devlog-ai/attestations/operations-release/v1

verify_operations_release() {
  local dir=$1 version=$2 archive bundle record workflow_sha source_sha
  archive="$dir/devlog-operations-$version.tar.gz"
  bundle="$dir/devlog-operations-$version.sigstore.jsonl"
  record="$dir/operations-release.json"
  [[ -f $archive && -f $bundle && -f $record && ! -L $archive && ! -L $bundle && ! -L $record ]] \
    || fail "operations release is incomplete or unsafe"
  workflow_sha=$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1],encoding="utf-8"))["workflow"]["sha"])' "$record") \
    || fail "operations release record is invalid"
  source_sha=$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1],encoding="utf-8"))["source"]["sha"])' "$record") \
    || fail "operations release record is invalid"
  gh attestation verify "$archive" --repo Hopeful117/devlog-ai --bundle "$bundle" \
    --signer-workflow Hopeful117/devlog-ai/.github/workflows/operations-release.yml \
    --signer-digest "$workflow_sha" --source-ref refs/heads/main --source-digest "$source_sha" \
    --deny-self-hosted-runners --predicate-type "$OPS_PREDICATE" --format json \
    > "$dir/operations-verification.json" 2>/dev/null \
    || fail "operations provenance verification failed for $version"
  python3 -I - "$archive" "$record" "$dir/operations-verification.json" "$OPS_PREDICATE" <<'PY' \
    || fail "operations attestation does not name this archive and record"
import hashlib, json, sys
archive, record_path, verification, predicate_type = sys.argv[1:5]
record = json.load(open(record_path, encoding="utf-8"))
digest = hashlib.sha256(open(archive, "rb").read()).hexdigest()
if digest != record.get("archiveSha256"):
    raise SystemExit(1)
for item in json.load(open(verification, encoding="utf-8")):
    statement = item.get("verificationResult", {}).get("statement", {})
    if statement.get("predicateType") != predicate_type or statement.get("predicate") != record:
        continue
    if any(subject.get("digest", {}).get("sha256") == digest for subject in statement.get("subject", [])):
        raise SystemExit(0)
raise SystemExit(1)
PY
}

fetch_operations() {
  local version=$1 dir=$2 name base="https://github.com/Hopeful117/devlog-ai/releases/download"
  [[ $version =~ ^ops-[1-9][0-9]{0,5}$ ]] || fail "operations version must look like ops-N"
  [[ ! -e $dir ]] || fail "destination already exists; choose a new directory"
  mkdir -m 700 "$dir" || fail "destination cannot be created"
  for name in "devlog-operations-$version.tar.gz" "devlog-operations-$version.sigstore.jsonl" operations-release.json; do
    curl --fail --location --silent --show-error --proto '=https' --tlsv1.2 \
      -o "$dir/$name" "$base/$version/$name" \
      || fail "operations release asset is unavailable: $name"
  done
  verify_operations_release "$dir" "$version"
  printf '%s\n' "$dir"
}

# Extraction happens only after verification, and only for plain files with safe names. The verified
# deploy.py then installs the archive itself, verifying it again through its own provenance check.
activate_operations() {
  local root=$1 dir=$2 version=$3 staged archive status
  archive="$dir/devlog-operations-$version.tar.gz"
  verify_operations_release "$dir" "$version"
  python3 -I - "$archive" <<'PY' || fail "operations archive contains an unsafe member"
import sys, tarfile
with tarfile.open(sys.argv[1], "r:gz") as tar:
    for member in tar:
        if not member.isreg() or member.name.startswith("/") or ".." in member.name.split("/"):
            raise SystemExit(1)
PY
  staged=$(mktemp -d)
  tar -xzf "$archive" -C "$staged" || { rm -rf "$staged"; fail "operations archive could not be extracted"; }
  status=0
  python3 -I -B "$staged/deploy.py" install-operations "$root" "$archive" \
    --bundle "$dir/devlog-operations-$version.sigstore.jsonl" || status=$?
  rm -rf "$staged"
  return "$status"
}

[[ "${BASH_SOURCE[0]}" == "$0" ]] || return 0
case "${1:-}" in
  fetch)
    [[ $# == 2 || ($# == 4 && $3 == --store) ]] || { usage >&2; exit 2; }
    need curl; need gh; need python3; need sha256sum; need jq
    require_gh_attestation_flag '--bundle string'
    version=$2
    STORE=""
    if [[ $# == 4 ]]; then
      STORE=$4
      mkdir -p "$STORE/objects" "$STORE/attestations"
    fi
    [[ "$version" =~ ^v[0-9]+\.[0-9]+\.[0-9]+-[0-9A-Za-z.-]+$ ]] || fail "invalid release version"
    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    base="https://github.com/Hopeful117/devlog-ai/releases/download/$version"
    curl --fail --location --silent --show-error --proto '=https' --tlsv1.2 \
      "$base/release-manifest.json" -o "$work/release-manifest.json" || fail "manifest download failed"
    asset=$(python3 -I "$SCRIPT_DIR/verify_manifest.py" "$work/release-manifest.json" "$version") \
      || fail "release manifest is invalid or unsupported"
    WORK_DIR=$work
    manifest_digest=$(sha256sum "$work/release-manifest.json" | cut -d' ' -f1)
    verify_subject "$work/release-manifest.json" release-manifest.json "$manifest_digest" \
      "$work/release-manifest.json"
    # The signed manifest declares every file the operation needs; nothing is hard-coded here.
    mapfile -t required < <(python3 -I "$SCRIPT_DIR/verify_manifest.py" "$work/release-manifest.json" --required-files) \
      || fail "release file inventory is invalid"
    (( ${#required[@]} > 0 )) || fail "release file inventory is empty"
    for line in "${required[@]}"; do
      name=${line%%$'\t'*}
      expected=${line#*$'\t'}
      [[ -n "$name" && "$name" != */* && "$name" != .* ]] || fail "release file name is unsafe"
      curl --fail --location --silent --show-error --proto '=https' --tlsv1.2 \
        "$base/$name" -o "$work/$name" || fail "release file download failed: $name"
      if [[ "$name" == *.sha256 ]]; then
        [[ "$(cat "$work/$name")" == "$expected  ${name%.sha256}" ]] \
          || fail "MCP checksum asset does not match the signed manifest"
        continue
      fi
      actual=$(sha256sum "$work/$name" | cut -d' ' -f1)
      [[ "$actual" == "$expected" ]] || fail "release file checksum mismatch: $name"
      verify_subject "$work/release-manifest.json" "$name" "$expected" "$work/$name"
    done
    python3 -I "$SCRIPT_DIR/verify_manifest.py" "$work/release-manifest.json" \
      --bundle "$work/$asset" >/dev/null || fail "bundle inventory or content verification failed"
    for line in "${required[@]}"; do
      name=${line%%$'\t'*}
      [[ ! -e "./$name" ]] || fail "release output already exists in the current directory"
    done
    [[ ! -e ./release-manifest.json ]] || fail "release output already exists in the current directory"
    cp "$work/release-manifest.json" "./release-manifest.json"
    for line in "${required[@]}"; do
      name=${line%%$'\t'*}
      cp "$work/$name" "./$name"
    done
    printf 'Verified release inputs fetched: %s\n' "$version"
    ;;
  install)
    [[ $# == 4 || ( $# == 5 && "$5" == "--prepare-only" ) ]] || { usage >&2; exit 2; }
    prepare_only=false
    [[ $# == 5 ]] && prepare_only=true
    need docker; need python3; need openssl; need tar; need sha256sum; need curl; need gh; need jq
    [[ -f "$2" && -r "$2" ]] || fail "manifest is missing or unreadable"
    [[ -f "$3" && -r "$3" ]] || fail "bundle is missing or unreadable"
    manifest=$(realpath "$2") || fail "manifest is missing"
    bundle=$(realpath "$3") || fail "bundle is missing"
    root=$(realpath -m "$4")
    [[ "$(uname -s)/$(uname -m)" == "Linux/x86_64" ]] || fail "only Linux/amd64 is supported"
    [[ "$root" =~ ^/[A-Za-z0-9._/-]+$ ]] || fail "installation path may contain only simple local path characters"
    parent="$root"
    while [[ "$parent" != / ]]; do
      [[ ! -e "$parent/.git" ]] || fail "choose an installation directory outside every source checkout"
      parent=$(dirname "$parent")
    done
    [[ ! -e /.git ]] || fail "installation path is within a source checkout"
    docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 is required"
    [[ ! -e "$root" && ! -L "$4" ]] || fail "installation directory already exists; refusing to overwrite"
    [[ -d "$(dirname "$root")" && -w "$(dirname "$root")" ]] \
      || fail "installation directory must have an existing writable parent"
    free_kb=$(df -Pk "$(dirname "$root")" | awk 'NR==2 {print $4}')
    [[ "$free_kb" =~ ^[0-9]+$ && "$free_kb" -ge 5242880 ]] || fail "at least 5 GiB free disk space is required"
    manifest=$(realpath "$manifest"); bundle=$(realpath "$bundle")
    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    WORK_DIR=$work
    manifest_digest=$(sha256sum "$manifest" | cut -d' ' -f1)
    verify_subject "$manifest" release-manifest.json "$manifest_digest" "$manifest"
    asset=$(python3 -I "$SCRIPT_DIR/verify_manifest.py" "$manifest") \
      || fail "release manifest is invalid or unsupported"
    [[ "$(basename "$bundle")" == "$asset" ]] || fail "bundle name differs from the verified manifest"
    bundle_digest=$(sha256sum "$bundle" | cut -d' ' -f1)
    expected_bundle_digest=$(python3 -I - "$manifest" <<'PY'
import json,sys
print(json.load(open(sys.argv[1],encoding="utf-8"))["artifacts"]["standalone"]["sha256"])
PY
)
    [[ "$bundle_digest" == "$expected_bundle_digest" ]] || fail "bundle checksum mismatch"
    verify_subject "$manifest" "$asset" "$bundle_digest" "$bundle"
    schema=$(python3 -I - "$manifest" <<'PY'
import json,sys
print(json.load(open(sys.argv[1],encoding="utf-8"))["manifestSchemaVersion"])
PY
)
    if [[ "$schema" == 3 ]]; then
      manager_path=""
      compatibility_path=""
      for subject in deploymentManager compatibilityReport; do
        name=$(python3 -I - "$manifest" "$subject" <<'PY'
import json,sys
print(json.load(open(sys.argv[1],encoding="utf-8"))["artifacts"][sys.argv[2]]["asset"])
PY
)
        path="$(dirname "$manifest")/$name"
        [[ -f "$path" && -r "$path" ]] || fail "verified v3 release subject is missing: $subject"
        digest=$(sha256sum "$path" | cut -d' ' -f1)
        expected=$(python3 -I - "$manifest" "$subject" <<'PY'
import json,sys
print(json.load(open(sys.argv[1],encoding="utf-8"))["artifacts"][sys.argv[2]]["sha256"])
PY
)
        [[ "$digest" == "$expected" ]] || fail "release subject checksum mismatch: $subject"
        verify_subject "$manifest" "$name" "$digest" "$path"
        if [[ "$subject" == deploymentManager ]]; then manager_path=$path; else compatibility_path=$path; fi
      done
    fi
    extracted="$work/install-files"
    python3 -I "$SCRIPT_DIR/verify_manifest.py" "$manifest" \
      --bundle "$bundle" --extract "$extracted" >/dev/null \
      || fail "verified bundle inventory/content validation or safe extraction failed"
    read -r -p "Frontend local port [18083]: " frontend_port
    frontend_port=${frontend_port:-18083}
    read -r -p "Initial authorized human identity (name/email; create it in Keycloak after startup): " initial_identity
    [[ -n "$initial_identity" ]] || fail "an intended initial human identity must be specified"
    prepare_destination "$root" "$frontend_port" 18084 "$prepare_only"
    (umask 077; mkdir -- "$root/secrets")
    cp -R "$extracted/." "$root/"
    printf 'devlog-%s\n' "$(openssl rand -hex 8)" > "$root/.project"
    chmod 600 "$root/.project"
    for name in postgres-bootstrap devlog-db keycloak-db keycloak-admin devlog-service-auth devlog-credential-encryption; do
      if [[ "$name" == devlog-credential-encryption ]]; then
        openssl rand -base64 32 > "$root/secrets/$name"
      else
        openssl rand -hex 32 > "$root/secrets/$name"
      fi
      chmod 600 "$root/secrets/$name"
    done
    cp "$root/config.example" "$root/.env"
    chmod 600 "$root/.env"
    python3 -I - "$manifest" "$root/.env" "$root" "$frontend_port" <<'PY'
import json,sys
m=json.load(open(sys.argv[1],encoding="utf-8"))
values={
 "INSTALL_ROOT":sys.argv[3],
 "POSTGRES_IMAGE":m["infrastructure"]["images"]["postgres"]["image"],
 "KEYCLOAK_IMAGE":m["infrastructure"]["images"]["keycloak"]["image"],
 "CORE_IMAGE":m["artifacts"]["images"]["core"],
 "AI_ENGINE_IMAGE":m["artifacts"]["images"]["ai-engine"],
  "FRONTEND_IMAGE":m["artifacts"]["images"]["frontend"],
  "FRONTEND_PORT":sys.argv[4],
  "KEYCLOAK_PORT":"18084",
  "KEYCLOAK_ISSUER_URI":"http://devlog.localhost:18084/realms/devlog",
  "KEYCLOAK_ISSUER_ORIGIN":"http://devlog.localhost:18084",
 "AI_ENGINE_PUBLIC_BASE_URL":"",
}
path=sys.argv[2]
lines=open(path,encoding="utf-8").read().splitlines()
for key,value in values.items():
    replacement=f"{key}={value}"
    for i,line in enumerate(lines):
        if line.startswith(key+"="):
            lines[i]=replacement
            break
    else:
        lines.append(replacement)
open(path,"w",encoding="utf-8").write("\n".join(lines)+"\n")
PY
    python3 -I - "$root/keycloak/devlog-realm.json" "$frontend_port" <<'PY'
import json,sys
p=sys.argv[1]
r=json.load(open(p,encoding="utf-8"))
origin=f"http://devlog.localhost:{sys.argv[2]}"
for client in r["clients"]:
    if client["clientId"] == "devlog-core":
        client["redirectUris"]=[origin+"/*"]
        client["webOrigins"]=[origin]
open(p,"w",encoding="utf-8").write(json.dumps(r,indent=2)+"\n")
PY
    if [[ "$schema" == 3 ]]; then
      manifest_digest=$(sha256sum "$manifest" | cut -d' ' -f1)
      release_dir="$root/releases/$manifest_digest"
      (umask 077; mkdir -p "$release_dir")
      cp -- "$manifest" "$release_dir/release-manifest.json"
      cp -- "$bundle" "$release_dir/$(basename "$bundle")"
      cp -- "$manager_path" "$release_dir/$(basename "$manager_path")"
      cp -- "$compatibility_path" "$release_dir/$(basename "$compatibility_path")"
      python3 -I - "$root/compose.yaml" "$release_dir/compose.yaml" "$manifest" "$root/.active-release" "$manifest_digest" <<'PY'
import json,os,sys
template=open(sys.argv[1],encoding="utf-8").read()
m=json.load(open(sys.argv[3],encoding="utf-8"))
images={
 "CORE_IMAGE":m["artifacts"]["images"]["core"],
 "AI_ENGINE_IMAGE":m["artifacts"]["images"]["ai-engine"],
 "FRONTEND_IMAGE":m["artifacts"]["images"]["frontend"],
 "POSTGRES_IMAGE":m["infrastructure"]["images"]["postgres"]["image"],
 "KEYCLOAK_IMAGE":m["infrastructure"]["images"]["keycloak"]["image"],
}
for key,value in images.items():
 token="${"+key+":?"+("verified release image required" if key.endswith("_IMAGE") and key in
  ("CORE_IMAGE","AI_ENGINE_IMAGE","FRONTEND_IMAGE") else "verified infrastructure image required")+"}"
 if template.count(token) != 1: raise SystemExit(1)
 template=template.replace(token,value)
def write_private(path, text):
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,"w",encoding="utf-8") as stream:
  stream.write(text)
  stream.flush()
  os.fsync(stream.fileno())
# The maintenance profile is the release profile with restarts disabled, as
# deploy.py renders it; the historical preflight requires it to exist.
if template.count("restart: unless-stopped") < 1: raise SystemExit(1)
maintenance=template.replace("restart: unless-stopped",'restart: "no"')
write_private(sys.argv[2],template)
write_private(os.path.join(os.path.dirname(sys.argv[2]),"compose-maintenance.yaml"),maintenance)
open(sys.argv[4],"x",encoding="ascii").write(sys.argv[5]+"\n")
PY
      chmod 600 "$root/.active-release"
    fi
    printf 'Prepared installation files in %s\n' "$root"
    printf 'Review local port choices in %s/.env before starting.\n' "$root"
    if [[ "$prepare_only" == true ]]; then
      prepare_empty_storage "$root" "$(cat "$root/.project")" "$manifest_digest"
      printf 'Prepared isolated empty destination storage for %s.\n' "$(cat "$root/.project")"
      printf 'No application service was started; no migration was executed.\n'
      printf 'Preparation evidence: %s/.target-preparation.json\n' "$root"
      exit 0
    fi
    printf 'Starting pinned services; this may take several minutes.\n'
    "$root/compose.sh" pull \
      || fail "one or more pinned images could not be pulled"
    "$root/compose.sh" up -d \
      || fail "services failed to start; files are retained in $root. If Docker reports a port conflict, free that port, then run $root/compose.sh up -d and $root/diagnose.sh. Verify service readiness before human setup"
    deadline=$((SECONDS + 300))
    ready=0
    while (( SECONDS < deadline )); do
      if "$root/compose.sh" ps --format json | python3 -c '
import json,sys
expected={"postgres","keycloak","ai-engine","core","frontend"}
rows=[json.loads(line) for line in sys.stdin if line.strip()]
healthy={row.get("Service") for row in rows
         if row.get("State") == "running" and row.get("Health") == "healthy"}
raise SystemExit(0 if healthy == expected else 1)
'; then
        ready=1
        break
      fi
      sleep 5
    done
    [[ "$ready" == 1 ]] || fail "services did not all become healthy within 5 minutes; run diagnose.sh from $root"
    "$root/compose.sh" exec -T postgres psql -U devlog_bootstrap -d devlog_ai -Atc \
      "SELECT COUNT(*)::text || ':' || COALESCE(bool_and(success)::text,'false') FROM flyway_schema_history" \
      > "$work/flyway-status" || fail "Flyway migration history could not be read"
    grep -Eq '^[1-9][0-9]*:true$' "$work/flyway-status" \
      || fail "fresh database migration history is incomplete or unsuccessful"
    "$root/compose.sh" exec -T ai-engine python -c \
      "import json,urllib.request; d=json.load(urllib.request.urlopen('http://core:8080/actuator/health',timeout=5)); assert d.get('status') == 'UP'" \
      || fail "Core health or migration readiness check failed"
    "$root/compose.sh" exec -T ai-engine python -c \
      "import json,urllib.request; d=json.load(urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=5)); assert d.get('generationCapability') == 'NOT_CONFIGURED' and d.get('embeddingCapability') == 'NOT_CONFIGURED' and d.get('status') == 'healthy'" \
      || fail "AI Engine is not in the required provider-free health state"
    curl --fail --silent --show-error --max-time 10 --noproxy '*' \
      --resolve "devlog.localhost:$frontend_port:127.0.0.1" \
      "http://devlog.localhost:$frontend_port/health" -o /dev/null \
      || fail "Frontend loopback health check failed"
    discovery="$work/oidc-discovery.json"
    curl --fail --silent --show-error --max-time 15 --noproxy '*' \
      --resolve "devlog.localhost:18084:127.0.0.1" \
      "http://devlog.localhost:18084/realms/devlog/.well-known/openid-configuration" \
      -o "$discovery" || fail "Keycloak OIDC discovery is unavailable through the frontend origin"
    python3 -I - "$discovery" "$root/.env" <<'PY' || fail "Keycloak OIDC issuer does not match local configuration"
import json,sys
d=json.load(open(sys.argv[1],encoding="utf-8"))
env=dict(line.split("=",1) for line in open(sys.argv[2],encoding="utf-8") if "=" in line and not line.startswith("#"))
if d.get("issuer") != env.get("KEYCLOAK_ISSUER_URI"): raise SystemExit(1)
PY
    printf 'Services and fresh database are healthy. Human setup remains pending. Open http://devlog.localhost:%s and create/authorize the requested human identity: %s\n' \
      "$frontend_port" "$initial_identity"
    ;;
  fetch-operations)
    [[ $# == 3 ]] || { usage >&2; exit 2; }
    need curl; need gh; need python3; need sha256sum
    fetch_operations "$2" "$3"
    ;;
  activate-operations)
    [[ $# == 4 ]] || { usage >&2; exit 2; }
    need gh; need python3; need tar
    activate_operations "$2" "$3" "$4"
    ;;
  status)
    [[ $# == 2 ]] || { usage >&2; exit 2; }
    root=$(realpath "$2") || fail "installation directory is missing"
    [[ -f "$root/compose.yaml" && -f "$root/.env" ]] || fail "installation files are incomplete"
    "$root/compose.sh" ps
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
