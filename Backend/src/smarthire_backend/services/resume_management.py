"""Queries for authenticated resume management."""

import logging
from pathlib import Path
import re
import uuid

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from smarthire_backend.models.entities import Resume
from smarthire_backend.services.resume_upload import (
    ResumeStorageError,
    _remove_stored_file,
    _storage_root,
)

logger = logging.getLogger(__name__)
_SAFE_STORAGE_KEY = re.compile(r"[0-9a-f]{32}\.(?:pdf|docx)\Z")


class ResumeDeletionError(RuntimeError):
    """Raised when a resume cannot be safely removed."""


def list_user_resumes(
    session: Session,
    *,
    user_id: int,
    limit: int,
    offset: int,
) -> list[Resume]:
    """Return a bounded, newest-first page of resumes owned by one user."""
    statement = (
        select(Resume)
        .where(Resume.user_id == user_id)
        .order_by(Resume.created_at.desc(), Resume.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(session.scalars(statement).all())


def get_user_resume(
    session: Session,
    *,
    user_id: int,
    resume_id: int,
) -> Resume | None:
    """Return a resume only when it belongs to the requested authenticated user."""
    statement = select(Resume).where(
        Resume.id == resume_id,
        Resume.user_id == user_id,
    )
    return session.scalar(statement)


def _stored_file_path(storage_root: Path, storage_key: str | None) -> Path | None:
    """Validate a UUID storage key and resolve it inside private storage."""
    if storage_key is None:
        return None
    if _SAFE_STORAGE_KEY.fullmatch(storage_key) is None:
        raise ResumeStorageError("Resume storage is unavailable.")

    path = storage_root / storage_key
    try:
        if path.is_symlink():
            raise ResumeStorageError("Resume storage is unavailable.")
        resolved_path = path.resolve(strict=False)
        if resolved_path.parent != storage_root:
            raise ResumeStorageError("Resume storage is unavailable.")
        if path.exists() and not path.is_file():
            raise ResumeStorageError("Resume storage is unavailable.")
    except (OSError, RuntimeError, ValueError):
        raise ResumeStorageError("Resume storage is unavailable.") from None
    return path


def _restore_quarantined_file(quarantined_path: Path, original_path: Path) -> bool:
    """Restore a quarantined file without overwriting any new file."""
    try:
        if not quarantined_path.exists():
            return False
        if original_path.exists() or original_path.is_symlink():
            logger.error("Resume file restoration failed; original path is occupied.")
            return False
        original_path.parent.mkdir(parents=True, exist_ok=True)
        quarantined_path.replace(original_path)
        return True
    except OSError:
        logger.error("Resume file restoration failed.")
        return False


def delete_user_resume(
    session: Session,
    *,
    user_id: int,
    resume_id: int,
) -> bool:
    """Delete one owned resume using a compensating file-quarantine step.

    Returns False when the resume is missing or belongs to another user.
    Database and filesystem operations cannot be committed atomically; the
    quarantine lets ordinary database failures restore the original file.
    """
    statement = select(Resume).where(
        Resume.id == resume_id,
        Resume.user_id == user_id,
    )
    try:
        resume = session.scalar(statement)
    except SQLAlchemyError:
        raise ResumeDeletionError("Resume deletion could not be completed.") from None
    if resume is None:
        return False

    storage_root = _storage_root()
    original_path = _stored_file_path(storage_root, resume.storage_key)
    quarantined_path: Path | None = None

    if original_path is not None and original_path.exists():
        quarantined_path = storage_root / f".{uuid.uuid4().hex}.deleting"
        try:
            original_path.replace(quarantined_path)
        except FileNotFoundError:
            # A missing file is safe to treat like a legacy record without one.
            quarantined_path = None
        except OSError:
            raise ResumeDeletionError("Resume deletion could not be completed.") from None

    try:
        session.delete(resume)
        session.flush()
        session.commit()
    except Exception:
        try:
            session.rollback()
        except Exception:
            pass
        if quarantined_path is not None:
            _restore_quarantined_file(quarantined_path, original_path)
        raise ResumeDeletionError("Resume deletion could not be completed.") from None

    if quarantined_path is not None and not _remove_stored_file(quarantined_path):
        # The row is already committed as deleted. The private tombstone remains
        # for reconciliation; return an error rather than claiming full success.
        raise ResumeDeletionError("Resume deletion could not be completed.")
    return True
