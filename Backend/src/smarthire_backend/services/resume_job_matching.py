"""Deterministic, append-only resume to job skill matching."""

from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload, selectinload

from smarthire_backend.models.entities import (
    AnalysisResult,
    AnalysisSkillMatch,
    JobDescription,
    JobRequiredSkill,
    MatchCategory,
    Resume,
    ResumeSkill,
    Skill,
)


class MatchingResourceNotFound(Exception):
    """Either requested resource is absent or owned by another user."""


class NoRequiredSkills(Exception):
    """The job description has no recognized required skills."""


class MatchingPersistenceError(Exception):
    """A matching analysis could not be persisted."""


class AnalysisQueryError(Exception):
    """An analysis retrieval query could not be completed."""


def create_resume_job_analysis(
    session: Session,
    *,
    user_id: int,
    resume_id: int,
    job_description_id: int,
) -> AnalysisResult:
    """Create a fresh analysis snapshot; each call appends history."""
    try:
        resume = session.scalar(
            select(Resume).where(Resume.id == resume_id, Resume.user_id == user_id)
        )
        job = session.scalar(
            select(JobDescription).where(
                JobDescription.id == job_description_id,
                JobDescription.user_id == user_id,
            )
        )
    except SQLAlchemyError:
        raise MatchingPersistenceError from None
    if resume is None or job is None:
        raise MatchingResourceNotFound

    try:
        resume_skills = list(
            session.scalars(
                select(Skill)
                .join(ResumeSkill, ResumeSkill.skill_id == Skill.id)
                .where(ResumeSkill.resume_id == resume_id)
                .order_by(Skill.normalized_name, Skill.id)
            ).all()
        )
        required_skills = list(
            session.scalars(
                select(Skill)
                .join(JobRequiredSkill, JobRequiredSkill.skill_id == Skill.id)
                .where(JobRequiredSkill.job_description_id == job_description_id)
                .order_by(Skill.normalized_name, Skill.id)
            ).all()
        )
    except SQLAlchemyError:
        raise MatchingPersistenceError from None
    if not required_skills:
        raise NoRequiredSkills

    resume_skill_ids = {skill.id for skill in resume_skills}
    matched = [skill for skill in required_skills if skill.id in resume_skill_ids]
    missing = [skill for skill in required_skills if skill.id not in resume_skill_ids]
    score = (Decimal(len(matched)) * Decimal(100) / Decimal(len(required_skills))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    result = AnalysisResult(
        resume_id=resume_id,
        job_description_id=job_description_id,
        match_score=score,
        summary=f"Matched {len(matched)} of {len(required_skills)} required skills ({score:.2f}%).",
    )
    try:
        session.add(result)
        session.flush()
        rows = [
            AnalysisSkillMatch(
                analysis_result_id=result.id,
                skill_id=skill.id,
                category=MatchCategory.MATCHED if skill in matched else MatchCategory.MISSING,
                confidence=None,
                evidence=None,
            )
            for skill in required_skills
        ]
        session.add_all(rows)
        session.flush()
        session.commit()
    except Exception:
        try:
            session.rollback()
        except Exception:
            pass
        raise MatchingPersistenceError from None

    # Keep response construction independent from a follow-up query and ensure
    # the exact classifications persisted above are available to the route.
    result._matched_skills = matched
    result._missing_skills = missing
    result._matched_skill_count = len(matched)
    result._required_skill_count = len(required_skills)
    return result


def list_user_analyses(
    session: Session,
    *,
    user_id: int,
    limit: int,
    offset: int,
) -> list[tuple[AnalysisResult, str | None, str | None]]:
    """List analyses only when both linked resources belong to the user."""
    statement = (
        select(AnalysisResult, Resume.filename, JobDescription.title)
        .join(Resume, AnalysisResult.resume_id == Resume.id)
        .join(JobDescription, AnalysisResult.job_description_id == JobDescription.id)
        .where(Resume.user_id == user_id, JobDescription.user_id == user_id)
        .order_by(AnalysisResult.created_at.desc(), AnalysisResult.id.desc())
        .limit(limit)
        .offset(offset)
    )
    try:
        return list(session.execute(statement).all())
    except SQLAlchemyError:
        raise AnalysisQueryError from None


def get_user_analysis(
    session: Session,
    *,
    user_id: int,
    analysis_id: int,
) -> AnalysisResult | None:
    """Load one owned analysis and its skill names without N+1 queries."""
    statement = (
        select(AnalysisResult)
        .where(
            AnalysisResult.id == analysis_id,
            AnalysisResult.resume.has(Resume.user_id == user_id),
            AnalysisResult.job_description.has(JobDescription.user_id == user_id),
        )
        .options(
            selectinload(AnalysisResult.skill_matches).joinedload(AnalysisSkillMatch.skill),
        )
    )
    try:
        return session.scalar(statement)
    except SQLAlchemyError:
        raise AnalysisQueryError from None
