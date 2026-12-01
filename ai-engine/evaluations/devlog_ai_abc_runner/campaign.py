"""Story 0223 / Story 0237 AC-6 - the 8 x 3 x 3 A/B/C campaign matrix.

The campaign is executed as eight Core-authorized case batches (Story 0239
D2): one batch is every condition x every repetition of one case. This module
owns the deterministic assignment matrix, the per-case oracle lookup and the
aggregation of batch runs into explicit assignment states. It never executes a
treatment and never contacts a provider.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Mapping

CAMPAIGN_MANIFEST_PATH = Path("docs/evaluation/devlog-ai-abc-campaign-manifest-v1.json")
CAMPAIGN_ID = "devlog-ai-abc-campaign"
CONDITIONS = ("A_DEVLOG_CURRENT", "B_DIRECT_INVESTIGATOR", "C_DEVLOG_ENGINEERING_ANALYST")

ASSIGNED = "ASSIGNED"
EXECUTED = "EXECUTED"
SEMANTIC_ELIGIBLE = "SEMANTIC_ELIGIBLE"
INVALID = "INVALID"
MISSING = "MISSING"


class CampaignError(ValueError):
    """Raised when the campaign contract or a batch selection is not executable."""


def is_campaign(manifest: Mapping[str, Any]) -> bool:
    return "caseIds" in manifest


def observation_id(case_id: str, condition: str, repetition: int) -> str:
    """Same derivation as Core ``LiveEvaluationContract.observationIds``."""

    return f"{case_id}-{condition.replace('_', '-')}-r{repetition}"


def derive_observations(case_ids: Iterable[str], conditions: Iterable[str], repetitions: int) -> list[dict[str, Any]]:
    """Case-major, then repetition-major, then condition order."""

    observations: list[dict[str, Any]] = []
    condition_list = list(conditions)
    for case_id in case_ids:
        for repetition in range(1, repetitions + 1):
            for condition in condition_list:
                observations.append({
                    "observationId": observation_id(case_id, condition, repetition),
                    "caseId": case_id,
                    "condition": condition,
                    "repetition": repetition,
                    "status": "PREPARED_NOT_EXECUTED",
                })
    return observations


def validate_campaign_structure(manifest: Mapping[str, Any]) -> None:
    case_ids = manifest.get("caseIds")
    repetitions = manifest.get("repetitions")
    conditions = manifest.get("conditions")
    if not isinstance(case_ids, list) or not case_ids or len(set(case_ids)) != len(case_ids):
        raise CampaignError("campaign caseIds must be a non-empty list of distinct cases")
    if not isinstance(repetitions, int) or isinstance(repetitions, bool) or repetitions < 1:
        raise CampaignError("campaign repetitions must be a positive integer")
    if conditions != list(CONDITIONS):
        raise CampaignError("campaign conditions must be the frozen A/B/C set")
    versions = manifest.get("caseVersions")
    if not isinstance(versions, dict) or set(versions) != set(case_ids):
        raise CampaignError("campaign caseVersions must cover every case")
    if manifest.get("observations") != derive_observations(case_ids, conditions, repetitions):
        raise CampaignError("campaign observations are not the deterministic matrix")
    if "caseId" in manifest:
        raise CampaignError("a campaign manifest must not declare a single caseId")


def case_of(manifest: Mapping[str, Any], observation: Mapping[str, Any]) -> str:
    return str(observation.get("caseId") or manifest["caseId"])


def batch_observation_ids(manifest: Mapping[str, Any], case_id: str) -> list[str]:
    if is_campaign(manifest):
        if case_id not in manifest["caseIds"]:
            raise CampaignError(f"case {case_id} is not part of the campaign")
        return [item["observationId"] for item in manifest["observations"] if item["caseId"] == case_id]
    if case_id != manifest.get("caseId"):
        raise CampaignError(f"case {case_id} is not the manifest case")
    return [item["observationId"] for item in manifest["observations"]]


def case_version(manifest: Mapping[str, Any], case_id: str) -> str:
    if is_campaign(manifest):
        return str(manifest["caseVersions"][case_id])
    return str(manifest["caseVersion"])


def _canonical_digest(oracle: Mapping[str, Any]) -> str:
    canonical = {key: value for key, value in oracle.items() if key != "canonicalDigest"}
    return hashlib.sha256(
        json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def load_case_oracle(path: str | Path, case_id: str, *, expected_revision: str,
                     expected_version: str | None = None) -> dict[str, Any]:
    """Load one accepted oracle and verify its frozen canonical digest."""

    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise CampaignError(f"{case_id} oracle cannot be loaded") from error
    oracle = next((item for item in document.get("oracles", []) if item.get("caseId") == case_id), None)
    if not isinstance(oracle, dict):
        raise CampaignError(f"{case_id} oracle entry is missing")
    if expected_version is not None and oracle.get("version") != expected_version:
        raise CampaignError(f"{case_id} oracle version is not {expected_version}")
    if document.get("repositoryRevision") != expected_revision:
        raise CampaignError("oracle repository revision mismatch")
    if oracle.get("canonicalDigest") != _canonical_digest(oracle):
        raise CampaignError(f"{case_id} oracle digest mismatch")
    return oracle


def assignment_matrix(manifest: Mapping[str, Any], statuses: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Explicit Story 0223 assignment states for every manifest cell.

    ``statuses`` maps observation ids to their recorded status, normalized
    ``semanticEligibility``, and independently derived ``comparativeEligibility``.
    A cell without a record stays MISSING; it is never converted into a
    semantic failure.
    """

    cells: list[dict[str, Any]] = []
    counts = {ASSIGNED: 0, EXECUTED: 0, SEMANTIC_ELIGIBLE: 0, INVALID: 0, MISSING: 0}
    for observation in manifest["observations"]:
        record = statuses.get(observation["observationId"])
        states = [ASSIGNED]
        if record is None:
            states.append(MISSING)
        elif record.get("technicalStatus") == "COMPLETED":
            states.append(EXECUTED)
            if (
                record.get("semanticEligibility") == "SEMANTICALLY_ELIGIBLE"
                and record.get("comparativeEligibility", {}).get("status") == "ELIGIBLE"
            ):
                states.append(SEMANTIC_ELIGIBLE)
        else:
            states.append(INVALID)
        for state in states:
            counts[state] += 1
        cells.append({
            "observationId": observation["observationId"],
            "caseId": case_of(manifest, observation),
            "condition": observation["condition"],
            "repetition": observation.get("repetition", 1),
            "states": states,
            "technicalStatus": None if record is None else record.get("technicalStatus"),
            "comparativeEligibility": (
                None if record is None else record.get("comparativeEligibility")
            ),
            "runRoot": None if record is None else record.get("runRoot"),
        })
    return {"assigned": len(cells), "counts": counts, "cells": cells}


def collect_statuses(
    run_roots: Iterable[str | Path],
    *,
    expected_revision: str,
) -> dict[str, dict[str, Any]]:
    """Read recorded statuses from batch runs; a duplicated cell fails closed."""

    statuses: dict[str, dict[str, Any]] = {}
    for run_root in run_roots:
        root = Path(run_root)
        for status_path in sorted((root / "observations").glob("*/status.json")):
            status = json.loads(status_path.read_text(encoding="utf-8"))
            derived_path = status_path.parent / "derived" / "normalized.json"
            derived = json.loads(derived_path.read_text(encoding="utf-8")) if derived_path.is_file() else {}
            raw_path = status_path.parent / "raw" / "answer.json"
            raw = json.loads(raw_path.read_text(encoding="utf-8")) if raw_path.is_file() else None
            observation = status["observationId"]
            if observation in statuses:
                raise CampaignError(f"observation {observation} is recorded by more than one run")
            statuses[observation] = {
                **status,
                "semanticEligibility": derived.get("semanticEligibility"),
                "comparativeEligibility": comparative_eligibility(raw, expected_revision),
                "runRoot": str(root),
            }
    return statuses


def comparative_eligibility(raw: Mapping[str, Any] | None, expected_revision: str) -> dict[str, str]:
    """Validate comparison provenance without changing native or semantic outcomes.

    A/C use Core's task-owned freshness and revision-consistency projection.
    B uses its pinned source snapshot and per-operation repository revisions.
    Runtime revision is deliberately not compared with the frozen source revision.
    """

    def blocked(reason: str) -> dict[str, str]:
        return {"status": "INELIGIBLE", "reason": reason}

    if not isinstance(raw, Mapping):
        return blocked("RAW_OBSERVATION_MISSING")
    payload = raw.get("rawOutput")
    if not isinstance(payload, Mapping):
        return blocked("RAW_PAYLOAD_MISSING")
    if raw.get("repositoryRevision") != expected_revision:
        return blocked("ENVELOPE_SOURCE_REVISION_MISMATCH")

    treatment = raw.get("treatment")
    if treatment in {"A", "A_DEVLOG_CURRENT", "C", "C_DEVLOG_ENGINEERING_ANALYST"}:
        execution = payload.get("mcpExecution")
        if not isinstance(execution, Mapping):
            return blocked("CORE_EXECUTION_METADATA_MISSING")
        freshness = execution.get("freshness")
        if not isinstance(freshness, Mapping):
            return blocked("CORE_FRESHNESS_MISSING")
        if freshness.get("state") != "FRESH":
            return blocked("CORE_FRESHNESS_NOT_FRESH")
        if freshness.get("revisionConsistency") == "MISMATCH":
            return blocked("CORE_REVISION_MISMATCH")
        if freshness.get("revisionConsistency") != "CONSISTENT":
            return blocked("CORE_REVISION_CONSISTENCY_UNKNOWN")
        scope = execution.get("scope")
        if not isinstance(scope, Mapping):
            result = execution.get("result")
            scope = result.get("scope") if isinstance(result, Mapping) else None
        if not isinstance(scope, Mapping) or not scope.get("resolvedRevision"):
            return blocked("CORE_RESOLVED_REVISION_UNKNOWN")
        if scope.get("resolvedRevision") != expected_revision:
            return blocked("CORE_RESOLVED_REVISION_MISMATCH")
        investigation_trace = payload.get("investigationTrace")
        if not isinstance(investigation_trace, Mapping):
            return blocked("CORE_TRACE_UNKNOWN")
        trace_status = investigation_trace.get("traceStatus")
        if trace_status not in {"COMPLETE", "NO_INVESTIGATION"}:
            return blocked("CORE_TRACE_INCOMPLETE")
        if treatment in {"C", "C_DEVLOG_ENGINEERING_ANALYST"} and trace_status != "COMPLETE":
            return blocked("C_INVESTIGATION_TRACE_MISSING")
        return {"status": "ELIGIBLE", "reason": "CORE_FRESH_AND_REVISION_CONSISTENT"}

    if treatment in {"B", "B_DIRECT_INVESTIGATOR"}:
        source = payload.get("sourceSnapshot")
        if not isinstance(source, Mapping) or not source.get("revision"):
            return blocked("B_SOURCE_REVISION_UNKNOWN")
        if source.get("revision") != expected_revision:
            return blocked("B_SOURCE_REVISION_MISMATCH")
        native = payload.get("nativeOutput")
        native_v4 = native.get("nativeV4Output") if isinstance(native, Mapping) else None
        native_raw = (
            native_v4.get("rawOutput") if isinstance(native_v4, Mapping)
            else native.get("rawOutput") if isinstance(native, Mapping)
            else None
        )
        trace = (
            native_raw.get("toolTrace") if isinstance(native_raw, Mapping)
            else native.get("toolTrace") if isinstance(native, Mapping)
            else None
        )
        if not isinstance(trace, list):
            return blocked("B_TOOL_TRACE_UNKNOWN")
        answer = (
            native_raw.get("finalResponse") if isinstance(native_raw, Mapping)
            else native.get("finalResponse") if isinstance(native, Mapping)
            else native.get("answer") if isinstance(native, Mapping)
            else None
        )
        if answer is None and isinstance(native, Mapping):
            answer = native.get("answer")
        if not trace:
            # A no-tool response is comparable only when the investigator
            # explicitly abstained and made no evidence-backed claims.
            if not isinstance(answer, Mapping) or answer.get("abstention") is not True:
                return blocked("B_EMPTY_TRACE_WITHOUT_ABSTENTION")
            if answer.get("evidence") or answer.get("claims"):
                return blocked("B_EMPTY_TRACE_WITH_CLAIMS")
        for event in trace:
            if not isinstance(event, Mapping):
                return blocked("B_TOOL_TRACE_INVALID")
            revision = event.get("repositoryRevision")
            if not isinstance(revision, str) or not revision:
                return blocked("B_TOOL_REVISION_UNKNOWN")
            if revision != expected_revision:
                return blocked("B_TOOL_REVISION_MISMATCH")
        return {"status": "ELIGIBLE", "reason": "B_SOURCE_AND_TOOLS_PINNED"}

    return blocked("TREATMENT_IDENTITY_UNKNOWN")


def campaign_report(manifest: Mapping[str, Any], run_roots: Iterable[str | Path]) -> dict[str, Any]:
    expected_revision = manifest.get("repositoryRevision")
    if not isinstance(expected_revision, str) or not expected_revision:
        raise CampaignError("campaign manifest repository revision is missing")
    statuses = collect_statuses(run_roots, expected_revision=expected_revision)
    unknown = sorted(set(statuses) - {item["observationId"] for item in manifest["observations"]})
    if unknown:
        raise CampaignError(f"runs contain observations outside the campaign: {', '.join(unknown)}")
    return {
        "campaignId": manifest["manifestId"],
        "manifestVersion": manifest["version"],
        "matrix": assignment_matrix(manifest, statuses),
        "semanticQualityEvaluated": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Aggregate campaign batch runs into the assignment matrix")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--run-root", action="append", dest="run_roots", default=[])
    args = parser.parse_args()
    from .runner import load_manifest

    manifest = load_manifest(Path(args.manifest))
    report = campaign_report(manifest, args.run_roots)
    print(json.dumps({**report, "matrix": {k: v for k, v in report["matrix"].items() if k != "cells"}},
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
