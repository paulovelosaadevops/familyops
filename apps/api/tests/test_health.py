import pytest
from httpx import ASGITransport, AsyncClient

from familyops_api.db.database import close_database_connection
from familyops_api.main import app


@pytest.mark.asyncio
async def test_health_check_reports_connected_database() -> None:
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.get("/api/v1/health")
    finally:
        await close_database_connection()

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "FamilyOps API",
        "version": "0.1.0",
        "environment": "development",
        "database": "connected",
    }
