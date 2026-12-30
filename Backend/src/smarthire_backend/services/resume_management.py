"""Queries for authenticated resume management."""

import logging
import os
from pathlib import Path
import re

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
_QUARANTINE_NAME = re.compile(
    r"\.(?P<storage_key>[0-9a-f]{32}\.(?:pdf|docx))\.deleting\Z"
)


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
    ).with_for_update()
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
        if quarantined_path.is_symlink() or not quarantined_path.is_file():
            return False
        if original_path.exists() or original_path.is_symlink():
            if original_path.is_file() and os.path.samefile(
                original_path, quarantined_path
            ):
                return _remove_stored_file(quarantined_path)
            logger.error("Resume file restoration failed; original path is occupied.")
            return False
        original_path.parent.mkdir(parents=True, exist_ok=True)
        quarantined_path.replace(original_path)
        return True
    except OSError:
        logger.error("Resume file restoration failed.")
        return False


def _quarantine_resume_file(storage_root: Path, storage_key: str | None) -> Path | None:
    """Move one validated private resume to a uniquely named recovery tombstone."""
    original_path = _stored_file_path(storage_root, storage_key)
    if original_path is None or not original_path.exists():
        return None

    quarantined_path = storage_root / f".{storage_key}.deleting"
    if quarantined_path.exists() or quarantined_path.is_symlink():
        raise ResumeDeletionError("Resume deletion could not be completed.")
    try:
        original_path.replace(quarantined_path)
        return quarantined_path
    except FileNotFoundError:
        return None
    except OSError:
        raise ResumeDeletionError(
            "Resume deletion could not be completed."
        ) from None


def _quarantine_paths_for_key(storage_root: Path, storage_key: str) -> list[Path]:
    """Return mapped tombstones for one validated storage key."""
    if _SAFE_STORAGE_KEY.fullmatch(storage_key) is None:
        raise ResumeStorageError("Resume storage is unavailable.")
    result = []
    try:
        for path in storage_root.iterdir():
            match = _QUARANTINE_NAME.fullmatch(path.name)
            if match is not None and match.group("storage_key") == storage_key:
                result.append(path)
    except OSError:
        raise ResumeStorageError("Resume storage is unavailable.") from None
    return result


def reconcile_quarantined_resume_files(
    session: Session,
    *,
    storage_dir: Path | None = None,
    storage_keys: set[str] | None = None,
) -> tuple[int, int]:
    """Restore tombstones for active resumes and remove tombstones with no row.

    The unique resume storage key is the durable link between a tombstone and
    its database record. Unmapped or unsafe files are left untouched.
    """
    from sqlalchemy import select

    storage_root = _storage_root(storage_dir)
    reconciled = 0
    pending = 0
    try:
        candidates = list(storage_root.iterdir())
    except OSError:
        raise ResumeDeletionError("Resume cleanup could not be completed.") from None

    for quarantined_path in candidates:
        match = _QUARANTINE_NAME.fullmatch(quarantined_path.name)
        if match is None:
            continue
        storage_key = match.group("storage_key")
        if storage_keys is not None and storage_key not in storage_keys:
            continue
        try:
            if (
                quarantined_path.is_symlink()
                or not quarantined_path.is_file()
                or quarantined_path.resolve(strict=False).parent != storage_root
            ):
                logger.error("Resume cleanup found an unsafe quarantine entry.")
                pending += 1
                continue
            active_resume_id = session.scalar(
                select(Resume.id)
                .where(Resume.storage_key == storage_key)
                .with_for_update()
            )
        except SQLAlchemyError:
            session.rollback()
            raise ResumeDeletionError("Resume cleanup could not be completed.") from None
        except (OSError, RuntimeError, ValueError):
            logger.error("Resume cleanup found an unsafe quarantine entry.")
            pending += 1
            continue

        if active_resume_id is not None:
            original_path = _stored_file_path(storage_root, storage_key)
            if original_path is None:
                session.rollback()
                pending += 1
                continue
            if original_path.exists() or original_path.is_symlink():
                try:
                    same_file = original_path.is_file() and os.path.samefile(
                        original_path, quarantined_path
                    )
                except OSError:
                    same_file = False
                if same_file:
                    completed = _remove_stored_file(quarantined_path)
                else:
                    logger.error("Resume cleanup found a storage-key collision.")
                    completed = False
            else:
                completed = _restore_quarantined_file(
                    quarantined_path, original_path
                )
        else:
            completed = _remove_stored_file(quarantined_path)

        if not completed:
            session.rollback()
            pending += 1
            continue
        try:
            session.commit()
            reconciled += 1
        except SQLAlchemyError:
            session.rollback()
            logger.error("Resume cleanup reconciliation could not be committed.")
            pending += 1

    return reconciled, pending


def run_resume_file_reconciliation() -> tuple[int, int]:
    """Run one durable quarantine reconciliation pass with a fresh session."""
    storage_root = _storage_root()
    try:
        has_candidates = any(
            _QUARANTINE_NAME.fullmatch(path.name) is not None
            for path in storage_root.iterdir()
        )
    except OSError:
        logger.error("Resume cleanup reconciliation could not inspect storage.")
        return 0, 1
    if not has_candidates:
        return 0, 0

    from smarthire_backend.db.session import get_session_factory

    session = get_session_factory()()
    try:
        return reconcile_quarantined_resume_files(session, storage_dir=storage_root)
    finally:
        session.close()


def quarantine_account_resume_files(
    session: Session,
    *,
    user_id: int,
    storage_dir: Path | None = None,
) -> list[Path]:
    """Quarantine every mapped file for a user's locked resume rows."""
    statement = (
        select(Resume)
        .where(Resume.user_id == user_id)
        .with_for_update()
    )
    try:
        resumes = list(session.scalars(statement).all())
    except SQLAlchemyError:
        raise ResumeDeletionError("Account deletion could not be completed.") from None

    storage_root = _storage_root(storage_dir)
    quarantined_paths: list[Path] = []
    try:
        for resume in resumes:
            if resume.storage_key is None:
                continue
            original_path = _stored_file_path(storage_root, resume.storage_key)
            existing_tombstones = _quarantine_paths_for_key(
                storage_root, resume.storage_key
            )
            if original_path is not None and original_path.exists():
                for tombstone in existing_tombstones:
                    if tombstone.is_symlink() or not tombstone.is_file():
                        raise ResumeStorageError("Resume storage is unavailable.")
                    if not os.path.samefile(original_path, tombstone):
                        raise ResumeStorageError("Resume storage is unavailable.")
                quarantined_paths.extend(existing_tombstones)
                new_tombstone = _quarantine_resume_file(
                    storage_root, resume.storage_key
                )
                if new_tombstone is not None:
                    quarantined_paths.append(new_tombstone)
            else:
                quarantined_paths.extend(existing_tombstones)
    except (OSError, ResumeStorageError, ResumeDeletionError):
        if not restore_quarantined_resume_files(storage_root, quarantined_paths):
            logger.error("Account file quarantine rollback needs reconciliation.")
        raise ResumeDeletionError("Account deletion could not be completed.") from None
    return quarantined_paths


def restore_quarantined_resume_files(
    storage_root: Path,
    quarantined_paths: list[Path],
) -> bool:
    """Restore staged files after a database deletion failed or rolled back."""
    restored = True
    for quarantined_path in reversed(quarantined_paths):
        match = _QUARANTINE_NAME.fullmatch(quarantined_path.name)
        if match is None:
            restored = False
            continue
        original_path = _stored_file_path(storage_root, match.group("storage_key"))
        if original_path is None or not _restore_quarantined_file(
            quarantined_path, original_path
        ):
            restored = False
    return restored


def finalize_quarantined_resume_files(quarantined_paths: list[Path]) -> bool:
    """Remove committed tombstones; return False while any remain pending."""
    removed = True
    for path in quarantined_paths:
        if not _remove_stored_file(path):
            removed = False
    return removed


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
    quarantined_path: Path | None = None
    original_path = _stored_file_path(storage_root, resume.storage_key)
    existing_tombstones = (
        _quarantine_paths_for_key(storage_root, resume.storage_key)
        if resume.storage_key is not None
        else []
    )
    if len(existing_tombstones) > 1:
        raise ResumeDeletionError("Resume deletion could not be completed.")
    if existing_tombstones:
        quarantined_path = existing_tombstones[0]
        if quarantined_path.is_symlink() or not quarantined_path.is_file():
            raise ResumeDeletionError("Resume deletion could not be completed.")
        if original_path is not None and original_path.exists():
            try:
                same_file = os.path.samefile(original_path, quarantined_path)
            except OSError:
                same_file = False
            if not same_file or not _remove_stored_file(quarantined_path):
                raise ResumeDeletionError("Resume deletion could not be completed.")
            quarantined_path = None
    if quarantined_path is None and original_path is not None and original_path.exists():
        quarantined_path = _quarantine_resume_file(storage_root, resume.storage_key)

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
