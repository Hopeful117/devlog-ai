"""Bounded, redacted screening of the exact candidate bytes before staging."""

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tarfile
import tempfile
import zipfile
import zlib


CHUNK = 2 * 1024 * 1024
OVERLAP = 32 * 1024
MAX_INSTALL_BUNDLE = 8 * 1024 * 1024
MAX_INSTALL_MEMBER = 1024 * 1024
MAX_INSTALL_MEMBERS = 32
HEX = r"[0-9a-f]{64}"
INSTALL_BUNDLE_FILES = {
    "README.md",
    "bootstrap.sh",
    "compose.yaml",
    "compose.sh",
    "backup.sh",
    "recover.sh",
    "config.example",
    "diagnose.sh",
    "infrastructure.json",
    "keycloak-secrets.sh",
    "keycloak/devlog-realm.json",
    "postgres-init.sh",
    "verify_manifest.py",
    "recovery.py",
    "maintenance.py",
}
LAYER_FORMATS = {
    "application/vnd.oci.image.layer.v1.tar": "r|",
    "application/vnd.oci.image.layer.v1.tar+gzip": "r|gz",
}
INSTALL_PATHS = ("/data/", "/var/lib/devlog-ai/", "/run/secrets/", "/var/run/secrets/")
SENSITIVE_NAMES = {
    ".git-credentials", ".netrc", ".npmrc", ".pypirc", "credentials.json", "id_rsa", "id_ed25519", "id_ecdsa",
}
KEY_NAME = rb"(?:password|passwd|client[_-]?secret|service[_-]?secret|api[_-]?key|access[_-]?token|github[_-]?token|gh[_-]?token|encryption[_-]?key)"
CONFIG_SECRET = re.compile(
    rb"""(?im)(?:^|[,{])[ \t]*["']?(?:[\w.-]+[._-])?""" + KEY_NAME
    + rb"""["']?[ \t]*[:=][ \t]*["']?(?P<value>[^ \t\r\n"'#,}]+)"""
)
CONFIG_CREDENTIAL_URL = re.compile(rb"\b(?:https?|postgres(?:ql)?|mysql|redis|amqps?)://[^/\s:@]+:[^/\s@]+@")
TOKEN = re.compile(
    rb"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{45,}|"
    rb"sk-(?:proj-|svcacct-|ant-)[A-Za-z0-9_-]{30,}|AIza[A-Za-z0-9_-]{35}|"
    rb"(?:AKIA|ASIA)[A-Z0-9]{16}|xox[baprs]-[A-Za-z0-9-]{25,})\b"
)
PEM = re.compile(
    rb"-----BEGIN ((?:OPENSSH |RSA |EC |DSA |ENCRYPTED |PGP )?PRIVATE KEY(?: BLOCK)?)-----\s*"
    rb"([A-Za-z0-9+/=\r\n]{40,25000})-----END \1-----"
)
GNUTLS_LIBRARY = re.compile(r"(?:usr/)?lib/x86_64-linux-gnu/libgnutls\.so\.[\d.]+")
# Public GnuTLS vectors checked against lib/crypto-selftests-pk.c during rc.1
# triage. Exceptions are for exact bytes in the system library only.
GNUTLS_TEST_KEYS = {
    "0abce0c5fd3b863ee4d881dcc5382b334393868cef4c32e687d87ce334d456b8",
    "24a2416c5abbb67327599619c25906553b849d79cbc413e2a061f12de6718838",
    "30db3ea6d728b88c03c56388f64efb5bfe5e8d0ed3640482108ac79645304e6f",
    "518a21fe5a8a54f8f31d8913c3aa5be433ba94871630b3f85009c146bd3b844e",
    "6d03bbf47115fad00d6f990593a6465ca693d0f6d797721cfc94b0190349b50d",
    "8f642f0351e1761dd3f7d8934a2da0a5eacd7f8a2c0440d8e2bf58ff2a6e847d",
    "9ab6db67523ba6071fdb948b3ce38349ec08fb726f359abbbca33a3a84238ba2",
    "bbe1aa11658d78c055f3d4ea85c76fa05c5728b7ad033122f87ff5948b2a5123",
    "bf552d2ff30b20f0b0ee2bcc357a5ab68dbe899ae09a0071b097bee2d2434332",
    "c780c483da21d36753a9662fc03234d3fda795fe0bad451fbfa01dab43321ac5",
    "cadf1e62661d5d21a7fce2c80b3319022ee366137e4b302a7ea78b7f17d6f599",
    "f287c70b1db074fe73f73bfb1f09a8b0231e0d951d5bfd30a742bcb9de9195ab",
}


class ContentError(ValueError):
    """Only fixed diagnostics are exposed; paths and matches may contain secrets."""


def scan_bytes(data, path, config=False):
    if TOKEN.search(data):
        raise ContentError("Credential-shaped token detected.")
    for key in PEM.finditer(data):
        digest = hashlib.sha256(re.sub(rb"\s+", b"", key[2])).hexdigest()
        if not (GNUTLS_LIBRARY.fullmatch(path) and digest in GNUTLS_TEST_KEYS):
            raise ContentError("Private key material detected.")
    if config:
        if CONFIG_CREDENTIAL_URL.search(data):
            raise ContentError("Credential-bearing URL in configuration or build metadata.")
        for assignment in CONFIG_SECRET.finditer(data):
            value = assignment["value"]
            if not (value.startswith((b"$", b"<", b"{{"))
                    or value.lower() in (b"null", b"none", b"changeme", b"example")):
                raise ContentError("Literal credential in configuration or build metadata.")


def scan_stream(stream, path, config=False):
    carry = b""
    while chunk := stream.read(CHUNK):
        data = carry + chunk
        scan_bytes(data, path, config)
        carry = data[-OVERLAP:]


def member_path(raw_path, *, empty_git_marker=False):
    path = PurePosixPath(raw_path)
    if path.is_absolute() or ".." in path.parts or "\\" in raw_path:
        raise ContentError("Unsafe path in candidate archive.")
    normalized = str(path)
    name = path.name.lower()
    git_metadata = ".git" in path.parent.parts or (name == ".git" and not empty_git_marker)
    if (name in SENSITIVE_NAMES or name == ".env"
            or (name.startswith(".env.") and name not in (".env.example", ".env.template", ".env.sample"))
            or name.endswith((".p12", ".pfx", ".jks"))
            or git_metadata
            or any(("/" + normalized).startswith(prefix) for prefix in INSTALL_PATHS)):
        raise ContentError("Credential or installation path detected in candidate archive.")
    return normalized


def scan_member(stream, path, depth=0):
    suffix = PurePosixPath(path).suffix.lower()
    if suffix in (".pem", ".key", ".ppk"):
        data = stream.read(CHUNK + 1)
        if len(data) > CHUNK or re.search(rb"-----BEGIN [^\r\n-]*PRIVATE KEY|PuTTY-User-Key-File-", data):
            raise ContentError("Private key or uninspectable key file detected.")
        scan_bytes(data, path)
        return
    if suffix in (".jar", ".war", ".zip", ".whl", ".jmod"):
        if depth >= 4:
            raise ContentError("Nested archive limit reached.")
        with tempfile.SpooledTemporaryFile(max_size=CHUNK) as nested:
            shutil.copyfileobj(stream, nested)
            scan_zip(nested, depth + 1)
    else:
        scan_stream(stream, path, config=(
            PurePosixPath(path).name.startswith(".env.")
            or (suffix in (".properties", ".yaml", ".yml", ".json")
                and path.startswith(("BOOT-INF/classes/", "app/app/", "usr/share/nginx/html/")))
        ))


def scan_zip(stream, depth=0):
    try:
        with zipfile.ZipFile(stream) as archive:
            scan_bytes(archive.comment, "")
            for entry in archive.infolist():
                scan_bytes(entry.filename.encode(), "")
                scan_bytes(entry.comment, "")
                if not entry.is_dir():
                    with archive.open(entry) as member:
                        scan_member(member, member_path(entry.filename), depth)
    except zlib.error:
        raise ContentError("Invalid compressed ZIP member.") from None


def safe_blob(archive, descriptor):
    digest = descriptor["digest"]
    if not re.fullmatch(rf"sha256:{HEX}", digest):
        raise ContentError("Invalid OCI descriptor.")
    blob = archive.getmember(f"blobs/sha256/{digest.split(':')[1]}")
    if not blob.isfile() or blob.size != descriptor["size"]:
        raise ContentError("OCI blob size or type differs from its descriptor.")
    with archive.extractfile(blob) as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest.split(":")[1]:
            raise ContentError("OCI blob digest differs from its descriptor.")
    return archive.extractfile(blob)


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ContentError("Duplicate OCI metadata field.")
    return fields


def read_metadata(stream):
    data = stream.read(CHUNK + 1)
    if len(data) > CHUNK:
        raise ContentError("Oversized OCI metadata.")
    scan_bytes(data, "")
    return json.loads(data, object_pairs_hook=unique_fields)


def read_json_blob(archive, descriptor):
    with safe_blob(archive, descriptor) as stream:
        return read_metadata(stream)


def inspect_config(config, identity):
    source = identity["source"]
    if (config["os"], config["architecture"]) != ("linux", "amd64"):
        raise ContentError("Unexpected OCI platform.")
    expected_labels = {
        "org.opencontainers.image.source": f"https://github.com/{source['repository']}",
        "org.opencontainers.image.revision": source["sha"],
        "org.opencontainers.image.version": identity["releaseVersion"],
    }
    if not expected_labels.items() <= config["config"]["Labels"].items():
        raise ContentError("OCI source or release labels differ from the approved identity.")
    scan_bytes(json.dumps(config).encode(), "")
    for env in config["config"].get("Env", []):
        scan_bytes(env.encode(), "", config=True)
    for entry in config.get("history", []):
        command = entry.get("created_by", "").encode()
        scan_bytes(command, "")
        # Docker history wraps ENV/ARG assignments in BuildKit or shell prefixes.
        for assignment in re.split(rb"(?i)\b(?:ENV|ARG)\s+", command)[1:]:
            for setting in re.finditer(rb"""(?:^|\s)([A-Za-z_][A-Za-z0-9_]*=(?:"[^"]*"|'[^']*'|\S+))""", assignment):
                scan_bytes(setting[1], "", config=True)


def scan_oci(path, expected_digest, identity):
    with tarfile.open(path, "r:") as archive:
        names = [entry.name for entry in archive.getmembers()]
        if len(set(names)) != len(names):
            raise ContentError("Duplicate OCI archive members.")
        index = archive.getmember("index.json")
        if not index.isfile():
            raise ContentError("Invalid OCI index.")
        with archive.extractfile(index) as stream:
            entries = read_metadata(stream)["manifests"]
        if len(entries) != 1 or entries[0]["digest"] != expected_digest:
            raise ContentError("OCI archive differs from the release inventory.")
        manifest = read_json_blob(archive, entries[0])
        inspect_config(read_json_blob(archive, manifest["config"]), identity)
        layers = manifest["layers"]
        if not layers:
            raise ContentError("OCI manifest has no layers.")
        for layer in layers:
            mode = LAYER_FORMATS.get(layer["mediaType"])
            if mode is None:
                raise ContentError("Unsupported OCI layer format.")
            try:
                with safe_blob(archive, layer) as stream, tarfile.open(fileobj=stream, mode=mode) as tar:
                    for entry in tar:
                        scan_bytes(entry.name.encode(), "")
                        if not entry.isdir():
                            # The archived AI Engine includes an empty .git marker in uv material.
                            # Reject Git metadata and pointers; an empty regular file carries neither.
                            path_in_layer = member_path(
                                entry.name, empty_git_marker=entry.isfile() and entry.size == 0,
                            )
                            if entry.isfile():
                                with tar.extractfile(entry) as member:
                                    scan_member(member, path_in_layer)
                            elif entry.issym() or entry.islnk():
                                scan_bytes(entry.linkname.encode(), "")
            except zlib.error:
                raise ContentError("Invalid compressed OCI layer.") from None


def scan_candidate(directory, inventory, identity):
    for component, reference in inventory["images"].items():
        digest = reference.rsplit("@", 1)[1]
        scan_oci(directory / f"{component}.tar", digest, identity)
    scan_zip(directory / inventory["mcp"]["asset"])


def scan_install_bundle(path, identity):
    """Validate the exact standalone tarball bytes and its closed file inventory."""
    if path.stat().st_size > MAX_INSTALL_BUNDLE:
        raise ContentError("Standalone installation bundle exceeds its size limit.")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != identity["sha256"]:
            raise ContentError("Standalone installation bundle digest mismatch.")
    try:
        with tarfile.open(path, "r:gz") as archive:
            members = archive.getmembers()
            if len(members) > MAX_INSTALL_MEMBERS or len({m.name for m in members}) != len(members):
                raise ContentError("Standalone bundle has too many or duplicate members.")
            regular = {}
            directories = set()
            allowed_directories = {
                str(PurePosixPath(name).parent)
                for name in INSTALL_BUNDLE_FILES
                if str(PurePosixPath(name).parent) != "."
            }
            for member in members:
                path_name = member_path(member.name)
                if member.isdir():
                    directories.add(path_name.rstrip("/"))
                    if path_name.rstrip("/") not in allowed_directories:
                        raise ContentError("Standalone bundle contains an unexpected directory.")
                    continue
                if not member.isfile() or member.size > MAX_INSTALL_MEMBER:
                    raise ContentError("Standalone bundle contains an unsupported member type or size.")
                if path_name == "bundle-inventory.json":
                    regular[path_name] = member
                    continue
                if path_name not in INSTALL_BUNDLE_FILES:
                    raise ContentError("Standalone bundle contains an unexpected resource.")
                regular[path_name] = member
            if set(regular) != INSTALL_BUNDLE_FILES | {"bundle-inventory.json"}:
                raise ContentError("Standalone bundle resource inventory is incomplete.")

            inventory_member = regular["bundle-inventory.json"]
            inventory_stream = archive.extractfile(inventory_member)
            inventory_bytes = inventory_stream.read(MAX_INSTALL_MEMBER + 1)
            if len(inventory_bytes) > MAX_INSTALL_MEMBER:
                raise ContentError("Standalone bundle inventory is oversized.")
            if hashlib.sha256(inventory_bytes).hexdigest() != identity["inventorySha256"]:
                raise ContentError("Standalone bundle inventory digest mismatch.")
            inventory = json.loads(inventory_bytes, object_pairs_hook=unique_fields)
            if type(inventory) is not dict or inventory.keys() != {"schemaVersion", "files"}:
                raise ContentError("Invalid standalone bundle inventory.")
            if type(inventory["schemaVersion"]) is not int or inventory["schemaVersion"] != 1:
                raise ContentError("Unsupported standalone bundle inventory version.")
            files = inventory["files"]
            if type(files) is not list:
                raise ContentError("Invalid standalone bundle file list.")
            expected_paths = sorted(INSTALL_BUNDLE_FILES)
            if [entry.get("path") for entry in files if type(entry) is dict] != expected_paths:
                raise ContentError("Standalone bundle inventory paths are incomplete or unordered.")
            for entry in files:
                if type(entry) is not dict or entry.keys() != {"path", "sha256"}:
                    raise ContentError("Invalid standalone bundle file identity.")
                path_name = member_path(entry["path"])
                if not re.fullmatch(HEX, entry["sha256"]):
                    raise ContentError("Invalid standalone bundle member digest.")
                member = regular[path_name]
                stream = archive.extractfile(member)
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
                if digest != entry["sha256"]:
                    raise ContentError("Standalone bundle member digest mismatch.")
                stream = archive.extractfile(member)
                scan_member(stream, path_name)
                stream = archive.extractfile(member)
                for chunk in iter(lambda: stream.read(CHUNK), b""):
                    scan_bytes(chunk, path_name, config=True)
    except (OSError, tarfile.TarError, zlib.error, json.JSONDecodeError):
        raise ContentError("Standalone installation bundle is invalid or unreadable.") from None


def check_contexts(work):
    for component in ("java", "ai-engine", "frontend"):
        root = work / component
        if not root.is_dir():
            raise ContentError("Missing release build context.")
        for path in root.rglob("*"):
            if path.is_symlink():
                raise ContentError("Symlink in exported release build context.")
            if path.is_file():
                member_path(path.relative_to(root).as_posix())


if __name__ == "__main__":
    try:
        check_contexts(Path(sys.argv[1]))
    except ContentError as error:
        sys.exit(f"Release build context blocked: {error}")
