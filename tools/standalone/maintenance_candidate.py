"""Candidate maintenance guard for the local rehearsal boundary (non-production).

Installed beside the official maintenance.py in a marked disposable target. The
official module is loaded from the same directory and reused unchanged; only the
historical-manager recognition is replaced, and only inside this candidate
process. The official production guard file is never modified.

Candidate recognition requires all of:
- the process is `local_candidate.py migrate-destination` or `release-target`
  (basename and command);
- its --target is this target root, and its source (--descriptor, or the
  operation's own source-descriptor evidence for release-target) is a rehearsal
  source;
- the target marker is a valid candidate marker bound to this installation;
- the journal's operation is the one the authorization statement names
  (source fingerprint, target installation, release manifest), or, for
  release-target, the exact --operation-id and release confirmation.
A basename, a marker alone, or an unrelated process is never sufficient.
"""

import importlib.util
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKER = ".local-candidate.json"
CANDIDATE_MANAGER = "local_candidate.py"
CANDIDATE_SUBCOMMAND = "migrate-destination"
CANDIDATE_RELEASE_SUBCOMMAND = "release-target"
REHEARSAL_PREFIX = "devlog-rehearsal-"
PERMITTED_COMPOSE = {"create", "up"}

_spec = importlib.util.spec_from_file_location("devlog_official_maintenance", ROOT / "maintenance.py")
official = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(official)


def _option(argv: list[str], name: str) -> str | None:
    if name not in argv:
        return None
    index = argv.index(name) + 1
    return argv[index] if index < len(argv) else None


def candidate_manager_argv_ok(argv: list[str], root: Path, journal: dict | None,
                              marker: dict | None, descriptor: dict | None) -> bool:
    """Pure policy: every binding must hold; anything missing or inconsistent is refused."""
    # argv: <interpreter> local_candidate.py migrate-destination|release-target ...
    if (len(argv) < 3 or os.path.basename(argv[1]) != CANDIDATE_MANAGER
            or argv[2] not in {CANDIDATE_SUBCOMMAND, CANDIDATE_RELEASE_SUBCOMMAND}):
        return False
    if not (isinstance(journal, dict) and isinstance(marker, dict) and isinstance(descriptor, dict)):
        return False
    installation = marker.get("installationId")
    if (marker.get("kind") != "LOCAL_CANDIDATE_TARGET" or marker.get("nonProduction") is not True
            or marker.get("productionAuthorization") is not False
            or marker.get("targetRoot") != str(root)
            or not isinstance(installation, str)
            or journal.get("targetInstallationId") != installation
            or journal.get("targetManifestSha256") != marker.get("releaseManifestSha256")
            or journal.get("outcome") != "IN_PROGRESS"):
        return False
    project = descriptor.get("project")
    if (not isinstance(project, str) or not project.startswith(REHEARSAL_PREFIX)
            or descriptor.get("sourceFingerprint") != journal.get("sourceFingerprint")):
        return False
    if _option(argv, "--target") is None or Path(_option(argv, "--target")).resolve() != root:
        return False
    if argv[2] == CANDIDATE_RELEASE_SUBCOMMAND:
        # Disposable cutover rehearsal: bound to the journal's exact operation and
        # its exact release statement; the rehearsal source comes from its evidence.
        operation = journal.get("operationId")
        return (_option(argv, "--operation-id") == operation
                and _option(argv, "--confirm") == f"RELEASE-HISTORICAL-TARGET operation={operation}")
    statement = _option(argv, "--authorize") or ""
    expected = (f"MIGRATE-HISTORICAL source={journal.get('sourceFingerprint')} "
                f"target={installation} release={journal.get('targetManifestSha256')} preflight=")
    return statement.startswith(expected) and len(statement) > len(expected)


def _process_argv(pid: int) -> list[str]:
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return []
    return [item.decode("utf-8", errors="replace") for item in raw.split(b"\0") if item]


def _load_json(path: Path) -> dict | None:
    try:
        if path.is_symlink() or not path.is_file():
            return None
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def is_candidate_manager(pid: int, root: Path) -> bool:
    argv = _process_argv(pid)
    journal = official.read_historical_record(root)
    descriptor_path = _option(argv, "--descriptor")
    if descriptor_path:
        descriptor = _load_json(Path(descriptor_path))
    elif isinstance(journal, dict) and re.fullmatch(r"[0-9a-f]{32}", str(journal.get("operationId"))):
        # release-target carries no descriptor: use the operation's own source evidence.
        descriptor = _load_json(root / ".historical-evidence" / journal["operationId"]
                                / "source-descriptor.json")
    else:
        descriptor = None
    return candidate_manager_argv_ok(argv, root, journal, _load_json(root / MARKER), descriptor)


def _candidate_is_historical_manager(pid: int) -> bool:
    return is_candidate_manager(pid, ROOT)


# Only this process's view of the official guard changes; the file on disk is untouched.
official.is_historical_manager = _candidate_is_historical_manager


if __name__ == "__main__":
    raise SystemExit(official.main())
