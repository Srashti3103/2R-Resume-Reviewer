"""User registration business logic."""

import re

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from smarthire_backend.core.security import hash_password
from smarthire_backend.models.entities import User
from smarthire_backend.schemas.auth import RegistrationRequest


class DuplicateEmailError(ValueError):
    """Raised when a normalized email is already registered."""


class RegistrationPersistenceError(RuntimeError):
    """Raised when registration persistence fails for another reason."""


def normalize_email(email: str) -> str:
    """Trim and case-normalize an email address for consistent uniqueness."""
    return email.strip().casefold()


def _is_email_unique_violation(error: IntegrityError) -> bool:
    """Recognize only MySQL's duplicate-key error for the email unique key."""
    original_args = getattr(error.orig, "args", ())
    if len(original_args) < 2 or original_args[0] != 1062:
        return False

    message = str(original_args[1]).lower()
    match = re.search(r"for key\s+[`'\"]?([^`'\"\s]+)", message)
    if match is None:
        return False
    key_name = match.group(1).rsplit(".", maxsplit=1)[-1].strip("`'\"")
    return key_name == "email"


def register_user(session: Session, request: RegistrationRequest) -> User:
    """Create a user with a normalized email and an Argon2 password hash."""
    email = normalize_email(str(request.email))
    password_hash = hash_password(request.password.get_secret_value())

    try:
        existing_id = session.scalar(select(User.id).where(User.email == email))
        if existing_id is not None:
            raise DuplicateEmailError("An account with this email already exists")

        user = User(
            email=email,
            password_hash=password_hash,
            display_name=request.display_name,
        )
        session.add(user)
        session.flush()
        session.refresh(user)
        session.commit()
        return user
    except DuplicateEmailError:
        session.rollback()
        raise
    except IntegrityError as exc:
        session.rollback()
        if _is_email_unique_violation(exc):
            raise DuplicateEmailError(
                "An account with this email already exists"
            ) from None
        raise RegistrationPersistenceError(
            "Registration could not be completed"
        ) from None
    except SQLAlchemyError:
        session.rollback()
        raise RegistrationPersistenceError(
            "Registration could not be completed"
        ) from None
