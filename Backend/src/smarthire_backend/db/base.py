from datetime import datetime

from sqlalchemy import func
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base class shared by all SQLAlchemy models."""


class TimestampMixin:
    """UTC timestamps maintained by MySQL and SQLAlchemy."""

    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, server_default=func.current_timestamp(6)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, server_default=func.current_timestamp(6),
        onupdate=func.current_timestamp(6),
    )
