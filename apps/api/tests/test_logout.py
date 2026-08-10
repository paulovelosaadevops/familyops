import asyncio
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from familyops_api.services.auth import logout_refresh_token


def test_logout_with_unknown_token_is_idempotent() -> None:
    session = AsyncMock()
    session.scalar.return_value = None

    asyncio.run(
        logout_refresh_token(
            session=session,
            plain_token="unknown-refresh-token",
        )
    )

    session.commit.assert_not_awaited()


def test_logout_revokes_active_token_family() -> None:
    family_id = uuid.uuid4()
    stored_token = SimpleNamespace(family_id=family_id)
    active_family_token = SimpleNamespace(revoked_at=None)
    already_revoked_token = SimpleNamespace(revoked_at="previous-revocation")

    family_result = Mock()
    family_result.all.return_value = [
        active_family_token,
        already_revoked_token,
    ]

    session = AsyncMock()
    session.scalar.return_value = stored_token
    session.scalars.return_value = family_result

    asyncio.run(
        logout_refresh_token(
            session=session,
            plain_token="valid-refresh-token",
        )
    )

    assert active_family_token.revoked_at is not None
    assert already_revoked_token.revoked_at == "previous-revocation"
    session.commit.assert_awaited_once()
