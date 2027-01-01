import asyncio
from datetime import datetime
import json
import secrets
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from smarthire_backend.core import security
from smarthire_backend.core.config import Settings
from smarthire_backend.core.security import create_access_token
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.models.entities import JobDescription, User
from smarthire_backend.services.password_management import IncorrectCurrentPasswordError

_SECRET = secrets.token_urlsafe(48)
_USER_ID = 73


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "cors_origins": ["http://localhost:5173"],
        "jwt_secret_key": SecretStr(_SECRET),
    }
    values.update(overrides)
    return Settings(**values)


def _user() -> User:
    timestamp = datetime(2026, 1, 1)
    return User(
        id=_USER_ID,
        email="person@example.com",
        password_hash="test-only-hash",
        display_name="Test Person",
        created_at=timestamp,
        updated_at=timestamp,
    )


def _client(monkeypatch, **overrides: object) -> tuple[TestClient, MagicMock, Settings]:
    settings = _settings(**overrides)
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    session = MagicMock(spec=Session)
    session.get.return_value = _user()
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: session
    return TestClient(app, raise_server_exceptions=False), session, settings


def _auth(settings: Settings) -> dict[str, str]:
    token = create_access_token(_USER_ID, settings=settings)
    return {"Authorization": f"Bearer {token}"}


def _raw_request(app, *, body: bytes, content_length: bytes | None) -> list[dict]:
    headers = [(b"content-type", b"application/json")]
    if content_length is not None:
        headers.append((b"content-length", content_length))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/auth/login",
        "raw_path": b"/api/auth/login",
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
    }
    messages: list[dict] = []
    offset = 0

    async def receive() -> dict:
        nonlocal offset
        if offset >= len(body):
            return {"type": "http.request", "body": b"", "more_body": False}
        end = min(offset + 257, len(body))
        chunk = body[offset:end]
        offset = end
        return {"type": "http.request", "body": chunk, "more_body": offset < len(body)}

    async def send(message: dict) -> None:
        messages.append(message)

    asyncio.run(app(scope, receive, send))
    return messages


def _response_parts(messages: list[dict]) -> tuple[dict, bytes]:
    start = next(message for message in messages if message["type"] == "http.response.start")
    body = b"".join(
        message.get("body", b"")
        for message in messages
        if message["type"] == "http.response.body"
    )
    return start, body


def test_normal_json_request_succeeds_and_gets_security_headers(monkeypatch) -> None:
    from smarthire_backend.api.routes import auth as auth_routes

    client, _, _ = _client(monkeypatch)
    monkeypatch.setattr(auth_routes, "register_user", lambda *_: _user())

    response = client.post(
        "/api/auth/register",
        json={"email": "person@example.com", "password": "LongPassword123"},
    )

    assert response.status_code == 201
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


def test_oversized_non_upload_body_is_rejected_when_length_is_missing_or_untrusted(
    monkeypatch,
) -> None:
    limit = 512 * 1024
    client, _, _ = _client(monkeypatch, api_request_body_limit_bytes=limit)
    body = json.dumps({"password": "x" * (limit + 100)}).encode()

    for content_length in (None, b"not-a-number", b"1"):
        messages = _raw_request(client.app, body=body, content_length=content_length)
        start, response_body = _response_parts(messages)
        headers = {name.lower(): value for name, value in start["headers"]}
        assert start["status"] == 413
        assert json.loads(response_body) == {"detail": "Request body is too large."}
        assert headers[b"x-content-type-options"] == b"nosniff"
        assert headers[b"cache-control"] == b"no-store"


def test_maximum_job_description_survives_json_encoding_overhead(monkeypatch) -> None:
    from smarthire_backend.api.routes import job_descriptions as job_routes

    client, _, settings = _client(monkeypatch)
    maximum_description = "\x01" * 50_000
    record = JobDescription(
        id=5,
        user_id=_USER_ID,
        title="Backend Developer",
        description=maximum_description,
        created_at=datetime(2026, 1, 1),
        updated_at=datetime(2026, 1, 1),
    )
    monkeypatch.setattr(
        job_routes,
        "create_job_description",
        lambda *_args, **_kwargs: record,
    )
    payload = {"title": "Backend Developer", "description": maximum_description}
    assert len(json.dumps(payload).encode()) > 256 * 1024

    response = client.post(
        "/api/job-descriptions",
        headers=_auth(settings),
        json=payload,
    )

    assert response.status_code == 201
    assert len(response.json()["description"]) == 50_000


def test_resume_upload_uses_its_existing_larger_body_cap(monkeypatch) -> None:
    client, _, _ = _client(monkeypatch, api_request_body_limit_bytes=512 * 1024)
    body = b"x" * (11 * 1024 * 1024)
    messages = _raw_request_to_upload(client.app, body)
    start, response_body = _response_parts(messages)

    assert start["status"] == 413
    assert json.loads(response_body) == {
        "detail": "The resume exceeds the 10 MB upload limit."
    }
    headers = {name.lower(): value for name, value in start["headers"]}
    assert headers[b"x-content-type-options"] == b"nosniff"
    assert headers[b"cache-control"] == b"no-store"


def _raw_request_to_upload(app, body: bytes) -> list[dict]:
    headers = [
        (b"content-type", b"multipart/form-data; boundary=test-boundary"),
        (b"content-length", str(len(body)).encode()),
    ]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/resumes/upload",
        "raw_path": b"/api/resumes/upload",
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
    }
    messages: list[dict] = []

    async def receive() -> dict:
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message: dict) -> None:
        messages.append(message)

    asyncio.run(app(scope, receive, send))
    return messages


def test_password_confirmation_maximum_is_accepted_and_oversize_is_redacted(
    monkeypatch,
) -> None:
    from smarthire_backend.api.routes import users as user_routes

    client, _, settings = _client(monkeypatch)

    def verify_current(_session, *, current_password: str, **_kwargs) -> None:
        assert len(current_password) == 128
        raise IncorrectCurrentPasswordError

    monkeypatch.setattr(user_routes, "update_user_password", verify_current)
    headers = _auth(settings)
    accepted = client.post(
        "/api/users/me/password",
        headers=headers,
        json={"current_password": "c" * 128, "new_password": "n" * 8},
    )
    assert accepted.status_code == 400

    oversized = "sensitive-password-" + ("x" * 129)
    rejected = client.post(
        "/api/users/me/password",
        headers=headers,
        json={"current_password": oversized, "new_password": "n" * 8},
    )
    assert rejected.status_code == 422
    assert oversized not in rejected.text


def test_account_deletion_password_confirmation_uses_same_limit(monkeypatch) -> None:
    from smarthire_backend.api.routes import users as user_routes

    client, _, settings = _client(monkeypatch)

    def verify_current(_session, *, current_password: str, **_kwargs) -> None:
        assert len(current_password) == 128
        raise user_routes.IncorrectAccountPasswordError

    monkeypatch.setattr(user_routes, "delete_user_account", verify_current)
    headers = _auth(settings)
    accepted = client.request(
        "DELETE",
        "/api/users/me",
        headers=headers,
        json={"current_password": "c" * 128},
    )
    assert accepted.status_code == 400

    oversized = "account-delete-secret-" + ("x" * 129)
    rejected = client.request(
        "DELETE",
        "/api/users/me",
        headers=headers,
        json={"current_password": oversized},
    )
    assert rejected.status_code == 422
    assert oversized not in rejected.text


def test_documentation_is_available_by_default_and_disabled_explicitly(monkeypatch) -> None:
    development_client, _, _ = _client(monkeypatch)
    for path in ("/docs", "/redoc", "/openapi.json"):
        response = development_client.get(path)
        assert response.status_code == 200
    assert development_client.get("/docs").headers["referrer-policy"] == "no-referrer"

    production_client, _, _ = _client(monkeypatch, api_docs_enabled=False)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert production_client.get(path).status_code == 404


def test_security_headers_cover_rate_limit_and_cors_responses(monkeypatch) -> None:
    from smarthire_backend.api.routes import auth as auth_routes

    client, _, _ = _client(
        monkeypatch,
        rate_limit_registration_requests=1,
        rate_limit_registration_window_seconds=900,
    )
    monkeypatch.setattr(auth_routes, "register_user", lambda *_: _user())
    payload = {"email": "person@example.com", "password": "LongPassword123"}
    assert client.post(
        "/api/auth/register",
        json=payload,
        headers={"Origin": "http://localhost:5173"},
    ).status_code == 201
    limited = client.post("/api/auth/register", json=payload)

    assert limited.status_code == 429
    assert limited.headers["retry-after"] == "900"
    assert limited.headers["x-content-type-options"] == "nosniff"
    assert limited.headers["cache-control"] == "no-store"

