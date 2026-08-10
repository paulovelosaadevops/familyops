from familyops_api.core.security import (
    generate_refresh_token,
    hash_refresh_token,
)


def test_refresh_tokens_are_random() -> None:
    first_token = generate_refresh_token()
    second_token = generate_refresh_token()

    assert first_token != second_token
    assert len(first_token) >= 80


def test_refresh_token_hash_is_deterministic() -> None:
    refresh_token = generate_refresh_token()

    first_hash = hash_refresh_token(refresh_token)
    second_hash = hash_refresh_token(refresh_token)

    assert first_hash == second_hash
    assert len(first_hash) == 64
    assert refresh_token not in first_hash
