"""Early candidate gate: environmental and source-pin prerequisites, before any build.

Every check reuses the operational validator that production uses, so the
release runner is held to the same contract as an installation host:

- recovery.require_update_prerequisites: trusted age and age-keygen, protected
  scratch, docker, tar, a reachable Docker daemon, and Docker Compose v2;
- candidate_upgrade.verify_source: exact official source manifest digest,
  schema support, release identity and full manifest validation;
- deploy.release_images: the source runtime images must be digest-pinned.

Nothing here needs built candidate artifacts. Artifact-dependent checks stay in
candidate_upgrade.py, after the build.
"""

import sys
from pathlib import Path
import subprocess
import tempfile

import candidate_upgrade
import deploy
import release

STANDALONE = Path(__file__).resolve().parents[1] / "standalone"
sys.path.insert(0, str(STANDALONE))
import recovery  # noqa: E402


def check(version: str, expected_sha: str) -> str:
    age = recovery.require_update_prerequisites()
    recovery.age_keygen_binary(age)
    repository = Path(__file__).resolve().parents[2]
    for name in candidate_upgrade.MANAGER_FILES:
        release.require((repository / name).is_file(),
                        f"Required tooling file is missing from the checkout: {name}")
    with tempfile.TemporaryDirectory(prefix="devlog-candidate-prereq-") as work:
        source, _ = candidate_upgrade.verify_source(Path(work), version, expected_sha)
    unpinned = sorted(service for service, image in deploy.release_images(source).items()
                      if "@sha256:" not in image)
    release.require(not unpinned,
                    "Compatibility source images are not digest-pinned: " + ", ".join(unpinned))
    compose = subprocess.run(["docker", "compose", "version", "--short"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, timeout=30, check=False).stdout.decode().strip()
    return (f"Candidate prerequisites satisfied: age={age}, compose={compose}, "
            f"source={version} manifest={expected_sha[:12]}")


def main(argv: list[str]) -> int:
    release.require(len(argv) == 2, "Usage: candidate_prerequisites.py SOURCE_VERSION SOURCE_MANIFEST_SHA256")
    print(check(argv[0], argv[1]))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (recovery.RecoveryError, deploy.DeploymentBlocked, release.ReleaseError) as error:
        sys.exit(f"Candidate prerequisites blocked: {error}")
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        sys.exit(f"Candidate prerequisites blocked: unavailable prerequisite ({type(error).__name__}).")
