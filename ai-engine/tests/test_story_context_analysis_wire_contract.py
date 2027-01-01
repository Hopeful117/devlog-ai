import json
import hashlib
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pytest
from openai.lib._parsing import type_to_response_format_param
from pydantic import ValidationError

from app.prompts.story_context_analysis import StoryContextAnalysisPromptBuilder
import app.services.story_context_analysis_generation_service as generation_module
from app.providers.chatgpt import ChatGptProviderError
from app.schemas.story_context_analysis import (
    ClaimSupport,
    ClaimSupportStatus,
    GroundingMetadata,
    ImplementationPreparation,
    ProviderStoryContextAnalysisResult,
    StoryContextAnalysisResult,
    provider_result_to_internal,
)
from app.schemas.ai_task import PromptRequest
from app.schemas.interaction_trace import AiInteractionTrace
from evaluations.loader import (
    ArtifactValidationError,
    load_replay,
    load_scenario as _load_scenario,
)


def load_scenario(scenario_id: str):
    return _load_scenario(scenario_id, verify_current_contract=False)


def _result() -> StoryContextAnalysisResult:
    return StoryContextAnalysisResult.model_validate({
        "objectiveUnderstanding": {
            "grounding": {
                "evidenceReferences": [],
                "classification": "RECOMMENDATION",
                "grounded": False,
            }
        },
        "confidence": {"level": "HIGH", "rationale": "bounded"},
        "provenance": {
            "contextDigest": "a" * 64,
            "promptVersion": "prompt-v1",
            "provider": "openai",
            "modelIdentifier": "gpt-5.6-luna",
            "promptContentDigest": "b" * 64,
            "intentId": "engineering-story-context-analysis",
            "intentVersion": "v1",
        },
        "outputClassification": {
            "entries": [{
                "findingReference": "objectiveUnderstanding",
                "classification": "RECOMMENDATION",
                "grounded": False,
                "rationale": "bounded",
            }]
        },
    })


def test_implementation_preparation_rejects_cited_evidence_from_another_file(monkeypatch):
    service = _service(monkeypatch, None, _Callback())
    result = _result().model_copy(update={
        "implementation_preparation": ImplementationPreparation.model_validate({
            "affectedFiles": [{
                "path": "backend/src/Target.java",
                "reason": "The cited evidence is unrelated",
                "evidenceReferences": [{"reference": "R1", "resource": "docs/architecture.md"}],
            }]
        })
    })
    contract = {
        "groundingContractVersion": "story-context-grounding/v1",
        "allowedGroundingReferences": [{
            "type": "REPOSITORY_EVIDENCE", "scope": "PROJECT_REVISION",
            "project": "devlog", "revision": "revision-1", "ref": "R1",
            "coreReference": "R1", "taskReference": "R1",
            "resource": "docs/architecture.md",
        }],
    }

    with pytest.raises(
        generation_module.StoryContextAnalysisGroundingError,
        match="Affected file is not supported by cited evidence",
    ):
        service._validate_output(result, {}, contract)


def test_implementation_preparation_accepts_exact_authorized_resource(monkeypatch):
    service = _service(monkeypatch, None, _Callback())
    result = _result().model_copy(update={
        "implementation_preparation": ImplementationPreparation.model_validate({
            "affectedFiles": [{
                "path": "backend/src/Target.java",
                "reason": "The file is directly evidenced",
                "evidenceReferences": [{"reference": "R1"}],
            }]
        })
    })
    contract = {
        "groundingContractVersion": "story-context-grounding/v1",
        "allowedGroundingReferences": [{
            "type": "REPOSITORY_EVIDENCE", "scope": "PROJECT_REVISION",
            "project": "devlog", "revision": "revision-1", "ref": "R1",
            "coreReference": "R1", "taskReference": "R1",
            "resource": "backend/src/Target.java",
        }],
    }

    service._validate_output(result, {}, contract)


def test_claim_support_reference_must_be_in_core_allow_list(monkeypatch):
    service = _service(monkeypatch, None, _Callback())
    grounding = GroundingMetadata.model_validate({
        "evidenceReferences": [],
        "classification": "RECOMMENDATION",
        "grounded": False,
        "claimSupport": [{
            "claim": "A proposition with a fabricated reference.",
            "classification": "FACTUAL_EXTRACTION",
            "evidenceReferences": [{"reference": "R2"}],
            "status": "SUPPORTED",
            "qualification": None,
        }],
    })
    result = _result().model_copy(update={
        "objective_understanding": _result().objective_understanding.model_copy(
            update={"grounding": grounding}
        )
    })
    contract = {
        "groundingContractVersion": "story-context-grounding/v1",
        "allowedGroundingReferences": [{
            "type": "REPOSITORY_EVIDENCE", "scope": "PROJECT_REVISION",
            "project": "devlog", "revision": "revision-1", "ref": "R1",
            "coreReference": "R1", "taskReference": "R1",
            "resource": "docs/overview.md",
        }],
    }

    with pytest.raises(
        generation_module.StoryContextAnalysisUnknownReferenceError,
        match="Claim support for objectiveUnderstanding references unknown evidence",
    ):
        service._validate_output(result, {}, contract)


def test_explanatory_analysis_accepts_empty_implementation_preparation(monkeypatch):
    service = _service(monkeypatch, None, _Callback())
    result = _result().model_copy(update={
        "objective_understanding": _result().objective_understanding.model_copy(update={
            "summary": "The documented component handles configuration loading.",
            "grounding": GroundingMetadata.model_validate({
                "evidenceReferences": [{"reference": "R1"}],
                "classification": "FACTUAL_EXTRACTION",
                "grounded": True,
                "relationType": "EXPLICIT",
            }),
        }),
        "output_classification": _result().output_classification.model_copy(update={
            "entries": [_result().output_classification.entries[0].model_copy(update={
                "classification": "FACTUAL_EXTRACTION",
                "grounded": True,
            })]
        }),
        # Omitted in provider output: the schema supplies empty arrays.
    })
    contract = {
        "groundingContractVersion": "story-context-grounding/v1",
        "allowedGroundingReferences": [{
            "type": "REPOSITORY_EVIDENCE", "scope": "PROJECT_REVISION",
            "project": "devlog", "revision": "revision-1", "ref": "R1",
            "coreReference": "R1", "taskReference": "R1",
            "resource": "docs/overview.md",
        }],
    }

    assert result.implementation_preparation.affected_files == []
    service._validate_output(result, {}, contract)


def test_available_but_uncited_evidence_does_not_support_affected_file(monkeypatch):
    service = _service(monkeypatch, None, _Callback())
    result = _result().model_copy(update={
        "implementation_preparation": ImplementationPreparation.model_validate({
            "affectedFiles": [{
                "path": "backend/src/Target.java",
                "reason": "Evidence exists in the contract but is not cited",
                "evidenceReferences": [],
            }]
        })
    })
    contract = {
        "groundingContractVersion": "story-context-grounding/v1",
        "allowedGroundingReferences": [{
            "type": "REPOSITORY_EVIDENCE", "scope": "PROJECT_REVISION",
            "project": "devlog", "revision": "revision-1", "ref": "R1",
            "coreReference": "R1", "taskReference": "R1",
            "resource": "backend/src/Target.java",
        }],
    }

    with pytest.raises(generation_module.StoryContextAnalysisMissingEvidenceError):
        service._validate_output(result, {}, contract)


def test_prompt_distinguishes_explanatory_files_from_affected_files():
    scenario_path = Path(__file__).parents[1] / "evaluations/scenarios/engineering-story-context-analysis-v1/scenario.json"
    request = PromptRequest.model_validate(json.loads(scenario_path.read_text())["promptRequest"])
    prompt = StoryContextAnalysisPromptBuilder().build(request)

    assert "For a purely explanatory question" in prompt.user_message
    assert "files actually expected to change" in prompt.user_message
    assert "exact file" in prompt.user_message


def test_core_callback_serializes_confidence_as_canonical_enum_string():
    payload = _result().model_dump(by_alias=True, mode="json")

    assert payload["confidence"] == "HIGH"
    assert payload["outputClassification"] == {
        "entries": [{
            "findingReference": "objectiveUnderstanding",
            "classification": "RECOMMENDATION",
            "grounded": False,
            "rationale": "bounded",
        }]
    }


def test_objective_understanding_preserves_explicit_grounding():
    objective = _result().objective_understanding.model_copy(
        update={
            "grounding": GroundingMetadata.model_validate({
                "evidenceReferences": [{"reference": "docker-compose.yml"}],
                "classification": "FACTUAL_EXTRACTION",
                "grounded": True,
            })
        }
    )
    result = _result().model_copy(update={"objective_understanding": objective})

    grounding = result.model_dump(by_alias=True, mode="json")["objectiveUnderstanding"]["grounding"]
    assert grounding["evidenceReferences"][0]["reference"] == "docker-compose.yml"
    assert grounding["classification"] == "FACTUAL_EXTRACTION"
    assert grounding["grounded"] is True
    assert grounding["claimSupport"] == []


@pytest.mark.parametrize(
    ("status", "references", "qualification"),
    [
        ("SUPPORTED", [{"reference": "R1"}], None),
        ("PARTIALLY_SUPPORTED", [{"reference": "R1"}], "The remaining scope is unestablished."),
        ("NOT_ESTABLISHED", [], "The authorized context does not establish support."),
        ("CONTRADICTED", [{"reference": "R1"}], "The evidence conflicts with the proposition."),
    ],
)
def test_claim_support_accepts_each_status_contract(status, references, qualification):
    support = ClaimSupport.model_validate({
        "claim": "A bounded proposition.",
        "classification": "FACTUAL_EXTRACTION",
        "evidenceReferences": references,
        "status": status,
        "qualification": qualification,
    })

    assert support.status.value == status


@pytest.mark.parametrize(
    ("status", "references", "qualification"),
    [
        ("SUPPORTED", [], None),
        ("PARTIALLY_SUPPORTED", [], "Partial."),
        ("CONTRADICTED", [], "Conflict."),
        ("PARTIALLY_SUPPORTED", [{"reference": "R1"}], " "),
        ("NOT_ESTABLISHED", [], None),
        ("CONTRADICTED", [{"reference": "R1"}], ""),
    ],
)
def test_claim_support_rejects_status_reference_and_qualification_violations(
    status, references, qualification
):
    with pytest.raises(ValidationError):
        ClaimSupport.model_validate({
            "claim": "A bounded proposition.",
            "classification": "FACTUAL_EXTRACTION",
            "evidenceReferences": references,
            "status": status,
            "qualification": qualification,
        })


def test_legacy_grounding_without_claim_support_normalizes_to_empty_list():
    grounding = GroundingMetadata.model_validate({
        "evidenceReferences": [{"reference": "R1"}],
        "classification": "FACTUAL_EXTRACTION",
        "grounded": True,
    })

    assert grounding.claim_support == []
    assert grounding.model_dump(by_alias=True)["claimSupport"] == []


def test_strict_provider_schema_requires_claim_support_array():
    schema = ProviderStoryContextAnalysisResult.model_json_schema(by_alias=True)
    grounding_schema = schema["$defs"]["GroundingMetadata"]
    claim_schema = schema["$defs"]["ClaimSupport"]

    assert "claimSupport" in grounding_schema["required"]
    assert set(claim_schema["required"]) == {
        "claim",
        "classification",
        "evidenceReferences",
        "status",
        "qualification",
    }


def test_archived_replay_keeps_its_original_capture_digests():
    scenario = load_scenario("engineering-story-context-analysis-v1")
    replay = load_replay(scenario)

    assert replay.capture.prompt_content_digest == scenario.reproducibility.prompt_content_digest
    assert replay.capture.schema_digest == scenario.reproducibility.schema_digest


def test_archived_scenario_cannot_be_used_as_current_contract_without_explicit_replay_mode():
    with pytest.raises(ArtifactValidationError, match="promptContentDigest|schemaDigest"):
        _load_scenario("engineering-story-context-analysis-v1")


def test_captured_historical_replay_cannot_bypass_claim_support_contract(tmp_path: Path):
    scenario_id = "engineering-story-context-analysis-v1"
    source_dir = Path(__file__).parents[1] / "evaluations" / "scenarios" / scenario_id
    replay_data = json.loads((source_dir / "replay.json").read_text(encoding="utf-8"))
    replay_data["output"]["analysisResult"]["objectiveUnderstanding"]["grounding"][
        "claimSupport"
    ] = [{
        "claim": "A fabricated supported proposition.",
        "classification": "FACTUAL_EXTRACTION",
        "evidenceReferences": [],
        "status": "SUPPORTED",
        "qualification": None,
    }]
    scenario_dir = tmp_path / scenario_id
    scenario_dir.mkdir()
    (scenario_dir / "scenario.json").write_bytes((source_dir / "scenario.json").read_bytes())
    (scenario_dir / "replay.json").write_text(json.dumps(replay_data), encoding="utf-8")

    historical_scenario = _load_scenario(
        scenario_id, tmp_path, verify_current_contract=False
    )
    with pytest.raises(
        ArtifactValidationError, match="SUPPORTED requires evidenceReferences"
    ) as error:
        load_replay(historical_scenario, tmp_path)

    assert error.value.output_contract_invalid is True


def test_provider_to_internal_callback_mapping_preserves_claim_support():
    payload = _provider_payload("HIGH")
    payload["objectiveUnderstanding"]["grounding"]["claimSupport"] = [{
        "claim": "The authorized context establishes a bounded proposition.",
        "classification": "FACTUAL_EXTRACTION",
        "evidenceReferences": [{"reference": "R1"}],
        "status": "SUPPORTED",
        "qualification": None,
    }, {
        "claim": "A separate proposition remains only partially established.",
        "classification": "AI_INTERPRETATION",
        "evidenceReferences": [{"reference": "R2"}],
        "status": "PARTIALLY_SUPPORTED",
        "qualification": "The second source does not establish the complete proposition.",
    }, {
        "claim": "The proposition relies jointly on two complementary sources.",
        "classification": "AI_INTERPRETATION",
        "evidenceReferences": [{"reference": "R1"}, {"reference": "R2"}],
        "status": "SUPPORTED",
        "qualification": None,
    }, {
        "claim": "A separate material subclaim is not established.",
        "classification": "AI_INTERPRETATION",
        "evidenceReferences": [],
        "status": "NOT_ESTABLISHED",
        "qualification": "The authorized context does not establish the subclaim.",
    }, {
        "claim": "The sources provide conflicting accounts.",
        "classification": "AI_INTERPRETATION",
        "evidenceReferences": [{"reference": "R1"}, {"reference": "R2"}],
        "status": "CONTRADICTED",
        "qualification": "Both source references are retained without choosing a winner.",
    }]
    provider_result = ProviderStoryContextAnalysisResult.model_validate(payload)

    callback_result = provider_result_to_internal(provider_result)
    serialized = callback_result.model_dump(mode="json", by_alias=True)

    claims = serialized["objectiveUnderstanding"]["grounding"]["claimSupport"]
    assert claims[0] == {
        "claim": "The authorized context establishes a bounded proposition.",
        "classification": "FACTUAL_EXTRACTION",
        "evidenceReferences": [{"reference": "R1", "resource": None, "role": None}],
        "status": "SUPPORTED",
        "qualification": None,
    }
    assert claims[1] == {
        "claim": "A separate proposition remains only partially established.",
        "classification": "AI_INTERPRETATION",
        "evidenceReferences": [{"reference": "R2", "resource": None, "role": None}],
        "status": "PARTIALLY_SUPPORTED",
        "qualification": "The second source does not establish the complete proposition.",
    }
    assert claims[2]["evidenceReferences"] == [
        {"reference": "R1", "resource": None, "role": None},
        {"reference": "R2", "resource": None, "role": None},
    ]
    assert claims[2]["status"] == "SUPPORTED"
    assert claims[3] == {
        "claim": "A separate material subclaim is not established.",
        "classification": "AI_INTERPRETATION",
        "evidenceReferences": [],
        "status": "NOT_ESTABLISHED",
        "qualification": "The authorized context does not establish the subclaim.",
    }
    assert claims[4] == {
        "claim": "The sources provide conflicting accounts.",
        "classification": "AI_INTERPRETATION",
        "evidenceReferences": [
            {"reference": "R1", "resource": None, "role": None},
            {"reference": "R2", "resource": None, "role": None},
        ],
        "status": "CONTRADICTED",
        "qualification": "Both source references are retained without choosing a winner.",
    }


def test_python_keeps_confidence_rationale_internally():
    assert _result().confidence.level == "HIGH"
    assert _result().confidence.rationale == "bounded"


def _provider_payload(confidence: str) -> dict:
    payload = _result().model_dump(by_alias=True, mode="json")
    payload["confidence"] = confidence
    return payload


def test_production_provider_schema_uses_strict_scalar_confidence():
    response_format = type_to_response_format_param(ProviderStoryContextAnalysisResult)
    schema = response_format["json_schema"]
    confidence = schema["schema"]["properties"]["confidence"]

    assert schema["strict"] is True
    assert confidence == {"enum": ["HIGH", "MEDIUM", "LOW"], "title": "Confidence", "type": "string"}


@pytest.mark.parametrize("level", ["HIGH", "MEDIUM", "LOW"])
def test_provider_result_adapts_raw_scalar_to_internal_confidence(level: str):
    provider_result = ProviderStoryContextAnalysisResult.model_validate(_provider_payload(level))

    internal = provider_result_to_internal(provider_result)

    assert internal.confidence.level == level
    assert internal.confidence.rationale == ""
    assert internal.model_dump(by_alias=True, mode="json")["confidence"] == level


def test_provider_result_rejects_unsupported_confidence():
    with pytest.raises(ValidationError):
        ProviderStoryContextAnalysisResult.model_validate(_provider_payload("VERY_HIGH"))


def test_story_context_prompt_and_retry_use_provider_confidence_shape():
    request = load_scenario("engineering-story-context-analysis-v1").prompt_request
    prompt = StoryContextAnalysisPromptBuilder().build(request)

    assert '"confidence":{"enum":["HIGH","MEDIUM","LOW"]' in prompt.user_message
    assert "confidence must be exactly one scalar value" in prompt.user_message

    retry = StoryContextAnalysisPromptBuilder().corrective_retry(
        prompt, ValueError("confidence must be a scalar enum")
    )
    assert "confidence must remain a scalar HIGH, MEDIUM, or LOW value" in retry.user_message


def test_interaction_trace_accepts_bounded_failure_code():
    trace = AiInteractionTrace.model_validate({
        "id": "00000000-0000-0000-0000-000000000001",
        "attempt": 1,
        "interactionType": "INITIAL_GENERATION",
        "traceLevel": "NORMAL",
        "provider": "mock",
        "modelIdentifier": "test-model",
        "intent": "engineering-story-context-analysis",
        "intentVersion": "v1",
        "promptVersion": "prompt-v1",
        "startedAt": "2026-01-01T00:00:00Z",
        "completedAt": "2026-01-01T00:00:01Z",
        "durationMs": 1000,
        "validationStatus": "VALIDATION_FAILED",
        "failureCategory": "GROUNDING_ERROR",
        "failureCode": "GROUNDING_REQUESTED_FILE_SCOPE",
        "selectedKnowledgeFingerprint": "a" * 64,
        "promptFingerprint": "b" * 64,
        "selectedFactCount": 0,
        "selectedObservationCount": 0,
        "selectedInsightCount": 0,
        "selectedEngineeringEventCount": 0,
        "groundingFingerprint": "c" * 64,
    })

    assert trace.failure_code == "GROUNDING_REQUESTED_FILE_SCOPE"


def test_interaction_trace_serializes_validation_diagnostics_for_core_callback():
    trace = AiInteractionTrace.model_validate({
        "id": "00000000-0000-0000-0000-000000000002",
        "attempt": 1,
        "interactionType": "INITIAL_GENERATION",
        "traceLevel": "NORMAL",
        "provider": "mock",
        "modelIdentifier": "test-model",
        "intent": "engineering-story-context-analysis",
        "intentVersion": "v1",
        "promptVersion": "prompt-v1",
        "startedAt": "2026-01-01T00:00:00Z",
        "completedAt": "2026-01-01T00:00:01Z",
        "durationMs": 1000,
        "validationStatus": "VALIDATION_FAILED",
        "failureCategory": "STRUCTURAL_CONTRACT_ERROR",
        "failureCode": "STRUCTURAL_CONTRACT_ERROR",
        "selectedKnowledgeFingerprint": "a" * 64,
        "promptFingerprint": "b" * 64,
        "selectedFactCount": 0,
        "selectedObservationCount": 0,
        "selectedInsightCount": 0,
        "selectedEngineeringEventCount": 0,
        "groundingFingerprint": "c" * 64,
        "validationDiagnostics": "outputClassification disagrees with grounding",
    })

    payload = trace.model_dump(by_alias=True, mode="json", exclude_none=True)

    assert payload["validationDiagnostics"] == "outputClassification disagrees with grounding"


@pytest.mark.asyncio
async def test_production_generation_uses_provider_model_before_adapting(monkeypatch):
    captured = {}

    class FakeTraces:
        def __init__(self, provider, submission):
            self.traces = []

        async def generate_and_validate(self, prompt, response_model, validator):
            captured["response_model"] = response_model
            provider_result = response_model.model_validate(_provider_payload("HIGH"))
            validator(provider_result)
            return provider_result

    monkeypatch.setattr(generation_module, "InteractionTraceCollector", FakeTraces)
    service = generation_module.StoryContextAnalysisGenerationService.__new__(
        generation_module.StoryContextAnalysisGenerationService
    )
    service._provider = object()
    output = await service._generate_and_validate(object(), {}, {"groundingContractVersion": "story-context-grounding/v1", "allowedGroundingReferences": []}, FakeTraces(None, None))

    assert captured["response_model"] is ProviderStoryContextAnalysisResult
    assert output.confidence.level == "HIGH"
    assert output.confidence.rationale == ""


class _ServiceTraces:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = 0
        self.retry_reasons = []
        self.traces = []
        self.prompts = []

    def retry(self, reason):
        self.retry_reasons.append(reason)

    async def generate_and_validate(self, prompt, response_model, validator):
        self.calls += 1
        self.prompts.append(prompt.user_message)
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        provider_result = response_model.model_validate(response)
        validator(provider_result)
        return provider_result


class _Callback:
    def __init__(self):
        self.results = []

    async def send_result(self, ai_task_id, correlation_id, result):
        self.results.append(result)
        return None


def _service(monkeypatch, traces, callback):
    monkeypatch.setattr(generation_module, "InteractionTraceCollector", lambda provider, submission: traces)
    service = generation_module.StoryContextAnalysisGenerationService(
        provider=SimpleNamespace(provider_name="mock", model_identifier="test-model"),
        prompt_builder=StoryContextAnalysisPromptBuilder(),
        callback_client=callback,
    )
    return service


def _investigation_request():
    scenario_path = Path(__file__).parents[1] / "evaluations/scenarios/engineering-story-context-analysis-v1/scenario.json"
    request = PromptRequest.model_validate(json.loads(scenario_path.read_text())["promptRequest"])
    return request.model_copy(update={
        "metadata": {
            **request.metadata,
            "investigation": {
                "initialized": True,
                "protocolVersion": "story-context-agent-protocol/v2",
                "executionId": str(request.ai_task_id),
                "parentTaskId": str(request.ai_task_id),
                "scope": {
                    "projectSlug": "devlog", "revision": "revision-1",
                    "allowedPathPrefixes": ["backend"],
                },
                "budget": {"maximumSteps": 2, "maximumRetrievalCalls": 2,
                           "maximumEvidenceItems": 10, "maximumBytes": 64000,
                           "maximumTokens": 8000, "maximumElapsedMillis": 60000,
                           "maximumProviderOutputTokens": 4000},
            },
        },
        "grounding_contract": {
            "groundingContractVersion": "story-context-grounding/v1",
            "allowedGroundingReferences": [],
            "causalAnswerRequired": False,
        },
        "allowed_parameters": {"maxOutputTokens": 4096},
    })


def _investigation_plan(task_id):
    return {
        "phase": "PLAN",
        "plan": {
            "protocolVersion": "story-context-agent-protocol/v2",
            "planId": "plan-1",
            "executionId": str(task_id),
            "parentTaskId": str(task_id),
            "scope": {"projectSlug": "devlog", "revision": "revision-1", "allowedPathPrefixes": ["backend"]},
            "budget": {
                "maximumSteps": 2, "maximumRetrievalCalls": 2, "maximumEvidenceItems": 10,
                "maximumBytes": 64000, "maximumTokens": 8000, "maximumElapsedMillis": 60000,
                "maximumProviderOutputTokens": 4000,
            },
            "actions": [{
                "kind": "SEARCH_EVIDENCE", "actionId": "action-1", "projectSlug": "devlog",
                "revision": "revision-1", "purpose": "find evidence", "query": "validator",
                "pathPrefix": "backend", "resultLimit": 1, "maximumBytes": 1000, "maximumTokens": 250,
            }],
        },
    }


def _final_decision():
    return {"phase": "FINAL", "stopReason": "SUFFICIENT_EVIDENCE", "result": _provider_payload("HIGH")}


class _InvestigationCallback(_Callback):
    def __init__(self, action_result):
        super().__init__()
        self.action_result = action_result
        self.actions = []

    async def execute_investigation_action(self, ai_task_id, correlation_id, action):
        self.actions.append(action)
        result = dict(self.action_result)
        result.setdefault("protocolVersion", action.get("protocolVersion", "story-context-agent-protocol/v2"))
        result.setdefault("executionId", action.get("executionId"))
        result.setdefault("parentTaskId", action.get("parentTaskId"))
        result.setdefault("kind", action.get("kind"))
        result.setdefault("projectSlug", action.get("projectSlug"))
        result.setdefault("revision", action.get("revision"))
        contract = result.setdefault("groundingContract", {
            "groundingContractVersion": "story-context-grounding/v1",
            "allowedGroundingReferences": [],
            "causalAnswerRequired": False,
        })
        result.setdefault("groundingDigest", hashlib.sha256(
            json.dumps(contract, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest())
        return {"result": result}


class _MeasuredServiceTraces(_ServiceTraces):
    """Provider-free collector double that preserves measured failed turns."""

    def __init__(self, responses, output_tokens):
        super().__init__(responses)
        self._output_tokens = iter(output_tokens)
        self._accounted = 0

    async def generate_and_validate(self, prompt, response_model, validator):
        from datetime import datetime, timezone

        from app.schemas.interaction_trace import AiInteractionTrace

        output_tokens = next(self._output_tokens)
        status = "SUCCEEDED"
        error = None
        try:
            return await super().generate_and_validate(prompt, response_model, validator)
        except Exception as exc:
            status = "VALIDATION_FAILED"
            error = exc
            raise
        finally:
            now = datetime.now(timezone.utc)
            self.traces.append(AiInteractionTrace.model_validate({
                "id": str(UUID(int=self.calls)),
                "attempt": self.calls,
                "interactionType": "INITIAL_GENERATION" if self.calls == 1 else "CORRECTIVE_RETRY",
                "traceLevel": "NORMAL",
                "provider": "mock",
                "modelIdentifier": "scripted-investigation",
                "intent": "engineering-story-context-analysis",
                "intentVersion": "v1",
                "promptVersion": "story-context-investigation-prompt-v2",
                "startedAt": now.isoformat(),
                "completedAt": now.isoformat(),
                "durationMs": 1,
                "validationStatus": status,
                "failureCategory": "GROUNDING_ERROR" if error else None,
                "failureCode": getattr(error, "failure_code", None) if error else None,
                "selectedKnowledgeFingerprint": "a" * 64,
                "promptFingerprint": hashlib.sha256(prompt.user_message.encode()).hexdigest(),
                "selectedFactCount": 0,
                "selectedObservationCount": 0,
                "selectedInsightCount": 0,
                "selectedEngineeringEventCount": 0,
                "groundingFingerprint": "b" * 64,
                "inputTokens": 500,
                "outputTokens": output_tokens,
                "totalTokens": 500 + output_tokens,
                "executionPhase": "VALIDATION",
                "measurementUnit": "tokens",
                "measurementStatus": "EXACT",
            }))

    def provider_accounting_delta(self):
        pending = self.traces[self._accounted:]
        return len(pending), sum(trace.duration_ms for trace in pending), sum(
            trace.output_tokens for trace in pending
        )

    def account_provider_generations(self, count):
        self._accounted += count

    @property
    def provider_output_tokens(self):
        return sum(trace.output_tokens for trace in self.traces)


@pytest.mark.asyncio
async def test_generation_retries_grounding_failure_once_and_completes(monkeypatch):
    request = load_scenario("engineering-story-context-analysis-v1").prompt_request.model_copy(update={
        "grounding_contract": {
            "groundingContractVersion": "story-context-grounding/v1",
            "allowedGroundingReferences": [], "causalAnswerRequired": False,
        }
    })
    traces = _ServiceTraces([
        generation_module.StoryContextAnalysisUnknownReferenceError("unknown reference"),
        _provider_payload("HIGH"),
    ])
    callback = _Callback()
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-000000000002"))

    assert traces.calls == 2
    assert len(traces.retry_reasons) == 1
    assert callback.results[0].status.value == "COMPLETED"


@pytest.mark.asyncio
async def test_initialized_investigation_executes_one_action_and_returns_final(monkeypatch):
    request = _investigation_request()
    traces = _ServiceTraces([
        _investigation_plan(request.ai_task_id),
        _final_decision(),
    ])
    callback = _InvestigationCallback({"actionId": "action-1", "outcome": "RESULTS", "evidence": []})
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-000000000005"))

    assert len(callback.actions) == 1
    assert callback.actions[0]["kind"] == "SEARCH_EVIDENCE"
    assert callback.actions[0]["limits"] == {"resultLimit": 1, "maximumBytes": 1000, "maximumTokens": 250}
    assert '"actionId":"action-1"' in traces.prompts[1]
    assert callback.results[0].status.value == "COMPLETED"
    assert callback.results[0].investigation_stop_reason.value == "SUFFICIENT_EVIDENCE"
    protocol = callback.results[0].investigation_protocol
    assert protocol.contract_version == "story-context-investigation-trace/v1"
    assert protocol.ai_task_id == request.ai_task_id
    assert protocol.correlation_id == request.correlation_id
    assert [event.event_type for event in protocol.events] == [
        "PLAN", "ACTION_DISPATCHED", "FINAL",
    ]
    assert protocol.events[1].action_id == "action-1"
    assert protocol.events[1].capability == "SEARCH_EVIDENCE"
    assert protocol.events[-1].stop_reason.value == "SUFFICIENT_EVIDENCE"
    assert all(not hasattr(event, "query") for event in protocol.events)


@pytest.mark.asyncio
async def test_provider_free_investigation_retries_grounding_and_finishes_within_cumulative_budget(monkeypatch):
    import copy

    request = _investigation_request()
    request.metadata["groundingDigest"] = "c" * 64
    submitted_knowledge = copy.deepcopy(request.selected_knowledge)
    submitted_investigation = copy.deepcopy(request.metadata["investigation"])
    reference = "retrieved:backend/StoryContext.java@revision-1"
    contract = {
        "groundingContractVersion": "story-context-grounding/v1",
        "allowedGroundingReferences": [{
            "type": "REPOSITORY_EVIDENCE",
            "ref": reference,
            "coreReference": reference,
            "taskReference": reference,
            "scope": "PROJECT_REVISION",
            "project": "devlog",
            "revision": "revision-1",
            "provenance": {"sourceType": "REPOSITORY", "repositoryLocation": "backend/StoryContext.java"},
            "resource": "backend/StoryContext.java",
            "trust": "TECHNICAL_EVIDENCE",
            "citable": True,
        }],
        "causalAnswerRequired": False,
    }
    evidence = {
        "reference": reference,
        "path": "backend/StoryContext.java",
        "revision": "revision-1",
        "summary": "Core validates and persists the callback.",
        "content": "The callback is validated before persistence.",
        "citable": True,
    }
    callback = _InvestigationCallback({
        "actionId": "action-1",
        "outcome": "RESULTS",
        "evidence": [evidence],
        "groundingContract": contract,
        "groundingDigest": hashlib.sha256(
            json.dumps(contract, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest(),
    })
    invalid_final = _final_decision()
    invalid_final["result"]["implementationPreparation"] = {
        "affectedFiles": [{
            "path": "backend/Unrelated.java",
            "reason": "The cited reference belongs to another file.",
            "evidenceReferences": [{"reference": "R1"}],
        }],
        "constraints": [],
        "testPlan": [],
    }
    valid_final = _final_decision()
    valid_final["result"]["objectiveUnderstanding"] = {
        "summary": "Core validates and persists the investigation callback.",
        "keyDomains": ["validation", "persistence"],
        "primaryTechnologies": ["Java"],
        "architecturalPatterns": ["Core authority"],
        "grounding": {
            "evidenceReferences": [{"reference": "R1"}],
            "classification": "FACTUAL_EXTRACTION",
            "grounded": True,
        },
    }
    valid_final["result"]["outputClassification"] = {"entries": [{
        "findingReference": "objectiveUnderstanding",
        "classification": "FACTUAL_EXTRACTION",
        "grounded": True,
        "rationale": "Supported by dynamically retrieved Core evidence.",
    }]}
    valid_final["result"]["implementationPreparation"] = {
        "affectedFiles": [{
            "path": "backend/StoryContext.java",
            "reason": "This exact file was retrieved during the investigation.",
            "evidenceReferences": [{"reference": "R1"}],
        }],
        "constraints": [],
        "testPlan": [],
    }
    traces = _MeasuredServiceTraces(
        [_investigation_plan(request.ai_task_id), invalid_final, valid_final],
        [100, 3000, 700],
    )
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-0000000000f1"))

    assert len(callback.actions) == 1
    assert callback.results[0].status.value == "COMPLETED"
    assert callback.results[0].investigation_provider_generation_count == 3
    assert callback.results[0].investigation_provider_output_tokens == 3800
    assert [trace.output_tokens for trace in callback.results[0].interaction_traces] == [100, 3000, 700]
    assert callback.results[0].analysis_result.objective_understanding.grounding.evidence_references[0].reference == reference
    assert callback.results[0].analysis_result.implementation_preparation.affected_files[0].path == "backend/StoryContext.java"
    assert "R1 = " + reference in traces.prompts[1]
    assert "Affected file is not supported by cited evidence: backend/Unrelated.java" in traces.prompts[2]
    assert "This generation is capped at 900" in traces.prompts[2]
    assert request.selected_knowledge == submitted_knowledge
    assert request.metadata["investigation"] == submitted_investigation
    assert request.metadata["groundingDigest"] == "c" * 64


@pytest.mark.asyncio
async def test_chatgpt_invalid_plan_retains_usage_and_is_eligible_for_bounded_retry(monkeypatch):
    """Reproduce the adapter/collector boundary that caused the production callback rejection."""
    from app.providers.chatgpt import OpenAiChatGptProvider
    from app.services.interaction_trace import InteractionTraceCollector
    from app.schemas.story_context_investigation import InvestigationDecisionResponse
    from app.schemas.story_context_investigation import InvestigationDecisionResponse

    class Resolver:
        def resolve_for_task(self, task_id, provider):
            return SimpleNamespace(
                access_token="fixture-token",
                access_token_expires_at=None,
                scopes=["openid", "profile", "email"],
            )

    request = _investigation_request()
    request.metadata["investigation"]["budget"]["maximumSteps"] = 4
    invalid_plan = _investigation_plan(request.ai_task_id)
    invalid_plan["plan"]["budget"]["maximumSteps"] = 4
    invalid_plan["plan"]["actions"] = [
        {
            **invalid_plan["plan"]["actions"][0],
            "actionId": f"action-{index}",
            "query": f"query-{index}",
        }
        for index in range(1, 6)
    ]
    provider = OpenAiChatGptProvider(
        resolver=Resolver(), endpoint="https://api.openai.com/v1/responses",
        model="fixture-model", timeout_seconds=1, token_endpoint=None,
        client_id=None, resource=None, max_output_tokens=2000,
    )

    async def fake_stream(access_token, body, prompt, timeout_seconds=None):
        provider._last_usage = {
            "input_tokens": 39_763,
            "output_tokens": 1_194,
            "total_tokens": 40_957,
            "reasoning_tokens": 87,
        }
        return json.dumps({"root": invalid_plan})

    monkeypatch.setattr("app.providers.chatgpt.required_scopes_granted", lambda scopes: True)
    monkeypatch.setattr(provider, "_stream", fake_stream)
    traces = InteractionTraceCollector(provider, request)
    prompt = StoryContextAnalysisPromptBuilder().build_investigation(request)

    with pytest.raises(ValueError):
        await traces.generate_and_validate(
            prompt, InvestigationDecisionResponse, lambda _decision: None
        )

    assert traces.traces[0].validation_status == "PARSING_FAILED"
    assert traces.traces[0].output_tokens == 1_194
    assert traces.traces[0].input_tokens == 39_763
    assert traces.traces[0].measurement_status == "EXACT"
    assert traces.provider_output_tokens == 1_194
    assert traces.provider_accounting_delta() == (1, traces.traces[0].duration_ms, 1_194)


@pytest.mark.asyncio
async def test_chatgpt_invalid_plan_retries_once_then_completes_provider_free(monkeypatch):
    import copy

    from app.providers.chatgpt import OpenAiChatGptProvider

    class Resolver:
        def resolve_for_task(self, task_id, provider):
            return SimpleNamespace(
                access_token="fixture-token", access_token_expires_at=None,
                scopes=["openid", "profile", "email"],
            )

    request = _investigation_request()
    request.metadata["investigation"]["budget"]["maximumSteps"] = 4
    reference = "retrieved:backend/StoryContext.java@revision-1"
    contract = {
        "groundingContractVersion": "story-context-grounding/v1",
        "allowedGroundingReferences": [{
            "type": "REPOSITORY_EVIDENCE",
            "ref": reference,
            "coreReference": reference,
            "taskReference": reference,
            "scope": "PROJECT_REVISION",
            "project": "devlog",
            "revision": "revision-1",
            "provenance": {"sourceType": "REPOSITORY", "repositoryLocation": "backend/StoryContext.java"},
            "resource": "backend/StoryContext.java",
            "trust": "TECHNICAL_EVIDENCE",
            "citable": True,
        }],
        "causalAnswerRequired": False,
    }
    evidence = {
        "reference": reference,
        "path": "backend/StoryContext.java",
        "revision": "revision-1",
        "summary": "Core validates and persists the callback.",
        "content": "The callback is validated before persistence.",
        "citable": True,
    }
    request = request.model_copy(update={
        "grounding_contract": contract,
        "metadata": {
            **request.metadata,
            "groundingDigest": hashlib.sha256(
                json.dumps(contract, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
            ).hexdigest(),
        },
    })
    submitted_snapshot = copy.deepcopy(request.metadata["investigation"])
    submitted_knowledge = copy.deepcopy(request.selected_knowledge)
    invalid_plan = _investigation_plan(request.ai_task_id)
    invalid_plan["plan"]["budget"]["maximumSteps"] = 4
    invalid_plan["plan"]["actions"] = [
        {
            **invalid_plan["plan"]["actions"][0],
            "actionId": f"invalid-{index}",
            "query": f"query-{index}",
        }
        for index in range(1, 6)
    ]
    valid_plan = _investigation_plan(request.ai_task_id)
    final = _final_decision()
    final["result"]["objectiveUnderstanding"] = {
        "summary": "Core validates and persists the investigation callback.",
        "keyDomains": ["validation", "persistence"],
        "primaryTechnologies": ["Java"],
        "architecturalPatterns": ["Core authority"],
        "grounding": {
            "evidenceReferences": [{"reference": "R1"}],
            "classification": "FACTUAL_EXTRACTION",
            "grounded": True,
        },
    }
    final["result"]["outputClassification"] = {"entries": [{
        "findingReference": "objectiveUnderstanding",
        "classification": "FACTUAL_EXTRACTION",
        "grounded": True,
        "rationale": "Supported by dynamically retrieved Core evidence.",
    }]}
    responses = iter([invalid_plan, valid_plan, final])
    seen_prompts = []
    provider = OpenAiChatGptProvider(
        resolver=Resolver(), endpoint="https://api.openai.com/v1/responses",
        model="fixture-model", timeout_seconds=1, token_endpoint=None,
        client_id=None, resource=None, max_output_tokens=2500,
    )

    async def fake_stream(access_token, body, prompt, timeout_seconds=None):
        seen_prompts.append(prompt.user_message)
        provider._last_usage = {
            "input_tokens": 39_763 if len(calls) == 0 else 200,
            "output_tokens": 1_194 if len(calls) == 0 else 300,
            "total_tokens": 40_957 if len(calls) == 0 else 500,
            "reasoning_tokens": 87 if len(calls) == 0 else 0,
        }
        calls.append(body["max_output_tokens"])
        return json.dumps({"root": next(responses)})

    calls = []
    monkeypatch.setattr("app.providers.chatgpt.required_scopes_granted", lambda scopes: True)
    monkeypatch.setattr(provider, "_stream", fake_stream)
    callback = _InvestigationCallback({
        "actionId": "action-1",
        "outcome": "RESULTS",
        "evidence": [evidence],
        "groundingContract": contract,
        "groundingDigest": request.metadata["groundingDigest"],
    })
    service = generation_module.StoryContextAnalysisGenerationService(
        provider=provider,
        prompt_builder=StoryContextAnalysisPromptBuilder(),
        callback_client=callback,
    )

    await service.process(request, UUID("00000000-0000-0000-0000-000000000051"))

    result = callback.results[0]
    assert result.status.value == "COMPLETED"
    assert len(callback.actions) == 1
    assert result.investigation_provider_generation_count == 3
    assert result.investigation_provider_output_tokens == 1_794
    assert [trace.output_tokens for trace in result.interaction_traces] == [1_194, 300, 300]
    assert result.interaction_traces[0].input_tokens == 39_763
    assert calls == [2_500, 2_500, 2_500]
    assert result.interaction_traces[1].retry_reason == "FORMAT_ERROR"
    assert result.investigation_protocol.events[0].event_type == "PLAN"
    assert result.analysis_result.objective_understanding.grounding.evidence_references[0].reference == reference
    assert "R1 = " + reference in seen_prompts[2]
    assert request.metadata["investigation"] == submitted_snapshot
    assert request.selected_knowledge == submitted_knowledge


@pytest.mark.asyncio
async def test_chatgpt_invalid_plan_exhausts_single_retry_and_sends_accounted_failure(monkeypatch):
    import copy

    from app.providers.chatgpt import OpenAiChatGptProvider

    class Resolver:
        def resolve_for_task(self, task_id, provider):
            return SimpleNamespace(
                access_token="fixture-token", access_token_expires_at=None,
                scopes=["openid", "profile", "email"],
            )

    request = _investigation_request()
    request.metadata["investigation"]["budget"]["maximumSteps"] = 4
    submitted_snapshot = copy.deepcopy(request.metadata["investigation"])
    submitted_knowledge = copy.deepcopy(request.selected_knowledge)
    invalid_plan = _investigation_plan(request.ai_task_id)
    invalid_plan["plan"]["budget"]["maximumSteps"] = 4
    invalid_plan["plan"]["actions"] = [
        {
            **invalid_plan["plan"]["actions"][0],
            "actionId": f"invalid-{index}",
            "query": f"query-{index}",
        }
        for index in range(1, 6)
    ]
    responses = iter([invalid_plan, invalid_plan])
    provider = OpenAiChatGptProvider(
        resolver=Resolver(), endpoint="https://api.openai.com/v1/responses",
        model="fixture-model", timeout_seconds=1, token_endpoint=None,
        client_id=None, resource=None, max_output_tokens=2500,
    )

    async def fake_stream(access_token, body, prompt, timeout_seconds=None):
        call_number = len(calls)
        provider._last_usage = {
            "input_tokens": 39_763 if call_number == 0 else 1_000,
            "output_tokens": 1_194 if call_number == 0 else 700,
            "total_tokens": 40_957 if call_number == 0 else 1_700,
            "reasoning_tokens": 87 if call_number == 0 else 0,
        }
        calls.append(body["max_output_tokens"])
        return json.dumps({"root": next(responses)})

    calls = []
    monkeypatch.setattr("app.providers.chatgpt.required_scopes_granted", lambda scopes: True)
    monkeypatch.setattr(provider, "_stream", fake_stream)
    callback = _InvestigationCallback({})
    service = generation_module.StoryContextAnalysisGenerationService(
        provider=provider,
        prompt_builder=StoryContextAnalysisPromptBuilder(),
        callback_client=callback,
    )

    await service.process(request, UUID("00000000-0000-0000-0000-000000000052"))

    result = callback.results[0]
    assert result.status.value == "FAILED"
    assert result.investigation_stop_reason.value == "VALIDATION_FAILED"
    assert result.investigation_provider_generation_count == 2
    assert result.investigation_provider_output_tokens == 1_894
    assert [trace.output_tokens for trace in result.interaction_traces] == [1_194, 700]
    assert result.interaction_traces[0].input_tokens == 39_763
    assert calls == [2_500, 2_500]
    assert result.interaction_traces[1].retry_reason == "FORMAT_ERROR"
    assert callback.actions == []
    assert [event.event_type for event in result.investigation_protocol.events] == ["TERMINAL"]
    assert request.metadata["investigation"] == submitted_snapshot
    assert request.selected_knowledge == submitted_knowledge


@pytest.mark.asyncio
async def test_investigation_retries_final_output_contract_failure_once(monkeypatch):
    request = _investigation_request()
    invalid_final = _final_decision()
    invalid_final["result"]["outputClassification"]["entries"][0]["findingReference"] = (
        "missingInformation:stale-reference"
    )
    traces = _ServiceTraces([
        _investigation_plan(request.ai_task_id),
        invalid_final,
        _final_decision(),
    ])
    callback = _InvestigationCallback({"actionId": "action-1", "outcome": "RESULTS", "evidence": []})
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-00000000000b"))

    assert traces.calls == 3
    assert len(traces.retry_reasons) == 1
    assert "Core's deterministic output validation" in traces.prompts[2]
    assert callback.results[0].status.value == "COMPLETED"


def test_investigation_missing_evidence_retry_is_specific_and_fail_closed():
    request = _investigation_request()
    prompt = StoryContextAnalysisPromptBuilder().build_investigation(request)

    retry = StoryContextAnalysisPromptBuilder().investigation_corrective_retry(
        prompt,
        generation_module.StoryContextAnalysisMissingEvidenceError(
            "Finding Snapshot de contexte partiellement frais requires at least one evidence reference"
        ),
    )

    assert "GROUNDING MISSING-EVIDENCE CORRECTION" in retry.user_message
    assert "`Snapshot de contexte partiellement frais`" in retry.user_message
    assert "dynamically retrieved evidence" in retry.user_message
    assert "remove the finding and its outputClassification entry" in retry.user_message
    assert "empty summary and null grounding" in retry.user_message
    assert "Do not add evidence or references outside the authorized contract" in retry.user_message


def test_investigation_generation_allowance_uses_measured_remaining_budget():
    from app.providers.base import effective_output_tokens
    from app.services.story_context_analysis_generation_service import (
        StoryContextAnalysisGenerationService,
    )

    request = _investigation_request()
    prompt = StoryContextAnalysisPromptBuilder().build_investigation(request)
    service = StoryContextAnalysisGenerationService.__new__(
        StoryContextAnalysisGenerationService
    )
    traces = SimpleNamespace(traces=[
        SimpleNamespace(output_tokens=746),
        SimpleNamespace(output_tokens=239),
        SimpleNamespace(output_tokens=286),
    ])

    bounded = service._prompt_with_remaining_investigation_budget(
        request, prompt, traces, final_required=True
    )

    assert bounded.generation_parameters["maxOutputTokens"] == 4096
    assert bounded.generation_parameters["investigationRemainingOutputTokens"] == 2729
    assert effective_output_tokens(bounded, 8192) == 2729
    assert "Measured output already consumed: 1271; remaining: 2729." in bounded.user_message
    assert "If the supplied evidence is sufficient, return FINAL now" in bounded.user_message
    assert "No further action is permitted; return FINAL now." in bounded.user_message


@pytest.mark.parametrize(
    ("outputs", "expected"),
    [
        ([3800], "256-token minimum"),
        ([None], "unknown output usage"),
        ([True], "unknown output usage"),
        ([-1], "unknown output usage"),
    ],
)
def test_investigation_does_not_call_provider_with_inadequate_or_unknown_budget(outputs, expected):
    from app.services.story_context_analysis_generation_service import (
        StoryContextAnalysisGenerationService,
        _InvestigationTerminal,
    )

    request = _investigation_request()
    prompt = StoryContextAnalysisPromptBuilder().build_investigation(request)
    service = StoryContextAnalysisGenerationService.__new__(
        StoryContextAnalysisGenerationService
    )
    traces = SimpleNamespace(traces=[SimpleNamespace(output_tokens=value) for value in outputs])

    with pytest.raises(_InvestigationTerminal, match=expected):
        service._prompt_with_remaining_investigation_budget(
            request, prompt, traces, final_required=True
        )


@pytest.mark.asyncio
async def test_investigation_budget_exhaustion_does_not_trigger_corrective_retry():
    from app.services.story_context_analysis_generation_service import (
        StoryContextAnalysisGenerationService,
        _InvestigationTerminal,
    )

    request = _investigation_request()
    prompt = StoryContextAnalysisPromptBuilder().build_investigation(request)
    service = StoryContextAnalysisGenerationService.__new__(
        StoryContextAnalysisGenerationService
    )
    traces = _ServiceTraces([])
    traces.traces = [SimpleNamespace(output_tokens=3800)]

    with pytest.raises(_InvestigationTerminal, match="256-token minimum"):
        await service._investigation_decision_with_retry(
            request, prompt, traces, final_required=True
        )

    assert traces.calls == 0
    assert traces.retry_reasons == []


@pytest.mark.asyncio
async def test_investigation_keeps_initial_grounding_identity_for_final_callback(monkeypatch):
    request = _investigation_request()
    initial_grounding_digest = hashlib.sha256(
        json.dumps(
            request.grounding_contract, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()
    request.metadata["groundingDigest"] = initial_grounding_digest
    contract = {
        "groundingContractVersion": "story-context-grounding/v1",
        "allowedGroundingReferences": [{
            "type": "REPOSITORY_EVIDENCE", "ref": "retrieved:backend/App.java@revision-1",
            "coreReference": "retrieved:backend/App.java@revision-1",
            "taskReference": "retrieved:backend/App.java@revision-1",
            "scope": "PROJECT_REVISION", "project": "devlog", "revision": "revision-1",
            "provenance": {"sourceType": "REPOSITORY", "repositoryLocation": "backend/App.java"},
            "resource": "backend/App.java", "trust": "TECHNICAL_EVIDENCE", "citable": True,
        }],
        "causalAnswerRequired": False,
    }
    digest = hashlib.sha256(
        json.dumps(contract, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()
    traces = _ServiceTraces([_investigation_plan(request.ai_task_id), _final_decision()])
    callback = _InvestigationCallback({
        "actionId": "action-1", "outcome": "RESULTS", "evidence": [],
        "groundingContract": contract, "groundingDigest": digest,
    })
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-000000000009"))

    assert request.grounding_contract == contract
    assert request.metadata["groundingDigest"] == initial_grounding_digest
    assert request.metadata["groundingDigest"] != digest
    assert callback.results[0].status.value == "COMPLETED"
    assert callback.results[0].prompt_execution.grounding_digest == initial_grounding_digest


@pytest.mark.asyncio
async def test_investigation_fails_closed_when_updated_grounding_digest_is_invalid(monkeypatch):
    request = _investigation_request()
    traces = _ServiceTraces([_investigation_plan(request.ai_task_id)])
    callback = _InvestigationCallback({
        "actionId": "action-1", "outcome": "RESULTS", "evidence": [],
        "groundingContract": {"allowedGroundingReferences": []}, "groundingDigest": "0" * 64,
    })
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-00000000000a"))

    assert callback.results[0].status.value == "FAILED"
    assert callback.results[0].error.code == "GROUNDING_CONTRACT_INVALID"


@pytest.mark.asyncio
async def test_investigation_action_rejection_is_terminal(monkeypatch):
    request = _investigation_request()
    traces = _ServiceTraces([_investigation_plan(request.ai_task_id)])
    callback = _InvestigationCallback({"actionId": "action-1", "outcome": "REJECTED"})
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-000000000006"))

    assert callback.results[0].status.value == "FAILED"
    assert callback.results[0].error.code == "INVESTIGATION_ACTION_REJECTED"


@pytest.mark.asyncio
async def test_investigation_budget_stop_is_bounded(monkeypatch):
    base_request = _investigation_request()
    request = base_request.model_copy(update={
        "metadata": {**base_request.metadata, "investigation": {
            "initialized": True, "protocolVersion": "story-context-agent-protocol/v2",
            "executionId": str(base_request.ai_task_id), "parentTaskId": str(base_request.ai_task_id),
            "scope": {"projectSlug": "devlog", "revision": "revision-1"},
            "budget": {"maximumSteps": 1, "maximumRetrievalCalls": 2,
                       "maximumEvidenceItems": 10, "maximumBytes": 64000,
                       "maximumTokens": 8000, "maximumElapsedMillis": 60000,
                       "maximumProviderOutputTokens": 4000},
        }}
    })
    action = {"phase": "ACTION", "action": _investigation_plan(request.ai_task_id)["plan"]["actions"][0]}
    traces = _ServiceTraces([_investigation_plan(request.ai_task_id), action, _final_decision()])
    callback = _InvestigationCallback({"actionId": "action-1", "outcome": "RESULTS", "evidence": []})
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-000000000007"))

    assert traces.calls == 2
    assert not traces.retry_reasons
    assert callback.results[0].status.value == "FAILED"
    assert callback.results[0].error.code == "BUDGET_EXHAUSTED"


class _SequencedInvestigationCallback(_InvestigationCallback):
    """Returns one scripted Core action result per call (Story 0244)."""

    def __init__(self, action_results):
        super().__init__({})
        self._scripted = list(action_results)

    async def execute_investigation_action(self, ai_task_id, correlation_id, action):
        self.action_result = self._scripted.pop(0)
        return await super().execute_investigation_action(ai_task_id, correlation_id, action)


def _evidence(count, summary="s" * 40):
    return [{"reference": f"file:backend/F{i}.java@revision-1", "path": f"backend/F{i}.java",
             "revision": "revision-1", "summary": summary} for i in range(count)]


def _second_action(result_limit=5, max_bytes=1000, max_tokens=250):
    return {"phase": "ACTION", "action": {
        "kind": "SEARCH_EVIDENCE", "actionId": "action-2", "projectSlug": "devlog",
        "revision": "revision-1", "purpose": "more evidence", "query": "callback",
        "pathPrefix": "backend", "resultLimit": result_limit, "maximumBytes": max_bytes,
        "maximumTokens": max_tokens,
    }}


def _action_decision(action_id="action-2", *, query="different evidence", path_prefix="backend"):
    return {"phase": "ACTION", "action": {
        "kind": "SEARCH_EVIDENCE", "actionId": action_id, "projectSlug": "devlog",
        "revision": "revision-1", "purpose": "adapt after refusal", "query": query,
        "pathPrefix": path_prefix, "resultLimit": 1, "maximumBytes": 1000,
        "maximumTokens": 250,
    }}


def _read_action_decision(action_id="action-2", *, start=1, end=50):
    return {"phase": "ACTION", "action": {
        "kind": "READ_EVIDENCE_RANGE", "actionId": action_id, "projectSlug": "devlog",
        "revision": "revision-1", "purpose": "read a smaller bounded range", "path": "backend/App.java",
        "startLine": start, "endLine": end, "resultLimit": 1, "maximumBytes": 1000,
        "maximumTokens": 250,
    }}


@pytest.mark.asyncio
async def test_investigation_clamps_action_limits_to_remaining_budget(monkeypatch):
    request = _investigation_request()
    plan = _investigation_plan(request.ai_task_id)
    plan["plan"]["actions"][0]["resultLimit"] = 8
    traces = _ServiceTraces([plan, _second_action(result_limit=5, max_bytes=64000, max_tokens=8000),
                             _final_decision()])
    callback = _SequencedInvestigationCallback([
        {"actionId": "action-1", "outcome": "RESULTS", "evidence": _evidence(8)},
        {"actionId": "action-2", "outcome": "RESULTS", "evidence": _evidence(2)},
    ])
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-0000000000c1"))

    consumed_bytes = 8 * 40
    assert callback.actions[1]["limits"] == {
        "resultLimit": 2,
        "maximumBytes": 64000 - consumed_bytes,
        "maximumTokens": 8000 - consumed_bytes // 4,
    }
    assert callback.results[0].status.value == "COMPLETED"


@pytest.mark.asyncio
async def test_investigation_finalizes_with_gathered_evidence_after_budget_refusal(monkeypatch):
    request = _investigation_request()
    traces = _ServiceTraces([_investigation_plan(request.ai_task_id), _second_action(), _final_decision()])
    callback = _SequencedInvestigationCallback([
        {"actionId": "action-1", "outcome": "RESULTS", "evidence": _evidence(1)},
        {"actionId": "action-2", "outcome": "REJECTED", "rejectionCode": "BUDGET_EXHAUSTED",
         "stopReason": "BUDGET_EXHAUSTED"},
    ])
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-0000000000c2"))

    assert len(callback.actions) == 2
    assert traces.calls == 3
    assert callback.results[0].status.value == "COMPLETED"


@pytest.mark.asyncio
async def test_investigation_budget_refusal_without_evidence_stays_terminal(monkeypatch):
    request = _investigation_request()
    traces = _ServiceTraces([_investigation_plan(request.ai_task_id)])
    callback = _SequencedInvestigationCallback([
        {"actionId": "action-1", "outcome": "REJECTED", "rejectionCode": "BUDGET_EXHAUSTED"},
    ])
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-0000000000c3"))

    assert callback.results[0].status.value == "FAILED"
    assert callback.results[0].error.code == "BUDGET_EXHAUSTED"


@pytest.mark.asyncio
async def test_investigation_finalizes_without_sending_action_when_budget_is_spent(monkeypatch):
    request = _investigation_request()
    plan = _investigation_plan(request.ai_task_id)
    plan["plan"]["actions"][0]["resultLimit"] = 10
    traces = _ServiceTraces([plan, _second_action(), _final_decision()])
    callback = _SequencedInvestigationCallback([
        {"actionId": "action-1", "outcome": "RESULTS", "evidence": _evidence(10)},
    ])
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-0000000000c4"))

    assert len(callback.actions) == 1
    assert callback.results[0].status.value == "COMPLETED"


@pytest.mark.asyncio
async def test_investigation_finalizes_with_gathered_evidence_after_scope_refusal(monkeypatch):
    """Story 0245: a non-budget refusal after gathered evidence also leads to FINAL."""
    request = _investigation_request()
    traces = _ServiceTraces([_investigation_plan(request.ai_task_id), _second_action(), _final_decision()])
    callback = _SequencedInvestigationCallback([
        {"actionId": "action-1", "outcome": "RESULTS", "evidence": _evidence(1)},
        {"actionId": "action-2", "outcome": "REJECTED", "rejectionCode": "PATH_OUT_OF_SCOPE"},
    ])
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-0000000000c5"))

    assert len(callback.actions) == 2
    assert "No further action is allowed" in traces.prompts[2]
    assert callback.results[0].status.value == "COMPLETED"


@pytest.mark.asyncio
async def test_investigation_recovers_from_out_of_scope_search_without_widening_scope(monkeypatch):
    request = _investigation_request()
    original_digest = request.context_digest
    original_grounding_digest = request.metadata.get("groundingDigest")
    plan = _investigation_plan(request.ai_task_id)
    plan["plan"]["actions"][0]["pathPrefix"] = "outside"
    traces = _ServiceTraces([
        plan,
        _action_decision(path_prefix="backend"),
        _final_decision(),
    ])
    callback = _SequencedInvestigationCallback([
        {"actionId": "action-1", "outcome": "REJECTED", "rejectionCode": "PATH_OUT_OF_SCOPE"},
        {"actionId": "action-2", "outcome": "RESULTS", "evidence": _evidence(1)},
    ])
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-0000000000d1"))

    assert len(callback.actions) == 2
    assert callback.actions[0]["path"] == "outside"
    assert callback.actions[1]["path"] == "backend"
    assert all(action["revision"] == "revision-1" for action in callback.actions)
    assert request.context_digest == original_digest
    assert request.metadata.get("groundingDigest") == original_grounding_digest
    assert callback.results[0].status.value == "COMPLETED"
    assert "PATH_OUT_OF_SCOPE" in traces.prompts[1]
    assert '"pathPrefix":"outside"' in traces.prompts[1]
    assert "different evidence" not in traces.prompts[1]
    assert '"allowedPathPrefixes":["backend"]' in traces.prompts[1]
    protocol = callback.results[0].investigation_protocol
    assert [event.event_type for event in protocol.events] == [
        "PLAN", "ACTION_DISPATCHED", "ACTION_REJECTED",
        "ACTION_DISPATCHED", "FINAL",
    ]
    assert protocol.events[2].rejection_code == "PATH_OUT_OF_SCOPE"


@pytest.mark.asyncio
async def test_investigation_recovers_from_oversized_range_with_smaller_read(monkeypatch):
    request = _investigation_request()
    plan = _investigation_plan(request.ai_task_id)
    plan["plan"]["actions"][0] = {
        "kind": "READ_EVIDENCE_RANGE", "actionId": "action-1", "projectSlug": "devlog",
        "revision": "revision-1", "purpose": "read an oversized range", "path": "backend/App.java",
        "startLine": 1, "endLine": 501, "resultLimit": 1, "maximumBytes": 1000,
        "maximumTokens": 250,
    }
    traces = _ServiceTraces([
        plan, _read_action_decision(start=1, end=50), _final_decision(),
    ])
    callback = _SequencedInvestigationCallback([
        {"actionId": "action-1", "outcome": "REJECTED", "rejectionCode": "INVALID_LOCATOR"},
        {"actionId": "action-2", "outcome": "RESULTS", "evidence": _evidence(1)},
    ])

    service = _service(monkeypatch, traces, callback)
    service._provider._max_output_tokens = 512
    await service.process(
        request, UUID("00000000-0000-0000-0000-0000000000d5")
    )

    assert len(callback.actions) == 2
    assert callback.actions[0]["range"] == {"startLine": 1, "endLine": 501}
    assert callback.actions[1]["range"] == {"startLine": 1, "endLine": 50}
    assert callback.actions[1]["path"] == callback.actions[0]["path"] == "backend/App.java"
    assert callback.results[0].status.value == "COMPLETED"


@pytest.mark.asyncio
async def test_investigation_recovery_stops_when_step_budget_is_exhausted(monkeypatch):
    base = _investigation_request()
    request = base.model_copy(update={"metadata": {
        **base.metadata,
        "investigation": {
            **base.metadata["investigation"],
            "budget": {**base.metadata["investigation"]["budget"], "maximumSteps": 1},
        },
    }})
    plan = _investigation_plan(request.ai_task_id)
    plan["plan"]["actions"][0]["pathPrefix"] = "outside"
    traces = _ServiceTraces([plan, _final_decision()])
    callback = _InvestigationCallback({
        "actionId": "action-1", "outcome": "REJECTED", "rejectionCode": "PATH_OUT_OF_SCOPE",
    })

    await _service(monkeypatch, traces, callback).process(
        request, UUID("00000000-0000-0000-0000-0000000000d2")
    )

    assert len(callback.actions) == 1
    assert traces.calls == 2
    assert "No further action is allowed" in traces.prompts[1]
    assert callback.results[0].status.value == "COMPLETED"


@pytest.mark.asyncio
async def test_investigation_does_not_repeat_rejected_locator(monkeypatch):
    request = _investigation_request()
    plan = _investigation_plan(request.ai_task_id)
    plan["plan"]["actions"][0]["query"] = "same query"
    plan["plan"]["actions"][0]["pathPrefix"] = "outside"
    repeated = _action_decision(action_id="action-2", query="same query", path_prefix="outside")
    traces = _ServiceTraces([
        plan,
        repeated,
    ])
    callback = _InvestigationCallback({
        "actionId": "action-1", "outcome": "REJECTED", "rejectionCode": "PATH_OUT_OF_SCOPE",
    })

    await _service(monkeypatch, traces, callback).process(
        request, UUID("00000000-0000-0000-0000-0000000000d3")
    )

    assert len(callback.actions) == 1
    assert callback.results[0].status.value == "FAILED"
    assert callback.results[0].error.code == "INVESTIGATION_ACTION_REJECTED"


@pytest.mark.asyncio
@pytest.mark.parametrize("code", ["REVISION_MISMATCH", "PROJECT_OUT_OF_SCOPE", "UNKNOWN_CAPABILITY"])
async def test_investigation_security_and_integrity_refusals_are_terminal(monkeypatch, code):
    request = _investigation_request()
    traces = _ServiceTraces([_investigation_plan(request.ai_task_id)])
    callback = _InvestigationCallback({
        "actionId": "action-1", "outcome": "REJECTED", "rejectionCode": code,
    })

    await _service(monkeypatch, traces, callback).process(
        request, UUID("00000000-0000-0000-0000-0000000000d4")
    )

    assert len(callback.actions) == 1
    assert traces.calls == 1
    assert callback.results[0].status.value == "FAILED"


@pytest.mark.asyncio
async def test_investigation_provider_incomplete_is_terminal(monkeypatch):
    request = _investigation_request()
    traces = _ServiceTraces([ChatGptProviderError("incomplete", status="RESPONSE.INCOMPLETE", reason="length")])
    callback = _InvestigationCallback({"actionId": "unused", "outcome": "RESULTS"})
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-000000000008"))

    assert callback.results[0].error.code == "PROVIDER_INCOMPLETE_RESPONSE"
    assert not callback.actions


def test_execution_provenance_overrides_model_provided_values():
    request = load_scenario("engineering-story-context-analysis-v1").prompt_request
    prompt = StoryContextAnalysisPromptBuilder().build(request)
    service = generation_module.StoryContextAnalysisGenerationService(
        provider=SimpleNamespace(provider_name="mock", model_identifier="test-model"),
        prompt_builder=StoryContextAnalysisPromptBuilder(),
        callback_client=SimpleNamespace(),
    )

    result = service._apply_execution_provenance(_result(), prompt)

    assert result.provenance.provider == "mock"
    assert result.provenance.model_identifier == "test-model"
    assert result.provenance.prompt_content_digest == prompt.content_digest


@pytest.mark.asyncio
async def test_generation_does_not_retry_deterministic_grounding_contract_failure(monkeypatch):
    request = load_scenario("engineering-story-context-analysis-v1").prompt_request
    traces = _ServiceTraces([
        generation_module.StoryContextAnalysisContractGroundingError("invalid Core contract"),
    ])
    callback = _Callback()
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-000000000003"))

    assert traces.calls == 1
    assert callback.results[0].status.value == "FAILED"
    assert callback.results[0].error.code == "GROUNDING_CONTRACT_INVALID"
    assert callback.results[0].error.message == "Grounding validation failed; inspect the bounded interaction trace diagnostics."


@pytest.mark.asyncio
async def test_provider_incomplete_is_terminal_and_not_grounding_failure(monkeypatch):
    request = load_scenario("engineering-story-context-analysis-v1").prompt_request
    traces = _ServiceTraces([
        ChatGptProviderError(
            "ChatGPT response did not complete",
            status="RESPONSE.INCOMPLETE",
            reason="max_output_tokens",
        ),
    ])
    callback = _Callback()
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-000000000004"))

    assert traces.calls == 1
    assert callback.results[0].status.value == "FAILED"
    assert callback.results[0].error.code == "PROVIDER_INCOMPLETE_RESPONSE"
    assert "grounding" not in callback.results[0].error.message.casefold()


def test_story_context_prompt_preserves_null_story_id_but_omits_optional_nulls():
    request = load_scenario("engineering-story-context-analysis-v1").prompt_request
    prompt = StoryContextAnalysisPromptBuilder().build(request)
    rendered = prompt.user_message.split("SELECTED KNOWLEDGE\n", 1)[1].split("\n\nUSER GUIDANCE", 1)[0]
    payload = json.loads(rendered)

    assert payload["request"]["storyId"] is None
    assert payload["requestEcho"]["storyId"] is None
    assert payload["scope"]["storyId"] is None
    assert "compatibility" not in payload


def test_prompt_construction_failure_keeps_core_identity_metadata():
    request = load_scenario("engineering-story-context-analysis-v1").prompt_request
    service = generation_module.StoryContextAnalysisGenerationService.__new__(
        generation_module.StoryContextAnalysisGenerationService
    )
    metadata = service._failure_execution_metadata(request)

    assert metadata.context_digest == request.context_digest
    assert metadata.projection_digest == request.projection_digest
    assert metadata.projection_version == request.metadata.get("projectionVersion")
    assert metadata.scope == request.metadata.get("scope")
    assert metadata.freshness == request.metadata.get("freshness")
    assert metadata.grounding_digest == request.metadata.get("groundingDigest")


@pytest.mark.asyncio
async def test_complete_investigation_rejects_invalid_finding_reference(monkeypatch):
    """Regression: _complete_investigation must catch an invalid findingReference before
    send_result, even when decision-level validation is bypassed (pre-Nov-22 scenario)."""
    request = _investigation_request()
    invalid_final = _final_decision()
    invalid_final["result"]["outputClassification"]["entries"][0]["findingReference"] = (
        "Retained live-readiness test evidence"
    )
    traces = _ServiceTraces([
        _investigation_plan(request.ai_task_id),
        invalid_final,
    ])
    callback = _InvestigationCallback({"actionId": "action-1", "outcome": "RESULTS", "evidence": []})
    service = _service(monkeypatch, traces, callback)

    # Simulate old code: bypass decision-level validation so the bad result reaches
    # _complete_investigation without being caught by _validate_investigation_decision.
    service._validate_investigation_decision = lambda submission, response, **kwargs: None

    await service.process(request, UUID("00000000-0000-0000-0000-00000000000c"))

    assert len(callback.results) == 1
    assert callback.results[0].status.value == "FAILED"
    assert callback.results[0].analysis_result is None


@pytest.mark.asyncio
async def test_v3_direct_final_is_allowed_without_action_and_emits_trace_v2(monkeypatch):
    request = _investigation_request()
    request.metadata["investigation"]["protocolVersion"] = "story-context-agent-protocol/v3"
    request.metadata["investigation"]["requiredEvidence"] = False
    traces = _ServiceTraces([_final_decision()])
    callback = _Callback()

    service = _service(monkeypatch, traces, callback)
    _authorize_v3_time(request, service, callback)
    service._provider._max_output_tokens = 512
    await service.process(request, UUID("00000000-0000-0000-0000-000000000284"))

    assert len(callback.results) == 1
    result = callback.results[0]
    assert result.status.value == "COMPLETED", result.error
    assert result.investigation_protocol.contract_version == "story-context-investigation-trace/v2"
    assert [event.event_type for event in result.investigation_protocol.events] == ["FINAL"]
    prompt = StoryContextAnalysisPromptBuilder().build_investigation(request)
    assert prompt.traceability.protocol_version == "story-context-agent-protocol/v3"
    assert "outcome DUPLICATE" in prompt.user_message


@pytest.mark.asyncio
async def test_v3_first_generation_can_dispatch_one_targeted_action(monkeypatch):
    request = _investigation_request()
    request.metadata["investigation"]["protocolVersion"] = "story-context-agent-protocol/v3"
    request.metadata["investigation"]["requiredEvidence"] = False
    traces = _ServiceTraces([
        _action_decision(action_id="action-first", query="MAX_STALE_SECONDS"),
        _final_decision(),
    ])
    callback = _InvestigationCallback({
        "actionId": "action-first",
        "outcome": "EMPTY",
        "evidence": [],
    })
    service = _service(monkeypatch, traces, callback)
    _authorize_v3_time(request, service, callback)
    service._provider._max_output_tokens = 512

    await service.process(request, UUID("00000000-0000-0000-0000-000000000285"))

    assert len(callback.actions) == 1
    assert callback.actions[0]["protocolVersion"] == "story-context-agent-protocol/v3"
    events = callback.results[0].investigation_protocol.events
    assert [event.event_type for event in events] == [
        "ACTION_PROPOSED", "ACTION_DISPATCHED", "FINAL"
    ]


def _authorize_v3_time(request, service, callback, *, generation_limit=5, action_limit=5):
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    request.metadata["investigation"]["temporalEnvelope"] = {
        "contractVersion": "story-context-temporal-envelope/v1",
        "issuedAt": now.isoformat(),
        "deadlineAt": (now + timedelta(seconds=300)).isoformat(),
    }
    service._generation_limit = generation_limit
    callback.action_limit_seconds = action_limit
    callback.result_limit_seconds = 5


@pytest.mark.asyncio
@pytest.mark.parametrize("progressive", [False, True])
async def test_v3_temporal_refusal_precedes_dispatch_and_preserves_final_correction(monkeypatch, progressive):
    from app.core import story_context_timing

    now = [1000]
    monkeypatch.setattr(story_context_timing, "monotonic", lambda: now[0])
    request = _investigation_request()
    investigation = request.metadata["investigation"]
    investigation.update(protocolVersion="story-context-agent-protocol/v3", requiredEvidence=False)
    investigation["budget"]["maximumElapsedMillis"] = 550_000
    decisions = [_action_decision("read-next"), ValueError("Invalid FINAL"), _final_decision()]
    durations = [170, 179, 179]
    if progressive:
        decisions.insert(0, _action_decision("search-first", query="first"))
        durations = [5, 160, 179, 179]

    class TimedTraces(_MeasuredServiceTraces):
        async def generate_and_validate(self, prompt, response_model, validator):
            assert prompt.logical_deadline > now[0]
            now[0] += durations[self.calls]
            assert now[0] < prompt.logical_deadline
            return await super().generate_and_validate(prompt, response_model, validator)

    class TimedCore(_SequencedInvestigationCallback):
        async def execute_investigation_action(self, *args):
            now[0] += 3
            return await super().execute_investigation_action(*args)

    traces = TimedTraces(decisions, [100] * len(decisions))
    callback = TimedCore([{"actionId": "search-first", "outcome": "RESULTS", "evidence": _evidence(1)}])
    service = _service(monkeypatch, traces, callback)
    service._provider._max_output_tokens = 512
    _authorize_v3_time(request, service, callback, generation_limit=180, action_limit=30)
    # Match the Core task deadline policy at this authorized cumulative ceiling.
    envelope = investigation["temporalEnvelope"]
    from datetime import datetime, timedelta
    envelope["deadlineAt"] = (
        datetime.fromisoformat(envelope["issuedAt"]) + timedelta(seconds=670)
    ).isoformat()

    await service.process(request, UUID(int=284))

    assert [action["actionId"] for action in callback.actions] == (["search-first"] if progressive else [])
    result, = callback.results
    assert result.status.value == "COMPLETED"
    assert traces.calls == len(decisions)
    assert len(traces.retry_reasons) == 1
    assert "do not return PLAN or ACTION" in traces.prompts[-2]
    if progressive:
        assert "backend/F0.java" in traces.prompts[-2]
    skipped = [event for event in result.investigation_protocol.events if event.event_type == "ACTION_SKIPPED"]
    assert len(skipped) == 1 and skipped[0].action_id == "read-next"
    assert skipped[0].stop_reason.value == "BUDGET_EXHAUSTED"


@pytest.mark.asyncio
@pytest.mark.parametrize("unknown", ["generation", "action", "envelope", "expired"])
async def test_v3_unknown_or_expired_timing_never_sends_an_action(monkeypatch, unknown):
    request = _investigation_request()
    investigation = request.metadata["investigation"]
    investigation.update(protocolVersion="story-context-agent-protocol/v3", requiredEvidence=False)
    traces = _ServiceTraces([_final_decision()])
    callback = _SequencedInvestigationCallback([])
    service = _service(monkeypatch, traces, callback)
    service._provider._max_output_tokens = 512
    _authorize_v3_time(
        request, service, callback,
        generation_limit=None if unknown == "generation" else 5,
        action_limit=None if unknown == "action" else 5,
    )
    if unknown == "envelope":
        investigation.pop("temporalEnvelope")
    elif unknown == "expired":
        investigation["temporalEnvelope"]["permissionsExpireAt"] = "2001-01-01T00:00:00Z"

    await service.process(request, UUID(int=284))

    assert callback.actions == []
    if unknown in {"generation", "action"}:
        assert traces.calls == 1
        assert "do not return ACTION or PLAN" in traces.prompts[0]
        assert callback.results[0].status.value == "COMPLETED"
    else:
        assert traces.calls == 0
        assert callback.results == []


def _virtual_operation_clock(monkeypatch):
    import asyncio
    from app.core import story_context_timing

    loop = asyncio.get_running_loop()
    now = [loop.time()]
    monkeypatch.setattr(loop, "time", lambda: now[0])
    monkeypatch.setattr(story_context_timing, "monotonic", lambda: now[0])

    def advance(seconds):
        now[0] += seconds

    async def expire(seconds):
        loop.call_soon(advance, seconds)
        await asyncio.Event().wait()

    return now, advance, expire


def test_v3_temporal_envelope_never_restarts_from_issuance_or_next_operation(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.core import story_context_timing

    start = datetime(2026, 12, 6, tzinfo=timezone.utc)
    wall = [start + timedelta(seconds=350)]
    local = [1000]
    monkeypatch.setattr(story_context_timing, "datetime", SimpleNamespace(
        fromisoformat=datetime.fromisoformat, now=lambda _: wall[0]
    ))
    monkeypatch.setattr(story_context_timing, "monotonic", lambda: local[0])
    envelope = story_context_timing.InvestigationTiming({
        "budget": {"maximumElapsedMillis": 600_000},
        "temporalEnvelope": {
            "contractVersion": "story-context-temporal-envelope/v1",
            "issuedAt": start.isoformat(),
            "deadlineAt": (start + timedelta(seconds=720)).isoformat(),
            "permissionsExpireAt": (start + timedelta(seconds=700)).isoformat(),
        },
    }, 180, 30, 26.5)

    assert envelope.task_end == 1350
    assert envelope.work_end() == 1323.5
    assert not envelope.can_preserve_final(30)
    assert envelope.generation_deadline(final_required=True, corrective=False) == 1180
    local[0] += 175
    wall[0] = start  # A wall-clock correction must not extend the envelope.
    assert envelope.generation_deadline(final_required=True, corrective=True) == 1323.5
    assert envelope.callback_deadline() == 1201.5


@pytest.mark.asyncio
async def test_v3_logical_deadline_interrupts_openai_backoff_before_allowed_retry(monkeypatch):
    import asyncio
    from dataclasses import replace

    import httpx
    from openai import APITimeoutError

    from app.core.story_context_timing import LogicalDeadlineExceeded
    from app.providers.openai import OpenAiLlmProvider
    from app.schemas.story_context_investigation import InvestigationDecisionResponse
    from app.services.interaction_trace import InteractionTraceCollector
    from app.schemas.story_context_investigation import InvestigationDecisionResponse

    now, advance, _ = _virtual_operation_clock(monkeypatch)
    calls = []

    async def parse(**_):
        calls.append("request")
        # Two retries are allowed; cancel the first backoff before the next request.
        asyncio.get_running_loop().call_soon(advance, 3)
        raise APITimeoutError(request=httpx.Request("POST", "https://provider.test"))

    request = _investigation_request()
    provider = OpenAiLlmProvider(
        api_key="fixture", model="fixture", timeout_seconds=90, max_output_tokens=2500,
        max_retries=2, client=SimpleNamespace(responses=SimpleNamespace(parse=parse)),
    )
    traces = InteractionTraceCollector(provider, request)
    prompt = replace(StoryContextAnalysisPromptBuilder().build_investigation(request),
                     logical_deadline=now[0] + 2.5)

    with pytest.raises(LogicalDeadlineExceeded):
        await traces.generate_and_validate(prompt, InvestigationDecisionResponse, lambda _: None)

    assert calls == ["request"]
    assert traces.traces[0].failure_code == LogicalDeadlineExceeded.failure_code
    assert traces.traces[0].output_tokens is None


@pytest.mark.asyncio
@pytest.mark.parametrize("expire_at", ["refresh", "stream"])
async def test_v3_chatgpt_refresh_and_stream_share_deadline(monkeypatch, expire_at):
    from dataclasses import replace
    from datetime import datetime, timedelta, timezone

    import httpx

    from app.core.story_context_timing import LogicalDeadlineExceeded
    from app.providers.chatgpt import OpenAiChatGptProvider
    from app.schemas.story_context_investigation import InvestigationDecisionResponse
    from app.services.interaction_trace import InteractionTraceCollector
    from app.schemas.story_context_investigation import InvestigationDecisionResponse

    now, advance, expire = _virtual_operation_clock(monkeypatch)
    calls = []
    credential = SimpleNamespace(
        handle="fixture", access_token="fixture", refresh_token="fixture",
        access_token_expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
        client_id="fixture", scopes="fixture",
    )

    class BlockingStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b": heartbeat\n\n"
            await expire(3)

        async def aclose(self):
            calls.append("closed")

    async def handle(outgoing):
        calls.append(outgoing.url.path)
        if outgoing.url.path == "/oauth/token":
            if expire_at == "refresh":
                await expire(8)
            advance(6)
            return httpx.Response(200, json={"access_token": "fixture-next", "expires_in": 60})
        return httpx.Response(200, stream=BlockingStream())

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(
        transport=httpx.MockTransport(handle), **kwargs
    ))
    monkeypatch.setattr("app.providers.chatgpt.required_scopes_granted", lambda _: True)
    provider = OpenAiChatGptProvider(
        resolver=SimpleNamespace(
            resolve_for_task=lambda *args: credential,
            replace_tokens=lambda *args: None,
        ),
        endpoint="https://provider.test/stream", model="fixture", timeout_seconds=90,
        token_endpoint="https://provider.test/oauth/token", client_id="fixture",
        resource=None, max_output_tokens=2500,
    )
    request = _investigation_request()
    traces = InteractionTraceCollector(provider, request)
    prompt = replace(StoryContextAnalysisPromptBuilder().build_investigation(request),
                     logical_deadline=now[0] + 8)
    with pytest.raises(LogicalDeadlineExceeded):
        await traces.generate_and_validate(prompt, InvestigationDecisionResponse, lambda _: None)

    assert calls == (["/oauth/token"] if expire_at == "refresh" else ["/oauth/token", "/stream", "closed"])
    assert traces.traces[0].output_tokens is None


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["action", "callback"])
async def test_v3_local_timeout_ignores_late_response_without_resending(monkeypatch, operation):
    import asyncio

    _, _, expire = _virtual_operation_clock(monkeypatch)
    request = _investigation_request()
    request.metadata["investigation"].update(
        protocolVersion="story-context-agent-protocol/v3", requiredEvidence=False
    )
    traces = _ServiceTraces([_action_decision("slow")] if operation == "action" else [_final_decision()])
    cancelled = []

    class LateCore(_Callback):
        async def execute_investigation_action(self, *args):
            try:
                await expire(5)
            except asyncio.CancelledError:
                cancelled.append("action")
                return {"result": {"outcome": "RESULTS", "evidence": _evidence(1)}}

        async def send_result(self, *args):
            await super().send_result(*args)
            if operation == "callback":
                try:
                    await expire(5)
                except asyncio.CancelledError:
                    cancelled.append("callback")

    callback = LateCore()
    service = _service(monkeypatch, traces, callback)
    service._provider._max_output_tokens = 512
    _authorize_v3_time(request, service, callback)

    await service.process(request, UUID(int=284))

    assert cancelled == [operation]
    assert traces.calls == 1
    result, = callback.results
    if operation == "action":
        assert result.status.value == "FAILED"
        assert result.error.code == "INVESTIGATION_LOGICAL_DEADLINE_EXCEEDED"
        assert result.analysis_result is None
    else:
        assert result.status.value == "COMPLETED"


def test_v3_nonfinal_generation_preserves_final_and_correction_capacity():
    request = _investigation_request()
    request.metadata["investigation"]["protocolVersion"] = "story-context-agent-protocol/v3"
    prompt = StoryContextAnalysisPromptBuilder().build_investigation(request)
    service = generation_module.StoryContextAnalysisGenerationService.__new__(
        generation_module.StoryContextAnalysisGenerationService
    )
    service._provider = SimpleNamespace(_max_output_tokens=512)

    bounded = service._prompt_with_remaining_investigation_budget(
        request, prompt, SimpleNamespace(traces=[]), final_required=False
    )

    assert bounded.generation_parameters["investigationRemainingOutputTokens"] == 512
    assert "reserved for FINAL and its permitted correction: 1024" in bounded.user_message


def test_v3_incremental_evidence_dedupes_only_matching_identity_and_content():
    duplicate = {
        "reference": "retrieved:src/Cache.java@revision-1",
        "sourceType": "REPOSITORY",
        "revision": "revision-1",
        "path": "src/Cache.java",
        "startLine": 1,
        "endLine": 4,
        "content": "MAX_STALE_SECONDS = 45",
    }
    distinct_locator = {**duplicate, "startLine": 5, "endLine": 7}

    kept = generation_module.StoryContextAnalysisGenerationService._deduplicate_investigation_evidence(
        [{"evidence": [duplicate]}], [duplicate, distinct_locator]
    )

    assert kept == [distinct_locator]


def test_v3_trace_sums_measured_prompt_bytes_and_preserves_unknowns():
    request = _investigation_request()
    request.metadata["investigation"]["protocolVersion"] = "story-context-agent-protocol/v3"
    events = []
    measured = generation_module.StoryContextAnalysisGenerationService._protocol_trace(
        request, events, SimpleNamespace(serialized_prompt_utf8_bytes=[120, 80])
    )
    unknown = generation_module.StoryContextAnalysisGenerationService._protocol_trace(
        request, events, SimpleNamespace()
    )
    empty = generation_module.StoryContextAnalysisGenerationService._protocol_trace(
        request, events, SimpleNamespace(serialized_prompt_utf8_bytes=[])
    )

    assert measured["serializationAccounting"] == {
        "measure": "SERIALIZED_PROMPT_UTF8_BYTES",
        "measurementStatus": "MEASURED",
        "perGeneration": [120, 80],
        "cumulative": 200,
    }
    assert unknown["serializationAccounting"]["measurementStatus"] == "UNKNOWN"
    assert unknown["serializationAccounting"]["cumulative"] is None
    assert empty["serializationAccounting"]["measurementStatus"] == "UNKNOWN"


def test_v3_attempt_accounting_marks_uninstrumented_boundaries_unknown_not_zero():
    measured_generation = SimpleNamespace(
        duration_ms=17, input_tokens=None, output_tokens=100
    )
    traces = SimpleNamespace(
        traces=[measured_generation],
        evaluation_accounting=lambda: None,
    )

    accounting = generation_module.StoryContextAnalysisGenerationService._attempt_accounting(traces)

    assert accounting["logicalGenerations"] == {
        "value": 1, "measurementStatus": "MEASURED"
    }
    assert accounting["providerElapsedMillis"] == {
        "value": 17, "measurementStatus": "MEASURED"
    }
    assert accounting["providerOutputTokens"] == {
        "value": 100, "measurementStatus": "MEASURED"
    }
    assert accounting["providerInputTokens"] == {
        "value": None, "measurementStatus": "UNKNOWN"
    }
    for name in (
        "providerCalls", "providerRetries", "networkAttempts",
        "oauthRefreshAttempts", "callbackAttempts", "cumulativeElapsedMillis",
    ):
        assert accounting[name] == {
            "value": None, "measurementStatus": "UNKNOWN"
        }

    q1 = SimpleNamespace(
        traces=[measured_generation],
        evaluation_accounting=lambda: {
            "providerCalls": 2, "providerRetries": 1, "networkAttempts": 2,
            "elapsedMillis": 23,
        },
    )
    observed = generation_module.StoryContextAnalysisGenerationService._attempt_accounting(q1)
    assert observed["providerCalls"] == {"value": 2, "measurementStatus": "MEASURED"}
    assert observed["providerRetries"] == {"value": 1, "measurementStatus": "MEASURED"}
    assert observed["networkAttempts"] == {"value": 2, "measurementStatus": "MEASURED"}
    assert observed["cumulativeElapsedMillis"] == {
        "value": 23, "measurementStatus": "MEASURED"
    }
    assert observed["oauthRefreshAttempts"]["measurementStatus"] == "UNKNOWN"
    assert observed["callbackAttempts"]["measurementStatus"] == "UNKNOWN"


def test_story0284_independent_fixture_freezes_an_unselected_answer_oracle():
    fixture_path = Path(__file__).parent / "fixtures" / "story0284-targeted-investigation.json"
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))

    assert fixture["sourcePath"] not in fixture["initialCandidatePaths"]
    assert fixture["oracle"]["answer"] == "45 seconds"
    assert fixture["oracle"]["requiredEvidenceText"] in fixture["sourceContent"]
    assert fixture["oracle"]["actions"] == ["SEARCH_EVIDENCE", "READ_EVIDENCE_RANGE"]
    assert fixture["relationNegative"]["requiredOutcome"] == "RELATION_UNSUPPORTED"


@pytest.mark.asyncio
async def test_story0284_absent_opt_in_keeps_one_shot_path_and_cannot_dispatch_actions(monkeypatch):
    request = _investigation_request()
    request.metadata.pop("investigation")
    traces = _ServiceTraces([
        ProviderStoryContextAnalysisResult.model_validate(_provider_payload("HIGH"))
    ])
    callback = _Callback()
    service = _service(monkeypatch, traces, callback)

    await service.process(request, UUID("00000000-0000-0000-0000-000000000286"))

    assert len(traces.prompts) == 1
    assert len(callback.results) == 1
    assert callback.results[0].status.value == "COMPLETED"
    assert callback.results[0].investigation_protocol is None


@pytest.mark.asyncio
async def test_cut_answer_with_usage_keeps_provider_incomplete_status(monkeypatch):
    from app.providers.chatgpt import ChatGptProviderError
    from app.services.interaction_trace import InteractionTraceCollector
    from app.schemas.story_context_investigation import InvestigationDecisionResponse
    from app.providers.chatgpt import OpenAiChatGptProvider

    request = _investigation_request()
    provider = OpenAiChatGptProvider(
        resolver=SimpleNamespace(resolve_for_task=lambda *_: SimpleNamespace(
            access_token="fixture-token", access_token_expires_at=None,
            scopes=["openid", "profile", "email"],
        )),
        endpoint="https://api.openai.com/v1/responses",
        model="fixture-model", timeout_seconds=1, token_endpoint=None,
        client_id=None, resource=None, max_output_tokens=2000,
    )

    async def fake_stream(access_token, body, prompt, timeout_seconds=None):
        raise ChatGptProviderError(
            "incomplete", status="RESPONSE.INCOMPLETE", reason="max_output_tokens",
            usage={"input_tokens": 10, "output_tokens": 2000, "total_tokens": 2010},
        )

    monkeypatch.setattr("app.providers.chatgpt.required_scopes_granted", lambda scopes: True)
    monkeypatch.setattr(provider, "_stream", fake_stream)
    traces = InteractionTraceCollector(provider, request)

    with pytest.raises(ChatGptProviderError):
        await traces.generate_and_validate(
            StoryContextAnalysisPromptBuilder().build_investigation(request),
            InvestigationDecisionResponse, lambda _decision: None,
        )

    trace = traces.traces[0]
    assert trace.validation_status == "PROVIDER_FAILED"
    assert trace.failure_category == "PROVIDER_INCOMPLETE"
    assert trace.execution_phase == "PROVIDER"
    assert (trace.input_tokens, trace.output_tokens, trace.total_tokens) == (10, 2000, 2010)
    assert trace.measurement_status == "EXACT"
    assert trace.raw_model_response is None
