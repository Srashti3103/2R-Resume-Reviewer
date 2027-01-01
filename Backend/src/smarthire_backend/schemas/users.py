"""Public user profile schemas."""

from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)


class PasswordUpdateRequest(BaseModel):
    """Credentials required to change the authenticated user's password."""

    model_config = ConfigDict(extra="forbid")

    current_password: SecretStr = Field(
        max_length=128,
        description="The account's current password (up to 128 characters)",
    )
    new_password: SecretStr = Field(
        description="The replacement password (8 to 128 characters)",
        json_schema_extra={"minLength": 8, "maxLength": 128},
    )


class AccountDeletionRequest(BaseModel):
    """Password confirmation required to delete the authenticated account."""

    model_config = ConfigDict(extra="forbid")

    current_password: SecretStr = Field(
        max_length=128,
        description="The account's current password (up to 128 characters)",
    )


class UserProfileUpdateRequest(BaseModel):
    """Supported changes to the authenticated user's public profile."""

    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=160)

    @field_validator("display_name", mode="before")
    @classmethod
    def trim_display_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class UserProfileResponse(BaseModel):
    """Safe profile fields exposed to the authenticated user."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    display_name: str | None
    created_at: datetime
