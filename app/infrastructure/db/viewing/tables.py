"""Таблиці історії переглянутого й замірів швидкості."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, String, Text, false, text
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class ViewRow(Base):
    __tablename__ = "views"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(Text)
    quality: Mapped[str] = mapped_column(Text)
    tracker: Mapped[str] = mapped_column(Text)
    info_hash: Mapped[str] = mapped_column(String(64))
    watched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    downloaded: Mapped[bool] = mapped_column(server_default=false())
    size: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    note: Mapped[str] = mapped_column(Text, server_default=text("''"))
    series: Mapped[bool] = mapped_column(server_default=false())


class NotePromptRow(Base):
    """Хто зараз пише нотатку й до якого запису."""

    __tablename__ = "note_prompts"

    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    view_id: Mapped[UUID]
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SpeedSampleRow(Base):
    __tablename__ = "speed_samples"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    tracker: Mapped[str] = mapped_column(Text, index=True)
    seeders: Mapped[int | None]
    leechers: Mapped[int | None]
    mbps: Mapped[float]
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
