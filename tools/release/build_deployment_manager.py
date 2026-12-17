"""Build a deterministic, self-contained deployment-manager source package."""

import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile
import tempfile


FILES = (
    "tools/release/check_content.py",
    "tools/release/development_candidate.py",
    "tools/release/ghcr.py",
    "tools/release/release.py",
    "tools/standalone/backup.sh",
    "tools/standalone/compose.sh",
    "tools/standalone/compose.yaml",
    "tools/standalone/deploy.py",
    "tools/standalone/deploy.sh",
    "tools/standalone/fresh_cutover.py",
    "tools/standalone/historical_migration.py",
    "tools/standalone/installation_identity.py",
    "tools/standalone/maintenance.py",
    "tools/standalone/operations.py",
    "tools/standalone/recover.sh",
    "tools/standalone/recovery.py",
    "tools/standalone/runtime_identity.py",
    "tools/standalone/verify_manifest.py",
)


def build(source_repository, tooling_repository, output, version, source_epoch):
    source_repository = Path(source_repository)
    tooling_repository = Path(tooling_repository)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        inventory = []
        for name in FILES:
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            source = tooling_repository if name.startswith("tools/release/") else source_repository
            target.write_bytes((source / name).read_bytes())
            mode = 0o755 if name.endswith((".sh", ".py")) and name.endswith((
                 "backup.sh", "compose.sh", "deploy.sh", "recover.sh"
            )) else 0o644
            target.chmod(mode)
            inventory.append({
                "path": PurePosixPath(name).as_posix(),
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            })
        raw_inventory = (json.dumps(
            {"schemaVersion": 1, "files": inventory}, indent=2, sort_keys=True,
        ) + "\n").encode()
        (root / "manager-inventory.json").write_bytes(raw_inventory)
        asset = f"devlog-deploy-{version}.tar.gz"
        tar_path = output / "manager.tar"
        with tarfile.open(tar_path, "w") as archive:
            for name in sorted([*FILES, "manager-inventory.json"]):
                path = root / name
                info = archive.gettarinfo(str(path), name)
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                info.mtime = source_epoch
                with path.open("rb") as stream:
                    archive.addfile(info, stream)
        with (output / asset).open("wb") as target, tar_path.open("rb") as source:
            with gzip.GzipFile(fileobj=target, mode="wb", mtime=0) as compressed:
                while chunk := source.read(1024 * 1024):
                    compressed.write(chunk)
        tar_path.unlink()
        digest = hashlib.sha256((output / asset).read_bytes()).hexdigest()
        (output / "deployment-manager.json").write_text(json.dumps(
            {"asset": asset, "sha256": digest}, indent=2, sort_keys=True,
        ) + "\n")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("source_repository")
    parser.add_argument("tooling_repository")
    parser.add_argument("output")
    parser.add_argument("version")
    parser.add_argument("source_epoch", type=int)
    args = parser.parse_args()
    build(args.source_repository, args.tooling_repository, args.output, args.version, args.source_epoch)
