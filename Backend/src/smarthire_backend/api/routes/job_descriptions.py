"""Authenticated job description management API."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response, status
from sqlalchemy.orm import Session

from smarthire_backend.api.dependencies.auth import get_current_user
from smarthire_backend.api.dependencies.rate_limit import enforce_rate_limit
from smarthire_backend.db.session import get_db
from smarthire_backend.models.entities import User
from smarthire_backend.schemas.job_descriptions import (
    JobDescriptionCreate,
    JobDescriptionResponse,
)
from smarthire_backend.services.job_description_management import (
    JobDescriptionPersistenceError,
    create_job_description,
    delete_user_job_description,
    get_user_job_description,
    list_user_job_descriptions,
)

router = APIRouter(prefix="/job-descriptions", tags=["job descriptions"])
DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
_NOT_FOUND = "Job description not found."
_DATABASE_ERROR = "Job description operation could not be completed."


def _database_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=_DATABASE_ERROR,
    )


@router.post("", response_model=JobDescriptionResponse, status_code=status.HTTP_201_CREATED)
def create_job_description_endpoint(
    values: JobDescriptionCreate,
    session: DatabaseSession,
    current_user: CurrentUser,
    request: Request,
) -> JobDescriptionResponse:
    """Create a job description for the authenticated user."""
    settings = request.app.state.settings
    enforce_rate_limit(
        request,
        scope="job-description-create-user",
        identifier=str(current_user.id),
        limit=settings.rate_limit_job_description_create_requests,
        window_seconds=settings.rate_limit_job_description_create_window_seconds,
    )
    try:
        record = create_job_description(session, user_id=current_user.id, values=values)
    except JobDescriptionPersistenceError:
        raise _database_error() from None
    return JobDescriptionResponse.model_validate(record)


@router.get("", response_model=list[JobDescriptionResponse])
def get_my_job_descriptions(
    session: DatabaseSession,
    current_user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[JobDescriptionResponse]:
    """List a bounded page of the authenticated user's descriptions."""
    try:
        records = list_user_job_descriptions(
            session, user_id=current_user.id, limit=limit, offset=offset
        )
    except JobDescriptionPersistenceError:
        raise _database_error() from None
    return [JobDescriptionResponse.model_validate(record) for record in records]


@router.get("/{job_description_id}", response_model=JobDescriptionResponse)
def get_my_job_description(
    job_description_id: Annotated[int, Path(ge=1)],
    session: DatabaseSession,
    current_user: CurrentUser,
) -> JobDescriptionResponse:
    """Retrieve a description only when it belongs to the current user."""
    try:
        record = get_user_job_description(
            session, user_id=current_user.id, job_description_id=job_description_id
        )
    except JobDescriptionPersistenceError:
        raise _database_error() from None
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)
    return JobDescriptionResponse.model_validate(record)


@router.delete("/{job_description_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_my_job_description(
    job_description_id: Annotated[int, Path(ge=1)],
    session: DatabaseSession,
    current_user: CurrentUser,
) -> Response:
    """Delete a description only when it belongs to the current user."""
    try:
        deleted = delete_user_job_description(
            session, user_id=current_user.id, job_description_id=job_description_id
        )
    except JobDescriptionPersistenceError:
        raise _database_error() from None
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
