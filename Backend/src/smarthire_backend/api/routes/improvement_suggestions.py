"""Authenticated resume improvement suggestion API."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from smarthire_backend.api.dependencies.auth import get_current_user
from smarthire_backend.db.session import get_db
from smarthire_backend.models.entities import User
from smarthire_backend.schemas.improvement_suggestions import ImprovementSuggestionsResponse
from smarthire_backend.services.resume_improvement import (
    ImprovementAnalysisNotFound,
    ImprovementSuggestionQueryError,
    generate_improvement_suggestions,
)

router = APIRouter(prefix="/analyses", tags=["analysis suggestions"])
DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get(
    "/{analysis_id}/improvement-suggestions",
    response_model=ImprovementSuggestionsResponse,
)
def get_improvement_suggestions(
    analysis_id: Annotated[int, Path(ge=1)],
    session: DatabaseSession,
    current_user: CurrentUser,
) -> ImprovementSuggestionsResponse:
    """Generate deterministic, non-persisted guidance for one owned analysis."""
    try:
        return generate_improvement_suggestions(
            session,
            user_id=current_user.id,
            analysis_id=analysis_id,
        )
    except ImprovementAnalysisNotFound:
        raise HTTPException(status_code=404, detail="Analysis not found.") from None
    except ImprovementSuggestionQueryError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Improvement suggestions could not be generated.",
        ) from None
