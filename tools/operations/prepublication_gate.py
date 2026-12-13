"""Prepublication acceptance gate for an operations archive (ADR-090 D20).

Runs before attestation and publication, on the exact archive that would be published. It refuses to let
the release be published unless the intended predecessor transition is possible with the real installer.

Checks, in order:
  1. Every declared operations predecessor is supplied as an official release directory; its archive
     digest and manifest digest match the supported list, and each is listed exactly (no wildcard).
  2. The built archive extracts through the installer's own verification (its manifest, inventory and
     file digests), names the requested version and declares exactly the supplied predecessors.
  3. The application target set is exactly the requested set (application release selection is unchanged).
  4. In a disposable installation whose selected version is the official predecessor, the real installer:
     refuses an undeclared predecessor without changing anything; installs the archive; selects it, while
     the predecessor directory stays byte-identical; runs the installed manager entry points from the selected
     version (without -B) and re-verifies its strict inventory; treats a repeated activation as already
     selected; and leaves the application release marker untouched.

Any failure exits non-zero and nothing is published. The gate never touches a real installation.

Usage:
  python3 tools/operations/prepublication_gate.py --archive ARCHIVE --version ops-N \\
      --application-target SHA [--application-target SHA ...] \\
      --predecessor-release DIR [--predecessor-release DIR ...] --summary FILE
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "standalone"))
sys.path.insert(0, str(HERE))
import operations  # noqa: E402
import operations_predecessors  # noqa: E402

APPLICATION_MARKER = ".active-release"
PROJECT_MARKER = ".project"
# Python entry points of the installed version that operators run directly.
POST_ACTIVATION_ENTRY_POINTS = ("deploy.py", "recovery.py", "maintenance.py")
CUTOVER_ENTRY_POINTS = ("fresh_cutover.py", "historical_migration.py")


class GateFailure(SystemExit):
    pass


def fail(message: str) -> None:
    raise GateFailure(f"Prepublication gate refused: {message}")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def supplied_predecessor(directory: Path) -> tuple[str, str, Path]:
    """(manifest digest, operations version, staged dir) of one official predecessor release directory."""
    listed = {item["operationsVersion"]: item for item in operations_predecessors.load()}
    archives = sorted(directory.glob("devlog-operations-ops-*.tar.gz"))
    if len(archives) != 1:
        fail(f"predecessor directory must hold exactly one archive: {directory}")
    archive = archives[0]
    version = archive.name[len("devlog-operations-"):-len(".tar.gz")]
    if version not in listed:
        fail(f"predecessor {version} is not on the supported list")
    if sha(archive.read_bytes()) != listed[version]["archiveSha256"]:
        fail(f"predecessor archive digest for {version} does not match the supported list")
    staged = Path(tempfile.mkdtemp(prefix="gate-predecessor-"))
    raw = operations.extract_archive(archive, staged)
    digest = sha(raw)
    if digest != listed[version]["manifestSha256"]:
        fail(f"predecessor manifest digest for {version} does not match the supported list")
    return digest, version, staged


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--archive", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--application-target", action="append", required=True)
    parser.add_argument("--predecessor-release", action="append", default=[])
    parser.add_argument("--summary", required=True)
    args = parser.parse_args(argv)
    if not operations.OPERATIONS_VERSION.fullmatch(args.version):
        fail("version must look like ops-N")

    # 1. Declared and supplied operations predecessors.
    supplied = [supplied_predecessor(Path(directory)) for directory in args.predecessor_release]
    if len(supplied) != 1:
        fail("exactly one official operations predecessor is required to prove the transition")
    predecessor_digest, predecessor_version, predecessor_staged = supplied[0]

    # 2. The built archive, verified by the installer's own rules.
    staged = Path(tempfile.mkdtemp(prefix="gate-candidate-"))
    raw = operations.extract_archive(Path(args.archive), staged)
    manifest = operations.read_manifest_bytes(raw)
    if manifest["operationsVersion"] != args.version:
        fail("archive names a different operations version")
    declared = [item["operationsManifestSha256"] for item in manifest["predecessors"]
                if item["kind"] == "operations"]
    if declared != [predecessor_digest]:
        fail("archive does not declare exactly the supplied operations predecessor")
    try:
        operations_predecessors.resolve(predecessor_digest)
    except operations_predecessors.PredecessorRefusal as refusal:
        fail(refusal.args[0])

    # 3. Application release selection is the requested set, exactly.
    if sorted(manifest["applicationTargets"]) != sorted(set(args.application_target)):
        fail("archive application targets differ from the requested set")

    # 4. Real installer in a disposable installation selected to the official predecessor.
    results = {}
    scratch = Path(tempfile.mkdtemp(prefix="gate-installation-"))
    try:
        root = scratch / "installation"
        root.mkdir()
        (root / PROJECT_MARKER).write_text("devlog-0123456789abcdef\n")
        marker = b"61ebfb51547370718e75cf1415a6be70cfd6360dc9a89774c2691f9ba19bc881\n"
        (root / APPLICATION_MARKER).write_bytes(marker)
        shutil.copytree(predecessor_staged, root / operations.VERSIONS_DIR / predecessor_digest)
        for name in operations.ENTRY_POINTS:
            operations._write_atomic(root / name, operations.shim_bytes(name), 0o755)
        operations.activate(root, predecessor_digest)
        before = operations.classify(root)
        if (before.state, before.digest) != ("SELECTED", predecessor_digest):
            fail("the disposable predecessor installation is not selected")
        predecessor_snapshot = {p.name: p.read_bytes() for p in (root / operations.VERSIONS_DIR / predecessor_digest).iterdir()}

        # Undeclared predecessor: refused, nothing changes.
        undeclared = dict(manifest, predecessors=[item for item in manifest["predecessors"]
                                                  if item["kind"] != "operations"])
        undeclared_raw = (json.dumps(undeclared, indent=2, sort_keys=True) + "\n").encode()
        try:
            operations.install(root, staged, undeclared_raw, operations.read_manifest_bytes(undeclared_raw))
        except operations.OperationsError as error:
            if "does not declare" not in str(error):
                fail(f"undeclared predecessor refused for an unexpected reason: {error}")
            results["undeclaredPredecessorRefused"] = True
        else:
            fail("an undeclared predecessor was accepted")
        if operations.selected_digest(root) != predecessor_digest or \
                (root / operations.VERSIONS_DIR / sha(undeclared_raw)).exists():
            fail("refusing an undeclared predecessor changed the installation")

        # Intended transition: the candidate is installed and selected.
        result = operations.install(root, staged, raw, manifest)
        if (result["result"], result["previousState"]) != ("INSTALLED", "SELECTED"):
            fail(f"transition returned {result}")
        results["transition"] = result
        after = operations.classify(root)
        if (after.state, after.digest) != ("SELECTED", sha(raw)):
            fail("the candidate is not the selected version after the transition")
        if {p.name: p.read_bytes() for p in (root / operations.VERSIONS_DIR / predecessor_digest).iterdir()} \
                != predecessor_snapshot:
            fail("the predecessor directory changed during the transition")

        # The installed manager itself must leave its version directory intact once selected. It is run
        # from the installed directory deliberately without -B, the invocation that wrote bytecode beside
        # ops-7's modules in production; the strict inventory is then verified again.
        installed = root / operations.VERSIONS_DIR / sha(raw)
        entry_points = POST_ACTIVATION_ENTRY_POINTS + tuple(
            name for name in CUTOVER_ENTRY_POINTS if name in manifest["files"]
        )
        for entry in entry_points:
            completed = subprocess.run([sys.executable, "-I", str(installed / entry), "--help"],
                                       cwd=scratch, capture_output=True, env={"PATH": os.environ.get("PATH", "")})
            if completed.returncode != 0:
                fail(f"the installed {entry} did not run after activation: {completed.stderr.decode()[-500:]}")
        try:
            operations.verify_directory(installed, sha(raw))
            after_run = operations.classify(root)
        except operations.OperationsError as error:
            fail(f"the installed manager modified its own version directory after activation: {error}")
        if (after_run.state, after_run.digest) != ("SELECTED", sha(raw)):
            fail("the candidate is not selected after running the installed manager")
        results["installedManagerPreservesInventory"] = True

        # Idempotent activation.
        again = operations.install(root, staged, raw, manifest)
        if again["result"] != "ALREADY_SELECTED":
            fail("a repeated activation was not idempotent")
        results["idempotent"] = True

        # Application release selection is unchanged.
        if (root / APPLICATION_MARKER).read_bytes() != marker:
            fail("application release selection changed")
        results["applicationSelectionUnchanged"] = True
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    summary = {
        "operationsVersion": args.version,
        "archiveSha256": sha(Path(args.archive).read_bytes()),
        "operationsManifestSha256": sha(raw),
        "predecessor": {"operationsVersion": predecessor_version, "operationsManifestSha256": predecessor_digest},
        "applicationTargets": sorted(manifest["applicationTargets"]),
        "checks": results,
        "result": "PASSED",
    }
    Path(args.summary).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except operations.OperationsError as error:
        sys.exit(f"Prepublication gate refused: {error}")
