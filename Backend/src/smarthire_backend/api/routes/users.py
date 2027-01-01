"""Authenticated user profile routes."""

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from smarthire_backend.api.dependencies.auth import get_current_user
from smarthire_backend.api.dependencies.rate_limit import enforce_rate_limit
from smarthire_backend.db.session import get_db
from smarthire_backend.models.entities import User
from smarthire_backend.schemas.users import (
    AccountDeletionRequest,
    PasswordUpdateRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
)
from smarthire_backend.services.password_management import (
    IncorrectCurrentPasswordError,
    PasswordUpdatePersistenceError,
    SamePasswordError,
    update_user_password,
)
from smarthire_backend.services.account_deletion import (
    AccountDeletionError,
    IncorrectAccountPasswordError,
    delete_user_account,
)

router = APIRouter(prefix="/users", tags=["users"])
CurrentUser = Annotated[User, Depends(get_current_user)]
DatabaseSession = Annotated[Session, Depends(get_db)]


@router.get("/me", response_model=UserProfileResponse)
def get_my_profile(current_user: CurrentUser) -> UserProfileResponse:
    """Return the profile associated with the caller's verified token."""
    return UserProfileResponse.model_validate(current_user)


@router.patch("/me", response_model=UserProfileResponse)
def update_my_profile(
    request: UserProfileUpdateRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> UserProfileResponse:
    """Update only the display name for the caller's verified account."""
    current_user.display_name = request.display_name
    try:
        session.flush()
        session.commit()
        session.refresh(current_user)
    except SQLAlchemyError:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Profile update could not be completed",
        ) from None

    return UserProfileResponse.model_validate(current_user)


@router.post(
    "/me/password",
    status_code=status.HTTP_204_NO_CONTENT,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": PasswordUpdateRequest.model_json_schema(),
                }
            },
        }
    },
)
async def update_my_password(
    http_request: Request,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> Response:
    """Change the authenticated user's password after verifying the current one."""
    settings = http_request.app.state.settings
    enforce_rate_limit(
        http_request,
        scope="password-update-user",
        identifier=str(current_user.id),
        limit=settings.rate_limit_password_update_requests,
        window_seconds=settings.rate_limit_password_update_window_seconds,
    )
    try:
        payload = await http_request.json()
        request = PasswordUpdateRequest.model_validate(payload)
    except (json.JSONDecodeError, UnicodeDecodeError, ValidationError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid password update request",
        ) from None

    new_password = request.new_password.get_secret_value()
    if not 8 <= len(new_password) <= 128:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="New password must be between 8 and 128 characters",
        )

    try:
        update_user_password(
            session,
            user=current_user,
            current_password=request.current_password.get_secret_value(),
            new_password=new_password,
        )
    except IncorrectCurrentPasswordError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        ) from None
    except SamePasswordError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="New password must be different from the current password",
        ) from None
    except PasswordUpdatePersistenceError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password update could not be completed",
        ) from None

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": AccountDeletionRequest.model_json_schema(),
                }
            },
        }
    },
)
async def delete_my_account(
    http_request: Request,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> Response:
    """Delete the authenticated user's account after password confirmation."""
    try:
        payload = await http_request.json()
        request = AccountDeletionRequest.model_validate(payload)
    except (json.JSONDecodeError, UnicodeDecodeError, ValidationError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid account deletion request",
        ) from None

    try:
        delete_user_account(
            session,
            user=current_user,
            current_password=request.current_password.get_secret_value(),
        )
    except IncorrectAccountPasswordError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        ) from None
    except AccountDeletionError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Account deletion could not be completed",
        ) from None

    return Response(status_code=status.HTTP_204_NO_CONTENT)
