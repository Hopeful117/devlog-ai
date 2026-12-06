"""Provider-free Python half of the Q1 C Python/Core integration harness."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any
from uuid import UUID

from app.clients.core_callback_client import CoreCallbackClient
from app.core.config import Settings
from app.prompts.story_context_analysis import StoryContextAnalysisPromptBuilder
from app.providers.base import LlmProvider, Prompt, ProviderGenerationResult
from app.schemas.ai_task import PromptRequest
from app.schemas.story_context_analysis import ProviderStoryContextAnalysisResult
from app.schemas.story_context_investigation import (
    InvestigationDecisionResponse,
)
from app.services.story_context_analysis_generation_service import StoryContextAnalysisGenerationService
from app.core.story_context_timing import generation_limit_seconds


Q1_C_STATUS = "Q1_C_FULL_INVESTIGATION_INTEGRATION_PASS"


class Q1CBindingError(RuntimeError):
    """Raised when the local Python/Core integration harness fails."""


class ScriptedInvestigationProvider(LlmProvider):
    """Deterministic provider for nominal and bounded lifecycle Core bindings."""

    provider_name = "mock"
    evaluation_execution_mode = "IN_PROCESS_TEST_DOUBLE"
    model_identifier = "q1-c-scripted-v1"

    def __init__(self, submission: PromptRequest, scenario: str = "nominal") -> None:
        if scenario not in {
            "nominal", "invalid-plan-failure", "invalid-plan-recovery", "story0284"
        }:
            raise Q1CBindingError(f"unsupported binding scenario: {scenario}")
        self._submission = submission
        self.scenario = scenario
        self._turn = 0
        self.decisions: list[dict[str, Any]] = []

    async def generate_structured(self, request: Prompt, response_model: type[Any]) -> Any:
        return response_model.model_validate(self._next_output(request))

    def _next_output(self, request: Prompt) -> dict[str, Any]:
        self._turn += 1
        if self.scenario == "story0284":
            output = self._story0284_next(request)
        elif self.scenario == "nominal" and self._turn == 1:
            output = self._plan()
        elif self.scenario == "nominal" and self._turn == 2:
            output = self._read_action()
        elif self.scenario == "nominal" and self._turn == 3:
            output = self._final(request)
        elif self.scenario == "invalid-plan-failure" and self._turn in {1, 2}:
            output = self._invalid_plan()
        elif self.scenario == "invalid-plan-recovery" and self._turn == 1:
            output = self._invalid_plan()
        elif self.scenario == "invalid-plan-recovery" and self._turn == 2:
            output = self._recovery_plan()
        elif self.scenario == "invalid-plan-recovery" and self._turn == 3:
            output = self._final(request, require_dynamic_evidence=True)
        else:
            raise Q1CBindingError(
                f"unexpected scripted generation {self._turn} for {self.scenario}"
            )
        self.decisions.append(output)
        return output

    async def generate_structured_with_trace(
        self, request: Prompt, response_model: type[Any]
    ) -> ProviderGenerationResult:
        from datetime import datetime, timezone

        started = datetime.now(timezone.utc)
        output = self._next_output(request)
        output_token_schedule = {
            "nominal": 100,
            "invalid-plan-failure": (1_194, 700),
            "invalid-plan-recovery": (1_194, 300, 300),
            "story0284": 100,
        }
        output_tokens = output_token_schedule[self.scenario]
        if isinstance(output_tokens, tuple):
            output_tokens = output_tokens[self._turn - 1]
        input_tokens = None if self.scenario == "story0284" else 200
        return ProviderGenerationResult(
            # Central validation captures malformed output together with this
            # measured usage rather than losing it inside the provider fixture.
            output=output,
            raw_output=json.dumps(output, sort_keys=True),
            started_at=started,
            completed_at=datetime.now(timezone.utc),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=None if input_tokens is None else input_tokens + output_tokens,
            response_status="COMPLETED",
        )

    def _investigation(self) -> dict[str, Any]:
        value = self._submission.metadata.get("investigation")
        if not isinstance(value, dict):
            raise Q1CBindingError("Core submission did not contain investigation state")
        return value

    def _scope(self) -> dict[str, Any]:
        value = self._investigation().get("scope")
        if not isinstance(value, dict):
            raise Q1CBindingError("Core submission did not contain investigation scope")
        return {
            key: value[key]
            for key in ("projectSlug", "revision", "allowedPathPrefixes")
            if key in value
        }

    def _budget(self) -> dict[str, Any]:
        value = self._investigation().get("budget")
        if not isinstance(value, dict):
            raise Q1CBindingError("Core submission did not contain investigation budget")
        return value

    def _base_action(self, action_id: str, purpose: str) -> dict[str, Any]:
        scope = self._scope()
        budget = self._budget()
        return {
            "actionId": action_id,
            "projectSlug": scope["projectSlug"],
            "revision": scope["revision"],
            "purpose": purpose,
            "resultLimit": min(2, budget["maximumEvidenceItems"]),
            "maximumBytes": min(10_000, budget["maximumBytes"]),
            "maximumTokens": min(2_000, budget["maximumTokens"]),
        }

    def _plan(self) -> dict[str, Any]:
        investigation = self._investigation()
        scope = self._scope()
        budget = self._budget()
        prefix = scope["allowedPathPrefixes"][0]
        search = {
            **self._base_action("q1-search", "Locate the Core Story Context evidence."),
            "kind": "SEARCH_EVIDENCE",
            "query": "Core",
            "pathPrefix": prefix,
        }
        read = {
            **self._base_action("q1-read", "Read the authorized Story Context evidence range."),
            "kind": "READ_EVIDENCE_RANGE",
            "path": "docs/q1.md",
            "startLine": 1,
            "endLine": 2,
        }
        return {
            "phase": "PLAN",
            "plan": {
                "protocolVersion": "story-context-agent-protocol/v2",
                "planId": "q1-c-plan",
                "executionId": investigation["executionId"],
                "parentTaskId": str(self._submission.ai_task_id),
                "scope": scope,
                "budget": budget,
                "actions": [search, read],
            },
        }

    def _invalid_plan(self) -> dict[str, Any]:
        plan = self._plan()
        plan["plan"]["planId"] = "lifecycle-invalid-plan"
        plan["plan"]["actions"] = [
            {
                **plan["plan"]["actions"][0],
                "actionId": f"invalid-action-{index}",
                "query": f"Core evidence {index}",
            }
            for index in range(1, plan["plan"]["budget"]["maximumSteps"] + 2)
        ]
        return plan

    def _recovery_plan(self) -> dict[str, Any]:
        investigation = self._investigation()
        return {
            "phase": "PLAN",
            "plan": {
                "protocolVersion": "story-context-agent-protocol/v2",
                "planId": "lifecycle-recovery-plan",
                "executionId": investigation["executionId"],
                "parentTaskId": str(self._submission.ai_task_id),
                "scope": self._scope(),
                "budget": self._budget(),
                "actions": [{
                    **self._base_action(
                        "lifecycle-search", "Retrieve citable evidence for the investigation."
                    ),
                    "kind": "SEARCH_EVIDENCE",
                    "query": "Core callback",
                    "pathPrefix": self._scope()["allowedPathPrefixes"][0],
                }],
            },
        }

    def _read_action(self) -> dict[str, Any]:
        scope = self._scope()
        return {
            "phase": "ACTION",
            "action": {
                **self._base_action("q1-read", "Read the authorized Story Context evidence range."),
                "kind": "READ_EVIDENCE_RANGE",
                "resultLimit": 1,
                "path": "docs/q1.md",
                "startLine": 1,
                "endLine": 2,
            },
        }

    def _story0284_next(self, request: Prompt) -> dict[str, Any]:
        investigation = self._investigation()
        scope = self._scope()
        budget = self._budget()
        fixture_path = "src/main/java/fixture/cache/CacheRefreshPolicy.java"
        if self._turn == 1:
            return {
                "phase": "ACTION",
                "action": {
                    **self._base_action("story0284-search", "Find the missing cache policy evidence."),
                    "kind": "SEARCH_EVIDENCE",
                    "query": "MAX_STALE_SECONDS maximum stale cache refresh",
                    "pathPrefix": "src/main/java/fixture/cache",
                },
            }
        results = self._prior_results(request)
        if self._turn == 2:
            discovered = [
                evidence.get("path")
                for result in results
                if result.get("kind") == "SEARCH_EVIDENCE"
                for evidence in result.get("evidence", [])
                if isinstance(evidence, dict)
            ]
            if fixture_path not in discovered:
                raise Q1CBindingError(
                    "Core SEARCH_EVIDENCE did not discover the held-out fixture source"
                )
            return {
                "phase": "ACTION",
                "action": {
                    **self._base_action("story0284-read", "Read the exact discovered source line."),
                    "kind": "READ_EVIDENCE_RANGE",
                    "resultLimit": 1,
                    "path": fixture_path,
                    "startLine": 4,
                    "endLine": 4,
                },
            }
        if self._turn == 3:
            read_results = [
                evidence
                for result in results
                if result.get("kind") == "READ_EVIDENCE_RANGE"
                for evidence in result.get("evidence", [])
                if isinstance(evidence, dict)
            ]
            matching = [
                evidence for evidence in read_results
                if evidence.get("path") == fixture_path
                and evidence.get("startLine") == 4
                and evidence.get("endLine") == 4
                and "MAX_STALE_SECONDS = 45" in str(evidence.get("content", ""))
                and evidence.get("citable") is True
            ]
            if len(matching) != 1:
                raise Q1CBindingError(
                    "Core READ_EVIDENCE_RANGE did not return the exact pinned fixture evidence"
                )
            evidence = matching[0]
            return {
                "phase": "FINAL",
                "stopReason": "SUFFICIENT_EVIDENCE",
                "result": self._story0284_final(request, evidence),
            }
        raise Q1CBindingError(f"unexpected Story 0284 generation {self._turn}")

    def _story0284_final(self, request: Prompt, evidence: dict[str, Any]) -> dict[str, Any]:
        reference = evidence["reference"]
        result = self._final(request, require_dynamic_evidence=True)["result"]
        result["objectiveUnderstanding"]["summary"] = (
            "The configured maximum stale-cache duration is 45 seconds."
        )
        result["objectiveUnderstanding"]["grounding"]["evidenceReferences"] = [
            {"reference": reference}
        ]
        result["outputClassification"]["entries"][0]["rationale"] = (
            "MAX_STALE_SECONDS = 45 was returned by the authorized Core range read."
        )
        return result

    def _prior_results(self, request: Prompt) -> list[dict[str, Any]]:
        marker = "PRIOR CAPABILITY RESULTS\n"
        end_marker = "\nDECISION RULES"
        if marker not in request.user_message or end_marker not in request.user_message:
            raise Q1CBindingError("investigation prompt did not expose prior Core results")
        raw = request.user_message.split(marker, 1)[1].split(end_marker, 1)[0]
        value = json.loads(raw)
        if not isinstance(value, list):
            raise Q1CBindingError("prior Core results are not a list")
        return value

    def _final(self, request: Prompt, *, require_dynamic_evidence: bool = False) -> dict[str, Any]:
        results = self._prior_results(request)
        expected_results = (
            2 if self.scenario == "story0284"
            else 1 if require_dynamic_evidence
            else 2
        )
        if len(results) != expected_results or any(
            item.get("outcome") not in {"RESULTS", "EMPTY"} for item in results
        ):
            raise Q1CBindingError("FINAL was requested before the planned Core actions completed")
        traceability = request.traceability
        dynamic_references = [
            item.get("reference")
            for result in results
            for item in result.get("evidence", [])
            if isinstance(item, dict) and isinstance(item.get("reference"), str)
        ]
        if require_dynamic_evidence and not dynamic_references:
            raise Q1CBindingError("recovery FINAL requires evidence returned by the Core action")
        grounding_reference = (
            dynamic_references[0]
            if dynamic_references
            else self._submission.grounding_contract["allowedGroundingReferences"][0]["ref"]
        )
        return {
            "phase": "FINAL",
            "stopReason": "SUFFICIENT_EVIDENCE",
            "result": {
                "objectiveUnderstanding": {
                    "summary": "Core authorization, bounded investigation, and callback persistence were traversed.",
                    "keyDomains": ["authorization", "investigation", "persistence"],
                    "primaryTechnologies": ["Java", "Python"],
                    "architecturalPatterns": ["Core authority", "callback boundary"],
                    "grounding": {
                        "evidenceReferences": [{"reference": grounding_reference}],
                        "classification": "FACTUAL_EXTRACTION",
                        "grounded": True,
                    },
                },
                "architectureFindings": [],
                "decisionFindings": [],
                "evidenceFindings": [],
                "historicalContext": [],
                "constraintFindings": [],
                "impactedComponentFindings": [],
                "uncertainties": [],
                "missingInformation": [],
                "implementationQuestions": [],
                "implementationPreparation": {"affectedFiles": [], "constraints": [], "testPlan": []},
                "confidence": "MEDIUM",
                "provenance": {
                    "contextDigest": traceability.context_digest,
                    "promptVersion": request.intent_version,
                    "provider": self.provider_name,
                    "modelIdentifier": self.model_identifier,
                    "promptContentDigest": "0" * 64,
                    "intentId": request.intent_id,
                    "intentVersion": request.intent_version,
                    "guidanceKeys": [],
                    "executionMetadata": {},
                },
                 "outputClassification": {"entries": [{
                     "findingReference": "objectiveUnderstanding",
                     "classification": "FACTUAL_EXTRACTION",
                     "grounded": True,
                     "rationale": "Grounded in the authorized Core evidence.",
                 }]},
                "causalClaims": [],
                "causalAssessment": None,
            },
        }


class RecordingCoreCallbackClient:
    def __init__(self, delegate: CoreCallbackClient) -> None:
        self._delegate = delegate
        self.events: list[dict[str, Any]] = []

    @property
    def action_limit_seconds(self) -> float:
        return self._delegate.action_limit_seconds

    @property
    def result_limit_seconds(self) -> float:
        return self._delegate.result_limit_seconds

    async def execute_investigation_action(self, ai_task_id: UUID, correlation_id: UUID, action: dict[str, Any]) -> dict[str, Any]:
        self.events.append({"event": "PYTHON_ACTION_REQUESTED", "action": action})
        try:
            result = await self._delegate.execute_investigation_action(ai_task_id, correlation_id, action)
        except Exception as error:
            self.events.append({"event": "PYTHON_ACTION_FAILED", "error": str(error)})
            raise
        self.events.append({"event": "PYTHON_EVIDENCE_RECEIVED", "result": result})
        return result

    async def send_result(self, ai_task_id: UUID, correlation_id: UUID, result: Any) -> Any:
        self.events.append({"event": "PYTHON_FINAL", "result": result.model_dump(mode="json", by_alias=True, exclude_none=True)})
        acknowledgement = await self._delegate.send_result(ai_task_id, correlation_id, result)
        self.events.append({"event": "CORE_CALLBACK_ACKNOWLEDGED", "acknowledgement": acknowledgement.model_dump(mode="json", by_alias=True)})
        return acknowledgement


async def run_binding(
    prompt_path: Path,
    core_url: str,
    secret: str,
    external_job_id: UUID,
    artifact_path: Path,
    scenario: str = "nominal",
) -> dict[str, Any]:
    submission = PromptRequest.model_validate(json.loads(prompt_path.read_text(encoding="utf-8")))
    provider = ScriptedInvestigationProvider(submission, scenario)
    if scenario == "story0284":
        defaults = Settings()
        client = CoreCallbackClient(
            core_url, callback_secret=secret, timeout=defaults.core_callback_timeout_seconds,
            investigation_action_timeout=defaults.core_investigation_action_timeout_seconds,
            max_attempts=defaults.core_callback_max_attempts,
            initial_delay_ms=defaults.core_callback_initial_delay_ms,
            max_delay_ms=defaults.core_callback_max_delay_ms,
        )
        generation_limit = generation_limit_seconds(
            "openai_chatgpt", defaults.llm_timeout_seconds, defaults.llm_max_retries
        )
    else:
        client = CoreCallbackClient(core_url, callback_secret=secret, max_attempts=1)
        generation_limit = None
    callback = RecordingCoreCallbackClient(client)
    service = StoryContextAnalysisGenerationService(
        provider, StoryContextAnalysisPromptBuilder(), callback, generation_limit=generation_limit
    )
    await service.process(submission, external_job_id)
    expected = {
        "nominal": (
            3,
            [
                "PYTHON_ACTION_REQUESTED", "PYTHON_EVIDENCE_RECEIVED",
                "PYTHON_ACTION_REQUESTED", "PYTHON_EVIDENCE_RECEIVED",
                "PYTHON_FINAL", "CORE_CALLBACK_ACKNOWLEDGED",
            ],
            "COMPLETED",
        ),
        "invalid-plan-failure": (
            2, ["PYTHON_FINAL", "CORE_CALLBACK_ACKNOWLEDGED"], "FAILED",
        ),
        "invalid-plan-recovery": (
            3,
            [
                "PYTHON_ACTION_REQUESTED", "PYTHON_EVIDENCE_RECEIVED",
                "PYTHON_FINAL", "CORE_CALLBACK_ACKNOWLEDGED",
            ],
            "COMPLETED",
        ),
        "story0284": (
            3,
            [
                "PYTHON_ACTION_REQUESTED", "PYTHON_EVIDENCE_RECEIVED",
                "PYTHON_ACTION_REQUESTED", "PYTHON_EVIDENCE_RECEIVED",
                "PYTHON_FINAL", "CORE_CALLBACK_ACKNOWLEDGED",
            ],
            "COMPLETED",
        ),
    }
    expected_calls, expected_events, expected_status = expected[scenario]
    if (len(provider.decisions) != expected_calls
            or [item["event"] for item in callback.events] != expected_events):
        raise Q1CBindingError(
            f"Python/Core {scenario} lifecycle had unexpected provider/callback transitions: "
            f"providerCalls={len(provider.decisions)}, events="
            f"{json.dumps(callback.events, sort_keys=True)}"
        )
    result = callback.events[-2]["result"]
    if result.get("status") != expected_status:
        raise Q1CBindingError(
            f"Python generated {result.get('status')} callback for {scenario}, expected {expected_status}"
        )
    acknowledgement = callback.events[-1]["acknowledgement"]
    if not acknowledgement.get("acknowledged") or acknowledgement.get("taskStatus") != expected_status:
        raise Q1CBindingError(f"Core did not accept {scenario} callback: {acknowledgement}")
    expected_output_tokens = {
        "nominal": 300,
        "invalid-plan-failure": 1_894,
        "invalid-plan-recovery": 1_794,
        "story0284": 300,
    }[scenario]
    if result.get("investigationProviderOutputTokens") != expected_output_tokens:
        raise Q1CBindingError(
            f"Python callback reported unexpected output usage for {scenario}: "
            f"{result.get('investigationProviderOutputTokens')}"
        )
    story0284_evidence = None
    if scenario == "story0284":
        read_events = [
            item for item in callback.events
            if item.get("event") == "PYTHON_EVIDENCE_RECEIVED"
            and item.get("result", {}).get("result", {}).get("kind") == "READ_EVIDENCE_RANGE"
        ]
        if len(read_events) != 1:
            raise Q1CBindingError("Story 0284 must execute exactly one Core range read")
        read_evidence = read_events[0]["result"]["result"].get("evidence", [])
        if len(read_evidence) != 1:
            raise Q1CBindingError("Story 0284 Core range read must return exactly one evidence item")
        story0284_evidence = read_evidence[0]
        protocol = result.get("investigationProtocol")
        accounting = protocol.get("serializationAccounting") if isinstance(protocol, dict) else None
        if not isinstance(accounting, dict) or accounting.get("measurementStatus") != "MEASURED":
            raise Q1CBindingError("Story 0284 serialized prompt bytes were not measured")
        values = accounting.get("perGeneration")
        if not isinstance(values, list) or len(values) != 3:
            raise Q1CBindingError("Story 0284 requires one serialized prompt measurement per generation")
        if accounting.get("cumulative") != sum(values):
            raise Q1CBindingError("Story 0284 cumulative serialized prompt bytes do not match generations")
        attempt_accounting = protocol.get("attemptAccounting")
        if not isinstance(attempt_accounting, dict):
            raise Q1CBindingError("Story 0284 attempt accounting is missing")
        logical_generations = attempt_accounting.get("logicalGenerations")
        if logical_generations != {"value": 3, "measurementStatus": "MEASURED"}:
            raise Q1CBindingError("Story 0284 logical generation accounting is inconsistent")
        for boundary in ("oauthRefreshAttempts", "callbackAttempts"):
            metric = attempt_accounting.get(boundary)
            if metric != {"value": None, "measurementStatus": "UNKNOWN"}:
                raise Q1CBindingError(
                    f"Story 0284 uninstrumented {boundary} must remain explicitly unknown"
                )
    artifact = {
        "status": Q1_C_STATUS,
        "observationId": "Q1-C-DEVLOG-ENGINEERING-ANALYST-r1",
        "scenario": scenario,
        "taskId": str(submission.ai_task_id),
        "correlationId": str(submission.correlation_id),
        "runtimePython": "StoryContextAnalysisGenerationService._process_investigation",
        "providerIdentity": f"{provider.provider_name}/{provider.model_identifier}",
        "decisions": provider.decisions,
        "events": callback.events,
        "providerCalls": len(provider.decisions),
        "providerOutputTokens": expected_output_tokens,
        "callbackStatus": result.get("status"),
        "pythonCallback": result,
        "investigationProtocol": result.get("investigationProtocol"),
        "sourceRevision": story0284_evidence.get("revision") if story0284_evidence else None,
        "canonicalEvidenceReference": story0284_evidence.get("reference") if story0284_evidence else None,
        "callbackAcknowledgement": acknowledgement,
        "externalProviderCalls": 0,
        "externalNetworkCalls": 0,
        "localCoreTransport": "HTTP_LOOPBACK_HMAC",
    }
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    artifact_path.write_text(json.dumps(artifact, sort_keys=True, indent=2), encoding="utf-8")
    return artifact


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the provider-free Q1 C Python/Core binding")
    parser.add_argument("--prompt-file", type=Path, required=True)
    parser.add_argument("--core-url", required=True)
    parser.add_argument("--secret", required=True)
    parser.add_argument("--external-job-id", type=UUID, required=True)
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument(
        "--scenario",
        choices=("nominal", "invalid-plan-failure", "invalid-plan-recovery", "story0284"),
        default="nominal",
    )
    args = parser.parse_args()
    asyncio.run(run_binding(
        args.prompt_file, args.core_url, args.secret, args.external_job_id,
        args.artifact, args.scenario
    ))


if __name__ == "__main__":
    main()
