import uuid

import jwt
import pytest

from familyops_api.core.config import settings
from familyops_api.core.security import (
    InvalidAccessTokenError,
    create_access_token,
    decode_access_token,
)


def test_access_token_contains_expected_claims() -> None:
    user_id = uuid.uuid4()

    token = create_access_token(user_id)

    payload = jwt.decode(
        token,
        settings.jwt_secret_key.get_secret_value(),
        algorithms=[settings.jwt_algorithm],
    )

    assert payload["sub"] == str(user_id)
    assert payload["type"] == "access"
    assert payload["jti"]
    assert payload["exp"] > payload["iat"]


def test_access_token_returns_user_id() -> None:
    user_id = uuid.uuid4()

    token = create_access_token(user_id)

    assert decode_access_token(token) == user_id


def test_invalid_access_token_is_rejected() -> None:
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token("invalid-token")
