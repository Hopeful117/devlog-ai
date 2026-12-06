from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings, get_settings
from app.core.dependencies import get_embedding_service
from app.main import create_app
from app.schemas.embedding import EmbeddingRequest, EmbeddingRole
from app.services.embedding_service import EmbeddingCapabilityNotConfigured


def test_new_standard_engine_starts_without_provider_or_provider_credentials(monkeypatch) -> None:
    for name in (
        "LLM_PROVIDER",
        "LLM_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "ANTHROPIC_API_KEY",
        "OPENROUTER_API_KEY",
        "EMBEDDING_PROVIDER",
        "EMBEDDING_API_KEY",
        "CHATGPT_CLIENT_ID",
        "CHATGPT_EXT_AGENT_HOST_ID",
        "DEVLOG_CREDENTIAL_ENCRYPTION_KEY",
        "DEVLOG_SERVICE_AUTH_SECRET",
        "SCA_CALLBACK_SECRET",
    ):
        monkeypatch.delenv(name, raising=False)
    # Match the standard Compose toggle/default redirect without provider
    # credentials, service secret, or OAuth encryption key.
    monkeypatch.setenv("CHATGPT_OAUTH_ENABLED", "true")
    monkeypatch.setenv(
        "CHATGPT_REDIRECT_URI",
        "http://127.0.0.1:18081/api/v1/auth/chatgpt/callback",
    )
    get_settings.cache_clear()
    try:
        settings = Settings.from_environment()
        assert settings.llm_provider is None
        app = create_app()
        with TestClient(app) as client:
            response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {
            "status": "healthy",
            "generationCapability": "NOT_CONFIGURED",
            "embeddingCapability": "NOT_CONFIGURED",
            "chatgptEnrollment": "NOT_CONFIGURED",
        }
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_unconfigured_embeddings_fail_before_provider_io(monkeypatch) -> None:
    import app.core.dependencies as dependencies

    monkeypatch.setattr(dependencies, "get_settings", lambda: Settings(llm_provider=None))
    service = get_embedding_service()
    try:
        await service.embed(
            EmbeddingRequest(texts=["synthetic"], model="test-model", role=EmbeddingRole.DOCUMENT)
        )
    except EmbeddingCapabilityNotConfigured:
        pass
    else:
        raise AssertionError("unconfigured embeddings were not rejected")


@pytest.mark.asyncio
async def test_explicit_mock_keeps_its_deterministic_embedding_behavior(monkeypatch) -> None:
    import app.core.dependencies as dependencies

    monkeypatch.setattr(dependencies, "get_settings", lambda: Settings(llm_provider="mock"))
    service = get_embedding_service()
    result = await service.embed(
        EmbeddingRequest(texts=["synthetic"], model="mock-embedding-v1", role=EmbeddingRole.DOCUMENT)
    )
    assert result.configured_provider == "mock"
    assert result.embeddings == [[0.0] * 1536]
