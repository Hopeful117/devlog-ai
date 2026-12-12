"""Change impact classification for pull-request validation (ADR-090 D15).

The classifier decides which required validation components a pull request needs. It fails
closed: any path it does not recognise, an empty diff, or a git failure makes every component
required (or fails the classification job). Operations-only changes require only the operations
component; shared contracts and mixed changes require all components.

Usage:
  python3 tools/release/impact.py classify --base SHA --head SHA [--github-output FILE]
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

SHA = re.compile(r"[0-9a-f]{40}")

# Checked in this order. An exact entry wins over a prefix, so a file that is operational but
# lives under a shared prefix (for example operations-release.yml under .github/workflows/) keeps
# its narrower classification.
SHARED_EXACT = {
    # Used by the application release and by the operations archive: a change is a shared contract.
    "tools/release/release.py",
    "tools/release/check_content.py",
    "tools/release/ghcr.py",
    "docker-compose.yml",
}
OPERATIONS_EXACT = {
    "tools/standalone/bootstrap.sh",
    "tools/standalone/compose.sh",
    "tools/standalone/backup.sh",
    "tools/standalone/recover.sh",
    "tools/standalone/deploy.py",
    "tools/standalone/operations.py",
    "tools/standalone/recovery.py",
    "tools/standalone/maintenance.py",
    "tools/standalone/verify_manifest.py",
    "tools/standalone/test_operations.py",
    "tools/standalone/test_release_inventory.py",
    "tools/standalone/test_bootstrap_preparation.py",
    "tools/standalone/test_continuation_consumer.py",
    "tools/standalone/test_recovery.py",
    "tools/standalone/test_deploy.py",
    "tools/standalone/test_owner_recovery_wrapper.py",
    "tools/release/artifact_store.py",
    "tools/release/test_artifact_store.py",
    "tools/release/candidate_upgrade.py",
    "tools/release/operations_publication.py",
    "tools/release/test_operations_publication.py",
    "tools/standalone/test_operations_acquisition.py",
    # Operations-only data and code: consumed by the operations manager and bundle, never by application code.
    "tools/standalone/schema_contract.py",
    "tools/standalone/installation_identity.py",
    "tools/standalone/test_installation_identity.py",
    "tools/standalone/lazy_schema_contract.json",
    "tools/standalone/lazy_schema_variants.json",
    # Official ops-1 archive: a pinned fixture of the operations lifecycle tests, never application input.
    "tools/standalone/fixtures/operations/devlog-operations-ops-1.tar.gz",
    ".github/workflows/operations-release.yml",
    "docs/decisions/ADR-090.md",
}
SHARED_PREFIXES = (
    "devlog-contracts/",
    # Everything else under these roots is shared: it is CI gate, release or installation tooling.
    ".github/workflows/",
    "tools/release/",
    "tools/standalone/",
)
OPERATIONS_PREFIXES = ("tools/operations/", "tools/devlog_mcp/")
APPLICATION_PREFIXES = ("backend/", "frontend/", "ai-engine/", "mcp-server/")
# Changes that cannot affect any build, test or release input.
NEUTRAL_EXACT = {"README.md"}
NEUTRAL_PREFIXES = ("docs/",)


def category(path: str) -> str | None:
    """Return one category name for a repository path, or None when the path is unrecognised."""
    if not path or path.startswith("/") or ".." in path.split("/") or "\\" in path:
        return None
    if path in SHARED_EXACT:
        return "shared"
    if path in OPERATIONS_EXACT:
        return "operations"
    if path.startswith(SHARED_PREFIXES):
        return "shared"
    if path.startswith(OPERATIONS_PREFIXES):
        return "operations"
    if path.startswith(APPLICATION_PREFIXES):
        return "application"
    if path in NEUTRAL_EXACT or path.startswith(NEUTRAL_PREFIXES):
        return "neutral"
    return None


def classify(paths: list[str]) -> dict:
    """Decide which components are required for the given changed paths.

    An empty change set and any unrecognised path make every component required.
    """
    categories = {category(path) for path in paths}
    unknown = not paths or None in categories
    shared = "shared" in categories
    application = "application" in categories
    operations = "operations" in categories
    if unknown:
        return {"application_required": True, "operations_required": True, "unknown": True,
                "categories": sorted(c for c in categories if c)}
    return {
        "application_required": application or shared,
        "operations_required": operations or shared,
        "unknown": False,
        "categories": sorted(categories),
    }


def changed_paths(base: str, head: str) -> list[str]:
    """Paths changed by the pull request: merge base to head, renames expanded to delete and add."""
    if not SHA.fullmatch(base) or not SHA.fullmatch(head):
        raise SystemExit("impact classification needs full base and head commit SHAs")
    completed = subprocess.run(
        ["git", "diff", "--name-only", "--no-renames", "-z", f"{base}...{head}"],
        capture_output=True, check=False,
    )
    if completed.returncode != 0:
        raise SystemExit("impact classification could not read the pull request diff")
    return [item.decode("utf-8") for item in completed.stdout.split(b"\0") if item]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("classify")
    run.add_argument("--base", required=True)
    run.add_argument("--head", required=True)
    run.add_argument("--github-output", default=os.environ.get("GITHUB_OUTPUT"))
    args = parser.parse_args(argv)

    result = classify(changed_paths(args.base, args.head))
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as output:
            output.write(f"application_required={str(result['application_required']).lower()}\n")
            output.write(f"operations_required={str(result['operations_required']).lower()}\n")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
