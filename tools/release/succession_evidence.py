"""Refuse a permanent publication whose baseline succession was not rehearsed (ADR-093 AC34, D34).

`succession-evidence.json` lists the rehearsals that a human accepted. It is changed only by a reviewed
commit on main. A record says that one Operations version established a prospective baseline on an
application, and that a distinct Operations version then consumed it, in one identified GitHub run.

  application  the published source commit must be the source of a rehearsed application.
  operations   the files of the built archive must be exactly those of a rehearsed successor. The version
               number and the source commit may differ; every installed file must be identical.

The cited run is read from GitHub: it must be the recorded attempt of the rehearsal workflow, dispatched
on main, successful, and named after the exact candidate and successor. Missing, ambiguous or unreadable
evidence refuses. This stops an omission. It does not stop someone who can change main.
"""

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import retry  # noqa: E402

REPOSITORY = "Hopeful117/devlog-ai"
REGISTRY = HERE / "succession-evidence.json"
# The only workflow whose runs count. It is not on main yet, so no record can pass until it is.
REHEARSAL_WORKFLOW = ".github/workflows/succession-rehearsal.yml"
MANIFEST_NAME = "operations-manifest.json"
SHA256 = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
FIELDS = {
    "applicationSourceSha": COMMIT,
    "candidateManifestSha256": SHA256,
    "establishingOperationsManifestSha256": SHA256,
    "successorOperationsManifestSha256": SHA256,
    "successorFilesSha256": SHA256,
    "runHeadSha": COMMIT,
}
RUN_FIELDS = ("runId", "runAttempt")


class EvidenceRefusal(Exception):
    """The publication must not proceed."""


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def load(path=REGISTRY):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique)
    except (OSError, ValueError) as error:
        raise EvidenceRefusal("the succession evidence list is unreadable") from error
    if (type(data) is not dict or data.keys() != {"schemaVersion", "rehearsals"}
            or type(data["schemaVersion"]) is not int or data["schemaVersion"] != 1
            or type(data["rehearsals"]) is not list):
        raise EvidenceRefusal("the succession evidence list is malformed")
    seen = set()
    for record in data["rehearsals"]:
        if type(record) is not dict or record.keys() != {*FIELDS, *RUN_FIELDS, "acceptedOn"}:
            raise EvidenceRefusal("a succession record is malformed")
        for name, pattern in FIELDS.items():
            if type(record[name]) is not str or not pattern.fullmatch(record[name]):
                raise EvidenceRefusal(f"a succession record has a malformed {name}")
        if any(type(record[name]) is not int or record[name] < 1 for name in RUN_FIELDS):
            raise EvidenceRefusal("a succession record names no exact run")
        try:
            accepted = datetime.date.fromisoformat(record["acceptedOn"]).isoformat()
        except (TypeError, ValueError) as error:
            raise EvidenceRefusal("a succession record has no acceptance date") from error
        if accepted != record["acceptedOn"]:
            raise EvidenceRefusal("a succession record has no acceptance date")
        if record["establishingOperationsManifestSha256"] == record["successorOperationsManifestSha256"]:
            raise EvidenceRefusal("an Operations version cannot be its own successor")
        if record["runId"] in seen:
            raise EvidenceRefusal("two succession records cite the same run")
        seen.add(record["runId"])
    return data["rehearsals"]


def files_identity(archive):
    """Identify every installed file of an Operations archive, whatever its version and source commit."""
    try:
        with tarfile.open(archive, mode="r:gz") as bundle:
            members = [item for item in bundle.getmembers() if item.name == MANIFEST_NAME]
            if len(members) != 1 or not members[0].isreg():
                raise EvidenceRefusal("the Operations archive has no single manifest")
            files = json.loads(bundle.extractfile(members[0]).read(), object_pairs_hook=_unique)["files"]
    except (OSError, tarfile.TarError, ValueError, KeyError, TypeError) as error:
        raise EvidenceRefusal("the Operations archive is unreadable") from error
    if (type(files) is not dict or not files
            or not all(type(value) is str and SHA256.fullmatch(value) for value in files.values())):
        raise EvidenceRefusal("the Operations archive lists no exact files")
    encoded = json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def run_title(record):
    """The name GitHub keeps for the run; the rehearsal workflow must build it from its own inputs."""
    return (f"Succession rehearsal {record['candidateManifestSha256']} "
            f"{record['successorOperationsManifestSha256']}")


def read_run(record):
    """Read the exact attempt; GitHub, not the list, says whether it succeeded."""
    path = f"repos/{REPOSITORY}/actions/runs/{record['runId']}/attempts/{record['runAttempt']}"

    def call():
        done = subprocess.run(["gh", "api", path], stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=60, check=False)
        return done.returncode, done.stdout, done.stderr

    try:
        code, _, output, _ = retry.run_with_retries(call)
        run = json.loads(output) if code == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        raise EvidenceRefusal("GitHub could not confirm the rehearsal run") from error
    if type(run) is not dict:
        raise EvidenceRefusal("GitHub could not confirm the rehearsal run")
    return run


def verify_run(record, run):
    repository = run.get("repository")
    head = run.get("head_repository")
    expected = {
        "id": record["runId"],
        "run_attempt": record["runAttempt"],
        "head_sha": record["runHeadSha"],
        "head_branch": "main",
        "event": "workflow_dispatch",
        "path": REHEARSAL_WORKFLOW,
        "display_title": run_title(record),
        "status": "completed",
        "conclusion": "success",
    }
    for name, value in expected.items():
        if run.get(name) != value:
            raise EvidenceRefusal(f"the rehearsal run does not match its record ({name})")
    if any(type(item) is not dict or item.get("full_name") != REPOSITORY for item in (repository, head)):
        raise EvidenceRefusal("the rehearsal run belongs to another repository")


def require(field, identity, *, records, reader=None):
    matches = [record for record in records if record[field] == identity]
    if not matches:
        raise EvidenceRefusal(f"no accepted succession rehearsal covers {field} {identity}")
    refusals = []
    for record in matches:
        try:
            verify_run(record, (reader or read_run)(record))
            return record
        except EvidenceRefusal as refusal:
            refusals.append(f"run {record['runId']}: {refusal}")
    raise EvidenceRefusal("; ".join(refusals))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("application").add_argument("source_sha")
    commands.add_parser("operations").add_argument("archive", type=Path)
    args = parser.parse_args(argv)
    try:
        # The list is trusted only as merged on main, not as a branch proposes it.
        if os.environ.get("GITHUB_REPOSITORY") != REPOSITORY or os.environ.get("GITHUB_REF") != "refs/heads/main":
            raise EvidenceRefusal("permanent publications are checked only from main")
        records = load()
        if args.command == "application":
            if not COMMIT.fullmatch(args.source_sha):
                raise EvidenceRefusal("the application source must be a full commit SHA")
            record = require("applicationSourceSha", args.source_sha, records=records)
        else:
            record = require("successorFilesSha256", files_identity(args.archive), records=records)
    except EvidenceRefusal as refusal:
        sys.exit(f"Permanent publication refused: {refusal}. See ADR-093, AC34.")
    print(f"Succession rehearsal confirmed: run {record['runId']}, attempt {record['runAttempt']}, "
          f"accepted on {record['acceptedOn']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
