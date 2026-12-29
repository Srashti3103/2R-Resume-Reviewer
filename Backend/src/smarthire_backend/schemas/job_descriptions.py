"""Public schemas for authenticated job description management."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class JobDescriptionCreate(BaseModel):
    """Validated fields accepted when saving a job description."""

    title: str = Field(min_length=1, max_length=200)
    company: str | None = Field(default=None, max_length=200)
    description: str = Field(min_length=1, max_length=50_000)
    source_url: HttpUrl | None = None


class JobDescriptionResponse(BaseModel):
    """Safe public representation of an owned job description."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    company: str | None
    description: str
    source_url: str | None
    created_at: datetime
    updated_at: datetime
