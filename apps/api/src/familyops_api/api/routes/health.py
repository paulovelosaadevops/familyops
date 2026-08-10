from fastapi import APIRouter

from familyops_api.core.config import settings
from familyops_api.db.database import check_database_connection
from familyops_api.schemas.health import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    await check_database_connection()

    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        database="connected",
    )
