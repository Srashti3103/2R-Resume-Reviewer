from decimal import Decimal

import pytest
from pydantic import SecretStr
from sqlalchemy import Engine, inspect
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import configure_mappers

from smarthire_backend.core.config import Settings
from smarthire_backend.db.engine import (
    DatabaseConfigurationError,
    build_database_url,
    create_database_engine,
)
from smarthire_backend.db.base import Base
from smarthire_backend import models


def _configured_settings() -> Settings:
    return Settings(
        mysql_host="127.0.0.1",
        mysql_port=3306,
        mysql_database="smarthire_test",
        mysql_user="test_user",
        mysql_password=SecretStr("unit-test-secret"),
    )


def test_database_url_uses_mysql_and_hides_password() -> None:
    url = build_database_url(_configured_settings())

    assert url.drivername == "mysql+pymysql"
    assert url.database == "smarthire_test"
    assert url.query["charset"] == "utf8mb4"
    assert "unit-test-secret" not in url.render_as_string(hide_password=True)


def test_database_configuration_requires_all_mysql_fields() -> None:
    with pytest.raises(DatabaseConfigurationError, match="SMARTHIRE_MYSQL_HOST"):
        settings = Settings(
            _env_file=None,
            mysql_host=None,
            mysql_database=None,
            mysql_user=None,
            mysql_password=None,
        )
        build_database_url(settings)


def test_engine_is_configured_for_mysql_without_connecting() -> None:
    engine = create_database_engine(_configured_settings())
    try:
        assert isinstance(engine, Engine)
        assert engine.dialect.name == "mysql"
        assert engine.url.drivername == "mysql+pymysql"
        assert engine.pool._pre_ping is True
    finally:
        engine.dispose()


def test_all_expected_tables_and_relationships_are_registered() -> None:
    configure_mappers()
    expected = {
        "users", "resumes", "job_descriptions", "skills", "resume_skills",
        "job_required_skills", "analysis_results", "analysis_skill_matches",
    }
    assert set(Base.metadata.tables) == expected
    assert models.Resume.user.property.mapper.class_ is models.User
    assert models.AnalysisResult.resume.property.mapper.class_ is models.Resume
    assert models.AnalysisSkillMatch.skill.property.mapper.class_ is models.Skill


def test_join_tables_have_composite_primary_keys_and_foreign_keys() -> None:
    resume_skills = inspect(models.ResumeSkill).local_table
    assert {column.name for column in resume_skills.primary_key.columns} == {"resume_id", "skill_id"}
    assert len(list(resume_skills.foreign_keys)) == 2

    job_skills = inspect(models.JobRequiredSkill).local_table
    assert {column.name for column in job_skills.primary_key.columns} == {"job_description_id", "skill_id"}


def test_scores_use_fixed_point_decimal() -> None:
    score = Base.metadata.tables["analysis_results"].c.match_score
    assert str(score.type) == "NUMERIC(5, 2)"
    assert isinstance(Decimal("82.50"), Decimal)


def test_resume_extracted_text_is_nullable_mediumtext() -> None:
    extracted_text = inspect(models.Resume).local_table.c.extracted_text

    assert isinstance(extracted_text.type, mysql.MEDIUMTEXT)
    assert extracted_text.nullable is True
