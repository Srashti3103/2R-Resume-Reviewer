"""Authenticated account deletion and resume-file cleanup orchestration."""

import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from smarthire_backend.core.security import verify_password
from smarthire_backend.models.entities import User
from smarthire_backend.services.resume_management import (
    finalize_quarantined_resume_files,
    quarantine_account_resume_files,
    restore_quarantined_resume_files,
)
from smarthire_backend.services.resume_upload import _storage_root

logger = logging.getLogger(__name__)


class IncorrectAccountPasswordError(ValueError):
    """Raised when the authenticated user's confirmation password is wrong."""


class AccountDeletionError(RuntimeError):
    """Raised when account deletion or required recovery cannot complete."""


class AccountDeletionCleanupPendingError(AccountDeletionError):
    """Raised when committed resume files remain in quarantine for retry."""


def delete_user_account(
    session: Session,
    *,
    user: User,
    current_password: str,
    storage_dir: Path | None = None,
) -> None:
    """Delete one verified account and clean its quarantined resume files."""
    try:
        locked_user = session.scalar(
            select(User).where(User.id == user.id).with_for_update()
        )
    except SQLAlchemyError:
        session.rollback()
        raise AccountDeletionError from None
    if locked_user is None:
        session.rollback()
        raise AccountDeletionError
    if not verify_password(current_password, locked_user.password_hash):
        session.rollback()
        raise IncorrectAccountPasswordError

    try:
        storage_root = _storage_root(storage_dir)
    except Exception:
        session.rollback()
        raise AccountDeletionError from None
    try:
        quarantined_paths = quarantine_account_resume_files(
            session,
            user_id=locked_user.id,
            storage_dir=storage_root,
        )
    except Exception:
        try:
            session.rollback()
        except Exception:
            pass
        raise AccountDeletionError from None

    try:
        session.delete(locked_user)
        session.flush()
        session.commit()
    except Exception:
        database_state_known = False
        account_is_active = False
        try:
            session.rollback()
            account_is_active = session.scalar(
                select(User.id).where(User.id == user.id)
            ) is not None
            database_state_known = True
        except Exception:
            pass
        if database_state_known and account_is_active:
            if not restore_quarantined_resume_files(storage_root, quarantined_paths):
                logger.error("Account deletion rollback needs resume-file reconciliation.")
        else:
            # The commit result may be ambiguous. Keep mapped tombstones so the
            # reconciler can restore them if rows remain or unlink them if the
            # account deletion committed.
            logger.error("Account deletion needs resume-file reconciliation.")
        raise AccountDeletionError from None

    if not finalize_quarantined_resume_files(quarantined_paths):
        raise AccountDeletionCleanupPendingError from None
