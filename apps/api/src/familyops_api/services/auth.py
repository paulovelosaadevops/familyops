import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from familyops_api.core.config import settings
from familyops_api.core.security import (
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from familyops_api.models.refresh_token import RefreshToken
from familyops_api.models.user import User
from familyops_api.schemas.auth import (
    UserLoginRequest,
    UserRegisterRequest,
)


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class InactiveUserError(Exception):
    pass


class InvalidRefreshTokenError(Exception):
    pass


class RefreshTokenReuseDetectedError(Exception):
    pass


async def register_user(
    session: AsyncSession,
    registration: UserRegisterRequest,
) -> User:
    existing_user = await session.scalar(select(User).where(User.email == str(registration.email)))

    if existing_user is not None:
        raise EmailAlreadyRegisteredError

    user = User(
        name=registration.name,
        email=str(registration.email),
        password_hash=hash_password(registration.password),
    )

    session.add(user)

    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise EmailAlreadyRegisteredError from error

    await session.refresh(user)

    return user


async def authenticate_user(
    session: AsyncSession,
    credentials: UserLoginRequest,
) -> User:
    user = await session.scalar(select(User).where(User.email == str(credentials.email)))

    if user is None:
        raise InvalidCredentialsError

    if not verify_password(
        credentials.password,
        user.password_hash,
    ):
        raise InvalidCredentialsError

    if not user.is_active:
        raise InactiveUserError

    return user


async def issue_refresh_token(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> str:
    plain_token = generate_refresh_token()
    now = datetime.now(UTC)

    stored_token = RefreshToken(
        user_id=user_id,
        family_id=uuid.uuid4(),
        token_hash=hash_refresh_token(plain_token),
        expires_at=(now + timedelta(days=settings.refresh_token_expire_days)),
    )

    session.add(stored_token)
    await session.commit()

    return plain_token


async def revoke_refresh_token_family(
    session: AsyncSession,
    family_id: uuid.UUID,
    revoked_at: datetime,
) -> None:
    family_tokens = (
        await session.scalars(
            select(RefreshToken).where(RefreshToken.family_id == family_id).with_for_update()
        )
    ).all()

    for family_token in family_tokens:
        if family_token.revoked_at is None:
            family_token.revoked_at = revoked_at


async def rotate_refresh_token(
    session: AsyncSession,
    plain_token: str,
) -> tuple[User, str]:
    now = datetime.now(UTC)
    token_hash = hash_refresh_token(plain_token)

    stored_token = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    )

    if stored_token is None:
        raise InvalidRefreshTokenError

    if stored_token.revoked_at is not None:
        await revoke_refresh_token_family(
            session=session,
            family_id=stored_token.family_id,
            revoked_at=now,
        )
        await session.commit()

        raise RefreshTokenReuseDetectedError

    if stored_token.expires_at <= now:
        stored_token.revoked_at = now
        await session.commit()

        raise InvalidRefreshTokenError

    user = await session.get(
        User,
        stored_token.user_id,
    )

    if user is None:
        stored_token.revoked_at = now
        await session.commit()

        raise InvalidRefreshTokenError

    if not user.is_active:
        await revoke_refresh_token_family(
            session=session,
            family_id=stored_token.family_id,
            revoked_at=now,
        )
        await session.commit()

        raise InactiveUserError

    replacement_plain_token = generate_refresh_token()

    replacement_token = RefreshToken(
        user_id=stored_token.user_id,
        family_id=stored_token.family_id,
        token_hash=hash_refresh_token(replacement_plain_token),
        expires_at=(now + timedelta(days=settings.refresh_token_expire_days)),
    )

    session.add(replacement_token)
    await session.flush()

    stored_token.revoked_at = now
    stored_token.replaced_by_token_id = replacement_token.id

    await session.commit()

    return user, replacement_plain_token


async def logout_refresh_token(
    session: AsyncSession,
    plain_token: str,
) -> None:
    now = datetime.now(UTC)
    token_hash = hash_refresh_token(plain_token)

    stored_token = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    )

    if stored_token is None:
        return

    await revoke_refresh_token_family(
        session=session,
        family_id=stored_token.family_id,
        revoked_at=now,
    )
    await session.commit()
