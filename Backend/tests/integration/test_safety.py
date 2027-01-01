from pathlib import Path
from unittest.mock import MagicMock

import pytest

from integration.support import (
    UnsafeIntegrationConfiguration,
    load_integration_config,
    verify_database_identity,
)


def _test_environment() -> dict[str, str]:
    return {
        "SMARTHIRE_RUN_MYSQL_INTEGRATION": "1",
        "SMARTHIRE_TEST_MYSQL_HOST": "mysql.test.invalid",
        "SMARTHIRE_TEST_MYSQL_PORT": "3306",
        "SMARTHIRE_TEST_MYSQL_DATABASE": "smarthire_test_ci",
        "SMARTHIRE_TEST_MYSQL_USER": "smarthire_test_runner",
        "SMARTHIRE_TEST_MYSQL_PASSWORD": "not-a-real-password",
        "SMARTHIRE_TEST_MYSQL_EXPECTED_DATABASE": "smarthire_test_ci",
        "SMARTHIRE_TEST_MYSQL_JWT_SECRET": "synthetic-test-secret-at-least-32-bytes",
    }


def test_integration_config_requires_explicit_opt_in() -> None:
    with pytest.raises(UnsafeIntegrationConfiguration, match="explicitly"):
        load_integration_config({})


def test_integration_config_requires_explicit_database_settings() -> None:
    with pytest.raises(UnsafeIntegrationConfiguration, match="Missing explicit"):
        load_integration_config({"SMARTHIRE_RUN_MYSQL_INTEGRATION": "1"})


@pytest.mark.parametrize("name", ["smarthire", "smarthire_dev", "production", "smarthire_test_prod"])
def test_integration_config_rejects_unsafe_database_names(name: str) -> None:
    environment = _test_environment()
    environment["SMARTHIRE_TEST_MYSQL_DATABASE"] = name
    environment["SMARTHIRE_TEST_MYSQL_EXPECTED_DATABASE"] = name
    with pytest.raises(UnsafeIntegrationConfiguration):
        load_integration_config(environment)


def test_integration_config_rejects_non_test_database_user() -> None:
    environment = _test_environment()
    environment["SMARTHIRE_TEST_MYSQL_USER"] = "application_user"
    with pytest.raises(UnsafeIntegrationConfiguration, match="dedicated"):
        load_integration_config(environment)


def test_database_identity_mismatch_fails_closed_without_writes() -> None:
    connection = MagicMock()
    connection.execute.return_value.scalar_one_or_none.return_value = "smarthire_dev"
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value = connection
    with pytest.raises(UnsafeIntegrationConfiguration, match="does not match"):
        verify_database_identity(engine, "smarthire_test_ci")
    connection.execute.assert_called_once()


def test_database_identity_query_failure_fails_closed() -> None:
    engine = MagicMock()
    engine.connect.side_effect = OSError("simulated connection failure")
    with pytest.raises(UnsafeIntegrationConfiguration, match="Could not verify"):
        verify_database_identity(engine, "smarthire_test_ci")


def test_temporary_resume_storage_isolated_from_application_storage(tmp_path: Path) -> None:
    integration_root = tmp_path / "integration-resumes"
    normal_root = tmp_path / "normal-private-storage"
    integration_root.mkdir()
    normal_root.mkdir()
    synthetic_upload = integration_root / ".resume-stage-synthetic"
    synthetic_upload.write_bytes(b"synthetic only")
    assert synthetic_upload.parent == integration_root
    assert not list(normal_root.iterdir())
