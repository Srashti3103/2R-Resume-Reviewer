from datetime import datetime
import secrets
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from smarthire_backend.core import security
from smarthire_backend.core.config import Settings
from smarthire_backend.core.security import create_access_token, hash_password, verify_password
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.models.entities import User

_TEST_SECRET = secrets.token_urlsafe(48)
_USER_ID = 73
_CURRENT_PASSWORD = "CurrentPassword123"
_NEW_PASSWORD = "NewPassword123"


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        cors_origins=["http://localhost:5173"],
        jwt_secret_key=SecretStr(_TEST_SECRET),
        access_token_expire_minutes=20,
    )


def _token() -> str:
    return create_access_token(_USER_ID, settings=_settings())


def _auth_header(token: str | None = None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token or _token()}"}


def _user() -> User:
    timestamp = datetime(2026, 1, 1, 12, 0, 0)
    return User(
        id=_USER_ID,
        email="person@example.com",
        password_hash=hash_password(_CURRENT_PASSWORD),
        display_name="Test Person",
        created_at=timestamp,
        updated_at=timestamp,
    )


@pytest.fixture
def session_mock() -> MagicMock:
    return MagicMock(spec=Session)


@pytest.fixture
def client(
    session_mock: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> TestClient:
    settings = _settings()
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    application = create_app(settings)
    application.dependency_overrides[get_db] = lambda: session_mock
    return TestClient(application, raise_server_exceptions=False)


def _payload(
    current_password: str = _CURRENT_PASSWORD,
    new_password: str = _NEW_PASSWORD,
) -> dict[str, str]:
    return {"current_password": current_password, "new_password": new_password}


def test_password_update_without_token_returns_401(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    response = client.post("/api/users/me/password", json=_payload())

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    session_mock.get.assert_not_called()
    session_mock.flush.assert_not_called()


def test_password_update_request_schema_is_documented_in_openapi(
    client: TestClient,
) -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200
    request_schema = response.json()["paths"]["/api/users/me/password"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert "current_password" in request_schema["properties"]
    assert "new_password" in request_schema["properties"]
    assert request_schema["properties"]["new_password"]["minLength"] == 8
    assert request_schema["properties"]["new_password"]["maxLength"] == 128


def test_password_update_with_invalid_token_returns_401(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    response = client.post(
        "/api/users/me/password",
        json=_payload(),
        headers=_auth_header("invalid.token"),
    )

    assert response.status_code == 401
    session_mock.get.assert_not_called()
    session_mock.flush.assert_not_called()


def test_incorrect_current_password_is_rejected_without_database_update(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    user = _user()
    original_hash = user.password_hash
    session_mock.get.return_value = user

    response = client.post(
        "/api/users/me/password",
        json=_payload(current_password="WrongCurrentPassword"),
        headers=_auth_header(),
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Current password is incorrect"}
    assert _CURRENT_PASSWORD not in response.text
    assert _NEW_PASSWORD not in response.text
    assert user.password_hash == original_hash
    session_mock.flush.assert_not_called()
    session_mock.commit.assert_not_called()


@pytest.mark.parametrize(
    "new_password",
    ["short7", "x" * 129],
    ids=["shorter-than-eight", "longer-than-128"],
)
def test_invalid_new_password_lengths_return_422_without_echoing_passwords(
    client: TestClient,
    session_mock: MagicMock,
    new_password: str,
) -> None:
    user = _user()
    original_hash = user.password_hash
    session_mock.get.return_value = user

    response = client.post(
        "/api/users/me/password",
        json=_payload(new_password=new_password),
        headers=_auth_header(),
    )

    assert response.status_code == 422
    assert _CURRENT_PASSWORD not in response.text
    assert new_password not in response.text
    assert user.password_hash == original_hash
    session_mock.flush.assert_not_called()
    session_mock.commit.assert_not_called()


def test_same_current_and_new_password_returns_422(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    user = _user()
    original_hash = user.password_hash
    session_mock.get.return_value = user

    response = client.post(
        "/api/users/me/password",
        json=_payload(new_password=_CURRENT_PASSWORD),
        headers=_auth_header(),
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": "New password must be different from the current password"
    }
    assert _CURRENT_PASSWORD not in response.text
    assert original_hash not in response.text
    assert user.password_hash == original_hash
    session_mock.flush.assert_not_called()
    session_mock.commit.assert_not_called()


def test_malformed_password_request_does_not_echo_submitted_values(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    secret_value = "must-not-appear-in-response"
    session_mock.get.return_value = _user()

    response = client.post(
        "/api/users/me/password",
        json={"current_password": _CURRENT_PASSWORD, "new_password": secret_value, "unexpected": secret_value},
        headers=_auth_header(),
    )

    assert response.status_code == 422
    assert secret_value not in response.text
    assert _CURRENT_PASSWORD not in response.text
    session_mock.flush.assert_not_called()
    session_mock.commit.assert_not_called()


def test_password_update_returns_204_and_stores_new_argon2_hash(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    user = _user()
    original_hash = user.password_hash
    session_mock.get.return_value = user

    response = client.post(
        "/api/users/me/password",
        json=_payload(),
        headers=_auth_header(),
    )

    assert response.status_code == 204
    assert response.content == b""
    assert "password" not in response.text.lower()
    assert original_hash not in response.text
    assert user.password_hash.startswith("$argon2id$")
    assert user.password_hash != original_hash
    assert verify_password(_NEW_PASSWORD, user.password_hash)
    assert not verify_password(_CURRENT_PASSWORD, user.password_hash)
    session_mock.flush.assert_called_once()
    session_mock.commit.assert_called_once()
    session_mock.rollback.assert_not_called()


def test_database_failure_rolls_back_and_returns_generic_error(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    user = _user()
    session_mock.get.return_value = user
    session_mock.commit.side_effect = OperationalError(
        "UPDATE users", {}, Exception("internal database diagnostic")
    )

    response = client.post(
        "/api/users/me/password",
        json=_payload(),
        headers=_auth_header(),
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Password update could not be completed"}
    assert "internal database diagnostic" not in response.text
    assert _CURRENT_PASSWORD not in response.text
    assert _NEW_PASSWORD not in response.text
    session_mock.rollback.assert_called_once()


def test_existing_jwt_remains_valid_after_password_update(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    user = _user()
    session_mock.get.return_value = user
    token = _token()

    update_response = client.post(
        "/api/users/me/password",
        json=_payload(),
        headers=_auth_header(token),
    )
    profile_response = client.get(
        "/api/users/me",
        headers=_auth_header(token),
    )

    assert update_response.status_code == 204
    assert profile_response.status_code == 200
    assert profile_response.json()["id"] == _USER_ID
    assert "password_hash" not in profile_response.text
