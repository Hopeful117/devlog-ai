"""Explicit, validated operations predecessors (ADR-090 D20).

An operations version may declare an installed operations version as its predecessor only by naming
the exact manifest digest of an entry in supported-operations-predecessors.json. There are no
wildcards, no inferred compatibility and no acceptance of an arbitrary digest. The entry also pins the
archive digest, so the official acquisition can be checked against the same list.

Usage: python3 tools/operations/operations_predecessors.py resolve "<comma-separated manifest digests>"
Prints one "<manifest digest> <operations version>" line per declared predecessor; exits non-zero on refusal.
An empty declaration resolves to no operations predecessor.
"""

import json
from pathlib import Path
import re
import sys

SUPPORTED = Path(__file__).with_name("supported-operations-predecessors.json")
HEX = re.compile(r"[0-9a-f]{64}")
VERSION = re.compile(r"ops-[1-9][0-9]{0,5}")
MAX_DECLARED = 4


class PredecessorRefusal(SystemExit):
    pass


def load(path: Path = SUPPORTED) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if type(data) is not dict or data.get("schemaVersion") != 1 or type(data.get("predecessors")) is not list:
        raise PredecessorRefusal("supported operations predecessor list is malformed")
    seen = set()
    for item in data["predecessors"]:
        if type(item) is not dict or set(item) != {"operationsVersion", "manifestSha256", "archiveSha256"} \
                or not VERSION.fullmatch(str(item["operationsVersion"])) \
                or not HEX.fullmatch(str(item["manifestSha256"])) or not HEX.fullmatch(str(item["archiveSha256"])):
            raise PredecessorRefusal("supported operations predecessor entry is malformed")
        if item["manifestSha256"] in seen:
            raise PredecessorRefusal("supported operations predecessor list repeats a digest")
        seen.add(item["manifestSha256"])
    return data["predecessors"]


def resolve(declared: str, supported: list[dict] | None = None) -> list[tuple[str, str]]:
    """Map declared manifest digests to their listed versions, refusing anything not listed exactly."""
    entries = load() if supported is None else supported
    by_digest = {item["manifestSha256"]: item["operationsVersion"] for item in entries}
    text = declared.strip()
    if not text:
        return []
    values = [value.strip() for value in text.split(",")]
    if len(values) > MAX_DECLARED or len(set(values)) != len(values):
        raise PredecessorRefusal("operations predecessor declaration repeats or exceeds the supported count")
    result = []
    for value in values:
        if not HEX.fullmatch(value):
            raise PredecessorRefusal("operations predecessor must be a full manifest SHA-256")
        if value not in by_digest:
            raise PredecessorRefusal(f"operations predecessor {value} is not on the supported list")
        result.append((value, by_digest[value]))
    return result


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] != "resolve":
        print('usage: operations_predecessors.py resolve "<comma-separated manifest digests>"', file=sys.stderr)
        return 2
    try:
        for digest, version in resolve(argv[2]):
            print(digest, version)
    except PredecessorRefusal as refusal:
        print(f"Operations predecessor refused: {refusal.args[0]}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
