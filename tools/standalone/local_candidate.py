"""Local candidate execution boundary for disposable rehearsal only.

The migration implementation is executed from the working tree; the target's
official artifacts (compose inputs, images, installed maintenance guard) still
come from the selected release. The boundary is explicit on both sides:

- this entry point selects a LOCAL_CANDIDATE tooling identity, and refuses any
  target that is not marked by `mark-target` (an operator-created, one-time
  marker bound to an empty, never-started target from the official bundle);
- the production entry point refuses marked targets and keeps the official
  release gate as its only tooling identity.

Candidate evidence is labelled non-production and carries no production
authorization. Cutover commands (authorize-cutover, release-target,
reconcile-operation) run here only against a marked disposable target, so the
full recovery-safe to operational transition can be rehearsed; their evidence is
non-production like every other candidate result.
"""

import argparse
import hashlib
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import historical_migration as migration

HERE = Path(__file__).resolve().parent
REHEARSAL_SOURCE_PREFIX = "devlog-rehearsal-"
# Commands that change the target topology need an explicit marked --target.
TARGET_BOUND_COMMANDS = {"authorize-cutover", "release-target", "reconcile-operation"}
CANDIDATE_GUARD = "maintenance_candidate.py"
CANDIDATE_COMPOSE = "compose-candidate.sh"
OFFICIAL_COMPOSE_GUARD_CALL = '"$root/maintenance.py"'
CANDIDATE_COMPOSE_GUARD_CALL = '"$root/maintenance_candidate.py"'
GUARD_FILES = {
    "tools/standalone/maintenance.py": "maintenance.py",
    "tools/standalone/verify_manifest.py": "verify_manifest.py",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _disposable_path(root: Path) -> bool:
    return any(part.startswith("rehearsal-") for part in root.resolve().parts)


def candidate_compose_text(official_compose: str) -> str:
    """The official compose.sh with every guard call routed to the candidate guard."""
    if official_compose.count(OFFICIAL_COMPOSE_GUARD_CALL) < 4:
        raise migration.MigrationBlocked("official compose entry has an unexpected guard layout")
    return official_compose.replace(OFFICIAL_COMPOSE_GUARD_CALL, CANDIDATE_COMPOSE_GUARD_CALL)


def install_candidate_files(root: Path, executing_dir: Path = HERE) -> dict:
    """Make the target's candidate guard files match the working tree (copy-if-different)."""
    root = root.resolve(strict=True)
    guard_source = (executing_dir / CANDIDATE_GUARD).read_bytes()
    compose_source = candidate_compose_text((root / "compose.sh").read_text(encoding="utf-8")).encode()
    for name, content, mode in (
            (CANDIDATE_GUARD, guard_source, 0o600),
            (CANDIDATE_COMPOSE, compose_source, 0o700)):
        target = root / name
        if target.is_symlink():
            raise migration.MigrationBlocked(f"candidate file {name} is a symlink")
        if not target.exists() or target.read_bytes() != content:
            target.write_bytes(content)
        target.chmod(mode)
    return {
        CANDIDATE_GUARD: hashlib.sha256(guard_source).hexdigest(),
        CANDIDATE_COMPOSE: hashlib.sha256(compose_source).hexdigest(),
    }


def mark_target(target: Path, manifest_sha256: str) -> dict:
    """Bind a never-started, empty target from the official bundle to this boundary."""
    root = target.resolve(strict=True)
    marker = root / migration.LOCAL_CANDIDATE_MARKER
    if not _disposable_path(root):
        raise migration.MigrationBlocked("local candidate targets must live under a rehearsal directory")
    if marker.exists() or marker.is_symlink():
        raise migration.MigrationBlocked("target is already marked as a local candidate")
    if (root / ".historical-migration.json").exists():
        raise migration.MigrationBlocked("target already has a migration journal")
    preparation = json.loads((root / ".target-preparation.json").read_text(encoding="utf-8"))
    if (preparation.get("state") != "EMPTY_STORAGE_PREPARED"
            or preparation.get("manifestSha256") != manifest_sha256
            or preparation.get("applicationServicesStarted") is not False
            or preparation.get("flywayExecuted") is not False):
        raise migration.MigrationBlocked("only an empty, never-started prepared target can be marked")
    installation_id = (root / ".project").read_text(encoding="ascii").strip()
    record = {
        "schemaVersion": 1,
        "kind": "LOCAL_CANDIDATE_TARGET",
        "nonProduction": True,
        "productionAuthorization": False,
        "nonce": str(uuid.uuid4()),
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "installationId": installation_id,
        "releaseManifestSha256": manifest_sha256,
        "targetRoot": str(root),
    }
    marker.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
    marker.chmod(0o600)
    install_candidate_files(root)
    return record


def candidate_identity(root: Path, manifest_sha256: str, executing_dir: Path = HERE) -> dict:
    """Identity for a marked target: local code digests plus official guard digests."""
    root = root.resolve(strict=True)
    marker = root / migration.LOCAL_CANDIDATE_MARKER
    if marker.is_symlink() or not marker.is_file():
        raise migration.MigrationBlocked("target is not marked as a local candidate")
    marker_bytes = marker.read_bytes()
    record = json.loads(marker_bytes)
    if (set(record) != {"schemaVersion", "kind", "nonProduction", "productionAuthorization",
                        "nonce", "createdAt", "installationId", "releaseManifestSha256", "targetRoot"}
            or record["kind"] != "LOCAL_CANDIDATE_TARGET"
            or record["nonProduction"] is not True
            or record["productionAuthorization"] is not False
            or record["targetRoot"] != str(root)
            or record["releaseManifestSha256"] != manifest_sha256
            or record["installationId"] != (root / ".project").read_text(encoding="ascii").strip()):
        raise migration.MigrationBlocked("local candidate marker does not match this target")
    expected = migration.verified_release_provenance(root, manifest_sha256)["expected"]
    guard = {}
    for path, name in GUARD_FILES.items():
        if _sha256(root / name) != expected[path]:
            raise migration.MigrationBlocked(f"official guard {name} differs from the verified release")
        guard[name] = expected[path]
    guard_files = install_candidate_files(root, executing_dir)
    executing = {
        path: _sha256(executing_dir / name)
        for path, name in migration._EXECUTING_TOOLING.items()
    }
    executing["tools/standalone/" + CANDIDATE_GUARD] = _sha256(executing_dir / CANDIDATE_GUARD)
    identity = {
        "schemaVersion": 1,
        "kind": "LOCAL_CANDIDATE",
        "nonProduction": True,
        "productionAuthorization": False,
        "reconciled": True,
        "selectedReleaseManifestSha256": manifest_sha256,
        "markerSha256": hashlib.sha256(marker_bytes).hexdigest(),
        "installationId": record["installationId"],
        "executingSha256": executing,
        "officialGuardSha256": guard,
        "candidateGuardSha256": guard_files,
    }
    identity["toolingSha256"] = hashlib.sha256(migration.canonical_bytes(identity)).hexdigest()
    return identity


def _require_rehearsal_source(argv: list[str]) -> None:
    if "--descriptor" not in argv:
        return
    descriptor = Path(argv[argv.index("--descriptor") + 1])
    project = json.loads(descriptor.read_text(encoding="utf-8")).get("project", "")
    if not isinstance(project, str) or not project.startswith(REHEARSAL_SOURCE_PREFIX):
        raise SystemExit("local candidate sources must be independently identified rehearsal projects")


def _require_marked_target(argv: list[str]) -> None:
    if "--target" not in argv:
        return
    target = Path(argv[argv.index("--target") + 1]).resolve()
    if (target / migration.LOCAL_CANDIDATE_MARKER).is_symlink() or not (
            target / migration.LOCAL_CANDIDATE_MARKER).is_file():
        raise SystemExit("local candidate entry point refuses targets that are not marked")


def main(argv: list[str]) -> int:
    if not argv:
        raise SystemExit("usage: local_candidate.py mark-target|<historical_migration command> ...")
    if argv[0] in TARGET_BOUND_COMMANDS and "--target" not in argv:
        raise SystemExit(f"{argv[0]} is available to the local candidate boundary only with a marked --target")
    if argv[0] == "mark-target":
        parser = argparse.ArgumentParser(prog="local_candidate.py mark-target")
        parser.add_argument("--target", required=True, type=Path)
        parser.add_argument("--target-manifest-sha256", required=True)
        args = parser.parse_args(argv[1:])
        print(json.dumps(mark_target(args.target, args.target_manifest_sha256), sort_keys=True))
        return 0
    _require_rehearsal_source(argv)
    _require_marked_target(argv)
    if "--target" in argv:
        install_candidate_files(Path(argv[argv.index("--target") + 1]))
    migration.TOOLING_IDENTITY_PROVIDER = candidate_identity
    sys.argv = ["historical_migration.py", *argv]
    migration.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
