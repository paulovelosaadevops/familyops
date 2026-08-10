import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from familyops_api.models.family_invitation import FamilyInvitationStatus
from familyops_api.models.family_membership import FamilyRole
from familyops_api.schemas.family_invitations import FamilyInvitationCreateRequest
from familyops_api.services import family_invitations as service


def test_invitation_request_normalizes_email() -> None:
    request = FamilyInvitationCreateRequest(
        email="  CONVIDADO@EXAMPLE.COM  ",
        role=FamilyRole.MEMBER,
    )

    assert str(request.email) == "convidado@example.com"


def test_invitation_request_rejects_owner_role() -> None:
    with pytest.raises(ValidationError):
        FamilyInvitationCreateRequest(
            email="convidado@example.com",
            role=FamilyRole.OWNER,
        )


def test_owner_can_create_family_invitation() -> None:
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    family = SimpleNamespace(id=uuid.uuid4())
    owner_membership = SimpleNamespace(role=FamilyRole.OWNER)
    current_user = SimpleNamespace(
        id=uuid.uuid4(),
        email="owner@example.com",
    )

    session = AsyncMock()
    session.add = Mock()
    session.scalar.side_effect = [None, None]

    raw_token = "secure-invitation-token"
    token_hash = "a" * 64

    with (
        patch.object(
            service,
            "get_current_family",
            new=AsyncMock(return_value=(family, owner_membership)),
        ),
        patch.object(service, "_utc_now", return_value=now),
        patch.object(
            service,
            "generate_family_invitation_token",
            return_value=raw_token,
        ),
        patch.object(
            service,
            "hash_family_invitation_token",
            return_value=token_hash,
        ),
    ):
        invitation, returned_token = asyncio.run(
            service.create_family_invitation(
                session=session,
                current_user=current_user,
                email="  CONVIDADO@EXAMPLE.COM  ",
                role=FamilyRole.MEMBER,
            )
        )

    assert invitation.family_id == family.id
    assert invitation.invited_by_user_id == current_user.id
    assert invitation.email == "convidado@example.com"
    assert invitation.role == FamilyRole.MEMBER
    assert invitation.status == FamilyInvitationStatus.PENDING
    assert invitation.token_hash == token_hash
    assert invitation.expires_at == now + timedelta(
        hours=service.settings.family_invitation_expire_hours
    )
    assert returned_token == raw_token

    session.add.assert_called_once_with(invitation)
    session.commit.assert_awaited_once()
    session.rollback.assert_not_awaited()
    session.refresh.assert_awaited_once_with(invitation)


def test_non_owner_cannot_create_family_invitation() -> None:
    family = SimpleNamespace(id=uuid.uuid4())
    member_membership = SimpleNamespace(role=FamilyRole.MEMBER)
    current_user = SimpleNamespace(id=uuid.uuid4())

    session = AsyncMock()
    session.add = Mock()

    with patch.object(
        service,
        "get_current_family",
        new=AsyncMock(return_value=(family, member_membership)),
    ):
        with pytest.raises(service.InvitationPermissionDeniedError):
            asyncio.run(
                service.create_family_invitation(
                    session=session,
                    current_user=current_user,
                    email="convidado@example.com",
                    role=FamilyRole.MEMBER,
                )
            )

    session.scalar.assert_not_awaited()
    session.add.assert_not_called()
    session.commit.assert_not_awaited()


def test_pending_invitation_cannot_be_duplicated() -> None:
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    family = SimpleNamespace(id=uuid.uuid4())
    owner_membership = SimpleNamespace(role=FamilyRole.OWNER)
    current_user = SimpleNamespace(id=uuid.uuid4())
    pending_invitation = SimpleNamespace(
        status=FamilyInvitationStatus.PENDING,
        expires_at=now + timedelta(hours=1),
    )

    session = AsyncMock()
    session.add = Mock()
    session.scalar.side_effect = [None, pending_invitation]

    with (
        patch.object(
            service,
            "get_current_family",
            new=AsyncMock(return_value=(family, owner_membership)),
        ),
        patch.object(service, "_utc_now", return_value=now),
    ):
        with pytest.raises(service.InvitationAlreadyExistsError):
            asyncio.run(
                service.create_family_invitation(
                    session=session,
                    current_user=current_user,
                    email="convidado@example.com",
                    role=FamilyRole.MEMBER,
                )
            )

    session.add.assert_not_called()
    session.flush.assert_not_awaited()
    session.commit.assert_not_awaited()


def test_user_with_family_cannot_be_invited() -> None:
    family = SimpleNamespace(id=uuid.uuid4())
    owner_membership = SimpleNamespace(role=FamilyRole.OWNER)
    existing_membership = SimpleNamespace(family_id=uuid.uuid4())
    current_user = SimpleNamespace(id=uuid.uuid4())

    session = AsyncMock()
    session.add = Mock()
    session.scalar.return_value = existing_membership

    with patch.object(
        service,
        "get_current_family",
        new=AsyncMock(return_value=(family, owner_membership)),
    ):
        with pytest.raises(service.InvitedUserAlreadyHasFamilyError):
            asyncio.run(
                service.create_family_invitation(
                    session=session,
                    current_user=current_user,
                    email="convidado@example.com",
                    role=FamilyRole.ADMIN,
                )
            )

    session.add.assert_not_called()
    session.commit.assert_not_awaited()


def test_user_can_accept_valid_invitation() -> None:
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    current_user = SimpleNamespace(
        id=uuid.uuid4(),
        email="convidado@example.com",
    )
    invitation = SimpleNamespace(
        family_id=uuid.uuid4(),
        email="convidado@example.com",
        role=FamilyRole.MEMBER,
        status=FamilyInvitationStatus.PENDING,
        expires_at=now + timedelta(hours=1),
        accepted_at=None,
    )

    session = AsyncMock()
    session.add = Mock()
    session.scalar.side_effect = [invitation, None]

    with (
        patch.object(
            service,
            "hash_family_invitation_token",
            return_value="b" * 64,
        ),
        patch.object(service, "_utc_now", return_value=now),
    ):
        membership = asyncio.run(
            service.accept_family_invitation(
                session=session,
                current_user=current_user,
                raw_token="valid-invitation-token",
            )
        )

    assert membership.family_id == invitation.family_id
    assert membership.user_id == current_user.id
    assert membership.role == FamilyRole.MEMBER
    assert invitation.status == FamilyInvitationStatus.ACCEPTED
    assert invitation.accepted_at == now

    session.add.assert_called_once_with(membership)
    session.commit.assert_awaited_once()
    session.rollback.assert_not_awaited()
    session.refresh.assert_awaited_once_with(membership)


def test_invitation_cannot_be_accepted_by_another_email() -> None:
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    current_user = SimpleNamespace(
        id=uuid.uuid4(),
        email="outra-pessoa@example.com",
    )
    invitation = SimpleNamespace(
        email="convidado@example.com",
        status=FamilyInvitationStatus.PENDING,
        expires_at=now + timedelta(hours=1),
    )

    session = AsyncMock()
    session.add = Mock()
    session.scalar.return_value = invitation

    with (
        patch.object(
            service,
            "hash_family_invitation_token",
            return_value="c" * 64,
        ),
        patch.object(service, "_utc_now", return_value=now),
    ):
        with pytest.raises(service.InvitationEmailMismatchError):
            asyncio.run(
                service.accept_family_invitation(
                    session=session,
                    current_user=current_user,
                    raw_token="valid-invitation-token",
                )
            )

    session.add.assert_not_called()
    session.commit.assert_not_awaited()


def test_expired_invitation_cannot_be_accepted() -> None:
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    current_user = SimpleNamespace(
        id=uuid.uuid4(),
        email="convidado@example.com",
    )
    invitation = SimpleNamespace(
        email="convidado@example.com",
        status=FamilyInvitationStatus.PENDING,
        expires_at=now,
    )

    session = AsyncMock()
    session.add = Mock()
    session.scalar.return_value = invitation

    with (
        patch.object(
            service,
            "hash_family_invitation_token",
            return_value="d" * 64,
        ),
        patch.object(service, "_utc_now", return_value=now),
    ):
        with pytest.raises(service.InvitationExpiredError):
            asyncio.run(
                service.accept_family_invitation(
                    session=session,
                    current_user=current_user,
                    raw_token="expired-invitation-token",
                )
            )

    assert invitation.status == FamilyInvitationStatus.EXPIRED
    session.add.assert_not_called()
    session.commit.assert_awaited_once()


def test_listing_marks_expired_pending_invitations() -> None:
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    family = SimpleNamespace(id=uuid.uuid4())
    owner_membership = SimpleNamespace(role=FamilyRole.OWNER)
    current_user = SimpleNamespace(id=uuid.uuid4())

    expired_invitation = SimpleNamespace(
        status=FamilyInvitationStatus.PENDING,
        expires_at=now - timedelta(minutes=1),
    )
    active_invitation = SimpleNamespace(
        status=FamilyInvitationStatus.PENDING,
        expires_at=now + timedelta(hours=1),
    )

    scalar_result = Mock()
    scalar_result.all.return_value = [
        active_invitation,
        expired_invitation,
    ]

    session = AsyncMock()
    session.scalars.return_value = scalar_result

    with (
        patch.object(
            service,
            "get_current_family",
            new=AsyncMock(return_value=(family, owner_membership)),
        ),
        patch.object(service, "_utc_now", return_value=now),
    ):
        invitations = asyncio.run(
            service.list_family_invitations(
                session=session,
                current_user=current_user,
            )
        )

    assert invitations == [active_invitation, expired_invitation]
    assert active_invitation.status == FamilyInvitationStatus.PENDING
    assert expired_invitation.status == FamilyInvitationStatus.EXPIRED
    session.commit.assert_awaited_once()


def test_owner_can_revoke_pending_invitation() -> None:
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    family = SimpleNamespace(id=uuid.uuid4())
    owner_membership = SimpleNamespace(role=FamilyRole.OWNER)
    current_user = SimpleNamespace(id=uuid.uuid4())
    invitation_id = uuid.uuid4()
    invitation = SimpleNamespace(
        id=invitation_id,
        family_id=family.id,
        status=FamilyInvitationStatus.PENDING,
        revoked_at=None,
    )

    session = AsyncMock()
    session.scalar.return_value = invitation

    with (
        patch.object(
            service,
            "get_current_family",
            new=AsyncMock(return_value=(family, owner_membership)),
        ),
        patch.object(service, "_utc_now", return_value=now),
    ):
        result = asyncio.run(
            service.revoke_family_invitation(
                session=session,
                current_user=current_user,
                invitation_id=invitation_id,
            )
        )

    assert result is invitation
    assert invitation.status == FamilyInvitationStatus.REVOKED
    assert invitation.revoked_at == now
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(invitation)


def test_accepted_invitation_cannot_be_revoked() -> None:
    family = SimpleNamespace(id=uuid.uuid4())
    owner_membership = SimpleNamespace(role=FamilyRole.OWNER)
    current_user = SimpleNamespace(id=uuid.uuid4())
    invitation = SimpleNamespace(
        id=uuid.uuid4(),
        family_id=family.id,
        status=FamilyInvitationStatus.ACCEPTED,
    )

    session = AsyncMock()
    session.scalar.return_value = invitation

    with patch.object(
        service,
        "get_current_family",
        new=AsyncMock(return_value=(family, owner_membership)),
    ):
        with pytest.raises(service.InvitationUnavailableError):
            asyncio.run(
                service.revoke_family_invitation(
                    session=session,
                    current_user=current_user,
                    invitation_id=invitation.id,
                )
            )

    session.commit.assert_not_awaited()
    session.refresh.assert_not_awaited()


def test_unknown_invitation_token_is_rejected() -> None:
    current_user = SimpleNamespace(
        id=uuid.uuid4(),
        email="convidado@example.com",
    )

    session = AsyncMock()
    session.add = Mock()
    session.scalar.return_value = None

    with patch.object(
        service,
        "hash_family_invitation_token",
        return_value="e" * 64,
    ):
        with pytest.raises(service.InvitationNotFoundError):
            asyncio.run(
                service.accept_family_invitation(
                    session=session,
                    current_user=current_user,
                    raw_token="unknown-invitation-token",
                )
            )

    session.add.assert_not_called()
    session.commit.assert_not_awaited()
    session.rollback.assert_not_awaited()


def test_used_invitation_cannot_be_accepted_again() -> None:
    current_user = SimpleNamespace(
        id=uuid.uuid4(),
        email="convidado@example.com",
    )
    invitation = SimpleNamespace(
        email="convidado@example.com",
        status=FamilyInvitationStatus.ACCEPTED,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )

    session = AsyncMock()
    session.add = Mock()
    session.scalar.return_value = invitation

    with patch.object(
        service,
        "hash_family_invitation_token",
        return_value="f" * 64,
    ):
        with pytest.raises(service.InvitationUnavailableError):
            asyncio.run(
                service.accept_family_invitation(
                    session=session,
                    current_user=current_user,
                    raw_token="used-invitation-token",
                )
            )

    session.add.assert_not_called()
    session.commit.assert_not_awaited()


def test_user_with_family_cannot_accept_invitation() -> None:
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    current_user = SimpleNamespace(
        id=uuid.uuid4(),
        email="convidado@example.com",
    )
    invitation = SimpleNamespace(
        email="convidado@example.com",
        status=FamilyInvitationStatus.PENDING,
        expires_at=now + timedelta(hours=1),
    )
    existing_membership = SimpleNamespace(
        family_id=uuid.uuid4(),
        user_id=current_user.id,
    )

    session = AsyncMock()
    session.add = Mock()
    session.scalar.side_effect = [
        invitation,
        existing_membership,
    ]

    with (
        patch.object(
            service,
            "hash_family_invitation_token",
            return_value="1" * 64,
        ),
        patch.object(service, "_utc_now", return_value=now),
    ):
        with pytest.raises(service.InvitedUserAlreadyHasFamilyError):
            asyncio.run(
                service.accept_family_invitation(
                    session=session,
                    current_user=current_user,
                    raw_token="valid-invitation-token",
                )
            )

    session.add.assert_not_called()
    session.commit.assert_not_awaited()


def test_expired_pending_invitation_is_replaced() -> None:
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    family = SimpleNamespace(id=uuid.uuid4())
    owner_membership = SimpleNamespace(role=FamilyRole.OWNER)
    current_user = SimpleNamespace(id=uuid.uuid4())
    expired_invitation = SimpleNamespace(
        status=FamilyInvitationStatus.PENDING,
        expires_at=now - timedelta(minutes=1),
    )

    session = AsyncMock()
    session.add = Mock()
    session.scalar.side_effect = [
        None,
        expired_invitation,
    ]

    with (
        patch.object(
            service,
            "get_current_family",
            new=AsyncMock(return_value=(family, owner_membership)),
        ),
        patch.object(service, "_utc_now", return_value=now),
        patch.object(
            service,
            "generate_family_invitation_token",
            return_value="new-invitation-token",
        ),
        patch.object(
            service,
            "hash_family_invitation_token",
            return_value="2" * 64,
        ),
    ):
        invitation, raw_token = asyncio.run(
            service.create_family_invitation(
                session=session,
                current_user=current_user,
                email="convidado@example.com",
                role=FamilyRole.MEMBER,
            )
        )

    assert expired_invitation.status == FamilyInvitationStatus.EXPIRED
    assert invitation.status == FamilyInvitationStatus.PENDING
    assert invitation.email == "convidado@example.com"
    assert raw_token == "new-invitation-token"

    session.flush.assert_awaited_once()
    session.add.assert_called_once_with(invitation)
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(invitation)


def test_creation_integrity_error_rolls_back_transaction() -> None:
    family = SimpleNamespace(id=uuid.uuid4())
    owner_membership = SimpleNamespace(role=FamilyRole.OWNER)
    current_user = SimpleNamespace(id=uuid.uuid4())

    session = AsyncMock()
    session.add = Mock()
    session.scalar.side_effect = [None, None]
    session.commit.side_effect = IntegrityError(
        "INSERT INTO family_invitations",
        {},
        Exception("duplicate invitation"),
    )

    with (
        patch.object(
            service,
            "get_current_family",
            new=AsyncMock(return_value=(family, owner_membership)),
        ),
        patch.object(
            service,
            "generate_family_invitation_token",
            return_value="generated-invitation-token",
        ),
        patch.object(
            service,
            "hash_family_invitation_token",
            return_value="3" * 64,
        ),
    ):
        with pytest.raises(service.InvitationAlreadyExistsError):
            asyncio.run(
                service.create_family_invitation(
                    session=session,
                    current_user=current_user,
                    email="convidado@example.com",
                    role=FamilyRole.MEMBER,
                )
            )

    session.commit.assert_awaited_once()
    session.rollback.assert_awaited_once()
    session.refresh.assert_not_awaited()


def test_acceptance_integrity_error_rolls_back_transaction() -> None:
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    current_user = SimpleNamespace(
        id=uuid.uuid4(),
        email="convidado@example.com",
    )
    invitation = SimpleNamespace(
        family_id=uuid.uuid4(),
        email="convidado@example.com",
        role=FamilyRole.MEMBER,
        status=FamilyInvitationStatus.PENDING,
        expires_at=now + timedelta(hours=1),
        accepted_at=None,
    )

    session = AsyncMock()
    session.add = Mock()
    session.scalar.side_effect = [invitation, None]
    session.commit.side_effect = IntegrityError(
        "INSERT INTO family_memberships",
        {},
        Exception("duplicate membership"),
    )

    with (
        patch.object(
            service,
            "hash_family_invitation_token",
            return_value="4" * 64,
        ),
        patch.object(service, "_utc_now", return_value=now),
    ):
        with pytest.raises(service.InvitedUserAlreadyHasFamilyError):
            asyncio.run(
                service.accept_family_invitation(
                    session=session,
                    current_user=current_user,
                    raw_token="valid-invitation-token",
                )
            )

    session.add.assert_called_once()
    session.commit.assert_awaited_once()
    session.rollback.assert_awaited_once()
    session.refresh.assert_not_awaited()
