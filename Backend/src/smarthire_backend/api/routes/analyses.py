"""Authenticated resume and job matching API."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from sqlalchemy.orm import Session

from smarthire_backend.api.dependencies.auth import get_current_user
from smarthire_backend.api.dependencies.rate_limit import enforce_rate_limit
from smarthire_backend.db.session import get_db
from smarthire_backend.schemas.analyses import (
    AnalysisCreate,
    AnalysisDetailResponse,
    AnalysisHistoryItem,
    AnalysisResponse,
    AnalysisSkillResponse,
)
from smarthire_backend.models.entities import MatchCategory, User
from smarthire_backend.services.resume_job_matching import (
    AnalysisQueryError,
    MatchingPersistenceError,
    MatchingResourceNotFound,
    NoRequiredSkills,
    create_resume_job_analysis,
    get_user_analysis,
    list_user_analyses,
)

router = APIRouter(prefix="/analyses", tags=["analyses"])
DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get("", response_model=list[AnalysisHistoryItem])
def get_analysis_history(
    session: DatabaseSession,
    current_user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AnalysisHistoryItem]:
    """Return a bounded newest-first page of the user's analyses."""
    try:
        records = list_user_analyses(
            session, user_id=current_user.id, limit=limit, offset=offset
        )
    except AnalysisQueryError:
        raise HTTPException(
            status_code=500, detail="Analysis retrieval could not be completed."
        ) from None
    return [
        AnalysisHistoryItem(
            id=analysis.id,
            resume_id=analysis.resume_id,
            job_description_id=analysis.job_description_id,
            match_score=analysis.match_score,
            created_at=analysis.created_at,
            resume_filename=filename,
            job_title=title,
        )
        for analysis, filename, title in records
    ]


@router.get("/{analysis_id}", response_model=AnalysisDetailResponse)
def get_analysis_detail(
    analysis_id: Annotated[int, Path(ge=1)],
    session: DatabaseSession,
    current_user: CurrentUser,
) -> AnalysisDetailResponse:
    """Return one analysis only when both related resources are owned."""
    try:
        result = get_user_analysis(
            session, user_id=current_user.id, analysis_id=analysis_id
        )
    except AnalysisQueryError:
        raise HTTPException(
            status_code=500, detail="Analysis retrieval could not be completed."
        ) from None
    if result is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")

    matched = [
        row for row in result.skill_matches if row.category is MatchCategory.MATCHED
    ]
    missing = [
        row for row in result.skill_matches if row.category is MatchCategory.MISSING
    ]
    return AnalysisDetailResponse(
        id=result.id,
        resume_id=result.resume_id,
        job_description_id=result.job_description_id,
        match_score=result.match_score,
        summary=result.summary,
        matched_skill_count=len(matched),
        required_skill_count=len(matched) + len(missing),
        matched_skills=[
            AnalysisSkillResponse(skill_id=row.skill_id, name=row.skill.name, category="matched")
            for row in matched
        ],
        missing_skills=[
            AnalysisSkillResponse(skill_id=row.skill_id, name=row.skill.name, category="missing")
            for row in missing
        ],
        created_at=result.created_at,
        updated_at=result.updated_at,
    )


@router.post("", response_model=AnalysisResponse, status_code=status.HTTP_201_CREATED)
def create_analysis(
    values: AnalysisCreate,
    session: DatabaseSession,
    current_user: CurrentUser,
    request: Request,
) -> AnalysisResponse:
    """Append a deterministic skill match for two owned resources."""
    settings = request.app.state.settings
    enforce_rate_limit(
        request,
        scope="analysis-create-user",
        identifier=str(current_user.id),
        limit=settings.rate_limit_analysis_create_requests,
        window_seconds=settings.rate_limit_analysis_create_window_seconds,
    )
    try:
        result = create_resume_job_analysis(
            session,
            user_id=current_user.id,
            resume_id=values.resume_id,
            job_description_id=values.job_description_id,
        )
    except MatchingResourceNotFound:
        raise HTTPException(status_code=404, detail="Resume or job description not found.") from None
    except NoRequiredSkills:
        raise HTTPException(
            status_code=422,
            detail="The job description has no recognized required skills.",
        ) from None
    except MatchingPersistenceError:
        raise HTTPException(
            status_code=500,
            detail="Analysis could not be completed.",
        ) from None

    return AnalysisResponse(
        id=result.id,
        resume_id=result.resume_id,
        job_description_id=result.job_description_id,
        match_score=result.match_score,
        matched_skill_count=result._matched_skill_count,
        required_skill_count=result._required_skill_count,
        matched_skills=[
            AnalysisSkillResponse(skill_id=skill.id, name=skill.name, category="matched")
            for skill in result._matched_skills
        ],
        missing_skills=[
            AnalysisSkillResponse(skill_id=skill.id, name=skill.name, category="missing")
            for skill in result._missing_skills
        ],
        created_at=result.created_at,
    )
