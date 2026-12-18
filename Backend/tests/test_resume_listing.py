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


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        cors_origins=["http://localhost:5173"],
        jwt_secret_key=SecretStr(_TEST_SECRET),
    )


def _resume(
    resume_id: int,
    *,
    created_at: datetime,
    user_id: int = 73,
) -> Resume:
    return Resume(
        id=resume_id,
        user_id=user_id,
        filename=f"resume-{resume_id}.pdf",
        media_type="application/pdf",
        file_size_bytes=1234,
        storage_key=f"internal-{resume_id}.pdf",
        extracted_text="private document text",
        created_at=created_at,
        updated_at=created_at,
    )


def _configure_rows(session_mock: MagicMock, resumes: list[Resume]) -> None:
    session_mock.scalars.return_value.all.return_value = resumes


def _statement(session_mock: MagicMock):
    return session_mock.scalars.call_args.args[0]


def test_unauthenticated_resume_list_returns_401(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    response = client.get("/api/resumes")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    session_mock.scalars.assert_not_called()


def test_authenticated_user_gets_only_owned_resume_metadata(
    client: TestClient,
    session_mock: MagicMock,
    test_user: User,
) -> None:
    _configure_rows(
        session_mock,
        [_resume(301, created_at=datetime(2026, 3, 1, tzinfo=timezone.utc))],
    )

    response = client.get("/api/resumes", headers=_auth_header())

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": 301,
            "original_filename": "resume-301.pdf",
            "media_type": "application/pdf",
            "file_size_bytes": 1234,
            "created_at": "2026-03-01T00:00:00Z",
        }
    ]
    statement = _statement(session_mock)
    compiled = statement.compile(dialect=mysql.dialect())
    assert "resumes.user_id =" in str(compiled)
    assert test_user.id in compiled.params.values()
    assert "storage_key" not in response.text
    assert "extracted_text" not in response.text
    assert "private document text" not in response.text


def test_resume_list_orders_newest_first_with_id_tiebreaker(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    timestamp = datetime(2026, 3, 1, tzinfo=timezone.utc)
    _configure_rows(
        session_mock,
        [
            _resume(302, created_at=timestamp),
            _resume(301, created_at=timestamp),
            _resume(299, created_at=datetime(2026, 2, 28, tzinfo=timezone.utc)),
        ],
    )

    response = client.get("/api/resumes", headers=_auth_header())

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [302, 301, 299]
    compiled = _statement(session_mock).compile(dialect=mysql.dialect())
    sql = str(compiled)
    assert "ORDER BY resumes.created_at DESC, resumes.id DESC" in sql


def test_resume_list_applies_pagination(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    _configure_rows(session_mock, [])

    response = client.get("/api/resumes?limit=50&offset=25", headers=_auth_header())

    assert response.status_code == 200
    statement = _statement(session_mock)
    assert statement._limit_clause.value == 50
    assert statement._offset_clause.value == 25


def test_resume_list_accepts_maximum_limit(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    _configure_rows(session_mock, [])

    response = client.get("/api/resumes?limit=100", headers=_auth_header())

    assert response.status_code == 200
    assert _statement(session_mock)._limit_clause.value == 100


def test_resume_list_rejects_invalid_pagination(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    for query in ("limit=0", "limit=101", "offset=-1"):
        response = client.get(f"/api/resumes?{query}", headers=_auth_header())
        assert response.status_code == 422
    session_mock.scalars.assert_not_called()


def test_empty_resume_list_returns_empty_array(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    _configure_rows(session_mock, [])

    response = client.get("/api/resumes", headers=_auth_header())

    assert response.status_code == 200
    assert response.json() == []


def _auth_header() -> dict[str, str]:
    token = create_access_token("73", settings=_settings())
    return {"Authorization": f"Bearer {token}"}


def _user() -> User:
    return User(id=73, email="person@example.com", password_hash="test-only-hash")


@pytest.fixture
def session_mock() -> MagicMock:
    return MagicMock(spec=Session)


@pytest.fixture
def test_user(session_mock: MagicMock) -> User:
    user = _user()
    session_mock.get.return_value = user
    return user


@pytest.fixture
def client(session_mock: MagicMock, test_user: User, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    del test_user
    settings = _settings()
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    application = create_app(settings)
    application.dependency_overrides[get_db] = lambda: session_mock
    return TestClient(application, raise_server_exceptions=False)
