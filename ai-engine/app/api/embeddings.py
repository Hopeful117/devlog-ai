from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.core.dependencies import get_embedding_service
from app.schemas.embedding import EmbeddingRequest, EmbeddingResponse
from app.services.embedding_service import (
    EmbeddingProviderError,
    EmbeddingProviderUnavailable,
    EmbeddingService,
)

router = APIRouter(prefix="/embeddings", tags=["embeddings"])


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
    except EmbeddingProviderUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
