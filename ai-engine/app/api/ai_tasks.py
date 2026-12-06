from datetime import datetime, timezone
import logging
from time import perf_counter
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.dependencies import (
    build_task_processing_service_for_request,
    get_task_processing_service,
)
from app.models.ai_task import AiTaskType
from app.schemas.ai_task import (
    AiTaskSubmissionRequest,
    AiTaskSubmissionResponse,
    UnsupportedTaskTypeResponse,
)
from app.services.ai_task_service import AiTaskAcceptanceService
from app.services.task_processing_service import AiTaskProcessingService

router = APIRouter(prefix="/ai/tasks", tags=["ai-tasks"])
logger = logging.getLogger(__name__)
SUPPORTED_TASK_TYPES = frozenset({
    AiTaskType.INSIGHT_GENERATION,
    AiTaskType.EVENT_PROPOSAL_GENERATION,
    AiTaskType.DECISION_PROPOSAL_GENERATION,
    AiTaskType.STORY_CONTEXT_ANALYSIS,
})


async def get_acceptance_service() -> AiTaskAcceptanceService:
    return AiTaskAcceptanceService()


async def get_processing_service() -> AiTaskProcessingService:
    return get_task_processing_service()


async def process_with_observability(
    processing_service: AiTaskProcessingService,
    request: AiTaskSubmissionRequest,
    external_job_id,
) -> None:
    started_at = perf_counter()
    logger.info(
        "AI task processing started",
        extra={
            "event": "AI_TASK_PROCESSING_STARTED",
            "taskId": str(request.ai_task_id),
            "taskCorrelationId": str(request.correlation_id),
            "externalJobId": str(external_job_id),
            "intent": request.intent.id,
            "provider": request.provider,
            "model": request.model_identifier,
            "phase": "PROCESSING",
        },
    )
    try:
        await processing_service.process(request, external_job_id)
    except Exception as error:
        logger.exception(
            "AI task processing failed",
            extra={
                "event": "AI_TASK_PROCESSING_FAILED",
                "taskId": str(request.ai_task_id),
                "taskCorrelationId": str(request.correlation_id),
                "externalJobId": str(external_job_id),
                "intent": request.intent.id,
                "provider": request.provider,
                "model": request.model_identifier,
                "phase": "PROCESSING",
                "outcome": type(error).__name__,
            },
        )
        raise
    finally:
        logger.info(
            "AI task processing finished",
            extra={
                "event": "AI_TASK_PROCESSING_FINISHED",
                "taskId": str(request.ai_task_id),
                "taskCorrelationId": str(request.correlation_id),
                "externalJobId": str(external_job_id),
                "intent": request.intent.id,
                "provider": request.provider,
                "model": request.model_identifier,
                "phase": "PROCESSING",
                "durationMs": round((perf_counter() - started_at) * 1000),
            },
        )


@router.post(
    "",
    response_model=AiTaskSubmissionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses={422: {"model": UnsupportedTaskTypeResponse}},
)
async def submit_ai_task(
    request: AiTaskSubmissionRequest,
    background_tasks: BackgroundTasks,
    service: Annotated[AiTaskAcceptanceService, Depends(get_acceptance_service)],
    processing_service: Annotated[
        AiTaskProcessingService,
        Depends(get_processing_service),
    ],
) -> AiTaskSubmissionResponse | JSONResponse:
    if request.task_type not in SUPPORTED_TASK_TYPES:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "code": "UNSUPPORTED_TASK_TYPE",
                "taskType": request.task_type.value,
                "supportedTaskTypes": sorted(
                    task_type.value for task_type in SUPPORTED_TASK_TYPES
                ),
            },
        )
    if request.credential_binding_id is not None:
        try:
            if request.provider is None or request.model_identifier is None:
                raise ValueError("Core-authorized provider and model are required")
            processing_service = build_task_processing_service_for_request(request)
            processing_service.authorize_submission(request)
        except ValueError as error:
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"code": "AI_TASK_BINDING_REJECTED", "message": str(error)[:500]},
            )
    elif get_settings().llm_provider is None:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"code": "AI_PROVIDER_NOT_CONFIGURED"},
        )
    elif request.task_type == AiTaskType.STORY_CONTEXT_ANALYSIS:
        try:
            processing_service.authorize_submission(request)
        except ValueError as error:
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"code": "AI_TASK_BINDING_REJECTED", "message": str(error)[:500]},
            )
    response = service.accept(request)
    background_tasks.add_task(
        process_with_observability,
        processing_service,
        request,
        response.external_job_id,
    )
    return response
