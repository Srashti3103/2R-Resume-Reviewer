from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
import secrets
from unittest.mock import MagicMock

from fastapi import Request
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from smarthire_backend.api.dependencies.rate_limit import client_ip_identifier
from smarthire_backend.core import security
from smarthire_backend.core.config import Settings
from smarthire_backend.core.rate_limiter import RateLimiter
from smarthire_backend.core.security import create_access_token
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.models.entities import AnalysisResult, JobDescription, Resume, User

_SECRET = secrets.token_urlsafe(48)
_USER_ID = 73


def _settings(**overrides: int) -> Settings:
    values = {
        "_env_file": None,
        "cors_origins": ["http://localhost:5173"],
        "jwt_secret_key": SecretStr(_SECRET),
    }
    values.update(overrides)
    return Settings(**values)


def _user(user_id: int = _USER_ID) -> User:
    return User(
        id=user_id,
        email=f"person{user_id}@example.com",
        password_hash="test-only-password-hash",
        display_name="Test Person",
        created_at=datetime(2026, 1, 1),
        updated_at=datetime(2026, 1, 1),
    )


def _test_client(monkeypatch, **setting_overrides):
    settings = _settings(**setting_overrides)
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    session = MagicMock(spec=Session)
    session.get.return_value = _user()
    application = create_app(settings)
    application.dependency_overrides[get_db] = lambda: session
    return TestClient(
        application,
        raise_server_exceptions=False,
        client=("203.0.113.10", 54000),
    ), session, settings


def _auth(settings: Settings, user_id: int = _USER_ID) -> dict[str, str]:
    token = create_access_token(user_id, settings=settings)
    return {"Authorization": f"Bearer {token}"}


def _assert_rate_limited(response, retry_after: int) -> None:
    assert response.status_code == 429
    assert response.json() == {"detail": "Too many requests. Please try again later."}
    assert response.headers["retry-after"] == str(retry_after)
    assert "rate-limit" not in response.text.lower()


def test_fixed_window_expires_without_waiting_and_returns_retry_after() -> None:
    now = [100.0]
    limiter = RateLimiter(clock=lambda: now[0])

    assert limiter.consume(scope="login", identifier="user", limit=2, window_seconds=60).allowed
    assert limiter.consume(scope="login", identifier="user", limit=2, window_seconds=60).allowed
    limited = limiter.consume(scope="login", identifier="user", limit=2, window_seconds=60)
    assert not limited.allowed
    assert limited.retry_after_seconds == 60

    now[0] += 59.2
    assert limiter.consume(scope="login", identifier="user", limit=2, window_seconds=60).retry_after_seconds == 1
    now[0] += 1
    assert limiter.consume(scope="login", identifier="user", limit=2, window_seconds=60).allowed


def test_different_authenticated_users_have_separate_buckets() -> None:
    limiter = RateLimiter()

    assert limiter.consume(scope="upload", identifier="user:73", limit=1, window_seconds=3600).allowed
    assert not limiter.consume(scope="upload", identifier="user:73", limit=1, window_seconds=3600).allowed
    assert limiter.consume(scope="upload", identifier="user:74", limit=1, window_seconds=3600).allowed


def test_concurrent_requests_cannot_race_past_the_limit() -> None:
    limiter = RateLimiter()

    def consume_once(_index: int) -> bool:
        return limiter.consume(
            scope="login", identifier="same-client", limit=5, window_seconds=900
        ).allowed

    with ThreadPoolExecutor(max_workers=20) as executor:
        outcomes = list(executor.map(consume_once, range(100)))
    assert sum(outcomes) == 5


def test_memory_is_bounded_and_new_keys_fail_closed_until_expiry() -> None:
    now = [10.0]
    limiter = RateLimiter(max_entries=1, clock=lambda: now[0])
    assert limiter.consume(scope="one", identifier="first", limit=5, window_seconds=10).allowed
    denied = limiter.consume(scope="one", identifier="second", limit=5, window_seconds=10)
    assert not denied.allowed
    assert denied.retry_after_seconds == 10
    assert len(limiter._windows) == 1
    assert all(isinstance(key, bytes) for key in limiter._windows)

    now[0] += 10
    assert limiter.consume(scope="one", identifier="second", limit=5, window_seconds=10).allowed


def test_client_ip_uses_asgi_peer_and_handles_missing_or_malformed_values() -> None:
    def request_for(client, headers=()) -> Request:
        return Request({
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/auth/login",
            "raw_path": b"/api/auth/login",
            "query_string": b"",
            "headers": list(headers),
            "client": client,
            "server": ("localhost", 8000),
        })

    spoofed_header = (b"x-forwarded-for", b"198.51.100.77")
    assert client_ip_identifier(request_for(("2001:db8::1", 4000), [spoofed_header])) == "2001:db8::1"
    assert client_ip_identifier(request_for(("invalid-host", 4000))) == "unknown-client"
    assert client_ip_identifier(request_for(None)) == "unknown-client"


def test_registration_limit_returns_429_with_retry_after(monkeypatch) -> None:
    from smarthire_backend.api.routes import auth as auth_routes

    client, _, _settings_value = _test_client(
        monkeypatch,
        rate_limit_registration_requests=1,
        rate_limit_registration_window_seconds=900,
    )
    monkeypatch.setattr(auth_routes, "register_user", lambda *_: _user(99))
    payload = {"email": "new@example.com", "password": "LongPassword123"}

    assert client.post("/api/auth/register", json=payload).status_code == 201
    _assert_rate_limited(client.post("/api/auth/register", json=payload), 900)


def test_login_limit_normalizes_account_email_case(monkeypatch) -> None:
    from smarthire_backend.api.routes import auth as auth_routes

    client, _, _settings_value = _test_client(
        monkeypatch,
        rate_limit_login_ip_requests=10,
        rate_limit_login_ip_window_seconds=900,
        rate_limit_login_account_requests=1,
        rate_limit_login_account_window_seconds=900,
    )
    monkeypatch.setattr(auth_routes, "authenticate_user", lambda *_: None)

    first = client.post(
        "/api/auth/login",
        json={"email": "Person@Example.com", "password": "LongPassword123"},
    )
    assert first.status_code == 401
    limited = client.post(
        "/api/auth/login",
        json={"email": "person@example.com", "password": "LongPassword123"},
    )
    _assert_rate_limited(limited, 900)
    assert "person@example.com" not in limited.text


def test_login_ip_limit_is_distinct_from_account_limit(monkeypatch) -> None:
    from smarthire_backend.api.routes import auth as auth_routes

    client, _, _settings_value = _test_client(
        monkeypatch,
        rate_limit_login_ip_requests=1,
        rate_limit_login_account_requests=10,
    )
    monkeypatch.setattr(auth_routes, "authenticate_user", lambda *_: None)
    payload = {"email": "first@example.com", "password": "LongPassword123"}

    assert client.post("/api/auth/login", json=payload).status_code == 401
    _assert_rate_limited(client.post("/api/auth/login", json=payload), 900)


def test_distinct_peer_ips_have_independent_registration_quotas(monkeypatch) -> None:
    from smarthire_backend.api.routes import auth as auth_routes

    client, _, _settings_value = _test_client(
        monkeypatch,
        rate_limit_registration_requests=1,
        rate_limit_registration_window_seconds=900,
    )
    monkeypatch.setattr(auth_routes, "register_user", lambda *_: _user(99))
    other_ip_client = TestClient(
        client.app,
        raise_server_exceptions=False,
        client=("203.0.113.11", 54001),
    )
    payload = {"email": "new@example.com", "password": "LongPassword123"}

    assert client.post("/api/auth/register", json=payload).status_code == 201
    assert other_ip_client.post("/api/auth/register", json=payload).status_code == 201
    _assert_rate_limited(client.post("/api/auth/register", json=payload), 900)


def test_forwarded_headers_cannot_bypass_endpoint_ip_quota(monkeypatch) -> None:
    from smarthire_backend.api.routes import auth as auth_routes

    client, _, _settings_value = _test_client(
        monkeypatch,
        rate_limit_registration_requests=1,
        rate_limit_registration_window_seconds=900,
    )
    monkeypatch.setattr(auth_routes, "register_user", lambda *_: _user(99))
    payload = {"email": "new@example.com", "password": "LongPassword123"}

    assert client.post(
        "/api/auth/register",
        json=payload,
        headers={"X-Forwarded-For": "198.51.100.77"},
    ).status_code == 201
    _assert_rate_limited(
        client.post(
            "/api/auth/register",
            json=payload,
            headers={"X-Forwarded-For": "198.51.100.88"},
        ),
        900,
    )


def test_resume_upload_limit_is_per_authenticated_user(monkeypatch) -> None:
    from smarthire_backend.api.routes import resumes as resume_routes

    client, _, settings = _test_client(
        monkeypatch,
        rate_limit_resume_upload_requests=1,
        rate_limit_resume_upload_window_seconds=3600,
    )
    resume = Resume(
        id=1,
        user_id=_USER_ID,
        filename="resume.pdf",
        media_type="application/pdf",
        file_size_bytes=4,
        created_at=datetime(2026, 1, 1),
        storage_key="test-only-storage-key.pdf",
    )
    monkeypatch.setattr(resume_routes, "upload_resume", lambda *_: resume)
    headers = _auth(settings)
    first = client.post(
        "/api/resumes/upload",
        headers=headers,
        files={"file": ("resume.pdf", b"test", "application/pdf")},
    )
    assert first.status_code == 201
    limited = client.post(
        "/api/resumes/upload",
        headers=headers,
        files={"file": ("resume.pdf", b"test", "application/pdf")},
    )
    _assert_rate_limited(limited, 3600)


def test_job_description_creation_limit_returns_429(monkeypatch) -> None:
    from smarthire_backend.api.routes import job_descriptions as job_routes

    client, _, settings = _test_client(
        monkeypatch,
        rate_limit_job_description_create_requests=1,
        rate_limit_job_description_create_window_seconds=3600,
    )
    job = JobDescription(
        id=5,
        user_id=_USER_ID,
        title="Backend Developer",
        description="Python SQL",
        created_at=datetime(2026, 1, 1),
        updated_at=datetime(2026, 1, 1),
    )
    monkeypatch.setattr(job_routes, "create_job_description", lambda *_args, **_kwargs: job)
    payload = {"title": "Backend Developer", "description": "Python SQL"}
    headers = _auth(settings)

    assert client.post("/api/job-descriptions", headers=headers, json=payload).status_code == 201
    _assert_rate_limited(
        client.post("/api/job-descriptions", headers=headers, json=payload), 3600
    )


def test_analysis_creation_limit_returns_429(monkeypatch) -> None:
    from smarthire_backend.api.routes import analyses as analysis_routes

    client, _, settings = _test_client(
        monkeypatch,
        rate_limit_analysis_create_requests=1,
        rate_limit_analysis_create_window_seconds=3600,
    )
    result = AnalysisResult(
        id=8,
        resume_id=2,
        job_description_id=5,
        match_score=Decimal("100.00"),
        summary="Matched required skills.",
        created_at=datetime(2026, 1, 1),
    )
    result._matched_skills = []
    result._missing_skills = []
    result._matched_skill_count = 0
    result._required_skill_count = 0
    monkeypatch.setattr(analysis_routes, "create_resume_job_analysis", lambda *_args, **_kwargs: result)
    payload = {"resume_id": 2, "job_description_id": 5}
    headers = _auth(settings)

    assert client.post("/api/analyses", headers=headers, json=payload).status_code == 201
    _assert_rate_limited(client.post("/api/analyses", headers=headers, json=payload), 3600)


def test_password_update_limit_returns_429(monkeypatch) -> None:
    from smarthire_backend.api.routes import users as user_routes

    client, _, settings = _test_client(
        monkeypatch,
        rate_limit_password_update_requests=1,
        rate_limit_password_update_window_seconds=900,
    )
    monkeypatch.setattr(user_routes, "update_user_password", lambda *_args, **_kwargs: None)
    payload = {"current_password": "CurrentPassword123", "new_password": "NewPassword123"}
    headers = _auth(settings)

    assert client.post("/api/users/me/password", headers=headers, json=payload).status_code == 204
    _assert_rate_limited(client.post("/api/users/me/password", headers=headers, json=payload), 900)


def test_authenticated_user_buckets_do_not_share_limits(monkeypatch) -> None:
    from smarthire_backend.api.routes import analyses as analysis_routes

    client, session, settings = _test_client(
        monkeypatch,
        rate_limit_analysis_create_requests=1,
        rate_limit_analysis_create_window_seconds=3600,
    )
    result = AnalysisResult(
        id=8,
        resume_id=2,
        job_description_id=5,
        match_score=Decimal("100.00"),
        summary="Matched required skills.",
        created_at=datetime(2026, 1, 1),
    )
    result._matched_skills = []
    result._missing_skills = []
    result._matched_skill_count = 0
    result._required_skill_count = 0
    monkeypatch.setattr(analysis_routes, "create_resume_job_analysis", lambda *_args, **_kwargs: result)
    payload = {"resume_id": 2, "job_description_id": 5}
    assert client.post("/api/analyses", headers=_auth(settings, 73), json=payload).status_code == 201

    session.get.return_value = _user(74)
    assert client.post("/api/analyses", headers=_auth(settings, 74), json=payload).status_code == 201


def test_failed_protected_operations_consume_their_attempt(monkeypatch) -> None:
    from smarthire_backend.api.routes import (
        analyses as analysis_routes,
        auth as auth_routes,
        job_descriptions as job_routes,
        resumes as resume_routes,
        users as user_routes,
    )
    from smarthire_backend.services.job_description_management import (
        JobDescriptionPersistenceError,
    )
    from smarthire_backend.services.password_management import (
        IncorrectCurrentPasswordError,
    )
    from smarthire_backend.services.registration import DuplicateEmailError
    from smarthire_backend.services.resume_job_matching import MatchingResourceNotFound
    from smarthire_backend.services.resume_upload import ResumeValidationError

    registration_client, _, _ = _test_client(
        monkeypatch,
        rate_limit_registration_requests=1,
        rate_limit_registration_window_seconds=900,
    )
    monkeypatch.setattr(
        auth_routes,
        "register_user",
        lambda *_: (_ for _ in ()).throw(DuplicateEmailError()),
    )
    registration_payload = {"email": "taken@example.com", "password": "LongPassword123"}
    assert registration_client.post(
        "/api/auth/register", json=registration_payload
    ).status_code == 409
    _assert_rate_limited(
        registration_client.post("/api/auth/register", json=registration_payload), 900
    )

    login_client, _, _ = _test_client(
        monkeypatch,
        rate_limit_login_ip_requests=10,
        rate_limit_login_ip_window_seconds=900,
        rate_limit_login_account_requests=1,
        rate_limit_login_account_window_seconds=900,
    )
    monkeypatch.setattr(auth_routes, "authenticate_user", lambda *_: None)
    login_payload = {"email": "failed@example.com", "password": "LongPassword123"}
    assert login_client.post("/api/auth/login", json=login_payload).status_code == 401
    _assert_rate_limited(login_client.post("/api/auth/login", json=login_payload), 900)

    upload_client, _, upload_settings = _test_client(
        monkeypatch,
        rate_limit_resume_upload_requests=1,
        rate_limit_resume_upload_window_seconds=3600,
    )
    monkeypatch.setattr(
        resume_routes,
        "upload_resume",
        lambda *_: (_ for _ in ()).throw(ResumeValidationError("invalid file")),
    )
    upload_headers = _auth(upload_settings)
    upload = lambda: upload_client.post(
        "/api/resumes/upload",
        headers=upload_headers,
        files={"file": ("resume.pdf", b"bad", "application/pdf")},
    )
    assert upload().status_code == 422
    _assert_rate_limited(upload(), 3600)

    job_client, _, job_settings = _test_client(
        monkeypatch,
        rate_limit_job_description_create_requests=1,
        rate_limit_job_description_create_window_seconds=3600,
    )
    monkeypatch.setattr(
        job_routes,
        "create_job_description",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(JobDescriptionPersistenceError()),
    )
    job_headers = _auth(job_settings)
    job_payload = {"title": "Backend Developer", "description": "Python SQL"}
    create_job = lambda: job_client.post(
        "/api/job-descriptions", headers=job_headers, json=job_payload
    )
    assert create_job().status_code == 500
    _assert_rate_limited(create_job(), 3600)

    analysis_client, _, analysis_settings = _test_client(
        monkeypatch,
        rate_limit_analysis_create_requests=1,
        rate_limit_analysis_create_window_seconds=3600,
    )
    monkeypatch.setattr(
        analysis_routes,
        "create_resume_job_analysis",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(MatchingResourceNotFound()),
    )
    analysis_headers = _auth(analysis_settings)
    analysis_payload = {"resume_id": 2, "job_description_id": 5}
    create_analysis = lambda: analysis_client.post(
        "/api/analyses", headers=analysis_headers, json=analysis_payload
    )
    assert create_analysis().status_code == 404
    _assert_rate_limited(create_analysis(), 3600)

    password_client, _, password_settings = _test_client(
        monkeypatch,
        rate_limit_password_update_requests=1,
        rate_limit_password_update_window_seconds=900,
    )
    monkeypatch.setattr(
        user_routes,
        "update_user_password",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(IncorrectCurrentPasswordError()),
    )
    password_headers = _auth(password_settings)
    password_payload = {
        "current_password": "WrongPassword123",
        "new_password": "NewPassword123",
    }
    update_password = lambda: password_client.post(
        "/api/users/me/password", headers=password_headers, json=password_payload
    )
    assert update_password().status_code == 400
    _assert_rate_limited(update_password(), 900)

