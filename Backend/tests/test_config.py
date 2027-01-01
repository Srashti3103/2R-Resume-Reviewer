import pytest
from pydantic import SecretStr, ValidationError

from smarthire_backend.core.config import Settings

_JWT_SECRET = "test-jwt-secret-with-at-least-32-bytes"
_DB_PASSWORD = "test-only-database-password"


def _production_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "environment": "production",
        "jwt_secret_key": SecretStr(_JWT_SECRET),
        "mysql_host": "mysql.example.test",
        "mysql_database": "smarthire_test",
        "mysql_user": "smarthire_app",
        "mysql_password": SecretStr(_DB_PASSWORD),
        "cors_origins": ["https://frontend.example.test"],
        "api_docs_enabled": False,
    }
    values.update(overrides)
    return Settings(**values)


def test_development_defaults_remain_compatible() -> None:
    settings = Settings(_env_file=None)

    assert settings.environment == "development"
    assert settings.cors_origins == ["http://localhost:5173"]
    assert settings.api_docs_enabled is True
    assert settings.jwt_secret_key is None
    assert settings.mysql_host is None


def test_production_rejects_missing_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="SMARTHIRE_JWT_SECRET_KEY"):
        _production_settings(jwt_secret_key=None)


def test_production_rejects_short_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="at least 32 UTF-8 bytes"):
        _production_settings(jwt_secret_key=SecretStr("too-short"))


def test_production_rejects_missing_mysql_configuration() -> None:
    with pytest.raises(ValidationError) as error:
        _production_settings(
            mysql_host=None,
            mysql_database=None,
            mysql_user=None,
            mysql_password=None,
        )

    message = str(error.value)
    assert "SMARTHIRE_MYSQL_HOST" in message
    assert "SMARTHIRE_MYSQL_DATABASE" in message
    assert "SMARTHIRE_MYSQL_USER" in message
    assert "SMARTHIRE_MYSQL_PASSWORD" in message


def test_production_requires_explicit_cors_configuration() -> None:
    with pytest.raises(ValidationError, match="SMARTHIRE_CORS_ORIGINS"):
        Settings(
            _env_file=None,
            environment="production",
            jwt_secret_key=SecretStr(_JWT_SECRET),
            mysql_host="mysql.example.test",
            mysql_database="smarthire_test",
            mysql_user="smarthire_app",
            mysql_password=SecretStr(_DB_PASSWORD),
            api_docs_enabled=False,
        )


def test_production_rejects_wildcard_cors_origin() -> None:
    with pytest.raises(ValidationError, match="must not contain wildcards"):
        _production_settings(cors_origins=["https://frontend.example.test", "*"])


@pytest.mark.parametrize(
    "origin",
    [
        "https://localhost:5173",
        "https://console.localhost",
        "https://127.0.0.1",
        "https://127.9.8.7",
        "https://[::1]",
        "https://[::ffff:127.0.0.1]",
    ],
)
def test_production_rejects_localhost_and_loopback_cors_origins(origin: str) -> None:
    with pytest.raises(ValidationError, match="localhost or loopback"):
        _production_settings(cors_origins=[origin])


@pytest.mark.parametrize("origin", ["http://frontend.example.test", "ftp://frontend.example.test"])
def test_production_rejects_non_https_cors_origins(origin: str) -> None:
    with pytest.raises(ValidationError, match="must use HTTPS"):
        _production_settings(cors_origins=[origin])


def test_production_rejects_enabled_or_implicit_api_documentation() -> None:
    with pytest.raises(ValidationError, match="SMARTHIRE_API_DOCS_ENABLED"):
        _production_settings(api_docs_enabled=True)

    with pytest.raises(ValidationError, match="SMARTHIRE_API_DOCS_ENABLED"):
        Settings(
            _env_file=None,
            environment="production",
            jwt_secret_key=SecretStr(_JWT_SECRET),
            mysql_host="mysql.example.test",
            mysql_database="smarthire_test",
            mysql_user="smarthire_app",
            mysql_password=SecretStr(_DB_PASSWORD),
            cors_origins=["https://frontend.example.test"],
        )


def test_valid_production_configuration_is_accepted() -> None:
    settings = _production_settings()

    assert settings.environment == "production"
    assert settings.cors_origins == ["https://frontend.example.test"]
    assert settings.api_docs_enabled is False


def test_validation_messages_do_not_expose_secret_values() -> None:
    jwt_secret = "private-test-jwt-value-that-is-long-enough"
    database_password = "private-test-db-password"
    with pytest.raises(ValidationError) as error:
        _production_settings(
            jwt_secret_key=SecretStr(jwt_secret),
            mysql_password=SecretStr(database_password),
            cors_origins=["*"],
        )

    message = str(error.value)
    assert jwt_secret not in message
    assert database_password not in message
    assert "mysql+pymysql://" not in message


def test_environment_variables_drive_production_validation(monkeypatch) -> None:
    monkeypatch.setenv("SMARTHIRE_ENVIRONMENT", "production")
    monkeypatch.setenv("SMARTHIRE_JWT_SECRET_KEY", _JWT_SECRET)
    monkeypatch.setenv("SMARTHIRE_MYSQL_HOST", "mysql.example.test")
    monkeypatch.setenv("SMARTHIRE_MYSQL_DATABASE", "smarthire_test")
    monkeypatch.setenv("SMARTHIRE_MYSQL_USER", "smarthire_app")
    monkeypatch.setenv("SMARTHIRE_MYSQL_PASSWORD", _DB_PASSWORD)
    monkeypatch.setenv("SMARTHIRE_CORS_ORIGINS", '["https://frontend.example.test"]')
    monkeypatch.setenv("SMARTHIRE_API_DOCS_ENABLED", "false")

    settings = Settings(_env_file=None)

    assert settings.environment == "production"
    assert settings.cors_origins == ["https://frontend.example.test"]
    assert settings.api_docs_enabled is False
