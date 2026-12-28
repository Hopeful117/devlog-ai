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
usage() { printf 'Usage: %s fetch VERSION [--store DIR] | fetch-operations OPS_VERSION NEW_DIR | activate-operations INSTALL_ROOT DIR OPS_VERSION | install VERIFIED_MANIFEST VERIFIED_BUNDLE INSTALL_DIR [--prepare-only] | abandon-preparation INSTALL_DIR [--confirm STATEMENT] | status INSTALL_DIR\n' "$0"; }
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)

# One signature check: signature_check OUTPUT gh attestation verify ... Only a passing network failure is
# retried, with the identical check. The classes mirror development_candidate.py, and a test compares them.
# SIGNATURE_REASON receives a fixed explanation; the output of gh is never shown.
SIGNATURE_REASON=""
SIGNATURE_RETRY_LEFT=60
signature_failure_class() {
  local status=$1 errors=$2
  if [[ $status == 4 ]]; then echo setup
  elif [[ $status == 126 || $status == 127 ]]; then echo setup
  elif grep -qiE 'x509:|failed to verify certificate: ' "$errors"; then echo unknown
  elif grep -qiE 'rate limit|HTTP 429' "$errors"; then echo rate-limited
  elif grep -qiE 'gh auth login|HTTP 401|Bad credentials' "$errors"; then echo setup
  elif grep -qiE 'verifying with issuer|no attestations found|no matching (attestations|predicate)|HTTP 404|failed to verify (signature|log inclusion|timestamps|signed|leaf|certificate identity)|expected [[:alnum:]_]+ to be|error getting bundle version|unsupported media type' "$errors"; then echo refused
  elif grep -qiE 'no valid Sigstore verifiers could be initialized|HTTP 5[0-9][0-9]|Bad Gateway|Service Unavailable|Gateway Time-?out|timed? ?out|deadline exceeded|connection (reset|refused)|broken pipe|no such host|server misbehaving|failure in name resolution|network is unreachable|no route to host|unexpected EOF|error connecting to' "$errors"; then echo passing
  else echo unknown
  fi
}
signature_check() {
  local output=$1 attempt=1 status class delay started errors
  shift
  errors=$(mktemp) || return 1
  while true; do
    status=0
    started=$SECONDS
    "$@" > "$output" 2> "$errors" || status=$?
    (( attempt == 1 )) || SIGNATURE_RETRY_LEFT=$((SIGNATURE_RETRY_LEFT - (SECONDS - started)))
    if [[ $status == 0 ]]; then rm -f "$errors"; return 0; fi
    class=$(signature_failure_class "$status" "$errors")
    delay=$((attempt == 1 ? 2 : 5))
    if [[ $class != passing ]] || (( attempt == 3 || SIGNATURE_RETRY_LEFT <= delay )); then break; fi
    sleep "$delay"
    SIGNATURE_RETRY_LEFT=$((SIGNATURE_RETRY_LEFT - delay))
    attempt=$((attempt + 1))
  done
  rm -f "$errors"
  case $class in
    passing) SIGNATURE_REASON="GitHub or the Sigstore trust servers could not be reached after $attempt attempt(s); check the network and run the command again" ;;
    rate-limited) SIGNATURE_REASON="the GitHub request limit is reached; wait before running the command again" ;;
    setup) SIGNATURE_REASON="GitHub CLI is missing or not signed in; repair it, then run the command again" ;;
    refused) SIGNATURE_REASON=${SIGNATURE_REASON:-"the signature is missing, invalid, or not from the expected build; do not use this material"} ;;
    *) SIGNATURE_REASON="GitHub CLI failed for an unrecognised reason; run gh attestation verify by hand to see it" ;;
  esac
  return 1
}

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
  local existing_networks existing_volumes engine_id lock_fd

  # Held until this process and every child it started are gone, so an unfinished
  # preparation cannot be abandoned while one of its Docker requests is still running.
  (umask 077; : >>"$root/.standalone-maintenance.lock") \
    || fail "could not create the installation maintenance lock"
  exec {lock_fd}<>"$root/.standalone-maintenance.lock"
  python3 -I - "$lock_fd" "$installation_id" "$$" <<'PY' \
    || fail "another maintenance operation holds this installation"
import fcntl,os,sys
fd=int(sys.argv[1])
try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
except BlockingIOError: raise SystemExit(1) from None
os.ftruncate(fd,0)
os.write(fd,f"{sys.argv[2]} {sys.argv[3]}\n".encode("ascii"))
os.fsync(fd)
PY
  engine_id=$(docker info --format '{{.ID}}') && [[ "$engine_id" =~ ^[A-Za-z0-9:._-]{1,128}$ ]] \
    || fail "Docker engine identity is unavailable; target storage was not prepared"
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

  python3 -I - "$root" "$installation_id" "$manifest_digest" "$network_name" PREPARING "$network_subnet" "$engine_id" <<'PY' \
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
    "dockerEngineId":sys.argv[7],
}
# Published complete or not at all: an interruption never leaves a truncated record.
# The maintenance lock excludes another writer between the check above and the rename.
temp=root/f".target-preparation.{uuid.uuid4().hex}.tmp"
fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
with os.fdopen(fd,"w",encoding="utf-8") as stream:
    json.dump(record,stream,sort_keys=True,separators=(",",":"))
    stream.write("\n")
    stream.flush()
    os.fsync(stream.fileno())
os.replace(temp,path)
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

# Story 0316: abandon an interrupted `install --prepare-only`. Without a confirmation this only
# prints the plan. Every resource must be proven to belong to the preparation and to be unused;
# any doubt refuses before the first removal. Installation files are never deleted.
abandon_preparation() {
  python3 -I -B - "$1" "$2" "$SCRIPT_DIR/verify_manifest.py" <<'PY'
import datetime,fcntl,hashlib,importlib.util,json,os,re,stat,subprocess,sys,uuid
from pathlib import Path

PROJECT="com.docker.compose.project"
VOLUMES=("postgres-data","keycloak-data","ai-data","core-workspaces")
RECORD=".target-preparation.json"
LOCK=".standalone-maintenance.lock"
BASE_KEYS={"recordVersion","installationId","manifestSha256","state","network","volumes",
           "applicationServicesStarted","flywayExecuted"}


class Refused(Exception):
    pass


def docker(*args,timeout=120):
    try:
        done=subprocess.run(["docker",*args],stdin=subprocess.DEVNULL,capture_output=True,
                            text=True,timeout=timeout,check=False)
    except (OSError,UnicodeError,subprocess.TimeoutExpired):
        raise Refused(f"docker {args[0]} {args[1]} did not complete") from None
    if done.returncode:
        raise Refused(f"docker {args[0]} {args[1]} failed")
    return done.stdout


def private_file(path,label):
    try: info=path.lstat()
    except OSError: raise Refused(f"{label} is missing") from None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_uid!=os.geteuid()
            or stat.S_IMODE(info.st_mode)&0o077 or info.st_size>64*1024):
        raise Refused(f"{label} is not a private regular file")
    try: return path.read_text(encoding="utf-8")
    except (OSError,UnicodeError): raise Refused(f"{label} is unreadable") from None


def unique(pairs):
    value=dict(pairs)
    if len(value)!=len(pairs): raise ValueError
    return value


def read_record(root,installation):
    if not os.path.lexists(root/RECORD):
        raise Refused("this directory has no preparation record. Either the preparation stopped before it "
                      "created any Docker resource, or this is an ordinary installation")
    try: record=json.loads(private_file(root/RECORD,"preparation record"),object_pairs_hook=unique)
    except ValueError: raise Refused("preparation record is malformed; ownership cannot be proven") from None
    state=record.get("state") if type(record) is dict else None
    if state=="EMPTY_STORAGE_PREPARED":
        raise Refused("the preparation is complete; only an interrupted one can be abandoned")
    if state not in ("PREPARING","ABANDONING","ABANDONED"):
        raise Refused("preparation record state is unknown")
    expected=BASE_KEYS|({"abandonment"} if state!="PREPARING" else set())
    network=record.get("network")
    if (set(record)-{"dockerEngineId"}!=expected or record["recordVersion"]!=1
            or record["installationId"]!=installation
            or not re.fullmatch(r"[0-9a-f]{64}",str(record["manifestSha256"]))
            or record["applicationServicesStarted"] is not False or record["flywayExecuted"] is not False
            or type(network) is not dict or set(network)!={"name","id","internal","subnet"}
            or network["name"]!=f"{installation}_default" or network["id"] is not None
            or network["internal"] is not True or not isinstance(network["subnet"],str)
            or record["volumes"]!={name:{"name":f"{installation}_{name}","state":"NOT_CREATED"}
                                   for name in VOLUMES}
            or not isinstance(record.get("dockerEngineId",""),str)):
        raise Refused("preparation record does not describe an interrupted preparation of this installation")
    if state!="PREPARING":
        plan=record["abandonment"].get("resources") if type(record["abandonment"]) is dict else None
        if type(plan) is not dict or set(plan)!={"engineId","network","volumes"} or type(plan["volumes"]) is not dict:
            raise Refused("abandonment record is malformed")
    return record


def write_record(root,record):
    temp=root/f".target-preparation.{uuid.uuid4().hex}.tmp"
    fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as stream:
            json.dump(record,stream,sort_keys=True,separators=(",",":"))
            stream.write("\n"); stream.flush(); os.fsync(stream.fileno())
        os.replace(temp,root/RECORD)
        directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
        try: os.fsync(directory)
        finally: os.close(directory)
    finally:
        temp.unlink(missing_ok=True)


def take_lock(root,installation,execute):
    path=root/LOCK
    if not execute and not os.path.lexists(path):
        return None
    try: fd=os.open(path,(os.O_RDWR|os.O_CREAT if execute else os.O_RDONLY)|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    except OSError: raise Refused("maintenance lock is unsafe") from None
    info=os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_uid!=os.geteuid()
            or stat.S_IMODE(info.st_mode)&0o077):
        raise Refused("maintenance lock is not a private regular file")
    try: fcntl.flock(fd,(fcntl.LOCK_EX if execute else fcntl.LOCK_SH)|fcntl.LOCK_NB)
    except BlockingIOError:
        raise Refused("the preparation or another maintenance operation is still running") from None
    if execute:
        os.ftruncate(fd,0)
        os.write(fd,f"{installation} {os.getpid()}\n".encode("ascii"))
        os.fsync(fd)
    return fd


def check_directory(root,verifier):
    # Only what the installer lays out is accepted. A journal, a selected Operations version, a restore
    # or cutover marker, or any unknown entry means the directory may have been used since.
    spec=importlib.util.spec_from_file_location("verify_manifest",verifier)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    known={name.split("/")[0] for name in module.BUNDLE_FILES}|{
        "bundle-inventory.json",".project",".env","secrets","releases",".active-release",
        RECORD,".target-network.override.yaml",LOCK}
    for entry in sorted(os.listdir(root)):
        if entry not in known and not re.fullmatch(r"\.target-preparation\.[0-9a-f]{32}\.tmp",entry):
            raise Refused(f"unexpected entry {entry!r} in the directory; the installation may have been used")
    settings=[line.split("=",1) for line in private_file(root/".env","installation configuration").splitlines()
              if "=" in line and not line.startswith("#")]
    values={}
    for key,value in settings:
        if key in values: raise Refused("installation configuration has a duplicate entry")
        values[key]=value
    if values.get("INSTALL_ROOT")!=str(root):
        raise Refused("the directory was moved or copied; it no longer proves what it owns")
    return values.get("POSTGRES_IMAGE","")


def refuse_containers(*filters):
    for item in filters:
        if docker("ps","--all","--quiet","--no-trunc","--filter",item).split():
            raise Refused("a container, running or stopped, uses this installation; it may be active")


def names(kind):
    return docker(kind,"ls","--format","{{.Name}}").splitlines()


def inspect(kind,name):
    try: rows=json.loads(docker(kind,"inspect",name))
    except ValueError: rows=None
    if type(rows) is not list or len(rows)!=1 or type(rows[0]) is not dict:
        raise Refused(f"{kind} {name} cannot be identified")
    return rows[0]


def prove_network(installation,name,subnet):
    refuse_containers(f"network={name}")
    row=inspect("network",name)
    ipam=(row.get("IPAM") or {}).get("Config") or []
    if (row.get("Name")!=name or not re.fullmatch(r"[0-9A-Za-z_-]{1,128}",str(row.get("Id")))
            or row.get("Labels")!={PROJECT:installation,"com.docker.compose.network":"default"}
            or row.get("Internal") is not True or row.get("Driver")!="bridge" or row.get("Scope")!="local"
            or [item.get("Subnet") for item in ipam]!=[subnet]):
        raise Refused(f"network {name} is not the one this preparation creates")
    if row.get("Containers"):
        raise Refused(f"network {name} has an attached endpoint")
    return {"name":name,"id":row["Id"],"created":row.get("Created")}


def prove_volume(installation,logical,image):
    name=f"{installation}_{logical}"
    refuse_containers(f"volume={name}")
    row=inspect("volume",name)
    if (row.get("Name")!=name or row.get("Driver")!="local" or row.get("Scope")!="local" or row.get("Options")
            or row.get("Labels")!={PROJECT:installation,"com.docker.compose.volume":logical}):
        raise Refused(f"volume {name} is not the one this preparation creates")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/:-]*@sha256:[0-9a-f]{64}",image):
        raise Refused("the pinned PostgreSQL image is not identified; volumes cannot be proven empty")
    try: docker("image","inspect",image)
    except Refused:
        raise Refused("volumes cannot be proven empty without the pinned PostgreSQL image. "
                      f"Run: docker pull {image}") from None
    content=docker("run","--pull=never","--rm","--network","none","--read-only",
                   "--mount",f"type=volume,source={name},target=/v,readonly,volume-nocopy",
                   "--entrypoint","find",image,"/v","-mindepth","1","-maxdepth","1","-print","-quit")
    if content.strip():
        raise Refused(f"volume {name} contains data")
    return {"name":name,"created":row.get("CreatedAt")}


def survey(record,installation,image):
    engine=docker("info","--format","{{.ID}}").strip()
    if not engine: raise Refused("Docker engine identity is unavailable")
    if record.get("dockerEngineId",engine)!=engine:
        raise Refused("the preparation was made on another Docker engine; select that engine first")
    refuse_containers(f"label={PROJECT}={installation}")
    network=f"{installation}_default"
    expected={"network":{network},"volume":{f"{installation}_{item}" for item in VOLUMES}}
    present={}
    for kind in ("network","volume"):
        listed=names(kind)
        labelled=docker(kind,"ls","--filter",f"label={PROJECT}={installation}","--format","{{.Name}}").splitlines()
        related=[item for item in listed if item.startswith(f"{installation}_")]
        if not set(labelled)|set(related)<=expected[kind]:
            raise Refused(f"an unexpected {kind} is attributed to this installation")
        if len(related)!=len(set(related)): raise Refused(f"two {kind}s share one name")
        present[kind]=set(related)
    return {
        "engineId":engine,
        "network":prove_network(installation,network,record["network"]["subnet"]) if present["network"] else None,
        "volumes":{item:prove_volume(installation,item,image) for item in VOLUMES
                   if f"{installation}_{item}" in present["volume"]},
    }


def check_resume(found,planned):
    if found["engineId"]!=planned["engineId"]:
        raise Refused("the abandonment started on another Docker engine; select that engine first")
    if (found["network"] not in (None,planned["network"])
            or any(planned["volumes"].get(name)!=item for name,item in found["volumes"].items())):
        raise Refused("a resource changed since the abandonment started")


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def main(argument,confirmation,verifier):
    try: root=Path(argument).resolve(strict=True)
    except OSError: raise Refused("installation directory is missing") from None
    if not root.is_dir() or root.stat().st_uid!=os.geteuid():
        raise Refused("installation directory is not owned by the current user")
    if not os.path.lexists(root/".project"):
        raise Refused("this directory has no installation identity")
    installation=private_file(root/".project","installation identity").strip()
    if not re.fullmatch(r"devlog-[0-9a-f]{16}",installation):
        raise Refused("installation identity is unsupported")
    lock=take_lock(root,installation,bool(confirmation))
    record=read_record(root,installation)
    image=check_directory(root,verifier)
    found=survey(record,installation,image)
    remaining=[*(item["name"] for item in found["volumes"].values()),
               *([found["network"]["name"]] if found["network"] else [])]
    if record["state"]!="PREPARING":
        check_resume(found,record["abandonment"]["resources"])
    if record["state"]=="ABANDONED":
        if remaining: raise Refused("the preparation is recorded as abandoned but resources exist")
        print(f"Preparation {installation} is already abandoned. Nothing was changed.")
        return
    bound={"root":str(root),"record":record,"found":found}
    digest=hashlib.sha256(json.dumps(bound,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    statement=f"ABANDON-PREPARATION installation={installation} plan={digest}"
    if not confirmation:
        print(f"Interrupted preparation: {installation} ({record['state']})")
        print(f"Docker engine: {found['engineId']}")
        if "dockerEngineId" not in record:
            print("Warning: the record does not name its Docker engine. Check that this is the right one.")
        print("Would remove: "+(", ".join(remaining) or "no Docker resource, none exists"))
        print(f"Would keep: every file in {root}")
        print(f"Nothing was changed. To proceed, pass: --confirm \"{statement}\"")
        return
    if confirmation!=statement:
        raise Refused("the confirmation does not match the current plan; run the command without --confirm")
    if record["state"]=="PREPARING":
        record["state"]="ABANDONING"
        record["abandonment"]={"startedAt":now(),"resources":found}
        write_record(root,record)
    try:
        for logical,item in found["volumes"].items():
            if prove_volume(installation,logical,image)!=item:
                raise Refused(f"volume {item['name']} changed")
            docker("volume","rm",item["name"])
        if found["network"]:
            if prove_network(installation,found["network"]["name"],record["network"]["subnet"])!=found["network"]:
                raise Refused("network changed")
            docker("network","rm",found["network"]["id"])
        left=survey(record,installation,image)
        if left["network"] or left["volumes"]: raise Refused("a resource still exists after removal")
    except Refused as error:
        raise Refused(f"{error}. The abandonment is unfinished; run the command again without --confirm") from None
    record["state"]="ABANDONED"
    record["abandonment"]["completedAt"]=now()
    write_record(root,record)
    print(f"Preparation {installation} abandoned. Its Docker resources no longer exist.")
    print(f"Files and unused secrets remain in {root}; delete them yourself when you no longer need them.")


try:
    main(*sys.argv[1:4])
except Refused as error:
    print(f"Abandonment refused: {error}.",file=sys.stderr)
    raise SystemExit(1) from None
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
  SIGNATURE_REASON=""
  if verify_origin_attestation "$manifest" "$subject" "$digest" "$target"; then
    export_verified_subject "$target" "$digest"
    return 0
  fi
  verify_continuation_attestation "$manifest" "$subject" "$digest" "$target" \
    || fail "attestation for $subject verifies neither as the origin build nor as a continuation bound to it${SIGNATURE_REASON:+: $SIGNATURE_REASON}"
}

# The origin signer and its predicate are both exact. Returns non-zero, never accepts, on any mismatch.
verify_origin_attestation() {
  local manifest=$1 subject=$2 digest=$3 target=$4 workflow_sha
  workflow_sha=$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1],encoding="utf-8"))["workflow"]["sha"])' "$manifest") \
    || return 1
  signature_check "$WORK_DIR/verification.json" gh attestation verify "$target" --repo Hopeful117/devlog-ai \
    --bundle "$WORK_DIR/attestation.bundle.jsonl" \
    --signer-workflow Hopeful117/devlog-ai/.github/workflows/release.yml \
    --signer-digest "$workflow_sha" --source-ref refs/heads/main \
    --source-digest "$workflow_sha" --deny-self-hosted-runners \
    --predicate-type https://github.com/Hopeful117/devlog-ai/attestations/release-build/v1 \
    --format json || return 1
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
  signature_check "$WORK_DIR/continuation-discovery.json" gh attestation verify "$target" \
    --repo Hopeful117/devlog-ai --bundle "$WORK_DIR/attestation.bundle.jsonl" \
    --signer-workflow "$signer" --source-ref refs/heads/main \
    --deny-self-hosted-runners --predicate-type "$base" --format json || return 1
  while IFS= read -r pin; do
    [[ -n "$pin" ]] || continue
    signature_check "$WORK_DIR/continuation.json" gh attestation verify "$target" \
      --repo Hopeful117/devlog-ai --bundle "$WORK_DIR/attestation.bundle.jsonl" \
      --signer-workflow "$signer" --signer-digest "$pin" \
      --source-ref refs/heads/main --source-digest "$pin" \
      --deny-self-hosted-runners --predicate-type "$base" --format json || continue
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
  signature_check "$dir/operations-verification.json" gh attestation verify "$archive" \
    --repo Hopeful117/devlog-ai --bundle "$bundle" \
    --signer-workflow Hopeful117/devlog-ai/.github/workflows/operations-release.yml \
    --signer-digest "$workflow_sha" --source-ref refs/heads/main --source-digest "$source_sha" \
    --deny-self-hosted-runners --predicate-type "$OPS_PREDICATE" --format json \
    || fail "operations provenance verification failed for $version: $SIGNATURE_REASON"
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
  abandon-preparation)
    [[ $# == 2 || ( $# == 4 && "$3" == --confirm && -n "$4" ) ]] || { usage >&2; exit 2; }
    need docker; need python3
    abandon_preparation "$2" "${4:-}"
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
