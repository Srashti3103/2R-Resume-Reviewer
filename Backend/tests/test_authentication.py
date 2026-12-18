from unittest.mock import MagicMock
import secrets

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from smarthire_backend.api.routes import auth as auth_routes
from smarthire_backend.core.config import Settings
from smarthire_backend.core.security import hash_password, verify_access_token
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.models.entities import User
from smarthire_backend.services.authentication import (
    _DUMMY_PASSWORD_HASH,
    authenticate_user,
)

_TEST_JWT_SECRET = secrets.token_urlsafe(48)
_TEST_PASSWORD = "valid login test password"


def _test_settings(secret: str | None = _TEST_JWT_SECRET) -> Settings:
    return Settings(
        _env_file=None,
        cors_origins=["http://localhost:5173"],
        jwt_secret_key=SecretStr(secret) if secret is not None else None,
        access_token_expire_minutes=23,
    )


def _user(password_hash: str | None = None) -> User:
    return User(
        id=73,
        email="person@example.com",
        password_hash=password_hash or hash_password(_TEST_PASSWORD),
        display_name="Test Person",
    )


@pytest.fixture
def session_mock() -> MagicMock:
    return MagicMock(spec=Session)


@pytest.fixture
def test_app(monkeypatch: pytest.MonkeyPatch) -> FastAPI:
    settings = _test_settings()
    monkeypatch.setattr(auth_routes, "get_settings", lambda: settings)
    return create_app(settings)


@pytest.fixture
def client(test_app: FastAPI, session_mock: MagicMock) -> TestClient:
    test_app.dependency_overrides[get_db] = lambda: session_mock
    with TestClient(test_app, raise_server_exceptions=False) as test_client:
        yield test_client
    test_app.dependency_overrides.pop(get_db, None)


def test_login_returns_token_with_user_subject_and_configured_expiry(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.scalar.return_value = _user()

    response = client.post(
        "/api/auth/login",
        json={"email": "Person@Example.com", "password": _TEST_PASSWORD},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 23 * 60
    claims = verify_access_token(body["access_token"], settings=_test_settings())
    assert claims["sub"] == "73"
    assert claims["exp"] - claims["iat"] == 23 * 60
    assert "password" not in body
    assert "password_hash" not in body


def test_wrong_password_and_unknown_email_have_identical_401_responses(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.scalar.return_value = _user()
    wrong_password = client.post(
        "/api/auth/login",
        json={"email": "person@example.com", "password": "incorrect password"},
    )

    session_mock.scalar.return_value = None
    unknown_email = client.post(
        "/api/auth/login",
        json={"email": "unknown@example.com", "password": "incorrect password"},
    )

    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.json() == {"detail": "Invalid email or password"}
    assert wrong_password.headers["www-authenticate"] == "Bearer"
    assert unknown_email.headers["www-authenticate"] == "Bearer"


def test_unknown_user_path_uses_the_precomputed_dummy_hash(
    session_mock: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    from smarthire_backend.services import authentication

    session_mock.scalar.return_value = None
    verify_spy = MagicMock(return_value=False)
    monkeypatch.setattr(authentication, "verify_password", verify_spy)
    request = auth_routes.LoginRequest(
        email="unknown@example.com", password=_TEST_PASSWORD
    )

    assert authenticate_user(session_mock, request) is None
    verify_spy.assert_called_once_with(_TEST_PASSWORD, _DUMMY_PASSWORD_HASH)
    assert _DUMMY_PASSWORD_HASH.startswith("$argon2id$")


def test_malformed_stored_hash_is_rejected_as_invalid_credentials(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.scalar.return_value = _user("not-a-valid-argon2-hash")

    response = client.post(
        "/api/auth/login",
        json={"email": "person@example.com", "password": _TEST_PASSWORD},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid email or password"}


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "invalid-email", "password": _TEST_PASSWORD},
        {"email": "person@example.com", "password": "abc123"},
    ],
    ids=["invalid-email", "short-password"],
)
def test_invalid_login_request_returns_422_without_password_echo(
    client: TestClient,
    session_mock: MagicMock,
    payload: dict[str, str],
) -> None:
    response = client.post("/api/auth/login", json=payload)

    assert response.status_code == 422
    assert payload["password"] not in response.text
    session_mock.scalar.assert_not_called()


@pytest.mark.parametrize("secret", [None, "weak-test-key"], ids=["missing", "weak"])
def test_invalid_jwt_configuration_returns_generic_server_error(
    client: TestClient,
    session_mock: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    secret: str | None,
) -> None:
    session_mock.scalar.return_value = _user()
    invalid_settings = _test_settings(secret)
    monkeypatch.setattr(auth_routes, "get_settings", lambda: invalid_settings)

    response = client.post(
        "/api/auth/login",
        json={"email": "person@example.com", "password": _TEST_PASSWORD},
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Authentication service is unavailable"}
    assert secret is None or secret not in response.text


def test_database_failure_returns_generic_server_error(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.scalar.side_effect = OperationalError(
        "SELECT users", {}, Exception("internal database diagnostic")
    )

    response = client.post(
        "/api/auth/login",
        json={"email": "person@example.com", "password": _TEST_PASSWORD},
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Authentication could not be completed"}
    assert "internal database diagnostic" not in response.text
