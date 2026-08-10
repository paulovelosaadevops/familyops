import pytest
from pydantic import ValidationError

from familyops_api.schemas.auth import RefreshTokenRequest


def test_refresh_token_request_accepts_token() -> None:
    request = RefreshTokenRequest(refresh_token="valid-refresh-token")

    assert request.refresh_token == "valid-refresh-token"


def test_refresh_token_request_rejects_empty_token() -> None:
    with pytest.raises(ValidationError):
        RefreshTokenRequest(refresh_token="")


def test_refresh_token_request_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        RefreshTokenRequest(
            refresh_token="valid-refresh-token",
            unexpected="value",
        )
