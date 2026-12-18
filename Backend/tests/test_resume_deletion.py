from datetime import datetime, timezone
import secrets
from pathlib import Path
from unittest.mock import MagicMock
import uuid

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pytest
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from smarthire_backend.core import security
from smarthire_backend.core.config import Settings
from smarthire_backend.core.security import create_access_token
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.models.entities import Resume, User
from smarthire_backend.services import resume_upload

_TEST_SECRET = secrets.token_urlsafe(48)
_USER_ID = 73


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        cors_origins=["http://localhost:5173"],
        jwt_secret_key=SecretStr(_TEST_SECRET),
    )


def _auth_header() -> dict[str, str]:
    token = create_access_token(str(_USER_ID), settings=_settings())
    return {"Authorization": f"Bearer {token}"}


def _resume(*, owner_id: int = _USER_ID, storage_key: str | None = None) -> Resume:
    timestamp = datetime(2026, 3, 1, tzinfo=timezone.utc)
    return Resume(
        id=301,
        user_id=owner_id,
        filename="candidate-resume.pdf",
        media_type="application/pdf",
        file_size_bytes=2048,
        storage_key=storage_key or f"{uuid.uuid4().hex}.pdf",
        extracted_text="private resume text",
        created_at=timestamp,
        updated_at=timestamp,
    )


@pytest.fixture
def session_mock() -> MagicMock:
    return MagicMock(spec=Session)


@pytest.fixture
def storage_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    backend_root = tmp_path / "backend"
    directory = backend_root / "private_storage" / "resumes"
    monkeypatch.setattr(resume_upload, "BACKEND_ROOT", backend_root)
    monkeypatch.setattr(resume_upload, "RESUME_STORAGE_DIR", directory)
    directory.mkdir(parents=True)
    return directory


@pytest.fixture
def client(
    session_mock: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> TestClient:
    settings = _settings()
    user = User(id=_USER_ID, email="person@example.com", password_hash="test-only-hash")
    session_mock.get.return_value = user
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    application = create_app(settings)
    application.dependency_overrides[get_db] = lambda: session_mock
    return TestClient(application, raise_server_exceptions=False)


def _sql_statement(session_mock: MagicMock):
    return session_mock.scalar.call_args.args[0]


def test_unauthenticated_delete_returns_401(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    response = client.delete("/api/resumes/301")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    session_mock.scalar.assert_not_called()
    session_mock.delete.assert_not_called()


def test_owner_deletes_resume_file_and_database_row(
    client: TestClient,
    session_mock: MagicMock,
    storage_dir: Path,
) -> None:
    resume = _resume()
    stored_file = storage_dir / resume.storage_key
    stored_file.write_bytes(b"private file fixture")
    session_mock.scalar.return_value = resume

    response = client.delete("/api/resumes/301", headers=_auth_header())

    assert response.status_code == 204
    assert response.content == b""
    assert not stored_file.exists()
    assert list(storage_dir.iterdir()) == []
    session_mock.delete.assert_called_once_with(resume)
    session_mock.flush.assert_called_once()
    session_mock.commit.assert_called_once()
    compiled = _sql_statement(session_mock).compile(dialect=mysql.dialect())
    assert "resumes.id =" in str(compiled)
    assert "resumes.user_id =" in str(compiled)
    assert _USER_ID in compiled.params.values()
    assert 301 in compiled.params.values()


def test_foreign_owned_and_nonexistent_resumes_both_return_404(
    client: TestClient,
    session_mock: MagicMock,
    storage_dir: Path,
) -> None:
    foreign_file = storage_dir / f"{uuid.uuid4().hex}.pdf"
    foreign_file.write_bytes(b"another user's private file")
    session_mock.scalar.return_value = None

    response = client.delete("/api/resumes/301", headers=_auth_header())

    assert response.status_code == 404
    assert response.json() == {"detail": "Resume not found."}
    assert foreign_file.exists()
    session_mock.delete.assert_not_called()
    compiled = _sql_statement(session_mock).compile(dialect=mysql.dialect())
    assert "resumes.user_id =" in str(compiled)
    assert _USER_ID in compiled.params.values()


def test_missing_stored_file_does_not_prevent_record_deletion(
    client: TestClient,
    session_mock: MagicMock,
    storage_dir: Path,
) -> None:
    resume = _resume()
    session_mock.scalar.return_value = resume

    response = client.delete("/api/resumes/301", headers=_auth_header())

    assert response.status_code == 204
    assert session_mock.delete.call_args.args[0] is resume
    assert list(storage_dir.iterdir()) == []


def test_database_failure_rolls_back_and_restores_quarantined_file(
    client: TestClient,
    session_mock: MagicMock,
    storage_dir: Path,
) -> None:
    resume = _resume()
    stored_file = storage_dir / resume.storage_key
    stored_file.write_bytes(b"private file fixture")
    session_mock.scalar.return_value = resume
    session_mock.commit.side_effect = OperationalError(
        "DELETE resumes", {}, Exception("database diagnostic")
    )

    response = client.delete("/api/resumes/301", headers=_auth_header())

    assert response.status_code == 500
    assert response.json() == {"detail": "Resume deletion could not be completed."}
    assert "database diagnostic" not in response.text
    assert stored_file.exists()
    assert list(storage_dir.iterdir()) == [stored_file]
    session_mock.rollback.assert_called_once()


def test_final_file_unlink_failure_returns_error_without_leaking_path(
    client: TestClient,
    session_mock: MagicMock,
    storage_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resume = _resume()
    stored_file = storage_dir / resume.storage_key
    stored_file.write_bytes(b"private file fixture")
    session_mock.scalar.return_value = resume
    original_unlink = Path.unlink
    attempts = 0

    def fail_quarantine_unlink(path: Path, *args: object, **kwargs: object) -> None:
        nonlocal attempts
        if path.suffix == ".deleting":
            attempts += 1
            raise OSError("private filesystem detail")
        original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_quarantine_unlink)
    response = client.delete("/api/resumes/301", headers=_auth_header())

    assert response.status_code == 500
    assert response.json() == {"detail": "Resume deletion could not be completed."}
    assert "private filesystem detail" not in response.text
    assert attempts == 3
    session_mock.commit.assert_called_once()
    quarantined = list(storage_dir.glob(".*.deleting"))
    assert len(quarantined) == 1

    monkeypatch.undo()
    original_unlink(quarantined[0], missing_ok=True)


@pytest.mark.parametrize("resume_id", ["0", "-1", "not-an-integer"])
def test_invalid_resume_ids_return_422(
    client: TestClient,
    session_mock: MagicMock,
    resume_id: str,
) -> None:
    response = client.delete(f"/api/resumes/{resume_id}", headers=_auth_header())

    assert response.status_code == 422
    session_mock.scalar.assert_not_called()


def test_unsafe_storage_key_is_rejected_without_deleting_record_or_outside_file(
    client: TestClient,
    session_mock: MagicMock,
    storage_dir: Path,
    tmp_path: Path,
) -> None:
    outside_file = tmp_path / "outside.pdf"
    outside_file.write_bytes(b"must remain untouched")
    resume = _resume(storage_key="..\\outside.pdf")
    session_mock.scalar.return_value = resume

    response = client.delete("/api/resumes/301", headers=_auth_header())

    assert response.status_code == 500
    assert response.json() == {"detail": "Resume deletion could not be completed."}
    assert outside_file.exists()
    session_mock.delete.assert_not_called()


def test_symlinked_storage_file_is_rejected(
    client: TestClient,
    session_mock: MagicMock,
    storage_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resume = _resume()
    session_mock.scalar.return_value = resume
    original_is_symlink = Path.is_symlink
    target = storage_dir / resume.storage_key

    def report_storage_link(path: Path) -> bool:
        if path == target:
            return True
        return original_is_symlink(path)

    monkeypatch.setattr(Path, "is_symlink", report_storage_link)
    response = client.delete("/api/resumes/301", headers=_auth_header())

    assert response.status_code == 500
    assert response.json() == {"detail": "Resume deletion could not be completed."}
    session_mock.delete.assert_not_called()
