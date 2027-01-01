from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace as dataclass_replace
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import logging
from time import monotonic
from typing import Any, Awaitable, Callable
from uuid import UUID, uuid4

from pydantic import BaseModel
from pydantic import ValidationError

from app.providers.base import LlmProvider, Prompt, ProviderGenerationResult
from app.schemas.interaction_trace import AiInteractionTrace
from app.services.q1_evaluation_budget import Q1EvaluationBudget
from app.core.story_context_timing import LogicalDeadlineExceeded, logical_operation, require_time


_SECRET_PATTERNS = (
    re.compile(r"(?i)(authorization\s*:\s*bearer\s+)[^\s]+"),
    re.compile(r"(?i)((?:api[_-]?key|password|secret|token)\s*[:=]\s*)[^\s,;]+"),
    re.compile(r"\bsk-[A-Za-z0-9_-]+\b"),
)

logger = logging.getLogger(__name__)


def _failure_category(error: Exception) -> str:
    explicit = getattr(error, "failure_category", None)
    if explicit:
        return explicit
    message = str(error).casefold()
    if isinstance(error, ValidationError):
        if any(term in message for term in ("defensible evidence", "relationship support", "causalclassification", "evidencebasis")):
            return "SEMANTIC_SUPPORT_ERROR"
        return "STRUCTURAL_CONTRACT_ERROR"
    if "json" in message or "schema" in message:
        return "FORMAT_ERROR"
    return "PROVIDER_ERROR"


def _failure_code(error: Exception) -> str:
    explicit = getattr(error, "failure_code", None)
    if isinstance(explicit, str) and explicit:
        return explicit[:80]
    return _failure_category(error)


def _failure_message(error: Exception) -> str:
    retry_message = getattr(error, "retry_message", None)
    if isinstance(retry_message, str):
        return retry_message[:5000]
    if isinstance(error, ValidationError):
        # Pydantic v2 can leave str(error) empty for provider-native structured
        # outputs. Preserve bounded field-level diagnostics for Core traces.
        try:
            return json.dumps(error.errors(include_url=False), default=str)[:5000]
        except Exception:
            return "Structured output validation failed"
    return str(error)[:5000]


def redact_sensitive_text(value: str | None) -> str | None:
    if value is None:
        return None
    redacted = value
    for pattern in _SECRET_PATTERNS:
        redacted = pattern.sub(r"\1[REDACTED]" if pattern.groups else "[REDACTED]", redacted)
    return redacted


def _redact(value: Any) -> Any:
    if isinstance(value, str):
        return redact_sensitive_text(value)
    if isinstance(value, dict):
        return {str(key): _redact(nested) for key, nested in value.items()}
    if isinstance(value, list):
        return [_redact(nested) for nested in value]
    return value


def _json_value(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return _redact(value.model_dump(mode="json", by_alias=True))
    return _redact(value)


def _grounding_fingerprint(selected_knowledge: dict[str, object]) -> str:
    grounding = {
        "facts": sorted(
            str(item.get("id"))
            for item in selected_knowledge.get("selectedFacts", [])
            if isinstance(item, dict) and item.get("id") is not None
        ),
        "observations": sorted(
            str(item.get("id"))
            for item in selected_knowledge.get("selectedObservations", [])
            if isinstance(item, dict) and item.get("id") is not None
        ),
    }
    return hashlib.sha256(
        json.dumps(grounding, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@dataclass
class InteractionTraceCollector:
    provider: LlmProvider
    submission: Any

    def __post_init__(self) -> None:
        self.traces: list[AiInteractionTrace] = []
        self.serialized_prompt_utf8_bytes: list[int] = []
        self._retry_reason: str | None = None
        self._accounted_provider_generations = 0
        self.evaluation_budget = Q1EvaluationBudget.from_submission_metadata(
            getattr(self.submission, "metadata", {}),
            provider_identity=str(getattr(self.provider, "provider_name", "unknown")),
            provider_execution_mode=str(
                getattr(self.provider, "evaluation_execution_mode", "NETWORK_PROVIDER")
            ),
        )

    @property
    def diagnostic(self) -> bool:
        return os.getenv("AI_TRACE_LEVEL", "NORMAL").upper() == "DIAGNOSTIC"

    def retry(self, reason: Exception) -> None:
        self._retry_reason = _failure_code(reason)

    @property
    def provider_output_tokens(self) -> int:
        return sum(
            trace.output_tokens for trace in self.traces
            if isinstance(trace.output_tokens, int) and trace.output_tokens >= 0
        )

    @property
    def last_provider_output_tokens(self) -> int:
        """Return only the output of the generation immediately preceding an action."""
        if not self.traces:
            return 0
        value = self.traces[-1].output_tokens
        return value if isinstance(value, int) and value >= 0 else 0

    def provider_accounting_delta(self) -> tuple[int, int, int]:
        pending = self.traces[self._accounted_provider_generations:]
        if any(trace.output_tokens is None for trace in pending):
            raise ValueError("Provider output token measurement is required for investigation accounting")
        return len(pending), sum(getattr(trace, "duration_ms", 0) for trace in pending), sum(
            trace.output_tokens for trace in pending
        )

    def account_provider_generations(self, count: int) -> None:
        if count < 0 or self._accounted_provider_generations + count > len(self.traces):
            raise ValueError("Invalid provider generation accounting boundary")
        self._accounted_provider_generations += count

    async def generate_and_validate(
        self,
        prompt: Prompt,
        response_model: type[BaseModel],
        validator: Callable[[BaseModel], None],
    ) -> BaseModel:
        started_at = datetime.now(timezone.utc)
        started_monotonic = monotonic()
        attempt = len(self.traces) + 1
        interaction_type = "INITIAL_GENERATION" if attempt == 1 else "CORRECTIVE_RETRY"
        generation: ProviderGenerationResult | None = None
        parsed: BaseModel | None = None
        status = "SUCCEEDED"
        failure_category: str | None = None
        failure_code: str | None = None
        failure_message: str | None = None
        execution_phase = "PROVIDER"
        provider_status: str | None = None
        incomplete_reason: str | None = None
        budget = self.evaluation_budget
        if budget is not None:
            budget.reserve_model_turn()
            budget.remaining_seconds()
        self.serialized_prompt_utf8_bytes.append(
            len((prompt.system_message + "\n\n" + prompt.user_message).encode("utf-8"))
        )
        try:
            logger.info(
                "AI provider generation started",
                extra={
                    "event": "AI_PROVIDER_GENERATION_STARTED",
                    "taskId": str(self.submission.ai_task_id),
                    "taskCorrelationId": str(self.submission.correlation_id),
                    "attempt": attempt,
                    "intent": self.submission.intent.id,
                    "provider": self.provider.provider_name,
                    "model": self.provider.model_identifier,
                    "phase": "PROVIDER",
                },
            )
            async with logical_operation(prompt.logical_deadline):
                if budget is None:
                    generation = await self._generate(prompt, response_model)
                else:
                    budget_prompt = dataclass_replace(prompt, evaluation_budget=budget)
                    async with asyncio.timeout(budget.remaining_seconds()):
                        generation = await self._generate(budget_prompt, response_model)
                    budget.record_output_tokens(generation.output_tokens)
            try:
                parsed = response_model.model_validate(generation.output)
            except Exception:
                execution_phase = "PARSING"
                status = "PARSING_FAILED"
                failure_category = "FORMAT_ERROR"
                failure_code = "FORMAT_ERROR"
                require_time(prompt.logical_deadline)
                raise
            try:
                validator(parsed)
            except Exception as validation_error:
                execution_phase = "VALIDATION"
                status = "VALIDATION_FAILED"
                failure_category = _failure_category(validation_error)
                failure_code = _failure_code(validation_error)
                require_time(prompt.logical_deadline)
                raise
            require_time(prompt.logical_deadline)
            logger.info(
                "AI provider generation completed",
                extra={
                    "event": "AI_PROVIDER_GENERATION_COMPLETED",
                    "taskId": str(self.submission.ai_task_id),
                    "taskCorrelationId": str(self.submission.correlation_id),
                    "attempt": attempt,
                    "intent": self.submission.intent.id,
                    "provider": self.provider.provider_name,
                    "model": self.provider.model_identifier,
                    "phase": "VALIDATION",
                },
            )
            return parsed
        except asyncio.CancelledError:
            if prompt.logical_deadline is not None:
                status = "PROVIDER_FAILED"
                failure_category = "PROVIDER_ERROR"
                failure_code = "CANCELLED"
                if budget is not None and generation is None:
                    budget.mark_output_unknown()
            raise
        except Exception as error:
            measured_usage = getattr(error, "usage", None)
            if generation is None and isinstance(measured_usage, dict):
                generation = ProviderGenerationResult(
                    output=None,
                    raw_output=getattr(error, "raw_output", None),
                    started_at=getattr(error, "started_at", started_at),
                    completed_at=getattr(error, "completed_at", datetime.now(timezone.utc)),
                    input_tokens=measured_usage.get("input_tokens"),
                    output_tokens=measured_usage.get("output_tokens"),
                    total_tokens=measured_usage.get("total_tokens"),
                )
                if budget is not None:
                    budget.record_output_tokens(generation.output_tokens)
            if budget is not None and generation is None:
                # A failed or timed-out call may have reached the provider and
                # consumed output. It stays charged as an invocation, and C
                # fails closed before another generation when aggregate output
                # accounting is required.
                budget.mark_output_unknown()
            failure_message = _failure_message(error)
            failure_code = (_failure_code(error) if isinstance(error, LogicalDeadlineExceeded)
                            else failure_code or _failure_code(error))
            provider_status = getattr(error, "provider_status", None)
            incomplete_reason = getattr(error, "incomplete_reason", None)
            if failure_category is None:
                if isinstance(error, ValidationError):
                    status = "PARSING_FAILED"
                    failure_category = _failure_category(error)
                elif measured_usage is not None and incomplete_reason is None \
                        and provider_status is None:
                    status = "PARSING_FAILED"
                    execution_phase = "PARSING"
                    failure_category = getattr(error, "failure_category", "FORMAT_ERROR")
                else:
                    status = "PROVIDER_FAILED"
                    failure_category = _failure_category(error)
            logger.exception(
                "AI provider generation failed",
                extra={
                    "event": "AI_PROVIDER_GENERATION_FAILED",
                    "taskId": str(self.submission.ai_task_id),
                    "taskCorrelationId": str(self.submission.correlation_id),
                    "attempt": attempt,
                    "intent": self.submission.intent.id,
                    "provider": self.provider.provider_name,
                    "model": self.provider.model_identifier,
                    "phase": execution_phase,
                    "outcome": failure_code,
                    "providerStatus": provider_status,
                    "incompleteReason": incomplete_reason,
                },
            )
            raise
        finally:
            completed_at = datetime.now(timezone.utc)
            self.traces.append(
                self._trace(
                    prompt,
                    attempt,
                    interaction_type,
                    started_at,
                    completed_at,
                    status,
                    failure_category,
                    failure_code,
                    failure_message,
                    generation,
                    parsed,
                    execution_phase,
                    provider_status,
                    incomplete_reason,
                    (max(0, int((monotonic() - started_monotonic) * 1000))
                     if prompt.logical_deadline is not None else None),
                )
            )
            self._retry_reason = None

    def evaluation_accounting(self) -> dict[str, Any] | None:
        return self.evaluation_budget.accounting() if self.evaluation_budget is not None else None

    async def _generate(
        self, prompt: Prompt, response_model: type[BaseModel]
    ) -> ProviderGenerationResult:
        traced = getattr(self.provider, "generate_structured_with_trace", None)
        if traced is not None:
            return await traced(prompt, response_model)
        started_at = datetime.now(timezone.utc)
        output = await self.provider.generate_structured(prompt, response_model)
        return ProviderGenerationResult(
            output=output,
            raw_output=None,
            started_at=started_at,
            completed_at=datetime.now(timezone.utc),
            input_tokens=None,
            output_tokens=None,
            total_tokens=None,
        )

    def _trace(
        self,
        prompt: Prompt,
        attempt: int,
        interaction_type: str,
        started_at: datetime,
        completed_at: datetime,
        status: str,
        failure_category: str | None,
        failure_code: str | None,
        failure_message: str | None,
        generation: ProviderGenerationResult | None,
        parsed: BaseModel | None,
        execution_phase: str,
        provider_status: str | None,
        incomplete_reason: str | None,
        monotonic_duration_ms: int | None = None,
    ) -> AiInteractionTrace:
        knowledge = self.submission.selected_knowledge
        diagnostic = self.diagnostic
        return AiInteractionTrace(
            id=uuid4(),
            attempt=attempt,
            interaction_type=interaction_type,
            trace_level="DIAGNOSTIC" if diagnostic else "NORMAL",
            provider=self.provider.provider_name,
            model_identifier=self.provider.model_identifier,
            intent=self.submission.intent.id,
            intent_version=self.submission.intent.version,
            prompt_version=prompt.prompt_version,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=(monotonic_duration_ms if monotonic_duration_ms is not None
                         else max(0, int((completed_at - started_at).total_seconds() * 1000))),
            validation_status=status,
            failure_category=failure_category,
            failure_code=failure_code,
            retry_reason=self._retry_reason,
            selected_knowledge_fingerprint=prompt.traceability.context_digest,
            prompt_fingerprint=prompt.content_digest,
            selected_fact_count=len(knowledge.get("selectedFacts", [])),
            selected_observation_count=len(knowledge.get("selectedObservations", [])),
            selected_insight_count=len(knowledge.get("selectedInsights", [])),
            selected_engineering_event_count=len(knowledge.get("selectedEngineeringEvents", [])),
            grounding_fingerprint=_grounding_fingerprint(knowledge),
            input_tokens=generation.input_tokens if generation else None,
            output_tokens=generation.output_tokens if generation else None,
            total_tokens=generation.total_tokens if generation else None,
            trace_id=None,
            span_id=None,
            system_prompt=redact_sensitive_text(prompt.system_message) if diagnostic else None,
            user_prompt=redact_sensitive_text(prompt.user_message) if diagnostic else None,
            raw_model_response=redact_sensitive_text(generation.raw_output)
            if diagnostic and generation else None,
            parsed_model_response=_json_value(parsed) if diagnostic and parsed else None,
            # Failure diagnostics are needed to distinguish contract failures in normal runs;
            # prompts and raw provider output remain diagnostic-level only.
            validation_diagnostics=redact_sensitive_text(failure_message) if failure_message else None,
            execution_phase=execution_phase,
            provider_status=provider_status or (generation.response_status if generation else None),
            incomplete_reason=incomplete_reason or (generation.incomplete_reason if generation else None),
            measurement_unit="tokens" if generation and generation.total_tokens is not None else "UNKNOWN",
            measurement_status="EXACT" if generation and generation.total_tokens is not None else "UNKNOWN",
        )
