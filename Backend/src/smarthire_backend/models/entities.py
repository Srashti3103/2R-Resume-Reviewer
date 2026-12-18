from decimal import Decimal
from enum import Enum

from sqlalchemy import (
    BigInteger, CheckConstraint, Enum as SAEnum, ForeignKey, Index, Integer,
    Numeric, String, Text, UniqueConstraint,
)
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from smarthire_backend.db.base import Base, TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (Index("ix_users_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(160))

    resumes: Mapped[list["Resume"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    job_descriptions: Mapped[list["JobDescription"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class Resume(TimestampMixin, Base):
    __tablename__ = "resumes"
    __table_args__ = (
        Index("ix_resumes_user_created", "user_id", "created_at"),
        CheckConstraint("file_size_bytes IS NULL OR file_size_bytes >= 0", name="ck_resumes_file_size_nonnegative"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    media_type: Mapped[str | None] = mapped_column(String(127))
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    storage_key: Mapped[str | None] = mapped_column(String(512), unique=True)
    extracted_text: Mapped[str | None] = mapped_column(mysql.MEDIUMTEXT)

    user: Mapped[User] = relationship(back_populates="resumes")
    skills: Mapped[list["ResumeSkill"]] = relationship(
        back_populates="resume", cascade="all, delete-orphan", passive_deletes=True
    )
    analyses: Mapped[list["AnalysisResult"]] = relationship(
        back_populates="resume", cascade="all, delete", passive_deletes=True
    )


class JobDescription(TimestampMixin, Base):
    __tablename__ = "job_descriptions"
    __table_args__ = (Index("ix_job_descriptions_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    company: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(2048))

    user: Mapped[User] = relationship(back_populates="job_descriptions")
    required_skills: Mapped[list["JobRequiredSkill"]] = relationship(
        back_populates="job_description", cascade="all, delete-orphan", passive_deletes=True
    )
    analyses: Mapped[list["AnalysisResult"]] = relationship(
        back_populates="job_description", cascade="all, delete", passive_deletes=True
    )


class Skill(TimestampMixin, Base):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)

    resume_links: Mapped[list["ResumeSkill"]] = relationship(
        back_populates="skill", cascade="all, delete", passive_deletes=True
    )
    job_links: Mapped[list["JobRequiredSkill"]] = relationship(
        back_populates="skill", cascade="all, delete", passive_deletes=True
    )
    analysis_matches: Mapped[list["AnalysisSkillMatch"]] = relationship(
        back_populates="skill", cascade="all, delete", passive_deletes=True
    )


class ResumeSkill(TimestampMixin, Base):
    __tablename__ = "resume_skills"
    __table_args__ = (Index("ix_resume_skills_skill_id", "skill_id"),)

    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), primary_key=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True)
    resume: Mapped[Resume] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship(back_populates="resume_links")


class JobRequiredSkill(TimestampMixin, Base):
    __tablename__ = "job_required_skills"
    __table_args__ = (Index("ix_job_required_skills_skill_id", "skill_id"),)

    job_description_id: Mapped[int] = mapped_column(ForeignKey("job_descriptions.id", ondelete="CASCADE"), primary_key=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True)
    job_description: Mapped[JobDescription] = relationship(back_populates="required_skills")
    skill: Mapped[Skill] = relationship(back_populates="job_links")


class MatchCategory(str, Enum):
    MATCHED = "matched"
    RELATED = "related"
    MISSING = "missing"


class AnalysisResult(TimestampMixin, Base):
    __tablename__ = "analysis_results"
    __table_args__ = (
        Index("ix_analysis_results_resume_created", "resume_id", "created_at"),
        Index("ix_analysis_results_job_description_id", "job_description_id"),
        CheckConstraint("match_score >= 0 AND match_score <= 100", name="ck_analysis_score_range"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False)
    job_description_id: Mapped[int] = mapped_column(ForeignKey("job_descriptions.id", ondelete="CASCADE"), nullable=False)
    match_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)

    resume: Mapped[Resume] = relationship(back_populates="analyses")
    job_description: Mapped[JobDescription] = relationship(back_populates="analyses")
    skill_matches: Mapped[list["AnalysisSkillMatch"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", passive_deletes=True
    )


class AnalysisSkillMatch(TimestampMixin, Base):
    __tablename__ = "analysis_skill_matches"
    __table_args__ = (
        Index("ix_analysis_skill_matches_skill_id", "skill_id"),
        CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 100)", name="ck_analysis_skill_confidence_range"),
    )

    analysis_result_id: Mapped[int] = mapped_column(ForeignKey("analysis_results.id", ondelete="CASCADE"), primary_key=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True)
    category: Mapped[MatchCategory] = mapped_column(SAEnum(MatchCategory, native_enum=False, length=16), nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    evidence: Mapped[str | None] = mapped_column(Text)

    analysis: Mapped[AnalysisResult] = relationship(back_populates="skill_matches")
    skill: Mapped[Skill] = relationship(back_populates="analysis_matches")
