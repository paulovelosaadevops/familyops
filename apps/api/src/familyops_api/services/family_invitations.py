import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from familyops_api.core.config import settings
from familyops_api.core.security import (
    generate_family_invitation_token,
    hash_family_invitation_token,
)
from familyops_api.models.family_invitation import (
    FamilyInvitation,
    FamilyInvitationStatus,
)
from familyops_api.models.family_membership import (
    FamilyMembership,
    FamilyRole,
)
from familyops_api.models.user import User
from familyops_api.services.families import get_current_family


class InvitationPermissionDeniedError(Exception):
    pass


class InvitationAlreadyExistsError(Exception):
    pass


class InvitedUserAlreadyHasFamilyError(Exception):
    pass


class InvitationNotFoundError(Exception):
    pass


class InvitationExpiredError(Exception):
    pass


class InvitationUnavailableError(Exception):
    pass


class InvitationEmailMismatchError(Exception):
    pass


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _ensure_owner(
    membership: FamilyMembership,
) -> None:
    if membership.role != FamilyRole.OWNER:
        raise InvitationPermissionDeniedError


async def create_family_invitation(
    session: AsyncSession,
    current_user: User,
    email: str,
    role: FamilyRole,
) -> tuple[FamilyInvitation, str]:
    family, current_membership = await get_current_family(
        session=session,
        user_id=current_user.id,
    )
    _ensure_owner(current_membership)

    normalized_email = email.strip().lower()

    existing_membership = await session.scalar(
        select(FamilyMembership)
        .join(
            User,
            User.id == FamilyMembership.user_id,
        )
        .where(User.email == normalized_email)
    )

    if existing_membership is not None:
        raise InvitedUserAlreadyHasFamilyError

    now = _utc_now()

    pending_invitation = await session.scalar(
        select(FamilyInvitation)
        .where(
            FamilyInvitation.family_id == family.id,
            FamilyInvitation.email == normalized_email,
            FamilyInvitation.status == FamilyInvitationStatus.PENDING,
        )
        .order_by(FamilyInvitation.created_at.desc())
        .limit(1)
    )

    if pending_invitation is not None:
        if pending_invitation.expires_at > now:
            raise InvitationAlreadyExistsError

        pending_invitation.status = FamilyInvitationStatus.EXPIRED
        await session.flush()

    raw_token = generate_family_invitation_token()

    invitation = FamilyInvitation(
        id=uuid.uuid4(),
        family_id=family.id,
        invited_by_user_id=current_user.id,
        email=normalized_email,
        role=role,
        status=FamilyInvitationStatus.PENDING,
        token_hash=hash_family_invitation_token(raw_token),
        expires_at=now + timedelta(hours=settings.family_invitation_expire_hours),
    )
    session.add(invitation)

    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise InvitationAlreadyExistsError from error

    await session.refresh(invitation)

    return invitation, raw_token


async def list_family_invitations(
    session: AsyncSession,
    current_user: User,
) -> list[FamilyInvitation]:
    family, current_membership = await get_current_family(
        session=session,
        user_id=current_user.id,
    )
    _ensure_owner(current_membership)

    invitations = list(
        (
            await session.scalars(
                select(FamilyInvitation)
                .where(FamilyInvitation.family_id == family.id)
                .order_by(FamilyInvitation.created_at.desc())
            )
        ).all()
    )

    now = _utc_now()
    changed = False

    for invitation in invitations:
        if invitation.status == FamilyInvitationStatus.PENDING and invitation.expires_at <= now:
            invitation.status = FamilyInvitationStatus.EXPIRED
            changed = True

    if changed:
        await session.commit()

    return invitations


async def accept_family_invitation(
    session: AsyncSession,
    current_user: User,
    raw_token: str,
) -> FamilyMembership:
    token_hash = hash_family_invitation_token(raw_token)

    invitation = await session.scalar(
        select(FamilyInvitation).where(FamilyInvitation.token_hash == token_hash)
    )

    if invitation is None:
        raise InvitationNotFoundError

    if invitation.status == FamilyInvitationStatus.PENDING and invitation.expires_at <= _utc_now():
        invitation.status = FamilyInvitationStatus.EXPIRED
        await session.commit()
        raise InvitationExpiredError

    if invitation.status == FamilyInvitationStatus.EXPIRED:
        raise InvitationExpiredError

    if invitation.status != FamilyInvitationStatus.PENDING:
        raise InvitationUnavailableError

    if current_user.email.lower() != invitation.email:
        raise InvitationEmailMismatchError

    existing_membership = await session.scalar(
        select(FamilyMembership).where(FamilyMembership.user_id == current_user.id)
    )

    if existing_membership is not None:
        raise InvitedUserAlreadyHasFamilyError

    accepted_at = _utc_now()

    membership = FamilyMembership(
        id=uuid.uuid4(),
        family_id=invitation.family_id,
        user_id=current_user.id,
        role=invitation.role,
    )
    session.add(membership)

    invitation.status = FamilyInvitationStatus.ACCEPTED
    invitation.accepted_at = accepted_at

    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise InvitedUserAlreadyHasFamilyError from error

    await session.refresh(membership)

    return membership


async def revoke_family_invitation(
    session: AsyncSession,
    current_user: User,
    invitation_id: uuid.UUID,
) -> FamilyInvitation:
    family, current_membership = await get_current_family(
        session=session,
        user_id=current_user.id,
    )
    _ensure_owner(current_membership)

    invitation = await session.scalar(
        select(FamilyInvitation).where(
            FamilyInvitation.id == invitation_id,
            FamilyInvitation.family_id == family.id,
        )
    )

    if invitation is None:
        raise InvitationNotFoundError

    if invitation.status != FamilyInvitationStatus.PENDING:
        raise InvitationUnavailableError

    invitation.status = FamilyInvitationStatus.REVOKED
    invitation.revoked_at = _utc_now()

    await session.commit()
    await session.refresh(invitation)

    return invitation
