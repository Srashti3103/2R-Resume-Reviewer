from datetime import datetime, timezone
import secrets
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pytest
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Session

from smarthire_backend.core import security
from smarthire_backend.core.config import Settings
from smarthire_backend.core.security import create_access_token
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.models.entities import Resume, User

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


def _resume(*, resume_id: int = 301, owner_id: int = _USER_ID) -> Resume:
    timestamp = datetime(2026, 3, 1, tzinfo=timezone.utc)
    return Resume(
        id=resume_id,
        user_id=owner_id,
        filename="candidate-resume.pdf",
        media_type="application/pdf",
        file_size_bytes=2048,
        storage_key="private-storage-key.pdf",
        extracted_text="private resume text",
        created_at=timestamp,
        updated_at=timestamp,
    )


def _statement(session_mock: MagicMock):
    return session_mock.scalar.call_args.args[0]


def test_missing_authentication_returns_401(client: TestClient, session_mock: MagicMock) -> None:
    response = client.get("/api/resumes/301")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    session_mock.scalar.assert_not_called()


def test_owner_can_retrieve_safe_resume_metadata(
    client: TestClient,
    session_mock: MagicMock,
    test_user: User,
) -> None:
    session_mock.scalar.return_value = _resume()

    response = client.get("/api/resumes/301", headers=_auth_header())

    assert response.status_code == 200
    assert response.json() == {
        "id": 301,
        "original_filename": "candidate-resume.pdf",
        "media_type": "application/pdf",
        "file_size_bytes": 2048,
        "created_at": "2026-03-01T00:00:00Z",
    }
    assert "storage_key" not in response.text
    assert "extracted_text" not in response.text
    assert "private resume text" not in response.text

    statement = _statement(session_mock)
    compiled = statement.compile(dialect=mysql.dialect())
    sql = str(compiled)
    assert "resumes.id =" in sql
    assert "resumes.user_id =" in sql
    assert _USER_ID in compiled.params.values()
    assert 301 in compiled.params.values()
    session_mock.get.assert_called_once_with(User, test_user.id)


def _assert_not_found_with_owner_scoped_query(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    # The owner-scoped query returns no row for both cases. The test also checks
    # that user ownership is part of the SQL statement itself.
    session_mock.scalar.return_value = None

    response = client.get("/api/resumes/301", headers=_auth_header())

    assert response.status_code == 404
    assert response.json() == {"detail": "Resume not found."}
    compiled = _statement(session_mock).compile(dialect=mysql.dialect())
    assert "resumes.user_id =" in str(compiled)
    assert _USER_ID in compiled.params.values()


def test_nonexistent_resume_returns_404(client: TestClient, session_mock: MagicMock) -> None:
    _assert_not_found_with_owner_scoped_query(client, session_mock)


def test_foreign_owned_resume_returns_404(client: TestClient, session_mock: MagicMock) -> None:
    _assert_not_found_with_owner_scoped_query(client, session_mock)


@pytest.mark.parametrize("resume_id", ["0", "-1", "not-an-integer"])
def test_invalid_resume_ids_are_rejected(
    client: TestClient,
    session_mock: MagicMock,
    resume_id: str,
) -> None:
    response = client.get(f"/api/resumes/{resume_id}", headers=_auth_header())

    assert response.status_code == 422
    session_mock.scalar.assert_not_called()


@pytest.fixture
def session_mock() -> MagicMock:
    return MagicMock(spec=Session)


@pytest.fixture
def test_user(session_mock: MagicMock) -> User:
    user = User(id=_USER_ID, email="person@example.com", password_hash="test-only-hash")
    session_mock.get.return_value = user
    return user


@pytest.fixture
def client(
    session_mock: MagicMock,
    test_user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> TestClient:
    del test_user
    settings = _settings()
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    application = create_app(settings)
    application.dependency_overrides[get_db] = lambda: session_mock
    return TestClient(application, raise_server_exceptions=False)
