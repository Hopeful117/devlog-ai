"""AC34 pre-publication gate: baseline establishment, then V111 successor consumption.

The gate decides only from structured evidence produced by the runners in
baseline_successor_runners.py, and binds the successor to the exact baseline that the
same run established. A well-formed Core line is not enough on its own: every identity
must match the expected values of this run (installation, predecessor, successor,
candidate). Any missing, mismatched, deferred, ambiguous or inapplicable evidence
raises GateRefusal and writes no report.

The gate never reads credentials, never talks to a registry and never publishes.
"""

import argparse
import json
import re
import sys
from pathlib import Path

REQUIRED_MIGRATIONS = ("110", "111")
SUCCESS_RESULTS = ("INSTALLED", "RECONCILED_INSTALLED")
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
SHA = r"[0-9a-f]{64}"
INSTALLATION = r"devlog-[0-9a-f]{16}"
# Emitted by PersonalInstallationBaselineCommand (apply) and fresh_cutover establish.
ESTABLISH_LINE = re.compile(
    rf"^(Established|Reconciled) prospective baseline ({UUID}); operation ({UUID}); "
    rf"authorization ({UUID}); plan ({SHA})\.$", re.MULTILINE)
# Emitted by PersonalInstallationBaselineCommand (successor).
RECEIPT_LINE = re.compile(
    rf"^(Recorded|Reconciled) baseline=({UUID}) receipt=({UUID}) predecessor=({SHA}) "
    rf"successor=({SHA}) transition=({SHA})$")
MIGRATION_DIRECTORY = Path("backend/src/main/resources/db/migration")
REPORT_NAME = "baseline-successor-gate.json"
EXPECTED_KEYS = ("installationId", "predecessorOperationsManifestSha256",
                 "successorOperationsManifestSha256", "candidateManifestSha256",
                 "runId", "sourceSha")


class GateRefusal(Exception):
    """The gate refuses; publication must not proceed."""


def candidate_migrations(source_root):
    """Return the Flyway version numbers present in the candidate source tree."""
    versions = set()
    for path in (Path(source_root) / MIGRATION_DIRECTORY).iterdir():
        match = re.fullmatch(r"V(\d+)__.+\.sql", path.name)
        if match:
            versions.add(str(int(match.group(1))))
    return versions


def require_expected(expected):
    if not isinstance(expected, dict):
        raise GateRefusal("expected run identities are missing")
    for key in EXPECTED_KEYS:
        if not isinstance(expected.get(key), str) or not expected[key]:
            raise GateRefusal(f"expected identity {key} is missing")
    if not re.fullmatch(INSTALLATION, expected["installationId"]):
        raise GateRefusal("expected installation identity is malformed")
    for key in ("predecessorOperationsManifestSha256", "successorOperationsManifestSha256",
                "candidateManifestSha256"):
        if not re.fullmatch(SHA, expected[key]):
            raise GateRefusal(f"expected {key} is malformed")
    if expected["predecessorOperationsManifestSha256"] == expected["successorOperationsManifestSha256"]:
        raise GateRefusal("successor must differ from the predecessor")
    return expected


def require_capability(migrations):
    missing = [version for version in REQUIRED_MIGRATIONS if version not in migrations]
    if missing:
        raise GateRefusal("candidate lacks migration " + ", ".join("V" + v for v in missing))


def verify_establishment(outcome, expected):
    """Bind the establishment to this run's installation and predecessor."""
    if not isinstance(outcome, dict) or outcome.get("exitCode") != 0:
        raise GateRefusal("prospective baseline establishment did not complete")
    if not outcome.get("backupCreated"):
        raise GateRefusal("prospective baseline establishment created no recovery backup")
    if outcome.get("tokensObtained", 0) < 1 or outcome.get("confirmationsSupplied", 0) < 1:
        raise GateRefusal("prospective baseline establishment lacks protected human evidence")
    if outcome.get("installationId") != expected["installationId"]:
        raise GateRefusal("establishment ran on a different installation")
    if outcome.get("predecessorOperationsManifestSha256") != expected["predecessorOperationsManifestSha256"]:
        raise GateRefusal("establishment did not run on the expected authenticated predecessor")
    if outcome.get("candidateManifestSha256") != expected["candidateManifestSha256"]:
        raise GateRefusal("establishment observed a different application candidate")
    matches = ESTABLISH_LINE.findall(str(outcome.get("output", "")))
    if len(matches) != 1:
        raise GateRefusal("establishment did not report exactly one baseline")
    _, baseline, operation, authorization, plan = matches[0]
    return {
        "installationId": expected["installationId"],
        "baselineId": baseline,
        "operationId": operation,
        "authorizationId": authorization,
        "planSha256": plan,
        "predecessorOperationsManifestSha256": expected["predecessorOperationsManifestSha256"],
        "candidateManifestSha256": expected["candidateManifestSha256"],
        "releaseManifestSha256": outcome.get("releaseManifestSha256"),
    }


def verify_successor(outcome, establishment, expected):
    """Bind the Core successor receipt to the exact baseline, predecessor and successor."""
    if not isinstance(outcome, dict):
        raise GateRefusal("successor installation produced no outcome")
    install = outcome.get("installResult")
    if not isinstance(install, dict) or install.get("result") not in SUCCESS_RESULTS:
        raise GateRefusal("successor installation did not complete")
    if install.get("installationId") != establishment["installationId"]:
        raise GateRefusal("successor was recorded on a different installation")
    evidence = install.get("prospectiveBaselineSuccessor")
    if not isinstance(evidence, dict):
        raise GateRefusal("successor installation recorded no prospective baseline continuity")
    if "deferred" in evidence:
        raise GateRefusal("prospective baseline succession was deferred")
    line = evidence.get("coreReconciliation")
    match = RECEIPT_LINE.fullmatch(str(line or ""))
    if match is None:
        raise GateRefusal("Core did not return a complete successor receipt")
    _, baseline, receipt, predecessor, successor, transition = match.groups()
    if baseline != establishment["baselineId"]:
        raise GateRefusal("successor consumed a different baseline than the one established in this run")
    if predecessor != expected["predecessorOperationsManifestSha256"]:
        raise GateRefusal("successor receipt names a different predecessor")
    if successor != expected["successorOperationsManifestSha256"]:
        raise GateRefusal("successor receipt names a different successor")
    if evidence.get("transitionEvidenceSha256") != transition:
        raise GateRefusal("successor transition digest does not match the Core receipt")
    if outcome.get("candidateManifestSha256") != expected["candidateManifestSha256"]:
        raise GateRefusal("successor observed a different application candidate")
    if outcome.get("releaseManifestSha256") != establishment["releaseManifestSha256"]:
        raise GateRefusal("successor observed a different release than the establishment")
    if not re.fullmatch(SHA, str(outcome.get("releaseManifestSha256") or "")):
        raise GateRefusal("release identity is missing")
    return {"receiptId": receipt, "baselineId": baseline, "transitionEvidenceSha256": transition,
            "predecessorOperationsManifestSha256": predecessor,
            "successorOperationsManifestSha256": successor,
            "candidateManifestSha256": outcome["candidateManifestSha256"],
            "releaseManifestSha256": outcome["releaseManifestSha256"]}


def run_gate(output_directory, *, expected, migrations, establish, install_successor):
    """Run the gate in order; write the report only after every binding check passes."""
    require_expected(expected)
    require_capability(migrations)
    establishment = verify_establishment(establish(), expected)
    successor = verify_successor(install_successor(), establishment, expected)
    report = {
        "schemaVersion": 2,
        "result": "PASS",
        "runId": expected["runId"],
        "sourceSha": expected["sourceSha"],
        "candidateManifestSha256": expected["candidateManifestSha256"],
        "requiredMigrations": list(REQUIRED_MIGRATIONS),
        "establishment": establishment,
        "successor": successor,
    }
    path = Path(output_directory) / REPORT_NAME
    path.write_text(json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    return report


def verify_report(path, *, run_id, source_sha, candidate_sha):
    """Publication-side check: the report must belong to this run, source and candidate."""
    try:
        report = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise GateRefusal("baseline successor report is unreadable") from error
    if (report.get("schemaVersion") != 2 or report.get("result") != "PASS"
            or report.get("runId") != run_id or report.get("sourceSha") != source_sha
            or report.get("candidateManifestSha256") != candidate_sha):
        raise GateRefusal("baseline successor report does not belong to this run")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("report", type=Path)
    verify.add_argument("--run-id", required=True)
    verify.add_argument("--source-sha", required=True)
    verify.add_argument("--candidate-sha", required=True)
    args = parser.parse_args(argv)
    try:
        verify_report(args.report, run_id=args.run_id, source_sha=args.source_sha,
                      candidate_sha=args.candidate_sha)
    except GateRefusal as error:
        sys.exit(f"Baseline successor gate refused: {error}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
