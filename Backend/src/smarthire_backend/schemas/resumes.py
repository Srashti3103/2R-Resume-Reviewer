"""Public resume upload response schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ResumeMetadataResponse(BaseModel):
    """Safe metadata exposed for an authenticated user's resume."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str = Field(validation_alias="filename")
    media_type: str | None
    file_size_bytes: int | None
    created_at: datetime


class ResumeUploadResponse(BaseModel):
    """Metadata returned after a resume has been stored and processed."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    media_type: str
    file_size_bytes: int
    created_at: datetime
    processing_status: Literal["completed"] = "completed"
