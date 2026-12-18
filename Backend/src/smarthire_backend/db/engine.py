from functools import lru_cache

from sqlalchemy import Engine, URL, create_engine

from smarthire_backend.core.config import Settings, get_settings


class DatabaseConfigurationError(RuntimeError):
    """Raised when required MySQL settings have not been supplied."""


def build_database_url(settings: Settings) -> URL:
    required = {
        "SMARTHIRE_MYSQL_HOST": settings.mysql_host,
        "SMARTHIRE_MYSQL_DATABASE": settings.mysql_database,
        "SMARTHIRE_MYSQL_USER": settings.mysql_user,
        "SMARTHIRE_MYSQL_PASSWORD": settings.mysql_password,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise DatabaseConfigurationError(
            "Missing required MySQL configuration: " + ", ".join(missing)
        )

    assert settings.mysql_password is not None
    return URL.create(
        "mysql+pymysql",
        username=settings.mysql_user,
        password=settings.mysql_password.get_secret_value(),
        host=settings.mysql_host,
        port=settings.mysql_port,
        database=settings.mysql_database,
        query={"charset": "utf8mb4"},
    )


def create_database_engine(settings: Settings) -> Engine:
    """Create a MySQL engine without connecting until it is first used."""
    return create_engine(
        build_database_url(settings),
        pool_pre_ping=True,
        pool_recycle=1800,
        echo=False,
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return the process-wide engine; no network connection occurs here."""
    return create_database_engine(get_settings())
