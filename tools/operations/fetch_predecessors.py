"""Fetch every supported predecessor as a verified official release, one digest-named directory each.

The operations bundle never accepts a predecessor typed in by hand. Its control set is recomputed from
the predecessor's own verified deployment package, so each directory must be produced by the same
verification the candidate harness uses.

Usage: python3 tools/operations/fetch_predecessors.py <output-directory>
Prints one verified directory per line.
"""

import json
from pathlib import Path
import sys

RELEASE = Path(__file__).resolve().parents[1] / "release"
sys.path.insert(0, str(RELEASE))
import candidate_upgrade as candidate  # noqa: E402

SUPPORTED = Path(__file__).with_name("supported-predecessors.json")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: fetch_predecessors.py <output-directory>")
    output = Path(sys.argv[1])
    output.mkdir(parents=True, exist_ok=True)
    data = json.loads(SUPPORTED.read_text())
    if data.get("schemaVersion") != 1 or type(data.get("predecessors")) is not list:
        raise SystemExit("supported predecessor list is malformed")
    for item in data["predecessors"]:
        directory = candidate.verify_predecessor(output, item["releaseVersion"], item["manifestSha256"])
        print(directory)


if __name__ == "__main__":
    main()
