"""Provider-free Story 0282 projection-to-mock-boundary bridge.

Reads a Core-produced projection from stdin, captures the constructed request
only in memory, and writes bounded measurements (never prompt text) to stdout.
"""

from __future__ import annotations

import asyncio
import json
import math
import sys
from dataclasses import asdict
from typing import Any

from app.prompts.story_context_analysis import StoryContextAnalysisPromptBuilder
from app.providers.mock import MockLlmProvider
from app.schemas.story_context_agent_projection import _projection_digest
from app.schemas.story_context_analysis import ProviderStoryContextAnalysisResult
from evaluations.loader import load_scenario


SCENARIO_ID = "engineering-story-context-analysis-v1"


async def capture(payload: dict[str, Any]) -> dict[str, Any]:
    projection = payload["projection"]
    expected_markers = payload.get("expectedMarkers", {})
    baseline_texts = payload.get("baselineTexts", {})
    baseline_statuses = payload.get("baselineStatuses", {})
    request = load_scenario(
        SCENARIO_ID,
        verify_current_contract=False,
    ).prompt_request
    projection = dict(projection)
    if projection.get("projectionDigest") != _projection_digest(projection):
        raise AssertionError("Core projection digest changed before Python consumption")
    request = request.model_copy(update={
        "selected_knowledge": projection,
        "metadata": {
            **request.metadata,
            "projectionVersion": projection["projectionVersion"],
        },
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
    message = captured.user_message
    serialized_request = json.dumps(asdict(captured), ensure_ascii=False, separators=(",", ":"), default=str)
    evidence = projection["context"]["repositoryEvidence"]
    passages = [
        item for item in evidence
        if isinstance(item.get("content"), dict)
        and isinstance(item["content"].get("passage"), dict)
        and item["content"]["passage"].get("state") == "PASSAGE_PROJECTED"
        and isinstance(item["content"].get("text"), str)
    ]
    passage_metrics = []
    grounding = projection["groundingCandidates"]["repositoryEvidence"]
    allowed = {
        item["reference"]["ref"]: item
        for item in grounding
        if isinstance(item, dict) and isinstance(item.get("reference"), dict)
    }
    for item in passages:
        text = item["content"]["text"]
        serialized_text = json.dumps(text, ensure_ascii=False, separators=(",", ":"))
        occurrence_count = message.count(serialized_text)
        if occurrence_count != 1:
            raise AssertionError(
                "serialized projected passage occurrence count at mock boundary was "
                f"{occurrence_count} for {item['reference']}"
            )
        passage = item["content"]["passage"]
        for field in ("startLine", "endLine", "revision", "state"):
            serialized_field = (
                json.dumps(field, separators=(",", ":"))
                + ":"
                + json.dumps(passage[field], ensure_ascii=False, separators=(",", ":"))
            )
            if serialized_field not in message:
                raise AssertionError(f"serialized passage metadata missing {field}")
        segments = passage.get("segments", [])
        if segments:
            for segment in segments:
                for field in ("startLine", "endLine", "textStartOffset", "textEndOffset"):
                    serialized_field = (
                        json.dumps(field, separators=(",", ":"))
                        + ":"
                        + json.dumps(segment[field], separators=(",", ":"))
                    )
                    if serialized_field not in message:
                        raise AssertionError(f"serialized passage segment missing {field}")
        authorized = allowed.get(item["reference"])
        if authorized is None:
            raise AssertionError("passage reference is absent from the Core grounding allow-list")
        if authorized.get("trust") not in {"TRUSTED", "HUMAN_AUTHORED", "TECHNICAL_EVIDENCE"}:
            raise AssertionError("passage trust tier is not eligible")
        if authorized["trust"] not in message:
            raise AssertionError("Core trust tier is absent from serialized request")
        passage_metrics.append({
            "reference": item["reference"],
            "path": item.get("provenance", {}).get("originatingFile"),
            "segments": passage.get("segments", []),
            "characters": len(text),
            "utf8Bytes": len(text.encode("utf-8")),
        })
    for path, markers in expected_markers.items():
        matching = [item for item in passages
                    if item.get("provenance", {}).get("originatingFile") == path]
        selected_text = "\n".join(item["content"]["text"] for item in matching)
        for marker in markers:
            if payload.get("requireMarkers", True) and marker not in selected_text:
                # The exact JSON-escaped text was verified in the captured request above.
                raise AssertionError(f"expected passage marker absent for {path}: {marker}")
    baseline_delivered = {
        path: [marker for marker in markers
               if marker in baseline_texts.get(path, "")]
        for path, markers in expected_markers.items()
    }
    after_delivered = {
        path: [marker for marker in markers
               if marker in "\n".join(
                   item["content"]["text"] for item in passages
                   if item.get("provenance", {}).get("originatingFile") == path
               )]
        for path, markers in expected_markers.items()
    }
    useful_units = [marker for markers in after_delivered.values() for marker in markers]
    useful_characters = sum(map(len, useful_units))
    return {
        "scenario": payload["scenario"],
        "passageCount": len(passages),
        "passageCharacters": sum(len(item["content"]["text"]) for item in passages),
        "passageBytes": sum(
            len(item["content"]["text"].encode("utf-8")) for item in passages
        ),
        "serializedRequestCharacters": len(message),
        "serializedRequestBytes": len(message.encode("utf-8")),
        "completeMockRequestBytes": len(serialized_request.encode("utf-8")),
        "completeMockRequestEstimatedTokens": math.ceil(len(serialized_request) / 4),
        "usefulUnits": len(useful_units),
        "usefulBytes": sum(len(unit.encode("utf-8")) for unit in useful_units),
        "usefulEstimatedTokens": math.ceil(useful_characters / 4),
        "projectionBytes": len(json.dumps(projection, ensure_ascii=False, separators=(",", ":")).encode("utf-8")),
        "estimatedTokens": math.ceil(len(message) / 4),
        "tokenEstimateStatus": "LOCAL_CHAR_DIV_4_ESTIMATE",
        "serializedCount": len(passages),
        "serializedObservation": "MOCK_PROVIDER_REQUEST_CAPTURED_IN_MEMORY",
        "modelUse": "UNKNOWN",
        "passages": passage_metrics,
        "beforeAfter": {
            "baselineSelectedArtifacts": len(baseline_texts),
            "passageSelectedArtifacts": len(passages),
            "baselineCharacters": sum(len(text) for text in baseline_texts.values()),
            "passageCharacters": sum(len(item["content"]["text"]) for item in passages),
            "baselineStatuses": baseline_statuses,
            "expectedMarkersBefore": baseline_delivered,
            "expectedMarkersAfter": after_delivered,
            "serializedRequestBytesAfter": len(message.encode("utf-8")),
            "tokenEstimateAfter": math.ceil(len(message) / 4),
            "tokenEstimateStatus": "LOCAL_CHAR_DIV_4_ESTIMATE",
            "externalProviderUsage": "NOT_OBSERVED",
            "otherEvidenceRegression": "NOT_ASSESSED_BY_SINGLE_SCENARIO_CAPTURE",
        },
    }


def main() -> None:
    payload = json.load(sys.stdin)
    print(json.dumps(asyncio.run(capture(payload)), separators=(",", ":")))


if __name__ == "__main__":
    main()
