import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from familyops_api.api.dependencies.auth import CurrentUser
from familyops_api.db.database import get_database_session
from familyops_api.models.family_invitation import FamilyInvitation
from familyops_api.schemas.families import FamilyMemberResponse
from familyops_api.schemas.family_invitations import (
    FamilyInvitationAcceptRequest,
    FamilyInvitationCreatedResponse,
    FamilyInvitationCreateRequest,
    FamilyInvitationResponse,
)
from familyops_api.services.family_invitations import (
    InvitationAlreadyExistsError,
    InvitationEmailMismatchError,
    InvitationExpiredError,
    InvitationNotFoundError,
    InvitationPermissionDeniedError,
    InvitationUnavailableError,
    InvitedUserAlreadyHasFamilyError,
    accept_family_invitation,
    create_family_invitation,
    list_family_invitations,
    revoke_family_invitation,
)

router = APIRouter(
    prefix="/families",
    tags=["Family invitations"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_database_session),
]


@router.post(
    "/current/invitations",
    response_model=FamilyInvitationCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_invitation(
    request: FamilyInvitationCreateRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> FamilyInvitationCreatedResponse:
    try:
        invitation, token = await create_family_invitation(
            session=session,
            current_user=current_user,
            email=str(request.email),
            role=request.role,
        )
    except InvitationPermissionDeniedError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas o proprietario pode criar convites.",
        ) from error
    except InvitationAlreadyExistsError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ja existe um convite pendente para este email.",
        ) from error
    except InvitedUserAlreadyHasFamilyError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este usuario ja pertence a uma familia.",
        ) from error

    return FamilyInvitationCreatedResponse(
        id=invitation.id,
        email=invitation.email,
        role=invitation.role,
        status=invitation.status,
        expires_at=invitation.expires_at,
        accepted_at=invitation.accepted_at,
        revoked_at=invitation.revoked_at,
        created_at=invitation.created_at,
        token=token,
    )


@router.get(
    "/current/invitations",
    response_model=list[FamilyInvitationResponse],
)
async def get_invitations(
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[FamilyInvitation]:
    try:
        return await list_family_invitations(
            session=session,
            current_user=current_user,
        )
    except InvitationPermissionDeniedError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas o proprietario pode listar convites.",
        ) from error


@router.post(
    "/invitations/accept",
    response_model=FamilyMemberResponse,
)
async def accept_invitation(
    request: FamilyInvitationAcceptRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> FamilyMemberResponse:
    try:
        membership = await accept_family_invitation(
            session=session,
            current_user=current_user,
            raw_token=request.token,
        )
    except InvitationNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Convite nao encontrado.",
        ) from error
    except InvitationExpiredError as error:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Este convite expirou.",
        ) from error
    except InvitationUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este convite nao esta mais disponivel.",
        ) from error
    except InvitationEmailMismatchError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="O convite pertence a outro email.",
        ) from error
    except InvitedUserAlreadyHasFamilyError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este usuario ja pertence a uma familia.",
        ) from error

    return FamilyMemberResponse(
        id=membership.id,
        user_id=current_user.id,
        name=current_user.name,
        email=current_user.email,
        role=membership.role,
        joined_at=membership.joined_at,
    )


@router.delete(
    "/current/invitations/{invitation_id}",
    response_model=FamilyInvitationResponse,
)
async def revoke_invitation(
    invitation_id: uuid.UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> FamilyInvitation:
    try:
        return await revoke_family_invitation(
            session=session,
            current_user=current_user,
            invitation_id=invitation_id,
        )
    except InvitationPermissionDeniedError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas o proprietario pode revogar convites.",
        ) from error
    except InvitationNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Convite nao encontrado.",
        ) from error
    except InvitationUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Somente convites pendentes podem ser revogados.",
        ) from error
