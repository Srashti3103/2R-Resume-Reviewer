"""Add extracted text to resumes.

Revision ID: 0003_add_resume_extracted_text
Revises: 0002_add_user_password_hash
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "0003_add_resume_extracted_text"
down_revision = "0002_add_user_password_hash"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add nullable extracted content without changing existing resume rows."""
    op.add_column(
        "resumes",
        sa.Column("extracted_text", mysql.MEDIUMTEXT(), nullable=True),
    )


def downgrade() -> None:
    """Remove only the extracted content column introduced by this revision."""
    op.drop_column("resumes", "extracted_text")
