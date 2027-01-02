"""Спільна історія переглянутого з Jellyfin: окремо від `views` (журнал «поставили стрім/скачування»)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from domain.identity.viewer import SHARED_VIEWER_ID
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
    # Стара нотатка запису: після міграції 0028 її місце — `title_notes`; колонка лишається для відкату.
    note: Mapped[str] = mapped_column(Text, server_default=text("''"))
    added_by: Mapped[UUID | None]
    work_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("works.id", ondelete="SET NULL"), index=True
    )
    # Чий це перегляд; поки акаунт один, усі записи належать «Спільному».
    viewer_id: Mapped[UUID] = mapped_column(
        ForeignKey("viewers.id"), server_default=text(f"'{SHARED_VIEWER_ID}'")
    )


class PlayedVersionRow(Base):
    """Один перегляд (фільм чи серія) і роздача, яку дивилися; `info_hash` порожній — версія невідома."""

    __tablename__ = "played_versions"
    __table_args__ = (UniqueConstraint("played_id", "played_at", "episode"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    played_id: Mapped[UUID] = mapped_column(
        ForeignKey("played.id", ondelete="CASCADE"), index=True
    )
    # Номер серії; 0 — фільм чи серія невідома.
    episode: Mapped[int]
    played_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Знімок роздачі на мить перегляду: заміна її не міняє.
    info_hash: Mapped[str | None] = mapped_column(String(64))
    quality: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    downloaded: Mapped[bool | None]
    viewer_id: Mapped[UUID] = mapped_column(
        ForeignKey("viewers.id"), server_default=text(f"'{SHARED_VIEWER_ID}'")
    )
