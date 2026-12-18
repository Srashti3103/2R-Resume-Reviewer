"""Dependencies for authenticating bearer access tokens."""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from smarthire_backend.core.security import (
    AuthenticationConfigurationError,
    InvalidAccessTokenError,
    verify_access_token,
)
from smarthire_backend.db.session import get_db
from smarthire_backend.models.entities import User

_bearer_scheme = HTTPBearer(auto_error=False)
_INVALID_CREDENTIALS = "Could not validate credentials"
_INTERNAL_AUTH_ERROR = "Authentication could not be completed"
_MAX_SIGNED_BIGINT = 2**63 - 1


def _unauthorized() -> HTTPException:
    """Create the same challenge response for every invalid credential case."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=_INVALID_CREDENTIALS,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)
    ],
    session: Annotated[Session, Depends(get_db)],
) -> User:
    """Validate a bearer token and load its active user record."""
    if credentials is None:
        raise _unauthorized()

    try:
        claims = verify_access_token(credentials.credentials)
    except InvalidAccessTokenError:
        raise _unauthorized() from None
    except AuthenticationConfigurationError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=_INTERNAL_AUTH_ERROR,
        ) from None

    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.isascii() or not subject.isdecimal():
        raise _unauthorized()
    if len(subject) > 19 or subject.startswith("0"):
        raise _unauthorized()

    user_id = int(subject)
    if user_id <= 0 or user_id > _MAX_SIGNED_BIGINT:
        raise _unauthorized()

    try:
        user = session.get(User, user_id)
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=_INTERNAL_AUTH_ERROR,
        ) from None

    if user is None:
        raise _unauthorized()
    return user
