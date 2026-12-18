"""Authentication API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from smarthire_backend.core.config import get_settings
from smarthire_backend.core.security import (
    AuthenticationConfigurationError,
    create_access_token,
)
from smarthire_backend.db.session import get_db
from smarthire_backend.schemas.auth import (
    AccessTokenResponse,
    LoginRequest,
    RegisteredUserResponse,
    RegistrationRequest,
)
from smarthire_backend.services.authentication import authenticate_user
from smarthire_backend.services.registration import (
    DuplicateEmailError,
    RegistrationPersistenceError,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["authentication"])
DatabaseSession = Annotated[Session, Depends(get_db)]


@router.post(
    "/register",
    response_model=RegisteredUserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(request: RegistrationRequest, session: DatabaseSession) -> RegisteredUserResponse:
    """Create a user account and return only its public fields."""
    try:
        return register_user(session, request)
    except DuplicateEmailError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from None
    except RegistrationPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registration could not be completed",
        ) from None


@router.post("/login", response_model=AccessTokenResponse)
def login(request: LoginRequest, session: DatabaseSession) -> AccessTokenResponse:
    """Authenticate a user and issue a configured bearer access token."""
    try:
        user = authenticate_user(session, request)
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication could not be completed",
        ) from None

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    settings = get_settings()
    try:
        access_token = create_access_token(user.id, settings=settings)
    except AuthenticationConfigurationError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication service is unavailable",
        ) from None

    return AccessTokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.access_token_expire_minutes * 60,
    )
