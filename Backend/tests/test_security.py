from datetime import datetime, timedelta, timezone
import secrets

import jwt
import pytest
from pydantic import SecretStr

from smarthire_backend.core.config import Settings
from smarthire_backend.core.security import (
    JWT_ALGORITHM,
    AuthenticationConfigurationError,
    InvalidAccessTokenError,
    create_access_token,
    hash_password,
    verify_access_token,
    verify_password,
)

_TEST_SECRET = secrets.token_urlsafe(48)


def _settings(secret: str | None = _TEST_SECRET) -> Settings:
    return Settings(
        _env_file=None,
        jwt_secret_key=SecretStr(secret) if secret is not None else None,
        access_token_expire_minutes=15,
    )


def test_password_hashing_and_correct_verification() -> None:
    password = "a local test password"
    password_hash = hash_password(password)

    assert password not in password_hash
    assert password_hash.startswith("$argon2id$")
    assert verify_password(password, password_hash) is True


def test_incorrect_password_does_not_verify() -> None:
    password_hash = hash_password("correct test password")

    assert verify_password("incorrect test password", password_hash) is False


def test_invalid_password_hash_is_rejected_safely() -> None:
    assert verify_password("any test password", "not-a-password-hash") is False


def test_access_token_is_created_and_verified() -> None:
    token = create_access_token("user-123", settings=_settings())
    claims = verify_access_token(token, settings=_settings())

    assert claims["sub"] == "user-123"
    assert "exp" in claims
    assert "iat" in claims


def test_expired_access_token_is_rejected() -> None:
    expired_token = jwt.encode(
        {
            "sub": "user-123",
            "iat": datetime.now(timezone.utc) - timedelta(minutes=2),
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        _TEST_SECRET,
        algorithm=JWT_ALGORITHM,
    )

    with pytest.raises(InvalidAccessTokenError):
        verify_access_token(expired_token, settings=_settings())


def test_invalid_signature_is_rejected() -> None:
    token = create_access_token("user-123", settings=_settings())

    with pytest.raises(InvalidAccessTokenError):
        verify_access_token(token, settings=_settings("a different unit-test signing key"))


def test_malformed_access_token_is_rejected() -> None:
    with pytest.raises(InvalidAccessTokenError):
        verify_access_token("not.a.valid.jwt", settings=_settings())


def test_missing_signing_secret_is_rejected() -> None:
    with pytest.raises(AuthenticationConfigurationError, match="SMARTHIRE_JWT_SECRET_KEY"):
        create_access_token("user-123", settings=_settings(None))


def test_weak_signing_secret_is_rejected() -> None:
    with pytest.raises(AuthenticationConfigurationError, match="32 UTF-8 bytes"):
        create_access_token("user-123", settings=_settings("short-test-key"))


def test_token_expiry_setting_must_be_positive() -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, access_token_expire_minutes=0)
