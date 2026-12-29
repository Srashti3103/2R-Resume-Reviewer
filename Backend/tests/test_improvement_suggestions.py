from datetime import datetime, timezone
from decimal import Decimal
import secrets
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pytest
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from smarthire_backend.core import security
from smarthire_backend.core.config import Settings
from smarthire_backend.core.security import create_access_token
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.models.entities import (
    AnalysisResult,
    AnalysisSkillMatch,
    JobDescription,
    MatchCategory,
    Resume,
    Skill,
    User,
)
from smarthire_backend.services import resume_improvement as improvement

_USER_ID = 73
_ANALYSIS_ID = 901
_SECRET = secrets.token_urlsafe(48)
_NOW = datetime(2026, 3, 1, tzinfo=timezone.utc)


def _settings() -> Settings:
    return Settings(_env_file=None, cors_origins=["http://localhost:5173"], jwt_secret_key=SecretStr(_SECRET))


def _auth_header() -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(str(_USER_ID), settings=_settings())}"}


def _skill(skill_id: int, name: str) -> Skill:
    return Skill(id=skill_id, name=name, normalized_name=name.casefold())


def _analysis(
    *,
    resume_text: str | None,
    matches: list[AnalysisSkillMatch] | None = None,
    job_text: str = "PRIVATE_JOB_DESCRIPTION_SENTINEL",
) -> AnalysisResult:
    result = AnalysisResult(
        id=_ANALYSIS_ID,
        resume_id=10,
        job_description_id=20,
        match_score=Decimal("50.00"),
        created_at=_NOW,
        updated_at=_NOW,
    )
    result.resume = Resume(id=10, user_id=_USER_ID, extracted_text=resume_text)
    result.job_description = JobDescription(
        id=20, user_id=_USER_ID, title="Backend Engineer", description=job_text
    )
    result.skill_matches = matches or []
    return result


def _match(skill_id: int, name: str, category: MatchCategory) -> AnalysisSkillMatch:
    return AnalysisSkillMatch(
        analysis_result_id=_ANALYSIS_ID,
        skill_id=skill_id,
        category=category,
        skill=_skill(skill_id, name),
    )


def test_only_saved_missing_skills_get_curated_learning_recommendations() -> None:
    session = MagicMock(spec=Session)
    session.scalar.return_value = _analysis(
        resume_text="Built API endpoints using Python.",
        matches=[
            _match(1, "Docker", MatchCategory.MISSING),
            _match(2, "Python", MatchCategory.MATCHED),
            _match(3, "Kubernetes", MatchCategory.RELATED),
        ],
        job_text="Docker is required. PRIVATE_JOB_DESCRIPTION_SENTINEL",
    )

    response = improvement.generate_improvement_suggestions(
        session, user_id=_USER_ID, analysis_id=_ANALYSIS_ID
    )

    assert len(response.missing_skill_suggestions) == 1
    suggestion = response.missing_skill_suggestions[0]
    assert suggestion.skill_id == 1
    assert suggestion.skill_name == "Docker"
    assert suggestion.status == "missing_from_resume"
    assert "required skill in this saved job analysis" in suggestion.job_relevance
    assert suggestion.learning_recommendations
    assert all("practice" in action.lower() or "learn" in action.lower() for action in suggestion.learning_recommendations)
    assert "missing from this resume" in suggestion.resume_claim_guidance
    assert "does not mean it is an existing qualification" in suggestion.resume_claim_guidance
    assert response.score_context == "Required-skill comparison only; not an official ATS score."


@pytest.mark.parametrize(
    ("text", "expected_code"),
    [
        ("Worked on internal APIs.", "vague_phrase"),
        ("I am a hard worker and team player.", "generic_claim"),
        ("Backend systems across several internal teams.", "unclear_action"),
        ("Built an API and...", "possibly_truncated"),
        ("Built a useful application. " + "A" * 300, "unusually_long"),
    ],
)
def test_statement_heuristics_return_source_reason_and_safe_guidance(
    text: str, expected_code: str
) -> None:
    suggestions, truncated = improvement.identify_statement_suggestions(text)

    assert len(suggestions) == 1
    assert suggestions[0].issue_code == expected_code
    assert suggestions[0].label == "possible_clarity_issue"
    assert suggestions[0].source_excerpt.startswith(text[:30])
    assert suggestions[0].explanation
    assert suggestions[0].improvement_guidance
    assert suggestions[0].suggested_rewrite is None
    assert truncated is False


def test_clear_statement_and_section_heading_are_not_flagged() -> None:
    text = "Experience\nBuilt and tested Python API endpoints for internal reporting.\nSkills"
    suggestions, truncated = improvement.identify_statement_suggestions(text)
    assert suggestions == []
    assert truncated is False


def test_education_and_certification_entries_are_excluded_until_next_section() -> None:
    text = (
        "EDUCATION:\n"
        "Bachelor of Science in Computer Science\n"
        "North Valley University\n"
        "GPA: 3.9\n"
        "CERTIFICATIONS\n"
        "AWS Certified Cloud Practitioner\n"
        "PROJECTS\n"
        "Backend systems across several internal teams."
    )

    suggestions, truncated = improvement.identify_statement_suggestions(text)

    assert [item.source_excerpt for item in suggestions] == [
        "Backend systems across several internal teams."
    ]
    assert suggestions[0].issue_code == "unclear_action"
    assert truncated is False


def test_clear_action_oriented_project_bullets_are_not_flagged() -> None:
    text = (
        "Projects\n"
        "- Launched and documented an internal API for reporting workflows.\n"
        "- Debugged and resolved request validation failures."
    )

    suggestions, truncated = improvement.identify_statement_suggestions(text)

    assert suggestions == []
    assert truncated is False


def test_duplicate_clarity_lines_return_only_one_suggestion() -> None:
    text = (
        "Projects\n"
        "Backend systems across several teams.\n"
        "  backend   systems across several teams.  \n"
        "Built and tested an API."
    )

    suggestions, truncated = improvement.identify_statement_suggestions(text)

    assert len(suggestions) == 1
    assert suggestions[0].source_excerpt == "Backend systems across several teams."
    assert suggestions[0].issue_code == "unclear_action"
    assert truncated is False


@pytest.mark.parametrize("text", [None, "", "  \n\t "])
def test_empty_resume_text_returns_no_statement_suggestions(text: str | None) -> None:
    suggestions, truncated = improvement.identify_statement_suggestions(text)
    assert suggestions == []
    assert truncated is False


def test_long_text_scan_and_excerpt_are_bounded() -> None:
    text = "Worked on API.\n" + ("X" * 110_000)
    suggestions, truncated = improvement.identify_statement_suggestions(text)

    assert truncated is True
    assert len(suggestions) <= improvement.MAX_SUGGESTIONS
    assert all(len(item.source_excerpt) <= improvement.MAX_EXCERPT_CHARACTERS for item in suggestions)
    assert all(item.suggested_rewrite is None for item in suggestions)


def test_statement_scan_is_deterministic() -> None:
    text = "Worked on internal APIs.\nI am a hard worker."
    first, first_truncated = improvement.identify_statement_suggestions(text)
    second, second_truncated = improvement.identify_statement_suggestions(text)
    assert [item.model_dump() for item in first] == [item.model_dump() for item in second]
    assert first_truncated == second_truncated


def test_all_statement_rewrites_remain_null_without_verified_evidence() -> None:
    suggestions, _ = improvement.identify_statement_suggestions(
        "Responsible for platform improvements and delivery."
    )
    assert suggestions
    assert all(item.suggested_rewrite is None for item in suggestions)


def test_analysis_query_scopes_through_both_owners_and_loads_required_fields() -> None:
    session = MagicMock(spec=Session)
    session.scalar.return_value = None

    with pytest.raises(improvement.ImprovementAnalysisNotFound):
        improvement.generate_improvement_suggestions(session, user_id=_USER_ID, analysis_id=_ANALYSIS_ID)

    statement = session.scalar.call_args.args[0]
    sql = str(statement.compile(dialect=mysql.dialect()))
    assert "resumes.user_id" in sql
    assert "job_descriptions.user_id" in sql
    assert statement._with_options


def test_service_maps_database_errors_without_leaking_details() -> None:
    session = MagicMock(spec=Session)
    session.scalar.side_effect = OperationalError("SELECT", {}, Exception("private db detail"))

    with pytest.raises(improvement.ImprovementSuggestionQueryError) as error:
        improvement.generate_improvement_suggestions(session, user_id=_USER_ID, analysis_id=_ANALYSIS_ID)

    assert "private db detail" not in str(error.value)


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


def test_endpoint_returns_suggestions_without_private_document_content(
    client: TestClient, api_session: MagicMock
) -> None:
    api_session.scalar.return_value = _analysis(
        resume_text=(
            "Worked on internal APIs.\n"
            "Built and tested Python API endpoints.\n"
            "PRIVATE_RESUME_TEXT_SENTINEL"
        ),
        matches=[_match(1, "Docker", MatchCategory.MISSING)],
    )

    response = client.get(
        f"/api/analyses/{_ANALYSIS_ID}/improvement-suggestions", headers=_auth_header()
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["analysis_id"] == _ANALYSIS_ID
    assert payload["missing_skill_suggestions"][0]["skill_name"] == "Docker"
    assert payload["statement_suggestions"][0]["source_excerpt"] == "Worked on internal APIs."
    assert payload["statement_suggestions"][0]["suggested_rewrite"] is None
    assert "PRIVATE_RESUME_TEXT_SENTINEL" not in response.text
    assert "PRIVATE_JOB_DESCRIPTION_SENTINEL" not in response.text
    assert "storage_key" not in response.text
    assert api_session.add.call_count == 0
    assert api_session.commit.call_count == 0


def test_endpoint_is_deterministic_for_same_saved_data(
    client: TestClient, api_session: MagicMock
) -> None:
    api_session.scalar.return_value = _analysis(
        resume_text="Worked on internal APIs.",
        matches=[_match(1, "Docker", MatchCategory.MISSING)],
    )
    path = f"/api/analyses/{_ANALYSIS_ID}/improvement-suggestions"
    first = client.get(path, headers=_auth_header())
    second = client.get(path, headers=_auth_header())
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()


def test_endpoint_requires_authentication(client: TestClient, api_session: MagicMock) -> None:
    response = client.get(f"/api/analyses/{_ANALYSIS_ID}/improvement-suggestions")
    assert response.status_code == 401
    api_session.scalar.assert_not_called()


@pytest.mark.parametrize("analysis_id", ["0", "-1"])
def test_endpoint_rejects_invalid_analysis_ids(
    client: TestClient, api_session: MagicMock, analysis_id: str
) -> None:
    response = client.get(f"/api/analyses/{analysis_id}/improvement-suggestions", headers=_auth_header())
    assert response.status_code == 422
    api_session.scalar.assert_not_called()


@pytest.mark.parametrize("state", ["missing", "foreign_resume", "foreign_job"])
def test_endpoint_hides_missing_and_foreign_analyses(
    client: TestClient, api_session: MagicMock, state: str
) -> None:
    del state  # Both ownership failures are hidden by the same two-owner query.
    api_session.scalar.return_value = None
    response = client.get(
        f"/api/analyses/{_ANALYSIS_ID}/improvement-suggestions", headers=_auth_header()
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "Analysis not found."}


def test_endpoint_sanitizes_database_errors(
    client: TestClient, api_session: MagicMock
) -> None:
    api_session.scalar.side_effect = OperationalError("SELECT", {}, Exception("private db detail"))
    response = client.get(
        f"/api/analyses/{_ANALYSIS_ID}/improvement-suggestions", headers=_auth_header()
    )
    assert response.status_code == 500
    assert response.json() == {"detail": "Improvement suggestions could not be generated."}
    assert "private db detail" not in response.text
