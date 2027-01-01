"""Authentication API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from smarthire_backend.core.config import get_settings
from smarthire_backend.core.security import (
    AuthenticationConfigurationError,
    create_access_token,
)
from smarthire_backend.api.dependencies.rate_limit import (
    client_ip_identifier,
    enforce_rate_limit,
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
    normalize_email,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["authentication"])
DatabaseSession = Annotated[Session, Depends(get_db)]


@router.post(
    "/register",
    response_model=RegisteredUserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    request: RegistrationRequest,
    session: DatabaseSession,
    http_request: Request,
) -> RegisteredUserResponse:
    """Create a user account and return only its public fields."""
    settings = http_request.app.state.settings
    enforce_rate_limit(
        http_request,
        scope="registration-ip",
        identifier=client_ip_identifier(http_request),
        limit=settings.rate_limit_registration_requests,
        window_seconds=settings.rate_limit_registration_window_seconds,
    )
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
def login(
    request: LoginRequest,
    session: DatabaseSession,
    http_request: Request,
) -> AccessTokenResponse:
    """Authenticate a user and issue a configured bearer access token."""
    settings = http_request.app.state.settings
    enforce_rate_limit(
        http_request,
        scope="login-ip",
        identifier=client_ip_identifier(http_request),
        limit=settings.rate_limit_login_ip_requests,
        window_seconds=settings.rate_limit_login_ip_window_seconds,
    )
    enforce_rate_limit(
        http_request,
        scope="login-account",
        identifier=normalize_email(str(request.email)),
        limit=settings.rate_limit_login_account_requests,
        window_seconds=settings.rate_limit_login_account_window_seconds,
    )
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
