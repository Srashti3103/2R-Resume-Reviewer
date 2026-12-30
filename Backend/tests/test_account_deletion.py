from datetime import datetime, timezone
import secrets
from pathlib import Path
from unittest.mock import MagicMock
import uuid

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pytest
from sqlalchemy import Text, create_engine, event, select, text
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from smarthire_backend.core import security
from smarthire_backend.core.config import Settings
from smarthire_backend.core.security import create_access_token, hash_password
from smarthire_backend.db.base import Base
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.models.entities import (
    AnalysisResult,
    AnalysisSkillMatch,
    JobDescription,
    JobRequiredSkill,
    MatchCategory,
    Resume,
    ResumeSkill,
    Skill,
    User,
)
from smarthire_backend.services.account_deletion import delete_user_account
from smarthire_backend.services.resume_management import (
    reconcile_quarantined_resume_files,
)
from smarthire_backend.services import resume_upload

_TEST_SECRET = secrets.token_urlsafe(48)
_USER_ID = 73
_CURRENT_PASSWORD = "UserCurrentPassword123"


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        cors_origins=["http://localhost:5173"],
        jwt_secret_key=SecretStr(_TEST_SECRET),
    )


def _token(user_id: int = _USER_ID) -> str:
    return create_access_token(user_id, settings=_settings())


def _auth_header(token: str | None = None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token or _token()}"}


def _user(user_id: int = _USER_ID) -> User:
    timestamp = datetime(2026, 1, 1, 12, 0, 0)
    return User(
        id=user_id,
        email=f"person{user_id}@example.com",
        password_hash=hash_password(_CURRENT_PASSWORD),
        display_name="Test Person",
        created_at=timestamp,
        updated_at=timestamp,
    )


def _resume(
    *,
    user_id: int = _USER_ID,
    resume_id: int = 301,
    storage_key: str | None = None,
) -> Resume:
    timestamp = datetime(2026, 1, 1, 12, 0, 0)
    return Resume(
        id=resume_id,
        user_id=user_id,
        filename="candidate-resume.pdf",
        media_type="application/pdf",
        file_size_bytes=32,
        storage_key=storage_key or f"{uuid.uuid4().hex}.pdf",
        extracted_text="private resume text",
        created_at=timestamp,
        updated_at=timestamp,
    )


@pytest.fixture
def storage_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    backend_root = tmp_path / "backend"
    directory = backend_root / "private_storage" / "resumes"
    monkeypatch.setattr(resume_upload, "BACKEND_ROOT", backend_root)
    monkeypatch.setattr(resume_upload, "RESUME_STORAGE_DIR", directory)
    directory.mkdir(parents=True)
    return directory


@pytest.fixture
def session_mock() -> MagicMock:
    return MagicMock(spec=Session)


@pytest.fixture
def client(
    session_mock: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> TestClient:
    settings = _settings()
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    application = create_app(settings)
    application.dependency_overrides[get_db] = lambda: session_mock
    return TestClient(application, raise_server_exceptions=False)


def _prepare_session(session_mock: MagicMock, user: User, resumes: list[Resume] | None = None) -> None:
    session_mock.get.return_value = user
    session_mock.scalar.return_value = user
    session_mock.scalars.return_value.all.return_value = resumes or []


def test_account_delete_without_token_returns_401(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    response = client.request(
        "DELETE",
        "/api/users/me",
        json={"current_password": _CURRENT_PASSWORD},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    session_mock.delete.assert_not_called()


def test_account_delete_with_invalid_token_returns_401(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    response = client.request(
        "DELETE",
        "/api/users/me",
        json={"current_password": _CURRENT_PASSWORD},
        headers=_auth_header("invalid.token"),
    )

    assert response.status_code == 401
    session_mock.delete.assert_not_called()


def test_incorrect_password_does_not_delete_account_or_files(
    client: TestClient,
    session_mock: MagicMock,
    storage_dir: Path,
) -> None:
    user = _user()
    resume = _resume()
    stored_file = storage_dir / resume.storage_key
    stored_file.write_bytes(b"private resume")
    _prepare_session(session_mock, user, [resume])

    response = client.request(
        "DELETE",
        "/api/users/me",
        json={"current_password": "IncorrectCurrentPassword"},
        headers=_auth_header(),
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Current password is incorrect"}
    assert "IncorrectCurrentPassword" not in response.text
    assert user.password_hash not in response.text
    assert stored_file.exists()
    session_mock.delete.assert_not_called()
    session_mock.commit.assert_not_called()


def test_account_delete_rejects_extra_user_id_without_echoing_password(
    client: TestClient,
    session_mock: MagicMock,
) -> None:
    _prepare_session(session_mock, _user())
    submitted_password = "NeverEchoThisPassword123"

    response = client.request(
        "DELETE",
        "/api/users/me",
        json={"current_password": submitted_password, "user_id": 999},
        headers=_auth_header(),
    )

    assert response.status_code == 422
    assert submitted_password not in response.text
    session_mock.delete.assert_not_called()


def test_account_delete_returns_204_and_removes_all_owned_resume_files(
    client: TestClient,
    session_mock: MagicMock,
    storage_dir: Path,
) -> None:
    user = _user()
    resumes = [_resume(resume_id=301), _resume(resume_id=302)]
    stored_files = [storage_dir / resume.storage_key for resume in resumes]
    for stored_file in stored_files:
        stored_file.write_bytes(b"private resume")
    _prepare_session(session_mock, user, resumes)

    response = client.request(
        "DELETE",
        "/api/users/me",
        json={"current_password": _CURRENT_PASSWORD},
        headers=_auth_header(),
    )

    assert response.status_code == 204
    assert response.content == b""
    assert all(not stored_file.exists() for stored_file in stored_files)
    assert list(storage_dir.iterdir()) == []
    session_mock.delete.assert_called_once_with(user)
    session_mock.flush.assert_called_once()
    session_mock.commit.assert_called_once()
    compiled = session_mock.scalar.call_args.args[0].compile(dialect=mysql.dialect())
    assert "users.id =" in str(compiled)
    assert _USER_ID in compiled.params.values()


def test_database_failure_rolls_back_and_restores_quarantined_files(
    client: TestClient,
    session_mock: MagicMock,
    storage_dir: Path,
) -> None:
    user = _user()
    resume = _resume()
    stored_file = storage_dir / resume.storage_key
    stored_file.write_bytes(b"private resume")
    _prepare_session(session_mock, user, [resume])
    session_mock.commit.side_effect = OperationalError(
        "DELETE users", {}, Exception("private database diagnostic")
    )

    response = client.request(
        "DELETE",
        "/api/users/me",
        json={"current_password": _CURRENT_PASSWORD},
        headers=_auth_header(),
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Account deletion could not be completed"}
    assert "private database diagnostic" not in response.text
    assert _CURRENT_PASSWORD not in response.text
    assert stored_file.exists()
    assert list(storage_dir.iterdir()) == [stored_file]
    session_mock.rollback.assert_called_once()


def test_ambiguous_commit_keeps_tombstone_for_reconciliation(
    client: TestClient,
    session_mock: MagicMock,
    storage_dir: Path,
) -> None:
    user = _user()
    resume = _resume()
    stored_file = storage_dir / resume.storage_key
    stored_file.write_bytes(b"private resume")
    _prepare_session(session_mock, user, [resume])
    session_mock.scalar.side_effect = [user, None]
    session_mock.commit.side_effect = OperationalError(
        "COMMIT", {}, Exception("connection dropped after commit")
    )

    response = client.request(
        "DELETE",
        "/api/users/me",
        json={"current_password": _CURRENT_PASSWORD},
        headers=_auth_header(),
    )

    assert response.status_code == 500
    assert not stored_file.exists()
    tombstones = list(storage_dir.glob(".*.deleting"))
    assert len(tombstones) == 1
    assert "connection dropped after commit" not in response.text

    session_mock.scalar.side_effect = None
    session_mock.scalar.return_value = None
    session_mock.commit.side_effect = None
    assert reconcile_quarantined_resume_files(
        session_mock, storage_dir=storage_dir
    ) == (1, 0)
    assert list(storage_dir.iterdir()) == []


def test_quarantine_failure_does_not_commit_account_deletion(
    client: TestClient,
    session_mock: MagicMock,
    storage_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = _user()
    resume = _resume()
    stored_file = storage_dir / resume.storage_key
    stored_file.write_bytes(b"private resume")
    _prepare_session(session_mock, user, [resume])
    original_replace = Path.replace

    def fail_resume_quarantine(path: Path, target: Path) -> Path:
        if path == stored_file:
            raise OSError("private filesystem diagnostic")
        return original_replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_resume_quarantine)
    response = client.request(
        "DELETE",
        "/api/users/me",
        json={"current_password": _CURRENT_PASSWORD},
        headers=_auth_header(),
    )

    assert response.status_code == 500
    assert "private filesystem diagnostic" not in response.text
    assert stored_file.exists()
    session_mock.delete.assert_not_called()
    session_mock.commit.assert_not_called()


def test_unlink_failure_returns_error_and_reconciler_retries(
    client: TestClient,
    session_mock: MagicMock,
    storage_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = _user()
    resume = _resume()
    stored_file = storage_dir / resume.storage_key
    stored_file.write_bytes(b"private resume")
    _prepare_session(session_mock, user, [resume])
    original_unlink = Path.unlink

    def fail_tombstone_unlink(path: Path, *args: object, **kwargs: object) -> None:
        if path.suffix == ".deleting":
            raise OSError("private filesystem diagnostic")
        original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_tombstone_unlink)
    response = client.request(
        "DELETE",
        "/api/users/me",
        json={"current_password": _CURRENT_PASSWORD},
        headers=_auth_header(),
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Account deletion could not be completed"}
    tombstones = list(storage_dir.glob(".*.deleting"))
    assert len(tombstones) == 1
    assert resume.storage_key in tombstones[0].name
    assert "private filesystem diagnostic" not in response.text

    monkeypatch.setattr(Path, "unlink", original_unlink)
    session_mock.scalar.return_value = None
    result = reconcile_quarantined_resume_files(session_mock, storage_dir=storage_dir)
    assert result == (1, 0)
    assert list(storage_dir.iterdir()) == []


@pytest.mark.parametrize("scenario", ["crash-before-commit", "database-rollback"])
def test_reconciliation_restores_tombstone_when_resume_row_is_active(
    session_mock: MagicMock,
    storage_dir: Path,
    scenario: str,
) -> None:
    del scenario
    resume = _resume()
    tombstone = storage_dir / f".{resume.storage_key}.deleting"
    tombstone.write_bytes(b"private resume")
    session_mock.scalar.return_value = resume.id

    result = reconcile_quarantined_resume_files(session_mock, storage_dir=storage_dir)

    assert result == (1, 0)
    assert (storage_dir / resume.storage_key).read_bytes() == b"private resume"
    assert not tombstone.exists()


def test_reconciliation_removes_tombstone_when_database_row_is_gone(
    session_mock: MagicMock,
    storage_dir: Path,
) -> None:
    resume = _resume()
    tombstone = storage_dir / f".{resume.storage_key}.deleting"
    tombstone.write_bytes(b"private resume")
    session_mock.scalar.return_value = None

    result = reconcile_quarantined_resume_files(session_mock, storage_dir=storage_dir)

    assert result == (1, 0)
    assert not tombstone.exists()


def test_reconciliation_preserves_active_file_when_tombstone_collides(
    session_mock: MagicMock,
    storage_dir: Path,
) -> None:
    resume = _resume()
    original = storage_dir / resume.storage_key
    original.write_bytes(b"active resume")
    tombstone = storage_dir / f".{resume.storage_key}.deleting"
    tombstone.write_bytes(b"different file")
    session_mock.scalar.return_value = resume.id

    result = reconcile_quarantined_resume_files(session_mock, storage_dir=storage_dir)

    assert result == (0, 1)
    assert original.read_bytes() == b"active resume"
    assert tombstone.read_bytes() == b"different file"


def test_account_delete_cascades_owned_rows_but_preserves_shared_skills(
    storage_dir: Path,
) -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record) -> None:
        del connection_record
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    timestamp_defaults = {
        column: column.server_default
        for table in Base.metadata.tables.values()
        for column in table.columns
        if column.name in {"created_at", "updated_at"}
    }
    extracted_text_column = Resume.__table__.c.extracted_text
    resume_text_type = extracted_text_column.type
    try:
        for column in timestamp_defaults:
            column.server_default = text("CURRENT_TIMESTAMP")
        extracted_text_column.type = Text()
        Base.metadata.create_all(engine)
    finally:
        extracted_text_column.type = resume_text_type
        for column, server_default in timestamp_defaults.items():
            column.server_default = server_default
    timestamp = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    target_user = _user()
    other_user = _user(user_id=74)
    target_resume = _resume(resume_id=301)
    target_resume.user_id = target_user.id
    other_resume = _resume(user_id=other_user.id, resume_id=302)
    target_job = JobDescription(
        id=401,
        user_id=target_user.id,
        title="Target job",
        description="Target description",
        created_at=timestamp,
        updated_at=timestamp,
    )
    other_job = JobDescription(
        id=402,
        user_id=other_user.id,
        title="Other job",
        description="Other description",
        created_at=timestamp,
        updated_at=timestamp,
    )
    shared_skill = Skill(
        id=501,
        name="Python",
        normalized_name="python",
        created_at=timestamp,
        updated_at=timestamp,
    )
    target_analysis = AnalysisResult(
        id=601,
        resume_id=target_resume.id,
        job_description_id=target_job.id,
        match_score=80,
        created_at=timestamp,
        updated_at=timestamp,
    )
    other_analysis = AnalysisResult(
        id=602,
        resume_id=other_resume.id,
        job_description_id=other_job.id,
        match_score=70,
        created_at=timestamp,
        updated_at=timestamp,
    )

    with Session(engine) as session:
        session.add_all([
            target_user,
            other_user,
            target_resume,
            other_resume,
            target_job,
            other_job,
            shared_skill,
            target_analysis,
            other_analysis,
        ])
        session.flush()
        session.add_all([
            ResumeSkill(resume_id=target_resume.id, skill_id=shared_skill.id,
                        created_at=timestamp, updated_at=timestamp),
            ResumeSkill(resume_id=other_resume.id, skill_id=shared_skill.id,
                        created_at=timestamp, updated_at=timestamp),
            JobRequiredSkill(job_description_id=target_job.id, skill_id=shared_skill.id,
                             created_at=timestamp, updated_at=timestamp),
            JobRequiredSkill(job_description_id=other_job.id, skill_id=shared_skill.id,
                             created_at=timestamp, updated_at=timestamp),
            AnalysisSkillMatch(
                analysis_result_id=target_analysis.id,
                skill_id=shared_skill.id,
                category=MatchCategory.MATCHED,
                created_at=timestamp,
                updated_at=timestamp,
            ),
            AnalysisSkillMatch(
                analysis_result_id=other_analysis.id,
                skill_id=shared_skill.id,
                category=MatchCategory.MATCHED,
                created_at=timestamp,
                updated_at=timestamp,
            ),
        ])
        session.commit()
        target_user_id = target_user.id
        target_resume_id = target_resume.id
        target_job_id = target_job.id
        target_analysis_id = target_analysis.id
        other_user_id = other_user.id
        other_resume_id = other_resume.id
        other_job_id = other_job.id
        other_analysis_id = other_analysis.id
        shared_skill_id = shared_skill.id

        delete_user_account(
            session,
            user=target_user,
            current_password=_CURRENT_PASSWORD,
            storage_dir=storage_dir,
        )

        assert session.get(User, target_user_id) is None
        assert session.get(Resume, target_resume_id) is None
        assert session.get(JobDescription, target_job_id) is None
        assert session.get(AnalysisResult, target_analysis_id) is None
        assert session.get(ResumeSkill, (target_resume_id, shared_skill_id)) is None
        assert session.get(JobRequiredSkill, (target_job_id, shared_skill_id)) is None
        assert session.get(AnalysisSkillMatch, (target_analysis_id, shared_skill_id)) is None
        assert session.get(Skill, shared_skill_id) is not None
        assert session.get(User, other_user_id) is not None
        assert session.get(Resume, other_resume_id) is not None
        assert session.get(JobDescription, other_job_id) is not None
        assert session.get(AnalysisResult, other_analysis_id) is not None
        assert session.get(ResumeSkill, (other_resume_id, shared_skill_id)) is not None
        assert session.get(JobRequiredSkill, (other_job_id, shared_skill_id)) is not None
        assert session.get(AnalysisSkillMatch, (other_analysis_id, shared_skill_id)) is not None
        assert session.scalar(select(Skill.id).where(Skill.id == shared_skill_id)) == shared_skill_id

    engine.dispose()
