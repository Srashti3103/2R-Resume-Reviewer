"""Password updates for authenticated users."""

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from smarthire_backend.core.security import hash_password, verify_password
from smarthire_backend.models.entities import User


class IncorrectCurrentPasswordError(ValueError):
    """Raised when the supplied current password does not match."""


class SamePasswordError(ValueError):
    """Raised when the new password matches the current password."""


class PasswordUpdatePersistenceError(RuntimeError):
    """Raised when a password update cannot be committed safely."""


def update_user_password(
    session: Session,
    *,
    user: User,
    current_password: str,
    new_password: str,
) -> None:
    """Verify credentials, hash the replacement, and commit the update."""
    if not verify_password(current_password, user.password_hash):
        raise IncorrectCurrentPasswordError
    if current_password == new_password:
        raise SamePasswordError

    user.password_hash = hash_password(new_password)
    try:
        session.flush()
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise PasswordUpdatePersistenceError from None
