import pytest

from app.prompts.story_context_analysis import PromptConstructionError, StoryContextAnalysisPromptBuilder
from app.schemas.story_context_analysis import ProviderStoryContextAnalysisResult
from app.providers.mock import MockLlmProvider
from evaluations.loader import load_scenario as _load_scenario
from app.schemas.story_context_agent_projection import _projection_digest


SCENARIO_ID = "engineering-story-context-analysis-v1"


def load_scenario(scenario_id: str):
    return _load_scenario(scenario_id, verify_current_contract=False)


@pytest.mark.asyncio
async def test_v3_passage_is_captured_at_mock_provider_boundary_exactly_once() -> None:
    request = load_scenario(SCENARIO_ID).prompt_request
    projection = request.selected_knowledge.model_dump(mode="json") if hasattr(
        request.selected_knowledge, "model_dump"
    ) else dict(request.selected_knowledge)
    evidence = projection["context"]["repositoryEvidence"][1]
    reference = evidence["reference"]
    path = evidence["originatingFile"]
    provenance = {
        "sourceType": "REPOSITORY",
        "repositoryLocation": "source-1",
        "originatingFile": path,
        "identifier": path,
    }
    evidence["provenance"] = provenance
    passage_text = "UNIQUE_PASSAGE: persist accepted callback snapshot before acknowledgement."
    evidence["content"] = {
        "status": "COMPLETE",
        "text": passage_text,
        "revision": "abc123",
        "passage": {
            "startLine": 71,
            "endLine": 74,
            "revision": "abc123",
            "state": "PASSAGE_PROJECTED",
            "reason": None,
            "stages": [
                "PASSAGE_LOCALIZED",
                "PASSAGE_ADMITTED",
                "PASSAGE_PROJECTED",
            ],
        },
    }
    projection["groundingCandidates"]["repositoryEvidence"] = [{
        "reference": {
            "type": "REPOSITORY_EVIDENCE",
            "ref": reference,
            "scope": "PROJECT_REVISION",
        },
        "source": {
            "provenance": provenance,
            "project": "test-project",
            "revision": "abc123",
        },
        "trust": "HUMAN_AUTHORED",
    }]
    for key in ("request", "requestEcho", "scope"):
        projection[key]["question"] = "Where is the callback snapshot persisted?"
    projection["contractVersion"] = "story-context-agent-projection/v3"
    projection["projectionVersion"] = "sca/v3"
    projection["policy"] = {
        "compositionVersion": "repository-context-engine-v1",
        "projectionVersion": "sca/v3",
    }
    projection["projectionDigest"] = _projection_digest(projection)
    request = request.model_copy(update={
        "selected_knowledge": projection,
        "metadata": {**request.metadata, "projectionVersion": "sca/v3"},
    })

    prompt = StoryContextAnalysisPromptBuilder().build(request)
    trace = prompt.traceability
    provider = MockLlmProvider(outputs=[{
        "objectiveUnderstanding": {},
        "confidence": "LOW",
        "provenance": {
            "contextDigest": trace.context_digest,
            "promptVersion": prompt.prompt_version,
            "provider": "mock",
            "modelIdentifier": "deterministic-v1",
            "promptContentDigest": prompt.content_digest,
            "intentId": prompt.intent_id,
            "intentVersion": prompt.intent_version,
        },
    }])
    await provider.generate_structured(prompt, ProviderStoryContextAnalysisResult)

    captured = provider.requests[0]
    assert passage_text in captured.user_message
    assert captured.user_message.count(passage_text) == 1
    assert '"startLine":71' in captured.user_message
    assert '"endLine":74' in captured.user_message
    assert '"revision":"abc123"' in captured.user_message
    assert '"state":"PASSAGE_PROJECTED"' in captured.user_message
    assert captured.traceability.passage_delivery == {
        "localizedCount": 1,
        "admittedCount": 1,
        "projectedCount": 1,
        "serializedCount": 1,
        "evictedCount": 0,
        "status": "PASSAGE_SERIALIZED",
        "modelUse": "UNKNOWN",
    }


def test_story_context_prompt_uses_only_java_authored_grounding_contract() -> None:
    request = load_scenario(SCENARIO_ID).prompt_request
    builder = StoryContextAnalysisPromptBuilder()

    prompt = builder.build(request)
    assert "groundingContractVersion\":\"story-context-grounding/v1" in prompt.user_message
    assert "allowedGroundingReferences" in prompt.user_message
    assert "SELECTED KNOWLEDGE" in prompt.user_message

    empty_contract_prompt = builder.build(
        request.model_copy(update={"grounding_contract": {}})
    )
    assert (
        'GROUNDING CONTRACT (AUTHORITATIVE)\n{}\n\n'
        'REQUESTED FILE SCOPE (AUTHORITATIVE)\n'
        '{"files":[],"groundingReferences":"ALL_AUTHORIZED_REFERENCES"}\n\n'
        'SELECTED KNOWLEDGE'
    ) in empty_contract_prompt.user_message


def test_investigation_prompt_bounds_range_reads_and_empty_evidence_final() -> None:
    base_request = load_scenario(SCENARIO_ID).prompt_request
    request = base_request.model_copy(update={
        "metadata": {
            **base_request.metadata,
            "investigation": {
                "initialized": True,
                "protocolVersion": "story-context-agent-protocol/v2",
                "executionId": str(base_request.ai_task_id),
                "parentTaskId": str(base_request.ai_task_id),
                "scope": {"projectSlug": "devlog-ai", "revision": "revision-1", "allowedPathPrefixes": ["docs"]},
                "budget": {
                    "maximumSteps": 2, "maximumRetrievalCalls": 2, "maximumEvidenceItems": 10,
                    "maximumBytes": 10000, "maximumTokens": 2000, "maximumElapsedMillis": 60000,
                    "maximumProviderOutputTokens": 4000,
                },
                "usage": {
                    "steps": 0, "retrievalCalls": 0, "evidenceItems": 0,
                    "bytes": 0, "tokens": 0, "elapsedMillis": 0, "providerOutputTokens": 0,
                },
            },
        },
    })

    prompt = StoryContextAnalysisPromptBuilder().build_investigation(request)

    assert "at most 500 lines" in prompt.user_message
    assert "After any capability result, never return PLAN" in prompt.user_message
    assert "Never use READ_EVIDENCE_RANGE to request a whole document" in prompt.user_message
    assert "If all capability results contain no evidence" in prompt.user_message
    assert "leave its summary empty and its grounding null" in prompt.user_message


def test_requested_file_scope_lists_only_file_grounding_references() -> None:
    builder = StoryContextAnalysisPromptBuilder()

    scope = builder._requested_file_scope(
        {"request": {"files": ["docker-compose.yml"]}},
        {
            "allowedGroundingReferences": [
                {
                    "ref": "docker-compose.yml",
                    "provenance": {"originatingFile": "docker-compose.yml"},
                },
                {
                    "ref": "docs/architecture.md",
                    "provenance": {"originatingFile": "docs/architecture.md"},
                },
            ]
        },
    )

    assert '"files":["docker-compose.yml"]' in scope
    # Story 0245: the mapping shows the alias the model is asked to cite.
    assert '"docker-compose.yml":["R1"]' in scope
    assert "docs/architecture.md" not in scope
    assert "Every finding must cite at least one reference" in scope


def test_story_context_prompt_preserves_core_authorized_generation_parameters() -> None:
    request = load_scenario(SCENARIO_ID).prompt_request.model_copy(
        update={
            "allowed_parameters": {"maxOutputTokens": 4096},
            "model_identifier": "authorized-model",
        }
    )

    prompt = StoryContextAnalysisPromptBuilder().build(request)

    assert prompt.generation_parameters == {"maxOutputTokens": 4096}
    assert prompt.model_identifier == "authorized-model"
    retry = StoryContextAnalysisPromptBuilder().corrective_retry(
        prompt, ValueError("invalid output")
    )
    assert retry.generation_parameters == {"maxOutputTokens": 4096}
    assert retry.model_identifier == "authorized-model"


def test_story_context_prompt_builder_requires_projection_digest() -> None:
    request = load_scenario(SCENARIO_ID).prompt_request.model_copy(
        update={"projection_digest": None}
    )

    with pytest.raises(PromptConstructionError, match="projectionDigest is invalid"):
        StoryContextAnalysisPromptBuilder().build(request)


def test_story_context_prompt_requires_evidence_ledger_and_safe_retry() -> None:
    request = load_scenario(SCENARIO_ID).prompt_request.model_copy(
        update={
            "grounding_contract": {
                "groundingContractVersion": "story-context-grounding/v1",
                "allowedGroundingReferences": [{"type":"REPOSITORY_EVIDENCE","ref":"docker-compose.yml","scope":"PROJECT_REVISION","project":"test-project","revision":"abc123","provenance":{"sourceType":"REPOSITORY"},"trust":"TECHNICAL_EVIDENCE","coreReference":"docker-compose.yml","taskReference":"docker-compose.yml"}],
                "causalAnswerRequired": True,
                "causalContractVersion": "V2",
                "causalQuestion": {"source":"ADR-A","target":"Component-B","relationAsked":"CAUSAL","answerRequired": True},
            }
        }
    )
    builder = StoryContextAnalysisPromptBuilder()
    prompt = builder.build(request)
    assert "Build a causal evidence ledger in this order" in prompt.system_message
    assert "causalAnswerRequired=true" in prompt.user_message
    retry = builder.corrective_retry(prompt, ValueError("classification exceeds defensible evidence level"))
    assert "SEMANTIC_SUPPORT_ERROR" in retry.user_message
    assert "downgrade the claim to NOT_ESTABLISHED" in retry.user_message
    assert "do not invent evidence" in retry.user_message


def test_question_aware_projection_is_presented_as_primary_prompt_objective() -> None:
    request = load_scenario(SCENARIO_ID).prompt_request
    projection = dict(request.selected_knowledge)
    for key in ("request", "requestEcho", "scope"):
        projection[key] = {**projection[key], "question": "Which evidence explains the polling behavior?"}
    projection["contractVersion"] = "story-context-agent-projection/v2"
    projection["projectionVersion"] = "sca/v2"
    projection["policy"] = {"compositionVersion": "ctx/v1", "projectionVersion": "sca/v2"}

    from app.schemas.story_context_agent_projection import _projection_digest
    projection["projectionDigest"] = _projection_digest(projection)
    prompt = StoryContextAnalysisPromptBuilder().build(
        request.model_copy(update={"selected_knowledge": projection})
    )

    assert "QUESTION\nWhich evidence explains the polling behavior?" in prompt.user_message
    assert "INTENT\nID: engineering-story-context-analysis" in prompt.user_message
    assert "QUESTION\nengineering-story-context-analysis" not in prompt.user_message
    assert "Answer the QUESTION before providing broader context" in prompt.user_message
    assert "question-specific evidence" in prompt.user_message
    assert "first sentence of objectiveUnderstanding.summary" in prompt.user_message
    assert "implementationQuestions item" in prompt.user_message
    assert "first sentence of objectiveUnderstanding.summary must say NOT_ESTABLISHED" in prompt.user_message


def test_truncated_projection_requires_explicit_abstention() -> None:
    request = load_scenario(SCENARIO_ID).prompt_request
    projection = dict(request.selected_knowledge)
    for key in ("request", "requestEcho", "scope"):
        projection[key] = {**projection[key], "question": "What exact implementation decision explains the runtime dependency?"}
    projection["accounting"] = {**projection["accounting"], "truncated": True}
    projection["contractVersion"] = "story-context-agent-projection/v2"
    projection["projectionVersion"] = "sca/v2"
    projection["policy"] = {"compositionVersion": "ctx/v1", "projectionVersion": "sca/v2"}

    from app.schemas.story_context_agent_projection import _projection_digest
    projection["projectionDigest"] = _projection_digest(projection)
    prompt = StoryContextAnalysisPromptBuilder().build(
        request.model_copy(update={"selected_knowledge": projection})
    )

    assert "TRUNCATED CONTEXT SAFETY RULE (AUTHORITATIVE)" in prompt.user_message
    assert "first sentence of objectiveUnderstanding.summary MUST begin with NOT_ESTABLISHED" in prompt.user_message
    assert "A mention of Docker Compose" in prompt.user_message


def test_story_context_contract_exposes_implementation_preparation() -> None:
    schema = ProviderStoryContextAnalysisResult.model_json_schema()

    assert "implementationPreparation" in schema["properties"]
    preparation = schema["$defs"]["ImplementationPreparation"]
    assert set(preparation["properties"]) == {"affectedFiles", "constraints", "testPlan"}


def test_corrective_retry_preserves_bounded_grounding_failure_code() -> None:
    request = load_scenario(SCENARIO_ID).prompt_request
    prompt = StoryContextAnalysisPromptBuilder().build(request)

    class RequestedFileScopeError(ValueError):
        failure_category = "GROUNDING_ERROR"
        failure_code = "GROUNDING_REQUESTED_FILE_SCOPE"

    retry = StoryContextAnalysisPromptBuilder().corrective_retry(
        prompt, RequestedFileScopeError("finding is outside requested scope")
    )

    assert "Failure category: GROUNDING_ERROR" in retry.user_message
    assert "Failure code: GROUNDING_REQUESTED_FILE_SCOPE" in retry.user_message


def test_finding_reference_schema_requires_positional_path() -> None:
    from pydantic import ValidationError
    from app.schemas.story_context_analysis import ClassificationEntry, ProviderClassificationEntry

    for reference in ("objectiveUnderstanding", "architectureFindings[0]", "impactedComponentFindings[12]"):
        ProviderClassificationEntry.model_validate(
            {"findingReference": reference, "classification": "FACTUAL_EXTRACTION", "grounded": True}
        )
    for reference in ("architecture:three-treatments", "architectureFindings", "missingInformation[0]"):
        with pytest.raises(ValidationError):
            ProviderClassificationEntry.model_validate(
                {"findingReference": reference, "classification": "FACTUAL_EXTRACTION", "grounded": True}
            )
    # Stored and adapted results (e.g. causalAssessment) keep the permissive internal entry.
    ClassificationEntry.model_validate(
        {"findingReference": "causalAssessment", "classification": "AI_INTERPRETATION", "grounded": True}
    )
    schema = ProviderStoryContextAnalysisResult.model_json_schema()
    assert "pattern" in schema["$defs"]["ProviderClassificationEntry"]["properties"]["findingReference"]


def test_one_shot_and_investigation_prompts_state_output_classification_rule() -> None:
    base_request = load_scenario(SCENARIO_ID).prompt_request
    one_shot = StoryContextAnalysisPromptBuilder().build(base_request)
    investigation_request = base_request.model_copy(update={
        "metadata": {
            **base_request.metadata,
            "investigation": {
                "initialized": True,
                "protocolVersion": "story-context-agent-protocol/v2",
                "executionId": str(base_request.ai_task_id),
                "parentTaskId": str(base_request.ai_task_id),
                "scope": {"projectSlug": "devlog-ai", "revision": "revision-1", "allowedPathPrefixes": ["docs"]},
                "budget": {
                    "maximumSteps": 2, "maximumRetrievalCalls": 2, "maximumEvidenceItems": 10,
                    "maximumBytes": 10000, "maximumTokens": 2000, "maximumElapsedMillis": 60000,
                    "maximumProviderOutputTokens": 4000,
                },
                "usage": {
                    "steps": 0, "retrievalCalls": 0, "evidenceItems": 0,
                    "bytes": 0, "tokens": 0, "elapsedMillis": 0, "providerOutputTokens": 0,
                },
            },
        },
    })
    investigation = StoryContextAnalysisPromptBuilder().build_investigation(investigation_request)

    for prompt in (one_shot, investigation):
        assert "OUTPUT CLASSIFICATION RULE" in prompt.user_message
        assert "architectureFindings[0]" in prompt.user_message
        assert "Copy classification and grounded verbatim" in prompt.user_message


def test_corrective_retry_restates_classification_rule_only_for_classification_failures() -> None:
    request = load_scenario(SCENARIO_ID).prompt_request
    builder = StoryContextAnalysisPromptBuilder()
    prompt = builder.build(request)
    rule_marker = "The failure concerns outputClassification"

    classification_retry = builder.corrective_retry(
        prompt, ValueError("outputClassification references unknown item: architecture:three-treatments")
    )
    other_retry = builder.corrective_retry(prompt, ValueError("Invalid confidence level: VERY_HIGH"))
    investigation_retry = builder.investigation_corrective_retry(
        prompt, ValueError("outputClassification disagrees with grounding: objectiveUnderstanding")
    )

    assert rule_marker in classification_retry.user_message
    assert rule_marker not in other_retry.user_message
    assert rule_marker in investigation_retry.user_message


def test_prompts_require_verbatim_references_and_retry_restates_rule() -> None:
    request = load_scenario(SCENARIO_ID).prompt_request
    builder = StoryContextAnalysisPromptBuilder()
    prompt = builder.build(request)
    marker = "The failure concerns an evidence reference that is not authorized"

    assert "REFERENCE COPY RULE" in prompt.user_message
    assert "including any @revision suffix" in prompt.user_message

    unknown = "Uncertainty references unknown evidence: document:source:docs/story.md"
    assert marker in builder.investigation_corrective_retry(prompt, ValueError(unknown)).user_message
    assert marker in builder.corrective_retry(prompt, ValueError(unknown)).user_message
    assert marker not in builder.corrective_retry(prompt, ValueError("Invalid confidence level")).user_message


def test_citable_references_list_exactly_the_typed_allow_list_in_core_order() -> None:
    """Story 0243: the prompt carries the exact, exhaustive citable reference list."""
    from app.prompts.story_context_analysis import citable_references

    contract = {"allowedGroundingReferences": [
        {"ref": "file:s:backend/A.java@r"}, {"ref": "document:s:docs/ADR-006.md@r"},
        {"ref": "file:s:backend/A.java@r"}, {"other": "x"}, "bad"]}

    assert citable_references(contract) == ["file:s:backend/A.java@r", "document:s:docs/ADR-006.md@r"]
    assert citable_references(None) == []
    block = StoryContextAnalysisPromptBuilder()._citable_references_block(contract)
    assert block.startswith("CITABLE REFERENCES (EXACT, EXHAUSTIVE, AUTHORITATIVE)")
    assert "- R1 = file:s:backend/A.java@r" in block
    assert "- R2 = document:s:docs/ADR-006.md@r" in block
    assert "merely mentioned" in block


def test_requested_directory_scope_maps_the_files_under_it() -> None:
    """Story 0243: a requested directory is not an empty mapping."""
    import json

    projection = {"request": {"files": ["backend/pkg"]}}
    contract = {"allowedGroundingReferences": [
        {"ref": "file:s:backend/pkg/usecase/A.java@r",
         "provenance": {"originatingFile": "backend/pkg/usecase/A.java"}},
        {"ref": "file:s:frontend/B.ts@r", "provenance": {"originatingFile": "frontend/B.ts"}}]}

    scope = json.loads(StoryContextAnalysisPromptBuilder()._requested_file_scope(projection, contract))

    assert scope["groundingReferences"]["backend/pkg"] == ["R1"]


def test_corrective_retry_quotes_rejected_references() -> None:
    """Story 0243: an unknown-reference retry names what must not be emitted again."""
    from app.prompts.story_context_analysis import _unknown_reference_retry_rule

    rule = _unknown_reference_retry_rule(
        "Objective understanding references unknown evidence: "
        "['file:s/ai-engine/app/schemas/x.py@r', 'file:s:ai-engine/app/schemas/y.py@r']")

    assert "UNKNOWN REFERENCE CORRECTION" in rule
    assert "- file:s/ai-engine/app/schemas/x.py@r" in rule
    assert "- file:s:ai-engine/app/schemas/y.py@r" in rule
    assert _unknown_reference_retry_rule("some other failure") == ""


def test_investigation_prompt_and_retry_carry_citable_references() -> None:
    """Story 0244: the investigation FINAL step gets the Story 0243 citable list and retry rule."""
    base_request = load_scenario(SCENARIO_ID).prompt_request
    request = base_request.model_copy(update={
        "metadata": {
            **base_request.metadata,
            "investigation": {
                "initialized": True,
                "protocolVersion": "story-context-agent-protocol/v2",
                "executionId": str(base_request.ai_task_id),
                "parentTaskId": str(base_request.ai_task_id),
                "scope": {"projectSlug": "devlog-ai", "revision": "revision-1", "allowedPathPrefixes": ["docs"]},
                "budget": {
                    "maximumSteps": 2, "maximumRetrievalCalls": 2, "maximumEvidenceItems": 10,
                    "maximumBytes": 10000, "maximumTokens": 2000, "maximumElapsedMillis": 60000,
                    "maximumProviderOutputTokens": 4000,
                },
            },
        },
        "grounding_contract": {
            **(base_request.grounding_contract or {}),
            "allowedGroundingReferences": [{"ref": "file:s:docs/A.md@r"}],
        },
    })
    builder = StoryContextAnalysisPromptBuilder()

    prompt = builder.build_investigation(request, [{
        "actionId": "action-1",
        "kind": "SEARCH_EVIDENCE",
        "outcome": "RESULTS",
        "projectSlug": "devlog",
        "revision": "revision-1",
        "evidence": [{
            "reference": "file:s:docs/A.md@r",
            "path": "docs/A.md",
            "revision": "revision-1",
            "summary": "Grounded evidence",
            "citable": True,
        }],
        "groundingContract": {"allowedGroundingReferences": [{"ref": "file:s:docs/A.md@r"}]},
        "groundingDigest": "a" * 64,
    }], final_required=True)
    retry = builder.investigation_corrective_retry(
        prompt, ValueError("Finding references unknown evidence: ['file:s:docs/B.md@r']"))

    assert "CITABLE REFERENCES (EXACT, EXHAUSTIVE, AUTHORITATIVE)" in prompt.user_message
    assert "- R1 = file:s:docs/A.md@r" in prompt.user_message
    assert '"reference":"R1"' in prompt.user_message
    assert "groundingDigest" not in prompt.user_message
    assert "UNKNOWN REFERENCE CORRECTION" in retry.user_message
    assert "- file:s:docs/B.md@r" in retry.user_message


def test_investigation_reasoning_view_keeps_evidence_but_omits_validation_envelopes() -> None:
    import json

    from app.prompts.story_context_analysis import StoryContextAnalysisPromptBuilder

    request = load_scenario(SCENARIO_ID).prompt_request
    projection = request.selected_knowledge
    builder = StoryContextAnalysisPromptBuilder()
    compact = builder._reasoning_projection(projection)
    serialized = json.dumps(compact, ensure_ascii=False)

    assert compact["request"]["intent"] == projection["request"]["intent"]
    assert compact["context"]["repositoryEvidence"] == projection["context"]["repositoryEvidence"]
    assert compact["freshness"]["sourceRevision"] == projection["freshness"]["sourceRevision"]
    assert compact["contextLimitations"]["truncated"] == projection["accounting"]["truncated"]
    assert "groundingCandidates" not in serialized
    assert "requestEcho" not in serialized
    assert "projectionDigest" not in serialized
    assert "usedTokens" not in serialized
    repository_context = compact["context"].get("repositoryContext")
    if repository_context:
        assert "evidence" not in repository_context


def test_investigation_action_reasoning_view_omits_grounding_contract_only() -> None:
    from app.prompts.story_context_analysis import StoryContextAnalysisPromptBuilder

    reference = "retrieved:docs/architecture.md@revision-1"
    result = {
        "protocolVersion": "story-context-agent-protocol/v2",
        "executionId": "00000000-0000-0000-0000-000000000001",
        "parentTaskId": "00000000-0000-0000-0000-000000000002",
        "actionId": "search-1",
        "kind": "SEARCH_EVIDENCE",
        "projectSlug": "devlog",
        "revision": "revision-1",
        "outcome": "RESULTS",
        "evidence": [{
            "reference": reference, "revision": "revision-1", "path": "docs/architecture.md",
            "summary": "Relevant architecture", "content": "The cited source text.",
            "citable": True,
        }],
        "groundingContract": {
            "groundingContractVersion": "story-context-grounding/v1",
            "allowedGroundingReferences": [{"ref": reference, "provenance": {"large": "validation-only"}}],
        },
        "groundingDigest": "a" * 64,
        "argumentCapture": "QUERY_OMITTED_HASHED",
        "querySha256": "b" * 64,
    }

    compact = StoryContextAnalysisPromptBuilder()._reasoning_action_results(
        [result],
        {"allowedGroundingReferences": [{"ref": reference}]},
    )

    assert compact == [{
        "actionId": "search-1", "kind": "SEARCH_EVIDENCE", "outcome": "RESULTS",
        "projectSlug": "devlog", "revision": "revision-1",
        "evidence": [{**result["evidence"][0], "reference": "R1"}],
    }]


def test_investigation_prompt_uses_provider_schema_without_textual_schema_copy() -> None:
    request = load_scenario(SCENARIO_ID).prompt_request
    request = request.model_copy(update={
        "metadata": {
            **request.metadata,
            "investigation": {
                "initialized": True,
                "protocolVersion": "story-context-agent-protocol/v2",
                "executionId": str(request.ai_task_id),
                "parentTaskId": str(request.ai_task_id),
                "scope": {"projectSlug": "devlog", "revision": "revision-1"},
                "budget": {
                    "maximumSteps": 1, "maximumRetrievalCalls": 1, "maximumEvidenceItems": 1,
                    "maximumBytes": 1000, "maximumTokens": 100, "maximumElapsedMillis": 1000,
                    "maximumProviderOutputTokens": 1000,
                },
            },
        }
    })

    prompt = StoryContextAnalysisPromptBuilder().build_investigation(request)

    assert "provider's attached structured-output schema" in prompt.user_message
    assert "EXPECTED OUTPUT SCHEMA" not in prompt.user_message
    assert prompt.expected_output_schema




def test_unknown_alias_is_quoted_in_retry() -> None:
    """Story 0245: an unknown alias is named in the correction."""
    from app.prompts.story_context_analysis import _unknown_reference_retry_rule

    rule = _unknown_reference_retry_rule("Finding X references unknown evidence: ['R42']")

    assert "- R42" in rule
