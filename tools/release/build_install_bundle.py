"""Build the deterministic standalone install bundle from reviewed resources."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile
import tempfile


FILES = (
    "README.md",
    "bootstrap.sh",
    "backup.sh",
    "recover.sh",
    "compose.yaml",
    "compose.sh",
    "config.example",
    "diagnose.sh",
    "infrastructure.json",
    "keycloak-secrets.sh",
    "keycloak/devlog-realm.json",
    "postgres-init.sh",
    "verify_manifest.py",
    "recovery.py",
    "maintenance.py",
)


def build(resources, output, version, source_sha, source_epoch):
    resources = Path(resources)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        for name in FILES:
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((resources / name).read_bytes())
            target.chmod(0o755 if name in {
                "backup.sh", "bootstrap.sh", "compose.sh", "diagnose.sh", "recover.sh",
                "postgres-init.sh",
            } else 0o644)

        # The serialized contract orders normalized relative POSIX path strings,
        # not host-specific Path objects.
        files = []
        for name in sorted(PurePosixPath(item).as_posix() for item in FILES):
            files.append({
                "path": name,
                "sha256": hashlib.sha256((root / name).read_bytes()).hexdigest(),
            })
        raw = (json.dumps(
            {"schemaVersion": 1, "files": files}, indent=2, sort_keys=True,
        ) + "\n").encode()
        (root / "bundle-inventory.json").write_bytes(raw)

        asset = f"devlog-install-{version}-linux-amd64.tar.gz"
        tar_path = output / "bundle.tar"
        with tarfile.open(tar_path, "w") as archive:
            for name in sorted([*FILES, "bundle-inventory.json"]):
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
        metadata = {
            "bundle": {
                "asset": asset,
                "sha256": digest,
                "sourceSha": source_sha,
                "platform": "linux/amd64",
                "compatibilityScope": "fresh-install-linux-amd64-v1",
                "inventorySha256": hashlib.sha256(raw).hexdigest(),
            },
            "infrastructure": json.loads((resources / "infrastructure.json").read_text()),
        }
        (output / "bundle.json").write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("resources")
    parser.add_argument("output")
    parser.add_argument("version")
    parser.add_argument("source_sha")
    parser.add_argument("source_epoch", type=int)
    args = parser.parse_args()
    build(args.resources, args.output, args.version, args.source_sha, args.source_epoch)


if __name__ == "__main__":
    main()
