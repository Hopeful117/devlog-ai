"""Rehearse the continuity check of the Claude launcher, on a copy of a real installation's Operations history.

The launcher refuses to start unless the selected manager verifies every Operations transition back to the original
activation. Neither the prepublication gate nor the succession check has that history: their installations are new.
Run this before publishing an Operations version, then again with its published bundle before installing it.

It copies the evidence of the installation into a private temporary directory, records the archive there as the next
installed version, and lets the archive's own manager verify the whole chain. The installation is only read; no secret,
setting or data is copied, and no service is contacted except GitHub's verification of the retained attestations.

Without --bundle the archive is not signed yet, so the provenance of that one archive is skipped, never another's.
The runtime observations that the launcher makes after this check are not rehearsed.

Usage:
  python3 -I -B tools/operations/continuity_check.py --installation ROOT --archive ARCHIVE [--bundle FILE] --summary FILE
"""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "standalone"), str(HERE.parent / "release")]
import deploy  # noqa: E402
import operations  # noqa: E402

RECEIPT = ".source-update-receipt.json"
UNSIGNED = b'{"unsigned":"continuity check"}\n'

# Runs in its own interpreter, with the modules of the tested archive only.
VERIFY = r'''
import hashlib, json, sys
from pathlib import Path
root, digest, unsigned = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
sys.path.insert(0, str(root / "operations" / digest))
import deploy
verify = deploy.verify_operations_provenance

def provenance(archive, manifest, bundle=None):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != unsigned:
        verify(archive, manifest, bundle)

deploy.verify_operations_provenance = provenance
try:
    chain = deploy.verify_operations_successor_continuity(root, deploy.historical_v109_activation(root))
except deploy.DeploymentBlocked as error:
    sys.exit(str(error))
print(json.dumps([item["successorManifestSha256"] for item in chain]))
'''


def fail(message: str) -> None:
    raise SystemExit(f"Continuity check refused: {message}")


def copy_history(source: Path, target: Path) -> None:
    """Copy only what the continuity check reads."""
    distribution = json.loads((source / RECEIPT).read_bytes())["target"]
    names = [".project", operations.SELECTOR, RECEIPT, *operations.ENTRY_POINTS, operations.VERSIONS_DIR,
             deploy.OPERATIONS_TRANSITION_HISTORY, deploy.OPERATIONS_RETROSPECTIVE_HISTORY,
             "releases/" + distribution["manifestSha256"],
             "development-candidates/" + distribution["distribution"]["candidateManifestSha256"]]
    for name in names:
        origin, copy = source / name, target / name
        copy.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if origin.is_dir():
            shutil.copytree(origin, copy, symlinks=True)
        elif origin.is_file():
            shutil.copy2(origin, copy, follow_symlinks=False)


def add_version(root: Path, archive: Path, bundle: bytes) -> tuple[str, str]:
    """Record the archive as installed over the selected version, with the application left unchanged."""
    predecessor = operations.selected_digest(root)
    last, _, _ = deploy._operations_transition_paths(root, predecessor)
    previous = json.loads((last / "transition.json").read_bytes())
    with tempfile.TemporaryDirectory(prefix="continuity-archive-") as temporary:
        staged = Path(temporary) / "bundle"
        raw = operations.extract_archive(archive, staged)
        manifest, digest = operations.read_manifest_bytes(raw), hashlib.sha256(raw).hexdigest()
        if digest == predecessor:
            fail("this version is already selected in the installation")
        shutil.copytree(staged, root / operations.VERSIONS_DIR / digest, dirs_exist_ok=True)
    directory, retained, retained_bundle = deploy._operations_transition_paths(root, digest)
    if directory.exists():
        fail("the installation already holds a transition to this version")
    directory.mkdir(mode=0o700)
    deploy._write_private_transition_file(retained, archive.read_bytes())
    deploy._write_private_transition_file(retained_bundle, bundle)
    record = dict(
        previous, predecessorManifestSha256=predecessor, successorManifestSha256=digest,
        operationsVersion=manifest["operationsVersion"], applicationTargets=manifest["applicationTargets"],
        archiveSha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        attestationBundleSha256=hashlib.sha256(bundle).hexdigest(), state="SUCCEEDED", result="INSTALLED",
    )
    deploy._write_private_transition_file(directory / "transition.json", (json.dumps(record) + "\n").encode())
    operations.activate(root, digest)
    return predecessor, digest


def check(installation: Path, archive: Path, bundle: Path | None) -> dict:
    with tempfile.TemporaryDirectory(prefix="devlog-continuity-") as temporary:
        root = Path(temporary).resolve() / "installation"
        root.mkdir(mode=0o700)
        copy_history(installation, root)
        predecessor, digest = add_version(root, archive, bundle.read_bytes() if bundle else UNSIGNED)
        unsigned = "" if bundle else hashlib.sha256(archive.read_bytes()).hexdigest()
        completed = subprocess.run([sys.executable, "-I", "-B", "-c", VERIFY, str(root), digest, unsigned],
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=600, check=False)
        if completed.returncode:
            fail("the launcher would not start with this version: " + completed.stderr.strip()[-2000:])
        chain = json.loads(completed.stdout)
        if chain[:2] != [digest, predecessor]:
            fail("the verified chain does not start with this version and the installed one")
    return {"result": "PASSED", "operationsManifestSha256": digest, "predecessorManifestSha256": predecessor,
            "transitions": len(chain), "archiveProvenance": "VERIFIED" if bundle else "SKIPPED_UNSIGNED"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    parser.add_argument("--installation", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--summary", type=Path, required=True)
    arguments = parser.parse_args()
    summary = check(arguments.installation, arguments.archive, arguments.bundle)
    arguments.summary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
