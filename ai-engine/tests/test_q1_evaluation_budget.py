from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.services.q1_evaluation_budget import (
    Q1BudgetLimits,
    Q1BudgetExhausted,
    Q1EvaluationBudget,
)


LIMITS = {
    "maxModelTurns": 2,
    "maxProviderCalls": 3,
    "maxToolOrActionOperations": 1,
    "maxReadBytesPerOperation": 64000,
    "maxReadTokensPerOperation": 8000,
    "maxWallClockSeconds": 120,
    "maxOutputTokensPerResponse": 32768,
}


def make_budget(*, provider_output_limit: int | None = None) -> Q1EvaluationBudget:
    return Q1EvaluationBudget(
        limits=Q1BudgetLimits.from_metadata(LIMITS),
        deadline_at=datetime.now(timezone.utc) + timedelta(seconds=30),
        provider_output_limit=provider_output_limit,
    )


def test_v2_contract_has_no_read_token_requirement_and_keeps_other_limits():
    metadata = {
        "q1Evaluation": {
            "contract": "devlog-ai-q1-technical-budgets-v2",
            "deadlineAt": (datetime.now(timezone.utc) + timedelta(seconds=30)).isoformat(),
            "technicalBudgets": {
                "maxModelTurns": 8,
                "maxProviderCalls": 8,
                "maxToolOrActionOperations": 8,
                "maxReadBytesPerOperation": 64_000,
                "maxWallClockSeconds": 120,
                "maxOutputTokensPerResponse": 32_768,
            },
        }
    }
    budget = Q1EvaluationBudget.from_submission_metadata(metadata)
    assert budget is not None
    assert budget.limits.max_read_bytes == 64_000
    assert budget.limits.max_read_tokens is None
    accounting = budget.accounting()
    assert accounting["contract"] == "devlog-ai-q1-technical-budgets-v2"
    assert accounting["budget"]["maxReadBytesPerOperation"] == 64_000
    assert "maxReadTokensPerOperation" not in accounting["budget"]


def test_q1_budget_reserves_generation_and_retries_separately():
    budget = make_budget()
    budget.reserve_model_turn()
    budget.reserve_network_attempt()
    budget.reserve_provider_retry()
    budget.reserve_network_attempt()

    accounting = budget.accounting()
    assert accounting["modelTurns"] == 1
    assert accounting["generations"] == 1
    assert accounting["providerCalls"] == 2
    assert accounting["providerRetries"] == 1
    assert accounting["networkAttempts"] == 2


def test_q1_budget_reserves_operations_before_dispatch():
    budget = make_budget()
    budget.reserve_operation()
    with pytest.raises(Q1BudgetExhausted, match="maxToolOrActionOperations"):
        budget.reserve_operation()


def test_q1_budget_fails_closed_when_output_usage_is_unmeasured():
    budget = make_budget(provider_output_limit=100)
    budget.mark_output_unknown()
    with pytest.raises(Q1BudgetExhausted, match="unknown"):
        budget.reserve_model_turn()


def test_q1_budget_deadline_is_process_local_and_enforced():
    budget = make_budget()
    budget.deadline_monotonic = 0
    with pytest.raises(Q1BudgetExhausted, match="maxWallClockSeconds"):
        budget.reserve_model_turn()


def test_q1_budget_concurrent_generation_reservations_never_exceed_limit():
    limits = Q1BudgetLimits.from_metadata({**LIMITS, "maxModelTurns": 8, "maxProviderCalls": 8})
    budget = Q1EvaluationBudget(
        limits=limits,
        deadline_at=datetime.now(timezone.utc) + timedelta(seconds=30),
    )

    def reserve():
        try:
            budget.reserve_model_turn()
            return True
        except Q1BudgetExhausted:
            return False

    with ThreadPoolExecutor(max_workers=16) as pool:
        outcomes = list(pool.map(lambda _: reserve(), range(32)))

    assert sum(outcomes) == 8
    accounting = budget.accounting()
    assert accounting["modelTurns"] == accounting["generations"] == 8
    assert accounting["providerCalls"] == 8
    with pytest.raises(Q1BudgetExhausted, match="maxModelTurns"):
        budget.reserve_model_turn()


def test_q1_accounting_identifies_provider_free_test_double():
    budget = Q1EvaluationBudget(
        limits=Q1BudgetLimits.from_metadata(LIMITS),
        deadline_at=datetime.now(timezone.utc) + timedelta(seconds=30),
        provider_identity="q1-scripted",
        provider_execution_mode="IN_PROCESS_TEST_DOUBLE",
    )
    budget.reserve_model_turn()
    budget.record_output_tokens(17)

    accounting = budget.accounting()
    assert accounting["providerExecutionMode"] == "IN_PROCESS_TEST_DOUBLE"
    assert accounting["providerIdentity"] == "q1-scripted"
    assert accounting["providerOutputTokenMeasurement"] == "DETERMINISTIC_TEST_FIXTURE"
    assert accounting["providerOutputTokens"] == 17
    assert accounting["networkAttempts"] == 0
