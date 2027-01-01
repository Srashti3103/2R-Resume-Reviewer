"""Fixtures are inert unless an integration test explicitly requests them."""

from pathlib import Path

import pytest
from pydantic import SecretStr
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import sessionmaker

from smarthire_backend.core.config import Settings
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.api.routes import auth as auth_routes
from smarthire_backend.services import resume_management, resume_upload

from .support import IntegrationDatabaseConfig, load_integration_config, verify_database_identity


@pytest.fixture(scope="session")
def mysql_integration_config() -> IntegrationDatabaseConfig:
    return load_integration_config()


@pytest.fixture(scope="session")
def mysql_integration_engine(mysql_integration_config: IntegrationDatabaseConfig):
    config = mysql_integration_config
    url = URL.create(
        "mysql+pymysql", username=config.user, password=config.password,
        host=config.host, port=config.port, database=config.database,
        query={"charset": "utf8mb4"},
    )
    engine = create_engine(url, pool_pre_ping=True, echo=False)
    try:
        verify_database_identity(engine, config.expected_database)
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def mysql_integration_settings(mysql_integration_config: IntegrationDatabaseConfig) -> Settings:
    config = mysql_integration_config
    return Settings(
        _env_file=None, environment="development",
        mysql_host=config.host, mysql_port=config.port, mysql_database=config.database,
        mysql_user=config.user, mysql_password=SecretStr(config.password),
        jwt_secret_key=SecretStr(config.jwt_secret),
    )


@pytest.fixture(scope="session")
def mysql_integration_sessions(mysql_integration_engine):
    return sessionmaker(bind=mysql_integration_engine, autoflush=False, expire_on_commit=False)


@pytest.fixture
def mysql_integration_app(
    mysql_integration_settings: Settings,
    mysql_integration_sessions,
    monkeypatch: pytest.MonkeyPatch,
):
    """Create an app wired only to the identity-verified test session factory."""
    application = create_app(mysql_integration_settings)

    def test_database_session():
        session = mysql_integration_sessions()
        try:
            yield session
        finally:
            session.close()

    application.dependency_overrides[get_db] = test_database_session
    monkeypatch.setattr(auth_routes, "get_settings", lambda: mysql_integration_settings)
    yield application
    application.dependency_overrides.clear()


@pytest.fixture
def isolated_resume_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "smarthire-integration-resumes"
    root.mkdir()
    monkeypatch.setattr(resume_upload, "RESUME_STORAGE_DIR", root)
    monkeypatch.setattr(resume_management, "RESUME_STORAGE_DIR", root)
    return root


@pytest.fixture
def synthetic_user_data() -> dict[str, str]:
    return {"email": "synthetic.integration@example.test", "display_name": "Synthetic Integration User", "password": "Synthetic-Test-Password-981!"}
