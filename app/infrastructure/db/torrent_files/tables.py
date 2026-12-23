"""Файли `.torrent`, які людина дала slate: вміст живе до вибору, не довше 15 хв."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, LargeBinary
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class TorrentFileRow(Base):
    __tablename__ = "torrent_files"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    # NULL — вміст уже прибрано. У ньому адреси трекерів: назовні він не йде.
    content: Mapped[bytes | None] = mapped_column(LargeBinary)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
