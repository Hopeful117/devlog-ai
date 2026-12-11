"""Digest-addressed local store of official release artifacts.

The store is a cache of bytes that were already verified against their GitHub attestation. It is
not a receipt: nothing here is trusted because it was written. A stored object is reused only when
its SHA-256 equals its name and its own attestation bundle verifies offline, with the same signer,
source and predicate policy the release tool applies online. Anything that fails either check is
refused, and the artifact is acquired again through the bootstrap fetch, which verifies it online.

Layout (a directory, no database, no service):
    <store>/objects/<sha256>            verified bytes, named by their digest
    <store>/attestations/<sha256>.jsonl attestation bundle that verified those bytes

Candidate artifacts built in a validation run are never stored here. They are not official release
evidence and stay in their run directory.
"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import release

STANDALONE = Path(__file__).resolve().parents[1] / "standalone"
sys.path.insert(0, str(STANDALONE))
import verify_manifest  # noqa: E402

DEFAULT_STORE = Path(os.environ.get("DEVLOG_ARTIFACT_STORE",
                                    Path.home() / ".cache" / "devlog-ai" / "official-artifacts"))
BOOTSTRAP = STANDALONE / "bootstrap.sh"


class StoreError(Exception):
    """A stored object cannot be reused; the caller acquires it again through bootstrap."""


def identity_of(manifest: dict) -> dict:
    """The identity the release attestation predicate must equal, taken from the signed manifest."""
    return {"releaseVersion": manifest["releaseVersion"], "source": manifest["source"],
            "workflow": manifest["workflow"]}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _offline_verified(store: Path, identity: dict, name: str, digest: str) -> Path:
    """Integrity by digest, provenance by the stored bundle verified offline. Never falls back online."""
    obj = store / "objects" / digest
    bundle = store / "attestations" / f"{digest}.jsonl"
    if obj.is_symlink() or not obj.is_file() or bundle.is_symlink() or not bundle.is_file():
        raise StoreError(f"stored object or attestation is missing: {name}")
    if _sha256(obj) != digest:
        raise StoreError(f"stored object digest mismatch: {name}")
    try:
        release.verify_attestation(identity, name, digest, obj, bundle=bundle)
    except release.ReleaseError as error:
        raise StoreError(f"stored attestation does not verify offline: {name}") from error
    return obj


def _copy_into(directory: Path, store: Path, name: str, digest: str, *, attested: bool) -> None:
    shutil.copyfile(store / "objects" / digest, directory / name)
    if attested:
        (directory / "attestations").mkdir(exist_ok=True)
        shutil.copyfile(store / "attestations" / f"{digest}.jsonl",
                        directory / "attestations" / f"{digest}.jsonl")


def materialize_offline(manifest_sha256: str, directory: Path, store: Path) -> dict:
    """Populate an empty directory from the store with no network access. Raises StoreError otherwise."""
    manifest_bytes = _read_object(store, manifest_sha256, "release-manifest.json")
    manifest = json.loads(manifest_bytes)
    identity = identity_of(manifest)
    # The manifest's own bundle must bind exactly this identity before anything else is trusted.
    _offline_verified(store, identity, "release-manifest.json", manifest_sha256)
    (directory / "attestations").mkdir(parents=True, exist_ok=True)
    (directory / "release-manifest.json").write_bytes(manifest_bytes)
    shutil.copyfile(store / "attestations" / f"{manifest_sha256}.jsonl",
                    directory / "attestations" / f"{manifest_sha256}.jsonl")
    for name, digest in verify_manifest.required_file_digests(manifest):
        if name.endswith(".sha256"):
            # Not separately attested: its content is the signed jar digest, checked against the jar itself.
            jar_name = name[:-len(".sha256")]
            (directory / name).write_text(f"{digest}  {jar_name}\n")
            continue
        _offline_verified(store, identity, name, digest)
        _copy_into(directory, store, name, digest, attested=True)
    return manifest


def _read_object(store: Path, digest: str, name: str) -> bytes:
    obj = store / "objects" / digest
    if obj.is_symlink() or not obj.is_file():
        raise StoreError(f"stored object is missing: {name}")
    data = obj.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise StoreError(f"stored object digest mismatch: {name}")
    return data


def fetch_into_store(version: str, directory: Path, store: Path) -> None:
    """Acquire online through the bootstrap fetch, which verifies every subject and exports to the store."""
    store.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(["bash", str(BOOTSTRAP), "fetch", version, "--store", str(store)],
                               cwd=directory, capture_output=True, text=True, timeout=900, check=False)
    release.require(completed.returncode == 0,
                    "Official release acquisition failed: " + (completed.stderr.strip()[-400:] or "unknown"))


def materialize(version: str, manifest_sha256: str, directory: Path, store: Path = DEFAULT_STORE) -> str:
    """Make the official release inputs available in directory. Returns 'store' or 'fetched'.

    Offline reuse is attempted first. On any refusal the store is not trusted for that run and the
    release is fetched and verified online; a successful fetch refreshes the store.
    """
    try:
        materialize_offline(manifest_sha256, directory, store)
        return "store"
    except (StoreError, release.ReleaseError, OSError, ValueError, KeyError):
        for entry in directory.iterdir():
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink()
    fetch_into_store(version, directory, store)
    return "fetched"
