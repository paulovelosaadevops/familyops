import asyncio
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic import ValidationError

from familyops_api.models.family import Family
from familyops_api.models.family_membership import (
    FamilyMembership,
    FamilyRole,
)
from familyops_api.schemas.families import FamilyCreateRequest
from familyops_api.services.families import (
    FamilyAlreadyExistsError,
    FamilyNotFoundError,
    create_family,
    get_current_family,
)


def test_family_name_is_normalized() -> None:
    request = FamilyCreateRequest(name="  Família   Bertão  ")

    assert request.name == "Família Bertão"


def test_family_name_rejects_blank_value() -> None:
    with pytest.raises(ValidationError):
        FamilyCreateRequest(name="   ")


def test_family_creation_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        FamilyCreateRequest(
            name="Família Bertão",
            unexpected="value",
        )


def test_create_family_assigns_owner_role() -> None:
    user_id = uuid.uuid4()
    current_user = SimpleNamespace(id=user_id)

    session = AsyncMock()
    session.add = Mock()
    session.scalar.return_value = None

    async def assign_generated_values(instance) -> None:
        if instance.id is None:
            instance.id = uuid.uuid4()

    session.refresh.side_effect = assign_generated_values

    family, membership = asyncio.run(
        create_family(
            session=session,
            current_user=current_user,
            family_name="Família Bertão",
        )
    )

    assert isinstance(family, Family)
    assert isinstance(membership, FamilyMembership)
    assert membership.user_id == user_id
    assert membership.family_id == family.id
    assert membership.role == FamilyRole.OWNER
    session.commit.assert_awaited_once()


def test_user_cannot_create_second_family() -> None:
    current_user = SimpleNamespace(id=uuid.uuid4())
    existing_membership = SimpleNamespace(family_id=uuid.uuid4())

    session = AsyncMock()
    session.scalar.return_value = existing_membership

    with pytest.raises(FamilyAlreadyExistsError):
        asyncio.run(
            create_family(
                session=session,
                current_user=current_user,
                family_name="Outra família",
            )
        )

    session.commit.assert_not_awaited()


def test_current_family_must_exist() -> None:
    result = Mock()
    result.one_or_none.return_value = None

    session = AsyncMock()
    session.execute.return_value = result

    with pytest.raises(FamilyNotFoundError):
        asyncio.run(
            get_current_family(
                session=session,
                user_id=uuid.uuid4(),
            )
        )
