from datetime import datetime, timedelta, timezone
import secrets
from typing import Annotated
from unittest.mock import MagicMock

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from smarthire_backend.api.dependencies.auth import get_current_user
from smarthire_backend.core import security
from smarthire_backend.core.config import Settings
from smarthire_backend.core.security import JWT_ALGORITHM, create_access_token
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.models.entities import User

_TEST_SECRET = secrets.token_urlsafe(48)


def _settings(secret: str | None = _TEST_SECRET) -> Settings:
    return Settings(
        _env_file=None,
        cors_origins=["http://localhost:5173"],
        jwt_secret_key=SecretStr(secret) if secret is not None else None,
        access_token_expire_minutes=17,
    )


@pytest.fixture
def session_mock() -> MagicMock:
    return MagicMock(spec=Session)


@pytest.fixture
def test_app(
    session_mock: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> FastAPI:
    settings = _settings()
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    application = create_app(settings)
    application.dependency_overrides[get_db] = lambda: session_mock

    @application.get("/test/protected")
    def protected_route(
        user: Annotated[User, Depends(get_current_user)],
    ) -> dict[str, int]:
        return {"user_id": user.id}

    return application


@pytest.fixture
def client(test_app: FastAPI) -> TestClient:
    return TestClient(test_app, raise_server_exceptions=False)


def _token(subject: str, secret: str = _TEST_SECRET) -> str:
    return create_access_token(subject, settings=_settings(secret))


def _user() -> User:
    return User(
        id=73,
        email="person@example.com",
        password_hash="$argon2id$test-only-not-serialized",
        display_name="Test Person",
    )


def test_missing_bearer_credentials_returns_401(
    client: TestClient, session_mock: MagicMock
) -> None:
    response = client.get("/test/protected")

    assert response.status_code == 401
    assert response.json() == {"detail": "Could not validate credentials"}
    assert response.headers["www-authenticate"] == "Bearer"
    session_mock.get.assert_not_called()


def test_valid_token_loads_and_returns_authenticated_user_without_hash(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.get.return_value = _user()

    response = client.get(
        "/test/protected", headers={"Authorization": f"Bearer {_token('73')}"}
    )

    assert response.status_code == 200
    assert response.json() == {"user_id": 73}
    session_mock.get.assert_called_once_with(User, 73)
    assert "password_hash" not in response.text


@pytest.mark.parametrize(
    "token_factory",
    [
        lambda: jwt.encode(
            {
                "sub": "73",
                "iat": datetime.now(timezone.utc) - timedelta(minutes=2),
                "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
            },
            _TEST_SECRET,
            algorithm=JWT_ALGORITHM,
        ),
        lambda: "malformed.token.value",
        lambda: _token("73", secrets.token_urlsafe(48)),
    ],
    ids=["expired", "malformed", "invalid-signature"],
)
def test_invalid_tokens_return_generic_401(
    client: TestClient, session_mock: MagicMock, token_factory
) -> None:
    response = client.get(
        "/test/protected",
        headers={"Authorization": f"Bearer {token_factory()}"},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Could not validate credentials"}
    assert response.headers["www-authenticate"] == "Bearer"
    session_mock.get.assert_not_called()


@pytest.mark.parametrize("subject", ["not-an-id", "0", "-1", "01", "9" * 20])
def test_invalid_subject_returns_generic_401(
    client: TestClient, session_mock: MagicMock, subject: str
) -> None:
    response = client.get(
        "/test/protected", headers={"Authorization": f"Bearer {_token(subject)}"}
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Could not validate credentials"}
    session_mock.get.assert_not_called()


def test_deleted_user_returns_generic_401(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.get.return_value = None

    response = client.get(
        "/test/protected", headers={"Authorization": f"Bearer {_token('73')}"}
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Could not validate credentials"}
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("secret", [None, "weak-test-key"], ids=["missing", "weak"])
def test_invalid_jwt_configuration_returns_safe_500(
    client: TestClient,
    session_mock: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    secret: str | None,
) -> None:
    monkeypatch.setattr(security, "get_settings", lambda: _settings(secret))

    response = client.get(
        "/test/protected", headers={"Authorization": "Bearer some.token.value"}
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Authentication could not be completed"}
    assert secret is None or secret not in response.text
    session_mock.get.assert_not_called()


def test_database_failure_returns_safe_500(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.get.side_effect = OperationalError(
        "SELECT users", {}, Exception("internal database diagnostic")
    )

    response = client.get(
        "/test/protected", headers={"Authorization": f"Bearer {_token('73')}"}
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Authentication could not be completed"}
    assert "internal database diagnostic" not in response.text


def test_cors_allows_authorization_header_for_frontend(test_app: FastAPI) -> None:
    response = TestClient(test_app).options(
        "/test/protected",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "authorization" in response.headers["access-control-allow-headers"].lower()
    assert "access-control-allow-credentials" not in response.headers
