import uuid
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from familyops_api.core.config import settings
from familyops_api.core.security import create_access_token
from familyops_api.db.database import get_database_session
from familyops_api.schemas.auth import (
    RefreshTokenRequest,
    TokenPairResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from familyops_api.services.auth import (
    EmailAlreadyRegisteredError,
    InactiveUserError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    RefreshTokenReuseDetectedError,
    authenticate_user,
    issue_refresh_token,
    logout_refresh_token,
    register_user,
    rotate_refresh_token,
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_database_session),
]


def build_token_pair(
    user_id: uuid.UUID,
    refresh_token: str,
) -> TokenPairResponse:
    return TokenPairResponse(
        access_token=create_access_token(user_id),
        refresh_token=refresh_token,
        expires_in=(settings.access_token_expire_minutes * 60),
        refresh_expires_in=(settings.refresh_token_expire_days * 24 * 60 * 60),
    )


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    registration: UserRegisterRequest,
    session: DatabaseSession,
) -> UserResponse:
    try:
        user = await register_user(
            session=session,
            registration=registration,
        )
    except EmailAlreadyRegisteredError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=("Já existe um usuário cadastrado com este e-mail."),
        ) from error

    return UserResponse.model_validate(user)


@router.post(
    "/login",
    response_model=TokenPairResponse,
)
async def login(
    credentials: UserLoginRequest,
    session: DatabaseSession,
) -> TokenPairResponse:
    try:
        user = await authenticate_user(
            session=session,
            credentials=credentials,
        )
    except InvalidCredentialsError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha inválidos.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    except InactiveUserError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Este usuário está inativo.",
        ) from error

    refresh_token = await issue_refresh_token(
        session=session,
        user_id=user.id,
    )

    return build_token_pair(
        user_id=user.id,
        refresh_token=refresh_token,
    )


@router.post(
    "/refresh",
    response_model=TokenPairResponse,
)
async def refresh(
    request: RefreshTokenRequest,
    session: DatabaseSession,
) -> TokenPairResponse:
    try:
        user, replacement_token = await rotate_refresh_token(
            session=session,
            plain_token=request.refresh_token,
        )
    except (
        InvalidRefreshTokenError,
        RefreshTokenReuseDetectedError,
    ) as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token inválido ou expirado.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    except InactiveUserError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Este usuário está inativo.",
        ) from error

    return build_token_pair(
        user_id=user.id,
        refresh_token=replacement_token,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def logout(
    request: RefreshTokenRequest,
    session: DatabaseSession,
) -> Response:
    await logout_refresh_token(
        session=session,
        plain_token=request.refresh_token,
    )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
