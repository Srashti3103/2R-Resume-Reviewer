from datetime import datetime, timezone
import secrets
from unittest.mock import MagicMock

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
from smarthire_backend.models.entities import JobDescription, User

_TEST_SECRET = secrets.token_urlsafe(48)
_USER_ID = 73
_CREATED_AT = datetime(2026, 3, 1, tzinfo=timezone.utc)


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        cors_origins=["http://localhost:5173"],
        jwt_secret_key=SecretStr(_TEST_SECRET),
    )


def _auth_header(user_id: int = _USER_ID) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(str(user_id), settings=_settings())}"}


def _job_description(*, job_id: int = 301, owner_id: int = _USER_ID) -> JobDescription:
    return JobDescription(
        id=job_id,
        user_id=owner_id,
        title="Backend Engineer",
        company="Example Co",
        description="Build reliable services.",
        source_url="https://example.com/jobs/123",
        created_at=_CREATED_AT,
        updated_at=_CREATED_AT,
    )


@pytest.fixture
def session_mock() -> MagicMock:
    return MagicMock(spec=Session)


@pytest.fixture
def client(session_mock: MagicMock, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    settings = _settings()
    session_mock.get.return_value = User(
        id=_USER_ID, email="person@example.com", password_hash="test-only-hash"
    )
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: session_mock
    return TestClient(app, raise_server_exceptions=False)


def _statement(session_mock: MagicMock, method: str = "scalar"):
    return getattr(session_mock, method).call_args.args[0]


def test_create_job_description_uses_authenticated_owner_and_safe_response(
    client: TestClient, session_mock: MagicMock
) -> None:
    def refresh(record: JobDescription) -> None:
        record.id = 301
        record.created_at = _CREATED_AT
        record.updated_at = _CREATED_AT

    session_mock.refresh.side_effect = refresh
    response = client.post(
        "/api/job-descriptions",
        headers=_auth_header(),
        json={
            "title": "Backend Engineer",
            "company": "Example Co",
            "description": "Build reliable services.",
            "source_url": "https://example.com/jobs/123",
            "user_id": 999,
        },
    )

    assert response.status_code == 201
    assert response.json() == {
        "id": 301,
        "title": "Backend Engineer",
        "company": "Example Co",
        "description": "Build reliable services.",
        "source_url": "https://example.com/jobs/123",
        "created_at": "2026-03-01T00:00:00Z",
        "updated_at": "2026-03-01T00:00:00Z",
    }
    saved = session_mock.add.call_args.args[0]
    assert saved.user_id == _USER_ID
    assert session_mock.commit.call_count == 1
    assert "user_id" not in response.json()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": "", "description": "valid"},
        {"title": "x" * 201, "description": "valid"},
        {"title": "valid", "company": "x" * 201, "description": "valid"},
        {"title": "valid", "description": ""},
        {"title": "valid", "description": "x" * 50_001},
        {"title": "valid", "description": "valid", "source_url": "not a URL"},
    ],
    ids=["missing-fields", "empty-title", "long-title", "long-company", "empty-description", "long-description", "invalid-url"],
)
def test_create_rejects_invalid_input(
    client: TestClient, session_mock: MagicMock, payload: dict[str, str]
) -> None:
    response = client.post("/api/job-descriptions", headers=_auth_header(), json=payload)

    assert response.status_code == 422
    session_mock.add.assert_not_called()


def test_create_rejects_unauthenticated_request(client: TestClient, session_mock: MagicMock) -> None:
    response = client.post(
        "/api/job-descriptions", json={"title": "Role", "description": "Details"}
    )
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    session_mock.add.assert_not_called()


def test_list_returns_only_owned_records_and_is_bounded(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.scalars.return_value.all.return_value = [_job_description()]

    response = client.get("/api/job-descriptions?limit=30&offset=5", headers=_auth_header())

    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [301]
    statement = _statement(session_mock, "scalars")
    compiled = statement.compile(dialect=mysql.dialect())
    assert "job_descriptions.user_id =" in str(compiled)
    assert _USER_ID in compiled.params.values()
    assert statement._limit_clause.value == 30
    assert statement._offset_clause.value == 5
    assert "user_id" not in response.text


def test_list_requires_authentication_and_rejects_invalid_pagination(
    client: TestClient, session_mock: MagicMock
) -> None:
    assert client.get("/api/job-descriptions").status_code == 401
    for query in ("limit=0", "limit=101", "offset=-1"):
        response = client.get(f"/api/job-descriptions?{query}", headers=_auth_header())
        assert response.status_code == 422
    session_mock.scalars.assert_not_called()


def test_detail_returns_owned_record_with_owner_scoped_query(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.scalar.return_value = _job_description()
    response = client.get("/api/job-descriptions/301", headers=_auth_header())

    assert response.status_code == 200
    assert response.json()["id"] == 301
    compiled = _statement(session_mock).compile(dialect=mysql.dialect())
    assert "job_descriptions.id =" in str(compiled)
    assert "job_descriptions.user_id =" in str(compiled)
    assert {301, _USER_ID}.issubset(set(compiled.params.values()))


@pytest.mark.parametrize("method", ["get", "delete"])
@pytest.mark.parametrize("record_state", ["missing", "foreign"], ids=["nonexistent", "foreign-owned"])
def test_detail_and_delete_hide_missing_and_foreign_records_identically(
    client: TestClient, session_mock: MagicMock, method: str, record_state: str
) -> None:
    del record_state  # Both states intentionally produce no row from the scoped query.
    session_mock.scalar.return_value = None
    response = (
        client.get("/api/job-descriptions/301", headers=_auth_header())
        if method == "get"
        else client.delete("/api/job-descriptions/301", headers=_auth_header())
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Job description not found."}
    compiled = _statement(session_mock).compile(dialect=mysql.dialect())
    assert "job_descriptions.user_id =" in str(compiled)
    assert _USER_ID in compiled.params.values()
    session_mock.delete.assert_not_called()


def test_detail_and_delete_require_authentication(client: TestClient, session_mock: MagicMock) -> None:
    assert client.get("/api/job-descriptions/301").status_code == 401
    assert client.delete("/api/job-descriptions/301").status_code == 401
    session_mock.scalar.assert_not_called()


def test_delete_owned_record_returns_no_content_and_commits(
    client: TestClient, session_mock: MagicMock
) -> None:
    record = _job_description()
    session_mock.scalar.return_value = record
    response = client.delete("/api/job-descriptions/301", headers=_auth_header())

    assert response.status_code == 204
    assert response.content == b""
    session_mock.delete.assert_called_once_with(record)
    session_mock.commit.assert_called_once()
    compiled = _statement(session_mock).compile(dialect=mysql.dialect())
    assert "job_descriptions.user_id =" in str(compiled)
    assert {301, _USER_ID}.issubset(set(compiled.params.values()))


@pytest.mark.parametrize("operation", ["create", "list", "detail", "delete"])
def test_database_errors_are_hidden_and_writes_roll_back(
    client: TestClient, session_mock: MagicMock, operation: str
) -> None:
    error = OperationalError("SQL", {}, Exception("private database diagnostic"))
    if operation == "create":
        session_mock.flush.side_effect = error
        response = client.post(
            "/api/job-descriptions",
            headers=_auth_header(),
            json={"title": "Role", "description": "Details"},
        )
    elif operation == "list":
        session_mock.scalars.side_effect = error
        response = client.get("/api/job-descriptions", headers=_auth_header())
    else:
        session_mock.scalar.side_effect = error
        response = (
            client.get("/api/job-descriptions/301", headers=_auth_header())
            if operation == "detail"
            else client.delete("/api/job-descriptions/301", headers=_auth_header())
        )

    assert response.status_code == 500
    assert response.json() == {"detail": "Job description operation could not be completed."}
    assert "private database diagnostic" not in response.text
    if operation in {"create", "delete"}:
        session_mock.rollback.assert_called_once()


def test_cors_allows_delete_without_dropping_existing_methods(client: TestClient) -> None:
    response = client.options(
        "/api/job-descriptions/301",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "DELETE",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert response.status_code == 200
    assert "DELETE" in response.headers["access-control-allow-methods"]
