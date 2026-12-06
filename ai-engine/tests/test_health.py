import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_health_returns_healthy_status() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "generationCapability": "NOT_CONFIGURED",
        "embeddingCapability": "NOT_CONFIGURED",
        "chatgptEnrollment": "NOT_CONFIGURED",
    }
