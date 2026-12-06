from fastapi import APIRouter
from app.core.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    settings = get_settings()
    provider = settings.llm_provider
    generation_state = (
        "NOT_CONFIGURED" if provider is None
        else "MOCK_EXPLICIT" if provider == "mock"
        else "PROCESS_PROVIDER_CONFIGURED"
    )
    embedding_configured = (
        settings.embedding_provider is not None
        or settings.llm_provider in {"openai", "mock"}
    )
    oauth_required = (
        settings.chatgpt_client_id,
        settings.chatgpt_ext_agent_host_id,
        settings.credential_encryption_key,
        settings.service_auth_secret,
        settings.chatgpt_redirect_uri,
    )
    oauth_configured = settings.chatgpt_oauth_enabled and all(
        value and value.strip() for value in oauth_required
    )
    return {
        "status": "healthy",
        "generationCapability": generation_state,
        "embeddingCapability": (
            "MOCK_EXPLICIT" if settings.llm_provider == "mock" and settings.embedding_provider is None
            else "PROCESS_PROVIDER_CONFIGURED" if embedding_configured
            else "NOT_CONFIGURED"
        ),
        "chatgptEnrollment": "CONFIGURED" if oauth_configured else "NOT_CONFIGURED",
    }
