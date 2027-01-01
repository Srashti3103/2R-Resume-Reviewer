from __future__ import annotations

import os
from pathlib import Path
import time

import pytest

from smarthire_backend.services import resume_upload


@pytest.fixture
def storage_root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    backend_root = tmp_path / "backend"
    storage_dir = backend_root / "private_storage" / "resumes"
    monkeypatch.setattr(resume_upload, "BACKEND_ROOT", backend_root)
    storage_dir.mkdir(parents=True)
    return storage_dir


def _create_abandoned_stage(storage_root: Path, suffix: str = "abc123__") -> Path:
    stage_path = storage_root / f".resume-stage-{suffix}"
    stage_path.write_bytes(b"staged resume data")
    lease_path, lease_handle = resume_upload._create_staging_lease(storage_root, suffix)
    resume_upload._release_staging_lease(lease_handle)
    assert lease_path.is_file()
    return stage_path


def _age_file(path: Path, *, age_seconds: int, now: float) -> None:
    old_time = now - age_seconds
    os.utime(path, (old_time, old_time))


def test_cleanup_removes_old_abandoned_staging_file_and_lease(storage_root: Path) -> None:
    now = time.time()
    stage_path = _create_abandoned_stage(storage_root)
    lease_path = storage_root / ".resume-stage-lock-abc123__"
    _age_file(stage_path, age_seconds=resume_upload.DEFAULT_STALE_STAGING_AGE_SECONDS + 1, now=now)

    result = resume_upload.cleanup_stale_resume_staging_files(
        storage_dir=storage_root,
        stale_after_seconds=resume_upload.DEFAULT_STALE_STAGING_AGE_SECONDS,
        now=now,
    )

    assert result == (1, 0, 0)
    assert not stage_path.exists()
    assert not lease_path.exists()


def test_cleanup_preserves_recent_staging_file(storage_root: Path) -> None:
    now = time.time()
    stage_path = _create_abandoned_stage(storage_root)

    result = resume_upload.cleanup_stale_resume_staging_files(
        storage_dir=storage_root, stale_after_seconds=3600, now=now
    )

    assert result == (0, 1, 0)
    assert stage_path.exists()


def test_cleanup_preserves_unleased_old_file_as_ambiguous(storage_root: Path) -> None:
    now = time.time()
    stage_path = storage_root / ".resume-stage-abc123__"
    stage_path.write_bytes(b"possibly active legacy upload")
    _age_file(stage_path, age_seconds=7200, now=now)

    result = resume_upload.cleanup_stale_resume_staging_files(
        storage_dir=storage_root, stale_after_seconds=3600, now=now
    )

    assert result == (0, 1, 0)
    assert stage_path.exists()


def test_cleanup_preserves_final_resume_and_quarantine_files(storage_root: Path) -> None:
    now = time.time()
    # Keep the stored-file and quarantine names representative of production.
    final_resume = storage_root / ("a" * 32 + ".pdf")
    quarantine = storage_root / ("b" * 32 + ".docx.deleting")
    final_resume.write_bytes(b"final resume")
    quarantine.write_bytes(b"quarantined resume")
    stage_path = _create_abandoned_stage(storage_root)
    _age_file(stage_path, age_seconds=7200, now=now)

    result = resume_upload.cleanup_stale_resume_staging_files(
        storage_dir=storage_root, stale_after_seconds=3600, now=now
    )

    assert result == (1, 0, 0)
    assert final_resume.exists()
    assert quarantine.exists()


def test_cleanup_does_not_follow_or_remove_staging_symlink(
    storage_root: Path, tmp_path: Path
) -> None:
    now = time.time()
    outside = tmp_path / "outside-resume-data"
    outside.write_bytes(b"outside data")
    stage_path = storage_root / ".resume-stage-abc123__"
    try:
        stage_path.symlink_to(outside)
    except OSError:
        pytest.skip("File symlinks are unavailable in this environment.")
    lease_path, lease_handle = resume_upload._create_staging_lease(storage_root, "abc123__")
    resume_upload._release_staging_lease(lease_handle)
    _age_file(stage_path, age_seconds=7200, now=now)

    result = resume_upload.cleanup_stale_resume_staging_files(
        storage_dir=storage_root, stale_after_seconds=3600, now=now
    )

    assert result == (0, 1, 0)
    assert stage_path.is_symlink()
    assert outside.read_bytes() == b"outside data"
    assert lease_path.exists()


def test_cleanup_scans_only_the_private_storage_directory(
    storage_root: Path, tmp_path: Path
) -> None:
    now = time.time()
    outside = tmp_path / ".resume-stage-abc123__"
    outside.write_bytes(b"outside staging-looking file")
    _age_file(outside, age_seconds=7200, now=now)

    result = resume_upload.cleanup_stale_resume_staging_files(
        storage_dir=storage_root, stale_after_seconds=3600, now=now
    )

    assert result == (0, 0, 0)
    assert outside.exists()


def test_cleanup_preserves_active_upload_with_held_lease(storage_root: Path) -> None:
    now = time.time()
    stage_path = storage_root / ".resume-stage-abc123__"
    stage_path.write_bytes(b"active staged upload")
    lease_path, lease_handle = resume_upload._create_staging_lease(storage_root, "abc123__")
    _age_file(stage_path, age_seconds=7200, now=now)
    try:
        result = resume_upload.cleanup_stale_resume_staging_files(
            storage_dir=storage_root, stale_after_seconds=3600, now=now
        )
        assert result == (0, 1, 0)
        assert stage_path.exists()
    finally:
        resume_upload._release_staging_lease(lease_handle)

    result = resume_upload.cleanup_stale_resume_staging_files(
        storage_dir=storage_root, stale_after_seconds=3600, now=now
    )
    assert result == (1, 0, 0)
    assert not stage_path.exists()
    assert not lease_path.exists()


def test_cleanup_reports_unlink_failure_without_removing_lease(
    storage_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = time.time()
    stage_path = _create_abandoned_stage(storage_root)
    lease_path = storage_root / ".resume-stage-lock-abc123__"
    _age_file(stage_path, age_seconds=7200, now=now)
    original_unlink = Path.unlink

    def fail_stage_unlink(path: Path, *args: object, **kwargs: object) -> None:
        if path == stage_path:
            raise PermissionError("simulated filesystem failure")
        original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_stage_unlink)
    result = resume_upload.cleanup_stale_resume_staging_files(
        storage_dir=storage_root, stale_after_seconds=3600, now=now
    )

    assert result == (0, 0, 1)
    assert stage_path.exists()
    assert lease_path.exists()


def test_cleanup_rejects_storage_outside_backend_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    backend_root = tmp_path / "backend"
    outside = tmp_path / "outside-storage"
    outside.mkdir()
    stage_path = outside / ".resume-stage-abc123__"
    stage_path.write_bytes(b"must remain untouched")
    monkeypatch.setattr(resume_upload, "BACKEND_ROOT", backend_root)

    result = resume_upload.cleanup_stale_resume_staging_files(
        storage_dir=outside, stale_after_seconds=3600
    )

    assert result == (0, 0, 1)
    assert stage_path.exists()
