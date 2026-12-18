"""User authentication service for login requests."""

import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from smarthire_backend.core.security import hash_password, verify_password
from smarthire_backend.models.entities import User
from smarthire_backend.schemas.auth import LoginRequest
from smarthire_backend.services.registration import normalize_email

# Compute one valid Argon2 hash per worker process. Unknown-user checks reuse it
# so a request never pays for an extra hash generation.
_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


def authenticate_user(session: Session, request: LoginRequest) -> User | None:
    """Return the matching user only when the supplied password is valid."""
    email = normalize_email(str(request.email))
    user = session.scalar(select(User).where(User.email == email))
    password = request.password.get_secret_value()

    if user is None:
        verify_password(password, _DUMMY_PASSWORD_HASH)
        return None

    if not verify_password(password, user.password_hash):
        return None
    return user
