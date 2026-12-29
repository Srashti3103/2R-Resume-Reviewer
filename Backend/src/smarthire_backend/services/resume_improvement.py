"""Deterministic, evidence-bounded improvement suggestions for saved analyses."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload, load_only, selectinload

from smarthire_backend.models.entities import (
    AnalysisResult,
    AnalysisSkillMatch,
    JobDescription,
    MatchCategory,
    Resume,
)
from smarthire_backend.schemas.improvement_suggestions import (
    ImprovementSuggestionsResponse,
    MissingSkillSuggestion,
    StatementSuggestion,
)
from smarthire_backend.services.skill_learning_catalog import recommendations_for

MAX_SCAN_CHARACTERS = 100_000
MAX_SCAN_LINES = 1_000
MAX_SUGGESTIONS = 20
MAX_EXCERPT_CHARACTERS = 400
MAX_STATEMENT_CHARACTERS = 280

_VAGUE_PHRASES = (
    "worked on",
    "responsible for",
    "helped with",
    "helped to",
    "worked with",
)
_GENERIC_PHRASES = (
    "hard worker",
    "team player",
    "excellent communication skills",
    "results driven",
    "detail oriented",
    "highly motivated",
)
_ACTION_WORDS = re.compile(
    r"\b(build|built|create|created|design|designed|develop|developed|"
    r"implement|implemented|improve|improved|manage|managed|lead|led|"
    r"write|wrote|test|tested|automate|automated|analyze|analyzed|"
    r"support|supported|deliver|delivered|reduce|reduced|increase|increased|"
    r"coordinate|coordinated|maintain|maintained|configure|configured|"
    r"migrate|migrated|integrate|integrated|use|used|work|worked|"
    r"launch|launched|deploy|deployed|resolve|resolved|document|documented|"
    r"optimize|optimized|streamline|streamlined|secure|secured|"
    r"collaborate|collaborated|conduct|conducted|research|researched|"
    r"debug|debugged|mentor|mentored|present|presented)\b",
    re.IGNORECASE,
)
_SECTION_HEADINGS = {
    "experience", "work experience", "projects", "education", "skills",
    "technical skills", "summary", "profile", "certifications", "achievements",
    "professional experience", "employment history", "work history", "selected projects",
    "personal projects", "technical projects", "licenses", "awards", "publications",
    "volunteer experience", "references", "coursework", "professional development",
    "professional certifications", "education and certifications", "education & certifications",
    "certifications and licenses", "certifications & licenses",
}
_EXCLUDED_CONTENT_SECTIONS = {
    "education", "certifications", "licenses", "coursework", "professional development",
    "education and certifications", "education & certifications",
    "certifications and licenses", "certifications & licenses",
}
_TRUNCATED_ENDING = re.compile(r"(?:\.\.\.|…|,|\b(?:and|with|including|such as))\s*$", re.IGNORECASE)


class ImprovementAnalysisNotFound(Exception):
    """Analysis is absent or not owned through both associated resources."""


class ImprovementSuggestionQueryError(Exception):
    """Suggestion source data could not be loaded."""


def _clean_candidate_line(line: str) -> str:
    """Remove common list prefixes for heuristic checks, not for returned text."""
    return re.sub(r"^\s*(?:[-*•▪◦‣]+|\d+[.)])\s*", "", line).strip()


def _section_heading(line: str) -> str | None:
    """Return a recognized standalone heading after removing simple decoration."""
    candidate = _clean_candidate_line(line).casefold().rstrip(":").strip()
    return candidate if candidate in _SECTION_HEADINGS else None


def _statement_suggestion(line: str, *, scan_cut_line: bool = False) -> StatementSuggestion | None:
    candidate = _clean_candidate_line(line)
    lowered = candidate.casefold()
    if not candidate or lowered.rstrip(":") in _SECTION_HEADINGS:
        return None

    if scan_cut_line:
        issue_code = "possibly_truncated"
        explanation = "Text processing reached its configured limit before this extracted line was complete."
        guidance = "Review the complete original resume statement and clarify it without adding facts that are not accurate."
    elif _TRUNCATED_ENDING.search(candidate):
        issue_code = "possibly_truncated"
        explanation = "The extracted statement ends with an ellipsis or an incomplete phrase, so its full meaning may be missing."
        guidance = "Check the original resume for the complete statement, then keep the full wording if it is accurate."
    elif len(candidate) > MAX_STATEMENT_CHARACTERS:
        issue_code = "unusually_long"
        explanation = "This extracted line is unusually long and may be difficult to scan."
        guidance = "Consider splitting the statement into shorter statements while preserving only the work and outcomes you can verify."
    elif any(phrase in lowered for phrase in _VAGUE_PHRASES):
        issue_code = "vague_phrase"
        explanation = "The wording uses a broad phrase without making the specific contribution clear."
        guidance = "Name the action you personally took and the object or task involved, using details already supported by your experience."
    elif any(phrase in lowered for phrase in _GENERIC_PHRASES):
        issue_code = "generic_claim"
        explanation = "This is a broad personal claim without a concrete example in the same statement."
        guidance = "If accurate, replace or support the claim with a specific example already present in your experience; do not add an unsupported achievement."
    elif len(candidate.split()) >= 5 and not _ACTION_WORDS.search(candidate) and "," not in candidate:
        issue_code = "unclear_action"
        explanation = "The line does not contain a clear action, so the work performed may be difficult to understand."
        guidance = "Clarify what you did and what it applied to. Add tools or outcomes only if they are already supported by your experience."
    else:
        return None

    source_excerpt = line.strip()
    excerpt_truncated = len(source_excerpt) > MAX_EXCERPT_CHARACTERS
    if excerpt_truncated:
        source_excerpt = source_excerpt[:MAX_EXCERPT_CHARACTERS]
    return StatementSuggestion(
        issue_code=issue_code,
        source_excerpt=source_excerpt,
        source_excerpt_truncated=excerpt_truncated,
        explanation=explanation,
        improvement_guidance=guidance,
        suggested_rewrite=None,
    )


def identify_statement_suggestions(extracted_text: str | None) -> tuple[list[StatementSuggestion], bool]:
    """Flag conservative, explainable text issues within explicit scan bounds."""
    if not extracted_text:
        return [], False

    scan_text = extracted_text[:MAX_SCAN_CHARACTERS]
    character_limit_reached = len(extracted_text) > MAX_SCAN_CHARACTERS
    scan_truncated = character_limit_reached
    lines = scan_text.splitlines()
    if len(lines) > MAX_SCAN_LINES:
        lines = lines[:MAX_SCAN_LINES]
        scan_truncated = True

    suggestions: list[StatementSuggestion] = []
    seen_candidates: set[str] = set()
    excluded_section = False
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        heading = _section_heading(line)
        if heading is not None:
            excluded_section = heading in _EXCLUDED_CONTENT_SECTIONS
            continue
        if excluded_section:
            continue

        candidate_key = re.sub(r"\s+", " ", _clean_candidate_line(line)).casefold()
        if candidate_key in seen_candidates:
            continue
        scan_cut_line = (
            character_limit_reached
            and index == len(lines) - 1
            and not scan_text.endswith(("\n", "\r"))
        )
        suggestion = _statement_suggestion(line, scan_cut_line=scan_cut_line)
        if suggestion is not None:
            suggestions.append(suggestion)
            seen_candidates.add(candidate_key)
            if len(suggestions) >= MAX_SUGGESTIONS:
                scan_truncated = scan_truncated or index < len(lines) - 1
                break
    return suggestions, scan_truncated


def _load_owned_analysis(session: Session, *, user_id: int, analysis_id: int) -> AnalysisResult | None:
    """Load only suggestion source fields and skill names for an owned analysis."""
    statement = (
        select(AnalysisResult)
        .where(
            AnalysisResult.id == analysis_id,
            AnalysisResult.resume.has(Resume.user_id == user_id),
            AnalysisResult.job_description.has(JobDescription.user_id == user_id),
        )
        .options(
            joinedload(AnalysisResult.resume).load_only(Resume.id, Resume.extracted_text),
            selectinload(AnalysisResult.skill_matches).joinedload(AnalysisSkillMatch.skill),
        )
    )
    try:
        return session.scalar(statement)
    except SQLAlchemyError:
        raise ImprovementSuggestionQueryError from None


def generate_improvement_suggestions(
    session: Session,
    *,
    user_id: int,
    analysis_id: int,
) -> ImprovementSuggestionsResponse:
    """Generate fresh, non-persisted suggestions from an owned saved analysis."""
    result = _load_owned_analysis(session, user_id=user_id, analysis_id=analysis_id)
    if result is None:
        raise ImprovementAnalysisNotFound

    missing_rows = [
        row for row in result.skill_matches if row.category is MatchCategory.MISSING
    ]
    missing_suggestions = [
        MissingSkillSuggestion(
            skill_id=row.skill_id,
            skill_name=row.skill.name,
            job_relevance=(
                f"{row.skill.name} was classified as a required skill in this saved job analysis."
            ),
            learning_recommendations=list(recommendations_for(row.skill.name)),
            resume_claim_guidance=(
                f"{row.skill.name} is missing from this resume. Learning or practicing it does not mean it is an existing qualification; add it only after gaining and being able to support that experience."
            ),
        )
        for row in missing_rows
    ]
    statement_suggestions, scan_truncated = identify_statement_suggestions(
        result.resume.extracted_text
    )
    return ImprovementSuggestionsResponse(
        analysis_id=result.id,
        missing_skill_suggestions=missing_suggestions,
        statement_suggestions=statement_suggestions,
        statement_scan_truncated=scan_truncated,
    )
