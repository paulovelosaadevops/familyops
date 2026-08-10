import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from familyops_api.models.family import Family
from familyops_api.models.family_membership import (
    FamilyMembership,
    FamilyRole,
)
from familyops_api.models.user import User


class FamilyAlreadyExistsError(Exception):
    pass


class FamilyNotFoundError(Exception):
    pass


async def create_family(
    session: AsyncSession,
    current_user: User,
    family_name: str,
) -> tuple[Family, FamilyMembership]:
    existing_membership = await session.scalar(
        select(FamilyMembership).where(FamilyMembership.user_id == current_user.id)
    )

    if existing_membership is not None:
        raise FamilyAlreadyExistsError

    family = Family(id=uuid.uuid4(), name=family_name)
    session.add(family)
    await session.flush()

    membership = FamilyMembership(
        family_id=family.id,
        user_id=current_user.id,
        role=FamilyRole.OWNER,
    )
    session.add(membership)

    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise FamilyAlreadyExistsError from error

    await session.refresh(family)
    await session.refresh(membership)

    return family, membership


async def get_current_family(
    session: AsyncSession,
    user_id,
) -> tuple[Family, FamilyMembership]:
    result = await session.execute(
        select(Family, FamilyMembership)
        .join(
            FamilyMembership,
            FamilyMembership.family_id == Family.id,
        )
        .where(FamilyMembership.user_id == user_id)
    )

    family_context = result.one_or_none()

    if family_context is None:
        raise FamilyNotFoundError

    return family_context


async def list_family_members(
    session: AsyncSession,
    user_id,
) -> list[tuple[User, FamilyMembership]]:
    _, current_membership = await get_current_family(
        session=session,
        user_id=user_id,
    )

    result = await session.execute(
        select(User, FamilyMembership)
        .join(
            FamilyMembership,
            FamilyMembership.user_id == User.id,
        )
        .where(FamilyMembership.family_id == current_membership.family_id)
        .order_by(
            FamilyMembership.joined_at,
            User.name,
        )
    )

    return list(result.all())
