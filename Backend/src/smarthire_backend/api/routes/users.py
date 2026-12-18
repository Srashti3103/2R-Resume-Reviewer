"""Authenticated user profile routes."""

from typing import Annotated

from fastapi import APIRouter, Depends

from smarthire_backend.api.dependencies.auth import get_current_user
from smarthire_backend.models.entities import User
from smarthire_backend.schemas.users import UserProfileResponse

router = APIRouter(prefix="/users", tags=["users"])
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get("/me", response_model=UserProfileResponse)
def get_my_profile(current_user: CurrentUser) -> UserProfileResponse:
    """Return the profile associated with the caller's verified token."""
    return UserProfileResponse.model_validate(current_user)
