"""Queries and persistence for authenticated job descriptions."""

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from smarthire_backend.models.entities import JobDescription
from smarthire_backend.schemas.job_descriptions import JobDescriptionCreate
from smarthire_backend.services.skill_extraction import replace_job_required_skills


class JobDescriptionPersistenceError(RuntimeError):
    """Raised when a job description database operation fails."""


def create_job_description(
    session: Session,
    *,
    user_id: int,
    values: JobDescriptionCreate,
) -> JobDescription:
    """Persist a description owned by the authenticated user."""
    job_description = JobDescription(
        user_id=user_id,
        title=values.title,
        company=values.company,
        description=values.description,
        source_url=str(values.source_url) if values.source_url is not None else None,
    )
    try:
        session.add(job_description)
        session.flush()
        replace_job_required_skills(
            session,
            job_description_id=job_description.id,
            text=job_description.description,
        )
        session.refresh(job_description)
        session.commit()
    except Exception:
        session.rollback()
        raise JobDescriptionPersistenceError from None
    return job_description


def list_user_job_descriptions(
    session: Session,
    *,
    user_id: int,
    limit: int,
    offset: int,
) -> list[JobDescription]:
    """Return a bounded newest-first page for one user."""
    statement = (
        select(JobDescription)
        .where(JobDescription.user_id == user_id)
        .order_by(JobDescription.created_at.desc(), JobDescription.id.desc())
        .limit(limit)
        .offset(offset)
    )
    try:
        return list(session.scalars(statement).all())
    except SQLAlchemyError:
        raise JobDescriptionPersistenceError from None


def get_user_job_description(
    session: Session,
    *,
    user_id: int,
    job_description_id: int,
) -> JobDescription | None:
    """Return a description only when it belongs to the requested user."""
    statement = select(JobDescription).where(
        JobDescription.id == job_description_id,
        JobDescription.user_id == user_id,
    )
    try:
        return session.scalar(statement)
    except SQLAlchemyError:
        raise JobDescriptionPersistenceError from None


def delete_user_job_description(
    session: Session,
    *,
    user_id: int,
    job_description_id: int,
) -> bool:
    """Delete one owned description; return False when it is not visible."""
    try:
        job_description = get_user_job_description(
            session,
            user_id=user_id,
            job_description_id=job_description_id,
        )
    except JobDescriptionPersistenceError:
        session.rollback()
        raise
    if job_description is None:
        return False
    try:
        session.delete(job_description)
        session.flush()
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise JobDescriptionPersistenceError from None
    return True
