from fastapi import APIRouter

from familyops_api.api.routes.auth import router as auth_router
from familyops_api.api.routes.families import router as families_router
from familyops_api.api.routes.family_invitations import (
    router as family_invitations_router,
)
from familyops_api.api.routes.health import router as health_router
from familyops_api.api.routes.users import router as users_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(families_router)
api_router.include_router(family_invitations_router)
