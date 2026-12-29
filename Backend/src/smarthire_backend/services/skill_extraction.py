"""Deterministic skill matching and transactional ORM association helpers."""

from __future__ import annotations

import re
import unicodedata

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from smarthire_backend.models.entities import JobRequiredSkill, ResumeSkill, Skill
from smarthire_backend.services.skill_catalog import SKILL_CATALOG, SkillDefinition


def normalize_text(value: str | None) -> str:
    """Normalize Unicode, punctuation spacing, case, and whitespace consistently."""
    if not value:
        return ""
    normalized = unicodedata.normalize("NFKC", value).casefold()
    normalized = re.sub(r"\s*([.+#/])\s*", r"\1", normalized)
    return " ".join(normalized.split())


def _alias_pattern(alias: str) -> re.Pattern[str]:
    normalized = normalize_text(alias)
    pieces = re.split(r"\s+", normalized)
    body = r"\s+".join(re.escape(piece) for piece in pieces)
    # Alphanumeric boundaries prevent Java matching JavaScript while retaining
    # punctuation in names such as C++, C#, .NET, and CI/CD.
    return re.compile(rf"(?<![\w]){body}(?![\w])", re.IGNORECASE | re.UNICODE)


def _definitions() -> tuple[tuple[SkillDefinition, tuple[re.Pattern[str], ...]], ...]:
    return tuple(
        (definition, tuple(_alias_pattern(alias) for alias in (definition.name, *definition.aliases)))
        for definition in SKILL_CATALOG
    )


_COMPILED_CATALOG = _definitions()


def extract_skill_definitions(text: str | None) -> tuple[SkillDefinition, ...]:
    """Return each canonical definition once when any listed alias occurs."""
    normalized = normalize_text(text)
    if not normalized:
        return ()
    return tuple(
        definition
        for definition, patterns in _COMPILED_CATALOG
        if any(pattern.search(normalized) for pattern in patterns)
    )


def _replace_associations(
    session: Session,
    *,
    parent_id: int,
    text: str | None,
    link_model: type[ResumeSkill] | type[JobRequiredSkill],
    parent_column: str,
) -> list[Skill]:
    definitions = extract_skill_definitions(text)
    normalized_names = [normalize_text(item.name) for item in definitions]
    existing = {
        skill.normalized_name: skill
        for skill in session.scalars(
            select(Skill).where(Skill.normalized_name.in_(normalized_names))
        ).all()
    } if normalized_names else {}

    skills: list[Skill] = []
    for definition, normalized_name in zip(definitions, normalized_names, strict=True):
        skill = existing.get(normalized_name)
        if skill is None:
            skill = Skill(name=definition.name, normalized_name=normalized_name)
            session.add(skill)
            session.flush()
            existing[normalized_name] = skill
        skills.append(skill)

    # Delete and recreate links inside the caller's transaction. Empty input
    # therefore clears prior links and repeated extraction stays idempotent.
    session.execute(delete(link_model).where(getattr(link_model, parent_column) == parent_id))
    for skill in skills:
        session.add(link_model(**{parent_column: parent_id, "skill_id": skill.id}))
    session.flush()
    return skills


def replace_resume_skills(session: Session, *, resume_id: int, text: str | None) -> list[Skill]:
    """Replace a resume's extracted skill links inside the caller's transaction."""
    return _replace_associations(
        session, parent_id=resume_id, text=text, link_model=ResumeSkill, parent_column="resume_id"
    )


def replace_job_required_skills(
    session: Session, *, job_description_id: int, text: str | None
) -> list[Skill]:
    """Replace a job's extracted skill links inside the caller's transaction."""
    return _replace_associations(
        session,
        parent_id=job_description_id,
        text=text,
        link_model=JobRequiredSkill,
        parent_column="job_description_id",
    )
