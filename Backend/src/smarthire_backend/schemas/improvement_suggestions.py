"""Safe response schemas for deterministic resume improvement guidance."""

from typing import Literal

from pydantic import BaseModel


class MissingSkillSuggestion(BaseModel):
    """Learning guidance for a skill absent from the analyzed resume."""

    skill_id: int
    skill_name: str
    status: Literal["missing_from_resume"] = "missing_from_resume"
    job_relevance: str
    learning_recommendations: list[str]
    resume_claim_guidance: str


class StatementSuggestion(BaseModel):
    """A cautious clarity flag tied to an exact extracted text excerpt."""

    issue_code: Literal[
        "vague_phrase",
        "generic_claim",
        "unclear_action",
        "possibly_truncated",
        "unusually_long",
    ]
    label: Literal["possible_clarity_issue"] = "possible_clarity_issue"
    source_excerpt: str
    source_excerpt_truncated: bool
    explanation: str
    improvement_guidance: str
    suggested_rewrite: str | None = None


class ImprovementSuggestionsResponse(BaseModel):
    """On-demand suggestions based on one saved analysis."""

    analysis_id: int
    score_context: Literal["Required-skill comparison only; not an official ATS score."] = (
        "Required-skill comparison only; not an official ATS score."
    )
    missing_skill_suggestions: list[MissingSkillSuggestion]
    statement_suggestions: list[StatementSuggestion]
    statement_scan_truncated: bool
