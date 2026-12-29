"""Schemas for resume and job description matching analyses."""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AnalysisCreate(BaseModel):
    """Resource identifiers for one matching run."""

    resume_id: int = Field(ge=1)
    job_description_id: int = Field(ge=1)


class AnalysisSkillResponse(BaseModel):
    """A required job skill classified against a resume."""

    skill_id: int
    name: str
    category: Literal["matched", "missing"]


class AnalysisResponse(BaseModel):
    """Safe public result for a single analysis run."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    resume_id: int
    job_description_id: int
    match_score: Decimal
    matched_skill_count: int
    required_skill_count: int
    matched_skills: list[AnalysisSkillResponse]
    missing_skills: list[AnalysisSkillResponse]
    created_at: datetime


class AnalysisHistoryItem(BaseModel):
    """Compact analysis history entry with safe resource labels."""

    id: int
    resume_id: int
    job_description_id: int
    match_score: Decimal
    created_at: datetime
    resume_filename: str | None
    job_title: str | None


class AnalysisDetailResponse(BaseModel):
    """Complete safe analysis snapshot with classified required skills."""

    id: int
    resume_id: int
    job_description_id: int
    match_score: Decimal
    summary: str | None
    matched_skill_count: int
    required_skill_count: int
    matched_skills: list[AnalysisSkillResponse]
    missing_skills: list[AnalysisSkillResponse]
    created_at: datetime
    updated_at: datetime
