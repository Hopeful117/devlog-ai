from uuid import uuid4
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.providers.mock import MockLlmProvider
from app.schemas.binding import BindingRegistrationRequest
from app.schemas.query_understanding import (
    QueryUnderstandingRequest,
    QueryUnderstandingResult,
)
from app.services.binding_registry import BindingRegistry
from app.services.query_understanding_service import QueryUnderstandingService


def request(**overrides):
    values = {
        "executionId": uuid4(),
        "credentialBindingId": uuid4(),
        "provider": "chatgpt",
        "modelIdentifier": "oauth-model",
        "allowedParameters": {},
        "question": "Where is authorization enforced?",
        "questionDigest": "a" * 64,
        "contractVersion": "query-understanding/v1",
    }
    values.update(overrides)
    return values


def test_query_understanding_result_is_bounded_and_metadata_free():
    result = QueryUnderstandingResult(
        reformulation="authorization enforcement boundary",
        concepts=["credential binding", "authorization"],
    )

    assert result.reformulation == "authorization enforcement boundary"
    assert result.concepts == ["credential binding", "authorization"]


def test_query_understanding_contract_rejects_unbounded_output_and_extra_fields():
    with pytest.raises(ValidationError):
        QueryUnderstandingResult(
            reformulation="x",
            concepts=["x"] * 9,
        )

    with pytest.raises(ValidationError):
        QueryUnderstandingRequest(**request(grounding={"reference": "must not be here"}))


@pytest.mark.asyncio
async def test_query_understanding_requires_the_exact_core_credential_binding(tmp_path):
    execution_id = uuid4()
    binding_id = uuid4()
    registry = BindingRegistry(str(tmp_path / "bindings.sqlite3"))
    registry.register(BindingRegistrationRequest(
        bindingId=binding_id,
        taskId=execution_id,
        provider="chatgpt",
        credentialHandle="opaque-handle",
        expiresAt=datetime.now(timezone.utc) + timedelta(minutes=5),
    ))
    provider = MockLlmProvider(outputs=[{
        "reformulation": "authorization enforcement boundary",
        "concepts": ["credential binding"],
    }])
    service = QueryUnderstandingService(provider=provider, binding_registry=registry)

    result = await service.understand(QueryUnderstandingRequest(**request(
        executionId=execution_id,
        credentialBindingId=binding_id,
        provider="openai_chatgpt",
    )))

    assert result.reformulation == "authorization enforcement boundary"
    assert len(provider.requests) == 1


@pytest.mark.asyncio
async def test_query_understanding_rejects_a_mismatched_binding_before_generation(tmp_path):
    execution_id = uuid4()
    registry = BindingRegistry(str(tmp_path / "bindings.sqlite3"))
    registry.register(BindingRegistrationRequest(
        bindingId=uuid4(),
        taskId=execution_id,
        provider="chatgpt",
        credentialHandle="opaque-handle",
        expiresAt=datetime.now(timezone.utc) + timedelta(minutes=5),
    ))
    provider = MockLlmProvider(outputs=[{
        "reformulation": "authorization enforcement boundary",
        "concepts": ["credential binding"],
    }])
    service = QueryUnderstandingService(provider=provider, binding_registry=registry)

    with pytest.raises(ValueError, match="binding is not valid"):
        await service.understand(QueryUnderstandingRequest(**request(
            executionId=execution_id,
            provider="openai_chatgpt",
        )))

    assert provider.requests == []
