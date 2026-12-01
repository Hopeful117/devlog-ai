"""Observation-scoped Q1 limits shared by Story Context generation paths.

The controller is intentionally created only for an explicitly marked Q1
submission. Its deadline is derived from a Core-issued UTC deadline, then
converted to a process-local monotonic deadline; monotonic clock values never
cross service boundaries.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import threading
import time
from typing import Any


class Q1BudgetExhausted(RuntimeError):
    def __init__(self, dimension: str):
        super().__init__(f"Q1 evaluation budget exhausted: {dimension}")
        self.dimension = dimension
        self.failure_category = "EVALUATION_BUDGET_EXHAUSTED"
        self.failure_code = "Q1_BUDGET_EXHAUSTED"
        self.retryable = False


@dataclass(frozen=True)
class Q1BudgetLimits:
    max_model_turns: int
    max_provider_calls: int
    max_operations: int
    max_read_bytes: int
    max_read_tokens: int | None
    max_wall_clock_seconds: int
    max_output_tokens_per_response: int

    @classmethod
    def from_metadata(
        cls, values: Any, *, contract: str = "devlog-ai-q1-technical-budgets-v1"
    ) -> "Q1BudgetLimits":
        if not isinstance(values, dict):
            raise ValueError("Q1 evaluation budget is missing")
        names = {
            "max_model_turns": "maxModelTurns",
            "max_provider_calls": "maxProviderCalls",
            "max_operations": "maxToolOrActionOperations",
            "max_read_bytes": "maxReadBytesPerOperation",
            "max_wall_clock_seconds": "maxWallClockSeconds",
            "max_output_tokens_per_response": "maxOutputTokensPerResponse",
        }
        if contract == "devlog-ai-q1-technical-budgets-v1":
            names["max_read_tokens"] = "maxReadTokensPerOperation"
        elif contract != "devlog-ai-q1-technical-budgets-v2":
            raise ValueError("Q1 evaluation budget contract is unsupported")
        result: dict[str, int] = {}
        for target, source in names.items():
            value = values.get(source)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"Q1 evaluation budget {source} must be a positive integer")
            result[target] = value
        result.setdefault("max_read_tokens", None)
        return cls(**result)


@dataclass
class Q1EvaluationBudget:
    limits: Q1BudgetLimits
    deadline_at: datetime
    provider_output_limit: int | None = None
    provider_identity: str = "unknown"
    provider_execution_mode: str = "NETWORK_PROVIDER"
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    model_turns: int = 0
    generations: int = 0
    provider_calls: int = 0
    provider_retries: int = 0
    network_attempts: int = 0
    operations: int = 0
    output_tokens: int = 0
    output_tokens_unknown: bool = False
    started_monotonic: float = field(default_factory=time.monotonic)
    deadline_monotonic: float = field(init=False)

    def __post_init__(self) -> None:
        if self.deadline_at.tzinfo is None:
            raise ValueError("Q1 evaluation deadline must include a timezone")
        remaining = (self.deadline_at - datetime.now(timezone.utc)).total_seconds()
        self.deadline_monotonic = time.monotonic() + max(0.0, remaining)

    @classmethod
    def from_submission_metadata(
        cls, metadata: dict[str, Any], *,
        provider_identity: str = "unknown",
        provider_execution_mode: str = "NETWORK_PROVIDER",
    ) -> "Q1EvaluationBudget | None":
        marker = metadata.get("q1Evaluation")
        if marker is None:
            return None
        if not isinstance(marker, dict) or marker.get("contract") not in {
            "devlog-ai-q1-technical-budgets-v1", "devlog-ai-q1-technical-budgets-v2"
        }:
            raise ValueError("Q1 evaluation marker is malformed")
        limits = Q1BudgetLimits.from_metadata(
            marker.get("technicalBudgets"), contract=marker["contract"]
        )
        raw_deadline = marker.get("deadlineAt")
        if not isinstance(raw_deadline, str):
            raise ValueError("Q1 evaluation deadline is missing")
        deadline = datetime.fromisoformat(raw_deadline.replace("Z", "+00:00"))
        if deadline.tzinfo is None:
            raise ValueError("Q1 evaluation deadline must include a timezone")
        investigation = metadata.get("investigation")
        provider_output_limit = None
        if isinstance(investigation, dict):
            budget = investigation.get("budget")
            value = budget.get("maximumProviderOutputTokens") if isinstance(budget, dict) else None
            if isinstance(value, int) and not isinstance(value, bool) and value > 0:
                provider_output_limit = value
        return cls(
            limits=limits,
            deadline_at=deadline,
            provider_output_limit=provider_output_limit,
            provider_identity=provider_identity,
            provider_execution_mode=provider_execution_mode,
        )

    def remaining_seconds(self) -> float:
        remaining = self.deadline_monotonic - time.monotonic()
        if remaining <= 0:
            raise Q1BudgetExhausted("maxWallClockSeconds")
        return remaining

    def reserve_model_turn(self) -> None:
        with self._lock:
            self._check_deadline()
            if self.model_turns >= self.limits.max_model_turns:
                raise Q1BudgetExhausted("maxModelTurns")
            if self.provider_calls >= self.limits.max_provider_calls:
                raise Q1BudgetExhausted("maxProviderCalls")
            if self.provider_output_limit is not None and self.output_tokens_unknown:
                raise Q1BudgetExhausted("provider output usage is unknown")
            self.model_turns += 1
            self.generations += 1
            self.provider_calls += 1

    def reserve_provider_call(self, *, retry: bool = False) -> float:
        with self._lock:
            remaining = self._remaining_locked()
            if self.provider_calls >= self.limits.max_provider_calls:
                raise Q1BudgetExhausted("maxProviderCalls")
            if self.provider_output_limit is not None and self.output_tokens_unknown:
                raise Q1BudgetExhausted("provider output usage is unknown")
            self.provider_calls += 1
            if retry:
                self.provider_retries += 1
            return remaining

    def reserve_provider_retry(self) -> float:
        return self.reserve_provider_call(retry=True)

    def mark_output_unknown(self) -> None:
        with self._lock:
            self.output_tokens_unknown = True

    def reserve_network_attempt(self) -> None:
        with self._lock:
            self._check_deadline()
            self.network_attempts += 1

    def reserve_operation(self) -> None:
        with self._lock:
            self._check_deadline()
            if self.operations >= self.limits.max_operations:
                raise Q1BudgetExhausted("maxToolOrActionOperations")
            self.operations += 1

    def record_output_tokens(self, value: int | None) -> None:
        with self._lock:
            if value is None:
                self.output_tokens_unknown = True
                return
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                self.output_tokens_unknown = True
                return
            self.output_tokens += value

    def remaining_output_tokens(self, fallback: int) -> int:
        with self._lock:
            self._check_deadline()
            if self.provider_output_limit is None:
                return min(fallback, self.limits.max_output_tokens_per_response)
            if self.output_tokens_unknown:
                raise Q1BudgetExhausted("unmeasured provider output tokens")
            remaining = self.provider_output_limit - self.output_tokens
            if remaining <= 0:
                raise Q1BudgetExhausted("maximumProviderOutputTokens")
            return min(fallback, self.limits.max_output_tokens_per_response, remaining)

    def accounting(self) -> dict[str, Any]:
        with self._lock:
            result = {
                "contract": (
                    "devlog-ai-q1-technical-budgets-v2"
                    if self.limits.max_read_tokens is None
                    else "devlog-ai-q1-technical-budgets-v1"
                ),
                "providerIdentity": self.provider_identity,
                "providerExecutionMode": self.provider_execution_mode,
                "modelTurns": self.model_turns,
                "generations": self.generations,
                "providerCalls": self.provider_calls,
                "providerRetries": self.provider_retries,
                "networkAttempts": self.network_attempts,
                "toolOrActionOperations": self.operations,
                "providerOutputTokens": self.output_tokens if not self.output_tokens_unknown else None,
                "providerOutputTokenMeasurement": (
                    "UNKNOWN" if self.output_tokens_unknown else
                    "DETERMINISTIC_TEST_FIXTURE"
                    if self.provider_execution_mode == "IN_PROCESS_TEST_DOUBLE" else
                    "MEASURED"
                ),
                "deadlineAt": self.deadline_at.isoformat(),
                "elapsedMillis": max(0, int((time.monotonic() - self.started_monotonic) * 1000)),
                "budget": {
                    "maxModelTurns": self.limits.max_model_turns,
                    "maxProviderCalls": self.limits.max_provider_calls,
                    "maxToolOrActionOperations": self.limits.max_operations,
                    "maxReadBytesPerOperation": self.limits.max_read_bytes,
                    "maxWallClockSeconds": self.limits.max_wall_clock_seconds,
                    "maxOutputTokensPerResponse": self.limits.max_output_tokens_per_response,
                },
            }
            if self.limits.max_read_tokens is not None:
                result["budget"]["maxReadTokensPerOperation"] = self.limits.max_read_tokens
            return result

    def _check_deadline(self) -> None:
        self._remaining_locked()

    def _remaining_locked(self) -> float:
        remaining = self.deadline_monotonic - time.monotonic()
        if remaining <= 0:
            raise Q1BudgetExhausted("maxWallClockSeconds")
        return remaining
