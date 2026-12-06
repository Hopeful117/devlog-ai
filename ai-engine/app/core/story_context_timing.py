"""Local enforcement of Core's temporal envelope for investigation v3."""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from math import isfinite
from time import monotonic


TEMPORAL_CONTRACT = "story-context-temporal-envelope/v1"


class LogicalDeadlineExceeded(TimeoutError):
    failure_code = "INVESTIGATION_LOGICAL_DEADLINE_EXCEEDED"
    failure_category = "PROVIDER_ERROR"


def positive_seconds(value) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value) and value > 0:
        return value
    return None


def generation_limit_seconds(provider: str, transport_timeout: float, retries: int) -> float | None:
    """Derive a cap to enforce, not an estimate of transport completion."""
    timeout = positive_seconds(transport_timeout)
    if timeout is None:
        return None
    if provider == "openai_chatgpt":
        return 2 * timeout  # At most one OAuth refresh followed by one stream.
    if provider == "mock":
        return timeout
    if provider in {"openai", "openrouter", "anthropic", "gemini"} and retries >= 0:
        # All four use the same capped exponential retry delay.
        delay = sum(min(2**attempt, 10) for attempt in range(min(retries, 4)))
        return (1 + retries) * timeout + delay + max(0, retries - 4) * 10
    return None


class InvestigationTiming:
    def __init__(self, investigation: dict, generation_limit, action_limit, callback_limit,
                 *, evaluation_end: float | None = None) -> None:
        self.started = monotonic()
        self.task_end = self.started
        self.budget_end = self.started
        self.absolute_expiry: datetime | None = None
        self.generation_limit = positive_seconds(generation_limit)
        self.action_limit = positive_seconds(action_limit)
        self.callback_limit = positive_seconds(callback_limit)
        envelope = investigation.get("temporalEnvelope")
        budget = investigation.get("budget")
        elapsed = budget.get("maximumElapsedMillis") if isinstance(budget, dict) else None
        if (not isinstance(envelope, dict) or envelope.get("contractVersion") != TEMPORAL_CONTRACT
                or not isinstance(elapsed, int) or isinstance(elapsed, bool) or elapsed <= 0):
            return
        try:
            issued = self._instant(envelope["issuedAt"])
            deadline = self._instant(envelope["deadlineAt"])
            if "permissionsExpireAt" in envelope:
                deadline = min(deadline, self._instant(envelope["permissionsExpireAt"]))
        except (KeyError, ValueError):
            return
        # A slower engine wall clock cannot give more than Core issued.
        self.absolute_expiry = deadline
        self.task_end += max(0, (deadline - max(issued, datetime.now(timezone.utc))).total_seconds())
        self.budget_end += elapsed / 1000
        if evaluation_end is not None:
            self.budget_end = min(self.budget_end, evaluation_end)

    @staticmethod
    def _instant(value) -> datetime:
        if not isinstance(value, str):
            raise ValueError("Core instant is missing")
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.utcoffset() is None:
            raise ValueError("Core instant has no time zone")
        return result

    def work_end(self) -> float:
        # Callback is outside the cumulative investigation usage but inside
        # the task lifetime.
        return min(self.budget_end, self.task_deadline() - (self.callback_limit or 0))

    def task_deadline(self) -> float:
        if self.absolute_expiry is not None:
            wall_remaining = (self.absolute_expiry - datetime.now(timezone.utc)).total_seconds()
            self.task_end = min(self.task_end, monotonic() + wall_remaining)
        return self.task_end

    def can_preserve_final(self, operation_limit: float | None) -> bool:
        return (
            self.generation_limit is not None
            and self.callback_limit is not None
            and operation_limit is not None
            and self.work_end() - monotonic() > operation_limit + 2 * self.generation_limit
        )

    def generation_deadline(self, *, final_required: bool, corrective: bool) -> float:
        now = monotonic()
        generation_limit = self.generation_limit
        end = self.work_end()
        if not final_required:
            if not self.can_preserve_final(generation_limit):
                raise LogicalDeadlineExceeded("Cannot preserve temporal capacity for FINAL")
            end -= 2 * generation_limit
        elif not corrective and generation_limit is not None and end - now >= 2 * generation_limit:
            end -= generation_limit
        return min(end, now + generation_limit) if generation_limit is not None else end

    def action_deadline(self) -> float:
        if not self.can_preserve_final(self.action_limit):
            raise LogicalDeadlineExceeded("Cannot preserve temporal capacity after an action")
        return min(monotonic() + self.action_limit, self.work_end() - 2 * self.generation_limit)

    def callback_deadline(self) -> float:
        now = monotonic()
        end = self.task_deadline()
        return min(end, now + self.callback_limit) if self.callback_limit is not None else end


def require_time(deadline: float | None) -> None:
    if deadline is not None and monotonic() >= deadline:
        raise LogicalDeadlineExceeded("Logical operation deadline elapsed")


@asynccontextmanager
async def logical_operation(deadline: float | None):
    if deadline is None:
        yield
        return
    require_time(deadline)
    timer = asyncio.timeout(max(0, deadline - monotonic()))
    try:
        async with timer:
            yield
            require_time(deadline)
    except TimeoutError as error:
        if timer.expired():
            raise LogicalDeadlineExceeded("Logical operation deadline elapsed") from error
        raise
    if timer.expired():
        raise LogicalDeadlineExceeded("Logical operation deadline elapsed")
