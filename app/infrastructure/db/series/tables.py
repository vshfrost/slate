"""Таблиця неповних серіалів, які оновлюються."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, String, Text, false, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class SeriesWatchRow(Base):
    __tablename__ = "series_watches"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    info_hash: Mapped[str] = mapped_column(String(64))
    release_title: Mapped[str] = mapped_column(Text)
    torrent_url: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    year: Mapped[int | None]
    season: Mapped[int]
    have: Mapped[int]
    total: Mapped[int]
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fresh: Mapped[list[str]] = mapped_column(JSONB)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dead_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Трекер роздачі: вимкнений трекер не оновлює серіал. Порожньо — записано до появи поля.
    indexer: Mapped[str] = mapped_column(Text, server_default="")
    tmdb_id: Mapped[int | None]  # id TMDB серіалу: за ним оновлюється статус
    # Вимкнене стеження не перевіряється, але лишає посилання й дані для повторного вмикання.
    enabled: Mapped[bool] = mapped_column(server_default=true())
    downloaded: Mapped[bool] = mapped_column(server_default=false())
    off_reason: Mapped[str] = mapped_column(Text, server_default="")
    question_id: Mapped[UUID | None]
    answered: Mapped[bool] = mapped_column(server_default=false())
