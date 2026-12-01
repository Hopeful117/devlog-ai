"""Story 0270 D4: technical description of the embedding configuration.

Computed from settings and provider constants only. No provider object is
constructed and no network request is made, so describing the configuration
can never call or bill a provider. The API key is never returned.
"""

from app.core.config import Settings
from app.providers.gemini_embeddings import (
    GEMINI_DIMENSIONS,
    GEMINI_EMBEDDING_MODEL,
    GEMINI_RESOLVED_MODEL,
    GEMINI_VECTOR_SPACE_PROFILE,
)
from app.schemas.embedding import EmbeddingConfigurationResponse

OPENAI_DIMENSIONS = 1536
OPENAI_VECTOR_SPACE_PROFILE = "default-v1"


def _present(value: str | None) -> bool:
    return bool(value and value.strip())


def describe_embedding_configuration(settings: Settings) -> EmbeddingConfigurationResponse:
    if settings.embedding_provider == "gemini":
        return EmbeddingConfigurationResponse(
            configured_provider="gemini",
            requested_model=GEMINI_EMBEDDING_MODEL,
            resolved_model=GEMINI_RESOLVED_MODEL,
            dimensions=GEMINI_DIMENSIONS,
            vector_space_profile=GEMINI_VECTOR_SPACE_PROFILE,
            credential_configured=_present(settings.embedding_api_key),
        )
    if settings.embedding_provider == "openai" or (
        settings.embedding_provider is None and settings.llm_provider == "openai"
    ):
        key = settings.embedding_api_key if settings.embedding_provider == "openai" else settings.llm_api_key
        # OpenAI's resolved model is only known from a provider response.
        return EmbeddingConfigurationResponse(
            configured_provider="openai",
            requested_model=None,
            resolved_model=None,
            dimensions=OPENAI_DIMENSIONS,
            vector_space_profile=OPENAI_VECTOR_SPACE_PROFILE,
            credential_configured=_present(key),
        )
    return EmbeddingConfigurationResponse(
        configured_provider=None,
        requested_model=None,
        resolved_model=None,
        dimensions=None,
        vector_space_profile=None,
        credential_configured=False,
    )
