from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from familyops_api.api.dependencies.auth import CurrentUser
from familyops_api.db.database import get_database_session
from familyops_api.schemas.families import (
    FamilyCreateRequest,
    FamilyMemberResponse,
    FamilyResponse,
)
from familyops_api.services.families import (
    FamilyAlreadyExistsError,
    FamilyNotFoundError,
    create_family,
    get_current_family,
    list_family_members,
)

router = APIRouter(
    prefix="/families",
    tags=["Families"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_database_session),
]


@router.post(
    "",
    response_model=FamilyResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_authenticated_user_family(
    request: FamilyCreateRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> FamilyResponse:
    try:
        family, membership = await create_family(
            session=session,
            current_user=current_user,
            family_name=request.name,
        )
    except FamilyAlreadyExistsError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=("O usuário já pertence a uma família."),
        ) from error

    return FamilyResponse(
        id=family.id,
        name=family.name,
        current_user_role=membership.role,
        created_at=family.created_at,
        updated_at=family.updated_at,
    )


@router.get(
    "/current",
    response_model=FamilyResponse,
)
async def get_authenticated_user_family(
    current_user: CurrentUser,
    session: DatabaseSession,
) -> FamilyResponse:
    try:
        family, membership = await get_current_family(
            session=session,
            user_id=current_user.id,
        )
    except FamilyNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=("O usuário ainda não possui uma família."),
        ) from error

    return FamilyResponse(
        id=family.id,
        name=family.name,
        current_user_role=membership.role,
        created_at=family.created_at,
        updated_at=family.updated_at,
    )


@router.get(
    "/current/members",
    response_model=list[FamilyMemberResponse],
)
async def get_authenticated_user_family_members(
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[FamilyMemberResponse]:
    try:
        members = await list_family_members(
            session=session,
            user_id=current_user.id,
        )
    except FamilyNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=("O usuário ainda não possui uma família."),
        ) from error

    return [
        FamilyMemberResponse(
            id=membership.id,
            user_id=user.id,
            name=user.name,
            email=user.email,
            role=membership.role,
            joined_at=membership.joined_at,
        )
        for user, membership in members
    ]
