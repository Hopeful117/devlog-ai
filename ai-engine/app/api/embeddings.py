from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.core.config import Settings, get_settings
from app.core.dependencies import get_embedding_service
from app.schemas.embedding import EmbeddingConfigurationResponse, EmbeddingRequest, EmbeddingResponse
from app.services.embedding_configuration import describe_embedding_configuration
from app.services.embedding_service import (
    EmbeddingProviderError,
    EmbeddingCapabilityNotConfigured,
    EmbeddingProviderUnavailable,
    EmbeddingService,
)

router = APIRouter(prefix="/embeddings", tags=["embeddings"])


@router.get("/configuration", response_model=EmbeddingConfigurationResponse)
async def embedding_configuration(
    settings: Annotated[Settings, Depends(get_settings)],
) -> EmbeddingConfigurationResponse:
    """Story 0270 D4: describes the configuration without any provider call."""
    return describe_embedding_configuration(settings)


@router.post("", response_model=EmbeddingResponse)
async def generate_embeddings(
    request: EmbeddingRequest,
    service: Annotated[EmbeddingService, Depends(get_embedding_service)],
) -> EmbeddingResponse:
    try:
        return await service.embed(request)
    except EmbeddingProviderError as error:
        headers = {}
        if error.retry_after_seconds is not None:
            headers["Retry-After"] = str(error.retry_after_seconds)
        raise HTTPException(
            status_code=error.status_code,
            detail={
                "category": error.category,
                "code": error.code,
                "retry_after_seconds": error.retry_after_seconds,
            },
            headers=headers or None,
        ) from error
    except EmbeddingCapabilityNotConfigured as error:
        raise HTTPException(
            status_code=503,
            detail={
                "category": "NOT_CONFIGURED",
                "code": "EMBEDDING_PROVIDER_NOT_CONFIGURED",
            },
        ) from error
    except EmbeddingProviderUnavailable as error:
        raise HTTPException(
            status_code=503,
            detail={
                "category": "PROVIDER_UNAVAILABLE",
                "code": "EMBEDDING_PROVIDER_UNAVAILABLE",
                "action": "Configure an embedding-capable provider or check provider availability.",
            },
        ) from error
