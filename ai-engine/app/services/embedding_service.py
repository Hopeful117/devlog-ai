import logging
import math
from typing import Protocol

from app.providers.embedding_result import ProviderEmbeddingResult
from app.schemas.embedding import EmbeddingRequest, EmbeddingResponse

logger = logging.getLogger(__name__)


class EmbeddingProviderUnavailable(RuntimeError):
    """Raised when the configured LLM cannot serve embedding requests."""


class EmbeddingCapabilityNotConfigured(EmbeddingProviderUnavailable):
    """Raised when embeddings have no configured provider, before provider I/O."""


class EmbeddingProviderError(RuntimeError):
    """Safe, normalized failure returned by an embedding provider."""

    def __init__(
        self,
        category: str,
        code: str,
        *,
        status_code: int,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(f"Embedding provider request failed: {category}")
        self.category = category
        self.code = code
        self.status_code = status_code
        self.retry_after_seconds = retry_after_seconds


class EmbeddingProvider(Protocol):
    async def embed(self, texts: list[str], model: str) -> list[list[float]]: ...

    @property
    def embedding_model_identifier(self) -> str: ...


class EmbeddingService:
    def __init__(self, provider: EmbeddingProvider) -> None:
        self._provider = provider

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        metadata_embed = getattr(self._provider, "embed_with_metadata", None)
        if metadata_embed is not None:
            result: ProviderEmbeddingResult = await metadata_embed(
                request.texts, request.model, request.role
            )
        else:
            vectors = await self._provider.embed(request.texts, request.model)
            provider = getattr(self._provider, "provider_name", "legacy")
            resolved_model = request.model
            result = ProviderEmbeddingResult(
                embeddings=vectors,
                provider=provider,
                requested_model=request.model,
                resolved_model=resolved_model,
                provider_declared_model=None,
                identity_provenance="REQUEST_TARGET",
            )

        vectors = result.embeddings
        if len(vectors) != len(request.texts):
            raise EmbeddingProviderError(
                "INVALID_PROVIDER_RESPONSE", "EMBEDDING_CARDINALITY_MISMATCH",
                status_code=502,
            )
        dimensions = len(vectors[0]) if vectors else 0
        if dimensions != 1536 or any(
            len(vector) != dimensions
            or any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                for value in vector
            )
            for vector in vectors
        ):
            raise EmbeddingProviderError(
                "INVALID_PROVIDER_RESPONSE", "EMBEDDING_VECTOR_INVALID",
                status_code=502,
            )
        if not result.provider or not result.requested_model or not result.resolved_model:
            raise EmbeddingProviderError(
                "INVALID_PROVIDER_RESPONSE", "EMBEDDING_IDENTITY_MISSING",
                status_code=502,
            )
        vector_space_id = (
            f"{result.provider}:{result.resolved_model}:{dimensions}:"
            f"{result.vector_space_format}"
        )
        logger.info(
            "Embedding generated",
            extra={
                "event": "embedding_generated",
                "textCount": len(request.texts),
                "provider": result.provider,
                "requestedModel": result.requested_model,
                "resolvedModel": result.resolved_model,
                "dimensions": dimensions,
            },
        )
        return EmbeddingResponse(
            embeddings=vectors,
            model=request.model,
            dimensions=dimensions,
            configured_provider=result.provider,
            requested_model=result.requested_model,
            resolved_model=result.resolved_model,
            provider_declared_model=result.provider_declared_model,
            identity_provenance=result.identity_provenance,
            vector_space_id=vector_space_id,
            vector_space_profile=result.vector_space_format,
        )
