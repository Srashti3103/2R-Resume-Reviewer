from datetime import datetime
import secrets
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from smarthire_backend.core import security
from smarthire_backend.core.config import Settings
from smarthire_backend.core.security import create_access_token
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.models.entities import User

_TEST_JWT_SECRET = secrets.token_urlsafe(48)


@pytest.fixture
def session_mock() -> MagicMock:
    return MagicMock(spec=Session)


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        _env_file=None,
        cors_origins=["http://localhost:5173"],
        jwt_secret_key=SecretStr(_TEST_JWT_SECRET),
        access_token_expire_minutes=20,
    )


@pytest.fixture
def client(
    session_mock: MagicMock,
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> TestClient:
    monkeypatch.setattr(security, "get_settings", lambda: test_settings)
    application = create_app(test_settings)
    application.dependency_overrides[get_db] = lambda: session_mock
    return TestClient(application, raise_server_exceptions=False)


def _profile_user(user_id: int = 73) -> User:
    return User(
        id=user_id,
        email="person@example.com",
        password_hash="hash-must-not-be-returned",
        display_name="Test Person",
        created_at=datetime(2026, 1, 1, 12, 0, 0),
        updated_at=datetime(2026, 1, 1, 12, 0, 0),
    )


def _bearer_token(user_id: int = 73) -> str:
    return create_access_token(user_id, settings=Settings(
        _env_file=None,
        jwt_secret_key=SecretStr(_TEST_JWT_SECRET),
        access_token_expire_minutes=20,
    ))


def test_profile_without_token_returns_401(client: TestClient) -> None:
    response = client.get("/api/users/me")

    assert response.status_code == 401
    assert response.json() == {"detail": "Could not validate credentials"}
    assert response.headers["www-authenticate"] == "Bearer"


def test_profile_with_invalid_token_returns_401(client: TestClient) -> None:
    response = client.get(
        "/api/users/me", headers={"Authorization": "Bearer malformed.token"}
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Could not validate credentials"}


def test_profile_returns_only_authenticated_users_public_fields(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.get.return_value = _profile_user()

    response = client.get(
        "/api/users/me", headers={"Authorization": f"Bearer {_bearer_token()}"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": 73,
        "email": "person@example.com",
        "display_name": "Test Person",
        "created_at": "2026-01-01T12:00:00",
    }
    assert "password_hash" not in response.text
    session_mock.get.assert_called_once_with(User, 73)


def test_client_cannot_choose_another_users_profile_by_id(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.get.return_value = _profile_user()

    response = client.get(
        "/api/users/me?user_id=999",
        headers={"Authorization": f"Bearer {_bearer_token(73)}"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == 73
    session_mock.get.assert_called_once_with(User, 73)
