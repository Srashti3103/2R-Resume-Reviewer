from datetime import datetime, timezone
from decimal import Decimal
import secrets
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pytest
from sqlalchemy.orm import Session
from sqlalchemy.dialects import mysql

from smarthire_backend.core import security
from smarthire_backend.core.config import Settings
from smarthire_backend.core.security import create_access_token
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.models.entities import (
    AnalysisSkillMatch,
    AnalysisResult,
    AnalysisSkillMatch,
    JobDescription,
    MatchCategory,
    Resume,
    Skill,
    User,
)
from smarthire_backend.services import resume_job_matching as matching

_SECRET = secrets.token_urlsafe(48)
_USER_ID = 73
_NOW = datetime(2026, 3, 1, tzinfo=timezone.utc)


def _settings() -> Settings:
    return Settings(_env_file=None, cors_origins=["http://localhost:5173"], jwt_secret_key=SecretStr(_SECRET))


def _auth_header() -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(str(_USER_ID), settings=_settings())}"}


def _skill(skill_id: int, name: str | None = None) -> Skill:
    display_name = name or f"Skill {skill_id}"
    return Skill(id=skill_id, name=display_name, normalized_name=display_name.casefold())


def _matching_session(resume_skills: list[Skill], required_skills: list[Skill]) -> MagicMock:
    session = MagicMock(spec=Session)
    session.scalar.side_effect = [Resume(id=10, user_id=_USER_ID), JobDescription(id=20, user_id=_USER_ID)]
    session.scalars.side_effect = [
        MagicMock(all=MagicMock(return_value=resume_skills)),
        MagicMock(all=MagicMock(return_value=required_skills)),
    ]

    def flush() -> None:
        for item in session.add.call_args_list:
            value = item.args[0]
            if isinstance(value, AnalysisResult) and value.id is None:
                value.id = 900 + session.commit.call_count
                value.created_at = _NOW

    session.flush.side_effect = flush
    return session


@pytest.mark.parametrize(
    ("resume_ids", "required_ids", "score", "matched_ids", "missing_ids"),
    [
        ([1, 2], [1, 2], "100.00", [1, 2], []),
        ([8], [1, 2], "0.00", [], [1, 2]),
        ([1], [1, 2], "50.00", [1], [2]),
        ([1, 2, 99], [1, 2], "100.00", [1, 2], []),
        ([], [1, 2, 3], "0.00", [], [1, 2, 3]),
        ([1], [1, 2, 3], "33.33", [1], [2, 3]),
    ],
    ids=["full-match", "zero-match", "partial-match", "extra-resume-skills", "empty-resume", "decimal-rounding"],
)
def test_matching_score_and_persisted_categories(
    resume_ids: list[int],
    required_ids: list[int],
    score: str,
    matched_ids: list[int],
    missing_ids: list[int],
) -> None:
    session = _matching_session([_skill(i) for i in resume_ids], [_skill(i) for i in required_ids])

    result = matching.create_resume_job_analysis(
        session, user_id=_USER_ID, resume_id=10, job_description_id=20
    )

    assert result.match_score == Decimal(score)
    assert [item.id for item in result._matched_skills] == matched_ids
    assert [item.id for item in result._missing_skills] == missing_ids
    persisted = session.add_all.call_args_list[0].args[0]
    assert len(persisted) == len(required_ids)
    assert all(isinstance(item, AnalysisSkillMatch) for item in persisted)
    assert {item.skill_id for item in persisted if item.category is MatchCategory.MATCHED} == set(matched_ids)
    assert {item.skill_id for item in persisted if item.category is MatchCategory.MISSING} == set(missing_ids)
    assert all(item.confidence is None and item.evidence is None for item in persisted)
    session.commit.assert_called_once()


def test_empty_required_skills_returns_before_writing() -> None:
    session = _matching_session([_skill(1)], [])

    with pytest.raises(matching.NoRequiredSkills):
        matching.create_resume_job_analysis(session, user_id=_USER_ID, resume_id=10, job_description_id=20)

    session.add.assert_not_called()
    session.commit.assert_not_called()


@pytest.mark.parametrize("missing_resource", ["resume", "job"])
def test_missing_or_foreign_resource_is_hidden(missing_resource: str) -> None:
    session = MagicMock(spec=Session)
    session.scalar.side_effect = [None, JobDescription(id=20)] if missing_resource == "resume" else [Resume(id=10), None]

    with pytest.raises(matching.MatchingResourceNotFound):
        matching.create_resume_job_analysis(session, user_id=_USER_ID, resume_id=10, job_description_id=20)

    session.add.assert_not_called()


def test_both_resource_queries_are_scoped_to_authenticated_owner() -> None:
    session = _matching_session([_skill(1)], [_skill(1)])

    matching.create_resume_job_analysis(session, user_id=_USER_ID, resume_id=10, job_description_id=20)

    resume_statement, job_statement = [call.args[0] for call in session.scalar.call_args_list]
    assert "resumes.user_id" in str(resume_statement)
    assert "job_descriptions.user_id" in str(job_statement)


def test_persistence_failure_rolls_back_everything() -> None:
    session = _matching_session([_skill(1)], [_skill(1), _skill(2)])
    session.add_all.side_effect = RuntimeError("database detail")

    with pytest.raises(matching.MatchingPersistenceError):
        matching.create_resume_job_analysis(session, user_id=_USER_ID, resume_id=10, job_description_id=20)

    session.rollback.assert_called_once()
    session.commit.assert_not_called()


def test_repeated_matching_calls_append_separate_analysis_rows() -> None:
    session = _matching_session([_skill(1)], [_skill(1)])

    first = matching.create_resume_job_analysis(session, user_id=_USER_ID, resume_id=10, job_description_id=20)
    session.scalar.side_effect = [Resume(id=10), JobDescription(id=20)]
    session.scalars.side_effect = [
        MagicMock(all=MagicMock(return_value=[_skill(1)])),
        MagicMock(all=MagicMock(return_value=[_skill(1)])),
    ]
    second = matching.create_resume_job_analysis(session, user_id=_USER_ID, resume_id=10, job_description_id=20)

    result_adds = [call.args[0] for call in session.add.call_args_list if isinstance(call.args[0], AnalysisResult)]
    assert len(result_adds) == 2
    assert first is not second
    assert session.commit.call_count == 2


@pytest.fixture
def api_session(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    session = MagicMock(spec=Session)
    session.get.return_value = User(id=_USER_ID, email="person@example.com", password_hash="test-hash")
    monkeypatch.setattr(security, "get_settings", _settings)
    return session


@pytest.fixture
def client(api_session: MagicMock) -> TestClient:
    app = create_app(_settings())
    app.dependency_overrides[get_db] = lambda: api_session
    return TestClient(app, raise_server_exceptions=False)


def test_api_serializes_response_without_private_resume_fields(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = AnalysisResult(
        id=901,
        resume_id=10,
        job_description_id=20,
        match_score=Decimal("50.00"),
        created_at=_NOW,
    )
    result._matched_skills = [_skill(1, "Python")]
    result._missing_skills = [_skill(2, "Docker")]
    result._matched_skill_count = 1
    result._required_skill_count = 2
    from smarthire_backend.api.routes import analyses

    monkeypatch.setattr(analyses, "create_resume_job_analysis", lambda *args, **kwargs: result)

    response = client.post("/api/analyses", headers=_auth_header(), json={"resume_id": 10, "job_description_id": 20})

    assert response.status_code == 201
    assert response.json() == {
        "id": 901,
        "resume_id": 10,
        "job_description_id": 20,
        "match_score": "50.00",
        "matched_skill_count": 1,
        "required_skill_count": 2,
        "matched_skills": [{"skill_id": 1, "name": "Python", "category": "matched"}],
        "missing_skills": [{"skill_id": 2, "name": "Docker", "category": "missing"}],
        "created_at": "2026-03-01T00:00:00Z",
    }
    assert "storage_key" not in response.text
    assert "extracted_text" not in response.text


@pytest.mark.parametrize("payload", [{}, {"resume_id": 0, "job_description_id": 1}, {"resume_id": 1, "job_description_id": -1}])
def test_api_rejects_invalid_resource_ids(client: TestClient, api_session: MagicMock, payload: dict[str, int]) -> None:
    response = client.post("/api/analyses", headers=_auth_header(), json=payload)
    assert response.status_code == 422
    api_session.scalar.assert_not_called()


def test_api_requires_authentication(client: TestClient, api_session: MagicMock) -> None:
    response = client.post("/api/analyses", json={"resume_id": 10, "job_description_id": 20})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    api_session.scalar.assert_not_called()


def test_api_maps_missing_and_foreign_resources_to_same_404(
    client: TestClient, api_session: MagicMock
) -> None:
    api_session.scalar.side_effect = [None, JobDescription(id=20)]
    response = client.post("/api/analyses", headers=_auth_header(), json={"resume_id": 10, "job_description_id": 20})
    assert response.status_code == 404
    assert response.json() == {"detail": "Resume or job description not found."}


def test_api_returns_422_when_job_has_no_recognized_skills(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from smarthire_backend.api.routes import analyses

    def no_skills(*args, **kwargs):
        raise matching.NoRequiredSkills

    monkeypatch.setattr(analyses, "create_resume_job_analysis", no_skills)
    response = client.post("/api/analyses", headers=_auth_header(), json={"resume_id": 10, "job_description_id": 20})

    assert response.status_code == 422
    assert response.json() == {"detail": "The job description has no recognized required skills."}


def _history_result(analysis_id: int, *, created_at: datetime = _NOW) -> AnalysisResult:
    return AnalysisResult(
        id=analysis_id,
        resume_id=10 + analysis_id,
        job_description_id=20 + analysis_id,
        match_score=Decimal("75.00"),
        created_at=created_at,
    )


def test_history_serializes_safe_resource_labels_and_returns_empty_list(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from smarthire_backend.api.routes import analyses

    monkeypatch.setattr(analyses, "list_user_analyses", lambda *args, **kwargs: [(_history_result(9), "cv.pdf", "Engineer")])
    response = client.get("/api/analyses", headers=_auth_header())
    assert response.status_code == 200
    assert response.json() == [{
        "id": 9,
        "resume_id": 19,
        "job_description_id": 29,
        "match_score": "75.00",
        "created_at": "2026-03-01T00:00:00Z",
        "resume_filename": "cv.pdf",
        "job_title": "Engineer",
    }]
    assert "extracted_text" not in response.text
    assert "storage_key" not in response.text
    assert '"description":' not in response.text

    monkeypatch.setattr(analyses, "list_user_analyses", lambda *args, **kwargs: [])
    empty = client.get("/api/analyses", headers=_auth_header())
    assert empty.status_code == 200
    assert empty.json() == []


def test_history_passes_pagination_and_service_query_has_owner_filters_and_ordering() -> None:
    session = MagicMock(spec=Session)
    session.execute.return_value.all.return_value = []

    matching.list_user_analyses(session, user_id=_USER_ID, limit=37, offset=11)

    statement = session.execute.call_args.args[0]
    compiled = statement.compile(dialect=mysql.dialect())
    sql = str(compiled)
    assert "resumes.user_id" in sql
    assert "job_descriptions.user_id" in sql
    assert statement._limit_clause.value == 37
    assert statement._offset_clause.value == 11
    assert [clause.modifier.__name__ for clause in statement._order_by_clauses] == ["desc_op", "desc_op"]
    assert "analysis_results.created_at" in sql
    assert "analysis_results.id" in sql


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_history_rejects_invalid_pagination(client: TestClient, api_session: MagicMock, query: str) -> None:
    response = client.get(f"/api/analyses?{query}", headers=_auth_header())
    assert response.status_code == 422
    api_session.execute.assert_not_called()


def test_history_requires_authentication(client: TestClient, api_session: MagicMock) -> None:
    response = client.get("/api/analyses")
    assert response.status_code == 401
    api_session.execute.assert_not_called()


def test_detail_serializes_persisted_classifications_without_private_data(
    client: TestClient, api_session: MagicMock
) -> None:
    from smarthire_backend.models.entities import MatchCategory

    result = AnalysisResult(
        id=901,
        resume_id=10,
        job_description_id=20,
        match_score=Decimal("50.00"),
        summary="Matched 1 of 2 required skills (50.00%).",
        created_at=_NOW,
        updated_at=_NOW,
    )
    result.skill_matches = [
        AnalysisSkillMatch(
            analysis_result_id=901,
            skill_id=1,
            category=MatchCategory.MATCHED,
            skill=_skill(1, "Python"),
        ),
        AnalysisSkillMatch(
            analysis_result_id=901,
            skill_id=2,
            category=MatchCategory.MISSING,
            skill=_skill(2, "Docker"),
        ),
    ]
    api_session.scalar.return_value = result

    response = client.get("/api/analyses/901", headers=_auth_header())

    assert response.status_code == 200
    assert response.json() == {
        "id": 901,
        "resume_id": 10,
        "job_description_id": 20,
        "match_score": "50.00",
        "summary": "Matched 1 of 2 required skills (50.00%).",
        "matched_skill_count": 1,
        "required_skill_count": 2,
        "matched_skills": [{"skill_id": 1, "name": "Python", "category": "matched"}],
        "missing_skills": [{"skill_id": 2, "name": "Docker", "category": "missing"}],
        "created_at": "2026-03-01T00:00:00Z",
        "updated_at": "2026-03-01T00:00:00Z",
    }
    assert "extracted_text" not in response.text
    assert "storage_key" not in response.text
    assert '"description":' not in response.text


def test_detail_query_checks_both_owners_and_eager_loads_skills() -> None:
    session = MagicMock(spec=Session)
    session.scalar.return_value = None

    assert matching.get_user_analysis(session, user_id=_USER_ID, analysis_id=901) is None

    statement = session.scalar.call_args.args[0]
    compiled = statement.compile(dialect=mysql.dialect())
    assert "resumes.user_id" in str(compiled)
    assert "job_descriptions.user_id" in str(compiled)
    assert statement._with_options


@pytest.mark.parametrize("analysis_id", ["0", "-1"])
def test_detail_rejects_invalid_analysis_id(
    client: TestClient, api_session: MagicMock, analysis_id: str
) -> None:
    response = client.get(f"/api/analyses/{analysis_id}", headers=_auth_header())
    assert response.status_code == 422
    api_session.scalar.assert_not_called()


def test_detail_requires_authentication(client: TestClient, api_session: MagicMock) -> None:
    response = client.get("/api/analyses/901")
    assert response.status_code == 401
    api_session.scalar.assert_not_called()


def test_detail_returns_same_404_for_missing_or_foreign_analysis(
    client: TestClient, api_session: MagicMock
) -> None:
    api_session.scalar.return_value = None
    response = client.get("/api/analyses/901", headers=_auth_header())
    assert response.status_code == 404
    assert response.json() == {"detail": "Analysis not found."}
