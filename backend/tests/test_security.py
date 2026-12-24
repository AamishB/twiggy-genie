import pytest

from app.core.security import hash_password, hash_token, new_token, verify_password


def test_password_round_trip():
    hashed = hash_password("correct horse")
    assert hashed != "correct horse"
    assert verify_password("correct horse", hashed)
    assert not verify_password("wrong horse", hashed)


def test_password_over_72_bytes_is_rejected():
    with pytest.raises(ValueError):
        hash_password("a" * 73)


def test_unknown_user_fails_without_error():
    assert verify_password("anything", None) is False


def test_tokens_are_unique_and_hashed_deterministically():
    a, b = new_token(), new_token()
    assert a != b and a.startswith("twg_")
    assert hash_token(a) == hash_token(a)
    assert hash_token(a) != a