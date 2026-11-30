from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.core.dependencies import get_query_understanding_service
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
        return await service.understand(request)
    except QueryUnderstandingDeadlineExceeded as exc:
        raise HTTPException(status_code=504, detail="Query Understanding deadline expired") from exc
