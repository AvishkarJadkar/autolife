"""Journal entries."""

from datetime import date

from sqlalchemy import CheckConstraint, Computed, Date, Index, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, SoftDelete, Timestamps, UserOwned, UUIDPrimaryKey


class JournalEntry(UUIDPrimaryKey, UserOwned, Timestamps, SoftDelete, Base):
    __tablename__ = "journal_entries"
    __table_args__ = (
        Index("ix_journal_entries_user_date", "user_id", "entry_date"),
        Index("ix_journal_entries_tags", "tags", postgresql_using="gin"),
        Index("ix_journal_entries_search", "search_vector", postgresql_using="gin"),
        CheckConstraint("mood BETWEEN 1 AND 5", name="mood_range"),
    )

    title: Mapped[str | None] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    mood: Mapped[int | None] = mapped_column(SmallInteger)
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(String(40)), default=list, server_default="{}", nullable=False
    )
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('simple', coalesce(title, '') || ' ' || coalesce(content, ''))",
            persisted=True,
        ),
    )
