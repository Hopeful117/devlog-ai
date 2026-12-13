"""Verify the permanent Compose identity of a released fresh-cluster installation."""

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess


PROJECT_FILE = ".compose-project"
RECEIPT_FILE = ".fresh-cutover-target.json"
VOLUMES = ("postgres-data", "keycloak-data", "ai-data", "core-workspaces")
HEX = re.compile(r"[0-9a-f]{64}")
PROJECT = re.compile(r"dlrestore-[0-9a-f]{16}")
INSTALLATION = re.compile(r"devlog-[0-9a-f]{16}")
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


class RuntimeIdentityError(RuntimeError):
    pass


def has_binding(root: Path) -> bool:
    return any(os.path.lexists(root / name) for name in (PROJECT_FILE, RECEIPT_FILE))


def private_text(path: Path) -> str:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 8192):
                raise RuntimeIdentityError("Compose runtime binding is unsafe")
            return stream.read(8193).decode("utf-8")
    except (OSError, UnicodeError) as error:
        raise RuntimeIdentityError("Compose runtime binding is missing or unreadable") from error


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise RuntimeIdentityError("Compose runtime binding contains duplicate fields")
        result[key] = value
    return result


def read_binding(root: Path) -> dict | None:
    """Return a strictly validated pending or released binding, without reading the source."""
    if not has_binding(root):
        return None
    try:
        record = json.loads(private_text(root / RECEIPT_FILE), object_pairs_hook=unique_fields)
        project = private_text(root / PROJECT_FILE).strip()
        if (type(record) is not dict or not PROJECT.fullmatch(project)
                or record["project"] != project or not UUID.fullmatch(record["operationId"])):
            raise ValueError
        if set(record) == {"source", "operationId", "project"}:
            if not Path(record["source"]).is_absolute():
                raise ValueError
            return record
        if (set(record) != {"version", "operationId", "installationId", "project",
                            "destinationSha256", "releaseManifestSha256", "volumeIdentities"}
                or type(record["version"]) is not int or record["version"] != 1
                or not INSTALLATION.fullmatch(record["installationId"])
                or record["destinationSha256"] != destination_digest(root)
                or not HEX.fullmatch(record["releaseManifestSha256"])
                or type(record["volumeIdentities"]) is not dict
                or set(record["volumeIdentities"]) != set(VOLUMES)
                or not all(HEX.fullmatch(value) for value in record["volumeIdentities"].values())):
            raise ValueError
        return record
    except (ValueError, KeyError, TypeError) as error:
        raise RuntimeIdentityError("Compose runtime binding is malformed or names a different destination") from error


def destination_digest(root: Path) -> str:
    return hashlib.sha256(os.fsencode(root.resolve())).hexdigest()


def volume_inventory(project: str) -> dict[str, str]:
    """Observe the identity and ownership of each named volume; never create one."""
    names = [f"{project}_{logical}" for logical in VOLUMES]
    try:
        completed = subprocess.run(
            ["docker", "volume", "inspect", *names], stdin=subprocess.DEVNULL,
            capture_output=True, timeout=30, check=False,
        )
        if completed.returncode:
            raise ValueError
        rows = json.loads(completed.stdout)
        by_name = {row["Name"]: row for row in rows}
        if len(rows) != len(names) or set(by_name) != set(names):
            raise ValueError
        inventory = {}
        for logical, name in zip(VOLUMES, names):
            row = by_name[name]
            labels = row["Labels"]
            if (labels["com.docker.compose.project"] != project or labels["com.docker.compose.volume"] != logical
                    or row["Driver"] != "local" or not row["CreatedAt"] or not row["Mountpoint"]):
                raise ValueError
            inventory[logical] = hashlib.sha256(
                f"{name}|{row['CreatedAt']}|{row['Mountpoint']}".encode()).hexdigest()
        return inventory
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as error:
        raise RuntimeIdentityError("Compose volumes are missing, ambiguous or owned by a different project") from error


def released_binding(root: Path, installation: str, *, verify_volumes=False) -> dict | None:
    record = read_binding(root)
    if record is None:
        return None
    if record.get("installationId") != installation:
        raise RuntimeIdentityError("Compose runtime is uncompleted or belongs to a different installation")
    if verify_volumes and volume_inventory(record["project"]) != record["volumeIdentities"]:
        raise RuntimeIdentityError("Compose volumes differ from the released installation")
    return record
