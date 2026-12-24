"""Acquire one pinned Development Operations predecessor from its durable prerelease (ADR-090 D18).

The prerelease `ops-dev-N` is only a place to download from. Nothing in it is trusted: the archive and its
attestation bundle must match the digests pinned in authenticated-bootstrap-predecessors.json, and the bundle must
pass the genuine provenance verification, before the directory is handed to the build.

Usage: python3 tools/operations/fetch_bootstrap_predecessor.py <manifest-sha256> <new-directory>
Prints the verified directory.
"""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "release"))
import authenticated_bootstrap_predecessors as bootstrap  # noqa: E402
import operations_publication as publication  # noqa: E402


def fetch(digest: str, directory: Path, *, host=None, verify=bootstrap.verify_directory) -> Path:
    """Download the two pinned files into a new directory and verify them, or leave nothing behind."""
    pin = bootstrap.resolve(digest)
    version = pin["operationsVersion"]
    tag = publication.development_tag(version)
    host = host or publication.GhHost(pin["repository"])
    if directory.exists() or directory.is_symlink():
        raise bootstrap.BootstrapPredecessorRefusal("destination already exists; choose a new directory")
    directory.mkdir(mode=0o700, parents=True)
    try:
        for name in publication.asset_names(version)[:2]:  # the pin replaces the release record
            try:
                host.download(tag, name, directory)
            except (subprocess.SubprocessError, OSError) as error:
                raise bootstrap.BootstrapPredecessorRefusal(
                    f"{version} cannot be downloaded from its Development prerelease {tag}: {name}") from error
        verify(directory, digest)
    except BaseException:
        shutil.rmtree(directory, ignore_errors=True)
        raise
    return directory


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("digest")
    parser.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    try:
        print(fetch(args.digest, args.directory))
    except bootstrap.BootstrapPredecessorRefusal as refusal:
        print(f"Bootstrap predecessor refused: {refusal}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
