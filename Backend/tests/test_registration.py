from datetime import datetime
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pymysql.err import IntegrityError as MySQLIntegrityError
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from smarthire_backend.core.security import verify_password
from smarthire_backend.core.config import Settings
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.models.entities import User


@pytest.fixture
def session_mock() -> MagicMock:
    return MagicMock(spec=Session)


@pytest.fixture
def test_app() -> FastAPI:
    return create_app(
        Settings(_env_file=None, cors_origins=["http://localhost:5173"])
    )


@pytest.fixture
def client(test_app: FastAPI, session_mock: MagicMock) -> TestClient:
    test_app.dependency_overrides[get_db] = lambda: session_mock
    with TestClient(test_app, raise_server_exceptions=False) as test_client:
        yield test_client
    test_app.dependency_overrides.pop(get_db, None)


def _refresh_with_test_values(user: User) -> None:
    user.id = 42
    user.created_at = datetime(2026, 1, 1, 12, 0, 0)
    user.updated_at = user.created_at


def test_successful_registration_stores_argon2_hash_and_returns_public_fields(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.scalar.return_value = None
    session_mock.refresh.side_effect = _refresh_with_test_values

    response = client.post(
        "/api/auth/register",
        json={"email": "Person@Example.com", "password": "a long test password", "display_name": "Person"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "id": 42,
        "email": "person@example.com",
        "display_name": "Person",
        "created_at": "2026-01-01T12:00:00",
    }
    assert "password" not in body
    assert "password_hash" not in body
    created_user = session_mock.add.call_args.args[0]
    assert isinstance(created_user, User)
    assert created_user.password_hash.startswith("$argon2id$")
    assert verify_password("a long test password", created_user.password_hash)
    assert created_user.password_hash != "a long test password"
    session_mock.commit.assert_called_once()


def test_email_is_normalized_before_lookup_and_insert(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.scalar.return_value = None
    session_mock.refresh.side_effect = _refresh_with_test_values

    response = client.post(
        "/api/auth/register",
        json={"email": "  Person@Example.com  ", "password": "a long test password"},
    )

    assert response.status_code == 201
    assert session_mock.add.call_args.args[0].email == "person@example.com"


def test_duplicate_email_is_rejected_before_insert(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.scalar.return_value = 42

    response = client.post(
        "/api/auth/register",
        json={"email": "person@example.com", "password": "a long test password"},
    )

    assert response.status_code == 409
    session_mock.add.assert_not_called()
    session_mock.rollback.assert_called_once()


def test_database_email_unique_violation_maps_to_conflict(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.scalar.return_value = None
    session_mock.flush.side_effect = IntegrityError(
        "INSERT users",
        {},
        MySQLIntegrityError(1062, "Duplicate entry for key 'email'"),
    )

    response = client.post(
        "/api/auth/register",
        json={"email": "person@example.com", "password": "a long test password"},
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "An account with this email already exists"}
    session_mock.rollback.assert_called_once()


def test_non_email_integrity_error_is_not_misclassified_as_duplicate(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.scalar.return_value = None
    session_mock.flush.side_effect = IntegrityError(
        "INSERT users", {}, MySQLIntegrityError(1062, "Duplicate entry for key 'PRIMARY'")
    )

    response = client.post(
        "/api/auth/register",
        json={"email": "person@example.com", "password": "a long test password"},
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Registration could not be completed"}
    session_mock.rollback.assert_called_once()


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "not-an-email", "password": "a long test password"},
        {"email": "person@example.com", "password": "short"},
        {"email": "person@example.com", "password": "x" * 129},
        {"email": "person@example.com", "password": "a long test password", "display_name": "x" * 161},
    ],
    ids=["invalid-email", "short-password", "long-password", "long-display-name"],
)
def test_invalid_registration_input_returns_422(
    client: TestClient, session_mock: MagicMock, payload: dict[str, str]
) -> None:
    response = client.post("/api/auth/register", json=payload)

    assert response.status_code == 422
    session_mock.add.assert_not_called()


def test_password_is_not_echoed_in_validation_errors(client: TestClient) -> None:
    test_value = "abc123"

    response = client.post(
        "/api/auth/register",
        json={"email": "person@example.com", "password": test_value},
    )

    assert response.status_code == 422
    assert test_value not in response.text


def test_unexpected_database_error_is_generic_and_rolls_back(
    client: TestClient, session_mock: MagicMock
) -> None:
    session_mock.scalar.side_effect = OperationalError(
        "SELECT users", {}, Exception("internal database diagnostic")
    )

    response = client.post(
        "/api/auth/register",
        json={"email": "person@example.com", "password": "a long test password"},
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Registration could not be completed"}
    assert "internal database diagnostic" not in response.text
    session_mock.rollback.assert_called_once()


def test_registration_cors_preflight_allows_only_expected_json_post(test_app: FastAPI) -> None:
    response = TestClient(test_app).options(
        "/api/auth/register",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "content-type" in response.headers["access-control-allow-headers"].lower()
    assert "access-control-allow-credentials" not in response.headers
