"""Authenticated resume upload API."""

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Path as PathParameter,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from smarthire_backend.api.dependencies.auth import get_current_user
from smarthire_backend.api.dependencies.rate_limit import enforce_rate_limit
from smarthire_backend.db.session import get_db
from smarthire_backend.models.entities import User
from smarthire_backend.schemas.resumes import ResumeMetadataResponse, ResumeUploadResponse
from smarthire_backend.services.resume_management import (
    ResumeDeletionError,
    delete_user_resume,
    get_user_resume,
    list_user_resumes,
)
from smarthire_backend.services.resume_upload import (
    ResumePersistenceError,
    ResumeStorageError,
    ResumeTooLargeError,
    ResumeValidationError,
    upload_resume,
)

router = APIRouter(prefix="/resumes", tags=["resumes"])
DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get("", response_model=list[ResumeMetadataResponse])
def get_my_resumes(
    session: DatabaseSession,
    current_user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ResumeMetadataResponse]:
    """List a bounded page of metadata for the authenticated user's resumes."""
    resumes = list_user_resumes(
        session,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )
    return [ResumeMetadataResponse.model_validate(resume) for resume in resumes]


@router.get("/{resume_id}", response_model=ResumeMetadataResponse)
def get_my_resume(
    resume_id: Annotated[int, PathParameter(ge=1)],
    session: DatabaseSession,
    current_user: CurrentUser,
) -> ResumeMetadataResponse:
    """Return metadata only when the resume belongs to the authenticated user."""
    resume = get_user_resume(
        session,
        user_id=current_user.id,
        resume_id=resume_id,
    )
    if resume is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found.",
        )
    return ResumeMetadataResponse.model_validate(resume)


@router.delete(
    "/{resume_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_my_resume(
    resume_id: Annotated[int, PathParameter(ge=1)],
    session: DatabaseSession,
    current_user: CurrentUser,
) -> Response:
    """Delete an owned resume and its private file when present."""
    try:
        deleted = delete_user_resume(
            session,
            user_id=current_user.id,
            resume_id=resume_id,
        )
    except (ResumeDeletionError, ResumeStorageError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Resume deletion could not be completed.",
        ) from None
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found.",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/upload",
    response_model=ResumeUploadResponse,
    status_code=status.HTTP_201_CREATED,
    form_limits={"max_files": 1, "max_fields": 0},
)
def upload_resume_endpoint(
    session: DatabaseSession,
    current_user: CurrentUser,
    file: Annotated[UploadFile, File(description="PDF or DOCX resume, up to 10 MB")],
    request: Request,
) -> ResumeUploadResponse:
    """Upload and extract one resume for the authenticated user."""
    settings = request.app.state.settings
    enforce_rate_limit(
        request,
        scope="resume-upload-user",
        identifier=str(current_user.id),
        limit=settings.rate_limit_resume_upload_requests,
        window_seconds=settings.rate_limit_resume_upload_window_seconds,
    )
    try:
        resume = upload_resume(session, current_user, file)
    except ResumeTooLargeError:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="The resume exceeds the 10 MB upload limit.",
        ) from None
    except ResumeValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from None
    except (ResumeStorageError, ResumePersistenceError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Resume upload could not be completed.",
        ) from None

    return ResumeUploadResponse(
        id=resume.id,
        filename=resume.filename,
        media_type=resume.media_type,
        file_size_bytes=resume.file_size_bytes,
        created_at=resume.created_at,
        processing_status="completed",
    )
