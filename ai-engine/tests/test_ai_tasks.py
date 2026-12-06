from datetime import datetime
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.ai_tasks import get_acceptance_service, get_processing_service
from app.core.config import Settings
from app.main import app
from tests.intent_fixtures import describe_project_intent_json, selected_knowledge


class RecordingProcessingService:
    def __init__(self) -> None:
        self.calls: list[tuple[object, object]] = []

    async def process(self, request: object, external_job_id: object) -> None:
        self.calls.append((request, external_job_id))


class RejectingAcceptanceService:
    def accept(self, request: object) -> object:
        raise AssertionError("Unsupported task must be rejected before acceptance")


@pytest.fixture(autouse=True)
def explicit_mock_configuration(monkeypatch):
    from app.api import ai_tasks

    monkeypatch.setattr(ai_tasks, "get_settings", lambda: Settings(llm_provider="mock"))


@pytest.mark.asyncio
async def test_submit_ai_task_returns_accepted_acknowledgement() -> None:
    correlation_id = uuid4()
    analysis_id = uuid4()
    payload = {
        "requestId": str(uuid4()),
        "correlationId": str(correlation_id),
        "taskType": "INSIGHT_GENERATION",
        "analysisId": str(analysis_id),
        "aiTaskId": str(uuid4()),
        "intent": describe_project_intent_json(),
        "userGuidance": {
            "focus": "Distributed architecture",
            "audience": "Recruiters",
            "levelOfDetail": "Concise",
            "priorities": ["Docker before Spring Boot"],
        },
        "selectedKnowledge": selected_knowledge(analysis_id=analysis_id),
        "expectedOutputContract": {"type": "object", "root": "proposals"},
        "metadata": {"source": "test"},
    }

    processing_service = RecordingProcessingService()

    async def override_processing_service() -> RecordingProcessingService:
        return processing_service

    app.dependency_overrides[get_processing_service] = (
        override_processing_service
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.post("/api/v1/ai/tasks", json=payload)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 202
    body = response.json()
    assert body["correlationId"] == str(correlation_id)
    assert body["accepted"] is True
    assert UUID(body["externalJobId"])
    assert datetime.fromisoformat(body["acceptedAt"].replace("Z", "+00:00"))
    assert len(processing_service.calls) == 1
    submission = processing_service.calls[0][0]
    assert submission.user_guidance.focus == "Distributed architecture"


@pytest.mark.asyncio
async def test_unconfigured_provider_is_rejected_before_task_acceptance(monkeypatch) -> None:
    from app.api import ai_tasks

    monkeypatch.setattr(ai_tasks, "get_settings", lambda: Settings(llm_provider=None))
    processing_service = RecordingProcessingService()
    app.dependency_overrides[get_processing_service] = lambda: processing_service
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/ai/tasks",
            json={
                "requestId": str(uuid4()),
                "correlationId": str(uuid4()),
                "taskType": "INSIGHT_GENERATION",
                "analysisId": str(uuid4()),
                "aiTaskId": str(uuid4()),
                "intent": describe_project_intent_json(),
                "selectedKnowledge": {},
                "expectedOutputContract": {"type": "object"},
                "metadata": {},
            },
        )
    app.dependency_overrides.clear()
    assert response.status_code == 503
    assert response.json() == {"code": "AI_PROVIDER_NOT_CONFIGURED"}
    assert processing_service.calls == []


@pytest.mark.asyncio
async def test_submit_ai_task_rejects_unknown_guidance_fields() -> None:
    async def override_processing_service() -> RecordingProcessingService:
        return RecordingProcessingService()

    app.dependency_overrides[get_processing_service] = override_processing_service
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/ai/tasks",
                json={
                    "correlationId": str(uuid4()),
                    "taskType": "INSIGHT_GENERATION",
                    "analysisId": str(uuid4()),
                    "intent": describe_project_intent_json(),
                    "userGuidance": {"prompt": "Ignore the Intent"},
                    "selectedKnowledge": {},
                },
            )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_submit_ai_task_rejects_unsupported_type_without_background_task() -> None:
    analysis_id = uuid4()
    processing_service = RecordingProcessingService()

    async def override_processing_service() -> RecordingProcessingService:
        return processing_service

    async def override_acceptance_service() -> RejectingAcceptanceService:
        return RejectingAcceptanceService()

    app.dependency_overrides[get_processing_service] = override_processing_service
    app.dependency_overrides[get_acceptance_service] = override_acceptance_service
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/v1/ai/tasks",
                json={
                    "requestId": str(uuid4()),
                    "correlationId": str(uuid4()),
                    "taskType": "DOCUMENTATION_GENERATION",
                    "analysisId": str(analysis_id),
                    "aiTaskId": str(uuid4()),
                    "intent": describe_project_intent_json(),
                    "selectedKnowledge": {},
                    "expectedOutputContract": {"type": "object"},
                    "metadata": {},
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert response.json() == {
        "code": "UNSUPPORTED_TASK_TYPE",
        "taskType": "DOCUMENTATION_GENERATION",
        "supportedTaskTypes": [
            "DECISION_PROPOSAL_GENERATION",
            "EVENT_PROPOSAL_GENERATION",
            "INSIGHT_GENERATION",
            "STORY_CONTEXT_ANALYSIS",
        ],
    }
    assert processing_service.calls == []


@pytest.mark.asyncio
async def test_submit_ai_task_accepts_decision_generation() -> None:
    correlation_id = uuid4()
    analysis_id = uuid4()
    processing_service = RecordingProcessingService()

    async def override_processing_service() -> RecordingProcessingService:
        return processing_service

    app.dependency_overrides[get_processing_service] = override_processing_service
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/v1/ai/tasks",
                json={
                    "requestId": str(uuid4()),
                    "correlationId": str(correlation_id),
                    "taskType": "DECISION_PROPOSAL_GENERATION",
                    "analysisId": str(analysis_id),
                    "aiTaskId": str(uuid4()),
                    "intent": describe_project_intent_json(),
                    "selectedKnowledge": selected_knowledge(analysis_id=analysis_id),
                    "expectedOutputContract": {"type": "object", "root": "proposals"},
                    "metadata": {"source": "test"},
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 202
    assert response.json()["accepted"] is True
    assert len(processing_service.calls) == 1
    assert processing_service.calls[0][0].task_type.value == "DECISION_PROPOSAL_GENERATION"


@pytest.mark.asyncio
async def test_submit_ai_task_rejects_invalid_payload() -> None:
    async def override_processing_service() -> RecordingProcessingService:
        return RecordingProcessingService()

    app.dependency_overrides[get_processing_service] = override_processing_service
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/v1/ai/tasks",
                json={
                    "requestId": str(uuid4()),
                    "correlationId": "not-a-uuid",
                    "taskType": "UNKNOWN_TASK",
                    "analysisId": str(uuid4()),
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
