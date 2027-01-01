"""Fail-closed helpers for opt-in MySQL integration tests.

Importing this module never reads the application .env file and never connects.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
import re

from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

_OPT_IN = "SMARTHIRE_RUN_MYSQL_INTEGRATION"
_TEST_PREFIX = "SMARTHIRE_TEST_MYSQL_"
_DB_NAME = re.compile(r"smarthire_test_[a-z0-9_]{1,40}\Z")
_DB_USER = re.compile(r"smarthire_test_[a-z0-9_]{1,32}\Z")


class UnsafeIntegrationConfiguration(RuntimeError):
    """Test database configuration was absent or not demonstrably isolated."""


@dataclass(frozen=True)
class IntegrationDatabaseConfig:
    host: str
    port: int
    database: str
    user: str
    password: str = field(repr=False)
    expected_database: str
    jwt_secret: str = field(repr=False)


def _safe_connection_failure(error: Exception) -> str:
    """Map driver errors to fixed messages without rendering driver details."""
    original = getattr(error, "orig", error)
    arguments = getattr(original, "args", ())
    code = arguments[0] if arguments and isinstance(arguments[0], int) else None
    if code in {1045, 1044}:
        return "MySQL authentication or database access was rejected; check the dedicated test user grants."
    if code == 1049:
        return "The configured test database was not found; check the dedicated test database name."
    if code == 2005:
        return "The configured MySQL host could not be resolved."
    if code in {2002, 2003, 2006, 2013}:
        return "MySQL connection failed; check the local service and configured test port."
    if isinstance(error, (ValueError, TypeError)):
        return "MySQL connection configuration is malformed."
    if isinstance(error, SQLAlchemyError):
        return "MySQL connection or identity query failed; verify the test database configuration."
    return "Could not verify integration database identity; refusing to continue."


def load_integration_config(environ: dict[str, str] | None = None) -> IntegrationDatabaseConfig:
    """Read only explicit test variables; never fall back to application settings."""
    values = os.environ if environ is None else environ
    if values.get(_OPT_IN) != "1":
        raise UnsafeIntegrationConfiguration(
            f"Set {_OPT_IN}=1 explicitly to enable MySQL integration tests."
        )

    required_names = (
        "HOST", "PORT", "DATABASE", "USER", "PASSWORD", "EXPECTED_DATABASE", "JWT_SECRET"
    )
    missing = [f"{_TEST_PREFIX}{name}" for name in required_names if not values.get(f"{_TEST_PREFIX}{name}")]
    if missing:
        raise UnsafeIntegrationConfiguration(
            "Missing explicit integration settings: " + ", ".join(missing)
        )

    database = values[f"{_TEST_PREFIX}DATABASE"]
    expected = values[f"{_TEST_PREFIX}EXPECTED_DATABASE"]
    user = values[f"{_TEST_PREFIX}USER"]
    if not _DB_NAME.fullmatch(database) or database != expected:
        raise UnsafeIntegrationConfiguration(
            "Test database and expected database must exactly match the smarthire_test_<suffix> pattern."
        )
    if not _DB_USER.fullmatch(user):
        raise UnsafeIntegrationConfiguration(
            "Integration tests require a dedicated smarthire_test_<suffix> database user."
        )
    if any(marker in database for marker in ("prod", "development", "dev_")):
        raise UnsafeIntegrationConfiguration("Unsafe database name for integration tests.")
    try:
        port = int(values[f"{_TEST_PREFIX}PORT"])
    except ValueError:
        raise UnsafeIntegrationConfiguration("Integration database port is invalid.") from None
    if not 1 <= port <= 65535:
        raise UnsafeIntegrationConfiguration("Integration database port is invalid.")
    host = values[f"{_TEST_PREFIX}HOST"]
    if not host or host != host.strip() or any(character.isspace() for character in host):
        raise UnsafeIntegrationConfiguration("Integration database host is invalid.")
    secret = values[f"{_TEST_PREFIX}JWT_SECRET"]
    if len(secret.encode("utf-8")) < 32:
        raise UnsafeIntegrationConfiguration("Integration JWT secret must contain at least 32 UTF-8 bytes.")
    return IntegrationDatabaseConfig(
        host=host,
        port=port,
        database=database,
        user=user,
        password=values[f"{_TEST_PREFIX}PASSWORD"],
        expected_database=expected,
        jwt_secret=secret,
    )


def verify_database_identity(engine: Engine, expected_database: str) -> None:
    """Perform a read-only identity query and fail closed on any uncertainty."""
    try:
        with engine.connect() as connection:
            actual_database = connection.execute(text("SELECT DATABASE()")).scalar_one_or_none()
    except Exception as error:
        raise UnsafeIntegrationConfiguration(_safe_connection_failure(error)) from None
    if actual_database != expected_database:
        raise UnsafeIntegrationConfiguration(
            "Connected database does not match the explicitly expected test database."
        )
