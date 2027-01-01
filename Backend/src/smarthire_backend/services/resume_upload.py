"""Private resume storage, validation, and text extraction."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import os
from pathlib import Path
import re
import stat
import tempfile
import time
from typing import BinaryIO
import uuid
import zipfile

from docx import Document
from fastapi import UploadFile
from pypdf import PdfReader
from sqlalchemy.orm import Session

from smarthire_backend.models.entities import Resume, User
from smarthire_backend.services.skill_extraction import replace_resume_skills

MAX_RESUME_SIZE_BYTES = 10 * 1024 * 1024
CHUNK_SIZE_BYTES = 64 * 1024
# Allow 64 KiB for the multipart boundary and part headers around the file.
MAX_MULTIPART_OVERHEAD_BYTES = 64 * 1024
MAX_RESUME_REQUEST_BODY_BYTES = MAX_RESUME_SIZE_BYTES + MAX_MULTIPART_OVERHEAD_BYTES
MAX_DOCX_ENTRIES = 1_000
MAX_DOCX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
MAX_DOCX_ENTRY_BYTES = 20 * 1024 * 1024
MAX_DOCX_COMPRESSION_RATIO = 100
MAX_DOCUMENT_PAGES = 500
MAX_EXTRACTED_TEXT_CHARACTERS = 2_000_000
DEFAULT_STALE_STAGING_AGE_SECONDS = 24 * 60 * 60
BACKEND_ROOT = Path(__file__).resolve().parents[3]
RESUME_STORAGE_DIR = BACKEND_ROOT / "private_storage" / "resumes"
logger = logging.getLogger(__name__)
_STAGING_FILE_NAME = re.compile(r"\.resume-stage-(?P<suffix>[a-z0-9_]{8})\Z")
_STAGING_LEASE_PREFIX = ".resume-stage-lock-"

_SUPPORTED_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class ResumeValidationError(ValueError):
    """Raised when an uploaded file is unsupported or invalid."""


class ResumeTooLargeError(ResumeValidationError):
    """Raised when an upload exceeds the configured request limit."""


class ResumeStorageError(RuntimeError):
    """Raised when private storage cannot safely persist a document."""


class ResumePersistenceError(RuntimeError):
    """Raised when resume metadata cannot be persisted."""


@dataclass(frozen=True)
class StagedResume:
    """Validated resume data backed by a private staging file."""

    filename: str
    media_type: str
    file_size_bytes: int
    extracted_text: str
    staging_path: Path
    storage_root: Path
    lease_path: Path
    lease_handle: BinaryIO


def sanitize_original_filename(filename: str | None) -> str:
    """Keep a safe display basename; never use it as a storage path."""
    basename = (filename or "").replace("\\", "/").rsplit("/", maxsplit=1)[-1]
    basename = "".join(char for char in basename if char.isprintable() and char not in "\x00")
    if not basename or len(basename) > 255:
        raise ResumeValidationError("Choose a valid PDF or DOCX file.")
    return basename


def _storage_root(storage_dir: Path | None = None) -> Path:
    """Create private storage only when its resolved path stays under Backend."""
    requested_dir = storage_dir or RESUME_STORAGE_DIR
    try:
        backend_root = BACKEND_ROOT.resolve()
        resolved_dir = requested_dir.resolve()
        resolved_dir.relative_to(backend_root)
        resolved_dir.mkdir(parents=True, exist_ok=True)
        resolved_dir = resolved_dir.resolve()
        resolved_dir.relative_to(backend_root)
    except (OSError, RuntimeError, ValueError):
        raise ResumeStorageError("Resume storage is unavailable.") from None
    if resolved_dir == backend_root:
        raise ResumeStorageError("Resume storage is unavailable.")
    return resolved_dir


def _validate_docx_archive(source: BinaryIO) -> None:
    """Inspect ZIP metadata before python-docx decompresses document parts."""
    try:
        source.seek(0)
        with zipfile.ZipFile(source) as archive:
            entries = archive.infolist()
            if len(entries) == 0 or len(entries) > MAX_DOCX_ENTRIES:
                raise ResumeValidationError("The DOCX document is malformed or unsupported.")
            names = [entry.filename for entry in entries]
            if len(names) != len(set(names)):
                raise ResumeValidationError("The DOCX document is malformed or unsupported.")
            if not {"[Content_Types].xml", "word/document.xml"}.issubset(names):
                raise ResumeValidationError("The DOCX document is malformed or unsupported.")

            total_uncompressed = 0
            for entry in entries:
                if entry.file_size > MAX_DOCX_ENTRY_BYTES:
                    raise ResumeValidationError("The DOCX document is too large to process safely.")
                total_uncompressed += entry.file_size
                if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                    raise ResumeValidationError("The DOCX document is too large to process safely.")
                if entry.file_size and (
                    entry.compress_size == 0
                    or entry.file_size / entry.compress_size > MAX_DOCX_COMPRESSION_RATIO
                ):
                    raise ResumeValidationError("The DOCX document is too large to process safely.")
    except ResumeValidationError:
        raise
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError):
        raise ResumeValidationError("The DOCX document is malformed or unsupported.") from None


def _extract_pdf_text(source: BinaryIO) -> str:
    source.seek(0)
    if b"%PDF-" not in source.read(1024):
        raise ResumeValidationError("The PDF document is malformed or unsupported.")
    try:
        source.seek(0)
        reader = PdfReader(source, strict=True)
        if reader.is_encrypted:
            raise ResumeValidationError("Password-protected PDFs are not supported.")
        if len(reader.pages) > MAX_DOCUMENT_PAGES:
            raise ResumeValidationError("The PDF has too many pages to process safely.")
        chunks: list[str] = []
        character_count = 0
        for page in reader.pages:
            page_text = page.extract_text() or ""
            character_count += len(page_text)
            if character_count > MAX_EXTRACTED_TEXT_CHARACTERS:
                raise ResumeValidationError("The extracted document text is too large.")
            chunks.append(page_text)
        return "\n".join(chunks).strip()
    except ResumeValidationError:
        raise
    except Exception:
        raise ResumeValidationError("The PDF document is malformed or unsupported.") from None


def _extract_docx_text(source: BinaryIO) -> str:
    source.seek(0)
    if not source.read(4).startswith(b"PK\x03\x04"):
        raise ResumeValidationError("The DOCX document is malformed or unsupported.")
    _validate_docx_archive(source)
    try:
        source.seek(0)
        document = Document(source)
        text_parts = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                text_parts.append("\t".join(cell.text for cell in row.cells))
        text = "\n".join(text_parts).strip()
        if len(text) > MAX_EXTRACTED_TEXT_CHARACTERS:
            raise ResumeValidationError("The extracted document text is too large.")
        return text
    except ResumeValidationError:
        raise
    except Exception:
        raise ResumeValidationError("The DOCX document is malformed or unsupported.") from None


def _validated_media_type(filename: str, media_type: str | None) -> str:
    extension = Path(filename).suffix.lower()
    expected_media_type = _SUPPORTED_TYPES.get(extension)
    if expected_media_type is None or (media_type or "").split(";", 1)[0].strip().lower() != expected_media_type:
        raise ResumeValidationError("Only valid PDF and DOCX resumes are supported.")
    return expected_media_type


def validate_and_extract(filename: str, media_type: str | None, source: BinaryIO) -> tuple[str, str]:
    """Validate extension, MIME type, signature, document structure, and text."""
    expected_media_type = _validated_media_type(filename, media_type)
    extension = Path(filename).suffix.lower()
    if extension == ".pdf":
        extracted_text = _extract_pdf_text(source)
    else:
        extracted_text = _extract_docx_text(source)
    if not extracted_text:
        raise ResumeValidationError("The document contains no extractable text.")
    return expected_media_type, extracted_text


def _remove_stored_file(path: Path | None, *, attempts: int = 3) -> bool:
    """Retry idempotent cleanup and report failures without exposing paths."""
    if path is None:
        return True
    for attempt in range(attempts):
        try:
            path.unlink(missing_ok=True)
            return True
        except OSError:
            if attempt + 1 < attempts:
                continue
    logger.error("Private resume file cleanup failed after retries.")
    return False


def _try_lock_staging_lease(handle: BinaryIO) -> bool:
    """Acquire a nonblocking cross-process lock for a staging lease file."""
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _create_staging_lease(storage_root: Path, suffix: str) -> tuple[Path, BinaryIO]:
    """Create and lock a marker that remains held for an active upload."""
    lease_path = storage_root / f"{_STAGING_LEASE_PREFIX}{suffix}"
    flags = os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_BINARY", 0)
    descriptor = os.open(lease_path, flags, 0o600)
    handle = os.fdopen(descriptor, "r+b", buffering=0)
    try:
        handle.write(b"\0")
        handle.flush()
        if not _try_lock_staging_lease(handle):
            raise ResumeStorageError("Resume storage is unavailable.")
        return lease_path, handle
    except Exception:
        handle.close()
        _remove_stored_file(lease_path)
        raise


def _release_staging_lease(handle: BinaryIO) -> None:
    """Release a staging lease without exposing filesystem details."""
    try:
        if not handle.closed:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        logger.error("Resume staging lease release failed.")
    finally:
        try:
            handle.close()
        except OSError:
            logger.error("Resume staging lease close failed.")


def _cleanup_staged_resume(staged: StagedResume) -> bool:
    """Remove a completed staging file and its lease marker safely."""
    staging_removed = _remove_stored_file(staged.staging_path)
    _release_staging_lease(staged.lease_handle)
    if staging_removed:
        return _remove_stored_file(staged.lease_path)
    return False


def _open_staging_lease(storage_root: Path, suffix: str) -> tuple[Path, BinaryIO] | None:
    """Open a lease without following symlinks and try to lock it."""
    lease_path = storage_root / f"{_STAGING_LEASE_PREFIX}{suffix}"
    flags = os.O_RDWR | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(lease_path, flags)
    except FileNotFoundError:
        return None
    except OSError:
        return None

    try:
        handle = os.fdopen(descriptor, "r+b", buffering=0)
    except OSError:
        os.close(descriptor)
        return None

    try:
        path_stat = lease_path.lstat()
        descriptor_stat = os.fstat(handle.fileno())
        if (
            not stat.S_ISREG(path_stat.st_mode)
            or not stat.S_ISREG(descriptor_stat.st_mode)
            or not os.path.samestat(path_stat, descriptor_stat)
            or not _try_lock_staging_lease(handle)
        ):
            handle.close()
            return None
        return lease_path, handle
    except OSError:
        handle.close()
        return None


def cleanup_stale_resume_staging_files(
    *,
    storage_dir: Path | None = None,
    stale_after_seconds: int = DEFAULT_STALE_STAGING_AGE_SECONDS,
    now: float | None = None,
) -> tuple[int, int, int]:
    """Remove only old, unlocked staging files with a matching active-upload lease.

    Returns ``(removed, preserved, errors)``. Files without a lease are
    ambiguous (for example, created by an older running app version) and are
    deliberately left untouched.
    """
    if stale_after_seconds < 1:
        raise ValueError("A positive staging-file age threshold is required")

    try:
        storage_root = _storage_root(storage_dir)
        candidates = list(storage_root.iterdir())
    except (OSError, ResumeStorageError):
        logger.error("Resume staging cleanup could not inspect private storage.")
        return 0, 0, 1

    current_time = time.time() if now is None else now
    removed = 0
    preserved = 0
    errors = 0

    for staging_path in candidates:
        match = _STAGING_FILE_NAME.fullmatch(staging_path.name)
        if match is None:
            continue
        try:
            original_stat = staging_path.lstat()
            if not stat.S_ISREG(original_stat.st_mode):
                preserved += 1
                continue
            if current_time - original_stat.st_mtime < stale_after_seconds:
                preserved += 1
                continue
        except OSError:
            errors += 1
            continue

        lease = _open_staging_lease(storage_root, match.group("suffix"))
        if lease is None:
            preserved += 1
            continue

        lease_path, lease_handle = lease
        staging_removed = False
        try:
            current_stat = staging_path.lstat()
            if (
                not stat.S_ISREG(current_stat.st_mode)
                or not os.path.samestat(original_stat, current_stat)
                or current_time - current_stat.st_mtime < stale_after_seconds
            ):
                preserved += 1
                continue
            staging_path.unlink()
            staging_removed = True
            removed += 1
        except FileNotFoundError:
            preserved += 1
        except OSError:
            errors += 1
        finally:
            _release_staging_lease(lease_handle)

        if staging_removed and not _remove_stored_file(lease_path):
            errors += 1

    if errors:
        logger.error("Resume staging cleanup encountered filesystem errors.")
    return removed, preserved, errors


def _stage_upload(upload: UploadFile, *, storage_dir: Path | None = None) -> StagedResume:
    """Copy to private staging in bounded chunks, then extract from that file."""
    filename = sanitize_original_filename(upload.filename)
    media_type = _validated_media_type(filename, upload.content_type)
    storage_root = _storage_root(storage_dir)
    staging_path: Path | None = None
    lease_path: Path | None = None
    lease_handle: BinaryIO | None = None
    try:
        descriptor, temporary_name = tempfile.mkstemp(prefix=".resume-stage-", dir=storage_root)
        staging_path = Path(temporary_name)
        staging_match = _STAGING_FILE_NAME.fullmatch(staging_path.name)
        if staging_match is None:
            os.close(descriptor)
            raise ResumeStorageError("Resume storage is unavailable.")
        lease_path, lease_handle = _create_staging_lease(
            storage_root, staging_match.group("suffix")
        )
        file_size = 0
        with os.fdopen(descriptor, "wb") as staged_file:
            while True:
                try:
                    chunk = upload.file.read(CHUNK_SIZE_BYTES)
                except OSError:
                    raise ResumeStorageError("Resume upload could not be read.") from None
                if not chunk:
                    break
                if file_size + len(chunk) > MAX_RESUME_SIZE_BYTES:
                    raise ResumeTooLargeError("The resume exceeds the 10 MB upload limit.")
                staged_file.write(chunk)
                file_size += len(chunk)
            if file_size == 0:
                raise ResumeValidationError("The uploaded file is empty or unreadable.")
            staged_file.flush()
            os.fsync(staged_file.fileno())

        with staging_path.open("rb") as source:
            validated_media_type, extracted_text = validate_and_extract(
                filename, media_type, source
            )
        return StagedResume(
            filename=filename,
            media_type=validated_media_type,
            file_size_bytes=file_size,
            extracted_text=extracted_text,
            staging_path=staging_path,
            storage_root=storage_root,
            lease_path=lease_path,
            lease_handle=lease_handle,
        )
    except (ResumeValidationError, ResumeStorageError):
        _remove_stored_file(staging_path)
        if lease_handle is not None:
            _release_staging_lease(lease_handle)
        if lease_path is not None:
            _remove_stored_file(lease_path)
        raise
    except Exception:
        _remove_stored_file(staging_path)
        if lease_handle is not None:
            _release_staging_lease(lease_handle)
        if lease_path is not None:
            _remove_stored_file(lease_path)
        raise ResumeStorageError("Resume storage is unavailable.") from None


def persist_resume(
    session: Session,
    user: User,
    staged: StagedResume,
) -> Resume:
    """Atomically promote the staged file and persist its metadata."""
    extension = Path(staged.filename).suffix.lower()
    storage_key = f"{uuid.uuid4().hex}{extension}"
    destination = (staged.storage_root / storage_key).resolve()
    if destination.parent != staged.storage_root:
        _remove_stored_file(staged.staging_path)
        raise ResumeStorageError("Resume storage is unavailable.")
    try:
        os.replace(staged.staging_path, destination)
    except OSError:
        _remove_stored_file(staged.staging_path)
        raise ResumeStorageError("Resume storage is unavailable.") from None

    try:
        resume = Resume(
            user_id=user.id,
            filename=staged.filename,
            media_type=staged.media_type,
            file_size_bytes=staged.file_size_bytes,
            storage_key=storage_key,
            extracted_text=staged.extracted_text,
        )
        session.add(resume)
        session.flush()
        replace_resume_skills(session, resume_id=resume.id, text=resume.extracted_text)
        session.refresh(resume)
        session.commit()
        return resume
    except Exception:
        try:
            session.rollback()
        except Exception:
            pass
        _remove_stored_file(destination)
        raise ResumePersistenceError("Resume could not be saved.") from None


def upload_resume(
    session: Session,
    user: User,
    upload: UploadFile,
    *,
    storage_dir: Path | None = None,
) -> Resume:
    """Validate, extract, privately store, and persist an uploaded resume."""
    staged = _stage_upload(upload, storage_dir=storage_dir)
    try:
        return persist_resume(session, user, staged)
    finally:
        _cleanup_staged_resume(staged)
