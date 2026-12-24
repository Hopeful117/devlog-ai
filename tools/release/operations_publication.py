"""Publication of an attested operations release as GitHub Release assets (ADR-090 D18).

A permanent version is published under its own tag, `ops-N`. With `--development`, a Development version is
published as a prerelease under `ops-dev-N`: a durable copy for building its successor, which the public
acquisition path (`bootstrap.sh fetch-operations`, `ops-N` only) can never resolve. The assets are the same.

Publication is a small state machine with one commit point, the final draft-to-published transition:

  absent      -> create a draft release at the exact source commit (no tag is created yet)
  draft       -> upload only the assets that are missing; verify every asset by download and digest
  published   -> verify that the asset set and every digest match; change nothing
  any other   -> conflicting tag, target, asset or digest: refuse

Published assets are never replaced or deleted. An interrupted run leaves a draft that the next run
resumes; a finished run is a no-op. Every refusal is a PublicationConflict, which exits non-zero.

Usage:
  python3 tools/release/operations_publication.py publish --version ops-1 --repo OWNER/REPO \
      --source-sha SHA --archive FILE --bundle FILE --record FILE [--development]
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

VERSION = re.compile(r"ops-[1-9][0-9]{0,5}")
DEVELOPMENT_PREFIX = "ops-dev-"
SHA = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")


class PublicationConflict(RuntimeError):
    """A refusal. The message names the conflicting fact and never contains secrets."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def asset_names(version: str) -> tuple[str, str, str]:
    return (f"devlog-operations-{version}.tar.gz",
            f"devlog-operations-{version}.sigstore.jsonl",
            "operations-release.json")


def development_tag(version: str) -> str:
    """The tag of a Development version. It never matches VERSION, so no permanent reader accepts it."""
    if not VERSION.fullmatch(version):
        raise PublicationConflict("operations version must look like ops-N")
    return DEVELOPMENT_PREFIX + version.removeprefix("ops-")


def validate_inputs(version: str, source_sha: str, archive: Path, bundle: Path, record: Path) -> dict:
    """Refuse malformed or inconsistent release inputs before any remote state is read."""
    if not VERSION.fullmatch(version):
        raise PublicationConflict("operations version must look like ops-N")
    if not SHA.fullmatch(source_sha):
        raise PublicationConflict("source must be a full commit SHA")
    for path in (archive, bundle, record):
        if path.is_symlink() or not path.is_file():
            raise PublicationConflict(f"release input is missing or unsafe: {path.name}")
    try:
        document = json.loads(record.read_bytes())
    except ValueError as error:
        raise PublicationConflict("operations release record is not valid JSON") from error
    if type(document) is not dict:
        raise PublicationConflict("operations release record must be an object")
    if document.get("operationsVersion") != version:
        raise PublicationConflict("release record names a different operations version")
    if document.get("archiveSha256") != sha256_file(archive):
        raise PublicationConflict("release record does not match the archive bytes")
    for key in ("operationsManifestSha256", "controlSetSha256"):
        if type(document.get(key)) is not str or not HEX64.fullmatch(document[key]):
            raise PublicationConflict(f"release record field {key} is not a SHA-256 digest")
    source = document.get("source")
    if type(source) is not dict or source.get("sha") != source_sha:
        raise PublicationConflict("release record names a different source commit")
    lines = [line for line in bundle.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        raise PublicationConflict("attestation bundle is empty")
    for line in lines:
        try:
            if type(json.loads(line)) is not dict:
                raise ValueError
        except ValueError as error:
            raise PublicationConflict("attestation bundle is not JSON lines") from error
    return {name: sha256_file(path) for name, path in zip(
        asset_names(version), (archive, bundle, record))}


class GhHost:
    """The GitHub operations publication needs, through the gh CLI (or any object with the same methods)."""

    def __init__(self, repo: str, gh: str = "gh") -> None:
        self.repo = repo
        self.gh = gh

    def _run(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run([self.gh, *args], capture_output=True, text=True, check=check, timeout=900)

    def tag_commit(self, tag: str) -> str | None:
        completed = self._run("api", f"repos/{self.repo}/git/ref/tags/{tag}", check=False)
        if completed.returncode:
            if "Not Found" in completed.stderr or "404" in completed.stderr:
                return None
            raise PublicationConflict("tag lookup failed; retry the publication")
        document = json.loads(completed.stdout)
        if document["object"]["type"] != "commit":
            raise PublicationConflict("existing tag is not a lightweight commit tag")
        return document["object"]["sha"]

    def release(self, tag: str) -> dict | None:
        # A direct read by tag. The release list is paginated and can lag a just-created draft.
        completed = self._run("release", "view", tag, "--repo", self.repo,
                              "--json", "tagName,isDraft,isPrerelease,targetCommitish,assets", check=False)
        if completed.returncode:
            if "release not found" in completed.stderr.lower():
                return None
            raise PublicationConflict("release lookup failed; retry the publication")
        document = json.loads(completed.stdout)
        if document.get("tagName") != tag:
            raise PublicationConflict("release lookup returned a different tag")
        return {
            "draft": bool(document.get("isDraft")),
            "prerelease": bool(document.get("isPrerelease")),
            "target": document.get("targetCommitish"),
            "assets": {asset["name"]: asset for asset in document.get("assets", [])},
        }

    def create_draft(self, tag: str, source_sha: str) -> None:
        if tag.startswith(DEVELOPMENT_PREFIX):
            kind = ["--prerelease", "--title", f"Operations ops-{tag.removeprefix(DEVELOPMENT_PREFIX)} (Development)",
                    "--notes", "Attested Development operations archive, kept so that its successor can be built. "
                               "Not a permanent release."]
        else:
            kind = ["--title", f"Operations {tag}",
                    "--notes", "Attested operations archive. Installation verifies it before use."]
        self._run("release", "create", tag, "--repo", self.repo, "--draft", "--latest=false",
                  "--target", source_sha, *kind)

    def upload(self, tag: str, path: Path) -> None:
        self._run("release", "upload", tag, str(path), "--repo", self.repo)

    def download(self, tag: str, name: str, directory: Path) -> Path:
        self._run("release", "download", tag, "--repo", self.repo, "--pattern", name,
                  "--dir", str(directory))
        return directory / name

    def publish(self, tag: str) -> None:
        self._run("release", "edit", tag, "--repo", self.repo, "--draft=false", "--latest=false")


READBACK_ATTEMPTS = 6


def publish(version: str, source_sha: str, archive: Path, bundle: Path, record: Path,
            host, pause=None, *, development: bool = False) -> str:
    """Publish the release, or resume or confirm it. Returns created, resumed or unchanged."""
    expected = validate_inputs(version, source_sha, archive, bundle, record)
    paths = dict(zip(asset_names(version), (archive, bundle, record)))
    tag = development_tag(version) if development else version
    tag_sha = host.tag_commit(tag)
    if tag_sha is not None and tag_sha != source_sha:
        raise PublicationConflict("tag already points at a different commit")

    current = host.release(tag)
    if development and current is not None and not current["prerelease"]:
        raise PublicationConflict("a Development release must be marked as a prerelease")
    if current is not None and not current["draft"] and tag_sha is None:
        raise PublicationConflict("a published release exists without its tag")
    if current is not None and current["target"] not in (None, source_sha) and tag_sha is None:
        raise PublicationConflict("draft release targets a different commit")

    if current is None:
        host.create_draft(tag, source_sha)
        outcome = "created"
        current = None
        for attempt in range(READBACK_ATTEMPTS):
            current = host.release(tag)
            if current is not None:
                break
            if pause is not None:
                pause(attempt)
        if current is None:
            raise PublicationConflict("draft release could not be read back after creation")
    else:
        outcome = "unchanged" if not current["draft"] else "resumed"

    if not current["draft"]:
        assets = current["assets"]
        if set(assets) != set(expected):
            raise PublicationConflict("published release does not have exactly the expected assets")
        with tempfile.TemporaryDirectory(prefix="ops-publication-") as work:
            for name in expected:
                fetched = host.download(tag, name, Path(work))
                if sha256_file(fetched) != expected[name]:
                    raise PublicationConflict(f"published asset digest differs: {name}")
                fetched.unlink()
        return "unchanged"

    assets = current["assets"]
    with tempfile.TemporaryDirectory(prefix="ops-publication-") as work:
        work_path = Path(work)
        for name in expected:
            if name in assets:
                fetched = host.download(tag, name, work_path)
                if sha256_file(fetched) != expected[name]:
                    raise PublicationConflict(f"draft asset digest differs: {name}")
                fetched.unlink()
                continue
            staged = work_path / name
            shutil.copyfile(paths[name], staged)
            host.upload(tag, staged)
            staged.unlink()
        extra = set(assets) - set(expected)
        if extra:
            raise PublicationConflict("draft release contains assets this release does not own")
        for name in expected:
            fetched = host.download(tag, name, work_path)
            if sha256_file(fetched) != expected[name]:
                raise PublicationConflict(f"uploaded asset digest differs: {name}")
            fetched.unlink()
    host.publish(tag)
    return outcome


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("publish")
    run.add_argument("--version", required=True)
    run.add_argument("--repo", required=True)
    run.add_argument("--source-sha", required=True)
    run.add_argument("--archive", required=True, type=Path)
    run.add_argument("--bundle", required=True, type=Path)
    run.add_argument("--record", required=True, type=Path)
    run.add_argument("--development", action="store_true",
                     help="publish a Development version as the prerelease ops-dev-N")
    args = parser.parse_args(argv)
    try:
        outcome = publish(args.version, args.source_sha, args.archive.absolute(),
                          args.bundle.absolute(), args.record.absolute(), GhHost(args.repo),
                          development=args.development)
    except PublicationConflict as error:
        print(f"Operations publication refused: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"version": args.version, "outcome": outcome}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
