from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session

from smarthire_backend.models.entities import JobRequiredSkill, ResumeSkill, Skill
from smarthire_backend.schemas.job_descriptions import JobDescriptionCreate
from smarthire_backend.services import skill_extraction
from smarthire_backend.services import job_description_management
from smarthire_backend.services.skill_extraction import (
    extract_skill_definitions,
    replace_job_required_skills,
    replace_resume_skills,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Python, Java, JavaScript, and SQL", {"Python", "Java", "JavaScript", "SQL"}),
        ("Experienced with C++, C#, .NET, and CI/CD", {"C++", "C#", ".NET", "CI/CD"}),
        ("PYTHON and pYtHoN 3", {"Python"}),
        ("JavaScript engineer", {"JavaScript"}),
        ("No programming languages are listed", set()),
        (None, set()),
        ("  \n\t ", set()),
    ],
)
def test_catalog_matching_is_case_insensitive_and_deduplicates_aliases(
    text: str | None, expected: set[str]
) -> None:
    assert {definition.name for definition in extract_skill_definitions(text)} == expected


def test_java_does_not_match_inside_javascript() -> None:
    names = {definition.name for definition in extract_skill_definitions("JavaScript")}
    assert names == {"JavaScript"}


def test_whitespace_variants_of_punctuation_aliases_are_detected() -> None:
    names = {definition.name for definition in extract_skill_definitions("C ++ / C # . NET CI / CD")}
    assert names == {"C++", "C#", ".NET", "CI/CD"}


def test_replacement_creates_one_link_per_canonical_skill_and_deletes_old_links() -> None:
    session = MagicMock(spec=Session)
    session.scalars.return_value.all.return_value = [
        Skill(id=10, name="Python", normalized_name="python")
    ]

    skills = replace_resume_skills(
        session,
        resume_id=7,
        text="Python, python 3, Java",
    )

    assert [skill.name for skill in skills] == ["Python", "Java"]
    session.execute.assert_called_once()
    added = [call.args[0] for call in session.add.call_args_list]
    links = [item for item in added if isinstance(item, ResumeSkill)]
    assert len(links) == 2
    assert {link.resume_id for link in links} == {7}
    assert 10 in {link.skill_id for link in links}
    assert sum(isinstance(item, Skill) for item in added) == 1
    assert session.flush.call_count == 2


def test_repeated_job_extraction_replaces_links_without_duplicate_canonical_skills() -> None:
    session = MagicMock(spec=Session)
    session.scalars.return_value.all.return_value = [
        Skill(id=3, name="Java", normalized_name="java")
    ]

    found = replace_job_required_skills(
        session,
        job_description_id=21,
        text="Java and core Java",
    )

    assert len(found) == 1
    session.add.assert_called_once()
    link = session.add.call_args.args[0]
    assert isinstance(link, JobRequiredSkill)
    assert (link.job_description_id, link.skill_id) == (21, 3)
    session.execute.assert_called_once()


@pytest.mark.parametrize("text", [None, "", "  \n\t"])
def test_empty_resume_text_replacement_clears_associations(text: str | None) -> None:
    session = MagicMock(spec=Session)
    assert replace_resume_skills(session, resume_id=9, text=text) == []
    session.execute.assert_called_once()
    session.add.assert_not_called()


def test_job_text_failure_propagates_to_outer_transaction(monkeypatch: pytest.MonkeyPatch) -> None:
    session = MagicMock(spec=Session)

    def fail(*args, **kwargs):
        raise RuntimeError("extraction failed")

    monkeypatch.setattr(skill_extraction, "extract_skill_definitions", fail)
    with pytest.raises(RuntimeError, match="extraction failed"):
        replace_job_required_skills(session, job_description_id=4, text="Python")


def test_job_creation_rolls_back_parent_when_skill_extraction_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = MagicMock(spec=Session)

    def fail(*args, **kwargs):
        raise RuntimeError("extraction failed")

    monkeypatch.setattr(job_description_management, "replace_job_required_skills", fail)
    with pytest.raises(job_description_management.JobDescriptionPersistenceError):
        job_description_management.create_job_description(
            session,
            user_id=42,
            values=JobDescriptionCreate(title="Engineer", description="Python required"),
        )

    session.rollback.assert_called_once()
    session.commit.assert_not_called()


def test_whitespace_only_job_text_is_valid_but_extracts_no_skills() -> None:
    values = JobDescriptionCreate(title="Engineer", description="  \n\t ")
    assert values.description == "  \n\t "
    assert extract_skill_definitions(values.description) == ()
