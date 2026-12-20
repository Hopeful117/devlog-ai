"""Build an independently versioned operations bundle from source files.

The bundle carries only operational tooling: the five root entry points, the
deployment manager and the release verifier it needs. It never contains or
rebuilds application images, so it can be produced in seconds from the same
source the release pipeline attests. Output is deterministic for identical
inputs: the same bytes, the same manifest digest.

Predecessors are not typed in by hand. Each --legacy-release is an official
release directory whose control set is recomputed from its own verified
deployment package, and each --operations-predecessor is an accepted Operations
manifest digest. The separately pinned bootstrap option is restricted to an
authenticated Development-only predecessor and never extends that registry.
"""

import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tarfile

STANDALONE = Path(__file__).resolve().parents[1] / "standalone"
RELEASE = Path(__file__).resolve().parents[1] / "release"
MCP = Path(__file__).resolve().parents[1] / "devlog_mcp"
sys.path.insert(0, str(STANDALONE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import operations  # noqa: E402
import operations_predecessors  # noqa: E402
import authenticated_bootstrap_predecessors  # noqa: E402

SOURCES = {
    **{name: STANDALONE / name for name in operations.ENTRY_POINTS},
    "deploy.py": STANDALONE / "deploy.py",
    "operations.py": STANDALONE / "operations.py",
    "verify_manifest.py": STANDALONE / "verify_manifest.py",
    "release.py": RELEASE / "release.py",
    "check_content.py": RELEASE / "check_content.py",
    "ghcr.py": RELEASE / "ghcr.py",
    "development_candidate.py": RELEASE / "development_candidate.py",
    "bootstrap.sh": STANDALONE / "bootstrap.sh",
    "schema_contract.py": STANDALONE / "schema_contract.py",
    "installation_identity.py": STANDALONE / "installation_identity.py",
    "fresh_cutover.py": STANDALONE / "fresh_cutover.py",
    "historical_migration.py": STANDALONE / "historical_migration.py",
    "runtime_identity.py": STANDALONE / "runtime_identity.py",
    "lazy_schema_contract.json": STANDALONE / "lazy_schema_contract.json",
    "lazy_schema_variants.json": STANDALONE / "lazy_schema_variants.json",
    "mcp_runtime.py": MCP / "runtime.py",
    "mcp_distribution.py": MCP / "distribution.py",
    "mcp_status.py": MCP / "status.py",
    "mcp_deploy.py": MCP / "deploy.py",
}
REPOSITORY = "Hopeful117/devlog-ai"
SHA = re.compile(r"[0-9a-f]{40}")


SUPPORTED_PREDECESSORS = Path(__file__).with_name("supported-predecessors.json")


def load_supported_predecessors() -> list[dict]:
    """Official releases whose root controls the operations distribution accepts as predecessors."""
    data = json.loads(SUPPORTED_PREDECESSORS.read_text())
    if data.get("schemaVersion") != 1 or type(data.get("predecessors")) is not list:
        raise SystemExit("supported predecessor list is malformed")
    return data["predecessors"]


def build(args) -> dict:
    if sorted(SOURCES) != sorted(operations.FILES):
        raise SystemExit("operations source inventory differs from the supported file set")
    if not SHA.fullmatch(args.source_sha) or not SHA.fullmatch(args.workflow_sha):
        raise SystemExit("source and workflow identities must be full commit SHAs")
    if not operations.OPERATIONS_VERSION.fullmatch(args.version):
        raise SystemExit("operations version must look like ops-N")

    local = getattr(args, "local_candidate", False)
    sources = dict(SOURCES)
    if local:
        sources["operations_candidate.py"] = Path(__file__).with_name("operations_candidate.py")
    files = {}
    contents = {}
    for name, path in sources.items():
        data = path.read_bytes()
        contents[name] = data
        files[name] = hashlib.sha256(data).hexdigest()
    control = operations.control_set_digest({name: files[name] for name in operations.ENTRY_POINTS})

    supported = {item["manifestSha256"]: item["releaseVersion"] for item in load_supported_predecessors()}
    predecessors = []
    for directory in args.legacy_release:
        path = Path(directory).absolute()
        found = operations.release_control_set(path)
        if found is None:
            raise SystemExit(f"legacy predecessor is not a verified official release: {directory}")
        if supported.get(path.name) != found[1]:
            raise SystemExit(f"legacy predecessor is not on the supported list: {found[1]} {path.name}")
        predecessors.append({"kind": "legacy-root-controls", "releaseVersion": found[1],
                             "manifestSha256": path.name, "controlSetSha256": found[0]})
    # Operations predecessors are explicit: each must be listed exactly (ADR-090 D20). No wildcard or arbitrary digest.
    bootstrap_digest = getattr(args, "bootstrap_operations_predecessor", "")
    if bootstrap_digest:
        if local or args.operations_predecessor:
            raise SystemExit("authenticated bootstrap predecessor cannot be mixed with other predecessor modes")
        if args.application_target or not getattr(args, "development_target", []):
            raise SystemExit("authenticated bootstrap predecessor is available only for Development targets")
        try:
            authenticated_bootstrap_predecessors.resolve(bootstrap_digest)
        except authenticated_bootstrap_predecessors.BootstrapPredecessorRefusal as refusal:
            raise SystemExit(str(refusal)) from refusal
        declared = [bootstrap_digest]
    elif local:
        declared = args.operations_predecessor
        if args.legacy_release or len(declared) != 1 or not operations.HEX.fullmatch(declared[0]):
            raise SystemExit("a local candidate requires one exact Operations predecessor digest")
    else:
        try:
            declared = [digest for digest, _ in operations_predecessors.resolve(",".join(args.operations_predecessor))]
        except operations_predecessors.PredecessorRefusal as refusal:
            raise SystemExit(f"operations predecessor refused: {refusal.args[0]}")
    if not bootstrap_digest and len(declared) != len(args.operations_predecessor):
        raise SystemExit("operations predecessor declaration is inconsistent")
    for digest in declared:
        predecessors.append({"kind": "operations", "operationsManifestSha256": digest})
    targets = sorted(set(args.application_target))
    if not all(re.fullmatch(r"[0-9a-f]{64}", value) for value in targets):
        raise SystemExit("application target manifest SHA-256 is malformed")
    development_targets = []
    for value in getattr(args, "development_target", []):
        match = re.fullmatch(r"([0-9a-f]{64}):([0-9a-f]{64})", value)
        if not match:
            raise SystemExit(
                "Development target must be candidate-manifest-sha256:release-manifest-sha256",
            )
        development_targets.append({
            "channel": "DEVELOPMENT",
            "candidateManifestSha256": match.group(1),
            "releaseManifestSha256": match.group(2),
        })
    targets.extend(sorted(
        development_targets,
        key=lambda target: (
            target["candidateManifestSha256"], target["releaseManifestSha256"],
        ),
    ))
    if not targets:
        raise SystemExit("at least one exact Stable or Development application target is required")

    manifest = {
        "schemaVersion": operations.SCHEMA_VERSION,
        "operationsVersion": args.version,
        "source": {
            "repository": operations.LOCAL_CANDIDATE_REPOSITORY if local else REPOSITORY,
            "sha": args.source_sha,
            "workflow": {"path": "local-working-tree" if local else args.workflow_path, "sha": args.workflow_sha},
        },
        "files": files,
        "controlSetSha256": control,
        "predecessors": predecessors,
        "applicationTargets": targets,
    }
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    operations.read_manifest_bytes(manifest_bytes)

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"devlog-operations-{args.version}.tar.gz"
    write_archive(archive, contents, manifest_bytes)
    return {
        "archive": str(archive),
        "archiveSha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "operationsManifestSha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "controlSetSha256": control,
        "files": len(files),
        **({"kind": operations.LOCAL_CANDIDATE_REPOSITORY, "productionAuthorization": False} if local else {}),
    }


def write_archive(archive: Path, contents: dict[str, bytes], manifest_bytes: bytes) -> None:
    """Deterministic tar.gz: sorted members, zero timestamps, root ownership."""
    members = dict(contents)
    members[operations.MANIFEST_NAME] = manifest_bytes
    raw = io.BytesIO()
    with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar:
            for name in sorted(members):
                data = members[name]
                info = tarfile.TarInfo(name)
                info.size = len(data)
                info.mtime = 0
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                info.mode = 0o755 if name.endswith((".sh", ".py")) else 0o644
                tar.addfile(info, io.BytesIO(data))
    archive.write_bytes(raw.getvalue())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--workflow-path", default=".github/workflows/operations-release.yml")
    parser.add_argument("--workflow-sha", required=True)
    parser.add_argument("--local-candidate", action="store_true")
    parser.add_argument("--legacy-release", action="append", default=[])
    parser.add_argument("--operations-predecessor", action="append", default=[])
    parser.add_argument(
        "--bootstrap-operations-predecessor", default="",
        help="one exact pinned authenticated bootstrap predecessor; does not use the legacy predecessor registry",
    )
    parser.add_argument("--application-target", action="append", default=[])
    parser.add_argument(
        "--development-target", action="append", default=[],
        help="exact candidate-manifest-sha256:embedded-release-manifest-sha256 pair",
    )
    result = build(parser.parse_args())
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
