"""Disposable rehearsal of the production update path against the observed installation state.

The installation under test is the observed one: the active source release (rc.19) with the
root entry points an official predecessor (rc.20) left behind. The operations bundle is built
from this working tree, installed by its own manager, and the installed manager then runs the
real preflight and update to the already published target release. Every artifact is an
official release fetched and verified by digest. Nothing touches a production installation.

Usage: python3 tools/operations/rehearse_update.py [--keep-work]
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

RELEASE = Path(__file__).resolve().parents[1] / "release"
sys.path.insert(0, str(RELEASE))
import candidate_upgrade as candidate  # noqa: E402
import release  # noqa: E402

SOURCE = ("v0.4.0-rc.19", "61ebfb51547370718e75cf1415a6be70cfd6360dc9a89774c2691f9ba19bc881")
PREDECESSOR = ("v0.4.0-rc.20", "1526ce3f0713422bbb10fbb9e953a38cc5b3e493d9648460b7786fcdbfe20998")
TARGET = ("v0.4.0-rc.22", "334d4724cbd533d6bc27c1b2c480a67d4cf320b7b218d7c6ad1b7529b6c4f4eb")


def git_head() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()


def pull(manifests) -> None:
    images = set()
    for manifest in manifests:
        images |= set(candidate.deploy.release_images(manifest).values())
    for image in sorted(images):
        candidate.docker(["pull", "--platform", release.PLATFORM, image],
                         stage="Rehearsal immutable image pull failed.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keep-work", action="store_true", help="keep the disposable directory for inspection")
    args = parser.parse_args()
    head = git_head()
    timings = {}
    started = time.monotonic()
    directory = Path(tempfile.mkdtemp(prefix="devlog-rehearsal-"))
    try:
        phase = time.monotonic()
        dirs = {name: directory / name for name in ("source", "predecessor", "target", "work")}
        for path in dirs.values():
            path.mkdir()
        source, source_raw = candidate.verify_source(dirs["source"], *SOURCE)
        predecessor = candidate.verify_predecessor(dirs["predecessor"], *PREDECESSOR)
        target, _ = candidate.verify_source(dirs["target"], *TARGET)
        timings["officialFetch"] = round(time.monotonic() - phase, 1)

        phase = time.monotonic()
        pull([source, target])
        timings["imagePull"] = round(time.monotonic() - phase, 1)

        identity = dirs["work"] / "identity"
        candidate.deploy.run_command(["age-keygen", "-o", str(identity)], cwd=dirs["work"])
        phase = time.monotonic()
        result = candidate.isolated_transition(
            dirs["work"], dirs["source"], source, source_raw, dirs["target"], target, identity,
            None, None, predecessor, trial=False, source_sha=head, workflow_sha=head,
        )
        timings["transitionAndUpdate"] = round(time.monotonic() - phase, 1)
        timings["total"] = round(time.monotonic() - started, 1)
        print(json.dumps({"result": result["result"], "operationsManifestSha256": result["operationsManifestSha256"],
                          "acquisitions": candidate.ACQUISITIONS,
                          "installedRelease": result["installedRelease"]["releaseVersion"]
                          if isinstance(result.get("installedRelease"), dict) else None,
                          "timingsSeconds": timings}, sort_keys=True))
    finally:
        if args.keep_work:
            print(f"kept: {directory}", file=sys.stderr)
        else:
            subprocess.run(["rm", "-rf", str(directory)], check=False)


if __name__ == "__main__":
    main()
