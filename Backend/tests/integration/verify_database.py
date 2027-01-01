"""Read-only CLI entry point for the integration database identity guard."""

from sqlalchemy import URL, create_engine

from integration.support import load_integration_config, verify_database_identity
from integration.support import UnsafeIntegrationConfiguration


def main() -> int:
    config = load_integration_config()
    if (
        config.host != "127.0.0.1"
        or config.database != "smarthire_test_local"
        or config.expected_database != "smarthire_test_local"
        or config.user != "smarthire_test_user"
    ):
        raise UnsafeIntegrationConfiguration(
            "Identity check requires the configured local smarthire_test_local database and dedicated test user."
        )
    engine = create_engine(
        URL.create(
            "mysql+pymysql",
            username=config.user,
            password=config.password,
            host=config.host,
            port=config.port,
            database=config.database,
            query={"charset": "utf8mb4"},
        ),
        pool_pre_ping=True,
        echo=False,
    )
    try:
        verify_database_identity(engine, "smarthire_test_local")
    finally:
        engine.dispose()
    print("Read-only identity check confirmed smarthire_test_local.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except UnsafeIntegrationConfiguration as error:
        print(f"Database identity verification failed safely: {error}")
        raise SystemExit(1) from None
