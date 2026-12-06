from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.core.config import get_settings
from app.core.dependencies import (
    build_llm_provider,
    get_query_understanding_service,
    settings_for_bound_provider,
)
from app.schemas.query_understanding import QueryUnderstandingRequest, QueryUnderstandingResult
from app.services.query_understanding_service import (
    QueryUnderstandingDeadlineExceeded,
    QueryUnderstandingService,
)

router = APIRouter(prefix="/query-understanding", tags=["query-understanding"])


@router.post("", response_model=QueryUnderstandingResult)
async def understand_query(
    request: QueryUnderstandingRequest,
    service: Annotated[QueryUnderstandingService, Depends(get_query_understanding_service)],
) -> QueryUnderstandingResult:
    try:
        settings = settings_for_bound_provider(
            get_settings(), request.provider, request.model_identifier
        )
        service.provider = build_llm_provider(settings)
        return await service.understand(request)
    except QueryUnderstandingDeadlineExceeded as exc:
        raise HTTPException(status_code=504, detail="Query Understanding deadline expired") from exc
