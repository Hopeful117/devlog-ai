from __future__ import annotations

import pytest

from app.core import dependencies
from app.core.config import Settings
from app.services.embedding_service import EmbeddingProviderUnavailable


@pytest.mark.parametrize(
    ("provider", "api_key", "message"),
    [
        ("unsupported", "secret-value", "EMBEDDING_PROVIDER"),
        ("openai", None, "EMBEDDING_API_KEY"),
        (None, "secret-value", "EMBEDDING_PROVIDER"),
    ],
)
def test_explicit_embedding_configuration_must_be_valid(
    monkeypatch: pytest.MonkeyPatch,
    provider: str | None,
    api_key: str | None,
    message: str,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai_chatgpt")
    if provider is None:
        monkeypatch.delenv("EMBEDDING_PROVIDER", raising=False)
    else:
        monkeypatch.setenv("EMBEDDING_PROVIDER", provider)
    if api_key is None:
        monkeypatch.delenv("EMBEDDING_API_KEY", raising=False)
    else:
        monkeypatch.setenv("EMBEDDING_API_KEY", api_key)

    with pytest.raises(ValueError, match=message) as error:
        Settings.from_environment()

    assert "secret-value" not in str(error.value)


def test_independent_openai_embedding_provider_uses_its_own_key_and_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        llm_provider="openai_chatgpt",
        llm_model="gpt-5.6-luna",
        llm_api_key=None,
        embedding_provider="openai",
        embedding_api_key="embedding-only-key",
    )
    monkeypatch.setattr(dependencies, "get_settings", lambda: settings)
    captured: dict[str, object] = {}

    class FakeOpenAiProvider:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

        async def embed(self, texts: list[str], model: str) -> list[list[float]]:
            captured["request_model"] = model
            return [[0.0] * 1536 for _ in texts]

        @property
        def embedding_model_identifier(self) -> str:
            return "request-selected"

    monkeypatch.setattr(dependencies, "OpenAiLlmProvider", FakeOpenAiProvider)

    service = dependencies.get_embedding_service()
    assert captured["api_key"] == "embedding-only-key"
    assert captured["model"] == "gpt-5.6-luna"

    from app.schemas.embedding import EmbeddingRequest

    response = pytest.importorskip("asyncio").run(
        service.embed(EmbeddingRequest(texts=["adr"], model="text-embedding-3-small"))
    )
    assert captured["request_model"] == "text-embedding-3-small"
    assert response.dimensions == 1536
    assert response.model == "text-embedding-3-small"


def test_independent_provider_never_falls_back_to_generation_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        llm_provider="openai_chatgpt",
        embedding_provider="openai",
        embedding_api_key=None,
    )
    monkeypatch.setattr(dependencies, "get_settings", lambda: settings)
    monkeypatch.setattr(
        dependencies,
        "build_llm_provider",
        lambda _settings: pytest.fail("generation provider must not be used as fallback"),
    )

    with pytest.raises(ValueError, match="EMBEDDING_API_KEY"):
        dependencies.get_embedding_service()


def test_independent_gemini_embedding_uses_its_dedicated_key_without_generation_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        llm_provider="openai_chatgpt",
        llm_api_key=None,
        embedding_provider="gemini",
        embedding_api_key="dedicated-gemini-embedding-key",
    )
    monkeypatch.setattr(dependencies, "get_settings", lambda: settings)
    captured: dict[str, object] = {}

    class FakeGeminiEmbeddingProvider:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(dependencies, "GeminiEmbeddingProvider", FakeGeminiEmbeddingProvider)
    monkeypatch.setattr(
        dependencies,
        "build_llm_provider",
        lambda _settings: pytest.fail("generation provider must not be used for embeddings"),
    )

    service = dependencies.get_embedding_service()
    assert isinstance(service, dependencies.EmbeddingService)
    assert captured == {
        "api_key": "dedicated-gemini-embedding-key",
        "timeout_seconds": settings.llm_timeout_seconds,
    }


def test_unset_independent_configuration_preserves_chatgpt_embedding_unavailability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(llm_provider="openai_chatgpt")
    monkeypatch.setattr(dependencies, "get_settings", lambda: settings)
    service = dependencies.get_embedding_service()

    async def assert_unavailable() -> None:
        from app.schemas.embedding import EmbeddingRequest

        with pytest.raises(EmbeddingProviderUnavailable, match="ChatGPT OAuth"):
            await service.embed(EmbeddingRequest(texts=["adr"], model="text-embedding-3-small"))

    pytest.importorskip("asyncio").run(assert_unavailable())
