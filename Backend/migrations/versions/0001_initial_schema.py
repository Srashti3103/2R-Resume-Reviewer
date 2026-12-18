"""Create initial SmartHire relational schema.

Revision ID: 0001_initial
Revises:
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", mysql.BIGINT(unsigned=False), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("display_name", sa.String(160), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.PrimaryKeyConstraint("id"), sa.UniqueConstraint("email"),
    )
    op.create_index("ix_users_created_at", "users", ["created_at"])

    op.create_table(
        "skills",
        sa.Column("id", mysql.BIGINT(unsigned=False), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("normalized_name", sa.String(100), nullable=False),
        sa.Column("created_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.PrimaryKeyConstraint("id"), sa.UniqueConstraint("normalized_name"),
    )

    op.create_table(
        "resumes",
        sa.Column("id", mysql.BIGINT(unsigned=False), autoincrement=True, nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=False), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("media_type", sa.String(127), nullable=True),
        sa.Column("file_size_bytes", mysql.BIGINT(), nullable=True),
        sa.Column("storage_key", sa.String(512), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.CheckConstraint("file_size_bytes IS NULL OR file_size_bytes >= 0", name="ck_resumes_file_size_nonnegative"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"), sa.UniqueConstraint("storage_key"),
    )
    op.create_index("ix_resumes_user_created", "resumes", ["user_id", "created_at"])

    op.create_table(
        "job_descriptions",
        sa.Column("id", mysql.BIGINT(unsigned=False), autoincrement=True, nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=False), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("company", sa.String(200), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source_url", sa.String(2048), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_job_descriptions_user_created", "job_descriptions", ["user_id", "created_at"])

    op.create_table(
        "resume_skills",
        sa.Column("resume_id", mysql.BIGINT(unsigned=False), nullable=False),
        sa.Column("skill_id", mysql.BIGINT(unsigned=False), nullable=False),
        sa.Column("created_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["skill_id"], ["skills.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("resume_id", "skill_id"),
    )
    op.create_index("ix_resume_skills_skill_id", "resume_skills", ["skill_id"])

    op.create_table(
        "job_required_skills",
        sa.Column("job_description_id", mysql.BIGINT(unsigned=False), nullable=False),
        sa.Column("skill_id", mysql.BIGINT(unsigned=False), nullable=False),
        sa.Column("created_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.ForeignKeyConstraint(["job_description_id"], ["job_descriptions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["skill_id"], ["skills.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("job_description_id", "skill_id"),
    )
    op.create_index("ix_job_required_skills_skill_id", "job_required_skills", ["skill_id"])

    op.create_table(
        "analysis_results",
        sa.Column("id", mysql.BIGINT(unsigned=False), autoincrement=True, nullable=False),
        sa.Column("resume_id", mysql.BIGINT(unsigned=False), nullable=False),
        sa.Column("job_description_id", mysql.BIGINT(unsigned=False), nullable=False),
        sa.Column("match_score", sa.Numeric(5, 2), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.CheckConstraint("match_score >= 0 AND match_score <= 100", name="ck_analysis_score_range"),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_description_id"], ["job_descriptions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analysis_results_resume_created", "analysis_results", ["resume_id", "created_at"])
    op.create_index("ix_analysis_results_job_description_id", "analysis_results", ["job_description_id"])

    op.create_table(
        "analysis_skill_matches",
        sa.Column("analysis_result_id", mysql.BIGINT(unsigned=False), nullable=False),
        sa.Column("skill_id", mysql.BIGINT(unsigned=False), nullable=False),
        sa.Column("category", sa.Enum("matched", "related", "missing", name="matchcategory", native_enum=False, length=16), nullable=False),
        sa.Column("confidence", sa.Numeric(5, 2), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 100)", name="ck_analysis_skill_confidence_range"),
        sa.ForeignKeyConstraint(["analysis_result_id"], ["analysis_results.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["skill_id"], ["skills.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("analysis_result_id", "skill_id"),
    )
    op.create_index("ix_analysis_skill_matches_skill_id", "analysis_skill_matches", ["skill_id"])


def downgrade() -> None:
    op.drop_index("ix_analysis_skill_matches_skill_id", table_name="analysis_skill_matches")
    op.drop_table("analysis_skill_matches")
    op.drop_index("ix_analysis_results_job_description_id", table_name="analysis_results")
    op.drop_index("ix_analysis_results_resume_created", table_name="analysis_results")
    op.drop_table("analysis_results")
    op.drop_index("ix_job_required_skills_skill_id", table_name="job_required_skills")
    op.drop_table("job_required_skills")
    op.drop_index("ix_resume_skills_skill_id", table_name="resume_skills")
    op.drop_table("resume_skills")
    op.drop_index("ix_job_descriptions_user_created", table_name="job_descriptions")
    op.drop_table("job_descriptions")
    op.drop_index("ix_resumes_user_created", table_name="resumes")
    op.drop_table("resumes")
    op.drop_table("skills")
    op.drop_index("ix_users_created_at", table_name="users")
    op.drop_table("users")
