"""Спільна історія переглянутого з Jellyfin: окремо від `views` (журнал «поставили стрім/скачування»)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class PlayedRow(Base):
    __tablename__ = "played"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    # Фільм і час перегляду або серіал і сезон; унікальний, тож повтор події не дублює запис.
    key: Mapped[str] = mapped_column(Text, unique=True)
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(Text)
    year: Mapped[int | None]
    season: Mapped[int | None]
    last_episode: Mapped[int | None]
    played_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    # Стара нотатка запису: після міграції 0027 її місце — `title_notes`; колонка лишається для відкату.
    note: Mapped[str] = mapped_column(Text, server_default=text("''"))
    added_by: Mapped[UUID | None]
    work_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("works.id", ondelete="SET NULL"), index=True
    )
