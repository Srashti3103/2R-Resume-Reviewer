"""Add password hashes to users.

Revision ID: 0002_add_user_password_hash
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_add_user_password_hash"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add the required hash column; the confirmed users table is empty."""
    op.add_column(
        "users",
        sa.Column("password_hash", sa.String(length=255), nullable=False),
    )


def downgrade() -> None:
    """Remove only the password hash column introduced by this revision."""
    op.drop_column("users", "password_hash")
