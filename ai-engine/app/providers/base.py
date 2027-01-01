import asyncio
from dataclasses import dataclass, field
from datetime import datetime
import logging
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel
from app.core.story_context_timing import require_time

StructuredOutput = TypeVar("StructuredOutput", bound=BaseModel)

STORY_CONTEXT_INTENT = "engineering-story-context-analysis"
logger = logging.getLogger(__name__)


class OutputAllowanceError(ValueError):
    """Raised when Core did not authorize a usable output allowance."""


def reserve_provider_attempt(request: "Prompt", *, retry: bool = False) -> float | None:
    require_time(request.logical_deadline)
    budget = request.evaluation_budget
    if budget is None:
        return None
    if retry:
        return budget.reserve_provider_retry()
    return budget.remaining_seconds()


def record_provider_network_attempt(request: "Prompt") -> None:
    require_time(request.logical_deadline)
    if request.evaluation_budget is not None:
        request.evaluation_budget.reserve_network_attempt()


def mark_provider_output_unknown(request: "Prompt") -> None:
    if request.evaluation_budget is not None:
        request.evaluation_budget.mark_output_unknown()


async def credential_io(request: "Prompt", operation, *args):
    """Keep local credential-store waits outside the v3 event loop."""
    if request.logical_deadline is None:
        return operation(*args)
    require_time(request.logical_deadline)
    return await asyncio.to_thread(operation, *args)


def effective_output_tokens(
    request: "Prompt", fallback: int, story_context_ceiling: int | None = None,
) -> int:
    """Use Core's allowance for Story Context instead of a local fallback."""
    value = request.generation_parameters.get("maxOutputTokens")
    task_id = request.traceability.ai_task_id
    if request.intent_id == STORY_CONTEXT_INTENT:
        if story_context_ceiling is not None:
            fallback = story_context_ceiling
        if isinstance(value, bool) or not isinstance(value, int) or not 256 <= value <= 32_768:
            logger.warning(
                "Story Context output allowance rejected",
                extra={
                    "event": "story_context_output_allowance_rejected",
                    "taskId": task_id,
                    "intent": request.intent_id,
                    "authorizedOutputTokens": value if isinstance(value, int) and not isinstance(value, bool) else None,
                    "outputParameterSource": "CORE_AUTHORIZED",
                },
            )
            raise OutputAllowanceError("Story Context output allowance was not authorized by Core")
        if isinstance(fallback, bool) or not isinstance(fallback, int) or not 256 <= fallback <= 32_768:
            logger.warning(
                "Story Context local output ceiling is invalid",
                extra={
                    "event": "story_context_output_allowance_rejected",
                    "taskId": task_id,
                    "intent": request.intent_id,
                    "authorizedOutputTokens": value,
                    "configuredOutputTokens": fallback,
                    "outputParameterSource": "ENGINE_CONFIGURATION",
                },
            )
            raise OutputAllowanceError("Story Context local output ceiling is invalid")
        effective = min(value, fallback)
        investigation_limit = request.generation_parameters.get(
            "investigationRemainingOutputTokens"
        )
        if investigation_limit is not None:
            if (isinstance(investigation_limit, bool)
                    or not isinstance(investigation_limit, int)
                    or not 256 <= investigation_limit <= 32_768):
                raise OutputAllowanceError(
                    "Story Context investigation output allowance is invalid"
                )
            effective = min(effective, investigation_limit)
        if request.evaluation_budget is not None:
            effective = min(
                effective, request.evaluation_budget.remaining_output_tokens(value)
            )
        logger.info(
            "Story Context output allowance resolved",
            extra={
                "event": "story_context_output_allowance_resolved",
                "taskId": task_id,
                "intent": request.intent_id,
                "authorizedOutputTokens": value,
                "configuredOutputTokens": fallback,
                "investigationRemainingOutputTokens": investigation_limit,
                "effectiveOutputTokens": effective,
                "outputParameterSource": (
                    "CORE_AUTHORIZED"
                    if effective == value
                    else "CORE_AUTHORIZED_CAPPED_BY_ENGINE_CONFIGURATION"
                ),
            },
        )
        return effective
    effective = value if isinstance(value, int) else fallback
    if request.evaluation_budget is not None:
        effective = request.evaluation_budget.remaining_output_tokens(effective)
    logger.info(
        "LLM output allowance resolved",
        extra={
            "event": "llm_output_allowance_resolved",
            "taskId": task_id,
            "intent": request.intent_id,
            "authorizedOutputTokens": value if isinstance(value, int) else None,
            "effectiveOutputTokens": effective,
            "configuredOutputTokens": fallback,
            "outputParameterSource": "REQUEST" if isinstance(value, int) else "ENGINE_CONFIG",
        },
    )
    return effective


@dataclass(frozen=True)
class ProviderGenerationResult:
    output: Any
    raw_output: str | None
    started_at: datetime
    completed_at: datetime
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    response_status: str | None = None
    incomplete_reason: str | None = None


@dataclass(frozen=True)
class GenerationPolicy:
    maximum_insight_count: int
    maximum_output_size: int
    structured_output_required: bool = True


@dataclass(frozen=True)
class PromptTraceability:
    request_id: str
    correlation_id: str
    ai_task_id: str
    analysis_id: str
    intent_id: str
    intent_version: str
    context_digest: str
    analysis_context_id: str | None
    profile_id: str | None
    profile_version: str | None
    selection_digest: str | None = None
    projection_digest: str | None = None
    projection_version: str | None = None
    scope: dict[str, Any] | None = None
    freshness: dict[str, Any] | None = None
    grounding_digest: str | None = None
    protocol_version: str | None = None
    passage_delivery: dict[str, Any] | None = None


@dataclass(frozen=True)
class Prompt:
    prompt_id: str
    prompt_version: str
    intent_id: str
    intent_version: str
    system_message: str
    user_message: str
    expected_output_schema: dict[str, Any]
    generation_policy: GenerationPolicy
    traceability: PromptTraceability
    content_digest: str
    generation_parameters: dict[str, Any] = field(default_factory=dict)
    model_identifier: str | None = None
    evaluation_budget: Any | None = None
    logical_deadline: float | None = None


class LlmProvider(Protocol):
    async def generate_structured(
        self,
        request: Prompt,
        response_model: type[StructuredOutput],
    ) -> StructuredOutput:
        ...

    @property
    def provider_name(self) -> str: ...

    @property
    def model_identifier(self) -> str: ...
