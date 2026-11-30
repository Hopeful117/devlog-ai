from uuid import uuid4
from datetime import datetime, timedelta, timezone
import asyncio

import pytest
from pydantic import ValidationError

from app.providers.mock import MockLlmProvider
from app.schemas.binding import BindingRegistrationRequest
from app.schemas.query_understanding import (
    QueryUnderstandingRequest,
    QueryUnderstandingResult,
)
from app.services.binding_registry import BindingRegistry
from app.services.query_understanding_service import (
    QueryUnderstandingDeadlineExceeded,
    QueryUnderstandingService,
)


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
        "deadlineAt": datetime.now(timezone.utc) + timedelta(seconds=1),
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


@pytest.mark.asyncio
async def test_query_understanding_provider_call_is_cancelled_at_core_deadline(tmp_path):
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

    class SlowProvider:
        provider_name = "chatgpt"
        model_identifier = "test"

        def __init__(self):
            self.calls = 0
            self.cancelled = False

        async def generate_structured(self, prompt, response_model):
            self.calls += 1
            try:
                await asyncio.sleep(0.5)
            except asyncio.CancelledError:
                self.cancelled = True
                raise

    provider = SlowProvider()
    service = QueryUnderstandingService(provider=provider, binding_registry=registry)
    started = asyncio.get_running_loop().time()

    with pytest.raises(QueryUnderstandingDeadlineExceeded):
        await service.understand(QueryUnderstandingRequest(**request(
            executionId=execution_id,
            credentialBindingId=binding_id,
            provider="openai_chatgpt",
            deadlineAt=datetime.now(timezone.utc) + timedelta(milliseconds=100),
        )))

    elapsed = asyncio.get_running_loop().time() - started
    assert 0.07 <= elapsed < 0.35
    assert provider.calls == 1
    assert provider.cancelled


@pytest.mark.asyncio
async def test_expired_core_deadline_does_not_invoke_provider(tmp_path):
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

    class MustNotRunProvider:
        provider_name = "chatgpt"
        model_identifier = "test"

        async def generate_structured(self, prompt, response_model):
            pytest.fail("provider must not run after the Core deadline")

    service = QueryUnderstandingService(provider=MustNotRunProvider(), binding_registry=registry)
    with pytest.raises(QueryUnderstandingDeadlineExceeded):
        await service.understand(QueryUnderstandingRequest(**request(
            executionId=execution_id,
            credentialBindingId=binding_id,
            provider="openai_chatgpt",
            deadlineAt=datetime.now(timezone.utc) - timedelta(milliseconds=1),
        )))
