"""Narrow pins for authenticated, non-release Operations bootstrap predecessors.

These entries are not legacy root-control releases and never enter the normal
supported-operations predecessor resolver. Their archive and bundle must still
pass the existing Operations provenance verifier before use.
"""

import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
STANDALONE = HERE.parent / "standalone"
sys.path.insert(0, str(STANDALONE))
import operations  # noqa: E402
import deploy  # noqa: E402

PINS = HERE / "authenticated-bootstrap-predecessors.json"
HEX = re.compile(r"[0-9a-f]{64}")


class BootstrapPredecessorRefusal(ValueError):
    pass


def load(path: Path = PINS) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise BootstrapPredecessorRefusal("authenticated bootstrap predecessor pins are unavailable") from error
    if type(data) is not dict or data.get("schemaVersion") != 1 or type(data.get("predecessors")) is not list:
        raise BootstrapPredecessorRefusal("authenticated bootstrap predecessor pins are malformed")
    seen = set()
    required = {
        "operationsVersion", "manifestSha256", "archiveSha256", "attestationBundleSha256",
        "repository", "sourceSha", "workflowPath", "workflowRunId", "workflowRunAttempt",
    }
    for item in data["predecessors"]:
        if (type(item) is not dict or set(item) != required
                or not operations.OPERATIONS_VERSION.fullmatch(str(item["operationsVersion"]))
                or any(not HEX.fullmatch(str(item[field])) for field in (
                    "manifestSha256", "archiveSha256", "attestationBundleSha256"))
                or item["repository"] != deploy.REPOSITORY
                or item["workflowPath"] != deploy.OPERATIONS_WORKFLOW
                or not re.fullmatch(r"[0-9a-f]{40}", str(item["sourceSha"]))
                or not re.fullmatch(r"[1-9][0-9]{0,19}", str(item["workflowRunId"]))
                or type(item["workflowRunAttempt"]) is not int or item["workflowRunAttempt"] < 1):
            raise BootstrapPredecessorRefusal("authenticated bootstrap predecessor pin is malformed")
        if item["manifestSha256"] in seen:
            raise BootstrapPredecessorRefusal("authenticated bootstrap predecessor pin repeats a manifest")
        seen.add(item["manifestSha256"])
    return data["predecessors"]


def resolve(digest: str, pins: list[dict] | None = None) -> dict:
    if not HEX.fullmatch(digest):
        raise BootstrapPredecessorRefusal("bootstrap predecessor must be a full manifest SHA-256")
    matches = [item for item in (load() if pins is None else pins) if item["manifestSha256"] == digest]
    if len(matches) != 1:
        raise BootstrapPredecessorRefusal("Operations predecessor is not an authenticated bootstrap pin")
    return matches[0]


def verify_directory(directory: Path, digest: str, *, pins: list[dict] | None = None,
                     provenance_verifier=deploy.verify_operations_provenance) -> tuple[dict, Path, Path]:
    """Verify the pinned archive, manifest, and offline bundle; return identity and exact paths."""
    pin = resolve(digest, pins)
    archive = directory / f"devlog-operations-{pin['operationsVersion']}.tar.gz"
    bundle = directory / f"devlog-operations-{pin['operationsVersion']}.sigstore.jsonl"
    if archive.is_symlink() or bundle.is_symlink() or not archive.is_file() or not bundle.is_file():
        raise BootstrapPredecessorRefusal("authenticated bootstrap predecessor archive or bundle is missing")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != pin["archiveSha256"] \
            or hashlib.sha256(bundle.read_bytes()).hexdigest() != pin["attestationBundleSha256"]:
        raise BootstrapPredecessorRefusal("authenticated bootstrap predecessor bytes differ from the pin")
    with tempfile.TemporaryDirectory(prefix="ops-bootstrap-predecessor-") as temporary:
        staged = Path(temporary) / "bundle"
        manifest_bytes = operations.extract_archive(archive, staged)
        manifest = operations.read_manifest_bytes(manifest_bytes)
    if (hashlib.sha256(manifest_bytes).hexdigest() != digest
            or manifest["operationsVersion"] != pin["operationsVersion"]
            or manifest["source"]["repository"] != pin["repository"]
            or manifest["source"]["sha"] != pin["sourceSha"]
            or manifest["source"]["workflow"]["path"] != pin["workflowPath"]
            or manifest["source"]["workflow"]["sha"] != pin["sourceSha"]):
        raise BootstrapPredecessorRefusal("authenticated bootstrap predecessor manifest differs from the pin")
    try:
        provenance_verifier(archive, manifest, bundle)
    except Exception as error:
        raise BootstrapPredecessorRefusal("authenticated bootstrap predecessor provenance was refused") from error
    return pin, archive, bundle


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("digest")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(resolve(args.digest), sort_keys=True))
    except BootstrapPredecessorRefusal as refusal:
        raise SystemExit(str(refusal)) from refusal
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
