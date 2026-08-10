from fastapi import APIRouter

from familyops_api.api.dependencies.auth import CurrentUser
from familyops_api.schemas.auth import UserResponse

router = APIRouter(
    prefix="/users",
    tags=["Users"],
)


@router.get(
    "/me",
    response_model=UserResponse,
)
async def get_authenticated_user(
    current_user: CurrentUser,
) -> UserResponse:
    return UserResponse.model_validate(current_user)
