"""Reusable password hashing and JWT access-token utilities."""

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher

from smarthire_backend.core.config import (
    JWT_SECRET_MINIMUM_BYTES,
    Settings,
    get_settings,
)

JWT_ALGORITHM = "HS256"
_password_hash = PasswordHash((Argon2Hasher(),))


class AuthenticationConfigurationError(RuntimeError):
    """Raised when token signing configuration is absent or unsafe."""


class InvalidAccessTokenError(ValueError):
    """Raised when an access token cannot be trusted or is expired."""


def hash_password(password: str) -> str:
    """Return an Argon2id password hash suitable for storage."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must be a non-empty string")
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password without exposing malformed-hash details."""
    if not isinstance(password, str) or not isinstance(password_hash, str):
        return False
    if not password or not password_hash:
        return False
    try:
        return _password_hash.verify(password, password_hash)
    except (HashVerificationError, UnknownHashError, ValueError):
        return False


def _signing_settings(settings: Settings | None = None) -> tuple[str, int]:
    """Validate token settings and return the secret and expiry duration."""
    active_settings = settings or get_settings()
    configured_secret = active_settings.jwt_secret_key
    if configured_secret is None:
        raise AuthenticationConfigurationError(
            "SMARTHIRE_JWT_SECRET_KEY must be configured before using access tokens"
        )

    secret = configured_secret.get_secret_value()
    if len(secret.encode("utf-8")) < JWT_SECRET_MINIMUM_BYTES:
        raise AuthenticationConfigurationError(
            "SMARTHIRE_JWT_SECRET_KEY must contain at least 32 UTF-8 bytes"
        )

    return secret, active_settings.access_token_expire_minutes


def create_access_token(
    subject: str | int,
    *,
    settings: Settings | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed HS256 access token with subject, issued-at, and expiry."""
    subject_value = str(subject).strip()
    if not subject_value:
        raise ValueError("Token subject must be a non-empty user identifier")

    secret, expire_minutes = _signing_settings(settings)
    now = datetime.now(timezone.utc)
    lifetime = expires_delta or timedelta(minutes=expire_minutes)
    if lifetime <= timedelta(0):
        raise ValueError("Token lifetime must be positive")

    claims = {
        "sub": subject_value,
        "iat": now,
        "exp": now + lifetime,
    }
    return jwt.encode(claims, secret, algorithm=JWT_ALGORITHM)


def verify_access_token(
    token: str, *, settings: Settings | None = None
) -> dict[str, Any]:
    """Validate the token signature and expiry, returning its claims."""
    secret, _ = _signing_settings(settings)
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            options={
                "require": ["exp", "sub"],
                "verify_signature": True,
                "verify_exp": True,
            },
        )
    except (jwt.InvalidTokenError, TypeError, ValueError) as exc:
        raise InvalidAccessTokenError("Access token is invalid or expired") from exc

    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise InvalidAccessTokenError("Access token is invalid or expired")
    return claims
