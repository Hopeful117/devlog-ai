from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencies import get_query_understanding_service
from app.schemas.query_understanding import QueryUnderstandingRequest, QueryUnderstandingResult
from app.services.query_understanding_service import QueryUnderstandingService

router = APIRouter(prefix="/query-understanding", tags=["query-understanding"])


@router.post("", response_model=QueryUnderstandingResult)
async def understand_query(
    request: QueryUnderstandingRequest,
    service: Annotated[QueryUnderstandingService, Depends(get_query_understanding_service)],
) -> QueryUnderstandingResult:
    return await service.understand(request)
