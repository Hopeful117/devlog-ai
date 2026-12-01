"""Story 0270 AC2: embedding configuration descriptor makes no provider call."""

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.main import app
from app.providers import gemini_embeddings, openai as openai_provider

SECRET = "AIzaSy-test-secret-key-value-0123456789"


async def _describe(settings: Settings) -> dict:
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/embeddings/configuration")
        assert response.status_code == 200
        assert SECRET not in response.text
        return response.json()
    finally:
        app.dependency_overrides.pop(get_settings, None)


@pytest.fixture(autouse=True)
def forbid_providers_and_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("describing the configuration must not construct a provider or call the network")

    monkeypatch.setattr(gemini_embeddings.GeminiEmbeddingProvider, "__init__", refuse)
    monkeypatch.setattr(openai_provider.OpenAiLlmProvider, "__init__", refuse)
    original_send = httpx.AsyncClient.send

    async def guarded_send(self: httpx.AsyncClient, request: httpx.Request, *args: object, **kwargs: object):
        if request.url.host != "test":
            raise AssertionError(f"unexpected network request to {request.url.host}")
        return await original_send(self, request, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "send", guarded_send)


@pytest.mark.asyncio
async def test_gemini_configuration_is_described_from_constants() -> None:
    body = await _describe(Settings(llm_provider="openai_chatgpt", embedding_provider="gemini",
                                    embedding_api_key=SECRET))

    assert body == {
        "configured_provider": "gemini",
        "requested_model": "gemini-embedding-2",
        "resolved_model": "models/gemini-embedding-2",
        "dimensions": 1536,
        "vector_space_profile": "asymmetric-search-text-v1",
        "credential_configured": True,
    }


@pytest.mark.asyncio
async def test_openai_configuration_declares_no_resolved_model() -> None:
    independent = await _describe(Settings(llm_provider="openai_chatgpt", embedding_provider="openai",
                                           embedding_api_key=SECRET))
    via_llm = await _describe(Settings(llm_provider="openai", llm_api_key=SECRET))

    for body in (independent, via_llm):
        assert body["configured_provider"] == "openai"
        assert body["resolved_model"] is None
        assert body["vector_space_profile"] == "default-v1"
        assert body["credential_configured"] is True


@pytest.mark.asyncio
async def test_unconfigured_embedding_provider_is_reported_as_absent() -> None:
    body = await _describe(Settings(llm_provider="openai_chatgpt"))

    assert body == {
        "configured_provider": None,
        "requested_model": None,
        "resolved_model": None,
        "dimensions": None,
        "vector_space_profile": None,
        "credential_configured": False,
    }
