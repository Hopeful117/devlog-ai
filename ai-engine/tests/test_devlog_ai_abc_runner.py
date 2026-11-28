"""Provider-free tests for the minimal Q1 A/B/C evaluation runner."""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest

from evaluations.devlog_ai_abc_runner import (
    DRY_RUN,
    INTEGRATION_SIMULATION,
    LIVE,
    LiveNotAuthorized,
    ManifestValidationError,
    replay_run,
    run,
)
from evaluations.devlog_ai_abc_runner.runner import FixtureTreatmentAdapter, RunResult, _result_payload, load_manifest
from evaluations.devlog_ai_abc_runner.provenance import current_head


ROOT = Path(__file__).parents[1].parent
MANIFEST = ROOT / "docs/evaluation/devlog-ai-abc-first-test-manifest-v1.json"
REPOSITORY = ROOT
OBSERVATIONS = (
    "Q1-A-DEVLOG-CURRENT-r1",
    "Q1-B-DIRECT-INVESTIGATOR-r1",
    "Q1-C-DEVLOG-ENGINEERING-ANALYST-r1",
)
def test_dry_run_executes_three_isolated_observations_and_replays(tmp_path: Path) -> None:
    result = run(
        mode=DRY_RUN,
        manifest_path=MANIFEST,
        output_root=tmp_path / "q1-run",
        repository_root=REPOSITORY,
    )

    assert result.summary["replay"] == "READY"
    assert result.summary["providerCalls"] == 0
    assert result.summary["networkCalls"] == 0
    assert result.summary["acceptabilityCounts"] == {"NOT_EVALUATED": 3}
    assert result.integrity["status"] == "PASS"
    assert replay_run(manifest_path=MANIFEST, run_root=result.run_root)["status"] == "PASS"

    for observation_id in OBSERVATIONS:
        observation_root = result.run_root / "observations" / observation_id
        assert (observation_root / "raw" / "answer.json").is_file()
        assert (observation_root / "derived" / "normalized.json").is_file()
        assert (observation_root / "trace" / "events.json").is_file()
        assert (observation_root / "status.json").is_file()
        derived = json.loads((observation_root / "derived" / "normalized.json").read_text())
        assert derived["observationId"] == observation_id
        assert derived["semanticEligibility"] == "NOT_EVALUATED"
        assert derived["acceptability"]["status"] == "NOT_EVALUATED"


def test_v2_manifest_identity_and_budget_contract_are_validated() -> None:
    manifest = load_manifest(
        ROOT / "docs/evaluation/devlog-ai-abc-first-test-manifest-v2.json"
    )
    assert manifest["manifestId"] == "devlog-ai-abc-first-test-v2"
    assert manifest["version"] == "2.0.0"
    assert manifest["experimentIdentity"] == "devlog-ai-abc-q1-budget-v2"
    assert manifest["budgetContract"]["contract"] == "devlog-ai-q1-technical-budgets-v2"
    assert manifest["technicalBudgets"]["maxReadBytesPerOperation"] == 64_000
    assert "maxReadTokensPerOperation" not in manifest["technicalBudgets"]


def test_v2_manifest_rejects_incoherent_budget_contract_identity(tmp_path: Path) -> None:
    manifest = json.loads(
        (ROOT / "docs/evaluation/devlog-ai-abc-first-test-manifest-v2.json").read_text()
    )
    manifest["budgetContract"]["contract"] = "devlog-ai-q1-technical-budgets-v1"
    candidate = tmp_path / "manifest.json"
    candidate.write_text(json.dumps(manifest))
    with pytest.raises(ManifestValidationError, match="inconsistent"):
        load_manifest(candidate, repository_root=ROOT)


def test_historical_v1_manifest_remains_loadable_with_its_original_budget() -> None:
    historical = load_manifest(MANIFEST)
    assert historical["version"] == "1.1.0"
    assert historical["technicalBudgets"]["maxReadTokensPerOperation"] == 8_000


def test_result_payload_extracts_json_safe_summary_from_run_result(tmp_path: Path) -> None:
    summary = {"status": "PASS", "runRoot": str(tmp_path)}
    result = RunResult(run_root=tmp_path, summary=summary, integrity={"status": "PASS"})

    class EquivalentRunResult:
        def __init__(self) -> None:
            self.summary = summary

    assert _result_payload(result) == summary
    assert _result_payload(EquivalentRunResult()) == summary
    assert _result_payload(summary) == summary


def test_dry_run_preserves_native_contracts_and_selects_a_b_c(tmp_path: Path) -> None:
    result = run(
        mode=DRY_RUN,
        manifest_path=MANIFEST,
        output_root=tmp_path / "q1-run",
        repository_root=REPOSITORY,
    )

    treatments = {}
    for observation_id in OBSERVATIONS:
        path = result.run_root / "observations" / observation_id / "derived" / "normalized.json"
        treatments[observation_id] = json.loads(path.read_text())["treatment"]
    assert treatments == {
        "Q1-A-DEVLOG-CURRENT-r1": "A_DEVLOG_CURRENT",
        "Q1-B-DIRECT-INVESTIGATOR-r1": "B_DIRECT_INVESTIGATOR",
        "Q1-C-DEVLOG-ENGINEERING-ANALYST-r1": "C_DEVLOG_ENGINEERING_ANALYST",
    }


def test_runner_can_select_one_frozen_observation(tmp_path: Path) -> None:
    result = run(
        mode=DRY_RUN,
        manifest_path=MANIFEST,
        output_root=tmp_path / "q1-a-run",
        repository_root=REPOSITORY,
        observation_ids=("Q1-A-DEVLOG-CURRENT-r1",),
    )

    assert [item["observationId"] for item in result.summary["observations"]] == [
        "Q1-A-DEVLOG-CURRENT-r1"
    ]
    assert not (result.run_root / "observations" / "Q1-B-DIRECT-INVESTIGATOR-r1").exists()


def test_invalid_manifest_is_rejected_before_creating_run(tmp_path: Path) -> None:
    value = json.loads(MANIFEST.read_text())
    value["observations"] = value["observations"][:2]
    manifest = tmp_path / "invalid.json"
    manifest.write_text(json.dumps(value))

    with pytest.raises(ManifestValidationError, match="exactly three"):
        run(mode=DRY_RUN, manifest_path=manifest, output_root=tmp_path / "run", repository_root=REPOSITORY)
    assert not (tmp_path / "run").exists()


def test_manifest_with_oracle_payload_is_rejected(tmp_path: Path) -> None:
    value = json.loads(MANIFEST.read_text())
    value["oracle"] = {"requiredClaims": ["must not be supplied"]}
    manifest = tmp_path / "oracle.json"
    manifest.write_text(json.dumps(value))

    with pytest.raises(ManifestValidationError, match="oracle material"):
        run(mode=DRY_RUN, manifest_path=manifest, output_root=tmp_path / "run", repository_root=REPOSITORY)


def test_live_is_rejected_before_loading_or_constructing_any_transport(tmp_path: Path) -> None:
    with pytest.raises(LiveNotAuthorized, match="LIVE_NOT_AUTHORIZED"):
        run(mode=LIVE, manifest_path=MANIFEST, output_root=tmp_path / "run", repository_root=REPOSITORY)
    assert not (tmp_path / "run").exists()


def test_integration_simulation_exercises_all_three_boundaries_without_external_calls(tmp_path: Path) -> None:
    result = run(
        mode=INTEGRATION_SIMULATION,
        manifest_path=MANIFEST,
        output_root=tmp_path / "q1-simulation",
        repository_root=REPOSITORY,
    )

    assert result.summary["integrationStatus"] == "PASS"
    assert result.summary["providerCalls"] == 2
    assert result.summary["externalProviderCalls"] == 0
    assert result.summary["externalNetworkCalls"] == 0
    statuses = {item["condition"]: item for item in result.summary["observations"]}
    assert statuses["A_DEVLOG_CURRENT"]["integrationStatus"] == "PASS"
    assert statuses["B_DIRECT_INVESTIGATOR"]["integrationStatus"] == "PASS"
    assert statuses["C_DEVLOG_ENGINEERING_ANALYST"]["integrationStatus"] == "PASS"
    b_raw = json.loads((result.run_root / "observations" / "Q1-B-DIRECT-INVESTIGATOR-r1" / "raw" / "answer.json").read_text())["rawOutput"]
    assert b_raw["bindingStatus"] == "Q1_B_RUNTIME_INTEGRATION_PASS"
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert b_raw["sourceSnapshot"]["revision"] == manifest["repositoryRevision"]
    assert result.summary["provenance"]["runtimeRevision"] == current_head(REPOSITORY)
    assert result.summary["provenance"]["runtimeRevision"] != b_raw["sourceSnapshot"]["revision"]
    assert b_raw["toolTrace"][0]["executionStatus"] == "EXECUTED_SUCCESS"
    assert b_raw["toolTrace"][0]["repositoryRevision"] == manifest["repositoryRevision"]
    assert b_raw["externalProviderCalls"] == 0
    assert b_raw["externalNetworkCalls"] == 0
    assert (result.run_root / "observations" / "Q1-B-DIRECT-INVESTIGATOR-r1" / "trace" / "events.json").read_text() != "[]"
    assert replay_run(manifest_path=MANIFEST, run_root=result.run_root)["status"] == "PASS"


def test_integration_simulation_artifacts_identify_boundary_doubles(tmp_path: Path) -> None:
    result = run(
        mode=INTEGRATION_SIMULATION,
        manifest_path=MANIFEST,
        output_root=tmp_path / "q1-simulation",
        repository_root=REPOSITORY,
    )

    for observation_id in OBSERVATIONS:
        raw = json.loads((result.run_root / "observations" / observation_id / "raw" / "answer.json").read_text())
        output = raw["rawOutput"]
        assert output["executionMode"] == INTEGRATION_SIMULATION
        assert output["boundaryDouble"]
        assert output["networkCalls"] == 0


def test_integration_simulation_does_not_change_live_gate(tmp_path: Path) -> None:
    with pytest.raises(LiveNotAuthorized, match="LIVE_NOT_AUTHORIZED"):
        run(mode=LIVE, manifest_path=MANIFEST, output_root=tmp_path / "live", repository_root=REPOSITORY)


def test_dry_run_does_not_read_credentials_or_use_network(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LLM_API_KEY", "must-not-be-read")

    def fail_network(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("network access is forbidden in the dry-run")

    monkeypatch.setattr(socket.socket, "connect", fail_network)
    result = run(
        mode=DRY_RUN,
        manifest_path=MANIFEST,
        output_root=tmp_path / "q1-run",
        repository_root=REPOSITORY,
    )
    assert result.summary["providerCalls"] == 0
    assert result.summary["networkCalls"] == 0


def test_existing_run_directory_is_never_overwritten(tmp_path: Path) -> None:
    output = tmp_path / "q1-run"
    run(mode=DRY_RUN, manifest_path=MANIFEST, output_root=output, repository_root=REPOSITORY)
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        run(mode=DRY_RUN, manifest_path=MANIFEST, output_root=output, repository_root=REPOSITORY)


def test_failed_treatment_is_recorded_without_retry(tmp_path: Path) -> None:
    class FailingAdapter:
        condition = "B_DIRECT_INVESTIGATOR"
        live_status = "LIVE_ENTRYPOINT_IDENTIFIED"

        def __init__(self) -> None:
            self.calls = 0

        def execute(self, observation: dict, manifest: dict) -> dict:
            self.calls += 1
            raise RuntimeError("Bearer sk-12345678901234567890 fixture failure")

    failing = FailingAdapter()
    adapters = {
        "A_DEVLOG_CURRENT": FixtureTreatmentAdapter("A_DEVLOG_CURRENT", "LIVE_ENTRYPOINT_IDENTIFIED", lambda: {"executionStatus": "COMPLETED"}),
        "B_DIRECT_INVESTIGATOR": failing,
        "C_DEVLOG_ENGINEERING_ANALYST": FixtureTreatmentAdapter("C_DEVLOG_ENGINEERING_ANALYST", "LIVE_ENTRYPOINT_IDENTIFIED", lambda: {"executionStatus": "COMPLETED"}),
    }
    result = run(mode=DRY_RUN, manifest_path=MANIFEST, output_root=tmp_path / "q1-run", repository_root=REPOSITORY, adapters=adapters)
    assert failing.calls == 1
    status = json.loads((result.run_root / "observations" / "Q1-B-DIRECT-INVESTIGATOR-r1" / "status.json").read_text())
    assert status["technicalStatus"] == "RUNTIME_FAILURE"
    assert status["retryCount"] == 0
    assert status["error"]["message"] == "[REDACTED] fixture failure"
    assert "sk-12345678901234567890" not in (result.run_root / "observations" / "Q1-B-DIRECT-INVESTIGATOR-r1" / "raw" / "answer.json").read_text()


def test_oracle_material_is_not_present_in_run_artifacts(tmp_path: Path) -> None:
    result = run(mode=DRY_RUN, manifest_path=MANIFEST, output_root=tmp_path / "q1-run", repository_root=REPOSITORY)
    treatment_files = [
        path
        for path in result.run_root.rglob("*.json")
        if path.name != "manifest.json"
    ]
    content = "".join(path.read_text() for path in treatment_files)
    assert "requiredClaims" not in content
    assert "requiredEvidenceReferences" not in content


def test_summary_status_names_the_executed_mode() -> None:
    from evaluations.devlog_ai_abc_runner.runner import _summary_status

    completed = [{"technicalStatus": "COMPLETED"}] * 3
    partial = [{"technicalStatus": "COMPLETED"}, {"technicalStatus": "RUNTIME_FAILURE"}]

    assert _summary_status(LIVE, completed, False) == "Q1_LIVE_EXECUTION_COMPLETED"
    assert _summary_status(LIVE, partial, False) == "Q1_LIVE_EXECUTION_PARTIAL"
    assert _summary_status(INTEGRATION_SIMULATION, completed, True) == "Q1_INTEGRATION_SIMULATION_PASS"
    assert _summary_status(INTEGRATION_SIMULATION, partial, False) == "Q1_INTEGRATION_SIMULATION_PARTIAL"
    assert _summary_status(DRY_RUN, completed, False) == "Q1_RUNNER_DRY_RUN_READY"
