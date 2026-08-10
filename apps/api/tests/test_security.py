from familyops_api.core.security import (
    hash_password,
    verify_password,
)


def test_password_is_hashed_and_can_be_verified() -> None:
    plain_password = "SenhaForte#2026"

    hashed_password = hash_password(plain_password)

    assert hashed_password != plain_password
    assert verify_password(plain_password, hashed_password)
    assert not verify_password(
        "SenhaIncorreta#2026",
        hashed_password,
    )
